# CONSORT Check: Product & Technical Specification (v1)

**Status:** Draft · **Last updated:** 2026-11-24

## 1. Summary

CONSORT Check is a web app for **authors of randomised controlled trial (RCT) papers**. An author uploads a manuscript (PDF or DOCX), chooses **CONSORT 2010** or **CONSORT 2025**, and gets an item-by-item report:

- whether each checklist item appears to be reported,
- **where** in the paper the evidence is (highlighted in a text view),
- **what to add or change** when an item is missing or unclear,
- a downloadable **pre-filled CONSORT checklist** with locations, ready for journal submission.

v1 uses a **deterministic, rule-based checker**. The architecture is built around a pluggable `Checker` interface so that an LLM checker (and later, vision/multimodal checkers) can be added without a rewrite.

## 2. Decisions (locked for v1)

| Decision | Choice |
|---|---|
| Primary user | Authors, before submission |
| Input formats | PDF and DOCX (pasted text as a fallback) |
| Checklists | CONSORT 2010, CONSORT 2025 (main checklists, no extensions) |
| Checking engine | Rule-based (`RuleChecker`); LLM later |
| Verdicts | Green ✓ Passed · Amber ⚠ Check · Red ✗ Failed · ➖ N/A (set by the user). Each shows *why* |
| Highlighting | Extracted-text view beside the checklist (not on the rendered PDF) |
| Accounts | None. Each check is reached through an unguessable link |
| Retention | Uploaded file and parsed text deleted automatically after 24 h, or right away on user request |

## 3. Goals and non-goals

### Goals
1. An author gets a useful report in under 60 seconds for a typical 30-page manuscript.
2. Every verdict is **explainable**: it shows the evidence passage or says exactly what was searched for.
3. Every non-✅ item gives a concrete, item-specific fix.
4. Checklists are **data, not code**: adding an extension (cluster, non-inferiority, pilot, abstracts) means adding data, not writing new logic.
5. Manuscripts are treated as confidential.

### Non-goals (v1)
- User accounts, history, comparing versions
- Highlighting on the rendered PDF
- CONSORT extensions and other guidelines (SPIRIT, STROBE, PRISMA…)
- LLM or vision-model checking
- Batch upload or editor workflows
- Judging trial *quality* or risk of bias. The tool checks *reporting*, not methodology.

## 4. User flow

1. **Landing page**: a short explanation and a privacy note ("deleted after 24 h, never used for training").
2. **Upload**: drag and drop a PDF or DOCX (max 20 MB), or paste text. Choose **CONSORT 2010** or **CONSORT 2025** (default: 2025).
3. **Processing screen**: progress steps (Uploading → Parsing → Checking → Done), updated by polling.
4. **Report screen** (two panes):
   - **Left:** the checklist grouped by section (Title & Abstract, Open Science (2025), Introduction, Methods, Results, Discussion, Other information (2010)). Each item shows a status chip, the item text, and a summary score at the top (e.g. "24 / 30 reported, 3 possibly, 3 not found").
   - **Right:** the paper's extracted text, split into its detected sections. Clicking an item scrolls to and highlights its evidence passages. Clicking a highlight shows which items it supports.
   - **Item detail drawer:** verdict, matched evidence (quotes plus location), "What CONSORT asks for", "How to fix", a ➖ *Mark as not applicable* toggle (for conditional items), and a *Mark as reported, it's at…* override for false negatives.
5. **Export**: download a pre-filled checklist (DOCX, plus PDF) listing location for each item (page for PDF; section ¶ for DOCX) and the user's N/A choices.
6. **Delete now**: a button that purges the file and results immediately.

## 5. Architecture

```
┌─────────────────────┐     HTTPS/JSON      ┌──────────────────────┐
│  Next.js frontend   │ ──────────────────▶ │  FastAPI (api)       │
│  (React, TS)        │ ◀────── poll ────── │                      │
└─────────────────────┘                     └─────┬───────┬────────┘
                                                  │       │ enqueue
                                          ┌───────▼──┐ ┌──▼──────────────┐
                                          │ Postgres │ │ Redis (queue)   │
                                          └───────▲──┘ └──┬──────────────┘
                                                  │       │
                                          ┌───────┴───────▼────────┐    ┌─────────┐
                                          │  Worker (Arq)          │──▶ │ GROBID  │
                                          │  parse → check → store │    │ (PDF)   │
                                          └───────┬────────────────┘    └─────────┘
                                                  │
                                          ┌───────▼────────┐
                                          │ Object storage │  (MinIO locally, S3 in prod)
                                          └────────────────┘
```

