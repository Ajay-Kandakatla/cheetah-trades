"""chart_maps/luk/undercut_run.py, undercut_store.py and the hook in run.py (spec luk-undercut §3.3 / §3.5 / §3.6, W3, 2026-12-30).

Real detector and cohort code on hand-made minutes (the builder of the W1 test file); every outside read is injected; the
store is in memory; sockets refused.
"""
from __future__ import annotations

import copy
import socket
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from chart_maps import ema_reads as ER
from chart_maps import golden_cross_tab as GCT
from chart_maps.gajjala import store as GS
from chart_maps.luk import bars as BA
from chart_maps.luk import constants as LC
from chart_maps.luk import run as LR
from chart_maps.luk import undercut as U
from chart_maps.luk import undercut_cohorts as UC
from chart_maps.luk import undercut_run as UR
from chart_maps.luk import undercut_store as US
from sepa.short_term import build as STB
from tests import test_luk_run as TR
from tests.test_gajjala_store import FakeColl
from tests.test_luk_undercut_rules_2026_12_30 import BROKE, D, ET, HELD, PREV, PREV2, build, ema_read, facts, raw_day

SESSION, UTC = date(2026, 12, 30), timezone.utc
FIVE_LIMITS = ("LUK_UNDERCUT_TOLERANCE_PCT", "LUK_UNDERCUT_MIN_DEPTH_PCT", "LUK_UNDERCUT_MAX_BARS",
               "LUK_UNDERCUT_REARM", "LUK_UNDERCUT_COOLDOWN_SEC")
SECT = {"name": "Energy", "industry": None, "heat": None}
QQQ = {"state": "ok", "bar_t": "09:40", "close": 512.4, "vwap": 511.9, "side": "above", "why": None}


@pytest.fixture(autouse=True)
def _on_and_offline(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a test reached for a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", True)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", ("luk_pass", "golden_cross"))   # ships ("luk_pass",): the shadow-fixes file


def at(hms: str, day: str = D) -> datetime:
    return datetime.fromisoformat(f"{day}T{hms if len(hms) > 5 else hms + ':00'}").replace(tzinfo=ET)


def never(*a, **k):
    raise AssertionError("this must not be called")


# ── the world one run sees ─────────────────────────────────────────────────────────────────────────────────────
class World:
    """Every seam of `after_pass`, spied. `level` = the 9 EMA and the prior-day low sit at 100, all else far under."""

    def __init__(self, coll=None, golden=(), stale=0):
        self.c = coll if coll is not None else FakeColl()
        self.golden, self.stale = golden if isinstance(golden, Exception) else list(golden), stale
        self.now_reads, self.chunks, self.built, self.qqq, self.sect = [], [], 0, 0, []
        self.splits, self.split_asked = {}, []
        self.sides = {}                                         # {SYM: (sides on D-1, sides on D-2)}
        self.write_after = 23

    def reads(self, symbols, now=None):
        self.now_reads.append(now)
        self.chunks.append(len(symbols))
        day = now.astimezone(ET).date().isoformat()
        as_of, i = (PREV, 0) if day == D else (PREV2, 1)
        return {"reads": {s: {"daily": ema_read(100.0, 1.0, 1.0, as_of=as_of,
                                                sides=self.sides.get(s, (("above",) * 3,) * 2)[i])} for s in symbols}}

    def load_splits(self, names):
        self.split_asked.append(list(names))
        if isinstance(self.splits, Exception):
            raise self.splits
        return self.splits

    def members(self, session):
        self.built += 1
        if isinstance(self.golden, Exception):
            raise self.golden
        return {"_id": f"members|golden_cross|{session.isoformat()}", "rec": "members", "schema": 1,
                "date": session.isoformat(), "cohort": "golden_cross", "as_of": PREV, "built_at": self.build_clock,
                "scanned_n": 2740, "stale_n": self.stale, "no_bars_n": 0, "short_history_n": 0, "fired_n": 1,
                "floor_usd": 10_000_000,
                "members": [{"symbol": s, "cross_date": PREV, "sessions_ago": 0} for s in self.golden]}

    def get_qqq(self, iso):
        self.qqq += 1
        return dict(QQQ)

    def get_sectors(self, symbols):
        self.sect.append(list(symbols))
        return {s: dict(SECT) for s in symbols}

    def run(self, now, frames, *, fcts=None, session=SESSION, **over):
        self.build_clock = now.astimezone(UTC)
        kw = dict(frames=frames, facts=fcts if fcts is not None else {s: facts(100.0) for s in frames}, asked_n=9,
                  load_day=never, budget_left=60.0, coll=self.c, reads_fn=self.reads, splits_fn=self.load_splits,
                  members_fn=self.members, qqq_fn=self.get_qqq, sectors_fn=self.get_sectors,
                  write_clock=lambda: now + timedelta(seconds=self.write_after))
        kw.update(over)
        return UR.after_pass(now, session, **kw)

    def events(self) -> dict:
        return {k: d for k, d in self.c.docs.items() if d["rec"] == "event"}

    @property
    def status(self):
        return self.c.docs["status"]


def bars(closes=HELD, now="09:40:30", **kw):
    return build(raw_day(closes, **kw), now=now)


def ids(world, kind=None) -> list:
    return sorted(k[3:] for k, d in world.events().items() if kind in (None, d["kind"]))


