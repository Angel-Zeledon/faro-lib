'use client'
/**
 * The top bar's microphone (and Ctrl+Shift+Space, which does the same): the
 * only way to start listening. Off → voice mode on, and from then on
 * everything said is a command; on → off. "Modo de voz" in the Ctrl+K
 * palette does the same; the panel's power button turns it off.
 *
 * In a browser without speech recognition (Firefox) voice mode still works
 * when the company's AI provider transcribes on the server; when it does not,
 * the button stays visible and, pressed, explains that voice mode needs
 * Chrome, Edge or Safari — never a button that silently does nothing.
 */
import { Mic, MicOff } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useVoice } from './VoiceProvider'

export default function VoiceToggle({ compact = false }: { compact?: boolean }) {
  const { t } = useLanguage()
  const { supported, on, toggle } = useVoice()

  const action = on ? t('voice.toggle_off') : t('voice.toggle_on')
  const label = !supported
    ? t('voice.unsupported_short')
    : t('voice.tooltip', { action, shortcut: t('voice.shortcut_hint') })

  const size = compact ? 44 : 32
  return (
    <button
      type="button"
      onClick={toggle}
      title={label}
      aria-label={label}
      aria-pressed={on}
      className={compact ? 'tap-feedback' : 'btn'}
      style={{
        display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
        width: size, height: size, borderRadius: compact ? 10 : 8, cursor: 'pointer', padding: 0,
        background: on ? 'color-mix(in srgb, var(--accent) 16%, transparent)' : 'transparent',
        border: compact ? 'none' : `1px solid ${on ? 'var(--accent)' : 'var(--border)'}`,
        color: on ? 'var(--accent)' : supported ? 'var(--muted)' : 'var(--dim)',
      }}
    >
      {supported ? <Mic size={compact ? 20 : 15} aria-hidden="true" /> : <MicOff size={compact ? 20 : 15} aria-hidden="true" />}
    </button>
  )
}
