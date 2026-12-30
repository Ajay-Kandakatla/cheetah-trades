"""chart_maps/luk/sector_undercuts_view.py + GET /chart-maps/sector-undercuts (spec undercut-tab §3.4 to §3.6, U2,
2026-12-30). One synthetic world in, the frozen fixture out. Fake readers, fake child, fixed clock, sockets refused.
"""
from __future__ import annotations

import asyncio
import copy
import json
import socket
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from chart_maps import api as API
from chart_maps import ema_reads as ER
from chart_maps import golden_cross_tab as GCT
from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from chart_maps.luk import sector_undercuts as SU
from chart_maps.luk import sector_undercuts_view as SV

ET = ZoneInfo("America/New_York")
D0, D1, D2 = "2026-12-30", "2026-12-29", "2026-12-28"
FIX = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "__fixtures__" /
                  "luk_sector_undercuts_2026_12_30.json").read_text(encoding="utf-8"))


def at(hm: str, day: str = D0) -> datetime:
    return datetime.fromisoformat(f"{day}T{hm}:00").replace(tzinfo=ET)


NOW = at("10:11")


@pytest.fixture(autouse=True)
def _offline_and_clean(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a test reached for a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(SV, "_ENTRIES", {})
    monkeypatch.setattr(SV, "_BAD", {})
    monkeypatch.setattr(SV, "_CHILD", {"job": None})
    monkeypatch.setattr(SV, "_STORED", {"memo": None, "job": None, "bad": None})


# ── the world behind the fixture ───────────────────────────────────────────────────────────────────────────────
def ema_read(order, slopes, spread=None, was=None, *, side50="above", basis="daily"):
    if order is None:
        return {"state": "ok", "reason": None, "basis": basis, "order": None, "compression": None, "emas": [], "bars": 40}
    vs = None if spread is None else "narrowing" if spread < was else "widening"
    return {"state": "ok", "reason": None, "basis": basis, "bars": 300,
            "emas": [{"span": n, "slope": w, "side": side50 if n == 50 else "above"} for n, w in zip((9, 21, 50), slopes)],
            "order": {"text": order, "strict": True, "spans": [int(x) for x in order.split(" > ")]},
            "compression": None if spread is None else {"pct": spread, "back_pct": was, "prev_pct": was, "vs_back": vs, "vs_prev": vs}}


R3, UP = ("rising",) * 3, "9 > 21 > 50"
WEEK_UP = ema_read(UP, R3, basis="weekly")


def event(state, day, level, low, known, **k):
    return {"state": state, "undercut_day": day, "level": level, "level_day": known, "low": low, "reclaim_day": None,
            "again_day": None, "failed_day": None, "failed_before": None, "known_day": known, "reclaim_close": None,
            "low_as_of": False, "judged": level, "judged_known": known, **k}


def name(sym, sector, tier, own, close, adr, events=None, near=(), *, reads, rs, industry=None, bands=None, rvol=None, prev=None,
         nxt=None, obs=()):
    events = {**dict.fromkeys(SU.KINDS), **(events or {})}
    return {"symbol": sym, "sector": sector, "tier": tier, "industry": industry, "own_tier": own, "close": close, "adr20": adr,
            "prev_close": prev or close, "daily": {**SU.daily_state(events, list(near)), "events": events, "near": list(near)},
            "next": {**dict.fromkeys(SU.KINDS), "pdl": None, **(nxt or {})}, "reads": dict(zip(("daily", "weekly"), reads)),
            "rs": [{"n": n, "vs_qqq": a, "vs_sector": b} for n, (a, b) in zip((5, 10, 21), rs)], "rvol": rvol, "bands": bands,
            "obs": list(obs)}


def heat(group, tone):
    return {"group": group, "tone": tone, "window": "5d"}


def lid(lo, hi):
    return {"kind": "supply", "lo": lo, "hi": hi, "touches": 3}


HC, CC = ("Healthcare", "lead"), ("Consumer Cyclical", "mediocre")


def rows():
    flat = [(0.0, 0.0)] * 3
    return [
        name("AAAA", *HC, "lead", 42.20, 6.4, {
            "ema21": event("forming", D1, 41.42, 40.87, D2, reclaim_day=D1, reclaim_close=42.20, low_as_of=True),
            "ema9": event("forming", D1, 42.02, 40.87, D2, reclaim_day=D1, reclaim_close=42.20, low_as_of=True)},
            reads=(ema_read(UP, R3, 3.1, 4.4), WEEK_UP), rs=[(3.14, 1.41), (6.02, 2.18), (12.3, 8.0)],
            industry=heat("Biotechnology", "cold"), bands=[lid(45.70, 46.5)], rvol=1.6,
            nxt={"ema21": 41.5, "ema9": 42.06, "pdl": 40.87}),
        name("BBBB", *CC, "lead", 88.63, 6.0, {
            "wema9": event("forming", D2, 88.10, 86.02, "2026-12-24", reclaim_day=D1, reclaim_close=88.63, failed_before=D2)},
            reads=(ema_read("50 > 9 > 21", ("falling", "flat", "rising"), 1.2, 2.0, side50="below"),
                   ema_read(UP, ("flat", "rising", "rising"), basis="weekly")),
            rs=[(-0.4, 0.9), (None, None), (4.0, 3.1)], industry=heat("Specialty Retail", "neutral"), bands=[lid(87.0, 89.10)],
            nxt={"wema9": 88.10}),
        name("CCCC", *HC, "lag", 19.44, 3.0, {
            "ema50": event("failed", D2, 20.10, 19.70, "2026-12-24", reclaim_day=D2, reclaim_close=20.22, failed_day=D1,
                           judged=20.05, judged_known=D2)},
            reads=(ema_read("50 > 21 > 9", ("falling",) * 3, 2.9, 1.8, side50="below"),
                   ema_read("21 > 9 > 50", ("falling", "flat", "rising"), basis="weekly")),
            rs=[(-2.0, -5.5), (-9.1, -7.7), (-6.2, -9.0)], industry=heat("Medical Devices", "cold"), bands=[], rvol=2.2,
            nxt={"ema50": 20.0}, obs=[{"lo": 17.80, "hi": 18.35, "day": "2026-12-03"}]),
        {"symbol": "DDDD", "sector": "Healthcare", "tier": "lead", "stale": f"{ER.STALE} (2026-12-22, expected {D1})"},
        name("EEEE", *HC, "mediocre", 18.40, 5.0, reads=(
            ema_read("21 > 9 > 50", ("flat", "rising", "rising"), 2.0, 1.7), ema_read(None, (), basis="weekly")),
            rs=[(0.2, 1.9), (-0.5, 0.4), (-1.0, 0.7)], rvol=0.9),
        name("FFFF", *CC, "lead", 31.20, 5.0, {
            "ema9": event("forming", D1, 31.00, 30.25, D2, reclaim_day=D1, reclaim_close=31.20, low_as_of=True)},
            reads=(ema_read(UP, R3, 4.0, 3.2), WEEK_UP), rs=[(0.4, 0.8), (1.0, 2.6), (1.1, 3.9)],
            industry=heat("Restaurants", "neutral"), bands=[lid(31.30, 32.0)], rvol=1.1, nxt={"ema9": 31.05}),
        name("GGGG", *HC, "lead", 60.0, 4.0, reads=(ema_read(UP, R3), WEEK_UP), rs=flat, bands=[]),
        name("HHHH", *CC, "mediocre", 70.0, 4.0, {"ema21": {"state": "back_long"}}, reads=(ema_read(UP, R3), WEEK_UP), rs=flat,
             bands=[])]


def sector(nm, etf, tier, tone, etf_tier, ranks, n, slope="rising", since=(None, None)):
    return {"name": nm, "etf": etf, "tier": tier, "heat": tone, "etf_tier": etf_tier, "of": 11, "names_n": n, "used": n,
            "rank_since": since[0], "rel_since": since[1],
            "by_rank": {k: SU.rank_tier(r, 11, 3, 3) for k, r in zip(("5", "10", "21"), ranks)},
            "weekly": ema_read(UP, (slope, "rising", "rising"), basis="weekly"), **dict(zip(("rank_5", "rank_10", "rank_21"), ranks))}


def entry(**k):
    return {"as_of": D1, "scope": "long", "built_at": 0.0,
            "rotation": {"as_of": D1, "built_at": f"{D1}T16:32:05-05:00", "start": "2026-06-01", "sampled": 40, "cut": [3, 3],
                         "benchmark": "RSP"},
            "sectors": [sector("Healthcare", "XLV", "lead", "cold", "lead", (10, 9, 7), 5, since=(1, 13.41)),
                        sector("Consumer Cyclical", "XLY", "mediocre", "neutral", "lead", (4, 8, 8), 3, "flat", since=(4, -0.52)),
                        sector("Industrials", "XLI", "lag", "cold", "mediocre", (9, 5, 4), 1, since=(10, -16.4)),
                        sector("Technology", "XLK", "lag", "cold", "lag", (11, 6, 3), 2, since=(9, -16.1))],
            "counts": {"names": 8, "stale": 1, "no_sector": 1, "tier_unknown": 0, "splits_read": True},
            "qqq": {"ok": True, "reason": None, "order": UP, "side": {"9": "above", "21": "above", "50": "above"}},
            "bands_day": D0, "rows": rows(),
            "elsewhere": {"IIII": ["Industrials", "lag"], "NNNN": [None, None], "TTTT": ["Technology", "lag"],
                          "UUUU": ["Technology", "lag"]}, **k}


def a_plus(sym, day, hm, price, trigger, stop, setup="pullback_reversal"):
    return {"symbol": sym, "date": day, "at_et": hm, "setup": setup, "price_at_alert": price, "trigger": trigger, "stop": stop}


def read_doc(sym, day=D0, *, bar=None, px=None, state="none", stop=None, src="lod", ema9=None):
    stamp = None if bar is None else bar if len(bar) > 5 else f"{day} {bar}"
    return {"symbol": sym, "date": day, "setups": {"pullback_reversal": {"state": state, "stop": stop, "stop_src": src}},
            "facts": {"ema9": ema9}, "tile": {"bars5": [{"t": stamp, "c": px}] if bar else []}}


APLUS = [a_plus("AAAA", D0, "09:41", 41.95, 41.90, 41.35), a_plus("EEEE", D1, "09:52", 18.10, 18.04, 17.80),
         a_plus("MMMM", D0, "09:44", 9.1, 9.0, 8.8), a_plus("TTTT", D1, "10:02", 77.0, 76.9, 75.0)]
READS = [read_doc("AAAA", bar="10:10", px=42.55, state="triggered", stop=41.35, ema9=42.06),
         read_doc("BBBB", bar="09:50", px=87.60), read_doc("FFFF", bar="10:05", px=30.10),
         read_doc("EEEE", D1, bar="16:00", px=18.40, state="triggered", stop=17.80)]


def stored(**k):
    return {"aplus": copy.deepcopy(APLUS), "reads": copy.deepcopy(READS), "events": None, "read_at": {"aplus": NOW, "reads": NOW},
            "fault": None, **k}


QQQ = {"session": {"date": D0}, "rows": {"QQQ": {"m5": {"ok": True, "bar_ms": int(at("10:05").timestamp() * 1000), "vwap": 610.2,
                                                     "closes": [609.0, 611.0]}}}}


def payload(scope="long", *, e=None, s=None, now=NOW, qqq=QQQ, full=False, focus=""):
    return SV.build_payload(scope, full, focus, now=now, entry=e or entry(), stored=s or stored(), qqq=qqq)


def group(out, key):
    return next(g for g in out["groups"] if g["key"] == key)


def syms(out, key):
    return [r["symbol"] for r in group(out, key)["rows"]]


def held(out, key):
    return [r["symbol"] for r in group(out, key)["held_rows"]]


def row(out, sym):
    return next((r for g in out["groups"] for r in g["rows"] if r["symbol"] == sym), None)


def run(coro):
    """The coroutine on a loop of its own. `asyncio.run` would leave the main thread with no event loop (Python 3.9), and
    every later test that asks for one would fail."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.run_until_complete(loop.shutdown_default_executor())
        loop.close()


# ── the frozen fixtures ────────────────────────────────────────────────────────────────────────────────────────
def without_fold(x: dict) -> dict:
    """The fixture freezes the fold's first line; the served fold carries the rest of §3.6's list after it."""
    return {**x, "fold": x["fold"][:1]}


def test_the_world_is_the_frozen_fixture_field_by_field():
    got, want = without_fold(json.loads(json.dumps(payload()))), FIX["ok_long"]
    for g, w in zip(got["groups"], want["groups"]):
        for a, b in zip(g["rows"], w["rows"]):
            assert {k: (a.get(k), b.get(k)) for k in {**a, **b} if a.get(k) != b.get(k)} == {}, b["symbol"]
            assert set(a) == set(b)
    assert {k: (got[k], want[k]) for k in want if got[k] != want[k]} == {} and list(got) == list(want)


def clock(monkeypatch, now):
    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return now
    monkeypatch.setattr(SV, "datetime", Fixed)


def test_the_route_serves_the_fixture(monkeypatch):
    SV._ENTRIES["long"] = {"entry": entry(), "at": NOW.timestamp()}
    monkeypatch.setattr(SV, "stored_reads", lambda *a, **k: stored())
    monkeypatch.setattr(SV, "index_now", lambda: QQQ)
    clock(monkeypatch, NOW)
    got = json.loads(run(API.chart_maps_sector_undercuts(scope="long", full=0, focus="")).body)
    assert without_fold(got) == FIX["ok_long"]
    direct = json.loads(run(API.chart_maps_sector_undercuts()).body)
    assert direct == got, "a direct call passes the Query objects"


def test_warming_and_unavailable_are_the_frozen_ones(monkeypatch):
    monkeypatch.setattr(SV, "cached_or_start", lambda *a, **k: {"state": "warming", "entry": None, "reason": None})
    monkeypatch.setattr(SV, "stored_reads", lambda *a, **k: pytest.fail("no stored read while the list is not there"))
    assert SV.build_payload(now=NOW) == FIX["warming"]
    assert SV.unavailable(SV.FAULT_TEXT, now=NOW) == FIX["unavailable"]
    monkeypatch.setattr(SV, "cached_or_start", lambda *a, **k: {"state": "error", "entry": None, "reason": SV.FAULT_TEXT})
    assert SV.build_payload(now=NOW) == FIX["unavailable"]


def test_the_page_is_told_to_ask_again_when_a_failed_read_may_be_retried():
    """"tried again in a few minutes" is only true if the page asks: the wait is the one that paces the retry itself."""
    for hm in ("10:11", "22:00"):
        assert SV.unavailable(SV.CHILD_TEXT, now=at(hm))["refresh_sec"] == GCT.FAIL_RETRY_SEC > 0
    SV._ENTRIES["long"] = {"entry": entry(as_of=D2), "at": 0.0}
    SV._BAD["long"] = (NOW.timestamp(), D1, SV.CHILD_TEXT)
    out = SV.build_payload(now=NOW, stored=stored())
    assert out["state"] == "ok" and out["refresh_sec"] == GCT.FAIL_RETRY_SEC and "tried again" in out["stale_text"]


def test_off_reads_nothing(monkeypatch):
    monkeypatch.setattr(LC, "LUK_SECTOR_UC_ON", False)
    for fn in ("cached_or_start", "stored_reads", "index_now"):
        monkeypatch.setattr(SV, fn, lambda *a, **k: pytest.fail("off"))
    body = run(API.chart_maps_sector_undercuts(scope="long", full=0, focus="")).body
    assert json.loads(body) == {"state": "off", "title": "Undercut by sector"}


def test_a_raise_is_unavailable_never_a_500(monkeypatch):
    monkeypatch.setattr(SV, "build_payload", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(SV, "index_now", lambda: 1 / 0)
    res = run(API.chart_maps_sector_undercuts(scope="lagging", full=0, focus=""))
    got = json.loads(res.body)
    assert res.status_code == 200 and got["state"] == "unavailable" and got["scope"] == "lagging" and got["fault_text"]


# ── universe, scopes, focus ────────────────────────────────────────────────────────────────────────────────────
def test_leading_first_in_every_group_and_a_weak_mediocre_name_is_held_not_dropped():
    e = entry()
    weak = copy.deepcopy(e["rows"][1])
    weak.update(symbol="WWWW", own_tier="lag", rs=[{"n": n, "vs_qqq": -30.0, "vs_sector": -20.0} for n in (5, 10, 21)])
    late = copy.deepcopy(e["rows"][5])
    late.update(symbol="ZZZZ", sector="Healthcare", tier="lead", own_tier="lag")
    e["rows"] += [weak, late]
    out = payload(e=e)
    assert syms(out, "forming") == ["ZZZZ", "BBBB"], "Leading before Mediocre; a weak Leading name gets no check"
    assert held(out, "forming") == ["WWWW"] and group(out, "forming")["n"] == 2 and group(out, "forming")["held_n"] == 1
    assert group(out, "forming")["held_rows"][0]["gate"] == {"pass": False, "text": (
        "does not pass: 30.0 pts behind QQQ in 21 sessions · 20.0 pts behind its sector in 21 sessions · own tier Lagging")}
    assert out["gate_note"] == (
        "Mediocre sectors: a stock is shown first when its 21-session return is ahead of QQQ's and of its sector's median and it "
        "closed above its own 50 and 150 EMA. 2 of 3 listed pass, 0 not known (shown), 1 do not pass and are behind the button. "
        "This filter is unmeasured.")


def test_the_counts_add_up_and_everything_not_listed_is_said():
    c = payload()["counts"]
    assert c["names"] == c["listed"] + c["quiet"] + c["back_long"] == 8
    e = entry(counts={"names": 8, "stale": 1, "no_sector": 0, "tier_unknown": 3, "splits_read": True})
    assert payload(e=e)["left_out"]["other_text"].endswith("sessions · 3 with a sector tier not known")


def test_the_lagging_scope_has_its_own_title_and_the_link_goes_back():
    e = entry(scope="lagging", rows=[{**r, "tier": "lag", "sector": "Technology"} for r in rows()],
              elsewhere={"AZZZ": ["Healthcare", "lead"]})
    out = payload("lagging", e=e, s=stored(aplus=[a_plus("AZZZ", D1, "09:50", 5.0, 5.0, 4.9)]))
    assert out["title"].startswith("Lagging sectors · research, not the long list") and out["scope"] == "lagging"
    assert out["left_out"]["lagging"] == [] and out["left_out"]["link_sub"] == "undercut" and out["gate_note"] is None
    assert out["head_text"] == "Closes through 12-29 · Lagging sectors · 8 names"
    assert {s["tier"] for s in out["sectors"]} == {"lag"} and out["sort_text"].startswith("The stock's own tier first")
    assert out["outside"] == [{"symbol": "AZZZ", "text": "Luk A+ 12-29 09:50 ET · Healthcare is Leading"}]


def test_an_unknown_scope_is_long():
    assert payload("everything")["scope"] == "long" and payload(None)["scope"] == "long"


def test_focus_puts_the_row_first_and_opens_its_group():
    out = payload(focus="ffff")
    assert syms(out, "failed") == ["FFFF", "CCCC"] and group(out, "failed")["open"] is True
    assert out["focus"] == {"symbol": "FFFF", "text": None}


@pytest.mark.parametrize("sym, text", [
    ("TTTT", "TTTT: Technology is Lagging, so it is not in this list"),
    ("NNNN", "NNNN: no sector on file, so it is not in this list"),
    ("QQQQ", "QQQQ: not a Hot Sectors member, so it is not in this list"),
    ("GGGG", "GGGG: no undercut in the last 5 sessions and not nearing a level, so it is not listed"),
    ("HHHH", "HHHH: back above a level it was already under before the last 5 sessions, so it is not listed")])
def test_focus_on_a_name_that_is_not_listed_says_why(sym, text):
    assert payload(focus=sym)["focus"] == {"symbol": sym, "text": text}
    assert payload(focus="<script>")["focus"] is None


def test_the_cap_and_full(monkeypatch):
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ROWS_SHOWN", 1)
    out = payload()
    assert (group(out, "failed")["n"], group(out, "failed")["more_n"], len(group(out, "failed")["rows"])) == (2, 1, 1)
    assert syms(payload(focus="FFFF"), "failed") == ["FFFF"]
    assert group(payload(full=True), "failed")["more_n"] == 0 and out["counts"]["listed"] == 6


# ── the Mediocre check: a view filter ──────────────────────────────────────────────────────────────────────────
def held_world(**k):
    """The frozen world and three more Mediocre names: WWWW fails, UNKN cannot be read, and VVVV only approaches and fails."""
    e = entry(**k)
    weak, unread, near = (copy.deepcopy(e["rows"][1]) for _ in range(3))
    weak.update(symbol="WWWW", own_tier="lag", rs=[{"n": n, "vs_qqq": -30.0, "vs_sector": 0.0} for n in (5, 10, 21)])
    unread.update(symbol="UNKN", rs=[{"n": n, "vs_qqq": None, "vs_sector": 1.0} for n in (5, 10, 21)])
    near.update(symbol="VVVV", own_tier="mediocre", daily={"state": "approaching", "kind": "ema21", "session": None, "others": [],
                "events": {}, "near": [{"kind": "ema21", "level": 88.0, "dist_pct": 0.7, "known_day": D1}]})
    e["rows"] += [weak, unread, near]
    e["counts"]["names"] += 3
    return e


def everywhere(out) -> tuple:
    return ([r["symbol"] for g in out["groups"] for r in g["rows"]], [r["symbol"] for g in out["groups"] for r in g["held_rows"]])


def test_a_failing_name_is_held_one_not_known_is_shown_and_none_is_lost():
    e = held_world()
    out = payload(e=e, full=True)
    shown, behind = everywhere(out)
    assert sorted(behind) == ["VVVV", "WWWW"] and "UNKN" in syms(out, "forming") and held(out, "approaching") == ["VVVV"]
    assert not set(shown) & set(behind) and len(shown + behind) == len(set(shown + behind))
    assert {r["symbol"] for r in e["rows"]} == set(shown + behind) | {"GGGG", "HHHH"}, "the two quiet ones apart"
    c = out["counts"]
    assert c["listed"] == sum(g["n"] + g["held_n"] for g in out["groups"]) == len(shown + behind)
    assert c["names"] == c["listed"] + c["quiet"] + c["back_long"]
    assert (c["med_pass"], c["med_held"], c["med_unknown"]) == (2, 2, 1)
    assert "2 of 5 listed pass, 1 not known (shown), 2 do not pass" in out["gate_note"]
    cc = next(s for s in out["sectors"] if s["name"] == "Consumer Cyclical")
    assert (cc["listed_n"], cc["held_n"]) == (5, 2)


def test_the_words_of_the_check_name_only_what_failed_or_is_not_known():
    out = payload(e=held_world())
    assert row(out, "UNKN")["gate"] == {"pass": None, "text": "Mediocre check not known: return over QQQ not known"}
    assert row(out, "BBBB")["gate"] == {"pass": True, "text": "passes the Mediocre check"} and row(out, "AAAA")["gate"] is None
    assert group(out, "forming")["held_rows"][0]["gate"]["text"] == (
        "does not pass: 30.0 pts behind QQQ in 21 sessions · level with its sector's median in 21 sessions · own tier Lagging")
    assert group(out, "approaching")["held_rows"][0]["gate"]["text"] == "does not pass: own tier Mediocre"


def test_a_luk_a_plus_and_the_name_asked_for_are_not_held_back():
    for s in (stored(aplus=APLUS + [a_plus("WWWW", D0, "09:50", 88.0, 87.9, 86.0)], reads=READS),
              stored(aplus=APLUS + [a_plus("WWWW", D0, "09:50", 88.0, 87.9, 86.0)],
                     reads=READS + [read_doc("WWWW", state="triggered", stop=86.0)])):
        out = payload(e=held_world(), s=s)
        assert "WWWW" in everywhere(out)[0] and "WWWW" not in everywhere(out)[1] and row(out, "WWWW")["gate"]["pass"] is False
        assert (out["counts"]["med_held"], out["counts"]["listed"]) == (1, 9)
        assert "2 of 5 listed pass" in out["gate_note"] and "Not held back although not passing: 1 (a Luk A+" in out["gate_note"]
    out = payload(e=held_world(), focus="wwww")
    assert syms(out, "forming")[0] == "WWWW" and held(out, "forming") == [] and group(out, "forming")["open"] is True
    assert out["focus"] == {"symbol": "WWWW", "text": None}


@pytest.mark.parametrize("setup, day", [(x, d) for x in LC.SETUPS for d in (D0, D1)])
def test_a_luk_a_plus_of_any_setup_is_not_held_back(setup, day):
    """Critic F1: an opening-range or inside-day A+ was hidden while the page said it was not."""
    base = payload(e=held_world(), s=stored(aplus=[]))
    assert "WWWW" in held(base, "forming") and "VVVV" in held(base, "approaching")
    out = payload(e=held_world(), s=stored(aplus=[a_plus("WWWW", day, "09:40", 88.0, 87.9, 86.0, setup)]))
    assert everywhere(out)[1] == ["VVVV"] and "WWWW" in syms(out, "forming"), "the one without an A+ is still held"
    r = row(out, "WWWW")
    assert r["gate"]["pass"] is False and r["gate"]["text"].startswith("does not pass: ")
    assert group(out, "confirmed")["n"] == 0, "no A+ rule moved: this one has no read of its own, or is of another setup"
    assert (out["counts"]["med_held"], base["counts"]["med_held"]) == (1, 2) and out["counts"]["listed"] == base["counts"]["listed"]
    assert "Not held back although not passing: 1 (a Luk A+" in out["gate_note"]
    if setup != SU.SETUP:
        assert r["aplus"] == [] and r["chips"][0].startswith("Luk A+ ") and " ET" in r["chips"][0]


def test_negative_an_a_plus_of_an_older_session_or_of_another_name_spares_nobody():
    s = stored(aplus=[a_plus("WWWW", D2, "09:40", 88.0, 87.9, 86.0, "opening_range_high"),
                      a_plus("BBBB", D0, "09:40", 88.0, 87.9, 86.0, "opening_range_high")])
    out = payload(e=held_world(), s=s)
    assert held(out, "forming") == ["WWWW"] and "Not held back" not in out["gate_note"]


def test_an_a_plus_that_is_not_held_back_keeps_its_place_past_the_cap(monkeypatch):
    """Critic F4: not held back is not the same as on screen. No row is moved up for it; "Show all" has it."""
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ROWS_SHOWN", 1)
    s = stored(aplus=[a_plus("WWWW", D0, "09:40", 88.0, 87.9, 86.0, "opening_range_high")])
    out, full = payload(e=held_world(), s=s), payload(e=held_world(), s=s, full=True)
    assert "WWWW" not in everywhere(out)[0] + everywhere(out)[1] and group(out, "forming")["more_n"] > 0
    assert syms(full, "forming")[-1] == "WWWW" and "WWWW" not in everywhere(full)[1]
    said = " ".join(out["fold"]) + out["gate_note"]
    assert "a name with a Luk A+ is not held back by this check." in said and "first view" not in said


def test_the_note_says_when_the_a_plus_were_not_read(monkeypatch):
    tail = ", so a name that has one is held back too if it does not pass."
    bad = payload(e=held_world(), s=stored(aplus=None, reads=None, read_at={}, fault="aplus"))
    assert "Luk A+ could not be read" + tail in bad["gate_note"] and held(bad, "forming") == ["WWWW"]
    assert bad["gate_note"].endswith("This filter is unmeasured.")
    assert "Luk A+ not read yet" + tail in payload(e=held_world(), s=stored(aplus=None, reads=None, read_at={}))["gate_note"]
    for s in (stored(aplus=[]), stored(reads=None, fault="reads"), stored(fault="aplus")):          # read, or the older read is held
        assert tail not in payload(e=held_world(), s=s)["gate_note"]
    lagging = payload("lagging", e=held_world(scope="lagging"), s=stored(aplus=None, reads=None, read_at={}, fault="aplus"))
    assert lagging["gate_note"] is None
    monkeypatch.setattr(LC, "LUK_SECTOR_UC_MED_GATE", "off")
    assert tail not in payload(e=held_world(), s=stored(aplus=None, reads=None, read_at={}, fault="aplus"))["gate_note"], "nobody is held"


def test_the_held_rows_have_the_same_cap_and_full_serves_them_all(monkeypatch):
    e = held_world()
    more = copy.deepcopy(e["rows"][-3])
    more.update(symbol="WWWX")
    e["rows"].append(more)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ROWS_SHOWN", 1)
    g = group(payload(e=e), "forming")
    assert (g["held_n"], g["held_more_n"], [r["symbol"] for r in g["held_rows"]]) == (2, 1, ["WWWW"])
    g = group(payload(e=e, full=True), "forming")
    assert (g["held_n"], g["held_more_n"], [r["symbol"] for r in g["held_rows"]]) == (2, 0, ["WWWW", "WWWX"])


def test_off_holds_nobody_and_says_so(monkeypatch):
    monkeypatch.setattr(LC, "LUK_SECTOR_UC_MED_GATE", "off")
    out = payload(e=held_world())
    assert everywhere(out)[1] == [] and "WWWW" in syms(out, "forming") and {g["held_n"] for g in out["groups"]} == {0}
    assert out["gate_note"] == ("Mediocre sectors: every name is listed, after the Leading ones. No strength check is on. Each row "
                                "shows its numbers.")
    assert row(out, "WWWW")["gate"] is None and "No strength check is on for the names" in " ".join(out["fold"])


@pytest.mark.parametrize("which, words", [
    ("rs21_slope50", "its 50 EMA is rising"), ("rs21_stack", "its EMAs are 9 > 21 > 50 with all rising"),
    ("rs5_lead", "its 5-session return is ahead"), ("rs_all_lead", "each of its 5, 10 and 21-session returns is ahead")])
def test_the_note_and_the_fold_follow_the_constant_in_force(monkeypatch, which, words):
    monkeypatch.setattr(LC, "LUK_SECTOR_UC_MED_GATE", which)
    out = payload(e=held_world(), full=True)
    assert words in out["gate_note"] and words in " ".join(out["fold"]) and "WWWW" in everywhere(out)[1]


def test_the_check_never_touches_a_state_or_the_lagging_scope():
    e = held_world(scope="lagging")
    for r in e["rows"]:
        r["tier"] = "lag"
    out = payload("lagging", e=e)
    assert everywhere(out)[1] == [] and out["gate_note"] is None and "Mediocre check" not in " ".join(out["fold"])
    assert [out["counts"][k] for k in ("med_pass", "med_held", "med_unknown")] == [0, 0, 0]
    stale = group(payload(e=held_world()), "stale")
    assert (stale["held_n"], stale["held_rows"], stale["held_more_n"]) == (0, [], 0)


# ── the level line says the side of the state ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("close, level, adr, want", [
    (28.37, 28.4094, 6.0, "12-29 close 0.1% under it"), (28.37, 27.8827, 4.0, "12-29 close 1.7% over it · 0.4 daily ranges"),
    (41.22, 41.2201, 3.0, "12-29 close less than 0.1% under it"), (100.01, 100.0, None, "12-29 close less than 0.1% over it · daily ranges not known"),
    (100.0, 100.0, 3.0, "12-29 close exactly at it"), (0.3, 0.1 + 0.2, 3.0, "12-29 close less than 0.1% under it")])
def test_the_distance_in_words(close, level, adr, want):
    assert SV._dist(close, level, adr, D1) == want


def says_its_state(out) -> int:
    """Every daily row's level line stands on the side of its group; the number of rows checked."""
    n = 0
    for g in out["groups"]:
        for r in g["rows"] + g["held_rows"]:
            t = ((r.get("level") or {}).get("dist_text")) or ""
            assert "+0.0%" not in t and "−0.0%" not in t and " 0.0" not in t, t
            if g["key"] in ("forming", "forming_earlier"):
                assert "over it" in t or "not known" in t, (g["key"], r["symbol"], t)
            elif g["key"] == "undercut":
                assert "under it" in t or "exactly at it" in t or "not known" in t, (g["key"], r["symbol"], t)
            else:
                continue
            n += 1
    return n


def walked(seed) -> dict:
    """An entry of 25 random names read by the real build, one sector."""
    from chart_maps.luk import sector_undercuts_build as SB2
    from tests import test_luk_sector_undercuts_build_2026_12_30 as TB
    e = entry(rows=[], qqq={"ok": False, "reason": "x"})
    for i in range(25):
        r = SB2.read_name(TB.bars(*TB.walk(200, seed * 100 + i)), date(2026, 12, 29))
        r.pop("_returns")
        e["rows"].append({"symbol": f"W{i:03d}", "sector": "Healthcare", "tier": "lead", "industry": None, "bands": None, **r,
                          "rs": [{"n": n, "vs_qqq": None, "vs_sector": None} for n in (5, 10, 21)]})
    return e


BARE = {"aplus": [], "reads": []}


@pytest.mark.parametrize("seed", range(6))
def test_the_level_line_never_contradicts_the_state(seed):
    assert says_its_state(payload(full=True)) and says_its_state(payload(e=held_world(), full=True))
    assert says_its_state(payload(e=walked(seed), s=stored(**BARE), full=True)) > 3


def test_negative_the_old_pairing_planted_back_fails_that_check():
    """The undercut's own older level in the cell, as before 2026-12-30."""
    caught = 0
    for seed in range(6):
        e = walked(seed)
        for r in e["rows"]:
            for ev in r["daily"]["events"].values():
                if ev and ev["state"] != "back_long":
                    ev["judged"] = ev["level"]
        try:
            says_its_state(payload(e=e, s=stored(**BARE), full=True))
        except AssertionError:
            caught += 1
    assert caught


def enov(**k):
    e = entry()
    ev = event("undercut", "2026-12-23", 27.8827, 27.87, "2026-12-22", reclaim_day="2026-12-23", again_day=D1, judged=28.4094,
               judged_known=D2, **k)
    e["rows"] = [name("ENOV", *HC, "lead", 28.37, 6.0, {"ema9": ev}, reads=(None, None), rs=[(0.0, 0.0)] * 3, nxt={"ema9": 28.4015})]
    return e


def test_enov_reads_the_level_it_was_judged_on_and_keeps_the_undercuts_own():
    r = row(payload(e=enov(), s=stored(**BARE)), "ENOV")
    assert r["level"] == {"kind": "ema9", "label": "Daily 9 EMA", "text": "$28.41", "known_text": "from the 12-28 close",
                          "dist_text": "12-29 close 0.1% under it"}
    assert r["undercut_text"] == "12-23, low $27.87 under $27.88"
    assert r["reclaim_text"] == "same day, then back at or under it on 12-29"


def test_a_judged_level_that_is_not_known_is_said_never_guessed():
    e = enov()
    e["rows"][0]["daily"]["events"]["ema9"].update(judged=None, judged_known=None)
    r = row(payload(e=e, s=stored(**BARE)), "ENOV")
    assert (r["level"]["text"], r["level"]["known_text"]) == ("$27.88", "from the 12-22 close")
    assert r["level"]["dist_text"] == "its level for the 12-29 session is not known"
    assert r["undercut_text"] == "12-23, low $27.87 under $27.88"


def test_the_other_levels_head_with_the_judged_price_too():
    ev = event("undercut", D2, 100.0, 98.0, "2026-12-24", judged=101.0, judged_known=D2)
    assert SV._other("ema21", ev) == "Daily 21 EMA $101.00 (undercut at $100.00): undercut 12-28, not back above"
    assert SV._other("ema21", {**ev, "judged": 100.001}) == "Daily 21 EMA $100.00: undercut 12-28, not back above"
    assert SV._other("wema9", {**ev, "judged": None}) == "Weekly 9 EMA (undercut at $100.00): undercut 12-28, not back above"


def test_the_note_says_which_level_todays_price_is_under():
    docs = [read_doc("ENOV", bar="10:05", px=28.0)]
    e = enov()
    assert row(payload(e=e, s=stored(aplus=[], reads=docs)), "ENOV")["last"]["note"] == "under $28.40, its level for today, at 10:05"
    evening = at("22:00", D1)
    assert row(payload(e=e, s=stored(aplus=[], reads=docs), now=evening), "ENOV")["last"]["note"] == (
        "under $28.40, its level for 12-30, at 10:05")
    e["rows"][0]["next"]["ema9"] = 28.4094
    assert row(payload(e=e, s=stored(aplus=[], reads=docs)), "ENOV")["last"]["note"] == "under this level at 10:05"
    docs = [read_doc("ENOV", bar="10:05", px=28.6)]
    assert row(payload(e=e, s=stored(aplus=[], reads=docs)), "ENOV")["last"]["note"] is None


def test_a_quiet_name_with_a_stopped_and_an_unread_a_plus_says_each_once():
    s = stored(aplus=[a_plus("GGGG", D0, "09:50", 60.1, 60.0, 59.0), a_plus("GGGG", D1, "10:00", 60.1, 60.0, 59.0),
                      a_plus("HHHH", D1, "09:40", 70.1, 70.0, 69.0)],
               reads=[read_doc("GGGG", D1, state="stopped", stop=59.0)])
    out = payload(s=s)["outside"]
    assert [o["text"] for o in out] == [
        "Luk A+ 12-30 09:50 ET · whether it was stopped is not known",
        "Luk A+ 12-29 10:00 ET · no undercut in the last 5 sessions and not nearing a level · stopped out, by Luk's own read",
        "Luk A+ 12-29 09:40 ET · whether it was stopped is not known"]
    assert not [o for o in out if "not known" in o["text"] and "stopped out" in o["text"]]


# ── the stored tier against the current rank ───────────────────────────────────────────────────────────────────
def test_the_tier_note_covers_every_stored_sector_and_changes_no_order():
    e = entry()
    e["sectors"][3]["rank_5"], e["sectors"][3]["by_rank"]["5"] = 2, "lead"
    out = payload(e=e)
    assert out["tier_note"] == (
        "Tier and current rank disagree in 2 of 4 sectors. Stored tier since 06-01, then 5-session rank: Healthcare Leading, 10 · "
        "Technology Lagging, 2. The list follows the stored tier. Neither is measured.")
    assert [syms(out, g["key"]) for g in out["groups"]] == [syms(payload(), g["key"]) for g in out["groups"]]
    assert [s["name"] for s in out["sectors"]] == ["Healthcare", "Consumer Cyclical"]


def test_the_tier_note_when_all_agree_and_when_no_rank_is_known():
    e = entry()
    e["sectors"] = e["sectors"][1:]
    out = payload(e=e)
    s = out["sectors"][0]
    assert out["tier_note"] is None and (s["differs"], s["differs_text"], s["differs_rank_text"]) == (False, None, None)
    for x in e["sectors"]:
        x["by_rank"] = {"5": None, "10": None, "21": "lead"}
    out = payload(e=e)
    s = out["sectors"][0]
    assert out["tier_note"] == "5-session ranks not known, so the tiers cannot be compared."
    assert s["rank_tier_text"] == "by rank: 5d not known · 10d not known (ETF) · 21d Leading"
    assert (s["differs"], s["differs_text"], s["differs_rank_text"]) == (None, None, None), "not known is not a disagreement"


def test_the_sectors_own_numbers_and_their_unknown_cases():
    e = entry()
    h, c = payload(e=e)["sectors"]
    assert h["source_text"] == "Hot Sectors: 1 of 11 since 06-01, +13.4 pts over RSP, 5 of 5 names"
    assert c["source_text"] == "Hot Sectors: 4 of 11 since 06-01, −0.5 pts to RSP, 3 of 3 names"
    e["sectors"][0].update(rank_since=None, rel_since=None, used=None)
    assert payload(e=e)["sectors"][0]["source_text"] == (
        "Hot Sectors: place since 06-01 not known, return not known, names used not known")


# ── the A+ ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_an_a_plus_is_still_there_after_the_evening_roll():
    """At 20:05 ET the session is the next one; the A+ of the day that just closed is of `as_of` and stays."""
    e = entry(as_of=D0, rotation={"as_of": D0, "built_at": f"{D0}T16:30:00", "start": "2026-06-01"})
    out = payload(e=e, now=at("20:05"))
    assert SV.sessions_of(at("20:05")) == (date(2026, 12, 31), date(2026, 12, 30))
    assert "AAAA" in syms(out, "confirmed") and row(out, "AAAA")["last"]["at_text"] == "12-30 close"
    assert "EEEE" not in syms(out, "confirmed"), "an A+ of the session before the last completed one is gone"


def test_a_stopped_a_plus_keeps_its_line_and_sets_no_level_state():
    docs = copy.deepcopy(READS)
    docs[0]["setups"]["pullback_reversal"]["state"] = docs[3]["setups"]["pullback_reversal"]["state"] = "stopped"
    out = payload(s=stored(reads=docs))
    assert group(out, "confirmed")["n"] == 0 and "AAAA" in syms(out, "forming") and "EEEE" in syms(out, "failed")
    a, e = row(out, "AAAA"), row(out, "EEEE")
    assert a["aplus"][0]["outcome_text"] == "stopped out, by Luk's own read" and a["aplus"][0]["text"].endswith("own read")
    assert e["fail_text"] == "Luk A+ 12-29 was stopped out, by Luk's own read" and e["level"] is None and e["level_why"]


def test_an_a_plus_of_another_setup_is_only_a_chip():
    out = payload(s=stored(aplus=[a_plus("GGGG", D0, "09:33", 60.1, 60.0, 59.0, "opening_range_high"),
                                  a_plus("BBBB", D0, "09:33", 88.0, 87.9, 86.0, "opening_range_high")]))
    assert group(out, "confirmed")["n"] == 0 and out["outside"] == [] and row(out, "GGGG") is None
    assert row(out, "BBBB")["chips"][0].startswith("Luk A+ ") and row(out, "BBBB")["aplus"] == []


def test_every_a_plus_outside_the_list_is_named_with_its_reason_newest_first():
    e = entry()
    e["elsewhere"]["KKKK"] = ["Odd Sector", None]
    more = [a_plus(s, D1, hm, 5.0, 5.0, 4.0) for s, hm in (("NNNN", "09:35"), ("KKKK", "11:00"), ("DDDD", "10:30"))]
    out = payload(e=e, s=stored(aplus=APLUS + more))["outside"]
    assert [(o["symbol"], o["text"].split(" · ")[1]) for o in out] == [
        ("MMMM", "not a Hot Sectors member"), ("KKKK", "sector tier not known"),
        ("DDDD", "its saved bars are not read or out of date"), ("TTTT", "Technology is Lagging"), ("NNNN", "no sector on file")]


def test_when_luks_reads_cannot_be_read_nothing_is_confirmed_and_the_stop_is_not_known():
    more = APLUS + [a_plus("GGGG", D0, "09:50", 60.1, 60.0, 59.0)]
    for s in (stored(aplus=more, reads=None, read_at={"aplus": NOW}, fault="reads"), stored(aplus=more, reads=[])):
        out = payload(s=s)
        a = row(out, "AAAA")
        assert group(out, "confirmed")["n"] == 0 and "AAAA" in syms(out, "forming") and row(out, "EEEE") is None
        assert a["aplus"][0]["outcome_text"] == "whether it was stopped is not known" and a["aplus"][0]["text"].endswith("is not known")
        assert "no live Luk A+ known" in group(out, "forming")["label"] and "Luk A+ 12-30" not in a["why_text"]
        said = {o["symbol"]: o["text"] for o in out["outside"]}
        assert said["GGGG"] == "Luk A+ 12-30 09:50 ET · whether it was stopped is not known" and "EEEE" in said, "never dropped"


def test_the_low_of_day_is_said_only_when_luks_own_read_says_so():
    docs = copy.deepcopy(READS)
    docs[0]["setups"]["pullback_reversal"]["stop_src"] = "entry_5m"
    docs[3]["setups"]["pullback_reversal"]["stop"] = 17.0       # the read is of another stop
    out = payload(s=stored(reads=docs))
    assert row(out, "AAAA")["aplus"][0]["stop_text"] == "$41.35" and row(out, "EEEE")["aplus"][0]["stop_text"] == "$17.80"


def test_an_unreadable_store_confirms_nothing_and_hides_no_daily_row():
    out = payload(s=stored(aplus=None, reads=None, read_at={}, fault="aplus"))
    assert group(out, "confirmed")["n"] == 0 and {"AAAA", "BBBB", "FFFF"} == set(syms(out, "forming"))
    assert out["today_text"].startswith("Luk A+ could not be read · Luk's 5-minute closes not read · ")
    assert row(payload(s=stored(aplus=None, reads=None, read_at={})), "AAAA")["aplus"] == []
    assert payload(s=stored(aplus=None, reads=None, read_at={}))["today_text"].startswith("Luk A+ not read yet · ")
    old = payload(s=stored(fault="reads", read_at={"aplus": NOW, "reads": at("10:01")}))["today_text"]
    assert old.startswith("Luk A+ read 10:11 ET · Luk's 5-minute closes read 10:01 ET (the newest read failed)")


# ── today's price ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("bar", ["04:05", "09:30", f"{D1} 15:55", "16:05", "2026-12-31 10:00"])
def test_negative_a_bar_outside_todays_regular_session_is_not_a_price_of_today(bar):
    out = payload(s=stored(aplus=[], reads=[read_doc("BBBB", bar=bar, px=50.0)]), now=at("19:00"))
    assert row(out, "BBBB")["last"] == {"text": "$88.63", "at_text": "12-29 close", "age_text": None, "note": None, "live": False}


def test_a_half_day_ends_at_one_o_clock():
    e, now = entry(as_of="2026-12-23"), at("19:00", "2026-12-24")
    docs = [read_doc("BBBB", "2026-12-24", bar="13:05", px=87.0)]
    assert row(payload(e=e, s=stored(reads=docs), now=now), "BBBB")["last"]["at_text"] == "12-23 close"
    docs = [read_doc("BBBB", "2026-12-24", bar="13:00", px=87.0)]
    assert row(payload(e=e, s=stored(reads=docs), now=now), "BBBB")["last"]["text"] == "$87.00"
    # the pass went on after the close: the 13:00 bar still counts, and so does a failure on it
    docs[0]["tile"]["bars5"] = [{"t": f"2026-12-24 {t}", "c": p} for t, p in (("12:55", 88.0), ("13:00", 86.0), ("13:05", 90.0), ("16:05", 91.0))]
    b = row(payload(e=e, s=stored(reads=docs), now=now), "BBBB")
    assert b["last"]["at_text"].startswith("13:00 ET") and "13:00 ET: $86.00" in b["fail_text"]


def test_enough_bars_are_read_to_hold_the_last_regular_one():
    assert SV._bars_kept(date(2026, 12, 30)) == 2 and SV._bars_kept(date(2026, 12, 24)) == 38, "16:05 is the pass's last"


def test_a_price_under_the_level_is_worded_with_its_own_time_never_now():
    last = row(payload(now=at("15:55")), "BBBB")["last"]
    assert last["note"] == "under this level at 09:50" and last["age_text"] == "365 min old"
    assert "now under" not in json.dumps(payload(full=True))


def test_the_first_five_minute_bar_is_used_and_its_age_is_said():
    docs = [read_doc("BBBB", bar="09:35", px=88.5)]
    last = row(payload(s=stored(reads=docs), now=at("09:36")), "BBBB")["last"]
    assert (last["text"], last["at_text"], last["age_text"], last["note"]) == ("$88.50", "09:35 ET, Luk's 5-minute close", None, None)
    limit = at("09:35") + timedelta(seconds=GC.STALE_AFTER_SEC)
    assert row(payload(s=stored(reads=docs), now=limit), "BBBB")["last"]["age_text"] is None
    assert row(payload(s=stored(reads=docs), now=limit + timedelta(minutes=1)), "BBBB")["last"]["age_text"] == "16 min old"


def test_a_price_at_the_undercut_low_fails_it_today_and_moves_no_level():
    docs = [read_doc("BBBB", bar="10:05", px=86.02)]
    b = row(payload(s=stored(reads=docs)), "BBBB")
    before = FIX["ok_long"]["groups"][1]["rows"][0]
    assert b["fail_text"] == "today, by Luk's 5-minute close 10:05 ET: $86.02, at or under the undercut low"
    assert b["level"] == before["level"] and b["undercut_text"] == before["undercut_text"]
    assert b["inval_text"] == "invalidation level $86.02 was traded today" and b["risk_text"] is None and b["rr_text"] is None
    assert b["research"] == {"title": SV.RESEARCH_TITLE, "ob_text": None, "why": "no order block still intact under the price"}


def test_a_confirmed_row_prints_the_failure_beside_it():
    docs = copy.deepcopy(READS)
    docs[0]["tile"]["bars5"][0]["c"] = 40.0
    out = payload(s=stored(reads=docs))
    assert "AAAA" in syms(out, "confirmed") and row(out, "AAAA")["fail_text"].startswith("today, by Luk's")


def test_an_older_list_is_never_read_against_todays_price():
    """The 12-29 list is being read: the held one is of 12-28, its session was 12-29."""
    out = payload(e=entry(as_of=D2))
    assert row(out, "BBBB")["last"]["at_text"] == "12-28 close" and out["as_of"] == D2
    assert out["stale_text"].startswith("This list is of the 12-28 close. The one of 12-29 is being read.")
    assert out["refresh_sec"] == LC.LUK_NEXT_READ_SEC


# ── room, risk, chase, research: each with its unknown case ────────────────────────────────────────────────────
def test_room_risk_ratio_and_chase_unknowns():
    e = entry()
    a, b = e["rows"][0], e["rows"][1]
    a.update(bands=None, adr20=None)
    a["daily"]["events"]["ema21"]["low_as_of"] = False
    b.update(bands=[])
    out = payload(e=e)
    ra, rb = row(out, "AAAA"), row(out, "BBBB")
    assert ra["room"] == {"text": None, "why": "no stored bands for this name"} and ra["rr_text"] is None
    assert ra["risk_text"] == "3.9% away" and ra["level"]["dist_text"] == "12-29 close 1.9% over it · daily ranges not known" and ra["chase_text"] is None
    assert rb["room"]["text"] == "clear above, bands of 12-30" and rb["rr_text"] is None and rb["rvol_text"] is None


def test_the_research_block_is_the_first_one_wholly_under_the_price():
    e = entry()
    e["rows"][2]["obs"] = [{"lo": 19.0, "hi": 19.44, "day": "2026-12-10"}, {"lo": 18.0, "hi": 18.9, "day": "2026-12-08"}]
    c = row(payload(e=e), "CCCC")
    assert c["research"]["ob_text"] == "Order block $18.00 to $18.90 from 12-08, not traded through since"
    assert row(payload(), "AAAA")["research"] is None, "only on failed rows"


def test_undercut_again_approaching_and_earlier_rows():
    e, blank = entry(), {"reads": (None, None), "rs": [(0, 0)] * 3}
    e["rows"][0]["daily"] = name("AAAA", *HC, "lead", 41.0, 5.0, {
        "pwl": event("undercut", "2026-12-23", 41.4, 40.0, "2026-12-18", reclaim_day="2026-12-24", again_day=D1)}, **blank)["daily"]
    e["rows"][5]["daily"] = name("FFFF", *CC, "lead", 31.2, 5.0, near=[
        {"kind": "ema21", "level": 30.9, "dist_pct": 0.97, "known_day": D1},
        {"kind": "ema50", "level": 30.0, "dist_pct": 4.0, "known_day": D1}], **blank)["daily"]
    e["rows"][1]["daily"]["events"]["wema9"].update(reclaim_day=D2)
    e["rows"][1]["daily"]["session"] = D2
    out = payload(e=e, s=stored(aplus=[], reads=[]))
    a, f = row(out, "AAAA"), row(out, "FFFF")
    assert syms(out, "undercut") == ["AAAA"] and a["reclaim_text"] == "12-24, then back at or under it on 12-29"
    assert a["level"]["label"] == "Prior-week low" and a["level"]["known_text"] == "from the week ended 12-18"
    assert "back under 12-29" in a["why_text"]
    assert syms(out, "approaching") == ["FFFF"] and f["inval_text"] == "no invalidation level: not undercut yet"
    assert (f["level"]["text"], f["level"]["known_text"], f["undercut_text"], f["risk_text"]) == (
        "$30.90", "from the 12-29 close", None, None)
    assert f["others"] == ["Daily 50 EMA $30.00: approaching, 12-29 close 4.0% over it · 0.8 daily ranges"]
    assert syms(out, "forming_earlier") == ["BBBB"] and group(out, "forming")["n"] == 0


def test_approaching_is_ordered_by_daily_ranges_away():
    e = entry()

    def near(dist, adr, sym):
        r = copy.deepcopy(e["rows"][0])
        r.update(symbol=sym, adr20=adr, daily={"state": "approaching", "kind": "ema21", "session": None, "others": [],
                 "events": {}, "near": [{"kind": "ema21", "level": 40.0, "dist_pct": dist, "known_day": D1}]})
        return r
    e["rows"] = [near(2.0, 2.0, "PPPP"), near(3.0, 6.0, "RRRR"), near(0.1, None, "SSSS")]
    assert syms(payload(e=e, s=stored(aplus=[], reads=[])), "approaching") == ["RRRR", "PPPP", "SSSS"]


# ── context lines ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_market_line_with_no_five_minute_read():
    tail = " · no 5-minute read for this session"
    for q in (None, {}, {**QQQ, "session": {"date": D1}}, {**QQQ, "rows": {"QQQ": {"m5": {"ok": False}}}}):
        assert payload(qqq=q)["market_text"] == "QQQ 12-29: above its 50 EMA, 9 > 21 > 50" + tail
    out = payload(e=entry(qqq={"ok": False, "reason": f"{ER.STALE} (2026-12-28, expected {D1})"}))
    assert out["market_text"].startswith("QQQ 12-29: not read") and out["stale_text"] == "Saved closes for 12-29 not in yet."


def test_an_old_hot_sectors_scan_and_an_unread_split_list_are_said():
    e = entry(rotation={"as_of": "2026-12-24", "built_at": None, "start": None})
    e["counts"]["splits_read"] = False
    out = payload(e=e)
    assert out["stale_text"] == "Hot Sectors members and tiers are from its 12-24 scan. The split list could not be read."
    assert out["coverage_text"].endswith("scan time not known")


def test_the_refresh_follows_the_luk_window():
    assert payload()["refresh_sec"] == GC.PASS_CADENCE_SEC and payload(now=at("17:30"))["refresh_sec"] is None


def test_the_fold_says_what_it_is():
    fold = payload()["fold"]
    text = " ".join(fold)
    assert fold[0] == FIX["ok_long"]["fold"][0] and "does not need price back above a level" in text
    for words in ("last 5 sessions", "Mediocre is our word", "since 2026-06-01", "40 sampled names", "Ajay's: leaving Lagging",
                  "VWAP here starts"):
        assert words in text, words


# ── the 1-minute reader ────────────────────────────────────────────────────────────────────────────────────────
def minute(sym, kind, stage, hm, level=60.5, inval=None):
    return {"date": D0, "symbol": sym, "kind": kind, "stage": stage, "bar_t": f"{D0} {hm}", "level": level, "level_as_of": D1,
            "inval_level": inval}


def test_the_parent_reader_off_on_empty_on_with_rows_and_off_the_list(monkeypatch):
    assert payload()["today_text"].endswith("1-minute undercut read: not computed yet (reader off)")
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", True)
    assert payload(s=stored(events=[]))["today_text"].endswith("1-minute undercut read: not computed yet")
    evs = [minute("GGGG", "ema21", "breach", "09:41"), minute("GGGG", "ema21", "reclaim_1m", "09:52", inval=59.4)]
    times = {"aplus": NOW, "reads": NOW, "events": NOW}
    out = payload(s=stored(events=evs, reads=READS + [read_doc("GGGG", bar="10:05", px=61.0)], read_at=times))
    g = row(out, "GGGG")
    assert out["today_text"].endswith("1-minute undercuts read 10:11 ET") and "GGGG" in syms(out, "forming")
    assert "on a 1-minute close" in group(out, "forming")["label"]
    assert g["level"]["label"] == "Daily 21 EMA" and g["undercut_text"] == "12-30 09:41 ET, on a 1-minute close"
    assert g["today_steps"] == ["Daily 21 EMA: undercut 09:41 ET", "Daily 21 EMA: 1-min close back above 09:52 ET"]
    assert g["inval_text"] == "invalidation level $59.40 · low of day at the reclaim" and g["risk_text"].startswith("2.6% away")
    gone = payload(s=stored(events=evs, reads=READS + [read_doc("GGGG", bar="09:45", px=61.0)], read_at=times))
    assert row(gone, "GGGG") is None, "read stopped: no state from it"
    f = payload(s=stored(events=[minute("BBBB", "ema21", "breach", "09:41")], read_at=times))
    assert row(f, "BBBB")["chips"] == ["1-minute read stopped 09:50"] and row(f, "BBBB")["today_steps"] == []


def test_the_note_names_the_daily_level_when_a_1_minute_stage_heads_the_row(monkeypatch):
    """Critic F2: the cell showed the 9 EMA of the 1-minute stage and the note the 50 EMA's price, unnamed."""
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", True)
    times = {"aplus": NOW, "reads": NOW, "events": NOW}

    def read(kind, px=28.0, level=26.74):
        return row(payload(e=enov(), s=stored(aplus=[], reads=[read_doc("ENOV", bar="10:05", px=px)], read_at=times,
                                              events=[minute("ENOV", kind, "breach", "09:41", level=level)])), "ENOV")
    r = read("ema21")
    assert (r["level"]["label"], r["level"]["text"]) == ("Daily 21 EMA", "$26.74")
    assert r["last"]["note"] == "under Daily 9 EMA $28.40, its level for today, at 10:05"
    r = read("ema21", level=28.4015)
    assert r["level"]["text"] == "$28.40" and r["last"]["note"] == "under Daily 9 EMA $28.40, its level for today, at 10:05", (
        "an equal price is still another level")
    assert read("ema9", level=28.4015)["last"]["note"] == "under this level at 10:05", "the same level needs no name"
    assert read("ema21", px=28.6)["last"]["note"] is None


# ── the child ──────────────────────────────────────────────────────────────────────────────────────────────────
class Child:
    """A stand-in for subprocess.run."""

    def __init__(self, out=None, code=0, exc=None, gate=None):
        self.calls, self.out, self.code, self.exc, self.gate = [], out, code, exc, gate

    def __call__(self, argv, **k):
        self.calls.append((argv, k))
        if self.gate:
            self.gate.wait(5)
        if self.exc:
            raise self.exc
        out = self.out if self.out is not None else json.dumps(entry(scope=argv[4], as_of=argv[6]))
        return SimpleNamespace(returncode=self.code, stdout=out, stderr="")


def settle():
    job = SV._CHILD["job"]
    if job:
        assert job.done.wait(5)


def test_the_child_is_started_with_this_command_and_its_list_is_held():
    c = Child(gate=threading.Event())
    assert SV.cached_or_start("long", NOW, runner=c) == {"state": "warming", "entry": None, "reason": None}
    c.gate.set()
    settle()
    argv, kw = c.calls[0]
    assert argv == [sys.executable, "-m", "chart_maps.luk.sector_undercuts_build", "--scope", "long", "--as-of", D1]
    assert kw == {"cwd": str(Path(SV.__file__).resolve().parents[2]), "capture_output": True, "text": True,
                  "timeout": LC.LUK_PASS_BUDGET_SEC}
    got = SV.cached_or_start("long", NOW, runner=c)
    assert got["state"] == "ready" and got["entry"]["as_of"] == D1 and len(c.calls) == 1


def test_one_child_for_ten_requests_and_one_at_a_time():
    c = Child(gate=threading.Event())
    assert {SV.cached_or_start("long", NOW, runner=c)["state"] for _ in range(10)} == {"warming"}
    assert SV.cached_or_start("lagging", NOW, runner=c)["state"] == "warming"
    c.gate.set()
    settle()
    assert len(c.calls) == 1
    SV.cached_or_start("lagging", NOW, runner=c)
    settle()
    assert c.calls[1][0][4] == "lagging"


BAD_CHILDREN = {"exit 1": {"code": 1}, "not json": {"out": "not json"}, "nothing": {"out": ""}, "no keys": {"out": "{}"},
                "a list": {"out": "[]"}, "timeout": {"exc": subprocess.TimeoutExpired("x", 1)}, "no process": {"exc": OSError("no")},
                "another day": {"out": json.dumps(entry(as_of=D2))}, "no rows": {"out": json.dumps(entry(rows=[]))}}


@pytest.mark.parametrize("how", BAD_CHILDREN.values(), ids=BAD_CHILDREN)
def test_a_child_that_gives_no_list_is_an_error_and_is_tried_again_after_the_wait(how):
    bad = Child(**how)
    SV.cached_or_start("long", NOW, runner=bad)
    settle()
    assert SV.cached_or_start("long", NOW, runner=bad) == {"state": "error", "entry": None, "reason": SV.CHILD_TEXT}
    later = NOW + timedelta(seconds=GCT.FAIL_RETRY_SEC)
    assert SV.cached_or_start("long", later - timedelta(seconds=1), runner=bad)["state"] == "error" and len(bad.calls) == 1
    good = Child()
    assert SV.cached_or_start("long", later, runner=good)["state"] == "warming"
    settle()
    assert SV.cached_or_start("long", later, runner=good)["state"] == "ready"


def test_the_childs_own_reason_is_served():
    SV.cached_or_start("long", NOW, runner=Child(out=json.dumps({"error": "Hot Sectors has not said which sectors lead."})))
    settle()
    out = SV.build_payload(now=NOW)
    assert out["state"] == "unavailable" and out["fault_text"] == "Hot Sectors has not said which sectors lead."


def test_a_new_session_starts_a_new_child_and_the_old_rows_stay_with_their_date():
    SV.cached_or_start("long", NOW, runner=Child())
    settle()
    evening, broken = at("20:00"), Child(code=1, gate=threading.Event())
    got = SV.cached_or_start("long", evening, runner=broken)
    assert got["state"] == "ready" and got["entry"]["as_of"] == D1 and got["reason"] is None
    broken.gate.set()
    settle()
    assert broken.calls[0][0][-1] == D0 and SV.cached_or_start("long", evening, runner=broken)["reason"] == SV.CHILD_TEXT
    out = SV.build_payload(now=evening, stored=stored())
    assert out["as_of"] == D1 and "could not be built and is tried again" in out["stale_text"]


@pytest.mark.parametrize("change", [{"bands_day": D1}, {"bands_day": None}, {"qqq": {"ok": False, "reason": "x"}},
                                    {"rotation": {"as_of": D2, "built_at": None, "start": None}}])
def test_an_incomplete_list_is_read_once_more_after_the_wait(change):
    c = Child(out=json.dumps(entry(**change)))
    SV.cached_or_start("long", NOW, runner=c)
    settle()
    SV.cached_or_start("long", NOW + timedelta(seconds=GCT.MEMO_TTL_SEC - 1), runner=c)
    assert len(c.calls) == 1
    later = NOW + timedelta(seconds=GCT.MEMO_TTL_SEC)
    assert SV.cached_or_start("long", later, runner=c)["state"] == "ready", "the older one is served meanwhile"
    settle()
    SV.cached_or_start("long", later, runner=c)
    assert len(c.calls) == 2


def test_negative_a_complete_list_is_not_read_again():
    c = Child()
    SV.cached_or_start("long", NOW, runner=c)
    settle()
    SV.cached_or_start("long", at("19:59"), runner=c)
    assert len(c.calls) == 1


# ── the stored reads never hold anybody back ───────────────────────────────────────────────────────────────────
S0, S1 = date(2026, 12, 30), date(2026, 12, 29)


class Finds:
    def __init__(self, **how):
        self.calls, self.how = [], how

    def readers(self):
        def make(part):
            def fn(session, as_of):
                assert (session, as_of) == (S0, S1)
                self.calls.append(part)
                how = self.how.get(part, [])
                how = how() if callable(how) else how
                if isinstance(how, Exception):
                    raise how
                return how
            return fn
        return {p: make(p) for p in ("aplus", "reads", "events")}


def test_a_store_that_raises_is_remembered_and_the_other_finds_are_skipped():
    f = Finds(aplus=LL.LedgerReadError("down"))
    got = SV.stored_reads(S0, S1, NOW, readers=f.readers())
    assert got == {"aplus": None, "reads": None, "events": None, "read_at": {}, "fault": "aplus"} and f.calls == ["aplus"]
    for _ in range(5):
        assert SV.stored_reads(S0, S1, NOW, readers=f.readers())["fault"] == "aplus"
    assert f.calls == ["aplus"], "the second GET makes no find"
    f.how = {}
    later = NOW + timedelta(seconds=GCT.FAIL_RETRY_SEC)
    assert SV.stored_reads(S0, S1, later, readers=f.readers())["aplus"] == [] and f.calls == ["aplus", "aplus", "reads"]


def test_a_find_that_never_returns_costs_one_viewer_the_wait_and_nobody_else(monkeypatch):
    monkeypatch.setattr(SV, "READ_WAIT_SEC", 0.2)
    gate = threading.Event()
    f = Finds(aplus=lambda: [] if gate.wait(10) else RuntimeError("late"))
    t0 = time.monotonic()
    assert SV.stored_reads(S0, S1, NOW, readers=f.readers())["fault"] == "overdue"
    first = time.monotonic() - t0
    assert not SV._LOCK.locked(), "the find runs outside the lock"
    t0 = time.monotonic()
    for _ in range(5):
        assert SV.stored_reads(S0, S1, NOW, readers=f.readers())["fault"] == "overdue"
    assert 0.2 <= first < 2 and time.monotonic() - t0 < 0.1 and f.calls == ["aplus"]
    job = SV._STORED["job"]
    gate.set()
    assert job.done.wait(5)
    assert SV.stored_reads(S0, S1, NOW, readers=f.readers())["fault"] is None, "a late answer is kept"


def test_another_viewer_does_not_wait_while_the_first_read_runs():
    gate = threading.Event()
    f = Finds(aplus=lambda: [] if gate.wait(10) else RuntimeError("late"))
    t = threading.Thread(target=SV.stored_reads, args=(S0, S1, NOW), kwargs={"readers": f.readers()})
    t.start()
    while not f.calls:
        time.sleep(0.005)
    t0 = time.monotonic()
    got = SV.stored_reads(S0, S1, NOW, readers=f.readers())
    assert time.monotonic() - t0 < 0.1 and got["aplus"] is None and got["fault"] is None
    gate.set()
    t.join(5)
    assert f.calls == ["aplus", "reads"]


def test_a_good_read_then_a_fault_serves_the_old_rows_with_their_time():
    f = Finds(aplus=[{"x": 1}], reads=[{"y": 1}])
    SV.stored_reads(S0, S1, NOW, readers=f.readers())
    f.how = {"aplus": [{"x": 2}], "reads": RuntimeError("down")}
    later = NOW + timedelta(seconds=GC.PASS_CADENCE_SEC)
    got = SV.stored_reads(S0, S1, later, readers=f.readers())
    assert got["aplus"] == [{"x": 2}] and got["reads"] == [{"y": 1}] and got["fault"] == "reads"
    assert got["read_at"] == {"aplus": later, "reads": NOW}


def test_ten_gets_inside_the_hold_are_one_set_of_finds_and_never_more_than_three(monkeypatch):
    f = Finds()
    for i in range(10):
        SV.stored_reads(S0, S1, NOW + timedelta(seconds=i * (GC.PASS_CADENCE_SEC - 1) / 9), readers=f.readers())
    assert f.calls == ["aplus", "reads"], "the 1-minute rows are not asked for while the reader is off"
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", True)
    f.calls.clear()
    monkeypatch.setattr(SV, "READERS", tuple(f.readers().items()))
    SV.build_payload("long", True, now=NOW, entry=entry())
    assert f.calls == ["aplus", "reads", "events"]


class OnlyFind:
    """A collection that knows one read; any other call, a write above all, raises."""

    def __init__(self, seen):
        self.seen = seen

    def find(self, q=None, proj=None):
        self.seen.append((q, proj))
        return []

    def __getattr__(self, attr):
        raise AssertionError(f"only find: {attr}")


def test_the_real_readers_are_one_bounded_find_each(monkeypatch):
    from chart_maps.luk import store as LS
    from chart_maps.luk import undercut_store as US
    seen: list = []
    c = OnlyFind(seen)
    monkeypatch.setattr(LS, "default", lambda: LS.LukStore(colls={n: c for n in LS.LOGICAL}))
    monkeypatch.setattr(US, "handle", lambda: c)
    monkeypatch.setattr(LC, "LUK_UNDERCUT_ON", True)
    got = SV.stored_reads(S0, S1, NOW)
    assert got["fault"] is None and len(seen) == 3
    assert seen[0][0]["date"] == {"$in": [D1, D0]} == seen[1][0]["date"] and seen[1][1]["tile.bars5"] == {"$slice": -2}


def test_no_store_at_all_is_a_fault_never_an_empty_day(monkeypatch):
    from chart_maps.luk import store as LS
    monkeypatch.setattr(LS, "default", lambda: LS.LukStore(colls={n: None for n in LS.LOGICAL}))
    assert SV.stored_reads(S0, S1, NOW)["fault"] == "aplus"


def test_the_whole_answer_with_a_dead_store_is_the_daily_list():
    SV._ENTRIES["long"] = {"entry": entry(), "at": NOW.timestamp()}
    SV.stored_reads(S0, S1, NOW, readers=Finds(aplus=RuntimeError("down")).readers())
    out = SV.build_payload(now=NOW)
    assert out["state"] == "ok" and out["counts"]["listed"] == 5 and "Luk A+ could not be read" in out["today_text"]


def test_the_boards_own_answer_under_the_subtab_asks_for_no_live_price(monkeypatch):
    from chart_maps import board as board_mod
    monkeypatch.setattr(board_mod, "_live_snapshot", lambda *a, **k: pytest.fail("a live-price call"))
    res = run(API.chart_maps_luk(sub="playbook", span="", side="", focus="", limit=24, email=None))
    assert res.status_code == 200 and json.loads(res.body)["sub"] == "playbook"
