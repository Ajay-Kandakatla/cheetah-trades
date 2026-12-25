# SEPA Short Term — the view, its filters and the deals file

Research. Unmeasured. Not the strict 8/8 list. Rules and every number: `docs/sepa/short_term_rules.md`
(generated from `backend/sepa/short_term/rules.py`). Spec: `sepa_short_term_spec.md` v2.1 §2, §2.1, §2.2, §3, §7.

## 2026-12-24 — WP-4: filters, build, API, deals

**Routes** (signed-in only; the app middleware and `auth.current_user_email` refuse an anonymous call with 401).
All GET, all read-only:

| Route | Body |
|---|---|
| `/sepa/short-term?F1=&F2=&F3=&F4=&F5=&S5W_NEW_ONLY=` | `{state: ready / warming / error, header, rules_sha, regime {state, banner, market_only_n}, switches, default_switches, sections[1..5], counts, detectors, errors}` |
| `/sepa/short-term/rules` | `rules.public()` — every rule, parameter and label, with `rules_sha` |
| `/sepa/short-term/deals` | the reviewed deals as of now: status, terms, last vs terms, chip, evidence links, counts |

`warming` and `error` carry `sections: null` and a reason. An empty price read for a non-empty universe raises
`BarsUnavailable` and shows as an error, never "0 names".

**Build** (`build.py`). The universe is the latest scan's rows plus its skipped names, ETFs out, through
`broken_trend_context.universe` (one engine). The scan is read through `scanner.load_latest_shared()` and never
mutated. Bars come from `bars.load` and `bars.closed` (a developing bar never enters an answer; an `as_of` cut drops
every later bar and every later filing). Each detector gets `read(closed, ctx)`; a state its section may not use is
dropped and counted, `none` / `unreadable` are counted and never listed, a detector that raises on one name is
counted and the build goes on. Earnings and dilution come from `broken_trend_context.gather` / `fields` (a failed
read says `store_unavailable`, never 0). The memo copies the Golden Cross tab: built in memory on a background
thread, keyed by the ET day and the scan key, TTLs imported from `chart_maps.fallen_tab`. It writes nothing.

**Caps** (`filters.cap`, no switch). A cap only moves a row down. In order: a cash deal (confirmed, contested,
suspect) or the price-pinned tripwire → Watch; stop more than 10% from the entry, or no stop below the pivot →
Watch (exactly 10% passes); spread over `SPREAD_MAX_R` of R → Watch, a missing or undated quote reads "not
checked"; extension over `min(3%, EXT_MAX_R × R)` → Watch; under a falling 200-day → Watch (above one: a tag); a
possible split stops Buy-ready only; a market in correction caps sections 1–3 at Watch and keeps `state_uncapped`
("only the market blocks this" when nothing else does). Unknown market state caps nothing and says so. Pool rows
(1-month, 5-month, 5-month wide, Broken Trend) stay `pool` and carry the cap words as tags. A reclaim never gets a
pivot or a stop here.

**Switches** (`filters.apply`, visibility only). F1 cash deal (on), F2 extended (off), F3 RS ≥ 70 (on; not on the
5-month wide screen or Broken Trend), F4 under a falling 200-day (off), F5 liquidity $20M a day (on),
`S5W_NEW_ONLY` (on). A switch only hides; switching one off never makes a capped name Ready. Unknown RS and unknown
liquidity are shown, tagged and counted, never hidden. Every section prints `shown + hidden = total`, pool
included, and contested deals have their own count. No $2 price or $700M cap floor.

**Market** comes from `setups.universe.is_bull_regime()`, the same function the live Cheat and High Tight Flag tabs
use: True → not in correction, False → correction, None → unknown. The live tabs keep their sit-out rule.

