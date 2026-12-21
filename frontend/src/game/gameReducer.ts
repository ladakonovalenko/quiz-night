// Game state on the client: the last snapshot plus every event since.
// A pure reducer: (state, action) -> new state. No network, no timers: easy to test.

import type {
  AnswerGroup,
  AnswersCount,
  Phase,
  PublicQuestion,
  Reveal,
  ServerMessage,
  Snapshot,
  Standing,
  TeamInfo,
  Timer,
} from '../realtime/protocol'
import type { ConnectionStatus } from '../realtime/GameSocket'

export interface MyAnswerView {
  questionId: number
  text: string
  isCorrect: boolean | null
  pointsAwarded: number | null
}

export interface GameView {
  ready: boolean // false until the first snapshot
  synced: boolean // true after a snapshot on the current connection: the view is not stale
  connection: ConnectionStatus
  role: Snapshot['role'] | null
  code: string
  quizTitle: string
  phase: Phase
  questionCount: number
  teams: TeamInfo[]
  question: PublicQuestion | null
  timer: Timer | null
  reveal: Reveal | null
  leaderboard: Standing[] | null
  answersCount: AnswersCount | null
  correctCount: number | null // how many teams were right (host & screen, after reveal)
  // host only
  groups: AnswerGroup[]
  // team only
  myTeamId: number | null
  myName: string | null
  myScore: number
  myAnswer: MyAnswerView | null
  lastRejection: string | null // reason of the last answer_rejected
  // everyone
  lastError: { code: string; message: string } | null
}

export type GameAction =
  | { type: 'server'; message: ServerMessage }
  | { type: 'connection'; status: ConnectionStatus }
  | { type: 'dismissError' }

export const initialGameView: GameView = {
  ready: false,
  synced: false,
  connection: 'connecting',
  role: null,
  code: '',
  quizTitle: '',
  phase: 'lobby',
  questionCount: 0,
  teams: [],
  question: null,
  timer: null,
  reveal: null,
  leaderboard: null,
  answersCount: null,
  correctCount: null,
  groups: [],
  myTeamId: null,
  myName: null,
  myScore: 0,
  myAnswer: null,
  lastRejection: null,
  lastError: null,
}

export function fromSnapshot(snapshot: Snapshot, connection: ConnectionStatus): GameView {
  const answer = snapshot.me?.answer ?? null
  return {
    ...initialGameView,
    ready: true,
    synced: true,
    connection,
    role: snapshot.role,
    code: snapshot.game.code,
    quizTitle: snapshot.game.quiz_title,
    phase: snapshot.game.phase,
    questionCount: snapshot.game.question_count,
    teams: snapshot.teams,
    question: snapshot.question,
    timer: snapshot.timer,
    reveal: snapshot.reveal,
    leaderboard: snapshot.leaderboard,
    answersCount: snapshot.host?.answers_count ?? snapshot.screen?.answers_count ?? null,
    groups: snapshot.host?.groups ?? [],
    myTeamId: snapshot.me?.team_id ?? null,
    myName: snapshot.me?.name ?? null,
    myScore: snapshot.me?.score ?? 0,
    myAnswer: answer
      ? {
          questionId: answer.question_id,
          text: answer.text,
          isCorrect: answer.is_correct,
          pointsAwarded: answer.points_awarded,
        }
      : null,
  }
}

export function gameReducer(state: GameView, action: GameAction): GameView {
  switch (action.type) {
    case 'connection':
      // A new or lost connection: the view may be stale until the server sends a fresh snapshot.
      return { ...state, connection: action.status, synced: false }
    case 'dismissError':
      return { ...state, lastError: null, lastRejection: null }
    case 'server':
      return applyMessage(state, action.message)
  }
}

function applyMessage(state: GameView, message: ServerMessage): GameView {
  switch (message.type) {
    case 'snapshot':
      return fromSnapshot(message.payload, state.connection)

    case 'team_joined': {
      if (state.teams.some((t) => t.id === message.payload.team.id)) return state
      return { ...state, teams: [...state.teams, message.payload.team] }
    }

    case 'question_started': {
      const { question, ...timer } = message.payload
      return {
        ...state,
        phase: 'question_active',
        question,
        timer,
        reveal: null,
        correctCount: null,
        groups: [],
        myAnswer: null,
        lastRejection: null,
      }
    }

    case 'answers_count':
      return { ...state, answersCount: message.payload }

    case 'answer_accepted':
      return {
        ...state,
        lastRejection: null,
        myAnswer: {
          questionId: message.payload.question_id,
          text: message.payload.text,
          isCorrect: null,
          pointsAwarded: null,
        },
      }

    case 'answer_rejected':
      return { ...state, lastRejection: message.payload.reason }

    case 'question_closed':
      return { ...state, phase: 'question_closed', timer: null }

    case 'review_ready':
      return { ...state, phase: 'review', groups: message.payload.groups }

    case 'answer_revealed': {
      const p = message.payload
      const next: GameView = {
        ...state,
        phase: 'answer_revealed',
        timer: null,
        reveal: { correct_answer: p.correct_answer, explanation: p.explanation },
        correctCount: p.correct_count ?? state.correctCount,
      }
      if (p.your_score !== undefined) next.myScore = p.your_score
      if (p.your_answer !== undefined) {
        next.myAnswer = p.your_answer
          ? {
              questionId: p.question_id,
              text: p.your_answer.text,
              isCorrect: p.your_answer.is_correct,
              pointsAwarded: p.your_answer.points_awarded,
            }
          : null
      }
      return next
    }

    case 'leaderboard':
      return { ...state, phase: 'leaderboard', leaderboard: message.payload.teams }

    case 'game_finished':
      return {
        ...state,
        phase: 'finished',
        timer: null,
        leaderboard: message.payload.leaderboard,
      }

    case 'error':
      return { ...state, lastError: message.payload }

    case 'pong':
      return state
  }
}

/** The leaderboard row of my team (team view). */
export function myStanding(state: GameView): Standing | null {
  return state.leaderboard?.find((s) => s.team_id === state.myTeamId) ?? null
}

/** Review is complete when no group is waiting for a verdict. */
export function pendingGroups(state: GameView): number {
  return state.groups.filter((g) => g.verdict === 'pending').length
}
