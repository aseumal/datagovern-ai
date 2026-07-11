const RISK_LEVEL_STYLES = {
  Low: { text: 'text-moss', bg: 'bg-moss-soft', border: 'border-moss' },
  Medium: { text: 'text-ochre', bg: 'bg-ochre-soft', border: 'border-ochre' },
  High: { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
}

const DECISION_STYLES = {
  Approved: { text: 'text-moss', bg: 'bg-moss-soft', border: 'border-moss' },
  'Approved with Conditions': { text: 'text-ochre', bg: 'bg-ochre-soft', border: 'border-ochre' },
  'Requires Data Steward Review': { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
  'Rejected Until Remediated': { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
  'Approved by Data Steward': { text: 'text-moss', bg: 'bg-moss-soft', border: 'border-moss' },
  'Rejected by Data Steward': { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
}

const REJECTION_DECISIONS = new Set(['Rejected Until Remediated', 'Rejected by Data Steward'])

function SubScoreBar({ label, score, weight }) {
  return (
    <div>
      <div className="flex items-center justify-between font-mono text-xs text-slate">
        <span>
          {label} <span className="text-slate">(weight {Math.round(weight * 100)}%)</span>
        </span>
        <span className="text-ink">{score} / 100</span>
      </div>
      <div className="mt-1 h-2 w-full rounded-sm bg-paper-raised">
        <div className="h-2 rounded-sm bg-ink-soft" style={{ width: `${score}%` }} />
      </div>
    </div>
  )
}

export default function RiskScore({ risk }) {
  const {
    privacy_score: privacyScore,
    integrity_score: integrityScore,
    compliance_score: complianceScore,
    category_weights: categoryWeights,
    governance_risk_score: governanceRiskScore,
    risk_level: riskLevel,
    governance_decision: governanceDecision,
    hard_override_triggered: hardOverrideTriggered,
  } = risk

  const levelStyle = RISK_LEVEL_STYLES[riskLevel] ?? RISK_LEVEL_STYLES.Medium
  const decisionStyle = DECISION_STYLES[governanceDecision] ?? RISK_LEVEL_STYLES.Medium
  const isRejection = REJECTION_DECISIONS.has(governanceDecision)
  const stewardOverrode = governanceDecision === 'Approved by Data Steward'

  return (
    <div className="mt-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-slate">Risk scoring</p>
          <h2 className="font-display text-2xl text-ink">Governance risk assessment</h2>
        </div>
        <div className={`stamp px-3 py-1.5 ${levelStyle.bg}`}>
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate">Governance risk score</p>
          <p className={`font-mono text-xs font-semibold ${levelStyle.text}`}>
            {governanceRiskScore} / 100 &middot; {riskLevel}
          </p>
        </div>
      </div>

      <div className="ledger-rule mt-4" />

      <div className="mt-4 space-y-3">
        <SubScoreBar label="Privacy" score={privacyScore} weight={categoryWeights.privacy} />
        <SubScoreBar label="Integrity" score={integrityScore} weight={categoryWeights.integrity} />
        <SubScoreBar label="Compliance" score={complianceScore} weight={categoryWeights.compliance} />
      </div>

      <div
        className={`mt-6 rounded-sm border-2 px-4 py-3 ${decisionStyle.border} ${decisionStyle.bg} ${
          isRejection ? '-rotate-1' : ''
        }`}
      >
        <p className="font-mono text-[10px] uppercase tracking-wider text-slate">Governance decision</p>
        <p className={`font-display text-lg font-semibold ${decisionStyle.text}`}>{governanceDecision}</p>
        {hardOverrideTriggered && !stewardOverrode && (
          <p className="mt-1 font-mono text-xs text-slate">
            Hard override: Restricted-sensitivity PII combined with duplicate values in an ID column forces
            rejection regardless of the weighted score.
          </p>
        )}
        {hardOverrideTriggered && stewardOverrode && (
          <p className="mt-1 font-mono text-xs text-slate">
            The automatic assessment triggered a hard-override rejection (Restricted-sensitivity PII combined
            with duplicate values in an ID column), but a data steward reviewed and approved it anyway.
          </p>
        )}
      </div>
    </div>
  )
}
