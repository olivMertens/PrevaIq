"""Simulated repair cost reference for motor claims.

PrevaIQ has no real parts catalogue or garage tariff: this module plays the part of the
pricing reference an expert would use. Every price is invented but coherent:

* the make sets a tier (economy, generalist, premium, luxury) that scales part prices and
  hourly rates;
* each damaged zone becomes repair lines (part replaced or repaired) priced with French
  labour levels T1 (fitting), T2 (panel work) and T3 (structure), paint labour and paint
  ingredients;
* a recent vehicle goes to a brand dealer, an older one to an approved body shop;
* related costs (towing, ADAS calibration, geometry, air-conditioning) follow the parts;
* VAT and currency follow the claim's jurisdiction (France or Switzerland).

The same inputs always give the same estimate: small per-claim price variations come from
a hash of the claim, never from a random generator.
"""

from __future__ import annotations

import hashlib
import math
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable, Literal, Mapping, Optional

from ..jurisdiction import application_jurisdiction, parse_amount
from ..personas import VEHICLE_PARTS

GENERATOR_NAME = "PrevaIQ repair cost reference"
GENERATOR_VERSION = "2026.2"

VehicleType = Literal["car", "hatchback", "sedan", "suv", "scooter"]
# Relative cost of car parts and vehicle value. Untyped claims keep the original tariff.
_CAR_FACTORS = {"car": 1.0, "hatchback": 0.85, "sedan": 1.0, "suv": 1.2}

ZONES = (
    "front", "front_left", "front_right", "left_side", "right_side",
    "rear", "rear_left", "rear_right", "roof", "hood", "trunk", "windshield",
)  # fmt: skip

SEVERITIES = ("minor", "moderate", "severe", "total_loss")


@dataclass(frozen=True)
class Tier:
    parts: float  # multiplier on generalist part prices
    dealer: tuple[float, float, float]  # T1, T2, T3 hourly rates excl. VAT at a brand dealer
    approved: tuple[float, float, float]  # same at an approved independent body shop
    paint: float  # paint labour per hour
    ingredients: float  # paint ingredients per paint hour
    new_price: float  # typical new vehicle price, for the total-loss check


TIERS: dict[str, Tier] = {
    "economy": Tier(0.82, (64, 70, 78), (56, 62, 68), 66, 34, 17_500),
    "generalist": Tier(1.0, (70, 78, 86), (60, 66, 74), 72, 38, 27_000),
    "premium": Tier(1.55, (92, 102, 115), (76, 84, 94), 96, 46, 48_000),
    "luxury": Tier(2.9, (135, 150, 170), (135, 150, 170), 140, 62, 135_000),
}

_SCOOTER_TIERS = {
    "generalist": Tier(1.0, (60, 68, 76), (48, 56, 64), 58, 22, 3_800),
    "premium": Tier(1.35, (78, 86, 95), (60, 68, 78), 72, 28, 6_500),
}
_SCOOTER_BRANDS = {
    "generalist": ("Honda", "Yamaha", "Peugeot", "Piaggio", "Kymco", "SYM", "Suzuki"),
    "premium": ("BMW", "Vespa"),
}


@dataclass(frozen=True)
class Market:
    currency: str
    vat: float
    rates: float  # multiplier on hourly rates and fees
    parts: float  # multiplier on part prices


MARKETS: dict[str, Market] = {
    "FR": Market("EUR", 0.20, 1.0, 1.0),
    "CH": Market("CHF", 0.081, 2.1, 1.25),
}

_BRANDS: dict[str, tuple[str, ...]] = {
    "economy": ("Dacia", "Lada", "MG", "SsangYong", "KGM", "Leapmotor"),
    "generalist": (
        "Renault", "Peugeot", "Citroën", "Fiat", "Opel", "Ford", "Toyota", "Volkswagen", "VW",
        "Skoda", "Seat", "Cupra", "Nissan", "Hyundai", "Kia", "Suzuki", "Mazda", "Honda",
        "Mitsubishi", "Smart", "Jeep", "Lancia", "Subaru", "BYD", "Chevrolet",
    ),
    "premium": (
        "BMW", "Audi", "Mercedes-Benz", "Mercedes", "Volvo", "Lexus", "DS", "Alfa Romeo",
        "Mini", "Tesla", "Land Rover", "Range Rover", "Jaguar", "Polestar", "Genesis",
        "Infiniti", "Lynk & Co",
    ),
    "luxury": (
        "Porsche", "Maserati", "Bentley", "Ferrari", "Lamborghini", "Aston Martin",
        "Rolls-Royce", "McLaren", "Lotus",
    ),
}  # fmt: skip


