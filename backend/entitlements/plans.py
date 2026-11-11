"""The limits and entitlements a tenant runs under.

**2026-10-31 owner decision: three public plans, Free / Pro / Max.** `pro` is
the old `paid` ("Full") plan under its new name, same ceilings; `max` is a
second, bigger tier sold the same way; `corporate` stays above both, quoted,
never bought online. A row still holding the old value `paid` resolves to
`pro` (`LEGACY_TIERS`), and a migration rewrites it. Prices live with the
landing (`Frontend/src/components/landing/pricingModel.ts`) and the billing
configuration, never here.

**2026-10-05 owner decision (supersedes the "every tenant gets every feature"
rule below):** three things are paid-only — API access (`sk_live_*` keys), MCP
access and the WhatsApp bot. Everything else is still on every tier. They are
the boolean fields `api_access` / `mcp_access` / `whatsapp_bot` on `PlanDef`;
`free` and `demo` have none, `pro` and `max` (LIMITED ceilings) and
`corporate` (every commercial ceiling lifted) have all three. The single
check is `entitlements.service.ensure_feature`, which raises the structured
403 `plan_feature_locked`. The historical text that follows describes the
older, simpler model; read it with that exception in mind.

One product, two ceilings (historical).

StockAI shipped three tiers once — starter / professional / enterprise — each with
its own feature set, and a good part of the product was spent telling people
what they could not use. That is not what this is. **Every tenant gets every
feature**, on both tiers: the same screens, the same forecasting, the same
assistant, the same public API. What differs is only *how much* of it fits.

- `free` is a real, permanent home for a small operation, not a countdown. It
  is deliberately narrow: a distributor who grows past a hundred SKUs, a second
  warehouse or a third teammate has outgrown it, and that is the moment we want
  a conversation.
- `paid` lifts every commercial ceiling. What stays is **infrastructure**:
  numbers that protect the server, identical on both tiers.

There is no checkout. A tenant moves to `paid` because somebody talked to us
and we set `tenants.tier`. That is the whole billing system, on purpose.

- `demo` is the throwaway account the landing hands out to somebody who wants
  to look before talking to us (`backend/trial/`). Same features again — the
  ceilings are just small enough that nobody runs a business on it, and it is
  erased 24 hours after it was created. Nobody signs up into it and nobody is
  moved to it by hand.

`None` means unlimited.
"""

from dataclasses import dataclass

FREE = "free"
PRO = "pro"
MAX = "max"
CORPORATE = "corporate"
DEMO = "demo"

# The tiers somebody pays for in a self-serve way, cheapest first. Billing
# manages only these (and only when it set them, `tier_source = 'billing'`).
PAID_TIERS: tuple[str, ...] = (PRO, MAX)

# Stored values from before a rename, and the tier they mean now. `paid` was
# the Full plan until 2026-10-31; the migration rewrites it, and this keeps a
# row written by an older process (or by hand from an old runbook) from
# falling to free in the meantime.
LEGACY_TIERS: dict[str, str] = {"paid": PRO}


@dataclass(frozen=True)
class PlanDef:
    max_skus: int | None
    max_users: int | None
    max_locations: int | None
    max_sessions: int | None
    max_api_keys: int | None
    max_api_calls_per_day: int | None
    max_concurrent_jobs: int | None
    max_dataset_size_mb: int | None
    # Training launches per calendar day in the TENANT's timezone (a launch is
    # one run of the models: a family fan-out counts once; back-tests and
    # re-forecasts that only reload stored models do not count). The cost
    # ceiling behind the "Full" plan: training is the one expensive thing a
    # tenant can do on our hardware.
    max_trainings_per_day: int | None
    # Voice mode's AI spend, per UTC day (owner, 2026-11-10; `backend/voice/
    # quota.py`): model calls made by /voice/resolve and /voice/ask, and
    # seconds of audio sent to /voice/transcribe. Commands the browser
    # understands on its own never reach either, so they keep working when
    # these are spent. No default on purpose: a tier that forgot them would
    # silently be unlimited, and this way it does not import.
    max_voice_ai_calls_per_day: int | None
    max_voice_transcription_seconds_per_day: int | None
    # Paid-only features (booleans, never None). Deliberately the LAST fields:
    # `service._LIMIT_FIELDS` is every field up to here, so these never leak
    # into the `limits` map the frontend already reads.
    api_access: bool = False
    mcp_access: bool = False
    whatsapp_bot: bool = False


# The feature keys, as they appear in `plan_feature_locked` params and in the
# `features` map of GET /entitlements. Value: the PlanDef field that decides it.
FEATURE_FIELDS: dict[str, str] = {
    "api": "api_access",
    "mcp": "mcp_access",
    "whatsapp_bot": "whatsapp_bot",
}

# The cheapest tier that includes every feature above (error param
# `required_plan`).
FEATURE_REQUIRED_PLAN = PRO


# Infrastructure ceilings — the same on both tiers, because they are not for
# sale. A tenant training eight models at once is already using every worker
# thread there is, and the ninth job waiting in the queue is what keeps the
# ninth tenant's first job from waiting behind it.
_MAX_CONCURRENT_JOBS = 8

