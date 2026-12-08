"""📖 Book lean — the size-weighted fair price inside the spread (spec booklean §3.1-3.4, §4.1, be-lean, 2026-12-08).

Ajay 2026-12-08 ~14:50 ET (relayed, unconfirmed — gate G0): "reg the order flow can you implement a bullish vs bearish
signal realtime sec on sec calculation based on ask vs spread."
🔴 OUTSIDE Gajjala (rule T2 "I don't use level2 at all"). DISPLAY ONLY: never an alert, gate, push, sort, size or
Auto-Pilot input. UNMEASURED. Nothing stored.

The pure reading, the words, the served strip, the book payload key, and the manager wiring (one cell a second on his
book only, appended beside `col_seq += 1`). The manager is driven by hand with a fake clock; the HTTP app runs under
TestClient with an injected manager. Helper shapes are copied from test_depth_service_2026_11_29.py, not imported.
NEGATIVE cases are named `test_N_...`.
"""
from __future__ import annotations

import ast
import asyncio
import inspect
import json
import math
import random
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orderflow import depth as D
from orderflow import depth_rank as R
from orderflow import depth_service as S

T0 = 1764421200.0          # 2025-11-29 08:00:00 ET
ROWS = 5
DEPTH_SRC = Path(D.__file__).read_text(encoding="utf-8")
B_WORD = "bo" + "unce"
E_WORD = "ed" + "ge"

# copied from test_depth_core_2026_11_29.py (the pinned key order, `book_lean` right after `agg`)
BOOK_KEYS = ["symbol", "state", "text", "provider", "fake", "banner", "rev", "seq", "as_of_et", "stale_as_of_et",
             "num_rows", "bids", "asks", "best_bid", "best_ask", "mid", "spread", "spread_pct", "crossed",
             "agg", "book_lean", "col_seq", "venues_seen", "venues_note", "sanity_note", "ib_text", "honesty", "coverage"]
STATUS_KEYS = ["provider", "fake", "banner", "conn", "state", "text", "client_sends_orders", "gateway_read_only",
               "max_symbols", "num_rows", "row_rule", "symbols", "evicted", "sanity", "tasks", "load", "core_rev",
               "info", "problem", "honesty", "uptime_s"]
STATUS_SYMBOL_KEYS = ["symbol", "state", "rev", "seq", "col_seq", "since_et", "last_read_et", "role"]


# ── fixtures (copied shapes) ───────────────────────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self, t: float = T0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class RecProvider(D.DepthProvider):
    name = D.PROVIDER_FAKE
    fake = True

    def __init__(self) -> None:
        self.calls = []

    async def run(self, sink) -> None:
        await asyncio.Event().wait()

    async def stop(self) -> None:
        self.calls.append(("stop",))

    async def subscribe(self, symbol, num_rows, ref_price=None) -> None:
        self.calls.append(("sub", symbol))

    async def unsubscribe(self, symbol) -> None:
        self.calls.append(("unsub", symbol))

    def info(self) -> dict:
        return {"host": "test"}


def mk(max_symbols=3, num_rows=ROWS, up=True, provider=None):
    clock = Clock()
    mono = Clock(1000.0)
    prov = provider or RecProvider()
    m = S.DepthManager(prov, max_symbols=max_symbols, num_rows=num_rows, row_rule=D.ROW_RULE_SHIFT, clock=clock,
                       mono=mono)
    if up:
        m.on_conn(True)
    return m, prov, clock


def run(coro):
    return asyncio.run(coro)


def sub(m, *syms):
    out = None
    for s in syms:
        out = run(m.subscribe(s))
    return out


def op(pos, opn, side, price=0.0, size=0.0, mm="NSDQ"):
    return D.DepthOp(pos, opn, side, price, size, mm)


def ins(pos, side, price, size=100.0, mm="NSDQ"):
    return op(pos, D.OP_INSERT, side, price, size, mm)


def opening(n=3, mid=100.0):
    ops = []
    for i in range(n):
        ops.append(ins(i, D.SIDE_BID, round(mid - 0.01 * (i + 1), 2), 100.0 * (i + 1)))
        ops.append(ins(i, D.SIDE_ASK, round(mid + 0.01 * (i + 1), 2), 100.0 * (i + 1)))
    return ops


def live(m, sym="AAPL", n=3):
    if sym not in m._active:
        sub(m, sym)
    m.on_ops(sym, opening(n))
    return m._active[sym]


def strict(text: str):
    def _no(c):
        raise ValueError(c)
    return json.loads(text, parse_constant=_no)


def tick(m, clock, t):
    clock.t = float(t)
    m.tick_second(float(t))


def lv(price, size):
    return [{"price": price, "size": size}]


GOLD_BIDS, GOLD_ASKS = lv(10.00, 500.0), lv(10.02, 200.0)
AS_OF = "15:15:50 ET"


