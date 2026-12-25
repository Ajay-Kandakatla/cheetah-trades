"""SEPA Short Term WP-6 — the MCP tool, the MCP section and the acceptance script (spec sepa_short_term v2.1 §4, §5,
§7 WP-6; his answer 2026-12-24: "Keep the MCP read-only; no paid Massive key in the public-facing container. Retain
bounded concurrency and instrument queued calls.").

`get_scan_rules(rule_id="")` and `get_ticker_context(symbol, section="short_term")` run over the house fakes
(tests/_mcp_rs_fakes) behind the REAL read-only wrapper, with the process guards installed. The frozen bars of
2026-12-24 (tests/_sst_fixtures) prove behaviour; they choose no number.

Negative cases are the point: unknown is never a fail; a developing bar never enters an answer; a cursor, an as-of /
live / regime key are refused; a pinned name, a stop over 10% away and a possible split never reach Buy-ready; the
market state is null (never invented); nothing writes, fetches, opens a socket or calls the market-state function;
no Massive client loads; the HTTP limits are unchanged and the new tool's queued calls carry `wait_ms`.
"""
from __future__ import annotations

import asyncio
import copy
import importlib.util
import json
import re
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests import _mcp_rs_fakes as MF
from tests import _sst_fixtures as FX

from mcp_rs import envelope as E
from mcp_rs import ticker_context as TC
from mcp_rs import tools as T
from sepa.short_term import build as BLD
from sepa.short_term import filters as F
from sepa.short_term import rules as R

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
ACCEPT = REPO / "scripts" / "sst_acceptance.py"
COMPOSE = REPO / "docker-compose.yml"
SERVER_PY = BACKEND / "mcp_rs" / "server.py"
NOW = datetime(2026, 12, 24, 21, 30, tzinfo=timezone.utc)          # 16:30 ET, after the 13:00 half-day close
RUN_ID = "run-2026-12-24"
SCAN_TS = 1798146082
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}
NEW_CODE = (BACKEND / "mcp_rs" / "tools.py", BACKEND / "mcp_rs" / "ticker_context.py", SERVER_PY, ACCEPT)


@pytest.fixture(autouse=True)
def _price_cache_flag_open(monkeypatch):
    """An earlier test in the same process may latch `prices._mongo_disabled`; `_get_mongo` then answers None even
    with the handle preset, and every name here reads `no_data` (refix 2026-12-24, finding WP-6 #4). Reset per test,
    as test_mcp_ctx_context / test_mcp_rs_readonly do."""
    from sepa import prices
    monkeypatch.setattr(prices, "_mongo_disabled", False)


# ════════════════════════════════════════════ the world ═══════════════════════════════════════════════════════
def world(names=None, *, snaps=True, run=True, cached_at=None, extra=None) -> MF.FakeDb:
    """price_cache = the frozen docs; scan_runs + candidate_snapshots = the frozen scan rows (RS, template, stage)."""
    db = MF.FakeDb()
    rows = FX.scan_rows()
    for s in names or FX.names():
        d = FX.doc(s)
        d["_id"] = f"pc:{s}"
        if cached_at is not None:
            d["cached_at"] = cached_at
        db["price_cache"].docs[d["_id"]] = d
        r = rows.get(s)
        if snaps and run and r is not None:
            db["candidate_snapshots"].docs[f"c:{s}"] = {
                "_id": f"c:{s}", "scan_run_id": RUN_ID, "symbol": s, "rs_rank": r.get("rs"), "stage": r.get("stage"),
                "generated_at": SCAN_TS, "trend": {"passed": r.get("passed"), "pass_all": r.get("passed") == 8,
                                                   "checks": {}}}
    if run:
        db["scan_runs"].docs[RUN_ID] = {"_id": RUN_ID, "generated_at": SCAN_TS, "date_et": "2026-12-24"}
    for name, docs in (extra or {}).items():
        for d in docs:
            db[name].docs[d["_id"]] = copy.deepcopy(d)
    return db


def st(sym, db=None, **kw) -> dict:
    with MF.runtime(db=db if db is not None else world([sym]), clock=lambda: NOW):
        return T.get_ticker_context(symbol=sym, section="short_term", **kw)


