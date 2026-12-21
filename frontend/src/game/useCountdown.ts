import { useEffect, useState } from 'react'

import { remainingMs } from '../realtime/timeSync'

/**
 * Milliseconds left until `endsAt` (server time), re-rendered ~10 times per second.
 * Every device computes it from the same `endsAt` and its own clock offset,
 * so phones and the projector show the same number.
 */
export function useCountdown(endsAt: number | null, clockOffset: () => number): number {
  // The effect only makes the component re-render; the value is computed during render.
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (endsAt === null) return
    const id = setInterval(() => setNow(Date.now()), 100)
    return () => clearInterval(id)
  }, [endsAt])

  return endsAt === null ? 0 : remainingMs(endsAt, now, clockOffset())
}
