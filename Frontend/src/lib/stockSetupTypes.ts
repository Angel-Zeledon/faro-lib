// Types for the stock-setup screen (onboarding-friction plan #1, phases 3-4):
// GET /inventory/setup-gaps and the tolerant importer behind
// POST /inventory/bulk[/preview]. Kept in their own module so the shared
// `types.ts` stays out of this branch's way.

/** Which configuration field a SKU is still missing. */
export type SetupGapField = 'stock' | 'lead_time' | 'cost' | 'price' | 'supplier'

/** Where the unit price used to weigh a SKU came from. */
export type PriceSource = 'unit_cost' | 'sale_price' | 'tenant_median' | 'none'

export interface SetupGapItem {
  sku:              string
  display_name:     string | null
  category:         string | null
  has_row:          boolean
  current_stock:    number | null
  missing:          SetupGapField[]
  is_gap:           boolean
  projected_demand: number
  unit_price:       number | null
  price_source:     PriceSource
  projected_spend:  number
  rank:             number
  share_pct:        number
  /** Share of projected spend covered once THIS row and every row above it is done. */
  cumulative_pct:   number
}

export interface SetupGapsResponse {
  session_id:   string
  period:       string
  horizon_days: number
  /** 'money' when real costs/prices exist; 'units' when we must rank by volume. */
  basis:        'money' | 'units'
  target_pct:   number
  total_skus:       number
  configured_skus:  number
  gap_skus:         number
  /** Share of projected spend already configured — what the progress bar fills. */
  covered_pct:           number
  total_projected_spend: number
  gap_projected_spend:   number
  recommended_count: number
  recommended_pct:   number
  items:     SetupGapItem[]
  truncated: boolean
}

/** {canonical_field: source_column} */
export type StockImportMapping = Record<string, string>

export interface StockImportRowError {
  row:    number
  sku:    string
  /** Stable code the UI renders through i18n; `error` is the English fallback. */
  code:   string
  params: Record<string, unknown>
  error:  string
}

export interface StockImportIssueGroup {
  code:    string
  column:  string | null
  count:   number
  samples: { row: number; sku: string; value: unknown }[]
}

export interface StockImportPreview {
  format:            'csv' | 'excel'
  separator:         string
  columns:           string[]
  total_rows:        number
  mapping:           StockImportMapping
  detected_mapping:  StockImportMapping
  unmapped_columns:  string[]
  missing_required:  string[]
  importable_rows:   number
  rejected_rows:     number
  skipped_no_sku:    number
  sample_rows:       Record<string, unknown>[]
  issues:            StockImportIssueGroup[]
  /** Per live inventory sync: imported rows that set a field it will replace
   *  at its next run. Empty when no sync owns any of them. */
  synced_overwrites?: {
    profile_id: string; name: string; freshness: string; push: boolean
    next_sync_at: string | null; rows: number; fields: string[]
  }[]
  fields:            string[]
  /** The two per-load choices, each with its default and how many rows it touches. */
  import_options?: {
    absent_skus:    { default: 'keep' | 'zero'; choices: string[]; affected_rows: number; skipped_synced?: number }
    duplicate_rows: { default: 'last' | 'sum'; choices: string[]; affected_rows: number }
  }
  /** The one thing a file cannot answer about itself: whether the dot in
   *  "1.250" is a thousands separator or a decimal point. When `ambiguous`,
   *  the wizard must ASK — reading it as decimals divides every quantity by a
   *  thousand and reports success (stability 11.2). */
  number_format?: {
    ambiguous:    boolean
    samples:      string[]
    as_decimal:   number | null
    as_thousands: number | null
  }
}

export interface StockImportResult {
  imported:          number
  total_rows:        number
  format:            'csv' | 'excel'
  mapping:           StockImportMapping
  detected_mapping:  StockImportMapping
  unmapped_columns:  string[]
  skipped_no_sku:    number
  errors?:           StockImportRowError[]
  error_count?:      number
  /** Rows that parsed cleanly and still did not reach the database. They are
   *  inside `errors` too; this is the count, so the screen can separate "your
   *  file had bad cells" from "we could not save these" (stability 11.34). */
  /** New products left out because the file does not say their stock. */
  stock_missing_rows?: number
  write_failed_rows?: number
  /** Echo of the choice the wizard made: did this import fill gaps only, or
   *  overwrite what the buyer had corrected by hand (stability 11.9)? */
  only_fill_missing?: boolean
  /** Products on file the file did not list that were set to 0 (when asked). */
  absent_zeroed?: number
  /** Absent products left alone: a live sync owns their stock / "do not overwrite" was on. */
  absent_skipped_synced?: number
  absent_skipped_only_fill?: number
}
