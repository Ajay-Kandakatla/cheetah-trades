"""🔔 The setup watch — store / run and the hook in the Luk pass (spec W3, 2026-12-30).

THE ENGINE PIN runs the REAL Luk pass (real steps, real detectors, real gate) three times over new in-memory stores: off,
shadow, notify. It asserts that shadow recorded the engine's A+ and that notify sent exactly one message, and only then
that the summary, the pass doc and every `luk_*` doc are byte-identical across the three. NEGATIVES throughout."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import store as GS
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LG
from chart_maps.luk import run as LR
from chart_maps.luk import store as ST
from chart_maps.luk.variant import LUK
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import constants as WC
from chart_maps.setup_watch import run as SWR
from chart_maps.setup_watch import sources as SRC
from chart_maps.setup_watch import store as SWS
from supply_demand import demand_alerts as DMA
from tests import test_luk_run as TR_
from tests.setup_watch_replay import OWNER, World, mk_luk, replay
from tests.test_gajjala_store import FakeColl, fake_store
from tests.test_luk_detectors import ORH_32

PASS = TR_.at("09:36", 7)
DAY = TR_.DAY
ORH_ID = f"ORH:{DAY}|AAA|opening_range_high|confirmed_aplus"


# ── the engine pin ───────────────────────────────────────────────────────────────────────────────────────────────
def _minutes(sym):
    """09:31 candle: high 104.00, low 103.00. AAA's 09:35 candle is the first over it; BBB never is."""
    import pandas as pd
    idx = pd.date_range(f"{DAY} 09:30", f"{DAY} 09:45", freq="1min", tz=TR_.ET)
    rows = [(103.5, 104.0, 103.0, 103.6, 10_000.0, "rth")] + [(103.6, 103.7, 103.5, 103.6, 10_000.0, "rth")] * (len(idx) - 1)
    if sym == "AAA":
        rows[4] = (103.6, 104.2, 103.6, 104.1, 20_000.0, "rth")
        rows[5:] = [(104.1, 104.2, 104.0, 104.1, 10_000.0, "rth")] * (len(idx) - 5)
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume", "session"],
                        index=idx.tz_convert("UTC").tz_localize(None))


def _engine_deps():
    deps = TR_._e2e(PASS, [])
    rows = {"AAA": TR_._snap_row(104.1, PASS), "BBB": TR_._snap_row(103.6, PASS), "ETF1": TR_._snap_row(50.0, PASS)}
    deps.snapshot = lambda: (dict(rows), {"http": 200, "wall_s": 0.5})
    deps.load_day = lambda sym, day, **_k: _minutes(sym) if str(day) == DAY else TR_._minutes(str(day), base=100.0)
    deps.clock = lambda: 0.0
    return deps


def _seed_run() -> dict:
    at = CL.utc(TR_.at("09:31", 7))
    feed = {"last_at": at, "baseline_at": at, "baseline_why": "first_run", "seen": []}
    return {"_id": f"run|{DAY}", "rec": "run", "schema": 1, "date": DAY, "at": at, "mode": "shadow", "boot": "box:1",
            "feeds": {f: dict(feed) for fs in WC.FEEDS.values() for f in fs}, "counts": {}}


