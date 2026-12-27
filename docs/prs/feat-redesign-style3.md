# feat/redesign-style3 — the new look, three themes, every screen

Design was agreed on a canvas first (pages "Фінал: 3 теми й усі сторінки"); this branch moves it into the app. D-78.

## What changes for people

- **Three themes** with a switch next to UK / EN on every zone: Savanna (default), Sand (light), Night club (neon glow). The projector switches with **T**. The choice is remembered on each device.
- **Style 3** everywhere: bold display headings with an italic serif accent word, mono caps for meta lines, capsule buttons, cards with depth, the lion under a spotlight.
- **Landing**: neutral "Веду гру" / "Ми команда", a "Як це працює" section in three steps, a card that explains a sleeping server ("Сервер прокидається").
- **Game panel**: the first playable quiz up front with a dial of its questions and a "Запустити гру" capsule; quiz cards that say what a draft needs; quick actions; game history in a dark panel.
- **Editor**: settings in a side column, numbered rounds, roomier question forms.
- **Running a game**: phase steps as pills, the question next to a dark panel with the dial timer and an answered bar, chips for teams, the winner card with the CSV button.
- **Phone**: lobby with the teams already in and rotating tips, answer accepted with a "thinking" lion, "Перевіряємо відповіді" with a magnifier, the top of the scoreboard under the team's place, a clear "join again" screen.
- **Room screen**: dial timer, spotlit lion in the lobby, reveal and podium, a "not connected yet" screen with the keys.
- **404** with the lion holding a sign.

## How

- `theme.css`: tokens for the default theme in `@theme`, `html[data-theme='sand'|'club']` overrides; new tokens `primary-text`, `primary-hi/lo`, `accent-mid`, `highlight`, `deep*`, `shadow`. `text-primary` became `text-primary-text` (amber as text) across the app.
- `effects.css`: accent word, eyebrow, backdrop lights, card depth, orb, spotlight (lamp, beam, floor), dots, club-only glow.
- `lib/theme.ts` + `savedTheme` in storage; `ThemeSwitch`; `Spotlit` mascot; `Timer` as a dial (still `role="timer"` with the same text).
- Fonts: `@fontsource/playfair-display` (700 italic) and `@fontsource/jetbrains-mono` (500), self-hosted like the others.
- i18n: new keys in uk and en, neutral wording.

## Checks

- `vitest`: 363 tests (contrast in all three themes, theme storage and switch, T on the projector, landing, 404, panel CTA and drafts, phone lobby tips, waking card).
- `tsc -b`, `oxlint`, coverage over the thresholds (91.9 % statements).
- Playwright against a local backend, with the sandbox's Google Chrome instead of Playwright's Chromium (not installable here): 10 of 11 passed, including the full game and the axe accessibility pages. The PWA test failed on Chrome's installability check with the reason "in-incognito" (Playwright contexts are incognito in Google Chrome); it was not run on `main` here, so CI (Playwright's Chromium) decides.
- Every screen was screenshotted in the three themes and compared with the canvas.

## Not in this branch

- "Answered 4 of 6" on the phone: needs the server to send the count to teams (protocol change).
