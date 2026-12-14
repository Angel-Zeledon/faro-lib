"""LatAm formats and the one key normaliser (data contract v2, sections 2.2 and 2.3)."""
from datetime import date

import pytest

from forecasting_core.contract.formats import (
    detect_date_format, detect_number_format, normalise_key, parse_bool, parse_date,
    parse_number, parse_pct, parse_weekdays, weekdays_from_mask,
)
from forecasting_core.contract.issues import FormatError, Issue


@pytest.mark.parametrize("raw,expected", [
    ("1234.56", 1234.56), ("1234,56", 1234.56), ("1.234,56", 1234.56), ("1,234.56", 1234.56),
    ("1 234,56", 1234.56), ("1\u00a0234,56", 1234.56), ("$1,234.56", 1234.56), ("₡1.234,56", 1234.56),
    ("S/ 12,5", 12.5), ("RD$ 10", 10.0), ("-5", -5.0), ("(5)", -5.0), ("5-", -5.0), ("", None),
    ("Q 1,500.00", 1500.0), ("U$S 3", 3.0), ("Bs 7,5", 7.5), ("-$5", -5.0), ("$-5", -5.0),
    ("1,234,567", 1234567.0), ("1.234.567", 1234567.0), ("1,234", 1234.0), ("  ", None),
    (12, 12.0), (1.5, 1.5), (None, None)])
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def test_explicit_decimal_choice():
    assert parse_number("1.250", decimal="comma") == 1250.0
    assert parse_number("1.250", decimal="dot") == 1.25
    assert parse_number("1,250", decimal="dot") == 1250.0
    assert parse_number("1,250", decimal="comma") == 1.25


def test_dot_thousands_is_a_question():
    assert detect_number_format(["1.250", "2.500", "3.750"]).ask == "contract.ask.dot_thousands"


def test_number_format_detection():
    assert detect_number_format(["1.234,56", "10,5"]).decimal == "comma"
    assert detect_number_format(["1,234.56", "10.5"]).decimal == "dot"
    assert detect_number_format(["1.250", "2.5"]).decimal == "dot"
    assert detect_number_format(["1.250", "2,5"]).decimal == "comma"
    assert detect_number_format(["10", "20"]) .ask is None
    assert detect_number_format(["1.5", "2,5"]).ask == "contract.ask.decimal_separator"
    assert detect_number_format(["1,250", "2,500"]).ask == "contract.ask.decimal_separator"
    assert detect_number_format(["0.125", "1.250"]).ask is None  # 0.125 can only be a decimal


def test_words_are_not_numbers():
    with pytest.raises(FormatError) as e:
        parse_number("12 cajas")
    assert e.value.code == "contract.row.invalid_number"
    assert e.value.params["value"] == "12 cajas"


@pytest.mark.parametrize("raw,order", [("2026-11-30", "auto"), ("30/11/2026", "dmy"), ("30-11-2026", "dmy"),
    ("30.11.2026", "dmy"), ("20261130", "auto"), ("11/30/2026", "mdy"), (46356, "auto"),
    ("30/11/2026", "auto"), ("11/30/2026", "auto"), ("2026/11/30", "ymd"), ("2026-11-30 10:00:00", "auto")])
def test_parse_date(raw, order):
    assert parse_date(raw, order=order) == date(2026, 11, 30)


def test_ambiguous_date_follows_the_given_order():
    assert parse_date("01/02/2026", order="dmy") == date(2026, 2, 1)
    assert parse_date("01/02/2026", order="mdy") == date(2026, 1, 2)


def test_bad_dates():
    for bad in ("31/02/2026", "mañana", "2026-13-01"):
        with pytest.raises(FormatError) as e:
            parse_date(bad)
        assert e.value.code == "contract.row.invalid_date"
    assert parse_date("") is None and parse_date(None) is None


