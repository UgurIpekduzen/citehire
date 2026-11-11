import { createContext, useContext } from 'react'
import { api as real, type Api } from './client'

// The API the screens talk to. It is the real one unless a test (or a demo
// without a server) puts another in its place.
export const ApiContext = createContext<Api>(real)

export function useApi(): Api {
  return useContext(ApiContext)
}
