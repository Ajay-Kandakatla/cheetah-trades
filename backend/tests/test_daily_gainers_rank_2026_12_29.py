"""Daily Gainers: the gates, the order, the holds and the group of bars that are not confirmed final."""
from __future__ import annotations

import random

import pytest

from daily_gainers import constants as C
from daily_gainers import rank as RK
from tests._daily_gainers_fakes import S, no_net, split  # noqa: F401


def q(sym, close=6.0, prev=5.0, vol=2e6, state=C.CLOSED, as_of="2026-12-29T16:30:12-05:00"):
    return {"symbol": sym, "close": close, "prev_close": prev, "volume": vol, "bar_state": state, "bar_as_of": as_of}


def flags(state="none_in_window", last=None, otc="no"):
    return {"otc": otc, "levered": {"state": "no", "text": None}, "split": {"state": state, "checked_on": None, "last_split": last},
            "deal": {"status": "not_checked", "text": "deal not checked"}, "instrument": "CS"}


def run(quotes, meta=None, exchanges=None, proven=False):
    m = {x["symbol"]: flags() for x in quotes}
    return RK.rank(quotes, {**m, **(meta or {})}, exchanges or {}, adjusted_proven=proven)


def syms(got):
    return [r["symbol"] for r in got["ranked"]]


@pytest.mark.parametrize("kw, why", [
    (dict(close=1.0, prev=0.9, vol=5e6), None), (dict(close=0.9999, prev=0.9, vol=9e6), "under_price"),
    (dict(close=1.0, prev=0.9, vol=4_999_999.99), "under_dollar_vol"), (dict(close=5.0, prev=5.0), "not_up"),
    (dict(close=4.0, prev=5.0), "not_up"), (dict(close=float("nan")), "bad"), (dict(prev=0), "bad"), (dict(prev=-1), "bad"),
    (dict(vol=0), "bad"), (dict(close=True), "bad"), (dict(vol=None), "bad"), (dict(prev=float("inf")), "bad"),
])
def test_the_gates(kw, why):
    assert RK.gate(q("AAAA", **kw), "XNAS") == why
    got = run([q("AAAA", **kw)])
    assert syms(got) == ([] if why else ["AAAA"]) and got["counts"][why or "passed"] == 1
    assert sum(got["counts"][k] for k in RK.GATES) == (1 if why else 0)


def test_known_otc_is_out_and_an_unknown_exchange_ranks():
    got = run([q("AAAA"), q("BBBB")], exchanges={"AAAA": "OTC Link"}, meta={"BBBB": flags(otc="unknown")})
    assert syms(got) == ["BBBB"] and got["counts"]["otc"] == 1
    assert [c["key"] for c in got["ranked"][0]["chips"]] == ["exchange"]


def test_order_is_change_then_dollar_volume_then_symbol_and_does_not_depend_on_input_order():
    quotes = [q("LOWV", vol=1e6), q("ZTIE"), q("ATIE"), q("TOPP", close=9.0), q("LAST", close=5.5)]
    want = ["TOPP", "ATIE", "ZTIE", "LOWV", "LAST"]
    for seed in range(5):
        random.Random(seed).shuffle(quotes)
        got = run(quotes)
        assert syms(got) == want and [r["rank"] for r in got["ranked"]] == [1, 2, 3, 4, 5]


def test_the_change_is_ranked_unrounded():
    got = run([q("AAAA", close=5.00001, prev=4.0), q("BBBB", close=5.00002, prev=4.0)])
    assert syms(got) == ["BBBB", "AAAA"] and {r["chg_pct"] for r in got["ranked"]} == {25.0}


def test_thirty_seats_a_tie_at_the_last_and_a_held_name_takes_none():
    quotes = [q(f"N{i:02d}", close=20.0 - i * 0.1) for i in range(29)] + [q("TIEB", close=6.0), q("TIEA", close=6.0), q("HELD", close=24.0)]
    got = run(quotes, meta={"HELD": flags("in_window", split("2026-12-29", 9, 1))})
    assert len(got["ranked"]) == C.TOP_N and syms(got)[-1] == "TIEA" and "TIEB" not in syms(got)
    assert got["split_held"]["rows"][0]["symbol"] == "HELD"
    assert (got["counts"]["passed"], got["counts"]["ranked"]) == (32, 30)


