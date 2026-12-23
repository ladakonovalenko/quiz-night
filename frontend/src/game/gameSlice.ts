// Redux Toolkit: the game state of one open game (one GameProvider = one store).
// The reducers delegate to the pure functions in gameReducer.ts.

import { configureStore, createSlice, current, type PayloadAction } from '@reduxjs/toolkit'

import type { ConnectionStatus } from '../realtime/GameSocket'
import type { ServerMessage } from '../realtime/protocol'
import { applyMessage, initialGameView, type GameView } from './gameReducer'

export const gameSlice = createSlice({
  name: 'game',
  initialState: initialGameView,
  reducers: {
    /** Any message from the server: snapshot or event. */
    serverMessage: (state, action: PayloadAction<ServerMessage>): GameView =>
      applyMessage(current(state), action.payload),
    /** A new or lost connection: the view may be stale until a fresh snapshot arrives. */
    connectionChanged: (state, action: PayloadAction<ConnectionStatus>) => {
      state.connection = action.payload
      state.synced = false
    },
    errorDismissed: (state) => {
      state.lastError = null
      state.lastRejection = null
    },
  },
  selectors: {
    selectView: (state) => state,
  },
})

export const { serverMessage, connectionChanged, errorDismissed } = gameSlice.actions
export const { selectView } = gameSlice.selectors

export function makeGameStore() {
  return configureStore({ reducer: { [gameSlice.reducerPath]: gameSlice.reducer } })
}

export type GameStore = ReturnType<typeof makeGameStore>
export type GameState = ReturnType<GameStore['getState']>
export type GameDispatch = GameStore['dispatch']
