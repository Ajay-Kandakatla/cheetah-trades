"""🎓 Stock Fessor — the served block (SPEC stockfessor rev 5 §3.1, §3.6, WP-5 sf-served, 2026-12-13).

Ajay 2026-12-13: "call it stock fessor". The board SERVES the pass's day docs — nothing is fetched, nothing is read but
through INJECTED readers (`days=` / `last=`): this file never touches the store or Mongo.

Golden: tests/fixtures/stockfessor/stockfessor_board_golden.json = the served block (+ its tiles) over SYNTHETIC day docs
(one triggered YSXT-like card, one first_push, one held_over, one no_push, one NXL-like not_held quiet row with every
reading, one split row, one bars_disagree row, two 🏁 rows) and the five read-state blocks (ok with 0 runners / unread /
fault / off / no_list). Regen (only after a deliberate wording / rule change):
  SF_BOARD_GOLDEN_REGEN=1 .venv/bin/python -m pytest tests/test_stockfessor_board.py -k golden -p no:cacheprovider
"""
from __future__ import annotations

import copy
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import past_aplus as PA
from chart_maps.gajjala import tab as GT
from chart_maps.stockfessor import board as B
from chart_maps.stockfessor import ledger as SL
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup as SU
from chart_maps.stockfessor import words as W

MON = date(2026, 12, 14)                     # day 2 (the board session)
FRI = date(2026, 12, 11)                     # day 1
THU = date(2026, 12, 10)
NOW = datetime(2026, 12, 14, 15, 45, tzinfo=timezone.utc)      # 10:45 ET
GOLDEN = Path(__file__).parent / "fixtures" / "stockfessor" / "stockfessor_board_golden.json"
REGEN_ENV = "SF_BOARD_GOLDEN_REGEN"
SRC = Path(B.__file__).read_text(encoding="utf-8")
B_WORD = re.compile("b" + "ounc", re.I)
HEAD_RE = re.compile(r"^🏁 \d+ triggered · \d+ stopped · \d+ still open$")


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv(SFR.SF_ENV_SWITCH, raising=False)
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", "2026-12-07")      # the 🏁 starts here in these tests (deploy date MINE)


# ── synthetic docs ─────────────────────────────────────────────────────────────────────────────────────────────
def bars(d, n=6, base=4.0):
    return [{"t": f"{d.isoformat()} {9 + (35 + 5 * k) // 60:02d}:{(35 + 5 * k) % 60:02d}", "o": base, "h": base + 0.2,
             "l": base - 0.1, "c": base + 0.1, "v": 1000.0 + k} for k in range(n)]


def run_row(sym, o, h, l, c, prev, run_pct):                     # noqa: E741
    return {"symbol": sym, "type": "CS", "prev_close": prev, "o": o, "h": h, "l": l, "c": c, "v": 5_000_000.0,
            "run_pct": run_pct}


def facts_of(row, day1=FRI, *, w52=None):
    return {"day1": day1.isoformat(), "o": row["o"], "h": row["h"], "l": row["l"], "c": row["c"],
            "prev_close": row["prev_close"], "run_pct": row["run_pct"], "pdh": row["h"], "w52_high": w52,
            "w52_set_on": None if w52 is None else day1.isoformat(), "n_daily": 300}


def read_of(row, state, **kw):
    out = {k: None for k in SU.READ_KEYS}
    out.update(state=state, level=row["h"], holds=SU.holds_bar(row),
               half_px={r: SU.half_px(row["o"], row["h"], row["l"], r) for r in SFR.SF_HOLD_RULES},
               w52=kw.pop("w52", None), round=SU.round_above(row["h"]), skip_px=row["c"] * 2.0,
               day1_gain_pct=row["run_pct"])
    out.update(kw)
    return out


def walk(rule, *, stop_px, legs, final, metric="open", metric_t=None):
    w = {k: None for k in SL.WALK_KEYS}
    w.update(rule=rule, stop_px=stop_px, legs=legs, final=final, metric=metric, metric_t=metric_t)
    return w


def leg(why, t, px, frac):
    return {"why": why, "t": t, "px": px, "frac": frac}


def day_doc(session, row, *, why=None, qualifies=True, read=None, walks=None, tile="bars", ring=None, w52=None,
            day1=FRI, flt=None, flt_state="ok", spx=None):
    return {"_id": f"{session.isoformat()}|{row['symbol']}", "session": session.isoformat(), "symbol": row["symbol"],
            "day1": day1.isoformat(), "run": row, "facts": facts_of(row, day1, w52=w52) if qualifies else None,
            "holds": SU.holds_bar(row), "qualifies": qualifies, "float": flt, "float_state": flt_state, "split": None,
            "why": why, "read": read,
            "walks": walks, "spx": spx, "tile": ({"bars": bars(session), "curves": [], "vol_avg": None}
                                                 if tile == "bars" else tile),
            "ring": ring, "updated_at": NOW, "v": SFR.SF_VERSION}


