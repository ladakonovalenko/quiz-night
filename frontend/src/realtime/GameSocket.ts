import type { ClientMessageType, ServerMessage } from './protocol'
import { backoffDelay, classifyClose, type CloseKind } from './reconnect'
import { addSample, bestOffset, sampleFromMessage, sampleFromPing, type OffsetSample } from './timeSync'

export type ConnectionStatus = 'connecting' | 'open' | 'reconnecting' | 'closed'

export interface GameSocketOptions {
  url: string
  onMessage: (message: ServerMessage) => void
  onStatus: (status: ConnectionStatus) => void
  /** Socket closed for good (bad token, unknown game...). No more retries. */
  onFatal: (kind: Exclude<CloseKind, 'retry'>, code: number, reason: string) => void
  // Injectable for tests.
  createSocket?: (url: string) => WebSocket
  now?: () => number
  pingIntervalMs?: number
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
  private readonly options: Required<Omit<GameSocketOptions, 'createSocket'>> &
    Pick<GameSocketOptions, 'createSocket'>

  constructor(options: GameSocketOptions) {
    this.options = { now: Date.now, pingIntervalMs: 15_000, maxMessagesPerSecond: 4, ...options }
    this.tokens = this.options.maxMessagesPerSecond
    this.tokensAt = this.options.now()
  }

  /** Milliseconds to add to Date.now() to get the server's time. */
  get clockOffset(): number {
    return bestOffset(this.samples)
  }

  connect(): void {
    this.stopped = false
    this.open()
  }

  close(): void {
    this.stopped = true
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
    const socket = this.options.createSocket
      ? this.options.createSocket(this.options.url)
      : new WebSocket(this.options.url)
    this.socket = socket

    socket.onopen = () => {
      this.attempt = 0
      this.options.onStatus('open')
      this.ping()
      this.pingTimer = setInterval(() => this.ping(), this.options.pingIntervalMs)
    }

    socket.onmessage = (event: MessageEvent) => {
      const message = JSON.parse(String(event.data)) as ServerMessage
      this.trackClock(message)
      if (message.type !== 'pong') this.options.onMessage(message)
    }

    socket.onclose = (event: CloseEvent) => {
      this.clearTimers()
      if (this.socket !== socket || this.stopped) return
      this.socket = null

      const kind = classifyClose(event.code)
      if (kind !== 'retry') {
        this.stopped = true
        this.options.onStatus('closed')
        this.options.onFatal(kind, event.code, event.reason)
        return
      }
      const delay = backoffDelay(this.attempt)
      this.attempt += 1
      this.options.onStatus('reconnecting')
      this.retryTimer = setTimeout(() => this.open(), delay)
    }
  }

  private ping(): void {
    this.pingSentAt = this.options.now()
    this.send('ping')
  }

  private trackClock(message: ServerMessage): void {
    const receivedAt = this.options.now()
    if (message.type === 'pong' && this.pingSentAt !== null) {
      const sample = sampleFromPing(this.pingSentAt, receivedAt, message.payload.server_now)
      this.samples = addSample(this.samples, sample)
      this.pingSentAt = null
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
    this.pingTimer = null
    this.retryTimer = null
    this.flushTimer = null
    this.queue = []
  }
}
