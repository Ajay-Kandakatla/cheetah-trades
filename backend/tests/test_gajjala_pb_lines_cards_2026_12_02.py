"""📍 Pullback lines on the 🚩 cards — the GG5 pass stores the block, the board serves it (spec pblines rev 5 §3.3, WP be-gg,
2026-12-02).

Ajay 2026-12-02: "Watch, ⤢ and 🚩 cards". 🔴 Outside Gajjala's playbook · display only · UNMEASURED · not proven better
than GG's entry. The engine (chart_maps/gajjala_watch/pb_lines.py) is another package's; this file pins ONLY the wiring:
  run.py — `_pb_lines_into` stores the block on the GG5 read doc (the key only when there is a line), AFTER `gg_like`
           and BEFORE `upsert_read`; never in ctx / alert_ctx / pot_ctx; a fault is logged ONCE per pass.
  tab.py — `_pb_lines_tag` through `_soft` on the five setup subs + 🧠 (GG5) only; stale = not is_today or pass.stale.
NEGATIVES: 🧪 Audited, GG1, the 📋 table, premarket / postmarket get none; a stale pass or a past session serves none;
a NaN block serves none; a board-words fault leaves `out` byte-equal plus ONE warning (C6); OFF = the baseline.
"""
from __future__ import annotations

import ast
import copy
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import chart_maps.gajjala_watch as WPKG
from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import bars as B
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import run as RUN
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import pb_lines as PBL
from tests import test_gajjala_run_1m_2026_10_27 as T1M
from tests.gg_feed_pin import feed_pinned
from tests.test_gajjala_audited_pass import gga_store
from tests.test_gajjala_run import NOW, PREV, PRIOR_1M, S, Rec, at, make_deps, minutes_from_5m, snap_row
from tests.test_gajjala_store import fake_store
from tests.test_gajjala_variant_gg5_identity import scenario

ET = ZoneInfo("America/New_York")
ROOT = Path(__file__).resolve().parents[1]
BOARD_AT = at(10, 42)                                   # the 10:41 cron pass is fresh, today's session, in window
CARD_SUBS = tuple(GC.SETUPS) + (GC.POTENTIAL_SUB,)
SENTINEL = "PB-SENTINEL-10:40"
FIXED = {"frame": "5m", "as_of_bar_t": "2026-10-13 10:40", "ref": 11.2, "ref_t": SENTINEL, "ref_frame": "5m",
         "lines": [{"kind": "fvg", "price": 10.5, "stop": 10.2, "stop_kind": "gap_bottom", "gap_status": "active",
                    "dist_pct": 6.25, "risk_pct": 2.857, "now_r": 2.333}]}


def _line(kind, price, stop, ref, gap_status):
    return {"kind": kind, "price": price, "stop": stop, "stop_kind": "gap_bottom" if kind == "fvg" else "manipulation_low",
            "gap_status": gap_status, "dist_pct": (ref - price) / ref * 100, "risk_pct": (price - stop) / price * 100,
            "now_r": LG.r_past(price, stop, ref)}


def stored_block(ref=11.2) -> dict:
    """A valid stored block (STORED_KEYS / LINE_KEYS), two lines: FVG 10.50 / 10.20 and AMD 9.80 / 9.50."""
    return {"frame": "5m", "as_of_bar_t": "2026-10-13 10:40", "ref": ref, "ref_t": "10:40", "ref_frame": "5m",
            "lines": [_line("fvg", 10.5, 10.2, ref, "active"), _line("amd", 9.8, 9.5, ref, None)]}


