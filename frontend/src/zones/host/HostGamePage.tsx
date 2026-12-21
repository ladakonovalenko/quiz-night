import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { getGame, getQuiz, rotateScreenToken } from '../../api/endpoints'
import { ApiError } from '../../api/http'
import type { Game, Question } from '../../api/types'
import { useAuth, useHostToken } from '../../auth/context'
import { ConnectionBadge, FatalMessage, GameErrorToast, JoinQr, Leaderboard, Timer } from '../../components/game'
import { Badge, Button, Card, CopyButton, ErrorText } from '../../components/ui'
import { useGame } from '../../game/context'
import { pendingGroups } from '../../game/gameReducer'
import { GameProvider } from '../../game/GameProvider'
import { errorText, t } from '../../i18n/uk'
import { WS_URL } from '../../lib/config'
import { screenTokens } from '../../lib/storage'
import { gameSocketUrl, joinLink, screenLink } from '../../lib/urls'
import type { AnswerGroup } from '../../realtime/protocol'

/** Loads the game and the quiz (for correct answers), then opens the host socket. */
export function HostGamePage() {
  const token = useHostToken()
  const gameId = Number(useParams().gameId)
  const [game, setGame] = useState<Game | null>(null)
  const [questions, setQuestions] = useState<Map<number, Question>>(new Map())
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getGame(token, gameId)
      .then(async (g) => {
        const quiz = await getQuiz(token, g.quiz_id)
        setQuestions(new Map(quiz.rounds.flatMap((r) => r.questions).map((q) => [q.id, q])))
        setGame(g)
      })
      .catch((err: unknown) =>
        setError(err instanceof ApiError ? errorText(err.code, err.message) : errorText('internal_error')),
      )
  }, [token, gameId])

  if (error) return <ErrorText>{error}</ErrorText>
  if (!game) return <p className="text-muted">{t.common.loading}</p>

  const url = gameSocketUrl(WS_URL, game.code, { token })
  return (
    <GameProvider key={url} url={url}>
      <HostGame game={game} questions={questions} />
    </GameProvider>
  )
}

function HostGame({ game, questions }: { game: Game; questions: Map<number, Question> }) {
  const { view, fatal } = useGame()
  const { signOut } = useAuth()

  if (fatal) {
    return (
      <FatalMessage code={fatal.code}>
        {fatal.kind === 'unauthorized' ? (
          <Button onClick={signOut}>{t.auth.login}</Button>
        ) : (
          <Link to="/host" className="text-primary">
            ← {t.common.back}
          </Link>
        )}
      </FatalMessage>
    )
  }
  if (!view.ready) return <p className="text-muted">{t.common.loading}</p>

  const question = view.question ? questions.get(view.question.id) : undefined
  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-center gap-3">
        <Link to="/host" className="text-sm text-muted hover:text-text">
          ←
        </Link>
        <h1 className="flex-1 text-xl font-bold">{view.quizTitle}</h1>
        <span className="font-mono text-lg text-primary">{view.code}</span>
        <ConnectionBadge />
      </header>

      {view.phase === 'lobby' && <Lobby game={game} />}
      {view.phase !== 'lobby' && view.phase !== 'finished' && view.question && (
        <QuestionPanel hostQuestion={question} />
      )}
      {view.phase === 'review' && <ReviewPanel />}
      {(view.phase === 'leaderboard' || view.phase === 'finished') && view.leaderboard && (
        <Card>
          <h2 className="mb-4 text-xl font-bold">{view.phase === 'finished' ? t.game.final : t.game.leaderboard}</h2>
          <Leaderboard standings={view.leaderboard} />
        </Card>
      )}
      <Controls />
      <GameErrorToast />
    </div>
  )
}

// ---------- lobby ----------

