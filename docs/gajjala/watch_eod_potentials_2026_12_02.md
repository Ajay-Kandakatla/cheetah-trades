# 🌙 EOD potentials on 👀 Gajjala's Watch — 2026-12-02

SPEC eodpot REV 2 (§0–§8), WP probe-docs. Display only: a MARK — no row, no seat, no section, no push, no gate, no
trigger, no threshold. UNMEASURED.

## The ask (Ajay, 2026-12-02 ~17:45 ET, verbatim)

With a screenshot of the 👀 Watch header — the 🆕 strip showing ONE card (LVWR · 🌀 Intraday VCP · 🧠 17:31 · trigger
2.09 · stop 2.02 · trigger armed · ✓) and a wide EMPTY area to its right:

> "Can you add a tag or make the potentials to watch list EOD automatically..
>
>  Use this space"

His picks, RELAYED by the main session (~17:50 ET, before the fact below was known — each is re-asked in the HIS CALL
list):
1. WHICH — the study line "When low-float winners make their high (1,457 winner days): First hour 19%, after hours 39% ·
   23% have their biggest burst at 15:00–17:00". Read as: cut at the END of the after-hours session, potentials formed
   after hours included.
2. KEEP — next session only (seated at 04:01 ET of the next market session, gone after it).
3. WHERE — both: (a) a row of 🌙 cards in the empty space right of the 🆕 strip; (b) a 🌙 tag on each such Watch card +
   its own section "🌙 EOD potentials · N" — **(b)'s section is HELD**, see the last section.

## FIRST — potentials already go to the Watch at EOD (🌆 `intact`, live since 11-30)

"Make the potentials to watch list EOD automatically" is **already live**: the 🌆 end-of-session engine
(`backend/chart_maps/gajjala_watch/eodwatch.py`), kind `intact` — his 11-30 words: "Like VCP intacts and Horizontal fades
and reversal Squeezes intact should be considered".

- **What it seats:** a 🧠 tracker doc of `C.EOD_INTACT_SETUPS` = 🌀 Intraday VCP, ➖ Horizontal Fade, 🎾 Reversal Squeeze
  whose LAST `state_path` step is still a potential (`newpot.live_kind`) at the session's end. A 🤖-shaped row in
  "🤖 Added today" with the chip "{setup} intact", kept `C.EOD_KEEP_SESSIONS` = 2 sessions. No volume floor.
- **What it skips:** his own 👤 names ("yours" — a count, no entry, his row stays), 🚫 names, names he ×'d (that session
  and the next), ⛔🩳🔒 adds, past the `C.EOD_MAX_SEATS` guard. 🚩 Bull Flag and 💋 Kiss & Fly are NOT carried.
- **Why he has never seen one:** B 11-30 had only RETO (🚫); B 12-01 had none.
- **Tomorrow (seat day 12-03), dry run of THE engine at 20:06 ET (session over):** GNS (🌀 intact), CABO (🎾 intact), BFRG
  (➖ 🎾 intact), TDIC (➖ intact) seat, beside LOOP FGL SLGB NTSK OTLK SXTP (demand / top) — 10 seats. LVWR is an intact
  candidate but is on his own 👤 list → skipped "yours", its 👤 row stays. (The 18:24 read — BFRG VRAX LGHL — is
  superseded: VRAX and LGHL were no longer a potential at 20:00.)

What this build adds is the **🌙 MARK** ("add a tag") and the **cards in the empty space** ("Use this space").

## The 🌙 rule, in plain words

At the first 👀 loop minute of a market session S, the server looks ONCE at the session before (B) and lists every name
whose 🧠 potential **was still a potential when B ended, after hours included** (reading `live_at_cut`). It reads only
B's own stored steps — a 🪦 step stamped on a later day never counts. Left out: 🚫 names, ⛔🩳🔒 adds, names he ×'d (S or
the session before). His own names are KEPT (they carry the mark — LVWR is the case). All five setups (🚩 💋 🌀 ➖ 🎾).
No volume floor (= the 🌆 `intact` rule).

