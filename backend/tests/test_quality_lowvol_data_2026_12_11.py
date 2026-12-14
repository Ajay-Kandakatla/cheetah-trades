"""Quality + low-vol study — the DATA half (scripts/quality_lowvol_data.py), WP-DATA of the qlv design rev 2.

Synthetic vX rows, synthetic bars and a fake Massive / sec.gov; no network, no Mongo. Negative cases are
named test_NEG_*.
"""
from __future__ import annotations

import ast
import gzip
import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from scripts import quality_lowvol_data as QD
from sepa import massive_fundamentals as MF
from sepa import prices
from short_interest import share_basis as SB

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]


# ── vX fixtures ──────────────────────────────────────────────────────────────────────────────────
def _row(cik, tf, fp, fy, sd, ed, fd, *, gp=None, rev=None, cor=None, assets=100.0, unit="USD", dil=1e6,
         tickers=("AAA",), sic="3571"):
    inc = {}
    if gp is not None:
        inc["gross_profit"] = {"value": gp, "unit": "USD"}
    if rev is not None:
        inc["revenues"] = {"value": rev, "unit": "USD"}
    if cor is not None:
        inc["cost_of_revenue"] = {"value": cor, "unit": "USD"}
    if dil is not None:
        inc["diluted_average_shares"] = {"value": dil, "unit": "shares"}
    bs = {"assets": {"value": assets, "unit": unit}} if assets is not None else {}
    return {"cik": cik, "timeframe": tf, "fiscal_period": fp, "fiscal_year": fy, "start_date": sd, "end_date": ed,
            "filing_date": fd, "tickers": list(tickers), "sic": sic, "company_name": f"co {cik}",
            "financials": {"income_statement": inc, "balance_sheet": bs}}


def _vx(tmp_path, rows, topup=()):
    (tmp_path / "pages").mkdir()
    (tmp_path / "topup").mkdir()
    with gzip.open(tmp_path / "pages" / "000000.json.gz", "wt") as fh:
        json.dump({"results": rows}, fh)
    with gzip.open(tmp_path / "topup" / "x.json.gz", "wt") as fh:
        json.dump({"results": list(topup)}, fh)
    (tmp_path / "manifest.json").write_text(json.dumps({"newest_filing_date": "2020-03-01"}))
    return tmp_path


def test_NEG_parse_vx_keeps_dated_rows_only(tmp_path):
    good = _row("1", "annual", "FY", "2018", "2018-01-01", "2018-12-31", "2019-02-20", gp=40.0, rev=100.0)
    rows = [good,
            _row("1", "quarterly", "Q4", "2018", "2018-10-01", "2018-12-31", None, gp=10.0),
            _row("1", "ttm", "TTM", "", "2018-01-01", "2018-12-31", None, gp=40.0),
            _row("2", "annual", "FY", "2018", "2018-01-01", "2018-12-31", "2018-12-30", gp=5.0),       # before end
            _row("3", "annual", "FY", "2018", "2018-01-01", "2018-12-31", "2019-03-01", gp=5.0, unit="EUR"),
            _row("4", "annual", "FY", "2018", "2018-01-01", "2018-12-31", "2019-03-01")]               # no gp
    res = QD.parse_vx(_vx(tmp_path, rows, topup=[good]))
    f = res["fund"]
    assert len(f["0000000001"]["fy"]) == 1 and res["counts"]["duplicates"] == 1
    assert res["counts"]["null_dated"] == 2
    assert "0000000002" not in f or not f["0000000002"]["fy"]
    assert not f["0000000003"]["fy"]
    assert f["0000000004"]["fy"][0][3] is None
    assert "0000000004" in QD.usable_ciks(f)
    assert "0000000003" not in QD.usable_ciks(f)


def test_NEG_gross_profit_tag_derived_none_and_above_revenues():
    assert QD.gross_profit_of({"gross_profit": {"value": 5.0, "unit": "USD"},
                               "revenues": {"value": 50.0, "unit": "USD"},
                               "cost_of_revenue": {"value": 1.0, "unit": "USD"}}) == (5.0, "tag", False)
    assert QD.gross_profit_of({"revenues": {"value": 50.0, "unit": "USD"},
                               "cost_of_revenue": {"value": 20.0, "unit": "USD"}}) == (30.0, "derived", False)
    assert QD.gross_profit_of({"revenues": {"value": 50.0, "unit": "USD"}}) == (None, None, False)
    assert QD.gross_profit_of({"gross_profit": {"value": 60.0, "unit": "USD"},
                               "revenues": {"value": 50.0, "unit": "USD"}}) == (None, None, True)


def test_NEG_financial_sic_is_not_usable(tmp_path):
    rows = [_row("7", "annual", "FY", "2018", "2018-01-01", "2018-12-31", "2019-03-01", gp=1.0, sic="6021")]
    assert QD.usable_ciks(QD.parse_vx(_vx(tmp_path, rows))["fund"]) == []


# ── segments / stretches ─────────────────────────────────────────────────────────────────────────
def _bdays(a, b):
    return [d.date().isoformat() for d in pd.bdate_range(a, b)]


