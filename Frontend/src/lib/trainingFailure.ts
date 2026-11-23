// A training failure is stored as free text: usually a stable code the worker
// writes (`no_models_trained`), but older rows and unexpected crashes hold an
// exception text in English. The user reads only the catalogue sentence for a
// known code, or one generic sentence, never the stored text.
//
// The sentences start in lower case because most screens print them after a
// label ("Motivo:", "El entrenamiento falló:"). `standalone` capitalises the
// first letter for the places that show one as a sentence of its own.

type TFn = (key: string, params?: Record<string, unknown>) => string

// What the worker wrote before it stored a code for a run cut by a restart.
const LEGACY_CODES: Record<string, string> = {
  'Worker restarted — job aborted': 'worker_restarted',
}

export function trainingFailureText(raw: string | null | undefined, t: TFn, standalone = false): string {
  const stored = (raw ?? '').trim()
  const code = LEGACY_CODES[stored] ?? stored
  let text = t('errors.training.unexpected')
  if (/^[a-z0-9_]+$/.test(code)) {
    const key = `errors.training.${code}`
    const known = t(key)
    if (known !== key) text = known
  }
  return standalone ? text.charAt(0).toUpperCase() + text.slice(1) : text
}
