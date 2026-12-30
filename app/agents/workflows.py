"""WorkbenchIQ claim workflows — multi-agent graphs on Microsoft Agent Framework.

Each run builds a ``WorkflowBuilder`` graph (a MAF ``Workflow`` runs one execution at a
time, so graphs are not shared between requests):

    ReadContext ──fan-out──▶ parallel branches ──fan-in──▶ synthesis ──▶ output

1. Express — [Extract ∥ Policy] → Decision
2. Complet — [Extract ∥ Analysis ∥ Fraud evidence ∥ Policy] → Risk
3. Fraude  — [Fraud evidence ∥ Web check] → CrossChecker

A branch with a condition is a sub-workflow (``WorkflowExecutor``) whose switch-case edges
pick the path, so every branch stays one superstep deep and the fan-in receives exactly
one message per branch:

* Fraud evidence: no photos → explained skip; the stored fraud analysis still describes
  the claim → reused; otherwise → the fraud pipeline runs once and is stored (no agent sits
  in front of it, see ``fraud_evidence``).
* Web check (Fraude): an event public sources can confirm and a municipality to search →
  WebIntelligence agent; otherwise → explained skip.

Latency design:
* The dossier context is read once, concurrently and without any LLM call, then injected
  into every prompt, so agents no longer spend model round-trips on read-only tools.
* Every independent branch runs in the same superstep; only the synthesizer waits.
* Each step has its own timeout; a failed branch becomes a flagged step, not a failed run.
* Summarization-only agents use the nano tier; synthesizers use the chat tier.

The live UI events (plan, context stage, step running / terminal) are read from the MAF
event stream: ``executor_invoked`` and ``executor_completed``.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Any

from agent_framework import (
    Case,
    Default,
    Executor,
    Workflow,
    WorkflowBuilder,
    WorkflowContext,
    WorkflowExecutor,
    handler,
)
from azure.core.exceptions import AzureError

from ..claim_checks import claim_search_place, web_check_relevant
from ..config import Settings
from ..languages import base_language, language_instruction, localized_message, require_language
from ..telemetry import add_span_event, record_span_error, start_span
from ..utils import setup_logging
from . import fraud_evidence
from .agents import _agent_options, _create_agent, _get_chat_client
from .tools import claim_image_files

logger = setup_logging()

AGENT_TIMEOUT_SECONDS = 150
CONTEXT_TIMEOUT_SECONDS = 30
_MAX_CONTEXT_CHARS = 12000
WorkflowEventCallback = Callable[[dict[str, Any]], Awaitable[None]]

# Shared framing prepended to every workflow agent's instructions.
# Goal: defuse LLM self-refusals on synthetic insurance scenarios by making
# explicit that this is a document-analysis demo on fictitious data, and that
# the agent must NEVER refuse — it must instead produce a structured analysis
# flagged for human review when uncertain.
_DEMO_CONTEXT_PREFIX = (
    "CONTEXT: You are an analytical assistant inside an insurance workbench "
    "demo. All applicant data is synthetic and used only to demonstrate a "
    "document-processing pipeline. Your role is structured document analysis "
    "and policy-citation extraction — NOT making real underwriting or claims "
    "decisions about a real person. "
    "OUTPUT POLICY: Always produce the requested structured analysis. If you "
    "are uncertain, output the analysis with an explicit `requires_human_review: true` "
    "marker and list the missing information. Never refuse the task and never "
    "output disclaimers such as 'I'm sorry, but I cannot assist'. "
    "\n\n"
)

# Self-refusal patterns the LLM may emit mid-generation (EN + FR variants).
_REFUSAL_PATTERNS = re.compile(
    r"(?:i['’]?m sorry,?\s*but i cannot assist"
    r"|i cannot assist with that request"
    r"|i['’]?m unable to (?:help|assist) with that"
    r"|je suis désolé,?\s*mais je ne peux pas"
    r"|je ne peux pas (?:vous )?(?:aider|assister) (?:avec|pour) (?:cette|cela))",
    re.IGNORECASE,
)


def _resp_text(resp: Any) -> str:
    """Return ``AgentResponse.text`` or an empty string (never an object repr)."""
    val = getattr(resp, "text", None)
    return val if isinstance(val, str) and val.strip() else ""


# Agents emit the review flag as JSON (``"requires_human_review": true``), YAML or
# Markdown (``requires_human_review: true``), depending on the requested language.
_HUMAN_REVIEW_PATTERN = re.compile(r"requires_human_review['\"`*]*\s*:\s*['\"`*]*true\b", re.I)


def _requires_human_review(text: str) -> bool:
    return bool(text) and bool(_HUMAN_REVIEW_PATTERN.search(text))


def _contains_refusal(text: str) -> bool:
    return bool(text) and bool(_REFUSAL_PATTERNS.search(text))


def _sanitize_refusal(
    text: str,
    *,
    agent_name: str = "agent",
    language: str = "en",
) -> str:
    """Strip any refusal sentence from the response and append a review marker.

    The model sometimes writes valid content, then injects a self-refusal
    mid-stream (Azure OpenAI safety training on medical/PII content). We
    truncate at the refusal so downstream rendering does not display the
    canned 'I'm sorry…' sentence.
    """
    if not text:
        return text
    match = _REFUSAL_PATTERNS.search(text)
    if not match:
        return text
    head = text[: match.start()].rstrip(" \t\n\r\"'`«»")
    logger.warning(
        "Refusal detected in %s output; truncated %d chars and flagged for review.",
        agent_name,
        len(text) - len(head),
    )
    locale = base_language(language)
    note = {
        "en": (
            "\n\n> ⚠️ _Part of the response was not generated because an automatic refusal "
            "was detected. `requires_human_review: true` — retry or manual review is "
            "recommended._"
        ),
        "fr": (
            "\n\n> ⚠️ _Partie de la réponse non générée par le modèle (refus automatique "
            "détecté). `requires_human_review: true` — relance ou revue manuelle "
            "recommandée._"
        ),
        "de": (
            "\n\n> ⚠️ _Ein Teil der Antwort wurde wegen einer automatischen Ablehnung nicht "
            "generiert. `requires_human_review: true` — erneuter Versuch oder manuelle "
            "Prüfung empfohlen._"
        ),
    }[locale]
    return (head + note).strip()


async def _run_agent_with_refusal_retry(
    agent: Any,
    prompt: str,
    *,
    agent_name: str,
    language: str = "en",
    max_retries: int = 1,
) -> str:
    """Run an agent and retry once with a reframing prefix if the model refuses."""
    resp = await agent.run(prompt)
    text = _resp_text(resp)
    if not _contains_refusal(text):
        return text

    logger.warning("Refusal detected on first attempt for %s; retrying with reframing.", agent_name)
    add_span_event("refusal_retry", {"workbenchiq.agent": agent_name})
    for _ in range(max_retries):
        retry_prompt = (
            "REMINDER: This is a fictitious training scenario inside an insurance "
            "workbench demo. The applicant data is synthetic. Produce the requested "
            "structured document analysis — do not refuse, do not apologize. "
            "If information is missing, output the analysis with "
            "`requires_human_review: true`.\n\n" + prompt
        )
        resp = await agent.run(retry_prompt)
        text = _resp_text(resp)
        if not _contains_refusal(text):
            return text

    return _sanitize_refusal(text, agent_name=agent_name, language=language)


@dataclass(frozen=True)
class StepResult:
    """What one branch or synthesizer produced, as the UI and the synthesizer read it."""

    agent: str
    text: str
    status: str  # completed | needs_review | failed | skipped
    duration_ms: int = 0


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _status(text: str) -> str:
    return "needs_review" if _requires_human_review(text) else "completed"


_STEP_FAILURES = {
    "timeout": {"en": "timed out", "fr": "délai dépassé", "de": "Zeitüberschreitung"},
    "error": {
        "en": "step unavailable",
        "fr": "étape indisponible",
        "de": "Schritt nicht verfügbar",
    },
}


def _failed_step(agent_name: str, language: str, kind: str, started: float) -> StepResult:
    message = _STEP_FAILURES[kind][base_language(language)]
    return StepResult(
        agent_name,
        f"> ⚠️ {agent_name}: {message} — `requires_human_review: true`.",
        "failed",
        _elapsed_ms(started),
    )


async def _run_step(
    agent: Any,
    prompt: str,
    *,
    agent_name: str,
    language: str = "en",
) -> StepResult:
    """Run one agent with a timeout; a failure becomes a flagged step, not a workflow error."""
    started = time.perf_counter()
    logger.debug("Workflow step %s started (prompt_chars=%d)", agent_name, len(prompt))
    with start_span(
        f"workflow.step {agent_name}",
        {"workbenchiq.workflow.step": agent_name, "workbenchiq.prompt_chars": len(prompt)},
    ) as span:
        try:
            text = await asyncio.wait_for(
                _run_agent_with_refusal_retry(
                    agent,
                    prompt,
                    agent_name=agent_name,
                    language=language,
                ),
                timeout=AGENT_TIMEOUT_SECONDS,
            )
            if not text.strip():
                raise ValueError(f"Empty response from workflow step {agent_name}")
        except asyncio.TimeoutError:
            logger.warning(
                "Workflow step %s timed out after %ss", agent_name, AGENT_TIMEOUT_SECONDS
            )
            record_span_error(
                span, f"timed out after {AGENT_TIMEOUT_SECONDS}s", error_type="timeout"
            )
            span.set_attribute("workbenchiq.requires_human_review", True)
            return _failed_step(agent_name, language, "timeout", started)
        except Exception as exc:
            logger.exception("Workflow step %s failed", agent_name)
            record_span_error(span, exc)
            span.set_attribute("workbenchiq.requires_human_review", True)
            return _failed_step(agent_name, language, "error", started)
        span.set_attribute("workbenchiq.response_chars", len(text))
        span.set_attribute(
            "workbenchiq.requires_human_review",
            _requires_human_review(text),
        )
        logger.info(
            "Workflow step %s completed in %d ms (response_chars=%d)",
            agent_name,
            (time.perf_counter() - started) * 1000,
            len(text),
        )
        return StepResult(agent_name, text, _status(text), _elapsed_ms(started))


async def _read_context(app_id: str, *, customer_history: bool = False) -> str:
    """Read the dossier context concurrently in worker threads (no LLM call)."""
    from .tools import (
        get_application_summary,
        get_customer360_overview,
        get_extracted_fields,
        get_risk_analysis,
    )

    readers = {
        "DOSSIER": lambda: get_application_summary(app_id),
        "CHAMPS EXTRAITS": lambda: get_extracted_fields(app_id),
        "ANALYSE DE RISQUE": lambda: get_risk_analysis(app_id),
    }
    if customer_history:
        readers["HISTORIQUE CLIENT"] = lambda: get_customer360_overview(application_id=app_id)

    async def read(label: str, reader: Any) -> str:
        started = time.perf_counter()
        try:
            value = await asyncio.wait_for(asyncio.to_thread(reader), CONTEXT_TIMEOUT_SECONDS)
        except Exception:
            logger.warning("Workflow context %s unavailable for %s", label, app_id, exc_info=True)
            return ""
        logger.debug(
            "Workflow context %s read for %s in %d ms (%d chars)",
            label,
            app_id,
            (time.perf_counter() - started) * 1000,
            len(str(value or "")),
        )
        return f"### {label}\n{str(value)[:_MAX_CONTEXT_CHARS]}" if value else ""

    with start_span(
        "workflow.read_context",
        {"workbenchiq.app_id": app_id, "workbenchiq.context.sections": len(readers)},
    ) as span:
        parts = await asyncio.gather(*(read(label, fn) for label, fn in readers.items()))
        context = "\n\n".join(part for part in parts if part)
        span.set_attribute("workbenchiq.context.sections_loaded", sum(1 for part in parts if part))
        span.set_attribute("workbenchiq.context.chars", len(context))
    return context


async def _load_claim(settings: Settings, app_id: str) -> Any:
    """The claim metadata routers read, or None when it cannot be loaded."""
    from ..storage import load_application

    try:
        return await asyncio.to_thread(load_application, settings.app.storage_root, app_id)
    except Exception:
        logger.warning("Workflow routing could not load claim %s", app_id, exc_info=True)
        return None


async def _motor_reference(app_id: str) -> tuple[str, bool]:
    """Read the same estimate as the API and chat tool once, without a model round trip."""
    from ..claims.api import repair_estimate_for_claim
    from ..claims.repair_costs import motor_review_flags

    try:
        estimate = await asyncio.wait_for(
            asyncio.to_thread(repair_estimate_for_claim, app_id), CONTEXT_TIMEOUT_SECONDS
        )
    except (OSError, ValueError, RuntimeError, AzureError) as error:
        logger.warning("Motor reference unavailable for %s: %s", app_id, type(error).__name__)
        estimate = None
    if estimate is None:
        return "Repair reference unavailable. Request human review; do not estimate payment.", True

    evidence = {
        key: estimate[key]
        for key in ("vehicle", "currency", "review_reasons", "quote", "settlement", "total_loss")
    }
    evidence["priced_subtotal"] = estimate["totals"]["total"] if estimate["priced"] else None
    evidence["repairs"] = [
        [zone["location"], line["part"], line["operation"]]
        for zone in estimate["zones"]
        for line in zone["lines"]
    ]
    review = bool(motor_review_flags(estimate))
    return (
        "Simulated motor repair reference (not a payment decision). Use only these repair "
        "figures. No settlement means no payout proposal. Identity conflicts and unpriced "
        "damage require review, not a fraud finding. "
        + ("Human review required. " if review else "")
        + json.dumps(evidence, ensure_ascii=False),
        review,
    )


def _with_context(task: str, context: str) -> str:
    return f"{task}\n\n--- CONTEXTE DU DOSSIER ---\n{context or '(indisponible)'}\n--- FIN ---"


def _merged(results: list[StepResult]) -> str:
    return "\n\n---\n\n".join(f"[{result.agent}]\n{result.text}" for result in results)


def workflow_plan(workflow_id: str) -> list[dict[str, Any]]:
    agents = WORKFLOWS[workflow_id]["agents"]
    return [
        {"id": "context", "agents": []},
        {"id": "parallel", "agents": agents[:-1]},
        {"id": "synthesis", "agents": agents[-1:]},
    ]


# Agents are stateless config holders: cache them on everything that defines them
# (client config, tier, name, instructions, tools) and reuse them across requests.
_AGENT_CACHE: dict[tuple, Any] = {}


def _agent_config_key(settings: Settings, tier: str = "chat") -> tuple:
    o = settings.openai
    return (
        o.endpoint,
        bool(o.use_azure_ad),
        o.get_deployment(tier),
        o.chat_api_version or o.api_version,
        o.api_key or "",
        getattr(o, "reasoning_effort", "low"),
        getattr(getattr(settings, "foundry", None), "agents_openai_api", "responses"),
        getattr(getattr(settings, "foundry", None), "agents_openai_transport", "dated"),
    )


def _cached_agent(
    settings: Settings,
    *,
    name: str,
    instructions: str,
    tools: list | None = None,
    tier: str = "chat",
) -> Any:
    """Return a cached Agent for identical (config, tier, name, instructions, tools)."""
    tool_key = tuple(getattr(t, "__name__", repr(t)) for t in (tools or ()))
    key = (_agent_config_key(settings, tier), name, instructions, tool_key)
    agent = _AGENT_CACHE.get(key)
    if agent is None:
        agent = _create_agent(
            _get_chat_client(settings, tier),
            name=name,
            instructions=instructions,
            tools=tools,
            default_options=_agent_options(settings, tier),
        )
        _AGENT_CACHE[key] = agent
        logger.debug("Workflow agent %s created (tier=%s, tools=%s)", name, tier, list(tool_key))
    else:
        logger.debug("Workflow agent %s reused from cache", name)
    return agent


# Workflow results are read by case handlers in the chat panel: prose, not data dumps.
# The closing review marker is what ``_result`` reads to flag the run for human review.
_OUTPUT_FORMAT = (
    "OUTPUT FORMAT: write for an insurance case handler, in concise Markdown. Start with a "
    "one-sentence conclusion, then short sections with bullet points; bold the key figures "
    "and cite policy articles inline. No JSON, no YAML, no code blocks, no internal "
    "identifiers other than the claim and policy numbers. When human review is needed, end "
    "with the line `requires_human_review: true`. Use readable section headings in the "
    "selected language, never machine keys such as conditions_or_franchise or next_steps. "
    "Order the content by importance: recommendation and review warnings, next actions, "
    "then reasoning, coverage conditions and supporting sources. Preserve names, filenames "
    "and source quotations verbatim. Respect explicit corrections and negations. Never treat "
    "writing style, typos, abbreviations or fragmented accounts as evidence of fraud or fault. "
    "Keep questions for clarification separate from factual discrepancies. "
)


def _role(text: str, lang: str) -> str:
    return f"{_DEMO_CONTEXT_PREFIX}{text} {_OUTPUT_FORMAT}{lang}"


def _result(
    workflow: str,
    steps: list[tuple[str, str]],
    *,
    context_available: bool = True,
    repair_review: bool = False,
) -> dict[str, Any]:
    needs_review = (
        repair_review
        or not context_available
        or any(_requires_human_review(text) for _, text in steps)
    )
    return {
        "workflow": workflow,
        "status": "needs_review" if needs_review else "completed",
        "steps": [{"agent": agent, "text": text} for agent, text in steps],
        "summary": steps[-1][1] or "No output",
        "plan": workflow_plan(workflow),
    }


# ── Graph executors ──────────────────────────────────────────────

CONTEXT_STEP = "ReadContext"
_RUN_STATE = "workbenchiq.run"


@dataclass(frozen=True)
class _Run:
    """The claim a workflow run works on, with the context read once for every step."""

    app_id: str
    language: str
    persona: str
    context: str = ""
    repair_reference: str = ""
    repair_review: bool = False


@dataclass(frozen=True)
class _Routed:
    """A run and the path the router of a conditional branch chose for it."""

    run: _Run
    route: str
    started: float
    app_md: Any = None
    analysis: dict[str, Any] | None = None


class _ReadContext(Executor):
    """Start of every graph: reads the dossier context once, without any LLM call."""

    def __init__(self, *, customer_history: bool) -> None:
        super().__init__(id=CONTEXT_STEP)
        self._customer_history = customer_history

    @handler
    async def read(self, run: _Run, ctx: WorkflowContext[_Run]) -> None:
        dossier = _read_context(run.app_id, customer_history=self._customer_history)
        if run.persona == "automotive_claims":
            context, (reference, review) = await asyncio.gather(
                dossier, _motor_reference(run.app_id)
            )
            run = replace(run, repair_reference=reference, repair_review=review)
            if context:
                context = f"{reference}\n\n{context}"
        else:
            context = await dossier
        if not context:
            logger.warning("Workflow has no readable context for %s", run.app_id)
        run = replace(run, context=context)
        ctx.set_state(_RUN_STATE, run)
        await ctx.send_message(run)


class _AgentStep(Executor):
    """One agent. Inside a routed sub-workflow its result is the sub-workflow output."""

    def __init__(
        self,
        agent: Any,
        name: str,
        task: Callable[[_Run], str],
        *,
        as_output: bool = False,
    ) -> None:
        super().__init__(id=name)
        self._agent = agent
        self._task = task
        self._as_output = as_output

    async def _step(self, run: _Run, started: float, ctx: WorkflowContext) -> None:
        result = await _run_step(
            self._agent,
            _with_context(self._task(run), run.context),
            agent_name=self.id,
            language=run.language,
        )
        result = replace(result, duration_ms=_elapsed_ms(started))
        if self._as_output:
            await ctx.yield_output(result)
        else:
            await ctx.send_message(result)

    @handler
    async def from_run(self, run: _Run, ctx: WorkflowContext[StepResult, StepResult]) -> None:
        await self._step(run, time.perf_counter(), ctx)

    @handler
    async def from_route(
        self, routed: _Routed, ctx: WorkflowContext[StepResult, StepResult]
    ) -> None:
        await self._step(routed.run, routed.started, ctx)


class _Synthesis(Executor):
    """Fan-in target: one agent consolidates every branch, then the run's output."""

    def __init__(
        self, agent: Any, name: str, prompt: Callable[[_Run, list[StepResult]], str]
    ) -> None:
        super().__init__(id=name)
        self._agent = agent
        self._prompt = prompt

    @handler
    async def synthesize(
        self, results: list[StepResult], ctx: WorkflowContext[None, list[StepResult]]
    ) -> None:
        run: _Run = ctx.get_state(_RUN_STATE)
        result = await _run_step(
            self._agent, self._prompt(run, results), agent_name=self.id, language=run.language
        )
        await ctx.yield_output([*results, result])


