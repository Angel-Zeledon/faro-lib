"""Placeholders the UI would render raw: `{sku}` on screen instead of a value.

`t(key, params)` replaces every `{name}` it is given, globally. Two ways a
placeholder still reaches the user:

1. The call site never supplies it — neither in the params object nor in a
   chained `.replace(...)`. The language that carries the placeholder shows
   it verbatim.
2. The call site does `t('key').replace('{x}', v)`: a string pattern swaps the
   FIRST occurrence only, so a sentence that names `{from}` twice keeps the
   second one raw (`transfers.cancel_msg` shipped that way).

It also reports keys whose placeholder sets differ between languages (a
translator dropped `{n}` in pt, or en names `{qty}` where es says `{count}`),
since a call site written against one language then breaks another.

Static literals only. A params object held in a local `const p = {...}` is
followed, and so is a chain hung on a group (`(a ? t('x') : t('y')).replace(...)`);
a dynamic key, a params object from elsewhere, or a template stored and
replaced later is listed as "unchecked" rather than guessed at.

Usage: python .claude/skills/stockai-i18n/scripts/check_placeholders.py [src_dir]
"""
import io
import os
import re
import sys

DEFAULT_SRC = r"Frontend/src"
BLOCK = re.compile(r"^  ([a-z]{2}): \{\s*$", re.M)
ENTRY_KEY = re.compile(r"""(?m)^\s*(?:'([^']+)'|"([^"]+)"|([A-Za-z_][A-Za-z0-9_]*))\s*:\s*""")
PH = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
CALL = re.compile(r"""\b(?:t|say)\(\s*(['"])([A-Za-z0-9_.]+)\1""")
QUOTES = "'\"`"


def read_string(text, i):
    """Read one JS string literal starting at text[i]; return (value, end)."""
    q = text[i]
    j = i + 1
    out = []
    while j < len(text):
        c = text[j]
        if c == "\\":
            out.append(text[j + 1])
            j += 2
            continue
        if c == q:
            return "".join(out), j + 1
        out.append(c)
        j += 1
    raise ValueError("unterminated string")


def skip_ws(text, i):
    while i < len(text):
        if text[i].isspace():
            i += 1
        elif text.startswith("//", i):
            i = text.find("\n", i)
            i = len(text) if i < 0 else i
        elif text.startswith("/*", i):
            i = text.find("*/", i) + 2
        else:
            break
    return i


def read_value(text, i):
    """A catalogue value: one or more string literals joined by `+`."""
    parts = []
    while True:
        i = skip_ws(text, i)
        if i >= len(text) or text[i] not in QUOTES:
            return ("".join(parts) if parts else None), i
        s, i = read_string(text, i)
        parts.append(s)
        i = skip_ws(text, i)
        if i < len(text) and text[i] == "+":
            i += 1
            continue
        return "".join(parts), i


def load_catalogue(path):
    with io.open(path, encoding="utf-8") as f:
        text = f.read()
    starts = [(m.start(), m.group(1)) for m in BLOCK.finditer(text)]
    langs = {}
    for n, (at, lang) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(text)
        body = text[at:end]
        entries = {}
        pos = body.index("{") + 1
        while True:
            m = ENTRY_KEY.search(body, pos)
            if not m:
                break
            key = m.group(1) or m.group(2) or m.group(3)
            value, pos = read_value(body, m.end())
            if value is None:
                pos = m.end()
                continue
            entries[key] = value
        langs[lang] = entries
    return langs


def match_close(text, i):
    """Index just past the bracket that closes the one opened at text[i]."""
    pairs = {"(": ")", "{": "}", "[": "]"}
    stack = [pairs[text[i]]]
    j = i + 1
    while j < len(text) and stack:
        c = text[j]
        if c in QUOTES:
            if c == "`":
                j = skip_template(text, j)
            else:
                _, j = read_string(text, j)
            continue
        if text.startswith("//", j) or text.startswith("/*", j):
            j = skip_ws(text, j)
            continue
        if c in pairs:
            stack.append(pairs[c])
        elif c in ")}]":
            stack.pop()
        j += 1
    return j


