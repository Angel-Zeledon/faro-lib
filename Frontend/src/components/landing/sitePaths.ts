// The public site's English URLs, and the one place that pairs every Spanish
// public URL with its English counterpart. A plain module (no 'use client') so
// the server wrappers, the sitemap, the app shell, the auth guard and the
// language switch all read the same map.
//
// The Spanish URLs are permanent (people have shared them) and stay exactly as
// they are; English lives under /en. Every map below is a `Record` over the
// same keys as its Spanish twin, so a page without an English counterpart does
// not compile. `npm run check:landing-routes` reads this file as text (every
// path is a quoted literal for that reason) and fails when an English path is
// duplicated, does not start with /en, or is missing from the sitemap, robots,
// the Caddy matcher or the page files.
//
// Not here on purpose: the signed-in app, the sign-in forms (/login, /signup,
// /prueba) and the links in messages (/proveedor/…, /aprobar/…). Those follow
// the user's own language setting, not the URL.
import type { Lang } from '@/i18n/translations'
import { SUBPAGE_PATHS, type SubpageKey } from '@/components/landing/subpagePaths'
import { LEGAL_HUB_PATH, LEGAL_PATHS, type LegalKey } from '@/components/landing/legalPaths'
import {
  CONTENT_PATHS, GUIDE_PATHS, INDUSTRIES_HUB_PATH, INDUSTRY_PATHS,
  LEARN_HUB_PATH, LEARN_PATHS,
  type ContentKey, type GuideKey, type IndustryKey, type LearnKey,
} from '@/components/landing/contentPaths'
import { DOC_ORDER, DOCS_BASE, type DocPageId } from '@/i18n/docs/tree'

export const EN_HOME_PATH = '/en'

export const DEVELOPERS_PATH = '/desarrolladores'

export const SUBPAGE_PATHS_EN: Record<SubpageKey, string> = {
  pricing: '/en/pricing',
  how: '/en/how-it-works',
  faq: '/en/faq',
  security: '/en/security',
  contact: '/en/contact',
}

export const DEVELOPERS_PATH_EN = '/en/developers'

export const INDUSTRIES_HUB_PATH_EN = '/en/industries'

export const INDUSTRY_SLUGS_EN: Record<IndustryKey, string> = {
  consumer: 'consumer-goods',
  hardware: 'hardware',
  pharmacy: 'pharmacy',
  autoparts: 'auto-parts',
  retail: 'retail',
}

export const INDUSTRY_PATHS_EN: Record<IndustryKey, string> = {
  consumer: '/en/industries/consumer-goods',
  hardware: '/en/industries/hardware',
  pharmacy: '/en/industries/pharmacy',
  autoparts: '/en/industries/auto-parts',
  retail: '/en/industries/retail',
}

export const CONTENT_PATHS_EN: Record<ContentKey, string> = {
  excel: '/en/stockai-vs-excel',
  method: '/en/how-it-is-calculated',
  integrations: '/en/integrations',
  changelog: '/en/whats-new',
}

export const GUIDE_PATHS_EN: Record<GuideKey, string> = {
  about: '/en/what-is-stockai',
  distributors: '/en/inventory-software-for-distributors',
  reorderPoint: '/en/how-to-calculate-the-reorder-point',
  safetyStock: '/en/safety-stock',
  forecast: '/en/demand-forecasting-for-purchasing',
}

export const LEARN_HUB_PATH_EN = '/en/learn'

export const LEARN_SLUGS_EN: Record<LearnKey, string> = {
  series: 'what-is-a-time-series',
  accuracy: 'how-a-forecast-is-measured',
  models: 'the-models-explained',
  intermittent: 'intermittent-demand',
  uncertainty: 'the-forecast-range',
  buying: 'from-forecast-to-purchase',
}

export const LEARN_PATHS_EN: Record<LearnKey, string> = {
  series: '/en/learn/what-is-a-time-series',
  accuracy: '/en/learn/how-a-forecast-is-measured',
  models: '/en/learn/the-models-explained',
  intermittent: '/en/learn/intermittent-demand',
  uncertainty: '/en/learn/the-forecast-range',
  buying: '/en/learn/from-forecast-to-purchase',
}

export const LEGAL_PATHS_EN: Record<LegalKey, string> = {
  privacy: '/en/privacy',
  terms: '/en/terms',
  cookies: '/en/cookies',
  notice: '/en/legal-notice',
  acceptableUse: '/en/acceptable-use',
  dpa: '/en/data-processing',
  ai: '/en/ai',
  disclosure: '/en/responsible-disclosure',
  accessibility: '/en/accessibility',
  commercial: '/en/commercial-terms',
  license: '/en/license',
}

