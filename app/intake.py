"""Declarations received through an intake channel: today, Constaquick's simulated send.

Constaquick, the mobile accident-report demo, posts a declaration to the insurer the driver names
and returns a reference and an acknowledgement listing what is still missing. A case opened from
that send keeps the channel, the reference, the send time and that list, so the handler sees where
the file came from and what to ask for. The description comes from the browser: every field is
checked, bounded and normalised here, and the channel is always marked as simulated.

``external_reference`` is not used: it stays reserved for the Client 360 affiliation.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

CHANNELS = ("constaquick",)
VEHICLES = ("A", "B", "C", "D", "E", "F")
MAX_ITEMS = 20

_REFERENCE = re.compile(r"CQ-\d{8}-[A-Z0-9]{6}")
_CASE_NUMBER = re.compile(r"SIN-\d{4}-\d{6}")


class IntakeError(ValueError):
    """The intake description is not one the workbench accepts."""


def _text(value: Any, limit: int) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _instant(value: Any) -> str:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise IntakeError("sent_at must be an ISO 8601 date and time") from exc
    if parsed.tzinfo is None:
        raise IntakeError("sent_at must include a time zone")
    return parsed.isoformat()


def _items(value: Any) -> List[Dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise IntakeError("to_complete must be a list")
    items: List[Dict[str, Any]] = []
    for item in value[:MAX_ITEMS]:
        section = item.get("section") if isinstance(item, dict) else None
        if not isinstance(section, int) or isinstance(section, bool) or not 1 <= section <= 15:
            raise IntakeError("each item to complete needs a constat box between 1 and 15")
        vehicle = item.get("vehicle")
        items.append(
            {
                "section": section,
                "vehicle": vehicle if vehicle in VEHICLES else None,
                "label": _text(item.get("label"), 200),
            }
        )
    return items


def parse_intake(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    """Validate the ``intake`` form field of a new case; ``None`` when it is absent."""
    if raw is None or not raw.strip():
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise IntakeError("intake must be a JSON object") from exc
    if not isinstance(data, dict):
        raise IntakeError("intake must be a JSON object")
    if data.get("channel") not in CHANNELS:
        raise IntakeError("unknown intake channel")
    reference = _text(data.get("reference"), 32)
    if not _REFERENCE.fullmatch(reference):
        raise IntakeError("reference must look like CQ-YYYYMMDD-XXXXXX")
    case_number = _text(data.get("case_number"), 32)
    if case_number and not _CASE_NUMBER.fullmatch(case_number):
        raise IntakeError("case_number must look like SIN-YYYY-NNNNNN")
    signatures = data.get("signatures_on_site")
    if signatures is not None and (
        not isinstance(signatures, int) or isinstance(signatures, bool) or not 0 <= signatures <= 6
    ):
        raise IntakeError("signatures_on_site must be a number of drivers")
    return {
        "channel": data["channel"],
        "simulated": True,
        "reference": reference,
        "sent_at": _instant(data.get("sent_at")),
        "case_number": case_number or None,
        "to_complete": _items(data.get("to_complete")),
        "signatures_on_site": signatures,
    }


def intake_summary(intake: Any) -> Optional[Dict[str, str]]:
    """What the case list needs: the channel and the reference of the send."""
    if not isinstance(intake, dict) or intake.get("channel") not in CHANNELS:
        return None
    return {"channel": intake["channel"], "reference": str(intake.get("reference") or "")}
