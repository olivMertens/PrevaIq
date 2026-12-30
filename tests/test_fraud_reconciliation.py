"""Regression tests for deterministic fraud-assessment reconciliation.

The vision/assessment calls sometimes emit contradictory output — an image
scoring 0.24 still flagged ``is_likely_authentic: true`` (a red dot next to an
"Authentique" verdict), or an overall ``risk_score`` of 0 / LOW despite suspect images
and an inconsistent declaration. ``_reconcile_fraud_assessment`` makes the verdict, the
overall score and the band coherent before they reach the workbench UI.
"""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace

import pytest

from app import openai_client
from app.agents.tools import (
    _analyze_single_image,
    _assess_overall_fraud,
    _cross_check_declaration,
    _declaration_source_text,
    _fraud_risk_band,
    _reconcile_fraud_assessment,
    _safe_float,
    _visible_damage_text,
    _with_extraction_damage,
)
from app.claims.api import _vehicle_observations


def _sample() -> dict:
    """Mirrors the incoherent production shape observed on dossier cc7d0d2a."""
    return {
        "application_id": "cc7d0d2a",
        "image_analyses": [
            {"filename": "img_132644.jpg", "authenticity_score": 0.93, "is_likely_authentic": True,
             "manipulation_indicators": []},
            # Contradiction: low score but model still says authentic.
            {"filename": "img_132943.jpg", "authenticity_score": 0.24, "is_likely_authentic": True,
             "manipulation_indicators": [{"type": "lighting_inconsistency", "severity": "medium"},
                                         {"type": "copy_paste", "severity": "high"}]},
            {"filename": "img_133219.jpg", "authenticity_score": 0.78, "is_likely_authentic": True,
             "manipulation_indicators": [{"type": "environmental_anomaly", "severity": "low"}]},
            {"filename": "img_132612.jpg", "authenticity_score": 0.34, "is_likely_authentic": False,
             "manipulation_indicators": [{"type": "suspicious_damage", "severity": "high"}]},
            {"filename": "bouteilles.jpg", "authenticity_score": 0.23, "is_likely_authentic": False,
             "manipulation_indicators": [{"type": "ai_generated", "severity": "high"}]},
        ],
        "declaration_verification": {
            "overall_consistent": False,
            "consistency_score": 0.7,
            "discrepancies": ["Objets incohérents avec un sinistre habitation"],
        },
        "overall_assessment": {
            "overall_fraud_risk": "LOW",
            "risk_score": 0.0,
            "siu_referral_recommended": False,
            "attention_items": [],
            "summary": "",
        },
    }


def test_safe_float_tolerates_bad_values() -> None:
    assert _safe_float(0.42) == 0.42
    assert _safe_float("0,42") == 0.42
    assert _safe_float("85%") == 85.0
    assert _safe_float(None, 1.0) == 1.0
    assert _safe_float("oops", 0.5) == 0.5


def test_fraud_risk_band_thresholds() -> None:
    assert _fraud_risk_band(0.0) == "LOW"
    assert _fraud_risk_band(0.34) == "LOW"
    assert _fraud_risk_band(0.35) == "MODERATE"
    assert _fraud_risk_band(0.69) == "MODERATE"
    assert _fraud_risk_band(0.70) == "HIGH"


def test_low_score_image_is_downgraded_to_suspect() -> None:
    """The core bug: authenticity_score 0.24 must not stay 'Authentique'."""
    result = _reconcile_fraud_assessment(_sample())
    by_name = {img["filename"]: img for img in result["image_analyses"]}

    assert by_name["img_132943.jpg"]["is_likely_authentic"] is False  # 0.24 → suspect
    assert by_name["img_132644.jpg"]["is_likely_authentic"] is True   # 0.93 stays authentic
    assert by_name["img_133219.jpg"]["is_likely_authentic"] is True   # 0.78 ≥ floor


def test_overall_score_floor_lifts_above_zero() -> None:
    """risk_score must not stay 0% when suspect images + inconsistent declaration exist."""
    result = _reconcile_fraud_assessment(_sample())
    overall = result["overall_assessment"]

    assert overall["risk_score"] > 0.3
    assert overall["overall_fraud_risk"] in ("MODERATE", "HIGH")
    assert overall["siu_referral_recommended"] is True
    assert overall["siu_referral_reason"]
    assert len(overall["attention_items"]) >= 1
    # The 0.24 suspect image must surface as a high-priority attention item.
    labels = " ".join(i["label"] for i in overall["attention_items"])
    assert "img_132943.jpg" in labels


