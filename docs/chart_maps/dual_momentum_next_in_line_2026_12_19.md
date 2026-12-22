# ⏭️ Next in line on the 🏎️ Dual Momentum tab (2026-12-19)

Outside Gajjala (house Dual Momentum side). **Display only — a fact list, never a signal.**

## The ask, verbatim

Ajay, 2026-12-19, the whole message:
> For 1 is there any better way to back test? I heard there are other apps like tasty trade to test strategies
>
> or any other cheaper free ones I don't wannw awster tokens
>
> for 2 Yes
>
> for 3 yes please fix the data issue what is the data issue?

This build is "for 2 Yes" only: the "next in line" list from the Dual Momentum ahead study's
his-call list (memory `dm_predict_ahead_ask_2026_12_18.md`). Item 1 (backtest tools) and item 3
(the data fix, worktree `.wt-pricefix`) are not in this build.

No study figure is typed in this note: the values live in the generated extract
`backend/chart_maps/data/dm_ahead_2026_12_18.json`; every sentence below is shown with its
`{placeholders}`. The study and every cited field: `docs/research/dm_ahead_2026_12_18.md`.

## What the list is

- The names ranked `LIMIT_MAX`+1 … `NEAR_MULT × LIMIT_MAX` (ranks 81–240 today) on the SAME Dual
  Momentum ranking that builds the tab's top list. This is the study's `near` band by formula
  (`dm_next.NEAR_MULT` and `dm_next.MISS_MULT`, each defined once and test-pinned to the study's
  `dm_const.py`).
- ONE engine call, widened: `DMT.build` asks `sepa.dual_momentum.compute(top_n = NEAR_MULT × LIMIT_MAX)`
  once. `picks[:LIMIT_MAX]` stays the tab's pool (ranks unchanged — the rank does not depend on
  `top_n`); `picks[LIMIT_MAX:NEAR_MULT × LIMIT_MAX]` is next in line (`dm_next.split`). No second
  call, no re-rank. A name with no 12-month return has no rank and is simply not listed.
- It rides the board payload as `dual_momentum_board.next_in_line` (ready state only): no extra
  request, no extra per-request read.
- On the page: a `StudyNote` fold right under the tile grid (`.cm-foot`), **collapsed by default**.
  The headline (with the verdict) is always visible; the lines, limits, sessions note and the table
  are folded. Once opened it stays open on reload (`cm.study.open.dm-next-in-line`).
- Table columns: Rank · Name · 12m · Sessions here. Rows in rank order, as served. The FE composes no
  sentence, formats no number, sorts nothing.
- No rows in the band, no usable extract, or a study list size other than `LIMIT_MAX` → the block is
  `null` and the section is ABSENT (never an empty-looking fold).

## Shapes

### Block (`dm_next.block`, key order as served)

```
{kind: "dm_next_in_line", is_signal: false, lo: {pool}, hi: {NEAR_MULT*pool}, n: {n},
 first_rank: {first}, last_rank: {last},
 headline, lines: [l0, l1, l2, l3], limits, sessions_note,
 columns: [{key: rank, label: Rank}, {key: symbol, label: Name},
           {key: return_12m, label: 12m}, {key: sessions, label: Sessions here}],
 rows: [{symbol, name, href, rank, rank_text: "#{rank}", return_12m, return_12m_text,
         sessions, sessions_text}],
 sessions: {available, asof, since},
 study: {id: "dm_ahead_2026_12_18", doc: "docs/research/dm_ahead_2026_12_18.md",
         results: "eod-audits/research/2026-12-18_dm_ahead/results.json", sha256}}
```

`return_12m` goes through `DMT._f` (finite or null); `return_12m_text` through `DMT._pct` ("—"
when missing). `href` is the tab's `_href(symbol)` (null when it fails).

### Sentences

`{lo1}` = pool + 1, `{hi}` = `NEAR_MULT` × pool, `{mh}` = `MISS_MULT` × pool, `{k}` = number of
`FWD_READS`; every other placeholder is a field of the extract (see the research note).

