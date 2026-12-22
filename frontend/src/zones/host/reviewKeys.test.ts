import { describe, expect, it } from 'vitest'

import type { AnswerGroup } from '../../realtime/protocol'
import { clampIndex, isInteractiveTarget, isTypingTarget, nextPending, reviewKeyAction } from './reviewKeys'

const group = (id: string, verdict: AnswerGroup['verdict']): AnswerGroup => ({
  id,
  representative: id,
  count: 1,
  team_ids: [1],
  variants: [],
  likely_correct: false,
  match_score: 0,
  verdict,
})

describe('reviewKeyAction', () => {
  it('maps physical keys, so the Ukrainian layout works too', () => {
    expect(reviewKeyAction({ code: 'KeyY' })).toBe('accept')
    expect(reviewKeyAction({ code: 'KeyN' })).toBe('reject')
    expect(reviewKeyAction({ code: 'ArrowDown' })).toBe('down')
    expect(reviewKeyAction({ code: 'KeyK' })).toBe('up')
    expect(reviewKeyAction({ code: 'Enter' })).toBe('toggle')
    expect(reviewKeyAction({ code: 'KeyQ' })).toBeNull()
  })

  it('ignores shortcuts with modifiers (Ctrl+N, Cmd+A...)', () => {
    expect(reviewKeyAction({ code: 'KeyN', ctrlKey: true })).toBeNull()
    expect(reviewKeyAction({ code: 'KeyA', metaKey: true })).toBeNull()
    expect(reviewKeyAction({ code: 'KeyY', altKey: true })).toBeNull()
  })

  it('ignores keys while typing in a field', () => {
    expect(reviewKeyAction({ code: 'KeyY', target: { tagName: 'input' } as unknown as EventTarget })).toBeNull()
    expect(reviewKeyAction({ code: 'KeyY', target: { tagName: 'DIV', isContentEditable: true } as unknown as EventTarget })).toBeNull()
  })

  it('does not judge again while a key is held down, but still moves', () => {
    expect(reviewKeyAction({ code: 'KeyY', repeat: true })).toBeNull()
    expect(reviewKeyAction({ code: 'ArrowDown', repeat: true })).toBe('down')
  })
})

describe('Enter on buttons and links (audit A-05)', () => {
  it('leaves Enter to the focused button or link', () => {
    expect(reviewKeyAction({ code: 'Enter', target: { tagName: 'BUTTON' } as unknown as EventTarget })).toBeNull()
    expect(reviewKeyAction({ code: 'Enter', target: { tagName: 'A' } as unknown as EventTarget })).toBeNull()
    const roleButton = { tagName: 'DIV', getAttribute: (n: string) => (n === 'role' ? 'button' : null) }
    expect(isInteractiveTarget(roleButton as unknown as EventTarget)).toBe(true)
  })

  it('still lets Y / N and arrows work while a button has focus', () => {
    const button = { tagName: 'BUTTON' } as unknown as EventTarget
    expect(reviewKeyAction({ code: 'KeyY', target: button })).toBe('accept')
    expect(reviewKeyAction({ code: 'ArrowDown', target: button })).toBe('down')
  })

  it('Enter elsewhere still toggles the per-team list', () => {
    expect(reviewKeyAction({ code: 'Enter', target: { tagName: 'BODY' } as unknown as EventTarget })).toBe('toggle')
  })
})

describe('isTypingTarget', () => {
  it('handles missing targets', () => {
    expect(isTypingTarget(null)).toBe(false)
    expect(isTypingTarget(undefined)).toBe(false)
    expect(isTypingTarget({ tagName: 'BUTTON' } as unknown as EventTarget)).toBe(false)
    expect(isTypingTarget({ tagName: 'SELECT' } as unknown as EventTarget)).toBe(true)
  })
})

describe('nextPending', () => {
  it('finds the next pending group, wrapping around', () => {
    const groups = [group('a', 'pending'), group('b', 'correct'), group('c', 'pending')]
    expect(nextPending(groups, 0)).toBe(2)
    expect(nextPending(groups, 2)).toBe(0)
  })

  it('stays put when nothing is pending', () => {
    expect(nextPending([group('a', 'correct'), group('b', 'incorrect')], 1)).toBe(1)
  })
})

describe('clampIndex', () => {
  it('keeps the index inside the list', () => {
    expect(clampIndex(5, 3)).toBe(2)
    expect(clampIndex(-1, 3)).toBe(0)
    expect(clampIndex(2, 0)).toBe(0)
  })
})
