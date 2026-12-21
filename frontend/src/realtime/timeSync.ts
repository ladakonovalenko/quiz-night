// Clock synchronisation between the phone and the server. Pure functions: easy to test.
//
// Phones' clocks can be off by seconds. The server sends its own time; we compute
// offset = serverTime - clientTime and count down locally against `ends_at`.

export interface OffsetSample {
  offset: number // ms to add to Date.now() to get server time
  rtt: number // round-trip time of the ping; smaller = more precise
}

/**
 * One ping/pong exchange.
 * The server's time was read roughly in the middle of the round trip.
 */
export function sampleFromPing(sentAt: number, receivedAt: number, serverNow: number): OffsetSample {
  const rtt = Math.max(0, receivedAt - sentAt)
  const clientMiddle = sentAt + rtt / 2
  return { offset: serverNow - clientMiddle, rtt }
}

/** A sample from any server message: we don't know the latency, so rtt is unknown (Infinity). */
export function sampleFromMessage(receivedAt: number, serverNow: number): OffsetSample {
  return { offset: serverNow - receivedAt, rtt: Number.POSITIVE_INFINITY }
}

/** The sample with the smallest round trip is the most trustworthy. */
export function bestOffset(samples: OffsetSample[]): number {
  if (samples.length === 0) return 0
  let best = samples[0]!
  for (const sample of samples) {
    if (sample.rtt < best.rtt) best = sample
  }
  return best.offset
}

/** Milliseconds left until `endsAt` (server clock), never negative. */
export function remainingMs(endsAt: number, clientNow: number, offset: number): number {
  return Math.max(0, endsAt - (clientNow + offset))
}

/** "0:27" for the timer display (rounded up: 0.2 s left still shows 0:01). */
export function formatCountdown(ms: number): string {
  const totalSeconds = Math.ceil(ms / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${minutes}:${String(seconds).padStart(2, '0')}`
}

/** Keep only the latest N samples: old ones may be stale (laptop slept, clock changed). */
export function addSample(samples: OffsetSample[], sample: OffsetSample, keep = 8): OffsetSample[] {
  return [...samples, sample].slice(-keep)
}
