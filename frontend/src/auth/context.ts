import { createContext, useContext } from 'react'

import type { Host, SignedIn } from '../api/types'

export interface AuthValue {
  /** The signed-in host, or null. The tokens are httpOnly cookies the page never sees. */
  host: Host | null
  checking: boolean // asking the server "who am I?" on page load
  signIn: (response: SignedIn) => void
  signOut: () => Promise<void>
}

export const AuthContext = createContext<AuthValue | null>(null)

export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside <AuthProvider>')
  return value
}
