# 📖 Order book — IBKR market depth, the build (2026-11-29)

**READ THIS FIRST.** Ajay, 2026-11-29: *"Do we have any live order book to render something like this"* (a footprint /
order-flow screenshot); his pick on the question card: *"Buy a Level 2 feed and build a live order book"*; then
*"Let's do IBKR with API please"*; on the account: *"Not yet, I'll set it up"*.

🔴 OUTSIDE Gajjala's playbook — GG reads volume bars, not the book. Ajay chose it anyway.
**DISPLAY ONLY. UNMEASURED. READ-ONLY.** No alert, no gate, no push, no sort and no size uses depth — with ONE
exception since 2026-12-07: the 🧱 Order Flow tab's rank (his call, `docs/orderflow/depth_rank.md`); the guard
file `backend/tests/test_depth_guards_2026_11_29.py` (G1-G11, section 22) enforces it and passes. Nothing here claims the book predicts price.

**2026-12-07 — 🧱 Order Flow tab.** Ajay: *"create a new tab for order flow for strategy to pick stock give me the top
list of 5 based on most monstrous order book.."*. A new pure module `backend/orderflow/depth_rank.py` scores each 👀 Watch
name's book from the service's own 1-second ring, and the service rotates only the FREE depth slots (never one of his ⤢
📖 books) over the Watch names, and only while the tab is open (a 60 s lease). It ranks within the latest completed
pass; the default order is "untouched $" (his pick), always shown beside its % from mid. Owner-only, 🔴 outside GG,
UNMEASURED; no alert, gate, push, size, lane or 🚩 board column reads it, and nothing per sample is stored (his Q9 is
open). The full story — score, words, pass arithmetic, his calls, the probes still owed — is in
`docs/orderflow/depth_rank.md`.

His setup steps: `docs/orderflow/ibkr_depth_setup.md`. Spec (revision 2, critique C1-C10 applied):
`scratchpad/l2book/spec.md` of the 2026-11-29 session.

---

## 1. The picture

```
  this Mac                                   compose network (cheetah-market-app_default)
 ┌────────────────────────┐                 ┌───────────────────────────────┐     ┌──────────────────────┐
 │ IB Gateway (stable)    │  TWS API socket │ depth  (cheetah-depth:latest) │ HTTP│ api                  │
 │ he logs in himself     │ <────────────── │ DepthManager + provider       │<────│ orderflow/depth_api  │
 │ Read-Only API ON       │  host.docker.   │ books, 1 Hz numbers, heat ring│ JSON│ 6 owner-only routes  │
 │ port 4001 (live)       │  internal:4001  │ http://depth:8010             │     │ 1 SSE stream (4 Hz)  │
 │ Trusted IPs 127.0.0.1  │                 │ no keys, no ports, no volumes │     └──────────┬───────────┘
 └────────────────────────┘                 └───────────────────────────────┘                │ SSE + JSON
                                                                                             v
                                                                     page: ⤢ chart → 📖 Book (ladder + heat)
```

- The Gateway sees the container as **127.0.0.1** (probe P4, 2026-11-29): only 127.0.0.1 needs to be trusted, and
  "Allow connections from localhost only" stays ticked. The docker bridge address is NOT needed.
- The depth service is its OWN process and image. Never inside the api event loop (his standing rule: never load the
  live api). `ib_async` pins `tzdata<2026.0`; the api image has 2026.3 — another reason for the separate image.
- Channel = plain request/response JSON on the compose network. No SSE and no Mongo inside the service. The one SSE
  hop is api → page, with `SSE_HEADERS` (the gzip trap).
- Nothing is stored. Books and the heat ring live in memory, bounded. A restart starts empty.
- On the page: ONE open book at a time. The book closes when he steps ◀ ▶ to another card or row, and when he closes
  the ⤢ view; the stream ends with it. Stepping back shows the button closed and opens nothing by itself
  (`DepthBookSlot.test.tsx`, "the book closes when he steps or leaves the ⤢ view").

## 2. File map

