import { useState } from 'react'

const AGENTS = [
  ['Profiler', 'missing values, duplicate IDs, invalid email/date formats, a data quality score'],
  ['PII Detector', 'flags sensitive columns (names, emails, phone numbers, IDs) with a confidence score'],
  ['Policy Matcher', 'checks the dataset against free-text governance policies'],
  ['Risk Scorer', 'combines the above into a weighted privacy/integrity/compliance risk score'],
  ['Recommendation', 'turns every finding into a prioritized remediation checklist'],
  ['Report', 'compiles everything into a downloadable case-file report'],
]

export default function AboutPanel() {
  const [isOpen, setIsOpen] = useState(true)

  return (
    <section className="mb-10 rounded-sm border border-rule bg-paper-raised px-6 py-5">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-widest text-ochre">About this app</p>
          <h2 className="font-display text-xl text-ink">DataGovern AI</h2>
        </div>
        <button
          type="button"
          onClick={() => setIsOpen((open) => !open)}
          className="shrink-0 rounded-sm border border-ink-soft px-3 py-1.5 font-mono text-xs uppercase tracking-wide text-ink-soft transition-colors hover:bg-paper"
        >
          {isOpen ? 'Hide introduction' : 'Show introduction'}
        </button>
      </div>

      {isOpen && (
        <div className="mt-4 space-y-4">
          <p className="font-mono text-sm text-ink">
            DataGovern AI is an agentic data governance and quality review platform. Upload a CSV and a
            pipeline of specialized agents inspects it for data quality issues, personally identifiable
            information, and governance policy violations, then produces a risk score, a decision, and a
            remediation report.
          </p>

          <div>
            <p className="font-mono text-xs uppercase tracking-wide text-slate">Architecture &mdash; six agents</p>
            <ol className="mt-2 space-y-1">
              {AGENTS.map(([name, description], i) => (
                <li key={name} className="font-mono text-xs text-slate">
                  <span className="text-ink">{i + 1}. {name}</span> &mdash; {description}
                </li>
              ))}
            </ol>
            <p className="mt-2 font-mono text-xs text-slate">
              These agents are wired together as a real LangGraph state machine with two genuine conditional
              branches, not just a fixed sequence: an automatic confidence-gated re-check loop for ambiguous
              PII findings, and a human-in-the-loop approval gate that pauses for data steward review whenever
              a dataset comes back High-risk or hits a hard-override rejection.
            </p>
          </div>

          <div>
            <p className="font-mono text-xs uppercase tracking-wide text-slate">How to use it</p>
            <ul className="mt-2 space-y-1 font-mono text-xs text-slate">
              <li>
                <span className="text-ink">Upload a CSV</span> below (try{' '}
                <span className="text-ink">sample_data/customer_dataset_with_issues.csv</span> from the
                project if you don&rsquo;t have one handy).
              </li>
              <li>
                <span className="text-ink">Automated path</span> &mdash; click &ldquo;Run Automated Governance
                Pipeline&rdquo; to run all six agents in one go. If the dataset is High-risk, it pauses for
                your Approve/Reject decision before finishing.
              </li>
              <li>
                <span className="text-ink">Step-by-step path</span> &mdash; run each agent individually
                further down the page to inspect every result as it's produced.
              </li>
              <li>
                <span className="text-ink">Previous uploads</span> from this session are listed below the
                upload box &mdash; click one to reload its results instead of re-uploading.
              </li>
            </ul>
          </div>
        </div>
      )}
    </section>
  )
}
