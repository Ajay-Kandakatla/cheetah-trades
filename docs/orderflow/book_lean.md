# 📖 Book lean — a size-weighted fair price inside the spread, once a second (2026-12-08)

**READ THIS FIRST.** Ajay 2026-12-08 ~14:50 ET, as relayed to the build (not re-heard; gate G0 — nothing is committed,
pushed or deployed until he confirms the ask and the pick):

> "reg the order flow can you implement a bullish vs bearish signal realtime sec on sec calculation based on ask vs spread."

Pick card (as reported): "Book lean (microprice)" — each second the sizes on the best bid vs the best ask put a fair
price inside the spread; closer to the ask = buyers (green), closer to the bid = sellers (red). The placement question
closed unanswered, so the default was built: inside the 📖 Book panel, right under the Spread / Imbalance row (between
the asks and the bids), two fixed-height lines and a strip of the last 60 one-second bars.

🔴 OUTSIDE Gajjala (rule T2 "I don't use level2 at all", `docs/orderflow/depth_rank.md`). **DISPLAY ONLY.**
**UNMEASURED.** Never an alert, gate, push, sort, size, Auto-Pilot input or "Enter now" verdict. Owner only (it lives
inside the owner-only 📖 Book). Spec: `scratchpad/booklean/spec.md` rev 2 of the 2026-12-08 session (critique C1-C11
applied). The parent build: `docs/orderflow/depth_book.md`.

---

## 1. The number

Input = the two best LEVELS of the live book (`Book.levels(SIDE_BID)[0]`, `Book.levels(SIDE_ASK)[0]`: one row per
price, sizes summed over venues, size ≤ 0 dropped).

```
lean  = bid_size / (bid_size + ask_size)
micro = (bid * ask_size + ask * bid_size) / (bid_size + ask_size)
```

- **Identity.** `lean == (micro − bid) / (ask − bid)`: the lean IS how far the fair price sits from the bid toward the
  ask, 0 = on the bid, 1 = on the ask. Pinned over 500 seeded random books (`test_depth_lean_2026_12_08.py`).
- **More size on the bid pushes the fair price toward the ask** (buyers), more on the ask pushes it toward the bid
  (sellers). Equal sizes sit exactly at the mid.
- **The sign rule.** The side is decided by comparing the two SIZES, before any rounding: `buy` if
  `bid_size > ask_size`, `sell` if `<`, `even` if equal. No band, no minimum size, no minimum gap, no smoothing — those
  would be invented thresholds (Rule #1). The function body holds no float constant (pin L5).
- **Rounding.** Served `lean` to `BOOK_LEAN_DP` (4) places and `micro` to `BOOK_LEAN_MICRO_DP` (6), AFTER the side is
  decided. So 100,001 vs 100,000 serves `lean 0.5` and `side buy` — the two sizes are printed beside the dot, so he
  sees why.
- **The snapshot instant.** One reading a second, in `DepthManager.tick_second`, on the book as it stands at that
  tick — the same instant as the per-second `aggregate` (the Imbalance %) and the heat column. Not an average inside
  the second.
- **What it is called.** The formula is what Stoikov (2018) calls the weighted mid-price. Stoikov's paper proposes a
  different, fitted estimator as his micro-price; this build is the weighted mid-price, not his micro-price. The label is
  "Book lean … size-weighted fair price" everywhere.

## 2. A still second (C1)

A second with no book change gets the SAME reading as the second before — the standing quote is read again, exactly
like `aggregate` and `heat_column`. There is no "quiet" reason. On a book whose best bid and ask rarely move (BNAI /
SPWR type) the strip is a run of equal bars that steps when the best bid or ask changes; on a busy book (MYSE type) a
new bar each second. That is the true picture of a still quote. Whether still seconds should be MARKED is HIS CALL 3.

## 3. No reading — the five reasons

A blank reading carries `None` in every number — never a made-up 0.5. Checked in this order:

| `why` | When | Served words |
|---|---|---|
| `one_side` | a side has no level, or its best price is not a finite number above 0 | `no bid or no ask showing` |
| `no_size` | a best size is not finite or ≤ 0, or the sum is not finite (cannot come out of the real `Book`, which drops size ≤ 0; proved on the pure function) | `no size on the best bid or ask` |
| `crossed` | ask below bid | `bid is above ask (crossed book)` |
| `locked` | ask equal to bid | `bid equals ask (locked book)` |
| `gap` | no cell for that second (the book was not `ok`, was empty, the connection was down, or the ticker was late) | `nothing sampled this second` |

On the strip a blank reason is a shaded slot and `gap` is an empty slot.

## 4. Payload

Inside the book payload, right after `agg`, only while `state == "ok"` and only on his books (`role == book`; the 🧱
sampler's names never get a cell). Every other state, and the service-down payload, carry `book_lean: null` (one
shape).

```
book_lean: label, tag, step_s, span_s, now, lean, mark, whys, what, honesty
now:       t, as_of_et, bid, ask, bid_size, ask_size, micro, lean, side, why, pct, text, detail, title
```

- `lean` / `mark`: exactly `BOOK_LEAN_STRIP_S` (60) slots, oldest first. A valued slot = the lean and its side; a
  blank slot = `null` and its reason; no cell = `null` and `gap`. A cell older than the window, or ahead of the
  clock, is never served.
- The strip's END second = the newest cell's second when it is at most `HEAT_STEP_S` behind the clock (the tick for
  the current second may not have run yet), else the clock's second (a late or dead ticker shows as `gap`, never as
  current).
