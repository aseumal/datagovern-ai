const PRIORITY_STYLES = {
  High: { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
  Medium: { text: 'text-ochre', bg: 'bg-ochre-soft', border: 'border-ochre' },
  Low: { text: 'text-moss', bg: 'bg-moss-soft', border: 'border-moss' },
}

function PriorityBadge({ level }) {
  const style = PRIORITY_STYLES[level] ?? PRIORITY_STYLES.Medium
  return (
    <span
      className={`rounded-sm border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wide ${style.text} ${style.bg} ${style.border}`}
    >
      {level}
    </span>
  )
}

export default function RecommendationsList({ recommendations }) {
  const { recommendations: items, llm_status: llmStatus } = recommendations

  if (items.length === 0) {
    return (
      <div className="mt-8">
        <p className="font-mono text-xs uppercase tracking-wide text-slate">Recommendations</p>
        <h2 className="font-display text-2xl text-ink">No remediation needed</h2>
        <p className="mt-2 font-mono text-xs text-slate">
          No issues were flagged across the profiler, PII, and policy checks.
        </p>
      </div>
    )
  }

  return (
    <div className="mt-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-slate">Recommendations</p>
          <h2 className="font-display text-2xl text-ink">Remediation checklist</h2>
        </div>
      </div>

      <div className="ledger-rule mt-4" />

      <p className="mt-4 font-mono text-xs text-slate">
        {items.length} recommendation{items.length === 1 ? '' : 's'}
        {!llmStatus.performed && (
          <span className="text-oxblood"> &middot; generated via rule-based fallback ({llmStatus.reason})</span>
        )}
      </p>

      <div className="mt-4 space-y-3">
        {items.map((item, i) => (
          <div key={i} className="rounded-sm border border-rule bg-paper-raised px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-sm font-medium text-ink">{item.title}</span>
              <PriorityBadge level={item.priority} />
            </div>
            <p className="mt-2 font-mono text-xs text-slate">{item.description}</p>
            {item.related_columns.length > 0 && (
              <p className="mt-2 font-mono text-xs text-slate">
                columns: <span className="text-ink">{item.related_columns.join(', ')}</span>
              </p>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
