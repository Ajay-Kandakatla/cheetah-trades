"""🎯 GG's own entry on every 👀 Watch card — the engine (spec ggentry rev 2 §3.1–§3.4, §4.1 be-engine, 2026-12-02).

Ajay 2026-12-02 ~11:50 ET, verbatim: "Like stem for example looks really good  to enter but pull back is what GG rules
say.. Show me GG based entry atleast / So I stay away".

`gajjala_watch/gg_entry.py` turns a Watch name's STORED 🚩 read into chart lines + one row block. Hermetic: a replaced
`gg_entry._store` returning a `GajjalaStore(colls={...})` over the `FakeColl` of tests/test_gajjala_store — no Mongo.

Positive 1–14 and NEGATIVE N1–N21 of §4.1.
"""
from __future__ import annotations

import ast
import copy
import itertools
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as D
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import gg_entry as GE
from chart_maps.gajjala_watch import sections as SN
from chart_maps.gajjala_watch import tags as TG
from tests.test_gajjala_store import FakeColl

SISO = "2026-12-02"
NOW = datetime(2026, 12, 2, 17, 0, tzinfo=timezone.utc)                 # 12:00 ET
FRESH_AT = NOW - timedelta(seconds=60)
OLD_AT = NOW - timedelta(seconds=C.RUNNERS_STALE_SEC + 1)
SRC = Path(GE.__file__)
LOGGER = "chart_maps.gajjala_watch.gg_entry"
K3 = {"key": "k3_vol", "label": "K3 volume dried up in the base", "ok": False}
K3_WORDS = "K3 volume dried up in the base"
BANNED = re.compile(r"\bnan\b|\binf\b|\bNone\b", re.I)
RS, KF, HF, VCP, BF = "reversal_squeeze", "kiss_fly", "horizontal_fade", "intraday_vcp", "bull_flag"


class Rec(FakeColl):
    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail=fail)
        self.finds = []

    def find(self, q=None, projection=None):
        self.finds.append((q, projection))
        return super().find(q, projection)


# ── fixtures ──────────────────────────────────────────────────────────────────────────────────────────────────────
def rd(state, trigger=1.56, stop=1.43, **kw):
    r = {"state": state, "trigger": trigger, "stop": stop, "risk_pct": 8.33, "ready": False, "broke": False,
         "missed": [], "unjudged": [], "reason": None, "criteria": [dict(K3)], "entry_bar_t": None,
         "bars_since_entry": None, "as_of_bar_t": "2026-12-02 11:55", "cycles": None,
         "break_on": "body_close", "break_close": None}
    r.update(kw)
    return r


def mkdoc(setups, sym="STEM", at=FRESH_AT):
    d = {"_id": ST.key(SISO, sym), "symbol": sym, "setups": setups}
    if at is not None:
        d["at"] = at
    return d


def tile(c, session=SISO):
    t = {"frames": {"1m": {"bars": [{"t": "2026-12-02 11:59", "c": c}]}}}
    if session is not None:
        t["session"] = session
    return t


def blk(doc, last, **kw):
    kw.setdefault("now", NOW)
    kw.setdefault("in_window", True)
    return GE.block(doc, tile(last), **kw)


def stem():
    return rd("partial", broke=True, missed=["k3_vol"], risk_pct=8.33, as_of_bar_t="2026-12-02 10:40",
              entry_bar_t="2026-12-02 10:40", break_close=1.65)


def srtm():
    return rd("partial", trigger=0.1882, stop=0.155, risk_pct=17.6, missed=["k3_vol"])


def omh():
    return rd("partial", trigger=5.50, stop=4.65, broke=True, missed=["k3_vol"])


def kiss_ready():
    return rd("forming", trigger=1.84, stop=1.78, ready=True, risk_pct=3.3)


def aplus():
    return rd("aplus", break_close=1.65)


def reto():
    return rd("forming", trigger=9.46, stop=None, reason="running back up — the quiet base has not started",
              risk_pct=None)


def vcp_trig():
    return rd("triggered", trigger=26.29, stop=25.67, bars_since_entry=10, entry_bar_t="2026-12-02 11:30",
              cycles=GC.vcp_list_min_cycles() or 2)


def frozen():
    return rd("partial", broke=True, missed=["k3_vol"], as_of_bar_t="2026-12-02 10:15")


# (name, doc, last, kwargs) — every fixture the coverage / json / purity tests walk
def fixtures():
    tag_d10 = {"setups": [{"setup": VCP, "state": "triggered", "state_label": GT.state_label(vcp_trig(), False)}]}
    return [
        ("stem", mkdoc({RS: stem()}), 1.87, {}),
        ("srtm", mkdoc({RS: srtm()}), 0.1756, {}),
        ("omh", mkdoc({RS: omh()}), 4.36, {}),
        ("kiss_ready", mkdoc({KF: kiss_ready()}), 1.80, {}),
        ("aplus", mkdoc({RS: aplus()}), 1.66, {}),
        ("aplus_no_stop", mkdoc({RS: rd("aplus", stop=None)}), 1.66, {}),
        ("reto", mkdoc({RS: reto()}), 10.49, {}),
        ("vcp", mkdoc({VCP: vcp_trig()}), 26.85, {}),
        ("vcp_d10", mkdoc({VCP: vcp_trig()}), 26.85, {"tags": tag_d10}),
        ("frozen", mkdoc({RS: frozen()}, at=OLD_AT), 1.87, {}),
        ("no_last", mkdoc({RS: stem()}), None, {}),
        ("stem_under", mkdoc({RS: stem()}), 1.50, {}),
        ("two", mkdoc({RS: stem(), KF: kiss_ready()}), 1.87, {}),
        ("three", mkdoc({RS: stem(), KF: rd("partial", trigger=1.9), HF: rd("partial", trigger=2.0)}), 1.87, {}),
    ]


