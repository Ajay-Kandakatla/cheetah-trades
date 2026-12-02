"""🎯 GG's own entry on every 👀 Watch card — the PAYLOAD WIRE (spec ggentry rev 2 §3.5 / §4.2, be-wire, 2026-12-02).

Ajay 2026-12-02, verbatim: "Like stem for example looks really good  to enter but pull back is what GG rules say.. Show
me GG based entry atleast So I stay away".

Pins the seam only: `payload._gg_entry_section` hands the module ONLY rows that are `ok` with `from_session is None`
(the row's own session rule [C9c]) plus the stale set and the board's `tags_by`; `_apply_gg_entry` serves the block
minus `lines` under `row["gg_entry"]` and APPENDS copies of the lines to every frame that has bars. The module is a
FAKE installed in sys.modules (no dependency on the engine file). NEGATIVES: off / raising / junk / pending / another
session / placeholder frame / junk lines / no block / info+legend+sections untouched / no new read [C2].
"""
from __future__ import annotations

import copy
import inspect
import json
import logging
import sys
import types
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import payload as PL
from tests.test_gajjala_store import FakeColl

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 11, 13, 10, 30, tzinfo=ET)          # a Friday, inside the window
SESSION = "2026-11-13"
OTHER = "2026-11-12"
WARN_TEXT = "GG entry section unavailable"
LINES = [{"price": 1.56, "label": "🎾 GG trigger 1.56", "tone": "gg_level", "text": "1.56", "src": "gg",
          "setup": "reversal_squeeze", "kind": "trigger"},
         {"price": 1.43, "label": "🎾 stop 1.43", "tone": "stop", "text": "1.43", "src": "gg",
          "setup": "reversal_squeeze", "kind": "stop"},
         {"price": 1.84, "label": "💋 GG trigger 1.84", "tone": "gg_level", "text": "1.84", "src": "gg",
          "setup": "kiss_fly", "kind": "trigger", "ctx": True}]


def blk(sym="A", lines=None):
    return {"state": "broke", "tone": "warn", "side": "over", "text": f"🎾 broke — not A+ · {sym}",
            "title": f"🎾 broke — not A+ · {sym}", "rows": ["row"], "note": "note", "as_of": "10:15", "stale": False,
            "last": 1.87, "last_text": "1.87", "pct_text": "+19.9%", "items": [{"setup": "reversal_squeeze"}],
            "lines": copy.deepcopy(LINES if lines is None else lines)}


class Fake:
    """The GG-entry module as a fake: records every `section` call; `ret` is what it returns (or raises)."""

    def __init__(self, ret=None, on=True, exc=None):
        self.ON = on
        self.ret = ret
        self.exc = exc
        self.calls = []

    def section(self, *args, **kw):
        self.calls.append((args, kw))
        if self.exc is not None:
            raise self.exc
        return copy.deepcopy(self.ret)


class RecColl(FakeColl):
    """FakeColl that records every read (method, filter, projection)."""

    def __init__(self, docs=None, log_=None):
        super().__init__(docs)
        self.log = log_ if log_ is not None else []

    def find(self, q=None, projection=None):
        self.log.append(("find", copy.deepcopy(q), copy.deepcopy(projection)))
        return super().find(q, projection)

    def find_one(self, q=None, projection=None):
        self.log.append(("find_one", copy.deepcopy(q), copy.deepcopy(projection)))
        return super().find_one(q, projection)


def bar(c=1.5):
    return {"t": f"{SESSION} 10:01", "o": c, "h": c, "l": c, "c": c, "v": 100}


def tile(sym, session=SESSION, status="loaded", frames=None, no_session=False):
    fr = frames if frames is not None else {"1m": {"tf": "1m", "bars": [bar()]}, "5m": {"tf": "5m", "bars": [bar()]},
                                            "15m": {"tf": "15m", "bars": [bar()]}}
    d = {"_id": sym, "symbol": sym, "status": status, "session": session, "at": datetime(2026, 11, 13, 15, 29),
         "loaded_at": datetime(2026, 11, 13, 15, 29), "frames": fr}
    if no_session:
        d.pop("session")
    return d


