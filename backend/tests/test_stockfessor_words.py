"""chart_maps/stockfessor/words.py — every served 🎓 word, typed once (spec rev 5 §3.6, WP-1).

Every non-quiet state has a label; `tag_words` is exactly {"sf_text", "sf_title"}; `state_label` never raises on a
partial doc; the ⓘ honesty text says regular hours / after hours / premarket / the 50¢ floor with its numbers BUILT from
the rules constants (NEG: patch them → the words move). NEG: no b-word, no all-caps buy word, no "9:30 push", and no
"%" whose number is not built from a constant or the doc being labelled.
"""
from __future__ import annotations

import ast
import pathlib
import re
from fractions import Fraction

import pytest

from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup as SU
from chart_maps.stockfessor import words as SW

QUIET = ("not_held", "split", "split_unchecked", "no_facts", "bars_disagree", "no_bars", "over_limit", "card_fault",
         "float_over")                                          # 2026-12-14: + the float filter, appended last
READ_STATES = ("unread", "fault", "off", "no_list", "empty")

FULL_READ = {"state": None, "level": 4.6, "holds": {}, "half_px": {}, "w52": True, "round": 5.0, "skip_px": 6.68,
             "day1_gain_pct": 768.0883, "push_t": "2026-12-11 09:35", "push_high": 4.9699, "fail_t": "2026-12-11 09:40",
             "reclaim_t": "2026-12-11 10:05", "entry_t": "2026-12-11T15:09:00+00:00", "entry_px": 5.24,
             "gain_pct": 56.886}


def doc(state, **read):
    return {"read": dict(FULL_READ, state=state, **read), "facts": {"pdh": 4.6}}


def every_word() -> list:
    out = list(SW.STATE_WORDS.values()) + list(SW.QUIET_WORDS.values()) + list(SW.READ_STATE_WORDS.values())
    out += [SW.honesty_text(), SW.rule_text(), SW.sources_text(), SW.TRIGGERED_STOPPED, SW.TRIGGERED_SOLD]
    out += [SW.state_label(doc(s)) for s in SW.STATE_WORDS] + [SW.state_label({"why": q}) for q in QUIET]
    out += list(SW.tag_words(doc("triggered")).values())
    return out


def built_pcts() -> set:
    vals = [SFR.SF_RAN_MIN_PCT, SFR.SF_MAX_DAY_GAIN_PCT, SFR.SF_STOP_PCT, SFR.SF_WIN_UP_PCT, SFR.SF_WIN_DOWN_PCT,
            SFR.SF_UP_AT_ENTRY_S3_PCT, SFR.SF_UP_AT_ENTRY_S8_PCT, SFR.SF_SPX_DOWN_PCT, SFR.SF_LIST_MIN_CHANGE_PCT,
            FULL_READ["gain_pct"]]
    vals += [p for p, _f in SFR.SF_PARTIALS] + [float(f) * 100 for _p, f in SFR.SF_PARTIALS]
    return {SW._num(v) for v in vals}


PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def unbuilt_pcts(texts) -> list:
    ok = built_pcts()
    return [n for t in texts for n in PCT.findall(t) if n not in ok]


# ── shape ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_every_non_quiet_state_has_a_label():
    assert set(SW.STATE_WORDS) == set(SU.STATES) - {"no_facts", "split"}
    assert {"no_facts", "split"} <= set(SW.QUIET_WORDS)
    assert tuple(SW.QUIET_WORDS) == QUIET and tuple(SW.READ_STATE_WORDS) == READ_STATES


def test_tag_words_is_the_tag_payload():
    t = SW.tag_words(doc("waiting"))
    assert tuple(t) == ("sf_text", "sf_title") and t["sf_text"] == SFR.SF_TAG_TEXT == "🎓 Stock Fessor"
    assert t["sf_title"] == "🎓 day 2 · y-high 4.60"


@pytest.mark.parametrize("bad", [{}, None, [], "x", {"read": None}, {"why": None}, {"read": {"state": "nope"}},
                                 {"read": {"state": "triggered"}}, {"read": "junk", "why": "junk"},
                                 {"read": {"state": "too_extended", "gain_pct": "nan?"}, "facts": "junk"},
                                 {"read": {"state": "triggered"}, "walks": {"s3_partials": {"final": True, "legs": "x"}}}])
def test_state_label_never_raises_on_a_partial_doc(bad):
    s = SW.state_label(bad)
    assert isinstance(s, str) and s.startswith("🎓")
    assert SW.tag_words(bad)["sf_text"] == SFR.SF_TAG_TEXT


def test_partial_docs_fall_back_to_no_facts():
    for bad in ({}, None, {"read": None}, {"read": {"state": "nope"}}):
        assert SW.state_label(bad) == SW.QUIET_WORDS["no_facts"]


@pytest.mark.parametrize("state", sorted(set(SU.STATES) - {"no_facts", "split"}))
def test_every_state_with_none_fields_still_labels(state):
    s = SW.state_label({"read": {k: None for k in SU.READ_KEYS} | {"state": state}})
    assert s.startswith("🎓") and "None" not in s and "{" not in s


def test_labels_read_the_doc():
    assert SW.state_label(doc("first_push")) == "🎓 first push over 4.60 09:35 — skip"
    assert SW.state_label(doc("push_failed")) == "🎓 first push failed 09:40 · reclaim > 4.60"
    assert SW.state_label(doc("triggered")) == "🎓 ▲ reclaim 10:05 · in 5.24"
    assert SW.state_label(doc("late")) == "🎓 reclaim 10:05 — past 10:30"
    assert SW.state_label(doc("too_extended", gain_pct=101.234)) == "🎓 reclaim 10:05 — up 101.2%, over 100%"
    assert SW.state_label(doc("no_push")) == "🎓 never over 4.60 by 10:30"
    assert SW.state_label(doc("held_over")) == "🎓 first push never failed by 10:30 — no entry"
    assert SW.state_label(doc("closed")) == "🎓 no reclaim by 10:30"
    assert SW.state_label(doc("not_held")) == "🎓 didn't hold ½"
    assert SW.state_label({"why": "split"}) == "🎓 split — not read"
    assert SW.state_label({"why": "over_limit"}) == f"🎓 past the {SFR.SF_MAX_NAMES}-name limit — not read this pass"
    assert SW.state_label({"why": "bars_disagree"}) == "🎓 day-1 bars disagree — not read"


