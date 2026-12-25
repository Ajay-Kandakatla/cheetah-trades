"""🥇 Luk after an early close (Dot review package D, 2026-12-25).

2026-12-24 closed at 13:00 ET. The archived ↓ short cards of that session, as served live: Z entry bar 13:15 (trigger
27.75, stop 27.85), CBUS 13:05 (0.67 / 0.6914), ZG 13:05 (27.91 / 28.01), GDX 10:20 (78.16 / 78.44, state triggered).
Pinned here:
  1. an entry bar `luk.alerts.outside_rth` refuses → the card's `watch` block says "after the 13:00 ET close, history
     only" (the hour from the house calendar), the card is never served as an A+ and never a current feed candidate;
  2. after the session's close every card and the board say "watch ended", kept apart from the trade exit; GDX stays an
     archived trigger on every later pass, read and session;
  3. the ↓ shorts counts are the short setups' own; a count that side has no number for is null with a word.
NEGATIVES: a full day's 13:15 bar carries no flag; before the close no card says so; the pass's own card list (no ctx)
is unchanged; no stored doc is written. UNMEASURED.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from chart_maps.entry_feed import build as B
from chart_maps.entry_feed import constants as EC
from chart_maps.entry_feed import normalize_luk as NLK
from chart_maps.entry_feed import readonly as RO
from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import store as GS
from chart_maps.luk import alerts as LA
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LG
from chart_maps.luk import run as LR
from chart_maps.luk import short_cards as SCD
from chart_maps.luk import shorts as LSH
from chart_maps.luk import store as LS
from chart_maps.luk import tab as T
from mcp_rs import entry_context as MEC
from tests.test_entry_feed_normalize_2026_12_23 import FakeColl

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
HALF, FULL, NEXT = "2026-12-24", "2026-12-23", "2026-12-28"
SHORT = LC.LUK_SHORT_SUB
PS, PA = LC.LUK_SHORT_SETUPS
PR, ORH, PDH = LC.SETUPS
LATE_WHY = LSH._late_why(LC.LUK_TRIGGER_WINDOW_END_MIN)
HISTORY = "after the 13:00 ET close, history only"
LIVE = {"Z": ("listed", "13:15", 27.75, 27.85), "CBUS": ("listed", "13:05", 0.67, 0.6914),
        "ZG": ("listed", "13:05", 27.91, 28.01), "GDX": ("triggered", "10:20", 78.16, 78.44)}


def et(day, hh, mm, ss=0):
    y, m, d = (int(x) for x in day.split("-"))
    return datetime(y, m, d, hh, mm, ss, tzinfo=ET)


def read(setup, state, hhmm=None, trigger=10.0, stop=9.5, day=HALF, **kw):
    r = {"setup": setup, "state": state, "reason": "", "frame": "5m", "trigger": trigger, "stop": stop,
         "stop_src": "lod", "risk_pct": 1.0, "r_usd": abs(trigger - stop), "lod": stop,
         "entry_bar_t": f"{day} {hhmm}" if hhmm else None, "criteria": [], "facts": {},
         "listed_why": LATE_WHY if state == "listed" else None}
    if setup in LC.LUK_SHORT_SETUPS:
        r.update(side="short", stop_src="hod", hod=stop, lod=None)
    r.update(kw)
    return r


def doc(sym, setups, at, day=HALF, through=None, **kw):
    t5 = through or f"{at:%H:%M}"
    return dict({"_id": f"{day}|{sym}", "date": day, "symbol": sym, "at": at.astimezone(UTC),
                 "updated_at": at.astimezone(UTC), "as_of_bar_t5": f"{day} {t5}", "as_of_bar_t1": f"{day} {t5}",
                 "setups": setups, "facts": {}, "tile": {"bars5": [], "curves5": [], "vol_avg5": None},
                 "screens_rank": {}}, **kw)


def live_shorts(at, day=HALF):
    return [doc(s, {PS: read(PS, st, t, trig, stop, day=day), PA: read(PA, "none", day=day)}, at, day=day)
            for s, (st, t, trig, stop) in LIVE.items()]


def store(shorts=(), longs=(), pass_at=None, day=HALF, block=None, cron_id=True):
    colls = {n: FakeColl() for n in LS.LOGICAL}
    for d in longs:
        colls[GS.READS].docs[d["_id"]] = copy.deepcopy(d)
    colls[LS.SCREENS_KEY] = FakeColl()
    colls[LS.SHORT_READS_KEY] = FakeColl(shorts)
    colls[LS.SHORT_ALERTS_KEY] = FakeColl()
    if pass_at is not None:
        body = {"date": day, "at": pass_at.astimezone(UTC), "status": "ok", "errors": [], "n_read": 40,
                "screens": {"screened_n": 1130, "not_screened_n": 3}, "shortlist": {"n": 40}}
        if block is not None:
            body["shorts"] = block
        for i in (GS.LATEST_ID, GS.LATEST_CRON_ID):
            colls[GS.PASSES].docs[i] = dict(body, _id=i, pointer=i)
    return LS.LukStore(colls=colls), colls


BLOCK = {"on": True, "universe_n": 5505, "facts_n": 5000, "candidates_n": 68, "cut_n": 43, "parabolic_n": 0,
         "read_n": 25, "skipped": None}


def board(sub, now, st):
    return T.build(sub, now=now, store=st)


def cards(out):
    return {t["symbol"]: t for t in out["tiles"] + ((out.get("ended") or {}).get("tiles") or [])}


def feed(st, day, now, wall=None, side="short"):
    log = RO.ReadLog(now)
    out = B.build(EC.LUK, RO.read_store_luk(st, log=log), day, now, cron=True, extra={},
                  published_t=wall or now, log_=log)
    return {(c["symbol"], c["setup"]): c for c in out["candidates"][side]}


# ── 1. an entry bar after the 13:00 close ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now", [et(HALF, 13, 36), et(HALF, 16, 1), et(HALF, 20, 0), et("2026-12-25", 11, 0)])
def test_Z_CBUS_ZG_carry_the_history_words_and_GDX_does_not(now):
    c = cards(board(SHORT, now, store(live_shorts(now), pass_at=et(HALF, 13, 36), block=BLOCK)[0]))
    assert set(c) == set(LIVE)
    for sym, (state, hhmm, trigger, stop) in LIVE.items():
        assert LA.outside_rth(f"{HALF} {hhmm}", HALF, "5m") is (sym != "GDX")          # the ONE rule
        w = c[sym]["watch"]
        assert w["history_only"] is (sym != "GDX") and w["history_text"] == (HISTORY if sym != "GDX" else None)
        assert (c[sym]["state"], c[sym]["trigger"], c[sym]["stop"]) == (state, trigger, stop)      # still displayed
        assert c[sym]["entry_bar_t"] == f"{HALF} {hhmm}"


def test_NEGATIVE_a_full_day_1315_bar_carries_no_history_words():
    now = et(FULL, 13, 36)
    c = cards(board(SHORT, now, store(live_shorts(now, day=FULL), pass_at=now, day=FULL, block=BLOCK)[0]))
    assert set(c) == set(LIVE)
    assert all(t["watch"]["history_only"] is False and t["watch"]["history_text"] is None for t in c.values())


def test_the_hour_is_the_house_calendars():
    now = et(FULL, 16, 4)
    st, _ = store([doc("LATE", {PS: read(PS, "aplus", "16:05", day=FULL)}, now, day=FULL)], pass_at=now, day=FULL)
    w = cards(board(SHORT, now, st))["LATE"]["watch"]
    assert w["history_text"] == "after the 16:00 ET close, history only"


@pytest.mark.parametrize("hhmm,refused", [("13:00", False), ("13:01", True), ("13:05", True), ("09:30", True)])
def test_the_boundary_is_outside_rths_own(hhmm, refused):
    now = et(HALF, 13, 10)
    t = cards(board(SHORT, now, store([doc("AAA", {PS: read(PS, "triggered", hhmm)}, now)], pass_at=now)[0]))["AAA"]
    assert t["watch"]["history_only"] is refused is LA.outside_rth(f"{HALF} {hhmm}", HALF, "5m")
    if hhmm == "09:30":                                       # a bar before the open is never called "after the close"
        assert t["watch"]["history_text"] == "started before the 09:30 ET open, history only"


def test_an_unreadable_or_missing_entry_bar_on_a_trade_card_fails_closed():
    now = et(HALF, 11, 0)
    st, _ = store([doc("BAD", {PS: read(PS, "aplus", None)}, now),
                   doc("JNK", {PS: read(PS, "triggered", None, entry_bar_t="junk")}, now),
                   doc("FRM", {PS: read(PS, "forming", None)}, now)], pass_at=now)
    c = cards(board(SHORT, now, st))
    for s in ("BAD", "JNK"):
        assert c[s]["watch"]["history_only"] is True and c[s]["state"] == "triggered"
        assert c[s]["watch"]["history_text"] == "entry bar time not readable, history only"
    assert c["FRM"]["watch"]["history_only"] is False                     # nothing broke: no entry bar to refuse


@pytest.mark.parametrize("sub,setup", [(SHORT, PS), (SHORT, PA), (PR, PR), (ORH, ORH), (PDH, PDH)])
def test_a_refused_entry_bar_is_never_served_or_counted_as_an_aplus(sub, setup):
    now = et(HALF, 13, 6)
    d = doc("AAA", {setup: read(setup, "aplus", "13:05")}, now, through="13:05")
    short = setup in LC.LUK_SHORT_SETUPS
    st, colls = store([d] if short else [], [] if short else [d], pass_at=now, block=BLOCK)
    out = board(sub, now, st)
    t = cards(out)["AAA"]
    assert t["state"] == t["gajjala"]["state"] == "triggered" and "A+" not in t["state_label"]
    assert t["watch"]["history_text"] == HISTORY
    assert out["counts"]["aplus"] == 0 and out["counts"]["triggered"] == 1
    assert out["counts_text"].startswith("0 A+")
    kept = colls[LS.SHORT_READS_KEY if short else GS.READS].docs[d["_id"]]
    assert kept["setups"][setup]["state"] == "aplus"                      # NEGATIVE: the stored read is untouched
    assert not any(c.writes for c in colls.values())


def test_NEGATIVE_an_in_session_aplus_stays_an_aplus():
    now = et(HALF, 9, 46)
    for sub, setup in ((SHORT, PS), (PR, PR)):
        d = doc("AAA", {setup: read(setup, "aplus", "09:45")}, now, through="09:45")
        out = board(sub, now, store([d], [d], pass_at=now, block=BLOCK)[0])
        t = cards(out)["AAA"]
        assert t["state"] == "aplus" and out["counts"]["aplus"] == 1
        assert t["watch"] == {"ended": False, "ended_text": None, "exit_text": None, "history_only": False,
                              "history_text": None}
        assert out["watch"] == {"ended": False, "ended_text": None, "note_text": None}


def test_NEGATIVE_the_pass_own_card_list_is_unchanged():
    """luk.run._board_names calls tiles_for with no ctx: the stored state orders it, exactly as before."""
    now = et(HALF, 13, 6)
    docs = [doc("AAA", {PR: read(PR, "triggered", "10:20")}, now), doc("ZZZ", {PR: read(PR, "aplus", "13:05")}, now)]
    assert [t["state"] for t in T.tiles_for(docs, PR, caps={})] == ["aplus", "triggered"]
    assert LR._board_names(docs, []) == ["ZZZ", "AAA"]
    assert all(t["watch"]["ended"] is None for t in T.tiles_for(docs, PR, caps={}))    # not judged without a clock


# ── 2. watch ended ≠ trade exit ────────────────────────────────────────────────────────────────────────────────────
def test_after_the_actual_close_the_board_and_every_card_say_watch_ended():
    for now in (et(HALF, 13, 0), et(HALF, 13, 36), et("2026-12-25", 11, 0)):
        out = board(SHORT, now, store(live_shorts(now), pass_at=et(HALF, 12, 56), block=BLOCK)[0])
        assert out["watch"]["ended"] is True
        assert out["watch"]["ended_text"] == "watch ended — the 12-24 session closed 13:00 ET"
        assert out["watch"]["note_text"] == T.WATCH_NOTE_SHORT_TEXT and "does not know" in T.WATCH_NOTE_SHORT_TEXT
        for t in cards(out).values():
            assert t["watch"]["ended"] is True and t["watch"]["ended_text"] == out["watch"]["ended_text"]


def test_NEGATIVE_a_full_day_is_not_over_at_1300():
    now = et(FULL, 13, 36)
    out = board(SHORT, now, store(live_shorts(now, day=FULL), pass_at=now, day=FULL, block=BLOCK)[0])
    assert out["watch"]["ended"] is False
    assert cards(out)["GDX"]["watch"]["ended_text"] == "watch ended — entry window closed 10:30 ET"


def test_the_watch_end_never_says_the_trade_was_closed():
    now = et(HALF, 13, 36)
    t = cards(board(SHORT, now, store(live_shorts(now), pass_at=now, block=BLOCK)[0]))
    g = t["GDX"]
    assert g["state"] == "triggered" and g["ended"] is False and g["ended_why"] is None and g["ended_text"] is None
    assert g["watch"]["exit_text"] == T.WATCH_EXIT_TEXT and "not known" in T.WATCH_EXIT_TEXT
    assert t["Z"]["watch"]["exit_text"] is None                           # listed: never an entry, no exit to know


OPEN_TEXT, NO_ENTRY_TEXT = "open trade since 09:46 ET, not a new entry", "entry window closed 10:30 ET — not an entry"
ROW = {"exit_text": "", "fill_t": None, "through_date": None}


@pytest.mark.parametrize("trade,trade_text,said", [
    (dict(ROW, state="open", fill_t=et(HALF, 9, 46).isoformat(), through_date=HALF), OPEN_TEXT, False),
    (None, NO_ENTRY_TEXT, False),                                         # no 🏁 row: no paper trade was recorded
    (dict(ROW, state="no_entry"), NO_ENTRY_TEXT, False),                  # recorded, never filled: no trade
    (dict(ROW, state="pending"), NO_ENTRY_TEXT, True)])                   # recorded, not graded: the exit IS unknown
@pytest.mark.parametrize("day,now", [(HALF, et(HALF, 11, 0)), (HALF, et("2026-12-25", 11, 0))])
def test_a_long_card_says_exit_not_known_only_where_the_ledger_cannot_say(monkeypatch, day, now, trade, trade_text, said):
    crit = [{"key": T.WINDOW_CRIT_KEY, "label": "window", "ok": True}]
    d = doc("OPN", {PR: read(PR, "triggered", "09:45", criteria=crit), ORH: read(ORH, "none"), PDH: read(PDH, "none")},
            et(HALF, 10, 56))
    monkeypatch.setattr(LG, "card_trades", lambda _st, _s: {} if trade is None else {("OPN", PR): trade})
    out = board(PR, now, store((), [d], pass_at=et(HALF, 10, 56))[0])
    t = cards(out)["OPN"]
    assert t["ended"] is False and t["watch"]["ended"] is True and t["trade_text"] == trade_text
    assert t["watch"]["exit_text"] == (T.WATCH_EXIT_TEXT if said else None)
    if out["watch"]["ended"]:                                             # the long board reads its 🏁: no "not known"
        assert out["watch"]["note_text"] == T.WATCH_NOTE_TEXT and "not know" not in T.WATCH_NOTE_TEXT


def test_the_not_graded_word_is_the_ledgers_own():
    assert LG.state_of({"plan": LG.PLAN_OK, "at_utc": et(HALF, 9, 46)}, None) == T.TRADE_NOT_GRADED


def test_a_long_ledger_row_never_answers_for_a_short_card(monkeypatch):
    monkeypatch.setattr(LG, "card_trades", lambda _st, _s: {("GDX", PR): dict(ROW, state="open")})
    now = et(HALF, 13, 36)
    g = cards(board(SHORT, now, store(live_shorts(now), pass_at=now, block=BLOCK)[0]))["GDX"]
    assert g["watch"]["exit_text"] == T.WATCH_EXIT_TEXT


def test_a_stopped_card_keeps_its_own_exit_words_beside_the_watch_words():
    now = et(HALF, 13, 36)
    st, _ = store([doc("GDX", {PS: read(PS, "stopped", "10:20", 78.16, 78.44)}, now)], pass_at=now, block=BLOCK)
    g = cards(board(SHORT, now, st))["GDX"]
    assert g["ended"] is True and g["ended_text"].startswith("🏁 ended — ")
    assert g["watch"]["ended"] is True and g["watch"]["exit_text"] is None


@pytest.mark.parametrize("setup,end", [(PS, "10:30"), (PA, "10:00"), (PR, "10:30"), (ORH, "10:30"), (PDH, None)])
def test_the_entry_window_end_is_the_setups_own(setup, end):
    short = setup in LC.LUK_SHORT_SETUPS
    stamp = B.aware(NLK.window_end(setup, HALF)).astimezone(ET)
    for now, want in ((stamp, False), (stamp + timedelta(minutes=1), True)):
        if end is None and not want:
            continue                                                      # PDH: his window IS the session
        d = doc("AAA", {setup: read(setup, "triggered", "09:45")}, now)
        out = board(SHORT if short else setup, now, store([d], [d], pass_at=now, block=BLOCK)[0])
        w = cards(out)["AAA"]["watch"]
        assert w["ended"] is want
        if want and end:
            assert w["ended_text"] == f"watch ended — entry window closed {end} ET" and out["watch"]["ended"] is False
        elif want:
            assert w["ended_text"] == "watch ended — the 12-24 session closed 13:00 ET"


# ── GDX: an archived trigger on every later pass, read and session ─────────────────────────────────────────────────
@pytest.mark.parametrize("state", ["triggered", "aplus"])
@pytest.mark.parametrize("day,now", [(HALF, et(HALF, 10, 31)), (HALF, et(HALF, 12, 56)), (HALF, et(HALF, 13, 1)),
                                     (HALF, et(HALF, 16, 1)), (HALF, et("2026-12-25", 11, 0)),
                                     (NEXT, et(NEXT, 9, 46)), (NEXT, et(NEXT, 10, 21))])
def test_GDX_never_becomes_current_again(day, now, state):
    d = doc("GDX", {PS: read(PS, state, "10:20", 78.16, 78.44)}, now, day=day, through="10:20")
    c = feed(store([d], pass_at=now, day=day)[0], day, now)[("GDX", PS)]
    assert c["state"] == "previous_aplus" and c["history_kind"] == "previous_aplus" and c["native_state"] == state
    assert c["signal_ok"]["ok"] is False and B.recompute(c, now)["signal_ok"]["ok"] is False


def test_GDX_after_the_close_reads_window_ended_never_a_stop_or_an_exit():
    now = et(HALF, 13, 6)
    c = feed(store(live_shorts(now), pass_at=now)[0], HALF, now)[("GDX", PS)]
    assert c["invalidation"]["reason"] == "window_ended" and c["invalidation"]["detail"] == NLK.SESSION_CLOSED
    early = et(HALF, 12, 56)
    c = feed(store(live_shorts(early), pass_at=early)[0], HALF, early)[("GDX", PS)]
    assert c["invalidation"] is None                                      # NEGATIVE: the session is still open


# ── the feed: a refused bar, and the close itself ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("side,setup", [("short", PS), ("short", PA), ("long", PR), ("long", PDH)])
def test_a_refused_entry_bar_is_never_a_current_candidate(side, setup):
    now = et(HALF, 13, 6)
    d = doc("AAA", {setup: read(setup, "aplus", "13:05")}, now, through="13:05")
    assert GA.pushable(d["setups"][setup], {"5m": d["as_of_bar_t5"]}, now=now, variant=T.LUK) is True   # the hole
    c = feed(store([d], [d], pass_at=now)[0], HALF, now, side=side)[("AAA", setup)]
    assert c["state"] == "previous_aplus" and c["native_state"] == "aplus"
    assert c["invalidation"]["reason"] == "window_ended"
    assert c["invalidation"]["detail"] == LA.SUPPRESSED_OUTSIDE_RTH and c["signal_ok"]["ok"] is False


@pytest.mark.parametrize("now,state", [(et(HALF, 12, 59), "current_aplus"), (et(HALF, 13, 0), "previous_aplus"),
                                       (et(HALF, 13, 1), "previous_aplus")])
def test_no_candidate_is_current_once_the_session_closed(now, state):
    d = doc("AAA", {PDH: read(PDH, "aplus", "12:55")}, now, through="12:55")
    c = feed(store((), [d], pass_at=now)[0], HALF, now, side="long")[("AAA", PDH)]
    assert c["state"] == state
    assert c["signal_ok"]["ok"] is (state == "current_aplus")
    if state == "current_aplus":                                          # published before, served after the close
        assert B.recompute(c, et(HALF, 13, 1))["signal_ok"]["ok"] is False


def test_NEGATIVE_a_full_day_1315_break_is_still_current():
    now = et(FULL, 13, 16)
    d = doc("AAA", {PDH: read(PDH, "aplus", "13:15", day=FULL)}, now, day=FULL, through="13:15")
    c = feed(store((), [d], pass_at=now, day=FULL)[0], FULL, now, side="long")[("AAA", PDH)]
    assert c["state"] == "current_aplus" and c["signal_ok"]["ok"] is True and c["invalidation"] is None


def test_NEGATIVE_no_fresh_alert_on_the_archived_shorts():
    from chart_maps.luk import short_gate as SG
    now = et(HALF, 13, 36)
    st, colls = store(live_shorts(now))
    reads = {d["symbol"]: d["setups"] for d in live_shorts(now)}
    c = SG.run_pass(reads, now, et(HALF, 0, 0).date(), store=st)
    assert c["aplus"] == 0 and c["shadow"] == 0 and not colls[LS.SHORT_ALERTS_KEY].docs


# ── 3. the counts of each side ─────────────────────────────────────────────────────────────────────────────────────
def _both(now):
    longs = [doc(s, {PR: read(PR, "triggered", "09:45"), ORH: read(ORH, "none"), PDH: read(PDH, "forming")}, now)
             for s in ("LA", "LB", "LC")]
    return store(live_shorts(now), longs, pass_at=now, block=BLOCK)[0]


def test_the_shorts_counts_are_the_short_setups_own():
    now = et(HALF, 12, 56)
    st = _both(now)
    lng, sht = board(PR, now, st), board(SHORT, now, st)
    assert (lng["counts"]["triggered"], lng["counts"]["forming"], lng["counts"]["none"]) == (3, 3, 3)
    assert (lng["counts"]["screened"], lng["counts"]["shortlist"]) == (1130, 40)
    c = sht["counts"]
    assert {k: c[k] for k in T.COUNT_STATES} == {"aplus": 0, "triggered": 1, "forming": 0, "listed": 3, "stopped": 0,
                                                 "none": 4}
    assert c != lng["counts"]
    assert (c["read"], c["candidates"]) == (25, 68)
    assert sht["counts_text"].startswith("0 A+ short · 1 broke down earlier · 0 forming · 3 listed · 0 stopped")


def test_a_count_the_short_side_has_no_number_for_is_null_with_a_word():
    now = et(HALF, 12, 56)
    st = _both(now)
    out = board(SHORT, now, st)
    s = out["counts_scope"]
    assert s["side"] == "short" and s["setups"] == list(LC.LUK_SHORT_SETUPS)
    assert out["counts"]["screened"] is None and s["null_words"]["screened"].startswith("shared")
    assert out["counts"]["shortlist"] is None and s["null_words"]["shortlist"].startswith("unknown")
    nulls = {k for k, v in out["counts"].items() if v is None}
    assert nulls == set(s["null_words"])                                  # every null has its word, no word is idle
    ls = board(PR, now, st)["counts_scope"]
    assert ls == {"side": "long", "setups": list(T.SETUP_SUBS), "null_words": {}}


def test_a_short_side_that_was_not_read_is_unknown_never_zero():
    now = et(HALF, 12, 56)
    for block in (None, dict(BLOCK, skipped="error")):
        out = board(SHORT, now, store((), pass_at=now, block=block)[0])
        assert all(v is None for v in out["counts"].values())
        assert set(out["counts_scope"]["null_words"]) == set(out["counts"])
    st, _ = store(live_shorts(now), pass_at=now, block=BLOCK)

    def boom(_session):
        raise RuntimeError("x")
    st.short_reads = boom
    out = board(SHORT, now, st)
    assert out["fault"] is False and out["counts"]["triggered"] is None
    out = board(SHORT, now, store((), pass_at=now, block=BLOCK)[0])
    assert out["counts"]["triggered"] == 0                                # NEGATIVE: the step ran and carded nothing


def test_the_fault_payload_carries_the_new_keys_as_none():
    f = T.fault_payload(SHORT)
    assert set(f) == set(T.PAYLOAD_KEYS) and f["counts_scope"] is None and f["watch"] is None


# ── the read-only MCP ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_mcp_passes_the_scope_and_the_watch_words_through():
    from mcp_rs import tools as MT
    now = et(HALF, 13, 36)
    st = _both(now)
    for sub in (SHORT, PR):
        p = board(sub, now, st)
        snap = MT._snapshot_cards("luk", sub, "", {"payload": p, "log": MT.D.ReadLog(), "raised": None}, now)
        assert snap["coverage"]["counts"] == p["counts"] and snap["coverage"]["counts_scope"] == p["counts_scope"]
        assert snap["coverage"]["watch"] == p["watch"]
        assert [c["watch"] for c in snap["rows"]] == [t["watch"] for t in p["tiles"]]
        assert (MT.COUNTS_SCOPE_NOTE in snap["notes"]) is (sub == SHORT)
    assert {c["symbol"]: c["watch"]["history_text"] for c in MT._snapshot_cards(
        "luk", SHORT, "", {"payload": board(SHORT, now, st), "log": MT.D.ReadLog(), "raised": None}, now)["rows"]} == {
        "Z": HISTORY, "CBUS": HISTORY, "ZG": HISTORY, "GDX": None}


class _Nulls(dict):
    """entry_context's null-reasons sink, for a direct call."""


