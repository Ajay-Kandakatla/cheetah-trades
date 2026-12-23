"""🥇 Luk — his new video (-XRflzsd2H0) and the ↓ Shorts constants, cites and Playbook (luk_shorts spec Rev 2 §3.1 / §3.2,
work package A-foundation, 2026-12-22).

Ajay 2026-12-22: "Luk has a new video now can you check if he has any new fórmulas or updates and update our tab please
i think he is also shorting stocks now not just bullish" — his six answers: shorts display only [yes]; tiers [switch];
short stop high of day with the 5% cap [yes]; parabolic 10× [yes, labelled as one trade]; 🏁 short exit [close above the
9]; ETFs on the short side like SOXS, GLD and SLV [yes].

The twelfth sha-pinned fixture; every new LUK cite resolves on it; the by-name constants are names, never digits; the
short setups never enter SETUPS; "all" is no 🏁 side; SOXS is carded and DUST is not; no registry quote crosses the
b-word; "sells nothing" and "long-only" appear nowhere served. NEGATIVES included.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import pathlib
import re

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.luk import playbook as PB
from tests.test_luk_constants import (FIXTURES, RESEARCH, RESEARCH_PATH, SRC, assigns, comment_of, luk_tagged,
                                      phrase_at, tag_errors, window)
from tests.test_luk_verified_rules import DOC, RAW, by_id, quote_errors, rules

VIDEO = "-XRflzsd2H0.txt"
B_WORD = re.compile("b" + "ounc", re.I)
EDGE = re.compile(r"\bedge\b", re.I)
NEW_RULES = ["SH%d" % i for i in range(1, 11)] + ["U9", "U10", "Z5", "M4", "M5"]
# constant → the constant it must be BY NAME (never a typed digit)
BY_NAME = {"LUK_SHORT_BREAK_LOOKBACK_SESSIONS": "LUK_PERF_1M_SESSIONS",
           "LUK_FAILED_BREAKOUT_SESSIONS": "LUK_PERF_1M_SESSIONS",
           "LUK_SHORT_SHORTLIST_MAX": "LUK_SCREEN_TOP_N"}


def _line_of(src: str, name: str) -> str:
    return next(src.splitlines()[ln - 1] for n, _v, ln in assigns(src) if n == name)


def _retag(line: str, comment: str) -> str:
    return line[:line.find("  #")] + "  # " + comment


def by_name_errors(src: str) -> list:
    """Every by-name constant whose value is not that name, and an ETF union that is not ASKED + HIS by name."""
    vals = {n: v for n, v, _l in assigns(src)}
    errs = [(n, "typed, not by name") for n, want in BY_NAME.items()
            if not (isinstance(vals.get(n), ast.Name) and vals[n].id == want)]
    u = vals.get("LUK_SHORT_ETFS")
    if not (isinstance(u, ast.BinOp) and isinstance(u.op, ast.Add) and isinstance(u.left, ast.Name)
            and isinstance(u.right, ast.Name) and (u.left.id, u.right.id) == ("LUK_SHORT_ETFS_ASKED", "LUK_SHORT_ETFS_HIS")):
        errs.append(("LUK_SHORT_ETFS", "not the union of the two lists by name"))
    return errs


def bword_crossers(doc) -> list:
    """Every quote of the new video whose text, or whose cited lines (pad 0), carry the b-word."""
    out = []
    for r in rules(doc):
        for q, s in zip(r["quotes"], r["quote_src"]):
            if isinstance(s, dict) and s.get("file") == VIDEO:
                if B_WORD.search(q) or B_WORD.search(window(VIDEO, s["line"], pad=0)):
                    out.append((r["id"], s["line"]))
    return out


# ── the fixture ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_twelfth_fixture_is_pinned_byte_for_byte():
    assert len(LC.LUK_SOURCE_SHA256) == 12 and VIDEO in LC.LUK_SOURCE_SHA256
    assert hashlib.sha256((FIXTURES / VIDEO).read_bytes()).hexdigest() == LC.LUK_SOURCE_SHA256[VIDEO]
    assert (FIXTURES / VIDEO).read_bytes().count(b"\n") == 4846                # `wc -l` of the research copy


def test_negative_a_doctored_byte_of_the_new_video_breaks_its_pin():
    raw = (FIXTURES / VIDEO).read_bytes()
    assert hashlib.sha256(raw.replace(b"0.3%", b"0.4%", 1)).hexdigest() != LC.LUK_SOURCE_SHA256[VIDEO]


@pytest.mark.skipif(not RESEARCH.exists(), reason="the research folder lives on the dev host only")
def test_the_new_video_is_a_byte_copy_of_the_research():
    assert RESEARCH_PATH[VIDEO] == "../2026-12-22_luk_new_video/" + VIDEO
    assert (RESEARCH / RESEARCH_PATH[VIDEO]).read_bytes() == (FIXTURES / VIDEO).read_bytes()


# ── the constants ────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_new_numbers_as_he_said_them():
    assert (LC.LUK_RISK_2026_PCT, LC.LUK_RISK_STEPS_PCT, LC.LUK_POSITION_PCT, LC.LUK_POSITION_2026_PCT) == \
        (0.3, (0.5, 0.4, 0.3), (25, 30), (21, 22))
    assert (LC.LUK_POSITIONS_USUAL, LC.LUK_DD_GOAL_PCT, LC.LUK_WATCH_PXVOL_SPLIT_USD) == ((5, 8), 15, (100e6, 500e6))
    assert (LC.LUK_TIER_EMAS, LC.LUK_TIER_RULE, LC.LUK_INDEX_TREND_EMA) == ((50, 150), "close_vs_50_150", 50)
    assert (LC.LUK_SHORT_BREAK_EMA, LC.LUK_SHORT_PULLBACK_EMAS, LC.LUK_WEEKLY_EMA, LC.LUK_PARABOLIC_ADR_MULT) == \
        (50, (9, 21), 9, 10)
    assert (LC.LUK_SHORT_TRIGGER_FRAME, LC.LUK_PARABOLIC_TRIGGER_FRAME, LC.LUK_PARABOLIC_WINDOW_MIN) == ("5m", "1m", 30)
    assert (LC.LUK_SHORT_STOP, LC.LUK_SHORT_STOP_CAPPED, LC.LUK_SHORTS_ON) == ("high_of_day", True, True)
    assert LC.LUK_SHORT_EXIT_RULE == "first_daily_close_above_ema9" != LC.LUK_EXIT_RULE
    assert LC.LUK_SHORT_VEHICLES == {"SOXX": "SOXS", "GDX": "DUST"}
    assert (LC.LUK_SHORT_SUB, LC.LUK_LEDGER_SIDE_DEFAULT) == ("shorts", "long")


def test_every_new_line_is_tagged_and_every_new_cite_resolves_on_the_new_video():
    assert tag_errors(SRC) == []
    on_video = {n for n, _v, ln in assigns(SRC) if comment_of(SRC, ln).startswith("LUK " + VIDEO + ":")}
    assert on_video == {"LUK_RISK_2026_PCT", "LUK_RISK_STEPS_PCT", "LUK_POSITION_2026_PCT", "LUK_POSITIONS_USUAL",
                        "LUK_DD_GOAL_PCT", "LUK_WATCH_PXVOL_SPLIT_USD", "LUK_TIER_EMAS", "LUK_INDEX_TREND_EMA",
                        "LUK_SHORT_BREAK_EMA", "LUK_SHORT_PULLBACK_EMAS", "LUK_SHORT_TRIGGER_FRAME", "LUK_SHORT_STOP",
                        "LUK_WEEKLY_EMA", "LUK_PARABOLIC_ADR_MULT", "LUK_PARABOLIC_TRIGGER_FRAME",
                        "LUK_PARABOLIC_WINDOW_MIN", "LUK_SHORT_ETFS_HIS", "LUK_SHORT_VEHICLES"}


def test_the_risk_cite_is_his_own_words_now():
    c = comment_of(SRC, next(ln for n, _v, ln in assigns(SRC) if n == "LUK_RISK_2026_PCT"))
    assert c.startswith('LUK -XRflzsd2H0.txt:510-511 [0:22:01] "lowered my risk per trade from um 0.5% last year to 0.3%"')
    assert "HIS CALL #22 settled" in c and "yvaMXQfOEWI.txt:575" not in c
    assert _line_of(SRC, "LUK_POSITION_PCT").endswith("— his 2025 sizing")


@pytest.mark.parametrize("name", ["LUK_SHORT_STOP", "LUK_PARABOLIC_ADR_MULT", "LUK_TIER_EMAS", "LUK_SHORT_ETFS_HIS"])
def test_negative_a_cite_shifted_five_lines_fails(name):
    line = _line_of(SRC, name)
    m = re.search(r"-XRflzsd2H0\.txt:(\d+)(?:-(\d+))?", line)
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    shifted = "-XRflzsd2H0.txt:%d-%d" % (a + 5, b + 5)
    bad = SRC.replace(line, line.replace(m.group(0), shifted, 1))
    assert bad != SRC and (name, "cite does not resolve") in tag_errors(bad)


def test_the_by_name_constants_are_names():
    assert by_name_errors(SRC) == []
    assert LC.LUK_SHORT_BREAK_LOOKBACK_SESSIONS == LC.LUK_FAILED_BREAKOUT_SESSIONS == LC.LUK_PERF_1M_SESSIONS
    assert LC.LUK_SHORT_SHORTLIST_MAX == LC.LUK_SCREEN_TOP_N


@pytest.mark.parametrize("name,digit", [("LUK_SHORT_BREAK_LOOKBACK_SESSIONS", "21"),
                                        ("LUK_FAILED_BREAKOUT_SESSIONS", "21"), ("LUK_SHORT_SHORTLIST_MAX", "25")])
def test_negative_a_by_name_constant_typed_as_a_digit_fails(name, digit):
    line = _line_of(SRC, name)
    bad = SRC.replace(line, line.replace("= " + BY_NAME[name], "= " + digit, 1))
    assert bad != SRC and (name, "typed, not by name") in by_name_errors(bad)


def test_negative_an_etf_union_typed_out_fails():
    line = _line_of(SRC, "LUK_SHORT_ETFS")
    bad = SRC.replace(line, line.replace("LUK_SHORT_ETFS_ASKED + LUK_SHORT_ETFS_HIS",
                                         '("SOXS", "GLD", "SLV", "SOXX", "GDX")', 1))
    assert bad != SRC and ("LUK_SHORT_ETFS", "not the union of the two lists by name") in by_name_errors(bad)


def test_the_short_setups_never_enter_setups_and_the_long_side_is_unchanged():
    assert set(LC.LUK_SHORT_SETUPS) & set(LC.SETUPS) == set()
    assert LC.SETUPS == ("pullback_reversal", "opening_range_high", "inside_day_pdh")
    assert LC.LUK_REREAD_MAX == len(LC.SETUPS) * GC.TILE_LIMIT_DEFAULT == 72
    assert LC.LUK_INSTRUMENT_TYPES == GC.SCAN_INSTRUMENT_TYPES == frozenset({"CS", "ADRC"})
    assert LC.LUK_PUSH_MODE == "shadow"
    assert LC.LUK_SHORT_SUB not in LC.SETUPS and set(LC.LUK_SHORT_LABELS) == set(LC.LUK_SHORT_SETUPS)
    assert all(isinstance(e, str) and e and isinstance(lab, str) and lab for e, lab in LC.LUK_SHORT_LABELS.values())


def test_the_shorts_sub_sits_after_the_three_setups():
    keys = [k for k, _e, _l in LC.SUBS]
    assert keys.index("shorts") == len(LC.SETUPS) and keys.count("shorts") == 1
    assert dict((k, (e, lab)) for k, e, lab in LC.SUBS)["shorts"] == ("↓", "Shorts")
    assert LC.DEFAULT_SUB == "pullback_reversal"                  # NEGATIVE: the board still opens on the long cards


def test_the_short_etf_types_share_nothing_with_the_long_types():
    assert LC.LUK_SHORT_ETF_TYPES == frozenset({"ETF", "ETV"})
    assert LC.LUK_SHORT_ETF_TYPES & LC.LUK_INSTRUMENT_TYPES == frozenset()


def test_the_ledger_sides_are_long_and_short_only():
    assert LC.LUK_LEDGER_SIDES == ("long", "short")
    assert "all" not in LC.LUK_LEDGER_SIDES                        # NEGATIVE: no pooled side [C8]
    assert LC.LUK_LEDGER_SIDE_DEFAULT in LC.LUK_LEDGER_SIDES


def test_the_etf_list_is_his_answer_plus_lukes_charts():
    assert LC.LUK_SHORT_ETFS_ASKED == ("SOXS", "GLD", "SLV") and LC.LUK_SHORT_ETFS_HIS == ("SOXX", "GDX")
    assert LC.LUK_SHORT_ETFS == LC.LUK_SHORT_ETFS_ASKED + LC.LUK_SHORT_ETFS_HIS
    assert {"SOXS", "GLD", "SLV", "SOXX", "GDX"} == set(LC.LUK_SHORT_ETFS) and len(set(LC.LUK_SHORT_ETFS)) == 5
    assert "SOXS" in LC.LUK_SHORT_ETFS                             # his answer names it [C14]
    assert "DUST" not in LC.LUK_SHORT_ETFS                         # NEGATIVE: a vehicle word only
    assert "DUST" in LC.LUK_SHORT_VEHICLES.values()


def test_negative_the_asked_etfs_retagged_as_a_luk_cite_fail():
    line = _line_of(SRC, "LUK_SHORT_ETFS_ASKED")
    bad = SRC.replace(line, _retag(line, 'LUK -XRflzsd2H0.txt:637 [0:27:21] "GLD and SLV, you had a a re-short"'))
    assert bad != SRC and ("LUK_SHORT_ETFS_ASKED", "his word not tagged as such") in tag_errors(bad)


def test_negative_his_answers_filed_as_mine_fail():
    for name in ("LUK_TIER_RULE", "LUK_SHORTS_ON", "LUK_SHORT_STOP_CAPPED", "LUK_SHORT_EXIT_RULE", "LUK_SHORT_ETF_TYPES"):
        line = _line_of(SRC, name)
        bad = SRC.replace(line, _retag(line, "MINE"))
        assert bad != SRC and (name, "his word not tagged as such") in tag_errors(bad), name


def test_negative_our_short_numbers_filed_as_his_fail():
    for name in ("LUK_SHORT_SHORTLIST_MAX", "LUK_LEDGER_SIDES", "LUK_SHORT_ETFS", "LUK_SHORT_SETUPS"):
        line = _line_of(SRC, name)
        bad = SRC.replace(line, _retag(line, 'LUK -XRflzsd2H0.txt:2989 [2:14:02] "I don\'t have a particular"'))
        assert bad != SRC and (name, "a Cheetah number filed as his") in tag_errors(bad), name


# ── the registry ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_new_source_and_the_new_rules():
    src = {s["key"]: s for s in DOC["sources"]}
    assert src["L9"]["first_hand"] is True and src["L9"]["fixture"] == VIDEO
    assert src["L9"]["url"] == "https://www.youtube.com/watch?v=-XRflzsd2H0"
    ids = by_id()
    assert set(NEW_RULES) <= set(ids)
    for rid in NEW_RULES:
        r = ids[rid]
        assert r["status"] == "confirmed_first_hand" and r["kind"] == "rule", rid
        assert r["quotes"] and all(s["file"] == VIDEO for s in r["quote_src"]), rid
        assert all(s["key"] == "L9" and s["url"].startswith("https://www.youtube.com/watch?v=-XRflzsd2H0&t=")
                   for s in r["sources"]), rid


def test_the_shorts_topic_sits_after_exits():
    keys = [t["key"] for t in DOC["topics"]]
    assert keys.index("shorts") == keys.index("exits") + 1
    assert [r["id"] for r in next(t for t in DOC["topics"] if t["key"] == "shorts")["verified"]] == NEW_RULES[:10]


def test_the_used_by_of_the_short_rules():
    ids = by_id()
    assert ids["SH2"]["used_by"] == ["LUK_SHORT_BREAK_EMA", "LUK_SHORT_PULLBACK_EMAS"]
    assert ids["SH3"]["used_by"] == ["LUK_SHORT_TRIGGER_FRAME", "LUK_SHORT_STOP"]
    assert ids["SH6"]["used_by"] == ["LUK_WEEKLY_EMA", "LUK_PARABOLIC_ADR_MULT"]
    assert ids["SH7"]["used_by"] == ["LUK_PARABOLIC_TRIGGER_FRAME", "LUK_PARABOLIC_WINDOW_MIN"]
    assert ids["SH10"]["used_by"] == ["LUK_SHORT_ETFS_HIS", "LUK_SHORT_VEHICLES"]
    assert ids["U9"]["used_by"] == ["LUK_TIER_EMAS"] and ids["U10"]["used_by"] == ["LUK_WATCH_PXVOL_SPLIT_USD"]
    assert ids["Z5"]["used_by"] == ["LUK_POSITION_2026_PCT", "LUK_POSITIONS_USUAL", "LUK_DD_GOAL_PCT"]
    assert ids["M4"]["used_by"] == ["LUK_INDEX_TREND_EMA"]
    assert ids["Z1"]["used_by"] == ["LUK_RISK_PER_TRADE_PCT", "LUK_RISK_2026_PCT", "LUK_RISK_STEPS_PCT"]
    for rid in ("SH1", "SH5", "SH8", "SH9", "M5"):
        assert ids[rid]["used_by"] == [] and ids[rid]["applied"] is False, rid
    assert "one gold trade" in ids["SH6"]["numbers"].lower() and "labelled as one trade" in ids["SH6"]["note"]
    assert ids["SH7"]["note"] == "one chart"
    assert "not this rule" in ids["SH9"]["note"]
    assert "SOXS, GLD and SLV are carded by Ajay's answer" in ids["SH10"]["note"]


def test_negative_his_etfs_missing_from_used_by_fails():
    doc = copy.deepcopy(DOC)
    by_id(doc)["SH10"]["used_by"].remove("LUK_SHORT_ETFS_HIS")
    assert {n for r in rules(doc) for n in r["used_by"]} != luk_tagged()


def test_negative_a_short_quote_moved_off_its_line_fails():
    doc = copy.deepcopy(DOC)
    r = by_id(doc)["SH3"]
    r["quote_src"][1]["line"] = "2100"
    assert ("SH3", r["quotes"][1][:40]) in quote_errors(doc)


def test_no_quote_of_the_new_video_crosses_the_b_word():
    assert bword_crossers(DOC) == []
    assert sum(1 for r in rules() for s in r["quote_src"] if isinstance(s, dict) and s.get("file") == VIDEO) >= 30


def test_negative_a_quote_planted_across_the_b_word_line_trips_the_guards():
    assert B_WORD.search(window(VIDEO, "1971", pad=0))             # the caption line right after the SH2 quote
    doc = copy.deepcopy(DOC)
    r = by_id(doc)["SH2"]
    planted = "semi sector losing the 50 EMA. Um we're getting a " + "b" + "ounce into the nine"
    r["quotes"].append(planted)
    r["quote_src"].append({"key": "L9", "ts": "1:27:20", "line": "1970-1971", "file": VIDEO})
    assert phrase_at(planted, VIDEO, "1970-1971", pad=0)          # it IS his caption — the cite test alone passes it
    assert ("SH2", "1970-1971") in bword_crossers(doc)
    assert B_WORD.search(json.dumps(doc, ensure_ascii=False))


def test_z1_carries_his_own_words_and_drops_the_caption_slip():
    z1 = by_id()["Z1"]
    assert "lowered my risk per trade from um 0.5%" in z1["quotes"] and "last year to 0.3%" in z1["quotes"]
    assert not any(s.get("file") == "yvaMXQfOEWI.txt" for s in z1["quote_src"])
    assert not any("3% risk per" in q for q in z1["quotes"]) and "note" not in z1
    assert "caption" not in z1["rule"]


def test_the_old_tiers_are_superseded_and_the_record_words_are_fixed():
    ids = by_id()
    assert ids["U3"]["applied"] is False and "superseded on this tab 2026-12-22 by his call: switch" in ids["U3"]["note"]
    assert ids["U3"]["used_by"] == ["LUK_SMALL_CAP_USD"]
    assert ids["R2"]["rule"] == ("He sells no product — no paid subscription or service (his X bio). He trades both "
                                 "directions.")
    assert ids["R2"]["quotes"] == ["NO PAID SUBSCRIPTIONS OR SERVICES"]
    assert "narrator" in ids["R1"]["note"] and "up over 2,000%" in ids["R1"]["note"]
    assert phrase_at("up over 2,000%", VIDEO, "25", pad=0)
    assert "+785.8%" in ids["R1"]["rule"]                          # the served standings number is unchanged


def test_the_his_calls_stay_verbatim_and_h12_gains_the_note():
    hs = [r for r in rules() if r["id"].startswith("H")]
    assert [r["id"] for r in hs] == ["H%d" % i for i in range(1, 16)]
    assert all((r["status"], r["his_call"], r["applied"]) == ("his_call", True, False) for r in hs)
    h12 = by_id()["H12"]
    assert h12["rule"].startswith("Shorts: in or out of scope")
    assert h12["note"] == "Ajay 2026-12-22: yes — display only (the ↓ Shorts sub); evidence L9"


def test_negative_sells_nothing_and_long_only_are_gone_from_the_registry():
    assert "sells nothing" not in RAW.lower() and "long-only" not in RAW.lower()
    assert not EDGE.search(RAW) and not B_WORD.search(RAW)


# ── the Playbook ─────────────────────────────────────────────────────────────────────────────────────────────────
def _sections():
    return {s["key"]: s for s in PB.playbook()["sections"]}


def test_the_playbook_serves_the_shorts_section_and_the_new_rules():
    secs = _sections()
    keys = list(secs)
    assert keys.index("shorts") == keys.index("exits") + 1
    assert secs["shorts"]["title"] == "Shorts — his words (2026)"
    assert [it["id"] for it in secs["shorts"]["items"]] == NEW_RULES[:10]
    assert [it["id"] for it in secs["tiers"]["items"]] == ["U9", "U10", "U3"]
    assert "Z5" in [it["id"] for it in secs["sizing"]["items"]]
    assert [it["id"] for it in secs["market"]["items"]][-2:] == ["M4", "M5"]
    sh3 = next(it for it in secs["shorts"]["items"] if it["id"] == "SH3")
    assert sh3["kind"] == "his" and sh3["verbatim"] is True and sh3["cite_text"] == "-XRflzsd2H0 1:32:53"
    assert "“set the stop at at the high of”" in sh3["text"]


def test_the_new_formula_items_and_their_his_calls():
    items = {it["id"]: it for it in PB.formula_items()}
    want = {"F11": "#31", "F12": "#32", "F13": "#33", "F14": "#34, #47", "F15": "#35", "F16": "#36", "F17": "#37",
            "F18": "#38", "F19": "#39", "F20": "#43", "F21": "#44", "F22": "#46"}
    assert set(want) <= set(items)
    for fid, n in want.items():
        assert items[fid]["kind"] == "mine" and items[fid]["cite_text"] == PB.MINE_CITE.format(h="HIS CALL " + n), fid
    assert "ETF and ETV types allowed on the short side (your call 2026-12-22)" in items["F8"]["text"]
    assert "out on the long side" in items["F8"]["text"]
    assert "SOXS, GLD, SLV by your answer, SOXX and GDX his charts" in items["F19"]["text"]
    assert "listed, never an A+" in items["F22"]["text"] and "daily 50 EMA" in items["F22"]["text"]
    assert "no minimum risk" in items["F14"]["text"] and "more than 5% above the trigger" in items["F14"]["text"]
    assert "under 150 daily bars a name has no tier" in items["F20"]["text"]


def test_the_formula_items_follow_the_constants(monkeypatch):
    monkeypatch.setattr(LC, "LUK_SHORT_SHORTLIST_MAX", 31)
    monkeypatch.setattr(LC, "LUK_SHORT_ETFS_ASKED", ("SOXS", "GLD"))
    monkeypatch.setattr(LC, "LUK_PARABOLIC_ADR_MULT", 12)
    items = {it["id"]: it for it in PB.formula_items()}
    assert "at most 31 names read per pass" in items["F18"]["text"]
    assert "SOXS, GLD by your answer" in items["F19"]["text"] and "SLV" not in items["F19"]["text"]
    assert "at or over 12 (from one gold trade)" in items["F15"]["text"]


def test_the_short_rules_line_is_served_and_follows_the_constants(monkeypatch):
    ln = PB.short_rules_line()
    assert ln in PB.rules_lines() and sum(l.startswith("↓ Shorts") for l in PB.rules_lines()) == 1
    assert ln.startswith("↓ Shorts (display only, recorded in shadow, never sent): pullback short = lost the daily 50 "
                         "EMA within 21 sessions, the 9 EMA falling and under the 21")
    assert "at least 10× its daily range above the weekly 9 EMA (from one gold trade)" in ln
    assert "inside the first 30 minutes" in ln and "listed when more than 5% away" in ln and ln.endswith("UNMEASURED.")
    assert PB.ALERT_LINE_MARK not in ln                            # NEGATIVE: never the alerts line
    monkeypatch.setattr(LC, "LUK_PARABOLIC_ADR_MULT", 12)
    monkeypatch.setattr(LC, "LUK_PARABOLIC_WINDOW_MIN", 20)
    ln2 = PB.short_rules_line()
    assert "at least 12× its daily range" in ln2 and "at least 10×" not in ln2
    assert "inside the first 20 minutes; stop" in ln2


def test_negative_sells_nothing_and_long_only_are_in_no_served_string(monkeypatch):
    for mode in ("shadow", "live"):
        monkeypatch.setattr(LC, "LUK_PUSH_MODE", mode)
        blob = " ".join([PB.TITLE] + PB.rules_lines()
                        + [x for it in PB.all_items() for x in (it["text"], it["cite_text"])]).lower()
        assert "sells nothing" not in blob and "long-only" not in blob and "long only" not in blob
        assert "sells no product" in blob
        assert not B_WORD.search(blob) and not EDGE.search(blob)


def test_negative_sells_nothing_is_gone_from_the_package_docstrings():
    import chart_maps.luk as PKG
    for text in (PKG.__doc__ or "", LC.__doc__ or ""):
        text = " ".join(text.split())
        assert "sells nothing" not in text and "sells no product" in text


# ── the 🏁 sizing clause: his current numbers first (refix 2026-12-22) ───────────────────────────────────────────────
def _record_line():
    lines = [ln for ln in PB.rules_lines() if ln.startswith("🏁 Track record")]
    assert len(lines) == 1
    return lines[0]


def test_the_record_line_serves_his_current_sizing_then_the_old():
    ln = _record_line()
    assert "His sizing now (0.3% risk, 21–22% positions; was 0.5%, 25–30%) is listed, never applied." in ln
    assert ln.index("0.3% risk") < ln.index("was 0.5%")


def test_negative_the_old_sizing_alone_is_no_longer_served():
    ln = _record_line()
    assert "His sizing (0.5% risk, 25–30% positions)" not in ln
    assert "(0.5% risk" not in ln and "now (0.5%" not in ln


def test_the_sizing_clause_follows_the_constants(monkeypatch):
    monkeypatch.setattr(LC, "LUK_RISK_2026_PCT", 0.25)
    monkeypatch.setattr(LC, "LUK_POSITION_2026_PCT", (18, 19))
    monkeypatch.setattr(LC, "LUK_RISK_PER_TRADE_PCT", 0.75)
    monkeypatch.setattr(LC, "LUK_POSITION_PCT", (26, 31))
    ln = _record_line()
    assert "now (0.25% risk, 18–19% positions; was 0.75%, 26–31%)" in ln
    assert "0.3% risk" not in ln and "21–22%" not in ln                 # NEGATIVE: nothing typed survives the patch