def _normalized(text: str) -> str:
    plain = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return " ".join(plain.lower().replace("-", " ").split())


_BRAND_INDEX: dict[str, tuple[str, str]] = {
    _normalized(name): (name, tier) for tier, names in _BRANDS.items() for name in names
}
_SCOOTER_BRAND_INDEX = {
    _normalized(name): (name, tier) for tier, names in _SCOOTER_BRANDS.items() for name in names
}


def brand_tier(make: str, vehicle_type: VehicleType = "car") -> tuple[str, str, bool]:
    """(brand, tier, known) for a make such as "BMW Série 3": the longest known brand prefix."""
    text = _normalized(make)
    index = _SCOOTER_BRAND_INDEX if vehicle_type == "scooter" else _BRAND_INDEX
    for key in sorted(index, key=len, reverse=True):
        if text == key or text.startswith(key + " "):
            name, tier = index[key]
            return name, tier, True
    return (str(make or "").strip(), "generalist", False)


@dataclass(frozen=True)
class Part:
    price: float  # generalist list price excl. VAT, in EUR
    fit_hours: float  # remove and fit a new part
    fit_level: str  # labour level of the fitting: T1, T2 or T3
    paint_hours: float  # 0 when the part is not painted
    repair_hours: float  # T2 panel work; 0 when the part is always replaced


_SINGLE_PARTS = {
    "front_bumper": Part(520, 1.8, "T1", 2.8, 2.2),
    "rear_bumper": Part(480, 1.6, "T1", 2.7, 2.2),
    "grille": Part(190, 0.5, "T1", 0, 0),
    "hood": Part(610, 1.2, "T1", 3.4, 3.5),
    "trunk_lid": Part(720, 1.6, "T1", 3.3, 3.5),
    "roof": Part(820, 12.0, "T3", 4.2, 6.0),
    "windshield": Part(460, 1.8, "T1", 0, 0),
    "rear_window": Part(330, 1.5, "T1", 0, 0),
    "rear_panel": Part(260, 4.5, "T3", 2.0, 2.5),
    "front_crossmember": Part(420, 4.0, "T3", 0.6, 0),
    "radiator": Part(390, 2.0, "T2", 0, 0),
    "airbag": Part(980, 2.0, "T2", 0, 0),
}
_SIDED_PARTS = {
    "headlight": Part(560, 1.0, "T1", 0, 0),
    "tail_light": Part(210, 0.6, "T1", 0, 0),
    "front_fender": Part(280, 1.6, "T1", 2.4, 2.5),
    "front_door": Part(720, 2.4, "T2", 3.0, 3.0),
    "rear_door": Part(680, 2.4, "T2", 3.0, 3.0),
    "rear_quarter": Part(460, 8.0, "T3", 3.3, 4.0),
    "mirror": Part(210, 0.6, "T1", 0.8, 0),
    "side_window": Part(190, 1.0, "T1", 0, 0),
    "rocker_panel": Part(240, 5.5, "T3", 2.2, 3.0),
}
_WHEEL = Part(260, 0.5, "T1", 0, 0)

PARTS: dict[str, Part] = {
    **_SINGLE_PARTS,
    **{f"{name}_{side}": part for name, part in _SIDED_PARTS.items() for side in ("left", "right")},
    **{f"wheel_{axle}_{side}": _WHEEL for axle in ("front", "rear") for side in ("left", "right")},
}
if set(PARTS) != set(VEHICLE_PARTS):  # pragma: no cover - guarded by the test suite
    raise RuntimeError("repair cost catalogue and VEHICLE_PARTS differ")

