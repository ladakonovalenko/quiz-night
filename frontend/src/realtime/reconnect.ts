import { CloseCode } from './protocol'

/**
 * Exponential backoff: 0.5 s, 1 s, 2 s, 4 s ... up to 15 s, plus random jitter.
 * Jitter spreads reconnects, so 50 phones do not hit the server at the same millisecond
 * after Wi-Fi in the bar comes back.
 */
export function backoffDelay(attempt: number, random: () => number = Math.random): number {
  const base = Math.min(15_000, 500 * 2 ** attempt)
  const jitter = base * 0.2 * random()
  return Math.round(base + jitter)
}

export type CloseKind = 'retry' | 'unauthorized' | 'fatal'

/** What to do after the socket closed with this code. */
export function classifyClose(code: number): CloseKind {
  if (code === CloseCode.UNAUTHORIZED) return 'unauthorized'
  if (
    code === CloseCode.BAD_REQUEST ||
    code === CloseCode.FORBIDDEN ||
    code === CloseCode.NOT_FOUND ||
    code === CloseCode.GAME_STATE_LOST
  ) {
    return 'fatal'
  }
  // 1000/1001 (server restart, tab hidden), 1006 (network): try again.
  return 'retry'
}
