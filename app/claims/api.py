"""
Claims API Router for Automotive Claims Multimodal Processing

FastAPI router providing endpoints for:
- Claim submission with multimodal file upload
- Claim assessment retrieval and adjuster decisions
- Claims policy search via RAG
- Media file access (keyframes, damage areas)
"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from datetime import datetime, UTC
from typing import Any, Dict, List, Literal, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)
from pydantic import BaseModel, Field, field_validator

from ..config import load_settings
from ..jurisdiction import parse_amount
from ..orchestration import StageBudget
from ..utils import setup_logging
from ..database.pool import get_pool
from .policies import ClaimsPolicyLoader
from .engine import ClaimsPolicyEngine, ClaimAssessment
from .search import ClaimsPolicySearchService, ClaimsSearchResult, get_claims_policy_context
from ..rag.persona_search import AutomotiveClaimsPolicySearchService
from ..multimodal import (
    MultimodalProcessor,
    FileInfo,
    ProcessingResult,
    BatchResult,
    ProcessingStatus,
    ClaimsMediaRepository,
    detect_media_type,
)
from ..multimodal.aggregator import aggregate_claim_results
from ..storage import load_application
from .habitation_analyzer import HabitationClaimsAnalyzer, AlertLevel
from .motor_vehicles import VehicleType, document_fields, insured_photos, photo_evidence
from .repair_costs import (
    MARKETS,
    SEVERITIES,
    estimate_for_application,
    estimate_repair_costs,
    motor_review_flags,
)
from .damage_coding import apply_damage_codes, code_damage_areas
from .statement_comparison import (
    StatementComparison,
    compare_statements,
    same_claim,
    written_statement,
)
import json
from pathlib import Path

logger = setup_logging()

# Create router with prefix
router = APIRouter(prefix="/api/claims", tags=["Automotive Claims"])


# ============================================================================
# File-based Fallback Helpers
# ============================================================================


def _canonical_claim_id(claim_id: str) -> str:
    settings = load_settings()
    app_md = load_application(settings.app.storage_root, claim_id)
    return app_md.id if app_md else claim_id

_DAMAGE_AREA_KEYS = (
    "damage_areas",
    "damageareas",
    "damages",
    "zones_endommagees",
    "zones_de_dommages",
    "dommages",
    "vehicle_damage",
    "detected_damage",
    "detected_damages",
)


def _damage_confidence(value: Any) -> Optional[float]:
    text = str(value).strip()
    try:
        score = float(text.removesuffix("%").replace(",", "."))
    except ValueError:
        return None
    if text.endswith("%"):
        score /= 100
    return score if 0 <= score <= 1 else None


def _normalize_damage_area(raw: Any, claim_id: str, index: int) -> Optional[dict]:
    if isinstance(raw, str):
        description = raw.strip()
        if not description:
            return None
        raw_dict: dict[str, Any] = {"description": description}
    elif isinstance(raw, dict):
        raw_dict = raw
    else:
        return None

    if raw_dict.get("vehicle_role") == "third_party" or raw_dict.get("VehicleRole") == "third_party":
        return None
    location = (
        raw_dict.get("location")
        or raw_dict.get("area")
        or raw_dict.get("zone")
        or raw_dict.get("part")
        or raw_dict.get("component")
        or raw_dict.get("body_panel")
        or "unknown"
    )
    severity = str(
        raw_dict.get("severity")
        or raw_dict.get("gravite")
        or raw_dict.get("damage_severity")
        or "moderate"
    ).lower()
    if severity in {"mineur", "minor"}:
        severity = "minor"
    elif severity in {"grave", "heavy", "severe", "eleve", "élevé"}:
        severity = "severe"
    elif severity in {"perte totale", "total loss", "total_loss"}:
        severity = "total_loss"
    elif severity in {"moderate", "modere", "modéré", "modérée", "medium"}:
        severity = "moderate"
    else:
        severity = "unknown"

    components = raw_dict.get("components")
    if isinstance(components, list):
        component_list = [str(c) for c in components if c]
    else:
        component_list = [str(components).strip()] if components else []
    component_text = ", ".join(component_list)
    damage_types = raw_dict.get("damageTypes") or raw_dict.get("damage_types")
    damage_type_list = (
        [str(t) for t in damage_types if t]
        if isinstance(damage_types, list)
        else [str(raw_dict.get("damage_type") or raw_dict.get("damageType") or "").strip()]
    )
    damage_type_list = [t for t in damage_type_list if t]
    damage_type = (
        ", ".join(damage_type_list) or raw_dict.get("type") or raw_dict.get("nature")
    )
    repair = raw_dict.get("repair_method") or raw_dict.get("recommended_repair") or raw_dict.get("reparation")
    parts = raw_dict.get("parts")
    unclear = raw_dict.get("clarification_required") is True
    description = (
        raw_dict.get("description")
        or raw_dict.get("details")
        or " - ".join(str(v) for v in (damage_type, component_text, repair) if v)
        or str(location)
    )
    estimated_cost = (
        parse_amount(raw_dict.get("estimated_cost"))
        or parse_amount(raw_dict.get("cost"))
        or parse_amount(raw_dict.get("estimated_cost_range"))
        or parse_amount(raw_dict.get("cout_estime"))
        or 0.0
    )

    return {
        "area_id": raw_dict.get("area_id") or str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{claim_id}-damage-{index}-{location}")),
        "location": "unknown" if unclear else str(location),
        "severity": severity,
        "confidence": _damage_confidence(raw_dict.get("confidence")),
        "estimated_cost": 0.0 if unclear else estimated_cost,
        "description": str(description),
        "bounding_box": raw_dict.get("bounding_box"),
        "source_media_id": raw_dict.get("source_media_id"),
        "parts": (
            [str(part) for part in parts if part] if isinstance(parts, list) and not unclear else []
        ),
        **({"clarification_required": True} if unclear else {}),
        "components": component_list,
        "damage_types": damage_type_list,
        "repair_method": str(repair) if repair else None,
    }


def _collect_damage_candidates(node: Any) -> list[Any]:
    candidates: list[Any] = []
    if isinstance(node, dict):
        for key, value in node.items():
            normalized = key.lower().replace("-", "_")
            if normalized in _DAMAGE_AREA_KEYS and isinstance(value, list):
                candidates.extend(value)
            elif normalized in {"visual_damage_analysis", "visual_damage_assessment", "damage_assessment"}:
                candidates.extend(_collect_damage_candidates(value))
            elif isinstance(value, (dict, list)):
                candidates.extend(_collect_damage_candidates(value))
    elif isinstance(node, list):
        for item in node:
            candidates.extend(_collect_damage_candidates(item))
    return candidates


def _location_key(location: Any) -> str:
    return str(location).strip().lower().replace("-", "_").replace(" ", "_")


def _photo_damage_areas(app_metadata, claim_id: str) -> list[dict]:
    """Damage zones read on each photo at extraction, linked to the photo they come from."""
    areas: list[dict] = []
    for page in insured_photos(app_metadata):
        fields = page["image_analysis"]["fields"]
        if fields.get("DamageDetected") is False:
            continue
        observations = fields.get("DamageAreas") or []
        if not observations and fields.get("DamageDetected") is True:
            observations = [{"location": "unknown", "severity": fields.get("OverallDamageSeverity") or "unknown"}]
        filename = str(page.get("file") or "")
        # Same identifier as the claim's media list (_get_media_from_files).
        media_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{claim_id}/{filename}"))
        for index, raw in enumerate(observations):
            area = _normalize_damage_area(raw, claim_id, index)
            if not area:
                continue
            area["area_id"] = str(
                uuid.uuid5(uuid.NAMESPACE_DNS, f"{claim_id}-photo-{filename}-{index}")
            )
            area["source_media_id"] = media_id
            areas.append(area)
    return areas


def _extract_damage_areas_from_metadata(
    app_metadata, claim_id: str, *, apply_codes: bool = True
) -> list[dict]:
    damage_areas: list[dict] = []
    seen: set[tuple] = set()

    def add_candidates(candidates: list[Any]) -> None:
        for raw in candidates:
            area = _normalize_damage_area(raw, claim_id, len(damage_areas))
            if not area:
                continue
            dedupe_key = (
                area["location"], area["description"], tuple(area["parts"]),
                area["severity"], area["repair_method"], area.get("clarification_required"),
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            damage_areas.append(area)

    # A cross-document synthesis has no reliable per-vehicle attribution in a shared scene.
    multiple = photo_evidence(app_metadata).multiple_vehicles
    candidates = _collect_damage_candidates(app_metadata.llm_outputs or {})
    if multiple:
        # Retain unresolved questions as unpriced, even if a photo identifies one vehicle.
        candidates = [
            item for item in candidates
            if isinstance(item, dict) and item.get("clarification_required") is True
        ]
    add_candidates(candidates)

    for key, entry in document_fields(app_metadata).items():
        field_name = str(key).split(":")[-1].lower()
        if field_name not in _DAMAGE_AREA_KEYS:
            continue
        value = entry.get("value") if isinstance(entry, dict) and "value" in entry else entry
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("[") or stripped.startswith("{"):
                try:
                    value = json.loads(stripped)
                except json.JSONDecodeError:
                    pass
        candidates = value if isinstance(value, list) else [value]
        if multiple:
            candidates = [
                item
                for item in candidates
                if isinstance(item, dict)
                and (
                    item.get("clarification_required") is True
                    or (item.get("vehicle_role") or item.get("VehicleRole")) == "insured"
                )
            ]
        add_candidates(candidates)

    photo_areas = _photo_damage_areas(app_metadata, claim_id)
    if not apply_codes:
        return damage_areas + photo_areas
    apply_damage_codes(app_metadata, damage_areas + photo_areas)
    # A second view can establish another part in the same zone. Keep its own evidence link.
    for photo in photo_areas:
        location = _location_key(photo["location"])
        if location == "unknown" and not photo["parts"] and app_metadata.persona != AUTOMOTIVE_PERSONA:
            continue
        # A shared side alone cannot identify an uncoded observation as a known part.
        matching = [
            area for area in damage_areas
            if _location_key(area["location"]) == location
            and set(area["parts"]) == set(photo["parts"])
            and area.get("clarification_required") == photo.get("clarification_required")
        ]
        if not matching:
            damage_areas.append(photo)
            continue
        for area in matching:
            area["source_media_id"] = area.get("source_media_id") or photo["source_media_id"]
            area["damage_types"] = list(dict.fromkeys(area["damage_types"] + photo["damage_types"]))
            if photo["repair_method"] == "inspect" or (
                photo["repair_method"] == "replace" and area["repair_method"] != "inspect"
            ):
                area["repair_method"] = photo["repair_method"]
            if area["severity"] in SEVERITIES and photo["severity"] in SEVERITIES:
                area["severity"] = max(area["severity"], photo["severity"], key=SEVERITIES.index)

    return damage_areas


AUTOMOTIVE_PERSONA = "automotive_claims"


def code_claim_damage(app_metadata, settings, budget: StageBudget | None = None) -> bool:
    """Code a motor claim's free-text damage areas (one nano call); True when codes changed."""
    if getattr(app_metadata, "persona", None) != AUTOMOTIVE_PERSONA:
        return False
    areas = _extract_damage_areas_from_metadata(app_metadata, app_metadata.id, apply_codes=False)
    return code_damage_areas(app_metadata, areas, settings, budget)


