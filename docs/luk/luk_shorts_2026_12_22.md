# 🥇 Luk ↓ shorts, 50/150 tiers, new-video refresh, daily-facts warm order (2026-12-22)

Spec: BUILD SPEC luk-shorts Rev 2 (2026-12-22), revised after a 14-finding critique (C1–C14) and five pins the planner
found (P1–P5). Package `backend/chart_maps/luk/`. Tag: 🔴 outside Gajjala. Nothing under `chart_maps/gajjala/`,
`push/` or `trading/` changes.

**Display only. Recorded in shadow. Never sent. UNMEASURED.** No Cheetah measurement of a Luk short exists, and the
prior on a new signal here is null (see "UNMEASURED" below). Nothing in this build sizes, orders or enters a lane, and
no sentence here or on any surface says a short pays. Not advice.

## 2026-12-25 — after an early close: history, watch ended, each side's own counts

2026-12-24 closed at 13:00 ET, but the pass runs to 16:05, so the archived board carried short cards broken after the
close: Z (entry bar 13:15), CBUS and ZG (13:05). GDX broke at 10:20 and stayed "broke down earlier". Alerts already
refused the late bars (`luk/alerts.py` `outside_rth`); the board and the entry feed did not say so. Long and short:

- **History only.** A card whose entry bar `outside_rth` refuses serves `watch.history_only` and
  "after the 13:00 ET close, history only" (the hour from the house calendar). The same function decides; there is no
  second close rule. Such a card is never served or counted as an A+ (it reads "earlier"), and the entry feed never
  calls it `current_aplus`. A trade card with no readable entry bar is treated the same way. The stored read is
  untouched, and the pass's own card list still uses the stored state.
