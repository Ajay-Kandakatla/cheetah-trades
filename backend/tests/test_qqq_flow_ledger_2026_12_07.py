"""🚦 QQQ flow — the forward ledger (spec qqqflow rev 2 §3.6 / §4.3, be-ledger, 2026-12-07).

Ajay 2026-12-07: "today is it going to be bullish toward to qqq or bearish? bake this automation please".

Hermetic: Mongo is a fake collection patched onto `qqq_flow_ledger._coll`; the engine `orderflow.qqq_flow` is a stub
module in sys.modules (it builds in parallel and is read lazily); the bar fetch `daytrading.data._fetch_massive_minute`
is REFUSED by an autouse fixture with a BaseException (an `except Exception` cannot swallow it) — each grading test
installs its own bars.

NEGATIVES: a second live record never overwrites; book / prints / unknown keys are dropped; `pit` False for stored /
snapshot / lookahead weights; late reads are `late`, no bar is `no_entry`, a failed fetch is `pending`; a bar dated
another day or a clock before the settle is `pending`; mixed / no prints / no read are no call; n=19 is too few; no
`ci_clears_*` anywhere; a slot off the grid or a primary cell outside the grid fails the import assertion.
"""
from __future__ import annotations

import copy
import inspect
import runpy
import sys
import types
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

import orderflow
from chart_maps.gajjala import constants as GC
from orderflow import qqq_flow_ledger as L
from orderflow import tape_burst_kinds as TBK

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
MON = date(2026, 12, 7)
FRI = date(2026, 12, 4)
HALF = date(2026, 12, 24)
BUY, SELL = "buyers in control", "sellers in control"
READ_WORDS = (BUY, SELL, "mixed", "no prints", "no read")


# ── fakes ────────────────────────────────────────────────────────────────────
def _set_path(doc: dict, key: str, val):
    parts = key.split(".")
    cur = doc
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = copy.deepcopy(val)


class FakeColl:
    """The few pymongo calls the ledger makes, in memory."""

    def __init__(self):
        self.docs: dict = {}
        self.calls: list = []

    def find_one(self, q):
        self.calls.append(("find_one", q))
        d = self.docs.get(q["_id"])
        return copy.deepcopy(d) if d is not None else None

    def find(self, q=None):
        self.calls.append(("find", q))
        q = q or {}
        return [copy.deepcopy(d) for d in self.docs.values() if all(d.get(k) == v for k, v in q.items())]

    def update_one(self, flt, upd, upsert=False):
        self.calls.append(("update_one", flt))
        rid = flt["_id"]
        res = SimpleNamespace(matched_count=0, modified_count=0, upserted_id=None)
        if rid not in self.docs:
            if not upsert:
                return res
            doc = {"_id": rid}
            doc.update(copy.deepcopy(upd.get("$setOnInsert") or {}))
            for k, v in (upd.get("$set") or {}).items():
                _set_path(doc, k, v)
            self.docs[rid] = doc
            res.upserted_id = rid
            return res
        res.matched_count = 1
        for k, v in (upd.get("$set") or {}).items():
            _set_path(self.docs[rid], k, v)
            res.modified_count = 1
        return res

    def replace_one(self, flt, doc, upsert=False):
        self.calls.append(("replace_one", flt))
        self.docs[flt["_id"]] = {**copy.deepcopy(doc), "_id": flt["_id"]}
        return SimpleNamespace(matched_count=1, upserted_id=None)


class BarRefused(BaseException):
    """BaseException ON PURPOSE: the ledger wraps its fetches in `except Exception`."""


def engine_stub(**over) -> types.ModuleType:
    m = types.ModuleType("orderflow.qqq_flow")
    m.SETTLE_SEC = GC.BAR_SETTLE_SEC
    m.BUCKET_SEC = GC.PASS_CADENCE_SEC
    m.START_BY_SEC = TBK.KINDS_BUDGET_SEC
    m.RIDER_PHASE_SEC = (2 * 60) % GC.PASS_CADENCE_SEC      # the 09:02 cron phase (spec §3.3), derived like the engine
    m.READ_WORDS = READ_WORDS
    m.LABEL = "UNMEASURED"
    m.symbols_for = lambda basket: ["QQQ"] + [n["symbol"] for n in (basket or {}).get("names", [])]
    m.calls = []

    def build_read(day, as_of_hm, basket, states, *, now=None, view=None, book_fn=None):
        m.calls.append(("build_read", str(day), as_of_hm, view))
        names = []
        for n in (basket or {}).get("names", []):
            cur = (states.get(n["symbol"]) or {}).get("cursor")
            st = "missing" if cur is None else ("ok" if cur >= as_of_hm else "behind")
            names.append({"symbol": n["symbol"], "group": "chips", "weight_pct": n["weight_pct"], "delta_pct": 1.0,
                          "word": BUY, "above_vwap": True, "state": st})
        r = mk_read(day)
        r["names"] = names
        return r
    m.build_read = build_read

    def run_pass(**kw):
        m.calls.append(("run_pass", kw))
        return {"ran": True, **{k: v for k, v in kw.items() if k != "now"}}
    m.run_pass = run_pass
    for k, v in over.items():
        setattr(m, k, v)
    return m


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    """Refuse the bar fetch; stub the engine; no Mongo unless a test installs the fake."""
    from daytrading import data as DD

    def _refuse(*a, **k):
        raise BarRefused("daytrading.data._fetch_massive_minute is refused in the ledger tests")
    monkeypatch.setattr(DD, "_fetch_massive_minute", _refuse)
    stub = engine_stub()
    monkeypatch.setitem(sys.modules, "orderflow.qqq_flow", stub)
    monkeypatch.setattr(orderflow, "qqq_flow", stub, raising=False)
    monkeypatch.setattr(L, "_coll", lambda: None)
    return stub


@pytest.fixture()
def coll(monkeypatch):
    c = FakeColl()
    monkeypatch.setattr(L, "_coll", lambda: c)
    return c


@pytest.fixture()
def clock(monkeypatch):
    box = {"now": datetime(2026, 12, 7, 10, 2, 41, tzinfo=ET)}
    monkeypatch.setattr(L, "_now_et", lambda: box["now"])
    return box


# ── builders ─────────────────────────────────────────────────────────────────
def at(d: date, h: int, m: int, s: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=ET)


