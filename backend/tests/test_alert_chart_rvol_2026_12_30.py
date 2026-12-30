"""⤢ opened from an alert: `&rvol=1` on GET /chart-maps/card-charts?live=0 (2026-12-30, alert links WP-D).

One opt-in parameter on a request the ⤢ already makes. It adds the relative volume of the last COMPLETED session, read by
the Explosive Growth board's own engine from stored bars. Every provider, socket and write is a trap that records and
raises. Invented symbols, in-memory store.
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from chart_maps import api as API
from chart_maps import board as B
from chart_maps import card_charts as CC
from mcp_rs import bars_ro as BR
from rvol_obs import constants as C
from rvol_obs import serve as SV
from rvol_obs import sources as SRC
from supply_demand import key_levels as KL
from supply_demand import zone_store
from tests.test_card_charts_stored_2026_12_29 import (GOLDEN_DEFAULT, SNAP, WRITE_VERBS, ReadOnlyColl, arm, client,
                                                      snapshots, st)  # noqa: F401 (st is a fixture)
from tests.test_rvol_obs_serve_2026_12_30 import (AS_OF, AT_1630, BANNED, NOW, PRIOR, READ_KEYS, SESSION, V0, Coll, et,
                                                  mk, world)  # noqa: F401 (world is a fixture)

# sha256 of `?symbols=AAA,BBB,ZZZZ&live=0`, recorded at 83c37da3 BEFORE api.py / serve.py were edited.
GOLDEN_STORED = "f36e3c6f78697581c8756f4f9ccd6a8c96e95bdc1485ec57c12204f60e56815e"
LOUD = {-1: (100, 104, 99, 103.9, 2.5 * V0)}
QUIET = {-1: (100, 101, 99, 100.5, V0)}
ERROR = {"status": "error", "v": C.VERSION, "text": SV.ERROR_TEXT}
PATH = CC.PATH


@pytest.fixture
def app(world, monkeypatch):  # noqa: F811
    """The route over the stored world at a clock the test can move; `hits` = everything it must never reach."""
    hits = arm(monkeypatch)
    for verb in WRITE_VERBS:
        monkeypatch.setattr(Coll, verb, lambda *a, _v=verb, **k: hits.append(f"mongo.{_v}"), raising=False)
    clock = {"now": NOW}

    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"].astimezone(tz) if tz else clock["now"].replace(tzinfo=None)
    for mod in (SV, B, CC):
        monkeypatch.setattr(mod, "datetime", Fixed)
    monkeypatch.setattr(zone_store, "_coll", lambda coll=None: ReadOnlyColl([], hits=hits))
    monkeypatch.setattr(KL, "_coll", lambda name: ReadOnlyColl([], "_id", hits=hits))
    world.put("LOUD", mk(LOUD), AT_1630, minutes=20, shares=50_000_000.0, shares_as_of=et(PRIOR, 9))
    world.put("CALM", mk(QUIET), et(SESSION, 9), minutes=11)
    world.put("FEW", mk(QUIET, n=18), AT_1630)
    world.put("LATE", mk(QUIET, end=PRIOR), et(PRIOR, 16, 30))
    world.put("EARLY", mk(LOUD), et(AS_OF, 11, 8))
    novol = mk(LOUD)
    novol.iloc[-1, 4] = float("nan")
    world.put("NOVOL", novol, AT_1630)
    return SimpleNamespace(world=world, hits=hits, clock=clock, get=lambda q: client().get(f"{PATH}?{q}"))


def spy(monkeypatch):
    calls = []
    monkeypatch.setattr(SV, "chart_reads", lambda *a, **k: calls.append(a) or dict(ERROR))
    return calls


# ── the read ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_read_is_the_growth_boards_own_for_the_same_frame(app):
    names = ["LOUD", "CALM", "FEW", "LATE", "EARLY", "NOVOL"]
    got = app.get(f"symbols={','.join(names)}&rvol=1&live=0")
    assert got.status_code == 200
    rvol = got.json()["rvol"]
    assert set(rvol) == {"status", "v", "as_of", "reads"}
    assert (rvol["status"], rvol["v"], rvol["as_of"]) == ("ready", C.VERSION, "2026-12-29")
    board = SV.attach("growth", {"rows": [{"symbol": s} for s in names], "built_at": "x"}, now=NOW)["rvol"]
    assert rvol["reads"] == json.loads(json.dumps(board["reads"])) and rvol["as_of"] == board["as_of"]
    assert list(rvol["reads"]) == names and all(set(r) == READ_KEYS for r in rvol["reads"].values())
    loud = rvol["reads"]["LOUD"]
    assert (loud["state"], loud["rvol"], loud["prior_rvol"], loud["crossed"]) == ("ok", 2.5, 1.0, True)
    assert not BANNED.search(json.dumps(rvol, ensure_ascii=False))
    assert app.hits == []


def test_the_charts_beside_it_are_the_same(app):
    plain = app.get("symbols=LOUD,CALM&live=0").json()
    got = app.get("symbols=LOUD,CALM&rvol=1&live=0").json()
    assert list(got) == list(plain) + ["rvol"]
    got.pop("rvol")
    assert got == plain and plain["tiles"]["LOUD"]["bars"][-1]["t"] == "2026-12-29"


def test_it_reads_the_store_only_and_leaves_no_trace(app, monkeypatch):
    monkeypatch.setattr(SV, "_events", lambda *a, **k: pytest.fail("the observation log was called"))
    monkeypatch.setattr(SV.threading, "Thread", lambda *a, **k: pytest.fail("a thread was started"))
    app.world.calls.clear()
    out = SV.chart_reads(["LOUD"], now=NOW)
    assert out["status"] == "ready" and list(out["reads"]) == ["LOUD"]
    assert app.world.calls == [("price_cache", "find:cached_at"), ("price_cache", "find:bars"),
                               ("shares_cache", "find:docs"), ("intraday_cache", "aggregate")]
    assert (SV._memo, SV._jobs, SV._failed) == ({}, {}, {}) and app.hits == []


# ── NEGATIVE: the last completed session only, and missing is never zero ─────────────────────────────────────────
def test_NEGATIVE_the_running_sessions_bar_is_never_read(app):
    """The hourly job writes today's unfinished bar into the cache: it is not read, and it moves nothing."""
    want = SV.chart_reads(["LOUD"], now=NOW)["reads"]["LOUD"]
    df = mk({-2: LOUD[-1], -1: (104, 140, 104, 139, 40 * V0)}, n=61, end=SESSION)
    app.world.put("LOUD", df, et(SESSION, 11))
    out = app.get("symbols=LOUD&rvol=1&live=0").json()
    r = out["rvol"]["reads"]["LOUD"]
    assert out["rvol"]["as_of"] == "2026-12-29" == out["tiles"]["LOUD"]["bars"][-1]["t"]
    assert (r["rvol"], r["prior_rvol"], r["volume"]) == (2.5, 1.0, 2.5 * V0) == tuple(
        want[k] for k in ("rvol", "prior_rvol", "volume"))


