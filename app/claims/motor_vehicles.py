"""Structured vehicle identity shared by stored motor claims and repair simulations."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any, Literal, Mapping, get_args

from ..claim_narrative import is_visual_page

VehicleType = Literal["car", "hatchback", "sedan", "suv", "scooter", "motorcycle"]
TWO_WHEELERS = {"scooter", "motorcycle"}


@dataclass(frozen=True)
class Model:
    vehicle_type: VehicleType
    generation: str
    parts_factor: float
    new_price: int


def _key(value: str) -> str:
    plain = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return "".join(c for c in plain.lower() if c.isalnum())


# Illustrative profiles, not a VIN decoder. Only exact make/model aliases select a profile.
_MODELS = {
    ("Renault", "Clio IV", "Clio 4"): Model("hatchback", "Clio IV", 0.87, 17_500),
    ("Renault", "Clio V", "Clio 5"): Model("hatchback", "Clio V", 1.0, 21_500),
    ("Peugeot", "208 II", "208 2"): Model("hatchback", "208 II", 1.04, 22_000),
    ("Peugeot", "3008 II", "3008 2"): Model("suv", "3008 II", 1.08, 36_000),
    ("Peugeot", "3008 III", "3008 3"): Model("suv", "3008 III", 1.18, 41_000),
    ("BMW", "320d G20", "Série 3 320d G20"): Model("sedan", "G20", 1.12, 52_000),
    ("Honda", "PCX 125", "PCX"): Model("scooter", "PCX 125", 1.0, 3_700),
    ("Vespa", "Primavera 125"): Model("scooter", "Primavera 125", 1.0, 5_200),
    ("Yamaha", "NMAX 125", "NMAX"): Model("scooter", "NMAX 125", 1.0, 3_900),
    ("Honda", "CB500F"): Model("motorcycle", "CB500F", 0.92, 6_800),
    ("Yamaha", "YZF-R7", "R7"): Model("motorcycle", "R7", 1.22, 10_300),
    ("BMW", "R 1250 GS"): Model("motorcycle", "R 1250 GS", 1.15, 20_500),
}
_INDEX = {
    (_key(make), _key(alias)): profile
    for (make, *aliases), profile in _MODELS.items()
    for alias in aliases
}


def model_profile(make: str, model: str, year: int | None) -> Model | None:
    name = _key(model)
    brand = _key(make)
    if year:
        # Overlapping registration years do not uniquely identify a generation.
        if brand == "renault" and name == "clio":
            if 2013 <= year <= 2018:
                name = "clioiv"
            elif 2021 <= year <= 2025:
                name = "cliov"
        elif brand == "peugeot" and name == "208" and 2020 <= year <= 2026:
            name = "208ii"
        elif brand == "peugeot" and name == "3008":
            if 2017 <= year <= 2022:
                name = "3008ii"
            elif 2025 <= year <= 2026:
                name = "3008iii"
        elif brand == "bmw" and name in {"320d", "serie3320d"} and 2020 <= year <= 2026:
            name = "320dg20"
    return _INDEX.get((brand, name))


def document_fields(app_md: Any) -> dict[str, Any]:
    """Older records duplicate page-level photo readings as document fields."""
    photo_files = {
        page["file"]
        for page in getattr(app_md, "markdown_pages", None) or []
        if isinstance(page, dict) and page.get("file") and is_visual_page(page)
    }
    return {
        key: entry
        for key, entry in (getattr(app_md, "extracted_fields", None) or {}).items()
        if str(key).partition(":")[0] not in photo_files
        and not (isinstance(entry, Mapping) and entry.get("source_file") in photo_files)
    }


def field_values(extracted: Mapping[str, Any] | None) -> dict[str, list[Any]]:
    """Keep distinct observations, including competing readings from different documents."""
    values: dict[str, list[Any]] = {}
    for key, entry in (extracted or {}).items():
        name = str(key).split(":")[-1]
        value = entry
        if isinstance(entry, Mapping):
            name = str(entry.get("field_name") or name)
            value = entry.get("value")
        if value not in (None, "", [], {}):
            values.setdefault(name.lower().replace("_", ""), []).append(value)
    return values


def first(values: dict[str, list[Any]], *names: str) -> Any:
    return next((values[name.lower()][0] for name in names if values.get(name.lower())), None)


def plate(value: Any) -> str:
    return "".join(c for c in str(value or "").upper() if c.isalnum())


@dataclass
class PhotoEvidence:
    insured: list[dict]
    multiple_vehicles: bool = False
    unassigned_vehicle: bool = False


def photo_evidence(app_md: Any, values: dict[str, list[Any]] | None = None) -> PhotoEvidence:
    """Keep a shared scene for fraud checks, but never price a subject by its framing."""
    if values is None:
        values = field_values(document_fields(app_md))
    insured = plate(first(values, "LicensePlate", "Immatriculation", "LicensePlateNumber"))
    photos = PhotoEvidence([])
    for page in getattr(app_md, "markdown_pages", None) or []:
        reading = page.get("image_analysis") if isinstance(page, dict) else None
        fields = reading.get("fields") if isinstance(reading, dict) else None
        if not isinstance(fields, dict) or fields.get("Viewpoint") == "no_vehicle":
            continue
        seen = plate(fields.get("LicensePlateNumber") or fields.get("LicensePlate"))
        other_vehicles = bool(fields.get("OtherVehicles"))
        photos.multiple_vehicles |= other_vehicles
        role = fields.get("VehicleRole")
        if role == "third_party" or (insured and seen and insured != seen):
            continue
        if other_vehicles and role != "insured" and not (insured and seen == insured):
            photos.unassigned_vehicle = True
            continue
        photos.insured.append(page)
    return photos


def insured_photos(app_md: Any) -> list[dict]:
    return photo_evidence(app_md).insured


def _type(value: Any) -> str:
    code = str(value or "").strip().lower()
    if code in get_args(VehicleType):
        return code
    if code in {"estate", "van", "pickup"}:
        return "car"
    return "unknown" if code in {"", "unknown"} else "unsupported"


def vehicle_evidence(
    values: dict[str, list[Any]], photos: list[dict], profile: Model | None
) -> tuple[str, str, bool]:
    """Return type, provenance and whether insured vehicle evidence contradicts itself."""
    documents = {
        _type(value) for name in ("vehicletype", "typevehicule") for value in values.get(name, [])
    } - {"unknown"}
    observed = {_type(fields.get("VehicleType")) for fields in photos} - {"unknown"}
    plates = {plate(p.get("LicensePlateNumber") or p.get("LicensePlate")) for p in photos}
    plates.update(
        plate(value)
        for name in ("licenseplate", "immatriculation", "licenseplatenumber")
        for value in values.get(name, [])
    )
    kinds = documents | observed
    if profile:
        kinds.add(profile.vehicle_type)
    if kinds & {"hatchback", "sedan", "suv"}:
        kinds.discard("car")
    vins = {plate(value) for value in values.get("vehiclevin", [])}
    makes = {
        _key(str(value))
        for name in ("vehiclemake", "marquevehicule", "vehiclebrand")
        for value in values.get(name, [])
    }
    if len(kinds) > 1 or len(plates - {""}) > 1 or len(vins - {""}) > 1 or len(makes) > 1:
        return "unknown", "unknown", True
    if "unsupported" in kinds:
        return "unknown", "unknown", True
    if not kinds:
        return "unknown", "unknown", False
    kind = kinds.pop()
    source = "document" if kind in documents else "photo" if kind in observed else "catalogue"
    return kind, source, False
