// The public subpages' URLs. A plain module (no 'use client') so the server
// wrappers and StructuredData can read it too. app/robots.ts, app/sitemap.ts
// and deploy/Caddyfile.split list the same slugs.
export type SubpageKey = 'pricing' | 'how' | 'faq' | 'security' | 'contact'

export const SUBPAGE_PATHS: Record<SubpageKey, string> = {
  pricing: '/precios',
  how: '/como-funciona',
  faq: '/preguntas-frecuentes',
  security: '/seguridad',
  contact: '/contacto',
}

// The "keep reading" order at the foot of a subpage. Contacto is not reading:
// every page already ends on the contact band.
export const SUBPAGE_ORDER: SubpageKey[] = ['how', 'pricing', 'faq', 'security']
