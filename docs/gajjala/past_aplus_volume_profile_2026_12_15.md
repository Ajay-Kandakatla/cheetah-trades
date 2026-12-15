# 📊 Volume profile on every 🅰️ Past A+ chart — backend (2026-12-15)

Spec: `aplusvp` rev 2, WP `be-frames`. Branch `feat/past-aplus-vprofile-2026-12-15`. Display only. **UNMEASURED. Not advice.**
**🔴 Outside Gajjala's playbook** (the profile itself; he asked anyway). No alert, push, gate, sort, filter, lane or trade
reads it. The frontend half: [past_aplus_volume_profile_frontend_2026_12_15.md](past_aplus_volume_profile_frontend_2026_12_15.md).
The profile itself: [watch_volume_profile_2026_11_29.md](watch_volume_profile_2026_11_29.md).

## His words

Ajay 2026-12-15, verbatim:

> "Can I get volume profile in past A+ too please default on on all the charts"

## What is served

`GET /chart-maps/gajjala/frames/{symbol}` (the card GET every Past A+ chart already makes, `card_frames.build`) gains
ONE key, LAST: **`vprofile`** = the 👀 Watch's own served block (`vprofile.served`, exactly `SERVED_KEYS`, the Watch
row's shape) or `null`. A served card profile is never `stale: true` (an old one is served `null` instead — below).
The key is ABSENT while `card_frames.CARD_VPROFILE_ON` (MINE, kill switch) or the Watch's `vprofile.VPROFILE_ON` is
False, and on `error` / `bad_symbol` answers. Never zeros, never NaN.

**New provider calls: 0. New Mongo calls: 0. New formula: none.** `card_frames.py` never computes a profile: it holds
no engine call, no row count, no value-area share (source-pinned).

## The two paths (whichever source won the card's 1m frame)

1. **Watch path** — the name has a same-session 👀 Watch tile with 1m bars. The ONE existing `find_one` projects three
   more keys (`vprofile`, `vprofile_at`, `vprofile_to`); the stored block is served as of its stamp = the 📊 tap's when
   the stored block is still the tapped one, else `loaded_at` (`payload._vp_stamp`, the Watch's own rule).
2. **On-demand path** — not on the Watch: `_on_demand_1m` already ran the Watch writer's `tile_update`, which builds the
   block; it used to be discarded, now it is served as of the build. Loader calls per GET are unchanged (2).

A GG1 read doc (the retired 1-min page, if it ever runs again) still wins the 1m frame; the profile then comes from the
same Watch tile read the overlays already make.

## When a chart has NO profile

| case | why | count |
|---|---|---|
| **A name that left the Watch today** (same-session tile, last load older than `GG1M_STALE_AFTER_SEC`) | the block stopped loading — never drawn old as if current; no on-demand rebuild (that is HIS CALL 1) | 12:20 ET: **0 of 17** cards; 5 of 62 tiles (GNLX 108 min · MYSE 108 · YSXT 72 · SPWR 73 · XTLB 69, all status `loaded` = left the Watch). 12-14: 11 names stopped before the close |
| After the close, a Watch block whose last load was more than `GG1M_STALE_AFTER_SEC` before the Watch loop's LAST pass (the session's extended close + `BAR_SETTLE_SEC` = 20:00:30; **17:00:30 on a half day** — 11-27, 12-24) | the age is read at min(now, that last pass) — the last pass's block is current all evening, the weekend and the next morning (one missed final pass, 19:59:30, still is); one that stopped at 11:00 is not. Refix 2026-12-15: the ref was the 20:05 pass close, a moment the loop never writes at — every half-day card blanked from 17:05 (12-24 17:05 → 12-28 04:00) and a normal day had 30 s of slack | — |
| A Watch block with no readable stamp | an undated block is never drawn | — |
| No minute bars (fetch fault, no bar today, name not cached) | nothing to profile | — |
| Small cards (👀 Watch layout off) | the grid makes no card GET (the ⤢ still draws it) — HIS CALL 3 | — |

The 1m frame of a stopped name is unchanged: still the last stored one, ⚠️ stale in the window, never stale after it
(the 11-18 rule; visible in ⤢ only).

