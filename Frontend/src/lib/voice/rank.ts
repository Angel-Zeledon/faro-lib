/**
 * STUB — to be replaced by the real module from `feat/voice-vintent` at merge.
 *
 * Keeps the first `max` elements in DOM order; the real module ranks them by
 * relevance to the utterance. Signature per `./contract.ts`.
 */
import { MAX_LLM_ELEMENTS, type UiElement } from './contract'

export function rankForLlm(_utterance: string, elements: UiElement[], max: number = MAX_LLM_ELEMENTS): UiElement[] {
  return elements.filter(e => !e.d).slice(0, max)
}
