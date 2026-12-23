// Quiz Night service worker: the app opens without a network (PWA) and says it is offline.
//
// What it caches: only the app shell, the built files listed at build time (the SHELL list
// is replaced by vite.config.ts). What it never touches: the API (/api), the game sockets
// (/ws), the admin and its static files, and any non-GET request. Game data must always be
// live: a cached question or score would be wrong, so those go straight to the network.
//
//   page (navigation)  network first; offline -> the cached index.html (the app then shows
//                      "no connection" and reconnects on its own)
//   built files        cache first (their names change with their content)

const VERSION = '__VERSION__'
const CACHE = `quiz-night-${VERSION}`
const SHELL = self.__SHELL__
const NEVER = ['/api/', '/ws/', '/admin', '/static/']

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET') return
  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return
  if (NEVER.some((prefix) => url.pathname.startsWith(prefix))) return

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() => caches.open(CACHE).then((cache) => cache.match('/index.html'))),
    )
    return
  }
  if (SHELL.includes(url.pathname)) {
    // ignoreVary: module scripts are requested with an Origin header and servers answer
    // "Vary: Origin"; without it the cached copy never matches and offline loads fail.
    event.respondWith(
      caches
        .open(CACHE)
        .then((cache) => cache.match(request, { ignoreVary: true }).then((hit) => hit || fetch(request))),
    )
  }
})
