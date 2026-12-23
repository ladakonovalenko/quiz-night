# next/04-frontend — U-03, U-04, PWA, axe

## U-03: zod at every edge

The page no longer trusts data it did not create.

- `src/api/schemas.ts`: a zod schema for every REST response. `request(method, path, {schema})`
  checks the body; a mismatch is `ApiError('invalid_response')`, not a crash further down.
- `src/realtime/protocol.ts`: every server WebSocket message is a zod schema, joined in a
  `discriminatedUnion` on `type`. An invalid message becomes an `error` /
  `invalid_server_message` event (and a `console.error` with the zod issues); the socket stays open.
- `src/lib/storage.ts`: `read(key, schema)`. An invalid localStorage entry (an old format, or
  edited by hand) is removed and treated as absent.
- Types come from the schemas (`z.infer`), not the other way round. `schemas.test.ts` checks at
  the type level (`expectTypeOf`) that they match the OpenAPI-generated types, so a backend
  change that is not reflected in a schema fails `tsc`. A deliberate mismatch was tried: it fails.

## U-04: host and screen zones tested

| Zone | Lines before | Lines after |
|---|---|---|
| host (`src/zones/host`) | 28 % | 94.3 % (264/280) |
| screen (`src/zones/screen`) | 39 % | 97.1 % (133/137) |
| play (`src/zones/play`) | — | 97.7 % (84/86) |
| whole frontend | — | 92.8 % lines, 88.0 % branches |

- New tests: `ScreenPage` (11), `HostGamePage` (12), `HostHomePage` / `AuthPage` /
  `HostLayout` (9), `QuizEditorPage` (8). The game is replaced by a fake provider
  (`src/test/fakeGame.tsx`) and the API by `vi.mock`, so each phase renders without a server.
- `vite.config.ts` thresholds (CI runs `npm run test:coverage`): total lines 88 / statements 86 /
  branches 82 / functions 80, and each zone separately ≥ 70 % lines. Checked that a zone below
  its threshold fails the run (set host to 99 % → `does not meet "src/zones/host/**" threshold`).

## PWA: offline shell

- `public/sw.js`, no dependencies. Install: caches the app shell. Navigation: network first,
  cached `index.html` when offline. Shell files: cache first (`ignoreVary`, because the dev/prod
  server sends `Vary: Origin` and module scripts are CORS requests). **Never** touches `/api/`,
  `/ws/`, `/admin`, `/static/` or anything but GET — game data is always live.
- A Vite plugin writes the built file list and a hash of it into `dist/sw.js`; a new build is a
  new worker, and old caches are deleted on `activate`. Registered in production builds only.
- `OfflineBanner` ("No connection. The app works again as soon as you are back online") while
  `navigator.onLine` is false.
- vite-plugin-pwa was tried and removed: its workbox dependency brings minimatch/glob versions
  with 4 moderate `npm audit` findings.
- Lighthouse 12 removed the PWA category, so `e2e/pwa.spec.ts` asks Chrome directly
  (`Page.getInstallabilityErrors` over CDP) — the same check Lighthouse used — and gets `[]`.

## Accessibility: axe on every page

`e2e/a11y.spec.ts` now checks 25 states (WCAG 2.1 A/AA rules): start, 404, register, login,
login with an error, the offline banner, host home, quiz editor, the join form, and lobby /
question / answered / review / reveal / scoreboard / final in all three zones.

Found and fixed: the new offline banner had white text on the danger colour (2.9:1); it now uses
the dark background colour as text (6.6:1). All other states: 0 violations.

## Checks

Frontend: vitest 276 passed with coverage thresholds; `tsc -b`, oxlint, build clean;
`npm audit` 0 vulnerabilities. Playwright 11/11 (a11y, auth ×4, full game ×3, pwa,
resilience ×2). Backend unchanged; full suite run before the merge.

## Fixed on the way: a red test left by next/03

The full backend run before this merge failed one test,
`test_no_real_domains_or_addresses_in_deploy_files`: a comment in `.env.example`, edited in
next/03 after its last full run, gave a LAN address as an example. It is a placeholder now
(`http://<your-laptop-ip>:8000`). Since then every merge reruns the full suite on the final
commit, not before the last edit.
