"""chart_maps/luk/short_ledger.py + the short side of chart_maps/luk/ledger.py — 🥇 Luk's 🏁 for shorts (BUILD SPEC
luk-shorts §3.6, package E, 2026-12-22).

Ajay 2026-12-22 (his answers, verbatim): "Build the short section, display only? [yes]" · "Short stop: high of the day,
with a 5% cap like the longs? [yes]" · "When does a short count as closed on 🏁? First daily close above the 9 EMA,
which mirrors the longs, or at the 21 EMA? [close above the 9]".

The short is graded by the LONG engine through a price reflection (p′ = trigger + stop − p). Every store here is a
duck-typed stub over the in-memory FakeColl set (`alert_rows`, `short_alert_rows`, `ledger_docs`, `coll`) — the real
`short_alert_rows` is package D's. Every bar is SYNTHETIC; never the network. NEGATIVES are marked.
"""
from __future__ import annotations

import ast
import copy
import inspect
import random
import re
from datetime import timedelta
from decimal import Decimal

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import store as GS
from chart_maps.luk import aplus_rows as AR
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from chart_maps.luk import short_ledger as SL
from chart_maps.luk import tape as TP
from chart_maps.luk.variant import LUK
from tests.test_gajjala_store import FakeColl
from tests.test_luk_ended_fold_2026_11_12 import HEAD_LEDGER_DEFS, LEDGER_PATH
from tests.test_luk_ledger import (B_WORD, D, D2, D3, D4, EDGE, PRE, Fetch, Loader, alert_doc, bar, cache,  # noqa: F401
                                   daily_frame, et, flat, make_store, merge)

PB, PA = LC.LUK_SHORT_SETUPS
FORBIDDEN = ("at or above the trigger", "close below", "closed below", "above its fill", "buy")


# ── fixtures ──────────────────────────────────────────────────────────────────────────────────────────────────────
def short_doc(sym="SHT", setup=PB, d=D, at=None, trig=10.0, stop=10.4, px=10.0, state="shadow", _id=None) -> dict:
    """A luk_short_alerts shadow claim (the shape of package D's short gate)."""
    at = at or et(d, 10, 0, 15)
    return {"_id": _id or GA.shadow_key(d, sym, setup, LUK), "date": d.isoformat(), "symbol": sym, "setup": setup,
            "side": "short", "state": state, "at": at.isoformat(), "claimed_at": at.isoformat(), "trigger": trig,
            "stop": stop, "price": px, "frame": "5m", "entry_bar_t": None, "note": GA.SHADOW_NOTE}


class StubStore:
    """The four reads the 🏁 needs: the long claims + luk_ledger through a real LukStore over FakeColl, the short
    claims through `short_alert_rows` ({"date": {"$in": days}, "state": "shadow"}; None on a fault)."""

    def __init__(self, alerts=(), short=(), ledger=(), fail_short=False, fail_alerts=False):
        self.base = make_store(alerts, ledger, fail_alerts=fail_alerts)
        self.short = FakeColl(list(short), fail=fail_short)
        self.short_reads = 0

    def alert_rows(self, sessions):
        return self.base.alert_rows(sessions)

    def ledger_docs(self, sessions):
        return self.base.ledger_docs(sessions)

    def coll(self, name):
        return self.base.coll(name)

    def short_alert_rows(self, sessions):
        self.short_reads += 1
        days = [GS._iso(s) for s in sessions or []]
        try:
            return list(self.short.find({"date": {"$in": days}, "state": "shadow"}))
        except Exception:                                       # noqa: BLE001
            return None


def srow(doc=None) -> dict:
    r = LL.row_of(doc or short_doc(), LL.SIDE_SHORT)
    assert r is not None
    return r


def day(d, bars, close=None, ema9=None) -> dict:
    return {"date": d.isoformat(), "bars": bars, "close": close, "ema9_close": ema9}


def ldoc(row, f, w) -> dict:
    return {"_id": row["id"], "date": row["date"], "symbol": row["symbol"], "setup": row["setup"], "kind": "aplus",
            "alert": {}, "fill": f, "walk": w, "version": LC.LUK_GRADE_VERSION}


def walk_of(**kw) -> dict:
    w = LL._blank_walk()
    w.update(kw)
    return w


SFILL = {"entry": "filled", "fill_px": 10.0, "fill_t": et(D, 10, 5).isoformat(), "fill_date": D.isoformat()}


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


