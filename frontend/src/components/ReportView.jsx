export default function ReportView({ report, downloadUrl }) {
  const { executive_summary: executiveSummary, generated_at: generatedAt, llm_status: llmStatus } = report

  return (
    <div className="mt-8">
      <p className="font-mono text-xs uppercase tracking-wide text-slate">Governance report</p>
      <h2 className="font-display text-2xl text-ink">Case file summary</h2>

      <div className="ledger-rule mt-4" />

      <div className="mt-4 rounded-sm border border-rule bg-paper-raised px-4 py-3">
        <p className="font-mono text-sm text-ink">{executiveSummary}</p>
        <p className="mt-2 font-mono text-[10px] uppercase tracking-wide text-slate">
          Generated {new Date(generatedAt).toLocaleString()}
          {!llmStatus.performed && ' · templated summary (LLM unavailable)'}
        </p>
      </div>

      <a
        href={downloadUrl}
        download
        className="mt-4 inline-block rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft"
      >
        Download Full HTML Report
      </a>
    </div>
  )
}
