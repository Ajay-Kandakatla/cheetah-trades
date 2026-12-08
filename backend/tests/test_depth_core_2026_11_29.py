"""📖 Order book core — `orderflow/depth.py` (spec 3.2-3.4, 3.9, 3.10; package be-core, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please"

🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). DISPLAY ONLY, UNMEASURED, READ-ONLY.

Pins the Book engine on both row readings (C5), trim / venues (C5, C7), the per-second numbers, the heat
columns, the NaN scrub, the served words, the IBKR message table (C2, C6), the payload builders (C1, C8, C9d),
the deterministic fake feed (synthetic + replay, incl. the state-only story of `replay_states.jsonl`, C1), and
the factory / import allowlist. Negative cases are marked N. No test sleeps, no socket is opened.
"""
from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import math
import os
import subprocess
import sys
import types
import zlib
from pathlib import Path

import pytest

from orderflow import depth as D
from orderflow.depth import Book, DepthOp

BACKEND = Path(__file__).resolve().parents[1]
SRC = BACKEND / "orderflow" / "depth.py"
FIX = Path(__file__).resolve().parent / "fixtures" / "depth"
SMALL = FIX / "replay_small.jsonl"
STATES = FIX / "replay_states.jsonl"

B_WORD = "bo" + "unce"
E_WORD = "ed" + "ge"
RO_KEY = "read" + "_only"


def _strict(txt: str):
    def refuse(c):
        raise ValueError(c)

    return json.loads(txt, parse_constant=refuse)


def ins(pos, side, price, size=100.0, mm="NSDQ"):
    return DepthOp(pos, D.OP_INSERT, side, price, size, mm)


def upd(pos, side, price, size=100.0, mm="NSDQ"):
    return DepthOp(pos, D.OP_UPDATE, side, price, size, mm)


def dele(pos, side, price=0.0, size=0.0, mm=""):
    return DepthOp(pos, D.OP_DELETE, side, price, size, mm)


def prices(rows):
    return [r.price for r in rows]


class RecSink(D.DepthSink):
    """Records every call; optionally feeds shift Books per symbol."""

    def __init__(self, feed: bool = False, num_rows: int = D.NUM_ROWS_DEFAULT, rule: str = D.ROW_RULE_SHIFT):
        self.calls = []
        self.books = {}
        self.feed = feed
        self.num_rows = num_rows
        self.rule = rule

    def book(self, sym):
        if sym not in self.books:
            self.books[sym] = Book(sym, self.num_rows, self.rule)
        return self.books[sym]

    def on_ops(self, symbol, ops):
        self.calls.append(("ops", symbol, list(ops)))
        if self.feed:
            b = self.book(symbol)
            for op in ops:
                b.apply(op, 1.0)

    def on_reset(self, symbol):
        self.calls.append(("reset", symbol))
        if self.feed:
            self.book(symbol).reset(1.0)

    def on_error(self, symbol, code, text):
        self.calls.append(("err", symbol, code, text))

    def on_conn(self, up, code=None, text=""):
        self.calls.append(("conn", up))


def _sub(p, *syms, num_rows=D.NUM_ROWS_DEFAULT, ref=None):
    async def go():
        for s in syms:
            await p.subscribe(s, num_rows, ref)

    asyncio.run(go())


# ---------------------------------------------------------------------------------------------------------------
# Book — rule shift (IB's words)
# ---------------------------------------------------------------------------------------------------------------


def test_shift_insert_at_zero_shifts_rows_down():
    b = Book("X")
    for i, p in enumerate([10.0, 9.99, 9.98]):
        assert b.apply(ins(i, D.SIDE_BID, p), 1.0)
    assert b.apply(ins(0, D.SIDE_BID, 10.01), 2.0)
    assert prices(b.bids) == [10.01, 10.0, 9.99, 9.98]
    assert b.seq == 4 and b.as_of == 2.0 and b.anomalies == 0


def test_shift_insert_middle_and_end_update_delete():
    b = Book("X")
    b.apply(ins(0, D.SIDE_BID, 10.0), 1)
    b.apply(ins(1, D.SIDE_BID, 9.98), 1)
    b.apply(ins(1, D.SIDE_BID, 9.99), 1)            # middle
    b.apply(ins(3, D.SIDE_BID, 9.97), 1)            # end (position == len) appends
    assert prices(b.bids) == [10.0, 9.99, 9.98, 9.97]
    b.apply(upd(1, D.SIDE_BID, 9.99, 777), 1)       # update in place
    assert b.bids[1] == D.Row(9.99, 777.0, "NSDQ") and len(b.bids) == 4
    b.apply(dele(1, D.SIDE_BID), 1)                 # delete pulls the rows below up
    assert prices(b.bids) == [10.0, 9.98, 9.97]
    assert b.anomalies == 0


def test_side_zero_is_ask_side_one_is_bid():
    b = Book("X")
    b.apply(ins(0, 0, 10.01), 1)
    b.apply(ins(0, 1, 10.00), 1)
    assert prices(b.asks) == [10.01] and prices(b.bids) == [10.0]


def test_N_insert_beyond_end_appends_and_counts_anomaly():
    b = Book("X")
    b.apply(ins(0, 1, 10.0), 1)
    assert b.apply(ins(5, 1, 9.0), 1) is True
    assert prices(b.bids) == [10.0, 9.0] and b.anomalies == 1


def test_N_update_beyond_end_appends_and_counts_anomaly():
    b = Book("X")
    assert b.apply(upd(0, 1, 10.0), 1) and b.anomalies == 0       # position == len: plain append
    assert b.apply(upd(4, 1, 9.0), 1) and b.anomalies == 1


def test_N_delete_beyond_end_changes_nothing_and_counts_one():
    b = Book("X")
    b.apply(ins(0, 1, 10.0), 1)
    seq = b.seq
    assert b.apply(dele(3, 1), 2) is False
    assert prices(b.bids) == [10.0] and b.anomalies == 1 and b.seq == seq


@pytest.mark.parametrize("op", [
    DepthOp(0, 0, 1, float("nan"), 100.0, "A"),
    DepthOp(0, 0, 1, float("inf"), 100.0, "A"),
    DepthOp(0, 0, 1, 0.0, 100.0, "A"),
    DepthOp(0, 0, 1, -1.0, 100.0, "A"),
    DepthOp(0, 0, 1, 10.0, -1.0, "A"),
    DepthOp(0, 0, 1, 10.0, float("nan"), "A"),
    DepthOp(0, 1, 1, 10.0, float("-inf"), "A"),
    DepthOp(0, 3, 1, 10.0, 100.0, "A"),
    DepthOp(0, 0, 2, 10.0, 100.0, "A"),
    DepthOp(-1, 0, 1, 10.0, 100.0, "A"),
    DepthOp(1.5, 0, 1, 10.0, 100.0, "A"),
    DepthOp("1", 0, 1, 10.0, 100.0, "A"),
    DepthOp(True, 0, 1, 10.0, 100.0, "A"),
    DepthOp(D.ROWS_HARD_MAX + 1, 0, 1, 10.0, 100.0, "A"),
])
@pytest.mark.parametrize("rule", D.ROW_RULES)
def test_N_bad_ops_rejected_book_untouched(op, rule):
    b = Book("X", rule=rule)
    b.apply(ins(0, 1, 10.0), 1)
    before = (b.bids, b.asks, b.seq, b.as_of)
    assert b.apply(op, 99.0) is False
    assert (b.bids, b.asks, b.seq, b.as_of) == before
    assert b.anomalies == 1


def test_delete_price_and_size_are_ignored():
    for rule in D.ROW_RULES:
        b = Book("X", rule=rule)
        b.apply(ins(0, 1, 10.0), 1)
        assert b.apply(DepthOp(0, D.OP_DELETE, 1, float("nan"), -5.0, "zz"), 1) is True
        assert b.bids == [] and b.anomalies == 0


