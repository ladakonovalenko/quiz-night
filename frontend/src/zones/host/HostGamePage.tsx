import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { downloadReport, getGame, getQuiz, rotateScreenToken, wsTicket } from '../../api/endpoints'
import { ApiError } from '../../api/http'
import type { Game, Question } from '../../api/types'
import { useAuth } from '../../auth/context'
import { ConnectionBadge, FatalMessage, GameErrorToast, JoinQr, Leaderboard, Timer } from '../../components/game'
import { AccentLast } from '../../components/decor'
import { Spotlit } from '../../components/Mascot'
import { Badge, Button, Card, Chip, CopyButton, ErrorText } from '../../components/ui'
import { SCREEN_FORMATS, type ScreenFormat } from '../screen/format'
import { PhaseSteps, ReviewPanel } from './ReviewPanel'
import { useGame } from '../../game/context'
import { pendingGroups } from '../../game/gameReducer'
import { GameProvider } from '../../game/GameProvider'
import { errorText, t } from '../../i18n'
import { WS_URL } from '../../lib/config'
import { screenTokens } from '../../lib/storage'
import { gameSocketUrl, joinLink, screenLink } from '../../lib/urls'

/** Loads the game and the quiz (for correct answers), then opens the host socket. */
export function HostGamePage() {
  const gameId = Number(useParams().gameId)
  const [game, setGame] = useState<Game | null>(null)
  const [questions, setQuestions] = useState<Map<number, Question>>(new Map())
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getGame(gameId)
      .then(async (g) => {
        const quiz = await getQuiz(g.quiz_id)
        setQuestions(new Map(quiz.rounds.flatMap((r) => r.questions).map((q) => [q.id, q])))
        setGame(g)
      })
      .catch((err: unknown) =>
        setError(err instanceof ApiError ? errorText(err.code, err.message) : errorText('internal_error')),
      )
  }, [gameId])

  // A one-time ticket per connection (S-08): the host's tokens never go into a URL.
  const code = game?.code
  const url = useCallback(async () => {
    const { ticket } = await wsTicket(code ?? '')
    return gameSocketUrl(WS_URL, code ?? '', { ticket })
  }, [code])

  if (error) return <ErrorText>{error}</ErrorText>
  if (!game) return <p className="text-muted">{t.common.loading}</p>

  return (
    <GameProvider key={game.code} url={url}>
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
          <Link to="/host" className="text-primary-text">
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
      <header className="flex flex-wrap items-center gap-4">
        <Link to="/host" aria-label={t.common.back} className="flex size-11 items-center justify-center rounded-full border border-border-strong text-muted hover:text-text">
          ←
        </Link>
        <h1 className="min-w-0 flex-1 font-display text-2xl font-semibold tracking-tight md:text-3xl">
          <AccentLast text={view.quizTitle} />
        </h1>
        <span className="rounded-full bg-deep px-4 py-2 font-mono text-lg font-bold tracking-widest text-primary">{view.code}</span>
        <ConnectionBadge />
      </header>
      <PhaseSteps />

      {view.phase === 'lobby' && <Lobby game={game} />}
      {view.phase !== 'lobby' && view.phase !== 'finished' && view.question && (
        <QuestionPanel hostQuestion={question} />
      )}
      {view.phase === 'review' && <ReviewPanel />}
      {(view.phase === 'leaderboard' || view.phase === 'finished') && view.leaderboard && (
        <div className="flex flex-wrap items-start gap-6">
          <Card className="min-w-0 flex-[999_1_32rem]">
            <h2 className="mb-5 font-display text-2xl font-semibold">{view.phase === 'finished' ? t.game.final : t.game.leaderboard}</h2>
            <Leaderboard standings={view.leaderboard} />
          </Card>
          {view.phase === 'finished' && (
            <Card tone="deep" className="flex flex-[1_1_18rem] flex-col items-center gap-4 text-center">
              <Spotlit pose="cup" size={180} />
              {view.leaderboard[0] && <p className="font-display text-xl font-semibold">{view.leaderboard[0].name}</p>}
              <ReportButton gameId={game.id} code={game.code} />
            </Card>
          )}
        </div>
      )}
      <Controls />
      <GameErrorToast />
    </div>
  )
}

// ---------- report ----------

