import { request, requestFile } from './http'
import type {
  Game,
  GameCreated,
  GamePublicInfo,
  Host,
  QuestionInput,
  Question,
  QuizDetail,
  QuizInput,
  QuizSummary,
  Round,
  TeamJoinResponse,
  TokenResponse,
} from './types'

// ---------- auth ----------

export const register = (email: string, password: string, display_name: string) =>
  request<TokenResponse>('POST', '/auth/register', { body: { email, password, display_name } })

export const login = (email: string, password: string) =>
  request<TokenResponse>('POST', '/auth/login', { body: { email, password } })

export const me = (token: string) => request<Host>('GET', '/auth/me', { token })

// ---------- quizzes ----------

export const listQuizzes = (token: string) => request<QuizSummary[]>('GET', '/quizzes', { token })

export const getQuiz = (token: string, id: number) =>
  request<QuizDetail>('GET', `/quizzes/${id}`, { token })

export const createQuiz = (token: string, body: QuizInput) =>
  request<QuizDetail>('POST', '/quizzes', { token, body })

export const updateQuiz = (token: string, id: number, body: Partial<QuizInput>) =>
  request<QuizDetail>('PATCH', `/quizzes/${id}`, { token, body })

export const deleteQuiz = (token: string, id: number) =>
  request<void>('DELETE', `/quizzes/${id}`, { token })

// ---------- rounds ----------

export const createRound = (token: string, quizId: number, title: string) =>
  request<Round>('POST', `/quizzes/${quizId}/rounds`, { token, body: { title } })

export const updateRound = (token: string, id: number, title: string) =>
  request<Round>('PATCH', `/rounds/${id}`, { token, body: { title } })

export const deleteRound = (token: string, id: number) =>
  request<void>('DELETE', `/rounds/${id}`, { token })

export const reorderRounds = (token: string, quizId: number, ids: number[]) =>
  request<QuizDetail>('PUT', `/quizzes/${quizId}/rounds/order`, { token, body: { ids } })

// ---------- questions ----------

export const createQuestion = (token: string, roundId: number, body: QuestionInput) =>
  request<Question>('POST', `/rounds/${roundId}/questions`, { token, body })

export const updateQuestion = (token: string, id: number, body: Partial<QuestionInput>) =>
  request<Question>('PATCH', `/questions/${id}`, { token, body })

export const deleteQuestion = (token: string, id: number) =>
  request<void>('DELETE', `/questions/${id}`, { token })

export const reorderQuestions = (token: string, roundId: number, ids: number[]) =>
  request<Round>('PUT', `/rounds/${roundId}/questions/order`, { token, body: { ids } })

// ---------- games ----------

export const createGame = (token: string, quizId: number, venueName: string | null) =>
  request<GameCreated>('POST', '/games', { token, body: { quiz_id: quizId, venue_name: venueName } })

export const listGames = (token: string) => request<Game[]>('GET', '/games', { token })

export const getGame = (token: string, id: number) =>
  request<Game>('GET', `/games/${id}`, { token })

/** The results table (CSV) of a finished game; built by a background task. */
export const downloadReport = (token: string, gameId: number) =>
  requestFile(`/games/${gameId}/report.csv`, token)

export const rotateScreenToken = (token: string, gameId: number) =>
  request<{ screen_token: string }>('POST', `/games/${gameId}/screen-token`, { token })

// ---------- public ----------

export const getGameInfo = (code: string) =>
  request<GamePublicInfo>('GET', `/join/${encodeURIComponent(code)}`)

export const joinGame = (code: string, name: string) =>
  request<TeamJoinResponse>('POST', `/join/${encodeURIComponent(code)}`, { body: { name } })
