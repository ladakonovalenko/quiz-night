// @vitest-environment jsdom
// The team's phone, end to end inside the browser: real router, provider, socket client,
// reducer and markup. Only the network is fake: a WebSocket the test speaks through.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { t } from '../../i18n/uk'
import { teamSessions } from '../../lib/storage'
import type { PublicQuestion, ServerMessage, Snapshot } from '../../realtime/protocol'
import { PlayGamePage } from './PlayGamePage'

class FakeWebSocket {
  static readonly CONNECTING = 0
  static readonly OPEN = 1
  static readonly CLOSING = 2
  static readonly CLOSED = 3
  static instances: FakeWebSocket[] = []

  readyState = FakeWebSocket.CONNECTING
  sent: { type: string; payload: Record<string, unknown> }[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number; reason: string }) => void) | null = null
  readonly url: string

  constructor(url: string) {
    this.url = url
    FakeWebSocket.instances.push(this)
  }

  send(data: string) {
    this.sent.push(JSON.parse(data))
  }

  close() {
    this.readyState = FakeWebSocket.CLOSED
  }
}

const CODE = 'K7MP4Q'
const TEAM_ID = 101
const QUESTION: PublicQuestion = {
  id: 11,
  number: 1,
  total: 2,
  round: { number: 1, title: 'Розминка' },
  number_in_round: 1,
  text: 'Хто написав «Каменярів»?',
  points: 2,
  answer_time_sec: 30,
}

function lobbySnapshot(): Snapshot {
  return {
    role: 'team',
    server_now: Date.now(),
    game: { id: 7, code: CODE, quiz_title: 'Вечір', phase: 'lobby', version: 3, question_count: 2 },
    teams: [
      { id: TEAM_ID, name: 'Котики' },
      { id: 102, name: 'Сови' },
    ],
    question: null,
    timer: null,
    reveal: null,
    leaderboard: null,
    me: { team_id: TEAM_ID, name: 'Котики', score: 0, answer: null },
  }
}

const socket = () => FakeWebSocket.instances.at(-1)!
const answersSent = () => socket().sent.filter((m) => m.type === 'submit_answer')

/** The server opens the connection / sends a message (React updates are flushed). */
function serverOpens() {
  act(() => {
    socket().readyState = FakeWebSocket.OPEN
    socket().onopen?.()
  })
}
function server(message: ServerMessage) {
  act(() => socket().onmessage?.({ data: JSON.stringify(message) }))
}
function serverCloses(code: number) {
  act(() => {
    socket().readyState = FakeWebSocket.CLOSED
    socket().onclose?.({ code, reason: '' })
  })
}

function renderAt(path: string) {
  const router = createMemoryRouter(
    [
      { path: '/play/:code', element: <p>join page</p> },
      { path: '/play/:code/game', element: <PlayGamePage /> },
    ],
    { initialEntries: [path] },
  )
  render(<RouterProvider router={router} />)
}

function startQuestion() {
  const now = Date.now()
  server({
    type: 'question_started',
    payload: { question: QUESTION, ends_at: now + 30_000, server_now: now, remaining_ms: 30_000 },
  })
}

