"""Common Watch, the Gajjala adapter (contract 3.1, traps 1-10, 17, 29; 2026-12-26).

Ajay via Dot: "Never promote prior-session triggered/stopped cards, 9/21 proximity, missing/unknown data ... into confirmed
A+." One good read is built once; every negative changes ONE thing in it and must lose the word. All rows are invented."""
from __future__ import annotations

import copy
import sys
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as GV
from common_watch import build as B
from common_watch import exits as X
from common_watch import schema as SC
from common_watch.adapters import _day as D
from common_watch.adapters import gajjala as A

ET = GT.ET
MON = date(2026, 12, 28)
ISO = MON.isoformat()
NOW = datetime(2026, 12, 28, 11, 2, 10, tzinfo=ET)
PASS_AT = datetime(2026, 12, 28, 11, 1, 3, tzinfo=ET)
DEALS = {"schema": "sst-deals-1", "records": []}


def utc_naive(t: datetime) -> datetime:
    """How the live Mongo client hands a stamp back."""
    return t.astimezone(timezone.utc).replace(tzinfo=None)


class Coll:
    """find / find_one by equality on top-level keys. No write method exists, so a write is an AttributeError."""

    def __init__(self, docs=(), fail=False):
        self.docs, self.fail = [dict(d) for d in docs], fail

    def _hits(self, q):
        if self.fail:
            raise RuntimeError("down")
        return [copy.deepcopy(d) for d in self.docs if all(d.get(k) == v for k, v in q.items())]

    def find(self, q, proj=None):
        return self._hits(q)

    def find_one(self, q, proj=None):
        return next(iter(self._hits(q)), None)


def setup_read(state="aplus", setup="kiss_fly", **kw) -> dict:
    out = {"setup": setup, "state": state, "frame": "5m", "ready": state == "forming", "broke": state != "forming",
           "trigger": 4.2, "stop": 4.02, "risk_pct": 4.29,
           "entry_bar_t": None if state == "forming" else f"{ISO} 11:00", "bars_since_entry": 0, "base": {"bars": 3},
           "criteria": [{"key": "k5_kiss", "label": "K5 kiss", "ok": True, "value": "touched the 9 EMA", "need": ""},
                        {"key": "note", "label": "note", "ok": None, "value": "x", "need": ""}],
           "missed": [], "unjudged": [], "reason": "", "grade": None, "variant": None, "cycles": None,
           "as_of_bar_t": f"{ISO} 11:00", "break_on": "body_close"}
    out.update(kw)
    return out


def read_doc(sym="AAAA", setups=None, at=PASS_AT, day=ISO, last=4.25, **kw) -> dict:
    out = {"_id": f"{day}|{sym}", "date": day, "symbol": sym, "updated_at": utc_naive(at), "at": utc_naive(at),
           "as_of_bar_t5": f"{day} 11:00", "as_of_bar_t15": f"{day} 11:00",
           "setups": {r["setup"]: r for r in (setups or [setup_read()])},
           "tile": {"bars5": [{"t": f"{day} 11:00", "o": 4.1, "h": 4.3, "l": 4.1, "c": last, "v": 1}], "curves5": [],
                    "vol_avg5": None}}
    out.update(kw)
    return out


def pass_doc(pid, at=PASS_AT, day=ISO, **kw) -> dict:
    return {"_id": pid, "date": day, "at": utc_naive(at), "status": "ok", "errors": [], "n_read": 1, "on_demand": False, **kw}


def readers(docs=None, latest=None, cron=None, deals=DEALS, **fail) -> SimpleNamespace:
    ps = [p for p in (latest or pass_doc(GS.LATEST_ID), cron or pass_doc(GS.LATEST_CRON_ID)) if p != "none"]
    st = GS.GajjalaStore(colls={GS.PASSES: Coll(ps, fail.get("passes", False)),
                                GS.READS: Coll([read_doc()] if docs is None else docs, fail.get("reads", False))})
    return SimpleNamespace(store=lambda: st, deals=lambda: copy.deepcopy(deals), frames=lambda s, n: {})


