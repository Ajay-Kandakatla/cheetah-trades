"""🥇 Luk tier boxes (Ajay via Dot 2026-12-28): Leading / Mediocre / Lagging by sector, display only.
SYNTHETIC frames only. NEGATIVES throughout: nothing is placed on a stale, short, unclosed, missing or split-suspect
history; a sector ETF never moves a stock's box; nothing stored → no prior tier; OFF reads nothing."""
from __future__ import annotations

import asyncio
import inspect
import json
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk import tier_boxes as TB
from chart_maps.luk import tiers as T

ET = ZoneInfo("America/New_York")
EXP = date(2026, 12, 23)                                     # a Wednesday, a full session
AFTER = datetime(2026, 12, 26, 12, 0, tzinfo=ET).timestamp()  # the cache was written days after the close
ETF = {"Technology": "XLK", "Energy": "XLE", "Utilities": "XLU"}


def _run_async(coro):
    """A private loop: `asyncio.run` would clear the thread's loop, and other test files call `get_event_loop()`."""
    import asyncio as _a
    loop = _a.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()



def bars(closes, *, last=EXP, cached_at=AFTER):
    idx = pd.bdate_range(end=pd.Timestamp(last), periods=len(closes))
    df = pd.DataFrame({"open": closes, "high": [c + 0.5 for c in closes], "low": [c - 0.5 for c in closes],
                       "close": closes, "volume": [1e6] * len(closes)}, index=pd.DatetimeIndex(idx))
    return {"frame": df, "cached_at": cached_at}


def up(n=220, **kw):
    return bars([50.0 + 0.5 * i for i in range(n)], **kw)


def down(n=220, **kw):
    return bars([200.0 - 0.5 * i for i in range(n)], **kw)


def between(**kw):
    """A long rise, then a slide that takes the close under the 50 EMA while it stays above the 150."""
    return bars([50.0 + 0.5 * i for i in range(200)] + [149.5 - 1.0 * i for i in range(1, 21)], **kw)


def flat(n=220, **kw):
    return bars([100.0] * n, **kw)


def run(names, frames, **kw):
    kw.setdefault("sector_etf", ETF)
    return TB.assemble([(s, ["leader"]) if isinstance(s, str) else s for s in names], frames, EXP, **kw)


def box(out, tier):
    return next(b for b in out["boxes"] if b["tier"] == tier)


def placed(out):
    return {r["symbol"]: b["tier"] for b in out["boxes"] for s in b["sectors"] for r in s["names"]}


# ── the tier itself ────────────────────────────────────────────────────────────────────────────────────────────
def test_the_three_boxes_are_the_existing_tier_rule_on_closed_bars():
    out = run(["UPP", "DWN", "MID"], {"UPP": up(), "DWN": down(), "MID": between()})
    assert placed(out) == {"UPP": T.LEAD, "DWN": T.LAG, "MID": T.MEDIOCRE}
    assert [b["tier"] for b in out["boxes"]] == [T.LEAD, T.MEDIOCRE, T.LAG]
    assert [b["label"] for b in out["boxes"]] == ["Leading", "Mediocre", "Lagging"]
    for b in out["boxes"]:
        for s in b["sectors"]:
            for r in s["names"]:
                assert T.tier_of(r["close"], r["ema50"], r["ema150"]) == b["tier"], "the served numbers give the box"
                assert r["as_of"] == EXP.isoformat() and r["reason"] is None
    mid = box(out, T.MEDIOCRE)["sectors"][0]["names"][0]
    assert mid["ema150"] < mid["close"] < mid["ema50"] and mid["vs50_pct"] < 0 < mid["vs150_pct"]
    assert out["coverage"]["placed"] == 3 and out["coverage"]["not_placed"] == 0


def test_the_rule_text_reads_the_constant_and_names_no_timing_ema():
    lo, hi = LC.LUK_TIER_EMAS
    assert f"the {lo} and {hi} EMA" in TB.rule_text()
    assert "9 / 21 / 50" in TB.TIMING_NOTE and "not part of this tier" in TB.TIMING_NOTE
    assert "9" not in re.findall(r"\d+", TB.rule_text())


