// @vitest-environment jsdom
// A sleeping server (Render free plan) answers only after ~1 minute (audit A-06).
import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { t } from '../i18n/uk'
import { ApiStatus, WAKE_GIVE_UP_MS, WAKE_RETRY_MS } from './ApiStatus'

const healthy = () => Promise.resolve(new Response(JSON.stringify({ status: 'ok', version: '0.1.0' }), { status: 200 }))
const down = () => Promise.reject(new TypeError('Failed to fetch'))

async function flush() {
  await act(async () => {
    await Promise.resolve()
    await Promise.resolve()
    await Promise.resolve()
  })
}

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('ApiStatus', () => {
  it('shows "waking up" and keeps trying until the server answers', async () => {
    const fetchMock = vi.fn().mockImplementationOnce(down).mockImplementationOnce(down).mockImplementation(healthy)
    vi.stubGlobal('fetch', fetchMock)
    render(<ApiStatus />)
    await flush()
    expect(screen.getByRole('status').textContent).toBe(t.apiStatus.waking)

    await act(async () => vi.advanceTimersByTime(WAKE_RETRY_MS))
    await flush()
    await act(async () => vi.advanceTimersByTime(WAKE_RETRY_MS))
    await flush()

    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(screen.getByRole('status').textContent).toBe(t.apiStatus.ok('0.1.0'))
  })

  it('gives up after about two minutes', async () => {
    vi.stubGlobal('fetch', vi.fn().mockImplementation(down))
    render(<ApiStatus />)
    for (let elapsed = 0; elapsed <= WAKE_GIVE_UP_MS; elapsed += WAKE_RETRY_MS) {
      await flush()
      await act(async () => vi.advanceTimersByTime(WAKE_RETRY_MS))
    }
    await flush()
    expect(screen.getByRole('status').textContent).toBe(t.apiStatus.error)
  })

  it('treats a loading page that is not {"status":"ok"} as not ready yet', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ status: 'starting', version: '0.1.0' }), { status: 200 })),
    )
    render(<ApiStatus />)
    await flush()
    expect(screen.getByRole('status').textContent).toBe(t.apiStatus.waking)
  })

  it('on the home page, a waking server gets an explanation card that goes away once it answers', async () => {
    vi.stubGlobal('fetch', vi.fn().mockImplementationOnce(down).mockImplementation(healthy))
    render(<ApiStatus wakingCard />)
    await flush()
    expect(screen.getByText(t.apiStatus.wakingLead)).toBeTruthy()
    await act(async () => vi.advanceTimersByTime(WAKE_RETRY_MS))
    await flush()
    expect(screen.queryByText(t.apiStatus.wakingLead)).toBeNull()
    expect(screen.getByRole('status').textContent).toBe(t.apiStatus.ok('0.1.0'))
  })
})
