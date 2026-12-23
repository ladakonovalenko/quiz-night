import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { GameSocket, type ConnectionStatus } from './GameSocket'
import type { ServerMessage } from './protocol'

/** A fake WebSocket the test controls by hand. */
class FakeSocket {
  static instances: FakeSocket[] = []
  readyState = 0 // CONNECTING
  sent: string[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number; reason: string }) => void) | null = null

  url: string

  constructor(url: string) {
    this.url = url
    FakeSocket.instances.push(this)
  }

  send(data: string) {
    this.sent.push(data)
  }

  close() {
    this.readyState = 3
  }

  // helpers for the test
  serverOpens() {
    this.readyState = 1
    this.onopen?.()
  }

  serverSends(message: ServerMessage) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }

  serverCloses(code: number, reason = '') {
    this.readyState = 3
    this.onclose?.({ code, reason })
  }
}

function makeSocket(now = () => Date.now(), network: EventTarget | null = null) {
  const statuses: ConnectionStatus[] = []
  const messages: ServerMessage[] = []
  const fatal: { kind: string; code: number }[] = []
  const socket = new GameSocket({
    url: 'ws://test/ws/games/ABC',
    onMessage: (m) => messages.push(m),
    onStatus: (s) => statuses.push(s),
    onFatal: (kind, code) => fatal.push({ kind, code }),
    createSocket: (url) => new FakeSocket(url) as unknown as WebSocket,
    now,
    network,
  })
  return { socket, statuses, messages, fatal }
}

const latest = () => FakeSocket.instances.at(-1)!

