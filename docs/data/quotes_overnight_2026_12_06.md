# ★ quotes overnight — no 0.0, no garbage, Massive first (2026-12-06)

## The ask

Ajay, 2026-12-06 (same evening, in order):

> "Over night trading is enabled in US from tonight.. So Massive must be providing current date too for us.."
>
> "fix those bugs.."

## What was wrong (measured Sun 2026-12-06, 22:4x ET)

- `POST /quotes` served `last_price 0.0` for all 20 ★ names. Massive's snapshot `day` bar is all zeros before the
  open, so `price` is `0`, not None, and the old `_quotes_from_massive` only fell to the last trade on `None`.
- The StockTwits page scrape (`stocktwits.com/symbol/…`) took the LAST `"extended_hours"` block of the page, not the
  ticker's own → the same ~652 for every ticker.
- The old phase word made Sunday 20:00+ "closed" (weekday rule), so the overnight session that opened Sunday night
  was never recognised.

## What changed

New pure module `backend/sepa/quote_phase.py`; `backend/main.py` delegates to it (quote block only).

| piece | rule |
|---|---|
| `phase(now)` | (1) `overnight.session.session_for` open → `overnight`; (2) `market_hours.gate.closed_reason` → `closed`; (3) `sepa.prices.trade_session`: `rth` → `regular`, `premarket` / `afterhours` / `closed` as is. Any exception → `regular`. |
| `print_session(epoch)` | the session of the PRINT, not of the clock (a Friday 19:58 print read on Sunday night is PostMarket). |
| `from_massive(sym, row, ph)` | regular → day close first, last trade second; every other phase → last trade first. No positive price → None (next source). `_ext_type` = Overnight / PostMarket / PreMarket from the print's own session; `as_of` = the print's own stamp. Under $1 keeps 4 decimals. |
| `servable(p)` | `ok` and a finite price > 0. |
| `door(sym, p)` / `miss(sym)` | the last door: `p` itself when servable, else `{ticker, ok: False, reason}`. Never `ok: True` with a price <= 0. |

Source order, both endpoints: cache → **Massive** → StockTwits JSON (`_stocktwits_quote` / `_stocktwits_batch`)
**only after hours / overnight** and only for what Massive could not price → yfinance (`fast_info` 04:00–16:00 as
before). The page scrape is deleted (`_stocktwits_scrape_quote`, `_stocktwits_scrape_many`).

`sepa.prices.bulk_live_prices` is byte-untouched: its `price` keeps meaning "day close, 0 before the open" for its
30+ other readers (pinned by test).

## The negative cache is kept [C7]

`/quote/{ticker}` still caches its LAST answer for `_QUOTE_TTL` (60 s) whatever it is — a miss included — so an
unpriceable ★ name does not re-run Massive + StockTwits + yfinance on every GET. That last answer now goes through
`quote_phase.door` first, so a cached miss is `{ok: False}`, never `{ok: True, last_price: 0.0}`. `/quotes` keeps its
rule: it caches only `ok` answers and returns a miss uncached.

## Two edges, documented, NOT changed [C9]

- **Half-day afternoon** (next: 2026-12-24, 13:00 close): 14:00 reads `regular`, so the frozen 13:00 close is served
  until 16:00. Pre-existing ("04:00–16:00 = regular"), pinned in the test as today's behaviour, not as a goal. HIS
  CALL #16.
- **`CHEETAH_IGNORE_HOLIDAY=1`** in the env (`market_hours.gate.OVERRIDE_ENV`, manual runs only): a weekend evening
  (Sat 21:00) reads `overnight` — what the ONE session clock says under the override. Unset → `closed`. Both pinned.

## Two inputs NOT measured yet [C10]

- **Which day `prevDay.c` is on a weeknight overnight row** — Monday's 16:00 close or the session before. It is the
  base of the ★ overnight `day_pct`. Until probe P3 (Mon 21:00 ET) reads it, that % is UNMEASURED.
- **The 03:30 ET snapshot clear.** Massive documents a snapshot clear at 03:30 ET. If `lastTrade` is gone from the
  rows between 03:30 and 04:00, the ★ path sits on the StockTwits JSON fallback (or yfinance) for those 30 minutes
  every night. Probe P1 (03:35 ET) reads it. HIS CALL #11 leans on it.

## Tests

- `backend/tests/test_quote_phase_overnight_2026_12_06.py` — the full phase table (Sun 19:59 closed → Sun 20:00
  overnight → Mon 04:00 premarket → … → Fri 20:00 closed, holiday / holiday-eve / holiday-evening rows), the two C9
  edges, `print_session`, `from_massive` (tonight's MU row → 716.3 Overnight, −1.483 %), NEGATIVES (0 / negative /
  NaN / inf / text / prev close 0 / stale Friday print never "Overnight"), `servable` / `door` / `miss`, the
  `bulk_live_prices` pin.
- `backend/tests/test_quotes_main_wiring_2026_12_06.py` — main.py read as text + the quote functions compiled out of
  it over stubs: no scrape, Massive before every StockTwits call, StockTwits only after hours / overnight, every
  cache write is `servable`-guarded or `door`-fed, `/quote` last write unconditional (negative cache), `/quotes` last
  write under `ok`, no `ok: True` with 0 from any source.

Re-run:

```
cd backend && .venv/bin/python -m pytest tests/test_quote_phase_overnight_2026_12_06.py tests/test_quotes_main_wiring_2026_12_06.py -q -p no:cacheprovider
```
