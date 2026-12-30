"""🔄 Scan now on the 🇯🇵 BNF 25-day dip tab (2026-12-10) — spec bnfscan rev 2 §4.1, S1-S19.

Ajay 2026-12-10: "Can you give me a scan button on BNF page please". Synthetic frames and patched sources / `_spawn`
only (the T6 recipe) — never Mongo, never a real build. Ages run on a FROZEN clock (`BT.time` / `S.time` swapped).
Fixture: tests/fixtures/bnf_dip_scan_2026_12_10.json — rewrite with BNF_SCAN_FIXTURE_WRITE=1.
"""
from __future__ import annotations

import ast
import asyncio
import io
import json
import logging
import os
import re
import threading
import time
import tokenize
from datetime import date, datetime, time as dtime
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from chart_maps import bnf_dip as BD
from chart_maps import bnf_dip_scan as S
from chart_maps import bnf_dip_tab as BT
from chart_maps import fallen_tab as FAL
from chart_maps.gajjala import constants as GC
from supply_demand import key_levels as KL
from tests.test_bnf_dip_2026_12_10 import (BANNED, MEASURED, NOW, PREV, SESSION, WORDS, _client, _days, _dip_frame,
                                           _flat_frame, _patch_sources, _scan, _strings, _violations)

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "bnf_dip_scan_2026_12_10.json"
SRC = BACKEND / "chart_maps" / "bnf_dip_scan.py"
PROBE = BACKEND / "scripts" / "bnf_dip_scan_probe.py"
T0 = datetime(2026, 12, 10, 11, 0, 0, tzinfo=KL.ET).timestamp()
OWNER = "owner@example.com"
ROLL = f"{KL.ROLL_AT:%H:%M} ET"
TODAY_CLAUSE = f"today's bar ({SESSION.isoformat()}) is not read until {ROLL}"


class _Clock:
    def __init__(self, t):
        self.t = float(t)

    def time(self):
        return self.t


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(BT, "_memo", {})
    monkeypatch.setattr(BT, "_warming", set())
    monkeypatch.setattr(BT, "_failures", {})
    monkeypatch.setattr(BT, "_warm_started", {})
    monkeypatch.setattr(BT, "RERUN_FILE", BACKEND / "tests" / "fixtures" / "no_such_bnf_rerun.json")
    monkeypatch.setattr(BT, "MEASURED_FILE", MEASURED)


@pytest.fixture
def clock(monkeypatch):
    c = _Clock(T0)
    ns = SimpleNamespace(time=c.time, perf_counter=time.perf_counter, sleep=time.sleep)
    monkeypatch.setattr(BT, "time", ns)
    monkeypatch.setattr(S, "time", ns)
    return c


def _frames_v1():
    return {"A": _dip_frame(dev=-0.30), "B": _dip_frame(dev=-0.35, volx=1.0), "C": _dip_frame(dev=-0.25),
            "D": _flat_frame()}


def _setup(monkeypatch, frames=None, key="k1", extra=()):
    frames = _frames_v1() if frames is None else frames
    _patch_sources(monkeypatch, _scan(list(frames) + list(extra)), frames)
    k = {"k": key}
    monkeypatch.setattr(BT, "_cache_key", lambda: k["k"])
    return k


def _sync(monkeypatch):
    names = []
    monkeypatch.setattr(BT, "_spawn", lambda target, name: (names.append(name), target()))
    return names


def _pending(monkeypatch):
    targets = []
    monkeypatch.setattr(BT, "_spawn", lambda target, name: targets.append(target))
    return targets


def _when(ts, now=NOW):
    return BT.when_text(ts, now=now)


def _jsonable(o):
    from rotation.api import _scrub
    return json.loads(json.dumps(_scrub(o), allow_nan=False, ensure_ascii=False))


# ---------------------------------------------------------------------------
# S1-S4. started / single-flight / cooldown / skips the TTL only
# ---------------------------------------------------------------------------
def test_S1_started(monkeypatch, clock):
    _setup(monkeypatch)
    BT.cached_or_warm(now=NOW, sync=True)
    clock.t = T0 + S.reuse_sec() + 5
    pending = _pending(monkeypatch)
    a = S.request(now=NOW)
    assert tuple(a) == S.RESPONSE_KEYS
    assert a["state"] == "started" and len(pending) == 1 and a["poll_sec"] == BT.WARM_RETRY_SEC
    assert a["text"].startswith("\U0001F504 scanning… started ") and "closes through" in a["text"]
    assert a["text"].endswith("The table stays as it is until the build lands.")
    assert a["built_at"] == BT.stamp_iso(T0) and a["change"] is None
    assert a["expected_as_of"] == PREV.isoformat()