# ── one run ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_one_run_stores_the_chain_in_the_frozen_shape():
    w = World(golden=["AAA"])
    out = w.run(at("09:41:08"), {"AAA": bars()})
    chain = [f"{D}|AAA|ema9|{s}" for s in ("breach", "confirm_5m", "reclaim_1m")]
    assert ids(w, "ema9") == chain
    doc = w.events()[f"UR:{D}|AAA|ema9|reclaim_1m"]
    assert set(doc) == {"_id", "rec", "schema", "date", "symbol", "cohorts", "kind", "family", "stage", "bar_frame", "bar_t",
                        "bar_close", "level", "level_src", "level_as_of", "level_moves", "breach_t", "reclaim_t",
                        "inval_level", "inval_src", "split_checked", "pass_at", "seen_at", "lag_sec", "late", "context", "at"}
    assert (doc["date"], doc["symbol"], doc["cohorts"]) == (D, "AAA", ["luk_pass", "golden_cross"])
    assert (doc["bar_t"], doc["breach_t"], doc["level"], doc["inval_level"]) == (f"{D} 09:35", f"{D} 09:33", 100.0, 99.4)
    assert (doc["pass_at"], doc["seen_at"]) == (f"{D}T09:41:08-05:00", f"{D}T09:41:31-05:00")
    assert doc["at"] == at("09:41:31") and doc["split_checked"] is True
    assert set(doc["context"]) == {"slopes", "slopes_as_of", "slopes_lookback", "sector", "qqq"}
    st = w.status
    assert set(st) == {"_id", "rec", "schema", "date", "at", "written_at", "state", "error", "bars_through", "split_checked",
                       "split_names", "cohorts", "last_read", "first_read", "before_first_read_n", "extra_bars", "new", "write_failed_n", "read_errors", "wall_ms"}
    assert (st["state"], st["error"], st["bars_through"], st["read_errors"]) == ("ok", None, f"{D} 09:40", [])
    assert st["at"] == at("09:41:08") and st["written_at"] == at("09:41:31") and st["last_read"] == {"AAA": "09:41"}
    luk, gold = st["cohorts"]["luk_pass"], st["cohorts"]["golden_cross"]
    assert (luk["n"], luk["asked_n"], luk["names_read"]) == (1, 9, ["AAA"]) and luk["kinds"]["ema9"]["read_n"] == 1
    assert (gold["n"], gold["names_read"], gold["daily_read_n"], gold["daily_unavailable"]) == (1, ["AAA"], 1, {})
    assert gold["sides"] == {"AAA": {"9": "above", "21": "above", "50": "above"}}
    assert st["new"]["breach"] == len([1 for d in w.events().values() if d["stage"] == "breach"])
    assert out["state"] == "ok"


def test_the_stored_docs_come_back_as_a_served_page():
    from chart_maps.luk import undercut_view as UV
    w = World(golden=["AAA", "EEE"])
    w.sides["EEE"] = (("below", "above", "above"), ("above",) * 3)
    w.run(at("09:41:08"), {"AAA": bars()})
    got = UV.build("golden_cross", coll=w.c, now=at("09:42"))
    assert got["state"] == "ok" and got["main"]["groups"][0]["rows"][0]["symbol"] == "AAA"
    assert [r["symbol"] for r in got["daily"]["rows"]] == ["EEE"]
    assert [m["intraday"] for m in got["members"]["rows"]] == ["read", "no_bars"]


def test_switch_off_touches_nothing():
    LC.LUK_UNDERCUT_ON = False                                  # the fixture's monkeypatch restores it
    got = UR.after_pass(at("09:41"), SESSION, frames=never, facts=never, asked_n=1, load_day=never, budget_left=1,
                        reads_fn=never, splits_fn=never, members_fn=never, qqq_fn=never, sectors_fn=never, write_clock=never)
    assert got == {"state": "off"}


def test_dry_writes_nothing_and_says_what_it_would():
    w = World(golden=["AAA"])
    out = w.run(at("09:41:08"), {"AAA": bars()}, dry=True)
    assert f"UR:{D}|AAA|ema9|breach" in out["would_write"]
    assert w.c.docs == {} and w.c.writes == 0 and w.c.indexes == []


# ── insert once ────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_same_frames_twice_write_no_event_twice():
    w = World(golden=["AAA"])
    w.run(at("09:41:08"), {"AAA": bars()})
    first = copy.deepcopy(w.events())
    out = w.run(at("09:46:08"), {"AAA": bars()})
    assert w.events() == first and sum(out["new"].values()) == 0
    assert (w.qqq, len(w.sect)) == (1, 1), "nothing new: no context is read"


def test_five_passes_over_a_growing_day_are_one_doc_per_id():
    w, seen = World(), {}
    day = raw_day(BROKE)
    for hms in ("09:33:30", "09:35:30", "09:36:30", "09:38:30", "09:41:08"):
        w.run(at(hms), {"AAA": build(day, now=hms)})
        for k, d in w.events().items():
            assert seen.setdefault(k, d) == d, "a stored doc changed"
    assert ids(w, "ema9") == [f"{D}|AAA|ema9|{s}" for s in ("breach", "invalidated", "reclaim_1m", "unconfirmed_5m")]
    whole = World()
    whole.run(at("09:41:08"), {"AAA": build(day, now="09:41:08")})
    assert ids(whole) == ids(w)


