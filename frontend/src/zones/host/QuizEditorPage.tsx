import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import * as api from '../../api/endpoints'
import { ApiError } from '../../api/http'
import type { Question, QuestionInput, QuizDetail, Round } from '../../api/types'
import { AccentLast } from '../../components/decor'
import { Button, Card, ErrorText, Eyebrow, Field, TextArea } from '../../components/ui'
import { errorText, t } from '../../i18n'
import { moveId, parseVariants } from '../../lib/editor'

export function QuizEditorPage() {
  const quizId = Number(useParams().quizId)
  const navigate = useNavigate()
  const [quiz, setQuiz] = useState<QuizDetail | null>(null)
  const [error, setError] = useState<string | null>(null)

  const reload = useCallback(() => api.getQuiz(quizId).then(setQuiz), [quizId])

  useEffect(() => {
    reload().catch((err: unknown) => setError(describe(err)))
  }, [reload])

  /** Runs an API call, then reloads the quiz; shows errors instead of crashing. */
  const run = useCallback(
    async (action: () => Promise<unknown>) => {
      setError(null)
      try {
        await action()
        await reload()
      } catch (err) {
        setError(describe(err))
      }
    },
    [reload],
  )

  if (!quiz) return error ? <ErrorText>{error}</ErrorText> : <p className="text-muted">{t.common.loading}</p>

  const roundIds = quiz.rounds.map((r) => r.id)
  return (
    <div className="flex flex-col gap-6">
      <Link to="/host" className="self-start text-sm font-bold text-muted hover:text-text">
        ← {t.common.back}
      </Link>
      <header className="flex flex-col gap-3 border-b border-border pb-5">
        <Eyebrow>{t.editor.title}</Eyebrow>
        <h1 className="font-display text-3xl leading-tight font-semibold tracking-tight md:text-4xl">
          <AccentLast text={quiz.title} />
        </h1>
        <p className="text-sm text-muted">{t.host.stats(quiz.rounds.length, quiz.rounds.reduce((sum, r) => sum + r.questions.length, 0))}</p>
      </header>
      <ErrorText>{error}</ErrorText>

      <div className="flex flex-wrap items-start gap-7">
      <div className="flex min-w-0 flex-[999_1_36rem] flex-col gap-6">
      <h2 className="font-display text-2xl font-semibold">{t.editor.rounds}</h2>
      {quiz.rounds.map((round, index) => (
        <RoundBlock
          key={round.id}
          round={round}
          defaultTime={quiz.default_answer_time_sec}
          canMoveUp={index > 0}
          canMoveDown={index < quiz.rounds.length - 1}
          onMove={(direction) => run(() => api.reorderRounds(quiz.id, moveId(roundIds, index, direction)))}
          run={run}
        />
      ))}

      <NewRoundForm onAdd={(title) => run(() => api.createRound(quiz.id, title))} />
      </div>

      <aside className="flex flex-[1_1_20rem] flex-col gap-4 lg:sticky lg:top-6">
      <QuizSettings
        quiz={quiz}
        onSave={(body) => run(() => api.updateQuiz(quiz.id, body))}
        onDelete={() =>
          window.confirm(t.common.confirmDelete) &&
          void api
            .deleteQuiz(quiz.id)
            .then(() => navigate('/host'))
            .catch((err: unknown) => setError(describe(err)))
        }
      />
      </aside>
      </div>
    </div>
  )
}

// ---------- quiz settings ----------

function QuizSettings({
  quiz,
  onSave,
  onDelete,
}: {
  quiz: QuizDetail
  onSave: (body: Parameters<typeof api.updateQuiz>[1]) => Promise<void>
  onDelete: () => void
}) {
  const [title, setTitle] = useState(quiz.title)
  const [description, setDescription] = useState(quiz.description ?? '')
  const [time, setTime] = useState(String(quiz.default_answer_time_sec))
  const [threshold, setThreshold] = useState(String(quiz.similarity_threshold))

  function submit(event: FormEvent) {
    event.preventDefault()
    void onSave({
      title,
      description: description.trim() || null,
      default_answer_time_sec: Number(time),
      similarity_threshold: Number(threshold),
    })
  }

  return (
    <Card>
      <h2 className="mb-4 font-display text-lg font-semibold">{t.editor.settings}</h2>
      <form className="grid gap-4" onSubmit={submit}>
        <div>
          <Field label={t.host.quizTitle} required maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div>
          <TextArea label={t.editor.description} maxLength={1000} value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <Field label={t.editor.defaultTime} type="number" min={5} max={600} required value={time} onChange={(e) => setTime(e.target.value)} />
        <Field
          label={t.editor.threshold}
          hint={t.editor.thresholdHint}
          type="number"
          min={50}
          max={100}
          required
          value={threshold}
          onChange={(e) => setThreshold(e.target.value)}
        />
        <div className="flex flex-wrap gap-3">
          <Button type="submit">{t.common.save}</Button>
          <Button variant="danger" onClick={onDelete}>
            {t.common.delete}
          </Button>
        </div>
      </form>
    </Card>
  )
}

