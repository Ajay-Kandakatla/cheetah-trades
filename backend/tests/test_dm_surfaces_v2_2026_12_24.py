"""Dual Momentum v2 on its three surfaces: the page route, Chart Maps and MCP (spec 2026-12-24 §5.1-5.2, §7; WP-C).

Pinned:
  flag off  `DM_V2_ON` False (the default): the Chart Maps payload is BYTE-IDENTICAL to the one captured from the
            untouched modules (sha256 over three boards: five leaders, no pick, and 100 leaders with Next in line);
            the MCP answer minus exactly two new fields (`served_version` on the header, `id` on each row) is
            byte-identical to its untouched capture; the page route makes the very same engine call. No bill is read.
  parity    v2 through each REAL reader on one stored-shape fixture: the page route (compiled out of main.py, its
            loaders patched to the fixture), the Chart Maps memo build, and MCP over a fake read-only database
            (`scan_runs`, `candidate_snapshots`, `price_cache`, `antonacci_inputs`). Same symbols, ranks, statuses,
            reasons and regime; the tripwire hit, the ETF, the deal and the thin name are out of all three for the same
            engine reason.
  v2 board  defensive / not-known market draws the research names as tiles (muted chip, never a rank chip coloured
            good), never a blank board; names nobody deal-checked are counted in one line and never drawn; Next in
            line says its counts are on the old ranking.
  MCP v2    sections, stable ids per version, high and low projected (the tripwire can fire), the bill read through
            the handle, a failed bill read never memoised.
  importers every module that imports `chart_maps.dual_momentum_tab` still finds each name it uses.
NEGATIVE cases are mandatory (Rule #6); each was proven by a mutant (build/wpc/mut_c.py).

Names ZAA, ZBB, ZCC, ZTW, ZLO and their bars are INVENTED for this test; MOD's bars are the frozen real fixture.
"""
from __future__ import annotations

import ast
import asyncio
import copy
import hashlib
import json
import re
import subprocess
import sys
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

import sepa.dual_momentum  # noqa: F401  — bind before any test leaves no event loop (see test_mcp_ctx_lists)
from chart_maps import board as CB
from chart_maps import dm_next as DN
from chart_maps import dual_momentum_tab as DMT
from mcp_rs import lists as L
from sepa import bills as BL
from sepa import deal_status as DS
from sepa import dual_momentum as DM
from sepa import eligibility as EL
from sepa import prices as P
from sepa import scanner
from sepa.antonacci import constants as K
from sepa.short_term import rules as SR
from tests import _mcp_rs_fakes as F
from tests import test_mcp_ctx_lists_2026_12_24 as TL
from tests.split_market_fixture import market_on_file, put_market  # noqa: F401
from tests.test_dual_momentum_tab import _clean_memo, _pick, _snap, _std, dm_board, scan_file  # noqa: F401
from tests.test_mcp_ctx_lists_2026_12_24 import _reset, egress  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures"

# sha256 captured from the UNTOUCHED modules (74961ad1 + WP-A/B, before any WP-C edit), 2026-12-24.
CM_GOLDEN = {"std": "8643546a4943ef0f2b0af3990026341d0187d7c3abb969ca14b38d4e4a2a13bd",
             "empty": "452371025a24ba3fba516164edc1faf671d673b0640be6b8189758922a1f52d5",
             "next": "8a37ecc4f9b7ce08e676fb63344bcafabc50813fb4e0b2df40a03f72230fd8d1"}
MCP_GOLDEN = "6311f7e06e9b9f3510dcc23c0abf276342a166fefb0fb3e1dff89268b548c5fe"


