# Antonacci data sources (T-bill, ETF/SPY dividends, stock dividends/splits)

**2026-12-24, PR 2 WP-F.** Source check only. Nothing was fetched and nothing was written. The script is
`backend/scripts/antonacci_fetch.py`, tested by `backend/tests/test_antonacci_fetch.py`.

HIS ANSWER 2 (2026-12-24, verbatim part): "do not start a new paid/bulk fetch, daily shared-cache writes or cron
before Ajay confirms the budget/approval. No full stock dividend-history fetch. Unknown stays unknown, not eligible."

## 1. Three different numbers: keep them apart

| Name | What it is | Where it comes from | Use |
|---|---|---|---|
| Close ratio (price return) | close(t) / close(t−n) − 1 on split-adjusted bars | Massive bars, `adjusted=true` = splits only (`sepa/prices.py`) | What the app has today. Always labelled "price return, dividends not counted" |
| Dividend-reinvested total return | T(t) = T(t−1) × (close(t) + div(t)) / close(t−1), with div on its ex-date | bars + dividend rows (D3/D4) | Stock, SPY and ETF momentum on one basis (spec §1, §2.1) |
| Bill yield | an annual rate in percent, not a return | FRED H.15 series (D2) | Must be accrued into a bill return over the same dates (§3). Owned by WP-B `sepa/bills.py` |

- `etf_info_cache.payload.dividend_yield` is a trailing Yahoo **yield**. It is not a return and is not used.
- BIL / SGOV / SHV **prices** are never the bill. Their yield is paid out as dividends, so the price barely moves
  (spec §2.3: BIL 252-session price return +0.02%).

## 2. Sources

### D2 Treasury bill: FRED (free)

