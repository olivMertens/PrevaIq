# PrevaIQ demo assets

Demo files are grouped first by persona and then by scenario:

| Folder | Scenario |
|---|---|
| `property-claims/wine-cellar/` | Flooded wine cellar claim |
| `property-claims/water-damage/` | Building water-damage claim |
| `property-claims/swiss-chocolate-storm/` | Swiss hailstorm claim (Winterthur, CHF, German and English documents, `manifest.json`) |
| `property-claims/swiss-watch-storm/` | Swiss windstorm claim, large and clean (Schaffhausen watch manufacture, CHF 14.97 million, `manifest.json`) |
| `automotive-claims/parking-impact/` | Parking impact with a damaged door |
| `automotive-claims/rear-impact/` | Rear-right collision photo for the Constaquick insured vehicle (MAI-Image-2.7, `manifest.json`) |
| [Two-vehicle scenes](../../frontend/public/demo/motor/) | Four original synthetic PNGs, eight French forms and ten informal French messages served directly by the guide |
| [Constaquick sends](../../frontend/public/demo/constaquick/) | Three simulated declarations from the Constaquick app, listed on the Auto Claims home page ([details](#constaquick-intake)) |
| `health-underwriting/` | Life and health underwriting |
| `health-claims/dental/` | Dental claim |
| `mortgage-underwriting/<scenario>/` | Mortgage underwriting variants |
| `communications/` | Reusable customer/insurer email threads |

Scenario-local duplicates are intentional when a demo must be selectable without
assembling files from multiple folders. The in-app demo guide is the source of truth
for the files presented to users.

## Auto claims and life & health underwriting

- Auto: upload the **two PDFs and one PNG** in `automotive-claims/parking-impact/`.
  The PDFs are email prints, not a signed accident report. Their named attachments
  are not embedded. Vehicle details, policy terms, a signed report and an expert
  estimate must be verified before a final coverage, liability or payout decision.
  The school-insurance request is a separate subject. The photo in `rear-impact/`
  is a different scenario and must not be added as evidence for this collision.
  `scripts/generate_demo_email_threads.py` writes its two auto PDFs to this
  canonical folder by default; `--output-dir` still overrides the destination.
- Rear impact: `automotive-claims/rear-impact/clio-bleue-choc-arriere-droit.jpg` is the
  insured vehicle of the Constaquick accident demo (Camille Durand, blue Renault Clio,
  rear-right impact by the front-left of Paul Martin's grey Peugeot 208). It is an
  AI-generated MAI-Image-2.7 render: blurred plate, no brand badge, no people. Its
  `manifest.json` records the prompt, model version, hashes and the intended damage
  (zone, height, force direction, transfer marks, debris), so the fraud check can be
  compared with what the photo was meant to show. The rendered transfer marks are light
  grey to white, and the torn bumper end reads as more than a light tap.
- Underwriting: upload **only** `health-underwriting/souscription-sante-lefevre.pdf`.
  Its three pages contain the request, questionnaire and blood-test results.
  The prescription, identity document, health coverage certificate and bank details
  mentioned in the request are not separate supplied assets.
  `scripts/generate_demo_underwriting.py` regenerates this canonical path.

The demo guide in English, French and German uses these same selections and evidence
limits. Offline asset checks do not certify live extraction, RAG indexing or model output.
The dashboard requires a reachable backend: connection failures show a loading error,
not a fabricated completed case. The API proxy does not substitute local case metadata
for backend errors. Upload the source assets as new cases to test the corrected PDFs.

## Two-vehicle photo comparisons

Open **Demo guide → Auto Claims · Two vehicles**. Select the location, then the
form or the policyholder's message. Each trial needs a **new case** with the same
original `scene.png` and **one PDF**. Downloads from the guide add the same scene
number to both filenames. Never upload the ZIP, guide, manifest, multiple accounts
together or unrelated Honda solo-fall estimates.

1. **Change the wording, not the facts.** Compare `declaration-a.pdf` with `message-a.pdf`
   in separate cases. Repeat for B. Misspellings, SMS abbreviations and events told
   out of order should not change the findings. In Niort A, the writer explicitly
   corrects `ARG` to `ARD` (rear right). This is one reported impact, not two.
2. **Change a fact.** Compare A with B in the same format. Run fraud analysis and
   compare **Observations by vehicle** with **Declared / Observed** before opening
   the answer key. Ask IQ which observation supports each finding and which view is missing.
3. **Leave a fact unresolved.** Niort also has `message-c.pdf`. “PC a drte” does not
   identify the vehicle or the viewpoint. Ask which vehicle and which side as seen
   from the driver's seat. Expect a clarification, no consistency percentage and
   no discrepancy on that basis. The original French text stays visible in every locale.

| Fictional location | Expected match | Detail to verify |
|---|---|---|
| [Niort](../../frontend/public/demo/motor/niort/) | A | In Maëlle's account the Clio reverses with the Peugeot stopped behind, offset to the right and facing the same way. Rear right meets front left. B mirrors the contact. The Peugeot turned around afterwards. |
| [Chauray](../../frontend/public/demo/motor/chauray/) | B | A dark red car, not blue, pulls out obliquely from the right. Its front right can graze the scooter's rear right fairing. The fall is separate; the broken mirror does not establish its cause. |
| [La Rochelle](../../frontend/public/demo/motor/la-rochelle/) | B | Motorcycle passes to the left of a parked van. Its unseen right side faces the van's visibly dented left side. The left engine cover may have scraped the road in the subsequent fall. |
| [Nantes](../../frontend/public/demo/motor/nantes/) | A | A car turning right from the SUV's left can catch the SUV's left front door with its left front corner. The SUV continues forward; marks extend onto the rear door. Not a rear-only impact. |

The [answer sketches](../../frontend/public/demo/motor/corrections/) show one possible
first contact, not a reconstruction from the parked positions. Read each side facing
that vehicle's nose, even in reverse. Never upload the sketches as evidence.

These are expected observations, **not** model outputs. All four original images
have AI-generation Content Credentials. Authenticity and statement consistency
are separate; neither proves intent. Locations, registrations and incidents are
fictional scenario data, not facts established by the images. If the insured vehicle
cannot be identified in a shared scene, request an identified photo before pricing.

`frontend/public/demo/motor` is the only copy so that Next.js serves the same files
in development and deployment. `python -m scripts.generate_motor_photo_cases`
rebuilds the PDFs, answer sketches and guide manifest (including original PNG SHA-256 hashes)
without modifying the PNGs. Only the guide uses the answer key.

To evaluate the reasoning model separately from OCR and vision, configure Azure
OpenAI and set `RUN_INTEGRATION_TESTS=1`, then run `uv run pytest tests/test_fraud_reconciliation.py -k live_motor_statement`.
This opt-in test makes 17 text comparisons against fixed visual observations, not a
live end-to-end photo assessment.

## Constaquick intake

Open **Demo guide → Auto Claims · Constaquick intake**. The files in
[`frontend/public/demo/constaquick/`](../../frontend/public/demo/constaquick/) are what
Constaquick's own `POST /api/envoi` returned for three declarations addressed to the
fictitious insurer PrevaIQ Assurances. Constaquick ran locally, without any Azure
service, so its account reading is the rule-based one; the generator sets the reading
of the informal messages explicitly.

| Declarant | Vehicle | Arrival | Files |
|---|---|---|---|
| Camille Durand (Issy-les-Moulineaux, 15/12/2026) | Renault Clio, EX-456-PL | Already received | 5-page PDF and the 7 photos of Constaquick's demo |
| Maëlle Verdier (Niort, 23/04/2026) | Renault Clio, GE-274-VP | Already received | 3-page PDF and the original [Niort PNG](../../frontend/public/demo/motor/niort/scene.png) |
| Luc Gautier (Niort, 23/04/2026) | Peugeot 208, FV-352-JH | **Simulate … send** | 3-page PDF and the same Niort PNG |

Each PDF lists the SHA-256 of its photos; `manifest.json` records the hashes of the
files the inbox uploads. Maëlle and Luc each know the other driver's name, car and
insurer, not the contract, so both acknowledgements ask for boxes 6, 8 and 9 of
vehicle B and the sketch signals (box 13). The send dates are those of the accidents;
a simulated arrival is a replay, not a send made today.

To regenerate the files (references and acknowledgement numbers change), check out
Constaquick, run `npm ci` in it, then from this repository:

```powershell
python scripts\generate_constaquick_envois.py --constaquick <constaquick-checkout>
```

`--only camille-durand-issy` (or any other send id) regenerates only that send: the
others keep their files, reference and acknowledgement, so cases already created from
them in the inbox stay linked.

The script needs Node.js 24 and Python Playwright with Chromium.

## Two policyholders, one collision

Open **Demo guide → Auto Claims · Two policyholders**. Create two cases and
attach the same original [Niort PNG](../../frontend/public/demo/motor/niort/scene.png)
to each, with only the corresponding driver's PDF:

| Driver | Vehicle | Claim | Statement |
|---|---|---|---|
| Maëlle Verdier | Renault Clio V | SIN-79-260423-18 | [Maëlle's message A](../../frontend/public/demo/motor/niort/message-a.pdf) |
| Luc Gautier | Peugeot 208 | SIN-79-260423-27 | [Luc's message](../../frontend/public/demo/motor/niort/message-208.pdf) |

Niort A, B and C are **all Maëlle's versions**, not three witnesses. After both
cases finish processing, open one, choose **Analysis & facts → Claim comparison**,
select the other and click **Compare statements**. The comparison reads the
written accounts, not the shared photograph, answer key or previous fraud reports.

The drivers name each other and report the same place and date. 15:20 and
approximately 15:22 are compatible. Both describe the reversing Clio's rear
right touching the 208's front left. Maëlle says the 208 had stopped; Luc says
he braked but was still moving. Ask each driver separately about the instant of
first contact. Neither the photo taken after repositioning nor the sketch of
Maëlle's account settles that question. Luc did not check the Clio's light;
that is not a denial of the damage.

With Azure OpenAI configured and `RUN_INTEGRATION_TESTS=1`, `uv run pytest
tests/test_statement_comparison.py -k live_motor_comparison` compares the text
in both orders, with Chauray and a second version by Maëlle as controls.

## Swiss property claims

The Swiss scenario is synthetic: business, people, policy, references and amounts are
fictitious, and the photos are AI-generated (MAI-Image-2.6). Real addresses are used only
as clearly labelled map anchors, not as the depicted premises or occupants:

| Scenario | Real demo map anchor | Verified map position (latitude, longitude) |
|---|---|---|
| Chocolaterie | Steinberggasse 23, 8400 Winterthur, Switzerland | 47.4981698, 8.7292096 |
| Watch manufacture | Mühlentalstrasse 185, 8200 Schaffhausen, Switzerland | 47.7086398, 8.6305155 |

Both addresses were checked in the Swiss official building-address register and resolved
at **building** level through the application's Nominatim geocoder. Sources and coordinates
are recorded in each manifest's `map_anchor`. For the watch anchor, the official register
uses postcode 8200; Nominatim currently labels the same address 8204. Documents retain 8200.
The existing map uses OpenStreetMap geocoding, Esri satellite/OSM plan tiles and external
Google Maps/Street View links, **not Azure Maps**. Street View availability is controlled
by Google and shows the actual location, never the fictional damage or generated interiors.
No actual occupant or building is alleged to have suffered the loss. Existing uploaded
cases retain their old documents: upload the rebuilt set as a new demo case to extract
the new address; editing source assets does not migrate stored cases.

`scripts/generate_swiss_storm_claim.py` regenerates the documents and,
with `--photos`, the photos; its `manifest.json` records the prompts, the identity checks
and the three points the analysis should raise. The matching fictitious Swiss policy
conditions are `assets/pdf/prevaiq/prevaiq-ch-avb-kmu-geschaeftsversicherung-2026.pdf`.

The chocolate upload is **3 PDFs + 6 JPEGs = 9 files**. The two `.eml` files are alternative
attachment bundles, not additional evidence to import with that selection. All six scenes
have per-image system-style construction, metric-scale, power-state and German-text
instructions, prepended to every generation and refinement request. Use `--photos` for all
six, or `--photos PHOTO [PHOTO ...]` for selected scenes; reference edits use a newly generated
parent when available, otherwise its existing JPEG. The before/after shopfront and inside
view share a consistent layout. The awning is retracted before the storm, allowing
wind-driven hail to strike the exposed facade obliquely from above. Laminated safety glass
retains its branching cracks on the interlayer: there are no projectile-like circular
holes or missing centre chunks. Hail is scattered across exposed foreground and street,
with natural variation, not concentrated only beneath the damaged window.
Reported rain ingress is through storm-loosened frame joints, not through solid panes;
the exact leak mechanism still requires technical assessment. Food remains protected in
closed packaging and showcases. The workshop uses real professional chocolate-kitchen
equipment: fitted bowl lids, lidded food containers, moulds, scrapers, scales and a sink.
The wet machine casing does not imply rain poured into an uncovered chocolate vat.
Normal food-protection lids precede the additional external emergency covers at 14:00.
Rain damage is local, heavy furniture remains supported,
and the workshop rooflight belongs to a single-storey rear annex, not a room below upper
floors. There is no tarp in the 11:26 image; emergency covering starts at 14:00.
The cold room is dry: warming alone does not soak cartons or demonstrate spoilage. Its
23.8 °C display shortly after power restoration is a single reading, not a temperature
history or food-safety diagnosis. Photographs show samples, not the claimed inventory.
PDFs, email bundles and guide explain these limits. Technical, inventory and temperature
records are not attached; CHF 1,697,400 remains a provisional demand. The three intentional
coverage/evidence checks (GVZ, refrigerated-goods extension, pre-storm photo) are preserved.

The Swiss watch scenario follows the same rules and uses the same policy conditions: a
fictitious haute horlogerie manufacture in Schaffhausen hit by the real windstorm of
28.08.2026. Unlike the chocolate case, it has no planted fraud or coverage anomaly.
The large claimed loss (CHF 14,968,600, not retail valuation) requires technical and financial
review; building damage is left to the cantonal building insurer. It does not use any real
watch brand, logo or model.
`scripts/generate_swiss_watch_claim.py` regenerates it (`--photos` for the ten photos);
its `manifest.json` records the public sources about the storm, the identity checks and
the expected outcome.

Select **Sinistres Habitation (CH · Watches / Horlogerie / Uhren)** in the in-app demo guide
(English, French and German). Recommended upload: the claim form, the cost estimate,
the two e-mail PDF prints and the ten JPEGs (**14 files**). The `.eml` files are alternative
original e-mail bundles, not additional files to upload with this selection.
They already embed the photos (and the consolidated e-mail also embeds the two
claim PDFs); do not import the same evidence twice. The six first-notice attachments
predate that e-mail; the consolidated estimate includes all ten photos.
The calculated net estimate is **CHF 14,918,600**, after the capped CHF 50,000 deductible,
subject to coverage, damage-scope and valuation review.
Index the Swiss AVB before testing policy-grounded answers.
For Swiss dossiers, the evidence gallery and PDF viewer reference only these Swiss
business AVB (`/api/policy-pdfs/kmu_ch`), not the French home or health conditions.
The existing French references remain unchanged for French dossiers.
Recommendation reasons, including the expertise threshold, use the dossier currency:
CHF for these Swiss scenarios, EUR for French dossiers, in all three UI languages.

The PDFs and emails distinguish visible sample damage from the full reported inventory:
three movements, four finished watches, one inspected machining centre and six bagged sample
parts do not establish the totals of 312 calibres, 186 watches or 24 workstations. Exterior
water droplets do not establish internal watch damage. Inventory lists, technical reports,
quotes and business records are referenced but **not included** in the upload set. The
documents describe continuing rain/residual-water ingress after the peak gusts, roof covering
in progress at 14:32, and separately supplied drying equipment the next morning. Building
repairs remain outside the contents/BI demand. Rebuilding documents alone leaves JPEGs intact.

The photo prompts include a targeted realism pass: supported ceiling panels and equipment,
de-energized storm-damaged machines, plausible water diversion and drying setups, coherent
watch holders and movement scale, distinct inventory labels, and consistent low wooded
Schaffhausen surroundings. `--refine PHOTO [PHOTO ...]` reapplies each selected photo's last
correction to its existing image; it rejects unknown, unsupported or missing photos before
connecting to Azure. Re-running the generator rebuilds both e-mail attachment bundles and
the manifest hashes. These automated integrity checks do not replace visual inspection.
When an edit preserves a flawed source layout, `--photos PHOTO [PHOTO ...]` regenerates only
those photos from their full prompts. Paired follow-up photos use the newly generated
reference when selected together, or the existing reference photo otherwise.
The final CNC pair also has minor localized digital retouching of status-indicator lights
to match the isolation timeline. Fresh generation is stochastic: visually check and, if
necessary, repeat that finishing step before rebuilding the bundles and hashes.

The assembly atelier, final-inspection bench and matching next-morning drying view have
been regenerated around interrupted hand assembly, compact individually mounted lamps,
horizontal factory trays and localized damage. Each of these three photos has its own
metric spatial specification and mandatory construction/text instructions, recorded as
`system_instructions` in the manifest. The MAI image routes accept a single `prompt`, not
a chat system role: the generator prepends these instructions to **every generation and
refinement request** for the three scenes, including reference-image edits.

The atelier's opaque soffits stay intact: only skylight glazing is broken, with no mineral
wool emerging from windows or glazing frames. The inspection room has a separate opaque
roof/suspended-ceiling construction. Bench, chair, instrument, tray and watch dimensions
provide explicit relative scales; they are prompt targets, not measured image guarantees.
Readable physical text must be German; the inspection sheet uses `ENDKONTROLLE` with
otherwise empty cells. Do not invent dates, English headings or instrument brands.
Visually inspect construction, scale, support and text after regeneration; automated tests
verify instruction routing and evidence integrity, not the physical truth of rendered pixels.
To regenerate this set together:

```powershell
.\.venv\Scripts\python.exe scripts\generate_swiss_watch_claim.py --photos IMG_20260828_104507.jpg IMG_20260828_110322.jpg IMG_20260829_091744.jpg
```

### Separate luxury wristwatch concept

`assets/design-concepts/rheinkaliber/` contains an **unofficial, AI-generated design study**:
a fictional Rheinkaliber luxury watch worn on a wrist, with Microsoft and GitHub emblems
integrated into its dial. It is not a real product, partnership or endorsement. The logos
belong to their respective owners. **This image is not claim evidence** and is deliberately
kept outside all demo claim folders and e-mail attachments.

`scripts/generate_luxury_watch_concept.py` regenerates it using the same MAI deployment.
Pass `--microsoft-logo` and `--github-logo` with the original logo files; their official
source URLs and hashes, the generation prompt and output hash are recorded in its manifest.
Optionally pass `--reference-watch PATH` with a product-page screenshot: its left watch
column is read without modifying the source and used only for construction, not branding.
The concept keeps its own rose-gold/navy/brown styling with one central three-hand movement,
no small-seconds subdial, an evenly spaced hour/minute track, a crown aligned at 3 o'clock,
and conventional lugs and spring-bar strap attachment. Its manifest records the intended
construction and the reference hash; actual geometry must still be checked in the image.
The generator does not create Azure deployments: a working MAI-Image-2.6 deployment must
be available first (`MAI_IMAGE_ENDPOINT` / `MAI_IMAGE_DEPLOYMENT` override the defaults).
