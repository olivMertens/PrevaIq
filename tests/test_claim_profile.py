"""Claim profile: the declared perils are coded by the model, not matched with regexes."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app import claim_profile
from app.claim_profile import (
    build_claim_profile,
    claim_perils,
    ensure_claim_profile,
    normalize_profile,
    profile_is_current,
    weather_declared,
)


def _claim(persona="automotive_claims", **fields):
    return SimpleNamespace(
        id="claim-1",
        persona=persona,
        claim_profile=None,
        document_markdown="",
        extracted_fields={f"llm_extracted:{k}": {"value": v} for k, v in fields.items()},
    )


def test_unknown_codes_and_non_boolean_flags_are_dropped():
    profile = normalize_profile(
        {"perils": ["Hail", "meteor", "hail"], "repeat_loss": "yes", "fraud_mentioned": True}
    )
    assert profile == {
        "perils": ["hail"],
        "weather_related": True,  # a weather peril implies a weather-related claim
        "repeat_loss": False,
        "fraud_mentioned": True,
    }


def test_the_classifier_reads_the_declaration_and_the_profile_tracks_it(monkeypatch):
    seen = []

    def classify(text, settings):
        seen.append(text)
        return {**normalize_profile({"perils": ["collision"]}), "model": "nano"}

    monkeypatch.setattr(claim_profile, "_classify", classify)
    claim = _claim(NatureSinistre="Collision", DescriptionSinistre="Choc arrière, route sèche")

    assert ensure_claim_profile(claim, settings=None) is True
    assert seen == ["NatureSinistre: Collision\nDescriptionSinistre: Choc arrière, route sèche"]
    assert claim_perils(claim) == {"collision"} and not weather_declared(claim)
    assert ensure_claim_profile(claim, settings=None) is False  # still current: no new call

    claim.extracted_fields["llm_extracted:DescriptionSinistre"]["value"] = "Verglas"
    assert not profile_is_current(claim)
    assert ensure_claim_profile(claim, settings=None) is True and len(seen) == 2


def test_an_empty_declaration_is_profiled_without_a_model_call(monkeypatch):
    monkeypatch.setattr(claim_profile, "_classify", pytest.fail)

    profile = build_claim_profile(_claim(), settings=None)

    assert profile["source"] == "empty" and profile["perils"] == []


def test_non_claim_personas_get_no_profile(monkeypatch):
    monkeypatch.setattr(claim_profile, "_classify", pytest.fail)

    assert build_claim_profile(_claim("underwriting"), settings=None) is None
    assert ensure_claim_profile(_claim("underwriting"), settings=None) is False


def test_a_failed_classification_keeps_the_previous_profile(monkeypatch):
    def fail(*_args):
        raise TimeoutError("nano unavailable")

    monkeypatch.setattr(claim_profile, "_classify", fail)
    claim = _claim(NatureSinistre="Grêle")
    claim.claim_profile = {"perils": ["hail"], "declaration_hash": "old"}

    assert ensure_claim_profile(claim, settings=None) is False
    assert claim_perils(claim) == {"hail"}


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ({"status": "completed"}, True),
        ({"status": "under_investigation"}, True),  # seeded review status, already analyzed
        ({"status": "pending"}, False),  # nothing read yet
        ({"status": "extracted", "processing_status": "analyzing"}, False),  # job profiles it
        ({"status": "completed", "persona": "underwriting"}, False),
    ],
)
def test_backfill_candidates_are_read_claims_not_being_processed(item, expected):
    assert claim_profile.is_backfill_candidate({"persona": "automotive_claims", **item}) is expected


def test_backfill_refreshes_labels_codes_damage_and_survives_a_failing_claim(monkeypatch):
    from app import processing, storage
    from app.claims import api as claims_api

    claims = {
        "profiled": _claim(NatureSinistre="Grêle"),
        "coded": _claim(NatureSinistre="Collision"),
        "broken": _claim(NatureSinistre="Vol"),
    }
    for key, claim in claims.items():
        claim.id = key
    coded = claims["coded"]
    coded.claim_profile = {
        "perils": ["collision"],
        "declaration_hash": claim_profile.declaration_hash(claim_profile.declaration_text(coded)),
    }
    saved = {}

    def load(_root, app_id):
        if app_id == "broken":
            raise OSError("blob unavailable")
        return claims[app_id]

    def code_damage(app_md, _settings):
        if app_md.id != "coded":
            return False
        app_md.damage_codes = {"key": {"zone": "front"}}
        return True

    monkeypatch.setattr(
        storage,
        "list_applications",
        lambda _root: [
            {"id": key, "persona": "automotive_claims", "status": "completed"} for key in claims
        ],
    )
    monkeypatch.setattr(storage, "load_application", load)
    monkeypatch.setattr(
        storage, "save_application_metadata", lambda _r, md: saved.update({md.id: md})
    )
    monkeypatch.setattr(processing, "generate_context_labels", lambda md: ["labels"])
    monkeypatch.setattr(processing, "generate_context_tasks", lambda md: ["tasks"])
    monkeypatch.setattr(claims_api, "code_claim_damage", code_damage)
    monkeypatch.setattr(
        claim_profile, "_classify", lambda *_a: normalize_profile({"perils": ["hail"]})
    )
    settings = SimpleNamespace(app=SimpleNamespace(storage_root="unused"))

    assert claim_profile._backfill(settings, max_workers=2) == 2
    profiled = saved["profiled"]
    assert claim_perils(profiled) == {"hail"} and profiled.context_labels == ["labels"]
    # Profile already current: only the damage codes change, the labels are left alone.
    assert saved["coded"].damage_codes == {"key": {"zone": "front"}}
    assert claim_perils(saved["coded"]) == {"collision"}
    assert not hasattr(saved["coded"], "context_labels")
