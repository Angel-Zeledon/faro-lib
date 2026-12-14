import { createSoundPlayer, type AudioContextLike, type SoundPlayer } from './player'
import { readSoundPrefs } from './prefs'
import type { SoundName, SoundVariant, SoundVolume } from './motif'

/**
 * The app's entry points for brand sounds. See motif.ts for what they are and
 * player.ts for the rules (preference, 1.5 s gap, autoplay policy, never throw).
 *
 * Where they play (keep this list in step with docs and the sound report):
 *   welcome  AppIntro — the first screen of a browser session / after sign-in
 *   success  ToastContext — every `success` toast, unless it passes `quiet`
 *   notify   AlertBell — the unread alert count rose while the app was open;
 *            lib/dmUnread — the unread direct-message count rose
 *
 * Every function is a no-op on the server and in browsers without Web Audio.
 */

let player: SoundPlayer | null = null

function browserPlayer(): SoundPlayer | null {
  if (typeof window === 'undefined') return null
  if (player) return player
  player = createSoundPlayer({
    createContext: () => {
      const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext }
      const Ctor = w.AudioContext ?? w.webkitAudioContext
      return Ctor ? (new Ctor() as AudioContextLike) : null
    },
    now: () => (typeof performance !== 'undefined' ? performance.now() : Date.now()),
    // Browsers without the API (older Safari) are let through: the resume
    // grace period in the player still drops a sound that cannot start.
    hasUserActivation: () => {
      const ua = (navigator as Navigator & { userActivation?: { hasBeenActive: boolean } }).userActivation
      return ua ? ua.hasBeenActive : true
    },
    prefs: readSoundPrefs,
  })
  return player
}

export function playSound(name: SoundName): boolean {
  try { return browserPlayer()?.play(name) ?? false } catch { return false }
}

export function previewSound(name: SoundName, variant?: SoundVariant, volume?: SoundVolume): boolean {
  try { return browserPlayer()?.preview(name, variant, volume) ?? false } catch { return false }
}

/**
 * Creates the AudioContext on the first pointer or key press, while the
 * browser allows it, so a later sound (an alert arriving with no gesture of
 * its own) can play. Returns the cleanup.
 */
export function installSoundUnlock(): () => void {
  if (typeof window === 'undefined') return () => {}
  const onGesture = () => {
    try { browserPlayer()?.unlock() } catch { /* never throws */ }
  }
  const opts = { capture: true, passive: true } as const
  window.addEventListener('pointerdown', onGesture, opts)
  window.addEventListener('keydown', onGesture, opts)
  return () => {
    window.removeEventListener('pointerdown', onGesture, opts)
    window.removeEventListener('keydown', onGesture, opts)
  }
}

export type { SoundName, SoundVariant, SoundVolume } from './motif'
export { BRAND_VARIANT, SOUND_NAMES, SOUND_VARIANTS, SOUND_VOLUMES } from './motif'
export {
  readSoundPrefs, writeSoundPrefs, subscribeSoundPrefs, soundPrefsVersion,
  applyServerSoundPrefs, toServerSoundPrefs, SOUND_DEFAULTS, type SoundPrefs,
} from './prefs'
