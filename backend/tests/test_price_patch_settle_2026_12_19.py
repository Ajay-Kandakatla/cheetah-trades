"""D2 / D2b / D3 — `patch_latest_closes` overwrites today's bar by DAY, shares ONE echo test with the read guard, and
first settles the last CLOSED market day to Massive's grouped-daily final bar (2026-12-19, spec pricefix §3.2–§3.3).

Replays from the 2026-12-19 probes: KOD 12-18 (a Luk full fetch at 13:06 ET stored 123.425 / 838,818 stamped 02:00;
the 16:30 patch matched nothing, final 121.08 / 2,101,522) and AVPT 12-14 (1,341,730 stored as of 16:30, final
2,605,319.25). Clock recipe: the stubbed snapshot carries a FIXED past weekday; every `patch_latest_closes` call
stubs or wraps `settle_closed_bars`; `settle_closed_bars` itself always gets `now` / `day` / `final` / `coll`.
No test here reaches Massive or Mongo.
"""
from __future__ import annotations

import copy
import inspect
import logging
import time
from datetime import date, datetime

import pandas as pd
import pytest

from sepa import levered_etf
from sepa import prices as P

ET = "America/New_York"
NOW_1630 = pd.Timestamp("2026-12-18 16:30", tz=ET)
NOW_SAT = pd.Timestamp("2026-12-19 10:00", tz=ET)
OLD_CACHED = 1_700_000_000


# --- fake price_cache ---------------------------------------------------------------------------------------------------

class _Res:
    def __init__(self, matched):
        self.matched_count = matched


class _Coll:
    """price_cache stand-in: find_one / find with `$slice` + `$in`, update_one with positional `bars.$`, `$push`, `$set`."""

    def __init__(self, docs, matched_override=None):
        self.docs = {d["symbol"]: copy.deepcopy(d) for d in docs}
        self.writes = []
        self.matched_override = matched_override

    @staticmethod
    def _project(doc, proj):
        out = copy.deepcopy(doc)
        sl = ((proj or {}).get("bars") or {}).get("$slice") if isinstance((proj or {}).get("bars"), dict) else None
        if sl is not None:
            out["bars"] = out["bars"][sl:]
        return out

    def find_one(self, q, proj=None):
        d = self.docs.get(q.get("symbol"))
        return self._project(d, proj) if d else None

    def find(self, q, proj=None):
        want = set(q["symbol"]["$in"])
        return [self._project(d, proj) for s, d in self.docs.items() if s in want]

    def update_one(self, flt, upd):
        self.writes.append((flt, upd))
        d = self.docs.get(flt["symbol"])
        if d is None:
            return _Res(0)
        idx = None
        if "bars.date" in flt:
            idx = next((i for i, b in enumerate(d["bars"]) if b["date"] == flt["bars.date"]), None)
            if idx is None:
                return _Res(0)
        if self.matched_override is not None:
            return _Res(self.matched_override)
        for k, v in (upd.get("$set") or {}).items():
            if k == "bars.$":
                d["bars"][idx] = copy.deepcopy(v)
            else:
                d[k] = v
        for k, v in (upd.get("$push") or {}).items():
            d[k].append(copy.deepcopy(v))
        return _Res(1)

    def bars(self, sym):
        return self.docs[sym]["bars"]

    def day(self, sym, iso):
        return next(b for b in self.bars(sym) if b["date"].date().isoformat() == iso)


def _bar(iso, hour=0, o=10.0, h=11.0, l=9.0, c=10.5, v=1_000_000.0):
    return {"date": datetime.fromisoformat(iso) + pd.Timedelta(hours=hour).to_pytimedelta(),
            "open": o, "high": h, "low": l, "close": c, "volume": v}


def _doc(sym, bars, cached_at=OLD_CACHED):
    return {"symbol": sym, "cached_at": cached_at, "bars": bars}


WEEK = ["2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17"]


_FIELDS = {"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"}


def _week(hour=0, **last):
    """Five stored bars 12-11..12-17; `last` overrides the 12-17 bar (o/h/l/c/v shorthand or full field names)."""
    out = [_bar(d, hour, c=17.0 + i * 0.1) for i, d in enumerate(WEEK)]
    out[-1].update({_FIELDS.get(k, k): v for k, v in last.items()})
    return out