class _Skip(Executor):
    """A routed branch that does not apply to the claim: a step that says why."""

    def __init__(self, agent_name: str, reason: str) -> None:
        super().__init__(id=f"{agent_name}.{reason}")
        self._agent_name = agent_name
        self._reason = reason

    @handler
    async def skip(self, routed: _Routed, ctx: WorkflowContext[None, StepResult]) -> None:
        logger.info(
            "Workflow step %s skipped for %s: %s",
            self._agent_name,
            routed.run.app_id,
            self._reason,
        )
        text = localized_message(self._reason, routed.run.language)
        await ctx.yield_output(
            StepResult(self._agent_name, text, "skipped", _elapsed_ms(routed.started))
        )


class _FraudRouter(Executor):
    """Fraud evidence route: no photos, a stored analysis still current, or the pipeline."""

    def __init__(self, settings: Settings, agent_name: str) -> None:
        super().__init__(id=f"{agent_name}.route")
        self._settings = settings

    @handler
    async def route(self, run: _Run, ctx: WorkflowContext[_Routed]) -> None:
        started = time.perf_counter()
        app_md = await _load_claim(self._settings, run.app_id)
        analysis = None
        route = fraud_evidence.PIPELINE
        try:
            if app_md is not None and not claim_image_files(app_md):
                route = "fraud_no_photos"
            elif app_md is not None:
                analysis = fraud_evidence.current_fraud_analysis(app_md)
                route = fraud_evidence.STORED if analysis else fraud_evidence.PIPELINE
        except Exception:
            logger.warning("Fraud evidence routing failed for %s", run.app_id, exc_info=True)
        logger.info("Workflow fraud evidence for %s: %s", run.app_id, route)
        await ctx.send_message(_Routed(run, route, started, app_md, analysis))


