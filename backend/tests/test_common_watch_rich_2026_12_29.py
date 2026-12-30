"""The 5-min chart with the house overlays, `?rich=1` on the existing chart route (2026-12-29). Ajay: "Volume profile and 9, 21
and 50 EMA and VWAP please on a 5 min time frame by default".

Rich keeps what the frames engine already served and changes nothing else: his lines, his mark, their words. Without the flag
the answer is the one the page has had since 2026-12-26, byte for byte. Invented rows; no database, no network."""
from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import maybe_current_user
from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import levels as LV
from chart_maps.gajjala_watch import vprofile as VP
from common_watch import api as API
from common_watch import build as B
from common_watch import constants as CC
from common_watch import mine as M
from common_watch.adapters import gajjala as A
from tests import test_common_watch_gajjala as TG
from tests import test_ema_overlay_serve_2026_12_28 as TE
from tests import test_gajjala_card_frames_overlays_2026_11_23 as TO
from tests import test_gajjala_card_frames_vprofile_2026_12_15 as TV
from tests.test_common_watch_build import MON, Fake, Fakes
from tests.test_common_watch_core import aplus

OWNER = "owner@example.com"
HEAD = {"session": TG.ISO, "is_today": True, "in_window": True, "as_of_et": "11:01", "stale": True}


def strip_before(payload, read_, state):
    """The function as it stood in the code before this change (2026-12-29), kept here so the old answer can be compared."""
    r = read_ or {}
    lines = GT._tile_lines(r if state in ("confirmed", "armed") else {**r, "state": "triggered", "ready": False})
    own = r.get("frame") or A.V5.primary
    mark = [{"date": r["entry_bar_t"], "kind": "buy", "label": A.APLUS_LABEL if state == "confirmed" else "entry"}] \
        if r.get("entry_bar_t") else []
    frames = []
    for f in payload.get("frames") or []:
        t = f["tile"]
        t = {**t, "curves": [x for x in t.get("curves") or [] if x.get("tone") != WC.VWAP_TONE], "bands": [],
             "lines": lines, "markers": GT._on_bars(mark, t.get("bars") or []) if f["tf"] == own else []}
        frames.append({**f, "tile": t})
    return {**payload, "frames": frames, "levels": None, "vprofile": None}


def frames(sym, now):
    p = TG.frames_payload(sym, now)
    return {**p, **HEAD, "frames": [{**f, "as_of_et": "11:01", "stale": False, "empty_text": None} for f in p["frames"]]}


def chart(rd=None, now=TG.NOW, setup="kiss_fly", **kw):
    rd = rd or TG.readers()
    rd.frames = frames
    return A.chart("AAAA", setup, now, rd, **kw)


def tiles(c):
    return {f["tf"]: f["tile"] for f in c["payload"]["frames"]}


def one(state, **kw):
    return TG.readers(docs=[TG.read_doc(setups=[TG.setup_read(state, **kw)])])


CASES = {"confirmed": (TG.readers, TG.NOW), "armed": (lambda: one("forming"), TG.NOW),
         "triggered": (lambda: one("triggered"), TG.NOW), "stopped": (lambda: one("stopped"), TG.NOW),
         "stale": (TG.readers, TG.NOW + timedelta(minutes=10)),
         "session over": (TG.readers, datetime(2026, 12, 28, 21, 0, tzinfo=TG.ET)),
         "next session": (TG.readers, datetime(2026, 12, 29, 11, 0, tzinfo=TG.ET))}


@pytest.fixture
def owner(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER)
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    app = FastAPI()
    app.include_router(API.router)
    app.dependency_overrides[maybe_current_user] = lambda: OWNER
    return TestClient(app)


# ── what rich keeps ────────────────────────────────────────────────────────────────────────────────────────────────
def test_rich_keeps_the_vwap_the_zones_the_levels_and_the_profile():
    c = chart(rich=True)
    p = c["payload"]
    assert (c["state"], c["frame"], c["kind"]) == ("ok", "5m", "gg_frames")
    assert p["levels"] == {"x": 1} and p["vprofile"] == {"y": 1}
    for t in tiles(c).values():
        assert [x["tone"] for x in t["curves"]] == ["ema9", "ema21", WC.VWAP_TONE] and t["bands"] == [{"kind": "ctx"}]


def test_the_as_of_and_session_stamps_pass_through_in_both():
    for rich in (True, False):
        p = chart(rich=rich)["payload"]
        assert {k: p[k] for k in HEAD} == HEAD
        assert [(f["as_of_et"], f["stale"], f["empty_text"]) for f in p["frames"]] == [("11:01", False, None)] * 3


