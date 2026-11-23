/**
 * Loads the long form of a lesson in one language (see ./types.ts). Every pair
 * is named, so a missing translation is a compile error, and each lesson is its
 * own chunk.
 */
import type { Lang } from '../translations'
import type { QuizKey } from '../learningQuiz'
import type { LessonDepth } from './types'

type Loader = () => Promise<{ depth: LessonDepth }>

const LOADERS: Record<Lang, Record<QuizKey, Loader>> = {
  es: {
    start: () => import('./es/start'),
    today: () => import('./es/today'),
    inventory: () => import('./es/inventory'),
    warehouses: () => import('./es/warehouses'),
    suppliers: () => import('./es/suppliers'),
    orders: () => import('./es/orders'),
    control: () => import('./es/control'),
    forecast: () => import('./es/forecast'),
    assistant: () => import('./es/assistant'),
    team: () => import('./es/team'),
    concepts: () => import('./es/concepts'),
  },
  en: {
    start: () => import('./en/start'),
    today: () => import('./en/today'),
    inventory: () => import('./en/inventory'),
    warehouses: () => import('./en/warehouses'),
    suppliers: () => import('./en/suppliers'),
    orders: () => import('./en/orders'),
    control: () => import('./en/control'),
    forecast: () => import('./en/forecast'),
    assistant: () => import('./en/assistant'),
    team: () => import('./en/team'),
    concepts: () => import('./en/concepts'),
  },
  pt: {
    start: () => import('./pt/start'),
    today: () => import('./pt/today'),
    inventory: () => import('./pt/inventory'),
    warehouses: () => import('./pt/warehouses'),
    suppliers: () => import('./pt/suppliers'),
    orders: () => import('./pt/orders'),
    control: () => import('./pt/control'),
    forecast: () => import('./pt/forecast'),
    assistant: () => import('./pt/assistant'),
    team: () => import('./pt/team'),
    concepts: () => import('./pt/concepts'),
  },
}

const GLOSSARIES: Record<Lang, () => Promise<{ glossary: { term: string; def: string }[] }>> = {
  es: () => import('./es/glossary'),
  en: () => import('./en/glossary'),
  pt: () => import('./pt/glossary'),
}

export const loadDepth = (lang: Lang, key: QuizKey): Promise<LessonDepth> =>
  LOADERS[lang][key]().then(m => m.depth)

export const loadGlossary = (lang: Lang) => GLOSSARIES[lang]().then(m => m.glossary)
