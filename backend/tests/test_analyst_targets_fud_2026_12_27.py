"""🔭 Analyst targets — the stored FUD report status (spec analyst-targets rev 4 §3.10, Appendix D WP-2b).

Mongo is faked, and every write, provider or self-opened-handle path raises.
"""
from __future__ import annotations

import ast
import copy
import socket
from pathlib import Path

import pytest

from analyst_targets import fud as F
from chart_maps import news_fud
from mcp_rs.db import ReadDb
from sepa import prices
from tests.test_sepa_contracts import _attribution_violations

SRC = Path(F.__file__).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _nothing_leaves_the_process(monkeypatch):
    def refuse(name):
        def _r(*a, **k):
            raise AssertionError(f"forbidden call: {name}")
        return _r
    import requests
    import yfinance
    monkeypatch.setattr(socket.socket, "connect", refuse("socket.connect"))
    monkeypatch.setattr(requests.sessions.Session, "request", refuse("requests"))
    monkeypatch.setattr(yfinance, "Ticker", refuse("yfinance.Ticker"))
    monkeypatch.setattr(yfinance, "download", refuse("yfinance.download"))
    monkeypatch.setattr(news_fud, "_coll", refuse("news_fud._coll"))
    monkeypatch.setattr(news_fud, "ingest", refuse("news_fud.ingest"))
    monkeypatch.setattr(prices, "_get_mongo", refuse("prices._get_mongo"))


class OnlyFind:
    """Walks `claims.exposed.symbol` itself (the shared fake does not); anything but `find` raises."""

    def __init__(self, docs=(), fail_on=()):
        self.docs, self.fail_on, self.calls = list(docs), set(fail_on), []

    def find(self, q, projection):
        self.calls.append((q, projection))
        if len(self.calls) in self.fail_on:
            raise RuntimeError("mongodb://secret-host down")
        if not q:
            return [copy.deepcopy(d) for d in self.docs]
        assert list(q) == ["claims.exposed.symbol"]
        want = set(q["claims.exposed.symbol"]["$in"])
        return [copy.deepcopy(d) for d in self.docs
                if any(e["symbol"] in want for c in d["claims"] for e in c["exposed"])]

    def __getattr__(self, name):
        raise AssertionError(f"forbidden collection call: {name}")


def claim(i, *exposed, title=None):
    return {"id": f"c{i}", "order": i, "title": title or f"claim {i}", "label": "FUD", "verdict": "no", "md": "long text",
            "exposed": [{"symbol": s, "direction": d, "mechanism": f"why {s}"} for s, d in exposed]}


def report(run_id, *claims, at=1.0):
    return {"_id": run_id, "run_id": run_id, "date": run_id[:10], "written_at_epoch": at, "day": {"answer_md": "x"},
            "claims": list(claims)}


R1 = report("2026-12-03", claim(1, ("OLD", "hit"), ("ONDS", "hit")))
R2 = report("2026-12-10", claim(1, ("ONDS", "hit")))
R3 = report("2026-12-21", claim(1, ("AAA", "hit")), claim(2, ("ONDS", "lifted (weak link)"), title="Drone ban"), at=5.0)
R3B = report("2026-12-21-pm", *[claim(i, ("FIVE", "hit")) for i in range(1, 6)], claim(6, ("ONDSW", "hit"), ("low", "hit")), at=9.0)
DOCS = [R2, R3B, R1, R3]
SYMS = ["ONDS", "OLD", "FIVE", "NONE", "AAA"]


def read(docs=DOCS, syms=SYMS, **kw):
    return F.read_reports({news_fud.COLLECTION: OnlyFind(docs, **kw)}, syms)


def test_two_finds_and_the_projection():
    coll = OnlyFind(DOCS)
    got = F.read_reports({F.COLLECTION: coll}, SYMS + [None, ""])
    assert got["state"] == "ok" and [r["run_id"] for r in got["reports"]] == [
        "2026-12-21-pm", "2026-12-21", "2026-12-10", "2026-12-03"]
    (q1, p1), (q2, p2) = coll.calls
    assert q1 == {} and p1 == {"run_id": 1, "date": 1, "written_at_epoch": 1}
    assert q2 == {"claims.exposed.symbol": {"$in": sorted(SYMS)}}
    assert all(v == 1 for v in p2.values())
    assert not {"day", "claims", "claims.md"} & set(p2)


def test_named_in_several():
    b = F.fud_block("ONDS", read())
    assert (b["state"], b["run_id"], b["date"], b["older_reports"], b["claims_more"]) == ("named", "2026-12-21", "2026-12-21", 2, 0)
    assert b["claims"] == [{"title": "Drone ban", "label": "FUD", "direction": "lifted (weak link)", "mechanism": "why ONDS"}]
    assert b["text"] == 'named in FUD report 2026-12-21: "Drone ban" (lifted (weak link)) · also in 2 older reports'


