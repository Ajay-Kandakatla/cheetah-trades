# 👀 Watch automatic seats earned under 50¢ — one cleanup run (2026-12-11)

Tag vs GG: ✅ inside (GG S8 19:12: "anything from 50 cents to $100"). Display and tracking only. UNMEASURED: this cleans
a display list. There is no signal to test.

## His words

- 2026-12-10. He was asked: "ZBAO, INV and UAVS are under 50¢ and sit on the 👀 Watch through the 📅 runner seats (10
  sessions after a big run) and the other automatic seats. Should those seats follow the 50¢ rule too?" He picked
  **"Yes, 50¢ everywhere (Recommended)"**: "No automatic Watch seat for a name under $0.50; ZBAO, INV and UAVS leave on
  the next pass. Names you add yourself still stay." (Gate G0. The main session holds his message; the planner saw
  only the task text.)
- 2026-12-11 ~01:10 ET. He was asked which price says "under 50¢", with the table below in front of him. He picked
  **"Clear all 35 now (Recommended)"**: reading A, the scanner's last stored price, as a one-time cleanup. MTEN, FAMI
  and AIFC are kept back. His own adds (AUID, GIPR) keep their tile. (Gate G1.)

Spec: seat50 rev 2. The 12-10 floor change is in `scan_floor_50c_2026_12_10.md`.

## Every automatic source of names on the 👀 Watch

All seats live in `gajjala_watch_list`.

| # | source | doc | kept | out of band on 12-11 |
|---|---|---|---|---|
| 0 | 👤 his own adds | `owner` | until his × | never read for removal, never written |
| 1 | 🤖 🧠-potential seats | `auto` | this session | 0 |
| 2 | 🎯 A+ seats | `auto` | this session | 0 |
| 3 | ✅ all rules met | `rules` | 5 sessions | 0 |
| 4 | ⛔🩳🔒 SI / SSR potentials | `rules` | 5 sessions | 6 |
| 5 | 🌆 end-of-session seats | `eod` | 2 sessions | 2 |
| 6 | 📅 runner seats | `runners` | 10 sessions | 32 |
| 7 | 📅 runner record | `gajjala_watch_runtrack` | to day 10 | a record, not a seat |

Not seats, and not touched: the 🆕 new-potential strip, the 🌙 EOD-potential marks, the 📅 previous-day strip.

## Why a one-time cleanup and not a rule

- Since the floor deploy (12-10 ~07:25 ET), the scanner checks the band before a row can qualify. The stored price
  (`last`) is written only on a qualifying pass. So no stored price can be under $0.50 after that time. The newest
  under-band write is 12-10 07:09:33 ET (FAMI, POLA). INV's was 04:11. There is none after.
- Each engine judges a session once and does not re-read old sessions:
  - ✅ / ⛔🩳🔒 seat today's tracker docs, plus one earlier session back-filled once. Trackers exist only for listed names,
    and the list is band-filtered.
  - 🌆 judges the previous session once.
  - 📅 judges each completed session once. It re-reads the window only if its reading switch changes.
  - 🤖 starts empty every session.
- So every new automatic seat from 12-11 on starts from a price that passed the band. Only the seats earned before the
  floor needed clearing. A permanent rule would fire once and then be dead code inside the minute loop.

## The two readings

**A, the scanner's last stored price (his pick).** 35 names, from the probes of 2026-12-11 00:12–00:25 ET. The
tool's dry run at ~01:15 ET gave the same 35.

| | count |
|---|---|
| 👤 owner / 🤖 auto / ✅ rules / 🌆 eod / 📅 runners entries | 16 / 18 / 27 / 5 / 129 |
| distinct automatic names | 153 |
| names with no stored scanner doc in the 12-session window, or no price | 0 |
| names whose NEWEST stored scanner price is under $0.50 | **35** |
| of those, also on his own list (his tile stays) | 2 (AUID, GIPR) |
| by doc (a name can be in several) | 📅 32 · ⛔🩳🔒 6 (AIFC AUID IHRT INV UAVS ZCMD) · 🌆 2 (INV ZBAO) · 🤖 / 🎯 0 |

The three names in the question: ZBAO $0.169 (12-09) · INV $0.11645 (12-10) · UAVS $0.3547 (12-08). All three are in
the 35.

The 35, checked against the 📅 nightly close on file (newest row 12-09):

