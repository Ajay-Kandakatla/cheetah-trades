# Price history + volume fix — 2026-12-19

Ajay, 2026-12-19: *"yes please fix the data issue what is the data issue?"*

Code: `backend/sepa/prices.py` (the fix), `backend/sepa/repair_price_history.py` (audit + one refetch).
Guards: `docs/sepa/price_cache_hygiene.md`. Tests: `backend/tests/test_price_store_window_2026_12_19.py`,
`backend/tests/test_price_patch_settle_2026_12_19.py`, `backend/tests/test_repair_price_history_2026_12_19.py`.

## The data issue, plainly

Three faults in OUR stored daily bars. Massive's data is right in all three.

1. **1-year overwrite.** 🥇 Luk's job re-downloads 1 year of bars per name and saves it over the 2-year history
   the scan needs. 252 bars cannot give a 12-month return (it needs 253) → no 12m, no RS rank, no Dual Momentum rank.
2. **Frozen half-day bar.** The same download, made mid-session, saves today's unfinished bar; the 4:30 PM refresh
   could not overwrite it. Friday's scan had 76 names with a wrong close / low / volume (KOD 123.43 stored, 121.08 real).
3. **4:30 PM volume not finalised.** The 4:30 PM refresh stores volume as of 4:30 PM. Nothing corrected it until the
   weekend re-download — up to a week. About 2 of 3 names sat below the final tape on the week's days
   (AVPT 12-14: 1.34M stored, 2.61M final).

The 6-month returns are REAL (MU 1,211.38 on 06-22 → 806.37). Not a defect.

### The weekly cycle

All three build up Monday to Friday and are wiped by the weekend's full re-download, then come back. Friday's scan
is the worst.

- **Mon 04:01 ET on:** Luk (`chart_maps/luk/daily.py` `fetch_frame`, the 🏁 grader `ledger.py` `_default_fetch`) calls
  `load_prices(sym, "1y", force=True)`, which stored the 1-year frame over the doc. Eleven other `"1y"` readers did
  the same on a cache miss.
- **All week:** `patch_latest_closes` (16:30 fast-scan, hourly vcp-watch) appends one bar a day and resets
  `cached_at`, so a short doc never expires; it only touches today's bar, and its overwrite filtered on the exact
  00:00 stamp, so a bar a full fetch had stamped 02:00 / 04:00 / 05:00 stayed frozen.
- **Weekend:** a weekend-dated snapshot bar is skipped before any `cached_at` bump, so Friday's docs expire; the
  weekend's readers refetch them whole at 2 years. Monday 04:01 the cycle starts again.

### What changed (one price layer, `sepa/prices.py`)

- The shared cache never stores less than `prices.DEFAULT_PERIOD` (2y); a `"1y"` caller still gets back only its
  1-year slice, so Luk's inputs do not move by a row.
- The today-bar overwrite matches the stored bar by its DAY, whatever its stamp.
- The append guard uses the read guard's echo test (`_is_phantom_echo` → `_drop_phantom_tail`).
- Every patch call first settles the last CLOSED market day against Massive's grouped-daily final bar.
  Guaranteed: after a patch call whose settle returned `ok`, the last closed market day is Massive's final bar for
  every name in that call that has the day in its last stored tail bars and a row in the grouped response.
  Not guaranteed: an older day (the grouped call failed and was swallowed, host asleep, Docker down), or a name
  that was in no patch call that day — those stay as of 16:30 until the weekend's full refetch, or the catch-up line
  below. Today's bar is "as of the scan", as before.

No SEPA / Dual Momentum rule, gate or threshold changed. Rankings still move: ~95 names re-enter the RS-ranked
population, so RS percentiles shift and the names of the ask that clear the cut enter the DM top 80.

## Before — measurements (read-only probes, cron container, 2026-12-19 05:50–06:20 ET; 14 Massive calls, zero writes)

Scan read: generated 2026-12-18 23:27 ET, fast, 1,830 rows.