def db_of(symbols, tiles, rec=None):
    mk = (lambda docs: RecColl(docs, rec)) if rec is not None else FakeColl
    return {C.COLL_LIST: mk([{"_id": C.LIST_DOC_ID, "symbols": list(symbols)}]), C.COLL_TILES: mk(list(tiles)),
            C.COLL_ALERTS: mk([]), C.COLL_STATE: mk([])}


def tags_of(names):
    return {s: {"setups": [{"setup": "reversal_squeeze", "label": "🎾 reversal", "state": "partial",
                            "state_label": "partial · UNMEASURED", "gg_like": None}]} for s in names}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE, types.SimpleNamespace(
        section=lambda *a, **k: {}, legend=lambda: [], rules_line=lambda: ""))
    tags = types.SimpleNamespace(section=lambda names, session, is_today: tags_of(names))
    monkeypatch.setitem(sys.modules, PL.TAGS_MODULE, tags)
    monkeypatch.setitem(sys.modules, PL.FLOAT_MODULE, types.SimpleNamespace(section=lambda *a, **k: {}))


def install(monkeypatch, fake):
    monkeypatch.setitem(sys.modules, PL.GG_ENTRY_MODULE, fake)
    return fake


def build(db, only=None):
    return PL.build(NOW, db=db, only=only)


def rows_by(out):
    return {r["symbol"]: r for r in out["rows"]}


def warns(caplog):
    return [r for r in caplog.records if r.levelno == logging.WARNING and WARN_TEXT in r.getMessage()]


def served_lines(r):
    return [f["tile"]["lines"] for f in r["frames"]]


# ── constants ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_constants_and_the_two_call_lines_sit_right_after_the_levels_lines():
    assert PL.GG_ENTRY_MODULE == "chart_maps.gajjala_watch.gg_entry"
    assert PL.GG_ENTRY_KEY == "gg_entry"
    src = inspect.getsource(PL._build)
    lv = src.index("levels_by = _levels_section(")
    gg = src.index("gg_by = _gg_entry_section(rows, tiles, siso, now, in_window, tags_by)")
    tg = src.index("tags_by = _tags_section(")
    assert tg < lv < gg
    ap = src.index("_apply_levels(r, levels_by.get(r[\"symbol\"]))")
    ag = src.index("_apply_gg_entry(r, gg_by.get(r[\"symbol\"]))")
    assert gg < ap < ag
    assert src[ap:ag].count("\n") == 1                         # the very next line


# ── positives ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_1_block_minus_lines_on_the_row_and_line_copies_on_every_frame_with_bars(monkeypatch):
    fake = install(monkeypatch, Fake({"A": blk("A")}))
    out = build(db_of(["A"], [tile("A")]))
    r = rows_by(out)["A"]
    want = {k: v for k, v in blk("A").items() if k != "lines"}
    assert r[PL.GG_ENTRY_KEY] == want and "lines" not in r[PL.GG_ENTRY_KEY]
    assert len(fake.calls) == 1
    frames = r["frames"]
    assert [f["tf"] for f in frames] == [tf for tf, _r in C.FRAMES]
    for f in frames:
        assert f["tile"]["bars"] and f["tile"]["lines"] == LINES
    assert frames[1]["tile"]["lines"][2]["ctx"] is True and "ctx" not in frames[1]["tile"]["lines"][0]
    frames[0]["tile"]["lines"][0]["label"] = "MUTATED"         # copies: one frame's edit never reaches another
    assert frames[1]["tile"]["lines"][0]["label"] == LINES[0]["label"]
    assert frames[0]["tile"]["lines"][0] is not frames[1]["tile"]["lines"][0]
    json.dumps(out, default=str, allow_nan=False)


def test_1b_the_block_dict_handed_in_is_never_mutated():
    b = blk("A")
    before = copy.deepcopy(b)
    r = {"symbol": "A", "state": "ok", "from_session": None,
         "frames": [{"tile": {"bars": [bar()], "lines": []}}, {"tile": {"bars": [bar()], "lines": []}}]}
    PL._apply_gg_entry(r, b)
    assert b == before
    r["frames"][0]["tile"]["lines"][0]["price"] = 9.0
    assert b["lines"][0]["price"] == 1.56 and r["gg_entry"]["items"] == before["items"]


