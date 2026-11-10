'use client'
// Active planning view (multi-period). One shared source of truth so that
// changing the period/horizon in the top-bar control re-resolves the active
// session and every screen re-fetches — without a manual reload (QA Bug 1).
import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { getPlanning, setPlanning } from '@/lib/api'
import type { PlanningState, PlanningPeriod } from '@/lib/types'

interface PlanningValue {
  planning: PlanningState | null
  // True once the first load has answered (or spent its retries). Until then
  // `planning === null` means "not known yet", not "there is none" — a screen
  // that picks a default session from it must wait for this, or it races the
  // request and settles on whichever session happened to be listed first.
  loaded: boolean
  // Persist a new period/horizon and refresh the shared state so consumers
  // (useAutoSession, the inventory/hoy pages) react to the new active session.
  apply: (period: PlanningPeriod, horizon: number) => Promise<void>
  // Re-resolves the active session. Awaitable so a caller that is about to
  // navigate (the Quick Start redirect) can guarantee the next screen mounts
  // with the fresh active_session_id instead of the pre-training one.
  reload: () => Promise<void>
}

const PlanningContext = createContext<PlanningValue | null>(null)

export function PlanningProvider({ children }: { children: React.ReactNode }) {
  const [planning, setPlanningState] = useState<PlanningState | null>(null)
  const [loaded, setLoaded] = useState(false)

  // Load the active planning view. A transient failure (e.g. a /planning 401
  // that races the silent token refresh right after the quick-start redirect)
  // must NOT blank the top-bar period control: retry a few times, and never
  // clobber an already-good state to null on error. Only the very first load,
  // which starts from null, stays null if every attempt genuinely fails.
  // Resolves once the state is fresh (or the retries are spent) and never
  // rejects — callers await it only to sequence a navigation, and a planning
  // fetch that fails must not break the flow that triggered it.
  const load = useCallback((retriesLeft: number): Promise<void> =>
    getPlanning()
      .then(setPlanningState)
      .catch(() => {
        if (retriesLeft <= 0) return
        return new Promise<void>(resolve => {
          setTimeout(() => resolve(load(retriesLeft - 1)), 600)
        })
      })
  , [])

  const reload = useCallback(() => load(1), [load])

  useEffect(() => { load(2).finally(() => setLoaded(true)) }, [load])

  const apply = useCallback(async (period: PlanningPeriod, horizon: number) => {
    await setPlanning(period, horizon)
    // Re-GET so we pick up the freshly-resolved active_session_id, which the
    // PUT response does not carry — this is what flips every consumer.
    const next = await getPlanning()
    setPlanningState(next)
  }, [])

  return (
    <PlanningContext.Provider value={{ planning, loaded, apply, reload }}>
      {children}
    </PlanningContext.Provider>
  )
}

// Returns null outside the provider (e.g. auth screens) so callers degrade to
// their standalone behavior.
export function usePlanning(): PlanningValue | null {
  return useContext(PlanningContext)
}
