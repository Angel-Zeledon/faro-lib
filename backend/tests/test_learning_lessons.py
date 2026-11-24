"""The training site's lessons (Frontend/src/i18n/learning): every lesson has its
long form in the three languages and its labs, every screenshot a lab shows
exists, and the sizes the page reserves are the files' own.

Static checks on the sources: the content has no server of its own.
"""
import re
import struct
from pathlib import Path

import pytest

from backend.learning.catalog import MODULES

SRC = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "i18n" / "learning"
SHOTS = Path(__file__).resolve().parents[2] / "Frontend" / "public" / "docs-img"
LANGS = ("es", "en", "pt")

pytestmark = pytest.mark.skipif(not SRC.is_dir(), reason="the frontend is not in this checkout")


@pytest.mark.parametrize("module", MODULES)
def test_each_lesson_has_its_text_and_its_labs(module):
    for lang in LANGS:
        text = (SRC / lang / f"{module}.ts").read_text(encoding="utf-8")
        assert "export const depth: LessonDepth" in text, f"{lang}/{module}"
    assert (SRC / "labs" / f"{module}.ts").is_file(), module


def test_the_loaders_name_every_lesson():
    for name in ("index.ts", "labs.ts"):
        text = (SRC / name).read_text(encoding="utf-8")
        for module in MODULES:
            assert re.search(rf"\b{module}: \(\) => import\(", text), f"{name}: {module}"


def _sizes():
    text = (SRC / "shotSizes.ts").read_text(encoding="utf-8")
    return {k: (int(w), int(h)) for k, w, h in re.findall(r"'([a-z]+/[\w-]+)': \[(\d+), (\d+)\]", text)}


def test_every_screenshot_of_the_labs_exists_in_both_languages():
    used = set()
    for f in (SRC / "labs").glob("*.ts"):
        text = f.read_text(encoding="utf-8")
        used |= set(re.findall(r"""\bimg: ['"]([\w-]+)['"]""", text))
        # Lessons that pass the name through a small helper still write it quoted.
        used |= {n for n in re.findall(r"""['"]([a-z]+(?:-[a-z]+)*-\d\d-[\w-]+)['"]""", text)}
    assert len(used) > 30
    missing = [f"{lang}/{n}" for n in sorted(used) for lang in ("es", "en") if not (SHOTS / lang / f"{n}.png").is_file()]
    assert not missing, missing
    sizes = _sizes()
    wrong = []
    for n in sorted(used):
        # Portuguese only where the capture was taken; otherwise the Spanish one.
        for lang in ("es", "en", *(["pt"] if (SHOTS / "pt" / f"{n}.png").is_file() else [])):
            head = (SHOTS / lang / f"{n}.png").read_bytes()[:24]
            real = struct.unpack(">II", head[16:24])
            if sizes.get(f"{lang}/{n}") != real:
                wrong.append((lang, n, sizes.get(f"{lang}/{n}"), real))
    assert not wrong, wrong
    ghosts = [k for k in sizes if k.startswith("pt/") and not (SHOTS / f"{k}.png").is_file()]
    assert not ghosts, ghosts


def test_no_lesson_uses_the_forbidden_word():
    """House style: the Spanish slang for money is not used anywhere."""
    hits = [str(f.relative_to(SRC)) for f in SRC.rglob("*.ts")
            if re.search(r"\bplata\b", f.read_text(encoding="utf-8"), re.I)]
    assert not hits, hits


def test_every_stock_import_field_has_a_label_in_the_three_languages():
    """The import wizard builds `setupStock.import.field.<field>` from the
    backend's list: a field without copy showed its raw key on screen."""
    from backend.utils.stock_import import CANONICAL_FIELDS
    text = (SRC.parent / "translations.ts").read_text(encoding="utf-8")
    missing = [f for f in CANONICAL_FIELDS
               if len(re.findall(rf"""['"]setupStock\.import\.field\.{f}['"]:""", text)) != 3]
    assert not missing, missing
