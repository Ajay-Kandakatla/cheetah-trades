# 🚩 Gajjala's tab — the method, the endpoint, the 📓 Playbook and the ℹ️ panel (WP5a, 2026-10-13)

Ajay 2026-10-13: *"Name the Tab Gajjala's he has multiple strategies..around this. He is volume and price action based
traded with short squeeze. He also has premarket and post market analysis."* and *"Implement his full stategy do not assume
anything."*

**UNMEASURED.** Nothing on this tab is a measured edge. His own 2023 numbers give −0.11% per trade for the full year and
+0.76% for the second half (computed from HIS TraderSync figures, `verified_rules.json`); on 2024-10-11 he wrote that he no
longer sees his setups for long stretches and their probability "drastically reduced". Nothing here trades, enters a lane or
sizes a position. Not SEPA: no other method's gate, import or citation (source guard).

Binding order used: DECISIONS "ROUND A/B/C ANSWERS" > FIRST_HAND (his words) > BUILD_SPEC §3/§4 > STRATEGY_SPEC deltas.

## Sources
| Key | What | Used for |
|---|---|---|
| S8 | IBD Northern Virginia webinar, `CI7mNvEQyms` (FIRST_HAND Part 1) | his words, timestamps |
| S9 | TraderLion podcast, `10pHBNVi4Jc` (FIRST_HAND Part 2; 1:54:46–2:02:40 is HERE, not S8) | his words, timestamps |
| S11 | his X posts | 0.25% start risk, red closes, "mostly pass", $0.10 floor (since 2026-12-10: $0.50 — docs/gajjala/scan_floor_50c_2026_12_10.md), decay |
| S1 | the substack link Ajay gave — a THIRD-PARTY write-up | nothing is taken from it; its claims that his own words contradict are listed |
| S1–S18 | the verified set (`backend/chart_maps/gajjala/verified_rules.json`, WP7) | the 📓 sources table + "Contradicted / not used" |

The FIRST_HAND notes are committed as `backend/tests/fixtures/gajjala/first_hand_2026_10_13.md` (byte copy) so the tests
can prove every served quote is his.

## The five setups (5-minute bars; the Fade 15-minute first) and his common rule
"good demand, very shallow pullback with low volume … if it takes the previous highs — enter; stop loss would be the low of
the base" (S8 34:45). Entry = the break of the prior bar's high; stop = that bar's / the base's low.

| Sub | His words | Numbers (all in `constants.py`) |
|---|---|---|
| 🚩 Bull Flag | S8 21:45–24:37, S9 1:59:24 | leg ≥ `BF_LEG_MIN_BARS` (his 2); pullback `K4_BF_PULL_MIN`–`K4_BF_PULL_MAX`; up to `K4_BF_LONG_FLAG_MAX` = "long flag" (K4a, never A+). WIDENED 2026-10-18 (DECISIONS13 D1): pullback 1–5 = A+, > 5 invalid; `K4_BF_LONG_FLAG_MAX` None = the "long flag" band is empty |
| 💋 EMA Kiss & Fly | S8 31:33–32:41, S9 1:55:28 | `K5_*`; every pullback close ≥ 9 EMA (K5a); ≤ `K4_KF_PULL_MAX`; no kiss = "near-kiss" (never A+) |
| ➖ Horizontal Fade | S8 32:49–33:50, 1:20:08, S9 1:56:08 (1:57:33 is HIS Fade line, not a VCP rule) | `K6_*`, base `K4_HF_BASE_MIN`–`MAX`, trigger = the base high (round C) |
| 🌀 Intraday VCP | S8 33:50–34:37 | `K7_*`, ≥ `K4_VCP_MIN_CYCLES`; one miss of two = "B — imperfect" (round C, never pushed) |
| 🎾 Reversal Squeeze | S8 35:02–35:56, 36:12; S9 2:00:32–2:02:40 | `K8_*`, H1 2/8, H2 distinct, H4 ≥1 bar; float ≤ `K8_MAX_FLOAT` |
| ☀️ Premarket | S8 13:21–14:34, 1:21:56, 1:23:30 | K9 — WP2 `context.premarket_list` |
| 🌙 Post-market | S8 1:26:48, 59:24, S9 1:16:13 | K10 — WP2 `context.postmarket_confirm` (rows stored by the pass) |
| 📓 Playbook | everything above + management, risk, avoids | text only |

H1–H5 are answered (DECISIONS round C) and written in `constants.py`; any constant set back to None prints "waiting for your
number (Hn)" on the ℹ️ panel, the knob table and the board's `awaiting[]` — never "None".