def test_a_close_exactly_on_both_lines_is_mediocre_and_says_so():
    out = run(["FLT"], {"FLT": flat()})
    r = box(out, T.MEDIOCRE)["sectors"][0]["names"][0]
    assert r["boundary"] == "exactly on the 50 and 150 EMA" and out["coverage"]["boundary"] == 1


def test_boundary_of_names_the_one_line_touched_and_NEGATIVE_none_off_the_line():
    assert TB.boundary_of(10.0, 10.0, 9.0) == "exactly on the 50 EMA"
    assert TB.boundary_of(10.0, 11.0, 10.0) == "exactly on the 150 EMA"
    assert TB.boundary_of(10.0, 9.99, 10.01) is None
    assert TB.boundary_of(None, 1.0, 1.0) is None and TB.boundary_of(1.0, float("nan"), 1.0) is None


# ── never forced ───────────────────────────────────────────────────────────────────────────────────────────────
def reasons(out):
    return {r["symbol"]: r["reason"] for r in out["not_placed"]}


def test_NEGATIVE_missing_short_stale_and_unclosed_histories_are_not_placed():
    frames = {"SHT": up(n=120), "OLD": up(last=date(2026, 12, 22)),
              "OPN": up(cached_at=datetime(2026, 12, 23, 11, 0, tzinfo=ET).timestamp())}
    out = run(["NON", "SHT", "OLD", "OPN"], frames)
    assert placed(out) == {}
    assert reasons(out) == {"NON": TB.NO_BARS, "SHT": TB.SHORT, "OLD": TB.STALE, "OPN": TB.NOT_CLOSED}
    assert out["coverage"]["by_reason"] == {TB.NO_BARS: 1, TB.NOT_CLOSED: 1, TB.STALE: 1, TB.SHORT: 1, TB.SPLIT: 0}
    old = next(r for r in out["not_placed"] if r["symbol"] == "OLD")
    assert old["as_of"] == "2026-12-22" and "expected 2026-12-23" in old["reason_text"]
    assert old["tier"] is None and old["close"] is not None, "the dated numbers are shown, the box is not"
    assert all(b["n"] == 0 and b["sectors"] == [] for b in out["boxes"])


def test_NEGATIVE_a_bar_after_the_expected_session_never_reaches_the_tier():
    late = bars([200.0 - 0.5 * i for i in range(219)] + [900.0], last=date(2026, 12, 24))
    out = run(["LAT"], {"LAT": late})
    r = box(out, T.LAG)["sectors"][0]["names"][0]
    assert r["as_of"] == EXP.isoformat() and r["close"] < 100


def test_NEGATIVE_a_split_cliff_is_questionable_not_a_tier():
    closes = [100.0 + 0.1 * i for i in range(200)] + [10.0 + 0.01 * i for i in range(20)]
    out = run(["CLF"], {"CLF": bars(closes)}, splits={})
    assert reasons(out) == {"CLF": TB.SPLIT} and "split questionable" in out["not_placed"][0]["reason_text"]


def test_a_split_on_file_the_bars_are_not_adjusted_for_is_questionable_and_an_adjusted_one_is_placed():
    raw = [100.0] * 200 + [50.0] * 20                           # halves on the split day: not adjusted
    day = pd.bdate_range(end=pd.Timestamp(EXP), periods=220)[200].date().isoformat()
    sp = {"RAW": [{"execution_date": day, "split_from": 1, "split_to": 2}],
          "ADJ": [{"execution_date": day, "split_from": 1, "split_to": 2}]}
    out = run(["RAW", "ADJ", "NOL"], {"RAW": bars(raw), "ADJ": up(), "NOL": up()}, splits=sp)
    assert reasons(out) == {"RAW": TB.SPLIT}
    rows = {r["symbol"]: r for r in box(out, T.LEAD)["sectors"][0]["names"]}
    assert rows["ADJ"]["split_checked"] is True and rows["NOL"]["split_checked"] is True
    assert out["coverage"]["split_on_file"] == 2 and out["coverage"]["split_list_read"] is True


def test_NEGATIVE_an_unread_split_store_is_said_and_never_called_checked():
    out = run(["UPP"], {"UPP": up()}, splits=None)
    assert box(out, T.LEAD)["sectors"][0]["names"][0]["split_checked"] is False
    assert out["coverage"]["split_list_read"] is False and "split list not read" in out["coverage"]["text"]