YSXT = run_row("YSXT", 0.59, 4.60, 0.5599, 3.34, 0.5299, 768.1)
FPSH = run_row("FPSH", 2.00, 4.00, 1.90, 3.50, 2.00, 100.0)
HOVR = run_row("HOVR", 3.00, 5.40, 2.95, 5.00, 3.80, 42.1)
NOPS = run_row("NOPS", 1.10, 2.10, 1.05, 2.00, 1.40, 50.0)
NXL = run_row("NXL", 1.00, 3.00, 0.95, 1.50, 1.20, 150.0)        # open→high ½ 2.00 > 1.50 (not held), ½ high 1.50 held
SPLT = run_row("SPLT", 2.00, 3.00, 1.95, 2.90, 2.00, 50.0)
BDIS = run_row("BDIS", 1.50, 2.40, 1.45, 2.30, 1.60, 50.0)
OLDR = run_row("OLDR", 1.00, 2.00, 0.95, 1.90, 1.30, 53.8)
ZSQR = run_row("ZSQR", 2.00, 4.00, 1.95, 3.60, 2.00, 88.6)      # held ½; the pass's float filter set it float_over


def ysxt_doc():
    s3 = walk("s3_partials", stop_px=4.8208, final=True, metric="win", metric_t="2026-12-14T15:30:00+00:00",
              legs=[leg("p10", "2026-12-14T15:12:00+00:00", 5.764, 1 / 3),
                    leg("p20", "2026-12-14T15:20:00+00:00", 6.288, 0.4),
                    leg("rest", "2026-12-14T15:30:00+00:00", 7.64, 1 - 1 / 3 - 0.4)])
    vo = walk("video_out_by", stop_px=4.8208, final=True, metric="win", metric_t="2026-12-14T15:30:00+00:00",
              legs=[leg("rest", "2026-12-14T15:30:00+00:00", 7.64, 1.0)])
    rd = read_of(YSXT, "triggered", w52=True, push_t="2026-12-14 09:35", push_high=4.9699, fail_t="2026-12-14 09:40",
                 reclaim_t="2026-12-14 10:05", entry_t="2026-12-14T15:06:00+00:00", entry_px=5.24, gain_pct=56.886)
    ring = {"key": f"SHADOW:SF:{MON.isoformat()}|YSXT|day2", "at_utc": datetime(2026, 12, 14, 15, 6, 31),
            "reclaim_t": "2026-12-14 10:05", "entry_t": "2026-12-14T15:06:00+00:00", "entry_px": 5.24, "level": 4.6,
            "gain_pct": 56.886, "hold_rule": SFR.SF_HOLD_RULE, "late_seen": False}
    return day_doc(MON, YSXT, read=rd, walks={"s3_partials": s3, "video_out_by": vo}, ring=ring, w52=4.6,
                   flt=4_200_000.0, spx={"prev_close": 600.0, "px": 601.2, "t": "2026-12-14T15:06:00+00:00",
                                         "pct": 0.2})


def docs_mon():
    return [
        day_doc(MON, NOPS, read=read_of(NOPS, "no_push")),
        ysxt_doc(),
        day_doc(MON, NXL, why="not_held", qualifies=False),
        day_doc(MON, FPSH, read=read_of(FPSH, "first_push", push_t="2026-12-14 09:35")),
        day_doc(MON, SPLT, why="split", qualifies=False, tile=None),
        day_doc(MON, HOVR, read=read_of(HOVR, "held_over", push_t="2026-12-14 09:40")),
        day_doc(MON, BDIS, why="bars_disagree", qualifies=False, tile=None),
        zsqr_doc(),
    ]


def zsqr_doc(flt=45_000_000.0):
    """The pass's float filter verdict (2026-12-14): a FLOAT figure at or over the cap → qualifies False, why float_over,
    never a minute read (no read, no tile); its day-1 facts were read."""
    d = day_doc(MON, ZSQR, why="float_over", qualifies=False, tile=None, flt=flt)
    d["facts"] = facts_of(ZSQR)
    return d


def oldr_doc():
    s3 = walk("s3_partials", stop_px=1.748, final=True, metric="loss", metric_t="2026-12-11T15:25:00+00:00",
              legs=[leg("stop", "2026-12-11T15:25:00+00:00", 1.748, 1.0)])
    vo = walk("video_out_by", stop_px=1.748, final=False, legs=[])
    rd = read_of(OLDR, "triggered", push_t="2026-12-11 09:35", fail_t="2026-12-11 09:45",
                 reclaim_t="2026-12-11 09:55", entry_t="2026-12-11T14:56:00+00:00", entry_px=1.90, gain_pct=0.0)
    return day_doc(FRI, OLDR, read=rd, walks={"s3_partials": s3, "video_out_by": vo}, day1=THU)


class Days:
    """A counting fake of store.days_for: {session_iso: [docs]}; a session in `faults` answers None."""

    def __init__(self, by=None, *, faults=(), exc=None):
        self.by = by if by is not None else {MON.isoformat(): docs_mon(), FRI.isoformat(): [oldr_doc()]}
        self.faults, self.exc = set(faults), exc
        self.calls = []

    def __call__(self, session, names=None):
        iso = session.isoformat() if isinstance(session, date) else str(session)
        self.calls.append(iso)
        if self.exc is not None:
            raise self.exc
        if iso in self.faults:
            return None
        return copy.deepcopy(self.by.get(iso, []))


def last_ok(n=7, state="ok"):
    return lambda session: (True, {"_id": "p", "session": session.isoformat(), "state": state, "n_runners": n})


