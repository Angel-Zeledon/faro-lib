"""The Portuguese backend catalogue covers every sentence the assistant says.

A Portuguese spoken answer ended with the Spanish "No pude verificar estas
cifras…" because `_PT` held only screen names and `render` falls back to
Spanish for anything missing. These tests pin the assistant's sentences.
"""
import string

from backend.notifications.locale import _EN, _ES, _PT, render

ASSISTANT_KEYS = sorted(
    k for k in _EN if k.startswith(("assistant_", "llm_problem_", "llm_custom_"))
)


def _fields(template: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(template) if f}


def test_every_assistant_sentence_in_english_exists_in_portuguese():
    missing = [k for k in ASSISTANT_KEYS if k not in _PT]
    assert ASSISTANT_KEYS, "no assistant keys found in _EN — the prefix filter is wrong"
    assert missing == [], f"Portuguese catalogue is missing: {missing}"


def test_portuguese_templates_take_the_same_placeholders_as_spanish():
    for key, template in _PT.items():
        assert key in _ES, f"{key} exists only in Portuguese"
        assert _fields(template) == _fields(_ES[key]), key


def test_the_unverified_warning_renders_in_portuguese_not_spanish():
    out = render("pt", "assistant_unverified", numbers="151")
    assert "151" in out
    assert out != render("es", "assistant_unverified", numbers="151")
    assert "No pude" not in out
