"""Synthetic world for the 🅿️ tag study tests (2026-12-13). Hermetic: no Mongo, no network — a tiny in-memory
collection matcher, a fake `ee_data` module (RO / store_ro / sessions / rows / ro_loader) and fake fetchers.
Not a test module (no `test_` prefix); imported by tests/test_ptag_*_2026_12_13.py."""
from __future__ import annotations

import contextlib
import sys
import types
from datetime import date, datetime, time as dtime, timedelta, timezone

import numpy as np
import pandas as pd

from catalysts.medical import reaction as RX
from chart_maps.gajjala import ledger as L

UTC = timezone.utc
ET = L.ET


def _match(doc, q) -> bool:
    for k, v in (q or {}).items():
        if k == "$or":
            if not any(_match(doc, x) for x in v):
                return False
            continue
        cur = doc
        for part in k.split("."):
            cur = cur.get(part) if isinstance(cur, dict) else None
        if isinstance(v, dict) and "$in" in v:
            if cur not in v["$in"]:
                return False
        elif cur != v:
            return False
    return True


class Coll:
    def __init__(self, docs=None, name="c"):
        self.docs, self.name = list(docs or []), name

    def find(self, q=None, proj=None):
        return [dict(d) for d in self.docs if _match(d, q)]

    def find_one(self, q=None, proj=None):
        for d in self.docs:
            if _match(d, q):
                return dict(d)
        return None

    def count_documents(self, q=None):
        return len(self.find(q))

    def distinct(self, key, q=None):
        return sorted({d.get(key) for d in self.find(q)} - {None})


class DB(dict):
    def __missing__(self, k):
        c = Coll(name=k)
        self[k] = c
        return c


def sessions_from(first: date, n: int) -> list:
    d = first if RX.is_market_day(first) else RX.next_market_day(first)
    out = []
    while len(out) < n:
        out.append(d)
        d = RX.next_market_day(d)
    return out


def et(d: date, hh: int, mm: int) -> datetime:
    return datetime.combine(d, dtime(hh, mm), tzinfo=ET).astimezone(UTC)


def minute_bars(d: date, px: float, pm_vol_total: float, rng, *, fade: float = 0.0) -> list:
    """Bars as intraday_cache rows: 5 premarket minutes, 10 RTH minutes from 09:30, 10 more from 10:00, 2 AH."""
    rows = []
    times = ([(4 + i, 0) for i in range(5)] + [(9, 30 + i) for i in range(10)] + [(10, i) for i in range(10)]
             + [(16, 5), (16, 6)])
    p = px
    for hh, mm in times:
        t = et(d, hh, mm)
        sess = "premarket" if (hh, mm) < (9, 30) else ("rth" if (hh, mm) < (16, 0) else "afterhours")
        step = float(rng.normal(0, 0.01)) - fade
        o, c = p, p * (1 + step)
        h, lo = max(o, c) * 1.01, min(o, c) * 0.99
        v = pm_vol_total / 5 if sess == "premarket" else 1000.0
        rows.append({"ts_utc": t.replace(tzinfo=None).isoformat(), "open": o, "high": h, "low": lo, "close": c,
                     "volume": v, "session": sess})
        p = c
    return rows


