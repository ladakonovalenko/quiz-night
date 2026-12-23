// REST responses, checked at the edge (U-03). The schemas are the source of the types the
// app uses (z.infer); schemas.test.ts proves they match the OpenAPI types (generated.ts),
// so a backend change that `npm run api:types` picks up breaks the type check, not the UI.
import { z } from 'zod'

const timestamp = z.string() // ISO 8601 from the API

export const Host = z.object({
  id: z.number(),
  email: z.string(),
  display_name: z.string(),
  created_at: timestamp,
})

export const SignedIn = z.object({ host: Host })

export const QuizSummary = z.object({
  id: z.number(),
  title: z.string(),
  description: z.string().nullable(),
  round_count: z.number(),
  question_count: z.number(),
  created_at: timestamp,
  updated_at: timestamp,
})

export const Question = z.object({
  id: z.number(),
  round_id: z.number(),
  position: z.number(),
  text: z.string(),
  correct_answer: z.string(),
  accepted_variants: z.array(z.string()),
  answer_time_sec: z.number().nullable(),
  points: z.number(),
  explanation: z.string().nullable(),
})

export const Round = z.object({
  id: z.number(),
  quiz_id: z.number(),
  position: z.number(),
  title: z.string(),
  questions: z.array(Question),
})

export const QuizDetail = z.object({
  id: z.number(),
  title: z.string(),
  description: z.string().nullable(),
  default_answer_time_sec: z.number(),
  similarity_threshold: z.number(),
  created_at: timestamp,
  updated_at: timestamp,
  rounds: z.array(Round),
})

export const GameStatus = z.enum(['lobby', 'in_progress', 'finished'])

export const Game = z.object({
  id: z.number(),
  quiz_id: z.number(),
  code: z.string(),
  status: GameStatus,
  venue_name: z.string().nullable(),
  created_at: timestamp,
  started_at: timestamp.nullable(),
  finished_at: timestamp.nullable(),
})

export const GameCreated = Game.extend({ screen_token: z.string() })

export const GamePublicInfo = z.object({
  code: z.string(),
  status: GameStatus,
  venue_name: z.string().nullable(),
  quiz_title: z.string(),
})

export const TeamJoinResponse = z.object({
  team_id: z.number(),
  game_id: z.number(),
  game_code: z.string(),
  name: z.string(),
  team_token: z.string(),
})

export const WsTicket = z.object({ ticket: z.string(), expires_in: z.number() })
export const ScreenToken = z.object({ screen_token: z.string() })
