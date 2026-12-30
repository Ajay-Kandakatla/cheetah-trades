"""🥇 Luk undercut / reclaim — the two fixes asked for before any shadow run (readiness note 2026-12-30, B2 and B3).

B2  a chain that had finished before its name's first read is never recorded; everything else still is.
B3  the shipped name list makes no provider or index-list download, and the rows expire by the house retention.
Made-up names, hand-made minutes, in-memory store. Refused sockets are COUNTED: the runner swallows a raise, a count shows it.
"""
from __future__ import annotations

import socket
from datetime import date, timedelta

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.luk import undercut_cohorts as UC
from chart_maps.luk import undercut_run as UR
from chart_maps.luk import undercut_store as US
from chart_maps.luk import undercut_view as UV
from supply_demand import demand_reentry as DR
from tests.test_gajjala_store import FakeColl
from tests.test_luk_undercut_rules_2026_12_30 import BROKE, D, HELD, PREV, build, raw_day
from tests.test_luk_undercut_run_2026_12_30 import SESSION, World, at, ids

UNDER = [101, 100.5, 99.5, 99.4, 99.4, 99.4, 99.4, 99.4, 99.4, 99.4, 99.4]          # 09:33 closes under 100 and stays there
FULL = [f"{D}|AAA|ema9|{s}" for s in ("breach", "confirm_5m", "reclaim_1m")]


