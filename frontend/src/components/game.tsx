// Components shared by the host, team and screen zones.

import { QRCodeSVG } from 'qrcode.react'
import { useLayoutEffect, useMemo, useRef, type ReactNode } from 'react'

import { useGame } from '../game/context'
import { placeMoves } from '../game/placeMoves'
import { useCountdown } from '../game/useCountdown'
import { errorText, t } from '../i18n'
import type { Standing } from '../realtime/protocol'
import { formatCountdown } from '../realtime/timeSync'
import { Spotlit } from './Mascot'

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

/** Ticks around the dial: lit ones show the time left (design D-78). */
const TICKS = Array.from({ length: 40 }, (_, i) => {
  const angle = (-90 + (360 * i) / 40) * (Math.PI / 180)
  const point = (r: number) => [50 + r * Math.cos(angle), 50 + r * Math.sin(angle)] as const
  const [x1, y1] = point(37)
  const [x2, y2] = point(46)
  return { x1, y1, x2, y2, major: i % 4 === 0 }
})

/** Countdown to the server's ends_at, as a dial of ticks. `size` = md (host/team) or xl (projector). */
export function Timer({ size = 'md' }: { size?: 'md' | 'xl' }) {
  const { view, clockOffset } = useGame()
  const total = (view.question?.answer_time_sec ?? 1) * 1000
  // Clock offsets are estimates: a few ms of error must not show "0:21" for a 20 s question.
  const left = Math.min(total, useCountdown(view.timer?.ends_at ?? null, clockOffset))
  const share = Math.min(1, left / total)
  const urgent = left <= 5000
  const lit = Math.ceil(share * TICKS.length)
  const xl = size === 'xl'

  return (
    <div
      role="timer"
      aria-live="off"
      className={`relative shrink-0 self-center ${xl ? 'size-[calc(26vh*var(--s))]' : 'size-36'} ${
        urgent && xl && left > 0 ? 'animate-[urgent_1s_ease-in-out_infinite]' : ''
      }`}
    >
      <svg viewBox="0 0 100 100" className="glow-icon absolute inset-0 size-full" aria-hidden="true">
        {TICKS.map((tick, i) => (
          <line
            key={i}
            x1={tick.x1}
            y1={tick.y1}
            x2={tick.x2}
            y2={tick.y2}
            strokeWidth={tick.major ? 3 : 2}
            strokeLinecap="round"
            className={i < lit ? (urgent ? 'stroke-danger' : 'stroke-primary') : 'stroke-border'}
          />
        ))}
      </svg>
      <span
        className={`absolute inset-0 flex items-center justify-center font-display font-semibold tabular-nums ${urgent ? 'text-danger' : 'text-text'} ${
          xl ? 'text-[calc(6vh*var(--s))]' : 'text-2xl'
        }`}
      >
        {formatCountdown(left)}
      </span>
    </div>
  )
}

export function JoinQr({ url, size = 180 }: { url: string; size?: number }) {
  return (
    <div className="inline-block rounded-[1.25rem] bg-white p-3 shadow-[0_20px_40px_-24px_var(--color-shadow)]">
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
          className={`flex items-center gap-4 ${
            s.place === 1 ? 'glow-button bg-primary text-primary-contrast' : 'border border-border bg-surface-raised'
          } ${big ? 'rounded-[2.4vh] px-[2.4vh] py-[1.4vh] text-[calc(3.2vh*var(--s))]' : 'rounded-[1.4rem] px-5 py-3'}`}
        >
          <span className={`w-10 text-center font-display font-semibold ${s.place === 1 ? '' : s.place <= 3 ? 'text-primary-text' : 'text-muted'}`}>
            {s.place}
          </span>
          <span className="flex-1 truncate font-semibold">{s.name}</span>
          <PlaceMove move={moves.get(s.team_id) ?? 0} onPrimary={s.place === 1} />
          {s.delta > 0 && <span className={s.place === 1 ? 'font-bold' : 'text-success'}>+{s.delta}</span>}
          <span className="w-16 text-right font-display font-semibold tabular-nums">{s.score}</span>
        </li>
      ))}
    </ol>
  )
}

function PlaceMove({ move, onPrimary }: { move: number; onPrimary: boolean }) {
  if (move === 0) return null
  const up = move > 0
  return (
    <span className={`font-bold tabular-nums ${onPrimary ? '' : up ? 'text-success' : 'text-danger'}`} aria-label={up ? t.game.movedUp(move) : t.game.movedDown(-move)}>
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
      className="fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-md items-center gap-3 rounded-[1.4rem] border border-danger/60 bg-surface p-4 shadow-lg"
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
      <Spotlit pose="ok" size={200} />
      <p className="font-display text-2xl font-semibold">{errorText(code)}</p>
      {children}
    </div>
  )
}