# ── pure reading ───────────────────────────────────────────────────────────────────────────────────────────────
def test_golden_and_its_mirror():
    r = D.book_lean(GOLD_BIDS, GOLD_ASKS)
    assert list(r) == list(D.BOOK_LEAN_READ_KEYS)
    assert r == {"bid": 10.0, "ask": 10.02, "bid_size": 500.0, "ask_size": 200.0, "micro": 10.014286,
                 "lean": 0.7143, "side": "buy", "why": None}
    m = D.book_lean(lv(10.00, 200.0), lv(10.02, 500.0))
    assert m["lean"] == 0.2857 and m["micro"] == 10.005714 and m["side"] == "sell" and m["why"] is None


def test_identity_micro_places_lean_inside_the_spread(monkeypatch):
    """Over 500 seeded random valid books the unrounded fair price sits lean of the way from the bid to the ask."""
    monkeypatch.setattr(D, "round", lambda x, n=None: x, raising=False)      # module global shadows the builtin
    rng = random.Random(20261208)
    for _ in range(500):
        bid = round(rng.uniform(0.5, 500.0), 2)
        ask = round(bid + rng.choice([0.01, 0.02, 0.05, 0.10, 1.0]), 2)
        bs, as_ = float(rng.randint(1, 50_000)), float(rng.randint(1, 50_000))
        r = D.book_lean(lv(bid, bs), lv(ask, as_))
        assert abs((r["micro"] - bid) / (ask - bid) - bs / (bs + as_)) < 1e-9
        assert abs(r["lean"] - bs / (bs + as_)) < 1e-12


def test_equal_sizes_sit_at_the_mid():
    r = D.book_lean(lv(10.00, 300.0), lv(10.02, 300.0))
    assert r["lean"] == 0.5 and r["side"] == "even" and r["micro"] == round((10.00 + 10.02) / 2, 6)


def test_side_is_decided_before_rounding():
    r = D.book_lean(lv(10.00, 100_001.0), lv(10.02, 100_000.0))
    assert r["lean"] == 0.5 and r["side"] == "buy"
    r = D.book_lean(lv(10.00, 100_000.0), lv(10.02, 100_001.0))
    assert r["lean"] == 0.5 and r["side"] == "sell"


BLANKS = [
    ("crossed", lv(10.02, 100.0), lv(10.00, 100.0)),
    ("locked", lv(10.00, 100.0), lv(10.00, 100.0)),
    ("one_side", [], lv(10.02, 100.0)),
    ("one_side", lv(10.00, 100.0), []),
    ("one_side", [], []),
    ("one_side", None, None),
    ("one_side", "junk", 7),
    ("no_size", lv(10.00, 0.0), lv(10.02, 100.0)),
    ("no_size", lv(10.00, 100.0), lv(10.02, 0)),
    ("no_size", lv(10.00, -5.0), lv(10.02, 100.0)),
    ("no_size", lv(10.00, float("nan")), lv(10.02, 100.0)),
    ("no_size", lv(10.00, 100.0), lv(10.02, float("inf"))),
    ("no_size", lv(10.00, "500"), lv(10.02, 100.0)),
    ("no_size", lv(10.00, True), lv(10.02, 100.0)),
    ("no_size", lv(10.00, 1e308), lv(10.02, 1e308)),              # the sum is not finite
    ("one_side", lv(float("nan"), 100.0), lv(10.02, 100.0)),
    ("one_side", lv(10.00, 100.0), lv(0.0, 100.0)),
    ("one_side", lv(-10.00, 100.0), lv(10.02, 100.0)),
    ("one_side", lv(10.00, 100.0), lv(float("inf"), 100.0)),
    ("one_side", lv("10.00", 100.0), lv(10.02, 100.0)),
    ("one_side", [(10.00, 100.0)], lv(10.02, 100.0)),            # a level that is not a dict
    ("one_side", [{"size": 100.0}], lv(10.02, 100.0)),            # lacks price
    ("no_size", [{"price": 10.00}], lv(10.02, 100.0)),            # lacks size
    ("no_size", lv(10.02, 0.0), lv(10.00, 100.0)),                # rule 2 before 3: crossed AND no size
    ("no_size", lv(10.00, 100.0), lv(10.00, 0.0)),                # rule 2 before 4: locked AND no size
    ("one_side", lv(10 ** 400, 100.0), lv(10.02, 100.0)),         # an int too large for a float: junk, no raise
    ("one_side", lv(10.00, 100.0), lv(10 ** 400, 100.0)),
    ("no_size", lv(10.00, 10 ** 400), lv(10.02, 100.0)),
    ("no_size", lv(10.00, 100.0), lv(10.02, -(10 ** 400))),
    ("no_size", lv(1e300, 1e10), lv(1.1e300, 2e10)),              # the fair price overflows to inf
]


