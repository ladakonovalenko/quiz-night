import { Link } from 'react-router'

import { ApiStatus } from '../components/ApiStatus'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { t } from '../i18n'

export function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-6 p-6 text-center">
      <h1 className="font-display text-4xl font-bold text-primary">{t.appName}</h1>
      <p className="text-muted">{t.home.tagline}</p>

      <div className="flex w-full flex-col gap-3">
        <Link
          to="/host"
          className="rounded-card bg-primary px-4 py-3 font-semibold text-primary-contrast"
        >
          {t.home.hostLink}
        </Link>
        <Link to="/play" className="rounded-card border border-border-strong px-4 py-3 font-semibold">
          {t.home.playLink}
        </Link>
      </div>

      <p className="text-sm text-muted">{t.home.screenHint}</p>
      <ApiStatus />
      <LanguageSwitch />
    </main>
  )
}
