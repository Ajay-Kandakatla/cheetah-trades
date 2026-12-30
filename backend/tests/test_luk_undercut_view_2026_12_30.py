"""chart_maps/luk/undercut_view.py + GET /chart-maps/undercut (spec luk-undercut §3.4, W3, 2026-12-30).

Stored docs in, the frozen fixture out. In-memory collection, fixed clock, synthetic names, sockets refused.
"""
from __future__ import annotations

import asyncio
import copy
import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps import api as API
from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.luk import undercut as U
from chart_maps.luk import undercut_store as US
from chart_maps.luk import undercut_view as UV
from tests.test_gajjala_store import FakeColl

ET, UTC = ZoneInfo("America/New_York"), timezone.utc
D, D1 = "2026-12-30", "2026-12-29"
BOTH, LUK, GOLD = ["luk_pass", "golden_cross"], ["luk_pass"], ["golden_cross"]
FIX = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "__fixtures__" /
                  "luk_undercut_2026_12_30.json").read_text(encoding="utf-8"))
BUILD_COUNTS = {"scanned_n", "stale_n", "no_bars_n"}             # how much of the stock list the board's build judged


@pytest.fixture(autouse=True)
def _on_and_offline(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a test reached for a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", True)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", ("luk_pass", "golden_cross"))   # ships ("luk_pass",): the shadow-fixes file


def at(hm: str, day: str = D) -> datetime:
    return datetime.fromisoformat(f"{day}T{hm if len(hm) > 5 else hm + ':00'}").replace(tzinfo=ET)


NOW = at("10:12")


# ── the stored docs behind the fixture ─────────────────────────────────────────────────────────────────────────
def slopes(*words, as_of=D1):
    return {"slopes": {n: {"word": w, "chg_pct": None} for n, w in zip(("9", "21", "50"), words)},
            "slopes_as_of": as_of, "slopes_lookback": 5}


def sector(name, industry, tone, group):
    return {"name": name, "industry": industry, "heat": {"tone": tone, "grain": "industry", "group": group,
                                                         "rel_pct": -6.25, "window": "5d", "as_of": D1}}


NO_SECTOR = {"name": None, "industry": None, "heat": None}
QQQ = {"state": "ok", "bar_t": "10:05", "close": 512.4, "vwap": 511.9, "side": "above", "why": None}
NO_QQQ = {"state": "unavailable", "bar_t": None, "close": None, "vwap": None, "side": None, "why": "HTTP 500"}
SEMIS = {**slopes("rising", "rising", "flat"), "qqq": QQQ,
         "sector": sector("Technology", "Semiconductors", "cold", "Semiconductors")}
ENERGY = {**slopes("falling", "rising", "rising"), "sector": sector("Energy", None, "hot", "Energy"), "qqq": QQQ}
BLANK = {**slopes("unknown", "unknown", "unknown", as_of=None), "sector": NO_SECTOR, "qqq": NO_QQQ}


def ev(sym, kind, stage, hm, close, level, *, lag=240, late=False, cohorts=LUK, ctx=BLANK, inval=None, breach=None, day=D):
    five = stage in ("confirm_5m", "unconfirmed_5m")
    as_of = {"vwap": f"{day} {hm}", "orl": f"{day} 09:31"}.get(kind, D1)
    bar = f"{day} {hm}"
    seen = at(hm, day) + timedelta(seconds=lag)
    return {"_id": U.event_id(day, sym, kind, stage), "rec": "event", "schema": 1, "date": day, "symbol": sym,
            "cohorts": list(cohorts), "kind": kind, "family": U.FAMILY[kind], "stage": stage,
            "bar_frame": "1d" if stage == U.DAILY_STAGE else ("5m" if five else "1m"), "bar_t": bar, "bar_close": close,
            "level": level, "level_src": U.LEVEL_SRC[kind], "level_as_of": as_of, "level_moves": kind == "vwap",
            "breach_t": breach or bar, "reclaim_t": None, "inval_level": inval, "inval_src": "lod" if inval else None,
            "split_checked": True, "pass_at": None, "seen_at": seen.isoformat(), "lag_sec": lag, "late": late,
            "context": copy.deepcopy(ctx), "at": seen.astimezone(UTC)}