def test_content_mismatch_downgrades_even_high_score() -> None:
    data = {
        "image_analyses": [
            {"filename": "facade_maison.jpg", "authenticity_score": 0.95,
             "is_likely_authentic": True,
             "filename_concordance": {"filename_is_descriptive": True, "matches_content": False,
                                      "expected_content": "façade", "actual_content": "intérieur"}},
        ],
        "overall_assessment": {"overall_fraud_risk": "LOW", "risk_score": 0.0},
    }
    result = _reconcile_fraud_assessment(data)
    assert result["image_analyses"][0]["is_likely_authentic"] is False


def test_model_higher_score_is_preserved() -> None:
    """Raise-only floor: a model score already above the computed floor is kept."""
    data = _sample()
    data["overall_assessment"]["risk_score"] = 0.92
    data["overall_assessment"]["overall_fraud_risk"] = "HIGH"
    result = _reconcile_fraud_assessment(data)
    assert result["overall_assessment"]["risk_score"] == 0.92
    assert result["overall_assessment"]["overall_fraud_risk"] == "HIGH"


def test_reconciliation_is_idempotent() -> None:
    once = _reconcile_fraud_assessment(_sample())
    twice = _reconcile_fraud_assessment(copy.deepcopy(once))
    assert once == twice


def test_synthesised_items_follow_the_requested_language() -> None:
    german = _reconcile_fraud_assessment(_sample(), "de")["overall_assessment"]
    german_labels = [item["label"] for item in german["attention_items"]]
    assert "Verdächtiges Bild: img_132943.jpg" in german_labels
    assert "Widersprüchliche Schadenmeldung" in german_labels
    assert german["siu_referral_reason"] == (
        "3 verdächtige(s) Bild(er) und widersprüchliche Schadenmeldung — SIU-Prüfung empfohlen."
    )

    english = _reconcile_fraud_assessment(_sample())["overall_assessment"]
    assert "Suspicious image: img_132943.jpg" in [i["label"] for i in english["attention_items"]]
    serialized = json.dumps(english, ensure_ascii=False)
    assert "suspecte" not in serialized and "incohérente" not in serialized


@pytest.mark.parametrize(
    ("effort", "budget"),
    [("low", 6000), ("medium", 10000), ("high", 16000), ("unexpected", 10000)],
)
def test_reasoning_calls_leave_room_for_the_json_answer(monkeypatch, effort, budget) -> None:
    """A 4k budget let hidden reasoning consume everything (finish_reason=length, empty
    merge): the cross-check and merge budgets scale with the selected reasoning effort."""
    budgets = []

    def fake_chat_completion(_settings, _messages, **kwargs):
        budgets.append(kwargs["max_tokens"])
        return {"content": '{"summary": "ok"}'}

    monkeypatch.setattr(openai_client, "chat_completion", fake_chat_completion)
    settings = SimpleNamespace(openai=SimpleNamespace())
    fraud_settings = SimpleNamespace(deployment_name="fraud", model_name="fraud-model")

    merged = _assess_overall_fraud(settings, fraud_settings, {}, [], {}, reasoning_effort=effort)
    checked = _cross_check_declaration(
        settings, fraud_settings, {}, [], "Tempête", "sinistre", reasoning_effort=effort
    )

    assert merged == checked == {"summary": "ok"}
    assert budgets == [budget, budget]


def test_passthrough_for_non_dict() -> None:
    assert _reconcile_fraud_assessment("L'analyse anti-fraude est désactivée.") == (
        "L'analyse anti-fraude est désactivée."
    )
    assert _reconcile_fraud_assessment(None) is None


def test_clean_dossier_stays_low() -> None:
    """A genuinely clean dossier must not be inflated to a false positive."""
    data = {
        "image_analyses": [
            {"filename": "a.jpg", "authenticity_score": 0.95, "is_likely_authentic": True},
            {"filename": "b.jpg", "authenticity_score": 0.9, "is_likely_authentic": True},
        ],
        "declaration_verification": {"overall_consistent": True, "consistency_score": 0.95},
        "overall_assessment": {"overall_fraud_risk": "LOW", "risk_score": 0.05,
                               "attention_items": []},
    }
    result = _reconcile_fraud_assessment(data)
    overall = result["overall_assessment"]
    assert overall["overall_fraud_risk"] == "LOW"
    assert overall["risk_score"] < 0.35
    assert not overall.get("siu_referral_recommended")