def test_S2_single_flight(monkeypatch, clock):
    _setup(monkeypatch)
    BT.cached_or_warm(now=NOW, sync=True)
    old = BT._memo[(SESSION.isoformat(), "k1")]
    clock.t = T0 + S.reuse_sec() + 5
    pending = _pending(monkeypatch)
    assert S.request(now=NOW)["state"] == "started"
    w2, w3 = S.request(now=NOW), S.request(now=NOW)
    assert w2["state"] == w3["state"] == "waiting" and len(pending) == 1
    assert f"a build started {_when(clock.t)} is still running — this tap joined it" in w2["text"]
    assert w2["poll_sec"] == BT.WARM_RETRY_SEC and w2["change"] is None
    clock.t += 3
    pending[0]()
    new = BT._memo[(SESSION.isoformat(), "k1")]
    assert new is not old and new["built_ts"] == clock.t
    assert BT._warming == set() and BT._warm_started == {}


def test_S3_NEGATIVE_cooldown_and_boundary(monkeypatch, clock):
    _setup(monkeypatch)
    names = _sync(monkeypatch)
    BT.cached_or_warm(now=NOW, sync=True)
    r = S.request(now=NOW)
    assert r["state"] == "reused" and names == [] and r["poll_sec"] is None
    reuse = S.reuse_sec()
    assert reuse == GC.ON_DEMAND_REUSE_SEC
    assert f"0 s ago, reused (a build under {reuse} s old is not re-run)" in r["text"]
    clock.t = T0 + reuse - 1
    r = S.request(now=NOW)
    assert r["state"] == "reused" and names == [] and f"{reuse - 1} s ago" in r["text"]
    clock.t = T0 + reuse
    assert S.request(now=NOW)["state"] == "started" and len(names) == 1
    # the constant moves the words and the boundary
    monkeypatch.setattr(GC, "ON_DEMAND_REUSE_SEC", reuse * 2)
    built = BT._memo[(SESSION.isoformat(), "k1")]["built_ts"]
    clock.t = built + reuse
    r = S.request(now=NOW)
    assert r["state"] == "reused" and f"a build under {reuse * 2} s old is not re-run" in r["text"]
    clock.t = built + reuse * 2
    assert S.request(now=NOW)["state"] == "started" and len(names) == 2


def test_S4_skips_the_memo_ttl_only(monkeypatch, clock):
    assert BT.MEMO_TTL_SEC > S.reuse_sec() + 10
    _setup(monkeypatch)
    BT.cached_or_warm(now=NOW, sync=True)
    clock.t = T0 + S.reuse_sec() + 10
    pending = _pending(monkeypatch)
    p = BT.served(now=NOW)
    assert p["status"] == "ready" and pending == []
    assert S.request(now=NOW)["state"] == "started" and len(pending) == 1


# ---------------------------------------------------------------------------
# S5-S8. failures / cold / joins the GET's build / real threads
# ---------------------------------------------------------------------------
def test_S5_failed_build(monkeypatch, clock):
    _setup(monkeypatch)
    names = _sync(monkeypatch)
    BT.cached_or_warm(now=NOW, sync=True)
    real_build = BT.build

    def _boom(session, **k):
        raise RuntimeError("frames down")
    monkeypatch.setattr(BT, "build", _boom)
    clock.t = T0 + S.reuse_sec() + 1
    assert S.request(now=NOW)["state"] == "started"
    failed_at = clock.t
    out = S.served(owner=True, now=NOW)
    assert out["status"] == "ready" and [r["symbol"] for r in out["rows"]] == ["A", "C", "B"]
    blk = out["scan"]
    assert blk["state"] == "failed"
    assert blk["text"] == (f"\U0001F504 the build at {_when(failed_at)} failed — frames down. "
                           "The table shows the build before it.")
    n = len(names)
    r = S.request(now=NOW)
    assert r["state"] == "refused" and len(names) == n and r["poll_sec"] is None
    assert r["text"] == (f"\U0001F504 the build at {_when(failed_at)} failed — frames down. Not re-run yet: a tap "
                         f"under {S.reuse_sec()} s after a build is not re-run.")
    clock.t = failed_at + S.reuse_sec()
    monkeypatch.setattr(BT, "build", real_build)
    assert S.request(now=NOW)["state"] == "started" and len(names) == n + 1
    blk = S.block(now=NOW)
    assert blk["state"] == "idle" and "failed" not in blk["text"] and BT._failures == {}
    # NEGATIVE: a reason carrying a key is served as the exception type
    monkeypatch.setattr(BT, "build", lambda session, **k: (_ for _ in ()).throw(RuntimeError("bad api_key=SECRET1")))
    clock.t += S.reuse_sec()
    S.request(now=NOW)
    blk = S.block(now=NOW)
    assert blk["state"] == "failed" and "RuntimeError" in blk["text"]
    assert "api_key" not in json.dumps(blk) and "SECRET1" not in json.dumps(blk)


