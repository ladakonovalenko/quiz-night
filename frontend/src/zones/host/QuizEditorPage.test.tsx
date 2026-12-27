// @vitest-environment jsdom
// The quiz editor with a mocked API (U-04): every edit calls the right endpoint, then the
// quiz is loaded again; errors are shown instead of crashing.
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { t } from '../../i18n'
import { QuizEditorPage } from './QuizEditorPage'

const api = vi.hoisted(() => ({
  getQuiz: vi.fn(),
  updateQuiz: vi.fn(),
  deleteQuiz: vi.fn(),
  createRound: vi.fn(),
  updateRound: vi.fn(),
  deleteRound: vi.fn(),
  reorderRounds: vi.fn(),
  createQuestion: vi.fn(),
  updateQuestion: vi.fn(),
  deleteQuestion: vi.fn(),
  reorderQuestions: vi.fn(),
}))
vi.mock('../../api/endpoints', () => api)

const question = (id: number, round_id: number, position: number, text: string) => ({
  id,
  round_id,
  position,
  text,
  correct_answer: `Відповідь ${id}`,
  accepted_variants: id === 11 ? ['Франко'] : [],
  answer_time_sec: null,
  points: 1,
  explanation: null,
})

const QUIZ = {
  id: 3,
  title: 'Ерудит-вечір',
  description: null,
  default_answer_time_sec: 30,
  similarity_threshold: 85,
  created_at: '2026-12-23T10:00:00Z',
  updated_at: '2026-12-23T10:00:00Z',
  rounds: [
    { id: 1, quiz_id: 3, position: 1, title: 'Розминка', questions: [question(11, 1, 1, 'Хто?'), question(12, 1, 2, 'Що?')] },
    { id: 2, quiz_id: 3, position: 2, title: 'Фінал', questions: [] },
  ],
}

