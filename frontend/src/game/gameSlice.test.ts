import { describe, expect, it } from 'vitest'

import type { Snapshot } from '../realtime/protocol'
import {
  connectionChanged,
  errorDismissed,
  makeGameStore,
  selectView,
  serverMessage,
} from './gameSlice'

const snapshot: Snapshot = {
  role: 'screen',
  server_now: 1000,
  game: {
    id: 1,
    code: 'K7MP4Q',
    quiz_title: 'Вечір',
    phase: 'lobby',
    version: 3,
    question_count: 2,
  },
  teams: [{ id: 10, name: 'Котики' }],
  question: null,
  timer: null,
  reveal: null,
  leaderboard: null,
  screen: { answers_count: { submitted: 0, total: 1 } },
}

describe('game store (Redux Toolkit)', () => {
  it('starts empty and fills from the first snapshot', () => {
    const store = makeGameStore()
    expect(selectView(store.getState()).ready).toBe(false)

    store.dispatch(serverMessage({ type: 'snapshot', payload: snapshot }))

    const view = selectView(store.getState())
    expect(view.ready && view.synced).toBe(true)
    expect(view.code).toBe('K7MP4Q')
    expect(view.answersCount).toEqual({ submitted: 0, total: 1 })
  })

  it('applies events without mutating the previous state', () => {
    const store = makeGameStore()
    store.dispatch(serverMessage({ type: 'snapshot', payload: snapshot }))
    const before = selectView(store.getState())

    store.dispatch(
      serverMessage({
        type: 'team_joined',
        payload: { team: { id: 11, name: 'Сови' }, team_count: 2 },
      }),
    )

    expect(selectView(store.getState()).teams.map((t) => t.name)).toEqual(['Котики', 'Сови'])
    expect(before.teams).toHaveLength(1) // the old state object is untouched
  })

  it('marks the view stale on reconnect and clears errors on dismiss', () => {
    const store = makeGameStore()
    store.dispatch(serverMessage({ type: 'snapshot', payload: snapshot }))
    store.dispatch(
      serverMessage({ type: 'error', payload: { code: 'forbidden', message: 'no' } }),
    )
    store.dispatch(connectionChanged('reconnecting'))

    let view = selectView(store.getState())
    expect(view.synced).toBe(false)
    expect(view.connection).toBe('reconnecting')
    expect(view.lastError?.code).toBe('forbidden')

    store.dispatch(errorDismissed())
    view = selectView(store.getState())
    expect(view.lastError).toBeNull()
  })
})