def test_NEG_segments_cut_on_the_house_gap(monkeypatch):
    d = ["2020-01-01", "2020-01-11", "2020-01-22"]                    # a 10-day hole, then an 11-day hole
    assert QD.segments(d) == [(0, 1), (2, 2)]
    monkeypatch.setattr(prices, "SPLICE_MAX_GAP_DAYS", 11)
    assert QD.segments(d) == [(0, 2)]


def _aa_series(n=40, h=20, jump=1.25, seed=1):
    rng = np.random.default_rng(seed)
    dates = _bdays("2016-10-03", "2016-12-30")[:n]
    r = rng.normal(0, 0.005, n)
    r[h] = jump - 1.0
    u = 30 * np.cumprod(1 + r)
    return dates, u


def _ref_flip(dates, h, lag, before="0000000001", after="0000000002", reads=None):
    def ref(t, d):
        if reads is not None:
            reads.append(d)
        return {"key": before if dates.index(d) < h + lag else after, "type": "CS"}
    return ref


def test_stretches_aa_shaped_cut_on_the_handoff_bar_for_every_lag():
    dates, u = _aa_series()
    for lag in (0, 1, 2):
        st, cuts = QD.stretches("AA", dates, u, (0, len(dates) - 1), ref=_ref_flip(dates, 20, lag))
        assert [x[:2] for x in st] == [(0, 19), (20, len(dates) - 1)] and len(cuts) == 1
        assert cuts[0]["cut_day"] == dates[20] and cuts[0]["prev_day"] == dates[19]


def test_NEG_same_key_at_both_ends_is_two_reads_no_cut():
    dates, u = _aa_series()
    reads = []
    st, cuts = QD.stretches("AA", dates, u, (0, len(dates) - 1), ref=_ref_flip(dates, 999, 0, reads=reads))
    assert len(reads) == 2 and cuts == [] and len(st) == 1


def test_NEG_three_owners_missing_and_transport():
    dates, u = _aa_series(n=60, h=20)
    u = u.copy()
    u[40:] *= 1.3

    def ref(t, d):
        i = dates.index(d)
        return {"key": "A" if i < 20 else ("B" if i < 40 else "C"), "type": None}
    st, cuts = QD.stretches("GCI", dates, u, (0, 59), ref=ref)
    assert [x[2] for x in st] == ["A", "B", "C"] and len(cuts) == 2

    def ref_m(t, d):
        i = dates.index(d)
        return {"key": "A" if i < 20 else QD.REF_MISSING, "type": None}
    st, cuts = QD.stretches("X", dates, u, (0, 59), ref=ref_m)
    assert cuts == [] and st[1][0] == 20 and st[1][2] == QD.REF_MISSING   # cut at i + 1, no search

    def ref_fail(t, d):
        return None if dates.index(d) == 59 else {"key": "A", "type": None}
    with pytest.raises(QD.TransportError):
        QD.stretches("X", dates, u, (0, 59), ref=ref_fail)


def test_NEG_handoff_cut_window_reads_the_constant(monkeypatch):
    dates = _bdays("2020-01-01", "2020-03-31")
    u = np.full(len(dates), 10.0)
    u[30:] = 10.0 * 1.10
    u[22:30] = u[22:30]
    u2 = u.copy()
    u2[:22] = 5.0                                                     # a 2x move 12 days before the flip
    flip = 31
    assert (pd.Timestamp(dates[flip]) - pd.Timestamp(dates[22])).days > prices.SPLICE_MAX_GAP_DAYS
    assert QD.handoff_cut(dates, u2, flip, floor_i=0) == 30            # NEG: the bigger old move is not chosen
    monkeypatch.setattr(prices, "SPLICE_MAX_GAP_DAYS", 20)
    assert QD.handoff_cut(dates, u2, flip, floor_i=0) == 22


# ── owner ────────────────────────────────────────────────────────────────────────────────────────
def test_NEG_owner_evidence():
    st = {"key": "0000000002", "first": "2015-01-02", "last": "2016-01-04"}
    claims = {"EMC": {"0000000001": ["2015-03-01"]}}
    assert QD.owner("0000000001", "EMC", st, is_last=False, listing=[], claims=claims) is None
    assert QD.owner("0000000002", "EMC", st, is_last=False, listing=[], claims=claims) == "ref"
    assert QD.owner("0000000001", "SHLD", {**st, "key": QD.REF_NONE}, is_last=True,
                    listing=[{"ticker": "SHLD", "active": True}], claims={}) is None
    miss = {**st, "key": QD.REF_MISSING}
    assert QD.owner("0000000001", "T", miss, is_last=True, listing=[{"ticker": "T", "active": False,
                                                                       "delisted_utc": "2016-01-08T00:00:00Z"}],
                    claims={}) == "listing"
    assert QD.owner("0000000001", "T", miss, is_last=False, listing=[], claims={"T": {"0000000001": ["2015-06-01"]}}) == "vx_claim"
    two = {"GOOGL": {"0000000001": ["2015-06-01"], "0000000003": ["2015-07-01"]}}
    assert QD.owner("0000000001", "GOOGL", miss, is_last=False, listing=[], claims=two) is None