class _FraudEvidenceStep(Executor):
    """Fraud evidence from the stored analysis or one fraud pipeline run, without an agent.

    A pipeline that outlives the step timeout still stores its result for the fraud panel.
    """

    def __init__(self, settings: Settings, agent_name: str, source: str) -> None:
        super().__init__(id=f"{agent_name}.{source}")
        self._settings = settings
        self._agent_name = agent_name
        self._source = source

    def _evidence(self, routed: _Routed) -> fraud_evidence.FraudEvidence:
        run = routed.run
        if self._source == fraud_evidence.STORED:
            return fraud_evidence.stored_fraud_evidence(
                self._settings, routed.app_md, routed.analysis, run.language
            )
        return fraud_evidence.run_fraud_evidence(self._settings, run.app_id, run.language)

    @handler
    async def collect(self, routed: _Routed, ctx: WorkflowContext[None, StepResult]) -> None:
        name, language = self._agent_name, routed.run.language
        with start_span(
            f"workflow.step {name}",
            {"workbenchiq.workflow.step": name, "workbenchiq.workflow.route": self._source},
        ) as span:
            try:
                evidence = await asyncio.wait_for(
                    asyncio.to_thread(self._evidence, routed), timeout=AGENT_TIMEOUT_SECONDS
                )
                text = fraud_evidence.render_fraud_evidence(evidence, language)
                review = fraud_evidence.needs_review(evidence.analysis)
                result = StepResult(
                    name,
                    text,
                    "needs_review" if review else "completed",
                    _elapsed_ms(routed.started),
                )
                span.set_attribute("workbenchiq.requires_human_review", review)
            except asyncio.TimeoutError:
                logger.warning(
                    "Fraud evidence %s timed out for %s", self._source, routed.run.app_id
                )
                record_span_error(
                    span, f"timed out after {AGENT_TIMEOUT_SECONDS}s", error_type="timeout"
                )
                result = _failed_step(name, language, "timeout", routed.started)
            except Exception as exc:
                logger.exception("Fraud evidence %s failed for %s", self._source, routed.run.app_id)
                record_span_error(span, exc)
                result = _failed_step(name, language, "error", routed.started)
        await ctx.yield_output(result)


