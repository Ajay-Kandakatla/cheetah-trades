"""🏷 GG tape tags — the whole-day pull, slice sums + read (spec tapetap rev 2 §3.2 / §4 be-tape-read, 2026-12-10).

Ajay 2026-12-10: "Yes please dd these love it" — then "May be add tags"; his pick: "🅿️ now, tape on tap".

Hermetic: an autouse fixture REPLACES `tape.fetch_trades`, `quotes.fetch_quotes` and `requests.get` with refusers that
raise a BaseException (no `except Exception` can swallow a live call); every pull test hands in its own fake reader,
except P7, which runs the REAL `tape.fetch_trades` over a `requests.get` that refuses the connection.
Synthetic frames carry flow, busted, summary, non-flow, auction, TRF and sub-penny prints. NEGATIVES marked.
"""
from __future__ import annotations

import ast
import inspect
import json
import logging
import math
import random
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
import requests

from chart_maps.gg_tags import constants as C
from chart_maps.gg_tags import tape_read as TR
from orderflow import darkpool as DP
from orderflow import qqq_flow as QF
from orderflow import quotes as Q
from orderflow import retail as RT
from orderflow import tape as TP

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 9)            # a Wednesday, market day
SRC = Path(TR.__file__).read_text()
REAL_FETCH = TP.fetch_trades       # captured before any autouse refuser — P7 puts it back on purpose
LOGGER = "chart_maps.gg_tags.tape_read"


class Refused(BaseException):
    """BaseException ON PURPOSE: the module's `except Exception` must never swallow a live call in a test."""


def _refuser(name):
    def f(*a, **k):
        raise Refused(f"{name} is refused in this test file — hand in a fake")
    return f


@pytest.fixture(autouse=True)
def _refuse(monkeypatch):
    monkeypatch.setenv(C.ENV_SWITCH, "on")
    monkeypatch.setattr(TP, "fetch_trades", _refuser("tape.fetch_trades"))
    monkeypatch.setattr(Q, "fetch_quotes", _refuser("quotes.fetch_quotes"))
    monkeypatch.setattr(requests, "get", _refuser("requests.get"))


# ── synthetic tapes ──────────────────────────────────────────────────────────
def et(h, m, s=0.0, d=DAY):
    return pd.Timestamp(datetime(d.year, d.month, d.day, h, m, tzinfo=ET)) + pd.Timedelta(seconds=s)


def tframe(rows, exchange=True):
    """rows: [(ts_et, price, size[, kind[, exchange]])] → the fetch_trades shape."""
    idx = pd.DatetimeIndex([pd.Timestamp(r[0]).tz_convert("UTC") for r in rows], name="ts_utc")
    data = {"price": [float(r[1]) for r in rows], "size": [r[2] for r in rows],
            "kind": [r[3] if len(r) > 3 else "regular" for r in rows]}
    if exchange:
        data["exchange"] = [r[4] if len(r) > 4 else 11 for r in rows]
    df = pd.DataFrame(data, index=idx)
    return df.sort_index(kind="stable")


KINDS_RARE = ("busted", "summary", "non_flow", "auction_open", "auction_close")


def day_frame(seed=7, base=20.0, burst_hour=True):
    """04:00-20:00: a random walk every ~40 s (lit + TRF, a few sub-penny TRF prints, a few blocks, a few
    non-regular kinds) and, when `burst_hour`, 10:00-11:00 one-sided dense prints that fire a burst in EVERY
    10-second window (360 > TP.BURSTS_MAX)."""
    rng = random.Random(seed)
    rows, t, px = [], et(4, 0, 3), base
    stop = et(19, 59, 50)
    while t < stop:
        px = round(max(1.5, px + rng.choice([-0.02, -0.01, 0.0, 0.01, 0.02])), 2)
        ex = rng.choice([4, 4, 11, 12])
        p = px + 0.0037 if (ex == 4 and rng.random() < 0.3) else px
        size = rng.choice([100, 200, 300, 500, 12_000])
        kind = rng.choice(KINDS_RARE) if rng.random() < 0.04 else "regular"
        rows.append((t, p, size, kind, ex))
        t = t + pd.Timedelta(seconds=30 + rng.randint(0, 20))
    if burst_hour:
        for w in range(360):
            w0 = et(10, 0) + pd.Timedelta(seconds=10 * w)
            for i in range(20):
                rows.append((w0 + pd.Timedelta(seconds=0.4 * i + 0.05), 30.0 + 0.01 * i, 1_000, "regular", 11))
    rows = [r for r in rows if not (burst_hour and et(10, 0) <= r[0] < et(11, 0) and r[1] < 30.0)]
    return tframe(rows)


