"""WP-E: 12-minus-1 momentum, spec §2.1 / §2.2 / §8 PR2 row E.

Exact 252 / 21 bars; same dates for stock, SPY, ETF and bill; one basis or
refused; 252 bars gives no value; price vs total return vs bill kept apart;
unknown never qualifies. Every gate has a negative case.
"""
import ast
import subprocess
import sys
import types
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

from sepa.antonacci import momentum as m
from sepa.dual_momentum import LOOKBACKS

BACKEND = Path(__file__).resolve().parents[1]
LAST = date(2026, 12, 24)


def _sessions(n=300, last=LAST):
    return [d.date() for d in pd.bdate_range(end=pd.Timestamp(last), periods=n)]


def _frame(closes, dates):
    return pd.DataFrame({"close": list(closes)}, index=pd.DatetimeIndex(pd.to_datetime(dates)))


def _linear(sessions, base=100.0, step=1.0):
    return _frame([base + step * i for i in range(len(sessions))], sessions)


def _bill(win, value):
    return m.BillReturn(start=win.start, end=win.end, value=value, as_of="2026-12-24", source="test")


ELIG = {"status": "eligible", "reasons": [], "checks": {}, "tags": ["deal not checked"]}


# --- counts --------------------------------------------------------------

def test_counts_are_the_house_lookbacks():
    assert m.lookback_sessions() == LOOKBACKS["return_12m"] == 252
    assert m.skip_sessions() == LOOKBACKS["return_1m"] == 21
    assert m.bars_needed() == 253


def test_window_dates_are_exactly_252_and_21_sessions_back():
    s = _sessions(300)
    w = m.window_of(s)
    assert w.start == s[-253] and w.end == s[-22] and w.last == s[-1]
    assert s.index(w.last) - s.index(w.start) == 252
    assert s.index(w.last) - s.index(w.end) == 21


def test_hand_worked_value():
    s = _sessions(300)
    f = _linear(s)
    r = m.series_momentum("AAA", f, s)
    c_start = 100.0 + (300 - 253)
    c_end = 100.0 + (300 - 22)
    assert r.mom_12_1 == pytest.approx(c_end / c_start - 1.0)
    assert r.price.basis == m.BASIS_PRICE
    assert (r.price.start, r.price.end) == (s[-253], s[-22])


def test_253_bars_gives_a_value_252_gives_none():
    s = _sessions(300)
    ok = m.series_momentum("OK", _linear(s[-253:], base=10), s)
    assert ok.mom_12_1 is not None and ok.closed_bars == 253
    short = m.series_momentum("SHORT", _linear(s[-252:], base=10), s)
    assert short.mom_12_1 is None
    assert short.reason == m.R_UNDER_BARS
    assert short.total.value is None and all(v is None for v in short.context.values())


def test_calendar_of_252_sessions_gives_none():
    s = _sessions(252)
    r = m.series_momentum("AAA", _linear(s), s)
    assert r.mom_12_1 is None and r.reason == m.R_CALENDAR_SHORT and r.window is None


def test_unsorted_calendar_refused():
    s = _sessions(300)
    bad = s[:-2] + [s[-1], s[-2]]
    with pytest.raises(ValueError):
        m.window_of(bad)


# --- closed bars only ----------------------------------------------------

def test_developing_bar_after_last_session_is_ignored():
    s = _sessions(300)
    f = _linear(s)
    base = m.series_momentum("AAA", f, s)
    live = pd.concat([f, _frame([10_000.0], [s[-1] + timedelta(days=1)])])
    r = m.series_momentum("AAA", live, s)
    assert r.mom_12_1 == base.mom_12_1
    assert r.context == base.context
    assert r.closed_bars == base.closed_bars


def test_stale_last_bar_gives_none():
    s = _sessions(300)
    r = m.series_momentum("OLD", _linear(s[:-1]), s)
    assert r.mom_12_1 is None and r.reason == m.R_STALE


def test_missing_window_date_gives_none():
    s = _sessions(320)
    dates = [d for d in s if d != s[-253]]
    r = m.series_momentum("GAP", _linear(dates), s)
    assert r.closed_bars >= 253
    assert r.mom_12_1 is None and r.reason == m.R_MISSING_DATE
    dates2 = [d for d in s if d != s[-22]]
    assert m.series_momentum("GAP2", _linear(dates2), s).reason == m.R_MISSING_DATE


