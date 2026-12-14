"""🎓 Stock Fessor — the GG wiring (spec stockfessor rev 5, WP-4 `sf-gg-wiring`, 2026-12-13).

Ajay 2026-12-13 (HIS Q9 "Everywhere"): a 🎓 label on every A+ surface — label only, one engine, changes no GG gate /
sort / push / cap / seat. This file pins the ONLY GG edits: `GC.STOCKFESSOR_SUB` (off the strip), `resolve_sub` (GG5
only), the build branch (the served block from `stockfessor.board.block`) and ONE fenced tag call after `_promo_tag`
(owner + GG5 + not the 🎓 sub). The stockfessor modules are reached by lazy import only; every test here injects a FAKE
with `monkeypatch.setitem(sys.modules, …)` — this package never waits on WP-5. NEGATIVES: non-owner / GG1 / 🧪 / the 🎓
sub never call the tagger and stay byte-identical; a raising tagger = tags off; a tagging fake changes nothing but
`sf_text` / `sf_title`; the 🅰️ golden is byte-identical; no GG order / focus / alert / push / seat code names the keys.
"""
from __future__ import annotations

import ast
import copy
import inspect
import json
import sys
import types
from pathlib import Path

import pytest

from chart_maps.gajjala import all_table as ATB
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as DT
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from tests import test_gajjala_past_aplus_2026_12_13 as PAT
from tests import test_gajjala_track_record_tab as TRT
from tests.test_gajjala_card_plan_focus_day2_2026_11_11 import store_of
from tests.test_gajjala_tab import EXPECTED, NOW, ORDER_READS, S

BACKEND = Path(__file__).resolve().parents[1]
BOARD_MOD, TAGGING_MOD, WORDS_MOD = "chart_maps.stockfessor.board", "chart_maps.stockfessor.tagging", \
    "chart_maps.stockfessor.words"
TAG_KEYS = ("sf_text", "sf_title")              # = the frozen §3.7 tagging.TAG_KEYS
FAKE_TEXT, FAKE_TITLE = "FAKE-SF-TEXT", "FAKE-SF-TITLE"
BF = "bull_flag"


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    LG._TODAY_MEMO.clear()
    LG._TODAY_SPLIT.clear()
    yield
    LG._TODAY_MEMO.clear()
    LG._TODAY_SPLIT.clear()


# ── fakes of the frozen §3.6 / §3.7 signatures ─────────────────────────────────────────────────────────────────────
class Tagger:
    """A fake `stockfessor.tagging`: records every tag_board call; `mode` = "noop" (touches nothing), "boom" (raises),
    "all" (sets TAG_KEYS on every A+ row of the §3.7 surfaces — a superset fake of the real walk)."""

    def __init__(self, mode="noop"):
        self.mode, self.calls = mode, []

    def tag_board(self, out, session_iso, sub_k):
        self.calls.append({"out": out, "session_iso": session_iso, "sub_k": sub_k,
                           "tiles": [t.get("symbol") for t in out.get("tiles") or []],
                           "focus": [t.get("symbol") for t in out.get("tiles") or [] if t.get("focus")]})
        if self.mode == "boom":
            raise RuntimeError("tagger down key=SECRET")
        if self.mode != "all":
            return 0
        rows = []
        for t in out.get("tiles") or []:
            st = (t.get("gajjala") or {}).get("state")
            if sub_k == GC.PAST_APLUS_SUB or st in DT.STATES[:2]:
                rows.append(t)
        pa = out.get("past_aplus")
        if isinstance(pa, dict):
            rows += [q for q in pa.get("quiet") or [] if isinstance(q, dict)]
        tb = out.get("table")
        if isinstance(tb, dict):
            rows += [r for r in tb.get("rows") or [] if isinstance(r, dict) and r.get("tier_key") == ATB.TIERS[0]]
        tr = out.get("track_record")
        if isinstance(tr, dict):
            for lst in (tr.get("days"), (tr.get("aplus") or {}).get("days")):
                for d in lst if isinstance(lst, list) else ():
                    rows += [r for r in d.get("rows") or [] if isinstance(r, dict) and r.get("kind") == LG.KINDS[1]]
        for r in rows:
            r["sf_text"], r["sf_title"] = FAKE_TEXT, FAKE_TITLE
        return len(rows)

    def tag_watch(self, rows, siso):                     # the Watch half lives in test_stockfessor_watch_wiring.py
        raise AssertionError("the 🚩 board never calls tag_watch")


