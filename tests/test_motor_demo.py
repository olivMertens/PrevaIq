"""Offline contract checks for the French motor dossiers, documents and business records."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

import fitz
import pytest

from app import customer360, storage, storage_providers
from app.claims.api import _extract_damage_areas_from_metadata
from app.claims.repair_costs import application_estimate_inputs, estimate_for_application
from app.storage_providers import StorageBackend, StorageSettings
from app.storage_providers.local import LocalStorageProvider
from scripts import generate_seeded_demo_files as generator
from scripts import seed_customer360 as seed
from scripts import setup_business_tables as business
from scripts.seed_data.claims import get_claims_apps
from scripts.seed_data.motor import MOTOR_BY_ID, MOTOR_CLAIMS, euros, french_date


@pytest.fixture(scope="module")
def motor_apps():
    return {d["id"]: d for d in get_claims_apps() if d["persona"] == "automotive_claims"}


@pytest.mark.parametrize("case", MOTOR_CLAIMS, ids=MOTOR_BY_ID)
def test_motor_evidence_and_pricing(case, motor_apps):
    data = motor_apps[case.app_id]
    md = storage.ApplicationMetadata(**data)
    fields = {item["field_name"]: item["value"] for item in md.extracted_fields.values()}
    areas = _extract_damage_areas_from_metadata(md, md.id)
    estimate = estimate_for_application(md, areas)
    assert md.extraction_provenance["synthetic"] and not md.markdown_pages
    assert md.external_reference == case.customer.id
    if case.app_id == "app-auto-007":
        assert md.status == "error" and md.processing_error
        assert not fields and not areas and not estimate["priced"]
        return

    assert fields["NomAssure"] == case.customer.name
    assert fields["PolicyNumber"] == case.policy.number
    assert fields["MontantEstime"] == case.amount
    assert fields["FranchiseApplicable"] == (
        0 if case.liability == "tiers" else case.policy.deductible
    )
    assert fields["DateSinistre"] == french_date(case.loss)
    assert fields["DateDeclaration"] == french_date(md.created_at[:10])
    assert case.policy.start <= case.loss <= case.policy.end
    assert case.loss <= case.declaration <= (case.estimate_received or case.declaration)
    assert (case.estimate_received or case.declaration) <= (case.closed or "9999-12-31")
    assert fields["VehicleType"] == estimate["vehicle"]["type"] == case.vehicle.kind
    assert fields["VehicleMake"] == case.vehicle.make
    assert fields["VehicleModel"] == case.vehicle.model
    assert fields["VehicleYear"] == case.vehicle.year
    assert len(areas) == len(case.areas) > 0
    assert not any(a["source_media_id"] for a in areas)
    assert estimate["country"] == "FR" and estimate["currency"] == "EUR"
    if case.app_id == "app-auto-005":
        # The expert priced locks and unspecific panels, not an itemised bodywork quote.
        assert fields["ExpertEstimateTotal"] == 4800
        assert not estimate["priced"] and not estimate["quote"]
        return

    assert all(area["parts"] and area["damage_types"] for area in areas)
    parts = [part for area in areas for part in area["parts"]]
    assert len(parts) == len(set(parts))
    assert estimate["priced"] and not estimate["unpriced_areas"]
    assert (
        application_estimate_inputs(md)["quote_total"] == estimate["quote"]["amount"] == case.amount
    )
    if case.app_id == "app-pp-auto-001":
        assert fields["DateSinistre"] == "01/12/2024" and case.amount == 14500
        assert "front_door_left" not in parts and "rear_door_left" not in parts
        assert estimate["quote"]["status"] == "independent_appraisal"
        assert fields["Montant"] == "285.00"  # towing is separate
    if case.vehicle.kind in {"scooter", "motorcycle"}:
        assert all(f["content_type"] == "application/pdf" for f in data["files"])
        if case.vehicle.kind == "scooter":
            assert set(parts) == {"mirror_right", "fairing_right"}
            assert estimate["settlement"]["net"] == case.paid
        else:
            assert {"lever_left", "footrest_left", "engine_cover_left"} <= set(parts)
            assert estimate["quote"]["status"] == "independent_appraisal"
            assert case.paid is None


def test_motor_documents_match_their_dossiers(motor_apps):
    assets = seed._resolve_demo_files(list(motor_apps.values()))
    assert set(motor_apps) == set(MOTOR_BY_ID) <= set(seed.SEED_APP_IDS)
    generator.check_coverage(generator.seeded_cases())
    for case in MOTOR_CLAIMS:
        if case.status == "error":
            continue  # Deliberately rasterised, unreadable scan.
        texts = {}
        for filename in case.files:
            if filename.endswith(".pdf"):
                with fitz.open(assets[case.app_id, filename]) as doc:
                    texts[filename] = " ".join(" ".join(p.get_text() for p in doc).split())
        text = " ".join(texts.values())
        for fact in (
            case.number,
            case.policy.number,
            french_date(case.loss),
            case.customer.last,
            case.customer.first,
            case.vehicle.label,
            case.vehicle.plate,
        ):
            assert fact in text, (case.app_id, fact)
        assert f"Total TTC {euros(case.amount)}" in texts[case.amount_file]
        if case.vehicle.kind in {"scooter", "motorcycle"}:
            form = texts["declaration_sinistre.pdf"]
            assert "Aucune photo jointe" in form and case.policy.period in form
            assert euros(case.policy.deductible) in form
            assert french_date(case.estimate_received) in texts[case.amount_file]


def test_motor_scenarios_cite_real_demo_rules_and_match_the_quote_review(motor_apps):
    source = seed.DEMO_FILES_ROOT / "prompts" / "automotive-claims-policies.json"
    policies = json.loads(source.read_text(encoding="utf-8"))["policies"]
    criteria = {rule["id"] for policy in policies for rule in policy["criteria"]}
    for app_id in ("app-sc-auto-001", "app-pp-auto-001"):
        md = storage.ApplicationMetadata(**motor_apps[app_id])
        estimate = estimate_for_application(md, _extract_damage_areas_from_metadata(md, app_id))
        payout = md.llm_outputs["payout_recommendation"]["settlement_analysis"]["parsed"]
        citations = {ref["policy_id"] for ref in payout["policy_citations"]}
        assert estimate["quote"]["rule"] in citations <= criteria


def test_motor_reseed_persists_files_and_only_the_right_journeys(
    tmp_path: Path, monkeypatch, motor_apps
):
    root = str(tmp_path)
    provider = LocalStorageProvider(StorageSettings(StorageBackend.LOCAL, local_root=root))
    monkeypatch.setattr(storage_providers, "_storage_provider", provider)
    monkeypatch.setattr(storage, "_sync_summary_to_pg", lambda _: None)
    monkeypatch.setattr(seed, "get_underwriting_apps", lambda: [])
    monkeypatch.setattr(seed, "get_mortgage_apps", lambda: [])
    monkeypatch.setattr(seed, "get_claims_apps", lambda: list(motor_apps.values()))
    seed.create_sarah_chen(root)
    seed.create_priya_patel(root)
    legacy = customer360.load_customer_journey(root, "CUST-PP-003")
    assert all(e.persona != "automotive_claims" for e in legacy)
    customer360.save_customer_journey(
        root, "CUST-PP-003", legacy + seed.motor_journey(MOTOR_BY_ID["app-pp-auto-001"])
    )
    health = customer360.CustomerJourneyEvent(
        "2026-03-28", "life_health_claims", "app-hc-008", "claim_filed", "IRM", "", "pending"
    )
    customer360.save_customer_journey(root, "PRV-012", [health])
    assert seed.seed_applications(root) == len(motor_apps)
    seed.seed_motor_customers(root)
    assert customer360.load_customer_journey(root, "CUST-PP-003") == legacy
    assert health in customer360.load_customer_journey(root, "PRV-012")
    for case in MOTOR_CLAIMS:
        md = storage.load_application(root, case.app_id)
        view = customer360.get_customer_360(root, md.external_reference)
        assert view.profile.name == case.customer.name
        journey = [e for e in view.journey_events if e.application_id == md.id]
        assert len([e for e in journey if e.event_type == "claim_filed"]) == 1
        assert journey[-1].date == case.declaration
        assert journey[0].key_metrics["policy_number"] == case.policy.number
        if case.amount:
            assert journey[0].key_metrics["repair_estimate"] == euros(case.amount)
        if case.closed:
            assert journey[0].date == case.closed
            assert journey[0].key_metrics["payout"] == euros(case.paid)
        assert md.extraction_provenance["synthetic"]
        assert all(provider.load_file(md.id, f.filename) for f in md.files)
    assert all(
        e.application_id != "app-sc-auto-001"
        for e in customer360.load_customer_journey(root, "CUST-SC-001")
    )
    conflicting = customer360.load_customer_profile(root, "PRV-025")
    conflicting.name = "AUTRE Client"
    customer360.save_customer_profile(root, conflicting)
    with pytest.raises(ValueError, match="PRV-025"):
        seed.seed_applications(root)
    assert customer360.load_customer_profile(root, "PRV-025").name == conflicting.name


class _OfflineConnection:
    """Exercise the actual upserts and foreign keys without a PostgreSQL service."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("ATTACH ':memory:' AS workbenchiq")
        for ddl in (
            business.CLIENTS_SQL,
            business.POLICES_SQL,
            business.SINISTRES_SQL,
            business.PAIEMENTS_SQL,
        ):
            self.db.execute(ddl.replace("REFERENCES workbenchiq.", "REFERENCES "))

    @asynccontextmanager
    async def transaction(self):
        with self.db:
            yield

    async def fetchval(self, sql, *args):
        values = {
            str(i): json.dumps(x)
            if isinstance(x, list)
            else x.isoformat()
            if isinstance(x, date)
            else x
            for i, x in enumerate(args, 1)
        }
        row = self.db.execute(sql, values).fetchone()
        return row[0] if row else None


