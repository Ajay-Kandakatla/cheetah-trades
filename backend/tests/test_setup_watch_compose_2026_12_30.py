"""🔔 The setup watch — compose.py (spec W1, 2026-12-30): the exact message of every state. The seven events below are the
stored docs behind frontend/src/components/__fixtures__/setup_watch_2026_12_30.json (made-up names and prices); the
view test rebuilds the whole payload from them. NEGATIVES throughout."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.luk import alerts as AL
from chart_maps.luk import constants as LC
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import compose as CO
from chart_maps.setup_watch import constants as WC

ET = ZoneInfo("America/New_York")
DAY = "2026-12-30"
FIXTURE = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "__fixtures__"
                      / "setup_watch_2026_12_30.json").read_text(encoding="utf-8"))
ORH = WC.ORH_SETUP
L_FIRST, L_BREAK = "the first 1-minute candle after the open", "took out the opening range high"
L_WIN, L_CHASE = "inside his candle window (first 60 minutes)", "within 3% of the low of day"
L_STOP = "stop within 5% and half the 20-day ADR"


def clock(hms: str) -> datetime:
    return datetime.fromisoformat(f"{DAY}T{hms}").replace(tzinfo=ET)


def _c(key, label, ok=True):
    return {"key": key, "label": label, "ok": ok, "value": "", "need": ""}


def _broke():
    return [_c("first_candle", L_FIRST), _c("trigger_break", L_BREAK), _c("in_window", L_WIN), _c("no_chase", L_CHASE),
            _c("stop_width", L_STOP)]


def _plan(trigger, stop, risk, r):
    return {"trigger": trigger, "stop": stop, "stop_src": "lod", "risk_pct": risk, "r_usd": r, "lod": stop}


def _luk(sym, state, engine, *, now, at, bar, plan, criteria, facts, quote, lists, frame="1m", family="ORH", setup=ORH):
    return CL.make_event(family, state, sym, setup, session_iso=DAY, now=clock(now), at=clock(at), board="luk",
                         read_src="ring", lists=lists, frame=frame, bar_t=bar and f"{DAY} {bar}", plan=plan,
                         criteria=criteria, facts=facts, quote=quote, engine_state=engine)


def aaa(*, facts=None, at="09:36:21", quote=None, plan=None):
    return _luk("AAA", "confirmed_aplus", "aplus", now="09:36:09", at=at, bar="09:35",
                plan=plan or _plan(41.2, 40.6, 1.4563, 0.6), criteria=_broke(),
                facts={"adr20_pct": 5.1} if facts is None else facts,
                quote=quote or CL.Quote(41.36, clock("09:36:08")), lists={"luk_leader": "09:36", "luk_potent": "09:36"})


def _waiting(sym, trigger, lod, facts, quote, *, now="09:41:09", at="09:41:21", bar="09:40"):
    read = {"state": "forming", "trigger": trigger, "lod": lod,
            "criteria": [_c("first_candle", L_FIRST), _c("trigger_break", L_BREAK, False)]}
    plan = CL.plan_from(trigger, lod)
    return _luk(sym, "forming", "forming", now=now, at=at, bar=bar, plan=dict(plan, stop_src="lod", lod=lod), frame="5m",
                criteria=CL.precheck(read, facts), facts=facts, quote=quote, lists={"luk_potent": now[:5]})


def bbb():
    return _waiting("BBB", 18.40, 18.02, {}, CL.Quote(18.31, clock("09:41:08")))


def ddd():
    return _waiting("DDD", 9.85, 9.60, {"adr20_pct": 8.0}, CL.Quote(9.79, clock("09:41:07")))


def ccc():
    return _luk("CCC", "triggered_earlier", "triggered", now="09:46:09", at="09:46:21", bar="09:33",
                plan=_plan(12.10, 11.90, 1.6529, 0.2), criteria=_broke(), facts={"adr20_pct": 8.0},
                quote=CL.Quote(12.35, clock("09:46:07")), lists={"luk_potent": "09:46"})


def ggb(*, kind="building", quote=None, own=None):
    return CL.make_event("POT", kind, "GGB", "kiss_fly", session_iso=DAY, now=clock("09:46:02"), at=clock("09:46:21"),
                         board="gajjala", read_src="gajjala", lists={"gajjala": "09:46"}, frame="5m",
                         bar_t=f"{DAY} 09:45", plan=CL.plan_from(3.40, 3.28),
                         criteria=[_c("k4", "K4 short pullback"), _c("k5", "K5 uptrend"),
                                   _c("k3_vol", "K3 volume dried up on the pullback", None)],
                         facts=None, quote=quote or CL.Quote(3.31, clock("09:46:05")), engine_state="forming",
                         own_route=own or {"push_state": None, "at_et": None, "held": "building", "first_seen_et": "09:36"})


def eee():
    return CL.member_event("EEE", session_iso=DAY, now=clock("09:46:09"), at=clock("09:46:21"),
                           lists={"luk_leader": "09:46"}, new_on=["luk"], snapshot_at=clock("09:46:09"))


def fff():
    return CL.member_event("FFF", session_iso=DAY, now=clock("09:41:09"), at=clock("09:41:21"),
                           lists={"gajjala": "09:41"}, new_on=["gajjala"], snapshot_at=clock("09:41:02"))


def iii():
    return _luk("III", "expired", "forming", now="10:31:09", at="10:31:21", bar="10:30",
                plan=_plan(7.5, 7.4, 1.3333, 0.1), criteria=_broke()[:1], facts={"adr20_pct": 8.0},
                quote=CL.Quote(7.45, clock("10:31:07")), lists={"luk_potent": "10:31"}, frame="5m")


def luk_pot():
    return _luk("LPB", "forming", "forming", now="10:06:09", at="10:06:21", bar="10:05", frame="5m", family="POT",
                setup="pullback_reversal", plan=_plan(20.0, 19.6, 2.0, 0.4), facts={"adr20_pct": 8.0},
                criteria=[_c("daily_pullback_9", "pulled back to the daily 9 EMA"),
                          _c("trigger_break", "broke the previous bar's high after the low", False)],
                quote=CL.Quote(19.9, clock("10:06:08")), lists={"luk_leader": "10:06"})


SERVED = {"AAA": aaa, "BBB": bbb, "GGB": ggb, "CCC": ccc, "DDD": ddd, "EEE": eee, "FFF": fff}
OTHERS = {"BBB": bbb, "GGB": ggb, "CCC": ccc, "DDD": ddd, "EEE": eee, "FFF": fff, "III": iii, "LPB": luk_pot,
          "ARMED": lambda: ggb(kind="armed")}


def served_draft(sym: str) -> dict:
    return next(r["draft"] for g in FIXTURE["groups"] for r in g["rows"] if r["symbol"] == sym)


# ── the frozen strings ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym", list(SERVED))
def test_each_served_draft_is_exactly_the_fixture(sym):
    out = CO.compose(SERVED[sym]())
    assert {"title": out["title"], "body": out["body"]} == served_draft(sym)


def test_the_confirmed_message_keeps_the_engine_title_tag_link_kind_and_items():
    ev = aaa()
    read = {"setup": ORH, "frame": "1m", "entry_bar_t": ev["bar_t"], "trigger": 41.2, "stop": 40.6, "risk_pct": 1.4563,
            "r_usd": 0.6}
    engine, out = AL.compose(read, "AAA"), CO.compose(ev)
    assert {k: v for k, v in out.items() if k != "body"} == {k: v for k, v in engine.items() if k != "body"}
    assert out["kind"] == LC.LUK_KIND and out["tag"] == "luk-opening_range_high-AAA"
    assert out["items"] == [{"symbol": "AAA", "text": "AAA · Opening range A+ entry · broke 41.20 · stop 40.60 (−1.5%)"}]
    assert out["url"] == "/chart-maps?tab=luk&sub=opening_range_high&focus=AAA"
    assert AL.ENTRY_WORDS[ORH] not in out["body"]                     # the entry clause is left out: the lock screen cuts


def test_the_two_optional_clauses():
    both = CO.compose(aaa(facts={}))["body"]
    assert f"{CL.DAILY_MISSING} · {CO.HALF_ADR} · {GA.UNMEASURED_TAIL}" in both
    adr = CO.compose(aaa(facts={"ema9": 1.0}))["body"]
    assert CO.HALF_ADR in adr and CL.DAILY_MISSING not in adr
    neither = CO.compose(aaa())["body"]
    assert CO.HALF_ADR not in neither and CL.DAILY_MISSING not in neither


def test_NEGATIVE_a_missing_part_is_dropped_with_its_separator():
    body = CO.compose(aaa(quote=CL.Quote(None, None)))["body"]
    assert "last trade" not in body and " ·  · " not in body and "None" not in body
    body = CO.compose(aaa(quote=CL.Quote(41.36, None)))["body"]
    assert "last trade" not in body and "41.36" not in body           # never a price without its time
    ev = dict(aaa(), stop=None, risk_pct=None, r_usd=None, lag_sec=None)
    body = CO.compose(ev)["body"]
    assert "stop" not in body and "R $" not in body and "seen" not in body


def test_the_states_the_fixture_does_not_hold():
    assert CO.compose(iii())["title"] == "III · opening range window over"
    assert CO.compose(iii())["body"] == "never took out 7.50 inside his first 60 minutes · an observation, not an entry"
    out = CO.compose(luk_pot())
    assert out["title"] == "👀 LPB · ↩️ Pullback reversal forming, not A+"
    assert out["body"] == ("trigger 20.00 · stop 19.60 (−2.0%) · still missing: broke the previous bar's high after the low "
                           "· 10:05 candle, seen 81 s after the close · last trade 19.90 at 10:06:08 · an observation, "
                           "not an entry")
    assert CO.compose(ggb(kind="armed"))["title"] == "👀 GGB · 💋 EMA Kiss & Fly armed, not A+"


def test_a_name_new_on_both_boards_says_both():
    ev = CL.member_event("EEE", session_iso=DAY, now=clock("09:46:09"), at=clock("09:46:21"), new_on=["gajjala", "luk"],
                         lists={"luk_leader": "09:46", "luk_potent": "09:46", "gajjala": "09:46"},
                         snapshot_at=clock("09:46:09"))
    assert CO.compose(ev)["title"] == "EEE · new on Luk's list (Leader, Potent) and Gajjala's list"


@pytest.mark.parametrize("name", list(OTHERS))
def test_NEGATIVE_no_other_state_looks_like_an_aplus_entry(name):
    out = CO.compose(OTHERS[name]())
    text = json.dumps(out, ensure_ascii=False)
    assert out["kind"] is None
    assert "🥇" not in text and "🎯" not in text and "A+ entry" not in text and "buy" not in text.lower()
    assert out["body"].endswith(CO.TAIL)


@pytest.mark.parametrize("name", list(SERVED) + ["III", "LPB"])
def test_NEGATIVE_the_word_for_new_bars_is_in_no_message(name):
    out = CO.compose({**SERVED, **OTHERS}[name]())
    assert not re.search(r"\bfresh\b", json.dumps(out), re.I)


@pytest.mark.parametrize("sec,words", [(0, "0 s"), (81, "81 s"), (599, "599 s"), (600, "10 min"), (801, "13 min"),
                                       (7199, "119 min"), (7200, "2 h 00 min"), (7530, "2 h 05 min"), (None, ""),
                                       (-1, ""), ("x", ""), (float("nan"), "")])
def test_age_words(sec, words):
    assert CO.age_words(sec) == words
