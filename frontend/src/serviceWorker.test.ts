/**
 * public/sw.js (PWA, offline shell): what it caches and what it never touches.
 * The file runs here in a fake service-worker scope with an in-memory Cache API.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { beforeEach, describe, expect, it, vi } from 'vitest'

type Handler = (event: unknown) => void
type Cached = Map<string, Response>

const SOURCE = readFileSync(resolve(__dirname, '../public/sw.js'), 'utf8')
const SHELL = ['/', '/index.html', '/assets/app-1a2b.js', '/manifest.webmanifest']

function load(network: (url: string) => Promise<Response>) {
  const handlers: Record<string, Handler> = {}
  const stores = new Map<string, Cached>()
  const caches = {
    open: async (name: string) => {
      if (!stores.has(name)) stores.set(name, new Map())
      const store = stores.get(name)!
      return {
        addAll: async (urls: string[]) => {
          for (const url of urls) store.set(url, await network(url))
        },
        put: async (req: Request | string, res: Response) => void store.set(typeof req === 'string' ? req : new URL(req.url).pathname, res),
        match: async (req: Request | string) => store.get(typeof req === 'string' ? req : new URL(req.url).pathname),
      }
    },
    keys: async () => [...stores.keys()],
    delete: async (name: string) => stores.delete(name),
    match: async (req: Request | string) => {
      const key = typeof req === 'string' ? req : new URL(req.url).pathname
      for (const store of stores.values()) if (store.has(key)) return store.get(key)
      return undefined
    },
  }
  const self = {
    location: { origin: 'https://quiz.example' },
    addEventListener: (type: string, handler: Handler) => (handlers[type] = handler),
    skipWaiting: vi.fn(),
    clients: { claim: vi.fn() },
  }
  const source = SOURCE.replace('self.__SHELL__', JSON.stringify(SHELL)).replace("'__VERSION__'", "'test-1'")
  new Function('self', 'caches', 'fetch', source)(self, caches, (req: Request | string) =>
    network(typeof req === 'string' ? req : new URL(req.url).pathname),
  )
  return { handlers, stores }
}

async function install(handlers: Record<string, Handler>) {
  let done: Promise<unknown> = Promise.resolve()
  handlers.install?.({ waitUntil: (p: Promise<unknown>) => (done = p) })
  await done
}

/** What the worker answers for this request: a Response, or 'network' if it stays out. */
async function fetchVia(
  handlers: Record<string, Handler>,
  url: string,
  init: Omit<RequestInit, 'mode'> & { mode?: string } = {},
): Promise<Response | 'network'> {
  let answer = null as Promise<Response> | null
  const { mode, ...rest } = init
  const request = new Request(`https://quiz.example${url}`, rest as RequestInit)
  // "navigate" cannot be set through the constructor (only browsers make such requests).
  Object.defineProperty(request, 'mode', { value: mode ?? 'cors' })
  handlers.fetch?.({ request, respondWith: (p: Promise<Response>) => (answer = p) })
  return answer === null ? 'network' : await answer
}

const offline = async () => {
  throw new TypeError('Failed to fetch')
}

describe('service worker', () => {
  let online: (url: string) => Promise<Response>
  beforeEach(() => {
    online = vi.fn(async (url: string) => new Response(`from network: ${url}`))
  })

  it('installs the app shell into its cache', async () => {
    const { handlers, stores } = load(online)
    await install(handlers)
    expect([...stores.values()][0]?.size).toBe(SHELL.length)
  })

  it('never answers for the API or game sockets: they always go to the network', async () => {
    const { handlers } = load(online)
    await install(handlers)
    for (const url of ['/api/auth/me', '/api/quizzes', '/ws/games/K7MP4Q', '/admin/', '/static/admin.css']) {
      expect(await fetchVia(handlers, url)).toBe('network')
    }
    expect(await fetchVia(handlers, '/assets/app-1a2b.js', { method: 'POST' })).toBe('network')
  })

  it('offline, a page of the app opens from the cached shell', async () => {
    let network = online
    const { handlers } = load((url) => network(url))
    await install(handlers)
    network = offline

    const page = await fetchVia(handlers, '/host/games/5', { mode: 'navigate' })

    expect(page).not.toBe('network')
    expect(await (page as Response).text()).toBe('from network: /index.html')
  })

  it('online, a page comes from the network (a new deploy is picked up)', async () => {
    const { handlers } = load(online)
    await install(handlers)
    const page = (await fetchVia(handlers, '/host', { mode: 'navigate' })) as Response
    expect(await page.text()).toBe('from network: /host')
  })

  it('hashed assets come from the cache first', async () => {
    const network = vi.fn(online)
    const { handlers } = load(network)
    await install(handlers)
    network.mockClear()
    const asset = (await fetchVia(handlers, '/assets/app-1a2b.js')) as Response
    expect(await asset.text()).toBe('from network: /assets/app-1a2b.js') // the cached copy
    expect(network).not.toHaveBeenCalled()
  })

  it('a new version deletes the old caches', async () => {
    const { handlers, stores } = load(online)
    stores.set('quiz-night-old', new Map())
    await install(handlers)
    let done: Promise<unknown> = Promise.resolve()
    handlers.activate?.({ waitUntil: (p: Promise<unknown>) => (done = p) })
    await done
    expect([...stores.keys()]).toEqual(['quiz-night-test-1'])
  })
})

