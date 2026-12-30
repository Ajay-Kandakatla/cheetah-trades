# ✂️ Short-Term Cross (2026-12-30)

**Research only. Not measured. Ships off.** Outside Gajjala's method; Ajay asked for it by name. Never a push, an order, a gate
or a rank on another board.

## The ask

Ajay via Dot, 2026-12-30:
> "plan/build research-only Short-Term Cross view using cached closed daily EMA9 crossing EMA30 (primary), EMA9/21 earlier
> comparator, both rising, aggressive normalized %/session slope, MACD line(12,26)>0, sector/QQQ RS and first healthy pullback.
> Add selectable 9/21/50 compression and all rising slopes filter … do not deploy unvalidated research."

## 2026-12-30: the view (branch `research/short-term-cross-2026-12-30`, not deployed)

`GET /chart-maps/short-term-cross`. With `short_term_cross.tab.ST_CROSS_ON` False (the default), or for anyone but the owner, it
answers `{"status": "off"}`, reads nothing and starts nothing.

| file | what it does |
|---|---|
| `backend/short_term_cross/engine.py`, `vendor.py`, `groups.json` | the rules, one copy for the study and the view |
| `build.py` | the list of one closed session, in a short child process; prints one JSON line |
| `tab.py` | the switch, the list in memory, the payload |
| `api.py` | the route: owner only, no-store |
| `frontend/src/components/ShortTermCrossTab.tsx`, `lib/shortTermCross.ts` | the table, the filters, the sort |

**Who is listed.** The EMA9 closed over the EMA30 or the EMA21 in the last 5 sessions and is still over it, or an older 9×30 cross
had its first healthy pullback in the last 5 sessions. Who counts, the restart rule, the pullback and the industry median are the
study's, from `engine.py`.

**What the columns are.** Slope, rising, spread, MACD and strength are the cross day's, on the 9×30 cross when there is one, else
on the 9×21. Close, dollars traded, daily range and the pullback are the last close's. A 9×21-only row has no pullback read:
"unknown".

**Missing is unknown**, never 0 or "no". It never passes a filter and sorts last both ways. "Steep" reads "cut-off not set" until
the study's `cutpoints.json` is copied in.

**Reads.** Four kinds, each one batch: the stocks on file with their type, the saved bars of every stock and QQQ, the splits on
file, the company names of the listed rows. No provider call, no write, no schedule. A read that fails is an error, never an
empty list. Left out and counted: wrong or unknown type, under $1, under $2M a day, under 60 bars, blank-check companies, no
bars, no bar of the session, saved bars that miss a split.

**Bars that arrive late.** The list is of the last closed session. One built before 20:00 ET may predate the evening save, so it
is read again when it is an hour old and someone opens the page. An older list stays on screen under its own date.

**The banner** says the list is not measured, and cannot be closed. The study's sentence replaces it only when `measured.json`
carries the sha256 of the running `vendor.py`, `engine.py`, `groups.json` and `cutpoints.json`.

**Known differences from the study.** A name whose saved bars miss a split is left out here; the study applies the split. Who
counts is read at the last close here, on the cross day in the study.

**Still Ajay's call.** Turning it on, owner only or everyone, the name and the slot, the 5-session window.
