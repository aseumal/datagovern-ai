import { useCallback, useRef, useState } from 'react'

const API_BASE = '/api'

export default function UploadBox({ onUploaded }) {
  const [isDragging, setIsDragging] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState(null)
  const inputRef = useRef(null)

  const uploadFile = useCallback(
    async (file) => {
      if (!file) return
      setError(null)

      if (!file.name.toLowerCase().endsWith('.csv')) {
        setError('Only .csv files are supported right now.')
        return
      }

      setIsUploading(true)
      const formData = new FormData()
      formData.append('file', file)

      try {
        const response = await fetch(`${API_BASE}/datasets/upload`, {
          method: 'POST',
          body: formData,
        })
        const data = await response.json()

        if (!response.ok) {
          setError(data.detail || 'Upload failed. Please check the file and try again.')
          return
        }

        onUploaded(data)
      } catch {
        setError('Could not reach the backend. Is the API server running on port 8000?')
      } finally {
        setIsUploading(false)
      }
    },
    [onUploaded],
  )

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault()
      setIsDragging(false)
      const file = e.dataTransfer.files?.[0]
      uploadFile(file)
    },
    [uploadFile],
  )

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setIsDragging(true)
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        className={`cursor-pointer rounded-sm border-2 border-dashed p-10 text-center transition-colors ${
          isDragging
            ? 'border-ink bg-ochre-soft'
            : 'border-rule bg-paper-raised hover:border-ink-soft'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".csv"
          className="hidden"
          onChange={(e) => uploadFile(e.target.files?.[0])}
        />

        <p className="font-display text-lg text-ink">
          {isUploading ? 'Receiving dataset…' : 'Drop a CSV file here, or click to browse'}
        </p>
        <p className="mt-2 font-mono text-xs text-slate">
          Intake accepts .csv only &middot; parsed and validated on arrival
        </p>
      </div>

      {error && (
        <div className="mt-4 rounded-sm border border-oxblood bg-oxblood-soft px-4 py-3">
          <p className="font-mono text-sm text-oxblood">{error}</p>
        </div>
      )}
    </div>
  )
}