beforeEach(() => {
  FakeSocket.instances = []
  vi.useFakeTimers()
  vi.spyOn(Math, 'random').mockReturnValue(0) // no jitter: predictable delays
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('GameSocket', () => {
  it('connects, pings on open and passes messages through', () => {
    const { socket, statuses, messages } = makeSocket()
    socket.connect()
    latest().serverOpens()

    expect(statuses).toEqual(['connecting', 'open'])
    expect(JSON.parse(latest().sent[0]!)).toEqual({ type: 'ping', payload: {} })

    latest().serverSends({ type: 'answers_count', payload: { submitted: 1, total: 3 } })
    expect(messages).toHaveLength(1)
  })

  it('reconnects with growing delays after network drops', () => {
    const { socket, statuses } = makeSocket()
    socket.connect()
    latest().serverOpens()

    latest().serverCloses(1006)
    expect(statuses.at(-1)).toBe('reconnecting')
    expect(FakeSocket.instances).toHaveLength(1)

    vi.advanceTimersByTime(499)
    expect(FakeSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1) // 500 ms: second attempt
    expect(FakeSocket.instances).toHaveLength(2)

    latest().serverCloses(1006) // fails again before opening
    vi.advanceTimersByTime(999)
    expect(FakeSocket.instances).toHaveLength(2)
    vi.advanceTimersByTime(1) // 1000 ms: third attempt
    expect(FakeSocket.instances).toHaveLength(3)

    latest().serverOpens() // back online: the delay resets
    expect(statuses.at(-1)).toBe('open')
    latest().serverCloses(1006)
    vi.advanceTimersByTime(500)
    expect(FakeSocket.instances).toHaveLength(4)
  })

  it('stops for good on an invalid token', () => {
    const { socket, statuses, fatal } = makeSocket()
    socket.connect()
    latest().serverCloses(4401, 'Invalid team token')

    vi.advanceTimersByTime(60_000)
    expect(FakeSocket.instances).toHaveLength(1)
    expect(statuses.at(-1)).toBe('closed')
    expect(fatal).toEqual([{ kind: 'unauthorized', code: 4401 }])
  })

  it('does not reconnect after close() is called', () => {
    const { socket } = makeSocket()
    socket.connect()
    latest().serverOpens()
    socket.close()
    latest().serverCloses(1000)

    vi.advanceTimersByTime(60_000)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('estimates the clock offset from ping/pong', () => {
    let now = 1_000
    const { socket } = makeSocket(() => now)
    socket.connect()
    latest().serverOpens() // ping sent at 1000
    now = 1_100 // pong arrives 100 ms later; server said 6_050
    latest().serverSends({ type: 'pong', payload: { server_now: 6_050 } })

    expect(socket.clockOffset).toBe(5_000)
  })

  it('send() returns false while disconnected', () => {
    const { socket } = makeSocket()
    socket.connect()
    expect(socket.send('ping')).toBe(false)
  })
})

describe('GameSocket outgoing throttle', () => {
  it('sends a burst of 4 at once and queues the rest instead of dropping them', () => {
    const { socket } = makeSocket()
    socket.connect()
    latest().serverOpens() // the opening ping uses 1 of 4 tokens
    const sent = () => latest().sent.length

    for (let i = 0; i < 6; i++) expect(socket.send('host:judge', { team_ids: [i], is_correct: true })).toBe(true)
    expect(sent()).toBe(4) // ping + 3 judges right away

    vi.advanceTimersByTime(250) // one token per 250 ms
    expect(sent()).toBe(5)
    vi.advanceTimersByTime(250)
    expect(sent()).toBe(6)
    vi.advanceTimersByTime(250)
    expect(sent()).toBe(7) // all 6 judges delivered, in order
    const judged = latest().sent.slice(1).map((raw) => JSON.parse(raw).payload.team_ids[0])
    expect(judged).toEqual([0, 1, 2, 3, 4, 5])
  })

  it('never sends more than 4 messages in any second', () => {
    const { socket } = makeSocket()
    socket.connect()
    latest().serverOpens()
    for (let i = 0; i < 20; i++) socket.send('ping')

    for (let second = 0; second < 5; second++) {
      const before = latest().sent.length
      vi.advanceTimersByTime(1000)
      expect(latest().sent.length - before).toBeLessThanOrEqual(4)
    }
  })

  it('drops queued clicks when the connection is lost', () => {
    const { socket } = makeSocket()
    socket.connect()
    latest().serverOpens()
    for (let i = 0; i < 10; i++) socket.send('host:next')
    const first = latest()
    const sentBeforeDrop = first.sent.length

    first.serverCloses(1006)
    vi.advanceTimersByTime(10_000)
    expect(first.sent.length).toBe(sentBeforeDrop) // nothing replayed into a dead socket
  })
})

describe('GameSocket: a connection that dies silently', () => {
  it('gives up a socket that does not answer the ping and reconnects', () => {
    const { socket, statuses } = makeSocket()
    socket.connect()
    latest().serverOpens()
    const first = latest()

    vi.advanceTimersByTime(4_999)
    expect(FakeSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1) // 5 s without a pong
    expect(first.readyState).toBe(3)
    expect(statuses.at(-1)).toBe('reconnecting')

    vi.advanceTimersByTime(1_000) // first backoff step
    expect(FakeSocket.instances).toHaveLength(2)
    socket.close()
  })

  it('keeps a socket that answers', () => {
    const { socket } = makeSocket()
    socket.connect()
    latest().serverOpens()
    latest().serverSends({ type: 'pong', payload: { server_now: Date.now() } })
    vi.advanceTimersByTime(14_000)
    expect(FakeSocket.instances).toHaveLength(1)
    socket.close()
  })

  it('drops at once when the browser goes offline and retries at once when it is back', () => {
    const window = new EventTarget()
    const { socket, statuses } = makeSocket(undefined, window)
    socket.connect()
    latest().serverOpens()

    window.dispatchEvent(new Event('offline'))
    expect(statuses.at(-1)).toBe('reconnecting')
    expect(FakeSocket.instances).toHaveLength(1) // waiting for the backoff timer

    window.dispatchEvent(new Event('online'))
    expect(FakeSocket.instances).toHaveLength(2) // no wait
    socket.close()
  })

  it('stops listening to the network after close()', () => {
    const window = new EventTarget()
    const { socket } = makeSocket(undefined, window)
    socket.connect()
    latest().serverOpens()
    socket.close()
    window.dispatchEvent(new Event('offline'))
    window.dispatchEvent(new Event('online'))
    expect(FakeSocket.instances).toHaveLength(1)
  })
})

describe('GameSocket with a URL that is fetched per connection (host tickets, S-08)', () => {
  function makeTicketSocket(fetchUrl: () => Promise<string>) {
    const fatal: { kind: string; code: number }[] = []
    const statuses: ConnectionStatus[] = []
    const socket = new GameSocket({
      url: fetchUrl,
      onMessage: () => undefined,
      onStatus: (s) => statuses.push(s),
      onFatal: (kind, code) => fatal.push({ kind, code }),
      createSocket: (url) => new FakeSocket(url) as unknown as WebSocket,
      network: null,
    })
    return { socket, fatal, statuses }
  }

  it('asks for a fresh URL (a new one-time ticket) on every connection', async () => {
    let n = 0
    const { socket } = makeTicketSocket(async () => `ws://test/ws/games/ABC?ticket=t${++n}`)

    socket.connect()
    await vi.runOnlyPendingTimersAsync()
    expect(latest().url).toBe('ws://test/ws/games/ABC?ticket=t1')

    latest().serverOpens()
    latest().serverCloses(1006)
    await vi.runOnlyPendingTimersAsync()
    expect(latest().url).toBe('ws://test/ws/games/ABC?ticket=t2')
    socket.close()
  })

  it('a failed ticket request (network) is retried like a dropped socket', async () => {
    let calls = 0
    const { socket, fatal } = makeTicketSocket(async () => {
      calls += 1
      if (calls === 1) throw new Error('offline')
      return 'ws://test/ws/games/ABC?ticket=ok'
    })

    socket.connect()
    await vi.runOnlyPendingTimersAsync()
    await vi.runOnlyPendingTimersAsync()

    expect(fatal).toEqual([])
    expect(latest().url).toBe('ws://test/ws/games/ABC?ticket=ok')
    socket.close()
  })

  it('a refused ticket (signed out, not your game) is fatal, not retried', async () => {
    const refused = Object.assign(new Error('nope'), { status: 404 })
    const { socket, fatal } = makeTicketSocket(async () => {
      throw refused
    })

    socket.connect()
    await vi.runOnlyPendingTimersAsync()

    expect(fatal).toEqual([{ kind: 'fatal', code: 4404 }])
    expect(FakeSocket.instances).toHaveLength(0)
  })
})

describe('GameSocket checks what the server sends (U-03)', () => {
  it('a message that does not match the protocol becomes a clear error, and is logged', () => {
    const log = vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const { socket, messages } = makeSocket()
    socket.connect()
    latest().serverOpens()

    // e.g. a server of another version: the question has no text
    latest().serverSends({ type: 'question_started', payload: { question: { id: 1 } } } as unknown as ServerMessage)

    expect(messages).toHaveLength(1)
    expect(messages[0]?.type).toBe('error')
    expect(messages[0]?.payload).toMatchObject({ code: 'invalid_server_message' })
    expect(log).toHaveBeenCalledWith(expect.stringContaining('question_started'), expect.anything())
    socket.close()
  })

  it('a valid message passes through unchanged', () => {
    const { socket, messages } = makeSocket()
    socket.connect()
    latest().serverOpens()
    latest().serverSends({ type: 'answers_count', payload: { submitted: 1, total: 3 } })
    expect(messages).toEqual([{ type: 'answers_count', payload: { submitted: 1, total: 3 } }])
    socket.close()
  })

  it('text that is not JSON at all is an error too, not a crash', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const { socket, messages } = makeSocket()
    socket.connect()
    latest().serverOpens()
    latest().onmessage?.({ data: '<html>proxy error</html>' })
    expect(messages[0]?.type).toBe('error')
    socket.close()
  })
})
