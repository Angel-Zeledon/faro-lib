/**
 * Voice mode — the text matcher shared by the local resolver (localIntent.ts)
 * and the LLM pre-ranker (rank.ts). Pure: no DOM, no React, no imports beyond
 * types, so a plain Node script can exercise it (Frontend/tests/voice_intent.mjs).
 *
 * The question it answers is "how well does what the user said fit this
 * control?", tolerant of what speech recognition does to words: accents lost
 * or added, a verb said in another person ("aprueba" for the "Aprobar"
 * button), plurals, one wrong letter.
 */

/** One word of an utterance or a label. `n` is the folded form used for
 *  matching; `start`/`end` index the ORIGINAL text, so the words a user
 *  dictates can be typed back with their accents and case intact. */
export interface Tok { n: string; start: number; end: number; num?: number }

/** Lowercase and strip diacritics ("Sí" → "si", "ação" → "acao"). */
export function fold(s: string): string {
  return s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
}

// Letters/digits runs (Latin script: es/en/pt); a decimal number ("3.5",
// "3,5") stays one word. No `u` flag: the project compiles for ES5.
const WORD_SOURCE = '[A-Za-z0-9\u00C0-\u024F]+(?:[.,][0-9]+)*'

/**
 * Split text into folded words. Number words ("diez", "twenty five", "dois")
 * become digits when a `numbers` table is given, so "escribe diez" and the
 * label "10 unidades" meet.
 */
export function tokenize(text: string, numbers?: Readonly<Record<string, number>>): Tok[] {
  const out: Tok[] = []
  const word = new RegExp(WORD_SOURCE, 'g')
  for (let m = word.exec(text); m; m = word.exec(text)) {
    const n = fold(m[0]).replace(/,/g, '.')
    out.push({ n, start: m.index, end: m.index + m[0].length })
  }
  return numbers ? combineNumbers(out, numbers) : out
}

const CONNECTORS = new Set(['y', 'e', 'and'])

function combineNumbers(toks: Tok[], numbers: Readonly<Record<string, number>>): Tok[] {
  const valueOf = (t: Tok): number | undefined => {
    if (/^\d+(\.\d+)?$/.test(t.n)) return Number(t.n)
    return Object.prototype.hasOwnProperty.call(numbers, t.n) ? numbers[t.n] : undefined
  }
  const out: Tok[] = []
  for (let i = 0; i < toks.length; i++) {
    const t = toks[i]
    const v = valueOf(t)
    if (v === undefined) { out.push(t); continue }
    // "veinte y cinco" / "twenty five" / "vinte e dois"
    if (v >= 20 && v < 100 && v % 10 === 0) {
      const a = toks[i + 1]
      const b = toks[i + 2]
      const unitAt = (x?: Tok) => {
        if (!x) return undefined
        const u = Object.prototype.hasOwnProperty.call(numbers, x.n) ? numbers[x.n] : undefined
        return u !== undefined && u >= 1 && u <= 9 ? u : undefined
      }
      const direct = unitAt(a)
      if (direct !== undefined) {
        out.push({ n: String(v + direct), start: t.start, end: a.end, num: v + direct }); i += 1; continue
      }
      if (a && CONNECTORS.has(a.n)) {
        const u = unitAt(b)
        if (u !== undefined) {
          out.push({ n: String(v + u), start: t.start, end: b.end, num: v + u }); i += 2; continue
        }
      }
    }
    out.push({ n: String(v), start: t.start, end: t.end, num: v })
  }
  return out
}

/** Folded words of a phrase, joined by one space — the canonical form every
 *  vocabulary phrase is compared in. */
export function phraseKey(text: string): string {
  return tokenize(text).map(t => t.n).join(' ')
}

// ── Stemming ────────────────────────────────────────────────────────────────
// Deliberately crude and shared by es/en/pt: it only has to make the forms a
// user says meet the form a label shows ("aprueba"/"Aprobar", "pedidos"/
// "Pedido", "approving"/"Approve"). Both sides go through it, so an odd stem
// is harmless as long as it is the same odd stem. Participles ("aprobadas")
// are NOT reduced to the verb: the tab "Aprobadas" is not the "Aprobar" button.
const ENDINGS = [
  'amente', 'mente', 'aciones', 'iciones', 'acoes', 'acion', 'icion', 'acao',
  'ando', 'iendo', 'endo',
  'ing', 'ed', 'ar', 'er', 'ir', 'es', 'as', 'os', 's', 'a', 'e', 'o',
]

export function stem(word: string): string {
  if (word.length <= 3 || /\d/.test(word)) return word
  // Spanish stem-changing verbs: "aprueba" → "aproba", "cierra" → "cerra".
  let w = word.replace(/ue/g, 'o').replace(/ie/g, 'e')
  for (const e of ENDINGS) {
    if (w.length - e.length >= 3 && w.endsWith(e)) { w = w.slice(0, -e.length); break }
  }
  return w
}

