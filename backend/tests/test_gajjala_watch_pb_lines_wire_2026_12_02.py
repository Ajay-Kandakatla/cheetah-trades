"""📍 Pullback lines on the 👀 Watch — the WIRE (spec pblines rev 5 §3.2 / §4.2, be-wire, 2026-12-02).

Ajay 2026-12-02, verbatim: "Can you add a new logic to add good potential entry lines on these watch lists.. Like after
pull backs like now line vs Better entries based on the AMD or ICT type of logic please".

🔴 Outside Gajjala's playbook · display only · UNMEASURED. Pins the seams only:
- `build.tile_update(…, pb=True)` (the minute loop's three LOADED call sites) stores `PBL.TILE_KEY`; the default
  `pb=False` keeps every other caller's `$set` byte-identical (card_frames' GET-time path included).
- `payload._pb_lines_section` (board words FIRST, inside its fence [C6]; today's session only [C10]; a dead loop / a
  stale / pending / another-session row gets nothing) + `payload._apply_pb_lines` (appended AFTER GG's lines on the
  frames with bars in `PBL.WATCH_DRAW_FRAMES`); the board words reach `info` only while a row carries a block.
NEGATIVES: the default `pb`, off, non-loaded statuses, a raising engine (warn_once "build"), no block, stale / pending /
another session / no bars, not today, a dead loop, NaN, a raising section, a board-words fault (never `error`), source
guards (no unfenced 📍 call in `_build`; the two source-order lines), GG byte-identical ON vs OFF, no extra read.
"""
from __future__ import annotations

import copy
import inspect
import json
import logging
import math
import re
import sys
import types
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import loop as L
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import pb_lines as PBL
from chart_maps.gajjala_watch import vprofile as VP
from tests.test_gajjala_store import FakeColl
from tests.test_gajjala_watch_build_2026_11_15 import NOW, PREV, S, at, raw_day, watch_frames

ET = ZoneInfo("America/New_York")
SYM = "OMH"
OLD_LOADED = {"symbol", "session", "at", "loaded_at", "status", "frames", "seen_bar_t"}
SECTION_WARN = "pullback lines section unavailable"
BUILD_WARN = "pullback lines build failed"
GG_LINES = [{"price": 9.30, "label": "🎾 GG trigger 9.30", "tone": "gg_level", "text": "9.30", "src": "gg",
             "setup": "reversal_squeeze", "kind": "trigger"},
            {"price": 9.10, "label": "🎾 stop 9.10", "tone": "stop", "text": "9.10", "src": "gg",
             "setup": "reversal_squeeze", "kind": "stop"}]
PB_PATHS = (re.compile(r"^rows\[\d+\]\.pb_lines(\.|\[|$)"),
            re.compile(r"^rows\[\d+\]\.frames\[\d+\]\.tile\.lines\[\d+\](\.|$)"),
            re.compile(r"^info\.pb_text$"),
            re.compile(r"^info\.pb_toggle(\.|$)"))


# ── fixtures / helpers ──────────────────────────────────────────────────────────────────────────────────────────────
class RecColl(FakeColl):
    """FakeColl that records every read."""

    def __init__(self, docs=None, log_=None):
        super().__init__(docs)
        self.log = log_ if log_ is not None else []

    def find(self, q=None, projection=None):
        self.log.append(("find", copy.deepcopy(q), copy.deepcopy(projection)))
        return super().find(q, projection)

    def find_one(self, q=None, projection=None):
        self.log.append(("find_one", copy.deepcopy(q), copy.deepcopy(projection)))
        return super().find_one(q, projection)


class GGFake:
    """The GG-entry module as a fake (no dependency on its engine): `ret` per call."""

    def __init__(self, ret=None):
        self.ON = True
        self.ret = ret or {}

    def section(self, *a, **k):
        return copy.deepcopy(self.ret)


