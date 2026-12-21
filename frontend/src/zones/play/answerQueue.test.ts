import { describe, expect, it } from 'vitest'

import { queueDecision } from './answerQueue'

const live = { synced: true, connection: 'open' as const, phase: 'question_active' as const, question: { id: 11 } }
const queued = { questionId: 11, text: 'Франко' }

describe('queueDecision', () => {
  it('does nothing without a queued answer', () => {
    expect(queueDecision(null, live)).toBeNull()
  })

  it('sends once the socket is open and the view is fresh', () => {
    expect(queueDecision(queued, live)).toBe('send')
  })

  it('waits while offline or before the fresh snapshot arrives', () => {
    expect(queueDecision(queued, { ...live, connection: 'reconnecting' })).toBe('wait')
    expect(queueDecision(queued, { ...live, synced: false })).toBe('wait')
  })

  it('drops the answer when its question is over or another one started', () => {
    expect(queueDecision(queued, { ...live, phase: 'review' })).toBe('drop')
    expect(queueDecision(queued, { ...live, question: { id: 12 } })).toBe('drop')
  })
})