def judged(rd=None, now=NOW, read_at=None):
    return A.judge(A.read(read_at or now, rd or readers()), now)


def only(j) -> dict:
    assert len(j["rows"]) == 1, j["rows"]
    return j["rows"][0]


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)


# ── the one good row ───────────────────────────────────────────────────────────────────────────────────────────────
def test_a_fresh_a_plus_is_confirmed_and_takes_the_slot():
    j = judged()
    r = only(j)
    assert (j["status"], j["status_text"], j["trade_date"]) == ("live", "live: pass 11:01 ET", ISO)
    assert j["read_at"] == "2026-12-28T11:01:03-05:00"                 # naive UTC from Mongo, no five-hour shift
    assert (r["state"], r["state_label"], r["fold"], r["native_state"]) == ("confirmed", "A+", None, "aplus")
    assert r["setup_key"] == f"{ISO}|AAAA|gajjala|long|kiss_fly" and r["hold"] == "same_day"
    assert r["fresh_until"] == "2026-12-28T11:05:30-05:00"             # bar close 11:00 ET + his own 330 s
    assert r["as_of"] == "2026-12-28T11:00:00-05:00"
    assert r["zone"] == {"lo": 4.2, "hi": 4.38, "rule": "trigger to +1R"}
    assert (r["met"], r["checks"]) == (1, 1) and r["evidence"][1]["ok"] is None
    assert "21 EMA" in r["exit_text"] and r["chart"]["url"].endswith("/chart/gajjala/AAAA?setup=kiss_fly")
    assert r["deal"]["status"] == "not_checked" and r["why_not"] == []  # a visible tag only for a same-day trade
    src = B._source("gajjala", j, NOW)
    assert src["top"]["symbol"] == "AAAA" and src["cards"][0]["is_top"] is True


def test_the_last_second_is_still_fresh_and_the_next_is_not():
    raw = A.read(NOW, readers())                                       # one read, two clocks
    end = datetime(2026, 12, 28, 11, 0, tzinfo=ET) + timedelta(seconds=GA.max_entry_age_sec(GV.GG5))
    assert only(A.judge(raw, end))["state"] == "confirmed"
    r = only(A.judge(raw, end + timedelta(seconds=1)))
    assert (r["state"], r["fold"]) == ("missed", "stale")


# ── every way to lose the word ─────────────────────────────────────────────────────────────────────────────────────
YESTERDAY = "2026-12-24"
OLD = PASS_AT - timedelta(minutes=5)
CASES = {
    "read by an older pass": dict(docs=[read_doc(at=OLD)]),
    "its pass has not finished": dict(docs=[read_doc(at=PASS_AT + timedelta(minutes=1))]),
    "no stamp": dict(docs=[read_doc(updated_at=None)]),
    "on demand flag": dict(docs=[read_doc(on_demand=True)]),
    "a scan by hand is the newest pass": dict(
        docs=[read_doc(at=PASS_AT + timedelta(seconds=30))],
        latest=pass_doc(GS.LATEST_ID, at=PASS_AT + timedelta(seconds=30), on_demand=True)),
    "entry bar is not the latest closed bar": dict(docs=[read_doc(as_of_bar_t5=f"{ISO} 11:05")]),
    "the latest bar is unknown": dict(docs=[read_doc(as_of_bar_t5=None)]),
    "entry bar of the last session": dict(docs=[read_doc(setups=[setup_read(entry_bar_t=f"{YESTERDAY} 11:00")],
                                                         as_of_bar_t5=f"{YESTERDAY} 11:00")]),
    "no entry bar": dict(docs=[read_doc(setups=[setup_read(entry_bar_t=None)])]),
    "stop missing": dict(docs=[read_doc(setups=[setup_read(stop=None)])]),
    "trigger missing": dict(docs=[read_doc(setups=[setup_read(trigger=None)])]),
    "stop over the trigger": dict(docs=[read_doc(setups=[setup_read(stop=4.5)])]),
    "stop on the trigger": dict(docs=[read_doc(setups=[setup_read(stop=4.2)])]),
    "a variant": dict(docs=[read_doc(setups=[setup_read(variant="long_flag")])]),
    "a B grade": dict(docs=[read_doc(setups=[setup_read(grade="B")])]),
    "last price unknown": dict(docs=[read_doc(tile={})]),
    "last price past the missed line": dict(docs=[read_doc(last=4.39)]),
    "the pass failed": dict(cron=pass_doc(GS.LATEST_CRON_ID, status="failed")),
    "the pass has no status": dict(cron=pass_doc(GS.LATEST_CRON_ID, status=None)),
    "the pass had an error": dict(cron=pass_doc(GS.LATEST_CRON_ID, errors=["alerts"])),
    "no pass on file": dict(latest="none", cron="none"),
    "the five-minute pass is of another day": dict(cron=pass_doc(GS.LATEST_CRON_ID, day=YESTERDAY)),
    **{f"state {s}": dict(docs=[read_doc(setups=[setup_read(state=s)])])
       for s in ("triggered", "stopped", "partial", "invalid", "forming", "held", "", None)},
}


