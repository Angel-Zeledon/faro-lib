// A training failure is stored as free text: usually a stable code the worker
// writes (`no_models_trained`), but older rows and unexpected crashes hold an
// exception text in English. The user reads only the catalogue sentence for a
// known code, or one generic sentence — never the stored text.

type TFn = (key: string, params?: Record<string, unknown>) => string

export function trainingFailureText(raw: string | null | undefined, t: TFn): string {
  const code = (raw ?? '').trim()
  if (/^[a-z0-9_]+$/.test(code)) {
    const key = `errors.training.${code}`
    const known = t(key)
    if (known !== key) return known
  }
  return t('errors.training.unexpected')
}
