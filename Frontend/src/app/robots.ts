import type { MetadataRoute } from 'next'
import { SITE_URL } from '@/lib/siteUrls'

// Served as /robots.txt. Only the landing is meant to be found: every other
// route is the signed-in app (a crawler would only ever see its login redirect)
// or a sign-in form.
//
// An allow-list rather than a list of app routes to hide: the app gains screens
// and nobody will remember to come back here, and a new screen must not become
// crawlable by default. Google and Bing honour `$` and `*`, and the most
// specific rule wins, so `/` itself, the screenshots and the manual stay open
// under the blanket `Disallow: /`.
export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: '*',
      allow: [
        '/$', '/precios$', '/como-funciona$', '/preguntas-frecuentes$', '/seguridad$', '/contacto$', '/desarrolladores$', '/industrias$', '/industrias/consumo-masivo$', '/industrias/ferreteria$', '/industrias/farmacia$', '/industrias/autopartes$', '/industrias/retail$', '/stockai-vs-excel$', '/como-se-calcula$', '/que-es-stockai$', '/software-de-inventario-para-distribuidores$', '/como-calcular-el-punto-de-reorden$', '/stock-de-seguridad$', '/pronostico-de-demanda-para-compras$', '/aprende$', '/aprende/que-es-una-serie-de-tiempo$', '/aprende/como-se-mide-un-pronostico$', '/aprende/los-modelos-explicados$', '/aprende/demanda-intermitente$', '/aprende/el-rango-del-pronostico$', '/aprende/del-pronostico-a-la-compra$','/integraciones$', '/novedades$', '/privacidad$', '/terminos$', '/cookies$', '/aviso-legal$', '/legal$', '/uso-aceptable$', '/procesamiento-de-datos$', '/ia$', '/login$', '/signup$', '/prueba$', '/divulgacion-responsable$', '/accesibilidad$', '/condiciones-comerciales$', '/licencia$', '/.well-known/', '/google*.html$', '/docs',
        // The English site (components/landing/sitePaths.ts), page by page.
        '/en$', '/en/pricing$', '/en/how-it-works$', '/en/faq$', '/en/security$', '/en/contact$', '/en/developers$', '/en/industries$', '/en/industries/consumer-goods$', '/en/industries/hardware$', '/en/industries/pharmacy$', '/en/industries/auto-parts$', '/en/industries/retail$', '/en/stockai-vs-excel$', '/en/how-it-is-calculated$', '/en/integrations$', '/en/whats-new$', '/en/what-is-stockai$', '/en/inventory-software-for-distributors$', '/en/how-to-calculate-the-reorder-point$', '/en/safety-stock$', '/en/demand-forecasting-for-purchasing$', '/en/learn$', '/en/learn/what-is-a-time-series$', '/en/learn/how-a-forecast-is-measured$', '/en/learn/the-models-explained$', '/en/learn/intermittent-demand$', '/en/learn/the-forecast-range$', '/en/learn/from-forecast-to-purchase$', '/en/privacy$', '/en/terms$', '/en/cookies$', '/en/legal-notice$', '/en/acceptable-use$', '/en/data-processing$', '/en/ai$', '/en/responsible-disclosure$', '/en/accessibility$', '/en/commercial-terms$', '/en/license$', '/en/legal$', '/en/docs',
        // The Portuguese site (/pt): the commercial pages only.
        '/pt$', '/pt/precos$', '/pt/como-funciona$', '/pt/perguntas-frequentes$', '/pt/seguranca$', '/pt/contato$', '/pt/desenvolvedores$', '/pt/setores$', '/pt/setores/bens-de-consumo$', '/pt/setores/ferragens$', '/pt/setores/farmacia$', '/pt/setores/autopecas$', '/pt/setores/varejo$', '/pt/stockai-vs-excel$', '/pt/como-e-calculado$', '/pt/integracoes$', '/pt/novidades$', '/pt/o-que-e-stockai$', '/pt/software-de-estoque-para-distribuidores$', '/pt/como-calcular-o-ponto-de-pedido$', '/pt/estoque-de-seguranca$', '/pt/previsao-de-demanda-para-compras$', '/pt/aprenda$', '/pt/aprenda/o-que-e-uma-serie-temporal$', '/pt/aprenda/como-se-mede-uma-previsao$', '/pt/aprenda/os-modelos-explicados$', '/pt/aprenda/demanda-intermitente$', '/pt/aprenda/a-faixa-da-previsao$', '/pt/aprenda/da-previsao-a-compra$',
        '/sitemap.xml$', '/_next/', '/*.png', '/*.jpg', '/*.webp', '/*.svg', '/*.pdf',
        // The site icon: Google fetches it as a separate request and skips one the
        // robots file disallows, which is how an old icon outlives a rebrand.
        '/favicon.ico$', '/*.ico$', '/manifest.webmanifest$'],
      disallow: ['/'],
    },
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  }
}
