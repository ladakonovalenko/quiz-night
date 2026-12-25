// Sentry in the browser, off unless the server turns it on.
//
// The server (backend/common/spa.py) writes <meta name="quiz-sentry" content='{dsn,
// release, environment}'> into index.html when SENTRY_FRONTEND_DSN is set. Without it,
// @sentry/react is never downloaded (a dynamic import). With it, every event is scrubbed:
// tokens and tickets in URLs, the projector's #t= fragment, cookies, headers, the user.
import type { Breadcrumb, ErrorEvent, EventHint } from '@sentry/react'
import { z } from 'zod'

const Config = z.object({
  dsn: z.string().startsWith('https://'),
  release: z.string().min(1),
  environment: z.string().min(1),
})
export type SentryConfig = z.infer<typeof Config>

type SentryModule = typeof import('@sentry/react')
let loaded: SentryModule | null = null

export function readSentryConfig(doc: Document = document): SentryConfig | null {
  const content = doc.querySelector<HTMLMetaElement>('meta[name="quiz-sentry"]')?.content
  if (!content) return null
  try {
    const parsed = Config.safeParse(JSON.parse(content))
    return parsed.success ? parsed.data : null
  } catch {
    return null
  }
}

export async function initSentry(): Promise<boolean> {
  const config = readSentryConfig()
  if (!config) return false
  const sentry = await import('@sentry/react')
  sentry.init({
    dsn: config.dsn,
    release: config.release,
    environment: config.environment,
    sendDefaultPii: false,
    tracesSampleRate: 0,
    beforeSend: scrubEvent,
    beforeBreadcrumb: scrubBreadcrumb,
  })
  loaded = sentry
  return true
}

/** For React's onUncaughtError / onRecoverableError; does nothing while Sentry is off. */
export function reportError(error: unknown): void {
  loaded?.captureException(error)
}

const SECRET_PARAMS = /((?:^|[?&])(?:token|team_token|screen_token|ticket)=)[^&#\s]*/g

/** Query tokens and tickets → ***, and the whole #fragment (the projector's #t=token). */
export function scrubUrl(url: string): string {
  const masked = url.replace(SECRET_PARAMS, '$1***')
  const hash = masked.indexOf('#')
  return hash === -1 ? masked : `${masked.slice(0, hash)}#***`
}

/** Text that may contain URLs (messages, exception values). */
function scrubText(text: string): string {
  return text
    .replace(/((?:token|team_token|screen_token|ticket)=)[^&#\s"']*/g, '$1***')
    .replace(/#t=[^\s"']*/g, '#***')
}

export function scrubEvent(event: ErrorEvent, _hint?: EventHint): ErrorEvent {
  const request = event.request
  if (request) {
    delete request.cookies
    if (request.headers) {
      request.headers = Object.fromEntries(
        Object.entries(request.headers).filter(([name]) => name.toLowerCase() === 'user-agent'),
      )
    }
    if (request.url) request.url = scrubUrl(request.url)
    if (typeof request.query_string === 'string') request.query_string = scrubText(request.query_string)
  }
  delete event.user
  if (event.message) event.message = scrubText(event.message)
  for (const exception of event.exception?.values ?? []) {
    if (exception.value) exception.value = scrubText(exception.value)
  }
  for (const crumb of event.breadcrumbs ?? []) scrubBreadcrumb(crumb)
  return event
}

export function scrubBreadcrumb(crumb: Breadcrumb): Breadcrumb {
  if (crumb.message) crumb.message = scrubText(crumb.message)
  if (crumb.data) {
    for (const [key, value] of Object.entries(crumb.data)) {
      if (typeof value === 'string') crumb.data[key] = scrubText(value)
    }
  }
  return crumb
}
