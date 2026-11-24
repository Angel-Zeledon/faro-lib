/**
 * The hands-on half of a lesson: real screenshots of the app to explore, guided
 * walkthroughs where the reader clicks on the screenshot as they would in the
 * app, simulators and exercises. One file per lesson (./labs/<key>.ts), loaded
 * with the lesson; each text is written once per language side by side, so the
 * three languages cannot drift in structure.
 *
 * Screenshots are the help center's (Frontend/public/docs-img/<es|en|pt>/<img>.png,
 * taken from the real app by scripts/docs-shots). A capture that does not exist
 * in Portuguese is the Spanish one, and the page says so. A rectangle is
 * [x, y, width, height] in PERCENT of the image, measured on that language's own
 * image; `pt` only where the Portuguese screen is laid out differently.
 */
import type { Lang } from '../translations'
import type { QuizKey, QuizQuestion } from '../learningQuiz'
import { SHOT_SIZES } from './shotSizes'
import { SIM_TASKS } from './simTasks'

// ── What a lesson file writes ───────────────────────────────────────────────

/** The same text in es, en, pt. */
export type Tri = readonly [string, string, string]
export type Rect = readonly [number, number, number, number]
export interface Spot { es: Rect; en: Rect; pt?: Rect }

export interface RawQuestion {
  q: Tri
  /** Three or four; the FIRST is the right one. */
  options: Tri[]
  why: Tri
}

export type SimKey =
  | 'columns' | 'signal' | 'quantity' | 'stockLedger' | 'transfer' | 'suppliers' | 'reception'
  | 'approval' | 'roles' | 'assistant' | 'series' | 'intermittent' | 'uncertainty' | 'buying'

export type RawLab =
  /** A screenshot with numbered points; each opens its explanation. */
  | { t: 'tour'; title: Tri; img: string; ptShot?: false; alt: Tri; points: { at: Spot; label: Tri; text: Tri }[] }
  /** A plain screenshot with a caption. */
  | { t: 'shot'; img: string; alt: Tri; caption: Tri }
  /** A walkthrough: on each screenshot the reader clicks where they would click. */
  | {
      t: 'guide'; title: Tri
      /** The situation and the goal. */
      goal: Tri
      steps: {
        img: string; alt: Tri
        /** What to do, without giving the spot away. */
        ask: Tri
        at: Spot
        /** Shown after two misses. */
        hint: Tri
        /** What just happened and why it matters. */
        done: Tri
      }[]
      outcome: Tri
    }
  /** Put the steps in order. Written in the right order; shown shuffled. */
  | { t: 'order'; title: Tri; prompt: Tri; items: Tri[]; why: Tri }
  /** Pair each left item with its right one. Written paired; shown shuffled. */
  | { t: 'match'; title: Tri; prompt: Tri; pairs: [Tri, Tri][]; why: Tri }
  /** Put each item in its bucket (index into `buckets`). */
  | { t: 'sort'; title: Tri; prompt: Tri; buckets: Tri[]; items: { text: Tri; bucket: number; why: Tri }[] }
  /** A simulator (components/learning/LearningSims); what to try is in simTasks.ts. */
  | { t: 'sim'; sim: SimKey }
  /** One question in the middle of a unit. */
  | { t: 'check'; question: RawQuestion }

export interface RawLabs {
  /** After the introduction: the screen the lesson is about. */
  intro: RawLab[]
  /** Parallel to the lesson's `sections`: what goes under each one. */
  sections: RawLab[][]
  /** The practice unit: guides, simulators and exercises. */
  practice: RawLab[]
}

// ── What the page renders: one language ─────────────────────────────────────

export interface Shot { src: string; width: number; height: number; alt: string; foreign: boolean }

export type Lab =
  | { t: 'tour'; title: string; shot: Shot; points: { rect: Rect; label: string; text: string }[] }
  | { t: 'shot'; shot: Shot; caption: string }
  | {
      t: 'guide'; title: string; goal: string; outcome: string
      steps: { shot: Shot; ask: string; rect: Rect; hint: string; done: string }[]
    }
  | { t: 'order'; title: string; prompt: string; items: string[]; why: string }
  | { t: 'match'; title: string; prompt: string; pairs: [string, string][]; why: string }
  | { t: 'sort'; title: string; prompt: string; buckets: string[]; items: { text: string; bucket: number; why: string }[] }
  | { t: 'sim'; sim: SimKey; intro: string; tries: string[] }
  | { t: 'check'; question: QuizQuestion }