| File | What |
|---|---|
| `backend/orderflow/depth.py` | the core, stdlib only: `Book` (both row rules), `aggregate`, heat columns, words, IB message table, payload builders, provider interface, `FakeDepthProvider`, `make_provider`. 2026-12-08: the 📖 Book lean block (`BOOK_LEAN_*` constants, `book_lean`, `book_lean_cell`, `book_lean_words`, `book_lean_payload`; see `book_lean.md`) |
| `backend/orderflow/depth_ibkr.py` | `IbkrDepthProvider` — the ONLY file that names `ib_async` (imported lazily) |
| `backend/orderflow/depth_service.py` | `DepthManager` (LRU, states, `rev`, 1 Hz tick, supervision), the HTTP app, `main()` |
| `backend/orderflow/depth_api.py` | six owner-only routes on the api (the sixth, `POST /orderflow/depth/rank`, 2026-12-07), the SSE stream |
| `backend/orderflow/depth_rank.py` | 2026-12-07: the 🧱 tab's score, pure (stdlib + `depth.py`): `summarise` over one dwell window of the ring, `order_key`, `rank_payload`, `session_of`, the rank words. Copied into the depth image (five files) |
| `backend/orderflow/api.py` | two lines at the bottom: `router.include_router(depth_router)` |
| `backend/Dockerfile.depth`, `backend/requirements-depth.txt` | the depth image: `fastapi==0.115.4`, `uvicorn==0.32.0`, `ib_async==2.1.0` |
| `docker-compose.yml` | the `depth` service block (between `cron:` and `frontend:`) |
| `backend/scripts/depth_ib_async_probe.py` | eight PASS / FAIL lines against the REAL library, no gateway (section 9) |
| `frontend/src/lib/depthBook.ts` | paths, parsers, the heat store upsert, chrome words, FE constants |
| `frontend/src/hooks/useDepthBook.ts` | subscribe → history → stream; retry, watchdog, re-subscribe rules |
| `frontend/src/components/DepthLadder.tsx` | the price ladder |
| `frontend/src/components/DepthBookSlot.tsx` | the `📖 Book` button + panel slot, ⓘ fold |
| `frontend/src/lib/depthLean.ts`, `frontend/src/components/DepthLean.tsx` | 2026-12-08: the 📖 Book lean — parser (`parseDepthLean`, imports nothing) and the 60-slot strip `DepthLadder.tsx` draws under the middle row. Inside the FE depth fence (G8); see `book_lean.md` |
| `frontend/src/styles/depthBook.css` | the panel docks on the right of the ⤢ chart window |
| `frontend/src/lib/depthHeat.ts`, `frontend/src/components/DepthHeatLayer.tsx` | the heat math and its layer |
| `frontend/src/components/PatternChart.tsx` | one opt-in prop `depthHeat`, one JSX line before the candles |
| `GajjalaWatchTile.tsx`, `GgCardView.tsx`, `GajjalaWatchBoard.tsx` | the opt-in `book` slot, ⤢ view only |
| `frontend/src/components/ExpandView.tsx` | 2026-12-29: the shared ⤢ view (`docs/chart_maps/shared_expand_view_2026_12_29.md`), the same slot, owner only, nothing asked until 📖 is tapped. The one new importer in G8. The panel now also prints `Source: IBKR depth` (the real feed only) and `Last book {time}, not live` from `stale_as_of_et` |
| `frontend/src/lib/depthRank.ts`, `frontend/src/hooks/useDepthRank.ts`, `frontend/src/components/OrderFlowTab.tsx`, `frontend/src/styles/orderFlow.css` | 2026-12-07: the 🧱 Order Flow tab — parser, the lease poll (owner only, stops when hidden), the table. Only `OrderFlowTab.tsx` imports the two rank modules (G8) |
| `GajjalaBoard.tsx` | ONE prop on its `<GgCardView>` call: `book={user?.is_primary_admin === true}` (the board's existing `useCurrentUser()` read; no new hook or fetch). The 🚩 and 🧪 Audited card ⤢ shows the `📖 Book` button to the primary admin only. `contracts.mjs` allows exactly this one `is_primary_admin` in the file (owner-only: IBKR depth licensing); pinned by `GajjalaBoard.book_2026_11_29.test.tsx` |

## 3. Constants (by name; `depth.py` is the only place they are typed)

**Provider and limits**

| Name | Value | Note |
|---|---|---|
| `PROVIDER_ENV` | `DEPTH_PROVIDER` | `fake` (default) or `ibkr` |
| `MAX_SYMBOLS_ENV` / `MAX_SYMBOLS_DEFAULT` / `MAX_SYMBOLS_HARD` | `DEPTH_MAX_SYMBOLS` / 3 / 60 | IB: "a minimum of three and maximum of 60" depth requests |
| `NUM_ROWS_ENV` / `NUM_ROWS_DEFAULT` / `NUM_ROWS_BOUNDS` | `DEPTH_NUM_ROWS` / 20 / (1, 100) | house bound, not IB's |
| `ROWS_HARD_MAX` | 400 | memory bound inside `apply()` only |
| `ROW_RULE_ENV` / `ROW_RULE_DEFAULT` | `DEPTH_ROW_RULE` / `shift` | `ROW_RULES = ("shift", "overwrite")` |
| `SIDE_ASK`, `SIDE_BID` | 0, 1 | IB's words |
| `OP_INSERT`, `OP_UPDATE`, `OP_DELETE` | 0, 1, 2 | IB's words |
| `IB_RESET_CODE` | 317 | owned by the provider (section 6) |

**Numbers**

| Name | Value |
|---|---|
| `AGG_LEVELS` | 10 price levels a side in totals / imbalance |
| `LARGEST_N` | 3 largest resting levels a side |
| `HEAT_STEP_S` | 1 (one column a second) |
| `HISTORY_MAX_S` | 23,400 columns per symbol (6.5 h) |
| `HISTORY_MAX_COLS` | 1,500 columns in one history answer |
| `FIRST_BOOK_WAIT_S` | 5.0 s empty after a no-permission message → `no_subscription` |
| `LAG_WINDOW_S` | 60 ticks behind `loop_lag_ms_max` |

**Stream**

| Name | Value |
|---|---|
| `STREAM_MIN_INTERVAL_S` | 0.25 (about 4 Hz, his number) |
| `STREAM_DOWN_INTERVAL_S` | 1.0 |
| `STREAM_PING_S` | 15.0 — a NAMED `hb` event when no book frame went out |
| `STREAM_HB_EVENT` | `hb` |
| `MAX_STREAMS` | 6 open streams per api process |
| `REV_DOWN` | `down` |

**Service and IB link**

| Name | Value |
|---|---|
| `SERVICE_PORT` | 8010 |
| `SERVICE_URL_ENV` / `SERVICE_URL_DEFAULT` | `DEPTH_SERVICE_URL` / `http://depth:8010` |
| `SERVICE_TIMEOUT_S` | 1.5 |
| `IB_HOST_ENV` / `IB_HOST_DEFAULT` | `DEPTH_IB_HOST` / `host.docker.internal` |
| `IB_PORT_ENV` / `IB_PORT_LIVE` / `IB_PORT_PAPER` | `DEPTH_IB_PORT` / 4001 / 4002 |
| `IB_CLIENT_ID_ENV` / `IB_CLIENT_ID_DEFAULT` | `DEPTH_IB_CLIENT_ID` / 71 |
| `IB_CONNECT_TIMEOUT_S` | 10.0 |
| `IB_MAX_REQ_PER_S` | 5 |
| `RECONNECT_BACKOFF_S` | (1, 2, 5, 10, 30, 60) s, last repeats; also the task-restart backoff |
| `RECONNECT_STABLE_S` | 60.0 s up → backoff index back to 0 |
| `RESYNC_MIN_S` | 30.0 s between automatic re-subscribes of one symbol (316, 1101, 1102 only) |
| `CLIENT_SENDS_ORDERS` | `False` — a fact about OUR code, kept true by the order-token, allowlist and `readonly=True` tests in `tests/test_depth_ibkr_2026_11_29.py` and guards G1-G3 in `tests/test_depth_guards_2026_11_29.py` (section 22) |
| `CORE_REV` | 8 hex chars, `zlib.crc32` of `depth.py`'s own bytes |
| `JSON_HEADERS` | `Cache-Control: no-store, private` |

**Fake feed**

| Name | Value |
|---|---|
| `FAKE_SEED` | 20261129 |
| `FAKE_TICK_S` | 0.1 |
| `FAKE_BASE_PRICE` | 100.0 |
| `FAKE_VENUES` | `("NSDQ",)` — ONE made-up venue label (C7) |
| `FAKE_REPLAY_ENV` | `DEPTH_FAKE_REPLAY_FILE` |

**Frontend** (`depthBook.ts`, `depthHeat.ts`)

| Name | Value |
|---|---|
| `DEPTH_LADDER_ROWS` / `DEPTH_LADDER_ROWS_PHONE` | 12 / 8 rows a side |
| `DEPTH_STORE_STEP_S` | 15 s heat store bucket |
| `DEPTH_COLS_MAX` | 4,000 store columns (a whole 04:00-20:00 day is 3,840) |
| `DEPTH_RETRY_DELAYS_MS` | 3,000 · 5,000 · 10,000 · 20,000 · 30,000 (68 s in all) |
| `DEPTH_RESUB_MS` | 10,000 — at most one re-subscribe per this on `not_subscribed` |
| `DEPTH_STALL_MS` / `DEPTH_STALL_CHECK_MS` | 40,000 / 5,000 |
| `DEPTH_HB_EVENT` | `hb` (equals `STREAM_HB_EVENT`; the cross-file pin is guard G11 in `tests/test_depth_guards_2026_11_29.py`, which reads `lib/depthBook.ts` against `depth.py` and passes) |
| `DEPTH_FOLD_KEY` / `DEPTH_HEAT_LS` | `book` / `depth.heat` |
| `DEPTH_HEAT_BUCKETS` | 5 intensity buckets |
| `DEPTH_HEAT_REF_PCTL` | 0.95 |
| `DEPTH_HEAT_MAX_RECTS` | 4,000 |
| `DEPTH_HEAT_MIN_H` | 1 |
| `DEPTH_HEAT_FILLS`, `DEPTH_HEAT_OPACITY` | five each, cold → hot |

Every default above is HIS CALL 2: say a number and it changes.

## 4. The Book — IB's row rules, and the other reading

IB's own words (interactivebrokers.github.io/tws-api, `EWrapper::updateMktDepthL2`, read 2026-11-29):

> operation "0 = insert (insert this new order into the row identified by 'position')", "1 = update (update the
> existing order in the row identified by 'position')", "2 = delete (delete the existing order at the row identified
> by 'position')"; side "0 for ask, 1 for bid"; marketMaker = "the exchange holding the order if isSmartDepth is True,
> otherwise the MPID of the market maker".

