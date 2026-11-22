import { LEARNING_INDEXED_PATHS, LEARNING_ORIGIN } from '@/lib/learningSite'

// learning.stockai.es/sitemap.xml (Caddy rewrites it here on that host): the
// training site's own sitemap, for its Search Console property. The landing's
// sitemap stays app/sitemap.ts. Certificates (people's names) and the team
// view are never listed.
export const dynamic = 'force-static'

export function GET() {
  const urls = LEARNING_INDEXED_PATHS.map((path, i) => [
    '  <url>',
    `    <loc>${LEARNING_ORIGIN}${path}</loc>`,
    '    <changefreq>monthly</changefreq>',
    `    <priority>${i === 0 ? '1.0' : '0.8'}</priority>`,
    '  </url>',
  ].join('\n')).join('\n')
  const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`
  return new Response(xml, { headers: { 'Content-Type': 'application/xml; charset=utf-8' } })
}
