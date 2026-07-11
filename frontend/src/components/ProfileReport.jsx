const LEVEL_STYLES = {
  Good: { text: 'text-moss', bg: 'bg-moss-soft', border: 'border-moss' },
  Fair: { text: 'text-ochre', bg: 'bg-ochre-soft', border: 'border-ochre' },
  Poor: { text: 'text-oxblood', bg: 'bg-oxblood-soft', border: 'border-oxblood' },
}

function FlagList({ title, items, renderItem }) {
  if (!items || items.length === 0) return null
  return (
    <div className="mt-4 space-y-2">
      {items.map((item, i) => (
        <div key={i} className="rounded-sm border border-oxblood bg-oxblood-soft px-4 py-2">
          <p className="font-mono text-xs text-oxblood">
            &#9888; {title}: {renderItem(item)}
          </p>
        </div>
      ))}
    </div>
  )
}

export default function ProfileReport({ profiling }) {
  const {
    column_profiles: columnProfiles,
    duplicate_id_details: duplicateIdDetails,
    invalid_email_columns: invalidEmailColumns,
    invalid_date_columns: invalidDateColumns,
    quality_score: qualityScore,
    quality_level: qualityLevel,
  } = profiling

  const levelStyle = LEVEL_STYLES[qualityLevel] ?? LEVEL_STYLES.Fair

  return (
    <div className="mt-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-slate">Data quality profile</p>
          <h2 className="font-display text-2xl text-ink">Profiler findings</h2>
        </div>
        <div className={`stamp px-3 py-1.5 ${levelStyle.bg}`}>
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate">Quality score</p>
          <p className={`font-mono text-xs font-semibold ${levelStyle.text}`}>
            {qualityScore} / 100 &middot; {qualityLevel}
          </p>
        </div>
      </div>

      <div className="ledger-rule mt-4" />

      <FlagList
        title="Duplicate values in ID column"
        items={duplicateIdDetails}
        renderItem={(item) => `${item.column} (${item.duplicate_count} duplicate value${item.duplicate_count === 1 ? '' : 's'})`}
      />
      <FlagList
        title="Invalid email format"
        items={invalidEmailColumns}
        renderItem={(item) => `${item.column} (${item.invalid_count} invalid value${item.invalid_count === 1 ? '' : 's'}, e.g. ${item.examples[0]})`}
      />
      <FlagList
        title="Invalid date format"
        items={invalidDateColumns}
        renderItem={(item) => `${item.column} (${item.invalid_count} invalid value${item.invalid_count === 1 ? '' : 's'}, e.g. ${item.examples[0]})`}
      />

      <div className="mt-6 overflow-x-auto rounded-sm border border-rule bg-paper-raised">
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-rule">
              {['Column', 'Missing %', 'Unique %', 'Type guess'].map((label) => (
                <th
                  key={label}
                  className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium uppercase tracking-wide text-slate"
                >
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {columnProfiles.map((profile, i) => (
              <tr key={profile.column} className={i % 2 === 1 ? 'bg-paper' : undefined}>
                <td className="whitespace-nowrap px-4 py-2.5 font-mono text-sm text-ink">{profile.column}</td>
                <td className="whitespace-nowrap px-4 py-2.5 font-mono text-sm text-ink">
                  {profile.missing_percentage}%
                </td>
                <td className="whitespace-nowrap px-4 py-2.5 font-mono text-sm text-ink">
                  {profile.unique_percentage}%
                </td>
                <td className="whitespace-nowrap px-4 py-2.5 font-mono text-sm text-ink">{profile.dtype_guess}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
