# 📋 All strategies — highest volume from the open on top (2026-12-02)

**Ajay, ~10:40 ET, screenshot of the 📋 table:** "I need the top list by volume here" → "Highest volume traded from open is what I want to be on top".

## What changed
- A THIRD served order beside GG's (`rank`) and the near sort (`near_rank`): `vol_rank` (`chart_maps/gajjala/all_table.vol_order`).
  - Key: shares traded since 09:30 ET, most first. A row with no bar since the open yet sits after the ones that have one. Ties fall back to GG's rank. His 🚫 names stay last (`tab.broker_bottom`).
- **"From the open"** = `all_table.rth_volume_of(doc)`. It sums `v` over the card's own stored 5-minute bars (`tile.bars5`) that carry no `pre` / `ah` session flag (support `_SESSION_FLAG`).
  - The card's Volume number is the scanner's `min.av`, which INCLUDES pre-market, so it is not used for this order.
  - Closed bars only. The bar in progress joins when it closes, so the order is at most 5 minutes behind the tape.
  - The prior-session tail (`bars5_prior`) is never read.
  - None, never 0, when there is no regular-session bar (pre-market, no frame).
- The new sort is **first and the served default** (his word). A pick already stored in the browser (`gg-all-sort`) still wins.
- Each served option now carries `rank_key` and `text`. The FE lays rows out by that served rank, through an allow-list (`near_rank`, `vol_rank`); anything else falls back to GG's order.
- The Volume cell adds the served `rth_volume_text` ("5.2M since 09:30").

## Not changed
No gate, count, alert, push or lane reads it. GG's `rank`, the GG's-18 divider (it shows under GG's order only) and the near order are unchanged. UNMEASURED.

## Goldens
GG5 board goldens (`gg5_board_2026_10_27.json`, `gg5_board_body_close_2026_12_01.json`) regenerated. Key-for-key diff:
- ADDED: `rows[].vol_rank / rth_volume / rth_volume_text`, `sorts.options[].rank_key / text`, a third option, `sorts.vol_text`.
- CHANGED: `sorts.default` gg → vol, and option order.
- No other leaf moved.

## Tests
- `backend/tests/test_gajjala_all_table_vol_sort_2026_12_02.py` (negatives: pre-market only = None, prior tail and bad bars never counted, 🚫 last even with the most volume, pure).
- `frontend/src/components/GgAllTable.vol_sort.test.tsx` (negatives: stored pick wins, unknown rank_key → GG's order, missing vol_rank → GG's order).

## HIS CALL
- Pre-market volume excluded by his "from open". Say if the pre-market should count before 09:30.
