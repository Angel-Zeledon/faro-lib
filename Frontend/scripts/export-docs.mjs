// Export the help center (src/i18n/docs) to JSON for the PDF manual
// (backend/scripts/build_manual.py), so the manual and the online tutorial are
// one text and cannot drift apart.
//
//   cd Frontend && node scripts/export-docs.mjs   ->  ../docs/manual/content.json
//
// The docs are TypeScript modules of plain data. They are transpiled in memory
// with the project's own `typescript` package (no extra dependency) into a
// scratch folder and imported from there.
import ts from 'typescript'
import { mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { tmpdir } from 'node:os'

const HERE = dirname(fileURLToPath(import.meta.url))
const DOCS_SRC = join(HERE, '..', 'src', 'i18n', 'docs')
const OUT = join(HERE, '..', '..', 'docs', 'manual', 'content.json')
const TMP = join(tmpdir(), `stockai-docs-export-${process.pid}`)

mkdirSync(TMP, { recursive: true })
try {
  for (const file of readdirSync(DOCS_SRC).filter(f => f.endsWith('.ts'))) {
    const src = readFileSync(join(DOCS_SRC, file), 'utf8')
    let js = ts.transpileModule(src, {
      compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 },
    }).outputText
    // `@/i18n/docs/x` -> `./x.mjs`; type-only imports are already gone.
    js = js.replace(/from ['"]@\/i18n\/docs\/([\w-]+)['"]/g, "from './$1.mjs'")
    if (/from ['"]@\//.test(js)) throw new Error(`${file} imports outside src/i18n/docs; export it differently`)
    writeFileSync(join(TMP, file.replace(/\.ts$/, '.mjs')), js)
  }
  const { DOCS } = await import(pathToFileURL(join(TMP, 'index.mjs')).href)
  const { DOC_TREE } = await import(pathToFileURL(join(TMP, 'tree.mjs')).href)
  const { DOCS_CHROME } = await import(pathToFileURL(join(TMP, 'chrome.mjs')).href).catch(() => ({}))
  const sectionTitles = {}
  for (const lang of ['es', 'en']) {
    const c = DOCS_CHROME?.[lang]?.sections ?? {}
    sectionTitles[lang] = Object.fromEntries(Object.entries(c).map(([k, v]) => [k, { title: v.title, blurb: v.blurb }]))
  }
  const sections = DOC_TREE.map(s => ({
    slug: s.slug,
    pages: s.pages.length ? s.pages.map(p => `${s.slug}/${p}`) : [s.slug],
  }))
  writeFileSync(OUT, JSON.stringify({ sections, sectionTitles, pages: DOCS }, null, 1))
  console.log(`wrote ${OUT}`)
} finally {
  rmSync(TMP, { recursive: true, force: true })
}
