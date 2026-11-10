/**
 * Voice mode — the words the server transcription is biased towards.
 *
 * A generic recogniser fails on exactly what matters here: product, supplier
 * and screen names ("Arroz Diana", "Distribuidora Pérez", "Pronósticos").
 * /voice/transcribe takes up to MAX_HINTS of them, each at most HINT_MAX_CHARS,
 * and builds its prompt from them. Pure: the provider passes what scanUi()
 * found and the screens this role can see.
 *
 * Order is priority, because the list is capped: row/card contexts first
 * (product and supplier names — the hard words), then control names and
 * headings, then screen names. Duplicates are dropped ignoring case and
 * accents; a hint longer than the cap is cut at a word.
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
  for (const e of elements) add(e.n)
  for (const s of screens) add(s.n)
  return out
}
