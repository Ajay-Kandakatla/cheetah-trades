"""chart_maps/luk/undercut.py — the undercut / reclaim rules (spec luk-undercut §3.2, W1, 2026-12-30).

Hand-made 1-minute days through the real `luk.bars.build` (house resampler, 30 s settle). No provider, store or clock.
Minutes are named by their CLOSE stamp: "09:31" is the 09:30-09:31 candle.
"""
from __future__ import annotations

import ast
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from catalysts.medical.reaction import rth_close_time
from chart_maps import ema_reads as ER
from chart_maps.luk import bars as LB
from chart_maps.luk import daily as LD
from chart_maps.luk import detectors as DT
from chart_maps.luk import shorts as SH
from chart_maps.luk import undercut as U
from daytrading import indicators, session_vwap

ET, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
D, PREV, PREV2 = "2026-12-30", "2026-12-29", "2026-12-28"
HALF, HALF_PREV = "2026-12-24", "2026-12-23"
CLOSE = time(16, 0)
FIXED = ("ema9", "ema21", "ema50", "pdl", "orl")
EVENT_KEYS = ["kind", "family", "stage", "bar_frame", "bar_t", "bar_close", "level", "level_src", "level_as_of",
              "level_moves", "breach_t", "reclaim_t", "inval_level", "inval_src"]

# 09:31 … : over 100, under it at 09:33, back over it at 09:35 (also the 5-minute bar's own stamp), over at 09:40.
# The first candle's low is 100, so the opening-range low is the same level.
HELD = [101, 100.5, 99.5, 99.4, 100.2, 100.3, 100.3, 100.3, 100.3, 100.3, 100.4]
# back over 100 at 09:36; the low of day 99.4 trades again at 09:38; the 09:40 five-minute bar closes under 100
BROKE = [101, 100.5, 99.5, 99.4, 99.6, 100.2, 100.1, 99.4, 99.6, 99.7, 99.8]


# ── hand-made days ───────────────────────────────────────────────────────────────────────────────────────────────
def T(hm: str, day: str = D) -> str:
    return f"{day} {hm}"


def _add(hm: str, minutes: int) -> str:
    return (datetime.strptime(hm, "%H:%M") + timedelta(minutes=minutes)).strftime("%H:%M")


def raw_day(closes, *, day=D, first="09:31", lows=None, pre=None, vol=1000.0, extra=None, skip=()) -> pd.DataFrame:
    """Consecutive minutes from the close stamp `first`; each opens at the close before. `lows` / `extra` ({stamp: close})
    override or add a minute; `pre` = the closes of the last pre-market minutes (default: flat at the first close)."""
    lows = {"09:31": 100.0, **(lows or {})}
    pre = [closes[0]] * 10 if pre is None else pre
    mins = [(_add("09:30", k - len(pre) + 1), c) for k, c in enumerate(pre)]
    mins += [(_add(first, k), c) for k, c in enumerate(closes)] + sorted((extra or {}).items())
    rows, idx, last = [], [], mins[0][1]
    for hm, c in mins:
        if hm in skip:
            continue
        start = datetime.strptime(f"{day} {hm}", "%Y-%m-%d %H:%M").replace(tzinfo=ET) - timedelta(minutes=1)
        tod = start.time()
        tag = "premarket" if tod < time(9, 30) else ("rth" if tod < time(16, 0) else "afterhours")
        low = min(last, c, lows.get(hm, c)) if tag == "rth" and hm != "09:31" else lows.get(hm, min(last, c))
        rows.append((last, max(last, c), low, c, vol, tag))
        idx.append(pd.Timestamp(start.astimezone(UTC).replace(tzinfo=None)))
        last = c
    return pd.DataFrame(rows, index=pd.DatetimeIndex(idx), columns=["open", "high", "low", "close", "volume", "session"])


