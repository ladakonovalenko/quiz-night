import { useEffect, useState, type FormEvent } from 'react'
import { Link, Navigate, useParams } from 'react-router'

import { ConnectionBadge, FatalMessage, GameErrorToast, Leaderboard, Timer } from '../../components/game'
import { Mascot, Spotlit } from '../../components/Mascot'
import { Button, Card, Chip, CtaIcon, ctaLinkClass, Dots } from '../../components/ui'
import { useGame } from '../../game/context'
import { myStanding } from '../../game/gameReducer'
import { GameProvider } from '../../game/GameProvider'
import { errorText, t } from '../../i18n'
import { WS_URL } from '../../lib/config'
import { teamSessions } from '../../lib/storage'
import { limitChars, LIMITS } from '../../lib/text'
import { cleanGameCode, gameSocketUrl } from '../../lib/urls'
import { queueDecision, type QueuedAnswer } from './answerQueue'

/** The team's phone during the game. The token comes from localStorage. */
export function PlayGamePage() {
  const code = cleanGameCode(useParams().code ?? '')
  const session = teamSessions.get(code)
  if (!session) return <Navigate to={`/play/${code}`} replace />

  const url = gameSocketUrl(WS_URL, code, { team_token: session.token })
  return (
    <GameProvider key={url} url={url}>
      <TeamGame code={code} />
    </GameProvider>
  )
}

/** Answers typed offline: kept here (above the phase views) so a drop is still reported after the question ends. */
function useAnswerQueue() {
  const { view, send } = useGame()
  const [queued, setQueued] = useState<QueuedAnswer | null>(null)
  const [dropped, setDropped] = useState<QueuedAnswer | null>(null)
  const decision = queueDecision(queued, view)

  useEffect(() => {
    if (!queued || decision === 'wait') return
    // Syncing with the socket (an external system), so setting state here is intended.
    // oxlint-disable-next-line react/set-state-in-effect
    if (decision === 'drop') setDropped(queued)
    else if (!send('submit_answer', { question_id: queued.questionId, text: queued.text })) return
    setQueued(null)
  }, [decision, queued, send])

  const enqueue = (answer: QueuedAnswer) => {
    setDropped(null)
    setQueued(answer)
  }
  return { queued, dropped, enqueue }
}

type AnswerQueue = ReturnType<typeof useAnswerQueue>

function TeamGame({ code }: { code: string }) {
  const { view, fatal } = useGame()
  const queue = useAnswerQueue()

  // The server no longer knows this token: forget it, so the join page starts clean.
  useEffect(() => {
    if (fatal?.kind === 'unauthorized') teamSessions.clear(code)
  }, [fatal, code])

  if (fatal) {
    return (
      <FatalMessage code={fatal.code}>
        {fatal.kind === 'unauthorized' && (
          <>
            <p className="font-display text-xl font-semibold">{t.play.sessionTitle}</p>
            <p className="leading-relaxed text-muted">{t.play.sessionLost}</p>
          </>
        )}
        <Link to={`/play/${code}`} className={`${ctaLinkClass} w-full`}>
          {t.play.joinAgain}
          <CtaIcon />
        </Link>
      </FatalMessage>
    )
  }
  if (!view.ready) return <p className="mt-8 text-center text-muted">{t.common.loading}</p>

  return (
    <div className="flex flex-1 flex-col gap-5 pt-4">
      <header className="flex items-center justify-between gap-3">
        <span className="eyebrow">{view.myName}</span>
        <span className="rounded-full border border-border px-3 py-1.5">
          <ConnectionBadge />
        </span>
      </header>
      {view.connection !== 'open' && (
        <p role="status" className="flex items-center gap-3 rounded-field border border-accent/60 bg-accent/10 px-4 py-3 text-sm font-bold">
          <span className="scale-75">
            <Dots />
          </span>
          {t.play.offline}
        </p>
      )}
      <PhaseView queue={queue} />
      <GameErrorToast />
    </div>
  )
}