class Pin:
    """One real pass with the watch in `mode`, everything outside in memory."""

    def __init__(self, mp, mode, *, after=None):
        self.sends, self.handles, self.asked = [], 0, []
        self.watch = FakeColl([_seed_run()])
        colls = {n: FakeColl() for n in ST.LOGICAL}
        colls.update({ST.SCREENS_KEY: FakeColl(), ST.SHORT_READS_KEY: FakeColl(), ST.SHORT_ALERTS_KEY: FakeColl()})
        self.colls = colls
        gg = fake_store()
        gg.record_pass(PASS.date(), PASS - timedelta(seconds=5), {"status": "ok"})
        gg.upsert_read(PASS.date(), "GGA", {"listed": {"since": "2026-11-02"}, "setups": {}}, now=PASS - timedelta(seconds=5))

        def handle():
            self.handles += 1
            return self.watch
        mp.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
        mp.setattr(LC, "LUK_PUSH_MODE", "shadow")
        mp.setattr(LG, "grade_step", lambda *a, **k: {"rows": 0})
        mp.setattr(DMA, "write_clock", lambda: PASS)
        mp.setattr(ST.GS.uuid, "uuid4", lambda: type("U", (), {"hex": "lease", "__str__": lambda s: "lease"})())
        mp.setattr(SWS, "handle", handle)
        mp.setattr(GS, "default", lambda: gg)
        mp.setattr(GS, "_coll", lambda name: self.asked.append(name))
        mp.setattr(SRC, "boot_token", lambda: "box:1")
        mp.setattr(SWR, "_wall", lambda: PASS)
        mp.setattr(GA, "_owner", lambda: OWNER)
        mp.setattr(GA, "_default_send", self._send)
        mp.setattr(WC, "LUK_ORH_NOTIFY_MODE", mode)
        mp.setattr(WC, "FRESH_LIMIT_SEC", 120 if mode == "notify" else None)
        if after is not None:
            mp.setattr(SWR, "after_pass", after)
        self.summary = LR.run_pass(PASS, store=ST.LukStore(colls=colls), deps=_engine_deps())

    def _send(self, owner, payload, variant=None):
        self.sends.append((owner, copy.deepcopy(payload), variant))
        return {"sent": 1, "failed": 0, "total_targets": 1}

    def bytes_(self) -> str:
        return json.dumps({"summary": self.summary, "docs": {n: c.docs for n, c in self.colls.items()}}, default=str,
                          sort_keys=True)

    def events(self):
        return {k: d for k, d in self.watch.docs.items() if d["rec"] == "event"}


def _pin(mode, **kw) -> Pin:
    with pytest.MonkeyPatch.context() as mp:
        return Pin(mp, mode, **kw)


def test_the_pass_output_is_byte_identical_with_the_watch_off_shadow_and_notify():
    off, shadow, notify = _pin("off"), _pin("shadow"), _pin("notify")
    assert shadow.summary["status"] == "ok" and shadow.summary["errors"] == [] and shadow.summary["dry"] is False
    assert {"symbol": "AAA", "setup": WC.ORH_SETUP, "entry_bar_t": f"{DAY} 09:35"} in shadow.summary["aplus"]
    # the watch really ran
    assert ORH_ID in shadow.events() and shadow.events()[ORH_ID]["engine_state"] == "aplus" and shadow.sends == []
    assert shadow.events()[ORH_ID]["why_not"] == ["mode_shadow", "limit_not_chosen"]
    assert f"ORH:{DAY}|BBB|opening_range_high|forming" in shadow.events()
    assert len(notify.sends) == 1 and notify.events()[ORH_ID]["push"]["state"] == "pushed"
    owner, payload, variant = notify.sends[0]
    assert owner == OWNER and variant is LUK and payload == notify.events()[ORH_ID]["draft"]
    assert payload["kind"] == "luk_setup" and "last trade 104.10 at 09:36:07" in payload["body"]
    assert off.handles == 0 and off.events() == {} and off.sends == [] and WC.COLL not in off.asked
    # and the engine never noticed
    assert off.bytes_() == shadow.bytes_() == notify.bytes_()
    assert off.summary["calls"] == shadow.summary["calls"] == notify.summary["calls"]
    assert len(off.colls[GS.READS].docs) == 2 and off.colls[GS.PASSES].docs and off.colls[GS.ALERTS].docs


def test_a_raising_watch_never_touches_the_pass():
    def boom(*_a, **_k):
        raise RuntimeError("x")
    assert _pin("shadow", after=boom).bytes_() == _pin("off").bytes_()


def test_off_never_reaches_the_runner():
    def boom(*_a, **_k):
        raise AssertionError("after_pass was called")
    p = _pin("off", after=boom)
    assert p.summary["status"] == "ok" and p.handles == 0


