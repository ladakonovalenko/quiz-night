// Host review: one card per group of similar answers, judged with one click or one key.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { Badge } from '../../components/ui'
import { useGame } from '../../game/context'
import { pendingGroups } from '../../game/gameReducer'
import { t } from '../../i18n'
import type { AnswerGroup, Verdict } from '../../realtime/protocol'
import { clampIndex, nextPending, reviewKeyAction } from './reviewKeys'

const TEAMS_SHOWN = 4

const ring: Record<Verdict, string> = {
  pending: 'border-primary',
  correct: 'border-success/70',
  incorrect: 'border-danger/70',
  mixed: 'border-accent/70',
}
const verdictTone = { pending: 'primary', correct: 'success', incorrect: 'danger', mixed: 'muted' } as const

export function ReviewPanel() {
  const { view, send } = useGame()
  const groups = view.groups
  const names = useMemo(() => new Map(view.teams.map((team) => [team.id, team.name])), [view.teams])
  const [selected, setSelected] = useState(0)
  const [openId, setOpenId] = useState<string | null>(null)
  const index = clampIndex(selected, groups.length)
  const cardRefs = useRef<(HTMLDivElement | null)[]>([])

  const judge = useCallback((payload: Record<string, unknown>) => send('host:judge', payload), [send])

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const action = reviewKeyAction(event)
      const group = groups[index]
      if (!action || !group) return
      event.preventDefault()
      if (action === 'up') setSelected(clampIndex(index - 1, groups.length))
      else if (action === 'down') setSelected(clampIndex(index + 1, groups.length))
      else if (action === 'toggle') setOpenId((id) => (id === group.id ? null : group.id))
      else {
        judge({ group_id: group.id, is_correct: action === 'accept' })
        // Jump to the next group that still needs a decision (computed before the server answers).
        const after = groups.map((g, i) => (i === index ? { ...g, verdict: 'correct' as const } : g))
        setSelected(nextPending(after, index))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [groups, index, judge])

  useEffect(() => {
    cardRefs.current[index]?.scrollIntoView?.({ block: 'nearest' })
  }, [index])

  if (groups.length === 0) return <section className="card-depth rounded-card border border-border p-6">{t.game.noAnswers}</section>

  const pending = pendingGroups(view)
  const answers = groups.reduce((sum, g) => sum + g.count, 0)

  return (
    <section className="card-depth flex flex-col gap-4 rounded-card border border-border p-6" aria-labelledby="review-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="review-title" className="font-display text-2xl font-semibold">
          {t.game.review}
        </h2>
        <span className="text-sm text-muted">
          {t.game.groupsSummary(answers, groups.length)} ·{' '}
          <b className={pending > 0 ? 'text-primary-text' : 'text-success'}>
            {pending > 0 ? t.game.pendingLeft(pending) : t.game.allJudged}
          </b>
        </span>
      </div>
      <p className="hidden text-sm text-muted md:block">{t.game.hotkeys}</p>

      <ul className="flex flex-col gap-3">
        {groups.map((group, i) => (
          <li key={group.id}>
            <GroupCard
              ref={(el) => {
                cardRefs.current[i] = el
              }}
              group={group}
              names={names}
              selected={i === index}
              open={openId === group.id}
              onSelect={() => setSelected(i)}
              onToggle={() => setOpenId(openId === group.id ? null : group.id)}
              judge={judge}
            />
          </li>
        ))}
      </ul>
    </section>
  )
}

interface GroupCardProps {
  ref: (el: HTMLDivElement | null) => void
  group: AnswerGroup
  names: Map<number, string>
  selected: boolean
  open: boolean
  onSelect: () => void
  onToggle: () => void
  judge: (payload: Record<string, unknown>) => void
}

