"""No screen may print a raw exception text.

A failure reaches the user as a sentence of the catalogue: `ApiError.message`
(already translated by `errorMessage.ts`), `errorText()` / `friendlyError()` /
`errorOr()` for a caught value, `trainingFailureText()` for a stored training
failure. This is a static wall over the frontend source, because the frontend
has no unit tests of its own.
"""
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "Frontend" / "src"

# Where the raw value is handled on purpose: the helpers themselves, the API
# client that builds ApiError, and code that inspects a message without
# showing it.
ALLOWED = {
    "lib/api.ts",
    "lib/errorMessage.ts",
    "lib/userFacingError.ts",
    "components/ui/States.tsx",
    "components/voice/VoiceProvider.tsx",  # an abort reason it compares, never shows
}

RAW = re.compile(
    r"\b(?:e|err|error|ex|exc|reason)[?!]?\.(?:message|stack)\b"
    r"|\bString\((?:e|err|error|ex|exc)\)"
    r"|\b(?:e|err|error|ex|exc)\.toString\(\)"
)
# A value already known to be an ApiError carries the translated sentence.
GUARDED = re.compile(r"\bisApiError\(|instanceof (?:ApiError|UserFacingError)\b")
COMMENT = re.compile(r"^\s*(?://|\*|/\*|\{/\*)")


def raw_sites(text: str) -> list[int]:
    lines = text.splitlines()
    out = []
    for i, line in enumerate(lines):
        if COMMENT.match(line) or not RAW.search(line.split("//")[0]):
            continue
        if GUARDED.search(line) or (i and GUARDED.search(lines[i - 1])):
            continue
        out.append(i + 1)
    return out


def test_the_scanner_sees_the_shapes_that_were_live():
    assert raw_sites("catch (e: any) { setError(e.message) }") == [1]
    assert raw_sites("setErr(e instanceof Error ? e.message : String(e))") == [1]
    assert raw_sites("addToast(t('x'), isApiError(e) ? e.message : '', 'error')") == []
    assert raw_sites("// `e.message` used to be printed here") == []


@pytest.mark.skipif(not SRC.is_dir(), reason="the frontend is not in this checkout")
def test_no_screen_prints_a_caught_exception():
    found = []
    files = [p for ext in ("*.ts", "*.tsx") for p in SRC.rglob(ext)]
    assert len(files) > 200, "the scan is looking at the wrong folder"
    for path in files:
        rel = path.relative_to(SRC).as_posix()
        if rel in ALLOWED or rel.startswith("i18n/"):
            continue
        found += [f"{rel}:{n}" for n in raw_sites(path.read_text(encoding="utf-8"))]
    # error.tsx logs to the console for developers; it shows only the digest.
    found = [f for f in found if not f.startswith("app/error.tsx")]
    assert not found, "raw exception text reaches the screen at: " + ", ".join(found)


@pytest.mark.skipif(not SRC.is_dir(), reason="the frontend is not in this checkout")
def test_every_training_failure_code_has_copy_in_the_three_languages():
    """A stored code without copy would read as the generic sentence, hiding
    the one thing the user could act on."""
    backend = Path(__file__).resolve().parents[1]
    runner = (backend / "workers" / "runner.py").read_text(encoding="utf-8")
    worker = (backend / "workers" / "worker.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'TrainingDataError\("([a-z_]+)"\)', runner))
    codes |= set(re.findall(r'\("(worker_[a-z_]+)", job\["id"\]\)', worker))
    assert {"no_models_trained", "worker_restarted"} <= codes
    catalogue = (SRC / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for code in codes | {"unexpected"}:
        n = len(re.findall(rf"""['"]errors\.training\.{code}['"]:""", catalogue))
        assert n == 3, f"errors.training.{code} is in {n} of the 3 languages"
