"""Append the same keys to the es, en and pt blocks of translations.ts.
Refuses when a key already exists in any block (a duplicate is legal JS and
silently last-wins). Usage: python add_keys.py keys.json"""
import json
import pathlib
import re
import sys

FILE = pathlib.Path(__file__).resolve().parents[2] / "src" / "i18n" / "translations.ts"
keys = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))   # {key: {es, en, pt}}
src = FILE.read_text(encoding="utf-8")
eol = "\r\n" if "\r\n" in src else "\n"
for k in keys:
    if re.search(rf"""^\s*['"]{re.escape(k)}['"]\s*:""", src, re.M):
        sys.exit(f"refusing: {k} already exists")


def sq(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def block_end(text, lang):
    start = text.index(f"{eol}  {lang}: {{{eol}")
    nxt = [text.find(f"{eol}  {o}: {{{eol}", start + 1) for o in ("es", "en", "pt") if o != lang]
    nxt = [n for n in nxt if n > start]
    end_marker = text.index(f"{eol}}} as const", start)
    stop = min(nxt + [end_marker])
    close = text.rindex(f"{eol}  }},", start, stop + len(eol) + 4)
    return close


for lang in ("pt", "en", "es"):          # from the end of the file backwards
    at = block_end(src, lang)
    lines = [f"    {sq(k) if lang != 'pt' else json.dumps(k)}: {sq(v[lang]) if lang != 'pt' else json.dumps(v[lang], ensure_ascii=False)}," for k, v in keys.items()]
    src = src[:at] + eol + eol.join(lines) + src[at:]
FILE.write_text(src, encoding="utf-8", newline="") if False else open(FILE, "w", encoding="utf-8", newline="").write(src)
print(f"added {len(keys)} keys to es, en and pt")
