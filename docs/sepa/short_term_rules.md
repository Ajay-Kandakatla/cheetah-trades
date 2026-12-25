# SEPA Short Term — rules (generated)

**2026-12-24.** Generated from `backend/sepa/short_term/rules.py` by `scripts/sst_rules_doc.py`. Do not edit by hand: a test fails when this file is stale. Research only. Unmeasured. Not the strict 8/8 list. The live scanner, the live Cheat / High Tight Flag tabs and every trade path do not read these rules.

- Ruleset `sst-1.0.0`, effective 2026-12-24
- `rules_sha` `9f2ebe31be4adfd7253254ce6346f578f135914b8dabaecfb6a7950a2dc71c59` (the API reply and the MCP reply carry the same value)
- Labels: **BOOK** printed in a Minervini book (page and phrase pinned by a test) · **VIDEO** said in a Minervini video, read from auto-captions (wording and speaker to be confirmed by ear) · **HOUSE** a number the app already uses (pinned to its live source by a test) · **UNMEASURED** printed in no source; never tuned on today's names, tested only on unseen years.
- The 35-day average is our experimental metric, not a Minervini rule. A reclaim by itself is not a setup.

Screen order: `SST-5W` → `SST-MO` → `SST-PP` → `SST-CH-LOW` → `SST-CH-MID` → `SST-CH-HANDLE` → `SST-S1M` → `SST-S5M` → `SST-S5W` → `SST-BT`.

Legal states: sections 1–3 `buy_ready | ready | watch | forming`; sections 4 and 5 `pool` only. `none` and `unreadable` are never listed.

UNMEASURED numbers: 57.

## 5 completed weeks, tight — `SST-5W@1.0.0`

Section 1 · status `research_unmeasured` · dated 2026-12-24

Your research layer, not a Minervini scan. Five completed weeks with a small total range, ranges that shrink, volume drying up against the run-up before the window, an identifiable pivot (the window high) and stop (the window low), and renewed demand. Ready needs the first three parts; Buy-ready all four. A week counts only when it is over and every market day in it is stored and closed; the unfinished week is shown as developing and enters no measure. Needs price above a rising 200-day, or the new-listing exception. Second sort: total range in weekly ATR. The cut is a starting default, never fitted to today's names, and is tested on years not used to write it.

- Entry: Buy only above the window high, on at least the breakout volume floor (SST-STATE).
- Invalidation: A close under the window low before a cross; any trade at or under it after one.
- Do not require every bar to be smaller than the last; show the sequence.
- Plain % ranks sleepy large caps first; the second sort is total range in weekly ATR.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `weeks` | 5 | completed weeks | UNMEASURED | Ajay 2026-12-24: “5 completed weeks” |  |
| `atr_weeks` | 10 | weeks before the window | UNMEASURED |  | average weekly range, before the window |
| `total_range_max_pct` | 10 | % high to low | UNMEASURED | TLSW p.255: “doesn't correct the stock more than 10 percent” | a starting default; nearby cuts 8 / 12% only on 2003–2016 |
| `shrink_compare_weeks` | 2 | weeks at each end | UNMEASURED |  | shrinking = average range of the last two weeks under that of the first two |
| `vol_dry_max_mult` | 1 | × run-up volume per session | UNMEASURED |  | under 1× = dried up |
| `prior_windows_weeks` | 4 | weeks back | UNMEASURED |  | also check windows that ended 1 to 4 weeks ago, each only if it passed itself |

Sources:
- Ajay 2026-12-24: “Prioritize 5 completed weeks/monthly contractions with shrinking ranges” — the section and its order
- TTLAC p.140: “tight weekly closes over three to six weeks” — power-play context only
- TLSW p.203: “from one week to the next” — tight closes week to week, in general
- TLSW p.255: “doesn't correct the stock more than 10 percent” — the 10% is borrowed from here

## Completed months, tight — `SST-MO@1.0.0`

Section 1 · status `research_unmeasured` · dated 2026-12-24

Your research layer, not a Minervini scan; no monthly rule was found in either book. The last finished month's range is small against the widest of the five months before it; volume dries up against the run-up; the pivot and stop are the last finished month's high and low; renewed demand is a close above it on heavy volume. Ready needs the first three parts; Buy-ready all four. The unfinished month is developing and enters no measure.

- Entry: Buy only above the last finished month's high, on at least the breakout volume floor (SST-STATE).
- Invalidation: A close under that month's low before a cross; any trade at or under it after one.
- Search for the cross from the end of the last finished month.
- The earlier months it is compared with are read as windows too: a month that passed this cut is a pattern; one that missed it is history only, never the row's pivot [his answer 2026-12-24, 'Yes to #3'; his answer 1, 2026-12-24 late].
- An earlier break that failed inside the month's own sessions holds the row at Watch even when it broke before the month began; the failed break is kept under prior_breakouts (SST-STATE).

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `months_shown` | 6 | completed months | UNMEASURED |  | range of each shown |
| `range_window_months` | 3 | completed months | UNMEASURED |  | total range and spread of closes |
| `contraction_max_mult` | 0.6 | × widest prior month | UNMEASURED | `backend/sepa/vcp.py` · `depths[-1] <= depths[0] * 0.6` | a starting default; nearby cuts 0.5 / 0.7× only on 2003–2016 |
| `prior_months` | 5 | completed months | UNMEASURED |  | the months the last one is compared with |
| `vol_dry_max_mult` | 1 | × run-up volume per session | UNMEASURED |  | under 1× = dried up |

Sources:
- Ajay 2026-12-24: “Prioritize 5 completed weeks/monthly contractions with shrinking ranges” — the section and its order
- TLSW p.203: “from one week to the next” — tight closes, in general; no monthly rule

