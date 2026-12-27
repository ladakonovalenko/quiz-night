import { useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router'

import { joinGame } from '../../api/endpoints'
import { ApiError } from '../../api/http'
import { Spotlit } from '../../components/Mascot'
import { Accent, Button, Card, ErrorText, Field } from '../../components/ui'
import { errorText, t } from '../../i18n'
import { teamSessions } from '../../lib/storage'
import { limitChars, LIMITS } from '../../lib/text'
import { cleanGameCode } from '../../lib/urls'

/** /play or /play/:code (the QR code points to the second one). */
export function PlayJoinPage() {
  const params = useParams()
  const navigate = useNavigate()
  const [code, setCode] = useState(params.code ? cleanGameCode(params.code) : '')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const cleanCode = cleanGameCode(code)
  const saved = cleanCode.length === 6 ? teamSessions.get(cleanCode) : null

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const team = await joinGame(cleanCode, name)
      teamSessions.set(team.game_code, { token: team.team_token, teamId: team.team_id, name: team.name })
      navigate(`/play/${team.game_code}/game`)
    } catch (err) {
      setError(err instanceof ApiError ? errorText(err.code, err.message) : errorText('internal_error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-6 flex flex-col gap-5">
      <div className="mt-4 flex items-center gap-3">
        <Spotlit pose="mic" size={112} />
        <h1 className="min-w-0 font-display text-2xl leading-tight font-semibold break-words">
          {t.play.title} <Accent>{t.play.titleAccent}</Accent>
        </h1>
      </div>

      {saved && (
        <Button variant="cta" className="min-h-15" onClick={() => navigate(`/play/${cleanCode}/game`)}>
          {t.play.continueAs(saved.name)}
        </Button>
      )}

      <Card>
        <form className="flex flex-col gap-5" onSubmit={submit}>
          <Field
            label={t.play.codeLabel}
            hint={t.play.codeHint}
            placeholder={t.play.codePlaceholder}
            required
            autoCapitalize="characters"
            autoComplete="off"
            maxLength={8}
            className="min-h-16 rounded-field border border-border-strong bg-bg px-3 text-center font-mono text-3xl font-bold tracking-[0.3em] uppercase focus:border-primary"
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <Field
            label={t.play.nameLabel}
            placeholder={t.play.namePlaceholder}
            required
            value={name}
            // Not maxLength: it counts "🐱" as 2 (see lib/text.ts).
            onChange={(e) => setName(limitChars(e.target.value, LIMITS.teamName))}
          />
          <ErrorText>{error}</ErrorText>
          <Button type="submit" variant={saved ? 'secondary' : 'cta'} className="min-h-15 text-lg" disabled={busy || cleanCode.length !== 6 || !name.trim()}>
            {saved ? t.play.otherTeam : t.play.join}
          </Button>
        </form>
      </Card>
    </div>
  )
}
