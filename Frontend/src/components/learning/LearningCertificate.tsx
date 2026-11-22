'use client'
// A certificate (/capacitacion/certificado/<code>): public, so anyone holding
// the code can check it, and printable (the header and buttons hide in print).
// Without a code (/capacitacion/certificado) it is the lookup form.
import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { BrandMark } from '@/components/brand/BrandMark'
import { getPublicCertificate } from '@/lib/learning'
import type { LearningCertificate } from '@/lib/api'
import { LEARN_VERIFY, LearningShell, fill, formatDate, useSiteCopy } from '@/components/learning/LearningShell'

const CERT_CSS = `
.ct-sheet { max-width: 860px; margin: 0 auto; border: 1px solid var(--lp-border-strong); border-radius: 18px; padding: 48px 44px; background: var(--lp-bg); text-align: center; position: relative; }
.ct-sheet::before { content: ''; position: absolute; inset: 10px; border: 1px solid var(--lp-accent-bd); border-radius: 12px; pointer-events: none; }
.ct-brand { display: inline-flex; align-items: center; gap: 10px; font-family: var(--font-brand), system-ui, sans-serif; font-weight: 700; font-size: 18px; color: var(--lp-text); }
.ct-title { font-family: var(--font-brand), system-ui, sans-serif; font-size: clamp(24px, 4vw, 34px); color: var(--lp-text); margin: 24px 0 18px; letter-spacing: -0.01em; }
.ct-intro { color: var(--lp-muted); font-size: 15px; margin: 0; }
.ct-name { font-family: var(--font-brand), system-ui, sans-serif; font-size: clamp(26px, 5vw, 40px); font-weight: 700; color: var(--lp-accent); margin: 10px 0 14px; overflow-wrap: anywhere; }
.ct-email { color: var(--lp-muted); font-size: 15px; margin: -6px 0 16px; overflow-wrap: anywhere; }
.ct-body { max-width: 56ch; margin: 0 auto 22px; color: var(--lp-body); font-size: 16px; line-height: 1.65; }
.ct-facts { display: flex; justify-content: center; gap: 10px 28px; flex-wrap: wrap; color: var(--lp-text); font-size: 14.5px; font-weight: 600; }
.ct-foot { margin-top: 26px; color: var(--lp-muted); font-size: 13px; line-height: 1.6; }
.ct-valid { display: inline-block; margin-bottom: 18px; }
.ct-actions { display: flex; justify-content: center; gap: 12px; flex-wrap: wrap; margin-top: 22px; }
@media (max-width: 640px) { .ct-sheet { padding: 32px 18px; } }
/* Paper is white whatever the screen theme: force the light ink. */
@media print {
  .ct-sheet { border-color: #999; --lp-text: #16262A; --lp-body: #3A4D50; --lp-muted: #566A6D; --lp-accent: #0F766E; --lp-accent-bd: rgba(15,118,110,0.3); --lp-bg: #fff; background: #fff; }
  .ct-valid { display: none; }
}
`

function Lookup({ initial, notFound, failed, onRetry }: { initial: string; notFound: boolean; failed: boolean; onRetry: () => void }) {
  const { S } = useSiteCopy()
  const router = useRouter()
  const [code, setCode] = useState(initial)
  return (
    <div className="ln-card" style={{ maxWidth: 560 }}>
      <h1 className="ln-h2">{S.lookupTitle}</h1>
      <p className="ln-p">{S.lookupLead}</p>
      <form onSubmit={e => { e.preventDefault(); if (code.trim()) router.push(`${LEARN_VERIFY}/${encodeURIComponent(code.trim().toUpperCase())}`) }}>
        <div className="ln-field">
          <label htmlFor="ct-code">{S.lookupLabel}</label>
          <input id="ct-code" value={code} onChange={e => setCode(e.target.value)} autoCapitalize="characters" />
        </div>
        <button type="submit" className="btn-primary" disabled={!code.trim()}>{S.lookupGo}</button>
      </form>
      {notFound && <p className="ln-error" role="alert">{S.certNotFound}</p>}
      {failed && (
        <div role="alert">
          <p className="ln-error">{S.lookupError}</p>
          <button type="button" className="btn-ghost" onClick={onRetry}>{S.retry}</button>
        </div>
      )}
    </div>
  )
}

export function LearningCertificate({ code }: { code?: string }) {
  const { S, lang } = useSiteCopy()
  const [cert, setCert] = useState<LearningCertificate | null>(null)
  const [state, setState] = useState<'idle' | 'loading' | 'found' | 'missing' | 'error'>(code ? 'loading' : 'idle')
  const [copied, setCopied] = useState(false)

  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!code) return
    setState('loading')
    getPublicCertificate(code)
      .then(c => { setCert(c); setState('found') })
      .catch(err => setState(err?.status === 404 ? 'missing' : 'error'))
  }, [code, attempt])

  const url = typeof window === 'undefined' ? '' : window.location.href
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setCopied(true) } catch { setCopied(false) }
  }

  return (
    <LearningShell active="verify">
      <style dangerouslySetInnerHTML={{ __html: CERT_CSS }} />
      {state === 'loading' && <p className="ln-p">{S.loading}</p>}
      {(state === 'idle' || state === 'missing' || state === 'error') && <Lookup initial={code ?? ''} notFound={state === 'missing'} failed={state === 'error'} onRetry={() => setAttempt(a => a + 1)} />}
      {state === 'found' && cert && (
        <>
          <div style={{ textAlign: 'center' }}><span className="ln-badge is-pass ct-valid">✓ {S.certValid}</span></div>
          <article className="ct-sheet" aria-label={S.certHeading}>
            <span className="ct-brand"><BrandMark size={30} /> StockAI</span>
            <h1 className="ct-title">{S.certHeading}</h1>
            <p className="ct-intro">{S.certIntro}</p>
            <p className="ct-name">{cert.full_name}</p>
            {cert.email && <p className="ct-email">{cert.email}</p>}
            <p className="ct-body">{S.certBody}</p>
            <div className="ct-facts">
              <span>{fill(S.certScore, { score: cert.score, total: cert.total })}</span>
              <span>{fill(S.certIssued, { date: formatDate(cert.issued_at, lang) })}</span>
              <span>{fill(S.certCode, { code: cert.code })}</span>
            </div>
            <p className="ct-foot">
              {fill(S.certVerifyAt, { url: url.replace(/^https?:\/\//, '') })}<br />{S.certNote}
            </p>
          </article>
          <div className="ct-actions ln-noprint">
            <a className="btn-primary" href={`/api/learning/certificates/${encodeURIComponent(cert.code)}/pdf`} download>{S.certPrint}</a>
            <button type="button" className="btn-ghost" onClick={copy}>{copied ? S.certCopied : S.certCopy}</button>
          </div>
        </>
      )}
    </LearningShell>
  )
}
