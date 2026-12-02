"""🕯 body-close trigger — the 🏁 Track record (spec 2026-12-01 §3.5, WP-D `be-ledger`).

Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".

The grader reads each row's OWN stamp: unstamped → GG's trade math, byte for byte (the walk moved into `_walk` with no
compare changed — the whole legacy ledger suite runs unlisted); stamped `break_on: "body_close"` → GG's own bar-close
entry (the C3 engine): the first CLOSED 5-minute bar whose body is ABOVE the trigger confirms, the fill is the OPEN of
the first 1-minute bar that starts SETTLE after that close AND at / after the alert + SETTLE, inside the fill window.
THE INVARIANT (property test): a filled grade's fill_t is a minute START ≥ bounds["fill_from"] — for every value of
every switch. Runs on the SHIPPED default (body_close); never listed as wick-era. UNMEASURED. SYNTHETIC bars only;
NEGATIVES marked.
"""
from __future__ import annotations

import json
import random
import re
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import audited_exits as AX
from chart_maps.gajjala import audited_rules as AUD
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import gg_like_track as GT
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import store as ST
from tests import test_gajjala_audited_exits as TAX
from tests import test_gajjala_ledger as TL

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
D, D2 = date(2026, 12, 2), date(2026, 12, 3)                 # Wed, Thu — two regular sessions
TRIG, STOP = 2.00, 1.80
SAME, NEXT = GC.LEDGER_HORIZONS


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    LG._TODAY_MEMO.clear()
    LG._TODAY_SPLIT.clear()
    yield
    LG._TODAY_MEMO.clear()
    LG._TODAY_SPLIT.clear()


# ── builders (SYNTHETIC) ─────────────────────────────────────────────────────────────────────────────────────────
def et(d, hh, mm, ss=0) -> datetime:
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=ET).astimezone(UTC)


def mins(d, start, ohlc) -> list:
    """Consecutive 1-minute bars from ET (hh, mm): [(t_utc START, o, h, l, c)]."""
    t0 = et(d, *start)
    return [(t0 + timedelta(minutes=i), *map(float, b)) for i, b in enumerate(ohlc)]


def flat(d, start, end, px) -> list:
    return TL.flat(d, start, end, px)


def path(*parts) -> list:
    return LG._merge(*parts)


def row(at, *, trigger=TRIG, stop=STOP, stamped=True, entry_bar_t=None, day=D, **extra) -> dict:
    """A grader row (the alert_of keys the grade reads)."""
    out = {"date": day.isoformat(), "at_utc": at, "trigger": trigger, "stop": stop,
           "plan": LG.plan_of(trigger, stop)[0], "r": LG.plan_of(trigger, stop)[1], "price_at_alert": None}
    if stamped:
        out[BR.STAMP_KEY] = BR.BODY
    if entry_bar_t is not None:
        out["entry_bar_t"] = entry_bar_t
        out["frame"] = "5m"
    out.update(extra)
    return out


def bounds(r) -> dict:
    return LG.session_bounds(r["date"], r["at_utc"])


def unstamped(g: dict) -> dict:
    return {k: v for k, v in g.items() if k not in (BR.STAMP_KEY, "r")}


# The A+ scenario: the 10:00–10:04 ET bar CLOSES 2.05 above the trigger 2.00 (labelled 10:05); the ring ~70 s later;
# the first minute ≥ fill_from (10:07) opens 1.98 — UNDER the trigger (C3: "may enter below the trigger").
APLUS_AT = et(D, 10, 6, 10)


def aplus_bars(open_1007=1.98) -> list:
    return path(flat(D, (9, 30), (9, 59), 1.95),
                mins(D, (10, 0), [(1.96, 2.02, 1.95, 2.00), (2.00, 2.04, 1.99, 2.03), (2.03, 2.06, 2.02, 2.04),
                                  (2.04, 2.06, 2.03, 2.05), (2.05, 2.07, 2.04, 2.05),
                                  (2.05, 2.06, 2.04, 2.05), (2.05, 2.06, 2.04, 2.04),
                                  (open_1007, 2.00, 1.97, 1.99)]),
                mins(D, (10, 8), [(1.99 + i * 0.01, 2.00 + i * 0.01, 1.98 + i * 0.01, 2.00 + i * 0.01)
                                  for i in range(25)]),
                flat(D, (10, 33), (15, 59), 2.10))


def aplus_row(**kw) -> dict:
    return row(APLUS_AT, entry_bar_t=f"{D.isoformat()} 10:05", **kw)


# The 🧠 scenario: rang 10:01:10. 10:00–10:04 the 10:03 minute HIGH 2.10 over the trigger, the bar CLOSES 1.95 (a wick);
# 10:05–10:09 closes EXACTLY 2.00; 10:10–10:14 closes 2.03 → confirms; entry minute = 10:16 (≥ 10:15 + SETTLE).
POT_AT = et(D, 10, 1, 10)


def pot_bars(low_1012=1.95, close_1014=2.03, day=D) -> list:
    return path(flat(day, (9, 30), (9, 59), 1.90),
                mins(day, (10, 0), [(1.90, 1.95, 1.89, 1.94), (1.94, 1.96, 1.93, 1.95), (1.95, 1.96, 1.94, 1.95),
                                    (1.95, 2.10, 1.93, 1.96), (1.96, 1.97, 1.94, 1.95)]),
                mins(day, (10, 5), [(1.95, 1.99, 1.95, 1.98)] * 4 + [(1.98, 2.01, 1.97, 2.00)]),
                mins(day, (10, 10), [(2.00, 2.02, 1.99, 2.01), (2.01, 2.02, 2.00, 2.01),
                                     (2.01, 2.02, low_1012, 2.01), (2.01, 2.03, 2.00, 2.02),
                                     (2.02, 2.04, 2.01, close_1014)]),
                mins(day, (10, 15), [(2.03, 2.04, 2.02, 2.03), (2.04, 2.05, 2.03, 2.04)]),
                mins(day, (10, 17), [(2.04 + i * 0.01, 2.05 + i * 0.01, 2.03 + i * 0.01, 2.05 + i * 0.01)
                                     for i in range(40)]),
                flat(day, (10, 57), (15, 59), 2.30))


