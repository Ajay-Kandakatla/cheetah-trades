"""Common Watch, the Luk adapter (contract 3.2, spec 1.13, traps 1-11, 14, 17, 29; 2026-12-26). All rows are invented.

Ajay via Dot: "Never promote prior-session triggered/stopped cards ... into confirmed A+". A long may read "A+ (shadow)"
inside his own window on a fresh five-minute read; a short never does; nothing stays open past the regular close."""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import variant as GV
from chart_maps.luk import detectors as LDT
from chart_maps.luk import store as LS
from chart_maps.luk.variant import LUK
from common_watch import build as B
from common_watch import schema as SC
from common_watch.adapters import _day as D
from common_watch.adapters import luk as A
from tests.test_common_watch_gajjala import DEALS, ET, ISO, THU, Coll, pass_doc as _pass_doc, strings, utc_naive

PASS_AT = datetime(2026, 12, 28, 10, 1, 7, tzinfo=ET)
NOW = datetime(2026, 12, 28, 10, 2, 0, tzinfo=ET)
OLD = PASS_AT - timedelta(minutes=5)


def pass_doc(pid, at=PASS_AT, day=ISO, **kw):
    return _pass_doc(pid, at, day, **{"n_read": 40, "shortlist": {"n": 40, "capped_n": 330}, **kw})


def setup_read(state="aplus", setup="opening_range_high", **kw) -> dict:
    out = {"setup": setup, "state": state, "reason": "", "frame": "5m", "trigger": 31.4, "stop": 30.9, "stop_src": "lod",
           "risk_pct": 1.59, "r_usd": 0.5, "entry_bar_t": None if state == "forming" else f"{ISO} 10:00", "lod": 30.9,
           "as_of_bar_t": f"{ISO} 10:00", "facts": {}, "listed_why": None,
           "criteria": [{"key": "in_window", "label": "inside his window", "ok": True, "value": "closed 10:00 ET", "need": ""}]}
    if setup in ("pullback_short", "parabolic_short"):
        out.update(trigger=19.5, stop=19.9)
    out.update(kw)
    return out


def read_doc(sym="DDDD", setups=None, at=PASS_AT, day=ISO, **kw) -> dict:
    out = {"_id": f"{day}|{sym}", "date": day, "symbol": sym, "updated_at": utc_naive(at), "at": utc_naive(at),
           "as_of_bar_t1": f"{day} 10:00", "as_of_bar_t5": f"{day} 10:00", "facts": {}, "screens_rank": {},
           "setups": {r["setup"]: r for r in (setups or [setup_read()])},
           "tile": {"bars5": [{"t": f"{day} 10:00", "o": 31, "h": 31.6, "l": 31, "c": 31.5, "v": 1}], "curves5": [],
                    "vol_avg5": None}}
    out.update(kw)
    return out


def readers(docs=None, short_docs=(), latest=None, cron=None, deals=DEALS, **fail) -> SimpleNamespace:
    ps = [p for p in (latest or pass_doc(GS.LATEST_ID), cron or pass_doc(GS.LATEST_CRON_ID)) if p != "none"]
    st = LS.LukStore(colls={GS.PASSES: Coll(ps, fail.get("passes", False)),
                            GS.READS: Coll([read_doc()] if docs is None else docs, fail.get("reads", False)),
                            LS.SHORT_READS_KEY: Coll(short_docs, fail.get("shorts", False))})
    return SimpleNamespace(store=lambda: st, deals=lambda: copy.deepcopy(deals))


def judged(rd=None, now=NOW, read_at=None):
    return A.judge(A.read(read_at or now, rd or readers()), now)


def only(j) -> dict:
    assert len(j["rows"]) == 1, j["rows"]
    return j["rows"][0]


def cleared(sym="DDDD", day="2026-12-28T08:00:00-05:00"):
    return {"schema": "sst-deals-1", "records": [{"symbol": sym, "status": "no_deal_found", "known_from": day}]}