export const LEGAL_HUB_PATH_EN = '/en/legal'

export const DOCS_BASE_EN = '/en/docs'

// The help center's English page ids, one per Spanish id: the URL is
// /en/docs/<id>. A section with a single page keeps a single segment.
export const DOC_IDS_EN: Record<DocPageId, string> = {
  'primeros-pasos/que-es-stockai': 'getting-started/what-is-stockai',
  'primeros-pasos/crear-tu-cuenta': 'getting-started/create-your-account',
  'primeros-pasos/subir-tus-ventas': 'getting-started/upload-your-sales',
  'primeros-pasos/tu-primera-orden': 'getting-started/your-first-order',
  'primeros-pasos/instalar-la-app': 'getting-started/install-the-app',
  'conceptos/semaforo': 'concepts/stock-signal',
  'conceptos/punto-de-reorden': 'concepts/reorder-point',
  'conceptos/stock-de-seguridad': 'concepts/safety-stock',
  'conceptos/tiempo-de-entrega-aprendido': 'concepts/learned-lead-time',
  'conceptos/como-compiten-los-modelos': 'concepts/how-the-models-compete',
  'conceptos/granularidad': 'concepts/granularity',
  'conceptos/en-camino': 'concepts/in-transit',
  'asistente/modo-de-voz': 'assistant/voice-mode',
  'asistente/privacidad-del-asistente': 'assistant/assistant-privacy',
  'administracion/limites-del-plan': 'administration/plan-limits',
  'integraciones/api': 'integrations/api',
  'integraciones/claude-y-chatgpt': 'integrations/claude-and-chatgpt',
  'integraciones/fuentes-sql': 'integrations/sql-sources',
  'integraciones/whatsapp': 'integrations/whatsapp',
  'integraciones/correo': 'integrations/email',
  'tutorial-compras/panel-de-compras': 'tutorial-purchasing/purchasing-dashboard',
  'tutorial-compras/pedidos': 'tutorial-purchasing/orders',
  'tutorial-compras/aprobaciones': 'tutorial-purchasing/approvals',
  'tutorial-compras/proveedores': 'tutorial-purchasing/suppliers',
  'tutorial-compras/scorecard': 'tutorial-purchasing/scorecard',
  'tutorial-compras/condiciones-comerciales': 'tutorial-purchasing/commercial-terms',
  'tutorial-compras/mensajes': 'tutorial-purchasing/messages',
  'tutorial-inventario/inventario': 'tutorial-inventory/inventory',
  'tutorial-inventario/conteo-fisico': 'tutorial-inventory/stock-count',
  'tutorial-inventario/configurar-inventario': 'tutorial-inventory/inventory-rules',
  'tutorial-inventario/sincronizacion': 'tutorial-inventory/stock-sync',
  'tutorial-datos-y-analisis/mis-ventas': 'tutorial-data-and-analysis/my-sales',
  'tutorial-datos-y-analisis/archivos': 'tutorial-data-and-analysis/files',
  'tutorial-datos-y-analisis/pronosticos': 'tutorial-data-and-analysis/forecasts',
  'tutorial-datos-y-analisis/precision': 'tutorial-data-and-analysis/accuracy',
  'tutorial-datos-y-analisis/plan-de-demanda': 'tutorial-data-and-analysis/demand-plan',
  'tutorial-datos-y-analisis/consenso': 'tutorial-data-and-analysis/consensus',
  'tutorial-datos-y-analisis/escenarios': 'tutorial-data-and-analysis/scenarios',
  'tutorial-datos-y-analisis/impacto': 'tutorial-data-and-analysis/impact',
  'tutorial-datos-y-analisis/historial': 'tutorial-data-and-analysis/history',
  'tutorial-datos-y-analisis/asistente': 'tutorial-data-and-analysis/assistant',
  'tutorial-administracion/configuracion': 'tutorial-administration/settings',
  'tutorial-administracion/mi-cuenta': 'tutorial-administration/my-account',
  'tutorial-administracion/usuarios': 'tutorial-administration/users',
  'tutorial-administracion/organizacion': 'tutorial-administration/organization',
  'tutorial-administracion/modelo-ia': 'tutorial-administration/ai-model',
  'tutorial-administracion/reportes-programados': 'tutorial-administration/scheduled-reports',
  'tutorial-administracion/automatizacion': 'tutorial-administration/automation',
  'tutorial-administracion/pantalla-api': 'tutorial-administration/api-screen',
  'tutorial-administracion/alertas-diarias': 'tutorial-administration/daily-alerts',
  'tutorial-administracion/instalacion': 'tutorial-administration/installation',
  'tutorial-administracion/actividad': 'tutorial-administration/activity',
  'tutorial-acceso-y-portales/iniciar-sesion': 'tutorial-access-and-portals/sign-in',
  'tutorial-acceso-y-portales/probar-sin-registrarte': 'tutorial-access-and-portals/try-without-signing-up',
  'tutorial-acceso-y-portales/recuperar-contrasena': 'tutorial-access-and-portals/recover-password',
  'tutorial-acceso-y-portales/portal-del-proveedor': 'tutorial-access-and-portals/supplier-portal',
  'tutorial-acceso-y-portales/portal-del-cliente': 'tutorial-access-and-portals/customer-portal',
  'tutorial-acceso-y-portales/aprobar-por-enlace': 'tutorial-access-and-portals/approve-by-link',
  'api-paso-a-paso/empezar': 'api-step-by-step/getting-started',
  'api-paso-a-paso/claves-y-autenticacion': 'api-step-by-step/keys-and-authentication',
  'api-paso-a-paso/limites-y-errores': 'api-step-by-step/limits-and-errors',
  'api-paso-a-paso/sandbox-y-versiones': 'api-step-by-step/sandbox-and-versions',
  'api-paso-a-paso/catalogo-e-inventario': 'api-step-by-step/catalogue-and-inventory',
  'api-paso-a-paso/pronosticos-y-sesiones': 'api-step-by-step/forecasts-and-sessions',
  'api-paso-a-paso/pedidos-y-proveedores': 'api-step-by-step/orders-and-suppliers',
  'api-paso-a-paso/sincronizacion-y-archivos': 'api-step-by-step/sync-and-files',
  'api-paso-a-paso/webhooks': 'api-step-by-step/webhooks',
  'api-paso-a-paso/mcp': 'api-step-by-step/mcp',
  'api-paso-a-paso/clientes-sdk': 'api-step-by-step/sdk-clients',
  'api-paso-a-paso/automatizaciones-sin-codigo': 'api-step-by-step/no-code-automations',
  'solucion-de-problemas/archivo-rechazado': 'troubleshooting/rejected-file',
  'solucion-de-problemas/sin-datos': 'troubleshooting/no-data',
  'solucion-de-problemas/cuenta-y-acceso': 'troubleshooting/account-and-access',
  'novedades': 'whats-new',
}

