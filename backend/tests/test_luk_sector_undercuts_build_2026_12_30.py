"""chart_maps/luk/sector_undercuts_build.py — the child that reads the saved bars (spec undercut-tab §3.2, §3.5, U2,
2026-12-30). Synthetic scan, bars and names; every read is injected and sockets are refused.
"""
from __future__ import annotations

import json
import socket
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from chart_maps import ema_reads as ER
from chart_maps.luk import constants as LC
from chart_maps.luk import sector_undercuts as SU
from chart_maps.luk import sector_undercuts_build as SB2
from chart_maps.luk import sector_undercuts_view as SV
from rotation import tracker as RT
from tests.test_luk_sector_undercuts_rules_2026_12_30 import AS_OF, frame, rise, walk

ET = ZoneInfo("America/New_York")
SECTORS = ("Healthcare", "Energy", "Utilities", "Technology")   # stored order: leading first
NOW = datetime(2026, 12, 30, 10, 11, tzinfo=ET)


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a test reached for a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    from sepa import prices
    monkeypatch.setattr(prices, "load_prices", lambda *a, **k: pytest.fail("a price fetch"))


def meta(df):
    last = df.index[-1].date()
    return {"frame": df, "cached_at": datetime(last.year, last.month, last.day, 20, 0, tzinfo=ET).timestamp()}


def bars(closes, lows=None, **k):
    return meta(frame(closes, lows, **k))


UP = rise(200)                                                  # 50 → 149.5, half a point a day
# the last session dips under its 9 EMA and closes back above it
SAME_DAY = bars(UP[:-1] + [148.0], [c - 0.05 for c in UP[:-1]] + [145.0])
# back above on the 24th, the low of the 24th traded again on the 28th
FAILED = bars(UP[:-3] + [147.5, 145.0, 145.2], [c - 0.05 for c in UP[:-3]] + [144.0, 143.8, 144.5])
FAST = UP[:-5] + [149.0, 151.0, 153.5, 156.5, 160.0]            # moving away from every average
QUIET = bars(FAST, [c - 0.05 for c in FAST])
FALLING = bars([250 - c for c in UP[:-2]] + [104.0, 101.0], [249.9 - c for c in UP[:-2]] + [103.0, 100.5])

NAMES = {"HAAA": ("Healthcare", SAME_DAY), "HBBB": ("Healthcare", FAILED), "HCCC": ("Healthcare", QUIET),
         "ENAA": ("Energy", FALLING), "ENBB": ("Energy", SAME_DAY), "TAAA": ("Technology", SAME_DAY), "TBBB": ("Technology", FAILED),
         "NONE": (None, SAME_DAY), "ODDD": ("Odd Sector", SAME_DAY)}


def rotation(**k):
    rows = [{"group": s, "rel_5d": v5, "rel_21d": v21, "rel_window": -i} for i, (s, v5, v21) in enumerate(
        zip(SECTORS, (1.0, 4.0, None, -2.0), (3.0, 2.0, 1.0, 0.0)))]
    by = {s: {**({"sector": x} if x else {}), "industry": "Widgets"} for s, (x, _m) in NAMES.items()}
    return {"payload": {"as_of": "2026-12-29", "start": "2026-06-01", "sectors": rows, "leaders": ["Healthcare"], "laggards": ["Technology"],
                        "industries": [{"group": "Widgets", "rel_5d": 0.5, "n": 30}], "members": {"by_symbol": by},
                        "sampled": {"Healthcare": {"of": 90, "used": 40}}, **k}, "built_at_iso": "2026-12-29T16:32:00-05:00"}


def world(**k):
    out = {s: m for s, (_x, m) in NAMES.items()}
    out.update({e: bars(*walk(200, i)) for i, e in enumerate(RT.SECTOR_ETF.values())})
    out["QQQ"] = bars(rise(200, 400.0, 1.0))
    return {**out, **k}


def build(scope="long", *, doc=None, frames=None, splits=None, bands=None, as_of=AS_OF):
    asked: list = []

    def frames_fn(want):
        asked.append(list(want))
        return frames if frames is not None else world()
    got = SB2.build(scope, as_of, rotation_fn=lambda: doc or rotation(), frames_fn=frames_fn,
                    splits_fn=splits or (lambda want: {}),
                    bands_fn=bands or (lambda want: (date(2026, 12, 30), {"HAAA": {"bands": [
                        {"kind": "supply", "lo": 160.0, "hi": 161.0, "touches": 3, "strength": 5}]}})))
    assert len(asked) <= 1, "one bars find"
    return got


