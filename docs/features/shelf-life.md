# Shelf life and lots with expiry dates

For distributors of food, pharma and cosmetics: do not buy more than can be
sold before it expires, and see what is about to be lost.

## What it does

1. **Shelf life per product** (`inventory_stock.shelf_life_days`, optional):
   days a unit stays sellable after it is received. Editable on the product
   (Inventario, edit row), importable (stock file column "shelf_life_days" /
   "vida util"), and mappable in a stock sync (`shelf_life_days`, 1-3650).
   `0` on a write means "does not expire" and stores NULL.
2. **Lots with expiry dates** (`inventory_lots`, optional): a lot is units of one
   product in one warehouse sharing an expiry date. Recorded at reception (lot
   code + date per line on the reception form / `lines[].lot_code`,
   `lines[].expiry_date`), by hand (`POST /inventory/lots`, the "Vencimientos"
   bar on Inventario) or in bulk (`POST /inventory/lots/bulk`, all or nothing).
   Undoing a reception removes the lots it recorded.
3. **At-risk stock** (`GET /inventory/expiry-risk`, count and money on the
   Inventario bar): units that will not sell before they expire, with money at
   risk = units x unit cost. A lot with no unit cost is listed unpriced, never
   as zero.
4. **Purchase cap**: the Panel's recommended quantity is cut to
   `shelf_life_days x daily demand - usable stock`, where usable stock = on hand
   - units that will expire + units already on order. The cut is explained on
   the line's "por que" (`calc_explanation.shelf_life`: uncapped, capped,
   demand in shelf life, usable stock). A cap below the supplier's minimum
   order recommends 0 and says `below_moq` instead of quietly ordering the MOQ.
5. **Bell alerts**: the 08:00 UTC loop raises `inventory.lot_expiring` (warning)
   for a lot with stock left at 30 days, at 7 days and once on/after its date.
   Idempotent: the activity row records which threshold was raised.

## Model and limits

* FEFO (first-expired-first-out) against a constant daily demand: the forecast's
  own event-adjusted average, the same figure the recommendation uses. Worked
  example: lot of 50, expires in 10 days, demand 3/day -> sells 30, 20 at risk.
  When a lot expires with units left, demand moves on to the next lot from that
  day (`shelf_life_math.fefo_at_risk`).
* Lots record what was put on the shelf. When they add up to more than the stock
  on hand, the difference is treated as already sold, earliest expiry first;
  stock above the lots is "unlotted" and never reported at risk.
* Without a forecast only lots already past their date are counted (certain);
  nothing is projected, nothing is capped.
* Lots and the cap are tenant-wide per SKU. The per-warehouse view
  (`get_inventory_status_by_warehouse`) does not apply the cap.
* Alert thresholds (30 / 7 / 0 days) are constants, not a setting.
* Not done: lots from a stock *sync* (the sync keys one row per SKU+warehouse,
  so a lot row cannot be expressed there; use the bulk endpoint), the phone
  product editor has no shelf-life box, and the physical count does not read
  lots.

## How it stays invisible without data

* Both columns/tables are additive and optional: NULL shelf life and an empty
  `inventory_lots` for every existing company.
* `status_lots` returns an empty map, `assess` is never called for a product with
  neither, and the status row gains no new key (`shelf_life_days`, `expiry`,
  `calc_explanation.shelf_life` exist only on products that use them).
* The Inventario bar is one collapsed line saying that no lots are recorded.
* `tests/test_shelf_life.py::TestNothingChangesWithoutTheData` runs the existing
  path with another product's shelf life and lots present and asserts the
  product's whole status row is identical, plus a non-binding shelf life.
