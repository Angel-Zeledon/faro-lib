'use client'
/**
 * Voice mode's floating panel: listening indicator, live transcript, what it
 * understood / is doing, the pending "Voy a: …" with Confirmar / Cancelar,
 * and the last reply — or the last ANSWER to a question, with where it came
 * from. An answer that points somewhere in the app carries a "Ver en {label}"
 * chip, and the line under it says "vamos ahí" does the same by voice.
 * The speaker button mutes spoken answers (actions are never spoken).
 * A small line under the header says who is listening: the server's accurate
 * transcription, the browser's own recogniser, or both (the browser waits for
 * the wake word, the server transcribes the command).
 *
 * The wake word: idle, it says how to call it ("Di «stock» y tu orden…");
 * with a command window open, "Te escucho…". Without a browser recogniser
 * (Firefox) there is no wake word: it says to press the microphone first.
 * The power button turns voice mode off.
 *
 * `data-voice-ui` on the root: the scanner skips it, so voice can never press
 * its own Confirmar. Bottom-centre on desktop, under the header on a phone
 * (the tab bar and the toasts own the bottom there), and at the top whenever
 * a modal dialog is open, so it never sits over a ConfirmDialog's buttons.
 */
import { useEffect, useState } from 'react'
import { Mic, MicOff, Volume2, VolumeX, X, AlertTriangle, Square, Power, ArrowUpRight } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useVoice } from './VoiceProvider'

/** True while a modal dialog other than this panel is open. */
function useModalOpen(active: boolean): boolean {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!active) { setOpen(false); return }
    let frame = 0
    const check = () => {
      frame = 0
      const found = Array.from(document.querySelectorAll('[role="dialog"][aria-modal="true"], dialog[open]'))
        .some(d => !d.closest('[data-voice-ui]'))
      setOpen(found)
    }
    const obs = new MutationObserver(() => { if (!frame) frame = requestAnimationFrame(check) })
    obs.observe(document.body, { childList: true, subtree: true })
    check()
    return () => { obs.disconnect(); if (frame) cancelAnimationFrame(frame) }
  }, [active])
  return open
}