def test_named_in_the_newest_and_in_an_older_one_only():
    five = F.fud_block("FIVE", read())
    assert five["run_id"] == "2026-12-21-pm" and [c["title"] for c in five["claims"]] == ["claim 1", "claim 2", "claim 3"]
    assert five["claims_more"] == 2 and five["older_reports"] == 0
    assert five["text"] == 'named in FUD report 2026-12-21: "claim 1" (hit) · +4 more claims'
    old = F.fud_block("OLD", read())
    assert (old["run_id"], old["older_reports"]) == ("2026-12-03", 0)


def test_NEG_only_an_exact_symbol_matches():
    r = read(syms=SYMS + ["ONDSW", "low", "LOW", "OND"])
    assert F.fud_block("ONDS", r)["run_id"] != "2026-12-21-pm"
    for s in ("LOW", "OND", "onds", None):
        assert F.fud_block(s, r)["state"] == "not_named"


def test_NEG_unread_is_never_not_named():
    not_named = F.fud_block("NONE", read())
    assert (not_named["state"], not_named["claims"]) == ("not_named", [])
    assert not_named["text"] == "no stored FUD report names it — not proof of no negative news"
    class Down:
        def __getitem__(self, name):
            raise RuntimeError("no handle")
    for r in (read(fail_on={1}), read(fail_on={2}), F.read_reports(Down(), SYMS), F.read_reports(None, SYMS), None, {}):
        b, h = F.fud_block("ONDS", r), F.head(r)
        assert (b["state"], b["text"]) == ("unread", "stored FUD reports could not be read")
        assert (h["state"], h["reports"]) == ("unread", None)
        assert "secret" not in repr((r, b, h))


def test_head():
    h = F.head(read())
    assert (h["state"], h["reports"], h["newest_run_id"], h["newest_date"]) == ("ok", 4, "2026-12-21-pm", "2026-12-21")
    assert h["text"] == ("FUD reports check market-wide claims. A name is listed when a claim could move it, up or down. "
                         "This is not a news check of that company.")
    e = F.head(read(docs=[]))
    assert (e["state"], e["reports"], e["newest_run_id"]) == ("empty", 0, None)


def test_attach_returns_new_rows():
    rows = [{"symbol": s, "math": {"ratio": 0.3}} for s in ("ONDS", "NONE")]
    before = copy.deepcopy(rows)
    out = F.attach(rows, read())
    assert rows == before and all("fud" not in r for r in rows)
    assert [r["fud"]["state"] for r in out] == ["named", "not_named"]
    assert all(a is not b for a, b in zip(rows, out))


def test_NEG_malformed_reports_do_not_raise():
    bad = {"state": "ok", "reports": [], "named": [{"run_id": "x", "claims": None}, {"run_id": "y", "claims": [None, {"exposed": 3}]},
                                                   {"run_id": "z", "claims": [{"exposed": [{"symbol": "ONDS"}, 4]}]}]}
    b = F.fud_block("ONDS", bad)
    assert b["state"] == "named" and b["run_id"] == "z" and "None" not in b["text"]


def test_NEG_no_write_and_no_verdict_key():
    coll = OnlyFind(DOCS)
    rdb = ReadDb({F.COLLECTION: coll})
    out = F.attach([{"symbol": "ONDS"}], F.read_reports(rdb, ["ONDS"]))
    assert len(coll.calls) == 2 and not rdb.current_log().refused
    fud = out[0]["fud"]
    assert set(fud) == {"state", "run_id", "date", "claims", "claims_more", "older_reports", "text"}
    assert set(fud["claims"][0]) == {"title", "label", "direction", "mechanism"}


def test_source():
    tree = ast.parse(SRC)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {"_coll", "ingest", "_get_mongo", "create_index", "replace_one", "update_one", "insert_one", "MongoClient"}
    got = {(n.module, a.name) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names if n.module.startswith("chart_maps")}
    assert got == {("chart_maps.news_fud", "COLLECTION"), ("chart_maps.news_fud", "order_key")}
    typed = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) in (int, float)}
    assert not typed & {5, 25, 100, 16, 157}
    assert "load_latest_shared" not in SRC and not _attribution_violations(SRC)
    for text in (F.HEAD_TEXT, F.EMPTY_TEXT, F.UNREAD_TEXT, F.NOT_NAMED_TEXT):
        assert "Bonde score" not in text and not _attribution_violations(text)
