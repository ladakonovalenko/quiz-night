// @vitest-environment jsdom
import { afterEach, describe, expect, it } from 'vitest'

import { savedTheme } from './storage'
import { chooseTheme, DEFAULT_THEME, initTheme, isTheme, nextTheme, onThemeChange, setTheme, theme, THEME_COLOR } from './theme'

afterEach(() => {
  localStorage.clear()
  setTheme(DEFAULT_THEME)
  document.head.innerHTML = ''
})

describe('theme', () => {
  it('starts with Savanna when nothing is saved', () => {
    initTheme()
    expect(theme).toBe('savanna')
    expect(document.documentElement.dataset.theme).toBe('savanna')
  })

  it('restores a saved theme and ignores a broken one', () => {
    savedTheme.set('sand')
    initTheme()
    expect(theme).toBe('sand')
    localStorage.setItem('quiz-night:theme', '"neon"')
    initTheme()
    expect(theme).toBe('savanna')
  })

  it('choosing remembers, updates the phone bar colour and tells the listeners', () => {
    const meta = document.createElement('meta')
    meta.name = 'theme-color'
    document.head.append(meta)
    const seen: string[] = []
    const stop = onThemeChange((value) => seen.push(value))
    chooseTheme('club')
    stop()
    chooseTheme('sand')
    expect(seen).toEqual(['club'])
    expect(savedTheme.get()).toBe('sand')
    expect(meta.content).toBe(THEME_COLOR.sand)
  })

  it('cycles through all three themes', () => {
    expect([nextTheme('savanna'), nextTheme('sand'), nextTheme('club')]).toEqual(['sand', 'club', 'savanna'])
    expect(isTheme('club')).toBe(true)
    expect(isTheme('neon')).toBe(false)
  })
})
