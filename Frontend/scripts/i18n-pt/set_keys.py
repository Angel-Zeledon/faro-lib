"""Change the value of existing keys in the es, en and pt blocks of
translations.ts. Refuses when a key is missing from a block or appears twice in
it. Usage: python set_keys.py values.json   ({key: {es, en, pt}})"""
import json
import pathlib
import re
import sys

FILE = pathlib.Path(__file__).resolve().parents[2] / "src" / "i18n" / "translations.ts"
values = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
src = FILE.read_text(encoding="utf-8")
eol = "\r\n" if "\r\n" in src else "\n"
starts = {lang: src.index(f"{eol}  {lang}: {{{eol}") for lang in ("es", "en", "pt")}
order = sorted(starts, key=starts.get)
bounds = {lang: (starts[lang], starts[order[i + 1]] if i + 1 < len(order) else len(src))
          for i, lang in enumerate(order)}


def sq(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


edits = []
for key, per in values.items():
    for lang in ("es", "en", "pt"):
        lo, hi = bounds[lang]
        pat = re.compile(rf"""^(\s*)(['"]){re.escape(key)}\2(\s*:\s*)(?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"),\s*$""", re.M)
        hits = [m for m in pat.finditer(src, lo, hi)]
        if len(hits) != 1:
            sys.exit(f"refusing: {key} found {len(hits)} times in the {lang} block")
        m = hits[0]
        val = json.dumps(per[lang], ensure_ascii=False) if m.group(2) == '"' else sq(per[lang])
        edits.append((m.start(), m.end(), f"{m.group(1)}{m.group(2)}{key}{m.group(2)}{m.group(3)}{val},"))
for start, end, text in sorted(edits, reverse=True):
    src = src[:start] + text + src[end:]
open(FILE, "w", encoding="utf-8", newline="").write(src)
print(f"updated {len(values)} keys in es, en and pt")