def build(raw, *, day=D, now="16:05:00"):
    at = datetime.strptime(f"{day} {now}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=ET)
    return LB.build("AAA", day, at, [], raw)


def ema_read(e9=1.0, e21=1.0, e50=1.0, *, as_of=PREV, sides=("above",) * 3, close=101.0, state="ok"):
    emas = [{"span": n, "value": v, "side": s} for n, v, s in zip(ER.EMA_READ_SPANS, (e9, e21, e50), sides)]
    return {"state": state, "as_of": as_of, "close": close, "emas": emas if state == "ok" else []}


def facts(low=1.0, as_of=PREV):
    return {"prev_low": low, "as_of": as_of}


def inputs(kind, level=100.0):
    """(facts, ema_read) with `level` on one kind and every other daily level far under the prices."""
    e = {k: (level if k == kind else 1.0) for k in ("ema9", "ema21", "ema50")}
    return facts(level if kind == "pdl" else 1.0), ema_read(e["ema9"], e["ema21"], e["ema50"])


def read(F, kind="ema9", level=100.0, *, day=D, prev=PREV, close_et=CLOSE, **kw):
    f, e = inputs(kind, level)
    f["as_of"] = e["as_of"] = prev
    return U.read_symbol(F, f, e, day, prev, close_et, **kw)


def of(got, kind):
    return [e for e in got["events"] if e["kind"] == kind]


def brief(events):
    return [(e["stage"], e["bar_t"][11:]) for e in events]


def keep(events):
    """What the store hands back: {kind: {stage: doc}}."""
    out = {}
    for e in events:
        out.setdefault(e["kind"], {})[e["stage"]] = dict(e)
    return out


# ── a feed that is behind ────────────────────────────────────────────────────────────────────────────────────────
# reclaim at 09:35; 09:36-09:38 hold over 100; the last two minutes of the 09:40 bar fall back under it
FADES = [101, 100.5, 99.5, 99.4, 100.2, 100.3, 100.3, 100.3, 99.9, 99.8]


@pytest.mark.parametrize("kind", FIXED)
def test_a_5m_bar_with_minutes_missing_is_not_judged_yet(kind):
    behind = read(build(raw_day(FADES[:8]), now="09:40:31"), kind)
    assert build(raw_day(FADES[:8]), now="09:40:31").by["5m"].t[-1] == T("09:40"), "the part-filled bar is there"
    assert brief(of(behind, kind)) == [("breach", "09:33"), ("reclaim_1m", "09:35")]
    late = read(build(raw_day(FADES), now="09:45:31"), kind, stored=keep(behind["events"]))
    assert brief(of(late, kind))[0] == ("unconfirmed_5m", "09:40") and of(late, kind)[0]["bar_close"] == 99.8


def test_a_later_minute_proves_a_bar_whose_last_minute_never_traded():
    F = build(raw_day(HELD, skip=("09:40",)), now="09:41:31")   # no trade 09:39-09:40, then one stamped 09:41
    assert brief(of(read(F), "ema9"))[-1] == ("confirm_5m", "09:40")


def test_the_days_last_bar_may_be_proven_by_an_after_hours_minute():
    day = [101, 100.5, 99.5, 100.2]                             # reclaim 15:57 on a tape that starts at 15:54
    kw = dict(first="15:54", pre=[101], lows={"15:54": 100.5})
    alone = read(build(raw_day(day, **kw), now="16:05:00"))
    assert brief(of(alone, "ema9")) == [("breach", "15:56"), ("reclaim_1m", "15:57")]
    proven = read(build(raw_day(day, extra={"16:02": 100.4}, **kw), now="16:05:00"))
    assert brief(of(proven, "ema9"))[-1] == ("confirm_5m", "16:00")


# ── the names ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_frozen_names():
    assert U.KINDS == ("ema9", "ema21", "ema50", "vwap", "pdl", "orl")
    assert U.FAMILY == {"ema9": "daily_ema", "ema21": "daily_ema", "ema50": "daily_ema", "vwap": "vwap",
                        "pdl": "pivot", "orl": "pivot"}
    assert U.STAGES == ("breach", "reclaim_1m", "confirm_5m", "unconfirmed_5m", "invalidated")
    assert U.DAILY_STAGE == "daily_close_under" and U.DAILY_STAGE not in U.STAGES
    assert U.WHY == ("ema_unknown", "split_today", "no_daily_facts", "no_first_candle", "no_vwap")
    assert U.event_id(D, "AAA", "ema21", "reclaim_1m") == "UR:2026-12-30|AAA|ema21|reclaim_1m"


# ── each kind through its chain ──────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("kind", FIXED)
def test_breach_reclaim_confirm(kind):
    ev = of(read(build(raw_day(HELD)), kind), kind)
    assert brief(ev) == [("breach", "09:33"), ("reclaim_1m", "09:35"), ("confirm_5m", "09:40")]
    assert all(list(e) == EVENT_KEYS for e in ev)
    assert {(e["level"], e["level_moves"], e["family"]) for e in ev} == {(100.0, False, U.FAMILY[kind])}
    assert {e["level_as_of"] for e in ev} == {T("09:31") if kind == "orl" else PREV}
    b, r, c = ev
    assert (b["bar_close"], b["breach_t"], b["reclaim_t"], b["inval_level"], b["inval_src"]) == (
        99.5, T("09:33"), None, None, None)
    assert (r["bar_close"], r["breach_t"], r["reclaim_t"], r["inval_level"], r["inval_src"]) == (
        100.2, T("09:33"), T("09:35"), 99.4, "lod")
    assert (c["bar_frame"], c["bar_close"], c["reclaim_t"], c["inval_level"]) == ("5m", 100.3, T("09:35"), 99.4)


def test_the_level_sources():
    lv = U.levels_of(build(raw_day(HELD)), facts(), ema_read(), D, PREV)
    assert {k: v["src"] for k, v in lv.items()} == {
        "ema9": "chart_maps.ema_reads", "ema21": "chart_maps.ema_reads", "ema50": "chart_maps.ema_reads",
        "vwap": "chart_maps.luk.shorts", "pdl": "chart_maps.luk.daily", "orl": "chart_maps.luk.bars"}
    assert list(lv) == list(U.KINDS) and all(set(v) == {"value", "series", "src", "as_of", "why"} for v in lv.values())


@pytest.mark.parametrize("kind", FIXED)
def test_invalidated_before_the_5m_bar_keeps_both(kind):
    ev = of(read(build(raw_day(BROKE)), kind), kind)
    assert brief(ev) == [("breach", "09:33"), ("reclaim_1m", "09:36"), ("unconfirmed_5m", "09:40"),
                         ("invalidated", "09:38")]
    assert ev[3]["inval_level"] == 99.4 and ev[3]["bar_close"] == 99.4      # a low AT the level counts


@pytest.mark.parametrize("kind", FIXED)
def test_invalidated_after_a_held_5m_bar(kind):
    ev = of(read(build(raw_day(HELD + [100.4, 99.3])), kind), kind)
    assert brief(ev)[2:] == [("confirm_5m", "09:40"), ("invalidated", "09:43")]


VW_HELD = [101, 101, 101, 99.5, 99.4, 102, 102, 102, 102, 102]
VW_BROKE = [101, 101, 101, 99.5, 99.4, 102, 99.4, 99.4, 99.4, 99.4]


@pytest.mark.parametrize("closes,tail", [(VW_HELD, [("confirm_5m", "09:40")]),
                                         (VW_BROKE, [("unconfirmed_5m", "09:40"), ("invalidated", "09:37")])])
def test_vwap_chain_judges_each_bar_against_its_own_vwap(closes, tail):
    F = build(raw_day(closes, lows={"09:31": 101.0}))
    ev, line = of(read(F), "vwap"), SH.rth_vwap(F)
    assert brief(ev) == [("breach", "09:34"), ("reclaim_1m", "09:36")] + tail
    assert all(e["level"] == line[e["bar_t"]] and e["level_as_of"] == e["bar_t"] and e["level_moves"] for e in ev)
    assert len({e["level"] for e in ev}) == len(ev)


def test_the_5m_vwap_is_the_last_minute_at_or_before_the_stamp():
    F = build(raw_day(VW_HELD, lows={"09:31": 101.0}, skip=("09:40",)))
    line = SH.rth_vwap(F)
    assert T("09:40") not in line
    five = U.rows_of(F, {"value": None, "series": line}, CLOSE, frame="5m")
    assert [r.t for r in five] == [T("09:35"), T("09:40")] and five[1].level == line[T("09:39")]


# ── NEGATIVES of the chain ───────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now,want", [
    ("09:33:29", []), ("09:33:30", ["breach"]), ("09:35:29", ["breach"]), ("09:35:30", ["breach", "reclaim_1m"]),
    ("09:40:29", ["breach", "reclaim_1m"]), ("09:40:30", ["breach", "reclaim_1m", "confirm_5m"])])
