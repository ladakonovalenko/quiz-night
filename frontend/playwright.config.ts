import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests: real browsers against a running backend (Django) and the Vite dev server.
 *
 *   E2E_API  backend URL   (default http://localhost:8000)
 *   E2E_WEB  frontend URL  (default http://localhost:5173; started here if not running)
 *
 * The backend must be started separately (see docs/prs/08-e2e-load.md and the CI workflow).
 */
const WEB = process.env.E2E_WEB ?? 'http://localhost:5173'

export default defineConfig({
  testDir: './e2e',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: false, // one backend, games are independent, but timing tests like a quiet machine
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: WEB,
    // Kept only when a test fails: what CI uploads as artifacts.
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'npm run dev -- --port 5173 --strictPort',
    url: WEB,
    reuseExistingServer: true,
    timeout: 60_000,
  },
})
