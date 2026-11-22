// The landing's content pages: the industry pages and their hub, the Excel
// comparison, "how it is calculated", integrations and the changelog. A plain
// module (no 'use client') so the server wrappers, the sitemap, the app shell
// and the auth guard can all read it.
//
// Every URL here must ALSO appear in app/sitemap.ts, app/robots.ts and the
// `@landing` matcher of deploy/Caddyfile.split (anything not listed there is
// redirected to the app host). `npm run check:landing-routes` fails when one
// is missing; run it after adding a page.
import type { IndustryKey } from '@/i18n/landingContent'
import type { GuideKey } from '@/i18n/landingGuides'
import type { LearnKey } from '@/i18n/landingLearn'

export type { IndustryKey }
export type ContentKey = 'excel' | 'method' | 'integrations' | 'changelog'

export const INDUSTRIES_HUB_PATH = '/industrias'

export const INDUSTRY_SLUGS: Record<IndustryKey, string> = {
  consumer: 'consumo-masivo',
  hardware: 'ferreteria',
  pharmacy: 'farmacia',
  autoparts: 'autopartes',
  retail: 'retail',
}

export const INDUSTRY_ORDER: IndustryKey[] = ['consumer', 'hardware', 'pharmacy', 'autoparts', 'retail']

// Written out in full (not built from the slugs) so scripts/check-landing-routes.mjs
// can read them as plain text; the script also checks each ends in its slug.
export const INDUSTRY_PATHS: Record<IndustryKey, string> = {
  consumer: '/industrias/consumo-masivo',
  hardware: '/industrias/ferreteria',
  pharmacy: '/industrias/farmacia',
  autoparts: '/industrias/autopartes',
  retail: '/industrias/retail',
}

export const CONTENT_PATHS: Record<ContentKey, string> = {
  excel: '/stockai-vs-excel',
  method: '/como-se-calcula',
  integrations: '/integraciones',
  changelog: '/novedades',
}

export const CONTENT_ORDER: ContentKey[] = ['method', 'excel', 'integrations', 'changelog']

// The guides: long-form pages written for what a buyer types into a search
// box. Copy in i18n/landingGuides.ts; page body in GuidePages.tsx. Written out
// in full for the same reason as INDUSTRY_PATHS.
export type { GuideKey }

/** Order in the footer and in "more guides" lists. */
export const GUIDE_ORDER: GuideKey[] = ['about', 'distributors', 'reorderPoint', 'safetyStock', 'forecast']

export const GUIDE_PATHS: Record<GuideKey, string> = {
  about: '/que-es-stockai',
  distributors: '/software-de-inventario-para-distribuidores',
  reorderPoint: '/como-calcular-el-punto-de-reorden',
  safetyStock: '/stock-de-seguridad',
  forecast: '/pronostico-de-demanda-para-compras',
}

// "Aprende" (2026-11-21, owner's request): a guide for non-technical readers to
// the statistics behind the forecast, one chapter per URL under /aprende. Copy
// in i18n/landingLearn.ts; pages in LearnPages.tsx. Written out in full for
// the same reason as INDUSTRY_PATHS.
export type { LearnKey }

export const LEARN_HUB_PATH = '/aprende'

/** Reading order: each chapter builds on the one before. */
export const LEARN_ORDER: LearnKey[] = ['series', 'accuracy', 'models', 'intermittent', 'uncertainty', 'buying']

export const LEARN_SLUGS: Record<LearnKey, string> = {
  series: 'que-es-una-serie-de-tiempo',
  accuracy: 'como-se-mide-un-pronostico',
  models: 'los-modelos-explicados',
  intermittent: 'demanda-intermitente',
  uncertainty: 'el-rango-del-pronostico',
  buying: 'del-pronostico-a-la-compra',
}

export const LEARN_PATHS: Record<LearnKey, string> = {
  series: '/aprende/que-es-una-serie-de-tiempo',
  accuracy: '/aprende/como-se-mide-un-pronostico',
  models: '/aprende/los-modelos-explicados',
  intermittent: '/aprende/demanda-intermitente',
  uncertainty: '/aprende/el-rango-del-pronostico',
  buying: '/aprende/del-pronostico-a-la-compra',
}

// Every public content URL, for the sitemap, the shell and the auth guard.
export const CONTENT_PUBLIC_PATHS: string[] = [
  INDUSTRIES_HUB_PATH,
  ...INDUSTRY_ORDER.map(k => INDUSTRY_PATHS[k]),
  ...CONTENT_ORDER.map(k => CONTENT_PATHS[k]),
  ...GUIDE_ORDER.map(k => GUIDE_PATHS[k]),
  LEARN_HUB_PATH,
  ...LEARN_ORDER.map(k => LEARN_PATHS[k]),
]
