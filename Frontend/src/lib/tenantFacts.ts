/**
 * What this tenant already has, as counts — the data half of
 * hooks/useTenantFacts.tsx, kept free of React and of the API client so the
 * navigation rules that read it (components/layout/navItems.ts) can be checked
 * with plain `node` (Frontend/tests/voice_screens.mjs).
 *
 * Every count is `number | null`. `null` means "not known (yet)" — the call is
 * in flight or failed — and every rule treats it as "show". Hiding a working
 * feature on no evidence is the worse failure. Use `has(count, min)`.
 */
export interface TenantFacts {
  /** Suppliers on file. */
  suppliers: number | null
  /** Sessions that finished training (a forecast exists). */
  completedSessions: number | null
  /** Other people in the tenant you can write to (users minus yourself). */
  teammates: number | null
  /** Frozen demand plan versions on file (/plan-de-demanda is drawn for these). */
  demandPlans: number | null
  /** connect group: */
  apiKeys: number | null
  webhooks: number | null
  schedules: number | null
  /** connect group, admins only: this installation's operator. */
  isInstanceOperator: boolean | null
  /** Optional modules this company switched on (backend/modules/). */
  modules: string[] | null
}

export const UNKNOWN_FACTS: TenantFacts = {
  suppliers: null, completedSessions: null, teammates: null, demandPlans: null,
  apiKeys: null, webhooks: null, schedules: null, isInstanceOperator: null, modules: null,
}

/** An optional module is drawn only once the company is KNOWN to have switched it
 *  on. The one rule that fails closed, on purpose: a company that never switched
 *  a module on must see exactly the product it had (backend/modules/__init__.py).
 *  The route itself still opens by URL and says how to switch the module on. */
export const moduleOn = (f: TenantFacts, key: string): boolean => !!f.modules?.includes(key)

/** A rule's test: true when the count is unknown (fails open) or at least `min`. */
export const has = (count: number | null, min = 1): boolean => count === null || count >= min
