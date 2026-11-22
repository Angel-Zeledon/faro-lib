/**
 * Minimal config for learning.spec.ts against servers that are already up
 * (frontend :5000, backend :8011). It starts nothing, unlike the main suite's
 * playwright.config.ts, so it can only be pointed at a scratch database.
 *
 *     cd Frontend && npx playwright test -c e2e/learning.playwright.config.ts
 */
import { defineConfig } from 'playwright/test'

export default defineConfig({
  testDir: '.',
  testMatch: 'learning.spec.ts',
  outputDir: '../e2e-results/learning-artifacts',
  timeout: 240_000,          // Next dev compiles each route on first visit
  expect: { timeout: 30_000 },
  retries: 0,
  forbidOnly: true,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.LEARNING_BASE_URL || 'http://localhost:5000',
    locale: 'es-CR',
    timezoneId: 'America/Costa_Rica',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
})