# ── when the hook runs ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def hooked(monkeypatch):
    from chart_maps.luk import detectors as DT
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "shadow")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    TR_.fake_steps(monkeypatch, t1=TR_.at("09:35"), t5=TR_.at("09:35"))
    calls = []
    monkeypatch.setattr(SWR, "after_pass", lambda st, now, session, **k: calls.append((now, session, k)))
    assert DT.read_all is not None
    return calls


def test_the_hook_runs_once_on_a_cron_pass_with_the_pass_snapshot(hooked):
    st, _ = TR_.mk_store()
    out = LR.run_pass(PASS, store=st, deps=TR_.fake_deps())
    assert out["status"] == "ok" and len(hooked) == 1
    now, session, kw = hooked[0]
    assert now == PASS and session == PASS.date() and set(kw) == {"rows", "elapsed"}
    assert kw["rows"] == TR_.ROWS and kw["elapsed"]() >= 0
    assert set(out) <= TR_.SUMMARY_KEYS | {"reason"}                  # no new summary key


def test_NEGATIVE_not_on_demand_not_for_symbols_not_dry_not_on_a_failed_pass(hooked):
    st, _ = TR_.mk_store()
    assert LR.run_on_demand(PASS, store=st, deps=TR_.fake_deps())["ran"]
    st, _ = TR_.mk_store()
    assert LR.run_pass(PASS, store=st, deps=TR_.fake_deps(), symbols=["AAA"])["status"] == "ok"
    st, _ = TR_.mk_store()
    assert LR.run_pass(PASS, store=st, deps=TR_.fake_deps(), dry=True)["ran"]
    st, _ = TR_.mk_store()
    failed = TR_.fake_deps(snapshot=lambda: ({}, {"http": 500}))
    assert LR.run_pass(PASS, store=st, deps=failed)["status"] == "failed"
    assert hooked == []


# ── notify: what is sent, what never is ──────────────────────────────────────────────────────────────────────────
PX = {"AAA": (100.3, "09:36:05")}


def notify(**settings) -> World:
    """A World in notify with a 120 s limit whose first pass (09:31) was its baseline."""
    w = World(mode="notify", limit=120, settings=settings)
    replay(w, "09:31:07", {"AAA": BREAK_35}, gg_since={"GGA": "2026-11-02"})
    assert w.events() == {} and w.sends == []
    return w


BREAK_35 = {"09:31": (100.0, 100.0, 99.0, 99.5), "09:35": (99.5, 100.4, 99.4, 100.3)}
CONF = "ORH:2026-11-03|AAA|opening_range_high|confirmed_aplus"
GG = {"GGA": "2026-11-02"}


def test_one_on_time_ring_read_is_one_send_with_the_frozen_payload_settled():
    w = notify()
    replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG)
    assert len(w.sends) == 1
    owner, payload, run_at_send = w.sends[0]
    ev = w.events()[CONF]
    assert owner == OWNER and payload == ev["draft"] and ev["why_not"] == [] and ev["timing"] == "within_limit"
    assert ev["push"] == {"state": "pushed", "at": "2026-11-03T09:36:07-05:00",
                          "result": {"sent": 1, "failed": 0, "total_targets": 1, "skipped": None}}
    assert run_at_send["at"] == CL.utc(w.at("09:36:07"))              # the run doc was written before the send
    assert w.run_doc()["counts"]["sent"] == 1
    replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, write=False)
    replay(w, "09:41:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG)
    assert len(w.sends) == 1                                          # NEGATIVE: once


NEVER = {
    "reread": ({"reread": ("AAA",)}, {}, ["reread_only"]),
    "no_daily_bars": ({"facts": {}}, {}, ["daily_not_judged"]),
    "both_boards": ({"gg_since": {"AAA": "2026-11-02"}}, {}, ["gajjala_first_15"]),
    "gajjala_unread": ({"faults": ("gg_list",)}, {}, ["gajjala_first_15"]),
    "replayed_clock": ({"wall": datetime(2026, 11, 10, 14, 36, tzinfo=timezone.utc)}, {}, ["replayed_clock"]),
    "over_budget": ({"elapsed": 120.0}, {"FRESH_LIMIT_SEC": 300}, ["pass_over_budget"]),
    "late": ({"elapsed": 60.0}, {}, ["late"]),
    "no_price": ({"quotes": {}}, {}, ["unverified"]),
    "old_price": ({"quotes": {"AAA": (100.3, "09:34:59")}}, {}, ["unverified"]),
    "fell_back": ({"quotes": {"AAA": (99.9, "09:36:05")}}, {}, ["unverified"]),
    "chased": ({"quotes": {"AAA": (102.4, "09:36:05")}}, {}, ["unverified"]),
    "no_limit": ({}, {"FRESH_LIMIT_SEC": None}, ["limit_not_chosen"]),
    "shadow": ({}, {"LUK_ORH_NOTIFY_MODE": "shadow"}, ["mode_shadow"]),
    "bad_setting": ({}, {"COOLDOWN_SEC": 0}, ["config"]),
}


@pytest.mark.parametrize("case", list(NEVER))
def test_NEGATIVE_never_sent(case):
    over, settings, why = NEVER[case]
    w = notify(**settings)
    replay(w, "09:36:07", {"AAA": BREAK_35}, **dict({"quotes": PX, "gg_since": GG}, **over))
    assert w.sends == [] and w.events()[CONF]["why_not"] == why and w.events()[CONF]["push"] is None


def test_NEGATIVE_the_older_route_live_blocks(monkeypatch):
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "live")
    w = notify()
    replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG)
    assert w.sends == [] and w.events()[CONF]["why_not"] == ["older_route_live"]


