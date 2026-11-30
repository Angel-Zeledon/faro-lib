"""Optional business modules a company switches on for itself.

StockAI's core is inventory and forecasting. Around it, three optional modules
(owner's request, 2026-11-30): industrial quality and production waste,
procurement intelligence, and dynamic pricing. The rules, all enforced here:

* **Off by default.** A company that never switches one on keeps exactly the
  product it has today: no menu entry, no screen, no table it must fill, no
  background job of the module touching its data.
* **The company decides, not a plan.** An administrator switches a module on or
  off in Configuración. It is not a plan feature and never a paywall (CLAUDE.md:
  no feature gates); `require_module_enabled` only answers "this company has not
  switched it on", with the place where it can.
* **Nothing core depends on a module.** A module reads core data (stock, sales,
  suppliers, orders) and writes only its own tables. Switching it off hides it
  and stops its jobs; its data stays (nothing is erased, as everywhere).
"""
