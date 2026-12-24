"""🔌 `list_signal_events` reader (SPEC v2 mcp-ctx 2026-12-24 §2.2, WP-3) over hand-written fixtures of the §1.1 docs.

NTZ (Gajjala reversal_squeeze, 2026-12-24 half day) with its full seven-entry path + an added later `invalid`; GDX (Luk
short pullback_short); ATCX (three trigger = stop potentials). Read through mcp_rs.db.ReadDb over the in-memory fakes,
never a write. Negatives: the later-cycle `invalid` has no plan and no prior (C2); `potential_again` is a default type,
`setup_invalid` is not (C3, C15); an `aplus` path entry with its own alert row is not sent twice; ids survive a changed
list position (C14); a late write after an empty page / behind the cursor is returned once (C12); 500 rows sharing one
`graded_at` page to the end; a full overlap → `overlap_too_large`, and the same cursor works after the wait; a `#late`
exit points at `aplus_not_rung` (C24); mixed-offset clocks sort by time; GGD / GGX / GGS / GG1 never appear; `walk: null`
gives no exit; one unreadable collection → `partial`; Stock Fessor only → `no_data`; the bad-argument matrix.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

import pytest

from chart_maps.gajjala import detectors as GD
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from mcp_rs import db as D
from mcp_rs import envelope as E
from mcp_rs import events as EV
from mcp_rs import paging as P
from mcp_rs import tools as T
from tests import _mcp_rs_fakes as FK

UTC = timezone.utc
NOW = datetime(2026, 12, 24, 20, 30, tzinfo=UTC)          # 15:30 ET on the half day
DAY = "2026-12-24"
NTZ_POT = f"{DAY}|NTZ|reversal_squeeze"
NTZ_ALERT = f"GG:{DAY}|NTZ|reversal_squeeze"
GDX_ID = f"SHADOW:LUK:{DAY}|GDX|pullback_short"


def _entry(at_utc, hhmm, state, kind, bar_t):
    return {"at": at_utc, "at_et": hhmm, "state": state, "kind": kind, "bar_t": bar_t}


def ntz_pot(with_invalid=True) -> dict:
    path = [_entry("2026-12-24T15:56:01+00:00", "10:56", "forming", "armed", f"{DAY} 10:55"),
            _entry("2026-12-24T16:06:01+00:00", "11:06", "aplus", None, f"{DAY} 11:05"),
            _entry("2026-12-24T16:11:01+00:00", "11:11", "triggered", None, f"{DAY} 11:10"),
            _entry("2026-12-24T16:26:01+00:00", "11:26", "stopped", None, f"{DAY} 11:25"),
            _entry("2026-12-24T18:06:01+00:00", "13:06", "forming", None, f"{DAY} 13:05"),
            _entry("2026-12-24T18:11:01+00:00", "13:11", "forming", "armed", f"{DAY} 13:10"),
            _entry("2026-12-24T19:56:01+00:00", "14:56", "forming", None, f"{DAY} 14:55")]
    if with_invalid:
        path.append(_entry("2026-12-24T20:01:01+00:00", "15:01", "invalid", None, f"{DAY} 15:00"))
    return {"_id": NTZ_POT, "date": DAY, "symbol": "NTZ", "setup": "reversal_squeeze", "frame": "5m",
            "first_seen": datetime(2026, 12, 24, 15, 56, 1), "first_seen_et": "10:56", "first_kind": "armed",
            "first_px": 0.401, "first_trigger": 0.40, "first_stop": 0.393, "first_bar_t": f"{DAY} 10:55",
            "state_path": path, "last": {"trigger": 0.445, "stop": None}}


def ntz_alert() -> dict:
    return {"_id": NTZ_ALERT, "date": DAY, "symbol": "NTZ", "setup": "reversal_squeeze", "mode": "live",
            "frame": "5m", "trigger": 0.40, "stop": 0.3819, "entry_bar_t": f"{DAY} 11:05", "price": 0.401,
            "at": "2026-12-24T11:06:01-05:00", "claimed_at": "2026-12-24T16:06:06+00:00", "state": "pushed",
            "would_push": {"body": "x" * 50}}


def gdx_alert() -> dict:
    return {"_id": GDX_ID, "date": DAY, "symbol": "GDX", "setup": "pullback_short", "side": "short",
            "state": "shadow", "at": "2026-12-24T15:21:09+00:00", "claimed_at": "2026-12-24T15:21:19+00:00",
            "trigger": 78.16, "stop": 78.44, "price": 78.1, "frame": "5m", "entry_bar_t": f"{DAY} 10:20"}


def atcx_pots() -> list:
    out = []
    for setup in ("bull_flag", "kiss_fly", "intraday_vcp"):
        out.append({"_id": f"{DAY}|ATCX|{setup}", "date": DAY, "symbol": "ATCX", "setup": setup, "frame": "5m",
                    "first_seen": datetime(2026, 12, 24, 18, 36, 2), "first_kind": "armed", "first_px": 1.93,
                    "first_trigger": 1.9219, "first_stop": 1.9219, "first_bar_t": f"{DAY} 13:35",
                    "state_path": [_entry("2026-12-24T18:36:02+00:00", "13:36", "forming", "armed", f"{DAY} 13:35")]})
    return out


def base_db(**extra) -> FK.FakeDb:
    parts = {"gajjala_potentials": [ntz_pot()] + atcx_pots(), "gajjala_alerts": [ntz_alert()],
             "luk_short_alerts": [gdx_alert()]}
    for k, v in extra.items():
        parts[k] = list(parts.get(k, [])) + list(v)
    return FK.fake_db(parts)


def run(db, now=NOW, **args):
    rdb = D.ReadDb(db)
    log = D.ReadLog()
    rdb.bind(log)
    try:
        out = EV.read(rdb, now, args)
    finally:
        rdb.unbind()
    out["_log"] = log
    return out


def evs(res):
    return (res.get("data") or {}).get("events") or []


def by_type(res):
    out = {}
    for e in evs(res):
        out.setdefault(e["type"], []).append(e)
    return out


def drain(db, now=NOW, limit=20, **args):
    """Every page to the end (has_more False) → (events, last result, pages)."""
    res = run(db, now, limit=limit, **args)
    allv, pages = list(evs(res)), 1
    while res["data"]["page"]["has_more"]:
        res = run(db, now, limit=limit, cursor=res["data"]["page"]["next_cursor"],
                  **{k: v for k, v in args.items() if k != "since"})
        allv += evs(res)
        pages += 1
        assert pages < 200
    return allv, res, pages


# ── A1 / A2 replays ───────────────────────────────────────────────────────────────────────────────────────────────
def test_gdx_replay_one_short_aplus():
    res = run(base_db(), since=DAY, strategy="luk_short", symbol="GDX")
    assert res["status"] == "ok" and res["error"] is None
    (e,) = evs(res)
    assert e["type"] == "aplus" and e["strategy"] == "luk_short" and e["direction"] == "short"
    assert e["event_id"] == f"luk:short:{GDX_ID}"
    assert (e["plan"]["trigger"], e["plan"]["stop"], e["plan"]["side"], e["plan"]["state"]) == (78.16, 78.44, "short",
                                                                                                 "ok")
    assert e["bar"] == {"open_utc": "2026-12-24T15:15:00+00:00", "close_utc": "2026-12-24T15:20:00+00:00"}
    assert e["detected_at"] == "2026-12-24T15:21:09+00:00" and e["published_at"] == "2026-12-24T15:21:19+00:00"
    assert e["session"] == {"date": DAY, "bucket": "rth", "half_day": True, "in_trade_window": True}
    assert e["source"] == {"collection": "luk_short_alerts", "id": GDX_ID}
    assert res["_log"].refused == [] and res["_log"].faults == []


def test_ntz_replay_after_card_changed():
    res = run(base_db(), since=DAY, strategy="gajjala", symbol="NTZ")
    t = by_type(res)
    assert sorted(t) == ["aplus", "potential", "potential_again", "stopped"]
    (pot,) = t["potential"]
    assert (pot["plan"]["trigger"], pot["plan"]["stop"]) == (0.40, 0.393) and pot["plan_basis"] == "first_sighting"
    assert pot["event_id"] == f"gg:pot:{NTZ_POT}:first" and pot["published_at"] is None
    (ap,) = t["aplus"]
    assert (ap["plan"]["trigger"], ap["plan"]["stop"]) == (0.40, 0.3819)
    assert ap["bar"] == {"open_utc": "2026-12-24T16:00:00+00:00", "close_utc": "2026-12-24T16:05:00+00:00"}
    assert ap["detected_at"] == "2026-12-24T16:06:01+00:00" and ap["published_at"] == "2026-12-24T16:06:06+00:00"
    assert ap["delivery"] == {"state": "pushed", "mutable": True}
    (st,) = t["stopped"]
    assert st["bar"]["close_utc"] == "2026-12-24T16:25:00+00:00"
    assert (st["plan"]["trigger"], st["plan"]["stop"], st["plan_basis"]) == (0.40, 0.3819, "aplus_alert")
    assert st["invalidation"]["prior_event_id"] == f"gg:alert:{NTZ_ALERT}"
    assert st["invalidation"]["level"] == 0.3819 and st["invalidation"]["at"] == "2026-12-24T16:26:01+00:00"
    (pa,) = t["potential_again"]
    assert pa["detected_at"] == "2026-12-24T18:11:01+00:00" and pa["plan"] is None
    assert pa["plan_reason"] == EV.ONLY_FIRST_PLAN and pa["after_state"] == "forming"
    again = run(base_db(), since=DAY, strategy="gajjala", symbol="NTZ")
    assert [e["event_id"] for e in evs(again)] == [e["event_id"] for e in evs(res)]


def test_later_cycle_invalid_has_no_plan_and_no_prior():
    res = run(base_db(), since=DAY, strategy="gajjala", symbol="NTZ", types="setup_invalid")
    (e,) = evs(res)
    assert e["type"] == "setup_invalid" and e["plan"] is None and e["plan_basis"] is None
    assert e["plan_reason"] == EV.LATER_CYCLE
    assert e["invalidation"]["prior_event_id"] is None and e["invalidation"]["level"] is None
    assert res["null_reasons"]["events[].plan"] == EV.LATER_CYCLE


def test_first_cycle_stop_without_alert_uses_first_sighting():
    pot = ntz_pot()
    db = FK.fake_db({"gajjala_potentials": [pot]})                  # no alert row at all
    res = run(db, since=DAY, strategy="gajjala", types="stopped,aplus_again")
    t = by_type(res)
    (st,) = t["stopped"]
    assert st["plan_basis"] == "first_sighting" and (st["plan"]["trigger"], st["plan"]["stop"]) == (0.40, 0.393)
    assert st["invalidation"]["prior_event_id"] == f"gg:pot:{NTZ_POT}:first"
    (aa,) = t["aplus_again"]                                         # the 11:06 A+ has no alert row now
    assert aa["plan"] is None and aa["plan_reason"] == EV.ONLY_FIRST_PLAN


def test_default_types_include_potential_again_not_setup_invalid():
    assert "potential_again" in EV.DEFAULT_TYPES
    assert "setup_invalid" not in EV.DEFAULT_TYPES and "state_change" not in EV.DEFAULT_TYPES
    res = run(base_db(), since=DAY, strategy="gajjala")
    kinds = {e["type"] for e in evs(res)}
    assert "setup_invalid" not in kinds and "state_change" not in kinds and "potential_again" in kinds
    assert res["coverage"]["default_types"] == list(EV.DEFAULT_TYPES)


def test_aplus_entry_with_its_alert_row_not_sent_twice():
    res = run(base_db(), since=DAY, strategy="gajjala", symbol="NTZ", types=",".join(EV.TYPES))
    t = by_type(res)
    assert len(t["aplus"]) == 1 and "aplus_again" not in t
    sc = [e for e in t["state_change"] if e["state"] == "aplus"]
    assert len(sc) == 1 and sc[0]["plan"] is None
    ids = [e["event_id"] for e in evs(res)]
    assert len(ids) == len(set(ids))


def test_ids_survive_a_changed_list_position():
    first = {e["type"]: e["event_id"] for e in evs(run(base_db(), since=DAY, strategy="gajjala", symbol="NTZ"))}
    pot = ntz_pot()
    del pot["state_path"][2]                                       # a rewrite lost the `triggered` entry
    db = FK.fake_db({"gajjala_potentials": [pot], "gajjala_alerts": [ntz_alert()]})
    second = {e["type"]: e["event_id"] for e in evs(run(db, since=DAY, strategy="gajjala", symbol="NTZ"))}
    assert second["stopped"] == first["stopped"] == f"gg:pot:{NTZ_POT}:stopped:2026-12-24T16:26:01+00:00"
    assert second == first


def test_card_doc_changes_keep_events_and_ids():
    before = [e["event_id"] for e in evs(run(base_db(), since=DAY, types=",".join(EV.TYPES)))]
    db = base_db()
    doc = db["gajjala_potentials"].docs[NTZ_POT]
    doc["last"] = {"trigger": 0.5, "stop": 0.41}
    doc["move_pct"] = 9.9
    after = [e["event_id"] for e in evs(run(db, since=DAY, types=",".join(EV.TYPES)))]
    assert after == before


def test_atcx_zero_distance_potentials():
    res = run(base_db(), since=DAY, strategy="gajjala", symbol="ATCX")
    pots = by_type(res)["potential"]
    assert len(pots) == 3 and {p["plan"]["state"] for p in pots} == {"zero_distance"}


# ── excluded prefixes, exits ──────────────────────────────────────────────────────────────────────────────────────
def test_excluded_prefixes_never_appear():
    noise = []
    for pre in ("GGD", "GGX", "GGS", "GG1", "SHADOW:GG1", "SHADOW:GGD"):
        d = ntz_alert()
        d["_id"] = f"{pre}:{DAY}|NTZ|reversal_squeeze"
        noise.append(d)
    res = run(base_db(gajjala_alerts=noise), since=DAY, types=",".join(EV.TYPES))
    srcs = {e["source"]["id"] for e in evs(res) if e["source"]["collection"] == "gajjala_alerts"}
    assert srcs == {NTZ_ALERT}


def _ledger(_id_day, sym, setup, *, walk, graded_at, version=None, trigger=10.0, stop=9.5):
    return {"_id": LL.row_id(_id_day, sym, setup), "date": _id_day, "symbol": sym, "setup": setup, "kind": "aplus",
            "alert": {"trigger": trigger, "stop": stop, "frame": "5m"}, "walk": walk, "graded_at": graded_at,
            "version": LL.GRADE_VERSION if version is None else version}


def _walk(exit_="stop", exit_t="2026-12-23T15:40:00+00:00", px=9.5, day="2026-12-23"):
    return {"exit": exit_, "exit_t": exit_t, "exit_px": px, "exit_date": day, "state": "stopped"}


def test_late_exit_points_at_aplus_not_rung():
    late_id = f"LUK:2026-12-23|AAA|opening_range_high#late"
    la = {"_id": late_id, "date": "2026-12-23", "symbol": "AAA", "setup": "opening_range_high", "state": "late",
          "at": "2026-12-23T10:01:00-05:00", "trigger": 10.0, "stop": 9.5, "frame": "1m",
          "entry_bar_t": "2026-12-23 10:00"}
    led = _ledger("2026-12-23", "AAA", "opening_range_high", walk=_walk(), graded_at="2026-12-24T01:01:00+00:00")
    db = FK.fake_db({"luk_alerts": [la], "luk_ledger": [led]})
    res = run(db, since="2026-12-23", strategy="luk_long", types="aplus_not_rung,stopped")
    t = by_type(res)
    (nr,) = t["aplus_not_rung"]
    assert nr["event_id"] == f"luk:alert:{late_id}" and nr["published_at"] is None
    assert nr["delivery"]["state"] == "late"
    (x,) = t["stopped"]
    assert x["invalidation"]["prior_event_id"] == nr["event_id"] and x["invalidation"]["prior_rung"] is False
    assert x["published_at"] == x["detected_at"] == "2026-12-24T01:01:00+00:00"
    assert x["invalidation"]["price"] == 9.5 and x["bar"] is None
    assert EV.LUK_EXIT_NOTE in res["notes"] and EV.DEDUPE_NOTE in res["notes"]


def test_rung_exit_and_ema9_exit_and_short_exit():
    la = {"_id": "SHADOW:LUK:2026-12-23|BBB|pullback_reversal", "date": "2026-12-23", "symbol": "BBB",
          "setup": "pullback_reversal", "state": "shadow", "at": "2026-12-23T10:30:00-05:00",
          "claimed_at": "2026-12-23T15:30:02+00:00", "trigger": 5.0, "stop": 4.8}
    ls_ = gdx_alert()
    ls_.update(_id="SHADOW:LUK:2026-12-23|GDX|pullback_short", date="2026-12-23")
    rows = [_ledger("2026-12-23", "BBB", "pullback_reversal", walk=_walk("ema9_close", None, 5.4),
                    graded_at="2026-12-24T01:00:00+00:00", trigger=5.0, stop=4.8),
            _ledger("2026-12-23", "GDX", "pullback_short", walk=_walk("stop", "2026-12-23T16:00:00+00:00", 78.44),
                    graded_at="2026-12-24T01:00:00+00:00", trigger=78.16, stop=78.44)]
    db = FK.fake_db({"luk_alerts": [la], "luk_short_alerts": [ls_], "luk_ledger": rows})
    res = run(db, since="2026-12-23T20:00:00+00:00", strategy="luk")
    x = {e["symbol"]: e for e in evs(res) if e["event_id"].startswith("luk:exit:")}
    assert x["BBB"]["type"] == "exit" and x["BBB"]["invalidation"]["reason"] == "ema9_close"
    assert x["BBB"]["invalidation"]["prior_event_id"] == "luk:alert:SHADOW:LUK:2026-12-23|BBB|pullback_reversal"
    assert x["BBB"]["invalidation"]["prior_rung"] is True and x["BBB"]["invalidation"]["at"] is None
    assert x["GDX"]["type"] == "stopped" and x["GDX"]["strategy"] == "luk_short" and x["GDX"]["direction"] == "short"
    assert x["GDX"]["plan"]["state"] == "ok"
    assert x["GDX"]["invalidation"]["prior_event_id"] == "luk:short:SHADOW:LUK:2026-12-23|GDX|pullback_short"


def test_walk_null_or_open_or_old_grade_gives_no_exit():
    rows = [_ledger("2026-12-23", "N1", "opening_range_high", walk=None, graded_at="2026-12-24T01:00:00+00:00"),
            _ledger("2026-12-23", "N2", "opening_range_high", walk={"exit": None, "state": "open"},
                    graded_at="2026-12-24T01:00:00+00:00"),
            _ledger("2026-12-23", "N3", "opening_range_high", walk=_walk(), graded_at="2026-12-24T01:00:00+00:00",
                    version=LL.GRADE_VERSION + 1)]
    res = run(FK.fake_db({"luk_ledger": rows}), since="2026-12-23", strategy="luk_long",
              types=",".join(EV.TYPES))
    assert evs(res) == [] and res["status"] == "empty"
    assert res["coverage"]["old_grade_n"] == 1


def test_mixed_offset_clocks_sort_by_time():
    a1 = ntz_alert()
    a1.update(_id=f"GG:{DAY}|AAA|bull_flag", symbol="AAA", setup="bull_flag",
              at="2026-12-24T15:10:00+00:00", claimed_at="2026-12-24T15:10:04+00:00")   # 15:10:04Z, text sorts LATE
    a2 = ntz_alert()
    a2.update(_id=f"GG:{DAY}|BBB|bull_flag", symbol="BBB", setup="bull_flag",
              at="2026-12-24T10:20:00-05:00", claimed_at="2026-12-24T10:20:05-05:00")   # 15:20:05Z
    assert a1["claimed_at"] > a2["claimed_at"]                     # as text the earlier one is "later"
    res = run(FK.fake_db({"gajjala_alerts": [a2, a1]}), since=DAY, strategy="gajjala")
    assert [e["symbol"] for e in evs(res)] == ["AAA", "BBB"]


def test_alert_without_pass_clock_orders_by_claimed_at():
    a = ntz_alert()
    a.pop("at")
    res = run(FK.fake_db({"gajjala_alerts": [a]}), since=DAY, strategy="gajjala")
    (e,) = evs(res)
    assert e["detected_at"] is None and e["published_at"] == "2026-12-24T16:06:06+00:00"
    assert res["null_reasons"]["events[].detected_at"] == EV.NO_PASS_CLOCK


# ── statuses ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_one_unreadable_collection_is_partial_with_others_served():
    db = FK.fake_db({"gajjala_potentials": [ntz_pot()], "gajjala_alerts": [ntz_alert()],
                     "luk_short_alerts": [gdx_alert()]}, fail_names=("gajjala_potentials",))
    res = run(db, since=DAY)
    assert res["status"] == "partial" and "gajjala_potentials" in res["coverage"]["failed"]
    ids = {e["event_id"] for e in evs(res)}
    assert f"gg:alert:{NTZ_ALERT}" in ids and f"luk:short:{GDX_ID}" in ids
    assert not any(i.startswith("gg:pot:") for i in ids)
    assert res["_log"].faults and res["_log"].refused == []


def test_stockfessor_only_is_no_data_never_empty():
    res = run(base_db(), since=DAY, strategy="stockfessor")
    assert res["status"] == "no_data" and res["notes"][0] == EV.NO_DATA_NOTE
    (row,) = res["coverage"]["by_strategy"]
    assert row["strategy"] == "stockfessor" and row["not_stored"] == [EV.SF_NOTHING]


def test_stockfessor_ring_is_served_when_stored():
    day = {"_id": f"{DAY}|XYZ", "session": DAY, "symbol": "XYZ",
           "ring": {"key": f"SHADOW:SF:{DAY}|XYZ|day2", "at_utc": datetime(2026, 12, 24, 14, 50, 0),
                    "entry_px": 3.21, "level": 3.2}}
    res = run(FK.fake_db({"stockfessor_days": [day]}), since=DAY, strategy="stockfessor")
    assert res["status"] == "ok"
    (e,) = evs(res)
    assert e["event_id"] == f"sf:ring:SHADOW:SF:{DAY}|XYZ|day2" and e["plan"] is None
    assert e["plan_reason"] == EV.SF_NO_PLAN and e["price_at_detection"] == 3.21


def test_no_writes_and_only_read_ops():
    db = base_db()
    run(db, since=DAY, types=",".join(EV.TYPES))
    assert db.write_calls() == []
    assert all(op in D.READ_OPS for c in db.colls.values() for op in c.read_calls)


# ── the cursor ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_late_write_after_an_empty_page_is_returned_once():
    db = base_db()
    r1 = run(db, since=DAY, types=",".join(EV.TYPES), limit=100)
    assert not r1["data"]["page"]["has_more"] and r1["data"]["page"]["next_cursor"]
    c1 = r1["data"]["page"]["next_cursor"]
    r2 = run(db, NOW + timedelta(seconds=60), cursor=c1, types=",".join(EV.TYPES))
    assert evs(r2) == [] and r2["status"] == "empty" and r2["data"]["page"]["next_cursor"]
    late = ntz_alert()                                             # stamped before r1's clock, written after r2
    late.update(_id=f"GG:{DAY}|LATE|bull_flag", symbol="LATE", setup="bull_flag",
                at="2026-12-24T20:28:00+00:00", claimed_at="2026-12-24T20:28:05+00:00")
    db["gajjala_alerts"].docs[late["_id"]] = late
    r3 = run(db, NOW + timedelta(seconds=120), cursor=r2["data"]["page"]["next_cursor"], types=",".join(EV.TYPES))
    assert [e["symbol"] for e in evs(r3)] == ["LATE"]
    r4 = run(db, NOW + timedelta(seconds=180), cursor=r3["data"]["page"]["next_cursor"], types=",".join(EV.TYPES))
    assert evs(r4) == []


def test_event_written_late_behind_the_cursor_is_returned_once():
    docs = []
    for i in range(30):
        a = ntz_alert()
        t = NOW - timedelta(seconds=600) + timedelta(seconds=10 * i)
        a.update(_id=f"GG:{DAY}|S{i:02d}|bull_flag", symbol=f"S{i:02d}", setup="bull_flag",
                 at=t.isoformat(), claimed_at=(t + timedelta(seconds=1)).isoformat())
        docs.append(a)
    db = FK.fake_db({"gajjala_alerts": docs})
    r1 = run(db, since=DAY, strategy="gajjala", limit=10)
    got = [e["symbol"] for e in evs(r1)]
    late = ntz_alert()                                             # older than the last returned key, inside H
    t = NOW - timedelta(seconds=595)
    late.update(_id=f"GG:{DAY}|BEHIND|bull_flag", symbol="BEHIND", setup="bull_flag",
                at=t.isoformat(), claimed_at=(t + timedelta(seconds=1)).isoformat())
    db["gajjala_alerts"].docs[late["_id"]] = late
    res, n = r1, 0
    while res["data"]["page"]["has_more"] or n == 0:
        res = run(db, cursor=res["data"]["page"]["next_cursor"], strategy="gajjala", limit=10)
        got += [e["symbol"] for e in evs(res)]
        n += 1
    res = run(db, cursor=res["data"]["page"]["next_cursor"], strategy="gajjala", limit=10)
    got += [e["symbol"] for e in evs(res)]
    assert got.count("BEHIND") == 1 and len(got) == len(set(got)) == 31


def test_500_rows_sharing_one_graded_at_page_to_the_end():
    rows = [_ledger("2026-12-22", f"X{i:03d}", "opening_range_high", walk=_walk(day="2026-12-22"),
                    graded_at="2026-12-23T01:00:00+00:00") for i in range(500)]
    db = FK.fake_db({"luk_ledger": rows})
    got, last, pages = drain(db, since="2026-12-22", strategy="luk_long", limit=20)
    ids = [e["event_id"] for e in got]
    assert len(ids) == 500 == len(set(ids)) and pages >= 25 and not last["data"]["page"]["has_more"]


def test_full_overlap_is_refused_and_the_same_cursor_works_after_the_wait():
    k = NOW - timedelta(seconds=60)                                # every row inside the overlap window
    rows = [_ledger("2026-12-24", f"Y{i:03d}", "opening_range_high", walk=_walk(day="2026-12-24"),
                    graded_at=k.isoformat()) for i in range(EV.MAX_SEEN + 50)]
    db = FK.fake_db({"luk_ledger": rows})
    res, seen = run(db, since=DAY, strategy="luk_long", limit=100), []
    seen += evs(res)
    cur = None
    for _ in range(100):                                           # pages are cut by the data cap too
        cur = res["data"]["page"]["next_cursor"]
        res = run(db, cursor=cur, strategy="luk_long", limit=100)
        if res["status"] == "bad_argument":
            break
        seen += evs(res)
    assert res["status"] == "bad_argument" and res["error"]["code"] == "overlap_too_large"
    wait = res["error"]["retry_after_sec"]
    assert isinstance(wait, int) and wait >= 1
    assert len(seen) == EV.MAX_SEEN
    later = run(db, NOW + timedelta(seconds=wait), cursor=cur, strategy="luk_long", limit=100)
    assert later["status"] == "ok" and evs(later)
    rest = list(evs(later))
    while later["data"]["page"]["has_more"]:
        later = run(db, NOW + timedelta(seconds=wait), cursor=later["data"]["page"]["next_cursor"],
                    strategy="luk_long", limit=100)
        assert later["status"] == "ok"
        rest += evs(later)
    assert len(rest) == 50
    ids = [e["event_id"] for e in seen + rest]
    assert len(ids) == len(set(ids)) == EV.MAX_SEEN + 50


def test_cursor_paging_has_no_duplicates_and_always_returns_a_cursor():
    got, last, _p = drain(base_db(), since=DAY, limit=1, types=",".join(EV.TYPES))
    ids = [e["event_id"] for e in got]
    full = evs(run(base_db(), since=DAY, limit=100, types=",".join(EV.TYPES)))
    assert ids == [e["event_id"] for e in full] and len(ids) == len(set(ids))
    assert last["data"]["page"]["next_cursor"]


def test_cursor_tampered_foreign_or_filters_changed():
    r = run(base_db(), since=DAY, limit=1)
    cur = r["data"]["page"]["next_cursor"]
    bad = run(base_db(), cursor=cur[:-3] + ("A" if cur[-3] != "A" else "B") + cur[-2:])
    assert bad["status"] == "bad_argument" and bad["error"]["code"] == "bad_cursor"
    mism = run(base_db(), cursor=cur, strategy="gajjala")
    assert mism["error"]["code"] == "cursor_mismatch"
    foreign = P.encode("list_setups", {"strategy": "all", "types": list(EV.DEFAULT_TYPES), "symbol": ""},
                       {"k": ["2026-12-24T05:00:00+00:00", ""], "s": []})
    assert run(base_db(), cursor=foreign)["error"]["code"] == "bad_cursor"
    junk_body = P.encode(EV.TOOL, {"strategy": "all", "types": list(EV.DEFAULT_TYPES), "symbol": ""},
                         {"k": ["not a time", ""], "s": ["zz"]})
    assert run(base_db(), cursor=junk_body)["error"]["code"] == "bad_cursor"


def test_since_with_cursor_is_ignored_with_a_note():
    r = run(base_db(), since=DAY, limit=1)
    r2 = run(base_db(), cursor=r["data"]["page"]["next_cursor"], since="2026-01-01", limit=1)
    assert r2["status"] == "ok" and EV.SINCE_IGNORED in r2["notes"]


# ── arguments ─────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("args,code", [
    ({}, "missing_argument"),
    ({"since": "2026-12-24T10:00:00"}, "naive_time"),
    ({"since": "2027-01-02"}, "out_of_range"),
    ({"since": "2026-13-40"}, "bad_time"),
    ({"since": "yesterday"}, "bad_time"),
    ({"since": 20261224}, "bad_type"),
    ({"since": DAY, "strategy": "momo"}, "unknown_strategy"),
    ({"since": DAY, "types": "aplus,bogus_type"}, "unknown_type"),
    ({"since": DAY, "limit": 0}, "out_of_range"),
    ({"since": DAY, "limit": 101}, "out_of_range"),
    ({"since": DAY, "limit": "5"}, "bad_type"),
    ({"since": DAY, "limit": True}, "bad_type"),
    ({"since": DAY, "symbol": "not a ticker"}, "bad_symbol"),
    ({"since": DAY, "owner": True}, "unknown_key"),
    ({"since": DAY, "cursor": 5}, "bad_type"),
])
def test_bad_arguments(args, code):
    res = run(base_db(), **args)
    assert res["status"] == "bad_argument" and res["error"]["code"] == code and res["data"] is None
    assert "bogus_type" not in res["error"]["message"]


def test_since_date_is_midnight_et_and_zulu_accepted():
    assert EV.parse_since(DAY, NOW).isoformat() == "2026-12-24T05:00:00+00:00"
    assert EV.parse_since("2026-12-24T15:00:00Z", NOW).isoformat() == "2026-12-24T15:00:00+00:00"


def test_since_filters_on_the_publication_clock_not_the_bar():
    res = run(base_db(), since="2026-12-24T16:06:03+00:00", strategy="gajjala", symbol="NTZ")
    t = by_type(res)
    assert "aplus" in t                                            # published 16:06:06 though detected 16:06:01
    assert "potential" not in t


# ── shape ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_null_reasons_one_entry_per_field_with_counts_when_reasons_differ():
    res = run(base_db(), since=DAY, types=",".join(EV.TYPES), limit=100)
    nr = res["null_reasons"]
    assert all(k.startswith("events[].") for k in nr)
    assert isinstance(nr["events[].plan"], list)                   # later cycle / only first plan / state change
    assert {x["reason"] for x in nr["events[].plan"]} >= {EV.LATER_CYCLE, EV.ONLY_FIRST_PLAN, EV.STATE_NO_PLAN}
    assert all(isinstance(x["n"], int) and x["n"] >= 1 for x in nr["events[].plan"])
    assert all(not k.startswith("_") for e in evs(res) for k in e)


def test_a_full_page_fits_the_data_cap():
    docs = []
    for i in range(150):
        a = ntz_alert()
        a.update(_id=f"GG:{DAY}|Z{i:03d}|bull_flag", symbol=f"Z{i:03d}", setup="bull_flag")
        docs.append(a)
    res = run(FK.fake_db({"gajjala_alerts": docs}), since=DAY, limit=100)
    assert E.size_of(res["data"]) <= E.DATA_CAP_BYTES
    assert res["data"]["page"]["returned_n"] >= 1 and res["data"]["page"]["has_more"]


def test_envelope_accepts_the_result_shape():
    res = run(base_db(), since=DAY)
    assert set(res) - {"_log"} == {"status", "data", "coverage", "freshness", "source", "notes", "null_reasons",
                                   "error"}
    E.size_of(res["data"])                                         # JSON-safe, no NaN


def test_vocabularies_are_the_house_ones():
    assert EV.SYMBOL_RE.pattern == T.SYMBOL_RE.pattern
    for w in ("aplus", "stopped", "invalid"):
        assert w in GD.STATES
    assert set(LC.LUK_SHORT_SETUPS) & set(LC.SETUPS) == set()
    assert set(EV.DEFAULT_TYPES) | set(EV.OPT_IN_TYPES) == set(EV.TYPES) and len(EV.TYPES) == 9


# ── refix 2026-12-24: a failed read never moves the floor, never serves wrong facts ──────────────────────────────
NTZ_FILTERS = {"strategy": "gajjala", "types": list(EV.DEFAULT_TYPES), "symbol": "NTZ"}
DAY_FLOOR = "2026-12-24T05:00:00+00:00"                            # 00:00 ET of DAY


def _nxt(res):
    return res["data"]["page"]["next_cursor"]


def _body(res, filters=NTZ_FILTERS):
    return P.decode(EV.TOOL, filters, _nxt(res))


def test_failed_read_holds_the_floor_and_the_aplus_arrives_once_after_recovery():
    db = base_db()
    db.fail_names = {"gajjala_alerts"}
    db.colls["gajjala_alerts"].fail = True
    r1 = run(db, since=DAY, strategy="gajjala", symbol="NTZ")
    assert r1["status"] == "partial" and "gajjala_alerts" in r1["coverage"]["failed"]
    ids1 = [e["event_id"] for e in evs(r1)]
    assert f"gg:alert:{NTZ_ALERT}" not in ids1
    assert r1["freshness"]["floor_at"] == DAY_FLOOR and _body(r1)["k"] == [DAY_FLOOR, ""]   # never now − 900 s
    assert EV.HELD_NOTE in r1["notes"]
    db.colls["gajjala_alerts"].fail = False                         # the collection recovers
    r2 = run(db, strategy="gajjala", symbol="NTZ", cursor=_nxt(r1))
    assert r2["status"] == "ok" and EV.HELD_NOTE not in r2["notes"]
    ids2 = [e["event_id"] for e in evs(r2)]
    assert ids2.count(f"gg:alert:{NTZ_ALERT}") == 1
    assert f"gg:pot:{NTZ_POT}:first" not in ids2                     # what r1 served whole is not served again
    assert not any(e["type"] == "potential_again" for e in evs(r2))
    assert r2["freshness"]["floor_at"] != DAY_FLOOR                  # the floor moves once every source reads
    r3 = run(db, strategy="gajjala", symbol="NTZ", cursor=_nxt(r2))
    assert f"gg:alert:{NTZ_ALERT}" not in [e["event_id"] for e in evs(r3)]


def test_healthy_read_still_moves_the_floor_and_carries_no_degraded_list():
    r = run(base_db(), since=DAY, strategy="gajjala", symbol="NTZ")
    assert r["status"] == "ok" and EV.HELD_NOTE not in r["notes"]
    assert r["freshness"]["floor_at"] == r["freshness"]["horizon_at"]
    assert "d" not in _body(r)


def test_alerts_unread_stop_has_no_plan_never_first_sighting_and_no_aplus_again():
    db = base_db()
    db.colls["gajjala_alerts"].fail = True
    r1 = run(db, since=DAY, strategy="gajjala", symbol="NTZ", types=",".join(EV.TYPES))
    t = by_type(r1)
    assert "aplus_again" not in t and "aplus" not in t
    assert not any(e.get("state") == "aplus" for e in evs(r1))       # the A+ path entry is withheld
    (st,) = t["stopped"]
    assert st["event_id"] == f"gg:pot:{NTZ_POT}:stopped:2026-12-24T16:26:01+00:00"
    assert st["plan"] is None and st["plan_basis"] is None and st["plan_reason"] == EV.ALERTS_UNREAD
    assert st["invalidation"]["prior_event_id"] is None and st["invalidation"]["level"] is None
    assert st["invalidation"]["reason"] == "stopped" and st["invalidation"]["at"] == "2026-12-24T16:26:01+00:00"
    (inv,) = t["setup_invalid"]
    assert inv["plan"] is None and inv["plan_reason"] == EV.ALERTS_UNREAD
    plan_reasons = r1["null_reasons"]["events[].plan"]
    plan_reasons = {x["reason"] for x in plan_reasons} if isinstance(plan_reasons, list) else {plan_reasons}
    assert EV.ALERTS_UNREAD in plan_reasons
    assert EV.WITHHELD_NOTE.format(n=1) in r1["notes"] and EV.DEGRADED_NOTE.format(n=2) in r1["notes"]
    filters = dict(NTZ_FILTERS, types=list(EV.TYPES))
    body = _body(r1, filters)
    assert set(body["d"]) == {EV._hash(st["event_id"]), EV._hash(inv["event_id"])} and set(body["d"]) <= set(body["s"])
    # still failing: the same cursor serves nothing twice
    r_again = run(db, strategy="gajjala", symbol="NTZ", types=",".join(EV.TYPES), cursor=_nxt(r1))
    assert evs(r_again) == [] and r_again["status"] == "partial"
    # recovered: the stop comes again, same id, with the A+ alert's plan; the A+ entry arrives once
    db.colls["gajjala_alerts"].fail = False
    r2 = run(db, strategy="gajjala", symbol="NTZ", types=",".join(EV.TYPES), cursor=_nxt(r_again))
    t2 = by_type(r2)
    assert "aplus_again" not in t2 and len(t2["aplus"]) == 1
    (st2,) = t2["stopped"]
    assert st2["event_id"] == st["event_id"]
    assert (st2["plan"]["trigger"], st2["plan"]["stop"], st2["plan_basis"]) == (0.40, 0.3819, "aplus_alert")
    assert st2["invalidation"]["prior_event_id"] == f"gg:alert:{NTZ_ALERT}"
    (inv2,) = t2["setup_invalid"]
    assert inv2["plan"] is None and inv2["plan_reason"] == EV.LATER_CYCLE      # the true answer, now known
    assert [e["state"] for e in t2["state_change"]].count("aplus") == 1
    assert "d" not in _body(r2, filters)
    r3 = run(db, strategy="gajjala", symbol="NTZ", types=",".join(EV.TYPES), cursor=_nxt(r2))
    assert evs(r3) == []


def test_potentials_unread_alone_never_marks_an_alert_event_degraded():
    db = base_db()
    db.colls["gajjala_potentials"].fail = True
    r = run(db, since=DAY, strategy="gajjala", symbol="NTZ")
    (ap,) = evs(r)
    assert ap["type"] == "aplus" and ap["plan"]["stop"] == 0.3819
    assert "d" not in _body(r) and r["freshness"]["floor_at"] == DAY_FLOOR


def _late_exit_db():
    late_id = "LUK:2026-12-23|AAA|opening_range_high#late"
    la = {"_id": late_id, "date": "2026-12-23", "symbol": "AAA", "setup": "opening_range_high", "state": "late",
          "at": "2026-12-23T10:01:00-05:00", "trigger": 10.0, "stop": 9.5, "frame": "1m",
          "entry_bar_t": "2026-12-23 10:00"}
    led = _ledger("2026-12-23", "AAA", "opening_range_high", walk=_walk(), graded_at="2026-12-24T01:01:00+00:00")
    return FK.fake_db({"luk_alerts": [la], "luk_ledger": [led]}), late_id


def test_luk_exit_with_unread_alerts_says_unread_not_no_prior():
    db, late_id = _late_exit_db()
    db.colls["luk_alerts"].fail = True
    r1 = run(db, since="2026-12-23", strategy="luk_long", types="stopped")
    (x,) = evs(r1)
    assert r1["status"] == "partial"
    assert x["invalidation"]["prior_event_id"] is None and x["invalidation"].get("prior_rung") is None
    assert r1["null_reasons"]["events[].invalidation.prior_event_id"] == EV.ALERTS_UNREAD
    assert x["plan"]["stop"] == 9.5                                   # the plan is the ledger's own copy
    db.colls["luk_alerts"].fail = False
    r2 = run(db, strategy="luk_long", types="stopped", cursor=_nxt(r1))
    (x2,) = evs(r2)
    assert x2["event_id"] == x["event_id"] and x2["invalidation"]["prior_event_id"] == f"luk:alert:{late_id}"


def test_luk_exit_with_readable_empty_alerts_still_says_no_prior():
    led = _ledger("2026-12-23", "AAA", "opening_range_high", walk=_walk(), graded_at="2026-12-24T01:01:00+00:00")
    r = run(FK.fake_db({"luk_ledger": [led]}), since="2026-12-23", strategy="luk_long", types="stopped")
    (x,) = evs(r)
    assert r["status"] == "ok" and x["invalidation"]["prior_event_id"] is None
    assert r["null_reasons"]["events[].invalidation.prior_event_id"] == EV.NO_PRIOR


def test_partial_read_too_many_to_remember_refuses_and_the_cursor_survives(monkeypatch):
    monkeypatch.setattr(EV, "MAX_SEEN", 2)
    db = base_db()
    db.colls["luk_short_alerts"].fail = True
    r1 = run(db, since=DAY, strategy="all", limit=20)
    assert r1["status"] == "partial" and r1["data"]["page"]["returned_n"] == 2
    r2 = run(db, strategy="all", limit=20, cursor=_nxt(r1))
    assert r2["status"] == "unavailable" and r2["error"]["code"] == "source_unread"
    assert "retry_after_sec" not in r2["error"]                        # no invented wait
    db.colls["luk_short_alerts"].fail = False
    r3 = run(db, strategy="all", limit=20, cursor=_nxt(r1))
    assert r3["status"] == "ok"
    assert f"luk:short:{GDX_ID}" in [e["event_id"] for e in evs(r3)]


def test_cursor_degraded_list_must_be_a_subset_of_seen():
    filters = {"strategy": "all", "types": list(EV.DEFAULT_TYPES), "symbol": ""}
    bad = P.encode(EV.TOOL, filters, {"k": [DAY_FLOOR, ""], "s": ["0123456789"], "d": ["abcdefabcd"]})
    assert run(base_db(), cursor=bad)["error"]["code"] == "bad_cursor"
    junk = P.encode(EV.TOOL, filters, {"k": [DAY_FLOOR, ""], "s": ["0123456789"], "d": "0123456789"})
    assert run(base_db(), cursor=junk)["error"]["code"] == "bad_cursor"
    ok = P.encode(EV.TOOL, filters, {"k": [DAY_FLOOR, ""], "s": ["0123456789"], "d": ["0123456789"]})
    assert run(base_db(), cursor=ok)["status"] in ("ok", "empty")
