"""Every audited action and target type has a sentence on screen, in both
languages. A new route in backend/audit/catalog.py without one showed up as
"Audit file drop source created" on Mi cuenta and as the raw
`file_drop.source_deleted` in the audit trail. No database."""

import re
from pathlib import Path

from backend.audit import catalog

TRANSLATIONS = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n" / "translations.ts"


def _blocks() -> dict[str, set[str]]:
    text = TRANSLATIONS.read_text(encoding="utf-8")
    es_start = re.search(r"^\s{2}es: \{", text, re.M).start()
    en_start = re.search(r"^\s{2}en: \{", text, re.M).start()
    keys = lambda block: set(re.findall(r"^\s+'([^']+)':", block, re.M))  # noqa: E731
    return {"es": keys(text[es_start:en_start]), "en": keys(text[en_start:])}


def test_every_audited_action_has_a_label_in_both_languages():
    blocks = _blocks()
    actions = sorted({r.action for r in catalog.ROUTES.values()})
    assert len(actions) > 50                       # an empty catalogue would pass vacuously
    for lang, keys in blocks.items():
        missing = [a for a in actions if f"audit.action.{a}" not in keys]
        assert missing == [], f"{lang}: audit actions with no label: {missing}"


def test_every_audit_target_type_has_a_label_in_both_languages():
    blocks = _blocks()
    for lang, keys in blocks.items():
        missing = [t for t in catalog.TARGET_TYPES if f"audit.target.{t}" not in keys]
        assert missing == [], f"{lang}: audit target types with no label: {missing}"
