import { useEffect, useState } from 'react'

import { t } from '../i18n/uk'
import { API_URL } from '../lib/config'

type Status = { kind: 'checking' } | { kind: 'ok'; version: string } | { kind: 'error' }

/** Small badge that pings GET /health. Proves frontend -> backend + CORS work. */
export function ApiStatus() {
  const [status, setStatus] = useState<Status>({ kind: 'checking' })

  useEffect(() => {
    // Abort the request if the component unmounts before it finishes.
    const controller = new AbortController()

    fetch(`${API_URL}/health`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return response.json() as Promise<{ version: string }>
      })
      .then((data) => setStatus({ kind: 'ok', version: data.version }))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setStatus({ kind: 'error' })
      })

    return () => controller.abort()
  }, [])

  const dotColor = {
    checking: 'bg-muted',
    ok: 'bg-success',
    error: 'bg-danger',
  }[status.kind]

  const label =
    status.kind === 'ok'
      ? t.apiStatus.ok(status.version)
      : status.kind === 'error'
        ? t.apiStatus.error
        : t.apiStatus.checking

  return (
    <div className="inline-flex items-center gap-2 rounded-full border border-border px-3 py-1 text-sm text-muted">
      <span className={`h-2 w-2 rounded-full ${dotColor}`} aria-hidden="true" />
      {label}
    </div>
  )
}