function PhaseView({ queue }: { queue: AnswerQueue }) {
  const { view } = useGame()

  switch (view.phase) {
    case 'lobby':
      return <Lobby />
    case 'question_active':
      return <AnswerForm queue={queue} />
    case 'question_closed':
    case 'review':
      return (
        <div className="mt-8 flex flex-col items-center gap-4 text-center">
          <Spotlit pose="ok" size={210}>
            <Magnifier />
          </Spotlit>
          <p className="font-display text-2xl font-semibold text-primary-text">{t.game.timeUp}</p>
          <p className="flex items-center gap-3 font-bold">
            <Dots />
            {t.play.reviewing}
          </p>
          <Card className="w-full">
            <MyAnswerLine />
            {queue.dropped?.questionId === view.question?.id && <p className="mt-2 text-danger">{t.play.queueDropped}</p>}
            <p className="mt-2 text-sm text-muted">{t.play.waitForResults}</p>
          </Card>
        </div>
      )
    case 'answer_revealed':
      return <Result />
    case 'leaderboard':
    case 'finished':
      return <Standing />
  }
}

/** Waiting for the start: who is already in, and a tip every few seconds. */
function Lobby() {
  const { view } = useGame()
  const [tip, setTip] = useState(0)
  useEffect(() => {
    const timer = window.setInterval(() => setTip((i) => (i + 1) % t.play.tips.length), 7000)
    return () => window.clearInterval(timer)
  }, [])

  return (
    <div className="flex flex-1 flex-col gap-5">
      <div className="mt-4 flex items-center gap-4">
        <Spotlit pose="ok" size={110} />
        <p className="font-display text-xl leading-snug font-semibold">{t.play.waiting}</p>
      </div>
      <Card className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3">
          <h2 className="font-bold">{t.play.teamsTitle}</h2>
          <span className="eyebrow">{t.play.teamsInGame(view.teams.length)}</span>
        </div>
        <ul className="flex flex-wrap gap-2">
          {view.teams.map((team) => (
            <li key={team.id} className="animate-[pop_300ms_ease-out]">
              <Chip className={team.name === view.myName ? 'border-primary' : ''}>
                {team.name === view.myName && <span aria-hidden="true">★</span>}
                {team.name}
              </Chip>
            </li>
          ))}
        </ul>
      </Card>
      <Card tone="deep" className="flex flex-col gap-3">
        <p className="eyebrow text-deep-muted!">
          {t.play.tipsLabel} · {tip + 1} / {t.play.tips.length}
        </p>
        <p className="text-lg leading-snug font-bold" aria-live="polite">
          {t.play.tips[tip]}
        </p>
      </Card>
      <div className="flex-1" />
      <p className="text-center text-sm text-muted">{t.play.startHint}</p>
    </div>
  )
}

/** A magnifier over the lion: "checking the answers". Decoration. */
function Magnifier() {
  return (
    <svg aria-hidden="true" viewBox="0 0 64 64" className="bob absolute right-0 bottom-6 size-16">
      <circle cx="26" cy="26" r="16" className="fill-accent/25 stroke-text" strokeWidth="5" />
      <path d="M38 38 L56 56" className="stroke-text" strokeWidth="7" strokeLinecap="round" />
    </svg>
  )
}

function QuestionText() {
  const { view } = useGame()
  const q = view.question
  if (!q) return null
  return (
    <Card tone="deep">
      <p className="eyebrow mb-2 text-deep-muted!">
        {t.game.questionOf(q.number, q.total)} · {t.common.points(q.points)}
      </p>
      <p className="font-display text-xl leading-snug font-semibold whitespace-pre-line">{q.text}</p>
    </Card>
  )
}

function MyAnswerLine() {
  const { view } = useGame()
  if (!view.myAnswer) return <p className="mt-2 text-muted">{t.play.noAnswer}</p>
  return (
    <p className="mt-2">
      {t.play.yourAnswer}: <span className="font-semibold">{t.common.quote(view.myAnswer.text)}</span>
    </p>
  )
}

