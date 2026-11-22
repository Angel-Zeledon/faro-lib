import type { Metadata } from 'next'
import { LearningCertificate } from '@/components/learning/LearningCertificate'
import { QUIZ } from '@/i18n/learningQuiz'
import { LEARNING_ORIGIN } from '@/lib/learningSite'

const S = QUIZ.es.site

export const metadata: Metadata = {
  title: S.lookupTitle,
  description: S.lookupLead,
  alternates: { canonical: `${LEARNING_ORIGIN}/capacitacion/certificado` },
}

export default function Page() {
  return <LearningCertificate />
}
