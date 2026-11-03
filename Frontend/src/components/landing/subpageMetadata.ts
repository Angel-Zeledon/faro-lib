import type { Metadata } from 'next'
import { alternatesOf, langOfSitePath } from '@/components/landing/sitePaths'

// The link-preview card per language: the Spanish one says "Qué pedir hoy…",
// the English one "What to order today…".
// A Portuguese page shares the Spanish card until it has its own.
export const OG_IMAGE: Record<'es' | 'en', string> = { es: '/og-image.png', en: '/og-image-en.png' }
const OG_LOCALE = { es: 'es_LA', en: 'en_US', pt: 'pt_BR' } as const

// Search metadata for a public page. The language comes from the path: under
// /en it is the English page, anywhere else the Spanish one. Each page names
// itself as canonical and both language versions as hreflang alternates
// (x-default is the Spanish one, the primary market).
//
// `robots` opts the page back in: the root layout keeps every app route out of
// search, and a subpage that forgets this is invisible to the crawler it was
// built for.
export function subpageMetadata(path: string, title: string, description: string, imageAlt?: string): Metadata {
  const lang = langOfSitePath(path)
  const pair = alternatesOf(path)
  const image = OG_IMAGE[lang === 'en' ? 'en' : 'es']
  return {
    title: { absolute: title },
    description,
    alternates: {
      canonical: path,
      ...(pair ? { languages: { es: pair.es, en: pair.en, ...(pair.pt ? { pt: pair.pt } : {}), 'x-default': pair.es } } : {}),
    },
    robots: { index: true, follow: true },
    openGraph: {
      type: 'website',
      url: path,
      siteName: 'StockAI',
      title,
      description,
      locale: OG_LOCALE[lang],
      alternateLocale: (['es', 'en', 'pt'] as const).filter(l => l !== lang && (l !== 'pt' || pair?.pt)).map(l => OG_LOCALE[l]),
      images: [{ url: image, width: 1200, height: 630, alt: imageAlt ?? title }],
    },
    twitter: {
      card: 'summary_large_image',
      title,
      description,
      images: [image],
    },
  }
}
