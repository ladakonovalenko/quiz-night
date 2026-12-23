import { useEffect, useState } from 'react'

import { t } from '../i18n'

/**
 * A strip at the top when the browser has no network. With the service worker the app
 * itself opens offline (PWA); this says why nothing loads, until the network is back.
 */
export function OfflineBanner() {
  const [online, setOnline] = useState(() => (typeof navigator === 'undefined' ? true : navigator.onLine))
  useEffect(() => {
    const up = () => setOnline(true)
    const down = () => setOnline(false)
    window.addEventListener('online', up)
    window.addEventListener('offline', down)
    return () => {
      window.removeEventListener('online', up)
      window.removeEventListener('offline', down)
    }
  }, [])
  if (online) return null
  return (
    <div role="status" className="sticky top-0 z-50 bg-danger px-4 py-2 text-center text-sm font-semibold text-bg">
      {t.common.offline}
    </div>
  )
}
