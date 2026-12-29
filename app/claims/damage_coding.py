"""Damage coding: the motor damage areas described in free text, coded by the nano model.

Current analyses name each damage area with zone and part codes, which the repair cost
reference prices and the UI translates. Older claims, and areas an analysis described in
prose ("Pare-chocs avant", "Blocs optiques"), carry no code: the nano model codes them once,
the codes are stored with a hash of the text they came from, and they complete those areas
wherever the claim's damage is read. Nothing is matched with keyword lists.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Mapping

from ..personas import VEHICLE_PARTS
from ..utils import setup_logging
from .repair_costs import ZONES, is_priceable

logger = setup_logging()

# Bump when the prompt or the codes change: stored codes are then recomputed.
CODING_VERSION = "3"
_DAMAGE_TYPE_MEANINGS = {
    "crushed": "folded or collapsed metal, the panel shape is lost",
    "missing_part": "a part is missing or hanging off",
    "dent": "panel pushed in, bent, creased or wavy",
    "crack": "split, torn, fragmented or partly detached plastic part or lamp",
    "shattered": "broken or starred glass only",
    "scratch": "scraped, scuffed or oxidized paint",
}
DAMAGE_TYPES = tuple(_DAMAGE_TYPE_MEANINGS)

_SYSTEM_PROMPT = (
    "You code the damage areas of a motor insurance claim. Each area has a location and a "
    "description, in any language. Return only a JSON object "
    '{"areas": [{"id": ..., "zone": ..., "parts": [...], "damage_types": [...]}]} with one '
    "entry per input id.\n"
    '- "zone": the zone of the vehicle, from: ' + ", ".join(ZONES) + ". Left and "
    "right are the vehicle's own sides, as seen by a driver seated in it facing forward; the "
    "driver's side is the left side. An area covering both sides of the front or the rear is "
    "front or rear. Use unknown only when neither the location nor the parts tell the zone.\n"
    '- "parts": the damaged parts the text names, from: ' + ", ".join(VEHICLE_PARTS) + ". A "
    "plural or 'both' names the two sides (both headlights: headlight_left and "
    "headlight_right); a part named without a side takes the side of its zone. A front "
    "bumper beam or cross member is front_crossmember; a rear bumper beam, rear cross member "
    "or rear skirt is rear_panel. Empty when the text names no part.\n"
    '- "damage_types": the damage the text describes, from: '
    + "; ".join(f"{code} ({meaning})" for code, meaning in _DAMAGE_TYPE_MEANINGS.items())
    + ".\nCodes only, no prose."
)


def area_key(area: Mapping[str, Any]) -> str:
    """Identity of an area's text: its codes stay valid while the text is unchanged."""
    text = f"{CODING_VERSION}|{area.get('location') or ''}|{area.get('description') or ''}"
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _codes(values: Any, allowed: Iterable[str]) -> list[str]:
    allowed_set = set(allowed)
    if not isinstance(values, list):
        return []
    codes = [str(value).strip().lower() for value in values]
    return [code for code in dict.fromkeys(codes) if code in allowed_set]


def normalize_codes(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Keep known codes only, whatever the model returned.

    A corner zone whose parts are on both sides (both front fenders) becomes the whole end.
    """
    zone = str(raw.get("zone") or "").strip().lower()
    parts = _codes(raw.get("parts"), VEHICLE_PARTS)
    sides = {part.rsplit("_", 1)[1] for part in parts if part.endswith(("_left", "_right"))}
    end = zone.split("_", 1)[0]
    if sides == {"left", "right"} and end in ("front", "rear") and zone != end:
        zone = end
    types = _codes(raw.get("damage_types"), DAMAGE_TYPES)
    return {
        "zone": zone if zone in ZONES else "unknown",
        "parts": parts,
        "damage_types": [code for code in DAMAGE_TYPES if code in types],
    }


def _classify(areas: list[dict], settings: Any) -> list[dict[str, Any]]:
    from ..openai_client import chat_completion

    deployment, model = settings.openai.get_deployment("nano")
    payload = [
        {
            "id": str(index),
            "location": area.get("location") or "",
            "description": area.get("description") or "",
            "severity": area.get("severity") or "",
        }
        for index, area in enumerate(areas, 1)
    ]
    result = chat_completion(
        settings.openai,
        [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps({"areas": payload}, ensure_ascii=False)},
        ],
        deployment_override=deployment,
        model_override=model,
        temperature=0.0,
        # GPT-5.4 models count their reasoning in this budget: leave room beyond the answer.
        max_tokens=min(400 + 150 * len(areas), 3000),
        response_format="json_object",
        max_retries=2,
        timeout=60,
    )
    content = str(result.get("content") or "").strip() if isinstance(result, dict) else ""
    if content.startswith("```"):
        content = content.strip("`").removeprefix("json").strip()
    parsed = json.loads(content) if content else {}
    items = parsed.get("areas") if isinstance(parsed, dict) else None
    by_id = {str(item.get("id")): item for item in items or [] if isinstance(item, Mapping)}
    return [normalize_codes(by_id.get(str(index), {})) for index in range(1, len(areas) + 1)]


def _classify_with_retry(areas: list[dict], settings: Any) -> list[dict[str, Any]]:
    """Codes of the areas; an area returned without parts is asked once more, alone.

    Without parts an area is priced with its zone's usual parts, which another area may
    already cover: a rear beam would then cost nothing. One retry bounds the cost.
    """
    codes = _classify(areas, settings)
    missing = [index for index, code in enumerate(codes) if not code["parts"]]
    if not missing:
        return codes
    try:
        retried = _classify([areas[index] for index in missing], settings)
    except Exception as error:  # noqa: BLE001 - the first answer stands
        logger.warning("Damage coding retry failed: %s", error)
        return codes
    for index, code in zip(missing, retried):
        if code["parts"]:
            codes[index] = code
    return codes


def code_damage_areas(app_md: Any, areas: Iterable[dict], settings: Any) -> bool:
    """Store codes for the claim's areas the reference cannot price; True when they changed.

    ``areas`` are the claim's areas before codes are applied. One nano call codes all the
    new uncoded areas, plus one retry for areas returned without parts; codes of areas no
    longer present are dropped. A failure is logged and leaves the areas uncoded, to be
    coded on the next run.
    """
    stored = dict(getattr(app_md, "damage_codes", None) or {})
    uncoded = {area_key(area): area for area in areas if not is_priceable(area)}
    codes = {key: value for key, value in stored.items() if key in uncoded}
    pending = [area for key, area in uncoded.items() if key not in codes]
    if pending:
        try:
            coded = _classify_with_retry(pending, settings)
        except Exception as error:  # noqa: BLE001 - coding never blocks the claim
            logger.warning("Damage coding failed for %s: %s", getattr(app_md, "id", "?"), error)
        else:
            codes.update((area_key(area), code) for area, code in zip(pending, coded))
    if codes == stored:
        return False
    app_md.damage_codes = codes or None
    return True


def apply_damage_codes(app_md: Any, areas: Iterable[dict]) -> None:
    """Complete uncoded areas with their stored codes: zone, parts and damage types."""
    stored = getattr(app_md, "damage_codes", None) or {}
    if not stored:
        return
    for area in areas:
        codes = stored.get(area_key(area))
        if not isinstance(codes, Mapping):
            continue
        if codes.get("zone") in ZONES:
            area["location"] = codes["zone"]
        area["parts"] = area.get("parts") or list(codes.get("parts") or [])
        area["damage_types"] = area.get("damage_types") or list(codes.get("damage_types") or [])