### 5.1 Stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | **Built in Lovable**: React + Vite + TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Router | Lovable's default stack. No server-side rendering needed, since all data comes from the API |
| Frontend ↔ API | A typed API client (`src/lib/api/`) with two implementations: **mock** (in-memory, uses the example JSON in `docs/api/`) and **http** (the real FastAPI). Chosen with `VITE_USE_MOCK=true\|false` and `VITE_API_URL` | The frontend is built against the mock first. Switching to the real backend is a config change, not a code change |
| API | FastAPI (Python 3.12), Pydantic v2 | Python is where the PDF/NLP/LLM tooling is. Async. Generates OpenAPI types for the frontend |
| Background jobs | Arq on Redis | Lightweight and async. Parsing and future LLM calls run outside requests |
| PDF parsing | **GROBID** (Docker) → TEI XML; PyMuPDF as a fallback for page and text positions | GROBID is built for scientific papers: it detects sections, figures, tables and references |
| DOCX parsing | `python-docx` | Headings come from paragraph styles, which is reliable |
| Database | PostgreSQL 16 (SQLAlchemy 2 + Alembic) | Relational data plus JSONB. `pgvector` available later for LLM retrieval |
| Object storage | MinIO (dev) / S3-compatible (prod) | Uploaded files never stored in the database |
| Export | `python-docx` for the checklist DOCX; DOCX→PDF via LibreOffice headless | |
| Dev | Docker Compose (api, worker, postgres, redis, minio, grobid) | One command to start the backend |
| Production (AWS, later) | Frontend: S3 + CloudFront (or Amplify). API, worker and GROBID: ECS Fargate. Database: RDS PostgreSQL. Queue: ElastiCache Redis. Files: S3 (SSE, lifecycle rule as a backup to the 24 h deletion job) | Each service is a container, so moving from Compose to ECS is simple |

### 5.2 Repository layout

```
/frontend            Lovable project (React + Vite)
/backend
  app/
    api/             FastAPI routers
    core/            config, db, storage, queue
    models/          SQLAlchemy models
    schemas/         Pydantic schemas
    parsing/         grobid.py, docx.py, text.py, normalize.py, sections.py
    checking/
      base.py        Checker interface + result types
      rule_checker.py
      rules/         rule library (YAML), shared across checklist versions
    checklists/      consort_2010.yaml, consort_2025.yaml (seed data)
    export/          checklist_docx.py
    workers/         tasks.py (Arq)
  tests/
    fixtures/        sample manuscripts + gold annotations
/docs                SPEC.md, decisions/
docker-compose.yml
```

## 6. Processing pipeline

1. **Upload** → validate the type (by magic bytes, not the file extension) and size → store in object storage → create `documents` and `check_runs` rows → enqueue `run_check`.
2. **Parse** into one normalized `ParsedDocument`:
   ```jsonc
   {
     "title": "…",
     "sections": [
       {
         "id": "s3",
         "kind": "methods",          // title|abstract|introduction|methods|results|discussion|declarations|references|other
         "heading": "Methods",
         "subsections": ["Randomisation", "Blinding"],
         "paragraphs": [
           { "id": "p42", "text": "…", "page": 6, "start": 18233, "end": 18910, "subheading": "Randomisation" }
         ]
       }
     ],
     "figures": [{ "id": "f1", "caption": "Figure 1. CONSORT flow diagram…", "page": 8 }],
     "tables":  [{ "id": "t1", "caption": "Table 1. Baseline characteristics…", "page": 9 }]
   }
   ```
   - **Section classification:** heading text matched against a synonym map (e.g. methods ← "methods", "materials and methods", "patients and methods", "study design"). Subheadings are kept, because they are strong evidence (e.g. "Randomisation", "Sample size").
   - **Declarations:** funding, conflicts of interest, data sharing, registration and trial-registration statements are often outside the main sections. Classify them as `declarations`.
   - **References** are excluded from all rule matching.
   - If too little text is extracted (e.g. a scanned PDF), stop with a clear error. OCR is out of scope for v1.