function open() {
  render(
    <MemoryRouter initialEntries={['/host/quizzes/3']}>
      <Routes>
        <Route path="/host/quizzes/:quizId" element={<QuizEditorPage />} />
        <Route path="/host" element={<p>host home</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  api.getQuiz.mockResolvedValue(QUIZ)
  for (const fn of Object.values(api)) if (fn !== api.getQuiz) fn.mockResolvedValue({})
  vi.spyOn(window, 'confirm').mockReturnValue(true)
})
afterEach(() => {
  cleanup()
  vi.clearAllMocks()
  vi.restoreAllMocks()
})

/** The card of a round: its title input sits in the card's header row. */
const round = (title: string) => screen.getByDisplayValue(title).parentElement!.parentElement as HTMLElement

describe('QuizEditorPage', () => {
  it('shows the quiz, its rounds and questions', async () => {
    open()
    expect(await screen.findByDisplayValue('Розминка')).toBeTruthy()
    expect(screen.getByText('Хто?')).toBeTruthy()
    expect(screen.getByText(t.editor.noQuestions)).toBeTruthy() // the empty round
  })

  it('saves the settings', async () => {
    open()
    fireEvent.change(await screen.findByLabelText(t.host.quizTitle), { target: { value: 'Новий' } })
    fireEvent.click(screen.getByRole('button', { name: t.common.save }))
    await waitFor(() => expect(api.updateQuiz).toHaveBeenCalledWith(3, expect.objectContaining({ title: 'Новий' })))
    expect(api.getQuiz).toHaveBeenCalledTimes(2) // loaded again after the change
  })

  it('deletes the quiz after a confirmation and goes home', async () => {
    open()
    await screen.findByDisplayValue('Розминка')
    // The quiz's own Delete is in the settings card (next to the rounds since the redesign).
    const settings = screen.getByRole('heading', { name: t.editor.settings }).closest('section') as HTMLElement
    fireEvent.click(within(settings).getByRole('button', { name: t.common.delete }))
    expect(await screen.findByText('host home')).toBeTruthy()
    expect(api.deleteQuiz).toHaveBeenCalledWith(3)
  })

  it('adds, renames, moves and deletes rounds', async () => {
    open()
    await screen.findByDisplayValue('Розминка')
    fireEvent.change(screen.getByLabelText(t.editor.roundTitle, { selector: 'form input' }), { target: { value: 'Бліц' } })
    fireEvent.click(screen.getByRole('button', { name: t.editor.newRound }))
    await waitFor(() => expect(api.createRound).toHaveBeenCalledWith(3, 'Бліц'))

    const title = screen.getByDisplayValue('Розминка')
    fireEvent.change(title, { target: { value: 'Розминка 2' } })
    fireEvent.blur(title)
    await waitFor(() => expect(api.updateRound).toHaveBeenCalledWith(1, 'Розминка 2'))

    const finalRound = round('Фінал')
    fireEvent.click(within(finalRound).getAllByRole('button', { name: t.common.up })[0]!)
    await waitFor(() => expect(api.reorderRounds).toHaveBeenCalledWith(3, [2, 1]))
    fireEvent.click(within(finalRound).getByRole('button', { name: t.common.delete }))
    await waitFor(() => expect(api.deleteRound).toHaveBeenCalledWith(2))
  })

  it('adds a question with its variants and time', async () => {
    open()
    const finalRound = round(await screen.findByDisplayValue('Фінал').then(() => 'Фінал'))
    fireEvent.click(within(finalRound).getByRole('button', { name: new RegExp(t.editor.addQuestion) }))
    fireEvent.change(within(finalRound).getByLabelText(t.editor.question), { target: { value: 'Столиця?' } })
    fireEvent.change(within(finalRound).getByLabelText(t.editor.correctAnswer), { target: { value: 'Київ' } })
    fireEvent.change(within(finalRound).getByLabelText(t.editor.variants), { target: { value: 'Kyiv\nКиев' } })
    fireEvent.change(within(finalRound).getByLabelText(t.editor.time), { target: { value: '20' } })
    fireEvent.submit(within(finalRound).getByLabelText(t.editor.question).closest('form')!)
    await waitFor(() =>
      expect(api.createQuestion).toHaveBeenCalledWith(
        2,
        expect.objectContaining({ text: 'Столиця?', correct_answer: 'Київ', answer_time_sec: 20 }),
      ),
    )
  })

  it('edits, moves and deletes a question', async () => {
    open()
    await screen.findByText('Хто?')
    fireEvent.click(screen.getAllByRole('button', { name: t.common.edit })[0]!)
    fireEvent.change(screen.getByLabelText(t.editor.correctAnswer), { target: { value: 'Іван Франко' } })
    fireEvent.submit(screen.getByLabelText(t.editor.correctAnswer).closest('form')!)
    await waitFor(() =>
      expect(api.updateQuestion).toHaveBeenCalledWith(11, expect.objectContaining({ correct_answer: 'Іван Франко' })),
    )
    const first = screen.getByText('Що?').closest('li') as HTMLElement
    fireEvent.click(within(first).getByRole('button', { name: t.common.up }))
    await waitFor(() => expect(api.reorderQuestions).toHaveBeenCalledWith(1, [12, 11]))
    fireEvent.click(within(first).getByRole('button', { name: t.common.delete }))
    await waitFor(() => expect(api.deleteQuestion).toHaveBeenCalledWith(12))
  })

  it('an API error is shown, the page stays', async () => {
    const { ApiError } = await import('../../api/http')
    api.deleteQuestion.mockRejectedValue(new ApiError(409, 'question_has_answers', 'has answers'))
    open()
    const item = (await screen.findByText('Хто?')).closest('li') as HTMLElement
    fireEvent.click(within(item).getByRole('button', { name: t.common.delete }))
    expect(await screen.findByText(t.errors.question_has_answers as string)).toBeTruthy()
  })

  it('a quiz that cannot be loaded shows the error', async () => {
    const { ApiError } = await import('../../api/http')
    api.getQuiz.mockRejectedValue(new ApiError(404, 'not_found', 'Not found'))
    open()
    expect(await screen.findByText(/Not found|не знайдено/i)).toBeTruthy()
  })
})
