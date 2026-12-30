#!/usr/bin/env python3
"""
Seed Customer 360 data.

Creates the legacy multi-product profiles and the French motor customers with
journey events and application metadata for the persona workbench views.

Uses save_application_metadata() which delegates to the configured storage
provider (local filesystem or Azure Blob Storage).

Usage:
    python scripts/seed_customer360.py [--storage-root data]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.customer360 import (
    CustomerJourneyEvent,
    CustomerProfile,
    RiskCorrelation,
    load_customer_journey,
    load_customer_profile,
    load_customer_risk_correlations,
    save_customer_journey,
    save_customer_profile,
    save_customer_risk_correlations,
)
from app.storage import (
    ApplicationMetadata,
    StoredFile,
    save_application_file,
    save_application_metadata,
    get_application_dir,
)

# Rich seed data modules
from scripts.seed_data.underwriting import get_underwriting_apps
from scripts.seed_data.claims import get_claims_apps
from scripts.seed_data.mortgage import get_mortgage_apps
from scripts.seed_data.motor import MOTOR_BY_ID, MOTOR_CLAIMS, MotorClaim, euros, french_date


# =============================================================================
# Application seeding (provider-abstracted)
# =============================================================================

SEED_APP_IDS = [
    # Underwriting (3)
    "app-sc-uw-001", "app-mw-uw-001", "app-pp-uw-001",
    # Mortgage (8)
    "app-sc-mtg-001", "app-mw-mtg-001", "app-pp-mtg-001", "app-mtg-004", "app-mtg-005",
    "app-mtg-006", "app-mtg-007", "app-mtg-008",
    *MOTOR_BY_ID,
    # Health claims (8)
    "app-mw-hc-001", "app-hc-002", "app-hc-003", "app-hc-004", "app-hc-005",
    "app-hc-006", "app-hc-007", "app-hc-008",
    # Habitation claims (7)
    "app-house-hab-001",
    "app-hab-002", "app-hab-003", "app-hab-004", "app-hab-005", "app-hab-006", "app-hab-007",
]

def _clean_old_seed_apps(storage_root: str) -> None:
    """Remove previously seeded applications to allow clean re-seeding."""
    for app_id in SEED_APP_IDS:
        app_dir = Path(storage_root) / "applications" / app_id
        if app_dir.exists():
            shutil.rmtree(app_dir)


DEMO_FILES_ROOT = Path(__file__).resolve().parent.parent
DEMO_FILES_MANIFEST = DEMO_FILES_ROOT / "assets" / "demo-prevaiq" / "seeded" / "manifest.json"


def _resolve_demo_files(apps: list[dict]) -> dict[tuple[str, str], Path]:
    """Map every files[] entry of the seeded cases to its repo asset (see the manifest)."""
    manifest = json.loads(DEMO_FILES_MANIFEST.read_text(encoding="utf-8"))
    paths = {(e["app_id"], e["filename"]): DEMO_FILES_ROOT / e["path"] for e in manifest["files"]}
    assets, missing = {}, []
    for app_dict in apps:
        for stored in app_dict.get("files", []):
            key = (app_dict["id"], stored["filename"])
            if key in paths and paths[key].is_file():
                assets[key] = paths[key]
            else:
                missing.append(f"{key[0]}/{key[1]}")
    if missing:
        raise FileNotFoundError(
            f"{len(missing)} demo file(s) referenced by the seeded cases are missing "
            f"(manifest: {DEMO_FILES_MANIFEST.relative_to(DEMO_FILES_ROOT).as_posix()}): "
            f"{', '.join(missing)}. Run scripts/generate_seeded_demo_files.py "
            "(--photos for the photos)."
        )
    return assets


def _save_app_from_dict(
    storage_root: str, app_dict: dict, demo_files: dict[tuple[str, str], Path]
) -> None:
    """Create an ApplicationMetadata from a dict, save its files and metadata via provider."""
    get_application_dir(storage_root, app_dict["id"])
    files = []
    for stored in app_dict.get("files", []):
        content = demo_files[(app_dict["id"], stored["filename"])].read_bytes()
        path = save_application_file(storage_root, app_dict["id"], stored["filename"], content)
        # Point the metadata where the content now lives (the seed keeps a legacy path).
        files.append(StoredFile(**{**stored, "path": path}))
    metadata = ApplicationMetadata(
        id=app_dict["id"],
        created_at=app_dict["created_at"],
        external_reference=app_dict.get("external_reference"),
        status=app_dict.get("status", "completed"),
        files=files,
        persona=app_dict.get("persona"),
        llm_outputs=app_dict.get("llm_outputs"),
        extracted_fields=app_dict.get("extracted_fields"),
        confidence_summary=app_dict.get("confidence_summary"),
        risk_analysis=app_dict.get("risk_analysis"),
        extraction_provenance=app_dict.get("extraction_provenance"),
        processing_error=app_dict.get("processing_error"),
    )
    save_application_metadata(storage_root, metadata)


def seed_applications(storage_root: str) -> int:
    """Seed all rich application data. Returns count of apps created."""
    all_apps = get_underwriting_apps() + get_claims_apps() + get_mortgage_apps()
    demo_files = _resolve_demo_files(all_apps)  # fail before touching storage
    for case in MOTOR_CLAIMS:
        owner = case.customer
        previous = load_customer_profile(storage_root, owner.id)
        if previous and previous.name != owner.name:
            raise ValueError(f"Conflicting demo customer: {owner.id}")
    _clean_old_seed_apps(storage_root)
    for app_dict in all_apps:
        _save_app_from_dict(storage_root, app_dict, demo_files)
    seed_motor_customers(storage_root)
    return len(all_apps)


def _upload_customers_to_blob(storage_root: str, settings) -> None:
    """Upload customer profile/journey/risk JSON files to Azure Blob Storage."""
    from azure.storage.blob import BlobServiceClient

    blob_service = BlobServiceClient(
        account_url=f"https://{settings.azure_account_name}.blob.core.windows.net",
        credential=settings.azure_account_key,
    )
    container = blob_service.get_container_client(settings.azure_container_name)

    customers_dir = Path(storage_root) / "customers"
    if not customers_dir.exists():
        print("  No local customer data to upload")
        return

    count = 0
    for json_file in customers_dir.rglob("*.json"):
        blob_name = "customers/" + json_file.relative_to(customers_dir).as_posix()
        container.upload_blob(blob_name, json_file.read_bytes(), overwrite=True)
        count += 1
    print(f"  ✓ Uploaded {count} customer data files to blob")


# =============================================================================
# Customer profile & journey seeding
# =============================================================================


def motor_journey(case: MotorClaim) -> list[CustomerJourneyEvent]:
    """Keep a submitted amount distinct from approval, payment and any later recovery."""
    identity = {
        "vehicle": case.vehicle.label,
        "policy_number": case.policy.number,
        "claim_number": case.number,
        "loss_date": french_date(case.loss),
    }
    amount = {"repair_estimate": euros(case.amount)} if case.amount is not None else {}
    status = {
        "error": "error",
        "under_investigation": "investigating",
        "pending": "pending",
        "completed": "in_progress",
    }[case.status]

    def event(day: str, kind: str, title: str, summary: str, metrics: dict) -> CustomerJourneyEvent:
        return CustomerJourneyEvent(
            date=day,
            persona="automotive_claims",
            application_id=case.app_id,
            event_type=kind,
            title=f"{title} — {case.vehicle.label}",
            summary=summary,
            status="closed" if kind == "claim_resolved" else status,
            risk_level=case.risk,
            key_metrics={**identity, **metrics},
        )

    events = [
        event(
            case.declaration,
            "claim_filed",
            "Déclaration de sinistre",
            case.summary,
            {} if case.estimate_received else amount,
        )
    ]
    if case.estimate_received:
        events.append(
            event(
                case.estimate_received,
                "estimate_received",
                "Chiffrage reçu",
                f"Coût des réparations : {amount['repair_estimate']} TTC. "
                + " ".join(case.warnings),
                amount,
            )
        )
    if case.closed and case.paid is not None:
        events.append(
            event(
                case.closed,
                "claim_resolved",
                "Sinistre réglé",
                f"Indemnité versée : {euros(case.paid)}.",
                {**amount, "payout": euros(case.paid)},
            )
        )
    return events


def seed_motor_customers(storage_root: str) -> None:
    """Bootstrap also calls seed_applications directly, without running this script's main."""
    for case in MOTOR_CLAIMS:
        owner = case.customer
        profile = CustomerProfile(
            id=owner.id,
            name=owner.name,
            date_of_birth=owner.born,
            email=owner.email,
            phone=owner.phone,
            address=owner.address,
            customer_since=owner.since,
            risk_tier="high" if case.risk == "high" else "low",
            tags=list(owner.tags),
            notes="Dossier fictif de démonstration.",
        )
        retained = [
            event
            for event in load_customer_journey(storage_root, owner.id)
            if event.application_id != case.app_id
        ]
        save_customer_profile(storage_root, profile)
        save_customer_journey(storage_root, owner.id, retained + motor_journey(case))

    # The old CLI attached the French dossiers to two unrelated Canadian journeys.
    for customer_id, app_id in (
        ("CUST-SC-001", "app-sc-auto-001"),
        ("CUST-PP-003", "app-pp-auto-001"),
    ):
        events = load_customer_journey(storage_root, customer_id)
        retained = [event for event in events if event.application_id != app_id]
        if len(retained) == len(events):
            continue
        save_customer_journey(storage_root, customer_id, retained)
        stale = {
            "Consistent Low-Risk Profile",
            "Multi-Product Risk Accumulation",
            "Financial Stress Indicators",
        }
        correlations = load_customer_risk_correlations(storage_root, customer_id)
        save_customer_risk_correlations(
            storage_root,
            customer_id,
            [
                c
                for c in correlations
                if c.title not in stale or "automotive_claims" not in c.personas_involved
            ],
        )


