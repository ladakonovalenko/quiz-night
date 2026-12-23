import { describeIssues, ServerMessage, type ClientMessageType } from './protocol'
import { backoffDelay, classifyClose, type CloseKind } from './reconnect'
import { addSample, bestOffset, sampleFromMessage, sampleFromPing, type OffsetSample } from './timeSync'

export type ConnectionStatus = 'connecting' | 'open' | 'reconnecting' | 'closed'

/**
 * The socket address, or a function that makes one per connection: the host's ticket
 * works once (S-08), so every (re)connect fetches a new one. A rejection with an HTTP
 * `status` of 401/403/404 ends the connection; any other failure is retried.
 */
export type SocketUrl = string | (() => Promise<string>)

export interface GameSocketOptions {
  url: SocketUrl
  onMessage: (message: ServerMessage) => void
  onStatus: (status: ConnectionStatus) => void
  /** Socket closed for good (bad token, unknown game...). No more retries. */
  onFatal: (kind: Exclude<CloseKind, 'retry'>, code: number, reason: string) => void
  // Injectable for tests.
  createSocket?: (url: string) => WebSocket
  now?: () => number
  pingIntervalMs?: number
  /** No pong within this time = the connection is dead even if the socket still says open. */
  pongTimeoutMs?: number
  /** Where to listen for the browser's online/offline events (null in tests that don't need it). */
  network?: Pick<Window, 'addEventListener' | 'removeEventListener'> | null
  /** Client-side send limit; keep it below the server's 5 messages/second. */
  maxMessagesPerSecond?: number
}

/**
 * A WebSocket that reconnects by itself and keeps the server clock offset.
 * React code never touches the raw WebSocket: it only gets messages and a status.
 */
export class GameSocket {
  private socket: WebSocket | null = null
  private attempt = 0
  private stopped = false
  private retryTimer: ReturnType<typeof setTimeout> | null = null
  private pingTimer: ReturnType<typeof setInterval> | null = null
  private pingSentAt: number | null = null
  private samples: OffsetSample[] = []
  // Outgoing throttle: a token bucket like the server's, plus a queue for extra clicks.
  private tokens = 0
  private tokensAt = 0
  private queue: string[] = []
  private flushTimer: ReturnType<typeof setTimeout> | null = null
  private pongTimer: ReturnType<typeof setTimeout> | null = null
  private readonly options: Required<Omit<GameSocketOptions, 'createSocket' | 'network'>> &
    Pick<GameSocketOptions, 'createSocket' | 'network'>

  constructor(options: GameSocketOptions) {
    this.options = {
      now: Date.now,
      pingIntervalMs: 15_000,
      pongTimeoutMs: 5_000,
      maxMessagesPerSecond: 4,
      network: typeof window === 'undefined' ? null : window,
      ...options,
    }
    this.tokens = this.options.maxMessagesPerSecond
    this.tokensAt = this.options.now()
  }

  /** Milliseconds to add to Date.now() to get the server's time. */
  get clockOffset(): number {
    return bestOffset(this.samples)
  }

  connect(): void {
    this.stopped = false
    this.options.network?.addEventListener('offline', this.onOffline)
    this.options.network?.addEventListener('online', this.onOnline)
    this.open()
  }

  close(): void {
    this.stopped = true
    this.options.network?.removeEventListener('offline', this.onOffline)
    this.options.network?.removeEventListener('online', this.onOnline)
    this.clearTimers()
    this.socket?.close(1000, 'client closed')
    this.socket = null
  }

  /**
   * Sends now, or a moment later if the user clicks faster than the server allows.
   * Returns false only when there is no open connection.
   */
  send(type: ClientMessageType, payload: Record<string, unknown> = {}): boolean {
    if (this.socket?.readyState !== WebSocket.OPEN) return false
    this.queue.push(JSON.stringify({ type, payload }))
    this.flush()
    return true
  }

  // ---------- internals ----------

  private refill(): void {
    const now = this.options.now()
    const rate = this.options.maxMessagesPerSecond
    this.tokens = Math.min(rate, this.tokens + ((now - this.tokensAt) / 1000) * rate)
    this.tokensAt = now
  }

  private flush(): void {
    this.flushTimer = null
    this.refill()
    while (this.queue.length > 0 && this.tokens >= 1) {
      if (this.socket?.readyState !== WebSocket.OPEN) {
        this.queue = [] // stale clicks must not be replayed after a reconnect
        return
      }
      this.socket.send(this.queue.shift()!)
      this.tokens -= 1
    }
    if (this.queue.length > 0 && this.flushTimer === null) {
      const waitMs = ((1 - this.tokens) / this.options.maxMessagesPerSecond) * 1000
      this.flushTimer = setTimeout(() => this.flush(), Math.ceil(waitMs))
    }
  }

  private open(): void {
    this.options.onStatus(this.attempt === 0 ? 'connecting' : 'reconnecting')
    const url = this.options.url
    if (typeof url === 'string') {
      this.openSocket(url)
      return
    }
    url().then(
      (resolved) => {
        if (!this.stopped) this.openSocket(resolved)
      },
      (error: unknown) => this.urlFailed(error),
    )
  }

