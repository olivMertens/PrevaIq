# Architecture

![PrevaIQ Azure overview](architecture/prevaiq-architecture.png)

Editable sources and exports are in [docs/architecture/](architecture/) (`.drawio` is the
source of truth, with standalone `.svg` and `.png` exports). MAF agents run inside the
API, not as invented hosted Agent Service instances. The overview distinguishes
public/TLS PostgreSQL, Search and Foundry from private application Blob and Key Vault
access. The API calls Microsoft Web IQ directly through Streamable HTTP MCP; its
credential remains in Key Vault. The location service geocodes once with Nominatim,
while the browser loads map tiles. Fabric is explicitly conditional.

The [Aurora integration contract](architecture/prevaiq-aurora-runtime.png) shows
required real-mode control and file paths, not proof of live serving. Explicit
simulation uses the separate local flow below, without calling that endpoint or
weather exchange. Saved results remain readable without acquiring a configuration
write lease, and full re-analysis preserves both real and synthetic evidence plus
the recorded human decision. Configuration writes use a bounded 15-second lease.
The [editable real-mode source](architecture/prevaiq-aurora-runtime.drawio) and
[standalone SVG](architecture/prevaiq-aurora-runtime.svg) describe the same contract.
The dated model-recovery experiment below is separate evidence, not a current
availability claim. Neither a saved forecast nor an application health check
establishes live model readiness.

![Aurora shared-capacity recovery experiment](architecture/prevaiq-aurora-recovery.png)

The [editable recovery view](architecture/prevaiq-aurora-recovery.drawio) and
[standalone SVG](architecture/prevaiq-aurora-recovery.svg) record the verified
2026-11-08 experiment in `rg-prevaiq-demo`, Sweden Central. A classic Hub-based
project recovered Aurora-1.5 v2 on one `Standard_NC24ads_A100_v4` instance through
temporary shared capacity. Azure reports automatic deletion on
**2026-11-15 13:30:57 UTC**. The displayed USD 4.78/hour rate is a billed-compute
reference, not a free trial or a spending cap.

The existing VNet-connected bootstrap job exercised the deployed task/Blob adapter
without changing its persistent definition or the application image. It copied
weather-only ERA5 data to the isolated authenticated Storage and produced six
NetCDF outputs and six hourly points in **62.6 seconds**. Initial conditions are
**2026-08-28 06:00 UTC**, so this is historical evidence, not live weather.
The model key stays in the isolated vault with secret-scoped read access;
anonymous Blob and Shared Key access remain disabled. Only the four experimental
resources have the explicitly approved public-network policy exception. Existing
business Storage and Key Vault remain private. No customer documents or claim
records were changed, and expert review remains mandatory.

## Explicit Aurora demo simulation

![Synthetic Aurora demonstration flow](architecture/prevaiq-aurora-simulation.png)

The [editable source](architecture/prevaiq-aurora-simulation.drawio) and
[self-contained SVG](architecture/prevaiq-aurora-simulation.svg) show application
components, not additional Azure services. Simulation is **off by default** and
never a fallback for a failed inference. An administrator opens **Admin → Aurora**,
authorizes synthetic demo results, chooses chocolate workshop, watch manufacture
or wine cellar, then selects **Save and validate mode** in that same compact card.
The server validates
both 6- and 12-hour scenarios and records the trusted administrator and timestamp.
**Test simulation** checks the local contract; **Test real Azure connection**
still runs the actual dependency checks, without changing modes.

The dossier's **Weather and map** view can then produce hourly charts, timelines,
KPIs and advisory actions without contacting the model or weather Blob Storage.
The application API and dossier/configuration storage must still be available.
Every result carries `source=demo_simulation`, `synthetic=true`, a scenario/version,
and human-review requirements. No ERA5 input or NetCDF artifact is fabricated.
Dates belong to the selected synthetic scenario, not current observed weather.

