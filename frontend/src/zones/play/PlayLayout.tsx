import { Outlet } from 'react-router'

import { LanguageSwitch } from '../../components/LanguageSwitch'
import { ThemeSwitch } from '../../components/ThemeSwitch'
import { t } from '../../i18n'

/** Team zone: mobile-first, narrow column. */
export function PlayLayout() {
  return (
    <div className="backdrop min-h-dvh">
      <div className="mx-auto flex min-h-dvh max-w-md flex-col px-5 pt-5 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
        <div className="flex items-center justify-between gap-3">
          <span className="font-display text-base font-extrabold text-primary-text">{t.appName}</span>
          <div className="flex items-center gap-2">
            <ThemeSwitch />
            <LanguageSwitch />
          </div>
        </div>
        <Outlet />
      </div>
    </div>
  )
}
