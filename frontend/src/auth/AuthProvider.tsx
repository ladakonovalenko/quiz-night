import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { me } from '../api/endpoints'
import { ApiError } from '../api/http'
import type { Host, TokenResponse } from '../api/types'
import { t } from '../i18n/uk'
import { hostToken } from '../lib/storage'
import { AuthContext, useAuth } from './context'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => hostToken.get())
  const [host, setHost] = useState<Host | null>(null)
  // Only a stored token needs checking; without one there is nothing to wait for.
  const [checking, setChecking] = useState(() => hostToken.get() !== null)

  const signOut = useCallback(() => {
    hostToken.clear()
    setToken(null)
    setHost(null)
  }, [])

  const signIn = useCallback((response: TokenResponse) => {
    hostToken.set(response.access_token)
    setToken(response.access_token)
    setHost(response.host)
  }, [])

  // A token from a previous visit may have expired: check it once.
  useEffect(() => {
    const stored = hostToken.get()
    if (!stored) return
    me(stored)
      .then(setHost)
      .catch((error: unknown) => {
        if (error instanceof ApiError && error.status === 401) signOut()
      })
      .finally(() => setChecking(false))
  }, [signOut])

  const value = useMemo(
    () => ({ token, host, checking, signIn, signOut }),
    [token, host, checking, signIn, signOut],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

/** Sends visitors without a token to the login page, then back. */
export function RequireHost({ children }: { children: ReactNode }) {
  const { token, checking } = useAuth()
  const location = useLocation()

  if (checking) return <p className="p-6 text-muted">{t.common.loading}</p>
  if (!token) return <Navigate to="/host/login" replace state={{ from: location.pathname }} />
  return children
}