def cut(frame, start_m, end_m):
    lo, hi = et(start_m // 60, start_m % 60), et(end_m // 60, end_m % 60)
    return frame[(frame.index >= lo) & (frame.index < hi)]


def run_hops(frame, step_min, open_m=4 * 60, close_m=20 * 60):
    """The runner's merge, emulated: hops of `step_min` from 04:00, carried; b merged, bursts kept [-BURSTS_MAX:]."""
    b, carry, bursts = {}, None, []
    m = open_m
    while m < close_m:
        e = min(close_m, m + step_min)
        rows, carry, bl = TR.sum_hop(cut(frame, m, e), carry, DAY)
        assert not (set(rows) & set(b)), "a bucket was written by two hops"
        b.update(rows)
        bursts = (bursts + bl)[-TP.BURSTS_MAX:]
        m = e
    return {"b": b, "cursor": QF._hm_s(close_m), "carry": carry, "bursts": bursts}


# ── constants / name pins ────────────────────────────────────────────────────
def test_keep_is_sum_fields_minus_the_q_counters():
    assert set(TR.KEEP) == set(QF.SUM_FIELDS) - {"qn", "qq", "qm", "qu"}
    assert not any(f.startswith("q") for f in TR.KEEP)
    assert TR.EXTRA == ("ds", "ts", "rs", "rn", "ub", "us")
    assert TR.FAULTS == ("rate_limited", "truncated", "error", "bad")
    assert TR.STATES == ("ok", "behind", "no_prints", "thin", "bad")


def test_every_engine_name_called_exists():
    """A rename upstream breaks HERE, loudly."""
    for mod, names in (
        (QF, ("_min", "_hm", "_hm_s", "_as_date", "target_hm", "minute_edges", "bucket_edges", "HOP_MAX_MIN",
              "side_and_sum", "_bucket_keys", "_clean", "tick_sides_carry", "_sym_row", "_control", "_bad", "_r2",
              "NAME_STATES", "SUM_FIELDS", "pull_hop")),
        (TP, ("fetch_trades", "last_fetch_failed", "last_fetch_fault", "split_by_kind", "find_bursts",
              "BURST_MIN_TRADES", "BURSTS_MAX", "LATE_WINDOW_MIN", "analyze_tape")),
        (DP, ("split_venues",)),
        (RT, ("identify",)),
        (C, ("MAX_429", "MIN_PRINTS", "RETAIL_MIN_PRICE", "RULE")),
    ):
        for n in names:
            assert hasattr(mod, n), f"{mod.__name__}.{n} is gone"
    assert QF.NAME_STATES == ("ok", "behind", "missing", "no_prints", "bad")


def test_module_never_imports_signals_nor_any_fetch_of_quotes():
    """NEGATIVE [C3]: no check 3 — orderflow.signals is never imported (any form)."""
    tree = ast.parse(SRC)
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
            mods.update(f"{node.module}.{a.name}" for a in node.names)
    assert not any("signals" in m for m in mods), mods
    assert "import_module" not in SRC and "__import__" not in SRC
    assert "fetch_quotes" not in SRC
    assert '"check3"' not in SRC and "'check3'" not in SRC


def test_target_m_is_the_qqq_flow_target():
    assert TR.target_m(datetime(2026, 12, 9, 10, 7, 10, tzinfo=ET)) == 10 * 60 + 5
    assert TR.target_m(datetime(2026, 12, 9, 10, 5, 29, tzinfo=ET)) == 10 * 60    # settle not passed yet
    assert TR.target_m(datetime(2026, 12, 9, 10, 5, 30, tzinfo=ET)) == 10 * 60 + 5
    assert TR.target_m(datetime(2026, 12, 9, 3, 0, tzinfo=ET)) == 4 * 60
    assert TR.target_m(datetime(2026, 12, 9, 21, 0, tzinfo=ET)) == 20 * 60


# ── hop parity [C5, C7] ──────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def frame():
    return day_frame()


@pytest.fixture(scope="module")
def cuts(frame):
    return {"whole": run_hops(frame, 16 * 60), "30": run_hops(frame, 30), "5": run_hops(frame, 5)}


def test_hop_parity_every_bucket_field_identical(cuts):
    whole = cuts["whole"]
    assert len(whole["b"]) > 150
    for name in ("30", "5"):
        other = cuts[name]
        assert set(other["b"]) == set(whole["b"]), name
        for k, row in whole["b"].items():
            assert other["b"][k] == row, (name, k)
        assert other["carry"] == whole["carry"], name
        assert other["bursts"] == whole["bursts"], name
    for row in whole["b"].values():
        for f in TR.KEEP + TR.EXTRA:
            assert f in row
        for v in row.values():
            assert isinstance(v, (int, float)) and math.isfinite(v)


def test_hop_parity_whole_read_identical(cuts):
    reads = {n: TR.read_of("ZZZ", d, 20 * 60) for n, d in cuts.items()}
    assert reads["whole"]["state"] == "ok"
    assert reads["30"] == reads["whole"]
    assert reads["5"] == reads["whole"]
    json.dumps(reads["whole"], allow_nan=False)


def test_bursts_capped_per_bucket_identical_on_every_cut(cuts):
    """The critic's 10-vs-120 shape: one hour of one-sided prints fires a burst in every 10-s window. Per-bucket
    calls → 10 per bucket on EVERY cut (12 buckets → 120), never 10 for a 60-min hop."""
    totals = {}
    for name, d in cuts.items():
        totals[name] = sum(r["ub"] + r["us"] for r in d["b"].values())
        for k, r in d["b"].items():
            assert r["ub"] + r["us"] <= TP.BURSTS_MAX, (name, k)
    assert totals["whole"] == totals["30"] == totals["5"]
    hour = [k for k in cuts["whole"]["b"] if "1000" <= k < "1100"]
    assert len(hour) == 12
    assert sum(cuts["whole"]["b"][k]["ub"] for k in hour) == 12 * TP.BURSTS_MAX
    assert totals["whole"] > TP.BURSTS_MAX
    assert len(cuts["whole"]["bursts"]) == TP.BURSTS_MAX


def test_burst_cap_differs_from_one_call_per_hop(frame):
    """NEGATIVE: the shape the per-bucket rule replaces — find_bursts once over the 60-min hop caps at BURSTS_MAX."""
    hop = TP.split_by_kind(cut(frame, 600, 660))["flow"]
    hop["side"] = TP.tick_rule_sides(hop["price"].tolist())
    assert len(TP.find_bursts(hop)) == TP.BURSTS_MAX
    rows, _, _ = TR.sum_hop(cut(frame, 600, 660), None, DAY)
    assert sum(r["ub"] + r["us"] for r in rows.values()) == 12 * TP.BURSTS_MAX


# ── Tape-tab parity ──────────────────────────────────────────────────────────
def test_tape_tab_parity_delta_dark_retail(frame):
    f = day_frame(seed=11, burst_hour=False)
    rows, _, _ = TR.sum_hop(f, None, DAY)
    read = TR.read_of("ZZZ", {"b": rows, "cursor": "20:00", "bursts": []}, 20 * 60)
    tab = TP.analyze_tape(f)
    assert read["state"] == "ok"
    assert read["delta_sh"] == tab["delta"]["delta"]
    assert read["dark_pct"] == tab["venues"]["dark_pct"]
    assert read["retail_pct"] == tab["retail"]["retail_pct_of_volume"]
    assert read["retail_prints"] == tab["retail"]["retail_trades"]
    assert read["n"] == tab["delta"]["n_trades"]
    assert read["dark_pct"] is not None and read["retail_pct"] is not None and read["retail_pct"] > 0


def test_tape_tab_parity_bursts_inside_one_bucket():
    rows_in = []
    for w in range(8):                                            # 8 burst windows, ≤ BURSTS_MAX
        w0 = et(10, 1) + pd.Timedelta(seconds=20 * w)
        for i in range(16):
            rows_in.append((w0 + pd.Timedelta(seconds=0.5 * i), 40.0 - 0.01 * i if w % 2 else 40.0 + 0.01 * i,
                            1_000, "regular", 11))
    for i in range(40):
        rows_in.append((et(10, 4) + pd.Timedelta(seconds=i), 41.0 + 0.01 * (i % 3), 100, "regular", 4))
    f = tframe(rows_in)
    rows, _, bursts = TR.sum_hop(f, None, DAY)
    assert list(rows) == ["1000"]
    tab = TP.analyze_tape(f)
    assert 0 < len(tab["bursts"]) <= TP.BURSTS_MAX
    assert rows["1000"]["ub"] + rows["1000"]["us"] == len(tab["bursts"])
    assert rows["1000"]["us"] >= 1 and rows["1000"]["ub"] >= 1
    assert bursts == tab["bursts"]


# ── the late window: the 🚦 bucket twin, never the Tape tab's [C3] ──────────
def test_late_window_is_the_bucket_twin_not_the_tape_tab():
    """NEGATIVE: last print 10:17:40, as_of 10:20 → late = buckets ≥ 09:50 (bucket twin); the Tape tab's window is
    ≥ 09:47:40 (30 min before the LAST print) and holds the 09:47:45-09:49:55 sell run → the two DIFFER."""
    rows_in = []
    px = 50.0
    for i in range(60):                                           # 09:00-09:29 two-way noise
        px += 0.01 if i % 2 else -0.01
        rows_in.append((et(9, 0) + pd.Timedelta(seconds=30 * i), round(px, 2), 100))
    for i in range(20):                                           # 09:47:45 → 09:49:50 a sell run (downticks)
        rows_in.append((et(9, 47, 45) + pd.Timedelta(seconds=6.5 * i), 50.0 - 0.01 * (i + 1), 5_000))
    for i in range(54):                                           # 09:50 → 10:17:40 a buy run (upticks)
        rows_in.append((et(9, 50) + pd.Timedelta(seconds=30 * i + 1), 49.0 + 0.01 * (i + 1), 100))
    rows_in.append((et(10, 17, 40), 49.9, 100))
    f = tframe(rows_in)
    assert f.index.max().tz_convert(ET).strftime("%H:%M:%S") == "10:17:40"
    rows, _, _ = TR.sum_hop(f, None, DAY)
    read = TR.read_of("ZZZ", {"b": rows, "cursor": "10:20", "bursts": []}, 10 * 60 + 20)
    assert read["state"] == "ok"
    twin = sum(r["bs"] - r["ss"] for k, r in rows.items() if "0950" <= k < "1020")
    assert read["late_delta_sh"] == twin
    tab = TP.analyze_tape(f)
    assert read["late_delta_sh"] != tab["delta"]["late_delta"]
    assert tab["delta"]["late_delta"] < 0 < read["late_delta_sh"]
    assert read["late_basis"] == "5-minute buckets"
    assert "check3" not in read and "check_3" not in read
    assert not any("check" in str(k).lower() for k in read)


# ── pull_day: ONE whole-day pull of the Tape tab's own fetch (P1-P7) ─────────
class Reader:
    """A fake `tape.fetch_trades`: records every call's kwargs; sets the failed / fault answer of the call."""

    def __init__(self, mode, frame=None):
        self.mode, self.frame, self.calls, self.failed, self.fault = mode, frame, [], False, None

    def __call__(self, symbol, day, **kwargs):
        self.calls.append((symbol, day, dict(kwargs)))
        self.failed, self.fault = False, None
        if self.mode == "raise":
            raise RuntimeError("boom")
        if self.mode == "none_failed":
            self.failed, self.fault = True, "rate_limited"
            return None
        if self.mode == "none_failed_nofault":
            self.failed = True
            return None
        if self.mode == "none_clean":
            return None
        part = self.frame.copy()
        part.attrs["truncated"] = self.mode == "truncated"
        return part


def _hook(monkeypatch, reader):
    monkeypatch.setattr(TP, "last_fetch_failed", lambda: reader.failed)
    monkeypatch.setattr(TP, "last_fetch_fault", lambda: reader.fault)


def _fake(monkeypatch, mode, frame=None):
    r = Reader(mode, frame)
    _hook(monkeypatch, r)
    return r


SMALL = [(et(7, 1), 3.0, 100), (et(7, 2), 3.01, 100)]


@pytest.mark.parametrize("end", (4 * 60 + 5, 10 * 60 + 25, 20 * 60))
def test_P1_pull_day_is_one_reader_call_with_end_hm_only(monkeypatch, end):
    """P1 NEGATIVE: ONE reader call, kwargs exactly {max_429, end_hm} — a `start_hm` or `edges` kwarg fails here
    (the Tape tab's own day windows must apply)."""
    r = _fake(monkeypatch, "clean", tframe(SMALL))
    got = TR.pull_day("ZZZ", DAY, end, fetch=r)
    assert set(got) == {"ok", "why", "trades"}
    assert got["ok"] is True and got["why"] is None and got["trades"].equals(r.frame)
    assert len(r.calls) == 1
    sym, day, kwargs = r.calls[0]
    assert (sym, day) == ("ZZZ", DAY) and type(day) is date
    assert kwargs == {"max_429": C.MAX_429, "end_hm": QF._hm(end)}
    assert "start_hm" not in kwargs and "edges" not in kwargs


def test_P1_day_given_as_iso_string_or_datetime_reaches_the_reader_as_a_date(monkeypatch):
    r = _fake(monkeypatch, "clean", tframe(SMALL))
    TR.pull_day("ZZZ", DAY.isoformat(), 600, fetch=r)
    TR.pull_day("ZZZ", datetime(2026, 12, 9, 15, 0, tzinfo=ET), "10:00", fetch=r)
    assert [c[1] for c in r.calls] == [DAY, DAY]
    assert [c[2]["end_hm"] for c in r.calls] == [(10, 0), (10, 0)]


def test_P2_failed_none_is_never_ok(monkeypatch):
    """P2 NEGATIVE: None + the failed flag → ok False, why "error" (no fault word) or the fault word itself."""
    r = _fake(monkeypatch, "none_failed_nofault")
    assert TR.pull_day("ZZZ", DAY, 600, fetch=r) == {"ok": False, "why": "error", "trades": None}
    r = _fake(monkeypatch, "none_failed")
    assert TR.pull_day("ZZZ", DAY, 600, fetch=r) == {"ok": False, "why": "rate_limited", "trades": None}
    assert TR.read_day("ZZZ", DAY, 600, fetch=r) == {"state": "failed", "why": "rate_limited"}
    r = _fake(monkeypatch, "none_failed_nofault")
    assert TR.read_day("ZZZ", DAY, 600, fetch=r) == {"state": "failed", "why": TR.FAULTS[2]}


def test_P3_clean_none_is_ok_with_no_trades(monkeypatch):
    """P3: None WITHOUT the flag → ok True, trades None. NEGATIVE: the same None WITH the flag is never ok."""
    r = _fake(monkeypatch, "none_clean")
    assert TR.pull_day("ZZZ", DAY, 600, fetch=r) == {"ok": True, "why": None, "trades": None}
    assert TR.read_day("ZZZ", DAY, 600, fetch=r) == {"state": "no_prints"}
    r.mode = "none_failed_nofault"
    assert TR.pull_day("ZZZ", DAY, 600, fetch=r)["ok"] is False


def test_P4_truncated_frame_fails_with_no_second_pull(monkeypatch):
    """P4 NEGATIVE [C4]: a truncated frame → ok False "truncated", ONE reader call (no finer re-pull), never a partial
    read; read_day → EXACTLY {"state": "failed", "why": FAULTS[1]} — on_tap._keeps keys its kept-read rule on it."""
    r = _fake(monkeypatch, "truncated", tframe(SMALL))
    assert TR.pull_day("ZZZ", DAY, 600, fetch=r) == {"ok": False, "why": "truncated", "trades": None}
    assert len(r.calls) == 1
    got = TR.read_day("ZZZ", DAY, 600, fetch=r)
    assert got == {"state": "failed", "why": TR.FAULTS[1]}
    assert TR.FAULTS[1] == "truncated"
    assert len(r.calls) == 2                                           # one per read_day / pull_day, never two each


def test_P5_reader_exception_is_error_with_one_log_line(monkeypatch, caplog):
    """P5 NEGATIVE: an Exception in the reader → ok False "error" + ONE log line naming the type; never raises."""
    r = _fake(monkeypatch, "raise")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        got = TR.pull_day("ZZZ", DAY, 600, fetch=r)
    assert got == {"ok": False, "why": "error", "trades": None}
    lines = [x for x in caplog.records if x.name == LOGGER]
    assert len(lines) == 1 and "RuntimeError" in lines[0].getMessage()
    assert "boom" not in lines[0].getMessage()


def test_P5_bad_day_or_end_never_raises(monkeypatch):
    """NEGATIVE: a day that is not a date / an end that is not a time → failed "error", no reader call, no raise."""
    r = _fake(monkeypatch, "clean", tframe(SMALL))
    assert TR.pull_day("ZZZ", "not-a-date", 600, fetch=r)["why"] == "error"
    assert TR.pull_day("ZZZ", DAY, "xx:yy", fetch=r)["why"] == "error"
    assert TR.read_day("ZZZ", "not-a-date", 600, fetch=r) == {"state": "failed", "why": "error"}
    assert r.calls == []


def test_P5_base_exception_refuser_passes_through():
    """P5 NEGATIVE: the autouse refuser (a BaseException) escapes `except Exception` — no silent live call."""
    with pytest.raises(Refused):
        TR.pull_day("ZZZ", DAY, 600)
    with pytest.raises(Refused):
        TR.read_day("ZZZ", DAY, 600)


def test_P6_default_reader_is_tape_fetch_trades_read_at_call_time(monkeypatch):
    """P6: no `fetch` → TP.fetch_trades looked up when pull_day runs (a later monkeypatch is seen)."""
    r = _fake(monkeypatch, "clean", tframe(SMALL))
    monkeypatch.setattr(TP, "fetch_trades", r)
    got = TR.pull_day("ZZZ", DAY, 600)
    assert got["ok"] and len(r.calls) == 1
    assert r.calls[0][2] == {"max_429": C.MAX_429, "end_hm": (10, 0)}


def test_P7_real_fetch_over_a_refused_connection_is_failed_error_never_no_prints(monkeypatch):
    """P7 NEGATIVE: the REAL tape.fetch_trades over a requests.get that refuses the connection (Errno 111) →
    pull_day ok False "error"; read_day {"state": "failed", "why": "error"} — never no_prints, no buy_share."""
    import massive_keys

    calls = []

    def refused(*a, **k):
        calls.append(a[0] if a else k.get("url"))
        raise requests.ConnectionError(ConnectionRefusedError(111, "Connection refused"))

    monkeypatch.setattr(TP, "fetch_trades", REAL_FETCH)
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: "k")
    monkeypatch.setattr(requests, "get", refused)

    got = TR.pull_day("ZZZ", DAY, 20 * 60)
    assert got == {"ok": False, "why": "error", "trades": None}
    assert calls and all("/v3/trades/ZZZ" in str(u) for u in calls)
    n = len(calls)
    read = TR.read_day("ZZZ", DAY, 20 * 60)
    assert read == {"state": "failed", "why": "error"}
    assert read["state"] != "no_prints" and "buy_share" not in read
    assert len(calls) > n


