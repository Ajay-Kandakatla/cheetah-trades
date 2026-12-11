"""🏷 GG tape tags — cost-probe audit fixes to the cron child (runner.py, 2026-12-10). INFO ONLY.

3. `errors` {refused, ssl, timeout, other}: faults.error split by the exception class of the failed pull. The house fetch
   (tape.fetch_trades → massive_pages._pull_window) swallows the exception into a window status, so a pull that
   RETURNED a failure is "other"; a class is read only from an exception the runner itself sees.
4. state "degraded": names > 0, no hop advanced, every name ended the pass on a fault.
5. GG_TAPE_TAGS_WORKERS (measurement only): an int in [1, C.WORKERS] LOWERS the hops in flight; anything else → C.WORKERS.

Hermetic: reuses the be-pass file's in-memory Mongo, fakes and autouse fixture (no Mongo, no fetch, no spawn). NEGATIVES
marked.
"""
from __future__ import annotations

import socket
import ssl
from concurrent.futures import ThreadPoolExecutor

import pytest

from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import runner as R
from chart_maps.gg_tags import serve as SV
from tests.test_gg_tags_pass_2026_12_10 import (  # noqa: F401 — _hermetic is the autouse fixture
    SISO, ST, FakeDB, FakeTR, Readers, _hermetic, _SUM_RAISE_PRICE, deps_of, et, minutes, tdoc)
from tests.test_gg_tags_serve_2026_12_10 import (  # noqa: F401 — install / _switch_on are fixtures
    DB, NOW_LIVE, _switch_on, install, live_docs, live_pass)


class RaisingTR(FakeTR):
    """FakeTR whose pull RAISES the given exception for a name (the runner's own fence sees the class)."""

    def __init__(self, prints=None, faults=None, raises=None):
        super().__init__(prints, faults)
        self.raises = raises or {}

    def pull(self, sym, day, start_m, end_m, *, fine=False, fetch=None):
        if sym in self.raises:
            with self.lock:
                self.calls.append((sym, start_m, end_m, fine))
            raise self.raises[sym]
        return super().pull(sym, day, start_m, end_m, fine=fine, fetch=fetch)


def _at(db, sym, cursor):
    db[C.COLL].docs[ST.key(SISO, sym)] = {"_id": ST.key(SISO, sym), "symbol": sym, "session": SISO, "cursor": cursor,
                                          "carry": None, "b": {}, "bursts": [], "fails": {"n": 0, "last_why": None}}


def _chained(outer, *inner):
    e = outer
    for nxt in inner:
        e.__cause__ = nxt
        e = nxt
    return outer


# ── 5. GG_TAPE_TAGS_WORKERS ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw,want", [(None, "cap"), ("1", 1), ("99", "cap"), ("x", "cap")])
def test_workers_env_spec_cases(monkeypatch, raw, want):
    if raw is None:
        monkeypatch.delenv(R.ENV_WORKERS, raising=False)
    else:
        monkeypatch.setenv(R.ENV_WORKERS, raw)
    assert R.workers() == (C.WORKERS if want == "cap" else want)


@pytest.mark.parametrize("raw", ["0", "-2", "", "  ", "2.5", "1e1", "nan", str(C.WORKERS + 1)])
def test_NEGATIVE_workers_env_never_raises_never_goes_above_the_cap_or_below_one(monkeypatch, raw):
    monkeypatch.setenv(R.ENV_WORKERS, raw)
    assert R.workers() == C.WORKERS


def test_workers_env_lowers_inside_the_cap_and_trims_spaces(monkeypatch):
    monkeypatch.setattr(C, "WORKERS", 3)
    monkeypatch.setenv(R.ENV_WORKERS, " 2 ")
    assert R.workers() == 2
    monkeypatch.setenv(R.ENV_WORKERS, "3")
    assert R.workers() == 3
    monkeypatch.setenv(R.ENV_WORKERS, "4")                      # NEGATIVE: it can only LOWER
    assert R.workers() == 3


def _record_pool(monkeypatch) -> list:
    seen: list = []

    class Pool(ThreadPoolExecutor):
        def __init__(self, max_workers=None, *a, **k):
            seen.append(max_workers)
            super().__init__(max_workers, *a, **k)
    monkeypatch.setattr(R, "ThreadPoolExecutor", Pool)
    return seen


def test_the_pass_reads_the_env_at_pass_start_and_sizes_its_pool(monkeypatch):
    seen = _record_pool(monkeypatch)
    db, rd = FakeDB(), Readers(watch=["AAA", "BBB"])
    tr = FakeTR({"AAA": minutes(2.0), "BBB": minutes(3.0)})
    monkeypatch.delenv(R.ENV_WORKERS, raising=False)
    out1 = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    monkeypatch.setenv(R.ENV_WORKERS, "1")
    out2 = R.run_pass(et(10, 10), db=db, deps=deps_of(rd, tr))
    monkeypatch.setenv(R.ENV_WORKERS, "99")
    out3 = R.run_pass(et(10, 15), db=db, deps=deps_of(rd, tr))
    assert seen == [C.WORKERS, 1, C.WORKERS]
    assert [o["state"] for o in (out1, out2, out3)] == ["ok", "ok", "ok"]
    assert tdoc(db, "AAA")["cursor"] == tdoc(db, "BBB")["cursor"] == "10:10"   # same result at any worker count


