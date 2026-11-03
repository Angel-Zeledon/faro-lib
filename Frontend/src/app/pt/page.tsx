import { LandingHome, homeMetadata } from '@/components/landing/homeRoute'

// /pt — the home page in Brazilian Portuguese (Spanish: /). Same page, same structured
// data, from the Brazilian Portuguese catalogue.
export const metadata = homeMetadata('pt')

export default function Home() {
  return <LandingHome lang="pt" />
}
