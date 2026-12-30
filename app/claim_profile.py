"""Claim profile: the perils a claim declares, read once by a small model.

Guarantee labels, coverage tasks and the external checks (Aurora weather, Web IQ) depend on
what the claimant declared: a hailstorm, a theft, a collision. Keyword lists missed
synonyms, other languages and denials ("no rain that day"); the profile instead asks the
nano model to code the declaration, and stores the codes with a hash of the text they came
from. Callers read the codes; a missing profile means no peril is known.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

from .claim_narrative import READING_RULES, declaration_excerpt, declaration_source_text
from .utils import setup_logging

logger = setup_logging()

PROFILE_VERSION = "2"

PERILS = (
    "collision", "hail", "storm", "flood", "snow_ice", "lightning", "heavy_rain",
    "natural_disaster", "fire", "theft", "vandalism", "riot", "water_damage",
    "glass_breakage", "third_party_liability", "other",
)  # fmt: skip
WEATHER_PERILS = frozenset(
    {"hail", "storm", "flood", "snow_ice", "lightning", "heavy_rain", "natural_disaster"}
)
# Local facts that public sources (news, prefecture) can confirm.
LOCAL_PERILS = frozenset({"fire", "theft", "vandalism", "riot"})

CLAIM_PERSONAS = frozenset(
    {"automotive_claims", "habitation_claims", "property_casualty_claims", "life_health_claims"}
)

# Declared nature first, then circumstances and description: the claimant's own words.
DECLARATION_FIELDS = (
    "NatureSinistre", "CauseOfLoss", "TypeSinistre", "CirconstancesSinistre", "Circonstances",
    "DescriptionSinistre", "Description", "IncidentDescription", "WeatherConditions",
    "RoadConditions",
)  # fmt: skip
_SYSTEM_PROMPT = (
    "You code insurance claim declarations. Read the declaration (any language) and return "
    "only a JSON object with these keys:\n"
    '- "perils": the causes of loss the claimant declares, as codes from: '
    + ", ".join(PERILS)
    + ". Collision covers any road accident between vehicles or with an obstacle; "
    "water_damage is a leak or infiltration inside a building; natural_disaster is an "
    "earthquake, landslide, avalanche, drought subsidence or an officially declared natural "
    "disaster; third_party_liability is damage the insured admits causing to someone else, "
    "never damage a third party caused to the insured. Use other "
    "for any other cause, and an empty list when no cause is stated.\n"
    '- "weather_related": true when the declaration names a weather event or condition as '
    "the cause or a factor (hail, storm, wind, rain, snow, ice, fog, flood, lightning); "
    'false when weather is absent or explicitly denied ("no rain", "dry road").\n'
    '- "repeat_loss": true when the declaration says the same loss happened before.\n'
    '- "fraud_mentioned": true when the declaration itself mentions suspected fraud.\n'
    '- "has_statement": true when the documents include the claimant’s own account of the '
    "incident, even an incomplete message. A garage quote, image description, extracted "
    "summary or insurer reply alone is not a statement.\n"
    "Prefer the original account over extracted summaries. Do not count a denied, withdrawn, "
    "hypothetical or unclear cause, or interpret a repetition as another loss. "
    "Return codes only, no prose.\n" + READING_RULES
)


def _fields_by_name(extracted: Optional[Mapping[str, Any]]) -> dict[str, str]:
    values: dict[str, str] = {}
    for key, entry in (extracted or {}).items():
        name = str(key).split(":")[-1]
        value = entry
        if isinstance(entry, Mapping):
            name = str(entry.get("field_name") or name)
            value = entry.get("value")
        text = str(value).strip() if value is not None else ""
        if text:
            values.setdefault(name.lower(), text)
    return values


def declaration_text(app_md: Any) -> str:
    """Keep the actual motor account: extracted fields can omit a later correction."""
    motor = getattr(app_md, "persona", None) == "automotive_claims"
    if motor:
        from .claims.motor_vehicles import document_fields

        values = _fields_by_name(document_fields(app_md))
    else:
        values = _fields_by_name(getattr(app_md, "extracted_fields", None))
    lines = [
        f"{name}: {values[name.lower()]}" for name in DECLARATION_FIELDS if values.get(name.lower())
    ]
    fields = "\n".join(lines)
    if fields and not motor:
        return fields
    original = declaration_source_text(app_md).strip()
    if fields and original:
        fields = declaration_excerpt(fields, 1000)
        return declaration_excerpt(
            f"Extracted fields:\n{fields}\n\nOriginal documents:\n{original}"
        )
    return declaration_excerpt(original or fields)


def declaration_hash(text: str) -> str:
    return hashlib.sha256(f"{PROFILE_VERSION}|{text}".encode()).hexdigest()[:16]


def _codes(values: Any, allowed: Iterable[str]) -> list[str]:
    allowed_set = set(allowed)
    if not isinstance(values, list):
        return []
    codes = [str(value).strip().lower() for value in values]
    return [code for code in dict.fromkeys(codes) if code in allowed_set]


def normalize_profile(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Keep known codes and booleans only, whatever the model returned."""
    perils = _codes(raw.get("perils"), PERILS)
    statement = raw.get("has_statement")
    return {
        "perils": perils,
        "weather_related": raw.get("weather_related") is True
        or bool(WEATHER_PERILS.intersection(perils)),
        "repeat_loss": raw.get("repeat_loss") is True,
        "fraud_mentioned": raw.get("fraud_mentioned") is True,
        **({"has_statement": statement} if isinstance(statement, bool) else {}),
    }


