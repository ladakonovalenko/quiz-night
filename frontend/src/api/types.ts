// Types of the REST API, inferred from the runtime schemas (schemas.ts), which are checked
// against the backend's OpenAPI types (generated.ts) in schemas.test.ts.
// Regenerate generated.ts after a backend change: `npm run api:types`.

import type { z } from 'zod'

import type { components } from './generated'
import type * as S from './schemas'

type Schemas = components['schemas']

export type Host = z.infer<typeof S.Host>
/** Sign-in answer: the host; the tokens are httpOnly cookies (S-08). */
export type SignedIn = z.infer<typeof S.SignedIn>
export type Question = z.infer<typeof S.Question>
export type Round = z.infer<typeof S.Round>
export type QuizSummary = z.infer<typeof S.QuizSummary>
export type QuizDetail = z.infer<typeof S.QuizDetail>
export type Game = z.infer<typeof S.Game>
export type GameStatus = Game['status']
export type GameCreated = z.infer<typeof S.GameCreated>
export type GamePublicInfo = z.infer<typeof S.GamePublicInfo>
export type TeamJoinResponse = z.infer<typeof S.TeamJoinResponse>

// Request bodies are only sent, never checked: they keep the OpenAPI types.
export type QuizInput = Schemas['QuizCreateRequest']
export type QuestionInput = Schemas['QuestionCreateRequest']