def test_NEGATIVE_a_forming_bar_yields_nothing_until_closed_and_settled(now, want):
    assert [e["stage"] for e in of(read(build(raw_day(HELD), now=now)), "ema9")] == want


def test_NEGATIVE_no_reclaim_is_one_event():
    assert brief(of(read(build(raw_day([101, 100.5, 99.5] + [99.4] * 12))), "ema9")) == [("breach", "09:33")]


def test_NEGATIVE_a_reclaim_on_the_last_5m_bars_own_stamp_has_no_5m_verdict_yet():
    F = build(raw_day(HELD[:5]))
    assert F.by["5m"].t[-1] == T("09:35")
    assert brief(of(read(F), "ema9")) == [("breach", "09:33"), ("reclaim_1m", "09:35")]


def test_a_failed_5m_bar_is_judged_once_no_later_one_is_tried():
    closes = [101, 100.5, 99.5, 99.4, 100.2, 100.3, 100.2, 100.1, 99.9, 99.8, 100.4, 100.5, 100.5, 100.5, 100.5]
    ev = of(read(build(raw_day(closes))), "ema9")
    assert brief(ev) == [("breach", "09:33"), ("reclaim_1m", "09:35"), ("unconfirmed_5m", "09:40")]


def test_NEGATIVE_a_close_exactly_at_the_level_is_neither():
    assert of(read(build(raw_day([101, 100.0, 100.0, 101]))), "ema9") == []
    ev = of(read(build(raw_day([101, 99.5, 100.0, 100.0, 100.0, 100.0]))), "ema9")
    assert brief(ev) == [("breach", "09:32")]
    ev = of(read(build(raw_day([101, 99.5, 99.4, 99.5, 99.5, 100.5, 100.0, 100.0, 100.0, 100.0]))), "ema9")
    assert brief(ev)[-1] == ("unconfirmed_5m", "09:40")         # 5-minute close AT the level = not held


