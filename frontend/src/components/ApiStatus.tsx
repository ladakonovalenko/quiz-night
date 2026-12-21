import { useEffect, useState } from 'react'

import { t } from '../i18n'
import { API_URL } from '../lib/config'

type Status = { kind: 'checking' } | { kind: 'waking' } | { kind: 'ok'; version: string } | { kind: 'error' }

/** A sleeping free server needs about a minute to start (audit A-06): keep trying this long. */
export const WAKE_RETRY_MS = 5_000
export const WAKE_GIVE_UP_MS = 120_000

/** Small badge that pings GET /health. Proves frontend -> backend + CORS work. */
export function ApiStatus() {
  const [status, setStatus] = useState<Status>({ kind: 'checking' })

  useEffect(() => {
    // Abort the request if the component unmounts before it finishes.
    const controller = new AbortController()
    const started = Date.now()
    let timer: ReturnType<typeof setTimeout> | undefined

    const check = () => {
      fetch(`${API_URL}/health`, { signal: controller.signal })
        .then((response) => {
          if (!response.ok) throw new Error(`HTTP ${response.status}`)
          return response.json() as Promise<{ status?: string; version: string }>
        })
        .then((data) => {
          if (data.status !== 'ok') throw new Error('not ready')
          setStatus({ kind: 'ok', version: data.version })
        })
        .catch((error: unknown) => {
          if (error instanceof DOMException && error.name === 'AbortError') return
          // The server may be waking up: say so and try again, up to about two minutes.
          if (Date.now() - started + WAKE_RETRY_MS <= WAKE_GIVE_UP_MS) {
            setStatus({ kind: 'waking' })
            timer = setTimeout(check, WAKE_RETRY_MS)
          } else {
            setStatus({ kind: 'error' })
          }
        })
    }
    check()

    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [])

  const dotColor = {
    checking: 'bg-muted',
    waking: 'bg-primary animate-pulse',
    ok: 'bg-success',
    error: 'bg-danger',
  }[status.kind]

  const label =
    status.kind === 'ok'
      ? t.apiStatus.ok(status.version)
      : status.kind === 'error'
        ? t.apiStatus.error
        : status.kind === 'waking'
          ? t.apiStatus.waking
          : t.apiStatus.checking

  return (
    <div role="status" className="inline-flex items-center gap-2 rounded-full border border-border px-3 py-1 text-sm text-muted">
      <span className={`h-2 w-2 rounded-full ${dotColor}`} aria-hidden="true" />
      {label}
    </div>
  )
}
