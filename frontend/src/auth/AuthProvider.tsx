import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { logout, me } from '../api/endpoints'
import { onSessionExpired } from '../api/http'
import type { Host, SignedIn } from '../api/types'
import { t } from '../i18n'
import { forgetLegacyHostToken } from '../lib/storage'
import { AuthContext, useAuth } from './context'

/**
 * Who is signed in. The browser keeps the session in httpOnly cookies (S-08): on load
 * the app asks GET /auth/me; an expired access cookie is refreshed by the API client.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [host, setHost] = useState<Host | null>(null)
  const [checking, setChecking] = useState(true)

  useEffect(() => {
    forgetLegacyHostToken() // the token used to be in localStorage; now it is a cookie
    let active = true
    me()
      .then((found) => active && setHost(found))
      .catch(() => active && setHost(null)) // not signed in (401) or the API is down
      .finally(() => active && setChecking(false))
    // The refresh cookie expired or was revoked: show the login page.
    const stop = onSessionExpired(() => setHost(null))
    return () => {
      active = false
      stop()
    }
  }, [])

  const signIn = useCallback((response: SignedIn) => setHost(response.host), [])

  const signOut = useCallback(async () => {
    try {
      await logout() // revokes the refresh token and clears the cookies
    } finally {
      setHost(null)
    }
  }, [])

  const value = useMemo(() => ({ host, checking, signIn, signOut }), [host, checking, signIn, signOut])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

/** Sends visitors who are not signed in to the login page, then back. */
export function RequireHost({ children }: { children: ReactNode }) {
  const { host, checking } = useAuth()
  const location = useLocation()

  if (checking) return <p className="p-6 text-muted">{t.common.loading}</p>
  if (!host) return <Navigate to="/host/login" replace state={{ from: location.pathname }} />
  return children
}