/** Optimal-string-alignment distance (Damerau-Levenshtein with adjacent
 *  transpositions), cut off above `max` to stay cheap. */
export function editDistance(a: string, b: string, max = 2): number {
  if (a === b) return 0
  if (Math.abs(a.length - b.length) > max) return max + 1
  const rows: number[][] = []
  for (let i = 0; i <= a.length; i++) {
    rows.push(new Array(b.length + 1).fill(0))
    rows[i][0] = i
  }
  for (let j = 0; j <= b.length; j++) rows[0][j] = j
  for (let i = 1; i <= a.length; i++) {
    let rowMin = Infinity
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1
      let v = Math.min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        v = Math.min(v, rows[i - 2][j - 2] + 1)
      }
      rows[i][j] = v
      if (v < rowMin) rowMin = v
    }
    if (rowMin > max) return max + 1
  }
  return rows[a.length][b.length]
}

/** How alike two folded words are, 0..1. */
export function wordSimilarity(q: string, c: string): number {
  if (q === c) return 1
  const qNum = /^\d/.test(q)
  const cNum = /^\d/.test(c)
  if (qNum || cNum) {
    // "1" vs "1l", "500" vs "500g": a number said against a measured label.
    if (qNum && cNum && (c.startsWith(q) || q.startsWith(c)) && /^\d+(\.\d+)?$/.test(q.length < c.length ? q : c)) {
      const rest = (q.length < c.length ? c : q).replace(/^\d+(\.\d+)?/, '')
      return /^[a-z]{1,3}$/.test(rest) ? 0.85 : 0
    }
    return 0
  }
  const sq = stem(q)
  const sc = stem(c)
  if (sq === sc && sq.length >= 3) return 0.85
  const short = q.length <= c.length ? q : c
  const long = q.length <= c.length ? c : q
  let best = 0
  if (short.length >= 3 && long.startsWith(short)) best = 0.55 + 0.3 * (short.length / long.length)
  if (Math.min(q.length, c.length) >= 4) {
    const d = editDistance(q, c, 2)
    if (d === 1) best = Math.max(best, 0.75)
    else if (d === 2 && Math.min(q.length, c.length) >= 6) best = Math.max(best, 0.55)
    if (best < 0.7 && Math.min(sq.length, sc.length) >= 5 && editDistance(sq, sc, 1) === 1) best = Math.max(best, 0.7)
  }
  return best
}

/** A context match counts a little less than a name match: "aceite vegetal"
 *  should prefer a control NAMED Aceite Vegetal over an "Aprobar" button that
 *  merely sits under it, while "aprueba el aceite vegetal" still lands on that
 *  button because its name explains the verb. */
export const CONTEXT_WEIGHT = 0.85

/**
 * Score a candidate (its name words and context words) against the words the
 * user said, 0..1. Mostly "how much of what was said does this control
 * explain", partly "how much of the control's name was said".
 */
export function scoreWords(query: readonly string[], name: readonly string[], context: readonly string[] = []): number {
  if (query.length === 0 || (name.length === 0 && context.length === 0)) return 0
  let said = 0
  const nameHit = new Array(name.length).fill(0)
  for (const q of query) {
    let bn = 0
    for (let i = 0; i < name.length; i++) {
      const s = wordSimilarity(q, name[i])
      if (s > bn) bn = s
      if (s > nameHit[i]) nameHit[i] = s
    }
    let bc = 0
    for (const c of context) {
      const s = wordSimilarity(q, c) * CONTEXT_WEIGHT
      if (s > bc) bc = s
    }
    said += Math.max(bn, bc)
  }
  const queryCoverage = said / query.length
  const nameCoverage = name.length ? nameHit.reduce((a, b) => a + b, 0) / name.length : 0
  return 0.75 * queryCoverage + 0.25 * nameCoverage
}

/** Below this gap between the best and the second-best candidate the command
 *  is treated as ambiguous. */
export const AMBIGUITY_MARGIN = 0.12

/**
 * Turn a best score and the runner-up's into a confidence. A clear winner
 * keeps its score; two candidates within AMBIGUITY_MARGIN of each other pull
 * it down — at a dead tie to half — so the provider hands the command to the
 * LLM, which can ask "which one?" instead of guessing.
 */
export function confidenceFrom(top: number, second: number): number {
  const margin = Math.max(0, top - second)
  let conf = top
  if (margin < AMBIGUITY_MARGIN) conf *= 0.5 + 0.4 * (margin / AMBIGUITY_MARGIN)
  return Math.max(0, Math.min(1, conf))
}