| Fact | Count |
|---|---|
| rows with `dual_momentum.return_12m` None | 105 |
| rows with `rs_rank` None | 105 |
| their docs under 253 bars | 105 (95 at exactly 252; 10 at 220–247 = young listings, e.g. MPT first bar 2026-02-02) |
| scan docs under 335 bars | 285 |
| scan docs 480–520 bars | 1,523 |
| short docs whose first bar = a day in 12-15..12-18 minus 365 d | 262 (42 / 58 / 69 / 93) |
| of those, a `luk_daily` own-fetch on that same UTC day | 216 (rest carry the 16:01 ET stamp of the 🏁 grader or another 1y reader) |
| Luk own-fetches per day, 12-14..12-18 | 1,008–1,150 (2,229 symbols, 311 in the scan) |
| all `price_cache` docs / under 253 bars / off-scan under 335 | 7,019 / 2,760 / 3,137 |

MU / SNDK / STX, stored vs Massive 2y (`prices._fetch_massive`, no write):

| | stored bars | first stored bar | Massive 2y bars | shared days | close mismatches | volume mismatches | 12m on Massive | 6m stored = Massive |
|---|---|---|---|---|---|---|---|---|
| MU | 252 | 2025-12-18 | 501 | 252 | 0 | 0 | +257.56% (225.52 → 806.37) | −33.43% |
| SNDK | 252 | 2025-12-18 | 459 | 252 | 0 | 0 | +257.08% (25.85 → 92.32) | −67.52% |
| STX | 252 | 2025-12-18 | 501 | 252 | 0 | 0 | +120.99% (277.65 → 613.57) | −43.92% |

`luk_daily` own-fetch stamps: MU 12-18 06:06:06 ET, SNDK 12-18 06:01:09 ET, STX 12-17 13:26:09 ET.

Stored bars vs Massive grouped daily (final), scan docs, by the stored bar's stamp:

| Day | 00:00 bars (snapshot) | volume lower | lower by >1% | within 1 share / 0.01% | higher | OHLC differs | aggs-stamped bars | volume wrong | OHLC wrong |
|---|---|---|---|---|---|---|---|---|---|
| 12-11 | 0 | – | – | – | – | – | 1,825 | 0 | 0 |
| 12-14 | 1,518 | 985 | 372 | 517 | 16 | 5 | 308 | 10 | 7 |
| 12-15 | 1,540 | 1,083 | 499 | 446 | 11 | 7 | 286 | 12 | 9 |
| 12-16 | 1,590 | 1,046 | 331 | 534 | 10 | 4 | 238 | 31 | 29 |
| 12-17 | 1,687 | 1,192 | 495 | 479 | 16 | 3 | 140 | 19 | 18 |
| 12-18 | 1,751 | 0 | 0 | 1,751 | 0 | 0 | 76 | 76 | 61 |

- 12-18's snapshot bars were last patched at 23:25 ET (after the 20:00 ET end of after-hours) → all final.
  12-14..12-17 were last patched by the 16:30 fast-scan → 65–71% lower, 5th-percentile ratio 0.89–0.94.
- AVPT: 12-14 1,341,730 vs 2,605,319.25 (0.515); 12-15 1,779,110 vs 2,590,544.05 (0.687); 12-18 4,667,371 vs 4,667,371.10.
- KOD 12-18 (Luk fetch 13:06:12 ET, stamp 02:00): close 123.425 / low 123.11 / vol 838,818 vs final 121.08 / 121.01 / 2,101,522.
  FTNT (16:01:22 ET): vol 15,925,131 vs 19,084,290.
- The study's "744 of 1,789" used its own tolerance and panel; the table above is the re-runnable count.
- Store shape is otherwise clean: 0 duplicate-day docs, 0 unsorted docs, 1 doc with a weekend bar (off-scan).

## Suspects refuted

- **Foreign-head cut**: not the cause. BNY / GOLD / CALY are curated RENAMES targets; the Big-winners job reads a
  3-year frame with no cache, so the previous holder's bars are in the head and are cut as designed
  (`docs/sepa/dual_momentum_data_audit_2026_09_29.md`). Their stored docs hold 504 bars.
- **Split / ticker reuse** on MU / SNDK / STX: no. 252 of 252 shared days equal Massive to the cent and the share.
- **The 02:00 UTC stamp** in `_fetch_massive`: fine (dated by UTC day). It only exposed fault 2 because it is not
  00:00 — neither were 04:00 / 05:00.
- **Massive's volume**: right. Per-ticker aggregates equal grouped daily on 1,825 of 1,825 names (12-11).

## What the refetch table proves, and what it does not