_SCOOTER_PARTS = {
    "front_fairing": Part(185, 0.9, "T1", 1.0, 0.8),
    "front_mudguard": Part(85, 0.5, "T1", 0.5, 0.5),
    "headlight": Part(240, 0.6, "T1", 0, 0),
    "fork": Part(465, 2.4, "T3", 0, 0),
    "rear_fairing": Part(155, 0.8, "T1", 0.9, 0.7),
    "tail_light": Part(115, 0.5, "T1", 0, 0),
    "exhaust": Part(320, 0.7, "T1", 0, 0),
    "windshield": Part(125, 0.4, "T1", 0, 0),
    **{f"mirror_{side}": Part(52, 0.2, "T1", 0, 0) for side in ("left", "right")},
    **{f"fairing_{side}": Part(145, 0.7, "T1", 0.8, 0.7) for side in ("left", "right")},
    **{f"wheel_{axle}": Part(210, 0.7, "T2", 0, 0) for axle in ("front", "rear")},
}

_LEVEL_INDEX = {"T1": 0, "T2": 1, "T3": 2}


def _mirror(lines: dict[str, list[tuple[str, str]]]) -> dict[str, list[tuple[str, str]]]:
    def swap(code: str) -> str:
        if code.endswith("_left"):
            return code[: -len("left")] + "right"
        if code.endswith("_right"):
            return code[: -len("right")] + "left"
        return code

    return {severity: [(swap(part), op) for part, op in items] for severity, items in lines.items()}


_FRONT_LEFT = {
    "minor": [("front_bumper", "repair")],
    "moderate": [
        ("front_bumper", "replace"),
        ("front_fender_left", "repair"),
        ("headlight_left", "replace"),
    ],
    "severe": [
        ("front_bumper", "replace"),
        ("front_fender_left", "replace"),
        ("headlight_left", "replace"),
        ("hood", "repair"),
        ("front_crossmember", "replace"),
    ],
}
_REAR_LEFT = {
    "minor": [("rear_bumper", "repair")],
    "moderate": [
        ("rear_bumper", "replace"),
        ("tail_light_left", "replace"),
        ("rear_quarter_left", "repair"),
    ],
    "severe": [
        ("rear_bumper", "replace"),
        ("tail_light_left", "replace"),
        ("rear_quarter_left", "replace"),
        ("trunk_lid", "repair"),
        ("rear_panel", "replace"),
    ],
}
_LEFT_SIDE = {
    "minor": [("front_door_left", "repair")],
    "moderate": [("front_door_left", "repair"), ("rear_door_left", "repair")],
    "severe": [
        ("front_door_left", "replace"),
        ("rear_door_left", "replace"),
        ("rocker_panel_left", "replace"),
        ("mirror_left", "replace"),
    ],
}


def _panel(part: str) -> dict[str, list[tuple[str, str]]]:
    return {
        "minor": [(part, "repair")],
        "moderate": [(part, "repair")],
        "severe": [(part, "replace")],
    }


# Parts a zone usually needs at each severity, when the analysis names no part.
_SCOOTER_LEFT = {
    "minor": [("fairing_left", "repair")],
    "moderate": [("fairing_left", "replace"), ("mirror_left", "replace")],
    "severe": [
        ("fairing_left", "replace"),
        ("mirror_left", "replace"),
        ("rear_fairing", "replace"),
    ],
}
_SCOOTER_FRONT_LEFT = {
    "minor": [("front_fairing", "repair")],
    "moderate": [("front_fairing", "replace"), ("mirror_left", "replace")],
    "severe": [("front_fairing", "replace"), ("fairing_left", "replace"), ("fork", "replace")],
}
_SCOOTER_REAR_LEFT = {
    "minor": [("rear_fairing", "repair")],
    "moderate": [("rear_fairing", "replace"), ("fairing_left", "repair")],
    "severe": [("rear_fairing", "replace"), ("fairing_left", "replace"), ("wheel_rear", "replace")],
}
_SCOOTER_ZONES = {
    "front": {
        "minor": [("front_fairing", "repair")],
        "moderate": [("front_fairing", "replace"), ("headlight", "replace")],
        "severe": [("front_fairing", "replace"), ("headlight", "replace"), ("fork", "replace")],
    },
    "rear": {
        "minor": [("rear_fairing", "repair")],
        "moderate": [("rear_fairing", "replace"), ("tail_light", "replace")],
        "severe": [
            ("rear_fairing", "replace"),
            ("tail_light", "replace"),
            ("wheel_rear", "replace"),
        ],
    },
    "left_side": _SCOOTER_LEFT,
    "right_side": _mirror(_SCOOTER_LEFT),
    "front_left": _SCOOTER_FRONT_LEFT,
    "front_right": _mirror(_SCOOTER_FRONT_LEFT),
    "rear_left": _SCOOTER_REAR_LEFT,
    "rear_right": _mirror(_SCOOTER_REAR_LEFT),
}