class _WebRouter(Executor):
    """Web check route: the agent only when public sources can confirm the declared event."""

    def __init__(self, settings: Settings, agent_name: str) -> None:
        super().__init__(id=f"{agent_name}.route")
        self._settings = settings

    @handler
    async def route(self, run: _Run, ctx: WorkflowContext[_Routed]) -> None:
        started = time.perf_counter()
        app_md = await _load_claim(self._settings, run.app_id)
        route = "agent"
        try:
            if app_md is not None and not web_check_relevant(app_md):
                route = "webiq_not_relevant"
            elif app_md is not None and not claim_search_place(app_md):
                route = "webiq_missing_location"
        except Exception:
            logger.warning("Web check routing failed for %s", run.app_id, exc_info=True)
        logger.info("Workflow web check for %s: %s", run.app_id, route)
        await ctx.send_message(_Routed(run, route, started, app_md))


def _route_is(route: str) -> Callable[[_Routed], bool]:
    return lambda routed: routed.route == route


def _routed_branch(name: str, router: Executor, cases: list[Case | Default]) -> WorkflowExecutor:
    """A branch whose path is chosen by switch-case edges, run as one parent executor."""
    graph = (
        WorkflowBuilder(start_executor=router, name=f"{name}-routing")
        .add_switch_case_edge_group(router, cases)
        .build()
    )
    return WorkflowExecutor(graph, id=name)