@pytest.mark.parametrize("name", CASES)
def test_one_failed_test_loses_the_word_and_the_slot(name):
    j = judged(readers(**CASES[name]))
    assert not [r for r in j["rows"] if r["state"] == "confirmed"]
    assert not [s for s in strings(j) if "A+" in s]
    assert all(r["why_not"] for r in j["rows"]), "a refused row says why"
    src = B._source("gajjala", j, NOW)
    assert src["top"]["symbol"] is None and src["top"]["reason"]


@pytest.mark.parametrize("name,why", [
    ("read by an older pass", "the last pass did not re-read it"),
    ("no stamp", "the last pass did not re-read it"),
    ("its pass has not finished", D.UNFINISHED_TEXT),
    ("a scan by hand is the newest pass", "read by a scan started by hand, not by the five-minute pass"),
    ("entry bar of the last session", "its entry bar is not from this session"),
    ("no entry bar", "its entry bar is not from this session"),
    ("entry bar is not the latest closed bar", "broke 11:00 ET, the entry window has passed"),
    ("stop missing", D.NO_PLAN_TEXT), ("stop over the trigger", D.NO_PLAN_TEXT), ("a B grade", "a variant, not the full setup"),
    ("the pass failed", "stale: the 11:01 pass did not finish well (failed)"),
    ("the pass had an error", "stale: the 11:01 pass had errors (alerts)")])
def test_the_reason_served_is_the_one_that_failed(name, why):
    assert only(judged(readers(**CASES[name])))["why_not"] == [why]


def test_a_halt_list_fault_alone_does_not_fail_the_pass():
    assert only(judged(readers(cron=pass_doc(GS.LATEST_CRON_ID, errors=["halts"]))))["state"] == "confirmed"


def test_unknown_last_price_is_served_as_unknown():
    r = only(judged(readers(**CASES["last price unknown"])))
    assert r["unknown"] == ["last price unknown"] and r["state"] == "missed"


def test_past_the_missed_line_is_the_extended_fold():
    r = only(judged(readers(**CASES["last price past the missed line"])))
    assert (r["state"], r["fold"]) == ("missed", "extended")
    assert only(judged(readers(docs=[read_doc(last=4.38)])))["state"] == "confirmed"       # on the line is not past it