def rows_of(env) -> list:
    return [r for sec in (env.get("data") or {}).get("sections") or [] for r in sec["rows"]]


def engine_rows(sym, regime=F.REGIME_UNKNOWN, *, snap=True) -> list:
    """The page engine (`build` + `serve`) on the same one name, every switch off."""
    r = FX.scan_rows().get(sym) or {}
    one = {"generated_at": SCAN_TS, "all_results": [], "permanent_failures": []}
    if snap:
        one["all_results"].append({"symbol": sym, "rs_rank": r.get("rs"), "stage": r.get("stage"),
                                   "trend": {"passed": r.get("passed"), "pass_all": r.get("passed") == 8,
                                             "checks": {}}})
    else:
        one["permanent_failures"].append({"symbol": sym, "error": "x"})
    e = BLD.build(now=NOW, scan_fn=lambda: one, load_fn=lambda syms: {s: FX.meta(s) for s in syms if s == sym},
                  gather_fn=lambda syms: copy.deepcopy(NO_STORE))
    sv = BLD.serve(e, switches={k: False for k in F.SWITCHES}, regime=regime, now=NOW)
    return [x for sec in sv["sections"] for s in F.LISTED for x in sec[s]]


def api_rules_sha() -> str:
    from sepa.short_term import api
    resp = asyncio.run(api.sepa_short_term_rules(email="t@example.invalid"))
    return json.loads(resp.body)["rules_sha"]


# ════════════════════════════════════════════ get_scan_rules ══════════════════════════════════════════════════
def test_rules_index_carries_every_rule_and_the_same_sha_as_the_api_and_the_doc():
    with MF.runtime(clock=lambda: NOW):
        env = T.get_scan_rules()
    d = env["data"]
    assert env["status"] == "ok" and env["tool"] == "get_scan_rules" and env["schema_version"] == E.SCHEMA_VERSION
    assert d["rules_sha"] == R.sha() == api_rules_sha()
    assert R.sha() in (REPO / "docs" / "sepa" / "short_term_rules.md").read_text()
    assert [r["id"] for r in d["rules"]] == list(R.RULES) == list(T.scan_rule_ids())
    for r in d["rules"]:
        assert r["ref"] == R.ref(r["id"])
        assert r["unmeasured"] == [k for k, p in R.RULES[r["id"]]["params"].items() if p["label"] == "UNMEASURED"]
    assert d["ruleset_version"] == R.RULESET_VERSION and "Research. Unmeasured." in env["notes"][0]


def test_one_rule_equals_the_public_ruleset_and_forgives_case_and_the_live_version():
    pub = {r["id"]: r for r in R.public()["rules"]}
    with MF.runtime(clock=lambda: NOW):
        for rid in R.RULES:
            env = T.get_scan_rules(rule_id=rid)
            assert env["status"] == "ok" and env["data"]["rule"] == pub[rid] and env["data"]["ref"] == R.ref(rid)
            assert E.size_of(env["data"]) <= E.DATA_CAP_BYTES and E.wire_size(env) <= E.WIRE_CAP_BYTES
        assert T.get_scan_rules(rule_id="  sst-pp ")["data"]["rule"]["id"] == "SST-PP"
        assert T.get_scan_rules(rule_id=R.ref("SST-5W"))["status"] == "ok"
        assert T.get_scan_rules(rule_id="")["data"]["rules"]


@pytest.mark.parametrize("arg,code", [({"rule_id": "SST-PX"}, "unknown_rule"),
                                      ({"rule_id": "SST-PP@9.9.9"}, "version_mismatch"),
                                      ({"rule_id": 7}, "bad_type"), ({"rule_id": "PP; drop"}, "bad_value"),
                                      ({"rule_id": "SST-PP", "write": True}, "unknown_key")])
def test_NEGATIVE_a_bad_rule_argument_is_a_coded_bad_argument(arg, code):
    with MF.runtime(clock=lambda: NOW):
        env = T.get_scan_rules(**arg)
    assert env["status"] == "bad_argument" and env["error"]["code"] == code and env["data"] is None
    if code == "unknown_rule":
        assert env["error"]["did_you_mean"] == "SST-PP" and env["error"]["allowed"] == list(R.RULES)


