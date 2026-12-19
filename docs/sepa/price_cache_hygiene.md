# Price-cache data hygiene

Reference for the integrity guards that keep the Mongo `price_cache` collection
(and its parquet fallback) clean. The SEPA detectors are book-faithful only if
the bars they read are real — a single bad daily bar silently poisons RS rank,
Stage classification, distribution counts, VCP geometry, `dist_200_pct`, and the
`day_change_pct` shown on every card. These guards live in
[`backend/sepa/prices.py`](../../backend/sepa/prices.py); each has a behavioral
test under `backend/tests/`.

## The series the scan reads

`scanner` computes `day_change_pct = last_close / prev_close - 1` and
`dist_200_pct = last_close / MA200 - 1` straight off `load_prices(SYMBOL)`, which
resolves **Mongo → parquet → fresh Massive fetch**. A full fetch
(`_fetch` → `_mongo_put`) *replaces the entire bars array*, so any TTL-miss read
heals the whole series. The cheaper `patch_latest_closes` path only touches the
trailing bar — which is where most corruption is introduced.

## Guards (newest first)

| Guard | Trigger | Response |
|---|---|---|
| **Stored-window floor** (2026-12-19) | A fetch that will be written is asked for a period shorter than `DEFAULT_PERIOD` (`"2y"`) — today only `"1y"` (🥇 Luk, the 🏁 grader, the `"1y"` cache-miss readers) | `load_prices` fetches and stores at `_store_period(period)` (never less than 2 years) and returns the `_window` slice the caller asked for — a `"1y"` caller still gets its 1-year rows; the shared doc keeps 2 years |
| **Overwrite by day** (2026-12-19) | `patch_latest_closes` finds today's bar already stored, stamped 02:00 / 04:00 / 05:00 UTC by a full fetch (not the snapshot's 00:00) | Match the stored bar by its DAY (`_stored_day`) and filter the update on the stored bar's own stamp — the bar is overwritten with the snapshot, stamp preserved, `cached_at` bumped. Before, the filter used 00:00, matched nothing, and the mid-session bar froze |
| **Closed-day settle** (2026-12-19) | Every `patch_latest_closes` call, first statement | `settle_closed_bars(syms)`: one Massive grouped-daily call for the last CLOSED market day; that day's stored bar is replaced by the final bar when volume differs by more than `_SETTLE_VOL_EPS` (1 share) or a price by more than `_SETTLE_PX_EPS`. `cached_at` untouched; a ≥ 5× close → `cached_at` 0 (the scale-glitch response); a failed call → one WARNING, the patch proceeds |
| **Scale-glitch / decimal-shift** (2026-06-15) | Today's snapshot close is ≥ `_SCALE_GLITCH_RATIO` (5×) discontinuous from the stored prior session | Expire `cached_at` → force a full clean refetch; skip the mismatched write |
| **Phantom-dup tail** (2026-06-02; one test since 2026-12-19) | Trailing bar has the prior session's close **and** a volume within `_drop_phantom_tail`'s band (widened 2026-09-14) | Drop at read time (`_drop_phantom_tail`); refuse to append in `patch_latest_closes`. Since 2026-12-19 the append guard and the read guard are ONE test (`_is_phantom_echo` → `_drop_phantom_tail`) — the old append test was an exact `==`, which a settled decimal volume would have switched off |
| **Weekend-dated bar** (2026-05-31) | Snapshot bar dated Sat/Sun | Skip — real sessions are Mon–Fri only |
| **Future-dated bar** (2026-05-27) | Bar dated after today (ET) | Refuse to store; `repair_cache_corruption.py` `$pull`s legacy ones |
| **Zero-price bar** | close/open/volume == 0 (holiday placeholder from Massive) | Drop at the source in `_fetch_massive` |

## 2026-12-19 — 1-year overwrite, frozen half-day bar, 4:30 PM volume

Three faults in OUR stored daily bars; Massive's data was right in all three.
Measured 2026-12-19 05:50–06:20 ET in the cron container (read-only, 14 Massive
calls, zero writes) against the 2026-12-18 23:27 ET fast scan, 1,830 rows.

