/**
 * Voice mode — the words the server transcription is biased towards.
 *
 * A generic recogniser fails on exactly what matters here: product, supplier
 * and screen names ("Arroz Diana", "Distribuidora Pérez", "Pronósticos").
 * /voice/transcribe takes up to MAX_HINTS of them, each at most HINT_MAX_CHARS,
 * and builds its prompt from them. Pure: the provider passes what scanUi()
 * found and the screens this role can see.
 *
 * Only the hard words: row/card contexts (product, supplier, order names) and
 * headings, then screen names. Control labels ("Cerrar sesión", "Editar",
 * "Política de cookies") are NOT sent: they are words a generic recogniser
 * already gets right, and a long list of them is what the model read back as a
 * "transcript" when a clip held no speech (owner, 2026-11-10). Duplicates are
 * dropped ignoring case and accents; a hint longer than the cap is cut at a
 * word.
 */
import { MAX_HINTS, type UiElement, type UiScreen } from './contract'

export const HINT_MAX_CHARS = 40

const fold = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim()

/** Trim to `max` characters, at the last space when there is one past the
 *  middle; never ends on a dangling separator. */
function cap(s: string, max: number): string {
  const clean = s.replace(/\s+/g, ' ').trim()
  if (clean.length <= max) return clean
  const head = clean.slice(0, max)
  const space = head.lastIndexOf(' ')
  return (space >= max / 2 ? head.slice(0, space) : head).replace(/[\s,;:·\-–—/]+$/, '')
}

/** Text that carries no word worth biasing towards: too short, or only
 *  digits, punctuation and symbols ("12", "—", "$ 1.200,00"). */
const meaningless = (s: string) => s.length < 2 || !/[a-z]{2}/.test(fold(s))

export function buildHints(
  elements: readonly UiElement[],
  screens: readonly UiScreen[] = [],
  max: number = MAX_HINTS,
): string[] {
  const out: string[] = []
  const seen = new Set<string>()
  const add = (raw: string | undefined) => {
    if (out.length >= max || typeof raw !== 'string') return
    const hint = cap(raw, HINT_MAX_CHARS)
    if (meaningless(hint)) return
    const key = fold(hint)
    if (seen.has(key)) return
    seen.add(key)
    out.push(hint)
  }
  for (const e of elements) add(e.c)
  for (const e of elements) if (e.k === 'heading') add(e.n)
  for (const s of screens) add(s.n)
  return out
}

/**
 * True when a "transcript" is our hint list read back — the model's known
 * failure on a clip with no clear speech. Three or more comma/period segments
 * that are exact hints (or half of them, with at least two) is the prompt, not
 * a person. The server checks the same; this is the second line.
 */
export function looksLikeHintEcho(text: string, hints: readonly string[]): boolean {
  const known = new Set(hints.map(fold))
  if (!known.size || !text) return false
  const segments = fold(text).split(/[,.;\n]+/).map(s => s.trim()).filter(Boolean)
  const hits = segments.filter(s => known.has(s)).length
  return hits >= 3 || (hits >= 2 && hits * 2 >= segments.length)
}
