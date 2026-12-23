import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'

import { login, register } from '../../api/endpoints'
import { ApiError } from '../../api/http'
import { useAuth } from '../../auth/context'
import { Button, Card, ErrorText, Field } from '../../components/ui'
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
    <Card className="mx-auto mt-10 max-w-sm">
      <h1 className="mb-5 text-2xl font-bold">{isLogin ? t.auth.loginTitle : t.auth.registerTitle}</h1>
      <form className="flex flex-col gap-4" onSubmit={submit}>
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
        <Button type="submit" disabled={busy}>
          {isLogin ? t.auth.login : t.auth.register}
        </Button>
      </form>
      <Link to={isLogin ? '/host/register' : '/host/login'} state={location.state} className="mt-4 block text-center text-sm text-primary">
        {isLogin ? t.auth.toRegister : t.auth.toLogin}
      </Link>
    </Card>
  )
}
