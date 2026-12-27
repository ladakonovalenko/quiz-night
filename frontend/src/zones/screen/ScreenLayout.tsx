import { useEffect, useState, type CSSProperties } from 'react'
import { Outlet } from 'react-router'

import { lang, setLang, t } from '../../i18n'
import { savedLang, screenFormat } from '../../lib/storage'
import { chooseTheme, nextTheme, theme } from '../../lib/theme'
import { FORMAT_STYLE, initialFormat, nextFormat, type ScreenFormat } from './format'

/**
 * Projector zone: full viewport, content kept inside a 16:9 frame.
 * The format (Projector / TV / Hall) sets --s, which every vh text size is multiplied by.
 * F switches the format on the screen itself, L the language, T the colour theme.
 */
export function ScreenLayout() {
  const [format, setFormat] = useState<ScreenFormat>(() => initialFormat(window.location.hash, screenFormat.get()))
  const [announce, setAnnounce] = useState(false)

  useEffect(() => {
    screenFormat.set(format)
  }, [format])

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      if (event.code === 'KeyF') {
        setFormat((f) => nextFormat(f))
        setAnnounce(true)
      } else if (event.code === 'KeyL') {
        // The projector has no buttons to tap: L switches the language of the room screen.
        const next = lang === 'uk' ? 'en' : 'uk'
        savedLang.set(next)
        setLang(next)
      } else if (event.code === 'KeyT') {
        chooseTheme(nextTheme(theme))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    if (!announce) return
    const timer = window.setTimeout(() => setAnnounce(false), 2500)
    return () => window.clearTimeout(timer)
  }, [announce, format])

  const { scale, pad } = FORMAT_STYLE[format]
  return (
    <div className="flex h-screen w-screen items-center justify-center overflow-hidden bg-black">
      <div
        data-format={format}
        style={{ '--s': scale, padding: `${pad}vh` } as CSSProperties}
        className="backdrop relative flex aspect-video max-h-full w-full max-w-[calc(100vh*16/9)] flex-col items-center justify-center overflow-hidden bg-bg"
      >
        <Outlet />
        <p
          role="status"
          className={`absolute bottom-[2vh] left-1/2 -translate-x-1/2 rounded-full bg-surface-raised px-[2vh] py-[0.8vh] text-[2vh] transition-opacity ${
            announce ? 'opacity-100' : 'opacity-0'
          }`}
        >
          {t.screen.format(t.screen.formats[format])}
        </p>
      </div>
    </div>
  )
}
