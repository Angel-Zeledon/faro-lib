import { DevelopersRoute, developersMetadata } from '@/app/desarrolladores/developersRoute'

// /en/developers — the API reference in Brazilian Portuguese (Spanish: /desarrolladores).
export const metadata = developersMetadata('pt')

export default function Page() {
  return <DevelopersRoute lang="pt" />
}