def install(monkeypatch, tagger=None, *, board=None, words=None):
    """Install fakes; `tagger=None` → the tagging module is ABSENT (sys.modules None → the import raises) = tags off."""
    monkeypatch.setitem(sys.modules, TAGGING_MOD, tagger)
    if board is not None:
        monkeypatch.setitem(sys.modules, BOARD_MOD, board)
    if words is not None:
        monkeypatch.setitem(sys.modules, WORDS_MOD, words)
    return tagger


def dump(out) -> str:
    return json.dumps(out, ensure_ascii=False, sort_keys=True, allow_nan=False)


def diff(a, b, path=()):
    """Every difference between two served payloads as (path, what)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in set(a) | set(b):
            if k not in a:
                out.append((path + (k,), "added"))
            elif k not in b:
                out.append((path + (k,), "removed"))
            else:
                out += diff(a[k], b[k], path + (k,))
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [(path, "len")]
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in diff(x, y, path + (i,))]
    return [] if a == b else [(path, "value")]


def only_tag_keys_added(base, tagged):
    d = diff(base, tagged)
    assert d, "the fake tagged nothing — the test proves nothing"
    assert all(what == "added" and p[-1] in TAG_KEYS for p, what in d), d[:5]
    return d


# ── the sub (constants + resolve_sub) ───────────────────────────────────────────────────────────────────────────────
def test_sub_constant_is_off_the_strip():
    assert GC.STOCKFESSOR_SUB == "stockfessor"
    assert GC.STOCKFESSOR_SUB not in [k for k, _e, _l in GC.SUBS] and GC.STOCKFESSOR_SUB not in GT.SUB_KEYS
    assert GC.STOCKFESSOR_SUB not in GC.GG5_ONLY_SUBS and GC.STOCKFESSOR_SUB != GC.PAST_APLUS_SUB


def test_sub_constant_equals_the_engine_sub():
    from chart_maps.stockfessor import rules as SFR
    assert GC.STOCKFESSOR_SUB == SFR.SF_SUB


def _resolve(sub, v=None):
    kw = dict(store=None, session=S, reads_by={}, listed={}, pm_syms=set(), post_syms=set(), potentials=[])
    return GT.resolve_sub(sub, "", v=v, **kw)


def test_resolve_sub_param_on_gg5_any_case():
    assert _resolve("stockfessor") == (GC.STOCKFESSOR_SUB, "param")
    assert _resolve(" StockFessor ") == (GC.STOCKFESSOR_SUB, "param")
    assert _resolve("stockfessor", V.GG5) == (GC.STOCKFESSOR_SUB, "param")


@pytest.mark.parametrize("variant", [V.GG1, V.GGA], ids=["gg1", "gga"])
def test_NEGATIVE_resolve_sub_fails_open_on_one_minute_and_audited(variant):
    assert _resolve("stockfessor", variant)[0] != GC.STOCKFESSOR_SUB
    assert _resolve(GC.PAST_APLUS_SUB, variant)[0] != GC.PAST_APLUS_SUB          # the 🅰️ precedent, unchanged
    assert _resolve("stockfessorx") == (GC.DEFAULT_SUB, "default")


# ── the build branch (?sub=stockfessor) ─────────────────────────────────────────────────────────────────────────────
def sf_tile(sym):
    """The house tile shape (§3.6 card) — setup / state "stockfessor"."""
    return {"symbol": sym, "name": sym, "href": f"/chart-maps?tab=support&symbol={sym}", "tf": "5m", "bars": [],
            "vol_avg": None, "bands": [], "lines": [], "markers": [], "stats": [], "why": "", "badges": [],
            "curves": [], "axis": None,
            "gajjala": {"setup": "stockfessor", "state": "stockfessor", "state_label": f"🎓 day 2 · {sym}",
                        "criteria": [], "missed": [], "unjudged": [], "plan_text": None, "chips": {}, "listed": None}}


class FakeBoard:
    def __init__(self, syms=("AAA", "BBB", "CCC"), *, boom=False, empty_text="EMPTY-WORDS"):
        self.syms, self.boom, self.empty_text, self.calls = list(syms), boom, empty_text, []

    def block(self, st, **kw):
        self.calls.append((st, kw))
        if self.boom:
            raise RuntimeError("board down")
        return {"title": "🎓 FAKE", "empty_text": self.empty_text, "read_state": "ok",
                "_tiles": [sf_tile(s) for s in self.syms]}


FAKE_WORDS = types.SimpleNamespace(READ_STATE_WORDS={"fault": "FAKE-FAULT-WORDS"})


def test_branch_serves_the_block_and_its_tiles(monkeypatch):
    tagger = install(monkeypatch, Tagger("all"), board=FakeBoard(), words=FAKE_WORDS)
    fb = sys.modules[BOARD_MOD]
    st = store_of(ORDER_READS)
    out = GT.build("stockfessor", now=NOW, store=st, owner=True)
    assert out["sub"] == GC.STOCKFESSOR_SUB and out["sub_resolved_from"] == "param"
    assert out["stockfessor"]["title"] == "🎓 FAKE" and "_tiles" not in out["stockfessor"]
    assert [t["symbol"] for t in out["tiles"]] == ["AAA", "BBB", "CCC"]
    assert out["empty_note"] == "EMPTY-WORDS"
    assert len(fb.calls) == 1
    st_, kw = fb.calls[0]
    assert st_ is st and kw["session"] == S and kw["now"] == NOW and kw["owner"] is True and kw["tf"] == "5m"
    assert set(kw) == {"session", "now", "is_today", "in_window", "tf", "v", "owner"} and kw["v"] is V.GG5
    assert tagger.calls == []                                                       # NEG: the 🎓 sub never tags
    assert GC.STOCKFESSOR_SUB not in [s["key"] for s in out["subs"]]               # NEG: never on the strip
    json.dumps(out, allow_nan=False)


def test_branch_broker_names_last_among_the_cards(monkeypatch):
    install(monkeypatch, Tagger(), board=FakeBoard(), words=FAKE_WORDS)
    monkeypatch.setattr(ST, "broker_flags", lambda s: (("AAA",), False))
    out = GT.build("stockfessor", now=NOW, store=store_of(ORDER_READS), owner=True)
    assert [t["symbol"] for t in out["tiles"]] == ["BBB", "CCC", "AAA"]


def test_NEGATIVE_sf_tiles_carry_no_gg_breakout_pullback_or_gg_like_keys(monkeypatch):
    install(monkeypatch, Tagger(), board=FakeBoard(), words=FAKE_WORDS)
    out = GT.build("stockfessor", now=NOW, store=store_of(ORDER_READS), owner=True)
    for t in out["tiles"]:
        assert "breakout" not in t["gajjala"] and "gg_like" not in t["gajjala"], t["symbol"]
        assert "pb_lines" not in t and "focus" not in t and "sf_text" not in t, t["symbol"]
    assert "focus" not in out and "gg_like" not in out


def test_NEGATIVE_a_raising_block_builds_the_page_with_the_fault_words(monkeypatch):
    install(monkeypatch, Tagger(), board=FakeBoard(boom=True), words=FAKE_WORDS)
    out = GT.build("stockfessor", now=NOW, store=store_of(ORDER_READS), owner=True)
    assert out["stockfessor"] is None and out["tiles"] == [] and out["empty_note"] == "FAKE-FAULT-WORDS"
    assert out["sub"] == GC.STOCKFESSOR_SUB


def test_NEGATIVE_an_absent_board_module_is_the_same_fault_path(monkeypatch):
    install(monkeypatch, Tagger(), words=FAKE_WORDS)
    monkeypatch.setitem(sys.modules, BOARD_MOD, None)
    out = GT.build("stockfessor", now=NOW, store=store_of(ORDER_READS), owner=True)
    assert out["stockfessor"] is None and out["tiles"] == [] and out["empty_note"] == "FAKE-FAULT-WORDS"


def test_NEGATIVE_absent_words_too_never_raises(monkeypatch):
    install(monkeypatch, Tagger(), board=FakeBoard(boom=True))
    monkeypatch.setitem(sys.modules, WORDS_MOD, None)
    out = GT.build("stockfessor", now=NOW, store=store_of(ORDER_READS), owner=True)
    assert out["stockfessor"] is None and out["tiles"] == [] and out["empty_note"] is None


def test_fault_words_are_the_engine_words():
    from chart_maps.stockfessor import words as SFW
    assert GT._sf_fault_text() == SFW.READ_STATE_WORDS["fault"]


@pytest.mark.parametrize("variant", [V.GG1, V.GGA], ids=["gg1", "gga"])
def test_NEGATIVE_one_minute_and_audited_never_read_the_block(monkeypatch, variant):
    fb = FakeBoard()
    tagger = install(monkeypatch, Tagger("all"), board=fb, words=FAKE_WORDS)
    out = GT.build("stockfessor", now=NOW, store=store_of(ORDER_READS), owner=True, variant=variant)
    assert out["sub"] == GC.DEFAULT_SUB and "stockfessor" not in out and fb.calls == [] and tagger.calls == []


def test_NEGATIVE_no_other_sub_carries_the_block(monkeypatch):
    fb = FakeBoard()
    install(monkeypatch, Tagger(), board=fb, words=FAKE_WORDS)
    st = store_of(ORDER_READS)
    for k, _e, _l in GC.SUBS:
        assert "stockfessor" not in GT.build(k, now=NOW, store=st, owner=True), k
    assert fb.calls == []


# ── the tag call (after _promo_tag) ─────────────────────────────────────────────────────────────────────────────────
def test_owner_gg5_calls_the_tagger_once_after_every_order_and_focus(monkeypatch):
    tagger = install(monkeypatch, Tagger())
    out = GT.build(BF, now=NOW, store=store_of(ORDER_READS), owner=True)
    assert len(tagger.calls) == 1
    c = tagger.calls[0]
    assert (c["session_iso"], c["sub_k"]) == (S.isoformat(), BF)
    assert c["tiles"] == [t["symbol"] for t in out["tiles"]] == EXPECTED            # after broker_bottom / the cut
    assert c["focus"] == [t["symbol"] for t in out["tiles"] if t.get("focus")] == EXPECTED[:GC.FOCUS_N]


def test_owner_gg5_broker_name_already_last_when_the_tagger_runs(monkeypatch):
    tagger = install(monkeypatch, Tagger())
    st = store_of(ORDER_READS)
    st.coll(ST.STATE).docs[ST.BROKER_STATE_ID] = {"_id": ST.BROKER_STATE_ID, "added": ["AAA"], "removed": []}
    out = GT.build(BF, now=NOW, store=st, owner=True)
    assert tagger.calls[0]["tiles"][-1] == "AAA" == out["tiles"][-1]["symbol"]
    assert tagger.calls[0]["focus"] == [t["symbol"] for t in out["tiles"] if t.get("focus")]


@pytest.mark.parametrize("owner", [False, None, "yes", 1], ids=["false", "none", "truthy_str", "truthy_int"])
def test_NEGATIVE_non_owner_never_calls_and_is_byte_identical(monkeypatch, owner):
    st = store_of(ORDER_READS)
    install(monkeypatch, None)
    off = dump(GT.build(BF, now=NOW, store=st, owner=owner))
    tagger = install(monkeypatch, Tagger("all"))
    on = dump(GT.build(BF, now=NOW, store=st, owner=owner))
    assert tagger.calls == [] and on == off and "sf_text" not in on


@pytest.mark.parametrize("variant", [V.GG1, V.GGA], ids=["gg1", "gga"])
def test_NEGATIVE_one_minute_and_audited_never_call(monkeypatch, variant):
    st = store_of(ORDER_READS)
    install(monkeypatch, None)
    off = dump(GT.build(BF, now=NOW, store=st, owner=True, variant=variant))
    tagger = install(monkeypatch, Tagger("all"))
    on = dump(GT.build(BF, now=NOW, store=st, owner=True, variant=variant))
    assert tagger.calls == [] and on == off


def test_NEGATIVE_a_raising_tagger_is_byte_identical_to_tags_off(monkeypatch, caplog):
    st = store_of(ORDER_READS)
    install(monkeypatch, None)
    off = dump(GT.build(BF, now=NOW, store=st, owner=True))
    tagger = install(monkeypatch, Tagger("boom"))
    on = dump(GT.build(BF, now=NOW, store=st, owner=True))
    noop = install(monkeypatch, Tagger("noop"))
    quiet = dump(GT.build(BF, now=NOW, store=st, owner=True))
    assert len(tagger.calls) == 1 and len(noop.calls) == 1 and on == off == quiet
    assert any("stockfessor tags" in r.getMessage() for r in caplog.records)


def _boards(monkeypatch, tagger_mode):
    """Every A+ surface the tagger walks, built for the owner on GG5: 🚩 (focus), 📋, 🅰️ (81 names → the 80 cut), 🏁."""
    install(monkeypatch, Tagger(tagger_mode) if tagger_mode else None)
    st = store_of(ORDER_READS)
    out = {"bf": GT.build(BF, now=NOW, store=st, owner=True),
           "table": GT.build(GC.TABLE_SUB, now=NOW, store=st, owner=True)}
    names = ["N%02d" % i for i in range(GC.TILE_LIMIT_MAX + 1)]
    pst = PAT.store([PAT.claim(s, PAT.FRI, 10, i % 60) for i, s in enumerate(names)], [],
                    [PAT.read(s, PAT.MON) for s in names])
    out["pa81"] = PAT.board(pst, monkeypatch=monkeypatch, seam=PAT.Spy(PAT.body()), owner=True)
    out["pa"] = PAT.board(PAT.day_store(), monkeypatch=monkeypatch, seam=PAT.Spy(PAT.body()), owner=True)
    out["tr"] = TRT.board(TRT.ledger_store(), "today", owner=True)
    return json.loads(json.dumps(out, ensure_ascii=False, allow_nan=False))


def test_a_tagging_fake_changes_only_sf_text_and_sf_title_on_every_surface(monkeypatch):
    base = _boards(monkeypatch, None)
    tagged = _boards(monkeypatch, "all")
    d = only_tag_keys_added(base, tagged)
    hit = {p[0] for p, _w in d}
    assert hit == {"bf", "table", "pa81", "pa", "tr"}, hit                          # every surface got a label
    assert _boards(monkeypatch, "noop") == base                                     # no-op = tags off, byte for byte


def test_NEGATIVE_order_counts_cut_focus_tiers_and_track_counts_identical_with_tags(monkeypatch):
    base, tagged = _boards(monkeypatch, None), _boards(monkeypatch, "all")
    syms = lambda b: [t["symbol"] for t in b["tiles"]]                               # noqa: E731
    for k in ("bf", "table", "pa81", "pa", "tr"):
        assert syms(base[k]) == syms(tagged[k]), k
        assert base[k].get("focus") == tagged[k].get("focus"), k
        assert [t["symbol"] for t in base[k]["tiles"] if t.get("focus")] == \
               [t["symbol"] for t in tagged[k]["tiles"] if t.get("focus")], k
    assert base["bf"]["focus"] and syms(base["bf"]) == EXPECTED
    for k in ("pa81", "pa"):
        for f in ("counts_text", "n", "n_cards", "n_over", "quiet_summary", "shown_text"):
            assert base[k]["past_aplus"][f] == tagged[k]["past_aplus"][f], (k, f)
        assert [q["symbol"] for q in base[k]["past_aplus"]["quiet"]] == \
               [q["symbol"] for q in tagged[k]["past_aplus"]["quiet"]], k
    assert len(base["pa81"]["tiles"]) == len(tagged["pa81"]["tiles"]) == GC.TILE_LIMIT_MAX
    assert base["pa81"]["past_aplus"]["n_over"] == 1
    tb, tt = base["table"]["table"]["rows"], tagged["table"]["table"]["rows"]
    assert [(r["symbol"], r["tier_key"], r.get("tier")) for r in tb] == \
           [(r["symbol"], r["tier_key"], r.get("tier")) for r in tt]
    assert any(r["tier_key"] == ATB.TIERS[0] for r in tb) and any(r["tier_key"] != ATB.TIERS[0] for r in tb)
    assert not any("sf_text" in r for r in tt if r["tier_key"] != ATB.TIERS[0])     # NEG: other tiers never
    trb, trt = base["tr"]["track_record"], tagged["tr"]["track_record"]
    for f in ("counts", "counts_text", "entries_text", "shadow_text"):
        assert trb.get(f) == trt.get(f), f
    rows = lambda tr: [(r["id"], r["kind"], r.get("line")) for d in tr["days"] for r in d["rows"]]   # noqa: E731
    assert rows(trb) == rows(trt)
    assert not any("sf_text" in r for d in trt["days"] for r in d["rows"] if r["kind"] != LG.KINDS[1])


def test_past_aplus_golden_is_byte_identical_with_the_tag_call(monkeypatch):
    golden = PAT.GOLDEN.read_text(encoding="utf-8")
    for mode in (None, "noop", "boom"):
        tagger = install(monkeypatch, Tagger(mode) if mode else None)
        assert PAT.golden_text(monkeypatch) == golden, mode
        if mode:
            assert [c["sub_k"] for c in tagger.calls] == [GC.PAST_APLUS_SUB], mode


# ── source guards (grep / AST) ──────────────────────────────────────────────────────────────────────────────────────
GUARDED_FILES = ("chart_maps/gajjala/alerts.py", "chart_maps/gajjala/potential.py", "chart_maps/gajjala/loud.py",
                 "chart_maps/gajjala_watch/runseat.py", "chart_maps/gajjala_watch/auto.py",
                 "chart_maps/gajjala_watch/allrules.py", "chart_maps/gajjala/run.py")
BANNED = ("sf_text", "sf_title", "chart_maps.stockfessor", "stockfessor")


@pytest.mark.parametrize("fn", ["order_key", "blink_sorted", "focus_block", "broker_bottom", "_promo_tag",
                                "_trader_tag", "_broker_tag"])
def test_NEGATIVE_no_gg_order_or_focus_code_names_the_keys(fn):
    src = inspect.getsource(getattr(GT, fn))
    assert not any(b in src for b in BANNED), fn


@pytest.mark.parametrize("rel", GUARDED_FILES + tuple(
    str(p.relative_to(BACKEND)) for p in sorted((BACKEND / "push").glob("*.py"))))
def test_NEGATIVE_no_alert_push_seat_or_auto_file_names_the_keys(rel):
    text = (BACKEND / rel).read_text(encoding="utf-8")
    assert not any(b in text for b in BANNED), rel


def _imported(tree):
    names = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            names += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            names.append((n.module or "") + ":" + ",".join(a.name for a in n.names))
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("chart_maps.stockfessor"):
            names.append(n.value)
    return names


@pytest.mark.parametrize("rel", ["chart_maps/gajjala/tab.py", "chart_maps/gajjala_watch/payload.py"])
def test_NEGATIVE_tab_and_payload_never_import_the_pass_the_facts_the_nightly_or_the_store(rel):
    tree = ast.parse((BACKEND / rel).read_text(encoding="utf-8"))
    sf = [n for n in _imported(tree) if "stockfessor" in n]
    assert sf, "the lazy names are pinned here — a rename must move this test"
    for n in sf:
        assert not any(bad in n for bad in ("stockfessor.run", "stockfessor.facts", "stockfessor.nightly",
                                            "stockfessor.store", "stockfessor:run", "stockfessor:facts",
                                            "stockfessor:nightly", "stockfessor:store")), n
    allowed = {"chart_maps.stockfessor.board", "chart_maps.stockfessor.tagging", "chart_maps.stockfessor.words"}
    assert set(sf) <= allowed, sf


def test_NEGATIVE_no_top_level_stockfessor_import_in_tab():
    tree = ast.parse((BACKEND / "chart_maps/gajjala/tab.py").read_text(encoding="utf-8"))
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not any("stockfessor" in ast.dump(n) for n in top)


def test_tag_call_sits_right_after_the_promo_tag_and_is_fenced():
    src = inspect.getsource(GT.build)
    i = src.index("_promo_tag(out, ptags)")
    j = src.index("_sf_tags", i)
    between = src[i:j]
    assert between.count("\n") <= 2 and "gg5 and owner is True and sub_k != GC.STOCKFESSOR_SUB" in between
    assert '_soft("stockfessor tags", _sf_tags, out, session, sub_k, default=0)' in src