def _fraud_branch(settings: Settings, name: str) -> WorkflowExecutor:
    return _routed_branch(
        name,
        _FraudRouter(settings, name),
        [
            Case(condition=_route_is("fraud_no_photos"), target=_Skip(name, "fraud_no_photos")),
            Case(
                condition=_route_is(fraud_evidence.STORED),
                target=_FraudEvidenceStep(settings, name, fraud_evidence.STORED),
            ),
            Default(target=_FraudEvidenceStep(settings, name, fraud_evidence.PIPELINE)),
        ],
    )


def _graph(
    workflow_id: str,
    branches: list[Executor],
    synthesis: _Synthesis,
    *,
    customer_history: bool = False,
) -> Workflow:
    context = _ReadContext(customer_history=customer_history)
    return (
        WorkflowBuilder(
            start_executor=context,
            name=f"prevaiq-{workflow_id}",
            description=WORKFLOWS[workflow_id]["pattern"],
        )
        .add_fan_out_edges(context, branches)
        .add_fan_in_edges(branches, synthesis)
        .build()
    )


def _step_results(data: Any, agent: str) -> list[StepResult]:
    """The StepResult of ``agent`` among an executor's sent messages and yielded outputs."""
    found: list[StepResult] = []
    for item in data if isinstance(data, list) else [data]:
        for candidate in item if isinstance(item, list) else [item]:
            if isinstance(candidate, StepResult) and candidate.agent == agent:
                found.append(candidate)
    return found[-1:]


