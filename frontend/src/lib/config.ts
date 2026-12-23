import { apiBase, normalizeBaseUrl, webSocketBase } from './urls'

// Vite inlines import.meta.env.VITE_* at build time.
// Default: the API on the page's own site under /api (S-08), proxied by Vite in development
// and served by the same server in production. A full address (http://192.168.1.20:8000)
// points the app at an API on another host instead.
export const API_URL = apiBase(normalizeBaseUrl(import.meta.env.VITE_API_URL, '/api'))
const PAGE_ORIGIN = typeof window === 'undefined' ? 'http://localhost:5173' : window.location.origin
export const WS_URL = webSocketBase(API_URL, PAGE_ORIGIN)
