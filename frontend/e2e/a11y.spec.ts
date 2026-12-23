import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

import { answer, hostContext, joinTeam, judge, openHost, phoneContext, screenContext, setUpGame, signInContext } from './support'

/** WCAG 2.x A and AA rules of axe-core; any violation fails with its rule id and targets. */
async function violations(page: Page): Promise<string[]> {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  return result.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)
}

/**
 * Every page of the app and every phase of a game, in each zone: axe finds 0 violations.
 * The list of checked states is asserted too, so a step that silently stops running is noticed.
 */
test('every page and game phase has no WCAG A/AA violations found by axe', async ({ browser }) => {
  test.setTimeout(120_000)
  const found: Record<string, string[]> = {}
  const checked: string[] = []
  const check = async (name: string, page: Page) => {
    checked.push(name)
    const v = await violations(page)
    if (v.length) found[name] = v
  }
  const setup = await setUpGame([{ text: 'Capital of Ukraine?', correct_answer: 'Kyiv', answer_time_sec: 60 }])

  // Pages for everyone.
  const visitorCtx = await hostContext(browser)
  const visitor = await visitorCtx.newPage()
  await visitor.goto('/')
  await check('start', visitor)
  await visitor.goto('/no-such-page')
  await check('not-found', visitor)
  await visitor.goto('/host/register')
  await check('register', visitor)
  await visitor.goto('/host/login')
  await check('login', visitor)
  // The form with a server error on it (wrong password).
  await visitor.getByLabel('Email').fill(setup.hostEmail)
  await visitor.getByLabel('Password').fill('wrong-password-123')
  await visitor.getByRole('button', { name: 'Sign in' }).click()
  await expect(visitor.getByRole('alert')).toBeVisible()
  await check('login-error', visitor)
  // The "no connection" banner.
  await visitorCtx.setOffline(true)
  await expect(visitor.getByRole('status').filter({ hasText: /connection/i })).toBeVisible()
  await check('offline-banner', visitor)
  await visitorCtx.setOffline(false)

  // The host's own pages.
  const hostCtx = await hostContext(browser)
  await signInContext(hostCtx, setup.hostCookies)
  const pages = await hostCtx.newPage()
  await pages.goto('/host')
  await expect(pages.getByText(setup.code)).toBeVisible()
  await check('host-home', pages)
  await pages.goto(`/host/quizzes/${setup.quizId}`)
  await expect(pages.getByText('Capital of Ukraine?')).toBeVisible()
  await check('quiz-editor', pages)

  // A game from the lobby to the final, in all three zones.
  const phoneCtx = await phoneContext(browser)
  const join = await phoneCtx.newPage()
  await join.goto(`/play/${setup.code}`)
  await expect(join.getByLabel('Team name')).toBeVisible()
  await check('join', join)

  const phone = await joinTeam(phoneCtx, setup.code, 'Owls')
  await check('phone-lobby', phone)
  const host = await openHost(await hostContext(browser), setup)
  await check('host-lobby', host)

  const screen = await (await screenContext(browser)).newPage()
  await screen.goto(`/screen/${setup.code}#t=${encodeURIComponent(setup.screenToken)}&f=projector`)
  await expect(screen.getByText('Owls').first()).toBeVisible()
  await check('screen-lobby', screen)

  await host.getByRole('button', { name: /Start game/ }).click()
  await expect(phone.getByLabel('Your answer')).toBeVisible()
  await check('phone-question', phone)
  await check('host-question', host)
  await check('screen-question', screen)

  await answer(phone, 'Kyiv')
  await check('phone-answered', phone)
  await host.getByRole('button', { name: 'Close question' }).click()
  await host.getByRole('button', { name: 'Review answers' }).click()
  await check('host-review', host)
  await check('screen-review', screen)

  await judge(host, ['Kyiv'], [])
  await host.getByRole('button', { name: 'Show answer' }).click()
  await expect(phone.getByText('Correct!')).toBeVisible()
  await check('phone-revealed', phone)
  await check('host-revealed', host)
  await check('screen-revealed', screen)

  await host.getByRole('button', { name: 'Show scoreboard' }).click()
  await check('screen-scoreboard', screen)
  await host.getByRole('button', { name: 'To the final →' }).click()
  await expect(phone.getByText('Thanks for playing!')).toBeVisible()
  await expect(screen.getByText('Winners')).toBeVisible()
  await check('phone-final', phone)
  await check('host-final', host)
  await check('screen-final', screen)

  expect(found).toEqual({})
  expect(checked).toHaveLength(25)
})
