import { describe, expect, it, vi } from 'vitest'

import { cueForPhase, SoundBoard, tickSecond } from './sound'

function fakeContext(state: AudioContextState = 'running') {
  const param = () => ({ value: 0, setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn() })
  const oscillators: { start: ReturnType<typeof vi.fn> }[] = []
  const ctx = {
    currentTime: 10,
    destination: {},
    state,
    resume: vi.fn(async () => {
      ctx.state = 'running'
    }),
    createOscillator: vi.fn(() => {
      const osc = { type: 'sine', frequency: param(), connect: vi.fn(), start: vi.fn(), stop: vi.fn() }
      oscillators.push(osc)
      return osc
    }),
    createGain: vi.fn(() => ({ gain: param(), connect: vi.fn() })),
  }
  return { ctx, oscillators }
}

describe('cueForPhase', () => {
  it('plays a chime on reveal and a fanfare at the end', () => {
    expect(cueForPhase('review', 'answer_revealed')).toBe('reveal')
    expect(cueForPhase('leaderboard', 'finished')).toBe('fanfare')
    expect(cueForPhase('lobby', 'question_active')).toBeNull()
  })

  it('stays silent on the first snapshot, so a reconnect does not replay sounds', () => {
    expect(cueForPhase(null, 'answer_revealed')).toBeNull()
    expect(cueForPhase('finished', 'finished')).toBeNull()
  })
})

describe('tickSecond', () => {
  it('ticks only in the last five seconds', () => {
    expect(tickSecond(5_000)).toBe(5)
    expect(tickSecond(4_100)).toBe(5)
    expect(tickSecond(1)).toBe(1)
    expect(tickSecond(5_001)).toBeNull()
    expect(tickSecond(0)).toBeNull()
  })
})

describe('SoundBoard', () => {
  it('is silent until unlocked by a user gesture', () => {
    const { ctx } = fakeContext()
    const board = new SoundBoard(() => ctx as unknown as AudioContext)
    expect(board.play('tick')).toBe(0)
    board.unlock()
    expect(board.unlocked).toBe(true)
    expect(board.play('reveal')).toBe(4)
  })

  it('resumes a suspended context and schedules notes from now', async () => {
    const { ctx, oscillators } = fakeContext('suspended')
    const board = new SoundBoard(() => ctx as unknown as AudioContext)
    board.unlock()
    await Promise.resolve()
    expect(ctx.resume).toHaveBeenCalled()
    board.play('join')
    expect(oscillators).toHaveLength(2)
    expect(oscillators[1]!.start).toHaveBeenCalledWith(10.07)
  })

  it('does nothing where the browser has no Web Audio', () => {
    const board = new SoundBoard(() => null)
    board.unlock()
    expect(board.play('fanfare')).toBe(0)
  })
})