export default function VoiceOverlay() {
  const { t } = useLanguage()
  const v = useVoice()
  const visible = v.on || !!v.notice
  const modalOpen = useModalOpen(visible)

  if (!visible) return null

  const phaseLabel = v.phase === 'thinking' ? t('voice.thinking')
    : v.phase === 'acting' ? t('voice.acting')
    : v.phase === 'confirming' ? t('voice.confirming')
    : v.phase === 'speaking' ? t('voice.speaking')
    : v.phase === 'paused' ? t('voice.paused')
    : v.windowOpen ? t('voice.wake_listening')
    : !v.wakeAvailable && !v.engine ? t('voice.standby')
    : t('voice.listening')
  const live = v.phase === 'listening' && (v.windowOpen || !!v.engine)
  const source = v.hybrid ? t('voice.engine_hybrid')
    : v.engine === 'server' || (!v.engine && !v.wakeAvailable) ? t('voice.engine_server')
    : v.engine === 'browser' ? t('voice.engine_browser')
    : null

  // Voice mode off, something to explain (unsupported browser, mic refused).
  if (!v.on) {
    return (
      <div data-voice-ui="" className={`voice-panel${modalOpen ? ' voice-panel-top' : ''}`} role="status" aria-live="polite">
        <div className="voice-row">
          <span className="voice-icon voice-icon-warn" aria-hidden="true"><MicOff size={15} /></span>
          <p className="voice-text" style={{ flex: 1 }}>{v.notice}</p>
          <button type="button" className="voice-icon-btn" onClick={v.dismissNotice} aria-label={t('voice.dismiss')} title={t('voice.dismiss')}>
            <X size={15} aria-hidden="true" />
          </button>
        </div>
      </div>
    )
  }

  return (
    <div
      data-voice-ui=""
      className={`voice-panel${modalOpen ? ' voice-panel-top' : ''}`}
      role="region"
      aria-label={t('voice.panel_label')}
    >
      <div className="voice-row">
        <span className={`voice-dot${live ? ' is-live' : ''}`} aria-hidden="true">
          <Mic size={13} />
        </span>
        <span className="voice-phase" aria-live="polite">{phaseLabel}</span>
        <span style={{ flex: 1 }} />
        {v.speaking && (
          <button
            type="button"
            className="voice-icon-btn"
            onClick={v.stopSpeech}
            aria-label={t('voice.stop_speaking')}
            title={t('voice.stop_speaking')}
          >
            <Square size={13} aria-hidden="true" />
          </button>
        )}
        {v.canSpeak && (
          <button
            type="button"
            className="voice-icon-btn"
            onClick={() => v.setAnswersMuted(!v.answersMuted)}
            aria-pressed={!v.answersMuted}
            aria-label={v.answersMuted ? t('voice.answers_unmute') : t('voice.answers_mute')}
            title={v.answersMuted ? t('voice.answers_unmute') : t('voice.answers_mute')}
          >
            {v.answersMuted ? <VolumeX size={15} aria-hidden="true" /> : <Volume2 size={15} aria-hidden="true" />}
          </button>
        )}
        <button
          type="button"
          className="voice-icon-btn"
          onClick={() => v.setOn(false)}
          aria-label={t('voice.toggle_off')}
          title={t('voice.toggle_off')}
        >
          <Power size={15} aria-hidden="true" />
        </button>
      </div>

      {source && <p className="voice-source">{source}</p>}

      {v.interim ? (
        <p className="voice-transcript is-interim">{v.interim}</p>
      ) : v.heard ? (
        <p className="voice-transcript"><span className="voice-label">{t('voice.you_said')}</span> «{v.heard}»</p>
      ) : !v.pending && !v.reply && !v.status ? (
        <p className="voice-hint">
          {v.windowOpen ? t('voice.hint_window') : v.wakeAvailable ? t('voice.hint_idle') : t('voice.hint_button')}
        </p>
      ) : null}

      {v.pending ? (
        <div className="voice-pending" role="alertdialog" aria-label={t('voice.will_do')}>
          <p className="voice-text"><span className="voice-label">{t('voice.will_do')}</span> {v.pending}</p>
          <p className="voice-hint">{t('voice.confirm_hint')}</p>
          <div className="voice-actions">
            <button type="button" className="voice-btn" onClick={() => v.confirmPending(false)}>
              {t('common.cancel')}
            </button>
            <button type="button" className="voice-btn voice-btn-primary" onClick={() => v.confirmPending(true)}>
              {t('common.confirm')}
            </button>
          </div>
        </div>
      ) : v.status ? (
        <p className="voice-text" aria-live="polite">{v.status}</p>
      ) : v.reply?.source ? (
        <div className="voice-answer" aria-live="polite">
          <p className="voice-text">{v.reply.text}</p>
          <p className="voice-source">
            {v.reply.source === 'rules' ? t('voice.source_rules')
              : v.reply.grounded ? t('voice.source_verified')
              : t('voice.source_unverified')}
          </p>
          {v.reply.link && (
            <div className="voice-link-row">
              <a
                className="voice-chip"
                href={v.reply.link.path}
                onClick={e => {
                  // A plain click goes through voice (opens it and brings the
                  // subject's row into view); a modified one is the browser's.
                  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return
                  e.preventDefault()
                  v.openLink()
                }}
              >
                <ArrowUpRight size={13} aria-hidden="true" />
                {t('voice.link_chip', { label: v.reply.link.label })}
              </a>
              <span className="voice-hint">{t('voice.link_hint')}</span>
            </div>
          )}
        </div>
      ) : v.reply ? (
        <p className={`voice-text voice-reply-${v.reply.tone}`} role={v.reply.tone === 'info' ? undefined : 'alert'}>
          {v.reply.tone !== 'info' && <AlertTriangle size={13} aria-hidden="true" style={{ verticalAlign: '-2px', marginRight: 5 }} />}
          {v.reply.text}
        </p>
      ) : null}
    </div>
  )
}
