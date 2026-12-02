"""🕯 Body-close trigger, end to end (2026-12-01, SPEC bodyclose rev 2 §4 main-session).

Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it". One chain on the
SHIPPED default (`GC.BREAK_ON = "body_close"`; this file is in no wick-era list): the detectors read a fixture day →
`run.run_pass` (→ `alerts.run_pass`) rings the A+ on a fake store and writes the claim → `ledger.alert_of` turns the
claim into a 🏁 row → `ledger.grade` fills it → `audited_exits` (🧪 T3 / T5) grades it.

  POSITIVE  the test_gajjala_run day: GGA's Bull Flag entry bar CLOSES 11.20 above the trigger 10.97 → one A+ ring
            carrying break_on / break_close; the 🏁 fills at the OPEN of the first 1-minute bar that starts BAR_SETTLE_SEC
            after the ring (GG's "wait for the bar to close and enter in the next bar"), R = that fill − the stop.
  NEGATIVE  the same day with the entry bar only WICKING over the trigger (close under it) → no A+ claim, no push —
            while the very same bars under `BR.using("wick")` DO ring (the control: the rule, not the fixture, decides).
  INVARIANT no fill is ever before the ring + settle, never at the entry bar's label, never at its close.
SYNTHETIC bars only (tests/fixtures/gajjala/detector_frames.py); nothing is measured here — UNMEASURED.
"""
from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import audited_exits as AX
from chart_maps.gajjala import audited_rules as AUD
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import run as RUN
from tests.fixtures.gajjala import detector_frames as FX
from tests.test_gajjala_run import NOW, PREV, PRIOR_1M, S, TODAY_1M, make_deps, minutes_from_5m, snap_row
from tests.test_gajjala_store import fake_store

ET, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
CLAIM_ID = f"GG:{S.isoformat()}|GGA|bull_flag"
SAME = GC.LEDGER_HORIZONS[0]
TRIG, STOP = FX.P2[1], FX.P2[2]                       # the flag's trigger (P2's high) and stop (P2's low)
# The wick-only entry bar: BF_E's open / high / low, but it CLOSES under the trigger (10.95 < 10.96875).
WICK_E = (FX.BF_E[0], FX.BF_E[1], FX.BF_E[2], 10.95, FX.BF_E[4])
# After the ring: 10:40 opens 11.21, 10:41 opens 11.22, 10:42 (the first minute ≥ ring + settle) opens 11.25 — three
# distinct opens so the fill names its own minute; then a slow climb (never near the stop) and a flat afternoon.
FILL_OPEN = 11.25


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(GC, "GAJJALA_PUSH_MODE", "live")
    from chart_maps.gajjala import run_1m as R1
    monkeypatch.setattr(R1, "spawn_loop", lambda *a, **k: True)
    LG._TODAY_MEMO.clear()
    LG._TODAY_SPLIT.clear()
    yield
    LG._TODAY_MEMO.clear()
    LG._TODAY_SPLIT.clear()


def _after_ring() -> pd.DataFrame:
    t0 = pd.Timestamp("2026-10-13 10:40", tz=ET)
    rows, idx = [], []
    for i, o in enumerate((11.21, 11.22)):
        idx.append(t0 + timedelta(minutes=i))
        rows.append((o, o + 0.02, o - 0.01, o + 0.01))
    px = FILL_OPEN
    for i in range(2, 2 + 318):                                              # 10:42 … 15:59
        idx.append(t0 + timedelta(minutes=i))
        o, c = px, min(px + 0.01, 12.80)
        rows.append((o, max(o, c) + 0.01, min(o, c) - 0.01, c))
        px = c
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"],
                      index=pd.DatetimeIndex(idx).tz_convert(UTC).tz_localize(None))
    df["volume"], df["session"] = 50_000.0, "rth"
    return df


def _pass(today_1m: pd.DataFrame):
    st = fake_store()
    deps, _snap, send, _status = make_deps(rows={"GGA": snap_row(11.2, 8.0)},
                                           load=lambda sym, day: PRIOR_1M.copy() if day == PREV else today_1m.copy())
    out = RUN.run_pass(NOW, store=st, deps=deps)
    return st, out, send


def _row_of(st) -> dict:
    doc = st.alerts_coll().docs[CLAIM_ID]
    r = LG.alert_of(doc, "aplus")
    assert r is not None, doc
    return r


def _bars(today_1m: pd.DataFrame) -> list:
    return LG.bars_from_frame(pd.concat([today_1m, _after_ring()]).sort_index())


def _frame5(points):
    return SimpleNamespace(t=[f"{S.isoformat()} {hm}" for hm, _c, _e in points], c=[c for _h, c, _e in points],
                           ema21=[e for _h, _c, e in points], today=range(len(points)))


