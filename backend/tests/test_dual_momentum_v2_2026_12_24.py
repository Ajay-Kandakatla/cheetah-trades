"""Dual Momentum v2 and the Treasury-bill hurdle (spec 2026-12-24 §5.1, §2.1, §2.3 D2; WP-B).

Pinned:
  v1    `compute()` output is BYTE-IDENTICAL to the baseline (sha256 of the JSON captured from the untouched
        74961ad1 module on these frozen bars, before any edit), through `frame_fn` and through the real loaders;
        MOD's v1 score is 54.75 (§5.3); `compute()` with no version is v1; v1 refuses v2 keywords.
  bills the stored row shape, the reader, the parity with `scripts/antonacci_fetch.parse_bill`, the pure accrual
        (hand-worked), and every unknown: never a zero, never a pass.
  v2    the bill hurdle is separate from the SPY benchmark; three regime states; a price return at or below the
        bill reads unknown; missing SPY or bill never passes; defensive / unknown names are research, never picks;
        `needs_deal_check` is never a pick [his answer 4]; ETFs blocked but kept; a missing leg has no rank; closed
        bars only; `rank_12_1` sits beside the blend and orders nothing; MOD before / after its filing.
  safety importing `sepa.scanner` loads no `sepa.short_term`; no socket, no loader call, no write; DM_V2_ON read at
        call time.
NEGATIVE cases are mandatory (Rule #6); each was proven by a mutant (build/wpb/mut_b.py).
"""
from __future__ import annotations

import copy
import hashlib
import json
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from sepa import bills as B
from sepa import deal_status as DS
from sepa import dual_momentum as DM
from sepa import eligibility as E
from sepa import split_coverage as SC
from sepa.antonacci import constants as K
from sepa.antonacci import momentum as M
from tests import split_market_fixture as MF

BACKEND = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures"
D24 = date(2026, 12, 24)
ET = DS.ET

if str(BACKEND / "scripts") not in sys.path:
    sys.path.insert(0, str(BACKEND / "scripts"))
import antonacci_fetch as AF  # noqa: E402


# ── frozen bars ───────────────────────────────────────────────────────────────────────────────────────────────────
def _frame(rows):
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")


def _load():
    out = {}
    for s in ("MOD", "CART"):
        out[s] = _frame(json.loads((FIX / "deals" / f"{s}.json").read_text())["bars"])
    for s in ("BMBL", "SGRY", "LIND", "BRZE", "APP"):
        out[s] = _frame(json.loads((FIX / "eligibility" / f"{s}.json").read_text())["bars"])
    e = json.loads((FIX / "antonacci" / "etf_bars_2026_12_24.json").read_text())["symbols"]
    for s, d in e.items():
        out[s] = _frame([[b["date"], b["open"], b["high"], b["low"], b["close"], b["volume"]] for b in d["bars"]])
    out["SHRT"] = out["APP"].iloc[-100:]
    out["TINY"] = out["APP"].iloc[-20:]
    return out


FR = _load()
UNIVERSE = ["MOD", "CART", "BMBL", "SGRY", "LIND", "BRZE", "APP", "XBI", "GDX", "SHRT", "TINY", "NOPE"]
SCAN = {"generated_at": 1798147909, "all_results": [
    {"symbol": s, "name": s + " Inc", "rs_rank": 50 + i, "stage": {"stage": 2}, "is_candidate": i % 2 == 0,
     "entry_setup": None} for i, s in enumerate(UNIVERSE)]}

# sha256 of json.dumps(compute(...), separators=(",", ":")) from the UNTOUCHED module (md5 f9ce8f83…), clock fixed.
GOLDEN = {
    "default": "a48550395cc5900fdde4e920eff8a01d6d2ad8aa097d928c7576c828587b3869",
    "top3": "7e18657313cfc5c5f936bae8a0083e0fafeb8d432924a8b431b211dd87ee7dcb",
    "gate126_rs55": "031e5ee1a21a6f5180f90ba220079eaed02e19ee171675988d4adb9c389ca7eb",
    "loader_no_scan": "9db12342d9eea60f9fae99b8ea7541c989304ebe09aafb078b93d4fb0069dafa",
    "no_spy": "07f1249c74cc68e1e0da902cbc883dce168ff063e2a00ecbe668bbcabadd6cb0",
}
GOLDEN_KW = {"default": {}, "top3": {"top_n": 3}, "gate126_rs55": {"gate_lookback_days": 126, "min_rs_rank": 55}}


class FakeTime:
    def time(self):
        return 1798150000.0

    def gmtime(self, *a):
        import time
        return time.gmtime(1798150000)

    def strftime(self, f, t):
        import time
        return time.strftime(f, t)


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(DM, "time", FakeTime())


def _sha(out) -> str:
    return hashlib.sha256(json.dumps(out, separators=(",", ":")).encode()).hexdigest()


def frames(extra=None, drop=()):
    f = dict(FR)
    f.update(extra or {})
    for s in drop:
        f.pop(s, None)
    return lambda s: f.get(s)


# ── bills and deal docs ───────────────────────────────────────────────────────────────────────────────────────────
def weekdays(a: date, b: date):
    d = a
    while d <= b:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


