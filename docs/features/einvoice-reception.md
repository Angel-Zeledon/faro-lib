# Supplier electronic invoice (XML) as a reception

**What.** On Pedidos, "Importar factura XML" takes the electronic invoice a supplier
sent and turns it into a DRAFT reception of one of that supplier's open orders. A
person reads the draft and confirms; only then does anything change.

**Formats.** Mexico CFDI 3.3/4.0 (`Comprobante`), Brazil NF-e (`nfeProc/NFe/infNFe`),
Chile DTE (`DTE/EnvioDTE`, types 33, 34 and 52). Credit notes and other document types
are refused with a code.

**Data needed.** Nothing new to start: the supplier is matched by tax id when
`suppliers.tax_id` (new, nullable) holds it, otherwise by name (always flagged for
confirmation, and the tax id is stored on confirm so the next invoice matches
exactly). Lines match the open order's lines by supplier code against our SKU or
barcode, then by description (shown with its confidence; ambiguous = unmatched). The
order is the one named in the invoice references (CFDI Addenda, NF-e `xPed`, DTE
`Referencia` 801), else the open order of that supplier with most matching lines
(flagged "best fit"; alternatives are listed and the person may pick another).

**Draft.** Per line: invoiced quantity and unit price, the order's pending quantity and
cost, quantity short/over, price above/below (more than 0.5 %), and lines that matched
nothing (never received). Recomputed from the stored document against the current
orders each time it is opened.

**Confirm.** Goes through `reception_service.receive_po` (same rules: over-reception
refused, all or nothing, lead-time learning, snapshots). The person may overwrite the
quantity that really arrived per line. The invoiced unit price replaces the order
line's `unit_cost` when it differs beyond rounding (the history `cost_alerts.py` reads);
the previous cost is kept in `supplier_invoices.applied`. Lines in a foreign currency
with an FX rate are not touched.

**Safety.** XML is parsed with the standard library after refusing any `<!DOCTYPE` /
`<!ENTITY` (no DTD means no XXE and no entity expansion), UTF-16 refused, 5 MB per file,
20 files per upload. Nothing is executed or fetched. The same invoice twice is refused:
unique per tenant on the file's SHA-256 and on the document identity (CFDI UUID, NF-e
access key, DTE issuer+type+folio). Mutations need analyst or above; a viewer can read.
Orders outside the user's warehouse scope are never candidates.

**Invisible without data.** One new empty table (`supplier_invoices`), one nullable
column, one new button. No existing endpoint, query or recommendation reads them.

**Limits.** The inbound e-mail feature is not wired to it. Price comparison assumes
the invoice currency is the order line's currency unless the line states another one
(then it says "different currency"). Units of measure are not converted. A SKU
appearing on two warehouse lines of one order must be received by hand. The phone
layout of Pedidos has no button yet.
