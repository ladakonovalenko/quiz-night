import { useEffect, useState } from 'react'
import { RouterProvider } from 'react-router'

import { lang, onLangChange } from './i18n'
import { router } from './router'

/** A language switch re-renders the whole app (the router keeps the current page). */
export function App() {
  const [current, setCurrent] = useState(lang)
  useEffect(() => onLangChange(setCurrent), [])
  return <RouterProvider key={current} router={router} />
}