# ── sum_day: QF.HOP_MAX_MIN slices through sum_hop, identical rows (S1-S4) ────
def test_S1_sum_day_rows_identical_to_one_sum_hop_and_every_cut(frame, cuts):
    rows, bursts = TR.sum_day(frame, DAY, 20 * 60)
    whole_rows, _, whole_bursts = TR.sum_hop(frame, None, DAY)
    assert len(rows) > 150
    assert set(rows) == set(whole_rows) == set(cuts["5"]["b"]) == set(cuts["30"]["b"])
    for k, row in whole_rows.items():
        assert rows[k] == row, k
        assert cuts["5"]["b"][k] == row and cuts["30"]["b"][k] == row, k
    assert len(whole_bursts) > TP.BURSTS_MAX
    assert bursts == whole_bursts[-TP.BURSTS_MAX:] == cuts["whole"]["bursts"]
    assert [(b["date_et"], b["time_et"]) for b in bursts] == sorted((b["date_et"], b["time_et"]) for b in bursts)


def test_S1_empty_and_none_frames():
    assert TR.sum_day(None, DAY, 600) == ({}, [])
    assert TR.sum_day(tframe([]), DAY, 600) == ({}, [])


def test_S2_sum_hop_called_once_per_non_empty_slice_never_wider_than_hop_max(monkeypatch, frame):
    """S2 (spy): one sum_hop call per non-empty slice, no slice wider than QF.HOP_MAX_MIN, the carry chained."""
    real = TR.sum_hop
    seen = []

    def spy(trades, carry, day):
        seen.append((trades, carry))
        out = real(trades, carry, day)
        seen[-1] = (trades, carry, out[1])
        return out

    monkeypatch.setattr(TR, "sum_hop", spy)
    sparse = tframe([(et(4, 10), 3.0, 100), (et(9, 31), 3.1, 100), (et(9, 59, 59), 3.2, 100), (et(15, 0), 3.0, 100)])
    TR.sum_day(sparse, DAY, 20 * 60)
    assert len(seen) == 3                                               # 04:00-04:30, 09:30-10:00, 15:00-15:30
    seen.clear()
    TR.sum_day(frame, DAY, 20 * 60)
    span = (20 * 60 - QF._min(QF.TAPE_OPEN)) // QF.HOP_MAX_MIN
    assert len(seen) == span
    prev = None
    for trades, carry, new_carry in seen:
        idx = trades.index.tz_convert(ET)
        mins = idx.hour * 60 + idx.minute
        lo = (mins.min() - QF._min(QF.TAPE_OPEN)) // QF.HOP_MAX_MIN * QF.HOP_MAX_MIN + QF._min(QF.TAPE_OPEN)
        assert mins.max() < lo + QF.HOP_MAX_MIN
        assert carry == prev
        prev = new_carry


