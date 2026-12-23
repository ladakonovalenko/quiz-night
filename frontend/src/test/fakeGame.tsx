// Tests of game pages render the real page with a fake game: GameProvider (which opens a
// real WebSocket) is replaced by one that hands out a view the test controls.
import type { ReactNode } from 'react'
import { vi } from 'vitest'

import { GameContext, type FatalClose, type GameContextValue } from '../game/context'
import { initialGameView, type GameView } from '../game/gameReducer'

export const fake: {
  view: GameView
  fatal: FatalClose | null
  send: ReturnType<typeof vi.fn>
  url: unknown
} = { view: initialGameView, fatal: null, send: vi.fn(() => true), url: null }

/** Sets what the fake game shows next. */
export function setView(view: Partial<GameView>, fatal: FatalClose | null = null): void {
  fake.view = { ...initialGameView, ready: true, connection: 'open', ...view }
  fake.fatal = fatal
  fake.send = vi.fn(() => true)
}

/** vi.mock('../../game/GameProvider', () => fakeGameProviderModule()) */
export function fakeGameProviderModule() {
  return {
    GameProvider: ({ url, children }: { url: unknown; children: ReactNode }) => {
      fake.url = url
      const value: GameContextValue = {
        view: fake.view,
        send: fake.send as unknown as GameContextValue['send'],
        clockOffset: () => 0,
        fatal: fake.fatal,
        dismissError: () => {},
      }
      return <GameContext.Provider value={value}>{children}</GameContext.Provider>
    },
  }
}

export const QUESTION = {
  id: 11,
  number: 2,
  total: 5,
  round: { number: 1, title: 'Розминка' },
  number_in_round: 2,
  text: 'Хто написав «Каменярів»?',
  points: 2,
  answer_time_sec: 30,
}

export const STANDINGS = [
  { team_id: 1, name: 'Котики', score: 5, delta: 2, place: 1 },
  { team_id: 2, name: 'Сови', score: 4, delta: 0, place: 2 },
  { team_id: 3, name: 'Бобри', score: 3, delta: 1, place: 3 },
  { team_id: 4, name: 'Ліхтарі', score: 1, delta: 0, place: 4 },
]