# ── panel fixtures ───────────────────────────────────────────────────────────────────────────────
def _put(out, ticker, dates, close, *, opens=None, vol=None, adj=None, divs=(), splits=(), stretches=None, cuts=()):
    n = len(dates)
    rec = {"ticker": ticker, "dates": list(dates), "ou": list(opens if opens is not None else close),
           "cu": list(close), "vu": list(vol if vol is not None else [1e6] * n),
           "ca": list(adj if adj is not None else close), "divs": [list(x) for x in divs],
           "splits": [list(x) for x in splits], "stretches": stretches or [], "cuts": list(cuts), "types": {}}
    QD.save_ticker(out, rec)


def _fund(*ciks):
    return {c: {"sic": [("2009-01-01", "3571")], "name": c, "fy": [("2012-03-01", "2011-12-31", None, 1.0, "tag", 2.0)],
                "shares": [("2012-03-01", "2011-12-31", 1e6)], "claims": []} for c in ciks}


def _ident(out, cand, from_vx=None):
    (out / "identity.json").write_text(json.dumps({"candidates": cand, "from_vx": from_vx or cand, "failed": [],
                                                    "limit": None}))


def _spy(out, a="2011-11-01", b="2016-12-30"):
    d = _bdays(a, b)
    _put(out, "SPY", d, list(np.linspace(100, 200, len(d))), divs=[(d[30], 0.5)])
    return d


def test_NEG_old_company_keeps_its_bars_across_a_handoff(tmp_path):
    days = _spy(tmp_path)
    dates, u = _aa_series()
    st, cuts = QD.stretches("AA", dates, u, (0, len(dates) - 1), ref=_ref_flip(dates, 20, 2))
    _put(tmp_path, "AA", dates, u, stretches=[list(x) for x in st], cuts=cuts)
    _ident(tmp_path, {"0000000001": ["AA"], "0000000002": ["AA"]})
    p = QD.build_panel(tmp_path, _fund("0000000001", "0000000002"), as_of=days[-1], write=False)
    by = {c: i for i, c in enumerate(p["cik"])}
    old, new = by["0000000001"], by["0000000002"]
    di = {d: i for i, d in enumerate(p["days"])}
    assert np.isfinite(p["unadj"][di[dates[19]], old]) and not np.isfinite(p["unadj"][di[dates[20]], old])
    assert not np.isfinite(p["unadj"][: di[dates[20]], new]).any()
    assert p["end_kind"][old] == "handoff_end" and p["meta"]["handoff_cuts"][0]["cut_day"] == dates[20]


def test_NEG_chains_join_on_rename_and_refuse_jumps_holes_overlaps():
    def st(t, dates, u, o=None):
        return {"ticker": t, "dates": dates, "ou": np.asarray(o if o is not None else u, float),
                "cu": np.asarray(u, float), "ca": np.asarray(u, float), "vu": np.ones(len(u))}
    a = _bdays("2022-05-02", "2022-06-08")
    b = _bdays("2022-06-09", "2022-07-29")
    assert len(QD.build_chains([st("FB", a, [190.0] * len(a)), st("META", b, [196.0] * len(b))])) == 1
    assert len(QD.build_chains([st("FB", a, [100.0] * len(a)), st("META", b, [140.0] * len(b))])) == 2
    c = _bdays("2022-06-21", "2022-07-29")
    assert len(QD.build_chains([st("FB", a, [190.0] * len(a)), st("META", c, [190.0] * len(c))])) == 2
    g = _bdays("2014-04-03", "2014-06-30")
    assert len(QD.build_chains([st("GOOG", a + b, [500.0] * len(a + b)), st("GOOGL", g, [500.0] * len(g))])) == 2


def test_NEG_hans_to_mnst_rename_is_continuous(tmp_path):
    days = _spy(tmp_path)
    a = _bdays("2011-12-01", "2012-01-06")
    b = _bdays("2012-01-09", "2012-03-30")
    _put(tmp_path, "HANS", a, [95.0] * (len(a) - 1) + [95.38], stretches=[[0, len(a) - 1, "0000000001"]])
    ub = [95.92] * len(b)
    _put(tmp_path, "MNST", b, ub, adj=[x / 24.0 for x in ub], stretches=[[0, len(b) - 1, "0000000001"]],
         splits=[("2012-02-16", 1.0, 2.0)])
    _ident(tmp_path, {"0000000001": ["HANS", "MNST"]})
    p = QD.build_panel(tmp_path, _fund("0000000001"), as_of=days[-1], write=False)
    assert len(p["cik"]) == 1
    di = {d: i for i, d in enumerate(p["days"])}
    j = di["2012-01-09"]
    assert p["pr"][j, 0] == pytest.approx((95.92 / 95.38 - 1) * 100, abs=1e-3)
    assert p["glitch_days"][0] == []
    r = p["unadj"][:, 0] / p["adjc"][:, 0]
    assert r[j - 1] == pytest.approx(r[j], rel=1e-6) == pytest.approx(24.0, rel=1e-6)
    assert p["split_days"][0] and p["split_days"][0][0][1:] == (1.0, 2.0)


