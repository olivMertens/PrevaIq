"""Structured analysis of vehicle damage photos.

The Content Understanding image analyzer and the vision-model fallback both return the
fields of ``AUTOMOTIVE_CLAIMS_IMAGE_FIELD_SCHEMA``. This module provisions the analyzer,
turns both results into the same plain JSON (stored on the photo's page as
``image_analysis``) and renders it as the photo's Markdown page, in a single language so
that the page can be translated as a whole.
"""

from __future__ import annotations

import base64
import json
import mimetypes
from typing import Any, Callable, Dict, Optional, Tuple

from .brands import DEFAULT_BRAND
from .config import Settings
from .content_understanding_client import ensure_image_analyzer
from .languages import base_language, language_instruction, normalize_language
from .openai_client import chat_completion
from .personas import (
    AUTOMOTIVE_CLAIMS_IMAGE_FIELD_SCHEMA as SCHEMA,
    AUTOMOTIVE_CLAIMS_IMAGE_SCHEMA_VERSION as SCHEMA_VERSION,
    VEHICLE_PARTS,
)

ANALYZER_DESCRIPTION = "PrevaIQ vehicle damage photo analyzer"

_LABELS: Dict[str, Dict[str, str]] = {
    "en": {
        "heading": "Photo analysis",
        "viewpoint": "Viewpoint",
        "vehicle": "Vehicle",
        "others": "Other vehicles in the scene (separate observations)",
        "plate": "Licence plate",
        "plate_unreadable": "visible, not legible",
        "overall": "Overall severity",
        "quality": "Photo quality",
        "areas": "Damaged areas",
        "no_damage": "No visible damage.",
        "parts": "Parts",
        "height": "Impact height",
        "force": "Force from",
        "paint": "Paint transfer",
        "airbag": "Airbag deployed",
        "structural": "Structural damage suspected",
        "limits": "Limitations",
        "yes": "yes",
        "no": "no",
        "source": "Source",
        "vision": "vision model",
    },
    "fr": {
        "heading": "Analyse photo",
        "viewpoint": "Angle de vue",
        "vehicle": "Véhicule",
        "others": "Autres véhicules de la scène (observations distinctes)",
        "plate": "Immatriculation",
        "plate_unreadable": "visible, illisible",
        "overall": "Gravité globale",
        "quality": "Qualité de la photo",
        "areas": "Zones endommagées",
        "no_damage": "Aucun dommage visible.",
        "parts": "Pièces",
        "height": "Hauteur d'impact",
        "force": "Force venant de",
        "paint": "Transfert de peinture",
        "airbag": "Airbag déployé",
        "structural": "Dommage structurel suspecté",
        "limits": "Limites",
        "yes": "oui",
        "no": "non",
        "source": "Source",
        "vision": "modèle de vision",
    },
    "de": {
        "heading": "Fotoanalyse",
        "viewpoint": "Blickwinkel",
        "vehicle": "Fahrzeug",
        "others": "Weitere Fahrzeuge im Bild (getrennte Beobachtungen)",
        "plate": "Kennzeichen",
        "plate_unreadable": "sichtbar, nicht lesbar",
        "overall": "Gesamtschwere",
        "quality": "Fotoqualität",
        "areas": "Beschädigte Bereiche",
        "no_damage": "Kein sichtbarer Schaden.",
        "parts": "Teile",
        "height": "Aufprallhöhe",
        "force": "Kraft von",
        "paint": "Lackübertrag",
        "airbag": "Airbag ausgelöst",
        "structural": "Strukturschaden vermutet",
        "limits": "Grenzen",
        "yes": "ja",
        "no": "nein",
        "source": "Quelle",
        "vision": "Bildmodell",
    },
}

