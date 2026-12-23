import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Provider, useDispatch, useSelector } from 'react-redux'

import { GameSocket, type SocketUrl } from '../realtime/GameSocket'
import type { ClientMessageType } from '../realtime/protocol'
import { GameContext, type FatalClose } from './context'
import {
  connectionChanged,
  errorDismissed,
  makeGameStore,
  selectView,
  serverMessage,
  type GameDispatch,
  type GameState,
} from './gameSlice'

/**
 * Opens the game socket for `url` and keeps the game view up to date in a Redux store.
 * Render it with a key per game: a new game means a fresh provider with a fresh store.
 * `url` may be a function (the host's one-time ticket is fetched per connection); keep
 * it stable (useCallback), or the socket reconnects on every render.
 */
export function GameProvider({ url, children }: { url: SocketUrl; children: ReactNode }) {
  // One store per open game: leaving the game page drops its whole state.
  const [store] = useState(makeGameStore)
  return (
    <Provider store={store}>
      <GameConnection url={url}>{children}</GameConnection>
    </Provider>
  )
}

function GameConnection({ url, children }: { url: SocketUrl; children: ReactNode }) {
  const dispatch = useDispatch<GameDispatch>()
  const view = useSelector((state: GameState) => selectView(state))
  const [fatal, setFatal] = useState<FatalClose | null>(null)
  const socketRef = useRef<GameSocket | null>(null)

  useEffect(() => {
    const socket = new GameSocket({
      url,
      onMessage: (message) => dispatch(serverMessage(message)),
      onStatus: (status) => dispatch(connectionChanged(status)),
      onFatal: (kind, code, reason) => setFatal({ kind, code, reason }),
    })
    socketRef.current = socket
    socket.connect()
    return () => socket.close()
  }, [url, dispatch])

  const send = useCallback(
    (type: ClientMessageType, payload: Record<string, unknown> = {}) =>
      socketRef.current?.send(type, payload) ?? false,
    [],
  )
  const clockOffset = useCallback(() => socketRef.current?.clockOffset ?? 0, [])
  const dismissError = useCallback(() => dispatch(errorDismissed()), [dispatch])

  const value = useMemo(
    () => ({ view, send, clockOffset, fatal, dismissError }),
    [view, send, clockOffset, fatal, dismissError],
  )
  return <GameContext.Provider value={value}>{children}</GameContext.Provider>
}