@pytest.mark.parametrize("bar,at", [("09:20", (9, 21)), ("09:35", (9, 36)), ("09:45", (9, 46))])
def test_premarket_and_first_minutes_bars_are_refused_by_his_own_window(bar, at):
    t = datetime(2026, 12, 28, at[0], at[1], 3, tzinfo=ET)
    d = read_doc(setups=[setup_read(entry_bar_t=f"{ISO} {bar}")], at=t, as_of_bar_t5=f"{ISO} {bar}")
    r = only(judged(readers(docs=[d], latest=pass_doc(GS.LATEST_ID, at=t), cron=pass_doc(GS.LATEST_CRON_ID, at=t)),
                    now=t + timedelta(seconds=20)))
    assert (r["state"], r["fold"]) == ("missed", "stale")
    assert r["why_not"] == ["broke before the regular open" if bar == "09:20" else "broke in the first 15 minutes"]


def test_dead_pass_blocks_a_plus_and_armed_one_second_after_its_limit():
    docs = [read_doc(), read_doc("BBBB", [setup_read("forming", "bull_flag")])]
    raw = A.read(NOW, readers(docs=docs))
    edge = PASS_AT + timedelta(seconds=GV.stale_after_sec(GV.GG5))
    before, after = A.judge(raw, edge), A.judge(raw, edge + timedelta(seconds=1))
    assert before["status"] == "live" and [r["state"] for r in before["rows"] if r["symbol"] == "BBBB"] == ["armed"]
    assert after["status"] == "stale" and "11:01" in after["status_text"]
    assert all(r["fold"] and r["state"] not in ("confirmed", "armed") for r in after["rows"])


def test_a_scan_by_hand_does_not_revive_a_dead_five_minute_pass():
    dead = PASS_AT - timedelta(seconds=GV.stale_after_sec(GV.GG5))
    rd = readers(latest=pass_doc(GS.LATEST_ID, on_demand=True), cron=pass_doc(GS.LATEST_CRON_ID, at=dead))
    j = judged(rd)
    assert j["status"] == "stale" and only(j)["state"] == "missed"


# ── potentials and ended reads ─────────────────────────────────────────────────────────────────────────────────────
def test_armed_is_armed_and_building_is_a_fold():
    docs = [read_doc("BBBB", [setup_read("forming", "bull_flag")]),
            read_doc("CCCC", [setup_read("forming", "horizontal_fade", ready=False, reason="base 2 of 6 bars")]),
            read_doc("DDDD", [setup_read("forming", "bull_flag", stop=4.2)]),
            read_doc("EEEE", [setup_read("forming", "bull_flag", base={"bars": 0})]),
            read_doc("FFFF", [setup_read("none")])]
    by = {r["symbol"]: r for r in judged(readers(docs=docs))["rows"]}
    assert (by["BBBB"]["state"], by["BBBB"]["fold"]) == ("armed", None)
    assert by["BBBB"]["missing"] == ["a 5-min close over 4.20"] and by["BBBB"]["fresh_until"] == "2026-12-28T11:16:03-05:00"
    assert (by["CCCC"]["state"], by["CCCC"]["fold"], by["CCCC"]["why_not"]) == ("watching", "forming", ["base 2 of 6 bars"])
    assert (by["DDDD"]["state"], by["DDDD"]["why_not"]) == ("watching", [D.NO_PLAN_TEXT])   # ready but no room to a stop
    assert set(by) == {"BBBB", "CCCC", "DDDD"}
    assert B._source("gajjala", judged(readers(docs=docs)), NOW)["top"]["reason_code"] == "no_aplus"


def test_a_potential_the_last_pass_did_not_read_is_stale():
    r = only(judged(readers(docs=[read_doc(setups=[setup_read("forming")], at=OLD)])))
    assert (r["state"], r["fold"], r["why_not"]) == ("watching", "stale", ["read is stale"])


@pytest.mark.parametrize("state,label,fold", [("triggered", "triggered earlier", "stale"), ("stopped", "stopped", "failed"),
                                              ("partial", "a rule failed", "failed"), ("invalid", "a rule failed", "failed")])
