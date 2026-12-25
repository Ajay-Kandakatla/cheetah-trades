"""Pounce C5 — SF_LONG exit engine (spec_CDE rev 4 §C5 sf.py; HIS-A5 "partials and 10:30 ET cutoff", HIS-A7)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from fractions import Fraction
from zoneinfo import ZoneInfo

import pytest

from chart_maps.stockfessor import rules as SFR
from trading.pounce import params as P
from trading.pounce import exits as X
from trading.pounce.exits import gap as G
from trading.pounce.exits import sf

ET = ZoneInfo("America/New_York")


def et(y, m, d, h, mi, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=ET)


def q(t, bid, ask, bs=100, as_=100, basis="live_nbbo"):
    return {"bid": Decimal(bid), "ask": Decimal(ask), "bid_size": bs, "ask_size": as_, "quote_t": t,
            "source": "test", "basis": basis}


def pos(**kw):
    p = {"exit_profile": "sf", "strategy": "SF_LONG", "side": "long", "symbol": "SFX", "session": "2026-12-22",
         "qty": 100, "entry_qty": 100, "fill_px": Decimal("10.00"), "fill_t": et(2026, 12, 22, 9, 41),
         "trigger": Decimal("9.95"), "stop_px": Decimal("9.20"),
         "stop": {"px": Decimal("9.20"), "qty": 100, "active": True}, "partials": {}}
    p.update(kw)
    return p


def dos(a):
    return [x["do"] for x in a]


def whys(a):
    return [x["why"] for x in a]


def test_house_numbers_by_name():
    assert P.POUNCE_SF_STOP_PCT == SFR.SF_STOP_PCT == 8.0
    assert SFR.SF_PARTIALS == ((10.0, Fraction(1, 3)), (20.0, Fraction(40, 100)))
    assert P.POUNCE_SF_EXIT_RULE == sf.S3_PARTIALS == "s3_partials"
    assert SFR.SF_STOP_MOVES is False and SFR.SF_REST_EXIT_ET == "10:30"


def test_stop_is_8pct_under_the_fill_rounded_down():
    assert sf.stop_px(Decimal("10.00")) == Decimal("9.20")
    assert sf.stop_px(Decimal("10.01")) == Decimal("9.20")                  # 9.2092 → down
    assert sf.stop_px(Decimal("0.5555")) == Decimal("0.5110")               # sub-dollar grid, 4 dp


def test_partials_third_at_10_then_40pct_at_20_of_original_then_rest_1030():
    a = sf.step(pos(stop=None), None, None, et(2026, 12, 22, 9, 42))
    assert a[0]["do"] == "place_stop" and a[0]["px"] == Decimal("9.20") and a[0]["qty"] == 100
    parts = [x for x in a if x["do"] == "sell_partial"]
    assert [(x["k"], x["px"], x["qty"]) for x in parts] == [(1, Decimal("11.00"), 33), (2, Decimal("12.00"), 40)]
    after = pos(qty=67, partials={1: {"status": "filled"}, 2: {"status": "working"}})
    b = sf.step(after, None, None, et(2026, 12, 22, 9, 50))
    assert dos(b) == ["move_stop"] and b[0]["qty"] == 67 and b[0]["px"] == Decimal("9.20")
    p3 = pos(qty=27, partials={1: {"status": "filled"}, 2: {"status": "filled"}},
             stop={"px": Decimal("9.20"), "qty": 27, "active": True})
    assert sf.step(p3, None, None, et(2026, 12, 22, 10, 29, 59)) == []
    c = sf.step(p3, None, None, et(2026, 12, 22, 10, 30))
    assert dos(c) == ["exit_all"] and c[0]["why"] == sf.WHY_REST


def test_NEGATIVE_second_partial_is_40pct_of_the_original_not_of_the_rest():
    after = pos(qty=67, partials={1: {"status": "filled"}}, stop={"px": Decimal("9.20"), "qty": 67, "active": True})
    p2 = [x for x in sf.step(after, None, None, et(2026, 12, 22, 9, 50)) if x["do"] == "sell_partial"]
    assert [x["qty"] for x in p2] == [40]                                   # never floor(67 × 0.4) = 26


def test_stop_never_moved():
    for now in (et(2026, 12, 22, 9, 45), et(2026, 12, 22, 10, 15)):
        out = sf.step(pos(partials={1: {"status": "working"}, 2: {"status": "working"}}), None,
                      q(now, "11.90", "11.92"), now)
        assert [x for x in out if x["do"] in ("move_stop", "place_stop")] == []
    moved = sf.step(pos(qty=60, partials={1: {"status": "filled"}, 2: {"status": "working"}}), None, None,
                    et(2026, 12, 22, 9, 50))
    assert [(x["do"], x["px"]) for x in moved] == [("move_stop", Decimal("9.20"))]   # qty only, price unchanged


def test_stop_and_target_in_one_minute_the_stop():
    quotes = [q(et(2026, 12, 22, 9, 50, 10), "11.05", "11.07"),              # the +10% target touched first …
              q(et(2026, 12, 22, 9, 50, 40), "9.15", "9.17")]                # … the stop in the same minute
    ev = sf.resolve_minute(Decimal("9.20"), 100, [(1, Decimal("11.00"), 33)], quotes)
    assert [e["kind"] for e in ev] == ["stop"] and ev[0]["qty"] == 100
    assert ev[0]["px"] == G.adverse(Decimal("9.15"), "long", P.POUNCE_INTRADAY_SLIPPAGE_PCT)


def test_NEGATIVE_target_then_stop_in_different_minutes_both_fill():
    quotes = [q(et(2026, 12, 22, 9, 50, 10), "11.05", "11.07"), q(et(2026, 12, 22, 9, 51, 40), "9.15", "9.17")]
    ev = sf.resolve_minute(Decimal("9.20"), 100, [(1, Decimal("11.00"), 33)], quotes)
    assert [(e["kind"], e["qty"]) for e in ev] == [("partial", 33), ("stop", 67)]
    assert ev[0]["px"] == Decimal("11.05")                                  # the bid, not the limit


def test_one_share_partials_skipped_rest_at_1030():
    p = pos(qty=1, entry_qty=1, stop={"px": Decimal("9.20"), "qty": 1, "active": True})
    a = sf.step(p, None, None, et(2026, 12, 22, 9, 42))
    assert "sell_partial" not in dos(a) and whys(a) == [sf.WHY_PARTIAL_ZERO, sf.WHY_PARTIAL_ZERO]
    b = sf.step(p, None, None, et(2026, 12, 22, 10, 30))
    assert dos(b) == ["exit_all"]


def test_half_day_still_1030():
    p = pos(session="2026-11-27", fill_t=et(2026, 11, 27, 9, 41),
            partials={1: {"status": "working"}, 2: {"status": "working"}})
    assert sf.step(p, None, None, et(2026, 11, 27, 10, 29)) == []
    a = sf.step(p, None, None, et(2026, 11, 27, 10, 30))
    assert dos(a) == ["exit_all"] and a[0]["why"] == sf.WHY_REST
    p2 = dict(p, session="2026-12-24", fill_t=et(2026, 12, 24, 9, 41))
    assert dos(sf.step(p2, None, None, et(2026, 12, 24, 10, 30))) == ["exit_all"]


def test_two_thirds_never_an_action_row_cites_share_fraction():
    seen = []
    for t in (et(2026, 12, 22, 9, 42), et(2026, 12, 22, 10, 0), et(2026, 12, 22, 10, 30)):
        seen += sf.step(pos(), None, None, t)
    assert not any("spike" in x["why"] or "two_thirds" in x["why"] for x in seen)
    assert not any(x.get("qty") in (66, 67) and x["do"] in ("sell_partial", "exit_all") for x in seen)
    row = sf.SPIKE_ROW
    assert row["executable"] is False and row["fraction"] == "2/3" and row["fraction_is"] == "a share count he sold"
    assert any("[8:00]" in c and "688" in c for c in row["cites"]) and any("[11:15]" in c for c in row["cites"])
    assert row["his_call"] == "HC-C26"


def test_halt_then_stop_gapped_first_bid_less_slippage():
    h = {"halted": False, "resume_t": et(2026, 12, 22, 9, 58)}
    quotes = [q(et(2026, 12, 22, 9, 58, 1), "8.60", "8.50"),                 # crossed
              q(et(2026, 12, 22, 9, 58, 2), "8.55", "8.57")]
    a = sf.step(pos(), None, None, et(2026, 12, 22, 9, 59), {"halt": h, "quotes": quotes})
    ex = [x for x in a if x["do"] == "exit_all"]
    assert len(ex) == 1 and ex[0]["why"] == G.HALT_RESUME and ex[0]["px"] == Decimal("8.5414")
    assert ex[0]["gap_r"] < Decimal("-1")


def test_NEGATIVE_halt_no_quote_held_gap_no_quote_and_halted_blocks():
    h = {"halted": False, "resume_t": et(2026, 12, 22, 9, 58)}
    a = sf.step(pos(), None, None, et(2026, 12, 22, 9, 59), {"halt": h, "quotes": []})
    assert "exit_all" not in dos(a) and a[-1]["why"] == G.GAP_NO_QUOTE and a[-1]["flag"] == G.GAP_NO_QUOTE
    still = {"halt": {"halted": True, "resume_t": None}}
    b = sf.step(pos(), None, None, et(2026, 12, 22, 10, 0), still)
    assert "exit_all" not in dos(b) and whys(b)[-1] == X.WHY_HALTED
    c = sf.step(pos(), None, None, et(2026, 12, 22, 10, 30), still)
    assert "exit_all" not in dos(c) and whys(c)[-1] == X.WHY_FLATTEN_BLOCKED


def test_carried_past_close_exits_next_session_first_bid():
    p = pos(partials={1: {"status": "working"}, 2: {"status": "working"}})
    assert whys(sf.step(p, None, None, et(2026, 12, 22, 16, 0)))[-1] == X.WHY_CARRIED
    quotes = [q(et(2026, 12, 23, 9, 29), "9.00", "9.02"), q(et(2026, 12, 23, 9, 30, 1), "9.40", "9.42")]
    a = sf.step(p, None, None, et(2026, 12, 23, 9, 31), {"quotes": quotes})
    ex = [x for x in a if x["do"] == "exit_all"]
    assert ex and ex[0]["px"] == Decimal("9.3906") and ex[0]["quote_t"] == et(2026, 12, 23, 9, 30, 1)


def test_NEGATIVE_video_out_by_rule_has_no_partials(monkeypatch):
    monkeypatch.setattr(P, "POUNCE_SF_EXIT_RULE", SFR.SF_EXIT_RULES[1])
    assert "sell_partial" not in dos(sf.step(pos(), None, None, et(2026, 12, 22, 9, 42)))


def test_NEGATIVE_bars_must_be_closed():
    bad = {"1m": {"bars": [(et(2026, 12, 22, 9, 41), 1, 1, 1, 1, 1)], "through_t": None}}
    with pytest.raises(X.FutureBar):
        sf.step(pos(), bad, None, et(2026, 12, 22, 9, 42, 10))
    assert sf.step(pos(partials={1: {"status": "working"}, 2: {"status": "working"}}), bad, None,
                   et(2026, 12, 22, 9, 42, 30)) == []
