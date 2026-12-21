import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'

// Self-hosted variable fonts (OFL). Each file has unicode-range, so browsers fetch only Latin + Cyrillic.
import '@fontsource-variable/manrope/wght.css'
import '@fontsource-variable/unbounded/wght.css'
import './theme/theme.css'
import { router } from './router'

const rootElement = document.getElementById('root')
if (!rootElement) throw new Error('Root element #root not found')

createRoot(rootElement).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
