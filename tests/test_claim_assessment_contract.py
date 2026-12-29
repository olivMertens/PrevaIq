"""Regression coverage for incomplete, but valid, auto assessment metadata."""

from __future__ import annotations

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


def test_motor_assessment_amounts_come_from_the_repair_cost_reference(tmp_path) -> None:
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
            {"area_id": "rear", "location": "rear", "severity": "moderate", "estimated_cost": 1},
            {"area_id": "bumper", "location": "rear_right", "severity": "moderate",
             "parts": ["rear_bumper"]},
            {"area_id": "odd", "location": "undercarriage", "severity": "minor"},
        ],
        "payout_recommendation": {"recommended_amount": 99999},
        "created_at": "2026-01-29T14:05:00Z",
    }  # fmt: skip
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
    assert zones["odd"]["priced"] is False
    assert sum(area["estimated_cost"] for area in zones.values()) == pytest.approx(
        estimate["totals"]["damage"], abs=0.01
    )
    assert result["total_estimated_damage"] == estimate["totals"]["total"]
    payout = result["payout_recommendation"]
    assert payout["recommended_amount"] == pytest.approx(estimate["totals"]["total"] - 300)
    assert payout["breakdown"]["deductible"] == 300


def test_repair_estimate_endpoint_prices_zones_without_a_stored_claim() -> None:
    application = FastAPI()
    application.include_router(router)
    body = {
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