# ── the shared lines: an unstamped row is GG's trade math, byte for byte ───────────────────────────────────────────
def _legacy_grade(alert, bars_1m, bounds_, horizon, *, r_mult=None):
    """A VERBATIM copy of ledger.grade as it stood before 2026-12-01 (tip 95202547) — the byte reference."""
    _D, ET_, ONE_MIN, PLANS = LG._D, LG.ET, LG.ONE_MIN, LG.PLANS
    out = LG._blank(horizon)
    if not isinstance((alert or {}).get("at_utc"), datetime) or not bounds_:
        return dict(out, entry="no_time", reason="no_time")
    plan = alert.get("plan") or LG.plan_of(alert.get("trigger"), alert.get("stop"))[0]
    if plan != PLANS[0]:
        return dict(out, entry=plan, reason=plan)
    same = horizon == GC.LEDGER_HORIZONS[0]
    end = bounds_["same_end"] if same else bounds_["next_end"]
    out["end_t"] = LG._iso_t(end)
    out["end_date"] = (bounds_["same_date"] if same else bounds_["next_date"]).isoformat()
    elig = [b for b in bars_1m or [] if bounds_["fill_from"] <= b[0] < end]
    out["bars_n"] = len(elig)
    out["through_t"] = LG._iso_t(elig[-1][0] + ONE_MIN) if elig else None
    trig, stop = _D(alert["trigger"]), _D(alert["stop"])
    windows: dict = {}

    def fill_ok(t):
        e = t.astimezone(ET_)
        day = e.date()
        if day not in windows:
            windows[day] = LG.fill_window(day)
        lo, hi = windows[day]
        return lo <= e.time() < hi

    i0 = next((i for i, b in enumerate(elig) if _D(b[2]) >= trig and fill_ok(b[0])), None)
    if i0 is None:
        return dict(out, entry="no_entry", reason="no_entry")
    fill = max(trig, _D(elig[i0][1]))
    target = fill + _D(GC.LEDGER_R_MULT if r_mult is None else r_mult) * (trig - stop)
    exit_i, outcome, reason = None, None, None
    for i in range(i0, len(elig)):
        _t, _o, h, lo, _c = elig[i]
        if _D(lo) <= stop:
            exit_i, outcome, reason = i, "loss", ("stop_fill_minute" if i == i0 else "stop")
            break
        if i > i0 and _D(h) >= target:
            exit_i, outcome, reason = i, "win", "target"
            break
    if outcome is None:
        outcome, reason = ("open" if same else "flat"), "horizon_end"

    def pct(x):
        return round(float((x - fill) / fill * 100), 2)

    best = max(_D(b[2]) for b in elig[i0:])
    best_x = max(_D(b[2]) for b in elig[i0:(exit_i if exit_i is not None else len(elig) - 1) + 1])
    return dict(out, entry="filled", fill_px=float(fill), fill_t=LG._iso_t(elig[i0][0]), outcome=outcome,
                target_px=float(target), exit_t=LG._iso_t(elig[exit_i][0]) if exit_i is not None else None,
                reason=reason, best_pct=pct(best), best_to_exit_pct=pct(best_x), close_pct=pct(_D(elig[-1][4])))


def _dump(g) -> str:
    return json.dumps(g, sort_keys=True)


def test_NEGATIVE_an_unstamped_row_grades_byte_identical_on_the_real_xlab_tape_in_both_modes():
    bars = TL.xlab_bars()
    for at, trig, stop in ((TL.HF_AT, 1.81, 1.70), (TL.VCP_AT, 1.85, 1.75)):
        r = row(LG._parse_at(at), trigger=trig, stop=stop, stamped=False, day=TL.D16)
        b = bounds(r)
        for h in GC.LEDGER_HORIZONS:
            for mult in (None, 2.0, 3.0):
                want = _dump(_legacy_grade(r, bars, b, h, r_mult=mult))
                for m in GC.BREAK_MODES:
                    with BR.using(m):
                        assert _dump(LG.grade(r, bars, b, h, r_mult=mult)) == want


def test_NEGATIVE_unstamped_rows_grade_byte_identical_on_seeded_random_tapes():
    rng = random.Random(20261201)
    n_filled = 0
    for _ in range(60):
        bars, at = _random_day(rng)
        for st in (False, None, "wick", "junk"):
            r = row(at, stamped=False) if st is False else row(at, stamped=False, **{BR.STAMP_KEY: st})
            b = bounds(r)
            for h in GC.LEDGER_HORIZONS:
                g = LG.grade(r, bars, b, h)
                assert _dump(g) == _dump(_legacy_grade(r, bars, b, h))
                assert BR.STAMP_KEY not in g and "r" not in g                   # NEGATIVE: no new key
                n_filled += g["entry"] == "filled"
    assert n_filled > 50                                                         # the comparison is not vacuous