def test_S3_a_print_at_or_after_end_reaches_no_row():
    """S3 NEGATIVE: prints at 10:00:00 and later never reach a row for end 10:00; 09:59:59 does."""
    f = tframe([(et(9, 55) + pd.Timedelta(seconds=i), 5.0 + 0.01 * (i % 3), 100) for i in range(299)]
               + [(et(10, 0), 9.0, 50_000), (et(10, 7), 9.5, 50_000), (et(19, 59), 9.9, 50_000)])
    rows, _ = TR.sum_day(f, DAY, 600)
    assert set(rows) == {"0955"}
    assert rows == TR.sum_hop(cut(f, 4 * 60, 600), None, DAY)[0]
    assert all(r.get("lo", 0) < 9.0 for r in rows.values())
    assert TR.sum_day(f, DAY, 4 * 60) == ({}, [])


def test_S4_non_finite_price_raises_and_read_day_is_failed_bad(monkeypatch):
    """S4 NEGATIVE: a NaN price → sum_day raises ValueError; read_day answers failed "bad", never raises."""
    f = tframe([(et(9, 31) + pd.Timedelta(seconds=i), 5.0, 100) for i in range(5)])
    f.loc[f.index[2], "price"] = float("nan")
    with pytest.raises(ValueError):
        TR.sum_day(f, DAY, 600)
    r = _fake(monkeypatch, "clean", f)
    assert TR.read_day("ZZZ", DAY, 600, fetch=r) == {"state": "failed", "why": TR.FAULTS[3]}