function GroupCard({ ref, group, names, selected, open, onSelect, onToggle, judge }: GroupCardProps) {
  const teamNames = group.team_ids.map((id) => names.get(id) ?? String(id))
  const shown = teamNames.slice(0, TEAMS_SHOWN).join(', ')
  const hidden = teamNames.length - TEAMS_SHOWN

  return (
    <div
      ref={ref}
      onClick={onSelect}
      // Tabbing to a card's buttons selects the card, so Y / N act on the group in focus.
      onFocus={onSelect}
      data-selected={selected || undefined}
      className={`rounded-[1.4rem] border-2 bg-surface-raised p-4 transition ${ring[group.verdict]} ${
        selected ? 'outline-2 outline-offset-2 outline-accent' : ''
      }`}
    >
      <div className="flex flex-wrap items-center gap-4">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-bg font-display text-lg font-semibold">
          {group.count}
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="text-lg font-bold break-words">{group.representative}</span>
          {group.variants.length > 1 && (
            <span className="text-sm text-muted">
              {t.game.variants}: {group.variants.map((v) => `${t.common.quote(v.text)} ×${v.count}`).join(' · ')}
            </span>
          )}
          <span className="text-sm text-muted">
            {t.game.teamsInGroup}: {shown}
            {hidden > 0 && ` ${t.game.moreTeams(hidden)}`}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {group.likely_correct && group.verdict === 'pending' && <Badge tone="success">{t.game.likelyCorrect}</Badge>}
          {group.verdict !== 'pending' && <Badge tone={verdictTone[group.verdict]}>{t.game.verdict[group.verdict]}</Badge>}
          <button
            type="button"
            aria-pressed={group.verdict === 'correct'}
            aria-label={t.game.judgeGroupAria(t.game.accept, group.representative)}
            onClick={(e) => {
              e.stopPropagation()
              judge({ group_id: group.id, is_correct: true })
            }}
            className={`min-h-11 rounded-full px-5 font-bold transition ${
              group.verdict === 'correct' ? 'bg-success text-bg' : 'border-2 border-success text-success hover:bg-success/10'
            }`}
          >
            ✓ {t.game.accept}
          </button>
          <button
            type="button"
            aria-pressed={group.verdict === 'incorrect'}
            aria-label={t.game.judgeGroupAria(t.game.reject, group.representative)}
            onClick={(e) => {
              e.stopPropagation()
              judge({ group_id: group.id, is_correct: false })
            }}
            className={`min-h-11 rounded-full px-5 font-bold transition ${
              group.verdict === 'incorrect' ? 'bg-danger text-bg' : 'border-2 border-danger text-danger hover:bg-danger/10'
            }`}
          >
            ✕
          </button>
        </div>
      </div>

      <button
        type="button"
        aria-expanded={open}
        onClick={(e) => {
          e.stopPropagation()
          onToggle()
        }}
        className="mt-2 text-sm text-muted underline-offset-4 hover:text-text hover:underline"
      >
        {open ? t.game.hideTeams : t.game.perTeam}
      </button>

      {open && (
        <ul className="mt-2 flex flex-col gap-1 border-t border-border pt-2 text-sm">
          {group.variants.flatMap((variant) =>
            variant.team_ids.map((teamId) => (
              <li key={teamId} className="flex items-center gap-3">
                <span className="flex-1">
                  {names.get(teamId) ?? teamId} — <span className="text-muted">{t.common.quote(variant.text)}</span>
                </span>
                <button
                  type="button"
                  aria-label={t.game.judgeGroupAria(t.game.accept, `${names.get(teamId) ?? teamId}`)}
                  className="min-h-8 min-w-8 rounded text-success hover:bg-success/10"
                  onClick={() => judge({ team_ids: [teamId], is_correct: true })}
                >
                  ✓
                </button>
                <button
                  type="button"
                  aria-label={t.game.judgeGroupAria(t.game.reject, `${names.get(teamId) ?? teamId}`)}
                  className="min-h-8 min-w-8 rounded text-danger hover:bg-danger/10"
                  onClick={() => judge({ team_ids: [teamId], is_correct: false })}
                >
                  ✕
                </button>
              </li>
            )),
          )}
        </ul>
      )}
    </div>
  )
}

/** Where the current question is: Question → Time up → Review → Reveal → Scoreboard. */
const STEPS = ['question_active', 'question_closed', 'review', 'answer_revealed', 'leaderboard'] as const

export function PhaseSteps() {
  const { view } = useGame()
  const current = STEPS.indexOf(view.phase as (typeof STEPS)[number])
  if (current < 0) return null
  return (
    <ol aria-label={t.game.stepsLabel} className="flex flex-wrap gap-2 text-xs sm:text-sm">
      {STEPS.map((step, i) => (
        <li
          key={step}
          aria-current={i === current ? 'step' : undefined}
          className={`flex-1 rounded-full px-3 py-2 text-center font-bold whitespace-nowrap ${
            i === current ? 'bg-primary text-primary-contrast' : i < current ? 'bg-primary/15 text-text' : 'border border-border text-muted'
          }`}
        >
          {t.game.steps[step]}
        </li>
      ))}
    </ol>
  )
}