def test_a_close_at_the_level_is_a_valid_bar_before():
    assert brief(of(read(build(raw_day([100.0, 99.99]))), "ema9")) == [("breach", "09:32")]


def test_the_compare_is_the_printed_decimal():
    F = build(raw_day([0.4, 0.3, 0.3], lows={"09:31": 0.4}))
    assert of(read(F, level=0.3), "ema9") == []
    assert brief(of(read(F, level=0.1 + 0.2), "ema9")) == [("breach", "09:32")]     # 0.30000000000000004


def test_NEGATIVE_a_low_under_with_a_close_at_or_above_is_nothing():
    F = build(raw_day([101, 100.5, 100.0, 100.6], lows={"09:32": 98.0, "09:33": 97.0}))
    assert of(read(F), "ema9") == []


def test_NEGATIVE_opened_under_has_no_breach():
    got = read(build(raw_day([99, 98, 98.5, 97])))
    assert of(got, "ema9") == [] and got["kinds"]["ema9"]["under_since_open"] is True
    assert got["kinds"]["ema21"]["under_since_open"] is False


def test_opened_under_then_one_close_at_or_above_then_under_is_a_breach():
    got = read(build(raw_day([99, 98, 100.0, 97])))
    assert brief(of(got, "ema9")) == [("breach", "09:34")] and got["kinds"]["ema9"]["under_since_open"] is False


def test_NEGATIVE_no_bars_is_not_under_since_open():
    assert U.under_since_open([]) is False


def test_NEGATIVE_extended_hours_never_count():
    F = build(raw_day([101, 101], pre=[101, 99, 101, 99], extra={"16:01": 99.0, "16:02": 101.0}), now="17:00:00")
    assert F.by["1m"].t[-1] == T("16:02") and F.by["1m"].session[-1] == "afterhours"
    got = read(F)
    assert of(got, "ema9") == [] and got["kinds"]["ema9"]["read"] is True
    F = build(raw_day([99, 99], pre=[101, 101]))                # pre-market over, first regular bar under: no bar before
    assert of(read(F), "ema9") == []


def test_NEGATIVE_a_bar_after_a_half_days_close_never_counts():
    raw = raw_day([101, 101], day=HALF, extra={"13:00": 101.0, "13:01": 99.0, "13:02": 101.0, "13:05": 101.0})
    F = build(raw, day=HALF)
    assert F.by["1m"].session[-1] == "rth"                      # the house tag says rth, so the cut is ours
    cut = rth_close_time(date.fromisoformat(HALF))
    assert cut == time(13, 0)
    got = read(F, day=HALF, prev=HALF_PREV, close_et=cut)
    assert got["events"] == [] and got["kinds"]["ema9"]["read"]
    assert of(read(F, day=HALF, prev=HALF_PREV), "ema9")        # the same bars on a full day would count


def test_a_half_days_last_minute_still_counts():
    F = build(raw_day([101, 101], day=HALF, extra={"13:00": 99.0}), day=HALF)
    assert brief(of(read(F, day=HALF, prev=HALF_PREV, close_et=time(13, 0)), "ema9")) == [("breach", "13:00")]