ZONE_PARTS: dict[str, dict[str, list[tuple[str, str]]]] = {
    "front": {
        "minor": [("front_bumper", "repair")],
        "moderate": [("front_bumper", "replace"), ("grille", "replace")],
        "severe": [
            ("front_bumper", "replace"),
            ("grille", "replace"),
            ("hood", "replace"),
            ("headlight_left", "replace"),
            ("headlight_right", "replace"),
            ("front_crossmember", "replace"),
            ("radiator", "replace"),
        ],
    },
    "front_left": _FRONT_LEFT,
    "front_right": _mirror(_FRONT_LEFT),
    "left_side": _LEFT_SIDE,
    "right_side": _mirror(_LEFT_SIDE),
    "rear": {
        "minor": [("rear_bumper", "repair")],
        "moderate": [("rear_bumper", "replace"), ("trunk_lid", "repair")],
        "severe": [
            ("rear_bumper", "replace"),
            ("trunk_lid", "replace"),
            ("tail_light_left", "replace"),
            ("tail_light_right", "replace"),
            ("rear_panel", "replace"),
        ],
    },
    "rear_left": _REAR_LEFT,
    "rear_right": _mirror(_REAR_LEFT),
    "hood": _panel("hood"),
    "trunk": _panel("trunk_lid"),
    "roof": _panel("roof"),
    "windshield": {severity: [("windshield", "replace")] for severity in SEVERITIES[:3]},
}

# Location codes the analyses use that name a zone or a part rather than ZONES.
ZONE_ALIASES = {
    "driver_side": "left_side",
    "passenger_side": "right_side",
    "side_left": "left_side",
    "side_right": "right_side",
    "left": "left_side",
    "right": "right_side",
}
PART_ALIASES = {
    "bumper": "front_bumper",
    "front_left_fender": "front_fender_left",
    "front_right_fender": "front_fender_right",
    "front_left_door": "front_door_left",
    "left_door_front": "front_door_left",
    "front_right_door": "front_door_right",
    "right_door_front": "front_door_right",
    "rear_left_door": "rear_door_left",
    "left_door_rear": "rear_door_left",
    "rear_right_door": "rear_door_right",
    "right_door_rear": "rear_door_right",
    "rear_left_quarter": "rear_quarter_left",
    "rear_right_quarter": "rear_quarter_right",
    "rear_left_quarter_panel": "rear_quarter_left",
    "rear_right_quarter_panel": "rear_quarter_right",
}

# Most specific first: a part or panel zone keeps its own part before a corner or a whole end
# of the vehicle claims it.
_SPECIFICITY = {
    "hood": 1, "trunk": 1, "roof": 1, "windshield": 1,
    "front_left": 2, "front_right": 2, "rear_left": 2, "rear_right": 2,
    "left_side": 3, "right_side": 3, "front": 4, "rear": 4,
}  # fmt: skip

_SEVERE_DAMAGE = {"crushed", "missing_part", "shattered", "crack"}
_REPAIR_FACTOR = {"minor": 0.5, "moderate": 1.0, "severe": 1.3, "total_loss": 1.3}

# Related costs excl. VAT, in EUR, before the market multiplier.
_FEES = {
    "towing": 190.0,
    "adas_calibration": 180.0,
    "geometry": 95.0,
    "air_conditioning": 110.0,
}
_SCOOTER_FEES = {"towing": 95.0, "geometry": 55.0}
_ADAS_SINCE = 2018
_ADAS_PARTS = {"windshield", "front_bumper", "grille"}
_GEOMETRY_PARTS = {"front_crossmember", "rocker_panel_left", "rocker_panel_right"} | {
    f"wheel_{axle}_{side}" for axle in ("front", "rear") for side in ("left", "right")
}
_HOURS_PER_DAY = 7.0


