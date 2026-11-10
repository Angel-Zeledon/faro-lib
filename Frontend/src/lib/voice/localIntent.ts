/**
 * STUB — to be replaced by the real module from `feat/voice-vintent` at merge.
 *
 * Understands only yes / no / stop and "ve a <pantalla>" (go to / vá para),
 * just enough for the voice UI to be exercised against the contract in
 * `./contract.ts`. Everything else returns null and goes to the LLM.
 */
import type { LocalResolution, UiElement, UiScreen, VoiceLang } from './contract'

const norm = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/[¿?¡!.,;:]/g, ' ').replace(/\s+/g, ' ').trim()

const YES = new Set(['si', 'sí', 'dale', 'confirmo', 'confirmar', 'yes', 'yeah', 'confirm', 'sim', 'confirma'])
const NO = new Set(['no', 'cancela', 'cancelar', 'cancel', 'nao', 'não'])
const STOP = new Set(['para', 'detente', 'stop', 'pare', 'parar'])
const GO = /^(?:ve a|ir a|abre|abrir|go to|open|va para|vai para|abra|abrir)\s+(?:la |el |los |las |the |a |o |as |os )?(.+)$/

export function resolveLocally(
  utterance: string, _lang: VoiceLang, _elements: UiElement[], screens: UiScreen[],
): LocalResolution | null {
  const u = norm(utterance)
  if (!u) return null
  if (YES.has(u)) return { steps: [], confidence: 1, answer: 'yes' }
  if (NO.has(u)) return { steps: [], confidence: 1, answer: 'no' }
  if (STOP.has(u)) return { steps: [], confidence: 1, stop: true }
  const m = GO.exec(u)
  if (m) {
    const target = m[1]
    const screen = screens.find(s => norm(s.n) === target)
      ?? screens.find(s => norm(s.n).includes(target))
    if (screen) return { steps: [{ op: 'navigate', path: screen.p }], confidence: 0.9 }
  }
  return null
}
