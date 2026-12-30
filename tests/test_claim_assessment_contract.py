"""Regression coverage for incomplete, but valid, auto assessment metadata."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.claims.api import router


@pytest.mark.parametrize("optional_notes", [{}, {"liability_notes": None}])
def test_assessment_returns_absent_optional_values_as_null(optional_notes: dict, tmp_path) -> None:
    application = FastAPI()
    application.include_router(router)
    assessment = {
        "status": "pending_review",
        "overall_severity": "moderate",
        "liability": {
            "fault_determination": "pending",
            "fault_percentage": 0,
            "contributing_factors": [],
            **optional_notes,
        },
        "policy_citations": [{"policy_id": "AUTO-001", "citation_text": "Review required"}],
        "payout_recommendation": {"recommended_amount": 0},
        "created_at": "2026-01-29T14:05:00Z",
    }
    repository = AsyncMock()
    repository.get_claim_assessment.return_value = assessment
    with (
        patch("app.claims.api.load_settings") as load_settings,
        patch("app.claims.api.ClaimsMediaRepository", return_value=repository),
    ):
        load_settings.return_value.app.storage_root = str(tmp_path)
        response = TestClient(application).get("/api/claims/demo-auto/assessment")
    assert response.status_code == 200
    result = response.json()
    assert result["liability"]["liability_notes"] is None
    assert result["payout_recommendation"]["min_amount"] is None
    assert result["payout_recommendation"]["max_amount"] is None
    assert result["policy_citations"][0]["section"] is None
    assert result["updated_at"] is None
    assert result["status"] == "pending_review"


@pytest.mark.parametrize("partial", [False, True])
def test_motor_assessment_amounts_come_from_the_repair_cost_reference(tmp_path, partial) -> None:
    from app.storage import ApplicationMetadata

    application = FastAPI()
    application.include_router(router)
    claim = ApplicationMetadata("auto-1", "2026-01-01", None, "completed", [], "automotive_claims")
    claim.extracted_fields = {
        "llm_extracted:MarqueVehicule": {"value": "Renault"},
        "llm_extracted:AnneeVehicule": {"value": "2020"},
        "llm_extracted:Franchise": {"value": "300"},
    }
    assessment = {
        "status": "pending_review",
        "overall_severity": "moderate",
        "total_estimated_damage": 99999,
        "damage_areas": [
            {"area_id": "rear", "location": "rear", "severity": "moderate", "estimated_cost": 1,
             "parts": ["rear_bumper", "trunk_lid"]},
            {"area_id": "bumper", "location": "rear_right", "severity": "moderate",
             "parts": ["rear_bumper"]},
            {"area_id": "duplicate", "location": "rear", "parts": ["rear_bumper"],
             "estimated_cost": 99999},
        ],
        "payout_recommendation": {"recommended_amount": 99999},
        "created_at": "2026-01-29T14:05:00Z",
    }  # fmt: skip
    if partial:
        assessment["damage_areas"].append(
            {"area_id": "odd", "location": "undercarriage", "severity": "minor"}
        )
    repository = AsyncMock()
    repository.get_claim_assessment.return_value = assessment
    with (
        patch("app.claims.api.load_settings") as load_settings,
        patch("app.claims.api.load_application", return_value=claim),
        patch("app.claims.api.ClaimsMediaRepository", return_value=repository),
    ):
        load_settings.return_value.app.storage_root = str(tmp_path)
        result = TestClient(application).get("/api/claims/auto-1/assessment").json()

    estimate = result["repair_estimate"]
    assert estimate["vehicle"]["make"] == "Renault" and estimate["currency"] == "EUR"
    zones = {area["area_id"]: area for area in result["damage_areas"]}
    assert "rear_bumper" in zones["rear"]["included_parts"]
    assert zones["rear"]["included_in"] == ["bumper"]
    assert zones["rear"]["estimated_cost"] > 0
    assert zones["duplicate"]["included_in"] == ["bumper"]
    assert zones["duplicate"]["priced"] and not zones["duplicate"]["repair_lines"]
    assert zones["duplicate"]["estimated_cost"] == 0
    assert sum(area["estimated_cost"] for area in zones.values()) == pytest.approx(
        estimate["totals"]["damage"], abs=0.01
    )
    assert result["total_estimated_damage"] == estimate["totals"]["total"]
    payout = result["payout_recommendation"]
    if partial:
        assert zones["odd"]["priced"] is False
        assert "incomplete_damage" in estimate["review_reasons"]
        assert estimate["settlement"] is None and payout["recommended_amount"] is None
        return
    assert payout["recommended_amount"] == pytest.approx(estimate["totals"]["total"] - 300)
    assert payout["breakdown"]["deductible"] == 300


@pytest.mark.parametrize("with_area", [True, False])
def test_motor_assessment_clears_obsolete_amounts_without_priced_repairs(tmp_path, with_area):
    from app.storage import ApplicationMetadata

    application = FastAPI()
    application.include_router(router)
    claim = ApplicationMetadata("auto-1", "2026-01-01", None, "completed", [], "automotive_claims")
    claim.extracted_fields = {
        "AnneeVehicule": {"value": "2020"},
        "MontantReparation": {"value": "14500"},
    }
    area = {"location": "undercarriage", "severity": "severe", "estimated_cost": 99999}
    repository = AsyncMock()
    repository.get_claim_assessment.return_value = {
        "damage_areas": [area] if with_area else [],
        "total_estimated_damage": 99999,
        "payout_recommendation": {
            "recommended_amount": 99000,
            "min_amount": 80000,
            "max_amount": 110000,
            "breakdown": {"parts": 50000},
            "adjustments": [{"amount": 999}],
        },
    }
    with (
        patch("app.claims.api.load_settings") as load_settings,
        patch("app.claims.api.load_application", return_value=claim),
        patch("app.claims.api.ClaimsMediaRepository", return_value=repository),
    ):
        load_settings.return_value.app.storage_root = str(tmp_path)
        response = TestClient(application).get("/api/claims/auto-1/assessment")

    assert response.status_code == 200
    result = response.json()
    estimate = result["repair_estimate"]
    assert estimate["priced"] is False
    assert estimate["settlement"] is estimate["quote"] is estimate["total_loss"] is None
    assert result["total_estimated_damage"] is None
    assert result["payout_recommendation"] == {
        "recommended_amount": None,
        "min_amount": None,
        "max_amount": None,
        "breakdown": {},
        "adjustments": [],
    }
    if with_area:
        zone = result["damage_areas"][0]
        assert estimate["unpriced_areas"] == [zone["area_id"]]
        assert zone["priced"] is False and zone["estimated_cost"] == 0


def test_repair_estimate_endpoint_prices_zones_without_a_stored_claim() -> None:
    application = FastAPI()
    application.include_router(router)
    body = {
        "vehicle_type": "car",
        "make": "Peugeot",
        "year": 2022,
        "country": "ch",
        "areas": [{"location": "front_left", "severity": "moderate"}],
        "quote_total": 99999,
    }
    response = TestClient(application).post("/api/claims/repair-estimate", json=body)

    assert response.status_code == 200
    estimate = response.json()
    assert estimate["currency"] == "CHF" and estimate["generator"]["simulated"] is True
    assert estimate["quote"]["rule"] == "PAY-001-C"
    assert estimate["zones"][0]["lines"]


def test_simulation_never_prices_a_part_or_zone_marked_for_clarification():
    application = FastAPI()
    application.include_router(router)
    body = {
        "vehicle_type": "car",
        "areas": [
            {"location": "rear", "clarification_required": True},
            {"location": "tail_light_right", "clarification_required": True},
        ],
    }
    response = TestClient(application).post("/api/claims/repair-estimate", json=body)
    assert response.status_code == 200
    estimate = response.json()
    assert not estimate["priced"] and estimate["settlement"] is None
    assert estimate["review_reasons"] == ["incomplete_damage"]


def test_simulation_uses_structured_type_or_exact_catalogue_match():
    application = FastAPI()
    application.include_router(router)
    client = TestClient(application)
    url = "/api/claims/repair-estimate"
    body = {"make": "Renault", "model": "Clio V", "year": 2021, "areas": [{"location": "front"}]}
    original = client.post(url, json=body).json()
    assert original["vehicle"]["source"] == "catalogue"
    assert original["vehicle"]["type"] == "hatchback"
    mismatch = client.post(url, json={**body, "vehicle_type": "suv"}).json()
    assert mismatch["review_reasons"] == ["vehicle_conflict"] and not mismatch["garage"]
    body["model"] = "Test"
    prices = []
    for kind in ("hatchback", "sedan", "suv"):
        estimate = client.post(url, json={**body, "vehicle_type": kind}).json()
        assert estimate["vehicle"]["type"] == kind
        prices.append(estimate["totals"]["total"])
    assert prices[0] < prices[1] < prices[2]
    assert client.post(url, json={**body, "vehicle_type": "unknown"}).status_code == 422


def test_api_separates_motorcycle_scooter_and_ambiguous_inputs():
    application = FastAPI()
    application.include_router(router)
    client = TestClient(application)
    url = "/api/claims/repair-estimate"
    body = {"make": "Honda", "year": 2022, "areas": [{"location": "right_side"}]}
    for model, kind, part in (
        ("PCX 125", "scooter", "fairing_right"),
        ("CB 500 F", "motorcycle", "lever_right"),
    ):
        auto = client.post(url, json={**body, "model": model}).json()
        explicit = client.post(url, json={**body, "model": model, "vehicle_type": kind}).json()
        assert auto["vehicle"]["type"] == kind and auto["totals"] == explicit["totals"]
        codes = [line["part"] for line in auto["zones"][0]["lines"]]
        assert part in codes and all("door" not in code for code in codes)
    for extra, reason in [
        ({}, "unknown_vehicle"),
        ({"model": "PCX 125 ou CB500F"}, "unknown_vehicle"),
        ({"model": "PCX 125", "vehicle_type": "car"}, "vehicle_conflict"),
        (
            {
                "vehicle_type": "motorcycle",
                "areas": [{"location": "front", "parts": ["fork", "hood"]}],
            },
            "incompatible_parts",
        ),
        ({"vehicle_type": "motorcycle", "areas": [{"location": "frame"}]}, "inspection_required"),
        (
            {
                "model": "PCX 125",
                "areas": [{"location": "rear_right", "parts": ["fairing_left"]}],
            },
            "side_conflict",
        ),
    ]:
        estimate = client.post(url, json={**body, **extra}).json()
        assert estimate["review_reasons"] == [reason]
        assert not estimate["priced"] and estimate["settlement"] is None
    for extra in (
        {"country": "DE"},
        {"deductible": -1},
        {"areas": [{"location": "rear", "severity": "n/a"}]},
    ):
        assert client.post(url, json={**body, **extra}).status_code == 422


@pytest.mark.parametrize(
    "make,model,year,zone,kind,expected_part,minimum,maximum",
    [
        ("Renault", "Clio IV", 2017, "rear_right", "hatchback", "tail_light_right", 1750, 2050),
        ("Renault", "Clio V", 2024, "rear_right", "hatchback", "tail_light_right", 2000, 2300),
        ("Honda", "PCX 125", 2024, "right_side", "scooter", "fairing_right", 300, 450),
        ("Honda", "CB500F", 2022, "left_side", "motorcycle", "footrest_left", 260, 410),
        ("BMW", "R 1250 GS", 2022, "left_side", "motorcycle", "lever_left", 450, 670),
        ("Yamaha", "R7", 2023, "front", "motorcycle", "headlight", 800, 1100),
    ],
)
def test_offline_motor_scenarios(make, model, year, zone, kind, expected_part, minimum, maximum):
    application = FastAPI()
    application.include_router(router)
    response = TestClient(application).post(
        "/api/claims/repair-estimate",
        json={
            "make": make,
            "model": model,
            "year": year,
            "seed": "demo",
            "deductible": 150,
            "areas": [{"location": zone, "severity": "moderate"}],
        },
    )
    assert response.status_code == 200
    estimate = response.json()
    assert estimate["vehicle"]["type"] == kind and not estimate["review_reasons"]
    assert expected_part in {line["part"] for line in estimate["zones"][0]["lines"]}
    totals = estimate["totals"]
    assert minimum <= totals["total"] <= maximum
    assert totals["vat"] == pytest.approx(totals["excl_vat"] * 0.2, abs=0.02)
    assert estimate["settlement"]["net"] == pytest.approx(totals["total"] - 150)


@pytest.mark.parametrize("plate", ["", "GE274VP"])
def test_shared_photo_does_not_bill_the_other_cars_bumper(plate):
    from app.claims.api import repair_estimate_for_metadata
    from app.storage import ApplicationMetadata
    from app.vehicle_photo_analysis import normalize_fields

    claim = ApplicationMetadata("scene", "2026-04-23", None, "completed", [], "automotive_claims")
    claim.extracted_fields = {"LicensePlate": "GE-274-VP", "VehicleType": "hatchback"}
    claim.markdown_pages = [
        {
            "file": "scene.png",
            "image_analysis": {
                "fields": normalize_fields(
                    {
                        "VehicleType": "hatchback",
                        "LicensePlateNumber": plate,
                        "DamageAreas": [{"location": "rear_right", "parts": ["tail_light_right"]}],
                        "OtherVehicles": [
                            {"subject": "Silver hatchback", "observations": "Front bumper scuffed"}
                        ],
                    }
                )
            },
        }
    ]
    # Both cars have compatible parts. The combined narrative is not a repair order.
    claim.llm_outputs = {
        "damage_assessment": {
            "damage_areas": [{"location": "front", "parts": ["front_bumper"]}],
        }
    }
    estimate = repair_estimate_for_metadata(claim)
    parts = [line["part"] for zone in estimate["zones"] for line in zone["lines"]]
    if plate:
        assert parts == ["tail_light_right"]
        claim.llm_outputs["damage_assessment"]["damage_areas"].append(
            {"description": "PC a drte, le sien ou le mien ?", "clarification_required": True}
        )
        partial = repair_estimate_for_metadata(claim)
        assert partial["totals"] == estimate["totals"] and partial["settlement"] is None
        assert "incomplete_damage" in partial["review_reasons"]
    else:
        assert not parts and estimate["settlement"] is None
        assert "unassigned_vehicle" in estimate["review_reasons"]


@pytest.mark.parametrize("conflicting", [False, True])
def test_stored_photo_assessment_api_and_chat_use_the_same_insured_vehicle(tmp_path, conflicting):
    from app.agents.tools import get_damage_areas_multimodal, get_repair_estimate
    from app.storage import ApplicationMetadata, StoredFile
    from app.vehicle_photo_analysis import normalize_fields

    application = FastAPI()
    application.include_router(router)
    client = TestClient(application)
    claim = ApplicationMetadata("moto", "2026-01-01", None, "completed", [], "automotive_claims")
    claim.extracted_fields = {
        "LicensePlate": {"value": "FA-234-LP"},
        "montant_devis": {"value": "1 320,50 €"},
        "Deductible": {"value": 150},
    }
    if conflicting:
        claim.extracted_fields["VehicleType"] = {"value": "scooter"}

    def photo(plate, vehicle, part):
        fields = normalize_fields(
            {
                "VehicleType": vehicle,
                "LicensePlateNumber": plate,
                "DamageDetected": True,
                "DamageAreas": [
                    {"location": "right_side", "severity": "moderate", "parts": [part]}
                ],
            }
        )
        return {"file": part + ".jpg", "image_analysis": {"fields": fields}}

    claim.markdown_pages = [
        photo("GA-267-KL", "hatchback", "front_door_right"),
        photo("FA234LP", "motorcycle", "lever_right"),
        photo("FA-234-LP", "motorcycle", "footrest_right"),
        photo("FA-234-LP", "motorcycle", "lever_right"),
    ]
    claim.extracted_fields["front_door_right.jpg:VehicleType"] = {"value": "hatchback"}
    claim.extracted_fields["front_door_right.jpg:LicensePlateNumber"] = {"value": "GA267KL"}
    claim.markdown_pages[-1]["file"] = "second_view.jpg"
    other = photo("", "hatchback", "hood")
    other["image_analysis"]["fields"]["VehicleRole"] = "third_party"
    claim.markdown_pages.append(other)
    claim.files = [StoredFile(filename=p["file"], path=p["file"]) for p in claim.markdown_pages]
    repository = AsyncMock()
    repository.get_claim_assessment.return_value = None
    with (
        patch("app.claims.api.load_settings") as settings,
        patch("app.claims.api.load_application", return_value=claim),
        patch("app.claims.api.ClaimsMediaRepository", return_value=repository),
    ):
        settings.return_value.app.storage_root = str(tmp_path)
        assessment = client.get("/api/claims/moto/assessment").json()
        estimate = client.get("/api/claims/moto/repair-estimate").json()
        media = client.get("/api/claims/moto/media").json()["media_items"]
        ids = {item["filename"]: item["media_id"] for item in media}
        summary = client.get("/api/claims/moto/damage-summary").json()
        assert {item["source_media_id"] for item in summary} == {
            ids["lever_right.jpg"],
            ids["footrest_right.jpg"],
            ids["second_view.jpg"],
        }
        for name in ("front_door_right.jpg", "hood.jpg", "lever_right.jpg"):
            observations = client.get(f"/api/claims/moto/media/{ids[name]}/damage-areas").json()
            expected = [["lever_right"]] if name == "lever_right.jpg" else []
            assert [area["parts"] for area in observations] == expected
        assert json.loads(get_repair_estimate("moto")) == estimate
        with (
            patch("app.config.load_settings", settings),
            patch("app.storage.load_application", return_value=claim),
        ):
            evidence = json.loads(get_damage_areas_multimodal("moto"))
        assert {photo["file"] for photo in evidence["photo_evidence"]} == {
            "lever_right.jpg",
            "footrest_right.jpg",
            "second_view.jpg",
        }
        assert [area["parts"] for area in evidence["damage_areas"]] == [
            ["lever_right"],
            ["footrest_right"],
        ]
    assert assessment["repair_estimate"] == {k: v for k, v in estimate.items() if k != "claim_id"}
    assert len(assessment["damage_areas"]) == 2
    if conflicting:
        assert estimate["vehicle"]["type"] == "unknown"
        assert estimate["review_reasons"] == ["vehicle_conflict"]
        assert assessment["payout_recommendation"]["recommended_amount"] is None
        assert not any(zone["lines"] for zone in estimate["zones"])
    else:
        assert estimate["vehicle"]["type"] == "motorcycle"
        assert estimate["vehicle"]["source"] == "photo"
        assert estimate["quote"]["amount"] == 1320.5
        assert [z["lines"][0]["part"] for z in estimate["zones"]] == [
            "lever_right",
            "footrest_right",
        ]
        assert (
            assessment["payout_recommendation"]["recommended_amount"]
            == estimate["settlement"]["net"]
        )


def test_scooter_simulation_uses_its_own_parts_fees_and_value():
    application = FastAPI()
    application.include_router(router)
    body = {
        "vehicle_type": "scooter",
        "make": "Yamaha",
        "model": "NMAX 125",
        "year": 2024,
        "areas": [
            {"location": "front", "severity": "severe"},
            {"location": "windshield"},
            {"location": "left_side", "parts": ["front_door_left"]},
        ],
    }
    response = TestClient(application).post("/api/claims/repair-estimate", json=body)
    assert response.status_code == 200
    estimate = response.json()
    assert estimate["vehicle"]["type"] == "scooter" and estimate["vehicle"]["brand_known"]
    assert {line["part"] for zone in estimate["zones"] for line in zone["lines"]} == {
        "front_fairing",
        "headlight",
        "fork",
        "windshield",
    }
    assert estimate["unpriced_areas"] == ["area-2"]
    assert {fee["code"] for fee in estimate["fees"]} == {"geometry", "towing"}
    assert 0 < estimate["total_loss"]["vehicle_value"] < 5000


@pytest.mark.asyncio
async def test_stale_motor_approval_is_rechecked_before_either_decision_is_written(tmp_path):
    from fastapi import HTTPException

    import api_server
    from app.claims.api import AdjusterDecisionRequest, update_adjuster_decision
    from app.storage import ApplicationMetadata

    claim = ApplicationMetadata("moto", "2026-01-01", None, "completed", [], "automotive_claims")
    claim.extracted_fields = {"VehicleType": "motorcycle"}
    claim.llm_outputs = {"damage_areas": [{"location": "frame", "severity": "severe"}]}
    with (
        patch("api_server.load_settings") as settings,
        patch("api_server.load_application", return_value=claim),
        patch("api_server.save_application_metadata") as save,
        patch("app.claims.api.load_settings", settings),
        patch("app.claims.api.load_application", return_value=claim),
        patch("app.claims.api.ClaimsMediaRepository") as repository,
    ):
        settings.return_value.app.storage_root = str(tmp_path)
        with pytest.raises(HTTPException) as first:
            await api_server.submit_application_decision(
                claim.id, api_server.DecisionRequest(decision="approve_with_conditions")
            )
        with pytest.raises(HTTPException) as second:
            await update_adjuster_decision(claim.id, AdjusterDecisionRequest(decision="approved"))
        assert first.value.status_code == second.value.status_code == 409
        assert (
            first.value.detail
            == second.value.detail
            == {"code": "motor_estimate", "reasons": ["inspection_required"]}
        )
        save.assert_not_called()
        repository.assert_not_called()
        assert "decision" not in claim.llm_outputs


@pytest.mark.parametrize("location", ["unknown", "right_side", None])
def test_stored_motor_claim_does_not_price_an_unresolved_photo_as_zero(tmp_path, location):
    from app.storage import ApplicationMetadata

    claim = ApplicationMetadata("test", "2026-01-01", None, "completed", [], "automotive_claims")
    claim.extracted_fields = {"VehicleType": "scooter"}
    claim.llm_outputs = {"damage_areas": [{"location": "right_side", "parts": ["mirror_right"]}]}
    application = FastAPI()
    application.include_router(router)
    with (
        patch("app.claims.api.load_settings") as settings,
        patch("app.claims.api.load_application", return_value=claim),
    ):
        settings.return_value.app.storage_root = str(tmp_path)
        client = TestClient(application)
        assert client.get("/api/claims/test/damage-summary").json() == []
        claim.markdown_pages = [
            {
                "file": "detail.jpg",
                "image_analysis": {
                    "fields": {
                        "DamageDetected": True,
                        "DamageAreas": [{"location": location, "severity": "severe"}]
                        if location
                        else [],
                    }
                },
            }
        ]
        estimate = client.get("/api/claims/test/repair-estimate").json()
        assert estimate["priced"] and estimate["review_reasons"] == ["incomplete_damage"]
        assert estimate["settlement"] is None


def test_database_assessment_uses_current_evidence_and_preserves_review(tmp_path):
    from app.storage import ApplicationMetadata

    claim = ApplicationMetadata("moto", "2026-01-01", None, "completed", [], "automotive_claims")
    claim.extracted_fields = {"VehicleType": "motorcycle"}
    claim.llm_outputs = {"damage_areas": [{"location": "left_side", "parts": ["lever_left"]}]}
    application = FastAPI()
    application.include_router(router)
    repository = AsyncMock()
    repository.get_claim_assessment.return_value = {
        "damage_assessment": {"damage_areas": [{"location": "hood"}], "severity": "Minor"},
        "liability_assessment": {"determination": "Shared", "insured_fault_percentage": 50},
        "fraud_assessment": {"indicators": ["Invoice mismatch"], "risk_level": "High"},
        "payout_assessment": {"recommended_payout": 99999},
        "adjuster_decision": "investigate",
        "adjuster_notes": "Verify invoice",
    }
    with (
        patch("app.claims.api.load_settings") as settings,
        patch("app.claims.api.load_application", return_value=claim),
        patch("app.claims.api.ClaimsMediaRepository", return_value=repository),
    ):
        settings.return_value.app.storage_root = str(tmp_path)
        result = TestClient(application).get("/api/claims/moto/assessment").json()
    assert result["damage_areas"][0]["parts"] == ["lever_left"]
    assert result["payout_recommendation"]["recommended_amount"] < 99999
    assert result["liability"]["fault_percentage"] == 50
    assert result["fraud_indicators"][0]["description"] == "Invoice mismatch"
    assert result["adjuster_decision"]["notes"] == "Verify invoice"


@pytest.mark.parametrize(
    ("cached", "expected"),
    [(True, "Incohérence de localisation des dégâts"), (False, "Damage-location inconsistency")],
)
def test_assessment_text_follows_the_cached_analysis_translation(tmp_path, cached, expected):
    from app.storage import ApplicationMetadata

    def outputs(indicator: str) -> dict:
        return {"fraud_detection": {"red_flag_analysis": {"parsed": {"red_flags": [
            {"category": "Damage", "indicator": indicator}
        ]}}}}  # fmt: skip

    claim = ApplicationMetadata("auto", "2026-01-01", None, "completed", [], "automotive_claims")
    claim.llm_outputs = outputs("Damage-location inconsistency")
    localized = {"llm_outputs": outputs("Incohérence de localisation des dégâts")}
    application = FastAPI()
    application.include_router(router)
    repository = AsyncMock()
    repository.get_claim_assessment.return_value = None
    with (
        patch("app.claims.api.load_settings") as settings,
        patch("app.claims.api.load_application", return_value=claim),
        patch("app.claims.api.ClaimsMediaRepository", return_value=repository),
        patch(
            "app.processing.cached_localized_analysis_payload",
            return_value=localized if cached else None,
        ) as translation,
    ):
        settings.return_value.app.storage_root = str(tmp_path)
        client = TestClient(application)
        result = client.get("/api/claims/auto/assessment?language=fr").json()
        assert client.get("/api/claims/auto/assessment?language=xx").status_code == 400
    assert result["fraud_indicators"][0]["description"] == expected
    assert translation.call_args.args[2] == "fr"
    assert claim.llm_outputs == outputs("Damage-location inconsistency")
