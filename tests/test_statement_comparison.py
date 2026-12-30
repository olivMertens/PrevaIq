"""Cross-claim comparisons are a reading aid, not a new fact in either claim."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import fitz
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.claim_profile import declaration_hash, declaration_text
from app.claims import api, statement_comparison
from app.config import load_settings
from app.openai_client import OpenAIClientError
from app.storage import ApplicationMetadata, StoredFile

URL = "/api/claims/clio/compare-statements"
PAIR = {"other_claim_id": "peugeot", "language": "de-CH"}


@pytest.fixture
def pair(monkeypatch, tmp_path):
    settings = load_settings()
    settings.app.storage_root = str(tmp_path)
    monkeypatch.setattr(api, "load_settings", lambda: settings)
    claims = {}
    for key, hour, parties, account in (
        ("clio", "15h20", "Maëlle / tiers Luc", "il etait arreté\nderriere moi.\nfeu ARD cassé."),
        ("peugeot", "vers 15h22", "Luc / tiers Maëlle", "ma 208 avançait encore.\npas vu le feu."),
    ):
        claims[key] = ApplicationMetadata(
            key,
            "2026-04-23",
            f"client-{key}",
            "completed",
            [StoredFile("message.pdf", "message.pdf"), StoredFile("scene.png", "scene.png")],
            "automotive_claims",
            document_markdown="Merged text with a photo caption",
            markdown_pages=[
                {
                    "file": "message.pdf",
                    "markdown": f"23/04\n{hour}\nNiort, avenue de Paris\n{parties}\n{account}",
                },
                {"file": "scene.png", "markdown": "Image caption"},
            ],
            extracted_fields={"message.pdf:NumeroSinistre": {"value": f"SIN-{key}"}},
            fraud_analysis={"summary": "Stored fraud assessment"},
            llm_outputs={"decision": {"decision": "pending"}},
            context_tasks=[{"task": "Get estimate"}],
        )
    monkeypatch.setattr(api, "load_application", lambda root, key: claims.get(key))
    monkeypatch.setattr(
        api, "save_application_metadata", lambda *_: pytest.fail("Unexpected write"), raising=False
    )
    monkeypatch.setattr(
        "app.storage.save_application_metadata", lambda *_: pytest.fail("Unexpected write")
    )
    app = FastAPI()
    app.include_router(api.router)
    return TestClient(app), claims


@pytest.fixture
def findings(monkeypatch):
    items = [
        {
            "topic": topic,
            "status": status,
            "first": [f"A{i}"],
            "second": [f"B{i}"],
        }
        for i, (topic, status) in enumerate(
            [
                ("date", "agreement"),
                ("time", "compatible"),
                ("location", "agreement"),
                ("parties", "agreement"),
            ],
            1,
        )
    ]
    unknown = {"state": "unknown", "refs": []}
    no_contact = {"own": "unknown", "other": "unknown", "refs": []}
    response = {
        "first": {
            "insured": "Maëlle",
            "plate": None,
            "vehicle": None,
            "own": unknown,
            "other": {"state": "stopped", "refs": ["A5", "A6"]},
            "contact": no_contact,
            "photo": unknown,
            "inspections": [
                {
                    "vehicle": "own",
                    "part": "light",
                    "zone": "rear_right",
                    "state": "damaged",
                    "refs": ["A7"],
                }
            ],
        },
        "second": {
            "insured": "Luc",
            "plate": None,
            "vehicle": "208",
            "own": {"state": "forward", "refs": ["B5"]},
            "other": unknown,
            "contact": no_contact,
            "photo": unknown,
            "inspections": [
                {
                    "vehicle": "other",
                    "part": "light",
                    "zone": "unknown",
                    "state": "not_checked",
                    "refs": ["B6"],
                }
            ],
        },
        "findings": items,
    }

    def model(settings, messages, **kwargs):
        sources = messages[1]["content"]
        assert "caption" not in sources and "Stored fraud" not in sources
        return {"content": json.dumps(response)}

    monkeypatch.setattr(statement_comparison, "chat_completion", model)
    return response


def test_conflict_does_not_override_incident_match_or_either_claim(pair, findings):
    client, claims = pair
    original = deepcopy(claims)
    response = client.post(URL, json=PAIR)
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    result = response.json()
    assert result["match"] == "possible"
    assert [row["topic"] for row in result["anchors"]] == ["date", "time", "location", "parties"]
    movement, damage = result["observations"]
    assert damage["status"] == "unclear" and "nicht geprüft" in damage["reading"]
    assert damage["first"] == ["feu ARD cassé."] and damage["second"] == ["pas vu le feu."]
    assert movement["first"] == ["il etait arreté derriere moi."]
    assert movement["second"] == ["ma 208 avançait encore."]
    assert movement["status"] == "conflict" and "208: Stand das Fahrzeug" in movement["reading"]
    assert claims == original


@pytest.mark.parametrize(
    "state,answer,status",
    [
        ("unknown", "", "unclear"),
        ("intact", "son feu ARD intact.", "conflict"),
        ("damaged", "son feu ARD est abîmé.", "agreement"),
    ],
)
def test_missing_observation_is_not_a_denial(pair, findings, state, answer, status):
    client, claims = pair
    page = claims["peugeot"].markdown_pages[0]
    page["markdown"] = page["markdown"].replace("pas vu le feu.", answer)
    inspections = findings["second"]["inspections"]
    if answer:
        inspections[0].update(state=state, zone="rear_right")
    else:
        inspections.clear()
    damage = client.post(URL, json=PAIR).json()["observations"][-1]
    assert damage["status"] == status
    assert damage["second"] == ([answer] if answer else [])


@pytest.mark.parametrize("changes", [{"vehicle": "own"}, {"zone": "rear_left"}, {"part": "bumper"}])
def test_different_vehicles_sides_or_components_are_not_corroboration(pair, findings, changes):
    findings["second"]["inspections"][0].update({"state": "intact", "zone": "rear_right"} | changes)
    rows = pair[0].post(URL, json=PAIR).json()["observations"]
    damage = [item for item in rows if item["topic"] == "damage"]
    assert len(damage) == 2
    assert all(
        item["status"] == "unclear" and not (item["first"] and item["second"]) for item in damage
    )


def test_no_inspection_of_a_light_is_not_a_statement_about_the_bumper(pair, findings):
    pair[1]["clio"].markdown_pages[0]["markdown"] += "\nPC rayé."
    first = findings["first"]["inspections"]
    first.insert(0, {**first[0], "part": "bumper", "refs": ["A8"]})
    _, bumper, light = pair[0].post(URL, json=PAIR).json()["observations"]
    assert bumper["first"] == ["PC rayé."] and bumper["second"] == []
    assert light["first"] == ["feu ARD cassé."] and light["second"] == ["pas vu le feu."]
    assert "nicht geprüft" in light["reading"] and "nicht geprüft" not in bumper["reading"]


@pytest.mark.parametrize(
    "locale,bumper,date",
    [
        ("de", "Stoßfänger", "Datumsangaben"),
        ("de-CH", "Stossfänger", "Datumsangaben"),
        ("en", "bumper", "dates"),
        ("fr", "pare-chocs", "dates"),
    ],
)
def test_report_localizes_component_codes_and_anchors_not_source_quotes(
    pair, findings, locale, bumper, date
):
    pair[1]["clio"].markdown_pages[0]["markdown"] += "\nPC rayé."
    parts = findings["first"]["inspections"]
    parts.append({**parts[0], "part": "bumper", "refs": ["A8"]})
    result = pair[0].post(URL, json=PAIR | {"language": locale}).json()
    assert date in result["anchors"][0]["reading"]
    row = next(item for item in result["observations"] if bumper in item["reading"])
    assert row["first"] == ["PC rayé."] and row["second"] == []


def test_uncatalogued_components_at_the_same_corner_are_not_matched(pair, findings):
    for side in ("first", "second"):
        findings[side]["inspections"][0].update(part="other", state="damaged", zone="rear_right")
    rows = pair[0].post(URL, json=PAIR).json()["observations"]
    damage = [row for row in rows if row["topic"] == "damage"]
    assert len(damage) == 2
    assert all(
        row["status"] == "unclear" and not (row["first"] and row["second"]) for row in damage
    )


def test_generic_motion_does_not_contradict_forward_motion(pair, findings):
    page = pair[1]["clio"].markdown_pages[0]
    page["markdown"] = page["markdown"].replace("il etait arreté", "il roulait")
    findings["first"]["other"]["state"] = "moving"
    motion = pair[0].post(URL, json=PAIR).json()["observations"][0]
    assert motion["status"] == "compatible" and motion["topic"] == "movement"


@pytest.mark.parametrize(
    "state,description,status",
    [
        ("after_move", "Photo une fois garés.", "agreement"),
        ("before_move", "Une photo avant de démarrer.", "unclear"),
        ("unknown", "", "unclear"),
    ],
)
def test_photo_order_cannot_turn_a_motion_conflict_into_a_shared_sequence(
    pair, findings, state, description, status
):
    client, claims = pair
    claims["clio"].markdown_pages[0]["markdown"] += "\nPhoto après déplacement."
    claims["peugeot"].markdown_pages[0]["markdown"] += f"\n{description}"
    findings["first"]["photo"] = {"state": "after_move", "refs": ["A8"]}
    findings["second"]["photo"] = {"state": state, "refs": ["B7"] if description else []}
    rows = client.post(URL, json=PAIR).json()["observations"]
    motion = next(row for row in rows if row["topic"] == "movement")
    timing = next(row for row in rows if row["topic"] == "sequence")
    assert motion["status"] == "conflict" and timing["status"] == status
    assert timing["first"] == ["Photo après déplacement."]
    assert timing["second"] == ([description] if description else [])
    if status == "agreement":
        assert "belegen nicht" in timing["reading"]


def test_same_author_overrides_a_model_match_even_with_both_names_on_both_forms(pair, findings):
    findings["second"]["insured"] = "Maëlle"
    result = pair[0].post(URL, json=PAIR).json()
    assert result["match"] == "insufficient" and not result["observations"]
    assert result["anchors"][-1]["status"] == "unclear"


def test_name_and_plate_of_one_person_are_not_reciprocal_identifiers(pair, findings):
    findings["second"].update(insured=None, plate="GE-274-VP")
    for claim in pair[1].values():
        claim.markdown_pages[0]["markdown"] += "\nMaëlle GE-274-VP"
    result = pair[0].post(URL, json=PAIR).json()
    assert result["match"] == "insufficient" and not result["observations"]


def test_names_must_be_distinct_whole_identifiers_in_the_cited_parties(pair, findings):
    client, claims = pair
    findings["first"]["insured"] = "Luc Martin"
    findings["second"]["insured"] = "Luc Martinet"
    for key, old, new in (
        ("clio", "Maëlle / tiers Luc", "Luc Martin / tiers Luc Martinet"),
        ("peugeot", "Luc / tiers Maëlle", "Luc Martinet"),
    ):
        page = claims[key].markdown_pages[0]
        page["markdown"] = page["markdown"].replace(old, new)
    claims["peugeot"].markdown_pages[0]["markdown"] += "\nTémoin : Luc Martin."
    result = client.post(URL, json=PAIR).json()
    assert result["match"] == "insufficient" and not result["observations"]


def test_reformatted_plate_does_not_make_a_second_vehicle(pair, findings):
    findings["first"]["plate"] = "GE-274-VP"
    findings["second"]["plate"] = "ge274vp"
    result = pair[0].post(URL, json=PAIR).json()
    assert result["match"] == "insufficient" and not result["observations"]


@pytest.mark.parametrize("malformed,status", [(1, 200), (2, 502)])
def test_a_reply_outside_the_schema_gets_one_more_reading(
    pair, findings, monkeypatch, malformed, status
):
    calls = []
    broken = deepcopy(findings)
    broken["first"]["other"] = "rear_right"

    def model(settings, messages, **kwargs):
        calls.append(kwargs)
        return {"content": json.dumps(broken if len(calls) <= malformed else findings)}

    monkeypatch.setattr(statement_comparison, "chat_completion", model)
    assert pair[0].post(URL, json=PAIR).status_code == status
    assert len(calls) == 2


@pytest.mark.parametrize("first_name,match", [("Maëlle", "possible"), ("Maël", "insufficient")])
def test_form_parties_name_each_driver_by_last_and_first_name(pair, findings, first_name, match):
    client, claims = pair
    for key, line in (
        ("clio", f"Nom Verdier Prénom {first_name} / tiers Nom Gautier Prénom Luc"),
        ("peugeot", "Nom Gautier Prénom Luc / tiers Nom Verdier Prénom Maëlle"),
    ):
        page = claims[key].markdown_pages[0]
        page["markdown"] = page["markdown"].replace(page["markdown"].splitlines()[3], line)
    findings["first"]["insured"] = "Maëlle Verdier"
    findings["second"]["insured"] = "Luc Gautier"
    assert client.post(URL, json=PAIR).json()["match"] == match


@pytest.mark.parametrize("vehicle,status", [("Renault Clio", 200), ("Renault Megane", 502)])
def test_a_form_names_make_and_model_in_separate_fields(pair, findings, vehicle, status):
    client, claims = pair
    claims["clio"].markdown_pages[0]["markdown"] += "\nMarque Renault\nModèle Clio"
    findings["first"]["vehicle"] = vehicle
    response = client.post(URL, json=PAIR)
    assert response.status_code == status
    if status == 200:
        readings = [row["reading"] for row in response.json()["observations"]]
        assert any(reading.startswith("Renault Clio") for reading in readings), readings


@pytest.mark.parametrize(
    "zone,expected",
    [
        ("rear_right", "agreement"),
        ("rear", "compatible"),
        ("rear_left", "conflict"),
        ("front_right", "conflict"),
        ("unknown", "unclear"),
    ],
)
def test_contact_compares_each_vehicles_own_sides(pair, findings, zone, expected):
    client, claims = pair
    claims["clio"].markdown_pages[0]["markdown"] += "\nMon ARD contre son AVG."
    claims["peugeot"].markdown_pages[0]["markdown"] += f"\nMy front left hit the {zone}."
    findings["first"]["contact"] = {"own": "rear_right", "other": "front_left", "refs": ["A8"]}
    findings["second"]["contact"] = {"own": "front_left", "other": zone, "refs": ["B7"]}
    rows = client.post(URL, json=PAIR).json()["observations"]
    contact = next(row for row in rows if row["topic"] == "contact")
    assert contact["status"] == expected
    if expected == "agreement":
        assert "hinten rechts" in contact["reading"] and "vorne links" in contact["reading"]


@pytest.mark.parametrize(
    "status,match", [("unclear", "insufficient"), ("conflict", "incompatible")]
)
def test_uncertain_or_different_incidents_do_not_expose_accident_discrepancies(
    pair, findings, status, match
):
    parties = findings["findings"][3]
    parties["status"] = status
    if status == "unclear":
        parties["second"] = []
    result = pair[0].post(URL, json=PAIR).json()
    assert result["match"] == match and result["observations"] == []


@pytest.mark.parametrize(
    "invalid",
    [
        "missing_anchor",
        "duplicate",
        "one_sided",
        "invented",
        "swapped",
        "damage",
        "contact",
        "sequence",
        "uncited_photo",
        "generated_narrative",
        "uncoded_part",
        "wrong_contact",
        "no_support",
    ],
)
def test_unsupported_readings_are_rejected(pair, findings, invalid):
    items = findings["findings"]
    if invalid == "missing_anchor":
        items.pop(0)
    elif invalid == "duplicate":
        items.append(items[0])
    elif invalid in ("damage", "contact", "sequence"):
        items[0]["topic"] = invalid
    elif invalid == "uncited_photo":
        findings["first"]["photo"] = {"state": "after_move", "refs": []}
    elif invalid == "generated_narrative":
        items[3]["reading"] = "Made-up sequence presented as a shared fact"
    elif invalid == "uncoded_part":
        findings["first"]["inspections"][0]["part"] = "phare à remplacer"
    elif invalid == "wrong_contact":
        findings["first"]["contact"] = {"own": "rear", "other": "front", "refs": ["B5"]}
    elif invalid == "no_support":
        findings["second"]["inspections"][0]["refs"] = []
    else:
        items[0]["first"] = {"one_sided": [], "invented": ["A999"], "swapped": ["B5"]}[invalid]
    response = pair[0].post(URL, json=PAIR)
    assert (
        response.status_code == 502 and response.json()["detail"]["code"] == "unverified_comparison"
    )


def test_only_two_distinct_available_motor_statements_reach_the_model(pair, monkeypatch):
    client, claims = pair
    monkeypatch.setattr(
        statement_comparison,
        "chat_completion",
        lambda *_a, **_kw: pytest.fail("Unexpected model call"),
    )
    for body, status in (
        ({"language": "es"}, 400),
        ({"other_claim_id": "bad/id"}, 400),
        ({"other_claim_id": "absent"}, 404),
        ({"other_claim_id": "clio"}, 409),
        ({"declaration_text": "Other account"}, 422),
    ):
        assert client.post(URL, json=PAIR | body).status_code == status
    first, second = claims.values()
    claims["alias"] = second
    assert client.post(URL, json={"other_claim_id": "alias"}).status_code == 404
    for changes, code in (
        ({"persona": "habitation_claims"}, "claim_not_found"),
        ({"processing_status": "extracting"}, "statement_required"),
        ({"markdown_pages": None}, "statement_required"),
        ({"markdown_pages": [second.markdown_pages[-1]]}, "statement_required"),
        ({"external_reference": first.external_reference}, "same_claim"),
        ({"extracted_fields": {"ClaimNumber": "SIN-CLIO"}}, "same_claim"),
        ({"markdown_pages": first.markdown_pages}, "same_claim"),
    ):
        with monkeypatch.context() as patch:
            for name, value in changes.items():
                patch.setattr(second, name, value)
            assert client.post(URL, json=PAIR).json()["detail"]["code"] == code
    second.claim_profile = {
        "has_statement": False,
        "declaration_hash": declaration_hash(declaration_text(second)),
    }
    assert client.post(URL, json=PAIR).json()["detail"]["code"] == "statement_required"


def test_model_outage_is_not_reported_as_agreement(pair, monkeypatch):
    def unavailable(*args, **kwargs):
        raise OpenAIClientError("upstream detail")

    monkeypatch.setattr(statement_comparison, "chat_completion", unavailable)
    response = pair[0].post(URL, json=PAIR)
    assert response.status_code == 503 and response.json() == {
        "detail": {"code": "comparison_unavailable"}
    }


@pytest.mark.integration
@pytest.mark.parametrize(
    "first,second,expected",
    [
        ("niort/message-a", "niort/message-208", "possible"),
        ("niort/message-208", "niort/message-a", "possible"),
        ("niort/message-a", "chauray/message-b", "incompatible"),
        ("niort/message-a", "niort/message-b", "insufficient"),
    ],
)
def test_live_motor_comparison(first, second, expected):
    from scripts.generate_motor_photo_cases import DIRECTORY

    settings = load_settings().openai
    if not settings.endpoint:
        pytest.skip("Azure OpenAI is not configured")
    texts = []
    for name in (first, second):
        with fitz.open(DIRECTORY / f"{name}.pdf") as pdf:
            texts.append(pdf[0].get_text())
    result = statement_comparison.compare_statements(settings, *texts, "fr")
    assert result.match == expected, result.anchors
    if expected != "possible":
        assert not result.observations
        return
    assert result.anchors[1].status == "compatible"
    conflicts = [row for row in result.observations if row.status == "conflict"]
    assert [row.topic for row in conflicts] == ["movement"], result.observations
    movement = conflicts[0]
    assert "208" in movement.reading
    for name, citations in zip((first, second), (movement.first, movement.second), strict=True):
        assert ("avançait encore" if "208" in name else "il etait arreté") in " ".join(citations)
    assert any(
        row.topic == "movement" and row.status == "agreement" and "reculait" in row.reading
        for row in result.observations
    ), result.observations
    contact = next(row for row in result.observations if row.topic == "contact")
    assert contact.status == "agreement" and "arrière droit" in contact.reading
    assert "avant gauche" in contact.reading
    photo = next(row for row in result.observations if row.topic == "sequence")
    assert photo.status == "agreement" and "après le déplacement" in photo.reading
    lights = [
        row for row in result.observations if row.topic == "damage" and "feu" in row.reading.lower()
    ]
    assert len(lights) == 1 and lights[0].status == "unclear", result.observations
    assert not any(
        row.topic == "damage" and (row.status == "agreement" or "208" in row.reading)
        for row in result.observations
    ), result.observations
    for name, citations in zip((first, second), (lights[0].first, lights[0].second), strict=True):
        assert ("pas regardé" if "208" in name else "feu ARD cassé") in " ".join(citations)


@pytest.mark.integration
@pytest.mark.parametrize("order", [("maelle", "luc"), ("luc", "maelle")])
def test_live_constaquick_forms_are_compared(order):
    """Constaquick PDFs repeat each fact in boxes, sketch, account and annexes."""
    settings = load_settings().openai
    if not settings.endpoint:
        pytest.skip("Azure OpenAI is not configured")
    demo = Path(__file__).resolve().parents[1] / "frontend" / "public" / "demo"
    manifest = json.loads((demo / "constaquick" / "manifest.json").read_text(encoding="utf-8"))
    texts = {}
    for declaration in manifest["declarations"]:
        pdf = next(f for f in declaration["files"] if f["kind"] == "declaration")
        with fitz.open(demo / pdf["path"]) as document:
            texts[declaration["id"].split("-")[0]] = "\n".join(page.get_text() for page in document)
    result = statement_comparison.compare_statements(settings, *(texts[n] for n in order), "fr")
    assert result.match == "possible", result.anchors
    conflicts = [row for row in result.observations if row.status == "conflict"]
    assert [row.topic for row in conflicts] == ["movement"], result.observations
    assert "208" in conflicts[0].reading
    contact = next(row for row in result.observations if row.topic == "contact")
    assert contact.status == "agreement" and "arrière droit" in contact.reading
