# 🅰️ Gajjala's A+ — the frontend page (2026-12-13, ptag spec §3.3, WP fe-page)

> "Can you add an A+ page in Gajjalas like SI.."
> Asked which list: "Next to Gajjala's watch gajjala A+ and need to sort it by activity again on previous day.."

Display only. Nothing here orders, filters, gates, pushes or trades. UNMEASURED.

## The tab slot

- New Chart Maps tab `gajjala_aplus` ("🅰️ Gajjala's A+"), `GG_APLUS_TAB` in `frontend/src/lib/chartMaps.ts`.
- `CM_TABS`: immediately AFTER `gajjala_watch`, before `replays` (moves his 11-18 "replays next to Watch" slot by one — HIS CALL §7 #2).
- `isBoardTab('gajjala_aplus') === false` (its own board; no universe loader).
- Joins `GG_FAMILY_TABS` (no house ⓘ Rules / 🎯 Enterable) and `GG_WIDE_TABS` (full width; the ⇄ TV chart is allowed — HIS CALL §7 #23).
- `GAJJALA_TABS` is unchanged (five tests pin the three). The `tabSearch` border rule has its own branch on `GG_APLUS_TAB`:
  crossing into or out of the tab drops `sub` / `tf` / `sort`; a click on the tab it is on keeps them.
- `BURST_EXEMPT.gajjala_aplus` (`lib/momentumBurst.ts`): his order is the previous session's activity — the served order.

## Who sees it (the owner gate)

- `pages/ChartMaps.tsx`: hidden from a loaded non-owner like 👀 Watch / 🎬 / 🧱 — the filter is APPENDED to the
  contract-pinned chain, never a rewrite. Offered while `/auth/me` loads so a deep link never bounces.
- A loaded non-owner's `?tab=gajjala_aplus` lands on the first tab; no board mounts, no board GET.
- The GET by URL (`/chart-maps/gajjala?sub=past_aplus`) is the board route's own; the premarket words on it are served to the
  primary owner only (backend `tab.build owner is True`). Whether the route should refuse the sub to a non-owner: HIS CALL §7 #4.

## The lock prop

`GajjalaBoard({ variant = 'gajjala', lockSub })` — mounted as
`<GajjalaBoard key="gajjala_aplus" variant="gajjala" lockSub={GG_PAST_APLUS_SUB} />` (the key keeps React from reusing
the 🚩 board's state). With `lockSub`:

- the GET carries `sub=past_aplus` whatever the URL says;
- the sub strip is not drawn;
- the served sub is never written back to the URL (no `sub=` appears);
- `activeSub` is the locked sub;
- **unserved guard**: a board served for any other sub (an older API answers the default sub) draws NO card and prints
  "This page is not served yet" on the board's `gg-error` line — Bull Flag cards never show under 🅰️.

Without `lockSub` the 🚩 board is byte-for-byte the same flow (strip, write-back).

`GgSub` gains `'past_aplus'` and `GG_PAST_APLUS_SUB` (== backend `constants.PAST_APLUS_SUB`). `GG_SUBS`, `SUB_KEYS` and
`parseGgSub` are untouched: `?tab=gajjala&sub=past_aplus` still resolves to the default sub — the 🚩 tab can never show
the page by URL.

## What is drawn

- **Cards**: the board's own 5-minute Watch-layout cards, the served tiles in the served order (the FE sorts nothing), the
  served pill (`state_label`), the served criteria rows (one per A+ ring, keys `aplus_1..n`; the activity row; the owner's
  premarket row last — all with `ok: null` print "·", never "✓"), the tape-tag chip mount on every card.
- **All by default**: `GGC_ALL_SUBS = [GG_HIGH_SI_SUB, GG_PAST_APLUS_SUB]`; the page's own pick under
  `ggc.layout.past_aplus`.
- **The panel** (`GgPastAplusPanel`, `components/GgPastAplus.tsx`): ONLY inside the sub's closed ⓘ fold (landing
  declutter) — served title, window, activity day, counts, order note, shown line, the 🎯 notes fault line, the owner's
  premarket note (`ptag_note`), then the served rule in its own `<details>`.
- **The list** (`GgPastAplusState`): mounted AFTER the card grid (the `GgPotAll` "(6a) under the cards" pattern), outside
  the fold. ONE `<details>`, open only on the served boolean `quiet_open === true` (no card at all); `"true"` / 1 / null stay
  closed. Summary = served `quiet_summary`. One line per served row: the symbol as a link (`ggHref`; an unsafe href → plain
  text), the served `text`, the owner's served `ptag_text` in its own span, ➕ Watch. No row → no list.
- **No card**: the board's existing `gg-empty` line prints the served `empty_note` above the open list.
- Not edited: the on-open pass request (as on 🚩, HIS CALL §7 #20), the card grid code.

The FE composes no premarket word: `GgPastAplus.tsx` holds no 🅿 glyph and imports no tape-tag module (G6). Every string
passes the `servedText` guard — a NaN / number / null / empty value prints nothing. The only typed marks are the two fold
fallbacks ("ⓘ", "…"). At 430 px every element uses the `gg-dv*` / `gg-potall*` classes (min-width 0, overflow-wrap
anywhere); no fixed width.

## Tests

- `frontend/src/components/GajjalaBoard.pastAplus_2026_12_13.test.tsx` — the real board, locked: GET, strip, write-back,
  All, order, pill, criteria "·", tape mount, panel in the fold, list after the grid, open / closed, gg-empty, older API,
  null block, junk strings, no duplicate-key warning; the real be-page fixture test (skipped until
  `__fixtures__/gajjala_past_aplus_2026_12_13.json` exists — never hand-typed).
- `frontend/src/components/GgPastAplus.test.tsx` — the two components alone + source guards (no 🅿, no tape-tag import, no
  e-mail, no "bounce", 430 px classes).
- `frontend/src/pages/ChartMaps.gajjalaAplus_2026_12_13.test.tsx` — owner / loading / co-owner / nobody; the locked mount.
- `frontend/src/lib/chartMaps.gajjalaAplus_2026_12_13.test.ts` — slot, lists, meta, ⚡ reason, border rule, untouched 🚩 lists.
- `frontend/src/lib/gajjalaCardView.high_si_all_2026_11_30.test.ts` — re-pinned to the two All subs.

## 2026-12-13 refix — the A+ landing matches 🚩

Before: on `?tab=gajjala_aplus` the tab blurb's first sentence printed above the board and the 🔥 Hot Sectors strip was
drawn (`ChartMaps.tsx` `ggHeadTab` and `hideHot` were keyed on `tab === 'gajjala'` only), so the page looked like 👀 Watch
rather than 🚩. Now both read `tab === 'gajjala' || tab === GG_APLUS_TAB` (the constant imported from `lib/chartMaps`):
for the owner (and while /auth/me loads) 🔥 is hidden, still mounted, and the blurb rides `GgHeadPageContext` into
the board's closed ⓘ header fold. This follows the standing "no explanations on landing" rule (2026-11-24). The 📅 runners
strip and the continuous-chart host stay 🚩-only (`showRunners` unchanged), so the A+ page shows nothing where 🔥 was. A
loaded co-owner never reaches the page (fallback tab, 🔥 and blurb as usual). Tests:
`ChartMaps.gajjalaAplus_2026_12_13.test.tsx` "the landing is decluttered like 🚩" (owner, loading, no runners strip,
🚩 unchanged, 👀 Watch / first tab unchanged, co-owner fallback). HIS CALL whether he wants it this way (it was flagged
LOW).

## His calls (none decided here)

§7 #2 tab slot · #3 name + glyph · #4 who sees it · #9 the list under the cards (closed / open) · #10 how many cards ·
#12 page words · #19 premarket words on the page · #20 the on-open pass request · #23 the TV-style chart.
