"""🕯 body-close trigger — the served WORDS (SPEC 2026-12-01 rev 2, §3.8 / §3.9, WP-B `be-words`).

Ajay 2026-12-01, verbatim: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".

One principle (§3.8): a word about ONE read reads THAT read's stamp (`break_rule.stamped`) — the state pill, the plan
line, the BUY line, the 🟢 entry-mark words; a word about THE RULE reads the live mode (`break_rule.live_is_body`) —
the counts legend, the A+ note, the 🎯 banner title, the ⏸ breakout hint, the ℹ️ panel. Every body sentence is typed
once in `break_rule.WORDS`; every legacy literal stays in place, so an unstamped read / the wick mode keeps every byte.
Runs on the SHIPPED default (body_close); the wick side is reached by `BR.using(BR.WICK)`. NEGATIVES mandatory.
"""
from __future__ import annotations

import inspect
import re
from datetime import date

import pytest

from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import breakout_state as BS
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as D
from chart_maps.gajjala import entry_marks as EM
from chart_maps.gajjala import tab as GT
from supply_demand import rules_info as RI
from tests.fixtures.gajjala import detector_frames as FX
from tests.test_gajjala_store import FakeColl, fake_store
from chart_maps.gajjala import store as ST
from tests.test_gajjala_tab import NOW, R, S, latest, read_doc, scan_doc

BF, RS = "bull_flag", "reversal_squeeze"
U = GT.UNMEASURED
STAMP = {BR.STAMP_KEY: BR.BODY}


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


def _body(read: dict, close=None) -> dict:
    out = dict(read, **STAMP)
    if close is not None:
        out[BR.CLOSE_KEY] = close
    return out


def aplus(**kw):
    return R(BF, "aplus", broke=True, entry_bar_t="2026-10-13 10:30", **kw)


def ready(setup=BF, **kw):
    return R(setup, "forming", ready=True, base={"bars": 2}, **kw)


def _store(reads: dict):
    docs = [read_doc(s, su, updated_at=NOW, at=NOW) for s, su in reads.items()]
    return fake_store(**{ST.READS: FakeColl(docs), ST.SCAN: FakeColl([scan_doc(s) for s in reads]),
                         ST.PASSES: FakeColl([latest(at=NOW)]), ST.ALERTS: FakeColl([]),
                         ST.POTENTIALS: FakeColl([])})


def _board(sub, reads):
    return GT.build(sub, now=NOW, store=_store(reads))


def _green(out, sub=BF):
    return ((out.get("entry_marks") or {}).get("subs", {}).get(sub) or {}).get("green") or {}


# ── the shipped default ─────────────────────────────────────────────────────────────────────────────────────────
def test_the_suite_runs_on_the_shipped_body_close_default():
    assert GC.BREAK_ON == BR.BODY and BR.live_is_body()


# ── state_label (a word about ONE read) ─────────────────────────────────────────────────────────────────────────
def test_aplus_pill_on_a_stamped_read_names_the_close_and_the_trigger():
    lab = GT.state_label(_body(aplus(), close=4.31))
    assert lab == f"A+ — every rule met, the entry bar closed 4.31 above the trigger 4.12 · {U}"
    assert lab == BR.word("state_aplus", close="4.31", trigger="4.12") + f" · {U}"


def test_NEGATIVE_aplus_pill_on_the_same_read_unstamped_keeps_todays_bytes():
    assert GT.state_label(aplus()) == f"A+ — every rule met, entry bar closed · {U}"
    assert GT.state_label(dict(aplus(), **{BR.CLOSE_KEY: 4.31})) == f"A+ — every rule met, entry bar closed · {U}"
    assert GT.state_label(dict(aplus(), **{BR.STAMP_KEY: BR.WICK, BR.CLOSE_KEY: 4.31})) == \
        f"A+ — every rule met, entry bar closed · {U}"                                 # a "wick" stamp is not stamped


def test_NEGATIVE_a_stamped_aplus_without_a_close_never_prints_a_close():
    lab = GT.state_label(_body(aplus()))
    assert lab == f"A+ — every rule met, entry bar closed · {U}"
    assert "None" not in lab and "closed None" not in lab


