"""🚦 QQQ flow read — the engine (spec qqqflow rev 2, 2026-12-07, §3.3–§3.5, §3.9).

Ajay 2026-12-07: "today is it going to be bullish toward to qqq or bearish? bake this automation please" — then "But
QQQ is based on tech you need to look at major AI and Chip and tech related to stocks to constitute that".

Hermetic: an autouse fixture REPLACES `tape.fetch_trades`, `quotes.fetch_quotes`, `daytrading.data._fetch_massive_minute`
and `qqq_basket.basket_for` with refusers that raise a BaseException (so no `except Exception` can swallow a live call);
`orderflow.qqq_basket` / `orderflow.qqq_flow_ledger` are stubbed through `sys.modules`; Mongo is an in-memory fake
patched onto `qqq_flow._coll`. Each test installs the fakes it needs. NEGATIVES marked.
"""
from __future__ import annotations

import copy
import inspect
import json
import math
import random
import sys
import types
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

import orderflow
from daytrading import data as DD
from orderflow import darkpool
from orderflow import quotes as Q
from orderflow import qqq_flow as QF
from orderflow import tape as TP

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 7)            # a Monday, market day
FRI = date(2026, 12, 4)
HALF = date(2026, 12, 24)
BACKEND = Path(__file__).resolve().parents[1]


class Refused(BaseException):
    """BaseException ON PURPOSE: the engine's `except Exception` must never swallow a live call in a test."""


def _refuser(name):
    def f(*a, **k):
        raise Refused(f"{name} is refused in this test file — install a fake")
    return f


# ── in-memory Mongo ──────────────────────────────────────────────────────────
class _Res:
    def __init__(self, matched=0, upserted_id=None, deleted=0):
        self.matched_count = matched
        self.modified_count = matched
        self.upserted_id = upserted_id
        self.deleted_count = deleted


def _get(doc, path):
    cur = doc
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def _put(doc, path, value, inc=False):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = (cur.get(parts[-1]) or 0) + value if inc else value


class FakeColl:
    def __init__(self):
        self.docs = {}

    def _match(self, doc, flt):
        for k, v in flt.items():
            val = _get(doc, k)
            if isinstance(v, dict) and v and all(str(x).startswith("$") for x in v):
                for op, arg in v.items():
                    if op == "$in" and val not in arg:
                        return False
                    if op == "$lte" and not (val is not None and val <= arg):
                        return False
            elif val != v:
                return False
        return True

    def find_one(self, flt, sort=None):
        hits = [d for d in self.docs.values() if self._match(d, flt)]
        for key, direction in reversed(sort or []):
            hits.sort(key=lambda d: str(_get(d, key)), reverse=direction < 0)
        return copy.deepcopy(hits[0]) if hits else None

    def find(self, flt):
        return [copy.deepcopy(d) for d in self.docs.values() if self._match(d, flt)]

    def update_one(self, flt, upd, upsert=False):
        for d in self.docs.values():
            if self._match(d, flt):
                for k, v in (upd.get("$set") or {}).items():
                    _put(d, k, v)
                for k, v in (upd.get("$inc") or {}).items():
                    _put(d, k, v, inc=True)
                return _Res(matched=1)
        if upsert:
            d = {"_id": flt["_id"]}
            for part in ("$setOnInsert", "$set"):
                for k, v in (upd.get(part) or {}).items():
                    _put(d, k, copy.deepcopy(v))
            for k, v in (upd.get("$inc") or {}).items():
                _put(d, k, v, inc=True)
            self.docs[d["_id"]] = d
            return _Res(upserted_id=d["_id"])
        return _Res()

    def insert_one(self, doc):
        from pymongo.errors import DuplicateKeyError
        if doc["_id"] in self.docs:
            raise DuplicateKeyError("dup")
        self.docs[doc["_id"]] = copy.deepcopy(doc)

    def delete_many(self, flt):
        ids = [k for k, d in self.docs.items() if self._match(d, flt)]
        for k in ids:
            del self.docs[k]
        return _Res(deleted=len(ids))

    def create_index(self, *a, **k):
        return None


# ── synthetic tapes ──────────────────────────────────────────────────────────
def et(d, h, m, s=0.0):
    return pd.Timestamp(datetime(d.year, d.month, d.day, h, m, tzinfo=ET)) + pd.Timedelta(seconds=s)


def tframe(rows):
    """rows: [(ts_et, price, size[, kind])] → the fetch_trades shape (ts_utc UTC index, price, size, kind)."""
    idx = pd.DatetimeIndex([pd.Timestamp(r[0]).tz_convert("UTC") for r in rows], name="ts_utc")
    df = pd.DataFrame({"price": [float(r[1]) for r in rows], "size": [r[2] for r in rows],
                       "kind": [r[3] if len(r) > 3 else "regular" for r in rows]}, index=idx)
    return df.sort_index()


def qframe(rows):
    idx = pd.DatetimeIndex([pd.Timestamp(r[0]).tz_convert("UTC") for r in rows], name="ts_utc")
    return pd.DataFrame({"bid": [r[1] for r in rows], "ask": [r[2] for r in rows]}, index=idx).sort_index()


def day_tape(d, seed, base=100.0, every_s=420):
    rng = random.Random(seed)
    t, stop, px, rows = et(d, 4, 1), et(d, 19, 59), base, []
    while t < stop:
        px = round(px + rng.choice([-0.02, 0.0, 0.01, 0.02]), 2)
        rows.append((t, px, rng.choice([100, 200, 300, 12_000])))
        t = t + pd.Timedelta(seconds=every_s + rng.randint(0, 90))
    return tframe(rows)


def day_quotes(d, base=100.0):
    rows, t = [], et(d, 9, 29)
    while t < et(d, 16, 0):
        rows.append((t, base - 0.5, base + 0.5))
        t = t + pd.Timedelta(seconds=20)
    return qframe(rows)


# ── basket ───────────────────────────────────────────────────────────────────
GROUP_SHOW = ("platforms", "chips", "tech")
GROUP_LABELS = {"platforms": "🧠 AI / platforms", "chips": "🔌 Chips", "tech": "💻 Other tech"}


def toy_basket(names=(("NVDA", "chips", 6.0), ("MSFT", "platforms", 5.0), ("CSCO", "tech", 2.0)), **over):
    cov = sum(w for _, _, w in names)
    groups = {}
    for s, g, w in names:
        groups.setdefault(g, {"label": GROUP_LABELS[g], "symbols": [], "weight_pct": 0.0})
        groups[g]["symbols"].append(s)
        groups[g]["weight_pct"] += w
    b = {"as_of": "2026-12-04", "source": "live", "note": None, "fresh": True, "lookahead": False,
         "sessions_old": 0, "n": len(names),
         "names": [{"symbol": s, "group": g, "weight_pct": w, "w": w / cov} for s, g, w in names],
         "groups": groups, "covered_weight_pct": cov, "left_out": [],
         "text": f"weights: Invesco QQQ holdings as of 12-04 · {len(names)} names = {cov:.1f}% of QQQ"}
    b.update(over)
    return b


# ── autouse refusers + neighbour stubs ───────────────────────────────────────
@pytest.fixture(autouse=True)
def _refuse(monkeypatch):
    monkeypatch.setattr(TP, "fetch_trades", _refuser("tape.fetch_trades"))
    monkeypatch.setattr(Q, "fetch_quotes", _refuser("quotes.fetch_quotes"))
    monkeypatch.setattr(DD, "_fetch_massive_minute", _refuser("daytrading.data._fetch_massive_minute"))
    qb = types.ModuleType("orderflow.qqq_basket")
    qb.INDEX_SYMBOL = "QQQ"
    qb.GROUP_SHOW = GROUP_SHOW
    qb.GROUP_LABELS = GROUP_LABELS
    qb.basket_for = _refuser("qqq_basket.basket_for")
    ql = types.ModuleType("orderflow.qqq_flow_ledger")
    ql.write_slots = lambda *a, **k: []
    monkeypatch.setitem(sys.modules, "orderflow.qqq_basket", qb)
    monkeypatch.setitem(sys.modules, "orderflow.qqq_flow_ledger", ql)
    monkeypatch.setattr(orderflow, "qqq_basket", qb, raising=False)
    monkeypatch.setattr(orderflow, "qqq_flow_ledger", ql, raising=False)
    monkeypatch.setattr(QF, "_COLL_CACHE", [])
    return qb, ql


