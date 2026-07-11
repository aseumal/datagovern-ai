const SEVERITY_STYLES = {
  High: { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
  Medium: { text: 'text-ochre', bg: 'bg-ochre-soft', border: 'border-ochre' },
  Low: { text: 'text-slate', bg: 'bg-paper-raised', border: 'border-rule' },
}

function SeverityBadge({ level }) {
  const style = SEVERITY_STYLES[level] ?? SEVERITY_STYLES.Low
  return (
    <span
      className={`rounded-sm border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wide ${style.text} ${style.bg} ${style.border}`}
    >
      {level}
    </span>
  )
}

export default function PolicyViolations({ policyCheck }) {
  const {
    evaluations,
    violated_count: violatedCount,
    highest_severity: highestSeverity,
    llm_status: { performed, reason },
  } = policyCheck

  const topStyle = SEVERITY_STYLES[highestSeverity] ?? SEVERITY_STYLES.Low

  return (
    <div className="mt-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-slate">Governance policy check</p>
          <h2 className="font-display text-2xl text-ink">Policy evaluation</h2>
        </div>
        {highestSeverity && (
          <div className={`stamp px-3 py-1.5 ${topStyle.bg}`}>
            <p className="font-mono text-[10px] uppercase tracking-wider text-slate">Highest severity</p>
            <p className={`font-mono text-xs font-semibold ${topStyle.text}`}>{highestSeverity}</p>
          </div>
        )}
      </div>

      <div className="ledger-rule mt-4" />

      <p className="mt-4 font-mono text-xs text-slate">
        {violatedCount} of {evaluations.length} polic{evaluations.length === 1 ? 'y' : 'ies'} violated
        {!performed && (
          <span className="text-oxblood"> &middot; evaluated via keyword fallback ({reason})</span>
        )}
      </p>

      <div className="mt-4 space-y-3">
        {evaluations.map((evaluation) => (
          <div
            key={evaluation.policy_id}
            className={`rounded-sm border px-4 py-3 ${
              evaluation.violated ? 'border-rule bg-paper-raised' : 'border-rule bg-paper'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-medium text-ink">{evaluation.policy_name}</span>
                <span className="font-mono text-xs text-slate">&middot; {evaluation.policy_id}</span>
              </div>
              <div className="flex items-center gap-2">
                <span
                  className={`rounded-sm border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wide ${
                    evaluation.violated ? 'border-oxblood text-oxblood' : 'border-moss text-moss'
                  }`}
                >
                  {evaluation.violated ? 'Violated' : 'Compliant'}
                </span>
                <SeverityBadge level={evaluation.severity} />
              </div>
            </div>
            <p className="mt-2 font-mono text-xs text-slate">{evaluation.evidence}</p>
            {evaluation.applicable_columns.length > 0 && (
              <p className="mt-2 font-mono text-xs text-slate">
                columns: <span className="text-ink">{evaluation.applicable_columns.join(', ')}</span>
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