def test_ended_reads_sit_in_a_fold(state, label, fold):
    d = read_doc(setups=[setup_read(state, missed=["k5_kiss"], reason="the base broke")])
    r = only(judged(readers(docs=[d])))
    assert (r["state_label"], r["fold"]) == (label, fold)


def test_a_known_deal_folds_whatever_the_state():
    deals = {"schema": "sst-deals-1", "records": [{"symbol": "AAAA", "status": "confirmed_cash", "role": "target",
                                                  "type": "cash", "first_public_at": "2026-12-01T12:00:00Z"}]}
    r = only(judged(readers(deals=deals)))
    assert (r["state"], r["fold"], r["deal"]["status"]) == ("watching", "deal", "pending_target")
    assert r["state_label"] == "cash deal pending" and r["fresh_until"] is None


def test_an_unreadable_deal_file_blocks_the_slot_and_says_so():
    j = judged(readers(deals=None))
    assert only(j)["unknown"] == [D.DEALS_UNREAD_TEXT]
    assert B._source("gajjala", j, NOW)["top"]["symbol"] is None


# ── the session is over ────────────────────────────────────────────────────────────────────────────────────────────
THU = "2026-12-24"
THU_AT = datetime(2026, 12, 24, 20, 1, 1, tzinfo=ET)


def thursday(states=("aplus", "triggered", "stopped", "forming", "partial", "invalid")):
    docs = [read_doc(f"SY{chr(65 + i)}", [setup_read(s, entry_bar_t=None if s == "forming" else f"{THU} 14:35")],
                     at=THU_AT, day=THU) for i, s in enumerate(states)]
    return readers(docs=docs, latest=pass_doc(GS.LATEST_ID, THU_AT, THU, n_read=len(docs)),
                   cron=pass_doc(GS.LATEST_CRON_ID, THU_AT, THU, n_read=len(docs)))


@pytest.mark.parametrize("now", [datetime(2026, 12, 25, 11, 0, tzinfo=ET), datetime(2026, 12, 26, 13, 0, tzinfo=ET),
                                 datetime(2026, 12, 28, 2, 0, tzinfo=ET), datetime(2026, 12, 24, 17, 1, tzinfo=ET)])
def test_holiday_weekend_and_night_show_history_only(now):
    j = judged(thursday(), now=now)
    assert (j["status"], j["trade_date"], j["rows"], j["session_live"]) == ("last_session", THU, [], False)
    words = {h["symbol"]: h["state_label"] for h in j["history"]["rows"]}
    assert words == {"SYA": "triggered, session ended", "SYB": "triggered, session ended", "SYC": "stopped",
                     "SYD": "session ended, never triggered"}
    src = B._source("gajjala", j, now)
    assert src["cards"] == [] and src["top"]["reason_code"] == "session_closed"
    assert src["history"]["title"] == "History · Thursday 12-24"
    assert not [s for s in strings(src) if "A+" in s and s != "no A+ now"]
    assert j["coverage"]["text"] == "6 names read by the 20:01 pass"


def test_an_early_last_read_does_not_claim_never_triggered():
    rd = readers(docs=[read_doc(setups=[setup_read("forming")], at=THU_AT - timedelta(hours=9), day=THU)],
                 latest=pass_doc(GS.LATEST_ID, THU_AT, THU), cron=pass_doc(GS.LATEST_CRON_ID, THU_AT, THU))
    h = judged(rd, now=datetime(2026, 12, 26, 12, 0, tzinfo=ET))["history"]["rows"][0]
    assert h["state_label"] == "session ended, not triggered at its last read (11:01 ET)"


