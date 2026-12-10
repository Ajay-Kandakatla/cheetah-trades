"""📍 Pullback lines — the probe, the two hermetic fixtures and the GG byte-for-byte pin (spec pblines rev 5 §4.7, WP
`be-probe`, 2026-12-02).

Ajay 2026-12-02 ~11:35 ET, verbatim: "Can you add a new logic to add good potential entry lines on these watch lists..
Like after pull backs like now line vs Better entries based on the AMD or ICT type of logic please"

🔴 Outside Gajjala's playbook. Display only. UNMEASURED.

Pins: each fixture == a fresh build of the REAL builders (written only with PB_FIXTURE_WRITE=1); the 👀 ON/OFF diff
touches only the 📍 paths; 🎯 GG's block and lines on the seven shared names equal GG's own golden byte-for-byte and
that golden's sha256 does not move; the 🚩 cards keep BUY / STOP first and change only by 📍 leaves; the census
restores every constant it flips, also after a raise; each surface uses its own frames path; every PRIORS quote is in
the doc. NEGATIVES: both read-only wrappers refuse every write; exit 2 on short coverage; no GG module path in the
probe; no NaN / Infinity in a fixture; the no-pullback names carry nothing 📍; no 📍 line at or above "now".
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

import pytest

from chart_maps.gajjala import bars as B
from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import run as RUN
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import pb_lines as PBL
from scripts import watch_gg_entry_probe_2026_12_02 as GP
from scripts import watch_pb_lines_probe_2026_12_02 as P
from scripts import watch_vprofile_probe_2026_11_29 as VPP
from tests import test_gajjala_run as TR
from tests.fixtures.gajjala import detector_frames as FX
from tests.test_gajjala_store import FakeColl, fake_store

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "gajjala" / "watch_pullback_lines_2026_12_02.md"
PROBE_SRC = Path(P.__file__).read_text(encoding="utf-8")
GG_GOLDEN_SHA16 = "1abfee7b0fe574cd"                    # spec §1.0 / §5.1: GG's golden (was 4c08b1ec… at 1a03893f; 2026-12-10 regen, SCAN_MIN_PRICE 0.50 — one band string)
SEVEN = [s for s, _r, _l in GP.fixture_names()]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


GG_SHA_AT_IMPORT = _sha(P.GG_GOLDEN) if P.GG_GOLDEN.exists() else None


def _strict_load(path: Path):
    def _refuse(tok):
        raise ValueError(f"non-JSON constant {tok}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_refuse)


@pytest.fixture(autouse=True)
def _fresh_warn_memory(monkeypatch):
    monkeypatch.setattr(PBL, "_WARNED", set())


# ── the 🚩 cards fixture (the pass scaffolding of tests/test_gajjala_run.py) ──────────────────────────────────────
# After the Bull Flag A+ fixture's 8 five-minute bars (10:00 … 10:35 buckets), GGA runs on: a thrust whose 10:50 bar's
# low (11.45) clears the 10:40 bar's high (11.30) — a 5-minute FVG — then a pullback that stays above every stop and
# sits under the newest 3-candle swing high (11.95). GGB is the plain A+ day (not pulled back → no block).
CARD_NOW = TR.at(11, 11)                                 # the 11:10 bar has settled (BAR_SETTLE_SEC)
CARD_EXT = [(11.2, 11.3, 11.15, 11.28, 260_000), (11.28, 11.6, 11.28, 11.55, 300_000),
            (11.55, 11.9, 11.45, 11.85, 320_000), (11.85, 11.95, 11.75, 11.8, 200_000),
            (11.8, 11.82, 11.6, 11.62, 150_000), (11.62, 11.66, 11.55, 11.58, 120_000)]
CARD_SUB = "bull_flag"
WITH_BLOCK, WITHOUT_BLOCK = "GGA", "GGB"


@pytest.fixture(autouse=True)
def _no_1m_spawn(monkeypatch):
    from chart_maps.gajjala import run_1m as R1
    monkeypatch.setattr(R1, "spawn_loop", lambda *a, **k: True)
    monkeypatch.setattr(GC, "GAJJALA_PUSH_MODE", "shadow")            # nothing rings; the cards are the same
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


def cards_world():
    """(GG5 store, GG1 store) after ONE real run_pass over the two names."""
    ext = TR.minutes_from_5m(FX.bf_bars() + CARD_EXT, TR.S, "10:00")
    rows = {WITH_BLOCK: TR.snap_row(11.58, 8.0, when=TR.at(11, 10)),
            WITHOUT_BLOCK: TR.snap_row(11.2, 8.0, when=TR.at(11, 10))}

    def load(sym, day):
        if day == TR.PREV:
            return TR.PRIOR_1M.copy()
        return ext.copy() if sym == WITH_BLOCK else TR.TODAY_1M.copy()
    st = fake_store()
    deps, *_ = TR.make_deps(rows=rows, load=load)
    out = RUN.run_pass(CARD_NOW, store=st, deps=deps)
    assert out["status"] == "ok" and out["errors"] == [], out
    s1 = ST.GajjalaStore({ST.READS: FakeColl([])}, variant=V.GG1, shared=st)
    return st, s1


def cards_fixture(*, pb_on: bool = True, world=None) -> dict:
    """The REAL GT.build of the setup sub + the REAL card-frames payload of each carded name, JSON round-tripped."""
    st, s1 = world or cards_world()
    with P.flipped(PBL, ON=bool(pb_on)):
        board = GT.build(CARD_SUB, now=CARD_NOW, store=st)
        syms = [t["symbol"] for t in board.get("tiles") or [] if isinstance(t, dict) and t.get("bars")]
        frames = {s: CF.build(s, CARD_NOW, stores=(st, s1)) for s in syms}
    return P._strict({"_meta": {"how": ("tests/test_watch_pb_lines_probe_2026_12_02.cards_fixture: ONE real "
                                        "chart_maps.gajjala.run.run_pass (tests/test_gajjala_run.py scaffolding; "
                                        "the Bull Flag A+ minutes, GGA extended past the trigger by a thrust that "
                                        "leaves a 5-min FVG and a pullback above every stop), then the real "
                                        "tab.build of the setup sub and the real card_frames.build of each carded "
                                        "name. No block is hand-typed. Regenerate: PB_FIXTURE_WRITE=1 pytest "
                                        "tests/test_watch_pb_lines_probe_2026_12_02.py"),
                                 "session": TR.S.isoformat(), "now": CARD_NOW.isoformat(), "sub": CARD_SUB},
                      "board": board, "frames": frames})


@pytest.fixture(scope="module")
def watch_on():
    return P.watch_fixture()


@pytest.fixture(scope="module")
def watch_off():
    return P.watch_fixture(pb_on=False)


@pytest.fixture
def world():
    return cards_world()


# ── paths ─────────────────────────────────────────────────────────────────────────────────────────────────────────
WATCH_ALLOWED = (re.compile(r"^rows\[\d+\]\.pb_lines(\..*|\[.*)?$"),
                 re.compile(r"^rows\[\d+\]\.frames\[\d+\]\.tile\.lines(\[\d+\].*)?$"),
                 re.compile(r"^info\.pb_text$"), re.compile(r"^info\.pb_toggle(\..*)?$"))
CARDS_ALLOWED = (re.compile(r"^tiles\[\d+\]\.pb_lines(\..*|\[.*)?$"),
                 re.compile(r"^tiles\[\d+\]\.lines(\[\d+\].*)?$"),
                 re.compile(r"^pb_text$"), re.compile(r"^pb_toggle(\..*)?$"))


def _bad_paths(paths, allowed):
    return [p for p in paths if not any(rx.match(p) for rx in allowed)]


def _lines_extend(off_lines, on_lines):
    """ON = OFF + only `src == "pb"` lines appended."""
    return on_lines[:len(off_lines)] == off_lines and all(ln.get("src") == PBL.SRC for ln in on_lines[len(off_lines):])


# ── the 👀 fixture ────────────────────────────────────────────────────────────────────────────────────────────────
def test_watch_fixture_golden_equals_a_fresh_build(watch_on):
    assert P.watch_fixture_check(watch_on) == []
    assert P.sorted_json(P.watch_fixture()) == P.sorted_json(watch_on)                  # deterministic
    written, equal = P.write_or_compare(P.WATCH_OUT, watch_on)
    assert equal, (f"{P.WATCH_OUT} differs from a fresh build — regenerate with {P.WRITE_ENV}=1 "
                   "(only after reading the key-for-key diff)")


def test_watch_fixture_names_per_spec(watch_on):
    rows = {r["symbol"]: r for r in watch_on["rows"]}
    for s in P.FVG_NAMES:
        assert [x["kind"] for x in rows[s][PBL.TILE_KEY]["rows"]][:1] == ["fvg"], s
    assert "amd" in [x["kind"] for x in rows[P.AMD_SYM][PBL.TILE_KEY]["rows"]]
    for s in P.NONE_NAMES:
        assert PBL.TILE_KEY not in rows[s]
    assert watch_on["info"][PBL.BOARD_TEXT_KEY] == PBL.rules_line()
    assert watch_on["info"][PBL.BOARD_TOGGLE_KEY] == PBL.toggle_words()


def test_watch_on_off_changes_only_the_pb_paths(watch_on, watch_off):
    paths = GP.diff_paths(watch_off, watch_on)
    assert paths, "ON and OFF must differ (the fixture carries 📍 lines)"
    assert _bad_paths(paths, WATCH_ALLOWED) == []
    off = {r["symbol"]: r for r in watch_off["rows"]}
    for r in watch_on["rows"]:
        for fo, fn in zip(off[r["symbol"]]["frames"], r["frames"]):
            assert _lines_extend(fo["tile"]["lines"], fn["tile"]["lines"]), (r["symbol"], fn["tf"])
    assert PBL.BOARD_TEXT_KEY not in watch_off["info"] and PBL.BOARD_TOGGLE_KEY not in watch_off["info"]


def test_gg_block_and_lines_equal_ggs_own_golden_byte_for_byte(watch_on):
    gold = {r["symbol"]: r for r in _strict_load(P.GG_GOLDEN)["rows"]}
    rows = {r["symbol"]: r for r in watch_on["rows"]}
    for s in SEVEN:
        assert P.sorted_json(rows[s].get("gg_entry")) == P.sorted_json(gold[s].get("gg_entry")), s
        assert ("gg_entry" in rows[s]) == ("gg_entry" in gold[s]), s
        mine = {f["tf"]: [ln for ln in f["tile"]["lines"] if ln.get("src") == "gg"] for f in rows[s]["frames"]}
        theirs = {f["tf"]: [ln for ln in f["tile"]["lines"] if ln.get("src") == "gg"] for f in gold[s]["frames"]}
        assert P.sorted_json(mine) == P.sorted_json(theirs), s
    assert _sha(P.GG_GOLDEN) == GG_SHA_AT_IMPORT
    assert _sha(P.GG_GOLDEN)[:16] == GG_GOLDEN_SHA16


def test_pb_lines_come_after_every_gg_line_on_each_frame(watch_on):
    for r in watch_on["rows"]:
        for f in r["frames"]:
            srcs = [ln.get("src") for ln in f["tile"]["lines"]]
            if PBL.SRC in srcs:
                first = srcs.index(PBL.SRC)
                assert all(s == PBL.SRC for s in srcs[first:]), (r["symbol"], f["tf"])
                assert len(srcs) - first <= PBL.MAX_LINES
                assert f["tf"] in PBL.WATCH_DRAW_FRAMES


# ── the 🚩 fixture ────────────────────────────────────────────────────────────────────────────────────────────────
def test_cards_fixture_golden_equals_a_fresh_build(world):
    body = cards_fixture(world=world)
    assert P.sorted_json(cards_fixture()) == P.sorted_json(body)                        # deterministic
    tiles = [t for t in body["board"]["tiles"] if t.get("bars")]
    assert any(PBL.TILE_KEY in t for t in tiles) and any(PBL.TILE_KEY not in t for t in tiles)
    assert set(body["frames"]) == {t["symbol"] for t in tiles}
    written, equal = P.write_or_compare(P.CARDS_OUT, body)
    assert equal, f"{P.CARDS_OUT} differs from a fresh build — regenerate with {P.WRITE_ENV}=1"


def test_cards_keep_buy_stop_first_and_change_only_by_pb_leaves(world):
    on, off = cards_fixture(world=world), cards_fixture(world=world, pb_on=False)
    st, _s1 = world
    for t_on, t_off in zip(on["board"]["tiles"], off["board"]["tiles"]):
        g = t_on.get("gajjala") or {}
        doc = st.get_read(TR.S, t_on["symbol"]) or {}
        read = (doc.get("setups") or {}).get(g.get("setup")) or {}
        n = len(GT._tile_lines(read))
        assert n >= 1
        assert t_on["lines"][:n] == t_off["lines"][:n] == P._strict(GT._tile_lines(read)), t_on["symbol"]
        assert _lines_extend(t_off["lines"], t_on["lines"])
    paths = GP.diff_paths(off["board"], on["board"])
    assert paths and _bad_paths(paths, CARDS_ALLOWED) == []
    for p in paths:
        m = re.match(r"^tiles\[(\d+)\]\.lines\[(\d+)\]", p)
        if m:
            assert on["board"]["tiles"][int(m.group(1))]["lines"][int(m.group(2))]["src"] == PBL.SRC
    assert on["frames"] == off["frames"]                                                 # the GET frames never carry 📍
    tile = next(t for t in on["board"]["tiles"] if t["symbol"] == WITH_BLOCK)
    assert on["board"][PBL.BOARD_TEXT_KEY] == PBL.rules_line()
    assert tile[PBL.TILE_KEY]["title"].endswith("5-min chart, 11:10")


# ── the census ────────────────────────────────────────────────────────────────────────────────────────────────────
def _fixture_frames(rules):
    out = {}
    for i, (sym, setups, last) in enumerate(GP.fixture_names()):
        out[sym] = B.build_frames(sym, P.FIXTURE_SESSION, P.FIXTURE_NOW, None,
                                  GP.synthetic_minutes(P.FIXTURE_SESSION, last, GP._levels(setups), i + 1), rules=rules)
    out[P.AMD_SYM] = B.build_frames(P.AMD_SYM, P.FIXTURE_SESSION, P.FIXTURE_NOW, None,
                                    P.amd_minutes(P.FIXTURE_SESSION), rules=rules)
    return out


def _consts():
    return {k: getattr(PBL, k) for k in ("ON", "FVG_SKIP_TIME_HOLES", "PULLBACK_RULE", "KINDS_ON", "FVG_PICK",
                                         "MAX_LINES")}


def test_census_counts_and_restores_every_constant():
    before = _consts()
    c = P.census(_fixture_frames(C.FRAMES), watch=True)
    assert _consts() == before
    assert c["names"] == 8
    assert c["cards by lines"].get("0 · none") == 3
    assert sum(c["FVG lines by gap_status"].values()) == 5
    assert c["AMD low sweeps in distribution"]["kept"] == 1
    g = P.census(_fixture_frames(None), watch=False)
    assert g["dropped (stop traded on 1-min since)"] == {"fvg": 0, "amd": 0}
    assert _consts() == before


def test_NEGATIVE_census_restores_the_flipped_constant_after_a_raise(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("engine down")
    monkeypatch.setattr(PBL, "fvg_candidate", boom)
    with pytest.raises(RuntimeError):
        P.census(_fixture_frames(C.FRAMES), watch=True)
    assert PBL.FVG_SKIP_TIME_HOLES is True
    with pytest.raises(ZeroDivisionError):
        with P.flipped(PBL, ON=False, MAX_LINES=99):
            raise ZeroDivisionError
    assert PBL.ON is True and PBL.MAX_LINES == 2


def test_each_surface_uses_its_own_frames_path(monkeypatch):
    seen = []
    monkeypatch.setattr(B, "frames_for", lambda syms, session, now, **k: seen.append(k.get("rules")) or {})
    P.watch_frames(["AAA"], P.FIXTURE_SESSION, P.FIXTURE_NOW)
    P.gg5_frames(["AAA"], P.FIXTURE_SESSION, P.FIXTURE_NOW)
    assert seen == [C.FRAMES, None]                                       # None = the pass's own (GG5) rules


# ── the priors live in the doc [C8] ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.skipif(not DOC.exists(), reason="the doc is not reachable from this root (e.g. inside the container)")
def test_every_prior_quote_and_its_serve_flag_is_in_the_doc():
    text = DOC.read_text(encoding="utf-8")
    assert len(PBL.PRIORS) == 5
    for p in PBL.PRIORS:
        assert p["quote"] in text, p["key"]
        assert p["key"] in text and p["lead"] in text, p["key"]
    for w in ("UNMEASURED", "display only", "🔴", "verify-pblines"):
        assert w in text
    assert not re.search(r"bounc|\bedges?\b|\bsignals?\b", text, re.I)


PIN_STAMP = "PIN MOVED 2026-12-02"


def _pins_paragraph(text: str) -> str:
    start = text.index("- Pins moved:")
    end = text.index("\n## ", start)
    return text[start:end]


def _moved_pin_files() -> list[str]:
    out = []
    for base, globs in ((ROOT / "backend" / "tests", ("*.py",)), (ROOT / "frontend" / "src", ("*.ts", "*.tsx"))):
        for g in globs:
            for f in base.rglob(g):
                if "node_modules" in f.parts or f.resolve() == Path(__file__).resolve():
                    continue
                if PIN_STAMP in f.read_text(encoding="utf-8", errors="ignore"):
                    out.append(f.relative_to(ROOT).as_posix())
    return sorted(out)


def _unlisted(paragraph: str, files: list[str]) -> list[str]:
    return [f for f in files if f not in paragraph]


@pytest.mark.skipif(not DOC.exists(), reason="the doc is not reachable from this root")
def test_every_moved_pin_is_listed_in_the_doc():
    files = _moved_pin_files()
    assert "frontend/src/lib/videoLook.test.ts" in files
    assert "backend/tests/test_gajjala_watch_hook_2026_11_15.py" in files
    assert _unlisted(_pins_paragraph(DOC.read_text(encoding="utf-8")), files) == []


@pytest.mark.skipif(not DOC.exists(), reason="the doc is not reachable from this root")
def test_NEGATIVE_a_moved_pin_missing_from_the_doc_is_caught():
    para = _pins_paragraph(DOC.read_text(encoding="utf-8"))
    hook = "backend/tests/test_gajjala_watch_hook_2026_11_15.py"
    assert _unlisted(para.replace(hook, ""), [hook]) == [hook]
    assert _unlisted(para, ["backend/tests/test_not_a_real_pin_2026_12_02.py"]) != []


@pytest.mark.skipif(not DOC.exists(), reason="the doc is not reachable from this root")
def test_NEGATIVE_a_quote_missing_from_the_doc_is_caught():
    text = DOC.read_text(encoding="utf-8")
    assert ("premarket lows +7.6 pp [5.57, 9.71]" in text) is False                  # one digit off → absent


# ── NEGATIVES ─────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("meth", list(GP.WRITES))
def test_NEGATIVE_every_write_of_both_wrappers_raises(meth):
    tiles = VPP.ReadOnlyDb({C.COLL_TILES: GP.Coll([{"_id": "A"}])}, C.COLL_TILES, {"A": {"x": 1}}, PBL.TILE_KEY)
    with pytest.raises(RuntimeError):
        getattr(tiles[C.COLL_TILES], meth)({})
    reads = P.InjectReadsColl(GP.Coll([{"_id": "k", "symbol": "A"}]), {"A": {"x": 1}}, PBL.TILE_KEY)
    with pytest.raises(RuntimeError):
        getattr(reads, meth)({})
    assert reads.find({})[0][PBL.TILE_KEY] == {"x": 1} and reads.find_one({})[PBL.TILE_KEY] == {"x": 1}
    assert PBL.TILE_KEY not in P.InjectReadsColl(GP.Coll([{"_id": "k", "symbol": "B"}]), {"A": 1}, "k2").find_one({})


def _short_store():
    return ST.GajjalaStore({n: GP.Coll([{"_id": "r", "date": P.FIXTURE_SESSION.isoformat(), "symbol": "BBB",
                                         "setups": {}}] if n == ST.READS else []) for n in ST.ALL})


def test_NEGATIVE_exit_2_on_a_missing_cache_day(monkeypatch):
    monkeypatch.setattr(VPP, "board_names", lambda db, now: (P.FIXTURE_SESSION, ["AAA"]))
    monkeypatch.setattr(VPP, "cached_day", lambda sym, day: sym != "AAA")
    lines = []
    assert P.measure({}, P.FIXTURE_NOW, out=lines.append, store=_short_store()) == VPP.EXIT_SHORT == 2
    assert any(ln.startswith("SHORT") and "AAA" in ln for ln in lines)


def test_NEGATIVE_exit_2_on_no_names(monkeypatch):
    monkeypatch.setattr(VPP, "board_names", lambda db, now: (P.FIXTURE_SESSION, []))
    monkeypatch.setattr(VPP, "cached_day", lambda sym, day: True)
    assert P.measure({}, P.FIXTURE_NOW, out=lambda *_: None, store=_short_store()) == 2


# ── --allow-missing (refix 2026-12-02: the 15:20 ET run exited 2 on 3 👀 / 5 🚩 uncached names) ────────────────────
def _partial_world(monkeypatch, w_names, g_names, uncached):
    monkeypatch.setattr(VPP, "board_names", lambda db, now: (P.FIXTURE_SESSION, list(w_names)))
    monkeypatch.setattr(VPP, "cached_day", lambda sym, day: sym not in uncached)
    seen = []
    monkeypatch.setattr(P, "frames_by_day", lambda pairs, build: seen.append(dict(pairs)) or {})
    st = ST.GajjalaStore({n: GP.Coll([{"_id": f"r{i}", "date": P.FIXTURE_SESSION.isoformat(), "symbol": s,
                                       "setups": {}} for i, s in enumerate(g_names)] if n == ST.READS else [])
                          for n in ST.ALL})
    return st, seen


def test_allow_missing_leaves_out_and_lists_the_uncached_names(monkeypatch):
    st, seen = _partial_world(monkeypatch, ["AAA", "BBB"], ["AAA", "CCC", "DDD"], {"BBB", "DDD"})
    lines = []
    rc = P.measure({}, P.FIXTURE_NOW, out=lines.append, store=st, allow_missing=True)
    assert rc == 2 and lines[-1].startswith("SHORT: no frames built")         # the stubbed frames path built none
    part = [ln for ln in lines if ln.startswith("PARTIAL")]
    assert len(part) == 1 and "👀 1 of 2" in part[0] and "🚩 2 of 3" in part[0]
    assert "['BBB']" in part[0] and "['DDD']" in part[0]
    assert [sorted(p) for p in seen] == [["AAA"], ["AAA", "CCC"]]               # the missing names never reach frames


def test_NEGATIVE_without_the_flag_a_missing_name_still_exits_2(monkeypatch):
    st, seen = _partial_world(monkeypatch, ["AAA", "BBB"], ["AAA"], {"BBB"})
    lines = []
    assert P.measure({}, P.FIXTURE_NOW, out=lines.append, store=st) == 2
    assert seen == [] and not any(ln.startswith("PARTIAL") for ln in lines)
    assert any(ln.startswith("SHORT: no result recorded") and "BBB" in ln for ln in lines)


@pytest.mark.parametrize("w_names,g_names,uncached", [(["AAA"], ["CCC"], {"AAA"}), (["AAA"], ["CCC"], {"CCC"}),
                                                     ([], ["CCC"], set())])
def test_NEGATIVE_allow_missing_still_exits_2_when_a_surface_has_no_covered_name(monkeypatch, w_names, g_names,
                                                                                 uncached):
    st, seen = _partial_world(monkeypatch, w_names, g_names, uncached)
    lines = []
    assert P.measure({}, P.FIXTURE_NOW, out=lines.append, store=st, allow_missing=True) == 2
    assert seen == [] and any(ln.startswith("SHORT: no result recorded") for ln in lines)


def test_allow_missing_flag_reaches_measure_and_defaults_off(monkeypatch):
    got = []
    monkeypatch.setattr(P, "measure", lambda db, now, **k: got.append(k) or 0)
    assert P.main(["--measure"], db={}) == 0 and P.main(["--measure", "--allow-missing"], db={}) == 0
    assert got == [{"allow_missing": False}, {"allow_missing": True}]


def test_NEGATIVE_the_probe_names_no_gg_module_path():
    assert "gajjala_watch.gg_entry" not in PROBE_SRC
    for node in ast.walk(ast.parse(PROBE_SRC)):
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""] + [f"{node.module}.{a.name}" for a in node.names]
        else:
            continue
        for m in mods:
            assert "gg_entry" not in m.split("."), m


def test_NEGATIVE_the_probe_writes_nothing_but_the_fixture():
    for word in ("update_one(", "insert_one(", "replace_one(", "delete_one(", "bulk_write(", "docker cp"):
        assert word not in PROBE_SRC, word
    assert "cheetah-market-app-api-1" in PROBE_SRC                         # named only as the container it never uses


@pytest.mark.parametrize("path", [P.WATCH_OUT, P.CARDS_OUT])
def test_NEGATIVE_no_fixture_value_is_nan_or_infinity(path):
    assert path.exists(), f"{path} missing — run {P.WRITE_ENV}=1 once"
    body = _strict_load(path)
    json.dumps(body, allow_nan=False)
    assert not re.search(r"\bNaN\b|Infinity", path.read_text(encoding="utf-8"))


def test_NEGATIVE_no_pullback_names_carry_nothing_pb(watch_on, world):
    rows = {r["symbol"]: r for r in watch_on["rows"]}
    for s in P.NONE_NAMES:
        assert PBL.TILE_KEY not in rows[s]
        assert not [ln for f in rows[s]["frames"] for ln in f["tile"]["lines"] if ln.get("src") == PBL.SRC]
    card = next(t for t in cards_fixture(world=world)["board"]["tiles"] if t["symbol"] == WITHOUT_BLOCK)
    assert PBL.TILE_KEY not in card and not [ln for ln in card["lines"] if ln.get("src") == PBL.SRC]


def test_NEGATIVE_no_fixture_line_sits_at_or_above_now(watch_on, world):
    n = 0
    for r in watch_on["rows"]:
        f1 = next(f for f in r["frames"] if f["tf"] == C.AXIS_FRAME)
        now = f1["tile"]["bars"][-1]["c"]
        for f in r["frames"]:
            for ln in f["tile"]["lines"]:
                if ln.get("src") == PBL.SRC:
                    n += 1
                    assert ln["price"] < now and ln["tone"] == PBL.TONE and ln["ctx"] is True, (r["symbol"], ln)
    for t in cards_fixture(world=world)["board"]["tiles"]:
        for ln in t.get("lines") or []:
            if ln.get("src") == PBL.SRC:
                n += 1
                assert ln["price"] < t["bars"][-1]["c"], (t["symbol"], ln)
    assert n > 0


def test_NEGATIVE_write_or_compare_never_writes_without_the_flag(tmp_path, monkeypatch):
    monkeypatch.delenv(P.WRITE_ENV, raising=False)
    target = tmp_path / "x.json"
    assert P.write_or_compare(target, {"a": 1}) == (False, False) and not target.exists()
    monkeypatch.setenv(P.WRITE_ENV, "0")
    assert P.write_or_compare(target, {"a": 1}) == (False, False) and not target.exists()
    monkeypatch.setenv(P.WRITE_ENV, "1")
    assert P.write_or_compare(target, {"a": 1}) == (True, True) and target.exists()
    monkeypatch.delenv(P.WRITE_ENV)
    assert P.write_or_compare(target, {"a": 2}) == (False, False)
