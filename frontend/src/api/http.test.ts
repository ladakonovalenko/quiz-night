import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { API_URL } from '../lib/config'
import { z } from 'zod'

import { ApiError, onSessionExpired, request, requestFile } from './http'

const fetchMock = vi.fn<typeof fetch>()

/** The n-th fetch call as { url, init }; fails clearly if there was none. */
function fetchCall(n = 0): { url: unknown; init: RequestInit | undefined } {
  const call = fetchMock.mock.calls[n]
  if (!call) throw new Error(`fetch call #${n} was not made`)
  return { url: call[0], init: call[1] }
}

function respond(status: number, body?: unknown) {
  const text = body === undefined ? '' : typeof body === 'string' ? body : JSON.stringify(body)
  fetchMock.mockResolvedValueOnce(new Response(status === 204 ? null : text, { status }))
}

async function errorOf(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.catch((e: unknown) => e)
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

function setCookie(value: string) {
  vi.stubGlobal('document', { cookie: value })
}

describe('request', () => {
  it('sends JSON with the cookies and the CSRF echo, and returns the parsed body', async () => {
    setCookie('qn_csrf=abc123; quiz-other=1')
    respond(201, { id: 5 })

    const data = await request('POST', '/quizzes', { body: { title: 'Вечір' }, schema: z.object({ id: z.number() }) })

    expect(data).toEqual({ id: 5 })
    const { url, init } = fetchCall()
    expect(url).toBe(`${API_URL}/quizzes`)
    expect(init?.method).toBe('POST')
    expect(init?.credentials).toBe('include')
    expect(init?.headers).toEqual({ 'Content-Type': 'application/json', 'X-CSRF-Token': 'abc123' })
    expect(init?.body).toBe('{"title":"Вечір"}')
  })

  it('a GET sends no body, no Content-Type and no CSRF header', async () => {
    setCookie('qn_csrf=abc123')
    respond(200, [])
    await request('GET', '/quizzes')
    const { init } = fetchCall()
    expect(init?.headers).toEqual({})
    expect(init?.body).toBeUndefined()
  })

  it('returns undefined for 204 No Content', async () => {
    respond(204)
    expect(await request('DELETE', '/questions/1')).toBeUndefined()
  })
})

describe('silent refresh (S-07)', () => {
  it('an expired access cookie: refreshes once and repeats the request', async () => {
    setCookie('qn_csrf=c1')
    respond(401, { error: { code: 'invalid_token', message: 'expired' } })
    respond(200, { host: { id: 1 } }) // POST /auth/refresh
    respond(200, [{ id: 7 }])

    const data = await request('GET', '/quizzes', { schema: z.array(z.object({ id: z.number() })) })

    expect(data).toEqual([{ id: 7 }])
    expect(fetchCall(1).url).toBe(`${API_URL}/auth/refresh`)
    expect(fetchCall(1).init?.method).toBe('POST')
    expect(fetchCall(2).url).toBe(`${API_URL}/quizzes`)
  })

  it('two requests failing together share one refresh', async () => {
    respond(401, { error: { code: 'invalid_token', message: '' } })
    respond(401, { error: { code: 'invalid_token', message: '' } })
    respond(200, { host: { id: 1 } })
    respond(200, 'a')
    respond(200, 'b')

    await Promise.all([request('GET', '/a'), request('GET', '/b')])

    const refreshes = fetchMock.mock.calls.filter((call) => String(call[0]).endsWith('/auth/refresh'))
    expect(refreshes).toHaveLength(1)
  })

  it('when the refresh fails too, the session is over: the error reaches the caller', async () => {
    const expired = vi.fn()
    const stop = onSessionExpired(expired)
    respond(401, { error: { code: 'invalid_token', message: '' } })
    respond(401, { error: { code: 'invalid_token', message: '' } })

    const error = await errorOf(request('GET', '/quizzes'))

    expect(error.status).toBe(401)
    expect(expired).toHaveBeenCalledTimes(1)
    stop()
  })

  it('who-am-I (/auth/me) is refreshed too: after 15 minutes the host stays signed in', async () => {
    respond(401, { error: { code: 'invalid_token', message: '' } })
    respond(200, { host: { id: 1 } })
    respond(200, { id: 1, email: 'a@b.c' })

    const me = await request('GET', '/auth/me', { schema: z.object({ id: z.number(), email: z.string() }) })
    expect(me).toEqual({ id: 1, email: 'a@b.c' })
    expect(fetchCall(1).url).toBe(`${API_URL}/auth/refresh`)
  })

  it('auth endpoints themselves are never retried', async () => {
    respond(401, { error: { code: 'invalid_credentials', message: '' } })
    await errorOf(request('POST', '/auth/login', { body: {} }))
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe('errors', () => {
  it('reads our own error format', async () => {
    respond(409, { error: { code: 'name_taken', message: 'Team name is taken' } })
    const error = await errorOf(request('POST', '/join/ABC234', { body: { name: 'Котики' } }))
    expect([error.status, error.code, error.message]).toEqual([409, 'name_taken', 'Team name is taken'])
  })

  it('reads validation errors (422) in the same format', async () => {
    respond(422, {
      error: {
        code: 'validation_error',
        message: 'email: value is not a valid email address',
        fields: [{ field: 'email', message: 'value is not a valid email address' }],
      },
    })
    const error = await errorOf(request('POST', '/auth/register', { body: {} }))
    expect([error.status, error.code, error.message]).toEqual([
      422,
      'validation_error',
      'email: value is not a valid email address',
    ])
  })

  it('survives a body that is not JSON (e.g. a proxy error page)', async () => {
    respond(502, '<html>Bad Gateway</html>')
    const error = await errorOf(request('GET', '/health'))
    expect([error.status, error.code]).toEqual([502, 'http_error'])
  })

  it('reports a network failure as status 0', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    const error = await errorOf(request('GET', '/health'))
    expect([error.status, error.code]).toEqual([0, 'network_error'])
  })
})

describe('requestFile', () => {
  it('downloads with the cookies and returns the body as a Blob', async () => {
    respond(200, 'place,team\n1,Cats\n')
    const blob = await requestFile('/games/3/report.csv')
    expect(await blob.text()).toBe('place,team\n1,Cats\n')
    const { url, init } = fetchCall()
    expect(url).toBe(`${API_URL}/games/3/report.csv`)
    expect(init?.credentials).toBe('include')
  })

  it('turns an error response into ApiError', async () => {
    respond(409, { error: { code: 'game_not_finished', message: 'Not yet' } })
    const error = await errorOf(requestFile('/games/3/report.csv'))
    expect([error.status, error.code]).toEqual([409, 'game_not_finished'])
  })

  it('reports a network failure', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('offline'))
    expect((await errorOf(requestFile('/x'))).code).toBe('network_error')
  })
})

describe('field codes (S-10)', () => {
  it('detailCode prefers the code of a field', async () => {
    respond(422, {
      error: {
        code: 'validation_error',
        message: 'password: too common',
        fields: [{ field: 'password', message: 'too common', code: 'password_too_common' }],
      },
    })
    const error = await errorOf(request('POST', '/auth/register', { body: {} }))
    expect(error.detailCode).toBe('password_too_common')
    expect(error.fields[0]?.field).toBe('password')
  })
})

describe('responses are checked at the edge (U-03)', () => {
  const Thing = z.object({ id: z.number(), name: z.string() })

  it('a matching body is returned, typed', async () => {
    respond(200, { id: 1, name: 'Квіз', extra: true })
    const thing = await request('GET', '/things/1', { schema: Thing })
    expect(thing).toEqual({ id: 1, name: 'Квіз' }) // unknown fields dropped
  })

  it('a body that does not match is a clear error, and is logged', async () => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    respond(200, { id: '1' })

    const error = await errorOf(request('GET', '/things/1', { schema: Thing }))

    expect([error.status, error.code]).toEqual([200, 'invalid_response'])
    expect(error.message).toContain('id')
    expect(log).toHaveBeenCalledWith(expect.stringContaining('GET /things/1'), expect.anything())
    log.mockRestore()
  })
})