def fixture_events() -> list:
    return [
        ev("AAA", "ema21", "breach", "09:58", 41.3, 41.4183, lag=180, ctx=SEMIS),
        ev("AAA", "ema21", "reclaim_1m", "10:07", 41.52, 41.4183, lag=271, ctx=SEMIS, inval=40.87, cohorts=BOTH),
        ev("AAA", "ema21", "confirm_5m", "10:10", 41.61, 41.4183, lag=91, ctx=SEMIS, inval=40.87, cohorts=BOTH),
        ev("BBB", "pdl", "breach", "09:46", 18.02, 18.1, lag=26 * 60, late=True),
        ev("BBB", "pdl", "reclaim_1m", "10:08", 18.16, 18.1, inval=17.95),
        ev("BBB", "vwap", "breach", "09:44", 18.1, 18.22, lag=28 * 60, late=True),
        ev("BBB", "vwap", "reclaim_1m", "10:09", 18.24, 18.203, lag=180, inval=17.95),
        ev("CCC", "ema9", "breach", "10:08", 76.88, 77.05, ctx=ENERGY),
        ev("CCC", "pdl", "breach", "10:08", 76.88, 77.05, ctx=ENERGY),
        ev("DDD", "orl", "breach", "09:41", 9.8, 9.91, lag=300),
        ev("DDD", "orl", "reclaim_1m", "09:52", 9.95, 9.91, lag=240, inval=9.72),
        ev("DDD", "orl", "unconfirmed_5m", "09:55", 9.74, 9.91, lag=60, inval=9.72),
        ev("DDD", "orl", "invalidated", "09:54", 9.7, 9.91, lag=120, inval=9.72),
        ev("EEE", "ema21", U.DAILY_STAGE, "16:00", 29.8, 30.1, lag=43320, late=None, cohorts=GOLD, day=D1,
           ctx={**ENERGY, "qqq": None}),
        ev("FFF", "ema9", U.DAILY_STAGE, "16:00", 111.95, 112.4, lag=43320, late=None, cohorts=GOLD, day=D1,
           ctx={**slopes("rising", "rising", "rising"), "sector": NO_SECTOR, "qqq": None})]


def _k(read, why=None, un=0, under=0):
    return {"read_n": read, "unavailable": {why: un} if un else {}, "under_since_open_n": under}


def fixture_status() -> dict:
    return {"_id": "status", "rec": "status", "schema": 1, "date": D, "at": at("10:11:08").astimezone(UTC),
            "written_at": at("10:11:31").astimezone(UTC), "state": "ok", "error": None, "bars_through": f"{D} 10:10",
            "split_checked": True, "split_names": [], "last_read": {"AAA": "10:11", "BBB": "10:11", "CCC": "10:11", "DDD": "09:56"},
            "cohorts": {
                "luk_pass": {"state": "ok", "error": None, "n": 93, "asked_n": 95, "names_read": ["AAA", "BBB", "CCC"],
                             "kinds": {"ema9": _k(74, "ema_unknown", 19, 21), "ema21": _k(74, "ema_unknown", 19, 24),
                                       "ema50": _k(72, "ema_unknown", 21, 30), "vwap": _k(93, under=6),
                                       "pdl": _k(75, "no_daily_facts", 18, 9), "orl": _k(88, "no_first_candle", 5)}},
                "golden_cross": {"state": "ok", "error": None, "n": 37, "names_read": ["AAA"], "daily_read_n": 37,
                                 "daily_unavailable": {}, "kinds": {k: _k(1) for k in U.KINDS},
                                 "sides": {"AAA": {"9": "above", "21": "above", "50": "above"},
                                           "EEE": {"9": "below", "21": "below", "50": "above"},
                                           "FFF": {"9": "below", "21": "above", "50": "above"}}}},
            "extra_bars": None, "new": {}, "write_failed_n": 0, "read_errors": [], "wall_ms": 1840}


