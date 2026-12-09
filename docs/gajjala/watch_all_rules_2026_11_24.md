# ✅ All rules met → 👀 Watch, kept across sessions (2026-11-24)

> **2026-12-09:** a ✅ name stays all day on any session it met the rules; from the next session it leaves Watch once its
> newest board read breaks them (his answers: G0 "Next morning", G1 "Leave Watch entirely") — see the dated section at the end.

Spec: watchall rev 2 (planner, 2026-11-24 ~23:30 ET). Tag 🟡 — display / tracking only. No rule, gate, threshold, push,
A+ logic, 🧠 list or board change. UNMEASURED.

## The ask (Ajay, verbatim, 2026-11-24 ~22:45 ET, in order)

> "Also Add every potential with all rules broke move to watch list.." · "That should be my watch list" · "Gajjals rules
> are really good at finding good stocks but his entry logic has not been working out for maximum profits.. It takes a
> while to reach profile the 100% 200% he is taking about" · "Anytime stocks qualify all his rules should be auto added
> to the Watch list so I can keep tracking them later"

## The rule in plain words

A name goes onto 👀 Watch's ✅ **All rules met** list on the minute the loop sees that it met every one of Gajjala's
rules:

- its 🚩 card reached **trigger armed** — the 🧠 tracker's `state_path` turned into (`forming`, `armed`): every rule met,
  only the break missing (the same test as the 💧 push and the 🧠 armed push), **and** that session's volume is at or
  over GG's K11 floor (`C.RULES_MIN_VOLUME = GC.K11_MIN_SESSION_VOLUME`, 1,000,000 shares; the scan row, else the
  tracker's own number);
- **or** it is a 🎯 A+ (an A+ seat on the 🤖 list, or any A+ the minute classified — also the ones with no free 🤖 seat).
  No extra volume floor for an A+.

