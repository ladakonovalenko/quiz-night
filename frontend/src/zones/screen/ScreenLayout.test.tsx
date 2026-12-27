// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { t } from '../../i18n/uk'
import { savedTheme, screenFormat } from '../../lib/storage'
import { setTheme } from '../../lib/theme'
import { ScreenLayout } from './ScreenLayout'

function renderLayout() {
  const router = createMemoryRouter([{ path: '/', element: <ScreenLayout />, children: [{ index: true, element: <p>picture</p> }] }])
  render(<RouterProvider router={router} />)
  return () => document.querySelector('[data-format]')!
}

beforeEach(() => {
  localStorage.clear()
  window.location.hash = ''
})
afterEach(() => {
  cleanup()
  setTheme('savanna')
})

describe('ScreenLayout', () => {
  it('T cycles the colour theme of the room screen and remembers it', () => {
    renderLayout()
    fireEvent.keyDown(window, { code: 'KeyT' })
    expect(document.documentElement.dataset.theme).toBe('sand')
    fireEvent.keyDown(window, { code: 'KeyT' })
    expect(document.documentElement.dataset.theme).toBe('club')
    expect(savedTheme.get()).toBe('club')
  })

  it('starts as a projector and switches format with F, remembering the choice', () => {
    const frame = renderLayout()
    expect(frame().getAttribute('data-format')).toBe('projector')
    fireEvent.keyDown(window, { code: 'KeyF' })
    expect(frame().getAttribute('data-format')).toBe('tv')
    expect(screen.getByRole('status').textContent).toBe(t.screen.format(t.screen.formats.tv))
    expect(screenFormat.get()).toBe('tv')
  })

  it('takes the format from the host link and scales text with --s', () => {
    window.location.hash = '#t=tok&f=hall'
    const frame = renderLayout()
    expect(frame().getAttribute('data-format')).toBe('hall')
    expect((frame() as HTMLElement).style.getPropertyValue('--s')).toBe('1.2')
  })

  it('ignores F with modifiers (Ctrl+F is the browser search)', () => {
    const frame = renderLayout()
    fireEvent.keyDown(window, { code: 'KeyF', ctrlKey: true })
    expect(frame().getAttribute('data-format')).toBe('projector')
  })
})