**LAES (12-15) — "today only".** Its stored Watch block has `prev_missing` (`from_et` = today 04:00, no previous
session bars stored). Its card draws exactly that block; the served title says so ("No bars stored for the previous
session … this profile is today only"). That is the Watch's stored block, not this build's defect.

## Measurements (latency / bytes only — never a claim about the profile)

Throwaway container, live Mongo read-only, day cache only, 2026-12-15 12:20 ET (in the pass window), 17 cards,
`BUILD_REPEATS` 10 per card per state, states interleaved, warm (first call dropped):

| arm | cards | build ms median OFF → ON (p90) | added ms | raw bytes added | gzip bytes added | loader calls / GET OFF = ON | profiles non-null / null / prev_missing | NaN |
|---|---|---|---|---|---|---|---|---|
| Watch (fresh tiles) | 10 | 5.30 → 5.22 (7.02 → 7.07) | −0.08 (noise) | +2,448 | +1,164 | 0 = 0 | 10 / 0 / 1 (LAES) | none |
| On-demand (cached pairs, substitute days) | 7 | 66.07 → 66.46 (111.79 → 113.25) | +0.39 | +2,414 | +1,225 | 2 = 2 | 7 / 0 / 0 | none |

- Provider calls: **0**. Every stopped name (5): the real build → `vprofile` null, **0** fetches, its 1m bars still served.
- On-demand pairs were substitutes (today is not in the day cache during the session): OMSW / GRML / MEI / CORT / YMAT
  12-11 → 12-14, FFR 12-08 → 12-09, GMEX 12-09 → 12-10, each at the pass-close minute of its day.
- Expected by the spec: ≈ +0.1 ms, ≈ +2.5 KB raw / +1.1 KB gzip per card — met.

## How to re-run

The probe is cache-only and read-only (the provider fetch is replaced by a counter that raises; every handle is behind
the 11-29 probe's `ReadOnlyColl`), so RTH is fine. One throwaway container, never the live api:

```bash
docker run -d --rm --name verify-aplusvp --cpus 2 --network cheetah-market-app_default -e PYTHONDONTWRITEBYTECODE=1 -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -v /Users/ajay/clinet-test/.wt-aplusvp/backend:/app -v /Users/ajay/clinet-test/.wt-aplusvp/frontend:/frontend -w /app cheetah-api:latest sleep 1800
docker exec -w /app verify-aplusvp python -m scripts.past_aplus_vprofile_probe_2026_12_15 --measure
docker exec -w /app verify-aplusvp python -m scripts.past_aplus_vprofile_probe_2026_12_15 --fixture --write --out /frontend/src/components/__fixtures__/gajjala_card_frames_vprofile_2026_12_15.json
docker rm -f verify-aplusvp
```

- `--measure` exits 2 and records no number for an arm with no measurable card (SHORT).
- `--fixture --write` writes `{"meta", "watch", "on_demand", "none", "stopped"}` real route bodies (12-15: YAAS,
  OMSW, ZZNOBARS, GNLX); a missing case is omitted and said; the check (keys, NaN-free, rows ≤ the engine's row count,
  the right nulls) runs before anything is written.

## MINE / HIS CALL

His call — each is a case where a Past A+ chart shows no profile:
1. **A name that left the Watch today draws NO profile.** Alternatives: rebuild that card on demand (+1 minute fetch per
   such card per page read; moves the 11-18 rule "a same-session Watch tile wins"), or draw the last stored one (needs
   a visible ⚠️ on the profile — new pixels).
2. **Its own tick (`ggc.vprofile`)**, on by default even when the Watch's 📊 is unticked (frontend doc).
3. Small-card layout draws no profile in the grid.

Decided by the main session (his to overturn): the Watch's window (previous session 09:30 ET → now, not the A+ day);
the 🅰️ page only; the 📊 refresh button stays Watch-only.

Planner defaults (MINE): after the close a profile counts as current when its last load is within
`GG1M_STALE_AFTER_SEC` of the Watch loop's last pass — the session's extended close (20:00; 17:00 on a half day, the house
table) + `BAR_SETTLE_SEC` (no new number; refixed 2026-12-15 from `PASS_CLOSE_ET` 20:05, which the loop never writes at;
the choice of clock is HIS CALL); kill switch `CARD_VPROFILE_ON = True`; the block rides every
🚩 / 🧪 card GET (+≈2.4 KB raw) though only 🅰️ draws it; refresh = every page re-read.

## Tests

- `backend/tests/test_gajjala_card_frames_vprofile_2026_12_15.py` — both paths byte-equal to `VP.served`, the tap stamp,
  21:00 / next morning / Sunday, and the negatives (stopped in window / after close / next morning, the threshold read by
  name at call time, undated, tapped-then-left, replaced tap block, junk blocks, fetch faults, other session, switches
  off = the pre-change payload, faults, one `find_one`, equal loader calls, no write, route NaN-free, source bans, no
  alert / gate module imports `card_frames`). Refix 2026-12-15: the loop's REAL last-pass stamp (20:00:30; 17:00:30 on
  the half days 11-27 / 12-24) served at 17:06 / 20:01 / 21:00 / next morning / Sunday / Monday 03:00, one missed final pass
  served; stopped earlier → null (both day kinds, unit + full card GET); `BAR_SETTLE_SEC` read at call time; the close
  read through the Watch builder's reader, no pass-module import.
- `backend/tests/test_past_aplus_vprofile_probe_2026_12_15.py` — the probe, in memory.
- Pins moved (`WIDENED 2026-12-15`): the two `card_frames` import lists + `VP` field pin
  (`test_gajjala_watch_hook_2026_11_15.py`, `test_gajjala_card_frames_overlays_2026_11_23.py`) and the importer list in
  `test_gajjala_watch_vprofile_2026_11_29.py`. The pb-lines cards golden regenerated by its own test: the diff is exactly
  `frames.GGA.vprofile: null` and `frames.GGB.vprofile: null`.
