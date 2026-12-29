"""SPY / QQQ in the header, the stream half (header spec rev 2 §3.2 and §4 BE, 2026-12-28).

What must hold: two more keys on the `quote.update` frames of SPY and QQQ and on NO other symbol's; `trade_ts` is the
trade's own time, never the merge time; conditions are never merged or stored; a fault gives today's nine keys, never an
exception on the read loop.

THE LOCAL PROOF: synthetic provider JSON -> the real `live_feed._handle` -> the real `QuoteCache` (compiled out of
main.py, as test_quote_cache_persist does) -> the real bus -> the real SSE encoder, with an injected clock. The result is
the fixture the browser half replays (frontend HeaderIndexQuotes.replay_2026_12_28.test.tsx). Every price and date is invented.

    .venv/bin/python tests/test_index_header_stream_2026_12_28.py        rewrites the fixture
"""
from __future__ import annotations

import ast
import asyncio
import json
import socket
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BACKEND), str(BACKEND / "tests")]

import live_feed                                                    # noqa: E402
import test_quote_cache_persist_2026_11_09 as QC                    # noqa: E402  (its `_ns` compiles the real QuoteCache)
from events import bus, sse                                         # noqa: E402
from sepa import prices as P                                        # noqa: E402
from sepa.short_term import bars as BARS                            # noqa: E402
from supply_demand import index_header as IH                        # noqa: E402
from test_index_header_2026_12_28 import Coll, close_at, doc, invented_year, loop_ema  # noqa: E402

ET = ZoneInfo("America/New_York")
FIXTURE = BACKEND.parent / "frontend/src/components/__fixtures__/header_index_replay_synthetic_2026_12_28.json"
NINE = ["symbol", "price", "change", "open", "high", "low", "prev_close", "source", "ts"]
MON21, TUE22 = date(2037, 12, 21), date(2037, 12, 22)
NOTE = "synthetic"


class Refused(BaseException):
    """BaseException on purpose: no `except Exception` in the code under test can hide it."""


def _refuse(*a, **k):
    raise Refused("no network and no fetching reader here")


@pytest.fixture(autouse=True)
def _sealed():
    with sealed():
        yield


@contextmanager
def sealed():
    with mock.patch.object(socket.socket, "connect", _refuse), mock.patch.object(socket, "create_connection", _refuse), \
            mock.patch.object(P, "load_prices", _refuse), mock.patch.object(P, "closed_daily_frame", _refuse), \
            mock.patch.object(P, "bulk_snapshot", _refuse), invented_year():
        yield


# ── the harness ──────────────────────────────────────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self, at: datetime):
        self.t = at.timestamp()

    def __call__(self) -> float:
        return self.t


class Rig:
    """The real chain with an injected clock and a private bus."""

    def __init__(self, at: datetime, stored=()):
        self.clock, self.coll = Clock(at), QC._Coll()
        for d in stored:
            self.coll.docs[d["symbol"]] = dict(d)

    async def __aenter__(self):
        self.patches = [mock.patch.object(time, "time", self.clock), mock.patch.object(bus, "_loop", None),
                        mock.patch.object(bus, "_subscribers", set()), mock.patch.object(bus, "_last_publish_ts", {})]
        for p in self.patches:
            p.start()
        self.cache = QC._ns(self.coll)["QuoteCache"]()
        await self.cache.hydrate_from_mongo()
        self.q = bus.subscribe()
        return self

    async def __aexit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()

    def frames(self) -> list:
        """Every SSE frame the bus sent since the last call, as the text on the wire."""
        out = []
        while not self.q.empty():
            out.append(sse._frame("quote.update", self.q.get_nowait()).decode())
        return out

    async def print_(self, sym, price, conds=..., *, ago_ms=100, t_ms=...):
        """One raw provider trade, `ago_ms` before the clock."""
        e = {"ev": "T", "sym": sym, "p": price, "s": 10, "t": int(self.clock.t * 1000) - ago_ms if t_ms is ... else t_ms}
        if e["t"] is None:
            del e["t"]
        if conds is not ...:
            e["c"] = conds
        await live_feed._handle(json.dumps([e]), self.cache, {"SPY", "QQQ", "NVDA"})

    async def poll(self, snapshot: dict):
        """One round of the real 15 s day-frame poller over an invented snapshot."""
        task = asyncio.create_task(live_feed.massive_snapshot_poller(self.cache, set(snapshot), lambda syms: snapshot))
        for _ in range(2000):
            if all(self.cache._data.get(s, {}).get("ts") == self.clock.t for s in snapshot):
                break
            await asyncio.sleep(0.001)
        await asyncio.sleep(0)
        task.cancel()