def test_N_huge_book_never_raises_never_marks_a_side():
    """Refix: totality at the float edge. A finite fair price is served; an overflowing one is a blank, never a side."""
    r = D.book_lean(lv(1e300, 1e10), lv(1.1e300, 2e10))
    assert r["micro"] is None and r["side"] is None and r["lean"] is None and r["why"] == "no_size"
    w = D.book_lean_words(r, AS_OF)
    assert w["pct"] is None and w["text"] == D.BOOK_LEAN_TEXT_BLANK
    assert w["detail"] == D.BOOK_LEAN_WHY_WORDS["no_size"]
    ok = D.book_lean(lv(1e300, 2.0), lv(1.1e300, 1.0))            # big but finite: still a valued reading
    assert ok["why"] is None and ok["side"] == "buy" and math.isfinite(ok["micro"])
    assert 1e300 <= ok["micro"] <= 1.1e300
    ok = D.book_lean(lv(10.00, 10 ** 20), lv(10.02, 10 ** 20))    # big ints that fit a float are numbers
    assert ok["why"] is None and ok["side"] == "even" and ok["bid_size"] == 1e20
    cell = D.book_lean_cell(7, lv(1e300, 1e10), lv(1.1e300, 2e10))
    pay = D.book_lean_payload([cell], 7.0)
    assert pay["mark"][-1] == "no_size" and pay["lean"][-1] is None
    strict(D.dumps(pay))


@pytest.mark.parametrize("why,bids,asks", BLANKS)
def test_N_blank_readings(why, bids, asks):
    r = D.book_lean(bids, asks)
    assert list(r) == list(D.BOOK_LEAN_READ_KEYS)
    assert r["why"] == why
    assert all(r[k] is None for k in D.BOOK_LEAN_READ_KEYS if k != "why")
    assert r["lean"] != 0.5                                       # N never a made-up mid on a blank


def test_N_no_cut_off_beyond_the_sign():
    seen = []
    for bs, as_ in ((5001.0, 4999.0), (51.0, 49.0), (75.0, 25.0), (99.0, 1.0), (9999.0, 1.0)):
        r = D.book_lean(lv(10.00, bs), lv(10.02, as_))
        assert list(r) == list(D.BOOK_LEAN_READ_KEYS) and r["side"] == "buy" and r["why"] is None
        assert abs(r["lean"] - bs / (bs + as_)) < 1e-4
        seen.append({k for k, v in r.items() if isinstance(v, str)})
    assert all(s == {"side"} for s in seen)
    banned_keys = {"strength", "score", "band", "verdict", "enter", "alert"}
    assert not banned_keys & set(D.BOOK_LEAN_READ_KEYS + D.BOOK_LEAN_NOW_KEYS + D.BOOK_LEAN_KEYS)
    names = [n for n in dir(D) if re.match(r"BOOK_LEAN_(MIN|MAX|STRONG|WEAK|THRESH|BAND)", n)]
    assert names == []


def test_N_book_lean_body_holds_no_float_constant():
    tree = ast.parse(DEPTH_SRC)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "book_lean")
    floats = [n.value for n in ast.walk(fn) if isinstance(n, ast.Constant) and isinstance(n.value, float)]
    assert floats == []


def test_C1_N_no_quiet_and_the_cell_takes_only_t_bids_asks():
    assert "quiet" not in D.BOOK_LEAN_WHYS and "quiet" not in D.BOOK_LEAN_WHY_WORDS
    assert list(inspect.signature(D.book_lean_cell).parameters) == ["t", "bids", "asks"]
    a = D.book_lean_cell(100, GOLD_BIDS, GOLD_ASKS)
    b = D.book_lean_cell(101, GOLD_BIDS, GOLD_ASKS)
    assert a.t == 100 and b.t == 101 and a[1:] == b[1:]
    assert list(D.BookLeanCell._fields) == ["t"] + list(D.BOOK_LEAN_READ_KEYS)


# ── words ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_words_golden_mirror_even_byte_for_byte():
    w = D.book_lean_words(D.book_lean(GOLD_BIDS, GOLD_ASKS), AS_OF)
    assert list(w) == ["pct", "text", "detail", "title"]
    assert w == {"pct": 71, "text": "🟢 buyers lean", "detail": "best bid 500 vs best ask 200 only",
                 "title": "🟢 buyers lean · best bid 500 vs best ask 200 only · fair price 10.0143, 71% of the way "
                          "from the bid to the ask · 15:15:50 ET"}
    m = D.book_lean_words(D.book_lean(lv(10.00, 200.0), lv(10.02, 500.0)), AS_OF)
    assert m["text"] == "🔴 sellers lean" and m["pct"] == 29 and m["detail"] == "best bid 200 vs best ask 500 only"
    assert m["text"] == D.BOOK_LEAN_TEXT_SELL
    e = D.book_lean_words(D.book_lean(lv(10.00, 300.0), lv(10.02, 300.0)), AS_OF)
    assert e["text"] == "⚪ even" == D.BOOK_LEAN_TEXT_EVEN and e["pct"] == 50
    assert e["title"] == D.BOOK_LEAN_TITLE.format(text=e["text"], detail=e["detail"], micro="10.0100", pct=50,
                                                  as_of=AS_OF)


