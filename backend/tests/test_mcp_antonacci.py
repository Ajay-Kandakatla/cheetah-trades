"""WP-M: the Antonacci boards and Dual Momentum ids on the read-only MCP `list_board` (spec antonacci 2026-12-24 §7).

The page reply is built by the page's own code (`sepa.antonacci.api.antonacci_reply`) over WP-I's good world
(tests/test_antonacci_build.py: one CART card from SEPA Short Term's own entry, frozen ETF bars, a test map, a TEST
bill). That reply, stored as one `antonacci_snapshot` doc, is what the MCP reads: "page equals tool on one snapshot".
The store writer is WP-L (not built), so the doc here is put into an in-memory fake (tests/_mcp_rs_fakes.py) and every
read goes through `mcp_rs.db.ReadDb`, which refuses and records any write.

NEGATIVE cases are mandatory (Rule #6): the switch off reads NOTHING; no snapshot is `no_data`, never `empty`; an
error board is a fault; a row without its pivot / trend date has no id (never a guessed one); ids change with the
rules version; charts and sizes never ride a row; no Massive module is loaded.
"""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mcp_rs import db as D
from mcp_rs import envelope as E
from mcp_rs import lists as L
from mcp_rs import paging as PG
from sepa.antonacci import constants as K
from tests import _mcp_rs_fakes as F
from tests import test_antonacci_build as TB
from tests import test_dm_surfaces_v2_2026_12_24 as DV
from tests import test_mcp_ctx_lists_2026_12_24 as TL
from tests.test_antonacci_build import entry, etf_metas, stock_metas  # noqa: F401 — pytest fixtures (WP-I's world)
from tests.split_market_fixture import put_market  # noqa: F401 — pytest fixture
from tests.test_dm_surfaces_v2_2026_12_24 import reviewed  # noqa: F401 — pytest fixture (WP-C's reviewed deal file)

BACKEND = Path(__file__).resolve().parents[1]
MCP_NOW = datetime(2026, 12, 25, 4, 0, tzinfo=timezone.utc)
BOARDS = ("antonacci", "antonacci_industries")
NEW_CODE = (BACKEND / "mcp_rs" / "lists.py", BACKEND / "mcp_rs" / "tools.py", BACKEND / "mcp_rs" / "server.py")


@pytest.fixture(autouse=True)
def _flags(monkeypatch):
    monkeypatch.setattr(K, "ANTONACCI_ON", False)
    monkeypatch.setattr(K, "DM_V2_ON", False)
    L.reset_memo()
    yield
    L.reset_memo()


def page_reply(entry, stock_metas, etf_metas, monkeypatch, now=TB.NOW, **kw):
    """The page's own reply (switch on only while it is built)."""
    from sepa.antonacci import api as API
    monkeypatch.setattr(K, "ANTONACCI_ON", True)
    try:
        return API.antonacci_reply(now=now, readers=TB.world(entry, stock_metas, etf_metas, **kw))
    finally:
        monkeypatch.setattr(K, "ANTONACCI_ON", False)


def snap(reply: dict, sid: str = "snap-1", **extra) -> dict:
    return {"_id": sid, **copy.deepcopy(reply), **extra}


def rdb_with(*docs, fail=False):
    fake = F.fake_db({L.ANT_COLL: list(docs)}, fail_names=(L.ANT_COLL,) if fail else ())
    r = D.ReadDb(fake)
    r.bind(D.ReadLog())
    return r, fake


def read(rdb, board, now=MCP_NOW, **args):
    return L.read(rdb, now, dict(args, board=board))


def norm(o):
    """The wire form (what the client sees): JSON through the envelope's scrub."""
    return json.loads(json.dumps(E.scrub(o), default=str))


def on(monkeypatch):
    monkeypatch.setattr(K, "ANTONACCI_ON", True)


def strip(row: dict) -> dict:
    return {k: v for k, v in row.items() if k not in ("id", "group", "shown", "detail")}


@pytest.fixture()
def reply(entry, stock_metas, etf_metas, monkeypatch):
    return page_reply(entry, stock_metas, etf_metas, monkeypatch)