def world(*, n_sess: int = 40, n_names: int = 12, seed: int = 7, missing_every: int = 9):
    """A namespace (db, ee, sess, daily, splits, store, bars, names, rows, ledger, floats). Name i is ≥ 25% of float on the days where
    (day + i) % n_names == 0 — never twice inside a 10-session window, so the count cells hold no label-1 arm."""
    rng = np.random.default_rng(seed)
    sess = sessions_from(date(2026, 10, 15), n_sess)
    names = [f"S{i:02d}" for i in range(n_names)]
    pots, ledger, intraday, rows, all_bars = [], [], [], [], {}
    floats = {s: 1_000_000.0 * (1 + i) for i, s in enumerate(names)}
    for di, d in enumerate(sess):
        for i, s in enumerate(names):
            hi = (di + i) % n_names == 0
            pm = floats[s] * (0.4 if hi else 0.01)
            seen = et(d, 8, 0)
            pots.append({"_id": f"{d}|{s}|bf", "date": d.isoformat(), "symbol": s, "setup": "bf",
                         "first_seen": seen.replace(tzinfo=None), "first_tells": {"float_shares": floats[s]}})
            bars = minute_bars(d, 2.0 + i * 0.1, pm, rng)
            all_bars[(s, d.isoformat())] = bars
            if not (missing_every and (di * n_names + i) % missing_every == 0 and di > 0):
                intraday.append({"symbol": s, "date": d.isoformat(), "bars": bars,
                                 "cached_at": datetime.combine(d + timedelta(days=1), dtime(9, 0))})
            at = et(d, 10, 0)
            trig = bars[15]["open"] * 1.001
            stop = trig * 0.95
            rid = L.ledger_id(d.isoformat(), s, "bf", "potential")
            win = rng.random() < 0.5
            fill = trig
            tgt = fill + (trig - stop)
            same = {"horizon": "same", "entry": "filled", "fill_px": fill, "fill_t": et(d, 10, 1).isoformat(),
                    "outcome": "win" if win else "loss", "target_px": tgt, "close_pct": float(rng.normal(0, 3)),
                    "reason": "target" if win else "stop", "best_pct": 5.0}
            rows.append({"id": rid, "date": d.isoformat(), "symbol": s, "setup": "bf", "kind": "potential",
                         "line": "live", "at_utc": at, "rang": "rth", "trigger": trig, "stop": stop,
                         "r_pct": 5.0, "thin": False, "plan": "ok"})
            ledger.append({"_id": rid, "date": d.isoformat(), "same": same, "next": dict(same, horizon="next")})
    db = DB()
    db["intraday_cache"] = Coll(intraday, "intraday_cache")
    db["gajjala_watch_runtrack"] = Coll([{"symbol": names[0], "run_day": sess[5].isoformat(), "listed": True,
                                         "window": [x.isoformat() for x in sess[5:15]],
                                         "tracked_through": sess[14].isoformat()}], "gajjala_watch_runtrack")
    db["gajjala_tape_tags"] = Coll([{"symbol": s, "session": sess[-1].isoformat(),
                                     "pm": {"pct": 1.0, "volume": 10000.0}} for s in names], "gajjala_tape_tags")
    db["shares_cache"] = Coll([{"_id": s, "float_shares": floats[s]} for s in names], "shares_cache")
    db["push_history"] = Coll([], "push_history")
    store = types.SimpleNamespace(pots=pots, ledger=ledger)
    store.potentials = lambda d: [p for p in pots if p["date"] == L._as_date(d).isoformat()]
    store.ledger_docs = lambda ss: list(ledger)
    ee = fake_ee(db, sess, rows, ledger)
    daily = {s: daily_frame(sess, 2.0 + i * 0.1, rng) for i, s in enumerate(names)}
    splits = {s: [] for s in names}
    db["_store"] = store
    return types.SimpleNamespace(db=db, ee=ee, sess=sess, daily=daily, splits=splits, store=store, bars=all_bars,
                                 names=names, rows=rows, ledger=ledger, floats=floats)


def daily_frame(sess: list, px: float, rng) -> pd.DataFrame:
    days = list(sess)
    d = days[-1]
    for _ in range(12):
        d = RX.next_market_day(d)
        days.append(d)
    idx = pd.DatetimeIndex([pd.Timestamp(datetime.combine(x, dtime(12, 0))) for x in days])
    c = px * np.cumprod(1 + rng.normal(0, 0.03, len(days)))
    o = c * (1 + rng.normal(0, 0.01, len(days)))
    return pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.02, "low": np.minimum(o, c) * 0.98, "close": c,
                         "volume": np.full(len(days), 1e6)}, index=idx)


def fake_ee(db, sess, rows, ledger):
    from daytrading import data as DT
    m = types.ModuleType("ee_data")

    class RO:
        def __init__(self, coll):
            self._c = coll

        def __getattr__(self, name):
            if name in ("find", "find_one", "count_documents", "distinct"):
                return getattr(self._c, name)
            raise RuntimeError(f"write {name}")

    by_id = {d["_id"]: d for d in ledger}

    def store_ro(_db):
        return _db["_store"]

    def sessions(_store):
        return list(sess)

    def rows_(_store, _sess, ldocs):
        out = []
        for r in rows:
            r = dict(r)
            r["ledger_doc"] = by_id.get(r["id"])
            out.append(r)
        return out, {"shadow": 0}

    @contextlib.contextmanager
    def ro_loader(_db):
        orig, origf = DT._get_mongo_coll, DT._fetch_massive_minute
        DT._get_mongo_coll = lambda: RO(_db["intraday_cache"])

        def _forbid(*a, **k):
            raise RuntimeError("fetch")
        DT._fetch_massive_minute = _forbid
        try:
            yield
        finally:
            DT._get_mongo_coll, DT._fetch_massive_minute = orig, origf

    m.RO, m.store_ro, m.sessions, m.rows, m.ro_loader = RO, store_ro, sessions, rows_, ro_loader
    return m


HEAD = "fx0head1"                                              # what the chain passes as -e PTAG_HEAD


def install(w, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "ee_data", w.ee)
    monkeypatch.setenv("PTAG_HEAD", HEAD)


def fake_minutes(db_intraday_rows: dict):
    """fetch(sym, d, d) → the loader frame for a missing day (the 'fill' stage's fake)."""
    def fetch(sym, d1, d2):
        bars = db_intraday_rows.get((sym, d1.isoformat()))
        if not bars:
            return None
        df = pd.DataFrame(bars)
        df["ts_utc"] = pd.to_datetime(df["ts_utc"])
        return df.set_index("ts_utc")
    return fetch


class NoPacer:
    def wait(self):
        return None