def test_bad_rule_or_rows_raise():
    with pytest.raises(ValueError):
        Book("X", rule="shfit")
    with pytest.raises(ValueError):
        Book("X", num_rows=0)


# ---------------------------------------------------------------------------------------------------------------
# Book — rule overwrite (C5)
# ---------------------------------------------------------------------------------------------------------------


def _three_then_insert_zero():
    return [ins(0, 1, 10.0), ins(1, 1, 9.99), ins(2, 1, 9.98), ins(0, 1, 10.01)]


def test_C5_overwrite_insert_at_occupied_position_replaces():
    """C5: the P5 case — insert at 0 on a 3-row side leaves 3 rows under `overwrite`."""
    b = Book("X", rule=D.ROW_RULE_OVERWRITE)
    for op in _three_then_insert_zero():
        assert b.apply(op, 1)
    assert prices(b.bids) == [10.01, 9.99, 9.98]


def test_C5_overwrite_update_and_delete_pop_only_that_key():
    """C5"""
    b = Book("X", rule=D.ROW_RULE_OVERWRITE)
    for op in [ins(0, 1, 10.0), ins(1, 1, 9.99), ins(2, 1, 9.98)]:
        b.apply(op, 1)
    b.apply(upd(1, 1, 9.99, 555), 1)
    assert b.bids[1].size == 555.0 and len(b.bids) == 3
    assert b.apply(dele(1, 1), 1)
    assert prices(b.bids) == [10.0, 9.98]                  # nothing shifted: key 2 is still key 2
    assert b.apply(ins(1, 1, 9.995), 1)
    assert prices(b.bids) == [10.0, 9.995, 9.98]
    assert b.apply(dele(7, 1), 1) is False and b.anomalies == 1


def test_C5_overwrite_lists_rows_in_ascending_position():
    """C5: not dict insertion order."""
    b = Book("X", rule=D.ROW_RULE_OVERWRITE)
    b.apply(ins(2, 1, 9.98), 1)
    b.apply(ins(0, 1, 10.0), 1)
    b.apply(ins(1, 1, 9.99), 1)
    assert prices(b.bids) == [10.0, 9.99, 9.98]


def test_C5_N_same_ops_four_rows_shift_three_rows_overwrite():
    """C5 N: the two readings differ on the same op list."""
    s, o = Book("X", rule=D.ROW_RULE_SHIFT), Book("X", rule=D.ROW_RULE_OVERWRITE)
    for op in _three_then_insert_zero():
        s.apply(op, 1)
        o.apply(op, 1)
    assert len(s.bids) == 4 and len(o.bids) == 3


# ---------------------------------------------------------------------------------------------------------------
# trim / reset / max_rows (C5)
# ---------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("rule", D.ROW_RULES)
def test_C5_trim_cuts_rows_past_num_rows(rule):
    """C5: trim runs at the second boundary; it cuts and counts."""
    b = Book("X", num_rows=3, rule=rule)
    for i in range(5):
        b.apply(ins(i, 1, 10.0 - i * 0.01), 1)
    seq = b.seq
    assert b.trim() == 2
    assert len(b.bids) == 3 and b.overflow == 2 and b.seq == seq + 1
    assert b.max_rows == 5                     # remembers the longest side, held before the trim


@pytest.mark.parametrize("rule", D.ROW_RULES)
def test_C5_N_trim_at_or_under_num_rows_cuts_nothing(rule):
    """C5 N"""
    b = Book("X", num_rows=3, rule=rule)
    for i in range(3):
        b.apply(ins(i, 0, 10.0 + i * 0.01), 1)
    seq = b.seq
    assert b.trim() == 0 and b.seq == seq and b.overflow == 0 and len(b.asks) == 3


def test_C5_N_apply_alone_never_trims():
    """C5 N: apply() keeps every row below ROWS_HARD_MAX."""
    n = 4
    b = Book("X", num_rows=n)
    for i in range(n + 5):
        b.apply(ins(i, 1, 10.0 - i * 0.01), 1)
    assert len(b.bids) == n + 5 and b.overflow == 0


def test_C5_apply_source_never_calls_trim():
    """C5 / G10: Book.apply contains no call to trim."""
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    book = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Book")
    apply = next(n for n in book.body if isinstance(n, ast.FunctionDef) and n.name == "apply")
    names = {getattr(c.func, "attr", getattr(c.func, "id", None)) for c in ast.walk(apply) if isinstance(c, ast.Call)}
    assert "trim" not in names


def test_rows_hard_max_is_a_memory_bound_in_shift():
    b = Book("X")
    for i in range(D.ROWS_HARD_MAX + 3):
        b.apply(ins(0, 1, 1000.0 - i * 0.01), 1)
    assert len(b.bids) == D.ROWS_HARD_MAX


def test_reset_empties_both_sides_and_moves_seq():
    for rule in D.ROW_RULES:
        b = Book("X", rule=rule)
        b.apply(ins(0, 1, 10.0), 1)
        b.apply(ins(0, 0, 10.01), 1)
        seq = b.seq
        b.reset(5.0)
        assert b.bids == [] and b.asks == [] and b.seq == seq + 1 and b.as_of == 5.0


# ---------------------------------------------------------------------------------------------------------------
# levels / venues / sane
# ---------------------------------------------------------------------------------------------------------------


def test_levels_merge_venues_drop_zero_sort_and_cum():
    b = Book("X")
    for op in [ins(0, 1, 10.0, 100, "ARCA"), ins(1, 1, 10.0, 300, "NSDQ"), ins(2, 1, 9.99, 0, "BATS"),
               ins(3, 1, 9.98, 50, "NSDQ"), ins(0, 0, 10.02, 70, ""), ins(0, 0, 10.01, 30, "ARCA")]:
        b.apply(op, 1)
    bids, asks = b.levels(D.SIDE_BID), b.levels(D.SIDE_ASK)
    assert bids == [
        {"price": 10.0, "size": 400.0, "cum": 400.0, "venues": [{"mm": "NSDQ", "size": 300.0}, {"mm": "ARCA", "size": 100.0}]},
        {"price": 9.98, "size": 50.0, "cum": 450.0, "venues": [{"mm": "NSDQ", "size": 50.0}]},
    ]
    assert [lv["price"] for lv in asks] == [10.01, 10.02]
    assert asks[1]["venues"] == [] and asks[1]["cum"] == 100.0


def test_levels_venue_tie_sorts_mm_ascending():
    b = Book("X")
    b.apply(ins(0, 1, 10.0, 100, "NSDQ"), 1)
    b.apply(ins(1, 1, 10.0, 100, "ARCA"), 1)
    assert [v["mm"] for v in b.levels(D.SIDE_BID)[0]["venues"]] == ["ARCA", "NSDQ"]


def test_C7_venues_sorted_distinct_both_sides():
    """C7"""
    b = Book("X")
    for op in [ins(0, 1, 10.0, 100, "NSDQ"), ins(1, 1, 9.99, 100, "ARCA"), ins(0, 0, 10.01, 100, "NSDQ"),
               ins(1, 0, 10.02, 100, "BATS")]:
        b.apply(op, 1)
    assert b.venues() == ["ARCA", "BATS", "NSDQ"]


def test_C7_N_empty_mm_and_zero_size_add_nothing_empty_book_empty_list():
    """C7 N"""
    assert Book("X").venues() == []
    b = Book("X")
    b.apply(ins(0, 1, 10.0, 100, ""), 1)
    b.apply(ins(1, 1, 9.99, 0, "IEX"), 1)
    assert b.venues() == []


def test_sane_true_ordered_false_out_of_order():
    b = Book("X")
    for i, p in enumerate([10.0, 9.99, 9.98]):
        b.apply(ins(i, 1, p), 1)
    assert b.sane()
    b.apply(ins(3, 1, 10.5), 1)
    assert not b.sane()
    a = Book("X")
    a.apply(ins(0, 0, 10.02), 1)
    a.apply(ins(1, 0, 10.01), 1)
    assert not a.sane()


