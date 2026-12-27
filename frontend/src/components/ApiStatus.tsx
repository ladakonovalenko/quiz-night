import { useEffect, useState } from 'react'

import { t } from '../i18n'
import { API_URL } from '../lib/config'
import { Spotlit } from './Mascot'
import { Accent, Dots } from './ui'

type Status = { kind: 'checking' } | { kind: 'waking' } | { kind: 'ok'; version: string } | { kind: 'error' }

/** A sleeping free server needs about a minute to start (audit A-06): keep trying this long. */
export const WAKE_RETRY_MS = 5_000
export const WAKE_GIVE_UP_MS = 120_000

/** Small badge that pings GET /health. Proves frontend -> backend + CORS work. */
export function ApiStatus({ wakingCard = false }: { wakingCard?: boolean }) {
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

  const chip = (
    <div role="status" className="inline-flex items-center gap-2 self-start rounded-full border border-border px-3 py-1.5 text-sm text-muted">
      <span className={`h-2 w-2 rounded-full ${dotColor}`} aria-hidden="true" />
      {label}
    </div>
  )
  if (!wakingCard || status.kind !== 'waking') return chip

  // A free server sleeps between games: explain the wait instead of a bare spinner (design D-78).
  return (
    <div className="flex w-full flex-col gap-4">
      {chip}
      <div className="card-depth flex flex-wrap items-center gap-6 rounded-card border border-border p-6">
        <div className="bob">
          <Spotlit pose="ok" size={150} />
        </div>
        <div className="flex min-w-0 flex-[1_1_16rem] flex-col gap-2">
          <p className="font-display text-2xl font-semibold">
            {t.apiStatus.wakingWho} <Accent>{t.apiStatus.wakingTitle}</Accent>
          </p>
          <p className="text-sm leading-relaxed text-muted">{t.apiStatus.wakingLead}</p>
          <Dots />
        </div>
      </div>
    </div>
  )
}