**The warning (X5).** `ib_async`'s OWN book is a dict keyed by position: operations 0 and 1 both do
`dom[position] = DOMLevel(...)`, 2 does `dom.pop(position)`. It never shifts rows. Executed on 2.1.0 (P5): an insert at
0 on a 3-row side left 3 rows. So we never read `ticker.domBids` / `domAsks`. We rebuild the book from the raw
operations (`ticker.domTicks`).

Nobody has shown which reading the live feed follows. So BOTH run, side by side:

| Rule | Reading | insert | update | delete |
|---|---|---|---|---|
| `shift` (default) | IB's words | `rows.insert(position, row)`; beyond the end → append + 1 anomaly | replace in place; at the end → append; beyond → append + 1 anomaly | `rows.pop(position)`; beyond → nothing, 1 anomaly |
| `overwrite` | the library's dict | `rows[position] = row`, nothing shifts | same as insert | pop that key; missing → 1 anomaly |

- Rejected under both rules (book untouched, `anomalies += 1`): side not 0/1, operation not 0/1/2, a position that is
  not an int, negative or above `ROWS_HARD_MAX`; for insert / update a price not finite or ≤ 0, a size not finite or < 0.
  A delete's price and size are ignored (the real library rewrites both).
- The MAIN book runs `DEPTH_ROW_RULE`; a SHADOW book runs the other rule. Every op and every reset goes to both.
- `trim()` cuts both sides to `num_rows`. It runs **once a second, never inside `apply()`**: nobody knows whether IB
  sends its own delete for a row an insert pushes off the bottom (the depth page is silent). A trim at the insert would
  turn that delete into one false anomaly on every level shift.
- `levels(side)` groups rows with size > 0 by price; bids best (highest) first, asks best (lowest) first; `cum` runs
  from the touch; venues merged per code, size descending.
- `sane()`: bid prices non-increasing and ask prices non-decreasing by position. A locked or crossed touch across
  venues is NOT insane.

**The `sanity` counters (status route), counted once a SECOND, never per packet:**

| Counter | Means |
|---|---|
| `row_rule` | the rule the MAIN book runs |
| `shift_violations` | seconds a book on `shift` was out of price order |
| `overwrite_violations` | seconds a book on `overwrite` was out of price order |
| `diverged_s` | seconds the two readings showed different levels. 0 = the row question does not matter on this feed |
| `max_rows` | the longest side ever held, before any trim |
| `overflow` | rows cut by the once-a-second trim |
| `anomalies` | ops dropped or out of range, summed over the main books |
| `last_at_et` | when the main book last failed the row check |

A failed row check NEVER re-subscribes and never blanks the book. The state stays `ok`, the ladder stays (re-sorted
by price as always), and the panel shows `rows arrived out of price order — this ladder may be wrong` outside the fold.
Automatic re-subscribes happen ONLY when IBKR asks: 316, 1101, 1102.

The fake feed is written to the `shift` reading on purpose, so on the fake feed `diverged_s` climbs and both
`_violations` stay 0. That says nothing about the live feed.

## 5. The per-second numbers (`aggregate`, once a second per symbol)

| Key | Exactly |
|---|---|
| `levels` | the window, `AGG_LEVELS` |
| `bid_total` / `ask_total` | sum of size over the best `levels` price levels of that side |
| `imbalance_pct` | `round(100 * (bid_total - ask_total) / (bid_total + ask_total), 1)`; `None` when the sum is 0. Positive = more resting bids |
| `largest_bid` / `largest_ask` | up to `LARGEST_N` levels, size descending, ties nearer the touch first |
| `added_bid` / `pulled_bid` / `added_ask` / `pulled_ask` | change since the previous second, per price, ONLY inside the price window both snapshots show (bids: prices ≥ the higher of the two lowest bids; asks: prices ≤ the lower of the two highest asks). `added` = sum of rises, `pulled` = sum of falls as a positive number |
| `note` | `left the book = cancelled OR traded — the feed does not say which` |

The 📖 Book lean (2026-12-08) is a separate per-second reading from the best bid and best ask only, not one of these
keys: `book_lean` in the Book payload (section 7), the whole story in `docs/orderflow/book_lean.md`.

All four added / pulled are `None` when there is no previous second. The manager passes none after a reset, a
re-subscribe, a down period or a missed second (C9a) — never ten minutes of change counted as one second. A level that
only scrolled out of the row window adds nothing.

## 6. The 317 cut (C2)

IBKR 317: "Market depth data has been RESET. Please empty deep book contents before applying any new entries."

What the real library does (X11, executed on `ib_async==2.1.0`, P5): on a 317 it appends ONE synthetic delete-at-0 tick
per level of ITS book to `domTicks`, clears its own book, marks the ticker pending (always, even on an empty book), and
only THEN fires `errorEvent` — in the MIDDLE of the packet. One packet [update A, 317, insert B] reached
`pendingTickersEvent` as [A, delete, delete, delete, B].

So a reset done by the manager on the error event would be followed by A and three deletes that belong to the old
book: anomalies, and a ghost row can survive. The fix:

1. `_on_error` (provider), code 317 on our symbol: `n = len(domTicks)`. `n == 0` → `sink.on_reset(symbol)` now.
   Else remember the cut `n` (a second 317 in the packet overwrites it: only what follows the LAST reset counts).
