import { expect, test } from '@playwright/test'

import { API, answer, hostContext, joinTeam, openHost, phoneContext, setUpGame } from './support'

test('a phone that loses the network and reloads keeps its team and its answer', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Longest river in Ukraine?', correct_answer: 'Dnipro', answer_time_sec: 60 }])
  const host = await openHost(await hostContext(browser), setup)
  const phoneCtx = await phoneContext(browser)
  const phone = await joinTeam(phoneCtx, setup.code, 'Owls')

  await host.getByRole('button', { name: /Start game/ }).click()
  await expect(phone.getByLabel('Your answer')).toBeVisible()

  // Offline: the answer waits in the queue and goes out when the network is back.
  await phoneCtx.setOffline(true)
  await expect(phone.getByText('No connection. Reconnecting…')).toBeVisible()
  await phone.getByLabel('Your answer').fill('Dnipro')
  await phone.getByRole('button', { name: 'Send' }).click()
  await expect(phone.getByText(/is queued and will be sent/)).toBeVisible()
  await phoneCtx.setOffline(false)
  await expect(phone.getByText('Answer received ✓')).toBeVisible({ timeout: 20_000 })
  await expect(host.getByText('1 of 1 answered')).toBeVisible()

  // A reload (or a closed browser) restores the same team from its stored token:
  // the snapshot after reconnecting still has the answer.
  await phone.reload()
  await expect(phone.getByText('Answer received ✓')).toBeVisible()
  await expect(host.getByText('1 of 1 answered')).toBeVisible()
  const teams = await fetch(`${API}/games/${setup.gameId}/teams`, {
    headers: { Authorization: `Bearer ${setup.hostToken}` },
  }).then((r) => r.json() as Promise<{ name: string }[]>)
  expect(teams.map((team) => team.name)).toEqual(['Owls']) // the same team, not a second one
})

test('a late answer is refused by the server, not only hidden by the page', async ({ browser }) => {
  const setup = await setUpGame([{ text: 'Capital of Ukraine?', correct_answer: 'Kyiv', answer_time_sec: 5 }])
  const host = await openHost(await hostContext(browser), setup)
  const phone = await joinTeam(await phoneContext(browser), setup.code, 'Beavers')

  await host.getByRole('button', { name: /Start game/ }).click()
  await answer(phone, 'Lviv')
  // The server's timer closes the question; the phone shows it and hides the form.
  await expect(phone.getByText("Time's up!")).toBeVisible({ timeout: 15_000 })
  await expect(phone.getByLabel('Your answer')).toHaveCount(0)

  // A script with the team's own token tries anyway, straight over the WebSocket.
  const reply = await phone.evaluate(
    async ({ api, code }: { api: string; code: string }) => {
      const session = JSON.parse(localStorage.getItem(`quiz-night:team:${code}`) ?? 'null') as { token: string }
      const url = `${api.replace(/^http/, 'ws')}/ws/games/${code}?team_token=${encodeURIComponent(session.token)}`
      const ws = new WebSocket(url)
      return await new Promise<string>((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('no reply')), 10_000)
        ws.onmessage = (event: MessageEvent<string>) => {
          const message = JSON.parse(event.data) as {
            type: string
            payload: { reason?: string; code?: string; question?: { id: number } | null }
          }
          if (message.type === 'snapshot') {
            const questionId = message.payload.question?.id
            ws.send(JSON.stringify({ type: 'submit_answer', payload: { question_id: questionId, text: 'Kyiv' } }))
          } else if (message.type === 'answer_rejected' || message.type === 'error') {
            clearTimeout(timer)
            ws.close()
            resolve(message.payload.reason ?? message.payload.code ?? '')
          }
        }
      })
    },
    { api: API, code: setup.code },
  )
  expect(reply).toBe('question_closed') // the server's timer already closed it

  // And the stored answer is still the one sent in time.
  await host.getByRole('button', { name: 'Review answers' }).click()
  await expect(host.getByRole('button', { name: 'Accept: “Lviv”', exact: true })).toBeVisible()
  await expect(host.getByRole('button', { name: 'Accept: “Kyiv”', exact: true })).toHaveCount(0)
})