def test_ambiguous_account_is_neutral_before_the_supervisor_and_after_reload(monkeypatch):
    question = "De quel véhicule parlez-vous ?"
    correction = "rectif : pas ARG, je voulais dire ARD. PC a drte, je sais plus lequel."
    message = "bjr {claim_date}, le feu ARG... " + "suite " * 900 + correction

    def compare(_settings, messages, **_kwargs):
        sent = messages[-1]["content"]
        assert "bjr {claim_date}" in sent and "passage omis" in sent and correction in sent
        match = {
            "overall_consistent": False,
            "consistency_score": 0,
            "discrepancies": [],
            "clarification_questions": [" ", f" {question}", question],
        }
        return {"content": json.dumps({"declaration_match": match})}

    monkeypatch.setattr(openai_client, "chat_completion", compare)
    result = _cross_check_declaration(
        SimpleNamespace(openai=None),
        SimpleNamespace(deployment_name="fraud", model_name="test"),
        {},
        [{"filename": "scene.png"}],
        message,
        "automotive_claims",
    )
    match = result["declaration_match"]
    assert match["overall_consistent"] is None and match["consistency_score"] is None
    assert match["clarification_questions"] == [question]
    for comparison in (result, match):
        data = {
            "image_analyses": [{"filename": "scene.png", "authenticity_score": 1}],
            "declaration_verification": comparison,
            "overall_assessment": {"dossier_concordance": {"score": 0, "field_checks": []}},
        }
        overall = _reconcile_fraud_assessment(data)["overall_assessment"]
        assert overall["risk_score"] == 0 and overall["overall_fraud_risk"] == "LOW"
        assert not overall.get("siu_referral_recommended") and not overall.get("attention_items")
        assert not overall.get("dossier_concordance")


def test_a_score_without_a_verdict_does_not_raise_fraud_risk():
    data = {
        "image_analyses": [{"filename": "scene.png", "authenticity_score": 1}],
        "declaration_verification": {"consistency_score": 0},
    }
    result = _reconcile_fraud_assessment(data)
    assert result["declaration_verification"]["consistency_score"] is None
    assert result["overall_assessment"]["risk_score"] == 0


def test_real_discrepancy_survives_a_separate_question_without_inventing_a_score():
    data = {
        "image_analyses": [{"filename": "scene.png", "authenticity_score": 1}],
        "declaration_verification": {
            "overall_consistent": None,
            "consistency_score": None,
            "discrepancies": [
                {"declared": "les portes sont intactes", "observed": "porte enfoncée"}
            ],
            "clarification_questions": "Quel rétroviseur est cassé ?",
        },
    }
    result = _reconcile_fraud_assessment(data, "fr")
    match = result["declaration_verification"]
    assert match["overall_consistent"] is False and match["consistency_score"] is None
    assert match["clarification_questions"] == ["Quel rétroviseur est cassé ?"]
    overall = result["overall_assessment"]
    assert overall["risk_score"] > 0
    assert "%" not in overall["attention_items"][0]["detail"]
    assert _reconcile_fraud_assessment(copy.deepcopy(result), "fr") == result


def _capture_cross_check(monkeypatch, image_analyses: list) -> str:
    sent: list[str] = []

    def fake_chat_completion(_settings, messages, **_kwargs):
        sent.append(messages[-1]["content"])
        return {"content": '{"declaration_match": {"overall_consistent": true}}'}

    monkeypatch.setattr(openai_client, "chat_completion", fake_chat_completion)
    settings = SimpleNamespace(openai=SimpleNamespace())
    fraud_settings = SimpleNamespace(deployment_name="fraud", model_name="fraud-model")
    _cross_check_declaration(
        settings, fraud_settings, {}, image_analyses, "Percuté à l'arrière droit", "auto"
    )
    return sent[0]


def test_cross_check_receives_the_visible_damage_of_an_authentic_photo(monkeypatch) -> None:
    """An authentic photo has no manipulation indicator: before visible_damage, the text-only
    phase 2 received no damage location at all and rated a consistent declaration 0.24."""
    sent = _capture_cross_check(
        monkeypatch,
        [
            {
                "filename": "clio.jpg",
                "authenticity_score": 0.93,
                "manipulation_indicators": [],
                "visible_damage": {
                    "zones": ["arrière droit"],
                    "parts": ["pare-chocs arrière", "feu arrière droit"],
                    "impact_height": "hauteur de pare-chocs",
                    "force_direction": "de l'arrière vers l'avant",
                    "transfer_marks": "peinture grise",
                    "debris": None,
                },
            },
            {"filename": "legacy.jpg", "authenticity_score": 0.9},
        ],
    )

    assert "zones = arrière droit" in sent
    assert "pièces = pare-chocs arrière, feu arrière droit" in sent
    assert "sens de la déformation = de l'arrière vers l'avant" in sent
    assert "traces de transfert = peinture grise" in sent
    assert "débris" not in sent
    assert "legacy.jpg" in sent and "non décrits par l'analyse vision" in sent


