"""Optional module "Precios y márgenes" (backend/modules/pricing/).

Every route answers 409 `module_not_enabled` for a company that has the module
off. Reads need a signed-in user; anything that records or decides needs an
analyst or above. The sale price of a stock row changes only through an
approval and only when the company switched that option on in its settings.
"""
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import BaseModel, Field

from backend.api.v1.modules import module_user
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.db.connection import query
from backend.errors import AppError
from backend.inventory import dead_capital as dead_capital_svc
from backend.modules.pricing import analysis, clearance, ledger, recommend
from backend.modules.pricing import settings as cfg_svc
from backend.schemas.common import ok

router = APIRouter(prefix="/pricing", tags=["pricing"])


def _pricing_user(guard):
    """The role `guard`, the module on, and a caller who sees every warehouse.

    Everything here is company-wide: a product has one price for the company,
    suggestions are judged on its stock summed over every warehouse, and an
    approval writes the sale price on every warehouse's row. Those totals cannot
    be recomputed over a subset, so a warehouse-scoped user is refused
    (`warehouse_scope_company_totals`), as on every other company-wide screen.
    The module check runs first: a company that has it off is told so."""
    module_dep = module_user("pricing", guard)

    def dep(user: CurrentUser = Depends(module_dep)) -> CurrentUser:
        wscope.require_company_wide(user)
        return user
    return dep


reader = _pricing_user(get_current_user)
writer = _pricing_user(require_analyst_or_above)

MAX_IMPORT_BYTES = 5 * 1024 * 1024


class SettingsBody(BaseModel):
    min_margin_pct: Optional[float] = None
    max_step_pct: Optional[float] = None
    target_coverage_days: Optional[float] = None
    competitor_band_pct: Optional[float] = None
    write_sale_price: Optional[bool] = None
    clear_competitor_band: bool = False


class AnalysisBody(BaseModel):
    session_id: Optional[str] = Field(default=None, max_length=100)


class PriceBody(BaseModel):
    sku: str = Field(min_length=1, max_length=200)
    price: float
    effective_date: Optional[str] = None
    note: Optional[str] = Field(default=None, max_length=500)


class CompetitorBody(BaseModel):
    sku: str = Field(min_length=1, max_length=200)
    competitor: str = Field(min_length=1, max_length=120)
    price: float
    observed_on: Optional[str] = None
    url: Optional[str] = Field(default=None, max_length=500)


class SimulateBody(BaseModel):
    sku: str = Field(min_length=1, max_length=200)
    new_price: float
    elasticity: Optional[float] = None
    horizon_days: int = 30


@router.get("/overview")
def overview(user: CurrentUser = Depends(reader)):
    """Pricing module overview: the last analysis, counts, open suggestions and the company's settings."""
    tid = user.tenant_id
    counts = query(
        """SELECT (SELECT COUNT(*) FROM pricing_recommendations WHERE tenant_id = %s AND status = 'proposed') AS open_recs,
                  (SELECT COUNT(*) FROM pricing_price_log WHERE tenant_id = %s) AS price_log,
                  (SELECT COUNT(DISTINCT sku) FROM pricing_competitor_prices WHERE tenant_id = %s) AS competitor_skus""",
        (tid, tid, tid))[0]
    return ok({**analysis.overview(tid), "settings": cfg_svc.get(tid),
               "open_recommendations": int(counts["open_recs"]),
               "price_log_entries": int(counts["price_log"]),
               "competitor_skus": int(counts["competitor_skus"])})


@router.get("/settings")
def get_settings(user: CurrentUser = Depends(reader)):
    """The company's pricing guard-rails and the sale-price write option."""
    return ok(cfg_svc.get(user.tenant_id))


@router.put("/settings")
def put_settings(body: SettingsBody, user: CurrentUser = Depends(writer)):
    """Change the pricing guard-rails or the sale-price write option (audited)."""
    changes = body.model_dump(exclude_none=True)
    clear = changes.pop("clear_competitor_band", False)
    if clear:
        changes["competitor_band_pct"] = None
    return ok(cfg_svc.update(user.tenant_id, user.user_id, changes))


@router.post("/analysis/run")
def run_analysis(body: AnalysisBody, user: CurrentUser = Depends(writer)):
    """Estimate price elasticity for every SKU from the active session's sales file."""
    return ok(analysis.run(user.tenant_id, user.user_id, body.session_id))


@router.get("/elasticity")
def list_elasticity(search: Optional[str] = Query(default=None, max_length=200),
                    limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0),
                    user: CurrentUser = Depends(reader)):
    """Elasticity per SKU with its confidence interval, or the code explaining why none exists."""
    return ok(analysis.list_elasticity(user.tenant_id, search, limit, offset))


# `{sku:path}`: a SKU may contain "/" (the screen sends it percent-encoded, but
# the server decodes it before routing). The suffix route is declared first.
@router.get("/skus/{sku:path}/price-history")
def sku_price_history(sku: str, user: CurrentUser = Depends(reader)):
    """The prices a SKU actually sold at, as runs of constant price from the sales file."""
    return ok(analysis.price_history(user.tenant_id, sku))


