import { createContext, useContext } from 'react'

import type { Host, TokenResponse } from '../api/types'

export interface AuthValue {
  token: string | null
  host: Host | null
  checking: boolean // validating a stored token on page load
  signIn: (response: TokenResponse) => void
  signOut: () => void
}

export const AuthContext = createContext<AuthValue | null>(null)

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>')
  return value
}

/** For pages behind the login: the token is guaranteed there. */
export function useHostToken(): string {
  const { token } = useAuth()
  if (!token) throw new Error('No host token: wrap the page in <RequireHost>')
  return token
}
