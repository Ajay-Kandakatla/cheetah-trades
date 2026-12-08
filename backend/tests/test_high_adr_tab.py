"""📏 High ADR tab (2026-12-07) — chart_maps/high_adr_tab.build + GET /chart-maps/high-adr.

Ajay 2026-12-07: "Can you create me a tab with high ADR next to Gajjala and gajjala watch.." · "Sort by highest ADR" ·
"Ignore the board cards". Rows = scan rows with adr_pct ≥ sepa.adr.ADR_LEADER_MIN, ADR desc, ties A→Z, ETFs hidden and
counted unless etfs=1, no NaN ever served, the shared scan payload never mutated.
"""
from __future__ import annotations

import copy
import json
import math

import pytest

from chart_maps import high_adr_tab as H
from sepa import adr as ADR


def _row(sym, adr, *, etf=False, liquid=True, dv=24_000_000.0, stage=2, rs=90, close=10.0, chg=1.5):
    return {"symbol": sym, "name": f"{sym} Inc", "last_close": close, "day_change_pct": chg, "adr_pct": adr,
            "liquidity": {"liquid": liquid, "avg_dollar_vol": dv, "avg_shares": 1, "reason": None},
            "stage": {"stage": stage, "label": "Advancing"}, "rs_rank": rs, "sector": "Tech",
            "industry": "Semis", "is_etf": etf, "trend": {"pass_all": True}}


def _payload(rows, ts=1796679077):
    return {"generated_at": ts, "all_results": rows}


def _syms(out):
    return [r["symbol"] for r in out["rows"]]


def test_constants_pinned():
    assert ADR.ADR_LEADER_MIN == 4.0
    assert ADR.ADR_MOMENTUM_MIN == 6.0
    out = H.build(_payload([]))
    assert out["min_adr"] == ADR.ADR_LEADER_MIN and out["momentum_min"] == ADR.ADR_MOMENTUM_MIN


def test_below_floor_excluded_and_exactly_four_included():
    out = H.build(_payload([_row("AAA", 3.99), _row("BBB", 4.0), _row("CCC", 0.0), _row("DDD", 7.2)]))
    assert _syms(out) == ["DDD", "BBB"]
    assert "AAA" not in _syms(out) and "CCC" not in _syms(out)
    assert out["rated"] == 4 and out["scan_rows"] == 4 and out["count"] == 2


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), float("-inf"), "7.5", True])
def test_unrated_adr_excluded_never_served(bad):
    out = H.build(_payload([_row("BAD", bad), _row("OK", 5.0)]))
    assert _syms(out) == ["OK"]
    assert out["rated"] == 1
    text = json.dumps(out, allow_nan=False)            # raises on any NaN / inf left anywhere
    assert "NaN" not in text and "Infinity" not in text


def test_nan_in_other_fields_scrubbed_to_none():
    r = _row("XYZ", 9.0, close=float("nan"), chg=float("inf"), dv=float("nan"))
    r["rs_rank"] = float("nan")
    r["stage"] = {"stage": float("nan")}
    out = H.build(_payload([r]))
    row = out["rows"][0]
    assert row["last_close"] is None and row["day_change_pct"] is None and row["avg_dollar_vol"] is None
    assert row["rs_rank"] is None and row["stage"] is None
    json.dumps(out, allow_nan=False)


def test_sort_desc_ties_symbol_a_to_z():
    out = H.build(_payload([_row("ZZZ", 5.0), _row("AAA", 5.0), _row("MMM", 12.3), _row("BBB", 5.0),
                            _row("QQQQ", 4.5)]))
    assert _syms(out) == ["MMM", "AAA", "BBB", "ZZZ", "QQQQ"]


def test_etf_hidden_by_default_and_counted_shown_with_flag():
    rows = [_row("SOXL", 9.0, etf=True), _row("TQQQ", 3.0, etf=True), _row("NLST", 10.95)]
    out = H.build(_payload(rows))
    assert _syms(out) == ["NLST"]
    assert out["hidden_etfs"] == 1                     # TQQQ is below the floor — not counted as hidden
    shown = H.build(_payload(rows), include_etfs=True)
    assert _syms(shown) == ["NLST", "SOXL"]
    assert shown["hidden_etfs"] == 0
    assert [r["is_etf"] for r in shown["rows"]] == [False, True]


def test_row_shape_and_fields():
    out = H.build(_payload([_row("NLST", 10.95, liquid=False, dv=10_776_560.0, stage=3, rs=None)]))
    row = out["rows"][0]
    assert set(row) == {"symbol", "name", "last_close", "day_change_pct", "adr_pct", "liquid", "avg_dollar_vol",
                        "stage", "rs_rank", "sector", "industry", "is_etf"}
    assert row["liquid"] is False and row["avg_dollar_vol"] == 10_776_560.0
    assert row["stage"] == 3 and row["rs_rank"] is None and row["adr_pct"] == 10.95
    assert out["status"] == "ready"
    assert out["as_of"].startswith("2026-") and out["as_of"].endswith(("-05:00", "-04:00"))
    assert "no edge" in out["note"] and "UNMEASURED" not in out["note"] and "bounce" not in out["note"].lower()


