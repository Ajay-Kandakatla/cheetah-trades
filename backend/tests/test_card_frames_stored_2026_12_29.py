"""⤢ Stored minute frames — GET /chart-maps/gajjala/frames/{symbol}?stored=1 (2026-12-29, the shared expanded view, WP-C).

`stored=1` = the 🚩 read docs and the 👀 tile on file, nothing else: no minute read, no daily read, nothing queued, no
write, nothing on the live feed. Traps record AND raise (tests.test_card_charts_stored_2026_12_29.arm). Without the exact
switch the route answers as before.

Synthetic bars only. No network, no database.
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from chart_maps import api as API
from chart_maps import ema_overlay as EO
from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import levels as LV
from daytrading import data as dt_data
from tests.test_card_charts_stored_2026_12_29 import ReadOnlyColl, arm, client
from tests.test_ema_all_charts_2026_12_28 import AT as GG_AT
from tests.test_ema_all_charts_2026_12_28 import TT, expect, gg          # noqa: F401
from tests.test_gajjala_card_frames_2026_11_16 import SESSION, SYM, _g1_doc, _g5_doc
from tests.test_gajjala_card_frames_overlays_2026_11_23 import _wdoc

ET = ZoneInfo("America/New_York")
IN_RTH = datetime(2026, 11, 13, 15, 30, tzinfo=ET)
AT = (IN_RTH - timedelta(seconds=60)).astimezone(timezone.utc)
URL = f"{CF.API_BASE}/{SYM}"
# sha256 of the no-parameter answer over the same stored docs, recorded from the base commit 51c9ca54 BEFORE
# card_frames.py / api.py were edited. It moves only when the DEFAULT answer is changed on purpose.
GOLDEN_DEFAULT = "54927d4c6c97ef0774b9e6c1c1ffeb36217d9e7d5db90a3d07462d528b08a722"


@pytest.fixture
def st(monkeypatch):
    """The real store path (`_stores(None)`) over read-only collections, at a fixed clock."""
    LV._reset_card_state()
    hits = arm(monkeypatch)
    box = SimpleNamespace(hits=hits, monkeypatch=monkeypatch, minutes=ReadOnlyColl([], hits=hits), now=IN_RTH)

    def put(g5=None, g1=None, wt=None, down=False):
        box.c5 = ReadOnlyColl([g5] if g5 else [], "_id", hits, down)
        box.c1 = ReadOnlyColl([g1] if g1 else [], "_id", hits, down)
        box.cw = ReadOnlyColl([wt] if wt else [], "_id", hits, down)
        s5 = ST.GajjalaStore({ST.READS: box.c5})
        s1 = ST.GajjalaStore({ST.READS: box.c1}, variant=V.GG1, shared=s5)
        monkeypatch.setattr(ST, "default", lambda: s5)
        monkeypatch.setattr(ST, "for_variant", lambda v=None: s1)
        monkeypatch.setattr(CF.WCOLLS, "colls", lambda db=None: {"tiles": box.cw})
        return box

    box.put = put
    monkeypatch.setattr(dt_data, "_get_mongo_coll", lambda: box.minutes)
    EO._reset_for_tests()
    real = CF._build                                          # the route's own clock is the wall clock: fix it here
    monkeypatch.setattr(CF, "_build", lambda symbol, now, stores: real(symbol, box.now, stores))
    yield box
    LV._reset_card_state()
    EO._reset_for_tests()


def frames(r):
    body = r.json()
    return body, {f["tf"]: f for f in body["frames"]}


# ══ stored=1: what is on file ═════════════════════════════════════════════════════════════════════════════════════
def test_a_carded_name_gets_its_stored_15m_and_5m_and_words_for_1m(st):
    g5 = _g5_doc(AT)
    st.put(g5)
    r = client().get(URL + "?stored=1")
    assert r.status_code == 200
    body, by = frames(r)
    assert body["state"] == "ok" and body["stored"] is True and body["text"] is None
    assert by["15m"]["tile"]["bars"] == g5["tile"]["bars15"] and by["5m"]["tile"]["bars"] == g5["tile"]["bars5"]
    assert by["15m"]["source"]["kind"] == by["5m"]["source"]["kind"] == V.GG5.key
    assert by["1m"]["tile"]["bars"] == [] and by["1m"]["source"] is None and by["1m"]["axis"] is None
    assert by["1m"]["empty_text"] == V.word("card_1m_empty", V.GG1, sym=SYM)
    assert body["levels"] is None and all(f["tile"]["bands"] == [] for f in body["frames"])   # no daily read: no zones
    assert st.hits == []


def test_a_name_with_a_stored_watch_tile_gets_1m_vwap_and_zones_off_it(st):
    wd = _wdoc()
    st.put(_g5_doc(AT), wt=wd)
    body, by = frames(client().get(URL + "?stored=1"))
    assert by["1m"]["tile"]["bars"] == wd["frames"]["1m"]["bars"] and by["1m"]["source"]["kind"] == CF.SOURCE_WATCH
    assert all(any(c["tone"] == "vwap" for c in f["tile"]["curves"]) and f["tile"]["bands"] for f in body["frames"])
    assert body["levels"]["state"] == "ok"
    assert st.hits == [] and st.cw.reads == 1


def test_a_stored_one_minute_doc_leads(st):
    g1 = _g1_doc(AT, last1="15:00")
    st.put(None, g1)
    body, by = frames(client().get(URL + "?stored=1"))
    assert by["1m"]["source"]["kind"] == by["5m"]["source"]["kind"] == V.GG1.key
    assert by["1m"]["tile"]["bars"][-1]["t"] == f"{SESSION} 15:00" and by["15m"]["tile"]["bars"] == []
    assert st.hits == []


def test_the_averages_are_warmed_from_the_stored_prior_session(st, gg):      # noqa: F811
    """The 9 / 21 / 50 on a stored frame, against the full engine frame: one minute-cache find, no fetch."""
    g5 = TT.read_doc("AAA", {})
    g5["tile"] = copy.deepcopy(gg.tile)
    s5 = SimpleNamespace(get_read=lambda *a: copy.deepcopy(g5))
    st.monkeypatch.setattr(CF, "_stores", lambda stores: (s5, SimpleNamespace(get_read=lambda *a: None), None)
                           if stores is None else stores)
    st.now = GG_AT
    asked = []
    st.monkeypatch.setattr(EO, "read_minutes", lambda syms, days: asked.append((tuple(syms), tuple(days))) or
                           {(s, str(d)): gg.days[str(d)] for s in syms for d in days if str(d) in gg.days})
    body, by = frames(client().get(f"{CF.API_BASE}/AAA?stored=1"))
    assert body["stored"] is True and len(asked) == 1
    for tf in ("15m", "5m"):
        assert [c["tone"] for c in by[tf]["tile"]["ema_overlay"]] == ["ema50"]
        expect(by[tf]["tile"], gg.fr.frame(tf))
    assert "ema_overlay" not in by["1m"]["tile"] and st.hits == []


def test_build_stored_is_build_with_the_three_real_stores(st):
    st.put(_g5_doc(AT), wt=_wdoc())
    want = CF.build(SYM, IN_RTH, stores=CF._stores(None))
    got = CF.build_stored(SYM, IN_RTH)
    assert got == {**want, "stored": True} and list(got)[:-1] == list(want) and st.hits == []


# ══ NEGATIVE ══════════════════════════════════════════════════════════════════════════════════════════════════════
def test_NEGATIVE_an_unknown_name_gets_the_empty_words(st):
    st.put()
    r = client().get(f"{CF.API_BASE}/ZZZZ?stored=1")
    body, by = frames(r)
    assert r.status_code == 200 and body["state"] == "ok" and body["stored"] is True
    assert body["text"] == CF.NO_FRAMES_TEXT.format(sym="ZZZZ") and body["vprofile"] is None and body["levels"] is None
    for f in body["frames"]:
        assert f["tile"]["bars"] == [] and f["tile"]["curves"] == [] and f["axis"] is None and f["source"] is None
        assert "ema_overlay" not in f["tile"]
    assert by["5m"]["empty_text"] == CF.EMPTY_TEXT.format(minutes=5, sym="ZZZZ")
    assert st.hits == []


def test_NEGATIVE_a_prior_session_tile_is_never_drawn_as_today(st):
    st.put(wt=_wdoc(session="2026-11-12"))
    body, by = frames(client().get(URL + "?stored=1"))
    assert by["1m"]["tile"]["bars"] == [] and body["text"] and st.hits == []


@pytest.mark.parametrize("sym", ["12$", "TOO-LONG-TICKER", "%20"])
def test_NEGATIVE_not_a_ticker_is_the_same_404(st, sym):
    st.put()
    c = client()
    a, b = c.get(f"{CF.API_BASE}/{sym}?stored=1"), c.get(f"{CF.API_BASE}/{sym}")
    assert a.status_code == b.status_code == 404 and a.content == b.content == json.dumps(
        {"detail": CF.BAD_SYMBOL_TEXT}, separators=(",", ":")).encode()
    assert st.hits == []


def test_NEGATIVE_a_dead_store_never_reaches_the_provider(st):
    st.put(_g5_doc(AT), wt=_wdoc(), down=True)
    r = client().get(URL + "?stored=1")
    assert r.status_code == 200 and all(f["tile"]["bars"] == [] for f in r.json()["frames"])
    assert st.hits == []


def test_NEGATIVE_a_fault_opening_the_stores_is_served_never_a_500(st):
    def boom(stores):
        raise RuntimeError("no store")
    st.monkeypatch.setattr(CF, "_stores", boom)
    r = client().get(URL + "?stored=1")
    assert r.status_code == 200 and r.json() == {"state": "error", "reason": "RuntimeError", "stored": True}
    assert st.hits == []


def test_NEGATIVE_the_traps_bite(st):
    """Without the switch the same empty name DOES ask for minutes and queues a daily read."""
    st.put()
    r = client().get(URL)
    assert r.status_code == 200 and st.hits != []
    assert "chart_maps.gajjala.card_frames._on_demand_1m" in st.hits


# ══ without the switch: today's answer, byte for byte ═════════════════════════════════════════════════════════════
def test_the_default_answer_is_the_recorded_one(st):
    st.put(_g5_doc(AT), wt=_wdoc())                          # every part on file, so the default path fetches nothing
    r = client().get(URL)
    assert r.status_code == 200 and "stored" not in r.json()
    assert hashlib.sha256(r.content).hexdigest() == GOLDEN_DEFAULT


@pytest.mark.parametrize("q", ["stored=0", "stored=junk", "stored=", "stored=true", "stored=01", "stored=%201", "live=0"])
def test_NEGATIVE_any_other_value_is_the_default_byte_for_byte(st, q):
    st.put(_g5_doc(AT), wt=_wdoc())
    seen = []
    st.monkeypatch.setattr(CF, "build_stored", lambda *a, **k: seen.append(a) or {})
    c = client()
    assert c.get(f"{URL}?{q}").content == c.get(URL).content and seen == []


def test_NEGATIVE_a_direct_call_with_the_query_object_is_the_default(st):
    st.put(_g5_doc(AT), wt=_wdoc())
    r = TT.run_route(API.gajjala_card_frames_get(SYM))                             # `stored` = the Query default object
    assert "stored" not in json.loads(r.body)
