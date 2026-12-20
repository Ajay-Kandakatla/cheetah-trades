"""📰 Overnight-news chip — the engine (spec news_track/build/spec.md §3.1, rev 2, WP be-chip tests 1-14).

Ajay 2026-12-20, verbatim: "During our scan for all stocks use this new results to have a bullish or bearish sentiment
and also maintaing a track record... of if the reaction is actual winrate"

Fakes only: no Mongo, no network, no model call. The track module is ALWAYS a fake injected into sys.modules (it may
not exist while this package is built, and the real one would spawn a thread). NEGATIVES are marked N in the names.
"""
from __future__ import annotations

import copy
import json
import math
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import chart_maps
from chart_maps import news_overnight as NO
from chart_maps import news_overnight_chip as NOCH
from chart_maps import news_overnight_core as C

NOW = datetime(2026, 12, 20, 17, 0, tzinfo=timezone.utc)          # a Sunday → the view serves Mon 2026-12-21
FIXTURE = Path(__file__).parent / "fixtures" / "news_overnight" / "live_show_2026_12_21.json"
TRACK = "chart_maps.news_overnight_track"


class _Cursor:
    def __init__(self, rows):
        self.rows = list(rows)

    def sort(self, key, direction=1):
        self.rows.sort(key=lambda d: d.get(key) or "", reverse=direction < 0)
        return self

    def limit(self, n):
        self.rows = self.rows[:n]
        return self

    def __iter__(self):
        return iter(copy.deepcopy(self.rows))


class FakeColl:
    """`find` (filter by equality) and nothing else: any other method is recorded and refused."""

    def __init__(self, rows=(), *, raise_find=False):
        self.rows = [copy.deepcopy(r) for r in rows]
        self.calls = []
        self.raise_find = raise_find

    def __bool__(self):
        raise NotImplementedError("Collection objects do not implement truth value testing or bool()")

    def find(self, flt=None, projection=None):
        self.calls.append(("find", copy.deepcopy(flt)))
        if self.raise_find:
            raise RuntimeError("store read failed")
        return _Cursor(d for d in self.rows if all(d.get(k) == v for k, v in (flt or {}).items()))

    def __getattr__(self, name):
        def _call(*a, **k):
            self.calls.append((name, a))
            raise AssertionError("unexpected store call %s" % name)
        return _call


def _cur() -> str:
    return C.current_session(NOW).isoformat()


def _label(ticker, label, i, *, session=None, pv=None, before=True, name=None):
    session = session or _cur()
    ep = int(C.window_for(datetime.strptime(session, "%Y-%m-%d").date())[0].timestamp()) + 60 * i
    return {"article_id": "mv:%d" % i, "ticker": ticker, "prompt_version": pv or C.NO_PROMPT_VERSION,
            "session": session, "published_epoch": ep, "published_iso": C.iso_z(ep), "publisher": "P",
            "title": "%s headline %d" % (ticker, i), "url": "https://ex.com/%d" % i, "name": name or ticker + " Co",
            "label": label, "scored_at_epoch": ep + 5, "scored_before_open": before}


def _fake_track(line=None, *, raises=False):
    mod = types.ModuleType(TRACK)
    mod.calls = []

    def cached_line(now=None, **k):
        mod.calls.append(now)
        if raises:
            raise RuntimeError("track down")
        return line
    mod.cached_line = cached_line
    return mod


def _install_track(monkeypatch, mod):
    monkeypatch.setitem(sys.modules, TRACK, mod)
    monkeypatch.setattr(chart_maps, "news_overnight_track", mod, raising=False)


@pytest.fixture(autouse=True)
def _iso(monkeypatch):
    NOCH._reset()
    _install_track(monkeypatch, _fake_track(None))
    monkeypatch.setattr(C, "coll", lambda name: None)
    yield
    NOCH._reset()


def _map(rows, **k):
    k.setdefault("now", NOW)
    return NOCH.chip_map(labels=FakeColl(rows), **k)