def test_ready_pill_on_a_stamped_forming_read_says_the_next_close_and_prints_no_close():
    r = _body(ready())                                    # forming carries break_on, never break_close
    lab = GT.state_label(r)
    assert lab == f"forming — ready: the next bar that closes above 4.12 · {U}"
    assert BR.CLOSE_KEY not in r and "closed" not in lab                                # NEGATIVE: no close printed


def test_NEGATIVE_ready_pill_unstamped_keeps_todays_bytes():
    assert GT.state_label(ready()) == f"forming — ready: the next bar over 4.12 · {U}"


@pytest.mark.parametrize("state,kw", [("triggered", {"bars_since_entry": 2, "entry_bar_t": "2026-10-13 10:30"}),
                                      ("stopped", {"broke": True}), ("forming", {"ready": False}),
                                      ("partial", {"missed": ["k2"]}), ("invalid", {"reason": "the base broke"})])
def test_NEGATIVE_every_other_pill_is_the_same_stamped_or_not(state, kw):
    r = R(BF, state, **kw)
    assert GT.state_label(_body(r, close=4.31)) == GT.state_label(r)


# ── plan_text + the BUY line (a word about ONE read) ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("read", [aplus(), ready()], ids=["aplus", "ready"])
def test_plan_line_on_a_stamped_entry_plan(read):
    assert GT.plan_text(_body(read, close=4.31)) == "Entry on a close above 4.12 · stop 3.95 · risk 4.1%"
    assert GT.plan_text(_body(read)).startswith(BR.word("plan_head") + " ")


@pytest.mark.parametrize("read", [aplus(), ready()], ids=["aplus", "ready"])
def test_NEGATIVE_plan_line_unstamped_keeps_todays_bytes(read):
    assert GT.plan_text(read) == "Entry above 4.12 · stop 3.95 · risk 4.1%"


@pytest.mark.parametrize("trig,stop", [(4.12, 4.12), (4.12, 4.30)], ids=["no_risk", "stop_above"])
def test_NEGATIVE_a_stamped_no_plan_read_still_says_trigger(trig, stop):
    t = GT.plan_text(_body(ready(trigger=trig, stop=stop)))
    assert t.startswith("trigger ") and "close above" not in t


@pytest.mark.parametrize("read", [R(BF, "partial", missed=["k2"]), R(BF, "triggered", broke=True),
                                  R(BF, "forming", ready=False)], ids=["partial", "triggered", "not_ready"])
def test_NEGATIVE_a_stamped_non_entry_read_says_trigger(read):
    assert GT.plan_text(_body(read, close=4.31)) == "trigger 4.12 · stop 3.95 · risk 4.1%"


def test_buy_line_on_a_stamped_entry_read_keeps_tone_and_text():
    lines = GT._tile_lines(_body(ready()))
    assert lines[0] == {"price": 4.12, "label": "BUY close > 4.12", "tone": "buy", "text": "4.12"}
    assert lines[1] == {"price": 3.95, "label": "STOP 3.95", "tone": "stop", "text": "3.95"}


def test_NEGATIVE_buy_line_unstamped_and_non_entry_keep_todays_bytes():
    assert GT._tile_lines(ready())[0]["label"] == "BUY > 4.12"
    assert GT._tile_lines(_body(R(BF, "partial", missed=["k2"])))[0]["label"] == "TRIGGER 4.12"


# ── the rule words (legend / A+ note / banner): BR.live_is_body() ───────────────────────────────────────────────
def test_legend_rows_flip_with_the_live_mode_and_keep_their_keys():
    body = GT.count_legend()
    with BR.using(BR.WICK):
        wick = GT.count_legend()
    assert [r["key"] for r in body] == [r["key"] for r in wick]                         # NEGATIVE: no new row
    assert [r["word"] for r in body] == [r["word"] for r in wick]
    b, w = {r["key"]: r["text"] for r in body}, {r["key"]: r["text"] for r in wick}
    assert b["aplus"] == BR.word("legend_aplus") and b["forming"] == BR.word("legend_forming")
    assert w["aplus"].startswith("every rule of the setup met and the bar that traded through the trigger closed")
    assert w["forming"].startswith("no rule has failed yet and the break has not printed")
    assert {k: v for k, v in b.items() if k not in ("aplus", "forming")} == \
        {k: v for k, v in w.items() if k not in ("aplus", "forming")}                   # NEGATIVE: nothing else moves