2. `_on_pending` (same packet's end): a pending cut → `sink.on_reset(symbol)`, then deliver only `ticks[cut:]`.
   A cut longer than the ticks on hand is counted in `stale_cuts` and everything is delivered (cannot happen per X11).
3. The manager's 317 verdict is WORDS only: no state change, no reset from the error event.

`info.resets` counts 317s. `info.stale_cuts` above 0 means the library changed under us. The probe (section 9) lines
5-7 pin this; re-run it on every `ib_async` version change.

## 7. Payloads

**Book** (`GET …/book`, the `book` SSE event, `"book"` in the subscribe answer), keys in this order:

```
symbol, state, text, provider, fake, banner, rev, seq, as_of_et, stale_as_of_et, num_rows,
bids, asks, best_bid, best_ask, mid, spread, spread_pct, crossed,
agg, book_lean, col_seq, venues_seen, venues_note, sanity_note, ib_text, honesty, coverage
```

- `bids` / `asks` / `venues_seen` are EMPTY unless `state == "ok"`. While not `ok` the payload carries a non-empty
  `text` and `stale_as_of_et`. Never a stale book that looks live.
- `spread` may be zero or negative across venues; `crossed = spread <= 0`.
- `col_seq` = columns finished so far: the browser's clock for refreshing its heat store. No `col` key.
- `book_lean` (2026-12-08) = the 📖 Book lean strip (`BOOK_LEAN_KEYS`: 60 one-second slots, the newest reading, the
  served words), his ⤢ books only (`null` for a 🧱 sampler name), `null` unless `state == "ok"` like `agg`.
  Shape, words and scope: `docs/orderflow/book_lean.md`.
- `ib_text` = `"IBKR {code}: {text}"`, IBKR's raw sentence beside our words.

**Subscribe answer:** `ok, symbol, evicted, notice, book`.

**Status:**

```
provider, fake, banner, conn, state, text,
client_sends_orders, gateway_read_only, max_symbols, num_rows, row_rule,
symbols [{symbol, state, rev, seq, col_seq, since_et, last_read_et}],
evicted [symbol...],
sanity {row_rule, shift_violations, overwrite_violations, diverged_s, max_rows, overflow, anomalies, last_at_et},
tasks {provider, ticker, restarts, tick_errors, action_errors, last_error},
load {ops_per_s, loop_lag_ms, loop_lag_ms_max},
core_rev, info {provider.info()}, problem, honesty, uptime_s
```

The api's status route adds `api_core_rev` and `core_match` after `core_rev`.

**History:** `symbol, state, text, banner, step_s, from, to, col_seq, cols [{t, dt, bp, bs, ap, as}]` — `t`
ascending, every `t` a multiple of `step_s`, value = mean size over the bucket (a missing price counts 0).

**Service down** (`service_down_payload`): the Book key set, `state = "service_down"`, `rev = "down"`, empty levels.
One shape for the FE parser.

## 8. `rev`, and why a 204 is safe (C1)

Revision 1 answered 204 on `seq` + `col_seq`. A state-only change (an IBKR 354 on an empty book, an 1100 on a live one,
the `FIRST_BOOK_WAIT_S` flip) moved neither number, so it never left the service: the owner saw ONE `waiting` frame and
then pings for ever (critic probe P6).

Now:

- Each active symbol has ONE opaque `rev` = `"{boot}:{n}"`. `boot` = 4 random bytes per process, `n` counts up. It
  never repeats, not even across a restart.
- `_refresh` is the only place a state is computed and the only caller of the bump. It bumps when the signature
  `(state, text, ib_text, venues_note, sanity_note, book.seq, col_seq)` changed. It runs after every sink callback,
  every second, on subscribe, and at the TOP of every book read — so a change that only time makes is caught on the
  next read.
- The service answers **204 only when `if_rev` equals the current `rev`**. Every visible change moves `rev`, so a
  204 can only mean "nothing you can see changed".
- After a service outage the stream's last `rev` is `down`, which no live `rev` equals: the first good answer is
  always sent.
- Trap: any NEW field the panel shows that can change on its own must join that signature, or it will hide behind a
  204 the way `no_subscription` did.
- `book_lean` (2026-12-08) needs no new signature field: it rides `col_seq` — its one cell a second is appended in
  `tick_second` right beside `col_seq += 1`, so every new cell moves `rev`.

## 9. The library probe

`backend/scripts/depth_ib_async_probe.py`, run inside the depth image (no gateway, no socket, places nothing):

```bash
docker run --rm --cpus 1 --memory 512m -v /Users/ajay/clinet-test/.wt-l2book/backend/scripts/depth_ib_async_probe.py:/app/probe.py:ro cheetah-depth:verify python /app/probe.py
```

Eight lines, every one PASS: (1) op fields in X4's order; (2) `domTicks` cleared between packets; (3) `errorEvent`
args and the contract on a depth id; (4) `StartupFetchNONE`, `Stock`, `connectAsync(readonly, fetchFields)`,
`reqMktDepthExchangesAsync` exist; (5)-(7) the 317 cut; (8) the two row rules by execution.

## 10. Words (served by `depth.py`, exact)

The five from his ask, byte for byte:

| Constant | String |
|---|---|
| `FAKE_BANNER` | `FAKE FEED` |
| `WORDS["not_connected"]` | `not connected — IB Gateway not running` |
| `WORDS["no_subscription"]` | `no depth subscription on the IBKR account` |
| `limit_words(n)` | `depth limit reached ({n} symbols) — oldest dropped` |
| `HONESTY` | `resting orders on lit venues only — about half of US volume trades off-exchange; orders can be pulled (spoofing); UNMEASURED — no study says the book predicts price` |

Added by the build (HIS CALL 3 — say the word and they change):

| Constant | String |
|---|---|
| `WORDS["connecting"]` | `connecting to IB Gateway…` |
| `WORDS["upstream_down"]` | `IB Gateway is running but has lost its link to IBKR` |
| `WORDS["waiting"]` | `subscribed — waiting for the first book update` |
| `WORDS["ib_limit"]` | `IBKR refused — its own depth limit is reached` |
| `WORDS["unknown_symbol"]` | `IBKR does not know this symbol` |
| `WORDS["halted"]` | `IBKR halted this book — re-subscribing` |
| `WORDS["pacing"]` | `IBKR pacing limit — slowing down` |
| `WORDS["client_id"]` | `IB Gateway refused — the client id is already in use` |
| `WORDS["competing"]` | `IBKR paused market data — another login is using this username` |
| `WORDS["evicted"]` | `limit_words(max_symbols)` |
| `WORDS["not_subscribed"]` | `not subscribed` |
| `WORDS["service_down"]` | `depth service not running` |
| `WORDS["error"]` | `IBKR error` (detail in `ib_text`) |
| `PULLED_NOTE` | `left the book = cancelled OR traded — the feed does not say which` |
| provider problem | `unknown DEPTH_PROVIDER '{value}' — using the fake feed` |
| row-rule problem | `unknown DEPTH_ROW_RULE '{value}' — using shift` |
| `SANITY_NOTE` | `rows arrived out of price order — this ladder may be wrong` |
| `COVERAGE` | `only the venues named at the top of this panel are in this book — the ones your IBKR depth packages cover; other exchanges' books are not shown` |
| `GATEWAY_READ_ONLY` | `not verifiable from here — tick Read-Only API in IB Gateway` |
| `CORE_MISMATCH` | `the api and the depth service run different builds of depth.py — deploy api and depth together` |
| `TASK_DEAD` | `the depth feed task stopped — restart the depth service` |

The page types only its chrome and three sentences about the browser's OWN link, which no server can serve:
`The book could not be read.` · `The book could not be read — close and reopen 📖 Book.` · `Reconnecting…`

## 11. IB messages → state (`classify_ib_error`)

Source: interactivebrokers.github.io/tws-api/message_codes.html, read 2026-11-29.

| Code | IB's text (short) | state | action | scope |
|---|---|---|---|---|
| 100 | Max rate of messages per second has been exceeded | `pacing` | none | conn |
| 200 | No security definition has been found | `unknown_symbol` | drop_symbol | symbol |
| 309 | Max number (3) of market depth requests has been reached | `ib_limit` | drop_symbol | symbol |
| 316 | Market depth data has been HALTED. Please re-subscribe | `halted` | resubscribe_symbol | symbol |
| 317 | Market depth data has been RESET | leave | none (the provider resets, section 6) | symbol |
| 326 | client id is already in use | `client_id` | none | conn |
| 354, 10090, 10186 | Not subscribed / Part of requested market data is not subscribed / … Delayed market data is not enabled | `no_subscription` | none | symbol |
| 10197 | No market data during competing session | `competing` | none | conn |
| 502, 504, 1300 | Couldn't connect to TWS / Not connected / socket port has been reset | `not_connected` | none | conn |
| 1100, 2110 | Connectivity between IB and TWS lost / broken | `upstream_down` | none | conn |
| 1101, 1102 | Connectivity restored (data lost / maintained) | leave (clears `upstream_down`) | resubscribe_all | conn |
| 2103, 2104, 2105, 2106, 2108, 2158 | farm status lines | leave | ignore | conn |
| any other code whose text contains `not subscribed` | — | `no_subscription` | none | symbol |
| any other code whose text contains `market data permissions`, `additional subscription` or `not supported for this combination` | — | leave | note → `venues_note` | symbol, else conn |
| anything else | — | `error` | none | symbol, else conn |

- **Unverified: 2152, 10089, 10092.** They are NOT on IB's message list as read 2026-11-29 (X9). They are matched by
  TEXT, never by number, and the text rows are a guess. Day one (section 17, step 6) tunes them.
- The `not subscribed` text row is tested first.
- `no_subscription` shows ONLY while the book is empty AND `FIRST_BOOK_WAIT_S` has passed. While rows flow the state
  stays `ok` and IB's sentence goes to `venues_note`: a partial-permission line never blanks a working book (C6).
- A `note` never touches the state: an empty book stays `waiting`, so a closed market plus a "need additional market
  data permissions" line never reads as "no depth subscription on the IBKR account".
- Way back: the first applied op clears `halted` / `waiting` / `no_subscription` / `error` on that symbol, and a
  conn-scope `pacing` / `competing` / `upstream_down`. `not_connected` and `client_id` clear only on a reconnect.

State of an active symbol, first match wins: provider task dead → `error` (`TASK_DEAD`) · connection down →
`connecting` / `client_id` / `not_connected` · conn verdict → `upstream_down` / `competing` / `pacing` · symbol verdict
→ `halted` / `error` · no-permission mark + empty + waited → `no_subscription` · empty → `waiting` · else `ok`.
Not active: `evicted` (with the limit sentence), a dropped name (200 / 309, its final words kept), else `not_subscribed`.

## 12. Licensing

- Exchange depth is licensed for personal, non-display use by HIM. A second viewer = redistribution.
- 2026-12-07, the 🧱 tab's rank (machine-processed books, a derived rank, shown on a screen): Ajay 2026-12-07:
  "I am displaying the data eventually so it doesn't matter" - his reading of the IBKR terms; the sampler runs only
  while the 🧱 tab is open. Nobody else has checked that reading against the IBKR subscriber agreement or Nasdaq's
  derived-data / non-display terms. Nothing derived is stored (his Q9 is open).
- Every route is owner-only through `require_primary_admin` (a dependency, resolved first): anyone else 404, no header
  401, and the service is never called.
- On the page the `📖 Book` button exists only when `is_primary_admin` is true; the server's 404 stays the real gate.
- Nothing is stored. Every JSON answer carries `Cache-Control: no-store, private`.
- Never on the house `/events` bus (it queues every envelope to every tab).
- Do not add a shared-viewer list here (Doug, Chiru, Naresh).

## 13. READ-ONLY — four layers, and what each does NOT prove

| Layer | What it does | What it does NOT prove |
|---|---|---|
| IB Gateway's **Read-Only API** tick | the Gateway refuses every order request on its socket. **The only real control on the live login** | the app cannot see it. The status serves `gateway_read_only` as a sentence, never `true` (C8). Port 4001 is open to every process on this Mac, all arriving as 127.0.0.1 |
| `connectAsync(..., readonly=True)` (a literal, `test_connect_call_carries_readonly_true_as_a_literal`) | skips two start-up requests (open / completed orders) | nothing about the Gateway; any other client can still connect without it |
| The attribute allowlist (`test_attributes_read_off_the_ib_object_a_ticker_and_a_tick_stay_on_the_allowlist`, `test_negative_no_order_token_anywhere_in_the_file`) | our code cannot name an order method: `depth_ibkr.py` touches only `connectAsync`, `disconnect`, `isConnected`, `qualifyContractsAsync`, `reqMktDepth`, `cancelMktDepth`, `reqMktDepthExchangesAsync`, the three events; a ticker's `domTicks`; a tick's six fields | nothing about other programs on this Mac |
| No keys in the container | no `env_file`: no broker key, no Massive key, no Mongo URL | nothing about the Gateway, which needs no key once he is logged in |

`client_sends_orders: false` in the status is a statement about OUR code, kept true by those tests. The paper login
(HIS CALL 1) removes the question entirely.

## 14. Venue coverage (C7)

- Smart depth is "aggregated data from all available exchanges" — available under HIS subscriptions.
- As far as we know (IBKR's pages refused us twice, 2026-11-29; not first-hand), TotalView-OpenView is NASDAQ's OWN
  book. NYSE, NYSE Arca and Cboe books are separate IBKR packages at extra cost.
- So the book may be ONE venue. The panel head prints `venues:` from the served `venues_seen` (nothing when empty);
  the fold carries the `COVERAGE` sentence.
- `info.depth_exchanges` = IBKR's own answer to `reqMktDepthExchanges` (diagnostic only; no state comes from it). It is
  the day-one answer to "which venues does his subscription give depth for".
- The fake feed shows ONE venue (`NSDQ`) on purpose, so the demo promises nothing he may not buy.
- Which packages to buy is HIS CALL 15, before he pays.

## 15. The honesty line, and why

`HONESTY` is served on every payload, byte for byte as his ask gave it, inside the ⓘ fold. Why (spec 1.5):

- No peer-reviewed evidence that lit-book imbalance predicts multi-day returns; every result found is next-tick to
  under 60 minutes (2026-10-01 research).
- About 50.6% of 2025 US volume traded off-exchange; about 40% hits displayed lit liquidity. One venue's book is a slice
  of that.
- Resting orders are not commitments; stops are in no book; institutions hide from it
  (`quote_rule_and_darkpool.md`).
- The resting-liquidity study of 2026-11-24 has no verdict. No study in this repo measures imbalance, add / pull or
  resting size on our names.

So the build ships NO number that claims anything. `added` / `pulled` carry `PULLED_NOTE`: leaving the book is a cancel
OR a trade.

## 16. The stream, its heartbeat, and the page's retry rule (C3)

**Server** (`book_events`, the api): first `: connected`; then every 0.25 s (1 s while `service_down`) it asks the
service with `if_rev`. A moved `rev` → one `event: book`. Nothing moved for `STREAM_PING_S` → `event: hb` with
`data: {}`. The heartbeat is a NAMED event, not an SSE comment: a comment never reaches the page's JavaScript, so the
page could not tell a quiet book from a dead stream (nginx holds a silent stream open up to 30 minutes).

**Page** (`useDepthBook`), one RUN = subscribe POST → one history GET (`step=15`) → one `EventSource`:

| Event | Page does |
|---|---|
| subscribe 404 | `forbidden`: nothing else, ever (no GET, no stream, no retry) |
| subscribe 500 / 429 / network error | the RETRY path |
| `book` | phase `live`, retry count back to 0, last-heard stamped |
| `book` with `not_subscribed` (the service restarted) | ONE re-subscribe POST, at most one per `DEPTH_RESUB_MS` |
| `book` with `evicted` | NOTHING — two tabs would fight over the three IBKR slots |
| `hb` | last-heard stamped |
| `onerror`, `readyState` CLOSED (502 on an api deploy, the 429 cap) | the RETRY path |
| `onerror`, CONNECTING (the browser retries itself) | phase `reconnecting`, ladder cleared |
| no `book` and no `hb` for `DEPTH_STALL_MS` (checked every 5 s) | the RETRY path |

The RETRY path: close the stream, clear the ladder (a frozen ladder must never look live), phase `failed`, wait
`DEPTH_RETRY_DELAYS_MS[n]` (3, 5, 10, 20, 30 s), start a new RUN. After the fifth failed run: phase `gaveUp`, nothing
more is sent until he closes and reopens the Book (HIS CALL 18). The heat store is kept across runs.

Not covered: an api boot longer than 68 s (unmeasured; measuring it means restarting the live api). Observed on the
first deploy after this build:

- api boot to first good answer: ______ s (date: ______)

## 17. The heat's two buckets (C4)

1. **The store bucket, 15 s** (`DEPTH_STORE_STEP_S`). The service keeps one column a second (ring of `HISTORY_MAX_S`).
   The browser never keeps one-second columns: it asks the history route with `step=15` and UPSERTS the answer
   (`depthUpsertCols`: same `t` replaced, newer appended, oldest dropped above `DEPTH_COLS_MAX`). The refresh is clocked
   by the served `col_seq`: when it moved by 15 or more (or went down: a restarted service) → one GET with
   `since = last.t - 1`, so the last partial bucket comes back whole. A gap needs no special case. A whole
   04:00-20:00 day = 3,840 columns, all kept. The chart's heat re-runs about four times a minute, not sixty.
2. **The plot bucket** (`depthHeatBucketSec`) = `max(1, ceil(slotSec * slots / plotW))`, the seconds ONE plot unit
   covers. On a 04:00-20:00 chart 1,100 units wide that is 53 s, the same on the 1-, 5- and 15-min frames (they share
   one 04:00 axis). Columns are re-bucketed to that grid, value = `sum(size * dt) / sum(dt)` (time-weighted), a missing
   price counting 0. A day draws at most 1,087 columns.

Then: rows by `yFor` (the chart's own mapper), intensity `k = 1..5` from the 95th-percentile size, a run-length merge,
and the cap `DEPTH_HEAT_MAX_RECTS` with a stated last step (drop the coldest bucket first; if only `k = 5` is left, keep
the newest). The layer sits under the candles, `pointer-events: none`.

Depth of history: 6.5 h in the service, 16 h 40 m in an open tab. A Book closed and reopened after 10:30 no longer
shows 04:00 (HIS CALL 2).

## 18. Switching the provider or the row rule

Both are one compose line on the `depth` service, then a `depth` deploy. The line must change in BOTH compose files:
main, AND the PRIMARY tree's (`/Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml`) — the deploy script
builds from main but recreates from the primary tree's file.

| Lever | Line | Values |
|---|---|---|
| provider | `DEPTH_PROVIDER: fake` | `fake` · `ibkr` |
| row rule | `DEPTH_ROW_RULE: shift` | `shift` · `overwrite` |
| login | `DEPTH_IB_PORT: "4001"` | `"4001"` live · `"4002"` paper |

From `/Users/ajay/clinet-test`:

```bash
./deploy-cheetah-main.sh depth
```

A junk value never crashes: the provider falls back to `fake` and the row rule to `shift`, and the status `problem`
says so. An open Book survives the restart by itself (the `not_subscribed` re-subscribe).

**api and depth ship together whenever `depth.py` changed** — it is in both images. Otherwise the status says
`core_match: false` and `CORE_MISMATCH`:

```bash
./deploy-cheetah-main.sh api frontend depth
```

## 19. Runbook

Status through the live api (owner header):

```bash
curl -s -H "X-User-Email: <owner email>" http://127.0.0.1:8000/orderflow/depth/status
```

| Read | Healthy | If not |
|---|---|---|
| `conn` | `up` (ibkr) | `down`: Gateway closed or logged out — he logs in; `connecting`: first attempt pending |
| `tasks.provider` / `tasks.ticker` | `alive` | `dead`: every symbol reads `TASK_DEAD`; restart the depth service. `restarts` / `last_error` say why |
| `load.loop_lag_ms_max` | under 1,000 | above a second: raise `cpus` (a compose line, main session) |
| `load.ops_per_s` | any | write it down at the open |
| `sanity` | see section 4 | section 20 step 5 |
| `core_match` | `true` | deploy api and depth together |
| `info.stale_cuts` | 0 | the library changed: re-run the probe |
| `info.reconnects`, `info.last_connect_error` | small | the backoff is climbing: read the logs |

Logs:

```bash
docker logs --tail 200 cheetah-market-app-depth-1
```

The three ways a Book goes quiet, and what the page shows:

| Way | Cause | Page |
|---|---|---|
| the browser gives up (CLOSED) | a 502 during an api deploy, the 429 stream cap | ladder cleared, `The book could not be read.`, retries by itself |
| the browser is retrying (CONNECTING) | a dropped connection | ladder cleared, `Reconnecting…` |
| nothing arrives at all | a stalled api behind nginx's 30-minute read timeout | the 40 s watchdog → the retry path |

And the service-side words: `depth service not running` (container down), `not connected — IB Gateway not running`
(Gateway closed), `IB Gateway is running but has lost its link to IBKR` (1100 / 2110), `the depth feed task stopped —
restart the depth service`.

## 20. Day-one sheet (after his "IBKR is ready")

Fill each blank with what was measured, and the date.

1. He confirms the Gateway's API screen shows Read-Only API ticked. The app cannot see it.
   Confirmed by him: ______ (date: ______)
2. Provider flipped to `ibkr`, `depth` deployed. Commit: ______
3. Status: `conn: up`, `tasks` alive, `core_match: true`.
   `info.depth_exchanges` (IBKR's own venue list for his packages): ______
4. One liquid NASDAQ name WITH him, five levels a side against the Gateway's own book window.
   Name: ______ Match: ______ Panel `venues:` line: ______
5. Row rule, `sanity` after five minutes of RTH on three names:
   `diverged_s`: ______ `shift_violations`: ______ `overwrite_violations`: ______ `max_rows`: ______ `overflow`: ______
   - `diverged_s == 0`: the two readings agree; nothing to decide.
   - `diverged_s > 0`: the reading whose `_violations` is 0 AND whose ladder matched step 4 is right. If that is
     `overwrite`: set `DEPTH_ROW_RULE: overwrite` in both compose files, deploy `depth`.
   - `overflow` climbing with `max_rows > num_rows`: IB does not send the delete for a pushed-off row (the trim is
     doing its job) OR SmartDepth sends more than `num_rows` rows a side (the trim cuts real rows). Tell which by the
     far levels against the Gateway's window.
   - Both `_violations` above 0: neither reading is right as written. Stop, report, keep the fake feed.
   Decision: ______
6. Permission words, one name in a closed session (pre-04:00 or the weekend): must read
   `subscribed — waiting for the first book update`, never `no depth subscription on the IBKR account`.
   Every code and text IBKR sent (`ib_text`, the container log): ______
7. Size unit: best bid / ask size against Massive `/v3/quotes` NBBO size of the same second.
   Shares or round lots: ______
8. A fourth symbol: the oldest drops, no IBKR 309 in the log. Result: ______
9. He quits the Gateway: words within the first backoff step; restarts it: the book returns. Result: ______
10. A 317 during the session: `info.resets` counts it, `sanity.anomalies` does NOT jump, no ghost row.
    Seen: ______
11. Load at the open and at a busy minute: `ops_per_s` ______ `loop_lag_ms_max` ______
12. Price levels that 20 rows give under SmartDepth: ______ → `DEPTH_NUM_ROWS` (HIS CALL 2): ______
13. Written into this file and the memory note: ______

## 21. What is NOT built (his calls)

- Depth on disk (heat across a restart, replay of a past day) — it means storing exchange data.
- Recording the real feed to a file for fixtures — same reason.
- Freeing an IBKR slot after idle minutes — the last three stay until a fourth pushes one out. 2026-12-07: still true
  for his ⤢ books. The 🧱 tab's sampler uses only the slots his books do not hold and cancels its own names after each
  dwell; with all slots held the tab pauses and says so (his call Q6 = a). Its names go first when he opens a book.
- 2026-12-29 — freeing the slot when the shared ⤢ closes: ON HOLD, his call. The page side sits behind
  `DEPTH_RELEASE_ON = false` and sends nothing; no route, no service change, still six routes. Turning it on means building
  the route and one rebuild and restart of the `depth` container (it drops the open books and the heat).
- More than three stocks at once (IBKR quote booster packs, money).
- IBKR's own last trade on the ladder — the mark uses the chart's own last price (Massive).
- Other places to open the book (SEPA Tape tab, a board column).
- The footprint chart (bid × ask volume per price per bar) — a separate ask.
- Any alert, gate, push, sort or size on depth — forbidden except the 🧱 tab's rank (his call 12-07); guards G5, G6
  and G8 pin it (section 22). The one rank lives in `depth_rank.py`, is served by `POST /orderflow/depth/rank` and is
  imported by `OrderFlowTab.tsx` only; no alert, gate, push, size, lane or 🚩 board column reads it.
- 2026-12-08 — 📖 Book lean (`book_lean.md`): a display-only, UNMEASURED, 🔴 outside-GG strip on his ⤢ books. NOT
  built: any alert, gate, push, sort, size, lane or Auto-Pilot input from it, any cut-off beyond the sign, and any
  storage of it (nothing is written to disk; his call).
- Also his: which login (HIS CALL 1), the defaults (2), the added words (3), where the book sits (4), shipping the
  FAKE FEED now (5), the 🧪 Audited cards getting the toggle (11), the 12-01 subscribe date (13), which packages (15),
  the row warning instead of a blank (16), the one-venue fake feed (17), stopping after five retries (18).

## 22. Tests

Backend (`cd backend && .venv/bin/python -m pytest tests/<file> -q -p no:cacheprovider`, caches purged first):

| File | Covers |
|---|---|
| `tests/test_depth_core_2026_11_29.py` | both row rules (C5), `trim`, `levels`, `venues` (C7), `sane`, `aggregate` incl. the scroll-out negative and no-previous `None` (C9a), heat reuse, `downsample`, `pick_step`, NaN scrub, the words byte for byte, `norm_symbol`, `env_provider` / `env_row_rule`, the whole IB table incl. 317 (C2) and the note class (C6), `status_payload` (C8), `book_payload` `rev` (C1), the Book key order (`book_lean` after `agg`, 2026-12-08), `CORE_REV` / `with_core_check` (C9d), fake determinism across `PYTHONHASHSEED`, fake validity over 2,000 steps, replay (`replay_small.jsonl`, `replay_states.jsonl`), lazy `depth_ibkr` import, stdlib-only imports |
| `tests/test_depth_ibkr_2026_11_29.py` | `readonly=True` connect, subscribe / unsubscribe flags, one `on_ops` batch per packet, `domBids` never read, the 317 cut on the critic's packets (C2) with a cut-disabled negative, reconnect backoff, supervision of unknown exceptions (C9b), pacing, no top-level `ib_async` import, the probe script's eight assumptions |
| `tests/test_depth_service_2026_11_29.py` | LRU with cancel-before-request, every state, the note class on an empty book (C6), the way back, 317 words-only (C2), never a blank book, reconnect, `tick_second`, added / pulled after gaps (C9a), row checks and no re-subscribe (C5), `rev` on every visible change and through the HTTP 204 (C1), history, task supervision (C9b), scheduled actions, `load` (C9c), `/status` keys (C8, C9d) |
| `tests/test_depth_compose_2026_11_29.py` | the `depth` block: no `env_file` / `ports` / `volumes` / `depends_on`, provider and row rule in range (C5), no key-like env names, image pins, no `ib_async` in `requirements.txt` |
| `tests/test_depth_api_2026_11_29.py` | the owner gate on all six routes (the sixth, `/rank`, 2026-12-07) (404 / 401, service never called), symbol check, service-down words, `no-store, private`, history pass-through, `core_match` (C9d), `if_rev` and the critic's scenario on `book_events` (C1), the throttle, the `hb` bytes (C3), the 429 cap, gzip off on a real socket |
| `tests/test_depth_guards_2026_11_29.py` | on disk, passes. **G1** read-only: no order method named anywhere in the depth files · **G2** the attribute allowlist on the IB object, a ticker and a tick · **G3** `readonly=True` as a literal on the connect call · **G4** the IB library stays in its two files · **G5** no depth import outside the depth files (any form: `import`, `from`, relative, `import_module` / `__import__`, an attribute chain after `import orderflow`, `from orderflow import *` — added 2026-11-29), explicit per area: trading, push, events, supply_demand, chart_maps, growth, every `*alert*` file, the live paths, `main.py` · **G6** no side door (route prefix, service-url env name, service address) · **G7** the depth files' import lists · **G8** the FE import fence (`GajjalaWatchTile` and `GajjalaBoard` import no depth file; no alert / sort / push / notif file does) · **G9** no typed `read_only` key (C8) · **G10** the row check never re-subscribes, apply never trims (C5) · **G11** the FE stall window vs the server heartbeat, and `DEPTH_HB_EVENT` == `STREAM_HB_EVENT` (C3). 2026-12-07: `depth_rank.py` joins the depth files (G1, G5, G6; G7 = stdlib + `depth`; the service may import it); `lib/depthRank.ts` and `hooks/useDepthRank.ts` join the FE depth files and only `OrderFlowTab.tsx` may import them (G8; an alert / push / sort / notif / gate / size file, the 🚩 board, the Watch board and the page all bite); an alert / push / gate / size backend file importing `depth_rank` bites (G5). 2026-12-08: `lib/depthLean.ts` and `components/DepthLean.tsx` join the FE depth files (G8; `AlertsPanel.tsx` or `GajjalaBoard.tsx` importing either bites). Every guard has planted-in-memory negatives that prove it bites |
| `tests/test_depth_rank_2026_12_07.py` | 2026-12-07 🧱 tab: `summarise` golden, the median ignores a 1-s flash, untouched = 0 when the wall leaves for one second or scrolls out, a wall traded into falls, `order_key` for all three keys, `aggregate` the only imbalance source, the words byte for byte; slots and roles (the sampler never takes his book slot), passes (rows only from the latest completed pass), the lease, 309 skip, `MAX_SYMBOLS_HARD`, a bad `by` |
| `tests/test_depth_rank_api_2026_12_07.py` | 2026-12-07: `POST /orderflow/depth/rank` owner 200 / others 404 / no header 401 (service never called), service-down words, bytes unchanged, never on `/events`, no shadowing of the symbol routes |
| `tests/test_depth_rank_pins_2026_12_07.py` | 2026-12-07: `RANK_LEASE_TTL_S == live_hub.INTEREST_TTL_SEC`, `TAB_META.order_flow.label == RANK_TAB_LABEL`, his calls (Q3 `wall_untouched`, top 5, Q5 dwell 30 MINE, Q6 = a so no `RANK_IDLE_READ_S`, Q9 open so no write and no per-sample file), `depth_rank.md` quotes every served rank word, the amended section-21 line |
| `tests/test_depth_lean_2026_12_08.py` | 2026-12-08 📖 Book lean: golden and mirror, the identity (fair price inside the spread), side decided before rounding, the five blank reasons, no float constant / no cut-off beyond the sign, the words byte for byte, the 60-slot strip (end second, gaps, future and stale cells never served), `book_lean` after `agg` only while `ok`, one cell a second on his book only (never a sampler name), a still book repeats its reading, every cell moves `rev`, the HTTP book / subscribe |
| `tests/test_depth_lean_pins_2026_12_08.py` | 2026-12-08 📖 Book lean L1-L9: the backend and FE fences (the lean names live in `depth.py` / `depth_service.py` and five FE files only; `tomorrow_bias.py`'s look-alike names do not bite), no new door (six routes each side, five image files, 3 slots), nothing stored, sign only (AST: no float constant, no cut-off; no 0.5 in the FE), the cell rides `col_seq` behind `role == book` and `on_ops` is untouched, `book_lean.md` quotes every served word, his `HONESTY` untouched, the served fixture equals a fresh build and holds every mark (it is also the fixture's generator: `--write`). Planted negatives for each |
| `tests/test_depth_e2e_2026_11_29.py` | on disk, passes: the critic's scenario on the REAL manager, replay feed, service app and `book_events` (C1, C6) |
| `tests/test_sse_not_gzipped_2026_09_23.py` | `orderflow/depth_api.py` is the seventh SSE site (6 -> 7, 2026-11-29); its stream uses the shared `SSE_HEADERS` |

Frontend (`cd frontend && rtk proxy npx vitest run --reporter=dot <files>`):

| File | Covers |
|---|---|
| `src/lib/depthBook.test.ts` | parsers, `depthUpsertCols` and the 3,840-column day (C4), bar / price / last-mark helpers |
| `src/hooks/useDepthBook.test.tsx` | happy path, 404 forbidden, the heat clock (C4), the dead stream: CLOSED, CONNECTING, watchdog, five retries then `gaveUp`, `not_subscribed` once, never on `evicted` (C3) |
| `src/components/DepthLadder.test.tsx` | sides, order, bars, cum, venue tag, last mark, served words instead of an empty table |
| `src/components/DepthBookSlot.test.tsx` | owner gate (no fetch when disabled), banner outside the fold, honesty + coverage inside (C7), `venues:` head, sanity line (C5), link lines (C3) |
| `src/lib/depthHeat.test.ts` | rect golden, the plot bucket (C4), time-weighted buckets, intensity, merge, the cap's last step |
| `src/components/PatternChart.depthHeat.test.tsx` | byte-identical without the prop, the layer before the candles, no axis = nothing |
| `src/components/GajjalaWatchTile.book.test.tsx`, `src/components/GgCardView.book.test.tsx` | the slot only in the ⤢ view, no new fetch without `book`, the assignability pin |
| `src/lib/depthRank.test.ts`, `src/hooks/useDepthRank.test.tsx`, `src/components/OrderFlowTab.test.tsx`, `src/lib/chartMaps.orderFlow_2026_12_07.test.ts` | 2026-12-07 🧱 tab: parser drops bad rows, 5 rows + the rest fold with ages, untouched never without its % from mid, FAKE banner, notes in the fold only, no POST for a non-owner / while hidden / for an empty Watch, the served `by`, the tab registry and the focus deep link |
| `src/lib/depthLean.test.ts`, `src/components/DepthLean.test.tsx` | 2026-12-08 📖 Book lean: the parser drops junk (never throws), the bar from the served mark (never the number), the served reason words, no comparison against 0.5 and no imports, the CSS no-wrap pin; the 60-slot strip, `data-lean` (never `data-side`), bar counts equal the served mark counts, blank / gap slots |
| `src/components/DepthLean.served_2026_12_08.test.tsx` | 2026-12-08: the REAL served payloads (`__fixtures__/book_lean_served_2026_12_08.json`, written by the real manager) through `parseDepthBook` + `<DepthLadder>`: bar counts equal mark counts, blank slots shaded with the served reason, gaps empty, the lean between `mid` and the first bid, the locked headline |
| `src/components/GajjalaBoard.book_2026_11_29.test.tsx` | the 🚩 and 🧪 Audited card ⤢: the primary admin sees `📖 Book`; a co-owner, a normal user and no user do NOT, and send no depth request |
