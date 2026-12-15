# 👀 Watch: every card's chart loads at once and stays live (2026-12-15)

Ajay 2026-12-15: "Can you make all watch list live charts please?" → asked which list → "👀 Watch: load all cards".

## Before
- The TV chart on each Watch card mounted only when its box came within `GGW_NEAR_MARGIN` ('50% 0px') of the window,
  and unmounted when it left. Measured in his Chrome 10:55 ET: 53 cards on the board, 6 charts mounted; 5 of those 6
  moved within 40 s (the live tick works) — the other 47 showed nothing until scrolled to.

## Change (frontend only)
- `components/TvcMount.tsx` `TVC_WATCH_EAGER = true`: inside the 👀 Watch scope (`TvcScopeContext.watch`) TvcHost
  builds no observer — every card's chart mounts at once (off-page cards too) and is never unmounted, so each keeps
  its live candle (the board already registers EVERY row with the live hub). Other boards keep the lazy mount.
- `false` → the 12-07 behaviour everywhere.

## Cost
- Each mounted chart polls `/chart-maps/tvc/bars/{sym}` about once a minute (server cache 55 s per key) and, with
  warm-up indicators on, reads one history page on first load. With ~53 cards that is ~53 Massive aggregate reads a
  minute plus a one-time burst on page open. Measured after deploy: see the commit note / session report.

Display only, 🔴 outside Gajjala's playbook, UNMEASURED.
Tests: `components/TvcMount.test.tsx` (Watch scope → no observer, mounted, hidden card mounted; NEGATIVE: another board
and no scope keep the lazy mount; the switch is pinned).
