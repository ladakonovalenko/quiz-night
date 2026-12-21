import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'

import { createGame, createQuiz, listGames, listQuizzes } from '../../api/endpoints'
import { ApiError } from '../../api/http'
import type { Game, QuizSummary } from '../../api/types'
import { useHostToken } from '../../auth/context'
import { Badge, Button, Card, ErrorText, Field } from '../../components/ui'
import { errorText, t } from '../../i18n/uk'
import { screenTokens } from '../../lib/storage'

/** The host's dashboard: quizzes (edit, start a game) and recent games. */
export function HostHomePage() {
  const token = useHostToken()
  const navigate = useNavigate()
  const [quizzes, setQuizzes] = useState<QuizSummary[] | null>(null)
  const [games, setGames] = useState<Game[]>([])
  const [title, setTitle] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([listQuizzes(token), listGames(token)])
      .then(([q, g]) => {
        setQuizzes(q)
        setGames(g)
      })
      .catch((err: unknown) => setError(describe(err)))
  }, [token])

  async function addQuiz(event: FormEvent) {
    event.preventDefault()
    try {
      const quiz = await createQuiz(token, { title })
      navigate(`/host/quizzes/${quiz.id}`)
    } catch (err) {
      setError(describe(err))
    }
  }

  async function startGame(quizId: number) {
    setError(null)
    try {
      const game = await createGame(token, quizId, null)
      // The API returns the screen token only now: keep it for the lobby.
      screenTokens.set(game.id, game.screen_token)
      navigate(`/host/games/${game.id}`)
    } catch (err) {
      setError(describe(err))
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <ErrorText>{error}</ErrorText>

      <Card>
        <h1 className="mb-4 text-2xl font-bold">{t.host.myQuizzes}</h1>
        <form className="mb-5 flex items-end gap-3" onSubmit={addQuiz}>
          <div className="flex-1">
            <Field label={t.host.quizTitle} required maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <Button type="submit">{t.host.newQuiz}</Button>
        </form>

        {quizzes === null ? (
          <p className="text-muted">{t.common.loading}</p>
        ) : quizzes.length === 0 ? (
          <p className="text-muted">{t.host.noQuizzes}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {quizzes.map((quiz) => (
              <li key={quiz.id} className="flex flex-wrap items-center gap-3 rounded-card bg-surface-raised p-3">
                <Link to={`/host/quizzes/${quiz.id}`} className="flex-1 font-semibold hover:text-primary">
                  {quiz.title}
                  <span className="ml-3 text-sm font-normal text-muted">
                    {t.host.stats(quiz.round_count, quiz.question_count)}
                  </span>
                </Link>
                <Link to={`/host/quizzes/${quiz.id}`} className="text-sm text-muted hover:text-text">
                  {t.common.edit}
                </Link>
                <Button onClick={() => void startGame(quiz.id)} disabled={quiz.question_count === 0}>
                  {t.host.startGame}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <h2 className="mb-4 text-xl font-bold">{t.host.myGames}</h2>
        {games.length === 0 ? (
          <p className="text-muted">{t.host.noGames}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {games.slice(0, 10).map((game) => (
              <li key={game.id} className="flex items-center gap-3 rounded-card bg-surface-raised p-3">
                <span className="font-mono text-primary">{game.code}</span>
                <Badge tone={game.status === 'finished' ? 'muted' : 'success'}>{t.host.gameStatus[game.status]}</Badge>
                <span className="flex-1 text-sm text-muted">{new Date(game.created_at).toLocaleString('uk-UA')}</span>
                <Link to={`/host/games/${game.id}`} className="text-sm text-primary">
                  {t.host.open}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}

function describe(err: unknown): string {
  return err instanceof ApiError ? errorText(err.code, err.message) : errorText('internal_error')
}