def blk(days=None, last=None, **kw):
    return B.block(None, session=MON, now=NOW, is_today=True, in_window=True, tf="5m", v=None,
                   days=days or Days(), last=last or last_ok(), **kw)


def served(b):
    """The served shape: the block + its tiles (tab.build pops `_tiles` into `tiles`), JSON-safe."""
    b = dict(b)
    tiles = b.pop("_tiles")
    return json.loads(json.dumps(GT._plain({"block": b, "tiles": tiles}), allow_nan=False))


def all_words(x):
    if isinstance(x, dict):
        return [w for v in x.values() for w in all_words(v)]
    if isinstance(x, list):
        return [w for v in x for w in all_words(v)]
    return [x] if isinstance(x, str) else []


# ── frozen names ───────────────────────────────────────────────────────────────────────────────────────────────
def test_frozen_key_tuples():
    assert B.BLOCK_KEYS == ("title", "day_text", "counts_text", "honesty_text", "rule_label", "rule_text",
                            "sources_text", "empty_text", "fault_text", "quiet_summary", "quiet", "track", "n", "n_held",
                            "n_cards", "day1", "session", "read_state", "unread_text", "off_text", "no_list_text")
    assert B.READ_STATES == ("ok", "unread", "fault", "off", "no_list")
    assert B.QUIET_KEYS == ("symbol", "href", "text", "why")
    assert B.TRACK_KEYS == ("head_text", "summary_text", "rows", "empty_text", "span_text", "rule_text")
    assert B.TRACK_ROW_KEYS == ("date", "symbol", "in_text", "out_text", "result_text", "metric_text", "seen_text")
    assert set(B.QUIET_WHYS) == set(W.QUIET_WORDS)


def test_block_key_set_exact_in_every_read_state(monkeypatch):
    states = {"ok": blk(), "unread": blk(last=lambda s: (True, None)), "fault": blk(last=lambda s: (False, None)),
              "no_list": blk(last=last_ok(0, "no_list"))}
    monkeypatch.setattr(SFR, "SF_ENABLED", False)
    states["off"] = blk()
    for k, b in states.items():
        assert b["read_state"] == k
        assert set(b) == set(B.BLOCK_KEYS) | {"_tiles"}
        assert b["read_state"] in B.READ_STATES


# ── the cards and the quiet list ──────────────────────────────────────────────────────────────────────────────
def test_cards_held_qualifying_names_quiet_the_rest_never_dropped():
    b = blk()
    assert [t["symbol"] for t in b["_tiles"]] == ["YSXT", "FPSH", "NOPS", "HOVR"]       # (−run_pct, SYM)
    assert [(q["symbol"], q["why"]) for q in b["quiet"]] == [("NXL", "not_held"), ("ZSQR", "float_over"),
                                                            ("BDIS", "bars_disagree"), ("SPLT", "split")]
    assert b["n"] == 8 and b["n_cards"] == 4 and b["n_held"] == 7                       # n_held counts ZSQR (held ½)
    assert b["title"] == "🎓 Day 2 · 7 of 8 Fri runners held ½"
    assert b["empty_text"] is None and b["fault_text"] is None and b["unread_text"] is None
    for q in b["quiet"]:
        assert tuple(q) == B.QUIET_KEYS and q["href"] == GT.chart_href(q["symbol"], "5m", None)


def test_order_is_minus_run_pct_then_symbol_whatever_the_input_order():
    rows = [run_row(s, 1.0, 2.0, 0.95, 1.9, 1.3, r) for s, r in (("BBB", 50.0), ("AAA", 50.0), ("CCC", 90.0),
                                                                  ("DDD", 10.0))]
    docs = [day_doc(MON, r, read=read_of(r, "waiting")) for r in rows]
    for perm in (docs, docs[::-1], docs[1:] + docs[:1]):
        b = blk(days=Days({MON.isoformat(): perm}), last=last_ok(4))
        assert [t["symbol"] for t in b["_tiles"]] == ["CCC", "AAA", "BBB", "DDD"]


def test_cards_cut_at_tile_limit_max_the_rest_are_over_limit_rows():
    rows = [run_row(f"S{k:03d}", 1.0, 2.0, 0.95, 1.9, 1.3, 50.0 + k) for k in range(GC.TILE_LIMIT_MAX + 3)]
    b = blk(days=Days({MON.isoformat(): [day_doc(MON, r, read=read_of(r, "waiting")) for r in rows]}),
            last=last_ok(len(rows)))
    assert len(b["_tiles"]) == GC.TILE_LIMIT_MAX == b["n_cards"]
    assert [q["why"] for q in b["quiet"]] == ["over_limit"] * 3
    assert all(str(GC.TILE_LIMIT_MAX) in q["text"] for q in b["quiet"])
    assert b["n"] == GC.TILE_LIMIT_MAX + 3


def test_NEGATIVE_a_raising_card_is_a_card_fault_row_and_no_bars_is_a_no_bars_row(caplog):
    good = day_doc(MON, FPSH, read=read_of(FPSH, "waiting"))
    bad = day_doc(MON, HOVR, read=read_of(HOVR, "waiting"), tile="not a tile")
    bare = day_doc(MON, NOPS, read=read_of(NOPS, "waiting"), tile=None)
    b = blk(days=Days({MON.isoformat(): [good, bad, bare]}), last=last_ok(3))
    assert [t["symbol"] for t in b["_tiles"]] == ["FPSH"]
    assert {q["symbol"]: q["why"] for q in b["quiet"]} == {"HOVR": "card_fault", "NOPS": "no_bars"}
    assert "not a tile" not in caplog.text


