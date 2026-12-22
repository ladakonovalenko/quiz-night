import { describe, expect, it } from 'vitest'

import type { Standing } from '../realtime/protocol'
import { placeMoves, previousPlaces } from './placeMoves'

const row = (team_id: number, place: number, score: number, delta: number): Standing => ({
  team_id,
  name: `T${team_id}`,
  place,
  score,
  delta,
})

describe('placeMoves', () => {
  it('rebuilds previous places from score - delta, with shared places for ties', () => {
    // before: T1 3, T2 3, T3 1 -> places 1, 1, 3
    const now = [row(3, 1, 4, 3), row(1, 2, 3, 0), row(2, 2, 3, 0)]
    expect(previousPlaces(now)).toEqual(new Map([[3, 3], [1, 1], [2, 1]]))
  })

  it('counts places moved up (positive) and down (negative)', () => {
    const moves = placeMoves([row(3, 1, 4, 3), row(1, 2, 3, 0), row(2, 2, 3, 0)])
    expect(moves.get(3)).toBe(2)
    expect(moves.get(1)).toBe(-1)
    expect(moves.get(2)).toBe(-1)
  })

  it('shows no moves after the first question, when everyone started at zero', () => {
    expect(placeMoves([row(1, 1, 1, 1), row(2, 2, 0, 0)]).size).toBe(0)
  })

  it('leaves out teams that kept their place', () => {
    expect(placeMoves([row(1, 1, 5, 1), row(2, 2, 2, 1)]).size).toBe(0)
  })
})