@pytest.mark.parametrize("name", CASES)
def test_his_lines_and_marks_are_the_same_with_and_without(name):
    make, now = CASES[name]
    a, b = tiles(chart(make(), now, rich=True)), tiles(chart(make(), now))
    assert {k: (t["lines"], t["markers"]) for k, t in a.items()} == {k: (t["lines"], t["markers"]) for k, t in b.items()}
    said = [x["label"] for t in a.values() for x in t["lines"] + t["markers"]]
    if name == "confirmed":
        assert "A+" in said and any(s.startswith("BUY") for s in said)
    elif name == "next session":
        assert said == []                                              # yesterday's read is not today's plan
    else:
        assert "STOP 4.02" in said and not any("A+" in s for s in said)
    if name in ("triggered", "stopped", "stale", "session over"):
        assert "TRIGGER 4.20" in said and "entry" in said and not any("BUY" in s for s in said)


def test_no_setup_means_no_line_and_no_mark_but_the_house_parts_stay():
    c = chart(setup=None, rich=True)
    assert c["state"] == "ok" and c["setup"] is None
    assert all(t["lines"] == [] and t["markers"] == [] and t["bands"] for t in tiles(c).values())


def test_the_50_ema_is_on_the_rich_frames_too_and_nothing_handed_in_is_written_to():
    held = TE.gg_payload(TE.ALL_GG)
    snap = TE.plain(held)
    rd = TG.readers()
    rd.frames, rd.minutes = lambda s, n: held, TE.Minutes(TE.GG_DAYS, TG.MON)
    c = A.chart("AAAA", "kiss_fly", TG.NOW, rd, rich=True)
    assert c["state"] == "ok" and TE.plain(held) == snap and len(rd.minutes.calls) == 1
    assert all([x["tone"] for x in t[A.EO.KEY]] == ["ema50"] for t in tiles(c).values())


# ── without the flag nothing moved ─────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("setup", ["kiss_fly", None])
@pytest.mark.parametrize("name", CASES)
def test_NEGATIVE_without_the_flag_the_answer_is_the_old_one_byte_for_byte(monkeypatch, name, setup):
    make, now = CASES[name]
    new = chart(make(), now, setup)
    assert json.dumps(chart(make(), now, setup, rich=False)) == json.dumps(new)
    monkeypatch.setattr(A, "strip", lambda p, r, s, rich=False: strip_before(p, r, s))
    assert json.dumps(chart(make(), now, setup)) == json.dumps(new)
    assert new["payload"]["levels"] is None and new["payload"]["vprofile"] is None


# ── the real frames engine, three stores ───────────────────────────────────────────────────────────────────────────
def real(monkeypatch, tile=None, g5=True):
    """`default_readers()` with its own `frames`; only the stores under it are invented. Any fetch fails the test."""
    seen = []
    doc = TO._g5_doc(TO._utc(TO.IN_RTH)) if g5 else None
    got = TO._stores(doc, None, TO.FakeColl([tile] if tile else []))
    monkeypatch.setattr(CF, "_stores", lambda s: got if s is None else tuple(s)[:3])
    build = CF.build
    monkeypatch.setattr(CF, "build", lambda sym, now, stores=None: seen.append(len(stores)) or build(sym, now, stores=stores))
    monkeypatch.setattr(CF, "_on_demand_1m", lambda *a, **k: pytest.fail("a minute fetch"))
    monkeypatch.setattr(LV, "default_loader", lambda *a, **k: pytest.fail("a daily read"))
    rd = A.default_readers()
    st = TG.readers(docs=[]).store()
    rd.store, rd.deals, rd.minutes = lambda: st, lambda: copy.deepcopy(TG.DEALS), lambda s, d: {}
    return SimpleNamespace(rd=rd, seen=seen)


def test_a_name_the_watch_holds_has_every_house_part(monkeypatch):
    tile = {**TO._wdoc(), VP.TILE_KEY: dict(TV.BLOCK)}
    w = real(monkeypatch, tile)
    c = A.chart(TO.SYM, None, TO.IN_RTH, w.rd, rich=True)
    p = c["payload"]
    assert c["state"] == "ok" and w.seen == [3]
    assert p["levels"]["state"] == "ok" and p["vprofile"]["rows"]
    assert all(WC.VWAP_TONE in [x["tone"] for x in t["curves"]] and t["bands"] for t in tiles(c).values())


def test_NEGATIVE_bars_but_no_watch_tile_invents_nothing(monkeypatch):
    w = real(monkeypatch)
    c = A.chart(TO.SYM, None, TO.IN_RTH, w.rd, rich=True)
    p, t = c["payload"], tiles(c)
    assert c["state"] == "ok" and t["5m"]["bars"] and w.seen == [3]
    assert p["levels"] is None and p["vprofile"] is None
    assert all(x["bands"] == [] and WC.VWAP_TONE not in [v["tone"] for v in x["curves"]] for x in t.values())
    assert [v["tone"] for v in t["5m"]["curves"]] == ["ema9", "ema21"]


