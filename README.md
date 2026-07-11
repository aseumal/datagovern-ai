# DataGovern AI

**An agentic data governance and data quality review platform.** Upload a CSV and a pipeline of specialized AI agents — wired together as a real [LangGraph](https://github.com/langchain-ai/langgraph) state machine, not just a fixed sequence of function calls — inspects it for data quality issues, personally identifiable information, and governance policy violations, then produces a weighted risk score, an approve/reject decision, and a downloadable remediation report.

![DataGovern AI — intake screen with sample datasets and previous uploads](docs/screenshots/01-intake-and-samples.png)

## The problem

Before a dataset can be shared, joined, or used to train a model, someone has to answer a handful of unglamorous but high-stakes questions: *Does it have missing or malformed data? Does it contain PII? Does it violate any of our data-handling policies? Is it safe enough to approve, or does a human need to sign off first?*

In practice this review is manual, inconsistent, and easy to skip under deadline pressure — one analyst eyeballs a spreadsheet, another doesn't, and nobody documents *why* a dataset was approved. That inconsistency is exactly where governance and compliance incidents come from.

## The agentic solution

DataGovern AI turns that manual review into a repeatable, auditable pipeline of six specialized agents, orchestrated as a genuine agentic graph rather than a linear script:

1. **Profiler** finds missing values, duplicate IDs, and invalid email/date formats, and produces a quality score.
2. **PII Detector** flags sensitive columns using rule-based heuristics, then hands ambiguous, low-confidence cases to an **LLM confidence re-check** agent — the graph has a real conditional branch here, only invoking Claude when the rules alone aren't sure.
3. **Policy Matcher** checks the dataset against free-text governance policies using an LLM, with a deterministic keyword fallback if the model is unavailable.
4. **Risk Scorer** combines privacy, integrity, and compliance findings into a weighted score, with a hard-override rule that auto-flags confirmed Restricted PII sitting next to duplicate identifiers.
5. **Recommendation Agent** turns every finding into a prioritized, human-readable remediation checklist.
6. **Report Agent** compiles everything into a self-contained, downloadable case-file report with an LLM-written executive summary.

The graph's second conditional branch is a **human-in-the-loop approval gate**: when a dataset comes back High-risk or hits the hard-override rule, the pipeline genuinely pauses (via LangGraph's `interrupt()`) and waits for a data steward's approve/reject decision before finishing — this isn't a UI-only pause, the underlying state machine is actually suspended and resumed.

Every LLM-backed step wraps its call in a try/except and falls back to deterministic rule-based logic on any failure — the pipeline never breaks because Claude is rate-limited or unavailable, it just gets less nuanced.

![PII detection and profiler findings on a sample dataset](docs/screenshots/02-pii-and-risk.png)

## Use cases

- **Pre-ingestion review** — gate a CSV before it lands in a data warehouse or gets joined into a larger dataset.
- **PII / privacy screening** — catch sensitive columns (names, emails, SSNs, phone numbers) before a dataset is shared internally or with a vendor.
- **Policy compliance checks** — evaluate a dataset against your own free-text governance policies (see `backend/app/policies/default_policies.json`) without hand-writing a rules engine per policy.
- **Data-steward workflow** — surface only the datasets that actually need a human decision (High-risk / hard-override), instead of asking a person to review everything.
- **Vendor / third-party data intake** — a fast first pass on data delivered by an external partner or consulting engagement, across domains like insurance, finance, or general enterprise operations (see the built-in sample datasets below).

See `datagovern-ai-revised-design.md` for the original architecture write-up (risk-scoring formula, agentic graph design, malformed-CSV handling) that this build follows.

## What's working right now

All nine phases of the build plan are implemented:

1. **CSV intake** — upload, delimiter/encoding/structural validation, dataset preview
2. **Data Profiler Agent** — missing values, duplicate IDs, invalid email/date formats, a 0–100 quality score
3. **PII Detection Agent** — rule-based column-name + regex detection with a confidence score, plus an LLM confidence re-check for ambiguous columns (`claude-haiku-4-5`, rule-based fallback if unavailable)
4. **Governance Policy Matcher** — free-text policy statements matched against the dataset by an LLM, with a keyword-based fallback
5. **Risk Scoring Agent** — weighted privacy/integrity/compliance sub-scores, capped and combined, plus a hard-override rule for confirmed Restricted PII + duplicate IDs
6. **Recommendation Agent** — turns every finding into a prioritized, LLM-written remediation checklist (rule-based fallback)
7. **Report Agent** — compiles everything into a self-contained, HTML-escaped, downloadable case-file report with an LLM-written executive summary
8. **LangGraph orchestration** — the six agents above are wired into an actual state machine with two genuine conditional branches: an automatic confidence-gated PII re-check loop, and a human-in-the-loop approval gate that pauses for data-steward review on High-risk or hard-override-rejected datasets
9. **Evaluation module** — a pytest regression suite (30 tests) plus a labeled-fixture accuracy harness reporting PII/needs-review precision and recall

