import { normalizeBaseUrl, toWebSocketUrl } from './urls'

// Vite inlines import.meta.env.VITE_* at build time.
export const API_URL = normalizeBaseUrl(import.meta.env.VITE_API_URL, 'http://localhost:8000')
export const WS_URL = toWebSocketUrl(API_URL)
