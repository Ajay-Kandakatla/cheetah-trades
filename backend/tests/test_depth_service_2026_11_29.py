"""📖 IBKR live order book — the depth service (spec 3.6, be-service, 2026-11-29).

Ajay 2026-11-29, verbatim: "Let's do IBKR with API please"
🔴 OUTSIDE Gajjala's playbook (he reads volume bars, not the book). DISPLAY ONLY, UNMEASURED, READ-ONLY.

The manager is driven by hand: a recording provider (and the real FakeDepthProvider through step()), a fake
clock, tick_second() called directly. The HTTP app runs under TestClient with an injected manager (no provider
loop). No test sleeps on the wall clock, no test opens a socket. NEGATIVE cases are marked "N:".
"""
from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orderflow import depth as D
from orderflow import depth_service as S

T0 = 1764421200.0          # 2025-11-29 08:00:00 ET, a multiple of 15 and of 60
ROWS = 5
SRC = Path(S.__file__).read_text()


# ── fixtures ───────────────────────────────────────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self, t: float = T0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class RecProvider(D.DepthProvider):
    name = D.PROVIDER_FAKE
    fake = True

    def __init__(self, fail_unsub: bool = False) -> None:
        self.calls = []
        self.fail_unsub = fail_unsub

    async def run(self, sink) -> None:
        await asyncio.Event().wait()

    async def stop(self) -> None:
        self.calls.append(("stop",))

    async def subscribe(self, symbol, num_rows, ref_price=None) -> None:
        self.calls.append(("sub", symbol))

    async def unsubscribe(self, symbol) -> None:
        self.calls.append(("unsub", symbol))
        if self.fail_unsub:
            raise RuntimeError("boom")

    def info(self) -> dict:
        return {"host": "test"}


def mk(max_symbols=3, num_rows=ROWS, rule=D.ROW_RULE_SHIFT, up=True, provider=None, **kw):
    clock = Clock()
    mono = Clock(1000.0)
    prov = provider or RecProvider()
    m = S.DepthManager(prov, max_symbols=max_symbols, num_rows=num_rows, row_rule=rule, clock=clock, mono=mono, **kw)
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


async def alive(m, sym="AAPL"):
    await m.subscribe(sym)
    m.on_ops(sym, opening())
    return m._active[sym]


def strict(text: str):
    def _no(c):
        raise ValueError(c)
    return json.loads(text, parse_constant=_no)


NOTE_TEXT = "Requested market data requires additional subscription for API. Need additional market data permissions."
NOSUB_TEXT = "Not subscribed to requested market data."


# ── LRU ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_lru_evicts_oldest_unsubscribe_before_subscribe():
    m, p, _ = mk()
    sub(m, "A", "B", "C")
    ans = sub(m, "D")
    assert ans["evicted"] == "A" and ans["symbol"] == "D" and ans["ok"] is True
    assert ans["notice"] == D.limit_words(3)
    assert p.calls.index(("unsub", "A")) < p.calls.index(("sub", "D"))
    a = m.book("A")
    assert a["state"] == D.STATE_EVICTED and a["text"] == D.limit_words(3)
    assert list(m._active) == ["B", "C", "D"]


def test_lru_reading_a_book_moves_it_to_the_end():
    m, p, _ = mk()
    sub(m, "A", "B", "C")
    m.book("A")
    assert sub(m, "D")["evicted"] == "B"


def test_lru_book_without_touch_does_not_move():
    m, p, _ = mk()
    sub(m, "A", "B", "C")
    m.book("A", touch=False)
    assert sub(m, "D")["evicted"] == "A"


def test_negative_resubscribing_an_active_symbol_evicts_nobody():
    m, p, _ = mk()
    sub(m, "A", "B", "C")
    ans = sub(m, "A")
    assert ans["evicted"] is None and ans["notice"] is None
    assert ("unsub", "B") not in p.calls and len([c for c in p.calls if c[0] == "sub"]) == 3


@pytest.mark.parametrize("raw,want", [("0", 1), ("61", 60), ("junk", 3), ("5", 5)])
def test_max_symbols_env_clamps(raw, want):
    m = S.build_manager({"DEPTH_MAX_SYMBOLS": raw})
    assert m.max_symbols == want
    assert m.max_symbols <= D.MAX_SYMBOLS_HARD


def test_negative_bad_symbol_raises_on_the_manager():
    m, _, _ = mk()
    with pytest.raises(ValueError):
        sub(m, "../x")


# ── states (3.4 through on_error) ──────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("code,sym,want", [
    (100, None, D.STATE_PACING),
    (316, "AAPL", D.STATE_HALTED),
    (326, None, D.STATE_CLIENT_ID),
    (10197, None, D.STATE_COMPETING),
    (502, None, D.STATE_NOT_CONNECTED),
    (504, None, D.STATE_NOT_CONNECTED),
    (1300, None, D.STATE_NOT_CONNECTED),
    (1100, None, D.STATE_UPSTREAM_DOWN),
    (2110, None, D.STATE_UPSTREAM_DOWN),
    (99999, "AAPL", D.STATE_ERROR),
])
def test_states_from_ib_codes_on_a_flowing_book(code, sym, want):
    m, _, _ = mk()
    live(m)
    m.on_error(sym, code, "some text")
    b = m.book("AAPL")
    assert b["state"] == want
    assert b["ib_text"] == f"IBKR {code}: some text"


@pytest.mark.parametrize("code", [200, 309])
def test_drop_codes_leave_the_active_set_but_keep_their_words(code):
    m, p, _ = mk()
    live(m)
    m.on_error("AAPL", code, "x")
    assert "AAPL" not in m._active
    b = m.book("AAPL")
    want = D.STATE_UNKNOWN_SYMBOL if code == 200 else D.STATE_IB_LIMIT
    assert b["state"] == want and b["text"] == D.WORDS[want] and b["ib_text"] == f"IBKR {code}: x"
    run(m.drain())
    assert ("unsub", "AAPL") in p.calls
    fresh = sub(m, "AAPL")
    assert fresh["book"]["state"] == D.STATE_WAITING