# ── sector and its ETF ─────────────────────────────────────────────────────────────────────────────────────────
COMP = {"UPP": {"sector": "Technology", "industry": "Semiconductors"}, "DWN": {"sector": "Technology"},
        "ENG": {"sector": "Energy"}, "ODD": {"sector": "Shipping"}, "UTL": {"sector": "Utilities"}}


def test_a_stock_can_lead_a_lagging_sector_and_the_etf_tier_is_shown_apart():
    frames = {"UPP": up(), "DWN": down(), "ENG": up(), "XLK": down(), "XLE": up()}
    out = run(["UPP", "DWN", "ENG"], frames, companies=COMP)
    lead = {s["sector"]: s for s in box(out, T.LEAD)["sectors"]}
    assert lead["Technology"]["etf"] == "XLK" and lead["Technology"]["etf_tier"] == T.LAG
    assert lead["Technology"]["etf_tier_text"] == "Lagging" and lead["Technology"]["mismatch"] is True
    assert lead["Energy"]["etf_tier"] == T.LEAD and lead["Energy"]["mismatch"] is False
    lag = box(out, T.LAG)["sectors"][0]
    assert lag["sector"] == "Technology" and lag["mismatch"] is False and [r["symbol"] for r in lag["names"]] == ["DWN"]
    assert placed(out)["UPP"] == T.LEAD, "the ETF never moves the stock"
    assert {e["etf"] for e in out["sector_etfs"]} == {"XLK", "XLE"}
    assert not any(r["symbol"] in ("XLK", "XLE") for b in out["boxes"] for s in b["sectors"] for r in s["names"])


def test_NEGATIVE_an_etf_with_no_bars_an_unmapped_sector_and_no_sector_are_said_not_guessed():
    out = run(["UTL", "ODD", "NOS"], {"UTL": up(), "ODD": up(), "NOS": up()}, companies=COMP)
    secs = box(out, T.LEAD)["sectors"]
    by = {s["sector"]: s for s in secs}
    assert by["Utilities"]["etf"] == "XLU" and by["Utilities"]["etf_tier"] is None
    assert by["Utilities"]["mismatch"] is False and by["Utilities"]["etf_reason_text"] == "no saved daily bars"
    assert by["Shipping"]["etf"] is None and by["Shipping"]["etf_reason_text"] == "no sector ETF mapped"
    assert secs[-1]["sector"] == TB.NO_SECTOR and by[TB.NO_SECTOR]["etf"] is None
    assert out["coverage"]["no_sector"] == 1 and out["coverage"]["sector_etfs_placed"] == 0


def test_every_name_of_a_sector_is_kept_in_saved_order_past_the_focus_count():
    names = [f"T{i:02d}" for i in range(8)]
    comp = {s: {"sector": "Technology"} for s in names}
    out = run(names, {s: up() for s in names}, companies=comp)
    sec = box(out, T.LEAD)["sectors"][0]
    assert [r["symbol"] for r in sec["names"]] == names and sec["n"] == 8
    assert out["focus_n"] == LC.LUK_TIER_BOX_FOCUS_N == 5 and sec["n"] > out["focus_n"]


def test_sectors_with_more_names_come_first_and_the_theme_and_lists_ride_on_the_row():
    comp = {"A1": {"sector": "Energy"}, "B1": {"sector": "Technology"}, "B2": {"sector": "Technology"}}
    out = run([("A1", ["premarket", "potent"]), "B1", "B2"], {s: up() for s in comp}, companies=comp,
              theme_fn=lambda s: "space" if s == "A1" else None)
    secs = box(out, T.LEAD)["sectors"]
    assert [s["sector"] for s in secs] == ["Technology", "Energy"]
    a1 = secs[1]["names"][0]
    assert a1["theme"] == "space" and a1["lists"] == ["premarket", "potent"]


