from __future__ import annotations

import logging
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from api_server import application_to_dict
from app.config import ProcessingSettings
from app.orchestration import (
    REVIEW_AUTO_OK,
    REVIEW_DONE,
    REVIEW_NEEDED,
    StageBudget,
    assess_analysis,
    assess_extraction,
    mark_reviewed,
    record_stage,
)
from app.processing import run_content_understanding_for_files, run_underwriting_prompts
from app.storage import ApplicationMetadata, StoredFile
from tests.test_extraction_pipeline import _settings


def _app(**kwargs) -> ApplicationMetadata:
    base = dict(
        id="app1",
        created_at="2026-01-01T00:00:00Z",
        external_reference=None,
        status="pending",
        persona="underwriting",
        files=[StoredFile(filename="claim.pdf", path="claim.pdf")],
    )
    base.update(kwargs)
    return ApplicationMetadata(**base)


def test_budget_charges_tokens_and_caps_reextractions():
    budget = StageBudget(stage="analysis", max_seconds=0, max_tokens=100, max_reextractions=1)
    budget.charge({"prompt_tokens": 60, "completion_tokens": 30})
    assert budget.tokens_used == 90 and not budget.exhausted()
    budget.charge({"total_tokens": 20})
    assert budget.tokens_exhausted()
    assert budget.can_reextract()
    budget.reextractions = 1
    assert not budget.can_reextract()


def test_time_budget_exhaustion():
    budget = StageBudget(stage="extraction", max_seconds=1)
    budget.started -= 5
    assert budget.time_exhausted() and not budget.can_reextract()


@pytest.mark.parametrize("cap,expected_calls", [(0, 0), (1, 1)])
def test_targeted_reextraction_is_bounded(tmp_path, cap, expected_calls):
    settings = _settings(tmp_path)
    settings.mistral.enabled = True
    settings.processing.max_reextractions = cap
    payload = {"result": {"contents": [{"kind": "document", "markdown": "# Claim\n\nShort"}]}}
    field = SimpleNamespace(
        field_name="ClaimNumber",
        value="CLM-001",
        confidence=0.9,
        page_number=1,
        bounding_box=None,
        source_text=None,
    )
    with (
        patch("app.processing.load_file_content", return_value=b"%PDF mock"),
        patch("app.processing.analyze_document", return_value=payload),
        patch("app.processing.extract_fields_with_confidence", return_value={"ClaimNumber": field}),
        patch("app.processing._try_mistral_document_fallback", return_value=None) as mistral,
        patch("app.processing.save_cu_raw_result", return_value="raw.json"),
        patch("app.processing.save_application_metadata"),
    ):
        result = run_content_understanding_for_files(settings, _app())

    assert mistral.call_count == expected_calls
    trace = result.orchestration["stages"]["extraction"]
    assert trace["reextractions"] == expected_calls
    assert result.orchestration["review"]["status"] == REVIEW_NEEDED
    codes = {r["code"] for r in result.orchestration["review"]["reasons"]}
    assert "low_extraction_quality" in codes


def test_exhausted_extraction_budget_skips_files_and_requires_review(tmp_path):
    settings = _settings(tmp_path)
    with (
        patch.object(StageBudget, "time_exhausted", return_value=True),
        patch("app.processing.analyze_document") as analyze,
        patch("app.processing.save_application_metadata"),
    ):
        result = run_content_understanding_for_files(settings, _app())
    analyze.assert_not_called()
    assert result.orchestration["stages"]["extraction"]["skipped"] == ["claim.pdf"]
    codes = {r["code"] for r in result.orchestration["review"]["reasons"]}
    assert {"no_content", "extraction_budget_exhausted"} <= codes


def test_clean_extraction_is_auto_ok():
    cfg = ProcessingSettings()
    budget = StageBudget.for_extraction(cfg)
    reasons = assess_extraction(
        budget=budget,
        file_provenance=[{"file": "a.pdf", "media_type": "document", "quality_score": 90}],
        confidence_summary={"average_confidence": 0.92},
        has_content=True,
        composite_review_required=False,
        cfg=cfg,
    )
    app_md = _app()
    record_stage(app_md, budget, reasons)
    assert app_md.orchestration["review"]["status"] == REVIEW_AUTO_OK


def test_analysis_errors_and_review_completion():
    budget = StageBudget(stage="analysis", max_seconds=0)
    reasons = assess_analysis(
        budget=budget,
        results={"summary": {"a": {"parsed": {"_error": "boom"}}, "b": {"parsed": {}}}},
    )
    assert reasons == [{"code": "analysis_errors", "detail": ["summary.a"]}]
    app_md = _app()
    record_stage(app_md, budget, reasons)
    assert app_md.orchestration["review"]["status"] == REVIEW_NEEDED
    mark_reviewed(app_md, decision="approve", decided_at="2026-01-02T00:00:00Z")
    assert app_md.orchestration["review"]["status"] == REVIEW_DONE
    assert app_md.orchestration["review"]["reasons"]


