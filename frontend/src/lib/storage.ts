// localStorage with a prefix and safe fallbacks (private mode can throw).

const PREFIX = 'quiz-night:'

function read<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(PREFIX + key)
    return raw ? (JSON.parse(raw) as T) : null
  } catch {
    return null
  }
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
  get: () => read<string>('lang'),
  set: (value: string) => write('lang', value),
}

// ---------- host ----------

/** The host token used to live here; it is an httpOnly cookie now (S-08). Removes the old copy. */
export function forgetLegacyHostToken(): void {
  remove('host-token')
}

/** Screen tokens are shown by the API only once, so the host's browser keeps them. */
export const screenTokens = {
  get: (gameId: number) => read<string>(`screen-token:${gameId}`),
  set: (gameId: number, token: string) => write(`screen-token:${gameId}`, token),
}

// ---------- screen ----------

/** The room display remembers its format (Projector / TV / Hall) between games. */
export const screenFormat = {
  get: () => read<string>('screen-format'),
  set: (format: string) => write('screen-format', format),
}

/** 'off' when the screen's sounds are muted. */
export const screenSound = {
  get: () => read<string>('screen-sound'),
  set: (value: 'on' | 'off') => write('screen-sound', value),
}

// ---------- team ----------

export interface TeamSession {
  token: string
  teamId: number
  name: string
}

/** One team session per game code: reconnects after closing the browser. */
export const teamSessions = {
  get: (code: string) => read<TeamSession>(`team:${code.toUpperCase()}`),
  set: (code: string, session: TeamSession) => write(`team:${code.toUpperCase()}`, session),
  clear: (code: string) => remove(`team:${code.toUpperCase()}`),
}