1. **1-year overwrite.** 🥇 Luk's job (`chart_maps/luk/daily.py` `fetch_frame`,
   `chart_maps/luk/ledger.py` `_default_fetch`) called
   `load_prices(sym, "1y", force=True)`, and the cache — one doc per symbol, no
   period in the key — stored those 252 bars over the 2-year doc the scan reads.
   252 bars cannot give a 12-month return (needs 253) → no 12m, no RS rank, no
   Dual Momentum rank.
   - 105 scan rows with `return_12m` None and 105 with `rs_rank` None; all 105
     docs under 253 bars (95 at exactly 252; 10 young listings at 220–247).
   - 285 scan docs under 335 bars; 1,523 at 480–520.
   - 262 short docs start exactly one year before a day in 12-15..12-18;
     216 of them have a `luk_daily` own-fetch that same UTC day.
   - MU / SNDK / STX: 252 stored bars from 2025-12-18, every shared day equal to
     Massive to the cent and the share; Massive 2y gives 12m +257.56% / +257.08%
     / +120.99%. The 6-month returns were real (MU 1,211.38 on 06-22 → 806.37).
2. **Frozen half-day bar.** The same mid-session download stored today's
   unfinished bar, stamped 02:00 UTC. The 4:30 PM patch found the day but
   filtered the update on 00:00 — it matched nothing. 76 scan names on 12-18
   (KOD 123.425 close / 838,818 volume stored vs 121.08 / 2,101,522 final).
3. **4:30 PM volume not finalised.** The 4:30 PM patch stores volume as of
   4:30 PM and nothing re-read a closed day until the weekend refetch.

| Day | snapshot bars (00:00) | volume lower | lower by >1% | within 1 share | higher | OHLC differs | full-fetch bars | volume wrong | OHLC wrong |
|---|---|---|---|---|---|---|---|---|---|
| 12-11 | 0 | – | – | – | – | – | 1,825 | 0 | 0 |
| 12-14 | 1,518 | 985 | 372 | 517 | 16 | 5 | 308 | 10 | 7 |
| 12-15 | 1,540 | 1,083 | 499 | 446 | 11 | 7 | 286 | 12 | 9 |
| 12-16 | 1,590 | 1,046 | 331 | 534 | 10 | 4 | 238 | 31 | 29 |
| 12-17 | 1,687 | 1,192 | 495 | 479 | 16 | 3 | 140 | 19 | 18 |
| 12-18 | 1,751 | 0 | 0 | 1,751 | 0 | 0 | 76 | 76 | 61 |

AVPT 12-14: 1,341,730 stored vs 2,605,319.25 final (0.515). 12-18's snapshot
bars were last patched at 23:25 ET, after after-hours, so they were final.

### The weekly cycle

All three faults build up Monday to Friday and are wiped by the weekend's full
re-download, then come back; Friday's scan is the worst. `patch_latest_closes`
resets `cached_at` on every patch and never checks the TTL, so a short doc is
kept alive one bar a day. A weekend-dated snapshot bar is skipped before any
`cached_at` bump, so after Friday's TTL the weekend readers refetch whole docs
at 2 years (12-11: 1,825 full-fetch bars, 0 snapshot bars). Luk re-shortened
them from Monday 04:01.

### The fix (in `prices.py`)

- **Stored-window floor** — `DEFAULT_PERIOD = "2y"`; `load_prices` fetches and
  stores at `_store_period(period)` and returns `_window(..., period)`. Luk's
  inputs do not move by a row.
- **Overwrite by day** — `_stored_day`; the update filters on the stored bar's
  own stamp.
- **One echo test** — `_is_phantom_echo` (the append guard) is
  `_drop_phantom_tail` on the 2-row frame; no new number.