def test_quiet_not_held_prints_every_reading():
    q = {x["symbol"]: x for x in blk()["quiet"]}["NXL"]
    d = {r: W._px(SU.half_px(NXL["o"], NXL["h"], NXL["l"], r)) for r in SFR.SF_HOLD_RULES}
    assert q["text"].startswith(W.QUIET_WORDS["not_held"])
    assert (f"close {W._px(1.5)} · ½ open→high {d['open_high']} · ½ low→high {d['mid_range']} · "
            f"½ high {d['half_high']}") in q["text"]


def test_tile_keys_equal_past_aplus_card_keys():
    pa = PA.card({"tile": {"bars5": bars(MON)}}, {"symbol": "X", "rings": []}, tf="5m", scan_row={}, sess={},
                 halt_doc=None, listed_info=None, pass_at=None, v=None)
    t = {x["symbol"]: x for x in blk()["_tiles"]}["YSXT"]
    assert set(t) == set(pa)
    assert set(t["gajjala"]) - {"stockfessor"} == set(pa["gajjala"]) - {"past_aplus"}
    g = t["gajjala"]
    assert g["setup"] == SFR.SF_SUB and g["state"] == "stockfessor" and t["tf"] == "5m"
    assert g["missed"] == [] and g["unjudged"] == [] and g["plan_text"] is None and g["chips"] == {}
    assert g["listed"] is None and set(g["stockfessor"]) == {"read", "walks", "ring", "facts", "holds", "run"}
    assert t["href"] == GT.chart_href("YSXT", "5m", None)
    assert t["markers"] == [] and t["bands"] == [] and t["stats"] == [] and t["badges"] == [] and t["why"] == ""
    assert g["state_label"] == W.state_label(ysxt_doc())


def test_lines_are_trigger_and_stop_only():
    t = {x["symbol"]: x for x in blk()["_tiles"]}
    y = t["YSXT"]["lines"]
    assert [ln["tone"] for ln in y] == ["buy", "stop"]
    assert y[0]["label"] == f"TRIGGER {W._px(4.6)} · 52-wk (regular hours)" and y[0]["price"] == 4.6
    assert y[1]["label"] == f"STOP {W._px(4.8208)}" and y[1]["price"] == 4.8208
    assert [ln["label"] for ln in t["FPSH"]["lines"]] == [f"TRIGGER {W._px(4.0)}"]     # no fill → no STOP


def test_NEGATIVE_no_line_at_skip_px_or_the_round_number():
    for t in blk()["_tiles"]:
        rd = t["gajjala"]["stockfessor"]["read"]
        prices = {ln["price"] for ln in t["lines"]}
        assert rd["skip_px"] not in prices
        assert rd["round"] not in prices or rd["round"] == rd["level"]                    # a round level IS the trigger
        assert len(t["lines"]) == 1 + (rd["entry_px"] is not None)
        assert all(ln["label"].split()[0] in ("TRIGGER", "STOP") for ln in t["lines"])
        assert not any("SKIP" in ln["label"] or "ROUND" in ln["label"].upper() for ln in t["lines"])
    round_row = {c["key"]: c for c in {x["symbol"]: x for x in blk()["_tiles"]}["YSXT"]["gajjala"]["criteria"]}["round"]
    assert round_row["value"].startswith(f"${W._px(5.0)}")


def test_criteria_rows_shape_and_his_other_videos_never_change_the_state():
    y = {x["symbol"]: x for x in blk()["_tiles"]}["YSXT"]["gajjala"]
    keys = [c["key"] for c in y["criteria"]]
    assert keys == ["run", "held", "level", "round", "push", "entry", "exit", "metric", "float", "cap", "price", "spx",
                    "window"]
    for c in y["criteria"]:
        assert set(c) == {"key", "label", "value", "need", "ok"} and c["need"] == ""
    by = {c["key"]: c for c in y["criteria"]}
    assert by["run"]["value"] == "Fri +768.1% (regular hours)"
    assert by["push"]["value"] == f"over {W._px(4.6)} 09:35 · to {W._px(4.9699)} · failed 09:40"
    assert by["entry"]["value"] == f"10:05 · in {W._px(5.24)} · +56.9% on the day"
    assert by["level"]["value"] == f"{W._px(4.6)} · 52-wk high (regular hours)"
    assert by["exit"]["value"].endswith(f"⅔ into the spike · out by {SFR.SF_REST_EXIT_ET}")
    assert by["metric"]["label"] == "+20% before −8%" and by["metric"]["value"] == "yes 10:30"
    assert by["float"]["ok"] is True and by["cap"]["ok"] is True and by["price"]["ok"] is True
    assert by["spx"]["ok"] is True and by["window"]["ok"] is None
    assert "(S3)" in by["float"]["value"] and "(S11)" in by["price"]["value"] and "(S8)" in by["spx"]["value"]
    assert by["window"]["value"] == "07:00–10:30 (S10) · 09:30–10:30 here"
    assert y["state_label"] == "🎓 ▲ reclaim 10:05 · in 5.24 · sold by 10:30"


