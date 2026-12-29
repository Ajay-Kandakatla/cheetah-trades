"""Antonacci Top 10: the Daily EMA 9 / Daily EMA 21 columns (addendum spec 2026-12-28 §3.4, §3.6, package F).
Display only: no rank, order, tag, card or read may move. Negative cases say NEGATIVE.

The board runs on the frozen world of tests/test_antonacci_build.py; those bars prove behaviour, they choose no number.
"""
from __future__ import annotations

import ast
import copy
import json
import re
from datetime import date
from pathlib import Path

import pytest

from chart_maps import ema_last as EL
from chart_maps import ema_overlay as EO
from chart_maps.gajjala import bars as GB
from sepa import eligibility as E
from sepa.antonacci import build as AB
from sepa.antonacci import ema_columns as EC
from sepa.antonacci import momentum as M
from sepa.antonacci import top_watch as T
from sepa.short_term import charts as SCH
from sepa.short_term import filters as F
from tests import _sst_fixtures as FX
from tests import test_antonacci_build as W
from tests.test_antonacci_build import entry, etf_metas, stock_metas  # noqa: F401
from tests.test_top10_stage2_2026_12_25 import NOW, SOFT, board, stored_only  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]
SESSION = date(2026, 12, 24)
OK = {"known": True, "blocks": False, "text": None, "possible": []}


def by_hand(p: int, t: int) -> float:
    """EMA(p) after closes 1, 2, …, t, seeded on the first close: t − (p−1)/2 · (1 − ((p−1)/(p+1))^(t−1))."""
    return t - (p - 1) / 2 * (1 - ((p - 1) / (p + 1)) ** (t - 1))


def frame(closes, end=SESSION):
    days = FX.market_days(date(2024, 1, 2), end)[-len(closes):]
    return FX.synth(days, closes)


def read(closes, **kw):
    fr = kw.pop("frame", None)
    fr = frame(closes) if fr is None else fr
    kw.setdefault("close", closes[-1])
    kw.setdefault("split", OK)
    return EC.read(fr, session=kw.pop("session", SESSION), **kw)


# ═══════════════════════════════════════════ the pair ═════════════════════════════════════════════════════════════
def test_the_formula_is_the_recurrence_and_its_two_known_numbers():
    for p in (9, 21):
        v = 1.0
        for x in range(2, 26):
            v += 2 / (p + 1) * (x - v)
        assert by_hand(p, 25) == pytest.approx(v, abs=1e-12)
    assert (round(by_hand(9, 25), 6), round(by_hand(21, 25), 6)) == (21.018889, 16.015256)


@pytest.mark.parametrize("t", [21, 25, 60, 500])
def test_last_pair_by_hand(t):
    got = EL.last_pair(range(1, t + 1))
    assert got == {"ema9": round(by_hand(9, t), 6), "ema21": round(by_hand(21, t), 6)}


def test_last_pair_is_the_house_engine_and_the_overlay_within_its_rounding():
    import pandas as pd
    cl = FX.frame("CXW")["close"].astype(float).tolist()
    got = EL.last_pair(cl)
    for tone, _label, period in GB.EMA_TONES:
        assert got[tone] == GB._masked_ema(pd.Series(cl), period)[-1]
        (cur,) = EO.from_closes(cl, 0, len(cl), tones=(tone,))
        assert cur["values"][-1] == EO._served(got[tone])


def test_NEGATIVE_one_close_under_the_period_is_none_never_a_guess():
    assert EL.last_pair(range(1, 9)) == {"ema9": None, "ema21": None}
    nine = EL.last_pair(range(1, 10))
    assert nine["ema9"] == round(by_hand(9, 9), 6) and nine["ema21"] is None
    assert EL.last_pair(range(1, 21))["ema21"] is None and EL.last_pair(range(1, 22))["ema21"] is not None


@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), 0, -1.0, "x"])
@pytest.mark.parametrize("at", [0, 15, -1])
def test_NEGATIVE_a_bad_close_anywhere_blanks_both(bad, at):
    cl = [float(x) for x in range(1, 61)]
    cl[at] = bad
    assert EL.last_pair(cl) == {"ema9": None, "ema21": None} and EL.last_pair([]) == {"ema9": None, "ema21": None}


# ═══════════════════════════════════════════ one row ══════════════════════════════════════════════════════════════
UP = [float(x) for x in range(1, 61)]


def test_read_gives_both_numbers_with_their_day_and_basis():
    assert read(UP) == {"as_of": "2026-12-24", "bars": 60, "basis": "price", "ema9": round(by_hand(9, 60), 6),
                        "ema21": round(by_hand(21, 60), 6), "reason": None, "text": None}
    assert read(UP, session="2026-12-24") == read(UP)


