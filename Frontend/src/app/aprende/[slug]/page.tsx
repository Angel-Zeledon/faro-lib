import { notFound } from 'next/navigation'
import { LearnChapterPage } from '@/components/landing/LearnPages'
import { ContentStructuredData } from '@/components/landing/ContentStructuredData'
import { subpageMetadata } from '@/components/landing/subpageMetadata'
import { LEARN_HUB_PATH, LEARN_ORDER, LEARN_PATHS, LEARN_SLUGS, type LearnKey } from '@/components/landing/contentPaths'
import { LEARN } from '@/i18n/landingLearn'

// One chapter of "Aprende" (Spanish). Only the slugs in LEARN_SLUGS exist;
// anything else is a 404, never a blank page.
export const dynamicParams = false

export function generateStaticParams() {
  return LEARN_ORDER.map(k => ({ slug: LEARN_SLUGS[k] }))
}

function keyFor(slug: string): LearnKey | null {
  return LEARN_ORDER.find(k => LEARN_SLUGS[k] === slug) ?? null
}

export function generateMetadata({ params }: { params: { slug: string } }) {
  const key = keyFor(params.slug)
  if (!key) return {}
  const C = LEARN.es.chapters[key]
  return subpageMetadata(LEARN_PATHS[key], C.metaTitle, C.metaDesc)
}

export default function Page({ params }: { params: { slug: string } }) {
  const key = keyFor(params.slug)
  if (!key) notFound()
  const C = LEARN.es.chapters[key]
  return (
    <>
      <ContentStructuredData
        path={LEARN_PATHS[key]}
        name={C.label}
        description={C.metaDesc}
        parent={{ path: LEARN_HUB_PATH, name: LEARN.es.hub.label }}
      />
      <LearnChapterPage chapter={key} />
    </>
  )
}