def test_NEGATIVE_after_the_roll_a_bar_saved_before_the_close_is_refused(app):
    app.world.put("LOUD", mk(LOUD, end=SESSION), et(SESSION, 11))
    app.clock["now"] = datetime(2026, 12, 30, 20, 1, tzinfo=BR.ET)
    rvol = app.get("symbols=LOUD&rvol=1&live=0").json()["rvol"]
    r = rvol["reads"]["LOUD"]
    assert rvol["as_of"] == "2026-12-30" and (r["state"], r["reason"]) == ("unavailable", "partial_bar")
    assert r["rvol"] is None and r["text"] == "unavailable · bar saved 11:00"


@pytest.mark.parametrize("sym, reason, text", [
    ("FEW", "short", "unavailable · 18 of 21 bars"), ("LATE", "stale_bars", "unavailable · last bar 12-28"),
    ("EARLY", "partial_bar", "unavailable · bar saved 11:08"), ("NOVOL", "no_volume", "unavailable")])
def test_NEGATIVE_a_missing_value_is_unavailable_not_zero(app, sym, reason, text):
    r = app.get(f"symbols={sym}&rvol=1&live=0").json()["rvol"]["reads"][sym]
    assert (r["state"], r["reason"], r["text"]) == ("unavailable", reason, text)
    assert r["rvol"] is None and r["prior_rvol"] is None and r["crossed"] is None