def mk_read(day, *, b=BUY, q=BUY, px=600.0, prev=590.0, vwap=595.0, w_src="live", w_asof=None, **extra) -> dict:
    d = day.isoformat() if isinstance(day, date) else str(day)
    r = {
        "ok": True, "kind": "qqq_flow", "rule_rev": 1, "day": d, "as_of": "10:00",
        "weights": {"as_of": w_asof or d, "source": w_src, "fresh": True, "note": None},
        "basket": {"n": 20, "n_ok": 20, "weight_ok_pct": 60.27, "word": b, "session": "buyers", "late": "buyers",
                   "weighted_delta_pct": 1.23, "late_weighted_delta_pct": 0.45,
                   "breadth": {"n_pos": 14, "weight_pos_pct": 70.0, "n_above_vwap": 12, "weight_above_vwap_pct": 61.0}},
        "groups": [{"key": "chips", "word": b, "weighted_delta_pct": 1.1, "weight_pct": 21.66}],
        "qqq": {"symbol": "QQQ", "state": "ok", "word": q, "session": "buyers", "late": "buyers", "delta_pct": 0.5,
                "price": px, "vwap": vwap, "vs_vwap_pct": 0.84, "above_vwap": True, "prev_close": prev,
                "coverage_pct": 92.0},
        "agreement": {"state": "agree", "text": "QQQ agrees"},
        "names": [{"symbol": "NVDA", "group": "chips", "weight_pct": 5.746, "w": 0.095, "delta_pct": 2.0, "word": b,
                   "above_vwap": True, "state": "ok", "buy_usd": 1.0}],
    }
    r.update(extra)
    return r


def minute_bars(d: date, rows) -> pd.DataFrame:
    """rows = [(h, m, open)] → a frame indexed by the bar START, tz-naive UTC (the house loader's shape)."""
    idx = [at(d, h, m).astimezone(UTC).replace(tzinfo=None) for h, m, _ in rows]
    return pd.DataFrame({"open": [o for *_, o in rows], "close": [o for *_, o in rows]},
                        index=pd.DatetimeIndex(idx, name="ts_utc"))


def daily_bar(d: date, o: float, c: float) -> pd.DataFrame:
    idx = [datetime(d.year, d.month, d.day, tzinfo=ET).astimezone(UTC).replace(tzinfo=None)]
    return pd.DataFrame({"open": [o], "close": [c]}, index=pd.DatetimeIndex(idx, name="ts_utc"))


def mk_row(day: date, slot: str = "10:00", source: str = "live", *, b=BUY, q=BUY, px=600.0, prev=590.0, vwap=595.0,
           close=None, nxt=None, close_state=None) -> dict:
    """A stored row with a hand-set grade (close / nxt = ret_pct, None = pending)."""
    rd = mk_read(day, b=b, q=q, px=px, prev=prev, vwap=vwap)
    row = L._row(rd, slot, source, at(day, 10, 2), at(day, 10, 2))
    g = row["grade"]
    g["entry"] = {"at": at(day, 10, 3).isoformat(), "px": 600.0}
    if close_state:
        g["close"] = {"state": close_state}
    elif close is not None:
        g["close"] = {"state": "graded", "ret_pct": close, "px": 600.0 * (1 + close / 100), "ret_from_slot_pct": close}
    if nxt is not None:
        g["next_open"] = {"state": "graded", "ret_pct": nxt, "px": 1.0, "ret_from_slot_pct": nxt}
    return row


def market_days(n: int, start: date = date(2026, 9, 1)) -> list:
    from catalysts.medical.reaction import is_market_day, next_market_day
    d = start if is_market_day(start) else next_market_day(start)
    out = []
    while len(out) < n:
        out.append(d)
        d = next_market_day(d)
    return out


def seed(coll: FakeColl, rows):
    for r in rows:
        coll.docs[r["_id"]] = copy.deepcopy(r)


# ── record ───────────────────────────────────────────────────────────────────
def test_record_inserts_once_and_a_second_live_record_never_overwrites(coll, clock):
    assert L.record(mk_read(MON, b=BUY), "10:00") is True
    first = copy.deepcopy(coll.docs["2026-12-07|10:00"])
    clock["now"] = at(MON, 10, 7)
    assert L.record(mk_read(MON, b=SELL), "10:00") is False
    assert coll.docs["2026-12-07|10:00"] == first
    assert first["basket"]["word"] == BUY and first["source"] == "live"


def test_live_and_replay_ids_differ_a_second_replay_replaces_and_never_touches_live(coll, clock):
    L.record(mk_read(MON, b=BUY), "10:00")
    live = copy.deepcopy(coll.docs["2026-12-07|10:00"])
    assert L.record(mk_read(MON, b=SELL), "10:00", source="replay") is True
    assert L.record(mk_read(MON, b="mixed"), "10:00", source="replay") is True
    assert set(coll.docs) == {"2026-12-07|10:00", "2026-12-07|10:00|replay"}
    assert coll.docs["2026-12-07|10:00|replay"]["basket"]["word"] == "mixed"
    assert coll.docs["2026-12-07|10:00"] == live


def test_negative_unknown_source_and_no_mongo_write_nothing(coll, clock, monkeypatch):
    assert L.record(mk_read(MON), "10:00", source="paper") is False
    assert coll.docs == {}
    monkeypatch.setattr(L, "_coll", lambda: None)
    assert L.record(mk_read(MON), "10:00") is False


def test_negative_row_keys_allow_list_drops_book_prints_and_unknown_keys(coll, clock):
    rd = mk_read(MON, book={"state": "on", "bids": [[1, 2]]}, prints=[{"p": 1.0, "s": 100}], secret_key=42)
    rd["names"][0]["prints"] = [1, 2, 3]
    L.record(rd, "10:00")
    row = coll.docs["2026-12-07|10:00"]
    assert set(row) <= set(L.ROW_KEYS)
    flat = repr(row)
    assert "book" not in row and "prints" not in flat and "secret_key" not in flat and "bids" not in flat
    assert set(row["names"][0]) == {"s", "g", "w", "d", "word", "av"}
    assert row["grade"] == {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}