def rows(got):
    return {r["symbol"]: r for r in got["rows"]}


# ── the universe ───────────────────────────────────────────────────────────────────────────────────────────────
def test_leading_and_mediocre_all_in_lagging_only_in_its_own_list():
    long_, lag = build(), build("lagging")
    assert set(rows(long_)) == {"HAAA", "HBBB", "HCCC", "ENAA", "ENBB"} and set(rows(lag)) == {"TAAA", "TBBB"}
    assert {r["tier"] for r in lag["rows"]} == {"lag"} and rows(long_)["ENAA"]["tier"] == "mediocre"
    assert long_["counts"] == {"names": 5, "stale": 0, "no_sector": 1, "tier_unknown": 1, "splits_read": True}
    assert long_["elsewhere"] == {"NONE": [None, None], "ODDD": ["Odd Sector", None], "TAAA": ["Technology", "lag"],
                                  "TBBB": ["Technology", "lag"]}


def test_no_strength_gate_a_falling_mediocre_name_is_listed_with_its_numbers():
    r = rows(build())["ENAA"]
    assert r["own_tier"] == "lag" and [x["n"] for x in r["rs"]] == [5, 10, 21] and r["rs"][2]["vs_qqq"] < 0
    assert SU.trend(r["reads"]["daily"], None)["key"] == "weakening"


@pytest.mark.parametrize("change", [{"leaders": []}, {"laggards": None}, {"leaders": None, "laggards": None}])
def test_without_its_two_lists_the_answer_is_an_error_never_an_empty_ok(change):
    for scope in ("long", "lagging"):
        assert build(scope, doc=rotation(**change)) == {"error": SB2.NO_TIERS, "scope": scope, "as_of": "2026-12-29"}


@pytest.mark.parametrize("doc", [{"payload": {}}, rotation(members={}), rotation(sectors=[])])
def test_without_a_scan_the_answer_is_an_error(doc):
    assert build(doc=doc)["error"] == SB2.NO_SCAN


def test_a_database_fault_is_never_worded_as_no_stored_scan(monkeypatch):
    from sepa import context_refresh as MC

    class Coll:
        def __init__(self, doc=None, exc=None):
            self.doc, self.exc = doc, exc

        def find_one(self, *a, **k):
            if self.exc:
                raise self.exc
            return self.doc
    said = {}
    for key, coll in (("no handle", None), ("a raise", Coll(exc=RuntimeError("down"))), ("not a scan", Coll({"_id": "rotation"})),
                      ("none", Coll())):
        monkeypatch.setattr(MC, "_coll", lambda c=None, coll=coll: c if c is not None else coll)
        said[key] = SB2.build("long", AS_OF)["error"]
    assert said == {"no handle": SB2.NO_STORE, "a raise": SB2.NO_STORE, "not a scan": SB2.NO_STORE, "none": SB2.NO_SCAN}
    assert SB2.NO_STORE == "The store is not readable."


def test_an_undercut_on_the_first_day_of_a_new_week_is_not_swallowed():
    """The shape of MBX on 2026-12-28 and 12-29: under the old week's low, above the new one, then a dip under the new one that
    closes back above, and its low traded again the next day."""
    c = [120.0] * 180 + [73.0] * 12 + [72.8, 73.0, 71.0, 70.1, 69.8, 69.55, 68.44, 67.9]
    lo = [x - 0.4 for x in c[:-8]] + [72.2, 72.0, 70.6, 69.4, 68.38, 68.9, 67.41, 67.17]
    then = SB2.read_name(bars(c, lo), AS_OF)["daily"]
    ev = then["events"]["pwl"]
    assert (ev["state"], ev["undercut_day"], ev["failed_day"]) == ("failed", "2026-12-28", "2026-12-29")
    assert (ev["level"], ev["low"], ev["known_day"]) == (68.38, 67.41, "2026-12-24")
    assert (then["state"], then["kind"]) == ("failed", "pwl")


def test_unreadable_or_empty_bars_are_an_error():
    def down(want):
        raise RuntimeError("store")
    got = SB2.build("long", AS_OF, rotation_fn=rotation, frames_fn=down, splits_fn=lambda w: {}, bands_fn=lambda w: (None, {}))
    assert got["error"] == SB2.NO_BARS and build(frames={})["error"] == SB2.NO_BARS