/** Downloads the CSV results table (the server builds it when the game ends). */
function ReportButton({ gameId, code }: { gameId: number; code: string }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function download() {
    setBusy(true)
    setError(null)
    try {
      const blob = await downloadReport(gameId)
      const href = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = href
      link.download = `quiz-night-${code}.csv`
      link.click()
      URL.revokeObjectURL(href)
    } catch (err: unknown) {
      setError(err instanceof ApiError ? errorText(err.code, err.message) : errorText('internal_error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-4">
      <Button onClick={() => void download()} disabled={busy}>
        {busy ? t.game.downloadingReport : t.game.downloadReport}
      </Button>
      {error && <ErrorText>{error}</ErrorText>}
    </div>
  )
}

// ---------- lobby ----------

function Lobby({ game }: { game: Game }) {
  const { view } = useGame()
  const [screenToken, setScreenToken] = useState(() => screenTokens.get(game.id))
  const [format, setFormat] = useState<ScreenFormat>('projector')
  const origin = window.location.origin
  const link = screenToken ? screenLink(origin, game.code, screenToken, format) : null

  async function newScreenLink() {
    const { screen_token } = await rotateScreenToken(game.id)
    screenTokens.set(game.id, screen_token)
    setScreenToken(screen_token)
  }

  return (
    <div className="grid gap-5 md:grid-cols-2">
      <Card tone="deep" className="flex flex-col items-center gap-4 text-center">
        <p className="eyebrow text-deep-muted!">{t.game.code}</p>
        <p className="glow-text font-mono text-5xl font-bold tracking-[0.2em] text-primary">{game.code}</p>
        <JoinQr url={joinLink(origin, game.code)} />
        <p className="text-sm break-all text-deep-muted">{joinLink(origin, game.code)}</p>
      </Card>

      <div className="flex flex-col gap-4">
        <Card>
          <h2 className="mb-3 font-display text-lg font-semibold">{t.game.screenLink}</h2>
          <fieldset className="mb-3">
            <legend className="mb-1.5 text-sm text-muted">{t.screen.formatPick}</legend>
            <div className="flex flex-wrap gap-2">
              {SCREEN_FORMATS.map((f) => (
                <button
                  key={f}
                  type="button"
                  aria-pressed={format === f}
                  onClick={() => setFormat(f)}
                  className={`min-h-11 rounded-full px-4 text-sm font-bold ${
                    format === f ? 'bg-primary text-primary-contrast' : 'border border-border-strong text-text hover:border-primary'
                  }`}
                >
                  {t.screen.formats[f]}
                </button>
              ))}
            </div>
            <p className="mt-1.5 text-xs text-muted">{t.screen.formatHint}</p>
          </fieldset>
          {link ? (
            <div className="flex flex-col gap-2">
              <code className="rounded-field bg-bg p-3 text-xs break-all text-muted">{link}</code>
              <div className="flex flex-wrap gap-2">
                <CopyButton text={link} />
                <a href={link} target="_blank" rel="noreferrer" className="inline-flex min-h-12 items-center rounded-full border border-border-strong px-5 font-bold hover:border-primary">
                  {t.game.openScreen}
                </a>
              </div>
            </div>
          ) : (
            <p className="mb-2 text-sm text-muted">{t.game.screenLinkLost}</p>
          )}
          <button type="button" className="mt-4 text-sm font-bold text-highlight" onClick={() => void newScreenLink()}>
            {t.game.newScreenLink}
          </button>
        </Card>

        <Card>
          <h2 className="mb-4 font-display text-lg font-semibold">
            {t.game.teams} · {view.teams.length}
          </h2>
          {view.teams.length === 0 ? (
            <p className="text-muted">{t.game.noTeams}</p>
          ) : (
            <ul className="flex flex-wrap gap-2">
              {view.teams.map((team) => (
                <li key={team.id} className="animate-[pop_300ms_ease-out]">
                  <Chip>{team.name}</Chip>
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
    <div className="flex flex-wrap items-stretch gap-5">
    <Card className="flex min-w-0 flex-[999_1_32rem] flex-col gap-4">
      <div className="eyebrow flex flex-wrap items-center gap-2">
        <span>{t.game.round(q.round.number, q.round.title)}</span>
        <span aria-hidden="true">·</span>
        <span>{t.game.questionOf(q.number, q.total)}</span>
        <Badge tone="primary">{t.common.points(q.points)}</Badge>
      </div>
      <p className="font-display text-2xl leading-snug font-semibold whitespace-pre-line md:text-3xl">{q.text}</p>

      {hostQuestion && (
        <div className="rounded-[1.25rem] border border-dashed border-success/60 bg-success/10 p-4 text-sm">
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
    {(view.phase === 'question_active' || view.phase === 'question_closed') && (
      <Card tone="deep" className="flex flex-[1_1_16rem] flex-col items-center justify-center gap-4 text-center">
        {view.phase === 'question_active' ? <Timer /> : <p className="font-display text-2xl font-semibold text-primary">{t.game.timeUp}</p>}
        {view.answersCount && (
          <>
            <p className="text-lg font-bold">{t.game.answered(view.answersCount.submitted, view.answersCount.total)}</p>
            <div className="h-2 w-full overflow-hidden rounded-full bg-deep-text/15" aria-hidden="true">
              <div
                className="h-full rounded-full bg-primary transition-[width]"
                style={{ width: `${view.answersCount.total ? (100 * view.answersCount.submitted) / view.answersCount.total : 0}%` }}
              />
            </div>
          </>
        )}
      </Card>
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
      <>
        <Button onClick={() => send('host:reveal_answer')} disabled={pendingGroups(view) > 0}>
          {t.game.reveal}
        </Button>
        {pendingGroups(view) > 0 && <span className="text-sm text-muted">{t.game.revealHint}</span>}
      </>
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
      <Link to="/host" className="text-primary-text">
        ← {t.common.back}
      </Link>
    ),
  }
  const canFinish = ['lobby', 'answer_revealed', 'leaderboard'].includes(view.phase)

  return (
    <div className="sticky bottom-3 flex flex-wrap items-center gap-3 rounded-full border border-border bg-surface/90 p-2 pl-3 shadow-[0_20px_40px_-20px_var(--color-shadow)] backdrop-blur">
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