def _classify(text: str, settings: Any) -> dict[str, Any]:
    from .openai_client import chat_completion

    deployment, model = settings.openai.get_deployment("nano")
    result = chat_completion(
        settings.openai,
        [{"role": "system", "content": _SYSTEM_PROMPT}, {"role": "user", "content": text}],
        deployment_override=deployment,
        model_override=model,
        temperature=0.0,
        max_tokens=400,
        response_format="json_object",
        max_retries=2,
        timeout=60,
    )
    content = str(result.get("content") or "").strip() if isinstance(result, dict) else ""
    if content.startswith("```"):
        content = content.strip("`").removeprefix("json").strip()
    parsed = json.loads(content) if content else {}
    if not isinstance(parsed, dict):
        raise ValueError("claim profile: the model did not return a JSON object")
    profile = normalize_profile(parsed)
    profile["model"] = model
    return profile


def build_claim_profile(app_md: Any, settings: Any) -> Optional[dict[str, Any]]:
    """Profile of a claim's current declaration, or None for a non-claim persona."""
    if (getattr(app_md, "persona", "") or "") not in CLAIM_PERSONAS:
        return None
    text = declaration_text(app_md)
    profile: dict[str, Any]
    if not text.strip():
        profile = {**normalize_profile({}), "source": "empty"}
    else:
        profile = {**_classify(text, settings), "source": "llm"}
    profile.update(version=PROFILE_VERSION, declaration_hash=declaration_hash(text))
    return profile


def profile_is_current(app_md: Any) -> bool:
    profile = getattr(app_md, "claim_profile", None)
    return isinstance(profile, dict) and profile.get("declaration_hash") == declaration_hash(
        declaration_text(app_md)
    )


def ensure_claim_profile(app_md: Any, settings: Any) -> bool:
    """Set ``app_md.claim_profile`` when missing or stale; True when it changed.

    Failures are logged and leave the previous profile in place: labels then fall back to
    the persona's generic guarantee and the auto external checks stay off.
    """
    if (getattr(app_md, "persona", "") or "") not in CLAIM_PERSONAS or profile_is_current(app_md):
        return False
    try:
        profile = build_claim_profile(app_md, settings)
    except Exception as error:  # noqa: BLE001 - a profile never blocks the analysis
        logger.warning("Claim profile failed for %s: %s", getattr(app_md, "id", "?"), error)
        return False
    app_md.claim_profile = profile
    return True


def claim_perils(app_md: Any) -> frozenset[str]:
    profile = getattr(app_md, "claim_profile", None)
    if not isinstance(profile, dict):
        return frozenset()
    return frozenset(_codes(profile.get("perils"), PERILS))


def _flag(app_md: Any, key: str) -> bool:
    profile = getattr(app_md, "claim_profile", None)
    return isinstance(profile, dict) and profile.get(key) is True


def weather_declared(app_md: Any) -> bool:
    return _flag(app_md, "weather_related") or bool(WEATHER_PERILS & claim_perils(app_md))