def test_NEGATIVE_flipping_the_hold_rule_moves_ok_and_the_state_never_the_numbers(monkeypatch):
    nxl = day_doc(MON, NXL, read=read_of(NXL, "waiting"))               # facts read: only the hold rule decides
    d = Days({MON.isoformat(): [nxl]})
    b0 = blk(days=d, last=last_ok(1))
    assert b0["_tiles"] == [] and [q["why"] for q in b0["quiet"]] == ["not_held"] and b0["n_held"] == 0
    monkeypatch.setattr(SFR, "SF_HOLD_RULE", "half_high")
    b1 = blk(days=d, last=last_ok(1))
    assert [t["symbol"] for t in b1["_tiles"]] == ["NXL"] and b1["quiet"] == [] and b1["n_held"] == 1
    held_row = {c["key"]: c for c in b1["_tiles"][0]["gajjala"]["criteria"]}["held"]
    assert held_row["ok"] is True
    assert b0["quiet"][0]["text"].endswith(held_row["value"])                             # the same numbers
    monkeypatch.setattr(SFR, "SF_HOLD_RULE", "mid_range")
    b2 = blk(days=d, last=last_ok(1))
    assert [q["why"] for q in b2["quiet"]] == ["not_held"] and b2["quiet"][0]["text"] == b0["quiet"][0]["text"]


# ── read states [D5] ───────────────────────────────────────────────────────────────────────────────────────────
def test_unread_no_pass_doc_says_not_read_never_no_runner():
    b = blk(last=lambda s: (True, None))
    assert b["read_state"] == "unread" and b["unread_text"] == W.READ_STATE_WORDS["unread"].format(day="Mon")
    assert b["empty_text"] is None and b["_tiles"] == [] and b["quiet"] == []
    assert not any("No runner" in w for w in all_words(b))


def test_no_list_says_the_list_is_not_built_never_no_runner():
    b = blk(last=last_ok(0, "no_list"))
    assert b["read_state"] == "no_list" and b["no_list_text"] == W.READ_STATE_WORDS["no_list"]
    assert b["empty_text"] is None
    assert not any("No runner" in w for w in all_words(b))


@pytest.mark.parametrize("last", [lambda s: (False, None), last_ok(0, "list_fault")])
def test_fault_states_serve_the_fault_words(last):
    b = blk(last=last)
    assert b["read_state"] == "fault" and b["fault_text"] == W.READ_STATE_WORDS["fault"]
    assert b["empty_text"] is None and not any("No runner" in w for w in all_words(b))


def test_NEGATIVE_a_raising_pass_reader_or_day_reader_is_fault_never_a_raise():
    def boom(*a, **k):
        raise RuntimeError("secret url")
    assert blk(last=boom)["read_state"] == "fault"
    assert blk(days=Days(exc=RuntimeError("x")))["read_state"] == "fault"
    assert blk(days=Days(faults={MON.isoformat()}))["read_state"] == "fault"


def test_NEGATIVE_an_ok_pass_with_runners_but_no_readable_day_docs_is_fault_not_empty():
    b = blk(days=Days({}), last=last_ok(5))
    assert b["read_state"] == "fault" and b["empty_text"] is None


def test_ok_with_zero_runners_is_the_only_no_runner():
    b = blk(days=Days({}), last=last_ok(0))
    assert b["read_state"] == "ok" and b["empty_text"] == W.READ_STATE_WORDS["empty"].format(day="Fri")
    assert b["empty_text"] == "No runner on Fri."


def test_off_reads_nothing(monkeypatch):
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "0")
    d = Days()
    calls = []
    b = blk(days=d, last=lambda s: calls.append(s) or (True, None))
    assert b["read_state"] == "off" and b["off_text"] == W.READ_STATE_WORDS["off"]
    assert d.calls == [] and calls == [] and b["track"] is None


def test_budget_cut_pass_still_serves_the_docs():
    assert blk(last=last_ok(7, "budget_cut"))["read_state"] == "ok"


# ── the 🏁 ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_track_counts_only_head_and_two_rows():
    tr = blk()["track"]
    assert set(tr) == set(B.TRACK_KEYS)
    assert HEAD_RE.match(tr["head_text"]) and tr["head_text"] == "🏁 2 triggered · 1 stopped · 0 still open"
    assert [(r["date"], r["symbol"]) for r in tr["rows"]] == [("2026-12-14", "YSXT"), ("2026-12-11", "OLDR")]
    for r in tr["rows"]:
        assert tuple(r) == B.TRACK_ROW_KEYS
    y, o = tr["rows"]
    assert y["result_text"] == "sold by 10:30" and y["seen_text"] == "rang 10:06 · not sent"
    assert y["in_text"] == f"in {W._px(5.24)} 10:06" and y["metric_text"] == "yes 10:30"
    assert o["result_text"] == "stopped" and o["metric_text"] == "no 10:25" and o["seen_text"] is None
    assert tr["rule_text"] == "graded by his S3 partials · the rest out by 10:30"
    assert tr["span_text"] == f"last {SFR.SF_TRACK_SPAN_SESSIONS} sessions" and tr["empty_text"] is None