def skip_template(text, i):
    j = i + 1
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "`":
            return j + 1
        if text.startswith("${", j):
            j = match_close(text, j + 1)
            continue
        j += 1
    return j


def object_keys(text, i):
    """Top-level keys of the object literal at text[i] ('{'); None if a spread."""
    end = match_close(text, i)
    body = text[i + 1:end - 1]
    keys = set()
    depth = 0
    k = 0
    token_start = True
    while k < len(body):
        c = body[k]
        if c in QUOTES:
            if depth == 0 and token_start and c != "`":
                s, k2 = read_string(body, k)
                if skip_ws(body, k2) < len(body) and body[skip_ws(body, k2)] == ":":
                    keys.add(s)
                k = k2
            else:
                k = skip_template(body, k) if c == "`" else read_string(body, k)[1]
            token_start = False
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0 and c == ",":
            token_start = True
            k += 1
            continue
        if depth == 0 and token_start and not c.isspace():
            if body.startswith("...", k):
                return None, end
            m = re.match(r"[A-Za-z_$][A-Za-z0-9_$]*", body[k:])
            if m:
                keys.add(m.group(0))  # `name: v` and shorthand `name` alike
                k += len(m.group(0))
                token_start = False
                continue
            token_start = False
        k += 1
    return keys, end


def chained_replaces(text, i):
    """`.replace(...)` calls chained after a t(...) that ends at text[i]."""
    single, glob = [], set()
    generic = False
    while True:
        j = skip_ws(text, i)
        m = re.match(r"\.(replace|replaceAll)\(", text[j:])
        if not m:
            return single, glob, generic
        arg = skip_ws(text, j + m.end())
        if text[arg] in "'\"":
            s, _ = read_string(text, arg)
            ph = PH.fullmatch(s)
            if ph:
                (glob.add if m.group(1) == "replaceAll" else single.append)(ph.group(1))
        elif text[arg] == "/":
            rx = re.match(r"/((?:\\.|[^/\\])+)/([a-z]*)", text[arg:])
            if rx:
                lit = re.fullmatch(r"\\\{([A-Za-z_][A-Za-z0-9_]*)\\\}", rx.group(1))
                if lit:
                    (glob.add if "g" in rx.group(2) else single.append)(lit.group(1))
                elif "g" in rx.group(2):
                    generic = True
        i = match_close(text, j + m.end() - 1)


def local_object(text, name, before):
    """Keys of the nearest `const name = {...}` above `before`, or None."""
    found = None
    for m in re.finditer(r"\b(?:const|let|var)\s+%s\s*(?::[^=]+)?=\s*\{" % re.escape(name), text[:before]):
        found = m
    if not found:
        return None
    keys, _ = object_keys(text, found.end() - 1)
    return keys


def resolve_object(text, i, before):
    """Keys of the object literal at text[i], following `...local` spreads."""
    end = match_close(text, i)
    keys, _ = object_keys(text, i)
    if keys is not None:
        return keys
    keys = set()
    plain = re.sub(r"\.\.\.\s*([A-Za-z_$][\w$]*)", ",", text[i:end])
    own, _ = object_keys(plain, 0)
    keys |= own or set()
    for spread in re.findall(r"\.\.\.\s*([A-Za-z_$][\w$]*)", text[i:end]):
        sub = local_object(text, spread, before)
        if sub is None:
            return None
        keys |= sub
    return keys


def enclosing_groups(text, i, levels=2, reach=600):
    """Ends of the bare `( ... )` groups that wrap position i (innermost first)."""
    ends = []
    depth = 0
    j = i - 1
    stop = max(0, i - reach)
    while j >= stop and len(ends) < levels:
        c = text[j]
        if c in "'\"":
            j = text.rfind(c, stop, j)
            if j < 0:
                break
        elif c in ")]}":
            depth += 1
        elif c in "([{":
            if depth == 0:
                if c != "(":
                    break
                k = j - 1
                while k >= 0 and text[k].isspace():
                    k -= 1
                if k >= 0 and (text[k].isalnum() or text[k] in "_$)]"):
                    break  # a call's argument list, not a group
                ends.append(match_close(text, j))
            else:
                depth -= 1
        j -= 1
    return ends