// ---------- rounds ----------

function NewRoundForm({ onAdd }: { onAdd: (title: string) => Promise<void> }) {
  const [title, setTitle] = useState('')
  return (
    <form
      className="flex flex-wrap items-end gap-3 rounded-card border border-dashed border-border-strong p-5"
      onSubmit={(event) => {
        event.preventDefault()
        void onAdd(title).then(() => setTitle(''))
      }}
    >
      <div className="flex-1">
        <Field label={t.editor.roundTitle} required maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <Button type="submit" variant="secondary">
        {t.editor.newRound}
      </Button>
    </form>
  )
}

function RoundBlock({
  round,
  defaultTime,
  canMoveUp,
  canMoveDown,
  onMove,
  run,
}: {
  round: Round
  defaultTime: number
  canMoveUp: boolean
  canMoveDown: boolean
  onMove: (direction: -1 | 1) => Promise<void>
  run: (action: () => Promise<unknown>) => Promise<void>
}) {
  const [title, setTitle] = useState(round.title)
  const [adding, setAdding] = useState(false)
  const questionIds = round.questions.map((q) => q.id)

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <span className="flex size-10 items-center justify-center rounded-full bg-primary font-display font-semibold text-primary-contrast">{round.position}</span>
        <input
          aria-label={t.editor.roundTitle}
          className="min-w-0 flex-1 rounded-field border border-transparent bg-transparent px-3 py-2 font-display text-xl font-semibold hover:border-border focus:border-primary"
          value={title}
          maxLength={120}
          onChange={(e) => setTitle(e.target.value)}
          onBlur={() => title !== round.title && title.trim() && void run(() => api.updateRound(round.id, title))}
        />
        <Button variant="ghost" disabled={!canMoveUp} onClick={() => void onMove(-1)} aria-label={t.common.up}>
          ↑
        </Button>
        <Button variant="ghost" disabled={!canMoveDown} onClick={() => void onMove(1)} aria-label={t.common.down}>
          ↓
        </Button>
        <Button
          variant="danger"
          onClick={() => window.confirm(t.common.confirmDelete) && void run(() => api.deleteRound(round.id))}
        >
          {t.common.delete}
        </Button>
      </div>

      {round.questions.length === 0 && <p className="mb-3 text-sm text-muted">{t.editor.noQuestions}</p>}
      <ol className="mb-4 flex flex-col gap-2">
        {round.questions.map((question, index) => (
          <QuestionItem
            key={question.id}
            question={question}
            defaultTime={defaultTime}
            canMoveUp={index > 0}
            canMoveDown={index < round.questions.length - 1}
            onMove={(direction) =>
              run(() => api.reorderQuestions(round.id, moveId(questionIds, index, direction)))
            }
            onSave={(body) => run(() => api.updateQuestion(question.id, body))}
            onDelete={() => run(() => api.deleteQuestion(question.id))}
          />
        ))}
      </ol>

      {adding ? (
        <QuestionForm
          onCancel={() => setAdding(false)}
          onSubmit={(body) => run(() => api.createQuestion(round.id, body)).then(() => setAdding(false))}
        />
      ) : (
        <Button variant="secondary" onClick={() => setAdding(true)}>
          + {t.editor.addQuestion}
        </Button>
      )}
    </Card>
  )
}

// ---------- questions ----------

