"""Common Watch, the Stock Fessor adapter (contract 3.3, traps 17, 18; 2026-12-26). All docs are invented.

Ajay via Dot: "Current Stock Fessor MCP store no_data ... Do not count no_data as no signal." So: which empty it is, in
words; never "no setup"; and with rows, a modeled entry is observed at most."""
from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from chart_maps.stockfessor import board as SBD
from chart_maps.stockfessor import setup as SU
from common_watch import build as B
from common_watch import schema as SC
from common_watch.adapters import stockfessor as A
from tests.test_common_watch_gajjala import DEALS, ET, ISO, strings, utc_naive

NOW = datetime(2026, 12, 28, 10, 2, tzinfo=ET)
PASS_AT = datetime(2026, 12, 28, 10, 1, tzinfo=ET)
SAT = datetime(2026, 12, 26, 12, 0, tzinfo=ET)


def day_doc(sym="AAAA", state="push_failed", run=60.0, **kw) -> dict:
    rd = {"state": state, "level": 5.0, "entry_t": None, "entry_px": None, "push_t": f"{ISO} 09:40", "fail_t": f"{ISO} 09:50"}
    if state in ("triggered", "late", "too_extended"):
        rd.update(reclaim_t=f"{ISO} 09:55", entry_t="2026-12-28T14:56:00+00:00", entry_px=5.1, gain_pct=10.0)
    return {"_id": f"{ISO}|{sym}", "session": ISO, "symbol": sym, "day1": "2026-12-24", "qualifies": True, "why": None,
            "run": {"o": 3.0, "h": 5.0, "l": 3.0, "c": 4.8, "run_pct": run}, "facts": {"pdh": 5.0}, "read": rd, "walks": {},
            "tile": {"bars": [{"t": f"{ISO} 09:55", "o": 5, "h": 5.2, "l": 4.9, "c": 5.1, "v": 1}], "curves": []},
            "updated_at": utc_naive(PASS_AT), **kw}


def readers(docs=(), p="default", ever=False, enabled=True, days_fault=False, pass_ok=True) -> SimpleNamespace:
    docs = list(docs)
    if p == "default":
        p = {"at": utc_naive(PASS_AT), "state": "ok", "n_runners": len(docs), "n_held": len(docs)}
    return SimpleNamespace(enabled=lambda: enabled, days=lambda s: None if days_fault else copy.deepcopy(docs),
                           last=lambda s: (pass_ok, p), ever=lambda: ever, deals=lambda: copy.deepcopy(DEALS))


def judged(rd, now=NOW):
    return A.judge(A.read(now, rd), now)


# ── the empty store ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now", [NOW, SAT, datetime(2026, 12, 28, 2, 0, tzinfo=ET)])
def test_never_run_is_no_data_and_never_no_setup(now):
    j = judged(readers(p=None), now)
    assert (j["status"], j["status_text"]) == ("no_data", "No data: its lists have never run")
    assert j["coverage"] == {"n": 0, "of": None, "text": "0 day lists, 0 passes on file"}
    src = B._source("stockfessor", j, now)
    assert src["empty_text"] is None and src["cards"] == [] and src["history"] is None and src["trade_date"] is None
    assert (src["top"]["can_hold"], src["top"]["reason_code"]) == (False, "list_only")
    assert not [s for s in strings(src) if re.search(r"signal|qualified|no setup", s, re.I)]


def test_older_docs_only_says_this_pass_did_not_run():
    assert judged(readers(p=None, ever=True), SAT)["status_text"] == "No data for 12-24: its pass did not run"
    assert judged(readers(p=None, ever=True), NOW)["status_text"] == "No data for 12-28: its pass has not run yet"
    assert judged(readers(p=None, ever=True), NOW)["status"] == "no_data"


def test_an_unbuilt_list_is_no_data_and_a_real_empty_list_is_not():
    p = {"at": utc_naive(PASS_AT), "state": "no_list", "n_runners": 0}
    assert judged(readers(p=p))["status"] == "no_data"
    j = judged(readers(p={**p, "state": "ok"}))
    assert (j["status"], j["empty_text"]) == ("live", "No runner on its list for 12-28.")


def test_switched_off_is_not_running_and_reads_nothing():
    def boom(*a):
        raise AssertionError("read while off")
    rd = SimpleNamespace(enabled=lambda: False, days=boom, last=boom, ever=boom, deals=boom)
    A.stamp(NOW, rd)
    assert judged(rd)["status"] == "not_running"


@pytest.mark.parametrize("rd", [readers(days_fault=True), readers(pass_ok=False, p=None)])
def test_a_store_fault_is_an_error_never_no_data(rd):
    with pytest.raises(SC.SourceUnreadable):
        A.read(NOW, rd)


@pytest.mark.parametrize("p", [{"at": utc_naive(PASS_AT), "state": "list_fault", "n_runners": 0},
                               {"at": utc_naive(PASS_AT), "state": "ok", "n_runners": 7}])
def test_a_list_the_pass_saw_and_this_read_cannot_is_an_error(p):
    with pytest.raises(SC.SourceUnreadable):
        judged(readers(p=p))