**Deals** (`deals.py`, `deals_reviewed.json`, schema `sst-deals-1`). A record is invisible before its
`first_public_at` (the SEC acceptance time) — one second before reads `not_checked`. The status is the last
`status_history` entry at or before the moment asked; the cash is the last `terms_history` entry. A confirmed cash
deal whose last close is above the cash reads contested. `terminated` is eligible again and names its gap day; a
Power Play whose run uses that day is dropped and counted (`deal_gap_run`). Suspects (deal forms on file, terms not
read) count from the review day only. The tripwire (both cuts UNMEASURED): (a) the last 15 sessions' range under 2%,
or (b) the range since the biggest one-day close rise of the last 71 sessions under 2%, once at least 5 sessions have
passed. It fires on BRZE as of 11-03 and BMBL as of 10-27 by (b) only; it is a hint, it misses SGRY.

**SGRY, read 2026-12-24 from EDGAR.** Agreement 10-23 (Spyglass Topco, LLC, Bon Secours Mercy Health),
$23.50 cash, public 10-26 13:03:42 UTC. Amended 11-09 14:15:24 UTC: $25.00 plus a ticking fee capped at $1.61, and
the filing names an unsolicited third-party proposal. The 11-25 8-K (0001104659-26-131732) is financing consents
only — a supplemental indenture to the 7.250% notes due 2032 and a credit-agreement amendment; terms unchanged.
Status: `contested_or_above_terms` from 11-09. The $28.00 figure is not confirmed from a filing and is not in the file.

**Sweep** (`scripts/sst_deal_sweep.py --since YYYY-MM-DD --symbols …`). Lists deal forms (PREM14A, DEFM14A,
PREM14C, DEFM14C, SC 14D9, SC 13E3, SC TO-T, SC TO-C, and an 8-K item 1.01 with a DEFA14A the same day) from SEC's
public JSON with a generic User-Agent. It prints; it never edits the file. A person reads the filing and edits
`deals_reviewed.json`.

**2026-12-24 refix: stale bars and splits on file.**
- *Stale bars.* `build` compares each name's last closed bar with the last completed session (`session`: the as-of day,
  else `last_session(now)`). When the bar is older, sections 1–4 are not read for that name. It is counted under
  `counts.stale` and never listed. Broken Trend counts its own `stale` skip. Each section 1–4 detector also returns
  `unreadable` with a `stale: …` reason when its `ctx` names a newer session (`cross.stale_reason`). Without this, a
  frame that ended months ago read as "broke out 0 sessions ago". The MCP section uses the same `build` and reports
  `data.stale`.
- *Splits on file (§5.3).* `build` makes one read-only find on `si_share_basis` (`splits.rows`) for the names it reads
  and passes each name's rows to the detectors as `ctx["splits"]`. Default handle: the database behind
  `prices._get_mongo()`, the same one `bars.load` uses. The MCP passes its own read-only handle. If the read fails,
  or the bars were injected with no `splits_fn`, the reply says `splits_on_file.checked: false`, with the reason. A
  split on file that explains that day's move makes the row unreadable. Before this, a 3:2 split (a 0.67× day, inside
  both "possible split" lines) passed unseen.
- *Split span.* The Power Play and cheat split and gap reads now start from the earliest run low (or base high) of
  every look-back window, not only the current window. After a break the current flag starts on the break day, so its
  span could miss a one-day double in the real run. No number changed.

Tests: `backend/tests/test_sst_api.py`.

## 2026-12-24 — the screen

**Where.** `/sepa` has a switch at the top: **Strict 8/8 | SEPA Short Term**. The strict page is the default and
is not changed; the research view lives at `/sepa?view=short_term`, under the same `sepa` page permission. Under the
title, always: "Research. Unmeasured. Not the strict 8/8 list." and "Closed bars only…". Then the market banner (in a
correction: "Watch only", with the count of rows kept at Watch by the market alone), the switches F1–F5 and
`S5W_NEW_ONLY` (they only hide; the count line under each section says what is hidden), and the folded
**ⓘ Rules / Playbook** panel.