class Env:
    def __init__(self):
        self.coll = FakeColl()
        self.trades = {}
        self.quotes = {}
        self.calls = []
        self.fail = set()
        self.truncate = {}
        self.failed_flag = False
        self.basket = toy_basket()
        self.basket_calls = []
        self.ledger_calls = []
        self.ledger_raise = None
        self.hook = None

    def docs(self, source="live"):
        return {k: v for k, v in self.coll.docs.items() if v.get("source") == source}


@pytest.fixture
def env(monkeypatch, _refuse):
    qb, ql = _refuse
    e = Env()
    monkeypatch.setattr(QF, "_coll", lambda: e.coll)

    def basket_for(day, *, allow_fetch=True, today=None):
        e.basket_calls.append({"day": day, "allow_fetch": allow_fetch})
        return copy.deepcopy(e.basket)
    qb.basket_for = basket_for

    def write_slots(day, now, basket, states, *, source="live", build=None):
        e.ledger_calls.append({"day": day, "source": source})
        if e.ledger_raise:
            raise e.ledger_raise
        return []
    ql.write_slots = write_slots

    def fake_trades(symbol, day, *, max_429=None, start_hm=None, end_hm=None, edges=None):
        e.calls.append(("trades", symbol, tuple(start_hm), tuple(end_hm), tuple(edges or ())))
        e.failed_flag = False
        if e.hook:
            e.hook(symbol, day, start_hm, end_hm)
        if symbol in e.fail:
            e.failed_flag = True
            return None
        df = e.trades.get(symbol)
        if df is None:
            return None
        lo, hi = et(day, *start_hm), et(day, *end_hm)
        part = df[(df.index >= lo) & (df.index < hi)].copy()
        if not len(part):
            return None
        mode = e.truncate.get(symbol)
        fine = len(edges or ()) == QF._min(end_hm) - QF._min(start_hm) - 1
        part.attrs["truncated"] = mode == "always" or (mode == "coarse" and not fine)
        return part

    def fake_quotes(symbol, day, max_pages=Q.MAX_QUOTE_PAGES, *, start_hm=None, end_hm=None, edges=None,
                    max_429=None):
        e.calls.append(("quotes", symbol, tuple(start_hm), tuple(end_hm), tuple(edges or ())))
        df = e.quotes.get(symbol)
        if df is None:
            return None
        lo, hi = et(day, *start_hm), et(day, *end_hm)
        part = df[(df.index >= lo) & (df.index < hi)].copy()
        if not len(part):
            return None
        part.attrs["truncated"] = False
        part.attrs["covered"] = [(lo.tz_convert("UTC"), hi.tz_convert("UTC"))]
        return part

    def fake_daily(symbol, frm, to, cb=None, *, multiplier=1, timespan="minute", adjusted=True):
        e.calls.append(("daily", symbol, frm, to, timespan))
        t = pd.Timestamp(datetime(frm.year, frm.month, frm.day, tzinfo=ET)).tz_convert("UTC").tz_localize(None)
        return pd.DataFrame({"open": [99.0], "close": [100.0]}, index=pd.DatetimeIndex([t], name="ts_utc"))

    monkeypatch.setattr(TP, "fetch_trades", fake_trades)
    monkeypatch.setattr(TP, "last_fetch_failed", lambda: e.failed_flag)
    monkeypatch.setattr(TP, "last_fetch_fault", lambda: None)
    monkeypatch.setattr(Q, "fetch_quotes", fake_quotes)
    monkeypatch.setattr(DD, "_fetch_massive_minute", fake_daily)
    return e


def seed_day(e, d=DAY, symbols=("QQQ", "NVDA", "MSFT", "CSCO")):
    for i, s in enumerate(symbols):
        e.trades[s] = day_tape(d, seed=i + 1)
        e.quotes[s] = day_quotes(d)


def at(d, h, m, s=0):
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=ET)


def trade_calls(e, symbol=None):
    return [c for c in e.calls if c[0] == "trades" and (symbol is None or c[1] == symbol)]


# ── state docs by hand (for the pure read) ───────────────────────────────────
def bk(bs, ss, zs=0, n=10, px=100.0, vs=None, pv=None, qn=0, qu=0, **extra):
    vs = bs + ss + zs if vs is None else vs
    pv = vs * px if pv is None else pv
    row = {"bs": bs, "ss": ss, "zs": zs, "bu": bs * px, "su": ss * px, "zu": zs * px, "n": n, "qn": qn, "qq": qn - qu,
           "qm": 0, "qu": qu, "vs": vs, "pv": pv, "kn": 0, "kbu": 0, "ksu": 0, "kzu": 0, "px": px}
    row.update(extra)
    return row


def sdoc(sym, cursor="10:00", buckets=None, prev_close=None, day=DAY):
    return {"_id": QF.state_id(day, sym), "day": day.isoformat(), "symbol": sym, "source": "live",
            "cursor": cursor, "carry": None, "prev_close": prev_close, "fails": {"n": 0},
            "b": buckets if buckets is not None else {"0955": bk(60, 40)}}


def marker(d, target, finished_et, **kw):
    return {"_id": QF.marker_id(d), "kind": "pass", "day": d.isoformat(), "source": "live", "target": target,
            "finished_at": finished_et.astimezone(timezone.utc).replace(tzinfo=None), **kw}