# ── the long A+ ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_fresh_long_a_plus_is_confirmed_in_shadow_words():
    j = judged()
    r = only(j)
    assert (j["status"], j["trade_date"], j["read_at"]) == ("live", ISO, "2026-12-28T10:01:07-05:00")
    assert j["coverage"]["text"] == "40 of 370 shortlisted names read by the 10:01 pass"
    assert (r["state"], r["state_label"], r["fold"]) == ("confirmed", "A+ (shadow)", None)
    until = datetime(2026, 12, 28, 10, 0, tzinfo=ET) + timedelta(seconds=GA.max_entry_age_sec(LUK))
    assert r["fresh_until"] == until.isoformat()
    assert (r["hold"], r["plan_note"]) == ("overnight_documented", "Overnight: his plan holds, not authorised for paper")
    assert r["zone"] == {"lo": 31.4, "hi": 31.827, "rule": "trigger to 3% over the low of day"}
    assert (r["chart"]["kind"], r["chart"]["frame"], r["chart"]["frame_label"]) == ("luk_tile", "5m", "5-min")


def test_a_plus_without_a_deal_review_never_takes_the_slot():
    src = B._source("luk", judged(), NOW)
    assert src["top"]["symbol"] is None and src["top"]["reason"] == "1 needs a deal check"
    assert src["cards"][0]["why_not"] == ["Needs a deal check"] and src["cards"][0]["missing"] == ["deal check"]


def test_a_review_dated_today_opens_the_slot_and_an_older_one_does_not():
    ok = B._source("luk", judged(readers(deals=cleared())), NOW)
    old = B._source("luk", judged(readers(deals=cleared(day="2026-12-24T08:00:00-05:00"))), NOW)
    assert ok["top"]["symbol"] == "DDDD" and ok["cards"][0]["deal"]["checked_on"] == ISO
    assert old["top"]["symbol"] is None and old["top"]["reason_code"] == "needs_deal_check"


@pytest.mark.parametrize("status", ["mixed", "confirmed_cash", "suspect"])
def test_a_pending_target_goes_to_the_deal_fold(status):
    deals = {"schema": "sst-deals-1", "records": [{"symbol": "DDDD", "status": status, "role": "target", "type": "mixed",
                                                  "first_public_at": "2026-12-01T12:00:00Z"}]}
    r = only(judged(readers(deals=deals)))
    assert (r["state"], r["fold"], r["deal"]["status"]) == ("watching", "deal", "pending_target")


def test_the_window_of_the_bar_and_his_own_entry_window():
    raw = A.read(NOW, readers())
    end = datetime(2026, 12, 28, 10, 0, tzinfo=ET) + timedelta(seconds=GA.max_entry_age_sec(LUK))
    assert [only(A.judge(raw, end + timedelta(seconds=s)))["state"] for s in (0, 1)] == ["confirmed", "missed"]
    t = datetime(2026, 12, 28, 10, 30, 30, tzinfo=ET)                  # the bar is fresh, his 60 minutes are over
    d = read_doc(setups=[setup_read(entry_bar_t=f"{ISO} 10:30")], at=t, as_of_bar_t5=f"{ISO} 10:30")
    r = only(judged(readers(docs=[d], latest=pass_doc(GS.LATEST_ID, t), cron=pass_doc(GS.LATEST_CRON_ID, t)),
                    now=t + timedelta(seconds=30)))
    assert (r["state"], r["fold"]) == ("missed", "stale") and "10:30" in r["why_not"][0]


CASES = {
    "older read": dict(docs=[read_doc(at=OLD)]),
    "unfinished pass": dict(docs=[read_doc(at=PASS_AT + timedelta(minutes=1))]),
    "on demand": dict(docs=[read_doc(on_demand=True)]),
    "board re-read only": dict(docs=[read_doc(refresh_only=True)]),
    "not the latest bar": dict(docs=[read_doc(as_of_bar_t5=f"{ISO} 10:05")]),
    "1-minute bar already behind": dict(docs=[read_doc(setups=[setup_read(frame="1m", entry_bar_t=f"{ISO} 09:59")])]),
    "bar of the last session": dict(docs=[read_doc(setups=[setup_read(entry_bar_t=f"{THU} 10:00")],
                                                   as_of_bar_t5=f"{THU} 10:00")]),
    "bar before the open": dict(docs=[read_doc(setups=[setup_read(entry_bar_t=f"{ISO} 09:20")], as_of_bar_t5=f"{ISO} 09:20")]),
    "no bar": dict(docs=[read_doc(setups=[setup_read(entry_bar_t=None)])]),
    "stop over the trigger": dict(docs=[read_doc(setups=[setup_read(stop=32.0)])]),
    "stop missing": dict(docs=[read_doc(setups=[setup_read(stop=None)])]),
    "pass failed": dict(cron=pass_doc(GS.LATEST_CRON_ID, status="failed")),
    "pass error": dict(cron=pass_doc(GS.LATEST_CRON_ID, errors=["alerts"])),
    "this name failed": dict(cron=pass_doc(GS.LATEST_CRON_ID, errors=["read:DDDD"])),
    "no pass": dict(latest="none", cron="none"),
    "dead pass": dict(cron=pass_doc(GS.LATEST_CRON_ID, PASS_AT - timedelta(seconds=901)),
                      latest=pass_doc(GS.LATEST_ID, PASS_AT - timedelta(seconds=901))),
    **{f"state {s}": dict(docs=[read_doc(setups=[setup_read(s)])])
       for s in ("triggered", "stopped", "listed", "forming", "none", "odd", None)},
}