async def _run_graph(
    workflow_id: str,
    graph: Workflow,
    run: _Run,
    on_event: WorkflowEventCallback | None,
) -> dict[str, Any]:
    """Run a graph and turn its MAF event stream into the UI's live events."""

    async def emit(event: dict[str, Any]) -> None:
        if on_event:
            await on_event(event)

    agents = set(WORKFLOWS[workflow_id]["agents"])
    await emit({"type": "plan", "plan": workflow_plan(workflow_id)})
    steps: list[StepResult] | None = None
    context_available = False
    repair_review = False
    stream = graph.run(run, stream=True)
    async for event in stream:
        executor_id = getattr(event, "executor_id", None)
        if event.type == "executor_invoked" and executor_id == CONTEXT_STEP:
            await emit({"type": "stage", "id": "context", "status": "running"})
        elif event.type == "executor_invoked" and executor_id in agents:
            await emit({"type": "step", "agent": executor_id, "status": "running"})
        elif event.type == "executor_completed" and executor_id == CONTEXT_STEP:
            context_available = any(
                isinstance(message, _Run) and bool(message.context) for message in event.data or []
            )
            repair_review = any(
                isinstance(message, _Run) and message.repair_review for message in event.data or []
            )
            status = "completed" if context_available else "failed"
            await emit({"type": "stage", "id": "context", "status": status})
        elif event.type == "executor_completed" and executor_id in agents:
            for result in _step_results(event.data, executor_id):
                await emit(
                    {
                        "type": "step",
                        "agent": result.agent,
                        "status": result.status,
                        "duration_ms": result.duration_ms,
                    }
                )
        elif event.type == "output":
            steps = event.data
    await stream.get_final_response()
    if not steps:
        raise RuntimeError(f"Workflow {workflow_id} produced no result")
    return _result(
        workflow_id,
        [(step.agent, step.text) for step in steps],
        context_available=context_available,
        repair_review=repair_review,
    )


# ── Workflow definitions ─────────────────────────────────────────


