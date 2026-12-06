"""Procurement intelligence (optional module `procurement`): supplier quotations,
their comparison, price gaps, input-price forecast and negotiation briefs.

Every route answers 409 `module_not_enabled` for a company that has the module
off (`module_user`). Reading a file writes nothing; saving a quotation is a
separate, explicit call with the lines a person confirmed.
"""
import json
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.api.v1.modules import module_user
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.errors import AppError
from backend.modules.procurement import files as quote_files
from backend.modules.procurement import service as svc
from backend.schemas.common import ok

router = APIRouter(prefix="/procurement", tags=["procurement"])

_read = module_user("procurement", get_current_user)
_write = module_user("procurement", require_analyst_or_above)


class QuoteLineIn(BaseModel):
    code: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=500)
    sku: Optional[str] = Field(default=None, max_length=200)
    match_method: Optional[str] = Field(default=None, max_length=40)
    match_confidence: Optional[float] = Field(default=None, ge=0, le=1)
    quantity: Optional[float] = None
    unit_price: float
    delivery_days: Optional[int] = Field(default=None, ge=0, le=3650)
    moq: Optional[float] = None
    valid_until: Optional[str] = None


class QuoteIn(BaseModel):
    supplier_name: str = Field(max_length=200)
    quote_ref: Optional[str] = Field(default=None, max_length=100)
    currency: Optional[str] = Field(default=None, max_length=8)
    source_filename: Optional[str] = Field(default=None, max_length=300)
    source_kind: Optional[str] = Field(default=None, max_length=20)
    client_token: Optional[str] = Field(default=None, max_length=100)
    valid_until: Optional[str] = None
    shipment_cost: Optional[float] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    lines: list[QuoteLineIn]


@router.get("/suppliers")
def suppliers(user: CurrentUser = Depends(_read)):
    """List supplier names.

    Names known from suppliers, received purchase orders and saved quotes, for pickers.
    """
    return ok(svc.list_suppliers(user.tenant_id))


@router.post("/quotes/parse")
async def parse_quote(
    file: UploadFile = File(...),
    mapping: Optional[str] = Form(default=None),
    use_ai: bool = Form(default=False),
    user: CurrentUser = Depends(_write),
):
    """Read a quotation file.

    Turns a PDF, Excel or CSV quotation into lines (with SKU matches and confidences) for a person to review. Nothing is saved.
    """
    m: Optional[dict[str, Any]] = None
    if mapping:
        try:
            m = json.loads(mapping)
            if not isinstance(m, dict):
                raise ValueError
        except ValueError:
            raise AppError("procurement_mapping_invalid", "The column mapping must be a JSON object.",
                           status_code=422)
    data = await file.read(quote_files.MAX_BYTES + 1)
    return ok(svc.parse_file(user.tenant_id, file.filename or "", data, m, use_ai))


@router.post("/quotes", status_code=201)
def save_quote(body: QuoteIn, user: CurrentUser = Depends(_write)):
    """Save a supplier quotation.

    Stores the lines a person reviewed and confirmed; lines without a product are kept but excluded from comparison.
    """
    q = svc.save_quote(user.tenant_id, user.user_id, body.model_dump())
    if not q.get("deduplicated"):
        record_event(user.tenant_id, user.user_id, "procurement.quote_saved", resource=q["id"],
                     details={"supplier": q["supplier_name"], "lines": len(q["lines"])})
    return ok(q)


@router.get("/quotes")
def list_quotes(user: CurrentUser = Depends(_read)):
    """List saved supplier quotations.

    Newest first, with how many lines each has and how many have no product.
    """
    return ok(svc.list_quotes(user.tenant_id))


@router.get("/quotes/{quote_id}")
def get_quote(quote_id: str, user: CurrentUser = Depends(_read)):
    """Get one supplier quotation with its lines.

    Answers 404 for a quotation of another company.
    """
    return ok(svc.get_quote(user.tenant_id, quote_id))


@router.delete("/quotes/{quote_id}")
def delete_quote(quote_id: str, user: CurrentUser = Depends(_write)):
    """Delete a supplier quotation.

    Removes the quotation and its lines; they stop entering the comparison.
    """
    q = svc.delete_quote(user.tenant_id, quote_id)
    record_event(user.tenant_id, user.user_id, "procurement.quote_deleted", resource=quote_id,
                 details={"supplier": q["supplier_name"], "lines": len(q["lines"])})
    return ok({"id": quote_id, "deleted": True})


@router.get("/comparison")
def comparison(sku: Optional[str] = Query(default=None, max_length=200), user: CurrentUser = Depends(_read)):
    """Compare open quotes per product.

    Latest valid quote per supplier, converted to the company currency, ranked by landed or unit price, with the saving against the last price paid.
    """
    return ok(svc.comparison(user.tenant_id, sku, wscope.scope_names(user)))


@router.get("/price-gaps")
def price_gaps(months: Optional[int] = Query(default=None), min_gap_pct: float = Query(default=1.0, ge=0, le=100),
               user: CurrentUser = Depends(_read)):
    """Price gaps across suppliers and branches.

    Products bought at different average prices in the window, with the saving at the best price.
    """
    return ok(svc.price_gaps(user.tenant_id, months, min_gap_pct, wscope.scope_names(user)))


@router.get("/price-forecast")
def price_forecast(sku: str = Query(max_length=200), user: CurrentUser = Depends(_read)):
    """Forecast the price of a product.

    Robust trend of received purchase costs with an 80% interval; refuses with a code when history is too short.
    """
    return ok(svc.price_forecast(user.tenant_id, sku, scope=wscope.scope_names(user)))


@router.get("/negotiation-brief")
def negotiation_brief(
    supplier: str = Query(max_length=200),
    months: Optional[int] = Query(default=None),
    walk_away_premium_pct: Optional[float] = Query(default=None),
    narrative: bool = Query(default=False),
    lang: str = Query(default="es", max_length=5),
    user: CurrentUser = Depends(_read),
):
    """Negotiation brief for a supplier.

    Volume, performance, price versus the best alternative, target and walk-away prices, rule-based findings and an optional AI-written text.
    """
    return ok(svc.negotiation_brief(user.tenant_id, supplier, months, walk_away_premium_pct, narrative, lang,
                                    wscope.scope_names(user)))