def test_C4_the_two_sizes_are_printed():
    assert D.book_lean_words(D.book_lean(lv(1.0, 37974.0), lv(1.01, 200.0)), AS_OF)["detail"] == \
        "best bid 37,974 vs best ask 200 only"
    assert D.book_lean_words(D.book_lean(lv(1.0, 0.5), lv(1.01, 1.0)), AS_OF)["detail"] == \
        "best bid 0.50 vs best ask 1 only"
    w = D.book_lean_words(D.book_lean(lv(10.0, 100_001.0), lv(10.02, 100_000.0)), AS_OF)
    assert w["text"] == "🟢 buyers lean" and w["detail"] == "best bid 100,001 vs best ask 100,000 only"
    assert w["pct"] == 50


def test_C3_scope_named_in_the_detail_and_the_what():
    assert "best bid" in D.BOOK_LEAN_DETAIL and "best ask" in D.BOOK_LEAN_DETAIL
    assert D.BOOK_LEAN_DETAIL.endswith("only")
    for s in ("Best prices only", "Imbalance", str(D.AGG_LEVELS), "a still book repeats its bar"):
        assert s in D.BOOK_LEAN_WHAT, s


def test_C3_N_the_level_count_is_the_constant_never_retyped():
    tree = ast.parse(DEPTH_SRC)
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "BOOK_LEAN_WHAT")
    assert isinstance(node.value, ast.JoinedStr)
    named = [v for v in node.value.values if isinstance(v, ast.FormattedValue)
             and isinstance(v.value, ast.Name) and v.value.id == "AGG_LEVELS"]
    assert len(named) == 1
    pieces = [v.value for v in node.value.values if isinstance(v, ast.Constant)]
    assert pieces and not any(re.search(r"\d+ price levels", p) for p in pieces)


BLANK_WHYS = [w for w in D.BOOK_LEAN_WHYS]


@pytest.mark.parametrize("why", BLANK_WHYS)
def test_N_blank_words(why):
    r = {k: None for k in D.BOOK_LEAN_READ_KEYS}
    r["why"] = why
    w = D.book_lean_words(r, AS_OF)
    assert w["text"] == "⚪ no reading" == D.BOOK_LEAN_TEXT_BLANK
    assert w["detail"] == D.BOOK_LEAN_WHY_WORDS[why] and w["pct"] is None
    assert w["title"] == D.BOOK_LEAN_TITLE_BLANK.format(text=w["text"], detail=w["detail"], as_of=AS_OF)


@pytest.mark.parametrize("reading", [
    {}, {"why": "quiet"}, {"why": None}, {"why": 7}, None, "junk", {"side": "buy"},
    {"side": "buy", "bid_size": float("nan"), "ask_size": 1.0, "micro": 1.0, "lean": 0.5},
    {"side": "strong", "bid_size": 1.0, "ask_size": 1.0, "micro": 1.0, "lean": 0.5},
])
def test_N_unknown_or_missing_why_reads_as_gap(reading):
    w = D.book_lean_words(reading, AS_OF)
    assert w["detail"] == D.BOOK_LEAN_WHY_WORDS["gap"] and w["text"] == D.BOOK_LEAN_TEXT_BLANK and w["pct"] is None


def test_N_no_word_ever_holds_nan_or_inf():
    readings = [D.book_lean(b, a) for _, b, a in BLANKS] + [D.book_lean(GOLD_BIDS, GOLD_ASKS)]
    readings += [{"side": "buy", "bid_size": x, "ask_size": 1.0, "micro": x, "lean": x}
                 for x in (float("nan"), float("inf"), -float("inf"))]
    for r in readings:
        for as_of in (AS_OF, None):
            for v in D.book_lean_words(r, as_of).values():
                if isinstance(v, str):
                    assert "nan" not in v.lower() and "inf" not in v.lower() and "None" not in v, v


def test_C5_lean_honesty_states_no_finding():
    h = D.BOOK_LEAN_HONESTY
    for s in ("UNMEASURED", "Not advice", "best bid and best ask sizes only", "large liquid stocks",
              "nothing here is measured on your names"):
        assert s in h, s
    low = h.lower()
    for s in ("gould", "bonart", "stoikov", "lipton", "a little", "predict", "pays", "microprice"):
        assert s not in low, s
    assert "no study says the book predicts price" in D.HONESTY                # N: his words, untouched


def test_N_lean_words_carry_no_banned_substring():
    words = [D.BOOK_LEAN_LABEL, D.BOOK_LEAN_TAG, D.BOOK_LEAN_TEXT_BUY, D.BOOK_LEAN_TEXT_SELL, D.BOOK_LEAN_TEXT_EVEN,
             D.BOOK_LEAN_TEXT_BLANK, D.BOOK_LEAN_DETAIL, D.BOOK_LEAN_TITLE, D.BOOK_LEAN_TITLE_BLANK, D.BOOK_LEAN_WHAT,
             D.BOOK_LEAN_HONESTY] + list(D.BOOK_LEAN_WHY_WORDS.values())
    for w in words:
        assert B_WORD not in w.lower() and E_WORD not in w.lower(), w
    assert D.BOOK_LEAN_LABEL == "Book lean" and D.BOOK_LEAN_TAG == "UNMEASURED"