def test_minutes_that_arrive_late_leave_only_the_right_5m_verdict_on_file():
    from tests.test_luk_undercut_rules_2026_12_30 import FADES
    w = World()
    out = w.run(at("09:40:31"), {"AAA": bars(FADES[:8], now="09:40:31")})     # two minutes behind: 09:40 looks held
    assert ids(w, "ema9") == [f"{D}|AAA|ema9|{s}" for s in ("breach", "reclaim_1m")]
    assert out["new"]["confirm_5m"] == out["new"]["unconfirmed_5m"] == 0
    w.run(at("09:45:31"), {"AAA": bars(FADES, now="09:45:31")})
    assert ids(w, "ema9") == [f"{D}|AAA|ema9|{s}" for s in ("breach", "reclaim_1m", "unconfirmed_5m")]
    w.run(at("09:50:31"), {"AAA": bars(FADES + [101] * 5, now="09:50:31")})
    assert f"{D}|AAA|ema9|confirm_5m" not in ids(w, "ema9"), "judged once: a later bar over the level changes nothing"


def test_two_overlapping_runs_insert_once():
    w = World()
    other = World(coll=w.c)
    real = w.c.update_one

    def race(q, upd, upsert=False):                             # the other run lands between this one's read and its write
        if other is not None and not getattr(race, "done", False):
            race.done = True
            other.run(at("09:41:08"), {"AAA": bars()})
        return real(q, upd, upsert=upsert)
    w.c.update_one = race
    out = w.run(at("09:41:09"), {"AAA": bars()})
    assert sum(out["new"].values()) == 0 and out["write_failed_n"] == 0
    assert all(d["pass_at"].endswith("09:41:08-05:00") for d in w.events().values())


def test_negative_an_insert_that_did_not_land_is_counted_and_found_again():
    class Deaf(FakeColl):
        def update_one(self, q, upd, upsert=False):
            return SimpleNamespace(upserted_id=None, matched_count=0)
    w = World(coll=Deaf())
    out = w.run(at("09:41:08"), {"AAA": bars()})
    assert out["write_failed_n"] > 0 and sum(out["new"].values()) == 0 and w.events() == {}
    again = World()
    again.c.docs = w.c.docs
    out = again.run(at("09:46:08"), {"AAA": bars()})
    assert out["write_failed_n"] == 0 and out["new"]["reclaim_1m"] > 0


def test_claim_answers():
    c = FakeColl()
    assert US.claim(c, "UR:x", {"a": 1}) is True and US.claim(c, "UR:x", {"a": 2}) is False
    assert c.docs["UR:x"] == {"_id": "UR:x", "a": 1}
    assert US.claim(None, "UR:x", {}) is None and US.claim(FakeColl(fail=True), "UR:x", {}) is None

    class Dup(FakeColl):
        def update_one(self, *a, **k):
            from pymongo.errors import DuplicateKeyError
            raise DuplicateKeyError("dup")
    assert US.claim(Dup(), "UR:x", {}) is False


def test_negative_stored_events_unreadable_means_no_insert_and_an_error():
    class HalfDown(FakeColl):
        def find(self, *a, **k):
            raise RuntimeError("down")
    w = World(coll=HalfDown(), golden=["AAA"])
    out = w.run(at("09:41:08"), {"AAA": bars()})
    assert out["state"] == "error" and out["error"] == UR.STORED_UNREAD
    assert w.events() == {} and w.built == 0 and w.status["state"] == "error"


def test_negative_no_store_at_all_is_an_error_not_a_raise(monkeypatch):
    monkeypatch.setattr(GS, "_coll", lambda name: None)
    assert World().run(at("09:41:08"), {"AAA": bars()}, coll=None)["error"] == UR.NO_STORE
    assert World(coll=FakeColl(fail=True)).run(at("09:41:08"), {"AAA": bars()})["state"] == "error"


# ── the Golden Cross board ─────────────────────────────────────────────────────────────────────────────────────
def test_the_board_is_built_once_per_session_when_nothing_was_stale():
    w = World(golden=["EEE"])
    for hms in ("09:41:08", "09:46:08", "15:56:08"):
        w.run(at(hms), {})
    assert w.built == 1
    w.run(at("04:01:08", "2026-12-31"), {}, session=date(2026, 12, 31))
    assert w.built == 2


def test_the_board_is_built_again_after_the_ttl_while_names_had_old_bars():
    w = World(golden=["EEE"], stale=2740)
    w.run(at("04:01"), {})
    w.run(at("04:06"), {})
    assert w.built == 1
    w.golden, w.stale = ["EEE", "FFF"], 0
    late = at("04:01") + timedelta(seconds=GCT.MEMO_TTL_SEC)
    w.run(late, {})
    assert w.built == 2 and w.status["cohorts"]["golden_cross"]["n"] == 2
    w.run(late + timedelta(hours=3), {})
    assert w.built == 2


def test_negative_a_failed_build_keeps_the_older_list_and_the_luk_names():
    w = World(golden=["EEE"], stale=5)
    w.run(at("04:01"), {})
    w.golden = RuntimeError("no bars")
    out = w.run(at("09:41:08"), {"AAA": bars()})
    gold = out["cohorts"]["golden_cross"]
    assert (gold["state"], gold["error"], gold["n"]) == ("error", "RuntimeError", 1)
    assert out["state"] == "ok" and out["cohorts"]["luk_pass"]["state"] == "ok" and ids(w, "ema9")
    first = World(golden=RuntimeError("x"))
    out = first.run(at("09:41:08"), {"AAA": bars()})
    assert out["cohorts"]["golden_cross"]["n"] is None and ids(first, "ema9")
    first.golden = ["EEE"]
    first.run(at("09:46:08"), {"AAA": bars()})
    assert first.built == 2 and first.status["cohorts"]["golden_cross"]["state"] == "ok"


