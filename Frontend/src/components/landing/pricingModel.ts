// PRICES — Free / Pro / Max (owner, 2026-10-31: "plan free, plan pro y plan
// max ... decide tú todos los precios"). They replace the single "Full" plan
// priced as a base plus add-on blocks (2026-10-02). Pro is that Full plan under
// its new name, at the same $59; Max is about ten times Pro's room for a bit
// over three times the price; Corporate stays above both, quoted.
//
// Why these numbers: Pro keeps the price customers were already quoted. Max at
// $199 is well under what Pro plus the old add-on blocks cost for the same room
// (~$450), so a growing customer steps up a tier instead of haggling over
// blocks, and well under Corporate's $890 floor, which keeps the jump to an
// annual quoted contract a real decision.
//
// Every number the pricing page shows lives in this file, and nowhere else.
// The ceilings MUST match backend/entitlements/plans.py (FREE, PRO, MAX,
// CORPORATE). They are repeated here, not imported, because the landing cannot
// reach the backend's Python — if plans.py moves, move these with it. The
// monthly prices MUST match the billing configuration (`billing_price_usd_full`
// for Pro, `billing_price_usd_max` for Max): the landing only offers to start a
// plan online when GET /billing/offer reports the same price (billingOffer.ts).

export const CURRENCY = 'USD'

export type PlanKey = 'free' | 'pro' | 'max' | 'corporate'
export type SelfServePlan = 'pro' | 'max'

// `null` is "no ceiling" (agreed in the quote, on Corporate). `0` on an
// allowance means the plan does not include that channel at all.
export interface PlanLimits {
  skus: number | null
  users: number | null
  warehouses: number | null
  savedForecasts: number | null
  trainingsPerDay: number | null
  apiKeys: number | null
  apiCallsPerDay: number | null
  uploadMb: number
}

export interface PlanDef {
  key: PlanKey
  // Monthly price in USD. Corporate's is where a quote STARTS, never a list
  // price (`from: true`), and it is billed on an annual contract.
  monthly: number
  from?: boolean
  annualContract?: boolean
  api: boolean
  mcp: boolean
  whatsappBot: boolean
  limits: PlanLimits
}

export const FREE_PLAN: PlanDef = {
  key: 'free',
  monthly: 0,
  api: false, mcp: false, whatsappBot: false,
  // plans.py FREE
  limits: {
    skus: 100, users: 2, warehouses: 1, savedForecasts: 3, trainingsPerDay: 1,
    apiKeys: 0, apiCallsPerDay: 0, uploadMb: 25,
  },
}

export const PRO_PLAN: PlanDef = {
  key: 'pro',
  monthly: 59,
  api: true, mcp: true, whatsappBot: true,
  // plans.py PRO
  limits: {
    skus: 1_000, users: 5, warehouses: 3, savedForecasts: 20, trainingsPerDay: 10,
    apiKeys: 3, apiCallsPerDay: 2_000, uploadMb: 100,
  },
}

export const MAX_PLAN: PlanDef = {
  key: 'max',
  monthly: 199,
  api: true, mcp: true, whatsappBot: true,
  // plans.py MAX
  limits: {
    skus: 10_000, users: 20, warehouses: 10, savedForecasts: 100, trainingsPerDay: 40,
    apiKeys: 10, apiCallsPerDay: 20_000, uploadMb: 500,
  },
}

// Added by the owner's decision of 2026-10-05: a band starting at $890 a month
// on an ANNUAL contract, for companies that order and buy months or years
// ahead. Every commercial ceiling lifted (plans.py CORPORATE); the upload size
// is the infrastructure ceiling that survives on every tier.
export const CORPORATE_PLAN: PlanDef = {
  key: 'corporate',
  monthly: 890,
  from: true,
  annualContract: true,
  api: true, mcp: true, whatsappBot: true,
  limits: {
    skus: null, users: null, warehouses: null, savedForecasts: null, trainingsPerDay: null,
    apiKeys: null, apiCallsPerDay: null, uploadMb: 2_000,
  },
}

export const PLANS: readonly PlanDef[] = [FREE_PLAN, PRO_PLAN, MAX_PLAN, CORPORATE_PLAN]

export const SELF_SERVE_PRICES: Record<SelfServePlan, number> = {
  pro: PRO_PLAN.monthly,
  max: MAX_PLAN.monthly,
}

// The source code, sold once (owner, 2026-10-06). Kept beside the plans: a
// company that wants StockAI on its own servers buys this instead.
export const SOURCE_CODE = {
  price: 14_999,
  oneTime: true,
} as const