# 2026-12-26: every weekday needs its own rate, the read needs a time, and neither may come after the moment judged.
# These frozen bars end on 2026-12-24, a day with NO real H.15 release: the 12-23 rate is really out on 12-28 at 16:15,
# when 12-28 is already the last session, so a real window ending 12-24 never passes
# (`test_NEGATIVE_on_the_real_calendar_the_dec_24_window_never_passes`). For the engine tests, and only here, H.15 is
# PRETENDED to come out on 12-24 at 16:15, so the evening of 12-24 is an ordinary evening. Nothing reads ahead.
READ_AT = "2026-12-24T17:00:00-05:00"
REAL_NO_H15 = B.NO_H15
JUDGED = datetime(2026, 12, 24, 23, 59, 59, tzinfo=ET)                 # what `at=D24` means to the engine


@pytest.fixture(autouse=True)
def h15_on_dec_24(monkeypatch):
    monkeypatch.setattr(B, "NO_H15", REAL_NO_H15 - {D24})


def flat_bill(pct=4.0, a=date(2024, 1, 2), b=date(2026, 12, 23), read_at=READ_AT, series="DGS1MO"):
    return B.make_series(series, [(d, pct) for d in weekdays(a, b)], read_at)


def doc(*recs):
    return DS.validate({"schema": DS.SCHEMA, "reviewed_at": "2026-12-24", "records": list(recs)})


def review(sym, at="2026-12-20T15:00:00Z"):
    return {"symbol": sym, "role": "unknown", "type": None, "status": DS.NO_DEAL_FOUND, "known_from": at,
            "status_history": [], "terms_history": [], "evidence": []}


EMPTY = doc()
REVIEWED = doc(review("SGRY"), review("CART"), review("LIND"), review("APP"), review("ZZJ"))


def facts_with(d):
    """Fixture updated 2026-12-25 (R2): the judge blocks a name whose splits were not read for every judged day, so the
    injected facts say "read from 2024 through 12-31, none on file"."""
    return lambda s: {"splits": split_rows(s), "deals_doc": d}


def split_rows(sym, rows=(), **sub):
    rec = dict({"status": "ok", "since": "2024-01-02", "read_at": "2026-12-31T21:00:00Z", "rows": list(rows)}, **sub)
    return E.SplitRows(rows, SC.Evidence(sym, rec, {}, MF.wide(sym, rows)))


def v2(bill="flat", d=REVIEWED, fx=None, **kw):
    b = flat_bill() if bill == "flat" else bill
    kw.setdefault("frame_fn", frames())
    kw.setdefault("at", D24)
    return DM.compute(scan=kw.pop("scan", SCAN), version="v2", bill=b, facts_fn=fx or facts_with(d), **kw)


def row(out, sym):
    return next(r for r in out["rows"] if r["symbol"] == sym)


def zzj():
    """INVENTED name for ordering only: CART's bars with the last 21 closes × 1.5, so the blend (which reads the last
    month) ranks it first while its 12-minus-1 (which skips that month) equals CART's."""
    df = FR["CART"].copy()
    for c in ("open", "high", "low", "close"):
        df.iloc[-21:, df.columns.get_loc(c)] = df[c].iloc[-21:] * 1.5
    return df


# ═════════════════════════════════════════════ v1: byte-identical ═════════════════════════════════════════════════
@pytest.mark.parametrize("key", list(GOLDEN_KW))
def test_v1_output_is_byte_identical_to_the_baseline(clock, key):
    out = DM.compute(scan=SCAN, frame_fn=frames(), **GOLDEN_KW[key])
    assert _sha(out) == GOLDEN[key]
    assert _sha(DM.compute(scan=SCAN, frame_fn=frames(), version="v1", **GOLDEN_KW[key])) == GOLDEN[key]


def test_v1_through_the_real_loaders_is_byte_identical(clock, monkeypatch):
    monkeypatch.setattr(DM.prices, "load_prices", lambda s, *a, **k: FR.get(s))
    monkeypatch.setattr(DM.sepa_scanner, "load_latest", lambda: SCAN)
    assert _sha(DM.compute()) == GOLDEN["default"]
    monkeypatch.setattr(DM.sepa_scanner, "load_latest", lambda: None)
    assert _sha(DM.compute()) == GOLDEN["loader_no_scan"]


def test_v1_without_spy_is_byte_identical_including_its_false_defensive_label(clock):
    out = DM.compute(scan=SCAN, frame_fn=frames(drop=("SPY",)))
    assert _sha(out) == GOLDEN["no_spy"]
    assert out["regime"]["risk_on"] is False and "served_version" not in out


def test_v1_mod_scores_54_75_as_stored_on_12_24():
    out = DM.compute(scan=SCAN, frame_fn=frames())
    assert row(out, "MOD")["score"] == 54.75
    assert "MOD" in [p["symbol"] for p in out["picks"]]       # v1 has no deal check: unchanged, on purpose


