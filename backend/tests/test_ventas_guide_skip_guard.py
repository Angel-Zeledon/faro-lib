"""The page has no unit harness; the guard that keeps "continue without the
guided view" from being undone is checked on its source."""
from pathlib import Path

PAGE = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "app" / "ventas" / "page.tsx"


def test_mapping_preview_effect_respects_guided_off():
    src = PAGE.read_text(encoding="utf-8")
    start = src.index("The person picked a column in the advanced view")
    effect = src[start:src.index("previewGuidedReading", start)]
    assert "guidedOffRef.current" in effect


def test_new_file_resets_guided_off():
    src = PAGE.read_text(encoding="utf-8")
    assert src.count("guidedOffRef.current = false") >= 1
