/**
 * Helpers for the e2e tests: a fresh host + quiz + game through the REST API, and browser
 * contexts for the three roles (host on a laptop, teams on phones, the room screen).
 */
import { devices, expect, type Browser, type BrowserContext, type Page } from '@playwright/test'

export const API = process.env.E2E_API ?? 'http://localhost:8000'

export interface QuestionSpec {
  text: string
  correct_answer: string
  answer_time_sec?: number
}

export interface GameSetup {
  hostEmail: string
  hostPassword: string
  hostToken: string
  gameId: number
  code: string
  screenToken: string
}

async function api<T>(method: string, path: string, body?: unknown, token?: string): Promise<T> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch(`${API}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`)
  return (await response.json()) as T
}

interface TestHost {
  hostEmail: string
  hostPassword: string
  hostToken: string
}

let testHost: Promise<TestHost> | null = null

/**
 * One host per test run (a unique email each run): the server allows only 10 sign-ins
 * and sign-ups per minute from one IP, and every test registering its own host hits it.
 */
function host(): Promise<TestHost> {
  testHost ??= (async () => {
    const unique = `${Date.now()}-${Math.floor(Math.random() * 1e6)}`
    const hostEmail = `e2e-${unique}@example.com`
    const hostPassword = `e2e-pass-${unique}`
    const { access_token: hostToken } = await api<{ access_token: string }>('POST', '/auth/register', {
      email: hostEmail,
      password: hostPassword,
      display_name: 'E2E host',
    })
    return { hostEmail, hostPassword, hostToken }
  })()
  return testHost
}

/** A quiz with the given questions and a new game of it, in the lobby. */
export async function setUpGame(questions: QuestionSpec[]): Promise<GameSetup> {
  const { hostEmail, hostPassword, hostToken } = await host()
  const unique = `${Date.now()}-${Math.floor(Math.random() * 1e6)}`
  const quiz = await api<{ id: number }>('POST', '/quizzes', { title: `E2E quiz ${unique}` }, hostToken)
  const round = await api<{ id: number }>('POST', `/quizzes/${quiz.id}/rounds`, { title: 'Round one' }, hostToken)
  for (const question of questions) {
    await api('POST', `/rounds/${round.id}/questions`, question, hostToken)
  }
  const game = await api<{ id: number; code: string; screen_token: string }>(
    'POST',
    '/games',
    { quiz_id: quiz.id },
    hostToken,
  )
  return { hostEmail, hostPassword, hostToken, gameId: game.id, code: game.code, screenToken: game.screen_token }
}

/** A browser context in English (the language the selectors below use). */
async function context(browser: Browser, options: Parameters<Browser['newContext']>[0]): Promise<BrowserContext> {
  const ctx = await browser.newContext(options)
  await ctx.addInitScript(() => localStorage.setItem('quiz-night:lang', JSON.stringify('en')))
  return ctx
}

export const hostContext = (browser: Browser) => context(browser, { viewport: { width: 1280, height: 900 } })
export const phoneContext = (browser: Browser) => context(browser, { ...devices['Pixel 7'] })
export const screenContext = (browser: Browser) => context(browser, { viewport: { width: 1280, height: 720 } })

/** The host's game page, signed in by storing the token (the sign-in form has its own test). */
export async function openHost(ctx: BrowserContext, setup: GameSetup): Promise<Page> {
  await ctx.addInitScript(
    ([token, gameId, screenToken]) => {
      localStorage.setItem('quiz-night:host-token', JSON.stringify(token))
      localStorage.setItem(`quiz-night:screen-token:${gameId}`, JSON.stringify(screenToken))
    },
    [setup.hostToken, setup.gameId, setup.screenToken] as const,
  )
  const page = await ctx.newPage()
  await page.goto(`/host/games/${setup.gameId}`)
  await expect(page.getByText(setup.code).first()).toBeVisible()
  return page
}

/** A team joins on its phone through the join form. */
export async function joinTeam(ctx: BrowserContext, code: string, name: string): Promise<Page> {
  const page = await ctx.newPage()
  await page.goto(`/play/${code}`)
  await page.getByLabel('Team name').fill(name)
  await page.getByRole('button', { name: 'Join' }).click()
  await expect(page.getByText("You're in! Waiting for the start…")).toBeVisible()
  return page
}

export async function openScreen(ctx: BrowserContext, setup: GameSetup): Promise<Page> {
  const page = await ctx.newPage()
  await page.goto(`/screen/${setup.code}#t=${encodeURIComponent(setup.screenToken)}&f=projector`)
  await expect(page.getByText(setup.code).first()).toBeVisible()
  return page
}

/** Every WebSocket frame the page receives, as text (to check what the server sends to whom). */
export function recordFrames(page: Page): string[] {
  const frames: string[] = []
  page.on('websocket', (ws) => {
    ws.on('framereceived', ({ payload }) => frames.push(typeof payload === 'string' ? payload : payload.toString()))
  })
  return frames
}

export async function answer(phone: Page, text: string): Promise<void> {
  await phone.getByLabel('Your answer').fill(text)
  await phone.getByRole('button', { name: 'Send' }).click()
  await expect(phone.getByText('Answer received ✓')).toBeVisible()
}

/** Review: accept the groups whose answer is in `accepted`, reject the others. */
export async function judge(host: Page, accepted: string[], rejected: string[]): Promise<void> {
  for (const text of accepted) await host.getByRole('button', { name: `Accept: “${text}”`, exact: true }).click()
  for (const text of rejected) await host.getByRole('button', { name: `Reject: “${text}”`, exact: true }).click()
  await expect(host.getByText('All groups reviewed')).toBeVisible()
}
