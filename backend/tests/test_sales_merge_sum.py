"""Append keeps every line of a day: repeated keys in the incoming file are summed
and the incoming date range replaces the stored one as a block (ingestion audit
2026-12-13, finding t2)."""
import csv
import io

import pytest

from backend.dataframes.sales_merge import SalesMergeError, merge_sales

HISTORY = "sku,fecha,cantidad\n" + "".join(f"A1,2026-01-{d:02d},{d}\n" for d in range(1, 11))


def _merge(tmp_path, incoming: str, history: str = HISTORY, **kw):
    p = tmp_path / "h.csv"
    p.write_text(history, encoding="utf-8")
    out, stats = merge_sales(str(p), incoming.encode(), ".csv", date_col="fecha",
                             key_cols=["sku"], qty_col="cantidad", **kw)
    return list(csv.DictReader(io.StringIO(out.decode()))), stats


def test_invoice_lines_of_one_day_are_summed_not_last_wins(tmp_path):
    rows, stats = _merge(tmp_path, "sku,fecha,cantidad\nA1,2026-01-11,5\nA1,2026-01-11,2\nA1,2026-01-11,-1\n")
    day = [r for r in rows if r["fecha"] == "2026-01-11"]
    assert [r["cantidad"] for r in day] == ["6"]
    assert stats["incoming_rows"] == 3 and stats["aggregated"] == 2
    assert stats["added"] == 1 and stats["replaced"] == 0 and stats["total_rows"] == 11


def test_resending_one_day_does_not_shrink_the_history(tmp_path):
    rows, stats = _merge(tmp_path, "sku,fecha,cantidad\nA1,2026-01-05,3\nA1,2026-01-05,4\nA1,2026-01-05,1\n")
    assert len(rows) == 10
    assert [r["cantidad"] for r in rows if r["fecha"] == "2026-01-05"] == ["8"]
    assert stats["replaced"] == 1 and stats["added"] == 0 and stats["aggregated"] == 2


def test_incoming_range_replaces_the_block_of_that_product_only(tmp_path):
    history = HISTORY + "".join(f"B1,2026-01-{d:02d},100\n" for d in range(1, 6))
    # A1 comes for 3rd..5th (4th absent from the file): the block is replaced, the 4th goes away.
    rows, stats = _merge(tmp_path, "sku,fecha,cantidad\nA1,2026-01-03,30\nA1,2026-01-05,50\n", history)
    a1 = {r["fecha"]: r["cantidad"] for r in rows if r["sku"] == "A1"}
    assert a1["2026-01-03"] == "30" and a1["2026-01-05"] == "50" and "2026-01-04" not in a1
    assert a1["2026-01-02"] == "2" and a1["2026-01-06"] == "6"       # outside the range: kept
    assert sum(1 for r in rows if r["sku"] == "B1") == 5             # other product untouched
    assert stats["replaced"] == 2 and stats["removed"] == 1 and stats["added"] == 0


def test_stats_never_negative_and_same_file_twice_is_stable(tmp_path):
    rows, stats = _merge(tmp_path, HISTORY)
    assert stats["added"] == 0 and stats["replaced"] == 10 and stats["total_rows"] == 10
    assert all(v >= 0 for v in stats.values() if isinstance(v, int))


def test_untouched_quantities_keep_their_spelling(tmp_path):
    rows, _ = _merge(tmp_path, "sku,fecha,cantidad\nA1,2026-01-12,1.5\n")
    assert [r["cantidad"] for r in rows if r["fecha"] == "2026-01-12"] == ["1.5"]