@pytest.mark.parametrize("code", [2103, 2104, 2105, 2106, 2108, 2158])
def test_negative_farm_status_codes_change_nothing(code):
    m, _, _ = mk()
    e = live(m)
    before = m.book("AAPL")
    m.on_error(None, code, "farm ok")
    after = m.book("AAPL")
    assert after["rev"] == before["rev"] and after["state"] == D.STATE_OK


def test_no_subscription_only_on_an_empty_book_and_only_after_the_wait():
    m, _, clock = mk()
    sub(m, "X")
    m.on_error("X", 354, NOSUB_TEXT)
    assert m.book("X")["state"] == D.STATE_WAITING
    clock.t += D.FIRST_BOOK_WAIT_S - 0.1
    assert m.book("X")["state"] == D.STATE_WAITING
    clock.t += 0.1
    b = m.book("X")
    assert b["state"] == D.STATE_NO_SUBSCRIPTION and b["text"] == "no depth subscription on the IBKR account"


@pytest.mark.parametrize("code", [354, 10090, 10186])
def test_negative_a_permission_line_while_rows_flow_stays_ok(code):
    m, _, clock = mk()
    live(m)
    m.on_error("AAPL", code, "Part of requested market data is not subscribed.")
    clock.t += D.FIRST_BOOK_WAIT_S + 5
    b = m.book("AAPL")
    assert b["state"] == D.STATE_OK and b["bids"] and b["venues_note"] == "Part of requested market data is not subscribed."


def test_316_resubscribes_once_and_not_again_inside_the_resync_window():
    m, p, _ = mk()
    live(m)
    m.on_error("AAPL", 316, "Market depth data has been HALTED. Please re-subscribe.")
    assert m.book("AAPL")["state"] == D.STATE_HALTED
    run(m.drain())
    assert p.calls[-2:] == [("unsub", "AAPL"), ("sub", "AAPL")]
    assert m.book("AAPL")["state"] == D.STATE_WAITING
    n = len(p.calls)
    m.on_error("AAPL", 316, "again")                        # N: inside RESYNC_MIN_S
    run(m.drain())
    assert len(p.calls) == n
    assert m.book("AAPL")["state"] == D.STATE_HALTED


def test_316_again_after_the_window_resubscribes_again():
    m, p, _ = mk()
    live(m)
    m.on_error("AAPL", 316, "x")
    run(m.drain())
    m._mono.t += D.RESYNC_MIN_S
    m.on_error("AAPL", 316, "x")
    run(m.drain())
    assert p.calls.count(("unsub", "AAPL")) == 2


@pytest.mark.parametrize("code", [1101, 1102])
def test_1101_1102_clear_upstream_down_and_resubscribe_all(code):
    m, p, _ = mk()
    live(m, "AAPL")
    live(m, "MSFT")
    m.on_error(None, 1100, "lost")
    assert m.book("AAPL")["state"] == D.STATE_UPSTREAM_DOWN
    m.on_error(None, code, "restored")
    run(m.drain())
    for s in ("AAPL", "MSFT"):
        assert p.calls.index(("unsub", s)) < len(p.calls)
        assert ("sub", s) in p.calls[p.calls.index(("unsub", s)):]
        assert m.book(s)["state"] == D.STATE_WAITING      # books reset by the re-subscribe


def test_first_op_after_halted_returns_ok():
    m, _, _ = mk()
    live(m)
    m.on_error("AAPL", 316, "x")
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 500)])
    assert m.book("AAPL")["state"] == D.STATE_OK


def test_c6_note_class_on_an_empty_book_stays_waiting():
    """C6: a 2152-class line is a NOTE, never no_subscription."""
    m, _, clock = mk()
    sub(m, "X")
    m.on_error("X", 2152, NOTE_TEXT)
    b = m.book("X")
    assert b["state"] == D.STATE_WAITING and b["venues_note"] == NOTE_TEXT
    clock.t += D.FIRST_BOOK_WAIT_S + 1
    b = m.book("X")
    assert b["state"] == D.STATE_WAITING and b["venues_note"] == NOTE_TEXT
    assert b["state"] != D.STATE_NO_SUBSCRIPTION


def test_c6_note_class_while_rows_flow_is_ok_with_the_note():
    """C6."""
    m, _, _ = mk()
    live(m)
    m.on_error("AAPL", 2152, NOTE_TEXT)
    b = m.book("AAPL")
    assert b["state"] == D.STATE_OK and b["venues_note"] == NOTE_TEXT and b["bids"]


def test_c6_note_without_a_symbol_goes_to_the_status():
    """C6."""
    m, _, _ = mk()
    m.on_error(None, 2152, NOTE_TEXT)
    assert m.status()["info"]["last_note"] == NOTE_TEXT


@pytest.mark.parametrize("code,want", [(100, D.STATE_PACING), (10197, D.STATE_COMPETING), (1100, D.STATE_UPSTREAM_DOWN)])
def test_planner_conn_soft_state_clears_on_the_next_op(code, want):
    """[planner, with C1] a conn-scope state has a way back: the first applied op."""
    m, _, _ = mk()
    live(m)
    m.on_error(None, code, "x")
    assert m.book("AAPL")["state"] == want
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 700)])
    assert m.book("AAPL")["state"] == D.STATE_OK


def test_planner_conn_soft_state_clears_on_an_op_of_another_symbol():
    m, _, _ = mk()
    live(m, "AAPL")
    live(m, "MSFT")
    m.on_error(None, 100, "pacing")
    m.on_ops("MSFT", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 700)])
    assert m.book("AAPL")["state"] == D.STATE_OK


def test_planner_unknown_code_on_a_symbol_clears_on_its_next_op():
    """[planner, with C6]."""
    m, _, _ = mk()
    live(m)
    m.on_error("AAPL", 4242, "odd")
    assert m.book("AAPL")["state"] == D.STATE_ERROR
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 700)])
    b = m.book("AAPL")
    assert b["state"] == D.STATE_OK and b["ib_text"] is None


@pytest.mark.parametrize("code,want", [(326, D.STATE_CLIENT_ID), (504, D.STATE_NOT_CONNECTED)])
def test_negative_client_id_and_not_connected_do_not_clear_on_an_op(code, want):
    m, _, _ = mk()
    live(m)
    m.on_error(None, code, "x")
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 700)])
    assert m.book("AAPL")["state"] == want
    m.on_conn(True)
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 800)])
    assert m.book("AAPL")["state"] == D.STATE_OK


