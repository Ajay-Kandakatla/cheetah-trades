# 🩳 High SI — every card on one page, biggest gain today first (2026-11-30)

Branch `feat/si-tab-all-cards-gain-sort-2026-11-30` · spec sisort rev 2. Display / convenience only: no gate, push,
alert, listing, trigger or lane change. **UNMEASURED** — the order makes no claim that the top gainer is a better trade.
Paper only.

## His words (verbatim, 2026-11-30 ~21:45 ET)

- "Can you show all cards on SI tab please by deafult no filter view for # of cards.."
- "Also sort them my percentage gain in a day or over night the most gained one currently in the day.."

## What changed — backend (WP be-gain)

**The order on 🩳, server side, in this order:**

1. `high_si.evaluate` — the house order: today's volume ↓, float ↑, symbol (unchanged).
2. `high_si.gain_order` — the biggest gain today first; a name with no % last. A STABLE sort, so ties keep step 1.
3. `high_si.closeout_order` — his 11-24 🔒 lift, unchanged and outermost: a close-out date still counting / reached
   first, nearest date first. Because it is stable, the gain order holds inside each date and among the rest.
4. the cut at `limit` (24 by default) takes the top of this order.
5. `tab.broker_bottom` — 🚫 his names last, same order inside (unchanged).

Net: 🔒 date ↑ → gain ↓ (no % last) → volume ↓ → float ↑ → symbol; then 🚫 last.

**The %.** The latest print (a premarket or after-hours print counts) against the prior regular close —
`run._row_from_snapshot`, the scanner's own formula (`high_si.gain_pct`). Read from the route's SAME single live
fan-out (`board._live_snapshot`), asked once per GET with every listed 🩳 name before the cut; the now line on the cards
reuses those rows cut to the shown tiles — still ONE price read per GET (`api.chart_maps_gajjala`). Every other sub
never asks it and builds byte for byte as before.

**One clock per GET.**
- The read answered → the live % only. A name the answer missed → no %, last, and the order note says so
  (`GAIN_LIVE_PARTIAL`).
- The whole read failed (raised, not a dict, or empty) → each name's % stored by his scanner at its last pass, and the
  note says so (`GAIN_LIVE_UNREAD`). Carried names have no stored %, so they go last.

**Splits (C1).** A 1-for-10 reverse split reads as a +850% runner. A name whose split took effect on the session →
no %, last — from the house split reads only, no new % cap:
- the share-basis read's `splits` row with `when: "executed"` and `execution_date` = the session
  (`high_si.split_today`, one extra key `split_today` on the evaluate row; si_track copies none of it);
- his scanner's hold-out (`store.split_checks(session)` = "held", `high_si.split_held` — read only when the live
  reader is present).
Limits (T14): a split neither read saw still ranks by its raw %. A split dated a PRIOR session with an unadjusted prior
close is the scanner's own exposure too (same formula) — out of scope.

**Day-1 listing (C8).** A name with no prior regular close has no % → last ("a name with no price today" covers it).

**The card.** On 🩳 the card's Change chip (`chips.change_pct`) and the `Change` stat print the ranked % — one number
on the card. A name with no % prints no Change chip (as a carried name does today). Example from 11-30: AEHL's stored
scan +29.9% was stale; the live read was −3.1%.

**The order note** (in the closed ⓘ fold): `GAIN_ORDER_NOTE`, + `GAIN_LIVE_UNREAD` / `GAIN_LIVE_PARTIAL`, + the Reg SHO
tails exactly as before. `ORDER_NOTE` is byte-identical to main (it and `GAIN_ORDER_NOTE` share `CLOSEOUT_ORDER_HEAD`).

**Refresh.** Each board re-read (the session cadence, each pass nudge, 🔄). Never on a 30-second quote.

Files: `backend/chart_maps/gajjala/high_si.py` (`split_today`, `split_held`, `gain_pct`, `gain_map`, `gain_order`, the
texts; `block(…, live_rows=None)`), `backend/chart_maps/gajjala/tab.py` (`build(…, live_rows=None)` handed to `HS.block`
only; the 🩳 tiles line unchanged), `backend/chart_maps/api.py` (the reader + the reuse path).

## What changed — frontend (WP fe-all)

