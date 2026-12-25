// @vitest-environment jsdom
// Sentry in the browser: off (not even downloaded) without the server's <meta>; with it,
// no token, ticket, cookie or header leaves the page.
import type { Breadcrumb, ErrorEvent } from '@sentry/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const sentry = vi.hoisted(() => ({
  init: vi.fn(),
  captureException: vi.fn(),
  reactErrorHandler: vi.fn(() => vi.fn()),
}))
vi.mock('@sentry/react', () => sentry)

import { initSentry, readSentryConfig, reportError, scrubBreadcrumb, scrubEvent, scrubUrl } from './sentry'

function setMeta(content: string | null) {
  document.head.querySelector('meta[name="quiz-sentry"]')?.remove()
  if (content === null) return
  const meta = document.createElement('meta')
  meta.name = 'quiz-sentry'
  meta.content = content
  document.head.append(meta)
}

const CONFIG = { dsn: 'https://pub@o42.ingest.sentry.io/7', release: 'quiz-night@0aa55fc', environment: 'prod' }

beforeEach(() => vi.clearAllMocks())
afterEach(() => setMeta(null))

describe('switching on', () => {
  it('without the meta tag Sentry is not even loaded', async () => {
    setMeta(null)
    expect(await initSentry()).toBe(false)
    expect(sentry.init).not.toHaveBeenCalled()
    reportError(new Error('x'))
    expect(sentry.captureException).not.toHaveBeenCalled()
  })

  it('a broken meta tag is ignored', async () => {
    setMeta('{not json')
    expect(readSentryConfig()).toBeNull()
    setMeta(JSON.stringify({ dsn: 'http://plain@host/1', release: 'r', environment: 'e' }))
    expect(readSentryConfig()).toBeNull() // https only
  })

  it('with the meta tag it starts with the server’s release and environment', async () => {
    setMeta(JSON.stringify(CONFIG))
    expect(await initSentry()).toBe(true)
    const options = sentry.init.mock.calls[0]![0]
    expect(options).toMatchObject({ dsn: CONFIG.dsn, release: CONFIG.release, environment: 'prod' })
    expect(options.sendDefaultPii).toBe(false)
    expect(options.tracesSampleRate).toBe(0)
    expect(options.beforeSend).toBe(scrubEvent)
    expect(options.beforeBreadcrumb).toBe(scrubBreadcrumb)
    reportError(new Error('render failed'))
    expect(sentry.captureException).toHaveBeenCalledTimes(1)
  })
})

describe('scrubbing', () => {
  it.each([
    ['https://q.example/ws/games/K7?ticket=abc123', 'https://q.example/ws/games/K7?ticket=***'],
    ['wss://q.example/ws/games/K7?team_token=SECRET&x=1', 'wss://q.example/ws/games/K7?team_token=***&x=1'],
    ['https://q.example/ws/games/K7?screen_token=s', 'https://q.example/ws/games/K7?screen_token=***'],
    ['https://q.example/screen/K7#t=SCREEN-SECRET&f=projector', 'https://q.example/screen/K7#***'],
    ['https://q.example/host/games/5', 'https://q.example/host/games/5'],
  ])('%s', (url, expected) => {
    expect(scrubUrl(url)).toBe(expected)
  })

  it('removes cookies, headers, user and masks URLs and messages', () => {
    const event = {
      request: {
        url: 'https://q.example/screen/K7#t=SCREEN-SECRET',
        cookies: { qn_csrf: 'csrf' },
        headers: { 'X-CSRF-Token': 'csrf', 'User-Agent': 'ua' },
        query_string: 'ticket=abc',
      },
      user: { ip_address: '1.2.3.4' },
      message: 'socket wss://q/ws/games/K7?team_token=SECRET closed',
      exception: { values: [{ type: 'Error', value: 'failed ?ticket=abc' }] },
      breadcrumbs: [{ category: 'navigation', data: { from: '/screen/K7#t=SECRET', to: '/' } }],
    } as unknown as ErrorEvent
    const out = JSON.stringify(scrubEvent(event, {}))
    expect(out).not.toMatch(/SECRET|csrf|abc|1\.2\.3\.4/)
    expect(out).toContain('"User-Agent":"ua"')
  })

  it('masks fetch and navigation breadcrumbs', () => {
    const crumb: Breadcrumb = {
      category: 'fetch',
      data: { url: '/api/auth/ws-ticket?ticket=abc', method: 'POST' },
      message: 'GET /play/K7?team_token=SECRET',
    }
    expect(JSON.stringify(scrubBreadcrumb(crumb))).not.toMatch(/SECRET|abc/)
  })
})