@pytest.mark.parametrize("src,as_of,pit", [
    ("live", "2026-12-04", True),
    ("live", "2026-12-07", True),
    ("stored", "2026-12-04", False),
    ("snapshot", "2026-12-04", False),
    ("live", "2026-12-08", False),
])
def test_weights_pit_only_for_live_weights_not_after_the_day(coll, clock, src, as_of, pit):
    L.record(mk_read(MON, w_src=src, w_asof=as_of), "10:00")
    assert coll.docs["2026-12-07|10:00"]["weights"]["pit"] is pit


# ── available_at and entry ───────────────────────────────────────────────────
def test_live_available_at_is_the_real_write_time(coll, clock):
    clock["now"] = at(MON, 10, 2, 41)
    L.record(mk_read(MON), "10:00")
    row = coll.docs["2026-12-07|10:00"]
    assert row["available_at"] == row["recorded_at"] == at(MON, 10, 2, 41).isoformat()


def test_replay_available_at_is_slot_plus_phase_plus_budget(coll, clock):
    clock["now"] = at(MON, 20, 3)
    L.record(mk_read(MON), "10:00", source="replay")
    want = at(MON, 10, 0) + timedelta(seconds=120 + TBK.KINDS_BUDGET_SEC)
    assert coll.docs["2026-12-07|10:00|replay"]["available_at"] == want.isoformat()
    assert L.available_at(MON, "10:00", None, source="replay") == want
    assert want == at(MON, 10, 5, 20)


def test_entry_is_the_first_minute_bar_starting_at_or_after_available():
    bars = minute_bars(MON, [(10, 1, 599.0), (10, 2, 599.5), (10, 3, 601.25), (10, 4, 602.0)])
    e = L.entry_bar(bars, at(MON, 10, 2, 41))
    assert e == {"at": at(MON, 10, 3).isoformat(), "px": 601.25}
    assert L.entry_bar(bars, at(MON, 10, 2))["px"] == 599.5                 # a bar starting exactly then counts
    late = minute_bars(MON, [(10, 17, 1.0), (10, 18, 603.0)])
    assert L.entry_bar(late, at(MON, 10, 17, 5))["at"] == at(MON, 10, 18).isoformat()


def test_negative_entry_none_when_no_bar_after_or_only_next_day():
    bars = minute_bars(MON, [(10, 1, 599.0)])
    assert L.entry_bar(bars, at(MON, 10, 2, 41)) is None
    assert L.entry_bar(minute_bars(date(2026, 12, 8), [(4, 0, 1.0)]), at(MON, 19, 59, 30)) is None
    assert L.entry_bar(None, at(MON, 10, 0)) is None
    assert L.entry_bar(minute_bars(MON, []), at(MON, 10, 0)) is None


def test_hit_follows_ret_pct_from_the_entry_not_the_slot_price():
    """qqq.px (the slot price) 600 → entry 610 → close 605: from the slot +0.83%, from the entry −0.82%. A buyers call
    is a MISS (ret_pct rules), and ret_from_slot_pct is kept beside it."""
    row = mk_row(MON, px=600.0)
    row["grade"] = {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}
    row["available_at"] = at(MON, 10, 2, 41).isoformat()
    bars = minute_bars(MON, [(10, 2, 1.0), (10, 3, 610.0)])
    g = L.grade_row(row, bars, {"day": "2026-12-07", "open": 1.0, "close": 605.0}, None, at(MON, 16, 15))
    assert g["entry"]["px"] == 610.0
    assert g["close"]["state"] == "graded"
    assert g["close"]["ret_pct"] == round(100 * (605 - 610) / 610, 4) < 0
    assert g["close"]["ret_from_slot_pct"] == round(100 * (605 - 600) / 600, 4) > 0
    row["grade"] = g
    cell = L._cell([row], "10:00", "basket", "close")
    assert (cell["n"], cell["k"]) == (1, 0)


def test_negative_a_read_available_after_the_bell_is_late_for_close_but_next_open_grades():
    row = mk_row(MON, "15:30")
    row["grade"] = {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}
    row["available_at"] = at(MON, 16, 1, 20).isoformat()
    bars = minute_bars(MON, [(16, 1, 1.0), (16, 2, 640.0)])
    nxt = {"day": "2026-12-08", "open": 646.4, "close": 1.0}
    g = L.grade_row(row, bars, {"day": "2026-12-07", "open": 1.0, "close": 644.0}, nxt, at(date(2026, 12, 8), 9, 45))
    assert g["close"] == {"state": "late"}
    assert g["next_open"]["state"] == "graded" and g["next_open"]["day"] == "2026-12-08"
    assert g["next_open"]["ret_pct"] == round(100 * (646.4 - 640) / 640, 4)
    row["grade"] = g
    cell = L._cell([row], "15:30", "basket", "close")
    assert cell["n"] == 0 and cell["n_late"] == 1


def test_negative_no_bar_after_available_is_no_entry_once_the_day_tape_is_over():
    row = mk_row(MON)
    row["grade"] = {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}
    row["available_at"] = at(MON, 10, 2, 41).isoformat()
    bars = minute_bars(MON, [(9, 59, 1.0), (10, 0, 1.0)])
    cb = {"day": "2026-12-07", "open": 1.0, "close": 644.0}
    pend = L.grade_row(row, bars, cb, None, at(MON, 17, 10))          # judgement: the bar may still come before 20:00
    assert pend["close"]["state"] == "pending" and pend["entry"] is None
    g = L.grade_row(row, bars, cb, None, at(MON, 20, 15))
    assert g["close"] == {"state": "no_entry"} and g["next_open"] == {"state": "no_entry"}
    row["grade"] = g
    assert L._cell([row], "10:00", "basket", "close")["n_no_entry"] == 1


def test_negative_a_failed_minute_fetch_leaves_the_row_pending():
    row = mk_row(MON)
    row["grade"] = {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}
    g = L.grade_row(row, None, {"day": "2026-12-07", "open": 1.0, "close": 644.0}, None, at(MON, 20, 30))
    assert g == row["grade"]


# ── grading clocks ───────────────────────────────────────────────────────────
def _pending_row(day=MON, slot="10:00"):
    row = mk_row(day, slot)
    row["grade"] = {"entry": {"at": at(day, 10, 3).isoformat(), "px": 600.0},
                    "close": {"state": "pending"}, "next_open": {"state": "pending"}}
    return row


