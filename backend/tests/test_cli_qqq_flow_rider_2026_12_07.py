"""🚦 `sepa.cli trade-flash-watch` — the QQQ flow rider (spec qqqflow rev 2 §3.3, 2026-12-07).

Ajay 2026-12-07: "today is it going to be bullish toward to qqq or bearish? bake this automation please".

The rider runs AFTER the tape_control block, in its own try, and beats `qqq_flow` only when its pass says
`ran: True`. Hermetic: run_watch, tape_control.run_pass and (unless a test says otherwise) qqq_flow.run_pass are
doubles; an autouse fixture refuses every outside call the real pass could make. NEGATIVES marked.
"""
from __future__ import annotations

import json
import sys
import types
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

import orderflow
from daytrading import data as DD
from orderflow import qqq_flow as QF
from orderflow import quotes as Q
from orderflow import tape as TP
from orderflow import tape_control as TC
from orderflow import trade_flash as TF

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 12, 7, 10, 2, tzinfo=ET)
KINDS_RAN = {"tape_burst_highbeta": {"ran": True}, "tape_burst_chartmaps": {"ran": True}}
THREE_BEATS = ["trade_flash", "tape_burst_highbeta", "tape_burst_chartmaps"]
REAL_QF_RUN_PASS = QF.run_pass


class Refused(BaseException):
    """BaseException ON PURPOSE: the rider's `except Exception` must never swallow a live call in a test."""


def _refuser(name):
    def f(*a, **k):
        raise Refused(f"{name} is refused in this test file")
    return f


@pytest.fixture(autouse=True)
def _refuse(monkeypatch):
    monkeypatch.setattr(TP, "fetch_trades", _refuser("tape.fetch_trades"))
    monkeypatch.setattr(Q, "fetch_quotes", _refuser("quotes.fetch_quotes"))
    monkeypatch.setattr(DD, "_fetch_massive_minute", _refuser("daytrading.data._fetch_massive_minute"))
    qb = types.ModuleType("orderflow.qqq_basket")
    qb.INDEX_SYMBOL = "QQQ"
    qb.basket_for = _refuser("qqq_basket.basket_for")
    monkeypatch.setitem(sys.modules, "orderflow.qqq_basket", qb)
    monkeypatch.setattr(orderflow, "qqq_basket", qb, raising=False)
    monkeypatch.setattr(QF, "_COLL_CACHE", [])


@pytest.fixture
def env(monkeypatch):
    from market_hours import gate
    from observability import engine_heartbeat
    from sepa import cli

    class E:
        log = []
        beats = []
        qf_calls = []
        r = None
        qf_result = {"ran": True, "target": "10:00"}
        qf_raise = None

    e = E()
    e.log, e.beats, e.qf_calls = [], [], []

    def stub_watch(**kw):
        e.log.append("run_watch")
        e.r = {"ok": True, "new": 0, "kinds": dict(KINDS_RAN)}
        return e.r

    def stub_beat(name="alerts"):
        e.log.append("beat:" + name)
        e.beats.append(name)

    def stub_tc(**kw):
        e.log.append("tc_run_pass")
        return {"ran": True}

    def stub_qf(**kw):
        e.log.append("qf_run_pass")
        e.qf_calls.append(kw)
        if e.qf_raise is not None:
            raise e.qf_raise
        return dict(e.qf_result)

    monkeypatch.setattr(gate, "closed_reason", lambda *a, **k: None)
    monkeypatch.setattr(engine_heartbeat, "beat", stub_beat)
    monkeypatch.setattr(TF, "_now_et", lambda: NOW)
    monkeypatch.setattr(TF, "run_watch", stub_watch)
    monkeypatch.setattr(TC, "run_pass", stub_tc)
    monkeypatch.setattr(QF, "run_pass", stub_qf)
    e.cli = cli
    return e


def _run(e, monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["sepa.cli", "trade-flash-watch", *args])
    return e.cli.main()


def test_it_runs_after_tape_control_and_beats_its_own_name(env, monkeypatch):
    assert _run(env, monkeypatch) == 0
    assert env.log == (["run_watch"] + ["beat:" + b for b in THREE_BEATS]
                       + ["tc_run_pass", "beat:tape_control", "qf_run_pass", "beat:qqq_flow"])
    kw = env.qf_calls[0]
    assert kw["dry_run"] is False and isinstance(kw["started"], float)
    assert env.r["qqq_flow"] == {"ran": True, "target": "10:00"}


def test_NEGATIVE_a_raising_pass_leaves_r_the_beats_and_the_exit_code(env, monkeypatch):
    env.qf_raise = RuntimeError("qqq_flow blew up")
    assert _run(env, monkeypatch) == 0
    assert env.beats == THREE_BEATS + ["tape_control"]
    assert env.r["qqq_flow"] == {"ran": False, "reason": "failed (RuntimeError)"}
    assert env.r["tape_control"] == {"ran": True} and env.r["ok"] is True


@pytest.mark.parametrize("res", [{"ran": False, "reason": "no mongo"}, {"ran": "yes"}, {}])
def test_NEGATIVE_a_pass_that_did_not_run_True_beats_nothing(env, monkeypatch, res):
    env.qf_result = res
    assert _run(env, monkeypatch) == 0
    assert "qqq_flow" not in env.beats


def test_NEGATIVE_not_called_in_the_dry_run_branch(env, monkeypatch, capsys):
    assert _run(env, monkeypatch, "--dry-run") == 0
    assert env.qf_calls == [] and env.beats == []
    assert "qqq_flow" not in json.loads(capsys.readouterr().out)


def test_NEGATIVE_a_closed_day_never_reaches_it(env, monkeypatch):
    from market_hours import gate
    monkeypatch.setattr(gate, "closed_reason", lambda *a, **k: "holiday 2026-12-25")
    assert _run(env, monkeypatch) == 0
    assert env.qf_calls == [] and env.log == []


def test_NEGATIVE_RIDE_TRADE_FLASH_false_skips_it(env, monkeypatch):
    monkeypatch.setattr(QF, "RIDE_TRADE_FLASH", False)
    assert _run(env, monkeypatch) == 0
    assert env.qf_calls == [] and "qqq_flow" not in env.beats and "qqq_flow" not in env.r


def test_NEGATIVE_a_broken_import_never_touches_the_beats(env, monkeypatch):
    monkeypatch.setitem(sys.modules, "orderflow.qqq_flow", None)
    monkeypatch.delattr(orderflow, "qqq_flow", raising=False)
    assert _run(env, monkeypatch) == 0
    assert env.beats == THREE_BEATS + ["tape_control"] and env.qf_calls == []
    assert env.r["qqq_flow"]["ran"] is False and env.r["qqq_flow"]["reason"].startswith("import failed")


def test_NEGATIVE_the_real_pass_under_the_hermetic_conftest_says_no_mongo_and_beats_nothing(env, monkeypatch):
    """The REAL qqq_flow.run_pass behind the cli: Mongo is refused by tests/conftest.py, so it returns before the
    basket and before any fetcher (every one of which is a BaseException refuser here)."""
    monkeypatch.setattr(QF, "run_pass", REAL_QF_RUN_PASS)
    assert _run(env, monkeypatch) == 0
    assert env.r["qqq_flow"] == {"ran": False, "reason": "no mongo"}
    assert "qqq_flow" not in env.beats
