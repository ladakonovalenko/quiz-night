/**
 * S-07 + S-08 in a real browser: the host's tokens are httpOnly cookies, an expired access
 * cookie is refreshed silently, logout revokes the session, and the host's game socket
 * opens with a one-time ticket instead of a token in the URL.
 */
import { expect, test } from '@playwright/test'

import { hostContext, joinTeam, openHost, phoneContext, setUpGame, signUp, WEB } from './support'

test('sign-in puts no token where page scripts can read it', async ({ browser }) => {
  const unique = `${Date.now()}-${Math.floor(Math.random() * 1e6)}`
  const email = `auth-${unique}@example.com`
  const password = `night-quiz-lviv-${Math.random().toString(36).slice(2, 10)}`
  await signUp(email, password)
  const ctx = await hostContext(browser)
  const page = await ctx.newPage()

  await page.goto('/host/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()

  const cookies = Object.fromEntries((await ctx.cookies()).map((c) => [c.name, c]))
  expect(cookies.qn_access?.httpOnly).toBe(true)
  expect(cookies.qn_refresh?.httpOnly).toBe(true)
  expect(cookies.qn_refresh?.path).toBe('/api/auth/')
  const visible = await page.evaluate(() => ({ cookie: document.cookie, stored: JSON.stringify(localStorage) }))
  expect(visible.cookie).not.toContain('qn_access')
  expect(visible.cookie).not.toContain('qn_refresh')
  expect(visible.stored).not.toContain('eyJ') // no JWT in localStorage
  await ctx.close()
})

test('an expired access cookie is refreshed without the host noticing', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Q?', correct_answer: 'A' }])
  const ctx = await hostContext(browser)
  await openHost(ctx, setup)
  const before = (await ctx.cookies()).find((c) => c.name === 'qn_refresh')?.value

  // The browser drops the 15-minute access cookie (as it would after it expires).
  await ctx.clearCookies({ name: 'qn_access' })
  const page = await ctx.newPage()
  await page.goto('/host')
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()

  const after = Object.fromEntries((await ctx.cookies()).map((c) => [c.name, c.value]))
  expect(after.qn_access).toBeTruthy()
  expect(after.qn_refresh).not.toBe(before) // rotated
  await ctx.close()
})

test('the host socket works with a ticket and the URL carries no token', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Q?', correct_answer: 'A' }])
  const ctx = await hostContext(browser)
  const sockets: string[] = []
  ctx.on('page', (p) => p.on('websocket', (ws) => sockets.push(ws.url())))
  const host = await openHost(ctx, setup)

  const phones = await phoneContext(browser)
  await joinTeam(phones, setup.code, 'Тікети')
  await expect(host.getByText('Тікети')).toBeVisible() // a live event over the host socket

  const games = sockets.filter((url) => url.includes('/ws/games/')) // not Vite's own HMR socket
  const hostSocket = games.find((url) => url.includes('ticket='))
  expect(hostSocket).toBeTruthy()
  expect(hostSocket).not.toContain(setup.hostToken)
  expect(games.join(' ')).not.toContain('?token=')
  await ctx.close()
  await phones.close()
})

test('logout clears the session and the old refresh cookie stops working', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Q?', correct_answer: 'A' }])
  const ctx = await hostContext(browser)
  const page = await openHost(ctx, setup)
  const refresh = (await ctx.cookies()).find((c) => c.name === 'qn_refresh')?.value ?? ''
  const csrf = (await ctx.cookies()).find((c) => c.name === 'qn_csrf')?.value ?? ''

  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.goto('/host')
  await expect(page).toHaveURL(/\/host\/login/)
  expect((await ctx.cookies()).map((c) => c.name)).not.toContain('qn_access')

  const replay = await fetch(`${WEB}/api/auth/refresh`, {
    method: 'POST',
    headers: { Cookie: `qn_refresh=${refresh}; qn_csrf=${csrf}`, 'X-CSRF-Token': csrf },
  })
  expect(replay.status).toBe(401) // revoked on the server, not just forgotten by the browser
  await ctx.close()
})
