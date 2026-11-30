# 🔊 Loud Mac alerts — 2026-11-30

## The ask, verbatim

Ajay 2026-11-30 ~00:30 ET (with the VPA cheat-sheet table "All five at a glance"):

> "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for example.. I need
> special attention on such stocks... But the timing is very short for such stocks"

> "I might be missing them focused on my list already"

His picks: **Bull flag, Kiss & fly, Intraday VCP** (`GC.ATTENTION_SETUPS`; VESI's 11-27 A+ was 🌀 Intraday VCP) · the
**🧠 heads-up** and the **🎯 A+ break** · **both** "stays on screen + says the ticker" on the host Mac and a sticky
Chrome card.

## What shipped (SPEC loudmac REV 2, WP-1)

Delivery only. No gate, trigger, threshold, state rule, push eligibility or push mode changed. The phone push is
unchanged. No Mongo write changed.

| piece | where | what |
|---|---|---|
| sticky Chrome card | `chart_maps/gajjala/loud.sticky` at the two GG5 send calls (alerts.py, potential.py — the send argument only) | the payload HANDED to the sender gains `requireInteraction: true` for his three setups; `compose`, claims, settles and the shadow `would_push` keep every byte |
| service worker | `frontend/public/sw.js` `STICKY_FLAG_KINDS` | the flag is honoured only for `gajjala_setup` / `gajjala_potential`; `STICKY_KINDS` untouched. iPhone ignores it |
| feed | `GET /chart-maps/gajjala/loud` (`loud_api.py`, owner only, `Cache-Control: no-store`) | claim records that SETTLED "pushed" in the last 10 min for the three setups; shadow / no_target / failed / claimed never served; a read fault = "unreadable", never "nothing"; the title = the one that was pushed (push_history), else rebuilt |
| access log | `loud_api._QuietFeed` | drops only this route's uvicorn lines (≈57,600 a day otherwise) |
| host agent | `ops/loud_alerts.py` + `launchd/com.cheetah.loud-alerts.plist` | `display dialog` (no default / cancel button — Return and Escape do nothing), the oldest closes at 5 open, one serial voice worker, voice only 09:30–20:00 ET, self-restart when a deploy rewrites it |

Runbook (install / `--sample` / mute / log / restart): `ops/README.md` "🔊 loud_alerts".

## Decision (short)

- The flag goes on the **send argument**, not in `compose`: wrapping compose moved a STORED byte (the shadow A+
  claim's `would_push`).
- The host polls the api on loopback, it does not read Mongo (no pymongo on host python; keeps the owner gate).
- Rejected: mac_outbox / `/push/mac-stream` (gajjala kinds bypass `_send_push`, the drain deletes, auto-registering
  fans out every kind); a new SSE endpoint (the "exactly six" guard); `display alert` (Return dismisses it);
  `KeepAlive true` (respawn loop on the lock-held exit 0).

## Latency (fixture harness, measured 2026-11-30 01:50 ET)

`backend/scripts/gajjala_loud_latency_2026_11_30.py` — one throwaway container (`--cpus 2`, scratch DB
`cheetah_loudtest`, dropped after), `--serve --in-window` (served poll_sec 1), host `ops/loud_alerts.py --dry`.
T0 = the claim flips to "pushed"; T1 = the host log's announce line.

| n | p50 | 95% CI of p50 (bootstrap) | p95 | max | feed GET (20 events) | title_src | dedupe |
|---|---|---|---|---|---|---|---|
| 20 of 20 | **0.554 s** | 0.350–0.653 s | 1.009 s | 1.011 s | 10,323 B · 8.1 ms | pushed 20/20 | each key once |

Real world: only the fixture numbers above are measured (p50 0.554 s, p95 1.009 s, n 20 — claim flip to the host's
announce line). The settle lands after all 4 device sends return, so real-world delivery adds the push send time on top
of these — that part is **unmeasured** (no number is claimed for it). Delivery lag only — no trading claim; **UNMEASURED**
as a trading statistic.

Note: run with `GC.ATTENTION_SETUPS` injected by a scratch shim (the main-session pre-step had not landed in the
worktree); the injected tuple is exactly SPEC §3.0's. Re-run after the constant lands with the plain commands in the
script's docstring.

## Golden regen (WRITES)

`tests/fixtures/gajjala/gg5_writes_2026_10_27.json` regenerated for the sixth time, `-k test_gg5_writes_are_byte_identical`
only. Leaf diff vs HEAD: **3 ADDED, 0 changed, 0 removed**, 6337 → 6340 leaves — `requireInteraction: true` at
`live/sent/1/0/1`, `live/sent_potential/0/0/1`, `shadow/sent_potential/0/0/1`. Nothing under any `writes` path moved.
sha1 a3fd897e… → c9822f65…. BOARD byte-identical. Pins moved (PIN MOVED 2026-11-30): `test_gajjala_potential.py`
(the sent key set) and `test_gajjala_1m_chase_facts_2026_11_11.py` (send == `loud.sticky(compose(...))`).

## HIS CALL (defaults shipped)

1. Speech words (`loud.SAY_TEXT` / `SAY_SETUP`): "V E S I, intraday V C P potential, trigger 1.40" / "V E S I, A plus,
   intraday V C P, broke 1.40". Ticker spelled.
2. Quiet hours (`loud.voice_window()` = 09:30–20:00 ET): dialog always; sound + voice only inside.
3. Sound (`ops/loud_alerts.SOUND`): Glass. Alternatives: Hero, Sosumi, Ping, Submarine.
4. 🚫 (not in Fidelity) names still loud on the Mac — silencing them = an extra gate, only on your word.
5. Stale cut (`loud.FEED_WINDOW_SEC`): 10 min.
6. Dialog cap (`MAX_OPEN_DIALOGS`): 5 open; the oldest closes.
7. Focus: no `activate` (may open behind the front app — check with `--sample`). Alternative: always in front.
8. Volume: 21 / 9 / 19 loud events on 11-24 / 11-25 / 11-27 — keep both moments, or voice only the 🎯.
9. 💧 vol dried: NOT loud (not in your picks).
10. Kill switches: `loud.STICKY_ON`, `loud.FEED_ON` (both on); local mute `"mute": true` in `~/.cheetah/loud/config.json`.
11. The WRITES golden regen (3 added leaves, zero Mongo writes moved) under your "Add mac notifications…" word.
    Alternative: no flag on the sent payload (no sticky Chrome card for the 🧠), no regen.

## Tests

- `backend/tests/test_gajjala_loud_2026_11_30.py` — is_loud matrix, send-time flag (compose / writes / shadow
  `would_push` unchanged), feed, titles, words / voice window, run_pass integration, the route and its log filter.
- `backend/tests/test_loud_alerts_host_2026_11_30.py` — the host script and plist.
- `frontend/src/lib/swLoud_2026_11_30.test.ts` — the real sw.js in `vm`.

## Review fixes 2026-11-30

- **Host never raises (should-fix).** `Agent.handle` used to run outside the poll's try and marked a key seen only after
  its announce returned, so a dialog `Popen` OSError (EAGAIN) or a body like `{"events": 5}` raised → exit 1 → launchd
  restarted every `ThrottleInterval` 10 s and re-spoke the same ticker (~60 times over the feed window). Now
  `poll_once` never raises (an unexpected fault → one log line per state, `POLL_MAX_SEC`); a non-list `events` or a
  non-dict event is malformed (logged once per key); each announce runs in its own try — a raise is logged
  (`announce failed key=…`) and the key is STILL marked seen (finally). The critic's probe now shows one sound + one
  say across restarts. Negatives in `tests/test_loud_alerts_host_2026_11_30.py`.
- **`--dry` writes no seen.json (nit).** `Agent(write_seen=not dry)` — a dry run never marks a key a live run must still
  announce.
- **✨ wording (nit).** The dialog and the voice are on the Mac that runs the app (`ops/loud_alerts.py` under launchd);
  the sticky Chrome card is on any Mac's Chrome. The ✨ now says exactly that.
- **Measured-number wording (nit).** The "≈1–3 s real world" line was typed, not measured; replaced by the fixture
  numbers and an explicit unmeasured note.