**Sections**, top to bottom: 1 Tight contraction (5 weeks, months), 2 Power Play, 3 Cheats, 4 the alternate screens
(pool), 5 Broken Trend (pool, folded). Sections 1–3 list Buy-ready and Ready open; every other row is folded by
reason (2026-12-25, "The page tightened" below). A Ready row prints "Trigger not hit", "Buy only above $X", "No higher than $Y" and the spread limit; it never
says Buy-ready. A pool row has no levels; it points at its own pattern row or says "no setup yet".

**A row**: symbol, rule and sub-type, state; then close and date, pivot, stop, risk %, distance to the pivot,
extension in R, RS, template count and stage; the buy limits (Ready and Buy-ready only); the reasons; the tags;
the deal line with its SEC link; "Also in"; one folded history line when the rule has earlier failed breakouts;
and "details ▾" with the rule id, the cross read and every fact. No order, alert or watchlist control. The ticker is
a link to the SEPA detail page (2026-12-24, below).

**Earlier failed breakouts** [his answer 2026-12-24 evening: "retain earlier failed breakouts separately from fresh
setups"]. The row's state is the fresh read. An earlier window of the same rule whose break failed — closed back at
or under its pivot, or hit its stop after the break — is moved out of the way into `prior_breakouts`
`{rule, pivot, stop, window_end, first_cross, outcome: crossed_and_lost | stopped, failed_on}`, oldest first. The
screen shows it as one folded line, "History: N earlier breakouts failed · last DATE"; opening it lists each break
("$31.60 · broke 2026-12-02 · closed back under 2026-12-07 · SST-CH-LOW") and "History only: an earlier break that
failed never sets this row or makes it Ready." An earlier break that still holds is not history: the row stays
crossed (Watch when it is old, extended or lost ground since). A window that still holds a failed break (it
began on or before that break, wherever it ended — also a weekly or look-back window that ended before the break) is
shown on its own pivot and kept at Watch: "holds the breakout of DATE that failed on DATE". Only a pattern that starts
after the failed break is a fresh setup. Every section (5-week, monthly, power play, cheats) uses this one read.
The monthly section now hands it the earlier months too (2026-12-24, his "Yes to #3", below).
[Fix 2026-12-24 late night] A failed break behind an older cross that still holds is now listed and held too. The
read used to record a failed break only when it was the earliest cross; with an older break still holding it went
to the windows that start after it and dropped a later look-back window whose break had failed inside the winning
pattern, so CBOE's cheat row read Ready on 2026-08-03 with no history. Now, when the winner has not crossed, every
(for a crossed winner see round 3 below) earlier window whose break came on or after the winner's start (for the
monthly section: the earlier break must have broken on or after the last month's start) and has since failed joins
the list (one entry per break session, oldest first; `cross._later_failed` tests the break session, not the failure;
the monthly section's extra hold on a break that FAILED inside the month is his answer 1, below) and the row is Watch, "holds the breakout of 2026-07-29 that failed on 2026-07-30". Over the last 160
sessions of every frozen name that changes one row's state (CBOE, Ready → Watch) and none at the as-of day.
[Fix 2026-12-24, round 3] The same gap stayed open for a winner that HAS crossed: an older break still holding sent
the read past a failed look-back break inside the winner's span, and the winner's own later break read Buy-ready
with no history (COMP 2025-07-23 with 07-22 edited to a shakeout to the 6.12 stop and 07-23 to a re-break of 7.02 on
4× volume: SST-CH-LOW Buy-ready, prior []). Now every winner collects them: a winner that has not crossed takes every
failed break on or after its start; a winner that has crossed takes the failed breaks from its start up to the
session before its own first cross. That row now reads Watch, "holds the breakout of 2025-07-21 that failed on
2025-07-22". **The exception, plainly:** a break that fails AFTER the winner's own cross, while that cross still
holds, does not block it and is not listed. The row stays crossed on its own pivot (Buy-ready when recent, on volume
and not extended). PGR SST-CH-MID on 2025-05-01 is that shape: the 274.44 break of 04-29 holds, the 281.43 break of 04-30 closed back under; the row stays crossed on 274.44 (Watch there only for light volume). Pinned in `tests/test_sst_prior_breakouts_2026_12_24.py`.
[Fix 2026-12-24 night] Before, the hold only fired when the window also ended on or after the break, so a 5-week
window that ended the week before a failed break could read Ready on the day the break failed. The list is read from closed bars to the as-of day only. The API reply and the MCP `short_term` section
carry the same list on each row; the MCP adds a note when any row has one.

**Rules / Playbook.** Every rule, number, label and source is served by `/sepa/short-term/rules`. A video source
prints its clip (`start`–`end`) and its phrase, and links to the clip start on YouTube; the caption basis is the link
title. Before this fix the panel read only `at` and dropped every timestamp and link. A book source prints its page
and has no link.

**Phone (430 px).** Every row, rule card and Broken Trend row is a grid item with `min-width: 0`, `max-width: 100%`
and `overflow-wrap: anywhere`, so one long served word wraps instead of pushing the page sideways; every flex row
wraps; the details list scrolls inside its own box. Pinned by
`frontend/src/components/SepaShortTerm.prior_phone_2026_12_24.test.tsx` (DOM guards: jsdom has no layout).

Tests: `backend/tests/test_sst_prior_breakouts_2026_12_24.py`, `frontend/src/lib/sepaShortTerm.prior_2026_12_24.test.ts`,
`frontend/src/components/SstRulesPanel.sources_2026_12_24.test.tsx`,
`frontend/src/components/SepaShortTerm.prior_phone_2026_12_24.test.tsx`.

## 2026-12-24 (late) — the monthly section reads the earlier months · tickers open the SEPA detail

**Monthly and an earlier month's failed break** [HIS CALL #15, his answer "Yes to #3"]. Before, `contraction.read_mo`
handed the one cross read (`cross.read_all`) a single window, the last finished month, so an earlier month's pivot that
broke and failed inside it never held the row: SPY SST-MO read Ready on 2026-09-10, 09-15 and 09-16 (pivot 779.37)
while the June pivot 760.40 broke on 08-04 and was back under by 09-10. Now the earlier months the read already
compares with (`SST-MO.prior_months`) are handed to `cross.read_all` too, each only when it passed the monthly cut
against its own earlier months (as the 5-week look-back windows); no new number. The rule is not forked: the earliest
cross wins while it holds; an earlier month's failed break is `prior_breakouts` history; a month that started on or
before that failed break holds it ("holds the breakout of DATE that failed on DATE", Watch).
[refix 2026-12-24] The date that counts is the BREAK, not the failure: an earlier month's pivot that broke before the
last finished month began is history only, even when it fails inside that month (a June pivot broken 2025-07-02 and
lost 2025-08-05 leaves an August month Ready, with the break in `prior_breakouts`). The SST-STATE text said "failed on
or after the last month's start"; that was false and now reads "broke on or after". Behaviour unchanged. HIS CALL:
hold on the date it failed instead (that changes the shared rule for every section).
What SPY reads now: 09-16 — Watch, "holds the breakout of 2026-08-04 that failed on 2026-09-10" (the 760.40 break is in
the history). 09-10 and 09-15 — Watch, but on July's pivot 755.58: that month's break of 08-03 still held (757.83),
so it decides the row ("broke out 27 / 30 sessions ago", light volume), and the 760.40 break, which came after that
holding cross, is not listed (the PGR 2025-05-01 exception of round 3, unchanged).
Sweep (every frozen name × every session, SST-MO): 40 rows change state, all Ready / Buy-ready → Watch, none the other
way. 5 by the hold (GILD 2025-07-31, 08-01, 08-05; YUM 2025-08-04; SPY 2026-09-16); 35 because an earlier month's
cross still holds (GILD 2025-08-04 … 08-15 incl. 3 Buy-ready; CBOE 2025-07-31; SXT 2026-02-10/11 Buy-ready; SPY
2025-07-31 … 08-11 and 2026-08-31 … 09-29 apart from 09-16). On the 2026-12-24 as-of no state changes; CALY and COMP
now read on an earlier month's pivot (still Watch) and SGRY, SXT, COMP carry an earlier month in their history.
The monthly row is still listed only when the last finished month passes the cut. Pinned in
`backend/tests/test_sst_mo_prior_2026_12_24.py`; the frontend fixture was regenerated from the build.

**Tickers open the SEPA detail page** [his ask 2026-12-24: "for short term tab can you add SEPA detail navigation for
the tickers please"]. Every symbol on this view — sections 1–4 rows and the Broken Trend rows — is a link to
`/sepa/:symbol`, the same detail page the strict 8/8 list opens (pages/Sepa.tsx `openSymbol`, SepaCandidateCard's symbol
link), with the same router state shape `{ from: '/sepa?view=short_term', label: 'SEPA Short Term' }`, so the detail
page's button reads "← Back to SEPA Short Term". No new page. A real anchor: Tab focuses it, Enter opens it, Cmd /
Ctrl / middle-click open a new tab (that tab has no router state, so its back button falls back to history, then
/sepa — the detail page's own rule). Only the symbol links; the rule title, state, tags and "details" do not. The back
lands on the top of the view, not the row. Every name here comes from the latest scan, so a name that is not on the
8/8 list opens with its own scan row (template count, failing checks, stage, chart, tabs). A name the scan no longer
holds (the scan replaced since this list was built) is analysed on demand by the detail route, which writes that row
into the scan file — the detail page's own behaviour, unchanged here. Built once in `lib/sepaShortTerm.ts`
(`sstDetailHref`, `SST_DETAIL_BACK`), drawn by `SstSymbolLink` (components/BrokenTrendSection.tsx). Pinned in
`frontend/src/components/SepaShortTerm.ticker_detail_2026_12_24.test.tsx` and the 📐 contract.

## 2026-12-24 (his answers 1 and 4) — a break that fails inside the month · deal status on every row

**Monthly: a break that fails inside the candidate month holds it** [his answer 1: "hold Watch when an earlier
breakout fails inside the candidate month's actual base window, even if the breakout began before it. Preserve the
earlier failed event; a genuinely fresh base starting after failure may independently qualify"]. The refix above
(the break date counts) is reversed for the monthly section only. `contraction.read_mo` now marks its windows
`hold_failed_inside`: a window also holds an earlier break that FAILED inside its own sessions, whatever day it broke.
An earlier month that missed the monthly cut is handed too, as `history_only`: its high is read for a break and kept
in `prior_breakouts`, but it is never the row's pivot. A break that closed back under and later closed above again
still failed on that day. A break that failed before the month began holds nothing (the month is a fresh base); one
that fails after the month ended holds nothing either. `cross.read_all` keeps the shared rule when the marks are
absent: no other section sets them (pinned by a spy over 5W, power play, cheat and monthly). The deciding case:
BMBL 2026-12-24 read Ready on November (pivot 6.04, stop 5.96) while October's 6.00 high, a month that missed the cut
(the 10-13 deal gap), broke on 11-12 and closed back under on 11-13; it now reads Watch, "holds the breakout of
2026-11-12 that failed on 2026-11-13", on geometry alone. Sweep (every frozen name × every session, ALL sections, the
read against the read before this answer): 85 rows change, all SST-MO, all Ready → Watch, none in any other section —
BMBL 19 (11-30 … 12-24), CUZ 18, FAST 12, GILD 8, SPY 8, IMVT 6, PGR 6, EXEL 3, DT 3, MPC 1, WTRG 1; every one a
hold on an earlier month's failed break, pivot and stop unchanged. 1,228 more SST-MO rows gain only history. The SPY
2026-09 rows and the PGR round-3 shape read as before. HIS CALL: whether a month that missed the cut should count as
history (it is what makes BMBL hold; without it October is not read at all). Pinned in
`backend/tests/test_sst_mo_prior_2026_12_24.py`.

**Deal status: as-of evidence, every pending target blocked, unchecked names in their own fold** [his answer 4: "Deal
filter needs as-of evidence and pending target classification across SST, DM and Antonacci, independent of price
pinning. Skip-the-month is not a fix for outstanding mergers"; "unknown deal status belongs in Needs a Deal Check,
never top card"]. One pure reader, `backend/sepa/deal_status.py` (`deal_status(symbol, as_of)`; imports neither this
view nor the scanner, reads no price): status `clear_reviewed` (a dated no-deal review, or the name is the acquirer),
`pending_target`, `completed`, `terminated` or `not_checked`; kind `cash`, `stock`, `mixed` or none; evidence = the
earliest SEC filing (form, accession, acceptance time in ET, link, consideration). A filing counts from its SEC
acceptance time; one accepted later is invisible. `short_term/deals.py` now reads the file through it. On this view a
pending target of any kind (cash, stock, mixed, terms not read) and a completed deal are never Ready or Buy-ready; a
pending cash deal is hidden by F1 as before, a stock or mixed deal always shows at Watch with its reason ("stock deal
pending", "cash-and-stock deal pending"). A name nobody checked is never Ready or Buy-ready either: it is Watch with
"deal not checked" and `needs_deal_check`, drawn in the "Needs a deal check" fold on the page face (never the drawer).
A row held by its own geometry is not put in the fold. The price-pinned tripwire stays a separate tag on top.
Added to `deals_reviewed.json` from the filings (read 2026-12-24): MOD, Samsung, $267.35 cash, 8-K 0001104659-26-135799
accepted 2026-12-09 09:17 ET; CART, DoorDash, $65.00 per share in cash and DoorDash stock (at least 75% cash), DoorDash's
8-K 0001792789-26-000062 accepted 2026-10-29 07:21 ET. BMBL was already on file and matches its filing. Both MOD (SST-PP
254.36 / 251.34) and CART (SST-5W 58.34 / 55.59) read "only the market blocks this" on 2026-12-24; now they are
deal-blocked with the filing. HIS CALLS: (1) today no name carries a dated no-deal review, so every SST Ready list is
empty until a review sweep files `no_deal_found` records; (2) MOD's press release (17:56 ET 12-08) is reported by
secondary sources only, so the record counts from the SEC acceptance; (3) in a correction an unchecked row stays in the
fold (the check is still owed). The strict 8/8 chip now shows for MOD (data, not code). Pinned in
`backend/tests/test_deal_status_2026_12_24.py`, `backend/tests/test_sst_deals_2026_12_24.py` (frozen bars in
`backend/tests/fixtures/deals/`).

## 2026-12-25 — the page tightened, not the rules

*This section covers the page change only. The same release also changes which names can be Ready: the deal check and the
monthly failed-break hold (see the 2026-12-24 sections). No switch guards those rules.*

[his ask 2026-12-25: "Only issue is 500+ is a big number that its qualifying hoping the list is more tighter with new
criteria now"] The live list showed 712 rows / 522 names in sections 1–3. No rule, cap or number changed; only what
the page opens. Each row of sections 1–3 has ONE home, the first that fits, read from served fields and cap codes only
(never the reason text, never a re-derived number; Common Watch spec §1.10). Built once in `lib/sepaShortTerm.ts`
(`sstHome`, `sectionPage`):

| Home | Test | Drawn |
|---|---|---|
| Needs a deal check | `needs_deal_check` true | open fold (his answer 4, unchanged) |
| Deal | cap code `F1`, `F1_contested`, `F1_suspect`, `F1_tripwire`, `F1_stock`, `F1_mixed`, `F1_completed` | closed fold |
| Market-blocked | `market_only_block` true, or `state_uncapped` Ready / Buy-ready while the row is not (or the market is in correction) | closed list, one line per ticker |
| Failed | `cross.state` `stop_broken` / `crossed_and_lost` / `touched`, or `cross.lost_since_on` / `cross.holds_failed_breakout` set | closed fold |
| Extended | cap code `F2` | closed fold |
| Wide risk | cap code `F6_stop`, `F6_no_stop`, `F6_spread` | closed fold |
| Stale | `cross.sessions_ago` over the rule's own served `recent_breakout_max_sessions` (else SST-STATE's; none served → nothing is Stale) | closed fold |
| Buy-ready / Ready | served Buy-ready / Ready, no correction, no `REGIME` / `F4` / `F1_not_checked` code (a split only stops Buy-ready) | open |
| Forming | served Forming, or cap code `F4` / `split` | closed fold |
| Other | anything else: a row with no fold code is never Ready | closed fold |

Per section, top to bottom: Buy-ready, Ready, the market-blocked list ("only the market holds these"), Needs a deal
check, then one wrapped line "Folded (N): ▸ Failed (n) · ▸ Extended (n) …", each fold closed by default and drawn
only when it has a row. A folded row is drawn at Watch whatever its served state, so it never prints the Ready line
or the buy limits. A market-blocked line prints symbol (→ `/sepa/:symbol`), rule, pivot, stop and stop %, distance to
the pivot and RS — no share count, no "armed", no limits. Under the filters a headline counts rows (not names):
for example "Rows: 0 Buy-ready · 3 Ready · 13 folded (13 by reason)" on the frozen fixture. Order inside each
list is the served order (`filters.rank_key`). Folded rows are only closed, never dropped: the counts add up to the
served rows.

**Chart per row.** Each pattern row, market-blocked line, pool row (section 4) and Broken Trend row (section 5) has a
"chart" toggle that mounts `SstRuleChart` (rule, symbol) from `components/SstRuleChart.tsx` through `React.lazy`
(`components/SstChartToggle.tsx`, shared by `SepaShortTerm.tsx` and `BrokenTrendSection.tsx`): the module and its data
load on the first tap, never on page load. Refix 2026-12-25: the pool rows and the Broken Trend rows had no toggle, so
their charts (S1M / S5M / S5W: 50 / 150 / 200, S5W also 8% and 10% under the 50; BT: 35 ours / 50 / 150 / 200, his line
picks, `docs/sepa/short_term_charts.md`) could not be opened from the page. Each toggle asks only for its own row's rule
and symbol.

**Phone (430 px).** Every fold, line and chart box carries `min-width: 0`, `max-width: 100%`, `overflow-wrap:
anywhere`; every flex row wraps.

Judgement calls: the Deal fold also takes `F1_stock`, `F1_mixed`, `F1_completed` (spec §1.11: a pending target of any
kind is "shown in the Deal fold"); a Watch row with no fold code goes to Other, where the spec table would call it
Forming; "Needs a deal check" comes before Deal, so an unchecked row whose tripwire fired stays in that fold (as
before). Pinned in `frontend/src/components/SepaShortTerm.fold_2026_12_25.test.tsx`; the earlier view tests open the
folds before reading a Watch row.

## 2026-12-25: GSAT and ZS are pending deal targets

Two records added to `deals_reviewed.json` from terms Ajay's agent Dot gave us. The press releases were not opened here and
no SEC filing was read, so neither record has an accession or an acceptance time.

| Name | Acquirer | Kind | Terms |
|---|---|---|---|
| GSAT | Amazon.com, Inc. | cash and stock | cash, or 0.3210 Amazon share capped at $90; conditional; close expected in 2027. The cash amount per share was not given |
| ZS | CrowdStrike Holdings, Inc. | stock | 1.135 CrowdStrike share per Zscaler share |

- **They count from 2026-12-25 18:00 UTC,** the day we learned it. The real announcements were earlier and are not dated
  here, so an older as-of read says "deal not checked", which is never Ready either.
- **From then on neither is ever Ready, Buy-ready or Almost,** a card, in the market-only list or on the Top 10, whatever
  the row's pivot day. Only a dated `terminated` or `completed` entry in `status_history` can change that, and only from
  its day: before it the record still reads as pending.
- **The file is refused** when a deal target's status, history or role is changed to "no deal found" or "acquirer".
- **CRWD is the buyer, not a target.** It has no record and stays "deal not checked".

Pinned in `backend/tests/test_top10_stage2_2026_12_25.py`.
