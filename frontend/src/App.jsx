import { useCallback, useState } from 'react'
import UploadBox from './components/UploadBox'
import DatasetPreview from './components/DatasetPreview'
import ProfileReport from './components/ProfileReport'
import PiiFindings from './components/PiiFindings'
import PolicyViolations from './components/PolicyViolations'
import RiskScore from './components/RiskScore'
import RecommendationsList from './components/RecommendationsList'
import ReportView from './components/ReportView'
import AutomatedPipeline from './components/AutomatedPipeline'
import PreviousUploads from './components/PreviousUploads'
import SampleDatasetPicker from './components/SampleDatasetPicker'
import AboutPanel from './components/AboutPanel'

const API_BASE = '/api'

function App() {
  const [dataset, setDataset] = useState(null)
  const [profiling, setProfiling] = useState(null)
  const [isProfiling, setIsProfiling] = useState(false)
  const [profileError, setProfileError] = useState(null)
  const [pii, setPii] = useState(null)
  const [isDetectingPii, setIsDetectingPii] = useState(false)
  const [piiError, setPiiError] = useState(null)
  const [isRecheckingPii, setIsRecheckingPii] = useState(false)
  const [piiRecheckError, setPiiRecheckError] = useState(null)
  const [policyCheck, setPolicyCheck] = useState(null)
  const [isCheckingPolicy, setIsCheckingPolicy] = useState(false)
  const [policyCheckError, setPolicyCheckError] = useState(null)
  const [risk, setRisk] = useState(null)
  const [isScoringRisk, setIsScoringRisk] = useState(false)
  const [riskError, setRiskError] = useState(null)
  const [recommendations, setRecommendations] = useState(null)
  const [isGeneratingRecommendations, setIsGeneratingRecommendations] = useState(false)
  const [recommendationsError, setRecommendationsError] = useState(null)
  const [report, setReport] = useState(null)
  const [isGeneratingReport, setIsGeneratingReport] = useState(false)
  const [reportError, setReportError] = useState(null)
  const [previousUploadsKey, setPreviousUploadsKey] = useState(0)
  const [loadError, setLoadError] = useState(null)

  const resetDerivedState = useCallback(() => {
    setProfiling(null)
    setProfileError(null)
    setPii(null)
    setPiiError(null)
    setPiiRecheckError(null)
    setPolicyCheck(null)
    setPolicyCheckError(null)
    setRisk(null)
    setRiskError(null)
    setRecommendations(null)
    setRecommendationsError(null)
    setReport(null)
    setReportError(null)
  }, [])

  const handleUploaded = useCallback(
    (data) => {
      setDataset(data)
      resetDerivedState()
      setLoadError(null)
      setPreviousUploadsKey((key) => key + 1)
    },
    [resetDerivedState],
  )

  const loadDataset = useCallback(
    async (datasetId) => {
      setLoadError(null)

      try {
        const response = await fetch(`${API_BASE}/datasets/${datasetId}/full`)
        const data = await response.json()

        if (!response.ok) {
          setLoadError(data.detail || 'Could not load that dataset.')
          return
        }

        setDataset({
          dataset_id: data.dataset_id,
          filename: data.filename,
          validation: data.validation,
          preview: data.preview,
        })
        resetDerivedState()
        setProfiling(data.profiling)
        setPii(data.pii)
        setPolicyCheck(data.policy_check)
        setRisk(data.risk)
        setRecommendations(data.recommendations)
        setReport(data.report)
      } catch {
        setLoadError('Could not reach the backend. Is the API server running?')
      }
    },
    [resetDerivedState],
  )

  const runProfiler = useCallback(async () => {
    if (!dataset) return
    setIsProfiling(true)
    setProfileError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/profile`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setProfileError(data.detail || 'Profiling failed. Please try again.')
        return
      }

      setProfiling(data.profiling)
    } catch {
      setProfileError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsProfiling(false)
    }
  }, [dataset])

  const runPiiDetection = useCallback(async () => {
    if (!dataset) return
    setIsDetectingPii(true)
    setPiiError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/pii-detect`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setPiiError(data.detail || 'PII detection failed. Please try again.')
        return
      }

      setPii(data.pii)
    } catch {
      setPiiError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsDetectingPii(false)
    }
  }, [dataset])

  const runPiiRecheck = useCallback(async () => {
    if (!dataset) return
    setIsRecheckingPii(true)
    setPiiRecheckError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/pii-recheck`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setPiiRecheckError(data.detail || 'Re-check failed. Please try again.')
        return
      }

      setPii(data.pii)
      if (!data.pii.llm_recheck.performed) {
        setPiiRecheckError('LLM re-check unavailable — showing rule-based results only.')
      }
    } catch {
      setPiiRecheckError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsRecheckingPii(false)
    }
  }, [dataset])

  const runPolicyCheck = useCallback(async () => {
    if (!dataset) return
    setIsCheckingPolicy(true)
    setPolicyCheckError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/policy-check`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setPolicyCheckError(data.detail || 'Policy check failed. Please try again.')
        return
      }

      setPolicyCheck(data.policy_check)
      if (!data.policy_check.llm_status.performed) {
        setPolicyCheckError('LLM policy reasoning unavailable — showing keyword-fallback results only.')
      }
    } catch {
      setPolicyCheckError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsCheckingPolicy(false)
    }
  }, [dataset])

  const runRiskScoring = useCallback(async () => {
    if (!dataset) return
    setIsScoringRisk(true)
    setRiskError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/risk-score`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setRiskError(data.detail || 'Risk scoring failed. Please try again.')
        return
      }

      setRisk(data.risk)
    } catch {
      setRiskError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsScoringRisk(false)
    }
  }, [dataset])

  const runRecommendations = useCallback(async () => {
    if (!dataset) return
    setIsGeneratingRecommendations(true)
    setRecommendationsError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/recommendations`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setRecommendationsError(data.detail || 'Generating recommendations failed. Please try again.')
        return
      }

      setRecommendations(data.recommendations)
      if (!data.recommendations.llm_status.performed) {
        setRecommendationsError('LLM recommendations unavailable — showing rule-based checklist only.')
      }
    } catch {
      setRecommendationsError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsGeneratingRecommendations(false)
    }
  }, [dataset])

  const runReportGeneration = useCallback(async () => {
    if (!dataset) return
    setIsGeneratingReport(true)
    setReportError(null)

    try {
      const response = await fetch(`${API_BASE}/datasets/${dataset.dataset_id}/report`, {
        method: 'POST',
      })
      const data = await response.json()

      if (!response.ok) {
        setReportError(data.detail || 'Report generation failed. Please try again.')
        return
      }

      setReport(data.report)
    } catch {
      setReportError('Could not reach the backend. Is the API server running on port 8000?')
    } finally {
      setIsGeneratingReport(false)
    }
  }, [dataset])

  return (
    <div className="min-h-screen bg-paper">
      {/* Header, styled like a case-file letterhead */}
      <header className="border-b border-rule bg-ink">
        <div className="mx-auto max-w-5xl px-6 py-6">
          <p className="font-mono text-xs uppercase tracking-widest text-ochre">Governance Intake &middot; Rev. 01</p>
          <h1 className="font-display text-3xl text-paper">DataGovern AI</h1>
          <p className="mt-1 font-mono text-xs text-rule">
            Agentic data quality &amp; privacy review platform
          </p>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-10">
        <AboutPanel />

        <section>
          <h2 className="font-display text-xl text-ink">1. Submit a dataset for review</h2>
          <p className="mt-1 font-mono text-xs text-slate">
            Upload a CSV file to begin the governance intake process.
          </p>
          <div className="mt-4">
            <UploadBox onUploaded={handleUploaded} />
          </div>

          <SampleDatasetPicker onSelect={loadDataset} />

          {loadError && (
            <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
              <p className="font-mono text-sm text-oxblood">{loadError}</p>
            </div>
          )}

          <PreviousUploads onSelect={loadDataset} refreshKey={previousUploadsKey} />
        </section>

        {dataset && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">2. Intake record</h2>
            <DatasetPreview dataset={dataset} />
          </section>
        )}

        {dataset && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">3. Automated governance pipeline</h2>
            <AutomatedPipeline dataset={dataset} />
          </section>
        )}

        {dataset && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">4. Data quality profile</h2>
            <p className="mt-1 font-mono text-xs text-slate">
              Run the profiler agent to check for missing values, duplicate IDs, and invalid formats.
            </p>
            <button
              type="button"
              onClick={runProfiler}
              disabled={isProfiling}
              className="mt-4 rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isProfiling ? 'Profiling…' : 'Run Data Profiler'}
            </button>

            {profileError && (
              <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
                <p className="font-mono text-sm text-oxblood">{profileError}</p>
              </div>
            )}

            {profiling && <ProfileReport profiling={profiling} />}
          </section>
        )}

        {dataset && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">5. PII detection</h2>
            <p className="mt-1 font-mono text-xs text-slate">
              Run the PII detection agent to flag columns that may contain sensitive personal data.
            </p>
            <button
              type="button"
              onClick={runPiiDetection}
              disabled={isDetectingPii}
              className="mt-4 rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isDetectingPii ? 'Scanning…' : 'Run PII Detection'}
            </button>

            {piiError && (
              <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
                <p className="font-mono text-sm text-oxblood">{piiError}</p>
              </div>
            )}

            {pii && pii.needs_review_count > 0 && (
              <button
                type="button"
                onClick={runPiiRecheck}
                disabled={isRecheckingPii}
                className="mt-4 rounded-sm border border-ink-soft bg-paper px-4 py-2 font-mono text-xs uppercase tracking-wide text-ink-soft transition-colors hover:bg-paper-raised disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isRecheckingPii ? 'Re-checking…' : 'Run LLM Confidence Re-check'}
              </button>
            )}

            {piiRecheckError && (
              <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
                <p className="font-mono text-sm text-oxblood">{piiRecheckError}</p>
              </div>
            )}

            {pii && <PiiFindings pii={pii} />}
          </section>
        )}

        {pii && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">6. Governance policy check</h2>
            <p className="mt-1 font-mono text-xs text-slate">
              Match the dataset's columns and PII findings against free-text governance policies.
            </p>
            <button
              type="button"
              onClick={runPolicyCheck}
              disabled={isCheckingPolicy}
              className="mt-4 rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isCheckingPolicy ? 'Evaluating…' : 'Run Policy Check'}
            </button>

            {policyCheckError && (
              <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
                <p className="font-mono text-sm text-oxblood">{policyCheckError}</p>
              </div>
            )}

            {policyCheck && <PolicyViolations policyCheck={policyCheck} />}
          </section>
        )}

        {profiling && pii && policyCheck && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">7. Risk scoring</h2>
            <p className="mt-1 font-mono text-xs text-slate">
              Combine the profiler, PII, and policy results into a weighted governance risk score and decision.
            </p>
            <button
              type="button"
              onClick={runRiskScoring}
              disabled={isScoringRisk}
              className="mt-4 rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isScoringRisk ? 'Scoring…' : 'Run Risk Scoring'}
            </button>

            {riskError && (
              <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
                <p className="font-mono text-sm text-oxblood">{riskError}</p>
              </div>
            )}

            {risk && <RiskScore risk={risk} />}
          </section>
        )}

        {risk && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">8. Recommendations</h2>
            <p className="mt-1 font-mono text-xs text-slate">
              Generate a prioritized remediation checklist from everything found so far.
            </p>
            <button
              type="button"
              onClick={runRecommendations}
              disabled={isGeneratingRecommendations}
              className="mt-4 rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isGeneratingRecommendations ? 'Generating…' : 'Generate Recommendations'}
            </button>

            {recommendationsError && (
              <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
                <p className="font-mono text-sm text-oxblood">{recommendationsError}</p>
              </div>
            )}

            {recommendations && <RecommendationsList recommendations={recommendations} />}
          </section>
        )}

        {recommendations && (
          <section className="mt-12">
            <h2 className="font-display text-xl text-ink">9. Governance report</h2>
            <p className="mt-1 font-mono text-xs text-slate">
              Compile everything into a downloadable case-file report.
            </p>
            <button
              type="button"
              onClick={runReportGeneration}
              disabled={isGeneratingReport}
              className="mt-4 rounded-sm border border-ink bg-ink px-4 py-2 font-mono text-xs uppercase tracking-wide text-paper transition-colors hover:bg-ink-soft disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isGeneratingReport ? 'Compiling…' : 'Generate Report'}
            </button>

            {reportError && (
              <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
                <p className="font-mono text-sm text-oxblood">{reportError}</p>
              </div>
            )}

            {report && (
              <ReportView
                report={report}
                downloadUrl={`${API_BASE}/datasets/${dataset.dataset_id}/report/download`}
              />
            )}
          </section>
        )}
      </main>
    </div>
  )
}

export default App