# ═══════════════════════════════════════════ registration ═══════════════════════════════════════════════════════
def test_both_boards_are_in_the_one_list_tool_and_the_enums_agree():
    from mcp_rs import tools as T
    assert set(BOARDS) <= set(L.BOARDS) and T.LIST_BOARDS == L.BOARDS
    assert {"stockfessor", "dual_momentum", "explosive_growth"} <= set(L.BOARDS)       # nothing dropped
    assert "list_board" in T.TOOL_ARGS and T.TOOL_ARGS["list_board"] == ("board", "limit", "cursor")  # no new tool
    assert set(L._READERS) == set(L.BOARDS)
    src = (BACKEND / "mcp_rs" / "server.py").read_text()
    assert "antonacci_industries" in src and '"antonacci"' not in src                   # enum is V.LIST_BOARDS


def test_NEGATIVE_an_unknown_board_word_is_still_refused():
    from mcp_rs import tools as T
    r, _ = rdb_with()
    for bad in ("antonacci_cards", "Antonacci", "antonacci "):
        with pytest.raises(T.BadArgument):
            read(r, bad)


# ═══════════════════════════════════════════ the switch ═════════════════════════════════════════════════════════
class Trap:
    """A database that must never be touched."""

    def __init__(self):
        self.hits = []

    def __getitem__(self, name):
        self.hits.append(name)
        raise AssertionError(f"read {name} while the switch is off")


@pytest.mark.parametrize("board", BOARDS)
def test_NEGATIVE_switch_off_answers_off_and_reads_nothing(board, reply):
    trap = Trap()
    res = L.read(trap, MCP_NOW, {"board": board})
    assert trap.hits == []
    assert res["status"] == "no_data" and res["data"]["state"] == "off" and res["data"]["rows"] == []
    assert res["notes"] == [L.ANT_OFF_NOTE] and res["null_reasons"] == {"data.rows": L.ANT_OFF_NOTE}
    r, fake = rdb_with(snap(reply))                       # a snapshot IS stored: off still serves nothing of it
    res = read(r, board)
    assert res["data"]["state"] == "off" and res["data"]["rows"] == [] and r.current_log().n_reads == 0
    assert fake[L.ANT_COLL].read_calls == []


def test_the_switch_is_read_at_call_time(reply, monkeypatch):
    r, _ = rdb_with(snap(reply))
    assert read(r, "antonacci")["data"]["state"] == "off"
    on(monkeypatch)
    assert read(r, "antonacci")["data"]["state"] == "ready"
    monkeypatch.setattr(K, "ANTONACCI_ON", False)
    assert read(r, "antonacci")["data"]["state"] == "off"
    assert K.ANTONACCI_ON is False


def test_NEGATIVE_the_switch_defaults_false_in_source():
    src = (BACKEND / "sepa" / "antonacci" / "constants.py").read_text()
    assert re.search(r"^ANTONACCI_ON = False$", src, re.M)


def test_through_the_tool_the_switch_off_envelope_is_no_data_off(reply):
    from mcp_rs import tools as T
    db = F.fake_db({L.ANT_COLL: [snap(reply)]})
    with F.runtime(db=db, clock=lambda: MCP_NOW):
        for b in BOARDS:
            env = T.list_board(board=b)
            assert env["status"] == "no_data" and env["data"]["state"] == "off", env
    assert db[L.ANT_COLL].read_calls == [] and db.write_calls() == []


@pytest.mark.parametrize("board", BOARDS)
def test_reader_contract_keys_on_both_boards_in_every_state(board, reply, monkeypatch):
    keys = {"status", "data", "coverage", "freshness", "source", "notes", "null_reasons", "error"}
    states = [("off", [snap(reply)])]
    for name, docs in states + [("none", []), ("ready", [snap(reply)]),
                                ("error", [{"_id": "e", "state": "error", "reason": "x"}])]:
        if name != "off":
            on(monkeypatch)
        r, _ = rdb_with(*docs)
        res = read(r, board)
        assert set(res) == keys, name
        assert res["source"]["board"] == board and res["data"]["board"] == board, name
        assert res["data"]["page"]["limit"] == L.DEFAULT_LIMIT and res["source"]["collections"] == [L.ANT_COLL]
        E.make(L.TOOL, res["status"], data=res["data"])                      # JSON-safe through the envelope
        monkeypatch.setattr(K, "ANTONACCI_ON", False)


