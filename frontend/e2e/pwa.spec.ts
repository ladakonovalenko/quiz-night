/**
 * PWA in a real browser, on the production build: the service worker keeps the app shell,
 * so the app opens without a network and says so; the API is never answered from a cache.
 */
import { expect, test } from '@playwright/test'

const PREVIEW = process.env.E2E_PREVIEW ?? 'http://localhost:4173'

test('the app is installable and opens offline, but the API is never cached', async ({ browser }) => {
  const ctx = await browser.newContext({ baseURL: PREVIEW })
  await ctx.addInitScript(() => localStorage.setItem('quiz-night:lang', JSON.stringify('en')))
  const page = await ctx.newPage()
  await page.goto('/')
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready
  })
  await page.reload() // the worker controls the page from now on
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true)

  await ctx.setOffline(true)
  await page.reload()
  await expect(page.getByText(/No connection. The app works again/)).toBeVisible()
  await page.goto('/host/login') // any route of the app opens from the cached shell
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()

  const api = await page.evaluate(() =>
    fetch('/api/health').then(
      (r) => `answered ${r.status}`,
      () => 'network error',
    ),
  )
  expect(api).toBe('network error') // live data only: nothing from a cache

  // Chrome's own install check (manifest, icons, service worker, start URL). Last: an open
  // CDP session interferes with the offline emulation above.
  await ctx.setOffline(false)
  await page.goto('/')
  const cdp = await ctx.newCDPSession(page)
  const { installabilityErrors } = await cdp.send('Page.getInstallabilityErrors')
  expect(installabilityErrors).toEqual([])
  await ctx.close()
})