def read_at(now, mk, states=None, basket=None):
    basket = basket or toy_basket()
    last = QF._key(QF._min(mk["target"]) - QF.BUCKET_SEC // 60)
    states = states if states is not None else {
        s: sdoc(s, cursor=mk["target"], day=QF._as_date(mk["day"]), buckets={last: bk(60, 40)})
        for s in ("QQQ", "NVDA", "MSFT", "CSCO")}
    return QF.build_read(mk["day"], mk["target"], basket, states, now=now, view=QF.view_for(now, mk))


# ═════════════════════════════════════════════════════════════════════════════
# tick carry [C13]
# ═════════════════════════════════════════════════════════════════════════════
TAPE = [10.0, 10.0, 10.01, 10.01, 10.01, 10.0, 10.0, 10.0, 10.02, 10.02, 9.99, 9.99, 9.99, 10.0]


def _by_hops(prices, cuts, with_carry=True):
    out, carry, prev = [], None, 0
    for c in list(cuts) + [len(prices)]:
        hop = prices[prev:c]
        sides = QF.tick_sides_carry(hop, carry if with_carry else None)
        carry = QF.next_carry(hop, sides, carry)
        out += sides
        prev = c
    return out


@pytest.mark.parametrize("cuts", [(3,), (4, 7), (6, 7, 11), (1, 2, 3, 12), (5, 6, 12, 13)])
def test_tick_carry_equals_the_whole_tape(cuts):
    """incl. cuts inside the zero-tick runs (3, 4, 6, 7, 11, 12) and hops of one print."""
    assert _by_hops(TAPE, cuts) == TP.tick_rule_sides(TAPE)


@pytest.mark.parametrize("cuts", [(3,), (4, 7), (6, 7, 11), (1, 2, 3, 12), (5, 6, 12, 13)])
def test_NEGATIVE_without_the_carry_the_hops_differ(cuts):
    assert _by_hops(TAPE, cuts, with_carry=False) != TP.tick_rule_sides(TAPE)


def test_an_empty_hop_keeps_the_carry():
    c = {"px": 10.0, "dir": -1}
    assert QF.next_carry([], [], c) == c
    assert QF.next_carry([], [], None) is None
    assert QF.next_carry([10.0, 10.0], [0, 0], {"px": 10.0, "dir": 1}) == {"px": 10.0, "dir": 1}


def test_NEGATIVE_the_module_has_no_tick_loop_of_its_own(monkeypatch):
    assert "tape.tick_rule_sides(" in inspect.getsource(QF.tick_sides_carry)
    mod = inspect.getsource(QF)
    assert "last_dir" not in mod and "> prev:" not in mod and "== prev" not in mod, "no tick loop of its own"
    seen = []
    monkeypatch.setattr(TP, "tick_rule_sides", lambda prices: seen.append(list(prices)) or [7] * len(prices))
    assert QF.tick_sides_carry([1.0, 2.0], {"px": 5.0, "dir": 1}) == [7, 7]
    assert seen == [[4.0, 5.0, 1.0, 2.0]], "the carry goes in as a price prefix"


# ═════════════════════════════════════════════════════════════════════════════
# quote rule across hops, eligibility, blocks
# ═════════════════════════════════════════════════════════════════════════════
def _rth_trades():
    rows, px = [], 100.0
    rng = random.Random(7)
    t = et(DAY, 10, 0, 0.5)
    while t < et(DAY, 10, 15):
        px = round(px + rng.choice([-0.3, 0.0, 0.3]), 2)
        rows.append((t, px, 100))
        t = t + pd.Timedelta(seconds=13)
    return tframe(rows)


def _quotes_from(start):
    rng = random.Random(9)
    rows, t = [], start
    while t < et(DAY, 10, 15):
        m = 100.0 + rng.choice([-0.4, 0.0, 0.4])
        rows.append((t, round(m - 0.05, 2), round(m + 0.05, 2)))
        t = t + pd.Timedelta(seconds=7)
    return qframe(rows)


def _incremental(env, sym, hops):
    tot, carry = {}, None
    for a, b in hops:
        res = QF.pull_hop(sym, DAY, a, b)
        assert res["ok"]
        sums, carry = QF.side_and_sum(res["trades"], res["quotes"], carry, DAY)
        for k, row in sums.items():
            tot[k] = row
    return tot


def _whole_day(trades, quotes):
    flow = TP.split_by_kind(trades)["flow"]
    tick = TP.tick_rule_sides(flow["price"].tolist())
    qr = Q.quote_rule_sides(flow, quotes, fallback_sides=tick)
    return qr["sides"], flow


def test_quote_rule_across_hops_equals_the_whole_day_when_the_lookback_holds_a_quote(env):
    env.trades["NVDA"] = _rth_trades()
    env.quotes["NVDA"] = _quotes_from(et(DAY, 9, 59, 30))
    tot = _incremental(env, "NVDA", [((10, 0), (10, 5)), ((10, 5), (10, 10)), ((10, 10), (10, 15))])
    sides, flow = _whole_day(env.trades["NVDA"], env.quotes["NVDA"])
    sz = flow["size"].tolist()
    assert sum(r["bs"] for r in tot.values()) == sum(s for s, x in zip(sz, sides) if x > 0)
    assert sum(r["ss"] for r in tot.values()) == sum(s for s, x in zip(sz, sides) if x < 0)
    assert sum(r["qu"] for r in tot.values()) == 0
    qcalls = [c for c in env.calls if c[0] == "quotes"]
    assert qcalls[0][2:4] == ((9, 59), (10, 5)) and "10:00" in qcalls[0][4], "lookback minute is its own window"


def test_NEGATIVE_no_quote_in_the_lookback_tick_sides_those_prints_and_counts_them(env):
    env.trades["NVDA"] = _rth_trades()
    held_late = _quotes_from(et(DAY, 10, 2))
    env.quotes["NVDA"] = pd.concat([qframe([(et(DAY, 9, 55), 99.0, 101.0)]), held_late])
    res = QF.pull_hop("NVDA", DAY, (10, 0), (10, 5))
    sums, _ = QF.side_and_sum(res["trades"], res["quotes"], None, DAY)
    flow = env.trades["NVDA"]
    early = flow[flow.index < et(DAY, 10, 2)]
    assert sums["1000"]["qu"] == len(early) > 0, "never sided against the 09:55 quote the hop does not hold"
    tick = TP.tick_rule_sides(flow["price"].tolist())[:len(early)]
    early_buy = sum(s for s, x in zip(early["size"], tick) if x > 0)
    late = flow[(flow.index >= et(DAY, 10, 2)) & (flow.index < et(DAY, 10, 5))]
    q = Q.quote_rule_sides(late, held_late)
    late_buy = sum(s for s, x in zip(late["size"], q["sides"]) if x > 0)
    assert sums["1000"]["bs"] == early_buy + late_buy


def test_NEGATIVE_auction_crosses_move_vwap_not_delta_and_busted_summary_move_nothing():
    rows = [(et(DAY, 15, 58), 100.0, 100), (et(DAY, 15, 58, 5), 100.1, 100),
            (et(DAY, 15, 59), 100.2, 5_000_000, "auction_close"),
            (et(DAY, 15, 59, 1), 500.0, 9_000_000, "busted"), (et(DAY, 15, 59, 2), 400.0, 7_000_000, "summary")]
    sums, _ = QF.side_and_sum(tframe(rows), None, None, DAY)
    b = sums["1555"]
    assert b["bs"] + b["ss"] + b["zs"] == 200 and b["n"] == 2
    assert b["vs"] == 5_000_200 and b["pv"] == pytest.approx(100 * 100 + 100.1 * 100 + 100.2 * 5_000_000)
    assert b["kn"] == 0, "an auction cross is never a sided block"


def test_blocks_count_once_signed_and_the_bar_is_the_house_constant():
    rows = [(et(DAY, 11, 0), 20.0, 100), (et(DAY, 11, 0, 1), 20.01, darkpool.BLOCK_MIN_SHARES),
            (et(DAY, 11, 0, 2), 1000.0, 200), (et(DAY, 11, 0, 3), 19.99, 9_999)]
    sums, _ = QF.side_and_sum(tframe(rows), None, None, DAY)
    b = sums["1100"]
    assert b["kn"] == 2
    assert b["kbu"] == pytest.approx(20.01 * darkpool.BLOCK_MIN_SHARES + 1000.0 * 200)
    assert 19.99 * 9_999 < darkpool.BLOCK_MIN_DOLLARS and 9_999 < darkpool.BLOCK_MIN_SHARES


def test_NEGATIVE_9999_shares_at_1999_is_not_a_block():
    sums, _ = QF.side_and_sum(tframe([(et(DAY, 11, 0), 19.99, 9_999)]), None, None, DAY)
    assert sums["1100"]["kn"] == 0


# ═════════════════════════════════════════════════════════════════════════════
# compare-and-set, the pass, the marker
# ═════════════════════════════════════════════════════════════════════════════
def test_NEGATIVE_the_same_hop_applied_twice_changes_nothing(env):
    QF._ensure_state(env.coll, DAY, "NVDA", "live")
    sums, carry = QF.side_and_sum(day_tape(DAY, 1)[:5], None, None, DAY)
    assert QF.apply_hop(DAY, "NVDA", "04:00", "04:30", sums, carry) is True
    before = copy.deepcopy(env.coll.docs)
    assert QF.apply_hop(DAY, "NVDA", "04:00", "04:30", sums, carry) is False
    for k in before:
        before[k].pop("updated_at", None)
    after = copy.deepcopy(env.coll.docs)
    for k in after:
        after[k].pop("updated_at", None)
    assert after == before


def _strip(docs):
    return {k: {kk: vv for kk, vv in v.items() if kk not in ("updated_at", "created_at")} for k, v in docs.items()
            if "|_pass" not in k}


def test_a_lost_compare_and_set_rereads_the_cursor_and_finishes_the_rest(env, monkeypatch):
    seed_day(env)
    r0 = QF.run_pass(now=at(DAY, 10, 2))
    ref = _strip(env.coll.docs)
    env.coll.docs.clear()
    env.calls.clear()
    fired = []

    def interfere(symbol, day, start_hm, end_hm):
        if symbol == "MSFT" and tuple(start_hm) == (4, 0) and not fired:
            fired.append(1)
            part = env.trades["MSFT"][env.trades["MSFT"].index < et(DAY, 4, 30)]
            sums, carry = QF.side_and_sum(part, None, None, DAY)
            assert QF.apply_hop(DAY, "MSFT", "04:00", "04:30", sums, carry)
    env.hook = interfere
    r = QF.run_pass(now=at(DAY, 10, 2))
    assert fired and r["ran"] and r["behind"] == [] and r0["behind"] == []
    assert _strip(env.coll.docs) == ref, "no double count, and the pass still finished MSFT"


def test_the_pass_writes_the_marker_last_with_target_finished_behind(env):
    seed_day(env)
    order = []
    real_finish = QF.finish_pass

    def spy(*a, **k):
        order.append("finish")
        return real_finish(*a, **k)
    import orderflow.qqq_flow as mod
    mod_apply = mod.apply_hop

    def spy_apply(*a, **k):
        order.append("apply")
        return mod_apply(*a, **k)
    mp = pytest.MonkeyPatch()
    mp.setattr(QF, "finish_pass", spy)
    mp.setattr(QF, "apply_hop", spy_apply)
    try:
        r = QF.run_pass(now=at(DAY, 10, 2))
    finally:
        mp.undo()
    assert order[-1] == "finish" and order.count("finish") == 1
    mk = env.coll.docs[QF.marker_id(DAY)]
    assert mk["target"] == "10:00" and mk["behind"] == [] and mk["finished_at"] is not None
    assert r["ran"] is True and r["target"] == "10:00" and r["hops"] == 4 * 12
    assert all(d["cursor"] == "10:00" for d in env.docs().values() if "|_pass" not in d["_id"])
    assert all(d["prev_close"] == 100.0 for d in env.docs().values() if "|_pass" not in d["_id"])


def test_THE_marker_test_the_read_moves_only_with_a_new_marker(env):
    seed_day(env)
    QF.run_pass(now=at(DAY, 10, 2))
    r1 = QF.latest_read(now=at(DAY, 10, 4))
    for sym in ("NVDA", "QQQ"):
        part = env.trades[sym][(env.trades[sym].index >= et(DAY, 10, 0)) & (env.trades[sym].index < et(DAY, 10, 5))]
        sums, carry = QF.side_and_sum(part, None, env.coll.docs[QF.state_id(DAY, sym)]["carry"], DAY)
        assert QF.apply_hop(DAY, sym, "10:00", "10:05", sums, carry)
    r2 = QF.latest_read(now=at(DAY, 10, 4, 40))
    strip = lambda r: {k: v for k, v in r.items() if k not in ("served_at", "refresh_s")}   # noqa: E731
    assert strip(r2) == strip(r1)
    assert r2["served_at"] != r1["served_at"]
    assert QF.finish_pass(DAY, "10:05", None, ["MSFT", "CSCO"], [], now=at(DAY, 10, 7)) is True
    r3 = QF.latest_read(now=at(DAY, 10, 8))
    assert r3["as_of"] == "10:05" and r3["names"] != r1["names"]
    assert {g["symbol"] for g in r3["names"] if g["state"] == "behind"} == {"MSFT", "CSCO"}


def test_NEGATIVE_a_late_older_pass_never_moves_the_marker_back(env):
    assert QF.finish_pass(DAY, "10:05", None, [], [], now=at(DAY, 10, 7)) is True
    assert QF.finish_pass(DAY, "10:00", None, ["X"], [], now=at(DAY, 10, 8)) is False
    mk = env.coll.docs[QF.marker_id(DAY)]
    assert mk["target"] == "10:05" and mk["behind"] == []
    assert QF.finish_pass(DAY, "10:10", None, [], [], now=at(DAY, 10, 12)) is True
    assert env.coll.docs[QF.marker_id(DAY)]["target"] == "10:10"


def test_NEGATIVE_a_pass_that_raises_midway_writes_no_marker(env, monkeypatch):
    seed_day(env)

    def boom(*a, **k):
        raise RuntimeError("mid-way")
    monkeypatch.setattr(QF, "side_and_sum", boom)
    with pytest.raises(RuntimeError):
        QF.run_pass(now=at(DAY, 10, 2))
    assert QF.marker_id(DAY) not in env.coll.docs


def test_NEGATIVE_a_ledger_fault_leaves_the_marker_and_ran_true(env):
    seed_day(env)
    env.ledger_raise = RuntimeError("ledger down")
    r = QF.run_pass(now=at(DAY, 10, 2))
    assert r["ran"] is True and QF.marker_id(DAY) in env.coll.docs
    assert env.ledger_calls == [{"day": DAY, "source": "live"}]


# ── replay [C1, C2] ──────────────────────────────────────────────────────────
def test_replay_runs_on_its_own_docs_from_0400_and_never_touches_live(env):
    seed_day(env)
    QF.run_pass(now=at(DAY, 10, 2))
    live_before = copy.deepcopy(env.docs("live"))
    env.calls.clear()
    env.basket_calls.clear()
    r = QF.run_pass(now=at(DAY, 20, 1), source="replay")
    assert r["ran"] and r["target"] == "20:00" and r["source"] == "replay"
    assert env.basket_calls == [{"day": DAY, "allow_fetch": False}], "a replay never fetches weights [C2]"
    for sym in ("QQQ", "NVDA", "MSFT", "CSCO"):
        hops = sorted((c[2], c[3]) for c in trade_calls(env, sym))
        assert hops[0][0] == (4, 0) and hops[-1][1] == (20, 0)
        assert all(a[1] == b[0] for a, b in zip(hops, hops[1:])), "every bucket from 04:00, contiguous"
        for c in trade_calls(env, sym):
            assert c[4] == QF.bucket_edges(c[2], c[3])
    assert env.docs("live") == live_before, "live docs deep-equal before and after"
    rep = env.docs("replay")
    assert QF.state_id(DAY, "NVDA", "replay") in rep and QF.marker_id(DAY, "replay") in rep
    assert all(k.endswith("|replay") for k in rep)
    assert env.ledger_calls[-1]["source"] == "replay"


def test_NEGATIVE_a_second_replay_replaces_never_doubles(env):
    seed_day(env)
    QF.run_pass(now=at(DAY, 20, 1), source="replay")
    first = _strip(env.docs("replay"))
    QF.run_pass(now=at(DAY, 20, 1), source="replay")
    assert _strip(env.docs("replay")) == first


def test_NEGATIVE_reset_replay_deletes_no_live_doc(env):
    seed_day(env)
    QF.run_pass(now=at(DAY, 10, 2))
    QF.run_pass(now=at(DAY, 20, 1), source="replay")
    live = copy.deepcopy(env.docs("live"))
    n_rep = len(env.docs("replay"))
    assert QF.reset_replay(DAY) == n_rep > 0
    assert env.docs("live") == live and env.docs("replay") == {}


def test_NEGATIVE_a_replay_needs_a_clock(env, monkeypatch):
    from market_hours import gate
    monkeypatch.delenv(gate.OVERRIDE_ENV, raising=False)
    monkeypatch.setattr(QF, "_now_et", lambda: at(DAY, 20, 1))
    assert QF.run_pass(source="replay") == {"ran": False, "reason": "replay needs a clock"}
    assert env.calls == []


@pytest.mark.parametrize("closed_day, why", [
    (date(2026, 12, 12), "weekend"),
    (date(2026, 12, 25), "holiday 2026-12-25"),
])
def test_NEGATIVE_a_clockless_replay_on_a_closed_day_stops_at_the_gate(env, monkeypatch, closed_day, why):
    from market_hours import gate
    monkeypatch.delenv(gate.OVERRIDE_ENV, raising=False)
    monkeypatch.setattr(QF, "_now_et", lambda: at(closed_day, 20, 1))
    assert QF.run_pass(source="replay") == {"ran": False, "reason": why}
    assert env.calls == []


def test_ids_never_share_a_doc():
    assert QF.state_id(DAY, "nvda") == "2026-12-07|NVDA"
    assert QF.state_id(DAY, "NVDA", "replay") == "2026-12-07|NVDA|replay"
    assert QF.marker_id(DAY) == "2026-12-07|_pass" and QF.marker_id(DAY, "replay") == "2026-12-07|_pass|replay"


# ── failures, truncation, deadline, gates ────────────────────────────────────
def test_NEGATIVE_a_failed_pull_keeps_the_cursor_and_the_read_says_so(env):
    seed_day(env)
    env.fail = {"CSCO"}
    r = QF.run_pass(now=at(DAY, 10, 2))
    doc = env.coll.docs[QF.state_id(DAY, "CSCO")]
    assert doc["cursor"] == "04:00" and doc["fails"]["n"] == 1 and doc["fails"]["last_why"] == "fetch_failed"
    assert r["behind"] == ["CSCO"] and r["failed"] == ["CSCO"]
    assert len(trade_calls(env, "CSCO")) == 1, "a failed name is not retried inside the same pass"
    rd = QF.latest_read(now=at(DAY, 10, 4))
    row = next(x for x in rd["names"] if x["symbol"] == "CSCO")
    assert row["state"] == "behind" and row["behind_s"] == (600 - 240) * 60
    assert rd["basket"]["n_ok"] == 2 and rd["basket"]["weight_ok_pct"] == 11.0
    assert "CSCO" in rd["gaps"]["text"] and rd["gaps"]["n_behind"] == 1
    assert rd["gaps"]["max_behind_s"] == (600 - 240) * 60


def test_a_truncated_pull_is_repulled_once_in_minute_windows(env):
    seed_day(env)
    env.truncate = {"NVDA": "coarse"}
    r = QF.run_pass(now=at(DAY, 10, 2))
    calls = trade_calls(env, "NVDA")
    assert r["retried"] == 12 and len(calls) == 24
    assert calls[1][4] == QF.minute_edges(calls[1][2], calls[1][3]) and len(calls[1][4]) == 29
    assert env.coll.docs[QF.state_id(DAY, "NVDA")]["cursor"] == "10:00"


def test_NEGATIVE_still_truncated_fails_and_the_next_pass_goes_straight_to_fine(env):
    seed_day(env)
    env.truncate = {"NVDA": "always"}
    QF.run_pass(now=at(DAY, 10, 2))
    doc = env.coll.docs[QF.state_id(DAY, "NVDA")]
    assert doc["cursor"] == "04:00" and doc["fails"]["last_why"] == "truncated"
    assert len(trade_calls(env, "NVDA")) == 2
    env.calls.clear()
    QF.run_pass(now=at(DAY, 10, 7))
    calls = trade_calls(env, "NVDA")
    assert len(calls) == 1, "one pull, not two"
    assert calls[0][4] == QF.minute_edges(calls[0][2], calls[0][3])


def test_deadline_no_new_hop_past_START_BY_SEC_and_the_marker_lists_the_rest(env, monkeypatch):
    seed_day(env)
    clock = {"t": 1000.0}
    monkeypatch.setattr(QF, "_mono", lambda: clock["t"])
    hook_calls = []

    def tick(*a):
        hook_calls.append(1)
        clock["t"] += 60.0
    env.hook = tick
    r = QF.run_pass(now=at(DAY, 10, 2), started=1000.0)
    assert len(hook_calls) == 4, "hops start at t=0,60,120,180; the 5th would start past START_BY_SEC"
    assert r["ran"] and len(r["behind"]) == 4
    mk = env.coll.docs[QF.marker_id(DAY)]
    assert sorted(mk["behind"]) == sorted(["QQQ", "NVDA", "MSFT", "CSCO"])
    assert not [c for c in env.calls if c[0] == "daily"], "no prev-close pull past the deadline"
    clock["t"] = 5000.0
    r2 = QF.run_pass(now=at(DAY, 10, 2), started=5000.0, final=True)
    assert r2["behind"] == []


def test_NEGATIVE_a_late_start_never_runs(env, monkeypatch):
    monkeypatch.setattr(QF, "_mono", lambda: 1000.0)
    r = QF.run_pass(now=at(DAY, 10, 2), started=1000.0 - QF.START_BY_SEC - 1)
    assert r == {"ran": False, "reason": "late start"} and env.calls == []


def test_NEGATIVE_a_holiday_never_fetches():
    r = QF.run_pass(now=at(date(2026, 12, 25), 10, 2))
    assert r["ran"] is False and "holiday" in r["reason"]


def test_NEGATIVE_no_mongo_returns_before_the_basket_and_any_fetcher(monkeypatch):
    """The real `_coll` under the hermetic conftest (MongoClient refused) — and every outside call is a refuser."""
    r = QF.run_pass(now=at(DAY, 10, 2))
    assert r == {"ran": False, "reason": "no mongo"}
    monkeypatch.setattr(QF, "_coll", lambda: None)
    assert QF.run_pass(now=at(DAY, 10, 2)) == {"ran": False, "reason": "no mongo"}


def test_NEGATIVE_a_dry_run_never_runs(env):
    assert QF.run_pass(now=at(DAY, 10, 2), dry_run=True) == {"ran": False, "reason": "dry_run"}
    assert env.calls == [] and env.basket_calls == []


def test_half_day_nbbo_ends_at_1300_and_later_prints_are_tick_sided(env):
    env.trades["NVDA"] = tframe([(et(HALF, 12, 50), 100.0, 100), (et(HALF, 12, 55), 100.6, 100),
                                 (et(HALF, 13, 5), 100.7, 100), (et(HALF, 13, 6), 100.8, 100)])
    env.quotes["NVDA"] = qframe([(et(HALF, 12, 49), 99.5, 100.5)])
    res = QF.pull_hop("NVDA", HALF, (12, 45), (13, 15))
    q = [c for c in env.calls if c[0] == "quotes"]
    assert len(q) == 1 and q[0][3] == (13, 0)
    sums, _ = QF.side_and_sum(res["trades"], res["quotes"], None, HALF)
    assert sums["1305"]["qn"] == 0 and sums["1250"]["qn"] == 1 and sums["1255"]["qn"] == 1
    env.calls.clear()
    QF.pull_hop("NVDA", HALF, (13, 0), (13, 30))
    assert not [c for c in env.calls if c[0] == "quotes"]


def test_premarket_pass_pulls_no_nbbo_and_reads_tick(env):
    seed_day(env)
    r = QF.run_pass(now=at(DAY, 9, 2))
    assert r["target"] == "09:00"
    assert not [c for c in env.calls if c[0] == "quotes"]
    rd = QF.latest_read(now=at(DAY, 9, 3))
    assert all(x["method"] == "tick" and x["coverage_pct"] is None for x in rd["names"] if x["state"] == "ok")
    assert rd["session"] == "premarket"


def test_NEGATIVE_a_nan_price_fails_the_hop_and_writes_nothing(env):
    seed_day(env)
    bad = env.trades["MSFT"].copy()
    bad.iloc[2, bad.columns.get_loc("price")] = float("nan")
    env.trades["MSFT"] = bad
    with pytest.raises(ValueError):
        QF.side_and_sum(bad, None, None, DAY)
    QF.run_pass(now=at(DAY, 10, 2))
    doc = env.coll.docs[QF.state_id(DAY, "MSFT")]
    assert doc["cursor"] == "04:00" and doc["b"] == {} and doc["fails"]["last_why"] == "non_finite"


def test_target_and_edges():
    assert QF.target_hm(at(DAY, 10, 2)) == (10, 0)
    assert QF.target_hm(at(DAY, 10, 0, 29)) == (9, 55)
    assert QF.target_hm(at(DAY, 10, 0, 30)) == (10, 0)
    assert QF.target_hm(at(DAY, 3, 0)) == (4, 0) and QF.target_hm(at(DAY, 21, 0)) == (20, 0)
    assert QF.bucket_edges((10, 0), (10, 15)) == ("10:05", "10:10")
    assert QF.minute_edges((10, 0), (10, 3)) == ("10:01", "10:02")
    assert QF.symbols_for(toy_basket()) == ["QQQ", "NVDA", "MSFT", "CSCO"]


# ═════════════════════════════════════════════════════════════════════════════
# the clock [C3, C8]
# ═════════════════════════════════════════════════════════════════════════════
def test_refresh_after_inside_the_window():
    mk = marker(DAY, "11:55", at(DAY, 12, 0))
    assert QF.refresh_after(at(DAY, 12, 0, 20), mk) == QF.BUCKET_SEC
    assert QF.refresh_after(at(DAY, 12, 3, 20), mk) == 130
    assert QF.refresh_after(at(DAY, 12, 5, 10), mk) == QF.SETTLE_SEC
    assert QF.refresh_after(at(DAY, 12, 15, 1), mk) == QF.BUCKET_SEC


def test_NEGATIVE_refresh_after_outside_the_window_or_without_a_marker():
    mk = marker(DAY, "16:55", at(DAY, 17, 0))
    assert QF.refresh_after(at(DAY, 17, 0, 20), mk) == QF.BUCKET_SEC
    assert QF.refresh_after(at(DAY, 12, 0), None) == QF.BUCKET_SEC


SAT, XMAS, XMAS_EVE = date(2026, 12, 12), date(2026, 12, 25), date(2026, 12, 24)


@pytest.mark.parametrize("now,mk,state,stale,starts", [
    (at(DAY, 8, 30), marker(FRI, "17:05", at(FRI, 17, 11)), "last_session", False,
     "🚦 QQQ flow · last Fri 12-04 17:05 · "),
    (at(DAY, 9, 5), marker(FRI, "17:05", at(FRI, 17, 11)), "last_session", False, "🚦 QQQ flow · last Fri"),
    (at(DAY, 9, 20), marker(FRI, "17:05", at(FRI, 17, 11)), "last_session", True,
     "🚦 QQQ flow · stale — no pass today"),
    (at(DAY, 12, 0), marker(DAY, "11:55", at(DAY, 11, 58)), "live", False, "🚦 QQQ flow · buyers in control · "),
    (at(DAY, 12, 0), marker(DAY, "11:35", at(DAY, 11, 38)), "live", True, "🚦 QQQ flow · stale since 11:35"),
    (at(DAY, 16, 5), marker(DAY, "15:55", at(DAY, 15, 58)), "live", False, "🚦 QQQ flow · buyers in control · "),
    (at(DAY, 16, 30), marker(DAY, "15:55", at(DAY, 15, 58)), "last_pass", False,
     "🚦 QQQ flow · last pass 15:55 · buyers in control · "),
    (at(DAY, 17, 30), marker(DAY, "17:05", at(DAY, 17, 11)), "last_pass", False, "🚦 QQQ flow · last pass 17:05"),
    (at(SAT, 11, 0), marker(date(2026, 12, 11), "17:05", at(date(2026, 12, 11), 17, 11)), "last_session", False,
     "🚦 QQQ flow · last Fri 12-11 17:05"),
    (at(XMAS, 11, 0), marker(XMAS_EVE, "17:05", at(XMAS_EVE, 17, 11)), "last_session", False,
     "🚦 QQQ flow · last Thu 12-24 17:05"),
])
def test_state_stale_and_chip_by_the_clock(now, mk, state, stale, starts):
    rd = read_at(now, mk)
    assert rd["state"] == state and rd["stale"] is stale
    assert rd["chip"]["text"].startswith(starts), rd["chip"]["text"]
    assert rd["chip"]["tone"] == ("stale" if stale else "buy")


def test_NEGATIVE_never_stale_before_0917_after_1612_or_on_a_closed_day():
    mk = marker(FRI, "17:05", at(FRI, 17, 11))
    assert QF.is_stale(at(DAY, 9, 17), mk) is False and QF.is_stale(at(DAY, 9, 17, 1), mk) is True
    assert QF.is_stale(at(DAY, 16, 12, 1), mk) is False
    assert QF.is_stale(at(SAT, 12, 0), mk) is False
    assert QF.in_rider_window(at(DAY, 9, 1, 59)) is False and QF.in_rider_window(at(DAY, 9, 2)) is True
    assert QF.in_rider_window(at(DAY, 16, 12)) is True and QF.in_rider_window(at(XMAS, 12, 0)) is False


def test_crontab_mirror_pins_the_rider_window():
    def expand(field, lo, hi):
        out = set()
        for part in field.split(","):
            rng, _, step = part.partition("/")
            step = int(step) if step else 1
            if rng == "*":
                a, b = lo, hi
            elif "-" in rng:
                a, b = map(int, rng.split("-"))
            else:
                a = b = int(rng)
            out.update(range(a, b + 1, step))
        return out
    fires = []
    for line in (BACKEND / "crontab").read_text().splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "sepa.cli trade-flash-watch" not in s and not ("orderflow.qqq_flow" in s and "qqq_flow_ledger" not in s):
            continue
        f = s.split()
        fires += [(h, m) for h in expand(f[1], 0, 23) for m in expand(f[0], 0, 59)]
    assert fires, "the rider's cron line must exist"
    assert min(fires) == QF.RIDER_FIRST_HM and max(fires) == QF.RIDER_LAST_HM
    assert QF.RIDER_PHASE_SEC == 120


# ═════════════════════════════════════════════════════════════════════════════
# words, weights, agreement, the payload
# ═════════════════════════════════════════════════════════════════════════════
B, S, BAL = TP.CONTROL_WORDS


@pytest.mark.parametrize("control,n,word", [
    ({"session": B, "late": B}, 5, "buyers in control"),
    ({"session": S, "late": S}, 5, "sellers in control"),
    ({"session": B, "late": S}, 5, "mixed"),
    ({"session": B, "late": BAL}, 5, "mixed"),
    ({"session": B, "late": B}, 0, "no prints"),
    (None, 5, "no read"),
])
def test_read_word(control, n, word):
    assert QF.read_word(control, n) == word


def test_one_share_reads_buyers_no_dead_band():
    assert QF.read_word(QF._control(1, 1, 1e-6, 1), 1) == "buyers in control"


@pytest.mark.parametrize("args", [(float("nan"), 1, 1, 1), (None, 1, 1, 1), (float("inf"), 1, 1, 1),
                                  (1, 1, float("-inf"), 1), (1, 1, 1, None)])
def test_NEGATIVE_control_never_reaches_control_read_with_a_non_finite(args, monkeypatch):
    monkeypatch.setattr(TP, "control_read", lambda *a, **k: pytest.fail("must not be called"))
    assert QF._control(*args) is None


def _toy_states(spec, cursor="10:00"):
    return {s: sdoc(s, cursor=cursor, buckets={"0955": bk(b, ss)}) for s, (b, ss) in spec.items()}


def test_weighted_delta_by_hand_and_restated_weights():
    basket = toy_basket((("AAA", "chips", 6.0), ("BBB", "platforms", 3.0), ("CCC", "tech", 1.0)))
    states = _toy_states({"QQQ": (60, 40), "AAA": (55, 45), "BBB": (45, 55), "CCC": (75, 25)})
    rd = QF.build_read(DAY, "10:00", basket, states, now=at(DAY, 10, 4))
    assert rd["basket"]["weighted_delta_pct"] == pytest.approx(0.6 * 10 - 0.3 * 10 + 0.1 * 50)
    assert rd["basket"]["word"] == "buyers in control" and rd["basket"]["n_ok"] == 3
    states["CCC"]["cursor"] = "09:55"
    rd = QF.build_read(DAY, "10:00", basket, states, now=at(DAY, 10, 4))
    assert rd["basket"]["n_ok"] == 2 and rd["basket"]["weight_ok_pct"] == 9.0
    restated = round(6 / 9 * 10 - 3 / 9 * 10, 2)
    assert restated == pytest.approx(3.33) and restated != pytest.approx(0.6 * 10 - 0.3 * 10)
    assert rd["basket"]["weighted_delta_pct"] == pytest.approx(restated)
    assert rd["basket"]["text"].startswith("Basket (2 of 3, 9.0% of QQQ): ")
    assert next(x for x in rd["names"] if x["symbol"] == "CCC")["contrib"] is None


def test_leaders_laggards_order_and_tie_breaks():
    basket = toy_basket((("XXX", "chips", 4.0), ("YYY", "chips", 2.0), ("ZZZ", "tech", 2.0)))
    states = _toy_states({"QQQ": (60, 40), "XXX": (55, 45), "YYY": (60, 40), "ZZZ": (30, 70)})
    rd = QF.build_read(DAY, "10:00", basket, states, now=at(DAY, 10, 4))
    assert [x["symbol"] for x in rd["basket"]["leaders"]] == ["XXX", "YYY"], "tie on contrib → heavier first"
    assert [x["symbol"] for x in rd["basket"]["laggards"]] == ["ZZZ"]
    basket = toy_basket((("QQB", "chips", 2.0), ("PPA", "chips", 2.0)))
    rd = QF.build_read(DAY, "10:00", basket, _toy_states({"QQQ": (6, 4), "QQB": (6, 4), "PPA": (6, 4)}),
                       now=at(DAY, 10, 4))
    assert [x["symbol"] for x in rd["basket"]["leaders"]] == ["PPA", "QQB"], "then by symbol"


@pytest.mark.parametrize("qqq,state,text", [((60, 40), "agree", "QQQ agrees"),
                                             ((40, 60), "disagree", "QQQ disagrees"),
                                             ((50, 50), "unclear", "QQQ unclear")])
def test_agreement(qqq, state, text):
    states = _toy_states({"QQQ": qqq, "NVDA": (60, 40), "MSFT": (60, 40), "CSCO": (60, 40)})
    rd = QF.build_read(DAY, "10:00", toy_basket(), states, now=at(DAY, 10, 4))
    assert rd["agreement"] == {"state": state, "text": text}


def test_NEGATIVE_a_missing_constituent_is_left_out_and_said():
    states = _toy_states({"QQQ": (60, 40), "NVDA": (60, 40), "MSFT": (60, 40)})
    rd = QF.build_read(DAY, "10:00", toy_basket(), states, now=at(DAY, 10, 4))
    row = next(x for x in rd["names"] if x["symbol"] == "CSCO")
    assert row["state"] == "missing" and row["word"] == "no read"
    assert rd["basket"]["n_ok"] == 2 and "CSCO" in rd["gaps"]["text"]


def test_NEGATIVE_non_finite_buckets_read_bad_and_the_payload_is_valid_json(monkeypatch):
    basket = toy_basket((("NVDA", "chips", 6.0), ("MSFT", "platforms", 5.0), ("CSCO", "tech", 2.0),
                         ("AMD", "chips", 1.0)))
    states = _toy_states({"QQQ": (60, 40), "NVDA": (60, 40), "MSFT": (60, 40), "CSCO": (60, 40), "AMD": (60, 40)})
    states["NVDA"]["b"]["0955"]["bs"] = float("nan")
    states["MSFT"]["b"]["0950"] = bk(1, 1, pv=float("inf"))
    states["CSCO"]["b"]["0955"]["px"] = None
    seen = []
    real = TP.control_read

    def spy(*a, **k):
        seen.append(a)
        return real(*a, **k)
    monkeypatch.setattr(TP, "control_read", spy)
    rd = QF.build_read(DAY, "10:00", basket, states, now=at(DAY, 10, 4))
    assert {x["symbol"]: x["state"] for x in rd["names"]} == {"NVDA": "bad", "MSFT": "bad", "CSCO": "bad",
                                                             "AMD": "ok"}
    assert rd["gaps"]["n_behind"] == 3 and rd["basket"]["n_ok"] == 1
    json.dumps(rd, allow_nan=False)
    assert seen and all(math.isfinite(float(v)) for a in seen for v in a[:3])


def test_NEGATIVE_all_names_behind_reads_no_read_with_no_exception():
    states = {s: sdoc(s, cursor="09:00") for s in ("QQQ", "NVDA", "MSFT", "CSCO")}
    rd = QF.build_read(DAY, "10:00", toy_basket(), states, now=at(DAY, 10, 4),
                       view=QF.view_for(at(DAY, 10, 4), marker(DAY, "10:00", at(DAY, 10, 3))))
    assert rd["basket"]["word"] == "no read" and rd["basket"]["weighted_delta_pct"] is None
    assert rd["chip"] == {"mark": QF.MARK, "word": "no read", "tone": "none",
                          "text": "🚦 QQQ flow · no read — tape behind · 10:00"}
    assert rd["basket"]["text"] == "Basket (0 of 3): no read — tape behind"
    json.dumps(rd, allow_nan=False)


def test_NEGATIVE_no_marker_serves_no_data_with_the_same_keys(env):
    rd = QF.latest_read(now=at(DAY, 10, 4))
    assert rd["state"] == "no_data" and tuple(rd) == QF.PAYLOAD_KEYS
    assert rd["chip"] == {"mark": QF.MARK, "word": "no read", "tone": "none", "text": "🚦 QQQ flow · no read yet"}
    json.dumps(rd, allow_nan=False)


def test_NEGATIVE_no_mongo_latest_read_is_no_data():
    assert QF.latest_read(now=at(DAY, 10, 4))["state"] == "no_data"


def test_NEGATIVE_stale_weights_are_said_and_the_read_still_builds():
    b = toy_basket(fresh=False, sessions_old=3,
                   text="weights: Invesco QQQ holdings as of 12-01 · 3 names = 13.0% of QQQ · 3 sessions old")
    rd = QF.build_read(DAY, "10:00", b, _toy_states({"QQQ": (6, 4), "NVDA": (6, 4), "MSFT": (6, 4), "CSCO": (6, 4)}),
                       now=at(DAY, 10, 4))
    assert rd["weights"]["fresh"] is False and "3 sessions old" in rd["weights"]["text"]
    assert rd["fine_print"][-1] == b["text"] and rd["basket"]["n_ok"] == 3


def test_names_rows_vwap_prev_close_coverage():
    states = _toy_states({"QQQ": (60, 40), "NVDA": (60, 40), "MSFT": (60, 40), "CSCO": (60, 40)})
    states["NVDA"]["b"] = {"0950": bk(60, 40, px=100.0, qn=10, qu=5), "0955": bk(10, 0, px=102.0, qn=10, qu=0)}
    states["NVDA"]["prev_close"] = 100.0
    rd = QF.build_read(DAY, "10:00", toy_basket(), states, now=at(DAY, 10, 4))
    r = next(x for x in rd["names"] if x["symbol"] == "NVDA")
    assert tuple(r) == QF.NAME_KEYS and tuple(rd["qqq"]) == QF.NAME_KEYS
    assert r["price"] == 102.0 and r["vwap"] == round((100 * 100 + 10 * 102) / 110, 2)
    assert r["vs_prev_close_pct"] == 2.0 and r["above_vwap"] is True
    assert r["coverage_pct"] == 75.0 and r["method"] == "quote"
    assert r["delta_sh"] == 30 and r["volume_sh"] == 110


def test_payload_keys_and_fine_print_from_the_constants(monkeypatch):
    rd = QF.build_read(DAY, "10:00", toy_basket(), _toy_states({"QQQ": (6, 4), "NVDA": (6, 4)}), now=at(DAY, 10, 4))
    assert tuple(rd) == QF.PAYLOAD_KEYS and tuple(QF.empty_read(at(DAY, 10, 4))) == QF.PAYLOAD_KEYS
    fp = " ".join(rd["fine_print"])
    assert f"{darkpool.BLOCK_MIN_SHARES:,}+ shares" in fp and f"${darkpool.BLOCK_MIN_DOLLARS:,.0f}+" in fp
    assert f"last {TP.LATE_WINDOW_MIN} min" in fp and f"last finished {QF.BUCKET_SEC // 60}-minute pass" in fp
    src = inspect.getsource(QF._fine_print)
    for lit in ("10,000", "200,000", "30 min", "5-minute", "04:00", "09:30"):
        assert lit not in src, f"retyped {lit}"
    monkeypatch.setattr(darkpool, "BLOCK_MIN_SHARES", 12_345)
    monkeypatch.setattr(TP, "LATE_WINDOW_MIN", 25)
    fp2 = " ".join(QF._fine_print(None))
    assert "12,345+ shares" in fp2 and "last 25 min" in fp2


def test_book_leg_is_a_dormant_seam():
    assert QF.QQQ_FLOW_BOOK_LEG is False
    called = []

    def raiser(*a, **k):
        called.append(1)
        raise RuntimeError("never")
    rd = QF.build_read(DAY, "10:00", toy_basket(), _toy_states({"QQQ": (6, 4)}), now=at(DAY, 10, 4), book_fn=raiser)
    assert called == [] and rd["book"] == {"state": "off", "text": "book leg off"}
    src = (BACKEND / "orderflow" / "qqq_flow.py").read_text()
    assert "orderflow" + ".depth" not in src
    for s in ("/orderflow/" + "depth", "DEPTH_" + "SERVICE_URL", "depth" + ":8010"):
        assert s not in src


def test_groups_and_split_in_show_order():
    states = _toy_states({"QQQ": (6, 4), "NVDA": (6, 4), "MSFT": (4, 6), "CSCO": (6, 4)})
    rd = QF.build_read(DAY, "10:00", toy_basket(), states, now=at(DAY, 10, 4))
    assert [g["key"] for g in rd["groups"]] == list(GROUP_SHOW)
    assert rd["split"]["text"] == "🔌 chips buyers in control · 🧠 platforms sellers in control"
    assert rd["basket"]["breadth"]["text"].startswith("2 of 3 net bought")


def test_live_pass_asks_for_weights_with_fetch_allowed(env):
    seed_day(env)
    QF.run_pass(now=at(DAY, 10, 2))
    assert env.basket_calls == [{"day": DAY, "allow_fetch": True}]


def test_NEGATIVE_a_prev_close_bar_from_the_wrong_day_is_never_used(env, monkeypatch):
    QF._ensure_state(env.coll, DAY, "NVDA", "live")

    def stale_bar(symbol, frm, to, cb=None, *, multiplier=1, timespan="minute", adjusted=True):
        t = pd.Timestamp(datetime(2026, 12, 2, tzinfo=ET)).tz_convert("UTC").tz_localize(None)
        return pd.DataFrame({"close": [90.0]}, index=pd.DatetimeIndex([t], name="ts_utc"))
    monkeypatch.setattr(DD, "_fetch_massive_minute", stale_bar)
    QF.ensure_prev_close(DAY, "NVDA")
    assert env.coll.docs[QF.state_id(DAY, "NVDA")]["prev_close"] is None
    seen = []

    def right_bar(symbol, frm, to, cb=None, *, multiplier=1, timespan="minute", adjusted=True):
        seen.append((frm, to, timespan, adjusted))
        t = pd.Timestamp(datetime(2026, 12, 4, tzinfo=ET)).tz_convert("UTC").tz_localize(None)
        return pd.DataFrame({"close": [91.5]}, index=pd.DatetimeIndex([t], name="ts_utc"))
    monkeypatch.setattr(DD, "_fetch_massive_minute", right_bar)
    QF.ensure_prev_close(DAY, "NVDA")
    doc = env.coll.docs[QF.state_id(DAY, "NVDA")]
    assert doc["prev_close"] == 91.5 and doc["prev_close_day"] == "2026-12-04"
    assert seen == [(FRI, FRI, "day", True)], "one adjusted daily bar of prev_market_day(day)"


# ═════════════════════════════════════════════════════════════════════════════
# refix 12-07: four planted changes that passed — one assertion each
# ═════════════════════════════════════════════════════════════════════════════
def test_late_window_is_exactly_as_of_minus_LATE_WINDOW_MIN_with_unsided_in_the_denominator():
    first_late = QF._key(QF._min("10:00") - TP.LATE_WINDOW_MIN)
    just_before = QF._key(QF._min("10:00") - TP.LATE_WINDOW_MIN - QF.BUCKET_SEC // 60)
    assert (first_late, just_before) == ("0930", "0925")
    b = {just_before: bk(100, 0), first_late: bk(0, 7, zs=10), "0955": bk(3, 0)}
    states = {s: sdoc(s, cursor="10:00", buckets=copy.deepcopy(b)) for s in ("QQQ", "NVDA", "MSFT", "CSCO")}
    rd = QF.build_read(DAY, "10:00", toy_basket(), states, now=at(DAY, 10, 4))
    nv = next(x for x in rd["names"] if x["symbol"] == "NVDA")
    assert nv["late_delta_sh"] == -4, "0925 out, 0930 in: a one-bucket shift reads 96 or 3"
    assert rd["qqq"]["late_delta_sh"] == -4
    assert rd["basket"]["late_weighted_delta_pct"] == pytest.approx(-20.0), "−4 / (7 + 10 + 3), not −4 / 10"


def test_NEGATIVE_delta_pct_keeps_unsided_volume_in_the_denominator():
    states = _toy_states({"QQQ": (60, 40), "NVDA": (60, 40), "MSFT": (60, 40), "CSCO": (60, 40)})
    states["NVDA"]["b"] = {"0955": bk(60, 40, zs=100)}
    rd = QF.build_read(DAY, "10:00", toy_basket(), states, now=at(DAY, 10, 4))
    r = next(x for x in rd["names"] if x["symbol"] == "NVDA")
    assert r["volume_sh"] == 200 and r["delta_sh"] == 20
    assert r["delta_pct"] == 10.0, "20 / 200 — dropping the 100 unsided shares would read 20.0"


def test_NEGATIVE_the_deadline_counts_from_the_cron_pass_start_not_the_riders(env, monkeypatch):
    seed_day(env)
    clock = {"t": 1000.0}
    monkeypatch.setattr(QF, "_mono", lambda: clock["t"])
    hook_calls = []

    def tick(*a):
        hook_calls.append(1)
        clock["t"] += 60.0
    env.hook = tick
    r = QF.run_pass(now=at(DAY, 10, 2), started=1000.0 - 150.0)
    assert r["ran"] is True
    assert len(hook_calls) == 1, "150 s already spent by the cron pass: hop 1 at 150 s, hop 2 would start at 210 s"
    assert len(r["behind"]) == 4


def test_NEGATIVE_a_premarket_marker_today_is_floored_at_the_first_rider_pass():
    mk = marker(DAY, "07:55", at(DAY, 7, 58))
    assert QF.is_stale(at(DAY, 9, 10), mk) is False, "counted from 09:02, not from the 07:58 finish"
    assert QF.is_stale(at(DAY, 9, 17), mk) is False and QF.is_stale(at(DAY, 9, 17, 1), mk) is True


# ═════════════════════════════════════════════════════════════════════════════
# the cron slot (refix 2026-12-07): a long rider DELAYS the next push pass, it never overlaps it
# ═════════════════════════════════════════════════════════════════════════════
REPO = BACKEND.parent


def _rider_cron_lines():
    out = []
    for line in (BACKEND / "crontab").read_text().splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "sepa.cli trade-flash-watch" in s:
            out.append(s)
    return out


def test_supercronic_runs_without_overlapping_so_the_same_line_waits():
    cmds = [ln.strip() for ln in (REPO / "docker-compose.yml").read_text().splitlines()
            if ln.strip().startswith("command:") and "supercronic" in ln]
    assert cmds == ['command: ["supercronic", "/app/crontab"]'], cmds
    assert "-overlapping" not in cmds[0], "with -overlapping the premise flips: passes would overlap, not wait"


def test_the_cron_period_of_the_rider_line_is_BUCKET_SEC():
    lines = _rider_cron_lines()
    assert lines
    for s in lines:
        step = s.split()[0].partition("/")[2]
        assert step and int(step) * 60 == QF.BUCKET_SEC


def test_open_catchup_hop_is_HOP_MAX_MIN_from_the_rth_open():
    start, end = QF.open_catchup_hop()
    assert start == QF._hm_s(Q.SESSION_START)
    assert QF._min(end) - QF._min(start) == QF.HOP_MAX_MIN
    assert (start, end) == ("09:30", "10:00")


def test_fits_slot_is_START_BY_SEC_plus_the_hop_strictly_under_BUCKET_SEC():
    room = QF.BUCKET_SEC - QF.START_BY_SEC
    assert QF.START_BY_SEC == QF.TBK.KINDS_BUDGET_SEC and QF.BUCKET_SEC == QF.GC.PASS_CADENCE_SEC
    assert QF.fits_slot(0) is True and QF.fits_slot(room - 0.001) is True
    assert QF.slot_overrun_s(room) == 0.0 and QF.fits_slot(room) is False, "strict <: landing on the tick is late"
    assert QF.fits_slot(room + 1) is False and QF.slot_overrun_s(room + 26) == 26.0


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), -1.0, "x", True])
def test_NEGATIVE_a_bad_hop_number_never_passes_the_gate(bad):
    assert QF.slot_overrun_s(bad) is None and QF.fits_slot(bad) is False