Synthetic results use `llm_outputs.aurora_demo`; real evidence stays in
`llm_outputs.aurora`. The overview and read-only agent context select the active
mode explicitly and do not generate new weather automatically. Synthetic scenarios
are not evidence of the loss, fraud, coverage or payment. Disable simulation and
save to return to the real configuration and its saved evidence, including genuine
unavailable/expired states. Switching to simulation **does not stop GPU billing**.
Demo/simulation labels, consent, audit and mode-switching instructions are
restricted to **Admin → Aurora**. Customer weather panels, summaries, charts,
timelines and source captions use neutral weather-outlook wording; they do not
display raw synthetic provider/model identifiers or claim successful Azure
inference. The saved API provenance and the agent context retain the explicit
synthetic source. Expert review and non-observation limits remain visible.
The customer demo guide describes the weather-outlook actions, while technical
mode instructions live in the administrator guide. EN/FR/DE are synchronized;
existing demo files, photos, manifests and selection paths are unchanged.

The customer card has one compact primary action in its header (minimum 44 px
target), shared by initial generation and refresh. Three first-level indicators
show maximum gust in km/h (with the original m/s), cumulative rain in mm, and
the reported loss date against the returned hourly window. A day overlap is
explicitly distinguished from an exact timestamp match; missing/invalid dates
and outside-window results never imply causal confirmation. Roof/facade and
water-entry checks are prompts for the handler, not damage findings. The
overview's **Review weather** action opens the existing panel without triggering
inference. Charts, timing, provenance and case actions remain separate detail tabs
inside a disclosure collapsed by default, keeping the initial card short.

Icons preserve their Microsoft service identity and colors; custom/external services
use labeled rectangles without substitute Microsoft logos. Verified asset URLs and
hashes are recorded in [icon provenance](architecture/icon-sources.json).
Regenerate the overview and integration views with `python scripts/render_architecture_diagrams.py` using
draw.io and the temporary `@resvg/resvg-js` rasterizer; pass `--resvg-module` if it
is installed outside the project dependencies. Pass
`docs/architecture/prevaiq-aurora-recovery.drawio` or
`docs/architecture/prevaiq-aurora-simulation.drawio` explicitly to regenerate
the corresponding separate view. Geometry validation is available
with `--check-only`. Diagrams follow the
[architecture authoring skill](../.github/skills/architecture-diagram-author/SKILL.md).

```mermaid
flowchart TB
    subgraph UI["Next.js 16 UI (React 19 + Tailwind + next-intl EN/FR/DE/DE-CH)"]
        P1["Life & health underwriting"]
        P2["Home / Auto / Health claims"]
        P3["Mortgage underwriting"]
        P4["Customer 360"]
    end

    UI -->|"Server-side proxy injects x-api-key"| API

    subgraph API["FastAPI (Python 3.12) + Microsoft Agent Framework 1.24"]
        Brand["Brand resolver<br/>BRAND_NAME baked"]
        Persona["Persona engine"]
        Prompts["Prompt catalog<br/>policies and agents"]
        Storage["Storage manager<br/>data/brands/{brand}/..."]
        Claims["Claims engine<br/>policy lookup, NBA, fraud"]
        RAG["RAG repository"]
        MD["MarkItDown<br/>local office/email conversion"]
        Aurora["Aurora adapter<br/>task/Blob protocol<br/>advisory decision support"]
        DemoWeather["Explicit synthetic weather<br/>admin-authorized local scenario<br/>no model or weather Blob call"]
    end

    API --> Azure

    subgraph Azure["Azure AI Services"]
        CU["Content Understanding GA<br/>2025-11-01<br/>models.completion: gpt-5.4-mini<br/>models.embedding: text-embedding-3-large"]
        OAI["Azure OpenAI<br/>GPT-5.4 mini and GPT-5.4 nano<br/>embeddings"]
        AUR["Aurora-v1p5 custom model<br/>managed real-time endpoint<br/>optional / readiness required"]
    end

    API --> Data
    Aurora -->|"Real mode only"| AUR
    Aurora -->|"Explicit simulation mode only"| DemoWeather

    subgraph Data["Azure Data Services"]
        PG[("Azure PostgreSQL Flexible Server<br/>pgvector HNSW and pg_trgm GIN<br/>policy chunks and few_shot_store")]
        Blob[("Azure Blob Storage<br/>per-brand prefix / versioning<br/>7-day soft delete / 30-day old versions")]
    end

    API --> Monitor["Application Insights / Log Analytics<br/>incoming requests + stage spans<br/>5xx and failed-analysis alerts"]

```