def members_doc(n=37) -> dict:
    first = [("AAA", "2026-12-29"), ("EEE", "2026-12-28"), ("FFF", "2026-12-23")]
    rest = [(f"X{i:02d}", "2026-12-22") for i in range(n - 3)]
    return {"_id": f"members|golden_cross|{D}", "rec": "members", "schema": 1, "date": D, "cohort": "golden_cross", "as_of": D1,
            "built_at": at("04:01").astimezone(UTC), "scanned_n": 2740, "stale_n": 8, "no_bars_n": 0, "short_history_n": 52,
            "fired_n": 41, "floor_usd": 10_000_000,
            "members": [{"symbol": s, "cross_date": d, "sessions_ago": 0} for s, d in first + rest]}


def coll(*, events=None, status=None, members=None) -> FakeColl:
    docs = fixture_events() if events is None else list(events)
    docs += [fixture_status()] if status is None else [status] if status else []
    docs += [members_doc()] if members is None else [members] if members else []
    return FakeColl(docs)


def counts_on_golden_only(payload: dict) -> dict:
    """`payload` itself: the three build counts must sit on the Golden Cross entry and nowhere else."""
    for c in payload["cohorts"]:
        assert BUILD_COUNTS & set(c) == (BUILD_COUNTS if c["key"] == "golden_cross" else set())
    return payload


def rows_of(part) -> dict:
    return {g["stage"]: [(r["symbol"], r["kind"]) for r in g["rows"]] for g in part["groups"] if g["rows"]}


# ── the fixtures, field by field ───────────────────────────────────────────────────────────────────────────────
def test_the_luk_list_payload_is_the_fixture():
    assert counts_on_golden_only(UV.build(coll=coll(), now=NOW)) == FIX["luk_pass"]


def test_the_golden_cross_payload_is_the_fixture_with_every_member():
    got = counts_on_golden_only(UV.build("golden_cross", coll=coll(), now=NOW))
    assert len(got["members"]["rows"]) == 37                    # the fixture shows 3 of them, the page gets all
    assert {r["intraday"] for r in got["members"]["rows"][1:]} == {"no_bars"}
    got["members"]["rows"] = got["members"]["rows"][:3]
    assert got == FIX["golden_cross"]


def test_the_never_run_payload_is_the_fixture():
    assert counts_on_golden_only(UV.build(coll=FakeColl(), now=NOW)) == FIX["never_run"]


def test_the_fixture_holds_the_build_counts_on_the_golden_cross_entry_only():
    for key in ("luk_pass", "golden_cross", "never_run"):
        counts_on_golden_only(FIX[key])


def test_the_build_counts_are_served_for_the_strip():
    doc = {**members_doc(), "no_bars_n": 2100, "scanned_n": 2740, "stale_n": 0}
    gold = UV.build(coll=coll(members=doc), now=NOW)["cohorts"][1]
    assert (gold["scanned_n"], gold["no_bars_n"], gold["stale_n"]) == (2740, 2100, 0)
    assert "not judged" not in gold["text"]
    none = UV.build(coll=FakeColl(), now=NOW)["cohorts"][1]
    assert (none["scanned_n"], none["no_bars_n"], none["stale_n"]) == (None, None, None)


# ── last known ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_name_the_last_read_dropped_leaves_every_count():
    st = fixture_status()
    st["cohorts"]["luk_pass"]["names_read"] = ["BBB", "CCC"]
    st["cohorts"]["golden_cross"]["names_read"] = []
    got = UV.build(coll=coll(status=st), now=NOW)
    assert "confirm_5m" not in rows_of(got["main"])
    lk = got["main"]["last_known"]
    assert [(r["symbol"], r["stage"], r["last_read_text"]) for r in lk["rows"]] == [
        ("AAA", "confirm_5m", "last read 10:11 ET"), ("DDD", "invalidated", "last read 09:56 ET")]
    assert next(k for k in got["kinds"] if k["key"] == "ema21")["names_n"] == 0
    assert got["summary_text"].startswith("Luk list at 10:11, names: 0 first 5-min close above · 1 reclaimed")


