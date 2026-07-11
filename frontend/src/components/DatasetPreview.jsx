export default function DatasetPreview({ dataset }) {
  const { filename, dataset_id, validation, preview } = dataset

  return (
    <div className="mt-8">
      {/* Case file header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-wide text-slate">Dataset on file</p>
          <h2 className="font-display text-2xl text-ink">{filename}</h2>
        </div>
        <div className="stamp bg-paper-raised px-3 py-1.5">
          <p className="font-mono text-[10px] uppercase tracking-wider text-slate">Case ID</p>
          <p className="font-mono text-xs text-ink-soft">{dataset_id.slice(0, 8)}</p>
        </div>
      </div>

      <div className="ledger-rule mt-4" />

      {/* Validation summary */}
      <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 font-mono text-xs text-slate">
        <span>delimiter: <span className="text-ink">{JSON.stringify(validation.detected_delimiter)}</span></span>
        <span>encoding: <span className="text-ink">{validation.detected_encoding}</span></span>
        <span>rows: <span className="text-ink">{preview.total_row_count}</span></span>
        <span>columns: <span className="text-ink">{preview.total_column_count}</span></span>
      </div>

      {validation.warnings?.length > 0 && (
        <div className="mt-4 space-y-2">
          {validation.warnings.map((warning, i) => (
            <div key={i} className="rounded-sm border border-ochre bg-ochre-soft px-4 py-2">
              <p className="font-mono text-xs text-ochre">&#9888; {warning}</p>
            </div>
          ))}
        </div>
      )}

      {/* Preview table */}
      <div className="mt-6 overflow-x-auto rounded-sm border border-rule bg-paper-raised">
        <table className="w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-rule">
              {preview.columns.map((col) => (
                <th
                  key={col}
                  className="whitespace-nowrap px-4 py-3 font-mono text-xs font-medium uppercase tracking-wide text-slate"
                >
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.rows.map((row, i) => (
              <tr key={i} className={i % 2 === 1 ? 'bg-paper' : undefined}>
                {preview.columns.map((col) => (
                  <td key={col} className="whitespace-nowrap px-4 py-2.5 font-mono text-sm text-ink">
                    {row[col] === null || row[col] === '' ? (
                      <span className="text-oxblood italic">empty</span>
                    ) : (
                      row[col]
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="mt-2 font-mono text-xs text-slate">
        Showing first {preview.rows.length} of {preview.total_row_count} rows
      </p>
    </div>
  )
}