def test_yesterdays_bars_never_count():
    prior, today = raw_day([101] * 5, day=PREV), raw_day([99, 99])
    at = datetime(2026, 12, 30, 16, 5, tzinfo=ET)
    F = LB.build("AAA", D, at, [prior], today)
    assert of(read(F), "ema9") == []


def test_first_candle_closing_on_its_own_low_then_under_it_is_an_orl_breach():
    ev = of(read(build(raw_day([100, 99.9], lows={"09:31": 100.0}))), "orl")
    assert brief(ev) == [("breach", "09:32")] and ev[0]["level"] == 100.0


def test_two_kinds_at_one_price_are_two_events():
    got = U.read_symbol(build(raw_day([101, 100.5, 99.5])), facts(100.0), ema_read(100.0), D, PREV, CLOSE)
    ev = [e for e in got["events"] if e["kind"] != "vwap"]
    assert [(e["kind"], e["stage"], e["level"]) for e in ev] == [
        ("ema9", "breach", 100.0), ("pdl", "breach", 100.0), ("orl", "breach", 100.0)]
    assert len({U.event_id(D, "AAA", e["kind"], e["stage"]) for e in ev}) == 3


def test_a_bar_with_no_level_is_skipped_and_is_nobodys_bar_before():
    F = build(raw_day([101, 99, 99, 101]))
    rows = U.rows_of(F, {"value": None, "series": {T("09:31"): 100.0, T("09:33"): 100.0, T("09:34"): 100.0}}, CLOSE)
    assert [r.t for r in rows] == [T("09:31"), T("09:33"), T("09:34")]
    assert [e["bar_t"] for e in U.walk(rows, [], lambda t: 99.0)][:2] == [T("09:33"), T("09:34")]


# ── a level that cannot be read ──────────────────────────────────────────────────────────────────────────────────
EMA3 = ("ema9", "ema21", "ema50")


def _unavailable(got, kinds, why):
    for k in kinds:
        assert got["kinds"][k] == {"read": False, "why": why, "under_since_open": False}, k
        assert of(got, k) == []


@pytest.mark.parametrize("bad", [None, {}, ema_read(100.0, 100.0, 100.0, state="unknown"),
                                 ema_read(100.0, 100.0, 100.0, as_of=PREV2), ema_read(100.0, 100.0, 100.0, as_of=D),
                                 ema_read(100.0, 100.0, 100.0, as_of=None), ema_read(None, None, None),
                                 ema_read(float("nan"), float("nan"), float("nan"))])
def test_NEGATIVE_ema_unknown(bad):
    got = U.read_symbol(build(raw_day(HELD)), facts(100.0), bad, D, PREV, CLOSE)
    _unavailable(got, EMA3, "ema_unknown")
    assert got["kinds"]["pdl"]["read"] and of(got, "pdl")


def test_one_unknown_ema_leaves_the_others_read():
    got = U.read_symbol(build(raw_day(HELD)), None, ema_read(100.0, 100.0, None), D, PREV, CLOSE)
    _unavailable(got, ("ema50",), "ema_unknown")
    assert of(got, "ema9") and of(got, "ema21")


@pytest.mark.parametrize("bad", [None, {}, LD.pending(), facts(100.0, PREV2), facts(100.0, None), facts(None),
                                 facts(float("nan")), facts(float("inf"))])
def test_NEGATIVE_no_daily_facts(bad):
    got = U.read_symbol(build(raw_day(HELD)), bad, ema_read(100.0), D, PREV, CLOSE)
    _unavailable(got, ("pdl",), "no_daily_facts")
    assert of(got, "ema9")


def test_NEGATIVE_no_first_candle():
    got = read(build(raw_day(HELD, skip=("09:31",))))
    _unavailable(got, ("orl",), "no_first_candle")
    assert got["kinds"]["ema9"]["read"]


def test_NEGATIVE_no_vwap():
    _unavailable(read(build(raw_day(HELD, vol=0.0))), ("vwap",), "no_vwap")
    before_open = read(build(raw_day(HELD), now="09:30:10"))
    assert before_open["events"] == [] and before_open["kinds"]["orl"]["why"] == "no_first_candle"


def test_NEGATIVE_a_split_today_takes_out_the_daily_kinds_only():
    got = U.read_symbol(build(raw_day(HELD)), facts(100.0), ema_read(100.0, 100.0, 100.0), D, PREV, CLOSE,
                        split_today=True)
    _unavailable(got, EMA3 + ("pdl",), "split_today")
    assert got["kinds"]["vwap"]["read"] and got["kinds"]["orl"]["read"] and of(got, "orl")


