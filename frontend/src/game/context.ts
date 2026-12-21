import { createContext, useContext } from 'react'

import type { ClientMessageType } from '../realtime/protocol'
import type { CloseKind } from '../realtime/reconnect'
import type { GameView } from './gameReducer'

export interface FatalClose {
  kind: Exclude<CloseKind, 'retry'>
  code: number
  reason: string
}

export interface GameContextValue {
  view: GameView
  send: (type: ClientMessageType, payload?: Record<string, unknown>) => boolean
  clockOffset: () => number
  fatal: FatalClose | null
  dismissError: () => void
}

export const GameContext = createContext<GameContextValue | null>(null)

export function useGame(): GameContextValue {
  const value = useContext(GameContext)
  if (!value) throw new Error('useGame must be used inside <GameProvider>')
  return value
}
