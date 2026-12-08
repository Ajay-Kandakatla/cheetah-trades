# 🚦 QQQ flow chip — the Watch head (2026-12-07)

Spec: qqqflow rev 2 §3.8 / §4.4 (WP `fe-chip`). Engine and payload: `docs/orderflow/qqq_flow_read.md`; ledger:
`docs/orderflow/qqq_flow_ledger.md`.

Ajay 2026-12-07: "Also can you tell where the order book is moving to? today is it going to be bullish toward to qqq
or bearish? bake this automation please" · "But QQQ is based on tech you need to look at major AI and Chip and tech
related to stocks to constitute that".

🔴 Outside Gajjala's playbook (his T2: "I don't use level2 at all"). **Display only, UNMEASURED.** No push, alert,
gate, sort, size or lane reads it.

## Where it sits

- 👀 Watch tab on Chart Maps, in the board head, right after the feed-word span (before the 9 / 21 legend).
- `pages/ChartMaps.tsx` passes it in: `<GajjalaWatchBoard headExtra={me?.is_primary_admin ? <QqqFlowChip /> : undefined} />`.
- `GajjalaWatchBoard` takes an optional `headExtra` node and prints it as is. The board never imports the chip, so
  none of the Watch test files starts a QQQ flow fetch. With no prop the head is unchanged (pinned in
  `GajjalaWatchBoard.headExtra_2026_12_07.test.tsx`).
- Moving it elsewhere is one line on the page (spec §7 item 4, his call).

## Owner gate

- Two locks: the page passes the chip only when `/auth/me` says `is_primary_admin`. The chip checks the same flag
  again. For anyone else it renders nothing and makes NO request.
- The API answers 404 to everyone but the primary admin (`require_primary_admin`). A 401 / 403 / 404 renders nothing
  and stops the poll.
- No admin email appears in any of the new frontend files (a test scans them).

## On landing vs in the panel

On landing only the chip shows (his standing declutter rule). It is one button: `className="ggw-line qqf-chip"`,
`data-testid="qqf-chip"`, `data-tone` = served `chip.tone`, `data-state` = served `state`.

A click opens an overlay panel (`data-testid="qqf-panel"`). It is absolute, under the chip, so the grid never
reflows. Esc, an outside click or a second click on the chip closes it. At 430 px it is never wider than
`calc(100vw - 16px)`, and it scrolls on its own. If it would run past the right edge it shifts left (layout only).

Panel order, each line the served key verbatim:

| # | What | Source key |
|---|---|---|
| 1 | Basket line | `basket.text` |
| 2 | QQQ line + agreement | `qqq.word`, `qqq.delta_pct`, `agreement.text` |
| 3 | Split | `split.text` |
| 4 | Groups table (3 rows, served `GROUP_SHOW` order) | `groups[].label, n_ok, n, weight_pct, word, weighted_delta_pct, late_weighted_delta_pct, delta_usd` |
| 5 | Names table: QQQ row first, then the 20 names in served order | `qqq`, `names[]`: `symbol, group (→ groups[].label), weight_pct, buy_usd, sell_usd, delta_usd, delta_pct, blocks.net_usd, vs_vwap_pct, vs_prev_close_pct, word`; a name whose `state` is not `ok` shows that state beside its symbol |
| 6 | Leaders / laggards | `basket.leaders[]`, `basket.laggards[]` (`text` when served, else `symbol` + `contrib`) |
| 7 | Gaps, only when `gaps.n_behind > 0` | `gaps.text` |
| 8 | Weights | `weights.text` |
| 9 | Ledger lines, fetched only while the panel is open; `lines[0]` = the primary cell | `GET /orderflow/qqq-flow/ledger` → `lines[]` |
| 10 | ⓘ fold (`<details>`, closed) | `fine_print[]` |

The frontend types only labels: the column headers, "QQQ", "Leaders", "Laggards", "of", "ⓘ". It computes no word,
no colour rule and no number. Served numbers are printed as served (percentages signed to 2 dp, dollars whole and
grouped). A missing or non-finite number prints as an em dash, never `NaN` / `null` / `undefined`.

## Served refresh (the poll)

`hooks/useQqqFlow.ts`:

