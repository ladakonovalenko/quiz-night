import { API_URL } from '../lib/config'

/** Error in the backend format: {"error": {"code", "message"}}. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

type Method = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'

export async function request<T>(
  method: Method,
  path: string,
  options: { body?: unknown; token?: string | null } = {},
): Promise<T> {
  const headers: Record<string, string> = {}
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (options.token) headers.Authorization = `Bearer ${options.token}`

  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch {
    throw new ApiError(0, 'network_error', 'Network error')
  }

  if (response.status === 204) return undefined as T
  const data: unknown = await response.json().catch(() => null)

  if (!response.ok) {
    throw toApiError(response.status, data)
  }
  return data as T
}

function toApiError(status: number, data: unknown): ApiError {
  // Every API error, validation (422) included: {"error": {"code", "message"}}.
  if (data && typeof data === 'object' && 'error' in data) {
    const error = (data as { error: { code: string; message: string } }).error
    return new ApiError(status, error.code, error.message)
  }
  // Not from our API (a proxy page, a crash before the app answered).
  return new ApiError(status, 'http_error', `HTTP ${status}`)
}