@router.get("/skus/{sku:path}")
def sku_detail(sku: str, user: CurrentUser = Depends(reader)):
    """One SKU's inputs, elasticity, current suggestion, competitor position and price log."""
    return ok(recommend.sku_detail(user.tenant_id, sku))


@router.post("/recommendations/generate")
def generate(user: CurrentUser = Depends(writer)):
    """Compute price suggestions for every SKU and store the actionable ones for approval."""
    return ok(recommend.generate(user.tenant_id, user.user_id))


@router.get("/recommendations")
def list_recommendations(status: str = Query(default="proposed", pattern="^(proposed|approved|dismissed|superseded)$"),
                         limit: int = Query(default=200, ge=1, le=1000),
                         user: CurrentUser = Depends(reader)):
    """Price suggestions by status (open by default)."""
    return ok(recommend.list_recommendations(user.tenant_id, status, limit))


@router.post("/recommendations/{rec_id}/approve")
def approve(rec_id: str, user: CurrentUser = Depends(writer)):
    """Approve a suggestion: records the price in the log; writes the stock sale price only if the company enabled that."""
    return ok(recommend.approve(user.tenant_id, user.user_id, rec_id))


@router.post("/recommendations/{rec_id}/dismiss")
def dismiss(rec_id: str, user: CurrentUser = Depends(writer)):
    """Dismiss an open price suggestion without changing any price."""
    return ok(recommend.dismiss(user.tenant_id, user.user_id, rec_id))


@router.post("/simulate")
def simulate(body: SimulateBody, user: CurrentUser = Depends(reader)):
    """What-if: expected units, revenue, margin and stock coverage for a typed price."""
    # A read: it computes, stores nothing.
    return ok(recommend.simulate(user.tenant_id, body.sku, body.new_price, body.elasticity,
                                 body.horizon_days))


@router.get("/clearance")
def clearance_view(window_days: int = Query(default=dead_capital_svc.DEFAULT_WINDOW_DAYS, ge=7, le=365,
                                            description="Minimum days without a stock decrease, as on the dead-capital list"),
                   weeks: int = Query(default=clearance.DEFAULT_WEEKS, ge=1, le=52,
                                      description="Clearance horizon in weeks: the target coverage of a markdown"),
                   user: CurrentUser = Depends(reader)):
    """Dead capital priced for clearance: floor price, deepest discount and money recovered at the floor; a markdown only where demand and a significant elasticity exist."""
    # A read: it computes, stores nothing.
    return ok(clearance.clearance(user.tenant_id, window_days, weeks))


@router.get("/price-log")
def price_log(sku: Optional[str] = Query(default=None, max_length=200),
              limit: int = Query(default=200, ge=1, le=1000), user: CurrentUser = Depends(reader)):
    """The prices recorded in this module, newest first."""
    return ok(ledger.list_price_log(user.tenant_id, sku, limit))


@router.post("/price-log", status_code=201)
def record_price(body: PriceBody, user: CurrentUser = Depends(writer)):
    """Record a price the company set for a SKU in the module's price log."""
    return ok(ledger.record_price(user.tenant_id, user.user_id, body.sku, body.price,
                                  body.effective_date, body.note))


@router.get("/competitors")
def competitors(user: CurrentUser = Depends(reader)):
    """Our price against the competitors on file, one row per product with data."""
    tid = user.tenant_id
    summary = ledger.competitor_summary(tid)
    ours = {r["sku"]: float(r["sale_price"]) for r in query(
        "SELECT sku, sale_price FROM inventory_stock WHERE tenant_id = %s AND sale_price IS NOT NULL", (tid,))}
    ours.update(ledger.latest_logged_prices(tid))
    rows = []
    for sku, s in sorted(summary.items()):
        rows.append({"sku": sku, "our_price": ours.get(sku), "position": ledger.position(ours.get(sku), s),
                     **s})
    return ok({"items": rows, "stale_after_days": ledger.STALE_DAYS})


@router.get("/competitors/{sku:path}/history")
def competitor_history(sku: str, user: CurrentUser = Depends(reader)):
    """Every competitor price recorded for a SKU, newest first."""
    return ok(ledger.competitor_history(user.tenant_id, sku))


@router.post("/competitors", status_code=201)
def add_competitor(body: CompetitorBody, user: CurrentUser = Depends(writer)):
    """Record a competitor price a person saw (no scraping)."""
    return ok(ledger.add_competitor_price(user.tenant_id, user.user_id, body.sku, body.competitor,
                                          body.price, body.observed_on, body.url))


@router.post("/competitors/import")
def import_competitors(file: UploadFile = File(...), user: CurrentUser = Depends(writer)):
    """Import competitor prices from a CSV or Excel file; invalid rows are reported, not stored."""
    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        # Both ceilings, because the sentence the screen shows names both.
        raise AppError("pricing_import_too_large", "The file is over 5 MB", status_code=413,
                       params={"max": ledger.MAX_IMPORT_ROWS, "max_mb": 5})
    return ok(ledger.import_competitor_prices(user.tenant_id, user.user_id, file.filename or "", content))