# ── THE INVARIANT [C3] ─────────────────────────────────────────────────────────────────────────────────────────────
def _random_day(rng, day=D):
    """SYNTHETIC: a random walk around the trigger, 09:30 ET → 16:59 ET of `day` and 04:00 → 15:59 ET of D2; an alert
    clock anywhere from 09:31 to 16:30 ET."""
    out, px = [], TRIG + rng.uniform(-0.15, 0.05)
    for d, (h0, m0), n in ((day, (9, 30), 450), (D2, (4, 0), 720)):
        t = et(d, h0, m0)
        for i in range(n):
            o = px
            c = max(0.5, o + rng.gauss(0, 0.02))
            hi = max(o, c) + abs(rng.gauss(0, 0.015))
            lo = max(0.4, min(o, c) - abs(rng.gauss(0, 0.015)))
            out.append((t + timedelta(minutes=i), round(o, 4), round(hi, 4), round(lo, 4), round(c, 4)))
            px = c
    at = et(day, 9, 31) + timedelta(seconds=rng.randint(0, 419 * 60))
    return out, at


def _rows_for_invariant(at):
    label = BR.buckets([(at - timedelta(minutes=1), 0, 0, 0, 0)])[0][0]          # the bucket the ring minute sits in
    entry = (label if label <= at else label - timedelta(minutes=GC.BREAK_FRAME_MIN)).astimezone(ET)
    return {"potential": row(at), "aplus": row(at, entry_bar_t=entry.strftime("%Y-%m-%d %H:%M")),
            "vol_dried": row(at, setup="vol_dried")}


@pytest.mark.parametrize("entry_px", GC.BREAK_ENTRY_PXS)
@pytest.mark.parametrize("body", GC.BREAK_BODIES)
@pytest.mark.parametrize("under", GC.BREAK_BAR_UNDER_STOPS)
def test_INVARIANT_a_stamped_fill_is_a_minute_start_at_or_after_alert_plus_settle(monkeypatch, entry_px, body, under):
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", entry_px)
    monkeypatch.setattr(GC, "BREAK_BODY", body)
    monkeypatch.setattr(GC, "BREAK_BAR_UNDER_STOP", under)
    rng = random.Random(f"{entry_px}|{body}|{under}")
    filled = 0
    for _ in range(25):
        bars, at = _random_day(rng)
        starts = {b[0] for b in bars}
        for kind, r in _rows_for_invariant(at).items():
            b = bounds(r)
            for h in GC.LEDGER_HORIZONS:
                g = LG.grade(r, bars, b, h)
                assert g[BR.STAMP_KEY] == BR.BODY
                if g["entry"] != "filled":
                    assert g["reason"] in LG.BODY_REASONS and g["r"] is None
                    continue
                filled += 1
                ft = LG._parse_at(g["fill_t"])
                assert ft in starts and ft.second == 0 and ft >= b["fill_from"], (kind, h, g)
                if kind == "aplus":                                 # NEGATIVE: never at its own entry bar's label
                    assert ft > LG._from_label(r) + LG.SETTLE
                lo, hi = LG.fill_window(ft.astimezone(ET).date())
                assert lo <= ft.astimezone(ET).time() < hi
                assert g["r"] is not None and g["r"] > 0
    assert filled > 20                                              # the property is not vacuous


# ── a stamped A+ row, next_open ────────────────────────────────────────────────────────────────────────────────────
def test_stamped_aplus_fills_at_the_open_of_the_first_minute_after_alert_plus_settle_even_under_the_trigger():
    r = aplus_row()
    g = LG.grade(r, aplus_bars(), bounds(r), SAME)
    assert g["entry"] == "filled" and g["fill_t"] == et(D, 10, 7).isoformat()
    assert g["fill_px"] == 1.98 and g["r"] == pytest.approx(0.18)                  # under the trigger: still a fill
    assert g["target_px"] == pytest.approx(1.98 + 0.18) and g[BR.STAMP_KEY] == BR.BODY
    assert (g["outcome"], g["reason"]) == ("win", "target")
    assert LG._parse_at(g["fill_t"]) >= bounds(r)["fill_from"]
    legacy = LG.grade(dict(r, **{BR.STAMP_KEY: None}), aplus_bars(), bounds(r), SAME)
    assert legacy["fill_px"] == 2.00 and legacy["target_px"] == pytest.approx(2.20)   # the wick math differs


@pytest.mark.parametrize("op", [1.80, 1.79])
def test_NEGATIVE_stamped_aplus_whose_next_open_is_at_or_under_the_stop_is_no_entry_under_stop(op):
    r = aplus_row()
    g = LG.grade(r, aplus_bars(open_1007=op), bounds(r), SAME)
    assert (g["entry"], g["reason"], g["fill_t"], g["r"]) == ("no_entry", "under_stop", None, None)


def test_NEGATIVE_the_ring_price_is_never_read():
    r = aplus_row()
    base = LG.grade(r, aplus_bars(), bounds(r), SAME)
    for px in (None, 0.01, 99.0, 2.05):
        assert LG.grade(dict(r, price_at_alert=px, price=px), aplus_bars(), bounds(r), SAME) == base


def test_NEGATIVE_a_stamped_aplus_never_fills_at_its_entry_bars_close_or_label():
    r = aplus_row()
    g = LG.grade(r, aplus_bars(), bounds(r), SAME)
    assert g["fill_t"] not in (et(D, 10, 5).isoformat(), et(D, 10, 4).isoformat())
    assert LG._parse_at(g["fill_t"]) > APLUS_AT


# ── a stamped 🧠 row ──────────────────────────────────────────────────────────────────────────────────────────────
def test_stamped_potential_confirms_on_the_first_close_above_and_fills_the_open_after_settle():
    r = row(POT_AT)
    g = LG.grade(r, pot_bars(), bounds(r), SAME)
    assert g["entry"] == "filled" and g["fill_t"] == et(D, 10, 16).isoformat()
    assert g["fill_px"] == 2.04 and g["r"] == pytest.approx(0.24)
    wick = LG.grade(dict(r, **{BR.STAMP_KEY: None}), pot_bars(), bounds(r), SAME)
    assert wick["fill_t"] == et(D, 10, 3).isoformat() and wick["fill_px"] == 2.00   # the wick math: the wick minute