# ── prior tier: stored or nothing ──────────────────────────────────────────────────────────────────────────────
def test_the_prior_tier_is_the_newest_stored_one_before_the_as_of():
    docs = [{"symbol": "UPP", "facts": {"tier": "lag", "as_of": "2026-12-18"}},
            {"symbol": "UPP", "facts": {"tier": "mediocre", "as_of": "2026-12-22"}},
            {"symbol": "UPP", "facts": {"tier": "lag", "as_of": "2026-12-23"}},      # the same day: not prior
            {"symbol": "DWN", "facts": {"tier": "lead", "as_of": "2026-12-22"}},
            {"symbol": "SAM", "facts": {"tier": "lead", "as_of": "2026-12-22"}},
            {"symbol": "ZZZ", "facts": None}, {"symbol": "UPP", "facts": {"tier": "junk", "as_of": "2026-12-22"}}]
    out = run(["UPP", "DWN", "SAM", "NEW"], {"UPP": up(), "DWN": down(), "SAM": up(), "NEW": up()}, prior_docs=docs)
    rows = {r["symbol"]: r for b in out["boxes"] for s in b["sectors"] for r in s["names"]}
    assert (rows["UPP"]["prior_tier"], rows["UPP"]["prior_as_of"], rows["UPP"]["direction"]) == \
        ("mediocre", "2026-12-22", "up")
    assert rows["DWN"]["direction"] == "down" and rows["SAM"]["direction"] == "same"
    assert out["coverage"]["prior_stored"] == 3


def test_NEGATIVE_nothing_stored_means_no_prior_tier_and_no_direction():
    out = run(["NEW"], {"NEW": up()}, prior_docs=[])
    r = box(out, T.LEAD)["sectors"][0]["names"][0]
    assert r["prior_tier"] is None and r["prior_as_of"] is None and r["direction"] is None
    assert TB.direction_of(None, "lead") is None and TB.direction_of("lead", None) is None


# ── the saved lists and the clock ──────────────────────────────────────────────────────────────────────────────
def test_names_of_keeps_one_row_per_name_in_list_order():
    doc = {"premarket": [{"symbol": "aa"}, {"symbol": "BB"}], "leader": [{"symbol": "BB"}, {"symbol": "CC"}, {}],
           "potent": [{"symbol": "AA"}, "junk", {"symbol": ""}]}
    assert TB.names_of(doc) == [("AA", ["premarket", "potent"]), ("BB", ["premarket", "leader"]), ("CC", ["leader"])]
    assert TB.names_of(None) == [] and TB.names_of({}) == []


@pytest.mark.parametrize("now,want", [
    (datetime(2026, 12, 23, 16, 5, tzinfo=ET), date(2026, 12, 23)),      # after the close and the settle time
    (datetime(2026, 12, 23, 15, 59, tzinfo=ET), date(2026, 12, 22)),     # NEGATIVE: the session is still open
    (datetime(2026, 12, 23, 16, 0, 5, tzinfo=ET), date(2026, 12, 22)),   # NEGATIVE: closed, not yet settled
    (datetime(2026, 12, 24, 13, 5, tzinfo=ET), date(2026, 12, 24)),      # a half day closes at 13:00
    (datetime(2026, 12, 24, 12, 0, tzinfo=ET), date(2026, 12, 23)),
    (datetime(2026, 12, 25, 12, 0, tzinfo=ET), date(2026, 12, 24)),      # a holiday
    (datetime(2026, 12, 27, 9, 0, tzinfo=ET), date(2026, 12, 24)),       # a Sunday
])
def test_the_expected_session_is_the_newest_settled_close(now, want):
    assert TB.expected_session(now) == want


# ── build: reads only, OFF reads nothing ───────────────────────────────────────────────────────────────────────
class Boom:
    def __getattr__(self, name):
        raise AssertionError(f"the store was touched ({name}) while the switch is off")


class Cur(list):
    def sort(self, *a, **k):
        return self

    def limit(self, n):
        return self


class Coll:
    def __init__(self, docs):
        self.docs, self.calls = docs, []

    def find(self, q=None, proj=None):
        self.calls.append(q)
        return Cur(self.docs)


class Store:
    def __init__(self, screens, daily=()):
        self.screens, self._daily = (Coll(screens) if screens is not None else None), Coll(list(daily))

    def coll(self, name):
        return self._daily


SCREENS = [{"_id": "2026-12-23", "date": "2026-12-23", "premarket": [{"symbol": "UPP"}],
            "leader": [{"symbol": "DWN"}, {"symbol": "UPP"}], "potent": []}]
NOW = datetime(2026, 12, 23, 18, 0, tzinfo=ET)


def on(monkeypatch):
    monkeypatch.setattr(LC, "LUK_TIER_BOXES_ON", True)


