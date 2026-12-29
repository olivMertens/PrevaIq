from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.agents import tools as agent_tools
from app.claim_checks import external_checks, web_check_relevant, weather_relevant


def _claim(persona: str, profile: dict | None = None, **fields: str) -> SimpleNamespace:
    return SimpleNamespace(
        persona=persona,
        claim_profile=profile,
        extracted_fields={
            f"llm_extracted:{key}": {"value": value} for key, value in fields.items()
        },
    )


@pytest.mark.parametrize(
    ("perils", "weather_related", "weather", "web"),
    [
        # "Pare-chocs arrière enfoncé, aucune brisure de glace"
        (["collision"], False, False, False),
        # "Chaussée sèche, pas de pluie": a denied weather condition is not declared
        (["collision"], False, False, False),
        (["hail"], True, True, True),
        # "Perte de contrôle sur verglas": a collision with a weather factor
        (["collision"], True, True, True),
        (["theft"], False, False, True),
        (["fire"], False, False, True),
    ],
)
def test_automotive_external_checks_follow_the_claim_profile(perils, weather_related, weather, web):
    claim = _claim("automotive_claims", {"perils": perils, "weather_related": weather_related})

    assert weather_relevant(claim) is weather
    assert web_check_relevant(claim) is web


def test_automotive_external_checks_stay_off_without_a_profile():
    claim = _claim("automotive_claims", NatureSinistre="Grêle")

    assert not weather_relevant(claim) and not web_check_relevant(claim)


def test_property_claims_always_offer_aurora_and_web_iq():
    claim = _claim("habitation_claims", NatureSinistre="Dégât des eaux")

    assert external_checks(claim) == {"aurora": True, "web": True, "place": ""}


def test_external_checks_expose_the_municipality_web_iq_searches():
    claim = _claim(
        "automotive_claims",
        {"perils": ["hail"], "weather_related": True},
        NatureSinistre="Grêle",
        LieuSinistre="Carrefour rue Ernest Renan, Issy-les-Moulineaux",
    )

    assert external_checks(claim)["place"] == "Issy-les-Moulineaux"


def test_web_iq_is_not_searched_for_an_ordinary_collision(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("Web IQ must not search an ordinary collision")

    monkeypatch.setattr(agent_tools, "_run_claim_web_intelligence", fail)
    claim = _claim(
        "automotive_claims",
        {"perils": ["collision"], "weather_related": False},
        NatureSinistre="Collision / impact arrière",
    )

    result = agent_tools._claim_web_intelligence(
        None, claim, claim_date="", declared_amount="", language="fr"
    )

    assert result["skipped"] == "not_relevant"
    assert "ni événement climatique" in result["overall_assessment"]