_VALUES: Dict[str, Dict[str, str]] = {
    "en": {
        "front": "front",
        "front_left": "front left",
        "front_right": "front right",
        "left_side": "left side",
        "right_side": "right side",
        "rear": "rear",
        "rear_left": "rear left",
        "rear_right": "rear right",
        "roof": "roof",
        "hood": "hood",
        "trunk": "trunk",
        "windshield": "windshield",
        "unknown": "undetermined",
        "close_up": "close-up",
        "interior": "interior",
        "no_vehicle": "no vehicle",
        "dent": "dent",
        "scratch": "scratch",
        "crack": "crack",
        "shattered": "shattered",
        "crushed": "crushed",
        "missing_part": "missing part",
        "none": "none",
        "minor": "minor",
        "moderate": "moderate",
        "severe": "severe",
        "total_loss": "total loss",
        "low": "low (bumper, sill)",
        "middle": "middle (doors, lamps, wings)",
        "high": "high (windows, pillars, roof)",
        "from_front": "the front",
        "from_rear": "the rear",
        "from_left": "the left",
        "from_right": "the right",
        "from_above": "above",
        "good": "good",
        "fair": "fair",
        "poor": "poor",
        "hatchback": "hatchback",
        "sedan": "sedan",
        "estate": "estate",
        "suv": "SUV",
        "van": "van",
        "pickup": "pickup",
        "truck": "truck",
        "car": "car",
        "motorcycle": "motorcycle",
        "scooter": "scooter",
        "other": "other",
    },
    "fr": {
        "front": "avant",
        "front_left": "avant gauche",
        "front_right": "avant droit",
        "left_side": "côté gauche",
        "right_side": "côté droit",
        "rear": "arrière",
        "rear_left": "arrière gauche",
        "rear_right": "arrière droit",
        "roof": "toit",
        "hood": "capot",
        "trunk": "coffre",
        "windshield": "pare-brise",
        "unknown": "indéterminé",
        "close_up": "gros plan",
        "interior": "habitacle",
        "no_vehicle": "aucun véhicule",
        "dent": "enfoncement",
        "scratch": "rayure",
        "crack": "fissure",
        "shattered": "bris",
        "crushed": "écrasement",
        "missing_part": "pièce manquante",
        "none": "aucune",
        "minor": "mineure",
        "moderate": "modérée",
        "severe": "grave",
        "total_loss": "perte totale",
        "low": "basse (pare-chocs, bas de caisse)",
        "middle": "moyenne (portes, feux, ailes)",
        "high": "haute (vitres, montants, toit)",
        "from_front": "l'avant",
        "from_rear": "l'arrière",
        "from_left": "la gauche",
        "from_right": "la droite",
        "from_above": "le dessus",
        "good": "bonne",
        "fair": "moyenne",
        "poor": "mauvaise",
        "hatchback": "citadine",
        "sedan": "berline",
        "estate": "break",
        "suv": "SUV",
        "van": "utilitaire",
        "pickup": "pick-up",
        "truck": "poids lourd",
        "car": "voiture",
        "motorcycle": "moto",
        "scooter": "scooter",
        "other": "autre",
    },
    "de": {
        "front": "vorne",
        "front_left": "vorne links",
        "front_right": "vorne rechts",
        "left_side": "linke Seite",
        "right_side": "rechte Seite",
        "rear": "hinten",
        "rear_left": "hinten links",
        "rear_right": "hinten rechts",
        "roof": "Dach",
        "hood": "Motorhaube",
        "trunk": "Kofferraum",
        "windshield": "Windschutzscheibe",
        "unknown": "unbestimmt",
        "close_up": "Nahaufnahme",
        "interior": "Innenraum",
        "no_vehicle": "kein Fahrzeug",
        "dent": "Delle",
        "scratch": "Kratzer",
        "crack": "Riss",
        "shattered": "Glasbruch",
        "crushed": "Quetschung",
        "missing_part": "fehlendes Teil",
        "none": "keine",
        "minor": "gering",
        "moderate": "mittel",
        "severe": "schwer",
        "total_loss": "Totalschaden",
        "low": "niedrig (Stoßfänger, Schweller)",
        "middle": "mittel (Türen, Leuchten, Kotflügel)",
        "high": "hoch (Scheiben, Säulen, Dach)",
        "from_front": "vorne",
        "from_rear": "hinten",
        "from_left": "links",
        "from_right": "rechts",
        "from_above": "oben",
        "good": "gut",
        "fair": "mittel",
        "poor": "schlecht",
        "hatchback": "Kleinwagen",
        "sedan": "Limousine",
        "estate": "Kombi",
        "suv": "SUV",
        "van": "Transporter",
        "pickup": "Pick-up",
        "truck": "Lkw",
        "car": "Auto",
        "motorcycle": "Motorrad",
        "scooter": "Motorroller",
        "other": "andere",
    },
}

_NO_PAINT = {"", "none", "no", "n/a", "aucun", "aucune", "keine", "kein"}


def ensure_analyzer(settings: Settings, analyzer_id: str) -> bool:
    """Create or update the Content Understanding analyzer to the current schema version."""
    return ensure_image_analyzer(
        settings.content_understanding, analyzer_id, SCHEMA, SCHEMA_VERSION, ANALYZER_DESCRIPTION
    )


