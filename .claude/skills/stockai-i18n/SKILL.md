---
name: stockai-i18n
description: Use when adding or changing any text a user reads in StockAI — UI copy, error messages, email or WhatsApp bodies — when adding a backend error, when a raw key like "inventory.source_file" appears on screen, or before committing a change that touched translations.ts. Enforces the es/en catalogue rules and ships the two scripts that verify them.
---

# Copy in StockAI

The rule (CLAUDE.md, "Language"): **all code is English; the only Spanish is
end-user copy, and it lives in one place.** Getting this wrong is not cosmetic —
an English-mode user has been shown Spanish errors, and `/hoy` once printed raw
i18n key names at buyers.

## Where copy is allowed to live

| Kind | Where |
|---|---|
| UI copy | the `es` / `en` values of `Frontend/src/i18n/translations.ts` — keys are English |
| Backend user-visible failure | `AppError(code, english_fallback, status_code=…, params=…)`. The frontend renders `errors.<code>`. **Never** Spanish prose in backend logic. |
| Email / WhatsApp / PDF (the frontend never sees these) | `backend/notifications/locale.py`, keyed by English identifiers |

Numbers go in `params`, never baked into a sentence — the sentence must be
reorderable by a translator.

## Deliberately Spanish, do NOT "fix"

These are values read from real user input or persisted data, not copy:
CSV header aliases (`fecha`, `ventas`, `categoria`), payment terms (`contado`,
`quincenal`), calendar catalog keys, the persisted signals (`PEDIR_YA`,
`SOBRESTOCK`, …), app routes (`/hoy`, `/pedidos`, `/skus`), downloadable
template headers, and the landing page's marketing copy.

## Voice

**Tuteo, never voseo.** "Sube el archivo", not "Subí el archivo"; "puedes", not
"podés". Read neighbouring entries before writing — a mismatched register reads
as a different product.

## Strings that become persisted names

`"{name} (editado)"` and `"{name} (copia)"` are not messages: they become the
stored name of a dataset and of a run. Hardcoding them left English users with
Spanish filenames forever. Route them through i18n like anything else.

## Libraries with no React context

Do not smuggle a hook into a pure function. Return a stable code + params and
let the caller translate, or take `t` as an argument — the pattern
`Frontend/src/lib/explanationCopy.ts` and `csvCheck.ts` already use.

## Never render a raw key

`t()` echoes an unmapped key back, so a missing entry puts `inventory.source_file`
on screen. Always fall back to something meaningful, the way `enumLabels.ts` does.

## Placeholders: pass them through `t()`

`t('key', { from, to })` replaces every `{name}`, everywhere in the string.
`t('key').replace('{from}', v)` replaces only the FIRST one — a sentence that
names `{from}` twice (or a translator who repeats it in pt) keeps the second
raw. Pass params to `t()`; never chain `.replace('{x}', …)` in new code. Every
language must carry the same set of placeholders as `es`.

## Verify before committing

The scripts live in `.claude/skills/stockai-i18n/scripts/`. Run all three:

```bash
python .claude/skills/stockai-i18n/scripts/check_parity.py        # es/en/pt counts, gaps, duplicates
python .claude/skills/stockai-i18n/scripts/check_missing.py       # keys the UI asks for that the catalogue lacks
python .claude/skills/stockai-i18n/scripts/check_placeholders.py  # {x} a call site would render raw, in any language
```

`check_placeholders.py` compares each `t('literal.key', …)` call's params (the
object, a local `const p = {…}` it names, or chained `.replace`s) with the
placeholders of that key in every language. It fails on a missing param, on
`.replace('{x}')` against a key that names `{x}` twice, and on placeholder sets
that differ between languages; calls it cannot follow are listed as
"unchecked" for a look by hand.

Parity must be exact and duplicates zero — a duplicate key in a JS object
literal is legal and silently last-wins, which is how a catalogue drifts.

## Merging a batch of keys

Pasting dozens of lines by hand is how a key lands in the wrong language block.
Splice with a script that refuses to run when the two blocks disagree, and that
skips keys already present instead of duplicating them.