def gg_blk():
    return {"state": "broke", "tone": "warn", "text": "🎾 broke — not A+", "title": "t", "rows": ["row"],
            "as_of": "10:35", "stale": False, "lines": copy.deepcopy(GG_LINES)}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE, types.SimpleNamespace(
        section=lambda *a, **k: {}, legend=lambda: [], rules_line=lambda: "",
        warm=lambda *a, **k: {"read": []}, spawn=lambda *a, **k: None))
    monkeypatch.setitem(sys.modules, PL.TAGS_MODULE, types.SimpleNamespace(section=lambda *a, **k: {}))
    monkeypatch.setitem(sys.modules, PL.FLOAT_MODULE, types.SimpleNamespace(section=lambda *a, **k: {}))
    monkeypatch.setitem(sys.modules, PL.GG_ENTRY_MODULE, GGFake())
    monkeypatch.setattr(PBL, "_WARNED", set())


def stored_doc(sym=SYM, now=NOW, pb=True, session=S):
    """A tile doc exactly as the minute loop writes it (the real frames → the real 📍 block: FVG 9.04 / stop 8.98)."""
    coll = FakeColl()
    BLD.write(coll, [BLD.tile_update(sym, watch_frames(), session, now, "loaded", pb=pb)])
    d = coll.docs[sym]
    d["_id"] = sym
    return d


def db_of(docs, symbols=None, state=None, rec=None):
    mk = (lambda ds: RecColl(ds, rec)) if rec is not None else FakeColl
    syms = list(symbols) if symbols is not None else [d["_id"] for d in docs]
    st = [state] if state is not None else []
    return {C.COLL_LIST: mk([{"_id": C.LIST_DOC_ID, "symbols": syms}]), C.COLL_TILES: mk(copy.deepcopy(list(docs))),
            C.COLL_ALERTS: mk([]), C.COLL_STATE: mk(st)}


def state_doc(at_utc):
    return {"_id": C.STATE_LATEST_ID, "at": at_utc, "n_read": 1, "n_names": 1}


def utc_naive(dt):
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def rows_by(out):
    return {r["symbol"]: r for r in out["rows"]}


def pb_lines_of(r):
    return [[ln for ln in f["tile"]["lines"] if ln.get("src") == PBL.SRC] for f in r["frames"]]


def any_pb(out):
    return any(PBL.TILE_KEY in r for r in out["rows"]) or any(
        ln.get("src") == PBL.SRC for r in out["rows"] for f in r.get("frames") or [] for ln in f["tile"]["lines"])


def warns(caplog, text):
    return [r for r in caplog.records if r.levelno == logging.WARNING and text in r.getMessage()]


def leaves(o, p=""):
    if isinstance(o, dict):
        out = {}
        for k, v in o.items():
            out.update(leaves(v, f"{p}.{k}" if p else str(k)))
        return out or {p: "{}"}
    if isinstance(o, list):
        out = {}
        for i, v in enumerate(o):
            out.update(leaves(v, f"{p}[{i}]"))
        return out or {p: "[]"}
    return {p: json.dumps(o, sort_keys=True, default=str)}


def diff_paths(a, b):
    la, lb = leaves(a), leaves(b)
    return sorted(k for k in set(la) | set(lb) if la.get(k) != lb.get(k))


def build(db, now=NOW, only=None):
    return PL.build(now, db=db, only=only)


# ── build.tile_update ──────────────────────────────────────────────────────────────────────────────────────────────
def test_tile_update_pb_true_stores_the_block_of_the_same_frames():
    fr = watch_frames()
    s = BLD.tile_update(SYM, fr, S, NOW, "loaded", pb=True)[1]["$set"]
    assert set(s) == OLD_LOADED | {VP.TILE_KEY, PBL.TILE_KEY}
    want = PBL.tile_block(watch_frames())
    assert s[PBL.TILE_KEY] == want and isinstance(want, dict)          # §1.9: FVG 9.04 / stop 8.98 in this world
    assert [ln["kind"] for ln in want["lines"]] == ["fvg"]


