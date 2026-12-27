// The lion mascot (concept "Neon & Lion"). Plain SVG files: cached by the browser, no JS cost.
import type { CSSProperties, ReactNode } from 'react'

import cheer from '../assets/mascot/lion-cheer.svg'
import cup from '../assets/mascot/lion-cup.svg'
import mic from '../assets/mascot/lion-mic.svg'
import ok from '../assets/mascot/lion-ok.svg'

export type LionPose = 'mic' | 'ok' | 'cheer' | 'cup'

const POSES: Record<LionPose, string> = { mic, ok, cheer, cup }

/**
 * Decorative: the text next to it always says the same thing, so screen readers skip it (alt="").
 * `className` sets the size, e.g. "size-28" on a phone or "h-[18vh]" on the projector.
 */
export function Mascot({ pose, className = 'size-28', style }: { pose: LionPose; className?: string; style?: CSSProperties }) {
  return <img src={POSES[pose]} alt="" aria-hidden="true" draggable={false} data-pose={pose} className={`select-none ${className}`} style={style} />
}

/**
 * The lion on a stage: a lamp on a rod above it, a soft beam, a lit floor and a shadow
 * (design D-78). `size` is the stage's side (px, or a CSS length such as "30vh"); the lion takes most of it.
 * `children` are extra props drawn over the stage (the magnifier, the 404 sign).
 */
export function Spotlit({ pose, size = 220, children }: { pose: LionPose; size?: number | string; children?: ReactNode }) {
  const side = typeof size === 'number' ? `${size}px` : size
  return (
    <div className="relative flex shrink-0 items-center justify-center" style={{ width: side, height: side }}>
      <div className="spot" aria-hidden="true">
        <span className="spot-beam" />
        <span className="spot-lamp" />
      </div>
      <Mascot pose={pose} className="relative w-auto" style={{ height: `calc(${side} * 0.7)`, marginTop: `calc(${side} * 0.08)` }} />
      {children}
    </div>
  )
}
