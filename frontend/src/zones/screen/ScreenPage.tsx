import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router'

import { JoinQr, Leaderboard, Timer } from '../../components/game'
import { AccentLast } from '../../components/decor'
import { Spotlit } from '../../components/Mascot'
import { Accent } from '../../components/ui'
import { useGame } from '../../game/context'
import { GameProvider } from '../../game/GameProvider'
import { useCountdown } from '../../game/useCountdown'
import { errorText, t } from '../../i18n'
import { WS_URL } from '../../lib/config'
import { cleanGameCode, gameSocketUrl, joinLink, readScreenToken } from '../../lib/urls'
import type { Phase, Standing } from '../../realtime/protocol'
import { screenSound } from '../../lib/storage'
import { cueForPhase, SoundBoard, tickSecond } from './sound'

// Sizes use vh so the 16:9 projector picture scales with the screen.

/** /screen/:code#t=<screen token> */
export function ScreenPage() {
  const code = cleanGameCode(useParams().code ?? '')
  const token = readScreenToken(window.location.hash)

  if (!code || !token) return <NoToken />

  const url = gameSocketUrl(WS_URL, code, { screen_token: token })
  return (
    <GameProvider key={url} url={url}>
      <Screen />
    </GameProvider>
  )
}

/** The room screen was opened without its link: say where to get it. */
function NoToken() {
  return (
    <div className="flex h-full w-full items-center justify-center gap-[6vh]">
      <Spotlit pose="mic" size="calc(40vh * var(--s))" />
      <div className="flex max-w-[50%] flex-col gap-[2.4vh]">
        <p className="eyebrow text-[calc(1.6vh*var(--s))]!">{t.screen.title}</p>
        <h1 className="font-display text-[calc(5.5vh*var(--s))] leading-tight font-semibold">
          <AccentLast text={t.screen.noTokenTitle} />
        </h1>
        <p className="text-[calc(2.6vh*var(--s))] leading-relaxed text-muted">{t.screen.noToken}</p>
        <p className="text-[calc(2vh*var(--s))] text-muted">{t.screen.keysHint}</p>
      </div>
    </div>
  )
}

function Screen() {
  const { view, fatal } = useGame()

  if (fatal) return <p className="text-[calc(4vh*var(--s))] text-danger">{errorText(fatal.code)}</p>
  if (!view.ready) return <p className="text-[calc(3vh*var(--s))] text-muted">{t.common.loading}</p>

  return (
    <div className="relative flex h-full w-full flex-col">
      {view.connection !== 'open' && (
        <span className="absolute top-0 right-0 text-[calc(1.8vh*var(--s))] text-muted">{t.connection[view.connection]}</span>
      )}
      <PhaseView />
      <SoundControl />
    </div>
  )
}

/** Sounds follow the game: a tick in the last 5 s, a chime on reveal, a fanfare at the end. M mutes. */
function SoundControl() {
  const { view, clockOffset } = useGame()
  const [board] = useState(() => new SoundBoard())
  const [muted, setMuted] = useState(() => screenSound.get() === 'off')
  const [unlocked, setUnlocked] = useState(false)
  const mutedRef = useRef(muted)

  useEffect(() => {
    mutedRef.current = muted
    screenSound.set(muted ? 'off' : 'on')
  }, [muted])

  // Browsers allow audio only after an interaction with the page.
  useEffect(() => {
    const unlock = () => {
      board.unlock()
      setUnlocked(true)
    }
    const onKey = (event: KeyboardEvent) => {
      unlock()
      if (event.code === 'KeyM' && !event.ctrlKey && !event.metaKey && !event.altKey) setMuted((m) => !m)
    }
    window.addEventListener('pointerdown', unlock)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('pointerdown', unlock)
      window.removeEventListener('keydown', onKey)
    }
  }, [board])

  const previousPhase = useRef<Phase | null>(null)
  useEffect(() => {
    const cue = cueForPhase(previousPhase.current, view.phase)
    previousPhase.current = view.phase
    if (cue && !mutedRef.current) board.play(cue)
  }, [board, view.phase])

  const previousTeams = useRef(view.teams.length)
  useEffect(() => {
    if (view.phase === 'lobby' && view.teams.length > previousTeams.current && !mutedRef.current) board.play('join')
    previousTeams.current = view.teams.length
  }, [board, view.phase, view.teams.length])

  const active = view.phase === 'question_active'
  const left = useCountdown(active ? (view.timer?.ends_at ?? null) : null, clockOffset)
  const second = active ? tickSecond(left) : null
  useEffect(() => {
    if (second !== null && !mutedRef.current) board.play('tick')
  }, [board, second])

  return (
    <button
      type="button"
      onClick={() => setMuted((m) => !m)}
      aria-pressed={!muted}
      className="absolute right-0 bottom-0 rounded-full bg-surface px-[1.4vh] py-[0.6vh] text-[calc(1.6vh*var(--s))] text-muted hover:text-text"
    >
      {muted ? t.screen.soundOff : unlocked ? t.screen.soundOn : t.screen.soundUnlock}
    </button>
  )
}