def test_NEGATIVE_a_minute_high_over_the_trigger_with_the_5_minute_close_under_is_no_entry():
    r = row(POT_AT)
    bars = [b for b in pot_bars() if b[0] < et(D, 10, 5)]                # only the wick bar (and its close, 1.95)
    bars += flat(D, (10, 5), (15, 59), 1.95)
    g = LG.grade(r, bars, bounds(r), SAME)
    assert (g["entry"], g["reason"]) == ("no_entry", "no_entry")
    assert LG.grade(dict(r, **{BR.STAMP_KEY: None}), bars, bounds(r), SAME)["entry"] == "filled"


def test_NEGATIVE_a_close_exactly_at_the_trigger_is_no_entry():
    r = row(POT_AT)
    bars = [b for b in pot_bars() if b[0] < et(D, 10, 10)] + flat(D, (10, 10), (15, 59), TRIG)
    g = LG.grade(r, bars, bounds(r), SAME)
    assert (g["entry"], g["reason"]) == ("no_entry", "no_entry")


def test_NEGATIVE_the_confirming_bar_under_the_stop_is_no_entry_stop_before_break_and_terminal():
    r = row(POT_AT)
    g = LG.grade(r, pot_bars(low_1012=1.79), bounds(r), SAME)
    assert (g["entry"], g["reason"]) == ("no_entry", "stop_before_break")
    g_eq = LG.grade(r, pot_bars(low_1012=1.80), bounds(r), SAME)              # strict: a low AT the stop is not under
    assert g_eq["entry"] == "filled"


def test_the_under_stop_switch_valid_lets_that_bar_confirm(monkeypatch):
    monkeypatch.setattr(GC, "BREAK_BAR_UNDER_STOP", "valid")
    r = row(POT_AT)
    g = LG.grade(r, pot_bars(low_1012=1.79), bounds(r), SAME)
    assert g["entry"] == "filled" and g["fill_t"] == et(D, 10, 16).isoformat()


def test_NEGATIVE_a_partial_last_bucket_never_confirms_bar_list_ending_mid_bucket():
    r = row(POT_AT)
    bars = [b for b in pot_bars() if b[0] <= et(D, 10, 13)]              # 10:10–10:14 bar not closed yet
    bars[-1] = (bars[-1][0], 2.02, 2.06, 2.01, 2.05)                     # its close so far is above
    g = LG.grade(r, bars, bounds(r), SAME)
    assert (g["entry"], g["reason"]) == ("no_entry", "no_entry")


def test_NEGATIVE_a_partial_last_bucket_never_confirms_under_the_today_read_cut():
    r = row(POT_AT)
    bars = [b for b in pot_bars() if b[0] <= et(D, 10, 20)]
    cut = dict(bounds(r), same_end=et(D, 10, 14))                       # today_read's boundary: through 10:14 only
    closed = [b for b in bars if b[0] + LG.ONE_MIN <= et(D, 10, 14)]
    assert LG.grade(r, closed, cut, SAME)["entry"] == "no_entry"
    assert LG.grade(r, bars, cut, SAME)["entry"] == "no_entry"           # even handed later minutes, the cut holds


def test_today_read_grades_a_stamped_row_on_closed_bars_only():
    d = TL.D16
    doc = TL.pot_doc("AAA", "bull_flag", d, TL.et(d, 10, 1, 10), TRIG, STOP, push_extra={BR.STAMP_KEY: BR.BODY})
    st = TL.store_with([doc])
    bars = pot_bars(day=d)
    now = TL.et(d, 10, 15, 20)                                            # 10:14 minute closed; 10:15 bar not settled
    out = LG.today_read(now, span="today", store=st, load_frames=lambda s, dd: (bars, False))
    g = out["grades"][LG.ledger_id(d.isoformat(), "AAA", "bull_flag", "potential")]
    assert g[BR.STAMP_KEY] == BR.BODY and g["entry"] == "no_entry"      # NEGATIVE: the confirming bar has no entry minute yet
    LG._TODAY_MEMO.clear()
    out = LG.today_read(TL.et(d, 10, 30), span="today", store=st, load_frames=lambda s, dd: (bars, False))
    g = out["grades"][LG.ledger_id(d.isoformat(), "AAA", "bull_flag", "potential")]
    assert g["entry"] == "filled" and g["fill_t"] == TL.et(d, 10, 16).isoformat()


def test_NEGATIVE_a_confirming_close_whose_entry_minute_is_1600_never_fills_that_day():
    r = row(et(D, 15, 40))
    bars = path(flat(D, (9, 30), (15, 54), 1.95), mins(D, (15, 55), [(1.95, 2.10, 1.95, 2.08)] * 5),
                flat(D, (16, 0), (16, 30), 2.08), flat(D2, (9, 30), (15, 59), 1.95))
    g = LG.grade(r, bars, bounds(r), SAME)
    assert (g["entry"], g["reason"]) == ("no_entry", "no_entry")
    n = LG.grade(r, bars, bounds(r), NEXT)
    assert n["entry"] == "no_entry"                                     # NEGATIVE: D2 never closed above either


def test_after_hours_aplus_fills_only_after_a_confirming_close_inside_the_next_sessions_window():
    at = et(D, 16, 21, 5)
    r = row(at, entry_bar_t=f"{D.isoformat()} 16:20")
    bars = path(flat(D, (9, 30), (16, 14), 1.95), mins(D, (16, 15), [(1.99, 2.10, 1.99, 2.08)] * 5),
                flat(D, (16, 20), (19, 59), 2.08), flat(D2, (4, 0), (9, 44), 2.06),
                mins(D2, (9, 45), [(2.07, 2.09, 2.05, 2.08)]), flat(D2, (9, 46), (15, 59), 2.09))
    b = bounds(r)
    assert b["same_date"] == D2
    g = LG.grade(r, bars, b, SAME)
    assert g["entry"] == "filled" and g["fill_t"] == et(D2, 9, 46).isoformat()   # the 09:45 bar → entry minute 09:46
    assert g["fill_px"] == 2.09 and g["r"] == pytest.approx(0.29)


