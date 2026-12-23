import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

// Self-hosted variable fonts (OFL). Each file has unicode-range, so browsers fetch only Latin + Cyrillic.
import '@fontsource-variable/manrope/wght.css'
import '@fontsource-variable/unbounded/wght.css'
import './theme/theme.css'
import { App } from './App'
import { detectLang, setLang } from './i18n'
import { savedLang } from './lib/storage'

setLang(detectLang(savedLang.get(), navigator.languages ?? [navigator.language]))

const rootElement = document.getElementById('root')
if (!rootElement) throw new Error('Root element #root not found')

createRoot(rootElement).render(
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