3. **Check**: load the chosen checklist version and run the configured checker for every item → `item_results`.
4. **Finish**: mark the run `done`. Schedule deletion for 24 h after creation.

## 7. Checking engine

### 7.1 Interface

```python
class Checker(Protocol):
    name: str                       # "rule", later "llm", "vision"
    def check(self, item: ChecklistItem, doc: ParsedDocument) -> ItemResult: ...

@dataclass
class ItemResult:
    status: Literal["reported", "possible", "not_found"]
    evidence: list[Evidence]        # paragraph_id, start, end, quote, signal_id
    rationale: str                  # e.g. "Found 'computer-generated random sequence' in Methods › Randomisation"
    suggestion: str | None          # fix text when status != reported
    confidence: float               # 0–1. Rules use fixed values per outcome
    checker: str
```

Future: a `CompositeChecker` runs `RuleChecker` first, then sends only `possible` / `not_found` items to an `LLMChecker`. That keeps costs down and keeps clear-cut items deterministic.

### 7.2 Rule format

Rules are in a **shared rule library** keyed by `rule_id`. Checklist items in both versions point to rules, so CONSORT 2010 item 8a and CONSORT 2025 item 17a share one rule (`sequence_generation`).

```yaml
- id: sequence_generation
  look_in: [methods]                 # section kinds searched for strong evidence
  boost_subheadings: ["random"]      # a match under a subheading that matches this pattern counts as strong
  strong:                            # any one of these in look_in → reported
    - '\b(computer|software)[- ]generated\b.{0,60}\b(random|sequence|list)'
    - '\brandom (number|sequence|allocation) (table|list|sequence|generator)\b'
    - '\b(block|stratified|minimi[sz]ation)\b.{0,40}\brandomi[sz]'
    - '\bsealedenvelope|randomization\.com|REDCap randomi[sz]ation\b'
  weak:                              # only weak matches → possible
    - '\brandomi[sz](ed|ation)\b'
  min_weak: 1
  suggestion: >
    State how the random allocation sequence was generated, for example
    "A computer-generated random sequence (R v4.3, blockrand) was prepared by an
    independent statistician."
```

**Decision logic** (the same for every rule):
1. Any `strong` match inside `look_in` (or under a `boost_subheadings` heading) → **reported**.
2. A `strong` match outside `look_in`, or at least `min_weak` `weak` matches inside it → **possible**.
3. Otherwise → **not_found**.
4. If the user marks the item N/A → **na**. The user's choice is stored and always wins.
5. `special` rules (below) can replace this logic with a small Python function, used for structural checks such as "is there a figure whose caption mentions flow?"

Matching is case-insensitive and runs on normalized text (Unicode NFKC, dehyphenated line breaks, collapsed whitespace). Both British and American spellings are always covered (`randomi[sz]`).

### 7.3 Statuses and wording

| Status | UI | Meaning shown to the user |
|---|---|---|
| `reported` | **Green ✓ Passed** | "Found: [quote], in Methods › Randomisation." |
| `possible` | **Amber ⚠ Check** | "Related wording found ([quote]), but it may not fully cover: [what's missing]." |
| `not_found` | **Red ✗ Failed** | "Not found. We looked in [sections] for [what]. Add: [suggestion]." |
| `na` | Grey ➖ N/A | Set by the user. Included in the export as "N/A". |

**Every item shows *why*, including passed ones.** Passed items show the evidence quote and its location. Failed items say what was searched for, where, and how to fix it. The report has filter tabs: **All · Passed · Failed · Check**, with counts. A failed item also offers "It's there, point to it" for false negatives.

## 8. Checklist content

> ⚠️ **Before seeding:** check every item number and its wording against the official published checklists (CONSORT 2010: Schulz et al., *BMJ* 2010;340:c332. CONSORT 2025: Hopewell et al., April 2025, published together in *BMJ*, *JAMA*, *Lancet*, *Nature Medicine* and *PLOS Medicine*). The seed files must use the **official item wording** with attribution. The tables below are paraphrased for engineering purposes.

### 8.1 Rule library

Patterns below are shorthand. The full regex goes in `rules/*.yaml`. "M" = methods, "R" = results, "A" = abstract, "D" = discussion, "Dec" = declarations, "T" = title, "I" = introduction.