def test_N_locked_or_crossed_touch_is_still_sane_and_zero_rows_skipped():
    b = Book("X")
    b.apply(ins(0, 1, 10.02), 1)
    b.apply(ins(0, 0, 10.00), 1)        # crossed across venues
    assert b.sane()
    b.apply(ins(1, 1, 11.0, 0.0), 1)     # out-of-order row with size 0 is ignored
    assert b.sane()


# ---------------------------------------------------------------------------------------------------------------
# aggregate
# ---------------------------------------------------------------------------------------------------------------


def lv(price, size):
    return {"price": price, "size": size, "cum": 0.0, "venues": []}


def test_aggregate_totals_over_exactly_agg_levels_and_sign():
    bids = [lv(100 - i * 0.01, 100.0) for i in range(D.AGG_LEVELS + 5)]
    asks = [lv(100.01 + i * 0.01, 50.0) for i in range(D.AGG_LEVELS + 5)]
    a = D.aggregate(bids, asks, None, None)
    assert a["levels"] == D.AGG_LEVELS
    assert a["bid_total"] == 100.0 * D.AGG_LEVELS and a["ask_total"] == 50.0 * D.AGG_LEVELS
    assert a["imbalance_pct"] == round(100 * (1000 - 500) / 1500, 1) and a["imbalance_pct"] > 0
    b = D.aggregate(asks, bids, None, None)
    assert b["imbalance_pct"] < 0
    assert a["note"] == D.PULLED_NOTE


def test_N_aggregate_empty_both_sides_gives_none():
    a = D.aggregate([], [], [], [])
    assert a["imbalance_pct"] is None and a["bid_total"] == 0.0 and a["largest_bid"] == []


def test_aggregate_largest_size_order_ties_nearer_touch():
    bids = [lv(10.0, 100), lv(9.99, 500), lv(9.98, 300), lv(9.97, 500), lv(9.96, 300)]
    a = D.aggregate(bids, [], None, None)
    assert a["largest_bid"] == [{"price": 9.99, "size": 500}, {"price": 9.97, "size": 500}, {"price": 9.98, "size": 300}]


def test_aggregate_added_pulled():
    before_b = [lv(10.0, 100), lv(9.99, 200), lv(9.98, 300)]
    now_b = [lv(10.0, 400), lv(9.99, 50), lv(9.98, 300)]
    before_a = [lv(10.01, 100), lv(10.02, 100)]
    now_a = [lv(10.01, 0.0 + 60), lv(10.02, 300)]
    a = D.aggregate(now_b, now_a, before_b, before_a)
    assert a["added_bid"] == 300.0 and a["pulled_bid"] == 150.0
    assert a["added_ask"] == 200.0 and a["pulled_ask"] == 40.0


def test_N_aggregate_level_that_only_scrolled_out_adds_nothing():
    """A one-tick move: the far bid level left the row window; a new near level arrived — the far one is not 'pulled'."""
    before_b = [lv(10.0, 100), lv(9.99, 100), lv(9.98, 100)]
    now_b = [lv(10.01, 100), lv(10.0, 100), lv(9.99, 100)]        # 9.98 scrolled out of view
    before_a = [lv(10.02, 100), lv(10.03, 100), lv(10.04, 100)]
    now_a = [lv(10.02, 100), lv(10.03, 100), lv(10.04, 100), lv(10.05, 100)]   # 10.05 scrolled into view
    a = D.aggregate(now_b, now_a, before_b, before_a)
    assert a["pulled_bid"] == 0.0 and a["added_bid"] == 100.0       # only the new 10.01 counts
    assert a["added_ask"] == 0.0 and a["pulled_ask"] == 0.0


def test_N_aggregate_no_previous_gives_four_none():
    a = D.aggregate([lv(10, 1)], [lv(11, 1)], None, None)
    assert [a[k] for k in ("added_bid", "pulled_bid", "added_ask", "pulled_ask")] == [None] * 4


# ---------------------------------------------------------------------------------------------------------------
# Heat
# ---------------------------------------------------------------------------------------------------------------


def test_heat_quiet_book_reuses_same_arrays_and_wire_shape():
    bids = [lv(10.0, 100), lv(9.99, 200)]
    asks = [lv(10.01, 300)]
    c1 = D.heat_column(100, bids, asks, 7, None)
    assert list(c1.bp) == [9.99, 10.0] and list(c1.bs) == [200.0, 100.0]
    c2 = D.heat_column(101, bids, asks, 7, c1)
    assert c2.bp is c1.bp and c2.bs is c1.bs and c2.ap is c1.ap and c2.as_ is c1.as_ and c2.t == 101
    c3 = D.heat_column(102, bids, asks, 8, c2)
    assert c3.bp is not c2.bp
    w = D.col_wire(c1)
    assert list(w) == ["t", "dt", "bp", "bs", "ap", "as"]
    assert w == {"t": 100, "dt": 1, "bp": [9.99, 10.0], "bs": [200.0, 100.0], "ap": [10.01], "as": [300.0]}


def test_downsample_mean_missing_price_counts_zero_and_grid():
    cols = [
        D.heat_column(1000, [lv(10.0, 100)], [lv(10.01, 50)], 1, None),
        D.heat_column(1001, [lv(10.0, 300), lv(9.99, 40)], [], 2, None),
        D.heat_column(1015, [lv(10.0, 10)], [], 3, None),
    ]
    out = D.downsample(cols, 15)
    assert [c["t"] for c in out] == [990, 1005]                   # 1000 // 15 = 66 -> 990; 1015 // 15 = 67 -> 1005
    assert all(c["t"] % 15 == 0 and c["dt"] == 15 for c in out)
    first = out[0]
    assert first["bp"] == [9.99, 10.0] and first["bs"] == [20.0, 200.0]
    assert first["ap"] == [10.01] and first["as"] == [25.0]
    assert out[1]["bs"] == [10.0]


def test_pick_step_fits_history_max_cols():
    assert D.pick_step(100, None) == 1
    assert D.pick_step(D.HISTORY_MAX_COLS, None) == 1
    s = D.pick_step(D.HISTORY_MAX_S, None)
    assert math.ceil(D.HISTORY_MAX_S / s) <= D.HISTORY_MAX_COLS
    assert math.ceil(D.HISTORY_MAX_S / (s - 1)) > D.HISTORY_MAX_COLS          # the smallest such
    assert D.pick_step(100, 15) == 15
    assert D.pick_step(100, 0) == 1 and D.pick_step(100, -4) == 1


# ---------------------------------------------------------------------------------------------------------------
# clean / dumps
# ---------------------------------------------------------------------------------------------------------------


def test_clean_dumps_scrub_nested_nan_inf():
    o = {"a": float("nan"), "b": [1.0, float("inf"), (float("-inf"), 2)], "c": {"d": float("nan")}, "e": "x"}
    txt = D.dumps(o)
    assert _strict(txt) == {"a": None, "b": [1.0, None, [None, 2]], "c": {"d": None}, "e": "x"}
    assert " " not in txt


def test_N_plain_json_dumps_emits_nan():
    """Why the scrub exists."""
    assert "NaN" in json.dumps({"a": float("nan")})
    with pytest.raises(ValueError):
        _strict(json.dumps({"a": float("nan")}))


# ---------------------------------------------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------------------------------------------


def test_the_five_strings_of_the_ask_are_byte_exact():
    assert D.FAKE_BANNER == "FAKE FEED"
    assert D.WORDS["not_connected"] == "not connected — IB Gateway not running"
    assert D.WORDS["no_subscription"] == "no depth subscription on the IBKR account"
    assert D.limit_words(3) == "depth limit reached (3 symbols) — oldest dropped"
    assert D.HONESTY == ("resting orders on lit venues only — about half of US volume trades off-exchange; orders can "
                         "be pulled (spoofing); UNMEASURED — no study says the book predicts price")