Plus a few usability additions on top of the original plan:

- A **"Previous uploads"** list showing every dataset processed this session, with a compact status summary (quality score, PII/policy findings, risk level, decision, steps completed) — click any entry to instantly reload its full results
- **Four preloaded sample datasets**, fully processed and available the moment the backend starts, picked for business relevance rather than being generic ML-toy data: a synthetic customer file with deliberate quality/PII issues, a real insurance cost dataset, a real loan-application dataset, and a real enterprise retail order dataset. A dropdown next to the upload box lets you load any one of them and see every agent's output with a single click — manual CSV upload still works exactly as before
- An in-app **"About this app"** panel explaining the architecture and how to use it

Every LLM-backed agent has a deterministic fallback and works with or without `ANTHROPIC_API_KEY` set — Claude just makes that step qualitatively better when available.

## Project structure

```
datagovern-ai/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI app -- all endpoints, in-memory DATASET_STORE, sample-data seeding
│   │   ├── services/
│   │   │   └── csv_service.py          # validation, parsing, preview logic
│   │   ├── agents/
│   │   │   ├── profiler.py             # data quality profiling
│   │   │   ├── pii_detector.py         # rule-based PII detection
│   │   │   ├── pii_recheck.py          # LLM confidence re-check
│   │   │   ├── policy_matcher.py       # free-text policy matching
│   │   │   ├── risk_scorer.py          # weighted risk scoring
│   │   │   ├── recommendation_agent.py # remediation checklist
│   │   │   ├── report_generator.py     # HTML case-file report
│   │   │   └── governance_graph.py     # LangGraph orchestration
│   │   ├── policies/
│   │   │   └── default_policies.json   # free-text governance policies
│   │   ├── evaluation/                 # agent-quality harness
│   │   │   ├── cases.py                # labeled fixtures + ground truth
│   │   │   └── run_eval.py             # precision/recall report
│   │   └── models/                     # empty for now -- arrives with persistent storage
│   ├── tests/                          # pytest regression suite (30 tests)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   └── components/
│   │       ├── UploadBox.jsx / DatasetPreview.jsx
│   │       ├── AboutPanel.jsx / PreviousUploads.jsx / SampleDatasetPicker.jsx
│   │       ├── ProfileReport.jsx / PiiFindings.jsx / PolicyViolations.jsx
│   │       ├── RiskScore.jsx / RecommendationsList.jsx / ReportView.jsx
│   │       └── AutomatedPipeline.jsx   # the LangGraph pipeline + HITL review UI
│   └── package.json
└── sample_data/                            # all seeded automatically on backend start
    ├── customer_dataset_with_issues.csv    # synthetic — deliberate quality/PII issues
    ├── insurance.csv                       # real — medical insurance cost records
    ├── loan_applications.csv               # real — loan application records
    └── enterprise_retail_orders.csv        # real — large-client retail order records
```

## Running locally

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt
python3 -m uvicorn app.main:app --reload --port 8000
```

The API will be at `http://localhost:8000`. Check `http://localhost:8000/health` for a quick sanity check. Four fully-processed sample datasets are seeded automatically on startup — confirm it immediately via `curl http://localhost:8000/datasets`.

Set `ANTHROPIC_API_KEY` in your environment to enable the real LLM-backed steps (PII re-check, policy reasoning, recommendations, report summary). Without it, every agent still works via its rule-based/templated fallback — you'll see `llm_status.performed: false` on the affected fields.

> **Port conflicts:** if `8000` or `5173` are already in use on your machine, pick free ports instead and update `frontend/vite.config.js`'s proxy `target` to match whatever port you run the backend on.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The app will be at `http://localhost:5173`. The Vite dev server proxies any request to `/api/*` through to the backend (see `vite.config.js`), so both need to be running.

### Tests and evaluation

```bash
cd backend
python3 -m pytest tests/ -v           # regression suite (30 tests, no API key needed)
python3 -m app.evaluation.run_eval    # agent-quality precision/recall report
```

