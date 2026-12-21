// @vitest-environment jsdom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useCountdown } from './useCountdown'

const START = 1_700_000_000_000

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(START)
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('useCountdown', () => {
  it('counts down from the server deadline', () => {
    const { result } = renderHook(() => useCountdown(START + 30_000, () => 0))
    expect(result.current).toBe(30_000)

    act(() => vi.advanceTimersByTime(1_000))
    expect(result.current).toBe(29_000)
  })

  it('applies the clock offset, so every device shows the same time', () => {
    // This phone's clock is 2 s behind the server: offset = +2000.
    const { result } = renderHook(() => useCountdown(START + 30_000, () => 2_000))
    expect(result.current).toBe(28_000)
  })

  it('stops at zero instead of going negative', () => {
    const { result } = renderHook(() => useCountdown(START + 500, () => 0))
    act(() => vi.advanceTimersByTime(2_000))
    expect(result.current).toBe(0)
  })

  it('does not tick without a deadline', () => {
    const { result } = renderHook(() => useCountdown(null, () => 0))
    expect(result.current).toBe(0)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('stops its interval on unmount and on a new deadline', () => {
    const { rerender, unmount } = renderHook(({ endsAt }) => useCountdown(endsAt, () => 0), {
      initialProps: { endsAt: START + 10_000 as number | null },
    })
    expect(vi.getTimerCount()).toBe(1)

    rerender({ endsAt: START + 20_000 })
    expect(vi.getTimerCount()).toBe(1) // the old interval was replaced, not added to

    rerender({ endsAt: null })
    expect(vi.getTimerCount()).toBe(0)

    rerender({ endsAt: START + 5_000 })
    unmount()
    expect(vi.getTimerCount()).toBe(0)
  })
})
