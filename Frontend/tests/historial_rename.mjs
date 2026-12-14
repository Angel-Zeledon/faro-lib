// /historial rename on a phone and the tablet fit: a run's rename input lives in
// the detail sheet (never an invisible inline edit), and the tablet table does
// not overflow its container. Needs the app up with the demo tenant seeded.
//
//   SMOKE_BASE=http://localhost:5115 node Frontend/tests/historial_rename.mjs
import { chromium } from 'playwright'
import { createReporter, login, visit } from './lib/harness.mjs'

const { group, check, report } = createReporter()
const browser = await chromium.launch()
try {
  // ── Phone: Rename opens the sheet, cancel gives the card its actions back ──
  group('phone 390')
  {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } })
    const page = await ctx.newPage()
    await login(page)
    await visit(page, '/historial')
    const rename = page.getByRole('button', { name: 'Renombrar' }).first()
    check(await rename.isVisible(), 'the card shows a Rename action')
    await rename.click()
    const dialog = page.getByRole('dialog')
    await dialog.waitFor({ state: 'visible', timeout: 5000 }).catch(() => {})
    check(await dialog.isVisible(), 'Rename opens the detail sheet')
    const input = dialog.getByRole('textbox')
    check(await input.isVisible(), 'the rename input is visible in the sheet')
    check(await page.locator('.page-content tbody input, .page-content .mobile-list input[type=text]').count() === 0,
      'no second inline input behind the sheet')
    await dialog.getByRole('button', { name: 'Cancelar edición' }).click()
    await page.waitForTimeout(400)
    check(!(await dialog.isVisible().catch(() => false)) || (await dialog.getByRole('textbox').count()) === 0,
      'cancel leaves edit mode')
    await page.keyboard.press('Escape')
    await page.waitForTimeout(400)
    check(await page.getByRole('button', { name: 'Renombrar' }).first().isVisible(), 'the card actions are back')
    await ctx.close()
  }

  // ── Tablet 768: the table fits its container ──
  group('tablet 768')
  {
    const ctx = await browser.newContext({ viewport: { width: 768, height: 1024 } })
    const page = await ctx.newPage()
    await login(page)
    await visit(page, '/historial')
    const m = await page.evaluate(() => {
      const el = document.querySelector('[data-scroll-x] .scroll-x-scroller')
      return el ? { sw: el.scrollWidth, cw: el.clientWidth } : null
    })
    check(m && m.sw <= m.cw + 1, 'no horizontal overflow', m ? `scrollWidth ${m.sw} / clientWidth ${m.cw}` : 'no scroller')
    check(await page.locator('.scroll-x-hint').count() === 0, 'no swipe hint when nothing overflows')
    await ctx.close()
  }
} finally {
  await browser.close()
}
process.exit(report())