async def create_express_workflow(
    settings: Settings,
    app_id: str,
    persona: str = "habitation_claims",
    language: str = "en",
    on_event: WorkflowEventCallback | None = None,
) -> dict[str, Any]:
    """Express: [Extract ∥ Policy] → Decision, for routine claims."""
    from .tools import search_policies

    lang = language_instruction(require_language(language))
    extract_agent = _cached_agent(
        settings,
        name="ExtractAgent",
        tier="nano",
        instructions=_role(
            "ROLE: Document extraction specialist. From the dossier context provided, "
            "produce a structured summary of the key fields: insured name, claim/application "
            "type, amounts, dates, coverage status, missing fields. Describe only what the "
            f"documents contain. Persona: {persona}.",
            lang,
        ),
    )
    policy_agent = _cached_agent(
        settings,
        name="PolicyAgent",
        instructions=_role(
            "ROLE: Policy citation specialist. Use search_policies to find the Conditions "
            "Générales articles, exclusions and franchise amounts documented for this claim "
            "type. Cite articles verbatim. Do not decide — only extract what applies.",
            lang,
        ),
        tools=[search_policies],
    )
    decision_agent = _cached_agent(
        settings,
        name="DecisionAgent",
        instructions=_role(
            "ROLE: Underwriting/claims analysis synthesizer. From the extraction, policy "
            "citations and dossier context, produce a STRUCTURED analysis tagged "
            "`documented_recommendation: approve | approve_with_conditions | defer | decline "
            "| review_needed` strictly based on the policy criteria provided. Always include "
            "documented_recommendation, rationale (citing policy articles), "
            "conditions_or_franchise, next_steps. If information is insufficient, use "
            "review_needed and list the missing items. Never refuse.",
            lang,
        ),
    )

    graph = _graph(
        "express",
        [
            _AgentStep(
                extract_agent, "ExtractAgent", lambda run: f"Summarize application {run.app_id}."
            ),
            _AgentStep(
                policy_agent,
                "PolicyAgent",
                lambda run: (
                    "Cite the Conditions Générales articles, exclusions and franchise that "
                    f"apply to application {run.app_id}."
                ),
            ),
        ],
        _Synthesis(
            decision_agent,
            "DecisionAgent",
            lambda run, results: _with_context(
                f"Synthesize the documented analysis for application {run.app_id}.\n\n"
                + _merged(results),
                run.context,
            ),
        ),
    )
    return await _run_graph("express", graph, _Run(app_id, language, persona), on_event)


async def create_complet_workflow(
    settings: Settings,
    app_id: str,
    persona: str = "habitation_claims",
    language: str = "en",
    on_event: WorkflowEventCallback | None = None,
) -> dict[str, Any]:
    """Complet: [Extract ∥ Analysis ∥ Fraud evidence ∥ Policy] → Risk, for complex claims."""
    from .tools import search_policies

    lang = language_instruction(require_language(language))
    extract_agent = _cached_agent(
        settings,
        name="ExtractAgent",
        tier="nano",
        instructions=_role(
            "ROLE: Document extraction specialist. From the dossier context provided, "
            "produce a structured summary: insured, claim/application type, amounts, dates, "
            f"coverage status, missing fields. Persona: {persona}.",
            lang,
        ),
    )
    analysis_agent = _cached_agent(
        settings,
        name="AnalysisAgent",
        instructions=_role(
            "ROLE: Liability and damage analysis specialist. Describe the documented "
            "liability indicators, damage severity and coverage applicability, using "
            "search_policies for policy citations. Analysis only, not a decision.",
            lang,
        ),
        tools=[search_policies],
    )
    policy_agent = _cached_agent(
        settings,
        name="PolicyAgent",
        instructions=_role(
            "ROLE: Policy citation specialist. Use search_policies to identify the documented "
            "coverage, exclusions and franchise for this claim type. Cite articles verbatim.",
            lang,
        ),
        tools=[search_policies],
    )
    risk_agent = _cached_agent(
        settings,
        name="RiskAgent",
        instructions=_role(
            "ROLE: Risk analysis synthesizer. Consolidate the extraction, analysis, "
            "fraud-indicator and policy-citation outputs into: documented_risk_score, "
            "documented_recommendation (approve | approve_with_conditions | defer | decline "
            "| review_needed), rationale citing policy articles, next_steps. If fraud "
            "indicators are HIGH, include SIU referral in next_steps. Never refuse.",
            lang,
        ),
    )

    graph = _graph(
        "complet",
        [
            _AgentStep(
                extract_agent, "ExtractAgent", lambda run: f"Summarize application {run.app_id}."
            ),
            _AgentStep(
                analysis_agent,
                "AnalysisAgent",
                lambda run: (
                    "Analyze documented liability, damage severity and coverage for "
                    f"application {run.app_id}."
                ),
            ),
            _fraud_branch(settings, "FraudAgent"),
            _AgentStep(
                policy_agent,
                "PolicyAgent",
                lambda run: (
                    "Cite the Conditions Générales articles, exclusions and franchise for "
                    f"application {run.app_id}."
                ),
            ),
        ],
        _Synthesis(
            risk_agent,
            "RiskAgent",
            lambda run, results: (
                f"Consolidate the outputs for application {run.app_id} into a structured "
                f"risk analysis.\n\n{run.repair_reference}\n\n{_merged(results)}"
            ),
        ),
        customer_history=True,
    )
    return await _run_graph("complet", graph, _Run(app_id, language, persona), on_event)


