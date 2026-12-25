import { expect, test } from '@playwright/test'

import { HostGamePage, LoginPage, ScreenPage, TeamPhonePage } from './pages'
import { hostContext, phoneContext, recordFrames, screenContext, setUpGame } from './support'

const CORRECT = 'Shevchenko'

test('host, three phones and the room screen play a game to the final', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Who wrote “Kobzar”?', correct_answer: CORRECT, answer_time_sec: 60 }])
  const host = await HostGamePage.open(await hostContext(browser), setup)
  const screen = await ScreenPage.create(await screenContext(browser))
  const screenFrames = recordFrames(screen.page)
  await screen.open(setup, { wait: false })

  const names = ['Owls', 'Beavers', 'Lanterns']
  const phones: TeamPhonePage[] = []
  const phoneFrames: string[][] = []
  for (const name of names) {
    const phone = await TeamPhonePage.create(await phoneContext(browser))
    phoneFrames.push(recordFrames(phone.page))
    phones.push(await phone.join(setup.code, name))
  }
  const [owls, beavers, lanterns] = phones as [TeamPhonePage, TeamPhonePage, TeamPhonePage]

  // The lobby on the host and the room screen lists every team.
  for (const name of names) {
    await host.expectTeam(name)
    await screen.expectText(name)
  }

  await host.start()
  await owls.expectQuestion()
  // Only the host sees the correct answer while the question is open.
  await expect(host.correctAnswerHint).toBeVisible()
  await expect(host.page.getByText(CORRECT, { exact: true })).toBeVisible()

  await owls.answer(CORRECT)
  await beavers.answer('shevchenko')
  await lanterns.answer('Franko')
  await host.expectAnswered(3, 3)
  await host.closeAndReview()

  // Server truth: until the reveal, the correct answer never reached the room screen or a
  // team that answered something else, not even inside a WebSocket message.
  await test.step('The correct answer is not sent before the reveal', async () => {
    expect(screenFrames.length).toBeGreaterThan(0)
    expect(screenFrames.join('\n')).not.toContain(CORRECT)
    expect(phoneFrames[2]?.join('\n')).not.toContain(CORRECT)
    await expect(screen.page.getByText(CORRECT)).toHaveCount(0)
    await expect(lanterns.page.getByText(CORRECT)).toHaveCount(0)
    await test.info().attach('room-screen-frames.json', {
      body: JSON.stringify(screenFrames.map((frame) => JSON.parse(frame) as unknown), null, 2),
      contentType: 'application/json',
    })
  })

  // "shevchenko" is grouped with "Shevchenko": one decision for both teams.
  await host.judge([CORRECT], ['Franko'])
  await host.reveal()

  await screen.expectText(CORRECT, true)
  await expect(owls.correct).toBeVisible()
  await expect(beavers.correct).toBeVisible()
  await expect(lanterns.wrong).toBeVisible()

  await host.finish()
  await owls.expectPlace('You are 1st · 1 pts')
  await beavers.expectPlace('You are 1st · 1 pts') // a shared first place
  await lanterns.expectPlace('You are 3rd · 0 pts')
  for (const phone of phones) await expect(phone.thanks).toBeVisible()
  await expect(screen.winners).toBeVisible()
  await screen.attachScreenshot('room screen: winners')

  // The results table (built by the Celery task, or on demand) downloads for the host.
  expect(await host.downloadCsv()).toBe(`quiz-night-${setup.code}.csv`)
})

test('a host signs in through the form and opens the game', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Capital of Ukraine?', correct_answer: 'Kyiv' }])
  const login = await new LoginPage(await (await hostContext(browser)).newPage()).open()
  await login.signIn(setup.hostEmail, setup.hostPassword)
  await expect(login.page.getByText(setup.code)).toBeVisible()
})

test('the room screen opens with its token only', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Capital of Ukraine?', correct_answer: 'Kyiv' }])
  const ctx = await screenContext(browser)
  await (await ScreenPage.create(ctx)).open(setup)
  const stranger = await (await ScreenPage.create(ctx)).openWithoutToken(setup.code)
  await expect(stranger.noToken).toBeVisible()
  await (await TeamPhonePage.create(await phoneContext(browser))).join(setup.code, 'Late owls') // the lobby still works
})
