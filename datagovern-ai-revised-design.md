# DataGovern AI — Revised Design (v2)

This revises the original plan's risk scoring, agentic architecture, policy matching, and a couple of gaps. Everything else from the original plan (folder structure, tech stack, MVP scope, dev order) stays as-is.

---

## 1. Fixed Risk Scoring Formula

**Problem with v1:** flat point-adding (+30, +25, +10, +15, +20) can exceed 100 easily when issues stack, making "High risk" trigger on almost any real dataset.

**Fix: weighted, capped, category-based scoring.**

Group risk factors into three categories, each with its own capped sub-score (0–100), then combine with weights that sum to 1.0:

```
privacy_score   (0-100)  weight 0.45   — PII exposure + policy violations on PII fields
integrity_score (0-100)  weight 0.35   — duplicate IDs, missing values, invalid formats
compliance_score(0-100)  weight 0.20   — non-PII policy violations, severity-weighted

governance_risk_score = round(
    privacy_score * 0.45 +
    integrity_score * 0.35 +
    compliance_score * 0.20
)
```

Each sub-score is itself capped internally so no single factor can blow past its category ceiling:

```python
def compute_privacy_score(pii_findings, policy_violations):
    score = 0
    restricted_fields = [f for f in pii_findings if f["sensitivity_level"] == "Restricted"]
    confidential_fields = [f for f in pii_findings if f["sensitivity_level"] == "Confidential"]

    score += min(len(restricted_fields) * 20, 60)      # cap contribution at 60
    score += min(len(confidential_fields) * 10, 25)     # cap at 25
    pii_policy_violations = [v for v in policy_violations if v["violated"] and "PII" in v["policy_name"]]
    score += min(len(pii_policy_violations) * 15, 15)   # cap at 15
    return min(score, 100)

def compute_integrity_score(profiling_results):
    score = 0
    if profiling_results["duplicate_values_in_id_columns"]:
        score += 40
    high_missing_cols = [c for c, pct in profiling_results["missing_percentage_by_column"].items() if pct > 5]
    score += min(len(high_missing_cols) * 10, 30)
    if profiling_results["invalid_email_columns"]:
        score += min(len(profiling_results["invalid_email_columns"]) * 8, 20)
    if profiling_results["invalid_date_columns"]:
        score += min(len(profiling_results["invalid_date_columns"]) * 8, 10)
    return min(score, 100)

def compute_compliance_score(policy_violations):
    score = 0
    for v in policy_violations:
        if not v["violated"]:
            continue
        score += {"High": 20, "Medium": 10, "Low": 5}.get(v["severity"], 5)
    return min(score, 100)
```

**Risk level bands (unchanged, but now meaningful):**

| Score | Risk Level |
|---|---|
| 0–30 | Low |
| 31–65 | Medium |
| 66–100 | High |

**Hard override rule (independent of the weighted score):** some combinations should force a decision regardless of the numeric score. This closes the v1 gap where "Rejected Until Remediated" was described in prose but never actually wired to logic.

```python
def governance_decision(risk_level, pii_findings, profiling_results):
    restricted_pii = any(f["sensitivity_level"] == "Restricted" for f in pii_findings)
    dup_ids = profiling_results["duplicate_values_in_id_columns"]

    # Hard override: severe combination forces rejection regardless of weighted score
    if restricted_pii and dup_ids:
        return "Rejected Until Remediated"

    if risk_level == "Low":
        return "Approved"
    elif risk_level == "Medium":
        return "Approved with Conditions"
    else:  # High
        return "Requires Data Steward Review"
```

This makes the decision function explicit, testable, and independent of tuning the weighted score later — the override is a policy statement ("we never approve restricted PII + duplicate IDs"), not a side effect of arithmetic.

---

## 2. Making the Pipeline Actually Agentic

**Problem with v1:** the LangGraph "graph" is a straight line (profiler → PII → policy → risk → recommendation → report) with no branching. That's a pipeline, not an agentic graph — LangGraph adds framework overhead without buying you anything a plain function chain wouldn't.

**Fix: add three real conditional behaviors**, each a genuine decision point where the graph's path changes based on intermediate state.

### a) PII re-check loop (confidence-gated retry)

If the rule-based PII detector returns low-confidence findings (e.g. ambiguous column names like `id_2` or `ref_code`), route to an LLM-based re-check node before continuing, instead of accepting the rule-based guess as final.

```
pii_node → [confidence check]
    ├─ all findings confidence >= 0.7 → policy_node
    └─ any finding confidence < 0.7 → pii_llm_recheck_node → policy_node
```

`pii_llm_recheck_node` sends the ambiguous column names + sample values to Claude with a structured prompt asking it to classify or reject the PII guess, and merges the result back into `GovernanceState.pii_findings`.

### b) Policy interpretation node (real reasoning, not lookup)

v1's policy matching is a dictionary lookup (`applies_to` column-name list) — no actual inference happens. To justify calling it an "agent," change the policy source from structured JSON to **free-text policy statements**, and have the agent reason about which columns a policy applies to.