| Rule ID | Looks in | Strong signals | Weak signals | Special |
|---|---|---|---|---|
| `title_rct` | T | `randomi[sz]ed` + (`trial`/`study`) in title | `trial` in title | title only |
| `structured_abstract` | A | ≥4 of the labels Background/Objective, Methods, Results, Conclusions, Registration | abstract exists but has no labels | label count |
| `background` | I | `rationale`, `(little\|limited) (is known\|evidence)`, `remains (unclear\|unknown)` | intro exists with ≥2 paragraphs | |
| `objectives` | I, M | `(aim\|objective\|purpose) (of this\|was\|is) to`, `we hypothesi[sz]ed` | `aim`, `objective` | |
| `trial_design` | M | `(parallel[- ]group\|crossover\|cluster\|factorial)`, `allocation ratio`, `\b\d:\d\b` near `randomi[sz]`, `superiority\|non-?inferiority\|equivalence` | `randomi[sz]ed (controlled )?trial` | |
| `design_changes` | M | `(protocol )?(amendment\|change[sd]?) .{0,40}(after\|during) .{0,20}(trial\|study\|enrol)`, `no (changes\|amendments)` | `amend` | conditional; N/A allowed |
| `eligibility` | M | `inclusion criteria`, `exclusion criteria`, `eligible (if\|participants\|patients)` | `eligib` | |
| `eligibility_sites` *(2025)* | M | `(sites\|centres\|centers\|practitioners\|surgeons\|therapists) .{0,40}(eligib\|criteria\|required\|experience\|trained)` | `trained`, `certified` | |
| `setting` | M | `(recruited\|conducted) (at\|in\|from) .{0,80}(hospital\|clinic\|centre\|center\|practice\|school\|communit)`, `\b\d+ (sites\|centres\|centers)\b` | country names list | |
| `interventions` | M | `(intervention\|control\|comparator) group (received\|was given)`, `dose`, `mg`, `sessions? (of\|lasting)`, `(placebo\|usual care\|sham)` | `intervention` | |
| `outcomes` | M | `primary (outcome\|end ?point)`, `secondary (outcome\|end ?point)s?` | `outcome` | |
| `outcome_changes` | M, D | `(primary\|secondary) outcome .{0,60}(changed\|modified\|added\|removed)`, `no changes .{0,30}outcome` | | conditional; N/A allowed |
| `harms_methods` *(2025)* | M | `(adverse events?\|harms?\|side[- ]effects?) .{0,60}(defined\|assessed\|recorded\|collected\|graded\|MedDRA\|CTCAE)` | `adverse event`, `safety` | |
| `sample_size` | M | `sample size`, `power (calculation\|analysis)`, `\b\d{2}% power\b`, `to detect a (difference\|reduction)` | `power` | |
| `interim_stopping` | M | `interim analys[ie]s`, `stopping (rule\|guideline\|boundar)`, `data (and safety )?monitoring (committee\|board)`, `no interim` | `DSMB\|DMC` | conditional; N/A allowed |
| `sequence_generation` | M | see §7.2 | `randomi[sz]` | |
| `randomisation_type` | M | `(block\|stratified\|permuted\|minimi[sz]ation\|simple randomi)`, `block sizes? of` | `stratif` | |
| `allocation_concealment` | M | `(sealed\|opaque\|sequentially numbered) envelopes?`, `(central\|web-based\|telephone\|interactive (voice\|web)) randomi`, `allocation (was )?conceal`, `IWRS\|IVRS` | `conceal` | |
| `implementation` | M | `(generated\|prepared) by .{0,40}(independent\|statistician\|pharmacy)`, `(enrolled\|assigned) .{0,30}by` | `independent statistician` | |
| `blinding_who` | M | `(double\|single\|triple)[- ]blind`, `(participants\|investigators\|outcome assessors\|care providers) .{0,30}(were\|remained) (blind\|mask)`, `open[- ]label` | `blind\|mask` | |
| `blinding_how` | M | `(identical\|matching\|indistinguishable) (in )?(appearance\|placebo\|capsules\|tablets)`, `sham` | `placebo` | conditional (N/A if open-label) |
| `stat_methods` | M | `(regression\|ANCOVA\|t-test\|chi-squared?\|mixed[- ]effects?\|Cox\|logistic)`, `(R\|SAS\|Stata\|SPSS) (version\|v?\d)` | `statistical analys` | |
| `analysis_population` *(2025)* | M | `intention[- ]to[- ]treat`, `\bITT\b`, `per[- ]protocol`, `full analysis set`, `modified intention` | `analys(ed\|is) population` | |
| `missing_data` *(2025)* | M | `missing data .{0,60}(imputation\|imputed\|handled\|complete case)`, `multiple imputation`, `last observation carried` | `missing` | |
| `additional_analyses` | M | `subgroup analys`, `sensitivity analys`, `adjusted analys`, `pre-?specified .{0,20}analys` | `exploratory` | |
| `patient_involvement` *(2025)* | M, Dec | `(patient\|public\|consumer\|lived experience) (and public )?(involvement\|engagement\|partners?\|advisory)`, `\bPPI\b`, `no patients? (or the public )?(were )?involved` | | |
| `participant_flow` | R | figure caption matching `(flow (diagram\|chart)\|CONSORT (diagram\|flow))`; text `\d+ (were )?randomi[sz]ed` and `\d+ (were )?analy[sz]ed` | `\d+ participants` in R | special: figure check + numbers |
| `losses_exclusions` | R | `(lost to follow[- ]up\|withdrew\|withdrawn\|discontinued\|excluded) .{0,40}\(?\d+`, `reasons? for` | `lost to follow` | |
| `recruitment_dates` | R, M | `(recruited\|enrolled\|randomi[sz]ed) (between\|from) .{0,40}(19\|20)\d\d`, month+year ranges | `(19\|20)\d\d` in R | |
| `trial_end` | R, D | `(trial\|study) (was )?(stopped\|terminated\|ended) (early\|because\|due)`, `completed as planned` | `stopped` | conditional; N/A allowed |
| `intervention_delivered` *(2025)* | R | `adherence`, `compliance`, `(received\|completed) .{0,30}(allocated\|assigned) (intervention\|treatment)`, `fidelity` | | |
| `concomitant_care` *(2025)* | R, M | `concomitant (care\|medication\|treatment)`, `co-?interventions?`, `rescue medication` | | |
| `baseline_table` | R | table caption matching `baseline\|characteristics\|demographic` | `baseline` in R | special: table check |
| `numbers_analysed` | R | `\d+ .{0,20}(were )?(included in\|analy[sz]ed)`, `n ?= ?\d+` near `analys` | `n ?=` | |
| `effect_estimates` | R | `95% (CI\|confidence interval)`, `(mean\|median) difference`, `(odds\|hazard\|risk) ratio` | `p ?[<=] ?0\.` (only p-values → possible) | |
| `binary_abs_rel` | R | both an absolute measure (`risk difference\|absolute (risk )?(reduction\|difference)\|NNT\|number needed to treat`) and a relative one (`relative risk\|risk ratio\|odds ratio\|hazard ratio`) | only one of the two | conditional (N/A if no binary outcomes) |
| `ancillary` | R | `subgroup`, `sensitivity analys`, `post[- ]hoc`, `exploratory analys` | | conditional; N/A allowed |
| `harms_results` | R | `(adverse events?\|serious adverse\|side[- ]effects?) .{0,60}(occurred\|reported\|\d+)`, `no (serious )?adverse events` | `adverse` | |
| `limitations` | D | `limitations?`, `(weakness\|shortcoming)`, `should be interpreted with caution` | | |
| `generalisability` | D | `generali[sz]ab`, `external validity`, `applicab`, `may not (apply\|be representative)` | `population` in D | |
| `interpretation` | D | `(our\|these) (findings\|results) (suggest\|indicate\|show)`, `consistent with`, `in contrast to` | D exists | |
| `registration` | A, M, Dec | `NCT\d{8}`, `ISRCTN\d{8}`, `ACTRN\d{14}`, `EudraCT\s?\d{4}-\d{6}-\d{2}`, `ChiCTR`, `CTRI/\d{4}`, `DRKS\d{8}`, `(prospectively )?registered (at\|with\|on)` | `registered` | ID regexes give high confidence |
| `protocol_access` | M, Dec | `protocol .{0,60}(available\|published\|accessed\|supplement\|doi)`, `statistical analysis plan .{0,40}(available\|published)` (2025) | `protocol` | |
| `data_sharing` *(2025)* | Dec | `data (sharing\|availability) statement`, `(de-?identified )?(individual )?(participant )?data .{0,60}(available\|shared\|request)`, `(code\|analysis scripts) .{0,30}available`, `data will not be shared` | | |
| `funding` | Dec | `fund(ed\|ing) (by\|from)`, `grant (number\|no\.?)`, `supported by`, `role of the funder` | `funding` heading | |
| `conflicts` *(2025)* | Dec | `(conflicts?\|competing) (of )?interests?`, `declare(s\|d)? no` | | |