def test_NEGATIVE_v1_refuses_v2_keywords_and_an_unknown_version_raises():
    for kw in ({"bill": flat_bill()}, {"at": D24}, {"facts_fn": lambda s: {}}, {"spy_dividends": object()}):
        with pytest.raises(TypeError):
            DM.compute(scan=SCAN, frame_fn=frames(), **kw)
    with pytest.raises(ValueError):
        DM.compute(scan=SCAN, frame_fn=frames(), version="v3")


def test_served_version_reads_the_switch_at_call_time(monkeypatch):
    assert K.DM_V2_ON is False and DM.served_version() == "v1"
    monkeypatch.setattr(K, "DM_V2_ON", True)
    assert DM.served_version() == "v2"
    monkeypatch.setattr(K, "DM_V2_ON", 1)                    # only `is True` is on (WP-A's reader)
    assert DM.served_version() == "v1"


# ═════════════════════════════════════════════ bills: shape, reader, parity ═══════════════════════════════════════
def _fred_body(pairs):
    return {"observations": [{"date": d, "value": v} for d, v in pairs]}


def test_bill_series_ids_equal_the_fetch_scripts_allow_list():
    assert B.SERIES == AF.BILL_SERIES and B.DEFAULT_SERIES == AF.DEFAULT_BILL_SERIES


def test_fetch_output_round_trips_through_the_stored_rows():
    parsed = AF.parse_bill(_fred_body([("2026-12-22", "4.34"), ("2026-12-19", "4.31"), ("2026-12-23", ".")]),
                           "DGS1MO")
    parsed["source"] = "https://api.stlouisfed.org/fred/series/observations?series_id=DGS1MO"
    rows = B.rows_from_parsed(parsed, "2026-12-24T07:05:00-05:00")
    assert [r["_id"] for r in rows] == ["bill|2026-12-19", "bill|2026-12-22", "bill|2026-12-23", "bill|read"]
    assert rows[0] == {"_id": "bill|2026-12-19", "kind": "bill", "date": "2026-12-19", "series": "DGS1MO",
                       "yield_pct": 4.31, "basis": B.SERIES["DGS1MO"], "quote": B.QUOTE,
                       "source": parsed["source"], "read_at": "2026-12-24T07:05:00-05:00"}
    assert rows[2]["yield_pct"] is None and rows[2]["no_rate"] is True              # FRED's "." is kept as a row
    assert rows[-1]["covered_to"] == "2026-12-22" and rows[-1]["observations_n"] == 2 and rows[-1]["no_rate_n"] == 1
    assert all("api_key" not in json.dumps(r) for r in rows)
    s = B.from_rows(list(reversed(rows)))
    assert s.observations == ((date(2026, 12, 19), 4.31), (date(2026, 12, 22), 4.34))
    assert s.covered_to == date(2026, 12, 22) and s.series == "DGS1MO"              # proved, not the read day
    assert s.no_rate_days == (date(2026, 12, 23),)
    f = dict(parsed, result="found", fetched_at="2026-12-24T07:05:00-05:00")
    assert B.from_fetch_file(f) == s


def test_read_stored_uses_only_a_read_on_the_injected_handle():
    rows = B.rows_from_parsed(AF.parse_bill(_fred_body([("2026-12-22", "4.34")]), "DGS1MO"), "2026-12-24")

    class Coll:
        def __init__(self):
            self.calls = []

        def find(self, q, *a):
            self.calls.append(q)
            return iter(copy.deepcopy(rows))

        def __getattr__(self, name):                          # any write method would raise here
            raise AssertionError(f"write {name} called")

    c = Coll()
    got = B.read_stored({B.COLLECTION: c})
    assert got.observations == ((date(2026, 12, 22), 4.34),) and c.calls == [
        {"kind": {"$in": [B.KIND_ROW, B.KIND_READ]}, "series": "DGS1MO"}]
    assert B.read_stored(None) is None


@pytest.mark.parametrize("bad", [
    [{"kind": "bill", "series": "DTB3", "date": "2026-12-22", "yield_pct": 4.0, "quote": B.QUOTE}],
    [{"kind": "corp", "series": "DGS1MO"}],
    [{"kind": "bill", "series": "DGS1MO", "date": "2026-12-22", "yield_pct": 4.0, "quote": "price"}],
])
def test_NEGATIVE_from_rows_refuses_a_mixed_or_foreign_row(bad):
    with pytest.raises(ValueError):
        B.from_rows(bad + [{"kind": B.KIND_READ, "series": "DGS1MO", "covered_to": "2026-12-24"}])


def test_NEGATIVE_from_rows_without_a_read_row_or_observation_is_not_loaded():
    obs = {"kind": "bill", "series": "DGS1MO", "date": "2026-12-22", "yield_pct": 4.0, "quote": B.QUOTE}
    assert B.from_rows([obs]) is None
    assert B.from_rows([{"kind": B.KIND_READ, "series": "DGS1MO", "covered_to": "2026-12-24"}]) is None
    assert B.from_rows([]) is None