For session S only, each listed name gets:
- a 🌙 card in the space right of the 🆕 strip — tap = scroll to its Watch card, else open its 🧠 card;
- a "🌙 12-02" chip on its Watch card (any section, his 👤 rows included).

Trigger and stop are B's last stored read and are printed **only** for a trigger-armed potential with a usable plan
(`ledger.plan_of` = "ok"). A building card is level-free (11 of 14 building docs carry the price as "stop"). Nothing is
re-read. UNMEASURED.

Card words: `🌙 12-02 16:06 · trigger 3.57 · stop 3.23 · trigger armed` · level-free `🌙 12-02 19:46 · building` ·
chip `🌙 12-02`. The rule sentence and the left-out line live in the ⓘ fold only.

## Counts — read-only probe, api container

POINT-IN-TIME (only `state_path` steps stamped on the doc's own ET session day; a doc with `graveyard_on == B` is out).
🚫 list 43 names; `auto.read_sources()` = `['gajjala']`; ⛔🩳🔒 adds 0 in every session. "Carried by 🌆" =
`eodwatch.intact_names` on the same point-in-time docs, minus 🚫 (his own names, his × and the guard were not replayed).
Reading A = `live_at_cut` (built), B = `after_close`, C = `every`.

**As of 2026-12-02 20:06 ET** — re-run after the 12-02 session ended (20:00); every row is a complete session.
Probe: `scratchpad/eodpot/rev2/probe_rev2.py` → `probe_rev2_2006.out.json` (read-only, api container).

| Session B | 🧠 docs / names | **A no floor (BUILT default)** | carried by 🌆 intact | NOT carried by 🌆 | A with K11 | under K11 | 🚫, live at cut | B no floor / K11 | C no floor / K11 |
|---|---|---|---|---|---|---|---|---|---|
| 11-17 | 72 / 52 | 2 GIPR NOMA | 2 | 0 | 2 | — | — | 13 / 12 | 48 / 34 |
| 11-18 | 62 / 43 | 0 | 0 | 0 | 0 | — | BDMD | 12 / 11 | 37 / 23 |
| 11-19 | 56 / 42 | 1 BRFH | 0 | 1 BRFH (💋 building) | 0 | BRFH | — | 10 / 8 | 35 / 26 |
| 11-20 | 61 / 43 | 4 DBGI FRTT SEGG TGHL | 4 | 0 | 1 SEGG | DBGI FRTT TGHL | MRM | 17 / 10 | 37 / 25 |
| 11-23 | 71 / 54 | 0 | 0 | 0 | 0 | — | BDMD SMTK SMX | 14 / 11 | 41 / 32 |
| 11-24 | 83 / 59 | 1 FFR | 1 | 0 | 1 | — | GMEX JZ | 12 / 10 | 44 / 35 |
| 11-25 | 94 / 61 | 3 BGLC NXAT RADX | 3 | 0 | 3 | — | RAYA | 15 / 12 | 39 / 30 |
| 11-27 (half day) | 92 / 62 | 2 FOFO LONA | 2 | 0 | 0 | FOFO LONA | DKI MNDR RMSG | 22 / 16 | 45 / 31 |
| 11-30 | 91 / 61 | 0 | 0 | 0 | 0 | — | RETO | 15 / 12 | 47 / 35 |
| 12-01 | 88 / 69 | 0 | 0 | 0 | 0 | — | — | 16 / 12 | 58 / 40 |
| 12-02 | 95 / 60 | 6 BFRG BGL CABO GNS LVWR TDIC | 5 (LVWR = his own 👤 row) | 1 BGL (💋 building) | 5 BFRG BGL CABO GNS TDIC | LVWR | — | 23 / 20 | 53 / 42 |
| **11 sessions (all complete)** | | **19 (0 on 4 sessions)** | **17** | **2** | **12 (0 on 6 sessions)** | 7 | | **169 / 134** | **484 / 353** |

- Reading A adds 2 names in 11 sessions that 🌆 does not carry, both 💋 Kiss & Fly building (💋 is not in
  `EOD_INTACT_SETUPS`): BRFH 11-19 (144,005 shares, under K11) and BGL 12-02 (8,457,520 tracker). 1 of 12 with the floor,
  2 of 19 without. A 🌙 own section would have held at most 2 rows in 11 sessions.
- Readings B / C bring many names 🌆 does not carry: B 152 of 169 (≈14 a session; 123 of 134 with the floor), C 467 of
  484 (≈42 a session; 342 of 353 with the floor). Not all of those lack a Watch row (a name that armed during B is on ✅
  All rules). Proxy, K11 floor on (rev 1, 17:48, 12-02 partial — NOT re-run at 20:06): never armed in B = 63 of 126 for
  B (≈6 a session), 198 of 350 for C (≈18 a session). 👤 / 🤖 membership at the seat minute was not replayed —
  approximate.
- The K11 floor removes 7 of the 19 reading-A names (BRFH DBGI FRTT TGHL FOFO LONA LVWR), LVWR among them (950,569 at
  20:06; trigger 2.09, stop 2.0224, 🌀 armed since 16:58, day 2 of 3 on his scanner).

### Other findings (same probe)

- **Stops that are not stops.** 32 docs were live at a cut in 11 sessions: 18 armed — 17 `ledger.plan_of` "ok", 1
  "no_risk" (CABO 12-02, trigger 3.00 = stop 3.00 → its 🌙 card is level-free); 14 building — `last.stop == last.px` on
  11 (FRTT TGHL BDMD SMTK SMX NXAT RADX BRFH FFR BGL TDIC), `plan_of` "no_risk" on 2 (BRFH 0.7304 / 0.7304, FFR 0.53 /
  0.53). For a building read the stored stop tracks the price. The live 🆕 strip prints it
  today — same flaw, NOT touched (HIS CALL 11).
- **Volume source.** Names under the K11 floor by `auto.volume_of` (scan row first) but at / over it by the tracker
  number: 0 in reading A, 0 in B, 0 in C over 11 sessions.
- **The 🪦 step on the seat day.** A name on its LAST listed scanner day at B (day 3 of 3) gets a `graveyard` step from
  `potential.mark_graveyard` at the FIRST 🚩 pass of the seat day (04:01 on 9 of 10 seat days; 07:51 on 12-01). The 👀
  loop is spawned by the same cron pass; `eodwatch.intact_names` reads the RAW last step, so the order of two writes in
  the same minute decides whether 🌆 seats it. Exposed, non-🚫: DBGI FRTT TGHL (B 11-20) = 3 of the 17 carried names.
  Tomorrow (20:06): none of the 6 reading-A names has a 🪦 step due on 12-03. Not measured. The 🌙 list reads B's own steps and is immune (HIS CALL 4).
- **Out-of-band 🌆 judge.** The live 🌆 doc holds `judged["2026-12-01"].at` = 12-01 22:14:29 ET with entries of session
  12-02 — not the loop's clock. Something called the step with S = 12-02 that evening. Not explained; flagged.
- Live loop 17:46 ET: `n_names` 78, wall 8.1 s of 35 s. The build adds NO name to the loop.

### Re-run it

The repo probe calls ONLY the engine (`eodpot.judge` + `eodpot.select`) and `eodwatch.intact_names`, plus the tracker
read the judge itself makes; it writes nothing:

```bash
cd backend && .venv/bin/python scripts/gajjala_watch_eodpot_probe.py 2026-11-20 2026-11-25 2026-12-01 2026-12-02
```

For each session B and each reading (`live_at_cut`, `after_close`, `every`), floor off AND on (`C.AUTO_MIN_VOLUME`): kept
names (setup, kind, time, trigger, stop, plan, whether the levels print), left-out names per key, carried by 🌆 intact or
not, both volume numbers (scan row, tracker) and the K11 flips, and the names whose 🪦 step landed on the seat day.
`--json` for machine output. An unreadable session prints `unreadable`, never a guess. The running containers hold
origin/main — before the deploy run it in a throwaway container with the worktree's `backend/` mounted read-only (spec
§5.2), never during RTH. `tests/test_gajjala_watch_eodpot_probe_2026_12_02.py` pins probe == engine on a fixture.