def test_aplus_note_flips_with_the_live_mode_and_the_tail_is_shared():
    body = GT._aplus_note(5)
    with BR.using(BR.WICK):
        wick = GT._aplus_note(5)
    q = GT._entry_quote()
    assert q and body.startswith(BR.word("aplus_note") + f" — GG: “{q}” (S8 {GT.ENTRY_QUOTE_TS}). Listed while ")
    assert wick.startswith("A+ = every rule of the setup met, price traded through the trigger and the bar closed")
    assert body.split(". Listed while ", 1)[1] == wick.split(". Listed while ", 1)[1]
    assert "GG's entry" not in body and "traded through" not in body                   # NEGATIVE


def _banner(reads):
    lp = latest()
    return GT.aplus_block({s: read_doc(s, su) for s, su in reads.items()}, lp, NOW, in_window=True, scan={},
                          session=S)


def test_banner_title_flips_with_the_live_mode_and_never_says_gg_entry_in_body_mode():
    reads = {"AAA": {BF: aplus()}}
    body = _banner(reads)["title"]
    with BR.using(BR.WICK):
        wick = _banner(reads)["title"]
    assert body == f"🎯 A+ — the bar closed above the trigger (your rule) · 1 · {U}"
    assert "GG's entry" not in body                                                     # NEGATIVE (spec §3.9)
    assert wick == f"🎯 A+ — traded through the trigger and the bar closed (GG's entry) · 1 · {U}"


def test_NEGATIVE_no_rows_no_title_in_either_mode():
    assert _banner({})["title"] is None
    with BR.using(BR.WICK):
        assert _banner({})["title"] is None


# ── 🟢 entry marks (a word about ONE read) ───────────────────────────────────────────────────────────────────────
def test_green_block_ready_and_armed_words_follow_the_row_stamp():
    g = EM.green_block([("ready", "AAA", None, True), ("armed", "BBB", None, True)])
    assert BR.word("green_ready") + ": AAA" in g["title"]
    assert BR.word("green_armed", armed=EM._armed_label()) + ": BBB" in g["title"]


def test_NEGATIVE_green_block_three_tuples_and_false_stamps_keep_todays_bytes():
    rows3 = [("aplus", "AAA", "alert rang 10:30 ET"), ("ready", "BBB", None), ("armed", "CCC", None)]
    want = EM.green_block(rows3)
    assert EM.green_block([r + (False,) for r in rows3]) == want
    assert "ready — the next bar over the trigger is the entry: BBB" in want["title"]
    assert "closes above" not in want["title"]


def test_green_block_mixed_stamps_in_one_kind_print_both_groups_and_count_once_each():
    g = EM.green_block([("ready", "AAA", None, False), ("ready", "BBB", None, True)])
    assert g["n"] == 2
    assert "ready — the next bar over the trigger is the entry: AAA" in g["title"]
    assert BR.word("green_ready") + ": BBB" in g["title"]


def test_green_aplus_words_are_the_same_stamped_or_not():
    a = EM.green_block([("aplus", "AAA", None, True)])
    b = EM.green_block([("aplus", "AAA", None)])
    assert a == b


def test_board_green_on_a_setup_sub_reads_each_read_stamp():
    out = _board(BF, {"AAA": {BF: _body(ready())}, "BBB": {BF: ready()}})
    t = _green(out)["title"]
    assert BR.word("green_ready") + ": AAA" in t
    assert "ready — the next bar over the trigger is the entry: BBB" in t


def test_board_green_on_the_brain_sub_reads_the_armed_read_stamp():
    out = _board(GC.POTENTIAL_SUB, {"AAA": {BF: _body(ready())}})
    t = _green(out, GC.POTENTIAL_SUB)["title"]
    assert BR.word("green_armed", armed=EM._armed_label()) + ": AAA" in t
    out = _board(GC.POTENTIAL_SUB, {"AAA": {BF: ready()}})
    assert "🧠 trigger armed — the next bar over the trigger is the entry: AAA" in _green(out, GC.POTENTIAL_SUB)["title"]


# ── the board payload: no new key (N) ───────────────────────────────────────────────────────────────────────────
def _keys(o, path=""):
    out = set()
    if isinstance(o, dict):
        for k, v in o.items():
            out.add(path + "/" + str(k))
            out |= _keys(v, path + "/" + str(k))
    elif isinstance(o, list):
        for v in o:
            out |= _keys(v, path + "[]")
    return out


