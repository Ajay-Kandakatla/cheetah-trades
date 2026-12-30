# Breakout Breadth — methodology

Requested by Ajay 2026-07-10: *"we need at least a few breakouts in a day for
the best entry and gauge the market — lmk if I am going against Minervini."*
Book check (brain RAG, both books) said: **aligned as a market gauge, against
the book as an entry gate** — so this feature reads the market and guides
**exposure only**. His explicit constraint: "don't do anything against
Minervini, do per him."

Module: `backend/sepa/breakout_breadth.py` · UI: Breakouts page strip ·
Endpoint: `GET /sepa/breakout-breadth` · Cron: 17:12 ET weekdays.

## Book anchors (retrieved verbatim from the brain RAG 2026-07-10)

| Claim | Cite |
|---|---|
| Expanding waves of breakouts = strength | TLSW p.164 "multiple waves of stocks emerging into new high ground"; TTLAC §7 (p.131) "your list of leaders expands… a sign of strength" |
| Failing breakouts = hostile tape | TLSW p.303 "getting stopped out… the general market environment is hostile"; TTLAC §6 (p.117) "Rarely does a correct pivot point fail… in a healthy market"; TTLAC §1 (p.37) failed follow-through = "a major sell signal" |
| Breadth governs EXPOSURE, stepped up on wins | TLSW p.307 "pilot buys… require that at least a few trades work out"; TTLAC §5 (p.91-92) "On the heels of each win, I double my position size" |
| Never an entry gate | TLSW p.165 "if you concentrate on the general market solely for timing your individual stock purchases, you're likely to miss many of the really great selections"; TTLAC §7 (p.131) "buy in order of breakout"; §7 (p.124) lone leader without confirming names is "normal" |

**No passage in either book gates an entry on a same-day breakout count** —
searched explicitly; the confirmation Minervini describes accrues via the
leader list and your own positions over days, not a daily quota.

## What is computed

- **Count** — distinct symbols per **exchange session** with the scanner's
  volume-confirmed breakout flag (`volume.days_since_breakout == 0`; detection
  itself is close > 21-bar high on >1.5× 50-day volume, book p.203). How a flag
  gets its session: "Event dates" below.
  Volume here is the **whole day's shares, pre-market and after-hours included.
  It is not regular-hours volume.**
- **Grade** (once the window completes, vs daily closes):
  - `failed` — any close back **below the level it broke**
    (`volume.recent_high`) — the §6 p.117 / §1 p.37 failure signature
  - `followed_through` — no undercut AND the window-end close is above the
    breakout-day close (§1 p.29 "multiple days of followthrough action")
  - `stalled` — held the level, went nowhere
- **Read** — `exposure_read(today, avg10, failure_rate, graded_n)`:
  HOSTILE / EXPANDING / HEALTHY / MIXED, each with guidance text quoting its
  book anchor. HOSTILE requires ≥5 graded breakouts (no p.303 calls off two
  data points).

## Event dates (2026-12-26)

**What was wrong.** The count used the date of the scan. The 09:01 scan and
every weekend scan still flag the session before, so one Friday breakout was
counted on Friday, Saturday, Sunday and Monday. The grade looked up the
breakout day in raw 02:00 UTC stamps and took the bar **before** it: a 12-18
breakout (95 → 110, then 114 on 12-24) was graded +20% over a window that was
not finished.

**Now:**

1. **Session of a flag.** From 09:30 ET on a market day: that day. Before the
   open, at the weekend, on a holiday: the session before. The scan row does
   not say which bar it read, so step 2 checks it.
2. **Proof.** An event needs a scan made after that session closed (16:00 ET,
   13:00 on a half day) whose close equals the stored closed bar of that exact
   date, at the 2 decimals the scan keeps. That close must also be above the
   stored close of the bar before it: the scanner's own rule is a close above
   the prior 21, so a close at or below the last one was read against a stale
   bar, and the same breakout would count twice. Else it is counted apart:
   `in_session_only` (only unfinished bars showed it), `unconfirmed.no_bar`
   (the stored prices were read and hold no bar that day, for example an
   acquired name), `unconfirmed.close_differs`, `unconfirmed.not_new_high`, or
   `unconfirmed.not_read` (the name's stored prices are absent or refused, or
   its close that day or on the bar before is not a price; see 7).
   A scan stamp with no readable date, infinity included, is an undated flag.
3. **Splits.** A later split re-scales the stored history, so the old scan's
   close stops matching. The flag becomes `close_differs`. No ratio is guessed.
   This also removes an event that was already graded, so a name that fails
   and then reverse-splits leaves the failure rate, which can make the rate
   look better than it was. Storing each grade once it is made would keep it;
   that is the owner's call and is not built.