# ═══════════════════════════════════════════ no snapshot / not ready / error ════════════════════════════════════
@pytest.mark.parametrize("board", BOARDS)
def test_NEGATIVE_no_snapshot_is_no_data_never_empty(board, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with()
    res = read(r, board)
    assert res["status"] == "no_data" and res["data"]["rows"] == [] and res["notes"] == [L.ANT_NO_SNAPSHOT]
    cur = PG.encode(L.TOOL, {"board": board}, {"stamp": "x|y", "after": "z"})
    with pytest.raises(PG.CursorError) as ei:
        read(r, board, cursor=cur)
    assert ei.value.code == "cursor_expired"


@pytest.mark.parametrize("board", BOARDS)
def test_NEGATIVE_a_stored_off_or_odd_doc_is_no_data(board, monkeypatch):
    on(monkeypatch)
    for doc in ({"_id": "s", "state": "off"}, {"_id": "s", "built_at": "2026-12-25T03:00:00Z"}):
        r, _ = rdb_with(doc)
        res = read(r, board)
        assert res["status"] == "no_data" and res["data"]["rows"] == []
        assert res["notes"] == [L.ANT_NOT_READY.format(state=doc.get("state"))]


@pytest.mark.parametrize("board", BOARDS)
def test_NEGATIVE_a_stored_error_board_is_a_fault_with_its_reason(board, monkeypatch):
    on(monkeypatch)
    err = {"_id": "s-err", "state": "error", "view": "antonacci", "header": "Research. Unmeasured. No proven edge.",
           "reason": "price store not readable: BarsUnavailable", "built_at": "2026-12-25T03:00:00Z"}
    r, _ = rdb_with(err)
    res = read(r, board)
    assert res["status"] == "fault" and res["data"]["rows"] == []
    assert res["error"]["code"] == "source_fault" and "price store not readable" in res["error"]["message"]


def test_NEGATIVE_a_read_fault_raises_and_is_logged_never_an_empty_board(monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(fail=True)
    with pytest.raises(RuntimeError):
        read(r, "antonacci")
    assert r.current_log().faults


# ═══════════════════════════════════════════ page equals tool ═══════════════════════════════════════════════════
def test_page_equals_tool_on_one_snapshot_candidates(reply, monkeypatch):
    assert reply["state"] == "ready" and [c["symbol"] for c in reply["cards"]] == ["CART"]
    on(monkeypatch)
    r, fake = rdb_with(snap(reply))
    res = read(r, "antonacci", limit=50)
    d = res["data"]
    assert res["status"] == "ok"
    by = {}
    for row in d["rows"]:
        by.setdefault(row["group"], []).append(row)
    page_cards = norm(reply["cards"])
    for c in page_cards:
        c.get("entry", {}).pop("size", None)
    assert by["card"][0]["section"] == reply["cards"][0]["section"]              # SST's own section is kept
    served_cards = [strip(x) for x in norm(by["card"])]
    assert len(served_cards) == len(page_cards)
    for got, want in zip(served_cards, page_cards):
        assert set(got) == set(want)
        assert {k: got[k] for k in got if got[k] != want[k]} == {}
    for section in ("blocked_by_market", "needs_deal_check"):
        assert [strip(x) for x in norm(by.get(section, []))] == norm(reply["folds"][section])
    assert d["rules_version"] == reply["rules_version"] and d["basis"] == reply["basis"]
    assert d["as_of"] == reply["as_of"] == "2026-12-24"
    assert L._utc(d["built_at"]) == L._utc(reply["built_at"]) and d["snapshot_id"] == "snap-1"
    assert d["bill_as_of"] == reply["bill"]["as_of"]
    assert norm(d["spy_vs_bill"]) == norm(reply["reads"]["spy_vs_bill"])
    assert norm(d["house_market_state"]) == norm(reply["reads"]["house_market"])
    assert d["measured"] == L.ANT_MEASURED == "UNMEASURED"
    assert d["header"] == reply["header"] and d["subtitle"] == reply["subtitle"]
    assert norm(d["empty_reason"]) == norm(reply["empty_reason"]) and norm(d["gates"]) == norm(reply["gates"])
    assert res["coverage"]["cards_n"] == len(reply["cards"]) and res["coverage"]["funnel"] == norm(reply["funnel"])
    assert res["coverage"]["qualified_n"] == reply["qualified_n"]
    assert res["freshness"]["built_at"] == d["built_at"] and res["freshness"]["snapshot_id"] == "snap-1"
    assert r.current_log().refused == [] and r.current_log().stray == [] and fake.write_calls() == []
    assert fake[L.ANT_COLL].read_calls == ["find_one"]                        # one read, nothing else


def test_page_equals_tool_on_one_snapshot_industries(reply, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))
    res = read(r, "antonacci_industries", limit=50)
    rows = res["data"]["rows"]
    assert res["status"] == "ok"
    every = norm(reply["universe"]["industries_all"])
    assert sorted((strip(x) for x in norm(rows)), key=lambda x: x["etf"]) == sorted(every, key=lambda x: x["etf"])
    shown = [x for x in rows if x["shown"]]
    assert [x["etf"] for x in shown] == [i["etf"] for i in reply["industries"]] and shown
    assert rows[:len(shown)] == shown                                              # shown first, in page order
    assert [norm(x["detail"]) for x in shown] == norm(reply["industries"])
    assert all(x["detail"] is None for x in rows if not x["shown"])
    assert res["coverage"]["industries_n"] == len(every)
    assert res["coverage"]["qualifying_n"] == reply["industries_qualifying_n"]
    assert res["data"]["etf_as_of"] == min(i["state"]["as_of"] for i in reply["industries"])


def test_through_the_tool_both_boards_fit_the_envelope_and_never_carry_charts(reply, monkeypatch):
    from mcp_rs import tools as T
    assert reply["charts"]                                                        # the page reply HAS charts
    on(monkeypatch)
    db = F.fake_db({L.ANT_COLL: [snap(reply)]})
    with F.runtime(db=db, clock=lambda: MCP_NOW):
        for b in BOARDS:
            env = T.list_board(board=b)
            assert env["status"] == "ok", env
            assert E.wire_size(env) <= E.WIRE_CAP_BYTES
            keys = {k for k, _ in F.walk_keys(env["data"])}
            assert "charts" not in keys and "bars" not in keys and "markers" not in keys
            assert ("b" + "ounc") not in json.dumps(env).lower()
    assert db.write_calls() == []


def test_NEGATIVE_no_size_account_order_or_push_field_rides_a_row(reply, monkeypatch):
    assert reply["cards"][0]["entry"]["size"] == "no budget set"                 # on the page …
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))
    for b in BOARDS:
        res = read(r, b, limit=50)
        keys = {k for k, _ in F.walk_keys(res["data"])}
        assert not keys & {"size", "account", "order", "orders", "push", "qty", "shares", "notional"}, keys
    row = read(r, "antonacci", limit=50)["data"]["rows"][0]
    assert "size" not in row["entry"] and row["entry"]["stop"] == reply["cards"][0]["entry"]["stop"]  # … not here


