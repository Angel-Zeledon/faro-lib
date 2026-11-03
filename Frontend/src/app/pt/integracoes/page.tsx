import { IntegrationsPage } from '@/components/landing/ContentPages'
import { ContentStructuredData } from '@/components/landing/ContentStructuredData'
import { subpageMetadata } from '@/components/landing/subpageMetadata'
import { CONTENT_PATHS_PT } from '@/components/landing/sitePaths'
import { LANDING_CONTENT } from '@/i18n/landingContent'

// The Brazilian Portuguese version of a content page (the Spanish one is at
// CONTENT_PATHS.integrations). The body follows the language of the URL.
const PATH = CONTENT_PATHS_PT.integrations
const C = LANDING_CONTENT.pt.integrations

export const metadata = subpageMetadata(PATH, C.metaTitle, C.metaDesc)

export default function Page() {
  return (
    <>
      <ContentStructuredData path={PATH} name={C.label} description={C.metaDesc} />
      <IntegrationsPage />
    </>
  )
}
