import type { Metadata } from 'next'
import { LearningExam } from '@/components/learning/LearningExam'
import { QUIZ } from '@/i18n/learningQuiz'
import { LEARNING_ORIGIN } from '@/lib/learningSite'

const S = QUIZ.es.site

export const metadata: Metadata = {
  title: S.examTitle,
  description: S.examLead,
  alternates: { canonical: `${LEARNING_ORIGIN}/capacitacion/examen` },
}

export default function Page() {
  return <LearningExam />
}
