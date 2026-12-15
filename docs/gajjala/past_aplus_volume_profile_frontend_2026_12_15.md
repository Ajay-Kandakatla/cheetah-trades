# 📊 🅰️ Past A+ — volume profile on every chart, the frontend (2026-12-15, spec aplusvp rev 2 §3.3, WP fe-wire)

> "Can I get volume profile in past A+ too please default on on all the charts"

Display only. No alert, rule, gate, sort, seat or push reads it. 🔴 Outside Gajjala's playbook. UNMEASURED.
The backend half (what the card GET serves, when it serves `null`) is `past_aplus_volume_profile_2026_12_15.md`.

## What the page does

- Each 🅰️ card already makes ONE frames GET (`/chart-maps/gajjala/frames/{symbol}`). Its answer now carries the 👀 Watch's
  own served block as `vprofile` (the Watch row's shape). **No new request.**
- `lib/gajjalaCardView.parseGgc` parses it with the Watch's own `parseGgwVProfile` (junk → `null`). Key absent → the
  payload parses exactly as before. `ggcRow` is unchanged: a card row never carries the block.
- `hooks/useGgCardWatch` returns `vpBy` — symbol → the SAME parsed object of each loaded card (keyed by the served
  symbol). Built from the loads only: a quotes batch recomputes nothing; a failed re-read keeps the load and the
  profile; not active → `GGC_VP_NONE`.
- `components/GajjalaBoard` — **only while `activeSub === GG_PAST_APLUS_SUB`** — provides the Watch's `GgwVpCtx`
  (`{ on, by: vpBy }`) around the card grid and the ⤢ view, adds the 📊 box to the `5-min ▾` menu, and hands the ⤢ view
  the tick (`vp`). Every other sub: provider value `null`, no box — today's page.
- `components/GgCardView` — opt-in `vp`: provides `GgwVpCtx` for its OWN payload's block and adds the 📊 box to the ⤢
  menu. Absent → today's view (it reads no storage key).
- The Watch tile (`GajjalaWatchTile`: House frame + TV chart) reads the context only — no code change there. House and
  TV both draw it; stretch to fit applies (his 11-29 pick).

## The tick — the cards' OWN (`ggc.vprofile`)

- `GGC_VPROFILE_KEY = 'ggc.vprofile'`; only `'0'` is off — absent / anything else / a blocked store = ON (his "default on").
- `hooks/useGgcVProfile` = the Watch hook's shape on that key. Unticking on 🅰️ writes only `ggc.vprofile`; the 👀 Watch's
  `ggw.vprofile` is never read or written here, so a Watch tick stored off never blanks this page (HIS CALL 2).
- The box's hover is `ggcVProfileTitle()` = "Volume profile on every 🅰️ Past A+ chart — remembered in this browser",
  built from `TAB_META.gajjala_aplus.label` (never retyped; a tab rename moves it). The label is the Watch's.
  `GgwFramesMenu`'s `vprofile` prop gained ONE optional `title`; absent → the Watch's hover (the Watch passes none).
- `GGC_VP_NONE` — the ONE frozen empty map, imported by the hook, the board and the ⤢ view.

## When a 🅰️ chart has NO profile

- The card's GET served `null` (no minute bars; a same-session Watch block that stopped loading — see the backend doc).
- Small cards (👀 Watch layout off): no card GET → no profile in the grid (⤢ still draws it).
- The 📊 tick off.
- The 📊 refresh button stays Watch-only (no footer, no POST on this page).

## Tests (vitest)

| file | cases |
|---|---|
| `src/lib/gajjalaCardView.vprofile_2026_12_15.test.ts` | 13 |
| `src/hooks/useGgcVProfile.test.tsx` | 4 |
| `src/hooks/useGgCardWatch.vprofile_2026_12_15.test.tsx` | 8 |
| `src/components/GgwFramesMenu.vpTitle_2026_12_15.test.tsx` | 4 |
| `src/components/GgCardView.vprofile_2026_12_15.test.tsx` | 7 |
| `src/components/GajjalaBoard.pastAplusVp_2026_12_15.test.tsx` | 18 (2 read the probe fixture; skipped while it is absent) |
| `src/components/GajjalaWatchTile.tvvp_2026_12_07.test.tsx` | pin reworded + 1 case added |

Real inputs only: the be-page board `gajjala_past_aplus_luk_2026_12_14.json`, the card payload
`gajjala_card_frames_WHLR_2026_11_27.json`, a served block from `gajjala_watch_night_2026_12_06.json`, and the probe's
`gajjala_card_frames_vprofile_2026_12_15.json` (watch / on-demand / stopped). Negatives: 🧠, a setup sub and 🩳 draw
nothing; the Watch's tick off leaves 🅰️ on; untick writes only `ggc.vprofile`; a `null` card draws no layer; small cards
draw none; the request list equals a mount with no served key.

Mutations run (each turned the named tests red, then restored): board scope forced true → the 4 other-sub negatives;
the hook reading the Watch's key → 4 hook + 3 board [C4] cases; `vpBy` keyed off a constant → 6 hook cases; GgCardView
without its provider → the 2 ⤢ positives.

Contracts: until the main session widens '📊 Watch volume profile (2026-11-29)' §3, exactly the 4 expected lines are red
(`card_frames.py`, `gajjalaCardView.ts`, `GajjalaBoard.tsx`, `GgCardView.tsx` import the 📊 profile).
