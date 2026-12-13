"""🇸🇪 Qullamaggie WP-3 (2026-12-13) — the cron writer chart_maps.qulla_scan (nightly / ep-pre / ep-pace) and the
board `specs` parameter. Spec qulla §4 WP-3, tests S1-S10. Hermetic: the store module, the scan payload, the earnings
map, the caps read, the snapshot, the catalysts and the minute loader are all doubles; a db double records every write.

Ajay 2026-12-13: "I need his setup with scanners and watch list and find stocks like he does ..."
"""
from __future__ import annotations

import copy
import gzip
import json
import math
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps import board
from chart_maps import qulla_rules as QR
from chart_maps import qulla_scan as QSC
from chart_maps import qulla_setup as QS
from chart_maps import qulla_tab as QT
from daytrading import data as DD
from supply_demand import key_levels as KL

BANNED = "b" + "ounce"
EXPECTED = date(2026, 12, 11)                      # Fri
SESSION = date(2026, 12, 14)                       # Mon — the next session at 21:05 Fri
NOW = datetime(2026, 12, 11, 21, 5, tzinfo=KL.ET)
TODAY = date(2026, 12, 11)                         # the EP passes' market day
PREV = KL.prev_market_day(TODAY)


# ---------------------------------------------------------------------------
# doubles
# ---------------------------------------------------------------------------
def _match(doc: dict, flt: dict) -> bool:
    for k, cond in (flt or {}).items():
        v = doc.get(k)
        if isinstance(cond, dict):
            for op, x in cond.items():
                if op == "$lt" and not (v is not None and v < x):
                    return False
                if op == "$lte" and not (v is not None and v <= x):
                    return False
                if op == "$in" and v not in x:
                    return False
                if op == "$nin" and v in x:
                    return False
                if op == "$ne" and v == x:
                    return False
        elif v != cond:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self.docs = list(docs)

    def sort(self, key, direction=1):
        self.docs.sort(key=lambda d: d.get(key), reverse=direction < 0)
        return self

    def limit(self, n):
        self.docs = self.docs[:n]
        return self

    def __iter__(self):
        return iter(copy.deepcopy(self.docs))


class FakeColl:
    def __init__(self, name, log, raises=False):
        self.name, self.log, self.docs, self.raises = name, log, {}, raises

    def _r(self):
        self.log.append(("read", self.name))
        if self.raises:
            raise RuntimeError("db down")

    def _w(self, op):
        self.log.append(("write", self.name, op))
        if self.raises:
            raise RuntimeError("db down")

    def find_one(self, flt=None, *a, **k):
        self._r()
        for d in self.docs.values():
            if _match(d, flt):
                return copy.deepcopy(d)
        return None

    def find(self, flt=None, *a, **k):
        self._r()
        return _Cursor(d for d in self.docs.values() if _match(d, flt))

    def replace_one(self, flt, doc, upsert=False):
        self._w("replace_one")
        self.docs[flt["_id"]] = copy.deepcopy(doc)

    def update_one(self, flt, upd, upsert=False):
        self._w("update_one")
        d = self.docs.setdefault(flt["_id"], {"_id": flt["_id"]})
        for k, v in (upd.get("$set") or {}).items():
            d[k] = copy.deepcopy(v)
        for k in (upd.get("$unset") or {}):
            d.pop(k, None)

    def update_many(self, flt, upd):
        self._w("update_many")
        for d in self.docs.values():
            if _match(d, flt):
                for k in (upd.get("$unset") or {}):
                    d.pop(k, None)

    def delete_many(self, flt):
        self._w("delete_many")


class FakeDB:
    def __init__(self, raises=False):
        self.log, self.colls, self.raises = [], {}, raises

    def __getitem__(self, name):
        if name not in self.colls:
            self.colls[name] = FakeColl(name, self.log, self.raises)
        return self.colls[name]

    def writes(self):
        return [x for x in self.log if x[0] == "write"]


class FakeBackend:
    def __init__(self):
        self.docs, self.meta, self.puts = {}, None, 0

    def get(self, iso):
        return self.docs.get(str(iso)[:10])

    def put(self, doc):
        self.puts += 1
        self.docs[doc["_id"]] = doc

    def days(self):
        return sorted(self.docs)

    def prune(self, keep):
        return 0

    def get_meta(self):
        return self.meta

    def put_meta(self, doc):
        self.meta = doc


def make_store(frames: dict, raw: dict, *, expected_ok=True, report=None, mongo_db=None):
    """A store module double with the §3.3 contract: update / load_matrix / frame_of / DirDaily / MongoDaily."""
    calls = {"update": 0, "load": 0, "dirs": []}
    mongo_db = mongo_db if mongo_db is not None else FakeDB()

    def update(expected, *, backend, fetch_day_fn=None, types_fn=None, splits_fn=None):
        calls["update"] += 1
        if expected_ok:
            backend.put({"_id": expected.isoformat(), "syms": sorted(frames)})
        return dict(report or {"calls": 1, "fetched": [expected.isoformat()], "missing": [], "types_complete": True,
                               "splits_complete": True, "seconds": 0.0, "type_unknown": 3})

    def load_matrix(expected, *, backend):
        calls["load"] += 1
        days = sorted({d.date().isoformat() for f in frames.values() for d in f.index})
        return {"days": days, "syms": sorted(frames), "raw_close": dict(raw), "frames": frames}

    def frame_of(mx, sym):
        f = mx["frames"].get(sym)
        return None if f is None else f.copy()

    class DirDaily(FakeBackend):
        def __init__(self, path):
            super().__init__()
            self.path = Path(path)
            self.path.mkdir(parents=True, exist_ok=True)
            calls["dirs"].append(str(path))

        def put(self, doc):
            super().put(doc)
            (self.path / f"{doc['_id']}.json").write_text(json.dumps(doc))

    class MongoDaily(FakeBackend):
        def __init__(self, db=None):
            super().__init__()
            self.db = db if db is not None else mongo_db

        def get(self, iso):
            return self.db["qulla_daily"].find_one({"_id": str(iso)[:10]})

        def put(self, doc):
            self.db["qulla_daily"].replace_one({"_id": doc["_id"]}, doc, upsert=True)

        def days(self):
            return sorted(d["_id"] for d in self.db["qulla_daily"].find({}))

        def put_meta(self, doc):
            self.db["qulla_daily"].replace_one({"_id": "meta"}, doc, upsert=True)

    return types.SimpleNamespace(update=update, load_matrix=load_matrix, frame_of=frame_of, DirDaily=DirDaily,
                                 MongoDaily=MongoDaily, calls=calls, mongo_db=mongo_db)