def test_a_name_now_read_only_as_golden_cross_is_not_on_the_luk_list():
    st = fixture_status()                                       # AAA's stored rows carry both tags
    st["cohorts"]["luk_pass"]["names_read"] = ["BBB", "CCC"]
    luk, gold = (UV.build(c, coll=coll(status=st), now=NOW) for c in ("luk_pass", "golden_cross"))
    assert "confirm_5m" not in rows_of(luk["main"]) and "AAA" in [r["symbol"] for r in luk["main"]["last_known"]["rows"]]
    assert rows_of(gold["main"])["confirm_5m"] == [("AAA", "ema21")]
    for got in (luk, gold):
        assert got["summary_text"].startswith("Luk list at 10:11, names: 0 first 5-min close above")


# ── the one find of the page ───────────────────────────────────────────────────────────────────────────────────
class Projecting(FakeColl):
    """Hands back only what the projection names, as Mongo does, and keeps the queries."""

    def __init__(self, docs):
        super().__init__(docs)
        self.asked = []

    def find(self, q=None, projection=None):
        self.asked.append((q, projection))
        return [{k: v for k, v in d.items() if projection.get(k)} for d in super().find(q)]


def test_the_page_reads_the_day_before_for_its_daily_rows_only():
    old = [ev("OLD", "pdl", "breach", "10:08", 1, 2, day=D1), ev("OLD", "vwap", "breach", "10:08", 1, 2, day=D1),
           ev("OLD", "ema9", U.DAILY_STAGE, "16:00", 1, 2, day="2026-12-28", cohorts=GOLD)]
    c = Projecting(coll(events=fixture_events() + old).docs.values())
    assert counts_on_golden_only(UV.build(coll=c, now=NOW)) == FIX["luk_pass"], "the projection holds every field the page draws"
    (q, fields), = c.asked
    assert q == {"rec": "event", "$or": [{"date": D}, {"date": D1, "stage": "daily_close_under"}]}
    assert fields == {"_id": 0, **{f: 1 for f in US.SERVED_FIELDS}}
    got = US.events(c, NOW.date(), D1)
    assert len(got) == 15 and not [e for e in got if e["symbol"] == "OLD"]


# ── counts, order, filters ─────────────────────────────────────────────────────────────────────────────────────
def test_counts_are_names_and_vwap_stays_apart():
    got = UV.build(coll=coll(), now=NOW)
    breach = got["main"]["groups"][3]
    assert (breach["stage"], breach["names_n"], breach["rows_n"]) == ("breach", 1, 2)
    assert not any(k == "vwap" for rows in rows_of(got["main"]).values() for _s, k in rows)
    only = UV.build(kind="vwap", coll=coll(), now=NOW)
    assert rows_of(only["main"]) == {"reclaim_1m": [("BBB", "vwap")]} and only["vwap"] is None
    one = UV.build(kind="pdl", coll=coll(), now=NOW)
    assert rows_of(one["main"]) == {"reclaim_1m": [("BBB", "pdl")], "breach": [("CCC", "pdl")]} and one["vwap"] is None
    assert one["kinds"] == got["kinds"] == only["kinds"], "the chips ignore the filter"
    assert one["summary_text"] == got["summary_text"]


def test_steps_follow_the_clock_and_the_group_the_furthest_stage():
    row = UV.build(coll=coll(), now=NOW)["main"]["last_known"]["rows"][0]
    assert row["stage"] == "invalidated"
    assert [s["stage"] for s in row["steps"]] == ["breach", "reclaim_1m", "invalidated", "unconfirmed_5m"]


