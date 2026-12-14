import {
  BRAND_VARIANT, SOUND_VARIANTS, SOUND_VOLUMES, type SoundVariant, type SoundVolume,
} from './motif'

/**
 * The "Sonidos de la app" preference.
 *
 * Two copies, like language and theme: this browser's (localStorage — read
 * synchronously, so a sound never waits on the network) and the account's
 * (`/me/preferences`, so the choice follows the person to another device).
 *
 * Which one wins: the account, when the app boots (`applyServerSoundPrefs`),
 * unless the person changed the setting on this device since that request
 * left — the version counter detects that, so a slow GET can never undo a
 * toggle the person just made. Unlike the theme there is no signed-out screen
 * where this can be changed, so the account copy is always the newer one.
 *
 * On by default, at the lowest volume, with the brand sound (E) until the
 * person picks a style: only fields the person set are stored, so somebody who
 * never picked keeps following the brand sound if it changes. Picking "Sonido
 * de la marca" again (`variant: null`) removes the stored style. A stored value
 * from the earlier sketches (styles A/B/C) is no longer valid and reads as E.
 * Turning sounds off is one switch in Mi cuenta → Configuración de App.
 *
 * This browser's copy belongs to whoever is signed in: lib/auth removes it at
 * logout and when a different person signs in, so the next person starts from
 * their own account's copy, not the previous one's.
 */
export interface SoundPrefs {
  enabled: boolean
  variant: SoundVariant
  volume: SoundVolume
}

/** A change from the settings screen. `variant: null` = follow the brand. */
export interface SoundPatch {
  enabled?: boolean
  variant?: SoundVariant | null
  volume?: SoundVolume
}

/** What PATCH `/me/preferences` takes. `sound_variant: null` = follow the brand. */
export interface ServerSoundPrefs {
  sound_enabled?: boolean
  sound_variant?: SoundVariant | null
  sound_volume?: SoundVolume
}

/**
 * What a server answer may carry — untrusted until parsed. `sound_variant` is
 * the resolved style (the brand's when the person never picked);
 * `sound_variant_choice` is what the person picked, or null. Only the choice
 * is adopted, so the brand default is never frozen into this browser.
 */
type ServerSoundInput = {
  sound_enabled?: unknown; sound_variant?: unknown; sound_variant_choice?: unknown; sound_volume?: unknown
}

export const SOUND_DEFAULTS: SoundPrefs = { enabled: true, variant: BRAND_VARIANT, volume: 'low' }
export const SOUND_STORAGE_KEY = 'stockai_sound'

type Store = Pick<Storage, 'getItem' | 'setItem'>

function defaultStore(): Store | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null // storage blocked (privacy mode): defaults, never a throw
  }
}

let store: () => Store | null = defaultStore
let version = 0
const listeners = new Set<(p: SoundPrefs) => void>()

/** Tests swap the storage; the app never calls this. */
export function _setSoundStore(s: (() => Store | null) | null): void {
  store = s ?? defaultStore
  version = 0
  listeners.clear()
}

/** Keeps only valid fields of an untrusted object, defaults for the rest. */
export function parseSoundPrefs(raw: unknown): SoundPrefs {
  const o = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
  return {
    enabled: typeof o.enabled === 'boolean' ? o.enabled : SOUND_DEFAULTS.enabled,
    variant: SOUND_VARIANTS.includes(o.variant as SoundVariant) ? o.variant as SoundVariant : SOUND_DEFAULTS.variant,
    volume: SOUND_VOLUMES.includes(o.volume as SoundVolume) ? o.volume as SoundVolume : SOUND_DEFAULTS.volume,
  }
}

/** Only the valid fields this browser actually stored. */
function readStored(): Partial<SoundPrefs> {
  try {
    const raw = store()?.getItem(SOUND_STORAGE_KEY)
    const o = raw ? JSON.parse(raw) as Record<string, unknown> : {}
    const full = parseSoundPrefs(o)
    const out: Partial<SoundPrefs> = {}
    if (typeof o.enabled === 'boolean') out.enabled = full.enabled
    if (SOUND_VARIANTS.includes(o.variant as SoundVariant)) out.variant = full.variant
    if (SOUND_VOLUMES.includes(o.volume as SoundVolume)) out.volume = full.volume
    return out
  } catch {
    return {}
  }
}

export function readSoundPrefs(): SoundPrefs {
  return parseSoundPrefs(readStored())
}

/** The style the person picked, or null while they follow the brand sound. */
export function readSoundChoice(): SoundVariant | null {
  return readStored().variant ?? null
}

function save(stored: Partial<SoundPrefs>): SoundPrefs {
  try { store()?.setItem(SOUND_STORAGE_KEY, JSON.stringify(stored)) } catch { /* blocked: in-memory only */ }
  const next = parseSoundPrefs(stored)
  listeners.forEach(fn => { try { fn(next) } catch { /* a listener never breaks a write */ } })
  return next
}

/** A change made on this device. Bumps the version, so a boot-time read of the
 *  account that is still in flight will not overwrite it. Invalid values in
 *  the patch are dropped; untouched fields stay unstored; `variant: null`
 *  removes the stored style (back to the brand sound). */
export function writeSoundPrefs(patch: SoundPatch): SoundPrefs {
  version++
  const next: Partial<SoundPrefs> = { ...readStored() }
  if (typeof patch.enabled === 'boolean') next.enabled = patch.enabled
  if (patch.variant === null) delete next.variant
  else if (SOUND_VARIANTS.includes(patch.variant as SoundVariant)) next.variant = patch.variant as SoundVariant
  if (SOUND_VOLUMES.includes(patch.volume as SoundVolume)) next.volume = patch.volume
  return save(next)
}

export function soundPrefsVersion(): number {
  return version
}

export function subscribeSoundPrefs(fn: (p: SoundPrefs) => void): () => void {
  listeners.add(fn)
  return () => { listeners.delete(fn) }
}

export function toServerSoundPrefs(p: SoundPatch): ServerSoundPrefs {
  const out: ServerSoundPrefs = {}
  if (p.enabled !== undefined) out.sound_enabled = p.enabled
  if (p.variant !== undefined) out.sound_variant = p.variant
  if (p.volume !== undefined) out.sound_volume = p.volume
  return out
}

/**
 * Adopt the account's copy, read with a request that started at
 * `versionAtRequest`. Ignored when the person changed the setting on this
 * device meanwhile, and field by field when the server sent nothing valid
 * (an older backend without the columns). Only what the account actually
 * holds is stored: a person who never picked a style stays "follows the
 * brand" here too (`sound_variant_choice: null`), instead of having today's
 * brand sound written down as their choice. Returns whether anything changed.
 */
export function applyServerSoundPrefs(server: ServerSoundInput | null | undefined, versionAtRequest: number): boolean {
  if (!server || versionAtRequest !== version) return false
  const before = readStored()
  const next: Partial<SoundPrefs> = { ...before }
  if (typeof server.sound_enabled === 'boolean') next.enabled = server.sound_enabled
  if (SOUND_VOLUMES.includes(server.sound_volume as SoundVolume)) next.volume = server.sound_volume as SoundVolume
  if ('sound_variant_choice' in server) {
    const choice = server.sound_variant_choice
    if (choice === null) delete next.variant
    else if (SOUND_VARIANTS.includes(choice as SoundVariant)) next.variant = choice as SoundVariant
  }
  if (next.enabled === before.enabled && next.variant === before.variant && next.volume === before.volume) return false
  save(next)
  return true
}