# ── read_day: never raises; failed / ok / thin / no_prints (R1-R4) ───────────
def test_R1_read_day_equals_read_of_over_the_whole_frame_sum(monkeypatch, frame):
    r = _fake(monkeypatch, "clean", frame)
    got = TR.read_day("ZZZ", DAY, 20 * 60, fetch=r)
    rows, _, bursts = TR.sum_hop(frame, None, DAY)
    want = TR.read_of("ZZZ", {"b": rows, "cursor": "20:00", "bursts": bursts[-TP.BURSTS_MAX:]}, 20 * 60)
    assert got == want
    assert got["state"] == "ok" and got["as_of"] == "20:00"
    assert got["bursts"]["last"] == bursts[-1]
    assert len(r.calls) == 1
    json.dumps(got, allow_nan=False)
    assert got["state"] in TR.DAY_STATES


def test_R1_read_day_mid_day_reads_only_prints_before_end(monkeypatch, frame):
    r = _fake(monkeypatch, "clean", frame)
    got = TR.read_day("ZZZ", DAY, 600, fetch=r)
    rows, _, bursts = TR.sum_hop(cut(frame, 4 * 60, 600), None, DAY)
    assert got == TR.read_of("ZZZ", {"b": rows, "cursor": "10:00", "bursts": bursts[-TP.BURSTS_MAX:]}, 600)
    assert got["as_of"] == "10:00"


