// @vitest-environment jsdom
// The host's game page with a fake game and a mocked API (U-04): what the host sees in
// every phase and which command each button sends.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { AuthContext } from '../../auth/context'
import { t } from '../../i18n'
import { fake, fakeGameProviderModule, QUESTION, setView, STANDINGS } from '../../test/fakeGame'
import { HostGamePage } from './HostGamePage'

vi.mock('../../game/GameProvider', () => fakeGameProviderModule())

const api = vi.hoisted(() => ({
  getGame: vi.fn(),
  getQuiz: vi.fn(),
  wsTicket: vi.fn(),
  rotateScreenToken: vi.fn(),
  downloadReport: vi.fn(),
}))
vi.mock('../../api/endpoints', () => api)

const GAME = {
  id: 9,
  quiz_id: 3,
  code: 'K7MP4Q',
  status: 'lobby',
  venue_name: null,
  created_at: '2026-12-23T10:00:00Z',
  started_at: null,
  finished_at: null,
}
const QUIZ = {
  id: 3,
  rounds: [
    {
      id: 1,
      questions: [{ id: 11, correct_answer: 'Іван Франко', accepted_variants: ['Франко'], text: QUESTION.text }],
    },
  ],
}

const signOut = vi.fn(async () => {})

async function open() {
  render(
    <AuthContext.Provider value={{ host: null, checking: false, signIn: () => {}, signOut }}>
      <MemoryRouter initialEntries={['/host/games/9']}>
        <Routes>
          <Route path="/host/games/:gameId" element={<HostGamePage />} />
          <Route path="/host" element={<p>host home</p>} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  await screen.findByText('K7MP4Q', undefined, { timeout: 2000 }).catch(() => undefined)
}

beforeEach(() => {
  localStorage.clear()
  api.getGame.mockResolvedValue(GAME)
  api.getQuiz.mockResolvedValue(QUIZ)
  api.wsTicket.mockResolvedValue({ ticket: 'one-time', expires_in: 30 })
  setView({ code: 'K7MP4Q', quizTitle: 'Ерудит-вечір', teams: [{ id: 1, name: 'Котики' }] })
})
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('HostGamePage', () => {
  it('loads the game and opens the socket with a one-time ticket', async () => {
    await open()
    expect(api.getGame).toHaveBeenCalledWith(9)
    const url = await (fake.url as () => Promise<string>)()
    expect(api.wsTicket).toHaveBeenCalledWith('K7MP4Q')
    expect(url).toMatch(/\/ws\/games\/K7MP4Q\?ticket=one-time$/)
  })

  it('a game that cannot be loaded shows the error', async () => {
    const { ApiError } = await import('../../api/http')
    api.getGame.mockRejectedValue(new ApiError(404, 'game_not_found', 'No game'))
    await open()
    expect(await screen.findByText(t.errors.game_not_found as string)).toBeTruthy()
  })

  it('lobby: code, teams, screen link formats; start needs a team', async () => {
    localStorage.setItem('quiz-night:screen-token:9', JSON.stringify('scr'))
    await open()
    expect(screen.getAllByText('K7MP4Q').length).toBeGreaterThan(0)
    expect(screen.getByText('Котики')).toBeTruthy()
    expect(screen.getByText(/#t=scr&f=projector/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: t.screen.formats.tv }))
    expect(screen.getByText(/#t=scr&f=tv/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: new RegExp(t.game.start) }))
    expect(fake.send).toHaveBeenCalledWith('host:start_game')
  })

  it('lobby without teams: start is disabled; a lost screen link can be renewed', async () => {
    setView({ code: 'K7MP4Q', teams: [] })
    api.rotateScreenToken.mockResolvedValue({ screen_token: 'fresh' })
    await open()
    expect((screen.getByRole('button', { name: new RegExp(t.game.start) }) as HTMLButtonElement).disabled).toBe(true)
    expect(screen.getByText(t.game.screenLinkLost)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: t.game.newScreenLink }))
    expect(await screen.findByText(/#t=fresh/)).toBeTruthy()
    expect(localStorage.getItem('quiz-night:screen-token:9')).toBe('"fresh"')
  })

  it('a question: text, the correct answer for the host only, the count, and close', async () => {
    setView({
      code: 'K7MP4Q',
      phase: 'question_active',
      question: QUESTION,
      timer: { ends_at: Date.now() + 20_000, server_now: Date.now(), remaining_ms: 20_000 },
      answersCount: { submitted: 1, total: 2 },
    })
    await open()
    expect(await screen.findByText('Іван Франко')).toBeTruthy()
    expect(screen.getByText(new RegExp(t.game.acceptedVariants))).toBeTruthy()
    expect(screen.getByText(t.game.answered(1, 2))).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: t.game.closeQuestion }))
    expect(fake.send).toHaveBeenCalledWith('host:close_question')
  })

  it('closed: open the review', async () => {
    setView({ code: 'K7MP4Q', phase: 'question_closed', question: QUESTION })
    await open()
    expect(screen.getByText(t.game.timeUp)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: t.game.openReview }))
    expect(fake.send).toHaveBeenCalledWith('host:open_review')
  })

  it('review: reveal waits until every group is judged', async () => {
    const group = {
      id: 'g1',
      representative: 'Франко',
      count: 1,
      team_ids: [1],
      variants: [],
      likely_correct: true,
      match_score: 100,
    }
    setView({ code: 'K7MP4Q', phase: 'review', question: QUESTION, groups: [{ ...group, verdict: 'pending' }] })
    await open()
    expect((screen.getByRole('button', { name: t.game.reveal }) as HTMLButtonElement).disabled).toBe(true)
    cleanup()
    setView({ code: 'K7MP4Q', phase: 'review', question: QUESTION, groups: [{ ...group, verdict: 'correct' }] })
    await open()
    fireEvent.click(screen.getByRole('button', { name: t.game.reveal }))
    expect(fake.send).toHaveBeenCalledWith('host:reveal_answer')
  })

  it('revealed: leaderboard, next, and finish (after a confirmation)', async () => {
    setView({
      code: 'K7MP4Q',
      phase: 'answer_revealed',
      question: QUESTION,
      correctCount: 1,
      answersCount: { submitted: 2, total: 2 },
    })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    await open()
    expect(screen.getByText(t.game.correctCount(1, 2))).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: t.game.showLeaderboard }))
    fireEvent.click(screen.getByRole('button', { name: new RegExp(t.game.next) }))
    fireEvent.click(screen.getByRole('button', { name: t.game.finish }))
    expect(fake.send.mock.calls.map((c) => c[0])).toEqual(['host:show_leaderboard', 'host:next', 'host:finish'])
  })

  it('the last question leads to the final', async () => {
    setView({ code: 'K7MP4Q', phase: 'leaderboard', question: { ...QUESTION, number: 5 }, leaderboard: STANDINGS })
    await open()
    expect(screen.getByRole('heading', { name: t.game.leaderboard })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: new RegExp(t.game.toFinal) }))
    expect(fake.send).toHaveBeenCalledWith('host:next')
  })

  it('finished: the final table and the CSV report', async () => {
    setView({ code: 'K7MP4Q', phase: 'finished', leaderboard: STANDINGS })
    api.downloadReport.mockResolvedValue(new Blob(['place,team']))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => {} })
    await open()
    expect(screen.getByText(t.game.final)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: t.game.downloadReport }))
    await waitFor(() => expect(click).toHaveBeenCalled())
    expect(api.downloadReport).toHaveBeenCalledWith(9)
  })

  it('a report that is not ready yet says so', async () => {
    const { ApiError } = await import('../../api/http')
    setView({ code: 'K7MP4Q', phase: 'finished', leaderboard: STANDINGS })
    api.downloadReport.mockRejectedValue(new ApiError(409, 'game_not_finished', 'not yet'))
    await open()
    fireEvent.click(screen.getByRole('button', { name: t.game.downloadReport }))
    expect(await screen.findByText(t.errors.game_not_finished as string)).toBeTruthy()
  })

  it('a refused socket: signed out -> sign in again; other reasons -> back', async () => {
    setView({}, { kind: 'unauthorized', code: 4401, reason: 'expired' })
    await open()
    fireEvent.click(screen.getByRole('button', { name: t.auth.login }))
    expect(signOut).toHaveBeenCalled()
    cleanup()
    setView({}, { kind: 'fatal', code: 4404, reason: 'gone' })
    await open()
    expect(screen.getByText(new RegExp(t.common.back))).toBeTruthy()
  })
})