def _apply_repair_estimate(assessment: dict, app_metadata) -> None:
    """Price the assessment's damage areas with the repair cost reference.

    Every displayed amount of a motor claim then comes from the same estimate: each zone's
    cost, the total damage and the recommended payout (net of the deductible). Areas whose
    parts are priced in another zone show them as included rather than counting them twice.
    """
    areas = [area for area in assessment.get("damage_areas") or [] if isinstance(area, dict)]
    estimate = estimate_for_application(app_metadata, areas)
    assessment["repair_estimate"] = estimate
    # Zones keep input order, including generated IDs for legacy areas without one.
    for area, zone in zip(areas, estimate["zones"], strict=True):
        area.update(
            area_id=zone["area_id"],
            estimated_cost=zone["total"],
            priced=zone["priced"],
            repair_lines=zone["lines"],
            included_parts=zone["included_parts"],
            included_in=zone["included_in"],
        )
    totals = estimate["totals"]
    settlement = estimate["settlement"]
    if settlement is None:
        assessment["total_estimated_damage"] = totals["total"] if estimate["priced"] else None
        assessment["payout_recommendation"] = {"recommended_amount": None}
        return
    deductible = settlement["deductible"]
    amounts = [totals["total"]]
    if estimate["quote"]:
        amounts.append(estimate["quote"]["amount"])
    payout = dict(assessment.get("payout_recommendation") or {})
    payout.update(
        recommended_amount=settlement["net"],
        min_amount=round(max(min(amounts) - deductible, 0.0), 2),
        max_amount=round(max(max(amounts) - deductible, 0.0), 2),
        breakdown={
            "parts": totals["parts"],
            "labour": totals["labour"],
            "paint": totals["paint"],
            "ingredients": totals["ingredients"],
            "fees": totals["fees"],
            "vat": totals["vat"],
            "deductible": deductible,
        },
    )
    assessment["payout_recommendation"] = payout
    assessment["total_estimated_damage"] = totals["total"]


def _get_assessment_from_files(claim_id: str, app_metadata) -> Optional[dict]:
    """
    Generate assessment data from metadata.json with LLM outputs.
    This provides backward compatibility for claims created through the
    traditional application flow.
    Returns data matching ClaimAssessmentResponse structure.
    
    Uses storage provider abstraction to support both local and Azure Blob storage.
    """
    if not app_metadata:
        return None
    
    try:
        # Convert ApplicationMetadata to dict for processing
        metadata = {
            "id": app_metadata.id,
            "persona": app_metadata.persona,
            "llm_outputs": app_metadata.llm_outputs or {},
            "created_at": app_metadata.created_at,
        }
        
        # Get LLM outputs from metadata
        llm_outputs = metadata.get("llm_outputs", {})
        
        # Extract damage assessment
        damage_data = llm_outputs.get("damage_assessment", {})
        visual_analysis = damage_data.get("visual_damage_analysis", {})
        visual_parsed = visual_analysis.get("parsed", {})
        
        # Extract liability assessment
        liability_data = llm_outputs.get("liability_assessment", {})
        fault_determination = liability_data.get("fault_determination", {})
        fault_parsed = fault_determination.get("parsed", {})
        
        # Extract fraud detection
        fraud_data = llm_outputs.get("fraud_detection", {})
        red_flag_analysis = fraud_data.get("red_flag_analysis", {})
        fraud_parsed = red_flag_analysis.get("parsed", {})
        
        # Extract payout recommendation
        payout_data = llm_outputs.get("payout_recommendation", {})
        settlement_analysis = payout_data.get("settlement_analysis", {})
        payout_parsed = settlement_analysis.get("parsed", {})
        
        # Build detailed damage areas list from LLM and CU variants.
        damage_areas = _extract_damage_areas_from_metadata(app_metadata, claim_id)
        total_estimated_damage = sum(area.get("estimated_cost", 0.0) for area in damage_areas)
        
        # Parse payout amounts
        payout_amount = 0.0
        if payout_parsed:
            recommended = payout_parsed.get(
                "recommended_settlement",
                payout_parsed.get("recommended_amount",
                payout_parsed.get("recommended_payout", 0))
            )
            if isinstance(recommended, (int, float)):
                payout_amount = float(recommended)
            elif isinstance(recommended, str):
                try:
                    payout_amount = float(recommended.replace(",", "").replace("$", "").replace("€", "").replace("\u202f", ""))
                except Exception:
                    pass
        
        # Build fraud indicators
        fraud_indicators = []
        for indicator in fraud_parsed.get("red_flags", fraud_parsed.get("indicators", [])):
            if isinstance(indicator, dict):
                fraud_indicators.append({
                    "indicator_type": indicator.get("category", indicator.get("type", "general")),
                    "severity": "low",  # Default to low
                    "description": indicator.get("indicator", indicator.get("description", str(indicator))),
                    "confidence": 0.7,
                })
            elif isinstance(indicator, str):
                fraud_indicators.append({
                    "indicator_type": "general",
                    "severity": "low",
                    "description": indicator,
                    "confidence": 0.7,
                })
        
        # Build policy citations
        policy_citations = []
        for citation in payout_parsed.get("policy_citations", []):
            if isinstance(citation, dict):
                policy_citations.append({
                    "policy_id": citation.get("policy_id", "AC-001"),
                    "policy_name": citation.get("title", citation.get("policy_name", "")),
                    "section": citation.get("section", ""),
                    "citation_text": citation.get("text", citation.get("citation_text", "")),
                    "relevance_score": citation.get("relevance", citation.get("relevance_score", 0.9)),
                    "supports_coverage": True,
                })
        
        if not policy_citations and app_metadata.persona != AUTOMOTIVE_PERSONA:
            policy_citations = [{
                "policy_id": "AC-DMG-001",
                "policy_name": "Damage Assessment Standards",
                "section": "Assessment",
                "citation_text": "Standard damage assessment applied",
                "relevance_score": 0.9,
                "supports_coverage": True,
            }]
        
        created_at = metadata.get("created_at", datetime.now(UTC).isoformat())
        
        return {
            "claim_id": claim_id,
            "status": "completed",
            "overall_severity": visual_parsed.get("overall_severity", "moderate").lower(),
            "total_estimated_damage": total_estimated_damage if total_estimated_damage > 0 else payout_amount,
            "damage_areas": damage_areas,
            "liability": {
                "fault_determination": fault_parsed.get("fault_determination", fault_parsed.get("primary_fault", "Pending")),
                "fault_percentage": fault_parsed.get("fault_percentage", fault_parsed.get("liability_percentage", 0)),
                "contributing_factors": _extract_string_list(fault_parsed.get("contributing_factors", [])),
                "liability_notes": fault_parsed.get("rationale") or fault_parsed.get("summary"),
            },
            "fraud_indicators": fraud_indicators,
            "policy_citations": policy_citations,
            "payout_recommendation": {
                "recommended_amount": payout_amount,
                "min_amount": payout_amount * 0.8 if payout_amount > 0 else 0,
                "max_amount": payout_amount * 1.2 if payout_amount > 0 else 0,
                "breakdown": {},
                "adjustments": payout_parsed.get("adjustments", []),
            },
            "adjuster_decision": None,
            "created_at": created_at,
            "updated_at": created_at,
        }
    except Exception as e:
        logger.error(f"Failed to read metadata for {claim_id}: {e}")
        return None


def _get_field_value(fields: dict, field_name: str, default: str = "") -> str:
    """Extract field value from content understanding fields."""
    field = fields.get(field_name, {})
    return field.get("valueString", field.get("valueDate", default)) or default


def _extract_string_list(items: List[Any]) -> List[str]:
    """Convert a list of items (possibly dicts) to a list of strings."""
    result = []
    for item in items:
        if isinstance(item, str):
            result.append(item)
        elif isinstance(item, dict):
            # Try to extract a meaningful string from the dict
            text = item.get("indicator", item.get("description", item.get("text", item.get("name", ""))))
            if text:
                result.append(str(text))
            else:
                # Fallback: use the first string value found
                for v in item.values():
                    if isinstance(v, str) and v:
                        result.append(v)
                        break
        else:
            result.append(str(item))
    return result


def _get_media_from_files(app_metadata) -> List[dict]:
    """
    Generate media list from storage (supports both local and Azure Blob storage).
    """
    media_list = []
    
    if not app_metadata or not app_metadata.files:
        return media_list
    claim_id = app_metadata.id
    
    # Content type mapping
    content_types = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
        ".tiff": "image/tiff",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".avi": "video/x-msvideo",
        ".mkv": "video/x-matroska",
        ".webm": "video/webm",
    }
    
    for stored_file in app_metadata.files:
        filename = stored_file.filename
        ext = Path(filename).suffix.lower()
        if ext in content_types:
            # Determine media type from extension
            if ext in [".mp4", ".mov", ".avi", ".mkv", ".webm"]:
                media_type = "video"
            elif ext in [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".webp"]:
                media_type = "image"
            else:
                media_type = "document"
            
            # Always use proxy URL — direct blob URLs fail when public access is disabled
            url = f"/api/applications/{claim_id}/files/{filename}"
            
            media_list.append({
                "media_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{claim_id}/{filename}")),
                "filename": filename,
                "content_type": content_types.get(ext, "application/octet-stream"),
                "media_type": media_type,
                "size": 0,  # Size not available from metadata
                "thumbnail_url": url if media_type == "image" else None,
                "url": url,
                "processed": True,
                "analysis_summary": None,
                "uploaded_at": app_metadata.created_at,
            })
    
    return media_list


