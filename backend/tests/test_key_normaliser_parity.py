"""The backend name helper and `normalise_key` are one definition of "the same name"
(data contract v2, section 2.3). Task 12 adds the SQL function to this same parity test."""
import json
import unicodedata
from pathlib import Path

from forecasting_core.contract.formats import normalise_key

from backend.inventory.supplier_key import name_key, supplier_key

CORPUS = json.loads((Path(__file__).parent / "fixtures" / "name_key_corpus.json").read_text(encoding="utf-8"))


def _pre_contract_supplier_key(name):
    """The helper as Wave A T7 shipped it, frozen here as the reference."""
    if not name:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(name))
    bare = "".join(ch for ch in decomposed
                   if not unicodedata.combining(ch) and unicodedata.category(ch) != "Po")
    return " ".join(bare.split()).casefold()


def test_corpus_has_200_names_plus_3_invisible_character_names():
    assert len(CORPUS) == 203 and len(set(CORPUS)) == 203
    assert {"Ñu", "", "   "} <= set(CORPUS)


def _invisible(n):
    return any(unicodedata.category(ch) == "Cf" for ch in n)


def _without_invisible(n):
    return "".join(ch for ch in n if unicodedata.category(ch) != "Cf")


def test_backend_helper_is_unchanged_on_the_corpus():
    for n in (n for n in CORPUS if not _invisible(n)):
        assert supplier_key(n) == _pre_contract_supplier_key(n), n
        assert name_key(n) == supplier_key(n)


def test_zero_width_soft_hyphen_and_bidi_characters_are_the_one_intended_change():
    """The contract removes invisible (Cf) characters from every key; the pre-contract helper kept
    them, so "Distribuidora​ Perez" and "Distribuidora Perez" were two suppliers. This is
    the only behaviour change of the delegation, and it only merges spellings that look identical."""
    odd = [n for n in CORPUS if _invisible(n)]
    assert len(odd) == 3
    for n in odd:
        assert supplier_key(n) == _pre_contract_supplier_key(_without_invisible(n))
        assert supplier_key(n) != _pre_contract_supplier_key(n)


def test_backend_helper_delegates_to_normalise_key():
    for n in CORPUS:
        assert supplier_key(n) == normalise_key(n, "name", strip_legal_suffix=False), n


def test_corpus_spellings_of_one_company_share_one_contract_key():
    groups = {}
    for n in CORPUS:
        groups.setdefault(normalise_key(n, "name"), []).append(n)
    assert len(groups) < len(CORPUS)  # spellings collapse
    assert normalise_key("Distribuidora Pérez S.A. ", "name") == normalise_key("distribuidora perez SA", "name")


def test_warehouse_fold_agrees():
    from backend.auth.warehouse_scope import _fold
    for n in CORPUS:
        assert _fold(n) == normalise_key(n, "name", strip_legal_suffix=False)
