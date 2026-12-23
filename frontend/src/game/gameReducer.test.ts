import { describe, expect, it } from 'vitest'

import type { ServerMessage, Snapshot } from '../realtime/protocol'
import {
  fromSnapshot,
  initialGameView,
  myStanding,
  pendingGroups,
  type GameView,
} from './gameReducer'
import { connectionChanged, errorDismissed, gameSlice, serverMessage } from './gameSlice'

const gameReducer = gameSlice.reducer

const question = {
  id: 11,
  number: 1,
  total: 2,
  round: { number: 1, title: 'Розминка' },
  number_in_round: 1,
  text: 'Хто написав «Каменярів»?',
  points: 1,
  answer_time_sec: 30,
}

function snapshot(overrides: Partial<Snapshot> = {}): Snapshot {
  return {
    role: 'team',
    server_now: 1_000,
    game: { id: 7, code: 'K7MP4Q', quiz_title: 'Вечір', phase: 'lobby', version: 0, question_count: 2 },
    teams: [{ id: 101, name: 'Котики' }],
    question: null,
    timer: null,
    reveal: null,
    leaderboard: null,
    me: { team_id: 101, name: 'Котики', score: 0, answer: null },
    ...overrides,
  }
}

const send = (state: GameView, message: ServerMessage) =>
  gameReducer(state, serverMessage(message))

const teamInLobby = () => send(initialGameView, { type: 'snapshot', payload: snapshot() })

describe('snapshot', () => {
  it('replaces the whole view and marks it ready', () => {
    const state = teamInLobby()

    expect(state.ready).toBe(true)
    expect(state.code).toBe('K7MP4Q')
    expect(state.myTeamId).toBe(101)
    expect(state.teams).toEqual([{ id: 101, name: 'Котики' }])
  })

  it('keeps the connection status', () => {
    const open = gameReducer(initialGameView, connectionChanged('open'))
    expect(send(open, { type: 'snapshot', payload: snapshot() }).connection).toBe('open')
  })

  it('restores my answer after a reconnect', () => {
    const view = fromSnapshot(
      snapshot({
        game: { ...snapshot().game, phase: 'question_active' },
        question,
        me: {
          team_id: 101,
          name: 'Котики',
          score: 2,
          answer: { question_id: 11, text: 'Франко', is_correct: null, points_awarded: null },
        },
      }),
      'open',
    )
    expect(view.myAnswer?.text).toBe('Франко')
    expect(view.myScore).toBe(2)
  })

  it('reads the answers counter from host or screen parts', () => {
    const screen = fromSnapshot(
      snapshot({ role: 'screen', me: undefined, screen: { answers_count: { submitted: 3, total: 5 } } }),
      'open',
    )
    expect(screen.answersCount).toEqual({ submitted: 3, total: 5 })
  })
})