@pytest.mark.parametrize("now,state", [
    (at(MON, 15, 0), "pending"),
    (at(MON, 16, 14, 59), "pending"),
    (at(MON, 16, 15), "graded"),
])
def test_close_is_graded_only_from_the_bell_plus_settle(now, state):
    g = L.grade_row(_pending_row(), None, {"day": "2026-12-07", "open": 1.0, "close": 606.0}, None, now)
    assert g["close"]["state"] == state
    if state == "graded":
        assert g["close"]["ret_pct"] == 1.0 and g["close"]["graded_at"] == now.isoformat()


def test_half_day_close_is_gradable_from_13_15():
    assert L.gradable(HALF, "close", at(HALF, 13, 14, 59)) is False
    assert L.gradable(HALF, "close", at(HALF, 13, 15)) is True
    assert L.gradable(MON, "close", at(MON, 13, 15)) is False


@pytest.mark.parametrize("now,state", [
    (at(date(2026, 12, 8), 9, 44, 59), "pending"),
    (at(date(2026, 12, 8), 9, 45), "graded"),
])
def test_next_open_is_graded_only_from_the_next_open_plus_settle(now, state):
    row = _pending_row()
    row["grade"]["close"] = {"state": "graded", "ret_pct": 0.1}
    g = L.grade_row(row, None, None, {"day": "2026-12-08", "open": 603.0, "close": 1.0}, now)
    assert g["next_open"]["state"] == state


def test_negative_a_bar_dated_another_day_or_missing_stays_pending():
    row = _pending_row()
    now = at(MON, 16, 30)
    assert L.grade_row(row, None, {"day": "2026-12-04", "open": 1.0, "close": 606.0}, None, now)["close"]["state"] \
        == "pending"
    assert L.grade_row(row, None, None, None, now)["close"]["state"] == "pending"
    assert L.grade_row(row, None, {"day": "2026-12-07", "open": 1.0, "close": float("nan")}, None, now)["close"][
        "state"] == "pending"


def test_next_open_friday_grades_on_monday_and_a_holiday_is_skipped():
    fri = _pending_row(FRI)
    fri["grade"]["close"] = {"state": "graded", "ret_pct": 0.1}
    g = L.grade_row(fri, None, None, {"day": "2026-12-07", "open": 603.0, "close": 1.0}, at(MON, 9, 45))
    assert g["next_open"]["state"] == "graded" and g["next_open"]["day"] == "2026-12-07"
    assert L.gradable(FRI, "next_open", at(date(2026, 12, 5), 23, 0)) is False       # Saturday is not a session
    half = _pending_row(HALF)
    half["grade"]["close"] = {"state": "graded", "ret_pct": 0.1}
    dec28 = date(2026, 12, 28)
    assert L.grade_row(half, None, None, {"day": "2026-12-25", "open": 1.0, "close": 1.0},
                       at(dec28, 9, 45))["next_open"]["state"] == "pending"
    assert L.grade_row(half, None, None, {"day": "2026-12-28", "open": 610.0, "close": 1.0},
                       at(dec28, 9, 45))["next_open"]["day"] == "2026-12-28"


# ── calls ────────────────────────────────────────────────────────────────────
def test_calls_buyers_up_hit_sellers_up_miss_and_a_zero_move_is_a_tie():
    rows = [mk_row(d, b=w, close=r) for d, w, r in
            ((MON, BUY, 0.5), (FRI, SELL, 0.5), (date(2026, 12, 3), BUY, 0.0))]
    cell = L._cell(rows, "10:00", "basket", "close")
    assert (cell["n"], cell["k"], cell["n_tie"]) == (2, 1, 1)


@pytest.mark.parametrize("word", ["mixed", "no prints", "no read", None, "BUYERS IN CONTROL"])
def test_negative_mixed_no_prints_no_read_are_no_call(word):
    row = mk_row(MON, b=word, q=word, close=0.5)
    assert L.call_of(row, "basket") is None and L.call_of(row, "qqq") is None
    assert L._cell([row], "10:00", "basket", "close")["n_no_call"] == 1


def test_control_arms_read_price_only():
    row = mk_row(MON, b=SELL, px=600.0, prev=590.0, vwap=605.0)
    assert L.call_of(row, "basket") == -1
    assert L.call_of(row, "price") == 1 and L.call_of(row, "vwap") == -1
    bare = {"qqq": {"px": 600.0, "prev_close": 610.0, "vwap": 590.0}}          # no basket, no names, no word
    assert L.call_of(bare, "price") == -1 and L.call_of(bare, "vwap") == 1


@pytest.mark.parametrize("qqq", [
    {"px": 600.0, "prev_close": 600.0, "vwap": 600.0},
    {"px": None, "prev_close": 590.0, "vwap": 590.0},
    {"px": 600.0, "prev_close": None, "vwap": None},
    {"px": float("nan"), "prev_close": 590.0, "vwap": 590.0},
    {},
])
def test_negative_control_arms_equal_or_missing_inputs_are_no_call(qqq):
    assert L.call_of({"qqq": qqq}, "price") is None and L.call_of({"qqq": qqq}, "vwap") is None


def test_edge_zero_when_the_arms_agree_and_the_count_over_n_both_when_they_differ():
    days = market_days(10)
    same = [mk_row(d, b=BUY, px=600.0, prev=590.0, close=0.5 if i % 2 else -0.5) for i, d in enumerate(days)]
    e = L._edge(same, "10:00", "close", "basket", "price")
    assert e["n_both"] == 10 and e["diff_pts"] == 0.0
    diff = [mk_row(d, b=BUY, px=600.0, prev=610.0 if i < 3 else 590.0, close=0.5) for i, d in enumerate(days)]
    e = L._edge(diff, "10:00", "close", "basket", "price")
    assert e["diff_pts"] == round(100 * 3 / 10, 1)
    assert e["ci_lo"] is None and e["text"] == "n=10, too few to judge"


def test_edge_at_min_graded_carries_the_day_bootstrap(monkeypatch):
    from scripts import gajjala_study as GS
    days = market_days(L.MIN_GRADED)
    rows = [mk_row(d, b=BUY, px=600.0, prev=610.0 if i < 5 else 590.0, close=0.5) for i, d in enumerate(days)]
    e = L._edge(rows, "10:00", "close", "basket", "price")
    want = GS.cluster_ci([1] * 5 + [0] * 15, [d.isoformat() for d in days])
    assert e["n_both"] == 20 and e["diff_pts"] == 25.0
    assert (e["ci_lo"], e["ci_hi"]) == (round(100 * want[0], 1), round(100 * want[1], 1))
    assert e["text"].startswith("vs price-only: +25.0 pts (95% CI") and e["text"].endswith("on 20 days")