# ── 1. sides, counts, score, href, text, five title lines ───────────────────────────────────────────────────────
def test_sides_counts_score_href_text_and_the_five_title_lines():
    rows = [_label("AAAA", "YES", 1), _label("BBBB", "NO", 2), _label("BBBB", "NO", 3), _label("BBBB", "YES", 4),
            _label("CCCC", "UNKNOWN", 5)]
    p = _map(rows, track_line="Track record: a line.")
    cur = _cur()
    assert cur == C.current_session(NOW).isoformat()
    win = C.window_label(C.current_session(NOW))
    assert p["ok"] is True and p["session"] == cur and p["window"] == win
    assert p["counts"] == {"bullish": 1, "bearish": 1, "no_read": 1}
    assert p["refresh_sec"] == C.NO_REFRESH_SEC and p["href"] == NOCH.HREF_FMT % cur
    a, b, c = p["by_symbol"]["AAAA"], p["by_symbol"]["BBBB"], p["by_symbol"]["CCCC"]
    assert (a["side"], a["n"], a["yes"], a["no"], a["unknown"], a["score"]) == ("bullish", 1, 1, 0, 0, 1.0)
    assert (b["side"], b["n"], b["yes"], b["no"], b["unknown"], b["score"]) == ("bearish", 3, 1, 2, 0, -0.33)
    assert (c["side"], c["n"], c["yes"], c["no"], c["unknown"], c["score"]) == ("no_read", 1, 0, 0, 1, 0.0)
    for blk in (a, b, c):
        assert blk["yes"] + blk["no"] + blk["unknown"] == blk["n"]
        assert blk["session"] == cur and blk["href"] == "/chart-maps?tab=news&view=overnight&session=" + cur
        assert blk["badge"] == NOCH.BADGE_UNMEASURED and blk["measured"] is False
    assert a["text"] == "\U0001F4F0 \U0001F7E2 bullish \u00b7 n 1 \u00b7 UNMEASURED"
    assert b["text"] == "\U0001F4F0 \U0001F534 bearish \u00b7 n 3 \u00b7 UNMEASURED"
    assert c["text"] == "\U0001F4F0 no read \u00b7 n 1 \u00b7 UNMEASURED"
    assert a["title"].split("\n") == [
        "Overnight news \u00b7 session %s \u00b7 %s" % (cur, win),
        "1 headline: 1 good, 0 bad, 0 unknown \u2192 bullish (score +1.00)", "From: news feed 1",
        NOCH.UNMEASURED_LINE, "Track record: a line.", NOCH.TAIL_LINE]                       # 2026-12-21: From line
    assert b["title"].split("\n")[1] == "3 headlines: 1 good, 2 bad, 0 unknown \u2192 bearish (score \u22120.33)"
    assert c["title"].split("\n")[1] == "1 headline: 0 good, 0 bad, 1 unknown \u2192 no read (score 0.00)"


def test_N_window_label_raising_leaves_the_session_alone_on_line_one(monkeypatch):
    def _boom(*a, **k):
        raise RuntimeError("calendar")
    monkeypatch.setattr(C, "window_label", _boom)
    p = _map([_label("AAAA", "YES", 1)])
    assert p["ok"] is True and p["window"] is None
    assert p["by_symbol"]["AAAA"]["title"].split("\n")[0] == "Overnight news \u00b7 session %s" % _cur()


# ── 2-3. no labels / refused only ──────────────────────────────────────────────────────────────────────────────
def test_N_no_labels_no_chip_and_with_chips_returns_the_same_object():
    p = _map([])
    assert p["ok"] is True and p["by_symbol"] == {} and p["counts"] == {"bullish": 0, "bearish": 0, "no_read": 0}
    out = {"tiles": [{"symbol": "AAAA"}]}
    got, n = NOCH.with_chips(out, cmap=p)
    assert got is out and n == 0


def test_N_a_symbol_with_only_refused_labels_has_no_chip():
    p = _map([_label("AAAA", C.REFUSED, 1), _label("AAAA", C.REFUSED, 2), _label("BBBB", "YES", 3)])
    assert set(p["by_symbol"]) == {"BBBB"}
    assert p["counts"] == {"bullish": 1, "bearish": 0, "no_read": 0}


