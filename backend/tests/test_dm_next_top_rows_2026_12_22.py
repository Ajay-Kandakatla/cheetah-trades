"""⏭️ Next in line shows ranks 1..80 above the band (Ajay 2026-12-22:
"Why is Dual momentum showing ranks from 80? Can you show me all from rank 1 here please?")."""
from __future__ import annotations

import json
import math

from chart_maps import dm_next as DN
from tests.test_dm_next_2026_12_19 import _p, _v


def _top(n):
    return [_p(f"T{i:03d}", i) for i in range(1, n + 1)]


def test_top_rows_ranks_1_to_pool_in_order_marked_on_list():
    rows = DN.top_rows(list(reversed(_top(80))), pool=80)
    assert [r["rank"] for r in rows] == list(range(1, 81))
    assert all(r["sessions_text"] == DN.ON_LIST_TEXT and r["on_list"] is True for r in rows)
    assert all(r["sessions"] is None for r in rows)
    assert rows[0]["rank_text"] == "#1"


def test_block_serves_top_rows_and_dividers_above_the_band():
    v = _v()
    b = DN.block([_p("N81", 81), _p("N82", 82)], pool=80, verdict_fn=lambda: v,
                 top=_top(80), href_fn=lambda s: f"/x/{s}")
    assert len(b["top_rows"]) == 80
    assert b["top_rows"][0]["href"] == "/x/T001"
    assert b["top_divider"] == "Ranks 1–80: the Dual Momentum list (80 names)"
    assert b["band_divider"] == "Ranks 81–240: next in line (2 names)"
    # the band itself and its study words are unchanged
    assert [r["rank"] for r in b["rows"]] == [81, 82]
    assert b["n"] == 2 and b["first_rank"] == 81
    assert not any(r.get("on_list") for r in b["rows"])


def test_NEG_no_top_means_no_top_rows_and_no_dividers():
    v = _v()
    b = DN.block([_p("N81", 81)], pool=80, verdict_fn=lambda: v)
    assert b["top_rows"] == [] and b["top_divider"] is None and b["band_divider"] is None


def test_NEG_bad_top_rows_dropped():
    junk = [None, "x", {"symbol": "", "rank": 3}, {"symbol": "A", "rank": None},
            {"symbol": "B", "rank": 0}, {"symbol": "C", "rank": 81}, {"symbol": "D", "rank": True},
            {"symbol": "E", "rank": float("nan")}, _p("OK", 5), _p("OK", 6), _p("Z", 2)]
    rows = DN.top_rows(junk, pool=80)
    assert [(r["symbol"], r["rank"]) for r in rows] == [("Z", 2), ("OK", 5)]


def test_NEG_top_rows_never_raise_and_no_nan_served():
    assert DN.top_rows(None, pool=80) == []
    assert DN.top_rows(_top(3), pool="junk") == []
    rows = DN.top_rows([dict(_p("A", 1), return_12m=float("nan"))], pool=80)
    json.dumps(rows, allow_nan=False)
    assert rows[0]["return_12m"] is None or math.isfinite(rows[0]["return_12m"])


def test_NEG_empty_band_still_returns_none_even_with_top():
    assert DN.block([], pool=80, verdict_fn=_v, top=_top(80)) is None


def test_board_passes_the_memo_picks_as_top():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "chart_maps" / "board.py").read_text()
    i = src.index("nxt = DN.block(")
    call = src[i:i + 300]
    assert 'top=entry.get("picks") or []' in call