function Lobby({ game }: { game: Game }) {
  const token = useHostToken()
  const { view } = useGame()
  const [screenToken, setScreenToken] = useState(() => screenTokens.get(game.id))
  const origin = window.location.origin
  const link = screenToken ? screenLink(origin, game.code, screenToken) : null

  async function newScreenLink() {
    const { screen_token } = await rotateScreenToken(token, game.id)
    screenTokens.set(game.id, screen_token)
    setScreenToken(screen_token)
  }

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card className="flex flex-col items-center gap-3 text-center">
        <p className="text-muted">{t.game.code}</p>
        <p className="font-mono text-5xl font-bold tracking-widest text-primary">{game.code}</p>
        <JoinQr url={joinLink(origin, game.code)} />
        <p className="text-sm text-muted">{joinLink(origin, game.code)}</p>
      </Card>

      <div className="flex flex-col gap-4">
        <Card>
          <h2 className="mb-2 font-semibold">{t.game.screenLink}</h2>
          {link ? (
            <div className="flex flex-col gap-2">
              <code className="break-all rounded-card bg-bg p-2 text-xs text-muted">{link}</code>
              <div className="flex flex-wrap gap-2">
                <CopyButton text={link} />
                <a href={link} target="_blank" rel="noreferrer" className="rounded-card border border-border px-4 py-2.5 font-semibold hover:border-primary">
                  {t.game.openScreen}
                </a>
              </div>
            </div>
          ) : (
            <p className="mb-2 text-sm text-muted">{t.game.screenLinkLost}</p>
          )}
          <button type="button" className="mt-3 text-sm text-primary" onClick={() => void newScreenLink()}>
            {t.game.newScreenLink}
          </button>
        </Card>

        <Card>
          <h2 className="mb-3 font-semibold">
            {t.game.teams} · {view.teams.length}
          </h2>
          {view.teams.length === 0 ? (
            <p className="text-muted">{t.game.noTeams}</p>
          ) : (
            <ul className="flex flex-wrap gap-2">
              {view.teams.map((team) => (
                <li key={team.id} className="rounded-full bg-surface-raised px-3 py-1">
                  {team.name}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}

// ---------- current question ----------

function QuestionPanel({ hostQuestion }: { hostQuestion: Question | undefined }) {
  const { view } = useGame()
  const q = view.question!
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
        <span>{t.game.round(q.round.number, q.round.title)}</span>
        <span>·</span>
        <span>{t.game.questionOf(q.number, q.total)}</span>
        <Badge tone="primary">{t.common.points(q.points)}</Badge>
      </div>
      <p className="whitespace-pre-line text-xl font-semibold">{q.text}</p>

      {view.phase === 'question_active' && <Timer />}
      {view.answersCount && (view.phase === 'question_active' || view.phase === 'question_closed') && (
        <p className="text-lg">{t.game.answered(view.answersCount.submitted, view.answersCount.total)}</p>
      )}
      {view.phase === 'question_closed' && <p className="text-lg font-semibold text-primary">{t.game.timeUp}</p>}

      {hostQuestion && (
        <div className="rounded-card border border-success/40 bg-success/5 p-3 text-sm">
          <p className="text-muted">{t.game.hostCorrect}</p>
          <p className="text-lg font-semibold text-success">{hostQuestion.correct_answer}</p>
          {hostQuestion.accepted_variants.length > 0 && (
            <p className="text-muted">
              {t.game.acceptedVariants}: {hostQuestion.accepted_variants.join(', ')}
            </p>
          )}
        </div>
      )}
      {view.phase === 'answer_revealed' && view.correctCount !== null && view.answersCount && (
        <p className="text-lg">{t.game.correctCount(view.correctCount, view.answersCount.submitted)}</p>
      )}
    </Card>
  )
}

// ---------- review ----------

function ReviewPanel() {
  const { view, send } = useGame()
  const names = useMemo(() => new Map(view.teams.map((team) => [team.id, team.name])), [view.teams])

  if (view.groups.length === 0) return <Card>{t.game.noAnswers}</Card>

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-bold">{t.game.review}</h2>
        <span className="text-sm text-muted">{t.game.pendingLeft(pendingGroups(view))}</span>
      </div>
      {view.groups.map((group) => (
        <GroupRow
          key={group.id}
          group={group}
          names={names}
          judge={(payload) => send('host:judge', payload)}
        />
      ))}
    </Card>
  )
}

const verdictTone = { pending: 'muted', correct: 'success', incorrect: 'danger', mixed: 'primary' } as const

function GroupRow({
  group,
  names,
  judge,
}: {
  group: AnswerGroup
  names: Map<number, string>
  judge: (payload: Record<string, unknown>) => void
}) {
  const [open, setOpen] = useState(false)
  const border =
    group.verdict === 'correct' ? 'border-success/60' : group.verdict === 'incorrect' ? 'border-danger/60' : 'border-border'

  return (
    <div className={`rounded-card border bg-surface-raised p-3 ${border}`}>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="flex-1 text-left" onClick={() => setOpen(!open)}>
          <span className="text-lg font-semibold">«{group.representative}»</span>
          <span className="ml-2 text-primary">×{group.count}</span>
          {group.variants.length > 1 && (
            <span className="ml-2 text-sm text-muted">
              {group.variants
                .slice(1)
                .map((v) => `«${v.text}» ×${v.count}`)
                .join(', ')}
            </span>
          )}
        </button>
        {group.likely_correct && <Badge tone="success">{t.game.likelyCorrect}</Badge>}
        <Badge tone={verdictTone[group.verdict]}>{t.game.verdict[group.verdict]}</Badge>
        <Button onClick={() => judge({ group_id: group.id, is_correct: true })}>✓ {t.game.accept}</Button>
        <Button variant="danger" onClick={() => judge({ group_id: group.id, is_correct: false })}>
          ✕
        </Button>
      </div>

      {open && (
        <ul className="mt-3 flex flex-col gap-1 border-t border-border pt-3 text-sm">
          {group.variants.flatMap((variant) =>
            variant.team_ids.map((teamId) => (
              <li key={teamId} className="flex items-center gap-3">
                <span className="flex-1">
                  {names.get(teamId) ?? teamId} — <span className="text-muted">«{variant.text}»</span>
                </span>
                <button type="button" className="text-success" onClick={() => judge({ team_ids: [teamId], is_correct: true })}>
                  ✓
                </button>
                <button type="button" className="text-danger" onClick={() => judge({ team_ids: [teamId], is_correct: false })}>
                  ✕
                </button>
              </li>
            )),
          )}
        </ul>
      )}
    </div>
  )
}

// ---------- controls ----------

function Controls() {
  const { view, send } = useGame()
  const isLast = view.question !== null && view.question.number === view.question.total
  const finish = () => window.confirm(t.game.finishConfirm) && send('host:finish')

  const buttons: Record<string, ReactNode> = {
    lobby: (
      <>
        <Button onClick={() => send('host:start_game')} disabled={view.teams.length === 0}>
          ▶ {t.game.start}
        </Button>
        {view.teams.length === 0 && <span className="text-sm text-muted">{t.game.startNeedsTeams}</span>}
      </>
    ),
    question_active: <Button onClick={() => send('host:close_question')}>{t.game.closeQuestion}</Button>,
    question_closed: <Button onClick={() => send('host:open_review')}>{t.game.openReview}</Button>,
    review: (
      <Button onClick={() => send('host:reveal_answer')} disabled={pendingGroups(view) > 0}>
        {t.game.reveal}
      </Button>
    ),
    answer_revealed: (
      <>
        <Button variant="secondary" onClick={() => send('host:show_leaderboard')}>
          {t.game.showLeaderboard}
        </Button>
        <Button onClick={() => send('host:next')}>{isLast ? t.game.toFinal : t.game.next} →</Button>
      </>
    ),
    leaderboard: <Button onClick={() => send('host:next')}>{isLast ? t.game.toFinal : t.game.next} →</Button>,
    finished: (
      <Link to="/host" className="text-primary">
        ← {t.common.back}
      </Link>
    ),
  }
  const canFinish = ['lobby', 'answer_revealed', 'leaderboard'].includes(view.phase)

  return (
    <div className="sticky bottom-0 flex flex-wrap items-center gap-3 border-t border-border bg-bg/95 py-3 backdrop-blur">
      {buttons[view.phase]}
      <span className="flex-1" />
      {canFinish && (
        <Button variant="danger" onClick={finish}>
          {t.game.finish}
        </Button>
      )}
    </div>
  )
}