def test_gap_off_the_window_dates_keeps_the_same_dates():
    s = _sessions(320)
    dates = [d for d in s if d != s[-100]]
    f = _linear(dates)
    r = m.series_momentum("GAP", f, s)
    by = dict(zip([x.date() for x in f.index], f["close"]))
    assert r.mom_12_1 == pytest.approx(by[s[-22]] / by[s[-253]] - 1.0)


def test_bad_close_gives_none():
    s = _sessions(300)
    f = _linear(s)
    f.loc[pd.Timestamp(s[-253]), "close"] = 0.0
    assert m.series_momentum("Z", f, s).reason == m.R_BAD_CLOSE
    f2 = _linear(s)
    f2.loc[pd.Timestamp(s[-22]), "close"] = float("nan")
    assert m.series_momentum("N", f2, s).reason == m.R_BAD_CLOSE


def test_no_frame_gives_none():
    s = _sessions(300)
    assert m.series_momentum("X", None, s).reason == m.R_NO_FRAME
    assert m.series_momentum("X", _frame([], []), s).reason == m.R_NO_FRAME


# --- same dates for all four series -------------------------------------

def test_stock_spy_etf_and_bill_share_one_window():
    s = _sessions(300)
    st = m.series_momentum("AAA", _linear(s, 50, 1), s)
    spy = m.series_momentum("SPY", _linear(s, 400, 0.5), s)
    etf = m.series_momentum("XLV", _linear(s, 80, 0.2), s)
    bill = _bill(st.window, 0.04)
    r = m.read(st, spy, etf, bill, ELIG)
    assert st.window == spy.window == etf.window
    assert (bill.start, bill.end) == (r.window.start, r.window.end)
    assert r.qualifies


def test_benchmark_read_at_the_stock_dates_not_its_own_positions():
    s = _sessions(320)
    spy_dates = [d for d in s if d != s[-150]]
    spy_f = _linear(spy_dates, 400, 0.5)
    spy = m.series_momentum("SPY", spy_f, s)
    by = dict(zip([x.date() for x in spy_f.index], spy_f["close"]))
    assert spy.mom_12_1 == pytest.approx(by[s[-22]] / by[s[-253]] - 1.0)
    positional = spy_f["close"].iloc[-22] / spy_f["close"].iloc[-253] - 1.0
    assert spy.mom_12_1 != pytest.approx(positional)


def test_bill_on_other_dates_refused():
    s = _sessions(300)
    st = m.series_momentum("AAA", _linear(s), s)
    off = m.BillReturn(start=s[-254], end=s[-22], value=0.04)
    with pytest.raises(ValueError):
        m.absolute_check(st, off)
    with pytest.raises(ValueError):
        m.read(st, None, None, off, ELIG)


def test_spy_on_another_calendar_refused():
    s = _sessions(300)
    s2 = _sessions(300, last=LAST - timedelta(days=7))
    st = m.series_momentum("AAA", _linear(s), s)
    spy = m.series_momentum("SPY", _linear(s2), s2)
    with pytest.raises(ValueError):
        m.read(st, spy, None, _bill(st.window, 0.01), ELIG)


# --- three bases ---------------------------------------------------------

def test_total_return_null_without_dividend_data():
    s = _sessions(300)
    r = m.series_momentum("AAA", _linear(s), s)
    assert r.total.value is None
    assert r.total.reason == m.R_DIVIDENDS_NOT_LOADED
    assert r.total.basis == m.BASIS_TOTAL
    assert r.price.value is not None


def test_total_return_equals_price_when_read_and_none_paid():
    s = _sessions(300)
    divs = m.Dividends(covered_from=s[0], covered_to=s[-1], cash={})
    r = m.series_momentum("AAA", _linear(s), s, divs)
    assert r.total.value == pytest.approx(r.price.value)
    assert r.total.dividends_counted == 0


def test_total_return_reinvests_on_ex_date_hand_worked():
    s = _sessions(300)
    f = _frame([100.0] * 300, s)
    ex = s[-100]
    divs = m.Dividends(covered_from=s[0], covered_to=s[-1], cash={ex: 2.0})
    r = m.series_momentum("FLAT", f, s, divs)
    assert r.price.value == pytest.approx(0.0)
    assert r.total.value == pytest.approx(0.02)
    assert r.total.dividends_counted == 1


def test_dividends_outside_the_window_not_counted():
    s = _sessions(300)
    f = _frame([100.0] * 300, s)
    cash = {s[-253]: 5.0, s[-21]: 5.0, s[-1]: 5.0, s[-260]: 5.0}
    divs = m.Dividends(covered_from=s[0], covered_to=s[-1], cash=cash)
    r = m.series_momentum("FLAT", f, s, divs)
    assert r.total.value == pytest.approx(0.0)
    assert r.total.dividends_counted == 0