def test_connecting_before_the_first_answer_then_client_id_on_326():
    m, _, _ = mk(up=False)
    sub(m, "AAPL")
    assert m.book("AAPL")["state"] == D.STATE_CONNECTING
    assert m.status()["conn"] == "connecting"
    m.on_conn(False, 326, "Unable to connect as the client id is already in use.")
    assert m.book("AAPL")["state"] == D.STATE_CLIENT_ID
    m.on_conn(True)
    assert m.book("AAPL")["state"] == D.STATE_WAITING


def test_negative_late_error_for_a_name_not_active_changes_nothing():
    m, _, _ = mk()
    live(m)
    r = m.book("AAPL")["rev"]
    m.on_error("ZZZ", 354, NOSUB_TEXT)
    assert m.book("AAPL")["rev"] == r
    assert m.status()["info"]["late_errors"] == 1
    assert m.book("ZZZ")["state"] == D.STATE_NOT_SUBSCRIBED


# ── C2: on_reset owns book resets ──────────────────────────────────────────────────────────────────────────────
def test_c2_317_error_alone_leaves_the_rows():
    """C2: on_error(sym, 317) is words only."""
    m, _, _ = mk()
    e = live(m)
    rows = list(e.book.bids)
    m.on_error("AAPL", 317, "Market depth data has been RESET. Please empty deep book contents before applying any new entries.")
    assert e.book.bids == rows and e.shadow.bids
    assert m.book("AAPL")["state"] == D.STATE_OK


def test_c2_on_reset_empties_main_and_shadow_and_drops_prev():
    """C2."""
    m, _, clock = mk()
    e = live(m)
    m.tick_second(clock.t)
    assert e.prev is not None
    m.on_reset("AAPL")
    assert not e.book.bids and not e.book.asks and not e.shadow.bids and not e.shadow.asks
    assert e.prev is None
    assert m.book("AAPL")["state"] == D.STATE_WAITING


# ── never a blank book ─────────────────────────────────────────────────────────────────────────────────────────
def _state_payload(state):
    m, _, clock = mk()
    if state == D.STATE_CONNECTING:
        m, _, clock = mk(up=False)
        live(m)
        return m.book("AAPL")
    if state == D.STATE_EVICTED:
        m, _, _ = mk(max_symbols=1)
        live(m, "A")
        sub(m, "B")
        return m.book("A")
    if state == D.STATE_NOT_SUBSCRIBED:
        return m.book("NEVER")
    if state == D.STATE_SERVICE_DOWN:
        return D.service_down_payload("AAPL")
    live(m)
    if state == D.STATE_WAITING:
        m.on_reset("AAPL")
    elif state == D.STATE_NO_SUBSCRIPTION:
        m.on_reset("AAPL")
        m.on_error("AAPL", 354, NOSUB_TEXT)
        clock.t += D.FIRST_BOOK_WAIT_S
    elif state == D.STATE_NOT_CONNECTED:
        m.on_conn(False)
    else:
        code = {D.STATE_UPSTREAM_DOWN: (None, 1100), D.STATE_IB_LIMIT: ("AAPL", 309),
                D.STATE_UNKNOWN_SYMBOL: ("AAPL", 200), D.STATE_HALTED: ("AAPL", 316), D.STATE_PACING: (None, 100),
                D.STATE_CLIENT_ID: (None, 326), D.STATE_COMPETING: (None, 10197), D.STATE_ERROR: ("AAPL", 4242)}[state]
        m.on_error(code[0], code[1], "x")
    return m.book("AAPL")


NON_OK = [D.STATE_WAITING, D.STATE_CONNECTING, D.STATE_NOT_CONNECTED, D.STATE_UPSTREAM_DOWN, D.STATE_NO_SUBSCRIPTION,
          D.STATE_IB_LIMIT, D.STATE_UNKNOWN_SYMBOL, D.STATE_HALTED, D.STATE_PACING, D.STATE_CLIENT_ID,
          D.STATE_COMPETING, D.STATE_EVICTED, D.STATE_NOT_SUBSCRIBED, D.STATE_SERVICE_DOWN, D.STATE_ERROR]


@pytest.mark.parametrize("state", NON_OK)
def test_never_a_blank_book(state):
    b = _state_payload(state)
    assert b["state"] == state
    assert isinstance(b["text"], str) and b["text"].strip()
    assert b["bids"] == [] and b["asks"] == []
    assert b["honesty"] == D.HONESTY and b["coverage"] == D.COVERAGE


def test_ok_book_has_levels_and_no_text():
    m, _, _ = mk()
    live(m)
    b = m.book("AAPL")
    assert b["state"] == D.STATE_OK and b["text"] is None and len(b["bids"]) == 3 and len(b["asks"]) == 3
    assert b["banner"] == D.FAKE_BANNER


# ── reconnect ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_reconnect_resets_books_and_writes_no_heat_while_down():
    m, _, clock = mk()
    e = live(m)
    m.tick_second(clock.t)
    assert e.col_seq == 1
    m.on_conn(False)
    assert not e.book.bids and not e.shadow.bids
    b = m.book("AAPL")
    assert b["state"] == D.STATE_NOT_CONNECTED and b["text"] == "not connected — IB Gateway not running"
    assert m.status()["conn"] == "down"
    for _ in range(3):
        clock.t += 1
        m.tick_second(clock.t)
    assert e.col_seq == 1 and len(e.ring) == 1                     # N: no column while down
    m.on_conn(True)
    m.on_ops("AAPL", opening())
    clock.t += 1
    m.tick_second(clock.t)
    assert e.col_seq == 2 and m.book("AAPL")["state"] == D.STATE_OK


# ── tick_second ────────────────────────────────────────────────────────────────────────────────────────────────
def test_tick_second_aggregates_col_seq_and_quiet_reuse():
    m, _, clock = mk()
    e = live(m)
    m.tick_second(clock.t)
    m.tick_second(clock.t + 1)
    b = m.book("AAPL")
    assert b["agg"] is not None and b["agg"]["bid_total"] == 600.0
    assert b["col_seq"] == 2
    assert e.ring[-1][1] is e.ring[-2][1]                           # quiet book: same arrays
    assert e.ring.maxlen == D.HISTORY_MAX_S