// ── Brazilian Portuguese (2026-11-03) ───────────────────────────────────────
// The commercial pages only, under /pt with Brazilian slugs. The legal pages
// and the help center have no Portuguese version (legal text is not
// machine-translated; the help center is the next batch): a link to them from
// a /pt page goes to the Spanish page, the closer language.

export const PT_HOME_PATH = '/pt'

export const SUBPAGE_PATHS_PT: Record<SubpageKey, string> = {
  pricing: '/pt/precos',
  how: '/pt/como-funciona',
  faq: '/pt/perguntas-frequentes',
  security: '/pt/seguranca',
  contact: '/pt/contato',
}

export const DEVELOPERS_PATH_PT = '/pt/desenvolvedores'

export const INDUSTRIES_HUB_PATH_PT = '/pt/setores'

export const INDUSTRY_SLUGS_PT: Record<IndustryKey, string> = {
  consumer: 'bens-de-consumo',
  hardware: 'ferragens',
  pharmacy: 'farmacia',
  autoparts: 'autopecas',
  retail: 'varejo',
}

export const INDUSTRY_PATHS_PT: Record<IndustryKey, string> = {
  consumer: '/pt/setores/bens-de-consumo',
  hardware: '/pt/setores/ferragens',
  pharmacy: '/pt/setores/farmacia',
  autoparts: '/pt/setores/autopecas',
  retail: '/pt/setores/varejo',
}

export const CONTENT_PATHS_PT: Record<ContentKey, string> = {
  excel: '/pt/stockai-vs-excel',
  method: '/pt/como-e-calculado',
  integrations: '/pt/integracoes',
  changelog: '/pt/novidades',
}

export const GUIDE_PATHS_PT: Record<GuideKey, string> = {
  about: '/pt/o-que-e-stockai',
  distributors: '/pt/software-de-estoque-para-distribuidores',
  reorderPoint: '/pt/como-calcular-o-ponto-de-pedido',
  safetyStock: '/pt/estoque-de-seguranca',
  forecast: '/pt/previsao-de-demanda-para-compras',
}

export const LEARN_HUB_PATH_PT = '/pt/aprenda'