def test_NEGATIVE_an_entry_bar_after_the_alert_is_never_its_from_label():
    r = row(et(D, 10, 6, 10), entry_bar_t=f"{D.isoformat()} 10:30")
    assert LG._from_label(r) == et(D, 10, 6, 10)
    assert LG._from_label(row(et(D, 10, 6, 10))) == et(D, 10, 6, 10)
    assert LG._from_label(aplus_row()) == et(D, 10, 5)


# ── BREAK_ENTRY_PX = "trigger" (flip) ──────────────────────────────────────────────────────────────────────────────
def test_trigger_model_a_stamped_aplus_whose_own_bar_confirms_grades_exactly_as_unstamped(monkeypatch):
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", "trigger")
    r = aplus_row()
    g = LG.grade(r, aplus_bars(), bounds(r), SAME)
    u = LG.grade(dict(r, **{BR.STAMP_KEY: None}), aplus_bars(), bounds(r), SAME)
    assert unstamped(g) == u and g["r"] == pytest.approx(TRIG - STOP) and g[BR.STAMP_KEY] == BR.BODY


def test_trigger_model_a_potential_fills_at_max_trigger_open_only_after_its_confirming_close(monkeypatch):
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", "trigger")
    r = row(POT_AT)
    g = LG.grade(r, pot_bars(), bounds(r), SAME)
    assert g["fill_t"] == et(D, 10, 16).isoformat() and g["fill_px"] == 2.04   # open 2.04 > trigger
    assert g["r"] == pytest.approx(TRIG - STOP) and g["target_px"] == pytest.approx(2.04 + 0.20)
    assert LG._parse_at(g["fill_t"]) > et(D, 10, 15)                       # NEGATIVE: never the 10:01 wick minute


def test_an_unknown_entry_model_falls_back_to_next_open(monkeypatch):
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", "close")                      # removed in rev 2 — never a model
    r = aplus_row()
    assert LG.grade(r, aplus_bars(), bounds(r), SAME)["fill_px"] == 1.98


def test_body_top_lets_a_red_bar_opening_above_confirm(monkeypatch):
    r = row(POT_AT)
    bars = path(flat(D, (9, 30), (10, 4), 1.90), mins(D, (10, 5), [(2.05, 2.06, 1.96, 1.97)] + [(1.97, 1.98, 1.96, 1.97)] * 4),
                flat(D, (10, 10), (15, 59), 1.97))
    assert LG.grade(r, bars, bounds(r), SAME)["entry"] == "no_entry"       # NEGATIVE: close-under red bar
    monkeypatch.setattr(GC, "BREAK_BODY", "body_top")
    g = LG.grade(r, bars, bounds(r), SAME)
    assert g["entry"] == "filled" and g["fill_t"] == et(D, 10, 11).isoformat()


def test_the_grader_compare_equals_the_break_rule_predicate():
    rng = random.Random(7)
    for _ in range(3000):
        o, c, lvl = (round(rng.uniform(1.8, 2.2), rng.choice((2, 3, 4))) for _ in range(3))
        for body in GC.BREAK_BODIES:
            GC_body = GC.BREAK_BODY
            try:
                GC.BREAK_BODY = body
                assert (LG._D(BR.body_px(o, c)) > LG._D(lvl)) == BR.over(o, max(o, c), c, lvl, mode=BR.BODY)
            finally:
                GC.BREAK_BODY = GC_body
    assert BR.over(1.85 + 0.10, 2.0, 1.85 + 0.10, 1.95, mode=BR.BODY) == (LG._D(1.85 + 0.10) > LG._D(1.95))


# ── r_mult, r, loss_facts, fill_facts ──────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("model", GC.BREAK_ENTRY_PXS)
def test_r_mult_is_honoured_on_both_models(monkeypatch, model):
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", model)
    r = aplus_row()
    one = LG.grade(r, aplus_bars(), bounds(r), SAME)
    two = LG.grade(r, aplus_bars(), bounds(r), SAME, r_mult=2.0)
    assert two["target_px"] == pytest.approx(two["fill_px"] + 2 * two["r"])
    assert one["target_px"] == pytest.approx(one["fill_px"] + GC.LEDGER_R_MULT * one["r"])
    assert set(one) == set(two) == set(LG._blank(SAME)) | {BR.STAMP_KEY, "r"}


def test_loss_facts_reads_the_grades_own_r_and_fill_facts_is_never_negative():
    r = aplus_row()
    bars = path([b for b in aplus_bars() if b[0] < et(D, 10, 16)], mins(D, (10, 16), [(2.06, 2.10, 2.05, 2.06), (2.06, 2.06, 1.75, 1.76)]),
                flat(D, (10, 18), (15, 59), 1.76))
    g = LG.grade(r, bars, bounds(r), SAME)
    assert g["outcome"] == "loss" and g["r"] == pytest.approx(0.18)
    lf = LG.loss_facts(r, g)
    want = float(LG._D(g["best_to_exit_pct"]) / 100 * LG._D(g["fill_px"]) / LG._D(g["r"]))
    assert lf["best_r"] == pytest.approx(want)
    assert lf["best_r"] != pytest.approx(float(LG._D(g["best_to_exit_pct"]) / 100 * LG._D(g["fill_px"]) / LG._D(0.2)))
    ff = LG.fill_facts(r, g)
    assert ff["fill_after_min"] >= 0
    u = LG.grade(dict(r, **{BR.STAMP_KEY: None}), bars, bounds(r), SAME)
    assert "r" not in u and LG.loss_facts(r, u)["best_r"] == pytest.approx(               # NEGATIVE: row r
        float(LG._D(u["best_to_exit_pct"]) / 100 * LG._D(u["fill_px"]) / LG._D(r["r"])))