def test_NEGATIVE_gajjala_potentials_forming_and_new_names_never_send():
    w = notify()
    w.tick("10:01:07", luk_reads={"AAA": w.waiting("AAA")}, leader=["AAA"], gg_since=GG, pots=[("GGA", "kiss_fly", "building")])
    w.tick("10:06:07", luk_reads={"AAA": w.waiting("AAA"), "NEW": w.waiting("NEW")}, leader=["AAA", "NEW"],
           gg_since=dict(GG, NEW=w.day), pots=[("GGA", "kiss_fly", "armed")],
           quotes={"NEW": (9.9, "10:06:05"), "GGA": (3.3, "10:06:05")})
    fams = {(e["family"], e["state"]) for e in w.events().values()}
    assert {("ORH", "forming"), ("POT", "armed"), ("MEM", "new")} <= fams and w.sends == []
    assert all("no_channel" in e["why_not"] for e in w.events().values() if e["state"] != "confirmed_aplus")


def test_a_failed_send_is_settled_failed_and_no_device_is_no_target():
    w = notify()
    w.answer = RuntimeError("down")
    replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG)
    assert w.events()[CONF]["push"]["state"] == "failed" and w.events()[CONF]["push"]["result"] == {"error": "RuntimeError"}
    w = notify()
    w.answer = {"sent": 0, "failed": 0, "total_targets": 0}
    replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG)
    assert w.events()[CONF]["push"]["state"] == "no_target" and w.run_doc()["counts"]["sent"] == 0


# ── the age is read again right before each send ─────────────────────────────────────────────────────────────────
class Clock:
    """A wall clock the slow parts push forward."""

    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


def _two(w, clock, *, slow_send=0.0):
    real = w._send

    def send(owner, payload):
        clock.at += timedelta(seconds=slow_send)
        return real(owner, payload)
    w.sender = send
    replay(w, "09:36:07", {"AAA": BREAK_35, "BBB": BREAK_35}, quotes=dict(PX, BBB=(100.3, "09:36:05")), gg_since=GG, wall=clock)


BBB_CONF = CONF.replace("|AAA|", "|BBB|")


