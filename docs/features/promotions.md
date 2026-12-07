# Planned promotions with a learned uplift

**What.** A company plans a promotion (SKUs or categories, optional warehouse,
dates, mechanic, note). StockAI learns what it will do to demand from the
company's own history and lifts the demand used for purchase quantities during
its window. After the dates, it measures what really happened and stores
planned vs actual.

**Data needed.** Any one of: a promo flag / promo type / promo price column mapped
in the sales file (`promo`, `promo_type`, `promo_price`), or past planned
promotions whose dates have passed (they count as promoted days in the sales
history). With neither, the multiplier the person typed is used and the row says
"typed".

**Model and limits.** `ForecastingCore/forecasting_core/evaluation/promotion_uplift.py`.
Per promotion run: units per observation inside it / trimmed mean of comparable
non-promo observations around it (the post-promotion dip is excluded from the
baseline). Per SKU: log-scale median (mean below 3 promotions), 80% t-interval
from the spread between its promotions; with fewer than 5 promotions it is
shrunk toward its category by n/(n+2); with none it takes the category figure.
The dip (sales right after, same length up to 14 days, vs baseline) is applied
to purchases only when below 1 and above 0.3. Limits: history is the planning
session's sales file; missing days in daily/weekly files count as zero sales;
warehouse-specific promotions move only the per-warehouse rows, never the
company-wide view; mechanic and discount depth are recorded, not modelled.

**Path.** `_active_events_window` returns promotions as event-shaped dicts
(`_promotion`), `_event_demand_multiplier` resolves the per-SKU uplift, so the
semaforo, recommendations and plans see it. `events_applied` entries carry
`kind` (`promotion` / `promotion_dip`), `uplift_source` (`learned` / `category` /
`typed`), `n_promotions`, interval. Screen: /inventario, "Eventos y temporadas",
tab "Promociones".

**Invisible without data.** No promotions row means `_active_events_window`
returns exactly what it did; calendar-event entries gain no keys. Pinned by
`test_promotions.py::TestInvisibleWithoutPromotions`.

**Cannibalisation and halo (read-only, gap #15).** For each SKU of a promotion,
its past promotion windows are compared with the sales of the other SKUs of its
category or supplier against their own baseline (same baseline as the uplift).
A sibling is reported as cannibalized (or halo) only when at least 2 windows
agree in direction and the change clears its normal noise, with a stricter bar
the more siblings are checked; the rule and its constants are in
`ForecastingCore/forecasting_core/evaluation/promotion_siblings.py`. Shown while
planning (`GET /promotions/sibling-effects`) and stored with the promotion
(`uplift_snapshot.sibling_effects`). A SKU with nothing to report says why. It
never changes a forecast or a purchase quantity.

**Not done.** No automatic nightly measurement (button / `POST /promotions/evaluate-due`);
no activity-feed events; cannibalisation is shown, not applied to the siblings'
purchase quantities.