- `now` IS the end slot: the headline words and the newest bar are the same cell and cannot disagree. Both are
  per-second, so they can trail the 4 Hz ladder rows by up to a second, like the Imbalance %.
- It rides the existing once-a-second frame: the cell is appended beside `col_seq += 1`, and `col_seq` is in the `rev`
  signature, so every new cell moves `rev` and is never hidden behind a 204 (pin L6). No new route, stream, task or
  subscription.

## 5. Every served word (from `backend/orderflow/depth.py`, byte for byte; the FE types none of them)

| Constant | String |
|---|---|
| `BOOK_LEAN_LABEL` | `Book lean` |
| `BOOK_LEAN_TAG` | `UNMEASURED` |
| `BOOK_LEAN_TEXT_BUY` | `🟢 buyers lean` |
| `BOOK_LEAN_TEXT_SELL` | `🔴 sellers lean` |
| `BOOK_LEAN_TEXT_EVEN` | `⚪ even` |
| `BOOK_LEAN_TEXT_BLANK` | `⚪ no reading` |
| `BOOK_LEAN_DETAIL` | `best bid {bid_size} vs best ask {ask_size} only` |
| `BOOK_LEAN_TITLE` | `{text} · {detail} · fair price {micro}, {pct}% of the way from the bid to the ask · {as_of}` |
| `BOOK_LEAN_TITLE_BLANK` | `{text} · {detail} · {as_of}` |