def test_R2_thin_and_no_prints_pass_through(monkeypatch):
    """R2: thin → {"state": "thin", "n"}; no prints → {"state": "no_prints"} with NO side word."""
    few = tframe([(et(9, 31) + pd.Timedelta(seconds=i), 5.0 + 0.01 * (i % 2), 100) for i in range(C.MIN_PRINTS - 1)])
    r = _fake(monkeypatch, "clean", few)
    assert TR.read_day("ZZZ", DAY, 600, fetch=r) == {"state": "thin", "n": C.MIN_PRINTS - 1}
    auction_only = tframe([(et(9, 30), 5.0, 10_000, "auction_open")])
    for reader in (_fake(monkeypatch, "none_clean"), _fake(monkeypatch, "clean", auction_only)):
        got = TR.read_day("ZZZ", DAY, 600, fetch=reader)
        assert got == {"state": "no_prints"}
        assert "word" not in got and "buy_share" not in got
        assert not any(w in json.dumps(got) for w in ("buyers", "sellers", "0%"))


def test_R3_sum_hop_raising_is_failed_error_with_one_log_line(monkeypatch, caplog, frame):
    """R3 NEGATIVE: sum_hop raising RuntimeError → read_day failed "error" + ONE log line; it does not raise."""
    def boom(*a, **k):
        raise RuntimeError("x")

    monkeypatch.setattr(TR, "sum_hop", boom)
    r = _fake(monkeypatch, "clean", frame)
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        got = TR.read_day("ZZZ", DAY, 600, fetch=r)
    assert got == {"state": "failed", "why": TR.FAULTS[2]}
    lines = [x for x in caplog.records if x.name == LOGGER]
    assert len(lines) == 1 and "RuntimeError" in lines[0].getMessage()


def test_R3_read_of_raising_or_answering_behind_bad_is_failed(monkeypatch, frame):
    """NEGATIVE: read_of raising → failed "error"; read_of answering behind / bad → failed "bad" (never served)."""
    r = _fake(monkeypatch, "clean", frame)

    def raising(*a, **k):
        raise KeyError("x")

    monkeypatch.setattr(TR, "read_of", raising)
    assert TR.read_day("ZZZ", DAY, 600, fetch=r) == {"state": "failed", "why": "error"}
    for st in (TR.STATES[1], TR.STATES[4]):
        monkeypatch.setattr(TR, "read_of", lambda *a, _st=st, **k: {"state": _st, "behind_s": None})
        assert TR.read_day("ZZZ", DAY, 600, fetch=r) == {"state": "failed", "why": TR.FAULTS[3]}