# ── NEGATIVE: opt-in ─────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_without_the_parameter_both_answers_are_the_recorded_bytes(st, monkeypatch):  # noqa: F811
    calls = spy(monkeypatch)
    snapshots(st, SNAP)
    c = client()
    assert hashlib.sha256(c.get(f"{PATH}?symbols=AAA,BBB,ZZZZ").content).hexdigest() == GOLDEN_DEFAULT
    assert hashlib.sha256(c.get(f"{PATH}?symbols=AAA,BBB,ZZZZ&live=0").content).hexdigest() == GOLDEN_STORED
    assert calls == []


@pytest.mark.parametrize("q", ["rvol=0", "rvol=", "rvol=true", "rvol=01", "rvol=1.0", "rvol=%201", "rvol=junk", "RVOL=1"])
def test_NEGATIVE_any_other_value_is_the_plain_stored_answer(st, monkeypatch, q):  # noqa: F811
    calls = spy(monkeypatch)
    c = client()
    want = c.get(f"{PATH}?symbols=AAA,BBB,ZZZZ&live=0").content
    r = c.get(f"{PATH}?symbols=AAA,BBB,ZZZZ&{q}&live=0")
    assert r.status_code == 200 and r.content == want and calls == []


@pytest.mark.parametrize("q", ["rvol=1", "rvol=1&live=1", "rvol=1&live=", "rvol=1&live=00"])
def test_NEGATIVE_without_live_0_it_is_the_default_answer(st, monkeypatch, q):  # noqa: F811
    calls = spy(monkeypatch)
    snapshots(st, SNAP)
    r = client().get(f"{PATH}?symbols=AAA,BBB,ZZZZ&{q}")
    assert hashlib.sha256(r.content).hexdigest() == GOLDEN_DEFAULT and calls == []


def test_NEGATIVE_an_unknown_ticker_has_no_rvol_key(app, monkeypatch):
    calls = spy(monkeypatch)
    out = app.get("symbols=ZZZZ&rvol=1&live=0")
    assert out.status_code == 200 and calls == []
    assert out.json() == {"bars": CC.bars(), "tiles": {}, "missing": ["ZZZZ"], "failed": [], "live": False}
    # beside a stored name only the drawn one is asked for
    assert list(app.get("symbols=ZZZZ,LOUD&rvol=1&live=0").json()["tiles"]) == ["LOUD"] and calls == [(["LOUD"],)]


@pytest.mark.parametrize("q, code", [("rvol=1&live=0", 422), ("symbols=,,&rvol=1&live=0", 422),
                                     ("symbols=" + ",".join(f"S{i}" for i in range(CC.cap() + 1)) + "&rvol=1&live=0", 413)])
def test_NEGATIVE_a_refused_request_reads_nothing(app, monkeypatch, q, code):
    calls = spy(monkeypatch)
    app.world.calls.clear()
    r = app.get(q)
    assert r.status_code == code and list(r.json()) == ["detail"] and calls == [] and app.world.calls == []


# ── NEGATIVE: faults ─────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_store_fault_is_an_error_block_beside_intact_charts(app, monkeypatch):
    plain = app.get("symbols=LOUD&live=0").json()
    monkeypatch.setattr(SRC, "frames", lambda b, s: (_ for _ in ()).throw(RuntimeError("mongo down")))
    r = app.get("symbols=LOUD&rvol=1&live=0")
    assert r.status_code == 200 and r.json() == {**plain, "rvol": ERROR}
    assert (SV._memo, SV._jobs, SV._failed) == ({}, {}, {}) and app.hits == []


def test_NEGATIVE_unreadable_floats_or_minute_days_do_not_cost_the_value(app):
    app.world.down |= {"shares_cache", "intraday_cache"}
    r = SV.chart_reads(["LOUD"], now=NOW)["reads"]["LOUD"]
    assert r["rvol"] == 2.5 and r["float_turnover_pct"] is None and r["minute_days"] is None


@pytest.mark.parametrize("symbols", [None, [], [""], ["NOPE"], 7])
def test_NEGATIVE_chart_reads_never_raises(app, symbols):
    assert SV.chart_reads(symbols, now=NOW) == ERROR
    assert SV.chart_reads(["LOUD"], now="junk") == ERROR


def test_NEGATIVE_the_route_names_the_engine_only_behind_the_switch():
    src = inspect.getsource(API.chart_maps_card_charts)
    gate = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.If) and "rvol" in ast.unparse(n.test))
    assert ast.unparse(gate.test) == "rvol == '1' and live == '0' and out.get('tiles')"
    assert src.count("from rvol_obs import") == ast.unparse(gate).count("from rvol_obs import") == 1