def test_NEGATIVE_the_house_fetch_takes_no_workers_arg_so_nothing_is_passed_through():
    import inspect
    from orderflow import tape as TP
    assert "workers" not in inspect.signature(TP.fetch_trades).parameters


# ── 3. errors by class ───────────────────────────────────────────────────────────────────────────────────────────────
def _requests_refused():
    import requests
    import urllib3
    nce = urllib3.exceptions.NewConnectionError(None, "Failed to establish a new connection")
    nce.__cause__ = ConnectionRefusedError(61, "Connection refused")
    return requests.exceptions.ConnectionError(urllib3.exceptions.MaxRetryError(None, "/v3/trades/X", reason=nce))


def _requests_dns_failure():
    import requests
    import urllib3
    nce = urllib3.exceptions.NewConnectionError(None, "Failed to resolve")
    nce.__cause__ = socket.gaierror(8, "nodename nor servname provided")
    return requests.exceptions.ConnectionError(urllib3.exceptions.MaxRetryError(None, "/v3/trades/X", reason=nce))


def _requests_cls(name):
    import requests
    return getattr(requests.exceptions, name)("boom")


@pytest.mark.parametrize("make,want", [
    (lambda: ConnectionRefusedError(61, "Connection refused"), "refused"),
    (_requests_refused, "refused"),
    (lambda: ssl.SSLEOFError(8, "EOF occurred in violation of protocol"), "ssl"),
    (lambda: _requests_cls("SSLError"), "ssl"),
    (lambda: _chained(RuntimeError("wrapped"), ssl.SSLEOFError(8, "EOF")), "ssl"),
    (lambda: socket.timeout("timed out"), "timeout"),
    (lambda: TimeoutError("timed out"), "timeout"),
    (lambda: _requests_cls("ConnectTimeout"), "timeout"),
    (lambda: _requests_cls("ReadTimeout"), "timeout"),
])
def test_err_class_maps_the_three_connection_failures(make, want):
    assert R.err_class(make()) == want


@pytest.mark.parametrize("make", [
    lambda: ValueError("x"), lambda: KeyError("k"), lambda: RuntimeError("timeout refused ssl"),
    lambda: _requests_cls("ConnectionError"), lambda: _requests_cls("HTTPError"), lambda: None, lambda: "error",
    lambda: ConnectionResetError(54, "reset"), _requests_dns_failure,
])
def test_NEGATIVE_err_class_is_other_for_anything_else_and_never_reads_the_message(make):
    assert R.err_class(make()) == "other"


def test_NEGATIVE_err_class_survives_a_cyclic_chain():
    a, b = RuntimeError("a"), RuntimeError("b")
    a.__cause__, b.__cause__ = b, a
    assert R.err_class(a) == "other"


def test_pass_counts_errors_by_class_and_they_sum_to_faults_error():
    names = ["REF", "SSL", "TMO", "RET", "ODD", "OKK"]
    db, rd = FakeDB(), Readers(watch=names)
    for s in names:
        _at(db, s, "09:55")
    tr = RaisingTR({"OKK": minutes(2.0)},
                   faults={("RET", 1): "error", ("ODD", 1): "weird_word"},
                   raises={"REF": ConnectionRefusedError(61, "refused"), "SSL": ssl.SSLEOFError(8, "EOF"),
                           "TMO": socket.timeout("timed out")})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out["errors"] == {"refused": 1, "ssl": 1, "timeout": 1, "other": 2}
    assert out["faults"]["error"] == 5 == sum(out["errors"].values())
    assert out["state"] == "ok"                                  # OKK advanced
    p = db[C.COLL_STATE].docs[C.PASS_DOC_ID]
    assert p["errors"] == out["errors"] and tuple(p["errors"]) == R.ERROR_KEYS
    assert tdoc(db, "REF")["fails"]["last_why"] == "error"       # the stored fault word is unchanged


def test_NEGATIVE_rate_limited_truncated_bad_lost_never_count_as_an_error_class():
    db, rd = FakeDB(), Readers(watch=["RL", "TR", "BAD"])
    for s in ("RL", "TR", "BAD"):
        _at(db, s, "09:55")
    tr = FakeTR({"BAD": minutes(_SUM_RAISE_PRICE, start=(9, 55))},
                faults={("RL", 1): "rate_limited", ("TR", 1): "truncated"})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert (out["faults"]["rate_limited"], out["faults"]["truncated"], out["faults"]["bad"]) == (1, 1, 1)
    assert out["faults"]["error"] == 0 and out["errors"] == {k: 0 for k in R.ERROR_KEYS}
    assert set(R.FAULT_KEYS) == {"rate_limited", "truncated", "error", "bad", "lost"}    # served words unchanged


