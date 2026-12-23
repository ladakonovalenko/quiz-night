import type { z } from 'zod'

import { API_URL } from '../lib/config'

/** Error in the backend format: {"error": {"code", "message"}}. */
/** One invalid field of a 422: `code` is set when it is specific (e.g. password_too_common). */
export interface FieldError {
  field: string
  message: string
  code?: string
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: FieldError[]

  constructor(status: number, code: string, message: string, fields: FieldError[] = []) {
    super(message)
    this.status = status
    this.code = code
    this.fields = fields
  }

  /** The most specific code: a field's own code (translatable) before the general one. */
  get detailCode(): string {
    return this.fields.find((f) => f.code)?.code ?? this.code
  }
}

type Method = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'

// ---------- cookies and CSRF (S-08) ----------
// The host's tokens are httpOnly cookies: this code never sees them. Every request sends
// the cookies (credentials: 'include'); a write also echoes the qn_csrf cookie in a
// header, which a page on another site cannot read, so it cannot forge the request.

const CSRF_COOKIE = 'qn_csrf'

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null
  for (const part of document.cookie.split(';')) {
    const [key, ...rest] = part.trim().split('=')
    if (key === name) return decodeURIComponent(rest.join('='))
  }
  return null
}

function headersFor(method: Method, hasBody: boolean): Record<string, string> {
  const headers: Record<string, string> = {}
  if (hasBody) headers['Content-Type'] = 'application/json'
  if (method !== 'GET') {
    const csrf = readCookie(CSRF_COOKIE)
    if (csrf) headers['X-CSRF-Token'] = csrf
  }
  return headers
}

// ---------- silent refresh (S-07) ----------
// The access cookie lives 15 minutes. When a request comes back 401, refresh once (the
// refresh cookie is rotated) and repeat it. Requests failing together share one refresh.

let refreshing: Promise<boolean> | null = null
const expiredListeners = new Set<() => void>()

/** Called when the refresh fails too: the host has to sign in again. */
export function onSessionExpired(listener: () => void): () => void {
  expiredListeners.add(listener)
  return () => expiredListeners.delete(listener)
}

function refreshOnce(): Promise<boolean> {
  refreshing ??= fetch(`${API_URL}/auth/refresh`, {
    method: 'POST',
    credentials: 'include',
    headers: headersFor('POST', false),
  })
    .then((response) => response.ok)
    .catch(() => false)
    .then((ok) => {
      if (!ok) expiredListeners.forEach((listener) => listener())
      return ok
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

// Sign-in, sign-up, refresh and logout answer 401 for their own reasons (wrong password,
// no session): refreshing would not help. Everything else, /auth/me included, may just
// have an expired access cookie.
const NO_REFRESH = new Set(['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout'])

function mayRefresh(path: string, status: number): boolean {
  return status === 401 && !NO_REFRESH.has(path)
}

async function send(method: Method, path: string, body: unknown): Promise<Response> {
  try {
    return await fetch(`${API_URL}${path}`, {
      method,
      credentials: 'include',
      headers: headersFor(method, body !== undefined),
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'network_error', 'Network error')
  }
}

async function sendWithRefresh(method: Method, path: string, body: unknown): Promise<Response> {
  const response = await send(method, path, body)
  if (!mayRefresh(path, response.status)) return response
  return (await refreshOnce()) ? send(method, path, body) : response
}

/**
 * Calls the API. With `schema` the answer is checked (U-03): a body that does not match
 * is an ApiError `invalid_response` (and a console error), never a silent wrong value.
 */
export async function request<S extends z.ZodType>(
  method: Method,
  path: string,
  options: { body?: unknown; schema: S },
): Promise<z.infer<S>>
export async function request(method: Method, path: string, options?: { body?: unknown }): Promise<void>
export async function request(
  method: Method,
  path: string,
  options: { body?: unknown; schema?: z.ZodType } = {},
): Promise<unknown> {
  const response = await sendWithRefresh(method, path, options.body)
  if (response.status === 204) return undefined
  const data: unknown = await response.json().catch(() => null)
  if (!response.ok) throw toApiError(response.status, data)
  if (!options.schema) return undefined
  const parsed = options.schema.safeParse(data)
  if (parsed.success) return parsed.data
  const details = parsed.error.issues
    .slice(0, 3)
    .map((issue) => `${issue.path.join('.') || '(root)'}: ${issue.message}`)
    .join('; ')
  console.error(`API ${method} ${path}: unexpected response: ${details}`, { body: data })
  throw new ApiError(response.status, 'invalid_response', details)
}

/** GET a file (e.g. the CSV report): the body as a Blob, errors as ApiError. */
export async function requestFile(path: string): Promise<Blob> {
  const response = await sendWithRefresh('GET', path, undefined)
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null)
    throw toApiError(response.status, data)
  }
  return response.blob()
}

function toApiError(status: number, data: unknown): ApiError {
  // Every API error, validation (422) included: {"error": {"code", "message"}}.
  if (data && typeof data === 'object' && 'error' in data) {
    const error = (data as { error: { code: string; message: string; fields?: FieldError[] } }).error
    return new ApiError(status, error.code, error.message, error.fields ?? [])
  }
  // Not from our API (a proxy page, a crash before the app answered).
  return new ApiError(status, 'http_error', `HTTP ${status}`)
}
