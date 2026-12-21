import { useEffect, useState } from 'react'

import { lang, LANGS, onLangChange, setLang, t } from '../i18n'
import { savedLang } from '../lib/storage'

const LABELS = { uk: 'UK', en: 'EN' } as const

/** UK · EN. Each label is in its own language for screen readers (lang attribute). */
export function LanguageSwitch() {
  const [current, setCurrent] = useState(lang)
  useEffect(() => onLangChange(setCurrent), [])

  return (
    <div role="group" aria-label={t.common.langLabel} className="inline-flex rounded-full border border-border-strong p-0.5 text-xs font-bold">
      {LANGS.map((l) => (
        <button
          key={l}
          type="button"
          lang={l}
          aria-pressed={current === l}
          onClick={() => {
            savedLang.set(l)
            setLang(l)
          }}
          className={`min-h-8 min-w-10 rounded-full px-2 ${current === l ? 'bg-primary text-primary-contrast' : 'text-muted hover:text-text'}`}
        >
          {LABELS[l]}
        </button>
      ))}
    </div>
  )
}