def test_words_exact():
    assert D.BOOK_LEAN_WHY_WORDS == {
        "crossed": "bid is above ask (crossed book)",
        "locked": "bid equals ask (locked book)",
        "one_side": "no bid or no ask showing",
        "no_size": "no size on the best bid or ask",
        "gap": "nothing sampled this second",
    }
    assert D.BOOK_LEAN_DETAIL == "best bid {bid_size} vs best ask {ask_size} only"
    assert D.BOOK_LEAN_TITLE == ("{text} · {detail} · fair price {micro}, {pct}% of the way from the bid to the ask "
                                 "· {as_of}")
    assert D.BOOK_LEAN_TITLE_BLANK == "{text} · {detail} · {as_of}"
    assert D.BOOK_LEAN_STRIP_S == 60 and D.BOOK_LEAN_DP == 4 and D.BOOK_LEAN_MICRO_DP == 6


# ── the served strip ───────────────────────────────────────────────────────────────────────────────────────────
TN = 1796760950


def cells_ending(n, end=TN, bids=GOLD_BIDS, asks=GOLD_ASKS):
    return [D.book_lean_cell(end - n + 1 + i, bids, asks) for i in range(n)]


@pytest.mark.parametrize("n", [0, 1, 59, 60, 100])
def test_payload_shape(n):
    p = D.book_lean_payload(cells_ending(n), TN + 0.4)
    assert list(p) == list(D.BOOK_LEAN_KEYS)
    assert list(p["now"]) == list(D.BOOK_LEAN_NOW_KEYS)
    assert len(p["lean"]) == len(p["mark"]) == D.BOOK_LEAN_STRIP_S
    assert all(mk_ in D.BOOK_LEAN_SIDES + D.BOOK_LEAN_WHYS for mk_ in p["mark"])
    for v, mk_ in zip(p["lean"], p["mark"]):
        assert (v is None) == (mk_ in D.BOOK_LEAN_WHYS)
        if v is not None:
            assert isinstance(v, float)
    now = p["now"]
    assert now["lean"] == p["lean"][-1] and (now["side"] or now["why"]) == p["mark"][-1]
    assert now["as_of_et"] == D.et_stamp(now["t"])
    valued = sum(v is not None for v in p["lean"])
    assert valued == min(n, D.BOOK_LEAN_STRIP_S)
    assert p["step_s"] == D.HEAT_STEP_S and p["span_s"] == D.BOOK_LEAN_STRIP_S


def test_payload_end_second_is_the_newest_cell_or_the_clock():
    p = D.book_lean_payload(cells_ending(5, TN), TN + 0.9)
    assert p["now"]["t"] == TN and p["mark"][-1] == "buy"
    p = D.book_lean_payload(cells_ending(5, TN - 1), TN + 0.2)          # this second's tick has not run yet
    assert p["now"]["t"] == TN - 1 and p["mark"][-1] == "buy" and "gap" not in p["mark"][-5:]
    gold = D.book_lean_words(D.book_lean(GOLD_BIDS, GOLD_ASKS), D.et_stamp(TN - 1))
    assert all(p["now"][k] == gold[k] for k in gold)


def test_N_late_ticker_shows_gap_at_the_end():
    p = D.book_lean_payload(cells_ending(5, TN - 2), TN + 0.2)
    assert p["now"]["t"] == TN and p["mark"][-2:] == ["gap", "gap"] and p["now"]["why"] == "gap"
    assert p["now"]["text"] == D.BOOK_LEAN_TEXT_BLANK and p["now"]["detail"] == D.BOOK_LEAN_WHY_WORDS["gap"]
    assert p["mark"][-5:-2] == ["buy", "buy", "buy"]


def test_N_future_and_too_old_cells_are_never_served():
    fut = D.book_lean_payload([D.book_lean_cell(TN + 5, GOLD_BIDS, GOLD_ASKS)], TN)
    assert fut["now"]["t"] == TN and fut["mark"] == ["gap"] * 60 and fut["lean"] == [None] * 60
    mix = D.book_lean_payload(cells_ending(1, TN) + [D.book_lean_cell(TN + 5, GOLD_BIDS, GOLD_ASKS)], TN)
    assert mix["now"]["t"] == TN and mix["mark"][-1] == "buy" and mix["mark"].count("buy") == 1
    old = D.book_lean_payload([D.book_lean_cell(TN - 60, GOLD_BIDS, GOLD_ASKS),
                               D.book_lean_cell(TN, GOLD_BIDS, GOLD_ASKS)], TN)
    assert old["mark"][0] == "gap" and old["mark"].count("buy") == 1