def blank(got, reason, text):
    assert (got["ema9"], got["ema21"], got["reason"], got["text"]) == (None, None, reason, text)


def test_NEGATIVE_no_frame():
    blank(EC.read(None, session=SESSION, close=1.0, split=OK), M.R_NO_FRAME, "no daily bars on file")
    blank(EC.read(frame(UP).iloc[:0], session=SESSION, close=1.0, split=OK), M.R_NO_FRAME, "no daily bars on file")


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0.0, -2.0])
def test_NEGATIVE_a_bad_close(bad):
    blank(read([*UP[:30], bad, *UP[31:]]), M.R_BAD_CLOSE, "a daily close is missing")


def test_NEGATIVE_stale_bars_give_no_number_even_when_the_close_matches():
    got = read(UP, frame=frame(UP, end=date(2026, 12, 23)))
    blank(got, M.R_STALE, "bars stop at 12-23, the list is as of 12-24")
    assert got["as_of"] == "2026-12-23"
    blank(read(UP, session=date(2026, 12, 23)), M.R_STALE, "bars stop at 12-24, the list is as of 12-23")
    blank(read(UP, session=None), M.R_STALE, "bars stop at 12-24, the list is as of no known session")


@pytest.mark.parametrize("close", [60.01, 59.99, None, float("nan"), "x"])
def test_NEGATIVE_the_rows_close_is_not_the_bars_close(close):
    blank(read(UP, close=close), EC.R_BARS_CHANGED, SCH.BARS_CHANGED)


@pytest.mark.parametrize("split,text", [
    (None, F.SPLIT_TEXT), ({}, F.SPLIT_TEXT), ({**OK, "known": False}, F.SPLIT_TEXT), ({**OK, "known": None}, F.SPLIT_TEXT),
    ({**OK, "blocks": True, "text": "split not readable"}, "split not readable"), ({**OK, "blocks": None}, F.SPLIT_TEXT),
    ({**OK, "possible": ["2026-05-01"]}, F.SPLIT_TEXT), ("yes", F.SPLIT_TEXT)])
def test_NEGATIVE_an_unknown_basis_or_a_split_finding_gives_no_number(split, text):
    blank(read(UP, split=split), E.SPLIT, text)


def test_NEGATIVE_short_history_shows_the_nine_only_and_says_what_is_missing():
    got = read(UP[:20])
    assert got["ema9"] == round(by_hand(9, 20), 6) and got["ema21"] is None
    assert (got["reason"], got["text"]) == ("short", "needs 21 daily bars, 20 on file")
    assert read(UP[:21])["reason"] is None
    blank(read(UP[:8]), "short", "needs 9 and 21 daily bars, 8 on file")


# ═══════════════════════════════════════════ attach ═══════════════════════════════════════════════════════════════
def block(*syms):
    return {"as_of": "2026-12-24", "rows": [{"rank": i, "symbol": s, "close": 60.0} for i, s in enumerate(syms, 1)],
            "text": "x"}


def test_attach_copies_and_never_touches_what_it_was_given():
    b, fr = block("AAA", "BBB"), {"AAA": frame(UP), "BBB": frame(UP)}
    b0, fr0 = copy.deepcopy(b), {k: v.copy() for k, v in fr.items()}
    got = EC.attach(b, fr, session=SESSION, split_of=lambda s: OK)
    assert b == b0 and all(fr[k].equals(fr0[k]) for k in fr) and EC.KEY not in b["rows"][0]
    assert [{k: v for k, v in r.items() if k != EC.KEY} for r in got["rows"]] == b0["rows"]
    assert {k: v for k, v in got.items() if k != "rows"} == {k: v for k, v in b0.items() if k != "rows"}
    assert all(r[EC.KEY]["ema9"] is not None for r in got["rows"])


def test_NEGATIVE_a_fault_on_one_row_is_that_rows_own_reason():
    class Broken:
        def __len__(self):
            return 5

        def __getitem__(self, k):
            raise KeyError(k)

    def split_of(s):
        if s == "BBB":
            raise RuntimeError("down")
        return OK
    got = EC.attach(block("AAA", "BBB", "CCC", "DDD"), {"AAA": frame(UP), "BBB": frame(UP), "CCC": Broken()},
                    session=SESSION, split_of=split_of)
    assert [r[EC.KEY]["reason"] for r in got["rows"]] == [None, "error", "error", M.R_NO_FRAME]
    assert got["rows"][0][EC.KEY]["ema21"] == round(by_hand(21, 60), 6)
    blank(got["rows"][1][EC.KEY], "error", "could not be read")


@pytest.mark.parametrize("bad", [None, [], {}, {"rows": None}, {"rows": "x"}])
def test_NEGATIVE_a_block_with_no_list_comes_back_as_it_was(bad):
    assert EC.attach(bad, {}, session=SESSION, split_of=lambda s: OK) == bad


