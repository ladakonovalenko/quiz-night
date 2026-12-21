# Design decisions

Each entry: what was decided, why, and what else was considered.
The redesign runs on the Git branch `design/neon`, one commit per stage.
The design canvas with all concepts: Claude artifact "Quiz Night — варіанти стилю".

## D-01 · Concept: "Neon & Lion" (2026-12-21)

**Decision.** Concept 1 from the canvas, with a lion mascot instead of the beaver:
dark bar background, amber neon line as the main accent, lilac as a second accent.

**Why.**
- The game happens in a dark bar with a projector: a dark theme does not dazzle and reads well from far away.
- Mostly student audience: playful, but not childish.
- The structure of the current UI stays; mostly tokens change, so the risk for game logic is low.

**Alternatives.**
- "Prime time" (navy + gold, game-show look): strongest on a big screen, looks empty without a projector.
- "Campus" (Fixel font, coral + lime, light/dark phone): lightest and most "product-like", less pub character.
- Beaver mascot that "sorts" answers: explains grouping, but the owner preferred a lion (a Lviv nod).

## D-02 · Mascot: lion host, only where it does not get in the way

**Decision.** A lion drawn with the same neon line (SVG, ~3 KB, colour from tokens).
Poses: with a microphone (lobby), nod ("answer received"), cheering (answer reveal), with a cup (final).
Not on the host screen: that screen is for fast, error-free work.

**Alternatives.** Raster or 3D mascot: heavier on slow phones and does not recolour with the theme.

## D-03 · Fonts: Unbounded + Manrope, self-hosted via Fontsource

**Decision.** `@fontsource-variable/unbounded` for headings, timer and scoreboard;
`@fontsource-variable/manrope` for the interface. Both OFL, both with Cyrillic, variable (one file per script).

**Why.** Self-hosting: no request to Google from players' phones (privacy, works on a venue's local network),
versions are pinned in `package.json`. Each file has `unicode-range`, so a browser loads only the scripts on the page.

**Measured cost** (from `vite build`): Latin + Cyrillic files of both fonts are 14 + 25 + 31 + 51 ≈ 121 kB of woff2.
The other subsets (Greek, Vietnamese, Latin Extended) are built but not downloaded for Ukrainian or English text.

**Alternatives.** Fixel (Ukrainian, OFL, not on Fontsource: would need manual files), Inter (previous, neutral),
Google Fonts CDN (simpler, but an external request and no version pinning).

## D-04 · Palette and a contrast test

**Decision.** New tokens in `frontend/src/theme/theme.css`:

| Token | Value | Use |
|---|---|---|
| bg | #0d0b14 | page |
| surface | #17131f | cards |
| surface-raised | #221c2e | raised cards, rows |
| border | #3a3049 | decorative dividers |
| border-strong | #7d6f92 | inputs and outlined buttons |
| text | #fff7ec | main text |
| muted | #b4a9c4 | secondary text |
| primary | #ffb627 | main action, timer |
| primary-contrast | #1b1200 | text on primary |
| accent | #c4a3ff | "new / selected" |
| success | #3ddc97 | accepted |
| danger | #ff5c7a | rejected, errors |

`theme.contrast.test.ts` reads `theme.css` and fails if any text colour drops below 4.5:1
on any surface, or `border-strong` below 3:1 (WCAG 2.2 AA, 1.4.3 and 1.4.11).
The old `border` (about 1.6:1) stays for decorative dividers only; inputs and outlined buttons moved to `border-strong`.

**Why a test.** Palette tweaks are the most likely future change, and contrast breaks silently.

**Alternative.** Checking by hand in Coolors: easy to forget, and the full-palette check there is a paid feature.

## Known issues found during stage 1 (to fix in later stages)

- On a phone the long placeholder of the game code field ("НАПРИКЛАД, K7M…") is cut off by the wide letter spacing.
- Inputs use `outline-none` and show focus only by border colour; a visible focus ring is planned for the phone stage.