def test_tile_update_pb_true_writes_a_none_block(monkeypatch):
    monkeypatch.setattr(PBL, "tile_block", lambda fr: None)
    s = BLD.tile_update(SYM, watch_frames(), S, NOW, "loaded", pb=True)[1]["$set"]
    assert PBL.TILE_KEY in s and s[PBL.TILE_KEY] is None
    coll = FakeColl([{"_id": SYM, PBL.TILE_KEY: {"old": 1}}])
    BLD.write(coll, [({"_id": SYM}, {"$set": s})])
    assert coll.docs[SYM][PBL.TILE_KEY] is None                       # None clears yesterday's lines


def test_NEGATIVE_the_default_pb_keeps_todays_set_exactly():
    s = BLD.tile_update(SYM, watch_frames(), S, NOW, "loaded")[1]["$set"]
    assert set(s) == OLD_LOADED | {VP.TILE_KEY} and PBL.TILE_KEY not in s
    s2 = BLD.tile_update(SYM, watch_frames(), S, NOW, "loaded", pb=False)[1]["$set"]
    assert json.dumps(s, sort_keys=True, default=str) == json.dumps(s2, sort_keys=True, default=str)
    s3 = BLD.tile_update(SYM, watch_frames(), S, NOW, "loaded", pb=True)[1]["$set"]
    s3.pop(PBL.TILE_KEY)
    assert json.dumps(s, sort_keys=True, default=str) == json.dumps(s3, sort_keys=True, default=str)


def test_NEGATIVE_pb_true_with_the_switch_off_never_sets_the_key(monkeypatch):
    monkeypatch.setattr(PBL, "ON", False)
    called = []
    monkeypatch.setattr(PBL, "tile_block", lambda fr: called.append(1))
    s = BLD.tile_update(SYM, watch_frames(), S, NOW, "loaded", pb=True)[1]["$set"]
    assert PBL.TILE_KEY not in s and called == []


@pytest.mark.parametrize("status", ["failed", "no_prints", "over_budget", "no_bars"])
def test_NEGATIVE_pb_true_with_a_bad_status_never_sets_the_key(status, monkeypatch):
    called = []
    monkeypatch.setattr(PBL, "tile_block", lambda fr: called.append(1))
    assert PBL.TILE_KEY not in BLD.tile_update(SYM, None, S, NOW, status, pb=True)[1]["$set"]
    assert PBL.TILE_KEY not in BLD.tile_update(SYM, watch_frames(), S, NOW, status, pb=True)[1]["$set"]
    assert PBL.TILE_KEY not in BLD.tile_update(SYM, None, S, NOW, "loaded", pb=True)[1]["$set"]   # → failed
    assert called == []


def test_NEGATIVE_a_raising_engine_keeps_frames_and_vprofile_and_warns_once_keyed_build(monkeypatch, caplog):
    def boom(fr):
        raise RuntimeError("engine down")
    monkeypatch.setattr(PBL, "tile_block", boom)
    caplog.set_level(logging.DEBUG)
    s = BLD.tile_update(SYM, watch_frames(), S, NOW, "loaded", pb=True)[1]["$set"]
    base = BLD.tile_update(SYM, watch_frames(), S, NOW, "loaded")[1]["$set"]
    assert s[PBL.TILE_KEY] is None
    assert s["frames"] == base["frames"] and s[VP.TILE_KEY] == base[VP.TILE_KEY]
    assert len(warns(caplog, BUILD_WARN)) == 1 and "build" in PBL._WARNED
    BLD.tile_update("TWO", watch_frames(), S, NOW, "loaded", pb=True)
    assert len(warns(caplog, BUILD_WARN)) == 1                        # the second fault → debug only
    assert any(r.levelno == logging.DEBUG and BUILD_WARN in r.getMessage() for r in caplog.records)


def test_NEGATIVE_card_frames_on_demand_calls_tile_update_without_pb(monkeypatch):
    calls = []
    real = BLD.tile_update

    def rec(*a, **k):
        calls.append(k)
        return real(*a, **k)
    monkeypatch.setattr(CF.BLD, "frames", lambda *a, **k: {SYM: watch_frames()})
    monkeypatch.setattr(CF.BLD, "tile_update", rec)
    out, src = CF._on_demand_1m(SYM, S, NOW)
    assert out is not None and calls and all("pb" not in k for k in calls)
    assert "pb=" not in inspect.getsource(CF._on_demand_1m)


