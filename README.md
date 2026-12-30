<div align="center">

# PrevaIQ

### Agentic workbench for insurance claims and underwriting

[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![Next.js](https://img.shields.io/badge/Next.js-16-black.svg)](frontend/README.md)
[![Content Understanding GA](https://img.shields.io/badge/Content%20Understanding-2025--11--01%20GA-0078D4.svg)](docs/features.md#content-understanding--markitdown-ingestion)
[![Agent Framework](https://img.shields.io/badge/Microsoft-Agent%20Framework%201.29-6366f1.svg)](docs/features.md#agent-framework)
[![i18n](https://img.shields.io/badge/i18n-EN%20%C2%B7%20FR%20%C2%B7%20DE%20%C2%B7%20DE--CH-blue.svg)](docs/features.md#internationalisation)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English](#overview) · [Français](#en-français)

</div>

## Overview

**PrevaIQ** helps an insurance case handler process a file end to end: document extraction (Azure AI Content Understanding, MarkItDown), analysis by Microsoft Agent Framework agents on Azure OpenAI (GPT-5.4 mini / nano), fraud detection, a recommended next action, and a traceable human decision.

Five workbenches: **Property claims** (home / business), **Auto claims**, **Health claims**, **Life & health underwriting** and **Mortgage underwriting**, plus a **Customer 360** view.

> [!NOTE]
> PrevaIQ is a demonstration project, not a Microsoft product. The insurer, customers, policies and claims are fictitious. Demo scenarios include French and Swiss documents; the UI supports English, French, German and Swiss German. Source documents keep their original language. Review security, compliance and model behaviour before any production use.

## Demo video

https://github.com/user-attachments/assets/4726f612-a105-43ea-95dd-c199a02d75fa

**[Download the video (MP4, 1080p, ~10 MB)](https://github.com/olivMertens/PrevaIq/raw/refs/heads/main/assets/video/PrevaIQ_demo_EN_1080p.mp4)**

Play the English demo directly in the embedded GitHub video player above. This earlier
recording illustrates the workflow; the screenshots below show the current interface.
The video is kept for documentation only and is excluded from deployment images.

## Screenshots

### Auto claims: from a photo to a review

![Auto Claims overview showing the damaged door, repair estimates and a missing document flagged for review](docs/images/auto.png)

This local UI example uses the [parking-impact photo](assets/demo-prevaiq/automotive-claims/parking-impact/)
and a simulated assessment, not a live model result. The missing repair estimate
is a prompt to check the file, **not a finding of fraud**. The handler can request
evidence, run a separate fraud analysis or record a decision. An ordinary collision
shows the claim location, not Aurora. Weather checks require a declared weather event.

![Reference repair estimate of a BMW 3 Series: parts, labour, paint, VAT, deductible and a garage quote 22% above the reference](docs/images/auto-estimate.png)

Agents identify the insured vehicle and code damage from photos or documents. A
declaration alone is not visual proof. The same [repair API](docs/development.md#standalone-vehicle-simulations)
serves stored claims, Ask IQ and standalone simulations for **cars, motorcycles and
scooters**. It uses fictional rates for parts, labour and fees, accounting for make,
generation, age and market (France EUR, Switzerland CHF). It counts each part once,
checks the garage quote and applies the deductible. The BMW screenshot illustrates
an earlier tariff; it is not the current seed's expected quote variance.

**Already included** means the part is priced in another zone. **Not priced** means
there is insufficient evidence. An incomplete assessment can show a subtotal but
not a payout. Try the [Honda PCX 125](assets/demo-prevaiq/seeded/app-auto-009/)
and [Honda CB500F](assets/demo-prevaiq/seeded/app-auto-010/) demo files: each
contains a declaration and garage quote, without photographs. The first shows a
settled claim; the second needs an independent appraisal.

For a controlled fraud comparison, open **Demo guide → Auto Claims · Two vehicles**.
Choose Niort, Chauray, La Rochelle or Nantes. For each trial, create a new case
with the original PNG and **one** French PDF. Compare a form with the same letter
in text-message style, then A with B in one format. Niort's message C needs a
clarifying question, not a guessed impact side. Compare the observations for each
vehicle before revealing the [answer key](assets/demo-prevaiq/README.md#two-vehicle-photo-comparisons).

To compare **different drivers** instead of alternative versions, open **Demo guide →
Auto Claims · Two policyholders**. Create [two separate Niort claims](assets/demo-prevaiq/README.md#two-policyholders-one-collision)
and use **Analysis & facts → Claim comparison**. Both drivers describe the same
contact areas. Was the Peugeot still moving? Compare their own words without
merging the cases or treating a disagreement as evidence of fraud.

To show how a handler **receives** declarations, open **Demo guide → Auto Claims ·
Constaquick intake**. The Auto Claims home page lists [simulated Constaquick sends](assets/demo-prevaiq/README.md#constaquick-intake):
create Maëlle's case, simulate Luc's send, create his case, then compare them.

<details>
<summary>Try the full scenario: account menu → Demo guide → Auto Claims → Upload documents</summary>

![Demo guide listing the two PDFs and the photo for the parking-impact scenario](docs/images/auto-guide.png)

</details>

### Property claims and Customer 360

These English, light-mode captures show saved fictitious cases. Policy quotations
keep their source language. Some views are cropped to omit account metadata.

| Property claims dashboard | Claim overview and next actions |
|---|---|
| ![Property claims dashboard](docs/images/dashboard.png) | ![Claim with AI summary and recommended actions](docs/images/claim.png) |
| **Multi-branch fraud analysis** | **Ask IQ — agent with tools** |
| ![Fraud analysis with risk score and attention items](docs/images/fraud.png) | ![Agent answer grounded on policy wording](docs/images/chat.png) |
| **Customer 360** | **Admin — explicit weather simulation** |
| ![Customer 360 list with risk levels](docs/images/customers.png) | ![Aurora administration with explicit simulation mode and validation](docs/images/admin.png) |

![Weather and map workspace with saved hourly outlook](docs/images/weather.png)

The weather capture uses the explicitly authorized synthetic scenario. It is not
observed weather, evidence of the loss, or proof of a successful Azure model call.

## What it does

- **Traceable extraction**: Content Understanding GA when a usable analyzer is available, MarkItDown for office formats, and explicit layout/LLM or GPT vision fallbacks. Provenance distinguishes model-inferred fields from analyzer confidence; fallback output requires review.
- **Bounded orchestration**: time, token and re-extraction budgets; only executable prompt steps run, not persona descriptions or metadata. Up to 4 files are extracted and up to 4 analysis prompts run at once. Express, Complete and Fraud Investigation are Microsoft Agent Framework `WorkflowBuilder` graphs whose independent branches run in parallel, with conditional routing and no open-ended agent loop.
- **Optional intent routing**: [Azure OpenAI v1 and Decisions](docs/architecture.md) can route an Auto-mode chat question to policy lookup, analysis or fraud investigation. This requires a separate GPT-6 Luna deployment and is off by default. It does not determine coverage or payment.
- **Fraud detection**: image authenticity, declaration-versus-evidence consistency, policy RAG (pgvector) and optional web checks, merged into a risk score and an SIU recommendation.
- **Assisted decision**: next best action (straight-through, human review, escalation, SIU) with a confidence level and a draft customer message.
- **Human-in-the-loop learning**: handler corrections are embedded and reused as few-shot examples on similar cases.
- **Localized case workspace**: Overview, Evidence, Analysis & facts, Customer, Weather & map and Timeline, with technical views under More. Translated analysis is separate from original OCR evidence.
- **Preserved decisions and weather**: full re-analysis replaces analysis outputs without erasing the recorded decision or saved real/synthetic weather evidence.

### Reliability and current limits

- FastAPI request telemetry, agent/stage spans and failure logs feed Application Insights. Azure Monitor alerts cover API HTTP 5xx and failed analysis steps; email notification requires an action-group recipient.
- Blob protection defaults enable versioning, 7-day blob/container soft delete and 30-day previous-version retention. These are recovery controls, not a substitute for a tested backup/restore procedure.
- Unavailable custom analyzers and LLM-inferred fields remain explicit review conditions. Jobs and progress are still process-local, not a durable distributed queue.
- Some localization gaps remain: the Customer 360 tenure formatter still renders French year/month units in the English locale.
- AI recommendations, fraud signals and weather outlooks are advisory. A handler remains accountable for coverage, escalation and the final decision.

## Architecture

![PrevaIQ Azure overview](docs/architecture/prevaiq-architecture.png)

```mermaid
flowchart LR
    U["Case documents"] --> R{Routing}
    R -->|"PDF / images"| CU["Content Understanding GA<br/>usable analyzer"]
    R -->|".docx .xlsx .eml .msg"| MD["MarkItDown<br/>structured Markdown"]
    CU --> N["Normalized fields + provenance<br/>analyzer confidence when available"]
    CU -->|"Unavailable / rejected analyzer"| F["PDF: layout + LLM fields<br/>Image: GPT vision<br/>explicit review required"]
    F --> N
    MD --> N
    N --> A["Bounded analysis + validation<br/>GPT-5.4 mini / nano"]
    A <--> RAG[("pgvector<br/>policy search")]
    A --> H["Human review / decision<br/>+ audit trail"]
```

The [controlled orchestration view](docs/architecture/prevaiq-orchestration.png)
shows budgets, bounded re-extraction and preserved evidence. See
[Architecture](docs/architecture.md) for editable diagram sources, the real Aurora
task/Blob contract and the separate simulation flow.

## Quick start

Use Python 3.12 and Node.js 24 LTS.

```bash
git clone https://github.com/olivMertens/PrevaIq.git && cd PrevaIq
cp .env.example .env              # set Content Understanding and Azure OpenAI values
uv sync                           # Python dependencies
(cd frontend && npm ci)

uv run python -m uvicorn api_server:app --reload --port 8000   # API → http://localhost:8000/docs
(cd frontend && npm run dev)                                    # UI  → http://localhost:3000
```

Deploy to Azure with Bicep or Terraform, then `infra/deploy.ps1`: see [docs/deployment.md](docs/deployment.md).
For an existing deployment, [compare the running image tags with the public default branch](docs/deployment.md#compare-the-public-source-with-running-images).
This checks Git ancestry, not binary equivalence.

### Validation

```bash
uv run pytest                     # integration tests require explicit opt-in
(cd frontend && npm test)
(cd frontend && npx tsc --noEmit)
```

CI runs the Python and frontend tests in addition to lint/type/build checks.
Model, API or extraction changes also need a comparison with
[`scripts/eval_pipeline.py`](scripts/eval_pipeline.py); unit tests alone do not
establish model quality.

### Weather outlook: real Aurora versus explicit simulation

Aurora 1.5 is a [Microsoft environmental forecasting model](https://www.microsoft.com/en-us/research/blog/aurora-1-5-extending-open-foundation-models-for-weather-and-earth-system-applications/), not a chat model. It
provides optional advisory context in **Weather & map**. The saved outlook exposes
hourly gust, precipitation and temperature, the hazard window, loss-date alignment,
provenance and suggested review actions. Opening a dossier or Ask IQ reads saved
evidence; it does not launch a new forecast.

**Explicit simulation** is an administrator-authorized, off-by-default mode for
the chocolate workshop, watch manufacture and wine-cellar scenarios. It validates
the local 6/12-hour contract without calling a model or weather Blob channel.
Synthetic results carry explicit API provenance in `llm_outputs.aurora_demo`;
real evidence remains separate in `llm_outputs.aurora`. Simulation is **never an
automatic fallback** from failed inference and does not stop a provisioned GPU's
billing.

**Real inference** uses the [official task/Blob
protocol](https://github.com/microsoft/aurora/blob/main/docs/foundry/notes.md),
not Azure OpenAI chat or the separate Azure ML batch-job API. A managed scoring
endpoint, valid NetCDF initial conditions with two history steps, and a private
task channel are required. The app uses managed identity for Blob access and
creates short-lived delegated SAS access for the model. Endpoint authentication
comes from deployment secrets, never browser/admin configuration.

In **Admin > Aurora**, save non-secret configuration and run the real Azure
readiness checks separately from simulation validation. Reads do not acquire a
configuration write lease; configuration updates use a bounded lease. An application
health check, a saved historical forecast or a simulation result does not prove
current model availability. Historical ERA5-based results are not present-day
weather observations.

Benchmark real outputs against an accepted meteorological baseline for the
geography and variables used. No mode may autonomously deny, price, approve or pay
a claim. See [Architecture](docs/architecture.md#explicit-aurora-demo-simulation)
and [Deployment](docs/deployment.md) for mode boundaries and operational setup.

The repository-local
[Aurora skill](.github/skills/msresearch-aurora/SKILL.md) contains the managed
endpoint workflow, input contract, evaluation gate, troubleshooting path, and
upstream Microsoft Research Vibe Kit attribution without vendoring its large
research and sample-data assets.

## Documentation

| Document | Content |
|---|---|
| [Features](docs/features.md) | Use cases per workbench, agents, fraud detection, HITL demo scenario |
| [Architecture](docs/architecture.md) | Diagrams, data flow, bounded orchestration, API choices, evaluation |
| [Deployment](docs/deployment.md) | Bicep / Terraform, Container Apps, identities and roles, private networking, authentication |
| [Configuration](docs/configuration.md) | Environment variables, storage, PostgreSQL RAG, adding a persona, demo data |
| [Development](docs/development.md) | Detailed setup, user guide, project structure, API reference, tests, troubleshooting |
| [Souscr'IA connector](docs/souscria-mcp-connector.md) | Read-only front-office context over MCP |
| [Frontend](frontend/README.md) | Next.js application |

## En français

**PrevaIQ** aide le gestionnaire d'assurance à traiter un dossier de bout en bout : extraction des pièces, analyse par des agents, détection de fraude, action recommandée et décision humaine tracée. L'application couvre les sinistres habitation/entreprise, auto et santé, la souscription vie-santé et hypothécaire, ainsi qu'une vue Client 360.

C'est un projet de démonstration : l'assureur, les clients et les dossiers sont fictifs. L'interface existe en anglais, français, allemand et allemand suisse ; les scénarios incluent des documents français et suisses, conservés dans leur langue d'origine. Les analyses traduites restent distinctes des pièces sources.

La [capture Auto](#auto-claims-from-a-photo-to-a-review) illustre un choc en stationnement avec une photo de démonstration et une évaluation simulée. L’absence de devis appelle une vérification, pas une conclusion de fraude. Pour retrouver les deux PDF et la photo, ouvrez le guide de démo depuis le menu du compte et choisissez le scénario Auto.

Dans **Guide de démonstration → Sinistres Auto · Deux véhicules**, choisissez une ville puis comparez deux dossiers distincts : la même photo avec la déclaration A, puis avec la B. Le corrigé explique l’écart à rechercher dans le rapport fraude.

Pour l’auto, la moto et le scooter, les agents identifient les pièces et l’API applique un barème fictif par type de véhicule, modèle et génération. Les dossiers Honda PCX 125 et CB500F reposent sur une déclaration et un devis, sans photo. Le premier illustre un règlement après franchise, le second une expertise à demander. La capture BMW illustre un barème antérieur.

Les autres captures montrent des dossiers fictifs enregistrés. La météo illustrée est une **simulation explicitement autorisée**, pas une observation ni une inférence Azure attestée. La réanalyse conserve les décisions et les résultats météo. Le routage facultatif des questions par Decisions est désactivé par défaut. La décision finale reste humaine.

La documentation détaillée est en anglais, dans le dossier [docs](docs/).

**[Voir la vidéo de démonstration (en anglais)](#demo-video)** · **[Télécharger la vidéo (MP4, 1080p, ~10 Mo)](https://github.com/olivMertens/PrevaIq/raw/refs/heads/main/assets/video/PrevaIQ_demo_EN_1080p.mp4)**

Le lecteur intégré de la section [Demo video](#demo-video) présente un enregistrement antérieur du parcours ; les captures ci-dessus font référence pour l'interface actuelle. La vidéo est conservée uniquement pour la documentation et n'est pas incluse dans les images déployées.

## License

[MIT](LICENSE)