- One GET of `/orderflow/qqq-flow/read` on mount (`credentials: 'include'`, `cache: 'no-store'`).
- The next GET is armed after EACH response, from THAT response's `refresh_s`. It is a `setTimeout` chain, never a
  fixed interval. The server aims `refresh_s` just after the next pass is due (`refresh_after`, spec §3.4), so the
  poll is not phase-locked to when the tab loaded.
- A missing, zero, negative or non-finite `refresh_s` → `QQQ_FLOW_REFRESH_FALLBACK_S` = 300 s (spec §3.10, ops).
- While the page is hidden, no GET. A GET that came due while hidden runs when the page is shown again.
- Aborted on unmount.
- 401 / 403 / 404 → nothing shown, the chain stops. A network error, another non-2xx, or `ok !== true` → nothing
  shown, one retry at the fallback.
- The ledger (`useQqqFlowLedger`) is fetched once each time the panel opens, never on landing.

## Chip states (all served — `chip.text` and `chip.tone`, spec §3.5)

| Served case | `chip.text` | `chip.tone` |
|---|---|---|
| `state == "no_data"` | `🚦 QQQ flow · no read yet` | `none` |
| `stale`, a pass finished today | `🚦 QQQ flow · stale since {as_of}` | `stale` |
| `stale`, no pass today | `🚦 QQQ flow · stale — no pass today` | `stale` |
| `state == "last_session"` | `🚦 QQQ flow · last {Ddd MM-DD} {as_of} · {basket.word}` | by word |
| `basket.n_ok == 0` | `🚦 QQQ flow · no read — tape behind · {as_of}` | `none` |
| `state == "last_pass"` | `🚦 QQQ flow · last pass {as_of} · {word} · {n_pos}/{n_ok} · {agreement} · unmeasured` | by word |
| `state == "live"` | `🚦 QQQ flow · {word} · {n_pos}/{n_ok} · {agreement} · unmeasured · {as_of}` | by word |

Tone by word: buyers → `buy`, sellers → `sell`, mixed → `mixed`, no prints / no read → `none`. The CSS paints by
`data-tone` only (`styles/qqqFlow.css`, house colour variables).

## Files

- `frontend/src/lib/qqqFlow.ts` — payload types, the two paths, `QQQ_FLOW_REFRESH_FALLBACK_S`, `QQQ_FLOW_KEYS`. These
  mirror backend `qqq_flow.PAYLOAD_KEYS`, in served order and including `pass`.
- `frontend/src/hooks/useQqqFlow.ts` — `useQqqFlow(enabled)`, `useQqqFlowLedger(open)`, `qqqFlowNextSec`.
- `frontend/src/components/QqqFlowChip.tsx` — the chip and the panel.
- `frontend/src/styles/qqqFlow.css` — `.qqf-*` only.
- Fixtures: `frontend/src/test/fixtures/qqqFlowRead.json`, `qqqFlowLedger.json`. They are built to spec §3.4 / §3.6,
  and the main session swaps in the live payloads at verification.

## Tests

- `frontend/src/components/QqqFlowChip.test.tsx` covers:
  - the owner chip;
  - non-owner / 404 / 403 / network / `ok:false` → nothing (and no request for a non-owner);
  - the panel closed on landing, with no ledger GET until it opens;
  - the open panel: 3 groups, QQQ + 20 names, leaders and laggards, weights, gaps only when `n_behind > 0`, ledger
    `lines[0]` first and the too-few line verbatim;
  - no client-side word (`mixed` with all-positive numbers stays `mixed`);
  - one fixture per served state: stale, stale with no pass, `last_pass`, `last_session`, `no_data`, `n_ok == 0` with
    every name row marked behind;
  - em dash for null numbers;
  - the 430 px CSS rule;
  - no email address in the new files, and the board never imports the chip.
- `frontend/src/hooks/useQqqFlow.test.ts` covers:
  - 30 s then 300 s from successive responses (a fixed interval fails it);
  - the fallback for missing / zero / negative values;
  - the hidden pause;
  - abort on unmount;
  - `enabled=false` → zero requests;
  - the 404 stop, and the retry after an error;
  - the lazy ledger.
- `frontend/src/components/GajjalaWatchBoard.headExtra_2026_12_07.test.tsx` covers:
  - no prop → the head is unchanged;
  - with a node → it sits right after `ggw-feed-word`;
  - the board makes no QQQ flow request.
