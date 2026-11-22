import { notFound } from 'next/navigation'
import { LearnChapterPage } from '@/components/landing/LearnPages'
import { ContentStructuredData } from '@/components/landing/ContentStructuredData'
import { subpageMetadata } from '@/components/landing/subpageMetadata'
import { LEARN_ORDER, type LearnKey } from '@/components/landing/contentPaths'
import { LEARN_HUB_PATH_PT, LEARN_PATHS_PT, LEARN_SLUGS_PT } from '@/components/landing/sitePaths'
import { LEARN } from '@/i18n/landingLearn'

// One chapter of "Aprende" (Portuguese). Only the slugs in LEARN_SLUGS_PT exist;
// anything else is a 404, never a blank page.
export const dynamicParams = false

export function generateStaticParams() {
  return LEARN_ORDER.map(k => ({ slug: LEARN_SLUGS_PT[k] }))
}

function keyFor(slug: string): LearnKey | null {
  return LEARN_ORDER.find(k => LEARN_SLUGS_PT[k] === slug) ?? null
}

export function generateMetadata({ params }: { params: { slug: string } }) {
  const key = keyFor(params.slug)
  if (!key) return {}
  const C = LEARN.pt.chapters[key]
  return subpageMetadata(LEARN_PATHS_PT[key], C.metaTitle, C.metaDesc)
}

export default function Page({ params }: { params: { slug: string } }) {
  const key = keyFor(params.slug)
  if (!key) notFound()
  const C = LEARN.pt.chapters[key]
  return (
    <>
      <ContentStructuredData
        path={LEARN_PATHS_PT[key]}
        name={C.label}
        description={C.metaDesc}
        parent={{ path: LEARN_HUB_PATH_PT, name: LEARN.pt.hub.label }}
      />
      <LearnChapterPage chapter={key} />
    </>
  )
}