def _snap(sym, iso, o=10.0, h=11.0, l=9.0, c=10.5, v=1_000_000):
    return {sym: {"open": o, "high": h, "low": l, "close": c, "volume": v, "date": pd.Timestamp(iso)}}


@pytest.fixture
def settle_noop(monkeypatch):
    calls = []

    def _noop(syms):
        calls.append(list(syms))
        return {"ok": True, "day": None, "settled": 0}

    monkeypatch.setattr(P, "settle_closed_bars", _noop)
    return calls


def _wire(monkeypatch, coll, snaps):
    monkeypatch.setattr(P, "_get_mongo", lambda: coll)
    monkeypatch.setattr(P, "bulk_snapshot", lambda syms: snaps)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def _refuse(*a, **k):
        raise AssertionError("no HTTP in this file")
    monkeypatch.setattr(P, "_http", _refuse)
    monkeypatch.setattr(P, "stocks_key", lambda: "")


# =====================================================================================================================
# D2 — overwrite today's bar by its DAY, stamp preserved
# =====================================================================================================================

KOD_STORED = dict(o=132.14, h=133.2723, l=123.11, c=123.425, v=838817.956904)


@pytest.mark.parametrize("hour", [2, 5, 4, 0])
def test_HEADLINE_kod_replay_overwrites_a_full_fetch_bar_by_day(monkeypatch, settle_noop, hour):
    bars = [_bar(d, hour, c=120.0) for d in WEEK[1:]] + [_bar("2026-12-18", hour, **KOD_STORED)]
    coll = _Coll([_doc("KOD", bars)])
    _wire(monkeypatch, coll, _snap("KOD", "2026-12-18", o=132.14, h=133.2723, l=121.01, c=121.08, v=2101521))
    t0 = int(time.time())
    stats = P.patch_latest_closes(["KOD"])
    got = coll.day("KOD", "2026-12-18")
    assert (got["low"], got["close"], got["volume"]) == (121.01, 121.08, 2101521.0)
    assert got["date"].hour == hour, "the stored stamp is preserved"
    assert coll.docs["KOD"]["cached_at"] >= t0
    assert len(coll.bars("KOD")) == 5
    assert stats["already_current"] == 1 and stats["patched"] == 0


def test_NEG_no_bar_for_today_appends_one_at_midnight(monkeypatch, settle_noop):
    coll = _Coll([_doc("AAA", _week(hour=5))])
    _wire(monkeypatch, coll, _snap("AAA", "2026-12-18", c=30.0))
    stats = P.patch_latest_closes(["AAA"])
    assert stats["patched"] == 1 and len(coll.bars("AAA")) == 6
    assert coll.bars("AAA")[-1]["date"] == datetime(2026, 12, 18, 0, 0)


def test_NEG_scale_glitch_still_wins(monkeypatch, settle_noop):
    bars = _week(hour=5) + [_bar("2026-12-18", 2, c=17.5)]
    coll = _Coll([_doc("AAA", bars, cached_at=int(time.time()))])
    _wire(monkeypatch, coll, _snap("AAA", "2026-12-18", c=175.0))
    before = copy.deepcopy(coll.bars("AAA"))
    stats = P.patch_latest_closes(["AAA"])
    assert coll.docs["AAA"]["cached_at"] == 0 and stats["scale_glitch_healed"] == 1
    assert coll.bars("AAA") == before


@pytest.mark.parametrize("snap", [
    _snap("AAA", "2026-12-19"),                                 # Saturday
    _snap("AAA", "2099-01-05"),                                 # future
    {"AAA": dict(_snap("AAA", "2026-12-18")["AAA"], volume=0)},  # zero field
])
def test_NEG_weekend_future_zero_snapshots_still_skipped(monkeypatch, settle_noop, snap):
    coll = _Coll([_doc("AAA", _week())])
    _wire(monkeypatch, coll, snap)
    stats = P.patch_latest_closes(["AAA"])
    assert coll.writes == [] and stats["patched"] == 0 and stats["already_current"] == 0


