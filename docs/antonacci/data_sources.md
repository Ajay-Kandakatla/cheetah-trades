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
  `observation_start` / `observation_end` optional, `limit` up to 100,000 (the FRED docs). One call reads the
  whole daily series. Missing days come as `"."` and are dropped and counted (`sepa.fred._parse_observations`).
- Licence: free key. FRED's terms ask apps to show "This product uses the FRED® API but is not endorsed or certified
  by the Federal Reserve Bank of St. Louis". The series pages carry "Public Domain: Citation Requested". No
  published rate limit; the Fed may cap use it finds unreasonable.
- Not checked: Treasury's own Daily Bill Rates feed (home.treasury.gov). Its FAQ says Treasury yields use actual
  day counts on a 365- or 366-day year. Ken French's daily `RF` column is a 1-month bill **return**, the paper's
  own cash series. It could serve the study, but its licence and timing were not checked.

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

- Use only rates known at the start of each step (no look-ahead). Carry a missing day forward from the last rate.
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
| bill (D2) | 1 | 1 | `<out>/bill_DGS1MO.json`. Live store `antonacci_inputs bill\|DATE` waits for HC-11 and WP-B's shape |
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
2. Bill series: DGS1MO (pick) or DTB4WK / DTB3. Day-count 365 (OURS).
3. Massive v3 (in use) or v1 (split-adjusted cash amount) for dividend history.
4. Writing `antonacci_inputs` (HC-11) and the daily line (cron he installs).