def test_S6_cold(monkeypatch, clock):
    _setup(monkeypatch)
    pending = _pending(monkeypatch)
    a = S.request(now=NOW)
    assert a["state"] == "started" and len(pending) == 1
    assert "The table stays" not in a["text"] and a["text"].endswith(f"{TODAY_CLAUSE}.")
    assert a["built_at"] is None
    out = S.served(owner=True, now=NOW)
    assert out["status"] == "warming" and out["scan"]["state"] == "scanning" and len(pending) == 1
    assert out["scan"]["started_at"] == BT.stamp_iso(T0)
    assert out["scan"]["text"] == f"\U0001F504 scanning… started {_when(T0)} — {BT.reads_text(now=NOW)}"


def test_S7_joins_the_gets_own_build(monkeypatch, clock):
    _setup(monkeypatch)
    pending = _pending(monkeypatch)
    assert BT.served(now=NOW)["status"] == "warming" and len(pending) == 1
    a = S.request(now=NOW)
    assert a["state"] == "waiting" and len(pending) == 1


def test_S8_real_threads_one_build(monkeypatch):
    _setup(monkeypatch)
    gate = threading.Event()
    calls = []

    def _held_build(session, **k):
        calls.append(session)
        gate.wait(10)
        return {"built_ts": time.time(), "session_iso": session.isoformat(), "scan_key": None, "scan_meta": {},
                "reads": [], "held": [], "rows": []}
    monkeypatch.setattr(BT, "build", _held_build)
    barrier = threading.Barrier(8)
    answers = []
    lock = threading.Lock()

    def _tap():
        barrier.wait(5)
        a = S.request(now=NOW)
        with lock:
            answers.append(a["state"])
    ts = [threading.Thread(target=_tap) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    gate.set()
    deadline = time.time() + 10
    while time.time() < deadline:
        with BT._lock:
            if not BT._warming:
                break
        time.sleep(0.01)
    assert len(calls) == 1
    assert sorted(answers) == ["started"] + ["waiting"] * 7
    assert BT._warming == set() and BT._warm_started == {}


# ---------------------------------------------------------------------------
# S9. closed bars only — said, and true
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("hm", [(12, 0), (17, 0)])
def test_S9_market_day_before_the_roll_says_todays_bar_is_not_read(monkeypatch, clock, hm):
    now = datetime(2026, 12, 10, hm[0], hm[1], tzinfo=KL.ET)
    _setup(monkeypatch)
    _pending(monkeypatch)
    blk = S.block(now=now)
    assert TODAY_CLAUSE in blk["title"] and TODAY_CLAUSE in S.request(now=now)["text"]
    assert TODAY_CLAUSE in S.block(now=now)["text"]


@pytest.mark.parametrize("now,expected", [(datetime(2026, 12, 10, 20, 30, tzinfo=KL.ET), date(2026, 12, 10)),
                                          (datetime(2026, 12, 12, 12, 0, tzinfo=KL.ET), date(2026, 12, 11))])
def test_S9_NEGATIVE_after_the_roll_and_saturday_have_no_todays_bar_clause(monkeypatch, clock, now, expected):
    _setup(monkeypatch)
    _pending(monkeypatch)
    a = S.request(now=now)
    blk = S.block(now=now)
    for s in (a["text"], blk["title"], blk["text"]):
        assert "today's bar" not in s and f"closes through {expected.isoformat()}" in s
    assert a["expected_as_of"] == expected.isoformat() == KL.prev_market_day(BT.OT.session_for(now)).isoformat()


def test_S9_NEGATIVE_a_bar_dated_the_session_is_never_read(monkeypatch, clock):
    sig = _dip_frame(dev=-0.30, dates=_days(59) + [SESSION])
    base = pd.concat([_flat_frame(), sig.iloc[[-1]]])
    assert bool(BD.read_last(base)["signal"]) is True, "read, that bar WOULD be a signal"
    with_bar = dict(_frames_v1(), X=base)
    without = dict(_frames_v1(), X=_flat_frame())
    _setup(monkeypatch, frames=with_bar)
    _sync(monkeypatch)
    assert S.request(now=NOW)["state"] == "started"
    rows_with = S.served(owner=True, now=NOW)["rows"]
    for k in ("_memo", "_failures"):
        getattr(BT, k).clear()
    _setup(monkeypatch, frames=without)
    assert S.request(now=NOW)["state"] == "started"
    rows_without = S.served(owner=True, now=NOW)["rows"]
    assert rows_with == rows_without and "X" not in [r["symbol"] for r in rows_with]
    assert all(r["as_of"] != SESSION.isoformat() for r in rows_with)


# ---------------------------------------------------------------------------
# S10-S11. routes; never raises
# ---------------------------------------------------------------------------
def _owner(monkeypatch):
    """Owner = OWNER; and the routes' wall clock frozen at NOW (a route passes no `now`)."""
    import auth
    monkeypatch.setattr(auth, "is_admin_email", lambda e: e == OWNER)

    class _FrozenNow(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz is not None else NOW
    monkeypatch.setattr(BT, "datetime", _FrozenNow)
    monkeypatch.setattr(S, "datetime", _FrozenNow)


def test_S10_routes(monkeypatch, clock):
    _owner(monkeypatch)
    _setup(monkeypatch)
    _sync(monkeypatch)
    c = _client()
    r = c.post("/chart-maps/bnf-dip/scan", headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and tuple(r.json()) == S.RESPONSE_KEYS and r.json()["state"] == "started"
    unknown = c.post("/chart-maps/no-such-route", headers={"X-User-Email": "someone@example.com"})
    bad = c.post("/chart-maps/bnf-dip/scan", headers={"X-User-Email": "someone@example.com"})
    assert bad.status_code == unknown.status_code == 404 and bad.json() == unknown.json()
    assert c.post("/chart-maps/bnf-dip/scan").status_code == 401
    from chart_maps import api as A
    with pytest.raises(Exception) as exc:
        asyncio.run(A.chart_maps_bnf_dip_scan())
    assert getattr(exc.value, "status_code", None) == 404
    # GET: a non-owner == BT.served() byte for byte, no scan key; the owner gets EXACTLY BLOCK_KEYS
    # RE-PINNED 2026-12-30: the ROUTE also carries `rvol` beside the rows (rvol_obs.serve.attach); everything else is
    # still BT.served() byte for byte, and BT.served() itself has no such key.
    pub = c.get("/chart-maps/bnf-dip", headers={"X-User-Email": "someone@example.com"})
    anon = c.get("/chart-maps/bnf-dip")
    want = _jsonable(BT.served())
    assert "rvol" not in BT.served() and "rvol" in pub.json() and "rvol" in anon.json()

    def _no_rvol(body):
        return {k: v for k, v in body.items() if k != "rvol"}
    assert _no_rvol(pub.json()) == want == _no_rvol(anon.json()) and "scan" not in pub.json()
    direct = asyncio.run(A.chart_maps_bnf_dip())
    assert "scan" not in json.loads(direct.body)
    own = c.get("/chart-maps/bnf-dip", headers={"X-User-Email": OWNER}).json()
    assert tuple(own["scan"]) == S.BLOCK_KEYS
    assert {k: v for k, v in own.items() if k not in ("scan", "rvol")} == want


def test_S10_NaN_scrub_still_holds_for_the_owner(monkeypatch, clock):
    _owner(monkeypatch)
    _setup(monkeypatch)
    _sync(monkeypatch)
    real = BT.view

    def _nan_view(entry):
        out = real(entry)
        out["rows"][0]["close"] = float("nan")
        out["rows"][0]["reward_risk"] = float("inf")
        return out
    monkeypatch.setattr(BT, "view", _nan_view)
    r = _client().get("/chart-maps/bnf-dip", headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and "NaN" not in r.text and "Infinity" not in r.text
    assert r.json()["rows"][0]["close"] is None and "scan" in r.json()


def test_S11_NEGATIVE_never_raises(monkeypatch, clock):
    _setup(monkeypatch)
    _sync(monkeypatch)

    def _boom(**k):
        raise RuntimeError("state down")
    monkeypatch.setattr(BT, "scan_state", _boom)
    a = S.request(now=NOW)
    assert tuple(a) == S.RESPONSE_KEYS and a["state"] == "refused"
    assert a["text"] == "\U0001F504 the scan could not start — the table shows the last build"
    assert a["poll_sec"] is None and a["change"] is None
    out = S.served(owner=True, now=NOW)
    assert out["status"] == "ready" and "scan" not in out


# ---------------------------------------------------------------------------
# S12. guards on bnf_dip_scan.py (and the probe)
# ---------------------------------------------------------------------------
def _number_tokens(src):
    return [t.string for t in tokenize.generate_tokens(io.StringIO(src).readline) if t.type == tokenize.NUMBER]


def test_S12_guards_on_the_scan_module():
    src = SRC.read_text(encoding="utf-8")
    tree = ast.parse(src)
    gg = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("chart_maps.gajjala"):
            gg.append((node.module, [a.name for a in node.names]))
        if isinstance(node, ast.Import):
            assert not any(a.name.startswith("chart_maps.gajjala") for a in node.names)
    assert gg == [("chart_maps.gajjala", ["constants"])]
    assert {m.group(1) for m in re.finditer(r"\bGC\.([A-Za-z_]\w*)", src)} == {"ON_DEMAND_REUSE_SEC"}
    assert set(_number_tokens(src)) <= {"0", "0.0", "1", "60"}, sorted(set(_number_tokens(src)))
    assert src.count("load_latest_shared") == 0
    import tests.test_key_levels as TKL
    assert not TKL._IMPORT_RE.search(src)
    assert set(_violations(src)) == {"chart_maps.gajjala", "chart_maps.gajjala.constants"}
    low = src.lower()
    for w in WORDS:
        assert w not in low, w
    from chart_maps.gajjala import tab as GT
    assert S.SCAN_LABEL == GT.RESCAN_LABEL
    # the probe: read-only, no shared-parse call, no key_levels import statement
    psrc = PROBE.read_text(encoding="utf-8")
    assert psrc.count("load_latest_shared") == 0 and not TKL._IMPORT_RE.search(psrc)
    assert "refused_window" in psrc


def test_S12_NEGATIVE_the_number_scan_catches_a_typed_number():
    assert "45" in _number_tokens("x = 45\n") and "60" not in _number_tokens('x = "60 s"\n')


def test_S12_served_strings_carry_no_banned_word(monkeypatch, clock):
    cases = _fixture_cases(monkeypatch, clock)
    text = " ".join(_strings(cases)).lower()
    for w in WORDS:
        assert w not in text, w
    assert BANNED not in text


# ---------------------------------------------------------------------------
# S13. _warm returns True / False; _warm_started set then cleared
# ---------------------------------------------------------------------------
def test_S13_warm_returns_and_clears(monkeypatch, clock):
    _setup(monkeypatch)
    pending = _pending(monkeypatch)
    key = (SESSION.isoformat(), "k1")
    assert BT._warm(key, SESSION) is True
    assert BT._warm_started == {key: T0} and BT._warm(key, SESSION) is False and len(pending) == 1
    pending[0]()
    assert BT._warm_started == {} and BT._warming == set() and key in BT._memo

    def _boom(session, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(BT, "build", _boom)
    assert BT._warm(key, SESSION) is True and key in BT._warm_started
    pending[1]()
    assert BT._warm_started == {} and BT._warming == set() and key in BT._failures


# ---------------------------------------------------------------------------
# S14. JSON-safe; the fixture on a frozen clock
# ---------------------------------------------------------------------------
def _fixture_cases(monkeypatch, clock):
    """Every get.* / post.* case, each the full served JSON, on the frozen clock (T0 = 11:00 ET, NOW = 12:00 ET)."""
    reuse = S.reuse_sec()
    get, post = {}, {}
    _setup(monkeypatch)
    pending = _pending(monkeypatch)
    get["warming"] = S.served(owner=True, now=NOW)
    pending.pop()()
    clock.t = T0 + 10
    get["idle_first"] = S.served(owner=True, now=NOW)
    clock.t = T0 + reuse * 2
    post["started"] = S.request(now=NOW)
    get["scanning"] = S.served(owner=True, now=NOW)
    post["waiting"] = S.request(now=NOW)
    pending.pop()()
    clock.t += 10
    get["idle_same"] = S.served(owner=True, now=NOW)
    post["reused"] = S.request(now=NOW)
    clock.t += reuse * 2
    v2 = _frames_v1()
    v2["B"] = _flat_frame()
    v2["C"] = _dip_frame(dev=-0.27)
    v2["D"] = _dip_frame(dev=-0.40)
    _patch_sources(monkeypatch, _scan(list(v2)), v2)
    S.request(now=NOW)
    pending.pop()()
    get["idle_moved"] = S.served(owner=True, now=NOW)
    clock.t += reuse * 2

    def _boom(session, **k):
        raise RuntimeError("frames down")
    monkeypatch.setattr(BT, "build", _boom)
    S.request(now=NOW)
    pending.pop()()
    get["failed"] = S.served(owner=True, now=NOW)
    post["refused"] = S.request(now=NOW)
    return _jsonable({"get": get, "post": post})


def test_S14_json_safe_and_the_fixture(monkeypatch, clock):
    got = _fixture_cases(monkeypatch, clock)
    json.dumps(got, allow_nan=False)
    assert set(got["get"]) == {"idle_first", "idle_same", "idle_moved", "scanning", "failed", "warming"}
    assert set(got["post"]) == {"started", "waiting", "reused", "refused"}
    assert [got["post"][k]["state"] for k in ("started", "waiting", "reused", "refused")] == \
        ["started", "waiting", "reused", "refused"]
    assert {k: got["get"][k]["scan"]["state"] for k in got["get"]} == {
        "warming": "scanning", "idle_first": "idle", "scanning": "scanning", "idle_same": "idle",
        "idle_moved": "idle", "failed": "failed"}
    assert [got["get"][k]["scan"]["change"] for k in ("idle_first", "idle_same", "idle_moved")] == \
        ["first", "same", "moved"]
    assert got["get"]["warming"]["status"] == "warming" and got["post"]["reused"]["change"] == "same"
    for blk in (g["scan"] for g in got["get"].values()):
        assert tuple(blk) == S.BLOCK_KEYS
    for a in got["post"].values():
        assert tuple(a) == S.RESPONSE_KEYS
    if os.environ.get("BNF_SCAN_FIXTURE_WRITE") == "1":
        FIXTURE.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert got == json.loads(FIXTURE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# S15. the change clause
# ---------------------------------------------------------------------------
def _first_then_rebuild(monkeypatch, clock, frames2=None, key2=None):
    k = _setup(monkeypatch)
    names = _sync(monkeypatch)
    S.request(now=NOW)
    first_at = clock.t
    clock.t = T0 + S.reuse_sec() + 1
    if frames2 is not None:
        _patch_sources(monkeypatch, _scan(list(frames2)), frames2)
    if key2 is not None:
        k["k"] = key2
    assert S.request(now=NOW)["state"] == "started"
    return first_at, names


def test_S15a_same_key_same_frames_says_no_change(monkeypatch, clock):
    first_at, _ = _first_then_rebuild(monkeypatch, clock)
    blk = S.block(now=NOW)
    clause = f"no change — the same 3 rows as the build at {_when(first_at)}"
    assert blk["change"] == "same" and blk["text"].endswith(clause)
    assert blk["text"] == f"\U0001F504 built {_when(clock.t)} · {BT.reads_text(now=NOW)} · {clause}"
    clock.t += 1
    r = S.request(now=NOW)
    assert r["state"] == "reused" and r["change"] == "same" and r["text"].endswith(clause)


def test_S15b_one_in_one_out_one_changed(monkeypatch, clock):
    v2 = _frames_v1()
    v2["B"] = _flat_frame()                     # leaves
    v2["C"] = _dip_frame(dev=-0.27)             # re-prices
    v2["D"] = _dip_frame(dev=-0.40)             # enters
    first_at, _ = _first_then_rebuild(monkeypatch, clock, frames2=v2)
    blk = S.block(now=NOW)
    assert blk["change"] == "moved"
    assert blk["text"].endswith(f"1 in, 1 out, 1 changed — against the build at {_when(first_at)}")
    d = BT._memo[(SESSION.isoformat(), "k1")]["delta"]
    assert (d["added"], d["removed"], d["changed"], d["held_changed"]) == (["D"], ["B"], ["C"], 0)


def test_S15c_rows_equal_a_not_read_name_changes(monkeypatch, clock):
    k = _setup(monkeypatch, extra=["X"])           # X: no cached bars -> held out
    _sync(monkeypatch)
    S.request(now=NOW)
    first_at = clock.t
    clock.t = T0 + S.reuse_sec() + 1
    v2 = dict(_frames_v1(), X=_flat_frame())       # X now reads ok (flat: not a row)
    _patch_sources(monkeypatch, _scan(list(v2)), v2)
    assert k["k"] == "k1" and S.request(now=NOW)["state"] == "started"
    blk = S.block(now=NOW)
    assert blk["change"] == "moved"
    assert blk["text"].endswith(f"the same 3 rows · 1 not-read changed — against the build at {_when(first_at)}")


def test_S15d_a_new_scan_with_equal_rows(monkeypatch, clock):
    first_at, _ = _first_then_rebuild(monkeypatch, clock, key2="k2")
    blk = S.block(now=NOW)
    assert blk["change"] == "same"
    assert blk["text"].endswith(f"no change — the same 3 rows as the build at {_when(first_at)} (the scan before)")


def test_S15e_first_build_and_first_after_the_roll(monkeypatch, clock):
    _setup(monkeypatch)
    _sync(monkeypatch)
    S.request(now=NOW)
    blk = S.block(now=NOW)
    assert blk["change"] == "first" and blk["text"].endswith(
        "first build for these closes — nothing to compare with")
    later = datetime(2026, 12, 10, 20, 30, tzinfo=KL.ET)
    clock.t = later.timestamp()
    assert S.request(now=later)["state"] == "started"
    blk = S.block(now=later)
    assert blk["change"] == "first" and "no change" not in blk["text"]


def test_S15_NEGATIVE_nan_field_in_both_builds_is_still_same(monkeypatch, clock):
    row = {"symbol": "A", "close": float("nan"), "section": "watch"}
    a = {"built_ts": 1.0, "scan_key": "k1", "rows": [dict(row)], "held": []}
    b = {"built_ts": 2.0, "scan_key": "k1", "rows": [dict(row)], "held": []}
    d = BT._delta(a, b)
    assert d["changed"] == [] and d["added"] == [] and d["removed"] == [] and d["held_changed"] == 0
    assert BT._delta(None, b) is None
    _setup(monkeypatch)
    _sync(monkeypatch)
    monkeypatch.setattr(BT, "build", lambda session, **k: {
        "built_ts": clock.t, "session_iso": session.isoformat(), "scan_key": None, "scan_meta": {}, "reads": [],
        "held": [], "rows": [dict(row)]})
    S.request(now=NOW)
    clock.t += S.reuse_sec()
    S.request(now=NOW)
    blk = S.block(now=NOW)
    assert blk["change"] == "same" and "the same 1 row as the build at" in blk["text"]


def test_S15_NEGATIVE_a_delta_fault_still_stores_the_build(monkeypatch, clock):
    _setup(monkeypatch)
    _sync(monkeypatch)

    def _boom(prev, entry):
        raise ValueError("delta down")
    monkeypatch.setattr(BT, "_delta", _boom)
    assert S.request(now=NOW)["state"] == "started"
    entry = BT._memo[(SESSION.isoformat(), "k1")]
    assert "delta" not in entry
    blk = S.block(now=NOW)
    assert blk["change"] is None and blk["state"] == "idle"
    assert blk["text"] == f"\U0001F504 built {_when(clock.t)} · {BT.reads_text(now=NOW)}"
    clock.t += 1
    r = S.request(now=NOW)
    assert r["state"] == "reused" and r["change"] is None and r["text"].endswith(BT.reads_text(now=NOW))
    # the view never reads `delta`
    with_d = dict(entry, delta={"rows": 1, "added": ["Z"]})
    assert json.dumps(BT.view(entry), sort_keys=True) == json.dumps(BT.view(with_d), sort_keys=True)


# ---------------------------------------------------------------------------
# S16. one build per scan; a tap never stacks; the late older-scan guard
# ---------------------------------------------------------------------------
def test_S16_a_tap_joins_any_build_of_the_session(monkeypatch, clock):
    k = _setup(monkeypatch)
    pending = _pending(monkeypatch)
    assert S.request(now=NOW)["state"] == "started"
    k["k"] = "k2"
    a = S.request(now=NOW)
    assert a["state"] == "waiting" and len(pending) == 1


def test_S16_critic_order_k2_then_k1(monkeypatch, clock):
    k = _setup(monkeypatch)
    pending = _pending(monkeypatch)
    sess = SESSION.isoformat()
    assert BT.rebuild(now=NOW) is True                   # the tap: k1
    k["k"] = "k2"                                        # a scan write lands
    BT.served(now=NOW)                                   # the chain's poll GET starts k2
    assert len(pending) == 2
    clock.t += 5
    pending[1]()                                         # k2 lands first
    clock.t += 5
    pending[0]()                                         # the tap's older-scan build lands late -> dropped
    assert list(BT._memo) == [(sess, "k2")]
    p = BT.served(now=NOW)
    assert p["stale_scan"] is False and len(pending) == 2


def test_S16_NEGATIVE_k1_then_k2_and_no_current_entry(monkeypatch, clock):
    k = _setup(monkeypatch)
    pending = _pending(monkeypatch)
    sess = SESSION.isoformat()
    BT.rebuild(now=NOW)
    k["k"] = "k2"
    BT.served(now=NOW)
    pending[0]()                                         # k1 lands first: no k2 entry yet -> stored
    assert list(BT._memo) == [(sess, "k1")]
    pending[1]()
    assert list(BT._memo) == [(sess, "k2")]
    # _store without current_scan behaves as before: an older scan replaces the newer
    with BT._lock:
        assert BT._store((sess, "k0"), {"built_ts": 1.0, "rows": [], "held": []}) is True
    assert list(BT._memo) == [(sess, "k0")]
    with BT._lock:
        assert BT._store((sess, "k9"), {"built_ts": 2.0}, current_scan="k0") is False
        assert BT._store((sess, "k9"), {"built_ts": 2.0}, current_scan="k7") is True


# ---------------------------------------------------------------------------
# S17. the log line only for a stored build
# ---------------------------------------------------------------------------
def _built_lines(caplog):
    return [r for r in caplog.records if r.name == "chart_maps.bnf_dip_tab" and "built" in r.getMessage()
            and "dropped" not in r.getMessage()]


def test_S17_log_only_for_a_stored_build(monkeypatch, clock, caplog):
    caplog.set_level(logging.INFO, logger="chart_maps.bnf_dip_tab")
    k = _setup(monkeypatch)
    pending = _pending(monkeypatch)
    BT.rebuild(now=NOW)
    pending[0]()
    assert len(_built_lines(caplog)) == 1
    assert re.search(r"built 2026-12-10 in \d+\.\d s \(\d+ names, 3 rows\)", _built_lines(caplog)[0].getMessage())
    caplog.clear()
    # dropped by the S16 guard
    BT.rebuild(now=NOW)
    k["k"] = "k2"
    BT.served(now=NOW)
    pending[2]()
    caplog.clear()
    pending[1]()
    assert _built_lines(caplog) == [] and any("older scan" in r.getMessage() for r in caplog.records)
    # dropped as an older session
    caplog.clear()
    BT._warm(("2026-12-09", "k2"), date(2026, 12, 9))
    pending[3]()
    assert _built_lines(caplog) == [] and any("dropped a late 2026-12-09" in r.getMessage() for r in caplog.records)


# ---------------------------------------------------------------------------
# S18. fold line 5 is built from the constants; S19. every block has a stalled line
# ---------------------------------------------------------------------------
def test_S18_fold_lines_from_the_constants(monkeypatch, clock):
    fold = S.fold_lines()
    assert len(fold) == 5 and fold[1] == BT.closed_bars_line()
    assert fold[4] == (f"Without a tap the table is rebuilt when this tab is opened after the {ROLL} "
                       f"roll, or once its build is over {BT.MEMO_TTL_SEC // 60} minutes old.")
    monkeypatch.setattr(KL, "ROLL_AT", dtime(21, 15))
    monkeypatch.setattr(BT, "MEMO_TTL_SEC", 7 * 60)
    moved = S.fold_lines()
    assert "after the 21:15 ET roll" in moved[4] and "over 7 minutes old" in moved[4]
    assert "21:15 ET" in moved[1] and "21:15 ET roll" in moved[2]
    monkeypatch.setattr(GC, "ON_DEMAND_REUSE_SEC", 90)
    assert "A build under 90 s old is not re-run." in S.fold_lines()[3]


def test_S18_NEGATIVE_no_served_string_says_by_itself(monkeypatch, clock):
    cases = _fixture_cases(monkeypatch, clock)
    assert "by itself" not in " ".join(_strings(cases))
    assert "by itself" not in SRC.read_text(encoding="utf-8")


def test_S19_every_block_carries_a_stalled_line(monkeypatch, clock):
    blocks = [g["scan"] for g in _fixture_cases(monkeypatch, clock)["get"].values()]
    for k in ("_memo", "_failures", "_warming", "_warm_started"):
        getattr(BT, k).clear()
    _sync(monkeypatch)

    def _boom(session, **kw):
        raise RuntimeError("frames down")
    monkeypatch.setattr(BT, "build", _boom)
    err = S.served(owner=True, now=NOW)
    assert err["status"] == "error"
    blocks.append(err["scan"])
    assert {b["state"] for b in blocks} == {"idle", "scanning", "failed"}
    for b in blocks:
        assert isinstance(b["stalled"], str) and b["stalled"].strip() and not re.search(r"\d", b["stalled"])
        assert b["stalled"] == S.STALLED_TEXT and b["fault"] == S.FAULT_TEXT


# ---------------------------------------------------------------------------
# the probe's run() on synthetic sources (no Mongo): started -> reused -> forced build says `same`
# ---------------------------------------------------------------------------
def test_probe_run_on_synthetic_sources(monkeypatch):
    from scripts import bnf_dip_scan_probe as P
    _setup(monkeypatch)
    monkeypatch.setattr(S, "poll_sec", lambda: 0)
    summary, served_owner, answers = P.run(NOW, with_lag=True)
    assert summary["answers"] == {"first": "started", "second": "reused", "forced_started": True}
    assert summary["change"]["after_first"] == "first" and summary["change"]["after_forced"] == "same"
    assert "no change — the same 3 rows" in summary["change"]["forced_text"]
    assert len(summary["builds"]) == 2 and all(b["rows"] == 3 for b in summary["builds"])
    assert summary["closed_bars"]["rows_dated_the_session"] == 0 and summary["closed_bars"]["line_names_todays_bar"]
    assert set(summary["lag"]) == {"idle", "beside_build"} and tuple(served_owner["scan"]) == S.BLOCK_KEYS
    assert BT.build.__name__ == "build" and BT._frames_source is not None
    json.dumps(summary, allow_nan=False)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def test_helpers_when_stamp_rows():
    ts = datetime(2026, 12, 10, 9, 5, 7, tzinfo=KL.ET).timestamp()
    assert BT.when_text(ts, now=NOW) == "09:05:07 ET"
    assert BT.when_text(ts, now=datetime(2026, 12, 11, 1, 0, tzinfo=KL.ET)) == "2026-12-10 09:05:07 ET"
    assert BT.when_text(None, now=NOW) is None and BT.stamp_iso(None) is None
    assert BT.stamp_iso(ts) == "2026-12-10T09:05:07-05:00"
    assert S._rows_words(0) == "no rows" and S._rows_words(1) == "1 row" and S._rows_words(1200) == "1,200 rows"
    assert S.change_text({"rows": 2}, built=False, now=NOW) == (None, None)