# ── loop.py ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _load(sym, day, force=False, include_premarket=True, include_afterhours=False):
    return raw_day(S, end=(10, 41), seed=3.0) if day == S else raw_day(PREV)


def _spy(monkeypatch):
    calls = []
    real = BLD.tile_update

    def rec(sym, fr, session, now, status, *a, **k):
        calls.append({"sym": sym, "status": status, "fr": fr is not None, "pb": k.get("pb", False)})
        return real(sym, fr, session, now, status, *a, **k)
    monkeypatch.setattr(BLD, "tile_update", rec)
    return calls


def _loop_db(syms):
    return {C.COLL_LIST: FakeColl([{"_id": C.LIST_DOC_ID, "symbols": list(syms)}]), C.COLL_TILES: FakeColl(),
            C.COLL_ALERTS: FakeColl(), C.COLL_STATE: FakeColl()}


def test_run_iteration_passes_pb_on_every_loaded_call_and_the_doc_holds_the_block(monkeypatch):
    monkeypatch.setattr(L.AUTO, "step", lambda *a, **k: {"symbols": [], "reason": None})
    calls = _spy(monkeypatch)
    db = _loop_db([SYM])
    out = L.run_iteration(NOW, db=db, deps=L.Deps(load_day=_load, send=lambda o, p: {"sent": 0, "total_targets": 0}))
    assert out["ran"] is True
    loaded = [c for c in calls if c["status"] == "loaded" and c["fr"]]
    assert loaded and all(c["pb"] is True for c in loaded)
    doc = db[C.COLL_TILES].docs[SYM]
    assert PBL.TILE_KEY in doc and doc[PBL.TILE_KEY] == PBL.tile_block(watch_frames())


def test_build_pending_passes_pb_on_every_loaded_call_and_the_doc_holds_the_block(monkeypatch):
    calls = _spy(monkeypatch)
    db = _loop_db([SYM])
    out = L.build_pending(NOW, db=db, deps=L.Deps(load_day=_load))
    assert out["built"] == [SYM]
    loaded = [c for c in calls if c["status"] == "loaded" and c["fr"]]
    assert loaded and all(c["pb"] is True for c in loaded)
    assert db[C.COLL_TILES].docs[SYM][PBL.TILE_KEY] == PBL.tile_block(watch_frames())


def test_NEGATIVE_the_failed_call_sites_never_pass_pb():
    src = inspect.getsource(L)
    fails = [ln for ln in src.splitlines() if "tile_update(" in ln and '"failed"' in ln]
    assert len(fails) == 2 and all("pb=" not in ln for ln in fails)
    assert src.count("pb=True") == 3


# ── payload: positives ──────────────────────────────────────────────────────────────────────────────────────────────
def test_a_stored_block_is_served_on_the_row_and_appended_to_frames_with_bars():
    d = stored_doc()
    out = build(db_of([d]))
    r = rows_by(out)[SYM]
    want = PBL.served(d, stale=False)
    assert want is not None
    assert r[PBL.TILE_KEY] == {k: want[k] for k in ("rows", "title", "as_of")} and "lines" not in r[PBL.TILE_KEY]
    seen = 0
    for f in r["frames"]:
        got = [ln for ln in f["tile"]["lines"] if ln.get("src") == PBL.SRC]
        if f["tile"]["bars"] and f["tf"] in PBL.WATCH_DRAW_FRAMES:
            seen += 1
            assert got == want["lines"] and all(ln["ctx"] is True and ln["tone"] == PBL.TONE for ln in got)
            assert f["tile"]["lines"][-len(got):] == got                 # at the END of lines
        else:
            assert got == []
    assert seen >= 1
    ids = {id(ln) for f in r["frames"] for ln in f["tile"]["lines"]}
    assert len(ids) == sum(len(f["tile"]["lines"]) for f in r["frames"])      # independent copies