@pytest.mark.parametrize("sub", [BF, GC.POTENTIAL_SUB])
def test_NEGATIVE_the_board_payload_gains_no_key_in_body_mode(sub):
    reads = {"AAA": {BF: ready()}, "BBB": {BF: aplus()}}
    body = _board(sub, reads)
    with BR.using(BR.WICK):
        wick = _board(sub, reads)
    assert set(body) == set(wick)
    assert _keys(body) == _keys(wick)


def test_stamped_reads_add_no_served_key_beyond_the_reads_own():
    plain = _board(BF, {"AAA": {BF: ready()}})
    stamped = _board(BF, {"AAA": {BF: _body(ready())}})
    assert set(plain) == set(stamped)
    assert {k for t in stamped["tiles"] for k in t} == {k for t in plain["tiles"] for k in t}


# ── ⏸ breakout hint (a word about THE RULE) + read_breakout unchanged ───────────────────────────────────────────
def test_breakout_hint_flips_with_the_live_mode():
    body = BS.hint()
    with BR.using(BR.WICK):
        wick = BS.hint()
    assert "No breakout yet = a 🧠 potential: " + BR.word("hint_no_break") + ". " in body
    assert "traded over its trigger" not in body                                        # NEGATIVE
    assert "No breakout yet = a 🧠 potential: no bar has traded over its trigger. " in wick
    assert body.replace(BR.word("hint_no_break"), "X") == wick.replace("no bar has traded over its trigger", "X")
    assert not re.search(r"\b(exit|sell|get out)\b|b" + "ounc", body, re.I)


def _bars(rows, step=5):
    t0 = "2026-11-12 09:35"
    from datetime import datetime, timedelta
    b = datetime.strptime(t0, "%Y-%m-%d %H:%M")
    return [{"t": (b + timedelta(minutes=step * i)).strftime("%Y-%m-%d %H:%M"), "o": lo, "h": h, "l": lo, "c": c,
             "v": v} for i, (h, lo, c, v) in enumerate(rows)]


@pytest.mark.parametrize("rows", [
    [(1.05, 0.95, 1.02, 100), (1.04, 0.98, 1.01, 100), (1.03, 0.99, 1.00, 100)],          # waiting
    [(1.05, 0.95, 1.02, 100), (1.04, 0.98, 1.01, 100), (1.20, 1.00, 1.15, 900_000)],      # broke out on volume
    [(1.05, 0.95, 1.02, 100), (1.04, 0.98, 0.97, 100)],                                   # back under
    [(1.05, 0.95, 1.02, 100), (1.04, 0.85, 1.01, 100)],                                   # stop printed
], ids=["waiting", "broke_vol", "back_under", "stop"])
def test_NEGATIVE_read_breakout_outputs_are_unchanged_in_both_modes(rows):
    bs = _bars(rows)
    kw = dict(trigger=1.00, stop=0.90, entry_t=bs[0]["t"], as_of_t=bs[-1]["t"], base_peak=200_000)
    body = BS.read_breakout(bs, **kw)
    with BR.using(BR.WICK):
        wick = BS.read_breakout(bs, **kw)
    assert body == wick
    f = dict(trigger=1.00, as_of_t=bs[-1]["t"], first_bar_t=bs[0]["t"])
    body_f = BS.read_forming(bs, **f)
    with BR.using(BR.WICK):
        wick_f = BS.read_forming(bs, **f)
    assert body_f == wick_f


# ── ℹ️ rules panel (a word about THE RULE) ───────────────────────────────────────────────────────────────────────
def _kf(sec):
    (line,) = [p for p in sec["picks"] if "kiss bar's high" in p]
    return line


def test_panel_entry_line_carries_the_rules_line_in_body_mode_only():
    body = RI._gajjala_section()
    with BR.using(BR.WICK):
        wick = RI._gajjala_section()
    assert body["stops"][0] == wick["stops"][0] + " " + BR.rules_line()
    assert BR.rules_line() not in " ".join(wick["stops"] + wick["picks"] + wick["alerts"])   # NEGATIVE
    assert len(body["stops"]) == len(wick["stops"]) and len(body["picks"]) == len(wick["picks"]) == 8
    assert len(body["stops"]) <= 6                                                      # the shape pin holds
    assert body["alerts"] == wick["alerts"]


