import type { Metadata } from 'next'

/**
 * The OAuth consent page carries an authorization request id in its URL: keep
 * it out of search results and out of the Referer of anything the page loads.
 */
export const metadata: Metadata = {
  title: 'StockAI',
  robots: { index: false, follow: false, nocache: true },
  referrer: 'no-referrer',
}

export default function AuthorizeLayout({ children }: { children: React.ReactNode }) {
  return children
}
