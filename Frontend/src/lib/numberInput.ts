// Reading what a person typed into a number box.
//
// `parseInt` was the reader almost everywhere, and it TRUNCATES: a typed 12.5
// became 12 with nothing on screen saying so (math audit O11). Two readers
// replace it, one per kind of field, and neither ever drops part of a number:
//
// - `readDecimal` for amounts that may carry a fraction: order quantities (a
//   product sold by the kilo, and the backend stores them as decimals), costs,
//   multipliers. It keeps up to `maxDecimals` places, the same two the backend
//   rounds an order line to.
// - `readWhole` for counts that are integers by nature (periods to hold out,
//   a horizon in weeks). A fraction is REFUSED (null), never rounded down, so
//   the caller can leave the action disabled instead of acting on another
//   number.
//
// Fields the server validates as integers (lead times, review periods,
// minutes) do not need either: send `readNumber`'s value as typed and the
// server answers `int_from_float` ("must be a whole number"), which the error
// catalogue already says in the reader's language.

/** A typed number as written (comma or dot as the decimal mark), or null for
 *  an empty or unreadable box. Never truncated, never rounded. */
export function readNumber(raw: string | number | null | undefined): number | null {
  if (raw == null) return null
  const text = String(raw).trim().replace(',', '.')
  if (text === '') return null
  const n = Number(text)
  return Number.isFinite(n) ? n : null
}

/** A typed amount that may carry a fraction, rounded (not truncated) to
 *  `maxDecimals` places; null for an empty or unreadable box. */
export function readDecimal(raw: string | number | null | undefined, maxDecimals = 2): number | null {
  const n = readNumber(raw)
  if (n == null) return null
  const f = 10 ** maxDecimals
  return Math.round(n * f) / f
}

/** A typed whole number; null for an empty or unreadable box AND for one that
 *  carries a fraction — a count of periods cannot be 12.5, and acting on 12
 *  instead would be acting on a number nobody typed. */
export function readWhole(raw: string | number | null | undefined): number | null {
  const n = readNumber(raw)
  return n != null && Number.isInteger(n) ? n : null
}