def test_N_no_cells_is_sixty_gaps():
    p = D.book_lean_payload([], TN)
    assert p["mark"] == ["gap"] * 60 and p["lean"] == [None] * 60
    assert p["now"]["t"] == TN and p["now"]["why"] == "gap" and p["now"]["pct"] is None
    assert all(p["now"][k] is None for k in D.BOOK_LEAN_READ_KEYS if k != "why")


def test_payload_blank_cells_mark_their_why():
    cells = [D.book_lean_cell(TN - 1, lv(10.02, 1.0), lv(10.0, 1.0)), D.book_lean_cell(TN, lv(10.0, 1.0), [])]
    p = D.book_lean_payload(cells, TN)
    assert p["mark"][-2:] == ["crossed", "one_side"] and p["lean"][-2:] == [None, None]
    assert p["now"]["detail"] == D.BOOK_LEAN_WHY_WORDS["one_side"]


def test_the_words_are_served():
    p = D.book_lean_payload(cells_ending(3), TN)
    assert p["what"] == D.BOOK_LEAN_WHAT and p["honesty"] == D.BOOK_LEAN_HONESTY
    assert p["tag"] == D.BOOK_LEAN_TAG == "UNMEASURED" and p["label"] == "Book lean"
    assert p["whys"] == D.BOOK_LEAN_WHY_WORDS and p["whys"] is not D.BOOK_LEAN_WHY_WORDS


def test_N_nan_is_never_served():
    nan, inf = float("nan"), float("inf")
    cells = [D.BookLeanCell(TN - 1, nan, inf, nan, -inf, nan, inf, "buy", None),
             D.BookLeanCell(TN, nan, inf, nan, -inf, nan, nan, "buy", None)]
    text = D.dumps(D.book_lean_payload(cells, TN))
    assert "NaN" not in text and "Infinity" not in text
    p = strict(text)
    assert p["lean"][-1] is None and p["now"]["text"] == D.BOOK_LEAN_TEXT_BLANK


# ── book_payload ───────────────────────────────────────────────────────────────────────────────────────────────
def _book():
    b = D.Book("AAPL")
    for o in [ins(0, 1, 190.0, 100, "NSDQ"), ins(1, 1, 189.99, 200, "ARCA"), ins(0, 0, 190.02, 300, "NSDQ")]:
        b.apply(o, 1764421234.0)
    return b


def test_book_payload_carries_book_lean_after_agg_when_ok():
    lean = D.book_lean_payload(cells_ending(2), TN)
    p = D.book_payload("AAPL", state="ok", provider="fake", fake=True, rev="r", book=_book(), agg={"x": 1}, lean=lean)
    assert list(p) == BOOK_KEYS and p["book_lean"] is lean
    q = D.book_payload("AAPL", state="ok", provider="fake", fake=True, rev="r", book=_book())
    assert list(q) == BOOK_KEYS and q["book_lean"] is None


@pytest.mark.parametrize("state", [s for s in D.STATES if s != "ok"])
def test_N_book_payload_not_ok_never_carries_book_lean(state):
    lean = D.book_lean_payload(cells_ending(2), TN)
    p = D.book_payload("AAPL", state=state, provider="ibkr", fake=False, rev="r", book=_book(), lean=lean)
    assert list(p) == BOOK_KEYS and p["book_lean"] is None


def test_N_ok_without_a_book_and_service_down_carry_none():
    lean = D.book_lean_payload(cells_ending(2), TN)
    assert D.book_payload("X", state="ok", provider="ibkr", fake=False, rev="r", lean=lean)["book_lean"] is None
    p = D.service_down_payload("TSLA")
    assert list(p) == BOOK_KEYS and p["book_lean"] is None


def test_N_honesty_is_byte_identical():
    assert D.HONESTY == ("resting orders on lit venues only — about half of US volume trades off-exchange; orders can "
                         "be pulled (spoofing); UNMEASURED — no study says the book predicts price")


# ── the manager ────────────────────────────────────────────────────────────────────────────────────────────────
def test_one_cell_a_second_on_his_book():
    m, _, clock = mk()
    e = live(m)
    t0 = int(T0)
    for i in range(100):
        m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 100.0 + i)])
        tick(m, clock, t0 + i)
    assert len(e.lean) == 60 and e.lean.maxlen == D.BOOK_LEAN_STRIP_S
    assert e.lean[0].t == e.lean[-1].t - 59 and e.lean[-1].t == t0 + 99
    assert [c.t for c in e.lean] == list(range(t0 + 40, t0 + 100))
    assert e.lean[-1].bid_size == 199.0 and e.lean[-1].side == "buy"


def test_N_two_ticks_inside_one_second_make_one_cell():
    m, _, clock = mk()
    e = live(m)
    tick(m, clock, T0)
    clock.t = T0 + 0.6
    m.tick_second(T0 + 0.6)
    assert len(e.lean) == 1 and e.lean[0].t == int(T0)


