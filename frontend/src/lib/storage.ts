// localStorage with a prefix and safe fallbacks (private mode can throw).
// U-03: what comes back is checked against a schema. Storage outlives app versions and can
// be edited by hand: a value that does not match is removed and reported, never used.
import { z } from 'zod'

const PREFIX = 'quiz-night:'

function read<S extends z.ZodType>(key: string, schema: S): z.infer<S> | null {
  let raw: string | null
  try {
    raw = localStorage.getItem(PREFIX + key)
  } catch {
    return null // storage blocked (private mode)
  }
  if (!raw) return null
  let data: unknown
  try {
    data = JSON.parse(raw)
  } catch {
    data = undefined
  }
  const parsed = schema.safeParse(data)
  if (parsed.success) return parsed.data
  console.warn(`Stored "${key}" is not what this app version expects: removed`)
  remove(key)
  return null
}

function write(key: string, value: unknown): void {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(value))
  } catch {
    // Storage full or blocked: the app still works, just without memory.
  }
}

function remove(key: string): void {
  try {
    localStorage.removeItem(PREFIX + key)
  } catch {
    // ignore
  }
}

// ---------- everyone ----------

/** Interface language chosen with the UK / EN switch. */
export const savedLang = {
  get: () => read('lang', z.enum(['uk', 'en'])),
  set: (value: string) => write('lang', value),
}

/** Colour theme chosen with the theme switch (lib/theme.ts). */
export const savedTheme = {
  get: () => read('theme', z.enum(['savanna', 'sand', 'club'])),
  set: (value: string) => write('theme', value),
}

// ---------- host ----------

/** The host token used to live here; it is an httpOnly cookie now (S-08). Removes the old copy. */
export function forgetLegacyHostToken(): void {
  remove('host-token')
}

/** Screen tokens are shown by the API only once, so the host's browser keeps them. */
export const screenTokens = {
  get: (gameId: number) => read(`screen-token:${gameId}`, z.string().min(1)),
  set: (gameId: number, token: string) => write(`screen-token:${gameId}`, token),
}

// ---------- screen ----------

/** The room display remembers its format (Projector / TV / Hall) between games. */
export const screenFormat = {
  get: () => read('screen-format', z.string().max(32)),
  set: (format: string) => write('screen-format', format),
}

/** 'off' when the screen's sounds are muted. */
export const screenSound = {
  get: () => read('screen-sound', z.enum(['on', 'off'])),
  set: (value: 'on' | 'off') => write('screen-sound', value),
}

// ---------- team ----------

const TeamSession = z.object({ token: z.string().min(1), teamId: z.number(), name: z.string() })
export type TeamSession = z.infer<typeof TeamSession>

/** One team session per game code: reconnects after closing the browser. */
export const teamSessions = {
  get: (code: string) => read(`team:${code.toUpperCase()}`, TeamSession),
  set: (code: string, session: TeamSession) => write(`team:${code.toUpperCase()}`, session),
  clear: (code: string) => remove(`team:${code.toUpperCase()}`),
}