def test_a_placeholder_frame_keeps_empty_lines():
    d = stored_doc()
    d["frames"].pop("15m")                                                    # 15m served as its placeholder
    r = rows_by(build(db_of([d])))[SYM]
    f15 = [f for f in r["frames"] if f["tf"] == "15m"][0]
    assert f15["tile"]["lines"] == [] and f15["tile"]["bars"] == []
    assert PBL.TILE_KEY in r


def test_a_frame_outside_watch_draw_frames_gets_no_line(monkeypatch):
    monkeypatch.setattr(PBL, "WATCH_DRAW_FRAMES", ("5m",))
    r = rows_by(build(db_of([stored_doc()])))[SYM]
    for f in r["frames"]:
        n = len([ln for ln in f["tile"]["lines"] if ln.get("src") == PBL.SRC])
        assert n == (1 if f["tf"] == "5m" else 0)


def test_gg_lines_come_first_and_both_survive(monkeypatch):
    monkeypatch.setattr(PL, "_gg_entry_section", lambda *a, **k: {SYM: gg_blk()})
    r = rows_by(build(db_of([stored_doc()])))[SYM]
    assert "gg_entry" in r and PBL.TILE_KEY in r
    for f in r["frames"]:
        if not f["tile"]["bars"]:
            continue
        srcs = [ln.get("src") for ln in f["tile"]["lines"]]
        assert srcs == ["gg"] * len(GG_LINES) + [PBL.SRC]
        assert f["tile"]["lines"][:len(GG_LINES)] == GG_LINES


def test_gg_is_byte_identical_with_pb_on_and_off(monkeypatch):
    monkeypatch.setattr(PL, "_gg_entry_section", lambda *a, **k: {SYM: gg_blk()})
    db = db_of([stored_doc()])
    on = rows_by(build(db))[SYM]
    monkeypatch.setattr(PBL, "ON", False)
    off = rows_by(build(db))[SYM]
    assert json.dumps(on["gg_entry"], sort_keys=True) == json.dumps(off["gg_entry"], sort_keys=True)
    for fo, ff in zip(on["frames"], off["frames"]):
        g_on = [ln for ln in fo["tile"]["lines"] if ln.get("src") == "gg"]
        g_off = [ln for ln in ff["tile"]["lines"] if ln.get("src") == "gg"]
        assert json.dumps(g_on, sort_keys=True) == json.dumps(g_off, sort_keys=True)
    assert PBL.TILE_KEY in on and PBL.TILE_KEY not in off


def test_the_only_poll_serves_the_same_block_and_lines():
    db = db_of([stored_doc()])
    full = rows_by(build(db))[SYM]
    poll = rows_by(build(db, only=[SYM]))[SYM]
    assert poll[PBL.TILE_KEY] == full[PBL.TILE_KEY]
    assert pb_lines_of(poll) == pb_lines_of(full)


def test_info_gains_exactly_the_board_words_while_a_row_is_served():
    out = build(db_of([stored_doc()]))
    assert out["info"] == dict(PL.info(), **PBL.board_words())
    assert set(out["info"]) - set(PL.info()) == {PBL.BOARD_TEXT_KEY, PBL.BOARD_TOGGLE_KEY}


def test_pass_is_one_call_with_the_same_arguments(monkeypatch):
    sd = state_doc(utc_naive(NOW - timedelta(seconds=30)))
    calls = []
    real = PL.pass_block

    def spy(*a, **k):
        calls.append((a, k))
        return real(*a, **k)
    monkeypatch.setattr(PL, "pass_block", spy)
    out = build(db_of([stored_doc()], state=sd))
    assert len(calls) == 1
    assert out["pass"] == real(sd, NOW, bool(out["in_window"])) and out["pass"]["stale"] is False