@pytest.fixture(autouse=True)
def reached(monkeypatch) -> list:
    """Every socket or stock-list request a run tried. The switch is on; the name list is the shipped one."""
    tried: list = []

    def refuse(what):
        def no(*a, **k):
            tried.append(what)
            raise OSError(f"refused: {what}")
        return no
    monkeypatch.setattr(socket.socket, "connect", refuse("connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", refuse("connect_ex"))
    monkeypatch.setattr(socket, "create_connection", refuse("create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", refuse("getaddrinfo"))
    monkeypatch.setattr(DR, "_resolve_universe", refuse("stock list"))
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", True)
    return tried


def upto(hms, closes=HELD):
    """The name's bars as a pass at `hms` has them."""
    return build(raw_day(closes), now=hms)


# ── B2: no history rows ────────────────────────────────────────────────────────────────────────────────────────
def test_negative_a_chain_finished_before_the_first_read_is_never_recorded():
    w = World()
    w.run(at("10:26:08"), {"BBB": upto("10:26:08", [101] * 60)})
    for hms in ("10:31:08", "10:36:08", "15:56:08"):            # AAA joins at 10:31; its chain ended at 09:40
        out = w.run(at(hms), {"AAA": upto(hms)})
        assert ids(w) == [] and sum(out["new"].values()) == 0 and out["before_first_read_n"] > 0
        assert out["cohorts"]["luk_pass"]["names_read"] == ["AAA"], "read, and counted as read"
    assert w.qqq == 0 and w.sect == [], "nothing new: no context is read"


def test_negative_its_later_low_is_not_recorded_on_its_own():
    w, closes = World(), HELD + [100.4] * 60                    # the low of day trades again long after the chain ended
    w.run(at("10:01:08"), {"AAA": upto("10:01:08", closes)})
    later = closes[:35] + [99.0] + closes[36:]
    w.run(at("10:11:08"), {"AAA": upto("10:11:08", later)})
    assert ids(w, "ema9") == []


def test_a_chain_still_open_at_the_first_read_is_recorded_and_goes_on():
    w = World()
    w.run(at("10:31:08"), {"AAA": upto("10:31:08", UNDER + [99.4] * 48)})
    assert ids(w, "ema9") == [f"{D}|AAA|ema9|breach"]
    assert w.events()[f"UR:{D}|AAA|ema9|breach"]["late"] is True, "found late, and says so"
    back = UNDER + [99.4] * 48 + [100.6] * 10                   # over the level from 10:30
    w.run(at("10:41:08"), {"AAA": upto("10:41:08", back)})
    assert ids(w, "ema9") == FULL


def test_a_verdict_the_first_read_is_on_time_for_belongs_to_it():
    w = World()
    w.run(at("09:41:08"), {"AAA": upto("09:41:08")})            # the 09:40 five-minute bar closed 68 seconds before
    assert ids(w, "ema9") == FULL and w.events()[f"UR:{FULL[1]}"]["late"] is False


@pytest.mark.parametrize("hms,kept", [("09:45:30", True), ("09:45:31", False)])
def test_the_edge_is_the_late_rule_itself(hms, kept):
    """Verdict 09:40 + one cadence + the settle time, both by name."""
    assert GC.PASS_CADENCE_SEC + GC.BAR_SETTLE_SEC == 330
    w = World()
    w.run(at(hms), {"AAA": upto(hms)})
    assert bool(ids(w, "ema9")) is kept


def test_a_name_on_the_list_before_the_open_keeps_its_day_through_a_gap_in_the_passes():
    w = World()
    w.run(at("04:01:08"), {"AAA": upto("09:30:00")})            # its bars are there, no regular minute yet
    w.run(at("11:26:08"), {"AAA": upto("11:26:08")})
    assert ids(w, "ema9") == FULL and w.status["before_first_read_n"] == 0
    assert all(d["late"] is True for d in w.events().values() if d["kind"] == "ema9")
    assert w.status["first_read"] == {"AAA": at("04:01:08")}


def test_a_chain_that_ran_after_the_first_read_is_recorded_after_a_gap():
    w = World()
    w.run(at("09:32:35"), {"AAA": upto("09:32:35", BROKE)})
    w.run(at("10:31:08"), {"AAA": upto("10:31:08", BROKE)})
    assert ids(w, "ema9") == [f"{D}|AAA|ema9|{s}" for s in ("breach", "invalidated", "reclaim_1m", "unconfirmed_5m")]


def test_negative_after_the_close_a_new_name_brings_no_open_chain_either():
    w = World()
    w.run(at("16:31:08"), {"AAA": upto("16:31:08", UNDER)})     # no reclaim, and the session is over
    assert ids(w) == [] and w.status["before_first_read_n"] > 0
    on_time = World()
    on_time.run(at("16:01:08"), {"AAA": upto("16:01:08", UNDER)})
    assert ids(on_time, "ema9") == [f"{D}|AAA|ema9|breach"]


def test_a_chain_on_file_goes_on_when_the_first_read_is_lost():
    w = World()
    w.run(at("09:33:35"), {"AAA": upto("09:33:35")})
    assert ids(w, "ema9") == FULL[:1]
    del w.c.docs["status"]
    w.run(at("10:31:08"), {"AAA": upto("10:31:08")})
    assert ids(w, "ema9") == FULL


def test_the_first_read_is_per_session_and_survives_a_failed_run(monkeypatch):
    w = World()
    w.run(at("09:32:35"), {"AAA": upto("09:32:35")})
    with monkeypatch.context() as m:
        m.setattr(UR, "_read", lambda *a, **k: 1 / 0)
        assert w.run(at("09:36:08"), {"AAA": upto("09:36:08")})["state"] == "error"
    assert w.status["first_read"] == {"AAA": at("09:32:35")}
    w.run(at("04:01:08", "2026-12-31"), {}, session=date(2026, 12, 31))
    assert w.status["first_read"] == {}


def test_the_first_read_comes_back_from_the_store_without_a_zone():
    w = World()
    w.run(at("09:32:35"), {"AAA": upto("09:32:35")})
    w.c.docs["status"]["first_read"] = {"AAA": w.status["first_read"]["AAA"].replace(tzinfo=None)}
    w.run(at("10:31:08"), {"AAA": upto("10:31:08")})
    assert ids(w, "ema9") == FULL, "Mongo hands back naive UTC"


def test_negative_a_name_that_could_not_be_read_has_no_first_read():
    class Broken:
        @property
        def by(self):
            raise RuntimeError("x")
    w = World()
    out = w.run(at("09:41:08"), {"BAD": Broken(), "AAA": upto("09:41:08")})
    assert list(out["first_read"]) == ["AAA"]


# ── B3: no download ────────────────────────────────────────────────────────────────────────────────────────────
def test_the_shipped_list_is_the_luk_pass_alone():
    assert LC.LUK_UNDERCUT_COHORTS == (UC.LUK_PASS,)


def test_the_cohort_builder_of_the_shipped_list_reaches_no_network(reached):
    """The real builder (`members_fn` not injected) with every socket and the stock-list loader refused and counted."""
    w = World()
    out = w.run(at("09:41:08"), {"AAA": upto("09:41:08")}, members_fn=None)
    assert reached == []
    assert list(out["cohorts"]) == ["luk_pass"] and out["state"] == "ok" and out["read_errors"] == []
    assert ids(w, "ema9") == FULL and {tuple(d["cohorts"]) for d in w.events().values()} == {("luk_pass",)}
    assert [k for k in w.c.docs if k.startswith("members")] == [] and out["extra_bars"] is None


def test_negative_the_same_run_with_the_golden_cross_list_does_reach_out(monkeypatch, reached):
    """Why it is left out, and proof that the count above can see a download."""
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", (UC.LUK_PASS, UC.GOLDEN))
    out = World().run(at("09:41:08"), {"AAA": upto("09:41:08")}, members_fn=None)
    assert reached == ["stock list"] and out["cohorts"]["golden_cross"]["state"] == "error"


def test_the_page_names_no_golden_cross_while_it_is_left_out(monkeypatch):
    w = World()
    w.run(at("09:41:08"), {"AAA": upto("09:41:08")})
    got = UV.build("golden_cross", coll=w.c, now=at("09:42"))
    assert got["cohort"] == "luk_pass" and [c["key"] for c in got["cohorts"]] == ["luk_pass"]
    assert "Golden Cross" not in str(got)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", (UC.LUK_PASS, UC.GOLDEN))
    assert "Golden Cross" in UV.fold()[-1]


# ── B3: the expiry ─────────────────────────────────────────────────────────────────────────────────────────────
def test_the_rows_expire_by_the_house_retention(monkeypatch):
    w = World()
    w.run(at("09:41:08"), {"AAA": upto("09:41:08")})
    ttl = {"expireAfterSeconds": GC.LEDGER_TTL_DAYS * 86400}
    assert w.c.indexes == [((("date", 1), ("symbol", 1)), {}), ((("at", 1),), ttl)]
    monkeypatch.setattr(LC, "LUK_UNDERCUT_TTL_DAYS", 2)
    c = FakeColl()
    US.ensure_index(c)
    assert c.indexes[1][1] == {"expireAfterSeconds": 2 * 86400}, "read from the constant"


def test_every_stored_doc_carries_the_date_the_expiry_reads(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", (UC.LUK_PASS, UC.GOLDEN))
    w = World(golden=["EEE"])
    w.run(at("09:41:08"), {"AAA": upto("09:41:08")})
    assert {d["rec"] for d in w.c.docs.values()} == {"event", "members", "status"}
    now = at("09:41:08")
    assert all(now <= d["at"] <= now + timedelta(seconds=w.write_after) for d in w.c.docs.values())


def test_negative_one_failing_index_does_not_cost_the_other_or_the_run():
    class NoKey(FakeColl):
        def create_index(self, spec, **kw):
            if not kw:
                raise RuntimeError("x")
            super().create_index(spec, **kw)
    w = World(coll=NoKey())
    assert w.run(at("09:41:08"), {"AAA": upto("09:41:08")})["state"] == "ok"
    assert [k for k, _ in w.c.indexes] == [(("at", 1),)] and ids(w, "ema9") == FULL


def test_the_day_before_is_still_on_file_when_the_daily_read_asks_for_it():
    assert LC.LUK_UNDERCUT_TTL_DAYS > (SESSION - date.fromisoformat(PREV)).days