def test_NEGATIVE_the_snapshot_reader_drops_charts_even_when_the_store_ignores_the_projection(reply, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))                                   # the fake store ignores projections
    doc, early = L._ant_snapshot(r, "antonacci", 20, None)
    assert early is None and "charts" not in doc and L.ANT_PROJ == {"charts": 0}


def test_shown_industries_come_first_in_the_pages_own_order_whatever_it_is(reply, monkeypatch):
    assert len(reply["industries"]) >= 2
    on(monkeypatch)
    for order in (reply["industries"], list(reversed(reply["industries"]))):
        r, _ = rdb_with(snap(reply, industries=copy.deepcopy(order)))
        rows = read(r, "antonacci_industries", limit=50)["data"]["rows"]
        assert [x["etf"] for x in rows[:len(order)]] == [i["etf"] for i in order]


def test_etf_as_of_is_the_oldest_shown_etf_bar_day_and_a_snapshot_value_wins(reply, monkeypatch):
    on(monkeypatch)
    ind = copy.deepcopy(reply["industries"])
    ind[-1]["state"]["as_of"] = "2026-12-01"
    r, _ = rdb_with(snap(reply, industries=ind))
    assert read(r, "antonacci")["data"]["etf_as_of"] == "2026-12-01"
    r, _ = rdb_with(snap(reply, industries=ind, etf_as_of="2026-12-23"))
    assert read(r, "antonacci")["data"]["etf_as_of"] == "2026-12-23"
    r, _ = rdb_with(snap(reply, industries=[]))
    res = read(r, "antonacci")
    assert res["data"]["etf_as_of"] is None and res["null_reasons"]["data.etf_as_of"] == L.ANT_HEAD_NULL["etf_as_of"]


def test_the_newest_snapshot_is_served(reply, monkeypatch):
    on(monkeypatch)
    old = snap(reply, "old", built_at="2026-12-23T22:00:00Z")
    new = snap(reply, "new", built_at="2026-12-24T22:30:00Z")
    r, _ = rdb_with(old, new)
    assert read(r, "antonacci")["data"]["snapshot_id"] == "new"


