import { useCallback, useEffect, useState } from 'react'

const API_BASE = '/api'
const TOTAL_STEPS = 6

const RISK_TEXT_STYLES = {
  Low: 'text-moss',
  Medium: 'text-ochre',
  High: 'text-oxblood',
}

const DECISION_TEXT_STYLES = {
  Approved: 'text-moss',
  'Approved by Data Steward': 'text-moss',
  'Approved with Conditions': 'text-ochre',
  'Requires Data Steward Review': 'text-oxblood',
  'Rejected Until Remediated': 'text-oxblood',
  'Rejected by Data Steward': 'text-oxblood',
}

function StatusSummary({ status }) {
  if (!status.steps_completed || status.steps_completed.length === 0) {
    return <p className="mt-1 font-mono text-xs text-slate">Not yet reviewed</p>
  }

  const parts = []
  if (status.quality_score !== null) {
    parts.push(`Quality: ${status.quality_score}/100 (${status.quality_level})`)
  }
  if (status.pii_flagged !== null) {
    parts.push(`PII: ${status.pii_flagged} flagged${status.highest_pii_sensitivity ? ` (${status.highest_pii_sensitivity})` : ''}`)
  }
  if (status.policy_violated_count !== null) {
    parts.push(`Policy: ${status.policy_violated_count} violated`)
  }

  const riskStyle = RISK_TEXT_STYLES[status.risk_level] ?? ''
  const decisionStyle = DECISION_TEXT_STYLES[status.governance_decision] ?? ''

  return (
    <p className="mt-1 font-mono text-xs text-slate">
      {parts.join(' · ')}
      {status.risk_level && (
        <>
          {parts.length > 0 && ' · '}
          Risk: <span className={riskStyle}>{status.risk_level}</span>
        </>
      )}
      {status.governance_decision && (
        <>
          {' · '}
          <span className={decisionStyle}>{status.governance_decision}</span>
        </>
      )}
      {' · '}
      {status.steps_completed.length}/{TOTAL_STEPS} steps run
    </p>
  )
}

export default function PreviousUploads({ onSelect, refreshKey }) {
  const [datasets, setDatasets] = useState([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState(null)

  const loadList = useCallback(async () => {
    setIsLoading(true)
    setError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets`)
      const data = await response.json()

      if (!response.ok) {
        setError(data.detail || 'Could not load previous uploads.')
        return
      }

      setDatasets(data.datasets)
    } catch {
      setError('Could not reach the backend. Is the API server running?')
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadList()
  }, [loadList, refreshKey])

  if (!isLoading && !error && datasets.length === 0) {
    return null
  }

  return (
    <div className="mt-6">
      <p className="font-mono text-xs uppercase tracking-wide text-slate">Previous uploads (this session)</p>

      {error && (
        <div className="mt-2 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
          <p className="font-mono text-sm text-oxblood">{error}</p>
        </div>
      )}

      {isLoading && datasets.length === 0 && !error && (
        <p className="mt-2 font-mono text-xs text-slate">Loading…</p>
      )}

      {datasets.length > 0 && (
        <div className="mt-2 divide-y divide-rule rounded-sm border border-rule bg-paper-raised">
          {datasets.map((dataset) => (
            <button
              key={dataset.dataset_id}
              type="button"
              onClick={() => onSelect(dataset.dataset_id)}
              className="flex w-full flex-col gap-1 px-4 py-2.5 text-left transition-colors hover:bg-paper"
            >
              <span className="flex flex-wrap items-center justify-between gap-2">
                <span className="flex items-center gap-2">
                  <span className="font-mono text-sm text-ink">{dataset.filename}</span>
                  {dataset.is_sample && (
                    <span className="rounded-sm border border-ochre px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide text-ochre">
                      Sample
                    </span>
                  )}
                </span>
                <span className="font-mono text-xs text-slate">
                  {dataset.row_count} rows &middot; {dataset.column_count} cols &middot;{' '}
                  {new Date(dataset.uploaded_at).toLocaleString()}
                </span>
              </span>
              <StatusSummary status={dataset.status} />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