def payload(frame: str) -> dict:
    return json.loads(frame.split("data: ", 1)[1])["payload"]


def at(hh, mm=0, ss=0, day=TUE22):
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=ET)


def run(coro):
    return asyncio.run(coro)


# ── 1. other symbols: not one byte ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("conds", [..., [37], [12], None])
def test_another_symbols_frame_is_byte_identical(conds):
    async def go():
        async with Rig(at(10)) as r:
            await r.print_("NVDA", 101.0, conds)
            r.clock.t += 1
            await r.poll({"NVDA": {"open": 100.0, "high": 102.0, "low": 99.0, "prev_day_close": 98.5}})
            r.clock.t += 1
            await r.print_("NVDA", 101.5, conds)
            return r.frames(), r.cache, r.clock.t

    frames, cache, now = run(go())
    want = {"symbol": "NVDA", "price": 101.5, "change": 0.5, "open": 100.0, "high": 102.0, "low": 99.0, "prev_close": 98.5,
            "source": "massive_ws", "ts": now}
    body = json.dumps({"type": "quote.update", "ts": now, "payload": want}, separators=(",", ":"))
    assert len(frames) == 3 and frames[-1].encode() == f"event: quote.update\ndata: {body}\n\n".encode()
    assert all(list(payload(f)) == NINE for f in frames)
    assert cache._book._prints == {} and cache._book._prior == {} and "conds" not in cache._data["NVDA"]


def test_an_index_frame_has_the_nine_keys_in_order_then_the_two():
    async def go():
        async with Rig(at(10)) as r:
            for s in ("SPY", "QQQ"):
                await r.print_(s, 550.0, [37])
            return r.frames()

    for f in run(go()):
        assert list(payload(f)) == NINE + ["trade_ts", "print"]
        assert payload(f)["print"] == {"class": "regular", "prev_close": None}


def test_the_feed_hands_on_conditions_for_index_symbols_only():
    calls = []

    class Cache:
        async def update(self, sym, p):
            calls.append((sym, dict(p)))

    raw = [{"ev": "T", "sym": s, "p": 5.0, "s": 1, "t": 9, "c": [12]} for s in ("SPY", "NVDA")]
    raw.append({"ev": "T", "sym": "QQQ", "p": 5.0, "s": 1, "t": 9})
    run(live_feed._handle(json.dumps(raw), Cache(), {"SPY", "QQQ", "NVDA"}))
    base = {"price": 5.0, "volume": 1, "source": "massive_ws", "trade_ts": 9}
    assert calls == [("SPY", {**base, "conds": [12]}), ("NVDA", base), ("QQQ", base)]


# ── 2. the book ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_poller_frame_repeats_the_trades_own_time_under_a_new_ts():
    async def go():
        async with Rig(at(10)) as r:
            await r.print_("SPY", 550.0, [37])
            r.clock.t += 60
            await r.poll({"SPY": {"open": 541.0, "prev_day_close": 542.45}})
            return [payload(f) for f in r.frames()]

    a, b = run(go())
    assert b["price"] == a["price"] and b["trade_ts"] == a["trade_ts"] == int(at(10).timestamp() * 1000) - 100
    assert b["ts"] == a["ts"] + 60
    assert (a["print"]["prev_close"], b["print"]["prev_close"]) == (None, 542.45)


def test_NEGATIVE_a_price_without_a_trade_time_clears_the_print():
    async def go():
        out = []
        async with Rig(at(10)) as r:
            for t_ms in (None, 0, -5, "x", True):
                await r.print_("SPY", 550.0, [37])
                r.clock.t += 1
                await r.print_("SPY", 551.0, [37], t_ms=t_ms)
                r.clock.t += 1
                out.append([payload(f) for f in r.frames()])
        return out

    for good, bad in run(go()):
        assert good["print"] and (bad["price"], bad["trade_ts"], bad["print"]) == (551.0, None, None)


