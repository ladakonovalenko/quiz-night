import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

import { HostGamePage, HostHomePage, LoginPage, ScreenPage, TeamPhonePage } from './pages'
import { hostContext, phoneContext, screenContext, setUpGame, signInContext } from './support'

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
  const login = await new LoginPage(visitor).open()
  await check('login', visitor)
  // The form with a server error on it (wrong password).
  await login.signIn(setup.hostEmail, 'wrong-password-123')
  await expect(login.error).toBeVisible()
  await check('login-error', visitor)
  // The "no connection" banner.
  await visitorCtx.setOffline(true)
  await expect(visitor.getByRole('status').filter({ hasText: /connection/i })).toBeVisible()
  await check('offline-banner', visitor)
  await visitorCtx.setOffline(false)

  // The host's own pages.
  const hostCtx = await hostContext(browser)
  await signInContext(hostCtx, setup.hostCookies)
  const home = await new HostHomePage(await hostCtx.newPage()).open()
  await home.expectGame(setup.code)
  const pages = home.page
  await check('host-home', pages)
  await pages.goto(`/host/quizzes/${setup.quizId}`)
  await expect(pages.getByText('Capital of Ukraine?')).toBeVisible()
  await check('quiz-editor', pages)

  // A game from the lobby to the final, in all three zones.
  const phoneCtx = await phoneContext(browser)
  const join = await (await TeamPhonePage.create(phoneCtx)).openJoin(setup.code)
  await check('join', join.page)

  const team = await (await TeamPhonePage.create(phoneCtx)).join(setup.code, 'Owls')
  const phone = team.page
  await check('phone-lobby', phone)
  const hostPage = await HostGamePage.open(await hostContext(browser), setup)
  const host = hostPage.page
  await check('host-lobby', host)

  const room = await (await ScreenPage.create(await screenContext(browser))).open(setup, { wait: false })
  const screen = room.page
  await room.expectText('Owls')
  await check('screen-lobby', screen)

  await hostPage.start()
  await team.expectQuestion()
  await check('phone-question', phone)
  await check('host-question', host)
  await check('screen-question', screen)

  await team.answer('Kyiv')
  await check('phone-answered', phone)
  await hostPage.closeAndReview()
  await check('host-review', host)
  await check('screen-review', screen)

  await hostPage.judge(['Kyiv'], [])
  await hostPage.reveal()
  await expect(team.correct).toBeVisible()
  await check('phone-revealed', phone)
  await check('host-revealed', host)
  await check('screen-revealed', screen)

  await hostPage.showScoreboard.click()
  await check('screen-scoreboard', screen)
  await hostPage.toFinal.click()
  await expect(team.thanks).toBeVisible()
  await expect(room.winners).toBeVisible()
  await check('phone-final', phone)
  await check('host-final', host)
  await check('screen-final', screen)

  expect(found).toEqual({})
  expect(checked).toHaveLength(25)
})