function PhaseView() {
  const { view } = useGame()
  switch (view.phase) {
    case 'lobby':
      return <Lobby />
    case 'question_active':
      return <QuestionView />
    case 'question_closed':
    case 'review':
      return <QuestionView closed />
    case 'answer_revealed':
      return <RevealView />
    case 'leaderboard':
      return <BoardView title={t.game.leaderboard} />
    case 'finished':
      return <Podium />
  }
}

function Lobby() {
  const { view } = useGame()
  const origin = window.location.origin
  return (
    <div className="grid h-full grid-cols-[auto_1fr] items-center gap-[6vh]">
      <div className="flex flex-col items-center gap-[2vh]">
        <JoinQr url={joinLink(origin, view.code)} size={Math.round(window.innerHeight * 0.38)} />
        <p className="text-[calc(2.4vh*var(--s))] text-muted">{t.screen.scanToJoin}</p>
      </div>
      <div className="flex flex-col gap-[2.5vh]">
        <div className="flex items-center gap-[2vh]">
          <Spotlit pose="mic" size="calc(20vh * var(--s))" />
          <h1 className="font-display text-[calc(5vh*var(--s))] leading-tight font-semibold">
            <AccentLast text={view.quizTitle} />
          </h1>
        </div>
        <div>
          <p className="text-[calc(2.4vh*var(--s))] text-muted hall:hidden">
            {t.screen.orGoTo} {origin.replace(/^https?:\/\//, '')}/play
          </p>
          <p className="neon glow-text font-mono text-[calc(11vh*var(--s))] leading-none font-bold tracking-[0.15em] text-primary-text">{view.code}</p>
        </div>
        <div>
          <p className="mb-[1vh] text-[calc(2.4vh*var(--s))] text-muted">
            {t.game.teams} · {view.teams.length}
          </p>
          <ul className="flex flex-wrap gap-[1vh]">
            {view.teams.map((team) => (
              <li key={team.id} className="animate-[pop_300ms_ease-out] rounded-full border border-border bg-surface-raised px-[2vh] py-[0.9vh] text-[calc(2.6vh*var(--s))] font-bold">
                {team.name}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  )
}

function QuestionHeader() {
  const { view } = useGame()
  const q = view.question!
  return (
    <div className="flex items-center justify-between text-[calc(2.6vh*var(--s))] text-muted">
      <span className="hall:invisible">{t.game.round(q.round.number, q.round.title)}</span>
      <span>
        {t.game.questionOf(q.number, q.total)} · {t.common.points(q.points)}
      </span>
    </div>
  )
}

function QuestionView({ closed = false }: { closed?: boolean }) {
  const { view } = useGame()
  if (!view.question) return null
  return (
    <div className="flex h-full flex-col gap-[3vh]">
      <QuestionHeader />
      <p className="flex flex-1 items-center justify-center text-center font-display text-[calc(6vh*var(--s))] leading-tight font-bold whitespace-pre-line">
        {view.question.text}
      </p>
      {closed ? (
        <p className="text-center text-[calc(5vh*var(--s))] font-bold text-primary-text">
          {t.game.timeUp} <span className="text-muted">{t.game.checking}</span>
        </p>
      ) : (
        <Timer size="xl" />
      )}
      {view.answersCount && (
        <p className="text-center text-[calc(3.2vh*var(--s))]">{t.game.answered(view.answersCount.submitted, view.answersCount.total)}</p>
      )}
    </div>
  )
}

function RevealView() {
  const { view } = useGame()
  return (
    <div className="flex h-full flex-col gap-[3vh]">
      {view.question && <QuestionHeader />}
      <p className="text-center text-[calc(3.5vh*var(--s))] text-muted">{view.question?.text}</p>
      <div className="flex flex-1 flex-col items-center justify-center gap-[2vh]">
        {view.correctCount !== null && view.correctCount > 0 && (
          <div className="animate-[pop_500ms_ease-out]">
            <Spotlit pose="cheer" size="calc(22vh * var(--s))" />
          </div>
        )}
        <p className="text-[calc(3vh*var(--s))] text-muted">{t.game.correctAnswerIs}</p>
        <p
          key={view.reveal?.correct_answer}
          className="glow-text animate-[reveal_700ms_ease-out] text-center font-display text-[calc(9vh*var(--s))] leading-none font-semibold text-success"
        >
          {view.reveal?.correct_answer}
        </p>
        {view.reveal?.explanation && (
          <p className="max-w-[80%] text-center text-[calc(3vh*var(--s))] text-muted hall:hidden">{view.reveal.explanation}</p>
        )}
      </div>
      {view.correctCount !== null && view.answersCount && (
        <p className="text-center text-[calc(3.2vh*var(--s))]">{t.game.correctCount(view.correctCount, view.answersCount.total)}</p>
      )}
    </div>
  )
}

function BoardView({ title }: { title: string }) {
  const { view } = useGame()
  return (
    <div className="flex h-full flex-col gap-[3vh]">
      <h1 className="text-center font-display text-[calc(5vh*var(--s))] font-semibold">
        <Accent>{title}</Accent>
      </h1>
      <div className="mx-auto w-[70%] overflow-hidden">
        <Leaderboard standings={view.leaderboard ?? []} size="xl" />
      </div>
    </div>
  )
}

function Podium() {
  const { view } = useGame()
  const standings = view.leaderboard ?? []
  const top = standings.filter((s) => s.place <= 3)
  const rest = standings.filter((s) => s.place > 3)
  // Classic podium order: 2nd, 1st, 3rd.
  const order = [2, 1, 3]
  const heights: Record<number, string> = { 1: 'h-[30vh]', 2: 'h-[22vh]', 3: 'h-[16vh]' }

  return (
    <div className="flex h-full flex-col gap-[3vh]">
      <div className="flex items-center justify-center gap-[2vh]">
        <Spotlit pose="cup" size="calc(18vh * var(--s))" />
        <h1 className="font-display text-[calc(5vh*var(--s))] font-semibold">
          <Accent>{t.screen.podium}</Accent>
        </h1>
      </div>
      <div className="flex flex-1 items-end justify-center gap-[2vh]">
        {order.map((place) => {
          const teams = top.filter((s) => s.place === place)
          if (teams.length === 0) return null
          return (
            <div key={place} className="flex w-[22%] flex-col items-center gap-[1vh]">
              {teams.map((s: Standing) => (
                <p key={s.team_id} className="text-center text-[calc(3vh*var(--s))] font-semibold">
                  {s.name} <span className="text-muted">· {s.score}</span>
                </p>
              ))}
              <div
                className={`glow-button flex w-full items-start justify-center rounded-t-[3vh] bg-linear-to-b from-primary-hi via-primary to-primary-lo pt-[1.5vh] font-display text-[calc(7vh*var(--s))] font-semibold text-primary-contrast ${heights[place]}`}
              >
                {place}
              </div>
            </div>
          )
        })}
      </div>
      {rest.length > 0 && (
        <p className="text-center text-[calc(2.4vh*var(--s))] text-muted">
          {rest.map((s) => `${s.place}. ${s.name} (${s.score})`).join(' · ')}
        </p>
      )}
    </div>
  )
}