def test_the_second_send_of_a_pass_is_held_when_the_first_one_took_it_past_the_limit():
    w = notify()
    clock = Clock(w.at("09:36:19"))                                   # 79 s after the candle, inside the 120 s limit
    _two(w, clock, slow_send=60.0)
    a, b = w.events()[CONF], w.events()[BBB_CONF]
    assert a["why_not"] == b["why_not"] == []                         # both were in time when they were claimed
    assert [p["ticker"] for _o, p, _r in w.sends] == ["AAA"] and a["push"]["state"] == "pushed"
    assert b["push"]["state"] == "held" and b["push"]["reason"] == "held: too old at send (139 s)"
    assert w.run_doc()["counts"]["sent"] == 1
    for hms in ("09:36:07", "09:41:07", "09:46:07"):                  # NEGATIVE: never retried
        replay(w, hms, {"AAA": BREAK_35, "BBB": BREAK_35}, quotes={"BBB": (100.3, "09:41:05")}, gg_since=GG)
    assert len(w.sends) == 1 and w.events()[BBB_CONF] == b


def test_two_quick_sends_in_one_pass_both_go_out():
    w = notify()
    _two(w, Clock(w.at("09:36:19")), slow_send=1.0)
    assert [p["ticker"] for _o, p, _r in w.sends] == ["AAA", "BBB"]


@pytest.mark.parametrize("sec,held", [("09:37:00", None), ("09:37:01", "held: too old at send (121 s)")])
def test_the_limit_itself_is_allowed_at_send_and_one_second_more_is_not(sec, held):
    w = notify()
    clock = Clock(w.at(sec))
    _two(w, clock)
    assert len(w.sends) == (0 if held else 2)
    assert w.events()[CONF]["push"].get("reason") == held


def test_a_slow_owner_lookup_counts_as_age(monkeypatch):
    clock = Clock(TR_.at("09:36", 19))
    ev = {"_id": "x", "state": "confirmed_aplus", "bar_t": f"{DAY} 09:35", "draft": {}, "push": {"state": "claimed", "at": "t"}}
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", 120)

    def owner():
        clock.at += timedelta(seconds=90)
        return OWNER
    monkeypatch.setattr(GA, "_owner", owner)
    c, sends = FakeColl([dict(ev)]), []
    assert SWR._send_one(c, ev, lambda o, p: sends.append(p), None, clock) == 0
    assert sends == [] and c.docs["x"]["push"] == {"state": "held", "at": "t", "reason": "held: too old at send (169 s)"}


@pytest.mark.parametrize("limit", [None, 0, "120"])
def test_NEGATIVE_no_usable_limit_or_an_unreadable_age_is_held_at_send_too(monkeypatch, limit):
    ev = {"state": "confirmed_aplus", "bar_t": f"{DAY} 09:35"}
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", limit)
    assert SWR._too_old(ev, PASS) is not None
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", 120)
    assert SWR._too_old(ev, PASS) is None and SWR._too_old(dict(ev, bar_t=None), PASS) == "held: too old at send (age unknown)"
    monkeypatch.setattr(WC, "FRESH_LIMIT_SEC", 900)                   # never looser than the engine's own 330 s
    assert SWR._too_old(ev, PASS + timedelta(seconds=300)) == "held: too old at send (367 s)"


def test_a_held_send_is_not_a_ring_for_the_cooldown():
    assert SWR._sends_on_file({"a": {"symbol": "AAA", "push": {"state": "held", "at": "t"}}}) == {}
    assert SWR._sends_on_file({"a": {"symbol": "AAA", "push": {"state": "claimed", "at": "t"}}}) == {"AAA": ["t"]}


# ── the store's failures ─────────────────────────────────────────────────────────────────────────────────────────
class Flaky(FakeColl):
    """`_id`s whose claim faults ("raise") or answers nothing ("mute"); everything else works."""

    def __init__(self, how):
        super().__init__()
        self.how = how

    def update_one(self, q, upd, upsert=False):
        how = self.how.get(q.get("_id"))
        if how == "raise":
            raise RuntimeError("mongo down")
        if how == "mute":
            return object()
        return super().update_one(q, upd, upsert)


@pytest.mark.parametrize("how", ["raise", "mute"])
def test_NEGATIVE_a_claim_that_is_not_known_to_have_landed_is_never_sent(how):
    w = notify()
    w.coll = Flaky({CONF: how})
    w.coll.docs[f"run|{w.day}"] = dict(_seed_run(), feeds=copy.deepcopy(_seed_run()["feeds"]))
    replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG)
    assert w.sends == [] and CONF not in w.events() and w.run_doc()["counts"]["write_failed"] == 1


