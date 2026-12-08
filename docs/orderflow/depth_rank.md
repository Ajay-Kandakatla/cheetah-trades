# 🧱 Order Flow tab — the book rank (2026-12-07)

**READ THIS FIRST.** Ajay, 2026-12-07, verbatim: *"Firstly tell me if we can use this on Gajjals to project real time
updates.. Secondly.. Research the best way others are using order flow and create a new tab for order flow for strategy
to pick stock give me the top list of 5 based on most monstrous order book.. Looks for other traders who use this
concept and how they use it and create the strategy"*. Then, on building it: *"I am just finding an alternative way so
we should be good just built it"*.

🔴 OUTSIDE Gajjala's playbook — rule T2, "I don't use level2 at all" (`backend/chart_maps/gajjala/verified_rules.json`).
**UNMEASURED. Owner-only research display. READ-ONLY.** Nothing on this tab alerts, gates, pushes, sizes or places a
trade; no lane and no 🚩 board column reads it. The guards in `backend/tests/test_depth_guards_2026_11_29.py` (G5, G7,
G8) and the pins in `backend/tests/test_depth_rank_pins_2026_12_07.py` enforce it. It is the ONE exception to the
"no sort on depth" rule of `depth_book.md` section 21 (his call Q1).

Spec: `eod-audits/research/2026-12-07_orderflow_tab/spec.md` (revision 2, critique C1-C12 applied). The book itself
(IBKR depth, the service, the ⤢ 📖 Book) is `docs/orderflow/depth_book.md`.

---

## 1. Facts this rests on

- Depth slots: `MAX_SYMBOLS_DEFAULT 3`, `MAX_SYMBOLS_HARD 60` (`depth.py`); compose `DEPTH_MAX_SYMBOLS "3"`,
  `DEPTH_NUM_ROWS "20"`. The account's real cap is NOT probed yet (P0-c, section 8).
- The service keeps one `HeatCol` per second per name in memory (`HISTORY_MAX_S 23_400`); `_forget()` drops the whole
  ring. There is no unsubscribe route. ChartMaps mounts ONE tab at a time, so opening 🧱 closes every ⤢ stream.
- Pacing: `IB_MAX_REQ_PER_S 5`; a swap is cancel + qualify + `reqMktDepth`, at least ~0.6 s of pacing.
- Live feed, first hand (12-07 14:10 ET, RTH, 49 names, 3 at a time, 5 s dwell, ONE run): every name returned 20 bid +
  20 ask rows within 5 s (settle time UNMEASURED — 5 s is only an upper bound). IBKR message 2152: depth comes from
  NASDAQ + IEX only. The venue list per name is MPIDs plus top-of-book quotes from other venues, 6–19 per name.
- **Every key is biased by share price** (Spearman ρ vs last price, n = 49, the same run):

| key | ρ vs price | top names |
|---|---|---|
| book $ | +0.83 | CRWV $45.72, QNT $50.72, CCTG, QXL, ARQQ |
| largest level $ (peak; untouched $ ≤ peak, its own ρ not measured) | +0.60 | |
| largest level in shares | −0.67 | ZYN $0.43, ZCMD $0.05, LOOP $0.15, INTZ $0.19, CHGA $1.27 |
| abs(imbalance) | −0.38 | |
| ÷ float or ÷ day volume | not measured | |

- Research (cited in the spec): nobody picks stocks by book size — the scanner picks the stock and L2 times the entry
  (Warrior, SMB, Humbled Trader). Book / order-flow imbalance predicts the next tick to under 60 min (Cont-Kukanov-Stoikov
  2014; Gould-Bonart 2015). Deeper books come before LOWER volatility (CKS 2014; Ahn-Bae-Chan 2001). Walls mark levels
  (Kavajecz-Odders-White 2004). More than 1/3 of limit orders are cancelled within 2 s (Hasbrouck-Saar 2009). Spoofing
  targets small, cheap, volatile names, often outside regular hours (Lee-Eom-Park 2013; SEC). Off-exchange trading was
  50.6 % of 2025 volume (Cboe).