# ── rows ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_short_shadow_claim_is_a_row_with_the_short_plan():
    r = srow()
    assert r["id"] == f"2026-11-02|SHT|{PB}|aplus" and r["side"] == "short" and r["line"] == "shadow"
    assert r["plan"] == "ok" and r["r_usd"] == pytest.approx(0.4) and r["r_pct"] == pytest.approx(4.0)
    assert r["url"] == f"/chart-maps?tab=luk&sub={LC.LUK_SHORT_SUB}&focus=SHT"
    assert LL.row_of(alert_doc())["side"] == "long"


@pytest.mark.parametrize("stop,plan", [(10.0, "no_risk"), (9.9, "no_plan")])
def test_NEGATIVE_a_stop_at_or_under_the_trigger_is_no_plan_and_never_fills(stop, plan):
    r = srow(short_doc(stop=stop))
    assert r["plan"] == plan and r["r_pct"] is None
    assert SL.fill(r, [bar(D, 10, 6, 9.5, 9.6, 9.0, 9.2)]) is None
    assert SL.stop_r(10.0, stop, 9.98) is None


def test_NEGATIVE_a_pushed_short_claim_is_not_a_row():
    doc = short_doc(state="pushed", _id=GA.claim_key(D, "SHT", PB, LUK))
    assert LL.row_of(doc, LL.SIDE_SHORT) is None
    assert LL.row_of(short_doc(state="claimed"), LL.SIDE_SHORT) is None


def test_NEGATIVE_the_two_collections_never_cross():
    long_in_short = short_doc(setup="pullback_reversal", trig=10.0, stop=9.5)
    short_in_long = dict(alert_doc(sym="SHT", setup=PB, trig=10.0, stop=10.4))
    assert LL.row_of(long_in_short, LL.SIDE_SHORT) is None
    assert LL.row_of(short_in_long) is None
    st = StubStore(alerts=[short_in_long], short=[long_in_short])
    assert LL.rows_for([D], st) == [] and LL.rows_for([D], st, side="short") == []


def test_rows_for_with_no_side_is_the_long_call_and_reads_no_short_claim():
    st = StubStore(alerts=[alert_doc()], short=[short_doc()])
    assert LL.rows_for([D], st) == LL.rows_for([D], st, side="long")
    assert [r["symbol"] for r in LL.rows_for([D], st)] == ["ABC"]
    assert [r["symbol"] for r in LL.rows_for([D], st, side="short")] == ["SHT"]


def test_NEGATIVE_an_unreadable_short_collection_raises_never_empty():
    with pytest.raises(LL.LedgerReadError):
        LL.rows_for([D], StubStore(short=[short_doc()], fail_short=True), side="short")
    with pytest.raises(LL.LedgerReadError):                      # a store with no short reader at all
        LL.rows_for([D], make_store(), side="short")


# ── the fill (the reflection of the long fill) ───────────────────────────────────────────────────────────────────
def test_the_fill_is_the_first_bar_whose_low_reaches_the_trigger_exact_equality_fills():
    bars = merge(flat(D, (9, 30), (10, 5), 10.1), [bar(D, 10, 6, 10.05, 10.1, 10.0, 10.02)],
                 flat(D, (10, 7), (15, 59), 10.0))
    f = SL.fill(srow(), bars)
    assert f["entry"] == "filled" and f["fill_px"] == 10.0 and f["fill_t"] == et(D, 10, 6).isoformat()


def test_a_gap_under_the_trigger_fills_at_the_open():
    bars = merge(flat(D, (9, 30), (10, 5), 10.1), [bar(D, 10, 6, 9.9, 9.95, 9.85, 9.9)])
    assert SL.fill(srow(), bars)["fill_px"] == 9.9


def test_NEGATIVE_a_low_above_the_trigger_or_a_bar_inside_the_settle_never_fills():
    assert SL.fill(srow(), flat(D, (9, 30), (15, 59), 10.01)) is None
    early = [bar(D, 10, 0, 9.9, 9.95, 9.85, 9.9)]                # starts 15 s before the record: inside the settle
    assert SL.fill(srow(), early) is None
    assert SL.fill(srow(), flat(D, (16, 0), (17, 0), 9.0)) is None    # after hours never fills


# ── the walk (the short exits) ───────────────────────────────────────────────────────────────────────────────────
def test_a_high_at_the_stop_stops_with_r_from_the_fill():
    f = dict(SFILL, fill_px=9.98)
    w = SL.walk(srow(), f, [day(D, [bar(D, 10, 5, 9.98, 10.0, 9.9, 9.95), bar(D, 10, 12, 10.2, 10.4, 10.1, 10.3)],
                                9.9, 9.5)])
    assert (w["exit"], w["state"], w["sessions"]) == ("stop", "stopped", 1)
    assert w["exit_px"] == 10.4 and w["exit_t"] == et(D, 10, 12).isoformat()
    assert w["r"] == pytest.approx(-1.05) == SL.stop_r(10.0, 10.4, 9.98)


