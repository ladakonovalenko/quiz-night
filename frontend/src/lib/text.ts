// Text length the way the server counts it.
//
// The server (Python) counts Unicode code points: len("🐱") == 1. JavaScript strings and
// the HTML maxLength attribute count UTF-16 units: "🐱".length === 2. With maxLength={40}
// a team could type only 20 cats, while the server allows 40. These helpers count like
// the server, so both sides agree.

/** Same numbers as backend/common/limits.py. */
export const LIMITS = {
  teamName: 40,
  answer: 200,
} as const

/** Number of characters as the server counts them (code points). */
export function charCount(text: string): number {
  return Array.from(text).length
}

/** Cuts the text to `max` characters without splitting an emoji in half. */
export function limitChars(text: string, max: number): string {
  const chars = Array.from(text)
  return chars.length > max ? chars.slice(0, max).join('') : text
}