function QuestionItem({
  question,
  defaultTime,
  canMoveUp,
  canMoveDown,
  onMove,
  onSave,
  onDelete,
}: {
  question: Question
  defaultTime: number
  canMoveUp: boolean
  canMoveDown: boolean
  onMove: (direction: -1 | 1) => Promise<void>
  onSave: (body: QuestionInput) => Promise<void>
  onDelete: () => Promise<void>
}) {
  const [editing, setEditing] = useState(false)

  if (editing) {
    return (
      <li>
        <QuestionForm
          initial={question}
          onCancel={() => setEditing(false)}
          onSubmit={(body) => onSave(body).then(() => setEditing(false))}
        />
      </li>
    )
  }

  return (
    <li className="flex gap-4 rounded-[1.4rem] border border-border bg-bg/40 p-4">
      <span className="eyebrow pt-1">{question.position}.</span>
      <div className="flex-1">
        <p className="whitespace-pre-line">{question.text}</p>
        <p className="mt-1 text-sm">
          <span className="text-success">✓ {question.correct_answer}</span>
          {question.accepted_variants.length > 0 && (
            <span className="text-muted"> · {question.accepted_variants.join(', ')}</span>
          )}
        </p>
        <p className="mt-1 text-xs text-muted">
          {t.common.seconds(question.answer_time_sec ?? defaultTime)} · {t.common.points(question.points)}
        </p>
      </div>
      <div className="flex flex-col items-end gap-1">
        <div className="flex">
          <Button variant="ghost" disabled={!canMoveUp} onClick={() => void onMove(-1)} aria-label={t.common.up}>
            ↑
          </Button>
          <Button variant="ghost" disabled={!canMoveDown} onClick={() => void onMove(1)} aria-label={t.common.down}>
            ↓
          </Button>
        </div>
        <button type="button" className="text-sm text-primary-text" onClick={() => setEditing(true)}>
          {t.common.edit}
        </button>
        <button
          type="button"
          className="text-sm text-danger"
          onClick={() => window.confirm(t.common.confirmDelete) && void onDelete()}
        >
          {t.common.delete}
        </button>
      </div>
    </li>
  )
}

function QuestionForm({
  initial,
  onSubmit,
  onCancel,
}: {
  initial?: Question
  onSubmit: (body: QuestionInput) => Promise<void>
  onCancel: () => void
}) {
  const [text, setText] = useState(initial?.text ?? '')
  const [correct, setCorrect] = useState(initial?.correct_answer ?? '')
  const [variants, setVariants] = useState(initial?.accepted_variants.join('\n') ?? '')
  const [time, setTime] = useState(initial?.answer_time_sec ? String(initial.answer_time_sec) : '')
  const [points, setPoints] = useState(String(initial?.points ?? 1))
  const [explanation, setExplanation] = useState(initial?.explanation ?? '')

  function submit(event: FormEvent) {
    event.preventDefault()
    void onSubmit({
      text,
      correct_answer: correct,
      accepted_variants: parseVariants(variants),
      answer_time_sec: time.trim() ? Number(time) : null,
      points: Number(points),
      explanation: explanation.trim() || null,
    })
  }

  return (
    <form className="grid gap-4 rounded-card border border-dashed border-border-strong p-5 md:grid-cols-2" onSubmit={submit}>
      <div className="md:col-span-2">
        <TextArea label={t.editor.question} required maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      <Field label={t.editor.correctAnswer} required maxLength={200} value={correct} onChange={(e) => setCorrect(e.target.value)} />
      <TextArea label={t.editor.variants} value={variants} onChange={(e) => setVariants(e.target.value)} />
      <Field label={t.editor.time} type="number" min={5} max={600} value={time} onChange={(e) => setTime(e.target.value)} />
      <Field label={t.editor.points} type="number" min={1} max={10} required value={points} onChange={(e) => setPoints(e.target.value)} />
      <div className="md:col-span-2">
        <TextArea label={t.editor.explanation} maxLength={1000} value={explanation} onChange={(e) => setExplanation(e.target.value)} />
      </div>
      <div className="flex gap-3 md:col-span-2">
        <Button type="submit">{t.common.save}</Button>
        <Button variant="ghost" onClick={onCancel}>
          {t.common.cancel}
        </Button>
      </div>
    </form>
  )
}

function describe(err: unknown): string {
  return err instanceof ApiError ? errorText(err.code, err.message) : errorText('internal_error')
}