def test_a_missing_earlier_stage_is_simply_absent():
    got = UV.build(coll=coll(events=[ev("BBB", "pdl", "reclaim_1m", "10:08", 18.16, 18.1, inval=17.95)]), now=NOW)
    assert [s["stage"] for s in got["main"]["groups"][1]["rows"][0]["steps"]] == ["reclaim_1m"]


def test_newest_bar_first_then_symbol_then_level():
    evs = [ev("CCC", "pdl", "breach", "10:08", 1, 2), ev("CCC", "ema9", "breach", "10:08", 1, 2),
           ev("BBB", "orl", "breach", "10:08", 1, 2), ev("AAA", "orl", "breach", "10:02", 1, 2)]
    assert rows_of(UV.build(coll=coll(events=evs), now=NOW)["main"])["breach"] == [
        ("BBB", "orl"), ("CCC", "ema9"), ("CCC", "pdl"), ("AAA", "orl")]


def test_a_group_is_capped_and_full_shows_every_row(monkeypatch):
    names = [f"N{i}" for i in range(5)]
    st = fixture_status()
    st["cohorts"]["luk_pass"]["names_read"] = names
    c = coll(events=[ev(s, "orl", "breach", "10:08", 1, 2) for s in names], status=st)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ROWS_SHOWN", 2)
    g = UV.build(coll=c, now=NOW)["main"]["groups"][3]
    assert (len(g["rows"]), g["more_n"], g["rows_n"], g["names_n"]) == (2, 3, 5, 5)
    g = UV.build(full=True, coll=c, now=NOW)["main"]["groups"][3]
    assert (len(g["rows"]), g["more_n"]) == (5, 0)


@pytest.mark.parametrize("cohort,kind", [("", ""), ("nope", "nope"), (None, None), ("LUK_PASS", "EMA9")])
def test_negative_an_unknown_choice_is_the_default(cohort, kind):
    got = UV.build(cohort, kind, coll=coll(), now=NOW)
    assert (got["cohort"], got["kind"]) == ("luk_pass", "")


@pytest.mark.parametrize("sec,text", [(29, "seen under 1 min after the bar"), (30, "seen 1 min after the bar"),
                                      (119 * 60, "seen 119 min after the bar"), (120 * 60, "seen 2 h 00 min after the bar"),
                                      (None, None)])
def test_lag_words(sec, text):
    assert UV._lag(sec, "bar") == text


# ── a split that became known later ────────────────────────────────────────────────────────────────────────────
def test_a_chain_on_an_old_price_scale_says_it_is_not_continued():
    st = {**fixture_status(), "split_names": ["BBB"]}
    evs = [{**e, "split_checked": e["symbol"] != "BBB"} for e in fixture_events()]
    c = coll(events=evs, status=st)
    before = copy.deepcopy(c.docs)
    got = UV.build(coll=c, now=NOW)
    pdl = got["main"]["groups"][1]["rows"][0]
    assert (pdl["symbol"], pdl["kind"], pdl["inval_text"]) == ("BBB", "pdl", "price scale changed: not continued")
    assert pdl["level"] == 18.1, "the stored numbers stay"
    vwap = got["vwap"]["groups"][1]["rows"][0]
    assert vwap["inval_text"].startswith("invalidation level $17.95"), "today's own bars: the VWAP chain goes on"
    others = [r for g in got["main"]["groups"] for r in g["rows"] if r["symbol"] != "BBB"]
    assert others and all(r["inval_text"] != UV.SCALE_CHANGED for r in others)
    assert c.docs == before and c.writes == 0


def test_negative_an_unchecked_row_with_no_known_split_is_not_marked():
    evs = [{**e, "split_checked": False} for e in fixture_events()]
    assert UV.SCALE_CHANGED not in json.dumps(UV.build(coll=coll(events=evs), now=NOW), ensure_ascii=False)


# ── cron never ran, stopped, failed ────────────────────────────────────────────────────────────────────────────
def test_events_without_a_status_are_last_known_and_never_called_nothing():
    got = UV.build(coll=coll(status=False), now=NOW)
    assert got["state"] == "ok" and got["run"] is None and got["summary_text"] is None and got["empty_text"] is None
    assert rows_of(got["main"]) == {} and got["main"]["last_known"]["names_n"] == 4


