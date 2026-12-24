"""🔌 Read-only MCP — the three tools as plain functions (BUILD SPEC mcp 2026-12-24 §4.5 / §4.8 `test_mcp_rs_tools`).

Ajay 2026-12-23: "Yes to all lets build it.. Try to reduce external subscriptions for this".

The REAL builders (GT.build / LT.build) over the house board fixtures, read through mcp_rs.db's wrappers from an
in-memory fake database (tests/_mcp_rs_fakes.py). Every negative of proposal §5 step 2 plus the spec's: no
create_index ever; ping down → `unavailable` (never `empty`, builder never called); the `_disabled` latch never read;
`owner` forced False (and any owner / live / today / variant key refused); unsupported subs with zero DB calls (the
sets derived from the constants, C12); Luk 0 cards + 0 counts → `empty` + "possibly failed"; a raise / a Luk fault /
read faults → `fault` / `fault` / `partial`; a refused write → `fault` `write_refused` (C10, also through the
portfolio.store handle); the bad-argument matrix; NaN → null; live keys dropped; the size cap; secret-free logs.
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import datetime

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from mcp_rs import db as D
from mcp_rs import envelope as E
from mcp_rs import tools as T
from tests import _mcp_rs_fakes as F

SECRET = "s3cr3t-pw-test"
CALLS = [("list_setups", {"board": "gajjala", "sub": "bull_flag"}),
         ("list_setups", {"board": "gajjala", "sub": GC.POTENTIAL_SUB}),
         ("list_setups", {"board": "luk", "sub": ""}),
         ("list_setups", {"board": "luk", "sub": LC.LUK_SHORT_SUB}),
         ("get_setup", {"board": "luk", "sub": LC.DEFAULT_SUB, "symbol": "AAA"}),
         ("get_setup", {"board": "gajjala", "sub": GC.DEFAULT_SUB, "symbol": "aaa"}),
         ("source_status", {})]
UNSUPPORTED = ([("gajjala", s) for s in sorted(T.real_subs("gajjala") - set(T.served_subs("gajjala")))]
               + [("luk", s) for s in sorted(T.real_subs("luk") - set(T.served_subs("luk")))])


class ServerSelectionTimeoutError(Exception):
    pass


class Spy:
    def __init__(self, fn=None):
        self.fn, self.calls = fn, []

    def __call__(self, sub, **kw):
        self.calls.append((sub, kw))
        if self.fn is None:
            raise AssertionError("the builder must not be called")
        return self.fn(sub, **kw)


def _gt():
    from chart_maps.gajjala import tab as GT
    return GT.build


def _lt():
    from chart_maps.luk import tab as LT
    return LT.build


@pytest.fixture
def logs(monkeypatch):
    """Every per-call ReadLog the tools create."""
    made = []

    class SpyLog(D.ReadLog):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            if self.cap is None:
                made.append(self)
    monkeypatch.setattr(D, "ReadLog", SpyLog)
    return made


def _ps():
    import sys
    return sys.modules["portfolio.store"]


# ── read-only, every tool ─────────────────────────────────────────────────────────────────────────────────────────
def test_no_create_index_and_no_write_ever_on_every_tool(logs):
    with F.runtime() as (fac, _acc):
        out = [T.call(n, a) for n, a in CALLS]
    assert fac.db.write_calls() == []
    assert logs and all(lg.refused == [] for lg in logs)
    assert [e["status"] for e in out] == ["ok", "empty", "ok", "ok", "ok", "ok", "ok"]
    for e in out:
        json.dumps(e, allow_nan=False)
        assert e["schema_version"] == "2" and e["limits"] == list(E.LIMITS)   # CHANGED 2026-12-24 (SPEC v2 §2: "2")


@pytest.mark.parametrize("name,args", CALLS)
def test_ping_down_is_unavailable_never_empty_and_the_builder_is_never_called(name, args):
    gt, lt = Spy(), Spy()
    fac = F.Factory(db=F.board_db(), ping_error=ServerSelectionTimeoutError("down"))
    with F.runtime(factory=fac, gt_build=gt, lt_build=lt):
        env = T.call(name, args)
    assert env["status"] == "unavailable" and E.is_error(env)
    assert env["error"]["code"] == D.ERR_UNREACHABLE
    assert gt.calls == [] and lt.calls == []
    assert env["data"] is None or env["data"]["mongo_ping"] is False
    assert fac.db.colls == {} or all(not c.read_calls for c in fac.db.colls.values())


def test_the_disabled_latch_is_never_read():
    with F.runtime():
        _ps().__dict__["_disabled"] = True                        # the latch tripped in this process
        assert _ps()._get_db() is None
        env = T.list_setups(board="gajjala", sub="bull_flag")
        env2 = T.list_setups(board="luk", sub="")
    assert env["status"] == "ok" and env2["status"] == "ok"
    assert len(env["data"]["cards"]) == 2


# ── owner / live / today forced ───────────────────────────────────────────────────────────────────────────────────
def test_owner_is_false_and_gt_gets_no_live_rows_and_no_today():
    gt, lt = Spy(_gt()), Spy(_lt())
    with F.runtime(gt_build=gt, lt_build=lt):
        envs = [T.call(n, a) for n, a in CALLS]
    assert gt.calls and lt.calls
    for _sub, kw in gt.calls:
        assert kw["owner"] is False and kw["live_rows"] is None and kw["today"] is None
    for _sub, kw in lt.calls:
        assert kw["owner"] is False and kw["gg5_store"] is None
    for e in envs:
        for k, v in F.walk_keys(e):
            if k in ("broker_text", "broker_flags", "day_read"):
                assert v is None, k


@pytest.mark.parametrize("key", ["owner", "live", "today", "variant", "live_rows", "focus", "tf"])
@pytest.mark.parametrize("name,args", [("list_setups", {"board": "gajjala", "sub": "bull_flag"}),
                                       ("get_setup", {"board": "luk", "sub": "", "symbol": "AAA"}),
                                       ("source_status", {})])
def test_NEGATIVE_owner_live_today_variant_keys_are_bad_arguments_with_zero_db_calls(key, name, args):
    with F.runtime() as (fac, _acc):
        env = T.call(name, dict(args, **{key: True}))
    assert env["status"] == "bad_argument" and env["error"]["code"] == "unknown_key" and E.is_error(env)
    assert fac.made == []


# ── subs ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_served_subs_are_the_constants():
    assert T.served_subs("gajjala") == tuple(GC.SETUPS) + (GC.POTENTIAL_SUB,)
    # CHANGED 2026-12-24 (SPEC v2 §3.3: "luk/track_record served"); T.LUK_TRACK_SUB == LT.TRACK_SUB is pinned in
    # tests/test_mcp_ctx_core_2026_12_24.py
    assert T.served_subs("luk") == tuple(LC.SETUPS) + (LC.LUK_SHORT_SUB, T.LUK_TRACK_SUB)
    assert T.real_subs("gajjala") == frozenset({k for k, _e, _l in GC.SUBS} | {GC.PAST_APLUS_SUB, GC.STOCKFESSOR_SUB})
    assert T.real_subs("luk") == frozenset(k for k, _e, _l in LC.SUBS)


def test_past_aplus_and_stockfessor_are_in_the_unsupported_cases():
    assert ("gajjala", GC.PAST_APLUS_SUB) in UNSUPPORTED and ("gajjala", GC.STOCKFESSOR_SUB) in UNSUPPORTED
    assert len(UNSUPPORTED) >= 10


@pytest.mark.parametrize("board,sub", UNSUPPORTED)
@pytest.mark.parametrize("tool", ["list_setups", "get_setup"])
def test_NEGATIVE_an_unsupported_sub_has_zero_db_calls_and_no_ping(board, sub, tool):
    args = {"board": board, "sub": sub} if tool == "list_setups" else {"board": board, "sub": sub, "symbol": "AAA"}
    with F.runtime() as (fac, _acc):
        env = T.call(tool, args)
    assert env["status"] == "unsupported_sub" and env["error"]["code"] == "unsupported_sub"
    assert not E.is_error(env)
    assert fac.made == [] and fac.client is None


def _sub_constants(mod) -> list:
    return sorted({v for k, v in vars(mod).items() if k.endswith("_SUB") and isinstance(v, str)})


@pytest.mark.parametrize("board,mod", [("gajjala", GC), ("luk", LC)])
def test_every_sub_constant_is_served_or_unsupported_never_a_bad_argument(board, mod):
    """A *_SUB constant added later that the tool does not know fails HERE, by name."""
    with F.runtime():
        got = {s: T.list_setups(board=board, sub=s)["status"] for s in _sub_constants(mod)}
    assert got and all(st != "bad_argument" for st in got.values()), got
    for s, st in got.items():
        assert st == ("unsupported_sub" if s not in T.served_subs(board) else st)
        if s in T.served_subs(board):
            assert st in ("ok", "empty", "stale", "partial"), (s, st)


def test_an_empty_sub_is_the_boards_default():
    with F.runtime():
        assert T.list_setups(board="gajjala", sub="")["source"]["sub"] == GC.DEFAULT_SUB
        assert T.list_setups(board="luk")["source"]["sub"] == LC.DEFAULT_SUB


# ── the Luk "possibly failed" read ────────────────────────────────────────────────────────────────────────────────
def test_luk_zero_cards_and_zero_counts_is_empty_with_the_possibly_failed_note():
    with F.runtime(db=F.FakeDb()):
        env = T.list_setups(board="luk", sub="")
    assert env["status"] == "empty" and env["data"]["cards"] == []
    assert T.POSSIBLY_FAILED_NOTE in env["notes"]
    assert env["coverage"]["counts_zero_may_mean_unknown"] is True


def test_NEGATIVE_luk_zero_cards_with_counts_is_empty_without_the_note():
    from chart_maps.luk import store as LS
    docs = F.luk_docs()
    docs.pop(LS.READS)
    with F.runtime(db=F.fake_db(docs)):
        env = T.list_setups(board="luk", sub="")
    assert env["status"] == "empty" and T.POSSIBLY_FAILED_NOTE not in env["notes"]
    assert env["coverage"]["counts"]["screened"] > 0


def test_NEGATIVE_gajjala_zero_cards_is_empty_and_never_gets_the_luk_note():
    with F.runtime(db=F.FakeDb()):
        env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["status"] == "empty" and T.POSSIBLY_FAILED_NOTE not in env["notes"]


# ── faults are never empty ────────────────────────────────────────────────────────────────────────────────────────
def _raise(sub, **kw):
    raise ValueError("boom with mongodb://u:" + SECRET + "@h")


def test_a_builder_raise_is_a_fault_never_empty():
    with F.runtime(gt_build=_raise):
        env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["status"] == "fault" and env["error"]["code"] == "builder_error" and E.is_error(env)
    assert "ValueError" in env["error"]["message"] and SECRET not in json.dumps(env)


def test_a_luk_fault_payload_is_a_fault():
    from chart_maps.luk import tab as LT
    with F.runtime(lt_build=lambda sub, **kw: LT.fault_payload(sub)):
        env = T.list_setups(board="luk", sub="")
    assert env["status"] == "fault" and env["error"]["code"] == "board_fault"


def test_read_faults_are_partial_never_empty():
    from chart_maps.luk import store as LS
    with F.runtime(db=F.fake_db(F.luk_docs(), fail_names=(LS.READS,))):
        env = T.list_setups(board="luk", sub="")
    assert env["status"] == "partial" and env["data"]["cards"] == []
    faults = json.loads(env["error"]["message"])
    assert {"coll": LS.READS, "op": "find", "error_class": "RuntimeError"} in faults
    assert "mongo down" not in env["error"]["message"]                # class names only, never the message


def test_get_setup_partial_beats_not_on_board():
    from chart_maps.gajjala import store as GS
    with F.runtime(db=F.fake_db(F.gg_docs(), fail_names=(GS.READS,))):
        env = T.get_setup(board="gajjala", sub="bull_flag", symbol="AAA")
    assert env["status"] == "partial"


def test_a_sub_mismatch_is_a_fault():
    def other(sub, **kw):
        return _gt()(GC.POTENTIAL_SUB, **kw)
    with F.runtime(gt_build=other):
        env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["status"] == "fault" and env["error"]["code"] == "sub_mismatch"


def test_a_build_past_the_wall_timeout_is_a_fault_timeout():
    def slow(sub, **kw):
        time.sleep(0.6)
        return _gt()(sub, **kw)
    with F.runtime(gt_build=slow, timeout=0.1):
        env = T.list_setups(board="gajjala", sub="bull_flag")
        assert env["status"] == "fault" and env["error"]["code"] == "timeout"
        time.sleep(0.8)                                             # the worker lets go of the lock when it ends
        T.runtime().timeout = 25.0
        T.runtime().gt_build = None
        assert T.list_setups(board="gajjala", sub="bull_flag")["status"] == "ok"


def test_a_stale_payload_is_stale():
    def stale(sub, **kw):
        out = _gt()(sub, **kw)
        out["pass"]["stale"] = True
        return out
    with F.runtime(gt_build=stale):
        env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["status"] == "stale" and len(env["data"]["cards"]) == 2


# ── C10: a refused write is a fault ───────────────────────────────────────────────────────────────────────────────
def test_a_swallowed_create_index_is_a_fault_write_refused_never_ok():
    from chart_maps.gajjala import store as GS

    def sneaky(sub, *, store, **kw):
        try:
            store.coll(GS.READS).create_index([("x", 1)])
        except PermissionError:
            pass
        return _gt()(sub, store=store, **kw)
    with F.runtime(gt_build=sneaky) as (fac, _acc):
        env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["status"] == "fault" and env["error"]["code"] == "write_refused"
    assert "create_index" in env["error"]["message"] and fac.db.write_calls() == []
    assert env["data"] is None


def test_a_swallowed_insert_through_the_portfolio_store_handle_is_write_refused():
    def sneaky(sub, **kw):
        from portfolio.store import _get_db
        try:
            _get_db()["portfolio_holdings"].insert_one({"x": 1})
        except PermissionError:
            pass
        return _lt()(sub, **kw)
    with F.runtime(lt_build=sneaky) as (fac, _acc):
        env = T.list_setups(board="luk", sub="")
    assert env["status"] == "fault" and env["error"]["code"] == "write_refused"
    assert "portfolio_holdings" in env["error"]["message"] and fac.db.write_calls() == []


def test_write_refused_beats_read_faults_and_the_next_call_is_clean():
    from chart_maps.gajjala import store as GS

    def both(sub, *, store, **kw):
        try:
            store.coll(GS.SCAN).insert_one({})
        except PermissionError:
            pass
        return _gt()(sub, store=store, **kw)
    with F.runtime(db=F.fake_db(F.gg_docs(), fail_names=(GS.READS,)), gt_build=both):
        env = T.list_setups(board="gajjala", sub="bull_flag")
        T.runtime().gt_build = None
        env2 = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["error"]["code"] == "write_refused"
    assert env2["status"] == "partial"                              # C10: a fresh log, the refusal did not carry


# ── the bad-argument matrix (zero DB calls) ───────────────────────────────────────────────────────────────────────
BAD = [("list_setups", {"board": "gajjala", "limit": "24"}, "bad_type"),
       ("list_setups", {"board": "gajjala", "limit": 24.5}, "bad_type"),
       ("list_setups", {"board": "gajjala", "limit": True}, "bad_type"),
       ("list_setups", {"board": "gajjala", "limit": None}, "bad_type"),
       ("list_setups", {"board": "gajjala", "limit": 0}, "out_of_range"),
       ("list_setups", {"board": "gajjala", "limit": GC.TILE_LIMIT_MAX + 1}, "out_of_range"),
       ("list_setups", {"board": "gajjala", "limit": float("nan")}, "bad_type"),
       ("list_setups", {"board": "x"}, "unknown_board"),
       ("list_setups", {"board": ["luk"]}, "bad_type"),
       ("list_setups", {"board": None}, "bad_type"),
       ("list_setups", {}, "missing_argument"),
       ("list_setups", {"board": "luk", "sub": 5}, "bad_type"),
       ("list_setups", {"board": "luk", "sub": "BULL_FLAG"}, "unknown_sub"),
       ("list_setups", {"board": "luk", "sub": "bull_flag"}, "unknown_sub"),
       ("list_setups", {"board": "gajjala", "sub": "pullback_reversal"}, "unknown_sub"),
       ("list_setups", {"board": "gajjala", "nope": 1}, "unknown_key"),
       ("get_setup", {"board": "luk", "sub": "", "symbol": "aa$"}, "bad_symbol"),
       ("get_setup", {"board": "luk", "sub": "", "symbol": ""}, "bad_symbol"),
       ("get_setup", {"board": "luk", "sub": "", "symbol": "1ABC"}, "bad_symbol"),
       ("get_setup", {"board": "luk", "sub": "", "symbol": "ABCDEFGHIJK"}, "bad_symbol"),
       ("get_setup", {"board": "luk", "sub": "", "symbol": 7}, "bad_type"),
       ("get_setup", {"board": "luk", "sub": ""}, "missing_argument"),
       ("get_setup", {"board": "luk", "sub": "", "symbol": "AAA", "limit": 5}, "unknown_key"),
       ("source_status", {"board": "luk"}, "unknown_key")]


@pytest.mark.parametrize("name,args,code", BAD)
def test_NEGATIVE_bad_arguments_are_coded_with_zero_db_calls(name, args, code):
    gt, lt = Spy(), Spy()
    with F.runtime(gt_build=gt, lt_build=lt) as (fac, _acc):
        env = T.call(name, args)
    assert env["status"] == "bad_argument" and env["error"]["code"] == code and E.is_error(env)
    assert fac.made == [] and gt.calls == [] and lt.calls == []
    json.dumps(env, allow_nan=False)


def test_NEGATIVE_non_dict_arguments_are_a_bad_argument():
    with F.runtime() as (fac, _acc):
        assert T.call("list_setups", ["gajjala"])["status"] == "bad_argument"
    assert fac.made == []


# CHANGED 2026-12-24 (SPEC v2 §2.7 "Past 80: build the full list once and page over it"): `limit` is the PAGE size
# (data.page.limit); the builder gets the full-list ceiling as `limit` and `limit_max`.
@pytest.mark.parametrize("limit,want", [(24.0, 24), (1, 1), (GC.TILE_LIMIT_MAX, GC.TILE_LIMIT_MAX)])
def test_a_whole_float_limit_counts_and_the_edges_pass(limit, want):
    gt = Spy(_gt())
    with F.runtime(gt_build=gt):
        env = T.list_setups(board="gajjala", sub="bull_flag", limit=limit)
    assert env["data"]["page"]["limit"] == want
    assert gt.calls[0][1]["limit"] == T.FULL_LIST_MAX and gt.calls[0][1]["limit_max"] == T.FULL_LIST_MAX


def test_the_default_limit_is_the_constant():
    gt = Spy(_gt())
    with F.runtime(gt_build=gt):
        env = T.list_setups(board="gajjala", sub="bull_flag")
    assert env["data"]["page"]["limit"] == GC.TILE_LIMIT_DEFAULT


def test_the_symbol_is_stripped_and_upper_cased():
    lt = Spy(_lt())
    with F.runtime(lt_build=lt):
        env = T.get_setup(board="luk", sub="", symbol="  aaa ")
    assert env["status"] == "ok" and lt.calls[0][1]["focus"] == "AAA"
    assert lt.calls[0][1]["limit"] == GC.TILE_LIMIT_MAX


# ── get_setup ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_get_setup_present_is_ok_with_the_slim_card_and_the_full_tile():
    # CHANGED 2026-12-24 (SPEC v2 §2.7 / §7 #7): the first reply has no series; the bars follow next_cursor.
    with F.runtime():
        env = T.get_setup(board="gajjala", sub="bull_flag", symbol="AAA")
        nxt = T.get_setup(board="gajjala", sub="bull_flag", symbol="AAA", cursor=env["data"]["page"]["next_cursor"])
    assert env["status"] == "ok"
    card, tile = env["data"]["card"], env["data"]["tile"]
    assert "bars" not in tile and env["data"]["series"]["frames"] == ["bars", "curves", "vol_avg"]
    bars = nxt["data"]["series"]["bars"]
    assert card["symbol"] == "AAA" and card["setup"] == "bull_flag" and card["state"] == "aplus"
    assert card["trigger"] == tile["gajjala"]["trigger"] and card["stop"] == tile["gajjala"]["stop"]
    assert card["last_closed_bar"] == {"t": bars[-1]["t"], "c": bars[-1]["c"], "frame": tile["tf"]}


def test_NEGATIVE_get_setup_absent_is_not_on_board_with_the_note():
    with F.runtime():
        env = T.get_setup(board="luk", sub="", symbol="ZZZZ")
    assert env["status"] == "not_on_board" and T.NOT_ON_BOARD_NOTE in env["notes"] and env["data"] is None
    assert not E.is_error(env)


# ── the slim card is copied, never computed ───────────────────────────────────────────────────────────────────────
def test_the_luk_slim_card_copies_the_served_tile_and_nulls_carry_reasons():
    with F.runtime():
        env = T.list_setups(board="luk", sub="")
        full = T.get_setup(board="luk", sub="", symbol=env["data"]["cards"][0]["symbol"])
    c, t = env["data"]["cards"][0], full["data"]["tile"]
    for f in ("symbol", "setup", "state", "state_label", "trigger", "stop", "entry_bar_t", "read_at_text",
              "not_reread", "not_reread_text"):
        assert c[f] == t[f], f
    assert c["side"] is None and env["null_reasons"]["side"] == "not served by the luk tile"
    assert c["read_at_from"] is None and "read_at_from" in env["null_reasons"]


def test_the_short_cards_serve_their_side():
    with F.runtime():
        env = T.list_setups(board="luk", sub=LC.LUK_SHORT_SUB)
    assert env["source"]["side"] == "short" and env["data"]["cards"]
    assert {c["side"] for c in env["data"]["cards"]} == {"short"}
    assert env["coverage"]["cap"] == LC.LUK_SHORT_SHORTLIST_MAX


def test_the_coverage_never_invents_a_known_number():
    # CHANGED 2026-12-24 (SPEC v2 §2.1 `coverage` — "coverage filled"): the Luk fixture's pass doc is of the served
    # session, so its stored numbers are served; the Gajjala fixture's pass doc stores no counts → null + reasons.
    with F.runtime():
        env = T.list_setups(board="luk", sub="")
        gg = T.list_setups(board="gajjala", sub="bull_flag")
    cov = env["coverage"]
    assert (cov["capped_n"], cov["screened_n"], cov["unscreened_n"], cov["universe_n"]) == (0, 1200, 37, 1237)
    assert cov["coverage_known"] is True
    assert cov["cap"] == LC.LUK_SHORTLIST_MAX and cov["shown_n"] == len(env["data"]["cards"])
    g = gg["coverage"]
    assert (g["universe_n"], g["screened_n"], g["unscreened_n"], g["coverage_known"]) == (None, None, None, False)
    assert gg["null_reasons"]["coverage.universe_n"] == "the pass doc stores no counts.rows"
    assert gg["coverage"]["cap"] is None and "coverage.cap" in gg["null_reasons"]


def test_the_freshness_is_the_payloads_plus_the_one_computed_age():
    with F.runtime():
        env = T.list_setups(board="luk", sub="")
    fr = env["freshness"]
    assert fr["pass_at"] == "2026-11-03T15:11:07+00:00" and fr["stale"] is False and fr["bars_through_et"] == "10:10"
    assert fr["pass_age_sec"] == (F.luk_now() - datetime.fromisoformat(fr["pass_at"])).total_seconds()
    assert fr["computed_by"] == {"pass_age_sec": "mcp"} and fr["window_open"] is True


# ── NaN, live keys, the size cap ──────────────────────────────────────────────────────────────────────────────────
def test_nan_and_inf_become_null_and_the_output_is_strict_json():
    def nan(sub, **kw):
        out = _gt()(sub, **kw)
        out["tiles"][0]["gajjala"]["trigger"] = float("nan")
        out["tiles"][0]["gajjala"]["stop"] = float("inf")
        out["tiles"][0]["gajjala"]["chips"]["volume"] = float("-inf")
        return out
    with F.runtime(gt_build=nan):
        env = T.list_setups(board="gajjala", sub="bull_flag")
        one = T.get_setup(board="gajjala", sub="bull_flag", symbol=env["data"]["cards"][0]["symbol"])
    card = env["data"]["cards"][0]
    assert card["trigger"] is None and card["stop"] is None
    assert one["data"]["tile"]["gajjala"]["chips"]["volume"] is None
    json.dumps(env, allow_nan=False)
    json.dumps(one, allow_nan=False)
    assert not any(isinstance(v, float) and not math.isfinite(v) for _k, v in F.walk_keys(one))


def test_live_keys_are_dropped_with_a_note():
    with F.runtime():
        env = T.get_setup(board="luk", sub="", symbol="AAA")
        lst = T.list_setups(board="luk", sub="")
    assert not [k for k, _v in F.walk_keys(env) if k.startswith("live")]
    assert any(n.startswith("dropped live keys") and "live_level" in n for n in env["notes"])
    assert any(n.startswith("dropped live keys") for n in lst["notes"])


def test_the_size_cap_drops_cards_from_the_end_and_counts_them(monkeypatch):
    # CHANGED 2026-12-24 (SPEC v2 §2.0 rule 4): a page that does not fit is cut and next_cursor continues from the
    # cut, so nothing is lost (was: dropped and counted in truncated_n).
    with F.runtime():
        full = T.list_setups(board="luk", sub="")
        one = {"cards": full["data"]["cards"][:1], "page": full["data"]["page"]}
        monkeypatch.setattr(E, "DATA_CAP_BYTES", E.size_of(one) + 5)
        env = T.list_setups(board="luk", sub="")
        got = list(env["data"]["cards"])
        cur = env["data"]["page"]["next_cursor"]
        while cur:
            nxt = T.list_setups(board="luk", sub="", cursor=cur)
            got += nxt["data"]["cards"]
            cur = nxt["data"]["page"]["next_cursor"]
    assert len(env["data"]["cards"]) == 1 and env["data"]["page"]["has_more"] is True
    assert [c["symbol"] for c in got] == [c["symbol"] for c in full["data"]["cards"]]
    assert env["data"]["cards"][0]["symbol"] == full["data"]["cards"][0]["symbol"]


def test_NEGATIVE_get_setup_over_the_cap_serves_the_card_without_the_tile(monkeypatch):
    monkeypatch.setattr(E, "DATA_CAP_BYTES", 900)
    with F.runtime():
        env = T.get_setup(board="luk", sub="", symbol="AAA")
    assert env["data"]["tile"] is None and env["data"]["card"]["symbol"] == "AAA"
    assert env["coverage"]["truncated_n"] == 1 and "tile" in env["null_reasons"]


# ── source_status ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_source_status_reads_the_three_passes_with_limit_one(monkeypatch):
    monkeypatch.setenv("MONGO_DB", "dbname_marker_test")
    gt, lt = Spy(_gt()), Spy(_lt())
    with F.runtime(gt_build=gt, lt_build=lt):
        env = T.source_status()
    assert env["status"] == "ok" and env["data"]["mongo_ping"] is True and env["data"]["error_code"] is None
    rows = env["data"]["sources"]
    assert [(r["board"], r["sub"]) for r in rows] == [("gajjala", GC.DEFAULT_SUB), ("luk", LC.DEFAULT_SUB),
                                                      ("luk", LC.LUK_SHORT_SUB)]
    assert all(kw["limit"] == 1 for _s, kw in gt.calls + lt.calls)
    # CHANGED 2026-12-24 (SPEC v2 §2.7: source_status adds the windows and coverage per board)
    assert set(rows[0]) == {"board", "sub", "status", "error_code", "pass_at", "pass_age_sec", "stale", "window_open",
                            "scanner_window_open", "trade_window_open", "coverage"}
    text = json.dumps(env)
    assert "entry_feed" not in text and "mongodb://" not in text and "dbname_marker_test" not in text


def test_NEGATIVE_source_status_a_faulting_board_makes_the_whole_answer_fault():
    with F.runtime(lt_build=_raise):
        env = T.source_status()
    assert env["status"] == "fault" and [r["status"] for r in env["data"]["sources"]] == ["ok", "fault", "fault"]


def test_NEGATIVE_source_status_an_empty_board_makes_the_whole_answer_empty():
    # ADDED 2026-12-24 (critic, low): `empty` was left out of the worst-status ranking, so a run with two empty Luk
    # builds still answered `ok` at the top while its own rows said `empty`.
    def empty_luk(*a, **kw):
        return {"sub": kw.get("sub", a[0] if a else None), "tiles": [], "counts": {}}
    with F.runtime(lt_build=empty_luk):
        env = T.source_status()
    assert [r["status"] for r in env["data"]["sources"]] == ["ok", "empty", "empty"]
    assert env["status"] == "empty"


def test_get_setup_without_sub_reads_the_default_sub_as_its_schema_says():
    # CHANGED 2026-12-24 (critic, low): the published schema gives `sub` a default of "", so leaving it out must
    # mean the board's default sub, never a missing_argument error.
    lt = Spy(_lt())
    with F.runtime(lt_build=lt):
        a = T.get_setup(board="luk", symbol="AAA")
    lt2 = Spy(_lt())
    with F.runtime(lt_build=lt2):
        b = T.get_setup(board="luk", sub="", symbol="AAA")
    pa, pb = a["data"].pop("page"), b["data"].pop("page")          # 2026-12-24: each first reply has its own build id
    assert a["status"] == b["status"] == "ok" and a["data"] == b["data"] and pa["total_n"] == pb["total_n"]
    assert lt.calls[0][1].get("sub") == lt2.calls[0][1].get("sub")


# ── logs: no secret, no URL, no token ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name,args", CALLS + [("list_setups", {"board": "luk", "sub": "x" + SECRET})])
def test_logs_and_output_carry_no_secret_on_a_connect_fault(name, args, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    url = f"mongodb://u:{SECRET}@h.invalid:27017/x"
    monkeypatch.setenv("MCP_MONGO_URL", url)
    fac = F.Factory(ping_error=ServerSelectionTimeoutError(f"{url} Bearer eyJabc timed out"))
    with F.runtime(factory=fac):
        env = T.call(name, args)
    text = json.dumps(env) + " ".join(r.getMessage() for r in caplog.records)
    for bad in (SECRET, "mongodb://", "Bearer", "eyJ"):
        assert bad not in text, bad
    assert fac.made == [] or fac.made[0][0] == url                 # the accessor got the URL; nobody printed it


def test_one_log_line_per_call_in_the_spec_shape(caplog):
    caplog.set_level(logging.INFO, logger="mcp_rs.tools")
    with F.runtime():
        T.list_setups(board="luk", sub="")
        T.list_setups(board="gajjala", limit="24")
    lines = [r.getMessage() for r in caplog.records if r.name == "mcp_rs.tools"]
    assert len(lines) == 2
    assert lines[0].startswith("mcp_rs tool=list_setups board=luk sub=pullback_reversal status=ok code=- pass_age_s=")
    assert lines[1].startswith("mcp_rs tool=list_setups board=gajjala sub=- status=bad_argument code=bad_type")