def test_every_state_but_ok_has_words_and_new_constants_non_empty():
    for s in D.STATES:
        if s == D.STATE_OK:
            assert D.state_words(s) is None and s not in D.WORDS
        else:
            assert isinstance(D.WORDS[s], str) and D.WORDS[s]
            assert D.state_words(s)
    for c in (D.COVERAGE, D.PULLED_NOTE, D.SANITY_NOTE, D.GATEWAY_READ_ONLY, D.CORE_MISMATCH, D.TASK_DEAD,
              D.PROVIDER_PROBLEM, D.ROW_RULE_PROBLEM):
        assert isinstance(c, str) and c
    assert D.WORDS["evicted"] == D.limit_words(D.MAX_SYMBOLS_DEFAULT)
    assert D.state_words("evicted", 5) == D.limit_words(5)
    assert D.WORDS["service_down"] == "depth service not running"


def test_N_no_string_literal_carries_banned_words():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.lower()
            assert B_WORD not in low, node.value
            assert E_WORD not in low, node.value


# ---------------------------------------------------------------------------------------------------------------
# norm_symbol / env
# ---------------------------------------------------------------------------------------------------------------


def test_norm_symbol():
    assert D.norm_symbol("aapl") == "AAPL"
    assert D.norm_symbol(" brk.b ") == "BRK.B"
    assert D.norm_symbol("BF-B") == "BF-B"


@pytest.mark.parametrize("raw", ["", "   ", "../x", "ABCDEFGHIJK", "1ABC", "AA PL", None, 5, "AAPL\nX", "A$"])
def test_N_norm_symbol_rejects(raw):
    assert D.norm_symbol(raw) is None


def test_env_provider():
    assert D.env_provider({}) == ("fake", None)
    assert D.env_provider({"DEPTH_PROVIDER": "ibkr"}) == ("ibkr", None)
    assert D.env_provider({"DEPTH_PROVIDER": " IBKR "}) == ("ibkr", None)


def test_N_env_provider_unknown_value_falls_back_with_words():
    p, words = D.env_provider({"DEPTH_PROVIDER": "ibkrr"})
    assert p == "fake" and words == "unknown DEPTH_PROVIDER 'ibkrr' — using the fake feed"


def test_C5_env_row_rule():
    """C5"""
    assert D.env_row_rule({}) == ("shift", None)
    assert D.env_row_rule({"DEPTH_ROW_RULE": "overwrite"}) == ("overwrite", None)
    rule, words = D.env_row_rule({"DEPTH_ROW_RULE": "shfit"})
    assert rule == "shift" and words == "unknown DEPTH_ROW_RULE 'shfit' — using shift"


def test_env_int_clamps_and_survives_junk():
    assert D.env_int("N", 3, 1, 60, {}) == 3
    assert D.env_int("N", 3, 1, 60, {"N": "7"}) == 7
    assert D.env_int("N", 3, 1, 60, {"N": "0"}) == 1
    assert D.env_int("N", 3, 1, 60, {"N": "61"}) == 60
    assert D.env_int("N", 3, 1, 60, {"N": "junk"}) == 3
    assert D.env_int("N", 3, 1, 60, {"N": "2.5"}) == 3


# ---------------------------------------------------------------------------------------------------------------
# classify_ib_error (3.4)
# ---------------------------------------------------------------------------------------------------------------

TABLE = [
    (100, "pacing", "none", "conn"),
    (200, "unknown_symbol", "drop_symbol", "symbol"),
    (309, "ib_limit", "drop_symbol", "symbol"),
    (316, "halted", "resubscribe_symbol", "symbol"),
    (317, None, "none", "symbol"),
    (326, "client_id", "none", "conn"),
    (354, "no_subscription", "none", "symbol"),
    (10090, "no_subscription", "none", "symbol"),
    (10186, "no_subscription", "none", "symbol"),
    (10197, "competing", "none", "conn"),
    (502, "not_connected", "none", "conn"),
    (504, "not_connected", "none", "conn"),
    (1300, "not_connected", "none", "conn"),
    (1100, "upstream_down", "none", "conn"),
    (2110, "upstream_down", "none", "conn"),
    (1101, None, "resubscribe_all", "conn"),
    (1102, None, "resubscribe_all", "conn"),
] + [(c, None, "ignore", "conn") for c in (2103, 2104, 2105, 2106, 2108, 2158)]


@pytest.mark.parametrize("code,state,action,scope", TABLE)
def test_classify_every_code_row(code, state, action, scope):
    v = D.classify_ib_error(code, "whatever text")
    assert v == D.IbVerdict(state, action, scope)
    assert D.classify_ib_error(code, "x", has_symbol=False) == v      # code rows carry a fixed scope


def test_C2_317_is_words_only_and_no_reset_book_action():
    """C2: 317 -> (None, 'none', 'symbol'); N: no verdict anywhere carries `reset_book`."""
    assert D.classify_ib_error(317, "Market depth data has been RESET.") == D.IbVerdict(None, "none", "symbol")
    assert "reset_book" not in D.ACTIONS
    for code in list(D._CODE_TABLE) + [1, 2152, 99999]:
        assert D.classify_ib_error(code, "a market data permissions not subscribed text").action != "reset_book"
    assert "reset_book" not in SRC.read_text(encoding="utf-8")


def test_C6_note_class_text_is_a_note_never_no_subscription():
    """C6: a 2152-class text -> state None, action note; N: it is NOT no_subscription."""
    v = D.classify_ib_error(2152, "Need additional market data permissions for some exchanges")
    assert v == D.IbVerdict(None, "note", "symbol")
    assert v.state != "no_subscription"
    assert D.classify_ib_error(2152, "Need additional market data permissions", has_symbol=False).scope == "conn"
    assert D.classify_ib_error(10089, "Requested market data requires additional subscription for API").action == "note"
    assert D.classify_ib_error(10092, "Deep market data is not supported for this combination").action == "note"


def test_C6_unknown_code_with_not_subscribed_text_and_row_order():
    """C6: the `not subscribed` row is tested first."""
    assert D.classify_ib_error(4242, "Requested market data is not subscribed").state == "no_subscription"
    both = D.classify_ib_error(4242, "not subscribed; need additional market data permissions")
    assert both == D.IbVerdict("no_subscription", "none", "symbol")


def test_N_farm_codes_never_set_a_state_unknown_code_is_error():
    for c in (2103, 2104, 2105, 2106, 2108, 2158):
        assert D.classify_ib_error(c, "Market data farm connection is OK").state is None
    assert D.classify_ib_error(9999, "something odd") == D.IbVerdict("error", "none", "symbol")
    assert D.classify_ib_error(9999, "something odd", has_symbol=False) == D.IbVerdict("error", "none", "conn")
    assert D.classify_ib_error("junk", None).state == "error"


# ---------------------------------------------------------------------------------------------------------------
# Payloads (3.9)
# ---------------------------------------------------------------------------------------------------------------

BOOK_KEYS = ["symbol", "state", "text", "provider", "fake", "banner", "rev", "seq", "as_of_et", "stale_as_of_et",
             "num_rows", "bids", "asks", "best_bid", "best_ask", "mid", "spread", "spread_pct", "crossed",
             "agg", "book_lean", "col_seq", "venues_seen", "venues_note", "sanity_note", "ib_text", "honesty", "coverage"]
STATUS_KEYS = ["provider", "fake", "banner", "conn", "state", "text", "client_sends_orders", "gateway_read_only",
               "max_symbols", "num_rows", "row_rule", "symbols", "evicted", "sanity", "tasks", "load", "core_rev",
               "info", "problem", "honesty", "uptime_s"]