@pytest.mark.parametrize("series,obs,cov", [
    ("BIL", [("2026-12-22", 4.0)], D24),                       # an ETF price is never the bill
    ("DGS1M0", [("2026-12-22", 4.0)], D24),                    # a typo is refused
    ("DGS1MO", [("2026-12-22", 4.0), ("2026-12-22", 4.1)], D24),
    ("DGS1MO", [("2026-12-22", float("nan"))], D24),
    ("DGS1MO", [("2026-12-22", None)], D24),
    ("DGS1MO", [("2026-12-25", 4.0)], D24),                    # observed after the read day
])
def test_NEGATIVE_make_series_refuses(series, obs, cov):
    with pytest.raises(ValueError):
        B.make_series(series, obs, cov)


def test_the_same_yield_twice_is_one_observation():
    s = B.make_series("DGS1MO", [("2026-12-22", 4.0), (date(2026, 12, 22), 4.0)], D24)
    assert len(s.observations) == 1


def test_NEGATIVE_rows_from_parsed_and_fetch_file_refuse_what_is_not_a_yield_read():
    with pytest.raises(ValueError):
        B.rows_from_parsed({"series": "DGS1MO", "kind": "price", "observations": []}, "2026-12-24")
    assert B.from_fetch_file({"result": "error"}) is None
    assert B.from_fetch_file({"result": "found", "kind": B.QUOTE, "series": "DGS1MO", "observations": []}) is None


# ═════════════════════════════════════════════ bills: the accrual ═════════════════════════════════════════════════
def test_accrual_hand_worked_constant_rate():
    s = flat_bill(3.65, date(2026, 12, 1), date(2026, 12, 10))
    a = B.accrue(s, date(2026, 12, 1), date(2026, 12, 11), JUDGED)
    assert a.reason is None and a.days == 10
    assert a.value == pytest.approx(1.0001 ** 10 - 1, abs=1e-15)          # 3.65 / 100 / 365 = 0.0001 a day


def test_accrual_carries_the_last_rate_over_weekends_and_never_reads_ahead():
    s = B.make_series("DGS1MO", [("2026-12-04", 7.3), ("2026-12-07", 3.65), ("2026-12-08", 3.65)], READ_AT)
    a = B.accrue(s, date(2026, 12, 4), date(2026, 12, 9), JUDGED)     # Fri Sat Sun at 7.3, Mon Tue at 3.65
    assert a.value == pytest.approx(1.0002 ** 3 * 1.0001 ** 2 - 1, abs=1e-15)
    assert a.max_carry_days == 3 and a.first_rate_date == date(2026, 12, 4) and a.last_rate_date == date(2026, 12, 8)
    b = B.accrue(s, date(2026, 12, 5), date(2026, 12, 7), JUDGED)     # Sat, Sun: Friday's rate, not Monday's
    assert b.value == pytest.approx(1.0002 ** 2 - 1, abs=1e-15)


def test_a_year_at_4_pct_is_4_09_pct_over_366_calendar_days():
    a = B.accrue(flat_bill(), date(2025, 12, 23), D24, JUDGED)
    assert a.days == 366 and round(a.value * 100, 2) == 4.09


def test_the_read_must_follow_the_release_of_the_last_accrued_day():
    """Pin updated 2026-12-26: it said a read ON the last accrued day was enough. The 12-10 rate is out on 12-11."""
    w = (date(2026, 12, 1), date(2026, 12, 11))
    assert B.accrue(flat_bill(3.65, w[0], date(2026, 12, 10), "2026-12-11T16:15:00-05:00"), *w, JUDGED).value is not None
    early = B.accrue(flat_bill(3.65, w[0], date(2026, 12, 10), "2026-12-10T23:59:59-05:00"), *w, JUDGED)
    assert early.value is None and early.reason == B.R_READ_STALE and early.missing_date == date(2026, 12, 10)


@pytest.mark.parametrize("series,start,end,why", [
    (None, date(2026, 12, 1), date(2026, 12, 11), B.R_NOT_LOADED),
    (B.BillSeries("DGS1MO", (), D24), date(2026, 12, 1), date(2026, 12, 11), B.R_NOT_LOADED),
    (B.make_series("DTB3", [("2026-01-02", 4.0)], READ_AT), date(2026, 2, 1), date(2026, 3, 1), B.R_DISCOUNT),
    (B.make_series("DGS1MO", [("2026-12-02", 4.0)], READ_AT), date(2026, 12, 1), date(2026, 12, 11),
     B.R_STARTS_LATE),
    (flat_bill(a=date(2026, 12, 1), b=date(2026, 12, 8), read_at="2026-12-09T17:00:00-05:00"), date(2026, 12, 1),
     date(2026, 12, 11), B.R_READ_STALE),
    (B.make_series("DGS1MO", [("2026-12-01", 4.0)], None), date(2026, 12, 1), date(2026, 12, 11), B.R_READ_TIME),
    (B.make_series("DGS1MO", [("2026-12-01", 4.0)], READ_AT), date(2026, 12, 11), date(2026, 12, 11), B.R_BAD_WINDOW),
])
def test_NEGATIVE_accrual_unknowns_are_none_never_zero(series, start, end, why):
    a = B.accrue(series, start, end, JUDGED)
    assert a.value is None and a.reason == why and a.text


def test_bill_return_is_the_momentum_type_on_the_same_dates():
    br = B.bill_return(flat_bill(), date(2025, 12, 23), D24, JUDGED)
    assert isinstance(br, M.BillReturn) and (br.start, br.end) == (date(2025, 12, 23), D24)
    assert br.basis == M.BASIS_BILL and br.as_of == "2026-12-23" and br.source == "DGS1MO"