def _buy_book(m, sym="AAPL"):
    e = live(m, sym)
    m.on_ops(sym, [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 500.0)])
    return e


def test_C1_a_still_book_repeats_its_reading_through_the_manager():
    m, _, clock = mk()
    e = _buy_book(m)
    t0 = int(T0)
    for i in range(4):                                            # no on_ops after the first tick
        tick(m, clock, t0 + i)
    assert [c.t for c in e.lean] == [t0, t0 + 1, t0 + 2, t0 + 3]
    assert all(c.side == "buy" and c.why is None for c in e.lean)
    assert len({c[1:] for c in e.lean}) == 1
    p = m.book("AAPL")["book_lean"]
    assert p["mark"][-4:] == ["buy"] * 4 and p["now"]["t"] == t0 + 3


def test_C1_N_rejected_ops_only_still_give_a_valued_cell():
    m, _, clock = mk()
    e = _buy_book(m)
    tick(m, clock, T0)
    seq = e.book.seq
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, 7, 99.99, 1.0), op(9, D.OP_DELETE, D.SIDE_ASK)])     # both rejected
    assert e.book.seq == seq
    tick(m, clock, T0 + 1)
    assert len(e.lean) == 2 and e.lean[-1].side == "buy" and e.lean[-1].lean is not None


def test_C1_N_on_ops_is_untouched_and_there_is_no_ops_tick():
    assert "lean" not in inspect.getsource(S.DepthManager.on_ops)
    m, _, _ = mk()
    e = live(m)
    assert not hasattr(e, "ops_tick")
    assert "ops_tick" not in Path(S.__file__).read_text(encoding="utf-8")
    assert "quiet" not in DEPTH_SRC.split("BOOK_LEAN_STRIP_S = ", 1)[1].split("class BookLeanCell", 1)[0]


def _client(m):
    return TestClient(S.build_app(m))


def test_every_cell_moves_rev_never_behind_a_204():
    m, _, clock = mk()
    _buy_book(m)
    tick(m, clock, T0)
    r1 = m.book("AAPL")["rev"]
    tick(m, clock, T0 + 1)
    r2 = m.book("AAPL")["rev"]
    assert r1 != r2
    c = _client(m)
    assert c.get("/book/AAPL", params={"if_rev": r2}).status_code == 204
    tick(m, clock, T0 + 2)
    resp = c.get("/book/AAPL", params={"if_rev": r2})
    assert resp.status_code == 200
    bl = strict(resp.text)["book_lean"]
    assert bl["now"]["t"] == int(T0) + 2 and bl["mark"][-3:] == ["buy"] * 3


def _sampler(m, sym="ZZZ"):
    m.rank([sym])
    assert run(m._sample_start(sym)) is True
    m.on_ops(sym, opening())
    return m._active[sym]


def test_N_sampler_names_never_get_a_cell_and_promotion_starts_the_strip():
    m, _, clock = mk()
    e = _sampler(m)
    assert e.role == R.ROLE_SAMPLER
    t0 = int(T0)
    for i in range(5):
        tick(m, clock, t0 + i)
    assert len(e.ring) == 5 and e.state == D.STATE_OK               # no vacuous pass: the ticks ran
    assert len(e.lean) == 0
    assert m.book("ZZZ", touch=False)["book_lean"] is None
    sub(m, "ZZZ")                                                   # he opens it: promoted
    assert e.role == R.ROLE_BOOK and len(e.lean) == 0
    tick(m, clock, t0 + 5)
    assert [c.t for c in e.lean] == [t0 + 5]
    p = m.book("ZZZ")["book_lean"]
    assert p["mark"][-1] == "even" and p["mark"][:-1] == ["gap"] * 59


def test_N_down_seconds_get_no_cell_and_show_as_gap():
    m, _, clock = mk()
    e = _buy_book(m)
    t0 = int(T0)
    for i in range(3):
        tick(m, clock, t0 + i)
    m.on_conn(False)
    for i in range(3, 6):
        tick(m, clock, t0 + i)
    assert len(e.lean) == 3
    assert m.book("AAPL")["book_lean"] is None
    m.on_conn(True)
    m.on_ops("AAPL", opening())
    tick(m, clock, t0 + 6)
    p = m.book("AAPL")["book_lean"]
    assert p["mark"][-7:] == ["buy", "buy", "buy", "gap", "gap", "gap", "even"]


@pytest.mark.parametrize("why,ops", [
    ("one_side", [ins(0, D.SIDE_BID, 10.00, 100.0)]),
    ("crossed", [ins(0, D.SIDE_BID, 10.02, 100.0), ins(0, D.SIDE_ASK, 10.00, 100.0)]),
    ("locked", [ins(0, D.SIDE_BID, 10.00, 100.0), ins(0, D.SIDE_ASK, 10.00, 300.0)]),
])
def test_N_one_sided_crossed_locked_live_books(why, ops):
    m, _, clock = mk()
    sub(m, "X")
    m.on_ops("X", ops)
    tick(m, clock, T0)
    e = m._active["X"]
    assert e.state == D.STATE_OK and len(e.lean) == 1
    assert e.lean[0].why == why and e.lean[0].lean is None and e.lean[0].side is None
    p = m.book("X")["book_lean"]
    assert p["mark"][-1] == why and p["now"]["detail"] == D.BOOK_LEAN_WHY_WORDS[why]