@pytest.mark.parametrize("name", CASES)
def test_one_failed_test_loses_the_word_and_the_slot(name):
    j = judged(readers(**{"deals": cleared(), **CASES[name]}))
    assert not [r for r in j["rows"] if r["state"] == "confirmed"] and not [s for s in strings(j["rows"]) if "A+" in s]
    assert B._source("luk", j, NOW)["top"]["symbol"] is None


@pytest.mark.parametrize("name,why", [
    ("older read", "the last pass did not re-read it"), ("unfinished pass", D.UNFINISHED_TEXT),
    ("board re-read only", "re-read for the board only, its entry was not judged"),
    ("bar of the last session", "its entry bar is not from this session"),
    ("this name failed", "the last pass could not read it"), ("stop missing", D.NO_PLAN_TEXT)])
def test_the_reason_served_is_the_one_that_failed(name, why):
    assert only(judged(readers(**{"deals": cleared(), **CASES[name]})))["why_not"][0] == why


def adr_unknown(state="aplus", setup="opening_range_high", **kw) -> dict:
    """The stop check as his detector writes it when the 20-day ADR is not known: passed, and said only in the words."""
    r = setup_read(state, setup, **kw)
    r["criteria"].append({"key": "stop_width", "label": "stop within 5% and half the 20-day ADR", "ok": True,
                          "value": f"1.6% risk · {LDT.ADR_UNKNOWN_WHY}", "need": ""})
    return r


def test_NEGATIVE_an_a_plus_whose_adr_was_unknown_is_not_confirmed_and_never_takes_the_slot():
    """162 of the 287 opening-range reads stored for 12-24 carry it (2026-12-26 review)."""
    j = judged(readers(docs=[read_doc(setups=[adr_unknown()])], deals=cleared()))
    r = only(j)
    assert (r["state"], r["state_label"], r["fold"]) == ("observed", A.UNKNOWN_LABEL, None)
    assert r["unknown"] == r["why_not"] == [LDT.ADR_UNKNOWN_WHY]
    assert [e["ok"] for e in r["evidence"] if e["key"] == "stop_width"] == [None] and (r["met"], r["checks"]) == (1, 1)
    src = B._source("luk", j, NOW)
    assert src["top"]["symbol"] is None and src["top"]["reason"] == "no A+ now" and src["list_total"] == 1
    assert not [s for s in strings(src["cards"]) if "A+" in s]
    c = A.chart("DDDD", "opening_range_high", NOW, readers(docs=[read_doc(setups=[adr_unknown()])], deals=cleared()))
    assert c["state"] == "ok" and not [s for s in strings(c) if "A+" in s]


def test_the_unknown_adr_control_the_same_read_with_the_cap_judged_is_confirmed():
    ok = adr_unknown()
    ok["criteria"][-1]["value"] = "1.6% risk"
    r = only(judged(readers(docs=[read_doc(setups=[ok])], deals=cleared())))
    assert (r["state"], r["unknown"], r["met"], r["checks"]) == ("confirmed", [], 2, 2)


def test_NEGATIVE_an_unknown_adr_does_not_keep_a_dead_a_plus_in_the_list():
    raw = A.read(NOW, readers(docs=[read_doc(setups=[adr_unknown()])]))
    before = copy.deepcopy(raw)
    r = only(A.judge(raw, NOW + timedelta(minutes=9)))
    assert (r["state"], r["fold"]) == ("missed", "stale") and raw == before          # the held read is never edited


def test_the_words_are_the_detectors_own():
    plan = LDT.stop_plan(31.4, 30.9, None, None)
    assert plan["too_wide"] is False and A._unjudged({"value": f"1.6% risk · {plan['why']}"})
    assert not A._unjudged({"value": None}) and not A._unjudged({})


def test_another_names_fault_does_not_fail_this_one():
    rd = readers(cron=pass_doc(GS.LATEST_CRON_ID, errors=["read:ZZZZ", "short:YYYY"]))
    assert only(judged(rd))["state"] == "confirmed"


