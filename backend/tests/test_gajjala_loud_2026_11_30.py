"""🔊 Loud Mac alerts — chart_maps/gajjala/loud.py, loud_api.py and the two send-argument wraps (SPEC loudmac REV 2 §4 WP-1).

Ajay 2026-11-30: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for
example.. I need special attention on such stocks... But the timing is very short for such stocks".

Pinned here: the is_loud matrix; the send-time flag (compose, claims, settles and the shadow `would_push` untouched);
the feed (only SETTLED "pushed" claims of his three setups, newest window only, unknown ≠ nothing); the pushed title;
the spoken words and the voice window (the house constants); the owner-only route and its access-log filter. Every
negative is mandatory (Rule #6). Hermetic: fake stores, injected senders, no Mongo, no 127.0.0.1:8000.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import math
import pathlib
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import loud as LOUD
from chart_maps.gajjala import loud_api as LA
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import variant as V
from tests.test_gajjala_store import FakeColl, fake_store

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
ROOT = pathlib.Path(__file__).resolve().parents[2]
LOUD_SRC = pathlib.Path(LOUD.__file__).read_text(encoding="utf-8")
B_WORD = re.compile("b" + "ounc", re.I)
D27 = "2026-11-27"
NOW = datetime(2026, 11, 27, 17, 0, tzinfo=ET)                  # 4 min after the VESI A+ claim, 9 min after the 🧠
POT_TITLE_PUSHED = "🧠 VESI · ⛔ SSR 11/25 · day 2 · 🌀 Intraday VCP — trigger armed · UNMEASURED"
APLUS_TITLE_PUSHED = "🎯 A+ · VESI · 🌀 Intraday VCP"
SETUPS3 = ("bull_flag", "kiss_fly", "intraday_vcp")


# ── the VESI 11-27 fixture (SPEC §1.5 / §1.10, the live docs) ───────────────────────────────────────────────────────
def pot_doc(sym="VESI", setup="intraday_vcp", *, state="pushed", at="2026-11-27T21:51:00+00:00", at_et="16:51",
            trigger=1.4, stop=1.28, d=D27, **kw):
    push = {"state": state, "at": at, "at_et": at_et, "kind_at_push": "armed", "trigger": trigger, "stop": stop,
            "result": {"sent": 4, "failed": 0, "total_targets": 4}}
    return dict({"_id": f"{d}|{sym}|{setup}", "date": d, "symbol": sym, "setup": setup, "push": push,
                 "url": f"/chart-maps?tab=gajjala&sub={setup}&focus={sym}"}, **kw)


def claim_doc(sym="VESI", setup="intraday_vcp", *, _id=None, state="pushed", kind="gajjala_setup", d=D27,
              claimed_at="2026-11-27T16:56:08.863620-05:00", entry_bar_t="2026-11-27 16:55", trigger=1.4, stop=1.28):
    return {"_id": _id or f"GG:{d}|{sym}|{setup}", "date": d, "symbol": sym, "setup": setup, "state": state,
            "kind": kind, "trigger": trigger, "stop": stop, "entry_bar_t": entry_bar_t, "frame": "5m",
            "claimed_at": claimed_at}


def hist_row(title, kind, ts, ticker="VESI"):
    return {"title": title, "kind": kind, "ticker": ticker, "ts": ts, "user_email": "owner@example.com"}


ROWS = [hist_row(POT_TITLE_PUSHED, GC.POTENTIAL_PUSH_KIND, 1795816270),
        hist_row(APLUS_TITLE_PUSHED, GC.PUSH_KIND, 1795816569)]


def vesi_store(pots=None, claims=None):
    return fake_store(**{ST.POTENTIALS: FakeColl(pots if pots is not None else [pot_doc()]),
                         ST.ALERTS: FakeColl(claims if claims is not None else [claim_doc()])})


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ══ is_loud ═════════════════════════════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("kind", [GC.PUSH_KIND, GC.POTENTIAL_PUSH_KIND])
@pytest.mark.parametrize("setup", SETUPS3)
def test_is_loud_only_gg5_his_two_kinds_his_three_setups(kind, setup):
    assert LOUD.is_loud(kind, setup, V.GG5) is True
    assert LOUD.is_loud(kind, setup) is True                    # no variant = GG5 (variant.of fails to GG5)


def test_the_kill_switches_ship_on():
    assert LOUD.STICKY_ON is True and LOUD.FEED_ON is True                         # HIS CALL #13 default


def test_the_constants_are_the_shared_ones():
    assert set(GC.ATTENTION_SETUPS) == set(SETUPS3)
    assert LOUD.LOUD_KINDS == (GC.POTENTIAL_PUSH_KIND, GC.PUSH_KIND) and LOUD.MOMENTS == ("potential", "aplus")
    assert set(LOUD.SAY_SETUP) == set(GC.ATTENTION_SETUPS)


@pytest.mark.parametrize("setup", ["horizontal_fade", "reversal_squeeze", "nope", "", None])
@pytest.mark.parametrize("kind", [GC.PUSH_KIND, GC.POTENTIAL_PUSH_KIND])
def test_NEGATIVE_other_setups_are_never_loud(kind, setup):
    assert LOUD.is_loud(kind, setup, V.GG5) is False


@pytest.mark.parametrize("variant", [V.GG1, V.GGA])
@pytest.mark.parametrize("setup", SETUPS3)
def test_NEGATIVE_other_variants_are_never_loud(variant, setup):
    for kind in (GC.PUSH_KIND, GC.POTENTIAL_PUSH_KIND, variant.push_kind_setup, variant.push_kind_potential):
        assert LOUD.is_loud(kind, setup, variant) is False


@pytest.mark.parametrize("kind", ["gajjala_vol_dried", "gajjala_si_cross", "gajjala_1m_setup", "luk_setup", "", None])
def test_NEGATIVE_other_kinds_are_never_loud(kind):
    for setup in SETUPS3:
        assert LOUD.is_loud(kind, setup, V.GG5) is False


# ══ sticky ══════════════════════════════════════════════════════════════════════════════════════════════════════════
def test_sticky_adds_the_key_last_and_never_mutates_the_caller():
    p = {"title": "t", "kind": GC.PUSH_KIND, "tag": "gg-bull_flag-AAA"}
    before = dict(p)
    out = LOUD.sticky(p, kind=GC.PUSH_KIND, setup="bull_flag", variant=V.GG5)
    assert out is not p and out["requireInteraction"] is True and list(out)[-1] == "requireInteraction"
    assert p == before and "requireInteraction" not in p


@pytest.mark.parametrize("kw", [dict(kind=GC.PUSH_KIND, setup="horizontal_fade", variant=V.GG5),
                                dict(kind=GC.PUSH_KIND, setup="reversal_squeeze", variant=V.GG5),
                                dict(kind=GC.PUSH_KIND, setup="bull_flag", variant=V.GG1),
                                dict(kind=GC.PUSH_KIND, setup="bull_flag", variant=V.GGA),
                                dict(kind="gajjala_vol_dried", setup="bull_flag", variant=V.GG5)])
def test_NEGATIVE_sticky_returns_the_same_object_when_not_loud(kw):
    p = {"title": "t"}
    assert LOUD.sticky(p, **kw) is p and "requireInteraction" not in p


def test_NEGATIVE_the_kill_switch_returns_the_same_object(monkeypatch):
    monkeypatch.setattr(LOUD, "STICKY_ON", False)
    p = {"title": "t"}
    assert LOUD.sticky(p, kind=GC.PUSH_KIND, setup="bull_flag", variant=V.GG5) is p


def test_the_two_tags_stay_distinct_and_the_sender_keeps_the_key():
    from push import sender
    assert sender.LOG_ONLY_KEYS == frozenset({"items"})
    r = _aplus_read("intraday_vcp")
    a = AL.compose(r, "VESI", {}, session=date(2026, 11, 27))
    p = PT.compose("VESI", "intraday_vcp", {"trigger": 1.4, "stop": 1.28}, "armed", {}, first_seen_et="16:46",
                   tape="rth")
    assert a["tag"] == "gg-intraday_vcp-VESI" and p["tag"] == "gg-pot-intraday_vcp-VESI" and a["tag"] != p["tag"]
    s = LOUD.sticky(a, kind=GC.PUSH_KIND, setup="intraday_vcp", variant=V.GG5)
    dev = sender.device_payload(s)
    assert dev["requireInteraction"] is True and dev["tag"] == a["tag"] and "items" not in dev


# ── the send-time flag on the real passes ───────────────────────────────────────────────────────────────────────────
def _aplus_read(setup="bull_flag", **kw):
    from tests.test_gajjala_alerts import read
    return read(setup, **kw)


def _aplus_pass(monkeypatch, setup="bull_flag", *, mode="live", sticky_on=True, send=None, store=None):
    from tests.test_gajjala_alerts import Spy, at, frames_at, one
    from supply_demand import demand_alerts as DA
    monkeypatch.setattr(GC, "GAJJALA_PUSH_MODE", mode)
    monkeypatch.setattr(LOUD, "STICKY_ON", sticky_on)
    monkeypatch.setattr(DA, "write_clock", lambda: datetime(2026, 10, 13, 10, 6, 40, tzinfo=ET))
    st = store or fake_store()
    r = _aplus_read(setup)
    counts, spy = one(st, r, send=send if send is not None else Spy())
    return st, counts, spy, r


def test_a_gg5_aplus_bull_flag_send_carries_the_flag_and_compose_does_not(monkeypatch):
    st, counts, spy, r = _aplus_pass(monkeypatch)
    assert counts["pushed"] == 1 and len(spy.calls) == 1
    sent = spy.calls[0][1]
    assert sent["requireInteraction"] is True
    plain = AL.compose(r, "GGA", {}, session=date(2026, 10, 13))
    assert "requireInteraction" not in plain                    # NEGATIVE: compose unchanged
    assert {k: v for k, v in sent.items() if k != "requireInteraction"} == plain


def test_NEGATIVE_the_aplus_writes_are_identical_with_the_flag_on_and_off(monkeypatch):
    on, *_ = _aplus_pass(monkeypatch, sticky_on=True)
    off, *_ = _aplus_pass(monkeypatch, sticky_on=False)
    a, b = on.alerts_coll().docs, off.alerts_coll().docs
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
    assert "requireInteraction" not in json.dumps(a, default=str)


def test_NEGATIVE_the_shadow_would_push_carries_no_flag(monkeypatch):
    st, counts, spy, _r = _aplus_pass(monkeypatch, mode="shadow")
    assert counts["shadow"] == 1 and spy.calls == []
    doc = st.alerts_coll().docs["SHADOW:GG:2026-10-13|GGA|bull_flag"]
    assert "requireInteraction" not in doc["would_push"]
    off, *_ = _aplus_pass(monkeypatch, mode="shadow", sticky_on=False)
    assert (json.dumps(st.alerts_coll().docs, sort_keys=True, default=str)
            == json.dumps(off.alerts_coll().docs, sort_keys=True, default=str))


@pytest.mark.parametrize("setup", ["horizontal_fade", "reversal_squeeze"])
def test_NEGATIVE_other_setups_send_byte_equal_to_the_flag_off(monkeypatch, setup):
    _s1, c1, on, _r = _aplus_pass(monkeypatch, setup)
    _s2, c2, off, _r = _aplus_pass(monkeypatch, setup, sticky_on=False)
    assert c1 == c2 and c1["pushed"] == 1 and len(on.calls) == 1
    assert [json.dumps(p, sort_keys=True) for _o, p in on.calls] == [json.dumps(p, sort_keys=True) for _o, p in off.calls]
    assert all("requireInteraction" not in p for _o, p in on.calls)


def _pot_pass(monkeypatch, *, sticky_on=True, send=None, store=None):
    from tests.test_gajjala_potential import OK_SEND, Rec, at, bf_armed, go, seed
    monkeypatch.setattr(LOUD, "STICKY_ON", sticky_on)
    st = store or fake_store()
    seed(st)
    send = send if send is not None else Rec(OK_SEND)
    r = bf_armed()
    out = go(st, at(10, 6), {"AAA": {"bull_flag": r}}, send=send)
    return st, out, send, r


def test_a_gg5_potential_send_carries_the_flag_and_compose_does_not(monkeypatch):
    st, out, send, r = _pot_pass(monkeypatch)
    assert out["pushed"] == 1 and len(send.calls) == 1
    (_owner, p), _k = send.calls[0]
    assert p["requireInteraction"] is True
    doc = st.get_potential(date(2026, 10, 13), "AAA", "bull_flag")
    plain = PT.compose("AAA", "bull_flag", r, "armed", {}, first_seen_et=doc.get("first_seen_et"), tape="rth")
    assert "requireInteraction" not in plain                    # NEGATIVE: compose unchanged
    assert p["tag"] == plain["tag"] and p["title"] == plain["title"]


def test_NEGATIVE_the_potential_writes_are_identical_with_the_flag_on_and_off(monkeypatch):
    on, *_ = _pot_pass(monkeypatch, sticky_on=True)
    off, *_ = _pot_pass(monkeypatch, sticky_on=False)
    a = on.coll(ST.POTENTIALS).docs
    b = off.coll(ST.POTENTIALS).docs
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
    assert "requireInteraction" not in json.dumps(a, default=str)


def test_the_wraps_are_the_send_argument_only():
    for mod, call in ((AL, "send(owner or _owner(), LOUD.sticky(payload, kind=v.push_kind_setup, setup=setup, variant=v))"),
                      (PT, "send(owner or AL._owner(), LOUD.sticky(payload, kind=var.push_kind_potential, setup=setup, variant=var))")):
        src = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
        assert src.count("LOUD.") == 1 and call in src
    assert "would_push=LOUD" not in pathlib.Path(AL.__file__).read_text(encoding="utf-8")


# ══ words ═══════════════════════════════════════════════════════════════════════════════════════════════════════════
def test_spell_and_say_text():
    assert LOUD.spell("VESI") == "V E S I" and LOUD.spell("brk.b") == "B R K dot B" and LOUD.spell("A-1") == "A"
    assert LOUD.say_text("potential", "VESI", "intraday_vcp", 1.4) == "V E S I, intraday V C P potential, trigger 1.40"
    assert LOUD.say_text("aplus", "VESI", "intraday_vcp", 1.4) == "V E S I, A plus, intraday V C P, broke 1.40"


@pytest.mark.parametrize("args", [("nope", "VESI", "intraday_vcp", 1.4), ("aplus", "VESI", "horizontal_fade", 1.4),
                                  ("aplus", "VESI", "bull_flag", float("nan")), ("aplus", "VESI", "bull_flag", None),
                                  ("aplus", "VESI", "bull_flag", True), ("aplus", "", "bull_flag", 1.4),
                                  (None, None, None, object())])
def test_NEGATIVE_say_text_is_empty_never_raises(args):
    assert LOUD.say_text(*args) == ""


def test_voice_window_is_the_house_constants():
    from daytrading import data as DTD
    assert LOUD.voice_window() == (DTD.ET_RTH_OPEN, DTD.ET_AFTERHOURS_CLOSE)
    assert LOUD.voice_on("09:30") and LOUD.voice_on("20:00") and LOUD.voice_on("16:56")
    for bad in ("09:29", "20:01", "9:30", "", None, "25:00", "16:56:00"):
        assert LOUD.voice_on(bad) is False


def test_NEGATIVE_no_typed_clock_and_no_b_word():
    assert '"09:30"' not in LOUD_SRC and '"20:00"' not in LOUD_SRC and "dtime(" not in LOUD_SRC
    words = " ".join(list(LOUD.SAY_SETUP.values()) + list(LOUD.SAY_TEXT.values())
                     + [LOUD.POT_TITLE, LOUD.POT_TEXT, LOUD.APLUS_TEXT])
    assert not B_WORD.search(words)


# ══ feed ════════════════════════════════════════════════════════════════════════════════════════════════════════════
def test_feed_serves_the_vesi_potential_and_aplus_in_order():
    out = LOUD.feed(NOW, store=vesi_store(), titles=[])
    assert out["state"] == "ok" and out["session"] == D27 and out["window_sec"] == LOUD.FEED_WINDOW_SEC
    assert out["poll_sec"] == LOUD.POLL_SEC_IN_WINDOW and out["server_ts"] == NOW.timestamp()
    pot, ap = out["events"]
    for e in (pot, ap):
        assert tuple(e) == LOUD.EVENT_KEYS
    assert pot["key"] == "pot|2026-11-27|VESI|intraday_vcp" and pot["moment"] == "potential"
    assert pot["kind"] == GC.POTENTIAL_PUSH_KIND and pot["at_et"] == "16:51" and pot["voice"] is True
    assert pot["title"] == "🧠 VESI · 🌀 Intraday VCP — trigger armed" and pot["title_src"] == "rebuilt"
    assert pot["text"] == "trigger 1.40 · stop 1.28 · rang 16:51 ET · UNMEASURED"
    assert pot["say"] == "V E S I, intraday V C P potential, trigger 1.40"
    assert pot["url"] == "/chart-maps?tab=gajjala&sub=intraday_vcp&focus=VESI"
    assert ap["key"] == "aplus|GG:2026-11-27|VESI|intraday_vcp" and ap["kind"] == GC.PUSH_KIND
    assert ap["at"] == "2026-11-27T21:56:08.863620+00:00" and ap["at_et"] == "16:55"
    assert ap["title"] == APLUS_TITLE_PUSHED and ap["url"] == "/chart-maps?tab=gajjala_watch&focus=VESI"
    assert ap["text"] == "broke 1.40 on the 5m bar closing 16:55 ET · stop 1.28 · UNMEASURED"
    assert ap["say"] == "V E S I, A plus, intraday V C P, broke 1.40" and ap["emoji"] == "🌀"
    assert pot["at"] < ap["at"]


def test_the_feed_ring_rule_equals_alerts_potential_rang_at():
    for doc in (pot_doc(), pot_doc(at_et="4:51"), pot_doc(state="shadow"), pot_doc(at_et=None)):
        st = vesi_store(pots=[doc], claims=[])
        rang = AL.potential_rang_at(st, date(2026, 11, 27), "VESI", "intraday_vcp")
        served = LOUD.potential_events([doc], NOW, LOUD.FEED_WINDOW_SEC)
        assert bool(served) == (rang is not None)
        if served:
            assert served[0]["at_et"] == rang


@pytest.mark.parametrize("state", ["shadow", "no_target", "failed", "claimed"])
def test_NEGATIVE_a_potential_not_pushed_is_never_served(state):
    assert LOUD.feed(NOW, store=vesi_store(pots=[pot_doc(state=state)], claims=[]), titles=[])["events"] == []


@pytest.mark.parametrize("state", ["shadow", "no_target", "failed", "claimed", "suppressed_first15"])
def test_NEGATIVE_an_aplus_not_pushed_is_never_served(state):
    assert LOUD.feed(NOW, store=vesi_store(pots=[], claims=[claim_doc(state=state)]), titles=[])["events"] == []


def test_NEGATIVE_shadow_refusal_dried_and_cross_records_are_never_served():
    claims = [claim_doc(_id="SHADOW:GG:2026-11-27|VESI|intraday_vcp", state="shadow"),
              claim_doc(_id="GG:2026-11-27|VESI|intraday_vcp#suppressed_first15", state="suppressed_first15"),
              claim_doc(_id="GGD:2026-11-27|VESI|intraday_vcp", state="dried_pushed", kind="gajjala_vol_dried"),
              claim_doc(_id="GGX:2026-11-27|VESI|horizontal_fade", setup="horizontal_fade", state="cross_pushed",
                        kind=GC.POTENTIAL_PUSH_KIND),
              claim_doc(_id="GGX:2026-11-27|VESI|intraday_vcp", state="pushed", kind=GC.POTENTIAL_PUSH_KIND)]
    assert LOUD.feed(NOW, store=vesi_store(pots=[], claims=claims), titles=[])["events"] == []


def test_NEGATIVE_horizontal_fade_and_other_dates_and_stale_events_are_never_served():
    pots = [pot_doc(setup="horizontal_fade"), pot_doc(setup="reversal_squeeze"),
            pot_doc(sym="OLD", at="2026-11-27T21:49:59+00:00")]               # 10 min 1 s before NOW
    claims = [claim_doc(setup="horizontal_fade"), claim_doc(sym="PREV", d="2026-11-26"),
              claim_doc(sym="OLDA", claimed_at="2026-11-27T16:49:59-05:00")]
    assert LOUD.feed(NOW, store=vesi_store(pots=pots, claims=claims), titles=[])["events"] == []


def test_the_window_boundary_is_inclusive():
    pots = [pot_doc(at="2026-11-27T21:50:00+00:00")]                           # exactly 600 s
    claims = [claim_doc(claimed_at="2026-11-27T16:50:00-05:00")]
    assert len(LOUD.feed(NOW, store=vesi_store(pots=pots, claims=claims), titles=[])["events"]) == 2


def test_a_graveyard_doc_still_counts():
    out = LOUD.feed(NOW, store=vesi_store(pots=[pot_doc(graveyard_on=D27)], claims=[]), titles=[])
    assert [e["moment"] for e in out["events"]] == ["potential"]


def test_NEGATIVE_a_tracker_read_fault_is_unreadable_never_ok():
    st = fake_store(**{ST.POTENTIALS: FakeColl([pot_doc()], fail=True), ST.ALERTS: FakeColl([claim_doc()])})
    out = LOUD.feed(NOW, store=st, titles=[])
    assert out["state"] == "unreadable" and out["events"] == []


def test_NEGATIVE_a_claim_read_fault_is_unreadable_never_ok():
    st = fake_store(**{ST.POTENTIALS: FakeColl([pot_doc()]), ST.ALERTS: FakeColl([claim_doc()], fail=True)})
    assert LOUD.feed(NOW, store=st, titles=[])["state"] == "unreadable"


def test_NEGATIVE_feed_off_reads_nothing(monkeypatch):
    monkeypatch.setattr(LOUD, "FEED_ON", False)
    monkeypatch.setattr(LOUD, "read_potentials", lambda *a, **k: pytest.fail("read"))
    assert LOUD.feed(NOW, store=vesi_store()) == {"state": "off", "events": [], "poll_sec": LOUD.POLL_SEC_OUT}


def test_nan_numbers_serve_as_null_and_dump_strictly():
    from growth.api import _scrub
    out = LOUD.feed(NOW, store=vesi_store(pots=[pot_doc(trigger=float("nan"), stop=float("inf"))], claims=[]),
                    titles=[])
    e = out["events"][0]
    assert e["trigger"] is None and e["stop"] is None and e["say"] == ""
    json.dumps(_scrub(out), allow_nan=False)
    json.dumps(out, allow_nan=False)


def test_poll_sec_is_one_in_the_window_and_thirty_out():
    sunday = datetime(2026, 11, 29, 12, 0, tzinfo=ET)
    late = datetime(2026, 11, 30, 21, 0, tzinfo=ET)
    assert LOUD.feed(sunday, store=vesi_store(pots=[], claims=[]), titles=[])["poll_sec"] == LOUD.POLL_SEC_OUT
    assert LOUD.feed(late, store=vesi_store(pots=[], claims=[]), titles=[])["poll_sec"] == LOUD.POLL_SEC_OUT
    assert LOUD.feed(NOW, store=vesi_store(pots=[], claims=[]), titles=[])["poll_sec"] == LOUD.POLL_SEC_IN_WINDOW


def test_the_aplus_bound_is_coarse_and_the_cut_exact():
    calls = []

    class Spy(FakeColl):
        def find(self, q=None, projection=None):
            calls.append((q, projection))
            return super().find(q, projection)
    st = fake_store(**{ST.ALERTS: Spy([claim_doc()])})
    assert LOUD.read_aplus(st, NOW, 600) == [claim_doc()]
    q, proj = calls[0]
    assert q == {"claimed_at": {"$gte": "2026-11-27T16:49:00-05:00"}} and proj == LOUD.FEED_CLAIM_FIELDS
    assert LOUD.read_aplus(None, NOW, 600) is None


# ══ titles ══════════════════════════════════════════════════════════════════════════════════════════════════════════
def test_the_pushed_titles_are_served_verbatim():
    out = LOUD.feed(NOW, store=vesi_store(), titles=ROWS)
    pot, ap = out["events"]
    assert pot["title"] == POT_TITLE_PUSHED and pot["title_src"] == "pushed"
    assert ap["title"] == APLUS_TITLE_PUSHED and ap["title_src"] == "pushed"


def test_an_aplus_title_with_the_broker_flag_is_served_verbatim():
    t = APLUS_TITLE_PUSHED + " · 🚫"
    ev = LOUD.feed(NOW, store=vesi_store(pots=[]), titles=[hist_row(t, GC.PUSH_KIND, 1795816569)])["events"][0]
    assert ev["title"] == t and ev["title_src"] == "pushed"


@pytest.mark.parametrize("row", [
    hist_row(POT_TITLE_PUSHED, GC.POTENTIAL_PUSH_KIND, 1795816270, ticker="VES"),              # another ticker
    hist_row(POT_TITLE_PUSHED, GC.PUSH_KIND, 1795816270),                                      # another kind
    hist_row("⚡ VESI · break · trigger 1.40", GC.POTENTIAL_PUSH_KIND, 1795816270),             # no setup words
    hist_row("🔀 VESI · ➖ Horizontal Fade — 9 over 21", GC.POTENTIAL_PUSH_KIND, 1795816270),
    hist_row(POT_TITLE_PUSHED, GC.POTENTIAL_PUSH_KIND, 1795816260 - 61),                       # before at − 60
    hist_row(POT_TITLE_PUSHED, GC.POTENTIAL_PUSH_KIND, 1795816260 + 601),                      # after at + window
    hist_row(None, GC.POTENTIAL_PUSH_KIND, 1795816270),
    hist_row(POT_TITLE_PUSHED, GC.POTENTIAL_PUSH_KIND, "1795816270"),
])
def test_NEGATIVE_a_non_matching_row_falls_back_to_the_rebuilt_title(row):
    ev = LOUD.feed(NOW, store=vesi_store(claims=[]), titles=[row])["events"][0]
    assert ev["title"] == "🧠 VESI · 🌀 Intraday VCP — trigger armed" and ev["title_src"] == "rebuilt"


def test_the_window_edges_of_a_title_row_match():
    for ts in (1795816260 - 60, 1795816260 + 600):
        ev = LOUD.feed(NOW, store=vesi_store(claims=[]),
                       titles=[hist_row(POT_TITLE_PUSHED, GC.POTENTIAL_PUSH_KIND, ts)])["events"][0]
        assert ev["title_src"] == "pushed"


def test_two_matching_rows_the_earliest_wins():
    rows = [hist_row("🧠 VESI · later · 🌀 Intraday VCP", GC.POTENTIAL_PUSH_KIND, 1795816300),
            hist_row(POT_TITLE_PUSHED, GC.POTENTIAL_PUSH_KIND, 1795816270)]
    assert LOUD.feed(NOW, store=vesi_store(claims=[]), titles=rows)["events"][0]["title"] == POT_TITLE_PUSHED


def test_NEGATIVE_read_titles_empty_or_raising_keeps_state_ok(monkeypatch):
    monkeypatch.setattr(LOUD, "read_titles", lambda since: [])
    out = LOUD.feed(NOW, store=vesi_store())
    assert out["state"] == "ok" and {e["title_src"] for e in out["events"]} == {"rebuilt"}
    from push import history

    def boom(**k):
        raise RuntimeError("history down")
    monkeypatch.undo()
    monkeypatch.setattr(history, "list_recent", boom)
    assert LOUD.read_titles(0) == []
    out = LOUD.feed(NOW, store=vesi_store())
    assert out["state"] == "ok" and {e["title_src"] for e in out["events"]} == {"rebuilt"}


def test_read_titles_is_one_call_with_the_spec_arguments(monkeypatch):
    from push import history
    seen = []
    monkeypatch.setattr(history, "list_recent", lambda **k: seen.append(k) or list(ROWS))
    monkeypatch.setattr(AL, "_owner", lambda: "owner@example.com")
    out = LOUD.feed(NOW, store=vesi_store())
    assert [e["title_src"] for e in out["events"]] == ["pushed", "pushed"]
    assert seen == [{"user_email": "owner@example.com", "kinds": list(LOUD.LOUD_KINDS),
                     "since_ts": 1795816260 - LOUD.TITLE_MATCH_LEAD_SEC, "limit": LOUD.TITLE_ROWS_MAX}]


def test_NEGATIVE_no_events_never_reads_the_history(monkeypatch):
    monkeypatch.setattr(LOUD, "read_titles", lambda since: pytest.fail("history read with no events"))
    assert LOUD.feed(NOW, store=vesi_store(pots=[], claims=[]))["events"] == []


# ══ run_pass integration ════════════════════════════════════════════════════════════════════════════════════════════
def _feed_after(st, now):
    return LOUD.feed(now, store=st, titles=[])["events"]


def test_a_live_aplus_send_is_one_feed_event_and_a_second_pass_still_one(monkeypatch):
    from tests.test_gajjala_alerts import at, one
    st, counts, spy, r = _aplus_pass(monkeypatch)
    now = datetime(2026, 10, 13, 10, 8, tzinfo=ET)
    ev = _feed_after(st, now)
    assert counts["pushed"] == 1 and [e["key"] for e in ev] == ["aplus|GG:2026-10-13|GGA|bull_flag"]
    counts2, _spy2 = one(st, r, now=at(10, 7))
    assert counts2["claimed_before"] == 1 and len(_feed_after(st, now)) == 1


@pytest.mark.parametrize("res", [{"sent": 0, "total_targets": 0}, {"sent": 0, "failed": 1, "total_targets": 1}])
def test_NEGATIVE_an_aplus_that_reached_nobody_is_no_event(monkeypatch, res):
    from tests.test_gajjala_alerts import Spy
    st, counts, *_ = _aplus_pass(monkeypatch, send=Spy(result=res))
    assert counts["pushed"] == 0 and _feed_after(st, datetime(2026, 10, 13, 10, 8, tzinfo=ET)) == []


def test_NEGATIVE_a_raising_aplus_send_is_no_event(monkeypatch):
    from tests.test_gajjala_alerts import Spy
    st, counts, *_ = _aplus_pass(monkeypatch, send=Spy(raise_=RuntimeError("down")))
    assert counts["failed"] == 1 and _feed_after(st, datetime(2026, 10, 13, 10, 8, tzinfo=ET)) == []


def test_NEGATIVE_shadow_mode_aplus_is_no_event(monkeypatch):
    st, counts, *_ = _aplus_pass(monkeypatch, mode="shadow")
    assert counts["shadow"] == 1 and _feed_after(st, datetime(2026, 10, 13, 10, 8, tzinfo=ET)) == []


def test_a_live_potential_send_is_one_feed_event(monkeypatch):
    st, out, *_ = _pot_pass(monkeypatch)
    ev = _feed_after(st, datetime(2026, 10, 13, 10, 8, tzinfo=ET))
    assert out["pushed"] == 1 and [e["key"] for e in ev] == ["pot|2026-10-13|AAA|bull_flag"]
    assert ev[0]["at_et"] == "10:06" and ev[0]["voice"] is True


@pytest.mark.parametrize("ret", [{"sent": 0, "total_targets": 0}, RuntimeError("down")])
def test_NEGATIVE_a_potential_that_reached_nobody_is_no_event(monkeypatch, ret):
    from tests.test_gajjala_potential import Rec
    st, out, *_ = _pot_pass(monkeypatch, send=Rec(ret))
    assert out["pushed"] == 0 and _feed_after(st, datetime(2026, 10, 13, 10, 8, tzinfo=ET)) == []


def test_NEGATIVE_a_non_gg5_shadow_potential_is_no_event():
    doc = pot_doc(state="shadow")
    doc["push"]["result"] = {"would_push": {"title": "x"}}
    assert LOUD.potential_events([doc], NOW, LOUD.FEED_WINDOW_SEC) == []


# ══ the route ═══════════════════════════════════════════════════════════════════════════════════════════════════════
@pytest.fixture
def spies(monkeypatch):
    calls = []
    monkeypatch.setattr(LOUD, "read_potentials", lambda st, iso: calls.append("pot") or [pot_doc()])
    monkeypatch.setattr(LOUD, "read_aplus", lambda st, now, w: calls.append("aplus") or [claim_doc()])
    monkeypatch.setattr(LOUD, "read_titles", lambda since: calls.append("titles") or list(ROWS))
    monkeypatch.setattr(ST, "default", lambda: fake_store())

    class _Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW
    monkeypatch.setattr(LA, "datetime", _Clock)                 # the route's wall clock = the fixture's 17:00 ET
    return calls


def test_the_owner_gets_ok_no_store(monkeypatch, spies):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == "owner@example.com")
    resp = asyncio.run(LA.loud_feed(email="owner@example.com"))
    body = json.loads(resp.body)
    assert body["state"] == "ok" and resp.headers["cache-control"] == "no-store"
    assert spies == ["pot", "aplus", "titles"]
    assert all(tuple(e) == LOUD.EVENT_KEYS for e in body["events"])


@pytest.mark.parametrize("email", ["someone@example.com", "", None, "  "])
def test_NEGATIVE_a_non_owner_gets_exactly_owner_only_and_nothing_is_read(monkeypatch, spies, email):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == "owner@example.com")
    assert asyncio.run(LA.loud_feed(email=email)) == {"state": "owner_only"}
    assert spies == []


def test_NEGATIVE_a_direct_call_with_the_depends_object_is_owner_only(spies):
    assert asyncio.run(LA.loud_feed()) == {"state": "owner_only"} and spies == []


def test_NEGATIVE_a_raising_feed_is_unreadable_never_ok(monkeypatch):
    monkeypatch.setattr(LOUD, "feed", lambda now: (_ for _ in ()).throw(RuntimeError("x")))
    assert LA.build_body() == {"state": "unreadable", "events": [], "poll_sec": LOUD.POLL_SEC_OUT}


def test_the_body_is_built_inside_to_thread_and_the_route_is_mounted():
    src = inspect.getsource(LA.loud_feed)
    assert "asyncio.to_thread(build_body)" in src and src.index("_is_owner") < src.index("to_thread")
    assert [getattr(r, "path", None) for r in LA.router.routes] == [LOUD.FEED_PATH]
    main = (ROOT / "backend" / "main.py").read_text(encoding="utf-8")
    assert "from chart_maps.gajjala.loud_api import router as gajjala_loud_router" in main
    assert "app.include_router(gajjala_loud_router)" in main


def _rec(path, msg_args=True):
    if msg_args:
        return logging.LogRecord("uvicorn.access", logging.INFO, "h.py", 1, '%s - "%s %s HTTP/%s" %d',
                                 ("127.0.0.1:5000", "GET", path, "1.1", 200), None)
    return logging.LogRecord("uvicorn.access", logging.INFO, "h.py", 1, f'127.0.0.1:5000 - "GET {path} HTTP/1.1" 200',
                             None, None)


def test_the_access_filter_drops_only_the_feed_lines():
    f = LA._QuietFeed()
    for fmt in (True, False):
        assert f.filter(_rec(LOUD.FEED_PATH, fmt)) is False
        assert f.filter(_rec(LOUD.FEED_PATH + "?t=1", fmt)) is False
        for keep in ("/chart-maps/gajjala", "/chart-maps/gajjala/loudness", "/chart-maps/gajjala-watch",
                     "/x" + LOUD.FEED_PATH, "/health"):
            assert f.filter(_rec(keep, fmt)) is True, keep


def test_the_access_filter_is_installed_once():
    LA.install_quiet_filter()
    LA.install_quiet_filter()
    lg = logging.getLogger("uvicorn.access")
    assert sum(isinstance(x, LA._QuietFeed) for x in lg.filters) == 1


def test_the_host_and_backend_feed_paths_agree():
    import importlib.util
    spec = importlib.util.spec_from_file_location("loud_alerts_host", ROOT / "ops" / "loud_alerts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.FEED_PATH == LOUD.FEED_PATH


# ══ §3.0 pre-step refix (2026-11-30): the shared constant exists, and sticky() can never block a push ═════════════
def test_attention_setups_is_the_exact_spec_tuple_in_gc_and_not_retyped_in_loud():
    assert GC.ATTENTION_SETUPS == ("bull_flag", "kiss_fly", "intraday_vcp")
    assert set(GC.ATTENTION_SETUPS) <= set(GC.SETUPS)
    assert not hasattr(LOUD, "ATTENTION_SETUPS")                # read through GC, never a local copy
    assert '"bull_flag", "kiss_fly", "intraday_vcp"' not in LOUD_SRC


def test_NEGATIVE_attention_setups_excludes_the_fade_and_squeeze_subs():
    assert "horizontal_fade" not in GC.ATTENTION_SETUPS and "reversal_squeeze" not in GC.ATTENTION_SETUPS


def _boom(*_a, **_k):
    raise AttributeError("module 'chart_maps.gajjala.constants' has no attribute 'ATTENTION_SETUPS'")


def test_NEGATIVE_sticky_never_raises_and_hands_back_the_same_payload(monkeypatch, caplog):
    monkeypatch.setattr(LOUD, "is_loud", _boom)
    p = {"title": "t", "tag": "gg-bull_flag-AAA"}
    before = dict(p)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala.loud"):
        out = LOUD.sticky(p, kind=GC.PUSH_KIND, setup="bull_flag", variant=V.GG5)
    assert out is p and p == before and "requireInteraction" not in p
    assert any("sticky skipped" in r.getMessage() for r in caplog.records)


def test_NEGATIVE_sticky_survives_the_constant_going_missing(monkeypatch):
    monkeypatch.delattr(GC, "ATTENTION_SETUPS")
    p = {"title": "t"}
    assert LOUD.sticky(p, kind=GC.POTENTIAL_PUSH_KIND, setup="kiss_fly", variant=V.GG5) is p


def test_NEGATIVE_a_raising_sticky_check_still_sends_the_aplus_plain(monkeypatch):
    monkeypatch.setattr(LOUD, "is_loud", _boom)
    st, counts, spy, r = _aplus_pass(monkeypatch)
    assert counts["pushed"] == 1 and len(spy.calls) == 1
    assert spy.calls[0][1] == AL.compose(r, "GGA", {}, session=date(2026, 10, 13))
    assert "requireInteraction" not in spy.calls[0][1]


def test_NEGATIVE_a_raising_sticky_check_still_sends_the_potential_plain(monkeypatch):
    monkeypatch.setattr(LOUD, "is_loud", _boom)
    st, out, send, r = _pot_pass(monkeypatch)
    assert out["pushed"] == 1 and len(send.calls) == 1
    (_owner, p), _k = send.calls[0]
    assert "requireInteraction" not in p
