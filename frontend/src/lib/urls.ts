// Pure URL helpers: no React, no globals, easy to test.

/** Returns a base URL without trailing slashes, or the fallback if the value is empty. */
export function normalizeBaseUrl(raw: string | undefined, fallback: string): string {
  const value = raw?.trim() || fallback
  return value.replace(/\/+$/, '')
}

/** Turns an http(s) API address into the matching ws(s) address. */
export function toWebSocketUrl(httpUrl: string): string {
  const url = new URL(httpUrl)

  if (url.protocol === 'http:') {
    url.protocol = 'ws:'
  } else if (url.protocol === 'https:') {
    url.protocol = 'wss:'
  } else {
    throw new Error(`Unsupported protocol: ${url.protocol}`)
  }

  return url.toString().replace(/\/+$/, '')
}

/**
 * The API base the browser uses: always under /api. On the app's own site that is plain
 * "/api"; an absolute address (an API on another host, a phone on the LAN) gets /api added,
 * so the refresh cookie (Path=/api/auth/) is sent with refresh and logout.
 */
export function apiBase(raw: string): string {
  if (!/^https?:\/\//.test(raw) || raw.endsWith('/api')) return raw
  return `${raw}/api`
}

/**
 * Where game sockets go. The API is normally reached on the page's own site under /api
 * (S-08: first-party cookies), and the socket then goes to the same host. An absolute
 * API address (an API on another host, a phone on the LAN) keeps that host.
 */
export function webSocketBase(apiUrl: string, pageOrigin: string): string {
  if (/^https?:\/\//.test(apiUrl)) return toWebSocketUrl(apiUrl.replace(/\/api$/, ''))
  return toWebSocketUrl(pageOrigin)
}

/** The host's one-time ticket (POST /auth/ws-ticket); teams and screens keep their tokens. */
export type SocketCredentials = { ticket: string } | { team_token: string } | { screen_token: string }

/** ws://api/ws/games/K7MP4Q?team_token=... */
export function gameSocketUrl(wsBase: string, code: string, credentials: SocketCredentials): string {
  const params = new URLSearchParams(credentials as Record<string, string>)
  return `${wsBase}/ws/games/${encodeURIComponent(code)}?${params.toString()}`
}

/**
 * Link for the projector. The token goes into the #fragment: browsers never send
 * the fragment to a server, so it does not end up in hosting logs.
 */
export function screenLink(origin: string, code: string, screenToken: string, format?: string): string {
  const base = `${origin}/screen/${code}#t=${encodeURIComponent(screenToken)}`
  return format ? `${base}&f=${encodeURIComponent(format)}` : base
}

export function readScreenToken(hash: string): string | null {
  const params = new URLSearchParams(hash.replace(/^#/, ''))
  return params.get('t')
}

/** Link the QR code points to: the join page with the code filled in. */
export function joinLink(origin: string, code: string): string {
  return `${origin}/play/${code}`
}

/** "  k7mp4q " -> "K7MP4Q" */
export function cleanGameCode(raw: string): string {
  return raw.replace(/\s+/g, '').toUpperCase()
}
