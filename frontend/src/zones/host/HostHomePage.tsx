import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { createGame, createQuiz, listGames, listQuizzes } from '../../api/endpoints'
import { ApiError } from '../../api/http'
import type { Game, QuizSummary } from '../../api/types'
import { useAuth } from '../../auth/context'
import { Accent, ArrowIcon, Badge, Button, Card, ErrorText, Eyebrow, Field } from '../../components/ui'
import { errorText, lang, t } from '../../i18n'
import { screenTokens } from '../../lib/storage'
import { AccentLast, Wave } from '../../components/decor'

/** The game panel: a ready quiz up front, all quizzes, quick actions and recent games (design D-78). */
export function HostHomePage() {
  const navigate = useNavigate()
  const { host } = useAuth()
  const [quizzes, setQuizzes] = useState<QuizSummary[] | null>(null)
  const [games, setGames] = useState<Game[]>([])
  const [title, setTitle] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([listQuizzes(), listGames()])
      .then(([q, g]) => {
        setQuizzes(q)
        setGames(g)
      })
      .catch((err: unknown) => setError(describe(err)))
  }, [])

  async function addQuiz(event: FormEvent) {
    event.preventDefault()
    try {
      const quiz = await createQuiz({ title })
      navigate(`/host/quizzes/${quiz.id}`)
    } catch (err) {
      setError(describe(err))
    }
  }

  async function startGame(quizId: number) {
    setError(null)
    try {
      const game = await createGame(quizId, null)
      // The API returns the screen token only now: keep it for the lobby.
      screenTokens.set(game.id, game.screen_token)
      navigate(`/host/games/${game.id}`)
    } catch (err) {
      setError(describe(err))
    }
  }

  const ready = quizzes?.find((quiz) => quiz.question_count > 0) ?? null
  // The date in the eyebrow: read once per mount (render must stay pure).
  const [today] = useState(() => new Date().toLocaleDateString(lang === 'uk' ? 'uk-UA' : 'en-GB', { weekday: 'long', day: 'numeric', month: 'long' }))

  return (
    <div className="flex flex-col gap-14">
      <ErrorText>{error}</ErrorText>

      <section className="flex flex-wrap items-center gap-10">
        <div className="flex min-w-0 flex-[1_1_28rem] flex-col gap-5">
          <Eyebrow>
            {today}
            {host ? ` · ${host.display_name}` : ''}
          </Eyebrow>
          <h1 className="font-display text-4xl leading-[1.08] font-semibold tracking-tight md:text-6xl">
            {t.host.greeting} <Accent>{t.host.greetingAccent}</Accent>?
          </h1>
          <p className="max-w-md text-lg leading-relaxed text-muted">{t.host.lead}</p>
          <div className="flex flex-wrap items-center gap-5">
            {ready && (
              <Button variant="cta" className="min-h-15" onClick={() => void startGame(ready.id)}>
                {t.host.playDemo}
              </Button>
            )}
            <a href="#new-quiz" className="font-bold underline-offset-4 hover:underline">
              + {t.host.newQuiz}
            </a>
          </div>
        </div>
        {ready && <ReadyQuiz quiz={ready} />}
      </section>

      <section id="quizzes" className="flex scroll-mt-6 flex-col gap-6">
        <SectionTitle title={t.host.myQuizzes} index={1} />
        {quizzes === null ? (
          <p className="text-muted">{t.common.loading}</p>
        ) : quizzes.length === 0 ? (
          <p className="text-muted">{t.host.noQuizzes}</p>
        ) : (
          <ul className="grid gap-5 md:grid-cols-2">
            {quizzes.map((quiz) => (
              <QuizCard key={quiz.id} quiz={quiz} onStart={() => void startGame(quiz.id)} />
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-6">
        <SectionTitle title={`${t.host.quickActions} ${t.host.quickActionsAccent}`} index={2} />
        <div className="grid gap-5 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <form id="new-quiz" onSubmit={addQuiz} className="glow-button flex scroll-mt-6 flex-col gap-4 rounded-card bg-primary p-6 text-primary-contrast">
            <span aria-hidden="true" className="flex size-11 items-center justify-center rounded-full bg-primary-contrast text-2xl font-extrabold text-primary">
              +
            </span>
            <Field
              label={t.host.quizTitle}
              required
              maxLength={120}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="min-h-13 rounded-field border border-primary-contrast/40 bg-primary-hi px-4 text-base text-primary-contrast placeholder:text-primary-contrast/60"
            />
            <button type="submit" className="min-h-12 rounded-full bg-primary-contrast px-5 font-bold text-primary-hi transition hover:brightness-125">
              {t.host.newQuiz}
            </button>
          </form>
          <Card className="flex flex-col gap-4">
            <h3 className="font-display text-lg font-semibold">{t.host.quickHowTo}</h3>
            <ol className="grid gap-4 md:grid-cols-3">
              {t.host.howTo.map((step, i) => (
                <li key={step} className="flex flex-col gap-2">
                  <span aria-hidden="true" className="font-display text-2xl font-semibold text-highlight">
                    {i + 1}
                  </span>
                  <span className="text-sm leading-relaxed text-muted">{step}</span>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </section>

      <section id="games" className="flex scroll-mt-6 flex-col gap-6">
        <SectionTitle title={t.host.myGames} index={3} />
        <Card tone="deep" className="flex flex-col gap-5">
          {games.length === 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-6">
              <div className="flex max-w-md flex-col gap-2">
                <p className="font-display text-xl font-semibold">{t.host.noGames}</p>
                <p className="text-sm leading-relaxed text-deep-muted">{t.host.historyHint}</p>
              </div>
              <Wave />
            </div>
          ) : (
            <ul className="flex flex-col gap-2">
              {games.slice(0, 10).map((game) => (
                <li key={game.id} className="flex flex-wrap items-center gap-4 rounded-[1.25rem] bg-deep-text/5 px-4 py-3">
                  <span className="font-mono text-lg font-bold tracking-widest text-primary">{game.code}</span>
                  <Badge tone={game.status === 'finished' ? 'muted' : 'success'}>{t.host.gameStatus[game.status]}</Badge>
                  <span className="flex-1 text-sm text-deep-muted">{new Date(game.created_at).toLocaleString(lang === 'uk' ? 'uk-UA' : 'en-GB')}</span>
                  <Link to={`/host/games/${game.id}`} className="font-bold text-primary">
                    {t.host.open} →
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </section>
    </div>
  )
}

function SectionTitle({ title, index }: { title: string; index: number }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border pb-4">
      <h2 className="font-display text-2xl font-semibold tracking-tight md:text-3xl">
        <AccentLast text={title} />
      </h2>
      <span className="eyebrow" aria-hidden="true">
        0{index} / 03
      </span>
    </div>
  )
}

/** The dark card of the first quiz that can be played: a dial of its questions. */
function ReadyQuiz({ quiz }: { quiz: QuizSummary }) {
  return (
    <div className="relative flex min-h-[26rem] flex-[1_1_24rem] items-center justify-center">
      <div aria-hidden="true" className="orb float absolute -top-2 right-0 size-72" />
      <Card tone="deep" className="relative flex w-full max-w-sm flex-col gap-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <p className="font-display text-base leading-snug font-semibold">{quiz.title}</p>
            <p className="text-sm text-deep-muted">{t.host.readyQuiz}</p>
          </div>
          <Link
            to={`/host/quizzes/${quiz.id}`}
            aria-label={t.host.openQuiz(quiz.title)}
            className="flex size-10 shrink-0 items-center justify-center rounded-full bg-deep-text text-deep"
          >
            <ArrowIcon className="size-4 -rotate-45" />
          </Link>
        </div>
        <QuestionDial count={quiz.question_count} />
        <p className="text-center text-sm text-deep-muted">{t.host.stats(quiz.round_count, quiz.question_count)}</p>
        <Link to={`/host/quizzes/${quiz.id}`} className="flex min-h-12 items-center justify-center rounded-full bg-deep-text/10 font-bold hover:bg-deep-text/15">
          {t.common.edit}
        </Link>
      </Card>
    </div>
  )
}

const DIAL = Array.from({ length: 48 }, (_, i) => {
  const angle = (135 + (270 * i) / 47) * (Math.PI / 180)
  const [r1, r2] = i % 4 ? [35, 42] : [33, 43]
  return {
    x1: 50 + r1 * Math.cos(angle),
    y1: 50 + r1 * Math.sin(angle),
    x2: 50 + r2 * Math.cos(angle),
    y2: 50 + r2 * Math.sin(angle),
    major: i % 4 === 0,
    opacity: 0.35 + (0.65 * i) / 47,
  }
})

function QuestionDial({ count }: { count: number }) {
  return (
    <div className="relative mx-auto size-44">
      <svg viewBox="0 0 100 100" className="glow-icon absolute inset-0 size-full" aria-hidden="true">
        {DIAL.map((tick, i) => (
          <line key={i} {...{ x1: tick.x1, y1: tick.y1, x2: tick.x2, y2: tick.y2 }} className="stroke-primary" strokeWidth={tick.major ? 2.4 : 1.6} strokeLinecap="round" opacity={tick.opacity} />
        ))}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center" aria-hidden="true">
        <span className="eyebrow text-primary!">{t.host.questionsLabel}</span>
        <span className="font-display text-5xl font-semibold">{count}</span>
      </div>
    </div>
  )
}

function QuizCard({ quiz, onStart }: { quiz: QuizSummary; onStart: () => void }) {
  const draft = quiz.question_count === 0
  return (
    <li className={`card-depth flex flex-wrap items-center gap-5 rounded-card border p-4 ${draft ? 'border-dashed border-border-strong' : 'border-border'}`}>
      <div
        aria-hidden="true"
        className={`flex size-24 shrink-0 items-center justify-center overflow-hidden rounded-[1.4rem] ${draft ? 'bg-accent/15' : 'bg-deep'}`}
      >
        {draft ? <span className="accent-word text-5xl">?</span> : <span className="orb size-16" />}
      </div>
      <div className="flex min-w-0 flex-[1_1_12rem] flex-col gap-1.5">
        <span className="eyebrow">{t.host.stats(quiz.round_count, quiz.question_count)}</span>
        <Link to={`/host/quizzes/${quiz.id}`} className="truncate text-lg font-extrabold hover:text-primary-text">
          {quiz.title}
        </Link>
        <span className={`text-sm ${draft ? 'text-muted' : 'text-success'}`}>{draft ? t.host.draftHint : `● ${t.host.readyQuiz}`}</span>
      </div>
      <div className="flex gap-2">
        <Link to={`/host/quizzes/${quiz.id}`} className="flex min-h-11 items-center rounded-full border border-border-strong px-4 text-sm font-bold hover:border-primary">
          {t.common.edit}
        </Link>
        <Button onClick={onStart} disabled={draft} className="min-h-11 text-sm">
          {t.host.startGame}
        </Button>
      </div>
    </li>
  )
}

function describe(err: unknown): string {
  return err instanceof ApiError ? errorText(err.code, err.message) : errorText('internal_error')
}
