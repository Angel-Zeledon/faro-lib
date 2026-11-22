import type { Metadata } from 'next'
import { QUIZ } from '@/i18n/learningQuiz'

// The training site (learning.stockai.es serves these routes). Spanish
// metadata; the body follows the reader's language.
export const metadata: Metadata = {
  title: QUIZ.es.site.metaTitle,
  description: QUIZ.es.site.metaDesc,
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children
}
