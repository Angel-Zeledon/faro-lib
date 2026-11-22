'use client'
// The team's training progress (/capacitacion/equipo), for a company
// administrator signed in with StockAI: practice passed against the role's
// lessons, and the certificate earned with the person's account email.
import Link from 'next/link'
import { useEffect, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { roleLabel } from '@/lib/enumLabels'
import { useErrorDetail } from '@/components/ui/States'
import { getLearningTeam, type LearningTeamRow } from '@/lib/api'
import { QUIZ_ORDER } from '@/i18n/learningQuiz'
import { LEARN_TEAM, LearningShell, formatDate, useAccount, useSiteCopy } from '@/components/learning/LearningShell'

const TEAM_CSS = `
.tm-scroll { overflow-x: auto; border: 1px solid var(--lp-border); border-radius: 14px; }
.tm-table { width: 100%; border-collapse: collapse; font-size: 14.5px; min-width: 720px; }
.tm-table th { text-align: left; font-size: 12.5px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--lp-muted); padding: 12px 14px; border-bottom: 1px solid var(--lp-border); background: var(--lp-bg2); }
.tm-table td { padding: 12px 14px; border-bottom: 1px solid var(--lp-border); color: var(--lp-body); vertical-align: top; }
.tm-table tr:last-child td { border-bottom: 0; }
.tm-name { color: var(--lp-text); font-weight: 600; }
.tm-mail { font-size: 13px; color: var(--lp-muted); }
.tm-pills { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 6px; }
.tm-pill { font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 999px; background: var(--lp-surface); color: var(--lp-muted); }
.tm-pill.is-pass { background: var(--lp-green-bg); color: var(--lp-green); }
`

/** One CSV cell. A leading = + - @ (or tab/CR) would make Excel run it as a
 *  formula, and a name is typed by the person it names: neutralised with '. */
function csvCell(v: string): string {
  const safe = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v
  return /[",\n\r;]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe
}

export function LearningTeam() {
  const { S, Q, lang } = useSiteCopy()
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const { ready, user } = useAccount()
  const [rows, setRows] = useState<LearningTeamRow[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!ready || user?.role !== 'admin') return
    getLearningTeam().then(setRows).catch(err => setError(errorDetail(err)))
  }, [ready, user, errorDetail])

  const download = () => {
    if (!rows) return
    // Spanish and Portuguese Excel split on ';' (the comma is their decimal mark).
    const sep = lang === 'en' ? ',' : ';'
    const head = [S.colPerson, 'Email', S.colRole, S.colStatus, S.colPractice, S.colDone, S.colCert]
    const lines = rows.map(r => [
      r.full_name || '', r.email || '', roleLabel(t, r.role), r.status === 'inactive' ? S.inactive : S.active,
      `${r.passed.length}/${r.track.length}`,
      r.completed_at ? r.completed_at.slice(0, 10) : '',
      r.certificate ? `${r.certificate.code} (${r.certificate.issued_at.slice(0, 10)})` : '',
    ].map(csvCell).join(sep))
    const blob = new Blob(['﻿' + [head.map(csvCell).join(sep), ...lines].join('\r\n')], { type: 'text/csv;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = 'capacitacion-equipo.csv'
    a.click()
    URL.revokeObjectURL(a.href)
  }

  let body: React.ReactNode
  if (!ready) body = <p className="ln-p">{S.loading}</p>
  else if (!user) body = (
    <div className="ln-card" style={{ maxWidth: 560 }}>
      <p className="ln-p">{S.teamNeedLogin}</p>
      <Link className="btn-primary" href={`/login?next=${encodeURIComponent(LEARN_TEAM)}`}>{S.signIn}</Link>
    </div>
  )
  else if (user.role !== 'admin') body = <p className="ln-p">{S.teamAdminOnly}</p>
  else if (error) body = <p className="ln-error" role="alert">{error}</p>
  else if (!rows) body = <p className="ln-p">{S.loading}</p>
  else if (rows.length === 0) body = <p className="ln-p">{S.teamEmpty}</p>
  else body = (
    <>
      <div className="ln-row" style={{ marginBottom: 14 }}>
        <button type="button" className="btn-ghost" onClick={download}>{S.downloadCsv}</button>
      </div>
      <div className="tm-scroll">
        <table className="tm-table">
          <thead><tr><th>{S.colPerson}</th><th>{S.colRole}</th><th>{S.colPractice}</th><th>{S.colDone}</th><th>{S.colCert}</th></tr></thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.user_id}>
                <td>
                  <div className="tm-name">{r.full_name || r.email}{r.status === 'inactive' ? ` · ${S.inactive}` : ''}</div>
                  <div className="tm-mail">{r.email}</div>
                </td>
                <td>{roleLabel(t, r.role)}</td>
                <td>
                  <b style={{ color: 'var(--lp-text)' }}>{r.passed.length}/{r.track.length}</b>
                  <div className="tm-pills">
                    {QUIZ_ORDER.filter(k => r.track.includes(k)).map(k => (
                      <span key={k} title={Q.modules[k].label} className={`tm-pill${r.passed.includes(k) ? ' is-pass' : ''}`}>
                        {QUIZ_ORDER.indexOf(k) + 1}
                      </span>
                    ))}
                  </div>
                </td>
                <td>{r.completed_at ? formatDate(r.completed_at, lang) : '—'}</td>
                <td>{r.certificate
                  ? <Link href={`/capacitacion/certificado/${r.certificate.code}`} style={{ color: 'var(--lp-accent)', fontWeight: 600 }}>{r.certificate.code}</Link>
                  : S.notCertified}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )

  return (
    <LearningShell active="team">
      <style dangerouslySetInnerHTML={{ __html: TEAM_CSS }} />
      <h1 className="ln-h1">{S.teamTitle}</h1>
      <p className="ln-lead">{S.teamLead}</p>
      {body}
    </LearningShell>
  )
}