# ── the positive chain ─────────────────────────────────────────────────────────────────────────────────────────────
def test_a_body_close_break_rings_once_stamped_and_the_track_record_fills_the_next_open_after_the_ring():
    assert GC.BREAK_ON == BR.BODY                                            # the shipped default, unlisted
    assert FX.BF_E[3] > TRIG                                                 # the fixture day's entry bar CLOSES above
    st, out, send = _pass(TODAY_1M)
    assert "GGA:bull_flag" in out["aplus"] and len(send.calls) == 1
    read = st.get_read(S, "GGA")["setups"]["bull_flag"]
    assert read["state"] == "aplus" and BR.stamped(read) and read[BR.CLOSE_KEY] == FX.BF_E[3]
    claim = st.alerts_coll().docs[CLAIM_ID]
    assert BR.stamped(claim) and claim[BR.CLOSE_KEY] == FX.BF_E[3] and claim["trigger"] == TRIG
    body = send.calls[0][0][1]["body"]
    assert body.startswith(BR.word("push_broke", close="11.20", trigger="10.97", frame="5m", hhmm="10:40"))

    row = _row_of(st)
    assert BR.stamped(row) and row[BR.CLOSE_KEY] == FX.BF_E[3] and row["entry_bar_t"] == read["entry_bar_t"]
    bars = _bars(TODAY_1M)
    b = LG.session_bounds(row["date"], row["at_utc"])
    g = LG.grade(row, bars, b, SAME)
    assert g["entry"] == LG.ENTRIES[0] and BR.stamped(g)
    first = next(t for t, *_r in bars if t >= b["fill_from"])
    assert g["fill_t"] == LG._iso_t(first) and g["fill_px"] == FILL_OPEN     # the OPEN of the first minute after the ring
    assert g["r"] == pytest.approx(FILL_OPEN - STOP)                         # R = that fill − the stop
    assert g["outcome"] == "win"

    for k in AUD.T3_R_MULTS:                                                 # 🧪 T3: the same fill, the grade's own R
        t3 = AX.t3_grade(row, bars, b, k)
        assert t3["fill_t"] == g["fill_t"] and t3["fill_px"] == FILL_OPEN and BR.stamped(t3)
        assert t3["target_px"] == pytest.approx(FILL_OPEN + k * (FILL_OPEN - STOP))
    t5 = AX.t5_grade(row, bars, b, _frame5([("10:50", 11.40, 11.30), ("10:55", 11.35, 11.38)]))
    assert t5["fill_t"] == g["fill_t"] and t5["fill_px"] == FILL_OPEN and t5["reason"] != AX.FILL_NOT_IN_WALK
    assert t5["r"] == pytest.approx((11.35 - FILL_OPEN) / (FILL_OPEN - STOP))   # in the grade's own R, never trigger − stop


def test_INVARIANT_no_fill_before_the_ring_never_at_the_entry_bars_label_or_close():
    st, _out, _send = _pass(TODAY_1M)
    row = _row_of(st)
    bars = _bars(TODAY_1M)
    b = LG.session_bounds(row["date"], row["at_utc"])
    ring = row["at_utc"]
    label = pd.Timestamp(row["entry_bar_t"], tz=ET).tz_convert(UTC).to_pydatetime()
    grades = [LG.grade(row, bars, b, h) for h in GC.LEDGER_HORIZONS]
    grades += [AX.t3_grade(row, bars, b, k) for k in AUD.T3_R_MULTS]
    for g in grades:
        t = pd.Timestamp(g["fill_t"]).to_pydatetime()
        assert t >= ring + timedelta(seconds=GC.BAR_SETTLE_SEC) and t >= b["fill_from"]
        assert t != label and g["fill_px"] != row[BR.CLOSE_KEY]
        assert t.second == 0                                                 # a minute START, never a bar's close stamp


def test_NEGATIVE_the_same_claim_unstamped_grades_by_gg_trade_math_not_the_next_open():
    st, _out, _send = _pass(TODAY_1M)
    row = _row_of(st)
    plain = {k: v for k, v in row.items() if k not in (BR.STAMP_KEY, BR.CLOSE_KEY)}
    bars = _bars(TODAY_1M)
    b = LG.session_bounds(row["date"], row["at_utc"])
    g, w = LG.grade(row, bars, b, SAME), LG.grade(plain, bars, b, SAME)
    assert not BR.stamped(w) and BR.STAMP_KEY not in w
    assert w["fill_px"] == max(TRIG, FILL_OPEN) and w["fill_px"] == g["fill_px"]    # here the open is over the trigger
    assert w.get("r") is None or w["r"] == pytest.approx(TRIG - STOP)          # GG's R = trigger − stop
    assert g["r"] != pytest.approx(TRIG - STOP)


# ── the wick-only negative ─────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_bar_that_only_wicks_over_the_trigger_never_rings_and_never_reaches_the_track_record():
    wick_day = minutes_from_5m(FX.bf_bars(entry=WICK_E), S, "10:00")
    assert WICK_E[1] > TRIG >= WICK_E[3] and WICK_E[2] > STOP               # wick over, close under, stop untouched
    st, out, send = _pass(wick_day)
    read = st.get_read(S, "GGA")["setups"]["bull_flag"]
    assert read["state"] != "aplus" and not read.get("broke") and BR.CLOSE_KEY not in read
    assert BR.stamped(read)                                                  # read under the rule, stamped, not broke
    assert "GGA:bull_flag" not in out["aplus"] and send.calls == []
    assert CLAIM_ID not in st.alerts_coll().docs                             # no claim → no 🏁 row, no 🧪 column
    assert not [k for k in st.alerts_coll().docs if "GGA" in k and not k.startswith("#")]


def test_the_wick_control_same_bars_ring_on_the_wick_rule():
    """The control for the negative above: under the wick rule the very same bars ring — so the rule decides, not a
    broken fixture. The wick claim carries no stamp and grades by GG's trade math."""
    wick_day = minutes_from_5m(FX.bf_bars(entry=WICK_E), S, "10:00")
    with BR.using(BR.WICK):
        st, out, send = _pass(wick_day)
        assert "GGA:bull_flag" in out["aplus"] and len(send.calls) == 1
        claim = st.alerts_coll().docs[CLAIM_ID]
        assert BR.STAMP_KEY not in claim and BR.CLOSE_KEY not in claim
        row = _row_of(st)
        assert not BR.stamped(row)
    assert GC.BREAK_ON == BR.BODY                                            # restored
