import { LearnHubPage } from '@/components/landing/LearnPages'
import { ContentStructuredData } from '@/components/landing/ContentStructuredData'
import { subpageMetadata } from '@/components/landing/subpageMetadata'
import { LEARN_HUB_PATH_EN } from '@/components/landing/sitePaths'
import { LEARN } from '@/i18n/landingLearn'

// The English index of "Aprende": the statistics behind the forecast, for
// readers who are not technical. The body follows the language of the URL.
const H = LEARN.en.hub

export const metadata = subpageMetadata(LEARN_HUB_PATH_EN, H.metaTitle, H.metaDesc)

export default function Page() {
  return (
    <>
      <ContentStructuredData path={LEARN_HUB_PATH_EN} name={H.label} description={H.metaDesc} />
      <LearnHubPage />
    </>
  )
}
