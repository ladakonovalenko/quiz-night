import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { API_URL } from '../lib/config'
import { ApiError, request, requestFile } from './http'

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

describe('request', () => {
  it('sends JSON with the token and returns the parsed body', async () => {
    respond(201, { id: 5 })

    const data = await request<{ id: number }>('POST', '/quizzes', { body: { title: 'Вечір' }, token: 'jwt' })

    expect(data).toEqual({ id: 5 })
    const { url, init } = fetchCall()
    expect(url).toBe(`${API_URL}/quizzes`)
    expect(init?.method).toBe('POST')
    expect(init?.headers).toEqual({ 'Content-Type': 'application/json', Authorization: 'Bearer jwt' })
    expect(init?.body).toBe('{"title":"Вечір"}')
  })

  it('sends no body and no Content-Type for a GET without a token', async () => {
    respond(200, [])
    await request('GET', '/quizzes')
    const { init } = fetchCall()
    expect(init?.headers).toEqual({})
    expect(init?.body).toBeUndefined()
  })

  it('returns undefined for 204 No Content', async () => {
    respond(204)
    expect(await request('DELETE', '/questions/1', { token: 'jwt' })).toBeUndefined()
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
  it('downloads with the token and returns the body as a Blob', async () => {
    respond(200, 'place,team\n1,Cats\n')
    const blob = await requestFile('/games/3/report.csv', 'tkn')
    expect(await blob.text()).toBe('place,team\n1,Cats\n')
    const { url, init } = fetchCall()
    expect(url).toBe(`${API_URL}/games/3/report.csv`)
    expect(init?.headers).toEqual({ Authorization: 'Bearer tkn' })
  })

  it('turns an error response into ApiError', async () => {
    respond(409, { error: { code: 'game_not_finished', message: 'Not yet' } })
    const error = await errorOf(requestFile('/games/3/report.csv', 'tkn'))
    expect([error.status, error.code]).toEqual([409, 'game_not_finished'])
  })

  it('reports a network failure', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('offline'))
    expect((await errorOf(requestFile('/x', 't'))).code).toBe('network_error')
  })
})
