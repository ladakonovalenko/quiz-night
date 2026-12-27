import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

// Self-hosted variable fonts (OFL). Each file has unicode-range, so browsers fetch only Latin + Cyrillic.
import '@fontsource-variable/manrope/wght.css'
import '@fontsource-variable/unbounded/wght.css'
// Accent word (italic serif) and the small monospace labels of the design (D-78).
import '@fontsource/playfair-display/700-italic.css'
import '@fontsource/jetbrains-mono/500.css'
import './theme/theme.css'
import './theme/effects.css'
import { App } from './App'
import { detectLang, setLang } from './i18n'
import { initSentry, reportError } from './lib/sentry'
import { savedLang } from './lib/storage'
import { initTheme } from './lib/theme'

setLang(detectLang(savedLang.get(), navigator.languages ?? [navigator.language]))
initTheme()

const rootElement = document.getElementById('root')
if (!rootElement) throw new Error('Root element #root not found')

// Sentry only when the server put its <meta> into the page (SENTRY_FRONTEND_DSN);
// otherwise nothing is downloaded. Errors before it is ready are still logged.
void initSentry().catch((error: unknown) => console.warn('Sentry:', error))

createRoot(rootElement, {
  onUncaughtError: (error) => {
    reportError(error)
    console.error(error)
  },
  onRecoverableError: (error) => {
    reportError(error)
    console.warn(error)
  },
}).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

// PWA: the service worker keeps the app shell, so the app opens without a network
// (public/sw.js). Only in a production build: in development Vite serves changing files.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch((error: unknown) => console.warn('Service worker:', error))
  })
}