# ── the other states ───────────────────────────────────────────────────────────────────────────────────────────────
def test_forming_is_armed_only_on_a_fresh_newest_read_inside_his_window():
    raw = A.read(NOW, readers(docs=[read_doc(setups=[setup_read("forming")]),
                                    read_doc("OLDD", [setup_read("forming")], at=OLD),
                                    read_doc("BOTH", [setup_read("forming", stop=31.4)])]))
    by = {r["symbol"]: r for r in A.judge(raw, NOW)["rows"]}
    assert (by["DDDD"]["state"], by["DDDD"]["fold"]) == ("armed", None)
    assert by["DDDD"]["missing"] == ["a 5-min bar over 31.40", "deal check"]
    assert by["DDDD"]["fresh_until"] == (PASS_AT + timedelta(seconds=GV.stale_after_sec(LUK))).isoformat()
    assert (by["OLDD"]["state"], by["OLDD"]["fold"], by["OLDD"]["why_not"]) == ("watching", "stale", ["read is stale"])
    assert (by["BOTH"]["fold"], by["BOTH"]["why_not"]) == ("failed", [D.NO_PLAN_TEXT])
    ended = {r["symbol"]: r for r in A.judge({**raw, "cron": {**raw["cron"], "at": raw["cron"]["at"] + timedelta(minutes=30)},
                                             "latest": {**raw["latest"], "at": raw["latest"]["at"] + timedelta(minutes=30)}},
                                            NOW + timedelta(minutes=30))["rows"]}
    assert (ended["DDDD"]["state"], ended["DDDD"]["fold"]) == ("missed", "stale") and "10:30" in ended["DDDD"]["why_not"][0]


def test_listed_names_say_his_reason_and_never_arm():
    docs = [read_doc("CHAS", [setup_read("listed", listed_why=LDT.chase_why())]),
            read_doc("LATE", [setup_read("listed", listed_why=LDT.window_why())])]
    by = {r["symbol"]: r for r in judged(readers(docs=docs))["rows"]}
    assert (by["CHAS"]["state"], by["CHAS"]["fold"]) == ("missed", "extended")
    assert (by["LATE"]["state"], by["LATE"]["fold"], by["LATE"]["why_not"]) == ("invalidated", "failed", [LDT.window_why()])


def test_a_short_a_plus_is_observed_and_never_confirmed():
    sh = read_doc("SHRT", [setup_read(setup="pullback_short")], side="short")
    j = judged(readers(docs=[], short_docs=[sh], deals=cleared("SHRT")))
    r = only(j)
    assert (r["side"], r["state"], r["fold"], r["zone"]) == ("short", "observed", None, None) and r["stop"] > r["trigger"]
    src = B._source("luk", j, NOW)
    assert src["top"]["symbol"] is None and src["list_total"] == 1 and not [s for s in strings(src["cards"]) if "A+" in s]


@pytest.mark.parametrize("side,trig,stop", [("short", 19.5, 19.1), ("long", 31.4, 31.9)])
def test_the_stop_must_sit_on_the_losing_side_of_that_side(side, trig, stop):
    setup = "pullback_short" if side == "short" else "opening_range_high"
    d = read_doc(setups=[setup_read("forming", setup, trigger=trig, stop=stop)])
    r = only(judged(readers(docs=[], short_docs=[d]) if side == "short" else readers(docs=[d])))
    assert (r["state"], r["fold"]) == ("invalidated", "failed")


def test_long_rows_come_before_short_rows_inside_one_state():
    j = judged(readers(docs=[read_doc("ZZZZ", [setup_read("forming")])],
                       short_docs=[read_doc("AAAA", [setup_read("forming", "pullback_short")])]))
    assert [(r["symbol"], r["side"], r["state"]) for r in j["rows"]] == [("ZZZZ", "long", "armed"), ("AAAA", "short", "armed")]


# ── the session is over ────────────────────────────────────────────────────────────────────────────────────────────
def thursday(at=datetime(2026, 12, 24, 13, 1, 10, tzinfo=ET)):
    def d(sym, state, **kw):
        s = setup_read(state, entry_bar_t=None if state == "forming" else f"{THU} 10:00", **kw)
        return read_doc(sym, [s], at=at, day=THU)
    return readers(docs=[d("APLU", "aplus"), d("TRIG", "triggered"), d("STOP", "stopped"), d("FORM", "forming"),
                         d("LIST", "listed", listed_why=LDT.chase_why())],
                   short_docs=[d("SHRT", "aplus", setup="pullback_short")],
                   latest=pass_doc(GS.LATEST_ID, at, THU), cron=pass_doc(GS.LATEST_CRON_ID, at, THU))


