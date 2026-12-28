"""Common Watch memo and served answer, with fake adapters only (contract 5, decision D10, 2026-12-26). Invented rows.
Negatives: a source that raises, hangs or still builds never touches another; a held read is judged again on every
request; a held read known to be out of date is not shown; no two heavy builds run together."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from chart_maps.live_card import CARD_LIVE_SEC
from common_watch import build as B
from common_watch import constants as CC
from common_watch import rank as RK
from common_watch import schema as SC
from tests.test_common_watch_core import CLEAR, aplus, ready

ET = ZoneInfo("America/New_York")
MON = datetime(2026, 12, 28, 11, 2, 10, tzinfo=ET)
SAT = datetime(2026, 12, 26, 13, 13, tzinfo=ET)


class Fake:
    """One adapter. `rows` are what judge gives back; `boom` names the step that raises."""

    def __init__(self, source, rows=(), boom=None, exc=None, stamp=("s", 1), judged=None):
        self.source, self.rows, self.boom, self.exc, self.st = source, list(rows), boom, exc or RuntimeError("secret"), stamp
        self.kw = judged or {}
        self.reads = self.stamps = self.judges = 0
        self.hang = None

    def _at(self, step):
        if self.boom == step:
            raise self.exc

    def stamp(self, now):
        self.stamps += 1
        self._at("stamp")
        return self.st

    def read(self, now):
        self.reads += 1
        if self.hang is not None:
            self.hang.wait(20)
        self._at("read")
        return {"rows": self.rows}

    def judge(self, raw, now):
        self.judges += 1
        self._at("judge")
        day = CC.PLAYBOOK[self.source] == "day"
        base = dict(status="live" if day else "last_session", session_live=day,
                    trade_date="2026-12-28" if day else "2026-12-24", rows=raw["rows"], status_text="ok",
                    coverage={"n": 1, "of": 1, "text": "1 name read"})
        return SC.judged(**{**base, **self.kw})

    def chart(self, symbol, setup, now):
        self._at("chart")
        return {"state": "ok", "kind": "daily", "payload": {"v": float("nan")}, "extra": 1}


class Fakes:
    def __init__(self, **over):
        self.by = {s: Fake(s) for s in CC.SOURCES}
        self.by.update(over)
        self.broken = set()

    def get(self, source):
        if source in self.broken:
            raise ImportError("no module")
        return self.by[source]


@pytest.fixture(autouse=True)
def clean():
    B.reset()
    yield
    B.reset()


def settle(now, fakes):
    """One request, then wait for the heavy walk it started."""
    out = B.snapshot(now, adapters=fakes)
    t = B._FLIGHT.get("heavy")
    if t:
        t.join(10)
    return out


def warm(now, fakes):
    settle(now, fakes)
    return settle(now, fakes)


def by_key(out):
    return {s["key"]: s for b in out["blocks"] for s in b["sources"]}


# ───────────────────────────────────────── the answer ─────────────────────────────────────────
def test_shape_and_one_top_per_source():
    fk = Fakes(gajjala=Fake("gajjala", [aplus(symbol=s) for s in "ABCDEFG"]), luk=Fake("luk", [aplus(CC.LUK, symbol="A")]),
               minervini=Fake("minervini", [ready(symbol=s) for s in "AB"]))
    out = warm(MON, fk)
    assert list(out) == ["state", "title", "v", "server_now", "snapshot_id", "head", "honesty", "order_note", "building",
                         "poll_sec", "gg_watch", "blocks"]
    assert [(b["title"], [s["key"] for s in b["sources"]]) for b in out["blocks"]] == [
        ("Intraday", ["gajjala", "luk", "stockfessor"]), ("Swing", ["minervini", "bnf", "antonacci", "patterns"]), ("Long Term", ["growth", "long_term"])]
    assert out["server_now"] == "2026-12-28T11:02:10-05:00" and out["poll_sec"] == CARD_LIVE_SEC and not out["building"]
    assert (out["honesty"], out["order_note"]) == ("Display only. No proven edge. Not a buy list.",
                                                   "Order is ours, not measured.")
    s = by_key(out)
    assert all(tuple(x) == ("key", "name", "playbook", "status", "status_text", "trade_date", "read_at", "coverage", "tab",
                            "top", "list_total", "blocked_total", "cards", "empty_text", "folds", "history", "notes") for x in s.values())
    assert len(s["gajjala"]["cards"]) == 5 and s["gajjala"]["list_total"] == 7
    for x in s.values():
        tops = [c for c in x["cards"] if c["is_top"]]
        assert len(tops) <= 1 and len({c["symbol"] for c in x["cards"]}) == len(x["cards"]) <= 5
        assert (x["top"]["symbol"] is not None) == bool(tops) and (x["top"]["reason"] is None) == bool(tops)
        assert not tops or x["cards"][0]["is_top"]
        assert all(set(c) == set(SC.ROW_DEFAULTS) for c in x["cards"])
    assert s["minervini"]["top"]["symbol"] == "A" and s["bnf"]["empty_text"] == "No qualified setup"
    also = {a["source"] for a in s["gajjala"]["cards"][0]["also"]}
    assert also == {"luk", "minervini"} and s["gajjala"]["cards"][0]["also"][0]["side"] == "long"
    assert s["gajjala"]["cards"][2]["also"] == []


def test_snapshot_id_follows_the_blocks_not_the_clock():
    fk = Fakes(patterns=Fake("patterns", [ready(state="observed")]))
    a, b = warm(SAT, fk), settle(SAT + timedelta(seconds=30), fk)
    assert a["snapshot_id"] == b["snapshot_id"] and a["server_now"] != b["server_now"] and len(a["snapshot_id"]) == 12
    fk.by["patterns"].rows, fk.by["patterns"].st = [], ("s", 2)
    assert settle(SAT, fk)["snapshot_id"] != a["snapshot_id"]


@pytest.mark.parametrize("now,day,nxt,is_open,text", [
    ((2026, 12, 26, 13, 13), "2026-12-24", "2026-12-28", False, "closed"),
    ((2026, 12, 25, 11, 0), "2026-12-24", "2026-12-28", False, "closed"),
    ((2026, 12, 28, 2, 0), "2026-12-24", "2026-12-28", False, "closed"),
    ((2026, 12, 24, 12, 59), "2026-12-24", "2026-12-28", True, "open until 13:00 ET"),
    ((2026, 12, 24, 13, 0), "2026-12-24", "2026-12-28", False, "closed"),
    ((2026, 12, 28, 9, 29), "2026-12-28", "2026-12-29", False, "closed"),
    ((2026, 12, 28, 9, 30), "2026-12-28", "2026-12-29", True, "open until 16:00 ET"),
    ((2026, 12, 28, 16, 0), "2026-12-28", "2026-12-29", False, "closed"),
])
def test_head_uses_the_exchange_calendar(now, day, nxt, is_open, text):
    h = B.head(datetime(*now, tzinfo=ET))
    assert (h["trade_date"], h["next_session"], h["session_open"], h["session_text"]) == (day, nxt, is_open, text)


def test_head_words():
    h = B.head(SAT)
    assert (h["trade_date_text"], h["next_session_text"]) == ("Thursday 12-24", "Monday 12-28")


# ───────────────────────────────────────── the clock beats the memo ─────────────────────────────────────────
def test_NEGATIVE_a_held_aplus_dies_with_its_window_without_a_new_read():
    fk = Fakes(gajjala=Fake("gajjala", [aplus()]))
    assert by_key(warm(MON, fk))["gajjala"]["top"]["symbol"] == "AAAA"
    at = datetime(2026, 12, 28, 11, 5, 30, tzinfo=ET)
    assert by_key(settle(at, fk))["gajjala"]["cards"][0]["state"] == "confirmed"
    g = by_key(settle(at + timedelta(seconds=1), fk))["gajjala"]
    assert fk.by["gajjala"].reads == 1 and g["cards"] == [] and g["top"]["symbol"] is None
    assert g["top"]["reason"] == "no A+ now" and [f["key"] for f in g["folds"]] == ["stale"]


@pytest.mark.parametrize("now", [SAT, datetime(2026, 12, 29, 11, 2, 10, tzinfo=ET), datetime(2026, 12, 28, 2, 0, tzinfo=ET)])
def test_NEGATIVE_an_adapter_that_forgets_the_clock_still_serves_nothing_live(now):
    rows = [aplus(fresh_until="2027-01-01T00:00:00-05:00"), SC.row(symbol="Z", state="armed", state_label="armed")]
    g = by_key(warm(now, Fakes(gajjala=Fake("gajjala", rows))))["gajjala"]
    assert g["cards"] == [] and g["top"]["symbol"] is None and "A+" not in json.dumps({**g, "top": None})


def test_NEGATIVE_a_closed_day_source_says_no_session_not_no_setup():
    closed = dict(status="last_session", session_live=False, trade_date="2026-12-24",
                  history={"trade_date": "2026-12-24", "total": 1, "rows": [{"symbol": "K", "state_label": "stopped"}]})
    g = by_key(warm(SAT, Fakes(gajjala=Fake("gajjala", judged=closed))))["gajjala"]
    assert g["empty_text"] == "No session is open." and g["top"]["reason"] == "session closed"
    assert g["history"]["title"] == "History · Thursday 12-24" and g["history"]["rows"][0]["state_label"] == "stopped"


@pytest.mark.parametrize("status", ["no_data", "not_running", "stale", "error", "building"])
def test_NEGATIVE_only_a_real_current_read_may_say_no_qualified_setup(status):
    for src in (CC.STOCKFESSOR, CC.MINERVINI):
        s = by_key(warm(MON, Fakes(**{src: Fake(src, judged=dict(status=status, status_text="words", session_live=False,
                                                              empty_text="No qualified setup"))})))[src]
        assert s["empty_text"] is None and s["status_text"] == "words" and "qualified" not in json.dumps(s)


def test_minervini_empty_text_names_the_market():
    row = ready(state="watching", fold="market_blocked", block="market", state_label="Watch only")
    m = by_key(warm(SAT, Fakes(minervini=Fake("minervini", [row]))))["minervini"]
    assert m["empty_text"] == "No qualified setup: market in correction" and m["top"]["reason"] == "market in correction"


def test_NEGATIVE_slot_block_empties_the_slot_and_leaves_the_cards():
    m = by_key(warm(SAT, Fakes(minervini=Fake("minervini", [ready()], judged=dict(slot_block="market_unknown")))))["minervini"]
    assert m["top"]["symbol"] is None and m["top"]["reason"] == "market state unknown" and len(m["cards"]) == 1
    assert m["cards"][0]["is_top"] is False
    assert m["cards"][0]["why_not"] == ["market state unknown"]                  # said on the card too, not only up in the strip


def test_every_shown_card_that_is_not_the_top_pick_says_why():
    """The real 12-24 read: 30 Ready rows, an unknown market, and not one card said why it was no top pick."""
    def cards(source, rows, **kw):
        return by_key(warm(MON, Fakes(**{source: Fake(source, rows, judged=kw)})))[source]["cards"]
    unread = [ready(symbol=s, unknown=["market state unknown", "RS unknown"]) for s in "AB"]
    assert [c["why_not"] for c in cards("minervini", unread, slot_block="market_unknown")] == [unread[0]["unknown"]] * 2
    B.reset()
    top, second = cards("minervini", [ready(symbol="A"), ready(symbol="B")])
    assert (top["is_top"], top["why_not"], second["why_not"]) == (True, [], [RK.NOT_FIRST])
    B.reset()
    assert cards("minervini", [ready(deal=dict(SC.DEAL_NONE))])[0]["why_not"] == ["deal not checked"]
    B.reset()
    assert cards("bnf", [ready(state="observed")])[0]["why_not"] == ["list only"]
    B.reset()
    assert cards("minervini", [ready(why_not=["its own words"])], slot_block="market_unknown")[0]["why_not"] == ["its own words"]


# ───────────────────────────────────────── isolation ─────────────────────────────────────────
@pytest.mark.parametrize("source", CC.SOURCES)
@pytest.mark.parametrize("step", ["import", "stamp", "read", "judge", "row", "json", "raw"])
def test_NEGATIVE_one_broken_source_blanks_only_itself(source, step):
    bad = Fake(source, boom=step)
    if step == "row":
        bad.rows = [{"state": "armed", "symbol": "X", "shares": 5}]
    if step == "json":
        bad.rows = [ready(symbol="X", as_of=datetime(2026, 12, 24))]
        if CC.PLAYBOOK[source] == "day":
            bad.kw = dict(notes=[datetime(2026, 12, 24)])
    if step == "raw":
        bad.read = lambda now: ["not a dict"]
    fk = Fakes(**{source: bad})
    if step == "import":
        fk.broken.add(source)
    out = by_key(warm(MON, fk))
    assert out[source]["status"] == "error" and out[source]["status_text"].startswith("could not be read: ")
    assert "secret" not in json.dumps(out) and out[source]["cards"] == [] and out[source]["empty_text"] is None
    assert all(s["status"] in ("live", "last_session") for k, s in out.items() if k != source)


def test_NEGATIVE_a_hanging_stored_source_holds_up_nobody(monkeypatch):
    monkeypatch.setattr(OT, "WARM_RETRY_SEC", 0.4)
    fk = Fakes()
    gate = fk.by["gajjala"].hang = threading.Event()
    try:
        out = by_key(warm(MON, fk))
        assert out["gajjala"]["status"] == "building" and out["gajjala"]["status_text"] == "still building"
        assert all(s["status"] in ("live", "last_session") for k, s in out.items() if k != "gajjala")
        t0 = time.monotonic()
        fk.by["luk"].st = ("s", 2)
        out = B.snapshot(MON, adapters=fk)
        assert time.monotonic() - t0 < 0.35 and out["building"] is True and out["poll_sec"] == OT.WARM_RETRY_SEC
        assert fk.by["gajjala"].reads == 1 and fk.by["luk"].reads == 2                  # not asked twice; Luk still moves
    finally:
        gate.set()


@pytest.mark.parametrize("source", [CC.GAJJALA, CC.LUK, CC.STOCKFESSOR])
@pytest.mark.parametrize("now,day", [(MON, "Monday 12-28"), (datetime(2026, 12, 28, 4, 1, tzinfo=ET), "Monday 12-28"),
                                     (datetime(2026, 12, 28, 21, 0, tzinfo=ET), "Monday 12-28")])
def test_NEGATIVE_a_read_of_an_older_session_is_awaited_never_a_closed_session(monkeypatch, source, now, day):
    """Thursday's read is held and Monday's hangs: nobody knows what is in it, so the page says neither closed nor no setup."""
    monkeypatch.setattr(OT, "WARM_RETRY_SEC", 0.3)
    closed = dict(status="last_session", session_live=False, trade_date="2026-12-24", status_text="last session: Thursday 12-24")
    fk = Fakes(**{source: Fake(source, judged=closed)})
    read = fk.by[source].read
    fk.by[source].read = lambda at: {**read(at), "session": "2026-12-24"}
    assert by_key(warm(SAT, fk))[source]["empty_text"] == "No session is open."          # the weekend: it is the right day's
    fk.by[source].st = ("s", 2)
    gate = fk.by[source].hang = threading.Event()
    try:
        out = B.snapshot(now, adapters=fk)
        s = by_key(out)[source]
        assert (s["status"], s["status_text"]) == ("building", f"still building: the {day} read has not arrived")
        assert s["empty_text"] is None and s["cards"] == [] and s["trade_date"] is None and out["building"] is True
        assert "session closed" not in json.dumps(s) and out["poll_sec"] == OT.WARM_RETRY_SEC
        assert all(x["status"] in ("live", "last_session") for k, x in by_key(out).items() if k != source)
    finally:
        gate.set()


def test_the_three_day_sources_share_one_first_pass_time():
    """`build._awaited` reads one clock for all three."""
    from chart_maps.gajjala import constants as GC
    from chart_maps.luk import constants as LC
    assert LC.LUK_PASS_OPEN_ET == GC.PASS_OPEN_ET


def test_NEGATIVE_a_hanging_heavy_source_never_delays_the_first_answer(monkeypatch):
    monkeypatch.setattr(OT, "WARM_RETRY_SEC", 5)
    fk = Fakes()
    gate = fk.by["bnf"].hang = threading.Event()
    try:
        t0 = time.monotonic()
        out = by_key(B.snapshot(MON, adapters=fk))
        assert time.monotonic() - t0 < 2
        assert [out[s]["status"] for s in CC.HEAVY] == ["building"] * 3
        assert [out[s]["status"] for s in CC.STORED] == ["live", "live", "live", "last_session", "last_session", "last_session"]
    finally:
        gate.set()


# ───────────────────────────────────────── the memo ─────────────────────────────────────────
def test_an_equal_stamp_never_reads_twice_and_every_request_judges():
    fk = Fakes()
    warm(MON, fk)
    settle(MON, fk)
    assert {f.reads for f in fk.by.values()} == {1} and all(f.judges >= 2 for f in fk.by.values())
    fk.by["patterns"].st = ("s", 2)
    settle(MON, fk)
    assert fk.by["patterns"].reads == 2 and fk.by["luk"].reads == 1


def test_a_failed_read_waits_then_is_tried_again(monkeypatch):
    fk = Fakes(patterns=Fake("patterns", boom="read"))
    warm(MON, fk)
    settle(MON, fk)
    assert fk.by["patterns"].reads == 1                                                # inside the back-off, same stamp
    fk.by["patterns"].boom = None
    monkeypatch.setattr(FAL, "FAIL_RETRY_SEC", 0)
    assert by_key(settle(MON, fk))["patterns"]["status"] == "last_session" and fk.by["patterns"].reads == 2


def test_a_moved_stamp_ends_the_back_off_and_a_stamp_fault_heals():
    fk = Fakes(patterns=Fake("patterns", boom="read"), luk=Fake("luk"))
    warm(MON, fk)
    fk.by["patterns"].boom, fk.by["patterns"].st = None, ("s", 2)
    fk.by["luk"].boom = "stamp"
    out = by_key(settle(MON, fk))
    assert out["patterns"]["status"] == "last_session" and out["luk"]["status"] == "error"
    fk.by["luk"].boom = None
    assert by_key(settle(MON, fk))["luk"]["status"] == "live" and fk.by["luk"].reads == 1


def test_NEGATIVE_a_failed_newer_read_is_an_error_not_the_old_rows():
    fk = Fakes(minervini=Fake("minervini", [ready()]))
    assert by_key(warm(SAT, fk))["minervini"]["top"]["symbol"] == "EEEE"
    fk.by["minervini"].st, fk.by["minervini"].boom = ("s", 2), "read"
    m = by_key(warm(SAT, fk))["minervini"]
    assert m["status"] == "error" and m["cards"] == [] and m["top"]["symbol"] is None


def test_NEGATIVE_a_held_heavy_read_known_to_be_old_is_not_shown():
    """The first answer after the market state moved: the old armed pick must not appear, not even for one poll."""
    fk = Fakes(minervini=Fake("minervini", [ready()]))
    warm(SAT, fk)
    m = fk.by["minervini"]
    m.st, m.rows = ("s", "correction"), []
    gate = m.hang = threading.Event()
    try:
        out = B.snapshot(SAT, adapters=fk)
        assert by_key(out)["minervini"]["status"] == "building" and out["building"] is True
        assert by_key(out)["minervini"]["cards"] == [] and by_key(out)["bnf"]["status"] == "last_session"
    finally:
        gate.set()
    assert by_key(warm(SAT, fk))["minervini"]["status"] == "last_session"


def test_NEGATIVE_cold_heavy_lists_build_one_at_a_time_and_never_read_as_no_setup():
    fk = Fakes(bnf=Fake("bnf", boom="read", exc=SC.StillBuilding("still building")))
    out = warm(SAT, fk)
    s = by_key(out)
    assert [s[k]["status"] for k in CC.HEAVY] == ["building"] * 3 and out["poll_sec"] == OT.WARM_RETRY_SEC
    assert fk.by["minervini"].reads == fk.by["antonacci"].reads == 0
    assert all(s[k]["empty_text"] is None for k in CC.HEAVY) and s["minervini"]["top"]["reason"] == "still building"
    fk.by["bnf"].boom = None
    fk.by["minervini"].boom, fk.by["minervini"].exc = "read", SC.StillBuilding("warming its list")
    s = by_key(warm(SAT, fk))
    assert s["minervini"]["status_text"] == "warming its list" and fk.by["antonacci"].reads == 0


def test_a_heavy_failure_does_not_stop_the_walk():
    fk = Fakes(bnf=Fake("bnf", boom="read"))
    s = by_key(warm(SAT, fk))
    assert s["bnf"]["status"] == "error" and s["minervini"]["status"] == s["antonacci"]["status"] == "last_session"


def test_single_flight_per_group():
    fk = Fakes()
    gate = fk.by["bnf"].hang = threading.Event()
    try:
        a, b = B.kick("heavy", MON, fk), B.kick("heavy", MON, fk)
        assert a is b
        with pytest.raises(KeyError):
            B.kick("other", MON, fk)
    finally:
        gate.set()
        a.join(10)
    assert fk.by["bnf"].reads == 1


def test_NEGATIVE_a_thread_from_before_a_reset_writes_nothing():
    fk = Fakes()
    gate = fk.by["bnf"].hang = threading.Event()
    t = B.kick("heavy", MON, fk)
    while not fk.by["bnf"].reads:
        time.sleep(0.01)
    B.reset()
    gate.set()
    t.join(10)
    assert B._HELD == {}


# ───────────────────────────────────────── chart ─────────────────────────────────────────
def test_chart_answer_and_faults():
    fk = Fakes(bnf=Fake("bnf"), luk=Fake("luk", boom="chart"))
    got = B.chart("bnf", "AAAA", "dip", MON, adapters=fk)
    assert tuple(got) == B.CHART_KEYS and (got["state"], got["symbol"], got["payload"]) == ("ok", "AAAA", {"v": None})
    bad = B.chart("luk", "AAAA", None, MON, adapters=fk)
    assert (bad["state"], bad["reason"]) == ("error", "RuntimeError")


@pytest.mark.parametrize("source", ["minervini", "antonacci", "nope", ""])
def test_NEGATIVE_chart_sources_with_their_own_route_are_not_asked(source):
    fk = Fakes()
    fk.broken = set(CC.SOURCES)
    assert B.chart(source, "AAAA", None, MON, adapters=fk) == {
        **dict.fromkeys(B.CHART_KEYS), "state": "error", "source": source, "symbol": "AAAA",
        "reason": "this chart has its own route"}


def test_no_success_percentage_no_share_count_no_email_in_the_answer():
    out = json.dumps(warm(MON, Fakes(gajjala=Fake("gajjala", [aplus()]), minervini=Fake("minervini", [ready(deal=CLEAR)]))),
                     ensure_ascii=False)
    assert "@" not in out and "shares" not in out and "win rate" not in out and "b" + "ounce" not in out.lower()