def test_ex_date_on_the_start_bar_is_outside_the_window():
    s = _sessions(300)
    f = _frame([100.0] * 300, s)
    divs = m.Dividends(s[0], s[-1], {s[-253]: -1.0, s[-22] + timedelta(days=1): -1.0})
    r = m.series_momentum("FLAT", f, s, divs)
    assert r.total.value == pytest.approx(0.0) and r.total.reason is None


def test_partial_dividend_coverage_is_unknown():
    s = _sessions(300)
    early = m.Dividends(covered_from=s[-200], covered_to=s[-1], cash={})
    late = m.Dividends(covered_from=s[0], covered_to=s[-30], cash={})
    for d in (early, late):
        r = m.series_momentum("AAA", _linear(s), s, d)
        assert r.total.value is None and r.total.reason == m.R_DIVIDENDS_PARTIAL


def test_bad_or_off_bar_dividend_is_unknown():
    s = _sessions(300)
    neg = m.Dividends(s[0], s[-1], {s[-100]: -1.0})
    assert m.series_momentum("A", _linear(s), s, neg).total.reason == m.R_BAD_DIVIDEND
    nan = m.Dividends(s[0], s[-1], {s[-100]: float("nan")})
    assert m.series_momentum("A", _linear(s), s, nan).total.reason == m.R_BAD_DIVIDEND
    dates = [d for d in s if d != s[-100]]
    off = m.Dividends(s[0], s[-1], {s[-100]: 1.0})
    r = m.series_momentum("A", _linear(dates), s, off)
    assert r.price.value is not None
    assert r.total.value is None and r.total.reason == m.R_DIVIDEND_OFF_BAR


def test_mixed_basis_refused():
    s = _sessions(300)
    divs = m.Dividends(s[0], s[-1], {})
    a = m.series_momentum("A", _linear(s), s, divs)
    with pytest.raises(TypeError):
        m.difference(a.price, a.total)
    with pytest.raises(TypeError):
        m.difference(a.total, a.price)
    with pytest.raises(TypeError):
        m.difference(a.price, _bill(a.window, 0.04))
    with pytest.raises(TypeError):
        m.difference(_bill(a.window, 0.04), _bill(a.window, 0.04))
    assert m.difference(a.price, a.price) == pytest.approx(0.0)


def test_bill_hurdle_must_be_a_bill_not_a_bil_price_return():
    s = _sessions(300)
    st = m.series_momentum("A", _linear(s), s)
    bil = m.series_momentum("BIL", _frame([91.5] * 300, s), s)
    with pytest.raises(TypeError):
        m.absolute_check(st, bil.price)


# --- absolute (vs bill) --------------------------------------------------

def _flat_then(s, start_close, end_close):
    closes = [start_close] * len(s)
    closes[-22] = end_close
    closes[-21:] = [end_close] * 21
    return _frame(closes, s)


def test_price_above_bill_is_a_pass():
    s = _sessions(300)
    st = m.series_momentum("A", _flat_then(s, 100, 110), s)
    c = m.absolute_check(st, _bill(st.window, 0.05))
    assert c.state == m.PASS and c.basis == m.BASIS_PRICE


def test_price_at_or_below_bill_is_unknown_never_fail():
    s = _sessions(300)
    for end in (100.0, 96.0, 60.0):
        st = m.series_momentum("A", _flat_then(s, 80, end), s)
        c = m.absolute_check(st, _bill(st.window, 0.25))
        assert c.state == m.UNKNOWN, end
        assert c.reason == m.R_PRICE_NOT_ABOVE_BILL
        assert c.state != m.FAIL


def test_total_return_decides_when_known():
    s = _sessions(300)
    divs = m.Dividends(s[0], s[-1], {s[-100]: 4.0})
    st = m.series_momentum("A", _flat_then(s, 100, 103), s, divs)
    assert st.total.value > 0.05 > st.price.value
    c = m.absolute_check(st, _bill(st.window, 0.05))
    assert c.state == m.PASS and c.basis == m.BASIS_TOTAL
    none_paid = m.series_momentum("B", _flat_then(s, 100, 103), s, m.Dividends(s[0], s[-1], {}))
    c2 = m.absolute_check(none_paid, _bill(none_paid.window, 0.05))
    assert c2.state == m.FAIL and c2.reason == m.R_BELOW_BILL
    at = m.series_momentum("C", _flat_then(s, 80, 100), s, m.Dividends(s[0], s[-1], {}))
    assert at.total.value == 0.25
    assert m.absolute_check(at, _bill(at.window, 0.25)).state == m.FAIL