def _get_keyframes_from_files(claim_id: str, media_id: str) -> tuple[List[dict], float]:
    """
    Generate synthetic keyframes for video files based on video analysis data.
    Returns tuple of (keyframes list, video duration in seconds).
    
    Uses storage provider abstraction to support both local and Azure Blob storage.
    """
    settings = load_settings()
    root = settings.app.storage_root
    
    keyframes = []
    video_duration = 30.0  # Default duration in seconds
    
    # Use storage provider to load metadata (supports both local and blob storage)
    app_metadata = load_application(root, claim_id)
    
    if not app_metadata:
        return keyframes, video_duration
    
    try:
        # Find video file info
        video_filename = None
        for file_info in app_metadata.files or []:
            filename = file_info.filename
            if filename.lower().endswith(('.mp4', '.mov', '.avi', '.webm')):
                video_filename = filename
                break
        
        if not video_filename:
            return keyframes, video_duration
        
        # Extract video analysis fields from metadata
        # extracted_fields can be either a dict (key = "filename:fieldname") or a list
        extracted_fields = app_metadata.extracted_fields or {}
        video_fields = {}
        
        if isinstance(extracted_fields, dict):
            # New format: dict with "filename:FieldName" keys
            for field_key, field_data in extracted_fields.items():
                if field_key.startswith(video_filename + ":"):
                    key = field_key.split(":", 1)[1]
                    if isinstance(field_data, dict):
                        video_fields[key] = field_data.get("value")
                    else:
                        video_fields[key] = field_data
        elif isinstance(extracted_fields, list):
            # Old format: list of {"name": "filename:FieldName", "value": ...}
            for field in extracted_fields:
                field_name = field.get("name", "")
                if field_name.startswith(video_filename + ":"):
                    key = field_name.split(":", 1)[1]
                    video_fields[key] = field.get("value")
        
        # Parse incident timestamp (e.g., "00:00:05.600")
        incident_timestamp_str = video_fields.get("IncidentTimestamp", "00:00:00")
        incident_timestamp = 0.0
        if incident_timestamp_str:
            parts = incident_timestamp_str.replace(",", ".").split(":")
            try:
                if len(parts) == 3:
                    h, m, s = parts
                    incident_timestamp = float(h) * 3600 + float(m) * 60 + float(s)
                elif len(parts) == 2:
                    m, s = parts
                    incident_timestamp = float(m) * 60 + float(s)
            except ValueError:
                incident_timestamp = 5.0
        
        incident_type = video_fields.get("IncidentType", "collision")
        incident_detected = video_fields.get("IncidentDetected", True)
        pre_behavior = video_fields.get("PreIncidentBehavior", "")
        post_behavior = video_fields.get("PostIncidentBehavior", "")
        weather = video_fields.get("WeatherConditions", "")
        road_type = video_fields.get("RoadType", "")
        
        # Estimate video duration based on incident timestamp
        if incident_timestamp > 0:
            video_duration = max(incident_timestamp * 2, 20.0)  # Assume incident is roughly in middle
        
        # Generate keyframes at key moments
        keyframe_times = []
        
        # Keyframe before incident (pre-incident context)
        if incident_timestamp > 2:
            keyframe_times.append((incident_timestamp - 2, "Pre-incident", False, pre_behavior or "Vehicle approaching"))
        
        # Keyframe at incident
        if incident_detected:
            keyframe_times.append((
                incident_timestamp, 
                f"Incident: {incident_type}", 
                True, 
                f"Impact detected - {incident_type}"
            ))
        
        # Keyframe after incident
        keyframe_times.append((
            incident_timestamp + 2, 
            "Post-incident", 
            True, 
            post_behavior or "Post-collision assessment"
        ))
        
        # Additional context keyframes
        if incident_timestamp > 5:
            keyframe_times.insert(0, (0.5, "Video start", False, f"Recording begins - {road_type or 'road'}"))
        
        # Generate keyframe objects
        for i, (timestamp, label, damage_detected, description) in enumerate(keyframe_times):
            minutes = int(timestamp // 60)
            seconds = timestamp % 60
            timestamp_formatted = f"{minutes:02d}:{seconds:05.2f}"
            
            keyframes.append({
                "keyframe_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{claim_id}-{media_id}-kf-{i}")),
                "timestamp": timestamp,
                "timestamp_formatted": timestamp_formatted,
                "thumbnail_url": None,  # No actual thumbnail available
                "description": description,
                "damage_detected": damage_detected,
                "damage_areas": [],
                "confidence": 0.85 if damage_detected else 0.75,
            })
        
        return keyframes, video_duration
        
    except Exception as e:
        logger.error(f"Failed to get keyframes from files: {e}")
        return [], video_duration


# ============================================================================
# Pydantic Models
# ============================================================================

class ClaimSubmitRequest(BaseModel):
    """Request model for claim submission."""
    external_reference: Optional[str] = Field(None, description="External claim reference ID")
    claimant_name: Optional[str] = None
    vehicle_info: Optional[dict] = None
    incident_description: Optional[str] = None
    incident_date: Optional[str] = None


class ClaimSubmitResponse(BaseModel):
    """Response from claim submission."""
    claim_id: str
    status: str
    created_at: str
    file_count: int
    message: str


class UploadedClaimFile(BaseModel):
    """A file added to a claim, under the name it is stored with."""
    filename: str
    media_type: str
    size_bytes: int


class DuplicateClaimFile(BaseModel):
    """An uploaded file whose content the claim already holds."""
    filename: str
    duplicate_of: str


class ClaimUploadResponse(BaseModel):
    """Files added to a claim and uploads skipped as duplicates."""
    claim_id: str
    added: List[UploadedClaimFile]
    duplicates: List[DuplicateClaimFile]


class ProcessingStatusResponse(BaseModel):
    """Response for processing status."""
    claim_id: str
    status: str
    total_files: int
    completed: int
    failed: int
    progress_percent: float


class DamageAreaItem(BaseModel):
    """Response for a damage area item."""
    area_id: str
    location: str
    severity: str  # minor, moderate, severe, total_loss
    confidence: Optional[float] = None
    estimated_cost: float = 0.0
    description: str = ""
    bounding_box: Optional[dict] = None
    source_media_id: Optional[str] = None
    parts: List[str] = []
    clarification_required: bool = False
    damage_types: List[str] = []
    repair_method: Optional[str] = None
    # Repair cost reference: priced lines of the zone, and parts priced in another zone.
    priced: Optional[bool] = None
    repair_lines: List[dict] = []
    included_parts: List[str] = []
    included_in: List[str] = []


class LiabilityAssessmentResponse(BaseModel):
    """Response for liability assessment."""
    fault_determination: str
    fault_percentage: int
    contributing_factors: List[str]
    liability_notes: Optional[str] = None


class FraudIndicatorItem(BaseModel):
    """Response for fraud indicator."""
    indicator_type: str
    severity: str  # low, medium, high
    description: str
    confidence: float = 0.85


class PayoutRecommendationResponse(BaseModel):
    """Response for payout recommendation."""
    recommended_amount: Optional[float]
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None
    breakdown: dict = {}
    adjustments: List[dict] = []


class PolicyCitationItem(BaseModel):
    """Response for policy citation."""
    policy_id: str
    policy_name: str = ""
    section: Optional[str] = None
    citation_text: str = ""
    relevance_score: float = 0.9
    supports_coverage: bool = True


class ClaimAssessmentResponse(BaseModel):
    """Full claim assessment response - aligned with frontend expectations."""
    claim_id: str
    status: str
    overall_severity: str  # minor, moderate, severe, total_loss
    total_estimated_damage: Optional[float] = 0.0
    damage_areas: List[DamageAreaItem] = []
    liability: LiabilityAssessmentResponse
    fraud_indicators: List[FraudIndicatorItem] = []
    policy_citations: List[PolicyCitationItem] = []
    payout_recommendation: PayoutRecommendationResponse
    repair_estimate: Optional[dict] = None
    adjuster_decision: Optional[dict] = None
    created_at: str = ""
    updated_at: Optional[str] = None


class AdjusterDecisionRequest(BaseModel):
    """Request for adjuster decision update."""
    decision: str = Field(..., description="approved, denied, pending_review")
    approved_amount: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    notes: Optional[str] = None


class PolicySearchRequest(BaseModel):
    """Request for policy search."""
    query: str = Field(..., description="Natural language query")
    category: Optional[str] = Field(None, description="Filter by category")
    top_k: int = Field(5, ge=1, le=20)


class PolicySearchResponse(BaseModel):
    """Response from policy search."""
    query: str
    results: List[dict]
    total_results: int


class MediaItemResponse(BaseModel):
    """Response for a media item."""
    media_id: str
    filename: str
    content_type: str
    media_type: str
    size: int = 0
    thumbnail_url: Optional[str] = None
    url: str
    processed: bool
    analysis_summary: Optional[str] = None
    uploaded_at: str


class MediaListResponse(BaseModel):
    """Response for media list."""
    claim_id: str
    media_items: List[MediaItemResponse]
    total_count: int


class KeyframeResponse(BaseModel):
    """Response for video keyframe."""
    keyframe_id: str
    timestamp: float
    timestamp_formatted: str
    thumbnail_url: Optional[str] = None
    description: Optional[str] = None
    damage_detected: bool
    damage_areas: List[dict] = Field(default_factory=list)
    confidence: float = 0.8


class KeyframesListResponse(BaseModel):
    """Response for keyframes list."""
    media_id: str
    duration: float
    keyframes: List[KeyframeResponse]
    total_keyframes: int


class DamageAreaResponse(BaseModel):
    """Response for detected damage area."""
    area_id: str
    location: str
    severity: str
    confidence: Optional[float] = None
    bounding_box: Optional[dict | list[float]] = None
    source_media_id: str
    parts: list[str] = Field(default_factory=list)
    damage_types: list[str] = Field(default_factory=list)


# ============================================================================
# Claim Submission Endpoints
# ============================================================================