## API endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Basic liveness check |
| POST | `/datasets/upload` | Upload a CSV file (multipart form, field name `file`). Returns `dataset_id`, validation results, and a preview. |
| GET | `/datasets` | List every dataset processed this session, each with a status summary (quality/PII/risk/decision so far) |
| GET | `/datasets/{dataset_id}/full` | Everything cached for a dataset — used to restore full state when reloading a previous upload |
| GET | `/datasets/{dataset_id}/preview?rows=N` | Re-fetch the preview for a previously uploaded dataset |
| POST | `/datasets/{dataset_id}/profile` | Run the Data Profiler agent |
| POST | `/datasets/{dataset_id}/pii-detect` | Run the rule-based PII Detection agent |
| POST | `/datasets/{dataset_id}/pii-recheck` | LLM confidence re-check on low-confidence PII findings |
| POST | `/datasets/{dataset_id}/policy-check` | Match the dataset against free-text governance policies |
| POST | `/datasets/{dataset_id}/risk-score` | Compute the weighted governance risk score and decision |
| POST | `/datasets/{dataset_id}/recommendations` | Generate a prioritized remediation checklist |
| POST | `/datasets/{dataset_id}/report` | Generate the case-file report (returns a summary; use `/report/download` for the full HTML) |
| GET | `/datasets/{dataset_id}/report/download` | Download the full self-contained HTML report |
| POST | `/datasets/{dataset_id}/pipeline/run` | Run the full LangGraph pipeline in one call; pauses if human review is required |
| POST | `/datasets/{dataset_id}/pipeline/review` | Submit a data steward's `approved`/`rejected` decision to resume a paused pipeline |

### Example

```bash
curl -X POST http://localhost:8000/datasets/upload -F "file=@sample_data/customer_dataset_with_issues.csv"
```

## Design notes

- **Why `dtype=str` in the CSV parser**: pandas' default type inference will turn a phone number like `09171234567` into the float `9171234567.0`, silently dropping the leading zero. For a governance tool whose whole job is catching data quality problems, corrupting the data on the way in would be a serious bug — so every column is read as raw text and left untouched until an agent explicitly needs to interpret it.
- **Why validation happens before profiling**: malformed input (wrong delimiter, bad encoding, empty file) should fail fast with a clear message rather than crashing deeper in the pipeline or silently producing garbage profiling results.
- **Why every LLM-backed agent has a rule-based fallback**: the PII re-check, policy matcher, recommendation agent, and report summary all wrap their LLM call in a try/except and fall back to a deterministic result on any failure (missing API key, rate limit, malformed output). The app never breaks because Claude is unavailable — it just gets less nuanced.
- **Why the hard-override rule only counts confirmed PII**: the risk scorer's "Restricted PII + duplicate IDs → automatic rejection" rule originally counted *any* Restricted-sensitivity guess, including the ambiguous ID-name heuristic's low-confidence placeholder. That meant almost any dataset with a duplicated ID-like column got auto-rejected before the LLM re-check ever weighed in. Fixed to only count confirmed (non-`needs_review`) findings — a real bug the Phase 9 evaluation harness caught.
- **Why the LangGraph state doesn't hold the DataFrame**: the checkpointer serializes state to persist it across the human-in-the-loop pause/resume boundary, and a pandas DataFrame isn't msgpack-serializable. Graph nodes look the dataframe up from the same in-memory `DATASET_STORE` by `dataset_id` instead.
- **Why report HTML is escaped**: a CSV is untrusted input — a column name or cell value containing `<script>` must not execute when the downloaded report is opened in a browser. Every dynamic value in the generated report is HTML-escaped (verified with a malicious-payload regression test).
- **In-memory only, on purpose**: `DATASET_STORE` and the LangGraph checkpointer are both plain in-memory Python dicts, wiped on every backend restart (except the auto-seeded sample datasets, which reseed on every startup). SQLite/PostgreSQL-backed persistence is the natural next step.
- **Why the sample datasets aren't generic ML-toy data**: `insurance.csv` and `loan_applications.csv` are real, well-known public datasets (medical insurance costs and loan applications, respectively); `enterprise_retail_orders.csv` is a trimmed sample of a public large-retailer order dataset with real customer names and financial metrics. They were chosen over datasets like Titanic/Iris to mirror the kind of records — insurance, finance, enterprise/retail operations — a governance review would realistically be run against.

## Next steps

- **Docker** — containerize backend + frontend for a one-command local run. Not yet done.
- **Persistent storage** — replace the in-memory `DATASET_STORE` and LangGraph `MemorySaver` with SQLite/PostgreSQL-backed equivalents so uploads and pipeline state survive a restart.
- **Multi-file / batch review** — accept multiple CSVs in one governance review.
- **Custom policies** — let users edit or supply governance policies from the UI instead of only `backend/app/policies/default_policies.json`.