def test_NEGATIVE_the_deadline_bounds_when_hops_start_not_when_the_pass_ends(env, monkeypatch):
    seed_day(env)
    clock = {"t": 1000.0}
    monkeypatch.setattr(QF, "_mono", lambda: clock["t"])
    steps = [QF.START_BY_SEC - 1.0, 120.0]
    hook_calls = []

    def tick(*a):
        clock["t"] += steps[len(hook_calls)] if len(hook_calls) < len(steps) else 0.0
        hook_calls.append(1)
    env.hook = tick
    r = QF.run_pass(now=at(DAY, 10, 2), started=1000.0)
    assert len(hook_calls) == 2, "hop 2 starts at 199 s (inside the budget); hop 3 would start at 319 s"
    assert r["ran"] is True and r["elapsed_s"] > QF.BUCKET_SEC, "the in-flight hop carries the pass past the slot"
    assert QF.fits_slot(steps[1]) is False and QF.fits_slot(QF.BUCKET_SEC - QF.START_BY_SEC - 1) is True


def _timed(env, monkeypatch, per_pull=7.0):
    clock = {"t": 0.0}
    monkeypatch.setattr(QF, "_mono", lambda: clock["t"])

    def tick(*a):
        clock["t"] += per_pull
    env.hook = tick
    monkeypatch.setattr(QF, "_coll", _refuser("qqq_flow._coll"))