def test_NEGATIVE_a_high_a_cent_under_the_stop_is_no_stop():
    w = SL.walk(srow(), SFILL, [day(D, [bar(D, 10, 6, 10.0, 10.39, 9.9, 10.0)])])
    assert w["exit"] is None and w["state"] == "open"


def test_the_3r_and_5r_flags_come_from_lows_after_the_fill_minute():
    bars = [bar(D, 10, 6, 10.0, 10.05, 8.8, 8.9), bar(D, 10, 30, 8.9, 8.95, 8.0, 8.1)]   # R 0.4: 3R 8.80, 5R 8.00
    w = SL.walk(srow(), SFILL, [day(D, bars)])
    assert w["reached_3r"] and w["reached_3r_t"] == et(D, 10, 6).isoformat()
    assert w["reached_5r"] and w["best_r"] == pytest.approx(5.0)


def test_NEGATIVE_the_fill_minutes_low_never_sets_a_flag():
    w = SL.walk(srow(), SFILL, [day(D, [bar(D, 10, 5, 10.0, 10.05, 7.0, 7.5)], 7.5, 8.0)])
    assert w["reached_3r"] is False and w["reached_5r"] is False


def test_the_ema_exit_is_the_first_daily_close_above_the_9_ema():
    days = [day(D, [bar(D, 10, 6, 10, 10.1, 9.7, 9.8)], 9.8, 9.9),
            day(D2, [bar(D2, 10, 0, 9.8, 10.2, 9.75, 10.1)], 10.1, 10.0)]
    w = SL.walk(srow(), SFILL, days)
    assert (w["exit"], w["sessions"], w["exit_date"], w["exit_px"]) == ("ema9_close", 2, D2.isoformat(), 10.1)
    assert w["r"] == pytest.approx((10.0 - 10.1) / 0.4)


def test_NEGATIVE_a_close_exactly_on_the_9_ema_is_no_exit():
    w = SL.walk(srow(), SFILL, [day(D, [bar(D, 10, 6, 10, 10.1, 9.9, 10.0)], 10.0, 10.0)])
    assert w["exit"] is None and w["state"] == "open"


def test_r_now_and_last_close_are_real_prices_and_positive_when_price_fell():
    w = SL.walk(srow(), SFILL, [day(D, [bar(D, 10, 6, 10, 10.05, 9.55, 9.6)], 9.6, 9.8)])
    assert w["state"] == "open" and w["last_close"] == 9.6 and w["r_now"] == pytest.approx(1.0)
    assert w["exit_px"] is None


# ── the property test: the adapter equals a plain short walk written here ─────────────────────────────────────────
def _Dd(x) -> Decimal:
    return Decimal(repr(float(x)))


def plain_short_walk(trig, stop, fill_px, fill_t, days) -> dict:
    """The short exits written out directly (no reflection): stop on a high ≥ stop (the fill minute counts), flags on a
    low ≤ fill − mR after the fill minute, exit on a daily close ABOVE the 9 EMA; r = (fill − px) / (stop − trigger)."""
    R, f, s = _Dd(stop) - _Dd(trig), _Dd(fill_px), _Dd(stop)
    w = LL._blank_walk()
    targets = [(m, f - _Dd(m) * R) for m in LC.LUK_PARTIAL_R]

    def r_of(px):
        return round(float((f - _Dd(px)) / R), 4)
    for dd in days:
        for t, o, h, lo, c in dd["bars"]:
            if t < fill_t:
                continue
            if _Dd(h) >= s:
                w.update(exit="stop", state="stopped", exit_t=LL._iso_t(t), exit_date=dd["date"], exit_px=float(s),
                         r=round(float((f - s) / R), 4), r_now=None, through_date=dd["date"])
                w["sessions"] += 1
                return w
            if t > fill_t:
                for m, px in targets:
                    if not w[f"reached_{m}r"] and _Dd(lo) <= px:
                        w[f"reached_{m}r"], w[f"reached_{m}r_t"] = True, LL._iso_t(t)
                w["best_r"] = r_of(lo) if w["best_r"] is None else max(w["best_r"], r_of(lo))
        if dd["close"] is None or dd["ema9_close"] is None:
            continue
        w["sessions"] += 1
        w["through_date"], w["last_close"], w["r_now"] = dd["date"], dd["close"], r_of(dd["close"])
        if _Dd(dd["close"]) > _Dd(dd["ema9_close"]):
            w.update(exit="ema9_close", state="ema9_close", exit_date=dd["date"], exit_px=dd["close"],
                     r=r_of(dd["close"]), r_now=None)
            return w
    return w


