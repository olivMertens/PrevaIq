# Features

PrevaIQ supports insurance workbenches, agents, and demo scenarios for claims, underwriting, and Customer 360.

## Business use cases

### Home claims

- **End-to-end workflow**: email/PDF upload -> Content Understanding extraction -> AI analysis -> fraud checks -> Next Best Action -> payment or escalation.
- **Fraud detection**: GPT-5.4 mini vision checks for image authenticity, web intelligence for Cat-Nat verification, and GPT-5.4 mini reasoning for cross-checks.
- **Dynamic Cat-Nat status**: a confirmed Cat-Nat badge can be updated from public sources such as legislation and weather data.
- **Customer empathy**: emotional score based on contact count, delay, claim type, and customer loyalty.
- **AI communication**: contextual email, SMS, or letter generation with empathetic, standard, or formal tone.
- **Straight-through processing**: automatic settlement when conditions pass, confidence is above 95%, and no fraud signal is found.

### Auto claims

- **Multimodal input**: documents, damage photos, and videos with vision analysis.
- **Damage assessment**: the car, motorcycle and scooter diagrams use the seated driver’s or rider’s left and right. Numbered controls link zones to damage cards, priced lines and, when available, the source photo. A declaration or garage document can identify damage without a photo; it is not visual confirmation. Photos explicitly marked as third-party or with a different registration are excluded from the insured vehicle’s estimate.
- **Repair cost reference**: the AI identifies parts; `app/claims/repair_costs.py` prices them once, in the most specific zone. Separate tariffs cover cars, motorcycles and scooters, with fictional parts, labour, paint, fees, generation and vehicle-value factors. A scooter cannot be billed for a car door. `get_repair_estimate` exposes the same simulated calculation to agents, including VAT (France EUR 20%, Switzerland CHF 8.1%). A quote up to 10% above the reference sets the basis (PAY-001-A); above 10% requires justification (PAY-001-B); above 25% requires an independent appraisal (PAY-001-C). A comparison amount pending review is not a payment.
- **Reading the estimate**: on the diagram and cards, **Already included** means another zone covers all the parts. A partially overlapping zone shows only its own costs. **Not priced** means no repair could be priced for that zone. If there are no priced repairs, the estimate API returns `priced: false` and `settlement`, `quote` and `total_loss` are `null`. The assessment also returns `null` for total damage and recommended payout. A net payout of zero after the deductible is a valid amount.
- **Partial estimates**: unknown or conflicting identity, incompatible parts, unresolved damage and suspected structural damage require review. A motorcycle frame needs inspection, not a guessed replacement price. Other priced work remains visible as a subtotal, without a proposed payment or quote verdict.
- **Damage coding**: Content Understanding and the vision fallback share a vehicle schema. GPT-5.4 nano codes remaining free-text observations against the vehicle’s part vocabulary (`app/claims/damage_coding.py`). Existing part codes bypass this call. The cache key includes vehicle type and damage evidence. Missing parts get at most one more classification within the analysis budget. Existing claims can be coded by `CLAIM_PROFILE_BACKFILL`.
- **Statement comparison**: the fraud check and Ask IQ compare photo observations with the written documents, not with the handler's question or photo captions. The agents distinguish speakers, denials, tentative statements, events told out of order and explicit corrections. They interpret shorthand in context, without using writing quality to infer fraud or liability. A bounded excerpt keeps both the start and the end of long accounts. The optional `declaration_text` parameter on `POST /api/claims/{id}/fraud-analysis` runs a comparison without replacing the saved report or tasks.
- **Constaquick intake**: the Auto Claims home page lists joint accident reports received from the Constaquick app (simulated sends, fictitious people). Each row shows the vehicle, the accident, the `CQ-…` reference, the constat boxes still to complete and the signatures to collect. **Create case** starts the normal extraction and analysis; the case keeps a **Received via Constaquick** banner. A second driver's send can be simulated live, and the inbox flags it as the same accident without linking the cases. See the [architecture note](architecture.md#constaquick-intake-simulated) and the [demo files](../assets/demo-prevaiq/README.md#constaquick-intake).
- **Two policyholders**: in **Analysis & facts → Claim comparison**, the handler selects a second motor claim. The [read-only comparison](development.md#comparing-two-motor-claims) checks the date, time, place and parties before showing original excerpts side by side. It compares movement and contact on each vehicle at the same instant. An unexamined part is neither confirmation nor denial. Try the [Niort collision](../assets/demo-prevaiq/README.md#two-policyholders-one-collision). This does not link cases, assign liability or affect fraud scores.
- **Clarifications**: when ambiguity prevents comparison and there is no established contradiction, `overall_consistent` and `consistency_score` are null. The report lists up to three `clarification_questions` for the policyholder. This creates a verification task, not a fraud referral. Independent contradictions are still shown. A damage area marked `clarification_required` stays unpriced without a coding retry; other confirmed repairs can still contribute to a subtotal.
- **Two vehicles in one frame**: the photo analyzer records the main subject's `DamageAreas` separately from `OtherVehicles`. The fraud check compares both with independent vision observations and shows the separate accounts in the full report. For pricing a shared scene, the main vehicle needs an explicit insured label or a matching readable registration. Unassigned scenes require review; the estimate ignores merged narratives and keeps only attributable observations. Try the [four paired examples](../assets/demo-prevaiq/README.md#two-vehicle-photo-comparisons) without changing the seeded claims.
- **Impact physics**: vision distinguishes the axis of scrapes from deformation direction for each vehicle. The text-only cross-check compares vehicle-relative sides, heights and possible transfers against the reported approach, first contact and any secondary fall. The report and Ask IQ show the reasoning and missing views when provided. A hidden side or a parked position cannot establish a contradiction. `impact_physics` is for supported mechanical incompatibility, not a finding of fraud or liability. The demo guide's top views are hypothetical and never sent to the agent.
- **Key facts provenance**: when the document analyzer extracts no field (for example a photo-only case), the LLM reads the case text and its fields are marked **AI-inferred** instead of a 0% score. Facts the case does not state (amicable report, third party) stay empty.
- **Weather and web checks**: Aurora and Web IQ appear for an auto claim only when the declaration names a weather event (hail, storm, flood, black ice…); Web IQ also covers fire and theft. An ordinary collision shows only the claim location. The decision reads the claim profile below, not keywords.
- **Claim profile**: GPT-5.4 nano codes each claim declaration, in any language, as perils (`collision`, `hail`, `water_damage`, `theft`…) and flags (weather-related, repeat loss, fraud mentioned); a denied condition ("dry road, no rain") is not declared. The same call identifies a claimant's account (`has_statement`), so a motor claim can include an informal message without a prescribed filename. The profile is stored with the hash of the declaration it read and recomputed when the declaration changes. Guarantee labels, coverage tasks, the Cat-Nat task, Aurora, Web IQ and the German Web IQ search terms of Swiss claims all derive from its codes. Without a profile (model unavailable), only the persona's generic guarantee is shown and the auto external checks stay off. Claims analyzed before the profile existed are profiled in the background at startup (`CLAIM_PROFILE_BACKFILL`).
- **Auto fraud checks**: photo authenticity, vehicle valuation checks, and staging detection. Changes to stored structured photo readings invalidate a fingerprinted fraud analysis, even if the file list and Markdown are unchanged.
- **Assisted decision**: the investigation action is enabled when fraud risk exceeds 70%.

### Health claims

- **Medical workbench**: dedicated panels for lab results, allergies, family history, substances, and occupation.
- **Body-system deep dive**: analysis by medical system, such as cardiovascular or respiratory.
- **Multi-page extraction**: Content Understanding extracts data across pages with different layouts.
- **Policy-driven risk analysis**: scoring with policy references and premium recommendations.
- **Anti-hallucination guardrails**: lab values are shown only when explicitly present in source documents.

### Life & health underwriting

- Processes applications, medical records, lab reports, and risk factors.
- Produces structured medical summaries, requirement lists, and policy-cited risk assessments.

### Mortgage underwriting

- **OSFI B-20 compliance**: automatic GDS/TDS/LTV calculations and stress testing.
- **Property deep dive**: comparable property analysis through the dedicated Microsoft Web IQ MCP connection.

### Customer 360

- **Unified view**: cross-persona customer profile with realistic demo profiles.
- **Risk correlations**: cross-product pattern detection.

## Agent Framework

- **In-process agents** run in the API container on Azure OpenAI through the **Responses** API (`OpenAIChatClient`) with `reasoning effort=low`. Set `AGENTS_OPENAI_API=chat_completions` to roll back to Chat Completions.
- **ChatAgent** provides conversational assistance with tools such as `search_policies`, `get_application_summary`, `get_glossary`, `query_fabric_data`, `analyze_image_fraud` and `get_repair_estimate`. UI badges reflect the tools actually called.
- **Web IQ (MCP)** is used when `WEBIQ_API_KEY` is configured through Key Vault. ChatAgent and fraud web-monitoring use Microsoft Web IQ through `webiq_search`; the MCP connection is opened only while the agent searches.
- **AnalysisAgent** performs prompt-based analysis with dynamic section selection.
- **Multi-agent workflows** in `app/agents/workflows.py` are Microsoft Agent Framework `WorkflowBuilder` graphs: Express `[Extract ∥ Policy] -> Decision`, Complete `[Extract ∥ Analysis ∥ Fraud evidence ∥ Policy] -> Risk`, and Fraud `[Fraud evidence ∥ WebIntelligence] -> CrossChecker`. A context executor reads the case once without an LLM, fans out to the branches and the synthesizer fans in; each step has a timeout and branch-level degradation, and streams its own start, end and duration.
- **Conditional branches**: a branch that depends on the claim is a sub-workflow with switch-case edges. Fraud evidence reuses the stored fraud analysis while it still covers the case files and every photo (`source_revision`), otherwise it runs the fraud pipeline once and stores the result like the fraud panel's button; no LLM agent re-calls the fraud tool. Without photos, or for a Web IQ check that does not fit the claim (an auto collision without weather, fire or theft) or lacks a municipality, the step ends **Not applicable** with the reason.
- **HITL learning loop** stores reviewer corrections as few-shot examples in pgvector and injects relevant examples dynamically.
- **Dependencies**: `agent-framework-core>=1.29.0,<2.0` and `agent-framework-openai>=1.19.1,<2.0`. Do not depend on the `agent-framework` metapackage.

## Fraud detection

The anti-fraud pipeline runs four branches in parallel, then merges results with GPT-5.4 mini into a LOW / MODERATE / HIGH score and an SIU recommendation.

```mermaid
flowchart LR
    D["Claim case<br/>photos and declaration"] --> P{"Parallel fan-out"}
    P --> B1["Vision GPT-5.4 mini<br/>compression, lighting, copy-paste, AI textures"]
    P --> B2["Web intelligence<br/>Cat-Nat, weather, official decrees"]
    P --> B3[("Policy RAG and pgvector<br/>coverage and deductibles")]
    P --> B4["GPT-5.4 mini reasoning<br/>declaration versus evidence"]
    B1 --> F["GPT-5.4 mini fusion"]
    B2 --> F
    B3 --> F
    B4 --> F
    F --> R["Risk score<br/>LOW / MODERATE / HIGH<br/>SIU recommendation"]
```

The web-intelligence branch for Cat-Nat, weather, and official decrees uses the dedicated Microsoft Web IQ Streamable HTTP MCP connection (`web`, `news`, and `browse`). It runs only when `WEBIQ_API_KEY` is available; there is no Foundry/Bing fallback. Without that key, the anti-fraud pipeline runs on three branches: Vision, RAG, and reasoning, and chat reports that web search is not configured. Whether a claim needs a Cat-Nat check comes from the claim profile's peril codes (flood, natural disaster), followed by a manual verification task.

## Next Best Action and customer communication

- **Action recommendation**: STP, HITL validation, escalation, or SIU.
- **Confidence score**: percentage plus explicit rationale.
- **AI communication**: contextual email, SMS, or letter generation without Word templates. The agent injects the active brand's insurer contact and never leaks the insured person's contact details.
- **Three tones**: empathetic, standard, and formal.
- **Customer empathy**: emotional score from 0 to 100 based on contacts, delay, loyalty, and claim type.

## Core capabilities

- **Personas**: Life & health underwriting, Health claims, Auto claims, Mortgage underwriting, and Customer 360.
- **Branding**: single active brand, PrevaIQ. `BRAND_NAME` is baked into the Docker image; the multi-brand mechanism and isolated storage path `data/brands/{brand_key}/...` remain in place.
- **Content Understanding GA (2025-11-01)**: custom analyzers with `models.completion` and `models.embedding`, defaulting to `gpt-5.4-mini` and `text-embedding-3-large`, with confidence scoring.
- **MarkItDown ingestion**: local conversion for `.doc`, `.xls`, `.ppt`, `.eml`, `.msg`, `.csv`, `.json`, `.xml`, `.html`, `.md`, and `.txt`, or conversion through Content Understanding.
- **Policy RAG**: pgvector plus hybrid semantic and keyword search over enriched Markdown chunks containing source, analyzer, section, and fields. Policy PDFs are not shipped; put your own files in `assets/pdf/` and run `python scripts/index_pdf_policies.py --force`.
- **Internationalisation**: next-intl EN, FR, and DE resources, with locale-aware print reports and localized derived analysis that preserves source-language OCR evidence.
- **Responsive UI**: optimized for narrow mobile screens and ultra-wide displays.
- **Audit trail**: decision traceability with justification.

## Content Understanding + MarkItDown ingestion

The ingestion router uses Azure Content Understanding GA for PDFs and images when
a usable analyzer is available, and MarkItDown for office documents, email,
CSV/JSON, HTML, Markdown and plain text. Unavailable custom analyzers can lead to
PDF layout plus LLM field extraction or GPT vision for images. Normalized output
retains file/page/backend provenance; LLM-inferred fields are review conditions,
not analyzer-verified confidence.

- **Content Understanding GA API `2025-11-01`**: `app/content_understanding_client.py` provisions custom analyzers through `ensure_custom_analyzer_exists` with `models.completion = gpt-5.4-mini` and `models.embedding = text-embedding-3-large`, unless overridden by environment variables. `infra/deploy.ps1` aligns resource defaults for `prebuilt-analyzer-completion`, `-completion-mini`, and `-embedding`.
- **MarkItDown**: `app/markitdown_pipeline.py` supports `local`, `cu`, and `auto` modes through `MARKITDOWN_MODE`. It is enabled by default with `MARKITDOWN_ENABLED=true`.
- **Bounded fallback**: permanent CU request errors are not retried as transient
  failures; rejected image analyzers are remembered for that run. Optional targeted
  Mistral re-extraction keeps the better result within the stage budget.
- **Vehicle damage photos** (`app/vehicle_photo_analysis.py`): the Content Understanding
  analyzer `autoClaimsImageAnalyzer` and the vision-model fallback return the same schema
  (`AUTOMOTIVE_CLAIMS_IMAGE_FIELD_SCHEMA` in `app/personas.py`). Zones, damage types,
  impact height and force direction are codes from closed lists, in the vehicle's own
  reference frame (driver seated). Left and right are not asked directly: the model reports
  image facts (`FrontInPhoto`, and per damage its `face` and `facePosition`) and
  `orient_fields` derives the vehicle's side from them. The flank shown is the one on
  the side the front points to, and the corner of the front or rear face next to it is on
  the same side. Content Understanding also reports `FlankInPhoto`, where the flank lies
  next to the visible end face: when it contradicts `FrontInPhoto` (`sides_contradict`),
  that photo alone is read once more by the vision model, whose reading is kept
  (`sides_reread_by` in the extraction provenance). The fraud photo reading (phase 1)
  reports the same facts as `FrontInPhoto`, `face` and `facePosition`. Each photo page
  keeps its reading as `image_analysis`;
  the reading feeds the damage diagram (zones linked to their photo), the chat tools and
  the fraud declaration cross-check as a second, independent reading. Photo fields stay
  out of the case Key Facts. Images carry no confidence score.
- **Measured on the three demo photos**: Content Understanding found the damaged zone,
  impact height and force direction more reliably than a direct vision call.
- **Sides, measured on seven demo photos, two runs each**: asked directly, Content
  Understanding, the vision fallback and the fraud reading mirrored front and three-quarter
  views (Niort's rear-right corner read rear left on every run). With the image facts, the
  main vehicle's side was right in 24 of 24 extraction readings and 14 of 14 fraud readings.
  On the corrected Constaquick `degats-a.jpg`, though, Content Understanding put the
  Clio's front on the wrong side in 2 of 3 readings and its flank on Niort's: each time its
  two facts contradicted each other. With the check and the vision re-read, the main
  vehicle's side was right in 14 of 14 readings (Niort and the Issy overview re-read).
  Other vehicles stay less reliable: the red car of Chauray came out front left instead of
  front right in both readings.
  The fraud reading runs at medium effort: low effort got the facts wrong in 2 of 21 readings.

## Souscr'IA connector

The connector is a read-only bridge to the **Souscr'IA** acquisition app. When a case arrives through handoff with `external_reference = <Souscr'IA thread_id>`, PrevaIQ can read the live lead context in real time: security and compliance alerts, fraud-suspicion signals, and the client card.

- **Client**: `app/souscria_mcp_client.py`, JSON-RPC 2.0 over MCP Streamable HTTP (`POST {SOUSCRIA_MCP_URL}/scout/mcp`), Bearer auth with a `service` role, and no new dependency beyond `requests`.
- **Integration**: `GET /api/applications/{id}` adds `souscria_context` when `external_reference` looks like a Souscr'IA thread id (`t-...`). It is non-blocking and degrades gracefully if Souscr'IA is unavailable.
- **Guide**: see [Souscr'IA MCP connector](souscria-mcp-connector.md).

## Internationalisation

- The frontend uses next-intl with English (default), French, German and Swiss
  German (`de-CH`). The language menu stores the choice in a `locale` cookie.
- User-facing strings must go through `useTranslations()`; no hardcoded UI text.
- Message catalogs are `frontend/messages/en.json`, `fr.json` and `de.json`.
  Swiss German derives from the German catalog with Swiss orthography.
- Localized analysis is a cached projection with translated display labels and
  prose; original documents/OCR and canonical coded field names are not rewritten.
- Print reports and exports use locale-aware date, number, and currency formatting.

## HITL corrections and learning scenario

### Step 1: ask without corrections

1. Open PrevaIQ and select a home-claim case.
2. Open Ask IQ and turn **manager corrections** off.
3. Ask whether damaged wine bottles stored in a basement are reimbursed.
4. The baseline answer may incorrectly recommend full reimbursement.

### Step 2: correct with feedback

1. Downvote the answer.
2. Enter a correction stating that basement goods are capped by the contract, valuable objects may require an endorsement, and fine wines require expert appraisal.
3. Submit the feedback. It is stored in `workbenchiq.feedback_events` with `agent_type = 'chat_agent'`, `feedback_type = 'correction'`, and `routing_target = 'foundry'` from trigger `trg_feedback_routing`.

### Step 3: verify in Fabric IQ

1. Open the Fabric Portal and your Fabric workspace, then inspect table `feedback_events`.
2. The correction is visible through PostgreSQL to OneLake mirroring.
3. Ask the Data Agent for the latest correction to confirm NL-to-SQL access.

### Step 4: verify learning on a similar case

1. Open another home-claim case with basement-stored goods.
2. Turn **manager corrections** on.
3. Ask a similar reimbursement question.
4. The answer should cite the basement-goods cap, endorsement requirement, and expert appraisal recommendation.

```mermaid
flowchart LR
    A["Reviewer feedback"] --> B[("PostgreSQL feedback_events")]
    B -->|"1536d embedding"| C[("few_shot_store pgvector")]
    C -->|"get_relevant_few_shots cosine >= 0.80"| D["ChatAgent system prompt"]
    B -.->|"Near real-time mirroring"| E[("Fabric OneLake")]
    E --> F["Data Agent NL-to-SQL"]
```

- **Mirroring**: `pg-prevaiq-demo` PostgreSQL to OneLake near real time.
- **Vectorization**: `text-embedding-3-small` with 1536 dimensions through `EmbeddingService`.
- **Injection**: `get_relevant_few_shots(query, persona, agent_type, top_k=3, threshold=0.80)`.
- **UI toggle**: `ChatDrawer.tsx` sends `useCorrections` to the backend.

## Available workbenches

| Persona | Status | Description |
|---------|--------|-------------|
| **Life & Health Underwriting** | Active | Life insurance underwriting for applications, medical records, lab results, and risk assessment |
| **Health Claims** | Active | Health insurance claims for eligibility verification, medical necessity review, and benefits adjudication |
| **Auto Claims** | Active | Multimodal vehicle claims with damage assessment, liability, and fraud detection over images, videos, and documents |
| **Mortgage Underwriting** | Active | Canadian residential mortgage assessment with OSFI B-20 compliance, GDS/TDS/LTV calculations, and stress testing |
| **Customer 360** | Active | Cross-persona customer journey timeline, risk correlations, and persona summary cards |
