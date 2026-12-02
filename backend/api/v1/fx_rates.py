"""Exchange rates and the conversion preview (multi-currency).

* `GET    /tenant/currency/rates`          the tenant's rates (current base currency)
* `POST   /tenant/currency/rates`          enter a rate (admin)
* `PATCH  /tenant/currency/rates/{id}`     correct a rate or its source note (admin)
* `DELETE /tenant/currency/rates/{id}`     remove a rate (admin)
* `GET    /tenant/currency/rates/resolve`  the rate in force for a currency on a date
* `POST   /tenant/currency/convert`        convert one amount, saying which rate was used

Ported from the Rust API. The rules are `backend/fx/reference.py` (exact
decimals, one half-up rounding to 2 decimals, the latest rate not after the
date, no rate means no conversion, never 1.0); `backend/fx/service.py` reads the
same table for purchase orders, budgets and the cash calendar. Rates are typed
by a person, never fetched from a feed; each has an optional source note. A rate
is stored for currency -> the tenant's base currency AT THE TIME, so relabelling
the base currency later makes the old rates stop applying (a missing rate, said
out loud) instead of silently meaning something else.

Reads are every role and a read key. Writes are admin only, like the base
currency setting itself: a rate moves every converted total.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.api.v1.currency import SUPPORTED
from backend.auth.guards import CurrentUser, get_current_user, require_admin
from backend.db.connection import query, query_one
from backend.errors import AppError
from backend.fx import reference as ref
from backend.fx import service as fx_service
from backend.schemas.common import ok

router = APIRouter(prefix="/tenant/currency", tags=["currency"])

MAX_NOTE_LENGTH = 200
# A rate may be entered ahead of its date (it is not used until then), but not
# years ahead; and nothing before the product existed.
MAX_DAYS_AHEAD = 366
EARLIEST = date(2000, 1, 1)
_I64 = 2 ** 63

_COLS = """id, currency, base_currency, rate::text AS rate, effective_date, source_note,
           created_by, created_at, updated_at"""


def _today() -> date:
    return datetime.now(timezone.utc).date()


# -- Errors -------------------------------------------------------------------

def _rate_invalid(err: ref.FxError) -> AppError:
    return AppError(
        "fx_rate_invalid",
        "The exchange rate must be a positive number with at most 10 decimals "
        "(between 0.0000000001 and 1000000000).",
        status_code=422, params={"field": "rate", "reason": err.code})


def _not_found() -> AppError:
    return AppError("fx_rate_not_found", "Exchange rate not found", status_code=404)


def _missing_rate(currency: str, base: str, on: date) -> AppError:
    return AppError(
        "fx_rate_missing", f"There is no {currency} to {base} exchange rate in force on {on}.",
        status_code=404, params={"currency": currency, "base_currency": base, "on": on.isoformat()})


def _code_of(raw: str) -> str:
    return raw.upper().strip()


def _unsupported(code: str) -> AppError:
    return AppError("currency_not_supported", f"Currency '{code}' is not supported.",
                    status_code=400, params={"code": code, "supported": sorted(SUPPORTED)})


def _validation(errors: list[dict]) -> RequestValidationError:
    return RequestValidationError(errors)


# -- Inputs -------------------------------------------------------------------

def _decimal(value: Any) -> Decimal:
    """A rate or an amount as the request spells it: a decimal string (exact) or
    a JSON number (taken through its shortest text; clients that need exactness
    send a string). A whole number beyond 64 bits goes through a float, as the
    Rust API did."""
    if isinstance(value, int) and not isinstance(value, bool) and not -_I64 <= value < _I64:
        value = float(value)
    return ref.to_decimal(value)


def _text(d: Decimal) -> str:
    """The shortest exact text of a decimal, never an exponent ("520.5")."""
    return format(d.normalize(), "f") if d != 0 else "0"


def _parse_date_field(raw: str) -> date:
    try:
        d = date.fromisoformat(raw.strip())
    except ValueError:
        raise AppError("fx_rate_date_invalid",
                       "The effective date must be a calendar date like 2026-10-05.",
                       status_code=422, params={"field": "effective_date"})
    if d < EARLIEST or d > _today() + timedelta(days=MAX_DAYS_AHEAD):
        raise AppError("fx_rate_date_invalid",
                       "The effective date is outside the allowed range (from 2000-01-01 to one year ahead).",
                       status_code=422, params={"field": "effective_date"})
    return d


# -- Storage ------------------------------------------------------------------

def _iso(value: Any) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _row_json(r: dict) -> dict:
    return {
        "id": r["id"],
        "currency": r["currency"],
        "base_currency": r["base_currency"],
        "rate": _text(Decimal(r["rate"])),
        "effective_date": r["effective_date"].isoformat(),
        "source_note": r["source_note"],
        "created_by": r["created_by"],
        "created_at": _iso(r["created_at"]),
        "updated_at": _iso(r["updated_at"]),
    }


def _resolve_rate(tenant_id: str, currency: str, base: str, on: date) -> Optional[dict]:
    """The rate in force for currency -> base on `on`, with its exact text.
    None when there is none (rule 4: never a substitute)."""
    rows = query(
        f"""SELECT {_COLS} FROM exchange_rates
             WHERE tenant_id = %s AND currency = %s AND base_currency = %s AND effective_date <= %s
             ORDER BY effective_date DESC""",
        (tenant_id, currency, base, on))
    found = ref.resolve_rate(rows, currency, base, on)
    return _row_json(found) if found is not None else None


def _event_details(row: dict) -> dict:
    return {k: row.get(k) for k in ("currency", "rate", "effective_date")}


# -- Reads --------------------------------------------------------------------

@router.get("/rates")
def list_rates(
    currency: Optional[str] = Query(None, max_length=8),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: CurrentUser = Depends(get_current_user),
):
    """List the company's exchange rates (every role), saying which one is in force today."""
    base = fx_service.base_currency(user.tenant_id)
    wanted = _code_of(currency) if currency is not None else None
    offset = min(offset, _I64 - 1)
    rows = query(
        f"""SELECT {_COLS} FROM exchange_rates
             WHERE tenant_id = %s AND base_currency = %s AND (%s::text IS NULL OR currency = %s)
             ORDER BY currency, effective_date DESC, id
             LIMIT %s OFFSET %s""",
        (user.tenant_id, base, wanted, wanted, limit, offset))
    total = query_one(
        """SELECT COUNT(*) AS n FROM exchange_rates
            WHERE tenant_id = %s AND base_currency = %s AND (%s::text IS NULL OR currency = %s)""",
        (user.tenant_id, base, wanted, wanted))["n"]
    # Rates entered under an earlier base currency no longer apply; say how
    # many, so the screen can explain why a currency shows no rate.
    other_base = query_one(
        "SELECT COUNT(*) AS n FROM exchange_rates WHERE tenant_id = %s AND base_currency <> %s",
        (user.tenant_id, base))["n"]

    # Which row is in force today, per currency (the first row of each
    # currency whose date is not in the future).
    day = _today()
    items = []
    seen_in_force: set[str] = set()
    for r in rows:
        m = _row_json(r)
        in_force = r["effective_date"] <= day and m["currency"] not in seen_in_force
        if in_force:
            seen_in_force.add(m["currency"])
        m["in_force"] = in_force
        items.append(m)
    return ok({
        "base_currency": base,
        "items": items,
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "other_base_count": int(other_base),
        "supported": sorted(SUPPORTED),
    })


