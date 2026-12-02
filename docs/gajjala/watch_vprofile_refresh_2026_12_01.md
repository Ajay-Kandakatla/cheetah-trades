# 📊 Watch — recompute one name's volume profile on demand (2026-12-01, spec vpbtn)

Ajay, verbatim (2026-12-01):

> "The new build you are doing can you make it on demand to re calculate for newly added Stock from Zeonddo live..
>
> So I can refresh it if the volume profile is stale like the rules button give me a volume profile button. at the bottom"

"Zeonddo" is not a name in the repo — read as "a newly added stock, live" (not guessed further).

Display only, 🔴 outside Gajjala's playbook, UNMEASURED. Rings nothing, changes no rule, gate, sort or push.

## Route

`POST /chart-maps/gajjala-watch/vprofile/{symbol}` (`C.API_VP_REFRESH_PATH`) — `require_primary_admin` (404 for anyone
else, before the handler). `api._vp_body` → `vp_refresh.refresh(symbol, now, build=…)` (imported lazily through
`C.VP_REFRESH_MODULE`), scrubbed and JSON-encoded inside ONE `asyncio.to_thread`. HTTP 200 for every served state; an
import / unexpected fault → `{state: "error", text: C.VP_REFRESH_ERROR_TEXT}` with exactly `C.VP_REFRESH_ANSWER_KEYS`
(`state, symbol, text, at_et, stored, vprofile`). Kill switch `C.VP_REFRESH_ON` (and `VP.VPROFILE_ON`).

## States and words (all mine — HIS CALL 8)

| State | When | Text |
|---|---|---|
| ok | recomputed and saved | `📊 Recomputed {at} ET` |
| ok (`stored` false) | the loop wrote a newer profile after the tap began | `📊 The board already has a newer profile for {sym}.` |
| ok (`stored` false) | the write raised | `📊 Recomputed {at} ET — shown on this screen only (not saved).` |
| busy | another refresh (any name) is running in this process | `📊 Another volume profile is recomputing — tap again in a moment.` |
| not_listed | not on his Watch (his + 🤖 + ✅ + 🌆) | `{sym} is not on your Watch — add it first.` |
| building | no chart yet (no tile doc / no `loaded_at`) and the ➕ build child answered spawned / running | `📊 {sym} has no chart yet — building it now; the profile comes with it.` |
| no_prints / no_bars | `build.status_of` | `No prints yet today …` / `No minute bars … today or the session before …` |
| failed | provider failure, a None block, the prior-day guard, no build child | `The minute bars could not be read just now — the profile was left as it was. Tap 📊 again.` |
| off / error / bad_symbol | kill switch / list or database unreadable / a bad ticker | served sentence |

## What is written

- ONLY `{vprofile, vprofile_at, vprofile_to}` (`VP.TILE_KEY`, `VP.AT_KEY`, `VP.TO_KEY`) on the name's EXISTING tile doc,
  `upsert=False`, filter `{_id, loaded_at: {$not: {$gt: at}}}` — never over a newer loop write (C4b). Never `frames`,
  `status`, `loaded_at` or `seen_bar_t`.
- The bars are the loop's own (`build.frames` + `run_rules.load_day`, budget `C.RUN_BUDGET_SEC`), the block the loop's
  own (`vprofile.tile_block`). No new formula, no new number.
- Prior-day guard (C2): a today-only block (`prev_missing`) never replaces a stored full profile of the same
  `prev_session` → `failed`, nothing written.
- ONE refresh at a time in the api process, any name (C3): a second tap answers `busy` at once.

## The building path (C7)

A name with no chart yet: the tap calls `api._vp_build` = the ➕ route's exact call
(`_request_build(new_only=bool(CO.loop_reads_soon(now)))`, single-flight; `CO.enabled()` False → `failed`). Nothing is
fetched or written by the tap itself.

## The as-of rule (payload `_vp_stamp`, C4a)

The board serves the profile's `as_of` from `vprofile_at` only when it is NEWER than `loaded_at` AND the stored block is
still the tapped one (`vprofile.to_et == vprofile_to`); then the profile is not stale even when the chart row is.
Anything else (older / equal tap, a loop overwrite, unreadable stamps) → `loaded_at`, byte-identical to the 11-29 board.

## C1 — cron must be rolled

The minute loop runs in the CRON container. Deploy `api frontend cron`, outside 04:00–20:05 ET with no cron child
mid-run; prove with the post-deploy cron probe (spec §5).

## HIS CALL (defaults taken)

1. Placement: footer row at the bottom of every Watch card (⤢ too); (a) drop the time; (b) button in the last frame's caption.
2. Shown whenever 📊 is on, on every Watch row including pending / no-chart rows.
3. Works outside 04:00–20:05 (the board's session).
4. Writes the fresh block to the tile doc, never over a newer loop write.
5. A newer tap whose block is still stored → "As of <tap>" and not stale.
6. One refresh at a time across ALL names; no reuse window (1–2 Massive minute calls per tap).
7. Failure keeps the old profile; no auto-retry; the prior-day guard.
8. Every served sentence is mine.
9. No profile before today's first print.
10. Runnable list = the ▶ Rules list.
11. Importer allow-lists widened to `vp_refresh.py` (BE test; contracts = main session).
12. Rings nothing; display only, 🔴, UNMEASURED.
13. A chartless name's tap starts the ➕ build child.
14. Deploy rolls cron.

## Tests

`backend/tests/test_gajjala_watch_vp_refresh_2026_12_01.py` — positives 1–8 and negatives a–q (spec §4); mutation proofs
(r): dropping the `loaded_at` filter fails test i, dropping the prior-day guard fails test h, a `_vp_stamp` that ignores
`vprofile_to` fails test p. Pins WIDENED 2026-12-01: the importer allow-list
(`test_gajjala_watch_vprofile_2026_11_29.py`, confirmed failing before the amendment), `rules_line` carries
`REFRESH_TEXT`, the route set (`test_gajjala_watch_api_2026_11_15.py`).