- **Closed-day settle** — `grouped_daily(day)` (the one full-bar grouped
  reader) and `settle_closed_bars(syms)`, the first statement of
  `patch_latest_closes`. Its stats gain `settled`, `settle_day`, `settle_ok`.
  `grouped_daily` keeps Massive's `T` as sent and drops any row whose `T` is
  not already upper case (2026-12-19 refix): Massive spells preferreds in mixed
  case, and upper-casing them put AT&T pref C (`TpC`, 15.17) on top of Tutor
  Perini (`TPC`, 99.5) on 12-18 (366 mixed-case rows of 12,654), so TPC never
  settled and only the 5x scale guard kept the wrong bar out.

What the settle guarantees, and what it does not:

- Guaranteed: after a patch call whose settle returned `ok`, the last closed
  market day is Massive's final bar for every name in that call that has the
  day in its last `_PATCH_TAIL_BARS` stored bars and a row in the grouped
  response.
- Not guaranteed: an older day (the grouped call failed and was swallowed, host
  asleep, Docker down), or a name that was in no patch call that day. Those
  stay as of 16:30 until the weekend's full refetch (see "The weekly cycle"
  above) — or the catch-up line.
- Today's bar is "as of the scan", as before.

A settle that is not `ok` logs one WARNING:
`settle_closed_bars: day=… NOT settled (<reason>) — bars stay as of the last scan until the next patch or the weekend refetch`.

Catch-up line (not scheduled; reaches a day inside the last
`_PATCH_TAIL_BARS` stored bars — an older day comes back `no_bar`, use a
refetch):

```bash
docker exec -i -w /app cheetah-market-app-cron-1 python - <<'EOF'
from sepa import prices, scanner
syms = sorted({r["symbol"] for r in (scanner.load_latest() or {}).get("all_results", [])})
print(prices.settle_closed_bars(syms, day="2026-12-21"))
EOF
```

Tests: `backend/tests/test_price_store_window_2026_12_19.py`,
`backend/tests/test_price_patch_settle_2026_12_19.py`.

## Scale-glitch guard — why it exists

The latest scan on **2026-06-12** showed **KLAC** with `day_change_pct = -89.45%`
and `dist_200_pct = -81.83%` — not a real move (KLA does not drop 89% in a day).

Root cause: the stored history sat at **~10× decimal scale** (an earlier bad
full-history fetch — provider decimal glitch or an unreflected split). The last
real bar (6/12 close `254.54`) was correct, but its **prior session (6/11) was
stored at ≈ `2413`** instead of `241.16`. `patch_latest_closes` stacked the
correct snapshot onto the wrong-scale prior bar, so:

```
day_change_pct = 254.54 / 2413 - 1 ≈ -89.45%
MA200 inflated to ≈ $1400  →  dist_200_pct = 254.54 / 1400 - 1 ≈ -81.83%
```

A 20-hour TTL miss later did a full refetch and silently healed the cache, but
the **served `latest.json` stayed frozen** on the corrupt scan until the next run.

**The guard** (`_is_scale_glitch`, applied in `patch_latest_closes` before the
append/overwrite): compares today's snapshot close to the most recent stored bar
from a *prior* session. A ≥ 5× ratio in either direction is impossible for a
real session — even a limit move is < 2×. On a hit it does **not** stack a bar
onto a corrupt series; it expires `cached_at` so the next read does a full clean
refetch (which rewrites the whole array, healing `dist_200`/Stage/RS as well).

Why **5×** and why this is safe: it sits well clear of the most violent real
microcap squeeze, and the response is *force a refetch* — never drop or fabricate
a bar — so even a false positive costs only one extra full fetch that returns the
real series. A genuine unreflected split also lands here, and a clean
`adjusted=true` refetch is exactly the right fix for that too.

## If a served scan is already frozen on corrupt data

The cache self-heals on the next TTL-miss, but the persisted scan
(`~/.cheetah/scans/latest.json`) does not. Refresh it with a fast scan
(recomputes every row from the now-clean cache, ~20–30s):

```bash
docker compose exec api curl -s -X POST 'http://localhost:8000/sepa/scan?fast=true'
```

The next cron scan does the same automatically.
