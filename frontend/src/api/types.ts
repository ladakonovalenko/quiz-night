// Types of the REST API (mirror backend/app/schemas).

export interface Host {
  id: number
  email: string
  display_name: string
  created_at: string
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  host: Host
}

export interface Question {
  id: number
  round_id: number
  position: number
  text: string
  correct_answer: string
  accepted_variants: string[]
  answer_time_sec: number | null
  points: number
  explanation: string | null
}

export interface Round {
  id: number
  quiz_id: number
  position: number
  title: string
  questions: Question[]
}

export interface QuizSummary {
  id: number
  title: string
  description: string | null
  round_count: number
  question_count: number
  created_at: string
  updated_at: string
}

export interface QuizDetail {
  id: number
  title: string
  description: string | null
  default_answer_time_sec: number
  similarity_threshold: number
  created_at: string
  updated_at: string
  rounds: Round[]
}

export interface QuizInput {
  title: string
  description?: string | null
  default_answer_time_sec?: number
  similarity_threshold?: number
}

export interface QuestionInput {
  text: string
  correct_answer: string
  accepted_variants: string[]
  answer_time_sec: number | null
  points: number
  explanation: string | null
}

export type GameStatus = 'lobby' | 'in_progress' | 'finished'

export interface Game {
  id: number
  quiz_id: number
  code: string
  status: GameStatus
  venue_name: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface GameCreated extends Game {
  screen_token: string
}

export interface GamePublicInfo {
  code: string
  status: GameStatus
  venue_name: string | null
  quiz_title: string
}

export interface TeamJoinResponse {
  team_id: number
  game_id: number
  game_code: string
  name: string
  team_token: string
}