# ── 1–3: the worked examples ──────────────────────────────────────────────────────────────────────────────────────
def test_1_stem_like_row5():
    b = blk(mkdoc({RS: stem()}), 1.87)
    assert b["text"] == ("🎾 broke — not A+ · now 1.87, +19.9% over GG's trigger 1.56 · missed: K3 volume dried up "
                         "in the base · wait for his pull back")
    assert (b["state"], b["tone"], b["side"]) == ("broke", "warn", "over")
    assert b["title"] == b["text"]
    assert b["lines"] == [
        {"price": 1.56, "label": "🎾 GG trigger 1.56", "tone": "gg_level", "text": "1.56", "src": "gg",
         "setup": RS, "kind": "trigger"},
        {"price": 1.43, "label": "🎾 stop 1.43", "tone": "stop", "text": "1.43", "src": "gg",
         "setup": RS, "kind": "stop"}]
    assert set(b) == set(GE.ROW_KEYS) | {"lines"}


@pytest.mark.parametrize("trig,stop,last,want_side", [(1.56, 1.43, 1.87, "over"), (0.1882, 0.155, 0.1756, "under"),
                                                       (5.50, 4.65, 5.80, "over"), (2.00, 1.80, 1.90, "under")])
def test_2_pct_equals_chase_text(trig, stop, last, want_side):
    b = blk(mkdoc({RS: rd("partial", trigger=trig, stop=stop)}), last)
    assert b["side"] == want_side
    tok = re.search(r"[+-]\d+\.\d%", AL.chase_text(trig, stop, last)).group(0)
    assert (b["pct_text"] if want_side == "over" else "-" + b["pct_text"]) == tok


def _hd(read, tag=None):
    return GE.split_words(GE.state_words(read, tag))


def test_3_worked_examples_literal_and_rebuilt():
    S = GE.SEP
    # row 5 STEM
    r = stem()
    H, Dd = _hd(r)
    want = "🎾 broke — not A+ · now 1.87, +19.9% over GG's trigger 1.56 · missed: K3 volume dried up in the base · wait for his pull back"
    rebuilt = (f"🎾 {H}{S}now {GT._px(1.87)}, {GT._pct((1.87 / 1.56 - 1) * 100)} over GG's trigger {GT._px(1.56)}"
               f"{S}{Dd}{S}wait for his pull back")
    assert blk(mkdoc({RS: r}), 1.87)["text"] == want == rebuilt
    # row 6 SRTM
    r = srtm()
    H, Dd = _hd(r)
    want = "🎾 partial · now 0.1756, 6.7% under GG's trigger 0.1882 · missed: K3 volume dried up in the base"
    rebuilt = (f"🎾 {H}{S}now {GT._px(0.1756)}, {GT._pct(abs((0.1756 / 0.1882 - 1) * 100), signed=False)} under "
               f"GG's trigger {GT._px(0.1882)}{S}{Dd}")
    b = blk(mkdoc({RS: r}), 0.1756)
    assert b["text"] == want == rebuilt and b["state"] == "partial" and b["tone"] == "plain"
    # row 3 OMH
    r = omh()
    H, Dd = _hd(r)
    want = "🎾 now 4.36 · under GG's stop 4.65 · broke — not A+ · missed: K3 volume dried up in the base"
    assert blk(mkdoc({RS: r}), 4.36)["text"] == want == f"🎾 now {GT._px(4.36)} · under GG's stop {GT._px(4.65)}{S}{H}{S}{Dd}"
    # row 4 💋 forming ready stamped
    r = kiss_ready()
    want = "💋 forming — ready: the next bar that closes above 1.84 · now 1.80, 2.2% under GG's pull-back entry 1.84"
    rebuilt = (f"💋 {BR.word('state_ready', trigger=GT._px(1.84))}{S}now {GT._px(1.80)}, "
               f"{GT._pct(abs((1.80 / 1.84 - 1) * 100), signed=False)} under GG's pull-back entry {GT._px(1.84)}")
    b = blk(mkdoc({KF: r}), 1.80)
    assert b["text"] == want == rebuilt and (b["state"], b["tone"]) == ("entry", "entry")
    # row 4 🎾 A+ stamped
    r = aplus()
    want = "🎾 A+ — every rule met, the entry bar closed 1.65 above the trigger 1.56 · now 1.66, +6.4% over GG's entry 1.56"
    rebuilt = (f"🎾 {BR.word('state_aplus', close=GT._px(1.65), trigger=GT._px(1.56))}{S}now {GT._px(1.66)}, "
               f"{GT._pct((1.66 / 1.56 - 1) * 100)} over GG's entry {GT._px(1.56)}")
    assert blk(mkdoc({RS: r}), 1.66)["text"] == want == rebuilt
    # row 6 forming not ready, no stop, stamped
    r = reto()
    want = ("🎾 forming — running back up — the quiet base has not started · now 10.49, +10.9% over GG's trigger 9.46 "
            "· no bar has closed above its trigger")
    rebuilt = (f"🎾 {GT.state_label(r)[:-len(S + GT.UNMEASURED)]}{S}now {GT._px(10.49)}, "
               f"{GT._pct((10.49 / 9.46 - 1) * 100)} over GG's trigger {GT._px(9.46)}{S}{BR.word('hint_no_break')}")
    b = blk(mkdoc({RS: r}), 10.49)
    assert b["text"] == want == rebuilt and b["state"] == "forming"
    # row 6 🌀 triggered, ring unknown and ring proven absent
    r = vcp_trig()
    want = "🌀 triggered 10 bars ago — A+ on the 11:30 bar · now 26.85, +2.1% over GG's trigger 26.29"
    tail = f"{S}now {GT._px(26.85)}, {GT._pct((26.85 / 26.29 - 1) * 100)} over GG's trigger {GT._px(26.29)}"
    assert blk(mkdoc({VCP: r}), 26.85)["text"] == want == "🌀 " + GT.state_label(r)[:-len(S + GT.UNMEASURED)] + tail
    tag = {"setups": [{"setup": VCP, "state": "triggered", "state_label": GT.state_label(r, False)}]}
    want = "🌀 triggered 10 bars ago — broke on the 11:30 bar, no alert rang · now 26.85, +2.1% over GG's trigger 26.29"
    b = blk(mkdoc({VCP: r}), 26.85, tags=tag)
    assert b["text"] == want == "🌀 " + GT.state_label(r, False)[:-len(S + GT.UNMEASURED)] + tail
    assert b["state"] == "triggered"
    # row 1 frozen
    r = frozen()
    want = "⚠️ 🎾 GG's last read 10:15 · trigger 1.56 · stop 1.43 · risk 8.3%"
    b = blk(mkdoc({RS: r}, at=OLD_AT), 1.87)
    assert b["text"] == want == "⚠️ 🎾 GG's last read 10:15 · " + GT.plan_text(r)
    assert (b["state"], b["tone"], b["stale"]) == ("read_only", "stale", True)