@router.get("/rates/resolve")
def resolve(
    currency: Optional[str] = Query(None, max_length=8),
    on: Optional[str] = Query(None),
    user: CurrentUser = Depends(get_current_user),
):
    """The exchange rate in force for a currency on a date (default today); 404 when there is none."""
    errors: list[dict] = []
    if currency is None:
        errors.append({"type": "missing", "loc": ("query", "currency"), "msg": "Field required",
                       "input": None})
    day = _today()
    if on is not None:
        try:
            day = date.fromisoformat(on.strip())
        except ValueError:
            errors.append({
                "type": "date_from_datetime_parsing", "loc": ("query", "on"),
                "msg": "Input should be a valid date or datetime, invalid character in year",
                "input": on, "ctx": {"error": "invalid character in year"}})
    if errors:
        raise _validation(errors)
    code = _code_of(currency)
    base = fx_service.base_currency(user.tenant_id)
    if code not in SUPPORTED:
        raise _unsupported(code)
    if code == base:
        return ok({"currency": code, "base_currency": base, "on": day.isoformat(),
                   "same_currency": True, "rate": None})
    row = _resolve_rate(user.tenant_id, code, base, day)
    if row is None:
        raise _missing_rate(code, base, day)
    eff = date.fromisoformat(row["effective_date"])
    row["age_days"] = (day - eff).days
    return ok({"currency": code, "base_currency": base, "on": day.isoformat(),
               "same_currency": False, "rate": row})


class ConvertBody(BaseModel):
    currency: str = Field(min_length=1, max_length=8)
    amount: Any
    on: Optional[str] = Field(None, max_length=32)


