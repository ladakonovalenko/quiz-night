// WebSocket protocol (mirrors backend/games/engine/snapshot.py and messages.py).
//
// U-03: the schemas are the source; the types are inferred from them (z.infer), so they
// cannot drift apart. Every message from the server is checked once, at the edge
// (GameSocket); the rest of the app can trust the types.
import { z } from 'zod'

export const Phase = z.enum([
  'lobby',
  'question_active',
  'question_closed',
  'review',
  'answer_revealed',
  'leaderboard',
  'finished',
])
export type Phase = z.infer<typeof Phase>

export const Role = z.enum(['host', 'team', 'screen'])
export type Role = z.infer<typeof Role>

export const TeamInfo = z.object({ id: z.number(), name: z.string() })
export type TeamInfo = z.infer<typeof TeamInfo>

export const PublicQuestion = z.object({
  id: z.number(),
  number: z.number(),
  total: z.number(),
  round: z.object({ number: z.number(), title: z.string() }),
  number_in_round: z.number(),
  text: z.string(),
  points: z.number(),
  answer_time_sec: z.number(),
})
export type PublicQuestion = z.infer<typeof PublicQuestion>

export const Timer = z.object({
  ends_at: z.number(), // Unix ms, server clock
  server_now: z.number(),
  remaining_ms: z.number(),
})
export type Timer = z.infer<typeof Timer>

export const Reveal = z.object({ correct_answer: z.string(), explanation: z.string().nullable() })
export type Reveal = z.infer<typeof Reveal>

export const Standing = z.object({
  team_id: z.number(),
  name: z.string(),
  score: z.number(),
  delta: z.number(),
  place: z.number(),
})
export type Standing = z.infer<typeof Standing>

export const AnswersCount = z.object({ submitted: z.number(), total: z.number() })
export type AnswersCount = z.infer<typeof AnswersCount>

export const Verdict = z.enum(['pending', 'correct', 'incorrect', 'mixed'])
export type Verdict = z.infer<typeof Verdict>

export const GroupVariant = z.object({ text: z.string(), count: z.number(), team_ids: z.array(z.number()) })
export type GroupVariant = z.infer<typeof GroupVariant>

export const AnswerGroup = z.object({
  id: z.string(),
  representative: z.string(),
  count: z.number(),
  team_ids: z.array(z.number()),
  variants: z.array(GroupVariant),
  likely_correct: z.boolean(),
  match_score: z.number(),
  verdict: Verdict,
})
export type AnswerGroup = z.infer<typeof AnswerGroup>

export const HostAnswer = z.object({
  team_id: z.number(),
  team_name: z.string(),
  text: z.string(),
  is_correct: z.boolean().nullable(),
  points_awarded: z.number(),
})
export type HostAnswer = z.infer<typeof HostAnswer>

export const HostPart = z.object({
  question_index: z.number(),
  answers_count: AnswersCount,
  correct_answer: z.string().nullable(),
  accepted_variants: z.array(z.string()),
  explanation: z.string().nullable(),
  answers: z.array(HostAnswer),
  groups: z.array(AnswerGroup),
  scores: z.array(z.object({ team_id: z.number(), score: z.number() })),
})
export type HostPart = z.infer<typeof HostPart>

export const MyAnswer = z.object({
  question_id: z.number(),
  text: z.string(),
  is_correct: z.boolean().nullable(),
  points_awarded: z.number().nullable(),
})
export type MyAnswer = z.infer<typeof MyAnswer>

export const TeamPart = z.object({
  team_id: z.number(),
  name: z.string().nullable(),
  score: z.number(),
  answer: MyAnswer.nullable(),
})
export type TeamPart = z.infer<typeof TeamPart>

export const Snapshot = z.object({
  role: Role,
  server_now: z.number(),
  game: z.object({
    id: z.number(),
    code: z.string(),
    quiz_title: z.string(),
    phase: Phase,
    version: z.number(),
    question_count: z.number(),
  }),
  teams: z.array(TeamInfo),
  question: PublicQuestion.nullable(),
  timer: Timer.nullable(),
  reveal: Reveal.nullable(),
  leaderboard: z.array(Standing).nullable(),
  host: HostPart.optional(),
  me: TeamPart.optional(),
  screen: z.object({ answers_count: AnswersCount }).optional(),
})
export type Snapshot = z.infer<typeof Snapshot>

const msg = <T extends string, P extends z.ZodType>(type: T, payload: P) =>
  z.object({ type: z.literal(type), payload })

/** Every message the server can send. */
export const ServerMessage = z.discriminatedUnion('type', [
  msg('snapshot', Snapshot),
  msg('team_joined', z.object({ team: TeamInfo, team_count: z.number() })),
  msg('question_started', Timer.extend({ question: PublicQuestion })),
  msg('answers_count', AnswersCount),
  msg('answer_accepted', z.object({ question_id: z.number(), text: z.string(), updated: z.boolean() })),
  msg('answer_rejected', z.object({ reason: z.string(), message: z.string() })),
  msg('question_closed', z.object({ question_id: z.number(), reason: z.enum(['host', 'timer']) })),
  msg('review_ready', z.object({ question_id: z.number(), groups: z.array(AnswerGroup) })),
  // After a verdict: only the groups it touched (the rest are unchanged).
  msg('review_groups_updated', z.object({ question_id: z.number(), groups: z.array(AnswerGroup) })),
  msg(
    'answer_revealed',
    z.object({
      question_id: z.number(),
      correct_answer: z.string(),
      explanation: z.string().nullable(),
      correct_count: z.number().optional(),
      answered_count: z.number().optional(),
      your_answer: z
        .object({ text: z.string(), is_correct: z.boolean(), points_awarded: z.number() })
        .nullable()
        .optional(),
      your_score: z.number().optional(),
    }),
  ),
  msg('leaderboard', z.object({ teams: z.array(Standing) })),
  msg('game_finished', z.object({ leaderboard: z.array(Standing) })),
  msg('error', z.object({ code: z.string(), message: z.string() })),
  msg('pong', z.object({ server_now: z.number() })),
])
export type ServerMessage = z.infer<typeof ServerMessage>

/** A short, readable reason why a message did not match (for the log and the toast). */
export function describeIssues(error: z.ZodError): string {
  return error.issues
    .slice(0, 3)
    .map((issue) => `${issue.path.join('.') || '(root)'}: ${issue.message}`)
    .join('; ')
}

export type ClientMessageType =
  | 'submit_answer'
  | 'host:start_game'
  | 'host:close_question'
  | 'host:open_review'
  | 'host:judge'
  | 'host:reveal_answer'
  | 'host:show_leaderboard'
  | 'host:next'
  | 'host:finish'
  | 'ping'

/** Close codes sent by the server (backend/realtime/ws_auth.py). */
export const CloseCode = {
  BAD_REQUEST: 4400,
  UNAUTHORIZED: 4401,
  FORBIDDEN: 4403,
  NOT_FOUND: 4404,
  GAME_STATE_LOST: 4410,
  // Temporary: a slot frees up soon, so the client retries with backoff.
  TOO_MANY_CONNECTIONS: 4409,
  TOO_MANY_HANDSHAKES: 4429,
} as const