# ── 4: the state words are the engine's ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("read", [stem(), srtm(), omh(), kiss_ready(), aplus(), reto(), vcp_trig(), frozen(),
                                  rd("partial", unjudged=["k1"], missed=["k3_vol"])])
def test_4_state_words_are_the_engines(read):
    assert GE.state_words(read) + GE.SEP + GT.UNMEASURED == GT.state_label(read)
    tag = {"setup": "x", "state": read["state"], "state_label": "served words · more · " + GT.UNMEASURED}
    assert GE.state_words(read, tag) == "served words · more"


@pytest.mark.parametrize("body", ["", "partial", "broke — not A+ · missed: K3", "a · b · c · d"])
def test_4_split_words_lossless(body):
    h, d = GE.split_words(body)
    assert h + (GE.SEP + d if d else "") == body
    assert GE.SEP not in h


# ── 5–7: entry look, pull-back ────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("state,ready,stop", list(itertools.product(
    ("aplus", "triggered", "forming", "partial"), (True, False), (1.43, None, 2.0))))
def test_5_entry_look_is_the_engines_entry_plan(state, ready, stop):
    r = rd(state, stop=stop, ready=ready, bars_since_entry=2, entry_bar_t="2026-12-02 11:30")
    last = 2.5                                                          # never under any of these stops
    assert GE.entry_look(r, last, True) is GT.is_entry_plan(r)
    b = blk(mkdoc({RS: r}), last)
    trig = [ln for ln in b["lines"] if ln["kind"] == "trigger"][0]
    if GT.is_entry_plan(r):
        assert trig["tone"] == GE.TONE_ENTRY and " GG entry " in trig["label"] and b["state"] == "entry"
    else:
        assert trig["tone"] == GE.TONE_LEVEL and " GG trigger " in trig["label"] and b["state"] != "entry"


def test_6_kiss_pullback_looks():
    b = blk(mkdoc({KF: kiss_ready()}), 1.80)
    assert b["lines"][0]["label"] == "💋 GG pull-back 1.84" and b["lines"][0]["tone"] == "gg_enter"
    assert b["items"][0]["pullback"] is True and "GG's pull-back entry 1.84" in b["text"]
    b = blk(mkdoc({KF: rd("forming", trigger=1.84, stop=1.78, ready=False, reason="not long enough yet")}), 1.80)
    assert b["lines"][0]["label"] == "💋 GG trigger 1.84" and b["lines"][0]["tone"] == "gg_level"
    assert b["items"][0]["pullback"] is False
    b = blk(mkdoc({KF: rd("aplus", trigger=1.84, stop=1.78, break_close=1.86)}), 1.90)
    assert b["lines"][0]["label"] == "💋 GG entry 1.84" and b["items"][0]["pullback"] is False


def test_7_row5_tail_names_the_drawn_pullback():
    b = blk(mkdoc({RS: stem(), KF: kiss_ready()}), 1.87)
    assert b["items"][1]["pullback"] is True and b["items"][1]["drawn"] is True
    assert b["text"].endswith(" · his pull-back entry 💋 1.84")
    assert "wait for his pull back" not in b["text"]


