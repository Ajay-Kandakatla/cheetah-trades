# ⬆ 👀 Gajjala's Watch — move a name to the top (2026-11-29)

Spec: `ggwup` rev 2 (worktree `.wt-ggwup`, cut from 262d0998). Backend + frontend. **Display only**: no alert, rule, gate,
threshold, push, lane, trade or cap changed. Paper only.

## His words (Ajay 2026-11-29, Sun, verbatim)

> "Also in the watch list I want to have a custom sort like a Move Up button to move something to top"

## His picks (Ajay 2026-11-29)

- **HIS CALL #5 + #10 → Variant B, "Separate 'moved' mark".** A ⬆ is stored on the server as its OWN mark (the list doc's
  `moved: {FOLD: UTC}` map), never by re-writing the ➕ time. So the tile's "👤 added …" word keeps the TRUE ➕ time, and
  none of his browsers' chip-pick / `ggw.seen` / new-add rules see a ⬆ as an add.
- **Tap guard B (the verifier's 1920 finding, §5 b below): board-wide.** After ANY ⬆ tap, EVERY ⬆ on the board ignores
  taps until the board's next re-read completes after that ⬆ answered (or that ⬆ is refused / fails). No typed wait.
- **375 px overflow: leave it** (pre-existing; his phone is 430) — open item below.
- **HIS CALL #2 → "Make it mine, on top" (2026-11-29, later).** See the next section.

## ⬆ on a name the 🤖 added = ➕ (Ajay 2026-11-29, later)

His words, verbatim, on AEHL (a 🤖-added row, "added after hours 16:11"): "Where is the button to move up". His picks:
"Make it mine, on top" and "Only on hover".

- **Which rows**: every row the 🤖 added (`row.auto != null` — 🎯 A+ seat, 🤖 intraday / after hours, ✅ all rules,
  ⛔🩳🔒) now has ⬆, wherever it sits. (📅 runners are their own roster, not board rows.)
- **What a tap does**: EXACTLY the existing ➕ add for that name — the board's own add write (`write('POST', sym)`, the
  box add's route `POST C.API_SYMBOL_PATH`, the same `store.add`). No new route, no backend change. The name becomes one
  of his, first in 👤 Your names. At the cap (18) the existing rule applies unchanged: his longest-held non-🎯 name makes
  room. The served answer words print exactly as the box add prints them (added / already / full / replaced X); a
  network fault prints nothing (as the box add). The add box's draft is NOT cleared by a tile tap.
- **Optimistic**: the tile jumps to the top of 👤 at once (`ggwMoveTop` lifts a 🤖 row too and gives it the group of his
  first row, so a phone draws it under the 👤 header until the next GET serves it as his). `added` / `already` /
  `replaced` keep it there (the next re-read serves it as his); `full`, `bad_symbol`, `error`, junk, an HTTP error or a
  network fault snap it back to its served row and place (`ggwPutRow` + `ggwOrderLike`). Like any add, a successful one
  outlines the name and scrolls to it once (the box add's own `justAdded` step).
- **Tap guard**: the board-wide guard covers this tap too — every ⬆ ignores taps until the re-read after the add
  answered, or the refusal / fault snaps it back.
- **Visibility**: unchanged — hover / focus reveal on the mouse 5-minute grid, like ▶ Rules (`ggwFrames.css` untouched).
  Hidden only on the first SHOWN of his own names; a 🤖 row always offers ⬆.
- **Words**: no text on the tile face. Hover title on a 🤖 row: "Move to top — adds it to your names"
  (`GGW_MOVE_TOP_ADD_TITLE`); his own rows keep "Move to top". aria-label "Move SYM to top" on both.
- **Display only**: an add does what an add does today; nothing new alerts, pushes, gates or changes a lane.
- Files: `frontend/src/lib/ggwMoveTop.ts` (`GGW_MOVE_TOP_ADD_TITLE`, `ggwMoveTopViaAdd`, `ggwMoveTopTitle`, `ggwPutRow`,
  `ggwCanMoveTop` / `ggwMoveTop` widened), `frontend/src/components/GgwMoveTop.tsx` (the title),
  `frontend/src/components/GajjalaWatchBoard.tsx` (`writeTop` → `write('POST', sym, true)` for a 🤖 row; `onAnswer` /
  `onFail` take the `adopt` flag; `onAdoptAnswer`; `snapBack(orig)`), the ✨ label, the contract block.
- Tests: lib (🤖 rows get ⬆ — PIN MOVED; the lift, group copy, no-org / no-his-row / already-first negatives,
  `ggwPutRow`, `ggwMoveTopViaAdd`, the title), button (🤖 title; PIN MOVED), board 16–22 (⬆ on every 🤖 row; ONE ➕ POST,
  never `/top`; his row still `/top` only; `replaced` words; `full` / `bad_symbol` / `error` / 500 / junk / network snap
  back with the served words or none; guard; in-flight minute GET; no words on the face, hover rule unchanged) and the
  PIN MOVED tests 1 / 10 / live.

## What ⬆ does

- **Where**: in the head of each of HIS tiles on 👀 Watch, in the tile's existing action slot, right after the 🚫:
  🚫 · ⬆ · ▶ Rules · ⋯ · ⤢ · TV ↗ · Yahoo ↗ · ✕. Icon only (title "Move to top", aria-label "Move SYM to top").
  `frontend/src/components/GajjalaWatchTile.tsx` is not edited (the button rides the `actions` slot); the ⤢ view never
  gets it.
- **Which rows**: his own names (`row.auto == null`), and since 2026-11-29 later every machine row too — 🎯 A+ seats,
  🤖 potentials, ✅ all rules, ⛔🩳🔒 carry `auto`, and their ⬆ is a ➕ (section above). The **first of his names SHOWN** (after a chip pick and the phone's folded
  sections) has no ⬆ — it is absent, never greyed (the 11-18 "a greyed control looks broken" lesson). Under a pick of
  [B, C] it is B that has none, even if A is first in the list.
- **One tap** puts that name first among his names (👤). Straight to the top, not one step up.
- **Order rule** (Variant B): his names are served by the NEWER of their ➕ time and their ⬆ mark, newest first. A ⬆ puts
  the name first; a later ⬆, a ➕ of a name already on his watch, or a new ➕ puts THAT name first. An OLDER ⬆ never lifts a
  name over a name ➕'d after it. A name from before 11-19 (no ➕ time) is ordered by its ⬆ mark and still shows no add
  time. Sections are unchanged (👤 his names first, then the machine sections). The chips, the 6 · 9 · 12 · 16 · 20 grid and ⤢ ◀ ▶ follow
  the served rows. The board has had no pages since 11-25, so "to the top" = the first tile of the one scroll. The view does
  not scroll; the moved tile flashes its outline if on screen.
- **The 👤 time word**: unchanged by a ⬆ — it keeps showing his real ➕ time (Variant B). No new word is shown for a
  moved name (none on the tile face — STANDING "🧹 no explanations on landing"; a ⋯-drawer word was optional and was not
  added — open item).

## The store rule (backend, WP `be`)

- **What is stored** (Variant B): ⬆ = `store.move_top(symbol, by=)` through `store._mark` — `moved[fold(sym)] = now` (the
  marks of names no longer listed pruned) in ONE compare-and-set whose filter holds the stored `symbols`, `added` AND
  `moved` exactly as read. `$set` = `moved`, `updated_at`, `by` only — **`added` (his ➕ time) and `symbols` are never
  written** (a test pins `added` byte-identical). Two ⬆ at once keep both marks (the loser re-reads).
- `store._bump` is now the ➕-again stamp only (`add`'s `already` branch): it refreshes `added[fold(sym)]` and drops that
  name's ⬆ mark. A new ➕ also drops the name's mark; a remove and a replace at the cap drop the gone name's mark — so a
  re-add after a remove starts clean, and `moved_at` is served only while the ⬆ is the newest act on that name.
- A doc that never had a ⬆ is written EXACTLY as before (no `moved` key in the filter or the `$set` — the 11-19 exact
  filter pin holds). Once the doc carries `moved`, every add / remove holds it in its filter too.
- `symbols` (first-add order = the cap-18 age) is **never written** by a ⬆: at 18 the name that makes room is still his
  first-added non-🎯 name. A ⬆ never adds, removes, evicts, spawns a build child, writes a broker note, rings or pushes. It
  no longer touches `added`, so the in-window `--new-only` build child never refetches a ⬆'d name (loop.py reads `added`).
- **Payload**: `colls.moved_of(doc)` reads the marks; `colls.top_stamps(added, moved)` = the newer time per name, which
  `colls.newest_first` orders his rows by. His row gains `moved_at` (ISO UTC, ms) ONLY when it has a mark — the key is
  absent on every other row and on every machine row, so the three goldens are byte-equal (verified: the allrules /
  si_ssr suites pass untouched). `added_at` and the sections' `org.when` are computed from `added` as before.

## The route and its answers

`POST /chart-maps/gajjala-watch/symbols/{symbol}/top` (`C.API_TOP_PATH` = `C.API_SYMBOL_PATH + "/top"`; the FE builds it on
`ggwSymbolPath` — `lib/ggwMoveTop.ggwMoveTopPath`). Owner only (`require_primary_admin` → 404 for anyone else).

| state | when | keys |
|---|---|---|
| `moved` | the name is on his list; the mark landed | state, symbols (stored order), symbol, text, `moved_at` (ISO UTC, ms) |
| `absent` | not on his list (also a non-ticker, an auto-only name) — nothing written | state, symbols, symbol, text |
| `error` | a read / write fault or the compare-and-set lost `_CAS_TRIES` times — nothing overwritten | state, symbols, symbol, text |

## What the board does (frontend, WP `fe`)

- **Optimistic move**: the tile moves first among his rows AT ONCE (`ggwMoveTop`), then ONE POST on the board's existing
  write queue (the ✕'s `then(task, task)` queue; ONE full re-GET when the queue drains). The add box stays usable (`busy` is
  not set). A ⬆ still in flight stays on top across a minute GET (the ✕'s in-flight rule, by load sequence).
- **Snap-back**: a served `absent` / `error`, junk, an HTTP error or a network fault puts the rows back in the last served
  order (`ggwOrderLike`; any other ⬆ still in flight stays on top).
- **Head line** [C4]: a successful ⬆ prints nothing and leaves any line; a served `absent` line prints only when no other
  line is showing (never over the 11-18 "replaced" line); a served `error` always prints; a network fault prints nothing.
- **Board-wide tap guard** (his pick B, 2026-11-29; replaces the 11-29 slid-in guard): after ANY ⬆ tap, every ⬆ on the
  board ignores taps, silently, until the board's next re-read completes after that ⬆ answered (the first board load
  issued after the `moved` answer — the same load-sequence rule as the ✕), or that ⬆ is refused / fails (the snap-back
  clears it at once). It does not matter which tile ended under the finger (the 1920 3-column case, §5 b). No typed wait.
  Cost: sorting several names takes one round trip per ⬆.
- **Pick rules**: nothing to do in the browser — a ⬆ never changes `added_at`, so the activation pass (keyed on symbol +
  `added_at`) never treats it as an add on any browser. The 11-29 `ggw.moved` key, its undating and the in-flight undating
  were removed (dead under Variant B). The 11-22 residual still works: a later ➕ time (a ➕ again elsewhere) still counts
  as an add. ⬆ **never** writes `ggw.pickAt` (that key is HIS view actions only).
- **Scroll hold**: only the ⬆'s own commit (one that really moved a tile) skips the scroll hold, so the new top tile is
  not pushed off-screen when he is at the top.
- **Add box "/"** [C5]: input holding "/" sends nothing (draft kept, nothing printed — today's visible result: it 404'd
  silently). A ticker never holds "/", and `%2F` is decoded by the server and would reach the ⬆ route.

## Files

- Backend (WP `be`): `backend/chart_maps/gajjala_watch/store.py` (`_mark`, `_kept_moved`, `_bump`, `_cas(moved=)`,
  `move_top`, `STATES_TOP`), `colls.py` (`moved_of`, `top_stamps` — Variant B), `api.py` (the route), `constants.py`
  (`API_TOP_PATH`), `payload.py` (`STORE_TEXT["moved"]`, the order key, `moved_at` on his marked rows);
  tests `backend/tests/test_gajjala_watch_move_top_2026_11_29.py`, route list widened in
  `backend/tests/test_gajjala_watch_api_2026_11_15.py`.
- Frontend (WP `fe`): `frontend/src/lib/ggwMoveTop.ts` (new), `frontend/src/components/GgwMoveTop.tsx` (new),
  `frontend/src/components/GajjalaWatchBoard.tsx` (refs, loadAll, writeTop / onTopAnswer / onTopFail / snap-back, the
  board-wide tap guard, the hold skip, tileOf, onAdd; the activation pass is back to its pre-⬆ code).
  `frontend/src/styles/ggwMoveTop.css` (new 2026-11-29, imported by GgwMoveTop.tsx, the §5.4 rule verbatim; added
  because 430 × 932 failed by 1.5 px, see §5 below).
- Not edited: GajjalaWatchTile.tsx, GajjalaWatchCompact.tsx, GajjalaWatchLayout.tsx, lib/gajjalaWatch.ts, lib/ggwFrames.ts,
  hooks/useGgwScroll.ts, PatternChart.tsx, styles/gajjalaWatch.css, styles/ggwFrames.css.
- Main session: the ✨ entry `gajjala-watch-move-top-2026-11-29` in `frontend/src/lib/newFeatures.ts` and the
  "⬆ 👀 Watch move to top (2026-11-29)" block in `frontend/scripts/contracts.mjs`.

## Tests

- `frontend/src/lib/ggwMoveTop.test.ts` — who gets ⬆ (incl. NEGATIVE: first shown, machine rows, not shown, [C6] pick),
  `ggwMoveTop` (same object when nothing moves, never mutates), `ggwOrderLike`, the path [C8], the parser (state + text);
  NEGATIVE: the `ggw.moved` helpers / `ggwSlidIn` are gone and the lib never touches localStorage.
- `frontend/src/components/GgwMoveTop.test.tsx` — icon only, title, aria-label, class, never disabled; NEGATIVE nothing
  on the first shown / machine / not-shown rows.
- `frontend/src/components/GajjalaWatchBoard.move_top_2026_11_29.test.tsx` — the real board, tests 1–15 of the spec:
  count, optimistic move + one POST + one re-GET, refusal / 500 / network / served error / junk snap back, standing line
  kept, a second quick ⬆ ignored + a minute GET keeps the in-flight move (6, PIN MOVED), dense 6 grid, pick kept on this
  browser AND on another browser fed a served ⬆ + `ggw.pickAt` / pick / seen untouched + no ⬆ key stored + the 11-22
  residual still drops a re-added pick + a re-stamped control (8–8e, PIN MOVED), the "👤 added" word unchanged after a ⬆ on
  the golden payload (8f), the golden payload (+ a `GGW_LIVE_JSON` live block), the board-wide guard (12, PIN MOVED) and the
  3-column layout-9 case — two quick ⬆ = ONE request, still blocked while the re-read is in flight, re-armed after (12c),
  refused ⬆ re-arms at once (12b), first shown under a pick, add box "/", the hold skip, source guards.
- Widened (comment `WIDENED 2026-11-29`): `GajjalaWatchBoard.notEligible.test.tsx` (the AMD action order; the first child
  with no 🚫) and `GajjalaWatchBoard.run_rules_2026_11_24.test.tsx` (▶ right after the 🚫 and the optional ⬆).
- Backend `backend/tests/test_gajjala_watch_move_top_2026_11_29.py` (41): spec §4 WP `be` tests 1–20 moved to Variant B,
  plus: `added` byte-identical and the `org.when` word / `added_at` unchanged after a ⬆ (1, 1c); an older ⬆ never lifts a
  name over a newer ➕ (3b); ➕ again after a ⬆ re-tops by ➕ time and drops the mark (3c); remove clears the mark, a re-add
  starts clean (3d); a stale mark never survives a re-add (3e); a replace drops the gone name's mark (7); two ⬆ at once
  keep both marks, with and without an earlier map (10); ⬆ racing a remove lands nowhere (10b); a racing ⬆ refuses an add
  that then keeps the mark (10c); a never-⬆'d doc is written exactly as before (13c); once marked every write filters on it
  (13d); `top_stamps` / `moved_of` (13e); `moved_at` only on the moved row, strict JSON on the real GET (18).

## Verification numbers (§5)

- §5.4 measured 2026-11-29 on his surface: worktree preview `ggwup-frontend-live8000` (:5190, this worktree, live GET
  from :8000; the preview's vite config answers every gajjala-watch POST/DELETE with 204, and the ⬆ POST was stubbed in the
  tab's JS as the spec says). His 9 names: BNAI (first) · VESI · YFOR · MNDR · LONA · FOFO · VIVK · PDC · WHLR.

  a) Layout, his non-first compact tile with every control (🚫 ⬆ ▶ Rules ⋯ ⤢ TV Yahoo ✕):

  | viewport | tile right | `.ggw-actions` right, no CSS | with `styles/ggwMoveTop.css` | first tile (no ⬆) | actions row height | head height with / without ⬆ |
  |---|---|---|---|---|---|---|
  | 430 × 932 | 408 | **409.5 — FAIL** | **403.1 — pass** | 396 | 38 on every tile | equal on all 8 (e.g. MNDR 90.2 / 90.2 = BNAI 90.2) |
  | 375 × 812 | 353 | — | **403.1 — FAIL** | 372.7 (already over) | 38 on every tile | equal on all 8 |

  430 failed by 1.5 px, so `styles/ggwMoveTop.css` was added with the spec's one rule verbatim; it now passes. Head
  heights differ from tile to tile only by their chips; hiding ⬆ changes no head height, so ⬆ adds no wrap. **375 still
  fails:** the actions row was already 19.7 px past the tile without ⬆; with ⬆ his ✕ starts at 374.4 px on a 375 px
  screen, so it is off-screen there. Not fixed: the spec has no 375 rule. His call.
  Desktop 1920 × 1080, dense 6 grid, 5-min: ⬆ is hidden until hover, shows on hover and on focus-within, like 🚫 / ▶
  Rules / TV. Three frames (1·5·15): always visible. There is no ⬆ on the first shown tile in either layout.

  b) Scrolled-down tap on his 6th name, FOFO, with the `/top` fetch stubbed (`window.__tops`):

  | viewport | scrollY before → after | under the finger after the tap | second tap at the same point | `__tops` | order after |
  |---|---|---|---|---|---|
  | 430 × 932 | 2889 → 3186 | VIVK's chart (its ⬆ is 46 px higher) | hit the chart, no ⬆ | 1 | FOFO first, rest kept |
  | 1920 × 1080 | 924.5 → 462.5 | **VESI's ⬆** | **moved VESI to the top** | 1 | VESI, FOFO, BNAI, … |

  Chrome's scroll anchoring decides where the page lands, and in neither viewport did the slid-in tile (LONA, his 5th)
  end up under the finger. The guard itself works: a tap on LONA's ⬆ while FOFO's ⬆ was in flight was ignored (`__tops`
  stayed 1, order unchanged). **On desktop the guard did not protect the double tap:** the tile under the finger was
  VESI, a row up, and it moved. `__tops` stayed 1 only because VESI's POST was queued behind the stubbed FOFO POST,
  which never answers. The spec's "`__tops` stays 1" passes in the letter only. The guard keys on the tile before FOFO in
  list order, but on a 3-column grid with anchoring the tile under the finger is a different one. **Fixed 2026-11-29 (his
  pick B): the guard is now board-wide** — any ⬆ is ignored until the re-read after the last ⬆; vitest 12c pins it on
  layout 9 (3 columns): two quick ⬆ → exactly one request. Not re-measured on his surface yet (main session).
  scrollTop 0 case (desktop): MNDR, his 4th, is below the fold at scrollTop 0 (top 1240 > 1080), so its ⬆ was clicked
  from JS. It became the first tile at left 40, top 315 and was fully visible (scrollY went 0 → 463). After a reload,
  his live order was back to BNAI first, so nothing was written.
- §5.2 real payload through the component (`GGW_LIVE_JSON=…`) and §5.3 container probe: main session.

## HIS CALL (spec §7) — status 2026-11-29

1. ⬆ = straight to the top of his names in one tap (not one step up) — default.
2. **DECIDED 2026-11-29 (later): "Make it mine, on top"** — ⬆ on a 🎯 / 🤖 / ✅ / ⛔🩳🔒 row = a ➕ (at 18 his
   longest-held non-🎯 name makes room, unchanged).
3. The first SHOWN of his names: ⬆ hidden, not greyed; placement in the action slot after the 🚫; none in ⤢.
4. On the 5-minute grid with a mouse, ⬆ shows on hover/focus like 🚫 / ▶ Rules / TV / Yahoo (ggwFrames.css). "Always
   visible" = one selector `:not(.ggw-movetop)` there.
5. **DECIDED 2026-11-29: Variant B** — the "👤 added" word keeps the real ➕ time; a ⬆ is its own mark.
6. The ⓘ hint "Names you added, newest first. …" stays as is (default). Option: "Names you added or moved up with ⬆, …"
   (regenerates 3 goldens).
7. A refused ⬆ snaps back; its words show only into an empty head line; a save error always shows; a network failure is
   silent; a successful ⬆ prints nothing.
8. After a ⬆ the view does not scroll. Option [C1]: scroll the moved tile into view.
9. Display only: nothing (alert, push, gate, lane, trade, cap) reads the order.
10. **DECIDED 2026-11-29: Variant B (option c)** — the server keeps ⬆ as its own mark; no browser sees it as an add.
11. **DECIDED 2026-11-29 (his pick B): board-wide guard** until the re-read — still no typed wait.

## Open items

- **375 × 812 overflow** (pre-existing, not fixed by his word — his phone is 430): the actions row was already 19.7 px
  past the tile without ⬆; with ⬆ the ✕ starts at 374.4 px on a 375 px screen.
- A tiny served "moved" word for a ⬆'d name (⋯ drawer only, never the tile face) was optional and is NOT built — the
  payload already serves `moved_at` if he wants it.
- `backend/scripts/watch_float_probe.py` (a read-only probe script) still orders his names by `added` only — it ignores ⬆
  marks. Not a board surface; left as is.
- The §5.4 b scrolled-down tap was measured on the slid-in guard; re-measure the board-wide guard at 1920 on his surface.