`{bid_size}` / `{ask_size}`: a whole number prints as `200` / `37,974`, anything else with two places. `{micro}`: four
places. `{pct}`: the served lean × 100, rounded — the percent of the way from the bid to the ask, one scale for both
sides. `{as_of}`: the ET stamp of the end second (Rule #7).

The two ⓘ fold sentences (below his `HONESTY` line):

`BOOK_LEAN_WHAT`:

> Book lean: once a second, the shares on the best bid and the best ask place a size-weighted fair price inside the spread. More on the bid puts it nearer the ask (🟢 buyers); more on the ask, nearer the bid (🔴 sellers); equal sizes sit at the mid (grey tick). Each bar is the quote standing at that second, so a still book repeats its bar. Best prices only: it can point the other way from the Imbalance % above (10 price levels a side), and one small order can flip it. Shaded slot = no reading (a side was empty, or bid and ask touched or crossed); empty slot = nothing sampled.

`BOOK_LEAN_HONESTY`:

> Book lean reads the best bid and best ask sizes only; resting size can be pulled, and the venues in this book are a slice of the market. Published studies of this kind of imbalance used large liquid stocks — none we have read covers thin small-cap books, and nothing here is measured on your names. UNMEASURED. Not advice.

The `AGG_LEVELS` count inside `BOOK_LEAN_WHAT` comes from the constant (an f-string), never a typed number; the word
"Imbalance" is the FE's `DEPTH_UI.imbalance` and pin L7 keeps the two equal.

## 6. Why the colour can disagree with the Imbalance % above it

The Imbalance % sums `AGG_LEVELS` price levels a side; the lean reads the best bid and best ask only. Size resting one
tick back counts in the first and not in the second, so the two can point opposite ways in the same second — the
detail line names its scope (`best bid … vs best ask … only`) and prints the two sizes that decided it (C3, C4). On a
thin book one small order on either best price can flip the colour, because no minimum size or gap is applied (that
would be a threshold). How often either happens on his names is described in the spec's one-window probe and is NOT
printed here: no such number ships without a re-runnable script, a CI and a placebo.

## 7. What the research says, and why none of it transfers

- Gould & Bonart, "Queue Imbalance as a One-Tick-Ahead Price Predictor in a Limit Order Book", arXiv 1512.03492: ten
  liquid Nasdaq stocks; the abstract's words are a "considerable" improvement for large-tick stocks and a "moderate" one
  for small-tick stocks. (In-house check: liquid names priced well above $5.)
- Lipton, Pesavento & Sotiropoulos, "Trade arrival dynamics and quote imbalance in a limit order book", arXiv 1312.0514:
  one stock (VOD.L, Q1 2012). From the paper body (in-house verified): the expected move is "typically well below the
  bid-ask spread", and it is not "a straightforward statistical arbitrage". OUR inference, not the paper's words: it
  would not pay a buyer who pays the ask.
- Cont, Cucuringu & Zhang, arXiv 2112.13213: the one-minute forecast result on order-flow imbalance. Context only.
- Stoikov, "The micro-price: a high-frequency estimator of future prices", Quantitative Finance 18(12) 1959-1966 (2018).
  The abstract says his fitted micro-price is a better predictor of short-term prices than the mid-price or the
  weighted mid-price. "Noisy" and "counter-intuitive" for the weighted mid are from his slides, not the abstract.
- **Transfer.** Every sample above is large liquid stocks; none includes a stock under $5 (none under $5 in any of
  them). His books are thin small caps — some under $5, some several ticks wide. None of it carries over without
  measuring on his names.
- The house line already draws this boundary: `depth_book.md` §15, every result found is next-tick to under 60
  minutes, and his `HONESTY` line says no study says the book predicts price.

**Why the served line cites none of it.** `HONESTY` is HIS wording ("no study says the book predicts price") and sits in
the same fold. A served sentence quoting a study would contradict it, and no sample transfers to his names. So
`BOOK_LEAN_HONESTY` states no finding of any study, never says "a little", "predicts" or "pays", and names no author.
Which line bends, if any, is HIS CALL 10.

## 8. Licence, storage, what is NOT built

- **Licence stance** (unchanged): his reading, display use, his own open books only. No new subscription; the 3-slot
  cap (`MAX_SYMBOLS_DEFAULT`) is unchanged; the 🧱 sampler is untouched (its names never get a cell). The 60 cells keep
  filling in memory while a book stays subscribed after he closes the panel, like `agg` today (HIS CALL 5).
- **Nothing is stored.** The 60 cells live in memory per book and die with a restart. His Q9 ("store derived numbers")
  is still open. A same-day look IS possible without storage — the in-memory ring keeps `HISTORY_MAX_S` (6.5 h) of
  1-second columns, top of book included, readable through `/history?step=1` — but no such study was done, so the read
  stays UNMEASURED (HIS CALL 8).
- **Not built:** marking still seconds (HIS CALL 3); deeper levels, an average inside the second or a longer strip
  (HIS CALL 7); any band, minimum size or gap (HIS CALL 11); a toggle or a placement below the ladder (HIS CALL 2); any
  alert, gate, push, sort, size, lane or 🚩 board column on the lean (forbidden; pins L1 / L2 and guard G8).

## 9. HIS CALL

1. **Go (C2).** The book-lean ask and the "Book lean (microprice)" pick reached the build only through the workflow
   text and a Claude-written memory note. Nothing is committed or deployed until he confirms both.
2. **Placement.** Built: inside 📖 Book, right under the Spread / Imbalance row. Options: below the ladder, or its own
   toggle like `heat`.
3. **A still second.** (a) Built: the standing quote is read again. (b) Mark still seconds — a hollow bar, or "same N s"
   on line 2. (c) Grey "no book change this second" — blanks most seconds on still books.
4. **The name.** His card said "microprice"; the formula is the weighted mid-price, not Stoikov's micro-price.
5. **Licence.** Cells keep filling while a book stays subscribed after the panel closes; stricter = only seconds the
   panel read.
6. **Locked book** (bid == ask) = no reading.
7. **Top of book only, one snapshot a second, 60 s** — as his card says.
8. **Measurement.** Stays UNMEASURED by choice. A same-day study from the in-memory ring is possible with nothing
   stored; a real one needs many sessions and names, a CI, a placebo and expectancy after the spread (`/measure`), and
   multi-day needs derived numbers stored (his Q9, open).
9. **What line 2 prints.** Built: the two sizes with their scope; the percent and the fair price are in the hover title
   and the bar. Alternatives: the fair price, or the percent, in its place.
10. **Which honesty line bends.** (a) Built: his `HONESTY` untouched, the lean's line cites no finding. (b) Reword
    `HONESTY` to say "on your names". (c) (b) plus the research sentence in the fold.
11. **One round lot decides the colour.** No minimum size gap is built — it would be an invented threshold. If he wants
    one, he names the number.
12. **Even = grey** whenever the two sizes are equal.
13. **Deploy.** `depth.py` changed, so api and depth ship together and his live books restart: after 16:00 ET, on his
    "push to main" (main session).

## 10. Tests

| File | Covers |
|---|---|
| `backend/tests/test_depth_lean_2026_12_08.py` | the pure reading (golden, mirror, identity, equal sizes, side before rounding, every blank reason, no cut-off beyond the sign, no `quiet`), the words row by row, the served strip (keys, 60 slots, the end second, gaps, never NaN), `book_payload` key order and states, the manager wiring (one cell a second on his book only, a still book repeats its reading, every cell moves `rev`, sampler names never, down seconds = gap), HTTP, the fake feed |
| `backend/tests/test_depth_lean_pins_2026_12_08.py` | L1 backend fence · L2 FE fence · L3 no new door (six routes each side, five image files, 3 slots) · L4 nothing stored · L5 sign only (no float constant, size-vs-size / price-vs-price / 0 / `is None` compares; no 0.5 in the FE) · L6 the cell rides `col_seq` behind `role == book`, `on_ops` untouched · L7 this doc quotes every served word, his `HONESTY` untouched, the FE Imbalance word · L8 the served fixture equals a fresh build and holds every mark · L9 the file itself. Every check has planted negatives. Also the fixture generator (`--write`) |
| `backend/tests/test_depth_guards_2026_11_29.py` | G8: `lib/depthLean.ts` and `components/DepthLean.tsx` join the FE depth files (ten), two planted importers bite |
| `backend/tests/test_depth_core_2026_11_29.py` | `BOOK_KEYS` gains `book_lean` after `agg` |
| `frontend/src/lib/depthLean.test.ts` | parser (round trip, length mismatch, junk → null, never throws), `depthLeanBar` (the mark decides, 2 dp), `depthLeanWhy`, source hygiene, the CSS pin (two-class nowrap rules) |
| `frontend/src/components/DepthLean.test.tsx` | 60 slots, served words only, `data-lean` (never `data-side`), bars by mark, fixed-height lines always in the DOM |
| `frontend/src/components/DepthLean.served_2026_12_08.test.tsx` | the REAL served payloads (fixture) through `parseDepthBook` + `<DepthLadder>`: bar counts = mark counts, blank slots shaded with the served why, gaps empty, the ladder order, the locked headline |
| `frontend/src/lib/depthBook.test.ts`, `DepthLadder.test.tsx`, `DepthBookSlot.test.tsx` | `book_lean` parsed or null; the ladder child order with and without it; the fold holds both sentences, the tag outside it |

The fixture `frontend/src/components/__fixtures__/book_lean_served_2026_12_08.json` is generated, never hand-edited:

```bash
cd backend && .venv/bin/python tests/test_depth_lean_pins_2026_12_08.py --write
```

## 11. Fake-feed e2e (throwaway container)

Run 2026-12-08 16:13 ET (Tuesday, outside 09:30-16:00 ET), spec §5.3: its own image `cheetah-depth-booklean:e2e` built from this worktree's `Dockerfile.depth`, container `booklean-e2e-depth` (`--cpus 0.5`, fake provider, 127.0.0.1:18010 only), probe `scratchpad/booklean/e2e_probe.py` (stdlib; reads `/book/{sym}` every 0.25 s for 10 s). Image and container removed after; `cheetah-market-app-depth-1` unchanged (same id, same uptime). Transcript:

```
2 1613
sha256:dd08786c9d5f27ffd4f6dd126bb7a0fe0cdd1a30ed5c95f8d91634a1b819d9b7
16aa748f8fa6494210fe106f141cfdb62580bdd82eb937e5852598ddcde0e251
60 57253510
status provider=fake client_sends_orders=False core_rev=57253510
sym    reads  distinct_now_t  consecutive  nongap_first->last  buy  sell  even  blank  gap  distinct_lean  detail
LEANA     38              11  True                0->10           8     2     0      0   50              9  best bid 500 vs best ask 1,100 only
LEANB     38              11  True                0->10           3     7     0      0   50              9  best bid 1,000 vs best ask 1,100 only
N /book/NOPE state=not_subscribed book_lean=None
PASS
exit=0
booklean-e2e-depth
Untagged: cheetah-depth-booklean:e2e
Deleted: sha256:dd08786c9d5f27ffd4f6dd126bb7a0fe0cdd1a30ed5c95f8d91634a1b819d9b7
c9c89badaf8b cheetah-market-app-depth-1 Up 16 hours
```

The buy / sell / blank counts are printed, not required: the fake feed draws no blank second, which is why the blank path is proved by the served fixture (pin L8 and `DepthLean.served_2026_12_08.test.tsx`).
