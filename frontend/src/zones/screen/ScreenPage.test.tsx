// @vitest-environment jsdom
// The room screen, phase by phase, with a fake game (U-04).
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { t } from '../../i18n'
import { fake, fakeGameProviderModule, QUESTION, setView, STANDINGS } from '../../test/fakeGame'
import { ScreenPage } from './ScreenPage'

vi.mock('../../game/GameProvider', () => fakeGameProviderModule())

function open(hash = '#t=screen-secret') {
  window.location.hash = hash
  render(
    <MemoryRouter initialEntries={['/screen/k7mp4q']}>
      <Routes>
        <Route path="/screen/:code" element={<ScreenPage />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  localStorage.clear()
  setView({ code: 'K7MP4Q', quizTitle: 'Ерудит-вечір' })
})
afterEach(cleanup)

describe('ScreenPage', () => {
  it('without the token in the link it says where to get it', () => {
    open('')
    expect(screen.getByText(t.screen.noToken)).toBeTruthy()
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe(t.screen.noTokenTitle)
    expect(screen.getByText(t.screen.keysHint)).toBeTruthy()
  })

  it('connects with the screen token from the #fragment', () => {
    open()
    expect(String(fake.url)).toMatch(/\/ws\/games\/K7MP4Q\?screen_token=screen-secret$/)
  })

  it('a refused token shows the reason', () => {
    setView({}, { kind: 'fatal', code: 4404, reason: 'Game not found' })
    open()
    expect(screen.getByText(t.errors[4404] as string)).toBeTruthy()
  })

  it('waits for the first snapshot', () => {
    setView({ ready: false })
    open()
    expect(screen.getByText(t.common.loading)).toBeTruthy()
  })

  it('lobby: QR code, the code, the title and the teams', () => {
    setView({ code: 'K7MP4Q', quizTitle: 'Ерудит-вечір', teams: [{ id: 1, name: 'Котики' }, { id: 2, name: 'Сови' }] })
    open()
    expect(screen.getByRole('img', { name: t.game.joinQr })).toBeTruthy()
    expect(screen.getByText('K7MP4Q')).toBeTruthy()
    expect(screen.getByText('Ерудит-вечір')).toBeTruthy()
    expect(screen.getByText('Котики')).toBeTruthy()
  })

  it('a question: header, text, timer and the answer count', () => {
    setView({
      phase: 'question_active',
      question: QUESTION,
      timer: { ends_at: Date.now() + 20_000, server_now: Date.now(), remaining_ms: 20_000 },
      answersCount: { submitted: 3, total: 5 },
    })
    open()
    expect(screen.getByText(QUESTION.text)).toBeTruthy()
    expect(screen.getByText(t.game.answered(3, 5))).toBeTruthy()
    expect(screen.getByText(new RegExp(t.game.questionOf(2, 5)))).toBeTruthy()
  })

  it('closed or in review: "time is up, checking"', () => {
    setView({ phase: 'review', question: QUESTION })
    open()
    expect(screen.getByText(t.game.checking)).toBeTruthy()
  })

  it('reveal: the correct answer, the explanation and how many got it', () => {
    setView({
      phase: 'answer_revealed',
      question: QUESTION,
      reveal: { correct_answer: 'Іван Франко', explanation: 'Поема 1878 року' },
      correctCount: 3,
      answersCount: { submitted: 4, total: 5 },
    })
    open()
    expect(screen.getByText('Іван Франко')).toBeTruthy()
    expect(screen.getByText('Поема 1878 року')).toBeTruthy()
    expect(screen.getByText(t.game.correctCount(3, 5))).toBeTruthy()
  })

  it('leaderboard and the final podium', () => {
    setView({ phase: 'leaderboard', leaderboard: STANDINGS })
    open()
    expect(screen.getByText(t.game.leaderboard)).toBeTruthy()
    cleanup()
    setView({ phase: 'finished', leaderboard: STANDINGS })
    open()
    expect(screen.getByText(t.screen.podium)).toBeTruthy()
    expect(screen.getByText(/4\. Ліхтарі \(1\)/)).toBeTruthy() // places 4+ under the podium
  })

  it('shows when the connection is not open', () => {
    setView({ connection: 'reconnecting' })
    open()
    expect(screen.getByText(t.connection.reconnecting)).toBeTruthy()
  })

  it('sound: a click unlocks it, the button and M mute it, and the choice is kept', () => {
    open()
    const button = screen.getByRole('button')
    expect(button.textContent).toBe(t.screen.soundUnlock)
    fireEvent.pointerDown(window)
    expect(button.textContent).toBe(t.screen.soundOn)
    fireEvent.click(button)
    expect(button.textContent).toBe(t.screen.soundOff)
    expect(localStorage.getItem('quiz-night:screen-sound')).toBe('"off"')
    fireEvent.keyDown(window, { code: 'KeyM' })
    expect(button.textContent).toBe(t.screen.soundOn)
  })
})
