/**
 * The hands-on half of a lesson: real screenshots of the app to explore, guided
 * walkthroughs where the reader clicks on the screenshot as they would in the
 * app, simulators and exercises. One file per lesson and language
 * (./labs/<lang>/<key>.ts), loaded with the lesson.
 *
 * Screenshots are the help center's (Frontend/public/docs-img/<es|en>/<img>.png,
 * taken from the real app by scripts/docs-shots). Portuguese readers get the
 * Spanish capture, and the page says so. A rectangle is [x, y, width, height]
 * in PERCENT of the image, measured on that language's own image.
 */
import type { Lang } from '../translations'
import type { QuizKey, QuizQuestion } from '../learningQuiz'

export type Rect = [number, number, number, number]

export interface Shot {
  /** File name without extension. */
  img: string
  /** Pixels of the file, so the page does not jump while it loads. */
  size: [number, number]
  alt: string
}

/** A screenshot with numbered points; each opens its explanation. */
export interface TourLab {
  t: 'tour'
  title: string
  shot: Shot
  caption?: string
  points: { rect: Rect; label: string; text: string }[]
}

/** A plain screenshot with a caption. */
export interface ShotLab {
  t: 'shot'
  shot: Shot
  caption: string
}

/** A walkthrough: on each screenshot the reader clicks where they would click. */
export interface GuideLab {
  t: 'guide'
  title: string
  /** The situation and the goal, in one or two sentences. */
  goal: string
  steps: {
    shot: Shot
    /** What to do, without giving the spot away ("Open the reason of the first card"). */
    ask: string
    rect: Rect
    /** Shown after two misses. */
    hint: string
    /** What just happened and why it matters. */
    done: string
  }[]
  /** Shown at the end. */
  outcome: string
}

/** Put the steps in order. Written in the right order; shown shuffled. */
export interface OrderLab {
  t: 'order'
  title: string
  prompt: string
  items: string[]
  why: string
}

/** Pair each left item with its right one. Written paired; shown shuffled. */
export interface MatchLab {
  t: 'match'
  title: string
  prompt: string
  pairs: [string, string][]
  why: string
}

/** Put each item in its bucket. */
export interface SortLab {
  t: 'sort'
  title: string
  prompt: string
  buckets: string[]
  items: { text: string; bucket: number; why: string }[]
}

export type SimKey =
  | 'columns' | 'signal' | 'quantity' | 'stockLedger' | 'transfer' | 'suppliers' | 'reception'
  | 'approval' | 'roles' | 'assistant' | 'series' | 'intermittent' | 'uncertainty' | 'buying'

/** A simulator (components/learning/sims). `intro` says what to try. */
export interface SimLab {
  t: 'sim'
  sim: SimKey
  intro: string
  /** Things to try and what to notice. */
  tries: string[]
}

/** One question in the middle of a unit. First option = right. */
export interface CheckLab {
  t: 'check'
  question: QuizQuestion
}

export type Lab = TourLab | ShotLab | GuideLab | OrderLab | MatchLab | SortLab | SimLab | CheckLab

export interface LessonLabs {
  /** After the introduction: the screen the lesson is about. */
  intro: Lab[]
  /** Parallel to the lesson's `sections`: what goes under each one. */
  sections: Lab[][]
  /** The practice unit: guides, simulators and exercises. */
  practice: Lab[]
}

type Loader = () => Promise<{ labs: LessonLabs }>

const LOADERS: Record<Lang, Record<QuizKey, Loader>> = {
  es: {
    start: () => import('./labs/es/start'),
    today: () => import('./labs/es/today'),
    inventory: () => import('./labs/es/inventory'),
    warehouses: () => import('./labs/es/warehouses'),
    suppliers: () => import('./labs/es/suppliers'),
    orders: () => import('./labs/es/orders'),
    control: () => import('./labs/es/control'),
    forecast: () => import('./labs/es/forecast'),
    assistant: () => import('./labs/es/assistant'),
    team: () => import('./labs/es/team'),
    concepts: () => import('./labs/es/concepts'),
  },
  en: {
    start: () => import('./labs/en/start'),
    today: () => import('./labs/en/today'),
    inventory: () => import('./labs/en/inventory'),
    warehouses: () => import('./labs/en/warehouses'),
    suppliers: () => import('./labs/en/suppliers'),
    orders: () => import('./labs/en/orders'),
    control: () => import('./labs/en/control'),
    forecast: () => import('./labs/en/forecast'),
    assistant: () => import('./labs/en/assistant'),
    team: () => import('./labs/en/team'),
    concepts: () => import('./labs/en/concepts'),
  },
  pt: {
    start: () => import('./labs/pt/start'),
    today: () => import('./labs/pt/today'),
    inventory: () => import('./labs/pt/inventory'),
    warehouses: () => import('./labs/pt/warehouses'),
    suppliers: () => import('./labs/pt/suppliers'),
    orders: () => import('./labs/pt/orders'),
    control: () => import('./labs/pt/control'),
    forecast: () => import('./labs/pt/forecast'),
    assistant: () => import('./labs/pt/assistant'),
    team: () => import('./labs/pt/team'),
    concepts: () => import('./labs/pt/concepts'),
  },
}

export const loadLabs = (lang: Lang, key: QuizKey): Promise<LessonLabs> =>
  LOADERS[lang][key]().then(m => m.labs)
