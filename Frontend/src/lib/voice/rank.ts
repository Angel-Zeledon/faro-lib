/**
 * Voice mode — which elements the LLM gets to see (step 4 of contract.ts).
 *
 * A busy screen has hundreds of controls; the model needs the few the user
 * was talking about plus enough of the rest to understand where it is. So:
 * the elements that match the utterance come first, by relevance, and the
 * remaining slots are filled with what is on screen (enabled before disabled,
 * visible before scrolled away), in screen order. Ties keep screen order, so
 * the same utterance on the same screen always sends the same list.
 *
 * When a modal is open, scanUi() returns only what is inside it, so every
 * element of an open dialog is already in `elements` and competes here alone.
 */
import { MAX_LLM_ELEMENTS, type UiElement, type VoiceLang } from './contract'
import { phraseKey, scoreWords } from './scorer'
import { contentWords } from './localIntent'

/** Matches below this are noise ("en" against "Enviar"). */
const RELEVANT = 0.3

const LANGS: VoiceLang[] = ['es', 'en', 'pt']

/** The utterance's words with articles dropped in all three languages: the
 *  ranker is not told the language and does not need to be. */
function queryWords(utterance: string): string[] {
  const sets = LANGS.map(l => new Set(contentWords(utterance, l)))
  const all = phraseKey(utterance).split(' ').filter(Boolean)
  // A word survives when at least one language does not call it an article.
  const kept = all.filter(w => sets.some(s => s.has(w)))
  return kept.length ? kept : all
}

export function rankForLlm(utterance: string, elements: UiElement[], max: number = MAX_LLM_ELEMENTS): UiElement[] {
  const limit = Math.max(0, Math.floor(max))
  if (limit === 0 || elements.length === 0) return []
  const q = queryWords(utterance ?? '')

  const scored = elements.map((el, idx) => {
    if (!q.length) return { el, idx, s: 0 }
    // Scored in each language's word form; the best reading counts.
    let s = 0
    for (const l of LANGS) {
      const v = scoreWords(q, contentWords(el.n, l), el.c ? contentWords(el.c, l) : [])
      if (v > s) s = v
      if (el.o?.length) {
        for (const o of el.o) {
          const ov = scoreWords(q, contentWords(o, l)) * 0.9
          if (ov > s) s = ov
        }
      }
    }
    return { el, idx, s }
  })

  const matched = scored
    .filter(e => e.s >= RELEVANT)
    .sort((a, b) => b.s - a.s || a.idx - b.idx)
  const taken = new Set(matched.slice(0, limit).map(e => e.idx))

  const tier = (el: UiElement) => (el.h === 1 ? 2 : 0) + (el.d === 1 ? 1 : 0)
  const rest = scored
    .filter(e => !taken.has(e.idx))
    .sort((a, b) => tier(a.el) - tier(b.el) || a.idx - b.idx)

  return [...matched.slice(0, limit), ...rest].slice(0, limit).map(e => e.el)
}