# ═════════════════════════════════════════════ v2: regime, hurdle, benchmark ══════════════════════════════════════
def test_v2_risk_on_when_spy_beats_the_bill_over_the_same_dates():
    out = v2()
    rg = out["regime"]
    assert out["served_version"] == "v2" and rg["state"] == DM.REGIME_RISK_ON and rg["risk_on"] is True
    assert rg["spy_return_gate"] == 7.6 and rg["bill_return_gate"] == 4.09 and rg["excess"] == 3.51
    assert rg["window"] == {"start": "2025-12-23", "end": "2026-12-24"} and "12-month" in rg["label"]


def test_NEGATIVE_spy_at_or_below_the_bill_on_price_alone_is_unknown_never_defensive():
    out = v2(bill=flat_bill(pct=20.0))
    rg = out["regime"]
    assert rg["state"] == DM.REGIME_UNKNOWN and rg["reason"] == M.R_PRICE_NOT_ABOVE_BILL
    assert "dividends not counted" in rg["label"] and out["picks"] == []
    assert out["research_header"] == "Research only: market state not known"


def test_v2_defensive_needs_spy_total_return():
    divs = M.Dividends(date(2025, 1, 1), date(2026, 12, 31), {})      # read, none paid (a test input)
    out = v2(bill=flat_bill(pct=20.0), spy_dividends=divs)
    rg = out["regime"]
    assert rg["state"] == DM.REGIME_DEFENSIVE and rg["basis"] == M.BASIS_TOTAL and rg["risk_on"] is False
    assert out["picks"] == [] and out["research_header"] == "Research only: market defensive"
    assert [r["symbol"] for r in out["research"]] == ["LIND", "SGRY", "CART"]  # CART's 25.47 still beats 22.1
    assert all(r["rank"] is None for r in out["research"])


def test_NEGATIVE_bill_missing_means_no_stock_qualifies_and_the_regime_is_unknown():
    out = v2(bill=None)
    assert out["regime"]["state"] == DM.REGIME_UNKNOWN and out["regime"]["reason"] == M.R_BILL_NOT_LOADED
    assert out["regime"]["label"] == "NOT KNOWN — Treasury-bill rate not loaded"
    assert out["bill"]["loaded"] is False and out["bill"]["text"] == "Treasury-bill rate not loaded"
    assert out["picks"] == [] and out["research"] == [] and out["needs_deal_check"] == []
    for r in out["rows"]:
        assert r["tbill_hurdle"]["pass"] is None and r["abs_mom_pass"] is None
        assert r["status"] in (E.BLOCKED, E.UNKNOWN)
    assert row(out, "SGRY")["status"] == E.UNKNOWN and row(out, "SGRY")["reasons"] == [E.BILL_NOT_LOADED]


def test_NEGATIVE_a_stale_bill_read_is_not_loaded():
    out = v2(bill=flat_bill(b=date(2026, 11, 30), read_at="2026-12-01T17:00:00-05:00"))
    assert out["regime"]["state"] == DM.REGIME_UNKNOWN and out["picks"] == []
    assert row(out, "SGRY")["tbill_hurdle"]["value"] is None


def _blocked_reply(out, code, day, text):
    """A loaded bill that blocks says so in the served reply: the regime's label, the bill's own text, every row."""
    assert out["regime"]["state"] == DM.REGIME_UNKNOWN and out["regime"]["risk_on"] is False
    assert out["picks"] == out["research"] == out["needs_deal_check"] == []
    assert out["regime"]["label"] == f"NOT KNOWN — {text}" and out["regime"]["bill_reason"] == code
    b = out["bill"]
    assert b["loaded"] is True and (b["reason"], b["missing_date"], b["text"]) == (code, day, text)
    assert b["label"] == "operational proxy: 1-month Treasury yield accrued, not an observed bill total return"
    h = row(out, "SGRY")["tbill_hurdle"]
    assert h["pass"] is None and (h["bill_reason"], h["bill_missing_date"], h["bill_text"]) == (code, day, text)
    assert out["regime"]["reason"] == h["reason"] == M.R_BILL_NOT_LOADED                  # the old code field: unchanged
    assert B.TEXT[B.R_NOT_LOADED] not in json.dumps(out)
    return True


NOT_OUT_1223 = "a Treasury-bill rate was not out yet at the moment judged: 2026-12-23"


@pytest.mark.parametrize("read_at,b", [("2026-12-28T17:00:00-05:00", date(2026, 12, 23)),
                                       ("2026-12-24T17:00:00-05:00", date(2026, 12, 22))])