def _random_case(rng):
    trig = round(rng.uniform(8, 12), 2)
    stop = round(trig + rng.choice([0.05, 0.1, 0.25, 0.4, 0.6]), 2)
    days, px = [], trig
    for d in (D, D2, D3):
        bars, t = [], et(d, 9, 30)
        for _ in range(rng.randint(5, 25)):
            o = round(px, 2)
            c = round(max(0.5, o + rng.uniform(-0.3, 0.3)), 2)
            h = round(max(o, c) + rng.uniform(0, 0.2), 2)
            lo = round(max(0.01, min(o, c) - rng.uniform(0, 0.2)), 2)
            bars.append((t, o, h, lo, c))
            px, t = c, t + timedelta(minutes=rng.randint(1, 15))
        has = rng.random() < 0.8
        days.append(day(d, bars, round(px, 2) if has else None, round(px + rng.uniform(-0.3, 0.3), 2) if has else None))
    fill_bar = rng.choice(days[0]["bars"])
    return trig, stop, round(rng.uniform(trig - 0.1, trig), 2), fill_bar[0], days


@pytest.mark.parametrize("seed", range(300))
def test_PROPERTY_the_reflection_equals_a_plain_short_walk(seed):
    trig, stop, fpx, fill_t, days = _random_case(random.Random(seed))
    row = srow(short_doc(trig=trig, stop=stop))
    f = {"entry": "filled", "fill_px": fpx, "fill_t": LL._iso_t(fill_t), "fill_date": D.isoformat()}
    assert SL.walk(row, f, days) == plain_short_walk(trig, stop, fpx, fill_t, days)


# ── [C3] the stored prior: reflected in AND out ──────────────────────────────────────────────────────────────────
def _c3_days():
    d1 = day(D, [bar(D, 10, 6, 10.0, 10.1, 9.6, 9.72)], 9.72, 9.9)        # day 1: daily numbers, no exit
    d2 = day(D2, [bar(D2, 10, 0, 9.8, 10.45, 9.75, 10.3)])               # day 2: a stop, no daily numbers
    return d1, d2


def test_C3_a_two_call_walk_through_prior_equals_the_one_call_walk_on_every_key():
    d1, d2 = _c3_days()
    one = SL.walk(srow(), SFILL, [d1, d2])
    w1 = SL.walk(srow(), SFILL, [d1])
    two = SL.walk(srow(), SFILL, [d2], prior=w1)
    assert two == one
    assert two["last_close"] == 9.72 and two["exit_px"] == 10.4 and two["exit"] == "stop" and two["sessions"] == 2


def test_C3_a_day_with_no_daily_numbers_keeps_last_close():
    d1, _ = _c3_days()
    w1 = SL.walk(srow(), SFILL, [d1])
    w2 = SL.walk(srow(), SFILL, [day(D2, [bar(D2, 10, 0, 9.8, 9.9, 9.7, 9.75)])], prior=w1)
    assert w2["last_close"] == 9.72 == w1["last_close"] and w2["sessions"] == 1


def test_C3_an_exited_prior_is_handed_back_equal_key_for_key_as_a_copy():
    d1, d2 = _c3_days()
    done = SL.walk(srow(), SFILL, [d1, d2])
    again = SL.walk(srow(), SFILL, [day(D3, [bar(D3, 10, 0, 5.0, 20.0, 1.0, 5.0)], 50.0, 1.0)], prior=done)
    assert again == done and again is not done and again["exit_px"] == 10.4


def test_C3_reflect_walk_is_its_own_inverse_and_touches_only_prices():
    d1, d2 = _c3_days()
    w = SL.walk(srow(), SFILL, [d1, d2])
    m = SL.mirror(srow())
    assert m == Decimal("20.4")
    assert SL.reflect_walk(SL.reflect_walk(w, m), m) == w
    once = SL.reflect_walk(w, m)
    assert {k for k in w if once[k] != w[k]} <= set(SL.PRICE_KEYS)
    assert SL.reflect_walk(None, m) is None


