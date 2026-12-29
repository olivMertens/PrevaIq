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
