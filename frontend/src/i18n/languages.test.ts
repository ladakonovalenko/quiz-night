// @vitest-environment jsdom
// Both languages must have the same keys, the same function parameters and real text.
import { afterEach, describe, expect, it } from 'vitest'

import { en } from './en'
import { detectLang, errorText, setLang, t } from './index'
import { uk } from './uk'

type Tree = { [key: string]: unknown }

/** "game.steps.review" -> value, for every leaf. */
function leaves(tree: Tree, prefix = ''): Map<string, unknown> {
  const out = new Map<string, unknown>()
  for (const [key, value] of Object.entries(tree)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (value && typeof value === 'object') leaves(value as Tree, path).forEach((v, k) => out.set(k, v))
    else out.set(path, value)
  }
  return out
}

const UK = leaves(uk as unknown as Tree)
const EN = leaves(en as unknown as Tree)

/** Calls a message function with sample arguments of the right kind. */
function sample(fn: (...args: never[]) => unknown): unknown {
  const args = Array.from({ length: fn.length }, (_, i) => (i === 0 ? 2 : 'x'))
  return (fn as (...a: unknown[]) => unknown)(...args)
}

afterEach(() => setLang('uk'))

describe('languages', () => {
  it('have exactly the same keys', () => {
    expect([...EN.keys()].sort()).toEqual([...UK.keys()].sort())
  })

  it('use functions in the same places, with the same number of parameters', () => {
    for (const [key, value] of UK) {
      const other = EN.get(key)
      expect(typeof other, key).toBe(typeof value)
      if (typeof value === 'function') expect((other as () => void).length, key).toBe(value.length)
    }
  })

  it('English has no Cyrillic and no empty strings', () => {
    for (const [key, value] of EN) {
      const text = typeof value === 'function' ? String(sample(value as () => unknown)) : String(value)
      expect(text.trim(), key).not.toBe('')
      expect(/[\u0400-\u04FF]/.test(text), key).toBe(false)
    }
  })

  it('English plurals and places read naturally', () => {
    expect(en.common.points(1)).toBe('1 point')
    expect(en.common.points(2)).toBe('2 points')
    expect(en.game.place(1)).toBe('1st place')
    expect(en.game.place(12)).toBe('12th place')
    expect(en.play.yourPlace(23, 5)).toBe('You are 23rd · 5 pts')
  })
})

describe('setLang / detectLang', () => {
  it('switches the live `t`, error texts and <html lang>', () => {
    setLang('en')
    expect(t.play.send).toBe('Send')
    expect(errorText('game_not_found')).toBe('No game with this code')
    expect(document.documentElement.lang).toBe('en')
    setLang('uk')
    expect(t.play.send).toBe('Надіслати')
  })

  it('prefers the saved choice, then the browser languages', () => {
    expect(detectLang('en', ['uk-UA'])).toBe('en')
    expect(detectLang(null, ['uk-UA', 'en'])).toBe('uk')
    expect(detectLang(null, ['en-GB', 'pl'])).toBe('en')
    expect(detectLang('de', [])).toBe('uk')
  })
})