def test_the_switch_ships_on_after_user_approval():
    assert LC.LUK_TIER_BOXES_ON is True


def test_off_reads_nothing(monkeypatch):
    monkeypatch.setattr(LC, "LUK_TIER_BOXES_ON", False)
    assert TB.build(store=Boom(), frames_fn=Boom(), companies_fn=Boom(), splits_fn=Boom()) == {"state": "off"}


def test_build_reads_the_saved_lists_the_members_and_their_sector_etfs(monkeypatch):
    on(monkeypatch)
    asked = {}

    def frames_fn(syms):
        asked["frames"] = list(syms)
        return {"UPP": up(), "DWN": down(), "XLK": down()}

    st = Store(SCREENS, daily=[{"symbol": "UPP", "facts": {"tier": "lag", "as_of": "2026-12-22"}}])
    out = TB.build(NOW, store=st, frames_fn=frames_fn, splits_fn=lambda s: {},
                   companies_fn=lambda s: {"UPP": {"sector": "Technology"}, "DWN": {"sector": "Technology"}})
    assert tuple(out) == TB.PAYLOAD_KEYS and out["state"] == "ok" and out["as_of"] == "2026-12-23"
    assert asked["frames"] == ["DWN", "UPP", "XLK"]
    assert out["source"]["key"] == "luk_screens" and out["source"]["date"] == "2026-12-23"
    assert "Pre-market 1, Leader 2, Potent 0" in out["source"]["text"]
    assert out["roster"]["state"] == "not_deployed"
    lead = box(out, T.LEAD)["sectors"][0]
    assert lead["names"][0]["symbol"] == "UPP" and lead["mismatch"] is True and lead["names"][0]["direction"] == "up"
    assert lead["names"][0]["lists"] == ["premarket", "leader"]
    assert tuple(lead["names"][0]) == TB.ROW_KEYS
    json.dumps(out)


def test_NEGATIVE_no_saved_list_or_no_bars_store_is_unavailable_never_an_empty_ok(monkeypatch):
    on(monkeypatch)
    for st in (Store([]), Store(None), Store([{"_id": "2026-12-23", "leader": []}])):
        out = TB.build(NOW, store=st, frames_fn=Boom(), companies_fn=lambda s: {}, splits_fn=lambda s: {})
        assert out["state"] == "unavailable" and "No saved Luk list" in out["fault_text"] and out["boxes"] == []
        assert tuple(out) == TB.PAYLOAD_KEYS

    def boom(_):
        raise RuntimeError("store down")
    out = TB.build(NOW, store=Store(SCREENS), frames_fn=boom, companies_fn=lambda s: {}, splits_fn=lambda s: {})
    assert out["state"] == "unavailable" and "could not be read" in out["fault_text"]


def test_NEGATIVE_failing_labels_and_splits_degrade_to_said_unknowns(monkeypatch):
    on(monkeypatch)

    def boom(_):
        raise RuntimeError("down")
    out = TB.build(NOW, store=Store(SCREENS), frames_fn=lambda s: {"UPP": up(), "DWN": down()},
                   companies_fn=boom, splits_fn=boom)
    assert out["state"] == "ok" and out["coverage"]["split_list_read"] is False
    assert out["coverage"]["no_sector"] == 2 and box(out, T.LEAD)["sectors"][0]["sector"] == TB.NO_SECTOR


# ── the route ──────────────────────────────────────────────────────────────────────────────────────────────────
def body(resp):
    return json.loads(resp.body)


def test_the_route_serves_off_when_disabled_and_unavailable_on_a_raising_build(monkeypatch):
    from chart_maps import api
    monkeypatch.setattr(LC, "LUK_TIER_BOXES_ON", False)
    assert body(_run_async(api.chart_maps_luk_tier_boxes())) == {"state": "off"}
    monkeypatch.setattr(LC, "LUK_TIER_BOXES_ON", True)

    def boom():
        raise RuntimeError("x")
    monkeypatch.setattr(TB, "build", boom)
    out = body(_run_async(api.chart_maps_luk_tier_boxes()))
    assert out["state"] == "unavailable" and out["boxes"] == []