- Headline: `{MARK} Next in line — {n} names in ranks {first}–{last} · a fact list, not a signal · about {reach} in 100 reached the list within a month; none of the {k} reads judged on them beat look-alikes after costs`
- Line 0: `Reach rate — of {reach_fired} name-days in ranks {lo1}–{hi} on {reach_dates} monthly dates ({verdict_from} → {verdict_to}), about {reach} in 100 reached the list within a month ({horizon} sessions). A plain share: no look-alikes, no interval.`
- Line 1: `Where arrivals came from — of {arrivals} arrivals over the full history (prices {panel_first} → {panel_last}), {near}% sat in ranks {lo1}–{hi} a month before; {off}% were not on the scan at all.`
- Line 2: `Reads on these names — none of the {k} judged beat look-alikes after costs ({verdict_from} → {verdict_to}; {n_min} to {n_max} trades each; intervals at {level}%): {FWD_READS labels}. Too few look-alikes to judge: {FWD_LEFT_OUT labels}.`
- Line 3: `Buying on arrival — did not beat ranks {lo1}–{mh} either: {arr_xn}% a trade vs them ({arr_ci_lo}% to {arr_ci_hi}% at {level}%, by date; {arr_n} trades, {verdict_from} → {verdict_to}). Against random names on the scan: {arr_vs_random}% (numbers only).`
- Limits: `One tape, one-month holds, after costs. The list as a whole was never compared with look-alikes, and the arrival control (ranks {lo1}–{mh}) is half of this list — nothing here is a reason to buy it. The study re-ranked history from its own prices: on {today_as_of} its top {top_n} matched the served list on {parity_overlap} of {served_top80}; the overlap of ranks {lo1}–{hi} was not measured. Study: {STUDY_DOC}`

### Sessions note (by the ledger read)

- Available: `Sessions here = closes in a row in ranks {lo1}–{hi}, as recorded by the scan after each close — through {asof}, counted since {since}. 0 = not in these ranks at that close. How long a name has sat here was not studied.`
- No record yet: `Sessions here: no close recorded yet — counting starts at the next scan after the close.`
- Missed close: `Sessions here: a close was not recorded (last record {asof}) — counts restart at the next scan after the close.`
- Anything else (store down, read failed): `Sessions here could not be read this time.`

## The ledger (`dm_next_sessions`)

- **Who writes it.** Only `chart_maps.dm_next_store.record_after_scan`, called by the fenced
  `_dm_next_hook(kind)` in `sepa/context_refresh.after_scan`, right after `_long_term_hook(kind)`.
  That hook is reached only by the CLI `sepa.cli scan` / `fast-scan` (cron: the 16:30 ET Mon–Fri
  `fast-scan --mode broad`), plus the manual `python -m chart_maps.dm_next_store [--dry-run]`. The
  API never writes it; a scan started from the app and the hourly `vcp-watch` scan never write it.
  The hook never changes what `after_scan` returns.
- **One doc per closed session:** `{_id: "YYYY-MM-DD", session, lo, hi, symbols (rank order), n,
  universe_size, by, scan_generated_at, built_at}`. No TTL. An empty band from a full scan is
  recorded too (`n` 0).
- **How its day is chosen.** The MODAL last-bar day of the cached frames of the names the engine
  just ranked (`prices.bulk_cached_frames`, one find, never a fetch; day via `prices._day_index`);
  a tie goes to the newest day. Never a benchmark (SPY) frame: the 16:30 scan does not refresh it.
  A session whose bar is still printing (today, and `prices.trade_session` in premarket / rth) is
  not recorded. The day must be a market day on the house calendar
  (`supply_demand.key_levels._is_market_day`).
- **A smaller scan never shrinks a session.** A held doc built from a larger `universe_size` is not
  replaced (`smaller_universe`); an equal or larger one replaces it (last write wins).