def test_NEGATIVE_no_percent_before_or_hit_anywhere_in_the_track_block():
    for w in all_words(blk()["track"]):
        assert "%" not in w and "before" not in w.lower() and "hit" not in w.lower()


def test_NEGATIVE_flipping_the_exit_rule_moves_the_counts_without_a_regrade(monkeypatch):
    d = Days()
    t0 = B.track(MON, days=d)
    monkeypatch.setattr(SFR, "SF_EXIT_RULE", "video_out_by")
    t1 = B.track(MON, days=d)
    assert t0["head_text"] == "🏁 2 triggered · 1 stopped · 0 still open"
    assert t1["head_text"] == "🏁 2 triggered · 0 stopped · 1 still open"            # OLDR's video walk is not final
    assert t1["rule_text"] == "graded by this video's exit · all out by 10:30"
    assert d.calls.count(MON.isoformat()) == 2                                           # read, never re-walked


def test_NEGATIVE_a_non_final_walk_is_never_counted_stopped():
    o = oldr_doc()
    o["walks"]["s3_partials"]["final"] = False
    tr = B.track(MON, days=Days({MON.isoformat(): [], FRI.isoformat(): [o]}))
    assert tr["head_text"] == "🏁 1 triggered · 0 stopped · 1 still open"


def test_NEGATIVE_track_reads_nothing_before_record_from_and_skips_untriggered_docs(monkeypatch):
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", MON.isoformat())
    tr = B.track(MON, days=Days())
    assert [r["symbol"] for r in tr["rows"]] == ["YSXT"]                                 # OLDR (Fri) is before it
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", "<deploy date>")
    d = Days()
    tr = B.track(MON, days=d)
    assert tr["rows"] == [] and d.calls == [] and tr["empty_text"]
    assert tr["head_text"] == "🏁 0 triggered · 0 stopped · 0 still open"


def test_track_spans_the_house_session_count_and_a_faulty_session_is_skipped():
    d = Days(faults={FRI.isoformat()})
    tr = B.track(MON, days=d)
    assert len(d.calls) == SFR.SF_TRACK_SPAN_SESSIONS and [r["symbol"] for r in tr["rows"]] == ["YSXT"]


# ── words ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_fold_words_are_words_py_engines():
    b = blk()
    assert b["honesty_text"] == W.honesty_text() and b["rule_text"] == W.rule_text()
    assert b["sources_text"] == W.sources_text() and b["day_text"] == "Day 1 Fri · day 2 Mon"
    assert b["counts_text"] == "4 cards · 4 in the list under the cards"
    assert b["quiet_summary"] == "4 more names — not a card"


def test_NEGATIVE_no_reversal_trap_word_and_no_buy_word_on_any_served_word(monkeypatch):
    blocks = [blk(), blk(last=lambda s: (True, None)), blk(last=lambda s: (False, None)), blk(last=last_ok(0, "no_list")),
              blk(days=Days({}), last=last_ok(0))]
    monkeypatch.setattr(SFR, "SF_ENABLED", False)
    blocks.append(blk())
    for b in blocks:
        for w in all_words(served(b)):
            assert not B_WORD.search(w) and "BUY" not in w and "9:30 push" not in w
    assert not B_WORD.search(SRC) and "BUY" not in SRC


def test_source_guard_reads_through_store_only_no_push_no_fetch():
    for bad in ("import requests", "MongoClient", "chart_maps.push", "from push", "trading", "alerts",
                "load_intraday", "closed_daily_frame", "stockfessor import run", "stockfessor import nightly",
                "stockfessor import facts"):
        assert bad not in SRC


# ── golden ─────────────────────────────────────────────────────────────────────────────────────────────────────
def golden_payload(monkeypatch):
    out = {"ok": served(blk()), "ok_empty": served(blk(days=Days({}), last=last_ok(0))),
           "unread": served(blk(last=lambda s: (True, None))), "fault": served(blk(last=lambda s: (False, None))),
           "no_list": served(blk(last=last_ok(0, "no_list")))}
    with monkeypatch.context() as m:
        m.setattr(SFR, "SF_ENABLED", False)
        out["off"] = served(blk())
    return out


