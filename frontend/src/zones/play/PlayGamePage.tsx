import { useEffect, useState, type FormEvent } from 'react'
import { Link, Navigate, useParams } from 'react-router'

import { ConnectionBadge, FatalMessage, GameErrorToast, Timer } from '../../components/game'
import { Mascot } from '../../components/Mascot'
import { Button, Card } from '../../components/ui'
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
        {fatal.kind === 'unauthorized' && <p className="text-muted">{t.play.sessionLost}</p>}
        <Link to={`/play/${code}`} className="text-primary">
          {t.play.join}
        </Link>
      </FatalMessage>
    )
  }
  if (!view.ready) return <p className="mt-8 text-center text-muted">{t.common.loading}</p>

  return (
    <div className="flex flex-1 flex-col gap-4">
      <header className="flex items-center justify-between pt-2">
        <span className="font-semibold">{view.myName}</span>
        <ConnectionBadge />
      </header>
      {view.connection !== 'open' && (
        <p role="status" className="rounded-card border border-primary bg-primary/10 px-4 py-3 text-sm">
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
      return (
        <Card className="mt-8 flex flex-col items-center gap-2 text-center">
          <Mascot pose="mic" className="size-36" />
          <p className="font-display text-xl font-bold">{t.play.waiting}</p>
          <p className="text-muted">{t.play.teamsInGame(view.teams.length)}</p>
        </Card>
      )
    case 'question_active':
      return <AnswerForm queue={queue} />
    case 'question_closed':
    case 'review':
      return (
        <>
          <QuestionText />
          <Card className="text-center">
            <p className="text-xl font-semibold text-primary">{t.game.timeUp}</p>
            <MyAnswerLine />
            {queue.dropped?.questionId === view.question?.id && <p className="mt-2 text-danger">{t.play.queueDropped}</p>}
            <p className="mt-2 text-muted">{t.play.waitForResults}</p>
          </Card>
        </>
      )
    case 'answer_revealed':
      return <Result />
    case 'leaderboard':
    case 'finished':
      return <Standing />
  }
}

function QuestionText() {
  const { view } = useGame()
  const q = view.question
  if (!q) return null
  return (
    <Card>
      <p className="mb-2 text-sm text-muted">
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
      <Card className="sticky bottom-0 flex flex-col gap-3 shadow-[0_-12px_24px_var(--color-bg)]">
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
              className="min-h-14 rounded-card border-2 border-border-strong bg-bg px-4 text-lg focus:border-primary"
              value={text}
              // Not maxLength: it counts "🐱" as 2 (see lib/text.ts).
              onChange={(e) => setText(limitChars(e.target.value, LIMITS.answer))}
            />
            <Button type="submit" disabled={!text.trim()} className="min-h-14 font-display text-lg">
              {t.play.send}
            </Button>
          </form>
        ) : (
          <div className="flex flex-col items-center gap-1 text-center">
            <Mascot pose="ok" className="size-24" />
            <p className="text-lg font-semibold text-success">{t.play.accepted}</p>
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
        <p className="text-2xl font-bold text-success">{view.reveal?.correct_answer}</p>
        {view.reveal?.explanation && <p className="text-muted">{view.reveal.explanation}</p>}
      </Card>
      <Card className="flex flex-col items-center text-center">
        {answer ? (
          <>
            {answer.isCorrect && <Mascot pose="cheer" className="size-28" />}
            <p className={`text-2xl font-bold ${answer.isCorrect ? 'text-success' : 'text-danger'}`}>
              {answer.isCorrect ? t.play.correct : t.play.incorrect}
            </p>
            <MyAnswerLine />
            {answer.isCorrect && answer.pointsAwarded ? (
              <p className="mt-1 text-xl text-primary">{t.play.plusPoints(answer.pointsAwarded)}</p>
            ) : null}
          </>
        ) : (
          <p className="text-muted">{t.play.noAnswer}</p>
        )}
        <p className="mt-3 text-lg">{t.play.score(view.myScore)}</p>
      </Card>
    </>
  )
}

function Standing() {
  const { view } = useGame()
  const mine = myStanding(view)
  return (
    <Card className="mt-6 flex flex-col items-center gap-3 text-center">
      <p className="text-sm text-muted">{view.phase === 'finished' ? t.game.final : t.game.leaderboard}</p>
      {view.phase === 'finished' && mine && mine.place <= 3 && <Mascot pose="cup" className="size-32" />}
      {mine ? (
        <>
          <p className="neon font-display text-6xl font-bold text-primary">{mine.place}</p>
          <p className="text-xl">{t.play.yourPlace(mine.place, mine.score)}</p>
        </>
      ) : null}
      {view.phase === 'finished' && <p className="mt-2 text-lg">{t.play.thanks}</p>}
    </Card>
  )
}