# ---------------------------------------------------------------------------
# synthetic frames — every bar dated by walking KL.prev_market_day back from `end`
# ---------------------------------------------------------------------------
def days_back(n, end=EXPECTED):
    out = [end]
    while len(out) < n:
        out.append(KL.prev_market_day(out[-1]))
    return out[::-1]


def mk(o, h, lo, c, v, end=EXPECTED):
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in days_back(len(c), end)])
    return pd.DataFrame({"open": np.asarray(o, float), "high": np.asarray(h, float), "low": np.asarray(lo, float),
                         "close": np.asarray(c, float), "volume": np.asarray(v, float)}, index=idx)


def trend(n=60, start=10.0, daily=0.01, r=0.04, vol=2e6, end=EXPECTED):
    c = start * (1 + daily) ** np.arange(n)
    return mk(np.r_[c[0], c[:-1]], c * (1 + r), c * (1 - r), c, np.full(n, vol), end)


def base_frame(*, leg_mult=1.49, leg_len=12, base_len=20, dips=(0.918, 0.931, 0.945), ranges=(0.05, 0.035, 0.02),
               pre=100, vol=2e6, end=EXPECTED):
    """His breakout setup (the WP-1 T4 shape, wider ranges so ADR clears the 5% floor): a drift into a low, a
    `leg_mult` leg over `leg_len` bars, then a `base_len` base with three dips (higher lows by default), ranges
    tightening by thirds, closes riding a rising 10 SMA."""
    c, r = [], []
    for i in range(pre):
        c.append(11 - i * (1.0 / (pre - 1)))
        r.append(0.02)
    low_q = c[-1] * (1 - 0.02)
    peak_h = low_q * leg_mult
    top = peak_h / 1.0143
    for k in range(1, leg_len + 1):
        c.append(c[pre - 1] * (top / c[pre - 1]) ** (k / leg_len))
        r.append(0.02)
    n0 = len(c)
    L = base_len
    pts = [(0, top), (0.2 * L, dips[0] * peak_h), (0.375 * L, 0.952 * peak_h), (0.55 * L, dips[1] * peak_h),
           (0.7 * L, 0.959 * peak_h), (0.85 * L, dips[2] * peak_h), (L, 0.962 * peak_h)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    for k in range(1, L + 1):
        c.append(float(np.interp(k, xs, ys)))
        r.append(ranges[min((k - 1) * 3 // L, 2)])
    c, r = np.array(c), np.array(r)
    h, lo = c * (1 + r), c * (1 - r)
    h[n0:] = np.minimum(h[n0:], 0.99 * peak_h)
    h[n0 - 1] = peak_h
    return mk(np.r_[c[0], c[:-1]], h, lo, c, np.full(len(c), vol), end)


def flat(n=30, px=20.0, r=0.03, vol=1e6, end=EXPECTED, seed=0):
    rng = np.random.default_rng(seed)
    c = px * (1 + rng.normal(0, 0.002, n))
    return mk(c, c * (1 + r), c * (1 - r), c, np.full(n, vol), end)


def universe():
    """~40 names: two setups, runners, the held states, the floor failures, fillers and QQQ."""
    f = {"SETA": base_frame(), "SETB": base_frame(dips=(0.945, 0.931, 0.918))}     # SETB: lower lows
    for i in range(6):
        f[f"RUN{i}"] = trend(n=140, start=5.0 + i, daily=0.012 + 0.001 * i, r=0.04)
    f["LOWP"] = trend(n=140, start=2.0, daily=0.03, r=0.05)            # raw printed close $0.80 (reverse split after)
    f["IPO"] = trend(n=40, start=8.0, daily=0.02, r=0.05)
    f["SHRT"] = trend(n=10)
    f["STAL"] = trend(n=60, end=KL.prev_market_day(EXPECTED))
    sus = trend(n=60)
    sus.iloc[-5:, :4] = sus.iloc[-5:, :4] * 10
    f["SUSP"] = sus
    nan = trend(n=60)
    nan.iloc[-1, nan.columns.get_loc("close")] = float("nan")
    f["NANC"] = nan
    f["THIN"] = trend(n=140, start=5.0, daily=0.02, r=0.05, vol=1000)
    f["LADR"] = trend(n=140, start=5.0, daily=0.02, r=0.01)
    f["NORAW"] = trend(n=140, start=5.0, daily=0.02, r=0.05)
    for i in range(16):
        f[f"F{i:02d}"] = flat(n=140, px=10 + i, seed=i)
    f[QR.MARKET_SYMBOL] = trend(n=140, start=400, daily=0.002, r=0.01, vol=5e7)
    raw = {s: float(df["close"].iloc[-1]) for s, df in f.items()}
    raw["LOWP"] = 0.80
    raw.pop("NORAW")
    return f, raw


def scan_payload(names: dict, fundamentals: dict | None = None) -> dict:
    rows = [{"symbol": s, "name": n, **({"fundamentals": fundamentals[s]} if fundamentals and s in fundamentals
                                        else {})} for s, n in names.items()]
    return {"generated_at": datetime(2026, 12, 11, 16, 31, tzinfo=KL.ET).timestamp(), "all_results": rows}


def caps_double(caps=None):
    calls = []

    def fn(syms, closes):
        calls.append((list(syms), dict(closes)))
        return {s: (caps or {}).get(s) for s in syms}
    return fn, calls


def build(monkeypatch, *, top_pct=100.0, frames=None, raw=None, earnings=None, caps=None, report=None):
    if top_pct is not None:
        monkeypatch.setattr(QR, "TOP_PCT", top_pct)
    if frames is None:
        frames, raw = universe()
    sm = make_store(frames, raw, report=report)
    caps_fn, cap_calls = caps_double(caps)
    mx = sm.load_matrix(EXPECTED, backend=None)
    doc = QSC.build_nightly(mx, sm, session=SESSION, expected=EXPECTED,
                            store_report=report or {"type_unknown": 3, "missing": [], "types_complete": True,
                                                    "splits_complete": True, "calls": 1},
                            scan=scan_payload({"SETA": "Set A Inc", "RUN0": "Run Zero"}), earnings=earnings,
                            caps_fn=caps_fn, built_ts=1_765_500_000.0)
    return doc, cap_calls


# ---------------------------------------------------------------------------
# S1 counts add up; held states counted and named; type_unknown from the store report
# ---------------------------------------------------------------------------
def test_S1_counts_add_up_and_held_named(monkeypatch):
    doc, _ = build(monkeypatch)
    for key, _l, _n in QR.GAIN_LOOKBACKS:
        blk = doc["lists"][key]
        assert blk["count"] + sum(blk["filtered"].values()) == blk["candidates"]
        assert blk["count"] == len(blk["rows"])
    c = doc["counts"]
    assert c["short"] == 1 and c["stale"] == 2 and c["suspect"] == 1      # NANC's last bar has no close -> stale
    assert c["read"] + c["short"] + c["stale"] + c["suspect"] == c["universe"]
    assert c["universe"] == len(universe()[0]) - 1                          # QQQ is the banner, not a name
    assert c["type_unknown"] == 3
    held = {h["symbol"]: h["state"] for h in doc["held"]}
    assert held == {"SHRT": "short", "STAL": "stale", "NANC": "stale", "SUSP": "suspect"}
    assert QR.MARKET_SYMBOL not in {r["symbol"] for k in doc["lists"] for r in doc["lists"][k]["rows"]}


def test_S1_held_named_up_to_the_cap(monkeypatch):
    frames = {f"S{i:03d}": trend(n=5) for i in range(QSC.UNREAD_LINES_MAX + 7)}
    frames[QR.MARKET_SYMBOL] = trend(n=140, start=400)
    doc, _ = build(monkeypatch, frames=frames, raw={s: 1.0 for s in frames})
    assert doc["counts"]["short"] == QSC.UNREAD_LINES_MAX + 7
    assert len(doc["held"]) == QSC.UNREAD_LINES_MAX and doc["counts"]["unread_unnamed"] == 7


# ---------------------------------------------------------------------------
# S2 the RAW close meets the price floor; the young listing is ranked where it has the bars
# ---------------------------------------------------------------------------
def test_S2_raw_close_meets_the_price_floor_and_ipo_lists(monkeypatch):
    doc, _ = build(monkeypatch)
    listed = {k: {r["symbol"] for r in doc["lists"][k]["rows"]} for k in doc["lists"]}
    for k in listed:
        assert "LOWP" not in listed[k]
        assert doc["lists"][k]["filtered"]["price"] >= 1                 # LOWP: adjusted ~$100+, printed $0.80
        assert doc["lists"][k]["filtered"]["unknown"] >= 1                # NORAW: no printed close -> unknown
        assert "NORAW" not in listed[k]
    assert "THIN" not in listed["g1"] and doc["lists"]["g1"]["filtered"]["dollar_vol"] >= 1
    assert "LADR" not in listed["g1"] and doc["lists"]["g1"]["filtered"]["adr"] >= 1
    assert "IPO" in listed["g1"] and "IPO" not in listed["g3"] and "IPO" not in listed["g6"]
    assert doc["lists"]["g1"]["ranked"] > doc["lists"]["g3"]["ranked"]   # the 40-bar listing has no 3M / 6M gain


def test_S2_neg_without_raw_close_the_adjusted_close_never_stands_in(monkeypatch):
    frames, raw = universe()
    raw.pop("RUN0")
    doc, _ = build(monkeypatch, frames=frames, raw=raw)
    assert "RUN0" not in {r["symbol"] for r in doc["lists"]["g1"]["rows"]}


# ---------------------------------------------------------------------------
# S3 over his 50: every row kept, the tab says so
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("n,over", [(QR.LIST_CAP + 1, True), (QR.LIST_CAP, False)])
def test_S3_over_cap(monkeypatch, n, over):
    frames = {f"N{i:03d}": trend(n=30, start=10 + i, daily=0.01, r=0.04) for i in range(n)}
    frames[QR.MARKET_SYMBOL] = trend(n=140, start=400)
    raw = {s: float(df["close"].iloc[-1]) for s, df in frames.items()}
    doc, _ = build(monkeypatch, frames=frames, raw=raw)
    assert doc["lists"]["g1"]["count"] == n and len(doc["lists"]["g1"]["rows"]) == n
    blk = QT.lists_block(doc, QT._thr(doc), doc["as_of"])[0]
    assert blk["over_cap"] is over and len(blk["rows"]) == n
    assert (blk["over_cap_line"] is not None) is over


# ---------------------------------------------------------------------------
# S4 watchlist order; the earnings window counted from the NEXT session; the extended flag
# ---------------------------------------------------------------------------
def test_S4_watchlist_rows_are_must_rows(monkeypatch):
    doc, _ = build(monkeypatch)
    rows = {r["symbol"]: r for r in doc["watchlist"]["rows"]}
    assert "SETA" in rows and rows["SETA"]["rules_met"] == QR.RULES_TOTAL and rows["SETA"]["must"] is True
    assert all(r["must"] for r in rows.values())
    seta = next(r for r in doc["lists"]["g6"]["rows"] if r["symbol"] == "SETA")
    assert seta["rules_met"] == QR.RULES_TOTAL and seta["must"] is True
    for k in doc["lists"]:
        for r in doc["lists"][k]["rows"]:
            assert "rules_met" in r and "must" in r
    plan = QS.plan_numbers(QS.setup_read(universe()[0]["SETA"]))
    assert rows["SETA"]["stop_floor"] == pytest.approx(plan["stop_floor"]) and rows["SETA"]["ceiling"] == \
        pytest.approx(plan["ceiling"])
    assert rows["SETA"]["name"] == "Set A Inc"


def test_S4_watch_order():
    def r(sym, n, flags=(), tr=None):
        return {"symbol": sym, "rules_met": n, "flags": list(flags), "tight_ratio": tr}
    got = sorted([r("D", 4), r("A", 5, ["x"]), r("B", 5, tr=0.5), r("C", 5, tr=0.2), r("E", 5), r("F", 4, tr=0.1)],
                 key=QSC._watch_order)
    assert [x["symbol"] for x in got] == ["C", "B", "E", "A", "F", "D"]


@pytest.mark.parametrize("day,d,soon", [(date(2026, 12, 14), 0, True), (date(2026, 12, 17), 3, True),
                                        (date(2026, 12, 18), 4, False), (date(2026, 12, 11), -3, False)])
def test_S4_earnings_from_the_next_session(day, d, soon):
    assert KL.levels_session(NOW) == SESSION
    e = QSC._earnings({"date": day.isoformat(), "days_to": 99}, SESSION)
    assert e["days_to"] == d and e["soon"] is soon
    assert ("earnings_soon" in QSC.watch_flags(e, None, None)) is soon


def test_S4_earnings_flag_reaches_the_row(monkeypatch):
    doc, _ = build(monkeypatch, earnings={"ok": True, "map": {"SETA": {"date": "2026-12-14", "days_to": 3}}})
    row = next(r for r in doc["watchlist"]["rows"] if r["symbol"] == "SETA")
    assert row["earnings"]["days_to"] == 0 and row["earnings"]["soon"] is True and "earnings_soon" in row["flags"]


def test_S4_extended_exactly_one_adr_is_not_extended():
    assert QSC.watch_flags(None, 5.0, 5.0) == []
    assert QSC.watch_flags(None, 5.0001, 5.0) == ["extended_last"]
    assert QSC.watch_flags(None, None, 5.0) == [] and QSC.watch_flags(None, 9.0, None) == []


# ---------------------------------------------------------------------------
# S5 the 5-day lists; caps read once; unknown caps counted; never the banned word
# ---------------------------------------------------------------------------
def test_S5_five_day_lists(monkeypatch):
    doc, cap_calls = build(monkeypatch, caps={"RUN5": 5e9, "RUN4": 1e8})
    g, lo = doc["p5"]["gainers"], doc["p5"]["losers"]
    gv = [r["g5_pct"] for r in g["rows"]]
    lv = [r["g5_pct"] for r in lo["rows"]]
    assert gv == sorted(gv, reverse=True) and lv == sorted(lv)
    assert g["count"] <= QR.LIST_CAP and lo["count"] <= QR.LIST_CAP
    assert len(cap_calls) == 1
    syms, closes = cap_calls[0]
    assert len(syms) <= 2 * QR.LIST_CAP and set(syms) == {r["symbol"] for r in g["rows"] + lo["rows"]}
    assert closes["RUN5"] == pytest.approx(universe()[1]["RUN5"])           # the printed close
    by = {r["symbol"]: r for r in g["rows"]}
    for sym, cap, need in (("RUN5", 5e9, QR.PARA_LARGE_MIN_PCT), ("RUN4", 1e8, QR.PARA_SMALL_MIN_PCT)):
        r = by[sym]
        assert r["cap"] == cap and r["size_met"] is (r["streak_move_pct"] >= need)
        assert ("size_met" in r["tags"]) is r["size_met"]
    unknown = [r for r in g["rows"] if r["cap"] is None]
    assert unknown and all(r["size_met"] is None for r in unknown)
    assert g["cap_unknown"] == len(unknown)
    assert all("streak" in r["tags"] for r in g["rows"] if r["streak"] >= QR.PARA_STREAK_MIN)
    assert all(r["drop_met"] is None for r in g["rows"]) and all(r["size_met"] is None for r in lo["rows"])
    assert sum(g["filtered"].values()) >= 1                                 # LOWP under the base price floor
    text = json.dumps(doc).lower()
    assert BANNED not in text


def test_S5_neg_caps_read_failure_never_raises(monkeypatch):
    frames, raw = universe()
    sm = make_store(frames, raw)
    monkeypatch.setattr(QR, "TOP_PCT", 100.0)

    def boom(*a, **k):
        raise RuntimeError("shares cache down")
    doc = QSC.build_nightly(sm.load_matrix(EXPECTED, backend=None), sm, session=SESSION, expected=EXPECTED,
                            store_report={}, scan=None, caps_fn=boom)
    assert all(r["cap"] is None and r["size_met"] is None for r in doc["p5"]["gainers"]["rows"])


# ---------------------------------------------------------------------------
# S6 tiles from the SAME frame — no fetch, no second load
# ---------------------------------------------------------------------------
def test_S6_tiles_from_the_same_frame(monkeypatch):
    from sepa import prices

    def boom(*a, **k):
        raise AssertionError("tiles must never load a frame")
    monkeypatch.setattr(board, "bars_for", boom, raising=False)
    monkeypatch.setattr(prices, "load_prices", boom)
    doc, _ = build(monkeypatch)
    tiles = doc["tiles"]
    assert tiles and len(tiles) <= QR.TILE_CAP
    rows = {r["symbol"]: r for r in doc["watchlist"]["rows"]}
    for t in tiles:
        row = rows[t["symbol"]]
        assert t["bars"][-1]["t"] == row["as_of"] == EXPECTED.isoformat()
        assert len(t["bars"]) <= board.BARS_DEFAULT
        assert [c["tone"] for c in t["curves"]] == [s[0] for s in QR.TILE_MA_SPECS]
        assert any(b["kind"] == "base" for b in t["bands"])
        labels = {ln["label"]: ln for ln in t["lines"]}
        assert labels["PIVOT"]["price"] == pytest.approx(row["pivot"]) and labels["PIVOT"]["tone"] == "buy"
        assert labels["1 ADR"]["price"] == pytest.approx(row["stop_floor"]) and labels["1 ADR"]["tone"] == "stop"
        assert t["href"] == f"/sepa/{t['symbol']}?tab=supply"
        assert {s["k"] for s in t["stats"]} == {"Rules met", "ADR", "Leg", "Base", "$Vol"}


def test_S6_tile_cap(monkeypatch):
    monkeypatch.setattr(QR, "TILE_CAP", 1)
    frames, raw = universe()
    frames["SETC"] = base_frame(leg_mult=1.6)
    raw["SETC"] = float(frames["SETC"]["close"].iloc[-1])
    doc, _ = build(monkeypatch, frames=frames, raw=raw)
    assert len(doc["watchlist"]["rows"]) >= 2 and len(doc["tiles"]) == 1
    assert doc["tiles"][0]["symbol"] == doc["watchlist"]["rows"][0]["symbol"]


# ---------------------------------------------------------------------------
# S7 negatives — refusals, dry runs, a missing store bar, NaN, a stale banner, NaN-free docs, the tile trim
# ---------------------------------------------------------------------------
def _sources(sm, **extra):
    caps_fn, _ = caps_double()
    return {"store_mod": sm, "scan_fn": lambda: scan_payload({"SETA": "Set A Inc"}),
            "earnings_fn": lambda: {"ok": True, "map": {}}, "caps_fn": caps_fn, **extra}


def test_S7_refuses_before_the_roll_on_a_market_day(monkeypatch):
    frames, raw = universe()
    sm = make_store(frames, raw)
    db = FakeDB()
    rc = QSC.nightly(datetime(2026, 12, 11, 19, 59, tzinfo=KL.ET), db=db, **_sources(sm))
    assert rc == QSC.EXIT_REFUSED and db.log == [] and sm.calls["update"] == 0
    assert QSC.nightly(datetime(2026, 12, 11, 20, 0, tzinfo=KL.ET), db=db, **_sources(sm)) == QSC.EXIT_OK


def test_S7_weekend_run_is_not_refused(monkeypatch):
    frames, raw = universe()
    sm = make_store(frames, raw)
    db = FakeDB()
    assert QSC.nightly(datetime(2026, 12, 12, 10, 0, tzinfo=KL.ET), db=db, **_sources(sm)) == QSC.EXIT_OK
    assert set(db["qulla_scan"].docs) == {EXPECTED.isoformat()}


def test_S7_dry_run_writes_no_mongo_and_prints_the_calls(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(QR, "TOP_PCT", 100.0)
    frames, raw = universe()
    sm = make_store(frames, raw)
    db = FakeDB()
    out = tmp_path / "doc.json"
    rc = QSC.main(["nightly", "--dry-run", "--store-dir", str(tmp_path / "store"), "--out", str(out),
                   "--now", NOW.isoformat()], db=db, **_sources(sm))
    assert rc == QSC.EXIT_OK
    assert db.log == [] and sm.mongo_db.log == []
    assert (tmp_path / "store" / f"{EXPECTED.isoformat()}.json").exists()
    doc = json.loads(out.read_text())
    assert doc["_id"] == EXPECTED.isoformat() and doc["watchlist"]["rows"]
    assert "calls 1" in capsys.readouterr().out


def test_S7_dry_run_without_store_dir_keeps_fetches_in_memory(monkeypatch, tmp_path):
    frames, raw = universe()
    sm = make_store(frames, raw)
    rc = QSC.main(["nightly", "--dry-run", "--now", NOW.isoformat(), "--out", str(tmp_path / "d.json")],
                  **_sources(sm))
    assert rc == QSC.EXIT_OK
    assert sm.mongo_db.writes() == []                    # reads of the Mongo store only — never a write


def test_S7_dry_run_on_the_real_store_module(monkeypatch, tmp_path):
    """The WP-2 module itself under a --store-dir: one json.gz per session, the array raw_close, no Mongo."""
    from chart_maps import qulla_store as STORE
    monkeypatch.setattr(QR, "TOP_PCT", 100.0)
    monkeypatch.setattr(STORE, "MongoDaily", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no mongo")))
    monkeypatch.setattr(STORE, "_today_et", lambda: TODAY)
    days = STORE.window(EXPECTED)
    pos = {d: i for i, d in enumerate(days)}
    calls = []

    def day_fn(d):
        calls.append(d)
        i = pos[d]
        out = {}
        for j, s in enumerate(("AAA", "BBB", QR.MARKET_SYMBOL)):
            c = (10 + j) * (1.01 ** i)
            out[s] = (c, c * 1.05, c * 0.95, c, 3e6)
        return out
    types_fn = lambda: ({"AAA": "CS", "BBB": "ADRC", QR.MARKET_SYMBOL: "ETF"}, True, 1)       # noqa: E731
    splits_fn = lambda a, b: ([], True, 1)                                                     # noqa: E731
    out = tmp_path / "doc.json"
    caps_fn, _ = caps_double()
    rc = QSC.main(["nightly", "--dry-run", "--store-dir", str(tmp_path / "st"), "--out", str(out),
                   "--now", NOW.isoformat()], day_fn=day_fn, types_fn=types_fn, splits_fn=splits_fn,
                  scan_fn=lambda: None, earnings_fn=lambda: {}, caps_fn=caps_fn)
    assert rc == QSC.EXIT_OK and len(calls) == len(days)
    assert len(list((tmp_path / "st").glob("*.json.gz"))) == len(days) + 1          # + meta
    doc = json.loads(out.read_text())
    assert doc["counts"]["universe"] == 2 and doc["counts"]["read"] == 2
    assert doc["market"] is not None and doc["market"]["momentum"] is True
    assert doc["lists"]["g1"]["ranked"] == 2
    with gzip.open(tmp_path / "st" / f"{EXPECTED.isoformat()}.json.gz", "rt") as fh:
        stored = json.load(fh)
    c_aaa = stored["c"][stored["syms"].index("AAA")]
    row = next(r for r in doc["lists"]["g1"]["rows"] if r["symbol"] == "AAA")
    assert row["close"] == pytest.approx(c_aaa)                     # the stored as-of close reaches the price floor


def test_S7_missing_expected_doc_exits_1_without_a_scan_doc(monkeypatch):
    frames, raw = universe()
    sm = make_store(frames, raw, expected_ok=False)
    db = FakeDB()
    assert QSC.nightly(NOW, db=db, **_sources(sm)) == QSC.EXIT_FAILED
    assert "qulla_scan" not in db.colls or not db["qulla_scan"].docs
    assert sm.calls["load"] == 0


def test_S7_nan_close_is_held_and_doc_is_nan_free(monkeypatch):
    doc, _ = build(monkeypatch)
    assert "NANC" in {h["symbol"] for h in doc["held"]}
    json.dumps(doc, allow_nan=False)


def test_S7_stale_market_banner(monkeypatch):
    frames, raw = universe()
    frames[QR.MARKET_SYMBOL] = trend(n=140, start=400, end=KL.prev_market_day(EXPECTED))
    doc, _ = build(monkeypatch, frames=frames, raw=raw)
    assert doc["market"] is None and "last bar" in doc["market_reason"]
    frames.pop(QR.MARKET_SYMBOL)
    doc, _ = build(monkeypatch, frames=frames, raw=raw)
    assert doc["market"] is None and "not in the store" in doc["market_reason"]


def test_S7_tiles_unset_only_beyond_the_newest_keep(monkeypatch):
    frames, raw = universe()
    sm = make_store(frames, raw)
    db = FakeDB()
    old = [days_back(30, KL.prev_market_day(EXPECTED))[i].isoformat() for i in range(15)]
    for iso in old:
        db["qulla_scan"].docs[iso] = {"_id": iso, "tiles": [{"symbol": "X"}], "watchlist": {"rows": [1]}}
    assert QSC.nightly(NOW, db=db, **_sources(sm)) == QSC.EXIT_OK
    ids = sorted(db["qulla_scan"].docs, reverse=True)
    for i, iso in enumerate(ids):
        has = "tiles" in db["qulla_scan"].docs[iso]
        assert has is (i < QR.TILE_KEEP), (iso, i)
        assert "watchlist" in db["qulla_scan"].docs[iso]                 # the row record stays
    assert ids[0] == EXPECTED.isoformat()


# ---------------------------------------------------------------------------
# S8 ep-pre
# ---------------------------------------------------------------------------
def _stamp(d: date, hh: int, mm: int, unit: str) -> float:
    epoch = datetime(d.year, d.month, d.day, hh, mm, tzinfo=KL.ET).timestamp()
    return epoch * (1e9 if unit == "ns" else 1e3)


def _snap(last, pc, ts, av=5e5):
    return {"last_trade_price": last, "prev_day_close": pc, "last_trade_ts_ms": ts, "min_av": av,
            "date": pd.Timestamp(TODAY)}


def ep_world():
    rows = {"GAPA": _snap(11.0, 10.0, _stamp(TODAY, 8, 10, "ns")),           # 10.00% in
            "GAPB": _snap(13.0, 10.0, _stamp(PREV, 19, 55, "ns")),           # yesterday's after-hours print
            "GAPC": _snap(15.0, 10.0, _stamp(TODAY, 8, 10, "ms")),           # ms stamp, today premarket
            "GAPD": _snap(12.0, 10.0, _stamp(TODAY, 3, 30, "ns")),           # today, but not the premarket session
            "GAPR": _snap(12.0, 10.0, _stamp(PREV, 15, 0, "ns")),            # yesterday RTH
            "GAPE": _snap(10.999, 10.0, _stamp(TODAY, 8, 10, "ns")),         # 9.99% out
            "ETFX": _snap(30.0, 20.0, _stamp(TODAY, 8, 10, "ns")),           # not CS/ADRC -> type
            "PENY": _snap(0.9, 0.8, _stamp(TODAY, 8, 10, "ns")),             # under $1 -> price
            "NOBR": _snap(22.0, 20.0, _stamp(TODAY, 8, 10, "ns")),           # no store bar on PREV
            "FLAT": _snap(10.1, 10.0, _stamp(TODAY, 8, 10, "ns"))}
    frames = {s: trend(n=120, start=8.0, daily=0.003, r=0.04, end=PREV) for s in ("GAPA", "GAPB", "GAPC", "GAPD",
                                                                                  "GAPR", "GAPE", "PENY", "FLAT")}
    frames["NOBR"] = trend(n=120, end=KL.prev_market_day(PREV))
    frames[QR.MARKET_SYMBOL] = trend(n=120, start=400, end=PREV)
    return rows, frames


def _ep_sources(rows, frames, *, snap_calls=None, cat_calls=None):
    sm = make_store(frames, {s: float(f["close"].iloc[-1]) for s, f in frames.items()})
    snap_calls = snap_calls if snap_calls is not None else []
    cat_calls = cat_calls if cat_calls is not None else []

    def snapshot_fn():
        snap_calls.append(1)
        return dict(rows), {"http": 200, "n": len(rows), "wall_s": 0.5}

    def catalysts_fn(syms):
        cat_calls.append(list(syms))
        return {"news": {"by_sym": {"GAPA": [{"kind": "news", "date": TODAY.isoformat(), "text": "GAPA wins a deal",
                                              "url": "https://example.com/a"}],
                                    "GAPC": [{"kind": "news", "date": (PREV - timedelta(days=5)).isoformat(),
                                              "text": "old", "url": None}]}}}
    return {"store_mod": sm, "snapshot_fn": snapshot_fn, "catalysts_fn": catalysts_fn,
            "scan_fn": lambda: scan_payload({"GAPA": "Gap A Corp"}, {"GAPA": {"sales": {"growth_yoy_pct": 40.0}}}),
            "earnings_fn": lambda: {"ok": True, "map": {"GAPA": {"date": TODAY.isoformat()}}}}


def test_S8_ep_pre(monkeypatch):
    from sepa import bonde
    seen = []

    def sales(f):
        seen.append(f)
        return {"pct": 40.0, "raw_pct": 40.0, "comparable": True, "reason": None}
    monkeypatch.setattr(bonde, "headline_sales_read", sales)
    rows, frames = ep_world()
    snap_calls, cat_calls = [], []
    db = FakeDB()
    rc = QSC.ep_pre(datetime(2026, 12, 11, 9, 20, tzinfo=KL.ET), db=db,
                    **_ep_sources(rows, frames, snap_calls=snap_calls, cat_calls=cat_calls))
    assert rc == QSC.EXIT_OK and len(snap_calls) == 1 and len(cat_calls) == 1
    pre = db["qulla_ep"].docs[TODAY.isoformat()]["pre"]
    assert pre["all_gappers"] == 8                                           # every >= 10% gapper, FLAT/GAPE out
    assert pre["all_gappers"] == sum(pre["filtered"].values()) + len(pre["rows"])
    assert pre["filtered"] == {"no_print": 3, "type": 1, "price": 1, "no_bars": 1}
    got = [r["symbol"] for r in pre["rows"]]
    assert got == ["GAPC", "GAPA"]                                            # (-gap, symbol)
    by = {r["symbol"]: r for r in pre["rows"]}
    assert by["GAPA"]["gap_pct"] == pytest.approx(10.0) and by["GAPC"]["gap_pct"] == pytest.approx(50.0)
    assert pre["catalyst_window"] == {"lo": KL.prev_market_day(TODAY).isoformat(), "hi": TODAY.isoformat()}
    assert by["GAPA"]["catalyst"]["text"] == "GAPA wins a deal" and by["GAPA"]["catalyst_count"] == 1
    assert by["GAPC"]["catalyst"] is None and by["GAPC"]["catalyst_count"] == 0      # outside the window
    assert seen == [{"sales": {"growth_yoy_pct": 40.0}}]                      # the fundamentals dict, not the row
    assert by["GAPA"]["sales"]["pct"] == 40.0 and by["GAPC"]["sales"] is None
    assert by["GAPA"]["earnings_today"] is True and by["GAPC"]["earnings_today"] is None
    assert by["GAPA"]["name"] == "Gap A Corp"
    assert by["GAPA"]["adv_shares"] is not None and by["GAPA"]["last_trade_et"] == "08:10"
    json.dumps(pre, allow_nan=False)


@pytest.mark.parametrize("hh,mm", [(9, 31), (9, 30), (3, 59)])
def test_S8_ep_pre_refuses_outside_the_premarket(hh, mm):
    rows, frames = ep_world()
    snap_calls = []
    db = FakeDB()
    rc = QSC.ep_pre(datetime(2026, 12, 11, hh, mm, tzinfo=KL.ET), db=db,
                    **_ep_sources(rows, frames, snap_calls=snap_calls))
    assert rc == QSC.EXIT_REFUSED and snap_calls == [] and db.log == []


def test_S8_ep_pre_refuses_on_a_closed_day():
    rows, frames = ep_world()
    assert QSC.ep_pre(datetime(2026, 12, 12, 9, 0, tzinfo=KL.ET), db=FakeDB(),
                      **_ep_sources(rows, frames)) == QSC.EXIT_REFUSED


def test_S8_ep_pre_dry_run_writes_nothing(tmp_path):
    rows, frames = ep_world()
    db = FakeDB()
    out = tmp_path / "ep.json"
    rc = QSC.main(["ep-pre", "--dry-run", "--now", "2026-12-11T09:20:00", "--out", str(out)], db=db,
                  **_ep_sources(rows, frames))
    assert rc == QSC.EXIT_OK and db.log == []
    assert [r["symbol"] for r in json.loads(out.read_text())["pre"]["rows"]] == ["GAPC", "GAPA"]


# ---------------------------------------------------------------------------
# S9 ep-pace — the dry loader only
# ---------------------------------------------------------------------------
def _minutes(day: date, vol_per_bar=60_000.0, n=40):
    t0 = datetime(day.year, day.month, day.day, 9, 0, tzinfo=KL.ET)
    idx = [(t0 + timedelta(minutes=i)).astimezone(timezone.utc).replace(tzinfo=None) for i in range(n)]
    sess = ["premarket" if (t0 + timedelta(minutes=i)).time() < DD.ET_RTH_OPEN else "rth" for i in range(n)]
    return pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": vol_per_bar,
                         "session": sess}, index=pd.DatetimeIndex(idx))


def _pre_db(day=TODAY):
    db = FakeDB()
    db["qulla_ep"].docs[day.isoformat()] = {"_id": day.isoformat(), "pre": {
        "built_ts": 1.0, "rows": [{"symbol": "GAPA", "adv_shares": 1_000_000.0},
                                  {"symbol": "GAPC", "adv_shares": 1_000_000.0},
                                  {"symbol": "NONE", "adv_shares": 1_000_000.0}]}}
    db.log.clear()
    return db


def _dry_loader(monkeypatch, calls):
    def fetch(sym, a, b, *args, **kw):
        calls.append((sym, a, b))
        return None if sym == "NONE" else _minutes(a)

    def boom(*a, **k):
        raise AssertionError("the minute cache must never be written")
    monkeypatch.setattr(DD, "_fetch_massive_minute", fetch)
    monkeypatch.setattr(DD, "_mongo_put_day", boom)
    monkeypatch.setattr(DD, "load_intraday", boom)


def test_S9_ep_pace(monkeypatch):
    calls = []
    _dry_loader(monkeypatch, calls)
    db = _pre_db()
    assert QSC.ep_pace(datetime(2026, 12, 11, 10, 0, tzinfo=KL.ET), db=db) == QSC.EXIT_OK
    assert [c[0] for c in calls] == ["GAPA", "GAPC", "NONE"] and all(c[1] == c[2] == TODAY for c in calls)
    pace = db["qulla_ep"].docs[TODAY.isoformat()]["pace"]
    assert pace["minutes"] == QR.EP_PACE_MIN and pace["calls"] == 3
    a = pace["rows"]["GAPA"]
    assert a["shares"] == pytest.approx(60_000.0 * min(QR.EP_PACE_MIN, 10))     # RTH bars 09:30-09:39 in the frame
    assert pace["rows"]["NONE"]["pace_x"] is None and pace["rows"]["NONE"]["shares"] is None
    assert "pre" in db["qulla_ep"].docs[TODAY.isoformat()]


def test_S9_replay_writes_no_minute_cache(monkeypatch, tmp_path):
    calls = []
    _dry_loader(monkeypatch, calls)
    db = _pre_db(PREV)
    rc = QSC.main(["ep-pace", "--dry-run", "--now", f"{PREV.isoformat()}T10:00:00", "--out",
                   str(tmp_path / "p.json")], db=db)
    assert rc == QSC.EXIT_OK and len(calls) == 3 and db.writes() == []


def test_S9_refuses_before_the_pace_window_and_after_the_close(monkeypatch):
    calls = []
    _dry_loader(monkeypatch, calls)
    db = _pre_db()
    assert QSC.ep_pace(datetime(2026, 12, 11, 9, 49, tzinfo=KL.ET), db=db) == QSC.EXIT_REFUSED
    assert QSC.ep_pace(datetime(2026, 12, 11, 16, 0, tzinfo=KL.ET), db=db) == QSC.EXIT_REFUSED
    assert calls == [] and db.log == []


def test_S9_no_pre_exits_1_with_zero_writes(monkeypatch):
    calls = []
    _dry_loader(monkeypatch, calls)
    db = FakeDB()
    assert QSC.ep_pace(datetime(2026, 12, 11, 10, 0, tzinfo=KL.ET), db=db) == QSC.EXIT_FAILED
    assert db.writes() == [] and calls == []


# ---------------------------------------------------------------------------
# S10 board `specs`: the default path is byte-identical
# ---------------------------------------------------------------------------
def test_S10_board_specs_default_is_byte_identical():
    df = trend(n=260, start=50, daily=0.002, r=0.02)
    a = board._ma_series(df)
    b = board._ma_series(df, specs=board.MA_SPECS)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    assert set(a) - {"dates"} == {"ema9", "sma20", "sma200"}
    q = board._ma_series(df, specs=QR.TILE_MA_SPECS)
    assert set(q) - {"dates"} == {"sma10", "sma20", "sma50"}
    s10 = QS.sma(df["close"].to_numpy(), 10)
    assert all((x is None and math.isnan(y)) or x == pytest.approx(y) for x, y in zip(q["sma10"], s10))


def test_S10_ma_curves_default_unchanged_and_specs_guard():
    df = trend(n=260, start=50, daily=0.002, r=0.02)
    t1 = {"bars": board._frame_to_bars(df.tail(board.BARS_DEFAULT))}
    t2 = copy.deepcopy(t1)
    board._ma_curves(t1, df)
    board._ma_curves(t2, df, specs=board.MA_SPECS)
    assert json.dumps(t1, sort_keys=True) == json.dumps(t2, sort_keys=True)
    t3 = {"bars": board._frame_to_bars(df.tail(board.BARS_DEFAULT))}
    board._ma_curves(t3, df, specs=QR.TILE_MA_SPECS)
    board._ma_curves(t3, df, specs=QR.TILE_MA_SPECS)                      # already on this tile -> no double
    assert [c["tone"] for c in t3["curves"]] == ["sma10", "sma20", "sma50"]


# ---------------------------------------------------------------------------
# guards
# ---------------------------------------------------------------------------
def test_guard_writer_names_the_shared_parse_once_and_the_tab_never():
    root = Path(QSC.__file__).resolve().parent
    assert (root / "qulla_scan.py").read_text().count("load_latest_shared") == 1
    assert "load_latest_shared" not in (root / "qulla_tab.py").read_text()
    assert "qulla_store" not in (root / "qulla_tab.py").read_text()


def test_guard_no_banned_word_in_the_writer():
    src = (Path(QSC.__file__)).read_text().lower()
    assert BANNED not in src