## Payload diff (spec §3.4 — the WHOLE diff)

| Where | Key | When present |
|---|---|---|
| board | `eodpot: {state, base, lead, title, n, items[], skipped_text}` or `{state: "unreadable", text}` | full board only; B judged or an entry of S exists; switch on |
| board.info | `eodpot_text` | only while `eodpot.state == "ok"` is served |
| row | `eodpot: {text, title, live}` | every row (full board and pending poll) whose name is a 🌙 entry of S |

`row.auto`, `row.org`, `sections[]`, `auto`, `eod`, `rules` do not change by one key. With no 🌙 doc NONE of these keys
appears — existing goldens move by zero keys.

Before (today, LVWR his own 👤 row):

```json
{"rows": [{"symbol": "LVWR", "org": {"group": "yours"}, "...": "..."}],
 "newpot": {"...": "..."}, "info": {"newpot_text": "...", "...": "..."}}
```

After (seat day 12-03; LVWR on his own 👤 list, BFRG a 🌆 `intact` seat — both on the 🌙 list). The served strings below
were rendered by the engine (`eodpot.item` / `tag_block` / `rules_line`) from an illustrative entry:

```json
{"rows": [{"symbol": "LVWR", "org": {"group": "yours"}, "...": "...",
           "eodpot": {"text": "🌙 12-02", "title": "🌙 12-02 17:31 · trigger 2.09 · stop 2.02 · trigger armed", "live": true}},
          {"symbol": "BFRG", "...": "(its 🌆 row, unchanged)",
           "eodpot": {"text": "🌙 12-02", "title": "🌙 12-02 19:46 · building", "live": true}}],
 "eodpot": {"state": "ok", "base": "2026-12-02", "lead": "🌙", "title": "🌙 EOD potentials · 2", "n": 2,
            "items": [{"symbol": "LVWR", "setup": "intraday_vcp", "emoji": "🌀", "label": "Intraday VCP",
                       "kind": "armed", "live": true, "trigger": 2.09, "stop": 2.0224, "at_et": "17:31",
                       "text": "🌙 12-02 17:31 · trigger 2.09 · stop 2.02 · trigger armed", "url": "..."},
                      {"symbol": "BFRG", "setup": "reversal_squeeze", "emoji": "🎾", "label": "Reversal Squeeze",
                       "kind": "building", "live": true, "trigger": null, "stop": null, "at_et": "19:46",
                       "text": "🌙 12-02 19:46 · building", "url": "..."}],
            "skipped_text": null},
 "info": {"eodpot_text": "🌙 EOD potentials (owner only, display only): every name that was still a 🧠 potential when the last session ended, after hours included; names on your 🚫 list and ⛔🩳🔒 adds and names you × are left out. A mark for the next session only — a card in the top strip and a 🌙 chip on its Watch card. It adds no name to the Watch (the 🌆 end-of-session seats do). Trigger and stop are that session's last stored read, printed for a trigger-armed potential only, not re-read. UNMEASURED.", "...": "..."}}
```