def test_NEGATIVE_a_row_that_is_not_a_row_is_left_alone():
    got = EC.attach({"rows": [None, *block("AAA")["rows"]]}, {"AAA": frame(UP)}, session=SESSION, split_of=lambda s: OK)
    assert got["rows"][0] is None and got["rows"][1][EC.KEY]["reason"] is None


# ═══════════════════════════════════════════ on the board ═════════════════════════════════════════════════════════
def _rows(r):
    return r["top_watch"]["rows"]


def test_the_boards_row_carries_the_ema_of_the_bars_its_close_stands_on(board, stock_metas):             # noqa: F811
    (x,) = _rows(board())
    cl = stock_metas["CART"]["frame"]["close"].astype(float).tolist()
    want = {}
    for p in (9, 21):
        v = cl[0]
        for c in cl[1:]:
            v += 2 / (p + 1) * (c - v)
        want[p] = v
    e = x[EC.KEY]
    assert cl[-1] == x["close"] and (e["as_of"], e["bars"], e["reason"]) == ("2026-12-24", len(cl), None)
    assert e["ema9"] == pytest.approx(want[9], abs=1e-6) and e["ema21"] == pytest.approx(want[21], abs=1e-6)
    json.dumps(x, allow_nan=False)


def test_nothing_else_moves_and_the_list_itself_has_no_such_key(board, monkeypatch):                     # noqa: F811
    seen = []
    real = T.build
    monkeypatch.setattr(T, "build", lambda **k: seen.append(real(**k)) or seen[-1])
    a = board({"PANW": SOFT, "ZS": SOFT})
    assert len(_rows(a)) >= 2 and EC.KEY not in json.dumps(seen, default=str)
    monkeypatch.setattr(EC, "attach", lambda b, *_a, **_k: b)
    b = board({"PANW": SOFT, "ZS": SOFT})
    got = [r.pop(EC.KEY) for r in _rows(a)]
    assert len(got) == len(_rows(b)) and json.dumps(a, default=str) == json.dumps(b, default=str)


def test_the_chart_line_of_the_same_bars_prints_the_columns_number(board, stock_metas):                  # noqa: F811
    """One number for one average: the row, and `last` on a served line over the same closes (2026-12-28)."""
    (x,) = _rows(board())
    cl = stock_metas[x["symbol"]]["frame"]["close"].astype(float).tolist()
    got = {c["tone"]: c["last"] for c in EO.from_closes(cl, len(cl) - 60, len(cl), tones=("ema9", "ema21"))}
    assert got == {k: x[EC.KEY][k] for k in ("ema9", "ema21")} and None not in got.values()


def test_the_splits_not_proven_label_stays_beside_the_numbers_and_the_order_is_the_lists_own(board, monkeypatch):  # noqa: F811
    seen = []
    real = T.build
    monkeypatch.setattr(T, "build", lambda **k: seen.append(real(**k)) or seen[-1])
    rows = _rows(board({"PANW": SOFT, "ZS": SOFT}, splits=stored_only))
    keep = ("rank", "symbol", "split_ok", "split_text", "holding", "tag")
    assert [{k: r[k] for k in keep} for r in rows] == [{k: r[k] for k in keep} for r in seen[-1]["rows"]]
    assert [r["rank"] for r in rows] == list(range(1, len(rows) + 1))
    labelled = [r for r in rows if r["split_ok"] is False]
    assert labelled and all(r["split_text"] == T.SPLIT_NOT_PROVEN and T.SPLIT_SHORT in r["holding"] for r in labelled)
    assert any(r[EC.KEY]["ema9"] is not None for r in labelled)


def test_no_extra_read(board, monkeypatch):                                                               # noqa: F811
    def count():
        calls, asked = [], []
        r = board({"PANW": SOFT}, calls=calls, imap=W._imap("unverified"),
                  splits=lambda syms: asked.append(list(syms)) or W.splits_on_file(syms))
        assert len(_rows(r)) == 2
        return [s for k, s in calls if k == "load"], asked
    with_columns = count()
    assert len(with_columns[0]) == 2 and with_columns[1] == [["CART", "PANW"]]
    monkeypatch.setattr(EC, "attach", lambda b, *_a, **_k: b)
    assert count() == with_columns


def test_the_memos_frames_are_not_changed(entry, stock_metas, etf_metas, monkeypatch):                    # noqa: F811
    held = []
    real = AB.heavy
    monkeypatch.setattr(AB, "heavy", lambda **k: held.append(real(**k)) or held[-1])
    rd = W.world(entry, stock_metas, etf_metas)
    before = {s: m["frame"].copy() for s, m in stock_metas.items()}
    r = AB.build_reply(now=NOW, readers=rd)
    fr = held[0]["top"]["frames"]
    assert _rows(r) and set(fr) and all(EC.KEY not in getattr(v, "columns", ()) for v in fr.values())
    assert all(list(v.columns) == ["open", "high", "low", "close", "volume"] for v in fr.values())
    assert all(stock_metas[s]["frame"].equals(before[s]) for s in before)