@pytest.mark.parametrize("hour", [0, 2, 4, 5])
def test_NEG_yesterdays_bar_never_touched_by_the_overwrite(monkeypatch, settle_noop, hour):
    coll = _Coll([_doc("AAA", _week(hour=hour))])
    before = copy.deepcopy(coll.day("AAA", "2026-12-17"))
    _wire(monkeypatch, coll, _snap("AAA", "2026-12-18", c=30.0, v=5_000_000))
    P.patch_latest_closes(["AAA"])
    assert coll.day("AAA", "2026-12-17") == before


# =====================================================================================================================
# D2b — the append guard uses the read guard's echo test
# =====================================================================================================================

def test_HEADLINE_settled_decimal_volume_echo_is_refused(monkeypatch, settle_noop):
    coll = _Coll([_doc("AVPT", _week(c=17.55, v=2605319.252575))])
    _wire(monkeypatch, coll, _snap("AVPT", "2026-12-18", c=17.55, v=2605319.0))
    stats = P.patch_latest_closes(["AVPT"])
    assert stats["phantom_skipped"] == 1 and stats["patched"] == 0
    assert len(coll.bars("AVPT")) == 5 and coll.docs["AVPT"]["cached_at"] == OLD_CACHED


FINAL_AVPT = {"AVPT": {"open": 17.52, "high": 18.13, "low": 17.43, "close": 17.55, "volume": 2605319.252575}}


def _wrap_settle(monkeypatch, coll, final, day="2026-12-17", now=NOW_1630):
    real = P.settle_closed_bars
    monkeypatch.setattr(P, "settle_closed_bars",
                        lambda syms: real(syms, day=day, now=now, final=final, coll=coll))


def test_one_call_real_order_settle_then_refuse_the_echo(monkeypatch):
    coll = _Coll([_doc("AVPT", _week(o=17.52, h=18.13, l=17.43, c=17.55, v=1341730.0))])
    _wrap_settle(monkeypatch, coll, FINAL_AVPT)
    _wire(monkeypatch, coll, _snap("AVPT", "2026-12-18", o=17.52, h=18.13, l=17.43, c=17.55, v=2605319))
    stats = P.patch_latest_closes(["AVPT"])
    assert coll.day("AVPT", "2026-12-17")["volume"] == 2605319.252575
    assert stats["settled"] == 1 and stats["settle_ok"] is True and stats["settle_day"] == "2026-12-17"
    assert stats["phantom_skipped"] == 1 and stats["patched"] == 0
    assert len(coll.bars("AVPT")) == 5


def test_old_exact_integer_echo_still_refused(monkeypatch, settle_noop):
    coll = _Coll([_doc("AAA", _week(c=20.0, v=1_234_567.0))])
    _wire(monkeypatch, coll, _snap("AAA", "2026-12-18", c=20.0, v=1_234_567))
    assert P.patch_latest_closes(["AAA"])["phantom_skipped"] == 1


@pytest.mark.parametrize("c, v", [(20.5, 1_000_000), (20.0, 1_010_000)])
def test_NEG_a_real_session_is_appended(monkeypatch, settle_noop, c, v):
    coll = _Coll([_doc("AAA", _week(c=20.0, v=1_000_000.0))])
    _wire(monkeypatch, coll, _snap("AAA", "2026-12-18", c=c, v=v))
    stats = P.patch_latest_closes(["AAA"])
    assert stats["patched"] == 1 and stats["phantom_skipped"] == 0 and len(coll.bars("AAA")) == 6


ECHO_CASES = [
    ({"close": 17.55, "volume": 2605319.252575}, {"close": 17.55, "volume": 2605319.0}),
    ({"close": 20.0, "volume": 1_000_000.0}, {"close": 20.0, "volume": 1_000_000}),
    ({"close": 20.0, "volume": 1_000_000.0}, {"close": 20.0, "volume": 1_004_000}),
    ({"close": 20.0, "volume": 1_000_000.0}, {"close": 20.0, "volume": 1_010_000}),
    ({"close": 20.0, "volume": 1_000_000.0}, {"close": 20.01, "volume": 1_000_000}),
    ({"close": None, "volume": 1.0}, {"close": 20.0, "volume": 1.0}),
    ({"close": 20.0, "volume": None}, {"close": 20.0, "volume": 1.0}),
    ({}, {"close": 20.0, "volume": 1.0}),
]