def test_numeric_text_serial_is_a_question_not_a_guess():
    assert detect_date_format(["46356", "46357"]).ask == "contract.ask.excel_serial"
    assert parse_date("46356", serial_text=True) == date(2026, 11, 30)
    with pytest.raises(FormatError):
        parse_date("46356")


def test_all_days_le_12_ask_order():
    assert detect_date_format(["01/02/2026", "03/04/2026"]).ask == "contract.ask.date_order"


def test_date_order_detected_from_evidence():
    assert detect_date_format(["01/02/2026", "30/04/2026"]).order == "dmy"
    assert detect_date_format(["01/02/2026", "04/30/2026"]).order == "mdy"
    assert detect_date_format(["2026-01-02", "2026-03-04"]) == detect_date_format(["20260102"])
    assert detect_date_format(["2026-01-02"]).order == "ymd"


def test_datetime_truncates_to_tenant_local_date():
    assert parse_date("2026-12-01T05:30:00Z", tz="America/Costa_Rica") == date(2026, 11, 30)
    assert parse_date("2026-12-01T05:30:00Z") == date(2026, 12, 1)


@pytest.mark.parametrize("raw,ctx,exp", [("15%", None, 0.15), ("15", None, 0.15), ("0.15", False, 0.15),
                                         ("15,5%", None, 0.155), (0.2, None, 0.2), ("", None, None)])
def test_parse_pct(raw, ctx, exp):
    got = parse_pct(raw, column_has_values_above_one=ctx)
    assert got == exp if exp is None else got == pytest.approx(exp)


def test_pct_small_value_in_a_percent_column_is_a_percent():
    assert parse_pct("0.5", column_has_values_above_one=True) == pytest.approx(0.005)
    with pytest.raises(FormatError):
        parse_pct("250")


@pytest.mark.parametrize("raw", ["lun,jue", "L J", "lunes y jueves", "1,4", "mon,thu", "Lun; Jue", "lunes/jueves"])
def test_weekdays(raw):
    assert parse_weekdays(raw) == 0b0001001


def test_weekdays_edges():
    assert parse_weekdays("") == 0
    assert parse_weekdays("L M X J V S D") == 0b1111111
    assert weekdays_from_mask(0b0001001) == [1, 4]
    with pytest.raises(FormatError) as e:
        parse_weekdays("lun,funes")
    assert e.value.code == "contract.row.invalid_weekdays"


@pytest.mark.parametrize("raw,exp", [("sí", True), ("x", True), ("verdadero", True), ("no", False),
                                     ("falso", False), ("", None), ("Y", True), ("0", False), (True, True), (None, None)])
def test_bool(raw, exp):
    assert parse_bool(raw) is exp


def test_name_keys_match():
    assert normalise_key("  Granos del Valle S.A. ", "name") == normalise_key("granos del valle sa", "name") == "granos del valle"
    assert normalise_key("Distribuidora Pérez ", "name") == normalise_key("distribuidora perez", "name")


def test_name_suffixes():
    assert normalise_key("Acme S.A. de C.V.", "name") == "acme"
    assert normalise_key("Acme Ltda.", "name") == "acme"
    assert normalise_key("Sa", "name") == "sa"                       # never strips the whole name
    assert normalise_key("Acme SA", "name", strip_legal_suffix=False) == "acme sa"
    assert normalise_key("Andina-Norte", "name") != normalise_key("AndinaNorte", "name")
    assert normalise_key("Acme\u200b  Foods\u00a0Inc", "name") == "acme foods"


def test_code_key():
    assert normalise_key(" 00123\u200b") == "00123" and normalise_key("AbC-1") == "abc-1"
    assert normalise_key(None) == "" and normalise_key("A.B  C") == "a.b c"


def test_issue_is_frozen_with_defaults():
    i = Issue("contract.row.invalid_number", "warn", {"value": "x"})
    assert i.column is None and i.lines == ()
    with pytest.raises(Exception):
        i.code = "other"


# ---- fix round 1 -------------------------------------------------------------