def test_bill_missing_is_unknown_and_nothing_qualifies():
    s = _sessions(300)
    st = m.series_momentum("A", _flat_then(s, 100, 200), s)
    spy = m.series_momentum("SPY", _flat_then(s, 100, 101), s)
    for bill in (None, _bill(st.window, None)):
        c = m.absolute_check(st, bill)
        assert c.state == m.UNKNOWN and c.reason == m.R_BILL_NOT_LOADED
        r = m.read(st, spy, None, bill, ELIG)
        assert not r.qualifies and m.R_BILL_NOT_LOADED in r.reasons
    assert m.rank([m.read(st, spy, None, None, ELIG)])["ranked"] == []


# --- relative (vs SPY) and industry -------------------------------------

def test_spy_missing_is_unknown_never_a_pass():
    s = _sessions(300)
    st = m.series_momentum("A", _flat_then(s, 100, 200), s)
    bill = _bill(st.window, 0.01)
    r = m.read(st, None, None, bill, ELIG)
    assert r.relative.state == m.UNKNOWN and not r.qualifies
    spy_short = m.series_momentum("SPY", _linear(s[-200:]), s)
    r2 = m.read(st, spy_short, None, bill, ELIG)
    assert r2.relative.state == m.UNKNOWN and m.R_SPY_MISSING in r2.reasons


def test_below_or_equal_spy_fails():
    s = _sessions(300)
    st = m.series_momentum("A", _flat_then(s, 100, 110), s)
    for spy_end in (110.0, 120.0):
        spy = m.series_momentum("SPY", _flat_then(s, 100, spy_end), s)
        r = m.read(st, spy, None, _bill(st.window, 0.01), ELIG)
        assert r.relative.state == m.FAIL and not r.qualifies
    spy = m.series_momentum("SPY", _flat_then(s, 100, 105), s)
    assert m.read(st, spy, None, _bill(st.window, 0.01), ELIG).relative.state == m.PASS


def test_relative_uses_total_return_only_when_both_sides_have_it():
    s = _sessions(300)
    divs = m.Dividends(s[0], s[-1], {s[-100]: 10.0})
    st = m.series_momentum("A", _flat_then(s, 100, 104), s, divs)
    spy_tr = m.series_momentum("SPY", _flat_then(s, 100, 108), s, m.Dividends(s[0], s[-1], {}))
    spy_px = m.series_momentum("SPY", _flat_then(s, 100, 108), s)
    both = m.relative_check(st, spy_tr)
    assert both.basis == m.BASIS_TOTAL and both.state == m.PASS
    one = m.relative_check(st, spy_px)
    assert one.basis == m.BASIS_PRICE and one.state == m.FAIL


def test_industry_difference_is_shown_not_a_gate():
    s = _sessions(300)
    st = m.series_momentum("A", _flat_then(s, 100, 120), s)
    spy = m.series_momentum("SPY", _flat_then(s, 100, 105), s)
    etf = m.series_momentum("XLV", _flat_then(s, 100, 150), s)
    r = m.read(st, spy, etf, _bill(st.window, 0.01), ELIG)
    assert r.industry_diff == pytest.approx(0.20 - 0.50)
    assert r.industry_basis == m.BASIS_PRICE
    assert r.qualifies
    r_none = m.read(st, spy, None, _bill(st.window, 0.01), ELIG)
    assert r_none.industry_diff is None and r_none.qualifies


# --- eligibility (WP-A) -------------------------------------------------

def _good(s):
    st = m.series_momentum("A", _flat_then(s, 100, 130), s)
    spy = m.series_momentum("SPY", _flat_then(s, 100, 105), s)
    return st, spy, _bill(st.window, 0.04)


@pytest.mark.parametrize("elig", [
    None,
    {"status": "unknown", "reasons": [], "tags": []},
    {"status": "blocked", "reasons": ["deal"], "tags": []},
    {"status": "blocked", "reasons": ["split", "history"], "tags": []},
    {"status": "Eligible", "reasons": [], "tags": []},
    {"reasons": [], "tags": []},
])
def test_only_eligible_can_qualify(elig):
    s = _sessions(300)
    st, spy, bill = _good(s)
    r = m.read(st, spy, None, bill, elig)
    assert not r.qualifies
    assert m.rank([r])["ranked"] == []
    assert m.rank([r])["not_ranked"] == [r]
    if isinstance(elig, dict):
        for code in elig.get("reasons", []):
            assert code in r.reasons and code in r.eligibility_reasons


