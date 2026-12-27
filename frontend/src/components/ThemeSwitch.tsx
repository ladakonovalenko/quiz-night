import { useEffect, useState } from 'react'

import { t } from '../i18n'
import { chooseTheme, onThemeChange, theme, THEMES, type Theme } from '../lib/theme'

/** The three colours each theme is recognised by: background, main accent, second accent. */
const SWATCH: Record<Theme, [string, string, string]> = {
  savanna: ['#1a0f08', '#f2b54a', '#ff8c6b'],
  sand: ['#fff1e6', '#e8a21a', '#7a5a45'],
  club: ['#020b14', '#ffb703', '#8ecae6'],
}

/** Savanna · Sand · Night club. A round swatch per theme; the name is its accessible label. */
export function ThemeSwitch() {
  const [current, setCurrent] = useState(theme)
  useEffect(() => onThemeChange(setCurrent), [])

  return (
    <div role="group" aria-label={t.common.themeLabel} className="inline-flex gap-1 rounded-full border border-border-strong p-1">
      {THEMES.map((name) => {
        const [bg, main, second] = SWATCH[name]
        return (
          <button
            key={name}
            type="button"
            aria-pressed={current === name}
            aria-label={t.common.themes[name]}
            title={t.common.themes[name]}
            onClick={() => chooseTheme(name)}
            className={`flex size-8 items-center justify-center rounded-full transition ${current === name ? 'ring-2 ring-primary' : 'opacity-75 hover:opacity-100'}`}
          >
            <span
              aria-hidden="true"
              className="size-6 rounded-full border border-black/20"
              style={{ background: `conic-gradient(${main} 0 50%, ${second} 50% 75%, ${bg} 75%)` }}
            />
          </button>
        )
      })}
    </div>
  )
}
