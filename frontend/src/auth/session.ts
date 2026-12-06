import { createContext, useContext } from 'react'
import type { AuthState } from './api.ts'

/** The signed-in session, provided by `AuthGate` around the app. */
export const AuthContext = createContext<AuthState | null>(null)

/** Whether this is the managed service: visits drive the background work, within an AI allowance. */
export function useManaged(): boolean {
  return useContext(AuthContext)?.managed ?? false
}
