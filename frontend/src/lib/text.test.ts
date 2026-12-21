import { describe, expect, it } from 'vitest'

import { charCount, limitChars, LIMITS } from './text'

describe('charCount', () => {
  it('counts an emoji as one character, like the server', () => {
    expect('🐱'.length).toBe(2) // what the browser's maxLength would count
    expect(charCount('🐱')).toBe(1)
    expect(charCount('Котики 🐱')).toBe(8)
  })

  it('counts code points, so a glued emoji is several (as in Python)', () => {
    expect(charCount('👨\u200d👩\u200d👧')).toBe(5)
  })
})

describe('limitChars', () => {
  it('lets a team type as many cats as the server accepts', () => {
    const forty = '🐱'.repeat(LIMITS.teamName)
    expect(limitChars(forty, LIMITS.teamName)).toBe(forty)
    expect(limitChars(forty + '🐱', LIMITS.teamName)).toBe(forty)
  })

  it('never leaves half an emoji', () => {
    const cut = limitChars('ab🐱', 3)
    expect(cut).toBe('ab🐱')
    expect(limitChars('ab🐱c', 3)).toBe('ab🐱')
    expect(charCount(limitChars('🐱🐱🐱', 2))).toBe(2)
  })

  it('leaves short text alone', () => {
    expect(limitChars('Сови', 40)).toBe('Сови')
  })
})
