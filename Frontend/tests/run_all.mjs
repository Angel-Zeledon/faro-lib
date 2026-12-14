/**
 * One command for the whole front end, and one number at the end.
 *
 * Until now the browser suites were three separate `node tests/*.mjs` calls
 * you had to remember, plus two i18n scripts under `.claude/skills/`, and
 * `scripts/run_tests.py` covered none of them. So "does the product work?"
 * had no answer that did not start with "well, which script did you run?".
 * That is the whole reason this file exists.
 *
 * Order matters. The static checks run first because they are seconds, not
 * minutes, and because a catalogue with a missing key makes every screen that
 * asks for it suspicious — better to be told the key's name than to go
 * hunting for it in a browser. The suites that need a running app come after.
 *
 * Run:  node tests/run_all.mjs
 *       node tests/run_all.mjs --static    (no app needed; just the catalogue)
 *
 * Needs, for the browser part: the backend on the port `Frontend/.env.local`
 * names, the frontend on :5000, and the demo tenant seeded
 * (`python -m backend.scripts.seed_demo`).
 */
import { spawn } from 'node:child_process'
import path from 'node:path'
import fs from 'node:fs'
import { fileURLToPath } from 'node:url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(__dirname, '../..')
const staticOnly = process.argv.includes('--static')

const PYTHON = [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

/** Static first: seconds, and they name the exact key when they fail. */
const STATIC = [
  { name: 'i18n parity (es/en counts, gaps, duplicates)',
    cmd: PYTHON, args: ['.claude/skills/stockai-i18n/scripts/check_parity.py'] },
  { name: 'i18n missing (keys the UI asks for)',
    cmd: PYTHON, args: ['.claude/skills/stockai-i18n/scripts/check_missing.py'] },
  // `node node_modules/typescript/bin/tsc`, not `npx`: since Node 20,
  // spawning a `.cmd` without a shell throws EINVAL on Windows, and turning
  // the shell on to work around it means quoting every path by hand.
  { name: 'typecheck (tsc --noEmit)', cmd: process.execPath,
    args: [path.join(REPO, 'Frontend', 'node_modules', 'typescript', 'bin', 'tsc'),
           '--noEmit'],
    cwd: path.join(REPO, 'Frontend') },
  // Responsive tiers (phone / tablet / desktop), pure part, plain node.
  { name: 'breakpoints.mjs', cmd: process.execPath, args: [path.join(__dirname, 'breakpoints.mjs')],
    cwd: path.join(REPO, 'Frontend') },
  { name: 'chart_responsive.mjs', cmd: process.execPath, args: [path.join(__dirname, 'chart_responsive.mjs')],
    cwd: path.join(REPO, 'Frontend') },
  { name: 'responsive_table.mjs', cmd: process.execPath, args: [path.join(__dirname, 'responsive_table.mjs')],
    cwd: path.join(REPO, 'Frontend') },
  // Voice mode's pure modules, in plain node (seconds, no app): the listening
  // session and the off phrases, the local resolver, follow-ups, the voice
  // detector, chained commands, which clicks run without asking and which
  // screens voice may open.
  ...['voice_session', 'voice_intent', 'voice_followup', 'voice_vad', 'voice_chain', 'voice_gate',
    'voice_screens'].map(name => ({
    name: `voice: ${name}.mjs`, cmd: process.execPath, args: [path.join(__dirname, `${name}.mjs`)],
    cwd: path.join(REPO, 'Frontend') })),
]

/** Then the browser. `all_screens` is first: if a screen cannot even render,
 *  the flow suites will fail in a way that says less about why. */
const BROWSER = [
  { name: 'all screens, both languages', cmd: process.execPath,
    args: [path.join(__dirname, 'all_screens.mjs')] },
  { name: 'smoke (layout and render regressions)', cmd: process.execPath,
    args: [path.join(__dirname, 'smoke.mjs')] },
  // Overflow, cut-off content, touch targets, text size, dialogs and navigation
  // at 360, 390, 768, 1024 and 1440. Fails on a new defect and on a stale
  // KNOWN_FAILURES entry, so the list of known failures can only shrink.
  { name: 'responsive: overflow, touch targets, text, dialogs (5 widths)', cmd: process.execPath,
    args: [path.join(__dirname, 'responsive.mjs')] },
  // The shell per device: phone bar, tablet rail and drawer, desktop sidebar, and the
  // visible search button that opens the command palette on every tier.
  { name: 'shell navigation per tier (rail, drawer, search)', cmd: process.execPath,
    args: [path.join(__dirname, 'shell_nav.mjs')] },
  { name: 'critical flows (login form, signup, CSV upload)', cmd: process.execPath,
    args: [path.join(__dirname, 'critical_flows.mjs')] },
  { name: 'clear stock / suppliers and undo, ERP order number (DB assertions)', cmd: process.execPath,
    args: [path.join(__dirname, 'data_cleanup.mjs')] },
  // The strict per-area suites (2026-11-09): each on its own throwaway company,
  // every action asserted on screen AND in the DB, viewer/analyst pairs. Each
  // was shown to go red under a deliberate break of the product code before it
  // was registered here. They need DATABASE_URL pointing at the app's database.
  { name: 'suppliers and inventory (DB assertions, viewer pairs)', cmd: process.execPath,
    args: [path.join(__dirname, 'suppliers_inventory.mjs')] },
  { name: 'people and access: users, roles, API keys, settings', cmd: process.execPath,
    args: [path.join(__dirname, 'people_access.mjs')] },
  { name: 'data sources: files, append, sales sync from a database', cmd: process.execPath,
    args: [path.join(__dirname, 'data_sources.mjs')] },
  // Minutes, not seconds: they train a real forecast. Last, so the quick suites
  // report first; skip with --no-slow when only the fast ones are wanted.
  ...(process.argv.includes('--no-slow') ? [] : [
    { name: 'purchase orders, approvals, supplier confirmation (small training)', cmd: process.execPath,
      args: [path.join(__dirname, 'purchase_orders.mjs')] },
    { name: 'schedules, scenarios, demand plan, accuracy (real training, ~35 min)', cmd: process.execPath,
      args: [path.join(__dirname, 'planning.mjs')] },
    { name: 'from zero to a purchase plan (real training, DB assertions)', cmd: process.execPath,
      args: [path.join(__dirname, 'from_zero.mjs')] },
    // Voice mode with a faked microphone and speaker: the listening session, navigation in
    // es/en, chained settings, confirmations against the DB, danger dialogs,
    // viewer, spoken answers, the daily AI ceiling (small training).
    { name: 'voice mode, end to end (fake microphone, DB assertions)', cmd: process.execPath,
      args: [path.join(__dirname, 'voice.mjs')] },
  ]),
]

function run({ name, cmd, args, cwd = REPO }) {
  return new Promise(resolve => {
    console.log(`\n${'─'.repeat(70)}\n▶ ${name}\n${'─'.repeat(70)}`)
    let child
    try {
      child = spawn(cmd, args, { cwd, stdio: 'inherit', shell: false })
    } catch (err) {
      // spawn can throw synchronously (EINVAL on Windows for a .cmd), which
      // the 'error' event never sees — one suite failing to start must not
      // take the whole report down with it.
      console.log(`  could not start: ${err.message}`)
      return resolve({ name, code: 1 })
    }
    child.on('error', err => {
      console.log(`  could not start: ${err.message}`)
      resolve({ name, code: 1 })
    })
    child.on('close', code => resolve({ name, code: code ?? 1 }))
  })
}

const results = []
for (const step of STATIC) results.push(await run(step))

// A failing static check does not stop the browser run: the point of this
// script is one report of everything, not the first thing that broke. Losing
// the other 200 answers to save two minutes is a bad trade when you are trying
// to decide whether the product is shippable.
if (!staticOnly) {
  for (const step of BROWSER) results.push(await run(step))
}

console.log(`\n${'═'.repeat(70)}`)
for (const r of results) {
  console.log(`${r.code === 0 ? 'PASS' : 'FAIL'}  ${r.name}`)
}
const failed = results.filter(r => r.code !== 0)
console.log(`${'═'.repeat(70)}`)
console.log(`${results.length - failed.length}/${results.length} suites passed` +
            `${staticOnly ? '  (static only — the browser suites did not run)' : ''}`)
process.exit(failed.length ? 1 : 0)