def test_NEGATIVE_a_missing_level_is_none_never_zero():
    lv = U.levels_of(build(raw_day(HELD, skip=("09:31",), vol=0.0)), None, None, D, PREV)
    assert all(v["value"] is None and v["series"] is None and v["as_of"] is None and v["why"] in U.WHY
               for v in lv.values())
    assert all(U.rows_of(build(raw_day(HELD)), v, CLOSE) == [] for v in lv.values())


# ── what is already on file ──────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("closes", [HELD, BROKE, VW_HELD, VW_BROKE])
def test_NEGATIVE_nothing_on_file_is_emitted_again(closes):
    F = build(raw_day(closes))
    first = read(F)
    assert first["events"] and read(F, stored=keep(first["events"]))["events"] == []


def test_the_level_on_file_wins_over_a_moved_ema():
    on_file = keep(read(build(raw_day(HELD), now="09:34:30"))["events"])
    assert list(on_file["ema9"]) == ["breach"]
    ev = of(read(build(raw_day(HELD)), level=100.25, stored=on_file), "ema9")
    assert brief(ev) == [("reclaim_1m", "09:35"), ("confirm_5m", "09:40")]          # 100.2 is not above 100.25
    assert {e["level"] for e in ev} == {100.0} and {e["breach_t"] for e in ev} == {T("09:33")}


@pytest.mark.parametrize("kw", [{}, {"split_today": True}])
def test_a_breach_on_file_still_finds_its_reclaim_when_the_ema_is_unreadable(kw):
    F = build(raw_day(HELD))
    on_file = keep(of(read(build(raw_day(HELD), now="09:34:30")), "ema9"))
    got = U.read_symbol(F, None, None, D, PREV, CLOSE, stored=on_file, **kw)
    ev = of(got, "ema9")
    assert brief(ev) == [("reclaim_1m", "09:35"), ("confirm_5m", "09:40")]
    assert {(e["level"], e["level_src"], e["level_as_of"]) for e in ev} == {(100.0, "chart_maps.ema_reads", PREV)}
    assert got["kinds"]["ema9"]["read"] is True and got["kinds"]["ema21"]["read"] is False


def test_vwap_is_not_pinned_by_what_is_on_file():
    F = build(raw_day(VW_HELD, lows={"09:31": 101.0}))
    on_file = keep([e for e in of(read(F), "vwap") if e["stage"] == "breach"])
    on_file["vwap"]["breach"]["level"] = 5.0
    ev, line = of(read(F, stored=on_file), "vwap"), SH.rth_vwap(F)
    assert brief(ev) == [("reclaim_1m", "09:36"), ("confirm_5m", "09:40")]
    assert all(e["level"] == line[e["bar_t"]] for e in ev)
    blind = read(build(raw_day(VW_HELD, vol=0.0)), stored=on_file)                  # no VWAP now: not read, not guessed
    _unavailable(blind, ("vwap",), "no_vwap")


def test_a_reclaim_on_file_keeps_its_time_and_its_invalidation_level():
    on_file = keep(of(read(build(raw_day(HELD), now="09:36:00")), "ema9"))
    on_file["ema9"]["reclaim_1m"]["inval_level"] = 100.3        # not what the bars say: what is on file is used
    ev = of(read(build(raw_day(HELD)), stored=on_file), "ema9")
    assert brief(ev) == [("confirm_5m", "09:40"), ("invalidated", "09:36")]
    assert {e["inval_level"] for e in ev} == {100.3}


def test_NEGATIVE_a_5m_verdict_on_file_is_never_joined_by_its_opposite():
    on_file = keep(of(read(build(raw_day(HELD))), "ema9"))
    revised = HELD[:9] + [99.9, 99.9]                           # the same 5-minute bar, revised to close under
    assert of(read(build(raw_day(revised)), stored=on_file), "ema9") == []


def test_a_breach_whose_write_failed_is_offered_again_and_only_if_it_is_the_reclaims_own():
    F = build(raw_day(HELD))
    on_file = keep(of(read(F), "ema9"))
    lost = on_file["ema9"].pop("breach")
    assert of(read(F, level=100.4, stored=on_file), "ema9") == [lost]               # still at the level on file
    on_file["ema9"]["reclaim_1m"]["breach_t"] = T("09:34")
    assert of(read(F, stored=on_file), "ema9") == []