# ── rows ───────────────────────────────────────────────────────────────────────────────────────────────────────────
STATES = {"push_failed": ("armed", None), "waiting": ("watching", "forming"), "first_push": ("watching", "forming"),
          "triggered": ("observed", None), "late": ("missed", "stale"), "not_held": ("invalidated", "failed"),
          "split": ("invalidated", "failed"), "too_extended": ("invalidated", "failed"), "held_over": ("invalidated", "failed"),
          "no_push": ("invalidated", "failed"), "closed": ("invalidated", "failed")}


def test_every_state_of_his_reader_has_a_home():
    assert set(STATES) == set(SU.STATES) - {"no_facts"}


@pytest.mark.parametrize("state", STATES)
def test_each_state_and_none_is_confirmed(state):
    j = judged(readers([day_doc(state=state, why="split" if state == "split" else None)]))
    r = j["rows"][0]
    assert (r["state"], r["fold"]) == STATES[state] and r["why_not"]
    src = B._source("stockfessor", j, NOW)
    assert src["top"]["symbol"] is None and not [s for s in strings(src) if "A+" in s]


def test_a_modeled_entry_carries_a_rule_stop_and_says_so():
    r = judged(readers([day_doc(state="triggered")]))["rows"][0]
    assert r["state_label"] == "triggered (modeled)" and r["stop"] == pytest.approx(5.1 * 0.92)
    assert r["stop_word"] == "stop (rule %, not structural)" and "10:30 ET" in r["exit_text"]


def test_a_reclaim_with_no_fill_yet_is_not_observed():
    d = day_doc(state="triggered")
    d["read"].update(entry_t=None, entry_px=None)
    r = judged(readers([d]))["rows"][0]
    assert (r["state"], r["fold"], r["stop"]) == ("watching", "forming", None)


def test_a_modeled_trade_that_stopped_leaves_the_open_list():
    walk = {"s3_partials": {"final": True, "legs": [{"why": "stop", "px": 4.69, "t": "2026-12-28T15:00:00+00:00"}]}}
    r = judged(readers([day_doc(state="triggered", walks=walk)]))["rows"][0]
    assert (r["state"], r["state_label"], r["fold"]) == ("invalidated", "stopped (modeled)", "failed")


def test_a_doc_nobody_could_judge_is_unknown_not_failed():
    r = judged(readers([day_doc(why="bars_disagree", qualifies=False)]))["rows"][0]
    assert (r["state"], r["fold"]) == ("watching", "stale") and r["unknown"]


def test_a_dead_pass_arms_nothing():
    raw = A.read(NOW, readers([day_doc()]))
    ok, late = A.judge(raw, PASS_AT + timedelta(seconds=900)), A.judge(raw, PASS_AT + timedelta(seconds=901))
    assert ok["rows"][0]["state"] == "armed" and late["status"] == "stale"
    assert (late["rows"][0]["state"], late["rows"][0]["fold"]) == ("watching", "stale")


def test_after_his_window_the_day_is_history():
    raw = A.read(NOW, readers([day_doc(state="triggered"), day_doc("BBBB"), day_doc("CCCC", "closed"),
                               day_doc("DDDD", why="float_over")]))
    assert A.judge(raw, datetime(2026, 12, 28, 10, 29, 59, tzinfo=ET))["session_live"] is True
    j = A.judge(raw, datetime(2026, 12, 28, 10, 30, tzinfo=ET))
    assert (j["status"], j["rows"], j["history"]["total"]) == ("last_session", [], 3)
    words = {h["symbol"]: h["state_label"] for h in j["history"]["rows"]}
    assert words["AAAA"] == "triggered (modeled), session ended" and "no reclaim" in words["CCCC"]
    assert B._source("stockfessor", j, datetime(2026, 12, 28, 11, 0, tzinfo=ET))["cards"] == []


def test_rows_keep_his_boards_order():
    docs = [day_doc("LOWW", run=41.0), day_doc("HIGH", run=90.0), day_doc("MIDD", run=60.0)]
    got = [r["symbol"] for r in judged(readers(docs))["rows"]]
    assert got == [SBD._sym(d) for d in sorted(docs, key=SBD.order_key)] == ["HIGH", "MIDD", "LOWW"]


# ── the chart ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_chart_is_his_boards_tile_and_faults_stay_on_the_card():
    c = A.chart("AAAA", None, NOW, readers([day_doc()]))
    assert (c["state"], c["kind"], c["frame_label"]) == ("ok", "daily", "5-min") and c["payload"]["bars"]
    assert c["as_of"] == PASS_AT.astimezone(ET).isoformat()
    assert A.chart("ZZZZ", None, NOW, readers([day_doc()]))["state"] == "empty"
    assert A.chart("AAAA", None, NOW, readers(days_fault=True))["reason"] == "SourceUnreadable"
    assert A.chart("a b", None, NOW, readers())["state"] == "bad_symbol"


def test_the_stamp_moves_with_the_pass():
    a = A.stamp(NOW, readers())
    later = {"at": utc_naive(PASS_AT + timedelta(minutes=5)), "state": "ok", "n_runners": 0}
    assert a != A.stamp(NOW, readers(p=later)) and a != A.stamp(NOW, readers(p=None)) and a == A.stamp(NOW, readers())
    assert str(PASS_AT.astimezone(timezone.utc)) == a[2]