# ── 8–10: order, lines ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("carded", [c for n in range(1, len(GC.SETUPS) + 1) for c in itertools.combinations(GC.SETUPS, n)])
def test_8_seated_equals_setup_block(carded):
    doc = mkdoc({s: rd("partial", cycles=GC.vcp_list_min_cycles() or 2) for s in carded})
    want = SN.setup_block({"tags": {"setups": [{"setup": s, "state_label": "x"} for s in TG.carded_setups(doc)]}},
                          None)["setup"]
    assert GE.seated(doc) == want
    assert GE.picks(doc)[0][0] == want


def test_8_reversal_lines_first():
    b = blk(mkdoc({KF: kiss_ready(), RS: stem()}), 1.87)
    assert [ln["setup"] for ln in b["lines"]][:2] == [RS, RS]


def test_9_order():
    doc = mkdoc({BF: rd("partial"), KF: rd("forming"), HF: rd("triggered", bars_since_entry=1), RS: rd("partial")})
    assert [s for s, _ in GE.picks(doc)] == [RS, KF, HF, BF]
    doc = mkdoc({BF: rd("partial"), HF: rd("partial"), KF: rd("aplus")})
    assert [s for s, _ in GE.picks(doc)] == [BF, KF, HF]


@pytest.mark.parametrize("read", [stem(), srtm(), kiss_ready(), rd("partial", trigger=3.605, stop=3.4),
                                  rd("partial", trigger=0.31012, stop=0.29)])
def test_10_lines_are_tile_lines(read):
    b = blk(mkdoc({RS: read}), 1.0)
    src = GT._tile_lines(read)
    assert [(ln["price"], ln["text"]) for ln in b["lines"]] == [(s["price"], s["text"]) for s in src]
    assert b["items"][0]["plan"] == GT.plan_text(read)


# ── 11: the note ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_11_rules_line():
    quote = GC.MY_A5_TEXT.split("GG: ", 1)[1]
    assert quote in GC.MY_A5_TEXT
    n = GE.rules_line(False)
    assert quote in n and GT._mins(GT._cad()) in n and GT.UNMEASURED in n
    rest = n.replace(quote, "").lower()
    assert "close" not in rest and "candle" not in rest
    assert BR.rules_line() not in n
    assert BR.rules_line() in GE.rules_line(True)
    stamped = blk(mkdoc({RS: stem()}), 1.87)
    assert stamped["note"] == GE.rules_line(True)
    un = stem()
    un.pop("break_on")
    assert blk(mkdoc({RS: un}), 1.87)["note"] == GE.rules_line(False)
    # a stamped read past the cap does not stamp the note
    third = rd("partial", trigger=2.0)
    first, second = rd("partial", trigger=1.9), rd("partial", trigger=1.95)
    first.pop("break_on"); second.pop("break_on")
    assert blk(mkdoc({RS: first, KF: second, HF: third}), 1.87)["note"] == GE.rules_line(False)
    for v in GE.WORDS.values():
        assert not re.search(r"\d", v), v


# ── 12: coverage ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_12_states_and_tones_reached():
    assert set(GE.PULLBACK_SETUPS) <= set(GC.SETUPS)
    allowed = set(GE.OWN_STATES) | (set(GT.TILE_STATES) - set(GE.SKIP_STATES))
    states, tones = set(), set()
    for _, doc, last, kw in fixtures():
        b = blk(doc, last, **kw)
        states.add(b["state"])
        tones.add(b["tone"])
    assert states <= allowed
    assert states == allowed
    assert tones == set(GE.TONES)
    assert GT.plan_text(stem()).count(GE.SEP) == 2


# ── 13: ONE find, never through the tags module's store ──────────────────────────────────────────────────────────
def test_13_one_find(monkeypatch):
    docs = [mkdoc({RS: stem()}, sym=s) for s in ("STEM", "SRTM")]
    rec = Rec(docs)
    monkeypatch.setattr(GE, "_store", lambda: ST.GajjalaStore(colls={ST.READS: rec}))
    out = GE.section(["STEM", "SRTM", "NONE"], {s: tile(1.87) for s in ("STEM", "SRTM", "NONE")}, SISO, NOW, True)
    assert set(out) == {"STEM", "SRTM"}
    assert len(rec.finds) == 1
    q, proj = rec.finds[0]
    assert q == {"_id": {"$in": [ST.key(SISO, s) for s in ("STEM", "SRTM", "NONE")]}}
    assert proj == GE.READ_FIELDS
    assert not any(k == "tile" or k.startswith("tile.") for k in proj)


def test_13_never_the_tags_store(monkeypatch):
    rec = Rec([mkdoc({RS: stem()})])
    monkeypatch.setattr(TG, "_store", lambda: ST.GajjalaStore(colls={ST.READS: rec}))
    GE.section(["STEM"], {"STEM": tile(1.87)}, SISO, NOW, True)
    assert rec.finds == []


# ── 14: ctx ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_14_ctx_on_later_picks_only():
    b = blk(mkdoc({RS: stem(), KF: kiss_ready()}), 1.87)
    first = [ln for ln in b["lines"] if ln["setup"] == RS]
    second = [ln for ln in b["lines"] if ln["setup"] == KF]
    assert first and second
    assert all("ctx" not in ln for ln in first)
    assert all(ln["ctx"] is True for ln in second)


# ── NEGATIVES ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_N1_invalid_none_stopped_skipped():
    for st in ("invalid", "none", "stopped"):
        assert blk(mkdoc({RS: rd(st)}), 1.87) is None
    b = blk(mkdoc({RS: rd("stopped"), KF: rd("invalid"), HF: srtm()}), 1.87)
    assert [it["setup"] for it in b["items"]] == [HF]
    assert {ln["setup"] for ln in b["lines"]} == {HF}