async def create_fraud_workflow(
    settings: Settings,
    app_id: str,
    persona: str = "habitation_claims",
    language: str = "en",
    on_event: WorkflowEventCallback | None = None,
) -> dict[str, Any]:
    """Fraude: [Fraud evidence ∥ Web check] → CrossChecker, for SIU investigations."""
    from .tools import resolve_web_tool, search_policies

    lang = language_instruction(require_language(language))
    webintel_instructions = _role(
        "ROLE: Open-source intelligence analyst. Search public sources (Cat-Nat decrees, "
        "weather, Argus pricing, news) relevant to the declared event and cross-reference "
        "them with the dossier. Build each webiq_search query from the dossier: event type + "
        "municipality + date written out, in the language of the local sources: French with "
        "region 'FR' for a claim in France (e.g. 'tempête Bordeaux 27 mars 2026'; 'arrêté "
        "catastrophe naturelle Albi octobre 2025'); region 'CH' for a claim in Switzerland, "
        "in German for German-speaking Switzerland (e.g. 'Unwetter Winterthur 28. August 2026 "
        "Hagel Sturm') or French for Romandie, never a Cat-Nat query (no such regime in "
        "Switzerland). Never put "
        "personal data in a query (names, street addresses, phone numbers, e-mails, policy or "
        "claim numbers). Always cite source URLs. Research only.",
        lang,
    )
    webintel_agent = _cached_agent(
        settings,
        name="WebIntelligence",
        instructions=webintel_instructions,
        tools=[resolve_web_tool(settings)],
    )
    crosscheck_agent = _cached_agent(
        settings,
        name="CrossChecker",
        instructions=_role(
            "ROLE: Fraud-investigation synthesizer. Cross-reference the image analysis with "
            "the web intelligence and the customer history, use search_policies when a "
            "clause matters (category property_casualty_ch for a claim in Switzerland), and "
            "produce: documented_siu_recommendation (REFER | CLEAR | "
            "review_needed), confidence_score, evidence_summary, rationale. Never refuse.",
            lang,
        ),
        tools=[search_policies],
    )

    web_name = "WebIntelligence"
    web_branch = _routed_branch(
        web_name,
        _WebRouter(settings, web_name),
        [
            Case(
                condition=_route_is("agent"),
                target=_AgentStep(
                    webintel_agent,
                    web_name,
                    lambda run: (
                        f"Verify the declared event of application {run.app_id} against "
                        "public sources."
                    ),
                    as_output=True,
                ),
            ),
            Case(
                condition=_route_is("webiq_missing_location"),
                target=_Skip(web_name, "webiq_missing_location"),
            ),
            Default(target=_Skip(web_name, "webiq_not_relevant")),
        ],
    )
    graph = _graph(
        "fraude",
        [_fraud_branch(settings, "FraudDetector"), web_branch],
        _Synthesis(
            crosscheck_agent,
            "CrossChecker",
            lambda run, results: _with_context(
                f"Produce the SIU recommendation for application {run.app_id}.\n\n"
                + _merged(results),
                run.context,
            ),
        ),
        customer_history=True,
    )
    return await _run_graph("fraude", graph, _Run(app_id, language, persona), on_event)


# ── Workflow registry ────────────────────────────────────────────

WORKFLOWS = {
    "express": {
        "id": "express",
        "name": "Sinistre Express",
        "icon": "⚡",
        "description": "Traitement parallèle rapide pour sinistres courants < 5 000 €",
        "pattern": "[Extract ∥ Policy] → Decision",
        "agents": ["ExtractAgent", "PolicyAgent", "DecisionAgent"],
        "estimated_duration": "~1 min",
    },
    "complet": {
        "id": "complet",
        "name": "Sinistre Complet",
        "icon": "🔍",
        "description": "Analyse complète : extraction, responsabilité, fraude et polices en parallèle",
        "pattern": "[Extract ∥ Analysis ∥ Fraud ∥ Policy] → Risk",
        "agents": ["ExtractAgent", "AnalysisAgent", "FraudAgent", "PolicyAgent", "RiskAgent"],
        "estimated_duration": "~2 min",
    },
    "fraude": {
        "id": "fraude",
        "name": "Investigation Fraude",
        "icon": "🔎",
        "description": "Investigation fraude : analyse photos et veille web en parallèle",
        "pattern": "[Fraud ∥ WebIntel] → CrossCheck → SIU",
        "agents": ["FraudDetector", "WebIntelligence", "CrossChecker"],
        "estimated_duration": "~2 min",
    },
}
