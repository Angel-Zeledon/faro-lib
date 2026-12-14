// Search titles and descriptions of the public pages whose copy is not in a
// page catalogue of its own (the home page, the four subpages and the API
// reference). Both languages behind one interface, like LANDING: a page with
// no English title does not build. Titles stay under ~65 characters, the
// width a results page shows.
import type { Lang } from '@/i18n/translations'
import { pt } from './siteMeta.pt'
import type { SubpageKey } from '@/components/landing/subpagePaths'

export interface PageMeta { title: string; description: string }

export interface SiteMetaCopy {
  home: PageMeta & { keywords: string[]; imageAlt: string }
  subpages: Record<SubpageKey, PageMeta>
  developers: PageMeta
  /** The words on the link-preview card (/og-image.png, /og-image-en.png). */
  ogCard: {
    headline: [string, string, string]
    lead: string
    pill: string
    chartTitle: string
    chartRange: string
    history: string
    today: string
    forecast: string
  }
}

const es: SiteMetaCopy = {
  home: {
    title: 'StockAI: predicción de ventas con IA, producto por producto',
    description:
      'StockAI (Stock AI) pronostica la venta de cada producto: modelos de IA compiten sobre tu ' +
      'historial y se prueban contra tu pasado. Con ese pronóstico, sabes qué pedir.',
    keywords: [
      'predicción de ventas', 'pronóstico de ventas', 'pronóstico de demanda',
      'forecasting', 'demanda comprometida', 'escenarios de demanda', 'S&OP',
      'distribuidores', 'mayoristas', 'compras', 'quiebre de stock', 'Costa Rica', 'Latinoamérica',
    ],
    imageAlt: 'StockAI: predicción de ventas con IA, producto por producto',
  },
  subpages: {
    pricing: {
      title: 'Precios de StockAI: Gratis, Pro ($59) y Max ($199) al mes',
      description:
        'StockAI tiene un plan Gratis para siempre, Pro a $59 y Max a $199 al mes, y un plan Corporativo cotizado. ' +
        'El mismo motor de pronóstico en todos; la API y el servidor MCP desde Pro.',
    },
    how: {
      title: 'StockAI: cómo funciona, de tus ventas al pronóstico y a la compra',
      description:
        'Sube tus ventas en CSV o Excel: los modelos compiten por pronosticar cada producto y, con ese ' +
        'pronóstico, StockAI te dice qué pedir. Los pasos, la regla del semáforo y cada pantalla con capturas reales.',
    },
    faq: {
      title: 'StockAI preguntas frecuentes: datos, pronóstico y compra',
      description:
        'Qué datos necesitas, cómo se mide el pronóstico, cómo se compra StockAI, si sirve con varias bodegas, ' +
        'cómo aprende el plazo de cada proveedor y quién ve tus datos en StockAI.',
    },
    security: {
      title: 'StockAI seguridad: tus datos, permisos y borrado completo',
      description:
        'Cada empresa ve solo sus datos, permisos por rol, credenciales cifradas y borrado completo si te vas. ' +
        'Así cuida StockAI tus ventas y tu inventario.',
    },
    contact: {
      title: 'Contacto StockAI: WhatsApp, correo y teléfono',
      description:
        'Habla con el equipo de StockAI por WhatsApp, correo o teléfono, crea tu cuenta o prueba la aplicación ' +
        'sin registrarte, con datos de ejemplo.',
    },
  },
  developers: {
    title: 'StockAI API y servidor MCP para desarrolladores: documentación y ejemplos',
    description:
      'Conecta tu ERP, POS o sistema propio a StockAI con la API, o agrega StockAI como conector MCP en Claude, ' +
      'ChatGPT, Cursor o VS Code. Claves de lectura o escritura, límites y la referencia completa de endpoints y herramientas.',
  },
  ogCard: {
    headline: ['Predicción de ventas', 'con IA, producto', 'por producto.'],
    lead: 'Modelos que compiten sobre tu historial. Con ese pronóstico, sabes qué pedir.',
    pill: '6 modelos compiten por cada producto',
    chartTitle: 'Pronóstico por producto',
    chartRange: 'Rango probable',
    history: 'Historial',
    today: 'Hoy',
    forecast: 'Pronóstico',
  },
}

const en: SiteMetaCopy = {
  home: {
    title: 'StockAI: AI sales forecasting, product by product',
    description:
      'StockAI (Stock AI) forecasts the sales of every product: AI models compete on your ' +
      'history and are tested against your past. With that forecast, you know what to order.',
    keywords: [
      'sales forecasting', 'sales prediction', 'demand forecasting',
      'forecasting', 'committed demand', 'demand scenarios', 'S&OP',
      'distributors', 'wholesalers', 'purchasing', 'stockout', 'Costa Rica', 'Latin America',
    ],
    imageAlt: 'StockAI: AI sales forecasting, product by product',
  },
  subpages: {
    pricing: {
      title: 'StockAI pricing: Free, Pro ($59) and Max ($199) a month',
      description:
        'StockAI has a Free plan forever, Pro at $59 and Max at $199 a month, and a quoted Corporate plan. ' +
        'The same forecasting engine on all of them; the API and MCP server from Pro up.',
    },
    how: {
      title: 'How StockAI works: from your sales to the forecast and the order',
      description:
        'Upload your sales as CSV or Excel: the models compete to forecast every product and, with that ' +
        'forecast, StockAI tells you what to order. The steps, the stock signal rule and every screen with real screenshots.',
    },
    faq: {
      title: 'StockAI FAQ: your data, the forecast and buying StockAI',
      description:
        'What data you need, how the forecast is measured, how StockAI is bought, whether it works with several warehouses, ' +
        'how it learns each supplier’s lead time and who sees your data in StockAI.',
    },
    security: {
      title: 'StockAI security: your data, permissions and full deletion',
      description:
        'Each company sees only its own data, role-based permissions, encrypted credentials and full deletion ' +
        'if you leave. This is how StockAI looks after your sales and your inventory.',
    },
    contact: {
      title: 'Contact StockAI: WhatsApp, email and phone',
      description:
        'Talk to the StockAI team on WhatsApp, by email or by phone, create your account or try the app ' +
        'without signing up, with sample data.',
    },
  },
  developers: {
    title: 'StockAI API and MCP server for developers: documentation and examples',
    description:
      'Connect your ERP, POS or in-house system to StockAI with the API, or add StockAI as an MCP connector in Claude, ' +
      'ChatGPT, Cursor or VS Code. Read or write keys, limits and the full endpoint and tool reference.',
  },
  ogCard: {
    headline: ['AI sales', 'forecasting, product', 'by product.'],
    lead: 'Models that compete on your history. With that forecast, you know what to order.',
    pill: '6 models compete for every product',
    chartTitle: 'Forecast per product',
    chartRange: 'Likely range',
    history: 'History',
    today: 'Today',
    forecast: 'Forecast',
  },
}

export const SITE_META: Record<Lang, SiteMetaCopy> = { es, en, pt }
