import { useParams } from 'react-router'

import { JoinQr, Leaderboard, Timer } from '../../components/game'
import { useGame } from '../../game/context'
import { GameProvider } from '../../game/GameProvider'
import { errorText, t } from '../../i18n/uk'
import { WS_URL } from '../../lib/config'
import { cleanGameCode, gameSocketUrl, joinLink, readScreenToken } from '../../lib/urls'
import type { Standing } from '../../realtime/protocol'

// Sizes use vh so the 16:9 projector picture scales with the screen.

/** /screen/:code#t=<screen token> */
export function ScreenPage() {
  const code = cleanGameCode(useParams().code ?? '')
  const token = readScreenToken(window.location.hash)

  if (!code || !token) return <p className="text-[3vh] text-muted">{t.screen.noToken}</p>

  const url = gameSocketUrl(WS_URL, code, { screen_token: token })
  return (
    <GameProvider key={url} url={url}>
      <Screen />
    </GameProvider>
  )
}

function Screen() {
  const { view, fatal } = useGame()

  if (fatal) return <p className="text-[4vh] text-danger">{errorText(fatal.code)}</p>
  if (!view.ready) return <p className="text-[3vh] text-muted">{t.common.loading}</p>

  return (
    <div className="relative flex h-full w-full flex-col">
      {view.connection !== 'open' && (
        <span className="absolute top-0 right-0 text-[1.8vh] text-muted">{t.connection[view.connection]}</span>
      )}
      <PhaseView />
    </div>
  )
}

function PhaseView() {
  const { view } = useGame()
  switch (view.phase) {
    case 'lobby':
      return <Lobby />
    case 'question_active':
      return <QuestionView />
    case 'question_closed':
    case 'review':
      return <QuestionView closed />
    case 'answer_revealed':
      return <RevealView />
    case 'leaderboard':
      return <BoardView title={t.game.leaderboard} />
    case 'finished':
      return <Podium />
  }
}

function Lobby() {
  const { view } = useGame()
  const origin = window.location.origin
  return (
    <div className="grid h-full grid-cols-[auto_1fr] items-center gap-[6vh]">
      <div className="flex flex-col items-center gap-[2vh]">
        <JoinQr url={joinLink(origin, view.code)} size={Math.round(window.innerHeight * 0.38)} />
        <p className="text-[2.4vh] text-muted">{t.screen.scanToJoin}</p>
      </div>
      <div className="flex flex-col gap-[2.5vh]">
        <h1 className="text-[5vh] font-bold">{view.quizTitle}</h1>
        <div>
          <p className="text-[2.4vh] text-muted">
            {t.screen.orGoTo} {origin.replace(/^https?:\/\//, '')}/play
          </p>
          <p className="font-mono text-[11vh] leading-none font-bold tracking-[0.15em] text-primary">{view.code}</p>
        </div>
        <div>
          <p className="mb-[1vh] text-[2.4vh] text-muted">
            {t.game.teams} · {view.teams.length}
          </p>
          <ul className="flex flex-wrap gap-[1vh]">
            {view.teams.map((team) => (
              <li key={team.id} className="animate-[pop_300ms_ease-out] rounded-full bg-surface-raised px-[1.8vh] py-[0.8vh] text-[2.6vh]">
                {team.name}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  )
}

function QuestionHeader() {
  const { view } = useGame()
  const q = view.question!
  return (
    <div className="flex items-center justify-between text-[2.6vh] text-muted">
      <span>{t.game.round(q.round.number, q.round.title)}</span>
      <span>
        {t.game.questionOf(q.number, q.total)} · {t.common.points(q.points)}
      </span>
    </div>
  )
}

function QuestionView({ closed = false }: { closed?: boolean }) {
  const { view } = useGame()
  if (!view.question) return null
  return (
    <div className="flex h-full flex-col gap-[3vh]">
      <QuestionHeader />
      <p className="flex flex-1 items-center justify-center text-center text-[6vh] leading-tight font-bold whitespace-pre-line">
        {view.question.text}
      </p>
      {closed ? (
        <p className="text-center text-[5vh] font-bold text-primary">
          {t.game.timeUp} <span className="text-muted">{t.game.checking}</span>
        </p>
      ) : (
        <Timer size="xl" />
      )}
      {view.answersCount && (
        <p className="text-center text-[3.2vh]">{t.game.answered(view.answersCount.submitted, view.answersCount.total)}</p>
      )}
    </div>
  )
}

function RevealView() {
  const { view } = useGame()
  return (
    <div className="flex h-full flex-col gap-[3vh]">
      {view.question && <QuestionHeader />}
      <p className="text-center text-[3.5vh] text-muted">{view.question?.text}</p>
      <div className="flex flex-1 flex-col items-center justify-center gap-[2vh]">
        <p className="text-[3vh] text-muted">{t.game.correctAnswerIs}</p>
        <p className="text-center text-[9vh] leading-none font-bold text-success">{view.reveal?.correct_answer}</p>
        {view.reveal?.explanation && (
          <p className="max-w-[80%] text-center text-[3vh] text-muted">{view.reveal.explanation}</p>
        )}
      </div>
      {view.correctCount !== null && view.answersCount && (
        <p className="text-center text-[3.2vh]">{t.game.correctCount(view.correctCount, view.answersCount.total)}</p>
      )}
    </div>
  )
}

function BoardView({ title }: { title: string }) {
  const { view } = useGame()
  return (
    <div className="flex h-full flex-col gap-[3vh]">
      <h1 className="text-center text-[5vh] font-bold">{title}</h1>
      <div className="mx-auto w-[70%] overflow-hidden">
        <Leaderboard standings={view.leaderboard ?? []} size="xl" />
      </div>
    </div>
  )
}

function Podium() {
  const { view } = useGame()
  const standings = view.leaderboard ?? []
  const top = standings.filter((s) => s.place <= 3)
  const rest = standings.filter((s) => s.place > 3)
  // Classic podium order: 2nd, 1st, 3rd.
  const order = [2, 1, 3]
  const heights: Record<number, string> = { 1: 'h-[30vh]', 2: 'h-[22vh]', 3: 'h-[16vh]' }

  return (
    <div className="flex h-full flex-col gap-[3vh]">
      <h1 className="text-center text-[5vh] font-bold">{t.screen.podium}</h1>
      <div className="flex flex-1 items-end justify-center gap-[2vh]">
        {order.map((place) => {
          const teams = top.filter((s) => s.place === place)
          if (teams.length === 0) return null
          return (
            <div key={place} className="flex w-[22%] flex-col items-center gap-[1vh]">
              {teams.map((s: Standing) => (
                <p key={s.team_id} className="text-center text-[3vh] font-semibold">
                  {s.name} <span className="text-muted">· {s.score}</span>
                </p>
              ))}
              <div className={`flex w-full items-start justify-center rounded-t-card bg-primary pt-[1.5vh] text-[7vh] font-bold text-primary-contrast ${heights[place]}`}>
                {place}
              </div>
            </div>
          )
        })}
      </div>
      {rest.length > 0 && (
        <p className="text-center text-[2.4vh] text-muted">
          {rest.map((s) => `${s.place}. ${s.name} (${s.score})`).join(' · ')}
        </p>
      )}
    </div>
  )
}