def test_NEGATIVE_on_the_real_calendar_the_dec_24_window_never_passes(monkeypatch, read_at, b):
    """The critic's demo (a read from 12-28 judged on 12-24) and the honest read. At 12-28 16:15, when the rate is out,
    12-28 is already the last session."""
    monkeypatch.setattr(B, "NO_H15", REAL_NO_H15)
    bill = flat_bill(b=b, read_at=read_at)
    for at in (datetime(2026, 12, 24, 17, 0, tzinfo=ET), datetime(2026, 12, 28, 16, 0, tzinfo=ET)):
        out = v2(bill=bill, at=at)
        assert out["session"] == "2026-12-24" and _blocked_reply(out, B.R_NOT_OUT, "2026-12-23", NOT_OUT_1223)
    late = v2(bill=bill, at=datetime(2026, 12, 28, 16, 15, tzinfo=ET))
    assert late["session"] == "2026-12-28" and late["picks"] == []


def test_NEGATIVE_a_read_from_after_the_engines_moment_blocks():
    out = v2(bill=flat_bill(read_at="2026-12-24T17:00:01-05:00"), at=datetime(2026, 12, 24, 17, 0, tzinfo=ET))
    assert _blocked_reply(out, B.R_READ_LATER, None, "the Treasury-bill read was made after the moment judged")
    ok = v2(at=datetime(2026, 12, 24, 17, 0, tzinfo=ET))                                  # read that same second
    assert ok["regime"]["state"] == DM.REGIME_RISK_ON and len(ok["picks"]) == 3


def test_NEGATIVE_a_gap_in_a_loaded_bill_is_named_with_its_first_day():
    s = B.make_series("DGS1MO", [(d, 4.0) for d in weekdays(date(2025, 12, 1), date(2026, 12, 23))
                                 if d not in (date(2026, 3, 10), date(2026, 5, 5))], READ_AT)
    assert _blocked_reply(v2(bill=s), B.R_MISSING, "2026-03-10", "an expected Treasury-bill rate is missing: 2026-03-10")


OLD_BILL_KEYS = {"series", "basis", "covered_to", "last_observation", "read_at", "loaded", "text"}
OLD_HURDLE_KEYS = {"state", "pass", "value", "stock", "basis", "bill_basis", "as_of", "series", "window", "reason"}
OLD_REGIME_KEYS = {"spy_return_12m", "spy_return_gate", "bill_return_gate", "excess", "basis", "window",
                   "lookback_label", "session", "spy_last_bar", "state", "risk_on", "reason", "label"}


def test_NEGATIVE_the_new_fields_are_additive_and_absent_when_no_bill_is_loaded():
    none, ok = v2(bill=None), v2()
    assert set(none["bill"]) == OLD_BILL_KEYS and set(none["regime"]) == set(ok["regime"]) == OLD_REGIME_KEYS
    assert set(ok["bill"]) == OLD_BILL_KEYS | {"label"} and ok["bill"]["text"] is None
    for r in none["rows"] + ok["rows"]:
        assert set(r["tbill_hurdle"]) == OLD_HURDLE_KEYS


def test_NEGATIVE_spy_missing_never_passes():
    out = v2(frame_fn=frames(drop=("SPY",)))
    rg = out["regime"]
    assert rg["state"] == DM.REGIME_UNKNOWN and rg["reason"] == M.R_SPY_MISSING and rg["risk_on"] is False
    assert "SPY 12-month return not loaded" in rg["label"]
    assert out["picks"] == [] and out["research"] == []
    for r in out["rows"]:
        assert r["beats_spy"] is None and r["spy_benchmark"]["beats"] is None
        assert r["status"] != E.ELIGIBLE and r["rank_12_1"] is None
    assert row(out, "SGRY")["status"] == E.UNKNOWN and E.SPY_NOT_KNOWN in row(out, "SGRY")["reasons"]


def test_hurdle_and_benchmark_are_two_fields():
    r = row(v2(), "SGRY")
    h, b = r["tbill_hurdle"], r["spy_benchmark"]
    assert h["state"] == M.PASS and h["pass"] is True and h["value"] == 4.09 and h["stock"] == 78.69
    assert h["basis"] == M.BASIS_PRICE and h["bill_basis"] == M.BASIS_BILL and h["series"] == "DGS1MO"
    assert h["window"] == {"start": "2025-12-23", "end": "2026-12-24"} and h["as_of"] == "2026-12-23"
    assert b == {"value": 7.6, "beats": True, "basis": M.BASIS_PRICE, "reason": None}
    assert r["beats_spy"] is True


def test_NEGATIVE_price_return_at_or_below_the_bill_reads_unknown_never_fail():
    h = row(v2(), "APP")["tbill_hurdle"]
    assert h["state"] == M.UNKNOWN and h["pass"] is None and h["reason"] == M.R_PRICE_NOT_ABOVE_BILL


def test_NEGATIVE_a_stock_below_spy_is_shown_not_gated():
    out = v2(bill=flat_bill(pct=1.0))
    r = row(out, "CART")
    assert r["spy_benchmark"]["beats"] is True
    big = v2(bill=flat_bill(pct=1.0), frame_fn=frames({"SPY": FR["LIND"]}))   # SPY swapped for a +174% series
    c = row(big, "CART")
    assert c["spy_benchmark"]["beats"] is False and c["beats_spy"] is False
    assert "CART" in [p["symbol"] for p in big["picks"]]                    # HC-4: SPY shown, not a gate