# ── source guards ──────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_module_writes_nothing_fetches_nothing_and_signals_nothing():
    src = inspect.getsource(TB)
    for bad in ("insert_one", "insert_many", "update_one", "update_many", "replace_one", "delete_", "upsert",
                "requests", "httpx", "urllib", "fetch_frame", "warm(", "send_push", "notify(", "alpaca",
                "submit_order"):
        assert bad not in src, bad
    served = json.dumps(run(["UPP", "DWN", "MID", "NON"], {"UPP": up(), "DWN": down(), "MID": between()}))
    served += TB.rule_text() + TB.TIMING_NOTE + json.dumps(TB.unavailable("x"))
    assert not re.search("b" + "ounc", served, re.I)
    for word in ("A+", "entry", "buy now", "sell", "target", "stop"):
        assert word.lower() not in served.lower(), word
    assert "not a signal to buy or short" in TB.ORDER_NOTE


def test_NEGATIVE_the_luk_board_payload_and_the_tier_rule_are_untouched():
    from chart_maps.luk import tab as LT
    assert "tier_boxes" not in LT.PAYLOAD_KEYS and "tier_boxes" not in inspect.getsource(LT)
    assert "tier_boxes" not in inspect.getsource(T)


# ── the four 9 / 21 / 50 reads ride beside the row and never touch the tier (2026-12-28) ───────────────────────
def test_the_reads_are_beside_the_row_and_the_tier_does_not_read_them():
    """A long rise with a last-day dip: under the 9 and the 21, still above the 50 and the 150 → Leading."""
    dip = bars([50.0 + 0.5 * i for i in range(219)] + [152.0])
    out = run(["DIP", "UPP"], {"DIP": dip, "UPP": up(), "XLK": down()},
              companies={"DIP": {"sector": "Technology"}, "UPP": {"sector": "Technology"}})
    sec = box(out, T.LEAD)["sectors"][0]
    rows = {r["symbol"]: r for r in sec["names"]}
    d = rows["DIP"]["reads"]["daily"]
    sides = {e["span"]: e["side"] for e in d["emas"]}
    assert sides == {9: "below", 21: "below", 50: "above"} and rows["DIP"]["tier"] == T.LEAD
    assert d["basis_text"] == "daily completed bars" and d["as_of"] == EXP.isoformat() and d["lookback"] == 5
    assert rows["DIP"]["reads"]["weekly"]["basis_text"] == "weekly completed weeks"
    assert rows["UPP"]["reads"]["daily"]["order"]["text"] == "9 > 21 > 50"
    assert sec["etf_reads"]["daily"]["order"]["text"] == "50 > 21 > 9", "the sector ETF has its own reads"
    assert out["sector_etfs"][0]["reads"]["daily"]["state"] == "ok"


def test_NEGATIVE_an_unplaced_name_has_unknown_reads_except_a_short_history_which_keeps_what_it_can_prove():
    frames = {"SHT": up(n=120), "OLD": up(last=date(2026, 12, 22)),
              "CLF": bars([100.0 + 0.1 * i for i in range(200)] + [10.0 + 0.01 * i for i in range(20)])}
    out = run(["NON", "SHT", "OLD", "CLF"], frames, splits={})
    rows = {r["symbol"]: r for r in out["not_placed"]}
    for s in ("NON", "OLD", "CLF"):
        assert rows[s]["reads"]["daily"]["state"] == "unknown" and rows[s]["reads"]["weekly"]["state"] == "unknown"
        assert rows[s]["reads"]["daily"]["reason"] == rows[s]["reason_text"] if s != "NON" else True
    sht = rows["SHT"]["reads"]["daily"]
    assert rows["SHT"]["tier"] is None and sht["state"] == "ok" and sht["bars"] == 120
    assert all(e["value"] is not None for e in sht["emas"])


def test_NEGATIVE_the_tier_module_and_the_reads_module_do_not_know_each_other():
    from chart_maps import ema_reads as ER
    assert "ema_reads" not in inspect.getsource(T)
    code = re.sub(r'""".*?"""', "", inspect.getsource(ER), flags=re.S)
    assert "tier" not in code.lower()
    lead = bars([50.0 + 0.5 * i for i in range(219)] + [152.0])
    a = TB.read_name("AAA", lead, EXP, splits=None)
    assert a["tier"] == T.tier_of(a["close"], a["ema50"], a["ema150"]) == T.LEAD
