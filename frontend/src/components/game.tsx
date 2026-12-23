// Components shared by the host, team and screen zones.

import { QRCodeSVG } from 'qrcode.react'
import { useLayoutEffect, useMemo, useRef, type ReactNode } from 'react'

import { useGame } from '../game/context'
import { placeMoves } from '../game/placeMoves'
import { useCountdown } from '../game/useCountdown'
import { errorText, t } from '../i18n'
import type { Standing } from '../realtime/protocol'
import { formatCountdown } from '../realtime/timeSync'

export function ConnectionBadge() {
  const { view } = useGame()
  const dot = {
    connecting: 'bg-muted',
    open: 'bg-success',
    reconnecting: 'bg-primary animate-pulse',
    closed: 'bg-danger',
  }[view.connection]
  return (
    <span className="inline-flex items-center gap-2 text-sm text-muted" aria-live="polite">
      <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden="true" />
      {t.connection[view.connection]}
    </span>
  )
}

/** Countdown to the server's ends_at. `size` = small (host/team) or huge (projector). */
export function Timer({ size = 'md' }: { size?: 'md' | 'xl' }) {
  const { view, clockOffset } = useGame()
  const total = (view.question?.answer_time_sec ?? 1) * 1000
  // Clock offsets are estimates: a few ms of error must not show "0:21" for a 20 s question.
  const left = Math.min(total, useCountdown(view.timer?.ends_at ?? null, clockOffset))
  const share = Math.min(1, left / total)
  const urgent = left <= 5000

  return (
    <div className="flex flex-col items-center gap-2" role="timer" aria-live="off">
      <span
        className={`font-display font-bold tabular-nums ${urgent ? 'text-danger' : 'text-primary'} ${
          urgent && size === 'xl' && left > 0 ? 'animate-[urgent_1s_ease-in-out_infinite]' : ''
        } ${
          size === 'xl' ? 'neon text-[calc(12vh*var(--s))] leading-none' : 'text-4xl'
        }`}
      >
        {formatCountdown(left)}
      </span>
      <div className={`w-full overflow-hidden rounded-full bg-surface-raised ${size === 'xl' ? 'h-[1.2vh]' : 'h-2'}`}>
        <div
          className={`h-full rounded-full transition-[width] duration-100 ease-linear ${urgent ? 'bg-danger' : 'bg-primary'}`}
          style={{ width: `${share * 100}%` }}
        />
      </div>
    </div>
  )
}

export function JoinQr({ url, size = 180 }: { url: string; size?: number }) {
  return (
    <div className="inline-block rounded-card bg-white p-3">
      <QRCodeSVG value={url} size={size} marginSize={0} role="img" title={t.game.joinQr} />
    </div>
  )
}

/**
 * Leaderboard with FLIP animation: when places change, rows slide to their new spot.
 * F-irst: remember where each row was. L-ast: React renders the new order.
 * I-nvert: move each row back to its old spot instantly. P-lay: animate to zero offset.
 */
export function Leaderboard({ standings, size = 'md' }: { standings: Standing[]; size?: 'md' | 'xl' }) {
  const rows = useRef(new Map<number, HTMLLIElement>())
  const previousTops = useRef(new Map<number, number>())
  // How many places each team moved with the last question (positive = up).
  const moves = useMemo(() => placeMoves(standings), [standings])

  useLayoutEffect(() => {
    const newTops = new Map<number, number>()
    rows.current.forEach((element, teamId) => {
      const top = element.getBoundingClientRect().top
      newTops.set(teamId, top)
      const oldTop = previousTops.current.get(teamId)
      if (oldTop === undefined || oldTop === top) return
      element.style.transition = 'none'
      element.style.transform = `translateY(${oldTop - top}px)` // invert
      requestAnimationFrame(() => {
        element.style.transition = 'transform 700ms cubic-bezier(0.2, 0.8, 0.2, 1)'
        element.style.transform = '' // play
      })
    })
    previousTops.current = newTops
  }, [standings])

  if (standings.length === 0) return <p className="text-muted">{t.game.noTeamsYet}</p>

  const big = size === 'xl'
  return (
    <ol className={`flex w-full flex-col ${big ? 'gap-[1vh]' : 'gap-2'}`}>
      {standings.map((s) => (
        <li
          key={s.team_id}
          ref={(el) => {
            if (el) rows.current.set(s.team_id, el)
            else rows.current.delete(s.team_id)
          }}
          className={`flex items-center gap-4 rounded-card bg-surface-raised ${big ? 'px-[2vh] py-[1.2vh] text-[calc(3.2vh*var(--s))]' : 'px-4 py-2.5'}`}
        >
          <span className={`w-10 text-center font-bold ${s.place <= 3 ? 'text-primary' : 'text-muted'}`}>
            {s.place}
          </span>
          <span className="flex-1 truncate font-semibold">{s.name}</span>
          <PlaceMove move={moves.get(s.team_id) ?? 0} />
          {s.delta > 0 && <span className="text-success">+{s.delta}</span>}
          <span className="w-16 text-right font-bold tabular-nums">{s.score}</span>
        </li>
      ))}
    </ol>
  )
}

function PlaceMove({ move }: { move: number }) {
  if (move === 0) return null
  const up = move > 0
  return (
    <span className={`font-bold tabular-nums ${up ? 'text-success' : 'text-danger'}`} aria-label={up ? t.game.movedUp(move) : t.game.movedDown(-move)}>
      <span aria-hidden="true">
        {up ? '▲' : '▼'} {Math.abs(move)}
      </span>
    </span>
  )
}

/** Shows the last game error (e.g. "Спершу перевірте всі відповіді") until dismissed. */
export function GameErrorToast() {
  const { view, dismissError } = useGame()
  if (!view.lastError) return null
  return (
    <div
      role="alert"
      className="fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-md items-center gap-3 rounded-card border border-danger/60 bg-surface p-4 shadow-lg"
    >
      <span className="flex-1 text-danger">{errorText(view.lastError.code, view.lastError.message)}</span>
      <button type="button" className="text-muted hover:text-text" onClick={dismissError} aria-label={t.common.close}>
        ✕
      </button>
    </div>
  )
}

/** Full-page message for fatal socket closes (bad token, unknown game...). */
export function FatalMessage({ code, children }: { code: number; children?: ReactNode }) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center gap-4 p-8 text-center">
      <p className="text-xl font-semibold">{errorText(code)}</p>
      {children}
    </div>
  )
}