def test_NEG_volume_is_unadjusted():
    days = _bdays("2012-06-01", "2012-06-29")
    ms = [int(datetime.fromisoformat(d).replace(tzinfo=ET).timestamp() * 1000) for d in days]

    def get(path, params):
        if "/v2/aggs/" in path:
            k = 4.0 if params.get("adjusted") == "true" else 1.0
            return 200, {"results": [{"t": t, "o": 400 / k, "c": 400 / k, "v": 1000 * k} for t in ms]}
        return 200, {"results": []}
    rec = QD.fetch_ticker("AAPL", start="2012-06-01", end="2012-06-29", get=get, refs=False)
    assert rec["vu"] == [1000.0] * len(days) and rec["cu"] == [400.0] * len(days) and rec["ca"] == [100.0] * len(days)
    assert rec["dates"] == days


# ── end kinds ────────────────────────────────────────────────────────────────────────────────────
def test_NEG_end_kinds():
    asof = "2026-12-11"
    ch = {"P": [{"id": 0, "first": "2010-01-04", "last": "2013-04-30", "ticker": "PCS"},
                {"id": 1, "first": "2013-05-01", "last": "2026-12-11", "ticker": "TMUS"}],
          "Q": [{"id": 2, "first": "2010-01-04", "last": "2013-04-30", "ticker": "Q1"},
                {"id": 3, "first": "2013-05-31", "last": "2015-01-02", "ticker": "Q2"}],
          "G": [{"id": 4, "first": "2010-01-04", "last": "2015-10-02", "ticker": "GOOG"}],
          "D": [{"id": 5, "first": "2010-01-04", "last": "2014-01-02", "ticker": "DEAD"}]}
    cuts = [{"ticker": "GOOG", "prev_day": "2015-10-02", "ticker_last_day": "2026-12-11"}]
    res = QD.end_kinds(ch, cuts, as_of=asof)
    k = res["kind"]
    assert k[0] == "rename_break" and k[1] == "alive"
    assert k[2] == "delisted" and k[3] == "delisted"                 # NEG: a 31-day return is not a rename
    assert k[4] == "handoff_end" and k[5] == "delisted"
    assert res["survivor"]["P"] and res["survivor"]["G"]
    assert not res["survivor"]["D"] and not res["survivor"]["Q"]


# ── returns ──────────────────────────────────────────────────────────────────────────────────────
def test_NEG_total_returns_dividends_splits_drops():
    adjc = np.array([10.0, 10.0, 10.0, 11.0])
    unadj = np.array([40.0, 40.0, 10.0, 11.0])                        # 4-for-1 on bar 2
    cash = np.array([0.0, 0.4, 0.0, 0.0])
    cnt = {}
    tr = QD.total_returns(adjc, unadj, cash, counter=cnt)
    assert np.isnan(tr[0]) and tr[1] == pytest.approx(0.01) and tr[2] == 0.0 and tr[3] == pytest.approx(0.1)
    tr2 = QD.total_returns(adjc, unadj, np.array([0.0, 45.0, 0.0, 0.0]), counter=cnt)
    assert tr2[1] == 0.0 and cnt["dropped_dividends_n"] == 1


def test_NEG_gap_days_split_days_and_pr_holes(tmp_path):
    days = _spy(tmp_path)
    d = _bdays("2012-01-03", "2012-03-30")
    u = [50.0] * len(d)
    u[10:] = [35.0] * (len(d) - 10)                                    # -30%
    u[20:] = [28.0] * (len(d) - 20)                                    # -20%
    keep = [i for i in range(len(d)) if i != 30]                       # a hole on bar 30
    dd = [d[i] for i in keep]
    uu = [u[i] for i in keep]
    _put(tmp_path, "XX", dd, uu, stretches=[[0, len(dd) - 1, "0000000001"]],
         splits=[("2012-02-01", 1.0, 2.0), ("2009-05-01", 1.0, 3.0)])
    _ident(tmp_path, {"0000000001": ["XX"]})
    p = QD.build_panel(tmp_path, _fund("0000000001"), as_of=days[-1], write=False)
    di = {x: i for i, x in enumerate(p["days"])}
    assert p["gap_days"][0] == [di[d[10]]]
    assert [s[0] for s in p["split_days"][0]] == [di["2012-02-01"]]
    assert np.isnan(p["pr"][di[d[30]], 0]) and np.isnan(p["pr"][di[d[31]], 0])
    assert np.isfinite(p["tr"][di[d[31]], 0])                          # the bar after a hole spans it
    assert set(p) >= set(QD.PANEL_KEYS) and "adj" not in p and "alive_at_end" not in p
    assert p["adjc"].dtype == np.float32 and p["vol"].dtype == np.float32 and p["survivor"].dtype == bool
    assert p["bench"]["SPY"].dtype == np.float64 and p["adjc"].shape == (len(p["days"]), 1)


# ── transport ────────────────────────────────────────────────────────────────────────────────────
class _Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._b, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._b


class _Sess:
    def __init__(self, seq):
        self.seq, self.calls = list(seq), 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        x = self.seq.pop(0)
        if isinstance(x, Exception):
            raise x
        return x


