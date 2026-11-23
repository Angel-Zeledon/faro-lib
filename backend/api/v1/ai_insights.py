"""
AI Insights API — narrative intelligence layer.
Generates natural language narratives from structured business data.
"""

import logging

from backend.errors import internal_error
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from backend.api.v1.currency import currency_of
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user
from backend.schemas.common import ok
from backend.sessions import planning_service
from backend.sessions.planning_scope import refuse_non_planning_session

router = APIRouter(
    prefix="/ai", tags=["ai-insights"],
)
log = logging.getLogger(__name__)


# ── Request models ─────────────────────────────────────────────────────────────

# `language` is the reader's active UI language, sent by the frontend. It only
# reaches the model as an answer instruction — nothing in the rule-based path
# branches on it, so an unknown value degrades to the anchor market's Spanish
# rather than failing the request.
class MorningNarrativeRequest(BaseModel):
    session_id:  str
    profile:     str = 'distributor'
    language:    str = 'es'


class InventoryInsightRequest(BaseModel):
    session_id: str
    profile:    str = 'distributor'
    language:   str = 'es'


class ForecastExplanationRequest(BaseModel):
    sku:        str
    session_id: str
    profile:    str = 'distributor'
    language:   str = 'es'


class SuggestedQuestionsRequest(BaseModel):
    profile:         str  = 'distributor'
    has_inventory:   bool = True
    has_production:  bool = False


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/narrative/morning")
def morning_narrative(
    body: MorningNarrativeRequest,
    user: CurrentUser = Depends(get_current_user),
):
    """
    Generates an executive morning briefing narrative from the inventory briefing data.
    Adapts language and focus to the business profile.
    """
    wscope.require_company_wide(user)  # company totals: not for a warehouse-scoped user
    from backend.inventory.service import get_morning_briefing
    from backend.ai.narrative_service import generate_morning_narrative

    # Outside the try: the refusal is a 409 with its own code, not a 500.
    refuse_non_planning_session(user.tenant_id, body.session_id)
    try:
        # Read the briefing in the tenant's ACTIVE planning period — the same
        # resolution /inventory/morning-briefing uses for the KPI tile. Without
        # it, a weekly/monthly session's per-period demand is misread as daily
        # and the narrative's risk count contradicts the KPIs on the same screen.
        period   = planning_service.get_planning(user.tenant_id).get("period", "daily")
        briefing = get_morning_briefing(user.tenant_id, body.session_id, period=period)
        # Resolved once per request: the narrative's key points and its
        # rule-based fallback quote money, and this reader is a DB query.
        result   = generate_morning_narrative(briefing, body.profile,
                                              currency_of(user.tenant_id),
                                              language=body.language,
                                              tenant_id=user.tenant_id)
        return ok(result)
    except Exception as e:
        log.error("Morning narrative error: %s", e)
        raise internal_error(e, "ai_insights")


@router.post("/narrative/inventory")
def inventory_insight(
    body: InventoryInsightRequest,
    user: CurrentUser = Depends(get_current_user),
):
    """
    Generates a concise insight about the current inventory state.
    """
    wscope.require_company_wide(user)  # company totals: not for a warehouse-scoped user
    from backend.inventory.service import get_inventory_status
    from backend.ai.narrative_service import generate_inventory_insight

    refuse_non_planning_session(user.tenant_id, body.session_id)
    try:
        period = planning_service.get_planning(user.tenant_id).get("period", "daily")
        items  = get_inventory_status(user.tenant_id, body.session_id, period=period)
        result = generate_inventory_insight(items, body.profile,
                                           currency_of(user.tenant_id),
                                           language=body.language,
                                           tenant_id=user.tenant_id,
                                           period=period)
        return ok(result)
    except Exception as e:
        log.error("Inventory insight error: %s", e)
        raise internal_error(e, "ai_insights")


@router.post("/narrative/forecast-explanation")
def forecast_explanation(
    body: ForecastExplanationRequest,
    user: CurrentUser = Depends(get_current_user),
):
    """
    Explains a specific SKU's inventory signal and recommendation in plain language.
    """
    # The docstring above is the published API description (public-api.json);
    # what the answer holds, since 2026-11-09 (`backend/advice/sku.py`):
    # built from the product's own row of the stock signal. `explanation_code` /
    # `explanation_params` are the reorder sentence and `lines` the breakdown,
    # caveats and next step, each a code + params for the reader's catalogue.
    # With a model, `explanation` is its rewording — only when every figure in
    # it is found in the row (`source: "ai"`); otherwise the rule text
    # (`fallback: true`, `reason` says why, `unverified` lists rejected figures).
    wscope.require_company_wide(user)  # company totals: not for a warehouse-scoped user
    from backend.advice import sku as sku_advice
    from backend.formatting import money
    from backend.inventory.service import _coverage_unit, get_inventory_status

    try:
        # The run's own grain first, as /inventory/status reads it: one step
        # of a weekly run is a week of demand, and explaining it at the
        # company's daily period described a row the panel never showed.
        period   = (planning_service.period_of_session(user.tenant_id, body.session_id)
                    or planning_service.get_planning(user.tenant_id).get("period", "daily"))
        items    = get_inventory_status(user.tenant_id, body.session_id, period=period)
        sku_data = next((i for i in items if i['sku'] == body.sku), None)
        if not sku_data:
            raise HTTPException(status_code=404, detail=f"SKU '{body.sku}' not found in inventory status")
        currency = currency_of(user.tenant_id)
        result = sku_advice.explain(
            tenant_id=user.tenant_id, session_id=body.session_id, item=sku_data,
            language=body.language, coverage_unit=_coverage_unit(period),
            money=lambda amount: money(float(amount or 0), currency=currency),
        )
        return ok(result)
    except HTTPException:
        raise
    except Exception as e:
        log.error("Forecast explanation error: %s", e)
        raise internal_error(e, "ai_insights")


@router.get("/advice")
def purchasing_advice(
    language: str = Query(default="es", max_length=8,
                          description="Reader's language: es | en | pt"),
    user: CurrentUser = Depends(get_current_user),
):
    """
    Advice over the company's own data for the purchasing screen
    (`backend/advice/`): 0-7 items, most important first, each with a `code`,
    `text_code` + `params` (rule wording the frontend renders), the `facts` it
    rests on and an `action` route. `ai_text` is the model's rewording of an
    item, present only when every figure in it is found in that item's facts
    (`source: "ai"`). `degraded` + `reason` say when, and why, the panel is the
    rule-based version. Cached per company, language and facts.
    """
    wscope.require_company_wide(user)  # company totals: not for a warehouse-scoped user
    from backend.advice.service import get_advice
    return ok(get_advice(user, language))


@router.post("/suggested-questions")
def suggested_questions(
    body: SuggestedQuestionsRequest,
    user: CurrentUser = Depends(get_current_user),
):
    """Returns context-aware suggested questions for the AI Analyst."""
    from backend.ai.narrative_service import get_suggested_questions
    return ok(get_suggested_questions(body.profile, body.has_inventory, body.has_production))