# ── alert_of / _alert_block ────────────────────────────────────────────────────────────────────────────────────────
def test_alert_of_copies_the_stamp_only_from_a_stamped_push():
    d = TL.D16
    doc = TL.pot_doc("AAA", "bull_flag", d, TL.et(d, 10, 1), TRIG, STOP, push_extra={BR.STAMP_KEY: BR.BODY})
    r = LG.alert_of(doc, "potential")
    assert r[BR.STAMP_KEY] == BR.BODY and BR.CLOSE_KEY not in r and "entry_bar_t" not in r
    assert LG._alert_block(r)[BR.STAMP_KEY] == BR.BODY
    plain = LG.alert_of(TL.pot_doc("AAA", "bull_flag", d, TL.et(d, 10, 1), TRIG, STOP), "potential")
    assert BR.STAMP_KEY not in plain and BR.STAMP_KEY not in LG._alert_block(plain)          # NEGATIVE
    doc_level = dict(TL.pot_doc("AAA", "bull_flag", d, TL.et(d, 10, 1), TRIG, STOP), **{BR.STAMP_KEY: BR.BODY})
    assert BR.STAMP_KEY not in LG.alert_of(doc_level, "potential")       # NEGATIVE: a 🧠 stamp is read from push only
    wick = TL.pot_doc("AAA", "bull_flag", d, TL.et(d, 10, 1), TRIG, STOP, push_extra={BR.STAMP_KEY: BR.WICK})
    assert BR.STAMP_KEY not in LG.alert_of(wick, "potential")            # NEGATIVE: "wick" is not a stamp
    no_push = {k: v for k, v in doc.items() if k != "push"}
    assert LG.alert_of(no_push, "potential") is None                     # NEGATIVE: not a row at all


def test_alert_of_a_stamped_aplus_claim_carries_the_stamp_entry_bar_and_frame():
    d = TL.D16
    claim = dict(TL.aplus_doc("AAA", "bull_flag", d, TL.et(d, 10, 6, 10), TRIG, STOP, state="pushed"),
                 **{BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: 2.05, "entry_bar_t": "2026-10-16 10:05", "frame": "5m"})
    r = LG.alert_of(claim, "aplus")
    assert (r[BR.STAMP_KEY], r[BR.CLOSE_KEY], r["entry_bar_t"], r["frame"]) == (BR.BODY, 2.05, "2026-10-16 10:05", "5m")
    blk = LG._alert_block(r)
    assert (blk[BR.STAMP_KEY], blk[BR.CLOSE_KEY], blk["entry_bar_t"], blk["frame"]) == (BR.BODY, 2.05,
                                                                                         "2026-10-16 10:05", "5m")
    plain = dict(claim)
    plain.pop(BR.STAMP_KEY)
    p = LG.alert_of(plain, "aplus")
    assert not {BR.STAMP_KEY, BR.CLOSE_KEY, "entry_bar_t", "frame"} & set(p)                  # NEGATIVE
    assert not {BR.STAMP_KEY, BR.CLOSE_KEY, "entry_bar_t", "frame"} & set(LG._alert_block(p))


# ── the ledger cells ──────────────────────────────────────────────────────────────────────────────────────────────
def test_cell_words_of_a_stamped_no_entry_by_reason():
    r = row(POT_AT)
    now = et(D2, 21, 0)
    lo, hi = GC.LEDGER_FILL_FROM_ET.strftime("%H:%M"), GC.LEDGER_FILL_TO_ET.strftime("%H:%M")
    for why, want in (("no_entry", BR.word("cell_no_entry", n=GC.BREAK_FRAME_MIN, lo=lo, hi=hi)),
                      ("stop_before_break", BR.word("cell_stop_first")), ("under_stop", BR.word("cell_under_stop"))):
        g = dict(LG._blank(SAME), entry="no_entry", reason=why, **{BR.STAMP_KEY: BR.BODY})
        c = LG._cell(r, SAME, g, False, now, D2, False)
        assert (c["state"], c["text"], c["sub_text"]) == ("no_entry", "no entry", want)
    g = dict(LG._blank(SAME), entry="no_entry", reason="no_entry")
    assert LG._cell(r, SAME, g, False, now, D2, False)["sub_text"] == (
        f"the trigger never traded {lo}–{hi} ET after the alert")                             # NEGATIVE: unstamped


# ── audited_exits [C2] ────────────────────────────────────────────────────────────────────────────────────────────
def _frame(day, closes):
    return SimpleNamespace(t=[f"{day.isoformat()} {hm}" for hm, _c, _e in closes], c=[c for _h, c, _e in closes],
                           ema21=[e for _h, _c, e in closes], today=range(len(closes)))


def test_t5_a_stamped_row_uses_the_grades_own_r():
    r = aplus_row()
    g = LG.grade(r, aplus_bars(), bounds(r), SAME)
    t5 = AX.t5_grade(r, aplus_bars(), bounds(r), _frame(D, [("10:15", 2.10, 2.0), ("10:20", 2.08, 2.09)]))
    assert t5["fill_t"] == g["fill_t"] and t5["fill_px"] == 1.98
    assert (t5["outcome"], t5["reason"]) == ("win", "ema21_close")
    assert t5["r"] == pytest.approx((2.08 - 1.98) / 0.18)                    # the grade's R, never trigger − stop