@pytest.fixture(autouse=True)
def _hermetic(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    from chart_maps.gajjala import run_1m as R1
    monkeypatch.setattr(R1, "spawn_loop", lambda *a, **k: True)
    monkeypatch.setattr(PBL, "_WARNED", set())


def _has_key(o, key=PBL.TILE_KEY) -> bool:
    if isinstance(o, dict):
        return key in o or any(_has_key(v, key) for v in o.values())
    if isinstance(o, (list, tuple)):
        return any(_has_key(v, key) for v in o)
    return False


def _pb_lines_anywhere(o) -> bool:
    if isinstance(o, dict):
        if o.get("src") == PBL.SRC:
            return True
        return any(_pb_lines_anywhere(v) for v in o.values())
    if isinstance(o, (list, tuple)):
        return any(_pb_lines_anywhere(v) for v in o)
    return False


def _carries_pb(b) -> bool:
    return (_has_key(b) or _pb_lines_anywhere(b) or PBL.BOARD_TEXT_KEY in b or PBL.BOARD_TOGGLE_KEY in b)


def _reads(st):
    return {d["symbol"]: d for d in st.reads(S)}


def _fixed_tile_block(calls=None):
    def tile_block(fr):
        if calls is not None:
            calls.append(fr)
        return copy.deepcopy(FIXED)
    return tile_block


def _raise(*a, **k):
    raise RuntimeError("pb engine down")


# ── run.py — the pass stores the block ────────────────────────────────────────────────────────────────────────────
def _spy(monkeypatch, mod):
    seen = []
    real = mod.run_pass

    def run_pass(*a, **k):
        seen.append(copy.deepcopy(k.get("ctx")))
        return real(*a, **k)
    monkeypatch.setattr(mod, "run_pass", run_pass)
    return seen


def _strip_doc(d):
    return {k: v for k, v in d.items() if k not in ("_id", PBL.TILE_KEY)}


def test_every_gg5_read_doc_stores_the_block_and_nothing_reaches_the_push_ctx(monkeypatch):
    monkeypatch.setattr(PBL, "tile_block", _fixed_tile_block())
    al, pt = _spy(monkeypatch, AL), _spy(monkeypatch, PT)
    rows = {"GGA": snap_row(11.2, 8.0), "GGB": snap_row(11.0, 8.0)}
    st = fake_store()
    out = RUN.run_pass(NOW, store=st, deps=make_deps(rows=rows)[0])
    assert out["errors"] == [] and out["status"] == "ok"
    docs = _reads(st)
    assert set(docs) == {"GGA", "GGB"}
    for sym, doc in docs.items():
        assert doc[PBL.TILE_KEY] == FIXED, sym
        assert not _has_key(doc["ctx"]) and SENTINEL not in json.dumps(doc["ctx"], default=str), sym
    # NEGATIVE: nothing 📍 in alert_ctx / pot_ctx (the push gates' kwargs)
    assert al and pt
    for ctx in al + pt:
        assert not _has_key(ctx) and SENTINEL not in json.dumps(ctx, default=str)
    # gg_like (and every other key) byte-equal to the same pass with 📍 OFF
    monkeypatch.setattr(PBL, "ON", False)
    st_off = fake_store()
    out_off = RUN.run_pass(NOW, store=st_off, deps=make_deps(rows=rows)[0])
    assert out_off == out
    off = _reads(st_off)
    for sym, doc in docs.items():
        assert PBL.TILE_KEY not in off[sym]
        assert json.dumps(doc["gg_like"], sort_keys=True) == json.dumps(off[sym]["gg_like"], sort_keys=True)
        assert json.dumps(_strip_doc(doc), sort_keys=True, default=str) == \
            json.dumps(_strip_doc(off[sym]), sort_keys=True, default=str)


def test_the_block_is_computed_after_gg_like_and_before_upsert_read(monkeypatch):
    seen = []
    real_upsert = ST.GajjalaStore.upsert_read

    def tile_block(fr):
        seen.append("pb")
        return copy.deepcopy(FIXED)

    def upsert_read(self, session, sym, doc, now=None):
        seen.append(("upsert", PBL.TILE_KEY in doc, "gg_like" in doc))
        return real_upsert(self, session, sym, doc, now=now)
    monkeypatch.setattr(PBL, "tile_block", tile_block)
    monkeypatch.setattr(ST.GajjalaStore, "upsert_read", upsert_read)
    RUN.run_pass(NOW, store=fake_store(), deps=make_deps(rows={"GGA": snap_row(11.2, 8.0)})[0])
    i = seen.index("pb")
    assert seen[i + 1] == ("upsert", True, True)
    src = Path(RUN.__file__).read_text()
    assert src.index("rdoc[\"gg_like\"] = gl") < src.index("_pb_lines_into(rdoc, fr, s, pb_log)") < \
        src.index("st.upsert_read(session, s, rdoc, now=now)")


# The real engine: a pulled-back 5-min day with one bullish gap (bars 2 / 4: low 11.05 > high 10.80), now 10:36.
PB_5M = [
    (10.00, 10.10, 9.90, 10.05, 600_000),
    (10.05, 10.50, 10.00, 10.45, 600_000),
    (10.45, 10.80, 10.30, 10.70, 600_000),
    (10.70, 11.20, 10.60, 11.10, 600_000),
    (11.10, 11.60, 11.05, 11.50, 600_000),              # the newest 3-candle swing high 11.60
    (11.50, 11.55, 11.20, 11.30, 600_000),
    (11.30, 11.35, 11.15, 11.25, 600_000),              # now = the 10:35 5-min close 11.25 (< 11.60: pulled back)
]
PB_NOW = at(10, 36)


def test_the_real_engine_reads_the_5m_frame_of_the_pass(monkeypatch):
    today = minutes_from_5m(PB_5M, S, "10:00")

    def load(sym, day):
        return PRIOR_1M.copy() if day == PREV else today.copy()
    st = fake_store()
    out = RUN.run_pass(PB_NOW, store=st, deps=make_deps(rows={"GGA": snap_row(11.25, 8.0, when=at(10, 35))},
                                                       load=load)[0])
    assert out["errors"] == []
    doc = st.get_read(S, "GGA")
    blk = doc[PBL.TILE_KEY]
    fr = B.build_frames("GGA", S, PB_NOW, PRIOR_1M, today)
    F5 = fr.frame("5m")
    assert blk == PBL.tile_block(fr)
    assert blk["ref_frame"] == "5m" and blk["frame"] == PBL.ENGINE_FRAME
    assert blk["ref"] == F5.c[F5.today.stop - 1] == 11.25                # the 5-min last close, never the 15-min
    assert blk["as_of_bar_t"] == doc["as_of_bar_t5"]
    assert [(ln["kind"], ln["price"], ln["stop"]) for ln in blk["lines"]] == [("fvg", 11.05, 10.80)]
    assert not _has_key(doc["ctx"])


def test_NEGATIVE_a_none_block_adds_no_key(monkeypatch):
    monkeypatch.setattr(PBL, "tile_block", lambda fr: None)
    st = fake_store()
    RUN.run_pass(NOW, store=st, deps=make_deps(rows={"GGA": snap_row(11.2, 8.0), "GGB": snap_row(11.0, 8.0)})[0])
    docs = _reads(st)
    assert docs and all(PBL.TILE_KEY not in d for d in docs.values())


def _three_rows():
    return {"GGA": snap_row(11.2, 8.0), "GGB": snap_row(11.0, 8.0), "GGC": snap_row(11.1, 8.0)}


def test_NEGATIVE_a_raising_engine_adds_no_key_and_logs_once_across_three_names(monkeypatch, caplog):
    monkeypatch.setattr(PBL, "tile_block", _raise)
    st = fake_store()
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala.run"):
        out = RUN.run_pass(NOW, store=st, deps=make_deps(rows=_three_rows())[0])
    assert out["errors"] == [] and out["status"] == "ok"
    docs = _reads(st)
    assert len(docs) == 3
    assert all(PBL.TILE_KEY not in d for d in docs.values())
    assert len([r for r in caplog.records if "pullback lines failed" in r.getMessage()]) == 1


def test_NEGATIVE_off_never_calls_the_engine(monkeypatch):
    calls = []
    monkeypatch.setattr(PBL, "tile_block", _fixed_tile_block(calls))
    monkeypatch.setattr(PBL, "ON", False)
    st = fake_store()
    RUN.run_pass(NOW, store=st, deps=make_deps(rows=_three_rows())[0])
    assert calls == []
    assert all(PBL.TILE_KEY not in d for d in _reads(st).values())


def test_NEGATIVE_an_import_failure_adds_no_key_and_logs_once(monkeypatch, caplog):
    monkeypatch.delattr(WPKG, "pb_lines")
    monkeypatch.setitem(sys.modules, "chart_maps.gajjala_watch.pb_lines", None)
    st = fake_store()
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala.run"):
        out = RUN.run_pass(NOW, store=st, deps=make_deps(rows=_three_rows())[0])
    assert out["errors"] == [] and out["status"] == "ok"
    docs = _reads(st)
    assert len(docs) == 3 and all(PBL.TILE_KEY not in d for d in docs.values())
    assert len([r for r in caplog.records if "pullback lines failed" in r.getMessage()]) == 1


def test_NEGATIVE_the_gg1_pass_never_stores_the_key(monkeypatch):
    calls = []
    monkeypatch.setattr(PBL, "tile_block", _fixed_tile_block(calls))
    monkeypatch.setattr(GC, "GAJJALA_1M_ENABLED", True)               # the retired page, run as it ran (bases test)
    db, _shared, st = T1M.world(monkeypatch)
    out = T1M.R1.run_iteration(T1M.NOW, store=st, deps=T1M.deps())
    assert out["errors"] == []
    doc = db["gajjala_1m_reads"].docs["2026-10-13|GGA"]
    assert doc["setups"] and PBL.TILE_KEY not in doc
    assert calls == []
    assert not any(_has_key(c.docs) for c in db.values() if hasattr(c, "docs"))


def test_NEGATIVE_the_audited_overlay_docs_never_carry_the_key(monkeypatch):
    monkeypatch.setattr(GC, "GAJJALA_PUSH_MODE", "live")
    monkeypatch.setattr(PBL, "tile_block", _fixed_tile_block())
    st = fake_store()
    made = {}
    for now, rows in ((at(10, 31), {"GGA": snap_row(11.2, 8.0, when=at(10, 30))}), (NOW, _three_rows())):
        deps = make_deps(rows=rows)[0]
        deps.audited_store = lambda s: made.setdefault(id(s), gga_store(s))
        deps.record_audited_status = Rec(True)
        RUN.run_pass(now, store=st, deps=deps)
    assert made, "the overlay ran"
    assert any(PBL.TILE_KEY in d for d in _reads(st).values())         # GG5's reads DO carry it
    gga = next(iter(made.values()))
    for name in ST.OWN:
        if name in V.GGA.borrows:
            continue
        assert not _has_key(getattr(gga.coll(name), "docs", {})), name


# ── tab.py — the board serves it ──────────────────────────────────────────────────────────────────────────────────
def _board(st, sub, now=BOARD_AT, **kw):
    with feed_pinned():
        return GT.build(sub, now=now, store=st, owner=True, **kw)


def _put_block(st, blk, syms=("GGA", "GGB")):
    for s in syms:
        st.coll(ST.READS).docs[ST.key(S, s)][PBL.TILE_KEY] = copy.deepcopy(blk)


def _world(monkeypatch):
    st, _o = scenario("live", monkeypatch)
    return st


def _baseline(st, sub, monkeypatch, now=BOARD_AT, **kw):
    with monkeypatch.context() as m:
        m.setattr(GT, "_pb_lines_tag", lambda *a, **k: None)
        return _board(st, sub, now=now, **kw)


def test_the_setup_and_potential_cards_carry_the_served_lines(monkeypatch):
    st = _world(monkeypatch)
    base = {k: _board(st, k) for k in CARD_SUBS}
    assert all(not _carries_pb(b) for b in base.values())               # no stored block → no key anywhere
    _put_block(st, stored_block())
    got = 0
    for k in CARD_SUBS:
        b = _board(st, k)
        assert [t["symbol"] for t in b["tiles"]] == [t["symbol"] for t in base[k]["tiles"]], k
        if not b["tiles"]:
            assert not _carries_pb(b), k
            continue
        assert b[PBL.BOARD_TEXT_KEY] == PBL.rules_line(), k
        assert b[PBL.BOARD_TOGGLE_KEY] == PBL.toggle_words(), k
        for t, t0 in zip(b["tiles"], base[k]["tiles"]):
            doc = st.get_read(S, t["symbol"])
            want = PBL.served(doc, stale=False)
            read = doc["setups"][t["gajjala"]["setup"]]
            n = len(GT._tile_lines(read))
            assert n and t0["lines"] == GT._plain(GT._tile_lines(read)), (k, t["symbol"])
            assert t["lines"][:n] == t0["lines"], (k, t["symbol"])         # BUY / STOP untouched, first
            assert t["lines"] == t0["lines"] + want["lines"], (k, t["symbol"])
            assert t[PBL.TILE_KEY] == {f: want[f] for f in ("rows", "title", "as_of")}, (k, t["symbol"])
            assert all(ln["src"] == PBL.SRC and ln["tone"] == PBL.TONE and ln["ctx"] is True for ln in t["lines"][n:])
            got += 1
        # nothing else moves: the board minus the 📍 leaves is the baseline
        stripped = copy.deepcopy(b)
        for key in (PBL.BOARD_TEXT_KEY, PBL.BOARD_TOGGLE_KEY):
            stripped.pop(key)
        for t in stripped["tiles"]:
            t.pop(PBL.TILE_KEY)
            t["lines"] = [ln for ln in t["lines"] if ln.get("src") != PBL.SRC]
        assert stripped == base[k], k
        json.dumps(b, allow_nan=False)
    assert got >= 6
    pot = _board(st, GC.POTENTIAL_SUB)
    assert {t["symbol"] for t in pot["tiles"]} == {"GGA", "GGB"}
    assert all(PBL.TILE_KEY in t for t in pot["tiles"])                 # the 🧠 cards too


def test_two_cards_of_one_name_both_carry_it_as_independent_copies(monkeypatch):
    st = _world(monkeypatch)
    _put_block(st, stored_block())
    card = next(t for t in _baseline(st, "bull_flag", monkeypatch)["tiles"] if t["symbol"] == "GGA")
    a, b2 = copy.deepcopy(card), copy.deepcopy(card)
    b2["gajjala"]["setup"] = "kiss_fly"
    out = {"tiles": [a, b2]}
    reads_by = {d["symbol"].upper(): d for d in st.reads(S)}
    GT._pb_lines_tag(out, reads_by, stale=False)
    n = len(card["lines"])
    pa, pb = a["lines"][n:], b2["lines"][n:]
    assert pa and pa == pb and a[PBL.TILE_KEY] == b2[PBL.TILE_KEY]
    assert all(x is not y for x, y in zip(pa, pb))
    pa[0]["price"] = -1.0
    assert pb[0]["price"] != -1.0                                       # independent copies
    assert out[PBL.BOARD_TEXT_KEY] == PBL.rules_line() and out[PBL.BOARD_TOGGLE_KEY] == PBL.toggle_words()


def test_NEGATIVE_a_stale_pass_serves_none(monkeypatch):
    st = _world(monkeypatch)
    late = at(11, 30)
    _put_block(st, stored_block())
    for k in CARD_SUBS:
        b = _board(st, k, now=late)
        assert b["pass"]["stale"] is True
        assert not _carries_pb(b), k
        assert b == _baseline(st, k, monkeypatch, now=late), k


def test_NEGATIVE_the_last_session_board_serves_none(monkeypatch):
    st = _world(monkeypatch)
    _put_block(st, stored_block())
    nxt = datetime(2026, 10, 14, 3, 0, tzinfo=ET)                     # before the first pass: the board shows 10-13
    assert GT.session_for(nxt)[:2] == (S, False)
    for k in CARD_SUBS:
        b = _board(st, k, now=nxt)
        assert not _carries_pb(b), k
        assert b == _baseline(st, k, monkeypatch, now=nxt), k
    assert _board(st, "bull_flag", now=nxt)["tiles"]                   # the negative is not vacuous


def test_NEGATIVE_audited_gg1_table_premarket_postmarket_and_list_subs_get_none(monkeypatch):
    st = _world(monkeypatch)
    _put_block(st, stored_block())
    for k in GT.SUB_KEYS:
        if k in CARD_SUBS:
            continue
        assert not _carries_pb(_board(st, k)), k                       # 📋 ☀️ 🌙 🏁 🩳 🧨 🌱 …
    for k in CARD_SUBS:
        assert not _carries_pb(_board(st, k, variant=V.GGA)), ("🧪", k)
        assert not _carries_pb(_board(st, k, variant=V.GG1)), ("1m", k)


def test_NEGATIVE_no_stored_block_is_the_baseline(monkeypatch):
    st = _world(monkeypatch)
    for k in CARD_SUBS:
        assert _board(st, k) == _baseline(st, k, monkeypatch), k


def test_NEGATIVE_a_card_with_no_bars_is_byte_equal(monkeypatch):
    st = _world(monkeypatch)
    _put_block(st, stored_block(), syms=("GGA",))
    card = next(t for t in _baseline(st, "bull_flag", monkeypatch)["tiles"] if t["symbol"] == "GGA")
    for bars in ([], None):
        t = copy.deepcopy(card)
        if bars is None:
            t.pop("bars")
        else:
            t["bars"] = bars
        out = {"tiles": [t]}
        before = copy.deepcopy(out)
        GT._pb_lines_tag(out, {"GGA": st.get_read(S, "GGA")}, stale=False)
        assert out == before


def test_NEGATIVE_a_nan_block_serves_none(monkeypatch):
    st = _world(monkeypatch)
    blk = stored_block()
    for ln in blk["lines"]:
        ln["price"] = float("nan")
    _put_block(st, blk)
    for k in CARD_SUBS:
        b = _board(st, k)
        assert not _carries_pb(b), k
        json.dumps(b, allow_nan=False)


def test_NEGATIVE_a_raising_tag_is_the_baseline_plus_one_warning(monkeypatch, caplog):
    st = _world(monkeypatch)
    _put_block(st, stored_block())
    base = _baseline(st, "bull_flag", monkeypatch)
    monkeypatch.setattr(GT, "_pb_lines_tag", _raise)
    with caplog.at_level(logging.WARNING, logger=GT.log.name):
        b = _board(st, "bull_flag")
    assert b == base
    assert len([r for r in caplog.records if "pullback lines failed" in r.getMessage()]) == 1


def test_NEGATIVE_a_board_words_fault_leaves_out_byte_equal_plus_one_warning(monkeypatch, caplog):
    """C6: the words are built FIRST inside tag_cards — a raise there assigns nothing (no card line without its ▾)."""
    st = _world(monkeypatch)
    _put_block(st, stored_block())
    base = _baseline(st, "bull_flag", monkeypatch)
    assert base["tiles"]
    monkeypatch.setattr(PBL, "rules_line", _raise)
    with caplog.at_level(logging.WARNING, logger=GT.log.name):
        b = _board(st, "bull_flag")
    assert b == base and not _carries_pb(b)
    assert len([r for r in caplog.records if "pullback lines failed" in r.getMessage()]) == 1


def test_NEGATIVE_off_is_the_baseline(monkeypatch):
    st = _world(monkeypatch)
    _put_block(st, stored_block())
    monkeypatch.setattr(PBL, "ON", False)
    for k in CARD_SUBS:
        b = _board(st, k)
        assert not _carries_pb(b), k
        assert b == _baseline(st, k, monkeypatch), k


# ── source guards ─────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("rel", ["chart_maps/gajjala/run.py", "chart_maps/gajjala/tab.py"])
def test_NEGATIVE_no_key_literal_no_engine_call_no_top_level_import(rel):
    src = (ROOT / rel).read_text()
    tree = ast.parse(src)
    lits = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert PBL.TILE_KEY not in lits                                      # the key comes from PBL.TILE_KEY
    for word in ("fair_value_gaps", "session_cycle", "swing_points"):
        assert word not in src, word
    for node in tree.body:                                              # module top: never imports pb_lines
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
            assert not any("pb_lines" in n for n in names), ast.dump(node)
    lazy = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "chart_maps.gajjala_watch"
            and any(a.name == "pb_lines" for a in n.names)]
    assert len(lazy) == 1                                               # ONE lazy import, inside the helper


def test_the_tab_call_sits_after_gg_like_and_before_strip_private():
    src = Path(GT.__file__).read_text()
    i_gl = src.index('_soft("gg like", GL.tag')
    i_pb = src.index('_soft("pullback lines", _pb_lines_tag')
    i_sp = src.index("_strip_private(out[\"tiles\"])\n    return _plain(out)")
    assert i_gl < i_pb < i_sp
    assert "stale=(not is_today) or bool((out.get(\"pass\") or {}).get(\"stale\")))" in src[i_pb:i_sp]