@router.post("/submit", response_model=ClaimSubmitResponse)
async def submit_claim(
    files: List[UploadFile] = File(...),
    external_reference: Optional[str] = Form(None),
    claimant_name: Optional[str] = Form(None),
    vehicle_info: Optional[str] = Form(None),  # JSON string
    incident_description: Optional[str] = Form(None),
    incident_date: Optional[str] = Form(None),
) -> ClaimSubmitResponse:
    """
    Submit a new automotive claim with multimodal files.
    
    Accepts PDF documents, images (JPEG, PNG), and videos (MP4, MOV).
    Files are automatically routed to appropriate Azure Content Understanding analyzers.
    """
    claim_id = str(uuid.uuid4())[:8]
    created_at = datetime.now(UTC).isoformat()
    
    # Validate files
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required")
    
    file_infos = []
    for upload_file in files:
        content = await upload_file.read()
        detection = detect_media_type(content, upload_file.filename)
        
        if not detection.is_supported:
            logger.warning(f"Unsupported file type: {upload_file.filename}")
            continue
        
        file_infos.append(FileInfo(
            file_id=str(uuid.uuid4()),
            filename=upload_file.filename,
            file_bytes=content,
            content_type=detection.mime_type,
            claim_id=claim_id,
            metadata={
                "media_type": detection.media_type.value,
                "external_reference": external_reference,
                "claimant_name": claimant_name,
                "incident_date": incident_date,
            }
        ))
    
    if not file_infos:
        raise HTTPException(status_code=400, detail="No valid files were uploaded")
    
    # Store claim metadata in database
    try:
        repository = ClaimsMediaRepository()
        await repository.initialize_tables()
        
        # Save initial claim record
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO workbenchiq.claims (
                    claim_id, external_reference, claimant_name,
                    incident_description, incident_date, status, created_at
                ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (claim_id) DO UPDATE SET
                    external_reference = EXCLUDED.external_reference,
                    updated_at = CURRENT_TIMESTAMP
                """,
                claim_id,
                external_reference,
                claimant_name,
                incident_description,
                incident_date,
                "pending_processing",
                created_at,
            )
    except Exception as e:
        logger.error(f"Failed to save claim: {e}")
        # Continue without database - files will still be processed
    
    return ClaimSubmitResponse(
        claim_id=claim_id,
        status="pending_processing",
        created_at=created_at,
        file_count=len(file_infos),
        message=f"Claim submitted successfully with {len(file_infos)} files",
    )


def _stored_digests(files: List[Any]) -> Dict[str, str]:
    """SHA-256 of each stored file's content, mapped to its file name."""
    from ..storage import load_file_content

    digests: Dict[str, str] = {}
    for stored in files:
        content = load_file_content(stored)
        if content is not None:
            digests.setdefault(hashlib.sha256(content).hexdigest(), stored.filename)
    return digests


def _free_name(filename: str, taken: set[str]) -> str:
    """The file name, numbered when the claim already has a different file with that name."""
    if filename not in taken:
        return filename
    stem, suffix = Path(filename).stem, Path(filename).suffix
    index = 2
    while f"{stem}-{index}{suffix}" in taken:
        index += 1
    return f"{stem}-{index}{suffix}"


@router.post("/{claim_id}/upload", response_model=ClaimUploadResponse)
async def upload_claim_files(
    claim_id: str,
    files: List[UploadFile] = File(...),
) -> ClaimUploadResponse:
    """Add evidence files to an existing claim.

    A file whose content the claim already holds is skipped and reported as a duplicate,
    and a new file never replaces an existing one with the same name. The added files are
    left unextracted: ``POST /api/applications/{id}/process`` extracts them and analyses
    the claim again.
    """
    from ..file_capabilities import detect_media_type as media_type_of, is_supported_file
    from ..storage import save_application_metadata, save_uploaded_files

    settings = load_settings()
    root = settings.app.storage_root
    app_md = await asyncio.to_thread(load_application, root, claim_id)
    if not app_md:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} not found")
    claim_id = app_md.id
    if app_md.processing_status in ("extracting", "analyzing"):
        raise HTTPException(status_code=409, detail="The claim is being processed")

    uploads = []
    for upload_file in files:
        name = Path((upload_file.filename or "").replace("\\", "/")).name
        if not is_supported_file(name, app_md.persona):
            raise HTTPException(
                status_code=400, detail=f"Unsupported file type: {upload_file.filename}"
            )
        uploads.append((name, await upload_file.read()))

    known = await asyncio.to_thread(_stored_digests, app_md.files)
    taken = {stored.filename for stored in app_md.files}
    added: List[UploadedClaimFile] = []
    duplicates: List[DuplicateClaimFile] = []
    to_save = []
    for name, content in uploads:
        digest = hashlib.sha256(content).hexdigest()
        if digest in known:
            duplicates.append(DuplicateClaimFile(filename=name, duplicate_of=known[digest]))
            continue
        stored_name = _free_name(name, taken)
        taken.add(stored_name)
        known[digest] = stored_name
        to_save.append({"name": stored_name, "content": content})
        added.append(
            UploadedClaimFile(
                filename=stored_name,
                media_type=media_type_of(stored_name),
                size_bytes=len(content),
            )
        )

    if to_save:
        stored_files = await asyncio.to_thread(
            save_uploaded_files,
            root,
            claim_id,
            to_save,
            public_base_url=settings.app.public_files_base_url,
        )
        for stored in stored_files:
            stored.media_type = media_type_of(stored.filename)
        app_md.files.extend(stored_files)
        app_md.status = "uploaded"
        await asyncio.to_thread(save_application_metadata, root, app_md)
        logger.info(
            "Added %d files to claim %s (%d duplicates skipped)",
            len(stored_files),
            claim_id,
            len(duplicates),
        )

    return ClaimUploadResponse(claim_id=claim_id, added=added, duplicates=duplicates)


@router.post("/{claim_id}/process", response_model=ProcessingStatusResponse)
async def process_claim(
    claim_id: str,
    background_tasks: BackgroundTasks,
) -> ProcessingStatusResponse:
    """
    Trigger multimodal processing for all uploaded claim files.
    
    Processing happens asynchronously. Use the status endpoint to check progress.
    """
    # In a real implementation, this would:
    # 1. Retrieve uploaded files from storage
    # 2. Queue them for processing
    # 3. Return immediately with a status
    
    return ProcessingStatusResponse(
        claim_id=claim_id,
        status="processing",
        total_files=0,
        completed=0,
        failed=0,
        progress_percent=0.0,
    )


@router.get("/{claim_id}/status", response_model=ProcessingStatusResponse)
async def get_processing_status(claim_id: str) -> ProcessingStatusResponse:
    """
    Get the processing status for a claim.
    """
    # Query database for actual status
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT status, 
                       (SELECT COUNT(*) FROM workbenchiq.claim_media WHERE claim_id = $1) as total,
                       (SELECT COUNT(*) FROM workbenchiq.claim_media WHERE claim_id = $1 AND status = 'completed') as completed,
                       (SELECT COUNT(*) FROM workbenchiq.claim_media WHERE claim_id = $1 AND status = 'failed') as failed
                FROM workbenchiq.claims
                WHERE claim_id = $1
                """,
                claim_id,
            )
            
            if not row:
                raise HTTPException(status_code=404, detail="Claim not found")
            
            total = row["total"] or 0
            completed = row["completed"] or 0
            failed = row["failed"] or 0
            progress = (completed + failed) / total * 100 if total > 0 else 0
            
            return ProcessingStatusResponse(
                claim_id=claim_id,
                status=row["status"],
                total_files=total,
                completed=completed,
                failed=failed,
                progress_percent=progress,
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get status: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve status")


# ============================================================================
# Assessment Endpoints
# ============================================================================

def _assessment_from_database(row: dict, claim_id: str) -> dict:
    """Project the repository's nested assessment onto the same fields as file storage."""
    result = dict(row)
    damage = row.get("damage_assessment") or {}
    if damage:
        result["overall_severity"] = damage.get("severity", "moderate").lower()
        result["damage_areas"] = [
            area for i, raw in enumerate(damage.get("damage_areas") or [])
            if (area := _normalize_damage_area(raw, claim_id, i))
        ]
    liability = row.get("liability_assessment") or {}
    if liability:
        result["liability"] = {
            "fault_determination": liability.get("determination", "Pending"),
            "fault_percentage": liability.get("insured_fault_percentage") or 0,
            "liability_notes": liability.get("rationale"),
        }
    fraud = row.get("fraud_assessment") or {}
    if fraud:
        result["fraud_indicators"] = [
            {"description": item, "severity": fraud.get("risk_level", "low").lower()}
            if isinstance(item, str) else item
            for item in fraud.get("indicators") or []
        ]
    if row.get("payout_assessment"):
        result["payout_recommendation"] = {
            "recommended_amount": row["payout_assessment"].get("recommended_payout")
        }
    if isinstance(row.get("adjuster_decision"), str):
        result["adjuster_decision"] = {
            "decision": row["adjuster_decision"],
            "notes": row.get("adjuster_notes"),
            "decided_at": row.get("decided_at"),
        }
    if row.get("requires_adjuster_review") and not row.get("adjuster_decision"):
        result["status"] = "needs_review"
    return result


def _with_localized_analysis(settings: Any, app_md: Any, language: Optional[str]) -> Any:
    """The case with its analysis in ``language`` when that translation is ready, else as is.

    Analysis models sometimes write a value in another language than the analysis one: the
    localized analysis translates it, the canonical one keeps it.
    """
    if not app_md or not language:
        return app_md
    from dataclasses import replace

    from ..processing import cached_localized_analysis_payload

    localized = cached_localized_analysis_payload(settings, app_md, language)
    outputs = (localized or {}).get("llm_outputs")
    return replace(app_md, llm_outputs=outputs) if isinstance(outputs, dict) else app_md