# ── the daily stage ──────────────────────────────────────────────────────────────────────────────────────────────
def daily(s1, s2, *, d1=PREV, d2=PREV2, **kw):
    a = ema_read(30.1, 31.0, 32.0, as_of=d1, sides=s1, close=29.8, **kw)
    return U.daily_under(a, ema_read(as_of=d2, sides=s2), PREV, PREV2, CLOSE)


@pytest.mark.parametrize("before", ["above", "at"])
def test_a_new_daily_close_under(before):
    got = daily(("below", "above", "at"), (before, "above", "above"))
    assert got["why"] is None and got["sides"] == {"9": "below", "21": "above", "50": "at"}
    (e,) = got["events"]
    assert list(e) == EVENT_KEYS
    assert e == {"kind": "ema9", "family": "daily_ema", "stage": "daily_close_under", "bar_frame": "1d",
                 "bar_t": f"{PREV} 16:00", "bar_close": 29.8, "level": 30.1, "level_src": "chart_maps.ema_reads",
                 "level_as_of": PREV, "level_moves": False, "breach_t": f"{PREV} 16:00", "reclaim_t": None,
                 "inval_level": None, "inval_src": None}


def test_the_daily_bar_is_stamped_at_that_days_own_close():
    e = ema_read(as_of=HALF, sides=("below",) * 3)
    got = U.daily_under(e, ema_read(as_of=HALF_PREV), HALF, HALF_PREV, time(13, 0))
    assert [(x["kind"], x["bar_t"]) for x in got["events"]] == [(k, f"{HALF} 13:00") for k in EMA3]


@pytest.mark.parametrize("s1,s2", [("below", "below"), ("above", "below"), ("at", "above"), ("above", "above"),
                                   ("below", "unknown"), ("unknown", "above")])
def test_NEGATIVE_not_a_new_daily_close_under(s1, s2):
    got = daily((s1,) * 3, (s2,) * 3)
    assert got["events"] == [] and got["why"] is None and got["sides"]["9"] == s1


@pytest.mark.parametrize("r1,r2", [
    (None, ema_read(as_of=PREV2)), (ema_read(sides=("below",) * 3), None),
    (ema_read(state="unknown"), ema_read(as_of=PREV2)),
    (ema_read(sides=("below",) * 3), ema_read(as_of=PREV2, state="unknown")),
    (ema_read(as_of=PREV2, sides=("below",) * 3), ema_read(as_of=PREV2)),           # D-1 read is stale
    (ema_read(sides=("below",) * 3), ema_read(as_of=PREV)),                         # D-2 read is of another day
])
def test_NEGATIVE_a_daily_read_that_is_missing_stale_or_of_another_day(r1, r2):
    got = U.daily_under(r1, r2, PREV, PREV2, CLOSE)
    assert got["events"] == [] and got["why"] == "ema_unknown"
    assert (got["sides"] is None) == (not U._read_ok(r1, PREV))


def test_the_daily_stage_and_the_intraday_stages_never_mix():
    got = daily(("below",) * 3, ("above",) * 3)
    assert {e["stage"] for e in got["events"]} == {U.DAILY_STAGE}
    assert not {e["stage"] for e in read(build(raw_day(BROKE)))["events"]} - set(U.STAGES)
    ids = {U.event_id(PREV, "AAA", e["kind"], e["stage"]) for e in got["events"]}
    assert not ids & {U.event_id(PREV, "AAA", k, s) for k in U.KINDS for s in U.STAGES}


# ── agreement with the engines beside it ─────────────────────────────────────────────────────────────────────────
def _random_day(seed: int) -> tuple:
    """41 minutes around 100 in cents, never a close AT 100."""
    rng, px, closes, lows = random.Random(seed), 100.3, [], {}
    for k in range(41):
        px = round(px + rng.choice((-0.23, -0.11, -0.04, 0.04, 0.11, 0.23)), 2)
        closes.append(px + 0.01 if px == 100 else px)
        lows[_add("09:31", k)] = round(closes[-1] - rng.choice((0, 0.05, 0.2)), 2)
    lows["09:31"] = min(lows["09:31"], closes[0])
    return closes, lows


def _flips(rows) -> list:
    """Every (dir, close stamp) `session_vwap.last_cross` reports as the day grows."""
    done, out = [], []
    for r in rows:
        ms = int(datetime.strptime(r.t, "%Y-%m-%d %H:%M").replace(tzinfo=ET).timestamp() * 1000)
        done.append((ms - session_vwap.MINUTE_MS, session_vwap.Minute(c=r.close), r.level))
        x = session_vwap.last_cross(done)
        if x and x["bar_ms"] == ms:
            out.append((x["dir"], r.t))
    return out


