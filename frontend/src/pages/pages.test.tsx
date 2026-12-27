// @vitest-environment jsdom
// The landing page and the 404 in the redesign (D-78).
import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { t } from '../i18n/uk'
import { HomePage } from './HomePage'
import { NotFoundPage } from './NotFoundPage'

beforeEach(() => {
  // ApiStatus pings /health; keep it pending (the page must not depend on it).
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {})))
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('HomePage', () => {
  it('sends the person running the game to /host and teams to /play, in neutral words', () => {
    render(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    )
    expect(screen.getByRole('link', { name: t.home.hostLink }).getAttribute('href')).toBe('/host')
    expect(screen.getByRole('link', { name: t.home.playLink }).getAttribute('href')).toBe('/play')
    expect(t.home.hostLink).toBe('Веду гру')
  })

  it('explains how a quiz night works in three steps', () => {
    render(
      <MemoryRouter>
        <HomePage />
      </MemoryRouter>,
    )
    expect(screen.getByRole('heading', { level: 2 }).textContent).toBe(`${t.home.howTitle} ${t.home.howAccent}`)
    for (const step of t.home.steps) expect(screen.getByRole('heading', { name: step.title })).toBeTruthy()
    expect(screen.getByRole('group', { name: t.common.themeLabel })).toBeTruthy()
  })
})

describe('NotFoundPage', () => {
  it('says the page is not found and leads home', () => {
    render(
      <MemoryRouter>
        <NotFoundPage />
      </MemoryRouter>,
    )
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(t.notFound.title)
    expect(screen.getByRole('link', { name: t.notFound.backHome }).getAttribute('href')).toBe('/')
    expect(screen.getByText(t.notFound.joke)).toBeTruthy()
  })
})