@router.get("/{claim_id}/assessment", response_model=ClaimAssessmentResponse)
async def get_claim_assessment(
    claim_id: str, language: Optional[str] = Query(None)
) -> ClaimAssessmentResponse:
    """
    Get the policy-based assessment for a claim.
    
    Returns damage severity, liability determination, fraud risk, and payout recommendation
    with policy citations, in ``language`` once the analysis translation is cached.
    
    Falls back to file-based storage if database has no data (backward compatibility).
    """
    from ..languages import UnsupportedLanguageError, require_language

    try:
        language = require_language(language) if language else None
    except UnsupportedLanguageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    settings = load_settings()
    app_metadata = load_application(settings.app.storage_root, claim_id)
    claim_id = app_metadata.id if app_metadata else claim_id
    assessment_data = None
    
    # Try database first (if available)
    try:
        repository = ClaimsMediaRepository()
        assessment_data = await repository.get_claim_assessment(claim_id)
    except Exception as db_error:
        logger.debug(f"Database access failed for {claim_id}, using file fallback: {db_error}")
    
    # Fallback to file-based storage
    from_database = bool(assessment_data)
    if not from_database:
        logger.info(f"Using file-based fallback for assessment {claim_id}")
        assessment_data = _get_assessment_from_files(
            claim_id, _with_localized_analysis(settings, app_metadata, language)
        )
    
    if not assessment_data:
        raise HTTPException(status_code=404, detail="Assessment not found")

    try:
        if from_database:
            assessment_data = _assessment_from_database(assessment_data, claim_id)
        if app_metadata and app_metadata.persona == AUTOMOTIVE_PERSONA:
            if from_database:
                areas = _extract_damage_areas_from_metadata(app_metadata, claim_id)
                has_photos = any(
                    isinstance(page, dict) and page.get("image_analysis")
                    for page in app_metadata.markdown_pages or []
                )
                if areas or has_photos:
                    assessment_data["damage_areas"] = areas
            _apply_repair_estimate(assessment_data, app_metadata)

        # Build damage areas
        damage_areas = []
        for area in assessment_data.get("damage_areas", []):
            if isinstance(area, dict):
                damage_areas.append(DamageAreaItem(
                    area_id=area.get("area_id", str(uuid.uuid4())),
                    location=area.get("location", "unknown"),
                    severity=area.get("severity", "moderate"),
                    confidence=_damage_confidence(area.get("confidence")),
                    estimated_cost=area.get("estimated_cost", 0.0),
                    description=area.get("description") or "",
                    bounding_box=area.get("bounding_box"),
                    source_media_id=area.get("source_media_id"),
                    parts=area.get("parts") or [],
                    damage_types=area.get("damage_types") or [],
                    repair_method=area.get("repair_method"),
                    priced=area.get("priced"),
                    repair_lines=area.get("repair_lines") or [],
                    included_parts=area.get("included_parts") or [],
                    included_in=area.get("included_in") or [],
                ))
        
        # Build liability
        liability_data = assessment_data.get("liability", {})
        liability = LiabilityAssessmentResponse(
            fault_determination=liability_data.get("fault_determination", "Pending"),
            fault_percentage=liability_data.get("fault_percentage", 0),
            contributing_factors=liability_data.get("contributing_factors", []),
            liability_notes=liability_data.get("liability_notes"),
        )
        
        # Build fraud indicators
        fraud_indicators = []
        for indicator in assessment_data.get("fraud_indicators", []):
            if isinstance(indicator, dict):
                fraud_indicators.append(FraudIndicatorItem(
                    indicator_type=indicator.get("indicator_type", "general"),
                    severity=indicator.get("severity", "low"),
                    description=indicator.get("description", ""),
                    confidence=indicator.get("confidence", 0.7),
                ))
        
        # Build policy citations
        policy_citations = []
        for citation in assessment_data.get("policy_citations", []):
            if isinstance(citation, dict):
                policy_citations.append(PolicyCitationItem(
                    policy_id=citation.get("policy_id", ""),
                    policy_name=citation.get("policy_name", citation.get("title", "")),
                    section=citation.get("section"),
                    citation_text=citation.get("citation_text", citation.get("text", "")),
                    relevance_score=citation.get("relevance_score", citation.get("relevance", 0.9)),
                    supports_coverage=citation.get("supports_coverage", True),
                ))
        
        # Build payout recommendation
        payout_data = assessment_data.get("payout_recommendation", {})
        payout = PayoutRecommendationResponse(
            recommended_amount=payout_data.get("recommended_amount", 0.0),
            min_amount=payout_data.get("min_amount"),
            max_amount=payout_data.get("max_amount"),
            breakdown=payout_data.get("breakdown", {}),
            adjustments=payout_data.get("adjustments", []),
        )
        
        return ClaimAssessmentResponse(
            claim_id=claim_id,
            status=assessment_data.get("status", "pending"),
            overall_severity=assessment_data.get("overall_severity", "moderate"),
            total_estimated_damage=assessment_data.get("total_estimated_damage", 0.0),
            damage_areas=damage_areas,
            liability=liability,
            fraud_indicators=fraud_indicators,
            policy_citations=policy_citations,
            payout_recommendation=payout,
            repair_estimate=assessment_data.get("repair_estimate"),
            adjuster_decision=assessment_data.get("adjuster_decision"),
            created_at=assessment_data.get("created_at", ""),
            updated_at=assessment_data.get("updated_at"),
        )
    except Exception as e:
        logger.error("Failed to build assessment response for %s: %s", claim_id, e)
        raise HTTPException(status_code=500, detail="Failed to retrieve assessment")


class RepairEstimateArea(BaseModel):
    """A damaged zone to price."""
    area_id: Optional[str] = None
    location: str = Field(..., description="Zone code (front_left, rear, hood...) or part code")
    severity: Literal["minor", "moderate", "severe", "total_loss"] = "moderate"
    parts: List[str] = Field(default_factory=list, description="Damaged part codes")
    clarification_required: bool = Field(False, description="Do not price unresolved damage")
    damage_types: List[str] = Field(default_factory=list)
    repair_method: Optional[Literal["repair", "replace", "inspect", "unknown"]] = None


class RepairEstimateRequest(BaseModel):
    """Inputs of a standalone repair cost reference estimate."""
    vehicle_type: Optional[VehicleType] = Field(
        None, description="Explicit tariff, otherwise an exact catalogue match when available"
    )
    make: str = ""
    model: str = ""
    year: Optional[int] = Field(None, ge=1950, le=2100)
    country: str = Field("FR", description="FR (EUR) or CH (CHF)")
    areas: List[RepairEstimateArea]
    deductible: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    quote_total: Optional[float] = Field(None, ge=0, allow_inf_nan=False)
    airbag_deployed: bool = False
    seed: str = Field("", description="Stable key, such as a claim id, for per-claim variation")

    @field_validator("country")
    @classmethod
    def normalize_market(cls, value: str) -> str:
        if value.upper() not in MARKETS:
            raise ValueError("Unsupported market: expected FR or CH")
        return value.upper()


def repair_estimate_for_metadata(app_metadata) -> dict:
    """Same normalized evidence for the API, agent tool and workflow context."""
    areas = _extract_damage_areas_from_metadata(app_metadata, app_metadata.id)
    estimate = estimate_for_application(app_metadata, areas)
    estimate["claim_id"] = app_metadata.id
    return estimate


def check_motor_approval(app_metadata, decision: str) -> None:
    """Recheck the current evidence, not a potentially stale approval shown in a tab."""
    if not app_metadata or app_metadata.persona != AUTOMOTIVE_PERSONA:
        return
    if decision.strip().lower() not in {"approve", "approved", "approve_with_conditions"}:
        return
    flags = motor_review_flags(repair_estimate_for_metadata(app_metadata))
    if flags:
        raise HTTPException(status_code=409, detail={"code": "motor_estimate", "reasons": flags})


def repair_estimate_for_claim(claim_id: str) -> Optional[dict]:
    """Repair cost reference of a stored motor claim, or None when it is not one."""
    settings = load_settings()
    app_metadata = load_application(settings.app.storage_root, claim_id)
    if not app_metadata or app_metadata.persona != AUTOMOTIVE_PERSONA:
        return None
    return repair_estimate_for_metadata(app_metadata)


@router.get("/{claim_id}/repair-estimate")
async def get_repair_estimate(claim_id: str) -> dict:
    """Simulated repair cost reference of a motor claim's damage zones.

    Prices are invented but coherent with the vehicle's make (tier), age (brand dealer or
    approved body shop) and market (France EUR, Switzerland CHF): replaced and repaired
    parts, labour levels T1-T3, paint, related costs, VAT, quote check and deductible.
    """
    estimate = repair_estimate_for_claim(claim_id)
    if estimate is None:
        raise HTTPException(status_code=404, detail="Motor claim not found")
    return estimate


@router.post("/repair-estimate")
async def create_repair_estimate(request: RepairEstimateRequest) -> dict:
    """Price damage zones without a stored claim (same reference as the claim view)."""
    return estimate_repair_costs(
        vehicle_type=request.vehicle_type,
        make=request.make,
        model=request.model,
        year=request.year,
        areas=[area.model_dump() for area in request.areas],
        country=request.country,
        seed=request.seed,
        deductible=request.deductible,
        quote_total=request.quote_total,
        airbag_deployed=request.airbag_deployed,
    )


