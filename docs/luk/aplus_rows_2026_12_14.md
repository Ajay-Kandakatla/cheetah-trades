# 🥇 Luk's A+ as rows for the 🅰️ Past A+ page — the Luk adapter (2026-12-14)

Ajay 2026-12-14: "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor and also
can you pull A+ from Luks also please"
Ajay 2026-12-14: "Add Luks"

Spec: lukaplus rev 2 §3.0 / §3.1, work package be-luk. Module: `backend/chart_maps/luk/aplus_rows.py`. Tests:
`backend/tests/test_luk_aplus_rows_2026_12_14.py`. 🔴 Luk is outside Gajjala's playbook — display only, at his word.
The page side (the neutral seam `chart_maps/aplus_sources.py`, the 🅰️ page) is documented in
`docs/gajjala/past_aplus_luk_2026_12_14.md`.

## What it reads (Mongo reads only — two finds, no write, no bar or price load)

| step | reader | what |
|---|---|---|
| rows | `luk.ledger.rows_for(window, store)` | every shadow / pushed 🥇 A+ claim of the window, clipped to `LC.LUK_RECORD_FROM`, newest first. Raises `LedgerReadError` when `luk_alerts` cannot be read. |
| grades | `store.ledger_docs(ledger.clip(window))` | the graded `luk_ledger` docs of the same sessions. `None` = read fault. |
| words | `ledger.state_of` / `ledger.cells` | Luk's own 🏁 words, never retyped. |

`read(win, *, store=None)` answers ONE source read in the frozen shape (§3.0): `key "luk"` (= `LC.LUK_TAB`), `tag "🥇"`
(the first token of `LC.LUK_TAB_LABEL`), `name "Luk"`, `state "ok" | "fault"`, the five text keys, and `names` =
`{SYM: [ring…]}` newest ring first. Every ring has exactly `RING_KEYS`.

## The join

The 🏁's own: `docs = {d.get("_id"): d for d in stored if isinstance(d, dict) and d.get("_id")}`, then
`docs.get(row["id"])` with `row["id"] = "{date}|{SYM}|{setup}|aplus"` (`ledger.ROW_ID`). `grades()` builds exactly that
dict (a test lifts `ledger.card_trades`' own expression and compares). A doc is joined by its `_id` only — never by its
symbol or setup fields — so two setups of one name on one day each carry their own grade.

Tripwire (log only): rows present, docs present and not one row joined → one warning
`luk aplus_rows: N rows, M grades, 0 joined`. A silent mass "not graded yet" would otherwise look like a quiet day.

## The words of a ring

| `ledger.state_of` | `result` | `graded` | `best_pct` |
|---|---|---|---|
| stopped | `stopped −1.0R` (the stop R from the actual fill, `ledger._r_text`) | yes | converted |
| ema9_close | `closed +0.5R` | yes | converted |
| open | `open +1.6R` (from `r_now`) | yes | converted |
| no_entry | `no entry` | yes | — |
| no_plan / no_risk | `no plan` | yes | — |
| no_time | `no alert time` | no | — |
| pending (no doc, or a doc of another `GRADE_VERSION`) | `not graded yet` (`ledger.PENDING_TEXT`) | no | — |
| cells cannot be composed / a state the ledger does not name | `grade not readable` (logged, the ring is kept) | no | — |

`detail` = the 🏁's `fill_text · exit_text · flags_text` (an empty piece skipped) on a filled row, else its `fill_text`.
`rang_text`, `setup_label`, `best_r`, `sessions` are `ledger.cells`' own values.

## The conversion — "best high" against the trigger

The walk keeps NO price high and NO percent. It keeps `best_r` = the highest high after the fill minute through Luk's
exit, in R from the fill (`ledger.walk`), regular session only, over every session held. So:

    best_pct = ((fill_px − trigger) + best_r × r_usd) / trigger × 100        (rounded to 4 places, PCT_ROUND)

with `r_usd` = trigger − stop (the row's own plan). None unless all four are finite numbers, trigger > 0 and R > 0;
only on a filled row. A test runs the REAL `ledger.walk` over synthetic bars and checks the result equals (the walk's
max high − trigger) / trigger within 0.01, including a gap fill (fill above the trigger) and a negative best.

The gap from trigger to fill is inside the %. Example from the live probe (spec §1.4, 2026-12-14): CD shows a best high
of +15.2% against the trigger, of which 12.9 points are the gap from the trigger to Luk's fill — and Luk's own exit on
that row is −11.7R. That is why the page's 🥇 pill leads with the result and never says "from A+".

## What the % says against Luk's own result (live probe, spec §1.4 — 134 rows with a %, window 12-01 → 12-14)

| rows at +15% or more | lost by Luk's own exit | still open | closed at 0R or better | held more than 1 session (of 134) | most sessions held |
|---|---|---|---|---|---|
| 14 | 6 (JMIA −2.6R, BTBT −2.1R, NAUT −2.7R, VATE −8.7R, CD −11.7R, FCEL −0.4R) | 5 | 3 (CURR, MEI, CSIQ) | 44 | 8 |

Gajjala's 🎯 % is one play day; Luk's best high runs over every session held. Gajjala's +15% winner bar is NOT applied to
a 🥇 row. Not measured here — Luk stays UNMEASURED.

## Faults — never raises, never an empty "ok"

`luk_alerts` unreadable (`LedgerReadError` / `alert_rows` None), `ledger_docs` None, a store that raises, a junk window,
any other exception → `state "fault"`, `names {}`, `fault_text` =
"🥇 Luk's A+ could not be read this time — the 🚩 Gajjala names, dates and order are right."
An empty window or no claim in it → `state "ok"`, `names {}` (the page then prints `empty_text`).

## Guards pinned by the tests

- Zero writes on every `luk_*` collection; the module imports only `luk.constants / ledger / store / variant`, no bar or
  price loader, nothing from `gajjala_watch`, `push`, `trading`, `sepa`; no write or grade function of the ledger.
- `LC.LUK_PUSH_MODE == "shadow"`; the 🥇 hover is read from `luk.variant.push_mode()` at call time.
- No b-word, no "edge", no "from A+" in any served string; the rule says "regular session", "every session held",
  "still be a loss"; the span says "regular session only".

## What is NOT done

- No ring, no push, no 👀 Watch seat, no gate, no lane, no order — 🥇 stays shadow (Ajay 2026-11-25, alerts off).
- No Luk or GG rule or threshold changed; no new number measured; no index added. The `luk_alerts` find of the page is a
  COLLSCAN today (no date index — `luk/store.py`); reported by the main session, not built.
- No high re-measured from bars; no Luk activity reader; nothing under `chart_maps/gajjala/` names Luk.