@pytest.mark.parametrize("sub,strategy,setup", [(SHORT, "luk_short", PS), (SHORT, "luk_short", PA),
                                                (PR, "luk_long", PR), (PDH, "luk_long", PDH)])
@pytest.mark.parametrize("state", ["aplus", "triggered", "listed"])
@pytest.mark.parametrize("day,late", [(HALF, True), (FULL, False)])
def test_get_entry_context_gives_the_same_answer_as_list_setups(sub, strategy, setup, state, day, late):
    now = et(day, 13, 6)
    d = doc("AAA", {setup: read(setup, state, "13:05", day=day)}, now, day=day, through="13:05")
    short = setup in LC.LUK_SHORT_SETUPS
    card = cards(board(sub, now, store([d] if short else [], [] if short else [d], pass_at=now, day=day,
                                       block=BLOCK)[0]))["AAA"]
    nulls = _Nulls()
    row = MEC._setup_rows(strategy, d, [setup], nulls)[0]
    assert (row["state"], row["history_only"], row["history_text"]) == (
        card["state"], card["watch"]["history_only"], card["watch"]["history_text"])
    assert row["history_only"] is late and row["history_text"] == (HISTORY if late else None)
    assert row["state"] == ("triggered" if late and state == "aplus" else state) and row["native_state"] == state
    assert ("setups[].history_text" in nulls) is not late                 # a null says why


