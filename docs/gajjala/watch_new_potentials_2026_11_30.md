# 🆕 New potentials strip on 👀 Gajjala's Watch — 2026-11-30

SPEC loudmac REV 2 §3.4 / §3.5, WP-2 (`wp2-newpot-strip`). Display only — no gate, trigger, threshold, push or tracker
change. UNMEASURED.

## The ask (Ajay, 2026-11-30 ~00:30 ET, verbatim)

> "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for example.. I need
> special attention on such stocks... But the timing is very short for such stocks"

> "I think you are already adding a new tag for new potential in watch right ?" (no such tag existed)

> "I might be missing them focused on my list already"

## What shipped

One horizontally scrolling chip row, the **first child of the Watch board** (above the head and every tile). The
server builds it (`backend/chart_maps/gajjala_watch/newpot.py`) and serves it as `newpot` on the owner's Watch GET. The
full board only: the pending `?symbols=` poll never carries it.

A chip = this session's GG5 🧠 of `GC.ATTENTION_SETUPS` (🚩 Bull Flag, 💋 EMA Kiss & Fly, 🌀 Intraday VCP) whose 🧠 push
**rang**, and that is
- **still a potential** (the last tracker step is forming / trigger armed | building): `🧠 16:51 · trigger 1.40 · stop 1.28 · trigger armed`; or
- **broke** at or after the ring, within `C.NEWPOT_APLUS_LINGER_MIN` (15) minutes of now:
  - the A+ alert rang → `🎯 broke 16:56 · trigger 1.40 · stop 1.28` (accent border);
  - it broke but no alert rang (a refused A+ — AAOI 08:01, PLAG 09:16) → `broke 08:01 · no alert rang · trigger … · stop …` (no 🎯);
  - the A+ read faulted → `broke 08:01 · trigger … · stop …` (unknown, never "nothing rang").

Newest ring first, one chip per name. Tap = focus the tile when the board serves the name (the box-add join path:
joins his pick, opens a folded phone section, outlines, scrolls once; never stamps `ggw.pickAt`), else open its 🚩 card.
His **✓** hides the chip at once and POSTs `/chart-maps/gajjala-watch/new/{symbol}/seen` (owner only, 404 for anyone
else) with the chip's identity in the body, `{"broke_et": null | "HH:MM"}` (null while live); the server stores
`{broke_et, at}` per folded name in the fifth `gajjala_watch_list` doc (`_id "newpot"`) and hides **only that exact
(name, broke_et) pair** — the name **comes back when its A+ breaks** (a different broke_et), and a ✓ on the 🎯 chip keeps
that chip hidden. The rule sentence lives only in the
ⓘ fold (`info.newpot_text`); the landing carries none.

### One engine per word (each pinned equal by a test)

| word | engine |
|---|---|
| rang | `alerts.potential_rang_at` — called on the doc in hand (`newpot.rang_at_et`) |
| broke | `stages.steps` — the 🧠 tab's "✅ broke" (`pot_all._broke_at`); a stopped / partial / triggered-only path is never a break (BAK 11-24) |
| A+ rang | ONE `tab._entry_times` read per build (only when a candidate rang) |
| 🚫 | `auto.broker_gate` — a fault fails open |
| reads | `auto._tracker_docs(st, iso, fields=C.NEWPOT_TRACKER_FIELDS)` — a fault → `state "unreadable"` + one warn line |

## Live probe (read-only, 2026-11-30, container on origin/main)

`docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/gajjala_watch_newpot_probe_2026_11_30.py`
(the probe re-implements the rule from main's engines; `tests/test_gajjala_watch_newpot_2026_11_30.py` pins it equal to
`newpot.items`).

VESI 11-27 replayed: 16:52 armed → 16:57 🎯 broke 16:56 → 17:11 still listed → 17:12 gone (as specified).