def test_NEGATIVE_t5_with_a_fill_not_in_the_walk_writes_a_column_never_raises(monkeypatch):
    label = et(D, 10, 5)
    r = aplus_row()
    fake = dict(LG._blank(SAME), entry=LG.ENTRIES[0], fill_px=2.05, fill_t=LG._iso_t(label), outcome="open",
                reason="horizon_end", **{BR.STAMP_KEY: BR.BODY, "r": 0.25})
    monkeypatch.setattr(LG, "grade", lambda *a, **k: dict(fake))
    out = AX.t5_grade(r, aplus_bars(), bounds(r), _frame(D, []))
    assert out["entry"] is None and out["reason"] == AX.FILL_NOT_IN_WALK and out["version"] == AX.EXITS_VERSION


def test_NEGATIVE_t5_on_an_unstamped_row_keeps_trigger_minus_stop():
    r = aplus_row(stamped=False)
    t5 = AX.t5_grade(r, aplus_bars(), bounds(r), _frame(D, [("10:15", 2.10, 2.0), ("10:20", 2.08, 2.09)]))
    assert t5["fill_px"] == 2.00 and t5["r"] == pytest.approx((2.08 - 2.00) / (TRIG - STOP))


def test_grade_exits_writes_both_columns_for_a_stamped_audited_row():
    claim = dict(TAX._claim("AAA", "intraday_vcp"), **{BR.STAMP_KEY: BR.BODY})
    gga, _shared = TAX.gga_store(alerts=[claim])
    out = AX.grade_exits(gga, TAX.NIGHT, load_df=TAX.Loads(), warm=TAX.warm_all)
    assert (out["written"], out["faulted"]) == (1, 0)
    doc = gga.coll(ST.EXITS).docs[TAX._lid("AAA")]
    assert set(AUD.EXIT_COLS) <= set(doc) and doc["alert"][BR.STAMP_KEY] == BR.BODY
    t3 = doc[AUD.EXIT_COLS[0]]
    assert t3[BR.STAMP_KEY] == BR.BODY and t3["fill_t"] == TAX.et(10, 46).isoformat()
    assert t3["target_px"] == pytest.approx(t3["fill_px"] + t3["r_mult"] * (t3["fill_px"] - TAX.STOP))
    t5 = doc[AUD.EXIT_COLS[-1]]
    assert t5["fill_t"] == t3["fill_t"] and t5["entry"] == LG.ENTRIES[0]
    plain_gga, _ = TAX.gga_store(alerts=[TAX._claim("AAA", "intraday_vcp")])
    AX.grade_exits(plain_gga, TAX.NIGHT, load_df=TAX.Loads(), warm=TAX.warm_all)
    p = plain_gga.coll(ST.EXITS).docs[TAX._lid("AAA")]
    assert BR.STAMP_KEY not in p["alert"] and BR.STAMP_KEY not in p[AUD.EXIT_COLS[0]]       # NEGATIVE
    assert p[AUD.EXIT_COLS[0]]["fill_t"] == TAX.et(10, 42).isoformat()


# ── gg_like_track._exit_of ────────────────────────────────────────────────────────────────────────────────────────
def test_exit_of_reads_the_stamped_grades_r_and_the_rows_r_otherwise():
    r = {"plan": LG.PLANS[0], "thin": False, "r": 0.20, "stop": STOP}
    same = dict(LG._blank(SAME), entry=LG.ENTRIES[0], fill_px=1.98, outcome="win", target_px=2.16, reason="target")
    assert GT._exit_of(r, dict(same, **{BR.STAMP_KEY: BR.BODY, "r": 0.18})) == (1.98, 2.16, 0.18)
    assert GT._exit_of(r, same) == (1.98, 2.16, 0.20)                                      # NEGATIVE: unstamped
    assert GT.r_gross(r, dict(same, **{BR.STAMP_KEY: BR.BODY, "r": 0.18})) == pytest.approx(1.0)


# ── the served words: rule_text + track_mix [C10] ──────────────────────────────────────────────────────────────────
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def test_rule_text_gains_the_track_line_only_when_the_rule_is_live():
    with BR.using(BR.WICK):
        wick = LG.rule_text()
    assert wick.endswith(" " + LG.DUP_RULE_TEXT) and BR.track_line() not in wick          # NEGATIVE
    body = LG.rule_text()
    assert body == wick + " " + BR.track_line()
    line = BR.track_line()
    assert "UNMEASURED" in line and not DATE_RE.search(line) and GC.BREAK_ASK in line
    assert BR.word("track_next_open", settle=GC.BAR_SETTLE_SEC, lo=GC.LEDGER_FILL_FROM_ET.strftime("%H:%M"),
                   hi=GC.LEDGER_FILL_TO_ET.strftime("%H:%M")) in body


def test_rule_text_names_the_live_fill_model(monkeypatch):
    monkeypatch.setattr(GC, "BREAK_ENTRY_PX", "trigger")
    assert BR.word("track_trigger") in LG.rule_text() and "open of the first 1-minute bar" not in LG.rule_text()


def _mixed_store(stamped=1):
    d = TL.D15
    docs = [TL.pot_doc(f"S{i}", "bull_flag", d, TL.et(d, 10, 1 + i), TRIG, STOP,
                       push_extra=({BR.STAMP_KEY: BR.BODY} if i < stamped else None)) for i in range(3)]
    return TL.store_with(docs), d


def test_the_block_counts_stamped_rows_over_every_row_of_the_block():
    st, d = _mixed_store(stamped=2)
    b = LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True)
    rows = LG.rows_for(LG._sessions_for("5d", TL.D16, st), st, with_replay=True)
    want = BR.word("track_mix", n=2, m=len(rows), date=d.isoformat())
    assert b["rule_text"] == LG.rule_text() + " " + want and len(rows) == 3


