import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'

import { login, register } from '../../api/endpoints'
import { ApiError } from '../../api/http'
import { useAuth } from '../../auth/context'
import { Spotlit } from '../../components/Mascot'
import { Accent, Button, Card, ErrorText, Eyebrow, Field } from '../../components/ui'
import { errorText, t } from '../../i18n'

export function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const { host, signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const from = (location.state as { from?: string } | null)?.from ?? '/host'
  if (host) return <Navigate to={from} replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const response =
        mode === 'login'
          ? await login(email, password)
          : await register(email, password, displayName)
      signIn(response)
      navigate(from, { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? errorText(err.detailCode, err.message) : errorText('internal_error'))
    } finally {
      setBusy(false)
    }
  }

  const isLogin = mode === 'login'
  return (
    <div className="flex flex-wrap items-center gap-10 py-6">
      <div className="flex min-w-0 flex-[1_1_26rem] flex-col gap-5">
        <Eyebrow>{isLogin ? t.auth.loginTitle : t.auth.registerTitle}</Eyebrow>
        <h1 className="font-display text-4xl leading-[1.08] font-semibold tracking-tight md:text-5xl">
          {isLogin ? t.auth.loginHeading : t.auth.registerHeading} <Accent>{isLogin ? t.auth.loginAccent : t.auth.registerAccent}</Accent>
          {isLogin ? '!' : ''}
        </h1>
        <p className="max-w-md text-lg leading-relaxed text-muted">{isLogin ? t.auth.loginLead : t.auth.registerLead}</p>
        <div className="hidden md:block">
          <Spotlit pose="ok" size={240} />
        </div>
      </div>
      <Card className="w-full max-w-md flex-[1_1_22rem]">
        <form className="flex flex-col gap-5" onSubmit={submit}>
          <Field label={t.auth.email} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Field
            label={t.auth.password}
            type="password"
            autoComplete={isLogin ? 'current-password' : 'new-password'}
            minLength={isLogin ? 1 : 8}
            required
            hint={isLogin ? undefined : t.auth.passwordHint}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {!isLogin && (
            <Field label={t.auth.displayName} required maxLength={80} value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          )}
          <ErrorText>{error}</ErrorText>
          <Button type="submit" disabled={busy} className="min-h-14 text-base">
            {isLogin ? t.auth.login : t.auth.register}
          </Button>
        </form>
        <Link to={isLogin ? '/host/register' : '/host/login'} state={location.state} className="mt-5 block text-center text-sm font-bold text-highlight">
          {isLogin ? t.auth.toRegister : t.auth.toLogin}
        </Link>
      </Card>
    </div>
  )
}