def test_on_off_whole_body_diff_is_only_the_pb_leaves(monkeypatch):
    monkeypatch.setattr(PL, "_gg_entry_section", lambda *a, **k: {SYM: gg_blk()})
    db = db_of([stored_doc(), stored_doc("TWO", pb=False)], symbols=[SYM, "TWO"])
    on = build(db)
    monkeypatch.setattr(PBL, "ON", False)
    off = build(db)
    paths = diff_paths(on, off)
    assert paths and all(any(p.match(x) for p in PB_PATHS) for x in paths), paths
    assert "info.pb_text" in paths and any(x.startswith("rows[0].pb_lines") for x in paths)
    assert not any(x.startswith("rows[1]") for x in paths)                   # the name with no block: no leaf


# ── payload: negatives ──────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_row_with_a_block_leaves_info_exactly_info():
    out = build(db_of([stored_doc(pb=False)]))
    assert out["info"] == PL.info() and not any_pb(out)


def test_NEGATIVE_a_row_with_no_stored_block_equals_the_baseline_lines(monkeypatch):
    db = db_of([stored_doc(), stored_doc("TWO", pb=False)], symbols=[SYM, "TWO"])
    on = rows_by(build(db))["TWO"]
    monkeypatch.setattr(PBL, "ON", False)
    off = rows_by(build(db))["TWO"]
    assert PBL.TILE_KEY not in on
    assert [f["tile"]["lines"] for f in on["frames"]] == [f["tile"]["lines"] for f in off["frames"]]


@pytest.mark.parametrize("how", ["stale", "from_session", "pending"])
def test_NEGATIVE_stale_other_session_and_pending_rows_get_nothing(how):
    d = stored_doc()
    if how == "stale":
        d["status"] = "failed"                                                # last good frames, served stale
    elif how == "from_session":
        d["session"] = PREV.isoformat()
    docs = [] if how == "pending" else [d]
    out = build(db_of(docs, symbols=[SYM]))
    r = rows_by(out)[SYM]
    assert {"stale": r["stale"], "from_session": r["from_session"] is not None,
            "pending": r["state"] == "pending"}[how]
    assert not any_pb(out) and out["info"] == PL.info()


def test_NEGATIVE_a_row_whose_frames_have_no_bars_draws_no_line():
    d = stored_doc()
    for t in d["frames"].values():
        t["bars"] = []
    out = build(db_of([d]))
    r = rows_by(out)[SYM]
    assert all(f["tile"]["lines"] == [] for f in r["frames"])
    assert PBL.TILE_KEY not in r and not any_pb(out)                          # spec §4.2: no bars → no key


def _pb_blk():
    return {"state": "ok", "lines": [{"price": 9.04, "label": "FVG", "src": PBL.SRC}]}


def test_apply_pb_lines_sets_the_key_only_when_a_frame_drew():
    tf = PBL.WATCH_DRAW_FRAMES[0]
    r = {"frames": [{"tf": tf, "tile": {"bars": [{"c": 1}], "lines": []}}]}
    PL._apply_pb_lines(r, _pb_blk())
    assert r[PBL.TILE_KEY] == {"state": "ok"} and r["frames"][0]["tile"]["lines"][-1]["price"] == 9.04


@pytest.mark.parametrize("frames", [
    [],                                                                       # no frames at all
    None,
    [{"tf": "TF0", "tile": {"bars": [], "lines": []}}],                       # empty bars
    [{"tf": "TF0", "tile": {"lines": []}}],                                   # bars missing
    [{"tf": "TF0", "tile": None}],                                            # no tile
    ["junk"],                                                                 # not a dict
    [{"tf": "not-a-draw-frame", "tile": {"bars": [{"c": 1}], "lines": []}}],  # bars, but tf not drawn
])
def test_NEGATIVE_apply_pb_lines_no_frame_drew_no_key(frames):
    tf = PBL.WATCH_DRAW_FRAMES[0]
    fr = copy.deepcopy(frames)
    if isinstance(fr, list):
        for f in fr:
            if isinstance(f, dict) and f.get("tf") == "TF0":
                f["tf"] = tf
    r = {"frames": fr}
    before = copy.deepcopy(r)
    PL._apply_pb_lines(r, _pb_blk())
    assert PBL.TILE_KEY not in r and r == before