def main(src):
    langs = load_catalogue(os.path.join(src, "i18n", "translations.ts"))
    es = langs["es"]
    problems = 0

    def phs(key):
        return {lang: PH.findall(entries.get(key, "")) for lang, entries in langs.items()}

    # 1. Placeholder sets that differ between languages.
    drift = []
    for key in es:
        sets = {lang: set(v) for lang, v in phs(key).items() if key in langs[lang]}
        if len({frozenset(s) for s in sets.values()}) > 1:
            drift.append((key, sets))
    print(f"catalogue: {', '.join(f'{l}={len(e)}' for l, e in langs.items())}")
    print(f"\n[language drift] keys whose placeholders differ between languages: {len(drift)}")
    for key, sets in drift:
        print(f"  {key}: " + "  ".join(f"{l}={sorted(s)}" for l, s in sets.items()))
    problems += len(drift)

    # 2/3. Call sites.
    raw, first_only, unchecked = [], [], []
    for root, _dirs, files in os.walk(src):
        if "i18n" in root:
            continue
        for name in files:
            if not name.endswith((".ts", ".tsx")):
                continue
            path = os.path.join(root, name)
            with io.open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
            for m in CALL.finditer(text):
                key = m.group(2)
                per_lang = phs(key)
                needed = set().union(*map(set, per_lang.values()))
                if not needed:
                    continue
                where = f"{os.path.relpath(path, src)}:{text.count(chr(10), 0, m.start()) + 1}"
                open_paren = m.start() + m.group(0).index("(")
                close = match_close(text, open_paren)
                k = skip_ws(text, m.end())
                supplied = set()
                if text[k] == ",":
                    a = skip_ws(text, k + 1)
                    var = re.match(r"([A-Za-z_$][\w$]*)\s*\)", text[a:])
                    keys = (resolve_object(text, a, m.start()) if text[a] == "{"
                            else local_object(text, var.group(1), m.start()) if var
                            else None)
                    if keys is None:
                        unchecked.append((where, key, "params not visible here"))
                        continue
                    supplied |= keys
                if re.match(r"\s*[!=]==", text[close:]):
                    continue  # an existence probe (`t(k) === k`), never rendered
                single, glob, generic = chained_replaces(text, close)
                for end in enclosing_groups(text, m.start()):
                    s2, g2, gen2 = chained_replaces(text, end)
                    single += s2
                    glob |= g2
                    generic = generic or gen2
                if generic:
                    continue
                supplied |= glob
                missing = sorted(p for p in needed - supplied - set(single))
                if missing:
                    if not single and not supplied:
                        unchecked.append((where, key, f"no params at the call (needs {missing})"))
                    else:
                        raw.append((where, key, missing))
                for p in set(single) - glob:
                    worst = max(v.count(p) for v in per_lang.values())
                    if worst > 1:
                        first_only.append((where, key, p, worst))

    print(f"\n[raw placeholder] call sites that leave a placeholder unreplaced: {len(raw)}")
    for where, key, missing in raw:
        print(f"  {where}  {key}  missing {missing}")
    print(f"\n[first occurrence only] .replace('{{x}}') on a key naming {{x}} more than once: {len(first_only)}")
    for where, key, p, n in first_only:
        print(f"  {where}  {key}  {{{p}}} x{n}")
    print(f"\n[unchecked] placeholder keys with no visible params (review by hand): {len(unchecked)}")
    for where, key, why in unchecked:
        print(f"  {where}  {key}  {why}")
    problems += len(raw) + len(first_only)
    print(f"\nproblems={problems}")
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC)
