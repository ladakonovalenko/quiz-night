import { describe, expect, it } from 'vitest'

import { backoffDelay, classifyClose } from './reconnect'

describe('backoffDelay', () => {
  it('doubles the delay with every attempt (no jitter)', () => {
    const noJitter = () => 0
    expect([0, 1, 2, 3, 4].map((a) => backoffDelay(a, noJitter))).toEqual([
      500, 1000, 2000, 4000, 8000,
    ])
  })

  it('never waits more than 15 s (+20% jitter)', () => {
    expect(backoffDelay(20, () => 0)).toBe(15_000)
    expect(backoffDelay(20, () => 1)).toBe(18_000)
  })

  it('adds up to 20% random jitter', () => {
    expect(backoffDelay(1, () => 0.5)).toBe(1100)
  })
})

describe('classifyClose', () => {
  it.each([
    [1000, 'retry'],
    [1001, 'retry'],
    [1006, 'retry'], // network dropped
    [1011, 'retry'],
    [4401, 'unauthorized'],
    [4400, 'fatal'],
    [4403, 'fatal'],
    [4404, 'fatal'],
    [4410, 'fatal'],
    [4409, 'retry'], // too many connections for this team: a slot frees up soon
    [4429, 'retry'], // too many handshakes from this IP: wait and try again
  ])('code %i -> %s', (code, kind) => {
    expect(classifyClose(code)).toBe(kind)
  })
})