def test_NEGATIVE_not_todays_session_serves_none_and_the_evening_board_does():
    db = db_of([stored_doc()])
    sat = datetime(2026, 11, 14, 12, 0, tzinfo=ET)                           # the next closed day → last session
    out = build(db, now=sat)
    assert out["is_today"] is False and rows_by(out)[SYM]["state"] == "ok"
    assert not any_pb(out) and out["info"] == PL.info()
    eve = at(S, 20, 30)                                                       # the session day, out of window
    out2 = build(db, now=eve)
    assert out2["is_today"] is True and out2["in_window"] is False
    assert PBL.TILE_KEY in rows_by(out2)[SYM]


def test_NEGATIVE_a_dead_loop_serves_none_but_gg_and_vprofile_stay(monkeypatch):
    monkeypatch.setattr(PL, "_gg_entry_section", lambda *a, **k: {SYM: gg_blk()})
    old = state_doc(utc_naive(NOW - timedelta(seconds=GC.GG1M_STALE_AFTER_SEC + 1)))
    out = build(db_of([stored_doc()], state=old))
    assert out["in_window"] is True and out["pass"]["stale"] is True
    r = rows_by(out)[SYM]
    assert not any_pb(out) and out["info"] == PL.info()
    assert "gg_entry" in r and r[VP.TILE_KEY] is not None
    fresh = state_doc(utc_naive(NOW - timedelta(seconds=GC.GG1M_STALE_AFTER_SEC - 1)))
    assert PBL.TILE_KEY in rows_by(build(db_of([stored_doc()], state=fresh)))[SYM]
    eve = at(S, 20, 30)
    old_eve = state_doc(utc_naive(eve - timedelta(seconds=GC.GG1M_STALE_AFTER_SEC + 600)))
    out3 = build(db_of([stored_doc()], state=old_eve), now=eve)
    assert out3["in_window"] is False and PBL.TILE_KEY in rows_by(out3)[SYM]


def test_NEGATIVE_a_stored_nan_block_serves_nothing_and_the_body_is_strict_json():
    d = stored_doc()
    for ln in d[PBL.TILE_KEY]["lines"]:
        ln["price"] = float("nan")
    out = build(db_of([d]))
    assert not any_pb(out)
    json.dumps(out, allow_nan=False, default=str)
    d2 = stored_doc()
    d2[PBL.TILE_KEY]["ref"] = math.inf
    out2 = build(db_of([d2]))
    assert not any_pb(out2)
    json.dumps(out2, allow_nan=False, default=str)


def test_NEGATIVE_a_raising_section_is_empty_with_one_warning_and_the_board_answers(monkeypatch, caplog):
    monkeypatch.setattr(PL, "_gg_entry_section", lambda *a, **k: {SYM: gg_blk()})
    db = db_of([stored_doc()])
    monkeypatch.setattr(PBL, "ON", False)
    base = build(db)
    monkeypatch.setattr(PBL, "ON", True)

    def boom(*a, **k):
        raise RuntimeError("served down")
    monkeypatch.setattr(PBL, "served", boom)
    caplog.set_level(logging.WARNING)
    out = build(db)
    assert out["state"] == "ok" and not any_pb(out)
    assert len(warns(caplog, SECTION_WARN)) == 1
    assert json.dumps(out, sort_keys=True, default=str) == json.dumps(base, sort_keys=True, default=str)
    assert PL._pb_lines_section([{"symbol": SYM, "state": "ok"}], {SYM: stored_doc()}, None, True) == ({}, {})


def test_NEGATIVE_a_board_words_fault_never_turns_the_board_into_error(monkeypatch, caplog):
    monkeypatch.setattr(PL, "_gg_entry_section", lambda *a, **k: {SYM: gg_blk()})
    db = db_of([stored_doc()])
    monkeypatch.setattr(PBL, "ON", False)
    base = build(db)
    monkeypatch.setattr(PBL, "ON", True)

    def boom():
        raise RuntimeError("words down")
    monkeypatch.setattr(PBL, "rules_line", boom)
    caplog.set_level(logging.WARNING)
    out = build(db)
    assert out["state"] == "ok" and not any_pb(out) and out["info"] == PL.info()
    assert len(warns(caplog, SECTION_WARN)) == 1
    r, rb = rows_by(out)[SYM], rows_by(base)[SYM]
    assert r["gg_entry"] == rb["gg_entry"] and r[VP.TILE_KEY] == rb[VP.TILE_KEY]
    assert json.dumps(out, sort_keys=True, default=str) == json.dumps(base, sort_keys=True, default=str)