@pytest.mark.parametrize("state", [C.BEFORE_CLOSE, C.UNCONFIRMED, C.BAD])
def test_NEGATIVE_a_bar_not_shown_to_be_final_is_never_ranked(state):
    got = run([q("AAAA", state=state), q("BBBB")])
    assert syms(got) == ["BBBB"] and got["counts"]["passed"] == 1


# ── splits (C6) ──────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("a, b, text", [(9, 1, "Reverse split 1-for-9 on 12-29: adjustment not proven"),
                                        (1, 4, "Split 4-for-1 on 12-29: adjustment not proven")])
def test_a_known_split_in_the_window_is_held(a, b, text):
    m = {"AAAA": flags("in_window", split("2026-12-29", a, b))}
    got = run([q("AAAA")], meta=m)
    (h,) = got["split_held"]["rows"]
    assert syms(got) == [] and (h["reason"], h["reason_text"]) == ("split_in_window", text)
    assert (h["close"], h["chg_pct"], h["dollar_vol"], h["chips"]) == (6.0, 20.0, 12e6, [])
    ranked = run([q("AAAA")], meta=m, proven=True)["ranked"]
    assert [c["key"] for c in ranked[0]["chips"]] == ["split_window", "last_split"]


@pytest.mark.parametrize("close, state, held", [
    (25.0, "unknown", True), (25.0, "none_in_window", False), (24.99, "unknown", False),   # the app's 5x guard, exactly
    (20.0, "unknown", False),                                                              # +300%, unchecked: ranks
])
def test_a_scale_jump_is_held_unless_the_split_check_is_clean(close, state, held):
    got = run([q("AAAA", close=close, prev=5.0)], meta={"AAAA": flags(state)})
    assert (got["split_held"]["total"] == 1) is held and (syms(got) == ["AAAA"]) is not held
    if held:
        assert got["split_held"]["rows"][0]["reason_text"] == "Closes are 5x or more apart and splits are not checked"
    elif state == "unknown":
        assert [c["key"] for c in got["ranked"][0]["chips"]] == ["split"]


# ── not confirmed final (C3) ─────────────────────────────────────────────────────────────────────────────────────
def nf(quotes, last=None, exchanges=None):
    return RK.not_final(quotes, {x["symbol"]: flags() for x in quotes}, exchanges or {}, last, session=S)


def test_the_reasons_and_what_a_refetch_row_hides():
    noon = "2026-12-29T13:00:04-05:00"
    got = nf([q("NOON", close=7.4, state=C.BEFORE_CLOSE, as_of=noon), q("LATE", close=7.0, state=C.UNCONFIRMED, as_of=None),
              q("ZERO", state=C.BAD, as_of=None), q("GOOD")])
    assert got["total"] == 3
    a, b, c = got["rows"]
    assert (a["reason"], a["reason_text"], a["chg_pct"], a["bar_as_of"]) == (
        "before_close", "Stored at 13:00 ET, before the close", 48.0, noon)
    assert b["reason_text"] == "A later bar re-stamped this record, so its 12-29 bar cannot be dated"
    assert c["reason_text"] == "Price history is waiting for a refetch"
    assert [c[k] for k in ("close", "prev_close", "chg_pct", "dollar_vol", "bar_as_of")] == [None] * 5
    assert not any("rank" in r for r in got["rows"])


def test_only_names_at_or_above_the_last_ranked_row_are_shown_and_all_are_counted():
    last = run([q("LAST", close=6.0)])["ranked"][-1]
    got = nf([q("OVER", close=6.5, state=C.BEFORE_CLOSE), q("UNDR", close=5.5, state=C.BEFORE_CLOSE)], last)
    assert got["total"] == 2 and [r["symbol"] for r in got["rows"]] == ["OVER"]
    assert len(nf([q(f"N{i:02d}", state=C.BEFORE_CLOSE) for i in range(40)])["rows"]) == C.TOP_N


def test_NEGATIVE_the_same_gates_apply_to_a_held_bar():
    b = dict(state=C.BEFORE_CLOSE)
    quotes = [q("DOWN", close=4.0, **b), q("CHEP", close=0.9, prev=0.5, vol=9e9, **b), q("THIN", vol=10, **b), q("OTCC", **b),
              q("NANN", close=float("nan"), **b)]
    assert nf(quotes, exchanges={"OTCC": "OTC Link"}) == {"total": 0, "rows": []}
