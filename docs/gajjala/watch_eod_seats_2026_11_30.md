# 🌆 End-of-session names → 🤖 seats on the 👀 Watch (2026-11-30, spec onwatch rev 2)

Display only — never a push, alert, gate or trigger. **UNMEASURED.** Tag vs GG: ✅ inside GG's playbook (R2 keeps prior-day
after-hours movers on his LIST; X1 enters only if a setup forms).

## The ask, verbatim

Ajay 2026-11-30 evening:
> "From toda, I would like you to add EOD high demand ones in to watch list... Which has a very good price acction at the end of session, Like AEHL was yesterday.."
> "Over night it pumped, I need similar ones to my watch list in the monring"

His answers:
> Which names: "Top 10% and also stable going in to morning. Like VCP intacts and Horizontal fades and reversal Squeezes intact should be considered"
> Price: "Include both"
> Keep: "2 sessions"

Then:
> "Don't add it as a separate tab but bake them in to watch list.. Its just a criteraia.."

## The rule

ONE more 🤖 seat criterion — no section key, no tab, no list block, no cron line, no bar fetch, no snapshot.

At the first 👀 loop minute of session S (04:01 on), `chart_maps/gajjala_watch/eodwatch.py` judges the previous market
session B (`tab._prev_market_day(S)`) ONCE, from Gajjala's STORED docs:

| group | rule | engine reused |
|---|---|---|
| **demand** | your K10 🌙 rows of B's LAST after-hours pass (close in the top 30% of the day's range, after-hours volume ≥ 250,000, after-hours gain ≥ +5%) | `context.postmarket_confirm` rows, read through `tab.postmarket_rows` on the pass with `tape_session == "afterhours"` (never the newest pass) |
| **top** | the top 10% (k = ceil n × 10 / 100, Decimals) of B's Gajjala scanner names by the LAST after-hours 5-minute close vs B's regular close, strictly above it | `runners.read_day` / `bars_of` / `basis_of` / `_pct`; the window clock is `alerts._closes` (half days), never the bars' `s` labels |
| **intact** | a 🧠 🌀 Intraday VCP / ➖ Horizontal Fade / 🎾 Reversal Squeeze still a potential at B's end; an ADDED ⛔🔒 name never | `newpot.live_kind`, `auto._si_ssr_adds` |

Seated FOR S and kept 2 sessions (S + the next market session); a session that qualifies again restarts the count. His
names never seat; a 🚫 name never seats and leaves at the next minute; his × blocks the name for that session and the
next. Up to 18 a judged session, BESIDE the 🤖 18 (never counted, never evicts). Served as a 🤖 row with `auto.why
"eod"`, the reason in the when-line and the first 🏷 chip ("🌆 +9.9% after the close · EOD demand · top 10%").

The doc `{_id: "eod"}` (the SIXTH doc of `gajjala_watch_list`): `entries`, `removed` (aged / not_eligible / dismissed),
`dismissed` (his × pairs), `judged` (one record per judged B). Every read is FULL (critique C7) and every write is ONE
rev compare-and-set (`auto._cas`, `_CAS_TRIES` re-reads). A read fault writes nothing; the session is judged again next
minute.

## Constants (`chart_maps/gajjala_watch/constants.py`, all by name)

`EOD_ON` · `EOD_DOC_ID` · `EOD_MODULE` · `EOD_WHY` · `EOD_KINDS` / `EOD_KINDS_ON` · `EOD_TOP_PCT` 10 (his) · `EOD_MIN_PCT`
0 (MINE) · `EOD_INTACT_SETUPS` (his words) · `EOD_KEEP_SESSIONS` 2 (his) · `EOD_MAX_SEATS` = `AUTO_MAX_SYMBOLS` (MINE) ·
`EOD_PASS_TAPE` (== `scanner.pass_tape_session`'s word, pinned) · `EOD_CAUTION_*` (== the checked-in fixture
`tests/fixtures/gajjala/ah_runner_2026_11_17_run75.json`, pinned; == `results.json` on the host). Reused: `GC.K10_*`,
`GC.SCAN_MIN_PRICE` / `SCAN_MAX_PRICE` / `SCAN_INSTRUMENT_TYPES`, `GC.SETUPS` / `GC.SUBS`, `C.AUTO_TAG`,
`C.AUTO_NOT_ELIGIBLE_REMOVES`, `C.RAN_PCT_ROUND`, `C.PCT_SHOW_PLACES`.