# ── 4. the one read ────────────────────────────────────────────────────────────────────────────────────────────
def test_N_the_one_read_and_other_versions_or_sessions_never_surface():
    cur = _cur()
    other = C.prev_session(C.current_session(NOW)).isoformat()
    labels = FakeColl([_label("AAAA", "YES", 1), _label("CHEK", "YES", 2, pv=C.NO_CHECK_VERSION),
                       _label("OLDS", "YES", 3, session=other), _label("PVXX", "NO", 4, pv="other_v")])
    p = NOCH.chip_map(NOW, labels=labels, track_line=None)
    assert labels.calls == [("find", {"session": cur, "prompt_version": C.NO_PROMPT_VERSION})]
    assert set(p["by_symbol"]) == {"AAAA"}


def test_class_share_symbols_are_keyed_in_both_forms():
    p = _map([_label("BRK.B", "YES", 1)])
    assert set(p["by_symbol"]) == {"BRK.B", "BRK-B"}


# ── 5-7. the badge ─────────────────────────────────────────────────────────────────────────────────────────────
def _vdoc(word, **extra):
    d = {"prompt_version": C.NO_PROMPT_VERSION, "verdict": word, "written_at_iso": "2026-12-19T00:00:00Z"}
    if word == "too_small":
        d["primary"] = {"n_sessions": 3, "n_long": 5, "n_short": 2}
    elif word in ("NULL", "EDGE"):
        d.update({"ci_level_pct": 95, "look_sessions": 60, "as_of_session": "2026-12-18",
                  "primary": {"gross_pct": 0.01, "ci_lo_pct": -0.2, "ci_hi_pct": 0.21, "placebo_p": 0.4,
                              "n_sessions": 60, "n_long": 300, "n_short": 300}})
    d.update(extra)
    return d


def test_the_badge_memo_reads_once_per_refresh_interval(monkeypatch):
    verdicts = FakeColl([_vdoc("NULL")])
    monkeypatch.setattr(C, "coll", lambda name: verdicts if name == C.VERDICTS else None)
    rows = [_label("AAAA", "YES", 1)]
    p = _map(rows, track_line=None)
    assert len(verdicts.calls) == 1 and p["badge"] == "NULL"
    _map(rows, now=NOW + timedelta(seconds=C.NO_REFRESH_SEC - 1), track_line=None)
    assert len(verdicts.calls) == 1
    _map(rows, now=NOW + timedelta(seconds=C.NO_REFRESH_SEC + 1), track_line=None)
    assert len(verdicts.calls) == 2
    NOCH._reset()
    _map(rows, now=NOW + timedelta(seconds=C.NO_REFRESH_SEC + 2), track_line=None)
    assert len(verdicts.calls) == 3


def test_the_badge_equals_the_views_badge_for_every_verdict_shape():
    for docs in ([], [_vdoc("too_small")], [_vdoc("NULL")], [{"prompt_version": C.NO_PROMPT_VERSION,
                                                              "verdict": "WAT", "written_at_iso": "x"}],
                 [_vdoc("NULL", primary="garbage")]):
        mine = NOCH.served_badge(FakeColl(docs), now=NOW)
        view = NO.served(start=False, now=NOW, labels=FakeColl(), runs=FakeColl(), reactions=FakeColl(),
                         verdicts=FakeColl(docs))
        assert view["ok"] is True
        assert mine["badge"] == view["badge"] and mine["measured"] == view["measured"], docs
    assert NOCH.UNMEASURED_LINE in NO.NOTE


def test_a_verdict_line_replaces_the_unmeasured_line_and_the_face_carries_its_word():
    p = _map([_label("AAAA", "YES", 1)], verdicts=FakeColl([_vdoc("NULL")]), track_line=None)
    blk = p["by_symbol"]["AAAA"]
    line = C.verdict_view(_vdoc("NULL"))["line"]
    assert blk["title"].split("\n")[3] == line and NOCH.UNMEASURED_LINE not in blk["title"]
    assert blk["text"].endswith("\u00b7 NULL") and blk["badge"] == "NULL" and blk["measured"] is True
    assert p["badge"] == "NULL" and p["measured"] is True