def test_NEGATIVE_a_stale_stock_window_is_not_compared_with_spy():
    stale = FR["SGRY"].iloc[:-1]
    r = row(v2(frame_fn=frames({"SGRY": stale})), "SGRY")
    assert r["spy_benchmark"]["beats"] is None and r["spy_benchmark"]["reason"] == DM.R_WINDOW_DIFFERS
    assert r["status"] == E.BLOCKED and E.HISTORY in r["reasons"]


# ═════════════════════════════════════════════ v2: who is a pick ══════════════════════════════════════════════════
def test_v2_picks_are_eligible_names_above_the_bill_in_the_old_blend_order():
    out = v2(frame_fn=frames({"ZZJ": zzj()}), scan={"all_results": SCAN["all_results"] + [
        {"symbol": "ZZJ", "rs_rank": 70, "stage": {"stage": 2}}]})
    assert [p["symbol"] for p in out["picks"]] == ["LIND", "ZZJ", "SGRY", "CART"]
    assert [p["rank"] for p in out["picks"]] == [1, 2, 3, 4]
    assert out["order_note"] == "Order: old blend, unproven"
    r121 = {p["symbol"]: p["rank_12_1"] for p in out["picks"]}
    assert r121 == {"LIND": 1, "SGRY": 2, "CART": 3, "ZZJ": 4}             # tie on 12-1 broken by symbol
    assert row(out, "ZZJ")["return_12_1"] == row(out, "CART")["return_12_1"]  # the skipped month is skipped


def test_rank_12_1_is_the_momentum_engines_number_on_spys_calendar():
    out = v2()
    c = FR["CART"]["close"].tolist()
    assert row(out, "CART")["return_12_1"] == round((c[-(M.skip_sessions() + 1)] / c[-M.bars_needed()] - 1) * 100, 2)
    cal = M.sessions_from(FR["SPY"], D24)
    assert row(out, "CART")["return_12_1"] == round(M.series_momentum("CART", FR["CART"], cal).mom_12_1 * 100, 2)


def test_NEGATIVE_rank_12_1_orders_nothing_and_ranks_only_the_pool():
    out = v2()
    assert [p["symbol"] for p in out["picks"]] == ["LIND", "SGRY", "CART"]
    for r in out["rows"]:
        if r["symbol"] not in ("LIND", "SGRY", "CART"):
            assert r["rank_12_1"] is None and r["rank"] is None


def test_NEGATIVE_a_name_nobody_deal_checked_is_never_a_pick():
    out = v2(d=EMPTY)
    assert out["picks"] == [] and out["regime"]["state"] == DM.REGIME_RISK_ON
    assert [r["symbol"] for r in out["needs_deal_check"]] == ["SGRY", "MOD", "CART"]
    assert out["needs_deal_check_count"] == 3
    m = row(out, "MOD")
    assert m["status"] == E.NEEDS_DEAL_CHECK and E.DEAL_NOT_CHECKED_TAG in m["tags"] and m["rank"] is None


def test_mod_with_the_reviewed_record_is_blocked_after_its_filing_and_not_before():
    fx = lambda s: {"splits": split_rows(s)}  # the shipped reviewed file (R2 refix)
    after = row(v2(fx=fx), "MOD")
    assert after["status"] == E.BLOCKED and after["reasons"] == [E.DEAL]
    before = row(v2(fx=fx, at=date(2026, 12, 8), bill=flat_bill(b=date(2026, 12, 7),
                                                                  read_at="2026-12-08T17:00:00-05:00")),
                 "MOD")
    assert before["status"] == E.NEEDS_DEAL_CHECK and E.DEAL_NOT_CHECKED_TAG in before["tags"]


def test_NEGATIVE_etfs_are_blocked_but_kept_in_the_full_table():
    out = v2()
    for s in ("XBI", "GDX"):
        assert row(out, s)["status"] == E.BLOCKED and E.ETF in row(out, s)["reasons"]
    assert "XBI" not in [p["symbol"] for p in out["picks"]]
    assert row(out, "XBI")["tbill_hurdle"]["pass"] is True                 # it would pass the hurdle: blocked anyway


def test_v2_keeps_every_universe_row_with_its_status():
    out = v2()
    assert [r["symbol"] for r in out["rows"]].count("TINY") == 1 and out["universe_size"] == len(UNIVERSE)
    assert row(out, "NOPE")["status"] == E.BLOCKED and row(out, "TINY")["status"] == E.BLOCKED
    assert sum(out["counts"].values()) == len(UNIVERSE)


def test_NEGATIVE_a_missing_leg_has_no_rank_and_no_raw_return_fallback():
    short = FR["CART"].iloc[-200:]
    v1 = DM.compute(scan=SCAN, frame_fn=frames({"CART": short}), gate_lookback_days=126)
    assert "CART" in [p["symbol"] for p in v1["picks"]] and row(v1, "CART")["score"] is None   # v1's fallback
    out = v2(frame_fn=frames({"CART": short}), gate_lookback_days=126)
    r = row(out, "CART")
    assert r["score"] is None and r["rank"] is None and E.MISSING_LEG in r["reasons"]
    assert "CART" not in [p["symbol"] for p in out["picks"]]


