# next/03-security — S-10, S-07, S-08

## S-10: password validators

Django's `AUTH_PASSWORD_VALIDATORS` (similar to email / display name, ≥ 8, common, only digits)
run in `RegisterSerializer`. Every field error now has a `code` (`password_too_common` …); the
API stays English (D-56), the app translates by code (UA/EN).

## S-07: short access token, rotating refresh token, revocation

- Access JWT 15 min (`JWT_ACCESS_MINUTES`), refresh JWT 14 days (`JWT_REFRESH_DAYS`).
- `POST /auth/refresh`: the used refresh token is blacklisted and a new pair is issued (rotation);
  replaying the old one → 401. A deactivated host cannot refresh.
- `POST /auth/logout`: blacklists the refresh token, clears the cookies (always 204).
- Tokens have a `jti` now, so tokens of the FastAPI version are no longer accepted (D-63):
  after the switch a host signs in once more.

## S-08: no token where page scripts can read it

- Sign-in sets `qn_access` (httpOnly, Path=/), `qn_refresh` (httpOnly, Path=/api/auth/),
  `qn_csrf` (readable) — SameSite=Lax, Secure in production. Bodies carry `{host}` only.
- CSRF: double submit — a write authenticated by the cookie needs `X-CSRF-Token` = `qn_csrf`.
  Bearer headers (programs) need none. CORS: credentials only for `FRONTEND_ORIGIN`.
- **One site for app and API** (cookies are first-party; vercel.app and onrender.com are
  different sites, where Safari/Firefox block or partition such cookies): the API answers under
  `/api` too; Vite and nginx proxy `/api` and `/ws`; `common/spa.py` lets the API server serve the
  built app (root `Dockerfile` for Render), with the security headers vercel.json used to set.
- Host WebSocket: `?ticket=` from `POST /auth/ws-ticket` — random, one game, one use (GETDEL),
  30 s; the JWT in the URL is refused (4400). Teams and screens keep their tokens (D-65).
- Frontend: no token in localStorage (the old one is deleted); one shared silent refresh on 401
  (`/auth/me` included); `onSessionExpired` → login page; the host socket fetches a ticket per
  (re)connect.

## Found and fixed while testing

- E2E: `/auth/me` was excluded from the silent refresh → after 15 minutes the host was sent to
  the login page. Only login / register / refresh / logout are excluded now.
- E2E: with an absolute `VITE_API_URL` without `/api` the refresh cookie (Path=/api/auth/) was
  never sent, so logout could not revoke it. The app now always adds `/api`.
- Password validators refused the test passwords of E2E and Locust (too similar to the email).

## Checks

Backend 1 077 passed / 5 skipped, coverage 97 %; frontend 216; Playwright 10/10 in both modes
(API via the Vite proxy, and API on another origin), two runs each; Locust 30/2 90/90 and
150/2 450/450 with the new auth. `check --deploy --fail-level WARNING` clean; pip-audit and
npm audit 0; bandit: only the known B608 false positives in import_legacy.