### 8.2 CONSORT 2010 → rules

| Item | Topic | Rule ID |
|---|---|---|
| 1a | Identified as randomised in title | `title_rct` |
| 1b | Structured summary | `structured_abstract` |
| 2a | Background and rationale | `background` |
| 2b | Objectives / hypotheses | `objectives` |
| 3a | Trial design, allocation ratio | `trial_design` |
| 3b | Important changes to methods after start | `design_changes` |
| 4a | Eligibility criteria | `eligibility` |
| 4b | Settings and locations | `setting` |
| 5 | Interventions in enough detail to replicate | `interventions` |
| 6a | Pre-specified primary and secondary outcomes | `outcomes` |
| 6b | Changes to outcomes after start | `outcome_changes` |
| 7a | Sample size determination | `sample_size` |
| 7b | Interim analyses, stopping guidelines | `interim_stopping` |
| 8a | Sequence generation method | `sequence_generation` |
| 8b | Type of randomisation, restriction | `randomisation_type` |
| 9 | Allocation concealment mechanism | `allocation_concealment` |
| 10 | Implementation (who generated, enrolled, assigned) | `implementation` |
| 11a | Who was blinded | `blinding_who` |
| 11b | Similarity of interventions | `blinding_how` |
| 12a | Statistical methods for outcomes | `stat_methods` |
| 12b | Methods for additional analyses | `additional_analyses` |
| 13a | Participant flow: randomised, treated, analysed | `participant_flow` |
| 13b | Losses and exclusions with reasons | `losses_exclusions` |
| 14a | Dates of recruitment and follow-up | `recruitment_dates` |
| 14b | Why the trial ended or was stopped | `trial_end` |
| 15 | Baseline table | `baseline_table` |
| 16 | Numbers analysed, by original groups | `numbers_analysed` |
| 17a | Effect size and precision per outcome | `effect_estimates` |
| 17b | Binary outcomes: absolute and relative | `binary_abs_rel` |
| 18 | Other analyses performed | `ancillary` |
| 19 | Harms | `harms_results` |
| 20 | Limitations | `limitations` |
| 21 | Generalisability | `generalisability` |
| 22 | Interpretation | `interpretation` |
| 23 | Registration | `registration` |
| 24 | Protocol access | `protocol_access` |
| 25 | Funding | `funding` |

