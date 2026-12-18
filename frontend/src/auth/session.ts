import { createContext, useContext } from 'react'
import type { AuthState } from './api.ts'

/** The sign-in state AuthGate loaded, for the app inside it. */
export const AuthContext = createContext<AuthState | null>(null)

export const useAuth = () => useContext(AuthContext)