export interface LessonLabs { intro: Lab[]; sections: Lab[][]; practice: Lab[] }

const INDEX: Record<Lang, 0 | 1 | 2> = { es: 0, en: 1, pt: 2 }

function resolve(raw: RawLab, lang: Lang): Lab {
  const i = INDEX[lang]
  const s = (x: Tri) => x[i]
  // The language of one capture: Portuguese only where it was taken.
  // A tour opts out (`ptShot: false`) when its point is not on that capture.
  const own = !(raw.t === 'tour' && raw.ptShot === false)
  const side = (img: string): 'es' | 'en' | 'pt' =>
    (lang === 'en' ? 'en' : lang === 'pt' && own && SHOT_SIZES[`pt/${img}`] ? 'pt' : 'es')
  const shot = (img: string, alt: Tri): Shot => {
    const l = side(img)
    const [width, height] = SHOT_SIZES[`${l}/${img}`] ?? [1440, 900]
    return { src: `/docs-img/${l}/${img}.png`, width, height, alt: s(alt), foreign: l !== lang }
  }
  const rect = (img: string, at: Spot): Rect => at[side(img)] ?? at.es
  switch (raw.t) {
    case 'tour':
      return {
        t: 'tour', title: s(raw.title), shot: shot(raw.img, raw.alt),
        points: raw.points.map(p => ({ rect: rect(raw.img, p.at), label: s(p.label), text: s(p.text) })),
      }
    case 'shot':
      return { t: 'shot', shot: shot(raw.img, raw.alt), caption: s(raw.caption) }
    case 'guide':
      return {
        t: 'guide', title: s(raw.title), goal: s(raw.goal), outcome: s(raw.outcome),
        steps: raw.steps.map(x => ({
          shot: shot(x.img, x.alt), ask: s(x.ask), rect: rect(x.img, x.at), hint: s(x.hint), done: s(x.done),
        })),
      }
    case 'order':
      return { t: 'order', title: s(raw.title), prompt: s(raw.prompt), items: raw.items.map(s), why: s(raw.why) }
    case 'match':
      return {
        t: 'match', title: s(raw.title), prompt: s(raw.prompt), why: s(raw.why),
        pairs: raw.pairs.map(([a, b]): [string, string] => [s(a), s(b)]),
      }
    case 'sort':
      return {
        t: 'sort', title: s(raw.title), prompt: s(raw.prompt), buckets: raw.buckets.map(s),
        items: raw.items.map(x => ({ text: s(x.text), bucket: x.bucket, why: s(x.why) })),
      }
    case 'sim':
      return { t: 'sim', sim: raw.sim, intro: s(SIM_TASKS[raw.sim].intro), tries: SIM_TASKS[raw.sim].tries.map(s) }
    case 'check':
      return {
        t: 'check',
        question: { q: s(raw.question.q), options: raw.question.options.map(s), why: s(raw.question.why) },
      }
  }
}

const LOADERS: Record<QuizKey, () => Promise<{ labs: RawLabs }>> = {
  start: () => import('./labs/start'),
  today: () => import('./labs/today'),
  inventory: () => import('./labs/inventory'),
  warehouses: () => import('./labs/warehouses'),
  suppliers: () => import('./labs/suppliers'),
  orders: () => import('./labs/orders'),
  control: () => import('./labs/control'),
  forecast: () => import('./labs/forecast'),
  assistant: () => import('./labs/assistant'),
  team: () => import('./labs/team'),
  concepts: () => import('./labs/concepts'),
}

export const loadLabs = (lang: Lang, key: QuizKey): Promise<LessonLabs> =>
  LOADERS[key]().then(({ labs }) => ({
    intro: labs.intro.map(l => resolve(l, lang)),
    sections: labs.sections.map(ls => ls.map(l => resolve(l, lang))),
    practice: labs.practice.map(l => resolve(l, lang)),
  }))
