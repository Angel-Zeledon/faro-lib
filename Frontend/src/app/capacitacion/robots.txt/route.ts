import { LEARNING_INDEXED_PATHS, LEARNING_ORIGIN } from '@/lib/learningSite'

// learning.stockai.es/robots.txt (Caddy rewrites it here on that host). The
// app's robots.ts keeps everything but the landing out; this host shows only
// the training pages, so those are open and the rest stays closed: a
// certificate page carries a person's name, the team view is a company's.
export const dynamic = 'force-static'

export function GET() {
  const lines = [
    'User-agent: *',
    ...LEARNING_INDEXED_PATHS.map(p => `Allow: ${p}$`),
    'Disallow: /',
    '',
    `Sitemap: ${LEARNING_ORIGIN}/sitemap.xml`,
    '',
  ]
  return new Response(lines.join('\n'), { headers: { 'Content-Type': 'text/plain; charset=utf-8' } })
}
