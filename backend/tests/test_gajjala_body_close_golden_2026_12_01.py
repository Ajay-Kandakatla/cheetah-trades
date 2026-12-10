"""🕯 GG5 body-close golden pair (2026-12-01, SPEC bodyclose rev 2 §4 main-session [fixed: C7]).

Ajay 2026-12-01: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it". The shipped mode is
`GC.BREAK_ON = "body_close"`; the GG5 identity goldens (tests/test_gajjala_variant_gg5_identity.py) pin the WICK and
are wick-era listed (tests/wick_era/*.txt). This file pins the SHIPPED mode byte for byte on the SAME day and the SAME
recipe — the identity file's own `scenario` (two real `run.run_pass` on a recording fake store, LIVE and SHADOW) and its
own `_dump` (wall stamps, lease token and pid masked) — through pytest only, hermetic:

  GG_WRITE_GOLDEN=1 python -m pytest tests/test_gajjala_body_close_golden_2026_12_01.py

  tests/fixtures/gajjala/gg5_writes_body_close_2026_12_01.json — every write + every sender payload, body-close mode.
  tests/fixtures/gajjala/gg5_board_body_close_2026_12_01.json  — `tab.build` of every sub over each store.

The fixture day's break bar (GGA's Bull Flag entry bar, 10:35 bucket, label 10:40) CLOSES above its trigger (checked
below, never assumed), so no bar is lifted: the day still holds one 🧠 (10:31) and one A+ (10:41) on the body close.

The key-for-key diff against the wick golden is pinned here too: every differing leaf is `break_on`, `break_close`, or
a string under a word field the spec names (§3.9 words + the 🏁 fold's rule_text, §3.5) — anything else is a BUG. The
diff is recorded in docs/gajjala/body_close_trigger_2026_12_01.md. The wick golden stays untouched and wick-era listed;
the two together pin both modes. A moved byte here is a BUG, never a regen.

Dated regens: 2026-12-10 — Ajay "Gajjalas has a minium of 50c limit" (SCAN_MIN_PRICE 0.10 → 0.50): the body BOARD
regenerated (`GG_WRITE_GOLDEN=1`), 17113 leaves, 6 changed — the Scanner knob text, its provenance and U2's
contradicted text, live and shadow; nothing else (docs/gajjala/scan_floor_50c_2026_12_10.md).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as D
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from tests.fixtures.gajjala import detector_frames as FX
from tests.gg_feed_pin import feed_pinned
from tests.test_gajjala_run import TODAY_1M, at
from tests.test_gajjala_variant_gg5_identity import BOARD as WICK_BOARD
from tests.test_gajjala_variant_gg5_identity import MODES, SUB_KEYS, _dump, scenario
from tests.test_gajjala_variant_gg5_identity import WRITES as WICK_WRITES

FIX = Path(__file__).resolve().parent / "fixtures" / "gajjala"
WRITES = FIX / "gg5_writes_body_close_2026_12_01.json"
BOARD = FIX / "gg5_board_body_close_2026_12_01.json"
RECIPE = "GG_WRITE_GOLDEN=1 python -m pytest tests/test_gajjala_body_close_golden_2026_12_01.py (shipped default)"

# The only leaves the body-close build may move against the wick golden (spec §4 main-session): the two stamp keys,
# and strings under the fields that carry the §3.9 words — the push body / items text (push_broke / push_line /
# push_risk), the 🧠 body (pot_trigger), the card's state_label / plan_text / chart line label (state_* / plan_head /
# buy_label), the 🟢 mark title (green_*), the legend row text, the A+ note and banner title (aplus_note /
# banner_title), the breakout hint (hint_no_break), and the 🏁 fold's rule_text (track_line + track_mix, §3.5).
STAMP_KEYS = (BR.STAMP_KEY, BR.CLOSE_KEY)
WORD_FIELDS = ("body", "text", "title", "label", "note", "plan_text", "state_label", "rule_text", "hint")


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


def _writes(monkeypatch):
    stores, doc = {}, {"_recipe": RECIPE}
    for mode in MODES:
        st, out = scenario(mode, monkeypatch)
        stores[mode], doc[mode] = st, out
    return stores, _dump(doc)


def _board(stores) -> str:
    doc = {"_recipe": RECIPE}
    with feed_pinned():
        for mode, st in stores.items():
            doc[mode] = {k: GT.build(k, now=at(10, 42), store=st, owner=True) for k in SUB_KEYS}
    return _dump(doc)


def _check(path: Path, text: str) -> None:
    if os.environ.get("GG_WRITE_GOLDEN") == "1":
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"missing {path.name} — run: {RECIPE}"
    assert path.read_text(encoding="utf-8") == text, f"a body-close GG5 byte moved in {path.name} — a BUG, never a regen"


def _leaves(o, p=()):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _leaves(v, p + (str(k),))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _leaves(v, p + (str(i),))
    else:
        yield p, o


def leaf_diff(a: dict, b: dict) -> dict:
    """{path: (wick, body)} — a missing side is the string '<absent>'."""
    la, lb = dict(_leaves(a)), dict(_leaves(b))
    miss = "<absent>"
    return {p: (la.get(p, miss), lb.get(p, miss)) for p in set(la) | set(lb)
            if p != ("_recipe",) and la.get(p, miss) != lb.get(p, miss)}


def allowed(path: tuple, wick, body) -> bool:
    if any(k in STAMP_KEYS for k in path):
        return True
    return any(k in WORD_FIELDS for k in path) and isinstance(body, str) and isinstance(wick, str)


@pytest.fixture(scope="module")
def body_docs():
    assert GC.BREAK_ON == BR.BODY, "this file runs on the shipped default — it must be in no wick-era list"
    mp = pytest.MonkeyPatch()
    try:
        stores, wtext = _writes(mp)
        btext = _board(stores)
    finally:
        mp.undo()
    return wtext, btext


# ── the fixture day, checked ─────────────────────────────────────────────────────────────────────────────────────
def test_the_fixture_days_break_bar_closes_above_its_trigger_on_the_body_close():
    """No bar is lifted: GGA's Bull Flag entry bar CLOSES above the trigger (its prior bar's high), so the body read is
    an A+ on the same bar the wick read broke on."""
    bars = FX.bf_bars()                                      # the 5-minute bars TODAY_1M is cut from
    assert TODAY_1M.index.size == 5 * len(bars)
    entry, prior = bars[-1], bars[-2]
    assert entry == FX.BF_E
    assert entry[1] > prior[1] and entry[3] > prior[1]       # the wick AND the close clear the trigger (P2's high)
    r = D.bull_flag(FX.bf_aplus())                           # the shipped default
    assert r["state"] == "aplus" and r[BR.STAMP_KEY] == BR.BODY and r[BR.CLOSE_KEY] == entry[3]
    with BR.using(BR.WICK):
        w = D.bull_flag(FX.bf_aplus())
    assert w["state"] == "aplus" and BR.STAMP_KEY not in w and BR.CLOSE_KEY not in w   # NEGATIVE: no stamp on the wick


def test_body_writes_are_byte_identical(body_docs, monkeypatch):
    wtext, _b = body_docs
    _check(WRITES, wtext)
    doc = json.loads(wtext)
    live = doc["live"]
    assert live["sent"][1] and live["sent_potential"][0]                     # the day still holds one A+ and one 🧠
    assert doc["shadow"]["sent"] == [[], []]                                 # NEGATIVE: shadow never rang an A+
    claims = [w["body"]["upd"]["$setOnInsert"] for w in live["writes"]
              if w["coll"] == ST.ALERTS and "$setOnInsert" in (w["body"].get("upd") or {})
              and w["body"]["upd"]["$setOnInsert"].get("_id") == "GG:2026-10-13|GGA|bull_flag"]
    stamped = [c for c in claims if BR.stamped(c)]
    assert len(claims) == 1 and stamped == claims, "the ONE A+ claim carries break_on: body_close"
    for c in stamped:
        assert c[BR.CLOSE_KEY] > c["trigger"]                                # the entry bar CLOSED above the trigger
    body = live["sent"][1][0][1]["body"]
    assert "closed" in body and "above the trigger" in body                  # the push words the close (§3.9 push_broke)


def test_body_board_is_byte_identical(body_docs):
    _w, btext = body_docs
    _check(BOARD, btext)
    doc = json.loads(btext)
    for mode in MODES:
        assert set(doc[mode]) == set(SUB_KEYS)
        for k, b in doc[mode].items():
            assert b["tab"] == "gajjala", k


def test_NEGATIVE_the_wick_goldens_are_a_different_file_and_untouched_here(body_docs):
    wtext, btext = body_docs
    assert WICK_WRITES.read_text(encoding="utf-8") != wtext                  # the two modes are NOT the same bytes
    assert WICK_BOARD.read_text(encoding="utf-8") != btext
    assert WICK_WRITES != WRITES and WICK_BOARD != BOARD


@pytest.mark.parametrize("wick_path,which", [(WICK_WRITES, 0), (WICK_BOARD, 1)])
def test_every_leaf_that_differs_from_the_wick_golden_is_a_stamp_or_a_word(body_docs, wick_path, which):
    """Spec §4 main-session: key for key, every differing leaf is break_on, break_close or a string under a word field
    — anything else (a count, a state, a price, a tile, an order) is a BUG."""
    wick = json.loads(wick_path.read_text(encoding="utf-8"))
    body = json.loads(body_docs[which])
    diff = leaf_diff(wick, body)
    assert diff, "the shipped mode moves at least the stamps"
    bad = {"/".join(p): v for p, v in diff.items() if not allowed(p, *v)}
    assert not bad, bad
    if which == 0:                                                           # WRITES: the stamps ride every read / claim
        assert any(BR.STAMP_KEY in p for p in diff) and any(BR.CLOSE_KEY in p for p in diff)
    else:                                                                    # BOARD: the tab serves no stamp key — words only,
        assert all(w != "<absent>" and b != "<absent>" for w, b in diff.values())   # no leaf added or removed, no tile moved
        rule = {p: v for p, v in diff.items() if p[-1] == "rule_text"}
        assert {p[1:] for p in rule} == {("track_record", "track_record", "rule_text")}
        for w, b in rule.values():                                           # the 🏁 fold: appended after today's words
            assert b.startswith(w) and BR.track_line() in b
    for p, (w, _b) in diff.items():                                          # a stamp is ADDED, never changed
        if p[-1] in STAMP_KEYS:
            assert w == "<absent>", "/".join(p)


def test_NEGATIVE_the_diff_checker_catches_a_moved_number_or_state():
    a = {"x": {"state": "aplus", "trigger": 10.0, "body": "broke 10"}}
    assert not [p for p, v in leaf_diff(a, {"x": {"state": "forming", "trigger": 10.0, "body": "broke 10"}}).items()
                if allowed(p, *v)]
    assert not [p for p, v in leaf_diff(a, {"x": {"state": "aplus", "trigger": 9.5, "body": "broke 10"}}).items()
                if allowed(p, *v)]
    ok = leaf_diff(a, {"x": {"state": "aplus", "trigger": 10.0, "body": "closed 10.2 above", "break_on": "body_close"}})
    assert all(allowed(p, *v) for p, v in ok.items()) and len(ok) == 2