def test_NEGATIVE_another_sessions_tile_adds_nothing(monkeypatch):
    w = real(monkeypatch, TO._wdoc(session="2026-11-12"))
    c = A.chart(TO.SYM, None, TO.IN_RTH, w.rd, rich=True)
    assert c["payload"]["levels"] is None and all(t["bands"] == [] for t in tiles(c).values())


def test_NEGATIVE_no_bars_is_empty_with_the_served_sentence(monkeypatch):
    w = real(monkeypatch, g5=False)
    c = A.chart(TO.SYM, None, TO.IN_RTH, w.rd, rich=True)
    assert (c["state"], c["payload"], c["reason"]) == ("empty", None, CF.NO_FRAMES_TEXT.format(sym=TO.SYM))


def test_NEGATIVE_faults_stay_on_the_card():
    assert A.chart("not a ticker", None, TG.NOW, TG.readers(), rich=True)["state"] == "bad_symbol"
    rd = TG.readers()
    rd.frames = lambda s, n: 1 / 0
    c = A.chart("AAAA", None, TG.NOW, rd, rich=True)
    assert (c["state"], c["reason"], c["payload"]) == ("error", "ZeroDivisionError", None)


# ── the flag's way in ──────────────────────────────────────────────────────────────────────────────────────────────
class Strict(Fake):
    """Today's signature: a `rich` handed to it is a TypeError, and `chart` would answer `error`."""


class Rich(Fake):
    def chart(self, symbol, setup, now, rich=False):
        return {"state": "ok", "payload": {"rich": rich}}


@pytest.mark.parametrize("source", [s for s in B.CHART_SOURCES if s != CC.GAJJALA])
def test_NEGATIVE_rich_on_any_other_source_changes_nothing(source):
    fk = Fakes(**{source: Strict(source)})
    a = B.chart(source, "AAAA", "dip", MON, adapters=fk, rich=True)
    assert a["state"] == "ok" and a == B.chart(source, "AAAA", "dip", MON, adapters=fk)


@pytest.mark.parametrize("source", [CC.MINERVINI, CC.ANTONACCI, CC.GROWTH, CC.LONG_TERM, "nope"])
def test_NEGATIVE_a_source_with_its_own_route_still_says_so(source):
    assert B.chart(source, "AAAA", None, MON, adapters=Fakes(), rich=True)["reason"] == B.OWN_ROUTE_TEXT


def test_build_hands_rich_to_gajjala_only_when_asked():
    fk = Fakes(gajjala=Rich(CC.GAJJALA))
    assert B.chart(CC.GAJJALA, "AAAA", None, MON, adapters=fk, rich=True)["payload"] == {"rich": True}
    assert B.chart(CC.GAJJALA, "AAAA", None, MON, adapters=fk)["payload"] == {"rich": False}
    assert B.chart(CC.GAJJALA, "AAAA", None, MON, adapters=Fakes())["state"] == "ok"       # not asked: not passed at all


@pytest.mark.parametrize("query,want", [("?rich=1", True), ("?setup=kiss_fly&rich=1", True), ("", False), ("?rich=0", False),
                                        ("?rich=yes", False), ("?rich=true", False), ("?rich=", False), ("?RICH=1", False)])
def test_only_rich_1_is_rich(owner, monkeypatch, query, want):
    got = []
    monkeypatch.setattr(B, "chart", lambda *a, **k: got.append((a[:3], k)) or {"state": "ok"})
    assert owner.get(f"/chart-maps/common-watch/chart/gajjala/aaaa{query}").json() == {"state": "ok"}
    assert got == [((CC.GAJJALA, "AAAA", "kiss_fly" if "setup" in query else None), {"rich": want})]
    assert CC.RICH_PARAM == "rich"


@pytest.mark.parametrize("sym", ["1ABC", "AB$", "TOOLONGSYMBOLNAME"])
def test_NEGATIVE_a_bad_symbol_is_404(owner, monkeypatch, sym):
    monkeypatch.setattr(B, "chart", lambda *a, **k: pytest.fail("read"))
    assert owner.get(f"/chart-maps/common-watch/chart/gajjala/{sym}?rich=1").status_code == 404


# ── the board request ──────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_board_never_reads_his_list_or_a_chart(monkeypatch):
    monkeypatch.setattr(M, "payload", lambda *a, **k: pytest.fail("his list was read"))
    fk = Fakes(gajjala=Fake(CC.GAJJALA, [aplus(symbol=s) for s in "AB"]))
    monkeypatch.setattr(Fake, "chart", lambda *a, **k: pytest.fail("a chart was read"))
    held = {s: B.Held(stamp=1, raw={"rows": fk.by[s].rows}, built_at=MON) for s in CC.SOURCES}
    out = B.assemble(MON, held, fk)
    assert list(out) == ["state", "title", "v", "server_now", "snapshot_id", "head", "honesty", "order_note", "building",
                         "poll_sec", "gg_watch", "blocks"]
    assert out["gg_watch"] == {"label": WC.TAB_LABEL, "to": CC.GG_WATCH_TO}