def test_a_member_without_bars_gets_the_daily_read_only_and_no_request():
    w = World(golden=["AAA", "EEE"])
    w.sides["EEE"] = (("below", "below", "above"), ("above", "below", "above"))
    out = w.run(at("09:41:08"), {"AAA": bars()})                # load_day = never
    assert out["extra_bars"] is None
    assert [i for i in ids(w) if "|EEE|" in i] == [f"{PREV}|EEE|ema9|daily_close_under"]
    doc = w.events()[f"UR:{PREV}|EEE|ema9|daily_close_under"]
    assert (doc["date"], doc["bar_t"], doc["bar_frame"], doc["late"]) == (PREV, f"{PREV} 16:00", "1d", None)
    assert doc["context"]["qqq"] is None and doc["cohorts"] == ["golden_cross"]
    assert out["cohorts"]["golden_cross"]["names_read"] == ["AAA"]


def test_the_daily_stage_is_written_before_the_open_and_once_a_day():
    w = World(golden=["EEE"])
    w.sides["EEE"] = (("below", "above", "above"), ("above",) * 3)
    out = w.run(at("04:01:08"), {"AAA": build(raw_day(HELD), now="09:30:00")})
    assert ids(w) == [f"{PREV}|EEE|ema9|daily_close_under"]
    assert out["bars_through"] is None and out["cohorts"]["luk_pass"] == {
        "state": "ok", "error": None, "n": 1, "asked_n": 9, "names_read": [], "kinds": {}}
    assert out["last_read"] == {} and w.qqq == 0
    assert w.events()[f"UR:{PREV}|EEE|ema9|daily_close_under"]["lag_sec"] == 12 * 3600 + 91
    for hms in ("04:06:08", "09:41:08", "15:56:08"):
        assert sum(w.run(at(hms), {})["new"].values()) == 0
    assert len(w.events()) == 1