- House cousins, all measured, none with an edge: the 🧲 VPA absorption tag INVERTED (−0.09 % vs +1.68 %); POC rules
  8 of 8 NULL; resting-liquidity levels stopped at the random-walk null with no verdict; Deep Demand, Zone pad and
  Enterable found no edge. There is no in-repo study of book imbalance, add / pull or resting size.

## 2. What it answers

1. **"Use this on Gajjala's to project real time updates"** has two readings:
   - (a) the L2 book on the 🚩 / 👀 cards: built, on main (the ⤢ 📖 Book, one per card, owner-only, ~4 Hz, at most
     3 at once). The main session reports the live depth service up with `provider = ibkr` and `/status` connected
     (P0-a, 12-07).
   - (b) IBKR L1 live prices on the cards while the Massive socket is blind (15.27 %): NOT built. It needs
     `reqMktData`, outside the G2 read allowlist (his call Q13, open).
2. **Supported:** the book as a read, seconds to under an hour, on names already picked. **Not supported:** the book as
   a stock picker — no study, no practitioner does it, and a deep book means smaller moves. So the tab never picks the
   names: 👀 Watch does.

## 3. The score (`backend/orderflow/depth_rank.py`, pure: stdlib + `depth.py`)

Window = the ring columns of one sample: from the first column where both sides are non-empty, for `RANK_DWELL_S`
seconds. Each column's levels are rebuilt from the `HeatCol` arrays (bids best-first) and passed to the ONE engine,
`depth.aggregate()`.

- `book_usd` = median over the window of Σ price × size, both sides, all shown levels (also `bid_usd`, `ask_usd`,
  `bid_sh`, `ask_sh`). The median stops a 1–2 s flash from counting.
- `imbalance_pct` = median of `aggregate()["imbalance_pct"]` (shares, `AGG_LEVELS`), (bid − ask) / (bid + ask).
- `wall` = argmax over both sides and every price p of p × min over the window of size(p) (size 0 in any second p is
  absent): `{side, price, untouched_sh, untouched_usd, peak_sh, dist_pct}`, `dist_pct` = (price − mid) / mid × 100 at
  the last column.
  - **"Untouched"** is the size that never left and was never traded into. A fill and a cancel both lower it
    (`PULLED_NOTE`). So a wall being traded into scores LOW and a quiet wall far from price scores HIGH; a price that
    scrolls out of the 20 rows counts as gone; a top-of-book quote from another venue leaving the inside lowers the
    merged level. It is NOT a real-vs-fake test, and it ranks quiet books first — `dist_pct` is always shown beside it.
- `wall_now` = the largest level by $ in the last column, with `held_s` (trailing seconds present at that price).
- `added_*` / `pulled_*` = Σ of `aggregate(col_i, col_{i−1})` over the window, shown with `PULLED_NOTE`.
- `spread_pct`, `mid` from the last column; `venues_seen` from `Book.venues()`; `sane` from `Book.sane()`.
- **No threshold anywhere.** A name is unranked when its state is not ok or it has no window.

Order keys (`RANK_BY`), ties by symbol:

| key | order |
|---|---|
| `wall_untouched` (**default, his Q3 = a**) | −untouched $, −book $, symbol |
| `book_usd` | −book $, −untouched $, symbol |
| `imbalance` | −abs(imbalance), −book $, symbol; no imbalance sorts last |

Constants: `RANK_TOP_N = 5` (his "top list of 5") · `RANK_DWELL_S = 30` (MINE — his Q5 took the build value; P0-b settle
probe pending RTH) · `RANK_LEASE_TTL_S = 60` (= `live_hub.INTEREST_TTL_SEC`, pinned) · `RANK_BY_DEFAULT =
"wall_untouched"` (his Q3) · `RANK_TAB_LABEL` = `TAB_META.order_flow.label` (pinned) · `RANK_RULE_REV` = sha1[:12] of the
module source. There is NO `RANK_IDLE_READ_S` (his Q6 = a; pinned absent).

## 4. Words (served by `depth_rank.py`, exact; shown only inside the ⓘ fold)