# (keeping _create_application for backward compat but it's no longer the
#  primary path — rich data comes from seed_data modules)

def _create_application(
    storage_root: str,
    app_id: str,
    persona: str,
    customer_id: str,
    customer_name: str,
    created_at: str,
    status: str,
    summary_title: str,
    summary_text: str,
    risk_assessment: str = "Standard",
) -> None:
    """Create a real ApplicationMetadata entry so it appears in persona workbenches."""
    # Ensure app directory exists
    get_application_dir(storage_root, app_id)

    metadata = ApplicationMetadata(
        id=app_id,
        created_at=created_at + "T12:00:00Z",
        external_reference=customer_id,
        status=status,
        files=[],
        persona=persona,
        llm_outputs={
            "application_summary": {
                "customer_profile": {
                    "section": "application_summary",
                    "subsection": "customer_profile",
                    "raw": summary_text,
                    "parsed": {
                        "summary": summary_title,
                        "risk_assessment": risk_assessment,
                    },
                }
            }
        },
    )
    save_application_metadata(storage_root, metadata)


def create_sarah_chen(storage_root: str) -> None:
    """Sarah Chen — Low risk, loyal multi-product customer."""
    customer_id = "CUST-SC-001"

    profile = CustomerProfile(
        id=customer_id,
        name="Sarah Chen",
        date_of_birth="1988-03-15",
        email="sarah.chen@email.com",
        phone="(416) 555-0142",
        address="42 Maple Grove Ave, Toronto, ON M4C 1L8",
        customer_since="2019-06-01",
        risk_tier="low",
        tags=["long-term", "multi-product", "preferred"],
        notes="Excellent customer history across all product lines. Consistent low-risk profile with strong financial standing.",
    )

    events = [
        CustomerJourneyEvent(
            date="2019-06-15",
            persona="underwriting",
            application_id="app-sc-uw-001",
            event_type="application_submitted",
            title="Life Insurance Application Submitted",
            summary="Term life insurance application — $500K coverage, 20-year term.",
            status="completed",
            risk_level="low",
            key_metrics={
                "coverage_amount": "$500,000",
                "term": "20 years",
                "product": "Term Life",
            },
        ),
        CustomerJourneyEvent(
            date="2019-07-02",
            persona="underwriting",
            application_id="app-sc-uw-001",
            event_type="underwriting_complete",
            title="Life Insurance — Approved at Standard Rates",
            summary="Healthy 31-year-old female, non-smoker, BMI 22.1. No significant medical history. All lab results within normal ranges. Clean family history. Approved at standard rates.",
            status="approved",
            risk_level="low",
            key_metrics={
                "risk_class": "Standard Plus",
                "decision": "Approved",
                "bmi": "22.1",
                "smoker": "No",
                "monthly_premium": "$42.50",
            },
        ),
        CustomerJourneyEvent(
            date="2021-09-10",
            persona="mortgage_underwriting",
            application_id="app-sc-mtg-001",
            event_type="application_submitted",
            title="Mortgage Application Submitted",
            summary="Conventional mortgage application for primary residence purchase in Toronto.",
            status="completed",
            risk_level="low",
            key_metrics={
                "property_value": "$650,000",
                "mortgage_amount": "$520,000",
                "ltv": "80%",
                "property_type": "Detached House",
            },
        ),
        CustomerJourneyEvent(
            date="2021-10-05",
            persona="mortgage_underwriting",
            application_id="app-sc-mtg-001",
            event_type="underwriting_complete",
            title="Mortgage — Approved (Conventional)",
            summary="Dual income household ($185K combined). Strong credit score (780). GDS 28%, TDS 35% — well within limits. 20% down payment. Approved with no conditions.",
            status="approved",
            risk_level="low",
            key_metrics={
                "gds_ratio": "28%",
                "tds_ratio": "35%",
                "credit_score": "780",
                "combined_income": "$185,000",
                "ltv": "80%",
                "decision": "Approved",
                "amortization": "25 years",
                "rate": "3.49% fixed",
            },
        ),
    ]

    correlations = [
        RiskCorrelation(
            severity="info",
            title="Consistent Low-Risk Profile",
            description="Life insurance approved at standard-plus rates, mortgage well within OSFI B-20 limits.",
            personas_involved=["underwriting", "mortgage_underwriting"],
        ),
    ]

    save_customer_profile(storage_root, profile)
    save_customer_journey(storage_root, customer_id, events)
    save_customer_risk_correlations(storage_root, customer_id, correlations)
    print(f"  ✓ Created {profile.name} ({customer_id}) — 2 products, 4 events")


