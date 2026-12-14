# Module `quality` - Calidad y merma (industrial quality and production waste)

Optional, off by default (`tenant_modules`). Switch on in Configuracion > Optional
modules. Route `/calidad-y-merma`. Every API route answers 409 `module_not_enabled`
while it is off.

## What it does
Takes production runs (one row per run/batch) and answers: how much is lost and
what it costs, which process parameters go with high scrap, which raw-material lot
stands out, and which new runs left the normal range.

## Data it needs
One row per run: a timestamp (required); a scrap source - a waste % column, or
input quantity plus scrap or good-output quantity; optionally line, product (SKU),
raw-material lot. Every other numeric column the person leaves ticked is a
process parameter (max 40). Sources: CSV/Excel upload, or a saved query of the
company's SQL data sources (`POST /quality/sources/{id}/materialize` reuses
`datasources.materialize_sql_source`, which keeps a CSV dataset; the quality rows
are then copied into `quality_runs`). Rows that cannot be used are counted by
reason (`rejected`), never dropped silently. Cap: 50,000 runs per dataset, 20
datasets per company.

## Model and its limits (`ForecastingCore/forecasting_core/quality/`)
- Scrap % ~ parameters: LightGBM from 200 runs, ridge regression below; refused
  with `quality_too_few_runs` under 30 runs. Error is k-fold cross-validated
  (MAE, RMSE, R2) next to the always-predict-the-mean baseline; if R2 < 0.15 or
  the MAE is not 5% better than the baseline the model is `reliable = false` and
  no parameter advice or importance is shown.
- Influence: permutation importance on held-out folds, direction by Spearman,
  best single split per parameter (17 quantile candidates, Mann-Whitney,
  Bonferroni over candidates x parameters), and the parameter ranges of the
  lowest-scrap quarter of runs.
- SPC: per line, limits = mean +/- 3 sigma of a baseline (first 30% of the line's
  runs, 20-100, or the person's choice; one pass sets aside baseline points
  beyond 3 sigma). Western Electric rules 1-4, reported where an episode starts.
  The scrap rate is watched on its upper side only.
- Lot effect: Kruskal-Wallis plus lot-vs-rest Mann-Whitney, Bonferroni; lots with
  fewer than 5 runs are not judged.
- Limits: observational data - a lot or parameter that coincides with another
  change can look guilty; k-fold is random, not time-ordered; units of the
  parameters are the user's own; SPC treats products on one line together.
- Cost of waste = scrap units x `inventory_stock.unit_cost` of the SKU; SKUs
  without a cost are not priced (units are shown and counted as `uncosted`).

## Alerts
`quality.deviations_found` (warning, bell) once per analysis that finds control
deviations or predicted-above-target runs newer than the previous analysis
(`quality_datasets.last_alerted_ts`). No e-mail. `quality.dataset_imported` and
`quality.dataset_deleted` are info (history only).

## Link to core (read-only)
`GET /quality/datasets/{id}/material-impact`: predicted scrap of recent runs per
SKU x average input -> scrap units per run -> raw material per run through
`bom_items`. Nothing is written and no purchase recommendation changes.

## Routes (`backend/modules/quality/api.py`, tag `quality`)
POST `/quality/preview`, GET `/quality/source-datasets/{id}/preview`,
POST `/quality/sources/{source_id}/materialize`, POST `/quality/datasets`
(multipart), POST `/quality/datasets/from-dataset`, GET `/quality/datasets`,
GET/DELETE `/quality/datasets/{id}`, PATCH `.../settings`, GET `.../runs`,
POST `.../analyze`, GET `.../analysis`, POST `.../narrative` (optional AI, rule
text fallback), GET `.../material-impact`. Reads need a signed-in user; writes an
analyst or above.

## Tables
`quality_datasets`, `quality_runs`, `quality_analyses` (all `tenant_id ... ON
DELETE CASCADE`, in the tenant export and erasure lists).
