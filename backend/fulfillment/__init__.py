"""Commitment fulfillment outlook (ported from `backend-rs/src/fulfillment/`).

For each open committed-demand row: "will it be met on its delivery date?".
`core` is the arithmetic, `money` the money-at-risk rules, `data` the reads. The
plain-Python specs in `tests/contract/fulfillment_reference.py` and
`money_reference.py` are held to exact equality with `core` and `money` by
`backend/tests/test_port_commitment_outlook.py`.
"""
