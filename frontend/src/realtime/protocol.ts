// WebSocket protocol types (mirror backend/games/engine/snapshot.py and messages.py).

export type Phase =
  | 'lobby'
  | 'question_active'
  | 'question_closed'
  | 'review'
  | 'answer_revealed'
  | 'leaderboard'
  | 'finished'

export type Role = 'host' | 'team' | 'screen'

export interface TeamInfo {
  id: number
  name: string
}

export interface PublicQuestion {
  id: number
  number: number
  total: number
  round: { number: number; title: string }
  number_in_round: number
  text: string
  points: number
  answer_time_sec: number
}

export interface Timer {
  ends_at: number // Unix ms, server clock
  server_now: number
  remaining_ms: number
}

export interface Reveal {
  correct_answer: string
  explanation: string | null
}

export interface Standing {
  team_id: number
  name: string
  score: number
  delta: number
  place: number
}

export interface AnswersCount {
  submitted: number
  total: number
}

export type Verdict = 'pending' | 'correct' | 'incorrect' | 'mixed'

export interface GroupVariant {
  text: string
  count: number
  team_ids: number[]
}

export interface AnswerGroup {
  id: string
  representative: string
  count: number
  team_ids: number[]
  variants: GroupVariant[]
  likely_correct: boolean
  match_score: number
  verdict: Verdict
}

export interface HostAnswer {
  team_id: number
  team_name: string
  text: string
  is_correct: boolean | null
  points_awarded: number
}

export interface HostPart {
  question_index: number
  answers_count: AnswersCount
  correct_answer: string | null
  accepted_variants: string[]
  explanation: string | null
  answers: HostAnswer[]
  groups: AnswerGroup[]
  scores: { team_id: number; score: number }[]
}

export interface MyAnswer {
  question_id: number
  text: string
  is_correct: boolean | null
  points_awarded: number | null
}

export interface TeamPart {
  team_id: number
  name: string | null
  score: number
  answer: MyAnswer | null
}

export interface Snapshot {
  role: Role
  server_now: number
  game: {
    id: number
    code: string
    quiz_title: string
    phase: Phase
    version: number
    question_count: number
  }
  teams: TeamInfo[]
  question: PublicQuestion | null
  timer: Timer | null
  reveal: Reveal | null
  leaderboard: Standing[] | null
  host?: HostPart
  me?: TeamPart
  screen?: { answers_count: AnswersCount }
}

/** Every message the server can send. */
export type ServerMessage =
  | { type: 'snapshot'; payload: Snapshot }
  | { type: 'team_joined'; payload: { team: TeamInfo; team_count: number } }
  | { type: 'question_started'; payload: { question: PublicQuestion } & Timer }
  | { type: 'answers_count'; payload: AnswersCount }
  | { type: 'answer_accepted'; payload: { question_id: number; text: string; updated: boolean } }
  | { type: 'answer_rejected'; payload: { reason: string; message: string } }
  | { type: 'question_closed'; payload: { question_id: number; reason: 'host' | 'timer' } }
  | { type: 'review_ready'; payload: { question_id: number; groups: AnswerGroup[] } }
  // After a verdict: only the groups it touched (the rest are unchanged).
  | { type: 'review_groups_updated'; payload: { question_id: number; groups: AnswerGroup[] } }
  | {
      type: 'answer_revealed'
      payload: {
        question_id: number
        correct_answer: string
        explanation: string | null
        correct_count?: number
        answered_count?: number
        your_answer?: { text: string; is_correct: boolean; points_awarded: number } | null
        your_score?: number
      }
    }
  | { type: 'leaderboard'; payload: { teams: Standing[] } }
  | { type: 'game_finished'; payload: { leaderboard: Standing[] } }
  | { type: 'error'; payload: { code: string; message: string } }
  | { type: 'pong'; payload: { server_now: number } }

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