`python -m sepa.repair_price_history` audits the scan names (bars per doc, first bar vs the 2-year edge, stored vs
final volume / OHLC for the last 5 closed days) and, with `--apply`, refetches the names that fail through the app's
own refresh path (`load_prices(sym, "2y", force=True)`, one at a time, 0.25 s apart). It stops itself once more
than 5% of the asked names failed, and its last output line is always `DONE …` or `FAILED …`.

- **Proves:** the refetch worked — today's scan reads whole 2-year docs and final volume now, instead of after the
  weekend's own refetch.
- **Does not prove:** the code fix. The store rewrites itself every weekend anyway; the proof of the fix is the
  three weekday reads after the deploy (Mon 12-21 ~10:10 ET the window floor, Mon ~16:45 ET the day-matched
  overwrite, Tue 12-22 the echo guard and the closed-day settle). The report prints:
  *This table shows the refetch worked. It is not the proof of the code fix - the three weekday reads are.*
- Young listings (younger than 2 years, e.g. SNDK 459 bars) stay `window_short` after the refetch by nature; they
  are listed by name in `still_window_short`, not counted as regained.
- `--apply` is refused while `trade_session` is not `closed` (a refetch inside 04:00–20:00 ET stores an
  unfinished today bar — fault 2 itself); `--allow-open` overrides.

## Re-run lines (cron container, AFTER the deploy)

Audit only:

```bash
docker exec -i -w /app cheetah-market-app-cron-1 python -m sepa.repair_price_history --scope scan --json /tmp/pricefix_before.json
```

Apply (weekend or 20:00–04:00 ET):

```bash
docker exec -d -w /app cheetah-market-app-cron-1 sh -c 'python -u -m sepa.repair_price_history --scope scan --apply --sleep 0.25 --json /tmp/pricefix_after.json > /tmp/pricefix_repair.log 2>&1'
```

A second apply that does not refetch the young listings again:

```bash
docker exec -d -w /app cheetah-market-app-cron-1 sh -c 'python -u -m sepa.repair_price_history --scope scan --apply --exclude-from /tmp/pricefix_after.json --json /tmp/pricefix_after2.json > /tmp/pricefix_repair2.log 2>&1'
```

Catch-up settle of one missed closed day (inside the stored tail; older → use the refetch):

```bash
docker exec -i -w /app cheetah-market-app-cron-1 python - <<'EOF'
from sepa import prices, scanner
syms = sorted({r["symbol"] for r in (scanner.load_latest() or {}).get("all_results", [])})
print(prices.settle_closed_bars(syms, day="2026-12-21"))
EOF
```

## Refetch run (filled by the main session after the deploy)


Run 2026-12-19 07:47–08:30 ET in the cron container on the deployed code (main 8738f94b), scope = scan names (2,723).

| | before | after |
|---|---|---|
| short_12m (< 253 bars) | 226 | 65 |
| under_report_cut (< 335 bars) | 526 | 97 |
| window_short | 570 | 161 |
| 12-14 … 12-18 vol_lower_gt1pct | 446 / 604 / 451 / 640 / 54 | 0 each day |
| 12-14 … 12-18 ohlc_diff | 27 / 32 / 58 / 50 / 52 | 0 each day |

- Refetch: 2,627 asked, 2,627 refetched, 0 failed; 161 regained a 12-month window. The 161 still short are listings younger than the window (SNDK, NTSK, PURR among them).
- Before the refetch, step 4b (Luk's own `load_prices(sym, "1y", force=True)`): MU / SNDK / STX returned 251 bars, stored 501 / 459 / 501, 12m +257.56% / +257.08% / +120.99%.
- Step 4c settle on 1,830 scan names, day 2026-12-18: settled 60, unchanged 1,767, no_bar 3, bad 0; second call settled 0.
- Fresh fast scan 13:12 UTC: Dual Momentum rows without a 12m return 11 (was ~105). Of the names the ask listed, MU #20, SNDK #35, KOD #2, ETON #7, TENB #30, NTSK #12, FTNT #56, BB #17, BAND #50, ATEN #41 are now in the top 80; STX #145, PURR #99, VIAV #133 are in ranks 81–240.
- Artefacts: scratchpad `pricefix/pricefix_before.json`, `pricefix_after.json`, `pricefix_repair.log` (session-local).