# ═══════════════════════════════════════════ empty board ════════════════════════════════════════════════════════
def test_NEGATIVE_a_built_board_with_no_card_is_empty_with_the_page_reason(entry, stock_metas, etf_metas, monkeypatch):
    rep = page_reply(entry, stock_metas, etf_metas, monkeypatch,
                     market=lambda: {"state": "correction", "read": True, "reason": "house market in correction"})
    assert rep["cards"] == [] and rep["empty_reason"]
    on(monkeypatch)
    r, _ = rdb_with(snap(rep))
    res = read(r, "antonacci", limit=50)
    assert res["status"] == "empty" and norm(res["data"]["empty_reason"]) == norm(rep["empty_reason"])
    assert all(x["group"] != "card" for x in res["data"]["rows"])
    assert [x["symbol"] for x in res["data"]["rows"] if x["group"] == "blocked_by_market"] == \
        [x["symbol"] for x in rep["folds"]["blocked_by_market"]]
    assert res["coverage"]["cards_n"] == 0


def test_NEGATIVE_cards_but_no_reason_and_no_cards_and_no_reason_are_both_explained(reply, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))
    assert read(r, "antonacci")["null_reasons"]["data.empty_reason"] == L.ANT_HAS_CARDS
    bare = snap(reply, cards=[], folds={}, empty_reason=None)
    r, _ = rdb_with(bare)
    res = read(r, "antonacci")
    assert res["status"] == "empty" and res["null_reasons"]["data.empty_reason"] == L.ANT_NO_EMPTY_REASON


# ═══════════════════════════════════════════ ids ════════════════════════════════════════════════════════════════
def _pivoted(reply, day="2026-11-20"):
    out = copy.deepcopy(reply)
    for c in out["cards"]:
        c["pivot_set_on"] = day
    return out


def test_candidate_id_format_from_the_rows_own_pivot_date(reply, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(snap(_pivoted(reply)))
    row = [x for x in read(r, "antonacci")["data"]["rows"] if x["group"] == "card"][0]
    assert row["id"] == f"ant:{reply['rules_version']}:CART:{row['rule']}:2026-11-20"
    assert row["id"] == L.ANT_CAND_ID.format(rules_version=reply["rules_version"], symbol="CART", rule=row["rule"],
                                             pivot_date="2026-11-20")


def _unpivoted(reply):
    out = copy.deepcopy(reply)
    for c in out["cards"] + out["folds"]["blocked_by_market"] + out["folds"]["needs_deal_check"]:
        c.pop("pivot_set_on", None)
    return out


def test_the_page_card_carries_the_sst_rows_pivot_date_so_the_id_is_not_null(reply, monkeypatch):
    """Refix 2026-12-25 (WP-I): candidates._card / _fold_row pass SST's `pivot_set_on` through."""
    assert reply["cards"][0]["pivot_set_on"] and reply["cards"][0]["pivot"]
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))
    res = read(r, "antonacci", limit=50)
    card = [x for x in res["data"]["rows"] if x["group"] == "card"][0]
    assert card["id"] == f"ant:{reply['rules_version']}:CART:{card['rule']}:{reply['cards'][0]['pivot_set_on']}"


def test_NEGATIVE_a_row_without_its_pivot_date_has_no_id_never_a_guessed_one(reply, monkeypatch):
    reply = _unpivoted(reply)
    assert "pivot_set_on" not in reply["cards"][0] and reply["cards"][0]["pivot"]
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))
    res = read(r, "antonacci", limit=50)
    assert all(x["id"] is None for x in res["data"]["rows"])
    assert res["null_reasons"]["rows[].id"] == L.ANT_NO_PIVOT_DATE
    for bad in ({"symbol": "CART", "rule": "SST-5W", "pivot_set_on": "11/20/2026"},
                {"symbol": "CART", "rule": None, "pivot_set_on": "2026-11-20"},
                {"symbol": "", "rule": "SST-5W", "pivot_set_on": "2026-11-20"},
                {"symbol": "CART", "rule": "SST-5W", "pivot_set_on": None, "pivot": 58.34}):
        assert L.ant_candidate_id(reply["rules_version"], bad) is None, bad
    assert L.ant_candidate_id(None, {"symbol": "CART", "rule": "SST-5W", "pivot_set_on": "2026-11-20"}) is None