def test_a_status_without_events():
    got = UV.build(coll=coll(events=[]), now=NOW)
    assert got["empty_text"] == "No undercut recorded yet today." and got["run"]["stale"] is False


def test_no_members_doc():
    got = UV.build("golden_cross", coll=coll(members=False), now=NOW)
    assert got["members"] is None and got["cohorts"][1]["n"] is None
    assert got["summary_text"].endswith("Golden Cross: board not read · 2 new daily closes under an EMA on 12-29")


def test_a_status_of_an_earlier_day_is_no_run():
    got = UV.build(coll=coll(events=[], status={**fixture_status(), "date": D1}), now=NOW)
    assert got["run"] is None and got["empty_text"] == "No read yet this session."


def test_before_the_open():
    st = {**fixture_status(), "bars_through": None, "at": at("04:06").astimezone(UTC), "last_read": {}}
    for c in st["cohorts"].values():
        c.update(names_read=[], kinds={})
    got = UV.build("golden_cross", coll=coll(events=fixture_events()[-2:], status=st), now=at("04:07"))
    assert got["empty_text"] == "Starts with the 9:30 candles." and got["run"]["text"] == "read 04:06 ET"
    assert {r["intraday_text"] for r in got["members"]["rows"]} == {"starts with the 9:30 candles"}
    assert got["daily"]["rows_n"] == 2 and got["kinds"][0]["read_n"] is None


def test_a_stopped_reader_is_stale_and_keeps_its_rows():
    got = UV.build(coll=coll(), now=at("11:30"))
    assert got["run"]["stale"] is True and got["run"]["text"] == "stale: last read 10:11 ET"
    assert rows_of(got["main"]) == rows_of(FIX["luk_pass"]["main"])


def test_a_failed_read_says_so_and_keeps_the_rows_as_last_known():
    st = {**fixture_status(), "state": "error", "error": "RuntimeError", "cohorts": {}, "bars_through": None}
    got = UV.build(coll=coll(status=st), now=NOW)
    assert got["run"]["problem_text"] == "the last read failed (RuntimeError)" and got["run"]["text"] == "last tried 10:11 ET"
    assert got["main"]["last_known"]["names_n"] == 4 and got["summary_text"] is None
    assert UV.build(coll=coll(events=[], status=st), now=NOW)["empty_text"] is None, "a failed read never says 'nothing'"


def test_a_failed_golden_cross_build_leaves_the_luk_list_alone():
    st = fixture_status()
    st["cohorts"]["golden_cross"].update(state="error", error="RuntimeError")
    luk, gold = UV.build(coll=coll(status=st), now=NOW)["cohorts"]
    assert gold["problem_text"] == "the Golden Cross board could not be read; tried again next pass"
    assert luk["problem_text"] is None and luk["n"] == 93


def test_after_the_window_nothing_asks_again_and_nothing_is_stale():
    got = UV.build(coll=coll(), now=at("20:00"))
    assert got["refresh_sec"] is None and got["run"]["stale"] is False and got["session"] == D


def test_the_day_after_the_rows_are_not_called_todays():
    got = UV.build(coll=coll(), now=at("03:00", "2026-12-31"))
    assert got["session"] == D and got["session_label"] == "last session, 12-30"
    assert got["main"]["groups"][0]["rows"][0]["level_note"] == "close of 12-29, fixed that day"


def test_naive_mongo_datetimes_read_as_utc():
    st = fixture_status()
    st["at"] = st["at"].replace(tzinfo=None)
    assert UV.build(coll=coll(status=st), now=NOW)["run"] == FIX["luk_pass"]["run"]