def _live_book():
    b = Book("AAPL")
    for op in [ins(0, 1, 190.0, 100, "NSDQ"), ins(1, 1, 189.99, 200, "ARCA"), ins(0, 0, 190.02, 300, "NSDQ")]:
        b.apply(op, 1764421234.0)
    return b


def test_C1_book_payload_ok_keys_rev_and_numbers():
    """C1: the book payload carries `rev`; N: no key named `col`."""
    b = _live_book()
    agg = D.aggregate(b.levels(1), b.levels(0), None, None)
    p = D.book_payload("AAPL", state="ok", provider="fake", fake=True, rev="ab:3", book=b, agg=agg, col_seq=9)
    assert list(p) == BOOK_KEYS
    assert "col" not in p
    assert p["rev"] == "ab:3" and p["text"] is None and p["banner"] == "FAKE FEED" and p["seq"] == 3
    assert p["best_bid"] == 190.0 and p["best_ask"] == 190.02 and p["mid"] == 190.01 and p["spread"] == 0.02
    assert p["spread_pct"] == round(100 * 0.02 / 190.01, 3) and p["crossed"] is False
    assert p["venues_seen"] == ["ARCA", "NSDQ"] and p["agg"] is agg and p["col_seq"] == 9
    assert p["as_of_et"].endswith(" ET") and p["stale_as_of_et"] is None
    assert p["honesty"] == D.HONESTY and p["coverage"] == D.COVERAGE
    _strict(D.dumps(p))


@pytest.mark.parametrize("state", [s for s in D.STATES if s != "ok"])
def test_N_book_payload_not_ok_never_carries_levels(state):
    b = _live_book()
    p = D.book_payload("AAPL", state=state, provider="ibkr", fake=False, rev="r", book=b, agg={"x": 1})
    assert p["bids"] == [] and p["asks"] == [] and p["venues_seen"] == [] and p["agg"] is None
    assert isinstance(p["text"], str) and p["text"]
    assert p["best_bid"] is None and p["crossed"] is None and p["banner"] is None
    assert p["as_of_et"] is None and p["stale_as_of_et"].endswith(" ET")


def test_book_payload_crossed_and_text_override():
    b = Book("X")
    b.apply(ins(0, 1, 10.02), 1)
    b.apply(ins(0, 0, 10.00), 1)
    p = D.book_payload("X", state="ok", provider="ibkr", fake=False, rev="r", book=b)
    assert p["crossed"] is True and p["spread"] == -0.02
    q = D.book_payload("X", state="evicted", provider="ibkr", fake=False, rev="r", max_symbols=4)
    assert q["text"] == D.limit_words(4)
    r = D.book_payload("X", state="error", provider="ibkr", fake=False, rev="r", text="custom", ib_text="IBKR 1: x")
    assert r["text"] == "custom" and r["ib_text"] == "IBKR 1: x"


def test_C1_service_down_payload():
    """C1: rev == REV_DOWN, one shape for the FE parser."""
    p = D.service_down_payload("TSLA")
    assert list(p) == BOOK_KEYS and "col" not in p
    assert p["rev"] == D.REV_DOWN == "down"
    assert p["state"] == "service_down" and p["text"] == "depth service not running"
    assert p["bids"] == [] and p["asks"] == [] and p["honesty"] and p["coverage"]
    assert D.service_down_payload(None)["symbol"] is None


def _status(**kw):
    base = dict(provider="fake", fake=True, conn="up", state="ok", max_symbols=3, num_rows=20, row_rule="shift",
                symbols=[], evicted=[], sanity={"shift_violations": 0}, tasks={"provider": "alive"}, load={},
                info={"mode": "synthetic"}, problem=None, uptime_s=1.5)
    base.update(kw)
    return D.status_payload(**base)


def test_C8_status_payload_order_and_honest_read_only_fields():
    """C8: client_sends_orders is False; gateway_read_only is the sentence; N: no `read_only` key."""
    s = _status()
    assert list(s) == STATUS_KEYS
    assert s["client_sends_orders"] is False and D.CLIENT_SENDS_ORDERS is False
    assert s["gateway_read_only"] == D.GATEWAY_READ_ONLY
    assert RO_KEY not in s
    assert s["sanity"] == {"row_rule": "shift", "shift_violations": 0}
    assert s["core_rev"] == D.CORE_REV and s["banner"] == "FAKE FEED" and s["text"] is None
    assert _status(state="not_connected", fake=False)["text"] == "not connected — IB Gateway not running"
    _strict(D.dumps(s))


def test_history_payload_keys():
    cols = D.downsample([D.heat_column(1000, [lv(10, 1)], [], 1, None)], 1)
    h = D.history_payload("AAPL", state="ok", fake=True, step_s=1, cols=cols, col_seq=4)
    assert list(h) == ["symbol", "state", "text", "banner", "step_s", "from", "to", "col_seq", "cols"]
    assert h["from"] == 1000 and h["to"] == 1000 and h["banner"] == "FAKE FEED"
    e = D.history_payload("AAPL", state="waiting", fake=False, step_s=15, cols=[], col_seq=0)
    assert e["from"] is None and e["to"] is None and e["text"] == D.WORDS["waiting"]


# ---------------------------------------------------------------------------------------------------------------
# CORE_REV / with_core_check (C9d)
# ---------------------------------------------------------------------------------------------------------------


def test_C9d_core_rev_is_crc_of_the_file():
    """C9d"""
    assert len(D.CORE_REV) == 8 and all(c in "0123456789abcdef" for c in D.CORE_REV)
    assert D.CORE_REV == "%08x" % (zlib.crc32(SRC.read_bytes()) & 0xFFFFFFFF)


def test_C9d_with_core_check_match():
    """C9d"""
    s = _status(problem="something")
    out = D.with_core_check(s)
    keys = list(out)
    assert keys[keys.index("core_rev") + 1: keys.index("core_rev") + 3] == ["api_core_rev", "core_match"]
    assert out["core_match"] is True and out["problem"] == "something" and out["api_core_rev"] == D.CORE_REV
    assert s.get("core_match") is None                                      # the input is not mutated


def test_C9d_N_with_core_check_mismatch_appends_problem():
    """C9d N"""
    out = D.with_core_check(_status(problem="unknown DEPTH_PROVIDER 'x' — using the fake feed"), mine="00000000")
    assert out["core_match"] is False
    assert out["problem"].startswith("unknown DEPTH_PROVIDER") and D.CORE_MISMATCH in out["problem"]
    assert D.with_core_check(_status(), mine="00000000")["problem"] == D.CORE_MISMATCH


def test_C9d_N_status_without_core_rev_is_a_mismatch():
    """C9d N: an older service sends no core_rev."""
    old = {"provider": "fake", "problem": None}
    out = D.with_core_check(old)
    assert out["core_match"] is False and out["problem"] == D.CORE_MISMATCH and out["api_core_rev"] == D.CORE_REV


# ---------------------------------------------------------------------------------------------------------------
# Fake provider — synthetic
# ---------------------------------------------------------------------------------------------------------------


def _record(seed=D.FAKE_SEED, sym="AAPL", steps=500, **kw):
    p = D.FakeDepthProvider(seed=seed, **kw)
    sink = RecSink()
    p.bind(sink)
    _sub(p, sym)
    for _ in range(steps):
        p.step()
    return sink.calls


def test_fake_deterministic_same_seed_same_ops():
    a, b = _record(), _record()
    assert a == b and len(a) >= 500
    assert _record(sym="TSLA") != a
    assert _record(seed=7) != a