# ── [C2] a stopped short's R through cells() ─────────────────────────────────────────────────────────────────────
def _c2():
    row = srow()
    f = dict(SFILL, fill_px=9.98)
    w = walk_of(exit="stop", state="stopped", exit_t=et(D, 10, 12).isoformat(), exit_px=10.4, r=-1.0, sessions=1)
    return row, ldoc(row, f, w)


def test_C2_a_stopped_short_serves_r_from_the_fill_never_r_not_known():
    row, doc = _c2()
    c = LL.cells(row, doc)
    assert c["r"] == pytest.approx(-1.05)
    assert c["exit_text"] == f"stopped 10:12 · {LL._r_text(-1.05)} · R = 4.0% of price"
    assert "R not known" not in c["exit_text"] and c["bucket"] == "loss"
    counts, _ = LL.counts_of([c], 1, side="short")
    assert counts["mean_r_closed"] == pytest.approx(-1.05) and counts["closed_negative"] == 1


LONG_CELL_KEYS = {'at_et', 'at_text', 'best_r', 'broker_text', 'bucket', 'bucket_text', 'date', 'dup_of', 'dup_text',
                  'exit', 'exit_text', 'fill', 'fill_px', 'fill_text', 'flag_text', 'flags_text', 'href', 'id', 'key',
                  'kind', 'kind_text', 'line', 'loss_text', 'note', 'plan_text', 'r', 'r_now', 'rang', 'rang_text',
                  'reached_3r', 'reached_5r', 'sessions', 'setup', 'setup_label', 'state', 'stop', 'symbol',
                  'tape_id', 'thin_text', 'trader_text', 'trigger'}


def test_C2_a_long_stopped_row_in_the_same_test_is_todays():
    lrow = LL.row_of(alert_doc())
    lf = {"entry": "filled", "fill_px": 10.02, "fill_t": et(D, 10, 6).isoformat(), "fill_date": D.isoformat()}
    lw = walk_of(exit="stop", state="stopped", exit_t=et(D, 10, 12).isoformat(), exit_px=9.5, r=-1.0, sessions=1)
    c = LL.cells(lrow, ldoc(lrow, lf, lw))
    assert set(c) == LONG_CELL_KEYS == set(LL.cells(*_c2()))
    assert c["r"] == pytest.approx(-1.04) and c["exit_text"] == "stopped 10:12 · −1.0R"
    assert c["fill_text"] == "filled 10.02 at 10:06" and c["tape_id"] == lrow["id"]
    assert c["plan_text"] == "trigger 10.00 · stop 9.50 (−5.0%) · R $0.50"


def test_C2_the_cells_source_still_holds_the_pinned_line():
    src = re.sub(r"#[^\n]*", "", inspect.getsource(LL.cells))
    i = src.index('if st == "stopped":')
    branch = src[i:src.index("elif st == EXITS[1]:", i)]
    assert 'r = stop_r(row.get("trigger"), row.get("stop"), f.get("fill_px"))' in branch
    assert not re.search(r"""w\[["']r["']\]|w\.get\(["']r["']\)""", branch)
    code = re.sub(r"#[^\n]*", "", LEDGER_PATH.read_text(encoding="utf-8"))
    assert not re.search(r"""\br\s*=\s*-1(?:\.0)?\b|["']r["']\s*:\s*-1(?:\.0)?\b""", code)


# ── [C4] no short tape ───────────────────────────────────────────────────────────────────────────────────────────
def _mixed():
    """A store holding both sides: long STP stopped −1.0, long EMA +2.3; short SHT stopped from 9.98, short PAR open."""
    a1, a2 = alert_doc(sym="STP"), alert_doc(sym="EMA", setup="inside_day_pdh")
    s1, s2 = short_doc(sym="SHT"), short_doc(sym="PAR", setup=PA, d=D2, at=et(D2, 9, 45))
    r1, r2 = LL.row_of(a1), LL.row_of(a2)
    t1, t2 = srow(s1), srow(s2)
    lf = {"entry": "filled", "fill_px": 10.0, "fill_t": et(D, 10, 5).isoformat(), "fill_date": D.isoformat()}
    led = [ldoc(r1, lf, walk_of(exit="stop", state="stopped", exit_t=et(D, 10, 12).isoformat(), r=-1.0, sessions=1)),
           ldoc(r2, lf, walk_of(exit="ema9_close", state="ema9_close", exit_date=D3.isoformat(), r=2.3, sessions=2)),
           ldoc(t1, dict(SFILL, fill_px=9.98), walk_of(exit="stop", state="stopped", exit_t=et(D, 10, 12).isoformat(),
                                                       exit_px=10.4, sessions=1)),
           ldoc(t2, dict(SFILL, fill_t=et(D2, 9, 50).isoformat()), walk_of(r_now=0.5, sessions=1,
                                                                         through_date=D2.isoformat()))]
    return StubStore(alerts=[a1, a2], short=[s1, s2], ledger=led)


