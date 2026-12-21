import type { Standing } from '../realtime/protocol'

/**
 * Places before the last question, rebuilt from the data itself: previous score = score - delta,
 * ranked like the server ranks (equal scores share a place). No memory between renders is needed,
 * so it also works when the scoreboard opens fresh, or on a projector that just reconnected.
 */
export function previousPlaces(standings: Standing[]): Map<number, number> {
  const before = standings.map((s) => ({ id: s.team_id, score: s.score - s.delta }))
  return new Map(before.map((t) => [t.id, 1 + before.filter((o) => o.score > t.score).length]))
}

/** Places moved per team (positive = up). Empty when nobody had points before (the first question). */
export function placeMoves(standings: Standing[]): Map<number, number> {
  const moves = new Map<number, number>()
  if (standings.every((s) => s.score - s.delta === 0)) return moves
  const before = previousPlaces(standings)
  for (const s of standings) {
    const was = before.get(s.team_id)
    if (was !== undefined && was !== s.place) moves.set(s.team_id, was - s.place)
  }
  return moves
}
