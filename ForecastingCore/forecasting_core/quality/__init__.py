"""Industrial quality and production waste (the optional `quality` module).

One entry point, `analyze_quality`, turns a table of production runs (one row
per run: when, which line/product/raw-material lot, numeric process parameters,
input and scrap) into:

  * a waste summary (waste %, units, cost of waste when unit costs are known),
  * a multivariate model of scrap % from the parameters, with an honest
    cross-validated error,
  * per-parameter influence and the parameter ranges of the best runs,
  * statistical process control (limits from a baseline window, Western
    Electric rules) on every parameter and on the scrap rate,
  * a raw-material lot effect test,
  * recommendations as structured items (code + params) and English text.

Nothing here touches a database or the network.
"""
from forecasting_core.quality.analyze import analyze_quality
from forecasting_core.quality.errors import QualityRefused
from forecasting_core.quality.settings import MIN_RUNS

__all__ = ["analyze_quality", "QualityRefused", "MIN_RUNS"]