def _rows(b):
    return [r for dd in b["days"] for r in dd["rows"]]


def test_C4_every_short_cell_serves_no_tape_and_the_short_block_no_views():
    st = _mixed()
    b = LL.served_block(st, D4, et(D4, 20, 0), span="5d", side="short")
    assert _rows(b) and all(r["tape_id"] is None for r in _rows(b))
    assert b["views"] is None
    long_b = LL.served_block(st, D4, et(D4, 20, 0), span="5d")
    assert long_b["views"] == LL.views_block() and all(r["tape_id"] == r["id"] for r in _rows(long_b))
    assert TP.parse_id(_rows(b)[0]["id"]) is None and TP.parse_id(_rows(long_b)[0]["id"]) is not None


# ── [C5] the short words ─────────────────────────────────────────────────────────────────────────────────────────
def test_C5_no_short_string_carries_long_words_the_b_word_or_edge():
    b = LL.served_block(_mixed(), D4, et(D4, 20, 0), span="all", side="short")
    strings = list(_strings(b)) + list(_strings(SL.WORDS))
    assert strings
    for s in strings:
        low = s.lower()
        assert [w for w in FORBIDDEN if w in low] == [], s
        assert not B_WORD.search(s) and not EDGE.search(s), s


def test_C5_the_short_setup_labels_and_the_by_setup_chart():
    assert LL.setup_label(PB) == "↘️ Pullback short" and LL.setup_label(PA) == "🎢 Parabolic short"
    assert LL.setup_label("pullback_reversal") == "↩️ Pullback reversal" and LL.setup_label("x") == "x"
    b = LL.served_block(_mixed(), D4, et(D4, 20, 0), span="all", side="short")
    by_setup = {c["key"]: c for c in b["charts"]["charts"]}["by_setup"]
    assert [(r["key"], r["label"]) for r in by_setup["rows"]] == [(PB, "↘️ Pullback short"), (PA, "🎢 Parabolic short")]
    assert {r["setup_label"] for r in _rows(b)} == {"↘️ Pullback short", "🎢 Parabolic short"}


def test_the_served_short_words():
    b = LL.served_block(_mixed(), D4, et(D4, 20, 0), span="all", side="short")
    assert b["title"] == SL.WORDS["title"] and "UNMEASURED" in b["title"]
    assert b["rule_text"].startswith("Fill = the first 1-minute bar at least 30 s after the record trading at or below")
    assert "at most 5% of price and with no minimum" in b["rule_text"] and "3R and 5R marks" in b["rule_text"]
    assert b["honesty"].startswith("Every row here was recorded in shadow and never sent — there is no short alert.")
    assert "(1 short entry weeks so far)" in b["honesty"]
    assert b["counts_text"] == ("2 short A+ recorded · 2 filled · 1 stopped · 0 closed above the 9 EMA · 1 open · "
                                "mean -1.05R over 1 closed · 1 of 30 entry weeks")
    assert b["side_note"] == SL.WORDS["side_note"].format(ema=9, cap=5.0) and "a 5% maximum" in b["side_note"]
    plans = {r["symbol"]: r["plan_text"] for r in _rows(b)}
    assert plans["SHT"] == "trigger 10.00 · stop 10.40 (+4.0%) · R $0.40"
    fills = {r["symbol"]: r["fill_text"] for r in _rows(b)}
    assert fills["SHT"] == "shorted 9.98 at 10:05"
    opens = {r["symbol"]: r["exit_text"] for r in _rows(b)}
    assert opens["PAR"] == "open · +0.5R after 1 session · R = 4.0% of price"
    empty = LL.served_block(StubStore(), D4, et(D4, 20, 0), span="today", side="short")
    assert empty["empty_text"] == SL.WORDS["empty"] and empty["charts"]["empty_text"] == SL.WORDS["charts_empty"]


def test_NEGATIVE_the_cap_in_the_rule_and_note_follows_the_constant(monkeypatch):
    monkeypatch.setattr(LC, "LUK_STOP_MAX_PCT", 4.0)
    assert "at most 4% of price" in LL.rule_text("short") and "at most 5% of price" not in LL.rule_text("short")
    b = LL.served_block(StubStore(), D4, et(D4, 20, 0), side="short")
    assert "a 4% maximum" in b["side_note"]