def test_http_book_and_subscribe_carry_book_lean_strict_and_no_store():
    m, _, clock = mk()
    c = _client(m)
    r = c.post("/subscribe", json={"symbol": "AAPL"})
    assert r.status_code == 200 and "book_lean" in r.json()["book"] and r.json()["book"]["book_lean"] is None
    _buy_book(m)
    tick(m, clock, T0)
    r = c.get("/book/AAPL")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store, private"
    body = strict(r.text)
    assert list(body) == BOOK_KEYS and list(body["book_lean"]) == list(D.BOOK_LEAN_KEYS)
    assert body["book_lean"]["now"]["side"] == "buy"
    r = c.post("/subscribe", json={"symbol": "AAPL"})
    assert r.status_code == 200
    assert strict(r.text)["book"]["book_lean"]["now"]["t"] == int(T0)


def test_fake_feed_120_ticks():
    prov = D.FakeDepthProvider()
    m, _, clock = mk(provider=prov)
    sub(m, "AAPL")
    t0 = int(T0)
    marks = set()
    prev_t = None
    for i in range(120):
        for _ in range(10):
            prov.step()
        tick(m, clock, t0 + i)
        p = m.book("AAPL")["book_lean"]
        assert len(p["lean"]) == len(p["mark"]) == 60
        if prev_t is not None:
            assert p["now"]["t"] == prev_t + 1
        prev_t = p["now"]["t"]
        marks.add(p["mark"][-1])
        strict(D.dumps(p))
    assert "buy" in marks and "sell" in marks
    st = m.status()["sanity"]
    assert st["shift_violations"] == 0 and st["overflow"] == 0


def _keys(o, out):
    if isinstance(o, dict):
        for k, v in o.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(o, (list, tuple)):
        for v in o:
            _keys(v, out)
    return out


def test_N_nothing_else_moved():
    m, _, clock = mk()
    _buy_book(m)
    tick(m, clock, T0)
    st = m.status()
    assert list(st) == STATUS_KEYS and list(st["symbols"][0]) == STATUS_SYMBOL_KEYS
    assert "book_lean" not in _keys(st, set())
    m.rank(["AAPL", "MSFT"])
    assert "book_lean" not in _keys(m.rank_payload(), set())
    assert "lean" not in inspect.getsource(S.DepthManager._record)


_ASK_QUOTE = ('"reg the order flow can you implement a bullish vs bearish signal realtime sec on sec calculation based '
              'on ask vs spread."')
_BNAI_MSG = "No tseeing update for BNAI"
_REPO = Path(__file__).resolve().parents[2]
_ASK_FILES = ("backend/orderflow/depth_service.py", "backend/tests/test_depth_lean_2026_12_08.py",
              "frontend/src/lib/depthLean.ts", "frontend/src/lib/depthLean.test.ts",
              "frontend/src/components/DepthLean.tsx", "frontend/src/components/DepthLean.test.tsx")


def _head_flat(rel: str, n: int = 40) -> str:
    """The file's first `n` lines joined to one line, comment markers stripped."""
    head = (_REPO / rel).read_text(encoding="utf-8").split("\n")[:n]
    return " ".join(re.sub(r'^\s*(?:/\*\*|\*/|\*|"""|#)?\s?', "", ln).strip() for ln in head)


def test_book_lean_names_the_same_ask_on_both_sides():
    """depth_service.py, this file and the four FE files quote ONE ask (the ~14:50 ET message), word for word."""
    seen = 0
    for rel in _ASK_FILES:
        assert (_REPO / rel).exists(), rel
        flat = _head_flat(rel)
        assert _ASK_QUOTE in flat and "2026-12-08 ~14:50 ET" in flat, rel
        seen += 1
    assert seen == 6
    assert _ASK_QUOTE in " ".join((S.__doc__ or "").split())


def test_N_bnai_question_is_never_quoted_as_the_book_lean_ask():
    for rel in _ASK_FILES:
        text = (_REPO / rel).read_text(encoding="utf-8")
        if rel.endswith("test_depth_lean_2026_12_08.py"):
            text = text.split("_ASK_QUOTE = ", 1)[0]
        assert _BNAI_MSG not in text, rel
        assert "multiole" not in text, rel


def test_words_overflow_reading_reads_blank_never_raises():
    from orderflow import depth as d
    junk = {"side": "buy", "bid_size": 10**400, "ask_size": 100, "micro": 1.0, "lean": 0.6}
    out = d.book_lean_words(junk, "17:00:00")
    assert out["pct"] is None and out["text"] == d.BOOK_LEAN_TEXT_BLANK
