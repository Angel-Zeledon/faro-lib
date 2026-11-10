"""
The landing's semáforo table is a promise a buyer can check — so it is checked.

Math audit 2026-10-01, finding O2(b): the landing kept promising the retired
thresholds (PEDIR PRONTO below 1.2x lead time, OK from 1.2x to 3x) after
stability §17c moved the ordering boundary to the reorder point and
SOBRESTOCK to max(3 x lead time, 2 x reorder-point days). Nothing tied the
copy to `_calc_signal`, so the two drifted silently.

The table's examples (Frontend/src/i18n/landing.ts, es + en, and
landing.pt.ts) are worked for one product: 20 units a day, a 15-day lead time
and a safety stock worth 5 days of sales — the scenario the landing's
`exampleBody` states. Every cut-off they print is recomputed here from the
engine's own defaults and `_calc_signal`, in every language.
"""

import re
from pathlib import Path

import pytest

from backend.inventory import service as inv_svc
from backend.inventory import signal_thresholds as sig_th

_I18N = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n"
_LANDING_FILES = ("landing.ts", "landing.pt.ts")
_ALL_LANDING_COPY = ("landing.ts", "landing.pt.ts", "landingContent.ts",
                     "landingContent.pt.ts", "landingGuides.ts", "landingGuides.pt.ts")

DAILY = 20.0
LEAD_TIME = 15.0
SAFETY_DAYS = 5.0


def _signal_examples() -> list[tuple[str, list[str]]]:
    """(file, [example per row]) for every `decide.signals` table."""
    out = []
    for name in _LANDING_FILES:
        text = (_I18N / name).read_text(encoding="utf-8")
        # Value blocks only: the type declaration `decide: { tag: string; ...`
        # has no newline before `tag:`.
        for m in re.finditer(r"decide: \{\s*\n\s*tag:", text):
            start = text.index("signals: [", m.end())
            end = text.index("\n    ],", start)
            out.append((name, re.findall(r"example: '([^']*)'", text[start:end])))
    return out


def _numbers(s: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", s)]


def _engine_cutoffs() -> tuple[float, float, float]:
    th = sig_th.DEFAULT_THRESHOLDS
    reorder_point_days = (DAILY * LEAD_TIME + DAILY * SAFETY_DAYS) / DAILY
    order_now_at = LEAD_TIME * th["order_now_factor"]
    overstock_at = max(LEAD_TIME * th["overstock_factor"],
                       reorder_point_days * sig_th.OVERSTOCK_REORDER_POINT_MULTIPLE)
    return order_now_at, reorder_point_days, overstock_at


def test_every_language_has_the_four_row_table():
    tables = _signal_examples()
    # es + en in landing.ts, pt in landing.pt.ts.
    assert len(tables) == 3, tables
    assert all(len(rows) == 4 for _f, rows in tables), tables


@pytest.mark.parametrize("name,rows", _signal_examples())
def test_the_printed_cutoffs_are_the_engines(name, rows):
    on, rop, ov = _engine_cutoffs()
    expected = [
        [on, on * DAILY],                         # PEDIR YA
        [on, rop, on * DAILY, rop * DAILY],       # PEDIR PRONTO
        [rop, ov, rop * DAILY, ov * DAILY],       # OK
        [ov, ov * DAILY],                         # SOBRESTOCK
    ]
    assert [_numbers(r) for r in rows] == expected, (name, rows)


def test_the_bands_are_the_ones_calc_signal_draws():
    """The table's row order and its inclusive/exclusive edges ("menos de
    7,5", "de 7,5 a 20", "más de 20 y menos de 45", "45 o más")."""
    on, rop, ov = _engine_cutoffs()

    def sig(cov):
        return inv_svc._calc_signal(cov, LEAD_TIME, rop)

    assert sig(on - 0.01) == "PEDIR_YA"
    assert sig(on) == "PEDIR_PRONTO"
    assert sig(rop) == "PEDIR_PRONTO"
    assert sig(rop + 0.01) == "OK"
    assert sig(ov - 0.01) == "OK"
    assert sig(ov) == "SOBRESTOCK"


def test_no_landing_copy_states_the_retired_1_2x_boundary():
    retired = re.compile(r"1[.,]2 ?(?:×|x\b|veces|times|vezes)", re.IGNORECASE)
    hits = []
    for name in _ALL_LANDING_COPY:
        for i, line in enumerate((_I18N / name).read_text(encoding="utf-8").splitlines(), 1):
            if retired.search(line):
                hits.append(f"{name}:{i}")
    assert not hits, hits