## Power Play (high tight flag), book version — `SST-PP@1.0.0`

Section 2 · status `original_with_house_numbers` · dated 2026-12-24

A run from the lowest low to a high at least double it in about eight weeks, on huge volume, usually after a quiet Stage 1. Then a flag after the high: three to six weeks (some after ten to twelve days), not deeper than about 20% (25% allowed with a tag), and either tight overall or showing volatility contraction. Buy above the flag high on expanding volume; the stop is the flag low. Earnings and a rising long-term trend are not asked for here, so template failures are shown, not used to drop the name. A stop more than 10% away keeps the row at Watch: no tighter stop is invented to get a name through.

- Entry: Buy only above the flag high on expanding volume (breakout floor: SST-STATE).
- Invalidation: The flag low (HOUSE, the same idea as the live power_play.py).
- Watch = run, flag length and depth pass. Ready / Buy-ready also need run volume, tight, dry-up and the row-state rules.
- Forming = run done, flag under 10 sessions.
- Power Play and VCP are two separate marks.
- The share of the run made in one session is shown as a fact: news runs are allowed by the book.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `run_min_gain_pct` | 100 | % low to high | BOOK | TLSW p.255: “100 percent or more in less than eight weeks” | measuring low to high is UNMEASURED; the close-to-close gain is printed beside it |
| `run_max_sessions` | 40 | sessions | BOOK | TLSW p.255: “in less than eight weeks” | exactly 40 passes and is tagged '40 = TTLAC; TLSW says under' |
| `run_vol_min_mult` | 1.5 | × the 50 sessions before the low | UNMEASURED |  | 'huge' has no number in the books; averaged over the whole run |
| `run_vol_prior_sessions` | 50 | sessions before the low | HOUSE | `backend/sepa/volume.py` · `vol_avg50 = v.rolling(50)` |  |
| `run_vol_first_sessions` | 5 | sessions | UNMEASURED |  | the move commences on huge volume: the first 5 sessions' ratio is printed |
| `flag_zone_pct` | 1 | % under the highest high | UNMEASURED |  | flag start = first session within 1% of the high; set after VRDN and BRBR were seen |
| `flag_window_sessions` | 31 | sessions | UNMEASURED |  | the 30-session maximum flag plus one |
| `flag_search_back_sessions` | 71 | sessions | UNMEASURED |  | 31 plus a 40-session run, only to count a too-long flag |
| `flag_min_sessions` | 15 | sessions | BOOK | TLSW p.255: “three to six weeks” |  |
| `flag_max_sessions` | 30 | sessions | BOOK | TLSW p.255: “three to six weeks” | over 30: flag_too_long, not a power play |
| `flag_early_min_sessions` | 10 | sessions | BOOK | TTLAC p.140: “after only 10 or 12 days” | TLSW says 12 days (p.255) |
| `depth_max_pct` | 20 | % high to low | BOOK | TTLAC p.140: “not correcting more than 20 percent” |  |
| `depth_tag_max_pct` | 25 | % high to low | BOOK | TLSW p.255: “not correcting more than 20 to 25 percent” | TTLAC allows it only for lower-priced names |
| `tight_max_pct` | 10 | % high to low | BOOK | TLSW p.255: “doesn't correct the stock more than 10 percent” |  |
| `flag_vol_max_mult` | 1 | × run volume per session | UNMEASURED |  | dry-up: flag volume under the run's |

Sources:
- TLSW p.255: “100 percent or more in less than eight weeks” — the run
- TLSW p.255: “commences on huge volume” — the run's volume
- TTLAC p.140: “100 percent or more within eight weeks” — the run (TTLAC wording)
- TTLAC p.140: “quiet in stage 1” — quiet before; a late-stage base usually does not qualify
- TTLAC p.116: “above the high of the pivot” — pivot = flag high, by the general rule
- V21 (IBD, 2021-04-21) 4:40–5:01 (video, Minervini): “they don't give the long-term trend time to turn up” — no rising long-term trend is required

## Low cheat — `SST-CH-LOW@1.0.0`

Section 3 · status `original_with_house_numbers` · dated 2026-12-24

A base: a high 3 to 45 weeks old, a decline of 15–50% after it (over 40% tagged deep, over 60% too deep), a prior advance of at least 25% in the 3–36 months before it, and price above a rising 200-day (new listings excepted, tagged). Price must rally up the right side, then pause in a range of at most 10% on lighter volume, with volatility contraction not 'no'. Buy above the pause high; the stop is the pause low. The pause's middle, within the whole base, names it: lower third Low cheat, middle third the classic cheat, upper third Handle. A pause that undercut an earlier low and recovered is tagged shakeout. Known miss: a pause that undercuts the base low moves the low and drops the name. Low cheat: the pause sits in the lower third. He calls it riskier and prefers it for larger names and some new listings.