(Illustrative entry — BFRG's time and kind are made up; the words come from the `C.EODPOT_*` constants, the numbers from B's stored read. A building card serves `trigger` / `stop` null.)

## How to flip the reading and the floor

Both are ONE line in `backend/chart_maps/gajjala_watch/constants.py`:

- Reading: `EODPOT_READING = EODPOT_READINGS[0]` (`live_at_cut`, built). `EODPOT_READINGS[1]` = `after_close` (a potential
  at any time after the regular close), `EODPOT_READINGS[2]` = `every` (any potential of the day).
- Floor: `EODPOT_MIN_VOLUME = None` (built, no floor). ON = `EODPOT_MIN_VOLUME = AUTO_MIN_VOLUME` (GG K11 by name) —
  never a typed number. Volume = `auto.volume_of` (scan row first, then the tracker's number).
- Keep: `EODPOT_KEEP_SESSIONS = 1`. Kill switch: `EODPOT_ON = False`.

`judged[B]` is written once per session: a flip deployed mid-session changes nothing until the next session's judge (the
stored `reading` / `floor` say which rule made today's list). Never hand-edit the doc.

## HIS CALL (nothing below is decided by an agent; the build ships the stated default behind one line)

0. **Told FIRST (a fact):** potentials already go to the Watch at EOD (🌆 `intact`) — 🌀 ➖ 🎾, kept 2 sessions, no
   floor, 🚫 and his × out. This build adds the 🌙 MARK and the cards in the empty space.
1. **WHICH names carry the 🌙 mark** (`EODPOT_READING`): A `live_at_cut` (built) = 19 names in 11 sessions, 0 on 4, all
   but 2 (both 💋) already a 🌆 seat · B `after_close` ≈ 15 a session (≈ 12 with K11) · C `every` ≈ 44 a session
   (≈ 32 with K11) · D cheaper: no list, the mark only on 🌆 `intact` seats (his own names — LVWR — then get NO mark).
   B and C only make sense with own rows (call 5).
2. **K11 floor on the mark** (`EODPOT_MIN_VOLUME`) — built OFF (= 🌆 `intact`); ON un-marks 7 of 19 (LVWR, DBGI, FRTT,
   TGHL, FOFO, LONA, BRFH) while 🌆 still seats all but BRFH.
3. **🚩 Bull Flag / 💋 Kiss & Fly** get the 🌙 mark but 🌆 does not seat them — add them to `EOD_INTACT_SETUPS`, or leave.
4. **The 🪦 race in 🌆 `intact`** — 3 of 17 carried names (DBGI FRTT TGHL); tomorrow none due (20:06). Fix = `intact_names` reads the
   session's own steps, or leave. The 🌙 card shows it either way.
5. **Own rows + the section "🌙 EOD potentials · N"** — HELD (below).
6. **Keep** — the mark lasts the next session only; the 🌆 seat lasts 2 (its second day shows without 🌙).
7. **Glyph** — 🌙 collides with K10 Post-market; alternatives 🌃 / 🌜 / 🧠🌙.
8. **⛔🩳🔒 adds** — left out (built) vs marked.
9. **Evening preview** — the list appears at 04:01, not at 20:05 the same evening. Not built.
10. **His own names** get the 🌙 chip (built) vs no mark on 👤 rows.
11. **Words** — every 🌙 word is mine; the 🆕 strip still prints "stop" on a building potential — same fix there, or leave.
12. **Which setup a name shows** when two qualify — armed first, then newest, then the 🤖 setup rank (built) vs 🎾 first.
13. **His ×** on any row of the name hides its 🌙 card for that session and the next (built) vs the session only vs never.
14. **A study** — "still a potential at 20:05 → next session" is UNMEASURED; the priors are null or negative.
15. **If the floor is on: which volume** — scan row first (built, every 🤖 rule) vs the tracker at the cut. 0 flips in 11
    sessions under any reading.

## HELD — own rows + the section "🌙 EOD potentials · N" (NOT in this build)

Built ONLY after his answer to calls 1 / 5 (reading B or C, or "seat them anyway"), on top of the SAME doc: an engine
`current_symbols` / `row_block`, a sixth section key LAST, the loop seating the names, `payload` / `sections` / `api` /
`levels` / `run_rules` wiring, FE `GGW_EODPOT_WHY` / `ggwIsEodPotRow` (a 🌙 own row never joins his ▦ pick). Eight pins
move then. Cost to measure first: B ≈ +6 to +13, C ≈ +18 to +42 own rows a session on a board at 78 of the hub's 80 and
8.1 s of 35 s — a loop wall probe in a throwaway container before any deploy. Under reading A the section would have
held at most 2 rows in 11 sessions (BRFH, BGL — both 💋).
