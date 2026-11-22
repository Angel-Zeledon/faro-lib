import type { Metadata } from 'next'
import { LearningCertificate } from '@/components/learning/LearningCertificate'
import { QUIZ } from '@/i18n/learningQuiz'

// A certificate's own title, so a link shared on LinkedIn or WhatsApp previews
// as "<name> — StockAI user certificate" instead of the site's generic one.
// Read on the server from the same public endpoint the page uses; any failure
// falls back to the generic title (the page itself still says what happened).
// Never indexed: these pages carry a person's name.
const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8010'

export async function generateMetadata({ params }: { params: { code: string } }): Promise<Metadata> {
  const S = QUIZ.es.site
  const base: Metadata = { robots: { index: false, follow: false } }
  try {
    const code = decodeURIComponent(params.code).trim().toUpperCase()
    const res = await fetch(`${BACKEND_URL}/api/v1/learning/certificates/${encodeURIComponent(code)}`, {
      next: { revalidate: 300 },
    })
    if (!res.ok) return { ...base, title: S.certHeading }
    const cert = (await res.json())?.data as { full_name?: string; score?: number; total?: number } | undefined
    if (!cert?.full_name) return { ...base, title: S.certHeading }
    const title = `${cert.full_name} — ${S.certHeading}`
    const description = `${cert.full_name} ${S.certBody} ${code}`
    return { ...base, title, description, openGraph: { title, description, type: 'website' } }
  } catch {
    return { ...base, title: S.certHeading }
  }
}

export default function Page({ params }: { params: { code: string } }) {
  return <LearningCertificate code={decodeURIComponent(params.code)} />
}
