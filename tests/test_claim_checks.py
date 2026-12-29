from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.agents import tools as agent_tools
from app.claim_checks import external_checks, web_check_relevant, weather_relevant


def _claim(persona: str, **fields: str) -> SimpleNamespace:
    return SimpleNamespace(
        persona=persona,
        extracted_fields={
            f"llm_extracted:{key}": {"value": value} for key, value in fields.items()
        },
    )


@pytest.mark.parametrize(
    ("nature", "description", "weather", "web"),
    [
        (
            "Collision / impact arrière",
            "Pare-chocs arrière enfoncé, aucune brisure de glace",
            False,
            False,
        ),
        ("Collision", "Chaussée sèche, pas de pluie. Choc à l'arrière droit", False, False),
        ("Grêle", "Impacts de grêlons sur le capot et le toit", True, True),
        ("Collision", "Perte de contrôle sur verglas", True, True),
        ("Vol du véhicule", "Véhicule volé sur le parking", False, True),
        ("Incendie", "Véhicule incendié dans la nuit", False, True),
    ],
)
def test_automotive_external_checks_follow_the_declared_event(nature, description, weather, web):
    claim = _claim("automotive_claims", NatureSinistre=nature, DescriptionSinistre=description)

    assert weather_relevant(claim) is weather
    assert web_check_relevant(claim) is web


def test_property_claims_always_offer_aurora_and_web_iq():
    claim = _claim("habitation_claims", NatureSinistre="Dégât des eaux")

    assert external_checks(claim) == {"aurora": True, "web": True, "place": ""}


def test_external_checks_expose_the_municipality_web_iq_searches():
    claim = _claim(
        "automotive_claims",
        NatureSinistre="Grêle",
        LieuSinistre="Carrefour rue Ernest Renan, Issy-les-Moulineaux",
    )

    assert external_checks(claim)["place"] == "Issy-les-Moulineaux"


def test_web_iq_is_not_searched_for_an_ordinary_collision(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("Web IQ must not search an ordinary collision")

    monkeypatch.setattr(agent_tools, "_run_claim_web_intelligence", fail)
    claim = _claim("automotive_claims", NatureSinistre="Collision / impact arrière")

    result = agent_tools._claim_web_intelligence(
        None, claim, claim_date="", declared_amount="", language="fr"
    )

    assert result["skipped"] == "not_relevant"
    assert "ni événement climatique" in result["overall_assessment"]
