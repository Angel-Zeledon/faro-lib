'use client'
import { useEffect } from 'react'
import { getPreferences } from '@/lib/api'
import { applyServerSoundPrefs, installSoundUnlock, soundPrefsVersion, startSoundPrefsSync } from '@/lib/sound'

/**
 * Brand sounds, once for the whole signed-in app (lib/sound):
 *  - listens for the first pointer/key press, the only moment a browser lets
 *    an AudioContext start, so an alert that arrives later can be heard;
 *  - pulls the account's sound preference into this browser, so turning sounds
 *    off on one device turns them off here too. The welcome (AppIntro) waits
 *    for this read — applied or failed — so the first sound after sign-in
 *    already follows the account; see lib/sound/welcome.ts.
 *
 * Renders nothing, never blocks, never toasts: a failed read keeps the
 * browser's own copy (or the default).
 */
export default function SoundBoot() {
  useEffect(() => installSoundUnlock(), [])

  useEffect(() => {
    const settled = startSoundPrefsSync()
    const asked = soundPrefsVersion()
    getPreferences({ silent: true, background: true })
      .then(prefs => { applyServerSoundPrefs(prefs, asked) })
      .catch(() => { /* keep the local copy */ })
      .finally(settled)
  }, [])

  return null
}
