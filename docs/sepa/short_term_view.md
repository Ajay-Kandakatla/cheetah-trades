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
