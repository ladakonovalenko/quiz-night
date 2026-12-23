import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { screenFormat, screenTokens, savedLang, teamSessions } from './storage'

const items = new Map<string, string>()

beforeEach(() => {
  items.clear()
  vi.stubGlobal('localStorage', {
    getItem: (k: string) => items.get(k) ?? null,
    setItem: (k: string, v: string) => void items.set(k, v),
    removeItem: (k: string) => void items.delete(k),
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('stored data is checked when read (U-03)', () => {
  it('a valid team session comes back', () => {
    teamSessions.set('k7mp4q', { token: 't', teamId: 5, name: 'Котики' })
    expect(teamSessions.get('K7MP4Q')).toEqual({ token: 't', teamId: 5, name: 'Котики' })
  })

  it('a broken team session is dropped and reported, not used', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    items.set('quiz-night:team:K7MP4Q', JSON.stringify({ token: 5 }))

    expect(teamSessions.get('K7MP4Q')).toBeNull()
    expect(items.has('quiz-night:team:K7MP4Q')).toBe(false)
    expect(warn).toHaveBeenCalled()
  })

  it('text that is not JSON is dropped too', () => {
    vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    items.set('quiz-night:screen-token:3', '{oops')
    expect(screenTokens.get(3)).toBeNull()
  })

  it('a language or screen format we do not know is ignored', () => {
    vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    items.set('quiz-night:lang', JSON.stringify('fr'))
    items.set('quiz-night:screen-format', JSON.stringify(42))
    expect(savedLang.get()).toBeNull()
    expect(screenFormat.get()).toBeNull()
  })
})
