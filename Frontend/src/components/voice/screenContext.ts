/**
 * Voice mode — the DOM side of VoiceAskRequest.screen: picks what to read
 * (the open modal, else the page content the shell renders) and hands it to
 * the pure extractor in lib/voice/screenText.ts. Never throws: a question is
 * still worth asking without its screen.
 */
import { MAX_SCREEN_CHARS, type UiElement } from '@/lib/voice/contract'
import { buildScreenText, extractScreen, selectedFromElements, type ScreenNode } from '@/lib/voice/screenText'

const MODAL = '[role="dialog"][aria-modal="true"],[role="alertdialog"][aria-modal="true"],dialog[open]'

function readRoot(): Element | null {
  const modals = Array.from(document.querySelectorAll(MODAL)).filter(d => !d.closest('[data-voice-ui]'))
  const open = modals.filter(d => d.getClientRects().length > 0)
  if (open.length) return open[open.length - 1]
  return document.querySelector('.page-content') ?? document.querySelector('main') ?? document.body
}

/** Rendered at all: display:none and detached nodes have no boxes. Text
 *  scrolled out of view still counts — it is on the screen the user is on. */
function isVisible(node: ScreenNode): boolean {
  const el = node as unknown as Element
  if (typeof el.getClientRects !== 'function') return true
  if (el.getClientRects().length > 0) return true
  // display: contents draws its children without a box of its own.
  try { return getComputedStyle(el).display === 'contents' } catch { return false }
}

/** What the user is looking at, at most MAX_SCREEN_CHARS; '' when nothing
 *  could be read. `elements` is the scan already made for this command. */
export function readScreenText(elements: readonly UiElement[] = []): string {
  try {
    const root = readRoot()
    if (!root) return ''
    const snap = extractScreen(root as unknown as ScreenNode, { isVisible })
    for (const s of selectedFromElements(elements)) {
      if (snap.selected.length >= 4) break
      if (!snap.selected.includes(s)) snap.selected.push(s)
    }
    return buildScreenText(snap, MAX_SCREEN_CHARS)
  } catch {
    return ''
  }
}