def test_the_short_ema_exit_sentence_prints_r_as_a_percent_of_price():
    row = srow()
    w = walk_of(exit="ema9_close", state="ema9_close", exit_date=D3.isoformat(), exit_px=10.1, r=-0.25, sessions=3)
    c = LL.cells(row, ldoc(row, SFILL, w))
    assert c["exit_text"] == "covered 11-04 — first daily close above the 9 EMA · −0.2R · R = 4.0% of price · 3 sessions"
    assert c["bucket"] == "loss"


# ── [C8] two sides, never pooled ─────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("side", ["all", "junk", "", "LONG", None])
def test_C8_an_unknown_side_serves_the_default_long_block(side):
    st = _mixed()
    want = LL.served_block(st, D4, et(D4, 20, 0), span="5d")
    assert LL.served_block(st, D4, et(D4, 20, 0), span="5d", side=side) == want
    assert want["side"] == LC.LUK_LEDGER_SIDE_DEFAULT == "long" and want["side_note"] is None


def test_C8_each_side_counts_its_own_rows_only():
    st = _mixed()
    lb = LL.served_block(st, D4, et(D4, 20, 0), span="all")
    sb = LL.served_block(st, D4, et(D4, 20, 0), span="all", side="short")
    assert {r["symbol"] for r in _rows(lb)} == {"STP", "EMA"} and {r["symbol"] for r in _rows(sb)} == {"SHT", "PAR"}
    assert lb["counts"]["mean_r_closed"] == pytest.approx(0.65) and lb["counts"]["entry_weeks"] == 1
    assert sb["counts"]["mean_r_closed"] == pytest.approx(-1.05) and sb["counts"]["entry_weeks"] == 1
    sides = [{"key": "long", "label": "↑ Long", "n": 2}, {"key": "short", "label": "↓ Short", "n": 2}]
    assert lb["sides"] == sides == sb["sides"]
    assert (lb["side_param"], sb["side_param"], sb["side"]) == ("side", "side", "short")
    for r in _rows(sb):
        if r["state"] in ("stopped", "ema9_close", "open"):
            assert re.search(r"R = \d+\.\d% of price", r["exit_text"]), r["exit_text"]


def test_C8_sides_count_the_span_only():
    b = LL.served_block(_mixed(), D, et(D, 20, 0), span="today")
    assert [s["n"] for s in b["sides"]] == [2, 1]


# ── [P1] the pins ────────────────────────────────────────────────────────────────────────────────────────────────
def test_P1_the_ledger_def_set_is_unchanged():
    tree = ast.parse(LEDGER_PATH.read_text(encoding="utf-8"))
    defs = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    assert defs == HEAD_LEDGER_DEFS | {"card_trades"}


def test_P1_the_pinned_signatures_and_the_ledger_keys():
    src = LEDGER_PATH.read_text(encoding="utf-8")
    for sig in ("\ndef fill(alert: dict, bars_1m: list) -> Optional[dict]:",
                "\ndef walk(alert: dict, fill_: dict, days: list, prior: Optional[dict] = None) -> dict:",
                "\ndef _trade_facts(row: dict, doc: Optional[dict]) -> Optional[dict]:",
                "\ndef stop_r(trigger, stop, fill_px) -> Optional[float]:"):
        assert sig in src
    assert list(inspect.signature(LL.walk).parameters) == ["alert", "fill_", "days", "prior"]
    assert list(inspect.signature(LL.fill).parameters) == ["alert", "bars_1m"]
    assert list(inspect.signature(LL.stop_r).parameters) == ["trigger", "stop", "fill_px"]
    assert LL.LEDGER_KEYS == frozenset({"date", "symbol", "setup", "kind", "alert", "fill", "walk", "graded_at",
                                        "graded_from", "version"})


