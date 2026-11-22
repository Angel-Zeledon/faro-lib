import { LearningCertificate } from '@/components/learning/LearningCertificate'

export default function Page({ params }: { params: { code: string } }) {
  return <LearningCertificate code={decodeURIComponent(params.code)} />
}
