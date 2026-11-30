"""Procurement intelligence (optional module `procurement`, route /compras-estrategicas).

Supplier quotations read from PDF/Excel/CSV, compared side by side; price gaps
between suppliers and branches; input-price trends; negotiation briefs. Reads
core tables (received purchase-order lines, suppliers, stock, fx) read-only and
writes only its own `procurement_*` tables. The statistics live in
`ForecastingCore/forecasting_core/procurement/`.
"""