def test_negative_two_ticks_inside_one_second_write_one_column():
    m, _, clock = mk()
    e = live(m)
    m.tick_second(clock.t + 0.1)
    r = m.book("AAPL")["rev"]
    m.tick_second(clock.t + 0.9)
    assert e.col_seq == 1 and len(e.ring) == 1
    assert m.book("AAPL")["rev"] == r


# ── C9a: no added / pulled across a gap ────────────────────────────────────────────────────────────────────────
ADD_KEYS = ("added_bid", "pulled_bid", "added_ask", "pulled_ask")


def _agg_after(gap: str):
    m, p, clock = mk()
    live(m)
    m.tick_second(clock.t)
    if gap == "reset":
        m.on_reset("AAPL")
        m.on_ops("AAPL", opening())
    elif gap == "resubscribe":
        m.on_error("AAPL", 316, "x")
        run(m.drain())
        m.on_ops("AAPL", opening())
    elif gap == "down":
        m.on_conn(False)
        m.tick_second(clock.t + 1)
        m.on_conn(True)
        m.on_ops("AAPL", opening())
        return m, clock.t + 2
    elif gap == "late":
        return m, clock.t + 2
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 900)])
    return m, clock.t + 1


@pytest.mark.parametrize("gap", ["reset", "resubscribe", "down", "late"])
def test_c9a_added_pulled_none_after_a_gap(gap):
    """C9a: the previous snapshot is dropped on a reset, a re-subscribe, a down period and a missed second."""
    m, t = _agg_after(gap)
    m.tick_second(t)
    agg = m.book("AAPL")["agg"]
    assert agg is not None
    for k in ADD_KEYS:
        assert agg[k] is None, (gap, k)


def test_c9a_negative_normal_next_second_gives_numbers():
    """C9a."""
    m, _, clock = mk()
    live(m)
    m.tick_second(clock.t)
    m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 900)])
    m.tick_second(clock.t + 1)
    agg = m.book("AAPL")["agg"]
    assert agg["added_bid"] == 800.0 and agg["pulled_bid"] == 0
    for k in ADD_KEYS:
        assert isinstance(agg[k], (int, float))


# ── C5: row checks, the shadow book, the trim ──────────────────────────────────────────────────────────────────
def _bad_order(m, sym="AAPL"):
    m.on_ops(sym, [ins(0, D.SIDE_BID, 99.0, 100), ins(1, D.SIDE_BID, 99.5, 100), ins(0, D.SIDE_ASK, 100.5, 100)])


def test_c5_out_of_order_counts_per_second_keeps_ok_and_never_resubscribes():
    """C5: a failed row check prints words; it never re-subscribes."""
    m, p, clock = mk()
    sub(m, "AAPL")
    _bad_order(m)
    calls = list(p.calls)
    m.tick_second(clock.t)
    m.tick_second(clock.t + 0.5)
    m.tick_second(clock.t + 1)
    st = m.status()["sanity"]
    assert st["shift_violations"] == 2 and st["last_at_et"]
    b = m.book("AAPL")
    assert b["state"] == D.STATE_OK and b["sanity_note"] == D.SANITY_NOTE and b["bids"]
    run(m.drain())
    assert p.calls == calls                                          # N: no unsubscribe / subscribe


def test_c5_negative_out_of_order_between_ticks_counts_nothing():
    """C5: counted once a SECOND, never per batch."""
    m, _, clock = mk()
    sub(m, "AAPL")
    _bad_order(m)
    m.on_ops("AAPL", [op(1, D.OP_UPDATE, D.SIDE_BID, 98.5, 100)])
    m.tick_second(clock.t)
    st = m.status()["sanity"]
    assert st["shift_violations"] == 0 and st["overwrite_violations"] == 0
    assert m.book("AAPL")["sanity_note"] is None


def test_c5_shadow_runs_the_other_rule():
    """C5."""
    m, _, _ = mk(rule=D.ROW_RULE_OVERWRITE)
    e = live(m)
    assert e.book.rule == D.ROW_RULE_OVERWRITE and e.shadow.rule == D.ROW_RULE_SHIFT
    assert m.status()["sanity"]["row_rule"] == D.ROW_RULE_OVERWRITE
    m2, _, _ = mk()
    e2 = live(m2)
    assert e2.book.rule == D.ROW_RULE_SHIFT and e2.shadow.rule == D.ROW_RULE_OVERWRITE


def test_c5_diverged_counts_an_insert_at_an_occupied_row():
    """C5."""
    m, _, clock = mk()
    live(m)
    m.on_ops("AAPL", [ins(0, D.SIDE_BID, 99.995, 50)])
    m.tick_second(clock.t)
    assert m.status()["sanity"]["diverged_s"] == 1


def test_c5_negative_appends_and_updates_never_diverge():
    """C5."""
    m, _, clock = mk()
    live(m)
    for i in range(5):
        m.on_ops("AAPL", [op(i % 3, D.OP_UPDATE, D.SIDE_ASK, round(100.01 + 0.01 * (i % 3), 2), 100 + i)])
        m.tick_second(clock.t + i)
    assert m.status()["sanity"]["diverged_s"] == 0


def test_c5_trim_at_the_boundary_counts_overflow_and_max_rows():
    """C5: the trim runs once a second, never at the insert."""
    m, _, clock = mk()
    sub(m, "AAPL")
    e = m._active["AAPL"]
    m.on_ops("AAPL", [ins(i, D.SIDE_BID, round(99.99 - 0.01 * i, 2)) for i in range(ROWS + 3)]
             + [ins(0, D.SIDE_ASK, 100.01)])
    assert len(e.book.bids) == ROWS + 3                               # not trimmed at the insert
    r = m.book("AAPL")["rev"]
    m.tick_second(clock.t + 0.2)
    st = m.status()["sanity"]
    assert st["overflow"] == 3 and st["max_rows"] == ROWS + 3
    assert len(e.book.bids) == ROWS
    assert m.book("AAPL")["rev"] != r