@pytest.mark.parametrize("prev, bar", ECHO_CASES)
def test_one_engine_is_phantom_echo_equals_drop_phantom_tail(prev, bar):
    frame = pd.DataFrame([{"close": prev.get("close"), "volume": prev.get("volume")},
                          {"close": bar.get("close"), "volume": bar.get("volume")}])
    assert P._is_phantom_echo(prev, bar) == (len(P._drop_phantom_tail(frame)) < 2)


def test_NEG_none_fields_are_not_an_echo():
    assert P._is_phantom_echo({"close": None, "volume": 5.0}, {"close": 5.0, "volume": 5.0}) is False
    assert P._is_phantom_echo({"close": 5.0, "volume": 5.0}, {"close": 5.0, "volume": None}) is False


def test_source_guard_one_echo_test():
    patch_src = inspect.getsource(P.patch_latest_closes)
    assert "_is_phantom_echo(" in patch_src
    assert 'float(bar["volume"]) == float(prev_stored' not in patch_src
    echo_src = inspect.getsource(P._is_phantom_echo)
    assert "_drop_phantom_tail(" in echo_src and "5e-3" not in echo_src
    assert patch_src.index("stored_today = next(") < patch_src.index("_is_phantom_echo("), \
        "the echo test is NOT hoisted above the overwrite branch"


# =====================================================================================================================
# D3 — grouped_daily
# =====================================================================================================================

class _Resp:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


class _Http:
    def __init__(self, resp=None, exc=None):
        self.calls, self.resp, self.exc = [], resp, exc

    def get(self, url, **kw):
        self.calls.append((url, kw))
        if self.exc is not None:
            raise self.exc
        return self.resp


ROWS = [{"T": "AVPT", "o": 17.52, "h": 18.13, "l": 17.43, "c": 17.55, "v": 2605319.252575},
        {"T": "BRK.B", "o": 500, "h": 505, "l": 495, "c": 501, "v": 3_000_000},
        {"T": "ZERO", "o": 0, "h": 1, "l": 1, "c": 1, "v": 10},
        {"T": "NEGV", "o": 1, "h": 1, "l": 1, "c": 1, "v": -5},
        {"T": "NOC", "o": 1, "h": 1, "l": 1, "v": 10}]


@pytest.mark.parametrize("day", [date(2026, 12, 18), "2026-12-18"])
def test_grouped_daily_row_map(day):
    http = _Http(_Resp(200, {"results": ROWS}))
    got, ok = P.grouped_daily(day, http=http, key="K")
    assert ok is True
    assert got["AVPT"] == {"open": 17.52, "high": 18.13, "low": 17.43, "close": 17.55, "volume": 2605319.252575}
    assert got["BRK.B"]["close"] == 501.0 and isinstance(got["BRK.B"]["volume"], float)
    assert set(got) == {"AVPT", "BRK.B"}, "NEG non-positive / missing o, c, v rows dropped"
    url, kw = http.calls[0]
    assert url == levered_etf.GROUPED_URL_FMT.format(day="2026-12-18")
    assert kw["params"]["adjusted"] == "true" and kw["params"]["apiKey"] == "K" and kw["timeout"] == 30
    assert len(http.calls) == 1


def test_grouped_url_is_the_levered_etf_one():
    assert P._GROUPED_URL_FMT == levered_etf.GROUPED_URL_FMT


@pytest.mark.parametrize("resp", [_Resp(500, {"results": ROWS}), _Resp(200, None), _Resp(200, {"results": []}),
                                  _Resp(200, {"results": [{"T": "Z", "o": 0, "c": 0, "v": 0}]})])
def test_NEG_grouped_daily_bad_answers(resp):
    assert P.grouped_daily("2026-12-18", http=_Http(resp), key="K") == ({}, False)


def test_NEG_grouped_daily_no_key_zero_http():
    http = _Http(_Resp(200, {"results": ROWS}))
    assert P.grouped_daily("2026-12-18", http=http, key="") == ({}, False)
    assert P.grouped_daily("2026-12-18", http=http) == ({}, False), "default key (stubbed empty)"
    assert http.calls == []


