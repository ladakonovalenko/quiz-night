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
  SignedIn,
} from './types'

// ---------- auth ----------

export const register = (email: string, password: string, display_name: string) =>
  request<SignedIn>('POST', '/auth/register', { body: { email, password, display_name } })

export const login = (email: string, password: string) =>
  request<SignedIn>('POST', '/auth/login', { body: { email, password } })

export const me = () => request<Host>('GET', '/auth/me')

/** Revokes the refresh token and clears the cookies (S-07). */
export const logout = () => request<void>('POST', '/auth/logout')

/** A one-time, 30-second ticket for the host's game socket (S-08). */
export const wsTicket = (gameCode: string) =>
  request<{ ticket: string; expires_in: number }>('POST', '/auth/ws-ticket', { body: { game_code: gameCode } })

// ---------- quizzes ----------

export const listQuizzes = () => request<QuizSummary[]>('GET', '/quizzes')

export const getQuiz = (id: number) =>
  request<QuizDetail>('GET', `/quizzes/${id}`)

export const createQuiz = (body: QuizInput) =>
  request<QuizDetail>('POST', '/quizzes', { body })

export const updateQuiz = (id: number, body: Partial<QuizInput>) =>
  request<QuizDetail>('PATCH', `/quizzes/${id}`, { body })

export const deleteQuiz = (id: number) =>
  request<void>('DELETE', `/quizzes/${id}`)

// ---------- rounds ----------

export const createRound = (quizId: number, title: string) =>
  request<Round>('POST', `/quizzes/${quizId}/rounds`, { body: { title } })

export const updateRound = (id: number, title: string) =>
  request<Round>('PATCH', `/rounds/${id}`, { body: { title } })

export const deleteRound = (id: number) =>
  request<void>('DELETE', `/rounds/${id}`)

export const reorderRounds = (quizId: number, ids: number[]) =>
  request<QuizDetail>('PUT', `/quizzes/${quizId}/rounds/order`, { body: { ids } })

// ---------- questions ----------

export const createQuestion = (roundId: number, body: QuestionInput) =>
  request<Question>('POST', `/rounds/${roundId}/questions`, { body })

export const updateQuestion = (id: number, body: Partial<QuestionInput>) =>
  request<Question>('PATCH', `/questions/${id}`, { body })

export const deleteQuestion = (id: number) =>
  request<void>('DELETE', `/questions/${id}`)

export const reorderQuestions = (roundId: number, ids: number[]) =>
  request<Round>('PUT', `/rounds/${roundId}/questions/order`, { body: { ids } })

// ---------- games ----------

export const createGame = (quizId: number, venueName: string | null) =>
  request<GameCreated>('POST', '/games', { body: { quiz_id: quizId, venue_name: venueName } })

export const listGames = () => request<Game[]>('GET', '/games')

export const getGame = (id: number) =>
  request<Game>('GET', `/games/${id}`)

/** The results table (CSV) of a finished game; built by a background task. */
export const downloadReport = (gameId: number) =>
  requestFile(`/games/${gameId}/report.csv`)

export const rotateScreenToken = (gameId: number) =>
  request<{ screen_token: string }>('POST', `/games/${gameId}/screen-token`)

// ---------- public ----------

export const getGameInfo = (code: string) =>
  request<GamePublicInfo>('GET', `/join/${encodeURIComponent(code)}`)

export const joinGame = (code: string, name: string) =>
  request<TeamJoinResponse>('POST', `/join/${encodeURIComponent(code)}`, { body: { name } })
