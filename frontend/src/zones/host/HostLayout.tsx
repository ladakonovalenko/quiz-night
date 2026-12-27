import { Link, Outlet } from 'react-router'

import { useAuth } from '../../auth/context'
import { LanguageSwitch } from '../../components/LanguageSwitch'
import { ThemeSwitch } from '../../components/ThemeSwitch'
import { t } from '../../i18n'

/** The zone of the person running the game: laptop-first layout. */
export function HostLayout() {
  const { host, signOut } = useAuth()
  return (
    <div className="backdrop min-h-screen">
      <header className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-5 md:px-10">
        <Link to="/host" className="font-display text-xl font-extrabold text-primary-text">
          {t.appName}
        </Link>
        {host && (
          <nav aria-label={t.host.navLabel} className="glow-panel order-last flex gap-1 rounded-full bg-deep p-1.5 md:order-none">
            <Link to="/host#quizzes" className="rounded-full bg-deep-text px-4 py-2 text-sm font-bold text-deep">
              {t.host.nav.quizzes}
            </Link>
            <Link to="/host#games" className="rounded-full px-4 py-2 text-sm font-bold text-deep-muted hover:text-deep-text">
              {t.host.nav.games}
            </Link>
          </nav>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <ThemeSwitch />
          <LanguageSwitch />
          {host && (
            <div className="flex items-center gap-3 text-sm">
              <span className="flex items-center gap-2 font-bold">
                <span aria-hidden="true" className="flex size-9 items-center justify-center rounded-full bg-accent font-extrabold text-bg">
                  {host.display_name.slice(0, 1).toUpperCase()}
                </span>
                <span>{host.display_name}</span>
              </span>
              <button type="button" className="text-muted hover:text-text" onClick={() => void signOut()}>
                {t.auth.logout}
              </button>
            </div>
          )}
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 pb-12 md:px-10">
        <Outlet />
      </main>
    </div>
  )
}