```
RANK_UNMEASURED = UNMEASURED — no study shows a big order book picks a winner. Research display only: nothing here alerts, gates, pushes or sizes a trade.
RANK_GG_NOTE = 🔴 Outside Gajjala's playbook — he says "I don't use level2 at all". Your 👀 Watch picks the names; this only shows their books.
RANK_DEPTH_NOTE = A deep book usually means smaller moves, not bigger ones (Cont-Kukanov-Stoikov 2014; Ahn-Bae-Chan 2001).
RANK_BAIT_NOTE = Orders can be pulled any second — about 1 in 3 limit orders is cancelled within 2 s (Hasbrouck-Saar 2009). Thin, pre-market and after-hours books carry the most fake size. "Untouched" counts only size that stayed every second of the sample: a fill and a cancel look the same here, so a wall being traded into scores LOW and a quiet wall far from price scores HIGH. A price that scrolled out of view counts as gone.
RANK_VENUE_NOTE = Depth comes from Nasdaq and IEX only. The other names in the venue list are market makers and best-price quotes from other exchanges; those quotes vanish when they leave the best price, and that counts as gone.
RANK_PRICE_NOTE = Every order is biased by share price: dollars favour high-priced names, shares favour sub-dollar names. Compare names at a similar price.
RANK_NULLS_NOTE = Nothing on this tab is measured. Cousins we did measure: our bar-based absorption tag tested INVERTED (−0.09% vs +1.68%, 11-30); all 8 POC rules tested NULL; resting-liquidity levels stopped at the random-walk check with no verdict (11-24); the demand-zone reversal reads Deep Demand, Zone pad and Enterable found no edge.
RANK_IDLE = paused — open this tab to sample books
RANK_NO_SLOT = paused — all {n} depth slots hold your 📖 books; this tab never takes one
```

Reused from `depth.py`: `HONESTY`, `COVERAGE`, `PULLED_NOTE`, `FAKE_BANNER`, `state_words()`. The pins file checks
that every line above equals the served word byte for byte.

## 5. Universe, rotation, slots, passes, sessions (`backend/orderflow/depth_service.py`)

