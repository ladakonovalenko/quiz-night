# Design decisions

Each entry: what was decided, why, and what else was considered.
The redesign runs on the Git branch `design/neon`, one commit per stage.
The design canvas with all concepts: Claude artifact "Quiz Night — варіанти стилю".

## D-01 · Concept: "Neon & Lion" (2026-12-21)

**Decision.** Concept 1 from the canvas, with a lion mascot (see D-02) instead of the beaver:
dark bar background, amber neon line as the main accent, lilac as a second accent.

**Why.**
- The game happens in a dark bar with a projector: a dark theme does not dazzle and reads well from far away.
- Mostly student audience: playful, but not childish.
- The structure of the current UI stays; mostly tokens change, so the risk for game logic is low.

**Alternatives.**
- "Prime time" (navy + gold, game-show look): strongest on a big screen, looks empty without a projector.
- "Campus" (Fixel font, coral + lime, light/dark phone): lightest and most "product-like", less pub character.
- Beaver mascot that "sorts" answers: explains grouping, but the owner preferred a lion (a Lviv nod).

## D-02 · Mascot: flat cartoon lion "A", only where it does not get in the way

**Decision.** Lion variant "A" from the canvas: flat colours without outlines, natural orange mane,
big eyes with highlights and blush. One body and head; poses change only paws, eyes, mouth and the prop:

| Pose | File | Where |
|---|---|---|
| with a microphone | `frontend/src/assets/mascot/lion-mic.svg` | lobby on the projector, home page |
| nod + check mark | `lion-ok.svg` | team phone after sending an answer |
| cheering | `lion-cheer.svg` | projector, answer reveal |
| with a cup | `lion-cup.svg` | final, projector and winners' phones |

Each file is a plain SVG of about 3–4 kB. Not on the host screen: that screen is for fast, error-free work.
The SVGs are stored now; wiring them into screens is the mascot stage.

**Alternatives** (all on the canvas, page "Концепції v2"): neon outline lion (lost detail on phones in daylight),
sticker lion, geometric lion (hard to give emotions), head-only badge (kept as an idea for the favicon),
chibi lion in brand colours (too cute for a bar), hybrids B and C (bigger head; C with a lilac mane ring),
a beaver that "sorts" answers (the owner preferred a lion: a Lviv nod).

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

## D-05 · Host review: group cards and keyboard (stage 2)

**Decision.** The review is a list of cards, one per group of similar answers: number of teams, the main text,
other spellings, team names (first 4, then "ще N"), and two large buttons (≥44 px). The chosen verdict button is
filled and has `aria-pressed`, so the host sees and screen readers announce what was decided.
A verdict can be changed until the answer is revealed: the engine (`_judge`) simply overwrites it, no new protocol needed.

Keyboard: ↑/↓ (or J/K) choose a group, Y (or A) accepts, N (or D) rejects, Enter opens per-team judging.
After Y/N the selection jumps to the next group that still needs a decision.

**Why.**
- The host judges under time pressure in a noisy room: one key per group is faster than aiming the mouse.
- Keys are matched by `event.code` (the physical key), so Y and N work in the Ukrainian layout,
  where `event.key` would be "н" and "т".
- Shortcuts are ignored while typing in a field, with Ctrl/Cmd/Alt, and for a held-down key (no accidental series of verdicts).

**Alternatives.** Swipe gestures (tablet only, easy to trigger by accident); a single "accept all likely correct" button
(fast, but hides mistakes of the automatic grouping, which the host must see); Enter as "reveal answer"
(rejected: one stray key would show the answer to the whole room).

## D-06 · Question progress strip (stage 2)

**Decision.** Above the question the host sees five steps: Question → Time up → Review → Reveal → Scoreboard,
the current one filled with amber and marked `aria-current="step"`. Next to a disabled "Show answer" button a line
explains why it is disabled.

**Why.** Under pressure the host should not have to guess what comes next or why a button does not react.

**Alternative.** Only the button labels (as before): less screen space, but no sense of where the evening is.

## D-07 · Screen format (Projector / TV / Hall) moves to the projector stage

**Decision.** The format switch will live on the projector page itself (and can be preset by a parameter in the
screen link the host copies). It is not on the host screen yet.

**Why.** All projector sizes are in `vh`; the format changes those sizes, so it belongs with the projector work.
A host-side switch that changes nothing yet would only confuse. A switch sent through the server would need a
protocol change, which the redesign avoids.
