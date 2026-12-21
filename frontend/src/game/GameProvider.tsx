import { useCallback, useEffect, useMemo, useReducer, useRef, useState, type ReactNode } from 'react'

import { GameSocket } from '../realtime/GameSocket'
import type { ClientMessageType } from '../realtime/protocol'
import { GameContext, type FatalClose } from './context'
import { gameReducer, initialGameView } from './gameReducer'

/**
 * Opens the game socket for `url` and keeps the game view up to date.
 * Render it with key={url}: a new URL means a fresh provider with fresh state.
 */
export function GameProvider({ url, children }: { url: string; children: ReactNode }) {
  const [view, dispatch] = useReducer(gameReducer, initialGameView)
  const [fatal, setFatal] = useState<FatalClose | null>(null)
  const socketRef = useRef<GameSocket | null>(null)

  useEffect(() => {
    const socket = new GameSocket({
      url,
      onMessage: (message) => dispatch({ type: 'server', message }),
      onStatus: (status) => dispatch({ type: 'connection', status }),
      onFatal: (kind, code, reason) => setFatal({ kind, code, reason }),
    })
    socketRef.current = socket
    socket.connect()
    return () => socket.close()
  }, [url])

  const send = useCallback(
    (type: ClientMessageType, payload: Record<string, unknown> = {}) =>
      socketRef.current?.send(type, payload) ?? false,
    [],
  )
  const clockOffset = useCallback(() => socketRef.current?.clockOffset ?? 0, [])
  const dismissError = useCallback(() => dispatch({ type: 'dismissError' }), [])

  const value = useMemo(
    () => ({ view, send, clockOffset, fatal, dismissError }),
    [view, send, clockOffset, fatal, dismissError],
  )
  return <GameContext.Provider value={value}>{children}</GameContext.Provider>
}