def test_yesterdays_a_plus_read_today_at_the_same_minute():
    """The prior session's A+ doc, unchanged, on Monday at the minute it was fresh on Thursday."""
    raw = A.read(datetime(2026, 12, 24, 11, 2, 10, tzinfo=ET), readers(
        docs=[read_doc(setups=[setup_read(entry_bar_t=f"{THU} 11:00")], at=PASS_AT - timedelta(days=4), day=THU)],
        latest=pass_doc(GS.LATEST_ID, PASS_AT - timedelta(days=4), THU),
        cron=pass_doc(GS.LATEST_CRON_ID, PASS_AT - timedelta(days=4), THU)))
    assert only(A.judge(raw, datetime(2026, 12, 24, 11, 2, 10, tzinfo=ET)))["state"] == "confirmed"
    j = A.judge(raw, NOW)
    assert j["rows"] == [] and j["history"]["rows"][0]["state_label"] == "triggered, session ended"


@pytest.mark.parametrize("hm,live", [((12, 59), True), ((13, 1), True), ((16, 30), True), ((16, 59), True), ((17, 0), False),
                                     ((17, 1), False)])
def test_half_day_he_stays_live_until_the_extended_close(hm, live):
    assert A.session_live(datetime(2026, 12, 24, hm[0], hm[1], tzinfo=ET), THU) is live


def test_before_the_first_pass_and_after_it_never_came():
    rd = readers(docs=[], latest=pass_doc(GS.LATEST_ID, THU_AT, THU), cron=pass_doc(GS.LATEST_CRON_ID, THU_AT, THU))
    early, late = (judged(rd, now=datetime(2026, 12, 28, h, m, tzinfo=ET)) for h, m in ((4, 0), (11, 0)))
    assert early["status"] == "building" and late["status"] == "stale"
    assert all(j["trade_date"] is None and j["read_at"] is None and j["rows"] == [] for j in (early, late))


def test_a_pass_ahead_of_the_clock_proves_nothing():
    j = judged(readers(), now=PASS_AT - timedelta(minutes=30), read_at=NOW)
    assert j["status"] == "stale" and only(j)["state"] == "missed"


# ── faults ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("fail", ["passes", "reads"])
def test_a_store_fault_is_an_error_never_an_empty_list(fail):
    with pytest.raises(SC.SourceUnreadable):
        A.read(NOW, readers(**{fail: True}))


def test_no_database_handle_is_an_error():
    st = SimpleNamespace(coll=lambda n: None, _find_or_none=lambda n, q: None)
    with pytest.raises(SC.SourceUnreadable):
        A.stamp(NOW, SimpleNamespace(store=lambda: st))


def test_an_empty_store_is_no_data():
    j = judged(readers(docs=[], latest="none", cron="none"), now=datetime(2026, 12, 26, 12, 0, tzinfo=ET))
    assert j["status"] == "no_data" and "No data" in j["status_text"] and j["history"] is None
    assert B._source("gajjala", j, NOW)["empty_text"] is None


def test_the_stamp_moves_with_either_pass_and_the_session():
    a = A.stamp(NOW, readers())
    assert a == A.stamp(NOW, readers())
    assert a != A.stamp(NOW, readers(latest=pass_doc(GS.LATEST_ID, at=PASS_AT + timedelta(seconds=30))))
    assert a != A.stamp(NOW, readers(cron=pass_doc(GS.LATEST_CRON_ID, at=OLD)))
    assert a != A.stamp(datetime(2026, 12, 29, 11, 0, tzinfo=ET), readers())


def test_junk_docs_do_not_break_the_source():
    docs = [read_doc(), {"_id": f"{ISO}|", "date": ISO}, {"_id": f"{ISO}|ZZ", "date": ISO, "setups": {"kiss_fly": "x"}},
            read_doc("BADS", [setup_read(setup="not_his")])]
    assert only(judged(readers(docs=docs)))["symbol"] == "AAAA"


# ── the chart ──────────────────────────────────────────────────────────────────────────────────────────────────────
def frames_payload(sym, now):
    def fr(tf):
        return {"tf": tf, "tile": {"bars": [{"t": f"{ISO} 11:00", "c": 4.25}], "bands": [{"kind": "ctx"}], "lines": [],
                                   "markers": [], "curves": [{"tone": "ema9"}, {"tone": "ema21"}, {"tone": "vwap"}]}}
    return {"state": "ok", "symbol": sym, "text": None, "frames": [fr("15m"), fr("5m"), fr("1m")], "levels": {"x": 1},
            "vprofile": {"y": 1}}