def test_2_the_only_poll_gets_the_same_block_and_lines(monkeypatch):
    install(monkeypatch, Fake({"A": blk("A"), "B": blk("B")}))
    db = db_of(["A", "B"], [tile("A"), tile("B")])
    full = rows_by(build(db))
    poll = build(db, only=["A"])
    assert [r["symbol"] for r in poll["rows"]] == ["A"]
    r = poll["rows"][0]
    assert r[PL.GG_ENTRY_KEY] == full["A"][PL.GG_ENTRY_KEY] == {k: v for k, v in blk("A").items() if k != "lines"}
    assert served_lines(r) == served_lines(full["A"]) == [LINES] * len(C.FRAMES)


def test_3_section_receives_ok_current_names_in_row_order_the_stale_set_and_tags_by(monkeypatch):
    fake = install(monkeypatch, Fake({}))
    docs = [tile("A"), tile("B", session=OTHER), tile("D", status="over_budget"), tile("E", no_session=True),
            tile("F", status="failed", frames={})]
    out = build(db_of(["A", "B", "C", "D", "E", "F"], docs))
    assert len(fake.calls) == 1
    args, kw = fake.calls[0]
    assert kw == {} and len(args) == 7
    names, tiles, siso, now, in_window, stale, tags = args
    order = [r["symbol"] for r in out["rows"] if r["state"] == "ok" and r["from_session"] is None]
    st = rows_by(out)
    assert st["B"]["state"] == "ok" and st["B"]["from_session"] == OTHER
    assert st["C"]["state"] == "pending" and st["F"]["state"] == "failed" and st["D"]["stale"] is True
    assert sorted(names) == ["A", "D", "E"] and set(order) == {"A", "D", "E"}
    assert names == ["A", "D", "E"]                             # his list order (no `added` stamps) = the row order
    assert set(tiles) == {"A", "B", "D", "E", "F"} and tiles["A"]["_id"] == "A"
    assert siso == SESSION and now == NOW
    assert in_window is True and type(in_window) is bool
    assert type(stale) is frozenset and stale == frozenset({"D"})
    assert type(tags) is dict and tags == tags_of(["A", "B", "C", "D", "E", "F"])
    assert tags == {r["symbol"]: r["tags"] for r in out["rows"]}       # each row's `tags` is its value


def test_4_pre_existing_tile_lines_are_kept_append_never_replace():
    pre = {"price": 2.0, "label": "pre", "tone": "key"}
    r = {"symbol": "A", "state": "ok", "from_session": None,
         "frames": [{"tile": {"bars": [bar()], "lines": [dict(pre)]}}, {"tile": {"bars": [bar()], "lines": []}}]}
    PL._apply_gg_entry(r, blk("A"))
    assert r["frames"][0]["tile"]["lines"] == [pre] + LINES
    assert r["frames"][1]["tile"]["lines"] == LINES


def test_5_C9c_a_tile_with_no_session_key_is_ok_current_and_gets_its_block(monkeypatch):
    fake = install(monkeypatch, Fake({"E": blk("E")}))
    out = build(db_of(["E"], [tile("E", no_session=True)]))
    r = out["rows"][0]
    assert r["state"] == "ok" and r["from_session"] is None
    assert fake.calls[0][0][0] == ["E"]
    assert r[PL.GG_ENTRY_KEY]["text"].endswith("E") and served_lines(r) == [LINES] * len(C.FRAMES)


# ── NEGATIVES ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("on", [False, None, 0, "missing"])
def test_N1_off_no_key_no_lines_section_never_called(monkeypatch, on):
    fake = Fake({"A": blk("A")}, on=on)
    if on == "missing":
        fake = types.SimpleNamespace(section=fake.section, calls=fake.calls)
    install(monkeypatch, fake)
    out = build(db_of(["A"], [tile("A")]))
    r = out["rows"][0]
    assert PL.GG_ENTRY_KEY not in r
    assert all(ls == [] for ls in served_lines(r))
    assert fake.calls == []