def test_c5_fake_feed_over_60_ticks_never_violates_or_overflows():
    """C5: the fake feed is written to the shift reading."""
    prov = D.FakeDepthProvider()
    m, _, clock = mk(provider=prov)                                   # the manager binds itself to the provider
    sub(m, "AAPL")
    for i in range(60):
        prov.step()
        m.tick_second(clock.t + i)
    st = m.status()["sanity"]
    assert st["shift_violations"] == 0 and st["overflow"] == 0
    assert m.book("AAPL")["state"] == D.STATE_OK


# ── C1: rev on the manager ─────────────────────────────────────────────────────────────────────────────────────
STATE_INPUTS = [
    ("err", None, 100), ("err", "AAPL", 200), ("err", "AAPL", 309), ("err", "AAPL", 316), ("err", None, 326),
    ("err", "AAPL", 354), ("err", None, 10197), ("err", None, 1100), ("err", None, 2110), ("err", "AAPL", 4242),
    ("note", "AAPL", 2152), ("conn", False, None), ("conn", True, None), ("reset", None, None),
    ("ops", None, None),
]


@pytest.mark.parametrize("kind,arg,code", STATE_INPUTS)
def test_c1_every_visible_change_moves_rev(kind, arg, code):
    """C1: rev moves on ANY visible change."""
    m, _, _ = mk()
    live(m)
    if kind == "conn" and arg is True:
        m.on_conn(False)
    r = m.book("AAPL")["rev"]
    if kind == "err":
        m.on_error(arg, code, "x")
    elif kind == "note":
        m.on_error(arg, code, NOTE_TEXT)
    elif kind == "conn":
        m.on_conn(arg)
    elif kind == "reset":
        m.on_reset("AAPL")
    else:
        m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 1234)])
    assert m.book("AAPL")["rev"] != r


def test_c1_a_finished_second_moves_rev():
    """C1."""
    m, _, clock = mk()
    live(m)
    r = m.book("AAPL")["rev"]
    m.tick_second(clock.t)
    assert m.book("AAPL")["rev"] != r


def test_c1_the_wait_flip_is_caught_at_the_read_without_a_tick():
    """C1: the FIRST_BOOK_WAIT_S flip moves rev at the next read."""
    m, _, clock = mk()
    sub(m, "X")
    m.on_error("X", 354, NOSUB_TEXT)
    r = m.book("X")["rev"]
    clock.t += D.FIRST_BOOK_WAIT_S
    b = m.book("X")
    assert b["rev"] != r and b["state"] == D.STATE_NO_SUBSCRIPTION


def test_c1_negative_two_reads_with_nothing_between_give_the_same_rev():
    """C1."""
    m, _, _ = mk()
    live(m)
    assert m.book("AAPL")["rev"] == m.book("AAPL")["rev"]
    sub(m, "X")
    assert m.book("X")["rev"] == m.book("X")["rev"]


def test_c1_negative_rev_never_repeats_across_two_managers():
    """C1: a different boot per process."""
    a, _, _ = mk()
    b, _, _ = mk()
    live(a)
    live(b)
    assert a.book("AAPL")["rev"] != b.book("AAPL")["rev"]
    assert a.book("NEVER")["rev"] != b.book("NEVER")["rev"]


# ── C1 through the HTTP layer (the critic's three) ─────────────────────────────────────────────────────────────
def _client(m):
    return TestClient(S.build_app(m))


def test_c1_http_354_reaches_the_reader_then_no_subscription():
    """C1 critic case 1: a 354 on an empty book must leave the service."""
    m, _, clock = mk()
    c = _client(m)
    assert c.post("/subscribe", json={"symbol": "X"}).status_code == 200
    r = c.get("/book/X")
    assert r.status_code == 200 and r.json()["state"] == D.STATE_WAITING
    r1 = r.json()["rev"]
    assert c.get("/book/X", params={"if_rev": r1}).status_code == 204
    m.on_error("X", 354, NOSUB_TEXT)
    r = c.get("/book/X", params={"if_rev": r1})
    assert r.status_code == 200 and r.json()["ib_text"] == f"IBKR 354: {NOSUB_TEXT}"
    latest = r.json()["rev"]
    clock.t += D.FIRST_BOOK_WAIT_S
    r = c.get("/book/X", params={"if_rev": latest})
    assert r.status_code == 200
    assert r.json()["state"] == D.STATE_NO_SUBSCRIPTION
    assert r.json()["text"] == "no depth subscription on the IBKR account"


def test_c1_http_1100_on_a_live_book_reaches_the_reader():
    """C1 critic case 2."""
    m, _, _ = mk()
    c = _client(m)
    c.post("/subscribe", json={"symbol": "AAPL"})
    m.on_ops("AAPL", opening())
    r = c.get("/book/AAPL").json()
    assert r["state"] == D.STATE_OK and r["bids"]
    m.on_error(None, 1100, "Connectivity between IB and the TWS has been lost.")
    resp = c.get("/book/AAPL", params={"if_rev": r["rev"]})
    assert resp.status_code == 200
    b = resp.json()
    assert b["state"] == D.STATE_UPSTREAM_DOWN and b["bids"] == [] and b["asks"] == []


def test_c1_http_the_flip_alone():
    """C1 critic case 3: time alone changes the state."""
    m, _, clock = mk()
    c = _client(m)
    c.post("/subscribe", json={"symbol": "X"})
    m.on_error("X", 354, NOSUB_TEXT)
    r2 = c.get("/book/X").json()["rev"]
    assert c.get("/book/X", params={"if_rev": r2}).status_code == 204
    clock.t += D.FIRST_BOOK_WAIT_S + 0.01
    resp = c.get("/book/X", params={"if_rev": r2})
    assert resp.status_code == 200 and resp.json()["state"] == D.STATE_NO_SUBSCRIPTION