## Data flow

### Microsoft colleague access

![Microsoft colleague access and approval](architecture/prevaiq-access.png)

[Editable source](architecture/prevaiq-access.drawio) and [standalone SVG](architecture/prevaiq-access.svg).
This separate, icon-free schematic uses labeled rectangles, not substitute product logos; the existing Azure overview remains focused on document processing. Regenerate both exports with `python scripts/render_access_diagram.py`.

The dedicated organizational Entra application authenticates Microsoft colleagues and authorized technical demo accounts. The callback validates the explicit corporate/sandbox tenant allowlist before administrator recognition, requests or sessions. An explicitly allowlisted administrator bypasses user approval; a technical account name alone grants no role. The API saves pending user requests in per-brand Blob Storage with a cross-replica lease, then submits one bounded ACS Email notification through managed identity. Notification failure never removes the request. Administrators review applicant email and approve/refuse in the existing dashboard. A new approval or preauthorization is persisted before sending a confirmation to the applicant with the administrator copied; its submission status is tracked separately. Both emails include simple HTML, a navigation button, the administrator contact and a plain-text fallback. Repeated approvals do not resend, and email failure never revokes access. Provider acceptance is not confirmed inbox delivery; sign-in blocked before callback cannot create a request. See [deployment configuration](deployment.md#microsoft-colleague-access-and-administrator-email).

```mermaid
flowchart LR
    U["Upload"] --> R{"Routing"}
    R -->|"PDF / images"| CU["Content Understanding GA<br/>usable analyzer"]
    R -->|".doc .xls .eml .msg .csv .json .html .md"| MD["MarkItDown<br/>layout-aware Markdown"]
    CU --> N["Normalized fields + provenance<br/>analyzer confidence when available"]
    CU -->|"Unavailable / rejected analyzer"| F["PDF: layout + LLM fields<br/>Image: GPT vision<br/>explicit review required"]
    F --> N
    MD --> N
    N --> A["Agent Framework<br/>GPT-5.4 mini / nano<br/>with tool calling"]
    A --> RAG[("pgvector RAG<br/>policies and few-shot")]
    RAG --> A
    A --> H["Human review<br/>HITL and audit trail"]
    H -.->|"feedback"| RAG
```

## Controlled orchestration

![Controlled orchestration](architecture/prevaiq-orchestration.png)

The pipeline is extraction -> targeted bounded re-extraction -> validation -> analysis -> human review, with no open-ended agent loop (`app/orchestration.py`).

[Editable source](architecture/prevaiq-orchestration.drawio) and
[self-contained SVG](architecture/prevaiq-orchestration.svg). Boxes describe
in-process stages, not additional hosted agents or queue services.

- **Explicit budgets** per stage (`StageBudget`): wall-clock time through `EXTRACTION_BUDGET_SECONDS` and `ANALYSIS_BUDGET_SECONDS`, analysis tokens through `ANALYSIS_TOKEN_BUDGET`, and re-extractions through `MAX_REEXTRACTIONS`. Exhausted budgets skip remaining files or sections instead of restarting loops.
- **Bounded parallelism**: up to 4 files are extracted at once (`EXTRACTION_MAX_WORKERS`); pages are merged in upload order with continuous page numbers. The analysis prompts of every section share one pool of 4: the time and token budgets are checked before each prompt and usage is charged under a lock, so a spent budget stops the next prompts. The first image sent to an unconfirmed analyzer runs alone, so a rejected analyzer is called only once.
- **Targeted re-extraction** applies only to documents whose quality score is below `REEXTRACTION_QUALITY_THRESHOLD`, at most once per file, using Mistral Document AI. The best result is kept.
- **Permanent request errors fail fast**: non-retryable Content Understanding 4xx responses do not consume repeated service retries. A rejected image analyzer is remembered for that extraction run; subsequent affected images use the explicit GPT vision fallback rather than a non-executable base analyzer. The vehicle photo analyzer is created or replaced by the API when its schema version changes; a failed attempt is retried at most every 10 minutes per replica.
- **Executable prompts only**: `analysis_steps()` excludes catalog metadata and persona `system` descriptions. A description is not submitted as a JSON analysis task.
- **Validation** produces review reasons for extraction quality, average confidence below `REVIEW_CONFIDENCE_THRESHOLD`, LLM-extracted fields, composite documents, analysis errors, and exhausted budgets. Motor claims also record `motor_estimate` with the evidence, inspection, quote or valuation checks that require a handler.
- **Human review** uses `orchestration.review.status`: `needs_review`, `auto_ok`, or `reviewed` after `PUT /api/applications/{id}/decision`. The stage trace exposes duration, tokens, re-extractions, and skipped items in `GET /api/applications/{id}` and in the AI pipeline banner.
- **Non-analysis outputs survive re-analysis**: `decision`, `aurora` and `aurora_demo` are preserved while the analysis sections are replaced. Reading weather context does not trigger a new forecast.

Jobs, progress and execution concurrency are still process-local. Stage budgets and
saved dossier metadata do not constitute a durable distributed job queue.

## API decisions

![API decisions](architecture/prevaiq-api-endpoints.png)

Ask IQ keeps the existing workflow POST and JSON result contract. Requests with
`stream: true` receive SSE plan, context-stage and per-agent lifecycle events,
followed by a terminal result or explicit error. The Next.js proxy forwards events
without buffering. Each workflow is a Microsoft Agent Framework `WorkflowBuilder`
graph built per run: a context executor fans out to independent branches and the
synthesizer fans in once all of them have finished; the SSE events come from the
graph's own executor events, so no timer invents agent progress. Conditional
branches (fraud evidence, Web IQ check) are sub-workflows with switch-case edges
and can end `skipped` with a localized reason. Disconnects cancel the producer.
Human approval stays in the decision bar; the graphs do not pause for
`request_info`, and runs are not checkpointed for resumption.
The UI shows the recommendation first, then the actual execution plan and agent
findings, with unavailable context or branches flagged for human review.
For motor claims the context step reads the deterministic repair reference in
parallel with the dossier. Express, Complete and Fraud Investigation share this
evidence without an extra model branch. A required motor review survives even
if the synthesizer recommends approval.

Cross-claim comparison is a separate, explicit [read-only request](development.md#comparing-two-motor-claims),
not an agent workflow or an automatic search across customers. The server numbers
bounded excerpts of the two written records and asks for separate accounts and
passage references in one JSON response. It checks the incident anchors and
reciprocal identities before comparing motion, contact and component inspections
by vehicle. It resolves quotations from the source text rather than model prose.
No result is written to either claim, decision, fraud report or correspondence.

| Usage | API | Endpoint |
|-------|-----|----------|
| JSON analysis prompts and field extraction (`app/openai_client.py`) | Chat Completions, retained | `AZURE_OPENAI_ENDPOINT` |
| Claim profile: declared perils and flags of a claim (`app/claim_profile.py`) | Chat Completions JSON on the nano deployment | `AZURE_OPENAI_ENDPOINT` |
| Damage coding: zone, part and damage-type codes of free-text motor damage areas (`app/claims/damage_coding.py`) | Chat Completions JSON on the nano deployment | `AZURE_OPENAI_ENDPOINT` |
| Two motor statements selected by the handler (`app/claims/statement_comparison.py`) | Chat Completions JSON, written evidence only | `AZURE_OPENAI_ENDPOINT` |
| Microsoft Agent Framework agents for chat and workflows | Responses through `OpenAIChatClient`, with rollback `AGENTS_OPENAI_API=chat_completions` | `AZURE_OPENAI_ENDPOINT` |
| Optional Auto chat intent routing | Azure OpenAI v1 Decisions `choice`, not an insurance decision | `AZURE_OPENAI_ENDPOINT` |
| Optional configured Foundry agents, distinct from the direct Web IQ MCP tool | Responses `agent_reference` through `AIProjectClient`; unavailable integrations stay unconfigured | `FOUNDRY_PROJECT_ENDPOINT` (`settings.foundry`) |
| Document extraction | Content Understanding GA `2025-11-01` | `AZURE_CONTENT_UNDERSTANDING_ENDPOINT` |
| Aurora weather forecasting for property-claim decision support | Custom task messages plus NetCDF files over Blob Storage; deterministic by default | `AURORA_FOUNDRY_ENDPOINT` and the configured private task container; application I/O uses managed identity and Aurora receives a short-lived delegated SAS |

The API/UI contract stays stable during migration: `application_to_dict` keys are pinned by `tests/test_orchestration.py::test_application_contract_keys_are_stable`. Additions are allowed; removals are not.

Saved Aurora evidence follows the existing dossier-metadata path, not a second model
call. `get_application_summary` embeds a validated temporal/KPI context and the chat,
analysis and case-metrics agents expose the read-only `get_weather_evidence` tool.
The dossier GET returns the same context for the overview and weather tabs. This adds
no service, network path or automatic inference loop: new forecasts remain an explicit
bounded POST, separately gated by generation availability. Stored historical results
cannot predict present weather, distant dates or seasonal climate.

The automotive overview shows weather evidence only when the declaration names a
weather event (hail, storm, flood, black ice, rain…) and a saved forecast or
retrieval error exists. Without such an event, the auto weather view becomes
**Claim location** with no Aurora tab, and Web IQ is neither offered nor run
unless the declaration names a weather event, a fire or a theft
(`app/claim_checks.py`, exposed as `external_checks` by `application_to_dict`).
Web IQ searches the claim municipality: a postcode, the `Ville` field, or the town
ending a place written without postcode. Without one, the Web IQ tab asks for a
document stating it instead of offering a run that would be skipped. Initial
document flags can recommend
the fraud workflow; they are not a fraud finding or a referral to investigators.
Auto coverage and third-party tasks use motor terms, including when reading
older property-labeled cases. Client 360 links an unlinked auto case only to a
unique matching full insured name, not a driver, title or partial name. For a
Constaquick demonstration, import the simulated report with the insured's name
and verify the policy and vehicle in Client 360 before confirming any ambiguous
match.

### Constaquick intake (simulated)

The Auto Claims home page lists **Received declarations**: joint accident reports
sent from the Constaquick mobile app to the fictitious insurer PrevaIQ Assurances
(`ConstaquickInbox`, files in `frontend/public/demo/constaquick/`). The PDFs and the
acknowledgement data come from Constaquick's own `POST /api/envoi`, run locally
without Azure by `scripts/generate_constaquick_envois.py`. One send ("live") arrives
only when the presenter clicks **Simulate … send**. **Create case** uploads the PDF and
photos through the normal `POST /api/applications` with an `intake` form field
(channel, `CQ-…` reference, send time, acknowledgement number, constat boxes still to
complete, signatures to collect). `app/intake.py` validates it and always stores
`simulated: true`; `application_to_dict` returns it and the case shows a
**Received via Constaquick** banner. The inbox flags two sends of the same accident
(same date, each naming the other's plate) but does not link cases: the drivers are
compared with the read-only claim comparison. There is no network link between the
two applications.

### Agent transport and decision routing

The [Agent Framework harness](https://learn.microsoft.com/agent-framework/concepts/harness)
runs inside the API. This is not a migration to a hosted agent. Existing model
aliases and dated transport remain the baseline. `AGENTS_OPENAI_TRANSPORT=v1`
uses [Azure OpenAI v1](https://learn.microsoft.com/azure/foundry/openai/api-version-lifecycle)
with the resource root, deployment alias and a renewable Entra token or API key.
This is independent of Responses vs Chat Completions; direct JSON, fraud vision,
embeddings and Content Understanding calls do not change.

For an isolated trial, set the following in a separate shell before starting
any application process. The command makes eight billable calls with synthetic
FR/EN/DE inputs, not stored cases. It exits nonzero on any error or wrong route.

```powershell
$env:AGENTS_OPENAI_TRANSPORT = "v1"
$env:AZURE_OPENAI_DECISIONS_DEPLOYMENT = "<existing-gpt-6-luna-alias>"
uv run --python 3.12 python -m scripts.eval_decisions
```

The [Decisions API](https://learn.microsoft.com/azure/foundry/openai/how-to/decisions)
uses `/openai/v1/decisions` and an ordered answer list. Do not substitute
[Microsoft-Decision-1.1](https://learn.microsoft.com/azure/foundry/foundry-models/how-to/use-foundry-models-microsoft-decision):
it uses a different provider and question schema. In the app, enabling this
option sends only the current Auto message (up to 2,000 characters; it may
contain personal data), not attachments, dossier context or history. Explicit
modes bypass it. Photo keywords alone do not select a fraud investigation.
A single call has a three-second budget and no retry. The specialized routes
are `policy`, `analysis` and `fraud`;
confidence below 0.85, ambiguity, refusal or service errors retain the existing
Auto agent. This threshold is a trial setting, not a calibrated risk score.
Unset the deployment to disable routing; unset the transport to roll back.

Following the [Foundry model selection guidance](https://devblogs.microsoft.com/foundry/build-2026-foundry-models/)
and [fixed-harness comparison](https://techcommunity.microsoft.com/blog/azure-ai-foundry-blog/same-harness-new-model-how-microsoft-decision-1-1-improved-our-agent%E2%80%99s-decisions/4577926),
compare candidates on identical inputs before promotion. The pipeline harness
below measures document workflows, not interactive Decisions. Use non-sensitive
variant names. Reports omit override values and raw errors; failed cases set a
nonzero exit code. Local storage isolation does not disable cloud inference.

## Observability and recovery

- The constructed FastAPI instance is explicitly instrumented for incoming
  `AppRequests`, alongside agent/stage spans, dependencies, traces and exceptions.
- Analysis failures emit one aggregate warning,
  `Analysis steps failed for application <id>: <steps>`. The paired Bicep/Terraform
  alerts match that warning and API HTTP 5xx in the shared Log Analytics workspace.
  Their default evaluation frequency and lookback are 15 minutes. Email delivery
  requires the optional configured action-group recipient.
- Business Blob Storage enables versioning, 7-day blob/container soft delete and
  lifecycle deletion of previous versions after 30 days. Current versions are not
  deleted by that lifecycle rule. These controls do not establish that a restore
  drill or a separate backup has been completed.

See [deployment](deployment.md) for standalone alert rollout, recovery settings and
the mandatory image-deployment script. These controls do not imply that GitHub OIDC
or production readiness has been completed.

## Evaluation before rollout

`scripts/eval_pipeline.py` runs the reference set in `tests/fixtures/eval/manifest.json` for each variant and compares it to the first variant, which is the baseline.

| Metric | Definition |
|--------|------------|
| `quality` | Share of expected values present in extracted Markdown |
| `completeness` | Share of expected values captured as structured fields |
| `citations` | Share of expected references present in the analysis or workflow |
| `extraction_s`, `analysis_s`, `workflow_s` | Latency by stage |
| `tokens`, `cost` | Analysis tokens and cost, using `tests/fixtures/eval/prices.json` after prices are filled in |

```bash
python scripts/eval_pipeline.py \
  --variant baseline \
  --variant chat_completions:AGENTS_OPENAI_API=chat_completions \
  --workflow express
```

Reports are written to `.tmp/eval/<timestamp>/` as `results.json` and `summary.md`. A variant rolls out only if quality, completeness, and citations are at least baseline, and latency, tokens, and cost stay within the agreed tolerance. The script calls real Azure services and can incur cost.
