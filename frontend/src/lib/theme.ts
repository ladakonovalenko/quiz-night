// The colour theme (D-78). The tokens live in theme/theme.css; this only picks which set
// <html data-theme> uses, remembers the choice and tells the switches when it changes.
import { savedTheme } from './storage'

export const THEMES = ['savanna', 'sand', 'club'] as const
export type Theme = (typeof THEMES)[number]
export const DEFAULT_THEME: Theme = 'savanna'

/** Browser bar colour on phones: the theme's background. Kept in sync with theme.css. */
export const THEME_COLOR: Record<Theme, string> = { savanna: '#1a0f08', sand: '#fff1e6', club: '#020b14' }

const listeners = new Set<(theme: Theme) => void>()
export let theme: Theme = DEFAULT_THEME

export function isTheme(value: unknown): value is Theme {
  return typeof value === 'string' && (THEMES as readonly string[]).includes(value)
}

export function setTheme(next: Theme): void {
  theme = next
  if (typeof document !== 'undefined') {
    document.documentElement.dataset.theme = next
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', THEME_COLOR[next])
  }
  listeners.forEach((listener) => listener(next))
}

/** The saved theme, or the default. Called once before the first render. */
export function initTheme(): void {
  const saved = savedTheme.get()
  setTheme(isTheme(saved) ? saved : DEFAULT_THEME)
}

/** Switches and remembers: the theme switch and the projector's T key use this. */
export function chooseTheme(next: Theme): void {
  savedTheme.set(next)
  setTheme(next)
}

export function nextTheme(current: Theme): Theme {
  return THEMES[(THEMES.indexOf(current) + 1) % THEMES.length]!
}

export function onThemeChange(listener: (theme: Theme) => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}
