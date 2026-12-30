"""Render the motor scenarios as workbench records, not as observed photo results."""

from __future__ import annotations

from typing import Any

from .motor import MotorClaim, euros, french_date

_CONTENT_TYPES = {"jpg": "image/jpeg", "pdf": "application/pdf", "zip": "application/zip"}
_DECISIONS = {
    "completed": "approve",
    "under_investigation": "investigate",
    "pending": "pending_approval",
    "error": "retry",
}


def _file(app_id: str, filename: str) -> dict[str, str]:
    content_type = _CONTENT_TYPES[filename.rsplit(".", 1)[-1]]
    return {
        "filename": filename,
        "path": f"applications/{app_id}/{filename}",
        "content_type": content_type,
        "media_type": "image" if content_type.startswith("image/") else "document",
    }


def _fields(case: MotorClaim, extra_fields: dict[str, tuple[str, str]] | None) -> dict[str, Any]:
    fields = {}

    def add(key: str, value: str | int, filename: str | None = None) -> None:
        fields[key] = {
            "field_name": key.split(":")[-1],
            "value": value,
            "source": "demo_seed",
            **({"source_file": filename} if filename else {}),
        }

    vehicle = case.vehicle
    document = case.files[0]
    contract_doc = "rapport_expert.pdf" if document == "depot_plainte.pdf" else document
    prefix = "constat:" if document == "constat_amiable.pdf" else ""
    add(prefix + "NomAssure", case.customer.name, document)
    add("PolicyNumber", case.policy.number, contract_doc)
    add(prefix + "NumeroSinistre", case.number, contract_doc)
    add(prefix + "DateSinistre", french_date(case.loss), document)
    add(prefix + "Immatriculation", vehicle.plate, document)
    add("VehicleMake", vehicle.make, document)
    add("VehicleModel", vehicle.model, document)
    add("VehicleYear", vehicle.year, document)
    add("VehicleType", vehicle.kind)
    add("ClaimCountry", "FR")
    add("DateDeclaration", french_date(case.declaration))
    if case.estimate_received:
        add("EstimateReceivedDate", french_date(case.estimate_received), case.amount_file)
    add("FranchiseApplicable", case.deductible)
    if case.closed:
        add("DateCloture", french_date(case.closed))
    if case.amount is not None:
        # The summary table tracks the claimed amount, not the estimator's reference price.
        add("MontantEstime", case.amount)
        key = {
            "facture_carglass.pdf": "RepairInvoiceTotal",
            "rapport_expert.pdf": "ExpertEstimateTotal",
        }.get(case.amount_file, "EstimateTotal")
        add(key, case.amount, case.amount_file)
    for key, (value, source) in (extra_fields or {}).items():
        add(key, value, source)
    return fields


def _analysis(section: str, name: str, summary: str, **values: Any) -> dict:
    return {
        name: {
            "section": section,
            "subsection": name,
            "raw": summary,
            "parsed": {"summary": summary, **values},
        }
    }


def _document_analysis(case: MotorClaim) -> dict:
    description = " ".join(area.description for area in case.areas)
    summary = f"{case.vehicle.label}. {case.summary} {description}"
    if case.vehicle.kind in {"motorcycle", "scooter"}:
        summary += " Dossier fictif sur déclaration et devis, sans photographie."
    severity = max(
        (area.severity for area in case.areas), key=("minor", "moderate", "severe").index
    )
    outputs = {
        "damage_assessment": _analysis(
            "damage_assessment", "visual_damage_analysis", summary, overall_severity=severity
        ),
    }
    if case.liability in {"assure", "tiers"}:
        insured = case.liability == "assure"
        finding = "Responsabilité de l’assuré : 100 %." if insured else "Tiers responsable à 100 %."
        outputs["liability_assessment"] = _analysis(
            "liability_assessment",
            "fault_determination",
            finding,
            fault_determination=finding,
            fault_percentage=100 if insured else 0,
        )
    if case.paid is not None:
        outputs["payout_recommendation"] = _analysis(
            "payout_recommendation",
            "settlement_analysis",
            f"Indemnité réglée : {euros(case.paid)}.",
            deductible=case.deductible,
            recommended_amount=case.paid,
            final_approval=True,
        )
    if case.warnings:
        outputs["fraud_detection"] = _analysis(
            "fraud_detection",
            "red_flag_analysis",
            "Expertise complémentaire requise, sans conclusion de fraude.",
            red_flags=list(case.warnings),
        )
    return outputs


def motor_application(
    case: MotorClaim,
    outputs: dict | None = None,
    extra_fields: dict[str, tuple[str, str]] | None = None,
) -> dict[str, Any]:
    app = {
        "id": case.app_id,
        "created_at": case.created_at,
        "external_reference": case.customer.id,
        "status": case.status,
        "persona": "automotive_claims",
        "files": [_file(case.app_id, name) for name in case.files],
        "extraction_provenance": {"extraction_backend": "demo_seed", "synthetic": True},
        "risk_analysis": {
            "risk_level": case.risk,
            "decision": _DECISIONS[case.status],
            "fraud_indicators": list(case.warnings),
        },
    }
    if case.status == "error":
        return {
            **app,
            "llm_outputs": {},
            "extracted_fields": {},
            "processing_error": "Document numérisé illisible. Veuillez rescanner en 300 DPI.",
        }
    outputs = outputs or _document_analysis(case)
    parsed = outputs["damage_assessment"]["visual_damage_analysis"]["parsed"]
    parsed["total_damage_estimate"] = case.amount
    parsed["damage_areas"] = [
        {
            "location": area.location,
            "parts": list(area.parts),
            "severity": area.severity,
            "damage_types": list(area.damage_types),
            "description": area.description,
            "source": "demo_seed",
        }
        for area in case.areas
    ]
    return {**app, "extracted_fields": _fields(case, extra_fields), "llm_outputs": outputs}