def test_a_failed_claim_keeps_the_name_out_of_the_starting_list_and_it_is_tried_again():
    w = World(mode="shadow")
    names = ["AAA", "NEW"]
    w.tick("10:01:07", luk_reads={"AAA": w.waiting("AAA")}, leader=["AAA"])
    mem, forming = "MEM:2026-11-03|NEW|list|new", "ORH:2026-11-03|NEW|opening_range_high|forming"
    flaky = Flaky({mem: "raise", forming: "raise"})
    flaky.docs = w.coll.docs
    w.coll = flaky
    w.tick("10:06:07", luk_reads={s: w.waiting(s) for s in names}, leader=names)
    assert "NEW" not in w.run_doc()["feeds"]["luk_list"]["seen"] and forming not in w.run_doc()["feeds"]["luk_setups"]["seen"]
    assert w.run_doc()["counts"]["write_failed"] == 2
    flaky.how = {}
    w.tick("10:11:07", luk_reads={s: w.waiting(s) for s in names}, leader=names)
    assert {mem, forming} <= set(w.events())


def test_NEGATIVE_an_events_read_fault_writes_nothing():
    w = notify()
    before = copy.deepcopy(w.coll.docs)
    replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG, faults=("events",))
    assert w.coll.docs == before and w.sends == [] and w.last["why"] == "store fault"


def test_NEGATIVE_a_crash_after_the_claim_is_never_sent_again(monkeypatch):
    w = notify()

    def crash(*_a, **_k):
        raise SystemExit("killed")
    monkeypatch.setattr(SWS, "write_run", crash)
    with pytest.raises(SystemExit):
        replay(w, "09:36:07", {"AAA": BREAK_35}, quotes=PX, gg_since=GG)
    assert w.events()[CONF]["push"]["state"] == "claimed" and w.sends == []
    monkeypatch.undo()
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "shadow")
    replay(w, "09:41:07", {"AAA": BREAK_35}, quotes={"AAA": (100.3, "09:41:05")}, gg_since=GG)
    assert w.sends == [] and w.events()[CONF]["push"]["state"] == "claimed"


def test_an_older_pass_and_no_store_do_nothing(monkeypatch):
    w = notify()
    docs = copy.deepcopy(w.coll.docs)
    w.tick("09:26:07", luk_reads={}, leader=["AAA"])
    assert w.last["why"] == "an older pass" and w.coll.docs == docs
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
    monkeypatch.setattr(SWS, "handle", lambda: None)
    out = SWR.after_pass(mk_luk(), PASS, PASS.date(), rows={}, elapsed=lambda: 0.0)
    assert out == {"ran": False, "why": "no store"}


def test_after_pass_never_raises(monkeypatch):
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "shadow")
    out = SWR.after_pass(None, PASS, PASS.date(), rows=None, elapsed=lambda: 1 / 0, coll=FakeColl())
    assert out["ran"] is False and out["why"].startswith("error")

    class BadGG:
        def __getattr__(self, name):
            raise RuntimeError("down")
    w = World()
    w.gg_real, w.luk_ok = w.gg, w.luk
    out = SWR.after_pass(w.luk, PASS, PASS.date(), rows={}, elapsed=lambda: 0.0, gg=BadGG(), coll=w.coll, wall=PASS, boot="x")
    assert out["ran"] is True and any("Gajjala" in p for p in out["problems"])


# ── the store and the sources ────────────────────────────────────────────────────────────────────────────────────
def test_claim_is_three_way_and_insert_once():
    c = FakeColl()
    assert SWS.claim(c, "a", {"x": 1}) is True and SWS.claim(c, "a", {"x": 2}) is False and c.docs["a"]["x"] == 1
    assert SWS.claim(FakeColl(fail=True), "a", {}) is None and SWS.claim(Flaky({"a": "mute"}), "a", {}) is None