def test_eligible_passes_status_and_tags_through_untouched():
    s = _sessions(300)
    st, spy, bill = _good(s)
    r = m.read(st, spy, None, bill, ELIG)
    assert r.qualifies and r.reasons == ()
    assert r.eligibility_status == "eligible"
    assert r.eligibility_tags == ("deal not checked",)


def test_judge_is_called_with_the_shared_signature():
    seen = {}

    def fake(symbol, frame, facts, at):
        seen.update(symbol=symbol, frame=frame, facts=facts, at=at)
        return {"status": "blocked", "reasons": ["deal"], "checks": {}, "tags": []}

    out = m.judge_eligibility("MOD", "F", {"deal": 1}, "2026-12-24", judge=fake)
    assert out["status"] == "blocked"
    assert seen == {"symbol": "MOD", "frame": "F", "facts": {"deal": 1}, "at": "2026-12-24"}


def test_judge_defaults_to_sepa_eligibility(monkeypatch):
    fake_mod = types.ModuleType("sepa.eligibility")
    fake_mod.judge = lambda symbol, frame, facts, at: {"status": "unknown", "reasons": [], "tags": []}
    monkeypatch.setitem(sys.modules, "sepa.eligibility", fake_mod)
    assert m.judge_eligibility("X", None, None, None)["status"] == "unknown"


# --- rank ----------------------------------------------------------------

def _read_for(sym, end, s, ctx_noise=0.0):
    st = m.series_momentum(sym, _flat_then(s, 100, end), s)
    if ctx_noise:
        st = m.SeriesMomentum(st.symbol, st.window, st.price, st.total,
                              {k: ctx_noise for k in st.context}, st.closed_bars, st.reason)
    spy = m.series_momentum("SPY", _flat_then(s, 100, 105), s)
    return m.read(st, spy, None, _bill(st.window, 0.04), ELIG)


def test_rank_by_12_1_only_context_never_moves_it():
    s = _sessions(300)
    a = _read_for("AAA", 140, s, ctx_noise=-0.9)
    b = _read_for("BBB", 130, s, ctx_noise=+5.0)
    c = _read_for("CCC", 120, s)
    out = m.rank([c, b, a])
    assert [r.symbol for _, r in out["ranked"]] == ["AAA", "BBB", "CCC"]
    assert [n for n, _ in out["ranked"]] == [1, 2, 3]


def test_rank_tie_breaks_on_symbol_and_never_pads():
    s = _sessions(300)
    x = _read_for("ZZZ", 130, s)
    y = _read_for("AAA", 130, s)
    out = m.rank([x, y])
    assert [r.symbol for _, r in out["ranked"]] == ["AAA", "ZZZ"]
    lo = _read_for("LOW", 102, s)
    out2 = m.rank([lo])
    assert out2["ranked"] == [] and out2["not_ranked"] == [lo]
    assert m.rank([]) == {"ranked": [], "not_ranked": []}


def test_context_returns_are_1_3_6_12_month_on_price_basis():
    s = _sessions(300)
    f = _linear(s)
    r = m.series_momentum("AAA", f, s)
    last = 100.0 + 299
    for key, n in LOOKBACKS.items():
        assert r.context[key] == pytest.approx(last / (100.0 + 299 - n) - 1.0)
    assert r.context["return_12m"] != pytest.approx(r.mom_12_1)


# --- purity ---------------------------------------------------------------

def test_import_pulls_in_no_scanner_or_short_term():
    code = ("import sys; import sepa.antonacci.momentum; "
            "bad=[k for k in sys.modules if k in ('sepa.scanner','sepa.prices','sepa.dual_momentum') "
            "or k.startswith('sepa.short_term') or k.startswith('pymongo')]; print(bad)")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND),
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_source_imports_and_calls_nothing_that_fetches_writes_or_reads_the_clock():
    tree = ast.parse((BACKEND / "sepa" / "antonacci" / "momentum.py").read_text())
    mods = set()
    calls = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module)
        elif isinstance(node, ast.Call):
            f = node.func
            calls.add(f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", ""))
    assert mods <= {"__future__", "math", "dataclasses", "datetime", "typing",
                    "sepa.dual_momentum", "sepa.eligibility"}, mods
    for bad in ("load_prices", "open", "now", "today", "time", "insert_one",
                "update_one", "replace_one", "post", "observations"):
        assert bad not in calls, bad
