// Guards WCAG 2.2 AA contrast of the design tokens in every theme (D-78). Reads the real
// theme.css, so a palette change that breaks readability fails CI.
/// <reference types="node" />
import { readFileSync } from 'node:fs'

import { describe, expect, it } from 'vitest'

import { THEME_COLOR, THEMES } from '../lib/theme'

// Read from disk: Vitest turns `?raw` CSS imports into an empty string.
const themeCss = readFileSync(new URL('./theme.css', import.meta.url), 'utf8')

function tokens(block: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [, name, hex] of block.matchAll(/--color-([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) {
    if (name && hex) out[name] = hex.toLowerCase()
  }
  return out
}

/** The default theme is the @theme block; each other theme overrides some of its tokens. */
function themeTokens(name: string): Record<string, string> {
  const base = tokens(/@theme\s*\{([^}]*)\}/.exec(themeCss)?.[1] ?? '')
  const override = new RegExp(`html\\[data-theme='${name}'\\]\\s*\\{([^}]*)\\}`).exec(themeCss)?.[1]
  return { ...base, ...tokens(override ?? '') }
}

function luminance(hex: string): number {
  const channel = (i: number) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5)
}

function contrast(a: string, b: string): number {
  const la = luminance(a)
  const lb = luminance(b)
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}

const SURFACES = ['bg', 'surface', 'surface-raised'] as const
const USED = [
  ...SURFACES,
  'border',
  'border-strong',
  'text',
  'muted',
  'primary',
  'primary-text',
  'primary-contrast',
  'primary-hi',
  'primary-lo',
  'accent',
  'accent-mid',
  'success',
  'danger',
  'highlight',
  'deep',
  'deep-text',
  'deep-muted',
  'shadow',
]

it('checks the formula against a known value', () => {
  expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5)
})

it('the default theme is the @theme block', () => {
  expect(themeCss).toMatch(/@theme\s*\{/)
  expect(THEMES[0]).toBe('savanna')
})

for (const name of THEMES) {
  describe(`theme "${name}" (WCAG 2.2 AA)`, () => {
    const parsed = themeTokens(name)
    // Missing tokens become black, so the contrast checks below fail loudly instead of throwing.
    const T = (token: string): string => parsed[token] ?? '#000000'

    it('has every token the components use', () => {
      for (const token of USED) expect(parsed[token], token).toMatch(/^#[0-9a-f]{6}$/)
    })

    if (name !== 'savanna') {
      it('overrides its own block (not just inherits the default)', () => {
        expect(themeCss).toContain(`html[data-theme='${name}']`)
      })
    }

    it('phone browser bar uses the theme background', () => {
      expect(THEME_COLOR[name]).toBe(T('bg'))
    })

    // 4.5:1 for normal text on every surface.
    for (const fg of ['text', 'muted', 'primary-text', 'accent', 'success', 'danger', 'highlight'] as const) {
      for (const bg of SURFACES) {
        it(`${fg} on ${bg} >= 4.5`, () => expect(contrast(T(fg), T(bg))).toBeGreaterThanOrEqual(4.5))
      }
    }

    it('label on a primary button (and its light end) >= 4.5', () => {
      expect(contrast(T('primary-contrast'), T('primary'))).toBeGreaterThanOrEqual(4.5)
      expect(contrast(T('primary-contrast'), T('primary-hi'))).toBeGreaterThanOrEqual(4.5)
    })

    it('text on the deep panels >= 4.5', () => {
      for (const fg of ['deep-text', 'deep-muted', 'primary'] as const) {
        expect(contrast(T(fg), T('deep')), fg).toBeGreaterThanOrEqual(4.5)
      }
    })

    // 3:1 for control borders (non-text contrast, 1.4.11).
    for (const bg of SURFACES) {
      it(`border-strong on ${bg} >= 3`, () => expect(contrast(T('border-strong'), T(bg))).toBeGreaterThanOrEqual(3))
    }
  })
}