def test_round_lift_prints_yesterdays_high_for_the_push_and_l_for_the_reclaim():
    d = doc("push_failed", level=5.0)
    assert SW.state_label(d) == "🎓 first push failed 09:40 · reclaim > 5.00"
    assert SW.state_label(doc("first_push", level=5.0)) == "🎓 first push over 4.60 09:35 — skip"


def test_triggered_final_words_no_percent():
    stopped = dict(doc("triggered"), walks={"s3_partials": {"final": True, "legs": [{"why": "p10"}, {"why": "stop"}]}})
    sold = dict(doc("triggered"), walks={"s3_partials": {"final": True, "legs": [{"why": "rest"}]}})
    open_ = dict(doc("triggered"), walks={"s3_partials": {"final": False, "legs": [{"why": "p10"}]}})
    assert SW.state_label(stopped) == "🎓 ▲ reclaim 10:05 · in 5.24 · stopped"
    assert SW.state_label(sold) == "🎓 ▲ reclaim 10:05 · in 5.24 · sold by 10:30"
    assert SW.state_label(open_) == "🎓 ▲ reclaim 10:05 · in 5.24"
    assert "%" not in SW.state_label(stopped) + SW.state_label(sold)


def test_sub_dollar_prices_keep_their_decimals():
    assert SW.state_label({"read": {"state": "waiting", "level": 0.4999}}) == "🎓 day 2 · y-high 0.4999"


# ── the ⓘ fold ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_honesty_text_says_what_the_list_cannot_see():
    h = SW.honesty_text()
    low = h.lower()
    for want in ("regular hours", "after hours", "premarket", "50¢ floor", "+40%", "unmeasured", "nothing rings"):
        assert want in low or want in h, want


def test_neg_honesty_numbers_are_built_from_the_constants(monkeypatch):
    monkeypatch.setattr(SFR, "SF_RAN_MIN_PCT", 41.0)
    monkeypatch.setattr(SFR, "SF_LIST_MIN_PRICE", 0.75)
    h = SW.honesty_text()
    assert "+41%" in h and "75¢ floor" in h and "+40%" not in h and "50¢" not in h
    monkeypatch.setattr(SFR, "SF_LIST_MIN_PRICE", 1.0)
    assert "$1.00 floor" in SW.honesty_text()


def test_neg_rule_text_numbers_move_with_the_constants(monkeypatch):
    assert "stop 8% under" in SW.rule_text() and "+100%" in SW.rule_text()
    monkeypatch.setattr(SFR, "SF_STOP_PCT", 7.0)
    monkeypatch.setattr(SFR, "SF_MAX_DAY_GAIN_PCT", 90.0)
    monkeypatch.setattr(SFR, "SF_PARTIALS", ((12.0, Fraction(1, 2)),))
    r = SW.rule_text()
    assert "stop 7% under" in r and "+90%" in r and "½ at +12%" in r and "+100%" not in r


def test_rule_text_carries_his_steps():
    r = SW.rule_text()
    for want in ("open→high middle", "first push", "red 5-min close", "body close", "next minute's open", "09:30–10:30",
                 "⅓ at +10%, 40% at +20%", "out by 10:30", "+20% before −8%"):
        assert want in r, want


def test_sources_text_lists_every_stated_number_with_its_phrase():
    s = SW.sources_text()
    assert len(SW._stated_sources()) == len(SFR.STATED_KEYS)
    for _key, src, phrase in SW._stated_sources():
        assert src in s and phrase in s
    assert "held at least a a half of his candle" in s and "S3 uxs0K5urmoc [9:56]" in s


# ── NEGATIVES on every word ───────────────────────────────────────────────────────────────────────────────────────
def test_neg_no_b_word_no_buy_no_0930_push_anywhere():
    for w in every_word():
        assert "bounce" not in w.lower(), w
        assert "BUY" not in w, w
        assert "9:30 push" not in w, w


def test_neg_every_percent_is_built():
    assert unbuilt_pcts(every_word()) == []
    for t in list(SW.STATE_WORDS.values()) + list(SW.QUIET_WORDS.values()) + list(SW.READ_STATE_WORDS.values()):
        assert not re.search(r"\d\s*%", t), t                      # templates type no number before a %


def test_neg_the_percent_checker_sees_a_typed_number(monkeypatch):
    monkeypatch.setitem(SW.STATE_WORDS, "late", "🎓 reclaim {reclaim_t} — 37% past {to}")
    assert set(unbuilt_pcts(every_word())) == {"37"}             # the template and its label


def test_neg_the_b_word_checker_sees_one(monkeypatch):
    monkeypatch.setitem(SW.QUIET_WORDS, "no_bars", "🎓 waiting for a Bounce")
    assert any("bounce" in w.lower() for w in every_word())


def test_words_imports_rules_and_setup_only_at_the_top():
    tree = ast.parse(pathlib.Path(SW.__file__).read_text(encoding="utf-8"))
    mods = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").startswith(("chart_maps", "supply",
                                                                                               "sepa", "daytrading"))):
            mods |= {(node.module or "") + ":" + a.name for a in node.names}
    assert mods == {":rules", ":setup"}
