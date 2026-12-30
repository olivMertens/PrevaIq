"""Structured vehicle photo analysis: Content Understanding analyzer and vision fallback."""

from __future__ import annotations

import copy
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app import content_understanding_client as cu_client
from app import vehicle_photo_analysis as photos
from app.config import ContentUnderstandingSettings


def _string(value: str) -> dict:
    return {"type": "string", "valueString": value}


def _cu_payload() -> dict:
    area = {
        "location": _string("Rear-Right"),
        "damageTypes": {"type": "array", "valueArray": [_string("dent"), _string("rust")]},
        "severity": _string("moderate"),
        "impactHeight": _string("low"),
        "forceDirection": _string("sideways"),
        "components": {"type": "array", "valueArray": [_string("rear bumper")]},
        "paintTransfer": _string("grey"),
        "description": _string("Rear bumper pushed in."),
    }
    fields = {
        "Viewpoint": _string("rear_right"),
        "DamageDetected": {"type": "boolean", "valueBoolean": True},
        "DamageAreas": {
            "type": "array",
            "valueArray": [{"type": "object", "valueObject": area}],
        },
        "Unexpected": _string("ignored"),
    }
    return {"result": {"contents": [{"kind": "document", "fields": fields}]}}


def test_content_understanding_result_is_unwrapped_and_coerced_to_the_schema() -> None:
    analysis = photos.from_content_understanding(_cu_payload(), "autoClaimsImageAnalyzer")

    fields = analysis["fields"]
    assert analysis["source"] == "content-understanding"
    assert fields["Viewpoint"] == "rear_right"
    assert fields["DamageDetected"] is True
    assert "Unexpected" not in fields
    [area] = fields["DamageAreas"]
    # Codes are normalized, unknown codes dropped or mapped to "unknown".
    assert area["location"] == "rear_right"
    assert area["damageTypes"] == ["dent"]
    assert area["forceDirection"] == "unknown"
    assert area["components"] == ["rear bumper"]
    assert photos.from_content_understanding({"result": {"contents": [{}]}}, "a") is None


@pytest.mark.parametrize(
    ("language", "heading", "dent"),
    [
        ("fr", "# Analyse photo : clio.jpg", "enfoncement (`dent`)"),
        ("de-CH", "# Fotoanalyse: clio.jpg", "Delle (`dent`)"),
    ],
)
def test_photo_page_is_written_in_one_language(language, heading, dent) -> None:
    analysis = photos.from_content_understanding(_cu_payload(), "autoClaimsImageAnalyzer")
    analysis["language"] = language

    markdown = photos.render_markdown(analysis, "clio.jpg")

    assert markdown.startswith(heading)
    assert dent in markdown


def test_summary_lists_every_damage_type_with_the_physics() -> None:
    analysis = photos.from_content_understanding(_cu_payload(), "autoClaimsImageAnalyzer")
    analysis["fields"]["DamageAreas"][0]["damageTypes"] = ["dent", "scratch"]

    summary = photos.damage_summary_text(analysis)

    assert summary.startswith("vue = rear_right")
    assert "zone rear_right (dent; scratch; moderate; hauteur low" in summary
    assert "transfert : grey" in summary


def test_scooter_evidence_reaches_vision_schema_and_text_only_cross_check():
    payload = _cu_payload()
    fields = payload["result"]["contents"][0]["fields"]
    fields["VehicleType"] = _string("scooter")
    area = fields["DamageAreas"]["valueArray"][0]["valueObject"]
    area["parts"] = {"valueArray": [_string("fairing_right"), _string("wheel_rear")]}
    reading = photos.from_content_understanding(payload, "autoClaimsImageAnalyzer")
    summary = photos.damage_summary_text(reading)
    assert "scooter" in summary and "fairing_right" in summary and "wheel_rear" in summary
    prompt = photos.vision_prompt("PrevaIQ", "fr")
    assert all(code in prompt for code in ["scooter", "motorcycle", "fairing_right", "lever_left"])


def test_vision_answer_that_is_not_json_is_kept_as_text() -> None:
    settings = SimpleNamespace(openai=SimpleNamespace(model_name="m"), brand_name="PrevaIQ")
    with patch.object(photos, "chat_completion", return_value={"content": "Bumper dented"}):
        markdown, analysis = photos.describe_with_vision_model(settings, b"jpeg", "a.jpg", "fr")

    assert analysis is None
    assert markdown == "# Analyse photo : a.jpg\n\nBumper dented"


@pytest.mark.parametrize(
    ("front", "face", "position", "location", "expected"),
    [
        # Niort: rear three-quarter view, hidden front at the right of the photo.
        ("right", "rear", "visible_side_corner", "rear_left", "rear_right"),
        ("left", "front", "visible_side_corner", "front_right", "front_left"),
        ("left", "rear", "far_corner", "rear_left", "rear_right"),
        ("toward_camera", "front", "photo_left", "front_left", "front_right"),
        ("away_from_camera", "rear", "photo_left", "rear_right", "rear_left"),
        ("right", "side", "unknown", "front_left", "front_right"),
        ("left", "side", "unknown", "right_side", "left_side"),
        ("right", "rear", "middle", "rear_left", "rear"),
        # Contradictory facts (a corner next to a flank, but no flank): the zone is kept.
        ("toward_camera", "front", "visible_side_corner", "front_right", "front_right"),
    ],
)
def test_damage_side_is_derived_from_what_the_photo_shows(
    front, face, position, location, expected
) -> None:
    assert photos.oriented_zone(front, face, position, location) == expected


