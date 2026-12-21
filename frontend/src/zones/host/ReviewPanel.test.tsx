// @vitest-environment jsdom
// The review panel with a fake game context: what the host sees and what gets sent.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { GameContext, type GameContextValue } from '../../game/context'
import { initialGameView, type GameView } from '../../game/gameReducer'
import { t } from '../../i18n/uk'
import type { AnswerGroup } from '../../realtime/protocol'
import { PhaseSteps, ReviewPanel } from './ReviewPanel'

const TEAMS = ['Котики', 'Сови', 'Бобри', 'Ліхтарі', 'Квант', 'Борщ'].map((name, i) => ({ id: i + 1, name }))

function group(id: string, representative: string, teamIds: number[], verdict: AnswerGroup['verdict'] = 'pending'): AnswerGroup {
  return {
    id,
    representative,
    count: teamIds.length,
    team_ids: teamIds,
    variants: [{ text: representative, count: teamIds.length, team_ids: teamIds }],
    likely_correct: id === 'g1',
    match_score: 1,
    verdict,
  }
}

function renderPanel(view: Partial<GameView>) {
  const send = vi.fn(() => true)
  const value: GameContextValue = {
    view: { ...initialGameView, ready: true, phase: 'review', teams: TEAMS, ...view },
    send,
    clockOffset: () => 0,
    fatal: null,
    dismissError: () => {},
  }
  render(
    <GameContext.Provider value={value}>
      <PhaseSteps />
      <ReviewPanel />
      <input aria-label="notes" />
    </GameContext.Provider>,
  )
  return send
}

afterEach(cleanup)

const GROUPS = [group('g1', 'Іван Франко', [1, 2, 3, 4, 5]), group('g2', 'Тарас Шевченко', [6], 'incorrect'), group('g3', 'Франко Іван Якович', [2])]

describe('ReviewPanel', () => {
  it('shows groups, the pending count and a shortened team list', () => {
    renderPanel({ groups: GROUPS })
    expect(screen.getByText('Іван Франко')).toBeTruthy()
    expect(screen.getByText(t.game.pendingLeft(2))).toBeTruthy()
    expect(screen.getByText(new RegExp(t.game.moreTeams(1)))).toBeTruthy()
    expect(screen.getByText(t.game.likelyCorrect)).toBeTruthy()
  })

  it('judges a whole group with one click', async () => {
    const send = renderPanel({ groups: GROUPS })
    await userEvent.click(screen.getByRole('button', { name: t.game.judgeGroupAria(t.game.accept, 'Іван Франко') }))
    expect(send).toHaveBeenCalledWith('host:judge', { group_id: 'g1', is_correct: true })
  })

  it('marks the chosen verdict as pressed, and lets the host change it', async () => {
    const send = renderPanel({ groups: GROUPS })
    const reject = screen.getByRole('button', { name: t.game.judgeGroupAria(t.game.reject, 'Тарас Шевченко') })
    expect(reject.getAttribute('aria-pressed')).toBe('true')
    await userEvent.click(screen.getByRole('button', { name: t.game.judgeGroupAria(t.game.accept, 'Тарас Шевченко') }))
    expect(send).toHaveBeenCalledWith('host:judge', { group_id: 'g2', is_correct: true })
  })

  it('keyboard: Y accepts the selected group and jumps to the next pending one', () => {
    const send = renderPanel({ groups: GROUPS })
    fireEvent.keyDown(window, { code: 'KeyY' })
    expect(send).toHaveBeenLastCalledWith('host:judge', { group_id: 'g1', is_correct: true })
    fireEvent.keyDown(window, { code: 'KeyN' })
    expect(send).toHaveBeenLastCalledWith('host:judge', { group_id: 'g3', is_correct: false })
  })

  it('keyboard: arrows move the selection, Enter opens per-team judging', () => {
    const send = renderPanel({ groups: GROUPS })
    fireEvent.keyDown(window, { code: 'ArrowDown' })
    fireEvent.keyDown(window, { code: 'Enter' })
    expect(screen.getByRole('button', { name: t.game.hideTeams })).toBeTruthy()
    fireEvent.keyDown(window, { code: 'KeyY' })
    expect(send).toHaveBeenLastCalledWith('host:judge', { group_id: 'g2', is_correct: true })
  })

  it('Tab + Enter on «Accept» judges that group and does not open the team list (audit A-05)', async () => {
    const send = renderPanel({ groups: GROUPS })
    screen.getByRole('button', { name: t.game.judgeGroupAria(t.game.accept, 'Франко Іван Якович') }).focus()
    await userEvent.keyboard('{Enter}')
    expect(send).toHaveBeenCalledTimes(1)
    expect(send).toHaveBeenCalledWith('host:judge', { group_id: 'g3', is_correct: true })
    expect(screen.queryByRole('button', { name: t.game.hideTeams })).toBeNull()
  })

  it('focusing a card button selects that card, so Y acts on it', () => {
    const send = renderPanel({ groups: GROUPS })
    const reject = screen.getByRole('button', { name: t.game.judgeGroupAria(t.game.reject, 'Тарас Шевченко') })
    act(() => reject.focus())
    fireEvent.keyDown(document.activeElement!, { code: 'KeyY' })
    expect(send).toHaveBeenLastCalledWith('host:judge', { group_id: 'g2', is_correct: true })
  })

  it('ignores shortcuts while the host types in a field', () => {
    const send = renderPanel({ groups: GROUPS })
    fireEvent.keyDown(screen.getByLabelText('notes'), { code: 'KeyY' })
    expect(send).not.toHaveBeenCalled()
  })

  it('judges one team from the expanded list', async () => {
    const send = renderPanel({ groups: GROUPS })
    await userEvent.click(screen.getAllByRole('button', { name: t.game.perTeam })[0]!)
    await userEvent.click(screen.getByRole('button', { name: t.game.judgeGroupAria(t.game.reject, 'Сови') }))
    expect(send).toHaveBeenCalledWith('host:judge', { team_ids: [2], is_correct: false })
  })

  it('says when every group is judged, and when nobody answered', () => {
    renderPanel({ groups: [group('g1', 'Іван Франко', [1], 'correct')] })
    expect(screen.getByText(t.game.allJudged)).toBeTruthy()
    cleanup()
    renderPanel({ groups: [] })
    expect(screen.getByText(t.game.noAnswers)).toBeTruthy()
  })

  it('shows where the question is in its steps', () => {
    renderPanel({ groups: GROUPS })
    const steps = screen.getByRole('list', { name: t.game.stepsLabel })
    const current = steps.querySelector('[aria-current="step"]')
    expect(current?.textContent).toBe(t.game.steps.review)
  })
})