def test_N2_a_raising_section_equals_the_baseline_build_plus_one_warning(monkeypatch, caplog):
    db = db_of(["A", "B"], [tile("A"), tile("B")])
    install(monkeypatch, Fake({"A": blk("A")}, on=False))
    base = build(db)
    monkeypatch.setitem(sys.modules, PL.GG_ENTRY_MODULE, None)        # absent + un-importable
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        absent = build(db)
    assert absent == base and len(warns(caplog)) == 1
    install(monkeypatch, Fake({"A": blk("A")}, exc=RuntimeError("boom")))
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        out = build(db)
    assert out == base
    assert len(warns(caplog)) == 1 and warns(caplog)[0].getMessage().endswith("RuntimeError")
    assert all(PL.GG_ENTRY_KEY not in r for r in out["rows"])


@pytest.mark.parametrize("ret", [["A"], None, "A", 3, {"A": ["junk"]}, {"A": None}, {"A": "text"}, {"A": 7}])
def test_N3_a_non_dict_section_or_a_non_dict_block_is_ignored(monkeypatch, ret):
    install(monkeypatch, Fake(ret))
    out = build(db_of(["A"], [tile("A")]))
    r = out["rows"][0]
    assert PL.GG_ENTRY_KEY not in r and all(ls == [] for ls in served_lines(r))


def test_N4_pending_and_failed_rows_are_not_named_and_get_no_key(monkeypatch):
    fake = install(monkeypatch, Fake({s: blk(s) for s in "ACF"}))
    out = build(db_of(["A", "C", "F"], [tile("A"), tile("F", status="failed", frames={})]))
    st = rows_by(out)
    assert fake.calls[0][0][0] == ["A"]
    assert st["C"]["state"] == "pending" and PL.GG_ENTRY_KEY not in st["C"]
    assert st["F"]["state"] == "failed" and PL.GG_ENTRY_KEY not in st["F"]
    assert PL.GG_ENTRY_KEY in st["A"]


def test_N4b_a_board_whose_rows_are_all_pending_never_calls_section(monkeypatch):
    fake = install(monkeypatch, Fake({"A": blk("A"), "B": blk("B")}))
    out = build(db_of(["A", "B"], []))
    assert all(r["state"] == "pending" for r in out["rows"])
    assert fake.calls == [] and all(PL.GG_ENTRY_KEY not in r for r in out["rows"])


def test_N5_another_sessions_row_is_not_named_and_a_block_for_it_anyway_is_dropped(monkeypatch):
    fake = install(monkeypatch, Fake({"A": blk("A"), "B": blk("B")}))
    out = build(db_of(["A", "B"], [tile("A"), tile("B", session=OTHER)]))
    st = rows_by(out)
    assert fake.calls[0][0][0] == ["A"]
    assert st["B"]["from_session"] == OTHER
    assert PL.GG_ENTRY_KEY not in st["B"] and all(ls == [] for ls in served_lines(st["B"]))
    assert PL.GG_ENTRY_KEY in st["A"]


def test_N5b_apply_directly_on_a_non_ok_or_other_session_row_leaves_it_untouched():
    for r in ({"symbol": "A", "state": "ok", "from_session": OTHER, "frames": [{"tile": {"bars": [bar()], "lines": []}}]},
              {"symbol": "A", "state": "pending", "from_session": None, "frames": []},
              {"symbol": "A", "state": "failed", "from_session": None, "frames": []}):
        before = copy.deepcopy(r)
        PL._apply_gg_entry(r, blk("A"))
        assert r == before


def test_N6_a_placeholder_frame_keeps_empty_lines(monkeypatch):
    install(monkeypatch, Fake({"A": blk("A"), "B": blk("B")}))
    a = tile("A", frames={"1m": {"tf": "1m", "bars": [bar()]}, "5m": {"tf": "5m", "bars": [bar()]},
                          "15m": {"tf": "15m", "bars": []}})                       # no closed 15-min bar yet
    b = tile("B", frames={"1m": {"tf": "1m", "bars": [bar()]}})                     # 5m / 15m not stored → pending
    st = rows_by(build(db_of(["A", "B"], [a, b])))
    fa = {f["tf"]: f["tile"]["lines"] for f in st["A"]["frames"]}
    assert fa == {"1m": LINES, "5m": LINES, "15m": []}
    fb = {f["tf"]: f["tile"]["lines"] for f in st["B"]["frames"]}
    assert fb == {"1m": LINES, "5m": [], "15m": []}


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), float("-inf"), 0, 0.0, -1.2, True, False, "1.5"])
def test_N7_a_junk_line_is_dropped_at_apply_the_others_kept(bad):
    good = dict(LINES[0])
    junk = dict(LINES[1], price=bad)
    r = {"symbol": "A", "state": "ok", "from_session": None, "frames": [{"tile": {"bars": [bar()], "lines": []}}]}
    PL._apply_gg_entry(r, blk("A", lines=[junk, good, "not a dict", None, 5, {"label": "no price"}]))
    assert r["frames"][0]["tile"]["lines"] == [good]
    json.dumps(r, allow_nan=False)