# ── slots ────────────────────────────────────────────────────────────────────
def test_slots_for_half_day_closed_day_and_a_normal_day():
    assert L.slots_for(MON) == L.SLOTS
    assert L.slots_for(HALF) == ("09:25", "10:00")
    assert L.slots_for(date(2026, 12, 25)) == ()
    assert L.slots_for(date(2026, 12, 6)) == ()


@pytest.mark.parametrize("slots,primary", [
    (("09:25", "10:02", "15:30"), ("09:25", "basket", "close")),
    (("09:25", "10:00", "15:30"), ("10:00", "price", "close")),
    (("09:25", "10:00", "15:30"), ("11:00", "basket", "close")),
    (("09:25", "10:00", "15:30"), ("10:00", "basket", "eod")),
])
def test_negative_the_import_assertion_refuses_an_off_grid_slot_or_a_primary_outside_the_grid(slots, primary):
    with pytest.raises(AssertionError):
        L._assert_config(slots, primary)
    L._assert_config()                                              # the shipped config passes


def test_n_cells_and_primary_are_the_spec_values():
    assert L.N_CELLS == 24 and L.PRIMARY_CELL == ("10:00", "basket", "close")
    assert L.ARMS == ("basket", "qqq", "price", "vwap") and L.GRADE_STATES == ("pending", "graded", "late", "no_entry")


# ── write_slots ──────────────────────────────────────────────────────────────
BASKET = {"names": [{"symbol": "NVDA", "weight_pct": 5.7}, {"symbol": "MSFT", "weight_pct": 5.7}]}


def _states(cursor_by_sym):
    return {s: {"cursor": c} for s, c in cursor_by_sym.items()}


def test_write_slots_writes_when_every_cursor_reached_the_slot(coll, clock, _hermetic):
    clock["now"] = at(MON, 10, 2, 50)
    st = _states({"QQQ": "10:00", "NVDA": "10:00", "MSFT": "10:00"})
    assert L.write_slots(MON, at(MON, 10, 2, 30), BASKET, st) == ["09:25", "10:00"]
    assert set(coll.docs) == {"2026-12-07|09:25", "2026-12-07|10:00"}
    assert ("build_read", "2026-12-07", "10:00", None) in _hermetic.calls
    assert coll.docs["2026-12-07|10:00"]["names_behind"] == []
    assert L.write_slots(MON, at(MON, 10, 7, 30), BASKET, st) == []           # live: never twice


def test_write_slots_waits_on_a_name_behind_then_writes_it_with_names_behind(coll, clock):
    st = _states({"QQQ": "10:00", "NVDA": "09:55", "MSFT": "10:00"})
    assert L.write_slots(MON, at(MON, 10, 7, 30), BASKET, st, ) == ["09:25"]
    assert "2026-12-07|10:00" not in coll.docs
    assert L.write_slots(MON, at(MON, 10, 14, 59), BASKET, st) == []
    clock["now"] = at(MON, 10, 15, 3)
    assert L.write_slots(MON, at(MON, 10, 15), BASKET, st) == ["10:00"]
    row = coll.docs["2026-12-07|10:00"]
    assert row["names_behind"] == ["NVDA"] and row["available_at"] == at(MON, 10, 15, 3).isoformat()


def test_negative_write_slots_never_before_the_slot_plus_settle(coll, clock):
    st = _states({"QQQ": "10:00", "NVDA": "10:00", "MSFT": "10:00"})
    assert L.write_slots(MON, at(MON, 10, 0, 29), BASKET, st) == ["09:25"]
    assert "2026-12-07|10:00" not in coll.docs
    assert L.slots_due(MON, at(MON, 9, 25, 29)) == []
    assert L.write_slots(date(2026, 12, 25), at(date(2026, 12, 25), 12, 0), BASKET, st) == []


def test_replay_write_slots_writes_every_slot_with_replay_ids(coll, clock):
    clock["now"] = at(MON, 20, 2)
    st = _states({"QQQ": "20:00", "NVDA": "20:00", "MSFT": "20:00"})
    L.record(mk_read(MON), "10:00")
    live = copy.deepcopy(coll.docs["2026-12-07|10:00"])
    assert L.write_slots(MON, at(MON, 20, 1), BASKET, st, source="replay") == list(L.SLOTS)
    assert L.write_slots(MON, at(MON, 20, 1), BASKET, st, source="replay") == list(L.SLOTS)   # replaced, again
    assert {k for k in coll.docs if k.endswith("|replay")} == {f"2026-12-07|{s}|replay" for s in L.SLOTS}
    assert coll.docs["2026-12-07|10:00"] == live


# ── accuracy ─────────────────────────────────────────────────────────────────
def _record(n: int, slot="10:00", source="live", **kw):
    days = market_days(n)
    return [mk_row(d, slot, source, close=(0.4 if i % 3 else -0.3), nxt=0.1, **kw) for i, d in enumerate(days)]


