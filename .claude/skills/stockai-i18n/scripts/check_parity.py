"""Parity of every language block in Frontend/src/i18n/translations.ts.

Each block (`  es: {`, `  en: {`, `  pt: {`, ...) must carry exactly the keys
of the Spanish one, with no duplicates. Exits non-zero on any gap or
duplicate. A duplicate key in a JS object literal is legal and silently
last-wins, so it never surfaces as an error — only as copy that mysteriously
ignores an edit.

Usage: python .claude/skills/stockai-i18n/scripts/check_parity.py [path]
"""
import io
import re
import sys

DEFAULT = r"Frontend/src/i18n/translations.ts"
# The catalogue mixes 'single', "double" (the generated pt block) and bare keys.
KEY = re.compile(r"""\s*(?:'([^']+)'|"([^"]+)"|([A-Za-z_][A-Za-z0-9_]*))\s*:""")
BLOCK = re.compile(r"^  ([a-z]{2}): \{\s*$")


def main(path):
    with io.open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()

    starts = [(i, m.group(1)) for i, l in enumerate(lines) if (m := BLOCK.match(l))]
    if not starts or starts[0][1] != "es":
        sys.exit("could not find the `es: {` block first")
    blocks = {}
    for n, (at, lang) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        keys = []
        for ln in lines[at + 1:end]:
            m = KEY.match(ln)
            if m:
                keys.append(m.group(1) or m.group(2) or m.group(3))
        blocks[lang] = keys

    print(" ".join(f"{lang}={len(keys)}" for lang, keys in blocks.items()))
    es = blocks["es"]
    es_set = set(es)
    ok = True
    for lang, keys in blocks.items():
        ks = set(keys)
        problems = {
            f"missing in {lang}": [k for k in es if k not in ks],
            f"only in {lang}": [k for k in keys if k not in es_set],
            f"duplicated in {lang}": sorted({k for k in keys if keys.count(k) > 1}),
        }
        for label, items in problems.items():
            if items:
                ok = False
                print(f"{label} ({len(items)}): {items[:10]}")
    if not ok:
        sys.exit(1)
    print("parity OK, no duplicates")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT)