@router.put("/{claim_id}/assessment/decision")
async def update_adjuster_decision(
    claim_id: str,
    request: AdjusterDecisionRequest,
) -> dict:
    """
    Update the adjuster's decision on a claim.
    """
    settings = load_settings()
    app_metadata = load_application(settings.app.storage_root, claim_id)
    check_motor_approval(app_metadata, request.decision)
    claim_id = app_metadata.id if app_metadata else claim_id
    repository = ClaimsMediaRepository()
    
    try:
        updated = await repository.update_adjuster_decision(
            claim_id=claim_id,
            decision=request.decision,
            approved_amount=request.approved_amount,
            notes=request.notes,
        )
        
        if not updated:
            raise HTTPException(status_code=404, detail="Assessment not found")
        return {
            "claim_id": claim_id,
            "decision": request.decision,
            "updated_at": datetime.now(UTC).isoformat(),
            "message": "Decision updated successfully",
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update decision: {e}")
        raise HTTPException(status_code=500, detail="Failed to update decision")


@router.get("/pending", response_model=List[dict])
async def list_pending_claims(
    limit: int = Query(50, ge=1, le=100),
) -> List[dict]:
    """
    List claims pending adjuster review.
    """
    repository = ClaimsMediaRepository()
    
    try:
        pending = await repository.list_pending_assessments(limit=limit)
        return pending
    except Exception as e:
        logger.error(f"Failed to list pending claims: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve pending claims")


# ============================================================================
# Policy Search Endpoints
# ============================================================================

@router.post("/policies/search", response_model=PolicySearchResponse)
async def search_policies(request: PolicySearchRequest) -> PolicySearchResponse:
    """
    Search claims policies using semantic search.
    
    Returns relevant policy sections based on natural language query.
    """
    settings = load_settings()
    # Use unified indexer-compatible search service
    search_service = AutomotiveClaimsPolicySearchService(settings)
    
    try:
        # Lower threshold for the policy search UI (single keywords often score lower)
        if request.category:
            results = await search_service.filtered_search(
                query=request.query,
                category=request.category,
                top_k=request.top_k,
                similarity_threshold=0.3,
            )
        else:
            results = await search_service.hybrid_search(
                query=request.query,
                top_k=request.top_k,
                similarity_threshold=0.3,
            )
        
        return PolicySearchResponse(
            query=request.query,
            results=[
                {
                    "chunk_id": str(r.chunk_id),
                    "policy_id": r.policy_id,
                    "policy_name": r.policy_name,
                    "category": r.category,
                    "content": r.content,
                    "similarity": r.similarity,
                    "severity": r.risk_level,  # Map risk_level to severity for API compatibility
                    "criteria_id": r.criteria_id,
                }
                for r in results
            ],
            total_results=len(results),
        )
    except Exception as e:
        logger.error(f"Policy search failed: {e}")
        raise HTTPException(status_code=500, detail="Policy search failed")


@router.get("/policies/context")
async def get_policy_context(
    query: str = Query(..., description="Query for policy context"),
    category: Optional[str] = Query(None),
    top_k: int = Query(5, ge=1, le=20),
) -> dict:
    """
    Get formatted policy context for RAG-based chat.
    """
    settings = load_settings()
    
    try:
        context = await get_claims_policy_context(
            settings=settings,
            query=query,
            category=category,
            top_k=top_k,
        )
        
        return {"query": query, "context": context}
    except Exception as e:
        logger.error(f"Failed to get policy context: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve policy context")


# ============================================================================
# Media Endpoints
# ============================================================================

@router.get("/{claim_id}/media", response_model=MediaListResponse)
async def list_claim_media(claim_id: str) -> MediaListResponse:
    """Use the same media identifiers as the application photo readings."""
    app_metadata = load_application(load_settings().app.storage_root, claim_id)
    claim_id = app_metadata.id if app_metadata else claim_id
    media_list = _get_media_from_files(app_metadata)
    if not media_list and not app_metadata:
        media_list = await ClaimsMediaRepository().get_claim_media(claim_id)
    
    items = [
        MediaItemResponse(
            media_id=str(m.get("media_id") or m["id"]),
            filename=m["filename"],
            content_type=m.get("content_type", "application/octet-stream"),
            media_type=m["media_type"],
            size=m.get("size", 0),
            thumbnail_url=m.get("thumbnail_url"),
            url=m.get("url") or f"/api/applications/{claim_id}/files/{m['filename']}",
            processed=m.get("processed", True),
            analysis_summary=m.get("analysis_summary"),
            uploaded_at=m.get("uploaded_at") or m["created_at"].isoformat(),
        )
        for m in media_list
    ]
    
    return MediaListResponse(
        claim_id=claim_id,
        media_items=items,
        total_count=len(items),
    )


@router.get("/{claim_id}/media/{media_id}/keyframes", response_model=KeyframesListResponse)
async def get_media_keyframes(claim_id: str, media_id: str) -> KeyframesListResponse:
    """
    Get extracted keyframes from a video file.
    
    Falls back to file-based storage if database has no data.
    """
    claim_id = _canonical_claim_id(claim_id)
    keyframes = None
    
    # Try database first (if available)
    try:
        repository = ClaimsMediaRepository()
        keyframes = await repository.get_keyframes(claim_id)
        # Filter by media_id if needed
        if keyframes:
            keyframes = [kf for kf in keyframes if str(kf.get("media_id", "")) == media_id]
    except Exception as db_error:
        logger.debug(f"Database access failed for keyframes {claim_id}, using fallback: {db_error}")
    
    # Fallback to file-based storage
    video_duration = 30.0  # Default duration
    if not keyframes:
        keyframes, video_duration = _get_keyframes_from_files(claim_id, media_id)
    
    def format_timestamp(seconds: float) -> str:
        mins = int(seconds // 60)
        secs = seconds % 60
        return f"{mins:02d}:{secs:05.2f}"
    
    items = [
        KeyframeResponse(
            keyframe_id=str(kf.get("id", kf.get("keyframe_id", ""))),
            timestamp=kf.get("timestamp_seconds", kf.get("timestamp", 0.0)),
            timestamp_formatted=kf.get("timestamp_formatted", format_timestamp(kf.get("timestamp_seconds", kf.get("timestamp", 0.0)))),
            thumbnail_url=kf.get("frame_url", kf.get("url", kf.get("thumbnail_url"))),
            description=kf.get("description"),
            damage_detected=kf.get("damage_detected", False),
            damage_areas=kf.get("damage_areas", []),
            confidence=kf.get("confidence", 0.8),
        )
        for kf in keyframes
    ]
    
    return KeyframesListResponse(
        media_id=media_id,
        duration=video_duration,
        keyframes=items,
        total_keyframes=len(items),
    )


async def _media_damage(claim_id: str, media_id: str | None = None) -> list[DamageAreaResponse]:
    """Never attribute the first image's damage, or a declared loss, to another photo."""
    metadata = load_application(load_settings().app.storage_root, claim_id)
    if metadata:
        areas = _photo_damage_areas(metadata, metadata.id)
        apply_damage_codes(metadata, areas)
    else:
        areas = await ClaimsMediaRepository().get_damage_areas(claim_id)
    result = []
    for item in areas:
        source = str(item.get("source_media_id") or item.get("media_id") or "")
        if not source or (media_id is not None and source != media_id):
            continue
        box = item.get("bounding_box")
        result.append(DamageAreaResponse(
            area_id=str(item.get("area_id") or item["id"]),
            location=item.get("location") or item.get("component") or "unknown",
            severity=item.get("severity") or "unknown",
            confidence=_damage_confidence(item.get("confidence")),
            bounding_box=json.loads(box) if isinstance(box, str) else box,
            source_media_id=source,
            parts=item.get("parts") or [],
            damage_types=item.get("damage_types") or [],
        ))
    return result


@router.get("/{claim_id}/media/{media_id}/damage-areas", response_model=List[DamageAreaResponse])
async def get_media_damage_areas(claim_id: str, media_id: str) -> List[DamageAreaResponse]:
    """Get damage observed on the requested image or video frame."""
    return await _media_damage(claim_id, media_id)


@router.get("/{claim_id}/damage-summary", response_model=List[DamageAreaResponse])
async def get_claim_damage_summary(claim_id: str) -> List[DamageAreaResponse]:
    """Get the source-linked observations across all media for a claim."""
    return await _media_damage(claim_id)


# ============================================================================
# Habitation Claims Enhanced Analysis
# ============================================================================

class HabitationAnalysisResponse(BaseModel):
    """Enhanced habitation claim analysis with alerts, timeline, and responsibility."""
    
    class DossierInfoResponse(BaseModel):
        """Dossier identification information"""
        claim_id: str
        customer_name: Optional[str] = None
        claim_date: Optional[str] = None  # DD/MM/YYYY or ISO format
        claim_type: str  # "Tempête", "Inondation", "Dégâts des eaux", etc.
        policy_number: Optional[str] = None
        location: Optional[str] = None
    
    class AlertSignalResponse(BaseModel):
        signal_type: str  # "tempête", "inondation", "grêle", "neige", "other"
        level: str  # "high", "medium", "low"
        description: str
        evidence: str  # Text from document supporting this signal
        policy_ref: Optional[str] = None  # Policy section reference
    
    class TimelineEventResponse(BaseModel):
        event_type: str  # "notification", "damage_report", "assessment", "expert_visit", "call"
        date: str  # ISO format or readable string
        description: str
        evidence: str  # Supporting text from document
        document_section: Optional[str] = None  # Where in document this was found
    
    class ResponsibilityResponse(BaseModel):
        is_covered: bool  # Whether claim is covered by policy
        confidence: float  # 0.0 to 1.0 confidence score
        policy_id: str  # Matching policy condition ID
        policy_name: str  # Human-readable policy name
        reason: str  # Explanation of determination
        exceptions: Optional[List[str]] = None  # Any exceptions or caveats
        supporting_clauses: Optional[List[str]] = None  # Policy clauses supporting determination
    
    class PDFReferenceResponse(BaseModel):
        section_title: str  # Section name in PDF
        page_number: int
        page_offset: Optional[int] = None  # Offset within page
        indicator_text: str  # Text that led to reference
        context: Optional[str] = None  # Surrounding context
    
    class DamageImageAnalysisResponse(BaseModel):
        image_count: int  # Number of damage photos analyzed
        images: List[Dict[str, Any]] = []  # List of analyzed images
        # Each image: {"filename": str, "description": str, "detected_damage": str, 
        #             "validation_status": str, "matches_description": bool, "notes": str}
        overall_assessment: str  # Summary of damage photos analysis
        validation_against_description: str  # How images match written description
    
    information_dossier: Dict[str, str]  # Policy holder info with proper French labels
    dommages_constates: Dict[str, Any]  # Damage details with proper French labels
    dossier_info: DossierInfoResponse  # Claim file identification
    claim_id: str
    alert_signals: List[AlertSignalResponse]
    timeline: List[TimelineEventResponse]
    responsibility_evaluation: Optional[ResponsibilityResponse]
    analyse_images: Optional[DamageImageAnalysisResponse]  # Mistral vision analysis
    policy_links: List[PDFReferenceResponse]
    data_quality: dict  # {"field_name": confidence_score, ...}
    analysis_timestamp: str


def _field_label_mapping() -> Dict[str, str]:
    """Map CamelCase field names to proper French labels"""
    return {
        "AssuréNom": "Nom de l'assuré",
        "AssuréPrenom": "Prénom de l'assuré",
        "EmailAssure": "Email de l'assuré",
        "TelephoneAssure": "Téléphone de l'assuré",
        "AdresseAssure": "Adresse de l'assuré",
        "NumeroContrat": "Numéro de contrat",
        "NumeroPolice": "Numéro de police",
        "NumeroSociétaire": "Numéro sociétaire",
        "FormuleContrat": "Formule de contrat",
        "DateSinistre": "Date du sinistre",
        "NatureSinistre": "Nature du sinistre",
        "LieuSinistre": "Lieu du sinistre",
        "DescriptionSinistre": "Description du sinistre",
        "MontantEstime": "Montant estimé",
        "DateConstat": "Date de constat",
        "ExpertNom": "Nom de l'expert",
        "ExpertContact": "Contact expert",
    }


def _extract_field_value(fields_dict: dict, field_name: str) -> Optional[str]:
    """Extract value from extracted fields, handling both dict and string formats"""
    field = fields_dict.get(field_name)
    if not field:
        return None
    # If it's a dict with 'value' key (from CU API)
    if isinstance(field, dict):
        return field.get("value")
    # If it's a string
    if isinstance(field, str):
        return field if field.strip() else None
    return None


def _organize_fields_by_category(extracted_fields: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Organize extracted fields into logical categories"""
    label_map = _field_label_mapping()
    
    # Define which fields go in each category
    dossier_fields = {
        "AssuréNom", "AssuréPrenom", "EmailAssure", "TelephoneAssure",
        "AdresseAssure", "NumeroContrat", "NumeroPolice", "NumeroSociétaire",
        "FormuleContrat"
    }
    
    dommages_fields = {
        "DateSinistre", "NatureSinistre", "LieuSinistre", "DescriptionSinistre",
        "MontantEstime", "DateConstat", "ExpertNom", "ExpertContact"
    }
    
    info_dossier = {}
    dommages_constates = {}
    
    for field_name in dossier_fields:
        value = _extract_field_value(extracted_fields, field_name)
        if value:
            label = label_map.get(field_name, field_name)
            info_dossier[label] = value
    
    for field_name in dommages_fields:
        value = _extract_field_value(extracted_fields, field_name)
        if value:
            label = label_map.get(field_name, field_name)
            dommages_constates[label] = value
    
    return {
        "information_dossier": info_dossier,
        "dommages_constates": dommages_constates,
    }


@router.get("/habitation/{claim_id}/analysis", response_model=HabitationAnalysisResponse)
async def get_habitation_claims_analysis(claim_id: str) -> dict:
    """
    Get enhanced habitation claims analysis including:
    - Information dossier (policy holder info, contract details)
    - Dommages constatés (damage details with proper field organization)
    - Alert signals (weather warnings, risk indicators)
    - Event chronology (timeline of facts, timestamps)
    - Responsibility evaluation (liability assessment per climate events)
    - Analyse images (Mistral vision analysis of damage photos)
    - PDF source references (indexed links to policy documents)
    
    This endpoint analyzes habitation claims against the brand's policy conditions
    and extracts comprehensive claim analysis with full traceability to source
    documents and policy sections.
    
    Args:
        claim_id: The application/claim ID
    
    Returns:
        Enhanced analysis with properly organized fields, alert signals, timeline,
        responsibility evaluation, image analysis, and PDF references
    
    Raises:
        404: Claim not found
        400: Claim is not a habitation_claims persona
    """
    settings = load_settings()
    
    claim_id = _canonical_claim_id(claim_id)
    # Load application metadata
    app_md = load_application(settings.app.storage_root, claim_id)
    if not app_md:
        raise HTTPException(
            status_code=404,
            detail=f"Claim {claim_id} not found"
        )
    
    # Verify this is a habitation claim
    if app_md.persona != "habitation_claims":
        raise HTTPException(
            status_code=400,
            detail=f"Enhanced analysis only available for habitation claims, got {app_md.persona}"
        )
    
    # Get extracted fields and document markdown
    extracted_fields = app_md.extracted_fields or {}
    document_markdown = app_md.document_markdown or ""
    
    if not document_markdown:
        raise HTTPException(
            status_code=400,
            detail="No document content available for analysis"
        )
    
    try:
        # Run enhanced analysis
        analyzer = HabitationClaimsAnalyzer()
        analysis = analyzer.analyze(
            claim_id=claim_id,
            extracted_fields=extracted_fields,
            document_markdown=document_markdown,
            persona_config=None,
        )
        
        # Format alert signals
        alert_signals = [
            {
                "signal_type": signal.signal_type,
                "level": signal.level.value if hasattr(signal.level, 'value') else str(signal.level),
                "description": signal.description,
                "evidence": signal.evidence,
                "policy_ref": signal.policy_ref,
            }
            for signal in analysis.alert_signals
        ]
        
        # Format timeline events
        timeline_events = [
            {
                "event_type": event.event_type.value if hasattr(event.event_type, 'value') else str(event.event_type),
                "date": event.date,
                "description": event.description,
                "evidence": event.evidence,
                "document_section": event.document_section,
            }
            for event in analysis.timeline
        ]
        
        # Format responsibility evaluation
        responsibility = None
        if analysis.responsibility_evaluation:
            resp = analysis.responsibility_evaluation
            responsibility = {
                "is_covered": resp.is_covered,
                "confidence": resp.confidence,
                "policy_id": resp.policy_id,
                "policy_name": resp.policy_name,
                "reason": resp.reason,
                "exceptions": resp.exceptions,
                "supporting_clauses": resp.supporting_clauses,
            }
        
        # Format PDF references
        pdf_references = [
            {
                "section_title": ref.section_title,
                "page_number": ref.page_number,
                "page_offset": ref.page_offset,
                "indicator_text": ref.indicator_text,
                "context": ref.context,
            }
            for ref in analysis.policy_links
        ]
        
        # Format data quality scores
        data_quality = {k: float(v) for k, v in analysis.extracted_data_quality.items()} if analysis.extracted_data_quality else {}
        
        # Extract dossier identification information
        customer_name = _extract_field_value(extracted_fields, "AssuréNom")
        claim_date = _extract_field_value(extracted_fields, "DateSinistre")
        claim_type = _extract_field_value(extracted_fields, "NatureSinistre")
        policy_number = _extract_field_value(extracted_fields, "NumeroPolice")
        location = _extract_field_value(extracted_fields, "LieuSinistre")
        
        dossier_info = {
            "claim_id": claim_id,
            "customer_name": customer_name,
            "claim_date": claim_date,
            "claim_type": claim_type or "Habitation",
            "policy_number": policy_number,
            "location": location,
        }
        
        # Organize fields into proper categories with French labels
        organized_fields = _organize_fields_by_category(extracted_fields)
        
        # Image analysis using Mistral (placeholder for future multimodal integration)
        image_analysis = None
        if app_md.documents:
            image_files = [d for d in app_md.documents if d.get("doc_type") == "damage_photo"]
            if image_files:
                image_analysis = {
                    "image_count": len(image_files),
                    "images": [
                        {
                            "filename": f.get("filename", f"unknown_{i}"),
                            "description": "Photos de dommages - à analyser avec Mistral",
                            "detected_damage": "En attente d'analyse Mistral vision",
                            "validation_status": "pending",
                            "matches_description": None,
                            "notes": f"Lien Mistral: Validation des photos vs description écrite ({claim_type})"
                        }
                        for i, f in enumerate(image_files)
                    ],
                    "overall_assessment": f"Nombre de photos: {len(image_files)} - À valider via Mistral vision API",
                    "validation_against_description": f"À comparer avec: {claim_type or 'description du sinistre'}"
                }
        
        # Return formatted response
        return {
            "information_dossier": organized_fields.get("information_dossier", {}),
            "dommages_constates": organized_fields.get("dommages_constates", {}),
            "dossier_info": dossier_info,
            "claim_id": claim_id,
            "alert_signals": alert_signals,
            "timeline": timeline_events,
            "responsibility_evaluation": responsibility,
            "analyse_images": image_analysis,
            "policy_links": pdf_references,
            "data_quality": data_quality,
            "analysis_timestamp": datetime.now(UTC).isoformat(),
        }
    
    except Exception as e:
        logger.error(f"Habitation claim analysis failed for {claim_id}: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Analysis failed: {str(e)}"
        )


# ============================================================================
# Fraud Detection Endpoint — 2-model pipeline (vision + reasoning)
# ============================================================================

def _vehicle_observations(damage: Any, language: str) -> list[str]:
    """Keep vision's separate accounts, not inferred insurance roles."""
    from ..agents.tools import zone_text

    if not isinstance(damage, dict):
        return []
    others = damage.get("other_vehicles")
    if not isinstance(others, list) or not others:
        return []
    observations = []
    for vehicle in [damage, *others]:
        if not isinstance(vehicle, dict):
            continue
        zones = vehicle.get("zones") if isinstance(vehicle.get("zones"), list) else []
        texts = [
            vehicle.get("subject"),
            ", ".join(text for text in (zone_text(zone, language) for zone in zones) if text),
            vehicle.get("summary"),
        ]
        text = " — ".join(
            value.strip() for value in texts if isinstance(value, str) and value.strip()
        )
        if text:
            observations.append(text)
    return observations


class ImageFraudResult(BaseModel):
    """Result for a single image authenticity analysis."""
    filename: str
    authenticity_score: float = 0.0
    is_likely_authentic: bool = True
    manipulation_indicators: List[dict] = []
    vehicle_observations: list[str] = Field(default_factory=list)
    filename_concordance: Optional[dict] = None
    # C2PA Content Credentials of the photo (see app/provenance.py)
    provenance: Optional[dict] = None
    error: Optional[str] = None


class StatementComparisonRequest(BaseModel, extra="forbid"):
    other_claim_id: str = Field(min_length=1, max_length=128)
    language: str = "en"


@router.post("/{claim_id}/compare-statements", response_model=StatementComparison)
def compare_claim_statements(
    claim_id: str, request: StatementComparisonRequest, response: Response
) -> StatementComparison:
    """Compare two explicitly selected motor cases. Never save cross-customer evidence."""
    from ..languages import UnsupportedLanguageError, require_language
    from ..openai_client import OpenAIClientError

    response.headers["Cache-Control"] = "private, no-store"
    try:
        language = require_language(request.language)
    except UnsupportedLanguageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    settings = load_settings()
    if claim_id == request.other_claim_id:
        raise HTTPException(status_code=409, detail={"code": "same_claim"})
    claims = []
    for key in (claim_id, request.other_claim_id):
        if len(key) > 128 or not all(c.isalnum() or c in "-_" for c in key):
            raise HTTPException(status_code=400, detail="Invalid case identifier")
        claim = load_application(settings.app.storage_root, key)
        if not claim or claim.id != key or claim.persona != "automotive_claims":
            raise HTTPException(status_code=404, detail={"code": "claim_not_found"})
        claims.append(claim)
    first, second = claims
    left, right = written_statement(first), written_statement(second)
    if not left or not right:
        raise HTTPException(status_code=409, detail={"code": "statement_required"})
    if same_claim(first, second) or left.split() == right.split():
        raise HTTPException(status_code=409, detail={"code": "same_claim"})

    try:
        return compare_statements(settings.openai, left, right, language)
    except OpenAIClientError as exc:
        logger.warning("Motor statement comparison unavailable")
        raise HTTPException(status_code=503, detail={"code": "comparison_unavailable"}) from exc
    except ValueError as exc:
        logger.warning("Invalid motor statement comparison: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail={"code": "unverified_comparison"}) from exc


class DeclarationVerification(BaseModel):
    """Result of declaration vs photo cross-check."""
    overall_consistent: bool | None = None
    consistency_score: float | None = None
    clarification_questions: list[str] = Field(default_factory=list)
    discrepancies: List[dict] = []
    visual_observations: Any = []


class FraudOverallAssessment(BaseModel):
    """Overall fraud risk assessment."""
    overall_fraud_risk: str = "LOW"  # LOW, MODERATE, HIGH
    risk_score: float = 0.0
    siu_referral_recommended: bool = False
    siu_referral_reason: Optional[str] = None
    attention_items: List[dict] = []
    fraud_indicators: List[dict] = []
    dossier_concordance: Optional[dict] = None
    summary: str = ""


class FraudAnalysisResponse(BaseModel):
    """Full fraud analysis response."""
    application_id: str
    image_analyses: List[ImageFraudResult] = []
    declaration_verification: Optional[DeclarationVerification] = None
    overall_assessment: Optional[FraudOverallAssessment] = None
    web_intelligence: Optional[dict] = None
    analysis_timestamp: str = ""
    # Language the prose was generated in (localized projections translate from it)
    language: Optional[str] = None
    # Claim files and content the analysis ran on (storage.fraud_source_revision)
    source_revision: Optional[str] = None


@router.get("/{claim_id}/fraud-analysis", response_model=FraudAnalysisResponse)
async def get_fraud_analysis(
    claim_id: str,
    language: str = Query("en", description="Language of synthesized labels: en, fr, or de"),
) -> FraudAnalysisResponse:
    """Get previously saved fraud analysis results for a claim."""
    from ..storage import load_application
    from ..agents.tools import _reconcile_fraud_assessment
    from ..languages import UnsupportedLanguageError, require_language

    try:
        locale = require_language(language)
    except UnsupportedLanguageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    settings = load_settings()
    claim_id = _canonical_claim_id(claim_id)
    app_md = load_application(settings.app.storage_root, claim_id)
    if not app_md or not app_md.fraud_analysis:
        raise HTTPException(status_code=404, detail="No fraud analysis found for this claim.")
    # Heal cached results saved before deterministic reconciliation existed so the
    # UI never shows an incoherent verdict (red dot / "Authentique") or a 0% score.
    healed = _reconcile_fraud_assessment(app_md.fraud_analysis, locale)
    return FraudAnalysisResponse(**healed)


@router.post("/{claim_id}/fraud-analysis", response_model=FraudAnalysisResponse)
async def run_fraud_analysis(
    claim_id: str,
    filename: Optional[str] = Query(None, description="Specific image to analyze"),
    declaration_text: Optional[str] = Query(
        None, description="Alternative statement for a comparison only; does not replace the saved report"
    ),
    reasoning_effort: Optional[str] = Query("medium", description="Reasoning effort: low, medium, high"),
    language: str = Query("en", description="Generated-content language: en, fr, or de"),
) -> FraudAnalysisResponse:
    """
    Run fraud analysis on claim images (parallel orchestrator pipeline).

    Branch A (vision model): Image description and manipulation detection.
    Branch B (context): App summary, customer history, policy search, Fabric stats.
    Merge (reasoning model): Cross-reference all branches for fraud assessment.
    """
    from ..languages import UnsupportedLanguageError, require_language

    settings = load_settings()
    claim_id = _canonical_claim_id(claim_id)
    try:
        locale = require_language(language)
    except UnsupportedLanguageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not settings.fraud_detection.enabled:
        raise HTTPException(
            status_code=503,
            detail="Fraud detection is not enabled on this instance.",
        )

    # Validate reasoning_effort
    effort = reasoning_effort if reasoning_effort in ("low", "medium", "high") else "medium"

    try:
        # Off the event loop: the analysis takes 30-90 s and would freeze every other request.
        return await asyncio.to_thread(
            run_and_save_fraud_analysis,
            settings,
            claim_id,
            filename=filename or "",
            declaration_text=declaration_text or "",
            reasoning_effort=effort,
            language=locale,
        )
    except Exception as exc:
        logger.error("Fraud analysis failed for %s: %s", claim_id, exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Fraud analysis failed: {exc}")


def run_and_save_fraud_analysis(
    settings: Any,
    claim_id: str,
    *,
    filename: str = "",
    declaration_text: str = "",
    reasoning_effort: str = "medium",
    language: str = "en",
) -> FraudAnalysisResponse:
    """Run the fraud pipeline on a claim and store the result the fraud panel shows.

    An explicit alternative statement is a comparison, not evidence to persist on the claim.
    Shared by the fraud endpoint and the agent workflows. Blocking (30-90 s): call it from
    a worker thread, with a supported ``language``. Pipeline errors propagate.
    """
    from ..agents.tools import analyze_image_fraud
    from ..languages import localized_message
    from ..storage import fraud_source_revision, load_application, save_application_metadata

    locale = language
    declaration_text = declaration_text.strip()
    # The analysis is current for the files and content it started from.
    before = load_application(settings.app.storage_root, claim_id)
    revision = fraud_source_revision(before, declaration_text=declaration_text) if before else None
    raw_result = analyze_image_fraud(
        application_id=claim_id,
        filename=filename,
        declaration_text=declaration_text,
        reasoning_effort=reasoning_effort,
        language=locale,
    )

    # Parse the JSON result from the tool
    try:
        result = json.loads(raw_result)
    except json.JSONDecodeError:
        return FraudAnalysisResponse(
            application_id=claim_id,
            overall_assessment=FraudOverallAssessment(
                summary=raw_result,
            ),
            analysis_timestamp=datetime.now(UTC).isoformat(),
            language=locale,
        )

    # Build typed response
    images = []
    for img in result.get("image_analyses", []):
        # Sanitize error field — extract meaningful category from raw exceptions
        raw_error = img.get("error")
        if raw_error and isinstance(raw_error, str):
            lower_err = raw_error.lower()
            # Classify known error types into user-friendly messages
            if "content_filter" in lower_err or "contentfilter" in lower_err or "responsibleai" in lower_err:
                raw_error = localized_message("fraud_image_content_filter", locale)
            elif "404" in lower_err or "not_found" in lower_err or "deploymentnotfound" in lower_err:
                raw_error = localized_message("fraud_image_deployment_missing", locale)
            elif "429" in lower_err or "rate_limit" in lower_err or "ratelimit" in lower_err or "throttl" in lower_err:
                raw_error = localized_message("fraud_image_rate_limited", locale)
            elif "timeout" in lower_err or "timed out" in lower_err:
                raw_error = localized_message("fraud_image_timeout", locale)
            elif "401" in lower_err or "unauthorized" in lower_err or "authentication" in lower_err:
                raw_error = localized_message("fraud_image_auth_error", locale)
            else:
                stripped = raw_error.strip()
                if (stripped.startswith("'") or stripped.startswith('"')
                        or "\n" in stripped[:30] or stripped.startswith("{")):
                    # Log the actual error for debugging, show generic message
                    logger.warning("Image analysis raw error for %s: %s", img.get("filename", "?"), raw_error[:200])
                    raw_error = localized_message("fraud_image_analysis_error", locale)
        # If parse_error flag is set but no explicit error, set generic error
        if not raw_error and img.get("parse_error"):
            raw_error = localized_message("fraud_image_unstructured", locale)

        # Extract authenticity_score robustly (could be float or str)
        score_raw = img.get("authenticity_score", 0.0)
        try:
            score = float(score_raw) if score_raw is not None else 0.0
        except (ValueError, TypeError):
            score = 0.0

        images.append(ImageFraudResult(
            filename=img.get("filename", "unknown"),
            authenticity_score=score,
            is_likely_authentic=img.get("is_likely_authentic", True),
            manipulation_indicators=img.get("manipulation_indicators", []),
            vehicle_observations=_vehicle_observations(img.get("visible_damage"), locale),
            filename_concordance=img.get("filename_concordance"),
            provenance=img.get("provenance"),
            error=raw_error,
        ))

    decl = result.get("declaration_verification", {})
    declaration = None
    if decl and not decl.get("parse_error"):
        decl_match = decl.get("declaration_match", decl)
        declaration = DeclarationVerification(
            overall_consistent=decl_match.get("overall_consistent"),
            consistency_score=decl_match.get("consistency_score"),
            clarification_questions=decl_match.get("clarification_questions") or [],
            discrepancies=decl_match.get("discrepancies", []),
            visual_observations=decl.get("visual_observations", []),
        )

    overall_data = result.get("overall_assessment", {})
    overall = FraudOverallAssessment(
        overall_fraud_risk=overall_data.get("overall_fraud_risk", "LOW"),
        risk_score=overall_data.get("risk_score", 0.0),
        siu_referral_recommended=overall_data.get("siu_referral_recommended", False),
        siu_referral_reason=overall_data.get("siu_referral_reason"),
        attention_items=overall_data.get("attention_items", []),
        fraud_indicators=overall_data.get("fraud_indicators", []),
        dossier_concordance=overall_data.get("dossier_concordance"),
        summary=overall_data.get("summary", ""),
    ) if overall_data else None

    response = FraudAnalysisResponse(
        application_id=claim_id,
        image_analyses=images,
        declaration_verification=declaration,
        overall_assessment=overall,
        web_intelligence=result.get("web_intelligence"),
        analysis_timestamp=datetime.now(UTC).isoformat(),
        language=locale,
        source_revision=revision,
    )

    if declaration_text:
        return response

    # Persist results to application metadata so they survive page reloads
    try:
        app_md = load_application(settings.app.storage_root, claim_id)
        if app_md:
            app_md.fraud_analysis = response.model_dump()
            # Regenerate context labels + tasks with fraud data
            from ..processing import generate_context_labels, generate_context_tasks
            app_md.context_labels = generate_context_labels(app_md)
            app_md.context_tasks = generate_context_tasks(app_md)
            save_application_metadata(settings.app.storage_root, app_md)
    except Exception as exc:
        logger.warning("Failed to persist fraud analysis for %s: %s", claim_id, exc)

    return response