# ── 8. store down ──────────────────────────────────────────────────────────────────────────────────────────────
def test_N_store_down_raising_find_and_raising_aggregate_give_the_down_payload(monkeypatch):
    out = {"tiles": [{"symbol": "AAAA"}]}
    before = copy.deepcopy(out)
    p = NOCH.chip_map(NOW)                                                   # C.coll → None
    assert p["ok"] is False and p["reason"] == NO.STATE_STORE_DOWN and p["by_symbol"] == {}
    assert p["session"] == _cur() and p["badge"] == NOCH.BADGE_UNMEASURED and p["track_line"] is None
    assert p["counts"] == {"bullish": 0, "bearish": 0, "no_read": 0} and p["refresh_sec"] == C.NO_REFRESH_SEC
    assert NOCH.with_chips(out, now=NOW) == (out, 0) and NOCH.with_chips(out, now=NOW)[0] is out
    bad = FakeColl([_label("AAAA", "YES", 1)], raise_find=True)
    assert NOCH.chip_map(NOW, labels=bad)["ok"] is False
    monkeypatch.setattr(C, "coll", lambda name: bad if name == C.LABELS else None)
    assert NOCH.with_chips(out, now=NOW)[0] is out

    def _boom(*a, **k):
        raise RuntimeError("aggregate")
    monkeypatch.setattr(C, "aggregate", _boom)
    assert _map([_label("AAAA", "YES", 1)])["ok"] is False
    got, n = NOCH.with_chips(out, now=NOW)
    assert got is out and n == 0 and out == before


# ── 9. no NaN ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_N_no_nan_anywhere_including_a_forced_non_finite_score(monkeypatch):
    for rows in ([], [_label("AAAA", "YES", 1)], [_label("AAAA", "NO", 1), _label("BBBB", "UNKNOWN", 2)]):
        json.dumps(_map(rows), allow_nan=False)
    real = C.aggregate

    def _nan(docs, **k):
        agg = real(docs, **k)
        for r in agg["bullish"]:
            r["score"] = float("nan")
        return agg
    monkeypatch.setattr(C, "aggregate", _nan)
    p = _map([_label("AAAA", "YES", 1)])
    blk = p["by_symbol"]["AAAA"]
    assert blk["score"] is None and "(score" not in blk["title"]
    json.dumps(p, allow_nan=False)
    for x in (float("inf"), float("-inf"), None, "1.0", True):
        b = NOCH.chip_block({"symbol": "X", "n": 1, "score": x, "headlines": [{"label": "YES"}]}, "bullish",
                            session_iso="2026-12-21", window=None, badge={}, track_line=None)
        assert b["score"] is None and json.dumps(b, allow_nan=False)


def test_N_chip_block_refuses_a_bad_n_or_a_blank_symbol():
    kw = dict(session_iso="2026-12-21", window=None, badge={}, track_line=None)
    for n in (0, -1, None, True, 1.0, "1"):
        assert NOCH.chip_block({"symbol": "X", "n": n, "score": 1.0, "headlines": []}, "bullish", **kw) is None
    for s in ("", "  ", None, 5):
        assert NOCH.chip_block({"symbol": s, "n": 1, "score": 1.0, "headlines": []}, "bullish", **kw) is None
    assert NOCH.chip_block({"symbol": "X", "n": 1, "score": 1.0, "headlines": []}, "sideways", **kw) is None


# ── 10. with_chips never mutates ───────────────────────────────────────────────────────────────────────────────
class _BadSym(str):
    def strip(self, *a):
        raise RuntimeError("strip")


def test_with_chips_never_mutates_what_board_returned(monkeypatch):
    p = _map([_label("AAAA", "YES", 1), _label("BRK.B", "NO", 2), _label("CCCC", "UNKNOWN", 3)])
    shared_inner = {"memo": [1, 2]}
    out = {"tab": "vcp", "tiles": [{"symbol": "AAAA", "x": shared_inner}, {"symbol": "ZZZZ"},
                                   {"symbol": "BRK-B"}, {"symbol": " cccc "}, "not-a-tile", {"symbol": None}],
           "meta": {"k": 1}}
    before = copy.deepcopy(out)
    ids = (id(out), id(out["tiles"]), [id(t) for t in out["tiles"]])
    got, n = NOCH.with_chips(out, cmap=p)
    assert out == before and (id(out), id(out["tiles"]), [id(t) for t in out["tiles"]]) == ids
    assert all("news_overnight" not in t for t in out["tiles"] if isinstance(t, dict))
    assert got is not out and got["tiles"] is not out["tiles"] and n == 3
    assert got["meta"] is out["meta"] and got["tab"] == "vcp"
    assert len(got["tiles"]) == len(out["tiles"])
    for i in (0, 2, 3):
        assert got["tiles"][i] is not out["tiles"][i]
        assert set(got["tiles"][i]) - set(out["tiles"][i]) == {"news_overnight"}
        assert {k: v for k, v in got["tiles"][i].items() if k != "news_overnight"} == out["tiles"][i]
    for i in (1, 4, 5):
        assert got["tiles"][i] is out["tiles"][i]
    assert got["tiles"][0]["news_overnight"]["side"] == "bullish"
    assert got["tiles"][2]["news_overnight"]["side"] == "bearish"                 # BRK-B tile ← BRK.B label
    assert got["tiles"][3]["news_overnight"]["side"] == "no_read"                 # lower-case tile symbol
    assert got["tiles"][0]["news_overnight"] is not p["by_symbol"]["AAAA"]
    assert [t.get("symbol") if isinstance(t, dict) else t for t in got["tiles"]] == \
        [t.get("symbol") if isinstance(t, dict) else t for t in out["tiles"]]


