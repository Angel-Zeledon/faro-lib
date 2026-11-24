import type { Metadata } from 'next'
import localFont from 'next/font/local'
import DevelopersPage from '@/app/desarrolladores/DevelopersPage'
import { JsonLd } from '@/components/landing/StructuredData'
import { subpageMetadata } from '@/components/landing/subpageMetadata'
import { DEVELOPERS_PATH, DEVELOPERS_PATH_EN, DEVELOPERS_PATH_PT, homePathFor } from '@/components/landing/sitePaths'
import { DEVELOPERS } from '@/i18n/developers'
import { SITE_META } from '@/i18n/siteMeta'
import type { Lang } from '@/i18n/translations'
import { SITE_URL } from '@/lib/siteUrls'

// The API reference's server side in either language: /desarrolladores
// (Spanish) and /en/developers (English). The page body is a client component
// that follows the language of the URL.

/** The code face for every sample on the page — a file of ours
 *  (src/fonts) like the brand face in app/layout.tsx, loaded only on these routes. */
const codeFont = localFont({
  src: [{ path: '../../fonts/jetbrains-mono-latin.woff2', weight: '400 700', style: 'normal' }],
  variable: '--font-code',
  display: 'swap',
  declarations: [{ prop: 'unicode-range', value: 'U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD' }],
})

const pathOf = (lang: Lang) => (lang === 'en' ? DEVELOPERS_PATH_EN : lang === 'pt' ? DEVELOPERS_PATH_PT : DEVELOPERS_PATH)

export function developersMetadata(lang: Lang): Metadata {
  const M = SITE_META[lang].developers
  return subpageMetadata(pathOf(lang), M.title, M.description)
}

export function DevelopersRoute({ lang }: { lang: Lang }) {
  const D = DEVELOPERS[lang]
  const url = `${SITE_URL}${pathOf(lang)}`
  return (
    <>
      <JsonLd
        graph={[
          {
            '@type': 'WebPage',
            '@id': `${url}#webpage`,
            url,
            name: D.title,
            description: D.intro,
            inLanguage: lang,
            isPartOf: { '@id': `${SITE_URL}/#website` },
          },
          {
            '@type': 'BreadcrumbList',
            itemListElement: [
              { '@type': 'ListItem', position: 1, name: D.home, item: `${SITE_URL}${homePathFor(lang)}` },
              { '@type': 'ListItem', position: 2, name: D.label, item: url },
            ],
          },
        ]}
      />
      <div className={codeFont.variable}>
        <DevelopersPage />
      </div>
    </>
  )
}
