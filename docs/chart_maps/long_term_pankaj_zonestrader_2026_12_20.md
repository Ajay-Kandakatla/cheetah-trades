# 📅 Long Term — 🧭 Pankaj's zones from his ZonesTrader app (2026-12-20)

Spec: scratchpad `pankaj_zones/spec.md` revision 2 (branch `feat/pankaj-zonestrader-zones-2026-12-20`). Code:
`backend/long_term_list/zonestrader.py` (the ONE reader of his current zones), `import_zonestrader.py` (the re-import
CLI), `data/seed_2026_12_20_zonestrader.json`, `constants.py`, `words.py`, `payload.py`, `api.py`, `zones.py`,
`zone_watch.py`, `weekly.py`, `scripts/long_term_zone_reach_rate.py`. A data refresh of an existing tab: no new signal,
no new push, no gate or threshold touched. **UNMEASURED** — his zones, not a signal.

## 1. His words (verbatim)

Ajay 2026-12-20: "match pankaj's new zones please from his app" + "this is his website" + https://zonestrader.com
(his Long Term page, read in his logged-in Chrome at ~15:10 ET).

The message that started the build run was a URL only, `https://zonestrader.com/practice/next-candle?focus=1`. It
carries no instruction and the page is login-gated; nothing was built for it (HIS CALL #10).

## 2. The source

| item | value |
|---|---|
| app | ZonesTrader — Pankaj's app, Long Term page (`C.ZT_SOURCE_NAME`, `C.ZT_SOURCE_URL` = https://zonestrader.com) |
| read | 2026-12-20 ~15:10 ET, in his logged-in Chrome (`C.ZT_READ_ON`) |
| his prices on the page | as of 2026-12-18 3:00 PM ET, 15-min delayed (provenance only — never served) |
| ETF zones | "ETF zones updated Nov 29, 2026" (his page) |
| framing | "his zones, not advice" (`words.PANKAJ_FRAME` — ours) |
| his app's own label for its zones | **NOT captured, none printed.** `C.ZT_LABEL = None`; no label text is in any captured artefact, so every sentence is built so the clause drops out. A label arrives only through a capture file's `"label"` (HIS CALL #11) |
| capture | `zonestrader_2026_12_20.json`, sha256 `8038a4ff677e05c92ae9817009efb33793ec4084a51f7079c0e9b66cb3fca7dc`, 37,260 bytes; byte copy in `backend/tests/fixtures/long_term_list/zonestrader_capture_2026_12_20.json` |

## 3. What changed

| | |
|---|---|
| rows on his page | 136 = 134 stocks + 2 ETFs (GLD, SLV) |
| new names | 96 (not on the 11-12 list) |
| the 40 saved 🧭 names | all 40 still listed — `BRK.B` on his page = our `BRK-B` (the seed carries `"sheet_symbol": "BRK.B"`) |
| zones changed on the 40 | **NVDA only**: C1 145–155 / C2 110–120 / C3 80–90 (was 190–195 / 165–170 / 145–155) |
| zones unchanged | the other 39, value for value; tier / ZT unchanged on all 40 (CRDO now prints "ZT 8.0", his app's form) |
| with at least one zone | 105 (37 of the 11-12 names + 68 new) |
| "No zones set" | 31 (28 new + FSLR, ODFL, EOG) |
| ETFs | GLD 320–330 / 290–300 / 250–260 · SLV 35–40 / 25–30 / 15–20 — tier and ZT none |
| tiers | A 16 · B 80 · C 23 · none 17 (15 stocks + GLD + SLV) |
| new names already on a screened list | AMD, ASTS, LNG, SMCI, SNDK — they stay in their own category and gain a 🧭 chip |
| unique rows on the tab | 109 → 200 (🧭 table 35 → 126 rows: 35 + 91) |

Zone order checked on every row: C1 > C2 > C3, no overlap, 0 out of order.

## 4. Two sources, two jobs

A zone is never shown or rung from the wrong one; the frozen study is never held by the new one.

| source | file | pin | job |
|---|---|---|---|
| the 11-12 seed — **FROZEN** | `backend/long_term_list/data/seed_2026_11_12.json` (+ `baseline_2026_11_12.json`) | `C.SEED_SHA256` = `74ecc4e36bb89f63715c2c65264e0d01a9e07d8a189218012b81cd593bbc1c00`; baseline sha256 `c34e899ff0159657e1f117d3359192fe5ea074dc2ce62cc8fbfca4b15b9d2a68` | the saved list (109 names), the weekly re-read, the notices, the digest ring set, the forward study's cohort (base frozen 2026-11-13, 109 prices) |
| his CURRENT zones | `backend/long_term_list/data/seed_2026_12_20_zonestrader.json` (`C.ZT_SEED_FILE`) | `C.ZT_SEED_SHA256` = `38278482cd4e6fcc08235120da86a78846af3e6a0ed8ff20aa1fd224675ec52f` (the value the importer printed, pasted into `constants.py`) | every surface that shows or rings a Pankaj zone: the tab, the 🔔 block, the zone pass, the weekly zone line |

`seed.py`, `forward.py`, `facts.py` and both 11-12 files are not edited. Neither loader reads the other's file (tests).

**A zones-only row** (one of the 96 new names): his tier, ZT score, zones, our zone read, Today %, house chips and the
status "Zones only". No name, sector, stage or sales line; not on the weekly re-read; never in the digest; never in the
forward study; never in a top strip, `changed` or `started_moving`. A listed name with no zone prints "No zones set on
ZonesTrader" and carries no zone-read line.

**🧭 table order**: his ZT score high → low, the 40 saved names in their saved relative order, the 15 unscored stocks
next, GLD and SLV last.

## 5. The Agg rule (his app has no Agg)

`C.PANKAJ_AGG_MODE` — one switch, three modes:

| mode | effect |
|---|---|
| `keep_unchanged` (**shipped default**) | the 11-12 Agg is kept ONLY on a saved name whose C1–C3 on ZonesTrader equal its 11-12 values, value for value — **25 names**. **NVDA — the one ladder he replaced — carries no Agg.** No new name ever has one |
| `keep_cohort` | the 11-12 Agg on every saved 🧭 name — 26, NVDA's 205–210 included (v1's rule) |
| `drop` | no Agg anywhere; the tab matches his app exactly |

The importer prints the names that lose their Agg under the current mode ("Agg not carried (ladder changed): NVDA").

Facts for the pick (HIS CALL #1):

- 11-12 Agg names: 26 → 25 with an unchanged ladder + NVDA. NVDA's C ladder moved down 45 points (C1 190–195 → 145–155);
  its 11-12 Agg is 205–210.
- At his capture price, of the 26 Agg names: **10 sat UNDER the Agg low** (TSM, ASML, MSFT, LRCX, GOOGL, NVDA, AMAT,
  CLS, UBER, KLAC), **2 inside it** (BKNG, SOFI), 14 above.
- With the Agg kept, our tab disagrees with his app on those names:

| name | our read (Agg kept) | his app |
|---|---|---|
| KLAC | "6.2% under Pankaj's Agg zone low (163)" | "Above all zones" |
| ASML | "6.9% under … Agg zone low (1540)" | "Above all zones" |
| BKNG | "In Pankaj's Agg zone (145–155)" | "Above all zones" |
| INTU | "1.0% over … Agg zone top (275)" (= near, so 🎯 enterable) | "Above all zones" |

- Of the 115 pushes so far, 37 were Agg reaches. Dropping NVDA's Agg alone changes nothing in the 20-session window
  (0 reaches on 205–210).
- His Google Sheet (130 names on 12-01, with an Agg column) was NOT read — the ask names his app.

## 6. Push scope — not widened

`C.ZONE_PUSH_SCOPE = "cohort"` (MINE, HIS CALL #3). The zone pass READS and LOGS every listed name (the on-tab 🔔 list
covers every name with zones); it LATCHES and SENDS only for the 40 names of the frozen 11-12 🧭 list. NVDA rings on his
new zones. Every out-of-scope reach is logged with `push_reason == "scope"` (plus the pass's own reason at that first
write as `pass_reason`), and the tab prints "not sent — phone rings cover the names saved 11-12 only" for it.
`"all"` would ring every listed name.

The "cannot ring" counter counts only the names that can ring (40), so names outside the scope never inflate it.

## 7. How often would it ring? (replay, 2026-12-20, read-only)

A frequency, not an edge claim — no placebo applies. Engine = `long_term_zone_reach_rate.compute(entries, frames,
sessions=20, boot=5000, seed=7)`, one `bulk_cached_frames` find. Sessions 2026-11-20 → 2026-12-18 (20). Reaches per
session, bootstrap 95% CI:

| set | names / zones | close inside (lower) | day range touches (upper) | max in a day | what kind of number |
|---|---|---|---|---|---|
| A. the 40, 11-12 zones (live today) | 40 / 113 | 2.90 (2.15–3.65) | 4.65 (3.65–5.65) | 9 | zones fixed 11-12, BEFORE the window → out of sample. Realised over the same sessions: 91 logged = 91 pushed = 4.55 / session, max 9 |
| B. the 40, his new zones, every 11-12 Agg kept (v1's push set) | 40 / 113 | 2.90 (2.20–3.70) | 4.65 (3.65–5.60) | 8 | differs from A on NVDA only (old zones reach 11-23, 11-24, 12-02; new 11-24, 12-02, 12-15) |
| **B1. THIS BUILD's push set: the 40, his new zones, Agg only where C1–C3 are unchanged** | 40 / 112 | 2.90 (2.20–3.70) | 4.65 (3.65–5.60) | 8 | = B: NVDA's Agg 205–210 had 0 reaches in the window |
| B2. the 40, Agg dropped everywhere | 40 / 87 | 2.10 (1.40–2.90) | 3.20 (2.30–4.05) | 7 | what `PANKAJ_AGG_MODE = "drop"` would ring |
| D. the 96 new names | 96 / 133 | 2.85 (2.00–3.75) | 5.30 (4.60–6.00) | 9 | **HINDSIGHT, zone dates unknown — biased toward over-count. NOT an estimate.** |
| C. all 136 (as probed, NVDA's Agg in) | 136 / 246 | 5.75 (4.40–7.15) | 9.95 (8.55–11.45) | 17 | A-type + D-type mixed; the shipped default has 245 zones, same counts |
| C2. all 136, Agg dropped | 136 / 220 | 4.95 (3.65–6.25) | 8.50 (7.20–9.85) | 14 | same caveat as D |

How to read it:

- **Measured:** this build's default leaves the 40 names' rate where it is (A → B1: same mean, max 9 → 8; the only
  difference is NVDA). The realised **4.55 / session** (last 20 sessions, 11-20 → 12-18: 91 reaches logged, 91 pushed,
  max 9) sits at 0.98 × row A's day-range read — that calibrates the replay for zones fixed BEFORE the window, and only
  for those.
- **Not measured: what widening would add.** Row D is hindsight and **not an estimate**: the 96 names' zones carry no
  set date, his page itself says "ETF zones updated Nov 29, 2026" (inside the window), and zones drawn after the price
  action touch more often in hindsight. NVO has 13 of the 20 sessions missing. The CI is an iid session bootstrap over
  20 sessions whose busiest days are consecutive (11-20, 11-23, 11-24, 11-25) — it is too narrow. v1's "+5.3 a session,
  roughly double" is withdrawn.
- The earlier ship-gate replay (2026-11-13, 60 sessions, the 40 names: close-inside 1.70 / session, day range 3.68) is in
  `long_term_zone_alerts_2026_11_12.md`.

### The forward read — `--from-log`

The measurement for HIS CALL #3 is the build's own log, read forward, out of sample:
`scripts/long_term_zone_reach_rate.py --from-log` — ONE read-only find on the zone state collection, no frame read.
It keeps the sessions logged under the current `zones_id` (zones file + sha + Agg mode) and counts per session:
`in_scope_logged`, `in_scope_rang`, `out_logged` (`push_reason == "scope"`) and `out_could_ring` (a scope record first
logged at a pass that could push). Its display gate is **`C.FORWARD_MIN_SESSIONS`** (= `RB.REBALANCE`, 21 sessions),
reused by name — below it the table prints under "too early — n of 21 sessions". On the deploy day it prints
"too early — 0 of 21 sessions". Limits: the first session after a deploy is partial (under-read), and a new zones file
or Agg mode changes `zones_id`, so each import restarts the count.

### Re-run (read-only, cache only, outside RTH, throwaway container, one at a time)

```bash
mkdir -p /Users/ajay/clinet-test/eod-audits/research/pankaj_zones_replay && docker run --rm --cpus 2 --memory 2g --network cheetah-market-app_default --env-file /Users/ajay/clinet-test/cheetah-market-app/backend/.env -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 -v /Users/ajay/clinet-test/cheetah-market-app/backend:/app:ro -v /Users/ajay/clinet-test/eod-audits/research/pankaj_zones_replay:/out -w /out cheetah-api:latest python -u /app/scripts/long_term_zone_reach_rate.py --sessions 20 --boot 5000 --seed 7 --zones current --scope push
```

| flags (replace the last four) | reproduces |
|---|---|
| `--zones cohort --scope push` | row A: 2.90 / 4.65, 113 zones |
| `--zones current --scope push` | row B1: 2.90 / 4.65, max 8, 112 zones |
| `--zones current --scope new` | row D: 2.85 / 5.30 — hindsight, not an estimate |
| `--zones current --scope all` | row C's counts: 5.75 / 9.95, max 17, 245 zones |
| `--from-log` | the forward read above |

Same sessions only if run before the next daily bar lands; otherwise report the new window beside the old one, never
overwrite.

## 8. NVO and SKHY stay stale (outside the scan universe)

Last daily bar per name over the 136 (12-20): 134 at 2026-12-18 · SKHY 2026-12-17 · NVO 2026-12-01 · 0 missing frames.
NVO, SKHY, GLD and SLV are the four of the 136 not in `sepa.universe.load_universe()`. Nothing on a schedule refreshes
NVO and SKHY, so their bars drift further every session. The build does not repair that (HIS CALL #5). Instead:

- a zone line read at a close older than the newest close on file carries that close's date:
  "13.3% over Pankaj's C1 zone top (36) · at the 12-01 close — no newer bar on file" (NVO; at his 12-18 price it is
  6.9%);
- neither is one of the 40, so no phone effect, and the "cannot ring" counter does not count them.

GLD and SLV are fresh today (bars to 12-18). WHICH job keeps them fresh was NOT traced — re-checked on the next
session; if either stops, it joins NVO / SKHY under HIS CALL #5. Any other listed name that leaves the universe later
joins this class silently — the dated line is the only tell.

## 9. Stored weekly lines keep their old labels

Stored runs are the record and are served as stored. 24 zone events are stored; W48 holds "🧭 NVDA in Pankaj's C3 zone
(145–155) at the 11-27 close". After this build NVDA's row says "C1 145–155 · C2 110–120 · C3 80–90". The stored line
carries its own edges and date and is never rewritten (HIS CALL #15). From this build on, the weekly zone line for the
40 reads the CURRENT zones (close and close date still from the week's facts).

## 10. A zones-file fault (missing, unreadable, sha changed, bad row)

Fail closed where a zone is shown or rung; never hold the 109-name study.

| surface | effect |
|---|---|
| 📅 tab | error state: "Pankaj's zones file could not be used: …" — never a fallback to the 11-12 zones |
| zone pass | returns the seed reason and rings nothing |
| weekly run | still runs: the 40 zone lines are skipped, stage / sales / started-moving events, the digest and the forward point are computed as on a healthy week; the run doc records `sources.zones_file = {ok: False, reason: "file changed or unreadable — zone lines skipped this week"}` and the tab's source list prints it. That week's digest title counts 0 "in Pankaj's zones" |

A FROZEN-seed fault still fails the week exactly as before. Whether a zones fault should fail the week too = HIS CALL #13.

## 11. Re-import recipe (his next update)

1. Capture his Long Term page in his Chrome into a capture JSON (`{"source", "rows": [...]}`, same row keys; his app's
   label, if he wants it shown, as a top-level `"label"`).
2. One command — validates, writes the next dated seed, prints counts, notes, the order report, the diff against the
   11-12 list and the current file, the Agg names not carried, the sha256 and four constants lines. No network, no
   Mongo. The 12-20 import as run (a new capture changes the path and the three dates):

```bash
cd /Users/ajay/clinet-test/cheetah-market-app/backend && .venv/bin/python -m long_term_list.import_zonestrader tests/fixtures/long_term_list/zonestrader_capture_2026_12_20.json --read-on 2026-12-20 --prices-as-of "2026-12-18 15:00 ET (15-min delayed)" --etf-zones-updated 2026-11-29
```

   Exit 0 written · 2 validation errors · 3 out-of-order rows (written as published only with
   `--accept-as-published`, on his word — HIS CALL #12) · 4 the target exists with different bytes (no `--force`) or
   names a frozen 11-12 file (refused always).
3. Paste the four printed lines into `constants.py`: `ZT_READ_ON`, `ZT_SEED_FILE`, `ZT_SEED_SHA256`, `ZT_LABEL`.
4. Re-date the 12-20 pins (the dated tests and fixtures that name this capture).
5. Run the tests.
6. Deploy all three — `cron` carries the zone pass and the weekly run; outside RTH:

```bash
cd /Users/ajay/clinet-test/cheetah-market-app && ./deploy-cheetah-main.sh api cron frontend
```

## 12. What is NOT built

- The 96 new names on the weekly re-read (stage / sales lines, the digest, a second forward cohort) — HIS CALL #4.
- Widening the phone rings past the 40 — HIS CALL #3.
- A refresh for listed names outside the scan universe (NVO, SKHY) — HIS CALL #5.
- The Agg from his Google Sheet — HIS CALL #1 (d).
- Any rewrite of stored weekly runs — HIS CALL #15.
- **The `/pankaj` page** — untouched. It still shows MRVL pullback 195–210; ZonesTrader has MRVL C1 160–170 / C2
  100–120. VG and OKE are not on ZonesTrader. It changes on "update Pankaj's page" — HIS CALL #14.
- Anything for the `practice/next-candle` page — HIS CALL #10.
- His app's status column ("Approaching Zone 1" …) and his 12-18 prices are not served; our engine reads our close.
- No new payload key, no FE component change.

## 13. HIS CALL (spec §7)

Defaults are what ships; each is a one-constant or one-line change on his word.

1. **Agg** — default `keep_unchanged` (25 names; NVDA's 205–210 dropped). Options: `keep_cohort` · `drop` · read the
   current Agg from his Google Sheet.
2. **"Approaching" / near** — ours stays `ENTERABLE_ABOVE_PCT` (1.0% above the zone top); his app flags about 5% (GLD at
   333.99 reads "Approaching Zone 1" there). Not changed.
3. **Phone-push scope** — default the 40 (4.55 / session realised, max 9). What all 136 would add is NOT known (row D is
   hindsight). `--from-log` reads it forward; display gate `C.FORWARD_MIN_SESSIONS` (21) — the critic suggested 10, the
   number is his.
4. **The 96 on the weekly re-read** — not done.
5. **NVO and SKHY** — dated line, no repair; a refresh list for names outside the universe is his call.
6. **🧭 row order** — default his ZT high → low; alternative his app's order.
7. **126 rows in the 🧭 table** — the 31 no-zone names are shown ("Zones only"); hide them behind 🎯 by default? Not done.
8. **Oversold tab's 📅 cohort** — stays the 109 saved names.
9. **Shared viewers** (Chiru ×2, Naresh) will see all 136 names and the ZonesTrader source line.
10. **`https://zonestrader.com/practice/next-candle?focus=1`** — nothing built; what does he want from it?
11. **His app's label** — none printed; to show it, read it off his screen into the capture's `"label"` and re-import.
12. **A future out-of-order row** — refused and reported; carried as published only with `--accept-as-published`.
13. **A zones-file fault on a weekly run** — default: the week runs without zone lines; alternative: fail the week.
14. **The `/pankaj` page** — untouched (MRVL 195–210).
15. **Old labels in stored weekly lines** — kept as stored.