def test_N_fake_does_not_depend_on_hash_seed():
    code = (
        "import asyncio, hashlib\n"
        "from orderflow import depth as D\n"
        "class S(D.DepthSink):\n"
        "    def __init__(self): self.c = []\n"
        "    def on_ops(self, s, ops): self.c.append((s, list(ops)))\n"
        "p = D.FakeDepthProvider(); s = S(); p.bind(s)\n"
        "asyncio.run(p.subscribe('AAPL', 20)); asyncio.run(p.subscribe('TSLA', 20))\n"
        "[p.step() for _ in range(200)]\n"
        "print(hashlib.sha256(repr(s.c).encode()).hexdigest())\n"
    )
    outs = []
    for hs in ("1", "2"):
        env = dict(os.environ, PYTHONHASHSEED=hs, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), env=env, capture_output=True, text=True,
                           check=True)
        outs.append(r.stdout.strip())
    assert outs[0] == outs[1] and len(outs[0]) == 64


def test_fake_validity_property_2000_steps_three_symbols():
    n = 10
    p = D.FakeDepthProvider()
    sink = RecSink(feed=True, num_rows=n)
    p.bind(sink)
    syms = ("AAPL", "TSLA", "NVDA")
    _sub(p, *syms, num_rows=n)
    for _ in range(2000):
        p.step()
        for s in syms:
            b = sink.books[s]
            assert b.sane()
            assert len(b.bids) <= n and len(b.asks) <= n
            assert b.trim() == 0
            if b.bids and b.asks:
                assert b.bids[0].price < b.asks[0].price            # never crossed
    for s in syms:
        b = sink.books[s]
        assert b.anomalies == 0 and b.overflow == 0
        model = p._syms[s]
        assert [(r.price, r.size) for r in b.bids] == [(model.price(r[0]), r[1]) for r in model.bids]
        assert [(r.price, r.size) for r in b.asks] == [(model.price(r[0]), r[1]) for r in model.asks]


def test_fake_never_crossed_after_any_single_op():
    p = D.FakeDepthProvider()
    sink = RecSink()
    p.bind(sink)
    _sub(p, "AAPL", num_rows=5)
    b = Book("AAPL", 5)
    for _ in range(1500):
        p.step()
    for kind, _sym, ops in [c for c in sink.calls if c[0] == "ops"]:
        for op in ops:
            assert b.apply(op, 1.0)
            if b.bids and b.asks:
                assert b.bids[0].price < b.asks[0].price
    assert b.anomalies == 0


def test_fake_feed_moves_the_mid_and_shadow_diverges():
    """The fake feed is written to the shift reading: an overwrite shadow fed the same ops diverges."""
    p = D.FakeDepthProvider()
    sink = RecSink()
    p.bind(sink)
    _sub(p, "AAPL", num_rows=8)
    main, shadow = Book("AAPL", 8, "shift"), Book("AAPL", 8, "overwrite")
    mids = set()
    diverged = 0
    for _ in range(600):
        p.step()
    for c in sink.calls:
        for op in c[2]:
            main.apply(op, 1)
            shadow.apply(op, 1)
        if main.bids and main.asks:
            mids.add(main.bids[0].price)
        if (main.levels(0), main.levels(1)) != (shadow.levels(0), shadow.levels(1)):
            diverged += 1          # in-place updates carry the price, so the shadow heals between shifts
    assert len(mids) > 1
    assert diverged > 0 and main.anomalies == 0 and shadow.anomalies > 0


def test_fake_ref_price_centres_book_and_sub_dollar_tick():
    p = D.FakeDepthProvider()
    sink = RecSink(feed=True)
    p.bind(sink)
    _sub(p, "AAPL", ref=190.0)
    _sub(p, "PENNY", ref=0.5)
    _sub(p, "JUNK", ref=float("nan"))
    p.step()
    a = sink.books["AAPL"]
    assert a.bids[0].price == 190.0 and a.asks[0].price == 190.01 and len(a.bids) == D.NUM_ROWS_DEFAULT
    pen = sink.books["PENNY"]
    assert pen.bids[0].price == 0.5 and pen.asks[0].price == 0.5001
    assert round(pen.bids[0].price - pen.bids[1].price, 6) == 0.0001
    j = sink.books["JUNK"]
    assert j.bids[0].price == D.FAKE_BASE_PRICE
    assert all(r.size % 100 == 0 and r.size > 0 for r in a.bids + a.asks)


def test_C7_fake_default_one_venue_five_when_passed():
    """C7: the default feed shows ONE venue; five codes passed in all appear."""
    p = D.FakeDepthProvider()
    sink = RecSink(feed=True)
    p.bind(sink)
    _sub(p, "AAPL")
    for _ in range(50):
        p.step()
    b = sink.books["AAPL"]
    assert {r.mm for r in b.bids + b.asks} == {D.FAKE_VENUES[0]} and b.venues() == list(D.FAKE_VENUES)
    five = ("NSDQ", "ARCA", "BATS", "MEMX", "IEX")
    q = D.FakeDepthProvider(venues=five)
    s2 = RecSink(feed=True)
    q.bind(s2)
    _sub(q, "AAPL")
    q.step()
    assert set(s2.books["AAPL"].venues()) == set(five)


def test_fake_unsubscribe_and_no_sink_and_info():
    p = D.FakeDepthProvider()
    p.step()                                      # no sink bound: nothing happens, nothing raises
    sink = RecSink()
    p.bind(sink)
    _sub(p, "AAPL")
    assert [c[0] for c in sink.calls] == ["ops"]  # spec 3.3: the opening book arrives inside subscribe()
    asyncio.run(p.unsubscribe("AAPL"))
    p.step()
    assert [c[0] for c in sink.calls] == ["ops"]  # nothing after the unsubscribe
    info = p.info()
    assert info["mode"] == "synthetic" and info["venues"] == list(D.FAKE_VENUES) and info["step_errors"] == 0
    assert p.fake is True and p.name == "fake"


def test_fake_subscribe_delivers_opening_book_with_sink_bound():
    """Spec 3.3: on subscribe it emits the opening book (refix 11-29) — no step() needed."""
    n = 7
    p = D.FakeDepthProvider()
    sink = RecSink(feed=True, num_rows=n)
    p.bind(sink)
    _sub(p, "AAPL", num_rows=n, ref=190.0)
    assert len(sink.calls) == 1
    kind, sym, ops = sink.calls[0]
    assert kind == "ops" and sym == "AAPL" and len(ops) == 2 * n
    assert all(op.operation == D.OP_INSERT for op in ops)
    b = sink.books["AAPL"]
    assert len(b.bids) == n and len(b.asks) == n and b.anomalies == 0
    assert b.bids[0].price == 190.0 and b.asks[0].price == 190.01
    assert b.venues() == list(D.FAKE_VENUES)
    p.step()                                                  # N: the next step is a normal batch, not a 2nd book
    assert p._syms["AAPL"].pending is None
    later = [op for c in sink.calls[1:] for op in c[2]]
    assert len(later) < 2 * n and b.anomalies == 0 and len(b.bids) == n


def test_N_fake_subscribe_without_sink_waits_for_first_step():
    """N: no sink bound -> subscribe emits nothing; bind, then the first step() delivers the opening book."""
    p = D.FakeDepthProvider()
    _sub(p, "AAPL", num_rows=5)
    assert p._syms["AAPL"].pending is not None
    sink = RecSink(feed=True, num_rows=5)
    p.bind(sink)
    assert sink.calls == []
    p.step()
    assert len(sink.calls) == 1 and len(sink.calls[0][2]) == 10
    assert len(sink.books["AAPL"].bids) == 5 and len(sink.books["AAPL"].asks) == 5


def test_N_fake_subscribe_opening_book_same_ops_either_way():
    """N: delivering at subscribe changes WHEN, not WHAT: same seed -> same ops stream as the step() path."""
    a = D.FakeDepthProvider()
    sa = RecSink()
    a.bind(sa)
    _sub(a, "AAPL")
    b = D.FakeDepthProvider()
    _sub(b, "AAPL")
    sb = RecSink()
    b.bind(sb)
    b.step()
    for _ in range(100):
        a.step()
        b.step()
    assert sa.calls == sb.calls and len(sa.calls) == 101