def test_cross_check_receives_the_structured_reading_of_the_extraction(monkeypatch) -> None:
    """The Content Understanding reading of the same photo is a second, independent reading."""
    reading = {
        "source": "content-understanding",
        "fields": {
            "Viewpoint": "rear_right",
            "DamageAreas": [
                {
                    "location": "rear_right",
                    "damageTypes": ["dent", "crack"],
                    "severity": "moderate",
                    "forceDirection": "from_rear",
                }
            ],
        },
    }
    pages = [{"file": "clio.jpg", "markdown": "# Photo analysis", "image_analysis": reading}]
    images = _with_extraction_damage(
        [{"filename": "clio.jpg", "authenticity_score": 0.93}, {"filename": "other.jpg"}],
        SimpleNamespace(markdown_pages=pages),
    )

    sent = _capture_cross_check(monkeypatch, images)

    assert "Relevé structuré de l'extraction (Azure Content Understanding)" in sent
    assert "zone rear_right (dent; crack; moderate; force from_rear)" in sent
    assert "extraction_damage" not in images[1]


def test_cross_check_keeps_two_vehicles_separate_in_both_readings(monkeypatch) -> None:
    from app.vehicle_photo_analysis import from_content_understanding, render_markdown

    fields = {
        "VehicleType": {"valueString": "scooter"},
        "VehicleColor": {"valueString": "white"},
        "DamageAreas": {
            "valueArray": [
                {
                    "valueObject": {
                        "location": {"valueString": "right_side"},
                        "description": {"valueString": "red streak under the seat"},
                    }
                }
            ]
        },
        "OtherVehicles": {
            "valueArray": [
                {
                    "valueObject": {
                        "subject": {"valueString": "red car"},
                        "observations": {"valueString": "white traces on front bumper"},
                    }
                }
            ]
        },
    }
    reading = from_content_understanding({"result": {"contents": [{"fields": fields}]}}, "auto")
    assert "red car — white traces on front bumper" in render_markdown(reading, "scene.png")
    images = _with_extraction_damage(
        [
            {
                "filename": "scene.png",
                "visible_damage": {
                    "subject": "scooter blanc",
                    "parts": ["carénage droit"],
                    "other_vehicles": [
                        {
                            "subject": "voiture rouge",
                            "parts": ["pare-chocs avant"],
                            "scrape_axis": "horizontal sous le phare droit",
                        }
                    ],
                },
            }
        ],
        SimpleNamespace(markdown_pages=[{"file": "scene.png", "image_analysis": reading}]),
    )
    text = _capture_cross_check(monkeypatch, images)
    assert "objet = scooter blanc; pièces = carénage droit\n" in text
    assert (
        "autre véhicule : objet = voiture rouge; pièces = pare-chocs avant; "
        "axe des stries = horizontal sous le phare droit" in text
    )
    assert (
        "véhicule = scooter, white" in text
        and "zone right_side (red streak under the seat)" in text
    )
    assert "autre véhicule : red car — white traces on front bumper" in text


def test_phase_one_sides_come_from_the_image_facts(monkeypatch) -> None:
    """Measured on the Niort photo: phase 1 named the Clio's rear-right corner rear left."""
    answer = {
        "authenticity_score": 0.9,
        "visible_damage": {
            "subject": "Clio bleue",
            "front_in_photo": "right",
            "viewpoint": "rear_left",
            "zones": [
                {
                    "description": "coin arrière avec le feu",
                    "face": "rear",
                    "face_position": "visible_side_corner",
                    "location": "rear_left",
                }
            ],
            "summary": "Feu arrière brisé.",
            "other_vehicles": [
                {
                    "subject": "208 grise",
                    "front_in_photo": "Left",
                    "zones": [
                        {"face": "front", "face_position": "visible_side_corner", "location": None}
                    ],
                }
            ],
        },
    }
    monkeypatch.setattr(
        openai_client, "chat_completion", lambda *_a, **_k: {"content": json.dumps(answer)}
    )
    fraud_settings = SimpleNamespace(vision_deployment_name="v", vision_model_name="v")
    result = _analyze_single_image(
        SimpleNamespace(openai=SimpleNamespace()), fraud_settings, {}, b"png", "scene.png",
        "automotive_claims", "01/12/2026",
    )

    damage = result["visible_damage"]
    assert damage["viewpoint"] == "rear_right"
    text = _visible_damage_text(damage)
    assert "vue = arrière droit; zones = arrière droit (coin arrière avec le feu)" in text
    assert "autre véhicule : objet = 208 grise; zones = avant gauche" in text
    assert _vehicle_observations(damage, "en") == [
        "Clio bleue — rear right (coin arrière avec le feu) — Feu arrière brisé.",
        "208 grise — front left",
    ]