def test_three_trailing_digits_are_thousands_only_after_a_short_head():
    assert parse_number("1234,567") == 1234.567
    assert parse_number("12345.678") == 12345.678
    assert parse_number("0,125") == 0.125
    assert parse_number("1,250") == 1250.0
    assert detect_number_format(["1234.567"]).ask is None
    assert detect_number_format(["12345.678", "2.5"]).decimal == "dot"
    assert detect_number_format(["0.125"]).ask is None
    assert detect_number_format(["1.250"]).ask == "contract.ask.dot_thousands"


def test_lone_comma_three_digits_stays_a_decimal_separator_question():
    # "1,250" is 1250 in English and 1.25 in comma-decimal countries: ask, never guess.
    assert detect_number_format(["1,250", "2,500"]).ask == "contract.ask.decimal_separator"


@pytest.mark.parametrize("bad", ["1,2,3", "1.2.3", "50 0", "1 2", "1,23,456", "--5", "1.234.56", "1 234 5", "(-5)"])
def test_malformed_grouping_is_rejected(bad):
    with pytest.raises(FormatError) as e:
        parse_number(bad)
    assert e.value.code == "contract.row.invalid_number"


@pytest.mark.parametrize("ok,exp", [("1 234 567,5", 1234567.5), ("1'234'567", 1234567.0), ("1.234.567,89", 1234567.89),
                                    ("1,234,567.89", 1234567.89), ("-1 234", -1234.0)])
def test_well_formed_grouping_is_accepted(ok, exp):
    assert parse_number(ok) == exp


@pytest.mark.parametrize("raw,mask", [("lun-vie", 0b0011111), ("lunes a viernes", 0b0011111), ("mon-fri", 0b0011111),
                                      ("L-V", 0b0011111), ("vie-lun", 0b1110001), ("sab-dom", 0b1100000),
                                      ("1-5", 0b0011111), ("lun-mie,vie", 0b0010111), ("14", 0b0001001)])
def test_weekday_ranges_and_digit_runs(raw, mask):
    assert parse_weekdays(raw) == mask


def test_dangling_range_is_rejected():
    for bad in ("lun-", "-vie", "80"):
        with pytest.raises(FormatError):
            parse_weekdays(bad)


def test_two_digit_years_pivot_at_70():
    assert parse_date("30/11/26") == date(2026, 11, 30)
    assert parse_date("30/11/69", order="dmy") == date(2069, 11, 30)
    assert parse_date("30/11/70", order="dmy") == date(1970, 11, 30)
    assert detect_date_format(["30/11/26"]).order == "dmy"


def test_typed_integers():
    assert parse_date(20261130) == date(2026, 11, 30)
    assert parse_date(46356.0) == date(2026, 11, 30)
    for bad in (5, 19999, 20261399):
        with pytest.raises(FormatError):
            parse_date(bad)


def test_trailing_junk_after_a_date_is_rejected():
    assert parse_date("30/11/2026 10:30") == date(2026, 11, 30)
    assert parse_date("2026-11-30 10:30:00") == date(2026, 11, 30)
    for bad in ("30/11/2026 hola", "2026-11-30xyz", "30/11/2026 25"):
        with pytest.raises(FormatError):
            parse_date(bad)


@pytest.mark.parametrize("raw", ["30/11/2026 10:30 pm", "30/11/2026 10:30 p. m.", "30/11/2026 10:30 a.m.",
                                 "30/11/2026 10:30:15 PM", "30/11/2026 10:30p.m.", "2026-11-30 10:30 AM"])
def test_twelve_hour_times_keep_the_date(raw):
    assert parse_date(raw) == date(2026, 11, 30)


def test_other_trailing_junk_still_rejected_after_am_pm():
    for bad in ("30/11/2026 10:30 pmx", "30/11/2026 10:30 xm", "30/11/2026 pm"):
        with pytest.raises(FormatError):
            parse_date(bad)
