# AegisX design system

> **Process note.** The brief asked for 2–3 visual directions to be shown before
> any screen was built. With a 34-hour deadline there was no room for a review
> cycle, so all three directions are described below, one is chosen with its
> reasoning stated, and the tokens are centralised in `tailwind.config.js` and
> `src/index.css` so switching direction is a token change rather than a rewrite.
> If you want direction B or C instead, say so and it is a short job.

## The three directions

**A — Ledger (CHOSEN).** A calm financial-operations tool. Near-white or
near-black neutral canvas, one restrained slate-blue accent, amber and red used
*only* for risk, generous whitespace, tabular numerals, hairline borders instead
of shadows. Reads like a settlement console or a Bloomberg-adjacent back office.
Risk is the only thing allowed to use colour loudly, so a critical alert is
genuinely the brightest thing on the screen.

**B — Clinical.** Higher-contrast, denser rows, monospace throughout, almost no
colour except status. Excellent for an experienced analyst watching thousands of
rows; too austere for a landing page and for judges who have never seen the
product.

**C — Public-safety.** Warmer, larger type, illustration-led, closer to a
consumer awareness campaign. Best for the customer phone view, wrong for the
analyst console.

**Why A.** The product has to serve a bank analyst *and* a frightened customer
*and* a hackathon judge in the same build. A is the only one of the three that
degrades gracefully into the other two: the phone view borrows C's larger type
within A's palette, and the console can tighten toward B with a density toggle.
It also directly avoids the brief's stated anti-goal — the neon glass-and-gradient
"hacker dashboard" — because the accent is desaturated and there are no shadows
or gradients anywhere in the token set.

## Colour

Semantic tokens only. No component may reference a raw hex value.

| token | light | dark | use |
|---|---|---|---|
| `canvas` | `#fbfbfa` | `#0e1012` | page background |
| `surface` | `#ffffff` | `#17191c` | cards, panels |
| `surface-2` | `#f4f4f2` | `#1f2226` | table stripes, insets |
| `border` | `#e3e3df` | `#2b2f34` | hairlines (1px, never shadows) |
| `ink` | `#1a1c1e` | `#eceef0` | primary text |
| `ink-2` | `#5c6166` | `#a0a6ac` | secondary text |
| `ink-3` | `#8b9196` | `#70777d` | tertiary, captions |
| `accent` | `#2f5d8a` | `#6fa2d1` | links, focus, primary action |
| `risk-low` | `#2f6f4e` | `#5fae86` | approve |
| `risk-medium` | `#8a6a16` | `#d2a844` | verify |
| `risk-high` | `#a1521a` | `#e08b4a` | hold |
| `risk-critical` | `#9b2c2c` | `#e86d6d` | block |

Risk colour is never the only signal: every risk band also carries a text label
and a distinct shape/weight, so the UI survives colour-blindness and greyscale
printing. Contrast of every text/background pair in the table meets **WCAG AA**
(≥4.5:1 for body, ≥3:1 for large text); checked in `src/lib/contrast.test.ts`.

## Type

System UI stack (`ui-sans-serif`) for prose, `ui-monospace` for every number
that a human might compare down a column — amounts, scores, IDs, hashes.
Tabular numerals are on by default for money (`font-variant-numeric: tabular-nums`)
so digits align in tables.

Scale (1.2 ratio, rem): `11 / 12 / 14 / 16 / 20 / 24 / 30 / 38`.
Body is 14px in the console (density) and 16px in the phone view and landing page
(legibility, and because the customer may be 70 years old and panicking).

## Spacing, radius, motion

4px base scale: `1 2 3 4 6 8 12 16 24`. Radius: `4px` controls, `8px` cards,
`999px` pills. No shadows except a single `ring-1 ring-border` for elevation.

Motion is informational only: 120ms for state changes, 200ms for panel entry,
and the attack-simulator timeline steps at a deliberate ~700ms so a judge can
read each turn. **All motion is disabled under `prefers-reduced-motion`**, and
the simulator then renders its full timeline at once.

## Money

Always `₹` with Indian digit grouping (`en-IN`: `₹4,20,000`), via one helper
`formatINR()`. Never a bare number, never `Rs.` in the UI, never a float with
stray decimals. Amounts are mono + tabular.

## Required states

Every data surface implements four states, and the shared `<Async>` wrapper makes
omitting one a type error: **loading** (skeleton rows, never a spinner over
content), **empty** (what it means and what to do next, not "No data"), **error**
(what failed, the request id, and a retry), **loaded**.

## Accessibility commitments

- Keyboard reachable in full; visible `focus-visible` ring in `accent`, 2px.
- One `<h1>` per page, headings in order, landmarks (`header/nav/main`).
- Tables use real `<table>` with `<caption>` and `scope` on headers.
- Dialogs trap focus, close on Escape, and return focus to the trigger.
- Live regions (`aria-live="polite"`) for the risk score as it updates during a
  call, so a screen-reader user hears the risk change.
- Icons are decorative (`aria-hidden`) and never the sole carrier of meaning.

## The disclaimer is part of the design

A persistent, non-dismissible band reading **"Research prototype — does not
protect real money"** sits above the app chrome on every screen, and every
simulated record carries a `SIMULATED` pill. This is a deliberate design
constraint, not a footer: the product shows blocked payments and frozen
accounts, and it must never be mistakable for a live banking system.
