/**
 * The params of a file-drop reason, with what its sentence needs worked out: a
 * braked stock file names the brake (its own sentence, from the sync engine's
 * catalogue) and a date is shown as a date, not as ISO text.
 *
 * A plain module, not a component file: the file-drop panel, the stock
 * confirmation and the sync overview all use it, and exporting it from a
 * component made an import cycle that Fast Refresh could not settle.
 */
export function stockReasonParams(code: string, params: Record<string, unknown> | null | undefined,
                                  t: (k: string, p?: Record<string, string | number>) => string) {
  const p: Record<string, string | number> = {}
  for (const [k, v] of Object.entries(params ?? {}))
    if (typeof v === 'string' || typeof v === 'number') p[k] = v
  if (code === 'file_drop_stock_braked') {
    const key = `isync.code.${p.brake}`
    const text = p.brake ? t(key, p) : ''
    p.brake_text = text && text !== key ? text : String(p.brake ?? '')
  }
  if (typeof p.last_at === 'string') p.last_at = new Date(p.last_at).toLocaleString()
  return p
}