describe('events', () => {
  it('team_joined adds a team once', () => {
    let state = teamInLobby()
    const joined: ServerMessage = {
      type: 'team_joined',
      payload: { team: { id: 102, name: 'Сови' }, team_count: 2 },
    }
    state = send(state, joined)
    state = send(state, joined) // duplicate delivery

    expect(state.teams.map((t) => t.name)).toEqual(['Котики', 'Сови'])
  })

  it('question_started resets per-question data', () => {
    let state = teamInLobby()
    state = { ...state, myAnswer: { questionId: 1, text: 'старе', isCorrect: true, pointsAwarded: 1 } }
    state = send(state, {
      type: 'question_started',
      payload: { question, ends_at: 31_000, server_now: 1_000, remaining_ms: 30_000 },
    })

    expect(state.phase).toBe('question_active')
    expect(state.question?.id).toBe(11)
    expect(state.timer).toEqual({ ends_at: 31_000, server_now: 1_000, remaining_ms: 30_000 })
    expect(state.myAnswer).toBeNull()
    expect(state.reveal).toBeNull()
  })

  it('answer_accepted stores my answer and clears a previous rejection', () => {
    let state: GameView = { ...teamInLobby(), lastRejection: 'empty' }
    state = send(state, {
      type: 'answer_accepted',
      payload: { question_id: 11, text: 'Франко', updated: false },
    })

    expect(state.myAnswer).toEqual({ questionId: 11, text: 'Франко', isCorrect: null, pointsAwarded: null })
    expect(state.lastRejection).toBeNull()
  })

  it('answer_rejected keeps the previous answer', () => {
    let state = send(teamInLobby(), {
      type: 'answer_accepted',
      payload: { question_id: 11, text: 'Франко', updated: false },
    })
    state = send(state, { type: 'answer_rejected', payload: { reason: 'time_is_up', message: '' } })

    expect(state.lastRejection).toBe('time_is_up')
    expect(state.myAnswer?.text).toBe('Франко')
  })

  it('question_closed stops the timer', () => {
    let state = send(teamInLobby(), {
      type: 'question_started',
      payload: { question, ends_at: 31_000, server_now: 1_000, remaining_ms: 30_000 },
    })
    state = send(state, { type: 'question_closed', payload: { question_id: 11, reason: 'timer' } })

    expect(state.phase).toBe('question_closed')
    expect(state.timer).toBeNull()
  })

  it('an answer accepted after question_closed (it waited in the queue) is shown, phase stays closed', () => {
    let state = send(teamInLobby(), {
      type: 'question_started',
      payload: { question, ends_at: 31_000, server_now: 1_000, remaining_ms: 30_000 },
    })
    state = send(state, { type: 'question_closed', payload: { question_id: 11, reason: 'timer' } })
    state = send(state, { type: 'answer_accepted', payload: { question_id: 11, text: 'Франко', updated: false } })

    expect(state.phase).toBe('question_closed')
    expect(state.myAnswer?.text).toBe('Франко')
  })

  it('answer_revealed gives the team its verdict and score', () => {
    let state = send(teamInLobby(), {
      type: 'answer_accepted',
      payload: { question_id: 11, text: 'Франко', updated: false },
    })
    state = send(state, {
      type: 'answer_revealed',
      payload: {
        question_id: 11,
        correct_answer: 'Іван Франко',
        explanation: null,
        your_answer: { text: 'Франко', is_correct: true, points_awarded: 1 },
        your_score: 3,
      },
    })

    expect(state.phase).toBe('answer_revealed')
    expect(state.reveal?.correct_answer).toBe('Іван Франко')
    expect(state.myAnswer?.isCorrect).toBe(true)
    expect(state.myScore).toBe(3)
  })

  it('answer_revealed for host/screen keeps the statistics', () => {
    const state = send(teamInLobby(), {
      type: 'answer_revealed',
      payload: { question_id: 11, correct_answer: 'Київ', explanation: null, correct_count: 4, answered_count: 6 },
    })
    expect(state.correctCount).toBe(4)
  })

  it('leaderboard and game_finished set the standings', () => {
    const board = [
      { team_id: 101, name: 'Котики', score: 3, delta: 1, place: 1 },
      { team_id: 102, name: 'Сови', score: 1, delta: 0, place: 2 },
    ]
    let state = send(teamInLobby(), { type: 'leaderboard', payload: { teams: board } })
    expect(state.phase).toBe('leaderboard')
    expect(myStanding(state)?.place).toBe(1)

    state = send(state, { type: 'game_finished', payload: { leaderboard: board } })
    expect(state.phase).toBe('finished')
  })

  it('review_ready stores groups; pendingGroups counts unjudged ones', () => {
    const group = {
      id: 'g1',
      representative: 'Франко',
      count: 2,
      team_ids: [101, 102],
      variants: [],
      likely_correct: true,
      match_score: 100,
    }
    const state = send(teamInLobby(), {
      type: 'review_ready',
      payload: {
        question_id: 11,
        groups: [
          { ...group, verdict: 'pending' },
          { ...group, id: 'g2', verdict: 'correct' },
        ],
      },
    })
    expect(state.phase).toBe('review')
    expect(pendingGroups(state)).toBe(1)
  })

  it('review_groups_updated replaces only the groups it carries (N-02 delta)', () => {
    const group = {
      id: 'g1',
      representative: 'Франко',
      count: 2,
      team_ids: [101, 102],
      variants: [],
      likely_correct: true,
      match_score: 100,
    }
    let state = send(teamInLobby(), {
      type: 'review_ready',
      payload: {
        question_id: 11,
        groups: [
          { ...group, verdict: 'pending' },
          { ...group, id: 'g2', representative: 'Шевченко', verdict: 'pending' },
        ],
      },
    })
    state = send(state, {
      type: 'review_groups_updated',
      payload: { question_id: 11, groups: [{ ...group, id: 'g2', representative: 'Шевченко', verdict: 'correct' }] },
    })

    expect(state.groups.map((g) => [g.id, g.verdict])).toEqual([
      ['g1', 'pending'],
      ['g2', 'correct'],
    ])
    expect(pendingGroups(state)).toBe(1)
  })

  it('review_groups_updated outside the review (e.g. a late echo) changes nothing', () => {
    const before = teamInLobby()
    const after = send(before, { type: 'review_groups_updated', payload: { question_id: 11, groups: [] } })
    expect(after).toBe(before)
  })

  it('errors are stored and can be dismissed', () => {
    let state = send(teamInLobby(), {
      type: 'error',
      payload: { code: 'forbidden', message: 'nope' },
    })
    expect(state.lastError?.code).toBe('forbidden')
    state = gameReducer(state, errorDismissed())
    expect(state.lastError).toBeNull()
  })
})