def test_N7b_every_line_junk_serves_the_block_and_no_line():
    r = {"symbol": "A", "state": "ok", "from_session": None, "frames": [{"tile": {"bars": [bar()], "lines": []}}]}
    PL._apply_gg_entry(r, blk("A", lines=[{"price": True}, {"price": None}]))
    assert r["gg_entry"]["state"] == "broke" and r["frames"][0]["tile"]["lines"] == []
    r2 = {"symbol": "A", "state": "ok", "from_session": None, "frames": [{"tile": {"bars": [bar()], "lines": []}}]}
    PL._apply_gg_entry(r2, dict(blk("A"), lines="junk"))
    assert "lines" not in r2["gg_entry"] and r2["frames"][0]["tile"]["lines"] == []


def test_N8_a_name_with_no_block_has_no_key_and_equals_the_baseline_row(monkeypatch):
    db = db_of(["A", "B"], [tile("A"), tile("B")])
    install(monkeypatch, Fake({}, on=False))
    base = rows_by(build(db))
    install(monkeypatch, Fake({"A": blk("A")}))
    st = rows_by(build(db))
    assert PL.GG_ENTRY_KEY not in st["B"] and st["B"] == base["B"]
    assert PL.GG_ENTRY_KEY in st["A"] and st["A"] != base["A"]
    assert {k: v for k, v in st["A"].items() if k not in (PL.GG_ENTRY_KEY, "frames")} == \
        {k: v for k, v in base["A"].items() if k != "frames"}


@pytest.mark.parametrize("only", [None, ["A"]])
def test_N9_info_legend_sections_and_every_top_level_key_equal_the_baseline(monkeypatch, only):
    db = db_of(["A", "B"], [tile("A"), tile("B")])
    install(monkeypatch, Fake({}, on=False))
    base = build(db, only=only)
    install(monkeypatch, Fake({"A": blk("A"), "B": blk("B")}))
    got = build(db, only=only)
    install(monkeypatch, Fake({}))
    empty = build(db, only=only)
    assert set(got) == set(base) == set(empty)
    for k in base:
        if k != "rows":
            assert got[k] == base[k] == empty[k], k
    assert got["info"] == PL.info() and got["legend"] == PL.legend()
    assert empty == base
    assert all(PL.GG_ENTRY_KEY in r for r in got["rows"])


def test_N10_C2_payload_adds_no_read_of_its_own(monkeypatch):
    def reads(fake):
        install(monkeypatch, fake)
        rec = []
        build(db_of(["A", "B"], [tile("A"), tile("B")], rec=rec))
        return rec
    off = reads(Fake({"A": blk("A")}, on=False))
    on = reads(Fake({"A": blk("A"), "B": blk("B")}))
    assert off and on == off


def test_N_section_direct_tags_by_not_a_dict_is_handed_as_an_empty_dict(monkeypatch):
    fake = install(monkeypatch, Fake({}))
    rows = [{"symbol": "A", "state": "ok", "from_session": None, "stale": False}, "junk", None]
    assert PL._gg_entry_section(rows, {}, SESSION, NOW, 1, None) == {}
    names, _t, _s, _n, iw, stale, tags = fake.calls[0][0]
    assert names == ["A"] and iw is True and stale == frozenset() and tags == {}


def test_N_section_direct_no_rows_never_calls(monkeypatch):
    fake = install(monkeypatch, Fake({"A": blk("A")}))
    assert PL._gg_entry_section([], {}, SESSION, NOW, True, {}) == {}
    assert PL._gg_entry_section([{"symbol": "A", "state": "ok", "from_session": OTHER}], {}, SESSION, NOW, True,
                                {}) == {}
    assert fake.calls == []