def test_full_reanalysis_keeps_the_decision_and_saved_forecasts(tmp_path):
    decision = {"decision": "approve", "decided_at": "2026-01-02T00:00:00Z"}
    forecast = {"model": "aurora-0.25-v1.5"}
    app_md = _app(
        persona="habitation_claims",
        document_markdown="# Claim",
        llm_outputs={
            "damage_assessment": {"system": {"parsed": {"stale": True}}},
            "decision": decision,
            "aurora": forecast,
            "aurora_demo": forecast,
        },
    )
    fresh = {"parsed": {"severity": "moderate"}}

    with (
        patch("app.processing._run_single_prompt", return_value=fresh),
        patch("app.processing.save_application_metadata"),
    ):
        run_underwriting_prompts(_settings(tmp_path), app_md, sections_to_run=None)

    outputs = app_md.llm_outputs
    assert outputs["damage_assessment"] == {"visual_damage_analysis": fresh}
    assert outputs["decision"] == decision
    assert outputs["aurora"] == outputs["aurora_demo"] == forecast


@pytest.mark.parametrize(
    "part,expected", [("lever_left", REVIEW_AUTO_OK), ("frame", REVIEW_NEEDED)]
)
def test_motor_review_uses_pricing_evidence_even_when_prompts_succeed(tmp_path, part, expected):
    claim = _app(
        persona="automotive_claims",
        document_markdown="Déclaration moto",
        extracted_fields={"VehicleType": {"value": "motorcycle"}},
    )
    area = {"location": "left_side", "parts": [part], "severity": "minor"}
    with (
        patch(
            "app.processing._run_single_prompt", return_value={"parsed": {"damage_areas": [area]}}
        ),
        patch("app.processing.save_application_metadata"),
    ):
        run_underwriting_prompts(_settings(tmp_path), claim)
    review = claim.orchestration["review"]
    assert review["status"] == expected
    if expected == REVIEW_NEEDED:
        assert {"code": "motor_estimate", "detail": ["inspection_required"]} in review["reasons"]


def test_failed_analysis_steps_are_logged_for_the_alert(tmp_path, caplog):
    app_md = _app(persona="habitation_claims", document_markdown="# Claim")

    def run(**kwargs):
        if kwargs["subsection"] == "visual_damage_analysis":
            return {"parsed": {"_error": "Failed to parse JSON response."}}
        return {"parsed": {"covered": True}}

    with (
        patch("app.processing._run_single_prompt", side_effect=run),
        patch("app.processing.save_application_metadata"),
        caplog.at_level(logging.WARNING, logger="underwriting_assistant"),
    ):
        run_underwriting_prompts(_settings(tmp_path), app_md, sections_to_run=None)

    [message] = [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith("Analysis steps failed")
    ]
    assert message.startswith(f"Analysis steps failed for application {app_md.id}: ")
    assert "damage_assessment.visual_damage_analysis" in message
    assert "liability_assessment.coverage_verification" not in message


_THREE_SECTIONS = {section: {"a": "Prompt a", "b": "Prompt b"} for section in ("s1", "s2", "s3")}


def test_analysis_prompts_of_all_sections_share_one_bounded_pool(tmp_path):
    lock = threading.Lock()
    running = peak = 0

    def run(**kwargs):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return {"parsed": {"step": f"{kwargs['section']}.{kwargs['subsection']}"}}

    app_md = _app(persona="habitation_claims", document_markdown="# Claim")
    with (
        patch("app.processing._run_single_prompt", side_effect=run),
        patch("app.processing.save_application_metadata"),
    ):
        run_underwriting_prompts(
            _settings(tmp_path), app_md, prompts_override=_THREE_SECTIONS, max_parallel_prompts=4
        )

    # Sections no longer wait for each other: 6 prompts, 4 at a time.
    assert peak == 4
    assert list(app_md.llm_outputs) == ["s1", "s2", "s3"]
    assert all(list(subs) == ["a", "b"] for subs in app_md.llm_outputs.values())
    assert app_md.llm_outputs["s2"]["b"]["parsed"] == {"step": "s2.b"}


def test_spent_analysis_budget_stops_the_next_prompts(tmp_path):
    settings = _settings(tmp_path)
    settings.processing.analysis_token_budget = 10
    app_md = _app(persona="habitation_claims", document_markdown="# Claim")
    with (
        patch(
            "app.processing._run_single_prompt",
            return_value={"parsed": {}, "usage": {"total_tokens": 10}},
        ) as prompt,
        patch("app.processing.save_application_metadata"),
    ):
        run_underwriting_prompts(
            settings, app_md, prompts_override=_THREE_SECTIONS, max_parallel_prompts=1
        )

    assert prompt.call_count == 1
    trace = app_md.orchestration["stages"]["analysis"]
    assert trace["skipped"] == ["s1.b", "s2", "s3"]
    assert list(app_md.llm_outputs) == ["s1"]
    codes = {r["code"] for r in app_md.orchestration["review"]["reasons"]}
    assert "analysis_budget_exhausted" in codes


# Stable API/UI contract: new keys may be added, existing keys must never disappear.
_CONTRACT_KEYS = {
    "id",
    "created_at",
    "external_reference",
    "status",
    "persona",
    "files",
    "document_markdown",
    "markdown_pages",
    "cu_raw_result_path",
    "llm_outputs",
    "extracted_fields",
    "confidence_summary",
    "analyzer_id_used",
    "extraction_provenance",
    "risk_analysis",
    "processing_status",
    "processing_error",
    "sentiment_analysis",
    "fraud_analysis",
    "context_labels",
    "context_tasks",
    "processing_mode",
    "condensed_context",
    "document_stats",
    "batch_summaries",
    "orchestration",
}


def test_application_contract_keys_are_stable():
    payload = application_to_dict(_app())
    assert _CONTRACT_KEYS <= set(payload)