def test_declaration_source_excludes_photo_descriptions() -> None:
    """The vision descriptions of the photos must not stand in for the customer's declaration."""
    pages = [
        {"file": "constat.pdf", "markdown": "Choc arrière droit au feu rouge"},
        {"file": "clio.JPG", "markdown": "# Analyse photo : arrière droit enfoncé"},
        {"file": "video.mp4", "markdown": "Image clé : pare-chocs"},
    ]
    with_report = SimpleNamespace(markdown_pages=pages, document_markdown="everything")
    photos_only = SimpleNamespace(markdown_pages=pages[1:], document_markdown="photos")
    legacy = SimpleNamespace(markdown_pages=None, document_markdown="legacy markdown")

    assert _declaration_source_text(with_report) == "Choc arrière droit au feu rouge"
    assert _declaration_source_text(photos_only) == ""
    assert _declaration_source_text(legacy) == "legacy markdown"
    legacy.files = [SimpleNamespace(filename="photo.HEIC")]
    assert _declaration_source_text(legacy) == ""


# Hold the visual evidence constant to measure interpretation of the account, not OCR or vision.
_PHOTO_OBSERVATIONS = {
    "niort": (
        "Citadine bleue : pare-chocs déformé à l’arrière droit, feu arrière droit cassé.",
        "Citadine gris argent : angle avant gauche frotté.",
        "a",
    ),
    "chauray": (
        "Scooter blanc : carénage arrière droit fendu, marques rouges sous la selle, rétro fissuré.",
        "Voiture rouge foncé : traces blanches sur le pare-chocs avant droit.",
        "b",
    ),
    "la-rochelle": (
        "Moto rouge : carter gauche éraflé, côté droit hors champ.",
        "Fourgonnette blanche : tôle enfoncée et marques foncées en bas des portes à gauche.",
        "b",
    ),
    "nantes": (
        "SUV jaune : porte avant gauche enfoncée, traces noires jusqu’à la porte arrière gauche.",
        "Citadine noire : peinture jaune sur l’angle avant gauche du pare-chocs.",
        "a",
    ),
}


@pytest.mark.integration
@pytest.mark.parametrize(
    "city,document",
    [
        (city, f"{kind}-{letter}")
        for city in _PHOTO_OBSERVATIONS
        for kind in ("declaration", "message")
        for letter in ("a", "b")
    ]
    + [("niort", "message-c")],
)
def test_live_motor_statement_against_fixed_observations(city, document):
    from pathlib import Path

    import fitz

    from app.agents.tools import _load_fraud_prompts
    from app.config import load_settings
    from app.languages import language_instruction

    settings = load_settings()
    if not settings.openai.endpoint:
        pytest.skip("Azure OpenAI is not configured")
    root = Path(__file__).resolve().parents[1]
    prompts = _load_fraud_prompts(str(root / "prompts"), brand=settings.brand_name)
    prompts["declaration_cross_check"]["system_prompt"] += "\n" + language_instruction("fr")
    with fitz.open(
        root / "frontend" / "public" / "demo" / "motor" / city / f"{document}.pdf"
    ) as pdf:
        text = pdf[0].get_text()
    main, other, compatible = _PHOTO_OBSERVATIONS[city]
    image = {
        "filename": "scene.png",
        "visible_damage": {"summary": main, "other_vehicles": [{"summary": other}]},
    }
    match = _cross_check_declaration(
        settings, settings.fraud_detection, prompts, [image], text, "automotive_claims"
    )["declaration_match"]
    if document == "message-c":
        assert match["overall_consistent"] is None and match["consistency_score"] is None
        assert match["clarification_questions"] and not match["discrepancies"]
    else:
        expected = document.endswith(compatible)
        assert match["overall_consistent"] is expected
        assert bool(match["discrepancies"]) is not expected