def local_event_declared(app_md: Any) -> bool:
    return bool(LOCAL_PERILS & claim_perils(app_md))


def repeat_loss_declared(app_md: Any) -> bool:
    return _flag(app_md, "repeat_loss")


def fraud_mentioned(app_md: Any) -> bool:
    return _flag(app_md, "fraud_mentioned")


def has_statement(app_md: Any) -> bool | None:
    """Only an explicit answer about the current text can override the filename check."""
    profile = getattr(app_md, "claim_profile", None)
    if (
        not isinstance(profile, dict)
        or not isinstance(profile.get("has_statement"), bool)
        or not profile_is_current(app_md)
        or not declaration_source_text(app_md).strip()
    ):
        return None
    return profile["has_statement"]


_BACKFILL_LOCK = Path(tempfile.gettempdir()) / "prevaiq-claim-profile-backfill.lock"
_BACKFILL_LOCK_TTL = 3600


def _acquire_backfill_lock() -> bool:
    """One backfill per container: the Gunicorn workers all run the startup hook."""
    try:
        if time.time() - _BACKFILL_LOCK.stat().st_mtime > _BACKFILL_LOCK_TTL:
            _BACKFILL_LOCK.unlink(missing_ok=True)  # left behind by a crashed worker
    except FileNotFoundError:
        pass
    try:
        os.close(os.open(_BACKFILL_LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    return True


def backfill_claim_profiles(settings: Any, max_workers: int = 2) -> int:
    """Profile the analyzed claims stored before profiles existed, and refresh their labels.

    Motor claims also get their free-text damage areas coded (app/claims/damage_coding.py).
    Bounded: at most ``max_workers`` claims at a time, with nano calls only for a profile
    missing or older than its declaration and for uncoded damage areas. Returns the number
    of claims updated.
    """
    if not getattr(settings.openai, "endpoint", None) or not _acquire_backfill_lock():
        return 0
    try:
        return _backfill(settings, max_workers)
    finally:
        _BACKFILL_LOCK.unlink(missing_ok=True)


def is_backfill_candidate(item: Mapping[str, Any]) -> bool:
    """A claim with documents already read, whatever its review status, and not being processed.

    Review statuses (under_investigation, pending_review...) are analyzed claims too; a
    pending claim has nothing to read yet, and a running job profiles the claim itself.
    """
    return (
        item.get("persona") in CLAIM_PERSONAS
        and item.get("status") != "pending"
        and item.get("processing_status") not in ("extracting", "analyzing")
    )


def _backfill(settings: Any, max_workers: int) -> int:
    from concurrent.futures import ThreadPoolExecutor

    from .claims.api import code_claim_damage
    from .processing import generate_context_labels, generate_context_tasks
    from .storage import list_applications, load_application, save_application_metadata

    root = settings.app.storage_root
    ids = [item["id"] for item in list_applications(root) if is_backfill_candidate(item)]

    def refresh(app_id: str) -> bool:
        try:
            return _refresh(app_id)
        except Exception as error:  # noqa: BLE001 - one claim never stops the others
            logger.warning("Claim profile backfill skipped %s: %s", app_id, error)
            return False

    def _refresh(app_id: str) -> bool:
        app_md = load_application(root, app_id)
        if app_md is None:
            return False
        profiled = ensure_claim_profile(app_md, settings)
        coded = code_claim_damage(app_md, settings)
        if not (profiled or coded):
            return False
        # Re-read before saving so a change made meanwhile (analysis, decision) is kept.
        latest = load_application(root, app_id)
        if latest is None:
            return False
        profile = app_md.claim_profile or {}
        if profiled and declaration_hash(declaration_text(latest)) == profile.get(
            "declaration_hash"
        ):
            latest.claim_profile = profile
            latest.context_labels = generate_context_labels(latest)
            latest.context_tasks = generate_context_tasks(latest)
        elif not coded:
            return False
        if coded:
            # Keyed by the areas' text: codes of areas an analysis replaced meanwhile are
            # simply not used.
            latest.damage_codes = app_md.damage_codes
        save_application_metadata(root, latest)
        return True

    with ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="claim-profile") as pool:
        updated = sum(pool.map(refresh, ids))
    logger.info("Claim profile backfill: %d of %d claims updated", updated, len(ids))
    return updated