def test_panel_kiss_line_says_closes_above_in_body_mode_trades_over_in_wick():
    body = RI._gajjala_section()
    with BR.using(BR.WICK):
        wick = RI._gajjala_section()
    assert _kf(body).endswith("entry when the very next bar closes above the kiss bar's high.")
    assert _kf(wick).endswith("entry when the very next bar trades over the kiss bar's high.")
    assert "trades over" not in _kf(body)                                               # NEGATIVE
    be, we = "closes above the kiss bar's high.", "trades over the kiss bar's high."
    assert _kf(body)[:-len(be)] == _kf(wick)[:-len(we)]                                 # nothing else moves


def test_panel_rules_line_digits_are_the_constants_values():
    assert re.findall(r"\d+", BR.rules_line()) == [str(GC.BREAK_FRAME_MIN)]
    allowed = set()
    for name in dir(GC):
        v = getattr(GC, name)
        for x in (v if isinstance(v, (tuple, list, frozenset)) else (v,)):
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                allowed |= {"%g" % x}
    assert set(re.findall(r"\d+(?:\.\d+)?", RI._gajjala_section()["stops"][0])) <= allowed


def test_NEGATIVE_panel_section_source_still_holds_no_numeric_literal():
    import ast
    tree = ast.parse(inspect.getsource(RI._gajjala_section).lstrip())
    lits = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
            and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)]
    assert lits == []


# ── the verifier's demo: a REAL detector read one bar before the break, on the shipped default ───────────────────
def test_real_detector_reads_print_the_body_words():
    F0 = FX.bf_aplus()
    r = D.bull_flag(F0)
    assert r["state"] == "aplus" and BR.stamped(r) and r.get(BR.CLOSE_KEY) is not None
    j = list(F0.t).index(r["entry_bar_t"])
    assert GT.state_label(r) == (BR.word("state_aplus", close=GT._px(F0.c[j]), trigger=GT._px(r["trigger"]))
                                 + f" · {U}")
    rr = D.bull_flag(F0, last=j - 1)
    assert rr["state"] == "forming" and rr["ready"] is True and BR.stamped(rr) and BR.CLOSE_KEY not in rr
    assert GT.state_label(rr) == f"forming — ready: the next bar that closes above {GT._px(rr['trigger'])} · {U}"
    assert GT.plan_text(rr).startswith(f"Entry on a close above {GT._px(rr['trigger'])} · stop ")
    with BR.using(BR.WICK):
        w = D.bull_flag(F0, last=j - 1)
    assert not BR.stamped(w)
    assert GT.state_label(w) == f"forming — ready: the next bar over {GT._px(w['trigger'])} · {U}"   # NEGATIVE
    assert GT.plan_text(w).startswith(f"Entry above {GT._px(w['trigger'])} · stop ")


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────
FILES = (GT, EM, BS, RI)


@pytest.mark.parametrize("mod", FILES, ids=lambda m: m.__name__)
def test_NEGATIVE_no_body_sentence_is_retyped_outside_break_rule(mod):
    src = inspect.getsource(mod)
    for key, text in BR.WORDS.items():
        head = text.split("{")[0].strip()
        if len(head) >= 20:
            assert head not in src, (mod.__name__, key)
    assert BR.RULES_LINE.split("{")[0] not in src


@pytest.mark.parametrize("mod", FILES, ids=lambda m: m.__name__)
def test_NEGATIVE_no_bare_is_body_call(mod):
    assert not re.search(r"(?<![A-Za-z_])is_body\(", inspect.getsource(mod))


def test_legacy_literals_stay_in_place():
    tab = inspect.getsource(GT)
    for lit in ('PLAN_ENTRY_HEAD = "Entry above"', 'f"BUY > {tx}" if entry else f"TRIGGER {tx}"',
                "(GG's entry)", "forming — ready: the next bar over", "price traded through the trigger and the bar"):
        assert lit in tab, lit
    em = inspect.getsource(EM)
    assert '"ready": "ready — the next bar over the trigger is the entry"' in em
    assert re.search(r'^\s+f?"traded over its trigger', inspect.getsource(BS), re.M)


def test_NEGATIVE_no_b_word_and_reversal_wording_in_the_new_words():
    for text in list(BR.WORDS.values()) + [BR.rules_line()]:
        assert not re.search("b" + "ounc", text, re.I)