- **Watch ended is not a trade exit.** `watch.ended_text` says his entry window closed (the setup's own window) or the
  session closed. `watch.exit_text` ("paper trade exit not known here") prints only where the board cannot know: a short
  card (this board does not read the short 🏁), or a long A+ the 🏁 recorded and has not graded. A long card with an
  open or graded 🏁 row, or with no row at all, never prints it, nor does a card folded at its stop by the live poll.
  The 🏁 "ended" words stay the only exit words. The board has its own `watch` line once the session closed. In the
  entry feed nothing is current at or after the session's close; the row reads `window_ended` / `session_closed`,
  never stopped.
- **Counts.** The ↓ Shorts sub used to serve the long side's `counts`. It now counts the short setups in the short
  reads, plus the short step's own `read` and `candidates`. `screened` (shared) and `shortlist` (unknown) are null with
  a word in `counts_scope.null_words`; a short side that was not read is null, never 0. The read-only MCP passes
  `counts_scope` and `watch` through.
- **One answer to an agent.** `get_entry_context` serves a Luk row with the board's own `state`, `history_only` and
  `history_text` (the same functions as `list_setups`), and keeps the stored state as `native_state`. 🚩 rows are
  unchanged.

No scan, gate, threshold, push mode, stored doc or cron path changed. Tests:
`backend/tests/test_luk_early_close_2026_12_25.py`, `frontend/src/components/LukCard.watch.test.tsx`. UNMEASURED.

## The ask, verbatim

Ajay, 2026-12-22 (the video https://youtu.be/-XRflzsd2H0):

> Luk has a new video now can you check if he has any new fórmulas or updates and update our tab please i think he is
> also shorting stocks now not just bullish

His answers to the six questions (verbatim, as relayed):

```
1. Build the short section, display only? [yes]
2. Watch tiers: switch to 50/150, or show both? [switch]
3. Short stop: high of the day, with a 5% cap like the longs? [yes]
4. Parabolic size: about 10× the daily range above the weekly 9 EMA, from his one gold trade. Use it? [yes, labelled as one trade]
5. When does a short count as closed on 🏁? First daily close above the 9 EMA, which mirrors the longs, or at the 21 EMA? [close above the 9]
6. Allow ETFs on the short side, like SOXS, GLD and SLV? Our tab excludes them today. [yes]

Yes please
```

He also said yes to the daily-facts fix (shortlisted names had no daily facts all morning).

## The source

- The video: TraderLion, "+2115% Return In 1 Year - Trading Pullbacks & Shorts over Breakouts",
  https://www.youtube.com/watch?v=-XRflzsd2H0 (registry source `L9`).
- The research read: `/Users/ajay/clinet-test/eod-audits/research/2026-12-22_luk_new_video/REPORT.md` (§2 shorts, §5
  proposal, §6 questions) and `claims.json` (8 chunks, 250 claims).
- The transcript: `-XRflzsd2H0.txt`, 4,846 auto-caption lines in the `[h:mm:ss] text` format of the six older
  fixtures; byte copy at `backend/tests/fixtures/luk/-XRflzsd2H0.txt`, sha256
  `2a44ec7bd32737ec3eec9390d32ce09e5f5f4f48fca804ae1becfb852ff0ac18` (the twelfth entry of `LUK_SOURCE_SHA256`).
  Every quote below was checked against the line it cites. No quote crosses a word the package's source guard bans.
- Two caption traps found while mapping:
  - His trend words at 1:27:31 are about the **9** ("nine starting to trend down and staying under the 21"). The REPORT
    wrote "EMA21 slope < 0"; no caption says the 21 is falling. Built on the 9 (HIS CALL #32).
  - The captions write SOXS / SOXX / SOXL for his semis charts interchangeably: 1:21:11 "the SOXS um back in June",
    1:27:13 "SOXL" (the chart of the pullback-short quote), 2:50:52 "when the SOXS is down 8%, SOXL is down 24%" (a
    1× / 3× pair, so that "SOXS" is SOXX). Which semis chart he shorted is not settled by the captions (HIS CALL #39).

## Every rule with its cite

### Constants (`constants.py`, the only number source)

Tag = the comment on the first line of the assignment. `LUK` = a cite of his words (file:line `[ts]`), `MINE` = our
choice (with its HIS CALL), `Ajay` = his answer of 2026-12-22, `derived` = built from other constants.

| constant | value | source |
|---|---|---|
| `LUK_RISK_2026_PCT` | 0.3 | LUK 510-511 `[0:22:01]` "lowered my risk per trade from um 0.5% last year to 0.3%" — HIS CALL #22 settled (the older "3% risk per" was a caption slip) |
| `LUK_RISK_STEPS_PCT` | (0.5, 0.4, 0.3) | LUK 518-520 `[0:22:18]` "using like 0.4% like trying to lower it a bit by bit" — listed, never sized |
| `LUK_POSITION_PCT` | (25, 30) | the existing cite + "his 2025 sizing" |
| `LUK_POSITION_2026_PCT` | (21, 22) | LUK 3530-3531 `[2:38:36]` "the normal sizing will be like a 21 22% sizing" — listed, never sized |
| `LUK_POSITIONS_USUAL` | (5, 8) | LUK 3047 `[2:16:31]` "around five to eight positions" — listed only |
| `LUK_DD_GOAL_PCT` | 15 | LUK 1536 `[1:07:31]` "limit my drawdown under 15%" — his goal, listed only |
| `LUK_WATCH_PXVOL_SPLIT_USD` | ($100M, $500M) | LUK 2938-2940 `[2:11:39]` "higher than 500 million dollar volume or like between 100 to 500 million dollar volume" — a chip, never a gate |
| `LUK_TIER_EMAS` | (50, 150) | LUK 2947-2948 `[2:12:03]` "stay above the 50 and the 150 EMA" |
| `LUK_TIER_RULE` | `close_vs_50_150` | Ajay: "switch" |
| `LUK_INDEX_TREND_EMA` | 50 | LUK 1136-1137 `[0:50:26]` "rejected at the um the the 50 EMA, which is a resistance level" — a state word, never a gate |
| `LUK_SHORTS_ON` | True | Ajay: "yes" (build the short section, display only) |
| `LUK_SHORT_SETUPS` | (`pullback_short`, `parabolic_short`) | MINE — never added to `SETUPS` |
| `LUK_SHORT_SUB` | `shorts` | MINE |
| `LUK_SHORT_LABELS` | ↘️ Pullback short · 🎢 Parabolic short | MINE |
| `LUK_SHORT_BREAK_EMA` | 50 | LUK 1969-1970 `[1:27:16]` "semi sector losing the 50 EMA" |
| `LUK_SHORT_BREAK_LOOKBACK_SESSIONS` | = `LUK_PERF_1M_SESSIONS` (21) | MINE (HIS CALL #31) |
| `LUK_SHORT_PULLBACK_EMAS` | (9, 21) | LUK 1974-1975 `[1:27:31]` "nine starting to trend down and staying under the 21" |
| `LUK_SHORT_TRIGGER_FRAME` | 5m | LUK 2092-2093 `[1:32:50]` "take the shorts on at this candle or at this five minute candle breakdown" |
| `LUK_SHORT_STOP` | high of day | LUK 2095-2096 `[1:32:55]` "set the stop at at the high of the day" |
| `LUK_SHORT_STOP_CAPPED` | True | Ajay: "yes" — the cap is `LUK_STOP_MAX_PCT` (5.0) by name |
| `LUK_WEEKLY_EMA` | 9 | LUK 220 `[0:08:54]` "above the weekly 9MA" |
| `LUK_PARABOLIC_ADR_MULT` | 10 | LUK 227-229 `[0:09:23]` "maybe like almost 10x the the ADR above the weekly nine" — from ONE gold trade; Ajay: "yes, labelled as one trade" |
| `LUK_PARABOLIC_TRIGGER_FRAME` | 1m | LUK 380-381 `[0:16:25]` "a breakdown from the anchor VWAP and also the previous one minute candle low" — one chart |
| `LUK_PARABOLIC_WINDOW_MIN` | 30 | LUK 415-416 `[0:17:59]` "plenty of anchor VWAP um rejections in the first 30 minutes" — one chart |
| `LUK_FAILED_BREAKOUT_SESSIONS` | = `LUK_PERF_1M_SESSIONS` (21) | MINE (HIS CALL #37) |
| `LUK_SHORT_EXIT_RULE` | first daily close above the 9 EMA | Ajay: "close above the 9" |
| `LUK_SHORT_ETF_TYPES` | {ETF, ETV} | Ajay: "yes" (allow ETFs on the short side); GLD and SLV are `ETV` in the stored type map |
| `LUK_SHORT_ETFS_ASKED` | (SOXS, GLD, SLV) | Ajay: "yes" — the three names of the question |
| `LUK_SHORT_ETFS_HIS` | (SOXX, GDX) | LUK 2118 `[1:33:51]` "I'm using the the SOXX um the anchor" (+ GDX 2:18:56) |
| `LUK_SHORT_ETFS` | the two above, joined | derived — HIS CALL #39 |
| `LUK_SHORT_VEHICLES` | SOXX → SOXS, GDX → DUST | LUK 3092-3093 `[2:18:31]` "dust like the gold miners um 2X inverse ETF" — the inverse ETF he BUYS (SOXS 2:21:05); the pairing is the issuers' fact |
| `LUK_SHORT_SHORTLIST_MAX` | = `LUK_SCREEN_TOP_N` (25) | MINE (HIS CALL #38) |
| `LUK_LEDGER_SIDES` | (long, short) | MINE — two ledgers, never pooled |
| `LUK_LEDGER_SIDE_DEFAULT` | long | MINE (HIS CALL #40) |

`SUBS` gains one entry, `("shorts", "↓", "Shorts")`, after 📦 Inside day (HIS CALL #42). `SETUPS`, `LUK_PUSH_MODE`,
`LUK_INSTRUMENT_TYPES`, `LUK_REREAD_MAX` (72), `LUK_DAILY_MAX_NEW_PER_PASS` (8) and every budget are untouched.

### Registry (`verified_rules.json`) — new and changed entries

New topic `shorts` (after `exits`), every quote at pad 0:

| id | what | quotes (transcript line) | used by / applied |
|---|---|---|---|
| SH1 | he has no short scan | "I don't have a particular" (2989) · "scans for the shorts" (2990) | not applied |
| SH2 | pullback short context | "semi sector losing the 50 EMA" (1970) · "nine starting to trend down and staying" (1974) · "under the 21" (1975) · "pullback shorts levels" (1977) | `LUK_SHORT_BREAK_EMA`, `LUK_SHORT_PULLBACK_EMAS` |
| SH3 | trigger and stop | "or at this five minute candle breakdown" (2093) · "set the stop at at the high of" (2095) | `LUK_SHORT_TRIGGER_FRAME`, `LUK_SHORT_STOP` |
| SH4 | gap preference | "a gap ups for the shorts" (1983) · "shorting a gap up is much is much better" (326) | a chip |
| SH5 | the 21 EMA variant, the failed-breakout variant | "I just shorted it near the 21" (3167) · "declining nine EMA" (2709) | not applied (a chip) |
| SH6 | parabolic size | "above the weekly 9MA" (220) · "maybe like almost 10x the" (227) — from ONE gold trade | `LUK_WEEKLY_EMA`, `LUK_PARABOLIC_ADR_MULT` |
| SH7 | parabolic trigger | "a breakdown from the anchor VWAP and" (380) · "also the previous one minute candle low" (381) · "in the first 30 minutes" (416) — one chart | `LUK_PARABOLIC_TRIGGER_FRAME`, `LUK_PARABOLIC_WINDOW_MIN` |
| SH8 | fake-out / UTAD | "fake out after um a parabolic move" (647) | not applied (his eye) |
| SH9 | covering | "cover more into weakness instead of like" (287) · "only um hold it for like two to three" (294) | not applied — the 🏁 short exit is Ajay's call, not this rule |
| SH10 | the ETFs and his vehicles | "I'm using the the SOXX um the anchor" (2118) · "GLD and SLV, you had a a re-short" (637) · "dust like the gold miners um" (3092) · "2X inverse ETF" (3093) · "GDX, the gold miners ETF" (3099) | `LUK_SHORT_ETFS_HIS`, `LUK_SHORT_VEHICLES` |

Elsewhere: `U9` tiers on the 50 / 150 EMA (2947, 2948, 2952; `LUK_TIER_EMAS`) · `U10` the $-volume split (2938,
2939; `LUK_WATCH_PXVOL_SPLIT_USD`) · `U3` (his 2025 tier words) stays, not applied, "superseded on this tab 2026-12-22
by his call: switch" · `Z1` gains "lowered my risk per trade from um 0.5%" (510) and "last year to 0.3%" (511) and
drops the "3% risk per" quote · `Z5` 2026 sizing (3531, 3047, 1536) · `M4` the 50 EMA on the indices (1136, 1137) ·
`M5` IWM lag and breadth (2810, 2833, 2834; words only) · `R2` → "He sells no product — no paid subscription or service
(his X bio). He trades both directions." · `R1` note gains the narrator's "up over 2,000%" (25, `[0:00:50]`), marked
"the video narrator's figure, not the official standings" (the served +785.8% is unchanged) · `H12` note gains
"Ajay 2026-12-22: yes — display only (the ↓ Shorts sub); evidence L9" · `as_of` → 2026-12-22.

The old wording (that he sold nothing) read his X bio ("NO PAID SUBSCRIPTIONS OR SERVICES") as a statement about trade
direction. It now reads "sells no product" everywhere it was served. `martin-luk.md` is a sha-pinned byte copy with no
such sentence in it and is not edited.

## The two detectors (`shorts.py`, pure)

A short read carries the long read's keys plus `side: "short"`, `hod`, and the facts `gap_pct`, `touch_ema`,
`touch_bar_t`, `vwap`, `ext_w9_adr`, `fb9`, `was_parabolic`, `window_text`, `frame_text`. States are the long ones:
`aplus`, `triggered`, `stopped`, `forming`, `listed`, `none` (a `none` read is never carded).

**The short stop** (both setups): stop = the regular-session high (`LUK_LOD_SESSION` "rth") through the judged bar;
R = stop − trigger; too wide when (stop − trigger) ÷ trigger × 100 > `LUK_STOP_MAX_PCT` (exactly 5.00% is not too
wide). No half-ADR cap, no entry-candle switch, no no-chase test, no minimum risk (HIS CALL #34, #47).

### ↘️ Pullback short (5-minute frame)

1. Daily test, in this order: `lost_50` — 1 ≤ consecutive closes under the daily 50 EMA ≤ 21; `ema9_under_21`;
   `ema9_falling` (the 9 EMA under its value one session earlier). A missing fact → `none` "daily facts not ready"; a
   False → `none` with that criterion as the reason.
2. Rally: the first regular-session 5-minute bar today whose high reaches the prior close's daily 9 EMA (no tolerance).
   None → `none` "no rally into the daily 9 EMA today". The card says 21 when the session high also reached the 21.
3. Breakdown: the first LATER bar whose low is under the previous bar's low (strict). The rally candle is never its own
   breakdown candle: one 5-minute bar that both undercuts and touches has no known order inside it, and his words are a
   push first, then the breakdown candle (1:32:41) [C6].
4. No breakdown yet → `forming`, armed at the low of the latest closed 5-minute bar.
5. Breakdown → trigger = the previous bar's low; then, in this order: no plan (high of day at or under the trigger) →
   `none`; stop too wide → `listed`; breakdown candle closing after open + 60 minutes (`LUK_TRIGGER_WINDOW_END_MIN`) →
   `listed`; trigger at or over the prior close's daily 50 EMA → `listed` [C10, HIS CALL #46]; a later closed 1-minute
   bar trading at or over the stop → `stopped`; the breakdown bar is the latest closed 5-minute bar → `aplus`; else
   `triggered`.

The 50 EMA line exists because a gap that opens above the 9, the 21 AND the 50 EMA satisfies "a rally into the 9" on
its first bar (prior close 100, EMAs 101 / 103 / 104, open 112); without it the first undercut would read A+ above the
level the setup is named for. A listed card is still shown with its reason.

### 🎢 Parabolic short (1-minute frame)

1. `extended`: the multiple (below) ≥ `LUK_PARABOLIC_ADR_MULT` (10). Measured: TRUE on 2 of 13,125 name-days — this
   detector will almost always answer `none` (see "How often the rules are true").
2. `gap_up`: the first regular-session 1-minute open over the prior close; else `none` "no gap up today".
3. Breakdown: the first 1-minute bar from the second of the session with its close under the open-anchored VWAP AND its
   low under the previous bar's low (both strict). The VWAP is the house engine `daytrading.indicators.vwap_session(…,
   "rth")`, restarting at the first regular-session minute — his "anchor VWAP … from the first one minute candle".
4. No breakdown: inside open + 30 minutes (`LUK_PARABOLIC_WINDOW_MIN`) → `forming`; after → `none`.
5. Breakdown → trigger = the previous bar's low; no plan → `none`; too wide → `listed`; outside 30 minutes → `listed`;
   a later closed bar at or over the stop → `stopped`; fresh on this pass (the long side's 1-minute rule) → `aplus`;
   else `triggered`.

### Late facts are never an A+

A read is an A+ only on the pass that sees its breakdown candle as the latest one. Daily facts arrive 8 names a pass, so
a name judged for the first time after its breakdown shows "broke down earlier" or "listed", never A+. The short 🏁
therefore under-counts by construction; the cards' legend and the 🏁 honesty line say so [C9].

## Formulas that are ours (MINE, each a HIS CALL)

| # | formula | HIS CALL |
|---|---|---|
| F11 | "lost the 50 EMA" = within the last 21 sessions | #31 |
| F12 | the trend test = the daily 9 EMA falling and under the 21 | #32 |
| F13 | the rally = today's regular-session high at or over the prior close's daily 9 EMA; the breakdown candle is a later candle than the rally candle | #33 |
| F14 | the short stop = the regular-session high, the 5% cap only, no minimum | #34, #47 |
| F15 | the weekly 9 EMA counts the week in progress; the multiple = % above it ÷ the 20-session ADR | #35 |
| F16 | the parabolic trigger reading and its price | #36 |
| F17 | the failed-breakout and after-parabolic chips | #37 |
| F18 | the short universe, its cap and its order — nearest the daily 9 EMA first | #38 |
| F19 | the ETF list (SOXS, GLD, SLV by his answer; SOXX, GDX Luk's charts), the vehicle and inverse words | #39 |
| F20 | tier ties → Mediocre, under 150 bars → no tier, the $-volume basis (prior close × volume) | #43 |
| F21 | the IWM-lag word | #44 |
| F22 | a pullback breakdown whose trigger sits at or over the daily 50 EMA is listed, never an A+ | #46 |

New daily facts (`daily.FACT_KEYS`, last closed day; None when a window is short): `prev_ema9`, `below50_sessions`,
`weekly_ema9` (`ema_frames.resample_ohlcv(df, "weekly")` then `ema_values(span=9, min_periods=9)`, the week in progress
counted as a bar), `ext_w9_adr` = ((close ÷ weekly_ema9 − 1) × 100) ÷ adr20_pct, rounded 2, `was_parabolic` (the
multiple reached 10 on any of the last 21 closes), `failed_breakout_date` (the latest session inside the last 21 whose
high topped the prior 21 sessions' high and whose close was at or under it). A doc written by the old build lacks these
keys and is re-fetched under the cap, never read with the old tier meaning.

Chips on a short card (words only): gap up and his gap preference (1:27:54) · the multiple with "the 10× mark is from
ONE gold trade (0:09:18)" · failed breakout into the falling 9 EMA (his Oct 5 short, 2:00:58; the breakout test is
ours) · after a parabolic run, the fake-out / UTAD words (0:27:46; his eye, not computed) · the rally EMA and time ·
his vehicle (the inverse ETF he buys instead of shorting the chart, 2:18:31, 2:21:05) · on SOXS: "inverse ETF of
SOXX — he BUYS this to be short SOXX (2:21:05); a short on THIS chart is a bet that SOXX rises · carded by your answer
of 2026-12-22" [C14].

## The short universe, its order and its cost

- Pool = the long shortlist ∪ universe names whose stored tier is Mediocre or Lag ∪ the ETF names (`LUK_SHORT_ETFS`
  whose stored type is in `LUK_SHORT_ETF_TYPES` and that have a snapshot price) ∪ names with a live short read today
  (`aplus` / `forming` / `triggered`, carried so a live card keeps being read until it stops).
- Candidates = pool names with real facts where a daily test is True (carried names always pass). Order: carried names
  first, then parabolic-context names, then the rest by |price − daily 9 EMA| ÷ daily 9 EMA ascending (nearest first),
  then symbol. Cut to 25 (`LUK_SHORT_SHORTLIST_MAX`). Not |change|: 68 names passed the pullback daily test at the
  2026-12-21 close against 25 slots, and a pullback short needs the name AT its 9 EMA, not the day's biggest mover in
  either direction. The order gates nothing; a name the cap cuts is not read this pass, and the cover sentence says how
  many (HIS CALL #38).
- ETF facts: one warm of the five ETF names through the same engine and trust rule, at most 5 fetches once per session
  (doc hits after), outside the 8-per-pass cap of the main warm. Every ETF in the type map (5,752 names) was rejected:
  they would compete for the 8 fetches and starve the long screens.
- Cost: up to 25 short names per pass; names already loaded for the long side are free, each other name costs one
  minute fetch for today plus its prior days from the minute cache the first time. Up to 5 daily fetches once per
  session (the ETFs) and 2 once after the deploy (the index 50 EMA). The pass budget (120 s) and the grade caps are
  shared, long first; when the budget is spent the short step reads fewer names and the pass doc says so. Measured
  headroom: the pass wall was 8.6 s median, 30.7 s max (critic, 2026-12-22, from `luk_passes`).

The cover sentence printed above the cards every pass: "last pass: {read} read of {candidates} names passing a daily
short test ({cut} over the 25-name cap not read) · {parabolic} at or over 10× the weekly 9 EMA · daily facts on file for
{facts} of {universe} names (8 new a pass) — a name is judged only once its facts are in". An empty section never says
"no shorts": it says what was and was not read, or that no pass has run the short step yet.

## Shadow only — how a short can never ring

- Short reads live in `luk_short_reads`, short claims in `luk_short_alerts` — never in `luk_reads` / `luk_alerts`. So
  the long push gate (which claims any `aplus` read it is handed), `_carried`, `_board_names`, the board re-read, the
  🔀 counts, `ema_blink`, the /alerts shadow count and the 🅰️ Past A+ page cannot see a short.
- `short_gate.py` is the whole short "alert" path: it records a shadow row with one upsert and composes no payload. It
  never reads the push mode, never imports `push`, has no sender. Flipping `LUK_PUSH_MODE` cannot make a short ring;
  the package's test with the push mode patched to "live" is the proof.
- A record that did not land is never counted as recorded: the claim answers True (inserted) / False (already there) /
  None (no handle, a raise, an unclear driver answer), and only True counts as `shadow` [C12].
- 🥇 Luk alerts are OFF by his word since 2026-11-25; this build keeps them off. There is no short push kind.
- The 13c short step sits inside the frontend contract slice that bans `AL.`, `notify_` and `send_to_user` — comments
  included — and re-raises `_Superseded` before its own `except Exception` [C11].

## 🏁 The short side — the reflection math

One grader, no parallel short engine. A short at prices p is graded as the long engine at p′ = M − p with M = trigger +
stop, so trigger′ = stop, stop′ = trigger, and each bar's high and low swap. All arithmetic in `Decimal`. The long
`fill`, `walk` and `stop_r` are not edited; `short_ledger.py` is the adapter.

**Worked example.** Trigger 10.00, stop 10.40 (the high of day), so R = 0.40 and M = 20.40.

| | real price | reflected (20.40 − p) |
|---|---|---|
| trigger | 10.00 | 10.40 — the long engine's trigger′ (the real stop) |
| stop | 10.40 | 10.00 — the long engine's stop′ (the real trigger) |
| first bar after the record opens at 9.98, low 9.95 | fill = min(trigger, open) = 9.98 | high′ 10.45 ≥ trigger′ 10.40 → fill′ = max(10.40, open′ 10.42) = 10.42 |
| fill un-reflected | 20.40 − 10.42 = **9.98** | |

**The stopped-short R.** A later bar trades 10.40. Directly: R = (fill − stop) ÷ (stop − trigger) = (9.98 − 10.40) ÷
0.40 = **−1.05**. Through the long helper on the reflection: (stop′ − fill′) ÷ (trigger′ − stop′) = (10.00 − 10.42) ÷
0.40 = −1.05 — the same number. A fill below the trigger loses more than one R, exactly as on the long side. On the
🏁 this row prints its R beside "R = 4.0% of price" (0.40 ÷ 10.00), and its −1.05 enters the closed-row mean [C2]: the long
`stop_r` alone answers None on a short plan (trigger under stop), so without the routing in `cells()` every stopped
short would have printed "R not known" and fallen out of the mean — the short mean would have been the survivors only.

**The stored walk is reflected on the way IN as well as out [C3].** `grade_step` hands the STORED walk (real prices)
back as `prior` on the next pass, and the long `walk` passes `last_close` / `exit_px` through untouched on a day with no
daily numbers or an exited prior. So the adapter reflects `prior` before the long `walk` and reflects the result back
after it; a prior that already holds an exit is returned as a plain copy with no arithmetic. Reflected out only (Rev 1),
a day-2 stop reached through `prior` would have served `last_close` 10.68 (= 20.40 − the real 9.72) and an exited prior
would have come back with `exit_px` 10.00 instead of the real 10.40. Only `exit_px`, `last_close` and `fill_px` are
un-reflected; `r`, `r_now`, `best_r`, the flags, the times and `sessions` are never touched.

What the reflection yields, by the long engine's own lines: a stop when a bar's high reaches the stop; the 3R / 5R
flags when a low reaches fill − mR after the fill minute; the exit on the first daily close ABOVE the 9 EMA
(`LUK_SHORT_EXIT_RULE`, his answer "close above the 9"); R positive when price fell. Reflected prices can be negative
when price has more than doubled — the long engine only compares them.

**Tiny R.** The stop is the high of day and the trigger the prior candle's low, so one R can be 0.2–0.5% of price: a 1%
move prints about +3R and a gap can print far under −1R. Every short row prints its R as a % of price; there is no
minimum risk (HIS CALL #47).

**Not graded: his own cover.** Luk covers into weakness and holds two to three days (0:12:15). That habit is stated on
the 🏁, not graded; the graded exit is Ajay's call of 2026-12-22.

**No tape on the short side [C4].** The 📈 tape's words and marks are long ("fill + mR" above the fill). The short side
serves `views: None`, so the shared table draws no Tape column, no 📈 toggle and no tape request; `tape.py` keeps
refusing a short id (HIS CALL #48).

## Two sides, never pooled

The 🏁 serves two sides one tap apart — **↑ Long** (it opens here; today's numbers unchanged byte for byte) and **↓
Short** — each with its own rows, words, counts, mean and entry-week count. There is no "All" view and an unknown side
(including `all`) serves Long. Why: one mean and one entry-week count over two ledgers whose R sizes differ would hide
the short side's tiny R inside the long numbers, and a mixed table cannot drop the Tape cell per row without editing a
🚩 file — the same reason live and shadow are two dedupe ledgers (the tab's HIS CALL #18). Each side's chip prints its
row count; a fault reading one side never faults the other (HIS CALL #40).

Graded docs of both sides live in `luk_ledger` under the row id; a short setup's name keeps every short id apart from
every long one. `aplus_rows.py` (🅰️ Past A+ on the Gajjala surface), `tape.py`, `card_trades` and `mark_dups` read the
long rows only.

## Tiers — before and after (his call: "switch")

| | before (2025, his guest post) | after (his 2026 words, 2:12:03) |
|---|---|---|
| Lead | 9 EMA > 21 EMA > 50 EMA | close above the 50 and the 150 EMA |
| Mediocre | in between | between the 50 and the 150 EMA (a tie with either is Mediocre) |
| Lag | 9 EMA < 21 EMA < 50 EMA | close below the 50 and the 150 EMA |
| no tier | an EMA missing | under 150 daily bars, or any input missing |

Measured over the 659 names with daily facts stored for 2026-12-22 (both columns, the lost tiers and the 6 Lead are
printed by `backend/scripts/luk_short_frequency.py`, block 4, run 2026-12-22 23:25 ET against the worktree's
`tiers.tier_of` and constants; output below):

| tier | on file (old rule) | new rule |
|---|---|---|
| Lead | 55 | 49 |
| Mediocre | 111 | 72 |
| Lag | 463 | 465 |
| no tier | 30 | 73 |

43 names lose their tier because they have under 150 daily bars (recent listings); 6 of them are Lead today. Those
cards and screen rows lose their tier chip (HIS CALL #43). The old 9 / 21 / 50 words stay on the 📓 Playbook as his 2025
definition (`U3`, not applied). New chip on long and short cards: "$ volume over $500M — his first list" / "$ volume
$100M–$500M — his second list" (prior close × volume; never a gate).

## Market words (🧭 strip)

Today's QQQ / IWM rows first, unchanged; then, when computable:

- `QQQ·50` — under: "QQQ is under its 50 EMA — he calls that level resistance and expects chop (0:44:16, 0:50:26)";
  over: "QQQ is above its 50 EMA".
- `IWM·QQQ` — only when IWM closed under its 50 EMA while QQQ holds above its own: "he reads IWM lagging as a warning
  for longs (2:05:33)" (HIS CALL #44).
- `tiers` — "On his three screens now: Lead · Mediocre · Lag · n not read yet — he watches names slip from Lead toward
  Lag (2:06:52)".

Words only. Nothing reads these rows to gate, sort or ring. The index 50 EMA comes from the same once-per-session own
fetch (one re-fetch after the deploy: 2 fetches, once).

## Daily facts — the warm order and the two no-frame kinds (his yes)

**What was wrong** (the planner's read-only probe of `luk_passes` / `luk_daily`, session 2026-12-22, 101 passes; no
repo script — after the deploy the pass doc's `screens.daily` carries the counts and names every pass): at 09:31 ET 6
of 40 shortlisted names had facts; at 11:11 ET 12 of 40; 26 of 40 only from 13:21 ET; 14 of 40 still had none at the
last pass. The warm walked names by |change| only and ran before the screens, so the 8 fetches a pass went to the
day's biggest movers, not to the names on the screens. A pending row is kept on its screen, so shortlisted names sat
there with no facts.

**The fix.** The pass first reads the screens from STORED facts only (the same `warm` engine with no fetch and no
write), takes the names that would be shortlisted plus the screen names the cap cut, and puts them at the front of the
real warm's order; every other name follows by |change| as before. The cap (8 a pass), the 60 s budget and the trust
rule are unchanged.

**The two no-frame kinds [C1].** The warm's `fetched / computed / no_frame` read 8 / 6 / 2 on 63 passes, 8 / 7 / 1 on
11 and 8 / 8 / 0 on 27 on 2026-12-22; on 2026-12-21 (145 passes) `no_frame` read 0 on 65 passes, 1 on 48, 2 on 29, 3
on 3, and 0 for the first 37 — not a fixed pair of names. The house loader answers None on ANY failed fetch, so "no
frame" mixed a provider fault with a missing bar. They are now told apart:

- (a) **the fetch failed** (it raised, returned None, or returned no row before the session) → nothing is stored and
  the next pass fetches the name again, at the front — the retry, exactly as today. A provider blip never costs a name
  its facts for the session.
- (b) **the provider answered, the last market day's bar is missing** (a halt, a suspension, a listing gap) → one
  `no_prev_bar` marker is stored with the frame's last bar date; later passes of the session skip the name without a
  fetch (`no_frame_kept`), and it fails the daily criteria as it does today. If the provider publishes the bar late for
  one name, that name is skipped until the next session (HIS CALL #45).

The pass doc's `screens.daily` gains `fetch_failed`, `no_prev_bar`, `no_frame_kept` and `no_frame_syms`
(`"SYM:failed"` / `"SYM:no_prev_bar"`), so the first session after the deploy says which names and which kind burn the
slots. k names that fail every pass still cost k of the 8 fetches every pass; a rule that demotes repeat failers is not
built (HIS CALL #45).

## How often the rules are true — counts, not a study

These are operational counts of how often a daily rule is TRUE. No outcome is computed, so there is no CI and no
placebo; nothing is ranked, and nothing here says a short pays.

Script: `backend/scripts/luk_short_frequency.py` (read only: the Mongo price cache through
`prices.bulk_cached_frames`, one find and never a fetch, and the session's `luk_daily` docs through a find; no provider
call, no write). Every number of a rule is read from `chart_maps.luk.constants` by name.

2026-12-22 fix: with no Mongo handle (seen on the host venv, Python 3.9) the script crashed on `None.find`. It now
prints the one line `no Mongo handle — nothing counted`, counts nothing and exits 1. Run it inside the api container.

Re-run (after the close; the api container must run a build that holds the script and package A's constants):

```bash
docker exec -i -w /app -e PYTHONPATH=/app cheetah-market-app-api-1 python scripts/luk_short_frequency.py --session 2026-12-22
```

Before the deploy the container runs `origin/main`, which has neither package A's constants nor the new
`tiers.tier_of`, so piping the worktree's script into it does not work. This run used the worktree's own code on the
host (`backend/.venv`, `PYTHONPATH` = the worktree's `backend/`) against the compose Mongo at 127.0.0.1:27017, read
only. The host venv is Python 3.9 and `portfolio/__init__.py` imports FastAPI routes written for 3.10, so the run
loaded `portfolio.store` (the Mongo handle) without the package `__init__`; nothing else differs from the CLI above.

Output, run **2026-12-22 23:25 ET**, session 2026-12-22 (closed daily bars before it), every number read from
`chart_maps.luk.constants` by name (packages A and B landed). The main session re-runs the CLI above after the deploy
and records the result in the verification record:

```
== 🥇 Luk ↓ shorts — counts only, session 2026-12-22 (closed daily bars before it); nothing here says a short pays
== 1. ETF charts: sessions at or over 10x the ADR above the weekly 9 EMA (last 400 closed sessions)
SOXS: rows 500 · judged 401 · at or over 0 [] · max ('2026-11-05', 4.89) · last ('2026-12-21', -1.88)
GLD: rows 500 · judged 401 · at or over 2 [('2025-10-16', 11.22), ('2026-01-28', 10.68)] · max ('2025-10-16', 11.22) · last ('2026-12-21', -2.41)
SLV: rows 500 · judged 401 · at or over 0 [] · max ('2025-12-26', 9.79) · last ('2026-12-21', -3.27)
SOXX: rows 500 · judged 401 · at or over 0 [] · max ('2026-05-08', 8.94) · last ('2026-12-21', 0.23)
GDX: rows 500 · judged 401 · at or over 0 [] · max ('2025-09-12', 6.9) · last ('2026-12-21', -1.2)
DUST: rows 500 · judged 401 · at or over 0 [] · max ('2026-11-20', 4.69) · last ('2026-12-21', 0.12)
QQQ: rows 500 · judged 401 · at or over 0 [] · max ('2026-05-08', 7.95) · last ('2026-12-21', 0.57)
IWM: rows 500 · judged 401 · at or over 0 [] · max ('2026-05-06', 4.57) · last ('2026-12-21', -0.69)
== 2. Names with daily facts stored for 2026-12-22: 659 · with a cached frame 659 · judged (≥ 60 closed bars) 625
name-days over the last 21 closes 13125 · at or over 10x 2 · at the last close 0 · names at it on any of those days 1
== 3. Pullback daily test (lost the daily 50 EMA within 21 sessions, the 9 EMA falling and under the 21): TRUE for 68 of 625 names at the last close
== 4. Tiers over the 659 stored names — on file: {'lag': 463, None: 30, 'mediocre': 111, 'lead': 55}
by tiers.tier_of on the close vs the 50 / 150 EMA (close_vs_50_150): {'lag': 465, None: 73, 'mediocre': 72, 'lead': 49} · lose a tier 43 (Lead on file 6)
```

Read in plain words (same run, same date):

- **Parabolic size.** GLD reached 10× on 2 of 401 sessions — 2025-10-16 (11.22×) and 2026-01-28 (10.68×). His January
  gold short passes on our formula by 0.68 (his own numbers, 17% over the weekly 9 EMA on a 1.5% ADR, make about 11×).
  SLV never (max 9.79× on 2025-12-26); SOXX, QQQ, GDX, SOXS, DUST and IWM never. Over 625 names × the last 21 closes:
  2 of 13,125 name-days, 0 at the last close, 1 name in 21 sessions. **The parabolic lane will be empty on almost every
  day**, and his silver short and his GLD / SLV re-short would not have carded (HIS CALL #35).
- **Pullback daily test.** TRUE for 68 of 625 names at the 2026-12-21 close, against 25 names read per pass. 14 of the
  68 rallied into their 9 EMA on 2026-12-22 (the critic's count of 2026-12-22, from the minute cache; not in the
  script). Daily facts were on file for 659 of about 5,505 universe names by the close (critic, 2026-12-22), so most
  names are never judged on a given day (HIS CALL #38).
- **Tiers.** See the table above.

## UNMEASURED — the prior nulls

Nothing in `docs/` or `eod-audits/research/` measures a Luk short, a parabolic short, a 50/150 tier or an
anchored-VWAP rejection (grep 2026-12-22). Every neighbour measured so far is null:

- Luk's own long entry on our board: −0.15% per trade, n 271 (2026-12-13 review).
- External backtests of his literal morning trigger: −2.2% CAGR, 13% winners (`luk_tab_2026_11_01.md` §External).
- POC / VWAP-style textbook entries: all 8 null. ICT / mean-reversion on runners: all 24 null. Alternative entries vs
  Gajjala: none shown.

So the short section is display only, recorded in shadow, labelled UNMEASURED on every surface. The 🏁 short rows are an
accounting of shadow records, not a backtest and not a result. Any study of this is his call.

## His calls (built with the default shown; none decided for him)

Settled by his words of 2026-12-22: shorts on, display only (SYNTHESIS #12 / registry H12) · tiers switched · short
stop = high of day with the 5% cap · parabolic = 10× from one trade, labelled so · 🏁 short exit = first daily close
above the 9 EMA · ETFs allowed on the short side · `LUK_RISK_2026_PCT` = 0.3% in his own words (the tab's old #22 risk
caption, closed).

These continue the numbering the constants and the 📓 Playbook cite (#31–#48 of this build). The tab doc's own list
already uses 31 and 32 for the 2026-11-11 and 2026-11-12 pointers; those keep their place there.

**Tell him first — measured, and it changes what his "yes" buys:**

- **#35** The parabolic size — % above the weekly 9 EMA (week in progress included) ÷ our 20-session ADR, at or over
  10. His January gold short passes (GLD 10.68× on 2026-01-28; also 11.22× on 2025-10-16). Nothing else does: GLD 2 of
  401 sessions, SLV never (max 9.79×), no other ETF on the list ever, 2 of 13,125 name-days across 625 names. Keep 10
  as he said (a card that is empty on almost every day, labelled as one trade), give another number, or hold the
  parabolic card until a second trade anchors it? We never tune the constant.

Open:

- **#31** "Lost the 50 EMA" window — built: within the last 21 sessions (`LUK_PERF_1M_SESSIONS` by name). He names no
  number.
- **#32** The trend test — built on the daily 9 EMA falling and under the 21 (1:27:31). The REPORT said "21 falling"; no
  caption says it. Add the 21's slope as well?
- **#33** "Rally into the 9 EMA" — today's regular-session high at or over the prior close's daily 9 EMA, exact; the
  breakdown candle is a LATER 5-minute candle; it must close inside the first 60 minutes (his long window; his example
  was a push in the first 15).
- **#34** The short stop carries the 5% cap only — no half-ADR cap, no entry-candle switch, no 3% no-chase.
- **#36** The parabolic trigger — a 1-minute close under the open-anchored VWAP that also trades under the previous
  candle's low, inside 30 minutes, trigger = that previous low. One chart.
- **#37** The two context chips — "failed breakout" (a high over the prior 21 sessions' high that closed back under it,
  within 21 sessions) and "after a parabolic run" (10× within 21 sessions). Ours; chips only.
- **#38** The short universe — the long shortlist + Mediocre / Lag names with facts + the ETF list; at most 25 read per
  pass, nearest the daily 9 EMA first. 68 names pass the daily test against 25 slots; facts exist for 659 of about
  5,505 names by the close. A bigger cap (it costs minute fetches) or another order?
- **#39** ETFs — types ETF and ETV allowed. Carded: SOXS, GLD, SLV (his answer) + SOXX, GDX (Luk's charts). SOXS is the
  inverse ETF Luk BUYS, so a short card on SOXS is a bet that semis rise — the card says so; keep it carded? DUST is
  named on the GDX card only. The captions write SOXS / SOXX / SOXL for the same charts: add SOXL? QQQ / IWM / others?
  Every liquid ETF (they would share the 8-per-pass daily fetches)?
- **#40** The 🏁 has two sides — Long (it opens here) and Short — never pooled. An "All" view (two count lines, never
  one mean)? Open on Short instead?
- **#41** The 🏁 short exit is his call (close above the 9); Luk's own cover-into-weakness habit is stated, not graded.
  Add a 3-session flag?
- **#42** The chip "↓ Shorts", fourth, after 📦 Inside day; section title "🥇 Luk ↓ shorts".
- **#43** Tiers — a close exactly on an EMA is Mediocre; under 150 daily bars no tier; the old 9 / 21 / 50 words stay on
  the Playbook as his 2025 definition; the $-volume chip uses the prior close × volume. 43 names lose their tier (6 of
  them Lead today). Keep "no tier under 150 bars", or tier those names on the 50 EMA alone?
- **#44** The IWM word shows when IWM is under its 50 EMA while QQQ is over its own (ours); the tier counts cover the
  names on his three screens.
- **#45** A name whose daily fetch RETURNS bars but none for the last market day is fetched once per session; a fetch
  that FAILS is retried by the next pass. If the same names fail all day, demote them behind the names not tried yet?
- **#46** A pullback short whose trigger sits at or over the daily 50 EMA is LISTED, not an A+. Built as the cautious
  default; the listed card still shows. Keep, or let it be an A+?
- **#47** One R on a short = the distance to the high of day: capped at 5%, no minimum, so it can be a fraction of 1%.
  Each row prints R as a % of price. Add a minimum risk? (🚩's 🏁 has a thin-R rule; 🥇's has none — the tab's #7.)
- **#48** Short rows have no 📈 tape on the 🏁. Build a short tape?

Not built, his word needed: any short alert (there is no short push kind; Luk alerts are off since 2026-11-25) · an
"All" 🏁 view · a retry rule for names whose fetch fails all day · the mean-reversion long (REPORT WP-7) · the long-side
chips of REPORT WP-4 · the "A+" label on triggered and stopped long cards (`tab.py:616`, his call since 2026-12-13) · a
study of any of this.

## Verification record

Planned in the spec (§5); filled by the main session as each line runs.

0. The re-runnable count — `backend/scripts/luk_short_frequency.py --session 2026-12-22`, the worktree's code with
   packages A and B landed, run **2026-12-22 23:25 ET** (output pasted above). **Done.** ETF block: GLD 2 of 401 at or
   over 10× (2025-10-16 11.22×, 2026-01-28 10.68×), every other chart 0. Names: 2 of 13,125 name-days, 0 at the last
   close, 1 name. Pullback daily test TRUE for 68 of 625. Tiers by the new rule: Lead 49 · Mediocre 72 · Lag 465 · no
   tier 73; 43 lose a tier, 6 of them Lead on file. The CLI inside the api container is still owed after the deploy.
1. Suites (2026-12-23 ~00:10 ET, main session): frontend vitest 14,848 passed / 16 skipped, tsc clean, 279 contracts
   pass; backend full suite in 4 shards (results in the commit message). The rules panel stays at 8 picks: the "A+ ="
   and "Listed, never A+" lines are now one line (same words, same constants). **Done.**
2. Positive controls (verifier run, scratchpad `luk_shorts/ms/controls.json`): GLD 10.68× / 11.22× equal on the script
   and the built `ext_w9_adr` (pinned by `test_luk_main_session_2026_12_22.py`). **SNDK 2026-10-05 → `none`: the
   pullback short would NOT have carded his own first short.** Facts as of 10-02: 0 closes under the 50 EMA (215.00 vs
   203.50), 9 EMA 217.64 over the 21 EMA 212.27, tier Lead. The transcript agrees (fixture 2:00:36–2:01:03: it "stays
   above all the EMAs"; he shorted the rally into the declining 9 EMA after a failed breakout). The
   `failed_breakout_date` fact (2026-09-21) is computed but feeds only a chip. A failed-breakout short is a new rule:
   his call, nothing tuned. Tier re-count from the new built fact: Lead 47 / Mediocre 73 / Lag 467 / none 72, against
   49 / 72 / 465 / 73 from the script on stored facts. Same 659 names, different frames, not reconciled.
3. Dry pass for 2026-12-22: ran (verifier). The first pass after a deploy refuses every stored old-shape daily-facts
   doc and rebuilds it. The long block could not be compared with the stored 15:51 pass (982 names in tonight's snapshot
   against 5,488), so "the long block equals the stored pass" is **not shown**.
4. Long grading: the fixture golden differs only by the added keys (diffed by key path). The live-route diff was
   **not run**.
5. Short grading on a dry store: covered by `test_luk_short_ledger_2026_12_22.py` (a 300-seed walk against a plain
   short walk). **Done in tests.**
6. On his surface after the deploy (`api cron frontend`). **Pending.**
