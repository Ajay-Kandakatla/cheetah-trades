# 🕯 Body-close — the ring records and their words (2026-12-01, WP-C `be-ring`)

Ajay 2026-12-01, verbatim: "For triggers Ineed the candle body to go over not the wick" · scope "Everything" ·
"Sure lets do it". 🟡 inside GG's latitude (E1: "sometimes I wait for the bar to close and enter in the next bar"), not
his default ("right at the break"). The rule is AJAY's. **UNMEASURED.**

The rule itself (which bar breaks the trigger) lives in the detectors: `docs/gajjala/body_close_trigger_2026_12_01.md`.
This page covers what the RING records carry and what the pushes SAY. No gate moved.

## What each ring record carries

| record | file | keys | when |
|---|---|---|---|
| 🎯 A+ claim `GG:…`, `SHADOW:GG:…`, every `GG:…#state` refusal | `alerts.run_pass` (`base`) | `break_on`, `break_close` | copied from the READ (`break_rule.copy_stamp`) — only when the read is stamped; a wick read's record keeps every byte |
| 🧠 potential push claim (`push` block of the tracker doc) | `potential.run_pass` | `push.break_on` | `break_rule.stamp()` — body-close mode only (a potential never broke: no close) |
| 💧 vol-dried ring doc `GGD:…` | `vol_dried.run_step` (`cdoc`) | `break_on` | `break_rule.stamp()` — body-close mode only |
| 💧 the alert dict `grade_row` hands `ledger.grade` | `vol_dried.grade_row` | `break_on` (+ `break_close` if on the doc) | copied from the ring doc (`copy_stamp`); a 💧 ring has no entry bar, so a stamped one confirms on the first close AFTER it rang (the grader's rule) |
| 🔊 loud feed claim projection | `loud.FEED_CLAIM_FIELDS` | `break_on`, `break_close` | read, never written |

A tracker doc's stamp lives on its `push` block only: a doc with no `push` (held, never claimed) is never read as
stamped (`break_rule.stamped(doc.get("push"))` is False whatever the live mode is).

## The words (typed once, in `break_rule.WORDS`)

Every word about ONE record reads THAT record's stamp (`break_rule.stamped`), never the live mode.

| surface | stamped (and its `break_close` present) | anything else |
|---|---|---|
| 🎯 A+ push body (`alerts.compose`) | `closed C above the trigger T on the 5m bar closing HH:MM ET · stop S (−x% from the close)` — x = `break_rule.close_risk_pct(C, S)` | `broke T on the 5m bar closing HH:MM ET · stop S (−x%)` (byte for byte) |
| 🎯 A+ items line | `… A+ entry · closed C above T · stop S (−x% from the close) · …` | `… A+ entry · broke T · stop S (−x%) · …` |
| 🧠 armed push body (`potential.compose`) | `trigger T · enter on a close above it · stop S …` | `trigger T · stop S …` |
| 🔊 A+ event text (`loud.aplus_events`) | `closed C above the trigger T on the 5m bar closing HH:MM ET · stop S · UNMEASURED` | `broke T on … · UNMEASURED` |
| 🔊 A+ spoken line | `V E S I, A plus, intraday V C P, closed above T` | `…, broke T` |

A read stamped `break_on` but with no `break_close` (a forming read) never prints a close — it keeps today's words.
The 🧠 building body ("trigger T (not armed yet)"), the titles, the tags, the urls and the 🔊 🧠 event are unchanged.

## What did NOT move (pinned by tests)

- Only `state == "aplus"` rings; forming / partial / triggered / invalid never do, in either mode.
- `alerts.refusal`, `pushable`, `is_fresh`, `window_reason`, `extra_suppression`, `_candidates`, the claim keys,
  `potential.eligible` / `window_reason` / `fresh_tape` / `potential_kind`, `vol_dried.turned_now` / `vol_row` /
  `mode`, `loud.is_loud` / `sticky` / `potential_events` / `read_aplus`: each source sha256-pinned to the tip 95202547.
- Every `COUNT_KEYS` tuple and `push.subs.OWNER_KEEP_SET`: unchanged. A stamped and an unstamped A+ give the same
  counts in every window (ring, first 15, late, pre-market, after hours, closed day).

## Tests

`backend/tests/test_gajjala_body_close_ring_2026_12_01.py` (on the shipped default `GC.BREAK_ON = "body_close"`; a
wick run is `break_rule.using("wick")`). `ledger.grade` is SPIED there — the stamped grade itself is WP-D's
(`docs/gajjala/body_close_track_record_2026_12_01.md`).

Wick-era list `backend/tests/wick_era/be-ring.txt`: three legacy nodes that pin the 🧠 armed body bytes of a real
detector read (a stamped read adds the "enter on a close above it" clause).

Legacy source-sha pins (2026-12-01, refix): four pinned functions moved on purpose — `alerts.run_pass` (the stamp copy),
`potential.run_pass` (the `push.break_on` spread), `potential.compose` (the armed trigger words), `vol_dried.run_step`
(the ring doc's `break_on`). Their pins sit in legacy test files no executor edits (spec §3.10 dead end); the main
session re-pins them to `RE_PIN_SHA` in the ring test file. That file's `undo_body_close` takes out exactly the 🕯 edit
and gives back the tip-95202547 pins byte for byte, and chained into the legacy `undo_loud` / `undo_gg_like` /
`_strip_gg_like` helpers the older 11-25 / 11-29 pins too — the edits only ADD the stamp, no gate byte moved.

## Revert

One word: `GC.BREAK_ON = "wick"` → no record is stamped and every word above is today's, byte for byte (stored stamped
records keep their words — the truth about how they rang). Deploy `api frontend cron` (the pass rings from the cron
container).