def test_R4_source_has_no_hop_pull_and_hop_max_only_inside_sum_day():
    """R4 NEGATIVE: no `def pull(`; HOP_MAX_MIN appears only inside sum_day; no start_hm / edges reach a reader."""
    assert "def pull(" not in SRC
    assert not hasattr(TR, "pull")
    inside = inspect.getsource(TR.sum_day)
    assert SRC.count("HOP_MAX_MIN") == inside.count("HOP_MAX_MIN") >= 1
    kws = {k.arg for n in ast.walk(ast.parse(SRC)) if isinstance(n, ast.Call) for k in n.keywords}
    assert "end_hm" in kws and "max_429" in kws
    assert not kws & {"start_hm", "edges", "fine"}, kws
    for name in ("minute_edges", "bucket_edges", "retried"):
        assert name not in SRC, name
    assert TR.DAY_STATES == ("ok", "no_prints", "thin", "failed")
    for n in ("ET", "TAPE_OPEN", "HOP_MAX_MIN", "_hm", "_min", "_hm_s", "_as_date"):
        assert hasattr(QF, n), n


# ── read states ──────────────────────────────────────────────────────────────
def test_no_prints_has_no_word_and_no_side_word():
    """NEGATIVE: no prints → state no_prints, no `word`, the string "sellers" nowhere."""
    rows, carry, bursts = TR.sum_hop(None, None, DAY)
    assert (rows, carry, bursts) == ({}, None, [])
    rows, carry, bursts = TR.sum_hop(tframe([]), {"px": 3.0, "dir": 1}, DAY)
    assert (rows, carry, bursts) == ({}, {"px": 3.0, "dir": 1}, [])
    for doc in ({"b": {}, "cursor": "10:00"},
                {"b": TR.sum_hop(tframe([(et(9, 30), 5.0, 10_000, "auction_open")]), None, DAY)[0],
                 "cursor": "10:00"}):
        read = TR.read_of("ZZZ", doc, 600)
        assert read == {"state": "no_prints"}
        assert "word" not in read
        assert "sellers" not in json.dumps(read)


def test_thin_below_min_prints_and_ok_at_it():
    """NEGATIVE: fewer than C.MIN_PRINTS flow prints → thin, with n."""
    few = tframe([(et(9, 31) + pd.Timedelta(seconds=i), 5.0 + 0.01 * (i % 2), 100) for i in range(C.MIN_PRINTS - 1)])
    rows, _, _ = TR.sum_hop(few, None, DAY)
    assert TR.read_of("ZZZ", {"b": rows, "cursor": "10:00"}, 600) == {"state": "thin", "n": C.MIN_PRINTS - 1}
    enough = tframe([(et(9, 31) + pd.Timedelta(seconds=i), 5.0 + 0.01 * (i % 2), 100) for i in range(C.MIN_PRINTS)])
    rows, _, _ = TR.sum_hop(enough, None, DAY)
    assert TR.read_of("ZZZ", {"b": rows, "cursor": "10:00"}, 600)["state"] == "ok"


def test_behind_when_cursor_short_of_as_of():
    """NEGATIVE: cursor behind as_of → behind (no word); a missing doc → behind; a planted NaN → bad."""
    rows, _, _ = TR.sum_hop(day_frame(seed=3, burst_hour=False), None, DAY)
    read = TR.read_of("ZZZ", {"b": rows, "cursor": "09:00"}, 600)
    assert read == {"state": "behind", "behind_s": 3600}
    assert TR.read_of("ZZZ", None, 600)["state"] == "behind"
    bad = {k: dict(v) for k, v in rows.items()}
    bad["0905"]["ds"] = float("nan")
    assert TR.read_of("ZZZ", {"b": bad, "cursor": "10:00"}, 600) == {"state": "bad", "behind_s": None}
    bad2 = {k: dict(v) for k, v in rows.items()}
    bad2["0905"]["bs"] = float("inf")
    assert TR.read_of("ZZZ", {"b": bad2, "cursor": "10:00"}, 600)["state"] == "bad"


def test_buckets_at_or_after_as_of_are_not_read():
    f = day_frame(seed=5, burst_hour=False)
    rows, _, _ = TR.sum_hop(f, None, DAY)
    full = TR.read_of("ZZZ", {"b": rows, "cursor": "20:00"}, 600)
    only = TR.read_of("ZZZ", {"b": {k: v for k, v in rows.items() if k < "1000"}, "cursor": "10:00"}, 600)
    assert full == only
    assert full["as_of"] == "10:00"


@pytest.mark.parametrize("field,value", (("price", float("nan")), ("size", float("inf")), ("price", float("inf"))))
def test_non_finite_print_raises(field, value):
    """NEGATIVE: NaN price / inf size in a hop → ValueError (nothing to store)."""
    f = tframe([(et(9, 31) + pd.Timedelta(seconds=i), 5.0, 100) for i in range(5)])
    f["size"] = f["size"].astype(float)
    f.loc[f.index[2], field] = value
    with pytest.raises(ValueError):
        TR.sum_hop(f, None, DAY)