  /** The ticket request failed: a refusal ends it, anything else is retried with backoff. */
  private urlFailed(error: unknown): void {
    if (this.stopped) return
    const status = (error as { status?: unknown } | null)?.status
    const refused: Record<number, number> = { 401: 4401, 403: 4403, 404: 4404 }
    if (typeof status === 'number' && status in refused) {
      const code = refused[status]!
      this.stopped = true
      this.options.onStatus('closed')
      this.options.onFatal(code === 4401 ? 'unauthorized' : 'fatal', code, String(error))
      return
    }
    const delay = backoffDelay(this.attempt)
    this.attempt += 1
    this.options.onStatus('reconnecting')
    this.retryTimer = setTimeout(() => this.open(), delay)
  }

  private openSocket(url: string): void {
    const socket = this.options.createSocket ? this.options.createSocket(url) : new WebSocket(url)
    this.socket = socket

    socket.onopen = () => {
      this.attempt = 0
      this.options.onStatus('open')
      this.ping()
      this.pingTimer = setInterval(() => this.ping(), this.options.pingIntervalMs)
    }

    socket.onmessage = (event: MessageEvent) => {
      const message = parseServerMessage(String(event.data))
      this.trackClock(message)
      if (message.type !== 'pong') this.options.onMessage(message)
    }

    socket.onclose = (event: CloseEvent) => this.closed(socket, event.code, event.reason)
  }

  private closed(socket: WebSocket, code: number, reason: string): void {
    this.clearTimers()
    if (this.socket !== socket || this.stopped) return
    this.socket = null

    const kind = classifyClose(code)
      if (kind !== 'retry') {
        this.stopped = true
        this.options.onStatus('closed')
      this.options.onFatal(kind, code, reason)
      return
    }
    const delay = backoffDelay(this.attempt)
    this.attempt += 1
    this.options.onStatus('reconnecting')
    this.retryTimer = setTimeout(() => this.open(), delay)
  }

  /**
   * A dropped Wi-Fi often closes nothing: the socket stays "open" and messages vanish.
   * Give it up right away (as if it had closed with 1006) and reconnect.
   */
  private drop(): void {
    const socket = this.socket
    if (!socket) return
    socket.onclose = null
    socket.onmessage = null
    socket.close()
    this.closed(socket, 1006, 'connection lost')
  }

  private readonly onOffline = (): void => this.drop()

  /** Back online: don't wait for the backoff timer. */
  private readonly onOnline = (): void => {
    if (this.stopped || this.socket || this.retryTimer === null) return
    clearTimeout(this.retryTimer)
    this.retryTimer = null
    this.open()
  }

  private ping(): void {
    this.pingSentAt = this.options.now()
    if (!this.send('ping')) return
    if (this.pongTimer) clearTimeout(this.pongTimer)
    this.pongTimer = setTimeout(() => this.drop(), this.options.pongTimeoutMs)
  }

  private trackClock(message: ServerMessage): void {
    const receivedAt = this.options.now()
    if (message.type === 'pong' && this.pingSentAt !== null) {
      const sample = sampleFromPing(this.pingSentAt, receivedAt, message.payload.server_now)
      this.samples = addSample(this.samples, sample)
      this.pingSentAt = null
      if (this.pongTimer) clearTimeout(this.pongTimer)
      this.pongTimer = null
    } else if (message.type === 'snapshot' || message.type === 'question_started') {
      // Rough sample until the first pong arrives.
      const sample = sampleFromMessage(receivedAt, message.payload.server_now)
      this.samples = addSample(this.samples, sample)
    }
  }

  private clearTimers(): void {
    if (this.pingTimer) clearInterval(this.pingTimer)
    if (this.retryTimer) clearTimeout(this.retryTimer)
    if (this.flushTimer) clearTimeout(this.flushTimer)
    if (this.pongTimer) clearTimeout(this.pongTimer)
    this.pongTimer = null
    this.pingTimer = null
    this.retryTimer = null
    this.flushTimer = null
    this.queue = []
  }
}

/**
 * The edge of the app (U-03): a frame is checked against the protocol once, here. One that
 * does not match (another server version, a proxy page) becomes an `error` message the game
 * shows, and the details go to the console, instead of a crash deep in the UI.
 */
export function parseServerMessage(raw: string): ServerMessage {
  let data: unknown
  try {
    data = JSON.parse(raw)
  } catch {
    console.error('Game socket: a frame that is not JSON', { raw: raw.slice(0, 200) })
    return invalid('not JSON')
  }
  const parsed = ServerMessage.safeParse(data)
  if (parsed.success) return parsed.data
  const type = (data as { type?: unknown } | null)?.type
  const details = describeIssues(parsed.error)
  console.error(`Game socket: unexpected "${String(type)}" message: ${details}`, { message: data })
  return invalid(`${String(type)}: ${details}`)
}

function invalid(details: string): ServerMessage {
  return { type: 'error', payload: { code: 'invalid_server_message', message: details } }
}
