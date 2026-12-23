// Rule: every user-visible Ukrainian text lives in src/i18n/uk.ts.
// This test reads the source and fails on Cyrillic outside i18n/ (comments are ignored).
import { describe, expect, it } from 'vitest'

// Vite loads every source file as a plain string: no Node APIs needed.
const SOURCES = import.meta.glob<string>(['../**/*.{ts,tsx}', '!../i18n/**', '!../**/*.test.{ts,tsx}', '!../test/**'], {
  query: '?raw',
  import: 'default',
  eager: true,
})
const CYRILLIC = /[\u0400-\u04FF]/

/** Removes block and line comments (good enough for our code: no '//' inside strings with Cyrillic). */
function stripComments(code: string): string {
  return code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:])\/\/.*$/gm, '$1')
}

describe('no hardcoded Ukrainian text', () => {
  it('keeps comments out of the check', () => {
    expect(stripComments('/** Фраза */ const a = 1 // ще одна')).not.toMatch(CYRILLIC)
    expect(stripComments("const url = 'https://x.ua' // коментар")).toContain('https://x.ua')
  })

  it('really reads the source files', () => {
    expect(Object.keys(SOURCES)).toContain('../components/game.tsx')
  })

  it('finds Cyrillic only in src/i18n', () => {
    const offenders = Object.entries(SOURCES)
      .filter(([, code]) => CYRILLIC.test(stripComments(code)))
      .map(([file]) => file)
    expect(offenders, 'Move these texts to src/i18n/uk.ts').toEqual([])
  })
})
