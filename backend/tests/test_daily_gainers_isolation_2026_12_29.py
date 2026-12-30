"""Daily Gainers: a build touches its own collection and nothing else. His watch list, its seats and its caps stay as they are."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from daily_gainers import build as B
from daily_gainers import constants as C
from tests._daily_gainers_fakes import ET, NIGHT, S, S_ISO, Db, bar, market, no_net  # noqa: F401

MAY_READ = {"price_cache", "si_share_basis", "levered_etf_map", "etf_info_cache", "promo_universe_adds", "gajjala_reads", C.COLL}


def others(db):
    return {k: v for k, v in db.dump().items() if k != C.COLL}


def test_a_build_reads_and_writes_only_its_own():
    db = Db(market())
    before = others(db)
    assert B.build(NIGHT, db=db)["state"] == "written"
    assert set(db.reads) == MAY_READ and set(db.writes) == {C.COLL} and others(db) == before


def test_the_rollover_keeps_the_old_list_and_every_manual_name():
    db = Db(market())
    B.build(NIGHT, db=db)
    first = db.dump()[C.COLL]
    d = S + timedelta(days=1)
    for doc in db.data["price_cache"]:
        c = doc["bars"][-1]["close"]
        doc["bars"].append(bar(d, c, c * 1.1, c, c * 1.05, 5e6))
        doc["cached_at"] = datetime(2026, 12, 30, 16, 30, tzinfo=ET).timestamp()
    before = others(db)
    assert B.build(NIGHT + timedelta(days=1), db=db)["state"] == "written"
    assert [x["_id"] for x in db.data[C.COLL]] == [S_ISO, d.isoformat()] and db.data[C.COLL][:1] == first
    assert others(db) == before and before["gajjala_watch_list"][0]["symbols"] == [f"W{i:02d}" for i in range(18)]


@pytest.mark.parametrize("coll", sorted(MAY_READ))
def test_NEGATIVE_a_failed_build_changes_nothing_anywhere(coll):
    db = Db(market())
    db.fail.add(coll)
    before = db.dump()
    assert B.build(NIGHT, db=db)["state"] == "failed"
    assert db.dump() == before and db.writes == []


def test_the_seat_caps_are_the_ones_he_set():
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala_watch import constants as WC
    assert WC.MAX_SYMBOLS == WC.AUTO_MAX_SYMBOLS == GC.GG_WATCH_N == 18