# ── one name ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_states_of_the_synthetic_names():
    got = rows(build())
    a, b = got["HAAA"]["daily"], got["HBBB"]["daily"]
    assert (a["state"], a["session"]) == ("forming", "2026-12-29") and a["events"]["ema9"]["low"] == 145.0
    head = a["events"][a["kind"]]
    assert head["reclaim_close"] == 148.0 and head["low_as_of"] is True and head["known_day"] in ("2026-12-28", "2026-12-24")
    assert b["state"] == "failed" and got["HCCC"]["daily"]["state"] == "quiet"
    assert ER.RISING == got["HBBB"]["reads"]["daily"]["emas"][2]["slope"], "a rising 50 did not save it"


def test_stale_short_split_and_missing_names_have_a_reason_and_no_state():
    old = bars(UP, end=date(2026, 12, 22))
    short = bars(UP[:30])
    cliff = bars(UP[:-20] + [c / 10 for c in UP[-20:]])
    frames = world(HAAA=old, HBBB=short, HCCC=cliff)
    del frames["ENBB"]
    got = build(frames=frames)
    why = {s: r.get("stale") for s, r in rows(got).items()}
    assert why["HAAA"] == f"{ER.STALE} (2026-12-22, expected 2026-12-29)" and why["ENBB"] == ER.NO_SAVED_BARS
    assert why["HBBB"] == "history too short: 50 completed sessions needed, 30 on file" and why["HCCC"] and why["ENAA"] is None
    assert got["counts"]["stale"] == 4 and all("daily" not in r for r in got["rows"] if "stale" in r)


def test_a_bar_saved_before_the_close_is_not_a_completed_one():
    m = dict(SAME_DAY, cached_at=datetime(2026, 12, 29, 15, 0, tzinfo=ET).timestamp())
    assert rows(build(frames=world(HAAA=m)))["HAAA"]["stale"] == ER.NOT_CLOSED


def test_no_lookahead_bars_after_the_asked_session_change_nothing():
    earlier = date(2026, 12, 28)
    c, lo = walk(200, 5)
    m = bars(c, lo)
    wild = bars(c[:-1] + [c[-1] * 3], lo[:-1] + [0.5])
    cut = bars(c[:-1], lo[:-1], end=earlier)
    a, b, x = (SB2.read_name(k, earlier) for k in (m, wild, cut))
    assert a == b == x and a["close"] == c[-2]


def test_a_gap_in_the_last_complete_week_leaves_the_two_weekly_levels_unknown():
    c, lo = walk(200, 5)
    r = SB2.read_name(bars(c, lo, skip=(date(2026, 12, 22),)), AS_OF)
    assert r["next"]["wema9"] is None and r["next"]["pwl"] is None and r["next"]["ema21"] is not None
    assert r["daily"]["events"]["wema9"] is None or r["daily"]["events"]["wema9"]["undercut_day"] < "2026-12-28"


def test_relative_returns_against_qqq_and_the_whole_sector():
    got = rows(build())
    own = {s: RT.trailing_return([{"c": x} for x in NAMES[s][1]["frame"]["close"]], 5) for s in ("HAAA", "HBBB", "HCCC")}
    mid = sorted(own.values())[1]
    qqq = RT.trailing_return([{"c": x} for x in rise(200, 400.0, 1.0)], 5)
    r = got["HAAA"]["rs"][0]
    assert r["vs_sector"] == pytest.approx(own["HAAA"] - mid) and r["vs_qqq"] == pytest.approx(own["HAAA"] - qqq)


def test_an_unread_qqq_leaves_the_comparison_unknown_never_zero():
    frames = world()
    del frames["QQQ"]
    got = build(frames=frames)
    assert got["qqq"] == {"ok": False, "reason": ER.NO_SAVED_BARS}
    assert {x["vs_qqq"] for r in got["rows"] for x in r["rs"]} == {None}


def test_bands_volume_and_a_failed_side_read():
    got = rows(build())
    assert got["HAAA"]["bands"] == [{"kind": "supply", "lo": 160.0, "hi": 161.0, "touches": 3}] and got["HBBB"]["bands"] is None
    assert got["HAAA"]["rvol"] == pytest.approx(1.0) and got["HAAA"]["prev_close"] == UP[-2]
    none = bars(UP, volume=[1.0] * 199 + [float("nan")])
    assert rows(build(frames=world(HCCC=none)))["HCCC"]["rvol"] is None

    def down(want):
        raise RuntimeError("store")
    got = build(splits=down, bands=down)
    assert got["counts"]["splits_read"] is False and got["bands_day"] is None and rows(got)["HAAA"]["bands"] is None