# ── faults ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_negative_a_store_that_cannot_be_read_is_unavailable_never_empty(monkeypatch):
    got = UV.build(coll=FakeColl(fail=True), now=NOW)
    assert got["state"] == "unavailable" and got["fault_text"] == "The stored reads could not be opened."
    assert got["empty_text"] is None and got["run"] is None and set(got) == set(FIX["never_run"])
    monkeypatch.setattr(GS, "_coll", lambda name: None)
    assert UV.build(now=NOW)["state"] == "unavailable"


@pytest.mark.parametrize("broken", ["find", "find_one"])
def test_negative_one_failing_read_is_a_fault_too(monkeypatch, broken):
    c = coll()

    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(c, broken, boom)
    assert UV.build(coll=c, now=NOW)["state"] == "unavailable"


# ── the route ──────────────────────────────────────────────────────────────────────────────────────────────────
def get(**kw):
    r = asyncio.run(API.chart_maps_undercut(**kw))
    return r.status_code, json.loads(r.body)


def test_the_route_serves_the_stored_reads_and_writes_nothing(monkeypatch):
    c = coll()

    def boom(*a, **k):
        raise AssertionError("the route wrote")
    for name in ("update_one", "replace_one", "find_one_and_update", "create_index"):
        monkeypatch.setattr(c, name, boom)
    monkeypatch.setattr(GS, "_coll", lambda name: c if name == "luk_undercut" else boom())
    code, body = get()                                          # a direct call: the arguments are Query objects
    assert code == 200 and body["state"] == "ok" and (body["cohort"], body["kind"]) == ("luk_pass", "")
    assert get(cohort="golden_cross", kind="ema21", full=1)[1]["kind"] == "ema21"


def test_the_route_when_the_reader_never_ran(monkeypatch):
    from chart_maps.luk import tab as LT
    monkeypatch.setattr(GS, "_coll", lambda name: FakeColl())
    monkeypatch.setattr(LT, "session_for", lambda now=None: (NOW.date(), True, True))
    code, body = get()
    assert code == 200 and counts_on_golden_only(body) == FIX["never_run"]


def test_switch_off_is_the_off_body_and_touches_nothing(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the store was touched")
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", False)
    monkeypatch.setattr(GS, "_coll", boom)
    assert get(cohort="golden_cross", full=1) == (200, {"state": "off", "title": "Undercut · reclaim"})


def test_negative_a_raising_build_is_200_unavailable(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(UV, "build", boom)
    code, body = get()
    assert code == 200 and body["state"] == "unavailable" and body["fault_text"] == UV.FAULT_TEXT


def test_negative_a_broken_stored_doc_is_unavailable_never_a_500(monkeypatch):
    bad = ev("AAA", "ema21", "breach", "10:08", 1, 2)
    bad.pop("level_as_of")
    c = coll(events=[bad])
    monkeypatch.setattr(GS, "_coll", lambda name: c)
    from chart_maps.luk import tab as LT
    monkeypatch.setattr(LT, "session_for", lambda now=None: (NOW.date(), True, True))
    code, body = get()
    assert code == 200 and body["state"] == "unavailable"


# ── the fold is built from the constants ───────────────────────────────────────────────────────────────────────
def test_the_fold_follows_the_constants(monkeypatch):
    base = UV.fold()
    assert base == FIX["never_run"]["fold"]
    monkeypatch.setattr(LC, "LUK_ORH_CANDLE_MIN", 5)
    assert "first 5-minute candle" in UV.fold()[4]
    monkeypatch.setattr(UV, "SPANS", (9, 21))
    assert "daily 9 and 21 EMA" in UV.fold()[4] and "the 9 or 21 EMA" in UV.fold()[8]
    monkeypatch.setattr(LC, "LUK_UNDERCUT_REARM", 2)
    assert UV.fold()[3] == ("No minimum depth, no time limit: one of each per level per day. Set but not built, so nothing "
                            "is recorded: re-arm.")
    monkeypatch.setattr(LC, "LUK_UNDERCUT_GOLDEN_BARS_ON", True)
    assert "from their own 1-minute bars" in UV.fold()[8]
