import type { Metadata } from 'next'
import { QUIZ } from '@/i18n/learningQuiz'
import { LEARNING_ORIGIN } from '@/lib/learningSite'

// The training site (learning.stockai.es serves these routes). Spanish
// metadata; the body follows the reader's language. Indexable, unlike the
// app (the root layout says noindex): the lessons and the exam are public.
// Pages that must not be found (a certificate, the team view) say so themselves.
export const metadata: Metadata = {
  metadataBase: new URL(LEARNING_ORIGIN),
  title: QUIZ.es.site.metaTitle,
  description: QUIZ.es.site.metaDesc,
  robots: { index: true, follow: true },
  alternates: { canonical: `${LEARNING_ORIGIN}/capacitacion` },
  openGraph: {
    title: QUIZ.es.site.metaTitle,
    description: QUIZ.es.site.metaDesc,
    url: `${LEARNING_ORIGIN}/capacitacion`,
    siteName: QUIZ.es.site.brand,
    type: 'website',
  },
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