| group | count | names |
|---|---|---|
| the close on file is under $0.50 too | 28 | AIFC AMOD AUID BGL CISO FFAI GELS GIPR HDRN INTZ INV JDZG LOOP MVST PLAG POLA PWCM QCLS REFR RETO SLGB TPST WFF YOUL YRD ZBAO ZEO ZNB |
| no close on file | 5 | DCX IHRT OBAI UAVS ZCMD |
| **the close on file is IN band → held back** | **2** | MTEN, FAMI |

**B, the latest price (not built).** This would also clear 10 names that stay under reading A, because a close dated on
or after their scanner price is under $0.50:

| count | names (scanner price → close on file) |
|---|---|
| **10** | AIAI .535 → .439 · CIRC .515 → .296 · DAIC .6055 → .390 · GNS .7436 → .486 · KIDZ .961 → .497 · NAK .5888 → .318 · NXAT .8074 → .344 · SRFM .5528 → .322 · SXTC 4.855 → .107 · VRAX .5329 → .444 |
| +1 by its Watch tile (it has no 📅 record) | HUBC .695 (12-09) → about .31 (12-10) |

Reading B would be a new nightly rule and needs its own spec:

- the nightly close exists only for 📅 seats with an open record;
- the 12-10 record did not land, so every close was one session old;
- closes are split-adjusted when read and then frozen per row (FAMI shows $0.3791, then $2.25, inside one record);
- a name that closes back over 50¢ has no way back to a 📅 seat;
- it needs an engine in the minute loop, a served reason and a 📋 rules line.

## The held names

| name | scanner price | close on file | why held |
|---|---|---|---|
| MTEN | $0.3322 (11-27) | $0.97–1.15 every session 12-02 … 12-09 | the close is in band |
| FAMI | $0.26 (12-10 07:09) | $2.25 (12-09), $0.3791 (12-08) | a split: the two prices are on different scales |
| AIFC | $0.11 (12-07) | $0.098 / $0.0824 / $0.069 | the 12-10 Watch tile reads about $2.4–2.55 after a reverse split on 12-10. Both prices the tool reads say "under", so the tool does not hold it. Keep it with `--keep AIFC` |

The tool holds MTEN and FAMI on its own: a name whose close on file is in band (any date) is cleared only if `--clear`
names it. A close is evidence to HOLD a name, never to remove one.

## The tool

`backend/scripts/gajjala_watch_seat_floor_cleanup.py`. It is a **dry run unless `--apply`**. It is piped into the api
container, so it needs no deploy.

```bash
docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/gajjala_watch_seat_floor_cleanup.py
docker exec -i -w /app cheetah-market-app-api-1 python - --apply --keep AIFC < backend/scripts/gajjala_watch_seat_floor_cleanup.py
```

- **Reads.** One find of the five list docs. One projected find of the 🚩 scanner docs over the last 12 sessions
  (`C.RUNNERS_KEEP_SESSIONS` + `GC.STAY_LISTED_SESSIONS`; held docs are dropped). One projected find of the open 📅
  records.
- **The band test.** `scanner.stored_in_band`, the 🧠 list's own test. The tool types no price.
- **Verdicts:**
  - `in`: never cleared, even with `--clear`;
  - `clear`: cleared;
  - `held`: cleared only if `--clear` names it;
  - `no_price` / `no_doc`: never cleared (an unknown price is not under the floor).
- **With `--apply`.** The cleared entries leave the `rules`, `eod` and `runners` docs only. Each doc is written with
  the house compare-and-set (`auto._cas`). In the same write, its own `removed` list gets one record per name: reason
  `out_of_band` and the text "last scanner price $… on MM-DD — outside GG's $0.50–$100 band". The full entry of every
  name about to go is printed first (`PREIMAGE` lines).
- **Never written:** his own list (`owner`), the 🤖 `auto` doc, the 📅 record, the tiles, the state.
- **Flags:**
  - `--keep A,B` never clears these names;
  - `--clear A,B` also clears these HELD names. A name that is in band, has no price or doc, or holds no automatic
    seat is refused, and nothing is written;
  - `--keep-his` leaves the automatic entry of a name that is also on his own list;
  - `--off-hours` lets `--apply` run outside the 🚩 pass window (04:00–20:05 ET).

| exit | meaning |
|---|---|
| 0 | ok |
| 2 | `bad_clear`: a `--clear` name was refused; nothing written |
| 3 | the list, the scanner docs or the 📅 record could not be read; nothing written |
| 4 | `write_failed`: a doc lost every compare-and-set or the write raised. The other docs were still tried. Run it again: a second `--apply` is a no-op for what already landed |
| 5 | `outside_window`: `--apply` outside the pass window; nothing written |

Tests: `backend/tests/test_gajjala_watch_seat_floor_cleanup_2026_12_11.py`.