def test_NEG_http_get_retries_and_never_logs_a_key(monkeypatch, caplog):
    monkeypatch.setattr(QD, "_sleep", lambda s: None)
    s = _Sess([_Resp(503), _Resp(200, {"ok": 1})])
    assert QD.http_get("/x", {}, session=s) == (200, {"ok": 1}) and s.calls == 2
    s = _Sess([_Resp(404), _Resp(200)])
    assert QD.http_get("/x", {}, session=s)[0] == 404 and s.calls == 1
    s = _Sess([_Resp(429)] * 10)
    assert QD.http_get("/x", {}, session=s)[0] == 429 and s.calls == MF.MAX_ATTEMPTS
    secret = "sk_live_SECRET123"
    err = RuntimeError(f"HTTPSConnectionPool url=/v2?apiKey={secret} Authorization: Bearer {secret}")
    with caplog.at_level(logging.DEBUG):
        s = _Sess([err] * 10)
        assert QD.http_get("/x", {}, session=s)[0] == -1
    assert caplog.records and all(secret not in r.getMessage() for r in caplog.records)


def test_NEG_fetch_all_resume_limit_and_failed(tmp_path):
    fund = {f"{i:010d}": {"sic": [], "name": "x", "fy": [("2012-03-01", "2011-12-31", None, 1.0, "tag", 2.0)],
                          "shares": [], "claims": [("2012-03-01", (f"T{i}",))]} for i in range(1, 21)}
    calls = []
    d = ["2012-06-01", "2012-06-04"]
    ms = [int(datetime.fromisoformat(x).replace(tzinfo=ET).timestamp() * 1000) for x in d]

    def get(path, params):
        calls.append(path)
        if "/v3/reference/tickers/" in path:
            return 200, {"results": {"cik": "1"}}
        if path.startswith("/v2/aggs/ticker/T7/"):
            return 503, {}
        if "/v2/aggs/" in path:
            return 200, {"results": [{"t": t, "o": 5, "c": 5, "v": 9} for t in ms]}
        return 200, {"results": []}
    ident = QD.fetch_all(fund, tmp_path, end="2012-06-04", limit=5, get=get, workers=2)
    assert ident["usable_ciks"] == 5 and ident["limit"] == 5
    picked = sorted(ident["candidates"])
    assert picked != sorted(fund)[:5]                                   # a stride, never the first N
    assert "T7" not in "".join(ident["failed"]) or "T7" in ident["failed"]
    n_before = len(calls)
    QD.fetch_all(fund, tmp_path, end="2012-06-04", limit=5, get=get, workers=2)
    again = [c for c in calls[n_before:] if "/v2/aggs/" in c and "T7" not in c]
    assert again == []                                                 # on disk -> zero calls
    full = QD.fetch_all(fund, tmp_path, end="2012-06-04", get=get, workers=2)
    assert "T7" in full["failed"]


# ── NBBO / sec / v1 ──────────────────────────────────────────────────────────────────────────────
def test_NEG_half_spread():
    assert QD.half_spread_bps(9.99, 10.01) == pytest.approx(0.01 / 10.0 * 1e4)
    assert QD.half_spread_bps(0, 10.0) is None
    assert QD.half_spread_bps(10.0, 10.0) is None
    assert QD.half_spread_bps(10.02, 10.0) is None
    get = lambda p, q: (200, {"results": [{"bid_price": 9.99, "ask_price": 10.01}]})
    assert QD.nbbo_half_spread_bps("KO", 1, get=get) == pytest.approx(10.0)


def test_NEG_sec_concept_headers_pace_stop_and_404(monkeypatch):
    seen, t = [], [0.0]
    monkeypatch.setattr(QD, "_SEC_LAST", [None])

    def get(url, headers):
        seen.append((t[0], headers, url))
        return 200, {"units": {"USD": [{"end": "2019-12-31", "filed": "2020-02-01", "form": "10-K", "val": 5}]}}
    clock = lambda: t[0]

    def sleep(s):
        t[0] += s
    QD.sec_concept("1", "Assets", get=get, clock=clock, sleep=sleep)
    QD.sec_concept("1", "Assets", get=get, clock=clock, sleep=sleep)
    assert seen[0][1] is SB.SB_HTTP_HEADERS
    assert seen[1][0] - seen[0][0] >= QD.ASFILED_PACE_SEC
    assert "/us-gaap/Assets.json" in seen[0][2] and "CIK0000000001" in seen[0][2]
    assert QD.sec_concept("1", "Assets", get=lambda u, headers: (404, {}), clock=clock, sleep=sleep) == []
    n = len(seen)
    with pytest.raises(QD.SecStop):
        QD.sec_concept("1", "Assets", get=lambda u, headers: (429, {}), clock=clock, sleep=sleep)
    assert len(seen) == n


def test_NEG_fetch_v1_annual():
    rep = [{"end_date": "2025-12-31", "filing_date": "2026-02-20",
            "financials": {MF.INCOME: {"gross_profit": {"value": 40.0}}, MF.BALANCE: {"assets": {"value": 100.0}}}}]
    got = QD.fetch_v1_annual("AAA", fetch=lambda *a, **k: rep)
    assert got == {"end_date": "2025-12-31", "filing_date": "2026-02-20", "gp": 40.0, "assets": 100.0}

    def boom(*a, **k):
        raise MF.FinancialsUnavailable("rate_limited", symbol="BBB")
    assert QD.fetch_v1_annual("BBB", fetch=boom) is None and QD.V1_ERRORS["BBB"] == "rate_limited"


