// The current language. `t` is a live binding: after setLang() every `t.x` read
// during the next render returns the new language.
import { en } from './en'
import { uk, type Messages } from './uk'

export const LANGS = ['uk', 'en'] as const
export type Lang = (typeof LANGS)[number]

const DICTS: Record<Lang, Messages> = { uk, en }
const listeners = new Set<(lang: Lang) => void>()

export let lang: Lang = 'uk'
export let t: Messages = uk

export function isLang(value: unknown): value is Lang {
  return typeof value === 'string' && (LANGS as readonly string[]).includes(value)
}

/** Saved choice first, then the browser: Ukrainian for uk (and for an unknown browser), else English. */
export function detectLang(saved: unknown, browserLangs: readonly string[]): Lang {
  if (isLang(saved)) return saved
  if (browserLangs.length === 0) return 'uk'
  return browserLangs.some((l) => l.toLowerCase().startsWith('uk')) ? 'uk' : 'en'
}

export function setLang(next: Lang): void {
  lang = next
  t = DICTS[next]
  if (typeof document !== 'undefined') document.documentElement.lang = next
  listeners.forEach((listener) => listener(next))
}

export function onLangChange(listener: (lang: Lang) => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function errorText(code: string | number, fallback?: string): string {
  return t.errors[String(code)] ?? fallback ?? t.errors.internal_error!
}