```json
{
  "policy_id": "DG-002",
  "policy_name": "PII Protection Policy",
  "rule_text": "Any field that could identify an individual either directly or by combination with other fields must be masked or access-controlled unless explicitly designated public.",
  "severity": "High"
}
```

The policy_node now:
1. Passes `rule_text` + the dataset's column list + PII findings to Claude.
2. Asks it to decide which columns the policy applies to and why (`evidence` field), not just match against a hardcoded list.
3. Falls back to a keyword-based check as a sanity floor if the LLM call fails or returns malformed output — keeping the rule-based safety net from v1, but making the primary path genuine reasoning.

This is the single change that most improves the "agentic AI" pitch — it's the difference between "we hardcoded which columns count as PII-adjacent" and "the agent reads a governance policy written in plain English and decides."

### c) Human-in-the-loop approval gate

Add a real interrupt point for High-risk or Rejected outcomes, rather than auto-generating a final report regardless of risk.

```
risk_node → [decision check]
    ├─ Low / Medium risk → recommendation_node → report_node → END
    └─ High risk / Rejected → recommendation_node → hitl_review_node
                                                          ├─ approved by reviewer → report_node → END
                                                          └─ rejected by reviewer → report_node (marked "Rejected") → END
```

`hitl_review_node` in the MVP can simply pause the graph and return a `pending_review: true` state to the frontend, with a "Data Steward Review" screen where a user clicks Approve/Reject — this is a legitimate LangGraph interrupt/checkpoint pattern (`interrupt_before` in LangGraph), and it directly supports the "Human-in-the-loop Review" bullet already in your portfolio positioning (Section 13 of the original plan), which otherwise wasn't actually built anywhere.

### Updated GovernanceState

```python
class GovernanceState(TypedDict):
    dataset_summary: dict
    profiling_results: dict
    pii_findings: list
    pii_recheck_needed: bool
    policy_violations: list
    risk_scores: dict          # {privacy, integrity, compliance, overall, level}
    governance_decision: str
    requires_human_review: bool
    review_outcome: str | None  # "approved" | "rejected" | None while pending
    recommendations: list
    report_html: str
```

---

## 3. Malformed CSV Handling (new Phase 1.5)

Insert this between Phase 1 and Phase 2. A governance tool that crashes on bad input undermines the whole pitch.

**Checks to add at upload time, before the profiler runs:**

| Failure mode | Handling |
|---|---|
| Wrong delimiter / unparseable | Try `,`, `;`, `\t` via `pandas.read_csv(sep=None, engine='python')`; if still fails, return a clear error to the user, not a stack trace |
| No header row detected | Heuristic check (first row all-string vs. mixed types below); prompt user to confirm/correct |
| Encoding issues | Try `utf-8`, fall back to `latin-1`, surface which encoding was used in the dataset summary |
| Empty file / zero rows | Reject upload with a specific message, don't proceed to profiling |
| Single-column file (delimiter totally wrong) | Warn and ask user to confirm before profiling |

Claude prompt to add this:

```
Add input validation to the CSV upload endpoint in backend/app/services/csv_service.py.

Before passing the file to the profiler, validate:
- delimiter detection with fallback attempts (comma, semicolon, tab)
- encoding detection with fallback (utf-8, then latin-1)
- reject empty files or files with zero data rows
- detect likely missing header row
- detect single-column parse (likely wrong delimiter)

Return a structured validation result with:
- is_valid: bool
- detected_delimiter
- detected_encoding
- warnings: list of strings
- error: string or null

If is_valid is false, the API should return a 400 with the error message instead of proceeding to profiling.
```

---

## 4. Precision Fixes for README / Framing

Two small wording corrections worth making in the README (Section 10 of original plan) so the project doesn't oversell itself to a technical reviewer:

- **PII Detection Agent** → describe as "rule-based PII detection using column-name heuristics and regex pattern matching, with an LLM-based confidence re-check for ambiguous fields." Explicitly note Presidio/NER-based detection is a stated future enhancement, not what's currently running.
- **Policy Matching Agent** → describe as "LLM-based interpretation of free-text governance policies against dataset schema, with a rule-based fallback." This is now accurate given the fix in Section 2b above.

---

## Summary of what changed vs. v1

| Area | v1 | v2 |
|---|---|---|
| Risk scoring | Flat additive points, can exceed 100 | Weighted category sub-scores, capped, normalized |
| Governance decision | "Rejected" condition described but not implemented | Explicit hard-override function |
| LangGraph structure | Linear pipeline | 3 real conditional branches (PII recheck, policy reasoning, HITL gate) |
| Policy matching | Column-name lookup against JSON | LLM interprets free-text policy rules, with rule-based fallback |
| Input handling | Not addressed | Phase 1.5 validation layer added |
| README framing | Slightly overstates PII/policy sophistication | Precise language matching actual implementation |

Next step, if you want it: I can turn this into updated Claude prompts (in the same style as the original plan's phase prompts) so you can paste them in sequence when you start building.