def test_c1_http_negative_evicted_and_never_seen_answer_204_only_on_their_own_rev():
    """C1."""
    m, _, _ = mk(max_symbols=1)
    c = _client(m)
    c.post("/subscribe", json={"symbol": "A"})
    c.post("/subscribe", json={"symbol": "B"})
    for sym in ("A", "NEVER"):
        b = c.get(f"/book/{sym}").json()
        assert c.get(f"/book/{sym}", params={"if_rev": b["rev"]}).status_code == 204
        assert c.get(f"/book/{sym}", params={"if_rev": b["rev"] + "x"}).status_code == 200
        assert c.get(f"/book/{sym}", params={"if_rev": ""}).status_code == 200


def test_c1_http_negative_old_parameters_never_give_204():
    """C1: if_seq / if_col are gone."""
    m, _, _ = mk()
    c = _client(m)
    c.post("/subscribe", json={"symbol": "AAPL"})
    m.on_ops("AAPL", opening())
    b = c.get("/book/AAPL").json()
    r = c.get("/book/AAPL", params={"if_seq": b["seq"], "if_col": b["col_seq"]})
    assert r.status_code == 200 and r.content


def test_http_204_has_no_body_and_no_store():
    m, _, _ = mk()
    c = _client(m)
    c.post("/subscribe", json={"symbol": "AAPL"})
    b = c.get("/book/AAPL").json()
    r = c.get("/book/AAPL", params={"if_rev": b["rev"]})
    assert r.status_code == 204 and r.content == b""
    assert r.headers["cache-control"] == D.JSON_HEADERS["Cache-Control"]


# ── history ────────────────────────────────────────────────────────────────────────────────────────────────────
def _ticked(n):
    m, _, clock = mk(num_rows=3)
    live(m, n=3)
    for i in range(n):
        if i % 7 == 0:
            m.on_ops("AAPL", [op(0, D.OP_UPDATE, D.SIDE_BID, 99.99, 100 + i)])
        m.tick_second(clock.t + i)
    return m


def test_history_since_filters_and_is_on_the_step_grid():
    m = _ticked(60)
    h = run(m.history("AAPL"))
    assert h["step_s"] == 1 and len(h["cols"]) == 60
    ts = [c["t"] for c in h["cols"]]
    assert ts == sorted(ts)
    h2 = run(m.history("AAPL", since=T0 + 49))
    assert [c["t"] for c in h2["cols"]] == [int(T0) + i for i in range(50, 60)]
    h3 = run(m.history("AAPL", step=15))
    assert h3["step_s"] == 15 and all(c["t"] % 15 == 0 for c in h3["cols"]) and len(h3["cols"]) == 4


def test_history_since_bucket_start_minus_one_returns_that_bucket_whole():
    m = _ticked(60)
    full = run(m.history("AAPL", step=15))
    last = full["cols"][-1]
    part = run(m.history("AAPL", since=last["t"] - 1, step=15))
    assert len(part["cols"]) == 1 and part["cols"][0] == last


def test_history_step_is_raised_to_fit_the_cap():
    m = _ticked(D.HISTORY_MAX_COLS + 100)
    h = run(m.history("AAPL"))
    assert h["step_s"] >= 2 and len(h["cols"]) <= D.HISTORY_MAX_COLS
    assert all(c["t"] % h["step_s"] == 0 for c in h["cols"])


def test_negative_history_of_an_unknown_symbol_is_empty_with_words():
    m, _, _ = mk()
    h = run(m.history("NEVER"))
    assert h["cols"] == [] and h["state"] == D.STATE_NOT_SUBSCRIBED


# ── C9b supervision ────────────────────────────────────────────────────────────────────────────────────────────
class _Stop(BaseException):
    pass


def test_c9b_provider_raising_once_is_restarted_after_the_first_backoff():
    """C9b."""
    async def go():
        sleeps = []

        async def fsleep(d):
            sleeps.append(d)

        m, _, _ = mk(sleep=fsleep)
        await alive(m)
        n = {"runs": 0}

        async def factory():
            n["runs"] += 1
            if n["runs"] == 1:
                raise KeyError("lost")
            m._stopping = True

        await m._supervise("provider", factory)
        return m, sleeps, n

    m, sleeps, n = run(go())
    assert n["runs"] == 2 and sleeps == [D.RECONNECT_BACKOFF_S[0]]
    st = m.status()
    assert st["tasks"]["restarts"] == 1 and "KeyError" in st["tasks"]["last_error"]
    assert st["info"]["last_conn_error"] == "provider task stopped"
    assert m.book("AAPL")["state"] == D.STATE_NOT_CONNECTED          # the conn went down in between


def test_c9b_provider_returning_early_is_restarted():
    """C9b."""
    async def go():
        async def fsleep(d):
            pass

        m, _, _ = mk(sleep=fsleep)
        n = {"runs": 0}

        async def factory():
            n["runs"] += 1
            if n["runs"] >= 3:
                m._stopping = True

        await m._supervise("provider", factory)
        return m, n

    m, n = run(go())
    assert n["runs"] == 3 and m.status()["tasks"]["restarts"] == 2
    assert "returned" in m.status()["tasks"]["last_error"]


def test_c9b_backoff_index_is_capped_at_the_last_value():
    async def go():
        sleeps = []

        async def fsleep(d):
            sleeps.append(d)

        m, _, _ = mk(sleep=fsleep)
        n = {"runs": 0}

        async def factory():
            n["runs"] += 1
            if n["runs"] > len(D.RECONNECT_BACKOFF_S) + 2:
                m._stopping = True
                return
            raise RuntimeError("x")

        await m._supervise("ticker", factory)
        return sleeps

    sleeps = run(go())
    assert sleeps[: len(D.RECONNECT_BACKOFF_S)] == list(D.RECONNECT_BACKOFF_S)
    assert sleeps[-1] == D.RECONNECT_BACKOFF_S[-1]


