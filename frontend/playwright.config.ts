import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests: real browsers against a running backend (Django) and the Vite dev server.
 *
 *   E2E_API  backend URL   (default http://localhost:8000)
 *   E2E_WEB      frontend URL  (default http://localhost:5173; started here if not running)
 *   E2E_PREVIEW  the production build (default http://localhost:4173; built and served by
 *                `vite preview` here): the PWA test needs the real service worker
 *
 *   ALLURE=1     also write Allure results to allure-results/ (always on in CI)
 *
 * The backend must be started separately (see docs/prs/08-e2e-load.md and the CI workflow).
 */
const WEB = process.env.E2E_WEB ?? 'http://localhost:5173'
const PREVIEW = process.env.E2E_PREVIEW ?? 'http://localhost:4173'

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: false, // one backend, games are independent, but timing tests like a quiet machine
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  forbidOnly: !!process.env.CI,
  // Allure (CI, or ALLURE=1 locally): steps from the Page Objects, screenshots and
  // attachments; `npx allure generate allure-results` makes the HTML report.
  reporter: [
    ['list'],
    ...(process.env.CI ? ([['html', { open: 'never' }]] as const) : []),
    ...(process.env.CI || process.env.ALLURE
      ? ([['allure-playwright', { resultsDir: 'allure-results', environmentInfo: { app: 'Quiz Night', zone: 'e2e' } }]] as const)
      : []),
  ],
  use: {
    baseURL: WEB,
    // Kept only when a test fails: what CI uploads as artifacts.
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: 'npm run dev -- --port 5173 --strictPort',
      url: WEB,
      reuseExistingServer: true,
      timeout: 60_000,
    },
    {
      // The production build, for the service worker (vite preview proxies /api like dev).
      command: 'npm run build && npx vite preview --port 4173 --strictPort',
      url: PREVIEW,
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
})
