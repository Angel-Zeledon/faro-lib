# Module: Strategic purchasing and supplier negotiation (`procurement`)

Optional module, off by default; route `/compras-estrategicas`. An administrator
switches it on in Configuración. Every route answers 409 `module_not_enabled` for
a company that has it off. It reads core tables read-only and writes only its own
`procurement_*` tables.

## What it does

1. **Quotes.** A supplier quotation is uploaded as PDF, Excel (.xlsx/.xlsm) or
   CSV. `POST /procurement/quotes/parse` reads it and **writes nothing**: it
   returns the lines for a person to review. Tables are read by column mapping
   (aliases in English and Spanish, the header row is found under a letterhead,
   the mapping can be overridden per field). PDF text is read with `pypdf`
   (pure Python, pinned in `backend/requirements.txt`) and lines are recognised
   by heuristics: trailing numbers are classified by arithmetic
   (qty x price = total); header facts (currency code, validity, lead time)
   apply to every line that lacks its own. A scanned PDF (no text layer) is
   refused with `procurement_pdf_no_text`. An optional AI extraction
   (`use_ai`) goes through `backend/advice` -> `get_llm_client`; any failure keeps
   the heuristic lines and returns a warning, never an error. Lines are matched
   to SKUs: exact code (case/punctuation-insensitive) = confidence 1.0, else fuzzy
   description (>= 0.6, capped at 0.99, flagged ambiguous when the runner-up is
   within 0.05). `POST /procurement/quotes` stores what the person confirmed.
2. **Comparison.** `GET /procurement/comparison`: per SKU, the latest still-valid
   line per supplier, price converted with `backend/fx` rates (no rate -> shown,
   never ranked), shipment cost spread over the quote's lines by value (needs a
   quantity on every line, else landed is unknown), supplier on-time and fill rate
   from the scorecard, best option (landed price when every rankable option has
   one, else unit price) and the saving against the last price paid (can be
   negative; never clamped).
3. **Price gaps.** `GET /procurement/price-gaps?months=`: same SKU bought at
   different average prices across (supplier, warehouse) in the window, from
   received PO lines. Saving = sum over groups of qty x (group average - best
   group average). Gaps under 1% are not reported.
4. **Input price forecast.** `GET /procurement/price-forecast?sku=`: Theil-Sen trend
   (median of pairwise slopes) over received-cost observations of the last 36
   months, 80% interval (noise = 1.4826 x MAD of residuals, widened by the
   10-90 percentile slope band). Refuses with
   `procurement_insufficient_price_history` (+ counts) under 5 distinct dates or
   60 days of span. Code: `ForecastingCore/forecasting_core/procurement/price_history.py`.
5. **Negotiation brief.** `GET /procurement/negotiation-brief?supplier=`: volume
   (last 12 months by default), share of total purchases, on-time/fill rate,
   per-SKU own price vs the best alternative (another supplier's last received
   price or an open quote), target = that alternative, walk-away = alternative +
   premium (default 3%, caller-settable), trend, potential saving, and rule-based
   findings as `{code, params}` (the screen words them in the user's language;
   `text` is the English rendering). With no alternative, no target or walk-away is
   invented. `narrative=true` adds an AI-written text when a provider answers;
   otherwise `narrative_status` says why. Copy and print are in the screen.

## Data it needs

Received purchase orders (`inventory_po_items` + `inventory_po_log`, status
approved/modified, reception received/partial, with a received quantity and unit
cost; foreign-currency lines use the value converted when the order was written
and are left out, counted, if it could not be converted). Quotes the person saves.
The SKU catalogue (`inventory_stock`) for matching.

## Limits

- Scanned PDFs are not read (no OCR). Heuristic PDF reading expects one line item
  per text line; unusual layouts need the AI option or a manual fix in the review.
- The quote file itself is not kept, only its name and the confirmed lines.
- The price trend is an extrapolation of past purchases, not market intelligence.
- Prices are "received cost", not invoice prices.

## Tables

`procurement_quotes`, `procurement_quote_lines` (both `ON DELETE CASCADE` from
`tenants`, listed in the tenant export and erasure).

## Routes (tag `procurement`, exposed to API keys)

`GET /procurement/suppliers`, `POST /procurement/quotes/parse`,
`POST|GET /procurement/quotes`, `GET|DELETE /procurement/quotes/{id}`,
`GET /procurement/comparison`, `GET /procurement/price-gaps`,
`GET /procurement/price-forecast`, `GET /procurement/negotiation-brief`.
Writes need analyst; reads any signed-in role.

## Tests

`backend/tests/test_module_procurement.py`, `ForecastingCore/tests/test_procurement.py`.