- An **All** pick on the 🩳 card grid, and it is that sub's default: `[All] 1 · 2 · 4 · 9 per screen`. With nothing
  stored, All is lit: every card in one grid that scrolls (the 9 pick's 3 columns and fitted row height; a taller card
  grows its row). No pager, no `1/18`, no hidden card; the ticker row is hidden in All (a tap would hide a card).
- Picking 1 / 2 / 4 / 9 on 🩳 pages exactly as before and is remembered under 🩳's own key `ggc.layout.high_si`. Every
  other sub keeps `ggc.layout` and its pager.
- Phone: 1 column, every card, no picker.
- **Frames near the window (C2):** in All, a card's frames GET goes out only while the card is in or near the window
  (`GGW_NEAR_MARGIN`, the Watch's own margin); no IntersectionObserver → every card (fail-open). A card scrolled back
  into reach on the same read costs no new GET.
- No FE sort: the served order is drawn as is.

## Measurements

| What | Number | Source |
|---|---|---|
| Warm frames GET (HCAI, has a same-session Watch 1m tile) | 108,968 B in 0.021 s (rev 1); 108,968 B in 0.026 s on :8001 2026-11-30 22:46 ET | spec rev 1 measurement; re-timed in the throwaway container |
| Cold frames GET (GOVX, no Watch 1m tile — builds the 1m frame on demand) | **23,163 B in 1.009 s** (200, state ok, 15m/5m/1m = 28/48/72 bars), first GET on a fresh :8001 container 2026-11-30 22:46 ET | spec §5 step 2 (throwaway `verify-sisort` :8001 container, after RTH, one curl) |
| Cards fully in view per screen, desktop 1440×900 | **3** (one row of 3; cards 618–753 px tall once their frames drew) | spec §5 step 4, worktree Vite preview on :5174 → :8000, emulated viewport, best over every 20 px scroll position |
| Cards fully in view per screen, desktop 2560×1440 | **6** (two rows of 3; cards 524–606 px tall) | same |
| Cards fully in view per screen, his Chrome window (viewport 1800×920) | **3** (cards 560–668 px tall) | same, real Chrome tab |
| Frames GETs on load in All, desktop (real Chrome, viewport 1800×920, no scroll) | **6 names asked** (GOVX HCAI AEHL CABO ARQQ NCPL = rows 1–2, while the cards were still frame-less and short); as the first row's frames drew, row 2 left the near margin and 1–3 GETs were aborted and re-asked (T8): 7 and 9 fetch calls on two loads | spec §5 step 4, Chrome Network + an in-page fetch recorder (scratch Vite config only) |
| Frames GETs on a full scroll to the bottom, desktop (real Chrome) | 18 names, **31 fetch calls** (the extra 13 = T8 aborted-and-re-asked GETs during a 400 px-step scroll) | same |
| Frames GETs on load in All, phone 430×932 | **NOT MEASURED on load** — the built-in preview pane was hidden, and a hidden pane delivered no IntersectionObserver callback until the first scroll (same 0 at 1440×900 / 2560×1440 there, while real Chrome at 1800×920 asked 6). After a 1 px scroll: **1** (GOVX). Layout at 430×932: 18 cards, 1 column, none hidden, none past the right edge, no All button, no pager | built-in preview pane, emulated viewport; his phone check = spec §5 step 5 |

These are filled in from the measurement only — never estimated. The throwaway :8001 container opened its own Massive
WebSocket on start; the live api's socket was refused once (`max_connections`, 22:46:08 ET) and re-authenticated
30 s later (22:46:39 ET). The container was removed right after the three GETs.

## His board, 11-30 ~21:50 ET (n = 18, session closed)

10 of 18 had no scan-row % (carried): GOVX WHLR SEAT GYGY BNAI MEDS DKI TWG ZNB JZ.

| Name | Live % | 🔒 | 🚫 |
|---|---|---|---|
| RETO | +93.4 | | 🚫 |
| HCAI | +47.5 | | |
| CABO | +41.5 | | |
| MNDR | +38.1 | | 🚫 |
| ARQQ | +17.8 | | |
| BNAI | +10.4 | | |
| JZ | +9.7 | | 🚫 |
| GOVX | +3.9 | 12/07 | |
| AEHL | −3.1 | | |
| MEDS | −3.8 | 12/14 | 🚫 |
| GYGY | −9.1 | | |
| TWG | −10.8 | | 🚫 |
| ZNB | −11.0 | | 🚫 |
| DKI | −11.2 | | 🚫 |
| SEAT | −11.7 | | |
| NCPL | −14.8 | | |
| WHLR | −25.5 | | |
| ALGS | −29.0 | | |

Expected served order after the build: GOVX HCAI CABO ARQQ BNAI AEHL GYGY SEAT NCPL WHLR ALGS | 🚫 MEDS RETO MNDR JZ TWG
ZNB DKI. (HIS CALL 1 option, gain across all: HCAI CABO ARQQ BNAI GOVX AEHL … | 🚫 RETO MNDR JZ MEDS …)

## Honesty

UNMEASURED. Nothing has measured whether the biggest gainer on this list is a better trade, and prior SI work is NULL
(SSR-day close-out study 11-25; calm ≠ longer run). This is a display order — no gate, push, listing or lane reads it.

## HIS CALL (default shipped)

1. 🔒 close-out first vs biggest gain first. Shipped: 🔒 first (his 11-24 word kept), biggest gain inside and after —
   GOVX (+3.9%, 🔒 12/07) sits above HCAI (+47.5%). Option: gain across all, 🔒 on a tie only (then the 11-24 ✨ and
   `docs/gajjala/reg_sho_closeout_day_2026_11_24.md` are re-worded).
2. Shape of "all cards". Shipped: an All pick, the 🩳 default. Options: per-screen = columns only; or the classic cards.
3. All on other subs. Shipped: 🩳 only.
4. All's grid. Shipped: 3 columns, the 9 pick's row height. Option: 2 columns.
5. 🩳 remembers its own pick. Option: one shared pick.
6. 🚫 section header on 🩳. Not shipped (🧠-only today); each 🚫 card keeps its chip.
7. Frames only for cards near the window in All. Option: every card at once.
8. When the order refreshes. Shipped: each board re-read. Options: only on open / 🔄; or the card in view holds.
9. No % → last (split today, no price today, a day-1 listing, a name the live read missed). Option: show the raw %.
10. The 🩳 cut. Shipped: 24, now the top of the new order. Option: every name up to 80.
11. 🚫 names keep the bottom. Shipped: yes — RETO +93% sits under the eligible names.
12. Ticker row in All. Shipped: hidden.
13. Phone. Shipped: All on 🩳, no picker.
14. Sort source + chip. Shipped: the live print at each load, and the Change chip prints that same %.
15. After-hours convention. Shipped: the after-hours print vs the PRIOR regular close (the scanner's).

## Tests

`backend/tests/test_gajjala_high_si_gain_sort_2026_11_30.py` (80): the texts (ORDER_NOTE byte pin vs main); `gain_order`
(stable, junk → unknown); `gain_pct` = `run._row_from_snapshot` (NEGATIVES: a print dated the previous session, no / zero
prior close, NaN / inf); `split_today` / `split_held` (NEGATIVES); `gain_map` ok / partial / failed and the split names;
build on 🩳 (🔒 kept first, two dates, a 1:10 reverse split on the basis read and via a held scanner check, 🚫 top gainer
last, the cut, the card's Change = the ranked %, the order-note tails); NEGATIVES (no reader = today's payload and
split_checks never read; every other sub never asks the reader; membership unchanged; si_track untouched; no NaN); the
route (ONE fan-out with every listed name, the now line cut to the shown tiles, other subs as before, a dead tape);
source guards. Frontend tests: the fe-all package's four files.

## Re-run (after RTH, never inside the live container)

Spec §5: a throwaway API on :8001 off this worktree's `backend/chart_maps` (read-only mount), ONE GET
`/chart-maps/gajjala?sub=high_si` with the owner header, compare the tile SET with :8000 (membership unchanged), the
order against the §3.3 keys over `gajjala.chips.change_pct` + the 🔒 dates, `order_note` starting with
`GAIN_ORDER_NOTE`, no NaN; ONE GET `sub=reversal_squeeze` on both ports → identical order; time ONE cold (GOVX) and ONE
warm (HCAI) frames GET with `curl -s -o /dev/null -w '%{size_download} %{time_total}\n'`; remove the container after.