@pytest.mark.parametrize("payload", [None, {}, {"generated_at": 1}, {"all_results": None}, "junk"])
def test_no_scan(payload):
    out = H.build(payload)
    assert out["status"] == "no_scan" and out["rows"] == [] and out["count"] == 0 and out["as_of"] is None
    json.dumps(out, allow_nan=False)


def test_malformed_rows_skipped():
    out = H.build(_payload([None, "x", {"adr_pct": 9.0}, {"symbol": "", "adr_pct": 9.0}, _row("OK", 4.2)]))
    assert _syms(out) == ["OK"]


def test_builder_does_not_mutate_input():
    rows = [_row("SOXL", 9.0, etf=True), _row("NLST", 10.95), _row("LOW", 1.0),
            _row("NAN", float("nan"))]
    p = _payload(rows)
    before = copy.deepcopy(p)
    out = H.build(p)
    H.build(p, include_etfs=True)
    # NaN != NaN, so compare via repr of the structure
    assert repr(p) == repr(before)
    out["rows"][0]["adr_pct"] = -1                     # served rows are copies, not the scan's dicts
    assert p["all_results"][1]["adr_pct"] == 10.95


def test_served_memoised_per_scan_key(monkeypatch):
    from sepa import scanner
    calls = {"n": 0}
    state = {"key": (1, 1)}

    def fake_load():
        calls["n"] += 1
        return _payload([_row("A", 5.0), _row("E", 8.0, etf=True)])

    monkeypatch.setattr(scanner, "latest_key", lambda: state["key"])
    monkeypatch.setattr(scanner, "load_latest_shared", fake_load)
    monkeypatch.setattr(H, "_MEMO", {"key": None, "value": {}})
    a = H.served(False)
    b = H.served(False)
    assert a is b and calls["n"] == 1
    c = H.served(True)
    assert _syms(c) == ["E", "A"] and calls["n"] == 2
    state["key"] = (2, 2)
    H.served(False)
    assert calls["n"] == 3


def test_served_no_scan_not_memoised(monkeypatch):
    from sepa import scanner
    monkeypatch.setattr(scanner, "latest_key", lambda: None)
    monkeypatch.setattr(scanner, "load_latest_shared", lambda: None)
    monkeypatch.setattr(H, "_MEMO", {"key": None, "value": {}})
    assert H.served()["status"] == "no_scan"
    assert H._MEMO["key"] is None


def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


def test_api_etfs_flag_and_no_nan(monkeypatch):
    from sepa import scanner
    p = _payload([_row("NLST", 10.95, close=float("nan")), _row("SOXL", 9.0, etf=True), _row("LOW", 2.0)])
    monkeypatch.setattr(scanner, "latest_key", lambda: (7, 7))
    monkeypatch.setattr(scanner, "load_latest_shared", lambda: p)
    monkeypatch.setattr(H, "_MEMO", {"key": None, "value": {}})
    c = _client()
    r = c.get("/chart-maps/high-adr")
    assert r.status_code == 200
    assert "NaN" not in r.text
    body = r.json()
    assert [x["symbol"] for x in body["rows"]] == ["NLST"] and body["hidden_etfs"] == 1
    assert body["rows"][0]["last_close"] is None
    body1 = c.get("/chart-maps/high-adr?etfs=1").json()
    assert [x["symbol"] for x in body1["rows"]] == ["NLST", "SOXL"]


def test_api_rejects_bad_etfs_value(monkeypatch):
    c = _client()
    assert c.get("/chart-maps/high-adr?etfs=2").status_code == 422
    assert c.get("/chart-maps/high-adr?etfs=yes").status_code == 422


def test_api_no_scan(monkeypatch):
    from sepa import scanner
    monkeypatch.setattr(scanner, "latest_key", lambda: None)
    monkeypatch.setattr(scanner, "load_latest_shared", lambda: None)
    monkeypatch.setattr(H, "_MEMO", {"key": None, "value": {}})
    body = _client().get("/chart-maps/high-adr").json()
    assert body["status"] == "no_scan" and body["rows"] == []


def test_measured_constants_pin_the_study_json_field_for_field():
    import json, pathlib
    from chart_maps import high_adr_tab as T
    m = json.loads((pathlib.Path(__file__).resolve().parents[1] / "scripts" / "high_adr_measured.json").read_text())
    assert T.MEASURED_VERDICT == m["verdict"] == "not shown"
    assert T.MEASURED_N_DATES == m["n_dates"]
    assert T.MEASURED_GAP_PP == round(m["gap_pp"], 2)
    assert T.MEASURED_GAP_CI_PP == tuple(round(x, 2) for x in m["gap_ci_block_pp"])
    assert T.MEASURED_STOP_HIGH_PCT == round(m["stop_close_high_pct"])
    assert T.MEASURED_STOP_LOW_PCT == round(m["stop_close_low_pct"])
    assert m["adr_high"] == T.ADR_LEADER_MIN


def test_NEGATIVE_note_never_claims_an_edge_and_quotes_the_served_constants():
    from chart_maps import high_adr_tab as T
    n = T.NOTE
    assert "-0.69 pp" in n and "-1.92 to +1.12" in n and "51%" in n and "19%" in n
    assert "real edge" not in n.lower() and "signal" not in n.lower() and "bounce" not in n.lower()
    assert "nan" not in n.lower()