def test_an_order_block_traded_through_since_is_not_offered(monkeypatch):
    from supply_demand import smc
    m = QUIET
    df = m["frame"]
    n = len(df)
    lows = [float(x) for x in df["low"]]
    blocks = [{"idx": n - 30, "lo": lows[n - 30], "hi": lows[n - 30] + 0.2}, {"idx": n - 3, "lo": lows[-3], "hi": 999.0},
              {"idx": n - 60, "lo": lows[n - 60], "hi": lows[n - 60] + 0.2}, {"idx": 5, "lo": 60.0, "hi": 60.5}]
    monkeypatch.setattr(smc, "order_blocks", lambda *a, **k: blocks)
    got = SB2.read_name(m, AS_OF)["obs"]
    assert [b["day"] for b in got] == [df.index[n - 30].date().isoformat(), df.index[n - 60].date().isoformat()], (
        "nearest first; not one above the close, not one whose low was traded under")


# ── the sectors ────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_sector_block_ranks_the_stored_rows_and_the_funds():
    got = {s["name"]: s for s in build()["sectors"]}
    assert [s["name"] for s in build()["sectors"]] == list(SECTORS)
    assert (got["Energy"]["rank_5"], got["Healthcare"]["rank_5"], got["Utilities"]["rank_5"]) == (1, 2, None)
    assert got["Healthcare"]["rank_21"] == 1 and got["Healthcare"]["of"] == 4 and got["Healthcare"]["names_n"] == 3
    ten = {s: RT.trailing_return([{"c": x} for x in world()[RT.SECTOR_ETF[s]]["frame"]["close"]], LC.LUK_SECTOR_UC_MID_LEG)
           for s in SECTORS}
    assert [s for s in sorted(ten, key=lambda s: -ten[s])] == [s for s in sorted(SECTORS, key=lambda s: got[s]["rank_10"])]
    assert got["Healthcare"]["etf"] == "XLV" and got["Healthcare"]["etf_tier"] in ("lead", "mediocre", "lag")


def test_the_legs_are_the_named_ones():
    assert SB2.legs() == (RT.WINDOW_FAST, LC.LUK_SECTOR_UC_MID_LEG, RT.WINDOW_SHORT) == (5, 10, 21)


# ── the line it prints ─────────────────────────────────────────────────────────────────────────────────────────
def test_main_prints_one_json_line_the_view_can_serve(monkeypatch, capsys):
    real = SB2.build

    def fake(scope, as_of):
        print("a stray line from a library")
        return real(scope, as_of, rotation_fn=rotation, frames_fn=lambda w: world(), splits_fn=lambda w: {}, bands_fn=lambda w: (None, {}))
    monkeypatch.setattr(SB2, "build", fake)
    assert SB2.main(["--scope", "long", "--as-of", "2026-12-29"]) == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 1
    entry = json.loads(out)
    served = SV.build_payload("long", True, now=NOW, entry=entry, qqq=None,
                              stored={"aplus": [], "reads": [], "events": None, "read_at": {"aplus": NOW, "reads": NOW}, "fault": None})
    by = {g["key"]: [r["symbol"] for r in g["rows"]] for g in served["groups"]}
    assert by["forming"] == ["HAAA", "ENBB"] and "HBBB" in by["failed"] and served["counts"]["names"] == 5
    c = served["counts"]
    assert c["listed"] + c["quiet"] + c["back_long"] == c["names"]
    assert [x["name"] for x in served["left_out"]["lagging"]] == ["Technology"] and json.dumps(served, allow_nan=False)


def test_a_number_that_is_not_one_is_null():
    assert SB2._plain({"a": float("nan"), 5: [float("inf"), 1, True, "x", None, date(2026, 1, 2)]}) == {
        "a": None, "5": [None, 1, True, "x", None, "2026-01-02"]}


def test_a_wrong_scope_is_refused():
    with pytest.raises(SystemExit):
        SB2.main(["--scope", "everything", "--as-of", "2026-12-29"])


# ── replay: a list read as of a day is the list built from bars that end on it ─────────────────────────────────
def test_replay_each_day_reads_the_same_from_longer_bars():
    for seed in range(6):
        c, lo = walk(200, 700 + seed)
        full = bars(c, lo)
        days = [t.date() for t in full["frame"].index]
        for back in range(1, 7):
            cut = bars(c[:-back], lo[:-back], end=days[-1 - back])
            assert SB2.read_name(full, days[-1 - back]) == SB2.read_name(cut, days[-1 - back]), (seed, back)
