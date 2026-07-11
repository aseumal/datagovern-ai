const SENSITIVITY_STYLES = {
  Restricted: { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
  Confidential: { text: 'text-ochre', bg: 'bg-ochre-soft', border: 'border-ochre' },
}

function SensitivityBadge({ level }) {
  const style = SENSITIVITY_STYLES[level] ?? SENSITIVITY_STYLES.Confidential
  return (
    <span
      className={`rounded-sm border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wide ${style.text} ${style.bg} ${style.border}`}
    >
      {level}
    </span>
  )
}

function ClearedByLlmSection({ clearedByLlm }) {
  if (!clearedByLlm || clearedByLlm.length === 0) return null

  return (
    <div className="mt-6">
      <p className="font-mono text-xs uppercase tracking-wide text-slate">
        Reviewed and cleared by AI re-check
      </p>
      <div className="mt-2 space-y-2">
        {clearedByLlm.map((item) => (
          <div key={item.column} className="rounded-sm border border-moss bg-moss-soft px-4 py-2.5">
            <p className="font-mono text-sm font-medium text-ink">
              {item.column} <span className="font-normal text-slate">&middot; was flagged as {item.original_pii_type}</span>
            </p>
            <p className="mt-1 font-mono text-xs text-slate">{item.llm_reasoning}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

export default function PiiFindings({ pii }) {
  const {
    findings,
    highest_sensitivity: highestSensitivity,
    needs_review_count: needsReviewCount,
    cleared_by_llm: clearedByLlm,
  } = pii

  if (findings.length === 0) {
    return (
      <div className="mt-8">
        <p className="font-mono text-xs uppercase tracking-wide text-slate">PII detection</p>
        <h2 className="font-display text-2xl text-ink">No PII-like columns detected</h2>
        <p className="mt-2 font-mono text-xs text-slate">
          No column names or sample values matched the rule-based PII patterns checked so far.
        </p>
        <ClearedByLlmSection clearedByLlm={clearedByLlm} />
      </div>
    )
  }

  const topStyle = SENSITIVITY_STYLES[highestSensitivity] ?? SENSITIVITY_STYLES.Confidential

  return (
    <div className="mt-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-slate">PII detection</p>
          <h2 className="font-display text-2xl text-ink">Sensitive field findings</h2>
        </div>
        <div className={`stamp px-3 py-1.5 ${topStyle.bg}`}>
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate">Highest sensitivity</p>
          <p className={`font-mono text-xs font-semibold ${topStyle.text}`}>{highestSensitivity}</p>
        </div>
      </div>

      <div className="ledger-rule mt-4" />

      <p className="mt-4 font-mono text-xs text-slate">
        {findings.length} column{findings.length === 1 ? '' : 's'} flagged &middot; {needsReviewCount} need
        {needsReviewCount === 1 ? 's' : ''} review (confidence below 0.7)
      </p>

      <div className="mt-4 space-y-3">
        {findings.map((finding) => (
          <div
            key={finding.column}
            className="rounded-sm border border-rule bg-paper-raised px-4 py-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-medium text-ink">{finding.column}</span>
                <span className="font-mono text-xs text-slate">&middot; {finding.pii_type}</span>
              </div>
              <div className="flex items-center gap-2">
                {finding.needs_review && (
                  <span className="rounded-sm border border-ink-soft px-2 py-0.5 font-mono text-[10px] uppercase tracking-wide text-ink-soft">
                    Needs review
                  </span>
                )}
                <SensitivityBadge level={finding.sensitivity_level} />
              </div>
            </div>
            <p className="mt-2 font-mono text-xs text-slate">
              confidence: <span className="text-ink">{finding.confidence.toFixed(2)}</span>
              {' '}&middot; basis: <span className="text-ink">{finding.detection_basis}</span>
              {' '}&middot; e.g. <span className="text-ink">{finding.examples.join(', ')}</span>
            </p>
            {finding.detection_basis === 'llm_recheck' && (
              <p className="mt-2 border-t border-rule pt-2 font-mono text-xs text-ink-soft">
                AI re-check: {finding.llm_reasoning}
              </p>
            )}
          </div>
        ))}
      </div>

      <ClearedByLlmSection clearedByLlm={clearedByLlm} />
    </div>
  )
}