def test_splits_not_proven_alone_keeps_the_number_and_a_failed_splits_read_too(board):                    # noqa: F811
    def down(syms):
        raise RuntimeError("down")
    for splits in (stored_only, down):
        (x,) = _rows(board(splits=splits))
        assert x["split_ok"] is False and x[EC.KEY]["reason"] is None and x[EC.KEY]["ema9"] is not None


def _got(fr, judge=None):
    rd = AB.Readers(*[None] * 7, judge=judge, deals_doc=W.CLEARED)
    return {"session": SESSION, "rd": rd, "hv": {"top": {"splits": {}, "frames": {"AAA": fr}}}}


def test_the_split_check_is_the_shared_judges_own(monkeypatch):
    seen = []

    def judge(sym, fr, facts, at):
        seen.append((sym, sorted(facts)))
        return {"checks": {E.SPLIT: OK, E.SPLITS_NOT_READ: {"known": True, "blocks": True}}}
    assert AB._split_check(_got(frame(UP), judge), NOW)("AAA") is OK and seen == [("AAA", ["deals_doc", "session"])]
    for answer in (None, {}, {"checks": None}):
        assert AB._split_check(_got(frame(UP), lambda *a: answer), NOW)("AAA") is None


def test_NEGATIVE_a_five_for_one_cliff_in_the_bars_gives_no_number():
    flat = [100.0 + (i % 3) for i in range(300)]
    cliff = [c if i < 200 else c / 5 for i, c in enumerate(flat)]
    for cl, ok in ((flat, True), (cliff, False)):
        fr = frame(cl)
        got = EC.read(fr, session=SESSION, close=cl[-1], split=AB._split_check(_got(fr), NOW)("AAA"))
        assert (got["reason"] is None) is ok, got
        assert (got["ema9"] is not None) is ok and (ok or got["reason"] == E.SPLIT and got["text"])


def test_NEGATIVE_a_split_check_that_raises_never_sinks_the_board(board, monkeypatch):                    # noqa: F811
    real = AB._split_check

    def half(got, now):
        f = real(got, now)

        def check(sym):
            if sym == "PANW":
                raise RuntimeError("down")
            return f(sym)
        return check
    monkeypatch.setattr(AB, "_split_check", half)
    r = board({"PANW": SOFT})
    got = {x["symbol"]: x[EC.KEY]["reason"] for x in _rows(r)}
    assert r["state"] == "ready" and got == {"CART": None, "PANW": "error"}


def test_NEGATIVE_an_empty_list_stays_the_empty_list(board):                                              # noqa: F811
    r = board(sst=lambda now: {"state": "warming", "entry": None})
    assert _rows(r) == [] and r["top_watch"]["text"].startswith("SEPA Short Term list not ready")


def test_NEGATIVE_switch_off_reads_nothing_and_adds_nothing(monkeypatch):
    from sepa.antonacci import api as A
    from sepa.antonacci import constants as K

    def boom(*x, **k):
        raise AssertionError("read with the switch off")
    monkeypatch.setattr(K, "ANTONACCI_ON", False)
    monkeypatch.setattr(EC, "attach", boom)
    rd = AB.Readers(sst=boom, serve=boom, scan=boom, imap=boom, load=boom, splits=boom, market=boom)
    assert A.antonacci_reply(readers=rd) == {"state": "off"}


# ═══════════════════════════════════════════ the source ═══════════════════════════════════════════════════════════
READERS = re.compile(r"\b(load\w*|bulk_cached\w*|read_splits|splits_stamp|find\w*|fetch\w*|requests|httpx|urlopen|"
                     r"open|pymongo|_get_mongo\w*|insert\w*|update\w*|replace_one|write\w*|env\w*|getenv)\b")


def _names(path):
    out = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            out |= {a.name for a in n.names} | {getattr(n, "module", None) or ""}
    return out


@pytest.mark.parametrize("path", [BACKEND / "sepa/antonacci/ema_columns.py", BACKEND / "chart_maps/ema_last.py"],
                         ids=lambda p: p.name)
def test_NEGATIVE_the_modules_name_no_reader_fetch_or_write(path):
    assert sorted(x for x in _names(path) if READERS.search(x)) == []
    assert READERS.search("load_prices") and READERS.search("find_one") and not READERS.search("last_pair")


def test_the_watch_list_adapter_keeps_its_own_keys():
    from common_watch.adapters import antonacci as AD
    assert EC.KEY not in AD.KEEP
