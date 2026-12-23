// @vitest-environment jsdom
// Joining from the phone: the QR code opens /play/<code>, the team types a name.
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { errorText, t } from '../../i18n/uk'
import { teamSessions } from '../../lib/storage'
import { PlayJoinPage } from './PlayJoinPage'

const fetchMock = vi.fn<typeof fetch>()

/** The n-th fetch call as { url, init }; fails clearly if there was none. */
function fetchCall(n = 0): { url: unknown; init: RequestInit | undefined } {
  const call = fetchMock.mock.calls[n]
  if (!call) throw new Error(`fetch call #${n} was not made`)
  return { url: call[0], init: call[1] }
}
const CODE = 'K7MP4Q'

function renderAt(path: string) {
  const router = createMemoryRouter(
    [
      { path: '/play/:code', element: <PlayJoinPage /> },
      { path: '/play/:code/game', element: <p>game page</p> },
    ],
    { initialEntries: [path] },
  )
  render(<RouterProvider router={router} />)
  return router
}

const joinButton = () => screen.getByRole('button', { name: t.play.join })

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  localStorage.clear()
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('PlayJoinPage', () => {
  it('takes the code from the QR link, saves the team and opens the game', async () => {
    const user = userEvent.setup()
    fetchMock.mockResolvedValueOnce(
      Response.json(
        { team_id: 101, game_id: 7, name: 'Котики', team_token: 'secret', game_code: CODE },
        { status: 201 },
      ),
    )
    const router = renderAt(`/play/${CODE.toLowerCase()}`) // typed in lower case: still fine

    expect(screen.getByLabelText(t.play.codeLabel)).toHaveProperty('value', CODE)
    expect(joinButton()).toHaveProperty('disabled', true) // no name yet

    await user.type(screen.getByLabelText(t.play.nameLabel), 'Котики')
    await user.click(joinButton())

    const { url, init } = fetchCall()
    expect(String(url)).toMatch(new RegExp(`/join/${CODE}$`))
    expect(init?.body).toBe('{"name":"Котики"}')
    expect(await screen.findByText('game page')).toBeTruthy()
    expect(router.state.location.pathname).toBe(`/play/${CODE}/game`)
    expect(teamSessions.get(CODE)).toEqual({ token: 'secret', teamId: 101, name: 'Котики' })
  })

  it('shows the server error in Ukrainian and stays on the page', async () => {
    const user = userEvent.setup()
    fetchMock.mockResolvedValueOnce(
      Response.json(
        { error: { code: 'team_name_taken', message: 'Team name is taken' } },
        { status: 409 },
      ),
    )
    renderAt(`/play/${CODE}`)

    await user.type(screen.getByLabelText(t.play.nameLabel), 'Котики')
    await user.click(joinButton())

    expect(await screen.findByText(errorText('team_name_taken'))).toBeTruthy()
    expect(teamSessions.get(CODE)).toBeNull()
    expect(joinButton()).toHaveProperty('disabled', false) // can try another name
  })

  it('offers to continue as the saved team after the phone was locked or the tab closed', async () => {
    const user = userEvent.setup()
    teamSessions.set(CODE, { token: 'secret', teamId: 101, name: 'Котики' })
    renderAt(`/play/${CODE}`)

    await user.click(screen.getByRole('button', { name: t.play.continueAs('Котики') }))

    expect(await screen.findByText('game page')).toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled() // no second team created
  })

  it('does not send a code that is too short', async () => {
    const user = userEvent.setup()
    renderAt('/play/K7M')
    await user.type(screen.getByLabelText(t.play.nameLabel), 'Котики')
    expect(joinButton()).toHaveProperty('disabled', true)
  })
})

describe('PlayJoinPage name length', () => {
  it('accepts as many emoji as the server does (40), not half of them', async () => {
    const user = userEvent.setup()
    renderAt(`/play/${CODE}`)
    const field = screen.getByLabelText(t.play.nameLabel) as HTMLInputElement

    await user.click(field)
    await user.paste('🐱'.repeat(41))

    expect(Array.from(field.value)).toHaveLength(40) // the browser's maxLength would stop at 20
  })
})
