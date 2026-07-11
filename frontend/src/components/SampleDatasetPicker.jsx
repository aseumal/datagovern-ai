import { useEffect, useState } from 'react'

const API_BASE = '/api'

export default function SampleDatasetPicker({ onSelect }) {
  const [samples, setSamples] = useState([])
  const [error, setError] = useState(null)

  useEffect(() => {
    let cancelled = false

    async function loadSamples() {
      try {
        const response = await fetch(`${API_BASE}/datasets`)
        const data = await response.json()
        if (!response.ok || cancelled) return

        const sampleEntries = data.datasets.filter((entry) => entry.is_sample)
        setSamples(sampleEntries)
      } catch {
        if (!cancelled) setError('Could not load sample datasets.')
      }
    }

    loadSamples()
    return () => {
      cancelled = true
    }
  }, [])

  if (error || samples.length === 0) {
    return null
  }

  return (
    <div className="mt-4">
      <label htmlFor="sample-dataset-select" className="font-mono text-xs uppercase tracking-wide text-slate">
        …or choose a sample dataset to explore its results immediately
      </label>
      <select
        id="sample-dataset-select"
        defaultValue=""
        onChange={(event) => {
          const datasetId = event.target.value
          if (datasetId) onSelect(datasetId)
          event.target.value = ''
        }}
        className="mt-2 w-full rounded-sm border border-rule bg-paper-raised px-3 py-2 font-mono text-sm text-ink focus:border-ochre focus:outline-none"
      >
        <option value="" disabled>
          Choose a sample dataset…
        </option>
        {samples.map((sample) => (
          <option key={sample.dataset_id} value={sample.dataset_id}>
            {sample.sample_label || sample.filename}
          </option>
        ))}
      </select>
    </div>
  )
}