def test_ids_are_stable_across_rebuilds_and_snapshots_differ(entry, stock_metas, etf_metas, monkeypatch):
    a = page_reply(entry, stock_metas, etf_metas, monkeypatch, now=TB.NOW)
    b = page_reply(entry, stock_metas, etf_metas, monkeypatch, now=TB.NOW + timedelta(minutes=40))
    assert a["built_at"] != b["built_at"]
    on(monkeypatch)
    ids = []
    for sid, rep in (("s-a", a), ("s-b", b)):
        r, _ = rdb_with(snap(_pivoted(rep), sid))
        cand = read(r, "antonacci", limit=50)
        ind = read(r, "antonacci_industries", limit=50)
        assert cand["data"]["snapshot_id"] == sid
        ids.append(([x["id"] for x in cand["data"]["rows"] if x["id"]], [x["id"] for x in ind["data"]["rows"]]))
    assert ids[0] == ids[1] and ids[0][0] and any(ids[0][1])


def test_NEGATIVE_ids_differ_across_rules_versions_and_bases(reply, monkeypatch):
    on(monkeypatch)
    got = {}
    for rv in (reply["rules_version"], "zarattini-antonacci-channel/2/price"):
        r, _ = rdb_with(snap(_pivoted(reply), rules_version=rv))
        c = [x["id"] for x in read(r, "antonacci")["data"]["rows"] if x["group"] == "card"]
        i = [x["id"] for x in read(r, "antonacci_industries", limit=50)["data"]["rows"] if x["id"]]
        got[rv] = (c, i)
    a, b = got.values()
    assert a[0] and b[0] and not set(a[0]) & set(b[0])
    assert a[1] and b[1] and not set(a[1]) & set(b[1])
    row = {"etf": "XBI", "entry_date": "2026-11-30"}
    assert L.ant_industry_id("v", "price", row) != L.ant_industry_id("v", "total_return", row)


def test_industry_id_format_and_NEGATIVE_no_trend_no_id(reply, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))
    res = read(r, "antonacci_industries", limit=50)
    rows = res["data"]["rows"]
    with_date = [x for x in rows if x.get("entry_date")]
    without = [x for x in rows if not x.get("entry_date")]
    assert with_date and without                                               # XBI active; XOP inactive
    for x in with_date:
        assert x["id"] == f"ant-ind:{reply['rules_version']}:{reply['basis']}:{x['etf']}:{x['entry_date'][:10]}"
    assert all(x["id"] is None for x in without)
    assert res["null_reasons"]["rows[].id"] == L.ANT_NO_TREND_DATE
    assert L.ant_industry_id(reply["rules_version"], None, {"etf": "XBI", "entry_date": "2026-11-30"}) is None