def test_c9b_tick_error_is_counted_and_the_loop_ticks_again():
    """C9b."""
    async def go():
        m, _, _ = mk()
        calls = {"n": 0, "sleeps": 0}

        def bad_tick(now=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ValueError("bad tick")

        async def fsleep(d):
            calls["sleeps"] += 1
            m._mono.t += d
            if calls["sleeps"] > 3:
                raise _Stop()

        m.tick_second = bad_tick
        m._sleep = fsleep
        with pytest.raises(_Stop):
            await m._tick_loop()
        return m, calls

    m, calls = run(go())
    assert calls["n"] == 3 and m.status()["tasks"]["tick_errors"] == 1


def test_c9b_negative_after_stop_nothing_restarts_and_dead_task_reads_error():
    """C9b."""
    class Crash(RecProvider):
        def __init__(self):
            super().__init__()
            self.runs = 0

        async def run(self, sink):
            self.runs += 1
            raise KeyError("x")

    async def go():
        prov = Crash()

        async def fsleep(d):
            await asyncio.sleep(0)

        m, _, _ = mk(provider=prov, sleep=fsleep)
        await alive(m)
        await m.start()
        for _ in range(20):
            await asyncio.sleep(0)
        assert prov.runs >= 2
        await m.stop()
        runs, restarts = prov.runs, m.status()["tasks"]["restarts"]
        for _ in range(20):
            await asyncio.sleep(0)
        return m, prov, runs, restarts

    m, prov, runs, restarts = run(go())
    assert prov.runs == runs and m.status()["tasks"]["restarts"] == restarts


def test_c9b_force_finished_provider_task_reads_dead_and_error():
    """C9b: state rule 1."""
    async def go():
        async def fsleep(d):
            await asyncio.sleep(3600)

        m, _, _ = mk(sleep=fsleep)
        await alive(m)
        await m.start()
        await asyncio.sleep(0)
        assert m.status()["tasks"]["provider"] == "alive"
        assert m.book("AAPL")["state"] == D.STATE_OK
        t = m._sup["provider"]
        t.cancel()
        await asyncio.gather(t, return_exceptions=True)
        st = m.status()
        b = m.book("AAPL")
        m._stopping = True
        m._sup["ticker"].cancel()
        await asyncio.gather(m._sup["ticker"], return_exceptions=True)
        return st, b

    st, b = run(go())
    assert st["tasks"]["provider"] == "dead" and st["state"] == D.STATE_ERROR and st["text"] == D.TASK_DEAD
    assert b["state"] == D.STATE_ERROR and b["text"] == D.TASK_DEAD and b["bids"] == []


# ── scheduled actions ──────────────────────────────────────────────────────────────────────────────────────────
def test_scheduled_316_returns_at_once_then_drain_runs_it():
    async def go():
        m, p, _ = mk()
        await m.subscribe("AAPL")
        m.on_ops("AAPL", opening())
        n = len(p.calls)
        m.on_error("AAPL", 316, "x")
        assert len(p.calls) == n                                    # the callback did not await
        await m.drain()
        return p.calls[n:]

    assert run(go()) == [("unsub", "AAPL"), ("sub", "AAPL")]


def test_negative_an_action_that_raises_is_counted_and_kills_nothing():
    async def go():
        m, p, _ = mk(provider=RecProvider(fail_unsub=True))
        await m.subscribe("AAPL")
        m.on_error("AAPL", 316, "x")
        await m.drain()
        await m.subscribe("MSFT")
        return m

    m = run(go())
    st = m.status()
    assert st["tasks"]["action_errors"] == 1 and "boom" in st["tasks"]["last_error"]
    assert "MSFT" in m._active


@pytest.mark.parametrize("code", [200, 309])
def test_drop_calls_unsubscribe_for_that_name(code):
    async def go():
        m, p, _ = mk()
        await m.subscribe("AAPL")
        await m.subscribe("MSFT")
        m.on_error("AAPL", code, "x")
        await m.drain()
        return p.calls

    calls = run(go())
    assert ("unsub", "AAPL") in calls and ("unsub", "MSFT") not in calls


# ── C9c load ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_c9c_ops_per_s_counts_and_returns_to_zero():
    """C9c."""
    m, _, clock = mk()
    sub(m, "AAPL")
    m.on_ops("AAPL", opening())                       # 6 applied
    m.on_ops("AAPL", [op(9, D.OP_DELETE, D.SIDE_BID)])  # N: rejected, not counted
    m.tick_second(clock.t)
    assert m.status()["load"]["ops_per_s"] == 6
    m.tick_second(clock.t + 1)
    assert m.status()["load"]["ops_per_s"] == 0


def _loop_with(extra_late):
    async def go():
        m, _, _ = mk()
        sleeps = []
        lates = list(extra_late)
        snaps = []

        async def fsleep(d):
            sleeps.append(d)
            if not lates:
                raise _Stop()
            m._mono.t += d + lates.pop(0)

        ticks = {"n": 0}

        def tick(now=None):
            ticks["n"] += 1
            snaps.append(dict(m._load))

        m.tick_second = tick
        m._sleep = fsleep
        with pytest.raises(_Stop):
            await m._tick_loop()
        return sleeps, ticks["n"], snaps

    return run(go())


def test_c9c_late_wake_reports_lag_and_keeps_the_max_for_the_window():
    """C9c."""
    sleeps, n, snaps = _loop_with([0.4] + [0.0] * D.LAG_WINDOW_S)
    assert abs(snaps[0]["loop_lag_ms"] - 400) <= 1 and abs(snaps[0]["loop_lag_ms_max"] - 400) <= 1
    assert abs(sleeps[1] - 0.6) < 1e-9
    assert snaps[1]["loop_lag_ms"] == 0 and abs(snaps[1]["loop_lag_ms_max"] - 400) <= 1
    assert abs(snaps[D.LAG_WINDOW_S - 1]["loop_lag_ms_max"] - 400) <= 1
    assert snaps[D.LAG_WINDOW_S]["loop_lag_ms_max"] == 0


def test_c9c_negative_a_loop_seven_seconds_behind_skips_ahead_without_a_burst():
    """C9c."""
    sleeps, n, snaps = _loop_with([7.0, 0.0, 0.0])
    assert n == 3
    assert abs(sleeps[1] - 1.0) < 1e-9 and abs(sleeps[2] - 1.0) < 1e-9


# ── C8 / C9d status ────────────────────────────────────────────────────────────────────────────────────────────
STATUS_KEYS = ["provider", "fake", "banner", "conn", "state", "text", "client_sends_orders", "gateway_read_only",
               "max_symbols", "num_rows", "row_rule", "symbols", "evicted", "sanity", "tasks", "load", "core_rev",
               "info", "problem", "honesty", "uptime_s"]


def test_c8_c9d_status_keys_and_values():
    """C8 / C9d."""
    m, _, _ = mk()
    live(m)
    c = _client(m)
    st = strict(c.get("/status").text)
    assert list(st.keys()) == STATUS_KEYS
    assert st["client_sends_orders"] is False
    assert st["gateway_read_only"] == D.GATEWAY_READ_ONLY
    assert st["core_rev"] == D.CORE_REV
    assert list(st["sanity"].keys()) == ["row_rule", "shift_violations", "overwrite_violations", "diverged_s",
                                         "max_rows", "overflow", "anomalies", "last_at_et"]
    assert st["sanity"]["row_rule"] == D.ROW_RULE_SHIFT
    # 2026-12-07 (🧱 WP-A): the supervised rank sampler joins the tasks; every active name carries its role.
    assert list(st["tasks"].keys()) == ["provider", "ticker", "sampler", "restarts", "tick_errors", "action_errors",
                                        "last_error"]
    assert list(st["load"].keys()) == ["ops_per_s", "loop_lag_ms", "loop_lag_ms_max"]
    assert list(st["symbols"][0].keys()) == ["symbol", "state", "rev", "seq", "col_seq", "since_et", "last_read_et",
                                             "role"]
    assert st["symbols"][0]["role"] == "book"
    assert st["info"]["host"] == "test"
    assert "read_only" not in st                                      # N
    assert st["state"] == D.STATE_OK and st["conn"] == "up"


def test_status_symbols_in_lru_order_and_evicted_listed():
    m, _, _ = mk(max_symbols=2)
    sub(m, "A", "B")
    m.book("A")
    sub(m, "C")
    st = m.status()
    assert [s["symbol"] for s in st["symbols"]] == ["A", "C"]
    assert st["evicted"] == ["B"]


# ── HTTP ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_http_health():
    m, _, _ = mk()
    r = _client(m).get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_http_subscribe_answer_shape():
    m, _, _ = mk()
    r = _client(m).post("/subscribe", json={"symbol": "aapl", "ref_price": 12.5})
    assert r.status_code == 200
    body = strict(r.text)
    assert list(body.keys()) == ["ok", "symbol", "evicted", "notice", "book"]
    assert body["symbol"] == "AAPL" and body["book"]["symbol"] == "AAPL"
    assert r.headers["cache-control"] == D.JSON_HEADERS["Cache-Control"]


@pytest.mark.parametrize("body", [{"symbol": "../x"}, {"symbol": ""}, {}, {"symbol": 5}, None])
def test_http_negative_bad_symbol_is_400(body):
    m, _, _ = mk()
    c = _client(m)
    r = c.post("/subscribe", json=body) if body is not None else c.post("/subscribe", content=b"not json")
    assert r.status_code == 400
    assert r.json() == {"ok": False, "state": "error", "text": "bad symbol"}
    assert not m._active


def test_http_negative_junk_ref_price_is_ignored():
    m, p, _ = mk()
    r = _client(m).post("/subscribe", json={"symbol": "AAPL", "ref_price": "abc"})
    assert r.status_code == 200 and m._active["AAPL"].ref_price is None


def test_http_history_and_strict_bodies():
    m = _ticked(30)
    c = _client(m)
    for path in ("/history/AAPL", "/history/AAPL?step=15", "/history/AAPL?since=junk&step=junk", "/book/AAPL",
                 "/status", "/book/NEVER", "/history/NEVER"):
        r = c.get(path)
        assert r.status_code == 200, path
        strict(r.text)
    h = c.get("/history/AAPL", params={"step": "15"}).json()
    assert h["step_s"] == 15


def test_http_negative_nan_in_a_level_comes_out_as_null():
    m, _, _ = mk()
    e = live(m)
    real = e.book.levels

    def poisoned(side):
        out = real(side)
        if out:
            out[0] = dict(out[0], size=float("nan"))
        return out

    e.book.levels = poisoned
    r = _client(m).get("/book/AAPL")
    body = strict(r.text)
    assert body["bids"][0]["size"] is None
    assert "NaN" not in r.text


def test_http_negative_bad_path_symbol_is_400():
    m, _, _ = mk()
    c = _client(m)
    assert c.get("/book/a b").status_code == 400
    assert c.get("/history/1ABC").status_code == 400


def test_negative_source_has_no_event_stream():
    assert "text/event-stream" not in SRC


def test_negative_tick_second_never_calls_subscribe():
    """C5 / G10: no automatic re-subscribe is reachable from the row check."""
    import ast
    tree = ast.parse(SRC)
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "tick_second")
    names = {n.attr for n in ast.walk(fn) if isinstance(n, ast.Attribute)}
    assert "subscribe" not in names and "unsubscribe" not in names and "_schedule_resync" not in names


