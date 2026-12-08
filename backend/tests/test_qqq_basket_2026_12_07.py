"""QQQ basket and weights (spec qqqflow §3.1 / §4.1, 2026-12-07).

The conftest does NOT refuse curl_cffi: this file opens with an autouse fixture that ASSIGNS a raising refuser
(a BaseException, so `except Exception` cannot swallow it) to `qqq_basket._http`, and turns Mongo into "no mongo".
A test that wants an outside answer installs its own fake; Mongo is the in-memory FakeColl below.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from orderflow import qqq_basket as Q

FIXTURE = Path(__file__).parent / "fixtures" / "qqq_holdings_2026_12_04.json"
REAL_HTTP = Q._http                                    # the seam itself, read before the refuser goes in

TOP20 = ["AAPL", "NVDA", "MSFT", "AMZN", "MU", "TSLA", "AMD", "META", "GOOGL", "GOOG",
         "AVGO", "CSCO", "PLTR", "PANW", "INTC", "CRWD", "TXN", "AMAT", "LRCX", "KLAC"]
LEFT_OUT = ["WMT", "SPCX", "COST", "AMGN", "LIN", "NFLX", "GILD", "PEP"]


class RefusedHTTP(BaseException):
    """Any outside call from this file is a test bug."""


@pytest.fixture(autouse=True)
def _no_outside(monkeypatch):
    calls = []

    def refuse(*a, **k):
        calls.append((a, k))
        raise RefusedHTTP("qqq_basket._http is refused in tests — install a fake")
    monkeypatch.setattr(Q, "_http", refuse)
    monkeypatch.setattr(Q, "_coll", lambda: None)
    yield calls


# ── fakes ────────────────────────────────────────────────────────────────────
class _Res:
    def __init__(self, upserted_id=None, matched=0):
        self.upserted_id = upserted_id
        self.matched_count = matched
        self.modified_count = matched


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def sort(self, key, direction):
        self._docs = sorted(self._docs, key=lambda d: d.get(key), reverse=direction < 0)
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(copy.deepcopy(self._docs))


def _match(doc, q):
    for k, cond in q.items():
        v = doc.get(k)
        if isinstance(cond, dict):
            for op, x in cond.items():
                if v is None:
                    return False
                if op == "$lt" and not v < x:
                    return False
                if op == "$lte" and not v <= x:
                    return False
        elif v != cond:
            return False
    return True


class FakeColl:
    def __init__(self, docs=()):
        self.docs = {d["_id"]: copy.deepcopy(d) for d in docs}
        self.writes = []

    def find_one(self, q):
        for d in self.docs.values():
            if _match(d, q):
                return copy.deepcopy(d)
        return None

    def find(self, q):
        return _Cursor([d for d in self.docs.values() if _match(d, q)])

    def update_one(self, q, upd, upsert=False):
        self.writes.append((copy.deepcopy(q), copy.deepcopy(upd)))
        hit = next((d for d in self.docs.values() if _match(d, q)), None)
        if hit is None:
            if not upsert:
                return _Res()
            hit = {k: v for k, v in q.items() if not isinstance(v, dict)}
            hit.update(upd.get("$setOnInsert", {}))
            self.docs[hit["_id"]] = hit
            created = True
        else:
            created = False
        hit.update(upd.get("$set", {}))
        for k, v in upd.get("$inc", {}).items():
            hit[k] = hit.get(k, 0) + v
        return _Res(upserted_id=hit["_id"] if created else None, matched=0 if created else 1)


class Resp:
    def __init__(self, status=200, payload=None, raise_json=False):
        self.status_code = status
        self._payload = payload
        self._raise = raise_json

    def json(self):
        if self._raise:
            raise ValueError("not json")
        return copy.deepcopy(self._payload)


def raw_doc():
    return json.loads(FIXTURE.read_text())


def http_answering(resp, calls=None):
    def fake(url, *, headers, impersonate, timeout):
        if calls is not None:
            calls.append({"url": url, "headers": headers, "impersonate": impersonate, "timeout": timeout})
        return resp
    return fake


def stored(day, parsed=None, as_of=None):
    p = parsed or Q.parse_holdings(raw_doc())
    return {"_id": day, "source": "live", "fetched_at": 1, "as_of": as_of or p["as_of"],
            "n_rows": p["n_rows"], "weight_sum_pct": p["weight_sum_pct"], "rows": p["rows"]}


def with_coll(monkeypatch, coll):
    monkeypatch.setattr(Q, "_coll", lambda: coll)
    return coll


# ── parse ────────────────────────────────────────────────────────────────────
def test_parses_the_fixture():
    p = Q.parse_holdings(raw_doc())
    assert p["n_rows"] == 101
    assert p["weight_sum_pct"] == pytest.approx(99.87, abs=0.005)
    assert p["as_of"] == "2026-12-04"
    assert p["rows"][0]["symbol"] == "AAPL" and p["rows"][0]["weight_pct"] == 8.65509
    assert {r["type"] for r in p["rows"]} <= set(Q.EQUITY_TYPE_CODES)


def test_snapshot_is_the_fixture():
    assert Q.SNAPSHOT_PATH.read_bytes() == FIXTURE.read_bytes()
    assert Q.load_snapshot() == Q.parse_holdings(raw_doc())


def test_non_equity_rows_dropped():
    doc = raw_doc()
    codes = [h["securityTypeCode"] for h in doc["holdings"]]
    assert {"IFUT", "CURR", "CURRCOL", "SYN"} <= set(codes) and len(codes) == 106
    p = Q.parse_holdings(doc)
    assert p["n_rows"] == sum(1 for c in codes if c in Q.EQUITY_TYPE_CODES) == 101
    for code in ("IFUT", "CURR", "CURRCOL", "SYN"):
        only = {"effectiveBusinessDate": "2026-12-04",
                "holdings": [{**doc["holdings"][0], "ticker": "ZZZ", "securityTypeCode": code}]}
        assert Q.parse_holdings(only) is None


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), 0, 0.0, -1.5, "x", True])
def test_bad_weight_rows_dropped(bad):
    doc = raw_doc()
    doc["holdings"][0]["percentageOfTotalNetAssets"] = bad          # AAPL
    p = Q.parse_holdings(doc)
    assert p["n_rows"] == 100
    assert "AAPL" not in {r["symbol"] for r in p["rows"]}


def test_empty_ticker_dropped():
    doc = raw_doc()
    doc["holdings"][0]["ticker"] = "  "
    assert Q.parse_holdings(doc)["n_rows"] == 100


@pytest.mark.parametrize("doc", [{}, {"holdings": []}, {"holdings": "x"}, "<html>blocked</html>", None, []])
def test_empty_or_html_body_parses_to_none(doc):
    assert Q.parse_holdings(doc) is None


def test_fetch_uses_the_one_seam_with_the_constants(monkeypatch):
    calls = []
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, raw_doc()), calls))
    assert Q.fetch_holdings_live()["effectiveBusinessDate"] == "2026-12-04"
    assert calls == [{"url": Q.HOLDINGS_URL, "headers": Q.HOLDINGS_HEADERS,
                      "impersonate": Q.HOLDINGS_IMPERSONATE, "timeout": Q.HOLDINGS_TIMEOUT_SEC}]


@pytest.mark.parametrize("resp", [Resp(406, raw_doc()), Resp(200, raise_json=True), Resp(200, ["not", "a dict"]),
                                  Resp(500, None)])
def test_fetch_non_200_or_non_json_is_none(monkeypatch, resp):
    monkeypatch.setattr(Q, "_http", http_answering(resp))
    assert Q.fetch_holdings_live() is None


def test_fetch_exception_is_none(monkeypatch):
    def boom(*a, **k):
        raise TimeoutError("slow")
    monkeypatch.setattr(Q, "_http", boom)
    assert Q.fetch_holdings_live() is None


def test_real_seam_calls_curl_cffi_with_chrome(monkeypatch):
    import curl_cffi.requests as cr
    seen = {}

    def fake_get(url, **kw):
        seen.update(kw, url=url)
        return "resp"
    monkeypatch.setattr(cr, "get", fake_get)
    assert REAL_HTTP(Q.HOLDINGS_URL, headers=Q.HOLDINGS_HEADERS, impersonate="chrome", timeout=25) == "resp"
    assert seen == {"url": Q.HOLDINGS_URL, "headers": Q.HOLDINGS_HEADERS, "impersonate": "chrome", "timeout": 25}


# ── basket ───────────────────────────────────────────────────────────────────
def _snap_holdings():
    return {**Q.load_snapshot(), "source": "snapshot", "note": None}


def test_default_basket_on_the_12_04_file():
    b = Q.build_basket(_snap_holdings(), "2026-12-07")
    assert [x["symbol"] for x in b["names"]] == TOP20
    assert b["n"] == 20 == Q.BASKET_N
    assert b["covered_weight_pct"] == pytest.approx(60.27, abs=0.005)
    g = b["groups"]
    assert list(g) == list(Q.GROUP_SHOW)
    assert (len(g["chips"]["symbols"]), g["chips"]["weight_pct"]) == (9, pytest.approx(21.66, abs=0.005))
    assert (len(g["platforms"]["symbols"]), g["platforms"]["weight_pct"]) == (8, pytest.approx(33.47, abs=0.005))
    assert (len(g["tech"]["symbols"]), g["tech"]["weight_pct"]) == (3, pytest.approx(5.14, abs=0.005))
    assert g["platforms"]["label"] == Q.GROUP_LABELS["platforms"]
    assert math.isclose(sum(x["w"] for x in b["names"]), 1.0, abs_tol=1e-12)
    assert [x["symbol"] for x in b["left_out"]] == LEFT_OUT
    assert b["as_of"] == "2026-12-04" and b["fresh"] is True and b["lookahead"] is False and b["sessions_old"] == 0


def test_heavy_non_tech_left_out_not_in_basket():
    b = Q.build_basket(_snap_holdings(), "2026-12-07")
    names = {x["symbol"] for x in b["names"]}
    out = {x["symbol"] for x in b["left_out"]}
    for s in ("WMT", "SPCX", "COST", "AMGN"):
        assert s not in names and s in out
    lightest = min(x["weight_pct"] for x in b["names"])
    assert all(x["weight_pct"] > lightest for x in b["left_out"])


def test_group_of_first_match_wins():
    from supply_demand.sectors import SECTORS
    assert "NVDA" in {s["id"]: s["sp_tickers"] for s in SECTORS}["cloud_infra"]
    assert Q.group_of("NVDA") == "chips"
    assert Q.group_of("MSFT") == "platforms"
    assert Q.group_of("PANW") == "tech"
    assert Q.group_of("GOOGL") == "platforms" and Q.group_of("GOOG") == "platforms"
    assert Q.group_of("WMT") is None
    b = Q.build_basket(_snap_holdings(), "2026-12-07")
    rows = [x for x in b["names"] if x["symbol"] in ("GOOGL", "GOOG")]
    assert len(rows) == 2 and rows[0]["weight_pct"] != rows[1]["weight_pct"]


def test_every_roster_named_resolves_and_groups_are_disjoint():
    from sepa.universe import THEME_UNIVERSE
    from supply_demand.sectors import SECTORS
    assert isinstance(SECTORS, list) and all(isinstance(s, dict) for s in SECTORS)
    ids = {s["id"] for s in SECTORS}
    for k in Q.CHIPS_THEMES + Q.PLATFORMS_THEMES + Q.TECH_THEMES:
        assert k in THEME_UNIVERSE
    for k in Q.CHIPS_SECTORS + Q.PLATFORMS_SECTORS + Q.TECH_SECTORS:
        assert k in ids
    assert set(Q.CHIPS_THEMES) == {"ai_semis"} and set(Q.CHIPS_SECTORS) == {"ai_chips", "memory_hbm"}
    assert set(Q.PLATFORMS_SECTORS) == {"ai_software", "cloud_infra"} and not Q.PLATFORMS_THEMES
    assert set(Q.TECH_THEMES) == {"infosec", "data_infra", "cloud_infra", "optical", "ai_infra"}
    assert set(Q.TECH_SECTORS) == {"cybersecurity"}
    extras = [set(Q.CHIPS_EXTRA), set(Q.PLATFORMS_EXTRA), set(Q.TECH_EXTRA)]
    assert not (extras[0] & extras[1]) and not (extras[0] & extras[2]) and not (extras[1] & extras[2])
    sets = Q._group_sets()
    every = set().union(*sets.values())
    resolved = {}
    for s in every:
        resolved.setdefault(Q._group_in(sets, s), set()).add(s)
    assert set(resolved) == set(Q.GROUP_ORDER)
    assert sum(len(v) for v in resolved.values()) == len(every)
    b = Q.build_basket(_snap_holdings(), "2026-12-07", n=500)
    seen = [s for g in b["groups"].values() for s in g["symbols"]]
    assert len(seen) == len(set(seen))


def test_top_name_removed_simply_leaves_the_basket():
    h = _snap_holdings()
    h["rows"] = [r for r in h["rows"] if r["symbol"] != "NVDA"]
    b = Q.build_basket(h, "2026-12-07")
    syms = [x["symbol"] for x in b["names"]]
    assert "NVDA" not in syms and len(syms) == 20
    assert syms[-1] == "QCOM"                               # next grouped holding in line


def test_n_larger_than_eligible_takes_all_and_says_so():
    b = Q.build_basket(_snap_holdings(), "2026-12-07", n=500)
    assert b["n"] == len(b["names"]) == 32
    assert b["covered_weight_pct"] == pytest.approx(66.45, abs=0.005)
    assert "32 names = 66.5% of QQQ" in b["text"]


# ── freshness / text ─────────────────────────────────────────────────────────
def test_fresh_across_a_weekend():
    b = Q.build_basket(_snap_holdings(), "2026-12-07")       # Fri file, Mon read
    assert b["fresh"] is True and b["sessions_old"] == 0
    assert "sessions old" not in b["text"]
    assert b["text"] == "weights: Invesco QQQ holdings as of 12-04 · 20 names = 60.3% of QQQ · committed snapshot"


def test_stale_weights_count_market_days_not_weekend():
    h = {**Q.load_snapshot(), "as_of": "2026-12-03", "source": "stored", "note": None}
    b = Q.build_basket(h, "2026-12-08")                      # Thu file, Tue read: Fri 12-04 + Mon 12-07
    assert b["fresh"] is False and b["sessions_old"] == 2 and b["lookahead"] is False
    assert b["text"].endswith(" · 2 sessions old")
    assert "committed snapshot" not in b["text"]


def test_lookahead_never_negative():
    b = Q.build_basket(_snap_holdings(), "2026-11-20")
    assert b["lookahead"] is True and b["sessions_old"] is None and b["fresh"] is False
    assert "NOT point in time (weights newer than the day)" in b["text"]
    assert "sessions old" not in b["text"]


# ── validate_holdings [C9] ───────────────────────────────────────────────────
REF = {"as_of": "2026-12-04", "n_rows": 101, "weight_sum_pct": 98.0}


def _p(**kw):
    return {**{"as_of": "2026-12-07", "n_rows": 101, "weight_sum_pct": 98.0}, **kw}


@pytest.mark.parametrize("parsed,why", [
    (_p(), None),
    (_p(n_rows=96), None), (_p(n_rows=106), None),
    (_p(n_rows=95), "rows 95 vs 101"), (_p(n_rows=107), "rows 107 vs 101"),
    (_p(weight_sum_pct=100.0), None), (_p(weight_sum_pct=96.0), None),
    (_p(weight_sum_pct=100.01), "weight 100.01 vs 98.00"), (_p(weight_sum_pct=95.99), "weight 95.99 vs 98.00"),
    (_p(as_of="2026-12-08"), "as-of after the day"),
    (_p(as_of="not a date"), "as-of after the day"),
    (_p(as_of=None), "as-of after the day"),
    (_p(as_of="2026-12-03"), "as-of went backward"),
    (_p(as_of="2026-12-04"), None),
])
def test_validate_bounds_at_their_edges(parsed, why):
    assert Q.validate_holdings(parsed, "2026-12-07", REF) == why


def test_validate_first_failing_bound_wins():
    assert Q.validate_holdings(_p(as_of="2026-12-09", n_rows=3, weight_sum_pct=1.0), "2026-12-07", REF) \
        == "as-of after the day"
    assert Q.validate_holdings(_p(n_rows=3, weight_sum_pct=1.0), "2026-12-07", REF) == "rows 3 vs 101"


def test_validate_backward_check_only_when_reference_is_not_after_the_day():
    ref = {**REF, "as_of": "2026-12-10"}
    assert Q.validate_holdings(_p(as_of="2026-12-05"), "2026-12-07", ref) is None


# ── holdings_for ─────────────────────────────────────────────────────────────
def test_accepted_live_file_is_stored_once_and_reused(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-07"
    calls = []
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, doc), calls))
    h = Q.holdings_for("2026-12-07", today="2026-12-07")
    assert h["source"] == "live" and h["as_of"] == "2026-12-07" and h["note"] is None
    rec = coll.docs["2026-12-07"]
    assert set(rec) == {"_id", "source", "fetched_at", "as_of", "n_rows", "weight_sum_pct", "rows"}
    assert rec["source"] == "live" and rec["n_rows"] == 101
    assert "2026-12-07|tries" not in coll.docs
    h2 = Q.holdings_for("2026-12-07", today="2026-12-07")
    assert len(calls) == 1 and h2["source"] == "live" and h2["rows"] == h["rows"]


def test_reconstitution_file_accepted(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-07"
    eq = [h for h in doc["holdings"] if h["securityTypeCode"] in Q.EQUITY_TYPE_CODES]
    eq[-1]["ticker"], eq[-2]["ticker"] = "NEWA", "NEWB"                # two names swapped
    eq[-1]["percentageOfTotalNetAssets"] += 0.03                       # ≈ 99.9%
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, doc)))
    h = Q.holdings_for("2026-12-07", today="2026-12-07")
    assert h["source"] == "live" and h["n_rows"] == 101
    assert h["weight_sum_pct"] == pytest.approx(99.9, abs=0.005)
    assert {"NEWA", "NEWB"} <= {r["symbol"] for r in coll.docs["2026-12-07"]["rows"]}


def test_point_in_time_doc_of_the_day_after_a_newer_exists(monkeypatch, _no_outside):
    p = Q.parse_holdings(raw_doc())
    newer = {**stored("2026-12-08", p, as_of="2026-12-07"),
             "rows": [{**p["rows"][0], "weight_pct": 99.0}] + p["rows"][1:]}
    with_coll(monkeypatch, FakeColl([stored("2026-12-07", p, as_of="2026-12-04"), newer]))
    h = Q.holdings_for("2026-12-07", allow_fetch=True, today="2026-12-09")
    assert h["as_of"] == "2026-12-04" and h["rows"][0]["weight_pct"] == 8.65509
    assert _no_outside == []


def test_past_day_never_fetched_and_nothing_stored(monkeypatch, _no_outside):
    coll = with_coll(monkeypatch, FakeColl([stored("2026-11-18", as_of="2026-11-18")]))
    h = Q.holdings_for("2026-11-20", allow_fetch=True, today="2026-12-08")
    assert _no_outside == []
    assert coll.writes == [] and "2026-11-20" not in coll.docs and "2026-11-20|tries" not in coll.docs
    assert h["source"] == "stored" and h["as_of"] == "2026-11-18"


def test_past_day_with_nothing_stored_falls_to_snapshot(monkeypatch, _no_outside):
    coll = with_coll(monkeypatch, FakeColl())
    b = Q.basket_for("2026-11-20", allow_fetch=True, today="2026-12-08")
    assert _no_outside == [] and coll.writes == []
    assert b["source"] == "snapshot" and b["lookahead"] is True and b["sessions_old"] is None
    assert b["fresh"] is False and "NOT point in time" in b["text"]


def test_stored_docs_with_as_of_after_the_day_are_skipped(monkeypatch, _no_outside):
    p = Q.parse_holdings(raw_doc())
    with_coll(monkeypatch, FakeColl([
        stored("2026-11-17", p, as_of="2026-11-14"),
        stored("2026-11-19", p, as_of="2026-11-21"),        # earlier doc, as_of after the day
        stored("2026-11-20", p, as_of="2026-11-24"),        # the day's own doc, as_of after the day
    ]))
    h = Q.holdings_for("2026-11-20", allow_fetch=False, today="2026-12-08")
    assert h["source"] == "stored" and h["as_of"] == "2026-11-14"
    assert _no_outside == []


def test_allow_fetch_false_never_fetches_today(monkeypatch, _no_outside):
    coll = with_coll(monkeypatch, FakeColl())
    h = Q.holdings_for("2026-12-08", allow_fetch=False, today="2026-12-08")
    assert _no_outside == [] and coll.writes == [] and h["source"] == "snapshot"


def test_no_mongo_never_fetches(_no_outside):
    h = Q.holdings_for("2026-12-08", allow_fetch=True, today="2026-12-08")
    assert _no_outside == [] and h["source"] == "snapshot"


def _three_rows():
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-08"
    doc["holdings"] = doc["holdings"][:3]
    return doc


def _as_of_after():
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-09"
    return doc


def _as_of_backward():
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-03"
    return doc


def _weight_60():
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-08"
    eq = [h for h in doc["holdings"] if h["securityTypeCode"] in Q.EQUITY_TYPE_CODES]
    total = sum(h["percentageOfTotalNetAssets"] for h in eq)
    for h in eq:
        h["percentageOfTotalNetAssets"] *= 60.0 / total
    return doc


@pytest.mark.parametrize("make,why", [
    (_three_rows, "rows 3 vs 101"),
    (_as_of_after, "as-of after the day"),
    (_as_of_backward, "as-of went backward"),
    (_weight_60, "weight 60.00 vs 99.87"),
])
@pytest.mark.parametrize("have_stored", [False, True])
def test_refused_file_counts_a_try_and_falls_through(monkeypatch, make, why, have_stored):
    seed = [stored("2026-12-05", as_of="2026-12-04")] if have_stored else []
    coll = with_coll(monkeypatch, FakeColl(seed))
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, make())))
    b = Q.basket_for("2026-12-08", today="2026-12-08")
    assert b["source"] == ("stored" if have_stored else "snapshot")
    assert b["note"] == f"today's file refused: {why}"
    assert b["text"].endswith(f" · today's file refused: {why}")
    assert "2026-12-08" not in coll.docs                                  # NOTHING stored as live
    assert coll.docs["2026-12-08|tries"]["n"] == 1
    assert coll.docs["2026-12-08|tries"]["last_why"] == why
    assert [d for d in coll.docs.values() if d.get("source") == "live"] == seed


def test_no_further_get_after_the_day_budget(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    calls = []
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, _three_rows()), calls))
    for _ in range(Q.HOLDINGS_TRIES_PER_DAY + 3):
        h = Q.holdings_for("2026-12-08", today="2026-12-08")
        assert h["source"] == "snapshot"
    assert len(calls) == Q.HOLDINGS_TRIES_PER_DAY
    assert coll.docs["2026-12-08|tries"]["n"] == Q.HOLDINGS_TRIES_PER_DAY
    assert h["note"] == "today's file refused: rows 3 vs 101"     # read back from the tries doc (refix 12-07)


# ── refix 12-07: the refused-file reason reaches every later read of the day ──
def test_refusal_reason_on_every_pass_and_on_the_api_read(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    calls = []
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, _three_rows()), calls))
    why = "today's file refused: rows 3 vs 101"
    for _ in range(Q.HOLDINGS_TRIES_PER_DAY + 3):
        b = Q.basket_for("2026-12-08", today="2026-12-08")
        assert b["note"] == why and b["text"].endswith(f" · {why}") and "committed snapshot" in b["text"]
    assert len(calls) == Q.HOLDINGS_TRIES_PER_DAY
    writes = len(coll.writes)
    api = Q.basket_for("2026-12-08", allow_fetch=False, today="2026-12-08")
    assert api["note"] == why and api["text"].endswith(f" · {why}")
    assert len(calls) == Q.HOLDINGS_TRIES_PER_DAY and len(coll.writes) == writes   # a Mongo read, no GET, no write


def test_refusal_reason_falls_to_stored_on_a_later_read(monkeypatch, _no_outside):
    coll = with_coll(monkeypatch, FakeColl([stored("2026-12-05", as_of="2026-12-04"),
                                            {"_id": "2026-12-08|tries", "n": 3, "last_why": "as-of went backward",
                                             "last_at": 1}]))
    h = Q.holdings_for("2026-12-08", today="2026-12-08")
    assert h["source"] == "stored" and h["note"] == "today's file refused: as-of went backward"
    assert _no_outside == [] and coll.writes == []


def test_refusal_is_logged(monkeypatch, caplog):
    with_coll(monkeypatch, FakeColl())
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, _three_rows())))
    with caplog.at_level("WARNING", logger="orderflow.qqq_basket"):
        Q.holdings_for("2026-12-08", today="2026-12-08")
    assert any("refused" in r.getMessage() and "rows 3 vs 101" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("why", [Q._WHY_FETCH_FAILED, Q._WHY_UNPARSABLE])
def test_failed_get_or_unparsable_is_not_a_refused_file(monkeypatch, _no_outside, why):
    with_coll(monkeypatch, FakeColl([{"_id": "2026-12-08|tries", "n": 3, "last_why": why, "last_at": 1}]))
    for af in (True, False):
        h = Q.holdings_for("2026-12-08", allow_fetch=af, today="2026-12-08")
        assert h["note"] is None and h["source"] == "snapshot"
    assert _no_outside == []


def test_refusal_of_another_day_does_not_leak(monkeypatch, _no_outside):
    with_coll(monkeypatch, FakeColl([{"_id": "2026-12-07|tries", "n": 3, "last_why": "rows 3 vs 101",
                                      "last_at": 1}]))
    b = Q.basket_for("2026-12-08", allow_fetch=False, today="2026-12-08")
    assert b["note"] is None and "refused" not in b["text"]


def test_live_doc_of_the_day_wins_over_an_earlier_refusal(monkeypatch, _no_outside):
    with_coll(monkeypatch, FakeColl([stored("2026-12-08", as_of="2026-12-04"),
                                     {"_id": "2026-12-08|tries", "n": 1, "last_why": "rows 3 vs 101",
                                      "last_at": 1}]))
    b = Q.basket_for("2026-12-08", today="2026-12-08")
    assert b["source"] == "live" and b["note"] is None and "refused" not in b["text"]


def test_tries_read_that_raises_gives_no_note_and_no_crash(monkeypatch, _no_outside):
    class Broken(FakeColl):
        def find_one(self, q):
            if str(q.get("_id", "")).endswith("|tries"):
                raise RuntimeError("mongo down")
            return super().find_one(q)
    with_coll(monkeypatch, Broken())
    h = Q.holdings_for("2026-12-08", allow_fetch=False, today="2026-12-08")
    assert h["note"] is None and h["source"] == "snapshot"


def test_live_fetch_fails_and_nothing_stored_serves_the_snapshot(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    monkeypatch.setattr(Q, "_http", http_answering(Resp(406, None)))
    b = Q.basket_for("2026-12-08", today="2026-12-08")
    assert b["source"] == "snapshot" and b["fresh"] is False and b["note"] is None
    assert "committed snapshot" in b["text"] and b["sessions_old"] == 1
    assert coll.docs["2026-12-08|tries"] == {"_id": "2026-12-08|tries", "n": 1, "last_why": "fetch failed",
                                             "last_at": coll.docs["2026-12-08|tries"]["last_at"]}


def test_unparsable_body_counts_a_try(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, {"holdings": []})))
    assert Q.holdings_for("2026-12-08", today="2026-12-08")["source"] == "snapshot"
    assert coll.docs["2026-12-08|tries"]["last_why"] == "unparsable"


def test_reference_is_the_newest_stored_live_doc(monkeypatch):
    p = Q.parse_holdings(raw_doc())
    small = {**p, "rows": p["rows"][:90], "n_rows": 90}
    coll = with_coll(monkeypatch, FakeColl([stored("2026-12-05", small, as_of="2026-12-04")]))
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-08"
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, doc)))
    h = Q.holdings_for("2026-12-08", today="2026-12-08")
    assert h["source"] == "stored" and h["note"] == "today's file refused: rows 101 vs 90"
    assert "2026-12-08" not in coll.docs


# ── fix 2026-12-07: `last_refused` keeps the refusal through a later failed GET; past-day wording ──
def http_sequence(answers, calls):
    """One answer per GET, in order: a Resp, or an Exception instance to raise."""
    def fake(url, *, headers, impersonate, timeout):
        calls.append(url)
        a = answers[len(calls) - 1]
        if isinstance(a, Exception):
            raise a
        return a
    return fake


@pytest.mark.parametrize("later", [Resp(406, None), RuntimeError("timeout"), Resp(200, {"holdings": []})])
def test_refuse_then_fetch_fail_keeps_the_note_on_every_pass_and_the_api_read(monkeypatch, later):
    coll = with_coll(monkeypatch, FakeColl())
    calls = []
    monkeypatch.setattr(Q, "_http", http_sequence([Resp(200, _three_rows()), later, later], calls))
    why = "today's file refused: rows 3 vs 101"
    for _ in range(Q.HOLDINGS_TRIES_PER_DAY + 2):
        b = Q.basket_for("2026-12-08", today="2026-12-08")
        assert b["note"] == why and b["text"].endswith(f" · {why}")
    assert len(calls) == Q.HOLDINGS_TRIES_PER_DAY
    tries = coll.docs["2026-12-08|tries"]
    assert tries["last_why"] in (Q._WHY_FETCH_FAILED, Q._WHY_UNPARSABLE)      # the failed GET is still recorded
    assert tries["last_refused"] == "rows 3 vs 101"                          # ...and never clears the refusal
    api = Q.basket_for("2026-12-08", allow_fetch=False, today="2026-12-08")
    assert api["note"] == why and api["text"].endswith(f" · {why}")


def test_fetch_fail_then_refuse_sets_the_note(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    calls = []
    monkeypatch.setattr(Q, "_http", http_sequence([Resp(406, None), Resp(200, _three_rows())], calls))
    assert Q.basket_for("2026-12-08", today="2026-12-08")["note"] is None
    assert Q.basket_for("2026-12-08", today="2026-12-08")["note"] == "today's file refused: rows 3 vs 101"
    assert coll.docs["2026-12-08|tries"]["last_refused"] == "rows 3 vs 101"


def test_a_later_refusal_replaces_the_earlier_reason(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    calls = []
    monkeypatch.setattr(Q, "_http", http_sequence([Resp(200, _three_rows()), Resp(200, _weight_60())], calls))
    Q.basket_for("2026-12-08", today="2026-12-08")
    b = Q.basket_for("2026-12-08", today="2026-12-08")
    assert b["note"] == "today's file refused: weight 60.00 vs 99.87"
    assert coll.docs["2026-12-08|tries"]["last_refused"] == "weight 60.00 vs 99.87"


@pytest.mark.parametrize("last_why", ["rows 3 vs 101", Q._WHY_FETCH_FAILED])
def test_past_day_read_words_it_without_today(monkeypatch, _no_outside, last_why):
    with_coll(monkeypatch, FakeColl([{"_id": "2026-12-08|tries", "n": 3, "last_why": last_why,
                                      "last_refused": "rows 3 vs 101", "last_at": 1}]))
    for af in (True, False):
        b = Q.basket_for("2026-12-08", allow_fetch=af, today="2026-12-10")
        assert b["note"] == "file refused: rows 3 vs 101"
        assert b["text"].endswith(" · file refused: rows 3 vs 101") and "today" not in b["text"]
    assert _no_outside == []                                                 # a past day is never given a GET


def test_past_day_read_of_a_legacy_tries_doc_words_it_without_today(monkeypatch, _no_outside):
    with_coll(monkeypatch, FakeColl([{"_id": "2026-12-08|tries", "n": 3, "last_why": "rows 3 vs 101",
                                      "last_at": 1}]))
    b = Q.basket_for("2026-12-08", allow_fetch=False, today="2026-12-09")
    assert b["note"] == "file refused: rows 3 vs 101" and "today" not in b["text"]


def test_NEGATIVE_clean_day_has_no_note(monkeypatch):
    coll = with_coll(monkeypatch, FakeColl())
    doc = raw_doc()
    doc["effectiveBusinessDate"] = "2026-12-08"
    monkeypatch.setattr(Q, "_http", http_answering(Resp(200, doc)))
    b = Q.basket_for("2026-12-08", today="2026-12-08")
    assert b["source"] == "live" and b["note"] is None and "refused" not in b["text"]
    assert "2026-12-08|tries" not in coll.docs
    for t in ("2026-12-08", "2026-12-10"):
        later = Q.basket_for("2026-12-08", allow_fetch=False, today=t)
        assert later["note"] is None and "refused" not in later["text"]


@pytest.mark.parametrize("today", ["2026-12-08", "2026-12-10"])
def test_NEGATIVE_only_failed_gets_never_write_last_refused_nor_a_note(monkeypatch, today):
    coll = with_coll(monkeypatch, FakeColl())
    calls = []
    monkeypatch.setattr(Q, "_http", http_sequence([Resp(406, None), RuntimeError("x"),
                                                   Resp(200, {"holdings": []})], calls))
    for _ in range(Q.HOLDINGS_TRIES_PER_DAY):
        assert Q.basket_for("2026-12-08", today="2026-12-08")["note"] is None
    assert "last_refused" not in coll.docs["2026-12-08|tries"]
    b = Q.basket_for("2026-12-08", allow_fetch=False, today=today)
    assert b["note"] is None and "refused" not in b["text"]


def test_NEGATIVE_refusal_text_wording():
    from datetime import date
    d = date(2026, 12, 8)
    assert Q._refusal_text("rows 3 vs 101", d, d) == "today's file refused: rows 3 vs 101"
    assert Q._refusal_text("rows 3 vs 101", d, date(2026, 12, 9)) == "file refused: rows 3 vs 101"
    assert "today" not in Q._refusal_text("x", d, date(2026, 12, 7))