@pytest.mark.parametrize("trig", [None, 0, -1.5, float("nan"), float("inf"), "abc", True, False])
def test_N2_bad_trigger_not_eligible(trig):
    r = rd("partial", trigger=trig)
    assert GE.eligible(r) is False
    assert blk(mkdoc({RS: r}), 1.87) is None
    b = blk(mkdoc({RS: r, KF: srtm()}), 1.87)
    assert [it["setup"] for it in b["items"]] == [KF]


@pytest.mark.parametrize("stop", [None, float("nan"), float("inf"), "abc"])
def test_N3a_missing_stop(stop):
    r = rd("partial", stop=stop)
    b = blk(mkdoc({RS: r}), 0.5)
    assert [ln["kind"] for ln in b["lines"]] == ["trigger"]
    it = b["items"][0]
    assert it["stop"] is None and it["stop_text"] is None
    assert "stop" not in it["plan"]
    assert GE.under_stop(r, 0.5) is False and b["state"] != "under_stop"


@pytest.mark.parametrize("stop", [0, -1.0, True])
def test_N3b_zero_negative_bool_stop(stop):
    r = rd("partial", stop=stop)
    b = blk(mkdoc({RS: r}), 0.5)
    assert [ln["kind"] for ln in b["lines"]] == ["trigger"]
    it = b["items"][0]
    assert it["stop"] is None and it["stop_text"] is None
    assert it["plan"] == GT.plan_text(r)
    assert GE.under_stop(r, 0.5) is False and GE.under_stop(r, 1e-9) is False and b["state"] != "under_stop"


@pytest.mark.parametrize("stop", [1.5, 1.6])
def test_N4_no_risk_read_served_as_stored(stop):
    r = rd("forming", trigger=1.5, stop=stop, ready=True)
    b = blk(mkdoc({RS: r}), 1.7)
    assert [(ln["price"], ln["kind"]) for ln in b["lines"]] == [(1.5, "trigger"), (stop, "stop")]
    assert b["lines"][0]["tone"] == "gg_level" and " GG trigger " in b["lines"][0]["label"]
    assert b["state"] != "entry"


def test_N5_cap(monkeypatch):
    doc = mkdoc({RS: stem(), KF: rd("partial", trigger=1.9), HF: rd("partial", trigger=2.0)})
    b = blk(doc, 1.87)
    assert len(b["lines"]) <= 2 * GE.MAX_PAIRS
    assert [it["drawn"] for it in b["items"]] == [True, True, False]
    assert HF not in {ln["setup"] for ln in b["lines"]}
    assert b["rows"][2].endswith(" · not on the chart") and not b["rows"][0].endswith("not on the chart")
    monkeypatch.setattr(GE, "MAX_PAIRS", 1)
    b = blk(doc, 1.87)
    assert len(b["lines"]) == 2 and {ln["setup"] for ln in b["lines"]} == {RS}


def test_N6_vcp_under_count_not_carded(monkeypatch):
    monkeypatch.setattr(GC, "VCP_LIST_FROM_K4", True)
    r = rd("partial", cycles=GC.K4_VCP_MIN_CYCLES - 1)
    assert blk(mkdoc({VCP: r}), 1.87) is None


@pytest.mark.parametrize("doc", [None, {}, {"setups": "x"}, {"setups": {RS: "x"}}, {"setups": {RS: None}}, "doc"])
def test_N7_bad_doc(doc):
    assert GE.block(doc, tile(1.87), now=NOW, in_window=True) is None


def test_N8_tile_and_session():
    doc = mkdoc({RS: stem()})
    assert GE.block(doc, None, now=NOW, in_window=True) is None
    assert GE.block(doc, "tile", now=NOW, in_window=True) is None
    assert GE.block(doc, tile(1.87, session=None), now=NOW, in_window=True) is not None
    assert GE.block(doc, tile(1.87, session="2026-11-30"), now=NOW, in_window=True) is not None


@pytest.mark.parametrize("t", [{}, {"frames": {}}, {"frames": {"1m": {"bars": []}}}, tile(float("nan")), tile(0),
                               tile(True), tile("1.9")])
def test_N9_no_last(t):
    b = GE.block(mkdoc({RS: stem()}), t, now=NOW, in_window=True)
    assert b["state"] == "read_only" and b["tone"] == "plain"
    assert len(b["lines"]) == 2
    assert b["last"] is None and b["last_text"] is None and b["pct_text"] is None and b["side"] is None
    for bad in ("nan", "inf", "None", "now —", "stop —", "trigger —", "entry —"):
        assert bad not in b["text"]
    assert b["text"] == "🎾 broke — not A+ · " + GT.plan_text(stem()) + " · missed: " + K3_WORDS


def test_N10_tile_stale():
    b = blk(mkdoc({RS: stem()}), 1.87, tile_stale=True)
    assert (b["state"], b["tone"]) == ("read_only", "plain")
    assert "now" not in b["text"] and " over " not in b["text"] and " under " not in b["text"]
    out = GE.blocks(["STEM"], {"STEM": tile(1.87)}, SISO, NOW, True, frozenset({"STEM"}),
                    st=ST.GajjalaStore(colls={ST.READS: FakeColl([mkdoc({RS: stem()})])}))
    assert out["STEM"]["state"] == "read_only"