def _code(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_").replace(" ", "_")


def _severity(value: Any) -> str:
    code = _code(value)
    return code if code in SEVERITIES else "moderate"


def _variation(seed: str, key: str, spread: float) -> float:
    """Stable factor in [1 - spread, 1 + spread] for this claim and key."""
    digest = hashlib.sha256(f"{seed}|{key}".encode()).digest()
    unit = int.from_bytes(digest[:4], "big") / 0xFFFFFFFF
    return 1 - spread + 2 * spread * unit


def _money(value: float) -> float:
    return round(value + 1e-9, 2)


def _year(value: Any) -> Optional[int]:
    try:
        year = int(float(value))
    except (TypeError, ValueError):
        return None
    return year if 1950 <= year <= 2100 else None


def _operation(part: Part, requested: str) -> str:
    return "repair" if requested == "repair" and part.repair_hours > 0 else "replace"


def _requested_operation(area: dict, severity: str) -> str:
    damage = {_code(item) for item in area.get("damage_types") or []}
    method = _code(area.get("repair_method"))
    if "replace" in method or severity in {"severe", "total_loss"} or damage & _SEVERE_DAMAGE:
        return "replace"
    return "repair"


def _area_parts(area: dict, severity: str, *, scooter: bool = False) -> list[tuple[str, str]]:
    """Parts and operations of a damage area; empty when its location is not priceable."""
    catalogue = _SCOOTER_PARTS if scooter else PARTS
    parts = [_code(part) for part in area.get("parts") or []]
    parts = [PART_ALIASES.get(part, part) for part in parts]
    known = [part for part in dict.fromkeys(parts) if part in catalogue]
    if known:
        operation = _requested_operation(area, severity)
        return [(part, operation) for part in known]
    if parts and (scooter or any(part in _SCOOTER_PARTS for part in parts)):
        return []
    location = _code(area.get("location"))
    part = PART_ALIASES.get(location, location)
    if part in catalogue:
        return [(part, _requested_operation(area, severity))]
    zone = ZONE_ALIASES.get(location, location)
    defaults = (_SCOOTER_ZONES if scooter else ZONE_PARTS).get(zone)
    if not defaults:
        return []
    return list(defaults["severe" if severity == "total_loss" else severity])


def _specificity(area: dict, catalogue: dict[str, Part]) -> tuple[int, int]:
    """Pricing order: a part location, then the narrowest zone; named parts before defaults."""
    location = _code(area.get("location"))
    if PART_ALIASES.get(location, location) in catalogue:
        return (0, 0)
    zone = _SPECIFICITY.get(ZONE_ALIASES.get(location, location), 5)
    return (zone, 0 if area.get("parts") else 1)


def is_priceable(area: dict) -> bool:
    """Whether the reference can price an area: it names part codes, a part or a zone code."""
    return bool(_area_parts(area, _severity(area.get("severity"))))


def estimate_repair_costs(
    *,
    vehicle_type: VehicleType = "car",
    make: str = "",
    model: str = "",
    year: Any = None,
    areas: Iterable[dict],
    country: str = "FR",
    seed: str = "",
    reference_year: int = 2026,
    deductible: Optional[float] = None,
    quote_total: Optional[float] = None,
    airbag_deployed: bool = False,
) -> dict:
    """Reference repair estimate for the damaged areas of a vehicle.

    ``areas`` are dicts with ``location`` (a zone of ``ZONES``, an alias or a part code),
    ``severity`` and optionally ``parts`` (codes from the vehicle's catalogue), ``damage_types``,
    ``repair_method`` and ``area_id``. A part is priced once, in the most specific area
    that names it; the other areas show it as included. Areas whose location names no zone
    or part are returned unpriced. Without repair lines there is no basis for a
    settlement, a quote comparison or an economic total loss assessment.
    """
    market = MARKETS.get(country, MARKETS["FR"])
    scooter = vehicle_type == "scooter"
    catalogue = _SCOOTER_PARTS if scooter else PARTS
    size_factor = 1.0 if scooter else _CAR_FACTORS[vehicle_type]
    brand, tier_code, brand_known = brand_tier(make, vehicle_type)
    tier = (_SCOOTER_TIERS if scooter else TIERS)[tier_code]
    vehicle_year = _year(year)
    age = reference_year - vehicle_year if vehicle_year else None
    garage = "dealer" if tier_code == "luxury" or (age is not None and age <= 3) else "approved"
    rates = tier.dealer if garage == "dealer" else tier.approved
    rate_factor = market.rates * _variation(seed, "rates", 0.04)
    hourly = {level: _money(rates[index] * rate_factor) for level, index in _LEVEL_INDEX.items()}
    paint_rate = _money(tier.paint * rate_factor)
    ingredient_rate = _money(tier.ingredients * market.rates)

    items = [dict(area) for area in areas]
    # Repeated IDs must not make two zones share a bill, even in older assessments.
    used_ids: set[str] = set()
    next_id = len(items)
    for index, area in enumerate(items):
        area_id = str(area.get("area_id") or area.get("id") or f"area-{index}")
        while area_id in used_ids:
            area_id = f"area-{next_id}"
            next_id += 1
        area["area_id"] = area_id
        used_ids.add(area_id)
    priced_by: dict[str, str] = {}
    zone_lines: dict[str, list[dict]] = {area["area_id"]: [] for area in items}
    zone_included: dict[str, list[str]] = {area["area_id"]: [] for area in items}
    unpriced: list[str] = []

    for area in sorted(items, key=lambda item: _specificity(item, catalogue)):
        severity = _severity(area.get("severity"))
        wanted = _area_parts(area, severity, scooter=scooter)
        if not wanted:
            unpriced.append(area["area_id"])
            continue
        for code, requested in wanted:
            if code in priced_by:
                zone_included[area["area_id"]].append(code)
                continue
            priced_by[code] = area["area_id"]
            part = catalogue[code]
            operation = _operation(part, requested)
            if operation == "replace":
                level = part.fit_level
                hours = part.fit_hours
                parts_cost = part.price * tier.parts * market.parts * size_factor
                parts_cost *= _variation(seed, code, 0.06)
            else:
                level = "T2"
                hours = round(part.repair_hours * _REPAIR_FACTOR[severity], 1)
                parts_cost = 0.0
            paint_hours = part.paint_hours
            line = {
                "part": code,
                "operation": operation,
                "labour_level": level,
                "labour_hours": hours,
                "paint_hours": paint_hours,
                "parts": _money(parts_cost),
                "labour": _money(hours * hourly[level]),
                "paint": _money(paint_hours * paint_rate),
                "ingredients": _money(paint_hours * ingredient_rate),
            }
            line["total_excl_vat"] = _money(
                line["parts"] + line["labour"] + line["paint"] + line["ingredients"]
            )
            zone_lines[area["area_id"]].append(line)

    vat = market.vat
    zones = []
    for area in items:
        lines = zone_lines[area["area_id"]]
        excl = _money(sum(line["total_excl_vat"] for line in lines))
        included = zone_included[area["area_id"]]
        zones.append(
            {
                "area_id": area["area_id"],
                "location": str(area.get("location") or "unknown"),
                "severity": _severity(area.get("severity")),
                "priced": area["area_id"] not in unpriced,
                "lines": lines,
                "included_parts": included,
                "included_in": sorted({priced_by[code] for code in included}),
                "total_excl_vat": excl,
                "total": _money(excl * (1 + vat)),
            }
        )

    lines = [line for zone in zones for line in zone["lines"]]
    replaced = {line["part"] for line in lines if line["operation"] == "replace"}
    severe = any(zone["severity"] in {"severe", "total_loss"} for zone in zones)
    fees = []
    if lines and (severe or airbag_deployed):
        fees.append("towing")
    if not scooter and replaced & _ADAS_PARTS and vehicle_year and vehicle_year >= _ADAS_SINCE:
        fees.append("adas_calibration")
    geometry_parts = {"fork", "wheel_front", "wheel_rear"} if scooter else _GEOMETRY_PARTS
    if priced_by.keys() & geometry_parts:
        fees.append("geometry")
    if "radiator" in replaced:
        fees.append("air_conditioning")
    fee_items = []
    fee_rates = _SCOOTER_FEES if scooter else _FEES
    for code in fees:
        amount = fee_rates[code] * market.rates
        if code == "adas_calibration" and tier_code in {"premium", "luxury"}:
            amount *= 1.3
        excl = _money(amount)
        fee_items.append({"code": code, "total_excl_vat": excl, "total": _money(excl * (1 + vat))})

    def total_of(key: str) -> float:
        return _money(sum(line[key] for line in lines))

    damage_total = _money(sum(zone["total"] for zone in zones))
    fees_total = _money(sum(fee["total"] for fee in fee_items))
    fees_excl = _money(sum(fee["total_excl_vat"] for fee in fee_items))
    excl_total = _money(
        sum(zone["total_excl_vat"] for zone in zones) + sum(f["total_excl_vat"] for f in fee_items)
    )
    grand_total = _money(damage_total + fees_total)
    labour_hours = round(sum(line["labour_hours"] for line in lines), 1)
    paint_hours = round(sum(line["paint_hours"] for line in lines), 1)
    days = 0
    if lines:
        days = math.ceil((labour_hours + paint_hours) / _HOURS_PER_DAY) + (
            2 if replaced and tier_code in {"premium", "luxury"} else 1
        )

    total_loss = None
    if lines and vehicle_year:
        depreciation = max(0.15, 0.85 * 0.9 ** max(age - 1, 0)) if age and age > 0 else 0.92
        value = (
            tier.new_price
            * size_factor
            * market.parts
            * depreciation
            * _variation(seed, "value", 0.08)
        )
        value = _money(value)
        ratio = round(grand_total / value, 3) if value else None
        status = "repairable"
        if ratio is not None and ratio >= 1:
            status = "economic_total_loss"
        elif ratio is not None and ratio >= 0.7:
            status = "review"
        total_loss = {"vehicle_value": value, "ratio": ratio, "status": status}

    quote = None
    basis_amount, basis = grand_total, "reference"
    if lines and quote_total and quote_total > 0 and grand_total > 0:
        variance = round((quote_total - grand_total) / grand_total, 3)
        if variance > 0.25:
            status, rule = "independent_appraisal", "PAY-001-C"
        elif variance > 0.10:
            status, rule = "justification_required", "PAY-001-B"
        else:
            status, rule = "aligned", "PAY-001-A"
            basis_amount, basis = quote_total, "quote"
        quote = {
            "amount": _money(quote_total),
            "variance": variance,
            "status": status,
            "rule": rule,
        }
    settlement = None
    if lines:
        applied_deductible = _money(deductible) if deductible and deductible > 0 else 0.0
        settlement = {
            "basis": basis,
            "gross": _money(basis_amount),
            "deductible": applied_deductible,
            "deductible_known": deductible is not None,
            "net": _money(max(basis_amount - applied_deductible, 0.0)),
        }

    return {
        "generator": {
            "name": GENERATOR_NAME,
            "version": GENERATOR_VERSION,
            "simulated": True,
        },
        "currency": market.currency,
        "country": country if country in MARKETS else "FR",
        "vat_rate": vat,
        "vehicle": {
            "type": vehicle_type,
            "make": brand,
            "model": str(model or "").strip(),
            "year": vehicle_year,
            "tier": tier_code,
            "brand_known": brand_known,
        },
        "garage": {
            "type": garage,
            "rates": {**hourly, "paint": paint_rate, "ingredients": ingredient_rate},
        },
        "priced": bool(lines),
        "zones": zones,
        "fees": fee_items,
        "totals": {
            "parts": total_of("parts"),
            "labour": total_of("labour"),
            "paint": total_of("paint"),
            "ingredients": total_of("ingredients"),
            "fees": fees_excl,
            "damage": damage_total,
            "fees_total": fees_total,
            "excl_vat": excl_total,
            "vat": _money(grand_total - excl_total),
            "total": grand_total,
        },
        "labour_hours": labour_hours,
        "paint_hours": paint_hours,
        "immobilisation_days": days,
        "total_loss": total_loss,
        "quote": quote,
        "settlement": settlement,
        "unpriced_areas": unpriced,
    }


# Extracted fields (claim form, quote, registration document) that give the estimate inputs,
# in order of preference.
_MAKE_FIELDS = ("VehicleMake", "MarqueVehicule", "Marque", "VehicleBrand")
_MODEL_FIELDS = ("VehicleModel", "ModeleVehicule", "Modele")
_YEAR_FIELDS = (
    "VehicleYear", "AnneeVehicule", "Annee", "DateMiseEnCirculation", "FirstRegistrationDate",
)  # fmt: skip
_QUOTE_FIELDS = ("EstimateTotal", "MontantReparation", "MontantDevis", "RepairEstimateTotal")
_DEDUCTIBLE_FIELDS = ("Deductible", "FranchiseApplicable", "Franchise", "MontantFranchise")


def _fields_by_name(extracted: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    """First non-empty value of each extracted field, by lower-case field name."""
    values: dict[str, Any] = {}
    for key, entry in (extracted or {}).items():
        name = str(key).split(":")[-1]
        value = entry
        if isinstance(entry, Mapping):
            name = str(entry.get("field_name") or name)
            value = entry.get("value")
        if value in (None, "", [], {}):
            continue
        values.setdefault(name.lower(), value)
    return values


def _first(values: dict[str, Any], names: Iterable[str]) -> Any:
    for name in names:
        value = values.get(name.lower())
        if value not in (None, ""):
            return value
    return None


def year_of(value: Any) -> Optional[int]:
    """Year of "2021", a date ("15/03/2021", "2021-03-15") or "Peugeot 2008 (2021)".

    The last four-digit year wins, so a model number that looks like a year is skipped.
    """
    year = _year(value)
    if year:
        return year
    digits = "".join(char if char.isdigit() else " " for char in str(value or ""))
    years = [int(token) for token in digits.split() if len(token) == 4 and _year(token)]
    return years[-1] if years else None


def _model_after_brand(text: str, brand: str) -> str:
    """Model part of "BMW Série 3 320d (2022), immatriculation GH-892-LP"."""
    rest = text[len(brand) :] if text.lower().startswith(brand.lower()) else ""
    return rest.partition("(")[0].partition(",")[0].strip()


def _flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"true", "yes", "oui", "ja", "1"}


def application_estimate_inputs(app_md: Any) -> dict:
    """Vehicle, quote, deductible and market of a stored motor claim."""
    values = _fields_by_name(getattr(app_md, "extracted_fields", None))
    photo: dict[str, Any] = {}
    for page in getattr(app_md, "markdown_pages", None) or []:
        reading = page.get("image_analysis") if isinstance(page, dict) else None
        for key, value in ((reading or {}).get("fields") or {}).items():
            if value not in (None, "", [], {}):
                photo.setdefault(key, value)

    make = str(_first(values, _MAKE_FIELDS) or "").strip()
    model = str(_first(values, _MODEL_FIELDS) or "").strip()
    year = year_of(_first(values, _YEAR_FIELDS))
    # The documents describe the insured vehicle; a photo may show another car.
    vehicle = str(values.get("vehicule") or "").strip()
    for described in (vehicle, str(photo.get("VehicleMakeModel") or "").strip()):
        if make or not described:
            continue
        brand, _, known = brand_tier(described)
        if known:
            make = brand
            model = model or _model_after_brand(described, brand)
    if year is None and vehicle:
        year = year_of(vehicle)

    deductible = parse_amount(_first(values, _DEDUCTIBLE_FIELDS))
    if deductible is None:
        settlement = (
            ((getattr(app_md, "llm_outputs", None) or {}).get("payout_recommendation") or {})
            .get("settlement_analysis", {})
            .get("parsed")
        ) or {}
        policy = settlement.get("policy_application") if isinstance(settlement, dict) else None
        raw = (policy or {}).get("deductible") if isinstance(policy, dict) else None
        raw = raw if raw is not None else settlement.get("deductible")
        deductible = parse_amount(raw) if raw not in (None, "") else None
        # The analysis writes 0 when no deductible is stated: keep it unknown.
        if deductible is not None and deductible <= 0:
            deductible = None

    return {
        "make": make,
        "model": model,
        "year": year,
        "country": application_jurisdiction(app_md).country,
        "deductible": deductible,
        "quote_total": parse_amount(_first(values, _QUOTE_FIELDS)),
        "airbag_deployed": _flag(photo.get("AirbagDeployed")),
    }


def estimate_for_application(app_md: Any, areas: Iterable[dict]) -> dict:
    """Reference repair estimate of a stored motor claim's damage areas."""
    return estimate_repair_costs(
        **application_estimate_inputs(app_md),
        areas=areas,
        seed=str(getattr(app_md, "id", "") or ""),
    )
