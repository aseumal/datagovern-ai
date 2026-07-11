"""
Report Agent.

Phase 7: compile everything the profiler, PII, policy, risk-scoring, and
recommendation agents produced into a single self-contained HTML report --
the archival "case file" a data steward can download and share outside the
live app. Mostly deterministic templating; the only LLM call is a short
plain-language executive summary (claude-haiku-4-5, consistent with the
other agents in this project), with a templated fallback if it fails.

All dynamic content (column names, cell values, LLM output) is HTML-escaped
before being embedded in the report -- a CSV is untrusted input, and a
column name or cell value containing markup must not execute when the
downloaded report is opened in a browser.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from html import escape

import anthropic

SUMMARY_MODEL = "claude-haiku-4-5"

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
    },
    "required": ["summary"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are a data governance assistant writing the executive summary for a "
    "governance case file. You will be given the dataset's quality score, risk "
    "score, governance decision, and counts of PII/policy findings. Write 2-3 "
    "plain-language sentences summarizing the overall state of the dataset and "
    "the decision, suitable for a non-technical stakeholder. Do not list every "
    "finding -- give the headline."
)


def _build_summary_user_message(filename: str, profiling: dict, pii: dict, policy_check: dict, risk: dict) -> str:
    payload = {
        "filename": filename,
        "quality_score": profiling["quality_score"],
        "quality_level": profiling["quality_level"],
        "pii_columns_flagged": pii["columns_flagged"],
        "highest_pii_sensitivity": pii["highest_sensitivity"],
        "policy_violations": policy_check["violated_count"],
        "governance_risk_score": risk["governance_risk_score"],
        "risk_level": risk["risk_level"],
        "governance_decision": risk["governance_decision"],
    }
    return f"Write the executive summary for this governance case file:\n\n{json.dumps(payload, indent=2)}"


def _fallback_summary(filename: str, profiling: dict, risk: dict) -> str:
    return (
        f"'{filename}' scored {profiling['quality_score']}/100 on data quality "
        f"({profiling['quality_level']}) and {risk['governance_risk_score']}/100 on governance risk "
        f"({risk['risk_level']}). Decision: {risk['governance_decision']}."
    )


def _generate_executive_summary(filename: str, profiling: dict, pii: dict, policy_check: dict, risk: dict) -> dict:
    try:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=SUMMARY_MODEL,
            max_tokens=512,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": _build_summary_user_message(filename, profiling, pii, policy_check, risk),
                }
            ],
            output_config={"format": {"type": "json_schema", "schema": SUMMARY_SCHEMA}},
        )
        text_block = next((block for block in response.content if block.type == "text"), None)
        if text_block is None:
            raise ValueError("No text content in LLM response")
        summary = json.loads(text_block.text)["summary"]
        return {"summary": summary, "llm_status": {"performed": True, "reason": None, "error": None}}
    except Exception as exc:  # noqa: BLE001 -- any failure falls back to a templated summary
        return {
            "summary": _fallback_summary(filename, profiling, risk),
            "llm_status": {"performed": False, "reason": "llm_call_failed", "error": str(exc)},
        }


def _render_html(
    filename: str,
    dataset_id: str,
    generated_at: str,
    executive_summary: str,
    profiling: dict,
    pii: dict,
    policy_check: dict,
    risk: dict,
    recommendations: dict,
) -> str:
    e = escape

    column_rows = "".join(
        f"<tr><td>{e(c['column'])}</td><td>{c['missing_percentage']}%</td>"
        f"<td>{c['unique_percentage']}%</td><td>{e(c['dtype_guess'])}</td></tr>"
        for c in profiling["column_profiles"]
    )

    pii_rows = "".join(
        f"<tr><td>{e(f['column'])}</td><td>{e(f['pii_type'])}</td>"
        f"<td>{e(f['sensitivity_level'])}</td><td>{f['confidence']:.2f}</td></tr>"
        for f in pii["findings"]
    )

    policy_rows = "".join(
        f"<tr><td>{e(ev['policy_name'])}</td><td>{e(ev['severity'])}</td>"
        f"<td>{'Violated' if ev['violated'] else 'Compliant'}</td>"
        f"<td>{e(', '.join(ev['applicable_columns']))}</td></tr>"
        for ev in policy_check["evaluations"]
    )

    def _render_recommendation(r: dict) -> str:
        columns_suffix = f" (columns: {e(', '.join(r['related_columns']))})" if r["related_columns"] else ""
        return f"<li><strong>[{e(r['priority'])}] {e(r['title'])}</strong> — {e(r['description'])}{columns_suffix}</li>"

    recommendation_items = "".join(_render_recommendation(r) for r in recommendations["recommendations"])

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Governance Report — {e(filename)}</title>
<style>
  body {{ font-family: Georgia, serif; background: #F7F4EC; color: #10233D; margin: 0; padding: 2rem; }}
  h1, h2 {{ font-family: Georgia, serif; }}
  .case-id {{ font-family: monospace; font-size: 0.8rem; color: #5B6472; }}
  table {{ width: 100%; border-collapse: collapse; margin: 1rem 0 2rem; background: #FDFCF8; }}
  th, td {{ border: 1px solid #C9C0AE; padding: 0.4rem 0.6rem; font-size: 0.85rem; text-align: left; }}
  th {{ background: #F1E3C8; }}
  .summary {{ background: #FDFCF8; border: 1px solid #C9C0AE; padding: 1rem; border-radius: 4px; }}
  .decision {{ font-size: 1.2rem; font-weight: bold; }}
  ul {{ padding-left: 1.2rem; }}
  li {{ margin-bottom: 0.5rem; font-size: 0.9rem; }}
</style>
</head>
<body>
  <p class="case-id">GOVERNANCE CASE FILE &middot; Generated {e(generated_at)}</p>
  <h1>{e(filename)}</h1>
  <p class="case-id">Dataset ID: {e(dataset_id)}</p>

  <div class="summary">
    <p>{e(executive_summary)}</p>
    <p class="decision">Governance decision: {e(risk['governance_decision'])}</p>
    <p>Risk score: {risk['governance_risk_score']}/100 ({e(risk['risk_level'])}) &middot;
       Quality score: {profiling['quality_score']}/100 ({e(profiling['quality_level'])})</p>
  </div>

  <h2>Data Quality Profile</h2>
  <table>
    <tr><th>Column</th><th>Missing %</th><th>Unique %</th><th>Type Guess</th></tr>
    {column_rows}
  </table>

  <h2>PII Findings</h2>
  <table>
    <tr><th>Column</th><th>Type</th><th>Sensitivity</th><th>Confidence</th></tr>
    {pii_rows if pii_rows else '<tr><td colspan="4">No PII findings.</td></tr>'}
  </table>

  <h2>Policy Evaluation</h2>
  <table>
    <tr><th>Policy</th><th>Severity</th><th>Status</th><th>Columns</th></tr>
    {policy_rows}
  </table>

  <h2>Recommendations</h2>
  <ul>
    {recommendation_items if recommendation_items else '<li>No remediation needed.</li>'}
  </ul>
</body>
</html>"""


def generate_report(
    dataset_id: str,
    filename: str,
    profiling: dict,
    pii: dict,
    policy_check: dict,
    risk: dict,
    recommendations: dict,
) -> dict:
    generated_at = datetime.now(timezone.utc).isoformat()
    summary_result = _generate_executive_summary(filename, profiling, pii, policy_check, risk)

    html_report = _render_html(
        filename,
        dataset_id,
        generated_at,
        summary_result["summary"],
        profiling,
        pii,
        policy_check,
        risk,
        recommendations,
    )

    return {
        "generated_at": generated_at,
        "executive_summary": summary_result["summary"],
        "html_report": html_report,
        "llm_status": summary_result["llm_status"],
    }