def test_junk_provider_env_falls_back_to_fake_with_words():
    c = TestClient(S.build_app(environ={"DEPTH_PROVIDER": "ibkrr"}))
    st = c.get("/status").json()
    assert st["provider"] == D.PROVIDER_FAKE and st["fake"] is True and st["banner"] == D.FAKE_BANNER
    assert "ibkrr" in st["problem"]


def test_junk_row_rule_env_falls_back_to_shift_with_words():
    c = TestClient(S.build_app(environ={"DEPTH_ROW_RULE": "shfit"}))
    st = c.get("/status").json()
    assert st["row_rule"] == D.ROW_RULE_SHIFT and st["sanity"]["row_rule"] == D.ROW_RULE_SHIFT
    assert "shfit" in st["problem"]


def test_negative_clean_env_has_no_problem():
    c = TestClient(S.build_app(environ={}))
    st = c.get("/status").json()
    assert st["problem"] is None and st["provider"] == D.PROVIDER_FAKE


def test_main_runs_uvicorn_on_the_service_port_with_plain_asyncio(monkeypatch):
    seen = {}
    monkeypatch.setattr(S.uvicorn, "run", lambda app, **kw: seen.update(kw))
    S.main()
    assert seen == {"host": "0.0.0.0", "port": D.SERVICE_PORT, "loop": "asyncio", "log_level": "info"}
