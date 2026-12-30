"""Damage coding: free-text damage areas are coded once by the model, then priced."""

from __future__ import annotations

import json
from types import SimpleNamespace

from app.claims import damage_coding
from app.claims.api import _extract_damage_areas_from_metadata, code_claim_damage
from app.claims.damage_coding import normalize_codes
from app.claims.repair_costs import estimate_for_application

# The seeded BMW claim's areas, written in French before the analyses returned codes.
SEED_AREAS = [
    {"location": "Pare-chocs avant", "severity": "severe", "description": "Complètement détruit"},
    {"location": "Blocs optiques", "severity": "moderate", "description": "Les deux fissurés"},
    {"location": "front_left", "severity": "moderate", "parts": ["front_fender_left"]},
]
CODES = {
    "Pare-chocs avant": {"zone": "front", "parts": ["front_bumper"], "damage_types": ["crack"]},
    "Blocs optiques": {
        "zone": "front",
        "parts": ["headlight_left", "headlight_right"],
        "damage_types": ["crack"],
    },
}


def _claim(areas=SEED_AREAS):
    return SimpleNamespace(
        id="app-pp-auto-001",
        persona="automotive_claims",
        damage_codes=None,
        extracted_fields={"llm_extracted:Vehicule": {"value": "BMW Série 3 320d (2022)"}},
        llm_outputs={
            "damage_assessment": {
                "visual_damage_analysis": {"parsed": {"damage_areas": list(areas)}}
            }
        },
        markdown_pages=[],
    )


def _classifier(calls):
    def classify(areas, _settings, _budget):
        calls.append([area["location"] for area in areas])
        return [normalize_codes(CODES[area["location"]]) for area in areas]

    return classify


def test_free_text_areas_are_coded_once_then_priced(monkeypatch):
    calls = []
    monkeypatch.setattr(damage_coding, "_classify", _classifier(calls))
    claim = _claim()
    before = estimate_for_application(claim, _extract_damage_areas_from_metadata(claim, claim.id))
    assert len(before["unpriced_areas"]) == 2

    assert code_claim_damage(claim, settings=None) is True
    assert calls == [["Pare-chocs avant", "Blocs optiques"]]  # the coded area is not sent
    assert code_claim_damage(claim, settings=None) is False and len(calls) == 1

    areas = _extract_damage_areas_from_metadata(claim, claim.id)
    assert [area["location"] for area in areas] == ["front", "front", "front_left"]
    assert areas[1]["parts"] == ["headlight_left", "headlight_right"]
    assert areas[0]["damage_types"] == ["crack"]
    after = estimate_for_application(claim, areas)
    priced = {line["part"] for zone in after["zones"] for line in zone["lines"]}
    assert after["unpriced_areas"] == []
    assert {"front_bumper", "headlight_left", "headlight_right", "front_fender_left"} <= priced
    assert after["totals"]["damage"] > before["totals"]["damage"]


def test_coding_cannot_move_a_reported_impact_to_the_opposite_side(monkeypatch):
    claim = _claim([{"location": "rear_right", "description": "Feu cassé"}])
    monkeypatch.setattr(
        damage_coding,
        "_classify",
        lambda *_: [{"zone": "rear_left", "parts": ["tail_light_left"]}],
    )
    assert code_claim_damage(claim, settings=None)
    areas = _extract_damage_areas_from_metadata(claim, claim.id)
    assert areas[0]["location"] == "rear_right"
    estimate = estimate_for_application(claim, areas)
    assert estimate["review_reasons"] == ["side_conflict"]
    assert not estimate["priced"] and estimate["settlement"] is None


def test_a_failed_coding_stores_nothing_and_is_retried(monkeypatch):
    def fail(*_args):
        raise TimeoutError("nano unavailable")

    monkeypatch.setattr(damage_coding, "_classify", fail)
    claim = _claim()
    assert code_claim_damage(claim, settings=None) is False and claim.damage_codes is None

    calls = []
    monkeypatch.setattr(damage_coding, "_classify", _classifier(calls))
    assert code_claim_damage(claim, settings=None) is True and len(calls) == 1


def test_an_area_returned_without_parts_is_asked_once_more(monkeypatch):
    answers = [
        [CODES["Pare-chocs avant"], {"zone": "front"}],  # the headlights come back empty
        [CODES["Blocs optiques"]],
    ]
    calls = []

    def classify(areas, _settings, _budget):
        calls.append([area["location"] for area in areas])
        return [normalize_codes(code) for code in answers[len(calls) - 1]]

    monkeypatch.setattr(damage_coding, "_classify", classify)
    claim = _claim()

    assert code_claim_damage(claim, settings=None) is True
    assert calls == [["Pare-chocs avant", "Blocs optiques"], ["Blocs optiques"]]
    areas = _extract_damage_areas_from_metadata(claim, claim.id)
    assert areas[1]["parts"] == ["headlight_left", "headlight_right"]


