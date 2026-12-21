import { useEffect, useState, type FormEvent } from 'react'
import { Link, Navigate, useParams } from 'react-router'

import { ConnectionBadge, FatalMessage, GameErrorToast, Timer } from '../../components/game'
import { Button, Card } from '../../components/ui'
import { useGame } from '../../game/context'
import { myStanding } from '../../game/gameReducer'
import { GameProvider } from '../../game/GameProvider'
import { errorText, t } from '../../i18n/uk'
import { WS_URL } from '../../lib/config'
import { teamSessions } from '../../lib/storage'
import { limitChars, LIMITS } from '../../lib/text'
import { cleanGameCode, gameSocketUrl } from '../../lib/urls'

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

function TeamGame({ code }: { code: string }) {
  const { view, fatal } = useGame()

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
    <div className="flex flex-1 flex-col gap-4 pb-20">
      <header className="flex items-center justify-between pt-2">
        <span className="font-semibold">{view.myName}</span>
        <ConnectionBadge />
      </header>
      <PhaseView />
      <GameErrorToast />
    </div>
  )
}

function PhaseView() {
  const { view } = useGame()

  switch (view.phase) {
    case 'lobby':
      return (
        <Card className="mt-8 text-center">
          <p className="text-xl font-semibold">{t.play.waiting}</p>
          <p className="mt-2 text-muted">{t.play.teamsInGame(view.teams.length)}</p>
        </Card>
      )
    case 'question_active':
      return <AnswerForm />
    case 'question_closed':
    case 'review':
      return (
        <>
          <QuestionText />
          <Card className="text-center">
            <p className="text-xl font-semibold text-primary">{t.game.timeUp}</p>
            <MyAnswerLine />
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
      <p className="whitespace-pre-line text-lg font-semibold">{q.text}</p>
    </Card>
  )
}

function MyAnswerLine() {
  const { view } = useGame()
  if (!view.myAnswer) return <p className="mt-2 text-muted">{t.play.noAnswer}</p>
  return (
    <p className="mt-2">
      {t.play.yourAnswer}: <span className="font-semibold">«{view.myAnswer.text}»</span>
    </p>
  )
}

function AnswerForm() {
  const { view, send } = useGame()
  const [text, setText] = useState('')
  const [editing, setEditing] = useState(false)
  const question = view.question!
  const answered = view.myAnswer?.questionId === question.id
  const showForm = !answered || editing

  function submit(event: FormEvent) {
    event.preventDefault()
    if (send('submit_answer', { question_id: question.id, text })) setEditing(false)
  }

  return (
    <>
      <QuestionText />
      <Timer />
      <Card className="flex flex-col gap-3">
        {showForm ? (
          <form className="flex flex-col gap-3" onSubmit={submit}>
            <input
              aria-label={t.play.yourAnswer}
              placeholder={t.play.answerPlaceholder}
              autoComplete="off"
              enterKeyHint="send"
              className="rounded-card border border-border-strong bg-bg px-4 py-3 text-lg outline-none focus:border-primary"
              value={text}
              // Not maxLength: it counts "🐱" as 2 (see lib/text.ts).
              onChange={(e) => setText(limitChars(e.target.value, LIMITS.answer))}
            />
            <Button type="submit" disabled={!text.trim()} className="py-3 text-lg">
              {t.play.send}
            </Button>
          </form>
        ) : (
          <div className="text-center">
            <p className="text-lg font-semibold text-success">{t.play.accepted}</p>
            <MyAnswerLine />
            <p className="mt-1 text-sm text-muted">{t.play.canChange}</p>
            <Button
              variant="secondary"
              className="mt-3"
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
    </>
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
      <Card className="text-center">
        {answer ? (
          <>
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
      {mine ? (
        <>
          <p className="text-6xl font-bold text-primary">{mine.place}</p>
          <p className="text-xl">{t.play.yourPlace(mine.place, mine.score)}</p>
        </>
      ) : null}
      {view.phase === 'finished' && <p className="mt-2 text-lg">{t.play.thanks}</p>}
    </Card>
  )
}
