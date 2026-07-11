import { useCallback, useState } from 'react'
import ProfileReport from './ProfileReport'
import PiiFindings from './PiiFindings'
import PolicyViolations from './PolicyViolations'
import RiskScore from './RiskScore'
import RecommendationsList from './RecommendationsList'
import ReportView from './ReportView'

const API_BASE = '/api'

export default function AutomatedPipeline({ dataset }) {
  const [result, setResult] = useState(null)
  const [isRunning, setIsRunning] = useState(false)
  const [isReviewing, setIsReviewing] = useState(false)
  const [error, setError] = useState(null)

  const runPipeline = useCallback(async () => {
    setIsRunning(true)
    setError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/pipeline/run`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setError(data.detail || 'Pipeline run failed. Please try again.')
        return
      }

      setResult(data)
    } catch {
      setError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsRunning(false)
    }
  }, [dataset])

  const submitReview = useCallback(
    async (decision) => {
      setIsReviewing(true)
      setError(null)

      try {
        const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/pipeline/review`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ decision }),
        })
        const data = await response.json()

        if (!response.ok) {
          setError(data.detail || 'Submitting the review failed. Please try again.')
          return
        }

        setResult(data)
      } catch {
        setError('Could not reach the backend. Is the API server running on port 8000?')
      } finally {
        setIsReviewing(false)
      }
    },
    [dataset],
  )

  return (
    <div>
      <p className="mt-1 font-mono text-xs text-slate">
        Run the profiler, PII, policy, risk, recommendation, and report agents as a single
        LangGraph-orchestrated pipeline: a confidence-gated PII re-check loop routes automatically, and a
        human-in-the-loop gate pauses for data steward approval whenever the risk assessment comes back High
        or hard-override rejected.
      </p>

      <button
        type="button"
        onClick={runPipeline}
        disabled={isRunning}
        className="mt-4 rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-60"
      >
        {isRunning ? 'Running pipeline…' : 'Run Automated Governance Pipeline'}
      </button>

      {error && (
        <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
          <p className="font-mono text-sm text-oxblood">{error}</p>
        </div>
      )}

      {result?.pending_review && (
        <div className="mt-6 rounded-sm border-2 border-oxblood bg-oxblood-soft px-4 py-4 -rotate-1">
          <p className="font-mono text-xs uppercase tracking-wide text-oxblood">Data steward review required</p>
          <p className="mt-2 font-mono text-sm text-ink">{result.review_request.message}</p>
          <p className="mt-2 font-mono text-xs text-slate">
            Risk: {result.review_request.governance_risk_score}/100 ({result.review_request.risk_level}) &middot;
            Automatic decision: {result.review_request.governance_decision}
          </p>
          <div className="mt-4 flex gap-3">
            <button
              type="button"
              onClick={() => submitReview('approved')}
              disabled={isReviewing}
              className="rounded-sm border border-moss bg-moss-soft px-4 py-2 font-mono text-xs uppercase tracking-wide text-moss transition-colors hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Approve
            </button>
            <button
              type="button"
              onClick={() => submitReview('rejected')}
              disabled={isReviewing}
              className="rounded-sm border border-oxblood bg-oxblood-soft px-4 py-2 font-mono text-xs uppercase tracking-wide text-oxblood transition-colors hover:brightness-95 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Reject
            </button>
          </div>
        </div>
      )}

      {result?.profiling && <ProfileReport profiling={result.profiling} />}
      {result?.pii && <PiiFindings pii={result.pii} />}
      {result?.policy_check && <PolicyViolations policyCheck={result.policy_check} />}
      {result?.risk && <RiskScore risk={result.risk} />}
      {result?.recommendations && <RecommendationsList recommendations={result.recommendations} />}
      {result?.report && (
        <ReportView
          report={result.report}
          downloadUrl={`${API_BASE}/datasets/${dataset.dataset_id}/report/download`}
        />
      )}
    </div>
  )
}