def chart_of(rd, now=NOW, setup="kiss_fly"):
    rd.frames = frames_payload
    return A.chart("AAAA", setup, now, rd)


def test_the_chart_keeps_his_own_lines_only():
    c = chart_of(readers())
    p = c["payload"]
    assert (c["state"], c["frame"], c["frame_label"]) == ("ok", "5m", "5-min")
    assert p["levels"] is None and p["vprofile"] is None
    assert all([x["tone"] for x in f["tile"]["curves"]] == ["ema9", "ema21"] and f["tile"]["bands"] == [] for f in p["frames"])
    marks = {f["tf"]: [m["label"] for m in f["tile"]["markers"]] for f in p["frames"]}
    assert marks == {"15m": [], "5m": ["A+"], "1m": []}
    assert [ln["tone"] for ln in p["frames"][1]["tile"]["lines"]] == ["buy", "stop"]


@pytest.mark.parametrize("rd,now", [(readers(), NOW + timedelta(minutes=10)),
                                    (readers(docs=[read_doc(setups=[setup_read("stopped")])]), NOW),
                                    (readers(), datetime(2026, 12, 28, 21, 0, tzinfo=ET))])
def test_the_chart_of_a_row_that_is_not_confirmed_has_no_a_plus_and_no_buy_word(rd, now):
    c = chart_of(rd, now)
    assert c["state"] == "ok" and not [s for s in strings(c) if "A+" in s or "BUY" in s]
    assert [m["label"] for m in c["payload"]["frames"][1]["tile"]["markers"]] == ["entry"]


def test_chart_faults_stay_on_the_card():
    assert A.chart("not a ticker", None, NOW, readers())["state"] == "bad_symbol"
    rd = readers()
    rd.frames = lambda s, n: {"state": "ok", "text": "No bars stored", "frames": [{"tf": "5m", "tile": {"bars": []}}]}
    assert A.chart("AAAA", "kiss_fly", NOW, rd)["reason"] == "No bars stored"
    rd.frames = lambda s, n: 1 / 0
    assert A.chart("AAAA", "kiss_fly", NOW, rd) | {"payload": 0} == {
        "state": "error", "source": "gajjala", "symbol": "AAAA", "setup": "kiss_fly", "kind": "gg_frames", "frame": "5m",
        "frame_label": "5-min", "as_of": None, "reason": "ZeroDivisionError", "payload": 0}


def test_the_default_chart_reader_can_never_fetch_a_minute_bar():
    from chart_maps.gajjala import card_frames as CF
    seen = {}
    real = CF.build
    try:
        CF.build = lambda sym, now, stores=None: seen.update(n=len(stores)) or {}
        A.default_readers().frames("AAAA", NOW)
    finally:
        CF.build = real
    assert seen == {"n": 3} and CF._fetcher((1, 2, 3)) is None


def test_the_lane_is_never_loaded_by_this_adapter():
    import subprocess
    code = "import sys, common_watch.adapters.gajjala, common_watch.adapters.luk, common_watch.adapters.stockfessor;" \
           "print([m for m in sys.modules if m in ('trading.gajjala_entry', 'chart_maps.entry_feed')])"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=str(GSROOT))
    assert out.stdout.strip() == "[]"


GSROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def test_his_numbers_are_read_by_name(monkeypatch):
    monkeypatch.setattr(X, "GAJJALA_MISSED_R", 2.0)
    r = only(judged(readers(docs=[read_doc(last=4.5)])))
    assert r["state"] == "confirmed" and r["zone"]["rule"] == "trigger to +2R"
    monkeypatch.setattr(GC, "STALE_AFTER_SEC", 60)
    assert judged()["status"] == "stale"