def test_NEGATIVE_no_stamped_row_under_the_live_rule_says_none_rang_and_wick_with_none_adds_nothing():
    st, _d = _mixed_store(stamped=0)
    b = LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True)
    assert b["rule_text"] == LG.rule_text() + " " + BR.word("track_mix_none", m=3)
    with BR.using(BR.WICK):
        w = LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True)
        assert w["rule_text"] == LG.rule_text()                                         # the text of before
    st1, d = _mixed_store(stamped=1)
    with BR.using(BR.WICK):                                                            # a revert keeps the count
        w1 = LG.served_block(st1, TL.D16, TL.NOW_1225, span="5d", is_today=True)
        assert w1["rule_text"] == LG.rule_text() + " " + BR.word("track_mix", n=1, m=3, date=d.isoformat())


def test_NEGATIVE_rule_text_is_the_only_served_key_the_mode_moves():
    st, _d = _mixed_store(stamped=0)
    body = LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True)
    with BR.using(BR.WICK):
        wick = LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True)
    diff = {k for k in set(body) | set(wick) if body.get(k) != wick.get(k)}
    assert diff == {"rule_text"}


# ── refix 2026-12-01: the served-text guards (no bare "None", no "1 of the 1 alerts", no 5-minute word on GG1) ──────
def _guard_words(s):
    assert "None" not in s.split() and "None" not in s and "nan" not in s.split(), s


def test_NEGATIVE_track_mix_words_carry_no_None_and_no_plural_noun_after_a_count():
    for n, m in ((0, 0), (0, 1), (0, 3)):
        _guard_words(BR.word("track_mix_none", m=m))
    for n, m in ((1, 1), (1, 3), (3, 3)):
        s = BR.word("track_mix", n=n, m=m, date="2026-12-01")
        _guard_words(s)
        assert f"{n} of the {m} listed here" in s and "alerts" not in s and "alert " not in s, s
        assert "the others" not in s, s                       # n == m has no "others"
    assert BR.word("track_mix_none", m=1) == ("Rang under that rule: 0 of the 1 listed here so far; each keeps GG's "
                                              "trade math above.")


def test_NEGATIVE_the_served_block_rule_text_passes_the_no_None_guard_on_every_mix():
    for k in (0, 1, 3):
        st, _d = _mixed_store(stamped=k)
        _guard_words(LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True)["rule_text"])


def test_NEGATIVE_the_1_minute_page_never_carries_the_track_line_or_the_mix():
    from chart_maps.gajjala import variant as V
    with BR.using(BR.WICK):
        wick = LG.rule_text()
    assert LG.rule_text(V.GG1) == wick and "5-minute" not in LG.rule_text(V.GG1)      # body live, GG1 unchanged
    assert LG.rule_text(V.GG5) == LG.rule_text() == LG.rule_text(V.GGA) == wick + " " + BR.track_line()
    st, _d = _mixed_store(stamped=2)
    rows = LG.rows_for(LG._sessions_for("5d", TL.D16, st), st, with_replay=True)
    assert LG._track_mix(rows, V.GG1) == "" and LG._track_mix(rows, V.GG5) == LG._track_mix(rows) != ""
    b1 = LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True, variant=V.GG1)
    assert b1["rule_text"] == wick and "5-minute" not in b1["rule_text"]
    b5 = LG.served_block(st, TL.D16, TL.NOW_1225, span="5d", is_today=True, variant=V.GG5)
    assert b5["rule_text"].startswith(wick + " " + BR.track_line()) and "5-minute" in b5["rule_text"]


# ── LEDGER_GRADE_VERSION is not bumped; a stored column is never re-graded ─────────────────────────────────────────
def test_NEGATIVE_the_grade_version_is_unchanged_and_a_stored_column_is_never_regraded():
    assert GC.LEDGER_GRADE_VERSION == 1
    d = TL.D16
    doc = TL.pot_doc("AAA", "bull_flag", d, TL.et(d, 10, 1, 10), TRIG, STOP, push_extra={BR.STAMP_KEY: BR.BODY})
    rid = LG.ledger_id(d.isoformat(), "AAA", "bull_flag", "potential")
    old = dict(LG._blank(SAME), entry="filled", outcome="win", version=GC.LEDGER_GRADE_VERSION)
    st = TL.store_with([doc], ledger=[{"_id": rid, "date": d.isoformat(), "same": old,
                                       "next": dict(old, horizon=NEXT), "version": GC.LEDGER_GRADE_VERSION}])
    ld = TL.Loader()
    out = LG.grade_step(st, TL.NIGHT_19, load_day=ld, split_lookup=TL.no_split)
    assert (out["loads"], out["written"], ld.calls) == (0, 0, [])
    assert st.coll(ST.LEDGER).docs[rid]["same"] == old


def test_grade_step_writes_a_stamped_column_with_its_stamp_and_r():
    d = TL.D16
    doc = TL.pot_doc("AAA", "bull_flag", d, TL.et(d, 10, 1, 10), TRIG, STOP, push_extra={BR.STAMP_KEY: BR.BODY})
    st = TL.store_with([doc])
    bars = pot_bars(day=d)
    LG.grade_step(st, TL.NIGHT_16, load_day=TL.Loader({("AAA", d): bars}), split_lookup=TL.no_split)
    got = st.coll(ST.LEDGER).docs[LG.ledger_id(d.isoformat(), "AAA", "bull_flag", "potential")]
    assert got["same"][BR.STAMP_KEY] == BR.BODY and got["same"]["r"] == pytest.approx(0.24)
    assert got["same"]["fill_t"] == TL.et(d, 10, 16).isoformat() and got["alert"][BR.STAMP_KEY] == BR.BODY
    assert set(got) <= ST.LEDGER_KEYS | {"_id"}
