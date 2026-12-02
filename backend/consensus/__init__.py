"""S&OP forecast consensus (ported from `backend-rs/src/consensus` and
`routes/consensus.rs`).

Each function (sales, finance, operations) submits an adjustment, in basis
points, to the statistical forecast of a SKU for a period, with a reason. A
tenant rule turns the current submissions into one consensus percentage per SKU
and period (`arithmetic.consensus_lines`), a person with the authority approves
the frozen result, and ONLY an approved version reaches planning
(`inventory/forecast_adjustment_service.py`).
"""