### 8.3 CONSORT 2025 → rules (verify numbering, see §8 warning)

| Item | Topic | Rule ID |
|---|---|---|
| 1a | Identified as randomised in title | `title_rct` |
| 1b | Structured summary | `structured_abstract` |
| 2 | Trial registration | `registration` |
| 3 | Protocol and statistical analysis plan access | `protocol_access` |
| 4 | Data sharing (data, code, materials) | `data_sharing` |
| 5a | Funding and role of funders | `funding` |
| 5b | Financial and other conflicts of interest | `conflicts` |
| 6 | Background and rationale | `background` |
| 7 | Objectives (benefits and harms) | `objectives` |
| 8 | Patient and public involvement | `patient_involvement` |
| 9 | Trial design, allocation ratio, framework | `trial_design` |
| 10 | Changes to trial after start | `design_changes` |
| 11 | Trial setting | `setting` |
| 12a | Participant eligibility | `eligibility` |
| 12b | Site / intervention-deliverer eligibility | `eligibility_sites` |
| 13 | Intervention and comparator details | `interventions` |
| 14 | Pre-specified outcomes (and changes) | `outcomes` (+ `outcome_changes` as a secondary signal) |
| 15 | How harms were defined and assessed | `harms_methods` |
| 16a | Sample size | `sample_size` |
| 16b | Interim analyses, stopping guidelines | `interim_stopping` |
| 17a | Sequence generation | `sequence_generation` |
| 17b | Type of randomisation | `randomisation_type` |
| 18 | Allocation concealment | `allocation_concealment` |
| 19 | Implementation | `implementation` |
| 20a | Who was blinded | `blinding_who` |
| 20b | How blinding was achieved | `blinding_how` |
| 21a | Statistical methods per outcome | `stat_methods` |
| 21b | Who was included in each analysis | `analysis_population` |
| 21c | Handling of missing data | `missing_data` |
| 21d | Additional analyses | `additional_analyses` |
| 22a | Participant flow (diagram) | `participant_flow` |
| 22b | Losses and exclusions | `losses_exclusions` |
| 23a | Recruitment and follow-up dates | `recruitment_dates` |
| 23b | Why the trial ended | `trial_end` |
| 24a | Intervention as delivered / adherence | `intervention_delivered` |
| 24b | Concomitant care | `concomitant_care` |
| 25 | Baseline data | `baseline_table` |
| 26 | Numbers analysed and effect estimates (incl. binary abs./rel.) | `numbers_analysed` + `effect_estimates` + `binary_abs_rel` (all must pass for ✅) |
| 27 | Harms results | `harms_results` |
| 28 | Ancillary analyses | `ancillary` |
| 29 | Interpretation (benefits vs harms) | `interpretation` |
| 30 | Limitations and generalisability | `limitations` + `generalisability` |

