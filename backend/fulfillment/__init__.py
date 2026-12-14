"""Commitment fulfillment outlook (originally ported from the Rust API, retired
2026-11-30).

For each open committed-demand row: "will it be met on its delivery date?".
`core` is the arithmetic, `money` the money-at-risk rules, `data` the reads. The
plain-Python specs in `tests/reference/fulfillment_reference.py` and
`money_reference.py` are held to exact equality with `core` and `money` by
`backend/tests/test_port_commitment_outlook.py`.
"""