def _sha(o) -> str:
    return hashlib.sha256(json.dumps(o, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


@pytest.fixture
def flag(monkeypatch):
    def _set(on: bool):
        monkeypatch.setattr(K, "DM_V2_ON", bool(on))
    _set(False)
    return _set


# ═════════════════════════════════════════════ flag off: unchanged ════════════════════════════════════════════════
def _cm_boards(dm_board, monkeypatch):
    monkeypatch.setattr(DMT, "time", types.SimpleNamespace(time=lambda: 1759150000.0))
    _std(dm_board)
    out = {"std": CB.board(tab="dual_momentum", limit=80, min_tier="any")}
    dm_board["seed"]([], {}, {}, rows=[_pick("ZZZ", 1)])
    out["empty"] = CB.board(tab="dual_momentum", limit=80, min_tier="any")
    picks = [_pick(f"S{i:03d}", i) for i in range(1, 101)]
    dm_board["seed"](picks, {}, {p["symbol"]: _snap(100.0) for p in picks})
    out["next"] = CB.board(tab="dual_momentum", limit=80, min_tier="any")
    return out


def test_flag_off_chart_maps_payload_is_byte_identical_to_the_untouched_capture(dm_board, monkeypatch, flag):
    def no_bill():
        raise AssertionError("v1 must never read the bill")
    monkeypatch.setattr(DMT, "read_bill", no_bill)
    out = _cm_boards(dm_board, monkeypatch)
    assert {k: _sha(v) for k, v in out.items()} == CM_GOLDEN
    for v in out.values():
        b = v["dual_momentum_board"]
        assert "served_version" not in b and "research_header" not in b and "needs_deal_check_line" not in b
    assert out["next"]["dual_momentum_board"]["next_in_line"]["sessions_note"] != DN.OLD_RANKING_SESSIONS_NOTE


def test_NEGATIVE_the_golden_check_sees_one_changed_word(dm_board, monkeypatch, flag):
    """The golden check can fail: one served word changed under the flag gives other bytes."""
    monkeypatch.setattr(DMT, "NOTE", DMT.NOTE + " ")
    out = _cm_boards(dm_board, monkeypatch)
    assert _sha(out["std"]) != CM_GOLDEN["std"]


def _mcp_v1(flag_on=False):
    docs = TL.dm_docs()
    rdb = TL.rdb_of(F.fake_db(docs, fail_names=("antonacci_inputs",)))
    return TL.read(rdb, TL.DM_NOW, board="dual_momentum", limit=50), rdb


def test_flag_off_mcp_is_the_golden_plus_exactly_two_fields(egress, flag):
    r, rdb = _mcp_v1()
    data = r["data"]
    assert data["served_version"] == "v1"
    ids = [x["id"] for x in data["rows"]]
    assert ids == [f"dm:v1:run1:{x['symbol']}" for x in data["rows"]] and len(set(ids)) == len(ids)
    stripped = copy.deepcopy(r)
    stripped["data"].pop("served_version")
    for x in stripped["data"]["rows"]:
        x.pop("id")
    assert _sha(stripped) == MCP_GOLDEN
    for x in data["rows"]:
        assert set(x) == set(L.DM_ROW_KEYS) | {"id"}
    TL.clean(rdb)                                   # antonacci_inputs is set to fail: v1 never read it


def test_NEGATIVE_mcp_golden_catches_a_third_field(egress, flag, monkeypatch):
    monkeypatch.setattr(L, "DM_ROW_KEYS", L.DM_ROW_KEYS + ("status",))
    r, _ = _mcp_v1()
    stripped = copy.deepcopy(r)
    stripped["data"].pop("served_version")
    for x in stripped["data"]["rows"]:
        x.pop("id")
    assert _sha(stripped) != MCP_GOLDEN


# ── the page route, compiled out of main.py (the local venv cannot import main.py whole) ─────────────────────────
MAIN_SRC = (BACKEND / "main.py").read_text()


def _route_ns():
    from fastapi import Query
    from starlette.responses import JSONResponse
    names = {"sepa_dual_momentum_get", "_sepa_dual_momentum_v2", "_clean_json_floats"}
    body = []
    for n in ast.parse(MAIN_SRC).body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names:
            n.decorator_list = []
            body.append(n)
    assert {n.name for n in body} == names
    ns = {"asyncio": asyncio, "JSONResponse": JSONResponse, "Query": Query, "sepa_dual_momentum": DM,
          "math": __import__("math")}
    exec(compile(ast.Module(body=body, type_ignores=[]), "main.py", "exec"), ns)
    return ns


def _call_route(top_n=15, lookback_days=252, min_rs_rank=0):
    ns = _route_ns()
    resp = asyncio.run(ns["sepa_dual_momentum_get"](top_n=top_n, lookback_days=lookback_days,
                                                    min_rs_rank=min_rs_rank))
    return json.loads(resp.body)


def test_flag_off_page_route_makes_the_same_engine_call(monkeypatch, flag):
    calls = []

    def compute(*a, **k):
        calls.append((a, k))
        return {"rows": [], "picks": [], "x": 1}
    monkeypatch.setattr(DM, "compute", compute)
    monkeypatch.setattr(DMT, "read_bill", lambda: (_ for _ in ()).throw(AssertionError("no bill on v1")))
    out = _call_route(20, 126, 5)
    assert calls == [((20, 126, 5), {})] and out == {"rows": [], "picks": [], "x": 1}


def test_NEGATIVE_page_route_under_v2_asks_for_v2_with_the_tabs_bill_reader(monkeypatch, flag):
    flag(True)
    calls = []
    sentinel = BL.make_series("DGS1MO", [(date(2026, 1, 2), 4.0)], "2026-01-05T17:00:00-05:00")
    monkeypatch.setattr(DMT, "read_bill", lambda: sentinel)
    monkeypatch.setattr(DM, "compute", lambda *a, **k: calls.append((a, k)) or {"v": float("nan")})
    out = _call_route(20, 126, 5)
    # refix 2026-12-25: the page also hands over the stamped frames and the shared splits reader (the tab's)
    assert calls == [((20, 126, 5), {"version": "v2", "bill": sentinel, "frame_fn": DMT.read_frame,
                                     "splits_fn": DMT.read_splits})]
    assert out == {"v": None}                                   # NaN never reaches the page's JSON


# ═════════════════════════════════════════════ the parity fixture ════════════════════════════════════════════════
LAST = date(2026, 12, 23)
CLOSED_AT = TL.CLOSED_AT
NOW = TL.DM_NOW


def _bars(n, start, ret, *, flat_tail=0, vol=1_000_000.0):
    days = pd.bdate_range(end=pd.Timestamp(LAST), periods=n)
    px, out = float(start), []
    for i, d in enumerate(days):
        if i < n - flat_tail:
            px *= (1.0 + ret)
        c = px * (1.0 + 0.002 * (i % 2)) if i >= n - flat_tail else px    # a pinned tail still trades
        out.append({"date": d.strftime("%Y-%m-%dT05:00:00"), "open": round(c * 0.999, 4),
                    "high": round(c * 1.001, 4), "low": round(c * 0.999, 4), "close": round(c, 4),
                    "volume": vol + 100 * i})
    return out


def _mod_bars():
    raw = json.loads((FIX / "deals" / "MOD.json").read_text())["bars"]
    out = []
    for b in raw:
        d = b[0] if isinstance(b, list) else b["date"]
        if date.fromisoformat(str(d)[:10]) > LAST:
            continue
        o, h, lo, c, v = (b[1:6] if isinstance(b, list) else (b["open"], b["high"], b["low"], b["close"], b["volume"]))
        out.append({"date": f"{str(d)[:10]}T05:00:00", "open": o, "high": h, "low": lo, "close": c, "volume": v})
    return out


TRIP_TAIL = int(SR.param("SST-F1", "tripwire_a_sessions")) + 5
PARITY_BARS = {
    "ZAA": _bars(300, 50.0, 0.004),                         # reviewed, no deal -> eligible
    "ZBB": _bars(300, 40.0, 0.003),                         # reviewed, no deal -> eligible
    "ZCC": _bars(300, 30.0, 0.0035),                        # nobody checked -> needs_deal_check
    "ZTW": _bars(300, 50.0, 0.004, flat_tail=TRIP_TAIL),    # pinned flat: the tripwire fires (deal not checked)
    "XLK": _bars(300, 200.0, 0.003),                        # an ETF
    "ZLO": _bars(300, 50.0, 0.004, vol=1_000.0),            # reviewed, but about $0.05M a day: liquidity
    "SPY": _bars(300, 500.0, 0.0005),
}
PARITY_BARS["MOD"] = _mod_bars()                            # real bars, confirmed cash deal on file -> deal
UNIVERSE = ["ZAA", "ZBB", "ZCC", "ZTW", "XLK", "ZLO", "MOD"]
GENERATED_AT = 1766584800


# 2026-12-26: a read the engines could really have at their clock (NOW, 12-24): made that morning, its last rate 12-22
# (out 12-23 16:15), which is all a window ending on the last closed bar (12-23) needs.
BILL_READ_AT = "2026-12-24T07:05:00-05:00"


def _bill_rows(pct=4.0, a=date(2024, 1, 2), b=date(2026, 12, 22), covered="2026-12-24", read_at=BILL_READ_AT):
    rows, d = [], a
    while d <= b:
        if d.weekday() < 5:
            rows.append({"_id": BL.row_id(d), "kind": BL.KIND_ROW, "date": d.isoformat(), "series": "DGS1MO",
                         "yield_pct": pct, "basis": BL.SERIES["DGS1MO"], "quote": BL.QUOTE, "source": "fixture",
                         "read_at": read_at})
        d += timedelta(days=1)
    rows.append({"_id": BL.READ_ID, "kind": BL.KIND_READ, "series": "DGS1MO", "read_at": read_at,
                 "covered_to": covered, "observations_n": len(rows), "source": "fixture"})
    return rows


BILL_ROWS = _bill_rows()
BILL = BL.from_rows(BILL_ROWS)


@pytest.fixture
def reviewed(tmp_path, monkeypatch):
    """The shipped reviewed file plus dated "no deal found" reviews of the INVENTED ZAA, ZBB and ZLO."""
    doc = json.loads(DS.DEALS_PATH.read_text())
    for s in ("ZAA", "ZBB", "ZLO"):
        doc["records"].append({"symbol": s, "role": "unknown", "type": None, "status": DS.NO_DEAL_FOUND,
                               "known_from": "2026-12-20T15:00:00Z", "status_history": [], "terms_history": [],
                               "evidence": []})
    p = tmp_path / "deals_reviewed.json"
    p.write_text(json.dumps(doc))
    monkeypatch.setattr(DS, "DEALS_PATH", p)
    return p


SPLITS_SINCE, SPLITS_READ_AT = "2024-01-02", "2026-12-24T15:00:00Z"      # 10:00 ET: 12-24 itself is covered


def _docs(bars=None, fail=(), records=True):
    """Fixture updated 2026-12-25 (R2 refix): `records=True` stores a good `si_share_basis` splits read (none on file)
    for every priced name, so the shared judge's fail-closed rule (a name never looked up is blocked) leaves these
    names as they were. `records=False` = no record at all (the never-looked-up case)."""
    bars = bars or PARITY_BARS
    prices = [{"_id": s, "symbol": s, "cached_at": CLOSED_AT, "bars": copy.deepcopy(b)} for s, b in bars.items()]
    basis = [{"_id": s, "splits": {"rows": [], "status": "ok", "since": SPLITS_SINCE,
                                      "read_at": SPLITS_READ_AT}} for s in bars] \
        if records else []
    snaps = [{"_id": f"run1:{s}", "scan_run_id": "run1", "symbol": s, "rs_rank": 90 - i, "stage": 2,
              "entry_setup": None} for i, s in enumerate(UNIVERSE)]
    runs = [{"_id": "run1", "generated_at": GENERATED_AT, "date_et": "2026-12-24", "universe_size": 9,
             "analyzed": 9}]
    return {"scan_runs": runs, "candidate_snapshots": snaps, "price_cache": prices, "company_names_cache": [],
            "antonacci_inputs": [dict(r) for r in BILL_ROWS], "si_share_basis": basis}


def _frame(sym, bars=None):
    b = (bars or PARITY_BARS).get(sym)
    if not b:
        return None
    df = pd.DataFrame(b)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
    return P._drop_phantom_tail(P._cut_foreign_head(df, sym))


SCAN = {"generated_at": GENERATED_AT, "all_results": [
    {"symbol": s, "name": s, "rs_rank": 90 - i, "stage": {"stage": 2}, "is_candidate": False, "entry_setup": None}
    for i, s in enumerate(UNIVERSE)]}


def patch_handle(monkeypatch, docs, now=None):
    """refix 2026-12-25: under v2 the page and the tab read the price cache's `{frame, cached_at}` docs
    (`prices.cached_frame_meta`), the stored bill and the splits on file through the price cache's OWN handle. This
    hands that handle the SAME fake database MCP reads, so all three surfaces read one store. A bare `load_prices`
    call fails the test. `now` freezes the page's and the tab's clock (they pass no `at`)."""
    db = F.fake_db(docs)
    handle = types.SimpleNamespace(find_one=db["price_cache"].find_one, database=db)
    monkeypatch.setattr(P, "_get_mongo", lambda: handle)
    monkeypatch.setattr(P, "load_prices", lambda *a, **k: (_ for _ in ()).throw(AssertionError("bare frame")))
    real = DS.as_moment
    at = NOW if now is None else now
    monkeypatch.setattr(DS, "as_moment", lambda x: real(at if x is None else x))
    return db


@pytest.fixture
def loaders(monkeypatch):
    monkeypatch.setattr(scanner, "load_latest", lambda *a, **k: copy.deepcopy(SCAN))
    patch_handle(monkeypatch, _docs())


def _page():
    return _call_route(top_n=CB.LIMIT_MAX, lookback_days=252, min_rs_rank=0)


def _tab():
    return DMT.build(CB.LIMIT_MAX, version="v2", streak_fn=lambda *a: None, surge_fn=lambda s: None)


def _mcp(docs=None, monkeypatch=None):
    L.reset_memo()
    rdb = TL.rdb_of(F.fake_db(docs or _docs()))
    return TL.read(rdb, NOW, board="dual_momentum", limit=50), rdb


def _held(rows):
    return {r["symbol"]: r for r in rows}


def test_v2_parity_through_the_page_route_the_chart_maps_build_and_mcp(reviewed, loaders, flag, egress_off):
    flag(True)
    page = _page()
    tab = _tab()
    mcp, rdb = _mcp()
    TL.clean(rdb)
    assert page["served_version"] == tab["served_version"] == mcp["data"]["served_version"] == "v2"
    for k in ("state", "label", "spy_return_gate", "bill_return_gate", "excess"):
        assert page["regime"][k] == tab["regime"][k] == mcp["data"]["regime"][k], k
    assert page["regime"]["state"] == DM.REGIME_RISK_ON

    pg = _held(page["rows"])
    tb = _held(list(tab["picks"]) + list(tab["needs_deal_check"]))
    mc = _held(mcp["data"]["rows"])
    common = set(pg) & set(tb) & set(mc)
    assert common == {"ZAA", "ZBB", "ZCC"}
    for s in common:
        for k in ("rank", "status", "reasons", "score", "rank_12_1"):
            assert pg[s][k] == tb[s][k] == mc[s][k], (s, k)
    assert [r["symbol"] for r in page["picks"]] == [r["symbol"] for r in tab["picks"]] == \
        [r["symbol"] for r in mcp["data"]["rows"] if r["section"] == "pick"] == ["ZAA", "ZBB"]
    assert pg["ZCC"]["status"] == EL.NEEDS_DEAL_CHECK and mc["ZCC"]["section"] == "needs_deal_check"
    # the tripwire hit, the ETF, the deal and the thin name: out of all three, for the engine's reason
    why = {"ZTW": [EL.TRIPWIRE], "XLK": [EL.ETF], "MOD": [EL.DEAL], "ZLO": [EL.LIQUIDITY]}
    for s, reasons in why.items():
        assert pg[s]["status"] == EL.BLOCKED and pg[s]["reasons"] == reasons, (s, pg[s]["reasons"])
        assert s not in tb and s not in mc
    assert mc["ZAA"]["id"] == "dm:v2:run1:ZAA"


@pytest.fixture
def egress_off(monkeypatch):
    """Nothing here may open its own client or fetch: the page and tab read the patched loaders only."""
    import pymongo
    monkeypatch.setattr(pymongo, "MongoClient", lambda *a, **k: (_ for _ in ()).throw(AssertionError("client")))
    monkeypatch.setattr(P, "_fetch_one", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetch")))


def test_NEGATIVE_without_high_and_low_the_tripwire_cannot_fire_so_the_v2_projection_is_load_bearing(
        reviewed, loaders, flag, egress_off, monkeypatch):
    flag(True)
    docs = _docs()
    real = F.RecColl.find_one

    def projecting(self, q=None, projection=None, sort=None):
        d = real(self, q, projection, sort)
        if d is None or not projection or "bars.close" not in projection:
            return d
        keep = {k.split(".", 1)[1] for k in projection if k.startswith("bars.")}
        return dict(d, bars=[{k: v for k, v in b.items() if k in keep} for b in d["bars"]])
    monkeypatch.setattr(F.RecColl, "find_one", projecting)
    ok, _ = _mcp(docs)
    assert "ZTW" not in _held(ok["data"]["rows"])
    monkeypatch.setattr(L, "DM_PRICE_PROJ_V2", dict(L.DM_PRICE_PROJ))
    broken, _ = _mcp(docs)
    assert _held(broken["data"]["rows"])["ZTW"]["status"] == EL.NEEDS_DEAL_CHECK


def test_NEGATIVE_v2_ids_differ_from_v1_ids_for_the_same_name(reviewed, loaders, flag, egress_off):
    v1, _ = _mcp()
    flag(True)
    v2, _ = _mcp()
    a = {r["symbol"]: r["id"] for r in v1["data"]["rows"]}
    b = {r["symbol"]: r["id"] for r in v2["data"]["rows"]}
    assert set(a) & set(b) and all(a[s] != b[s] for s in set(a) & set(b))
    assert v1["data"]["served_version"] == "v1" and "status" not in v1["data"]["rows"][0]


def test_NEGATIVE_mcp_memo_is_per_version_a_flag_flip_rebuilds(reviewed, loaders, flag, egress_off):
    L.reset_memo()
    rdb = TL.rdb_of(F.fake_db(_docs()))
    a = TL.read(rdb, NOW, board="dual_momentum", limit=50)
    flag(True)
    b = TL.read(rdb, NOW, board="dual_momentum", limit=50)
    assert a["data"]["served_version"] == "v1" and b["data"]["served_version"] == "v2"
    flag(False)
    c = TL.read(rdb, NOW, board="dual_momentum", limit=50)
    assert c["data"]["served_version"] == "v1"


def test_NEGATIVE_mcp_v2_without_a_stored_bill_has_no_pick_and_says_why(reviewed, loaders, flag, egress_off):
    flag(True)
    docs = _docs()
    docs["antonacci_inputs"] = []
    r, rdb = _mcp(docs)
    d = r["data"]
    assert d["regime"]["state"] == DM.REGIME_UNKNOWN and d["regime"]["risk_on"] is False
    assert [x for x in d["rows"] if x["section"] == "pick"] == []
    assert L.DM_BILL_NOTE in r["notes"] and d["bill"]["loaded"] is False
    for x in d["rows"]:
        assert x["tbill_hurdle"]["pass"] is not True and x["abs_mom_pass"] is not True
    TL.clean(rdb)


def test_NEGATIVE_mcp_v2_bill_read_fault_is_not_memoised(reviewed, loaders, flag, egress_off):
    flag(True)
    L.reset_memo()
    rdb = TL.rdb_of(F.fake_db(_docs(), fail_names=("antonacci_inputs",)))
    r = TL.read(rdb, NOW, board="dual_momentum", limit=50)
    assert L.DM_BILL_READ_FAILED_NOTE in r["notes"] and r["data"]["regime"]["state"] == DM.REGIME_UNKNOWN
    assert L._DM_MEMO == {}


def test_mcp_v2_rows_carry_the_engines_fields_and_coverage_counts_unstored_names(reviewed, loaders, flag,
                                                                                    egress_off):
    flag(True)
    r, _ = _mcp()
    d = r["data"]
    assert d["order_note"] == DM.ORDER_NOTE and d["research_header"] is None
    for x in d["rows"]:
        assert set(L.DM_V2_ROW_KEYS) | {"id"} == set(x)
        assert x["section"] in L.DM_SECTIONS and x["bars_basis"] == DM.BARS_PROVEN
    assert r["coverage"]["not_stored_n"] == 2 and L.DM_NOT_STORED_NOTE.format(n=2) in r["notes"]
    assert "antonacci_inputs" in r["source"]["collections"]


# ═════════════════════════════════════════════ the v2 Chart Maps board ═══════════════════════════════════════════
def _v2_result(picks, *, research=(), ndc=(), state="risk_on", ndc_count=None):
    regime = {"state": state, "risk_on": state == "risk_on", "label": f"{state.upper()} — x", "lookback_label":
              "12-month", "spy_return_gate": 9.5, "bill_return_gate": 4.1, "spy_return_12m": 9.5}
    rows = [dict(p) for p in list(picks) + list(research) + list(ndc)] or [_pick("ZZZ", 1)]
    return {"served_version": "v2", "generated_at": 1759150000, "generated_at_iso": "2026-09-29T15:00:00Z",
            "regime": regime, "gate_lookback_days": 252, "gate_label": "12-month", "rows": rows,
            "picks": [dict(p) for p in picks], "research": [dict(p) for p in research],
            "research_header": None if state == "risk_on" else DM.RESEARCH_HEADER[state],
            "needs_deal_check": [dict(p) for p in ndc],
            "needs_deal_check_count": len(ndc) if ndc_count is None else ndc_count,
            "counts": {"eligible": len(picks) + len(research), "needs_deal_check": len(ndc)},
            "order_note": DM.ORDER_NOTE, "rank_12_1_note": DM.RANK_12_1_NOTE, "universe_size": 500,
            "scan_generated_at": 1759140000, "as_of": "2026-09-29T15:00:00Z", "bill": {"loaded": True}}


def _v2p(sym, rank, **kw):
    p = _pick(sym, rank or 1, **kw)
    p.update(rank=rank, status=EL.ELIGIBLE, reasons=[], tags=[EL.SPLITS_NOT_READ_TAG], rank_12_1=None,
             return_12_1=12.0)
    return p


@pytest.fixture
def v2_board(dm_board, monkeypatch, flag):
    flag(True)
    monkeypatch.setattr(DMT, "read_bill", lambda: None)
    st = {"res": None}

    def compute(**kw):
        dm_board["compute_calls"].append(kw)
        return copy.deepcopy(st["res"])
    monkeypatch.setattr(DM, "compute", compute)

    def seed(res):
        st["res"] = res
        syms = [p["symbol"] for p in res["picks"] + res["research"]]
        dm_board["snaps"] = {s: _snap(100.0) for s in syms}
        dm_board["scan"] = [{"symbol": s, "last_close": 100.0, "liquidity": {"avg_dollar_vol": 50e6}} for s in syms]
        dm_board["docs_seq"] = [{}]
        DMT._memo.clear()
        DMT.cached_or_warm(now=datetime(2026, 9, 29, 11, 0, tzinfo=DMT.ET), pool_n=CB.LIMIT_MAX, sync=True)
        dm_board["compute_calls"].clear()
        return CB.board(tab="dual_momentum", limit=80, min_tier="any")
    return seed, dm_board


def test_v2_defensive_market_draws_research_tiles_never_a_blank_board(v2_board):
    seed, st = v2_board
    research = [_v2p("RC", None, score=50.0), _v2p("RA", None, score=40.0), _v2p("RB", None, score=30.0)]
    out = seed(_v2_result([], research=research, ndc=[_v2p("NA", None)], state="defensive"))
    assert [t["symbol"] for t in out["tiles"]] == ["RC", "RA", "RB"]             # the engine's order, not A-Z
    assert [t["dual_momentum"]["order"] for t in out["tiles"]] == [1, 2, 3]
    for t in out["tiles"]:
        assert t["badges"][0] == {"text": DMT.RESEARCH_CHIP, "tone": "muted"}
        assert not any(b.get("tone") == "good" and "#" in b.get("text", "") for b in t["badges"])
        assert t["dual_momentum"]["status"] == EL.ELIGIBLE and t["dual_momentum"]["rank"] is None
        assert t["dual_momentum"]["tags"] == [EL.SPLITS_NOT_READ_TAG]
        assert t["why"].startswith(DMT.RESEARCH_CHIP)
    b = out["dual_momentum_board"]
    assert b["served_version"] == "v2" and b["research_header"] == DM.RESEARCH_HEADER["defensive"]
    assert b["header"].startswith(f"{DMT.MARK} {DM.RESEARCH_HEADER['defensive']}: 3 names")
    assert "Treasury bill +4.10%" in b["regime_line"] and "(the page's hurdle)" not in b["regime_line"]
    assert b["needs_deal_check_line"] == DMT.NDC_LINE_FMT.format(n="1")
    assert "NA" not in [t["symbol"] for t in out["tiles"]]
    assert st["compute_calls"] == []                                             # served from the memo


def test_NEGATIVE_v2_names_nobody_deal_checked_are_never_drawn_and_the_board_says_so(v2_board):
    seed, _ = v2_board
    out = seed(_v2_result([], ndc=[_v2p("NA", None), _v2p("NB", None)], ndc_count=7))
    assert out["tiles"] == [] and out["note"] == DMT.V2_EMPTY_NOTE and out["note"] != DMT.EMPTY_NOTE
    assert out["dual_momentum_board"]["needs_deal_check_line"] == DMT.NDC_LINE_FMT.format(n="7")


def test_v2_risk_on_picks_keep_the_rank_chip_and_next_in_line_is_on_the_old_ranking(v2_board):
    seed, _ = v2_board
    picks = [_v2p(f"P{i:03d}", i) for i in range(1, 101)]
    out = seed(_v2_result(picks))
    assert out["tiles"][0]["badges"][0] == {"text": DMT.RANK_CHIP_FMT.format(rank=1), "tone": "good"}
    assert [t["dual_momentum"]["order"] for t in out["tiles"][:3]] == [1, 2, 3]
    nxt = out["dual_momentum_board"]["next_in_line"]
    assert nxt is not None and nxt["ranking_note"] == DN.OLD_RANKING_TEXT
    assert nxt["sessions_note"] == DN.OLD_RANKING_SESSIONS_NOTE and DN.OLD_RANKING_TEXT in nxt["headline"]
    assert {r["sessions_text"] for r in nxt["rows"]} == {"—"} and nxt["sessions"]["available"] is False
    assert out["dual_momentum_board"]["header"].startswith(f"{DMT.MARK} Ranks 1–80 of the names that pass")


def test_NEGATIVE_old_ranking_hides_even_an_available_streak():
    near = [_v2p(f"N{i}", 80 + i) for i in range(1, 4)]
    v = DN.verdict()
    assert v is not None
    streak = {"available": True, "asof": "2026-12-23", "since": "2026-12-19", "sessions": {"N1": 3}}
    on = DN.block(near, pool=80, streak=streak)
    off = DN.block(near, pool=80, streak=streak, old_ranking=True)
    assert on["rows"][0]["sessions_text"] == "3" and "ranking_note" not in on
    assert off["rows"][0]["sessions_text"] == "—" and off["sessions"]["asof"] is None


def test_memo_key_carries_the_version_so_a_flip_never_serves_the_other_entry(scan_file, monkeypatch, flag):
    seen = []

    def build(pool_n, **kw):
        seen.append(kw.get("version"))
        return {"key": None, "built_ts": __import__("time").time(), "built_at": "x", "picks": []}
    monkeypatch.setattr(DMT, "build", build)
    now = datetime(2026, 12, 24, 11, 0, tzinfo=DMT.ET)
    DMT.cached_or_warm(now=now, pool_n=80, sync=True)
    flag(True)
    DMT.cached_or_warm(now=now, pool_n=80, sync=True)
    assert seen == [None, "v2"]
    # pin updated 2026-12-25 (R2): + the last session and the split-evidence stamp (no store here = "unread")
    assert DMT._memo["key"][3:] == ("v2", "2026-12-23", DMT.KEY_UNREAD)
    flag(False)
    got = DMT.cached_or_warm(now=now, pool_n=80, sync=True)
    assert seen == [None, "v2", None] and len(DMT._memo["key"]) == 3 and got["state"] == "ready"


def test_the_tabs_switch_reader_is_the_engines(flag):
    for on in (False, True):
        flag(on)
        assert DMT.served_version() == DM.served_version() == ("v2" if on else "v1")


def test_engine_kwargs_v1_is_empty_and_never_reads_the_bill(monkeypatch):
    monkeypatch.setattr(DMT, "read_bill", lambda: (_ for _ in ()).throw(AssertionError("read")))
    assert DMT.engine_kwargs("v1") == {}
    monkeypatch.setattr(DMT, "read_bill", lambda: "B")
    assert DMT.engine_kwargs("v2") == {"version": "v2", "bill": "B", "frame_fn": DMT.read_frame,
                                       "splits_fn": DMT.read_splits}


def test_NEGATIVE_read_bill_is_none_when_mongo_is_down_or_the_read_raises(monkeypatch):
    monkeypatch.setattr(P, "_get_mongo", lambda: None)
    assert DMT.read_bill() is None

    class Boom:
        database = None
    monkeypatch.setattr(P, "_get_mongo", lambda: Boom())
    monkeypatch.setattr(BL, "read_stored", lambda db: (_ for _ in ()).throw(RuntimeError("down")))
    assert DMT.read_bill() is None


def test_read_bill_reads_the_stored_rows_through_the_price_caches_handle_only(monkeypatch):
    db = F.fake_db({"antonacci_inputs": BILL_ROWS})
    coll = types.SimpleNamespace(database=db)
    monkeypatch.setattr(P, "_get_mongo", lambda: coll)
    got = DMT.read_bill()
    assert got is not None and got.series == "DGS1MO" and got.covered_to == date(2026, 12, 22)   # proved, not the stored claim
    assert db["antonacci_inputs"].write_calls == [] and db["antonacci_inputs"].read_calls == ["find"]


def _real_engine(monkeypatch, bars, bill):
    monkeypatch.setattr(scanner, "load_latest", lambda *a, **k: copy.deepcopy(SCAN))
    docs = _docs(bars)
    if bill is None:
        docs["antonacci_inputs"] = []
    patch_handle(monkeypatch, docs)


def test_v2_real_engine_spy_at_or_below_the_bill_puts_the_names_in_research_on_the_tab(reviewed, monkeypatch, flag,
                                                                                          egress_off):
    flag(True)
    bars = dict(PARITY_BARS, SPY=_bars(300, 500.0, -0.0002))
    _real_engine(monkeypatch, bars, BILL)
    e = _tab()
    assert e["regime"]["state"] == DM.REGIME_UNKNOWN and e["pool_kind"] == DMT.POOL_RESEARCH
    assert e["research_header"] == DM.RESEARCH_HEADER[DM.REGIME_UNKNOWN]
    assert [p["symbol"] for p in e["picks"]] == ["ZAA", "ZBB"] and all(p["rank"] is None for p in e["picks"])
    assert e["next"] == [] and e["eligible"] is None and e["status_counts"][EL.BLOCKED] == 4
    assert [r["symbol"] for r in e["needs_deal_check"]] == ["ZCC"] and e["needs_deal_check_count"] == 1


def test_NEGATIVE_v2_real_engine_without_a_bill_has_neither_picks_nor_research(reviewed, monkeypatch, flag,
                                                                               egress_off):
    flag(True)
    _real_engine(monkeypatch, PARITY_BARS, None)
    e = _tab()
    assert e["regime"]["state"] == DM.REGIME_UNKNOWN and e["picks"] == [] and e["needs_deal_check"] == []
    assert e["bill"]["loaded"] is False and e["bill"]["text"] == BL.TEXT[BL.R_NOT_LOADED]


# ═════════════════════════════════════════════ importers and import safety ═══════════════════════════════════════
IMPORTERS = ("chart_maps/high_beta_tab.py", "chart_maps/resiliency_tab.py", "chart_maps/fallen_tab.py",
             "chart_maps/doji_sweep_tab.py", "chart_maps/card_charts.py", "chart_maps/undervalue_peers.py",
             "supply_demand/rules_info.py", "chart_maps/board.py", "chart_maps/dm_next.py",
             "chart_maps/dm_next_store.py", "main.py")


def _used_names(src: str) -> set:
    aliases = set(re.findall(r"import dual_momentum_tab as (\w+)", src))
    if re.search(r"import dual_momentum_tab\s*$", src, re.M):
        aliases.add("dual_momentum_tab")
    used = set()
    for a in aliases:
        used |= set(re.findall(rf"\b{a}\.([A-Za-z_]\w*)", src))
    return used


@pytest.mark.parametrize("rel", IMPORTERS)
def test_every_importer_of_the_tab_module_still_finds_each_name_it_uses(rel):
    used = _used_names((BACKEND / rel).read_text())
    missing = sorted(n for n in used if not hasattr(DMT, n))
    assert used and missing == [], (rel, missing)


def test_membership_still_names_the_tab_module():
    import importlib
    src = (BACKEND / "chart_maps/membership.py").read_text()
    assert '"dual_momentum": "dual_momentum_tab"' in src
    assert importlib.import_module("chart_maps.dual_momentum_tab") is DMT


def test_NEGATIVE_the_importer_check_sees_a_missing_name(monkeypatch):
    monkeypatch.delattr(DMT, "zone_read")
    used = _used_names((BACKEND / "chart_maps/board.py").read_text())
    assert "zone_read" in used and sorted(n for n in used if not hasattr(DMT, n)) == ["zone_read"]
    assert {"scan_generation"} <= _used_names((BACKEND / "chart_maps/undervalue_peers.py").read_text())


def test_importing_the_surfaces_loads_no_short_term_eligibility_or_bills():
    code = ("import sys; import chart_maps.dual_momentum_tab, chart_maps.dm_next, mcp_rs.lists; "
            "bad = [m for m in sys.modules if m.startswith('sepa.short_term') or m in "
            "('sepa.eligibility', 'sepa.bills', 'sepa.deal_status')]; print(bad)")
    out = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.strip().splitlines()[-1] == "[]"


def test_flag_default_is_off():
    assert K.DM_V2_ON is False and DM.served_version() == "v1" and DMT.served_version() == "v1"