def test_N_fake_subscribe_sink_fault_is_counted_not_raised():
    """N: a sink that raises on the opening book never breaks subscribe(); it is counted in step_errors."""
    class Boom(RecSink):
        def on_ops(self, symbol, ops):
            raise RuntimeError("sink down")

    p = D.FakeDepthProvider()
    p.bind(Boom())
    _sub(p, "AAPL")
    assert "AAPL" in p._syms and p.info()["step_errors"] == 1


def test_N_fake_replay_subscribe_emits_nothing():
    """N: replay mode keeps its own clock; subscribe only registers the symbol."""
    p = D.FakeDepthProvider(replay_file=str(SMALL))
    sink = RecSink()
    p.bind(sink)
    _sub(p, "AAPL")
    assert sink.calls == []


def test_fake_manager_subscribe_answers_a_live_book():
    """Spec 5.2 row: POST subscribe -> a book with levels, venues_seen ["NSDQ"] in the SAME answer (refix 11-29)."""
    from orderflow import depth_service as S

    m = S.build_manager({"DEPTH_PROVIDER": "fake"})
    m.on_conn(True)
    out = asyncio.run(m.subscribe("AAPL", 187.5))
    book = out["book"]
    assert out["ok"] is True and book["state"] == D.STATE_OK
    assert len(book["bids"]) == D.NUM_ROWS_DEFAULT and len(book["asks"]) == D.NUM_ROWS_DEFAULT
    assert book["venues_seen"] == list(D.FAKE_VENUES) == ["NSDQ"]


def test_fake_run_loop_survives_a_bad_step_and_stops():
    """C9b: run() never lets an Exception out of its loop; stop() ends it. Fake sleep: no wall clock."""
    p = D.FakeDepthProvider()
    sink = RecSink()
    calls = {"n": 0}

    async def fake_sleep(_s):
        calls["n"] += 1
        if calls["n"] >= 5:
            await p.stop()

    p._sleep = fake_sleep
    orig = p.step

    def bad_step():
        if calls["n"] == 1:
            raise RuntimeError("boom")
        orig()

    p.step = bad_step
    asyncio.run(p.subscribe("AAPL", 5))
    asyncio.run(asyncio.wait_for(p.run(sink), 5))
    assert sink.calls[0] == ("conn", True)
    assert p.info()["step_errors"] == 1
    assert any(c[0] == "ops" for c in sink.calls)


# ---------------------------------------------------------------------------------------------------------------
# Fake provider — replay
# ---------------------------------------------------------------------------------------------------------------

GOLDEN_SMALL = {
    "AAPL": {
        "bids": [
            {"price": 189.99, "size": 1000.0, "cum": 1000.0,
             "venues": [{"mm": "NSDQ", "size": 700.0}, {"mm": "ARCA", "size": 300.0}]},
            {"price": 189.98, "size": 450.0, "cum": 1450.0, "venues": [{"mm": "NSDQ", "size": 450.0}]},
            {"price": 189.97, "size": 300.0, "cum": 1750.0, "venues": [{"mm": "ARCA", "size": 300.0}]},
        ],
        "asks": [
            {"price": 190.0, "size": 50.0, "cum": 50.0, "venues": [{"mm": "ARCA", "size": 50.0}]},
            {"price": 190.01, "size": 250.0, "cum": 300.0, "venues": [{"mm": "NSDQ", "size": 250.0}]},
            {"price": 190.02, "size": 600.0, "cum": 900.0, "venues": [{"mm": "ARCA", "size": 600.0}]},
        ],
    },
    "TSLA": {
        "bids": [
            {"price": 251.0, "size": 900.0, "cum": 900.0, "venues": [{"mm": "NSDQ", "size": 900.0}]},
            {"price": 250.98, "size": 400.0, "cum": 1300.0, "venues": [{"mm": "ARCA", "size": 400.0}]},
        ],
        "asks": [
            {"price": 251.02, "size": 200.0, "cum": 200.0, "venues": [{"mm": "ARCA", "size": 200.0}]},
            {"price": 251.03, "size": 550.0, "cum": 750.0,
             "venues": [{"mm": "NSDQ", "size": 300.0}, {"mm": "ARCA", "size": 250.0}]},
        ],
    },
}


def _replayer(path, *syms, loop=False):
    p = D.FakeDepthProvider(replay_file=str(path), replay_loop=loop)
    sink = RecSink(feed=True)
    p.bind(sink)
    _sub(p, *syms)
    return p, sink


def test_replay_small_golden_ladder():
    p, sink = _replayer(SMALL, "AAPL", "TSLA")
    p.replay_until(100.0)
    for sym, gold in GOLDEN_SMALL.items():
        b = sink.books[sym]
        assert b.levels(D.SIDE_BID) == gold["bids"], sym
        assert b.levels(D.SIDE_ASK) == gold["asks"], sym
        assert b.anomalies == 0 and b.sane()
    assert len(sink.books["AAPL"].bids) == 4                     # rows, before grouping by price
    assert "MSFT" not in sink.books


def test_replay_small_counts_and_sink_sequence():
    p, sink = _replayer(SMALL, "AAPL", "TSLA")
    assert p.info()["replay_bad_lines"] == 1
    assert p.info()["replay_events"] == 36
    p.replay_until(100.0)
    info = p.info()
    assert info["replay_skipped"] == 1 and info["replay_loops"] == 0 and info["mode"] == "replay"
    shape = [(c[0], c[1], len(c[2])) if c[0] == "ops" else c[:2] if c[0] != "err" else c for c in sink.calls]
    assert shape == [
        ("conn", True),
        ("ops", "AAPL", 7), ("ops", "TSLA", 4),
        ("ops", "AAPL", 2),
        ("err", "AAPL", 354, "Not subscribed to requested market data."),
        ("conn", False), ("conn", True),
        ("reset", "TSLA"), ("ops", "TSLA", 3),
        ("ops", "AAPL", 4), ("ops", "TSLA", 4), ("ops", "AAPL", 2), ("ops", "TSLA", 2),
        ("err", None, 2104, "Market data farm connection is OK:usfarm"),
        ("ops", "AAPL", 1),
    ]


def test_replay_is_incremental_by_time():
    p, sink = _replayer(SMALL, "AAPL", "TSLA")
    p.replay_until(0.0)
    assert [c[0] for c in sink.calls] == ["conn", "ops"]
    p.replay_until(0.1)
    assert len(sink.calls) == 3
    p.replay_until(0.1)
    assert len(sink.calls) == 3                                   # nothing delivered twice


def test_replay_loop_on_and_off():
    p, sink = _replayer(SMALL, "AAPL", "TSLA", loop=False)
    p.replay_until(1.6)
    n = len(sink.calls)
    p.replay_until(50.0)
    assert len(sink.calls) == n and p.info()["replay_loops"] == 0
    q, s2 = _replayer(SMALL, "AAPL", "TSLA", loop=True)
    q.replay_until(1.6)
    assert q.info()["replay_loops"] == 1
    assert s2.calls[len(sink.calls)] == ("conn", True)            # the loop starts again at its own t = 0
    q.replay_until(1.6 * 3 + 0.05)
    assert q.info()["replay_loops"] == 3


def test_C2_N_replay_err_317_calls_on_error_not_on_reset(tmp_path):
    """C2 N: an `err` line with 317 reaches on_error and NEVER on_reset (the provider owns resets)."""
    f = tmp_path / "r.jsonl"
    f.write_text("\n".join([
        json.dumps({"dt": 0, "sym": "AAPL", "op": [0, 0, 1, 10.0, 100, "NSDQ"]}),
        json.dumps({"dt": 0, "sym": "AAPL", "err": [317, "Market depth data has been RESET."]}),
    ]))
    p, sink = _replayer(f, "AAPL")
    p.replay_until(1)
    assert ("err", "AAPL", 317, "Market depth data has been RESET.") in sink.calls
    assert not any(c[0] == "reset" for c in sink.calls)
    assert len(sink.books["AAPL"].bids) == 1