## What happens to the 📅 record (C7)

- A dropped 📅 seat's removal reason is `out_of_band`. The record's `seat_runs` reads only "dismissed", "aged" and
  "blocked", so it skips this one.
- An **open record runs on to day 10 with no seat-end mark.** That is one daily-bar read a night for each of about 28
  dropped runs.
- Closed records are not touched.
- **DCX and OBAI** were seated on 12-10 and have no record yet. After the cleanup they never get one.

## Risks

1. Reading A leaves 10 seated names under 50¢ by a newer close (+ HUBC by its tile), for up to 10 sessions on 📅.
2. Split names. FAMI and AIFC carry prices on two scales. The tool holds FAMI. AIFC needs `--keep AIFC` until a close
   of 12-10 or later is on file.
3. The nightly close was one session old (the 12-10 record did not land). The held test reads whatever is on file.
4. If the 📅 reading switch (`C.RUNNERS_SEAT_READING`) changes, the 📅 window is re-read and names are added, so dropped
   runners inside the window come back. If it changes before 12-24, run the tool again.
5. If `--apply` runs before a session's first loop minute, the ✅ engine's one back-fill of the previous session can
   re-add a name tracked on 12-10 before 07:25 ET. Hence the pass-window guard, and the dry run again the next morning
   after 04:05 ET.
6. The container runs origin/main. The tool imports private helpers of four modules (`_removed_rec`, `_entries`,
   `_cas` …). If main moves before the run, the dry run fails loudly before any read.
7. `eodwatch._removed_rec` takes `(sym, session, now, …)`; the other two take `(…, now, session, …)`. A test pins it.
8. `under_floor` is the Watch's volume word. The price word is `out_of_band`.
9. Nothing in the app says who left. The ✨ label and this doc carry it.
10. A dropped name's tile doc stays in `gajjala_watch_tiles` (audit). The payload serves listed names only.

## Open (his call)

1. Reading B, the latest price: a new nightly rule with its own spec (above).
2. The held names MTEN, FAMI and AIFC: kept (default) or cleared with `--clear`.
3. His own names that also hold an automatic seat (AUID, GIPR): the automatic entry is dropped and his tile stays
   (default), or `--keep-his`. If he later removes his own add, the automatic seat does not come back.
4. The 📅 record of the dropped runs: open records run on to day 10 with no seat-end mark.
5. No in-app line says who left. A served ⓘ line would need a payload and a frontend build.
6. 🚫 runners: a 🚫 runner stored under 50¢ is dropped by this one pass.
7. The $100 side: a stored price over $100 is dropped too. None exists.
8. A seat with no stored scanner price is kept and listed. None exists. The 12-session look-back is the planner's choice.
9. The words of the stored removal text and of the ✨ label are the planner's.

## Run log

**2026-12-11 04:09 ET — applied once, Ajay's pick "Clear all 35 now".**

- Dry run first (04:09 ET, session 2026-12-11, window 2026-11-25 … 2026-12-11): out of band 33. That is 2 fewer than the 35 on 12-10, because the window rolled forward a day: AMOD and MTEN left on their own. No name was added, so the list to clear was a subset of the one he approved.
- Command: `docker exec -i -w /app cheetah-market-app-api-1 python - --apply --keep AIFC < backend/scripts/gajjala_watch_seat_floor_cleanup.py`. Exit 0.
- Removed 33 entries covering 31 names. All three docs landed (`landed True`):

| Doc | Removed | Names |
|---|---|---|
| rules | 5 | INV AUID ZCMD IHRT UAVS |
| eod | 0 | — |
| runners | 28 | INV YOUL ZNB TPST JDZG LOOP BGL RETO GELS INTZ PWCM YRD GIPR HDRN REFR SLGB ZEO AUID MVST POLA QCLS PLAG FFAI WFF CISO ZBAO DCX OBAI |

- Kept: AIFC (`--keep`, reverse split). Held: FAMI (close on file $2.25 is in band). AUID and GIPR lost only their automatic entries. His own 👤 tiles stay.
- Not cleared, by design: 8 names that a latest-close rule would also drop (AIAI CIRC DAIC GNS NAK SRFM SXTC VRAX). The tool reads the scanner price (reading A).
- Dry run after: CLEAR 0 · HELD 1 (FAMI) · KEPT 1 (AIFC). Seats went from rules 19 / runners 128 to rules 14 / runners 100.
- The PREIMAGE of every removed entry is saved for a restore at `eod-audits/research/2026-12-11_watch_seat_cleanup_50c_apply.txt`.
