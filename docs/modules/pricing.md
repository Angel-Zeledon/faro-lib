# Optional module: Precios y márgenes (`pricing`)

Route `/precios-y-margenes`. Off until an administrator switches it on in
Configuración; every route answers 409 `module_not_enabled` otherwise. It reads
core data (sales file, stock, forecast signals, dead capital) read-only and
writes only `pricing_*` tables. Nothing in core imports it.

## What it does

1. **Elasticity** per SKU from the company's own sales file (the dataset of the
   active planning session, with that session's column mapping). The file needs a
   price column (`price`, or `promo_price` + `regular_price`); without one the
   answer is `no_price_column`, never a number.
2. **Competitor prices** the company types or imports (CSV/Excel: sku,
   competitor, price, optional date and url). No scraping. The latest price per
   competitor is compared with ours; a stale (>90 days) observation is flagged.
3. **Recommendations**: raise / lower / promotion / hold per SKU, maximising
   expected gross margin `units * (price - unit cost)` inside the guard-rails. A
   person approves or dismisses. Approving writes the module's price log and,
   only if the company turned the option on, `inventory_stock.sale_price`
   (every warehouse row of the SKU; audited).
4. **Simulator**: a typed price gives units, revenue, margin and days of stock
   coverage, now vs after, with the range from the elasticity interval.
5. **Price log**: the prices the company set here (typed, or from an approved
   suggestion). Current price = latest log entry, else the stock row's
   `sale_price`, else the last price in the sales file.

## Model and its limits

`ForecastingCore/forecasting_core/pricing/`.

* `elasticity.py`: OLS of `ln(units)` on `ln(price)`, a trend, day-of-week
  (daily data, >= 42 rows), month (>= 60 rows spanning ~1 year) and a promo
  flag (>= 3 promo and >= 3 non-promo rows). Reports the elasticity, its
  standard error, a t-based 95% interval, R2 and the observed price range.
  Rows with zero units are dropped (log undefined) and counted.
* Refusals (codes, no number): `no_price`, `insufficient_observations` (< 20
  rows), `no_price_variation` (log-price sd < 2%, or < 10% of rows 2% away from
  the median price), `price_collinear_with_controls` (price fully explained by
  month/weekday/trend).
* Pooled fallback: a SKU refused for too little variation borrows its
  category's elasticity (within estimator, per-SKU intercepts, >= 3 SKUs), and
  is labelled `category`. Category comes from `inventory_stock.category`.
* Constant elasticity is an assumption; it is trusted only inside the observed
  price range (a recommendation outside it is flagged `extrapolated`). It does
  not model cross-price effects, stock-outs censoring sales, or competitor
  reactions. A positive or interval-spanning-zero elasticity gives no
  recommendation (`elasticity_not_significant`).
* Baseline demand: the forecast's daily demand when the SKU has one, else the
  last 28 days of the sales file (absent days count as zero sales), adjusted to
  the current price with the same curve.
* Guard-rails (`optimizer.py`): floor `cost / (1 - min_margin)`; max change per
  step; competitor band when set; no discount for `PEDIR_YA`/`PEDIR_PRONTO`;
  `SOBRESTOCK` or dead capital gets the smallest markdown that reaches the target
  coverage (or the deepest allowed, flagged `target_not_reached`) with a suggested
  promotion length. Gain under 1% is a hold.
* Uncertainty: the same price evaluated at both ends of the elasticity interval.

Approval re-checks the facts: cost floor, price changed, stock signal; a stale
suggestion is refused (`pricing_stale_*`).

## Routes (`/api/v1/pricing`, tag `pricing`, public API surface)

Reads (viewer): `GET /overview`, `/settings`, `/elasticity`, `/skus/{sku}`,
`/skus/{sku}/price-history`, `/recommendations`, `/price-log`, `/competitors`,
`/competitors/{sku}/history`; `POST /simulate` (computes, stores nothing).
Writes (analyst): `PUT /settings`, `POST /analysis/run`,
`/recommendations/generate`, `/recommendations/{id}/approve`, `/dismiss`,
`/price-log`, `/competitors`, `/competitors/import`. Approve is listed in the MCP
`DESTRUCTIVE_WRITES` (needs `confirm: true`).

## Tables

`pricing_settings`, `pricing_price_log`, `pricing_competitor_prices`,
`pricing_analysis` (header of the last run), `pricing_elasticity` (one row per
SKU), `pricing_recommendations`. All cascade from `tenants`; all in the tenant
export and erasure lists. Switching the module off keeps them.

## Tests

`backend/tests/test_module_pricing.py`, `ForecastingCore/tests/test_pricing.py`.