def test_NEGATIVE_the_rules_tool_reads_no_store_even_when_mongo_is_down():
    fac = MF.Factory(db=MF.FakeDb(), ping_error=RuntimeError("down"))
    with MF.runtime(factory=fac, clock=lambda: NOW):
        env = T.get_scan_rules()
    assert env["status"] == "ok" and fac.made == [] and fac.db.write_calls() == []


# ════════════════════════════════════════════ get_ticker_context(section="short_term") ══════════════════════════
@pytest.mark.parametrize("sym", ["CUZ", "BRZE", "SGRY", "SMMT", "CALY", "COMP", "BRBR"])
def test_the_section_is_the_page_engine_for_one_name(sym):
    env = st(sym)
    got = sorted((r["rule"], r["state"], tuple(r["reasons"])) for r in rows_of(env))
    want = sorted((r["rule"], r["state"], tuple(r["reasons"])) for r in engine_rows(sym))
    assert env["status"] == "ok" and got == want
    d = env["data"]
    assert d["rules_sha"] == R.sha() == api_rules_sha() and d["header"] == BLD.HEADER
    assert all(r["rule_ref"] == R.ref(r["rule"]) for r in rows_of(env))
    assert d["rs"] == {"value": FX.scan_rows()[sym]["rs"], "source": "candidate_snapshots", "in_latest_scan": True}
    assert d["name"]["rs"] == FX.scan_rows()[sym]["rs"] and "symbol" not in rows_of(env)[0]


def test_NEGATIVE_the_market_state_is_null_with_a_reason_and_never_invented():
    env = st("CUZ")
    assert env["data"]["regime"] is None and env["null_reasons"]["data.regime"] == TC.SST_REGIME_NULL
    assert TC.SST_REGIME_NOTE in env["notes"]
    assert not any(F.MARKET_TEXT in r["reasons"] for r in rows_of(env))
    assert all(r["state"] == r["state_uncapped"] for r in rows_of(env))
    with MF.runtime(db=world(["CUZ"]), clock=lambda: NOW):
        bad = T.get_ticker_context(symbol="CUZ", section="short_term", regime="not_correction")
    assert bad["status"] == "bad_argument" and bad["error"]["code"] == "unknown_key"


def test_the_note_is_true_in_a_correction_the_page_caps_the_same_rows_at_watch(monkeypatch):
    """EXEL SST-5W (CUZ SST-MO until his answer 1, 2026-12-24: October's failed break now holds that row)."""
    from sepa.short_term import deals as DL
    unchecked = {(r["rule"], r["state"]) for r in rows_of(st("EXEL"))}
    assert ("SST-5W", "watch") in unchecked and ("SST-5W", "ready") not in unchecked, \
        "[2026-12-24, his answer 4] a name with no deal check is never Ready"
    real = DL.load()
    cleared = {**real, "records": real["records"] + [{"symbol": "EXEL", "status": "no_deal_found", "role": "unknown",
                                                     "known_from": "2026-12-24T00:00:00Z", "evidence": []}]}
    monkeypatch.setattr(DL, "load", lambda *a, **k: copy.deepcopy(cleared))
    mcp = {(r["rule"], r["state"]) for r in rows_of(st("EXEL"))}
    assert ("SST-5W", "ready") in mcp, "before the market cap (a dated no-deal review on file)"
    corr = engine_rows("EXEL", F.REGIME_CORRECTION)
    assert {r["state"] for r in corr if BLD.section_of(r["rule"]) in ("1", "2", "3")} <= {"watch", "forming"}
    assert any(F.MARKET_ONLY_TEXT in r["reasons"] for r in corr if r["rule"] == "SST-5W")


