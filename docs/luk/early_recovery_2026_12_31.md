# Luk Under Cut — Early recovery (unmeasured)
Route: /chart-maps?tab=luk&sub=undercut&uc_read=early_recovery, owner only.
A separate read-only screen and bounded child process; no existing Luk intraday
classifier, alert, cron, brokerage, ORH or A+ change. No deployment in this branch.

The existing active stock/ADRC reference must be complete and dated; no narrower
silent fallback. All eligible symbols are attempted from saved daily price
cache in batches, with missing/invalid sessions, split-scale issues and read counts
reported. No provider requests, Mongo writes or scan ingestion. One child
per API process, 240-second timeout, one daily result, retry backoff on failure.
No guarantee of complete historical reference or real-time latency.
Leading/mediocre is a **display** filter, not scan scope or entry condition; include
lagging/unknown under All sectors. Beta is computed before the daily signal date
vs cached SPY using the house beta formula and category union over this rated
active-stock roster. It is not necessarily identical to the narrower High Beta
board membership; high-beta-only is optional and cannot make an entry.

Research parameters in frozen dataclass Rules (not established trader rules):
- 2 left/2 right completed bars for strict swing low; known at close of right wing.
  Pivot must be known strictly before sweep and within preceding 60 sessions.
  Alternately prior close EMA9/21/50 defines its next-session level.
- Sweep within last 25 completed sessions, prior close at/above level and low
  below. Reclaim by a close above within 5 sessions. Hold subsequent closes above
  and do not retest sweep low. An immediate next-session repeat sweep that
  closes above retains the earlier reclaim date; a later fresh sweep may replace
  it. Multiple independent levels retained, not multiple independent trade votes.
- All three 5-session EMA slopes >0, last close above all three; no stack rule.
  Maximum-minus-minimum EMA spread as percentage of close (existing house
  definition); a minimum ≤2% in latest 5 sessions, current spread ≤3%, prior
  peak larger. Latest bar may expand after compression; reclaim must be no
  later than the minimum spread date. No tuned edge claimed.
- Chart up to 252 stored completed sessions, 9/21/50 EMA and dated sweep/reclaim
  markers; lines are current visual references and never imply prior knowledge.

SNOW empirical check: local saved nominal-day parquet through Dec29 plus direct
Alpaca SIP split-adjusted Dec30 completed daily O308.82 H317.99 L304.455 C306.89
V2,743,845; no developing Dec31 used. Qualifies as early expansion: EMA9 297.82,
21 292.76, 50 295.57 (mixed stack 9>50>21), five-session change +3.15%, +1.85%,
+0.42%, spread 1.648%, minimum 1.384% Dec29. Known Nov17 263.84 pivot (confirmed
Nov19) swept Dec11 low262.36 and closed265; higher Dec4 279.25 pivot (known
Dec8) recovered Dec15, Dec16 close held. This is an independently reproduced
example, not a backtest. Synthetic fixture reproduces geometry but not exact earlier
historical EMA values. Live cache coverage and runtime not yet validated.
