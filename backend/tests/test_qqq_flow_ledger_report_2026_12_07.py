"""🚦 QQQ flow — `--probe` runs the P0 slot gate through the shipped engine (spec qqqflow §5.1 / §1 item 8, fix
2026-12-07).

The REAL `orderflow.qqq_flow` is used (no stub module): `pull_hop` / `time_hop` are replaced per test, `_coll`
refuses, so nothing here reaches Massive or Mongo. The slot gate must call `time_hop(sym, day, *open_catchup_hop())`
for every symbol and decide with the engine's own `fits_slot` — no threshold is typed here; every edge is derived from
`START_BY_SEC` / `BUCKET_SEC`.

NEGATIVES: a longest hop at exactly the slot edge does not fit; a failed hop leaves the longest UNMEASURED and the gate
closed even when every second is tiny; an engine without `time_hop` fails closed; inside RTH no hop runs; the 429
counter is unwrapped after; the doc's recorded verdict must follow from the shipped gate.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from orderflow import qqq_basket as QB
from orderflow import qqq_flow as QF
from scripts import qqq_flow_ledger_report as REP

DAY = date(2026, 12, 7)
BASKET = {"names": [{"symbol": "MSFT", "weight_pct": 5.0}, {"symbol": "NVDA", "weight_pct": 6.0}]}
SYMS = ["QQQ", "NVDA", "MSFT"]                                    # symbols_for: index first, then -weight
DOC = Path(__file__).resolve().parents[2] / "docs" / "orderflow" / "qqq_flow_read.md"
EDGE = QF.BUCKET_SEC - QF.START_BY_SEC                            # the first longest hop that does NOT fit


class Refused(BaseException):
    pass


def _refuse(name):
    def f(*a, **k):
        raise Refused(f"{name} is refused in the report-probe tests")
    return f


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    from scripts import gajjala_study as GS
    monkeypatch.setattr(QF, "_coll", _refuse("qqq_flow._coll"))
    monkeypatch.setattr(QF, "_db", _refuse("qqq_flow._db"))
    monkeypatch.setattr(QB, "basket_for", lambda day, allow_fetch=True, today=None: BASKET)
    monkeypatch.setattr(GS, "refused_window", lambda now: False)


def _fake_time_hop(secs, ok=None, calls=None):
    ok = ok or {}

    def th(sym, day, start, end):
        if calls is not None:
            calls.append((sym, day, start, end))
        good = ok.get(sym, True)
        return {"symbol": sym, "start": start, "end": end, "ok": good, "why": None if good else "fetch_failed",
                "sec": secs[sym], "trades": 10, "quotes": 20, "retried": False}
    return th


# ── the gate itself ──────────────────────────────────────────────────────────
def test_slot_gate_times_the_open_catchup_hop_for_every_symbol_and_uses_fits_slot(monkeypatch):
    calls = []
    monkeypatch.setattr(QF, "time_hop", _fake_time_hop({"QQQ": 16.5, "NVDA": 25.3, "MSFT": 2.7}, calls=calls))
    out = REP.slot_gate(DAY, SYMS)
    start, end = QF.open_catchup_hop()
    assert calls == [(s, DAY, start, end) for s in SYMS]
    assert out["hop"] == f"{start}–{end}" and [r["symbol"] for r in out["rows"]] == SYMS
    assert out["longest_symbol"] == "NVDA" and out["longest_sec"] == 25.3
    assert out["slot_overrun_s"] == QF.slot_overrun_s(25.3) < 0
    assert out["fits_slot"] is True is QF.fits_slot(25.3)
    assert (out["start_by_sec"], out["bucket_sec"]) == (QF.START_BY_SEC, QF.BUCKET_SEC)
    assert out["failed"] == [] and out["why"] is None and out["http_429"] == 0


@pytest.mark.parametrize("longest,fits", [(EDGE - 0.5, True), (EDGE, False), (EDGE + 0.5, False)])
def test_NEGATIVE_the_slot_edge_comes_from_the_engine_constants(monkeypatch, longest, fits):
    monkeypatch.setattr(QF, "time_hop", _fake_time_hop({"QQQ": 1.0, "NVDA": longest, "MSFT": 2.0}))
    out = REP.slot_gate(DAY, SYMS)
    assert out["fits_slot"] is fits
    assert out["slot_overrun_s"] == pytest.approx(longest - EDGE)


def test_NEGATIVE_a_failed_hop_leaves_the_longest_unmeasured_and_the_gate_closed(monkeypatch):
    monkeypatch.setattr(QF, "time_hop", _fake_time_hop({"QQQ": 0.1, "NVDA": 0.2, "MSFT": 0.1}, ok={"NVDA": False}))
    out = REP.slot_gate(DAY, SYMS)
    assert out["failed"] == ["NVDA"] and out["longest_sec"] is None
    assert out["slot_overrun_s"] is None and out["fits_slot"] is False
    assert out["why"] == "hop failed: NVDA"


def test_NEGATIVE_an_engine_without_time_hop_fails_closed(monkeypatch):
    monkeypatch.delattr(QF, "time_hop")
    out = REP.slot_gate(DAY, SYMS)
    assert out["fits_slot"] is False and out["longest_sec"] is None and out["rows"] == []
    assert out["why"] == "engine has no time_hop"


def test_NEGATIVE_no_symbols_is_not_a_pass(monkeypatch):
    monkeypatch.setattr(QF, "time_hop", _refuse("time_hop"))
    out = REP.slot_gate(DAY, [])
    assert out["fits_slot"] is False and out["why"] == "no symbols"


def test_the_real_time_hop_runs_through_pull_hop_with_no_mongo(monkeypatch):
    seen = []
    monkeypatch.setattr(QF, "pull_hop", lambda sym, day, s, e, fine=False: seen.append((sym, s, e, fine)) or {
        "ok": True, "why": None, "trades": None, "quotes": None, "retried": False})
    out = REP.slot_gate(DAY, SYMS)
    start, end = QF.open_catchup_hop()
    assert seen == [(s, start, end, False) for s in SYMS]
    assert out["failed"] == [] and out["longest_sec"] is not None and out["fits_slot"] is True


def test_slot_gate_counts_429s_and_unwraps_the_counter(monkeypatch):
    from orderflow import quotes, tape
    monkeypatch.setattr(tape, "fetch_windowed", lambda *a, **k: SimpleNamespace(windows=[SimpleNamespace(n_429=2)]))
    real_t = tape.fetch_windowed
    monkeypatch.setattr(quotes, "fetch_windowed", lambda *a, **k: SimpleNamespace(windows=[]))
    real_q = quotes.fetch_windowed

    def th(sym, day, start, end):
        if sym == "NVDA":
            tape.fetch_windowed()
        return {"symbol": sym, "ok": True, "why": None, "sec": 1.0, "trades": 0, "quotes": 0, "retried": False}
    monkeypatch.setattr(QF, "time_hop", th)
    out = REP.slot_gate(DAY, SYMS)
    assert [r["http_429"] for r in out["rows"]] == [0, 2, 0] and out["http_429"] == 2
    assert tape.fetch_windowed is real_t and quotes.fetch_windowed is real_q


# ── the flag ─────────────────────────────────────────────────────────────────
def test_probe_flag_prints_the_three_passes_and_the_slot_gate(monkeypatch, capsys):
    hops = []

    def ph(sym, day, s, e, fine=False):
        hops.append((sym, s, e))
        return {"ok": True, "why": None, "trades": [1, 2, 3], "quotes": [1], "retried": False}
    monkeypatch.setattr(QF, "pull_hop", ph)
    monkeypatch.setattr(QF, "time_hop", _fake_time_hop({"QQQ": 3.0, "NVDA": 9.0, "MSFT": 1.0}))
    assert REP.main(["--probe", DAY.isoformat()]) == 0
    out = json.loads(capsys.readouterr().out)
    assert len(hops) == 3 * len(SYMS) and out["n_symbols"] == len(SYMS)
    p0 = out["passes"][0]
    assert (p0["rows"], p0["trades"], p0["quotes"]) == (4 * len(SYMS), 3 * len(SYMS), len(SYMS))
    assert out["slot"]["longest_symbol"] == "NVDA" and out["slot"]["fits_slot"] is True
    assert out["peak_rss_mb"] > 0


def test_NEGATIVE_probe_inside_rth_times_no_hop(monkeypatch, capsys):
    from scripts import gajjala_study as GS
    monkeypatch.setattr(GS, "refused_window", lambda now: True)
    monkeypatch.setattr(QF, "pull_hop", _refuse("pull_hop"))
    monkeypatch.setattr(QF, "time_hop", _refuse("time_hop"))
    assert REP.main(["--probe", DAY.isoformat()]) == 2
    assert capsys.readouterr().out.strip() == REP.REFUSED


# ── the doc row follows from the shipped gate ────────────────────────────────
def _slot_rows():
    txt = DOC.read_text(encoding="utf-8")
    sec = txt.split("## 11.", 1)[1].split("## 12.", 1)[0]
    rows = [ln for ln in sec.splitlines() if re.match(r"^\| 2026-\d\d-\d\d \| [A-Z]+ \| [\d.]+ \|", ln)]
    return [[c.strip() for c in ln.strip("|").split("|")] for ln in rows]


def test_the_recorded_slot_verdict_is_what_fits_slot_says_of_the_recorded_seconds():
    rows = _slot_rows()
    assert rows, "§11 slot-gate table holds no measured row"
    for cells in rows:
        sec = float(cells[2])
        assert cells[6] == f"{QF.START_BY_SEC + sec:.1f}"
        assert cells[7].startswith(str(QF.fits_slot(sec)))


def test_NEGATIVE_the_doc_check_bites_on_a_wrong_verdict():
    sec = EDGE + 1.0
    assert not f"{QF.fits_slot(sec)}".startswith("True")