@router.post("/convert")
def convert(body: ConvertBody, user: CurrentUser = Depends(get_current_user)):
    """A read-only preview: any role, a read key included."""
    try:
        amount = _decimal(body.amount)
    except ref.FxError as e:
        raise AppError("fx_amount_invalid", "The amount must be a non-negative number.",
                       status_code=422, params={"field": "amount", "reason": e.code})
    on = _parse_date_field(body.on) if body.on is not None else _today()
    code = _code_of(body.currency)
    if code not in SUPPORTED:
        raise _unsupported(code)
    base = fx_service.base_currency(user.tenant_id)
    if code == base:
        return ok({
            "amount": _text(amount), "currency": code, "base_currency": base,
            "on": on.isoformat(), "same_currency": True,
            "converted": ref.money_text(amount), "rate": None,
        })
    row = _resolve_rate(user.tenant_id, code, base, on)
    if row is None:
        raise _missing_rate(code, base, on)
    return ok({
        "amount": _text(amount), "currency": code, "base_currency": base,
        "on": on.isoformat(), "same_currency": False,
        "converted": ref.money_text(ref.convert(amount, Decimal(row["rate"]))),
        "rate": {"id": row["id"], "rate": row["rate"], "effective_date": row["effective_date"],
                 "source_note": row["source_note"]},
    })


# -- Writes (admin only) --------------------------------------------------------

class RateCreate(BaseModel):
    currency: str = Field(min_length=1, max_length=8)
    rate: Any
    effective_date: Optional[str] = Field(None, max_length=32)
    source_note: Optional[str] = Field(None, max_length=MAX_NOTE_LENGTH)


@router.post("/rates", status_code=201)
def create_rate(body: RateCreate, user: CurrentUser = Depends(require_admin)):
    base = fx_service.base_currency(user.tenant_id)
    code = _code_of(body.currency)
    if code not in SUPPORTED:
        raise _unsupported(code)
    if code == base:
        raise AppError(
            "fx_rate_currency_is_base",
            "A rate is for a currency other than the company's own; the company's currency needs none.",
            status_code=422, params={"currency": code, "base_currency": base})
    try:
        rate = ref.parse_rate(_decimal(body.rate))
    except ref.FxError as e:
        raise _rate_invalid(e)
    effective = _parse_date_field(body.effective_date) if body.effective_date is not None else _today()
    note = (body.source_note or "").strip() or None

    inserted = query_one(
        f"""INSERT INTO exchange_rates
                (id, tenant_id, currency, base_currency, rate, effective_date, source_note, created_by)
            VALUES (%s, %s, %s, %s, %s::numeric, %s, %s, %s)
            ON CONFLICT (tenant_id, currency, base_currency, effective_date) DO NOTHING
            RETURNING {_COLS}""",
        (uuid.uuid4().hex, user.tenant_id, code, base, _text(rate), effective, note, user.user_id))
    if inserted is None:
        raise AppError("fx_rate_exists",
                       "There is already a rate for that currency on that date; edit it instead.",
                       status_code=409,
                       params={"currency": code, "effective_date": effective.isoformat()})
    row = _row_json(inserted)
    record_event(user.tenant_id, user.user_id, "currency_rate.created", resource=row["id"],
                 details=_event_details(row))
    return ok(row)


class RateUpdate(BaseModel):
    rate: Any = None
    source_note: Optional[str] = Field(None, max_length=MAX_NOTE_LENGTH)


@router.patch("/rates/{rate_id}")
def update_rate(rate_id: str, body: RateUpdate, user: CurrentUser = Depends(require_admin)):
    new_rate = None
    if body.rate is not None:
        try:
            new_rate = ref.parse_rate(_decimal(body.rate))
        except ref.FxError as e:
            raise _rate_invalid(e)
    set_note = "source_note" in body.model_fields_set
    if new_rate is None and not set_note:
        raise AppError("fx_rate_nothing_to_change", "Send a new rate or a new source note.",
                       status_code=422)
    note = (body.source_note or "").strip() or None if set_note else None
    updated = query_one(
        f"""UPDATE exchange_rates
               SET rate = COALESCE(%s::numeric, rate),
                   source_note = CASE WHEN %s THEN %s ELSE source_note END,
                   updated_at = NOW()
             WHERE tenant_id = %s AND id = %s
         RETURNING {_COLS}""",
        (_text(new_rate) if new_rate is not None else None, set_note, note, user.tenant_id, rate_id))
    if updated is None:
        raise _not_found()
    row = _row_json(updated)
    record_event(user.tenant_id, user.user_id, "currency_rate.changed", resource=rate_id,
                 details=_event_details(row))
    return ok(row)


@router.delete("/rates/{rate_id}")
def delete_rate(rate_id: str, user: CurrentUser = Depends(require_admin)):
    gone = query_one(
        f"DELETE FROM exchange_rates WHERE tenant_id = %s AND id = %s RETURNING {_COLS}",
        (user.tenant_id, rate_id))
    if gone is None:
        raise _not_found()
    row = _row_json(gone)
    record_event(user.tenant_id, user.user_id, "currency_rate.deleted", resource=rate_id,
                 details=_event_details(row))
    return ok({"deleted": True, "id": rate_id})
