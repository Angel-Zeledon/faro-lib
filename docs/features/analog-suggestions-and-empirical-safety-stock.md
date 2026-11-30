# Suggested reference products, and empirical safety stock for lumpy demand

Two engine capabilities. Neither changes anything for a company that does not use it.

## A. Suggested reference products for a new SKU

**What.** On the forecast-by-analogy panel, "Suggest similar products" ranks the
existing catalogue against a new SKU and lists up to five, each with a score and
the reasons (same category, same brand, same supplier, same unit, similar price,
similar name, similar first sales). The person presses "Use" on the ones they want
and saves the analogy as before. Nothing is ever applied automatically.

**Data it uses.** Whatever the company recorded on its stock rows: category, brand,
supplier, unit of measure, sale price (cost if there is none) and display name.
When the new SKU has at least 3 periods of sales since its first sale, and the
active session's dataset can be read, its first periods are also compared with the
same number of periods since each candidate's first sale (level and shape).
Attributes the new SKU lacks are not counted, so a sparse catalogue is not punished.

**Model and limits.** `ForecastingCore/forecasting_core/inference/analogy_suggest.py`
(pure Python). Score 0..1 = weighted attribute match (category .30, name .20,
brand .15, price .15, supplier .10, unit .10, renormalised over the attributes the
new SKU has); with early sales, 60% attributes + 40% early-sales agreement. Below
0.15 a product is not listed. No attributes and no sales gives an empty list with
`reason = "not_enough_data"`. Products that themselves borrow a forecast, and (when
sales are readable) products with no sales history, are never offered.
It is a similarity heuristic, not a trained model.

**Endpoint.** `GET /api/v1/sku-analogies/suggestions?sku=` (any signed-in user,
read-only, INTERNAL tag like the rest of the analogy router).

**Invisible without data.** No new table, no new column, no write. A company that
never presses the button sees the panel exactly as before plus one button.

## B. Empirical safety stock for intermittent / lumpy demand

**What already existed.** The engine publishes, for every SKU classified
intermittent (zero share >= the run's intermittency threshold), a lead-time-demand
band read from the SKU's own realised lead-time sums (`method = "lead_time_sums"`,
`evaluation/lead_time_demand.py`), and `backend/inventory/service.py` plans the
reorder point and the semaforo from it. Smooth SKUs keep `z * sigma * sqrt(L)` or
their measured residual band.

**What this adds.**
- The row's `calc_explanation.safety_stock_method` (`normal`, `lead_time_sums`,
  `residual_bank`, `statistical_backtest`), decided by the same test that picks the
  number. The "por que" cushion footer and the rule-based explanation say when the
  empirical rule set it (one extra line, only for `lead_time_sums`).
- `InventoryAdvisor.recommend(..., demand_history=...)` (engine class): optional
  history; an intermittent history sizes the cushion from the empirical lead-time
  quantile, a smooth one or no history keeps the normal formula byte for byte.
  `details.safety_stock_method` reports which. The pipeline does not pass a history
  yet, so engine output is unchanged.
- A policy backtest (`ForecastingCore/tests/test_intermittent_policy_backtest.py`)
  replays both cushions over synthetic lumpy demand with `simulate_policy`.

**Limits.** The empirical quantile targets the cycle service level (the share of
lead times fully covered); fill rate in units is lower on very lumpy demand because
a stock-out loses a whole large order. Needs ~60 lead-time windows of history, else
the compound simulation, else the classical formula.
