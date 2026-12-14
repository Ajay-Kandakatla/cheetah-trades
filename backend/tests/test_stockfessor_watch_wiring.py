"""🎓 Stock Fessor — the 👀 Watch wiring (spec stockfessor rev 5, WP-4 `sf-gg-wiring`, 2026-12-13).

Ajay 2026-12-13 (HIS Q9 "Everywhere"): the 🎓 label on 👀 Watch A+ rows too — label only. The ONE edit: in
`payload._build`, right after the per-row loop (before `pb_any`), a fenced call to `stockfessor.tagging.tag_watch(rows,
siso)` on the full board AND the `only` poll (the route is owner-only, gajjala_watch/api.py). The tagging module is a
FAKE injected with `monkeypatch.setitem(sys.modules, …)`. NEGATIVES: a raising tagger → the payload byte-identical to
tags-off and ONE warning carrying the type name only; a tagging fake changes nothing but `sf_text` / `sf_title` —
`full_blocked`, `sections`, row order, `auto`, `runners`, `pass` unchanged. Harness: test_gajjala_watch_aplus_2026_11_17.
"""
from __future__ import annotations

import json
import logging
import sys

import pytest

from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import payload as PL
from tests.test_gajjala_watch_aplus_2026_11_17 import Boards, _r, _read, _set, stubs  # noqa: F401 — stubs = autouse
from tests.test_gajjala_watch_api_2026_11_15 import FRI_IN, SESSION, _db, _doc
from tests.test_gajjala_watch_auto_served_2026_11_17 import _entry

TAGGING_MOD = "chart_maps.stockfessor.tagging"
TAG_KEYS = ("sf_text", "sf_title")              # = the frozen §3.7 tagging.TAG_KEYS
FAKE_TEXT, FAKE_TITLE = "FAKE-SF-TEXT", "FAKE-SF-TITLE"


class Tagger:
    """A fake `stockfessor.tagging`. mode "noop" / "boom" / "aplus" (tags rows with a dict `aplus` or an auto `why` of
    WC.AUTO_APLUS_WHY — the §3.7 plan_watch rule, a fake of it)."""

    def __init__(self, mode="noop"):
        self.mode, self.calls = mode, []

    def tag_board(self, out, session_iso, sub_k):
        raise AssertionError("the Watch never calls tag_board")

    def tag_watch(self, rows, siso):
        self.calls.append({"rows": rows, "siso": siso, "symbols": [r["symbol"] for r in rows],
                           "keys": [set(r) for r in rows]})
        if self.mode == "boom":
            raise RuntimeError("tagger down key=SECRET-TEXT")
        if self.mode != "aplus":
            return 0
        n = 0
        for r in rows:
            if isinstance(r.get("aplus"), dict) or (r.get("auto") or {}).get("why") == C.AUTO_APLUS_WHY:
                r["sf_text"], r["sf_title"] = FAKE_TEXT, FAKE_TITLE
                n += 1
        return n


def install(monkeypatch, tagger):
    monkeypatch.setitem(sys.modules, TAGGING_MOD, tagger)          # None → the import raises = tags off
    return tagger


def boards(monkeypatch):
    return _set(monkeypatch, Boards(gg5=[_read("OMH", {"kiss_fly": _r("aplus")})],
                                    gg1=[_read("ZZZ", {"bull_flag": _r("aplus")})]))


def build(db=None, only=None):
    out = PL.build(FRI_IN, db=db or _db(["OMH", "NVDA"]), only=only)
    assert out["state"] == "ok"
    return json.loads(json.dumps(out, ensure_ascii=False, default=str, allow_nan=False))


def diff(a, b, path=()):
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


# ── the call ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_full_board_calls_tag_watch_once_with_the_post_loop_rows(monkeypatch, stubs):
    stubs.entries = [_entry("ZZZ")]
    boards(monkeypatch)
    t = install(monkeypatch, Tagger())
    out = build()
    assert len(t.calls) == 1
    c = t.calls[0]
    assert c["siso"] == SESSION and c["symbols"] == ["OMH", "NVDA", "ZZZ"]
    for keys in c["keys"]:                                     # after the loop: every per-row key is already set
        assert {"aplus", "auto", "tags", "float", "added_at", "levels"} <= keys
    assert [r["symbol"] for r in out["rows"]] == ["OMH", "NVDA", "ZZZ"]


def test_only_poll_calls_tag_watch_once_too(monkeypatch):
    boards(monkeypatch)
    t = install(monkeypatch, Tagger("aplus"))
    out = build(only=["OMH"])
    assert len(t.calls) == 1 and t.calls[0]["symbols"] == ["OMH"] and t.calls[0]["siso"] == SESSION
    assert out["rows"][0]["sf_text"] == FAKE_TEXT and out["rows"][0]["sf_title"] == FAKE_TITLE


