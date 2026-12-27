// @vitest-environment jsdom
// The host's dashboard, sign-in / sign-up and layout with a mocked API (U-04).
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { AuthContext, type AuthValue } from '../../auth/context'
import { t } from '../../i18n'
import { AuthPage } from './AuthPage'
import { HostHomePage } from './HostHomePage'
import { HostLayout } from './HostLayout'

const api = vi.hoisted(() => ({
  listQuizzes: vi.fn(),
  listGames: vi.fn(),
  createQuiz: vi.fn(),
  createGame: vi.fn(),
  login: vi.fn(),
  register: vi.fn(),
}))
vi.mock('../../api/endpoints', () => api)

const HOST = { id: 1, email: 'lada@example.com', display_name: 'Лада', created_at: '2026-12-23T10:00:00Z' }

function renderAt(path: string, auth: Partial<AuthValue> = {}) {
  const value: AuthValue = { host: HOST, checking: false, signIn: vi.fn(), signOut: vi.fn(async () => {}), ...auth }
  render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/host" element={<HostLayout />}>
            <Route index element={<HostHomePage />} />
            <Route path="login" element={<AuthPage mode="login" />} />
            <Route path="register" element={<AuthPage mode="register" />} />
            <Route path="quizzes/:id" element={<p>quiz editor</p>} />
            <Route path="games/:id" element={<p>game page</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  return value
}

const QUIZ = {
  id: 3,
  title: 'Ерудит-вечір',
  description: null,
  round_count: 2,
  question_count: 10,
  created_at: '2026-12-23T10:00:00Z',
  updated_at: '2026-12-23T10:00:00Z',
}

beforeEach(() => {
  localStorage.clear()
  api.listQuizzes.mockResolvedValue([QUIZ, { ...QUIZ, id: 4, title: 'Порожній', question_count: 0 }])
  api.listGames.mockResolvedValue([
    { id: 9, quiz_id: 3, code: 'K7MP4Q', status: 'finished', venue_name: null, created_at: '2026-12-23T10:00:00Z', started_at: null, finished_at: null },
  ])
})
afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

describe('HostHomePage', () => {
  it('lists quizzes and games; a quiz without questions cannot start', async () => {
    renderAt('/host')
    // Twice: in the list and on the card of the quiz that is ready to play.
    expect(await screen.findAllByText('Ерудит-вечір')).toHaveLength(2)
    expect(screen.getByText('K7MP4Q')).toBeTruthy()
    const starts = screen.getAllByRole('button', { name: t.host.startGame }) as HTMLButtonElement[]
    expect(starts.map((b) => b.disabled)).toEqual([false, true])
  })

  it('creates a quiz and opens its editor', async () => {
    api.createQuiz.mockResolvedValue({ id: 42 })
    renderAt('/host')
    fireEvent.change(await screen.findByLabelText(t.host.quizTitle), { target: { value: 'Новий' } })
    fireEvent.click(screen.getByRole('button', { name: t.host.newQuiz }))
    expect(await screen.findByText('quiz editor')).toBeTruthy()
    expect(api.createQuiz).toHaveBeenCalledWith({ title: 'Новий' })
  })

  it('starts a game, keeps its screen token and opens the lobby', async () => {
    api.createGame.mockResolvedValue({ id: 9, screen_token: 'scr' })
    renderAt('/host')
    fireEvent.click((await screen.findAllByRole('button', { name: t.host.startGame }))[0]!)
    expect(await screen.findByText('game page')).toBeTruthy()
    expect(localStorage.getItem('quiz-night:screen-token:9')).toBe('"scr"')
  })

  it('the big button starts the first quiz that has questions', async () => {
    api.createGame.mockResolvedValue({ id: 9, screen_token: 'scr' })
    renderAt('/host')
    fireEvent.click(await screen.findByRole('button', { name: t.host.playDemo }))
    expect(await screen.findByText('game page')).toBeTruthy()
    expect(api.createGame).toHaveBeenCalledWith(3, null)
  })

  it('no ready quiz, no big button; a draft says what it needs', async () => {
    api.listQuizzes.mockResolvedValue([{ ...QUIZ, id: 4, title: 'Порожній', question_count: 0 }])
    renderAt('/host')
    expect(await screen.findByText(t.host.draftHint)).toBeTruthy()
    expect(screen.queryByRole('button', { name: t.host.playDemo })).toBeNull()
  })

  it('shows an API error', async () => {
    const { ApiError } = await import('../../api/http')
    api.listQuizzes.mockRejectedValue(new ApiError(503, 'service_unavailable', 'down'))
    renderAt('/host')
    expect(await screen.findByText(t.errors.service_unavailable as string)).toBeTruthy()
  })

  it('no quizzes and no games yet', async () => {
    api.listQuizzes.mockResolvedValue([])
    api.listGames.mockResolvedValue([])
    renderAt('/host')
    expect(await screen.findByText(t.host.noQuizzes)).toBeTruthy()
    expect(screen.getByText(t.host.noGames)).toBeTruthy()
    expect(screen.getByText(t.host.historyHint)).toBeTruthy()
  })
})

describe('AuthPage', () => {
  it('signs in and goes on', async () => {
    api.login.mockResolvedValue({ host: HOST })
    const auth = renderAt('/host/login', { host: null })
    fireEvent.change(screen.getByLabelText(t.auth.email), { target: { value: 'lada@example.com' } })
    fireEvent.change(screen.getByLabelText(t.auth.password), { target: { value: 'secret-pass' } })
    fireEvent.click(screen.getByRole('button', { name: t.auth.login }))
    await waitFor(() => expect(auth.signIn).toHaveBeenCalledWith({ host: HOST }))
  })

  it('a weak password shows the field’s own message (S-10)', async () => {
    const { ApiError } = await import('../../api/http')
    api.register.mockRejectedValue(
      new ApiError(422, 'validation_error', 'password: too common', [
        { field: 'password', message: 'too common', code: 'password_too_common' },
      ]),
    )
    renderAt('/host/register', { host: null })
    fireEvent.change(screen.getByLabelText(t.auth.email), { target: { value: 'a@b.co' } })
    fireEvent.change(screen.getByLabelText(t.auth.password), { target: { value: 'password' } })
    fireEvent.change(screen.getByLabelText(t.auth.displayName), { target: { value: 'A' } })
    fireEvent.click(screen.getByRole('button', { name: t.auth.register }))
    expect(await screen.findByText(t.errors.password_too_common as string)).toBeTruthy()
  })

  it('a signed-in host does not see the form', () => {
    renderAt('/host/login')
    expect(screen.queryByLabelText(t.auth.password)).toBeNull()
  })
})

describe('HostLayout', () => {
  it('shows the host and signs out', async () => {
    const auth = renderAt('/host')
    expect(screen.getByText('Лада')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: t.auth.logout }))
    expect(auth.signOut).toHaveBeenCalled()
  })
})