def create_marcus_williams(storage_root: str) -> None:
    """Marcus Williams — Medium risk, health concerns across products."""
    customer_id = "CUST-MW-002"

    profile = CustomerProfile(
        id=customer_id,
        name="Marcus Williams",
        date_of_birth="1981-08-22",
        email="m.williams@email.com",
        phone="(905) 555-0287",
        address="118 Oakridge Blvd, Mississauga, ON L5B 3J7",
        customer_since="2021-02-15",
        risk_tier="medium",
        tags=["multi-product", "health-watch", "conditional"],
        notes="Health concerns create cross-product risk correlation. Cardiac history relevant to both life insurance underwriting and health claims.",
    )

    events = [
        CustomerJourneyEvent(
            date="2021-02-20",
            persona="underwriting",
            application_id="app-mw-uw-001",
            event_type="application_submitted",
            title="Life Insurance Application Submitted",
            summary="Whole life insurance application — $750K coverage.",
            status="completed",
            risk_level="medium",
            key_metrics={
                "coverage_amount": "$750,000",
                "product": "Whole Life",
            },
        ),
        CustomerJourneyEvent(
            date="2021-03-15",
            persona="underwriting",
            application_id="app-mw-uw-001",
            event_type="underwriting_complete",
            title="Life Insurance — Referred for Medical Review",
            summary="45-year-old male, elevated BMI (29.1), controlled hypertension on lisinopril. Family history of cardiac disease (father — MI at 58). Borderline lipid panel: total cholesterol 5.8 mmol/L, LDL 3.9 mmol/L. Referred for senior underwriter review and additional cardiac workup.",
            status="referred",
            risk_level="medium",
            key_metrics={
                "risk_class": "Substandard — Pending Review",
                "decision": "Referred",
                "bmi": "29.1",
                "smoker": "No",
                "blood_pressure": "138/88",
                "cholesterol": "5.8 mmol/L",
                "medications": "Lisinopril 10mg",
                "family_history": "Father — MI at 58",
            },
        ),
        CustomerJourneyEvent(
            date="2023-06-05",
            persona="life_health_claims",
            application_id="app-mw-hc-001",
            event_type="claim_filed",
            title="Health Claim Filed — Cardiac Evaluation",
            summary="Claim submitted for cardiac stress test, echocardiogram, and specialist consultations following chest discomfort episodes.",
            status="completed",
            risk_level="medium",
            key_metrics={
                "claim_type": "Medical — Cardiac Evaluation",
                "provider": "Trillium Health Partners",
                "total_claimed": "$4,800",
            },
        ),
        CustomerJourneyEvent(
            date="2023-07-12",
            persona="life_health_claims",
            application_id="app-mw-hc-001",
            event_type="claim_resolved",
            title="Health Claim — Approved",
            summary="Claim approved after eligibility verification. Cardiac stress test showed no ischemia. Echo revealed mild LVH consistent with hypertension. Cardiologist recommended ongoing monitoring and medication adjustment. All services covered under plan benefits.",
            status="approved",
            risk_level="medium",
            key_metrics={
                "payout": "$4,800",
                "eligibility": "Verified",
                "decision": "Approved",
                "diagnosis": "Mild LVH, controlled hypertension",
                "follow_up": "6-month cardiology review",
            },
        ),
        CustomerJourneyEvent(
            date="2024-03-20",
            persona="mortgage_underwriting",
            application_id="app-mw-mtg-001",
            event_type="application_submitted",
            title="Mortgage Application Submitted",
            summary="Insured mortgage application for townhouse purchase in Mississauga.",
            status="completed",
            risk_level="medium",
            key_metrics={
                "property_value": "$480,000",
                "mortgage_amount": "$432,000",
                "ltv": "90%",
                "property_type": "Townhouse",
            },
        ),
        CustomerJourneyEvent(
            date="2024-04-18",
            persona="mortgage_underwriting",
            application_id="app-mw-mtg-001",
            event_type="underwriting_complete",
            title="Mortgage — Conditional Approval",
            summary="Single income ($95K). GDS 36%, TDS 42% — approaching limits. Credit score 710. 90% LTV requires CMHC insurance. Approved with conditions: confirmation of employment tenure, updated pay stubs, and mortgage insurance premium.",
            status="conditional",
            risk_level="medium",
            key_metrics={
                "gds_ratio": "36%",
                "tds_ratio": "42%",
                "credit_score": "710",
                "income": "$95,000",
                "ltv": "90%",
                "decision": "Conditional Approval",
                "conditions": "Employment verification, CMHC insurance",
                "amortization": "25 years",
                "rate": "5.24% fixed",
            },
        ),
    ]

    correlations = [
        RiskCorrelation(
            severity="warning",
            title="Cardiac Health — Cross-Product Impact",
            description="Life insurance underwriting referral (elevated BMI, hypertension, family cardiac history) correlates with subsequent health claim for cardiac evaluation. The cardiac stress test and echocardiogram results from the health claim may be material to resolving the pending underwriting decision.",
            personas_involved=["underwriting", "life_health_claims"],
        ),
        RiskCorrelation(
            severity="info",
            title="Financial Capacity — Near Limits",
            description="Mortgage ratios (GDS 36%, TDS 42%) are approaching OSFI B-20 limits on a single income. Combined with health-related insurance costs, overall financial capacity should be monitored.",
            personas_involved=["mortgage_underwriting", "underwriting"],
        ),
    ]

    save_customer_profile(storage_root, profile)
    save_customer_journey(storage_root, customer_id, events)
    save_customer_risk_correlations(storage_root, customer_id, correlations)
    print(f"  ✓ Created {profile.name} ({customer_id}) — 3 products, 6 events")