def test_N_with_chips_on_no_tiles_makes_zero_store_calls(monkeypatch):
    labels = FakeColl([_label("AAAA", "YES", 1)])
    monkeypatch.setattr(C, "coll", lambda name: labels if name == C.LABELS else None)
    for out in (None, [], "x", {"tiles": None}, {"tiles": []}, {"tiles": "AAAA"}, {"nope": 1}):
        got, n = NOCH.with_chips(out, now=NOW)
        assert got is out and n == 0
    assert labels.calls == []
    got, n = NOCH.with_chips({"tiles": [{"symbol": "AAAA"}]}, now=NOW)
    assert n == 1 and len(labels.calls) == 1


def test_N_a_tile_that_raises_mid_build_leaves_the_original_whole():
    p = _map([_label("AAAA", "YES", 1)])
    out = {"tiles": [{"symbol": "AAAA"}, {"symbol": _BadSym("BBBB")}]}
    before = copy.deepcopy(out)
    got, n = NOCH.with_chips(out, cmap=p)
    assert got is out and n == 0 and out == before and "news_overnight" not in out["tiles"][0]


# ── 11. no-read chip hidden ────────────────────────────────────────────────────────────────────────────────────
def test_N_sides_shown_without_no_read_hides_the_no_read_chip_but_keeps_its_count(monkeypatch):
    monkeypatch.setattr(NOCH, "SIDES_SHOWN", (NOCH.SIDE_BULL, NOCH.SIDE_BEAR))
    p = _map([_label("AAAA", "YES", 1), _label("CCCC", "UNKNOWN", 2), _label("DDDD", "UNKNOWN", 3)])
    assert set(p["by_symbol"]) == {"AAAA"} and p["counts"]["no_read"] == 2


# ── 12. the track line ─────────────────────────────────────────────────────────────────────────────────────────
def test_the_track_line_rules(monkeypatch):
    rows = [_label("AAAA", "YES", 1)]
    p = _map(rows, track_line=lambda: "Track record \u00b7 one line")
    assert p["by_symbol"]["AAAA"]["title"].split("\n")[4] == "Track record \u00b7 one line"
    assert p["track_line"] == "Track record \u00b7 one line"

    def _boom():
        raise RuntimeError("x")
    for tl in (None, "", "   ", _boom, lambda: None, lambda: "  ", lambda: 5):
        q = _map(rows, track_line=tl)
        assert len(q["by_symbol"]["AAAA"]["title"].split("\n")) == 5 and q["track_line"] is None, tl
    fake = _fake_track("Track record: no session scored before the open has settled yet.")
    _install_track(monkeypatch, fake)
    q = _map(rows)
    assert fake.calls == [NOW] and q["by_symbol"]["AAAA"]["title"].split("\n")[4] == fake.cached_line()


def test_N_a_missing_or_raising_track_module_and_a_none_line_are_never_a_sentence(monkeypatch):
    rows = [_label("AAAA", "YES", 1)]
    for mod in (None, _fake_track(raises=True), _fake_track(None), _fake_track("")):
        _install_track(monkeypatch, mod)
        if mod is None:
            monkeypatch.delattr(chart_maps, "news_overnight_track", raising=False)
        q = _map(rows)
        lines = q["by_symbol"]["AAAA"]["title"].split("\n")
        assert q["ok"] is True and q["track_line"] is None and len(lines) == 5
        assert not any(ln.startswith("Track record") for ln in lines)