PLANS: dict[str, PlanDef] = {
    FREE: PlanDef(
        # A hundred SKUs runs a small shop's whole catalog, and stops being
        # enough the moment the catalog is a real distributor's.
        max_skus=100,
        # Two: the owner and one more. A team is the third person.
        max_users=2,
        # One warehouse. Multi-warehouse transfers, the optimizer's whole
        # reason to exist, need a second one.
        max_locations=1,
        max_sessions=3,
        # No API on the free tier (api_access False below), so no keys and no
        # calls: the ceilings say the same thing the entitlement does.
        max_api_keys=0,
        max_api_calls_per_day=0,
        max_concurrent_jobs=_MAX_CONCURRENT_JOBS,
        # 25 MB is roughly 4 years of daily sales over 100 SKUs — the history
        # that fits the SKU ceiling above, and no more.
        max_dataset_size_mb=25,
        # One training a day: enough to retrain after loading the day's sales.
        max_trainings_per_day=1,
        # Voice: fifty model calls is a working morning of spoken commands the
        # browser could not resolve alone; fifteen minutes of transcribed audio
        # is ~300 short phrases.
        max_voice_ai_calls_per_day=50,
        max_voice_transcription_seconds_per_day=900,
    ),
    # Pro (the "Full" plan until 2026-10-31): first tier with API + MCP + the
    # WhatsApp bot, and still LIMITED. Proposed numbers, easy to edit. A mid-size distributor fits in
    # 1,000 SKUs (owner decision 2026-10-05, raised from 500); five seats and
    # three warehouses are a team with a few sites; twenty saved runs is a year
    # of monthly retrains for a few variants; 3 keys is ERP + BI + an AI client;
    # 2000 calls/day per key is a nightly push plus polling every minute during
    # business hours; 100 MB is ~5 years of daily sales over 500 SKUs; ten
    # trainings a day is a scheduled retrain plus several manual experiments.
    # Past this is `max`.
    PRO: PlanDef(
        max_skus=1000,
        max_users=5,
        max_locations=3,
        max_sessions=20,
        max_api_keys=3,
        max_api_calls_per_day=2000,
        max_concurrent_jobs=_MAX_CONCURRENT_JOBS,
        max_dataset_size_mb=100,
        max_trainings_per_day=10,
        max_voice_ai_calls_per_day=300,
        max_voice_transcription_seconds_per_day=3600,
        api_access=True,
        mcp_access=True,
        whatsapp_bot=True,
    ),
    # Max: the same product with roughly ten times Pro's room, for a
    # distributor with a real catalogue and several sites. 10,000 SKUs is a
    # large wholesaler's whole catalogue; twenty seats and ten warehouses are a
    # purchasing team across a regional network; a hundred saved runs is
    # several variants retrained monthly for years; forty trainings a day is an
    # hourly schedule plus experiments; ten keys is every system a company of
    # that size plugs in; 20,000 calls a day per key is minute-level polling
    # all day; 500 MB is ~5 years of daily sales over 10,000 SKUs. Past this is
    # `corporate`, quoted.
    MAX: PlanDef(
        max_skus=10_000,
        max_users=20,
        max_locations=10,
        max_sessions=100,
        max_api_keys=10,
        max_api_calls_per_day=20_000,
        max_concurrent_jobs=_MAX_CONCURRENT_JOBS,
        max_dataset_size_mb=500,
        max_trainings_per_day=40,
        max_voice_ai_calls_per_day=1000,
        max_voice_transcription_seconds_per_day=10_800,
        api_access=True,
        mcp_access=True,
        whatsapp_bot=True,
    ),
    # Every commercial ceiling lifted. Infrastructure stays.
    CORPORATE: PlanDef(
        max_skus=None,
        max_users=None,
        max_locations=None,
        max_sessions=None,
        max_api_keys=None,
        max_api_calls_per_day=None,
        max_concurrent_jobs=_MAX_CONCURRENT_JOBS,
        # The one number still bounded on a customer's own data, and it
        # stays because an upload is read into memory before it is anything
        # else. For scale: 3 years of daily sales over 5.000 SKUs is ~200 MB.
        max_dataset_size_mb=2000,
        # Unlimited: the corporate customer's demand is committed, and its
        # retrains are the point.
        max_trainings_per_day=None,
        # Voice is unlimited too: the provider bill is the company's own key
        # (transcription) or part of the quoted contract.
        max_voice_ai_calls_per_day=None,
        max_voice_transcription_seconds_per_day=None,
        api_access=True,
        mcp_access=True,
        whatsapp_bot=True,
    ),
    DEMO: PlanDef(
        # Room to walk every screen once, and nothing more. The bundled demo
        # history is 5 SKUs; 30 leaves space to upload a small sample of
        # one's own catalogue and see it forecast.
        max_skus=30,
        # Room for a small team to try it together (owner, 2026-10-07). An
        # invitation is an email, which a trial cannot send (the account is
        # unverified, see backend/trial), so seats only fill by other means.
        max_users=5,
        # Two, so transfers and the network view can actually be tried.
        max_locations=2,
        # The seeded run plus one upload of their own.
        max_sessions=2,
        # Everything the product does, small (owner, 2026-10-07: anyone can
        # use the demo with all its features, limited). One key and a few calls
        # a day are enough to try the API and the MCP server; the account is
        # erased in 24 hours. The WhatsApp bot stays off: it sends messages to
        # real phone numbers on our Twilio account, and a throwaway account
        # must not be able to reach anybody.
        max_api_keys=1,
        max_api_calls_per_day=200,
        # Lower than the infrastructure ceiling: a burst of visitors must not
        # take every worker thread from the tenants who run on this server.
        max_concurrent_jobs=2,
        max_dataset_size_mb=100,
        # The bundled demo run, once.
        max_trainings_per_day=1,
        # Enough voice to try it for a while, never to run up a bill.
        max_voice_ai_calls_per_day=20,
        max_voice_transcription_seconds_per_day=300,
        api_access=True,
        mcp_access=True,
    ),
}

# What an unrecognised (or missing) `tenants.tier` resolves to. Free, never
# paid: a column that has drifted must not hand out an unlimited account.
DEFAULT_TIER = FREE
