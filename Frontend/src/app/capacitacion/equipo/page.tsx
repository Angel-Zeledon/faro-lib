import type { Metadata } from 'next'
import { LearningTeam } from '@/components/learning/LearningTeam'

// A company's own data behind a sign-in: never indexed.
export const metadata: Metadata = { robots: { index: false, follow: false } }

export default function Page() {
  return <LearningTeam />
}