def test_two_hundred_random_days_agree_with_the_engines_beside_it():
    seen = {s: 0 for s in U.STAGES}
    for seed in range(200):
        closes, lows = _random_day(seed)
        raw = raw_day(closes, lows=lows)
        F = build(raw)
        got = read(F)
        assert U.levels_of(F, None, None, D, PREV)["orl"]["value"] == indicators.opening_range(raw, 1)["low"]
        for kind in ("ema9", "orl"):
            by = {e["stage"]: e for e in of(got, kind)}
            if "reclaim_1m" in by:
                r = by["reclaim_1m"]
                assert r["inval_level"] == LB.rth_low(F, r["bar_t"])
                assert ("invalidated" in by) == DT._stop_touched_after(F, r["bar_t"], r["inval_level"]), seed
        by = {e["stage"]: e["bar_t"] for e in of(got, "ema9")}
        flips = _flips(U.rows_of(F, {"value": 100.0, "series": None}, CLOSE))
        k = next((i for i, f in enumerate(flips) if f[0] == "down"), None)
        assert by.get("breach") == (flips[k][1] if k is not None else None), seed
        assert by.get("reclaim_1m") == (flips[k + 1][1] if k is not None and k + 1 < len(flips) else None), seed
        for s in by:
            seen[s] += 1
    assert all(seen.values()), seen                             # the 200 days really hold every stage


def test_reading_a_growing_day_gives_the_same_events_as_reading_it_once():
    for seed in range(25):
        closes, lows = _random_day(seed)
        raw, held = raw_day(closes, lows=lows), []
        for m in range(1, 46, 4):
            F = build(raw, now=_add("09:30", m) + ":40")
            held += read(F, stored=keep(held))["events"]
        once = read(build(raw))["events"]
        key = lambda e: (e["kind"], e["stage"])                 # noqa: E731
        assert len({key(e) for e in held}) == len(held)
        assert sorted(held, key=key) == sorted(once, key=key), seed


# ── purity ───────────────────────────────────────────────────────────────────────────────────────────────────────
SRC = Path(U.__file__).read_text(encoding="utf-8")
ALLOWED_IMPORTS = {"__future__.annotations", "datetime.time", "typing.Callable", "typing.NamedTuple", "typing.Optional",
                   "chart_maps.ema_reads", "chart_maps.gajjala.ledger._D", "chart_maps.gajjala.ledger._num",
                   "chart_maps.luk.bars", "chart_maps.luk.constants", "chart_maps.luk.detectors",
                   "chart_maps.luk.shorts"}
IMPURE_CALLS = {"now", "today", "utcnow", "monotonic", "open", "urlopen", "getenv", "_coll", "insert_one", "update_one",
                "reads_for", "frames_for", "load_day", "load_days", "exec", "eval", "__import__", "import_module"}


def impurities(src: str) -> list:
    """Imports off the list, calls that touch a clock / store / network, and any LUK_UNDERCUT_* switch or limit."""
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            out += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            out += [x for x in (f"{n.module}.{a.name}" for a in n.names) if x not in ALLOWED_IMPORTS]
        elif isinstance(n, ast.Call):
            name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            out += [name] if name in IMPURE_CALLS else []
        elif isinstance(n, ast.Attribute) and n.attr.startswith("LUK_UNDERCUT"):
            out.append(n.attr)
    return out


def test_the_module_is_pure():
    assert impurities(SRC) == []


@pytest.mark.parametrize("planted", ["import requests", "from chart_maps.luk import store", "from datetime import datetime",
                                     "x = datetime.now()", "x = LC.LUK_UNDERCUT_ON", "x = LC.LUK_UNDERCUT_REARM",
                                     "x = ER.reads_for(['A'])", "from push import hooks"])
def test_NEGATIVE_the_purity_guard_catches(planted):
    assert impurities(SRC + "\n" + planted + "\n")


def test_the_only_constant_it_reads_is_the_first_candles_length():
    names = {n.attr for n in ast.walk(ast.parse(SRC))
             if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "LC"}
    assert names == {"LUK_ORH_CANDLE_MIN"}


def test_nothing_read_is_changed():
    F, on_file = build(raw_day(HELD)), keep(read(build(raw_day(HELD), now="09:34:30"))["events"])
    before = repr((F.by["1m"].c, F.by["5m"].c, on_file))
    read(F, stored=on_file)
    assert repr((F.by["1m"].c, F.by["5m"].c, on_file)) == before
