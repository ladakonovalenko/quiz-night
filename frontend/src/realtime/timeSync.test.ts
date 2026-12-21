import { describe, expect, it } from 'vitest'

import {
  addSample,
  bestOffset,
  formatCountdown,
  remainingMs,
  sampleFromMessage,
  sampleFromPing,
} from './timeSync'

describe('sampleFromPing', () => {
  it('assumes the server read its clock in the middle of the round trip', () => {
    // Sent at 1000, received at 1100 (rtt 100). Server said 5050 => offset 5050 - 1050.
    expect(sampleFromPing(1000, 1100, 5050)).toEqual({ offset: 4000, rtt: 100 })
  })

  it('handles a phone clock that is behind the server', () => {
    expect(sampleFromPing(10_000, 10_020, 7_010).offset).toBe(-3_000)
  })
})

describe('bestOffset', () => {
  it('is 0 without samples', () => {
    expect(bestOffset([])).toBe(0)
  })

  it('trusts the sample with the smallest round trip', () => {
    const samples = [
      { offset: 900, rtt: 400 },
      { offset: 1000, rtt: 20 },
      sampleFromMessage(0, 1500), // unknown latency: rtt = Infinity
    ]
    expect(bestOffset(samples)).toBe(1000)
  })

  it('falls back to a rough message sample before the first ping', () => {
    expect(bestOffset([sampleFromMessage(1000, 3000)])).toBe(2000)
  })
})

describe('addSample', () => {
  it('keeps only the latest samples', () => {
    let samples = [] as ReturnType<typeof sampleFromMessage>[]
    for (let i = 0; i < 10; i++) samples = addSample(samples, { offset: i, rtt: i }, 3)
    expect(samples.map((s) => s.offset)).toEqual([7, 8, 9])
  })
})

describe('remainingMs', () => {
  it('counts down against the server clock', () => {
    // ends_at (server) = 60_000; phone says 49_000 but is 1_000 ms behind the server.
    expect(remainingMs(60_000, 49_000, 1_000)).toBe(10_000)
  })

  it('two devices with different clocks show the same time left', () => {
    const endsAt = 1_000_000
    const projector = remainingMs(endsAt, 990_000, 0) // correct clock
    const phone = remainingMs(endsAt, 993_000, -3_000) // 3 s ahead, offset fixes it
    expect(phone).toBe(projector)
  })

  it('never goes below zero', () => {
    expect(remainingMs(1000, 5000, 0)).toBe(0)
  })
})

describe('formatCountdown', () => {
  it.each([
    [30_000, '0:30'],
    [29_001, '0:30'], // rounds up: the last fraction still shows the full second
    [1, '0:01'],
    [0, '0:00'],
    [75_000, '1:15'],
    [600_000, '10:00'],
  ])('%i ms -> %s', (ms, text) => {
    expect(formatCountdown(ms)).toBe(text)
  })
})
