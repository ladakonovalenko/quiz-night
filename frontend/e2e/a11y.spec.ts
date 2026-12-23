import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

import { hostContext, joinTeam, openHost, phoneContext, screenContext, setUpGame } from './support'

/** WCAG 2.x A and AA rules of axe-core; any violation fails with its rule id and targets. */
async function violations(page: Page): Promise<string[]> {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  return result.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)
}

test('the three zones have no WCAG A/AA violations found by axe', async ({ browser }) => {
  const found: Record<string, string[]> = {}
  const check = async (name: string, page: Page) => {
    const v = await violations(page)
    if (v.length) found[name] = v
  }
  const setup = await setUpGame([{ text: 'Capital of Ukraine?', correct_answer: 'Kyiv', answer_time_sec: 60 }])

  const start = await (await hostContext(browser)).newPage()
  await start.goto('/')
  await check('start', start)
  await start.goto('/host/login')
  await check('login', start)

  const phoneCtx = await phoneContext(browser)
  const join = await phoneCtx.newPage()
  await join.goto(`/play/${setup.code}`)
  await expect(join.getByLabel('Team name')).toBeVisible()
  await check('join', join)

  const phone = await joinTeam(phoneCtx, setup.code, 'Owls')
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
  expect(found).toEqual({})
})
