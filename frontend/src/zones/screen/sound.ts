// Room sounds, only on the projector. Synthesized with the Web Audio API:
// no audio files to download or license, nothing to load on a slow network.
import type { Phase } from '../../realtime/protocol'

export type Cue = 'tick' | 'reveal' | 'fanfare' | 'join'

/** Which cue a phase change plays. Nothing on the first snapshot (a reconnect must not replay sounds). */
export function cueForPhase(previous: Phase | null, next: Phase): Cue | null {
  if (previous === null || previous === next) return null
  if (next === 'answer_revealed') return 'reveal'
  if (next === 'finished') return 'fanfare'
  return null
}

/** The whole second to tick for in the last 5 seconds, else null. */
export function tickSecond(leftMs: number): number | null {
  const second = Math.ceil(leftMs / 1000)
  return second >= 1 && second <= 5 ? second : null
}

interface Note {
  freq: number
  at: number // seconds from now
  dur: number
  type?: OscillatorType
  gain?: number
}

const SCORES: Record<Cue, Note[]> = {
  tick: [{ freq: 880, at: 0, dur: 0.06, type: 'square', gain: 0.08 }],
  join: [
    { freq: 660, at: 0, dur: 0.08, gain: 0.12 },
    { freq: 990, at: 0.07, dur: 0.12, gain: 0.12 },
  ],
  // A rising major arpeggio: "ta-da".
  reveal: [
    { freq: 523.25, at: 0, dur: 0.14 },
    { freq: 659.25, at: 0.1, dur: 0.14 },
    { freq: 783.99, at: 0.2, dur: 0.14 },
    { freq: 1046.5, at: 0.3, dur: 0.45 },
  ],
  fanfare: [
    { freq: 392, at: 0, dur: 0.18, type: 'sawtooth', gain: 0.1 },
    { freq: 392, at: 0.2, dur: 0.18, type: 'sawtooth', gain: 0.1 },
    { freq: 523.25, at: 0.4, dur: 0.3, type: 'sawtooth', gain: 0.12 },
    { freq: 659.25, at: 0.75, dur: 0.3, type: 'sawtooth', gain: 0.12 },
    { freq: 783.99, at: 1.1, dur: 0.8, type: 'sawtooth', gain: 0.14 },
  ],
}

type AudioContextLike = Pick<AudioContext, 'currentTime' | 'destination' | 'state' | 'resume' | 'createOscillator' | 'createGain'>

/**
 * Browsers block audio until the user interacts with the page, so the context
 * is created by `unlock()` (call it from a click or key press).
 */
export class SoundBoard {
  private ctx: AudioContextLike | null = null
  private readonly createContext: () => AudioContextLike | null

  constructor(createContext?: () => AudioContextLike | null) {
    this.createContext = createContext ?? (() => (typeof AudioContext === 'undefined' ? null : new AudioContext()))
  }

  get unlocked(): boolean {
    return this.ctx !== null && this.ctx.state === 'running'
  }

  unlock(): void {
    this.ctx ??= this.createContext()
    if (this.ctx && this.ctx.state !== 'running') void this.ctx.resume()
  }

  /** Returns how many notes were scheduled (0 while still locked). Muting is the caller's choice. */
  play(cue: Cue): number {
    const ctx = this.ctx
    if (!ctx || ctx.state !== 'running') return 0
    const start = ctx.currentTime
    for (const note of SCORES[cue]) {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = note.type ?? 'triangle'
      osc.frequency.value = note.freq
      const t0 = start + note.at
      const peak = note.gain ?? 0.18
      // Short attack and exponential release: no clicks.
      gain.gain.setValueAtTime(0.0001, t0)
      gain.gain.exponentialRampToValueAtTime(peak, t0 + 0.01)
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + note.dur)
      osc.connect(gain)
      gain.connect(ctx.destination)
      osc.start(t0)
      osc.stop(t0 + note.dur + 0.02)
    }
    return SCORES[cue].length
  }
}
