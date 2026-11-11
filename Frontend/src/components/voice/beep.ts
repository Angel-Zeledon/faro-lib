/**
 * Voice mode — the short, soft "I'm listening" chirp played when voice mode
 * is turned on (the microphone button, Ctrl+Shift+Space, the palette).
 * Synthesised with Web Audio: no audio file to ship or cache.
 *
 * Kept under 150 ms on purpose: the server recogniser's voice-activity
 * detector needs START_MS (150 ms) of sound to call it speech and
 * MIN_SPEECH_MS (300 ms) to keep a clip, so the chirp itself is never taken
 * for a command (and echo cancellation removes most of it anyway).
 */

let ctx: AudioContext | null = null

function context(): AudioContext | null {
  if (typeof window === 'undefined') return null
  if (ctx && ctx.state !== 'closed') return ctx
  const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext }
  const Ctx = w.AudioContext ?? w.webkitAudioContext
  if (!Ctx) return null
  try { ctx = new Ctx() } catch { ctx = null }
  return ctx
}

/** Two quick rising notes, quiet. Never throws; silent where audio is not
 *  available or the browser has not allowed it yet. */
export function playListeningBeep(): void {
  const ac = context()
  if (!ac) return
  try {
    if (ac.state === 'suspended') void ac.resume().catch(() => { /* stays silent */ })
    const start = ac.currentTime + 0.01
    const notes: [number, number][] = [[660, 0], [990, 0.055]]
    for (const [freq, offset] of notes) {
      const osc = ac.createOscillator()
      const gain = ac.createGain()
      osc.type = 'sine'
      osc.frequency.value = freq
      const t0 = start + offset
      gain.gain.setValueAtTime(0.0001, t0)
      gain.gain.exponentialRampToValueAtTime(0.06, t0 + 0.01)
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.05)
      osc.connect(gain)
      gain.connect(ac.destination)
      osc.start(t0)
      osc.stop(t0 + 0.055)
    }
  } catch { /* a chirp is a nicety; the panel already says it is listening */ }
}

/** Release the audio context (voice mode turned off). */
export function closeListeningBeep(): void {
  const ac = ctx
  ctx = null
  if (ac && ac.state !== 'closed') void ac.close().catch(() => { /* already closed */ })
}
