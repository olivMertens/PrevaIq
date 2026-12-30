"""Repair cost reference: brand-aware, deterministic, coherent totals."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.claims.repair_costs import (
    PARTS,
    application_estimate_inputs,
    brand_tier,
    estimate_for_application,
    estimate_repair_costs,
    year_of,
)
from app.personas import CAR_PARTS, MOTORCYCLE_PARTS, SCOOTER_PARTS

_FRONT = [
    {"area_id": "a", "location": "front", "severity": "severe"},
    {"area_id": "b", "location": "front_left", "severity": "moderate"},
    {"area_id": "c", "location": "hood", "severity": "moderate"},
]


def _estimate(**kwargs):
    kwargs.setdefault("areas", _FRONT)
    kwargs.setdefault("seed", "claim-1")
    kwargs.setdefault("vehicle_type", "car")
    return estimate_repair_costs(**kwargs)


@pytest.mark.parametrize(
    "kind,parts", [("car", CAR_PARTS), ("scooter", SCOOTER_PARTS), ("motorcycle", MOTORCYCLE_PARTS)]
)
def test_every_photo_part_is_priced_or_requires_a_structural_inspection(kind, parts):
    estimate = _estimate(vehicle_type=kind, areas=[{"location": part} for part in parts])
    by_zone = {z["location"]: z for z in estimate["zones"]}
    for part in parts:
        if part == "frame":
            assert (
                not by_zone[part]["priced"] and "inspection_required" in estimate["review_reasons"]
            )
        else:
            assert by_zone[part]["lines"][0]["part"] == part and by_zone[part]["total"] > 0


def test_motorcycle_uses_distinct_parts_rates_and_alignment_without_adas():
    area = {"location": "front", "parts": ["fork", "wheel_front"], "severity": "severe"}
    moto = _estimate(
        vehicle_type="motorcycle", make="Honda", model="CB 500 F", year=2022, areas=[area]
    )
    scooter = _estimate(
        vehicle_type="scooter", make="Honda", model="PCX 125", year=2022, areas=[area]
    )
    assert moto["totals"]["parts"] > scooter["totals"]["parts"]
    assert moto["garage"]["rates"]["T3"] > scooter["garage"]["rates"]["T3"]
    assert {fee["code"] for fee in moto["fees"]} == {"geometry", "towing"}
    assert moto["total_loss"]["vehicle_value"] > scooter["total_loss"]["vehicle_value"]
    assert not set(PARTS).intersection(line["part"] for line in moto["zones"][0]["lines"])


def test_model_generations_affect_part_prices_even_in_the_same_workshop():
    area = {"location": "rear_right", "parts": ["tail_light_right"]}
    iv, v = [
        _estimate(vehicle_type="hatchback", make="Renault", model=model, year=year, areas=[area])
        for model, year in (("Clio IV", 2017), ("Clio V", 2021))
    ]
    assert iv["garage"] == v["garage"]
    assert iv["totals"]["parts"] < v["totals"]["parts"]
    assert [iv["vehicle"]["generation"], v["vehicle"]["generation"]] == ["Clio IV", "Clio V"]


@pytest.mark.parametrize(
    "key,amount",
    [("montant_devis", "980,00 €"), ("devis:MontantDevis", "980 €"), ("montant_facture", 980)],
)
def test_old_repair_documents_reach_the_cost_engine(key, amount):
    claim = SimpleNamespace(extracted_fields={key: {"value": amount}, "remorquage:Montant": 225})
    assert application_estimate_inputs(claim)["quote_total"] == 980


def test_unknown_operation_text_does_not_force_replacement():
    area = {"location": "rear_bumper", "severity": "minor", "repair_method": "do not replace"}
    assert _estimate(areas=[area])["zones"][0]["lines"][0]["operation"] == "repair"


def test_motorcycle_contact_and_secondary_fall_can_affect_opposite_sides():
    areas = [
        {"location": "right_side", "parts": ["footrest_right"], "severity": "minor"},
        {"location": "left_side", "parts": ["engine_cover_left"], "severity": "moderate"},
    ]
    estimate = _estimate(vehicle_type="motorcycle", areas=areas, deductible=150)
    assert not estimate["review_reasons"] and estimate["settlement"] is not None
    areas[1]["location"] = "right_side"
    conflict = _estimate(vehicle_type="motorcycle", areas=areas, deductible=150)
    assert conflict["review_reasons"] == ["side_conflict"] and conflict["settlement"] is None
    assert [zone["priced"] for zone in conflict["zones"]] == [True, False]


@pytest.mark.parametrize(
    "fields,area,reason",
    [
        ({"VehicleType": "scooter"}, {"location": "right_side"}, "incomplete_damage"),
        ({"VehicleType": "truck"}, {"parts": ["hood"]}, "vehicle_conflict"),
        (
            {"form:LicensePlate": "AA-123-AA", "quote:LicensePlate": "BB-123-BB"},
            {"parts": ["hood"]},
            "vehicle_conflict",
        ),
        (
            {"form:VehicleMake": "Renault", "quote:VehicleMake": "Peugeot"},
            {"parts": ["hood"]},
            "vehicle_conflict",
        ),
        ({"VehicleType": "motorcycle"}, {"parts": ["front_door_right"]}, "incompatible_parts"),
    ],
)
def test_stored_claim_requires_actual_compatible_parts_and_one_vehicle(fields, area, reason):
    claim = SimpleNamespace(id="case", extracted_fields=fields)
    estimate = estimate_for_application(claim, [area])
    assert estimate["review_reasons"] == [reason]
    assert not estimate["priced"] and estimate["settlement"] is None


def test_unpriced_structural_work_blocks_settlement_but_keeps_observed_costs():
    claim = SimpleNamespace(
        id="case",
        extracted_fields={
            "VehicleType": "motorcycle",
            "ClaimCountry": "CH",
            "RepairInvoiceTotal": 1450,
            "Franchise": 0,
        },
        markdown_pages=[{"image_analysis": {"fields": {"StructuralDamageSuspected": True}}}],
    )
    areas = [{"location": "front", "parts": ["fork"]}]
    partial = estimate_for_application(claim, areas)
    assert partial["currency"] == "CHF" and partial["totals"]["total"] > 0
    assert partial["review_reasons"] == ["inspection_required"]
    assert partial["settlement"] is partial["quote"] is None
    claim.markdown_pages = []
    complete = estimate_for_application(claim, areas)
    assert complete["quote"]["amount"] == 1450
    assert complete["settlement"]["deductible_known"] and complete["settlement"]["deductible"] == 0


def test_the_same_claim_always_gets_the_same_estimate():
    assert _estimate(make="Peugeot", year=2021) == _estimate(make="Peugeot", year=2021)
    assert (
        _estimate(make="Peugeot", seed="claim-2")["totals"]["total"]
        != _estimate(make="Peugeot")["totals"]["total"]
    )


@pytest.mark.parametrize(
    ("make", "tier"),
    [
        ("Dacia Sandero", "economy"),
        ("Renault Clio", "generalist"),
        ("Mercedes-Benz Classe C", "premium"),
        ("Alfa Romeo Giulia", "premium"),
        ("Porsche 911", "luxury"),
    ],
)
def test_brand_tier_uses_the_longest_known_brand(make, tier):
    assert brand_tier(make)[1:] == (tier, True)


def test_unknown_brand_is_priced_as_a_generalist_and_flagged():
    assert brand_tier("Zorglub X1") == ("Zorglub X1", "generalist", False)


def test_dearer_brands_cost_more_for_the_same_damage():
    totals = [
        _estimate(make=make, year=2020)["totals"]["total"]
        for make in ("Dacia", "Renault", "BMW", "Porsche")
    ]
    assert totals == sorted(totals) and len(set(totals)) == 4


def test_a_part_is_priced_once_in_the_most_specific_zone():
    estimate = _estimate(make="Renault", year=2020)
    priced = [line["part"] for zone in estimate["zones"] for line in zone["lines"]]
    assert len(priced) == len(set(priced))
    zones = {zone["area_id"]: zone for zone in estimate["zones"]}
    assert "hood" in [line["part"] for line in zones["c"]["lines"]]
    assert "hood" in zones["a"]["included_parts"] and "c" in zones["a"]["included_in"]


def test_a_part_named_by_two_zones_is_priced_in_the_narrower_one():
    areas = [
        {
            "area_id": "front",
            "location": "front",
            "severity": "severe",
            "parts": ["hood", "grille"],
        },
        {"area_id": "hood", "location": "hood", "severity": "severe", "parts": ["hood"]},
    ]
    zones = {zone["area_id"]: zone for zone in _estimate(areas=areas)["zones"]}
    assert [line["part"] for line in zones["hood"]["lines"]] == ["hood"]
    assert zones["front"]["included_parts"] == ["hood"] and zones["front"]["included_in"] == [
        "hood"
    ]


def test_a_second_view_can_require_replacement_without_billing_the_part_twice():
    areas = [
        {"location": "rear_bumper", "severity": "minor"},
        {"location": "rear", "parts": ["rear_bumper", "tail_light_left"], "severity": "severe"},
    ]
    for views in (areas, areas[::-1]):
        zones = _estimate(areas=views)["zones"]
        bumper = [line for zone in zones for line in zone["lines"] if line["part"] == "rear_bumper"]
        assert [line["operation"] for line in bumper] == ["replace"]


def test_scooter_corner_uses_the_right_side_and_never_bills_a_repeated_area_twice():
    area = {"area_id": "impact", "location": "front_right", "severity": "moderate"}
    vehicle = {"make": "Honda", "model": "PCX 125", "vehicle_type": "scooter", "deductible": 150}
    single = _estimate(**vehicle, areas=[area])
    repeated = _estimate(**vehicle, areas=[area, area])
    first, second = repeated["zones"]
    assert {line["part"] for line in first["lines"]} == {"front_fairing", "mirror_right"}
    assert first["area_id"] != second["area_id"]
    assert second["included_in"] == ["impact"] and not second["lines"]
    assert repeated["totals"] == single["totals"]
    assert repeated["settlement"]["net"] == pytest.approx(single["totals"]["total"] - 150)


def test_totals_add_up():
    estimate = _estimate(make="BMW", year=2022, airbag_deployed=True)
    totals = estimate["totals"]
    components = sum(totals[key] for key in ("parts", "labour", "paint", "ingredients", "fees"))
    assert totals["excl_vat"] == pytest.approx(components, abs=0.05)
    assert totals["excl_vat"] + totals["vat"] == pytest.approx(totals["total"], abs=0.01)
    assert totals["damage"] + totals["fees_total"] == pytest.approx(totals["total"], abs=0.01)
    zone_sum = sum(zone["total"] for zone in estimate["zones"])
    assert zone_sum == pytest.approx(totals["damage"], abs=0.01)
    fees = {fee["code"] for fee in estimate["fees"]}
    assert {"towing", "adas_calibration"} <= fees


def test_a_moderate_dent_is_repaired_and_a_severe_one_replaced():
    def operations(severity):
        area = {"location": "rear_right", "severity": severity, "parts": ["rear_door_right"]}
        return {line["operation"] for line in _estimate(areas=[area])["zones"][0]["lines"]}

    assert operations("moderate") == {"repair"}
    assert operations("severe") == {"replace"}


@pytest.mark.parametrize(
    ("ratio", "rule", "basis"),
    [
        (1.05, "PAY-001-A", "quote"),
        (1.20, "PAY-001-B", "reference"),
        (1.60, "PAY-001-C", "reference"),
    ],
)
def test_garage_quote_is_checked_against_the_reference(ratio, rule, basis):
    reference = _estimate(make="Renault", year=2020)["totals"]["total"]
    estimate = _estimate(
        make="Renault", year=2020, quote_total=round(reference * ratio, 2), deductible=300
    )
    assert estimate["quote"]["rule"] == rule
    settlement = estimate["settlement"]
    assert settlement["basis"] == basis
    assert settlement["net"] == pytest.approx(settlement["gross"] - 300, abs=0.01)


@pytest.mark.parametrize(
    "threshold,below,above",
    [
        (110, "aligned", "justification_required"),
        (125, "justification_required", "independent_appraisal"),
    ],
)
def test_quote_review_thresholds_do_not_round_away_a_cent(threshold, below, above):
    vehicle = {"vehicle_type": "motorcycle", "areas": [{"location": "left_side"}]}
    cents = round(_estimate(**vehicle)["totals"]["total"] * 100)
    limit = cents * threshold // 100
    assert _estimate(**vehicle, quote_total=limit / 100)["quote"]["status"] == below
    assert _estimate(**vehicle, quote_total=(limit + 1) / 100)["quote"]["status"] == above


def test_swiss_claims_are_priced_in_chf_with_swiss_rates_and_vat():
    france = _estimate(make="Renault", year=2020)
    swiss = _estimate(make="Renault", year=2020, country="CH")
    assert (swiss["currency"], swiss["vat_rate"]) == ("CHF", 0.081)
    assert swiss["garage"]["rates"]["T1"] > 2 * france["garage"]["rates"]["T1"] * 0.9


def test_unknown_locations_are_returned_unpriced():
    estimate = _estimate(areas=[{"area_id": "x", "location": "undercarriage"}])
    assert estimate["unpriced_areas"] == ["x"]
    assert estimate["totals"]["total"] == 0 and estimate["immobilisation_days"] == 0


def test_towing_alone_cannot_justify_a_payout_or_quote_comparison():
    estimate = _estimate(
        year=2021,
        areas=[{"location": "unknown", "severity": "severe"}],
        airbag_deployed=True,
        quote_total=4000,
    )
    assert estimate["priced"] is False
    assert estimate["totals"]["total"] == 0
    assert estimate["settlement"] is estimate["quote"] is estimate["total_loss"] is None


def test_repair_cost_below_the_deductible_has_a_real_zero_payout():
    estimate = _estimate(areas=[{"location": "hood", "severity": "minor"}], deductible=5000)
    assert estimate["priced"] is True
    assert estimate["settlement"]["gross"] > 0
    assert estimate["settlement"]["net"] == 0


def test_an_old_cheap_car_with_heavy_damage_is_an_economic_total_loss():
    areas = _FRONT + [{"area_id": "d", "location": "left_side", "severity": "severe"}]
    estimate = _estimate(make="Dacia", year=2009, areas=areas, airbag_deployed=True)
    assert estimate["total_loss"]["status"] == "economic_total_loss"


@pytest.mark.parametrize(
    ("value", "year"),
    [
        ("2021", 2021),
        (2019, 2019),
        ("15/03/2018", 2018),
        ("2017-06-01", 2017),
        ("Peugeot 2008 (2021)", 2021),
        ("n/a", None),
    ],
)
def test_year_of_reads_years_and_dates(value, year):
    assert year_of(value) == year


def test_application_inputs_come_from_extracted_fields_and_the_llm_settlement():
    app_md = SimpleNamespace(
        id="app-pp-auto-001",
        persona="automotive_claims",
        extracted_fields={
            "llm_extracted:MarqueVehicule": {"value": "BMW"},
            "llm_extracted:ModeleVehicule": {"value": "Série 3 320d"},
            "cu:DateMiseEnCirculation": {"value": "12/04/2021"},
            "llm_extracted:MontantReparation": {"value": "14 500,00 €"},
        },
        llm_outputs={
            "payout_recommendation": {
                "settlement_analysis": {"parsed": {"policy_application": {"deductible": "600 €"}}}
            }
        },
        markdown_pages=[
            {"image_analysis": {"fields": {"AirbagDeployed": "true", "VehicleMakeModel": "x"}}}
        ],
    )
    inputs = application_estimate_inputs(app_md)
    assert inputs["make"] == "BMW" and inputs["model"] == "Série 3 320d"
    assert inputs["year"] == 2021 and inputs["country"] == "FR"
    assert inputs["quote_total"] == 14500 and inputs["deductible"] == 600
    assert inputs["airbag_deployed"] is True


def test_the_make_falls_back_to_a_known_brand_read_on_the_photo():
    app_md = SimpleNamespace(
        id="x",
        extracted_fields={},
        llm_outputs={},
        markdown_pages=[{"image_analysis": {"fields": {"VehicleMakeModel": "Peugeot 208"}}}],
    )
    inputs = application_estimate_inputs(app_md)
    assert (inputs["make"], inputs["model"]) == ("Peugeot", "208")


def test_the_documents_vehicle_wins_over_a_car_read_on_a_photo():
    app_md = SimpleNamespace(
        id="x",
        extracted_fields={
            "llm_extracted:Vehicule": {
                "value": "BMW Série 3 320d (2022), immatriculation GH-892-LP"
            },
        },
        llm_outputs={
            "payout_recommendation": {
                "settlement_analysis": {"parsed": {"policy_application": {"deductible": 0}}}
            }
        },
        markdown_pages=[{"image_analysis": {"fields": {"VehicleMakeModel": "Honda"}}}],
    )
    inputs = application_estimate_inputs(app_md)
    assert (inputs["make"], inputs["model"], inputs["year"]) == ("BMW", "Série 3 320d", 2022)
    # A 0 written by the analysis is "not stated", not a zero deductible.
    assert inputs["deductible"] is None
