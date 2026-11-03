import { ContactPage } from '@/components/landing/Subpages'
import { SubpageStructuredData } from '@/components/landing/StructuredData'
import { subpageMetadata } from '@/components/landing/subpageMetadata'
import { SUBPAGE_PATHS_PT } from '@/components/landing/sitePaths'
import { SITE_META } from '@/i18n/siteMeta'

// Server wrapper: the page body is a client component (it follows the
// language of the URL and the visitor's theme), so its search metadata lives here.
// The same page in the other language: /contacto.
const M = SITE_META.pt.subpages.contact

export const metadata = subpageMetadata(SUBPAGE_PATHS_PT.contact, M.title, M.description)

export default function Page() {
  return (
    <>
      <SubpageStructuredData page="contact" lang="pt" />
      <ContactPage />
    </>
  )
}
