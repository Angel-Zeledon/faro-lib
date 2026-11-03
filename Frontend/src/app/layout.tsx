import type { Metadata, Viewport } from 'next'
import { headers } from 'next/headers'
import { Inter, Space_Grotesk } from 'next/font/google'
import './globals.css'
import ConditionalShell from '@/components/layout/ConditionalShell'
import { ThemeProvider } from '@/contexts/ThemeContext'
import { LanguageProvider } from '@/contexts/LanguageContext'
import { SITE_URL } from '@/lib/siteUrls'

/**
 * Rendered on the server, where the user's language is unknowable — it lives
 * in this browser's localStorage. So these are the *default* language's
 * strings (Spanish, matching `LanguageProvider`'s initial state), which is
 * also what a crawler in the primary market should see. `LanguageContext`
 * corrects the title and description after hydration for an English user;
 * the two must be kept in step with `app.title` / `app.description` in
 * `i18n/translations.ts`.
 */
export const metadata: Metadata = {
  // Resolves every relative URL in page metadata (og:image, canonical) against
  // the landing's public origin — see lib/siteUrls.ts.
  metadataBase: new URL(SITE_URL),
  title: 'StockAI — Predicción de ventas con IA',
  description: 'Predicción de ventas por producto con inteligencia artificial, para distribuidores, mayoristas y fabricantes',
  applicationName: 'StockAI',
  // Declared by hand, at paths that did not exist before the rebrand. Search
  // engines refetch an icon when its URL changes, not when the file behind the
  // same URL does, so the old mark kept showing in results for weeks. Sizes are
  // multiples of 48 (Google's rule for the result-page icon); the SVG scales to
  // any density. /favicon.ico stays for browsers that ask for it by default.
  icons: {
    icon: [
      { url: '/brand/favicon-48.png', sizes: '48x48', type: 'image/png' },
      { url: '/brand/favicon-96.png', sizes: '96x96', type: 'image/png' },
      { url: '/brand/favicon-192.png', sizes: '192x192', type: 'image/png' },
      { url: '/brand/icon-512.svg', type: 'image/svg+xml' },
      { url: '/favicon.ico', sizes: '48x48' },
    ],
  },
  // The link preview of EVERY route that does not set its own (the app and its
  // sign-in form included). Without these a chat or social app that unfurls
  // `app.stockai.es` has no image to show and falls back to whatever icon it
  // cached the first time it saw the site, which is how an old logo outlives a
  // rebrand. Pages with their own `openGraph` (the landing) replace this whole.
  openGraph: {
    type: 'website',
    siteName: 'StockAI',
    title: 'StockAI — Predicción de ventas con IA, producto por producto',
    description: 'Pronostica cuánto vas a vender de cada producto, con modelos que compiten sobre tu historial, y decide qué pedir con ese pronóstico.',
    images: [{ url: '/og-image.png', width: 1200, height: 630, alt: 'StockAI: predicción de ventas con IA, producto por producto' }],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'StockAI — Predicción de ventas con IA, producto por producto',
    description: 'Pronostica cuánto vas a vender de cada producto, con modelos que compiten sobre tu historial, y decide qué pedir con ese pronóstico.',
    images: ['/og-image.png'],
  },
  // Every route but the landing is the signed-in app or a sign-in form, so the
  // default is to stay out of search results; app/page.tsx opts back in.
  // robots.ts says the same thing to crawlers that read robots.txt first.
  robots: { index: false, follow: false },
  // Google Search Console's "HTML tag" ownership proof. Set at build time
  // (NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION); unset, no tag is rendered.
  ...(process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION
    ? { verification: { google: process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION } }
    : {}),
}

/**
 * Without this tag a mobile browser renders the page into a ~980px virtual
 * viewport and then zooms out, so `/hoy`'s narrow view would never trigger and
 * every screen would arrive as unreadably small desktop. `maximumScale` is
 * deliberately absent: blocking pinch-zoom on a warehouse floor, where someone
 * may be reading a SKU in bad light, is an accessibility failure.
 */
export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  // The installed app's title bar and the phone's status bar (manifest.ts).
  themeColor: '#0C3A40',
  // Lets the page reach the screen edges on notched phones so the mobile tab
  // bar and header can pad themselves with env(safe-area-inset-*) instead of
  // leaving browser-painted bands (components/mobile/MobileTabBar.tsx).
  viewportFit: 'cover',
}

/**
 * Applies the saved theme BEFORE the first paint.
 *
 * `ThemeProvider` can only set `data-theme` in a `useEffect`, which runs after
 * hydration — so a user who chose dark got a flash of the light default on
 * every page load. This has to be a blocking inline script in `<head>`: any
 * deferred or bundled script is already too late, and the flash is precisely
 * the interval before JS modules run.
 *
 * Silently falls back to the light default if localStorage throws, which it
 * does in some privacy modes.
 */
/** The wordmark's face (`components/brand/Wordmark.tsx`) — self-hosted by
 *  Next at build time, so no request leaves for Google at runtime. */
const brandFont = Space_Grotesk({
  subsets: ['latin'],
  weight: ['600', '700'],
  variable: '--font-brand',
  display: 'swap',
})

/** The reading face of message text (`.msg-prose` in globals.css) — AI replies,
 *  narrative cards, the inbox. Variable, so one file covers every weight, with
 *  latin-ext for Spanish accents. Self-hosted by Next at build time like the
 *  wordmark face. Scoped to messages on purpose: the rest of the app still
 *  renders in the system face (see the report on a global switch). */
const textFont = Inter({
  subsets: ['latin', 'latin-ext'],
  variable: '--font-text',
  display: 'swap',
})

const NO_FLASH =`try{document.documentElement.setAttribute('data-theme',localStorage.getItem('theme')||'light')}catch(e){}`

export default function RootLayout({ children }: { children: React.ReactNode }) {
  // The English pages of the public site live under /en; middleware.ts marks
  // those requests so the document says so before any script runs. Everything
  // else — the Spanish site and the app — starts as Spanish, as it always has.
  const siteLang = headers().get('x-site-lang')
  const lang = siteLang === 'en' || siteLang === 'pt' ? siteLang : 'es'
  return (
    <html lang={lang} className={`${brandFont.variable} ${textFont.variable}`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: NO_FLASH }} />
      </head>
      <body>
        <ThemeProvider>
          <LanguageProvider>
            <ConditionalShell>{children}</ConditionalShell>
          </LanguageProvider>
        </ThemeProvider>
      </body>
    </html>
  )
}
