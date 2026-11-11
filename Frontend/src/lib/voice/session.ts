/**
 * Voice mode — the listening session and who listens (owner, 2026-11-11:
 * "lo de decir «stock» nunca sirvió; quítalo" — there is no wake word).
 *
 * The microphone button (also Ctrl+Shift+Space and "Modo de voz" in the
 * Ctrl+K palette) is the only way to start listening. From then on every
 * utterance is a command, until voice mode is turned off: the button again,
 * an off phrase ("para", "apaga la voz", "stop" — localIntent's `stop` list,
 * matched in every language). Silence never turns it off: the 30 s idle
 * switch-off was removed on the owner's word (2026-11-11, "no sirve").
 *
 * Pure: no DOM, no React, no clock of its own (`now` is passed in), so the
 * Node test (Frontend/tests/voice_session.mjs) drives it.
 */

/**
 * Who turns speech into text while voice mode is on (every server clip costs).
 *   · Server transcription configured, working and not over its day: the
 *     server. serverRecognition.ts uploads only the stretches its voice
 *     detector calls speech, never the room in between.
 *   · Otherwise the browser's own recogniser, when there is one (free).
 *   · Neither: nobody (voice mode cannot run here).
 * Voice mode off means nobody, whatever this says: the provider only asks
 * while it is on.
 */
export interface CaptureInput {
  browserRecogniser: boolean
  serverTranscription: boolean
}

export function captureEngine(i: CaptureInput): 'server' | 'browser' | null {
  if (i.serverTranscription) return 'server'
  if (i.browserRecogniser) return 'browser'
  return null
}
