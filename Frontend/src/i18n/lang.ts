/**
 * The interface languages, and the narrower set long-form content exists in.
 *
 * The interface (translations.ts, the landing) is in Spanish, English and
 * Brazilian Portuguese. The help center and the legal pages are only in
 * Spanish and English: legal text is not machine-translated (the Spanish
 * version is the binding one), and the help center is the next batch. A
 * Portuguese reader of either gets the SPANISH version — the closer language —
 * and the type below makes every such place say so, instead of indexing a
 * `Record<'es' | 'en', …>` with 'pt' and getting `undefined`.
 */
import type { Lang } from './translations'

export const LANGS: readonly Lang[] = ['es', 'en', 'pt']

export function isLang(v: unknown): v is Lang {
  return v === 'es' || v === 'en' || v === 'pt'
}

/** The language a one-button switcher moves to: ES → EN → PT → ES. */
export function nextLang(lang: Lang): Lang {
  return LANGS[(LANGS.indexOf(lang) + 1) % LANGS.length]
}

/** Languages the help center and the legal pages are written in. */
export type ContentLang = 'es' | 'en'

/** The content language to show a reader of `lang`: Portuguese reads Spanish. */
export function contentLang(lang: Lang): ContentLang {
  return lang === 'en' ? 'en' : 'es'
}

/** The short label each language is offered under in a switcher. */
export const LANG_LABEL: Record<Lang, string> = { es: 'ES', en: 'EN', pt: 'PT' }

/** The language's own name, for menus ("Português", not "Portuguese"). */
export const LANG_NAME: Record<Lang, string> = { es: 'Español', en: 'English', pt: 'Português' }
