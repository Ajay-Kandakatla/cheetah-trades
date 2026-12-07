# 👀 Gajjala's Watch — overnight bars (🌙 strip), backend — 2026-12-06

Ajay, 2026-12-06 (verbatim): "Over night trading is enabled in US from tonight.. So Massive must be providing current date too for us.." · "I am talking about Gajjala's watch list" · "fix those bugs..".

Spec: `scratchpad/overnight_fix/spec.md` rev 2, §3.3 / §4.2 (package `be-watch-night`). Frontend half: `docs/gajjala/watch_overnight_bars_frontend_2026_12_06.md`.

## What it does

The Watch froze at Friday 20:00 while names moved overnight (JEM 1.14 → 1.94 Sunday night). The minute loop only runs 04:00–20:05 on a market day, and its window is what every seat, push, A+ and track-record step keys on, so it is **not** widened. Instead a separate, display-only read draws the overnight session (20:00–04:00 ET, the ONE clock `overnight.session.session_for`) to the right of the last session's chart.

- **Module** `backend/chart_maps/gajjala_watch/night.py`, its own collection `gajjala_watch_night` (one doc per name + a `_state` doc), its own child `python -m chart_maps.gajjala_watch.night --pass --symbols A,B`.
- **Who starts the child** the owner's full board GET (`api._night_kick` → `_request_night`, single-flight on `_NIGHT` under `_LOCK`), only when the board answered `ok` WITH a `night` block and `night.due(now)`. The GET itself never fetches a bar. Nothing runs when the board is closed — no crontab change.
- **The read** one Massive minute range per name (`daytrading.data._fetch_massive_minute`, epoch-ms, `adjusted=true`) from the tile's last 1-minute bar's START to the session close. Never `load_intraday`, never the day cache (`_mongo_put_day`), so K-rules never see these rows.
- **Serve time** `payload._build` calls `night.apply` once (one fenced block right before the pending check, after `_broker_section`): chips on the rows, the night bars appended to the served frame blocks inside a tinted `kind: "night"` shade, the board's 🌙 stamp, the ⓘ line. The stored tile docs are never written.
- **Board keys** `night` (session open, board out of window) · `night_opens_sec` (session closed, board out of window — the board's single re-GET lands at the sooner of it and `next_window_sec` [C1]) · neither while the board is in its window or the switch `NIGHT_ON` is off. `in_window`, `refresh_sec`, `next_window_sec`, `session`, `pass` are unchanged.

## Status matrix (the read — every exit is a status, none raises)

| status | when | `at` | `last` | `frames` | chip |
|---|---|---|---|---|---|
| `no_anchor` | no tile of the base session / no 1-minute bar (no fetch) | None | None | {} | none |
| `over_budget` | the 35 s pass budget ran out (no fetch) | kept* | kept* | kept* | as kept |
| `failed` | provider failure flag / a raise | kept* | kept* | kept* | as kept |
| `no_prints` | zero night rows, whatever the scale word [C2] | now | None | {} | none |
| `scale_unchecked` | night rows, anchor minute not first | now | set | {} | `🌙 {px} 🔀` |
| `scale_mismatch` | night rows, anchor close differs | now | set | {} | `🌙 {px} 🔀` |
| `ok` | night rows, anchor close equal | now | set | 1m/5m/15m | `🌙 {px} {pct}` + bars |

\* over a doc of the SAME trade date only `{tried_at, status}` is `$set` [C3]; otherwise a fresh empty doc. `tried_at` moves on every attempt; a chip turns `stale` when `now − at > GC.GG1M_STALE_AFTER_SEC` (300 s), the board when `now − _state.ok_at` does; `ok_at` moves only when at least one name was read.

## How far behind a drawn bar runs [C4]

A bar is drawn only after it CLOSES (`closed_only` on right-labelled bars). Worst case per frame:

`lag = frame minutes + GC.BAR_SETTLE_SEC + one child cycle (NIGHT_REFRESH_SEC) + one board poll (NIGHT_REFRESH_SEC)`

Computed from today's constants (`BAR_SETTLE_SEC` 30, `NIGHT_REFRESH_SEC` = `GC.GG1M_CADENCE_SEC` 60) by

```
cd backend && .venv/bin/python -c "from chart_maps.gajjala import constants as GC; from chart_maps.gajjala_watch import constants as C, night as N; import pandas as pd; [print(tf, (int(pd.Timedelta(r).total_seconds()) + GC.BAR_SETTLE_SEC + 2 * N.NIGHT_REFRESH_SEC) / 60, 'min') for tf, r in C.FRAMES]"
```

| frame | lag (worst) |
|---|---|
| 1m (and the 🌙 chip) | 3.5 min |
| 5m (the Watch default) | 7.5 min |
| 15m | 17.5 min |

Nothing on his surface types a minute count; the ⓘ line is built from the constants. Drawing the forming 5- / 15-minute bar is HIS CALL #15.

## The split-scale check (🔀) and its measured rate [C8]

Both reads are `adjusted=true` on the same minute: the first fetched row must be the anchor minute, and its close must equal the stored close at 4 decimals (the `_frame_bars` rounding), exact — no tolerance (HIS CALL #14).

Measured 2026-12-06 23:15 ET by the critic (`scratchpad/overnight_fix/critic/anchor_probe.py`, read-only, re-runnable): **base-session tiles (2026-12-04) 94 of 96 equal, 2 differ — ABTS and CIGL, the two real splits (1:22 / 1:15, effective 2026-12-07) — 0 false 🔀.** Tiles of older sessions: 2 of 181 drift by 0.0001 with no split (MERC, FANG — a late re-report). Those are never fetched here (another session → `no_anchor`), but the same drift on a base-session tile would read as a false 🔀: the bars are hidden and the price still shows. ONE night, no CI — re-run the probe on a later night for the rate.

## The 20:00–20:05 overlap [C6]

On a trade evening the board is still `in_window` until `GC.PASS_CLOSE_ET` (20:05 — the 20:01 pass closes the last extended bar) while the night session opens at 20:00. Nothing night-related is served, merged or spawned while `in_window` — otherwise the 1,440-slot axis would let a 20:0x live print past the board's `b >= m.slots` drop and draw an undimmed live candle inside the night band. Cost: the first overnight bars appear a few minutes after 20:05.

## Provider note — HIS CALL #9 (lands 04:01 ET Monday whatever ships) [C5]

Not this change, and not hidden by it: Massive now prints overnight, and a print after 00:00 ET is DATED the new session. The 04:01 🚩 pass admits it — the scanner counts a snapshot row whose last print is dated the session (`scanner.py:143-144, 161-163`; carried names `run.py:385-389`) and `_volume` reads `min.av` when the minute is dated the session (`scanner.py:80-95`). So at 04:01 a name can meet `GC.SCAN_MIN_VOLUME` and `GC.SCAN_MIN_CHANGE_PCT` on overnight activity alone (JEM `min.av` 919,447 by 23:18 Sun). That is why the ⓘ line claims display-only for **"these drawn bars"** only and does not say "no volume count". Keep (overnight counts) or count from 04:00 only — a rule change, his. Probe P2 at 04:05 ET measures it first.

## Display-only proofs (tests)

- `backend/tests/test_gajjala_watch_night_2026_12_06.py` — the read + the merge (status matrix, order [C2], stale [C3], geometry per frame, every refusal, wording).
- `backend/tests/test_gajjala_watch_night_wire_2026_12_06.py` — payload + api (only the night keys move; switch off byte-identical; day never reads the collection; `night_opens_sec`; the overlap; single-flight child).
- `backend/tests/test_gajjala_watch_night_negatives_2026_12_06.py` — one NEGATIVE per promise (no push, no seat, no gate / entry mark, no volume count, window unchanged, only payload / api import it, closed window and dry run touch nothing).

## Scripts

- `backend/scripts/gajjala_watch_night_probe.py` — read-only: `night.run_pass(dry=True)` per name (status, scale, anchor, last price, bars per frame). Writes nothing.
- `backend/scripts/gajjala_watch_night_fixture_2026_12_06.py` — the FE fixture `{at_night, before_open}` through the REAL `payload.build` on an in-memory store; `--write` writes `frontend/src/components/__fixtures__/gajjala_watch_night_2026_12_06.json`.

UNMEASURED: nothing here has measured what follows an overnight move. Display only.