def test_N_replay_malformed_lines_counted(tmp_path):
    f = tmp_path / "bad.jsonl"
    f.write_text("\n".join([
        "not json",
        "[1, 2]",
        json.dumps({"dt": -1, "conn": "up"}),
        json.dumps({"dt": 0, "sym": "AAPL", "op": [0, 0, 1, 10.0]}),
        json.dumps({"dt": 0, "sym": "AAPL", "op": [0.5, 0, 1, 10.0, 1, "X"]}),
        json.dumps({"dt": 0, "sym": "../x", "reset": True}),
        json.dumps({"dt": 0, "sym": "AAPL", "err": ["x", "y"]}),
        json.dumps({"dt": 0, "conn": "sideways"}),
        json.dumps({"dt": 0, "what": 1}),
        '{"dt": NaN, "conn": "up"}',
        "",
        json.dumps({"dt": 0, "conn": "up"}),
    ]))
    p = D.FakeDepthProvider(replay_file=str(f))
    assert p.info()["replay_bad_lines"] == 10 and p.info()["replay_events"] == 1


def test_N_replay_unreadable_file_is_words_not_a_crash(tmp_path):
    p = D.FakeDepthProvider(replay_file=str(tmp_path / "missing.jsonl"))
    sink = RecSink()
    p.bind(sink)
    p.replay_until(10)
    assert sink.calls == [] and p.info()["replay_error"] == "FileNotFoundError"


def test_C1_replay_states_exact_sink_sequence_by_time():
    """C1: the state-only story — NOSUB never gets an op; AAPL is reset at 0 and again at 12."""
    p, sink = _replayer(STATES, "AAPL", "NOSUB")
    assert p.info()["replay_bad_lines"] == 0

    def shape(calls):
        return [(c[0], c[1], len(c[2])) if c[0] == "ops" else (c[0], c[1], c[2]) if c[0] == "err" else c
                for c in calls]

    seen = 0
    timeline = [
        (0.0, [("reset", "AAPL"), ("ops", "AAPL", 10), ("reset", "NOSUB")]),
        (0.99, []),
        (1.0, [("err", "NOSUB", 354)]),
        (7.99, []),
        (8.0, [("err", None, 1100)]),
        (11.0, [("err", None, 1102)]),
        (12.0, [("reset", "AAPL"), ("ops", "AAPL", 10)]),
        (13.0, [("err", "AAPL", 2152)]),
        (14.0, [("ops", "AAPL", 1)]),
        (15.0, []),
        (40.0, []),
    ]
    for t, expect in timeline:
        p.replay_until(t)
        assert shape(sink.calls[seen:]) == expect, t
        seen = len(sink.calls)
    assert "NOSUB" not in sink.books or sink.books["NOSUB"].bids == []
    a = sink.books["AAPL"]
    assert len(a.bids) == 5 and len(a.asks) == 5 and a.bids[2].size == 900.0
    note = [c for c in sink.calls if c[0] == "err" and c[2] == 2152][0][3]
    assert D.classify_ib_error(2152, note).action == "note"                 # C6: the note class, never no_subscription
    assert D.classify_ib_error(2152, note).state is None


def test_C1_replay_states_loops_every_15_seconds():
    """C1: each loop starts with a reset per symbol, so a loop is self-contained."""
    p, sink = _replayer(STATES, "AAPL", "NOSUB", loop=True)
    p.replay_until(14.5)
    n = len(sink.calls)
    p.replay_until(15.0)
    assert sink.calls[n:n + 3] == [("reset", "AAPL"), sink.calls[1], ("reset", "NOSUB")]
    assert p.info()["replay_loops"] == 1


def test_replay_skips_unsubscribed_symbols_and_step_is_noop_in_replay():
    p, sink = _replayer(STATES, "AAPL")
    p.step()
    assert sink.calls == []
    p.replay_until(15)
    assert not any(c[1] == "NOSUB" for c in sink.calls if len(c) > 1)
    assert p.info()["replay_skipped"] == 2                     # NOSUB reset + NOSUB 354


# ---------------------------------------------------------------------------------------------------------------
# make_provider / imports
# ---------------------------------------------------------------------------------------------------------------


def test_make_provider_fake_by_default_and_replay_env():
    p = D.make_provider({})
    assert isinstance(p, D.FakeDepthProvider) and not p.replay_mode
    q = D.make_provider({"DEPTH_PROVIDER": "fake", "DEPTH_FAKE_REPLAY_FILE": str(SMALL)})
    assert q.replay_mode and q.info()["replay_file"] == "replay_small.jsonl"
    assert isinstance(D.make_provider({"DEPTH_PROVIDER": "nonsense"}), D.FakeDepthProvider)


def test_N_importing_depth_never_loads_the_ibkr_module():
    code = "import sys, orderflow.depth\nprint('orderflow.depth_ibkr' in sys.modules)\n"
    r = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, check=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    assert r.stdout.strip() == "False"


def test_make_provider_ibkr_branch_with_stub_module(monkeypatch):
    seen = {}

    class StubIbkr(D.DepthProvider):
        name = "ibkr"
        fake = False

        def __init__(self, **kw):
            seen.update(kw)

    stub = types.ModuleType("orderflow.depth_ibkr")
    stub.IbkrDepthProvider = StubIbkr
    monkeypatch.setitem(sys.modules, "orderflow.depth_ibkr", stub)
    p = D.make_provider({"DEPTH_PROVIDER": "ibkr", "DEPTH_IB_HOST": "example-host", "DEPTH_IB_PORT": "4002",
                         "DEPTH_IB_CLIENT_ID": "9"})
    assert isinstance(p, StubIbkr)
    assert seen == {"host": "example-host", "port": 4002, "client_id": 9}
    seen.clear()
    D.make_provider({"DEPTH_PROVIDER": "ibkr", "DEPTH_IB_PORT": "junk"})
    assert seen == {"host": D.IB_HOST_DEFAULT, "port": D.IB_PORT_LIVE, "client_id": D.IB_CLIENT_ID_DEFAULT}


ALLOWED_IMPORTS = {"array", "asyncio", "collections", "datetime", "json", "math", "os", "random", "re", "time",
                   "typing", "zlib", "zoneinfo", "__future__"}


def test_import_allowlist_stdlib_only():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                assert a.name.split(".")[0] in ALLOWED_IMPORTS, a.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                assert node.level == 1 and node.module == "depth_ibkr", node.module     # the lazy ibkr branch only
            else:
                assert node.module.split(".")[0] in ALLOWED_IMPORTS, node.module


def test_N_the_ibkr_import_sits_only_inside_make_provider():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.level]
    assert top == []
    mp = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "make_provider")
    inner = [n for n in ast.walk(mp) if isinstance(n, ast.ImportFrom) and n.level]
    assert len(inner) == 1


def test_constants_pinned():
    assert D.STREAM_HB_EVENT == "hb" and D.STREAM_PING_S == 15.0 and D.STREAM_MIN_INTERVAL_S == 0.25
    assert D.SERVICE_PORT == 8010 and D.SERVICE_URL_DEFAULT == "http://depth:8010"
    assert D.ROW_RULES == ("shift", "overwrite") and D.ROW_RULE_DEFAULT == "shift"
    assert D.PROVIDERS == ("fake", "ibkr") and D.FAKE_VENUES == ("NSDQ",)
    assert D.JSON_HEADERS == {"Cache-Control": "no-store, private"}
    assert D.MAX_SYMBOLS_DEFAULT == 3 and D.MAX_SYMBOLS_HARD == 60 and D.NUM_ROWS_DEFAULT == 20
