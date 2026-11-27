/* eslint-disable react-refresh/only-export-components -- context module exports its provider and hooks together */
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, persona as storedPersona, PERSONA_KEY } from './api'
import type { Meta, User } from './types'

export type Theme = 'light' | 'dark'
const THEME_KEY = 'governance_theme'

function applyTheme(t: Theme) {
  document.documentElement.classList.toggle('dark', t === 'dark')
  document.documentElement.style.colorScheme = t
}

interface AppState {
  meta: Meta | null; metaError: string; theme: Theme; setTheme: (t: Theme) => void
  me: User | null; personaId: string; setPersona: (id: string) => void; refreshMeta: () => void
}
const Ctx = createContext<AppState | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [metaError, setMetaError] = useState('')
  const [me, setMe] = useState<User | null>(null)
  const [personaId, setPersonaId] = useState(storedPersona())
  const [tick, setTick] = useState(0)
  const [theme, setThemeState] = useState<Theme>(() => (localStorage.getItem(THEME_KEY) === 'dark' ? 'dark' : 'light'))
  useEffect(() => { api.meta().then(setMeta).catch((e) => setMetaError(e.message)) }, [tick])
  useEffect(() => { api.me().then(setMe).catch(() => setMe(null)) }, [personaId, tick])
  useEffect(() => { applyTheme(theme) }, [theme])
  const setTheme = useCallback((t: Theme) => { localStorage.setItem(THEME_KEY, t); setThemeState(t) }, [])
  const setPersona = useCallback((id: string) => { localStorage.setItem(PERSONA_KEY, id); setPersonaId(id) }, [])
  const refreshMeta = useCallback(() => setTick((t) => t + 1), [])
  return <Ctx.Provider value={{ meta, metaError, theme, setTheme, me, personaId, setPersona, refreshMeta }}>{children}</Ctx.Provider>
}

export function useApp() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useApp outside provider')
  return v
}

/** Data-loading hook with loading / error states and a reload function. Reloads when the persona changes. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const { personaId } = useApp()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    fn().then((d) => { if (alive) setData(d) }).catch((e) => { if (alive) setError(e.message) }).finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick, personaId])
  return { data, error, loading, reload: () => setTick((t) => t + 1) }
}
