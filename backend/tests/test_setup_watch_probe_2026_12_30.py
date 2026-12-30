"""The 🥇 setup-watch latency probe (2026-12-30): its pure parts, and one whole run, on SYNTHETIC rows. Nothing here opens a
store or a socket; the script may only ever call `find`."""
from __future__ import annotations

import ast
import importlib.util
import math
import socket
from datetime import datetime, timezone
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts" / "setup_watch_latency_probe.py"
spec = importlib.util.spec_from_file_location("setup_watch_latency_probe", PATH)
P = importlib.util.module_from_spec(spec)
spec.loader.exec_module(P)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("the probe's tests never open a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)


def chase(px, lod):
    return (px / lod - 1) * 100 > 3


def row(sym="AAA", bar="2026-12-28 09:35", seen="2026-12-28T09:36:21-05:00", frame="1m", **more):
    return dict({"_id": f"SHADOW:LUK:2026-12-28|{sym}|opening_range_high", "date": "2026-12-28", "symbol": sym, "frame": frame,
                 "entry_bar_t": bar, "claimed_at": seen, "state": "shadow", "trigger": 10.0, "stop": 9.9, "stop_src": "lod",
                 "price": 10.05}, **more)


def test_lag_is_from_the_candle_close_to_the_claim():
    assert P.lag_sec(row()) == 81.0
    assert P.lag_sec(row(seen="2026-12-28T14:36:21+00:00")) == 81.0
    assert P.lag_sec(row(seen=datetime(2026, 12, 28, 14, 36, 21))) == 81.0          # naive = UTC, as Mongo returns it


@pytest.mark.parametrize("bad", [{"entry_bar_t": None}, {"entry_bar_t": "soon"}, {"claimed_at": None}, {"claimed_at": "x"}, {"claimed_at": 5}])
def test_negative_an_unreadable_stamp_has_no_lag_and_is_not_counted(bad):
    assert P.lag_sec(row(**bad)) is None
    assert P.claimed([row(**bad)]) == []


def test_negative_a_refusal_row_is_not_a_claim():
    late = row(_id="LUK:2026-12-28|AAA|opening_range_high#late", state="late")
    assert P.claimed([late, row()]) == [row()]


def test_percentile_is_nearest_rank():
    assert P.pctl(list(range(1, 11)), 0.9) == 9
    assert P.pctl([7], 0.9) == 7
    assert P.pctl([], 0.9) is None


def test_latency_table_splits_the_candles_and_says_none_when_empty():
    seen = [f"2026-12-28T09:36:{s:02d}-05:00" for s in (10, 20, 30)]
    one, five = P.latency_table([row(seen=s) for s in seen])
    assert one == {"frame": "1m", "n": 3, "median": 80, "p90": 90, "max": 90}
    assert five == {"frame": "5m", "n": 0, "median": None, "p90": None, "max": None}


def test_price_ok_needs_above_the_trigger_and_inside_no_chase():
    assert P.price_ok(row(), chase) is True
    assert P.price_ok(row(price=10.0), chase) is False                              # at the trigger is not above it
    assert P.price_ok(row(price=10.3), chase) is False                              # past 3% of the low of day
    for bad in ({"stop_src": "entry_5m"}, {"price": None}, {"stop": 0}, {"trigger": math.nan}):
        assert P.price_ok(row(**bad), chase) is None, bad


def test_limit_table_is_inclusive_counts_the_unjudged_and_divides_by_every_session():
    rows = [row(), row("BBB", seen="2026-12-28T09:36:30-05:00", price=9.0), row("CCC", bar="2026-12-28 09:40", frame="5m",
            seen="2026-12-28T09:41:31-05:00", price=None), row("DDD", seen="2026-12-28T09:34:00-05:00")]
    a, b = P.limit_table(rows, chase, 4, limits=(90, 120))
    assert a == {"limit": 90, "rows": 2, "1m": 2, "5m": 0, "price_ok": 1, "not_judged": 0, "per_session": 0.2}
    assert (b["rows"], b["5m"], b["not_judged"]) == (3, 1, 1)                       # DDD: a claim before its candle closed is never in
    assert P.limit_table([], chase, 0, limits=(90,))[0]["per_session"] is None


def at(h, m):
    return datetime(2026, 12, 28, h + 5, m, tzinfo=timezone.utc)


def test_new_names_start_from_the_first_list_and_count_once():
    passes = [{"at": at(9, 36), "symbols": ["AAA", "BBB", "CCC"]}, {"at": at(4, 1), "symbols": []}, {"at": at(4, 6), "symbols": ["AAA"]},
              {"at": at(9, 41), "symbols": ["AAA", "CCC", "DDD"]}, {"at": at(9, 46), "symbols": ["BBB", "DDD"]}]
    daily = {"AAA": at(4, 0), "BBB": at(9, 30), "CCC": at(9, 40)}
    assert P.new_names(passes, daily) == {"pre": {"screened": 0, "not_screened": 0}, "rth": {"screened": 2, "not_screened": 1}}


def test_new_names_by_phase_and_negative_a_starting_name_is_never_new():
    passes = [{"at": at(4, 6), "symbols": ["AAA"]}, {"at": at(9, 26), "symbols": ["EEE", "FFF"]}, {"at": at(9, 31), "symbols": ["AAA", "FFF"]}]
    out = P.new_names(passes, {"EEE": at(9, 0), "AAA": at(9, 30), "FFF": at(9, 30)})
    assert out == {"pre": {"screened": 1, "not_screened": 0}, "rth": {"screened": 1, "not_screened": 0}}
    assert P.new_names([], {}) == {"pre": {"screened": 0, "not_screened": 0}, "rth": {"screened": 0, "not_screened": 0}}


def test_first_kinds_keeps_the_first_time_of_each():
    path = [{"kind": None, "at_et": "09:31"}, {"kind": "building", "at_et": "09:36"}, {"kind": "armed", "at_et": "09:41"},
            {"kind": "building", "at_et": "09:46"}, {"kind": "aplus", "at_et": "09:51"}]
    assert P.first_kinds({"state_path": path}) == {"building": "09:36", "armed": "09:41"}
    assert P.first_kinds({}) == {}


def test_no_daily_counts_a_missing_read_apart():
    rows = [row("AAA"), row("BBB"), row("CCC"), row("DDD")]
    d = "2026-12-28"
    out = P.no_daily(rows, {(d, "AAA"): {"close": 1.0}, (d, "BBB"): {}, (d, "CCC"): {"pending": True}})
    assert (out["n"], out["no_read"], [r["symbol"] for r in out["no_daily"]]) == (4, 1, ["BBB", "CCC"])


def test_both_boards_is_before_0945_and_on_gajjalas_list_that_day():
    rows = [row("AAA"), row("BBB"), row("CCC", seen="2026-12-28T09:45:00-05:00")]
    held = {("2026-12-28", "AAA"), ("2026-12-28", "CCC"), ("2026-12-24", "BBB")}
    assert [r["symbol"] for r in P.both_boards(rows, held)] == ["AAA"]


class FindOnly:
    """A collection that can be read and nothing else."""

    def __init__(self, docs):
        self._docs = docs

    def find(self, _query, _fields=None):
        return iter(self._docs)

    def __getattr__(self, name):
        raise AssertionError(f"the probe called {name}")


def test_a_whole_run_reads_only_and_prints_the_tables(monkeypatch, capsys):
    from chart_maps.gajjala import store as GS
    docs = {"luk_alerts": [row(), row("BBB")], "luk_daily": [{"date": "2026-12-28", "symbol": "NEW", "at": datetime(2026, 12, 28, 14, 0)}],
            "luk_passes": [{"_id": "latest_cron", "at": datetime(2026, 12, 28, 21)},
                           {"_id": "2026-12-28|09:31", "at": datetime(2026, 12, 28, 14, 31), "shortlist": {"symbols": ["AAA"]}, "states": {"forming": 3}},
                           {"_id": "2026-12-28|09:36", "at": datetime(2026, 12, 28, 14, 36), "shortlist": {"symbols": ["AAA", "NEW"]}, "states": {"forming": 5}},
                           {"_id": "2026-12-28|09:37|od", "on_demand": True, "at": datetime(2026, 12, 28, 14, 37), "shortlist": {"symbols": ["ODD"]}, "states": {"forming": 99}}],
            "luk_reads": [{"date": "2026-12-28", "symbol": "AAA", "facts": {}}],
            "gajjala_reads": [{"date": "2026-12-28", "symbol": "AAA", "listed": {"since": "2026-12-28"}}],
            "gajjala_potentials": [{"date": "2026-12-28", "state_path": [{"kind": "building", "at_et": "09:36"}]}]}
    monkeypatch.setattr(GS, "_coll", lambda name: FindOnly(docs[name]))
    assert P.main() == 0
    out = capsys.readouterr().out
    assert "1m: n 2, median 81 s" in out
    assert "regular hours {'screened': 1, 'not_screened': 0}" in out
    assert "median 4, max 5" in out                                                  # the on-demand pass is not a cron pass
    assert "no daily bars 1, no read on file 1" in out
    assert "on a name also on Gajjala's board 1, price ok 1" in out


def test_negative_a_store_that_cannot_be_opened_is_void_not_zero(monkeypatch):
    from chart_maps.gajjala import store as GS
    monkeypatch.setattr(GS, "_coll", lambda _name: None)
    with pytest.raises(SystemExit, match="VOID"):
        P.main()


def test_the_script_has_no_write_send_or_provider_call():
    tree = ast.parse(PATH.read_text(encoding="utf-8"))
    called = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    for word in ("insert_one", "update_one", "replace_one", "delete_one", "delete_many", "bulk_write", "create_index", "send", "post"):
        assert word not in called, word
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not mods & {"requests", "push", "httpx", "urllib", "websockets"}