def test_N10b_tile_stale_never_draws_an_entry_line():
    """Refix 2026-12-02: a forming-and-ready 💋 read on a stale tile (status over_budget) — the face is read_only /
    plain with no 'now', so the line is a grey 'GG trigger', never a green 'GG pull-back' / 'GG entry'."""
    live = blk(mkdoc({KF: kiss_ready()}), 1.80)
    assert live["lines"][0]["tone"] == GE.TONE_ENTRY and live["state"] == "entry"
    b = blk(mkdoc({KF: kiss_ready()}), 1.80, tile_stale=True)
    assert (b["state"], b["tone"]) == ("read_only", "plain")
    trig = [ln for ln in b["lines"] if ln["kind"] == "trigger"]
    assert [ln["tone"] for ln in trig] == [GE.TONE_LEVEL] and trig[0]["label"] == "💋 GG trigger 1.84"
    assert b["items"][0]["entry"] is False and b["items"][0]["pullback"] is False
    assert not any(ln["tone"] == GE.TONE_ENTRY for ln in b["lines"])
    assert "now" not in b["text"] and "GG's pull-back entry" not in b["text"] and "GG's entry" not in b["text"]
    b = blk(mkdoc({RS: aplus(), KF: kiss_ready()}), 1.80, tile_stale=True)
    assert not any(ln["tone"] == GE.TONE_ENTRY for ln in b["lines"])
    assert all(it["entry"] is False for it in b["items"])
    out = GE.blocks(["STEM"], {"STEM": tile(1.80)}, SISO, NOW, True, frozenset({"STEM"}),
                    st=ST.GajjalaStore(colls={ST.READS: FakeColl([mkdoc({KF: kiss_ready()})])}))
    assert [ln["tone"] for ln in out["STEM"]["lines"] if ln["kind"] == "trigger"] == [GE.TONE_LEVEL]
    out = GE.blocks(["STEM"], {"STEM": tile(1.80)}, SISO, NOW, True, frozenset({"OTHER"}),
                    st=ST.GajjalaStore(colls={ST.READS: FakeColl([mkdoc({KF: kiss_ready()})])}))
    assert [ln["tone"] for ln in out["STEM"]["lines"] if ln["kind"] == "trigger"] == [GE.TONE_ENTRY]


@pytest.mark.parametrize("state,ready", list(itertools.product(("aplus", "triggered", "forming", "partial"),
                                                               (True, False))))
def test_N10c_entry_look_false_on_a_stale_tile(state, ready):
    r = rd(state, ready=ready, bars_since_entry=2, entry_bar_t="2026-12-02 11:30")
    assert GE.entry_look(r, 2.5, True, True) is False
    assert GE.entry_look(r, 2.5, True, False) is GT.is_entry_plan(r)
    assert GE.entry_look(r, 2.5, True) is GE.entry_look(r, 2.5, True, False)


@pytest.mark.parametrize("at", [OLD_AT, None, "not a stamp"])
def test_N11_stale_read(at):
    doc = mkdoc({RS: stem(), KF: kiss_ready()}, at=at)
    b = blk(doc, 1.87)
    assert (b["state"], b["tone"], b["stale"]) == ("read_only", "stale", True)
    assert b["text"].startswith(GE.WORDS["stale_lead"])
    assert " over " not in b["text"] and " under " not in b["text"]
    assert all(ln["tone"] == "gg_level" for ln in b["lines"] if ln["kind"] == "trigger")
    b = blk(mkdoc({KF: kiss_ready()}, at=at), 1.80)
    assert b["lines"][0]["tone"] == "gg_level"
    b2 = blk(mkdoc({KF: kiss_ready()}, at=at), 1.80, in_window=False)
    assert b2["stale"] is False and b2["state"] == "entry"


def test_N11_fresh_boundary():
    edge = NOW - timedelta(seconds=C.RUNNERS_STALE_SEC)
    assert GE.fresh({"at": edge}, NOW, True) is True
    assert GE.fresh({"at": edge - timedelta(seconds=1)}, NOW, True) is False


def test_N12_json_and_no_bad_tokens():
    for name, doc, last, kw in fixtures():
        b = blk(doc, last, **kw)
        s = json.dumps(b, allow_nan=False, ensure_ascii=False)
        for v in _strings(b):
            assert not BANNED.search(v), (name, v)
        assert s


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)


def test_N13_purity():
    for _, doc, last, kw in fixtures():
        t = tile(last)
        tags = kw.get("tags")
        d0, t0, g0 = copy.deepcopy(doc), copy.deepcopy(t), copy.deepcopy(tags)
        GE.block(doc, t, now=NOW, in_window=True, tags=tags)
        assert (doc, t, tags) == (d0, t0, g0)


def _warns(caplog):
    return [r for r in caplog.records if r.name == LOGGER and r.levelno == logging.WARNING]


def test_N14_faults(monkeypatch, caplog):
    caplog.set_level(logging.WARNING, logger=LOGGER)

    def boom():
        raise RuntimeError("no store")
    monkeypatch.setattr(GE, "_store", boom)
    assert GE.section(["STEM"], {"STEM": tile(1.87)}, SISO, NOW, True) == {}
    assert len(_warns(caplog)) == 1
    caplog.clear()

    def lookup(*a, **k):
        raise LookupError("no reads handle")
    monkeypatch.setattr(GE, "_store", lambda: ST.GajjalaStore(colls={ST.READS: FakeColl([])}))
    monkeypatch.setattr(TG, "_find_reads", lookup)
    assert GE.section(["STEM"], {"STEM": tile(1.87)}, SISO, NOW, True) == {}
    assert len(_warns(caplog)) == 1