| Series | Meaning (FRED page, read 12-24) | Basis |
|---|---|---|
| **DGS1MO** (spec's proposal) | Market Yield on U.S. Treasury Securities at 1-Month Constant Maturity, Quoted on an Investment Basis | investment yield, % a year, daily, H.15 |
| DTB4WK | 4-Week Treasury Bill Secondary Market Rate, Discount Basis | bank discount, % a year, daily, H.15 |
| DTB3 | 3-Month Treasury Bill Secondary Market Rate, Discount Basis | bank discount, % a year, daily, H.15 |

- The paper uses the 1-month bill (p5). DGS1MO is the only 1-month series quoted on an investment basis, so it
  accrues directly. First observation dates were not shown on the pages: **VERIFY** before the study opens years
  before 2001 (DGS1MO and DTB4WK are believed to start in mid-2001; DTB3 goes back much further).
- Endpoint: `https://api.stlouisfed.org/fred/series/observations`, `series_id` and `api_key` required,
  `observation_start` / `observation_end` optional, `limit` up to 100,000 (the FRED docs). One call, bounded to the
  dates the window needs (section 7). Days printed as `"."` are kept as "no rate" days: they are evidence.
- Licence: free key. FRED's terms ask apps to show "This product uses the FRED® API but is not endorsed or certified
  by the Federal Reserve Bank of St. Louis". The series pages carry "Public Domain: Citation Requested". No
  published rate limit; the Fed may cap use it finds unreasonable.
- Not checked: Treasury's own Daily Bill Rates feed (home.treasury.gov). Its FAQ says Treasury yields use actual
  day counts on a 365- or 366-day year. Ken French's daily `RF` column is a 1-month bill **return**, the paper's
  own cash series. It is now the study series (section 7). Its licence was not checked.

### D3 / D4 Dividends and splits: Massive (paid, the existing Stocks key)

- In the repo today:
  - by date: `short_interest/ssr_corp.py` reads `/v3/reference/dividends?ex_dividend_date=D` and
    `/v3/reference/splits?execution_date=D` with strict paging (1,000 rows a page, at most 5 pages).
  - by ticker: `portfolio/corporate_actions.py` (`fetch_dividends`, `fetch_splits`), 50 rows, no paging.
  - The script reuses ssr_corp's strict pager for both reads, so a non-200, a bad body or a foreign `next_url` is
    an error, never an empty list.
- v3 dividend fields: `ticker, ex_dividend_date, cash_amount, currency, dividend_type, frequency, pay_date,
  declaration_date, record_date` (seen in the real 2026-11-23 body, `tests/fixtures/ssr_corp/`).
- Massive's current docs (read 12-24) describe `GET /stocks/v1/dividends` and `/stocks/v1/splits`. The v3 paths
  are not mentioned there, but ssr_corp read them successfully on 12-24.
  - v1 dividends have `split_adjusted_cash_amount` and `historical_adjustment_factor`. That would remove the
    split-adjustment trap (`cash_amount` is the original amount, not split-adjusted).
  - `distribution_type` is recurring, special, supplemental, irregular or unknown. History goes back to
    2000-01-15. Limit up to 5,000.
  - Splits go back to 1978-10-25. Advanced plans get all history.
  - The v1 paths were **not** tried on our key: VERIFY.
- Licence: our paid subscription. Rate limits for our plan were not checked: VERIFY.

## 3. Bill return from a yield (for WP-B; the accrual code lives in `sepa/bills.py`)

- Carry a rate only over weekends and listed closed days (rule changed 2026-12-26, section 7). It used to carry any
  missing day.
- Investment basis (DGS1MO), rate y_i % in force from date t_i to the next date t_{i+1}:
  bill return over [t0, tN] = Π (1 + y_i/100 × (t_{i+1} − t_i)/365) − 1, counted in calendar days.
  The spec calls this day-count OURS. Treasury uses 365 or 366.
- Discount basis (DTB4WK, DTB3) must first be converted to an investment yield. Treasury's standard formula for
  bills up to six months is i = 365 × d / (360 − d × n), with n = days to maturity. **Not verified on a Treasury
  page here.**
- Use the same two dates as the stock, SPY and ETF returns (spec §2.1).

## 4. Already cached (read-only probe, 2026-12-24 evening)

| Store | Holds | Enough? |
|---|---|---|
| `ssr_rule_201` `corp\|DATE` | 23 days, 2026-11-23 to 12-24. Market-wide `dividends [SYM, cash_amount, currency]`, `splits [SYM, split_from, split_to]`. No type or pay date | no: one month of a 12-month window. SPY appears once (12-18, 2.336525), XLK once |
| `etf_info_cache` | trailing `dividend_yield` | no: a yield, not cash by date |
| `macro_indicators` | FRED macro series, T10Y3M among them; no bill | no |
| `portfolio_corp_actions_applied` | 9 holding adjustments | no |
| host `~/.cheetah`, `eod-audits/` | no dividend or bill files | no |

No T-bill series is stored anywhere. No full dividend history is stored anywhere.

## 5. Dry run (the default) and its counts

```bash
cd backend && .venv/bin/python scripts/antonacci_fetch.py --as-of 2026-12-24 --stored-since 2026-11-23
```

| Job | Calls once | Calls a day | Would write |
|---|---|---|---|
| bill (D2) | 1 | 1 | `<out>/bill_DGS1MO_12-1.json` or `bill_DGS1MO_12m.json` (one per window kind). Live store `antonacci_inputs bill\|DATE` waits for HC-11 and WP-B's shape |
| etf_div (D3) | 42 = SPY + 31 paper ETFs + 10 map funds, one page each expected | 0 | `<out>/etf_dividends/<T>.json` |
| corp (D4) | 460 = (253 sessions − 23 stored) × 2 reads, plus any extra pages | 0 (the existing ssr_corp job keeps it current, D5) | `<out>/corp/<DATE>.json` |
| D6 stock dividend history | refused | – | – |

- Without `--approved` the script reads no key, makes no call and writes nothing.
- With `--approved` it also needs `--out DIR` outside the repo. It writes JSON files there only: never Mongo,
  `price_cache` or `antonacci_inputs`, and no cron line calls it.
- A file already in DIR is kept and its call skipped, so a rerun spends nothing.
- Only the three bill series above are accepted; any other id is refused before a call. The FRED read never goes
  through `sepa.fred._fetch`, whose single HTTP 400 disables FRED for the whole api process.
- Error texts are scrubbed of `apiKey=` / `api_key=` values and the literal key.

## 6. HIS CALL

1. Approve the read budget (D2, D3, D4) before any `--approved` run.
2. Bill series: DGS1MO (pick) or DTB4WK / DTB3. Day-count 365 (OURS). The exact read is in section 7.
3. Massive v3 (in use) or v1 (split-adjusted cash amount) for dividend history.
4. Writing `antonacci_inputs` (HC-11) and the daily line (cron he installs).
5. Dual Momentum v2 on the sessions with no H.15 of their own (three in 2026, section 7): (a) leave it blocked, as now;
   (b) end the cash window at the last rate that is out; (c) carry the last rate that is out. (b) and (c) are new rules.
6. When to read the bill each day: after 16:15 ET (passes that evening) or in the morning (passes the next morning).

## 7. Cash coverage (2026-12-26)

**The fault.** One DGS1MO rate for Jan 2 at 4.5%, read on Feb 1, was carried for 30 days and gave 0.3705% (reproduced:
0.003705249686). The code took the day of the read as "covered" and set no limit on the carry. It now returns
unknown: "an expected Treasury-bill rate is missing: 2026-01-05".

### Three dates, kept apart

| Name | Meaning | In `sepa/bills.py` |
|---|---|---|
| Observation date | the day the rate is for | `observations` |
| Availability | when that rate could first be known | `available_at(day)` |
| Proved coverage | the latest unbroken run of days with every expected rate in the read | `covered_from` .. `covered_to` |

- **Availability = 16:15 ET on the next H.15 day after the observation date.** Pages read 2026-12-26:
  - H.15: "The release is posted daily Monday through Friday at 4:15pm." and "The release is not posted on holidays or
    in the event that the Board is closed." (federalreserve.gov/releases/h15/)
  - No page says in words which day a release carries. The release dated December 23, 2026 has Dec 22 as its last
    column. FRED's DGS1MO page, updated Dec 23 at 3:16 pm CST (16:16 ET), also ends on Dec 22. So a day's rate comes
    out on the next release, not on its own day.
- **Dec 24, 2026 had no H.15.** On Dec 26 the H.15 page still showed the Dec 23 release and FRED showed Dec 28 as the
  next one. The Dec 23 rate is out no earlier than Dec 28, 16:15 ET.
- An early stock close does not move 16:15.

### Which days may be carried

A rate is carried only over a weekend, or over a weekday that is **both** on the pinned closed list and printed by FRED
as `"."`. Any other gap makes the whole window unknown, with a reason and the first bad day.

| Year | Full closes come from | Notes |
|---|---|---|
| 2025 | SIFMA U.S. Holiday Archive | Good Friday 04-18 is a full close |
| 2026 | SIFMA Holiday Schedule | **Good Friday 04-03 is only a noon early close, so it must have a rate.** If FRED prints `"."` there, any window over it blocks until someone checks |
| 2027 | SIFMA for Jan 1; Federal Reserve K.8 for the days all Fed offices close | Not listed, so they block: 03-26 (Good Friday), 06-18, 12-24, 12-31. Check against SIFMA's 2027 list |

- H.15 release days use OPM (2025) and K.8 (2026, 2027): the Board also closes on the Friday before a Saturday holiday.
- A year outside 2025 to 2027 blocks until its days are added. The last days of 2027 already need 2028.
- No cached DGS1MO copy was found, so the list has **not** been checked against FRED's own `"."` days.
- FRED must show the holiday itself. If it adds the `"."` late, a window ending just after a holiday waits for it.

| Reason | When |
|---|---|
| `bill_expected_rate_missing` | the rate was out before the read, and is not in it |
| `bill_no_rate_on_expected_day` | `"."` on a day that is not a listed close |
| `bill_closed_day_not_in_read` | a listed close with no `"."` row (all rows stored before today look like this) |
| `bill_read_before_window_end` | the read is older than the release it needs |
| `bill_read_time_not_known` | the read stamp has no time or no time zone |
| `bill_calendar_not_pinned` | that year's closed days have not been checked |
| `bill_starts_after_window` | the first rate is after the window start |
| `bill_rate_not_out_when_judged` | a needed rate was not out yet at the moment judged (see below) |
| `bill_read_after_moment_judged` | every rate was out, but this read was made after the moment judged |
| `bill_judged_moment_not_known` | no moment was given, or it has no time or no time zone |

### The moment judged (2026-12-26, no look-ahead)

**The fault.** Nothing compared the bill with the moment being judged. Dual Momentum v2, judged on the evening of 12-24,
passed with a read stamped 12-28 whose last rate was not out yet. Now `accrue` and `bill_return` must be given that moment.
There is no default, and a missing one blocks: it never means "now". Dual Momentum v2 gives its own `at`, the Antonacci
board the time it is built for.

Can a window pass on its own evening (17:00 ET, with a read made after 16:15)?

| | Last rate it needs | On its own evening |
|---|---|---|
| 12-1 (Antonacci board) | a month before the session | **always** (249 of 2026's 251 sessions checked; the first two reach back into 2024, not pinned) |
| 12 months (Dual Momentum v2) | the day **before** session D, not D itself. Out on D at 16:15 | **yes on an ordinary evening.** No when H.15 does not come out on D |

- In 2026 the 12-month window cannot pass on three sessions: **10-12** (Columbus Day), **11-11** (Veterans Day) and **12-24**.
  In 2027: 10-11 and 11-11, and 12-31 needs the 2028 calendar.
- On those days it never passes later either. The rate comes out at 16:15 on the next H.15 day, and by then that day is
  already the last session (from 16:00:30). The board shows no pick until that evening's own window passes.
- Every day it is blocked from the session close (16:00:30, or 13:00:30 on a half day) until a new read made after 16:15.
  If the bill is read only in the morning, it stays blocked until the next morning.
- Nothing was loosened for this. What to do about it is HIS CALL.

**What the reply says.** With a bill loaded but blocked, the served words are the reason and its first missing day, never
"Treasury-bill rate not loaded":
- Dual Momentum v2: `bill.text`, `bill.reason`, `bill.missing_date`, `bill.label`; `regime.label`, `regime.bill_reason`,
  `regime.bill_text`, `regime.bill_missing_date`; the same three on each row's `tbill_hurdle`.
- Antonacci board: `bill.reason` (words), `bill.reason_code`, `bill.missing_date`, `bill.label`, and the same words where the
  old sentence stood (SPY read, gates, empty reason, Top 10 rows).
- `label` is the proxy label in the table below.
- With no bill loaded, the bill, regime and hurdle blocks are what they were. The Antonacci Top 10 rows are not: they gained
  `bill_ok`, `bill_text`, `holdings_ok`, `holdings_text`, more `holding` words and the tag "Setup ready — watch only".
- The pages print the reason today (the Dual Momentum market line, the Antonacci SPY line and empty line). They need a page
  change to print the proxy label, and the Dual Momentum "Treasury bill" box still says "not loaded" for a blocked bill. So
  does the end of the Chart Maps Dual Momentum line.

### Two cash numbers, two types

| | DGS1MO accrual | Ken French daily RF |
|---|---|---|
| Label | "operational proxy: 1-month Treasury yield accrued, not an observed bill total return" | "historical study only" |
| Type | `BillSeries` / `accrue` | `FrenchDailyRF` / `compound_french` |
| Use | the live hurdle, once approved | past studies only |

Each path refuses the other's type. The French reader needs the file's sha256 from the caller, keeps the header line and the
CRSP vintage line, and refuses the file if its days are not exactly the session list. RF of day t counts from the close
before t to the close of t.

The library page does **not** state the CSV's layout or units. Both come from users of the file (GitHub
`8W9aG/open-familyoffice` issue 330): notes, a header `,Mkt-RF,SMB,HML,RF`, `YYYYMMDD` rows in **percent**, a blank line, a
copyright line, -99.99 or -999 for missing. **VERIFY** on the real file. The factor page does say that the bill rate
is from Ibbotson through May 2024 and from the ICE BofA US 1-Month Treasury Bill Index since June 2024.

### Proposed reads (nothing was fetched, nothing is switched on)

| | FRED, Antonacci board (12-1) | FRED, Dual Momentum v2 (12 months) | French RF |
|---|---|---|---|
| Endpoint | `https://api.stlouisfed.org/fred/series/observations` | same | `https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip` |
| Series | DGS1MO | DGS1MO | RF column |
| For the session | 2026-12-24 | **2026-12-28** (the 12-24 window never passes, see above) | - |
| Start / end | 2025-12-23 / 2026-11-23 | 2025-12-24 / 2026-12-27 | whole file, no date choice |
| Requests | 1 | 1 (also covers the 12-1 window of 12-28, not of 12-24) | 1 zip |
| Rows expected | 240 = 230 rates + 10 `"."` | 263 = 251 rates + 12 `"."` | one per trading day since 1926-07-01 |
| Not before | already out | 2026-12-28 16:15 ET | - |
| Good until the close of | 2026-12-28 | 2026-12-29 | - |
| Stored in | `<DIR>/bill_DGS1MO_12-1.json`, outside the repo | `<DIR>/bill_DGS1MO_12m.json` | the same DIR, with the sha256 of the zip and of the CSV |

- After "good until", the next session needs its own read. Library page: `data_library.html` on the same site.
- To print the plan (no key read, no call): `scripts/antonacci_fetch.py --as-of 2026-12-24 --jobs bill` for the first
  column, `--as-of 2026-12-28 --jobs bill --bill-window 12m` for the second. For a window that can never pass (12m on
  12-24) the plan says so. The script has no code that downloads the French file.
- A kept file is never re-read. If a read was too early, use a new DIR. The window kind is in the file name, so the 12-1 and
  the 12m read can sit in one DIR (they used to share a name, and the second read was skipped).
- Still **HIS CALL**: the FRED read, the French download, and storing any rows.