def test_NEGATIVE_a_finnhub_price_is_never_dated_and_its_prior_close_does_not_count():
    async def go():
        async with Rig(at(10)) as r:
            await r.cache.update("SPY", {"price": 550.0, "prev_close": 542.45, "source": "finnhub_rest"})
            r.clock.t += 1
            await r.cache.update("SPY", {"price": 550.0, "source": "finnhub_ws", "trade_ts": int(r.clock.t * 1000)})
            r.clock.t += 1
            await r.print_("SPY", 550.5, [37])
            return [payload(f) for f in r.frames()]

    a, b, c = run(go())
    assert (a["trade_ts"], a["print"], b["trade_ts"], b["print"]) == (None,) * 4
    assert c["prev_close"] == 542.45 and c["print"] == {"class": "regular", "prev_close": None}


def test_NEGATIVE_a_reseeded_quote_from_another_month_is_undated():
    old = {"symbol": "SPY", "price": 511.0, "prev_close": 510.0, "source": "massive_ws", "trade_ts": 2_137_000_000_000, "ts": 1.0}

    async def go():
        async with Rig(at(10), [old]) as r:
            await r.poll({"SPY": {"open": 541.0}})
            return [payload(f) for f in r.frames()]

    (f,) = run(go())
    assert (f["price"], f["prev_close"], f["trade_ts"], f["print"]) == (511.0, 510.0, None, None)


def test_the_prior_close_counts_only_from_a_day_frame_of_the_prints_own_et_day():
    book = IH.PrintBook()

    def note(price_at=None, day_at=None, prior=542.45):
        if day_at:
            book.note("SPY", {"open": 1.0, "prev_close": prior}, None, day_at.timestamp())
        if price_at:
            book.note("SPY", {"price": 550.0, "source": "massive_ws", "trade_ts": int(price_at.timestamp() * 1000)}, [37], 0)
        return (book.keys("SPY")["print"] or {}).get("prev_close")

    assert note(price_at=at(10)) is None
    assert note(day_at=at(19, day=MON21), prior=539.9) is None                  # NEG: yesterday's frame
    assert note(day_at=at(10)) == 542.45
    assert note(price_at=at(0, 1, day=date(2037, 12, 23))) is None              # NEG: the next ET day
    assert note(price_at=at(23, 59)) == 542.45
    for bad in (0, -1.0, None, float("nan"), True, "5"):
        book.note("SPY", {"prev_close": bad}, None, at(10).timestamp())
        assert note() == 542.45


def test_NEGATIVE_the_book_holds_nothing_for_another_symbol():
    book = IH.PrintBook()
    book.note("NVDA", {"price": 1.0, "source": "massive_ws", "trade_ts": 9}, [37], 0)
    book.note("NVDA", {"prev_close": 1.0}, None, 0)
    assert book.keys("NVDA") == {} and book._prints == book._prior == {}


# ── 3. nothing stored, nothing raised ────────────────────────────────────────────────────────────────────────────
def test_the_stored_quote_has_no_conditions_and_no_new_key():
    async def go():
        async with Rig(at(10)) as r:
            for s in ("SPY", "NVDA"):
                await r.print_(s, 550.0, [12, 37])
                r.clock.t += 1
                await r.print_(s, 551.0, [12, 37])
            assert await r.cache.flush_persist() == 2
            return r.coll.docs, await r.cache.snapshot()

    docs, snap = run(go())
    assert set(docs["SPY"]) == set(docs["NVDA"]) and not {"conds", "print"} & set(docs["SPY"])
    assert set(snap["SPY"]) == set(snap["NVDA"])


class _Raises:
    def __init__(self, where):
        self.where = where

    def note(self, *a):
        if self.where == "note":
            raise RuntimeError("book")

    def keys(self, *a):
        raise RuntimeError("book")