- Entry: Buy only above the pause high.
- Invalidation: The pause low (HOUSE).
- Not a moving-average reclaim: that is Broken Trend (section 5).

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `base_lookback_sessions` | 252 | sessions | UNMEASURED |  | one trading year; the books' 45-week maximum fits inside it |
| `base_age_min_sessions` | 15 | sessions since the base high | BOOK | TLSW p.245: “as few as 3 weeks to as many as 45 weeks” |  |
| `base_age_max_sessions` | 225 | sessions since the base high | BOOK | TLSW p.245: “as few as 3 weeks to as many as 45 weeks” | most are 7–25 weeks (p.246) |
| `depth_min_pct` | 15 | % base high to low | BOOK | TLSW p.246: “varies from 15 or 20 percent” |  |
| `depth_deep_tag_pct` | 40 | % base high to low | BOOK | TLSW p.246: “35 or 40 percent in some cases” |  |
| `depth_max_pct` | 50 | % base high to low | BOOK | TLSW p.246: “as much as 50 percent” | refusing 50–60% is our reading |
| `depth_too_deep_pct` | 60 | % base high to low | BOOK | TLSW p.246: “in excess of 60 percent are too deep” |  |
| `prior_advance_min_pct` | 25 | % before the base high | BOOK | TLSW p.245: “at least 25 to 100 percent” |  |
| `prior_advance_min_months` | 3 | months before the base high | BOOK | TLSW p.245: “previous 3 to 36 months” |  |
| `prior_advance_max_months` | 36 | months before the base high | BOOK | TLSW p.245: “previous 3 to 36 months” | the store holds about 24 months; the window used is printed |
| `ipo_min_base_sessions` | 10 | sessions | BOOK | TTLAC p.135: “should be at least 10 days” | IPO price is not checked |
| `pause_range_max_pct` | 10 | % high to low | BOOK | TLSW p.246: “within 5 percent to 10 percent” |  |
| `pause_min_sessions` | 5 | sessions | UNMEASURED |  | the books say 'days or weeks' |
| `pause_max_sessions` | 25 | sessions | UNMEASURED |  | the books say 'days or weeks' |
| `pause_vol_max_mult` | 1 | × the rest of the base per session | UNMEASURED |  | lighter = under 1× |
| `rally_min_recovered_frac` | not picked | fraction of the decline | UNMEASURED |  | not picked (his call §9 #8: none / a quarter / a third). Until then a pause that starts the session after the base low is Watch, 'no rally off the low yet' |
| `zone_low_max_frac` | 0.3333 | fraction of the whole base | BOOK | TTLAC p.135: “lower third of the base” | using the middle of the pause is UNMEASURED |
| `zone_mid_max_frac` | 0.6667 | fraction of the whole base | BOOK | TLSW p.243: “upper third of the cup” | using the middle of the pause is UNMEASURED |

Sources:
- TLSW p.245: “upwardly trending 200-day moving average” — price above a rising 200-day
- TLSW p.246: “to one-half its previous decline” — the rally off the low before the pause
- TLSW p.246: “as it moves above the high of the pause” — pivot = the pause high
- TLSW p.246: “common for a cheat setup to develop during a general market correction” — why cheats are shown in a correction, as Watch
- TTLAC p.134: “creating a shakeout” — shakeout = optimum, a tag only
- VCH (IBD, 2021-02-01) 0:10–0:23 (video, Minervini): “lower one-third” — the thirds; the handle is the upper third

## Mid cheat (the classic cheat) — `SST-CH-MID@1.0.0`

Section 3 · status `original_with_house_numbers` · dated 2026-12-24

A base: a high 3 to 45 weeks old, a decline of 15–50% after it (over 40% tagged deep, over 60% too deep), a prior advance of at least 25% in the 3–36 months before it, and price above a rising 200-day (new listings excepted, tagged). Price must rally up the right side, then pause in a range of at most 10% on lighter volume, with volatility contraction not 'no'. Buy above the pause high; the stop is the pause low. The pause's middle, within the whole base, names it: lower third Low cheat, middle third the classic cheat, upper third Handle. A pause that undercut an earlier low and recovered is tagged shakeout. Known miss: a pause that undercuts the base low moves the low and drops the name. Mid cheat: the pause sits in the middle third.

- Entry: Buy only above the pause high.
- Invalidation: The pause low (HOUSE).
- Not a moving-average reclaim: that is Broken Trend (section 5).

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `base_lookback_sessions` | 252 | sessions | UNMEASURED |  | one trading year; the books' 45-week maximum fits inside it |
| `base_age_min_sessions` | 15 | sessions since the base high | BOOK | TLSW p.245: “as few as 3 weeks to as many as 45 weeks” |  |
| `base_age_max_sessions` | 225 | sessions since the base high | BOOK | TLSW p.245: “as few as 3 weeks to as many as 45 weeks” | most are 7–25 weeks (p.246) |
| `depth_min_pct` | 15 | % base high to low | BOOK | TLSW p.246: “varies from 15 or 20 percent” |  |
| `depth_deep_tag_pct` | 40 | % base high to low | BOOK | TLSW p.246: “35 or 40 percent in some cases” |  |
| `depth_max_pct` | 50 | % base high to low | BOOK | TLSW p.246: “as much as 50 percent” | refusing 50–60% is our reading |
| `depth_too_deep_pct` | 60 | % base high to low | BOOK | TLSW p.246: “in excess of 60 percent are too deep” |  |
| `prior_advance_min_pct` | 25 | % before the base high | BOOK | TLSW p.245: “at least 25 to 100 percent” |  |
| `prior_advance_min_months` | 3 | months before the base high | BOOK | TLSW p.245: “previous 3 to 36 months” |  |
| `prior_advance_max_months` | 36 | months before the base high | BOOK | TLSW p.245: “previous 3 to 36 months” | the store holds about 24 months; the window used is printed |
| `ipo_min_base_sessions` | 10 | sessions | BOOK | TTLAC p.135: “should be at least 10 days” | IPO price is not checked |
| `pause_range_max_pct` | 10 | % high to low | BOOK | TLSW p.246: “within 5 percent to 10 percent” |  |
| `pause_min_sessions` | 5 | sessions | UNMEASURED |  | the books say 'days or weeks' |
| `pause_max_sessions` | 25 | sessions | UNMEASURED |  | the books say 'days or weeks' |
| `pause_vol_max_mult` | 1 | × the rest of the base per session | UNMEASURED |  | lighter = under 1× |
| `rally_min_recovered_frac` | not picked | fraction of the decline | UNMEASURED |  | not picked (his call §9 #8: none / a quarter / a third). Until then a pause that starts the session after the base low is Watch, 'no rally off the low yet' |
| `zone_low_max_frac` | 0.3333 | fraction of the whole base | BOOK | TTLAC p.135: “lower third of the base” | using the middle of the pause is UNMEASURED |
| `zone_mid_max_frac` | 0.6667 | fraction of the whole base | BOOK | TLSW p.243: “upper third of the cup” | using the middle of the pause is UNMEASURED |

Sources:
- TLSW p.245: “upwardly trending 200-day moving average” — price above a rising 200-day
- TLSW p.246: “to one-half its previous decline” — the rally off the low before the pause
- TLSW p.246: “as it moves above the high of the pause” — pivot = the pause high
- TLSW p.246: “common for a cheat setup to develop during a general market correction” — why cheats are shown in a correction, as Watch
- TTLAC p.134: “creating a shakeout” — shakeout = optimum, a tag only
- VCH (IBD, 2021-02-01) 0:10–0:23 (video, Minervini): “lower one-third” — the thirds; the handle is the upper third

## Handle (the app's 'High cheat') — `SST-CH-HANDLE@1.0.0`

Section 3 · status `original_with_house_numbers` · dated 2026-12-24

A base: a high 3 to 45 weeks old, a decline of 15–50% after it (over 40% tagged deep, over 60% too deep), a prior advance of at least 25% in the 3–36 months before it, and price above a rising 200-day (new listings excepted, tagged). Price must rally up the right side, then pause in a range of at most 10% on lighter volume, with volatility contraction not 'no'. Buy above the pause high; the stop is the pause low. The pause's middle, within the whole base, names it: lower third Low cheat, middle third the classic cheat, upper third Handle. A pause that undercut an earlier low and recovered is tagged shakeout. Known miss: a pause that undercuts the base low moves the low and drops the name. Handle: the pause sits in the upper third. 'High cheat' is not a book term; the upper third is the handle.

- Entry: Buy only above the pause high.
- Invalidation: The pause low (HOUSE).
- Not a moving-average reclaim: that is Broken Trend (section 5).

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `base_lookback_sessions` | 252 | sessions | UNMEASURED |  | one trading year; the books' 45-week maximum fits inside it |
| `base_age_min_sessions` | 15 | sessions since the base high | BOOK | TLSW p.245: “as few as 3 weeks to as many as 45 weeks” |  |
| `base_age_max_sessions` | 225 | sessions since the base high | BOOK | TLSW p.245: “as few as 3 weeks to as many as 45 weeks” | most are 7–25 weeks (p.246) |
| `depth_min_pct` | 15 | % base high to low | BOOK | TLSW p.246: “varies from 15 or 20 percent” |  |
| `depth_deep_tag_pct` | 40 | % base high to low | BOOK | TLSW p.246: “35 or 40 percent in some cases” |  |
| `depth_max_pct` | 50 | % base high to low | BOOK | TLSW p.246: “as much as 50 percent” | refusing 50–60% is our reading |
| `depth_too_deep_pct` | 60 | % base high to low | BOOK | TLSW p.246: “in excess of 60 percent are too deep” |  |
| `prior_advance_min_pct` | 25 | % before the base high | BOOK | TLSW p.245: “at least 25 to 100 percent” |  |
| `prior_advance_min_months` | 3 | months before the base high | BOOK | TLSW p.245: “previous 3 to 36 months” |  |
| `prior_advance_max_months` | 36 | months before the base high | BOOK | TLSW p.245: “previous 3 to 36 months” | the store holds about 24 months; the window used is printed |
| `ipo_min_base_sessions` | 10 | sessions | BOOK | TTLAC p.135: “should be at least 10 days” | IPO price is not checked |
| `pause_range_max_pct` | 10 | % high to low | BOOK | TLSW p.246: “within 5 percent to 10 percent” |  |
| `pause_min_sessions` | 5 | sessions | UNMEASURED |  | the books say 'days or weeks' |
| `pause_max_sessions` | 25 | sessions | UNMEASURED |  | the books say 'days or weeks' |
| `pause_vol_max_mult` | 1 | × the rest of the base per session | UNMEASURED |  | lighter = under 1× |
| `rally_min_recovered_frac` | not picked | fraction of the decline | UNMEASURED |  | not picked (his call §9 #8: none / a quarter / a third). Until then a pause that starts the session after the base low is Watch, 'no rally off the low yet' |
| `zone_low_max_frac` | 0.3333 | fraction of the whole base | BOOK | TTLAC p.135: “lower third of the base” | using the middle of the pause is UNMEASURED |
| `zone_mid_max_frac` | 0.6667 | fraction of the whole base | BOOK | TLSW p.243: “upper third of the cup” | using the middle of the pause is UNMEASURED |

Sources:
- TLSW p.245: “upwardly trending 200-day moving average” — price above a rising 200-day
- TLSW p.246: “to one-half its previous decline” — the rally off the low before the pause
- TLSW p.246: “as it moves above the high of the pause” — pivot = the pause high
- TLSW p.246: “common for a cheat setup to develop during a general market correction” — why cheats are shown in a correction, as Watch
- TTLAC p.134: “creating a shakeout” — shakeout = optimum, a tag only
- VCH (IBD, 2021-02-01) 0:10–0:23 (video, Minervini): “lower one-third” — the thirds; the handle is the upper third

## 1-month screen (early turns) — `SST-S1M@1.0.0`

Section 4 · status `original` · dated 2026-12-24

'1-month' says how long the 200-day has been rising, not a base width. Here: the strict 8/8, with the 200-day higher than one month ago but not higher than five months ago (or that read unknown). For early turns and power plays. He would probably wait for another base on an early turn. A pool: no pivot of its own; the row links to its pattern in sections 1–3.

- Both reads compare two points (SST-STATE ma200_rise_sessions, ma200_5mo_sessions); they do not prove the average rose all the way.
- A subset of 8/8, labelled so.

Sources:
- V21 (IBD, 2021-04-21) 2:08–2:13 (video, IBD presenter): “it's from one to four” — one to four months
- V21 (IBD, 2021-04-21) 4:26–5:07 (video, Minervini): “to be able to spot the power play type” — what the 1-month screen is for
- V21 (IBD, 2021-04-21) 0:33–0:45 (video, Minervini): “wait until this might form even another” — an early turn: probably wait for another base

## 5-month screen (his main list) — `SST-S5M@1.0.0`

Section 4 · status `original` · dated 2026-12-24

The strict 8/8 with the 200-day higher than five months ago. Said as 'higher than 5 months ago', not 'rising for 5 months'. He says nearly everything he trades meets it. A pool.

- A subset of 8/8, labelled so. Unknown under SST-STATE five_month_min_bars.

Sources:
- V21 (IBD, 2021-04-21) 1:11–1:17 (video, IBD presenter): “trending for five months up” — what '5-month' means
- V21 (IBD, 2021-04-21) 4:19–4:25 (video, Minervini): “will meet that five month criteria” — 95–98% of what he trades

## 5-month wide screen (cheats, mostly low cheats) — `SST-S5W@1.0.0`

Section 4 · status `original` · dated 2026-12-24

The 5-month screen with two rules removed: RS 70 or more, and price above the 50-day. Price stays no more than about 8–10% under the 50-day. Keeping the other rules, 50 over 150 over 200 included, is our inference. By default only names not already in 8/8 are shown, with a count of the rest. A pool.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `below_ma50_max_pct` | 10 | % under the 50-day | VIDEO | V21 (IBD, 2021-04-21) 3:58–4:15 (video, Minervini): “no more than eight or ten percent below” |  |
| `below_ma50_tag_pct` | 8 | % under the 50-day | VIDEO | V21 (IBD, 2021-04-21) 3:58–4:15 (video, Minervini): “no more than eight or ten percent below” |  |

Sources:
- V21 (IBD, 2021-04-21) 3:22–3:37 (video, IBD presenter): “we removed the relative” — the two removals
- V21 (IBD, 2021-04-21) 3:58–4:15 (video, Minervini): “no more than eight or ten percent below” — the distance under the 50-day

## Broken Trend Recovery (research pool) — `SST-BT@1.0.0`

Section 5 · status `research_unmeasured` · dated 2026-12-24

A close back above the 35-day or the 50-day average after a broken trend, sorted by where it came from. The 35-day average is our experimental metric, not a Minervini rule. A reclaim is not a setup. It needs a pivot and a stop: a name here reaches Ready or Buy-ready only through its own row in sections 1–3. RS 70 is not applied here; RS is printed and sorted on.

- State pool: never Watch, Ready or Buy-ready.
- Fixed line on the section: 'A reclaim is not a setup. It needs a pivot and a stop.'
- All pivots and stops here are titled 'Base levels, not an entry'.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `ma_fast_sessions` | 35 | sessions | UNMEASURED |  | ours, not Minervini's |
| `ma_slow_sessions` | 50 | sessions | UNMEASURED |  | the reclaim rule on it is ours |
| `ma_set_sessions` | 35 / 50 / 150 / 200 | sessions | UNMEASURED |  | averages served with slopes |
| `min_bars` | 221 | bars | HOUSE | `backend/sepa/stage_turn.py` · `STAGE_MIN_BARS` |  |
| `reclaim_window_chips` | 1 / 3 / 5 / 10 | sessions | UNMEASURED |  | W, a display chip |
| `reclaim_window_open` | 5 | sessions | UNMEASURED |  | Golden Cross's window; a study must freeze W |
| `origin_window_chips` | 5 / 10 / 20 / 40 | sessions | UNMEASURED |  | L, a display chip |
| `origin_window_open` | 20 | sessions | UNMEASURED |  | BT's count table; a study must freeze L |
| `upcross_window_sessions` | 60 | sessions | UNMEASURED |  | a display window that exposes chop |
| `slope_sessions` | 5 / 20 | sessions | UNMEASURED |  | mean daily % slope windows |
| `ma200_fall_sessions` | 20 | sessions back | UNMEASURED |  | section 1 fires if this OR the code's 21-session read says falling |
| `rel_vol_sessions` | 50 | sessions before | UNMEASURED |  | reclaim-day and last-day relative volume |
| `px_dp` | 4 | decimals | HOUSE | `backend/chart_maps/golden_cross_tab.py` · `PX_DP` |  |
| `full_fetch_stamp_hours` | 2 / 4 / 5 | stamp hour | HOUSE | `backend/sepa/prices.py` · `_stored_day docstring: 02:00 / 04:00 / 05:00 (full fetch)` |  |

Sources:
- Ajay 2026-12-24: “Keep 35 MA as our experimental metric, not a Minervini rule” — the 35-day is ours
- Ajay 2026-12-24: “A reclaim by itself is not a setup” — a pool, never a buy state

## Price-pinned (pending cash deal) — `SST-F1@1.0.0`

Section filters · status `house` · dated 2026-12-24 · applies to `SST-5W`, `SST-MO`, `SST-PP`, `SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`, `SST-S1M`, `SST-S5M`, `SST-S5W`, `SST-BT`

Never Ready or Buy-ready while a dated filing shows the name is the target of a pending deal: cash, stock, or mixed cash and stock, whatever the price does. A pending cash deal is hidden by default; with the switch off it shows in Watch, never higher. A stock or mixed deal always shows in Watch with its reason. A contested deal or one trading above its terms has its own count and is never called pinned. A deal form with terms not read reads 'cash deal not confirmed'. A deal counts only from its SEC acceptance time. A name whose deal status nobody has checked is never Ready or Buy-ready either: it waits in the 'Needs a deal check' fold, never in the top list. A tripwire catches new deals that are not on file yet: a flat range is a hint, not proof, and it is a separate tag.

- Strict 8/8 is not changed: a warning chip only, joined in the browser. The template, is_candidate, lists and counts stay byte-identical.
- A terminated deal is eligible again from that filing; the deal-gap day may not supply a power-play run.
- The deal status is read when the list is served (live: at each request, not when the list was built), or at the list's day (23:59:59 ET) when the list is fixed to a past day, and never from a price: clear_reviewed (a dated no-deal review, or the name is the acquirer: a note only), pending_target (cash, stock, mixed, or terms not read), completed, terminated, not_checked. A filing accepted after that moment is not seen (sepa/deal_status.py, shared with Dual Momentum and Antonacci).
- 2026-12-25: a dated no-deal review clears a row only when it is dated on or after the day the row's current pivot was set; an older review, or a row with no pivot date (the power-play and cheat rows store none), reads 'deal not checked' and names the review day. A cleared row reads 'no deal found as of' the review day. No expiry is set.
- Skipping the last month is not a fix for an outstanding merger [his answer 4, 2026-12-24]: the deal record decides, not a momentum window.
- Seen 2026-12-24: MOD (Samsung, $267.35 cash, SEC acceptance 2026-12-09 09:17 ET) and CART (DoorDash, $65.00 mixed, at least 75% cash, 2026-10-29 07:21 ET) read 'only the market blocks this' with no deal on file; both are now on file and blocked.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `tripwire_a_sessions` | 15 | sessions | UNMEASURED |  | (a) the last 15 sessions' high-low range |
| `tripwire_a_range_max_pct` | 2 | % | UNMEASURED |  | (a) under this = looks price-pinned |
| `tripwire_b_lookback_sessions` | 71 | sessions | UNMEASURED |  | (b) the largest one-day jump of the last 71 sessions |
| `tripwire_b_min_sessions` | 5 | sessions after the jump | UNMEASURED |  | (b) applies from 5 on |
| `tripwire_b_range_max_pct` | 2 | % | UNMEASURED |  | (b) range since the session after the jump |

Sources:
- Ajay 2026-12-24: “Exclude confirmed cash-deal-pinned stocks from trade-ready lists” — never Ready or Buy-ready
- Ajay 2026-12-24: “unknown deal status belongs in Needs a Deal Check, never top card” — a name not checked is never Ready or Buy-ready; pending targets of any kind are blocked

## No chasing — `SST-F2@1.0.0`

Section filters · status `original_with_house_numbers` · dated 2026-12-24 · applies to `SST-5W`, `SST-MO`, `SST-PP`, `SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`

Over 3% above the pivot, or more than a third of the risk above it, moves the row to Watch with the extension in % and in R. The 3% is provisional. Even 1% can be too much for a tight stop. The switch can only fold these rows away; it never makes one Buy-ready.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `buy_max_ext_pct` | 3 | % above the pivot | HOUSE | `backend/sepa/scanner.py` · `BUYABLE_MAX_EXT_PCT` |  |
| `ext_max_r` | 0.33 | R above the pivot | UNMEASURED |  | (last close − pivot) ÷ (pivot − stop); a starting value |

Sources:
- TLSW p.224: “more than a few percentage points” — the book gives no number
- TTLAC p.116: “more than a few percentage points” — the same rule in TTLAC
- Ajay 2026-12-24: “Keep the 3% chase ceiling provisionally, but also cap extension and spread in R” — 3% plus the R cap

## RS 70 or more — `SST-F3@1.0.0`

Section filters · status `original` · dated 2026-12-24 · applies to `SST-5W`, `SST-MO`, `SST-PP`, `SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`, `SST-S1M`, `SST-S5M`

Trend Template criterion 8, the scan's own RS rank; rows sort by RS. Relaxed only in Broken Trend and the 5-month wide screen. With the switch off a name keeps its own state and carries a tag. RS unknown is shown, tagged and counted, never a fail.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `rs_min` | 70 | RS rank | BOOK | TLSW p.79: “no less than 70” |  |

Sources:
- TLSW p.79: “no less than 70” — RS rank floor
- Ajay 2026-12-24: “Relax RS ≥70 only in Broken Trend and wide-cheat research” — where it is relaxed

## Falling 200-day — `SST-F4@1.0.0`

Section filters · status `house` · dated 2026-12-24 · applies to `SST-5W`, `SST-MO`, `SST-PP`, `SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`

Price under a 200-day that is lower than 21 sessions ago → Watch with the reason. A name above a falling 200-day gets a tag only ('200-day still falling').

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `ma200_fall_sessions` | 21 | sessions back | HOUSE | `backend/sepa/trend_template.py` · `ma200.iloc[-22]` |  |

Sources:
- TLSW p.79: “trending up for at least 1 month” — the 200-day criterion

## Liquidity — `SST-F5@1.0.0`

Section filters · status `house` · dated 2026-12-24 · applies to `SST-5W`, `SST-MO`, `SST-PP`, `SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`, `SST-S1M`, `SST-S5M`, `SST-S5W`, `SST-BT`

The SEPA liquidity check exactly as today: the 50-day average dollar volume against the house floor. His price and market-cap floors stay off. A short history (under 50 bars) reads unknown, never illiquid.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `min_dollar_vol` | 20,000,000 | $ a day | HOUSE | `backend/sepa/adr.py` · `liquidity_check(min_dollar_vol=…)` |  |
| `period_sessions` | 50 | sessions | HOUSE | `backend/sepa/adr.py` · `liquidity_check(period=…)` |  |

Sources:
- `backend/sepa/adr.py` · `liquidity_check` — the one floor

## Risk at the entry — `SST-F6@1.0.0`

Section filters · status `original_with_house_numbers` · dated 2026-12-24 · applies to `SST-5W`, `SST-MO`, `SST-PP`, `SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`

A stop more than 10% away, or a bid-ask spread wider than a tenth of the risk, keeps the row at Watch. No switch. Stop distance = (entry − stop) ÷ entry, entry being the pivot before a break and the last close after one; exactly 10% passes. A missing stop, or one not below the pivot, can never be Ready. This build reads no bid/ask: spread shows 'not checked', which is not a pass, and the row prints the widest spread to accept in dollars.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `stop_max_pct` | 10 | % from the entry | BOOK | TLSW p.276: “no more than 10 percent on the downside” | also TLSW p.301 |
| `spread_max_r` | 0.1 | R | UNMEASURED |  | spread ÷ (pivot − stop); a starting value |

Sources:
- TLSW p.276: “no more than 10 percent on the downside” — absolute maximum loss
- Ajay 2026-12-24: “Block >10% stop distance from Ready/Buy-ready” — blocking the list on it

## Market in correction: Watch only — `SST-REGIME@1.0.0`

Section regime · status `house` · dated 2026-12-24 · applies to `SST-5W`, `SST-MO`, `SST-PP`, `SST-CH-LOW`, `SST-CH-MID`, `SST-CH-HANDLE`

Read from the same function the live setup tabs use, never a copy. While the market is in correction, sections 1–3 stay visible and no row is above Watch, under a banner; the row says 'only the market blocks this' when nothing else does, so early leaders can be found. The live tabs keep their own sit-out rule. Whether six distribution days is a good line is not assumed: it is measured (§6.1). Unknown → nothing capped, banner 'market state unknown'.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `correction_dist_days` | 6 | SPY distribution days | HOUSE | `backend/sepa/market_regime.py` · `_label_from_score: dist_count >= 6` |  |
| `correction_score_below` | 40 | composite score | HOUSE | `backend/sepa/market_regime.py` · `_label_from_score: score < 40` |  |
| `cache_minutes` | 15 | minutes | HOUSE | `backend/sepa/market_regime.py` · `_CACHE_TTL_SEC` |  |

Sources:
- Ajay 2026-12-24: “Show cheats in corrections as Watch only” — the cap
- Ajay 2026-12-24: “Measure regime effects rather than assume six SPY distribution days is optimal” — measured, not assumed
- TTLAC p.133: “common for a cheat setup to develop during a general” — cheats form in corrections

## Row states and the trigger — `SST-STATE@1.0.0`

Section states · status `house` · dated 2026-12-24

Buy-ready means the break already happened: the first close above the pivot was at most a few sessions ago, it was never lost, the close is not extended, the stop is close enough and breakout volume was heavy. Ready means the pattern is complete and price sits just under a pivot it has never crossed; the row says to buy only above the pivot. Watch means the pattern is there but something is missing or blocks it, and the row prints why. Forming is a counted fold that is not a pattern yet. Closed bars only. The earliest cross wins and its pivot is frozen while it holds; an earlier break that failed is kept apart as history and the row is the fresh read. Every section hands the cross read its earlier patterns too (the look-back days, the earlier 5-week windows, and the earlier months), so an earlier failed break holds a fresh pattern that started on or before it; a monthly pattern also holds one that failed inside its own sessions. Each state is ranked on its own: RS, then distance to the pivot, then symbol. No combined score.

- Closed bars only: an after-close list; it does not follow live prices.
- Break on light volume → Watch 'light volume'. Volume unknown (half day, zero volume) → Watch 'breakout volume unknown'. Never counted as a failed breakout.
- Cross states: not_crossed, touched, crossed, crossed_and_lost, stop_broken (stop_broken outranks the others). The earliest cross wins; a new pattern whose pause starts after that cross is judged alone.
- Earlier failed breakouts [his answer 2026-12-24 evening: 'retain earlier failed breakouts separately from fresh setups']: an earlier window whose break closed back under its pivot or hit its stop is listed on the row under prior_breakouts (history only) and never sets the state. A window that started on or before that failed break (wherever it ended) still holds it and is never above Watch: 'holds the breakout of DATE that failed on DATE'; only a pattern that starts after the failed break is a fresh setup. This holds behind an older cross that still holds too, and for a window that has crossed since (its break came after the failed one). One exception: a break that fails AFTER the window's own cross, while that cross still holds, does not hold it; the row stays crossed with no history from it (PGR 2025-05-01).
- Monthly [his answer 2026-12-24 to HIS CALL #15, 'Yes to #3'; his answer 1, 2026-12-24 late: 'hold Watch when an earlier breakout fails inside the candidate month's actual base window, even if the breakout began before it. Preserve the earlier failed event; a genuinely fresh base starting after failure may independently qualify']: the earlier months the last finished month is compared with are handed to the same cross read. A month that passed the monthly cut against its own earlier months is a pattern and may be the row; a month that missed the cut is read for its break as history only and is never the row's pivot. A monthly pattern holds the row at Watch when an earlier month's pivot broke on or after its start and has since failed, or when that break FAILED inside the pattern's own sessions even though it broke before them; the failed break stays in prior_breakouts. A break that closed back under and then above again still failed on that day. A break that failed before the month began is history only, and a month that starts after the failure stands alone. An earlier month's cross that still holds is the row (crossed, no fresh setup). Seen: SPY 2026-09-10 → 09-16 were Ready on the 779.37 pivot; BMBL 2026-12-24 was Ready on November's 6.04 pivot while October's 6.00 high broke on 11-12 and closed back under on 11-13. Other sections keep the shared rule: there the date that counts is the break.
- Each ticker opens the same SEPA detail page as the strict list [his ask 2026-12-24: 'for short term tab can you add SEPA detail navigation for the tickers please']. Every name here comes from the latest scan, so the page shows that scan's row; a name the scan no longer holds is analysed on demand by the detail page and written into the scan file (the page's own behaviour, unchanged).

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `recent_breakout_max_sessions` | 5 | sessions | HOUSE | `frontend/src/lib/pivotTiming.ts` · `RECENT_BREAKOUT_MAX_DAYS` |  |
| `ready_window_pct` | 5 | % under the pivot | HOUSE | `frontend/src/lib/pivotTiming.ts` · `NEAR_PIVOT_PCT` |  |
| `breakout_vol_mult` | 1.5 | × prior average volume | HOUSE | `backend/sepa/volume.py` · `breakout_points: v > 1.5 * vol_avg50` |  |
| `breakout_vol_avg_sessions` | 50 | sessions | HOUSE | `backend/sepa/volume.py` · `breakout_points: vol_avg50 = v.rolling(50)` |  |
| `cross_lookback_sessions` | 25 | sessions | UNMEASURED |  | re-run the detector with the pattern ending on each of the last 25 sessions |
| `ma_short_sessions` | 50 | sessions | HOUSE | `backend/sepa/trend_template.py` · `close.rolling(50)` |  |
| `ma_mid_sessions` | 150 | sessions | HOUSE | `backend/sepa/trend_template.py` · `close.rolling(150)` |  |
| `ma_long_sessions` | 200 | sessions | HOUSE | `backend/sepa/trend_template.py` · `close.rolling(200)` |  |
| `ma200_rise_sessions` | 21 | sessions back | HOUSE | `backend/sepa/trend_template.py` · `ma200.iloc[-22]` |  |
| `ma200_5mo_sessions` | 109 | sessions back | HOUSE | `backend/sepa/trend_template.py` · `ma200.iloc[-110]` |  |
| `template_min_bars` | 220 | bars | HOUSE | `backend/sepa/trend_template.py` · `len(df) < 220` |  |
| `five_month_min_bars` | 309 | bars | HOUSE | `backend/sepa/trend_template.py` · `rolling(200) + iloc[-110]` | derived: ma_long_sessions + ma200_5mo_sessions |
| `earnings_block_days` | 3 | days | HOUSE | `backend/sepa/entry_exit.py` · `PREEARNINGS_BLOCK_DAYS` |  |
| `split_cliff_ratio` | 5 | × one-day jump | HOUSE | `backend/sepa/prices.py` · `_SCALE_GLITCH_RATIO` |  |
| `split_flag_up_ratio` | 1.9 | × one-day jump | UNMEASURED |  | a one-day jump over this with no split on file: 'possible split', not Buy-ready |
| `split_flag_down_ratio` | 0.55 | × one-day jump | UNMEASURED |  | a one-day drop under this with no split on file: 'possible split' |

Sources:
- TLSW p.229: “let the stock break above the pivot and prove itself” — wait for the break before buying; Ready is never called Buy-ready
- TLSW p.203: “moves above the pivot point on expanding volume” — renewed demand = a break on expanding volume

## The contraction read (shared by Power Play and Cheats) — `SST-CONTRACTION@1.0.0`

Section contraction · status `research_unmeasured` · dated 2026-12-24

Pullbacks inside the base are listed from closing swings (the highest or lowest close of five sessions each side, the live VCP rule). From the deepest one on there must be at least two, each no larger than the one before. The pause's own range is not one of them. Yes, no or unknown: unknown (too few bars, or no swing yet) is a tag, never a fail. How we read it is ours; that it is required is his.

- vcp.detect cannot do this job: it returns nothing under 335 bars and adds the app's own 40% depth limit. Its answer is printed beside ours as 'live scan's VCP'.

| Parameter | Value | Unit | Label | Source | Note |
|---|---|---|---|---|---|
| `swing_sessions` | 5 | sessions each side | UNMEASURED | `backend/sepa/vcp.py` · `_find_swings(window=5)` | the read itself is ours (§9 #8) |
| `min_bars` | 11 | bars | UNMEASURED |  | fewer → unknown, never a fail |
| `min_pullbacks` | 2 | pullbacks | UNMEASURED |  | from the deepest one on |
| `tolerance_pct` | 0 | % | UNMEASURED |  | no tolerance: each pullback no larger than the one before |

Sources:
- TLSW p.254: “display vcp characteristics” — a power play must show VCP characteristics
- TTLAC p.140: “the same vcp characteristics” — required in every setup, power play included
- VCH (IBD, 2021-02-01) 1:09–1:32 (video, Minervini): “it has to have vcp characteristics” — the cheat must show volatility contraction