# ═══════════════════════════════════════════ timestamps and nulls ═══════════════════════════════════════════════
def test_timestamps_are_served_and_every_null_header_field_has_a_reason(reply, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(snap(reply))
    for b in BOARDS:
        res = read(r, b, limit=50)
        d = res["data"]
        for k in ("snapshot_id", "rules_version", "basis", "as_of", "scan_generated_at", "built_at", "bill_as_of",
                  "etf_as_of", "spy_vs_bill", "house_market_state", "measured"):
            assert k in d, k
            if d[k] is None:
                assert f"data.{k}" in res["null_reasons"], k
        assert d["scan_generated_at"] is None                                  # the page reply carries no scan stamp
        assert d["built_age_sec"] == int((MCP_NOW - L._utc(reply["built_at"])).total_seconds())


def test_a_snapshot_with_its_own_scan_stamp_and_verdict_serves_them(reply, monkeypatch):
    on(monkeypatch)
    r, _ = rdb_with(snap(reply, scan_generated_at=1798146082, measured="NULL (study 2027-02-01)"))
    d = read(r, "antonacci")["data"]
    assert d["scan_generated_at"] == datetime.fromtimestamp(1798146082, tz=timezone.utc).isoformat()
    assert d["measured"] == "NULL (study 2027-02-01)"


# ═══════════════════════════════════════════ paging ═════════════════════════════════════════════════════════════
@pytest.mark.parametrize("board", BOARDS)
def test_paging_walks_every_row_once_and_a_new_snapshot_expires_the_cursor(board, entry, stock_metas, etf_metas,
                                                                          monkeypatch):
    rep = page_reply(entry, stock_metas, etf_metas, monkeypatch,
                     market=lambda: {"state": "correction", "read": True, "reason": "house market in correction"})
    full = copy.deepcopy(rep)
    full["cards"] = copy.deepcopy(page_reply(entry, stock_metas, etf_metas, monkeypatch)["cards"])
    on(monkeypatch)
    r, fake = rdb_with(snap(full))
    whole = read(r, board, limit=50)["data"]["rows"]
    assert len(whole) >= 2
    got, cur = [], ""
    while True:
        res = read(r, board, limit=1, cursor=cur)
        got.extend(res["data"]["rows"])
        cur = res["data"]["page"]["next_cursor"]
        if not res["data"]["page"]["has_more"]:
            break
    assert got == whole
    first = read(r, board, limit=1)
    fake[L.ANT_COLL].docs["newer"] = snap(full, "newer", built_at="2026-12-25T03:59:00Z")
    with pytest.raises(PG.CursorError) as ei:
        read(r, board, limit=1, cursor=first["data"]["page"]["next_cursor"])
    assert ei.value.code == "cursor_expired"


# ═══════════════════════════════════════════ Dual Momentum ids (WP-C's, pinned here) ════════════════════════════
def test_dual_momentum_ids_are_versioned_stable_across_rebuilds_and_stamped(reviewed, monkeypatch, put_market):  # noqa: F811,E501
    """WP-C built the ids (`dm:{version}:{scan_run_id}:{SYMBOL}`); pinned here as spec §7 asks: the same id on a
    rebuild (memo dropped), a different id per version, and the scan stamp and build time served beside them."""
    docs = DV._docs()
    put_market()                                                               # 2026-12-25: the only proof of splits
    out = {}
    for ver, flag in (("v1", False), ("v2", True)):
        monkeypatch.setattr(K, "DM_V2_ON", flag)
        runs = []
        for _ in range(2):                                                     # a rebuild: the memo dropped
            L.reset_memo()
            res = TL.read(TL.rdb_of(F.fake_db(copy.deepcopy(docs))), DV.NOW, board="dual_momentum", limit=50)
            assert res["data"]["served_version"] == ver
            assert res["freshness"]["scan_generated_at"] and res["freshness"]["computed_at"]
            runs.append([x["id"] for x in res["data"]["rows"]])
        assert runs[0] == runs[1] and runs[0], ver
        assert all(i.startswith(f"dm:{ver}:run1:") for i in runs[0])
        out[ver] = runs[0]
    assert not set(out["v1"]) & set(out["v2"])


# ═══════════════════════════════════════════ no Massive, no engine, read-only ═══════════════════════════════════
PROBE = """
import sys, json
sys.path.insert(0, %r)
from mcp_rs import db as D, lists as L
from sepa.antonacci import constants as K
from tests import _mcp_rs_fakes as F
from datetime import datetime, timezone
doc = json.loads(%r)
def bad():
    return sorted(k for k in sys.modules if "massive" in k.lower() or "polygon" in k.lower()
                  or k.startswith("sepa.short_term") or k in ("sepa.antonacci.build", "sepa.antonacci.candidates",
                                                               "sepa.scanner", "sepa.prices"))
before = bad()
K.ANTONACCI_ON = True
r = D.ReadDb(F.fake_db({L.ANT_COLL: [doc]})); r.bind(D.ReadLog())
now = datetime(2026, 12, 25, 4, 0, tzinfo=timezone.utc)
st = [L.read(r, now, {"board": b})["status"] for b in ("antonacci", "antonacci_industries")]
print(repr((before, bad(), st, r.current_log().refused)))
"""


def test_NEGATIVE_the_antonacci_read_loads_no_massive_client_no_engine_and_writes_nothing(reply):
    for p in NEW_CODE:
        assert not re.search(r"^\s*(from|import)\s+\S*(massive|polygon)", p.read_text(), re.I | re.M), p
    doc = json.dumps(norm(snap(reply)))
    out = subprocess.run([sys.executable, "-c", PROBE % (str(BACKEND), doc)], capture_output=True, text=True,
                         timeout=180, cwd=str(BACKEND), env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
    assert out.returncode == 0, out.stderr[-800:]
    before, after, st, refused = eval(out.stdout.strip().splitlines()[-1])     # noqa: S307 — our own repr
    assert st == ["ok", "ok"] and refused == []
    assert after == before, set(after) - set(before)