export const LEARN_SLUGS_PT: Record<LearnKey, string> = {
  series: 'o-que-e-uma-serie-temporal',
  accuracy: 'como-se-mede-uma-previsao',
  models: 'os-modelos-explicados',
  intermittent: 'demanda-intermitente',
  uncertainty: 'a-faixa-da-previsao',
  buying: 'da-previsao-a-compra',
}

export const LEARN_PATHS_PT: Record<LearnKey, string> = {
  series: '/pt/aprenda/o-que-e-uma-serie-temporal',
  accuracy: '/pt/aprenda/como-se-mede-uma-previsao',
  models: '/pt/aprenda/os-modelos-explicados',
  intermittent: '/pt/aprenda/demanda-intermitente',
  uncertainty: '/pt/aprenda/a-faixa-da-previsao',
  buying: '/pt/aprenda/da-previsao-a-compra',
}

/** The home page of the public site in `lang`. */
export function homePathFor(lang: Lang): string {
  return lang === 'en' ? EN_HOME_PATH : lang === 'pt' ? PT_HOME_PATH : '/'
}

/** A help-center page's URL in either language. */
export function docHrefFor(id: DocPageId, lang: Lang): string {
  return lang === 'en' ? `${DOCS_BASE_EN}/${DOC_IDS_EN[id]}` : `${DOCS_BASE}/${id}`
}

/** The Spanish page id behind an English one, or null. */
export function docIdFromEn(enId: string): DocPageId | null {
  return DOC_ORDER.find(id => DOC_IDS_EN[id] === enId) ?? null
}

const keysOf = <K extends string>(r: Record<K, string>) => Object.keys(r) as K[]

/** Every public page as a [Spanish, English] pair, help center included. */
export const ROUTE_PAIRS: readonly (readonly [string, string])[] = [
  ['/', EN_HOME_PATH],
  ...keysOf(SUBPAGE_PATHS).map(k => [SUBPAGE_PATHS[k], SUBPAGE_PATHS_EN[k]] as const),
  [DEVELOPERS_PATH, DEVELOPERS_PATH_EN],
  [INDUSTRIES_HUB_PATH, INDUSTRIES_HUB_PATH_EN],
  ...keysOf(INDUSTRY_PATHS).map(k => [INDUSTRY_PATHS[k], INDUSTRY_PATHS_EN[k]] as const),
  ...keysOf(CONTENT_PATHS).map(k => [CONTENT_PATHS[k], CONTENT_PATHS_EN[k]] as const),
  ...keysOf(GUIDE_PATHS).map(k => [GUIDE_PATHS[k], GUIDE_PATHS_EN[k]] as const),
  [LEARN_HUB_PATH, LEARN_HUB_PATH_EN],
  ...keysOf(LEARN_PATHS).map(k => [LEARN_PATHS[k], LEARN_PATHS_EN[k]] as const),
  ...keysOf(LEGAL_PATHS).map(k => [LEGAL_PATHS[k], LEGAL_PATHS_EN[k]] as const),
  [LEGAL_HUB_PATH, LEGAL_HUB_PATH_EN],
  [DOCS_BASE, DOCS_BASE_EN],
  ...DOC_ORDER.map(id => [`${DOCS_BASE}/${id}`, docHrefFor(id, 'en')] as const),
]

const ES_TO_EN = new Map(ROUTE_PAIRS.map(([es, en]) => [es, en]))
const EN_TO_ES = new Map(ROUTE_PAIRS.map(([es, en]) => [en, es]))

/** The pages that have a Portuguese version, as [Spanish, Portuguese] pairs. */
export const PT_ROUTE_PAIRS: readonly (readonly [string, string])[] = [
  ['/', PT_HOME_PATH],
  ...keysOf(SUBPAGE_PATHS).map(k => [SUBPAGE_PATHS[k], SUBPAGE_PATHS_PT[k]] as const),
  [DEVELOPERS_PATH, DEVELOPERS_PATH_PT],
  [INDUSTRIES_HUB_PATH, INDUSTRIES_HUB_PATH_PT],
  ...keysOf(INDUSTRY_PATHS).map(k => [INDUSTRY_PATHS[k], INDUSTRY_PATHS_PT[k]] as const),
  ...keysOf(CONTENT_PATHS).map(k => [CONTENT_PATHS[k], CONTENT_PATHS_PT[k]] as const),
  ...keysOf(GUIDE_PATHS).map(k => [GUIDE_PATHS[k], GUIDE_PATHS_PT[k]] as const),
  [LEARN_HUB_PATH, LEARN_HUB_PATH_PT],
  ...keysOf(LEARN_PATHS).map(k => [LEARN_PATHS[k], LEARN_PATHS_PT[k]] as const),
]