def create_priya_patel(storage_root: str) -> None:
    """Priya Patel — Higher risk, newer customer with multiple red flags."""
    customer_id = "CUST-PP-003"

    profile = CustomerProfile(
        id=customer_id,
        name="Priya Patel",
        date_of_birth="1994-01-28",
        email="priya.patel@email.com",
        phone="(647) 555-0193",
        address="3301-88 Harbour St, Toronto, ON M5J 0B5",
        customer_since="2025-09-10",
        risk_tier="high",
        tags=["new-customer", "multi-risk", "investigation"],
        notes="New customer with concurrent applications across multiple lines. Pattern of risk flags across products warrants holistic review.",
    )

    events = [
        CustomerJourneyEvent(
            date="2025-10-01",
            persona="underwriting",
            application_id="app-pp-uw-001",
            event_type="application_submitted",
            title="Life Insurance Application Submitted",
            summary="Term life insurance application — $1M coverage, 30-year term. Applicant is a recreational pilot (PPL holder) with approximately 120 flight hours.",
            status="in_progress",
            risk_level="medium",
            key_metrics={
                "coverage_amount": "$1,000,000",
                "term": "30 years",
                "product": "Term Life",
                "occupation_risk": "Recreational Pilot",
                "flight_hours": "120",
            },
        ),
        CustomerJourneyEvent(
            date="2025-10-15",
            persona="underwriting",
            application_id="app-pp-uw-001",
            event_type="additional_info_requested",
            title="Life Insurance — Pending Aviation Medical",
            summary="32-year-old female, otherwise healthy (BMI 23.4, non-smoker, no medical history). However, recreational aviation activity requires Transport Canada aviation medical certificate and flight log review. Flat extra premium for aviation rider under consideration. Pending documentation.",
            status="pending",
            risk_level="medium",
            key_metrics={
                "risk_class": "Standard — Pending Aviation Review",
                "decision": "Pending",
                "bmi": "23.4",
                "smoker": "No",
                "pending_docs": "Aviation medical certificate, flight log",
                "potential_rider": "Aviation exclusion or flat extra",
            },
        ),
        CustomerJourneyEvent(
            date="2025-10-20",
            persona="mortgage_underwriting",
            application_id="app-pp-mtg-001",
            event_type="application_submitted",
            title="Mortgage Application Submitted",
            summary="High-ratio insured mortgage for downtown Toronto condo. Self-employed applicant (freelance UX consultant).",
            status="completed",
            risk_level="high",
            key_metrics={
                "property_value": "$750,000",
                "mortgage_amount": "$712,500",
                "ltv": "95%",
                "property_type": "Condo — High-Rise",
            },
        ),
        CustomerJourneyEvent(
            date="2025-11-08",
            persona="mortgage_underwriting",
            application_id="app-pp-mtg-001",
            event_type="underwriting_complete",
            title="Mortgage — Declined",
            summary="Self-employed income ($110K gross, variable) with only 2 years' history. GDS 41% exceeds 39% limit. TDS 47% exceeds 44% limit. Credit score 680 — below preferred threshold. 95% LTV with high-rise condo concentration risk. Insufficient income stability for stress test qualification at MQR 7.24%. Application declined — advised to reapply with larger down payment and 2 additional years of income history.",
            status="declined",
            risk_level="high",
            key_metrics={
                "gds_ratio": "41%",
                "tds_ratio": "47%",
                "credit_score": "680",
                "income": "$110,000 (variable)",
                "ltv": "95%",
                "decision": "Declined",
                "decline_reasons": "GDS/TDS exceed limits, insufficient income history",
                "stress_test": "Failed at MQR 7.24%",
            },
        ),
    ]

    correlations = [
        RiskCorrelation(
            severity="info",
            title="Pending Life Insurance — Aviation Risk",
            description="Life insurance application pending aviation medical documentation. This is an isolated risk factor (recreational pilot) not directly correlated with other product risks, but the overall customer risk profile should inform the underwriting decision.",
            personas_involved=["underwriting"],
        ),
    ]

    save_customer_profile(storage_root, profile)
    save_customer_journey(storage_root, customer_id, events)
    save_customer_risk_correlations(storage_root, customer_id, correlations)
    print(f"  ✓ Created {profile.name} ({customer_id}) — 2 products, 4 events")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Customer 360 data")
    parser.add_argument(
        "--storage-root",
        help="Storage root directory (default: UW_APP_STORAGE_ROOT or data)",
    )
    args = parser.parse_args()

    # Initialize storage provider (supports local and Azure Blob)
    from app.storage_providers import init_storage_provider, StorageSettings
    settings = StorageSettings.from_env()
    args.storage_root = args.storage_root or settings.local_root
    settings.local_root = args.storage_root
    init_storage_provider(settings)
    print(f"Storage provider: {settings.backend.value}")

    print("Seeding Customer 360 data...")
    print(f"  Storage root: {args.storage_root}")
    print()

    # 1. Seed customer profiles and journey events (local filesystem)
    print("Creating customer profiles & journey events...")
    create_sarah_chen(args.storage_root)
    create_marcus_williams(args.storage_root)
    create_priya_patel(args.storage_root)

    # 2. Seed rich application data (uses storage provider abstraction)
    print()
    print("Creating rich application data...")
    app_count = seed_applications(args.storage_root)
    print(f"  ✓ Created {app_count} applications with full workbench data")

    # 3. Upload customer profiles to blob storage if using Azure
    if settings.backend.value == "azure_blob":
        print()
        print("Uploading customer profiles to Azure Blob...")
        _upload_customers_to_blob(args.storage_root, settings)

    print()
    print(f"Done! {3 + len(MOTOR_CLAIMS)} profiles + {app_count} rich applications seeded.")


if __name__ == "__main__":
    main()