def test_NEGATIVE_a_pinned_name_is_never_ready_and_the_page_hides_it():
    env = st("BRZE")
    rows = rows_of(env)
    assert rows and not any(r["state"] in ("ready", "buy_ready") for r in rows)
    assert all("cash deal pending" in r["reasons"] for r in rows if BLD.section_of(r["rule"]) in ("1", "2", "3"))
    assert env["data"]["name"]["deal_status"] == "confirmed_cash"
    for sec in env["data"]["sections"]:
        if sec["rows"]:
            assert sec["page_default"]["shown_n"] == 0 and sec["page_default"]["hidden_by"].get("F1")
    sg = st("SGRY")
    assert all(s["page_default"]["hidden_by"].get("F1_contested") for s in sg["data"]["sections"] if s["rows"])
    assert "pinned" not in json.dumps(sg["data"]).lower()


@pytest.mark.parametrize("sym,pct", [("REPL", "16.4"), ("SMMT", "24.4")])
def test_NEGATIVE_a_stop_over_ten_percent_is_never_ready(sym, pct):
    pp = [r for r in rows_of(st(sym)) if r["rule"] == "SST-PP"][0]
    assert pp["state"] == "watch" and f"stop {pct}% away, over 10%" in pp["reasons"]
    assert pp["stop_pct"] > R.param("SST-F6", "stop_max_pct")


def test_NEGATIVE_a_possible_split_never_reaches_buy_ready():
    pp = [r for r in rows_of(st("SMMT")) if r["rule"] == "SST-PP"][0]
    assert "possible split" in pp["tags"] and pp["state"] != "buy_ready"


def test_NEGATIVE_unknown_rs_is_shown_never_a_fail():
    with_rs = rows_of(st("CUZ"))
    env = st("CUZ", db=world(["CUZ"], snaps=False))
    rows = rows_of(env)
    assert env["status"] == "ok" and env["data"]["rs"]["value"] is None
    assert env["null_reasons"]["data.rs.value"] == TC.SST_NOT_IN_SCAN
    assert {r["rule"] for r in rows} >= {r["rule"] for r in with_rs if r["rule"] not in ("SST-S5M", "SST-S5W")}
    assert env["data"]["name"]["type"] == BLD.TYPE_UNKNOWN
    assert sorted((r["rule"], r["state"]) for r in rows) == sorted((r["rule"], r["state"])
                                                                   for r in engine_rows("CUZ", snap=False))
    no_run = st("CUZ", db=world(["CUZ"], run=False))
    assert no_run["data"]["scan"] is None and no_run["null_reasons"]["data.rs.value"] == TC.SST_NO_RUN


def test_NEGATIVE_a_developing_bar_never_enters_the_answer():
    early = FX.epoch_et(date(2026, 12, 24), 12, 59)
    before_close = datetime(2026, 12, 24, 17, 59, 30, tzinfo=timezone.utc)       # 12:59:30 ET: session = 12-23
    with MF.runtime(db=world(["FAST"], cached_at=early), clock=lambda: before_close):
        env = T.get_ticker_context(symbol="FAST", section="short_term")
    n = env["data"]["name"]
    assert n["close_date"] == "2026-12-23" and n["developing"]["week"] is True
    assert env["freshness"]["closed_basis"] == "not_provable"
    after = st("FAST")
    assert after["data"]["name"]["close_date"] == "2026-12-24" and after["data"]["name"]["developing"]["week"] is False


def test_the_holiday_weeks_count_complete_with_their_own_session_count():
    wk = [r for r in rows_of(st("FAST")) if r["rule"] == "SST-5W"][0]["facts"]["weeks"]
    last, thanks = wk[-1], [w for w in wk if w["end"] == "2026-11-27"][0]
    assert (last["start"], last["end"], last["sessions_n"], last["market_days_n"], last["half_days_n"]) == \
        ("2026-12-21", "2026-12-24", 4, 4, 1)
    assert (thanks["sessions_n"], thanks["market_days_n"], thanks["half_days_n"]) == (4, 4, 1)


@pytest.mark.parametrize("kw,code", [({"cursor": "abc"}, "cursor_not_allowed"), ({"as_of": "2026-11-03"}, "unknown_key"),
                                     ({"date": "2026-11-03"}, "unknown_key"), ({"live": True}, "unknown_key")])
def test_NEGATIVE_look_ahead_and_paging_arguments_are_refused(kw, code):
    env = st("CUZ", **kw)
    assert env["status"] == "bad_argument" and env["error"]["code"] == code