def test_no_exchange_column_dark_pct_is_none_never_zero():
    """NEGATIVE: no `exchange` column → dark_pct None (never 0%), retail_pct None."""
    f = tframe([(et(9, 31) + pd.Timedelta(seconds=i), 5.0 + 0.01 * (i % 3), 100) for i in range(80)],
               exchange=False)
    rows, _, _ = TR.sum_hop(f, None, DAY)
    read = TR.read_of("ZZZ", {"b": rows, "cursor": "10:00"}, 600)
    assert read["state"] == "ok"
    assert read["dark_pct"] is None
    assert read["retail_pct"] is None and "retail_why" not in read


def test_zero_sided_shares_buy_share_is_none():
    """NEGATIVE: every print at one price, no carry → no side → buy_share None (never 0% or 50%)."""
    f = tframe([(et(9, 31) + pd.Timedelta(seconds=i), 5.0, 100) for i in range(80)])
    rows, carry, _ = TR.sum_hop(f, None, DAY)
    read = TR.read_of("ZZZ", {"b": rows, "cursor": "10:00"}, 600)
    assert read["state"] == "ok"
    assert read["buy_share"] is None
    assert carry == {"px": 5.0, "dir": 0}


def test_retail_not_read_under_one_dollar():
    """NEGATIVE: any flow print under C.RETAIL_MIN_PRICE → retail_pct None + retail_why "under_1"; 1.00 → read."""
    def frame_from(lo):
        rows_in = [(et(9, 31) + pd.Timedelta(seconds=i), lo + 0.01 * (i % 5), 100, "regular", 11) for i in range(60)]
        rows_in += [(et(9, 33) + pd.Timedelta(seconds=i), lo + 0.0237, 200, "regular", 4) for i in range(20)]
        return tframe(rows_in)

    rows, _, _ = TR.sum_hop(frame_from(0.99), None, DAY)
    read = TR.read_of("ZZZ", {"b": rows, "cursor": "10:00"}, 600)
    assert read["retail_pct"] is None and read["retail_why"] == "under_1"
    assert read["low"] == pytest.approx(0.99)
    rows, _, _ = TR.sum_hop(frame_from(1.00), None, DAY)
    read = TR.read_of("ZZZ", {"b": rows, "cursor": "10:00"}, 600)
    assert read["low"] == 1.00
    assert read["retail_pct"] is not None and read["retail_pct"] > 0 and "retail_why" not in read


def test_read_keys_rule_and_no_quote_words(cuts):
    read = TR.read_of("ZZZ", cuts["whole"], 20 * 60)
    assert read["rule"] == "tick rule" == C.RULE
    for k in ("method", "coverage_pct", "check3", "check_3"):
        assert k not in read
    assert set(read) == {"state", "as_of", "n", "rule", "buy_share", "delta_sh", "delta_pct", "volume_sh",
                         "late_delta_sh", "late_basis", "word", "headline", "detail", "blocks", "dark_pct",
                         "retail_pct", "retail_prints", "bursts", "price", "low"}
    assert read["word"] in QF.READ_WORDS
    assert set(read["blocks"]) == {"n", "buy_usd", "sell_usd", "net_usd", "unsided_usd"}
    assert read["blocks"]["n"] > 0
    assert read["bursts"]["buy"] + read["bursts"]["sell"] == 12 * TP.BURSTS_MAX
    assert read["bursts"]["last"] == cuts["whole"]["bursts"][-1]
    assert 0 <= read["buy_share"] <= 100


def test_headline_detail_are_the_control_read_over_the_buckets(cuts):
    d = cuts["whole"]
    read = TR.read_of("ZZZ", d, 20 * 60)
    held = d["b"]
    bs = sum(r["bs"] for r in held.values())
    ss = sum(r["ss"] for r in held.values())
    late = sum(r["bs"] - r["ss"] for k, r in held.items() if QF._min(k) >= 20 * 60 - TP.LATE_WINDOW_MIN)
    vol = sum(r["bs"] + r["ss"] + r["zs"] for r in held.values())
    want = TP.control_read(bs - ss, late, 100.0 * (bs - ss) / vol, TP.LATE_WINDOW_MIN, n_trades=read["n"])
    assert (read["headline"], read["detail"]) == (want["headline"], want["detail"])
    assert read["buy_share"] == round(100.0 * bs / (bs + ss), 2)


def test_rows_hold_lo_only_with_flow_and_extras_always():
    f = tframe([(et(9, 30), 5.0, 10_000, "auction_open", 11), (et(9, 36), 5.1, 100, "regular", 4)])
    rows, _, _ = TR.sum_hop(f, None, DAY)
    assert set(rows) == {"0930", "0935"}
    assert "lo" not in rows["0930"] and "px" not in rows["0930"]
    assert rows["0930"]["ts"] == 10_000 and rows["0930"]["n"] == 0
    assert rows["0935"]["lo"] == 5.1 and rows["0935"]["ds"] == 100
    for r in rows.values():
        assert set(TR.EXTRA) <= set(r)


def test_source_holds_no_retyped_engine_numbers():
    """The house numbers are read by name: no burst / block / late-window literal in the module."""
    body = SRC.split('"""', 2)[2]
    for lit in ("250_000", "250000", "10_000", "200_000", "BURSTS_MAX = ", "= 30", "0.75", "= 50"):
        assert lit not in body, lit
    assert inspect.signature(TR.pull_day).parameters["fetch"].default is None
    assert inspect.signature(TR.read_day).parameters["fetch"].default is None