def test_motor_sql_reseed_corrects_old_values_and_preserves_settlements():
    conn = _OfflineConnection()
    asyncio.run(business.seed_motor_rows(conn))
    conn.db.execute(
        "UPDATE workbenchiq.sinistres SET montant_reclame=4500 WHERE sinistre_id='SIN-AUTO-002'"
    )
    asyncio.run(business.seed_motor_rows(conn))
    rows = conn.db.execute("""
        SELECT s.*, p.numero_contrat, p.franchise, c.nom, c.prenom,
               v.montant AS paid, v.date_paiement
        FROM workbenchiq.sinistres s JOIN workbenchiq.polices p USING (police_id, client_id)
        JOIN workbenchiq.clients c ON c.client_id=s.client_id
        LEFT JOIN workbenchiq.paiements v ON v.sinistre_id=s.sinistre_id
             AND v.client_id=s.client_id AND v.type_paiement='indemnisation'
    """).fetchall()
    assert len(rows) == len(MOTOR_CLAIMS)
    for row in rows:
        case = MOTOR_BY_ID[row["application_id"]]
        assert row["client_id"] == case.customer.id
        assert f"{row['nom']} {row['prenom']}" == case.customer.name
        assert row["numero_contrat"] == case.policy.number
        assert row["franchise"] == case.policy.deductible
        assert row["date_sinistre"] == case.loss
        assert row["date_declaration"] == case.declaration
        assert row["montant_reclame"] == case.amount
        assert row["montant_paye"] == row["paid"] == case.paid
        assert row["date_paiement"] == case.closed
    conn.db.execute("UPDATE workbenchiq.clients SET nom='OTHER' WHERE client_id='PRV-007'")
    conn.db.commit()
    with pytest.raises(ValueError, match="PRV-007"):
        asyncio.run(business.seed_motor_rows(conn))
    conn.db.close()
