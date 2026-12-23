import { z } from 'zod'

import { request, requestFile } from './http'
import * as S from './schemas'
import type { QuestionInput, QuizInput } from './types'

// Every answer is checked against its schema (U-03); 204 answers have none.

// ---------- auth ----------

export const register = (email: string, password: string, display_name: string) =>
  request('POST', '/auth/register', { body: { email, password, display_name }, schema: S.SignedIn })

export const login = (email: string, password: string) =>
  request('POST', '/auth/login', { body: { email, password }, schema: S.SignedIn })

export const me = () => request('GET', '/auth/me', { schema: S.Host })

/** Revokes the refresh token and clears the cookies (S-07). */
export const logout = () => request('POST', '/auth/logout')

/** A one-time, 30-second ticket for the host's game socket (S-08). */
export const wsTicket = (gameCode: string) =>
  request('POST', '/auth/ws-ticket', { body: { game_code: gameCode }, schema: S.WsTicket })

// ---------- quizzes ----------

export const listQuizzes = () => request('GET', '/quizzes', { schema: z.array(S.QuizSummary) })

export const getQuiz = (id: number) => request('GET', `/quizzes/${id}`, { schema: S.QuizDetail })

export const createQuiz = (body: QuizInput) => request('POST', '/quizzes', { body, schema: S.QuizDetail })

export const updateQuiz = (id: number, body: Partial<QuizInput>) =>
  request('PATCH', `/quizzes/${id}`, { body, schema: S.QuizDetail })

export const deleteQuiz = (id: number) => request('DELETE', `/quizzes/${id}`)

// ---------- rounds ----------

export const createRound = (quizId: number, title: string) =>
  request('POST', `/quizzes/${quizId}/rounds`, { body: { title }, schema: S.Round })

export const updateRound = (id: number, title: string) =>
  request('PATCH', `/rounds/${id}`, { body: { title }, schema: S.Round })

export const deleteRound = (id: number) => request('DELETE', `/rounds/${id}`)

export const reorderRounds = (quizId: number, ids: number[]) =>
  request('PUT', `/quizzes/${quizId}/rounds/order`, { body: { ids }, schema: S.QuizDetail })

// ---------- questions ----------

export const createQuestion = (roundId: number, body: QuestionInput) =>
  request('POST', `/rounds/${roundId}/questions`, { body, schema: S.Question })

export const updateQuestion = (id: number, body: Partial<QuestionInput>) =>
  request('PATCH', `/questions/${id}`, { body, schema: S.Question })

export const deleteQuestion = (id: number) => request('DELETE', `/questions/${id}`)

export const reorderQuestions = (roundId: number, ids: number[]) =>
  request('PUT', `/rounds/${roundId}/questions/order`, { body: { ids }, schema: S.Round })

// ---------- games ----------

export const createGame = (quizId: number, venueName: string | null) =>
  request('POST', '/games', { body: { quiz_id: quizId, venue_name: venueName }, schema: S.GameCreated })

export const listGames = () => request('GET', '/games', { schema: z.array(S.Game) })

export const getGame = (id: number) => request('GET', `/games/${id}`, { schema: S.Game })

/** The results table (CSV) of a finished game; built by a background task. */
export const downloadReport = (gameId: number) => requestFile(`/games/${gameId}/report.csv`)

export const rotateScreenToken = (gameId: number) =>
  request('POST', `/games/${gameId}/screen-token`, { schema: S.ScreenToken })

// ---------- public ----------

export const getGameInfo = (code: string) =>
  request('GET', `/join/${encodeURIComponent(code)}`, { schema: S.GamePublicInfo })

export const joinGame = (code: string, name: string) =>
  request('POST', `/join/${encodeURIComponent(code)}`, { body: { name }, schema: S.TeamJoinResponse })
