/**
 * The welcome sound waits for the account's preference.
 *
 * The welcome plays on the first screen after sign-in, which is exactly when
 * this browser's copy of "Sonidos de la app" may be stale or missing: a new
 * device, or another person's copy cleared at logout. The account's copy is
 * still in flight then (SoundBoot), so playing at once would greet with a
 * sound the person turned off elsewhere.
 *
 * So a welcome asked for before the account answered is held until it has
 * (applied, or failed to load — then the browser's copy stands) and is then
 * played under the preference as it is at that moment. If no answer arrives
 * within WELCOME_WAIT_MS the welcome is dropped: a greeting two seconds late
 * reads as a glitch, not a welcome.
 */
export const WELCOME_WAIT_MS = 1500

export interface Timers {
  set: (fn: () => void, ms: number) => unknown
  clear: (handle: unknown) => void
}

export interface WelcomeGate {
  /** A new boot: the account's preference is being read again. */
  reset: () => void
  /** The account's preference was applied, or could not be read. */
  settle: () => void
  /** The welcome moment: plays now, after `settle`, or never (timeout). */
  request: () => void
}

export function createWelcomeGate(
  play: () => void,
  timers: Timers = {
    set: (fn, ms) => setTimeout(fn, ms),
    clear: h => clearTimeout(h as ReturnType<typeof setTimeout>),
  },
  waitMs: number = WELCOME_WAIT_MS,
): WelcomeGate {
  let ready = false
  let waiting: unknown = null // the timer of a held welcome, or null

  function drop(): void {
    if (waiting !== null) { try { timers.clear(waiting) } catch { /* never throws */ } }
    waiting = null
  }

  function fire(): void {
    try { play() } catch { /* never throws */ }
  }

  return {
    reset() {
      ready = false
      drop()
    },
    settle() {
      if (ready) return
      ready = true
      if (waiting === null) return
      drop()
      fire()
    },
    request() {
      if (ready) { fire(); return }
      if (waiting !== null) return
      try {
        waiting = timers.set(() => { waiting = null }, waitMs)
      } catch {
        waiting = null
      }
    },
  }
}