def test_NEG_module_never_touches_mongo_or_the_cache():
    tree = ast.parse((BACKEND / "scripts" / "quality_lowvol_data.py").read_text())
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            names |= {a.name for a in n.names} | {getattr(n, "module", None) or ""}
        names.add(getattr(n, "attr", None) or getattr(n, "id", None) or "")
    assert not any("pymongo" in x for x in names)
    for bad in ("load_prices", "_mongo_put", "_parquet_put", "bulk_cached_frames", "_sec_wait", "_claim_shared_slot"):
        assert bad not in names


# ── audit 12-12 defects 2 + (a): reference names and the OTC handoff ───────────────────────────────
def test_names_agree_on_renames_forms_and_prefixes():
    assert QD.names_agree("Yahoo! Inc.", ["YAHOO INC"])
    assert QD.names_agree("Hansen Natural Corp", ["HANSEN NATURAL CORP", "Monster Beverage Corp"])
    assert QD.names_agree("AT&T Inc.", ["AT&T INC."]) and QD.names_agree("3M Co", ["3M COMPANY"])
    assert QD.names_agree("Laboratory Corp of America Holdings", ["LAB CORP OF AMERICA HOLDINGS"])
    assert QD.names_agree("Air Products and Chemicals", ["AIR PRODUCTS & CHEMICALS INC /DE/"])
    assert QD.names_agree("Facebook", ["Face Book Inc"])                   # a word prefix
    assert QD.names_agree("GE Aerospace", ["GENERAL ELECTRIC CO"])                         # initials
    assert QD.names_agree("Wabtec Inc.", ["WESTINGHOUSE AIR BRAKE TECHNOLOGIES CORP"])     # initials prefix
    assert QD.names_agree("Commault Systems, Inc.", ["COMMVAULT SYSTEMS INC"])             # one edit
    assert QD.names_agree("Cenevo, Inc.", ["CENVEO, INC"]) and QD.names_agree("Delel Us Holdings", ["Delek US Holdings, Inc."])
    assert QD.names_agree("GENERAL STL HLDGS INC COM NEW (NV)", ["GENERAL STEEL HOLDINGS INC"])   # abbreviation
    assert QD.names_agree("C&J ENERGY SVCS INC COM STK (DE)", ["C&J Energy Services, Inc."])
    assert QD.names_agree("United Technologies Corporation", ["UNITED TECHNOLOGIES CORP /DE/"])  # generic words only
    assert QD.names_agree("RF INDUSTRIES LTD", ["R F INDUSTRIES LTD"]) and QD.names_agree("VF Corporation", ["V F CORP"])
    assert QD.names_agree("UNIT CORPORATION", ["UNIT CORP"])                               # spaced letters / one word
    assert QD.names_agree("The RealReal, Inc. Common Stock", ["TheRealReal, Inc."])


def test_NEG_names_disagree_on_the_audit_chains_and_on_shared_stopwords_only():
    assert not QD.names_agree("Yahoo! Inc.", ["FIELDPOINT PETROLEUM CORP"])
    assert not QD.names_agree("Array BioPharma Inc.", ["PHOTOMEDEX INC", "FC Global Realty Inc", "Gadsden Properties, Inc."])
    assert not QD.names_agree("Alpha Holdings Group Inc", ["Omega Holdings Group Corp"])   # stopwords never agree
    assert not QD.names_agree("AB Corp", ["ABC Inc"])                                    # < NAME_TOKEN_MIN prefix
    assert not QD.names_agree("Yahoo! Inc.", []) and not QD.names_agree(None, ["YAHOO INC"])
    assert not QD.names_agree("PARSLEY ENERGY INC", ["Mid-Con Energy Partners, LP"])
    assert not QD.names_agree("W.R. Grace & Co.", ["RIVIERA HOLDINGS CORP"])
    assert not QD.names_agree("Modexus Solutions, Inc.", ["MODINE MANUFACTURING CO"])     # alone: needs the first-bar read
    assert not QD.names_agree("Enbridge Energy Partners", ["Energy Transfer Partners, L.P."])
    assert not QD._osa_le1("abcd", "abdcx") and QD._osa_le1("cenevo", "cenveo") and QD._osa_le1("delel", "delek")


def test_parse_vx_keeps_every_name_and_vx_names_matches(tmp_path):
    a = _row("7", "annual", "FY", "2010", "2010-01-01", "2010-12-31", "2011-02-20", gp=1.0)
    b = _row("7", "annual", "FY", "2012", "2012-01-01", "2012-12-31", "2013-02-20", gp=1.0)
    a["company_name"], b["company_name"] = "HANSEN NATURAL CORP", "Monster Beverage Corp"
    d = _vx(tmp_path, [a, b])
    ent = QD.parse_vx(d)["fund"]["0000000007"]
    assert ent["names"] == ["HANSEN NATURAL CORP", "Monster Beverage Corp"]
    assert QD.vx_names(d) == {"0000000007": ["HANSEN NATURAL CORP", "Monster Beverage Corp"]}