def _cu_value(field: Any) -> Any:
    if not isinstance(field, dict):
        return field
    if "valueArray" in field:
        return [_cu_value(item) for item in field.get("valueArray") or []]
    if "valueObject" in field:
        return {name: _cu_value(value) for name, value in (field.get("valueObject") or {}).items()}
    for key in (
        "valueString",
        "valueBoolean",
        "valueNumber",
        "valueInteger",
        "valueDate",
        "valueJson",
    ):
        if key in field:
            return field[key]
    return field.get("value")


def _code(value: Any) -> str:
    return str(value).strip().lower().replace("-", "_").replace(" ", "_")


def _normalize(definition: Dict[str, Any], value: Any) -> Any:
    kind = definition.get("type")
    if kind == "array":
        item_definition = definition.get("items") or {}
        allowed = item_definition.get("enum")
        if isinstance(value, str) and allowed:
            value = value.translate(str.maketrans(";+/|", ",,,,")).split(",")
        items = value if isinstance(value, list) else ([] if value in (None, "") else [value])
        normalized = [_normalize(item_definition, item) for item in items]
        normalized = [item for item in normalized if item not in (None, "", {})]
        if allowed:
            # Codes once each, in the enum order (most serious damage type first).
            return sorted(set(normalized) - {"unknown"}, key=allowed.index)
        return normalized
    if kind == "object":
        source = value if isinstance(value, dict) else {}
        properties = definition.get("properties") or {}
        return {name: _normalize(sub, source.get(name)) for name, sub in properties.items()}
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        text = _code(value) if value is not None else ""
        return True if text in {"true", "yes"} else False if text in {"false", "no"} else None
    allowed = definition.get("enum")
    if allowed:
        code = _code(value) if value is not None else ""
        if code in allowed:
            return code
        return "unknown" if "unknown" in allowed else None
    return "" if value is None else str(value).strip()


