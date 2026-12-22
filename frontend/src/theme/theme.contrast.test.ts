// Guards WCAG 2.2 AA contrast of the design tokens. Reads the real theme.css,
// so a palette change that breaks readability fails CI.
/// <reference types="node" />
import { readFileSync } from 'node:fs'

import { describe, expect, it } from 'vitest'

// Read from disk: Vitest turns `?raw` CSS imports into an empty string.
const themeCss = readFileSync(new URL('./theme.css', import.meta.url), 'utf8')

function tokens(css: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [, name, hex] of css.matchAll(/--color-([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) {
    if (name && hex) out[name] = hex.toLowerCase()
  }
  return out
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

const parsed = tokens(themeCss)
// Missing tokens become black, so the contrast checks below fail loudly instead of throwing.
const T = (name: string): string => parsed[name] ?? '#000000'
const SURFACES = ['bg', 'surface', 'surface-raised'] as const

describe('theme contrast (WCAG 2.2 AA)', () => {
  it('parses every token the components use', () => {
    for (const name of [...SURFACES, 'border', 'border-strong', 'text', 'muted', 'primary', 'primary-contrast', 'accent', 'success', 'danger']) {
      expect(parsed[name], name).toMatch(/^#[0-9a-f]{6}$/)
    }
  })

  it('checks the formula against a known value', () => {
    expect(contrast('#000000', '#ffffff')).toBeCloseTo(21, 5)
  })

  // 4.5:1 for normal text on every surface.
  for (const fg of ['text', 'muted', 'primary', 'accent', 'success', 'danger'] as const) {
    for (const bg of SURFACES) {
      it(`${fg} on ${bg} >= 4.5`, () => expect(contrast(T(fg), T(bg))).toBeGreaterThanOrEqual(4.5))
    }
  }

  it('label on primary button >= 4.5', () => {
    expect(contrast(T('primary-contrast'), T('primary'))).toBeGreaterThanOrEqual(4.5)
  })

  // 3:1 for control borders (non-text contrast, 1.4.11).
  for (const bg of SURFACES) {
    it(`border-strong on ${bg} >= 3`, () => expect(contrast(T('border-strong'), T(bg))).toBeGreaterThanOrEqual(3))
  }
})
