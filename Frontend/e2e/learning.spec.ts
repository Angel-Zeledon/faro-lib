/**
 * The StockAI training site (/capacitacion), driven the way a person drives it:
 * lessons and practice tests, the certification exam, the public certificate,
 * erasing one's data.
 *
 * Needs a backend that does NOT email the sign-in code but appends
 * "<email> <code>" lines to LEARNING_CODES_FILE, and a database reachable as
 * LEARNING_DATABASE_URL (default: the scratch Postgres on :5548). The exam
 * never sends its answer key to the browser, so the tests read the right
 * positions from `learning_exams.questions` (`order.indexOf(0)`), the same
 * rule the server scores with.
 *
 * Every test uses its own throwaway candidate (@pytest.example.com) and
 * erases it afterwards. Like fixtures.ts in the main suite, a test fails when
 * the page threw or a request behind it answered 5xx.
 */
import { test as base, expect, type Page } from 'playwright/test'
import { execFileSync } from 'node:child_process'
import fs from 'node:fs'

const DB_URL = process.env.LEARNING_DATABASE_URL || 'postgresql://postgres:postgres@localhost:5548/forecasting'
const PSQL = process.env.PSQL || 'C:\\Program Files\\PostgreSQL\\18\\bin\\psql.exe'
const CODES_FILE = process.env.LEARNING_CODES_FILE
  || 'C:\\Users\\Jahir\\AppData\\Local\\Temp\\claude\\56f1193827c348da\\591efb16-f393-4f83-bfb8-e7b1f1c67eb0\\scratchpad\\codes.txt'
const BASE = process.env.LEARNING_BASE_URL || 'http://localhost:5000'
const EXAM = '/capacitacion/examen'
const SIZE = 30
const NOT_FOUND = 'No encontramos un certificado con ese código. Revisa que esté bien escrito.'

function sql(query: string): string {
  return execFileSync(PSQL, [DB_URL, '-t', '-A', '-q', '-c', query], {
    encoding: 'utf8', env: { ...process.env, PGCLIENTENCODING: 'UTF8' },
  }).trim()
}

const newEmail = () => `e2e-${Math.random().toString(36).slice(2, 10)}@pytest.example.com`
const examsOf = (email: string) =>
  `from learning_exams e join learning_candidates c on c.id = e.candidate_id where c.email = '${email}'`

/** The latest code the harness recorded for this address. */
async function codeFor(email: string): Promise<string> {
  const deadline = Date.now() + 15_000
  while (Date.now() < deadline) {
    if (fs.existsSync(CODES_FILE)) {
      const lines = fs.readFileSync(CODES_FILE, 'utf8').split(/\r?\n/).filter(l => l.startsWith(`${email} `))
      if (lines.length) return lines[lines.length - 1].split(/\s+/)[1]
    }
    await new Promise(r => setTimeout(r, 300))
  }
  throw new Error(`no sign-in code recorded for ${email} in ${CODES_FILE}`)
}

/** The right option position of each question of the candidate's latest exam. */
function answerKey(email: string): number[] {
  const raw = sql(`select e.questions::text ${examsOf(email)} order by e.started_at desc limit 1`)
  const items: { order: number[] }[] = JSON.parse(raw)
  return items.map(i => i.order.indexOf(0))
}

const test = base.extend<{ email: string; _guard: void }>({
  email: async ({}, use) => {
    const email = newEmail()
    await use(email)
    sql(`delete from learning_candidates where email = '${email}'`)
    sql(`delete from learning_codes where email = '${email}'`)
  },
  _guard: [async ({ page }, use) => {
    const problems: string[] = []
    page.on('pageerror', e => problems.push(`uncaught: ${e.message}`))
    page.on('response', r => { if (r.status() >= 500) problems.push(`${r.status()} ${r.request().method()} ${r.url()}`) })
    await use()
    expect(problems, 'the page threw or a request answered 5xx').toEqual([])
  }, { auto: true }],
})

async function requestCode(page: Page, email: string, name: string) {
  await page.goto(EXAM)
  await page.getByLabel('Tu nombre completo (así sale en el certificado)').fill(name)
  await page.getByLabel('Tu correo').fill(email)
  await page.getByRole('button', { name: 'Enviarme el código' }).click()
  await expect(page.getByText(`Te enviamos un código de 6 dígitos a ${email}`)).toBeVisible()
}

async function signIn(page: Page, email: string, name: string) {
  await requestCode(page, email, name)
  await page.getByLabel('Código de 6 dígitos').fill(await codeFor(email))
  await page.getByRole('button', { name: 'Continuar' }).click()
  await expect(page.getByRole('heading', { name: 'Antes de empezar' })).toBeVisible()
}