def test_N14_one_bad_doc(monkeypatch, caplog):
    caplog.set_level(logging.WARNING, logger=LOGGER)
    syms = ["AAA", "BBB", "CCC", "DDD", "EEE"]
    docs = [mkdoc({RS: stem()}, sym=s) for s in syms]
    docs[2]["setups"][RS]["criteria"] = 5                               # tab.state_label cannot read it
    monkeypatch.setattr(GE, "_store", lambda: ST.GajjalaStore(colls={ST.READS: FakeColl(docs)}))
    out = GE.section(syms, {s: tile(1.87) for s in syms}, SISO, NOW, True)
    assert set(out) == set(syms) - {"CCC"}
    assert len(_warns(caplog)) == 1


def test_N15_no_names(monkeypatch):
    rec = Rec([])
    monkeypatch.setattr(GE, "_store", lambda: ST.GajjalaStore(colls={ST.READS: rec}))
    assert GE.section([], {}, SISO, NOW, True) == {}
    assert GE.blocks(None, {}, SISO, NOW, True) == {}
    assert rec.finds == []


def test_N16_source_guards():
    text = SRC.read_text()
    tree = ast.parse(text)
    mods = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods += [(a.name, None) for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            mods += [((n.module or ""), [a.name for a in n.names])]
    for mod, names in mods:
        last = mod.split(".")[-1]
        assert last not in ("bars", "payload", "providers", "massive", "alpaca", "polygon", "finnhub", "yahoo"), mod
        if last == "detectors":
            assert names == ["LIVE_STATES"], names
        if names:
            assert not set(names) & {"bars", "payload", "detectors", "read_all"}, names
    assert "TG._store" not in text and "tags._store" not in text
    low = text.lower()
    for bad in ("b" + "ounc", "better entr", "too extended"):
        assert bad not in low


def test_N17_no_threshold_compare():
    tree = ast.parse(SRC.read_text())
    for n in ast.walk(tree):
        if isinstance(n, ast.Compare):
            for side in [n.left] + list(n.comparators):
                if isinstance(side, ast.UnaryOp) and isinstance(side.operand, ast.Constant):
                    side = side.operand
                if isinstance(side, ast.Constant) and isinstance(side.value, (int, float)) \
                        and not isinstance(side.value, bool):
                    assert side.value == 0, ast.dump(n)


@pytest.mark.parametrize("setup,read", [
    (RS, omh()), (RS, rd("partial", trigger=5.50, stop=4.65)),
    (KF, rd("forming", trigger=5.50, stop=4.65, ready=True)),
    (RS, rd("triggered", trigger=5.50, stop=4.65, bars_since_entry=3, entry_bar_t="2026-12-02 11:00"))])
def test_N18_under_stop(setup, read):
    b = blk(mkdoc({setup: read}), 4.36)
    g = GE.glyph(setup)
    assert (b["state"], b["tone"]) == ("under_stop", "warn")
    assert b["text"].startswith(f"{g} now 4.36 · under GG's stop 4.65")
    assert "GG's trigger" not in b["text"]
    trig = b["lines"][0]
    assert trig["tone"] == "gg_level" and trig["label"] == f"{g} GG trigger 5.50"


def test_N18_strict_like_the_engine():
    r = omh()
    assert GE.under_stop(r, 4.65) is False and GE.under_stop(r, 4.64) is True
    assert blk(mkdoc({RS: r}), 4.65)["state"] != "under_stop"
    assert D.stopped_after(SimpleNamespace(l=[5.0, 4.65]), 0, None, 4.65, None, 1) is False
    assert D.stopped_after(SimpleNamespace(l=[5.0, 4.64]), 0, None, 4.65, None, 1) is True


def test_N19_critic_case():
    b = blk(mkdoc({RS: srtm()}), 0.1756)
    assert b["text"].startswith("🎾 partial") and b["tone"] == "plain"
    assert b["lines"][0]["tone"] == "gg_level"
    assert b["lines"][0]["label"] == GE.WORDS["label_trigger"].format(glyph="🎾", px="0.1882")


@pytest.mark.parametrize("name", ["srtm", "stem", "reto", "vcp", "frozen", "omh"])
def test_N19_no_entry_word_unless_entry(name):
    case = {f[0]: f for f in fixtures()}[name]
    _, doc, last, kw = case
    b = blk(doc, last, **kw)
    first = b["items"][0]
    assert first["entry"] is False
    for ln in b["lines"]:
        assert "entry" not in ln["label"].lower()
    scan = b["text"]
    for part in (first["state_text"], first["plan"]):
        scan = scan.replace(part, "")
    for h in GE.split_words(first["state_text"]):
        if h:
            scan = scan.replace(h, "")
    scan = re.sub(r"his pull-back entry \S+ \S+", "", scan)
    assert "entry" not in scan.lower(), scan


def test_N20_d10_tag():
    r = vcp_trig()
    good = {"setups": [{"setup": VCP, "state": "triggered", "state_label": GT.state_label(r, False)}]}
    t = blk(mkdoc({VCP: r}), 26.85, tags=good)["text"]
    assert GT.NO_RING_TEXT in t and "A+" not in t
    engine = blk(mkdoc({VCP: r}), 26.85)["text"]
    for bad in ({"setups": [{"setup": VCP, "state": "aplus", "state_label": GT.state_label(r, False)}]},
                {"setups": ["not a dict"]}, {"setups": [{"setup": VCP, "state": "triggered", "state_label": ""}]},
                {"setups": [{"setup": VCP, "state": "triggered", "state_label": 5}]}, None, "tags", {"setups": "x"}):
        assert blk(mkdoc({VCP: r}), 26.85, tags=bad)["text"] == engine
    assert GE.state_words(r, "x") == GE.state_words(r)
    out = GE.blocks(["STEM"], {"STEM": tile(26.85)}, SISO, NOW, True, tags_by={"STEM": "not a dict"},
                    st=ST.GajjalaStore(colls={ST.READS: FakeColl([mkdoc({VCP: r})])}))
    assert out["STEM"]["text"] == engine
    out = GE.blocks(["STEM"], {"STEM": tile(26.85)}, SISO, NOW, True, tags_by={"STEM": good},
                    st=ST.GajjalaStore(colls={ST.READS: FakeColl([mkdoc({VCP: r})])}))
    assert GT.NO_RING_TEXT in out["STEM"]["text"]


def test_N21_label_without_suffix_kept_whole(monkeypatch):
    monkeypatch.setattr(GT, "state_label", lambda read, rang=None: "odd label · with detail")
    assert GE.state_words(stem()) == "odd label · with detail"
    b = blk(mkdoc({RS: stem()}), 1.87)
    assert b["items"][0]["state_text"] == "odd label · with detail"
    assert b["text"].startswith("🎾 odd label · now 1.87")


# ── N22 (refix, seam trap): the last close is levels._last_close, reached by C.LEVELS_MODULE in every run order ────
import importlib  # noqa: E402
import sys  # noqa: E402

import chart_maps.gajjala_watch as _GW_PKG  # noqa: E402
from chart_maps.gajjala_watch import levels as _LV_REAL  # noqa: E402


def _two_frame_tile(axis_c, other_c):
    other = next(tf for tf in ("1m", "5m", "15m") if tf != C.AXIS_FRAME)
    return {"session": SISO, "frames": {other: {"bars": [{"t": "2026-12-02 11:59", "c": other_c}]},
                                        C.AXIS_FRAME: {"bars": [{"t": "2026-12-02 11:55", "c": axis_c}]}}}


@pytest.mark.parametrize("t", [tile(1.87), tile(None), _two_frame_tile(1.91, 1.70), _two_frame_tile(None, 1.70),
                               {"frames": {}}, {}])
def test_N22_last_close_is_the_levels_engine(monkeypatch, t):
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE, _LV_REAL)
    b = GE.block(mkdoc({RS: stem()}), t, now=NOW, in_window=True)
    assert b["last"] == GE._num(_LV_REAL._last_close(t))