def test_vision_reading_takes_its_sides_from_the_image_facts() -> None:
    """Measured on the Niort photo: CU and the vision model both read rear-right as rear_left."""
    answer = {
        "FrontInPhoto": "right",
        "Viewpoint": "rear_left",
        "DamageAreas": [
            {
                "face": "rear",
                "facePosition": "visible_side_corner",
                "location": "rear_left",
                "parts": ["rear_bumper", "tail_light_left", "rear_quarter_left"],
                "components": ["tail_light_left", "rear bumper"],
            }
        ],
        "OtherVehicles": [
            {
                "subject": "silver 208",
                "frontInPhoto": "left",
                "damageFace": "front",
                "damagePosition": "visible_side_corner",
                "damageLocation": "front_right",
            }
        ],
    }
    settings = SimpleNamespace(openai=SimpleNamespace(model_name="m"), brand_name="PrevaIQ")
    with patch.object(photos, "chat_completion", return_value={"content": json.dumps(answer)}):
        _, analysis = photos.describe_with_vision_model(settings, b"jpeg", "scene.png", "fr")

    fields = analysis["fields"]
    assert fields["Viewpoint"] == "rear_right"
    [area] = fields["DamageAreas"]
    assert area["location"] == "rear_right"
    assert area["parts"] == ["rear_bumper", "tail_light_right", "rear_quarter_right"]
    assert area["components"] == ["tail_light_right", "rear bumper"]
    summary = photos.damage_summary_text(analysis, include_others=True)
    assert "autre véhicule : silver 208 — zone front_left" in summary


def test_reading_without_image_facts_keeps_its_sides() -> None:
    """Analyses stored before the image facts keep the sides the model gave."""
    fields = {
        "Viewpoint": "rear_left",
        "DamageAreas": [{"location": "rear_left", "parts": ["tail_light_right"]}],
        "OtherVehicles": [{"subject": "car", "damageLocation": "front_right"}],
    }

    assert photos.orient_fields(copy.deepcopy(fields)) == fields


@pytest.mark.parametrize(
    ("front", "flank", "viewpoint", "contradict"),
    [
        # Measured with Content Understanding: Niort (rear view, front at the right) and the
        # Clio of degats-a.jpg each had one of the two facts wrong.
        ("right", "photo_left", "rear_right", True),
        ("left", "photo_right", "rear_left", True),
        ("right", "photo_right", "rear_right", False),
        ("left", "photo_right", "front_left", False),
        ("right", "photo_right", "front_right", True),
        ("left", "photo_right", "left_side", False),
        ("right", "none", "rear_right", False),
        ("toward_camera", "photo_left", "front", False),
    ],
)
def test_front_and_flank_facts_that_disagree_are_detected(
    front, flank, viewpoint, contradict
) -> None:
    fields = {"FrontInPhoto": front, "FlankInPhoto": flank, "Viewpoint": viewpoint}
    assert photos.sides_contradict(fields) is contradict


def test_vision_damage_types_given_as_text_are_split_and_ordered() -> None:
    """Measured: the vision model sometimes returns the types as one string, which was lost."""
    answer = (
        '{"DamageAreas": [{"location": "rear right", "damageTypes": "scratch, dent, scratch"}]}'
    )
    settings = SimpleNamespace(openai=SimpleNamespace(model_name="m"), brand_name="PrevaIQ")
    with patch.object(photos, "chat_completion", return_value={"content": answer}):
        markdown, analysis = photos.describe_with_vision_model(settings, b"jpeg", "a.jpg", "fr")

    [area] = analysis["fields"]["DamageAreas"]
    assert area["location"] == "rear_right"
    assert area["damageTypes"] == ["dent", "scratch"]
    assert markdown.startswith("# Analyse photo : a.jpg")


@pytest.fixture
def cu_settings():
    cu_client._IMAGE_ANALYZER_STATE.clear()
    yield ContentUnderstandingSettings(
        endpoint="https://cu.example", api_key=None, analyzer_id="prebuilt-layout"
    )
    cu_client._IMAGE_ANALYZER_STATE.clear()


def _ensure(settings) -> bool:
    return cu_client.ensure_image_analyzer(settings, "photos", {"fields": {}}, "3", "Photos")


def test_analyzer_with_the_current_schema_version_is_not_replaced(cu_settings) -> None:
    current = {"status": "ready", "tags": {"schemaVersion": "3"}}
    with (
        patch.object(cu_client, "get_analyzer", return_value=current),
        patch.object(cu_client, "_put_image_analyzer") as put,
    ):
        assert _ensure(cu_settings) and _ensure(cu_settings)
    put.assert_not_called()


def test_outdated_analyzer_is_replaced_and_polled(cu_settings) -> None:
    outdated = {"status": "ready", "tags": {"schemaVersion": "2"}}
    accepted = SimpleNamespace(
        ok=True, status_code=201, headers={"operation-location": "https://cu.example/op"}
    )
    with (
        patch.object(cu_client, "get_analyzer", return_value=outdated),
        patch.object(cu_client, "_get_auth_token_and_headers", return_value=("t", {})),
        patch.object(cu_client.requests, "put", return_value=accepted) as put,
        patch.object(cu_client, "_poll_operation") as poll,
    ):
        assert _ensure(cu_settings)

    assert put.call_args.kwargs["params"]["allowReplace"] == "true"
    body = put.call_args.kwargs["json"]
    assert body["baseAnalyzerId"] == "prebuilt-image"
    assert body["tags"] == {"schemaVersion": "3"}
    poll.assert_called_once()


def test_failed_provisioning_falls_back_without_retrying_each_photo(cu_settings) -> None:
    with (
        patch.object(cu_client, "get_analyzer", return_value=None),
        patch.object(cu_client, "_put_image_analyzer", side_effect=RuntimeError("403")) as put,
    ):
        assert not _ensure(cu_settings)
        assert not _ensure(cu_settings)
    put.assert_called_once()
