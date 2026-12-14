import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { get, post } from './api'
import type { LiveState, Meta, SensorMeta, Story } from './types'

interface Live {
  meta: Meta | null
  state: LiveState | null
  story: Story | null
  error: string | null
  control: (action: string, extra?: Record<string, unknown>) => Promise<void>
  sensor: (id: string) => SensorMeta | undefined
  zoneName: (id: string) => string
}
const Ctx = createContext<Live | null>(null)

/** Polls the backend for the live twin state (the simulation clock runs on the server). */
export function LiveProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [state, setState] = useState<LiveState | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [story, setStory] = useState<Story | null>(null)
  const busy = useRef(false)

  useEffect(() => {
    get<Meta>('/api/meta').then(setMeta).catch((e) => setError(String(e.message ?? e)))
  }, [])
  useEffect(() => {
    let alive = true
    const tick = async () => {
      if (busy.current) return
      busy.current = true
      try {
        const s = await get<LiveState>('/api/state')
        if (alive) { setState(s); setError(null) }
      } catch {
        if (alive) setError('Cannot reach the AGNI-Twin backend. Is it running on port 8000?')
      } finally {
        busy.current = false
      }
    }
    tick()
    const id = window.setInterval(tick, 600)
    return () => { alive = false; window.clearInterval(id) }
  }, [])

  const tickKey = state ? `${state.scenario.id}-${state.seed}-${state.tick}` : ''
  useEffect(() => {
    if (!tickKey) return
    get<Story>('/api/story').then(setStory).catch(() => {})
  }, [tickKey])

  const control = useCallback(async (action: string, extra: Record<string, unknown> = {}) => {
    const s = await post<LiveState>('/api/control', { action, ...extra })
    setState(s)
  }, [])
  const index = useMemo(() => new Map((meta?.sensors ?? []).map((s) => [s.id, s])), [meta])
  const zones = useMemo(() => new Map((meta?.zones ?? []).map((z) => [z.id, z.name])), [meta])
  const value = useMemo<Live>(() => ({
    meta, state, story, error, control, sensor: (id) => index.get(id), zoneName: (id) => zones.get(id) ?? id,
  }), [meta, state, story, error, control, index, zones])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useLive() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useLive outside LiveProvider')
  return c
}
