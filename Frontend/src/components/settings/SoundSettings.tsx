'use client'
import { useEffect, useState } from 'react'
import { Play, Volume2, VolumeX } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { persistPreference } from '@/lib/persistPreference'
import {
  SOUND_DEFAULTS, SOUND_NAMES, SOUND_VARIANTS, SOUND_VOLUMES,
  previewSound, readSoundChoice, readSoundPrefs, subscribeSoundPrefs, toServerSoundPrefs, writeSoundPrefs,
  type SoundName, type SoundPatch, type SoundPrefs, type SoundVariant,
} from '@/lib/sound'

/**
 * "Sonidos de la app" — the rows under language and theme in Mi cuenta ›
 * Configuración de App: the on/off switch, the style ("Sonido de la marca",
 * the recommended default that follows the brand if it ever changes — today
 * E; or a fixed E, D or F), the volume (low/medium) and a "Probar" button
 * per sound.
 *
 * The change takes effect at once in this browser and is saved to the account
 * in the background (persistPreference), like the theme.
 */
export default function SoundSettings({ tapStyle }: {
  /** Bigger hit targets when the section is open full-screen on a phone. */
  tapStyle?: React.CSSProperties
}) {
  const { t } = useLanguage()
  // Defaults on the server render; this browser's copy right after mount.
  const [prefs, setPrefs] = useState<SoundPrefs>(SOUND_DEFAULTS)
  // The style the person picked; null = "Sonido de la marca".
  const [choice, setChoice] = useState<SoundVariant | null>(null)
  const [unavailable, setUnavailable] = useState(false)

  useEffect(() => {
    setPrefs(readSoundPrefs())
    setChoice(readSoundChoice())
    return subscribeSoundPrefs(p => { setPrefs(p); setChoice(readSoundChoice()) })
  }, [])

  const styles: { key: string; value: SoundVariant | null; label: string }[] = [
    { key: 'brand', value: null, label: t('sound.variant_brand') },
    ...SOUND_VARIANTS.map(v => ({ key: v, value: v, label: t(`sound.variant_${v}`) })),
  ]

  function change(patch: SoundPatch, audition?: SoundName) {
    const next = writeSoundPrefs(patch)
    void persistPreference(toServerSoundPrefs(patch))
    if (audition && next.enabled) preview(audition, next)
  }

  function preview(name: SoundName, p: SoundPrefs = prefs) {
    setUnavailable(!previewSound(name, p.variant, p.volume))
  }

  const pill = (active: boolean): React.CSSProperties => ({
    all: 'unset', cursor: 'pointer',
    padding: '6px 12px', borderRadius: 8, fontSize: 12, fontWeight: 600,
    border: `1px solid ${active ? 'var(--accent)' : 'var(--border)'}`,
    background: active ? 'var(--accent-dim)' : 'transparent',
    color: active ? 'var(--accent)' : 'var(--muted)',
    transition: 'all 0.15s',
    ...tapStyle,
  })

  const row: React.CSSProperties = {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
    gap: 12, flexWrap: 'wrap', padding: '10px 0 10px 42px',
  }
  const label: React.CSSProperties = { fontSize: 12, fontWeight: 500, color: 'var(--muted)' }

  return (
    <div data-voice-setting="sounds" style={{ borderTop: '1px solid var(--border)', padding: '14px 0 4px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
          <div style={{
            width: 32, height: 32, borderRadius: 8, flexShrink: 0,
            background: 'color-mix(in srgb, var(--accent) 10%, transparent)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
          }}>
            {prefs.enabled
              ? <Volume2 size={14} color="var(--accent)" aria-hidden="true" />
              : <VolumeX size={14} color="var(--muted)" aria-hidden="true" />}
          </div>
          <div style={{ minWidth: 0 }}>
            <div id="sound-toggle-label" style={{ fontSize: 13, fontWeight: 500, color: 'var(--text)' }}>{t('sound.title')}</div>
            <div style={{ fontSize: 11.5, color: 'var(--dim)', lineHeight: 1.4, marginTop: 2 }}>{t('sound.hint')}</div>
          </div>
        </div>
        <button
          role="switch"
          aria-checked={prefs.enabled}
          aria-labelledby="sound-toggle-label"
          onClick={() => change({ enabled: !prefs.enabled }, 'success')}
          style={{
            all: 'unset', cursor: 'pointer', flexShrink: 0,
            width: 42, height: 22, borderRadius: 11, position: 'relative',
            background: prefs.enabled ? 'var(--accent)' : 'var(--border-strong)',
            transition: 'background 0.2s',
          }}
        >
          <span style={{
            position: 'absolute', top: 3, left: prefs.enabled ? 22 : 3,
            width: 16, height: 16, borderRadius: '50%', background: '#fff',
            transition: 'left 0.2s', boxShadow: '0 1px 3px rgba(0,0,0,0.3)',
          }} />
        </button>
      </div>

      <div style={{ opacity: prefs.enabled ? 1 : 0.6, transition: 'opacity 0.15s' }}>
        <div style={{ ...row, paddingTop: 14 }}>
          <span style={label}>{t('sound.style')}</span>
          <div role="radiogroup" aria-label={t('sound.style')} style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {styles.map(o => (
              <button
                key={o.key}
                role="radio"
                aria-checked={choice === o.value}
                onClick={() => change({ variant: o.value }, 'welcome')}
                style={pill(choice === o.value)}
              >
                {o.label}
              </button>
            ))}
          </div>
        </div>

        <div style={row}>
          <span style={label}>{t('sound.volume')}</span>
          <div role="radiogroup" aria-label={t('sound.volume')} style={{ display: 'flex', gap: 6 }}>
            {SOUND_VOLUMES.map(v => (
              <button
                key={v}
                role="radio"
                aria-checked={prefs.volume === v}
                onClick={() => change({ volume: v }, 'success')}
                style={pill(prefs.volume === v)}
              >
                {t(`sound.volume_${v}`)}
              </button>
            ))}
          </div>
        </div>

        <div style={row}>
          <span style={label}>{t('sound.try')}</span>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {SOUND_NAMES.map(name => (
              <button
                key={name}
                onClick={() => preview(name)}
                aria-label={t('sound.try_aria', { name: t(`sound.name_${name}`) })}
                style={pill(false)}
              >
                <Play size={11} style={{ verticalAlign: -1, marginRight: 5 }} aria-hidden="true" />
                {t(`sound.name_${name}`)}
              </button>
            ))}
          </div>
        </div>
        {unavailable && (
          <p role="status" style={{ margin: '0 0 6px 42px', fontSize: 11.5, color: 'var(--dim)' }}>
            {t('sound.unavailable')}
          </p>
        )}
      </div>
    </div>
  )
}