def test_golden_matches(monkeypatch):
    got = golden_payload(monkeypatch)
    if os.environ.get(REGEN_ENV) == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(got, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert got == want
    assert [want[k]["block"]["read_state"] for k in ("ok", "ok_empty", "unread", "fault", "off", "no_list")] == [
        "ok", "ok", "unread", "fault", "off", "no_list"]
    ok = want["ok"]
    assert {t["symbol"]: t["gajjala"]["stockfessor"]["read"]["state"] for t in ok["tiles"]} == {
        "YSXT": "triggered", "FPSH": "first_push", "NOPS": "no_push", "HOVR": "held_over"}
    assert {q["why"] for q in ok["block"]["quiet"]} == {"not_held", "split", "bars_disagree", "float_over"}
    assert len(ok["block"]["track"]["rows"]) == 2


def test_metric_flat_reads_finished_not_open_2026_12_14():
    from chart_maps.stockfessor import board as B
    assert B._metric_value({"metric": "flat"}, B.V_METRIC_YES, B.V_METRIC_NO, B.V_METRIC_OPEN) == B.V_METRIC_FLAT
    assert B.V_METRIC_FLAT != B.V_METRIC_OPEN and "bounce" not in B.V_METRIC_FLAT


def test_metric_open_and_unknown_stay_open_2026_12_14():
    from chart_maps.stockfessor import board as B
    for m in ("open", None, "weird"):
        assert B._metric_value({"metric": m}, B.V_METRIC_YES, B.V_METRIC_NO, B.V_METRIC_OPEN) == B.V_METRIC_OPEN


# ── 2026-12-14 — his float filter, served (spec sf_float rev 2 §3.4–3.5, WP-B) ─────────────────────────────────────
# Ajay 2026-12-14: "Yes make it hard filter please". The PASS decides (why float_over + qualifies False); the board only
# reads that verdict. These tests import neither run, facts nor store.
CAP_TX = W._compact(SFR.SF_FLOAT_MAX)


def _float_row(tile) -> dict:
    return {c["key"]: c for c in tile["gajjala"]["criteria"]}["float"]


def _one(doc, n=1):
    return blk(days=Days({MON.isoformat(): [doc], FRI.isoformat(): []}), last=last_ok(n))


def test_float_words_quiet_template_rule_and_honesty_2026_12_14(monkeypatch):
    assert tuple(W.QUIET_WORDS)[-1] == "float_over" and CAP_TX == "20.0M"
    assert W.quiet_words("float_over", {"float": 45_000_000}) == "🎓 float 45.0M — his under 20.0M (S3)"
    assert W.state_label({"why": "float_over", "float": 45e6}) == W.quiet_words("float_over", {"float": 45e6})
    assert W.quiet_words("over_limit", n=7) == "🎓 past the 7-name limit — not read this pass"
    assert W.quiet_words("over_limit") == f"🎓 past the {SFR.SF_MAX_NAMES}-name limit — not read this pass"
    for bad in (None, {}, {"float": None}, {"float": "x"}, {"float": float("nan")}, {"float": True}, "junk"):
        assert W.quiet_words("float_over", bad) == "🎓 float — — his under 20.0M (S3)"          # NEG: never raises
    r = W.rule_text()
    for want in ("Float under 20.0M only", "his S3 3:40", "Ajay 12-14: hard filter", "never a card",
                 "a float not on file is not checked and keeps its card"):
        assert want in r and r.index(want) < r.index("His exit: ") and r.index(want) < r.index("Day 2:"), want
    assert r.index("Day 1:") < r.index("Float under")
    assert "not realtime" in W.honesty_text()
    assert W.honesty_text().index("not realtime") < W.honesty_text().index("His win rate is his own log.")
    monkeypatch.setattr(SFR, "SF_FLOAT_MAX", 15_000_000)                                # NEG: built, never typed
    assert "Float under 15.0M only" in W.rule_text() and "20.0M" not in W.rule_text()
    assert W.quiet_words("float_over", {"float": 45e6}) == "🎓 float 45.0M — his under 15.0M (S3)"


def test_float_over_doc_is_a_quiet_row_never_a_card_2026_12_14():
    b = _one(zsqr_doc())
    assert b["_tiles"] == [] and [(q["symbol"], q["why"]) for q in b["quiet"]] == [("ZSQR", "float_over")]
    assert b["quiet"][0]["text"] == "🎓 float 45.0M — his under 20.0M (S3) · Fri +88.6% (regular hours)"
    assert b["n_held"] == 1 and b["quiet_summary"] == "1 name — none is a card"
    at = _one(zsqr_doc(flt=float(SFR.SF_FLOAT_MAX)))                                    # NEG: exactly at the cap
    assert at["_tiles"] == [] and at["quiet"][0]["why"] == "float_over"
    assert at["quiet"][0]["text"].startswith("🎓 float 20.0M — his under 20.0M (S3)")


def test_float_row_reads_the_filters_figure_only_2026_12_14():
    def card_of(**kw):
        d = day_doc(MON, FPSH, read=read_of(FPSH, "waiting"), **kw)
        b = _one(d)
        assert [t["symbol"] for t in b["_tiles"]] == ["FPSH"] and b["quiet"] == [], kw     # always a card
        return _float_row(b["_tiles"][0])
    under = card_of(flt=19_999_999.0)
    assert under["ok"] is True and under["value"].endswith(" · his under 20.0M (S3) · filter")
    unknown = card_of(flt=None)
    assert unknown["ok"] is None and unknown["value"] == "float unknown — his under 20.0M not checked"
    fault = card_of(flt=9_412_574.0, flt_state="fault")                                 # NEG: a read fault
    assert fault["ok"] is None and fault["value"] == B.V_FLOAT_UNKNOWN.format(cap=CAP_TX)
    for k in ("ok", "value", "key", "label", "need"):
        assert under[k] is not None
    assert under["label"] == B.C_FLOAT and under["need"] == ""


def test_NEGATIVE_doc_stored_before_the_filter_reads_not_checked_never_a_cross_2026_12_14():
    d = day_doc(MON, FPSH, read=read_of(FPSH, "waiting"), flt=45_000_000.0)
    del d["float_state"]                                                                # stored before the filter
    b = _one(d)
    assert [t["symbol"] for t in b["_tiles"]] == ["FPSH"] and b["quiet"] == []          # never a quiet row
    row = _float_row(b["_tiles"][0])
    assert row["ok"] is None and row["ok"] is not False                                 # never ✗ on a raw figure
    assert row["value"] == "float unknown — his under 20.0M not checked" and "45.0M" not in row["value"]


def test_NEGATIVE_float_over_doc_with_a_triggered_read_is_no_card_and_no_track_row_2026_12_14():
    y = ysxt_doc()
    y.update(why="float_over", qualifies=False, float=45_000_000.0)                     # triggered, then a late figure
    b = _one(y)
    assert b["_tiles"] == [] and [q["why"] for q in b["quiet"]] == ["float_over"]
    assert b["track"]["rows"] == [] and b["track"]["head_text"] == "🏁 0 triggered · 0 stopped · 0 still open"
    tr = B.track(MON, days=Days({MON.isoformat(): [y], FRI.isoformat(): [oldr_doc()]}))
    assert [r["symbol"] for r in tr["rows"]] == ["OLDR"] and tr["head_text"] == "🏁 1 triggered · 1 stopped · 0 still open"
    y2 = dict(y, why=None)                                                              # the skip reads the verdict
    tr2 = B.track(MON, days=Days({MON.isoformat(): [y2], FRI.isoformat(): []}))
    assert [r["symbol"] for r in tr2["rows"]] == ["YSXT"] and tr2["head_text"].startswith("🏁 1 triggered")


def test_float_over_order_and_positional_whys_2026_12_14():
    assert B.QUIET_WHYS[:8] == ("not_held", "split", "split_unchecked", "no_facts", "bars_disagree", "no_bars",
                                "over_limit", "card_fault")
    assert B.QUIET_WHYS[8] == "float_over" and len(B.QUIET_WHYS) == 9
    assert set(B.QUIET_WHYS) == set(W.QUIET_WORDS) and B.FLOAT_READ == "ok"
    nh = day_doc(MON, NXL, why="float_over", qualifies=False, tile=None, flt=45_000_000.0)
    assert B.quiet_why(nh) == "not_held"                                                # NEG: the hold reason wins
    sp = day_doc(MON, SPLT, why="split", qualifies=False, tile=None, flt=45_000_000.0)
    assert B.quiet_why(sp) == "split"                                                   # a split doc untouched
    assert B.quiet_why(zsqr_doc()) == "float_over"
    q = {x["symbol"]: x for x in blk()["quiet"]}
    assert q["NXL"]["why"] == "not_held" and q["SPLT"]["why"] == "split" and q["ZSQR"]["why"] == "float_over"


@pytest.mark.parametrize("x", [0, 0.0, -1, -1.0, float("nan"), float("inf"), float("-inf"), True, False, "x", "9",
                               None, [], {}])
def test_NEGATIVE_float_read_grid_never_a_figure_2026_12_14(x):
    assert B.float_read({"float": x, "float_state": B.FLOAT_READ}) is None


def test_float_read_needs_the_filters_state_and_cards_never_read_a_cross_2026_12_14():
    assert B.float_read({"float": 9_412_574, "float_state": "ok"}) == 9_412_574.0
    assert B.float_read({"float": 45_000_000.0, "float_state": "ok"}) == 45_000_000.0
    for st in (None, "fault", "OK", "", 1):                                             # NEG: any figure, no ok state
        assert B.float_read({"float": 9_412_574, "float_state": st}) is None
    assert B.float_read({"float": 9_412_574}) is None
    for bad in (None, [], "x", 3):
        assert B.float_read(bad) is None
    tiles = blk()["_tiles"]
    rows = [_float_row(t) for t in tiles]
    assert rows and all(r["ok"] is not False for r in rows)
    assert any(r["value"].endswith(" · filter") for r in rows)
    assert any(r["value"] == B.V_FLOAT_UNKNOWN.format(cap=CAP_TX) for r in rows)
    for src in (SRC, Path(W.__file__).read_text(encoding="utf-8")):                    # NEG: the cap is never typed
        assert "20_000_000" not in src and "20000000" not in src and '"20M"' not in src


def test_golden_carries_the_float_filter_2026_12_14():
    want = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert set(want) == {"ok", "ok_empty", "unread", "fault", "off", "no_list"}
    ok = want["ok"]
    z = [q for q in ok["block"]["quiet"] if q["why"] == "float_over"]
    assert [q["symbol"] for q in z] == ["ZSQR"] and z[0]["text"].startswith("🎓 float 45.0M — his under 20.0M (S3)")
    vals = [_float_row(t)["value"] for t in ok["tiles"]]
    assert "float unknown — his under 20.0M not checked" in vals
    assert any(v.endswith(" · filter") for v in vals)
    assert "ZSQR" not in {t["symbol"] for t in ok["tiles"]}
    assert "ZSQR" not in {r["symbol"] for r in ok["block"]["track"]["rows"]}
    assert "Float under 20.0M only" in ok["block"]["rule_text"] and "not realtime" in ok["block"]["honesty_text"]


def test_float_read_never_raises_on_an_int_past_float_range_2026_12_14():
    from chart_maps.stockfessor import board as B
    assert B.float_read({"float": 10**400, "float_state": B.FLOAT_READ}) is None
    assert B.float_read({"float": 9_412_574, "float_state": B.FLOAT_READ}) == 9_412_574.0
