"""Supplier electronic invoices (XML) as the reception of a purchase order.

  POST   /inventory/einvoices/import        upload one or more XML files -> drafts
  GET    /inventory/einvoices               imported invoices (drafts and confirmed)
  GET    /inventory/einvoices/{id}          the draft reception (or the history)
  POST   /inventory/einvoices/{id}/confirm  book the reception (a person's decision)
  DELETE /inventory/einvoices/{id}          discard a draft

See `inventory/einvoice_service.py` for the rules.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user, require_analyst_or_above
from backend.errors import AppError
from backend.inventory import einvoice_service as svc
from backend.inventory import reception_service as rec_svc
from backend.inventory.einvoice_parse import MAX_XML_BYTES
from backend.schemas.common import ok

router = APIRouter(prefix="/inventory", tags=["inventory-einvoices"])


class ReceivedOverride(BaseModel):
    line_no: int
    qty: float = Field(ge=0)


class ConfirmBody(BaseModel):
    # The order to receive against, when the automatic match is not the right one.
    po_log_id: Optional[str] = None
    # Quantity that really arrived, for the lines where it differs from the paper.
    received: Optional[list[ReceivedOverride]] = None


@router.post("/einvoices/import", status_code=200)
async def import_einvoices(
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Read the XML files and store each invoice as a DRAFT. Nothing is received."""
    if len(files) > svc.MAX_FILES:
        raise AppError("einvoice_too_many_files", "Too many files in one upload",
                       status_code=413, params={"max": svc.MAX_FILES})
    payload: list[tuple[str, bytes]] = []
    for f in files:
        content = await f.read(MAX_XML_BYTES + 1)
        payload.append((f.filename or "invoice.xml", content))
    results = svc.import_files(user.tenant_id, user.user_id, payload)
    return ok({"results": results})


@router.get("/einvoices")
def list_einvoices(
    status: Optional[str] = Query(None, pattern="^(draft|confirmed)$"),
    user: CurrentUser = Depends(get_current_user),
):
    return ok(svc.list_invoices(user.tenant_id, status))


@router.get("/einvoices/{invoice_id}")
def get_einvoice(
    invoice_id: str,
    po_log_id: Optional[str] = None,
    user: CurrentUser = Depends(get_current_user),
):
    return ok(svc.get_invoice(user.tenant_id, invoice_id,
                              allowed=wscope.allowed_po_ids(user), po_log_id=po_log_id))


@router.post("/einvoices/{invoice_id}/confirm")
def confirm_einvoice(
    invoice_id: str,
    body: Optional[ConfirmBody] = None,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    """Book the draft as the order's reception through the normal reception path
    (over-reception refused, all or nothing) and record the invoiced prices."""
    body = body or ConfirmBody()
    received = {r.line_no: r.qty for r in body.received} if body.received else None
    result = svc.confirm(user.tenant_id, user.user_id, invoice_id,
                         allowed=wscope.allowed_po_ids(user),
                         po_log_id=body.po_log_id, received=received)
    po_row = rec_svc.get_po(user.tenant_id, result["po_log_id"]) or {}
    record_event(
        user.tenant_id, user.user_id, "purchase.reception_recorded",
        resource=result["po_log_id"],
        details={
            "reference": result["reference"],
            "sku_count": len(result["received"]),
            "units": sum(r["received_qty"] for r in result["received"]),
            "warehouse": po_row.get("destination_warehouse"),
        },
    )
    record_event(
        user.tenant_id, user.user_id, "purchase.einvoice_received",
        resource=result["po_log_id"],
        details={
            "reference": result["reference"],
            "invoice_number": result["invoice_number"],
            "supplier": result["supplier"],
            "prices_changed": len(result["prices_recorded"]),
        },
    )
    return ok(result)


@router.delete("/einvoices/{invoice_id}")
def discard_einvoice(
    invoice_id: str,
    user: CurrentUser = Depends(require_analyst_or_above),
):
    svc.discard(user.tenant_id, invoice_id)
    return ok({"discarded": True})