def test_bars_loaded_for_a_golden_cross_name_never_make_it_a_luk_name(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_GOLDEN_BARS_ON", True)
    asked = []

    def load(sym, day, **kw):
        asked.append((sym, day))
        return raw_day(HELD)
    w = World(golden=["AAA", "EEE"])
    out = w.run(at("09:41:08"), {"AAA": bars()}, load_day=load)
    assert asked == [("EEE", SESSION)], "one request, only for the name the pass did not load"
    assert out["extra_bars"] == {"asked": 1, "loaded": 1, "no_bars": 0, "failed": 0, "over_budget": 0}
    assert out["cohorts"]["luk_pass"]["names_read"] == ["AAA"]
    assert w.events()[f"UR:{D}|EEE|ema9|breach"]["cohorts"] == ["golden_cross"]
    assert w.events()[f"UR:{D}|AAA|ema9|breach"]["cohorts"] == ["luk_pass", "golden_cross"]
    assert all(d["cohorts"] == ["golden_cross"] for d in w.events().values() if d["symbol"] == "EEE")
    from chart_maps.luk import undercut_view as UV
    luk, gold = (UV.build(c, coll=w.c, now=at("09:42")) for c in ("luk_pass", "golden_cross"))
    assert "EEE" not in str(luk["main"]) + str(luk["vwap"]) and "'EEE'" in str(gold["main"])
    assert luk["summary_text"].startswith("Luk list at 09:41, names: 1 first 5-min close above")


def test_a_cohort_he_takes_off_is_not_built_or_read(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", ("luk_pass",))
    w = World(golden=["EEE"])
    out = w.run(at("09:41:08"), {"AAA": bars()})
    assert w.built == 0 and list(out["cohorts"]) == ["luk_pass"]


# ── the clocks ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_lag_is_measured_to_the_write_clock():
    a, b = World(), World()
    b.write_after = a.write_after + 90
    for w in (a, b):
        w.run(at("09:41:08"), {"AAA": bars()})
    key = f"UR:{D}|AAA|ema9|reclaim_1m"
    assert a.events()[key]["lag_sec"] == 6 * 60 + 31 and b.events()[key]["lag_sec"] == 6 * 60 + 31 + 90
    assert a.events()[key]["late"] == b.events()[key]["late"], "late is the pass clock's"


@pytest.mark.parametrize("bar,pass_at,prev,late", [
    ("10:10:00", "10:11:08", "10:06:08", False),                # not closed at the previous pass
    ("10:05:00", "10:10:00", "10:06:08", True),                 # closed and settled then: that pass should have had it
    ("10:05:38", "10:11:08", "10:06:08", True),                 # settled exactly at the previous pass
    ("10:05:39", "10:11:08", "10:06:08", False),
    ("10:12:00", "11:41:00", "10:11:00", True),                 # a 90-minute gap in the runs
    ("09:45:00", "13:00:00", None, True),                       # the first run of the day
    ("12:59:00", "13:00:00", None, False),
    ("10:00:00", "10:05:30", None, False),                      # exactly 330 s
    ("10:00:00", "10:05:31", None, True)])
def test_late(bar, pass_at, prev, late):
    assert UR.is_late(at(bar), at(pass_at), prev and at(prev)) is late


def test_a_gap_in_the_runs_makes_late_rows_without_a_qqq_line():
    w = World()
    w.run(at("09:32:35"), {"AAA": build(raw_day(HELD), now="09:32:35")})
    w.qqq = 0
    w.run(at("11:02:00"), {"AAA": bars()})
    docs = [d for d in w.events().values() if d["kind"] == "ema9"]
    assert docs and all(d["late"] is True for d in docs) and w.qqq == 0
    assert {d["context"]["qqq"]["why"] for d in docs} == {UR.QQQ_LATE}


def test_yesterdays_status_is_no_previous_pass_and_its_last_reads_go():
    w = World()
    w.run(at("15:56:08", PREV), {}, session=date(2026, 12, 29))
    w.c.docs["status"]["last_read"] = {"OLD": "15:56"}
    out = w.run(at("09:35:35"), {"AAA": build(raw_day(HELD), now="09:35:35")})
    assert out["last_read"] == {"AAA": "09:35"}
    assert w.events()[f"UR:{D}|AAA|ema9|breach"]["late"] is False


def test_last_read_is_carried_within_the_session():
    w = World()
    w.run(at("09:41:08"), {"AAA": bars(), "BBB": bars()})
    out = w.run(at("09:46:08"), {"AAA": bars()})
    assert out["last_read"] == {"AAA": "09:46", "BBB": "09:41"} and out["cohorts"]["luk_pass"]["names_read"] == ["AAA"]


# ── the daily reads' clock ─────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now,day", [("16:01:00", D), ("13:06:00", "2026-12-24")])
def test_the_daily_reads_are_asked_as_of_the_open(now, day):
    seen = []

    def reads(symbols, now=None):
        seen.append(now)
        return {}
    World(golden=["EEE"]).run(at(now, day), {}, session=date.fromisoformat(day), reads_fn=reads)
    prev = "2026-12-23" if day == "2026-12-24" else PREV
    assert seen == [at("09:30", day), at("09:30", prev)]
    assert ER.expected_session(seen[0]).isoformat() == prev, "the read is of the session before, never of today"


def test_130_names_are_3_reads():
    w = World()
    names = [f"N{i}" for i in range(130)]
    f = bars()
    w.run(at("09:41:08"), {n: f for n in names}, fcts={})
    assert w.chunks == [60, 60, 10] and len(w.split_asked) == 1


def test_negative_a_failing_daily_read_is_unknown_not_a_crash():
    w = World(golden=["EEE"])

    def boom(*a, **k):
        raise RuntimeError("x")
    out = w.run(at("09:41:08"), {"AAA": bars()}, reads_fn=boom)
    assert out["state"] == "ok" and "ema_reads" in out["read_errors"] and ids(w, "pdl") and not ids(w, "ema9")
    assert out["cohorts"]["luk_pass"]["kinds"]["ema9"]["unavailable"] == {"ema_unknown": 1}
    assert out["cohorts"]["golden_cross"]["daily_unavailable"] == {"ema_unknown": 1}


# ── splits ─────────────────────────────────────────────────────────────────────────────────────────────────────
SPLIT = [{"execution_date": D, "split_from": 1, "split_to": 10}]


def test_a_split_today_makes_the_carried_levels_unavailable():
    w = World()
    w.splits = {"AAA": SPLIT}
    out = w.run(at("09:41:08"), {"AAA": bars()})
    assert not ids(w, "ema9") and not ids(w, "pdl") and ids(w, "orl")
    assert out["cohorts"]["luk_pass"]["kinds"]["pdl"]["unavailable"] == {"split_today": 1}


@pytest.mark.parametrize("day", [PREV, "2026-12-31"])
def test_negative_a_split_of_another_day_changes_nothing(day):
    w = World()
    w.splits = {"AAA": [{**SPLIT[0], "execution_date": day}]}
    assert w.run(at("09:41:08"), {"AAA": bars()})["split_names"] == [] and ids(w, "ema9")


def test_a_split_known_only_later_ends_the_stored_chain():
    from chart_maps.luk import undercut_view as UV
    w = World()
    day = raw_day(HELD)
    w.splits = RuntimeError("no list")
    out = w.run(at("09:33:35"), {"AAA": build(day, now="09:33:35")})
    assert out["split_checked"] is False and ids(w, "ema9") == [f"{D}|AAA|ema9|breach"]
    first = copy.deepcopy(w.events())
    assert all(d["split_checked"] is False for d in first.values())
    w.splits = {"AAA": SPLIT}
    out = w.run(at("09:38:35"), {"AAA": build(day, now="09:38:35")})
    assert ids(w, "ema9") == [f"{D}|AAA|ema9|breach"] and out["split_names"] == ["AAA"], "09:35 closed back over: not recorded"
    assert f"{D}|AAA|orl|reclaim_1m" in ids(w, "orl"), "today's own bars are on today's scale"
    w.splits = RuntimeError("gone again")
    out = w.run(at("09:43:35"), {"AAA": bars()})
    assert ids(w, "ema9") == [f"{D}|AAA|ema9|breach"] and out["split_names"] == ["AAA"], "once known, known all session"
    assert all(w.events()[k] == d for k, d in first.items()), "stored rows are never changed"
    row = next(r for g in UV.build(kind="ema9", coll=w.c, now=at("09:44"))["main"]["groups"] for r in g["rows"])
    assert row["inval_text"] == "price scale changed: not continued"


def test_negative_an_unreadable_split_list_alone_blocks_nothing():
    w = World()
    w.splits = RuntimeError("no list")
    w.run(at("09:33:35"), {"AAA": build(raw_day(HELD), now="09:33:35")})
    w.run(at("09:41:08"), {"AAA": bars()})
    assert len(ids(w, "ema9")) == 3 and w.status["split_names"] == []


class SplitColl:
    def __init__(self, docs):
        self.docs, self.finds = docs, []

    def find(self, query, proj):
        self.finds.append((query, proj))
        return [d for d in self.docs if d["_id"] in query["_id"]["$in"]]


SPLIT_DOCS = [{"_id": "AAA", "splits": {"status": "ok", "rows": SPLIT + ["not a row"]}}, {"_id": "BBB", "splits": {"rows": []}},
              {"_id": "CCC", "splits": None}, {"_id": "DDD"}, {"_id": "EEE", "splits": {"status": "failed", "rows": None}},
              {"_id": "ZZZ", "splits": {"rows": SPLIT}}]


def test_the_stored_split_read_answers_as_the_short_term_builds_reader(monkeypatch):
    """Same collection, same query, same rows; the live module itself may not import that package."""
    mine, theirs, asked = SplitColl(SPLIT_DOCS), SplitColl(SPLIT_DOCS), []
    monkeypatch.setattr(GS, "_coll", lambda name: (asked.append(name), mine)[1])
    names = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", " aaa ", "", None]
    got = UR.stored_splits(names)
    assert got == STB.load_splits(names, db={STB.SPLITS_COLL: theirs}) == {"AAA": SPLIT}
    assert asked == [STB.SPLITS_COLL] and mine.finds == theirs.finds and len(mine.finds) == 1
    assert UR._splits_today(names, D, None) == ({"AAA"}, True)
    assert UR._splits_today(["BBB", "FFF"], D, None) == (set(), True)


def test_negative_a_split_store_that_cannot_be_read_is_not_checked_never_no_split(monkeypatch):
    class Down:
        def find(self, *a, **k):
            raise OSError("down")
    for c in (None, Down()):
        monkeypatch.setattr(GS, "_coll", lambda name, c=c: c)
        assert UR._splits_today(["AAA"], D, None) == (set(), False)
    assert UR.stored_splits([]) == {}, "nothing asked: the store is not reached"


def test_a_known_split_survives_a_failed_run(monkeypatch):
    w = World()
    w.splits = {"AAA": SPLIT}
    w.run(at("09:41:08"), {"AAA": bars()})
    with monkeypatch.context() as m:
        m.setattr(UR, "_read", never)
        assert w.run(at("09:46:08"), {"AAA": bars()})["state"] == "error"
    assert w.status["split_names"] == ["AAA"] and w.status["last_read"] == {"AAA": "09:41"}


# ── context ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_context_is_read_only_for_names_with_something_new():
    w = World()
    quiet = bars([101] * 11, lows={"09:31": 100.5})
    w.run(at("09:35:08"), {"QUIET": quiet})
    assert (w.qqq, w.sect, w.events()) == (0, [], {})
    w.run(at("09:41:08"), {"QUIET": quiet, "AAA": bars()})
    assert w.sect == [["AAA"]] and w.qqq == 1


def test_negative_failing_context_never_costs_an_event():
    def boom(*a, **k):
        raise RuntimeError("x")
    w = World()
    out = w.run(at("09:41:08"), {"AAA": bars()}, qqq_fn=boom, sectors_fn=boom)
    doc = w.events()[f"UR:{D}|AAA|ema9|confirm_5m"]
    assert doc["context"]["sector"] == {"name": None, "industry": None, "heat": None}
    assert (doc["context"]["qqq"]["state"], doc["context"]["qqq"]["why"]) == ("unavailable", "RuntimeError")
    assert out["state"] == "ok" and out["read_errors"] == ["sectors", "qqq"]


def answer(m5=None, *, day=D, status=200):
    m5 = m5 if m5 is not None else {"ok": True, "reason": None, "closes": [512.0, 512.4], "vwap": 511.9,
                                    "bar_ms": int(at("10:05").timestamp() * 1000)}
    return SimpleNamespace(status_code=status, json=lambda: {"session": {"date": day}, "rows": {"QQQ": {"m5": m5}}})


def test_qqq_asks_our_own_api_once_with_the_timeout(monkeypatch):
    seen = []

    def get(url, **kw):
        seen.append((url, kw["timeout"]))
        return answer()
    monkeypatch.setenv("INTERNAL_API_BASE", "http://inside:1")
    assert UR.qqq_read(D, get=get) == {"state": "ok", "bar_t": "10:05", "close": 512.4, "vwap": 511.9, "side": "above",
                                       "why": None}
    assert seen == [("http://inside:1/market/index-intraday", LC.LUK_UNDERCUT_QQQ_TIMEOUT_SEC)]


@pytest.mark.parametrize("close,side", [(511.9, "at"), (511.904, "at"), (511.8, "below")])
def test_qqq_sides_compare_cents(close, side):
    m5 = {"ok": True, "closes": [close], "vwap": 511.9, "bar_ms": int(at("10:05").timestamp() * 1000)}
    assert UR.qqq_read(D, get=lambda *a, **k: answer(m5))["side"] == side


@pytest.mark.parametrize("reply,why", [
    (answer(status=500), "HTTP 500"), (answer(day=PREV), "another session"),
    (answer({"ok": False, "reason": "the first 5-minute bar is not complete yet"}), "the first 5-minute bar is not complete yet"),
    (answer({"ok": True, "closes": [], "vwap": 1.0, "bar_ms": 1}), "no close or no VWAP in it"),
    (answer({"ok": True, "closes": [1.0], "vwap": None, "bar_ms": 1}), "no close or no VWAP in it"),
    (TimeoutError("slow"), "TimeoutError")])
def test_negative_qqq_unavailable_with_its_reason(reply, why):
    def get(*a, **k):
        if isinstance(reply, Exception):
            raise reply
        return reply
    got = UR.qqq_read(D, get=get)
    assert (got["state"], got["why"], got["side"]) == ("unavailable", why, None)


def test_sectors_read_the_cache_and_the_saved_heat():
    rotation = {"as_of": PREV, "industries": [{"group": g, "rel_5d": v, "n": 9} for g, v in
                                              (("Semiconductors", -6.25), ("Banks", 1.0), ("Oil", 4.0), ("Steel", 5.0))]}
    comp = {"AAA": {"sector": "Technology", "industry": "Semiconductors"}, "BBB": {"sector": "Technology"}}
    got = UR.sectors(["AAA", "BBB", "CCC"], companies_fn=lambda s: comp, rotation_fn=lambda: rotation)
    assert got["AAA"] == {"name": "Technology", "industry": "Semiconductors",
                          "heat": {"tone": "cold", "grain": "industry", "group": "Semiconductors", "rel_pct": -6.25,
                                   "window": "5d", "as_of": PREV}}
    assert got["BBB"] == {"name": "Technology", "industry": None, "heat": None}
    assert got["CCC"] == {"name": None, "industry": None, "heat": None}

    def boom(*a):
        raise RuntimeError("x")
    assert UR.sectors(["AAA"], companies_fn=boom, rotation_fn=boom) == {"AAA": {"name": None, "industry": None, "heat": None}}


# ── what nobody built, and faults ──────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", FIVE_LIMITS)
def test_negative_a_limit_that_is_set_records_nothing_and_is_named(monkeypatch, name):
    assert UR.unbuilt() == []
    monkeypatch.setattr(LC, name, 1)
    w = World(golden=["EEE"])
    out = w.run(at("09:41:08"), {"AAA": bars()})
    assert out["state"] == "error" and out["error"] == f"{name} is set, but no such rule is built"
    assert w.events() == {} and w.built == 0 and w.status["error"] == out["error"] and UR.unbuilt() == [name]


def test_negative_an_unknown_cohort_is_an_error(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_COHORTS", ("luk_pass", "typo"))
    w = World()
    out = w.run(at("09:41:08"), {"AAA": bars()})
    assert (out["state"], out["error"]) == ("error", "unknown cohort: 'typo'") and w.events() == {}


def test_negative_one_broken_name_does_not_stop_the_others():
    class Broken:
        @property
        def by(self):
            raise RuntimeError("x")
    w = World()
    out = w.run(at("09:41:08"), {"BAD": Broken(), "AAA": bars()})
    assert "read:BAD" in out["read_errors"] and out["cohorts"]["luk_pass"]["names_read"] == ["AAA"]
    assert out["cohorts"]["luk_pass"]["n"] == 2 and "BAD" not in out["last_read"] and ids(w, "ema9")


# ── the hook in run_pass ───────────────────────────────────────────────────────────────────────────────────────
def hook_world(monkeypatch, *, on: bool, coll=None):
    """One full run_pass over the faked steps of test_luk_run, with real frames. -> (out, colls, spies, order, under)."""
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", on)
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "shadow")
    order: list = []
    latest = BA.latest_closed_t
    spies = TR.fake_steps(monkeypatch, read=TR._aplus("09:40"))
    monkeypatch.setattr(BA, "latest_closed_t", latest)
    inner = BA.frames_for

    def frames_for(names, session, now, **kw):
        inner(names, session, now, **kw)                        # the fake's own load_day calls and stats
        order.append("frames")
        return {s: build(raw_day(HELD, day=TR.DAY), day=TR.DAY, now="09:41:07") for s in names}
    monkeypatch.setattr(BA, "frames_for", frames_for)
    under = coll if coll is not None else FakeColl()
    touched: list = []
    monkeypatch.setattr(GS, "_coll", lambda name: (touched.append(name), under if name == US.COLL else None)[1])
    monkeypatch.setattr(ER, "reads_for", lambda symbols, now=None: {"reads": {
        s: {"daily": ema_read(100.0, as_of="2026-11-02" if now.astimezone(ET).day == 3 else "2026-10-30")} for s in symbols}})
    monkeypatch.setattr(UR, "stored_splits", lambda names: {})
    monkeypatch.setattr(UR, "qqq_read", lambda iso: dict(QQQ))
    monkeypatch.setattr(UR, "sectors", lambda symbols: {})

    def golden(session):
        order.append("golden")
        return {"_id": f"members|golden_cross|{session.isoformat()}", "rec": "members", "date": session.isoformat(),
                "stale_n": 0, "built_at": datetime.now(UTC), "members": [{"symbol": "AAA"}, {"symbol": "ZZZ"}]}
    monkeypatch.setattr(UC, "golden_members", golden)
    colls = TR.mk_colls()
    colls["short_reads"], colls["short_alerts"] = FakeColl(), FakeColl()
    st, _ = TR.mk_store(colls)
    for name in ("record_pass", "release_lease"):
        real = getattr(st, name)
        monkeypatch.setattr(st, name, lambda *a, _r=real, _n=name, **k: (order.append(_n), _r(*a, **k))[1])
    return SimpleNamespace(st=st, colls=colls, spies=spies, order=order, under=under, touched=touched)


CLOCK = 100.0


def go(w, **kw):
    deps = kw.pop("deps", None) or TR.fake_deps()
    deps.clock = lambda: CLOCK                                  # a fixed clock: the two runs' wall times are equal
    return LR.run_pass(TR.at("09:41", 7), store=w.st, deps=deps, **kw)


def _plain(x):
    """Without the two real-clock / random values a claim carries."""
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items() if k not in ("claimed_at", "token")}
    return [_plain(v) for v in x] if isinstance(x, list) else x


def docs_of(w) -> dict:
    return {n: _plain(c.docs) for n, c in w.colls.items()}


def test_switch_off_the_pass_never_reaches_the_step_or_its_collection(monkeypatch):
    w = hook_world(monkeypatch, on=False)
    monkeypatch.setattr(LR, "_undercut_step", never)
    monkeypatch.setattr(GCT, "build", never)
    monkeypatch.setattr(UR, "after_pass", never)
    out = go(w)
    assert out["status"] == "ok" and out["errors"] == []
    assert US.COLL not in w.touched and w.under.docs == {} and w.under.writes == 0 and "golden" not in w.order


def test_switch_on_is_the_very_same_pass(monkeypatch):
    with monkeypatch.context() as m:
        off = hook_world(m, on=False)
        out_off = go(off)
    on = hook_world(monkeypatch, on=True)
    out_on = go(on)
    assert out_on == out_off and docs_of(on) == docs_of(off)
    assert out_on["calls"] == out_off["calls"] and on.spies["frames_for"] == off.spies["frames_for"]
    assert out_on["alerts"]["shadow"] == 2, "not vacuous: the pass did record its A+"
    ev = {k: d for k, d in on.under.docs.items() if d["rec"] == "event"}
    assert ev and {d["symbol"] for d in ev.values()} == {"AAA", "BBB"} and on.under.docs["status"]["state"] == "ok"
    assert ev[f"UR:{TR.DAY}|AAA|ema9|breach"]["cohorts"] == ["luk_pass", "golden_cross"]


def test_the_step_runs_after_the_pass_is_recorded_and_the_lease_is_free(monkeypatch):
    w = hook_world(monkeypatch, on=True)
    go(w)
    assert w.order == ["frames", "record_pass", "release_lease", "golden"]


@pytest.mark.parametrize("where", ["after_pass", "store", "symbol", "golden"])
def test_negative_a_fault_in_the_step_never_reaches_the_pass(monkeypatch, where):
    with monkeypatch.context() as m:
        off = hook_world(m, on=False)
        out_off = go(off)
    w = hook_world(monkeypatch, on=True, coll=FakeColl(fail=where == "store"))

    def boom(*a, **k):
        raise RuntimeError("x")
    if where == "after_pass":
        monkeypatch.setattr(UR, "after_pass", boom)
    if where == "golden":
        monkeypatch.setattr(UC, "golden_members", boom)
    if where == "symbol":
        real = U.read_symbol
        first = []

        def one_bad(F, *a, **k):
            if not first:
                first.append(1)
                raise RuntimeError("x")
            return real(F, *a, **k)
        monkeypatch.setattr(U, "read_symbol", one_bad)
    assert go(w) == out_off and docs_of(w) == docs_of(off)
    if where == "golden":
        assert w.under.docs["status"]["cohorts"]["golden_cross"]["state"] == "error"
        assert w.under.docs["status"]["cohorts"]["luk_pass"]["names_read"] == ["AAA", "BBB"]
    if where == "symbol":
        assert len(w.under.docs["status"]["cohorts"]["luk_pass"]["names_read"]) == 1
        assert w.under.docs["status"]["read_errors"] == ["read:AAA"]


def _bad_snapshot():
    return dict(TR.ROWS), {"http": 500, "wall_s": 0.1}


def _raising():
    raise RuntimeError("no snapshot")


@pytest.mark.parametrize("case", ["on_demand", "symbols", "failed", "raised"])
def test_negative_the_step_does_not_run(monkeypatch, case):
    w = hook_world(monkeypatch, on=True)
    monkeypatch.setattr(LR, "_undercut_step", never)
    if case == "on_demand":
        out = go(w, on_demand=True)
    elif case == "symbols":
        out = go(w, symbols=["AAA"])
    else:
        out = go(w, deps=TR.fake_deps(snapshot=_bad_snapshot if case == "failed" else _raising))
    assert out["status"] == {"failed": "failed", "raised": "error"}.get(case, "ok")
    assert ("frames" in w.order) is (case != "raised"), "a failed pass had its frames loaded and still does not count"
    assert w.under.docs == {}


def test_a_dry_pass_writes_nothing(monkeypatch):
    seen = []
    real = UR.after_pass
    monkeypatch.setattr(UR, "after_pass", lambda *a, **k: seen.append(real(*a, **k)))
    for dry in (True, False):                                   # a dry store alone is enough
        w = hook_world(monkeypatch, on=True)
        w.st.dry = not dry
        go(w, dry=dry)
        assert seen[-1]["would_write"] and w.under.docs == {} and w.under.writes == 0
    assert len(seen) == 2