def test_the_entry_context_reply_serves_the_history_row_and_keeps_the_scanners_word(monkeypatch):
    import sys
    import types

    import mcp_rs
    from tests.test_mcp_ctx_context_2026_12_24 import World
    fake = types.SimpleNamespace(read=lambda *_a: {"status": "ok", "data": {"events": [], "page": {
        "has_more": False, "next_cursor": None}}})
    monkeypatch.setitem(sys.modules, "mcp_rs.events", fake)
    monkeypatch.setattr(mcp_rs, "events", fake, raising=False)
    w, now = World(monkeypatch), et(HALF, 13, 6)
    w.put(LS.SHORT_READS, doc("AAA", {PS: read(PS, "aplus", "13:05")}, now, through="13:05"))
    out = MEC.read(w.rdb, now, {"symbol": "AAA", "strategy": "luk_short", "setup": PS})
    row = out["data"]["setups"]["rows"][0]
    assert (row["state"], row["native_state"], row["history_text"]) == ("triggered", "aplus", HISTORY)
    assert out["data"]["stop_touch"]["by_setup"][PS]["scanner_state"] == "aplus"
    w.clean()


def test_NEGATIVE_a_gajjala_row_keeps_its_stored_state_and_shape():
    from chart_maps.gajjala import constants as GC
    g = GC.SETUPS[0]
    d = doc("AAA", {g: read(g, "aplus", "13:05")}, et(HALF, 13, 6))
    row = MEC._setup_rows("gajjala", d, [g], _Nulls())[0]
    assert row["state"] == "aplus" and not {"native_state", "history_only", "history_text"} & set(row)


def test_NEGATIVE_the_words_are_plain():
    words = [v for k, v in vars(T).items() if k.startswith("WATCH_") and isinstance(v, str)]
    words += list(SCD.COUNTS_NULL_WORDS.values())
    assert len(words) > 6
    for w in words:
        assert "b" + "ounc" not in w.lower() and "edge" not in w.lower() and "{ema}" not in w
