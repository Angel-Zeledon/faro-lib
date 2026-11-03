import { IndustriesHubPage } from '@/components/landing/ContentPages'
import { ContentStructuredData } from '@/components/landing/ContentStructuredData'
import { subpageMetadata } from '@/components/landing/subpageMetadata'
import { INDUSTRIES_HUB_PATH_PT } from '@/components/landing/sitePaths'
import { LANDING_CONTENT } from '@/i18n/landingContent'

// /en/industries — the industries hub in Brazilian Portuguese (Spanish: /industrias).
const H = LANDING_CONTENT.pt.industries.hub

export const metadata = subpageMetadata(INDUSTRIES_HUB_PATH_PT, H.metaTitle, H.metaDesc)

export default function Page() {
  return (
    <>
      <ContentStructuredData path={INDUSTRIES_HUB_PATH_PT} name={H.label} description={H.metaDesc} />
      <IndustriesHubPage />
    </>
  )
}
