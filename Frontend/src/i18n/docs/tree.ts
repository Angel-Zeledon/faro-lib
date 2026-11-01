// The help center's map: sections, pages, their order and their URLs. A plain
// module (no 'use client', no copy) so the route, the sitemap and the search
// index can all read it. Slugs are Spanish, like every other public URL on the
// landing, and they are permanent: a slug is a link somebody has shared.
//
// Every page lives at /docs/<section>/<page>, except a section with a single
// page, which lives at /docs/<section> (Novedades).

export const DOCS_BASE = '/docs'

export const DOC_TREE = [
  // The order is the app's own menu (components/layout/navItems.ts): first
  // steps, then one section per area of the app in the order the sidebar shows
  // it, one page per screen; reference material below. Each screen is
  // explained once (2026-10-31): the older "Uso diario" / "Análisis" pages
  // were folded into the screen pages, and their URLs redirect (moved.json).
  {
    slug: 'primeros-pasos',
    pages: ['que-es-stockai', 'crear-tu-cuenta', 'subir-tus-ventas', 'tu-primera-orden', 'instalar-la-app'],
  },
  {
    slug: 'tutorial-compras',
    pages: ['panel-de-compras', 'pedidos', 'aprobaciones', 'proveedores', 'scorecard', 'condiciones-comerciales', 'mensajes'],
  },
  {
    slug: 'tutorial-inventario',
    pages: ['inventario', 'conteo-fisico', 'configurar-inventario', 'sincronizacion'],
  },
  {
    slug: 'tutorial-datos-y-analisis',
    pages: ['mis-ventas', 'archivos', 'pronosticos', 'precision', 'escenarios', 'impacto', 'historial', 'plan-de-demanda', 'consenso', 'asistente'],
  },
  {
    slug: 'asistente',
    pages: ['asistente-por-whatsapp', 'privacidad-del-asistente'],
  },
  {
    slug: 'tutorial-administracion',
    pages: ['configuracion', 'mi-cuenta', 'facturacion', 'usuarios', 'organizacion', 'modelo-ia', 'reportes-programados', 'alertas-diarias', 'automatizacion', 'pantalla-api', 'instalacion', 'actividad'],
  },
  {
    slug: 'administracion',
    pages: ['limites-del-plan'],
  },
  {
    slug: 'tutorial-acceso-y-portales',
    pages: ['iniciar-sesion', 'probar-sin-registrarte', 'recuperar-contrasena', 'portal-del-proveedor', 'portal-del-cliente', 'aprobar-por-enlace'],
  },
  // ── Reference ──
  {
    slug: 'conceptos',
    pages: ['semaforo', 'punto-de-reorden', 'stock-de-seguridad', 'tiempo-de-entrega-aprendido', 'como-compiten-los-modelos', 'granularidad', 'en-camino'],
  },
  {
    slug: 'solucion-de-problemas',
    pages: ['archivo-rechazado', 'sin-datos', 'cuenta-y-acceso'],
  },
  {
    slug: 'api-paso-a-paso',
    pages: ['empezar', 'claves-y-autenticacion', 'limites-y-errores', 'sandbox-y-versiones', 'catalogo-e-inventario', 'pronosticos-y-sesiones', 'pedidos-y-proveedores', 'sincronizacion-y-archivos', 'webhooks', 'mcp', 'clientes-sdk', 'automatizaciones-sin-codigo'],
  },
  {
    slug: 'integraciones',
    pages: ['api', 'fuentes-sql', 'whatsapp', 'correo'],
  },
  {
    slug: 'novedades',
    pages: [],
  },
] as const

type Tree = typeof DOC_TREE
export type DocSectionSlug = Tree[number]['slug']

/** The page ids of one section: `<section>/<page>`, or `<section>` alone for a
 *  single-page section. */
export type DocPageIdOf<S extends DocSectionSlug> =
  Extract<Tree[number], { slug: S }>['pages'] extends readonly []
    ? S
    : `${S}/${Extract<Tree[number], { slug: S }>['pages'][number]}`

export type DocPageId = { [S in DocSectionSlug]: DocPageIdOf<S> }[DocSectionSlug]

/** Every page in reading order — the order of the sidebar and of prev/next. */
export const DOC_ORDER: DocPageId[] = DOC_TREE.flatMap(s =>
  s.pages.length === 0 ? [s.slug as DocPageId] : s.pages.map(p => `${s.slug}/${p}` as DocPageId),
)

export function docHref(id: DocPageId): string {
  return `${DOCS_BASE}/${id}`
}

export function sectionOf(id: DocPageId): DocSectionSlug {
  return id.split('/')[0] as DocSectionSlug
}

export function isDocPageId(s: string): s is DocPageId {
  return (DOC_ORDER as string[]).includes(s)
}