- **The count rule.** "Sessions here" = recorded closes in a row in the band. At memo build the API
  makes ONE `find` and walks the house calendar (`key_levels.prev_market_day`) back from the last
  recorded close: the anchor is the newest market day, or the day before it when that is today and
  today's close is not recorded yet. +1 per consecutive day whose doc holds the name; a day with no
  doc or without the name ends the run. The read window is `READ_SESSIONS` (=
  `DM.LOOKBACKS["return_12m"]`, I/O sizing, not a rule); a run through the whole window prints
  `{n}+`. Docs with another `lo` / `hi` are ignored. No price frame is read; the live build adds
  nothing to a count, so a session is never counted twice.
- **0 and "—".** `0` = in the band now but not at the last recorded close. `—` = no count: no close
  recorded yet, a close missed (counts restart at the next recorded close), or the store could not
  be read. Every row reads "—" until the first close is recorded.

## What it does NOT do

- It changes no gate, sort, filter, push, alert or lane, and adds no push. `is_signal` is false.
- It is not liquidity-filtered and ignores the tab's filter boxes and sorts (🌀 / 📍 / 🔑, 🎯,
  themes, limit). The tiles do not change: same ranks, counts, header, filters, sorts and note.
- No tiles, charts or zone reads for these names; no extra request when the fold opens.
- No figure typed in code or docs: every number is read from the extract; a word other than NULL,
  a span other than the verdict half, or a missing / changed field → nothing is served (fail closed).
- It does not measure how long a name has sat in the band before it reaches the list (not studied),
  nor the overlap of the served band with the study's band (not measured).
- It does not work around the missing 12-month returns (the data fix runs in another worktree).

## Design

| Piece | Where |
|---|---|
| Band, split, verdict extract reader, sentences, block (pure) | `backend/chart_maps/dm_next.py` |
| Ledger (the only writer), session day, streaks | `backend/chart_maps/dm_next_store.py` |
| Generated extract + its script (host only) | `backend/chart_maps/data/dm_ahead_2026_12_18.json`, `backend/scripts/dm_ahead_extract_2026_12_19.py` |
| Widened engine call, `next` / `next_streak` in the memo entry | `backend/chart_maps/dual_momentum_tab.py` `build` |
| `next_in_line` on the ready block | `backend/chart_maps/board.py` `dual_momentum_tiles` |
| After-scan hook | `backend/sepa/context_refresh.py` `_dm_next_hook` |
| Parser / component / styles | `frontend/src/lib/dmNextInLine.ts`, `frontend/src/components/DualMomentumNextInLine.tsx`, `frontend/src/styles/dmNextInLine.css` |
| Type + page line | `frontend/src/lib/chartMaps.ts`, `frontend/src/pages/ChartMaps.tsx` (after `.cm-foot`) |

## Tests

- `backend/tests/test_dm_next_2026_12_19.py` — band / split (incl. NEG: no band rows, top names
  never in the band, bad ranks dropped); block keys and order, NaN-free; `verdict()` fails closed on
  every bad extract; every served figure equals the extract; NEG wording ("did not pay", "paid",
  "bounc"…); SOURCE GUARD (no figure in `dm_next.py`, `NEAR_MULT` / `MISS_MULT` once each);
  host-only pins field-for-field to `results.json`, sha, `dm_const.py`; DOCS GUARD over this note
  and the research note; the shipped extract's sha.
- `backend/tests/test_dm_next_store_2026_12_19.py` — session day (the benchmark one session behind
  still gives the names' day), open session, calendar, record (incl. `smaller_universe`,
  `write_failed`), record after scan (engine called once, NEG paths write nothing), streaks (holes,
  0, capped, `lo` / `hi`, no double count across today's write, `no_record` / `missed` /
  `read_failed`), source guards (only the hook calls the writer; no SPY; no push / alert imports).
- `backend/tests/test_dm_next_wiring_2026_12_19.py` — one widened engine call; tiles and band
  disjoint; NEG: no band → `null`, warming / no_scan / error → `null`; the tiles unchanged by the
  band; NaN-free JSON; memo isolation; hook order and swallowed failure.