def test_NEGATIVE_the_reader_refuses_a_cursor_on_the_section_itself():
    from mcp_rs import db as D
    with pytest.raises(T.BadArgument):
        TC.read(D.ReadDb(world(["CUZ"])), NOW, {"symbol": "CUZ", "section": "short_term", "cursor": "abc"})


def test_an_etf_is_empty_and_a_name_with_no_bars_is_no_data():
    spy = st("SPY")
    assert spy["status"] == "empty" and spy["data"]["etf"] is True and rows_of(spy) == []
    assert TC.SST_EMPTY in spy["notes"]
    none = st("ZZZZ", db=world(["CUZ"]))
    assert none["status"] == "no_data" and E.NO_DATA_NOTE in none["notes"] and none["data"] is None


def test_NEGATIVE_no_write_no_fetch_no_socket_no_market_state_no_scan_file(monkeypatch):
    calls = []

    def refuse(*a, **k):
        calls.append(a[:1])
        raise OSError("no network in this test")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    import setups.universe as U
    monkeypatch.setattr(U, "is_bull_regime", lambda *a, **k: calls.append("regime") or True)
    monkeypatch.setattr(BLD, "_load_scan", lambda: calls.append("scan_file"))
    db = world(["CUZ", "BRZE", "SMMT", "CALY"])
    with MF.runtime(db=db, clock=lambda: NOW):
        envs = [T.get_ticker_context(symbol=s, section="short_term") for s in ("CUZ", "BRZE", "SMMT", "CALY")]
        envs.append(T.get_scan_rules())
    assert calls == [] and db.write_calls() == []
    for env in envs:
        assert env["status"] == "ok"
        assert not any("refused" in n or "tried to fetch" in n for n in env["notes"]), env["notes"]


@pytest.mark.parametrize("sym", FX.names())
def test_every_frozen_name_fits_the_reply_caps_and_is_nan_free(sym):
    env = st(sym)
    assert env["status"] in ("ok", "empty", "no_data")
    assert E.size_of(env["data"]) <= E.DATA_CAP_BYTES and E.wire_size(env) <= E.WIRE_CAP_BYTES
    json.dumps(env, allow_nan=False)


def test_a_reply_over_the_cap_cuts_facts_first_and_says_so(monkeypatch):
    monkeypatch.setattr(E, "DATA_CAP_BYTES", 9_000)
    env = st("CUZ")
    cut = [r for r in rows_of(env) if r.get("facts_cut")]
    assert cut and all(r["facts"] is None and r["state"] and r["rule_ref"] for r in cut)
    assert any(n.startswith("cut to fit the reply cap: the facts of") for n in env["notes"])
    monkeypatch.setattr(E, "DATA_CAP_BYTES", 1)
    env = st("CUZ")
    assert all(r["facts"] is None for r in rows_of(env)) and rows_of(env)


def test_the_earnings_and_dilution_reads_equal_the_app_readers_on_the_same_store(monkeypatch):
    from mcp_rs import db as D
    from sepa import board_metrics as BM
    from sepa import earnings_watch as EW
    today = NOW.astimezone(TC.ET).date()
    cal = [{"_id": "CUZ", "next_date": (today + timedelta(days=10)).isoformat(), "when": "amc",
            "last_report": {"date": "2026-10-28", "when": "amc", "eps_actual": 0.7, "eps_estimate": 0.68,
                            "surprise_pct": 2.9}, "fetched_at": 1798000000},
           {"_id": "FAST", "next_date": (today + timedelta(days=40)).isoformat(), "when": "bmo"},
           {"_id": "YUM", "next_date": (today - timedelta(days=1)).isoformat()}]
    bm = [{"_id": "CUZ", "shares_yoy": {"pct": 1.2, "period": "FY"}, "fetched_at": 9e12}]
    db = world(["CUZ"], extra={"earnings_calendar": cal, "board_metrics": bm})
    rdb = D.ReadDb(db)
    rdb.bind(D.ReadLog())
    syms = ["CUZ", "FAST", "YUM"]
    got = TC.sst_gather(rdb, NOW)(syms)
    monkeypatch.setattr(EW, "_coll", lambda: rdb["earnings_calendar"])
    monkeypatch.setattr(EW, "_today_et", lambda: NOW.astimezone(TC.ET))
    want_next = {s: v for s, v in EW.bulk_map()["map"].items() if s in syms}
    assert got["next"] == want_next == {"CUZ": {"date": cal[0]["next_date"], "days_to": 10, "when": "amc"}}
    assert got["last"] == EW.last_report_map(syms)
    assert got["dilution"] == BM.snapshot(syms, db=rdb) and got["errors"] == {}
    assert db.write_calls() == []