4. **One event per (symbol, session).** The level is the one from the latest
   confirming scan: it read the most settled bar, and it is on the same split
   basis as the closes it is graded against.
5. **Grade.** Needs the breakout day's own candle and the next 5 exchange
   sessions, each finished and each present.
   - `pending` — the window is not over yet.
   - `stale` — a session is over and its bar is missing, or the frame's dates
     are doubled, out of order or unreadable. A bar saved before its session
     closed counts as missing.
   Neither is in the failure rate. No earlier bar ever stands in.
6. **Coverage.** The strip says "today" only when the counted session is
   today in ET, else "in the last session"; when a later session has closed
   without a count it says "in the last counted session". The payload names
   the session the count is for and says `stale` when a later session has
   closed without a count. A session with no scan after its close has no row;
   it is listed in `missing_sessions`. A scan whose rows were never stored (the
   insert failed) or are pruned does not count as a scan. It says `partial` when prices could not
   be read for some of the newest session's names: that count can be low.
7. **A fault never lowers a stored count (2026-12-26).** A failed refresh falls
   back to the stored prices. A session already stored in the new shape is
   replaced only when the new row loses none of its names and none of its
   grades. A name may leave only when its own stored closes say so: a different
   close (a split, see 3) or not a new high. Any other loss (unread prices, a
   missing bar, a close that is not a price, scan rows that are gone) keeps the
   old row; the rebuild lists the session in `kept_sessions`, and the next
   rebuild tries again. So a better count does replace a partial one. A name
   that stays lost holds back new names and later grades for that session.
   A session with no stored row yet is written with its `not_read` count.
   On 2026-12-26 all 400 flagged names were readable.
   A frame holding text for a close is refused whole, and so is one whose
   written time is 0 (the price store's "refetch me" mark) or no time. When
   the refresh raises an error and the finished stored bars end before the
   session, the name is `not_read`, not `no_bar`. Limit: `load_prices` hides
   most feed errors and returns nothing, the same as for a name that no longer
   trades. Those still count as `no_bar`.

**Bar dates, by source** (`TRADE_DATE_RULES`; an unlisted source is an error):

| Source | Stamp | Rule |
|---|---|---|
| Stored bars (`price_cache`) | 00:00, 02:00, 04:00 or 05:00 UTC | the date as written, never turned into ET; a stamp at or after 16:00 is refused |
| Massive per-symbol day | 02:00 UTC since 2026-12-07 (21:00 ET the evening before), 04:00 / 05:00 UTC earlier | UTC date |
| Massive grouped day | the 16:00 ET close | UTC date; `prices.grouped_daily` files bars under the day it asked for |

**Old rollups.** Rows written before this change carry no `shape`. They are not
repaired or deleted, and never read. Until the first rebuild the endpoint says
so and the strip stays hidden.

**Known limit.** The 17:12 ET count uses that day's 16:31 scan. Later scans read
the settled volume and can add names: 12-18 had 88 at 17:12 and 110 after the
weekend scans. The newest session is therefore compared with an average of
fuller counts, so it can read low.

**Measured** 2026-12-26, read-only on stored data, sessions 12-10 to 12-24: the
old way made 611 flags over 14 dates (3 of them weekend days); the new
way makes 200 events over 11 sessions — 64 graded, 133 pending, 3 stale — with
14 unconfirmed and 12 in-session-only counted apart. Over all 32 stored
sessions the new-high check removes 1 of 499 events (KYMR on 11-25). The read on 12-24 is
HOSTILE both ways (53% failing before, 60% now). This is a count fix, not a
measured edge.

## House values (NOT book numbers — configured, honesty-notes convention)

| Constant | Value | Note |
|---|---|---|
| `FT_WINDOW_BARS` | 5 | book quantifies no day count for follow-through |
| `EXPANDING_MIN_RATIO` | 1.25× the 10-day mean | "expanding" is the book's word, the ratio is ours |
| `FAILURE_RATE_HOSTILE` | ≥50% (min n=5) | "failing wholesale" quantified |
| `FAILURE_RATE_HEALTHY` | ≤25% | |

## Hard boundary (contract)

Exposure guidance ONLY. Not consumed by the scanner, the auto-entry funnel,
or the Market Gauge score (adding it to the gauge would change live engine
behavior — that needs a separate signed-off decision). The API payload and
the UI both carry the boundary sentence verbatim.