It stays while it met them within the last `C.RULES_KEEP_SESSIONS = GC.LEDGER_SPAN_SESSIONS` (5) market sessions,
today included (the ledger's own "5d" window). ↩️ back under / ✖️ stop printed never remove it. It leaves when:

- 5 sessions pass without it meeting the rules again ("aged");
- it joins your 🚫 list ("not_eligible");
- you × it ("dismissed") — that holds for the rest of that session even if it re-arms; a later session's new
  qualification seats it again.

Never added: your own names, a name on your 🚫 list, a name you ×'d that session (on the ✅ list **or** anywhere on the
Watch — the 🤖 list's × record counts too). No cap: nothing is ever evicted from 👤 / 🎯 / 🤖. **This list never rings**
(`C.RULES_PUSH_MODE = "off"`, its own switch — not tied to the 🤖 one); the board's 🧠 / 💧 / 🎯 pushes are unchanged.

Engine: `backend/chart_maps/gajjala_watch/allrules.py` (one doc `{_id: "rules"}` in `gajjala_watch_list`), run once a
minute right after the 🤖 step under the same lease. The loop reads the 🤖 doc **before** the 🤖 step (`auto_prior`) so
the previous session's × record is still there; a fault reading it writes nothing (an unknown × never seats a name).
✅ names join the minute frames **last** (`manual + auto + rules`), so the 35 s budget falls on them first.

## Bounded back-fill

On the first step of a new session the 🤖 doc still carries yesterday (its × record intact), so **yesterday's** trackers
are read once more — a pass after 20:05, a missed evening or tonight's post-close deploy is not lost
(`backfilled: ["<yesterday>"]` in the state doc's `rules` block). **Older sessions are never back-filled**: their ×
records are gone (the 🤖 doc resets at 04:00), so a full back-fill would re-seat names you removed. After this deploy the
first step (11-25 04:00) back-fills 11-24 only; 11-18..11-23 are not read.

## ▶ Rules on a ✅ tile (2026-11-24)

Every ✅ tile carries the ▶ Rules button, so the ▶ Rules listing (`run_rules.watch_names`) is the loop's own listing
(`levels._listed`): your names, then today's 🤖 names, then the ✅ all-rules names **last** (fold-de-duplicated). Before
this fix a ✅ name answered "is not on your Watch — add it first". A fault reading the ✅ list skips only the ✅ names
(one log line); your names and 🤖 still run. A name on none of the three lists still answers "not on your Watch".

**2026-11-24 refix — once per session.** The ✅ doc records each back-filled session in `backfilled_sessions` (pruned to
the window, written with the step's one compare-and-set). A session already recorded is never read again. Before this,
a 🤖 doc left on yesterday (no entries, removals or × yesterday and none yet today, so the 🤖 step wrote nothing) made
every minute re-read yesterday's trackers and `backfilled` read `[yesterday]` all day. A read fault records nothing,
so the next minute retries; a dry step records nothing.

## Today's store (read-only container probes, 2026-11-24 ~22:50 ET)

| | n |
|---|---|
| GG5 🧠 tracker docs / distinct names | 83 / 59 |
| names armed at any time today | 31 |
| … with session volume ≥ K11 | 27 |
| … and not on your 🚫 list | 22 (6 of them your own names) |
| … of those ×'d by you today (🤖 doc `dismissed`) | 2 — BAK, GLXG |
| on 👀 at day end (🤖 9 + 👤 8) | 17 of 31 |
| never seated | 8 — 🚫 6 (HUHU MRM MEDS SCAG STAK BDMD) · under K11 1 (AMCI 171k) · BAK (armed 09:41, ×'d) |
| seated then gone | 6 — ↩️/✖️ ABTS CUE DWTX · "made_room" VIVS UCL · GLXG (➕ then you ×'d it) |
| armed for ONE 5-min pass only | 5 (AMCI, IVVD, STAK, WETO, ONFO→A+) |
| first armed outside RTH | 13 |
| armed with NO 🧠 push record | 3 — ABTS, KITT, VIVS |
| A+ `aplus_skipped` today | 0 |

Expected at the first step 11-25 04:00 (back-fill of 11-24): ≈ 14 = 22 − your 6 − ×'d BAK, GLXG (your list at 04:00
decides the 6). Steady state at N = 5: ≈ 45–56 names minus your own and your ×.

Prior measurement (the only number bearing on N): multiday study
`eod-audits/research/2026-11-18_multiday_runners/runners.csv` — median sessions_to_peak = 4; 64 of 165 runs (38.8 %) peak
after session 5 (winners only, cut at 10 sessions → a lower bound). No edge is claimed.

## HIS CALL

1. N = `GC.LEDGER_SPAN_SESSIONS` (5, today included) — or `GC.LEDGER_SPAN_SESSIONS_LONG` (10), or until GG's "fade"
   (not built). GG's words "2 or 3 days and sometimes 2 weeks" sit closer to 10.
2. 🚫 names are not seated (today 6) — shown as a count in ℹ️.
3. K11 judged on the session's LATEST volume (the 🤖 rule) — looser than the A+ (entry pass) and 💧 (its own pass).
4. × blocks the rest of that session even if it re-arms; a later session seats it again.
5. Order 👤 → 🎯 → 🤖 → ✅ (built).
6. A 🤖 seat that is also ✅ is shown once (in 🤖 while seated) and still counts toward the 🤖 18.
7. ✅ folded by default on the phone; desktop shows it after 🤖 with no fold.
8. `RULES_PUSH_MODE` "off": ✅ names never ring the 1-min cross, independent of the 🤖 switch.
9. "Anytime they qualify" also seats names that armed then failed the same day, armed for one 5-min pass, first armed
   outside RTH, or never rang a 🧠 push. Any filter on these is a rule change.
10. Live-tick cap 80 per tab: the refused tail is ✅; on the phone ✅ ticks only while open.
11. Every served word (section title, hints, ✅ chip, × title).
12. His queued multi-day "track until they fade" ask is answered only for all-rules names and only by a session count.
13. 1-min page retired → GG1 armed names do not qualify while it is off.
14. 🎯 A+ also enter ✅ (carry past the session), kind "aplus", no extra volume floor.
15. Back-fill: only the session before the deploy is read; a full 5-session back-fill would re-seat names you removed.

## 2026-11-24 — ⛔🩳🔒 SI / SSR / Reg SHO potentials ride the same engine (spec sissr rev 2 §3.6, WP be-watch)

Ajay: "Then potentials to be alerts sooner - add them to watch list and give them a time stamp of the day" · "Days past
little bit like AKAN is what I am mainly looking for many were so confident on SSR..". No second seating path:
`allrules.step` reads a THIRD record kind, `C.RULES_KINDS[2] = "si_ssr"` — a 🧠 tracker doc carrying `potential.track`'s
one-time `si_ssr` stamp (the first pass the name was tagged 🩳 / ⛔ / 🔒 AND a potential; `C.RULES_TRACKER_FIELDS` gains
`si_ssr` and `si_ssr_add`). Same K11 floor (`skip` honoured for kinds 0 and 2), same × / 🚫 / keep window. Precedence
aplus > armed > si_ssr: an entry never downgrades; a si_ssr entry that later arms or turns A+ becomes ✅ with the ✅
records' met times; a si_ssr-only read never refreshes a ✅ entry. The entry keeps the EARLIEST stamp. [C2] A tracker of
an ADDED ⛔🔒 name (`si_ssr_add`, `si_ssr_names.is_add`) is never an armed record (a fault in the add test fails closed);
`auto.py` drops added names from 🎯 A+ arrivals, current-potential and tracker-only arrivals and from `aplus_now`
(`skipped["si_ssr"]`, counted once per name; `SKIPPED_KEYS` appended), so they never take or evict a 🤖 / 🎯 seat. [C5]
🚫 names whose records are all si_ssr are `not_eligible_sissr` (state doc `rules`, `C.RULES_OUT_KEYS` appended); the ✅
`not_eligible` count is unchanged. Served: section "sissr" after ✅, folded, its chip text `C.SISSR_WHEN` from the STORED
stamp (`sections.sissr_words`), the head `rules` gains `sissr_n` / `sissr_not_eligible_n` and `n` counts ✅ rows only.
Display / tracking only — it rings nothing (`C.RULES_PUSH_MODE` "off"). UNMEASURED. Tests:
`backend/tests/test_gajjala_watch_si_ssr_2026_11_24.py`; golden `frontend/src/lib/__fixtures__/ggwSiSsr.golden.json`.

## 2026-12-09 — a name leaves when it breaks the rules

Spec rulesbroke rev 2 (2026-12-09). Tag 🟡 — list hygiene on a display-only list. No new signal, gate or push. UNMEASURED.

Ajay, verbatim, 2026-12-09 08:40 ET (with a screenshot of the ✅ section, 34 names):

> "Also can you clean up the all rules met ones the break the rules"

**Superseded here:** the 11-24 line "↩️ back under / ✖️ stop printed never remove it" (rule section above) and 11-24
HIS CALL #9 ("any filter on these is a rule change") — this is that rule change, on his word.

**His answers, 2026-12-09 ~11:00 ET, verbatim:** G0 — "Next morning". G1 — "Leave Watch entirely".

### The rule in plain words

- **The day it meets them, it stays — all day** (G0), whatever that day's later reads say, so he can track it. A ✅
  qualifier of today is always seated; a ✅ name that met them today is never removed as broken today.
- **From the next session on**, each ✅ name (kind armed or A+) whose last met day is EARLIER than today is judged every
  minute by its **newest stored board read** in the 5-session window (`gajjala_reads`: today's read when there is one,
  else the newest older one). The cleanup lands at the next session's first step (04:00 ET), or later that day once a
  read shows it broken. The day boundary is ONE helper, `allrules._judged` (last met day strictly before today).
- It still meets the rules when any of its five setups reads **trigger armed** (`PT.potential_kind`) or **A+ /
  triggered** (`entry_marks.BREAK_STATES`). When none does it **leaves Watch** (G1), stored reason `rules_broken` (one
  record per name and session). None goes back to ⛔🩳🔒: `C.RULES_BROKEN_TO_SISSR = False`. The switch and its code
  stay (True would send a name with an in-window ⛔🩳🔒 stamp back there in place).
- The once-per-session back-fill of the previous session is judged too: a qualifier record of yesterday whose name's
  newest read is broken is not seated (counted `skipped.rules_broken`).

| Case | Result |
|---|---|
| met them today, today's later read broken | **stays all day** (judged from the next session) |
| today's qualifier, read already broken | **seated** (stays all day) |
| last met an earlier session, newest read building / partial / invalid / no setup / stopped / forming without a kind | leaves Watch |
| yesterday's back-fill record, newest read broken | not seated |
| newest read armed / A+ / triggered on ANY setup | stays |
| older read armed, today's read dead | leaves |
| older read dead, today's read armed | stays |
| no board read of the name in the window | stays |
| last met on a session newer than its newest read | stays |
| newest read unreadable, or the add test fails | stays |
| newest read is an ADDED ⛔🔒 read that reads armed | does not meet → leaves |
| a board read fault | nothing judged, nothing written that minute |
| it re-arms later | seated again (a new entry; earlier history not restored) — and stays that day |
| aged and broken / 🚫 and broken | "aged" / "not_eligible" (the old order wins) |

**What stays as it was:** an unknown never removes; the ⛔🩳🔒 list itself is not cleaned (its entries are never
judged); the 🧠 tracker is not the judge; adds, ×, 🚫, the window, the floor and "never rings" are unchanged.

### Under his answers (read-only probe, api container, 2026-12-09 11:59 ET, doc rev 1670)

44 entries in the window = 36 ✅ (24 armed + 12 A+) + 8 ⛔🩳🔒 (not judged).

| | n | names |
|---|---|---|
| ✅ that met them today → stay all day | 6 | CHWY DRMA IREN NAVN OLOX TROO |
| ✅ last met before today, newest read broken → leave at the first step after the deploy | 30 | ABTS ALVO AMOD BNAI CHGA CODX CRWV DPU EVRL FFR FOFO FSP GIPR GSUN HIHO ICCM IZM JEM JLHL MYSE POAS PPBT QXL RDHL RIME RKTO SMCI SRTM WBUY ZYN |
| ✅ kept / unknown among those | 0 / 0 | |
| **tomorrow 12-10 04:00 ET by today's reads so far** (`--next`): leave | **35** | the 30 + DRMA IREN NAVN OLOX TROO |
| **tomorrow by today's reads so far**: stay | **1** | CHWY |

Today's reads move with the tape: a name that re-arms or reads A+ / triggered before the close stays tomorrow. Re-run:

```bash
docker exec -i -w /app cheetah-market-app-api-1 python - --next < backend/scripts/gajjala_watch_allrules_broke_probe.py
```

### Before his answers (read-only probe, api container, 2026-12-09 09:47 ET, doc rev 1641 — rev 2 defaults, superseded)

| | n |
|---|---|
| entries in the window | 39 = 33 ✅ (22 armed + 11 A+) + 6 ⛔🩳🔒 |
| ✅ whose newest board read still meets | **1** — CHWY |
| ✅ with no read / unreadable read / read older than its met day | 0 |
| ✅ broken → back to ⛔🩳🔒 (stamp inside the window) | **21** — ABTS AMOD BNAI CODX CRWV DPU FFR FOFO FSP GSUN IZM JLHL MYSE OLOX POAS PPBT QXL RDHL RIME RKTO SMCI |
| ✅ broken → leave Watch | **11** — ALVO CHGA EVRL GIPR HIHO ICCM JEM NAVN SRTM WBUY ZYN |
| ⛔🩳🔒 not judged (out of scope) | 6 — AIAI AUID FRSX INV MBX ZCMD |

The list moves with the tape (at 09:40 the planner's run had CHWY and OLOX kept, 20 back, 10 leave). Re-run right before
the deploy and use the fresh sets.

Seat time under the rule, 4 full sessions 12-03..12-08, 106 name-days that met the rules (planner / critic `p5.py`,
09:45 ET; timed on the tracker's steps, which equal the board read of the same setup 21 of 21 today; a count, not an
edge claim):

| | this rule | if building kept the seat |
|---|---|---|
| closed seats | 150 | 170 |
| median seat | **10 min** (p25 5, p75 24) | 10 min (p25 5, p75 25) |
| seats lasting one scanner pass | 61 of 150 | 55 of 170 |
| name-days seated 2+ times | 35 of 106 (max 6) | 44 of 106 |
| name-days still meeting at the day's last read | **9 of 106** | — |

### Read cost (`auto._read_docs`, 20 runs, 09:47 ET)

| read | docs | median ms | min | max |
|---|---|---|---|---|
| today's board reads (the find the 🤖 step already makes each minute) | 142 | **3.0** | 2.8 | 24.9 |
| the whole 5-session window (12-03, 12-04, 12-07, 12-08, 12-09) | 109 / 110 / 134 / 154 / 142 | 15.3 | 14.6 | 40.5 |

Steady state (every kept ✅ name read today): **+1 find ≈ +3 ms a minute**. Worst case (a kept name last read 4
sessions back): +5 finds ≈ +15 ms. Nothing to judge → no extra find. Re-run:

```bash
docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/gajjala_watch_allrules_broke_probe.py
```

The probe (`backend/scripts/gajjala_watch_allrules_broke_probe.py`) re-implements the rule from pieces main has, because
the container runs main; `backend/tests/test_gajjala_watch_allrules_broke_probe_2026_12_09.py` pins it equal to the
engine (`allrules.read_meets` / `rule_reads` / `rules_broken`, and `step(dry=True)` on one fixture).

### The re-pins

`backend/tests/test_gajjala_watch_eodpot_2026_12_02.py` — `SECTION_HINTS` was pinned equal to commit `9f92de71`; now
every key but `"rules"` still is, and `"rules"` differs from it by one sentence only:
"It stays until 5 sessions pass without it meeting them again, or your ×." →
"It stays all day on any session it meets them. From the next session it leaves once its newest read is no longer
trigger armed or A+; it also leaves once 5 sessions pass without it meeting them again, or on your ×."
The three golden fixtures (`ggwAllRules`, `ggwAllRules90`, `ggwSiSsr`) carry the same hint line — only that line was
changed (RE-PINNED 2026-12-09 notes in `test_gajjala_watch_allrules_payload_2026_11_24.py` and
`test_gajjala_watch_si_ssr_2026_11_24.py`). The ℹ️ Rules clause (`allrules.rules_line`) says the same in its words;
with the switch False it no longer says a name goes back to ⛔🩳🔒.

### Snapshot before the deploy, and the restore

```bash
mkdir -p /Users/ajay/clinet-test/eod-audits/research/2026-12-09_rulesbroke
docker exec -i -w /app cheetah-market-app-api-1 python - --dump < backend/scripts/gajjala_watch_allrules_broke_probe.py > /Users/ajay/clinet-test/eod-audits/research/2026-12-09_rulesbroke/rules_doc_before.json
```

`--dump` prints only the ✅ doc as JSON (stamps as ISO strings). A revert is one commit **plus** a restore: after the
revert and a cron redeploy, each dumped entry whose `last_met_session` is still inside the window and whose name is not
in the live ✅ doc is appended (stamps parsed back to datetimes), demoted entries replaced by their dumped form, with ONE
compare-and-set `update_one({"_id": "rules", "rev": <live rev>}, {"$set": {"entries": …, "rev": <live rev> + 1}})`.
Main session only, on his word only. Without it a revert re-seats only the names that arm again.

### HIS CALL — G0 and G1 ANSWERED 2026-12-09 ~11:00 ET

**G0 — answered "Next morning".** Was: the rev 2 build removed a name the minute its read broke (median time on ✅
10 min; 61 of 150 seats lasted one scanner pass; 35 of 106 name-days left and came back). Now: a name stays all day on
any session it met the rules; it is judged from the next session (`allrules._judged`, strict).

**G1 — answered "Leave Watch entirely".** `C.RULES_BROKEN_TO_SISSR = False`: every broken ✅ name leaves with reason
`rules_broken`; none goes back to ⛔🩳🔒 (rev 2 had sent 21 of 32 back). The ⛔🩳🔒 hint never said a broken ✅ name
comes back, so it is unchanged; the ℹ️ clause that did is gone with the switch.

Still open (unchanged by his two answers):

1. Building counts as broken — only trigger armed / A+ / triggered keep a seat; a winner leaves once the board reads the
   next structure (FFR 12-08, +11.9% over its trigger).
2. Stopped counts as broken — an A+ that printed its stop leaves ✅ (🎯 still keeps it all session).
3. 🪦 alone does not remove — the graveyard step is not read.
4. A name no longer read keeps its last read; no read in the window at all → stays.
5. The ⛔🩳🔒 list is not cleaned — all 6 there read dead by the same test; the same rule there is his word.
6. A 🧪-only A+ is judged on the 🚩 board's read (0 of 11 today).
7. Window length 5 unchanged.
8. Stored word `rules_broken`.
9. The 11-24 ✨ label still says "stays until 5 sessions pass" — leave it or reword it.
10. Every new served word — the ⓘ sentence and the ℹ️ Rules clause.
