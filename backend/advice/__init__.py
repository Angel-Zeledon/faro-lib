"""Advice over a company's own data, in three places: the purchasing panel on
/compras (`GET /ai/advice`), the 08:00 digest (`digest.py`) and one product's
explanation (`POST /ai/narrative/forecast-explanation`, `sku.py`).

Rules decide what is said (`candidates.py`); a model, when there is one, only
rewords it, and every figure it writes is checked (`service.py`). Cached per
change of facts (`cache.py`).
"""