@pytest.mark.parametrize("fault", ["import", "note", "keys", "class"])
def test_NEGATIVE_a_fault_gives_the_nine_keys_and_never_raises(fault, monkeypatch):
    async def go():
        async with Rig(at(10)) as r:
            if fault == "import":
                monkeypatch.setitem(sys.modules, "supply_demand.index_header", None)
            elif fault == "class":
                monkeypatch.setattr(IH, "print_class", lambda c: 1 / 0)
            else:
                r.cache._book = _Raises(fault)
            await r.print_("SPY", 550.0, [37])
            r.clock.t += 1
            await r.print_("SPY", 551.0, [37])
            return [payload(f) for f in r.frames()], dict(r.cache._data["SPY"])

    frames, held = run(go())
    assert [list(f) for f in frames] == [NINE, NINE] and [f["price"] for f in frames] == [550.0, 551.0]
    assert "conds" not in held and held["price"] == 551.0


def test_NEGATIVE_a_fault_never_leaves_an_old_time_beside_a_new_price(monkeypatch):
    async def go():
        async with Rig(at(10)) as r:
            await r.print_("SPY", 550.0, [37])
            r.clock.t += 1
            with mock.patch.object(IH, "print_class", side_effect=RuntimeError):
                await r.print_("SPY", 551.0, [37])
            r.clock.t += 1
            await r.poll({"SPY": {"open": 541.0}})
            return [payload(f) for f in r.frames()]

    assert (run(go())[-1]["trade_ts"]) is None


# ── 4. what subscribing costs (critique C2) ──────────────────────────────────────────────────────────────────────
def test_registering_the_two_symbols_twice_makes_two_one_shot_calls_in_total():
    fn = next(n for n in QC.TREE.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "subscribe_symbols")
    calls = []

    async def once(sym):
        calls.append(sym)

    async def go():
        ns = {"tracked_symbols": {"NVDA"}, "_ws_subscribe_queue": asyncio.Queue(), "FINNHUB_ONESHOT_MAX": 8, "asyncio": asyncio,
              "_rest_fetch_once": once}
        exec("from __future__ import annotations\n" + ast.get_source_segment(QC.MAIN_SRC, fn), ns)
        for _ in range(2):
            await ns["subscribe_symbols"](["SPY", "QQQ"])
            await asyncio.sleep(0)
        return ns["_ws_subscribe_queue"].qsize()

    assert run(go()) == 2 and calls == ["SPY", "QQQ"]


# ── 5. the local proof ───────────────────────────────────────────────────────────────────────────────────────────
def _qqq_at(i):
    """Invented, unrelated to any market."""
    return round(410 + 0.2 * i + ((3 * i) % 7) * 0.5, 2)


def _seed(now: datetime, n: int, end: date, stored_at: datetime) -> dict:
    coll = Coll(doc("SPY", [close_at(i) for i in range(n)], end, stored_at), doc("QQQ", [_qqq_at(i) for i in range(n)], end, stored_at))
    return IH.seed(now, reader=lambda syms: BARS.load(syms, coll=coll))