## States (served label; every one says UNMEASURED)
`aplus` "A+ — every rule met, entry bar closed" · `triggered` "triggered n bars ago" · `forming` (ready: "the next bar over
X") · `partial` ("partial — missed: …", or "broke — not A+ · missed: …" / "· not judgeable: 9 EMA warming up", HIS CALL 21) ·
`stopped` · `invalid` / `none` = counted, never tiled. Variant / grade pills: "long flag", "near-kiss", "B — imperfect".
WIDENED 2026-10-18 (DECISIONS13 D1): the "long flag" pill no longer occurs under the shipped setting (band empty while
`K4_BF_LONG_FLAG_MAX` is None; 4–5 bar flags read A+); the pill word stays for a configured band and older payloads.

### ℹ️ The served legend — `counts_legend` (2026-10-18, DECISIONS15 D1)

Ajay 2026-10-18, verbatim: "Ok Forming is still Criteria not met.. Potential is all the gajjalas criteria met. may be add
an info tag for them explicitly.. To tell me what athey are". Both readings are the other way round: "forming" = no rule
has failed yet ("criteria not met" is **partial**), and "potential" = forming + the quiet base begun + the plain setup
("all criteria met" is **A+**). Every board payload now serves `counts_legend: [{key, word, text}]` from
`tab.count_legend()` (keys `LEGEND_KEYS` = the seven `COUNT_STATES` + `awaiting_answer`, `listed`, `potential`, `track`,
in that order), and `subs[].title` = the potential row's text on the 🧠 sub (None on the other nine). The FE prints these
words as hover titles and ONE folded ⓘ under the counts line — it types no definition. Words only: `COUNT_STATES` and the
served `counts` are unchanged; no methodology change.

| word | means — verbatim (generated from tab.count_legend(); keep in sync) |
|---|---|
| A+ | every rule of the setup met and the bar that traded through the trigger closed on the name's latest closed bar at the pass; it rings only when that bar is fresh and inside the A+ window, once per name and setup a day |
| forming | no rule has failed yet and the break has not printed — “ready” means the next bar over the trigger would be the entry |
| partial | a rule failed — the card says which (“missed: …”); a break that was not A+ reads here too |
| triggered | every rule met and the break printed earlier — the entry has passed; the stop has not printed |
| stopped | the break printed and then the stop printed |
| invalid | the structure died — the entry bar traded under the stop first, too many pullback bars, the base broke, or the trigger would equal the stop (a reference bar with no range — no risk) |
| none | no structure of this setup on the bars, or a judged read blanked by the 🎾 float rule or an unknown float, or a detector error |
| awaiting your number | held by a rule whose number you have not given |
| listed | the names his scanner listed for the session — every count above is read on these |
| 🧠 Potential | 🧠 Potential = a setup read still forming — the setup's own rules decide forming vs partial — with its quiet sideways part begun (“building”) or complete (“trigger armed”), and the reclaim of the highs not yet printed. The base must hold at least one sideways bar — a run up alone is not a potential (Cheetah default, not his). Counted per symbol, not per setup. |
| 📈 Track | every symbol-and-setup that was a potential at any point that session, with what became of it since — a record, not a list to act on |

Under the shipped settings. The 🧠 Potential row's middle sentence is `potential.defaults_clauses()[0]`'s base clause and follows `POTENTIAL_NEEDS_BASE`;
the test `test_the_tab_doc_carries_every_served_legend_text_verbatim` fails when this table drifts from the served words.

Tests: `backend/tests/test_gajjala_counts_legend_2026_10_18.py` (NEGATIVE: forming never "criteria not met", potential
never "every rule met", the nine other subs' title None, the `counts` keys unchanged). The three Gajjala goldens were
regenerated by their recipes (two keys added, nothing else moved). 2026-10-18 critic fix (words only): the A+ text no
longer says every A+ rings (the push gate refuses a late or repeated A+), the none text names the held reads (a 🎾
read over the float rule reads none), and the potential text carries the base clause; goldens regenerated again.

## Endpoint — `GET /chart-maps/gajjala?sub=&tf=&focus=&sort=&limit=`
`chart_maps/api.py` → `chart_maps/gajjala/tab.py:build()`. **Reads Mongo only** (never scans, never fetches a bar); the route
adds ONE live fan-out for the shown tiles' now-line (`board._live_snapshot` + `attach_live_now`, the Support pattern) and
`_scrub`s NaN. Every argument is coerced (a direct call receives `Query` objects).

- **Session**: today ET from `PASS_OPEN_ET` on a market day; before it or on a closed day, the last market day ("last
  session YYYY-MM-DD", `refresh_sec` 0). In window (`PASS_OPEN_ET`–`PASS_CLOSE_ET`) `refresh_sec` = `PASS_CADENCE_SEC`.
  Tape = `scanner.pass_tape_session` (the pass's own clock). `first15` = 09:30 ≤ now < 09:30 + `NO_TRADE_AFTER_OPEN_MIN`.
- **Pass**: the session's newest `gajjala_passes` doc. `warming` = in window, none this session; `stale` = in window and
  older than `STALE_AFTER_SEC` (900 s, the /alerts rule).
- **Sub resolution** (push deep links): an explicit known sub wins; unknown → `bull_flag`; empty sub + `focus` → today's
  newest `gajjala_alerts` claim for that name in state `pushed` or `shadow` (ids `GG:` / `SHADOW:GG:{date}|SYM|setup`) →
  else the setup whose read ranks best → else ☀️ / 🌙 when listed there → else the default. Served as `sub_resolved_from`.
- **Sub strip** (2026-11-13): eleven subs on 🚩 GG5 — 📋 All strategies FIRST (`GC.TABLE_SUB`, one ranked `table`
  over every setup sub's cards; docs/gajjala/all_strategies_table_2026_11_13.md), then the five setups, ☀️, 🌙, 📓, 🧠, 🏁
  LAST. The default stays `bull_flag`; the 1-minute page and 🧪 Audited never list 📋 and resolve `sub=all_strategies` to
  the default.
- **Order** (setup subs): aplus 0 · triggered 1 · forming-ready 2 · forming 3 · partial 4 · stopped 5; A+/triggered/stopped
  newest entry bar first; ready forming by (trigger − last)/last; forming by bars to go; partial by fewest misses then biggest
  change; ties by symbol. ☀️ by volume (his ToS sort) or `sort=change`, the carry after today's names; 🌙 by after-hours gain.
- **Chips** (strings only): float / shares out (+ suspect), 🔄 rotation, ⏸ halts, 🧱 $1/$5/$10 within `PSY_NEAR_PCT`
  (Cheetah default), red closes > `RED_CLOSES_WAIT` (R2-5, chip only), "stopped earlier today (entered HH:MM, stopped)" (R2-6), "flag #k today",
  "type unknown", outside-RTH limit-orders line, 🎾 squeeze history (🎾 only). WP2's engines are reused
  (`context.psych_chips`, `red_closes_chip`, `rotation`, `premarket_list`, `unchecked_text`).
- **🌙 recap** (R2-7 yes): today's reads in aplus / triggered / stopped — states only, no win/loss maths.
- **Push block**: `GAJJALA_PUSH_MODE` "shadow" → "A+ pushes are in SHADOW — … no A+ reaches your phone until the
  `STUDY_SESSIONS`-session study reads and you flip it to live."

### What the pass must store for this board (WP4 interface)
| Where | Field | Read by |
|---|---|---|
| `gajjala_reads` | `setups{setup: Read}`, `tile{bars5,bars15,curves5,curves15,vol_avg5,vol_avg15}`, `ctx{float, rotation, halts, psych, float_suspect, squeeze_history}` | tiles + chips |
| `gajjala_reads` | `stopped_today{setup: entry_bar_t}` (kept across passes) | "stopped earlier today" chip |
| `gajjala_passes` | `strip`, `status`, `premarket.pm_levels{SYM: lv}` | strip; ☀️ 1-minute premarket volume |
| `gajjala_passes` | `postmarket{rows: postmarket_confirm rows, unchecked_n}` | 🌙 list + unchecked line |
Missing fields degrade to "nothing printed", never an error (☀️ falls back to the scanner's own premarket number).

## 📓 Playbook (`chart_maps/gajjala/playbook.py`)
Sections: Who he is · The scanner · Chart · Routine · What every setup shares · the five setups · Entry · Risk (his
discretion — NOT computed; 0.25% = his OWN starting risk; the S8 1:47:23 "5% to 10%" basis is ambiguous) · His stats (quoted)
· **Not built** (R2-14 + R2-8 journal: text only, each would need Ajay's numbers) — plus `management`, `avoids`,
`contradicted` (the verified set's contradicted rules + F4VS's "require a catalyst"), `knobs` (built FROM constants with
"Ajay 2026-10-13" / "Cheetah default"), `sources`. Every item is `{text, ts, source ∈ S8|S9, verbatim}`; GG's b-word quotes
are served as "[reverses]" / "[reversal]" / "[reversing]". The one other trader's name served is his own S8 9:45
self-description, verbatim.

## ℹ️ panel — `rules_info.SECTION_KEYS` "gajjala" (right before "fallen")
Picks: scanner + listing (Cheetah default) + strip; K1–K3; one line per setup; ☀️/🌙. Stops: entry/stop + ⏳ first 15
minutes; 🧱 psych (Cheetah default band); chips-never-rules. Alerts: the SHADOW line. Built from `constants.py` and the
`daytrading.data` session clock — the section source carries no numeric literal (AST test).

### 2026-10-13 — five served-payload fixes (WP5a minors)
- **Frame per card.** With no `tf` in the URL each card draws the frame its own read was taken on (`read.frame`, else the
  sub default) — a ➖ Fade that fell back to a 5-minute read now serves 5-minute bars, not the 15-minute ones. Each tile
  carries the frame it served as `tile.tf`; the payload's `tf` stays the sub default (15m on ➖, else 5m). On an explicit
  `tf` (the toggle), and on the empty-frame fallback, an A+ marker whose stamp is not one of the served bars is dropped —
  the read, its BUY/STOP lines and `entry_bar_t` are still served.
- **Quiet line** built from `SA_QUIET_BEST_PCT` ("best runner under 40%"), his S8 44:37 words kept as a quoted aside; the
  09:30 open is `daytrading.data.ET_RTH_OPEN`, imported, never retyped.
- **Knob table = ℹ️ panel**: K10 renders "top 30% of the day's range" (`K10_CLOSE_TOP_FRAC` × 100, "%g%%") and the scanner
  floor "$0.10" (since 2026-12-10: $0.50 — docs/gajjala/scan_floor_50c_2026_12_10.md) ("%.2f"), exactly as `rules_info` prints them; a test holds the two surfaces together.
- **Counts**: a read held by an unanswered placeholder (or carrying an "awaiting" reason) counts in `awaiting_answer`,
  never also in `none`.
- **Badge**: from the last pass (`PASS_CLOSE_ET`) to midnight on a session day the label is "today" and the badge "closed"
  (not "closed · last session"). The R2-6 chip reads "stopped earlier today on this setup (entered HH:MM, stopped)" —
  `stopped_today` holds the ENTRY bar's stamp, not the stop's.

## Tests
`backend/tests/test_gajjala_tab.py` · `test_gajjala_playbook.py` · `test_rules_info_gajjala.py` ·
`test_gajjala_source_guard.py` (no other method's import / served name except his verbatim line; no b-word anywhere in
`chart_maps/gajjala/*.py`).

## HIS CALLs still open
None introduced here. Display-only defaults kept as the spec wrote them: R2-3 halts = chip only (`HALT_CALM_BARS` off), R2-4
after-hours exhaustion = shown only (`AH_EXHAUSTION_MAX_PCT` off), R2-9 house chips kept, R2-10 "[reverses]" brackets.

## 📱 Phone layout (2026-10-19)
Ajay, with an iPhone 14 Pro Max screenshot of a TCRT card: "On the phone Gajjalas looks wierd and cut off can you fix
the UX issues I use an Iphone 14 pro max". Measured in the browser at that screen's width (430 px): the card is a
`.cm-grid` item, and a grid item's default `min-width: auto` lets its unbreakable content set the column's minimum. One
served chip under the card — the `flag_k` house badge "flag #1 today · Business Insider: he plays the first and second,
usually skips the third (one third-party source)", 549 px with the house `.cm-badge { white-space: nowrap }` — set the
card's minimum, so the grid's single `1fr` column grew to 552 px inside a 386 px board and the chart, the K-rule lines
and the chip row ran off the right edge. Only this tab serves a chip that long, which is why only this tab showed it.

Two rules in `frontend/src/styles/gajjala.css` fix it, nothing served changes:
- `.gg-card { min-width: 0; max-width: 100% }` — the card can never be wider than its column.
- `.gg-chip-row .cm-badge, .gg-pot-tells .cm-badge, .cm-tile-chips .cm-badge { white-space: normal; overflow-wrap:
  anywhere }` and `overflow-wrap: anywhere` on the pills, the plan line, the K-rule lines and the served lines — every
  served string on the card wraps instead of widening it.

After the fix at 430 px: column 386 px, card 386 px, the flag chip 383 × 35 px on two lines, no element of the board past
the viewport. The sub-tab strip still scrolls sideways on a phone — the house `.cat-tabs` rule at narrow widths
(`flex-wrap: nowrap !important; overflow-x: auto`), the same as every Catalysts-style tab; wrapping it into two rows is
HIS CALL. Guards: `frontend/src/components/GajjalaBoard.phone.test.tsx` (source guards incl. NEGATIVES on the pre-fix
stylesheet) and the contracts block "📱 gajjala phone layout (2026-10-19)". ✨ `chart-maps-gajjala-phone-layout-2026-10-19`.

## 🔄 Scan now answers every tap (2026-10-20)
Ajay, with a screenshot of the 🔄 button: "This can button has been unresponsive for me". The api log for that morning
shows every tap answered `200` (24 `POST /chart-maps/gajjala/scan` since the open), so the server was never the problem;
the board was. `GajjalaBoard.startScan` printed something for three of the five answers only: `started` / `waiting` (the
scanning line and a poll), `refused` (its error line) and `reused` for a pass NEWER than the one on screen (one re-read,
the served line meanwhile). The two answers a tap gets most often printed nothing: `reused` for the pass already on
screen (any tap within `ON_DEMAND_REUSE_SEC` of a pass — and the scan on open had just run one) and `closed`. A non-ok
answer and a network error printed nothing either. Right after open the button is `disabled` while the on-open pass runs
(up to `ON_DEMAND_WAIT_MAX_SEC`), so a tap then sends nothing — the scanning line says so; the button only dims.
Measured at 430 px before the fix: the button is 98 × 38 px, so the tap target was never the problem.

What changed (frontend only — nothing served, scanned, counted or gated changed):
- Every plan-less answer (`reused` for the pass on screen, `closed`, or a plan the server did not send) prints its SERVED
  `text` under the strip (the same `gg-scan-reused` line). It lives until the first board read that STARTS after the
  answer lands (`seq` at the answer, cleared once `boardSeq` passes it — a read already in flight never clears it) or
  until the next tap replaces it. No FE timer, no FE number, no FE word; `refused` keeps its own error line.
- While the POST is out the button is `disabled` and `aria-busy="true"`; `.gg-rescan[aria-busy="true"]` pulses, still
  under `prefers-reduced-motion`.
- A non-ok answer prints the served `detail` when it is a string (`gg-scan-err`, the error class); `404` prints nothing,
  as the broker-tag writes do; a network error prints nothing — the button is idle again either way.

Guards: `frontend/src/components/GajjalaBoard.scan.test.tsx` (the describe "🔄 scan now answers every tap", incl.
NEGATIVES, and the three earlier reused tests updated) and the contracts block "🔄 Gajjala scan-now answers every tap
(2026-10-20)". ✨ `chart-maps-gajjala-scan-now-2026-10-20`.

## 🔄 The button stays on screen (2026-10-23)
Ajay, on the strip before the open: "why am I not seeing the scan button it hides itself?" and, with a screenshot of
the greyed button at 09:02:14 ET, "Can you make the button more promiment and also why is it disabled". Two causes,
both the board's:
- **Hidden:** `scan_block` serves `state: "closed"` outside the pass window (`PASS_OPEN_ET`–`PASS_CLOSE_ET` on a market
  day, all day on a closed day) and the board rendered the button only while `scan.state !== 'closed'` — so it vanished
  every evening and weekend. Now it renders whenever the owner's `rescan_label` is served; a tap in a closed session
  POSTs and prints the served closed line (the 2026-10-20 every-tap rule); nothing runs. Non-owners still see no button.
- **Dimmed:** the board disables the button while a POST is out (`aria-busy`) and while the poll it started runs — the
  on-open POST answers `waiting` whenever a pass already holds the lease (the 5-minute cron pass, or a scan started from
  elsewhere — the 09:02:10 one that morning), so right after an open the button sits greyed for up to the served
  `wait_max_sec`. That stays; the title while dimmed is now the served reason (the scanning line), `data-scanning="true"`
  pulses it slowly (none under reduced motion), and `:disabled` shows a progress cursor.
- **Prominence:** `.gg-rescan` was a transparent hairline button at 0.76rem — it read as disabled even when idle. Now a
  solid accent button (`--accent-blue`, white bold label), pinned to the right of its strip row with `margin-left: auto`
  (it wraps whole on the phone, `white-space: nowrap`).

Guards: `GajjalaBoard.scan.test.tsx` (closed keeps the button, enabled, title = served `as_of_text`, a tap still POSTs
and prints; the dimmed title = the served scanning line; NEGATIVES: no served label → no button, closed or not; a
non-owner in a closed session → no button, no POST) and the contracts block "🔄 Gajjala scan button stays on screen
(2026-10-23)". ✨ `chart-maps-gajjala-scan-button-2026-10-23`. Frontend only — nothing served, scanned, counted or gated
changed.

## 🚫 A no-risk A+ never rings · one price grid (2026-10-20)
Finding (measured in the live Mongo, `gajjala_alerts`): the pushed A+ `GG:2026-10-20|MMA|kiss_fly` (entry bar 11:00 ET)
carried `trigger 0.31`, `stop 0.31`, `risk_pct 0.0`, `price 0.3101`. The premise that the builder rounds sub-dollar levels to
two decimals is **false**: nothing in `chart_maps/gajjala/*`, the minute loader (`daytrading.data`), the resampler or the
store rounds a level, and the same day's other sub-dollar alerts kept their decimals (PLAG 0.5888 / 0.5668, REED 0.44495 /
0.4325, SGRX 0.4608 / 0.44015). MMA is a one-print name: its 1-minute bars that morning each hold a single trade (170–564
shares). The kiss bar (10:45–10:50 ET) was one print at 0.31 — high = low — so the Kiss & Fly's trigger (its high) equalled
its stop (its low); the "break" was one 170-share print at 0.3101, a hundredth of a cent above. The 🏁 grader already
treated that alert correctly (plan `no_risk`, AMENDMENTS9 E4 — listed as "1 no risk", never a win or a loss, out of the %);
the 🚩 paper lane refused it (`no_risk`). What was wrong: the detector called it A+ and the push rang with trigger = stop.

What changed:
- `detectors._resolve_break` (every setup's break goes through it): the plan first — `ledger.plan_of(trigger, stop)` must
  be `ok` (trigger above the stop). `no_risk` (trigger == stop) → the read is **invalid**, reason `NO_RISK_REASON` ("no
  risk — the trigger and the stop print the same price (a bar with no range)"); `no_plan` (stop above the trigger) →
  `NO_PLAN_REASON`. The levels and the bar stay on the card; never A+, never a push candidate, never a 🏁 row. One rule,
  the ledger's own words — no new number.
- `alerts.run_pass`: the second lock — an A+ read whose plan is not `ok` is `no_risk`: recorded `GG:{date}|SYM|setup#no_risk`,
  counted (`COUNT_KEYS` "no_risk", right before "broker_flagged"), never sent, in live and in shadow. `/alerts` words it:
  "n A+ held: trigger = stop (no risk), never sent".
- `tab._px` — the ONE price formatter of the card text, the push, the 🏁 Track record and the 🚩 lane — now sits on the
  broker's grid: `trading.broker.round_price` / `price_decimals` (Alpaca: `SUB_DOLLAR_DECIMALS` under `SUB_DOLLAR_LINE`,
  `DOLLAR_DECIMALS` at or over; half-up on the price's own decimal text). Sub-dollar prices drop trailing zeros ("0.31",
  "0.3101", "0.295"); a dollar price keeps its two ("4.46", "1.00"). The rule is typed once, in `trading/broker_alpaca.py`.
  The detectors' criteria values that are prices (the 9 / 21 EMA, VCP cycle lows and ranges) print through it too, so a
  sub-dollar name's EMAs no longer read "0.31 · 0.31".
- The card: `GajjalaBoard` printed the plan line through the house `pxText` (three decimals under a dollar — the S&D card
  ladder's rule), so a served 0.3101 read "0.310" next to a push that said 0.3101. `lib/gajjala.ggPx` mirrors the broker
  grid (`GG_PX_GRID`, pinned to the broker constants by the contracts) and the plan line prints through it. `pxText`
  itself is untouched (another surface — HIS CALL).
- Words: the ℹ️ legend's "invalid" text names the new cause; the ℹ️ Rules panel's entry/stop line says a reference bar
  with no range is invalid, never A+, never pushed. The three Gajjala goldens were regenerated by their recipes.

Re-grade: nothing to re-grade. `gajjala_ledger` holds no 2026-10-20 rows yet (the nightly at 20:15 ET writes them); the
live `today_read` at 17:12 ET graded 65 filled rows (25 wins · 38 losses · 0 "no risk") and did not grade the MMA A+ at all
(plan `no_risk` is skipped before the walk). The two MMA 🧠 potential rows (`first_trigger 0.3101`, `first_stop 0.31`, R =
one tick = 0.03 % of the trigger) are **thin** (`LEDGER_MIN_R_PCT`) — graded as losses in that read and kept out of the %
by the existing rule. Before = after. The stored MMA alert doc is left as it is (history; its plan is computed at read time).

HIS CALLs (unchanged, flagged): (1) 🧠 potentials still ring on a forming read whose last bar has no range (trigger = stop
at first sight: AMRO, EVTL, XHG today; 27 rows all-time) — a potential is not an entry, so the detector rule does not
reach `_resolve_forming`; one line in `potential.py` would refuse them. (2) Thin-R rows (R under `LEDGER_MIN_R_PCT` of the
trigger) are graded and kept out of the % — Q16 stands. (3) A one-print name's liquidity (170 shares on the entry bar)
is not a rule anywhere; `SCAN_MIN_VOLUME` is a daily count. (4) The house `pxText` three-decimal rule on the other
Chart Maps cards.

Guards: `backend/tests/test_gajjala_no_risk_2026_10_20.py` (detector, gate, formatter, ledger, words — NEGATIVES: a $4.46
level prints two decimals; a 0.3101 / 0.2950 alert keeps R = 0.0151 and rings with both numbers; a kiss bar with a range
still reads A+), `frontend/src/lib/gajjala.test.ts` ("ggPx — the broker price grid"), `GajjalaBoard.test.tsx` (the
sub-dollar plan line), `Alerts.test.tsx` (the no-risk chip) and the contracts block "🚫 Gajjala no-risk A+ · one price grid
(2026-10-20)". ✨ `chart-maps-gajjala-no-risk-price-grid-2026-10-20`.

## 🌀 Cards from two contractions (2026-10-20)
Ajay: "Hey, Can you actually show me stocks only that have 2 contractions. in Gajjallas I don't see a point of seeing the
ones with one contraction do you?" On Gajjala's a contraction is a cycle of the 🌀 Intraday VCP detector only (criterion
`k4_cycles`, "K4 at least `K4_VCP_MIN_CYCLES` contractions" — his K4 / K7 number). `K7_CONTRACTION` compares each cycle's
range with the one before; with one cycle there is nothing to compare, so a one-cycle read is a pullback, not a VCP
(GG S8 33:50: "in each cycle it honors the 21 EMA and the volatility contracts").

Measured on the live 🌀 sub that morning (~11:3x ET): 19 cards — 10 partial with 1 cycle, 1 forming with 1 cycle ("1 of 2
cycles"), 2 forming with no pullback yet, 3 partial with 2 cycles, 2 partial "B" with 2 cycles, 1 partial with 3 cycles;
counts line forming 3 · partial 16 · invalid 37 · none 4 · listed 60. So 13 of 19 cards had fewer than two contractions.

What changed (every number is a constant; nothing about the A+ read, the pushes' gates, the ledger or the lane moved):
- D1 one switch, no second number: `constants.VCP_LIST_FROM_K4 = True`; `constants.vcp_list_min_cycles()` returns
  `K4_VCP_MIN_CYCLES` while it is on, else None (read at call time).
- D2 the read carries its count: `detectors._blank` adds `cycles` (None on every other setup); the 🌀 read sets 0 on
  "no pullback yet — the leg is still printing highs" and the cycle count right after it is known (an invalid read keeps
  it). No state, criterion, trigger or stop moved.
- D3 `tab._vcp_listed`: a 🌀 read with an int `cycles` below the helper's number is COUNTED on the counts line (forming /
  partial as before) but not carded; it stays out of the 👀 "no structure yet" line (it has structure). A read stored
  without `cycles` (the previous code, at most one pass old) lists as before. The 🌀 sub's `subs[].count` = the cards
  shown. Served `list_note` on the 🌀 sub when anything was held back: "🌀 k with fewer than m contractions counted, not
  listed — his K4: a VCP needs at least m contractions, each tighter than the one before (S8 33:50)"; null on every other
  setup sub, absent off the setup subs (the `order_note` pattern).
- D4 `potential.potential_kind`: a 🌀 forming read with an int `cycles` below the number is never a 🧠 potential — the
  🧠 sub, the `gajjala_potential` push and the 📈 Track follow the same rule from now on (stored tracker docs untouched).
- D5 ℹ️ 🌀 line: ", carded from m contractions (fewer are counted, not listed)" from the switch; no clause when it is off.

**HIS CALL #1:** one switch governs the 🌀 sub AND the 🧠 potentials; splitting them (e.g. one-cycle potentials kept) is
his call.

**HIS CALL #2 (critic 2026-10-20):** because the `gajjala_potential` push and the 🏁 Track record's potential rows
(`ledger.KINDS[0]`) both run through `potential_kind`, from 2026-10-20 a one-cycle 🌀 read no longer rings as a
potential, the A+ push body no longer carries a "🧠 potential rang HH:MM" line for it, and the 🏁 ledger gains
fewer 🌀 potential rows — 🌀 ledger counts before and after 2026-10-20 are not comparable. Keeping one-cycle
potentials (ringing and graded) while the sub hides them is the split in HIS CALL #1.

A focus link (`?sub=intraday_vcp&focus=SYM`) stored before the deploy for a one-cycle name resolves away from the
🌀 sub (critic 2026-10-20: `resolve_sub` applies the same rule), and every 🌀 card now serves its `cycles` count. To revert: set `VCP_LIST_FROM_K4 = False` in `backend/chart_maps/gajjala/constants.py` — every TILE_STATES read
is carded again, no `list_note`, no ℹ️ clause, potentials as before.

UNMEASURED — this is his rule applied to what is listed, not a measured edge. Guards:
`backend/tests/test_gajjala_vcp_listing.py` (the listing rule, the note, the potential rule, the ℹ️ clause, NEGATIVES with
the switch off and on every other setup), the `cycles` rows in `tests/test_gajjala_detectors.py` (state table unchanged),
the switch pins in `tests/test_gajjala_constants.py`.

## 🚩 Chart trigger line: BUY only when the read is the entry (2026-10-21)
Ajay, on a NAUT 🚩 Bull Flag card reading "broke — not A+ · missed: K3 pullback volume ≤ 0.5× leg mean" while the chart
printed "BUY > 2.72": "So Gajjalas entries are only for A+ stock setups right? Why does this chart in potential say buy?
If its in Buy at the rate why is it not in A+?" `tab._tile_lines` printed BUY for every read with a trigger. Now the
trigger line says `BUY > x` (tone `buy`) only when the read IS the entry (`_is_entry_read`: A+, or forming and `ready`
is True); partial, not-ready forming, triggered, stopped and invalid reads print `TRIGGER x` (the tone stays `buy`: the
line style and the card ladder's Entry row key on it). The STOP line, the A+ claim (alerts) and the 🚩 lane are untouched —
**2026-10-21 (NUAI, "The entry getting changed.."):** every line also serves `text` = `_px(price)` (the broker grid; 3.605 →
"3.61"); the card's PLAN row prints that text once and names the row by the label without it ("Stop", "Entry"), so the
chart label, the read line and the PLAN row can never disagree by a cent (the browser used to toFixed the raw float: 3.60) — the lane trades pushed A+
alerts only. Guard: `backend/tests/test_gajjala_trigger_label_2026_10_21.py` (incl. NEGATIVES).

## 🔴 Live on the cards (2026-10-21)
Ajay, three messages on 2026-10-21 (a StockTwits screenshot of SAIQ at $5.59, −18.30% today): "Are we not real time
SAIQ already broke the EMA" / "I see it on Stock Twitz" / "If something is Potential add min on min for pricing and
other updates to make them more realtime and give us a better edge". BUILD_SPEC20.

**Worked example (SAIQ, 2026-10-21, ET).** The 11:12 pass read 🌀 VCP forming & ready (trigger 5.7993 / stop 5.6706).
The 11:15 bar (closed 11:20) printed low 5.61, under that stop, and was the first close under the 9 EMA. The 11:21
pass dropped the 🌀 card. The 🧠 Potential horizontal-fade read (trigger 5.85 / stop 5.63) stayed, because the 11:35 bar
closed AT 5.63. At 11:40 the live bar traded 5.58 while the card still said "BUY > 5.85 / STOP 5.63", and nothing on it
said the stop had printed. The live overlay had 5.60 at 11:40:15: the price was live, the card was not wired to it.

**What is live now vs what is a read.**
- Live (every `CARD_LIVE_MS` 30 s, in window): each 🚩 tile gets the same overlay every other Chart Maps tab has,
  `POST /chart-maps/live` (today candle, now line, footer). The FE also sends `levels` {SYM: {trigger, stop, tf}},
  copied from the tab's own payload (`tf` = the READ's frame `gajjala.frame`, else the tile's drawn `tf`, else the
  board's — critic fix 2026-10-21: a ➖ fade reads 15-minute bars first, so on the 5-minute board its line names the
  15-minute close; the "live" footer prints only while the served window is open), and the answer carries `vs` {kind, text} per quote (`live_card.VS_TEXT`):
  - `over_trigger`: "🔴 {px} over the trigger {trigger} on the live bar — the read moves when the {tf}-minute bar
    closes ({next_close} ET)"
  - `under_stop`: "🔴 {px} under the stop {stop} on the live bar — the read moves when the {tf}-minute bar closes
    ({next_close} ET)"
  - `between`: "🔴 {px} · between the stop {stop} and the trigger {trigger}"
  - no `vs` key: no now price, no levels, or an unparsable level.
  Compared on the broker grid (`trading.broker.round_price`, the grid `tab._px` prints): px ≥ trigger → over_trigger,
  else px ≤ stop → under_stop, else between (both levels needed; one level with the price on its other side says
  nothing). `next_close` = the next tf-minute boundary of the server's ET clock; tf off `tab.TFS` (5 default, 15
  accepted, anything else → 5). A malformed `levels` is ignored for that symbol, never a 422. On SAIQ at 11:40:15 the
  card would have read "🔴 5.60 under the stop 5.63 on the live bar — the read moves when the 5-minute bar closes
  (11:45 ET)".
- A read (unchanged): every state, the A+ claim, the 🧠 potentials, the 🏁 Track record, the pushes and the 🚩 lane read
  GG's CLOSED 5- or 15-minute bars (tab.TFS) from the pass. `vs` is display only: no module under `chart_maps/gajjala` or `trading`
  imports `live_card` (import guard, `backend/tests/test_gajjala_live_vs_2026_10_21.py`).
- The pass still runs every 5 minutes after each bar close; a minute pass would re-read the same closed bars.

**HIS CALLs.** #1 the cadence: he said "min on min"; the overlay polls every 30 s (`CARD_LIVE_MS`, the existing
constant); 10 s is his call (one snapshot per poll per open tab). #2 doc only, not built: start the pass N seconds
after the bar close instead of at :01, once Massive's 5-minute aggregate latency after a close is measured (a
re-runnable script first); the crontab is his to install.

UNMEASURED: this is freshness, not an edge. Not advice. ℹ️ panel: one 🔴 line in the 🚩 section's stops, built from
`live_card.CARD_LIVE_SEC` (a mirror of the FE's `CARD_LIVE_MS`, pinned equal by test) and `tab.TFS`.

## K11 today's volume floor on the A+ claim (2026-10-21)
Ajay, 2026-10-21: "keep what ever Gajjala says for these", on the item "Whether an A+ should also require today's volume
to clear GG's 1M floor (NIXX rang on 288K shares)". GG, verified_rules.json VR 0.4: "Volume: 1M is a floor, 'the more the
better'; it must SUSTAIN and INCREASE (one 1M bar then a fade = not interested)" (S8 1:32:02, 1:23:30). BUILD_SPEC22 Part B.

**Worked example (NIXX, 2026-10-21).** NIXX rang an A+ at 11:36 ET with 288K shares on the day. Every K1–K10 rule held,
so the push went out. Under K11 the same read is "broke — not A+ · missed: K11 today's volume 288,000 < 1,000,000 (GG:
one 1M bar then a fade = not interested)". The trigger and stop stay on the card, the trigger line prints TRIGGER (not
BUY), and nothing is claimed, pushed, ledgered or traded.

What changed:
- `constants.K11_MIN_SESSION_VOLUME = SCAN_MIN_VOLUME`. This is ONE number, his scanner floor (an alias, never a second
  literal; a test pins the AST).
- `detectors.k11_gate` runs in `read_all` on every setup. A read that broke with K1–K10 met (`aplus`, `triggered` or
  `stopped`) gets the criteria row `k11_volume`. Its label carries the figure and the floor: "K11 today's volume
  1,000,000 ≥ 1,000,000", or "K11 today's volume 999,999 < 1,000,000 (GG: one 1M bar then a fade = not interested)".
  When the rule is missed the read takes the K3 path: state `partial`, reason `NOT_APLUS_REASON` "broke — not A+", the
  row listed in `missed`. The leg, base, trigger, stop and entry bar are kept. The figure is the symbol's cumulative
  volume for the current session (premarket + regular so far), as the scanner's `_volume` of the pass that reads the entry
  bar gives it (the card's "Volume" stat). It arrives in the read_all ctx under `session_volume`.
- FAIL-CLOSED: if the ctx carries the key but no usable figure (None, NaN, a negative, a string, a bool), the label is
  "K11 today's volume unknown (needs ≥ 1,000,000)" and ok is False, so the read is never A+. That figure is missing only
  when a name has no snapshot row; when the snapshot fails, the pass has no rows at all.
- Never judged: 🧠 forming potentials (K11 is judged at the ring), and none / invalid / partial reads. A caller that does
  not pass the key at all (the study and examples scripts, unit tests) reads K1–K10 as before.
- The push gate (`alerts.run_pass`) needs no new branch. A K11 miss is never an A+ candidate: no claim, no `#state` row,
  no count. The /alerts page is unchanged.
- 📓 Playbook knob `K11` "today's volume ≥ 1,000,000 shares at the ring (his scanner floor; 'it must sustain')", built from
  the constant. The on-open golden fixture was regenerated by its recipe for that one row.
- The FE prints criteria rows generically (`criteriaText`), so no FE change.

**The run.py seam (wired 2026-10-21, critic fix).** `chart_maps/gajjala/run.py` builds `sv` per framed name from this
pass's own row (`q_rows.get(s)`, else `_row_from_snapshot(s, rows.get(s), session_iso)`, then `.get("volume")`; never the
stored row) and passes `session_volume` = `sv.get(s)` to both `deps.read_all` calls: the first read, and the 🎾 float
re-read. A carried name with no snapshot row this pass gets None, so K11 fails closed ("today's volume unknown"). Tests:
the source pin `test_SEAM_the_pass_hands_the_session_volume_to_both_read_all_calls`, and end to end a qualifier on 3M that
still rings, a carried name on 288K that reads "broke — not A+" with no push (the NIXX case), and a carried name with no
row that gets None. The contracts block "🚩 Gajjala K11 today's volume floor (2026-10-21)" pins both call sites.

**HIS CALL #27:** from 2026-10-21 an A+ also needs K11. A+ counts, 🏁 Track record rows and 🚩 lane entries before and after
2026-10-21 are therefore not comparable: an under-1M A+ rang before and does not ring after. Claim docs never carried
criteria, so the 🏁 grader reads old and new rows the same way.

**Open:** a read that failed K11 at the ring is re-judged on every later pass with that pass's larger session figure. If
the day's volume later clears the floor, the card can show "triggered — A+ on the HH:MM bar" for a bar that never rang.
Fixing it means either carrying the ring-time verdict forward from the stored read (run.py) or judging the frame's own
volume through the entry bar (a second source). Both are his call.

UNMEASURED: this applies his rule to the claim; it is not a measured edge. Not advice. Guards:
`backend/tests/test_gajjala_k11_volume_2026_10_21.py` (the alias, the gate at 999,999 / 1,000,000, the NIXX words, the
TRIGGER line, the fail-closed inputs, triggered / stopped, NEGATIVES on potentials and the other states, the claim in
live and shadow, the 🏁 row, the MUTATION with the gate removed, the playbook knob, the run.py seam).

## 🚩 The card's href carries his frame (2026-11-06)

Ajay 2026-11-06, verbatim: "If I click on Gajjalas tab stocks show me "Gajjalas chart" in supply and demand of his view by
default mainly.. / Like if he looks at 24 hours or 2 week or anything else that is what I would like to see"

**What changed.** The served 🚩 tile href is now the house ticker link plus the Support-tab frame of the frame the card is
DRAWN on: `/sepa/BBB?tab=supply&tf=5m_today`. The stock page reads that `?tf=` on first paint (frontend side:
docs/gajjala/frontend_2026_10_13.md). No gate, rule, threshold, detector, pusher or claim moved.

- **The map, by NAME** (`constants.CHART_FRAME_KEY_CONST`, resolved against `supply_demand.timeframes` with `getattr` at
  call time, because constants.py imports nothing from supply_demand): `"5m"` → `M5_TODAY` ("Today, for an entry"),
  `"15m"` → `M15` ("The last two weeks"), `"1m"` → `M1_TODAY` ("Today, to the minute", the 1-minute page). The query name
  is `constants.CHART_TF_PARAM = "tf"`. His view: verified_rules topics[3].verified[0] T1, "5-minute primary, 15-minute
  secondary". The href never carries the bare `5m` (the Support tab's alias for `24h`), never `1m` (the one-month
  window), and never `window=`. The page's zoom is its own: the house 1 year.
- **The drawn-frame rule.** `tab.chart_href(sym, tf, v)` takes the tile's `fr["tf"]`, which is the frame its bars come
  from after setup_tile's fallback to the other frame. If `tf` is not one of the variant's frames (a bar-less ☀️/🌙 tile,
  or None), it uses the variant's primary. Examples: GG5 bull_flag → `5m_today`; a GG5 card drawn on 15m → `15m`; a 15m ask
  that fell back to 5-minute bars → `5m_today`; GG1 bull_flag → `1min`; a GG1 ➖ Fade (slow frame 5m) → `5m_today`; 🧪 GGA →
  `5m_today`; a bar-less 🌙 tile → `5m_today` on GG5 and `1min` on GG1.
- **ONE `_href` call [C1].** tab.py has exactly one `board_mod._href(sym)` call, inside `chart_href`. setup_tile and
  _list_tile call `chart_href(sym, …)`. There is no `/sepa/` literal in the module, so no parallel spelling (the Luk refix
  rule). `board._href` is unchanged for every other board, and 🥇 Luk's cards still open `/sepa/SYM?tab=supply`.
- **The averages [C2].** The chart under his frame draws the house averages (board.MA_SPECS 9 EMA / 20 SMA / 200 SMA),
  not his 21 EMA (T2). That is HIS CALL #7.

**Golden deltas, href-only.** The gg5 identity test was run first with no env. WRITES passed and BOARD failed on hrefs
only. Only the BOARD golden was regenerated (precedent 2026-11-02, "GG5 BOARD fixture moved by design, WRITES
byte-identical"). After that the whole identity file passed with no env. The three FE goldens were regenerated by their
backend recipes. Proof script: `scratchpad/gg-chart/href_delta_proof.py`. It walks `git show HEAD:<path>` against the new
file, and every differing path must end in `href` with `new == old + "&tf=" + key`. Results:

| file | differing paths | all href-only | key |
|---|---|---|---|
| backend/tests/fixtures/gajjala/gg5_board_2026_10_27.json | 16 | yes | 5m_today × 16 |
| frontend/…/gajjala_on_open_golden_2026_10_15.json | 2 | yes | 5m_today × 2 |
| frontend/…/gajjala_potential_golden_2026_10_15.json | 11 | yes | 5m_today × 11 |
| frontend/…/gajjala_1m_board_2026_10_27.json | 4 | yes | 1min × 4 |

These files did not change: gg5_writes_2026_10_27.json, gajjala_track_record_golden_2026_10_16.json,
luk/luk_board_golden_2026_11_01.json. The hand fixture gajjala_board_2026_10_13.json and the two LIVE captures have no
recipe and were not touched; they are the older-API NEGATIVE.

**HIS CALLs.**
1. A default 🚩 card opens today's 5-minute frame `5m_today`, his primary chart (T1). He also named "24 hours" and
   "2 week". `24h` is a served 5-minute frame too. The two-week 15-minute frame (`15m`) opens only from a card DRAWN on
   15 minutes (the ➖ Fade / the 15m toggle); a bull_flag card never opens it. Both frames are one pick away in the landed
   page's Chart dropdown. Making either one the landing frame is a one-line change in `CHART_FRAME_KEY_CONST`, his word.
2. The frame is the frame the card is DRAWN on, not the frame of the read. A 15m read that fell back to 5-minute bars
   opens `5m_today`.
3. A bar-less ☀️/🌙 movers tile opens the variant's primary frame (`5m_today` on GG5, `1min` on the 1-minute page).
7. The chart under his frame draws the house averages, 9 EMA / 20 SMA / 200 SMA (board.MA_SPECS, "No 50, no 21, no 10"),
   on every frame. Gajjala's chart is the 9 / 21 EMA only (T2). Adding his 21 EMA to the Support tab needs a separate
   spec and is not built here.

Guards: `backend/tests/test_gajjala_chart_href_2026_11_06.py` covers the map pins (TIMEFRAMES key, not RETIRED,
bar_label == the frame's minutes, keys == every variant's tfs), the helper, the ONE-`_href` inspect self-pin, GG5 / GG1 /
GGA builds including the 15m-no-bars fallback and the movers tiles, and NEGATIVES: no bare `5m`/`1m`/`24h`, no `window=`,
`/chart-maps?` hrefs carry no `tf`, every golden href is on pattern, and `board._href` plus the Luk hrefs are unchanged.
`test_gajjala_tab.py` pins `/sepa/BBB?tab=supply&tf=5m_today`.

UNMEASURED: this is a link target, not a signal. Nothing is measured and nothing is claimed. Not advice.
