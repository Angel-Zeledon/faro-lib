// Where the training site lives, for server code (metadata, sitemap, robots).
// learning.stockai.es in production (NEXT_PUBLIC_LEARNING_URL, baked at build
// time); on a single-domain install or local dev, the site's own origin.
import { SITE_URL } from '@/lib/siteUrls'

export const LEARNING_ORIGIN = (process.env.NEXT_PUBLIC_LEARNING_URL || SITE_URL).replace(/\/+$/, '')

/** The training pages a search engine may index, in order of importance. */
export const LEARNING_INDEXED_PATHS = ['/capacitacion', '/capacitacion/examen', '/capacitacion/certificado']

/** A link to the training site from the landing or the app: absolute when it
 *  has its own origin, relative (same deployment) when it does not. */
export function learningHref(path = '/capacitacion'): string {
  const origin = (process.env.NEXT_PUBLIC_LEARNING_URL || '').replace(/\/+$/, '')
  return `${origin}${path}`
}
