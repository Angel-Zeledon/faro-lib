"""Order quantities on the documents a supplier fulfils (math audit O11).

The screens used to read a typed quantity with `parseInt`, so 12.5 became 12
before it reached a purchase order, and the documents could print `:,.0f`
safely. Since the screens keep the fraction (a product sold by the kilo), the
PO PDF, its text copy, the PO email and the WhatsApp to the supplier must print
it too — "12" on the order for 12.5 kg is a short delivery nobody asked for.
"""
from backend.formatting import format_qty


def test_whole_quantities_print_as_before():
    assert format_qty(1250) == "1,250"
    assert format_qty(312.0) == "312"
    assert format_qty(0) == "0"
    assert format_qty(None) == "0"


def test_a_fraction_is_printed_not_rounded_away():
    assert format_qty(12.5) == "12.5"
    assert format_qty(1234.25) == "1,234.25"
    assert format_qty(0.75) == "0.75"
    # Two places, the precision an order line is stored at.
    assert format_qty(3.14159) == "3.14"


def test_the_supplier_whatsapp_carries_the_fraction():
    from backend.notifications.whatsapp import build_po_forward_text, build_po_supplier_text
    items = [{"sku": "HAR-1", "display_name": "Harina a granel", "final_qty": 12.5},
             {"sku": "SAL-1", "display_name": "Sal", "final_qty": 40.0}]
    text = build_po_supplier_text("Molinos", "po-1", items)
    assert "12.5" in text and "40" in text
    assert "12 " not in text.replace("12.5", "")
    forward = build_po_forward_text("OC-000001", [{"supplier": "Molinos", "items": items}])
    assert "12.5" in forward


def test_the_po_pdf_table_carries_the_fraction(tmp_path, monkeypatch):
    """The PDF's own line table (captured as reportlab receives it: the file
    itself is compressed)."""
    from uuid import uuid4

    import reportlab.platypus as platypus

    from backend.inventory.po_pdf import generate_po_pdf
    from backend.storage import paths
    monkeypatch.setattr(paths, "_base", lambda: tmp_path)
    tables: list = []
    real_table = platypus.Table

    def spy(rows, *a, **k):
        tables.append(rows)
        return real_table(rows, *a, **k)

    monkeypatch.setattr(platypus, "Table", spy)
    items = [{"sku": "HAR-1", "display_name": "Harina a granel", "final_qty": 12.5,
              "unit_cost": 2.0}]
    path = generate_po_pdf(f"tenant_{uuid4().hex[:8]}", f"po_{uuid4().hex[:8]}", "Molinos",
                           items, {"generated_at": "2026-11-10T10:00:00"})
    assert path.read_bytes()[:5] == b"%PDF-"
    line = next(r for rows in tables for r in rows if r and r[0] == "HAR-1")
    assert line[2] == "12.5"