def test_add_list_only_adds_a_tag_that_is_not_there():
    c = FakeColl([{"_id": "a", "lists": {"luk_leader": "09:36"}}])
    SWS.add_list(c, "a", "gajjala", "09:41")
    SWS.add_list(c, "a", "luk_leader", "09:41")
    assert c.docs["a"]["lists"] == {"luk_leader": "09:36", "gajjala": "09:41"}


def test_the_indexes_and_the_view_reads_that_raise():
    c = FakeColl()
    SWS.ensure_indexes(c)
    assert (((("at", 1),), {"expireAfterSeconds": 30 * 86400}) in c.indexes) and ((("date", 1), ("family", 1)), {}) in c.indexes
    down = FakeColl(fail=True)
    assert SWS.on_file(down, DAY) is None and SWS.read_run(down, DAY) == (False, None) and SWS.write_run(down, {"_id": "x"}) is False
    for fn in (lambda: SWS.setups(down, DAY), lambda: SWS.members(down, DAY, limit=3), lambda: SWS.count(down, DAY, "MEM", "rth")):
        with pytest.raises(RuntimeError):
            fn()


def test_sources_say_none_on_a_fault_and_take_only_this_pass():
    st = mk_luk()
    st.upsert_read(PASS.date(), "OLD", {"setups": {}}, now=PASS - timedelta(minutes=5))
    assert SRC.luk_docs(st, PASS.date(), PASS) == []
    st.upsert_read(PASS.date(), "NOW", {"setups": {}}, now=PASS)
    assert [d["symbol"] for d in SRC.luk_docs(st, PASS.date(), PASS)] == ["NOW"]
    st.coll(GS.READS).fail = True
    assert SRC.luk_docs(st, PASS.date(), PASS) is None and SRC.luk_latest(st, PASS.date(), ["NOW"]) is None
    assert SRC.luk_screens(st, PASS.date(), PASS) is None
    st.upsert_screens(PASS.date(), PASS - timedelta(minutes=5), {"leader": []})
    assert SRC.luk_screens(st, PASS.date(), PASS) is None


def test_gajjala_of_another_day_has_no_clock_and_an_empty_board_is_a_fault():
    gg = fake_store()
    gg.record_pass(PASS.date() - timedelta(days=1), PASS - timedelta(days=1), {})
    got = SRC.gajjala(gg, PASS.date())
    assert got["at"] is None and got["list"] is None and got["pots"] == [] and "pass, list" in got["problem"]


def test_quotes_are_read_only_when_asked_and_a_junk_row_is_no_quote():
    q = SRC.quotes_of({"AAA": TR_._snap_row(10.0, PASS), "BAD": {"last_trade_price": "x"}, "NONE": None})
    assert q("aaa") == CL.Quote(10.0, PASS) and q("BAD") == q("NONE") == q("ZZZ") == CL.NO_QUOTE


def test_boot_token_is_empty_when_unreadable(monkeypatch, tmp_path):
    monkeypatch.setattr(SRC, "_PROC_1", str(tmp_path / "absent"))
    assert SRC.boot_token() == ""
    f = tmp_path / "stat"
    f.write_text("1 (a b) " + " ".join(["S"] + [str(i) for i in range(4, 40)]))
    monkeypatch.setattr(SRC, "_PROC_1", str(f))
    assert SRC.boot_token().endswith(":22")


def test_the_run_doc_has_the_frozen_keys():
    w = notify()
    replay(w, "09:36:07", {"AAA": ORH_32}, quotes=PX, gg_since=GG)
    d = w.run_doc()
    assert set(d) == {"_id", "rec", "schema", "date", "at", "mode", "boot", "feeds", "bars_through_et", "counts", "problems",
                      "wall_ms"}
    assert set(d["counts"]) == {"read_n", "new", "dup", "write_failed", "sent", "joined", "muted", "not_aplus"}
    assert set(d["feeds"]) == {"luk_setups", "luk_list", "gg_list", "gg_potentials"} and d["bars_through_et"] == "09:35"
    assert set(d["feeds"]["luk_list"]) == {"last_at", "baseline_at", "baseline_why", "seen", "unscreened"}
