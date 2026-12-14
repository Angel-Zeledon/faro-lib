// Responsive tiers: the pure part of lib/breakpoints.ts, in plain node.
//
//   node Frontend/tests/breakpoints.mjs
import { registerHooks, createRequire } from 'node:module'
import { readFileSync, existsSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const require = createRequire(import.meta.url)
const ts = require('typescript')

registerHooks({
  resolve(specifier, context, next) {
    if (specifier.startsWith('.') && context.parentURL?.endsWith('.ts') && !/\.[cm]?[jt]s$/.test(specifier)) {
      const file = resolve(dirname(fileURLToPath(context.parentURL)), specifier + '.ts')
      if (existsSync(file)) return { url: pathToFileURL(file).href, shortCircuit: true }
    }
    return next(specifier, context)
  },
  load(url, context, next) {
    if (url.endsWith('.ts')) {
      const source = ts.transpileModule(readFileSync(fileURLToPath(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, verbatimModuleSyntax: false },
      }).outputText
      return { format: 'module', source, shortCircuit: true }
    }
    return next(url, context)
  },
})

const { tierFor, PHONE_MAX, TABLET_MAX, MEDIA } = await import(
  pathToFileURL(resolve(here, '../src/lib/breakpoints.ts')).href)

const CASES = [
  ['360 is phone', () => tierFor(360) === 'phone'],
  ['699 is phone', () => tierFor(699) === 'phone'],
  ['700 is tablet', () => tierFor(700) === 'tablet'],
  ['768 is tablet', () => tierFor(768) === 'tablet'],
  ['1024 is tablet', () => tierFor(1024) === 'tablet'],
  ['1279 is tablet', () => tierFor(1279) === 'tablet'],
  ['1280 is desktop', () => tierFor(1280) === 'desktop'],
  ['1440 is desktop', () => tierFor(1440) === 'desktop'],
  ['limits', () => PHONE_MAX === 699 && TABLET_MAX === 1279],
  ['media queries', () => MEDIA.phone === '(width < 700px)'
    && MEDIA.tablet === '(width >= 700px) and (width < 1280px)'
    && MEDIA.desktop === '(width >= 1280px)'
    && MEDIA.touch === '(hover: none) and (pointer: coarse)'],
  // globals.css must use exactly the TS numbers: every tier query appears in
  // the stylesheet and no media query still uses the old 768 / 699 / 1279 lines.
  ['globals.css uses the TS tier queries', () => {
    const css = readFileSync(resolve(here, '../src/app/globals.css'), 'utf8')
    return css.includes(`@media ${MEDIA.phone}`) && css.includes(`@media ${MEDIA.tablet}`)
      && !/@media[^{]*(max-width: ?(768|699|1279)px)/.test(css)
  }],
  ['mobileForms.css uses the phone query', () =>
    readFileSync(resolve(here, '../src/components/mobile/mobileForms.css'), 'utf8').includes(`@media ${MEDIA.phone}`)],
]

let passed = 0
const failures = []
for (const [name, fn] of CASES) {
  let ok = false
  try { ok = fn() === true } catch (e) { ok = false; console.log('  threw:', name, e?.message) }
  if (ok) passed++
  else failures.push(name)
}
for (const f of failures) console.log('FAIL', f)
console.log(`${passed}/${CASES.length} passed`)
process.exit(failures.length ? 1 : 0)