# ── 13. source guards ──────────────────────────────────────────────────────────────────────────────────────────
def test_source_guards_on_the_module():
    src = Path(NOCH.__file__).read_text(encoding="utf-8")
    low = src.lower()
    for bad in ("llm", "insert_one", "update_one", "delete", "bounce", "grouped_daily", "load_prices",
                "bulk_cached_frames", "news_overnight_settle", "sepa.prices", "replace_one", "upsert"):
        assert bad not in low, bad
    for need in ("C.aggregate(", "C.current_session(", "C.window_label("):
        assert need in src, need
    assert src.count('"UNMEASURED"') == 1
    assert 'UNMEASURED_LINE = BADGE_UNMEASURED + ' in src
    top = src.split('log = logging.getLogger')[0]
    imports = [ln for ln in top.splitlines() if ln.startswith(("import ", "from "))]
    assert all(ln.split()[1] in ("__future__", "importlib", "logging", "math", "threading", "datetime", "typing",
                                 ".") for ln in imports), imports


# ── 14. the real capture ───────────────────────────────────────────────────────────────────────────────────────
def _docs_from_show(show):
    docs, i = [], 0
    s = show["session"]
    for side in ("bullish", "bearish"):
        for row in show[side]:
            for h in row["headlines"]:
                i += 1
                ep = int(datetime.strptime(h["published_iso"], "%Y-%m-%dT%H:%M:%SZ")
                         .replace(tzinfo=timezone.utc).timestamp())
                docs.append({"article_id": "fx:%d" % i, "ticker": row["symbol"], "session": s,
                             "prompt_version": show["prompt_version"], "published_epoch": ep,
                             "published_iso": h["published_iso"], "publisher": h["publisher"], "title": h["title"],
                             "url": h["url"], "name": row["name"], "label": h["label"],
                             "scored_before_open": True})
    return docs


def test_real_capture_the_chip_sides_equal_the_views_own_lists():
    show = json.loads(FIXTURE.read_text(encoding="utf-8"))
    now = datetime.strptime(show["generated_at_iso"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    p = NOCH.chip_map(now, labels=FakeColl(_docs_from_show(show)), track_line=None)
    assert p["ok"] is True and p["session"] == show["session"] and p["window"] == show["window_label"]
    # 2026-12-21: opinion pages (C.is_opinion on the URL) are excluded at read time inside C.aggregate. The capture
    # predates the rule, so the expected sides are the view's lists MINUS those headlines (asserted on purpose).
    want = {}
    for r in show["bullish"] + show["bearish"]:
        kept = [h for h in r["headlines"] if not C.is_opinion(h["url"])]
        if kept:
            tot = sum(C.NO_LABEL_SCORE[h["label"]] for h in kept)
            want[r["symbol"]] = ("bullish" if tot > 0 else "bearish" if tot < 0 else "no_read", len(kept),
                                 round(tot / len(kept), 2))
    gone = {r["symbol"] for r in show["bullish"] + show["bearish"]} - set(want)
    assert gone and all(all(C.is_opinion(h["url"]) for h in r["headlines"])
                        for r in show["bullish"] + show["bearish"] if r["symbol"] in gone)
    bull = {s for s, b in p["by_symbol"].items() if b["side"] == "bullish"}
    bear = {s for s, b in p["by_symbol"].items() if b["side"] == "bearish"}
    assert bull == {s for s, w in want.items() if w[0] == "bullish"}
    assert bear == {s for s, w in want.items() if w[0] == "bearish"}
    assert p["counts"]["bullish"] == len(bull) and p["counts"]["bearish"] == len(bear)
    for sym, (side, n, score) in want.items():
        blk = p["by_symbol"][sym]
        assert (blk["side"], blk["n"], blk["score"], blk["session"]) == (side, n, score, show["session"])
        assert blk["feeds"] == {C.NO_FEED_MASSIVE: n, C.NO_FEED_ST: 0}
    assert p["badge"] == show["badge"] and all(b["badge"] == p["badge"] for b in p["by_symbol"].values())
    json.dumps(p, allow_nan=False)
    assert not any(isinstance(b["score"], float) and not math.isfinite(b["score"]) for b in p["by_symbol"].values())