def test_P1_short_ledger_is_reached_function_locally_never_at_the_top():
    tree = ast.parse(LEDGER_PATH.read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not any(any(a.name == "short_ledger" for a in n.names) for n in top)


# ── grade_step on the short side ─────────────────────────────────────────────────────────────────────────────────
def _short_day_bars(d):
    return merge(flat(d, (9, 30), (10, 5), 10.05), [bar(d, 10, 6, 10.0, 10.05, 9.9, 9.95)],
                 flat(d, (10, 7), (15, 59), 10.5))


def test_grade_step_short_writes_todays_keys_and_covers_on_a_close_above_the_9_ema(cache):
    st = StubStore(short=[short_doc(trig=10.0, stop=10.6)])
    fetch = Fetch(daily_frame({D: 10.5}))                       # 30 sessions at 10.00 → 9 EMA 10.10 under the 10.50 close
    out = LL.grade_step(st, et(D, 20, 0), load_day=Loader({D: _short_day_bars(D)}), fetch_daily=fetch,
                        clock=lambda: 0.0, side="short")
    assert out["rows"] == 1 and out["written"] == 1 and cache.reads == []
    doc = st.coll(GS.LEDGER).find_one({"_id": f"2026-11-02|SHT|{PB}|aplus"})
    assert set(doc) - {"_id"} <= LL.LEDGER_KEYS and "side" not in doc
    assert doc["fill"]["fill_px"] == 10.0 and doc["fill"]["fill_t"] == et(D, 10, 6).isoformat()
    w = doc["walk"]
    assert (w["exit"], w["exit_px"], w["last_close"]) == ("ema9_close", 10.5, 10.5)
    assert w["r"] == pytest.approx((10.0 - 10.5) / 0.6, abs=1e-4)


def test_NEGATIVE_grade_step_with_no_side_never_reads_the_short_claims(cache):
    st = StubStore(alerts=[alert_doc()], short=[short_doc()])
    LL.grade_step(st, et(D, 20, 0), load_day=Loader({D: []}), fetch_daily=Fetch(), clock=lambda: 0.0)
    assert st.short_reads == 0


def test_NEGATIVE_grade_step_short_on_a_fault_reports_it(cache):
    out = LL.grade_step(StubStore(short=[short_doc()], fail_short=True), et(D, 20, 0), load_day=Loader({}),
                        fetch_daily=Fetch(), clock=lambda: 0.0, side="short")
    assert out["read_fault"] is True and out["written"] == 0


# ── the long block is untouched by short claims ──────────────────────────────────────────────────────────────────
ADDED = ("side", "side_param", "sides", "side_note")


def _without(b):
    return {k: v for k, v in b.items() if k not in ADDED}


def test_NEGATIVE_short_claims_and_short_docs_change_nothing_on_the_long_block():
    full = _mixed()
    bare = StubStore(alerts=[copy.deepcopy(d) for d in full.base.coll(GS.ALERTS).docs.values()],
                     ledger=[d for d in full.base.coll(GS.LEDGER).docs.values() if PB not in d["_id"]
                             and PA not in d["_id"]])
    for span in ("5d", "all", "today"):
        a = LL.served_block(full, D4, et(D4, 20, 0), span=span)
        b = LL.served_block(bare, D4, et(D4, 20, 0), span=span)
        assert _without(a) == _without(b)
    assert LL.served_block(full, D4, et(D4, 20, 0)) == LL.served_block(full, D4, et(D4, 20, 0), side="long")


def test_NEGATIVE_a_fault_reading_the_short_claims_leaves_the_long_block_served():
    st = StubStore(alerts=[alert_doc()], short=[short_doc()], fail_short=True)
    b = LL.served_block(st, D, et(D, 20, 0), span="today")
    assert b["fault"] is False and b["n_rows"] == 1 and b["sides"][0]["n"] == 1 and b["sides"][1]["n"] is None
    s = LL.served_block(st, D, et(D, 20, 0), span="today", side="short")
    assert s["fault"] is True and s["sides"][1]["n"] is None and s["sides"][0]["n"] == 1 and s["views"] is None


def test_NEGATIVE_the_past_aplus_page_reads_no_short_claim():
    st = _mixed()
    out = AR.read([D], store=st)                               # SHT (short) is on D too
    assert set(out["names"]) == {"STP", "EMA"}
    assert all(r.get("setup_label") not in ("↘️ Pullback short", "🎢 Parabolic short")
               for rows in out["names"].values() for r in rows)


def test_NEGATIVE_card_trades_reads_the_long_rows_only():
    assert set(LL.card_trades(_mixed(), D)) == {("STP", "pullback_reversal"), ("EMA", "inside_day_pdh")}


def test_NEGATIVE_the_short_module_imports_only_allowed_gajjala_ledger_names():
    from tests.test_luk_variant import guard_errors
    assert guard_errors(inspect.getsource(SL)) == []
    src = inspect.getsource(SL)
    assert not B_WORD.search(src) and not EDGE.search(src)
    for banned in ("send_to_user", "notify_", "_default_send", "update_one", "insert_one"):
        assert banned not in src