def test_uncertain_message_is_not_retried_or_billed_as_a_part(monkeypatch):
    calls = []

    def classify(areas, *_):
        calls.append(areas)
        return [normalize_codes({"parts": ["tail_light_right"], "clarification_required": True})]

    monkeypatch.setattr(damage_coding, "_classify", classify)
    claim = _claim(
        [
            {"location": "rear_right", "description": "feu ? le mien ou le sien jsp"},
            {"location": "front_bumper", "parts": ["front_bumper"], "clarification_required": True},
            SEED_AREAS[2],
        ]
    )
    assert code_claim_damage(claim, settings=None)
    assert not code_claim_damage(claim, settings=None)
    assert len(calls) == 1 and len(calls[0]) == 1
    areas = _extract_damage_areas_from_metadata(claim, claim.id)
    for area in areas[:2]:
        assert area["clarification_required"] and not area["parts"]
    estimate = estimate_for_application(claim, areas)
    assert estimate["review_reasons"] == ["incomplete_damage"]
    assert [line["part"] for z in estimate["zones"] for line in z["lines"]] == ["front_fender_left"]
    assert estimate["settlement"] is None


def test_damage_coding_charges_analysis_budget_before_retry(monkeypatch):
    from app import openai_client
    from app.orchestration import StageBudget

    calls = []

    def classify(settings, messages, **kwargs):
        calls.append(kwargs["timeout"])
        return {"content": '{"areas":[]}', "usage": {"total_tokens": 50}}

    monkeypatch.setattr(openai_client, "chat_completion", classify)
    settings = SimpleNamespace(openai=SimpleNamespace(get_deployment=lambda key: (key, key)))
    budget = StageBudget("analysis", max_seconds=10, max_tokens=50)
    assert code_claim_damage(_claim(), settings, budget)
    assert budget.tokens_used == 50 and budget.skipped == ["damage_coding.retry"]
    assert not code_claim_damage(_claim(), settings, budget)
    assert len(calls) == 1 and 0 < calls[0] <= 10


def test_codes_of_areas_a_new_analysis_replaced_are_dropped(monkeypatch):
    calls = []
    monkeypatch.setattr(damage_coding, "_classify", _classifier(calls))
    claim = _claim()
    code_claim_damage(claim, settings=None)

    claim.llm_outputs["damage_assessment"]["visual_damage_analysis"]["parsed"]["damage_areas"] = [
        SEED_AREAS[1]
    ]
    assert code_claim_damage(claim, settings=None) is True
    assert len(claim.damage_codes) == 1 and len(calls) == 1


def test_unknown_codes_are_dropped_and_damage_types_ordered():
    raw = {
        "zone": "avant",
        "parts": ["hood", "spoiler"],
        "damage_types": ["scratch", "rust", "dent"],
    }
    assert normalize_codes(raw) == {
        "zone": "unknown",
        "parts": ["hood"],
        "damage_types": ["dent", "scratch"],
    }


def test_a_corner_zone_with_parts_on_both_sides_becomes_the_whole_end():
    both = {"zone": "front_left", "parts": ["front_fender_left", "front_fender_right"]}
    one = {"zone": "rear_right", "parts": ["tail_light_right", "rear_bumper"]}
    assert normalize_codes(both)["zone"] == "front"
    assert normalize_codes(one)["zone"] == "rear_right"


def test_other_personas_are_not_coded(monkeypatch):
    monkeypatch.setattr(damage_coding, "_classify", lambda *_a: 1 / 0)
    claim = _claim()
    claim.persona = "habitation_claims"
    assert code_claim_damage(claim, settings=None) is False


def test_existing_coder_uses_insured_catalogue_and_invalidates_cache_on_type_change(monkeypatch):
    from app import openai_client

    claim = _claim([{"location": "right_side", "description": "Levier droit cassé"}])
    claim.extracted_fields = {"VehicleType": {"value": "motorcycle"}}
    calls = []

    def classify(settings, messages, **kwargs):
        payload = json.loads(messages[1]["content"])
        assert "front_door_right" not in payload["allowed_parts"]
        calls.append(payload["vehicle_type"])
        return {
            "content": json.dumps(
                {
                    "areas": [
                        {
                            "id": "1",
                            "zone": "right_side",
                            "parts": ["lever_right", "front_door_right"],
                            "operation": "replace",
                        }
                    ]
                }
            )
        }

    monkeypatch.setattr(openai_client, "chat_completion", classify)
    settings = SimpleNamespace(openai=SimpleNamespace(get_deployment=lambda key: (key, key)))
    assert code_claim_damage(claim, settings)
    assert not code_claim_damage(claim, settings)
    [area] = _extract_damage_areas_from_metadata(claim, claim.id)
    assert area["parts"] == ["lever_right"] and area["repair_method"] == "replace"
    claim.extracted_fields["VehicleType"]["value"] = "scooter"
    assert code_claim_damage(claim, settings)
    [area] = _extract_damage_areas_from_metadata(claim, claim.id)
    assert area["parts"] == []
    assert calls == ["motorcycle", "scooter", "scooter"]
    assert estimate_for_application(claim, [area])["settlement"] is None