| session | tracker read | loud events (🧠 rang + 🎯 pushed, 3 setups) | pushed-title hits | strip 08 / 10 / 12 / 14 / 16 / 18 ET | breaks: with / without a rang A+ |
|---|---|---|---|---|---|
| 2026-11-24 | 0.006 s | 21 | 21 / 21 | 0 / 0 / 1 / 1 / 0 / 0 | 3 / 1 (AAOI 08:01) |
| 2026-11-25 | 0.001 s | 9 | 9 / 9 | 0 / 0 / 1 / 0 / 0 / 0 | 0 / 1 (PLAG 09:16) |
| 2026-11-27 | 0.001 s | 19 | 19 / 19 | 0 / 0 / 0 / 0 / 2 / 1 | 3 / 0 |

Equal to the spec's §1.7 counts (graveyard ignored in the replay, as §1.7 did). The default strip holds 0–2 chips at the
sampled clocks — see HIS CALL #5. Block size: 6,467 B for 20 items (fake db), build delta < 1 ms.

## HIS CALL (defaults shipped)

- **#4 Break linger** `C.NEWPOT_APLUS_LINGER_MIN = 15`. Alternatives: one board refresh; until his ✓; rest of session.
- **#5 Membership** — default (rang AND still a potential, or broke ≤ 15 min) is usually empty (table above). Alternative A:
  every 🧠 of the three setups that rang today stays until his ✓ with its live state word; B: every live potential, rung or not.
- **#6 🚫 names** hidden on 🆕 (the Mac alert still speaks them).
- **#11 His own 👤 names** shown (a tap scrolls to his tile).
- **#13 Kill switch** `C.NEWPOT_ON` (False → no block, no ⓘ line — the 11-29 payload).
- **#16 🎯 only when the A+ alert rang**; a refused A+ shows "broke HH:MM · no alert rang".
- **#17 ✓ comes back on a later A+ break.** Alternative: ✓ hides the name for the rest of the session.

## Files

Backend: `chart_maps/gajjala_watch/newpot.py` (new), `constants.py` (the NEWPOT block), `payload.py` (`newpot_section`,
`info.newpot_text`), `api.py` (the ✓ route), `scripts/gajjala_watch_newpot_probe_2026_11_30.py` (new). Tests:
`tests/test_gajjala_watch_newpot_2026_11_30.py` (new); `tests/test_gajjala_watch_api_2026_11_15.py` (PIN MOVED: `info`
gains `newpot_text`; WIDENED: the route list gains the ✓ POST).

Frontend: `lib/ggwNewPot.ts` (new), `lib/gajjalaWatch.ts` (`newpot` / `newpot_text` keys only when served),
`components/GgwNewPotStrip.tsx` (new), `components/GajjalaWatchBoard.tsx` (strip as first child, ✓ / focus / open, ⓘ
line; the box-add join is now one helper both paths call), `styles/ggwNewPot.css` (new). Tests: `lib/ggwNewPot.test.ts`,
`components/GgwNewPotStrip.test.tsx`, `components/GajjalaWatchBoard.newpot_2026_11_30.test.tsx`.

## Review fixes 2026-11-30

- **✓ race (should-fix).** The ✓ used to store a wall-clock `seen_at` and hide the name unless its A+ broke after it; the
  break clock is minute precision, so an A+ that broke 10:40 with his ✓ tapped 10:40:50 on a chip his board still showed
  live hid the 🎯 chip all day. The ✓ now names the chip: the POST body is `{"broke_et": null | "HH:MM"}` (FE
  `ggwNewPotSeenBody`), validated by `newpot.seen_broke` (`stages.clock_of`) after the owner gate — not JSON, not an
  object, no `broke_et` key, or a bad clock → HTTP 422 `{state: "error", …}`, nothing written. The server hides only the
  stored (fold, broke_et) pair, so a later A+ break (another broke_et) shows the name again — HIS CALL #17 default.
  Negative: `test_NEGATIVE_the_same_minute_race_a_live_seen_never_hides_the_break` (+ the route end to end).
- **Grid gap (nit).** The strip sits above the head, so the board's two grid measurers (`useGgwFitRows`,
  `useGgwGridBox`, both watching the head) never saw it close; the last ✓ left a strip-height gap until the next full
  load. Both now key on `{load, strip visible}` (`ggwNewPotVisible`, the strip's own draw rule).
- **No url (nit).** A tracker doc with no `url` now gets `potential.deep_link(sym, setup)` — the same function the loud
  feed (`loud.py`) falls back to — instead of a dead chip.