function AnswerForm({ queue }: { queue: AnswerQueue }) {
  const { view, send } = useGame()
  const [text, setText] = useState('')
  const [editing, setEditing] = useState(false)
  const question = view.question!
  const queued = queue.queued?.questionId === question.id ? queue.queued : null
  const answered = view.myAnswer?.questionId === question.id
  const showForm = (!answered || editing) && !queued

  function submit(event: FormEvent) {
    event.preventDefault()
    // Offline: keep the answer and send it when the socket is back (useAnswerQueue).
    if (!send('submit_answer', { question_id: question.id, text })) queue.enqueue({ questionId: question.id, text })
    setEditing(false)
  }

  return (
    <div className="flex flex-1 flex-col gap-4">
      <QuestionText />
      <Timer />
      {/* Spacer: the answer controls sit in the lower part of the screen, under the thumb. */}
      <div className="flex-1" />
      <Card className="sticky bottom-0 flex flex-col gap-3 shadow-[0_-16px_32px_var(--color-bg)]">
        {queued ? (
          <div role="status" className="flex flex-col gap-3 text-center">
            <p>{t.play.queued(queued.text)}</p>
            <Button disabled className="min-h-14 text-lg">
              {t.play.queuedButton}
            </Button>
          </div>
        ) : showForm ? (
          <form className="flex flex-col gap-3" onSubmit={submit}>
            <input
              aria-label={t.play.yourAnswer}
              placeholder={t.play.answerPlaceholder}
              autoComplete="off"
              enterKeyHint="send"
              className="min-h-15 rounded-field border-2 border-border-strong bg-bg px-5 text-lg focus:border-primary"
              value={text}
              // Not maxLength: it counts "🐱" as 2 (see lib/text.ts).
              onChange={(e) => setText(limitChars(e.target.value, LIMITS.answer))}
            />
            <Button type="submit" variant="cta" disabled={!text.trim()} className="min-h-15 text-lg">
              {t.play.send}
            </Button>
          </form>
        ) : (
          <div className="flex flex-col items-center gap-1 text-center">
            <div className="relative pt-6">
              <Mascot pose="ok" className="size-24" />
              <span aria-hidden="true" className="absolute -top-1 -right-10 scale-75 rounded-2xl border border-border bg-surface-raised px-3 py-2">
                <Dots />
              </span>
            </div>
            <p className="text-lg font-bold text-success">{t.play.accepted}</p>
            <MyAnswerLine />
            <p className="text-sm text-muted">{t.play.canChange}</p>
            <Button
              variant="secondary"
              className="mt-2 min-h-12 w-full"
              onClick={() => {
                setText(view.myAnswer?.text ?? '')
                setEditing(true)
              }}
            >
              {t.play.change}
            </Button>
          </div>
        )}
        {view.lastRejection && <p className="text-center text-danger">{errorText(view.lastRejection)}</p>}
      </Card>
    </div>
  )
}

function Result() {
  const { view } = useGame()
  const answer = view.myAnswer
  return (
    <>
      <QuestionText />
      <Card className="flex flex-col items-center gap-2 text-center">
        <p className="text-sm text-muted">{t.game.correctAnswerIs}</p>
        <p className="font-display text-2xl font-semibold text-success">{view.reveal?.correct_answer}</p>
        {view.reveal?.explanation && <p className="text-muted">{view.reveal.explanation}</p>}
      </Card>
      <Card className="flex flex-col items-center text-center">
        {answer ? (
          <>
            {answer.isCorrect && <Spotlit pose="cheer" size={170} />}
            <p className={`font-display text-3xl font-semibold ${answer.isCorrect ? 'text-success' : 'text-danger'}`}>
              {answer.isCorrect ? t.play.correct : t.play.incorrect}
            </p>
            <MyAnswerLine />
            {answer.isCorrect && answer.pointsAwarded ? (
              <p className="glow-text mt-1 font-display text-4xl font-semibold text-primary-text">{t.play.plusPoints(answer.pointsAwarded)}</p>
            ) : null}
          </>
        ) : (
          <p className="text-muted">{t.play.noAnswer}</p>
        )}
        <p className="mt-4 rounded-full border border-border px-4 py-2 font-bold">{t.play.score(view.myScore)}</p>
      </Card>
    </>
  )
}

function Standing() {
  const { view } = useGame()
  const mine = myStanding(view)
  return (
    <div className="mt-2 flex flex-col gap-4">
      <Card className="flex flex-col items-center gap-3 text-center">
        <p className="eyebrow">{view.phase === 'finished' ? t.game.final : t.game.leaderboard}</p>
        {view.phase === 'finished' && mine && mine.place <= 3 && <Spotlit pose="cup" size={170} />}
        {mine ? (
          <>
            <p className="neon glow-text font-display text-6xl font-semibold text-primary-text">{mine.place}</p>
            <p className="text-xl">{t.play.yourPlace(mine.place, mine.score)}</p>
          </>
        ) : null}
        {view.phase === 'finished' && <p className="mt-2 text-lg font-bold">{t.play.thanks}</p>}
      </Card>
      {view.leaderboard && <Leaderboard standings={view.leaderboard.slice(0, 5)} />}
    </div>
  )
}
