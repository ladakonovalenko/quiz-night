// Keyboard control of the review panel. Pure functions: easy to test without a DOM.
import type { AnswerGroup } from '../../realtime/protocol'

export type ReviewAction = 'up' | 'down' | 'accept' | 'reject' | 'toggle'

/** The part of a KeyboardEvent we look at. */
export interface KeyLike {
  code: string
  repeat?: boolean
  ctrlKey?: boolean
  metaKey?: boolean
  altKey?: boolean
  target?: EventTarget | null
}

// event.code is the physical key, so Y and N work in the Ukrainian layout too
// (there `key` would be "н" and "т").
const KEYS: Record<string, ReviewAction> = {
  ArrowUp: 'up',
  KeyK: 'up',
  ArrowDown: 'down',
  KeyJ: 'down',
  KeyY: 'accept',
  KeyA: 'accept',
  KeyN: 'reject',
  KeyD: 'reject',
  Enter: 'toggle',
}

/** True when the user is typing somewhere: shortcuts must not steal those keys. */
export function isTypingTarget(target: EventTarget | null | undefined): boolean {
  if (!target || typeof target !== 'object') return false
  const el = target as { tagName?: string; isContentEditable?: boolean }
  const tag = el.tagName?.toUpperCase()
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.isContentEditable === true
}

/** Buttons and links handle Enter themselves; a shortcut must not cancel their click (audit A-05). */
export function isInteractiveTarget(target: EventTarget | null | undefined): boolean {
  if (!target || typeof target !== 'object') return false
  const el = target as { tagName?: string; getAttribute?: (name: string) => string | null }
  const tag = el.tagName?.toUpperCase()
  return tag === 'BUTTON' || tag === 'A' || tag === 'SUMMARY' || el.getAttribute?.('role') === 'button'
}

export function reviewKeyAction(event: KeyLike): ReviewAction | null {
  if (event.ctrlKey || event.metaKey || event.altKey) return null
  if (isTypingTarget(event.target)) return null
  const action = KEYS[event.code] ?? null
  if (action === 'toggle' && isInteractiveTarget(event.target)) return null
  // A held-down Y must not judge several groups in a row.
  if (event.repeat && (action === 'accept' || action === 'reject' || action === 'toggle')) return null
  return action
}

/** Next group that still needs a decision after `from`, wrapping around; `from` itself if none. */
export function nextPending(groups: AnswerGroup[], from: number): number {
  for (let step = 1; step <= groups.length; step++) {
    const i = (from + step) % groups.length
    if (groups[i]?.verdict === 'pending') return i
  }
  return from
}

/** Keeps the selection inside the list when groups change. */
export function clampIndex(index: number, length: number): number {
  if (length === 0) return 0
  return Math.min(Math.max(index, 0), length - 1)
}