An item can point to several rules, combined with `all` (every rule must pass) or `any` (one is enough). The item's status is then worked out from the individual rule results.

### 8.4 Fix suggestions

Each rule has a `suggestion` template: one sentence saying what CONSORT expects, plus an example sentence the author could adapt. Each checklist item can also have optional `guidance` text, a short summary of the official explanation & elaboration paper. A suggestion must never invent facts about the trial. Examples use placeholders (`[n]`, `[registry]`).

## 9. Data model

```
checklist_versions   id, code ("consort-2010"|"consort-2025"), name, published_year, source_citation, is_active
checklist_sections   id, version_id, code, title, order
checklist_items      id, version_id, section_id, number ("8a"), text (official), guidance, order,
                     rule_ids text[], rule_combine ("all"|"any"), allows_na bool
rules                id (e.g. "sequence_generation"), definition jsonb, rule_version int
documents            id uuid, original_filename, mime_type, size_bytes, storage_key,
                     parsed jsonb, parse_status, created_at, delete_after
check_runs           id uuid, document_id, checklist_version_id, checker ("rule"), status
                     (queued|parsing|checking|done|error), error, summary jsonb, created_at, finished_at
item_results         id, run_id, item_id, status, evidence jsonb, rationale, suggestion,
                     confidence, checker, user_override ("na"|"reported"|null), user_location text
```

- The checklist and rule tables are seeded from `checklists/*.yaml` and `rules/*.yaml` via a CLI (`python -m app.seed`). The YAML in the repo is the single source of truth.
- `rule_version` is saved on each result so results can be reproduced after rules change.
- Deletion: a periodic job (every 15 min) hard-deletes the object-storage file and the `documents`, `check_runs` and `item_results` rows whose `delete_after < now()`. Only anonymous counts are kept (runs per day, per-item status counts), with no text.

## 10. API

All responses are JSON unless noted. The `check_id` is a random UUID and is the only access token (no accounts).

| Method & path | Purpose |
|---|---|
| `GET /api/checklists` | List the available checklist versions |
| `GET /api/checklists/{code}` | Full checklist (sections and items) |
| `POST /api/checks` | Multipart: `file` *or* `text`, plus `checklist` (`consort-2010`\|`consort-2025`) → `202 {check_id}` |
| `GET /api/checks/{id}` | Status, summary and item results (once done) |
| `GET /api/checks/{id}/document` | The `ParsedDocument`, used for the text view |
| `PATCH /api/checks/{id}/items/{item_id}` | Set `user_override` / `user_location` |
| `GET /api/checks/{id}/export?format=docx\|pdf` | Pre-filled checklist file |
| `DELETE /api/checks/{id}` | Purge immediately |
| `GET /api/health` | Liveness (api, db, redis, grobid) |

Rate limit `POST /api/checks` to 10 per hour per IP in v1.

## 11. Frontend

| Route | Contents |
|---|---|
| `/` | Hero, how it works, privacy note, CTA |
| `/check` | Upload form (dropzone, paste-text tab, checklist selector) |
| `/check/[id]` | Processing state → report (two-pane layout from §4). Mobile: tabs (Checklist / Paper) instead of two panes |
| `/about` | What the tool does and doesn't do, CONSORT citations, disclaimer |