async function begin(page: Page) {
  await page.getByRole('button', { name: /Empezar el examen/ }).click()
  await expect(page.getByText(`Pregunta 1 de ${SIZE}`)).toBeVisible()
}

/** The page's own alerts (Next's route announcer is also role=alert, and is never the one meant). */
const alertOf = (page: Page) => page.locator('[role="alert"]:not(#__next-route-announcer__)')
const next = (page: Page) => page.getByRole('button', { name: /^Siguiente →/ })
// The answers of the question on screen (the question navigator's numbered buttons are buttons too).
const options = (page: Page) => page.locator('.qz-opts').getByRole('button')

/**
 * Walks the exam from question 1: picks `positions[i]` on question i (null
 * leaves it blank) and moves on, except after the last question of the exam.
 */
async function answer(page: Page, positions: (number | null)[]) {
  for (let i = 0; i < positions.length; i++) {
    await expect(page.getByText(`Pregunta ${i + 1} de ${SIZE}`)).toBeVisible()
    const pos = positions[i]
    if (pos !== null) await options(page).nth(pos).click()
    if (i < SIZE - 1) await next(page).click()
  }
}

test.describe('training site', () => {
  test('lessons: seven on the home, a lesson shows its points and guides, the practice test runs', async ({ page }) => {
    await page.goto('/capacitacion')
    await expect(page.getByRole('heading', { level: 1, name: 'Aprende a usar StockAI y certifícate.' })).toBeVisible()
    await expect(page.getByRole('button', { name: /^Lección \d/ })).toHaveCount(7)

    await page.getByRole('button', { name: /^Lección 1/ }).click()
    await expect(page.getByRole('heading', { level: 1, name: 'Primeros pasos: tus ventas' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Lo que tienes que saber' })).toBeVisible()
    await expect(page.getByText('El historial de ventas se sube en')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Para leer el detalle' })).toBeVisible()
    for (const label of ['Subir tus ventas', 'Mis ventas', 'Mi archivo fue rechazado']) {
      await expect(page.getByRole('link', { name: new RegExp(`^${label}`) })).toHaveAttribute('href', /\/docs\//)
    }

    await page.getByRole('button', { name: /Hacer el test de práctica/ }).click()
    const total = Number((await page.getByText(/Pregunta 1 de \d+/).innerText()).match(/de (\d+)/)![1])
    expect(total).toBeGreaterThan(1)

    // Question 1: pick, the verdict and explanation show, the answer is locked.
    await expect(page.getByText('Elige una respuesta.')).toBeVisible()
    await options(page).first().click()
    await expect(page.getByText(/¡Correcto!|No es esa\. La correcta está marcada con ✓\./)).toBeVisible()
    await expect(page.getByRole('link', { name: /Leer más en la ayuda/ })).toBeVisible()
    await expect(page.getByRole('button', { pressed: true })).toHaveCount(1)
    const picked = await page.getByRole('button', { pressed: true }).innerText()
    await options(page).first().click({ force: true })        // locked: ignored
    await expect(page.getByRole('button', { pressed: true })).toHaveCount(1)
    expect(await page.getByRole('button', { pressed: true }).innerText()).toBe(picked)

    // One question per step, always the first option, up to the score.
    for (let i = 1; i <= total; i++) {
      await expect(page.getByText(`Pregunta ${i} de ${total}`)).toBeVisible()
      if (i > 1) await options(page).first().click()
      await expect(page.getByText(/¡Correcto!|No es esa/)).toBeVisible()
      await page.getByRole('button', { name: i < total ? 'Siguiente pregunta →' : 'Ver mi resultado' }).click()
    }
    await expect(page.getByRole('heading', { name: 'Tu resultado' })).toBeVisible()
    await expect(page.getByText(new RegExp(`^\\d+ de ${total}$`))).toBeVisible()
    await page.getByRole('button', { name: 'Repetir el test' }).click()
    await expect(page.getByText(`Pregunta 1 de ${total}`)).toBeVisible()
    await expect(page.getByRole('button', { pressed: true })).toHaveCount(0)
  })

  test('exam: wrong code, right code, one blank, 29/30, certificate, public verification, already certified', async ({ page, browser, email }) => {
    const name = 'Ana Examinada'
    await requestCode(page, email, name)
    const code = await codeFor(email)
    expect(sql(`select count(*) from learning_codes where email = '${email}'`)).toBe('1')

    const wrong = code === '000000' ? '111111' : '000000'
    await page.getByLabel('Código de 6 dígitos').fill(wrong)
    await page.getByRole('button', { name: 'Continuar' }).click()
    await expect(alertOf(page)).toHaveText('El código no es correcto o ya venció. Pide uno nuevo.')
    expect(sql(`select count(*) ${examsOf(email)}`)).toBe('0')

    await page.getByLabel('Código de 6 dígitos').fill(code)
    await page.getByRole('button', { name: 'Continuar' }).click()
    await expect(page.getByRole('heading', { name: 'Antes de empezar' })).toBeVisible()
    await expect(page.getByText(name)).toBeVisible()
    await expect(page.getByText('Son 30 preguntas y tienes 60 minutos.')).toBeVisible()

    await begin(page)
    await expect(page.getByRole('timer')).toContainText('Tiempo restante: 59:')
    const key = answerKey(email)
    expect(key).toHaveLength(SIZE)
    const BLANK = 9
    await answer(page, key.map((k, i) => (i === BLANK ? null : k)))
    // answer() stops on the last question after answering it.
    await page.getByRole('button', { name: 'Entregar el examen' }).click()
    await expect(alertOf(page).filter({ hasText: 'Te queda 1 pregunta sin responder' })).toBeVisible()
    expect(sql(`select e.submitted_at is null ${examsOf(email)}`)).toBe('t')
    await page.getByRole('button', { name: 'Entregar igual' }).click()

    await expect(page.getByRole('heading', { name: '¡Aprobaste! Ya tienes tu certificado.' })).toBeVisible()
    await expect(page.getByText('29 / 30')).toBeVisible()
    await expect(page.getByText('29 de 30 respuestas correctas (hacían falta 24).')).toBeVisible()
    expect(sql(`select e.score || '/' || e.total || '/' || e.passed ${examsOf(email)}`)).toBe('29/30/true')

    await page.getByRole('link', { name: /Ver mi certificado/ }).click()
    await expect(page.getByText('Certificado válido')).toBeVisible()
    await expect(page.getByRole('article')).toContainText(name)
    await expect(page.getByRole('article')).toContainText('Resultado: 29 de 30')
    const certCode = sql(`select cert.id from learning_certificates cert join learning_candidates c on c.id = cert.candidate_id where c.email = '${email}'`)
    expect(certCode).toMatch(/^SAI-[A-Z0-9]{4}-[A-Z0-9]{4}$/)
    await expect(page.getByRole('article')).toContainText(`Código ${certCode}`)
    expect(new URL(page.url()).pathname).toBe(`/capacitacion/certificado/${certCode}`)

    // A stranger (no token, no storage) can check it from the URL alone.
    const stranger = await browser.newContext({ locale: 'es-CR' })
    try {
      const p = await stranger.newPage()
      await p.goto(`${BASE}/capacitacion/certificado/${certCode}`)
      await expect(p.getByText('Certificado válido')).toBeVisible()
      await expect(p.getByRole('article')).toContainText(name)
      await expect(p.getByRole('article')).toContainText(`Código ${certCode}`)
    } finally { await stranger.close() }

    // Back as the candidate: no way to start again, and the server refuses it.
    await page.goto(EXAM)
    await expect(page.getByText('Ya tienes tu certificado de usuario de StockAI.')).toBeVisible()
    await expect(page.getByRole('button', { name: /Empezar el examen/ })).toHaveCount(0)
    const token = await page.evaluate(() => window.localStorage.getItem('stockai.learningToken.v1'))
    const r = await page.request.post('/api/learning/certification/exams', {
      headers: { 'X-Learning-Token': token! }, data: { lang: 'es' },
    })
    expect(r.status()).toBe(409)
    expect(JSON.stringify(await r.json())).toContain('learning_already_certified')
    expect(sql(`select count(*) ${examsOf(email)}`)).toBe('1')
  })

  test('exam: submitting everything blank fails, shows topics and the retake date, then the attempt is used', async ({ page, email }) => {
    await signIn(page, email, 'Beto Fallido')
    await begin(page)
    await answer(page, Array(SIZE).fill(null))
    await page.getByRole('button', { name: 'Entregar el examen' }).click()
    await expect(alertOf(page).filter({ hasText: 'Te quedan 30 preguntas sin responder' })).toBeVisible()
    await page.getByRole('button', { name: 'Entregar igual' }).click()

    await expect(page.getByRole('heading', { name: 'Esta vez no alcanzó.' })).toBeVisible()
    await expect(page.getByText('0 / 30')).toBeVisible()
    await expect(page.getByText('0 de 30 respuestas correctas (hacían falta 24).')).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Por tema' })).toBeVisible()
    await expect(page.getByText('Primeros pasos: tus ventas')).toBeVisible()
    await expect(page.getByText(/^0\/\d+$/).first()).toBeVisible()
    await expect(page.getByText(/Puedes volver a intentarlo desde el /)).toBeVisible()
    await expect(page.getByRole('link', { name: /Ver mi certificado/ })).toHaveCount(0)
    expect(sql(`select e.score || '/' || e.passed ${examsOf(email)}`)).toBe('0/false')
    expect(sql(`select count(*) from learning_certificates cert join learning_candidates c on c.id = cert.candidate_id where c.email = '${email}'`)).toBe('0')

    await page.reload()
    await expect(page.getByRole('heading', { name: 'Ya usaste tu intento de hoy.' })).toBeVisible()
    await expect(page.getByText('Tu último resultado: 0 de 30.')).toBeVisible()
    await expect(page.getByText(/Puedes volver a intentarlo desde el /)).toBeVisible()
    await expect(page.getByRole('button', { name: /Empezar el examen|Seguir con el examen/ })).toHaveCount(0)
  })

  test('exam: reloading mid-exam resumes with the answers and a running clock', async ({ page, email }) => {
    await signIn(page, email, 'Carla Continua')
    await begin(page)
    const key = answerKey(email)
    await answer(page, key.slice(0, 3))          // answers questions 1-3, then moves on to 4
    await expect(page.getByText(`Pregunta 4 de ${SIZE}`)).toBeVisible()

    const seconds = async () => {
      const m = (await page.getByRole('timer').innerText()).match(/(\d+):(\d{2})/)!
      return Number(m[1]) * 60 + Number(m[2])
    }
    const before = await seconds()
    await page.waitForTimeout(3000)
    await page.reload()
    await expect(page.getByRole('heading', { name: 'Antes de empezar' })).toBeVisible()
    expect(sql(`select count(*) ${examsOf(email)}`)).toBe('1')
    await page.getByRole('button', { name: /Seguir con el examen/ }).click()

    await expect(page.getByText(`Pregunta 1 de ${SIZE}`)).toBeVisible()
    const after = await seconds()
    expect(after, 'the server clock kept running through the reload').toBeLessThan(before)
    for (let i = 0; i < 3; i++) {
      await expect(page.getByText(`Pregunta ${i + 1} de ${SIZE}`)).toBeVisible()
      await expect(page.getByRole('button', { pressed: true })).toHaveCount(1)
      await next(page).click()
    }
    await expect(page.getByText(`Pregunta 4 de ${SIZE}`)).toBeVisible()
    await expect(page.getByRole('button', { pressed: true })).toHaveCount(0)
  })

  test('erase my data: confirmation, done message, the certificate stops verifying', async ({ page, email }) => {
    await signIn(page, email, 'Dora Borrada')
    await begin(page)
    await answer(page, answerKey(email))
    await page.getByRole('button', { name: 'Entregar el examen' }).click()
    await expect(page.getByRole('heading', { name: '¡Aprobaste! Ya tienes tu certificado.' })).toBeVisible()
    await expect(page.getByText('30 / 30')).toBeVisible()
    await page.getByRole('link', { name: /Ver mi certificado/ }).click()
    await expect(page.getByText('Certificado válido')).toBeVisible()
    const certUrl = page.url()
    const certCode = certUrl.split('/').pop()!

    await page.goto(EXAM)
    await page.getByRole('button', { name: 'Borrar mis datos' }).click()
    await expect(page.getByText(/Esto borra tu correo, tus exámenes y tu certificado/)).toBeVisible()
    await page.getByRole('button', { name: 'Cancelar' }).click()
    expect(sql(`select count(*) from learning_candidates where email = '${email}'`)).toBe('1')
    await page.getByRole('button', { name: 'Borrar mis datos' }).click()
    await page.getByRole('button', { name: 'Sí, borrar todo' }).click()
    await expect(page.getByText('Listo: borramos tus datos.')).toBeVisible()

    expect(sql(`select count(*) from learning_candidates where email = '${email}'`)).toBe('0')
    expect(sql(`select count(*) from learning_certificates where id = '${certCode}'`)).toBe('0')
    expect(sql(`select count(*) from learning_codes where email = '${email}'`)).toBe('0')
    await page.goto(certUrl)
    await expect(alertOf(page)).toHaveText(NOT_FOUND)
  })

  test('an unknown certificate code says not found, from the URL and from the lookup form', async ({ page }) => {
    await page.goto('/capacitacion/certificado/SAI-ZZZZ-ZZZZ')
    await expect(alertOf(page)).toHaveText(NOT_FOUND)
    await expect(page.getByText('Certificado válido')).toHaveCount(0)

    await page.goto('/capacitacion/certificado')
    await expect(page.getByRole('heading', { name: 'Verificar un certificado' })).toBeVisible()
    await page.getByLabel('Código del certificado').fill('sai-nope-nope')
    await page.getByRole('button', { name: 'Verificar' }).click()
    await expect(page).toHaveURL(/\/capacitacion\/certificado\/SAI-NOPE-NOPE$/)
    await expect(alertOf(page)).toHaveText(NOT_FOUND)
  })
})
