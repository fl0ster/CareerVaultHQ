import { createContext, useContext } from 'react'

/** The managed service (anyone can sign up), as opposed to a self-hosted single-user install. Set by AuthGate. */
export const ManagedContext = createContext(false)

export const useManaged = () => useContext(ManagedContext)
