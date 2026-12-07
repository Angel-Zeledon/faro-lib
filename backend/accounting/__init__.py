"""Accounting-system connectors (beta): QuickBooks Online and Xero.

Read-only. They read the company's inventory items (quantity on hand and
purchase cost) and its suppliers, show a preview of what would change, and only
then write into StockAI: stock and unit cost through the inventory sync's push
path (its safety brake included), suppliers matched by name and never
duplicated. Nothing is ever written back to the accounting system.

Built against each vendor's official API documentation and contract-tested on
the documented example payloads (`backend/tests/fixtures/accounting/`), never
against a live company. The first real connection is the verification. Each
fixture names its source URL; the QuickBooks ones are marked `qbo_not_fetched`
because Intuit's reference pages render client-side and could not be fetched
when this was written — re-check them against the live reference before the
first customer connects.
"""