def _walk_keys(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(x, list):
        for v in x:
            yield from _walk_keys(v)


def test_negative_accuracy_n19_is_too_few_with_every_interval_none(coll):
    seed(coll, _record(19))
    c = L._cell_of(L.accuracy("live"), "10:00", "basket", "close")
    assert c["n"] == 19 and c["text"] == "n=19, too few to judge"
    for k in ("ci_lo", "ci_hi", "move_ci_lo", "move_ci_hi", "placebo", "move_placebo"):
        assert c[k] is None
    assert c["k_needed"] == L.k_needed(19)


def test_accuracy_at_n20_serves_the_interval_k_needed_mean_move_and_placebo(coll):
    from scripts import gajjala_study as GS
    rows = _record(20)
    seed(coll, rows)
    c = L._cell_of(L.accuracy("live"), "10:00", "basket", "close")
    moves = [r["grade"]["close"]["ret_pct"] for r in rows]
    k = sum(1 for m in moves if m > 0)
    assert (c["n"], c["k"], c["k_needed"], c["role"]) == (20, k, 15, "primary")
    lo, hi = L.wilson(k, 20)
    assert (c["ci_lo"], c["ci_hi"]) == (round(100 * lo, 1), round(100 * hi, 1))
    assert c["mean_signed_move_pct"] == round(sum(moves) / 20, 4)
    ci = GS.cluster_ci(moves, [r["day"] for r in rows])
    assert (c["move_ci_lo"], c["move_ci_hi"]) == (round(ci[0], 4), round(ci[1], 4))
    assert c["placebo"]["p_ge"] is not None and c["move_placebo"]["p_ge"] is not None
    assert c["up_pct"] == round(100 * k / 20, 1)
    assert c["text"].startswith(f"hit {k}/20 = {c['hit_pct']}% (95% CI ")
    assert "15/20 would clear a coin flip" in c["text"] and "secondary" not in c["text"]
    sec = L._cell_of(L.accuracy("live"), "10:00", "qqq", "close")
    assert sec["role"] == "secondary" and sec["text"].endswith(" · secondary, 1 of 24 cells")


def test_mean_signed_move_by_hand_with_a_tie_counted_as_zero():
    rows = [mk_row(MON, b=BUY, close=0.6), mk_row(FRI, b=SELL, close=0.2), mk_row(date(2026, 12, 3), b=SELL, close=0.0),
            mk_row(date(2026, 12, 2), b="mixed", close=5.0)]
    c = L._cell(rows, "10:00", "basket", "close")
    assert c["mean_signed_move_pct"] == round((0.6 - 0.2 + 0.0) / 3, 4)
    assert (c["n"], c["n_tie"], c["n_no_call"]) == (2, 1, 1)


def test_negative_toy_record_a_tie_and_a_no_call_day_up_pct_over_graded_and_edge_skips_the_tie():
    """Spec 3.6: up_pct = share of GRADED days with ret_pct > 0 (no-call and tie days included in the base);
    edge counts only days where both arms called, graded, NOT a tie."""
    rows = [mk_row(MON, b=BUY, prev=590.0, close=0.5),                          # both call up, both hit
            mk_row(FRI, b=SELL, prev=590.0, close=-0.4),                        # tape hit, price miss
            mk_row(date(2026, 12, 3), b=BUY, prev=610.0, close=0.0),            # tie: tape +1, price -1
            mk_row(date(2026, 12, 2), b="mixed", prev=590.0, close=0.7)]        # tape no call, graded up
    c = L._cell(rows, "10:00", "basket", "close")
    assert (c["n"], c["k"], c["n_tie"], c["n_no_call"]) == (2, 2, 1, 1)
    assert c["up_pct"] == 50.0                                                  # 2 up of 4 graded, not of 3 called
    e = L._edge(rows, "10:00", "close", "basket", "price")
    assert e["n_both"] == 2                                                     # tie and no-call day excluded
    assert (e["hit_tape_pct"], e["hit_control_pct"], e["diff_pts"]) == (100.0, 50.0, 50.0)


def test_wilson_equals_the_promo_tag_study_copy_and_k_needed_is_pinned():
    from scripts import promo_tag_study as P
    for k, n in ((0, 1), (1, 1), (14, 20), (15, 20), (21, 30), (32, 50), (60, 100), (141, 250), (7, 13)):
        assert L.wilson(k, n) == P.wilson(k, n)
    assert L.WILSON_Z == inspect.signature(P.wilson).parameters["z"].default
    assert L.wilson(14, 20)[0] < 0.5 < L.wilson(15, 20)[0]
    assert [L.k_needed(n) for n in (20, 30, 50, 100, 250)] == [15, 21, 32, 60, 141]
    assert L.k_needed(0) is None and L.wilson(0, 0) == (None, None)


def test_mean_ci_is_the_house_cluster_ci():
    from scripts import gajjala_study as GS
    vals = [0.1 * i - 1 for i in range(30)]
    days = [f"2026-10-{1 + i % 25:02d}" for i in range(30)]
    assert L.mean_ci(vals, days) == GS.cluster_ci(vals, days)
    assert L.mean_ci(vals[:5], days[:5]) is None


def test_placebo_is_seeded_and_identical_on_two_runs():
    calls = [1, -1, 1, 1, -1, 1, 1, -1, 1, 1]
    moves = [0.5, -0.2, 0.3, -0.1, 0.4, 0.0, 0.2, -0.6, 0.1, 0.9]
    a, b = L.placebo(calls, moves), L.placebo(calls, moves)
    assert a == b and a["mean_hit_pct"] is not None
    assert L.placebo([], []) == {"mean_hit_pct": None, "p_ge": None, "mean_move_pct": None, "p_ge_move": None}


def test_slots_never_pooled_and_live_and_replay_never_pooled(coll):
    seed(coll, _record(20, "10:00") + _record(5, "09:25", close_state=None) + _record(7, "10:00", "replay"))
    live, rep = L.accuracy("live"), L.accuracy("replay")
    assert L._cell_of(live, "10:00", "basket", "close")["n"] == 20
    assert L._cell_of(live, "09:25", "basket", "close")["n"] == 5
    assert L._cell_of(rep, "10:00", "basket", "close")["n"] == 7
    assert L._cell_of(rep, "09:25", "basket", "close")["n"] == 0
    assert live["n_rows"] == 25 and rep["n_rows"] == 7


def test_payload_has_one_primary_cell_24_cells_and_no_pass_flag(coll):
    seed(coll, _record(20))
    p = L.payload()
    assert p["ok"] is True and p["kind"] == "qqq_flow_ledger" and p["label"] == "UNMEASURED"
    assert p["n_cells"] == 24 == len(p["live"]["cells"]) == len(p["replay"]["cells"])
    prim = [c for c in p["live"]["cells"] if c["role"] == "primary"]
    assert [(c["slot"], c["arm"], c["horizon"]) for c in prim] == [L.PRIMARY_CELL]
    assert not [k for k in _walk_keys(p) if str(k).startswith("ci_clears")]
    assert p["lines"][0].startswith("Primary — 10:00 basket → close: hit ")
    assert len(p["lines"]) == 1 + len(L.SLOTS)
    assert p["primary"] == {"slot": "10:00", "arm": "basket", "horizon": "close"}
    assert len(p["recent"]) == L.RECENT_N and p["as_of"] == max(r["day"] for r in coll.docs.values())
    assert any("No stop is defined" in s for s in p["fine_print"])
    assert any(s.startswith("24 cells are looked at") for s in p["fine_print"])


def test_negative_payload_with_no_rows_or_no_mongo_says_too_few(coll, monkeypatch):
    p = L.payload()
    assert p["ok"] is True and p["lines"][0] == "Primary — 10:00 basket → close: n=0, too few to judge"
    assert p["recent"] == [] and p["as_of"] is None
    monkeypatch.setattr(L, "_coll", lambda: None)
    assert L.payload()["lines"][0].endswith("n=0, too few to judge")


def test_versus_counts_disagreements_with_the_too_few_rule():
    rows = [mk_row(MON, b=BUY, q=SELL, close=0.5), mk_row(FRI, b=BUY, q=BUY, close=0.5),
            mk_row(date(2026, 12, 3), b=SELL, q=BUY, close=0.5)]
    v = L._versus(rows, "10:00", "close")
    assert (v["n_both_called"], v["n_agree"], v["n_disagree"]) == (3, 1, 2)
    assert (v["k_basket_when_disagree"], v["k_qqq_when_disagree"]) == (1, 1)
    assert v["text"] == "n=2, too few to judge"


# ── pins ─────────────────────────────────────────────────────────────────────
def test_typed_copies_equal_the_house_constants():
    from scripts import gajjala_study as GS
    assert L.MIN_GRADED == GS.MIN_CLUSTERS
    assert L.PLACEBO_DRAWS == GS.BOOT_DRAWS and L.PLACEBO_SEED == GS.BOOT_SEED
    assert L.GRADE_SETTLE_SEC == GC.STALE_AFTER_SEC


def test_engine_contract_when_the_engine_has_landed(monkeypatch):
    """The names this module reads from the engine exist with the values the stub uses (skips until be-engine lands)."""
    from pathlib import Path
    if not (Path(L.__file__).parent / "qqq_flow.py").exists():
        pytest.skip("orderflow/qqq_flow.py lands with be-engine")
    monkeypatch.delitem(sys.modules, "orderflow.qqq_flow", raising=False)
    monkeypatch.delattr(orderflow, "qqq_flow", raising=False)
    import importlib
    real = importlib.import_module("orderflow.qqq_flow")
    stub = engine_stub()
    for name in ("SETTLE_SEC", "START_BY_SEC", "RIDER_PHASE_SEC", "BUCKET_SEC", "READ_WORDS", "LABEL"):
        assert getattr(real, name) == getattr(stub, name), name
    for fn in ("build_read", "symbols_for", "run_pass", "latest_read", "pull_hop"):
        assert callable(getattr(real, fn)), fn


# ── resolve_pending / nightly ────────────────────────────────────────────────
def _fake_fetch(calls, *, minute=None, daily=None, fail_minute=False):
    from daytrading import data as DD

    def fetch(symbol, d0, d1, cb=None, *, multiplier=1, timespan="minute", adjusted=True):
        calls.append((symbol, d0, timespan, adjusted))
        if timespan == "minute":
            DD._LAST_FETCH.failed = bool(fail_minute)
            return None if fail_minute else (minute or {}).get(d0)
        DD._LAST_FETCH.failed = False
        return (daily or {}).get(d0)
    return fetch


def test_resolve_pending_grades_with_one_minute_fetch_per_day(coll, monkeypatch):
    from daytrading import data as DD
    for slot, when in (("09:25", (9, 27, 10)), ("10:00", (10, 2, 41))):
        r = mk_row(MON, slot)
        r["grade"] = {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}
        r["available_at"] = at(MON, *when).isoformat()
        coll.docs[r["_id"]] = r
    calls = []
    monkeypatch.setattr(DD, "_fetch_massive_minute", _fake_fetch(
        calls, minute={MON: minute_bars(MON, [(9, 28, 640.0), (10, 3, 642.0)])},
        daily={MON: daily_bar(MON, 646.74, 644.16)}))
    out = L.resolve_pending(at(MON, 17, 10))
    assert out == {"ok": True, "graded_close": 2, "graded_next_open": 0, "late": 0, "no_entry": 0, "pending": 2}
    assert [c for c in calls if c[2] == "minute"] == [("QQQ", MON, "minute", True)]
    assert [c for c in calls if c[2] == "day"] == [("QQQ", MON, "day", True)]
    g = coll.docs["2026-12-07|10:00"]["grade"]
    assert g["entry"]["px"] == 642.0 and g["close"]["px"] == 644.16
    assert g["close"]["ret_pct"] == round(100 * (644.16 - 642.0) / 642.0, 4)
    calls.clear()
    assert L.resolve_pending(at(MON, 17, 15))["graded_close"] == 0
    assert not [c for c in calls if c[2] == "minute"]                     # the entry is kept, not re-fetched


def test_negative_resolve_pending_failed_minute_fetch_stays_pending(coll, monkeypatch):
    from daytrading import data as DD
    r = mk_row(MON)
    r["grade"] = {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}
    coll.docs[r["_id"]] = r
    monkeypatch.setattr(DD, "_fetch_massive_minute", _fake_fetch([], fail_minute=True,
                                                                  daily={MON: daily_bar(MON, 1.0, 644.0)}))
    out = L.resolve_pending(at(MON, 20, 30))
    assert out["pending"] == 2 and out["no_entry"] == 0 and out["graded_close"] == 0
    assert coll.docs[r["_id"]]["grade"]["close"] == {"state": "pending"}


def test_negative_resolve_pending_before_the_settle_makes_no_fetch(coll):
    r = mk_row(MON)
    r["grade"] = {"entry": None, "close": {"state": "pending"}, "next_open": {"state": "pending"}}
    coll.docs[r["_id"]] = r
    out = L.resolve_pending(at(MON, 15, 0))                       # the autouse refuser would raise on any fetch
    assert out["pending"] == 2


def test_negative_resolve_pending_no_mongo():
    assert L.resolve_pending(at(MON, 17, 10)) == {"ok": False, "reason": "no mongo"}


def test_nightly_runs_the_final_pass_then_the_grade_and_never_raises(monkeypatch, _hermetic):
    order = []
    monkeypatch.setattr(_hermetic, "run_pass", lambda **kw: order.append(("run_pass", kw)) or {"ran": True})
    monkeypatch.setattr(L, "resolve_pending", lambda now=None: order.append(("resolve", now)) or {"ok": True})
    out = L.nightly()
    assert [o[0] for o in order] == ["run_pass", "resolve"] and order[0][1]["final"] is True
    assert out == {"final_pass": {"ran": True}, "ledger": {"ok": True}}

    def boom(**kw):
        raise RuntimeError("engine down")
    monkeypatch.setattr(_hermetic, "run_pass", boom)
    monkeypatch.setattr(L, "resolve_pending", lambda now=None: (_ for _ in ()).throw(ValueError("x")))
    out = L.nightly()
    assert out["final_pass"] == {"ran": False, "reason": "error: RuntimeError"}
    assert out["ledger"] == {"ok": False, "reason": "error: ValueError"}


# ── the history.py rider ─────────────────────────────────────────────────────
class _Client:
    def __init__(self, *a, **k):
        self.admin = SimpleNamespace(command=lambda *a, **k: {"ok": 1})

    def __getitem__(self, name):
        return SimpleNamespace(orderflow_observations=_FindAll())


class _FindAll:
    def find(self, q=None):
        return _Limit()


class _Limit(list):
    def limit(self, n):
        return []


def _run_history(monkeypatch, *, ok: bool, rider):
    import pymongo
    if ok:
        monkeypatch.setattr(pymongo, "MongoClient", _Client)
    fake = types.ModuleType("orderflow.qqq_flow_ledger")
    fake.nightly = rider
    monkeypatch.setitem(sys.modules, "orderflow.qqq_flow_ledger", fake)
    monkeypatch.setattr(orderflow, "qqq_flow_ledger", fake, raising=False)
    monkeypatch.delitem(sys.modules, "orderflow.history", raising=False)
    with pytest.raises(SystemExit) as ex:
        runpy.run_module("orderflow.history", run_name="__main__")
    return ex.value.code


@pytest.mark.parametrize("ok,code", [(True, 0), (False, 1)])
def test_history_rider_calls_nightly_once_after_the_old_resolve(monkeypatch, caplog, ok, code):
    seen = []
    caplog.set_level("INFO", logger="orderflow.history")
    assert _run_history(monkeypatch, ok=ok, rider=lambda: seen.append(
        [r.getMessage() for r in caplog.records if r.getMessage().startswith("ORDERFLOW-LEDGER")])) == code
    assert len(seen) == 1 and len(seen[0]) == 1                   # once, and after the old ledger's log line


@pytest.mark.parametrize("ok,code", [(True, 0), (False, 1)])
def test_negative_a_raising_rider_leaves_the_exit_code_alone(monkeypatch, ok, code):
    def boom():
        raise RuntimeError("ledger down")
    assert _run_history(monkeypatch, ok=ok, rider=boom) == code


def test_history_rider_source_order():
    """The rider sits after `r = resolve_pending()` and the exit line stays the last line, untouched."""
    from pathlib import Path
    src = (Path(L.__file__).parent / "history.py").read_text(encoding="utf-8")
    main = src[src.index('if __name__ == "__main__":'):]
    assert main.index("r = resolve_pending()") < main.index("qqq_flow_ledger.nightly()")
    assert main.count("qqq_flow_ledger.nightly()") == 1
    assert main.rstrip().splitlines()[-1].strip() == 'sys.exit(0 if r.get("ok") else 1)'


def test_a_real_engine_read_lands_in_the_row_when_the_engine_has_landed(coll, clock, monkeypatch):
    """Cross-package: the engine's own build_read (pure) → record → the row carries its numbers (skips until
    be-engine lands)."""
    from pathlib import Path
    if not (Path(L.__file__).parent / "qqq_flow.py").exists():
        pytest.skip("orderflow/qqq_flow.py lands with be-engine")
    monkeypatch.delitem(sys.modules, "orderflow.qqq_flow", raising=False)
    monkeypatch.delattr(orderflow, "qqq_flow", raising=False)
    import importlib
    QF = importlib.import_module("orderflow.qqq_flow")

    def bucket(bs, ss, px):
        return {"bs": bs, "ss": ss, "zs": 0, "bu": bs * px, "su": ss * px, "zu": 0, "n": 10, "qn": 10, "qq": 10,
                "qm": 0, "qu": 0, "vs": bs + ss, "pv": (bs + ss) * px, "kn": 0, "kbu": 0, "ksu": 0, "kzu": 0,
                "px": px}
    states = {"QQQ": {"cursor": "10:00", "prev_close": 590.0, "b": {"0955": bucket(900, 100, 600.0)}},
              "NVDA": {"cursor": "10:00", "prev_close": 180.0, "b": {"0955": bucket(800, 200, 181.0)}},
              "MSFT": {"cursor": "09:55", "prev_close": 480.0, "b": {}}}
    basket = {"as_of": "2026-12-04", "source": "live", "note": None, "fresh": True, "lookahead": False,
              "sessions_old": 0, "n": 2, "covered_weight_pct": 11.49, "left_out": [], "text": "weights",
              "names": [{"symbol": "NVDA", "group": "chips", "weight_pct": 5.746, "w": 0.5},
                        {"symbol": "MSFT", "group": "platforms", "weight_pct": 5.742, "w": 0.5}],
              "groups": {"chips": {"label": "🔌 Chips", "symbols": ["NVDA"], "weight_pct": 5.746}}}
    clock["now"] = at(MON, 10, 2, 41)
    assert L.write_slots(MON, at(MON, 10, 15, 1), basket, states) == ["09:25", "10:00"]
    row = coll.docs["2026-12-07|10:00"]
    assert row["qqq"]["px"] == 600.0 and row["qqq"]["prev_close"] == 590.0 and row["qqq"]["word"] == QF.READ_WORDS[0]
    assert row["basket"]["word"] == QF.READ_WORDS[0] and row["n_ok"] == 1 and row["names_behind"] == ["MSFT"]
    assert row["basket"]["n_pos"] == 1 and row["weights"] == {"as_of": "2026-12-04", "source": "live",
                                                              "fresh": True, "pit": True}
    assert L.call_of(row, "basket") == 1 and L.call_of(row, "price") == 1
    assert {n["s"] for n in row["names"]} == {"NVDA", "MSFT"} and row["agreement"] == "agree"
