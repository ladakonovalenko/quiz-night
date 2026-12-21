// The lion mascot (concept "Neon & Lion"). Plain SVG files: cached by the browser, no JS cost.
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
export function Mascot({ pose, className = 'size-28' }: { pose: LionPose; className?: string }) {
  return <img src={POSES[pose]} alt="" aria-hidden="true" draggable={false} data-pose={pose} className={`select-none ${className}`} />
}
