// Types of the REST API, generated from the backend's OpenAPI schema (drf-spectacular).
// Regenerate after a backend change: `npm run api:types` (see src/api/generated.ts).

import type { components } from './generated'

type Schemas = components['schemas']

export type Host = Schemas['Host']
/** Sign-in answer: the host; the tokens are httpOnly cookies (S-08). */
export type SignedIn = Schemas['SignedIn']
export type Question = Schemas['Question']
export type Round = Schemas['Round']
export type QuizSummary = Schemas['QuizSummary']
export type QuizDetail = Schemas['QuizDetail']
export type QuizInput = Schemas['QuizCreateRequest']
export type QuestionInput = Schemas['QuestionCreateRequest']
export type Game = Schemas['Game']
export type GameStatus = Game['status']
export type GameCreated = Schemas['GameCreated']
export type GamePublicInfo = Schemas['GamePublicInfo']
export type TeamJoinResponse = Schemas['TeamJoinResponse']