# ════════════════════════════════════════════ limits, Massive, queued calls ═════════════════════════════════════
def test_NEGATIVE_the_public_facing_service_names_no_massive_key():
    text = "\n".join(ln.split(" #")[0] for ln in COMPOSE.read_text().splitlines() if not ln.lstrip().startswith("#"))
    block = text[text.index("\n  mcp-http:"):]
    nxt = re.search(r"\n  [a-z][a-z0-9_-]*:\n", block[1:])
    block = block[: nxt.start() + 1] if nxt else block
    assert "massive" not in block.lower() and "env_file" not in block
    mcp = text[text.index("\n  mcp:"):text.index("\n  mcp-http:")]
    assert "massive" not in mcp.lower() and "env_file" not in mcp


MASSIVE_PROBE = """
import sys
sys.path.insert(0, %r)
from tests import _mcp_rs_fakes as MF
from tests import test_sst_mcp as M
from mcp_rs import tools as T
def massive():
    return sorted(k for k in sys.modules if "massive" in k.lower() or "polygon" in k.lower())
with MF.runtime(db=M.world(["CUZ", "BRZE"]), clock=lambda: M.NOW):
    T.list_board(board="dual_momentum"); T.get_ticker_context(symbol="CUZ"); T.get_breakout_history(symbol="CUZ")
    old = massive()
    a = T.get_ticker_context(symbol="CUZ", section="short_term")["status"]
    b = T.get_ticker_context(symbol="BRZE", section="short_term")["status"]
    c = T.get_scan_rules()["status"]
    import massive_keys as K
    print(repr((old, massive(), a, b, c, K.stocks_key(), K.options_key())))
"""