def normalize_fields(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Coerce raw field values to the schema, then set the sides from the image facts."""
    raw = raw if isinstance(raw, dict) else {}
    fields = SCHEMA["fields"]
    return orient_fields({name: _normalize(fields[name], raw.get(name)) for name in fields})


# Straight-on views: facing the front, the photo's left is the vehicle's right; facing the
# rear, it is the vehicle's left.
_STRAIGHT_ON_SIDE = {
    ("front", "photo_left"): "right",
    ("front", "photo_right"): "left",
    ("rear", "photo_left"): "left",
    ("rear", "photo_right"): "right",
}
_MIRRORED_PART = {
    part: twin
    for part in VEHICLE_PARTS
    for side, other in (("_left", "_right"), ("_right", "_left"))
    if part.endswith(side) and (twin := part[: -len(side)] + other) in VEHICLE_PARTS
}


def _opposite(side: str) -> str:
    return "right" if side == "left" else "left"


def vehicle_side(front_in_photo: Any, face: Any, position: Any) -> Optional[str]:
    """The vehicle's own side (left, right or middle) of a damage, None if the photo can't tell.

    The flank visible in the photo is the one on the side the front points to: with the front
    at the left of the photo, it is the left flank, whether the front or the rear faces the
    camera. A corner of the front or rear face next to that flank is on the same side.
    """
    flank = front_in_photo if front_in_photo in ("left", "right") else None
    if face == "side":
        return flank
    if face not in ("front", "rear"):
        return None
    if position == "middle":
        return "middle"
    if position == "visible_side_corner":
        return flank
    if position == "far_corner":
        return _opposite(flank) if flank else None
    return _STRAIGHT_ON_SIDE.get((face, position))


def _end(location: Any) -> Optional[str]:
    code = str(location or "")
    if code.startswith(("front", "rear")):
        return code.split("_")[0]
    return "side" if code.endswith("_side") else None


def _zone(face: Any, location: Any, side: str) -> Optional[str]:
    end = face if face in ("front", "rear") else _end(location)
    if side == "middle":
        return end if end in ("front", "rear") else None
    return f"{end}_{side}" if end in ("front", "rear") else f"{side}_side"


def oriented_zone(front_in_photo: Any, face: Any, position: Any, location: Any) -> Any:
    """The zone code of a damage with its side derived from the image facts, else ``location``."""
    side = vehicle_side(front_in_photo, face, position)
    return (_zone(face, location, side) if side else None) or location


def oriented_viewpoint(front_in_photo: Any, viewpoint: Any) -> Any:
    """The viewpoint code with its side derived from where the front is in the photo."""
    end = _end(viewpoint)
    if front_in_photo in ("left", "right") and end:
        return f"{end}_{front_in_photo}" if end in ("front", "rear") else f"{front_in_photo}_side"
    if (front_in_photo, end) in (("toward_camera", "front"), ("away_from_camera", "rear")):
        return end
    return viewpoint


# Where the flank lies next to the visible end face, for each way the front can point: behind
# the vehicle the flank recedes towards the front, facing it the flank trails away from it.
_FLANK_OF_FRONT = {
    ("rear", "left"): "photo_left",
    ("rear", "right"): "photo_right",
    ("front", "left"): "photo_right",
    ("front", "right"): "photo_left",
}


def sides_contradict(fields: Dict[str, Any]) -> bool:
    """True when FrontInPhoto and FlankInPhoto point the main vehicle opposite ways.

    Content Understanding sometimes gets one of the two wrong on three-quarter views; the
    contradiction is the sign that its sides cannot be trusted for this photo.
    """
    expected = _FLANK_OF_FRONT.get((_end(fields.get("Viewpoint")), fields.get("FrontInPhoto")))
    flank = fields.get("FlankInPhoto")
    return expected is not None and flank in ("photo_left", "photo_right") and flank != expected


def sided_parts(codes: Any, zone: Any) -> list:
    """Part codes moved to the zone's side; free-text names are kept as written."""
    side = str(zone or "").replace("_side", "").rsplit("_", 1)[-1]
    if side not in ("left", "right"):
        return list(codes or [])
    return [
        _MIRRORED_PART[code] if code in _MIRRORED_PART and code.endswith(_opposite(side)) else code
        for code in codes or []
    ]


def orient_fields(fields: Dict[str, Any]) -> Dict[str, Any]:
    """Set Viewpoint, damage zones and part sides from the image facts the model reported.

    Readings without those facts (analyses of an older schema) are returned unchanged.
    """
    front = fields.get("FrontInPhoto")
    fields["Viewpoint"] = oriented_viewpoint(front, fields.get("Viewpoint"))
    for area in fields.get("DamageAreas") or []:
        if not isinstance(area, dict):
            continue
        facts = (front, area.get("face"), area.get("facePosition"))
        if vehicle_side(*facts) is None:
            continue
        area["location"] = oriented_zone(*facts, area.get("location"))
        area["parts"] = sided_parts(area.get("parts"), area["location"])
        area["components"] = sided_parts(area.get("components"), area["location"])
    for other in fields.get("OtherVehicles") or []:
        if isinstance(other, dict):
            other["damageLocation"] = oriented_zone(
                other.get("frontInPhoto"),
                other.get("damageFace"),
                other.get("damagePosition"),
                other.get("damageLocation"),
            )
    return fields


def from_content_understanding(
    payload: Dict[str, Any], analyzer_id: str
) -> Optional[Dict[str, Any]]:
    """The normalized analysis of a Content Understanding result, None without fields."""
    contents = (payload.get("result") or {}).get("contents") or []
    fields = (contents[0] if contents else {}).get("fields") or {}
    if not fields:
        return None
    return {
        "source": "content-understanding",
        "analyzer_id": analyzer_id,
        "schema_version": SCHEMA_VERSION,
        # The analyzer schema is written in English, so are its free-text values.
        "language": "en",
        "fields": normalize_fields({name: _cu_value(value) for name, value in fields.items()}),
    }


def _schema_lines(fields: Dict[str, Any], indent: str = "") -> list[str]:
    lines = []
    for name, definition in fields.items():
        kind = definition.get("type", "string")
        items = definition.get("items") or {}
        if kind == "array" and items.get("type") == "object":
            lines.append(
                f"{indent}- {name} (array of objects): {definition.get('description', '')}"
            )
            lines.extend(_schema_lines(items.get("properties") or {}, indent + "  "))
            continue
        if kind == "array":
            kind = f"array of {items.get('type', 'string')}"
        line = f"{indent}- {name} ({kind}): {definition.get('description', '')}"
        codes = items if kind.startswith("array of") else definition
        if codes.get("enum"):
            line += " One of: " + ", ".join(codes["enum"]) + "."
        meanings = codes.get("enumDescriptions") or {}
        if meanings:
            line += " " + " ".join(f"{value} = {text}" for value, text in meanings.items())
        lines.append(line)
    return lines


def vision_prompt(brand: str, language: str) -> str:
    """System prompt of the vision fallback, derived from the analyzer schema."""
    return (
        f"Tu es un expert en sinistres automobiles pour {brand}. Analyse les dommages visibles "
        "sur cette photo de véhicule. **CRUCIAL : FrontInPhoto, face et facePosition (et "
        "leurs équivalents dans OtherVehicles) décrivent l'image telle qu'elle apparaît, sans "
        "conversion ; l'application en déduit les côtés gauche/droite du véhicule.** "
        f"{SCHEMA['description']}\n\n"
        "Return only a JSON object with exactly these keys:\n"
        + "\n".join(_schema_lines(SCHEMA["fields"]))
        + "\n\nKeep the listed codes (One of) exactly as written, in English. Write the "
        "free-text values (components, colour, description, limitations) in the language "
        f"below. {language_instruction(language)}"
    )


def describe_with_vision_model(
    settings: Settings, file_bytes: bytes, filename: str, language: Optional[str] = None
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Vision-model fallback: the photo's Markdown page and its structured analysis.

    An answer that is not a JSON object is kept as the page text, without analysis.
    """
    response_language = normalize_language(language)
    brand = getattr(settings, "brand_name", DEFAULT_BRAND.brand_name)
    mime = mimetypes.guess_type(filename)[0] or "image/jpeg"
    image = base64.b64encode(file_bytes).decode("ascii")
    raw = chat_completion(
        settings.openai,
        [
            {"role": "system", "content": vision_prompt(brand, response_language)},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Photo: {filename}"},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{image}", "detail": "high"},
                    },
                ],
            },
        ],
        max_tokens=10000,
        temperature=0.0,
        # Left and right are derived from image facts (orient_fields). On the demo photos,
        # "low" got those facts wrong in 2 of 21 fraud photo readings, "medium" in none of 14.
        # Medium reasoning once spent a 4,000-token budget without answering: same budget as
        # the fraud reasoning calls at this effort.
        reasoning_effort="medium",
        response_format="json_object",
    )
    content = str((raw.get("content") if isinstance(raw, dict) else raw) or "").strip()
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        parsed = None
    if not isinstance(parsed, dict):
        heading = _LABELS[base_language(response_language)]["heading"]
        return f"# {heading} : {filename}\n\n{content}", None
    analysis = {
        "source": "vision-model",
        "model": settings.openai.model_name,
        "schema_version": SCHEMA_VERSION,
        "language": response_language,
        "fields": normalize_fields(parsed),
    }
    return render_markdown(analysis, filename), analysis


def _other_vehicles(fields: Dict[str, Any], zone_text: Callable[[str], str]) -> list[str]:
    texts = []
    for other in fields.get("OtherVehicles") or []:
        if not isinstance(other, dict) or not (other.get("subject") or other.get("observations")):
            continue
        zone = other.get("damageLocation")
        parts = [
            str(other.get("subject") or ""),
            zone_text(zone) if zone not in (None, "", "unknown", "none") else "",
            str(other.get("observations") or ""),
        ]
        texts.append(" — ".join(part for part in parts if part))
    return texts


def damage_summary_text(analysis: Dict[str, Any], *, include_others: bool = False) -> str:
    """One-line summary of the structured reading, with its codes, for text-only reasoning."""
    fields = analysis.get("fields") or {}
    parts = [f"vue = {fields.get('Viewpoint') or 'unknown'}"]
    vehicle = [
        str(fields[key])
        for key in ("VehicleType", "VehicleColor", "VehicleMakeModel", "LicensePlateNumber")
        if fields.get(key)
    ]
    if vehicle:
        parts.append("véhicule = " + ", ".join(vehicle))
    for area in fields.get("DamageAreas") or []:
        details = [
            *(area.get("damageTypes") or []),
            *([area["severity"]] if area.get("severity") else []),
        ]
        if area.get("impactHeight") not in (None, "", "unknown"):
            details.append(f"hauteur {area['impactHeight']}")
        if area.get("forceDirection") not in (None, "", "unknown"):
            details.append(f"force {area['forceDirection']}")
        if area.get("components"):
            details.append("pièces : " + ", ".join(area["components"]))
        if area.get("parts"):
            details.append("codes : " + ", ".join(area["parts"]))
        if _code(area.get("paintTransfer") or "") not in _NO_PAINT:
            details.append(f"transfert : {area['paintTransfer']}")
        if area.get("description"):
            details.append(str(area["description"]))
        parts.append(f"zone {area.get('location') or 'unknown'} ({'; '.join(details)})")
    if not fields.get("DamageAreas"):
        parts.append("aucun dommage relevé")
    if include_others:
        parts.extend(
            f"autre véhicule : {text}"
            for text in _other_vehicles(fields, lambda zone: f"zone {zone}")
        )
    return " ; ".join(parts)


def vehicle_zone_label(location: str, language: str) -> str:
    """Use the same vehicle-relative directions in photos and written accounts."""
    return _VALUES[base_language(language)].get(location, location)


def render_markdown(analysis: Dict[str, Any], filename: str) -> str:
    """The photo's Markdown page, in the language of the analysis free text."""
    language = base_language(normalize_language(analysis.get("language")))
    labels, values = _LABELS[language], _VALUES[language]
    fields = analysis.get("fields") or {}
    # French typography puts a space before the colon.
    colon = " :" if language == "fr" else ":"

    def coded(code: Optional[str]) -> str:
        return f"{values.get(code, code)} (`{code}`)" if code else ""

    def flag(value: Optional[bool]) -> str:
        return labels["yes"] if value else labels["no"]

    def item(label: str, value: str) -> str:
        return f"- **{labels[label]}**{colon} {value}"

    lines = [f"# {labels['heading']}{colon} {filename}", ""]
    if fields.get("Viewpoint"):
        lines.append(item("viewpoint", coded(fields["Viewpoint"])))
    vehicle = [values.get(fields.get("VehicleType"), "") if fields.get("VehicleType") else ""]
    vehicle += [fields.get("VehicleColor") or "", fields.get("VehicleMakeModel") or ""]
    if any(vehicle):
        lines.append(item("vehicle", ", ".join(part for part in vehicle if part)))
    if fields.get("LicensePlateNumber"):
        lines.append(item("plate", fields["LicensePlateNumber"]))
    elif fields.get("LicensePlateVisible"):
        lines.append(item("plate", labels["plate_unreadable"]))
    if fields.get("OverallDamageSeverity"):
        lines.append(item("overall", coded(fields["OverallDamageSeverity"])))
    if fields.get("ImageQuality"):
        lines.append(item("quality", values.get(fields["ImageQuality"], "")))

    lines += ["", f"## {labels['areas']}"]
    areas = fields.get("DamageAreas") or []
    if not areas:
        lines.append(labels["no_damage"])
    for number, area in enumerate(areas, start=1):
        location = area.get("location") or "unknown"
        header = (
            f"{number}. **{vehicle_zone_label(location, language).capitalize()}** (`{location}`)"
        )
        codes = [
            *(area.get("damageTypes") or []),
            *([area["severity"]] if area.get("severity") else []),
        ]
        details = [coded(code) for code in codes]
        lines.append(header + (f"{colon} {', '.join(details)}" if details else ""))
        if area.get("components"):
            lines.append(f"   - {labels['parts']}{colon} {', '.join(area['components'])}")
        physics = []
        if area.get("impactHeight") and area["impactHeight"] != "unknown":
            physics.append(f"{labels['height']}{colon} {values[area['impactHeight']]}")
        if area.get("forceDirection") and area["forceDirection"] != "unknown":
            physics.append(f"{labels['force']}{colon} {coded(area['forceDirection'])}")
        if physics:
            lines.append(f"   - {' · '.join(physics)}")
        if _code(area.get("paintTransfer") or "") not in _NO_PAINT:
            lines.append(f"   - {labels['paint']}{colon} {area['paintTransfer']}")
        if area.get("description"):
            lines.append(f"   - {area['description']}")

    lines.append("")
    safety = [
        f"**{labels[label]}**{colon} {flag(fields.get(key))}"
        for key, label in (
            ("AirbagDeployed", "airbag"),
            ("StructuralDamageSuspected", "structural"),
        )
        if fields.get(key) is not None
    ]
    if safety:
        lines.append(f"- {' · '.join(safety)}")
    if fields.get("AssessmentLimitations"):
        lines.append(item("limits", fields["AssessmentLimitations"]))
    others = _other_vehicles(fields, lambda zone: vehicle_zone_label(zone, language))
    if others:
        lines += ["", f"## {labels['others']}", *(f"- {text}" for text in others)]
    if analysis.get("source") == "content-understanding":
        source = f"Azure Content Understanding ({analysis.get('analyzer_id')})"
    else:
        source = f"{labels['vision']} ({analysis.get('model') or 'GPT'})"
    lines += ["", f"_{labels['source']}{colon} {source}_"]
    return "\n".join(lines).rstrip() + "\n"