def test_time_hop_times_the_pull_and_the_siding_with_no_mongo(env, monkeypatch):
    seed_day(env)
    _timed(env, monkeypatch)
    r = QF.time_hop("nvda", DAY, *QF.open_catchup_hop())
    assert r["symbol"] == "NVDA" and (r["start"], r["end"]) == ("09:30", "10:00")
    assert r["ok"] is True and r["why"] is None and r["retried"] is False and r["sec"] == 7.0
    assert r["trades"] > 0 and r["quotes"] > 0
    assert env.coll.docs == {}, "a probe writes nothing"
    calls = trade_calls(env, "NVDA")
    assert len(calls) == 1 and calls[0][2:4] == ((9, 30), (10, 0)), "the symbol is pulled upper-cased"


def test_time_hop_counts_the_one_minute_repull_inside_the_hop(env, monkeypatch):
    seed_day(env)
    env.truncate = {"NVDA": "coarse"}
    _timed(env, monkeypatch)
    r = QF.time_hop("NVDA", DAY, *QF.open_catchup_hop())
    assert r["retried"] is True and r["ok"] is True and r["sec"] == 14.0, "both pulls are the same in-flight hop"


def test_NEGATIVE_time_hop_on_a_failed_pull_is_not_ok_and_still_timed(env, monkeypatch):
    seed_day(env)
    env.fail = {"NVDA"}
    _timed(env, monkeypatch)
    r = QF.time_hop("NVDA", DAY, *QF.open_catchup_hop())
    assert r["ok"] is False and r["why"] == "fetch_failed" and r["sec"] == 7.0 and r["trades"] == 0
    assert env.coll.docs == {}


def test_NEGATIVE_time_hop_still_truncated_is_not_ok(env, monkeypatch):
    seed_day(env)
    env.truncate = {"NVDA": "always"}
    _timed(env, monkeypatch)
    r = QF.time_hop("NVDA", DAY, *QF.open_catchup_hop())
    assert r["ok"] is False and r["why"] == "truncated" and r["retried"] is True and r["sec"] == 14.0


def test_NEGATIVE_time_hop_with_a_nan_price_is_not_ok(env, monkeypatch):
    env.trades["NVDA"] = tframe([(et(DAY, 9, 31), 100.0, 100), (et(DAY, 9, 32), float("nan"), 100)])
    _timed(env, monkeypatch)
    r = QF.time_hop("NVDA", DAY, *QF.open_catchup_hop())
    assert r["ok"] is False and r["why"] == "non_finite"
    assert env.coll.docs == {}