- **The contract comes from Lovable's mock.** Lovable writes the API types and mock in `src/lib/api/`, following §10. The FastAPI backend is then built to match those types exactly. After that, the frontend types are generated from FastAPI's OpenAPI schema (`openapi-typescript`) so the two can't drift apart.
- The routes `/check` and `/check/[id]` become React Router routes `/check` and `/check/:id`.
- Highlighting: the text view renders paragraphs with `<mark>` ranges from `evidence[].start/end`. Green highlights are evidence for passed items, amber for "check" items. Failed items have no evidence in the text, so they are listed in the checklist pane in red with their fix, and the section where the text should go is underlined in red. Every status has an icon (✓ / ⚠ / ✗) as well as a colour. Keyboard-accessible, and works in light and dark themes.
- Disclaimer on the report: "This is an automated aid, not a substitute for the official CONSORT checklist or editorial review."

## 12. Non-functional requirements

- **Performance:** a 30-page PDF is checked in ≤60 s on p95 (GROBID dominates). The rule check itself takes ≤2 s.
- **Privacy & security:** TLS everywhere. Files encrypted at rest (S3 SSE). No manuscript text in logs. Uploads checked by magic bytes, documents never executed (DOCX macros ignored). CORS restricted to the frontend's origin. Manuscripts are never sent to third parties in v1.
- **Accessibility:** WCAG 2.1 AA. Status is never shown by colour alone (each status has an icon and a label).
- **Reproducibility:** the same file, checklist and rule version always gives the same result.

## 13. Quality evaluation

Rule quality is the product, so it is measured:

1. Build a **gold set** of ~20 open-access RCT papers (e.g. from PubMed Central), each hand-annotated item by item (reported yes/no, plus location). Include both well- and poorly-reported papers, PDF and DOCX, and at least 5 papers published after CONSORT 2025.
2. `pytest -m eval` runs the checker over the gold set and reports **per-item precision and recall** of `reported` against the gold labels.
3. v1 ship bar: macro recall of `reported + possible` ≥ 0.90 (we rarely say "not found" when the item is there), and precision of `reported` ≥ 0.80.
4. Every rule change must not lower these scores (enforced in CI).

## 14. Milestones

| # | Milestone | Done when |
|---|---|---|
| M0 | Scaffolding | Docker Compose starts frontend, api, worker, postgres, redis, minio and grobid. CI runs lint and tests |
| M1 | Parsing | PDF (GROBID) and DOCX → `ParsedDocument` with sections, figures and tables. Tested on 5 fixtures |
| M2 | Rule engine + CONSORT 2010 | All 37 items scored. Gold-set eval running |
| M3 | CONSORT 2025 | Items verified against the official checklist and seeded. Shared rules reused, new rules added |
| M4 | Report UI | Upload → progress → two-pane report with highlights, drawer, overrides |
| M5 | Export | Pre-filled checklist as DOCX and PDF |
| M6 | Hardening | Retention job, rate limits, error states, accessibility pass, ship bar met |

## 15. Future (designed for, not built)

- **Who parses, the LLM or our code?** Our code (GROBID/python-docx) keeps parsing the paper. The LLM *judges* the items and quotes evidence. Our parsed text gives exact character positions, which highlighting needs, and makes the quote check below possible. A model that reads PDFs directly is an optional extra for messy PDFs and for figures and tables. It is not a replacement for the parser.
- **LLM checker:** `LLMChecker` sends each `possible`/`not_found` item with its relevant sections (retrieved via `pgvector` embeddings) to a model. The model returns structured JSON (status, quoted evidence, suggestion). Quotes must match the source text exactly, which is checked automatically before results are shown. Needs a manuscript-privacy review and an opt-in toggle.
- **Vision checker:** read the CONSORT flow diagram image and check its numbers match the text (randomised, allocated, analysed).
- **Accounts and history:** re-check revisions and compare versions.
- **Extensions:** cluster, non-inferiority, pilot, abstracts, non-pharmacological, harms; plus SPIRIT for protocols.
- **Highlighting on the PDF itself:** map evidence positions to PDF coordinates (PyMuPDF) and render with `react-pdf-highlighter`.
- **Editor mode:** batch upload and a dashboard.
