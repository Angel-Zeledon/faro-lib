// The help center's own interface strings — the frame around the pages, not
// the pages. Both languages behind one interface, like LANDING: a missing
// translation does not build.
import type { ContentLang as Lang } from '@/i18n/lang'
import type { DocPageId, DocSectionSlug } from '@/i18n/docs/tree'

export interface DocsChromeCopy {
  home: string
  label: string
  title: string
  intro: string
  metaTitle: string
  /** Before a page's own title in its search title ("StockAI ayuda: …"). */
  metaPrefix: string
  sections: Record<DocSectionSlug, { title: string; blurb: string }>
  search: {
    open: string
    placeholder: string
    empty: string
    loading: string
    failed: string
    close: string
    results: string
  }
  onThisPage: string
  prev: string
  next: string
  menu: string
  closeMenu: string
  breadcrumb: string
  sidebarLabel: string
  popular: string
  popularPages: DocPageId[]
  manualTitle: string
  manualBody: string
  manualCta: string
  apiTitle: string
  apiBody: string
  apiCta: string
  openApp: string
  footerHead: string
  footerLinks: [string, string][]
  shotNote: string
}

export const DOCS_CHROME: Record<Lang, DocsChromeCopy> = {
  es: {
    home: 'Inicio',
    label: 'Centro de ayuda',
    title: 'Centro de ayuda de StockAI',
    intro:
      'Cómo usar StockAI de punta a punta: subir tus ventas, leer el pronóstico y el semáforo, generar y recibir órdenes de compra, ' +
      'y entender de dónde sale cada número que te mostramos.',
    metaTitle: 'StockAI centro de ayuda: guías de uso paso a paso',
    metaPrefix: 'StockAI ayuda: ',
    sections: {
      'primeros-pasos': { title: 'Primeros pasos', blurb: 'De cuenta nueva a tu primer semáforo y tu primera orden de compra.' },
      'tutorial-compras': { title: 'Compras', blurb: 'Cada pantalla de compras con todas sus opciones: panel, pedidos, aprobaciones, proveedores, condiciones y mensajes.' },
      'tutorial-inventario': { title: 'Inventario', blurb: 'Inventario, bodegas y traslados, conteo físico, reglas de inventario y sincronización de existencias.' },
      'tutorial-datos-y-analisis': { title: 'Datos y pronósticos', blurb: 'Cargar ventas y archivos, pronósticos, precisión, escenarios, impacto, historial, plan de demanda, consenso y el asistente.' },
      asistente: { title: 'Asistente IA', blurb: 'Usar StockAI hablando con el modo de voz, y qué datos lee el asistente y qué pasa con ellos.' },
      'tutorial-administracion': { title: 'Configuración', blurb: 'Cuenta, plan y pago, usuarios, organización, modelo de IA, reportes, alertas, automatización, API, instalación y actividad.' },
      administracion: { title: 'Planes y límites', blurb: 'Qué incluye cada plan y qué pasa al llegar a un tope.' },
      'tutorial-acceso-y-portales': { title: 'Acceso y portales', blurb: 'Entrar, probar sin registrarte, recuperar la contraseña y los portales de proveedor, cliente y aprobación.' },
      conceptos: { title: 'Conceptos', blurb: 'El semáforo, el punto de reorden, el stock de seguridad y cómo compiten los modelos.' },
      'solucion-de-problemas': { title: 'Solución de problemas', blurb: 'Qué significa cada aviso y qué hacer para resolverlo.' },
      'api-paso-a-paso': { title: 'API paso a paso', blurb: 'De la primera clave a cada grupo de endpoints, webhooks, MCP, clientes y automatizaciones sin código.' },
      integraciones: { title: 'Integraciones', blurb: 'API, Claude y ChatGPT, fuentes SQL, WhatsApp y correo. La API, el MCP y las alertas por WhatsApp empiezan en el plan Pro.' },
      novedades: { title: 'Novedades', blurb: 'Lo que cambió en StockAI, de lo más reciente a lo más antiguo.' },
    },
    search: {
      open: 'Buscar en la ayuda',
      placeholder: 'Busca una pantalla, un aviso o un concepto…',
      empty: 'Nada coincide con esa búsqueda. Prueba con otra palabra, por ejemplo «semáforo» o «recibir».',
      loading: 'Cargando el índice…',
      failed: 'No se pudo cargar el índice de búsqueda. Recarga la página para intentarlo de nuevo.',
      close: 'Cerrar la búsqueda',
      results: 'Resultados',
    },
    onThisPage: 'En esta página',
    prev: 'Anterior',
    next: 'Siguiente',
    menu: 'Secciones de la ayuda',
    closeMenu: 'Cerrar las secciones',
    breadcrumb: 'Ruta de navegación',
    sidebarLabel: 'Secciones de la documentación',
    popular: 'Lo más consultado',
    popularPages: ['conceptos/semaforo', 'primeros-pasos/subir-tus-ventas', 'tutorial-compras/pedidos', 'solucion-de-problemas/sin-datos'],
    manualTitle: 'Manual en PDF',
    manualBody: 'La guía pantalla por pantalla, para imprimir o leer sin conexión.',
    manualCta: 'Descargar el manual',
    apiTitle: 'Referencia de la API',
    apiBody: 'Cada endpoint con ejemplos, para conectar tu ERP o tu sistema propio.',
    apiCta: 'Abrir la referencia',
    openApp: 'Abrir StockAI',
    footerHead: 'Ayuda',
    footerLinks: [
      ['/docs', 'Centro de ayuda'],
      ['/docs/primeros-pasos/que-es-stockai', 'Primeros pasos'],
      ['/docs/conceptos/semaforo', 'El semáforo'],
      ['/docs/solucion-de-problemas/archivo-rechazado', 'Solución de problemas'],
      ['/desarrolladores', 'API para desarrolladores'],
    ],
    shotNote: 'Captura de la pantalla real',
  },
  en: {
    home: 'Home',
    label: 'Help center',
    title: 'StockAI help center',
    intro:
      'How to use StockAI end to end: upload your sales, read the forecast and the stock signal, create and receive purchase orders, ' +
      'and understand where every number we show you comes from.',
    metaTitle: 'StockAI help center: step-by-step guides',
    metaPrefix: 'StockAI help: ',
    sections: {
      'primeros-pasos': { title: 'Getting started', blurb: 'From a new account to your first stock signal and your first purchase order.' },
      'tutorial-compras': { title: 'Purchasing', blurb: 'Every purchasing screen with all its options: dashboard, orders, approvals, suppliers, terms and messages.' },
      'tutorial-inventario': { title: 'Inventory', blurb: 'Inventory, warehouses and transfers, stock count, inventory rules and stock sync.' },
      'tutorial-datos-y-analisis': { title: 'Data and forecasts', blurb: 'Loading sales and files, forecasts, accuracy, scenarios, impact, history, demand plan, consensus and the assistant.' },
      asistente: { title: 'AI assistant', blurb: 'Using StockAI by talking with voice mode, and which data the assistant reads and what happens to it.' },
      'tutorial-administracion': { title: 'Settings', blurb: 'Account, plan and payment, users, organization, AI model, reports, alerts, automation, API, installation and activity.' },
      administracion: { title: 'Plans and limits', blurb: 'What each plan includes and what happens when you reach a ceiling.' },
      'tutorial-acceso-y-portales': { title: 'Access and portals', blurb: 'Signing in, trying without signing up, recovering the password and the supplier, customer and approval portals.' },
      conceptos: { title: 'Concepts', blurb: 'The stock signal, the reorder point, safety stock and how the models compete.' },
      'solucion-de-problemas': { title: 'Troubleshooting', blurb: 'What each notice means and what to do about it.' },
      'api-paso-a-paso': { title: 'API step by step', blurb: 'From the first key to every endpoint group, webhooks, MCP, clients and no-code automations.' },
      integraciones: { title: 'Integrations', blurb: 'API, Claude and ChatGPT, SQL sources, WhatsApp and email. The API, MCP and WhatsApp alerts start on the Pro plan.' },
      novedades: { title: "What's new", blurb: 'What changed in StockAI, newest first.' },
    },
    search: {
      open: 'Search the help center',
      placeholder: 'Search for a screen, a notice or a concept…',
      empty: 'Nothing matches that search. Try another word, for example "signal" or "receive".',
      loading: 'Loading the index…',
      failed: 'The search index could not be loaded. Reload the page to try again.',
      close: 'Close search',
      results: 'Results',
    },
    onThisPage: 'On this page',
    prev: 'Previous',
    next: 'Next',
    menu: 'Help sections',
    closeMenu: 'Close the sections',
    breadcrumb: 'Breadcrumb',
    sidebarLabel: 'Documentation sections',
    popular: 'Most read',
    popularPages: ['conceptos/semaforo', 'primeros-pasos/subir-tus-ventas', 'tutorial-compras/pedidos', 'solucion-de-problemas/sin-datos'],
    manualTitle: 'PDF manual',
    manualBody: 'The screen-by-screen guide, to print or read offline.',
    manualCta: 'Download the manual',
    apiTitle: 'API reference',
    apiBody: 'Every endpoint with examples, to connect your ERP or your own system.',
    apiCta: 'Open the reference',
    openApp: 'Open StockAI',
    footerHead: 'Help',
    footerLinks: [
      ['/docs', 'Help center'],
      ['/docs/primeros-pasos/que-es-stockai', 'Getting started'],
      ['/docs/conceptos/semaforo', 'The stock signal'],
      ['/docs/solucion-de-problemas/archivo-rechazado', 'Troubleshooting'],
      ['/desarrolladores', 'Developer API'],
    ],
    shotNote: 'Screenshot of the real screen',
  },
}