def test_ref_dated_returns_the_name_and_fetch_ticker_keeps_it(tmp_path):
    days = _bdays("2012-06-01", "2012-06-08")
    ms = [int(datetime.fromisoformat(d).replace(tzinfo=ET).timestamp() * 1000) for d in days]

    def get(path, params):
        if "/v2/aggs/" in path:
            return 200, {"results": [{"t": t, "o": 10, "c": 10, "v": 100} for t in ms]}
        if path.startswith("/v3/reference/tickers/"):
            return 200, {"results": {"cik": "316736", "name": "Yahoo! Inc.", "type": "CS"}}
        return 200, {"results": []}
    assert QD.ref_dated("YHOO", days[0], get=get) == {"key": "0000316736", "type": "CS", "name": "Yahoo! Inc."}
    assert QD.ref_dated("YHOO", days[0], get=lambda p, q: (404, {}))["name"] is None
    assert QD.ref_dated("YHOO", days[0], get=lambda p, q: (500, {})) is None
    rec = QD.fetch_ticker("YHOO", start=days[0], end=days[-1], get=get)
    assert rec["refs"][days[0]] == ["0000316736", "Yahoo! Inc."] and rec["refs"][days[-1]][1] == "Yahoo! Inc."
    QD.save_ticker(tmp_path, rec)
    assert QD.load_ticker(tmp_path, "YHOO")["refs"] == rec["refs"]


def test_NEG_ref_names_backfill_resumes_and_never_guesses(tmp_path):
    calls = []

    def get(path, params):
        calls.append(path)
        if "BAD" in path:
            return -1, {}
        return 200, {"results": {"cik": "1", "name": "One Inc"}}
    need = [("ONE", "2015-01-02"), ("BAD", "2015-01-02")]
    got = QD.ref_names_backfill(tmp_path, need, get=get, workers=1)
    assert got[("ONE", "2015-01-02")] == {"key": "0000000001", "name": "One Inc"}
    assert got[("BAD", "2015-01-02")] is None                               # transport failure: no name
    n = len(calls)
    again = QD.ref_names_backfill(tmp_path, need, get=get, workers=1)
    assert again[("ONE", "2015-01-02")]["name"] == "One Inc" and len(calls) == n + 1   # only BAD asked again
    assert QD.ref_names_backfill(tmp_path, need, get=None)[("ONE", "2015-01-02")]["name"] == "One Inc"


def _named_panel(tmp_path, *, yhoo_name="Yahoo! Inc.", refs=True, ref_get=None):
    days = _spy(tmp_path)
    d = _bdays("2012-01-03", "2013-06-28")
    st = [[0, len(d) - 1, "0000316736"]]
    _put(tmp_path, "FPP", d, [5.0] * len(d), stretches=st)
    _put(tmp_path, "YHOO", d, [15.0] * len(d), stretches=st, vol=[1e7] * len(d))
    if refs:
        for t, nm in (("FPP", "FieldPoint Petroleum Corp"), ("YHOO", yhoo_name)):
            rec = QD.load_ticker(tmp_path, t)
            rec["refs"] = {d[0]: ["0000316736", nm], d[-1]: ["0000316736", nm]}
            QD.save_ticker(tmp_path, rec)
    _ident(tmp_path, {"0000316736": ["FPP", "YHOO"]})
    fund = _fund("0000316736")
    fund["0000316736"]["names"] = ["FIELDPOINT PETROLEUM CORP"]
    return QD.build_panel(tmp_path, fund, as_of=days[-1], write=False, ref_get=ref_get), d


def test_build_panel_flags_the_wrong_company_chain(tmp_path):
    p, d = _named_panel(tmp_path)
    tick = {p["identity"][n].split(":")[1]: n for n in range(len(p["cik"]))}
    assert p["name_mismatch"][tick["YHOO"]] and not p["name_mismatch"][tick["FPP"]]
    mm = p["meta"]["name_mismatches"]
    assert [r["tickers"] for r in mm] == ["YHOO"] and mm[0]["ref_names"] == ["Yahoo! Inc."]
    assert mm[0]["vx_names"] == ["FIELDPOINT PETROLEUM CORP"] and p["meta"]["ref_name_counts"]["from_px"] == 2
    assert p["meta"]["ref_name_counts"]["first_bar_reads"] == 0                           # no transport: no re-read


def test_NEG_a_matching_name_and_an_unread_name_are_never_flagged(tmp_path):
    p, d = _named_panel(tmp_path, yhoo_name="FieldPoint Petroleum")
    assert not p["name_mismatch"].any() and p["meta"]["name_mismatches"] == []
    (tmp_path / "x").mkdir()
    p2, _ = _named_panel(tmp_path / "x", refs=False)                     # no name on file, no transport
    assert not p2["name_mismatch"].any() and p2["meta"]["name_unknown_chains_n"] == 2
    assert p2["meta"]["ref_name_counts"]["unread"] == 2


def test_build_panel_reads_a_missing_name_once_and_skips_a_moved_key(tmp_path):
    seen = []

    def get(path, params):
        seen.append(path)
        if "YHOO" in path:
            return 200, {"results": {"cik": "316736", "name": "Yahoo! Inc."}}
        return 200, {"results": {"cik": "999", "name": "Someone Else"}}         # FPP: the key moved
    p, d = _named_panel(tmp_path, refs=False, ref_get=get)
    tick = {p["identity"][n].split(":")[1]: n for n in range(len(p["cik"]))}
    assert p["name_mismatch"][tick["YHOO"]] and not p["name_mismatch"][tick["FPP"]]
    assert p["meta"]["ref_name_counts"] == {"from_px": 0, "read": 1, "unread": 0, "key_moved": 1, "first_bar_reads": 1}
    assert (tmp_path / QD.REF_NAMES_FILE).exists() and len(seen) == 3                     # last bar x2, YHOO's first bar


