from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api_server
from app.intake import IntakeError, parse_intake
from app.storage import invalidate_applications_cache

SEND = {
    "channel": "constaquick",
    "reference": "CQ-20260423-WEB22R",
    "sent_at": "2026-04-23T14:12:05.930Z",
    "case_number": "SIN-2026-233455",
    "signatures_on_site": 2,
    "to_complete": [
        {"section": 8, "vehicle": "B", "label": "Société d’assurance et n° de contrat"},
        {"section": 13, "vehicle": None, "label": "Croquis : signaux routiers"},
    ],
}


def test_a_send_is_kept_as_simulated_with_only_the_known_fields() -> None:
    raw = {
        **SEND,
        "simulated": False,
        "declarant": "Maëlle Verdier",
        "to_complete": [{"section": 9, "vehicle": "Z", "label": "x" * 500}],
    }

    intake = parse_intake(json.dumps(raw))

    assert intake == {
        "channel": "constaquick",
        "simulated": True,
        "reference": "CQ-20260423-WEB22R",
        "sent_at": "2026-04-23T14:12:05.930000+00:00",
        "case_number": "SIN-2026-233455",
        "to_complete": [{"section": 9, "vehicle": None, "label": "x" * 200}],
        "signatures_on_site": 2,
    }
    assert parse_intake(None) is None
    assert parse_intake("  ") is None


@pytest.mark.parametrize(
    "change",
    [
        {"channel": "email"},
        {"reference": "CQ-2026-1"},
        {"sent_at": "2026-04-23T16:12:05"},
        {"case_number": "AUTO-1"},
        {"signatures_on_site": True},
        {"to_complete": [{"section": 16}]},
        {"to_complete": "boxes 6 and 8"},
    ],
)
def test_a_send_that_does_not_match_the_channel_is_refused(change: dict) -> None:
    with pytest.raises(IntakeError):
        parse_intake(json.dumps({**SEND, **change}))
    with pytest.raises(IntakeError):
        parse_intake("[1, 2]")


@pytest.fixture
def client(tmp_path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    settings = SimpleNamespace(
        app=SimpleNamespace(storage_root=str(tmp_path), public_files_base_url=None)
    )
    monkeypatch.setattr(api_server, "load_settings", lambda: settings)
    monkeypatch.setattr("app.storage._get_provider", lambda: None)
    invalidate_applications_cache()
    return TestClient(api_server.app)


def _create(client: TestClient, intake: str):
    return client.post(
        "/api/applications",
        files=[("files", ("Constaquick-CQ-20260423-WEB22R.pdf", b"%PDF-1.4", "application/pdf"))],
        data={"persona": "automotive_claims", "intake": intake},
    )


def test_a_case_opened_from_a_send_keeps_its_channel_and_reference(client: TestClient) -> None:
    created = _create(client, json.dumps(SEND))

    assert created.status_code == 200
    case = created.json()
    assert case["intake"]["reference"] == "CQ-20260423-WEB22R"
    assert case["intake"]["simulated"] is True
    assert case["external_reference"] is None
    listed = client.get("/api/applications", params={"persona": "automotive_claims"}).json()
    assert [item["intake"] for item in listed if item["id"] == case["id"]] == [
        {"channel": "constaquick", "reference": "CQ-20260423-WEB22R"}
    ]
    assert client.get(f"/api/applications/{case['id']}").json()["intake"] == case["intake"]


def test_an_invalid_send_creates_no_case(client: TestClient) -> None:
    refused = _create(client, json.dumps({**SEND, "reference": "made-up"}))

    assert refused.status_code == 400
    assert "intake" in refused.json()["detail"].lower()
    assert client.get("/api/applications", params={"persona": "automotive_claims"}).json() == []