- **Universe** = your 👀 Watch names (the ones you added — `useGgwList().symbols`, not the board's 🤖 / 🎯 / 📅 / ✅ / 🌆
  seat rows), up to the service cap `MAX_SYMBOLS_HARD` (his Q4), POSTed by the tab. More than `MAX_SYMBOLS_HARD` → 400;
  bad symbols are refused by `norm_symbol`. (2026-12-07: wording corrected to match `OrderFlowTab.tsx`, critic #6.)
- **Roles:** each active name is `book` (his ⤢ 📖) or `sampler` (the tab's). Opening a book on a sampler name promotes
  it and keeps its ring. Eviction takes sampler names first, then the old LRU over books; a sampler name evicted for his
  book never shows an evicted notice.
- **Slots (his Q6 = a):** the sampler uses only `max − active` free slots and never takes a slot that holds his book,
  read or unread. With every slot held the tab pauses with `RANK_NO_SLOT`. (Q6 b — taking an idle book slot, which
  would drop that book's heat history — is NOT built.)
- **Lease (his Q7):** the sampler runs only while the tab is open — each `POST /rank` extends the lease by
  `RANK_LEASE_TTL_S`; the tab polls while visible and stops when hidden or closed, so sampling stops within 60 s.
  Without a lease every sampler name is cancelled and the state is `RANK_IDLE`.
- **Passes:** a separate supervised task, one step a second (never from `tick_second`, guard G10). Each name is sampled
  for one dwell, summarised, then cancelled. A pass closes when every universe name has a result; his own book names are
  then summarised from their own ring (no subscribe) and tagged `yours`. `rows` = the top 5 of the LATEST COMPLETED pass
  only; older rows go to `rest` with their age. A 309 / IB limit on a sampler name skips it for one pass.
- **Sessions (his Q8 = the spec's default):** the sampler runs whenever a lease exists, in any session; each row carries
  its `session` (`pre` / `rth` / `post` / `closed`); outside RTH the tab shows `RANK_BAIT_NOTE` in its head. Nothing is
  filtered by session. Closed or empty books go to `not_ranked` with the state words.

Pass time = ⌈N / S⌉ × (dwell + o), o = swap overhead (≥ 0.6 s pacing) + settle (UNMEASURED, ≤ 5 s). N = 18:

| free slots S (his open books) | dwell 10 s, o 1 / 5 s | dwell 30 s, o 1 / 5 s | dwell 60 s, o 1 / 5 s |
|---|---|---|---|
| 3 (0 books) | 1.1 / 1.5 min | 3.1 / 3.5 min | 6.1 / 6.5 min |
| 2 (1 book) | 1.7 / 2.3 min | 4.7 / 5.3 min | 9.2 / 9.8 min |
| 1 (2 books) | 3.3 / 4.5 min | 9.3 / 10.5 min | 18.3 / 19.5 min |
| 0 (3 books) | paused | paused | paused |

## 6. Payload (service `POST /rank`; api `POST /orderflow/depth/rank`, owner-only, bytes passed through)

Top level: `rev, rank_rev, fake, banner, state, text, as_of_et, by, by_options[{key,label}], top_n, dwell_s, poll_ms,
pass_id, pass_done_et, last_pass_s, slots{max, sampler, books_open[]}, universe_n, sampled_n, rows[], rest[],
not_ranked[{symbol,state,text}], notes{unmeasured, gg, depth, bait, venue, price, nulls, honesty, coverage, pulled}`.

Row: `symbol, rank, pass_id, session, sampled_et, age_s, dwell_s, n_s, yours, book_usd, bid_usd, ask_usd, bid_sh,
ask_sh, imbalance_pct, wall{side,price,untouched_sh,untouched_usd,peak_sh,dist_pct}|null,
wall_now{side,price,sh,usd,held_s}|null, added_bid, pulled_bid, added_ask, pulled_ask, spread_pct, mid, venues_seen[],
sane`.

`poll_ms = min(dwell_s, RANK_LEASE_TTL_S // 2) × 1000`. NaN scrubbed. `Cache-Control: no-store, private`. Service down
→ `{state: "service_down", text, rows: [], rest: [], not_ranked: []}`, never a 5xx. A bad `by` falls back to
`RANK_BY_DEFAULT` and `by` echoes the key used. Never on `/events`.

## 7. How traders use it (the ⓘ "How traders use it" fold; every line cited and UNMEASURED; nothing gates)

1. Pick from the scanner, read the book second (Warrior, SMB "Stocks in Play", Humbled Trader) → the universe is 👀 Watch.
2. A wall marks a level, not a direction (Kavajecz-Odders-White) → the wall's price and % from mid; read it on the ⤢
   chart. Our own level studies found no edge or no verdict.
3. Real vs fake: a fake wall disappears before price touches it (Bookmap) → this tab CANNOT run that test (a fill and a
   cancel look the same). It shows untouched $ beside its % from mid, plus `wall_now.held_s`; the real-vs-fake read is
   done live on ⤢ 📖 Book.
4. Eaten-through: a big seller chewed through = a breakout entry, and the same seller can scare you out (Warrior) → needs
   the tape; watch it live on ⤢ 📖 Book.
5. Absorption / hidden size (Jigsaw: "fading all absorption will fail") → needs the tape; our bar version tested INVERTED.
6. Horizon: seconds to about an hour (Jigsaw, SMB, CKS) → every row shows its age; the top 5 comes from one pass only.

Row tap → `?tab=gajjala_watch&focus=SYM` (his Q10), where the ⤢ 📖 Book lives. The tab sits right after 🎬 Replays
(his Q11).

## 8. Probes (P0) — read-only, main session

| probe | what | result |
|---|---|---|
| P0-a container path | the depth service in its container with `DEPTH_PROVIDER=ibkr` gets `/status` ok | passed in effect — the main session reports the live depth service on `provider = ibkr` with `/status` connected (12-07) |
| P0-b settle | seconds from `reqMktDepth` to the first column with both sides full, ≥ 20 names, median and p90 | **pending RTH** — not run 12-07. Until then `RANK_DWELL_S = 30` stays a placeholder (MINE) and `o` in section 5 stays a range |
| P0-c real cap | hold 3 books, request a 4th, look for 309 | **pending RTH** — not run 12-07. Until then `DEPTH_MAX_SYMBOLS` stays 3 |

## 9. Measurement plan — NOT built (his Q9 is open)

Storing derived per-sample numbers is "depth on disk" (`depth_book.md` section 21), so nothing per sample is stored and
WP-E (`depth_rank` sample file + nightly outcome script) does not exist; the pins check that no write exists in the rank
or service code. If he says yes to Q9, the plan (spec section 3.6) is: record per completed sample (identity, the rank
under every key, the price tercile, the best ask at the end, context at sample time); outcomes nightly outside RTH from
Massive 1-min bars, entry at the ask, costs via `divergence.net_pct`, net return at +1/5/15/30/60 min, MFE / MAE; arms =
top 5 vs a seeded random 5 from the same pass (P1), vs Massive day $ volume (P2), vs a price-tercile-matched 5 (P3); the
wall-vs-random-price placebo must first pass a random-walk null on synthetic paths; cluster by symbol-day, date-block
bootstrap, out-of-sample halves, `/measure`'s MDE gate. Until a verdict the tab shows no hit rate.

## 10. His calls (Ajay, 2026-12-07 — answered; binding)

| # | question | his answer |
|---|---|---|
| Q0 | licence: machine-processed books → a derived rank on a screen | proceed. Ajay 2026-12-07: "I am displaying the data eventually so it doesn't matter" - his reading of the IBKR terms; the sampler runs only while the 🧱 tab is open. Unchecked against the IBKR subscriber agreement / Nasdaq derived-data terms |
| Q1 | allow ONE rank despite the section-21 "no sort" rule | yes — the 🧱 tab only; still no alert / gate / push / size reads it |
| Q2 | build a 🔴 outside-GG, UNMEASURED tab | yes, labelled UNMEASURED |
| Q3 | default "monstrous" order | (a) `wall_untouched` (untouched $), with the % from mid always shown beside the $ |
| Q4 | universe | 👀 Watch names only — your 👀 Watch names (the ones you added), up to the service cap `MAX_SYMBOLS_HARD`; never the board's served seat rows |
| Q5 | dwell per name | 30 s, the build placeholder — MINE, P0-b settle probe pending (RTH) |
| Q6 | slots | (a) only slots his ⤢ books do not hold; all held → the tab pauses and says so. (b) NOT built |
| Q7 | when to sample | only while the tab is open (the lease) |
| Q8 | sessions | the spec's default: every session, each row labelled with its session, the bait note in the head outside RTH, no filter |
| Q9 | store derived per-sample numbers | NOT answered → nothing stored, WP-E not built |
| Q10 | row tap | → 👀 Watch focus deep link |
| Q11 | tab place | right after 🎬 Replays |
| Q12 | L1 prefilter / IBKR scanner universe | open (widens the read allowlist) |
| Q13 | IBKR L1 live price on the cards; faster close detection | open |
| Q14 | deploy order of the ⤢ book | open — the main session's / his call |

## 11. Guards and tests

- `backend/tests/test_depth_guards_2026_11_29.py` (2026-12-07 additions): `depth_rank.py` is a depth file (G1 no order
  word, G5 no import outside the depth files, G6 no side door, G7 stdlib + `depth` only); the service may import it and
  nothing else may — an alert / push / gate / size backend file importing it bites. FE: `lib/depthRank.ts` and
  `hooks/useDepthRank.ts` are FE depth files; only `components/OrderFlowTab.tsx` may import them — an alert / push /
  sort / notif / gate / size file, the 🚩 board, the Watch board and the page all bite; none of the three carries an
  `@gmail.com` literal.
- `backend/tests/test_depth_rank_pins_2026_12_07.py`: the lease equals `live_hub.INTEREST_TTL_SEC`, the tab label equals
  `RANK_TAB_LABEL`, his calls (Q3, top 5, Q5 MINE, Q6 a, Q9 nothing stored), every word in section 4 byte for byte, the
  amended `depth_book.md` lines, and the wording rule ("reversal", never the other word) on every rank surface.
- `backend/tests/test_depth_rank_2026_12_07.py`, `backend/tests/test_depth_rank_api_2026_12_07.py` and the FE tests:
  see `depth_book.md` section 22.