def test_repeated_keys_without_a_known_quantity_column_are_refused(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text(HISTORY, encoding="utf-8")
    with pytest.raises(SalesMergeError) as e:
        merge_sales(str(p), b"sku,fecha,cantidad\nA1,2026-01-11,5\nA1,2026-01-11,2\n", ".csv",
                    date_col="fecha", key_cols=["sku"])
    assert e.value.code == "sales_append_quantity_unknown"


def test_store_is_part_of_the_key(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text("sku,tienda,fecha,cantidad\nA1,N,2026-01-01,1\nA1,S,2026-01-01,2\n", encoding="utf-8")
    out, stats = merge_sales(str(p), b"sku,tienda,fecha,cantidad\nA1,N,2026-01-02,4\nA1,N,2026-01-02,1\n", ".csv",
                             date_col="fecha", key_cols=["sku", "tienda"], qty_col="cantidad")
    rows = list(csv.DictReader(io.StringIO(out.decode())))
    assert sorted((r["tienda"], r["fecha"], r["cantidad"]) for r in rows) == [
        ("N", "2026-01-01", "1"), ("N", "2026-01-02", "5"), ("S", "2026-01-01", "2")]


# ── Fix round 1 ──────────────────────────────────────────────────────────────

def test_removed_days_are_counted_apart_from_replaced(tmp_path):
    rows, stats = _merge(tmp_path, "sku,fecha,cantidad\nA1,2026-01-03,30\nA1,2026-01-06,60\n")
    # stored 03,04,05,06 sit in the range: 03 and 06 are replaced, 04 and 05 are removed
    assert stats["replaced"] == 2 and stats["removed"] == 2


def test_folded_quantities_follow_the_datasets_dot_thousands_answer(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text(HISTORY, encoding="utf-8")
    out, _ = merge_sales(str(p), b"sku,fecha,cantidad\nA1,2026-01-11,1.250\nA1,2026-01-11,2.000\n", ".csv",
                         date_col="fecha", key_cols=["sku"], qty_col="cantidad", dot_is_thousands=True)
    got = [r["cantidad"] for r in csv.DictReader(io.StringIO(out.decode())) if r["fecha"] == "2026-01-11"]
    assert got == ["3250"]


def test_folded_promo_is_any_of_and_price_is_quantity_weighted(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text("sku,fecha,cantidad,precio,promo\nA1,2026-01-01,1,10,0\n", encoding="utf-8")
    out, _ = merge_sales(str(p), b"sku,fecha,cantidad,precio,promo\nA1,2026-01-02,1,10,0\nA1,2026-01-02,3,20,1\n",
                         ".csv", date_col="fecha", key_cols=["sku"], qty_col="cantidad",
                         price_cols=["precio"], flag_cols=["promo"])
    row = [r for r in csv.DictReader(io.StringIO(out.decode())) if r["fecha"] == "2026-01-02"][0]
    assert row["cantidad"] == "4" and row["promo"] == "1" and row["precio"] == "17.5"


def test_fold_never_masks_the_whole_frame_per_group(tmp_path, monkeypatch):
    """Machine-independent: folding G repeated groups must not index the full
    frame with a boolean mask once per group (O(groups x rows)). The number of
    full-length boolean selections stays constant however many groups repeat."""
    import numpy as np
    import pandas as pd

    n_groups = 300
    hist = tmp_path / "big.csv"
    hist.write_text("sku,fecha,cantidad\nZ0,2025-01-01,1\n", encoding="utf-8")
    lines = ["sku,fecha,cantidad"]
    for g in range(n_groups):
        d = f"2026-{1 + g % 12:02d}-{1 + g % 28:02d}"
        lines += [f"S{g},{d},{q}" for q in (1, 2, 3, 4)]
    big = 4 * n_groups
    masks = {"n": 0}
    real = pd.DataFrame.__getitem__

    def spy(self, key):
        arr = key if isinstance(key, (np.ndarray, pd.Series)) else None
        if arr is not None and arr.dtype == bool and len(self) >= big and len(arr) == len(self):
            masks["n"] += 1
        return real(self, key)

    monkeypatch.setattr(pd.DataFrame, "__getitem__", spy)
    _, stats = merge_sales(str(hist), "\n".join(lines).encode(), ".csv",
                           date_col="fecha", key_cols=["sku"], qty_col="cantidad")
    assert stats["aggregated"] == 3 * n_groups
    assert masks["n"] < 20, masks["n"]
