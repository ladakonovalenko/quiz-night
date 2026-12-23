// @vitest-environment jsdom
import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { t } from '../i18n'
import { OfflineBanner } from './OfflineBanner'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

function setOnline(value: boolean) {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(value)
}

describe('OfflineBanner (PWA: the app opens offline and says so)', () => {
  it('says nothing while online', () => {
    setOnline(true)
    render(<OfflineBanner />)
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('opened without a network: says there is no connection', () => {
    setOnline(false)
    render(<OfflineBanner />)
    expect(screen.getByRole('status').textContent).toBe(t.common.offline)
  })

  it('follows the browser going offline and back', () => {
    setOnline(true)
    render(<OfflineBanner />)
    act(() => void window.dispatchEvent(new Event('offline')))
    expect(screen.getByRole('status')).toBeTruthy()
    act(() => void window.dispatchEvent(new Event('online')))
    expect(screen.queryByRole('status')).toBeNull()
  })
})