def test_a_sum_or_read_raising_is_classed_from_its_own_exception(monkeypatch):
    db, rd = FakeDB(), Readers(watch=["SUM", "RD"])
    _at(db, "SUM", "09:55")
    _at(db, "RD", "09:55")
    tr = FakeTR({"SUM": minutes(2.0), "RD": minutes(3.0)})
    real_sum, real_read = tr.sum_hop, tr.read_of

    def sum_hop(trades, carry, day):
        if trades and trades[0][1] == 2.0:
            raise TimeoutError("slow")
        return real_sum(trades, carry, day)

    def read_of(sym, doc, as_of_m):
        if sym == "RD":
            raise KeyError("x")
        return real_read(sym, doc, as_of_m)
    tr.sum_hop, tr.read_of = sum_hop, read_of
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out["faults"]["error"] == 2 and out["errors"] == {"refused": 0, "ssl": 0, "timeout": 1, "other": 1}
    assert out["state"] == "degraded"


# ── 4. state "degraded" ──────────────────────────────────────────────────────────────────────────────────────────────
def test_every_name_faulted_and_no_hop_advanced_is_degraded_not_ok():
    db, rd = FakeDB(), Readers(watch=["AAA", "BBB", "CCC"])
    tr = RaisingTR({s: minutes(2.0) for s in ("AAA", "BBB", "CCC")},
                   faults={("AAA", 1): "rate_limited", ("BBB", 1): "error"},
                   raises={"CCC": ConnectionRefusedError(61, "refused")})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out["state"] == "degraded"
    assert out["hops"] == 3 and out["behind"] == 3 and out["prints"] == 0
    assert db[C.COLL_STATE].docs[C.PASS_DOC_ID]["state"] == "degraded"


def test_NEGATIVE_a_name_that_advanced_before_its_fault_keeps_the_pass_ok():
    db, rd = FakeDB(), Readers(watch=["AAA"])
    tr = FakeTR({"AAA": minutes(2.0)}, faults={("AAA", 2): "rate_limited"})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out["faults"]["rate_limited"] == 1 and out["hops"] == 2 and out["state"] == "ok"


def test_NEGATIVE_one_name_advancing_keeps_the_pass_ok():
    db, rd = FakeDB(), Readers(watch=["AAA", "BBB"])
    tr = FakeTR({"AAA": minutes(2.0), "BBB": minutes(2.0)}, faults={("AAA", 1): "rate_limited"})
    assert R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))["state"] == "ok"


def test_NEGATIVE_a_name_already_at_the_target_did_not_fault_so_the_pass_is_ok():
    db, rd = FakeDB(), Readers(watch=["AAA", "DONE"])
    _at(db, "AAA", "09:55")
    _at(db, "DONE", "10:00")
    tr = FakeTR({"AAA": minutes(2.0)}, faults={("AAA", 1): "error"})
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr))
    assert out["hops"] == 1 and out["faults"]["error"] == 1 and out["state"] == "ok"


def test_NEGATIVE_no_names_is_ok_not_degraded():
    db, rd = FakeDB(), Readers(watch=[])
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakeTR()))
    assert out["names"] == 0 and out["state"] == "ok"


def test_NEGATIVE_budget_before_any_hop_stays_budget(monkeypatch):
    monkeypatch.setattr(C, "WORKERS", 1)
    db, rd = FakeDB(), Readers(watch=["AAA", "BBB"])
    _at(db, "AAA", "09:55")
    _at(db, "BBB", "09:55")
    from tests.test_gg_tags_pass_2026_12_10 import Clock
    clock = Clock()
    tr = FakeTR({"AAA": minutes(2.0), "BBB": minutes(2.0)}, faults={("AAA", 1): "error"})
    tr.on_pull = lambda sym, a, b: setattr(clock, "t", clock.t + C.START_BY_SEC + 1)
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, tr, clock=clock))
    assert out["state"] == "budget" and out["faults"]["error"] == 1


def test_NEGATIVE_a_load_fault_stays_error(monkeypatch):
    db, rd = FakeDB(), Readers(watch=["AAA"])

    def boom(*a, **k):
        raise RuntimeError("mongo down")
    monkeypatch.setattr(R.store, "load", boom)
    out = R.run_pass(et(10, 5), db=db, deps=deps_of(rd, FakeTR({"AAA": minutes(2.0)})))
    assert out["state"] == "error"


def test_serve_treats_a_degraded_pass_like_any_honest_pass(install):
    p = live_pass()
    p.update(state="degraded", errors={"refused": 2, "ssl": 0, "timeout": 1, "other": 0},
             faults={"rate_limited": 1, "truncated": 0, "error": 3, "bad": 0, "lost": 0})
    install(live_docs(), p)
    body = SV.payload("CODX,FAILED", now=NOW_LIVE, db=DB)
    assert body["state"] == "ok" and set(body["rows"]) == {"CODX", "FAILED"}
    assert body["pass"]["faults"] == 4                          # NEGATIVE: the error split is never added twice
    assert "state" not in body["pass"] and "errors" not in body["pass"]   # the FE sees nothing new
    assert body["rows"]["FAILED"]["tape_why"]                    # the per-row reason is what the FE shows