const ES_TO_PT = new Map(PT_ROUTE_PAIRS.map(([es, pt]) => [es, pt]))
const PT_TO_ES = new Map(PT_ROUTE_PAIRS.map(([es, pt]) => [pt, es]))

/** Every English public URL, for the app shell and the auth guard. */
export const EN_PUBLIC_PATHS: string[] = ROUTE_PAIRS.map(([, en]) => en)

/** Every Portuguese public URL, for the app shell and the auth guard. */
export const PT_PUBLIC_PATHS: string[] = PT_ROUTE_PAIRS.map(([, pt]) => pt)

/** True for /en and anything below it. */
export function isEnglishPath(pathname: string): boolean {
  return pathname === EN_HOME_PATH || pathname.startsWith(`${EN_HOME_PATH}/`)
}

/** True for /pt and anything below it. */
export function isPortuguesePath(pathname: string): boolean {
  return pathname === PT_HOME_PATH || pathname.startsWith(`${PT_HOME_PATH}/`)
}

/** The language a public URL is written in, from its prefix alone. */
export function langOfSitePath(pathname: string): Lang {
  return isEnglishPath(pathname) ? 'en' : isPortuguesePath(pathname) ? 'pt' : 'es'
}

/**
 * The language a public page is written in, decided by its URL alone; null for
 * anything that is not a page of the public site (the app, the sign-in forms),
 * which follows the user's own setting instead.
 */
export function siteLangOfPath(pathname: string): Lang | null {
  if (EN_TO_ES.has(pathname)) return 'en'
  if (PT_TO_ES.has(pathname)) return 'pt'
  if (ES_TO_EN.has(pathname)) return 'es'
  return null
}

/** The Spanish page behind any public URL, or null for a non-site path. */
function spanishOf(pathname: string): string | null {
  if (ES_TO_EN.has(pathname)) return pathname
  return EN_TO_ES.get(pathname) ?? PT_TO_ES.get(pathname) ?? null
}

/**
 * The same page in `lang`: the path the language switch goes to. Null when the
 * page has no version in that language (a legal page or the help center in
 * Portuguese) or the path is not a public page at all.
 */
export function counterpartPath(pathname: string, lang: Lang): string | null {
  const es = spanishOf(pathname)
  if (es === null) return null
  if (lang === 'es') return es
  return (lang === 'en' ? ES_TO_EN : ES_TO_PT).get(es) ?? null
}

/** Every language version of a public page, for hreflang (pt only where it exists). */
export function alternatesOf(pathname: string): { es: string; en: string; pt?: string } | null {
  const es = spanishOf(pathname)
  if (es === null) return null
  const en = ES_TO_EN.get(es)
  if (en === undefined) return null
  const pt = ES_TO_PT.get(es)
  return pt === undefined ? { es, en } : { es, en, pt }
}

const APP_URL = (process.env.NEXT_PUBLIC_APP_URL || '').replace(/\/+$/, '')

// The sign-in forms a visitor reaches from the public site. An English page
// tells them which language to open in with ?lang=en, because on a split
// deployment the app is another origin and cannot read the landing's storage.
const APP_ENTRY_PATHS = ['/login', '/signup', '/prueba']

/**
 * A link as it must appear on a page in `lang`. On English pages a Spanish
 * public path (catalogue copy is written with the Spanish slugs) becomes its
 * English counterpart, keeping any #anchor or ?query, and a link into the
 * app's sign-in forms carries lang=en. Spanish pages get every href unchanged.
 */
export function localizeHref(href: string, lang: Lang): string {
  if (lang === 'es') return href
  let origin = ''
  let rest = href
  if (APP_URL && href.startsWith(APP_URL)) {
    origin = APP_URL
    rest = href.slice(APP_URL.length) || '/'
  } else if (!href.startsWith('/') || href.startsWith('//')) {
    return href
  }
  const cut = rest.search(/[?#]/)
  const path = cut === -1 ? rest : rest.slice(0, cut)
  const suffix = cut === -1 ? '' : rest.slice(cut)
  if (APP_ENTRY_PATHS.includes(path)) {
    if (/[?&]lang=/.test(suffix)) return href
    const [query, hash = ''] = suffix.split('#')
    const q = query ? `${query}&lang=${lang}` : `?lang=${lang}`
    return `${origin}${path}${q}${hash ? `#${hash}` : ''}`
  }
  if (origin) return href
  // A Portuguese page links the Spanish version of a page that has no
  // Portuguese one (legal, help center): the closer language.
  const target = (lang === 'en' ? ES_TO_EN : ES_TO_PT).get(path || '/')
  return target !== undefined ? `${target}${suffix}` : href
}