def test_NEG_grouped_daily_exception_scrubs_the_key(caplog):
    http = _Http(exc=RuntimeError("Max retries for url /v2/aggs/grouped?adjusted=true&apiKey=SECRET123abc"))
    with caplog.at_level(logging.WARNING, logger="sepa.prices"):
        assert P.grouped_daily("2026-12-18", http=http, key="SECRET123abc") == ({}, False)
    assert "SECRET123abc" not in caplog.text and "<redacted>" in caplog.text


# =====================================================================================================================
# D3 — settle_closed_bars
# =====================================================================================================================

def _avpt_coll(**last):
    base = dict(o=17.52, h=18.13, l=17.43, c=17.55, v=1341730.0)
    base.update(last)
    return _Coll([_doc("AVPT", _week(**base))])


def _settle(coll, final=FINAL_AVPT, syms=("AVPT",), day="2026-12-17", now=NOW_1630):
    return P.settle_closed_bars(list(syms), day=day, now=now, final=final, coll=coll)


def test_HEADLINE_avpt_replay_settles_the_closed_day():
    coll = _avpt_coll()
    before_stamp = coll.day("AVPT", "2026-12-17")["date"]
    out = _settle(coll)
    got = coll.day("AVPT", "2026-12-17")
    assert got["volume"] == 2605319.252575 and got["date"] == before_stamp
    assert coll.docs["AVPT"]["cached_at"] == OLD_CACHED, "settling an old bar does not extend the TTL"
    assert out["ok"] is True and out["settled"] == 1 and out["checked"] == 1 and out["day"] == "2026-12-17"


def test_idempotent_second_run_writes_nothing():
    coll = _avpt_coll()
    _settle(coll)
    n = len(coll.writes)
    out = _settle(coll)
    assert out["unchanged"] == 1 and out["settled"] == 0 and len(coll.writes) == n


def test_NEG_within_one_share_is_unchanged():
    coll = _avpt_coll(v=4667371.0)
    final = {"AVPT": dict(FINAL_AVPT["AVPT"], volume=4667371.103413)}
    out = _settle(coll, final=final)
    assert out["unchanged"] == 1 and coll.writes == []


def test_final_wins_both_ways_and_ohlc_too():
    coll = _Coll([_doc("KOD", _week(o=132.14, h=133.2723, l=123.11, c=123.425, v=9_999_999.0))])
    final = {"KOD": {"open": 131.0, "high": 133.2723, "low": 121.01, "close": 121.08, "volume": 2101521.5}}
    out = _settle(coll, final=final, syms=["KOD"])
    got = coll.day("KOD", "2026-12-17")
    assert out["settled"] == 1
    assert (got["open"], got["low"], got["close"], got["volume"]) == (131.0, 121.01, 121.08, 2101521.5), \
        "stored HIGHER than final is replaced too"


def test_NEG_missing_from_final_is_no_final():
    coll = _avpt_coll()
    out = _settle(coll, final={"OTHER": FINAL_AVPT["AVPT"]})
    assert out["no_final"] == 1 and coll.writes == []


def test_NEG_doc_without_the_day_is_no_bar():
    coll = _Coll([_doc("AVPT", [_bar(d) for d in WEEK[:-1]])])
    out = _settle(coll)
    assert out["no_bar"] == 1 and coll.writes == []


def test_NEG_final_not_ok_writes_nothing(monkeypatch):
    calls = []
    monkeypatch.setattr(P, "grouped_daily", lambda day, **k: calls.append(day) or ({}, False))
    coll = _avpt_coll()
    out = P.settle_closed_bars(["AVPT"], day="2026-12-17", now=NOW_1630, coll=coll)
    assert out["ok"] is False and out["reason"] == "no final bars" and coll.writes == []
    assert calls == ["2026-12-17"]


def test_NEG_scale_glitch_expires_instead_of_overwriting():
    coll = _avpt_coll()
    before = copy.deepcopy(coll.day("AVPT", "2026-12-17"))
    final = {"AVPT": dict(FINAL_AVPT["AVPT"], close=175.5)}
    out = _settle(coll, final=final)
    assert out["scale_glitch"] == 1 and out["settled"] == 0
    assert coll.docs["AVPT"]["cached_at"] == 0 and coll.day("AVPT", "2026-12-17") == before