## Planning measurements (spec §1.5, probes 2026-11-30 19:55–20:15 ET)

Table 1 — AEHL 11-27 under every reading:

| reading (owner) | AEHL 11-27 | seats / session |
|---|---|---|
| **"demand"**: Ajay K10 🌙 at the LAST after-hours pass (default) | **SEATED** (17:01 pass, +9.98%) | 0–6, median 3 |
| **"top"**: top 10% of GG scanner names by last after-hours read, above the close (default) | **SEATED** (#7 of 65, k 7; its +9.98% IS the cut) | 4–7, median 5 |
| **"intact"**: 🌀/➖/🎾 still live at the end (default) | no tracker | 0–4, median 0 |
| **default = union** | **SEATED** | **4–13, median 8** |
| K10 read from the NEWEST pass (the tab's reader) | NOT (20:01 "closed", rows []) | — |
| Ajay K9 ☀️ carry (≥ +10%, whole band) | NOT (14.1876 vs the 14.19 line) | 15–36, median 20 |
| last after-hours read ≥ +10% (GG names) | NOT (+9.98%) | 3–8, median 6 |
| after-hours high ≥ +10% and last above the close | SEATED (high +23.6%) | 6–12, median 10 |
| "top" with the population cut to K10's 250K volume | NOT (#7 of 30, k 3) | 2–4 |
| rev 1: overnight 20:00–03:50 ≥ +10%, within 8% of the peak | NOT (best +9.4%, last +2.2%) | 1 common stock on the one stored night |

Table 2 — per session, the default groups:

| session | top (n, k) | K10 last AH pass | intact | union |
|---|---|---|---|---|
| 11-17 | 4 (37, 4) | 5 @20:01 | 0 | 8 |
| 11-18 | 4 (36, 4) | 1 | 0 | 5 |
| 11-19 | 4 (32, 4) | 4 | 0 | 6 |
| 11-20 | 4 (34, 4) | 1 | 0 | 4 |
| 11-23 | 7 (64, 7) | 2 | 0 | 8 |
| 11-24 | 5 (43, 5) | 0 | 1 | 6 |
| 11-25 | 6 (52, 6) | 3 | 3 | 11 |
| 11-27 | 7 (65, 7) | 6 @17:01 | 4 | 13 |
| 11-30 | 6 (55, 6) | 6 @20:01 | 1 | 9 (Tue 12-01's expected seats) |

Prior on the signal (the ⓘ caution): the 11-17 study (GG's LISTED names whose after-hours high ran ≥ +13.8% over the
close, n 243, D 10-13 → 11-12) — next day they FELL FURTHER from the open (median open→low −12.2% vs −7.7% for matched
names) and only 24.7% retook the after-hours high vs 51.5%. Next-day A+ rate NOT SHOWN DIFFERENT. In-sample, PROVISIONAL.
The "top" group is the same family: the prior on any edge is null.

## Measured — the engine on his data (spec §5.2)

Read-only, 2026-11-30 ~20:35 ET (outside RTH), a throwaway container from the api image with the worktree's `backend/`
mounted read-only (the live api runs origin/main, which has no `eodwatch.py`):

```bash
docker run --rm --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -v /Users/ajay/clinet-test/.wt-onwatch/backend:/app:ro -w /app cheetah-api:latest python -B scripts/eodwatch_probe.py --base 2026-11-27
```

| base → seat | top n, k, cut | K10 pass | demand | top | intact | seated |
|---|---|---|---|---|---|---|
| 11-27 → 11-30 | 65, 7, +9.9814 | 17:01 | 6: AEHL GLXG LAES MNDR PBK PMVP | 7: AEHL BGL DOGZ EVRL LAES PMVP VESI | 4: DKI FOFO LONA MNDR | **13** |
| 11-30 → 12-01 | 55, 6, +7.1692 | 20:01 | 6: CHRS CIRC CYPH LOOP PCVX TPST | 6: CBIO CIRC LICN LOOP PCVX TPST | 1: RETO | **9** |

11-27 seated, in served order: VESI +86.0, BGL +43.9, PMVP +29.4 (demand+top), EVRL +24.5, LAES +24.1 (demand+top), GLXG
+20.29 (demand, K10 row), DOGZ +14.6, **AEHL +9.9814 (demand+top, #7 of 65)**, MNDR +9.6 (demand+intact 🎾), PBK +6.4
(demand), FOFO −7.0 (intact 🌀), DKI (intact 🎾, no read), LONA (intact 🌀, no read).

11-30 seated (Tue 12-01's seats before his / 🤖 / 🚫 overlaps): LOOP, TPST, PCVX, CIRC, LICN, CBIO, CHRS, CYPH, RETO — the 9
names of Table 2. Both sessions == §1.5: the engine is the planning probes' rule.

Wall time of the judge's reads: `read_day` 0.15–0.17 s, the K10 pass find ≤ 0.002 s, the tracker find ≤ 0.001 s, the whole
judge ≤ 0.18 s — once a session.

Note: an "intact" name is seated even when it closed the after-hours DOWN (FOFO −7.0%, RETO −10.5%) — HIS CALL #4.

## HIS CALL (defaults shipped; each is one constant or one branch)

1. Which names — default = the union of demand / top / intact (`EOD_KINDS_ON`). Alternatives: your K9 ☀️ ≥ +10% carry
   (misses AEHL by $0.0024, 15–36 a session); last read ≥ +10% (misses AEHL); after-hours high ≥ +10% (AEHL in, 6–12 a
   session); "top" only or K10 only.
2. "Stable going into morning" = ranked on the LAST after-hours read and still above the close (`EOD_MIN_PCT` 0). No
   fade-from-peak test (AEHL gave back 11% from 15.94; K8's 8% would drop it). Keep?
3. "End of session" = regular close → extended close (13:00–17:00 on a half day). The last regular hour is NOT read.
4. "Intact" = the 🧠 still live at the end; no move after the close required (FOFO / RETO above). Require up after the
   close?
5. Universe of "top" = that session's Gajjala scanner names. A name +8% on the day with a +20% after-hours run is not read
   (K10 still sees it). Keep?
6. Seats appear at the first 👀 minute of the next session (04:01 ET), not the evening before.
7. No premarket removal (AEHL was +0.8% at 04:00 before running to 25.57).
8. Kept = the seat session + the next market session; a new qualifying session restarts.
9. Up to 18 a session BESIDE the 🤖 18. Count them in the 🤖 18 and evict them first instead?
10. One row per name: 👤 > 🎯/🤖 > 🌆 > ✅.
11. ×: removes the 🌆 seat and blocks it for that session and the next.
12. Words (chip, ⓘ line, glyph 🌆 or 🌙). The ⓘ line keeps "(under $2 too)" and "the 11-17 study" as typed in the spec's
    template — the only digits not read from a constant.
13. The 🤖 section label "🤖 Added today" also holds 🌆 seats (day-2 included). Rename?
14. Live-quote order 👤/🎯/🤖 → ✅ → 🌆 → ⛔🩳🔒; minute budget 🌆 LAST.
15. 🌆 names enter the 🩳 on-entry SI check like every Watch name.
16. 🚫 names never seat and leave next minute; ⛔🔒 adds never seat as intact.
17. The 🌙 overnight scan cron lines are NOT used by 🌆 — keep or drop them.
18. Trim non-GG (Minervini) cron jobs — NOT done; needs your list.
19. No push. Keep?
20. Measure the 🌆 seats' next-session outcome once ≥ 20 sessions exist (OOS, registered first).
21. Out-of-scope defects (separate spec, your yes): (a) GG's 🌙 panel serves [] after the extended close on a half day
    (the tab reads the NEWEST pass); (b) the bar `s` labels ignore half days (11-27 13:05–16:00 marked regular).

## Files

- `backend/chart_maps/gajjala_watch/eodwatch.py` — the engine (judge / select / merge / step / dismiss / payload pieces).
- `backend/chart_maps/gajjala_watch/constants.py` — the `EOD_*` block.
- `backend/supply_demand/rules_info.py` — `_gg_watch_eod_clause()` after the 📅 runseat clause.
- `backend/scripts/eodwatch_probe.py` — the read-only probe (imports the engine).
- `backend/tests/test_gajjala_watch_eodwatch_2026_11_30.py` — the engine's tests (AEHL half-day replica, negatives,
  faults, C7).
- `backend/tests/fixtures/gajjala/ah_runner_2026_11_17_run75.json` — the caution numbers with their JSON paths.