@pytest.mark.parametrize("pkg_attr", [True, False])
def test_N22_read_goes_through_the_levels_constant(monkeypatch, pkg_attr):
    if not pkg_attr:                                                    # as if the real module was never imported
        monkeypatch.delattr(_GW_PKG, "levels", raising=False)
    seen = []
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE,
                        SimpleNamespace(_last_close=lambda t: seen.append(t) or 2.02))
    b = GE.block(mkdoc({RS: stem()}), tile(1.87), now=NOW, in_window=True)
    assert seen and b["last"] == 2.02


@pytest.mark.parametrize("pkg_attr", [True, False])
def test_N22_levels_stub_without_last_close_serves_no_block(monkeypatch, caplog, pkg_attr):
    """The trap for a golden: a levels stub lacking `_last_close` (the be-wire fixture's) drops EVERY name — in every
    import order — with ONE warning. A golden built through the real engine must use the real levels module."""
    caplog.set_level(logging.WARNING, logger=LOGGER)
    syms = ["STEM", "AAA"]
    docs = [mkdoc({RS: stem()}, sym=s) for s in syms]
    monkeypatch.setattr(GE, "_store", lambda: ST.GajjalaStore(colls={ST.READS: FakeColl(docs)}))
    tiles = {s: tile(1.87) for s in syms}
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE, _LV_REAL)
    assert set(GE.section(syms, tiles, SISO, NOW, True)) == set(syms)   # control: the real module serves both
    assert _warns(caplog) == []
    if not pkg_attr:
        monkeypatch.delattr(_GW_PKG, "levels", raising=False)
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE, SimpleNamespace(section=lambda *a, **k: {}))
    with pytest.raises(AttributeError):
        GE.block(docs[0], tiles["STEM"], now=NOW, in_window=True)
    assert GE.section(syms, tiles, SISO, NOW, True) == {}
    w = _warns(caplog)
    assert len(w) == 1 and "AttributeError" in w[0].getMessage()


def test_N22_source_reads_levels_by_its_constant():
    text = SRC.read_text()
    assert "importlib.import_module(C.LEVELS_MODULE)" in text
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.ImportFrom):
            assert "levels" not in [a.name for a in n.names] and not (n.module or "").endswith(".levels"), n.module
        if isinstance(n, ast.Import):
            assert not any(a.name.endswith(".levels") for a in n.names)
    assert C.LEVELS_MODULE == _LV_REAL.__name__ == importlib.import_module("chart_maps.gajjala_watch.levels").__name__
