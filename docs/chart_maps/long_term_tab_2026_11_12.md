# 📅 Long Term tab — the weekly read, the store, the endpoint (2026-11-12)

His words (2026-11-12, ~21:00 ET): "Save this entire list for me. In a New tab - Long Term - Remember this analays criteria I am asking you to for this tab and keep updating it from all the other tabs info.. Weekly and if something gets dropped let me know when to like is Sales drop or Stage 2 to Stage 3 or stage 4 changes."

And (~21:20 ET): "Yeah I wanna find out the ones that are actually great in fundamentals and growth and sales and no debt but not growing in price action yet.."

This doc covers the run side (spec revision 2, WP-RUN): `backend/long_term_list/store.py`, `weekly.py`, `push.py`, `api.py`, the hook in `backend/sepa/context_refresh.py`, the router line in `backend/main.py`, the rules-panel section in `backend/supply_demand/rules_info.py` and the probe `backend/scripts/long_term_list_probe.py`. The criteria are in `long_term_criteria_2026_11_12.md`, the sources in `long_term_data_2026_11_12.md`, the page in `long_term_tab_frontend_2026_11_12.md`.

**UNMEASURED.** A saved list kept up to date. None of these lists is a buy signal.

## The endpoint — `GET /chart-maps/long-term`

- **Owner only (C10, HIS CALL §7 #11).** `ollama_chat.api.is_primary_admin` of the forwarded `X-User-Email` (`auth.maybe_current_user`), the gajjala pattern in `chart_maps/api.py`. Anyone else — another email, no email, or a direct call that receives the `Depends` object — gets exactly `{state: "owner_only", reason, title}` with HTTP 200. Nothing is read for them: no seed, no Mongo, no cached close.
- **Owner:** `payload.build_payload(seed, baseline, runs, forward_docs, zone_closes, now=, owner=True)`, NaN-scrubbed (`growth.api._scrub`), run in `asyncio.to_thread`. Reads the stored runs + forward docs and ONE request-time cache read: `sources.pankaj_closes` (the 40 🧭 names, one `bulk_cached_frames` find, closed bars only). The GET never builds a week.
- States: `seed_only` (no run yet — every saved row from the at-save baseline), `ready` (the latest run doc), `error` (+ reason: the seed's sha changed, or a build raised). Every state answers HTTP 200. No Mongo → `seed_only`.
- Payload keys: the §3.10 contract, pinned by `backend/tests/fixtures/long_term_list_payload_golden.json` (WP-CORE).

## Schedule and hook

- No crontab line (a deploy does not ship the crontab). `context_refresh.after_scan(kind)` — called by `sepa.cli scan` / `fast-scan`, i.e. the 16:30 ET `fast-scan --mode broad` — calls the fenced `_long_term_hook(kind)` after its summary log line, before `return s`. Its return value is unchanged.
- `weekly.spawn_after_scan(kind)`: `eligible(now)` (no Mongo) → pytest guard → `chart_maps.gajjala.run_1m._popen([python, "-m", "long_term_list.weekly", "--after-scan", kind], "long_term_list_weekly")` — detached, a new session, no inherited descriptors. The scan process never holds the 24 MB scan + 📉 build of this run.
- `eligible(now, force=False)`: `LONG_TERM_LIST_WEEKLY=0` → off (even forced) · `CHEETAH_IGNORE_HOLIDAY` active and not forced → refused · closed day (`market_hours.gate.closed_reason` at noon ET, zoneinfo clock, never the gate's fixed −4) · not the last trading day of the ISO week (every later day of the week closed: Thursday before Good Friday counts, Thanksgiving week runs Friday) · before `constants.RUN_AFTER_ET` (= `scanner.SEPA_RERATE_ET`, 4:30 PM ET). `force` (`--run-now`, the probe) skips the calendar and the clock.
- The session a run reads: today once open and past 4:30 PM ET, else the last open day before. The ISO week id is the session's week.
- Missed week (host asleep at 16:30 Friday): no automatic catch-up (§7 #9). Recovery, off-RTH, in the cron container: `python -m long_term_list.weekly --run-now`.

## Idempotency and the collections (all fenced; Mongo down → not run, never a raise)

| collection | writes | content |
|---|---|---|
| `long_term_list_runs` | INSERT ONLY, `_id` = ISO week (`2026-W46`) | session, trigger, built_at(_iso), duration, timings, per-source `{ok, reason, as_of, n}`, `names` (all 109: stage, sales with quarter end + read date, sector, `legs` per chip, `qualifies`, 🧭 `zone_read`, `flags`), `top` (each screened list's strip), `top_read`, `events`, `digest`, `constants` |
| `long_term_list_forward` | INSERT ONLY | `_id: "base"` frozen once `{session, kind: "open", prices, no_base, pool_prices, pool_no_base}` + one point per ISO week `{at, list_pct, per_category, per_symbol, rsp_pct, spy_pct, n_sessions, ci, placebo, n_stale, n_carried, n_names, backfilled}` |
| `long_term_list_claims` | insert = claim; state updates | `run:<week>` (claimed → done / failed), `digest:<week>` (only when the push is live) |

- A second run in the same week (cron or `--run-now`) → "already ran this week (2026-W46)", one run doc.
- A run that raises marks its claim `failed` + reason and returns `{ran: False, reason}`. A failed claim is retaken ONCE by a conditional update on that state, so `--run-now` can redo a crashed week; a `claimed` / `done` claim is never retaken.
- `--dry-run --out PATH` builds the week and writes the JSON; it claims, writes and pushes nothing.

## What a run does

seed + baseline + prior runs → previous flags (the latest run, else the baseline's) → `sources.load_all` → `facts.build` → per screened list `criteria.pick_top` = **this week's top** (≤ 10, sector cap 3, 🔥 2; ✨ `new` = not in the last strip that READ that list; week 1 compares with the seed's own names) → per saved name: `criteria.legs` + `qualifies` per chip, 🧭 `criteria.zone_read`, `absent` = sources it was read in last week and not this week → `notices.detect` → `notices.digest` → the forward record → insert run → insert points → `push.send_digest` → claim done.

- **The saved set is the seed, every week (C6).** No run adds or drops a name; strip names never become rows. A name missing from every source is still a row (`not_read`).
- Notices and ring causes: `notices.py` (WP-CORE). Only `stage_drop`, `sales_drop`, `started_moving` (`constants.RING_KINDS`) can ever ring.

## The digest and the phone (HELD, C9, HIS CALL §7 #1 — LIVE since 2026-11-12, see below)

`DIGEST_PUSH_MODE = "off"`: the digest is computed, stored on the run doc and shown on the tab ("Phone push is off — this digest shows here only."). `push.send_digest` returns "push off" before reading a pref, a claim or a sender. The held live path, in order: mode → kind registered in `push.subs.default_prefs()` → `CHEETAH_IGNORE_HOLIDAY` (a manual run never pushes) → closed day → `digest.rings` → the `hooks.notify_long_term_digest` hook exists → claim `digest:<week>` → ONE owner-scoped send to `subs._owner_email()`. Never `send_to_all`. The 8th keep-set kind is WP-PUSH's, not shipped.

**2026-11-12 — LIVE by his call** (pkzone spec §3.5; Ajay 2026-11-12: "Weekly and if something gets dropped let me know when to like is Sales drop or Stage 2 to Stage 3 or stage 4 changes."). `DIGEST_PUSH_MODE = "live"` under ONE owner keep-set kind `long_term` (`constants.KIND`, shared with the 🔔 zone reach — `long_term_zone_alerts_2026_11_12.md`); the hook is `hooks.notify_long_term`; the payload tag is `long_term:<ISO week>`; the ring set (`RING_KINDS`) and the body cap (6 lines + "+N more on the tab") are unchanged; one push per ISO week through the `digest:<week>` claim. New step right after the closed-day check: the app's push hours (`zone_edge.push_window`, 04:00–20:00 ET) read on the WALL clock at send time (`push._wall_et`, critique C6) — the weekly run hands its start clock, so a run that finishes after 20:00 is refused "outside the app's push hours" and the digest stays on the tab (no catch-up). The tab's digest line reads "Sent to your phone as this week's one push." when the week rang, "Nothing dropped or started moving this week — no push." when it did not. `weekly.py` is unchanged.

**2026-11-13 — digest line wording (refix):** the tab's digest line for a week that rang no longer says "Sent to your phone as this week's one push." It now reads "This week's digest rang — one push to your phone when allowed." (`words.pushed_text(rings=True)`). The GET builds that line from the run doc only, and `push.send_digest`'s result is stored on the `digest:<week>` claim doc, not the run doc, so a week the push refused (outside push hours, no phone, failed send, kind not registered) used to say "Sent" anyway. Reading the claim's push state on the GET was not built. Tests: `test_long_term_digest_live_2026_11_12.py::test_NEGATIVE_refused_week_line_never_says_sent` (4 cases), `::test_NEGATIVE_no_live_digest_line_claims_delivery`.

## The forward record

- Base = the OPEN of the first session after 2026-11-12 (`forward.base_session` → 2026-11-13), frozen once — and only when the cached RSP frame holds that session (an empty base is never frozen). All 109 saved names get a base price or are listed in `no_base`. The placebo pool (`load_universe("full")` names, one `bulk_cached_frames` read per run, closed bars) is frozen in the same doc as `pool_prices`.
- One point per ISO week at its last trading day (≤ the run's session); missing weeks are backfilled (`backfilled: true`); a stored week is never rewritten. A missing bar → the last close ≤ that day (`n_stale`); a missing frame → the last stored price (`n_carried`); the name stays in the mean.
- Headline = the 74 screened names, equal weight; 🧭 its own per-category line. `n_sessions` = RSP closed bars from the base session to the point. Under 21 sessions (`REBALANCE`, a display gate) the tab shows "Too early" and no number; after, a by-name bootstrap 95% CI (2000 draws) and a random-names placebo band (1000 draws), seed 20261112.

## Rules panel (ℹ️)

`"long_term"` sits immediately before `"luk"` in `SECTION_KEYS`; picks = the eight screened lists' criteria from `words.rules_lines()`, stops = "No stop, no target, no size: a saved list and its weekly reads." (the panel requires a non-empty stops list — judgement call, the house line the 📉 / 🔻 sections carry), alerts = notices, schedule, phone push, forward method; note = `words.NOTE`. No 🧭 / Pankaj line: the panel is served to every user.

## Probe

`backend/scripts/long_term_list_probe.py` — the `fallen_tab_probe.py` read-only form (writes recorded no-ops, non-Mongo connects refused, provider calls stubbed). Runs `sources.load_all` with every source timed, `weekly.run(dry_run=True, force=True)` (pool-frames seconds + max RSS), and `build_payload(owner=True)` from the dry run ("ready") and from Mongo ("seed_only"). Outputs `/out/long_term_dry.json`, `/out/long_term_payload.json`, `/out/long_term_payload_seed_only.json`, `/out/long_term_probe_summary.json`. **Not run by WP-RUN** — the numbers land here after the main session's throwaway-container run (spec §5.5, outside RTH).

## Tests (WP-RUN)

`tests/test_long_term_list_store.py`, `test_long_term_list_weekly.py`, `test_long_term_list_push.py`, `test_long_term_list_api.py`, `test_long_term_list_after_scan.py`, `test_rules_info_long_term.py`.

## Not done here

- The probe numbers (main session, §5.5). The phone push (WP-PUSH held; §7 #1 — LIVE since 2026-11-12, see above). Saving strip names (§7 #5). Opening the tab to other users (§7 #11). Automatic catch-up of a missed week (§7 #9).
- Every HIS CALL in spec §7 stays his.

## 2026-11-18 — 👥 shared viewers

Ajay: "Can you also make Long Term portfolio accessible to Chiru and Naresh.. Chiru has two names". `long_term_list/constants.SHARED_VIEWER_EMAILS` (both of Chiru's addresses + Naresh's, all on the oauth2 allowlist) read the same `GET /chart-maps/long-term` payload as the owner (`api._is_shared_viewer`, case-insensitive). Everyone else still gets exactly the `owner_only` block. Server-side only, nothing in the FE bundle. Read-only: the 🔔 zone pushes and the weekly digest stay the owner's. No ✨ entry (it would show to users who stay locked). Test `tests/test_long_term_list_shared_viewers_2026_11_18.py`. The commit also brings `backend/oauth2-emails.txt` in line with the live file (two addresses added through the admin API on 2026-09-29 and 2026-10-02 had never been committed).

## 2026-12-20 — Pankaj's zones from ZonesTrader

Ajay 2026-12-20: "match pankaj's new zones please from his app" + "this is his website" + https://zonestrader.com. Full record: `long_term_pankaj_zonestrader_2026_12_20.md`.

- **Two sources, two jobs.** The 11-12 seed (`C.SEED_FILE`, `C.SEED_SHA256`) stays FROZEN: the saved list (109 names), the weekly re-read, the notices, the digest ring set and the forward study keep reading it. His CURRENT zones come from `data/seed_2026_12_20_zonestrader.json` (`C.ZT_SEED_FILE`, own pin `C.ZT_SEED_SHA256`), read by ONE module, `long_term_list/zonestrader.py`; the tab, the 🔔 block, the zone pass and the weekly zone line read it.
- **The tab**: 200 unique rows (was 109); the 🧭 table 126 rows (35 saved + 91 zones-only), ordered by his ZT score high → low, the 40 saved names in their saved relative order, unscored stocks next, GLD and SLV last. The 96 new names are zones-only rows ("Zones only"): no stage / sales line, not on the weekly re-read, never in the digest or the forward study. AMD, ASTS, LNG, SMCI, SNDK stay in their own category and gain a 🧭 chip. NVDA reads his new ladder (C1 145–155 / C2 110–120 / C3 80–90), no Agg.
- **The GET**: still ONE `sources.pankaj_closes` call, now over every listed name ∪ the zone names. A broken zones file → `state: "error"` ("Pankaj's zones file could not be used: …"), never a fallback to the 11-12 zones.
- **The weekly run**: `weekly._current_zones(seed)` reads the current zones of the 40 saved 🧭 names once; close and close date still come from the week's facts (`facts.py` not edited). A zones-file fault does NOT fail the week: the 40 zone lines are skipped, the stage / sales digest and the forward point are written as usual, and the run doc records `sources.zones_file` with the reason (the tab's source list prints it). A frozen-seed fault still fails the week as before.
- **Stored runs are served as stored**: NVDA's W48 line "🧭 NVDA in Pankaj's C3 zone (145–155) at the 11-27 close" keeps its old label beside the new "C1 145–155".
- **Not built**: the 96 on the weekly re-read; widening the phone rings; the `/pankaj` page (still MRVL 195–210). Every default is HIS CALL — see the record's §13.
