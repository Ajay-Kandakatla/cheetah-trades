# 🚩 / 🧪 Gajjala cards — the 5-min chart alone, like the 👀 Watch, with the same frames checkboxes (2026-11-28)

Spec: `gg5m` rev 2 (branch `feat/gg-cards-5m-only-2026-11-28`, base `391156fc`). Frontend only. Display only: no
alert, rule, gate, threshold, push or served byte changed. Paper only.

> **Status: built 11-28 on `feat/gg-cards-5m-only-2026-11-28`.** It is live once that branch is deployed.
> Before it, the 🚩 / 🧪 Watch-layout card tiles and the card ⤢ draw as on 11-27 (three charts 15 / 5 / 1, the
> average-volume line on, no menu), and a browser with nothing stored opens on the 📺 small cards.
>
> **Main-session decisions, 11-28:** **D1** — the own-frame rule (A below) applies ONLY to a card read on a frame other
> than 5-min (`GGW_FRAME_DEFAULT`): a 5-min-read card draws exactly the ticked frames, like a 👀 Watch tile, so no box
> can trap (the verifier's sequence: tick 15-min, untick 5-min used to leave both boxes ticked and greyed). In ⤢ a
> card's own-frame box is clickable — a click ticks that frame INTO the remembered choice, never an untick; the
> never-blank boxes stay greyed. **D2** — the 👀 Watch layout is the default again (`GGC_WATCH_DEFAULT_ON = true`): his
> words “default view should be exact same as Watch list pretty much in all Gajjalas”; his 11-23 height complaint was
> the three stacked short frames, and each tile now draws one 5-min chart. A stored `0` on a device still wins; the
> 📺 button stays.

## His words (Ajay 2026-11-28, in order, verbatim)

1. (screenshot: the 🚩 Gajjala's card board, 🧠 potential cards FOFO, LONA, MNDR — each card stacks three charts,
   15-min / 5-min / 1-min, each with its own caption row)
   > "I want 5 mins only charts here too like Watch.."
2. (same day, relayed by the main session)
   > "Make the same checkboxs in expand for other times but default view should be exact same as Watch list pretty much in all Gajjalas"

Read as:
1. The ⤢ expanded card carries the SAME frames checkboxes the 👀 Watch's ⤢ has: 1-min / 5-min / 15-min tickable, 5-min
   by default, one always on, remembered.
2. The default card view on every Gajjala page and sub matches the 👀 Watch's default as closely as a card allows:
   5-min alone, no 50-bar average-volume line by default (a tick restores it), the same EMA / VWAP / zone lines,
   captions follow the visible frames. Every other difference is adopted or listed under HIS CALL.
3. Display only; every hard rule of the first ask holds.

The screenshot itself was not seen; the surface was identified from the description and the live board (one GET of
`/chart-maps/gajjala?sub=potential` and one of `/chart-maps/gajjala/frames/FOFO`, 2026-11-28 15:55 ET).

## Before / after

| | before (11-27) | after (11-28) |
|---|---|---|
| Watch-layout card tile (Mode B), a card read on 5-minute bars | 15-min / 5-min / 1-min stacked, a caption each | the 5-min chart alone, its caption alone |
| Watch-layout card tile, a card read on 15-minute bars | 15 / 5 / 1 stacked | 15-min (with its A+ / cross marks) over 5-min |
| Card ⤢ (🚩 5-min and 🧪, from either card mode) | 15 / 5 / 1, no menu | 5-min alone (a 15-minute card: 15-min over 5-min); `5-min ▾` checkboxes in the ⤢ head |
| Line across the volume bars | the 50-bar average volume on every card chart | off on Watch-layout tiles and in the card ⤢; opt-in in the menu |
| Frames control | none | a dropdown (multi-select) in the Watch-layout card-board head and in the card ⤢ head |
| Default mode with nothing stored | 📺 small cards (his 11-23 revert) | 👀 Watch layout again (D2); 📺 one tap away, a stored `0` wins |
| 📺 small cards (Mode A, now a stored `0`) | one chart of the board's own tile | unchanged (only the ⤢ they open changes) |

## Surfaces — exactly what changes (both card kinds)

The 🚩 / 🧪 card board has two card modes, one switch (`cw.active`, `frontend/src/hooks/useGgCardWatch.ts`):
**Mode A — 📺 small cards** (stored `gg-card-watch` = `0`; the default from 11-23 to 11-28) and **Mode B — 👀 Watch
layout** (his screenshot; the default again since 11-28, D2).

| surface | before | after |
|---|---|---|
| 🚩 Gajjala's 5-min page, **Mode B**, every sub that draws cards (🧠 Potential, 🚩 Bull Flag, 💋 EMA Kiss & Fly, ➖ Horizontal Fade, 🌀 Intraday VCP, 🎾 Reversal Squeeze, 🧨 Divergence, 🌱 Diverging, 🩳 High SI, ☀️ Premarket, 🌙 Post-market charted cards) — **a card read on 5-minute bars** | 15 / 5 / 1 stacked, a caption each, average line on | the 5-min chart alone, its caption alone, no average line; `5-min ▾` in the card-board head |
| same pages — **a card read on 15-minute bars** (every ➖ Fade read taken on the 15-minute: the default on ➖ Horizontal Fade, also on 🧠 and any other sub; every card when the bar-size toggle is on 15-minute) | 15 / 5 / 1 stacked | 15-min (with its A+ / cross marks) over 5-min, a caption each, no average line. 11-27 example: TTEC, SILO, WHLR draw two charts; AREC, FISN (➖ reads that fell back to 5-minute) draw one |
| 🧪 Audited page, **Mode B**, its card subs | same as above | same as above (same component, same remembered choice) |
| ⤢ on 🚩 5-min and 🧪 (a card click in Mode A, the ⤢ button in Mode B) | 15 / 5 / 1, average line on, no menu | 5-min alone (a 15-minute card: 15-min over 5-min), `5-min ▾` checkboxes in the ⤢ head, no average line |

NOT changed: Mode A small cards (already one chart; markup byte-identical, only the card's screen-reader label words
move in a later step) · 📋 All strategies · 🏁 Track record · 📓 Playbook · 🎯 POC cards · 📅 runner chart · bar-less
☀️ / 🌙 mover tiles · the retired 1-min page and its ⤢ (three frames, no menu) · 🥇 Luk · the 👀 Watch and its keys ·
every backend file.

## The frames menu

- The Watch's own menu (`frontend/src/components/GgwFramesMenu.tsx`), not a copy. One button, `5-min ▾` by default
  (its text = the served labels of the frames on, joined ` · `, shortest bar first). It opens a list of check boxes:
  one per served frame (1-min, 5-min, 15-min — the server's own labels), then "Average volume line".
- Two menus, two separate choices: the card-board head's (every Watch-layout tile, hover "Frames on every card — a card
  read on another frame keeps that frame too") and the card ⤢'s ("Frames in this view"). A tick in one never changes
  the other. The ⤢ choice lives in the board, so ◀ ▶ and close / reopen keep it.
- At least one ticked frame always stays on: the last one is greyed with the title "At least one frame stays on".
- **In ⤢ only:** a frame drawn beyond the choice (a card's own frame, or the never-blank fallback — next section) shows
  ticked AND greyed, with its reason as the hover ("This card was read on this frame — it stays on" or "No bars on the
  ticked frames yet — every frame shows"); its label joins the button text (WHLR: `5-min · 15-min ▾`). A click on a
  card's own-frame box ticks that frame INTO the remembered choice (D1 — it is never in the choice, so a click can never
  untick); a click on a never-blank box does nothing. The board-head menu shows the choice only — a card's own
  additions are its own charts.
- Closes on the button, a tap outside, or Esc. Esc with the menu open closes the menu only; a second Esc closes ⤢.
- A tick never re-fetches, never posts, never writes the link, never changes the page or the per-screen pick.
- Mode A has no board menu (its card is one chart of the board's own tile; the other frames are not loaded there).

## The draw rule — what ONE card draws

One pure function, `ggcFramesFor(frames, on, ownTf)` in `frontend/src/lib/ggwFrames.ts`. "Ticked" is the SAME call the
menu makes (`ggwFramesOn(served, on)`), so the menu and the cards never disagree about the choice. It returns concrete
served frames only (never the `*` token), plus `extra` = the drawn frames the choice did not tick, and `why` = the one
reason. Draw-time only; never stored; never a tick.

```
served   = the frames' tfs, first occurrence only, served order
ticked   = ggwFramesOn(served, on)        // the call GgwFramesMenu makes — one definition
bars(tf) = that frame's tile has at least one bar
A  own   : ownTf is a non-empty string ∧ ownTf ≠ '5m' (GGW_FRAME_DEFAULT, D1) ∧ served has it ∧ bars(ownTf)
           ∧ ticked lacks it → draw ticked + ownTf (served order), extra = [ownTf], why = 'own'
B  every : not A ∧ no ticked frame has bars ∧ some served frame has bars
           → draw every served frame, extra = served − ticked, why = 'every'
C  else  → draw ticked, extra = [], why = null
```

| served bars 15 / 5 / 1 | choice `on` | card's own frame | drawn | extra | why |
|---|---|---|---|---|---|
| 52 / 142 / 413 (WHLR) | `5m` | `15m` | 15m, 5m | 15m | own |
| 23 / 40 / 83 (FOFO) | `5m` | `5m` | 5m | — | — |
| 23 / 40 / 83 | `3m` (junk stored) | `5m` | 5m | — | — |
| 23 / 40 / 83 | `*` | `15m` | 15m, 5m, 1m | — | — |
| 52 / 142 / 413 | `5m,15m` | `15m` | 15m, 5m | — | — |
| 52 / 142 / 413 | `1m` | `15m` | 15m, 1m | 15m | own |
| 52 / 142 / 413 | `15m` | `5m` | 15m (D1: a 5-min card draws exactly the ticked frames) | — | — |
| 52 / 142 / 413 | `1m` | `5m` | 1m (D1) | — | — |
| 10 / 0 / 30 | `5m` | `5m` | 15m, 5m, 1m | 15m, 1m | every |
| 0 / 0 / 30 | `5m` | `15m` | 15m, 5m, 1m | 15m, 1m | every |
| 0 / 40 / 30 | `5m` | `15m` | 5m | — | — |
| 0 / 0 / 0 | `5m` | any | 5m | — | — |
| no frames served | any | any | nothing (the pending panel, as today) | — | — |

The own-frame part sits behind ONE switch, `GGC_OWN_FRAME_ON` (`frontend/src/lib/gajjalaCardView.ts`, built `true`) —
HIS CALL 1.

## A card read on 15-minute bars (the WHLR example)

- Which frame a card is read on is the backend's `tile_tf` (`backend/chart_maps/gajjala/tab.py`): the asked bar size
  when the URL carries one, else the frame its own read was taken on (the ➖ Fade reads 15-minute first and falls back
  to a 5-minute read), else the sub's default. The ➖ Horizontal Fade sub's own default is the slow frame. So a ➖ Fade
  card is a 15-minute card **by default on every sub that draws it**, not only when he flips the toggle.
- A card's marks (the A+ tag, the 9/21 cross marks, the ➖ diamonds) sit ONLY on the frame whose bar size is the card's
  own (`ggcRow`, `frontend/src/lib/gajjalaCardView.ts`); the backend's reason: "an A+ stamped on the other frame has
  no bar to sit on". Lines and bands (prices) sit on every frame.
- WHLR, ➖ Horizontal Fade, 11-27 capture (state `stopped`): the frames GET serves 15-min 52 bars / 5-min 142 / 1-min
  413; the board card carries `buy` "A+" + two 9/21 cross marks. Through the real `ggcRow` + `ggwFramesShown`:
  `15m: 52 bars / 3 marks · 5m: 142 / 0 · 1m: 413 / 0` (under 📺 look: 1 mark, the A+). A strict 5-min-only card →
  `5m: 142 bars / 0 marks`: the A+ tag would leave the card.
- Built: WHLR draws 15-min over 5-min on the tile and in ⤢; its ⤢ button reads `5-min · 15-min ▾` with the 15-min box
  ticked + greyed ("This card was read on this frame — it stays on"). Same board: TTEC and SILO (15m) draw two charts;
  AREC and FISN (➖ reads that fell back to 5-minute) draw one.
- The marks are never re-plotted onto the 5-min chart (a mark made on a 15-minute close would sit on a 5-minute candle).

## What hides with a hidden frame (the Watch's behaviour — built)

With 15-min / 1-min unticked, off the card until ticked back: that frame's chart, its 9/21 dot, its served 9/21
sentence (e.g. "● 9 EMA over the 21 EMA since 10:27 ET · 63 bars" — on FOFO it is served only on the 1-min), and its
own as-of / ⚠️ stale stamp. Still shown: the row head as-of, the 📐 daily-zones line, the card's chips, state pill,
plan, criteria, 9/21 cross line, base-count line, BUY / STOP lines and bands (on every drawn chart). A tick brings a
frame back with the candle it was building all along (the fold never stopped).

**Marks.** With `GGC_OWN_FRAME_ON` true a card's own frame is always drawn while it has bars, so no mark leaves the
card. Marks are off the card only when (a) the switch is false and that frame is unticked, or (b) the frames GET serves
that frame with no bars (row 9 of the table above — the board card had bars, the frames store did not).

## Storage (per browser)

| key | holds | default | junk / no storage |
|---|---|---|---|
| `ggc.frames` | Watch-layout tile frames, a comma list (e.g. `5m`, `5m,15m`) — 🚩 and 🧪 together | `5m` | `5m` |
| `ggc.stretchFrames` | the card ⤢ frames | `5m` | `5m` |
| `ggc.volAvg` | `1` = average-volume line on (Watch-layout tiles + card ⤢); removed when off | off | off |

- Same parser, toggle and default as the Watch's `ggw.*` keys (one engine, `frontend/src/lib/ggwFrames.ts`).
- `ggc.layout` and `gg-card-watch` are unchanged. No `ggw.*` key is read or written by the cards; no `ggc.*` key by the
  Watch. A card's own frame and the "every frame" fallback are never stored.
- `*` is a real stored value meaning "every served frame"; no menu writes it; the first tick replaces it with a
  concrete list. A stored frame the server does not serve (e.g. `3m`) is never shown as ticked.
- Every read and write is inside try/catch; storage that is missing or throws gives the defaults.

## The live rule (nothing fetched or folded differently)

- The card frames GET still serves and is still fetched with all three frames per shown card. The live fold still
  runs over EVERY loaded frame, shown or not; hiding a chart only filters what is DRAWN.
- So a 15-min or 1-min frame ticked on mid-bar appears with the same open, high, low, close and volume it would have
  had if it was on all along.
- No key added, removed or read differently in any payload. The frames GET, the board GET, the live-interest POST and
  the bus are byte-identical in count and body. A tick causes no GET and no POST.
- No push, alert, gate, sort, count or lane reads anything in the frontend.

## Watch tile default vs the cards — every difference

| # | difference | 👀 Watch default | cards before | this build |
|---|---|---|---|---|
| 1 | frames drawn | 5-min alone | Mode B + ⤢: 15 / 5 / 1 | **adopted** (Mode B, ⤢); a card read on 15-minute bars also keeps its 15-min → HIS CALL 1 |
| 2 | frames menu | board head + ⤢ | none | **adopted** (card-board head + ⤢) → HIS CALL 3 |
| 3 | average-volume line | off, opt-in tick | on | **adopted** on Mode B + ⤢; Mode A keeps it → HIS CALL 9 |
| 4 | which captions show | the shown frame's only | one per frame | **adopted** (follows the frames) |
| 5 | what the 5-min caption holds | label · K5 short label · held chip · 📶 base count · 9/21 sentence | 9/21 dot · label · the frame's own as-of stamp; the 9/21 sentence only when served on THAT frame (FOFO: on the 1-min only); never K5 / held / base count (card frames serve none) | not changed — the card's state, plan, 9/21 cross line and base count stay under the chart; with 1-min hidden a 9/21 sentence served only there is off the card → HIS CALL 8 |
| 6 | 9 / 21 EMA bold, VWAP, dashed daily zones, volume columns, served clock axis | drawn | Mode B + ⤢: same builders, already drawn | already equal |
| 7 | same on the 📺 small card (Mode A) | — | bold EMAs under 📺 only; NO VWAP, NO daily zones (the board payload does not serve them) | not changed → HIS CALL 12 |
| 8 | per-screen picks | 6 · 9 · 12 · 16 · 20, default 6 | 1 · 2 · 4 · 9, default 2 | not changed → HIS CALL 10 |
| 9 | scroll | every name in one scroll | paged (◀ ▶) | not changed → HIS CALL 10 |
| 10 | chart height | fills the fitted row | fills the fitted row; floor `GGC_FRAME_MIN_PX` | unchanged constant → HIS CALL 11 |
| 11 | dense-tile chrome (one-line head, hover-only actions) | on | off | not adopted (the SEPA page link and ➕ Watch stay visible) → HIS CALL 13 |
| 12 | default mode of the board | — | Mode A unless he tapped 👀 Watch layout | not changed → HIS CALL 2 |
| 13 | ⤢ on the phone | one 190-unit chart, room under it | three charts | same as Watch (one chart) → HIS CALL 4 |
| 14 | tags row, ⋯ drawer, ▶ Rules, 🚫 mark | Watch-only | the card has its own chips row + plan | not adopted (the card's own chrome) |

## What did NOT change

- Backend: every file. The frames GET still serves 15 / 5 / 1; `tile_tf`, `card_frames.build`, every push and every
  alert gate are untouched.
- Mode A small-card markup (snapshot-pinned), the room POST, the live poll, the 💋 / 🧘 splits, the 🚫 section, the
  focus scroll, the sub strip, the "15-min read" chip.
- `GGC_STRETCH_ORDER` — charts among the frames drawn still stack 15 → 5 → 1.
- `GGC_LAYOUT_KEY` / 1 · 2 · 4 · 9 and paging on the card grid.
- `GGC_FETCH_FAILED` — still "Could not load the three charts." (value-pinned; the GET does load three) → HIS CALL 17.
- The 👀 Watch: its frames choice, its keys, its menu, its ⤢ — byte-identical. `useGgwFrames()` keeps no parameter.
- The retired 1-min page and its ⤢ (three frames, no menu).

## Code

- Engine (`frontend/src/lib/ggwFrames.ts`): `GGC_FRAMES_KEY`, `GGC_STRETCH_FRAMES_KEY`, `GGC_VOL_AVG_KEY`, their
  readers / writers, `ggcFrameOptions` (the menu's options, shortest bar first, read off the served tf tokens),
  `ggcFramesFor` (the draw rule), `GGC_FRAMES_WORDS` (three hover phrases). Reuses `parseGgwFrames`, `ggwFramesOn`,
  `ggwFramesShown`, `ggwToggleFrame`, `ggwFrameOptions`, `GGW_FRAME_DEFAULT`, `GGW_FRAMES_EVERY` by name.
- Hook (`frontend/src/hooks/useGgwFrames.tsx`): `useGgcFrames()` (no argument; board, stretch, volAvg and their
  toggles) and `useGgcHeldOptions` (keeps the last non-empty options so a page turn does not unmount the open menu),
  on one private helper shared with `useGgwFrames`.
- Menu (`frontend/src/components/GgwFramesMenu.tsx`): one opt-in `extra` prop (frames drawn beyond the choice, ticked +
  greyed). The Watch never passes it; absent → today's DOM.
- Cards: `frontend/src/lib/gajjalaCardView.ts` (`GGC_OWN_FRAME_ON`, `ggcOwnTf`, one clause of `GGC_WATCH_TITLE`);
  `frontend/src/components/GgCardGrid.tsx` (`GgCardGridFrame framesMenu`, `GgCardTile frames` / `volAvg`);
  `frontend/src/components/GgCardView.tsx` (`fx`); `frontend/src/components/GajjalaBoard.tsx` mounts it all from ONE
  place, only on `GGC_WATCH_VKEYS` (🚩 5-min + 🧪).
- `frontend/src/components/GajjalaWatchTile.tsx`: two doc comments reworded, no code change.

## Legacy test seam

Board tests written before 11-28 pin three frames in ⤢ / Mode B and the average line. They keep pinning that mode with
ONE line (the bare `vi.mock`, never an aliased `vi` — an aliased one is not hoisted):

```ts
vi.mock('../lib/ggwFrames', async (orig) => (await import('../test/ggcFramesLegacy')).ggcFramesLegacy(orig));
```

`frontend/src/test/ggcFramesLegacy.ts` makes the three CARD readers return every served frame (the lib's own `*`
token — no frame list typed) and the average line on; every other export, the Watch readers included, is passed
through unchanged. It is a sibling of the Watch's seam (`frontend/src/test/ggwFramesLegacy.ts`), which is NOT edited.
That file's name must never be typed in a non-test `src` file, not even in a comment (a contract walks `src` for it).
Never imported by app code, never a global setup. A legacy file still red WITH the seam is reported, never fixed by
editing an assertion. The default mode has its own tests:
`frontend/src/lib/ggwFrames.cards_2026_11_28.test.ts`, `frontend/src/hooks/useGgwFrames.cards_2026_11_28.test.tsx`,
`frontend/src/components/GgwFramesMenu.extra_2026_11_28.test.tsx`,
`frontend/src/lib/gajjalaCardView.own_frame_2026_11_28.test.ts`,
`frontend/src/components/GajjalaBoard.cards5m_2026_11_28.test.tsx`,
`frontend/src/components/GgCardView.frames_2026_11_28.test.tsx`,
`frontend/src/components/GgCardGrid.frames_2026_11_28.test.tsx`. Real payloads (byte-for-byte copies) under
`frontend/src/components/__fixtures__/`: `gajjala_card_frames_FOFO_2026_11_27.json`,
`gajjala_card_frames_WHLR_2026_11_27.json`, `gajjala_board_horizontal_fade_2026_11_27.json`.

## Measurements

Plan: the worktree Vite preview against the live API, read-only, `gg-card-watch` = `1`, at most one open of each of
`/chart-maps?tab=gajjala&sub=potential` (FOFO / LONA / MNDR — his screenshot),
`/chart-maps?tab=gajjala&sub=horizontal_fade` (a 15-minute card) and `/chart-maps?tab=gajjala_audited`; light + dark.
Every number below is NOT MEASURED until the browser check of the cards build is handed over — never estimated.

### Chart boxes and cards per screen (Mode B) — NOT MEASURED

| viewport | pick | before: one chart box w × h (of three) | after: the 5-min chart box w × h | a 15-minute card: its two boxes w × h | cards per screen before / after |
|---|---|---|---|---|---|
| 1440×900 | 2 | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| 1440×900 | 4 | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| 1440×900 | 9 | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| 1920×1080 | 2 | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| 1920×1080 | 4 | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| 1920×1080 | 9 | NOT MEASURED | NOT MEASURED | NOT MEASURED | NOT MEASURED |
| 430×932 | 1 | NOT MEASURED | NOT MEASURED | NOT MEASURED | card height before / after: NOT MEASURED |

### Phone ⤢ (430×932) — NOT MEASURED

| | chart box w × h px | empty height under it px |
|---|---|---|
| card ⤢, default (5-min alone) | NOT MEASURED | NOT MEASURED |

### Checks — NOT MEASURED

| check | result |
|---|---|
| on a desktop the chart fills its fitted row (no empty space) | NOT MEASURED |
| the card-board head stays one line with the menu in it | NOT MEASURED |
| the open menu paints over the pager and a hovered card (light + dark) | NOT MEASURED |
| live: a hidden 15-min frame ticked on mid-bar equals a board that had it on from the start (browser) | NOT MEASURED (pinned in jsdom by the board and ⤢ tests) |
| after deploy on https://pounce.ajaykandakatla.dev: ⤢ a card, tick / untick, reload keeps the choice, 👀 Watch's choice unchanged | NOT MEASURED |

## HIS CALL (nothing below is decided for him; "built" = the default in this build)

1. **A card read on 15-minute bars** — every ➖ Fade read taken on the 15-minute (the default on ➖ Horizontal Fade,
   also on 🧠 and other subs), and every card when the bar-size toggle is on 15-minute. Its A+ tag and cross marks
   exist only on its 15-min chart. **Built (a):** such a card keeps its 15-min chart above the 5-min, on the tiles and
   in ⤢ (11-27: TTEC, SILO, WHLR two charts; AREC, FISN one). **(b) strict:** 5-min alone on every card — the A+ tag
   is off the card until he ticks 15-min (WHLR: 3 marks → 0); one constant, `GGC_OWN_FRAME_ON` false. **(c)** such a
   card shows its 15-min chart INSTEAD of the 5-min (one chart per card everywhere); a small rule change, not built.
2. **Reach — DECIDED 11-28 (D2) on his words** “default view should be exact same as Watch list pretty much in all
   Gajjalas”: `GGC_WATCH_DEFAULT_ON` is true again, so a browser with nothing stored opens on the 👀 Watch layout (one
   5-min chart per tile). A device that stored `0` (the 📺 button) keeps the small cards. The chart-height check of his
   11-23 complaint is the main session's browser check (NOT MEASURED here).
3. **The `5-min ▾` button above the cards.** His words put the checkboxes "in expand". Built: also one button in the
   Watch-layout card head (a control, no sentence), as on the 👀 Watch. Alternative: no button on the board — tiles
   always 5-min, the other frames only in ⤢.
4. **Phone ⤢.** One 190-unit chart with empty room under it (the Watch's ⤢ does the same since 11-27). His 11-23
   complaint was chart height; the measured px go to him. A taller phone chart is his number.
5. **Hidden frames still fetched.** The GET still serves and fetches all three frames while two are hidden: one
   on-demand 1-min read per shown card per board read, as today. Trimming is a later call.
6. **Own remembered choice.** Built: the cards remember their frames on their own keys; the Watch's choice and the
   cards' never change each other. Alternative: one shared choice for Watch + cards.
7. **🚩 and 🧪 share one card choice** (as the per-screen pick and the Watch-layout switch already do). Alternative: per
   page.
8. **Captions hide with their chart** (Watch behaviour — built): the 15-min / 1-min 9/21 dot and sentence ("9 EMA over
   the 21 EMA since …") and each frame's own as-of / ⚠️ stamp. The card's 5-min caption is thinner than the Watch's (no
   K5 label, held chip or base count — those stay under the chart). Alternative: keep a one-line 15-min / 1-min 9/21
   read on the 5-min card.
9. **Average-volume line.** Built: off on the Watch-layout tiles and in the card ⤢, a tick restores it (the cards' own
   choice). The 📺 small cards keep the line (no menu there). Recommended: adopt Watch there too — needs his yes (his
   10-13 call was "on every chart") and moves the small-card snapshot pin.
10. **Per-screen picks and scroll.** Unchanged: 1 · 2 · 4 · 9, paged, default 2. Recommended: adopt Watch
    (6 · 9 · 12 · 16 · 20, default 6, one scroll) as a follow-up — it needs HIS number for a card row's floor (a card
    carries chips and its plan under the chart; the Watch's floor would light picks that do not fit whole).
11. **The chart's floor** on a fitted card stays `GGC_FRAME_MIN_PX` (160 px) per chart. A taller floor (for example the
    📺 card's `VIDEO_LOOK_H`, 283) is his number; the measured boxes go to him first.
12. **📺 small card vs the Watch tile** — not changed: no VWAP line, no dashed daily zones (the board payload does not
    serve them), 283-tall chart, auto columns. Recommended: adopt Watch — a separate backend + goldens build, his yes.
13. **Dense-tile chrome** (one-line head, actions on hover) — not adopted on cards (the SEPA page link and ➕ Watch stay
    visible).
14. **⤢ remembers its frames** (as the Watch's ⤢). Alternative: ⤢ always opens on 5-min alone. And 5-min itself can be
    unticked while another frame is on (as on the Watch) — D1: on a card read on 5-minute bars the card then draws
    exactly the ticked frames (5-min alone is always reachable again by ticking it); on a card read on 15-minute bars
    its 15-min stays drawn (HIS CALL 1) and its greyed-ticked box is a click that ticks 15-min into the choice, after
    which it can be the only frame. No box can be stuck ticked and greyed with its frame unreachable.
15. **Never-blank rule.** Built: a card whose ticked frames have no bars yet draws every served frame, as before; in ⤢
    the menu shows them ticked and greyed. Alternative (the Watch's own behaviour): only the ticked frame's "no bars"
    words.
16. **The retired 1-min page's ⤢** keeps three frames and no menu (not touched).
17. **Words.** The card's screen-reader label becomes "Open SYM — 5-minute chart, other frames via the ▾ box (⤢)" (was
    "15, 5 and 1-minute charts"); on the retired 1-min page, whose ⤢ still draws three frames, the label now undersells
    it. "Could not load the three charts." (a failed load) is left as is. Three new hover phrases (the menu
    section above).

## UNMEASURED

This is a display. No signal, entry, gate or push reads which frames a card shows, and no study has measured whether
one 5-min chart per card helps a decision. Prior on any new signal from it: null.