@pytest.mark.parametrize("day", ["2026-12-18", "2026-12-21", date(2026, 12, 18)])
def test_NEG_today_or_later_is_not_closed(monkeypatch, day):
    monkeypatch.setattr(P, "grouped_daily", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no HTTP")))
    bars = _week() + [_bar("2026-12-18", 2, c=30.0)]
    coll = _Coll([_doc("AAA", bars)])
    before = copy.deepcopy(coll.bars("AAA"))
    out = P.settle_closed_bars(["AAA"], day=day, now=NOW_1630, coll=coll)
    assert out["ok"] is False and out["reason"] == "not closed"
    assert coll.writes == [] and coll.bars("AAA") == before


@pytest.mark.parametrize("now, want", [
    (pd.Timestamp("2026-12-21 16:30", tz=ET), "2026-12-18"),    # Monday -> Friday
    (pd.Timestamp("2026-11-27 09:00", tz=ET), "2026-11-25"),    # day after Thanksgiving -> the session before it
    (pd.Timestamp("2026-12-28 09:00", tz=ET), "2026-12-24"),    # Monday after Christmas
])
def test_default_day_is_the_last_closed_market_day(now, want):
    out = P.settle_closed_bars([], now=now, coll=_Coll([]))
    assert out["day"] == want and out["ok"] is True


def test_NEG_empty_syms_no_http(monkeypatch):
    monkeypatch.setattr(P, "grouped_daily", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no HTTP")))
    out = P.settle_closed_bars([], day="2026-12-17", now=NOW_1630, coll=_Coll([]))
    assert out["ok"] is True and out["settled"] == 0 and out["checked"] == 0


def test_NEG_no_mongo_stops_before_http(monkeypatch):
    monkeypatch.setattr(P, "_get_mongo", lambda: None)
    monkeypatch.setattr(P, "grouped_daily", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no HTTP")))
    out = P.settle_closed_bars(["AVPT"], day="2026-12-17", now=NOW_1630)
    assert out["ok"] is False and out["reason"] == "no mongo"


@pytest.mark.parametrize("day", ["2026-12-14", date(2026, 12, 14)])
def test_catch_up_settles_a_day_inside_the_stored_tail(day):
    bars = [_bar(d, c=17.55, v=1341730.0) for d in WEEK[1:]] + [_bar("2026-12-18", c=17.6)]
    coll = _Coll([_doc("AVPT", bars)])
    out = P.settle_closed_bars(["AVPT"], day=day, now=NOW_SAT, final=FINAL_AVPT, coll=coll)
    assert out["settled"] == 1 and coll.day("AVPT", "2026-12-14")["volume"] == 2605319.252575
    assert coll.day("AVPT", "2026-12-18")["close"] == 17.6, "no other day touched"


def test_NEG_catch_up_older_than_the_stored_tail_is_no_bar():
    bars = [_bar(d, c=17.55, v=1341730.0) for d in WEEK] + [_bar("2026-12-18", c=17.6)]
    coll = _Coll([_doc("AVPT", bars)])
    assert len(bars) > P._PATCH_TAIL_BARS
    out = P.settle_closed_bars(["AVPT"], day="2026-12-11", now=NOW_SAT, final=FINAL_AVPT, coll=coll)
    assert out["no_bar"] == 1 and coll.writes == []


def _warnings(caplog):
    return [r for r in caplog.records if r.levelno == logging.WARNING and r.name == "sepa.prices"]


@pytest.mark.parametrize("reason", ["no final bars", "not closed", "no mongo"])
def test_not_ok_logs_exactly_one_warning_with_the_reason(monkeypatch, caplog, reason):
    monkeypatch.setattr(P, "grouped_daily", lambda *a, **k: ({}, False))
    kw = dict(day="2026-12-17", now=NOW_1630, coll=_avpt_coll())
    if reason == "not closed":
        kw["day"] = "2026-12-18"
    if reason == "no mongo":
        monkeypatch.setattr(P, "_get_mongo", lambda: None)
        kw.pop("coll")
    with caplog.at_level(logging.INFO, logger="sepa.prices"):
        out = P.settle_closed_bars(["AVPT"], **kw)
    assert out["ok"] is False and out["reason"] == reason
    w = _warnings(caplog)
    assert len(w) == 1 and reason in w[0].getMessage() and "NOT settled" in w[0].getMessage()


def test_ok_logs_info_no_warning(caplog):
    with caplog.at_level(logging.INFO, logger="sepa.prices"):
        out = _settle(_avpt_coll())
    assert out["ok"] is True and _warnings(caplog) == []
    assert any(r.levelno == logging.INFO and "settle_closed_bars: day=2026-12-17" in r.getMessage()
               for r in caplog.records)


@pytest.mark.parametrize("poison", [{"close": None}, {"volume": "x"}])
def test_blast_radius_one_bad_doc_does_not_stop_the_rest(poison):
    a = _week(**poison)
    coll = _Coll([_doc("AAA", a), _doc("AVPT", _week(o=17.52, h=18.13, l=17.43, c=17.55, v=1341730.0))])
    final = {"AAA": FINAL_AVPT["AVPT"], **FINAL_AVPT}
    out = _settle(coll, final=final, syms=["AAA", "AVPT"])
    assert out["bad"] == 1 and out["settled"] == 1 and out["ok"] is True
    assert coll.day("AVPT", "2026-12-17")["volume"] == 2605319.252575


def test_race_matched_nothing_counts_raced_not_settled():
    coll = _avpt_coll()
    coll.matched_override = 0
    out = _settle(coll)
    assert out["raced"] == 1 and out["settled"] == 0


def test_spelling_class_share_and_rename_read_the_wire_row():
    coll = _Coll([_doc("BRK-B", _week(c=500.0, v=1.0)), _doc("SCVL", _week(c=17.0, v=1.0))])
    final = {"BRK.B": {"open": 1.0, "high": 1.0, "low": 1.0, "close": 501.0, "volume": 3e6},
             "SHOE": {"open": 1.0, "high": 1.0, "low": 1.0, "close": 17.4, "volume": 2e6}}
    out = _settle(coll, final=final, syms=["brk-b", "SCVL"])
    assert out["settled"] == 2
    assert coll.day("BRK-B", "2026-12-17")["close"] == 501.0 and coll.day("SCVL", "2026-12-17")["close"] == 17.4
    assert P._wire_map(["brk-b", "SCVL", "", None]) == {"BRK.B": "BRK-B", "SHOE": "SCVL"}, "same map as bulk_snapshot"


# =====================================================================================================================
# Wiring
# =====================================================================================================================

LEGACY = {"patched", "already_current", "no_cache", "phantom_skipped", "scale_glitch_healed", "total_snapshot"}
NEW = {"settled", "settle_day", "settle_ok"}


@pytest.mark.parametrize("snaps", [{}, _snap("AAA", "2026-12-19"), _snap("AAA", "2026-12-18", c=30.0)])
def test_patch_calls_settle_once_with_its_syms(monkeypatch, snaps):
    calls = []

    def _spy(syms):
        calls.append(list(syms))
        return {"ok": True, "day": "2026-12-17", "settled": 4}

    monkeypatch.setattr(P, "settle_closed_bars", _spy)
    coll = _Coll([_doc("AAA", _week())])
    _wire(monkeypatch, coll, snaps)
    stats = P.patch_latest_closes(["AAA", "BBB"])
    assert calls == [["AAA", "BBB"]]
    assert stats["settled"] == 4 and stats["settle_day"] == "2026-12-17" and stats["settle_ok"] is True
    want = (LEGACY - {"phantom_skipped", "scale_glitch_healed"}) if not snaps else LEGACY
    assert want | NEW <= set(stats)


def test_a_raising_settle_does_not_stop_the_patch(monkeypatch, caplog):
    def _boom(syms):
        raise RuntimeError("grouped down apiKey=SECRET999")

    monkeypatch.setattr(P, "settle_closed_bars", _boom)
    coll = _Coll([_doc("AAA", _week())])
    _wire(monkeypatch, coll, _snap("AAA", "2026-12-18", c=30.0))
    with caplog.at_level(logging.WARNING, logger="sepa.prices"):
        stats = P.patch_latest_closes(["AAA"])
    assert stats["patched"] == 1
    assert stats["settled"] == 0 and stats["settle_ok"] is False and stats["settle_day"] is None
    assert LEGACY | NEW <= set(stats)
    assert "SECRET999" not in caplog.text


def test_source_guard_settle_is_the_first_statement():
    src = inspect.getsource(P.patch_latest_closes)
    assert src.index("settle_closed_bars(syms)") < src.index("bulk_snapshot(syms)")
    assert '"bars.date": stored_date' in src and '"bars.date": bar_date' not in src
    assert "_PATCH_TAIL_BARS" in src


# =====================================================================================================================
# D3 refix (2026-12-19) — mixed-case `T` rows are preferreds, dropped, never upper-cased onto the common stock
# Real 12-18 grouped response: 12,654 rows, 366 mixed case; `TPC` 99.5 (Tutor Perini) + `TpC` 15.17 (AT&T pref C),
# `BCPC` 162.51 + `BCpC` 20.27. Upper-casing let the LAST row win: TPC read 15.17 and never settled.
# =====================================================================================================================

TPC_ROW = {"T": "TPC", "o": 98.0, "h": 100.2, "l": 97.1, "c": 99.5, "v": 600_000}
TPC_PREF = {"T": "TpC", "o": 15.2, "h": 15.25, "l": 15.1, "c": 15.17, "v": 432_068}
BCPC_ROW = {"T": "BCPC", "o": 161.0, "h": 163.0, "l": 160.5, "c": 162.51, "v": 150_000}
BCPC_PREF = {"T": "BCpC", "o": 20.3, "h": 20.4, "l": 20.2, "c": 20.27, "v": 9_000}
TPC_FINAL = {"open": 98.0, "high": 100.2, "low": 97.1, "close": 99.5, "volume": 600_000.0}


def _pair_rows(pref_last):
    return [TPC_ROW, TPC_PREF, BCPC_ROW, BCPC_PREF] if pref_last else [TPC_PREF, TPC_ROW, BCPC_PREF, BCPC_ROW]


@pytest.mark.parametrize("pref_last", [True, False])
def test_NEG_mixed_case_preferred_never_lands_on_the_common(pref_last):
    got, ok = P.grouped_daily("2026-12-18", http=_Http(_Resp(200, {"results": _pair_rows(pref_last)})), key="K")
    assert ok is True
    assert got["TPC"]["close"] == 99.5 and got["TPC"]["volume"] == 600_000.0, "AT&T pref C (15.17) merged onto TPC"
    assert got["BCPC"]["close"] == 162.51
    assert set(got) == {"TPC", "BCPC"}, "mixed-case rows are dropped, not kept under any key"


def test_NEG_lower_case_row_is_dropped_not_upper_cased():
    rows = [{"T": "avpt", "o": 1.0, "h": 1.0, "l": 1.0, "c": 1.0, "v": 10}, ROWS[1]]
    got, ok = P.grouped_daily("2026-12-18", http=_Http(_Resp(200, {"results": rows})), key="K")
    assert ok is True and set(got) == {"BRK.B"}


def test_NEG_only_mixed_case_rows_is_no_rows():
    got = P.grouped_daily("2026-12-18", http=_Http(_Resp(200, {"results": [TPC_PREF, BCPC_PREF]})), key="K")
    assert got == ({}, False)


@pytest.mark.parametrize("pref_last", [True, False])
def test_NEG_tpc_settle_is_unchanged_with_zero_writes(pref_last):
    final, ok = P.grouped_daily("2026-12-18", http=_Http(_Resp(200, {"results": _pair_rows(pref_last)})), key="K")
    assert ok is True
    coll = _Coll([_doc("TPC", _week(**TPC_FINAL))])
    out = _settle(coll, final=final, syms=["TPC"])
    assert out["ok"] is True and out["unchanged"] == 1
    assert out["scale_glitch"] == 0 and out["settled"] == 0
    assert coll.writes == [] and coll.docs["TPC"]["cached_at"] == OLD_CACHED


@pytest.mark.parametrize("pref_last", [True, False])
def test_NEG_tpc_under_the_glitch_band_settles_to_the_common_not_the_preferred(pref_last):
    final, _ = P.grouped_daily("2026-12-18", http=_Http(_Resp(200, {"results": _pair_rows(pref_last)})), key="K")
    coll = _Coll([_doc("TPC", _week(c=60.0))])
    out = _settle(coll, final=final, syms=["TPC"])
    got = coll.day("TPC", "2026-12-17")
    assert out["settled"] == 1
    assert (got["open"], got["close"], got["volume"]) == (98.0, 99.5, 600_000.0), "the preferred's bar was written"