@pytest.mark.parametrize("now", [datetime(2026, 12, 24, 13, 1, 30, tzinfo=ET), datetime(2026, 12, 25, 10, 2, tzinfo=ET),
                                 datetime(2026, 12, 26, 13, 0, tzinfo=ET), datetime(2026, 12, 28, 2, 0, tzinfo=ET)])
def test_after_the_half_day_close_everything_is_history(now):
    j = judged(thursday(), now=now)
    assert (j["status"], j["trade_date"], j["rows"]) == ("last_session", THU, [])
    words = {h["symbol"]: h["state_label"] for h in j["history"]["rows"]}
    assert words["APLU"] == words["TRIG"] == words["SHRT"] == "triggered, session ended"
    assert words["STOP"] == "stopped" and words["FORM"] == "session ended, never triggered"
    assert words["LIST"].startswith("listed, session ended: ")
    assert not [s for s in strings(j) if "A+" in s]
    assert B._source("luk", j, now)["top"]["reason_code"] == "session_closed"


@pytest.mark.parametrize("day,hm,live", [(24, (12, 59), True), (24, (13, 0), False), (28, (15, 59), True), (28, (16, 0), False),
                                         (28, (3, 59), False), (26, (11, 0), False)])
def test_his_day_ends_at_the_regular_close(day, hm, live):
    now = datetime(2026, 12, day, hm[0], hm[1], tzinfo=ET)
    assert A.session_live(now, date(2026, 12, day).isoformat()) is live


def test_a_raw_filled_in_the_morning_serves_nothing_live_after_the_close():
    raw = A.read(NOW, readers(deals=cleared()))
    assert only(A.judge(raw, NOW))["state"] == "confirmed"
    j = A.judge(raw, datetime(2026, 12, 28, 16, 1, tzinfo=ET))
    assert j["rows"] == [] and j["status"] == "last_session" and j["history"]["total"] == 1


# ── faults and the chart ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("fail", ["passes", "reads", "shorts"])
def test_a_store_fault_is_an_error_never_an_empty_list(fail):
    with pytest.raises(SC.SourceUnreadable):
        A.read(NOW, readers(**{fail: True}))


def test_a_missing_short_handle_is_an_error():
    st = LS.LukStore(colls={GS.PASSES: Coll([]), GS.READS: Coll([]), LS.SHORT_READS_KEY: None})
    with pytest.raises(SC.SourceUnreadable):
        A.read(NOW, SimpleNamespace(store=lambda: st, deals=lambda: DEALS))


def test_the_chart_says_a_plus_only_while_the_row_does():
    live = A.chart("DDDD", "opening_range_high", NOW, readers())
    assert live["state"] == "ok" and [m["label"] for m in live["payload"]["markers"]] == ["A+"]
    assert live["payload"]["chart"], "his own chart block travels with the tile"
    for now in (NOW + timedelta(minutes=9), datetime(2026, 12, 28, 18, 0, tzinfo=ET)):
        dead = A.chart("DDDD", "opening_range_high", now, readers())
        assert dead["state"] == "ok" and not [s for s in strings(dead) if "A+" in s or "BUY" in s]


def test_the_chart_of_an_ended_short_prints_a_level_not_an_entry():
    sh = read_doc("SHRT", [setup_read("triggered", "parabolic_short")], side="short")
    c = A.chart("SHRT", "parabolic_short", NOW, readers(docs=[], short_docs=[sh]))
    assert (c["state"], c["frame"], c["frame_label"]) == ("ok", "1m", "1-min")
    assert [ln["label"] for ln in c["payload"]["lines"]] == ["TRIGGER 19.50", "STOP 19.90"]


def test_chart_faults_stay_on_the_card():
    assert A.chart("not a ticker", None, NOW, readers())["state"] == "bad_symbol"
    assert A.chart("DDDD", "nope", NOW, readers())["state"] == "empty"
    assert A.chart("ZZZZ", "opening_range_high", NOW, readers())["state"] == "empty"
    bad = A.chart("DDDD", "opening_range_high", NOW, readers(reads=True))
    assert (bad["state"], bad["reason"], bad["payload"]) == ("error", "SourceUnreadable", None)