def test_NEG_a_rename_after_the_snapshot_is_saved_by_the_first_bar_name(tmp_path):
    def get(path, params):
        old = params.get("date") < "2013-01-01"
        return 200, {"results": {"cik": "316736", "name": "FieldPoint Petroleum" if old else "Modexus Solutions"}}
    p, d = _named_panel(tmp_path, refs=False, ref_get=get)
    assert not p["name_mismatch"].any() and p["meta"]["ref_name_counts"]["first_bar_reads"] == 2


def test_end_kinds_otc_handoff_is_a_delisting_by_default():
    assert QD.OTC_HANDOFF_AS_DELIST is True
    asof = "2026-12-11"
    ch = {"O": [{"id": 0, "first": "2010-01-04", "last": "2015-03-02", "ticker": "OTCX"}],
          "H": [{"id": 1, "first": "2010-01-04", "last": "2015-10-02", "ticker": "GOOG"}]}
    cuts = [{"ticker": "OTCX", "prev_day": "2015-03-02", "key_after": QD.REF_NONE, "ticker_last_day": "2026-12-11"},
            {"ticker": "GOOG", "prev_day": "2015-10-02", "key_after": "0001652044", "ticker_last_day": "2026-12-11"}]
    res = QD.end_kinds(ch, cuts, as_of=asof)
    assert res["kind"][0] == "delisted" and not res["survivor"]["O"] and res["otc"] == {0}
    assert res["kind"][1] == "handoff_end" and res["survivor"]["H"]          # NEG: a company handoff is untouched
    alt = QD.end_kinds(ch, cuts, as_of=asof, otc_as_delist=False)
    assert alt["kind"][0] == "handoff_end" and alt["survivor"]["O"] and alt["otc"] == {0}


def test_NEG_end_kinds_reads_the_otc_rule_at_call_time(monkeypatch):
    ch = {"O": [{"id": 0, "first": "2010-01-04", "last": "2015-03-02", "ticker": "OTCX"}]}
    cuts = [{"ticker": "OTCX", "prev_day": "2015-03-02", "key_after": QD.REF_NONE, "ticker_last_day": "2026-12-11"}]
    monkeypatch.setattr(QD, "OTC_HANDOFF_AS_DELIST", False)
    assert QD.end_kinds(ch, cuts, as_of="2026-12-11")["kind"][0] == "handoff_end"


def test_build_panel_carries_both_otc_treatments(tmp_path):
    days = _spy(tmp_path)
    dates, u = _aa_series()
    st, cuts = QD.stretches("OTCX", dates, u, (0, len(dates) - 1), ref=_ref_flip(dates, 20, 1, after=QD.REF_NONE))
    _put(tmp_path, "OTCX", dates, u, stretches=[list(x) for x in st], cuts=cuts)
    _ident(tmp_path, {"0000000001": ["OTCX"]})
    p = QD.build_panel(tmp_path, _fund("0000000001"), as_of=days[-1], write=False)
    assert p["end_kind"] == ["delisted"] and p["end_kind_alt"] == ["handoff_end"]
    assert p["otc_handoff"].tolist() == [True] and not p["survivor"][0]
    assert p["meta"]["otc_handoff_as_delist"] is True and set(p) >= set(QD.PANEL_KEYS)


def test_NEG_sec_concept_cached_keeps_200_and_404_never_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(QD, "_SEC_LAST", [None])
    seen, t = [], [0.0]
    ans = {"Assets": (200, {"units": {"USD": [{"end": "2019-12-31", "filed": "2020-02-01", "form": "10-K", "val": 5}]}}),
           "GrossProfit": (404, {}), "Revenues": (500, {})}

    def get(url, headers):
        seen.append(url)
        assert headers is SB.SB_HTTP_HEADERS
        return ans[url.rsplit("/", 1)[1][:-5]]
    kw = dict(get=get, clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s))
    st = {}
    for _ in range(2):
        assert QD.sec_concept_cached("7", "Assets", tmp_path, stats=st, **kw) == [(None, "2019-12-31", "2020-02-01", "10-K", 5.0)]
        assert QD.sec_concept_cached("7", "GrossProfit", tmp_path, stats=st, **kw) == []
        assert QD.sec_concept_cached("7", "Revenues", tmp_path, stats=st, **kw) is None
    assert st == {"requests": 4, "cache_hits": 2} and len(seen) == 4             # a 500 is asked again; 200 / 404 never
    assert (tmp_path / "0000000007" / "Assets.json.gz").exists() and not (tmp_path / "0000000007" / "Revenues.json.gz").exists()
    with pytest.raises(QD.SecStop):
        QD.sec_concept_cached("8", "Assets", tmp_path, get=lambda u, headers: (403, {}), clock=kw["clock"], sleep=kw["sleep"])
    assert not (tmp_path / "0000000008").exists()