def test_NEGATIVE_the_new_code_loads_no_massive_client_and_finds_no_key():
    """The eight older tools already load `massive_keys` (a key-NAME resolver, via sepa.universe); the new tool and
    section add no Massive module to that, and in the MCP's environment (no provider key) the key is empty."""
    for p in NEW_CODE:
        src = p.read_text()
        assert not re.search(r"^\s*(from|import)\s+\S*(massive|polygon)", src, re.I | re.M), p
    out = subprocess.run([sys.executable, "-c", MASSIVE_PROBE % str(BACKEND)], capture_output=True, text=True,
                         timeout=180, cwd=str(BACKEND),
                         env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
    assert out.returncode == 0, out.stderr[-800:]
    old, now, a, b, c, sk, ok = eval(out.stdout.strip().splitlines()[-1])        # noqa: S307 — our own repr
    assert now == old and (a, b, c) == ("ok", "ok", "ok")
    assert not sk and not ok
    assert not any(m.startswith("sepa.massive") for m in now)


def test_the_http_limits_are_unchanged():
    from mcp_rs import http_guard as G
    c = G.GuardConfig(tool_names=frozenset(T.TOOL_ARGS))
    assert (c.max_inflight, c.max_queue, c.queue_wait) == (4, 8, 20.0)
    assert "get_scan_rules" in c.tool_names and set(T.TOOL_ARGS) == set(T.TOOLS)


def _guard():
    from mcp_rs import http_guard as G
    from tests import test_mcp_http_guard_2026_12_24 as HG
    logs = HG.Logs()
    app = HG.App()
    g = G.Guard(app, HG.Verify(), G.GuardConfig(tool_names=frozenset(T.TOOL_ARGS), pre_auth_cap=1000,
                                                  bucket_cap=1000, global_cap=1000,
                                                  allowed_origins=(HG.GOOD_ORIGIN,)),
                configured=True, clock=HG.Clock(), logger=logs)
    return g, app, logs, HG


def test_a_get_scan_rules_call_carries_wait_ms_in_its_audit_line():
    g, app, logs, HG = _guard()
    try:
        r = HG.request(g, HG.rpc("tools/call", {"name": "get_scan_rules", "arguments": {"rule_id": ""}}))
        assert r.status == 200
        assert re.search(r"tool=get_scan_rules http=200 outcome=ok ms=\d+ wait_ms=\d+ resp_bytes=\d+$", logs.lines[-1])
    finally:
        g.close()


def test_a_queued_get_scan_rules_call_is_timed():
    g, app, logs, HG = _guard()
    blk = HG.Blocker()
    app.block = blk
    body = HG.rpc("tools/call", {"name": "get_scan_rules", "arguments": {}})

    async def call(b):
        sent = []

        async def send(m):
            sent.append(m)
        scope = {"type": "http", "method": "POST", "path": "/mcp", "raw_path": b"/mcp",
                 "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(b)).encode())],
                 "client": (HG.PEER, 1)}
        await g(scope, HG.HoldRecv(b), send)
        return HG.Resp(sent, None)

    async def go():
        first = [asyncio.ensure_future(call(HG.rpc())) for _ in range(g.cfg.max_inflight)]
        await HG._until(lambda: app.entered >= g.cfg.max_inflight)
        fifth = asyncio.ensure_future(call(body))
        await HG._until(lambda: g.queued == 1)
        await asyncio.sleep(0.03)
        blk.set()
        return await asyncio.gather(*first, fifth)
    try:
        res = asyncio.run(go())
        assert [r.status for r in res] == [200] * (g.cfg.max_inflight + 1)
        line = [ln for ln in logs.lines if "tool=get_scan_rules" in ln][-1]
        assert int(re.search(r"wait_ms=(\d+)", line).group(1)) >= 20
    finally:
        g.close()


def test_the_server_registers_nine_read_only_tools_and_says_the_market_state_is_null():
    from tests.test_mcp_rs_stdio_2026_12_24 import _module_consts, wrapper_params
    src = SERVER_PY.read_text()
    c = _module_consts(src)
    assert c["TOOL_NAMES"][-1] == "get_scan_rules" and set(c["TOOL_NAMES"]) == set(T.TOOL_ARGS)
    assert wrapper_params(src)["get_scan_rules"] == ("rule_id",)
    d = c["DESCRIPTIONS"]
    assert "not a buy signal" in d["get_scan_rules"] and "Reads no store" in d["get_scan_rules"]
    assert "market state is null" in d["get_ticker_context"] and "absence is not no news" in d["get_ticker_context"]
    assert "market state is null here" in c["INSTRUCTIONS"]
    assert "short_term" in T.TICKER_SECTIONS and "short_term" not in T.TICKER_CURSOR_SECTIONS


# ════════════════════════════════════════════ the acceptance script ═══════════════════════════════════════════
def _accept():
    spec = importlib.util.spec_from_file_location("sst_acceptance", ACCEPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_acceptance_covers_every_named_case_of_the_table():
    A = _accept()
    names = {n.split(" ")[0] for n, _f in A.CASES}
    assert names == set(A.TABLE_NAMES)
    assert "BRBR + 3" in {n for n, _f in A.CASES}
    assert set(A.TABLE_NAMES) <= set(FX.names())


def test_NEGATIVE_the_live_probe_only_reads():
    A = _accept()
    text = A.probe_text(A.TABLE_NAMES)
    ops = set(re.findall(r"\.(\w+)\(", text))
    assert ops <= {"find", "find_one", "getenv", "isoformat", "get", "append", "upper", "dumps", "loads"}, ops
    for w in A.WRITE_WORDS:
        assert w not in text, w
    assert "print(os" not in text and "environ" not in text


def test_the_live_reader_parses_the_probe_line_without_docker():
    A = _accept()
    d = FX.doc("CUZ")
    line = json.dumps({"prices": {"CUZ": {"cached_at": d["cached_at"],
                                          "bars": [[b["date"].isoformat(), b["open"], b["high"], b["low"], b["close"],
                                                    b["volume"]] for b in d["bars"]]}},
                       "run": {"_id": "r", "generated_at": SCAN_TS, "date_et": "2026-12-24"},
                       "snaps": {"CUZ": {"rs_rank": 72, "stage": 2, "trend": {"passed": 8, "pass_all": True}}}})
    seen = []
    data = A.read_live(["CUZ"], runner=lambda cmd, text: seen.append((cmd, text)) or ("noise\n" + line + "\n"))
    assert seen[0][0][:4] == ["docker", "exec", "-i", "-w"] and "cp" not in seen[0][0]
    m = data.meta("CUZ")
    assert len(m["frame"]) == len(FX.meta("CUZ")["frame"]) and data.snaps["CUZ"]["rs_rank"] == 72


def test_acceptance_on_the_frozen_bars_runs_every_case_and_the_mcp_equals_the_page(capsys):
    A = _accept()
    data = A.read_fixtures(A.TABLE_NAMES)
    run = A.Run(data, A.AS_OF)
    cases = A.run_cases(run)
    assert len(cases) == len(A.CASES) and all(c.checks for c in cases)
    assert not any("raised" in w for c in cases for _ok, w, _s in c.checks)
    cross = A.mcp_cross_check(data, NOW)
    assert cross and all(ok for _s, ok, _w in cross), [x for x in cross if not x[1]]
    rc = A.main(["--source", "fixtures", "--no-mcp"])
    assert rc in (0, 1)
    out = capsys.readouterr().out
    assert "cases:" in out and all(f" {c.name}" in out for c in cases)
    assert "bounce" not in out.lower()


# ════════════════════════════════════════════ refix 2026-12-24 ════════════════════════════════════════════════
def test_a_latched_price_cache_flag_is_reset_for_every_test():
    from sepa import prices
    assert prices._mongo_disabled is False
    env = st("FAST")
    assert env["status"] == "ok" and rows_of(env)


def test_NEGATIVE_stale_bars_list_nothing_in_sections_1_to_4_over_mcp():
    later = datetime(2027, 2, 10, 22, 0, tzinfo=timezone.utc)
    for sym in ("EXEL", "FAST", "CUZ"):
        fresh = st(sym)
        assert [r for r in rows_of(fresh) if r["rule"] != "SST-BT"], f"control: {sym} is listed on its session"
        with MF.runtime(db=world([sym]), clock=lambda: later):
            env = T.get_ticker_context(symbol=sym, section="short_term")
        assert env["data"]["session"] == "2027-02-10" and env["data"]["stale"] is True
        assert not [r for r in rows_of(env) if r["rule"] != "SST-BT"], rows_of(env)
        assert not [r for r in rows_of(env) if r["state"] in ("ready", "buy_ready")]
        assert TC.SST_STALE in env["notes"]
    assert st("FAST")["data"]["stale"] is False


def test_the_splits_on_file_are_read_through_the_read_only_handle_and_reach_the_detectors(monkeypatch):
    from sepa.short_term import cross as X
    seen = []
    real = X.split_read

    def spy(b, start, splits, end=None):
        seen.append(splits)
        return real(b, start, splits, end)
    monkeypatch.setattr(X, "split_read", spy)
    row = {"execution_date": "2020-01-02", "split_from": 1, "split_to": 2}
    db = world(["FAST"], extra={"si_share_basis": [{"_id": "FAST", "splits": {"rows": [row]}},
                                                   {"_id": "OTHER", "splits": {"rows": [row]}}]})
    env = st("FAST", db=db)
    assert env["status"] == "ok" and "si_share_basis" in env["source"]["collections"]
    assert env["data"]["splits_on_file"] == {"checked": True, "source": "si_share_basis", "names_with_splits": 1,
                                             "reason": None}
    assert seen and all(x == [row] for x in seen), seen
    assert "find" in db["si_share_basis"].read_calls
    assert BLD.SPLITS_NOT_CHECKED not in env["notes"]


def test_NEGATIVE_no_split_record_is_checked_with_none_on_file():
    env = st("FAST")
    assert env["data"]["splits_on_file"]["checked"] is True and env["data"]["splits_on_file"]["names_with_splits"] == 0
