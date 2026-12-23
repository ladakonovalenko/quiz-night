import { expect, test } from '@playwright/test'

import {
  answer,
  hostContext,
  joinTeam,
  judge,
  openHost,
  openScreen,
  phoneContext,
  recordFrames,
  screenContext,
  setUpGame,
} from './support'

const CORRECT = 'Shevchenko'

test('host, three phones and the room screen play a game to the final', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Who wrote “Kobzar”?', correct_answer: CORRECT, answer_time_sec: 60 }])
  const host = await openHost(await hostContext(browser), setup)
  const screenPage = await (await screenContext(browser)).newPage()
  const screenFrames = recordFrames(screenPage)
  await screenPage.goto(`/screen/${setup.code}#t=${encodeURIComponent(setup.screenToken)}&f=projector`)

  const names = ['Owls', 'Beavers', 'Lanterns']
  const phones = []
  const phoneFrames: string[][] = []
  for (const name of names) {
    const ctx = await phoneContext(browser)
    const page = await ctx.newPage()
    phoneFrames.push(recordFrames(page))
    await page.goto(`/play/${setup.code}`)
    await page.getByLabel('Team name').fill(name)
    await page.getByRole('button', { name: 'Join' }).click()
    await expect(page.getByText("You're in! Waiting for the start…")).toBeVisible()
    phones.push(page)
  }
  const [owls, beavers, lanterns] = phones as [(typeof phones)[0], (typeof phones)[0], (typeof phones)[0]]

  // The lobby on the host and the room screen lists every team.
  for (const name of names) {
    await expect(host.getByText(name).first()).toBeVisible()
    await expect(screenPage.getByText(name).first()).toBeVisible()
  }

  await host.getByRole('button', { name: /Start game/ }).click()
  await expect(owls.getByLabel('Your answer')).toBeVisible()
  // Only the host sees the correct answer while the question is open.
  await expect(host.getByText('Correct answer (only you see it)')).toBeVisible()
  await expect(host.getByText(CORRECT, { exact: true })).toBeVisible()

  await answer(owls, CORRECT)
  await answer(beavers, 'shevchenko')
  await answer(lanterns, 'Franko')
  await expect(host.getByText('3 of 3 answered')).toBeVisible()

  await host.getByRole('button', { name: 'Close question' }).click()
  await host.getByRole('button', { name: 'Review answers' }).click()

  // Server truth: until the reveal, the correct answer never reached the room screen or a
  // team that answered something else, not even inside a WebSocket message.
  expect(screenFrames.length).toBeGreaterThan(0)
  expect(screenFrames.join('\n')).not.toContain(CORRECT)
  expect(phoneFrames[2]?.join('\n')).not.toContain(CORRECT)
  await expect(screenPage.getByText(CORRECT)).toHaveCount(0)
  await expect(lanterns.getByText(CORRECT)).toHaveCount(0)

  // "shevchenko" is grouped with "Shevchenko": one decision for both teams.
  await judge(host, [CORRECT], ['Franko'])
  await host.getByRole('button', { name: 'Show answer' }).click()

  await expect(screenPage.getByText(CORRECT, { exact: true })).toBeVisible()
  await expect(owls.getByText('Correct!')).toBeVisible()
  await expect(beavers.getByText('Correct!')).toBeVisible()
  await expect(lanterns.getByText('Not this time')).toBeVisible()

  await host.getByRole('button', { name: 'Show scoreboard' }).click()
  await host.getByRole('button', { name: 'To the final →' }).click()

  await expect(owls.getByText('You are 1st · 1 pts')).toBeVisible()
  await expect(beavers.getByText('You are 1st · 1 pts')).toBeVisible() // a shared first place
  await expect(lanterns.getByText('You are 3rd · 0 pts')).toBeVisible()
  for (const phone of phones) await expect(phone.getByText('Thanks for playing!')).toBeVisible()
  await expect(screenPage.getByText('Winners')).toBeVisible()

  // The results table (built by the Celery task, or on demand) downloads for the host.
  const download = host.waitForEvent('download')
  await host.getByRole('button', { name: 'Download results (CSV)' }).click()
  expect((await download).suggestedFilename()).toBe(`quiz-night-${setup.code}.csv`)
})

test('a host signs in through the form and opens the game', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Capital of Ukraine?', correct_answer: 'Kyiv' }])
  const page = await (await hostContext(browser)).newPage()
  await page.goto('/host/login')
  await page.getByLabel('Email').fill(setup.hostEmail)
  await page.getByLabel('Password').fill(setup.hostPassword)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText(setup.code)).toBeVisible()
})

test('the room screen opens with its token only', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Capital of Ukraine?', correct_answer: 'Kyiv' }])
  const ctx = await screenContext(browser)
  await openScreen(ctx, setup)
  const stranger = await ctx.newPage()
  await stranger.goto(`/screen/${setup.code}`)
  await expect(stranger.getByText('Open the screen link the host shows you.')).toBeVisible()
  await joinTeam(await phoneContext(browser), setup.code, 'Late owls') // the lobby still works
})