beforeEach(() => {
  FakeWebSocket.instances = []
  vi.stubGlobal('WebSocket', FakeWebSocket)
  localStorage.clear()
  teamSessions.set(CODE, { token: 'team-token', teamId: TEAM_ID, name: 'Котики' })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('PlayGamePage', () => {
  it('sends a phone without a saved team back to the join page', () => {
    localStorage.clear()
    renderAt(`/play/${CODE}/game`)
    expect(screen.getByText('join page')).toBeTruthy()
    expect(FakeWebSocket.instances).toHaveLength(0) // no connection without a token
  })

  it('connects with the team token from localStorage', () => {
    renderAt(`/play/${CODE}/game`)
    expect(socket().url).toContain(`/ws/games/${CODE}`)
    expect(socket().url).toContain('team_token=team-token')
    expect(screen.getByText(t.common.loading)).toBeTruthy()
  })

  it('the lobby shows a new tip every few seconds', () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      renderAt(`/play/${CODE}/game`)
      serverOpens()
      server({ type: 'snapshot', payload: lobbySnapshot() })
      expect(screen.getByText(t.play.tips[0]!)).toBeTruthy()
      act(() => vi.advanceTimersByTime(7000))
      expect(screen.getByText(t.play.tips[1]!)).toBeTruthy()
    } finally {
      vi.useRealTimers()
    }
  })

  it('plays a question: waiting → question → answer accepted → change → result → place', async () => {
    const user = userEvent.setup()
    renderAt(`/play/${CODE}/game`)
    serverOpens()

    // ---- lobby ----
    server({ type: 'snapshot', payload: lobbySnapshot() })
    expect(screen.getByText(t.play.waiting)).toBeTruthy()
    expect(screen.getByText(t.play.teamsInGame(2))).toBeTruthy()
    // Who is already in, and a tip to read while waiting.
    expect(screen.getByText('Сови')).toBeTruthy()
    expect(screen.getByText(t.play.tips[0]!)).toBeTruthy()

    // ---- the question starts ----
    startQuestion()
    expect(screen.getByText(QUESTION.text)).toBeTruthy()
    const input = screen.getByLabelText(t.play.yourAnswer)
    const sendButton = screen.getByRole('button', { name: t.play.send })
    expect(sendButton).toHaveProperty('disabled', true) // nothing typed yet

    await user.type(input, 'Франко')
    await user.click(sendButton)
    expect(answersSent()).toEqual([
      { type: 'submit_answer', payload: { question_id: QUESTION.id, text: 'Франко' } },
    ])

    // ---- the server accepts it ----
    server({ type: 'answer_accepted', payload: { question_id: QUESTION.id, text: 'Франко', updated: false } })
    expect(screen.getByText(t.play.accepted)).toBeTruthy()
    expect(screen.getByText('«Франко»')).toBeTruthy()

    // ---- the team changes its answer before the deadline ----
    await user.click(screen.getByRole('button', { name: t.play.change }))
    const again = screen.getByLabelText(t.play.yourAnswer)
    expect(again).toHaveProperty('value', 'Франко') // the old answer is ready to edit
    await user.clear(again)
    await user.type(again, 'Іван Франко{Enter}')
    expect(answersSent().at(-1)?.payload.text).toBe('Іван Франко')
    server({
      type: 'answer_accepted',
      payload: { question_id: QUESTION.id, text: 'Іван Франко', updated: true },
    })

    // ---- time is up ----
    server({ type: 'question_closed', payload: { question_id: QUESTION.id, reason: 'timer' } })
    expect(screen.getByText(t.game.timeUp)).toBeTruthy()
    expect(screen.getByText(t.play.reviewing)).toBeTruthy()
    expect(screen.queryByLabelText(t.play.yourAnswer)).toBeNull() // no more typing

    // ---- the correct answer is revealed ----
    server({
      type: 'answer_revealed',
      payload: {
        question_id: QUESTION.id,
        correct_answer: 'Іван Франко',
        explanation: 'Вірш 1878 року.',
        your_answer: { text: 'Іван Франко', is_correct: true, points_awarded: 2 },
        your_score: 2,
      },
    })
    expect(screen.getByText(t.play.correct)).toBeTruthy()
    expect(screen.getByText(t.play.plusPoints(2))).toBeTruthy()
    expect(screen.getByText(t.play.score(2))).toBeTruthy()
    expect(screen.getByText('Вірш 1878 року.')).toBeTruthy()

    // ---- the leaderboard shows the team's place ----
    server({
      type: 'leaderboard',
      payload: {
        teams: [
          { team_id: TEAM_ID, name: 'Котики', score: 2, delta: 2, place: 1 },
          { team_id: 102, name: 'Сови', score: 0, delta: 0, place: 2 },
        ],
      },
    })
    expect(screen.getByText(t.play.yourPlace(1, 2))).toBeTruthy()
    expect(screen.getByRole('list')).toBeTruthy() // the top of the scoreboard, under the team's place
    expect(screen.getByText('Сови')).toBeTruthy()

    server({
      type: 'game_finished',
      payload: { leaderboard: [{ team_id: TEAM_ID, name: 'Котики', score: 2, delta: 0, place: 1 }] },
    })
    expect(screen.getByText(t.game.final)).toBeTruthy()
    expect(screen.getByText(t.play.thanks)).toBeTruthy()
  })

  it('shows a wrong answer as wrong, without points', () => {
    renderAt(`/play/${CODE}/game`)
    serverOpens()
    server({ type: 'snapshot', payload: lobbySnapshot() })
    startQuestion()
    server({
      type: 'answer_revealed',
      payload: {
        question_id: QUESTION.id,
        correct_answer: 'Іван Франко',
        explanation: null,
        your_answer: { text: 'Шевченко', is_correct: false, points_awarded: 0 },
        your_score: 0,
      },
    })
    expect(screen.getByText(t.play.incorrect)).toBeTruthy()
    expect(screen.queryByText(t.play.plusPoints(2))).toBeNull()
  })

  it('restores the answer after a reconnect (snapshot in the middle of a question)', async () => {
    const user = userEvent.setup()
    renderAt(`/play/${CODE}/game`)
    serverOpens()
    const now = Date.now()
    server({
      type: 'snapshot',
      payload: {
        ...lobbySnapshot(),
        game: { ...lobbySnapshot().game, phase: 'question_active' },
        question: QUESTION,
        timer: { ends_at: now + 12_000, server_now: now, remaining_ms: 12_000 },
        me: {
          team_id: TEAM_ID,
          name: 'Котики',
          score: 0,
          answer: { question_id: QUESTION.id, text: 'Франко', is_correct: null, points_awarded: null },
        },
      },
    })
    expect(screen.getByText(t.play.accepted)).toBeTruthy()
    expect(screen.getByText('«Франко»')).toBeTruthy()

    // The page was reloaded, so the input is new and empty: "Change" must fill in the
    // answer the server remembers, not an empty field.
    await user.click(screen.getByRole('button', { name: t.play.change }))
    expect(screen.getByLabelText(t.play.yourAnswer)).toHaveProperty('value', 'Франко')
  })

  it('forgets a token the server no longer accepts (4401)', () => {
    renderAt(`/play/${CODE}/game`)
    serverOpens()
    serverCloses(4401)

    expect(screen.getByText(t.play.sessionLost)).toBeTruthy()
    expect(teamSessions.get(CODE)).toBeNull() // the join page will start clean
    expect(screen.getByRole('link', { name: t.play.joinAgain }).getAttribute('href')).toBe(`/play/${CODE}`)
  })

  it('keeps the team on the page while too many tabs are open (4409 is temporary)', () => {
    renderAt(`/play/${CODE}/game`)
    serverOpens()
    serverCloses(4409)

    expect(screen.queryByText(t.play.sessionLost)).toBeNull()
    expect(teamSessions.get(CODE)).not.toBeNull()
    expect(screen.getByText(t.common.loading)).toBeTruthy() // waiting to reconnect
  })

  describe('offline answers', () => {
    beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }))
    afterEach(() => vi.useRealTimers())

    function goOfflineAndAnswer(text: string) {
      renderAt(`/play/${CODE}/game`)
      serverOpens()
      server({ type: 'snapshot', payload: lobbySnapshot() })
      startQuestion()
      serverCloses(1006) // the bar's Wi-Fi drops
      expect(screen.getByText(t.play.offline)).toBeTruthy()
      fireEvent.change(screen.getByLabelText(t.play.yourAnswer), { target: { value: text } })
      fireEvent.click(screen.getByRole('button', { name: t.play.send }))
      expect(screen.getByText(t.play.queued(text))).toBeTruthy()
      const offlineSocket = socket()
      act(() => {
        vi.advanceTimersByTime(30_000) // the reconnect backoff
      })
      expect(socket()).not.toBe(offlineSocket)
      serverOpens()
    }

    function questionSnapshot(phase: 'question_active' | 'review'): Snapshot {
      const now = Date.now()
      return {
        ...lobbySnapshot(),
        game: { ...lobbySnapshot().game, phase },
        question: QUESTION,
        timer: phase === 'question_active' ? { ends_at: now + 10_000, server_now: now, remaining_ms: 10_000 } : null,
      }
    }

    it('sends the queued answer after reconnecting, once the fresh snapshot arrives', () => {
      goOfflineAndAnswer('Франко')
      expect(answersSent()).toHaveLength(0) // the old view may be stale: wait for the snapshot
      server({ type: 'snapshot', payload: questionSnapshot('question_active') })
      expect(answersSent()).toEqual([{ type: 'submit_answer', payload: { question_id: QUESTION.id, text: 'Франко' } }])
    })

    it('tells the team when the connection came back too late', () => {
      goOfflineAndAnswer('Франко')
      server({ type: 'snapshot', payload: questionSnapshot('review') })
      expect(answersSent()).toHaveLength(0)
      expect(screen.getByText(t.play.queueDropped)).toBeTruthy()
    })
  })
})