def test_NEGATIVE_board_words_empty_serves_nothing_and_logs_nothing(monkeypatch, caplog):
    monkeypatch.setattr(PBL, "board_words", lambda: {})
    caplog.set_level(logging.WARNING)
    out = build(db_of([stored_doc()]))
    assert out["state"] == "ok" and not any_pb(out) and out["info"] == PL.info()
    assert warns(caplog, SECTION_WARN) == []


def test_NEGATIVE_switch_off_body_equals_a_store_with_no_block(monkeypatch):
    monkeypatch.setattr(PBL, "ON", False)
    a = build(db_of([stored_doc()]))
    b = build(db_of([stored_doc(pb=False)]))
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
    assert not any_pb(a) and a["info"] == PL.info()


def test_NEGATIVE_the_get_adds_no_store_read_on_or_off(monkeypatch):
    rec_on, rec_off = [], []
    build(db_of([stored_doc()], rec=rec_on))
    monkeypatch.setattr(PBL, "ON", False)
    build(db_of([stored_doc()], rec=rec_off))
    assert rec_on == rec_off and rec_on


def test_NEGATIVE_the_get_never_computes_a_block(monkeypatch):
    def no(*a, **k):
        raise AssertionError("the GET must never compute a pullback block")
    db = db_of([stored_doc()])                                                # the loop's write, BEFORE the GET
    monkeypatch.setattr(PBL, "tile_block", no)
    monkeypatch.setattr(PBL, "compute", no)
    out = build(db)
    assert PBL.TILE_KEY in rows_by(out)[SYM]


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_source_guard_build_makes_no_unfenced_pb_call():
    src = inspect.getsource(PL._build)
    for bad in ("PBL.board_words(", "PBL.rules_line(", "PBL.toggle_words(", "PBL.served(", "PBL.tile_block("):
        assert bad not in src
    assert re.findall(r"PBL\.\w+", src) == ["PBL.TILE_KEY"]
    assert "_pb_lines_section(" in src and "_apply_pb_lines(" in src and "pb_words" in src


def test_source_order_the_two_pb_lines_sit_right_after_the_gg_lines():
    src = inspect.getsource(PL._build)
    gg = src.index("gg_by = _gg_entry_section(")
    pb = src.index("pb_by, pb_words = _pb_lines_section(")
    assert gg < pb and src[gg:pb].count("\n") == 1
    ag = src.index("_apply_gg_entry(r, gg_by.get(r[\"symbol\"]))")
    ap = src.index("_apply_pb_lines(r, pb_by.get(r[\"symbol\"]))")
    assert ag < ap and src[ag:ap].count("\n") == 1
    lv = src.index("_apply_levels(r, levels_by.get(r[\"symbol\"]))")
    assert src[lv:ag].count("\n") == 1                                         # GG's own pin still holds
    assert src.count("pass_block(") == 1 and '"pass": pass_out' in src
    loop_end = src.index("pb_any = any(PBL.TILE_KEY in r for r in rows)")
    assert ap < loop_end < src.index("_sections(rows") < src.index('out["info"].update(pb_words)')


def test_source_guard_no_gg_function_body_moved():
    import hashlib
    want = {"_gg_entry_section": "df84a33e30f2c6b0", "_gg_line_ok": "4c68d8a42ce846f3",
            "_apply_gg_entry": "91cc463fc80c00c6", "_apply_levels": "8ac663c01c263390"}
    got = {k: hashlib.sha256(inspect.getsource(getattr(PL, k)).encode()).hexdigest()[:16] for k in want}
    assert got == want
    src = inspect.getsource(PL.info)
    assert "pb_" not in src and "PBL" not in src