async def _replay() -> dict:
    """The steps of spec §4 BE, in order. Step 2's day frame has no prior close yet, so step 3 is a regular print before
    any prior close of today; the stored quote's old one is still on the frame's ninth key and must not count."""
    old = {"symbol": "SPY", "price": 511.0, "change": 0.1, "open": 509.0, "high": 512.0, "low": 508.0, "prev_close": 510.0,
           "source": "massive_ws", "trade_ts": int(at(15, day=date(2037, 10, 14)).timestamp() * 1000), "ts": 1.0}
    steps = []
    async with Rig(at(10), [old]) as r:
        def step(**kw):
            steps.append({"now_ms": int(r.clock.t * 1000), **kw})

        def frame():
            (text,) = r.frames()                                   # exactly one per step
            step(frame=text)
            r.clock.t += 1

        step(seed=_seed(at(10), 120, MON21, at(4, 1)))             # 1  completed through 12-21
        r.clock.t += 1
        await r.poll({"SPY": {"open": 541.0, "high": 551.0, "low": 539.0}})
        frame()                                                    # 2  a day frame over the re-seeded old price
        await r.print_("SPY", 550.0, [37])
        frame()                                                    # 3  a regular print, no prior close of today yet
        await r.poll({"SPY": {"open": 541.0, "high": 551.0, "low": 539.0, "prev_day_close": close_at(119)}})
        frame()                                                    # 4  the day frame brings it: 550 is eligible
        await r.print_("SPY", 540.0, [14, 41])
        frame()                                                    # 5  a regular print
        await r.print_("SPY", 530.0, [37], ago_ms=30_000)
        frame()                                                    # 6  an older print, arriving late
        await r.print_("SPY", 531.0, [12, 37])
        frame()                                                    # 7  Form T
        await r.print_("SPY", 532.0)
        frame()                                                    # 8  no conditions
        await r.print_("SPY", 533.0, [2])
        frame()                                                    # 9  average price
        for p in (550.0, 551.0, 552.0):
            await r.print_("SPY", p, [37])
            r.clock.t += 0.125
        frame()                                                    # 10 three prints in one half second: the first is sent
        await r.print_("NVDA", 101.0, [37])
        frame()                                                    # 11 another symbol: nine keys
        r.clock.t = at(16, 0, 1).timestamp()
        await r.print_("SPY", 545.0, [12])
        frame()                                                    # 12 the first print after the close
        r.clock.t = at(17, 41).timestamp()
        step(seed=_seed(at(17, 41), 121, TUE22, at(17, 40)))       # 13 the store has the 12-22 bar
    return {"note": NOTE, "steps": steps}


def test_the_replay_equals_the_committed_fixture():
    assert run(_replay()) == json.loads(FIXTURE.read_text())


def test_the_replay_says_what_the_page_must_be_able_to_tell():
    steps = run(_replay())["steps"]
    assert ["seed" if "seed" in s else "frame" for s in steps] == ["seed"] + ["frame"] * 11 + ["seed"]
    assert all(set(s) in ({"now_ms", "seed"}, {"now_ms", "frame"}) for s in steps)
    assert [s["now_ms"] for s in steps] == sorted(s["now_ms"] for s in steps)
    p = {i: payload(s["frame"]) for i, s in enumerate(steps, 1) if "frame" in s}
    prior = close_at(119)
    assert (p[2]["price"], p[2]["prev_close"], p[2]["trade_ts"], p[2]["print"]) == (511.0, 510.0, None, None)
    assert p[3]["prev_close"] == 510.0 and p[3]["print"] == {"class": "regular", "prev_close": None}
    assert (p[4]["price"], p[4]["trade_ts"], p[4]["print"]) == (550.0, p[3]["trade_ts"], {"class": "regular", "prev_close": prior})
    assert p[5]["price"] == 540.0 and p[5]["trade_ts"] > p[4]["trade_ts"] > p[6]["trade_ts"]
    assert [p[i]["print"]["class"] for i in range(5, 11)] == ["regular", "regular", "extended", "unknown", "other", "regular"]
    assert p[10]["price"] == 550.0
    assert p[11]["symbol"] == "NVDA" and list(p[11]) == NINE
    assert p[12]["print"]["class"] == "extended" and p[12]["trade_ts"] >= steps[0]["seed"]["sessions"][1]["close_ms"]
    for s, n, day in ((steps[0], 120, "2037-12-21"), (steps[-1], 121, "2037-12-22")):
        row = s["seed"]["rows"]["SPY"]
        assert row["as_of"] == day and s["seed"]["server_ms"] == s["now_ms"]
        for c in row["curves"]:
            assert c["last"] == pytest.approx(loop_ema([close_at(i) for i in range(n)], int(c["tone"][3:])), abs=1e-6)


def test_every_symbol_and_price_in_the_fixture_is_invented():
    raw = json.loads(FIXTURE.read_text())
    assert raw["note"] == "synthetic" and set(raw) == {"note", "steps"}
    made = {"SPY": [close_at(i) for i in range(121)], "QQQ": [_qqq_at(i) for i in range(121)]}
    for s in raw["steps"]:
        for sym, row in (s.get("seed") or {"rows": {}})["rows"].items():
            assert row["closes"] == made[sym][row["bars"] - 6:row["bars"]]


if __name__ == "__main__":
    with sealed():
        FIXTURE.write_text(json.dumps(run(_replay()), indent=1) + "\n")
    print(f"wrote {FIXTURE}")