- `backend/tests/test_dual_momentum_tab.py` — the one-call pin now reads
  `[{"top_n": DN.engine_top_n(80)}]` (`# WIDENED 2026-12-19`).
- `frontend/src/components/DualMomentumNextInLine.test.tsx` — every fixture
  `__fixtures__/dm_next_in_line_*.json`: headline visible, fold closed, served text verbatim, rows in
  served order; NEG: every invalid block renders NOTHING; junk rows dropped; no NaN / undefined /
  "bounce"; source guard (no sort, no `toFixed`, no `Math.`, no figure).
- `frontend/src/pages/ChartMapsDualMomentumNext.test.tsx` — the fold follows `.cm-grid`; present
  with zero tiles; opening it makes no request; NEG: absent with no block, warming, another tab.

Host run required before ship: `tests/test_dm_next_2026_12_19.py -rs` with 0 skipped (the pins and
the docs guard skip in the image).

## HIS CALLS (defaults built; no figures here — the served values are in the fold)

1. **Verdict wording.** Built: "none of the reads judged on them beat look-alikes after costs";
   arrivals "did not beat" the near-miss ranks; limits "nothing here is a reason to buy it". "Did
   not pay" is not what the file says (both the arrivals and the band made money on their own before
   any comparison). Also his: show the band's own raw one-month number (no comparison)? Built: not
   shown.
2. **What "sessions" counts.** Built: closes in a row in the band as recorded by the 16:30 scan;
   0 = in the band now but not at the last recorded close; "—" until the first close is recorded.
   Alternatives: count the live view as one; total sessions, not in a row; back-fill by re-reading
   old bars (not what the scan saw then).
3. **The ledger rides the scan.** One extra ranking pass plus one cached-frame read at the end of
   each CLI scan in cron, a new collection `dm_next_sessions`; the deploy includes `cron`. Say no →
   no sessions column.
4. **Scope of the list.** Every rank in the band, thin names included, untouched by the tab's
   filter boxes and sorts.
5. **Study link.** Served as the docs path in the fold (docs are not served by the app). A
   clickable link needs a docs route or a repo URL.
6. **Fold memory.** Closed by default; once opened, it stays open on reload.
7. **Placebo beside the arrival number.** Built (house rule: a number ships with its interval and
   placebo): "Against random names on the scan … (numbers only)". It reads the other way from the
   number beside it. Say drop → one clause removed.
8. **A missed scan resets every count.** Built: no refill; the fold says a close was not recorded.
   Possible: cron refills a missed day by re-ranking with the engine (a re-read, not what a scan saw
   that day).
9. **Seed.** After deploy, `python -m chart_maps.dm_next_store` once in the cron container writes
   the last closed session's doc (a prod write), so counts start from day one instead of "—" until
   the next 16:30 scan.

## Latency and LIVE verification

_Placeholder: the main session fills this (request p50 / p95 and bytes, memo-build ledger read,
scan-hook seconds; the throwaway-container payload and the first ledger doc)._

## 2026-12-22 — the table starts at rank 1

Ajay 2026-12-22: "Why is Dual momentum showing ranks from 80? Can you show me all from rank 1 here please?"

- Ranks 1–80 were missing by design: they are the tab's own list (the grid above); the fold was built for ranks 81–240 only.
- Now `dm_next.block(..., top=entry["picks"])` also serves `top_rows` (ranks 1..pool, same row shape, Sessions cell =
  `ON_LIST_TEXT` "on the list", `on_list: true`), `top_divider` and `band_divider`. The board passes the memo's
  `picks` (no new engine call, no new read).
- The FE renders: top divider → ranks 1–80 → band divider → ranks 81–240. A payload without `top_rows` renders as before.
- The headline, lines and limits are unchanged and still describe ranks 81–240 only; the sessions ledger still counts
  only the band. Nothing new was measured.
- Tests: backend/tests/test_dm_next_top_rows_2026_12_22.py, frontend/src/components/DualMomentumNextInLine.top.test.tsx.