def test_the_rows_handed_are_the_served_rows(monkeypatch):
    boards(monkeypatch)
    t = install(monkeypatch, Tagger())
    out = PL.build(FRI_IN, db=_db(["OMH", "NVDA"]), only=["OMH", "NVDA"])
    assert [id(r) for r in t.calls[0]["rows"]] == [id(r) for r in out["rows"]]


# ── label only ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_tagging_fake_changes_only_sf_text_and_sf_title(monkeypatch, stubs):
    stubs.entries = [_entry("ZZZ")]
    boards(monkeypatch)
    install(monkeypatch, None)
    base = build()
    install(monkeypatch, Tagger("aplus"))
    tagged = build()
    d = diff(base, tagged)
    assert d and all(w == "added" and p[-1] in TAG_KEYS for p, w in d), d
    rows = {r["symbol"]: r for r in tagged["rows"]}
    assert rows["OMH"]["sf_text"] == FAKE_TEXT and rows["ZZZ"]["sf_text"] == FAKE_TEXT
    assert "sf_text" not in rows["NVDA"] and "sf_title" not in rows["NVDA"]          # NEG: not A+ → no key


def test_NEGATIVE_blocked_sections_order_auto_runners_pass_unchanged_with_tags(monkeypatch, stubs):
    syms = ["S%02d" % i for i in range(C.MAX_SYMBOLS)]
    stubs.entries = [_entry("ZZZ")]
    _set(monkeypatch, Boards(gg5=[_read(s, {"kiss_fly": _r("aplus")}) for s in syms],
                             gg1=[_read("ZZZ", {"bull_flag": _r("aplus")})]))
    db = _db(syms)
    for s in syms[:3]:
        db[C.COLL_TILES].docs[s] = _doc(s)
    install(monkeypatch, None)
    base = build(db=db)
    t = install(monkeypatch, Tagger("aplus"))
    tagged = build(db=db)
    assert base["full_blocked"] is True and tagged["full_blocked"] is True
    for k in ("full", "full_blocked", "full_text", "sections", "auto", "pass", "symbols", "info", "legend"):
        assert base.get(k) == tagged.get(k), k
    assert base.get("runners") == tagged.get("runners")
    assert [r["symbol"] for r in base["rows"]] == [r["symbol"] for r in tagged["rows"]]
    assert [(r.get("auto"), r.get("org"), r.get("aplus")) for r in base["rows"]] == \
           [(r.get("auto"), r.get("org"), r.get("aplus")) for r in tagged["rows"]]
    assert sum("sf_text" in r for r in tagged["rows"]) == len(syms) + 1 and len(t.calls) == 1


def test_NEGATIVE_a_raising_tagger_is_byte_identical_and_warns_once_with_the_type_only(monkeypatch, caplog):
    boards(monkeypatch)
    install(monkeypatch, Tagger("noop"))
    off = build()
    t = install(monkeypatch, Tagger("boom"))
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala_watch.payload"):
        on = build()
    assert on == off and len(t.calls) == 1
    sf = [r.getMessage() for r in caplog.records if "stockfessor" in r.getMessage()]
    assert sf == ["gajjala_watch: stockfessor tags failed: RuntimeError"]
    assert not any("SECRET-TEXT" in r.getMessage() for r in caplog.records)


def test_NEGATIVE_an_absent_tagging_module_is_tags_off_and_the_board_answers(monkeypatch, caplog):
    boards(monkeypatch)
    install(monkeypatch, Tagger("noop"))
    off = build()
    install(monkeypatch, None)
    with caplog.at_level(logging.WARNING, logger="chart_maps.gajjala_watch.payload"):
        on = build()
    assert on == off
    assert [r.getMessage() for r in caplog.records if "stockfessor" in r.getMessage()] == \
           ["gajjala_watch: stockfessor tags failed: ModuleNotFoundError"]


def test_NEGATIVE_a_non_a_plus_board_tags_nothing(monkeypatch):
    _set(monkeypatch, Boards())
    t = install(monkeypatch, Tagger("aplus"))
    out = build()
    assert len(t.calls) == 1 and not any(k in r for r in out["rows"] for k in TAG_KEYS)


def test_NEGATIVE_the_call_sits_after_the_row_loop_before_pb_any():
    import inspect
    src = inspect.getsource(PL._build)
    i, j, k = src.index("for r in rows:"), src.index("_sf_tags(rows, siso)"), src.index("pb_any = any(")
    assert i < j < k and src.count("_sf_tags(") == 1
    assert src.index("if C.SECTIONS_ON:") > j and src.index("runners_section(") > j