def test_NEGATIVE_a_zero_score_is_ranked_as_zero_not_by_its_raw_return(monkeypatch):
    real = DM._blend
    monkeypatch.setattr(DM, "_blend", lambda rt: 0.0 if (rt.get("return_12m") or 0) > 100 else real(rt))
    out = v2()
    assert [p["symbol"] for p in out["picks"]] == ["SGRY", "CART", "LIND"]


def test_NEGATIVE_rs_floor_and_top_n_still_apply():
    assert [p["symbol"] for p in v2(top_n=1)["picks"]] == ["LIND"]
    floor = SCAN["all_results"][5]["rs_rank"]                              # LIND's
    assert [p["symbol"] for p in v2(min_rs_rank=floor + 1)["picks"]] == []


# ═════════════════════════════════════════════ v2: bars, lookback, empty ══════════════════════════════════════════
def _at(h, m):
    return datetime(2026, 12, 24, h, m, tzinfo=ET)


def test_NEGATIVE_todays_unfinished_bar_never_enters():
    # 2026-12-24 is a half day: the regular close is 13:00 ET (`rth_close_time`), plus the house settle
    early = row(v2(at=_at(12, 0)), "SGRY")
    late = row(v2(at=_at(13, 5)), "SGRY")
    cut = row(v2(frame_fn=frames({k: v.iloc[:-1] for k, v in FR.items()}), at=_at(13, 5)), "SGRY")
    assert early["return_gate"] == cut["return_gate"] != late["return_gate"]
    assert early["tbill_hurdle"]["window"]["end"] == "2026-12-23" and early["bars_basis"] == DM.BARS_CLOCK


def test_NEGATIVE_a_bar_after_the_as_of_day_is_invisible():
    ahead = row(v2(at=date(2026, 12, 23)), "SGRY")
    cut = row(v2(frame_fn=frames({k: v.iloc[:-1] for k, v in FR.items()}), at=date(2026, 12, 23)), "SGRY")
    assert ahead["return_gate"] == cut["return_gate"] and ahead["tbill_hurdle"]["window"]["end"] == "2026-12-23"


def test_a_stored_doc_is_closed_by_its_stamp():
    def meta(cached):
        return lambda s: None if FR.get(s) is None else {"frame": FR[s], "cached_at": cached}
    before = _at(12, 0).timestamp()                                       # cached before the 13:00 half-day close
    after = _at(13, 30).timestamp()
    p = row(v2(frame_fn=meta(before), at=_at(17, 0)), "SGRY")
    q = row(v2(frame_fn=meta(after), at=_at(17, 0)), "SGRY")
    assert p["bars_basis"] == q["bars_basis"] == DM.BARS_PROVEN
    assert p["tbill_hurdle"]["window"]["end"] == "2026-12-23" and q["tbill_hurdle"]["window"]["end"] == "2026-12-24"


@pytest.mark.parametrize("n,label", [(252, "12-month"), (126, "6-month"), (63, "3-month"), (100, "100-session")])
def test_the_label_names_the_real_lookback(n, label):
    assert DM.gate_label(n) == label
    out = v2(gate_lookback_days=n)
    assert out["gate_label"] == label and f"SPY {label}" in out["regime"]["label"]
    assert out["regime"]["spy_return_gate"] == DM._return_pct(FR["SPY"], n)


def test_NEGATIVE_no_scan_is_unknown_with_no_picks():
    out = DM.compute(scan={}, frame_fn=frames(), version="v2", bill=flat_bill(), at=D24)
    assert out["error"] == "no_scan" and out["regime"]["state"] == DM.REGIME_UNKNOWN
    assert out["picks"] == [] and out["research"] == [] and out["served_version"] == "v2"


# ═════════════════════════════════════════════ safety ═════════════════════════════════════════════════════════════
def test_importing_scanner_loads_no_short_term_eligibility_or_bills():
    code = ("import sys; import sepa.scanner, sepa.dual_momentum; "
            "bad = [m for m in sys.modules if m.startswith('sepa.short_term') or m in "
            "('sepa.eligibility', 'sepa.bills', 'sepa.antonacci.momentum')]; print(bad); "
            "import sepa.bills; print([m for m in sys.modules if m.startswith('sepa.short_term')])")
    p = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, timeout=120,
                       env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip().splitlines()[-2:] == ["[]", "[]"]


def test_v2_makes_no_network_call_no_loader_call_and_no_write(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network or loader touched")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setattr(DM.prices, "load_prices", boom)
    monkeypatch.setattr(DM.sepa_scanner, "load_latest", boom)
    out = v2()
    assert [p["symbol"] for p in out["picks"]] == ["LIND", "SGRY", "CART"]


def test_bills_module_has_no_fetch_or_write_path():
    import ast
    tree = ast.parse((BACKEND / "sepa" / "bills.py").read_text())
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add(n.module)
    assert mods <= {"__future__", "math", "dataclasses", "datetime", "typing", "zoneinfo", "sepa.antonacci.momentum",
                    "hashlib", "re"}                              # 2026-12-26: the pinned French study file
    calls = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not calls & {"insert_one", "insert_many", "update_one", "update_many", "replace_one", "bulk_write",
                        "delete_one", "delete_many", "write_text", "post"}
    assert "open" not in {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
