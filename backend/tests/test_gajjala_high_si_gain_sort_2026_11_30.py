"""🩳 High SI — every card, biggest gain today first (2026-11-30, SPEC sisort §3.1, WP be-gain).

Ajay 2026-11-30, verbatim: "Can you show all cards on SI tab please by deafult no filter view for # of cards.." · "Also
sort them my percentage gain in a day or over night the most gained one currently in the day..".

Order on 🩳 only: his 🔒 close-out lift (11-24, kept outermost) → the biggest gain today (the latest print against the
prior regular close — run._row_from_snapshot, the scanner's own formula — off the route's ONE live fan-out) → no % last →
volume ↓, float ↑, symbol; then the cut; then 🚫 last (broker_bottom unchanged). One clock per GET: a read that answered
→ live % only (a missed name → no %, last, said); a read that failed → the pass's stored %, said. A split executed on
the session (the house split reads: the scanner hold-out + the share-basis splits) → no %, last.

NEGATIVES: no reader → today's payload byte for byte and the split checks never read; every other sub → the reader is
never asked; membership unchanged; a 1:10 reverse split never ranks first; 🚫 still last; a partial / failed read is said.
Display order only. UNMEASURED.
"""
from __future__ import annotations

import inspect
import json
import math
import re
from pathlib import Path

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import high_si as HS
from chart_maps.gajjala import run as RUN
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from tests.test_gajjala_store import FakeColl, fake_store
from tests.test_gajjala_tab import scan_doc

import tests.test_gajjala_high_si_2026_11_23 as B

si, blk, fr, rdoc, S, PREV, NOW, at = B.si, B.blk, B.fr, B.rdoc, B.S, B.PREV, B.NOW, B.at
_no_override = B._no_override
HSUB = GC.HIGH_SI_SUB
S_ISO = S.isoformat()

# main's ORDER_NOTE literal (cf83c433), byte for byte — the 11-24 tests and every no-reader build compare against it
MAIN_ORDER_NOTE = ("🩳 a name whose 🔒 Reg SHO close-out date is still counting or was reached on the latest list first, "
                   "the nearest date first (his word 2026-11-24) · "
                   "then today's volume, then the lowest float (his word for every Gajjala card) · a name with no "
                   "stored volume today goes last")


# ── builders ────────────────────────────────────────────────────────────────────────────────────────────────────
def ms(hh, mm, d=S):
    return int(at(hh, mm, d).timestamp() * 1000)


def live(price, prev, *, d=S, hh=12, mm=55):
    """A hand-built `bulk_live_prices` row."""
    return {"price": price, "change_pct": None, "volume": 1e6, "last_trade_price": price,
            "last_trade_ts_ms": ms(hh, mm, d), "prev_day_close": prev, "low": None, "open": None, "high": None}


def pct_live(g):
    """A live row whose % off the house formula is `g`."""
    return live(round(1 + g / 100, 6), 1.0)


def name(sym):
    """A listed High name (15 % on the record's float, 14.29 % on the card's)."""
    return blk(sym, 300000, 2000000), fr(2100000)


def split_blk(sym, when="executed", day=S_ISO):
    b, _f = name(sym)
    return dict(b, basis={"splits": [{"execution_date": day, "split_from": 10, "split_to": 1, "words": "1-for-10",
                                      "when": when}]})


def item(state="counting", day13="2026-11-27"):
    return {"state": "on", "stale": False, "short": "🔒", "run": {"state": state, "day13": day13}}


def sho(items, complete=True):
    return lambda now: {"items": items, "complete": complete, "sources": []}


def store2(syms, *, changes=None, volumes=None, held=()):
    changes, volumes = changes or {}, volumes or {}
    reads = [rdoc(s, fr(2100000)) for s in list(syms) + list(held)]
    scans = [scan_doc(s, day=S, change=changes.get(s, 40.0), volume=volumes.get(s, 2e6)) for s in syms]
    scans += [{"_id": f"{S_ISO}|{s}", "date": S_ISO, "symbol": s, "split_check": "held", "held": True} for s in held]
    scans += [scan_doc(s, day=PREV) for s in held]            # listed from the prior session, held out today (carried)
    return fake_store(**{ST.READS: FakeColl(reads), ST.SCAN: FakeColl(scans), ST.ALERTS: FakeColl([])})


class Reader:
    def __init__(self, ans=None, exc=None):
        self.calls, self.ans, self.exc = [], ans, exc

    def __call__(self, syms):
        self.calls.append(list(syms))
        if self.exc is not None:
            raise self.exc
        return self.ans


def tsyms(out):
    return [t["symbol"] for t in out["tiles"]]


def tile(out, sym):
    return next(t for t in out["tiles"] if t["symbol"] == sym)


def change_stat(t):
    return next((s["v"] for s in t["stats"] if s["k"] == "Change"), None)


# the 11-30 shape (§1.3): GOVX 🔒 +3.9 · HCAI +47.5 · CABO +41.5 · AEHL scan +29.9 / live −3.1 · RETO 🚫 +93.4 ·
# CARR a print dated the previous session (no % today)
NAMES = ("GOVX", "HCAI", "CABO", "AEHL", "RETO", "CARR")
LIVE = {"GOVX": pct_live(3.9), "HCAI": pct_live(47.5), "CABO": pct_live(41.5), "AEHL": pct_live(-3.1),
        "RETO": pct_live(93.4), "CARR": live(1.5, 1.0, d=PREV)}


@pytest.fixture
def six(si, monkeypatch):
    si["blocks"] = {s: name(s)[0] for s in NAMES}
    monkeypatch.setattr(HS, "_sho_payload", sho({"GOVX": item("counting", "2026-12-07")}))
    return si


def st6():
    return store2(NAMES, changes={"AEHL": 29.9})


# ── 1. the texts ────────────────────────────────────────────────────────────────────────────────────────────────
def test_order_note_is_byte_identical_to_main_and_the_gain_note_composes_the_head():
    assert HS.ORDER_NOTE == MAIN_ORDER_NOTE
    assert HS.ORDER_NOTE.startswith(HS.CLOSEOUT_ORDER_HEAD)
    assert HS.GAIN_ORDER_NOTE.startswith(HS.CLOSEOUT_ORDER_HEAD) and HS.GAIN_ORDER_NOTE != HS.ORDER_NOTE
    assert HS.GAIN_READS == ("ok", "partial", "failed")
    for k in ("CLOSEOUT_ORDER_HEAD", "GAIN_ORDER_NOTE", "GAIN_LIVE_UNREAD", "GAIN_LIVE_PARTIAL", "GAIN_READS",
              "split_today", "split_held", "gain_pct", "gain_map", "gain_order"):
        assert k in HS.__all__, k


def test_NEGATIVE_the_new_texts_carry_no_b_word_no_promise_and_no_digit_but_his_dates():
    for t in (HS.GAIN_ORDER_NOTE, HS.GAIN_LIVE_UNREAD, HS.GAIN_LIVE_PARTIAL, HS.CLOSEOUT_ORDER_HEAD):
        assert not B.B_WORD.search(t), t
        assert not re.search(r"\bbuy\b", t, re.I) and "squeeze" not in t.lower(), t
        assert not re.search(r"\d", re.sub(r"\d{4}-\d{2}-\d{2}", "", t)), t      # only "his word YYYY-MM-DD"


# ── 2. gain_order ───────────────────────────────────────────────────────────────────────────────────────────────
def R(*syms):
    return [{"symbol": s} for s in syms]


def test_gain_order_biggest_first_unknown_last_stable():
    rows = R("A", "B", "C", "D", "E")
    got = HS.gain_order(rows, {"A": 1.0, "B": None, "C": 47.5, "D": 1.0, "E": -3})
    assert [r["symbol"] for r in got] == ["C", "A", "D", "E", "B"]                # A / D tie keeps the order handed in
    assert [r["symbol"] for r in rows] == ["A", "B", "C", "D", "E"]                # input untouched


@pytest.mark.parametrize("junk", [float("nan"), float("inf"), float("-inf"), True, False, "12", None, [1], {}])
def test_NEGATIVE_gain_order_junk_is_unknown(junk):
    got = HS.gain_order(R("J", "K", "L"), {"J": junk, "K": -50.0})
    assert [r["symbol"] for r in got] == ["K", "J", "L"]


def test_NEGATIVE_gain_order_empty_and_junk_maps():
    assert HS.gain_order([], {"A": 1}) == []
    assert [r["symbol"] for r in HS.gain_order(R("A", "B"), None)] == ["A", "B"]
    assert [r["symbol"] for r in HS.gain_order(R("a", "B"), {"A": 2, "B": 1})] == ["a", "B"]   # symbol read upper


# ── 3. gain_pct — the ONE formula ───────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("row", [live(4.05, 3.0), live(1.5, 2.0), live(9.5, 1.0), live(2.0, 2.0, hh=7, mm=1),
                                 live(3.3, 2.2, hh=17, mm=45)])
def test_gain_pct_is_the_scanner_formula(row):
    want = RUN._row_from_snapshot("X", row, S_ISO)["change_pct"]
    assert HS.gain_pct("X", row, session_iso=S_ISO) == want and want is not None


@pytest.mark.parametrize("row", [
    live(4.0, 3.0, d=PREV),                                       # the print is dated the previous session (T6)
    live(4.0, 0), live(4.0, None),                                # no prior close — a day-1 listing (C8)
    live(float("nan"), 3.0), live(float("inf"), 3.0),
    {}, None, "junk", {"last_trade_price": 4.0},
])
def test_NEGATIVE_gain_pct_none(row):
    assert HS.gain_pct("X", row, session_iso=S_ISO) is None


# ── 4. split_today ──────────────────────────────────────────────────────────────────────────────────────────────
def test_split_today_executed_on_the_session():
    assert HS.split_today(split_blk("RS"), S_ISO) is True


@pytest.mark.parametrize("b", [
    split_blk("RS", when="upcoming"), split_blk("RS", day=PREV.isoformat()), name("RS")[0], None, "junk",
    {"basis": {"splits": "x"}}, {"basis": {"splits": [None, 3, "x", {"when": "executed"}]}}, {"basis": "x"},
    {"basis": {"splits": [{"when": "executed", "execution_date": S_ISO + "T00:00"}]}},
])
def test_NEGATIVE_split_today_false(b):
    assert HS.split_today(b, S_ISO) is False


# ── 5. split_held ───────────────────────────────────────────────────────────────────────────────────────────────
class SplitSt:
    def __init__(self, ans=None, exc=None):
        self.ans, self.exc, self.calls = ans, exc, []

    def split_checks(self, session):
        self.calls.append(session)
        if self.exc:
            raise self.exc
        return self.ans


def test_split_held_reads_held_names_only():
    st = SplitSt({"rs": "held", "OK": "ok", "BAD": "failed", "H2": "held", "": "held"})
    assert HS.split_held(st, S) == frozenset({"RS", "H2"}) and st.calls == [S]


@pytest.mark.parametrize("st", [None, SplitSt(exc=RuntimeError("mongo down")), SplitSt(["held"]), SplitSt(None)])
def test_NEGATIVE_split_held_empty(st):
    assert HS.split_held(st, S) == frozenset()


def test_split_held_on_the_real_store():
    st = store2(["OKAY"], held=("RS",))
    assert HS.split_held(st, S) == frozenset({"RS"})


# ── 6. gain_map ─────────────────────────────────────────────────────────────────────────────────────────────────
SCAN = {"A": {"change_pct": 29.9}, "B": {"change_pct": float("nan")}, "C": {"change_pct": 5.0}}


def scan_row(s):
    return SCAN.get(s, {})


def test_gain_map_no_reader_is_none_none():
    assert HS.gain_map(R("A"), None, session=S, scan_row=scan_row) == (None, None)


def test_gain_map_every_name_answered_is_ok_and_asks_once_with_all_names():
    rd = Reader({"A": pct_live(-3.1), "B": pct_live(2.0), "C": live(4.0, 3.0, d=PREV)})
    g, read = HS.gain_map(R("A", "B", "C"), rd, session=S, scan_row=scan_row)
    assert read == "ok" and rd.calls == [["A", "B", "C"]]
    assert g["A"] == pytest.approx(-3.1) and g["B"] == pytest.approx(2.0) and g["C"] is None


@pytest.mark.parametrize("rd", [Reader(exc=RuntimeError("tape down")), Reader(["A"]), Reader({}), Reader(None)])
def test_NEGATIVE_a_failed_read_serves_the_pass_percent_and_says_failed(rd):
    g, read = HS.gain_map(R("A", "B", "C", "D"), rd, session=S, scan_row=scan_row)
    assert read == "failed" and len(rd.calls) == 1
    assert g == {"A": 29.9, "B": None, "C": 5.0, "D": None}                         # NaN scan % → None


def test_NEGATIVE_a_name_missing_from_a_good_answer_is_none_not_its_scan_percent():
    g, read = HS.gain_map(R("A", "C"), Reader({"C": pct_live(1.0)}), session=S, scan_row=scan_row)
    assert read == "partial" and g["A"] is None and g["C"] == pytest.approx(1.0)


def test_NEGATIVE_split_rows_and_held_names_are_none_in_every_read_and_never_partial():
    rows = [{"symbol": "A", "split_today": True}, {"symbol": "H"}, {"symbol": "C"}]
    g, read = HS.gain_map(rows, Reader({"C": pct_live(1.0)}), session=S, scan_row=scan_row, held=frozenset({"H"}))
    assert read == "ok" and g == {"A": None, "H": None, "C": pytest.approx(1.0)}
    g, read = HS.gain_map(rows, Reader({"A": pct_live(850.0), "H": pct_live(850.0), "C": pct_live(1.0)}), session=S,
                          scan_row=scan_row, held=frozenset({"H"}))
    assert read == "ok" and g["A"] is None and g["H"] is None
    g, read = HS.gain_map(rows, Reader(exc=RuntimeError()), session=S, scan_row=scan_row, held=frozenset({"H"}))
    assert read == "failed" and g == {"A": None, "H": None, "C": 5.0}


def test_NEGATIVE_gain_map_no_rows_never_asks():
    rd = Reader({"A": pct_live(1.0)})
    assert HS.gain_map([], rd, session=S, scan_row=scan_row) == ({}, "ok") and rd.calls == []


# ── 7. build on 🩳 with a reader ────────────────────────────────────────────────────────────────────────────────
def test_build_gain_order_inside_the_closeout_lift(six):
    out = B.board(st6(), live_rows=Reader(LIVE))
    assert tsyms(out) == ["GOVX", "RETO", "HCAI", "CABO", "AEHL", "CARR"]            # 🔒 first, then gain, no % last
    assert out["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE


def test_build_closeout_name_at_plus_3_9_sits_above_plus_47_5(six):
    out = B.board(st6(), live_rows=Reader(LIVE))
    assert tsyms(out).index("GOVX") < tsyms(out).index("HCAI")


def test_build_two_closeout_dates_nearest_first_gain_inside_one_date(six, monkeypatch):
    monkeypatch.setattr(HS, "_sho_payload", sho({"GOVX": item("counting", "2026-12-07"),
                                                 "CABO": item("counting", "2026-12-07"),
                                                 "AEHL": item("reached", "2026-11-13")}))
    out = B.board(st6(), live_rows=Reader(LIVE))
    assert tsyms(out) == ["AEHL", "CABO", "GOVX", "RETO", "HCAI", "CARR"]


def test_build_a_1_for_10_reverse_split_on_the_basis_read_has_no_percent_and_goes_last(six):
    six["blocks"]["RSPL"] = split_blk("RSPL")
    st = store2(NAMES + ("RSPL",), changes={"AEHL": 29.9})
    out = B.board(st, live_rows=Reader(dict(LIVE, RSPL=live(9.5, 1.0))))          # prev close 1.00, print 9.50
    assert tsyms(out)[-2:] == ["CARR", "RSPL"] or tsyms(out)[-2:] == ["RSPL", "CARR"]
    assert tsyms(out).index("RSPL") > tsyms(out).index("AEHL")
    t = tile(out, "RSPL")
    assert t["gajjala"]["chips"]["change_pct"] is None and change_stat(t) is None
    assert out["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE                       # a split never makes it partial


def test_NEGATIVE_without_the_split_read_the_same_print_would_rank_first(six):
    six["blocks"]["RSPL"] = name("RSPL")[0]
    st = store2(NAMES + ("RSPL",), changes={"AEHL": 29.9})
    out = B.board(st, live_rows=Reader(dict(LIVE, RSPL=live(9.5, 1.0))))
    assert tsyms(out)[:2] == ["GOVX", "RSPL"]                                       # the guard is what moves it


def test_build_a_held_scanner_split_has_no_percent_and_goes_last(six):
    six["blocks"]["HELD"] = name("HELD")[0]
    st = store2(NAMES, changes={"AEHL": 29.9}, held=("HELD",))
    out = B.board(st, live_rows=Reader(dict(LIVE, HELD=live(9.5, 1.0))))
    assert "HELD" in tsyms(out) and tsyms(out).index("HELD") > tsyms(out).index("AEHL")
    t = tile(out, "HELD")
    assert t["gajjala"]["chips"]["change_pct"] is None and change_stat(t) is None


def test_build_broker_name_with_the_biggest_gain_still_last(six, monkeypatch):
    monkeypatch.setattr(ST, "broker_flags", lambda st: (("RETO",), False))
    out = B.board(st6(), live_rows=Reader(LIVE))
    assert tsyms(out) == ["GOVX", "HCAI", "CABO", "AEHL", "CARR", "RETO"]


def test_build_the_cut_keeps_the_closeout_name_and_the_top_gainer(six, monkeypatch):
    out = B.board(st6(), live_rows=Reader(LIVE), limit=2)
    assert tsyms(out) == ["GOVX", "RETO"]
    assert out["high_si"]["shown_text"] == HS.SHOWN_TEXT.format(lim=2, n=6)
    monkeypatch.setattr(ST, "broker_flags", lambda st: (("RETO",), False))
    out = B.board(st6(), live_rows=Reader(LIVE), limit=2)
    assert tsyms(out) == ["GOVX", "RETO"]                     # the cut runs first, then 🚫 last (broker_bottom unchanged)


def test_build_unknown_percent_last_before_broker(six, monkeypatch):
    monkeypatch.setattr(ST, "broker_flags", lambda st: (("HCAI",), False))
    out = B.board(st6(), live_rows=Reader(LIVE))
    assert tsyms(out)[-2:] == ["CARR", "HCAI"]


def test_build_the_card_prints_the_ranked_percent_not_the_stale_scan_percent(six):
    out = B.board(st6(), live_rows=Reader(LIVE))
    t = tile(out, "AEHL")
    assert t["gajjala"]["chips"]["change_pct"] == pytest.approx(-3.1) and change_stat(t) == GT._pct(-3.1) == "-3.1%"
    before = tile(B.board(st6()), "AEHL")                                           # NEGATIVE: no reader → the pass's %
    assert before["gajjala"]["chips"]["change_pct"] == 29.9 and change_stat(before) == "+29.9%"
    assert tile(out, "CARR")["gajjala"]["chips"]["change_pct"] is None and change_stat(tile(out, "CARR")) is None


def test_build_partial_read_is_said(six):
    out = B.board(st6(), live_rows=Reader({k: v for k, v in LIVE.items() if k != "HCAI"}))
    assert out["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE + HS.GAIN_LIVE_PARTIAL
    assert tsyms(out)[-2:] == ["CARR", "HCAI"] or tsyms(out)[-2:] == ["HCAI", "CARR"]
    assert tile(out, "HCAI")["gajjala"]["chips"]["change_pct"] is None              # not its scan % (one clock)


def test_build_failed_read_serves_the_pass_percent_and_says_so(six):
    out = B.board(st6(), live_rows=Reader(exc=RuntimeError("tape down")))
    assert out["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE + HS.GAIN_LIVE_UNREAD
    assert tsyms(out)[0] == "GOVX" and tile(out, "AEHL")["gajjala"]["chips"]["change_pct"] == 29.9
    assert set(tsyms(out)) == set(NAMES)


@pytest.mark.parametrize("pay,tail", [
    (lambda now: {"items": {}, "complete": False, "sources": []}, HS.ORDER_SHO_PARTIAL),
    (lambda now: (_ for _ in ()).throw(RuntimeError("down")), HS.ORDER_SHO_UNREAD),
])
def test_build_reg_sho_tails_compose_exactly_as_today(six, monkeypatch, pay, tail):
    monkeypatch.setattr(HS, "_sho_payload", pay)
    out = B.board(st6(), live_rows=Reader(LIVE))
    assert out["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE + tail
    out = B.board(st6(), live_rows=Reader(exc=RuntimeError()))
    assert out["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE + HS.GAIN_LIVE_UNREAD + tail
    assert B.board(st6())["high_si"]["order_note"] == HS.ORDER_NOTE + tail


# ── 8. NEGATIVES on build ───────────────────────────────────────────────────────────────────────────────────────
class NoSplitStore(ST.GajjalaStore):
    def split_checks(self, session):
        raise AssertionError("split_checks read without a reader")


def no_split_store():
    st = st6()
    st.__class__ = NoSplitStore
    return st


def test_NEGATIVE_no_reader_is_todays_payload_and_never_reads_split_checks(six):
    a = B.board(no_split_store())
    b = B.board(no_split_store(), live_rows=None)
    assert a == b
    assert a["high_si"]["order_note"] == HS.ORDER_NOTE
    assert tsyms(a) == ["GOVX", "AEHL", "CABO", "CARR", "HCAI", "RETO"]             # 🔒 then the house order


def test_NEGATIVE_every_other_sub_never_asks_the_reader(six):
    st = st6()
    for k, _e, _l in GC.SUBS:
        if k == HSUB:
            continue
        rd = Reader(LIVE)
        assert B.board(st, k, live_rows=rd) == B.board(st, k), k
        assert rd.calls == [], k


def test_NEGATIVE_membership_is_unchanged_by_the_reader(six):
    a, b = B.board(st6()), B.board(st6(), live_rows=Reader(LIVE))
    ha, hb = a["high_si"], b["high_si"]
    assert set(tsyms(a)) == set(tsyms(b)) and len(tsyms(a)) == len(tsyms(b))
    assert {k: v for k, v in ha.items() if k != "order_note"} == {k: v for k, v in hb.items() if k != "order_note"}
    assert (ha["n"], ha["n_read"], ha["counts_text"]) == (hb["n"], hb["n_read"], hb["counts_text"])
    ca = next(s for s in a["subs"] if s["key"] == HSUB)
    cb = next(s for s in b["subs"] if s["key"] == HSUB)
    assert ca == cb and ca["count"] == len(NAMES)


def test_NEGATIVE_the_evaluate_row_gains_one_key_and_si_track_copies_none_of_it():
    from chart_maps.gajjala import si_track as SIT
    reads = {"RSPL": rdoc("RSPL", fr(2100000)), "OKAY": rdoc("OKAY", fr(2100000))}
    ev = B.ev_of(reads, {"RSPL": split_blk("RSPL"), "OKAY": name("OKAY")[0]})
    by = {r["symbol"]: r for r in ev["rows"]}
    assert set(by["RSPL"]) == {"symbol", "read", "read_doc", "split_today"}
    assert by["RSPL"]["split_today"] is True and by["OKAY"]["split_today"] is False
    assert all("split_today" not in r["read"] for r in ev["rows"])
    assert "split_today" not in inspect.getsource(SIT)
    assert '"ev_read": r.get("read") or {}' in inspect.getsource(SIT.cohort)


def test_NEGATIVE_no_nan_reaches_the_payload(six):
    rd = Reader(dict(LIVE, HCAI=live(float("nan"), 1.0), CABO=live(float("inf"), 1.0)))
    out = B.board(st6(), live_rows=rd)
    json.dumps({"tiles": out["tiles"], "high_si": out["high_si"]}, default=str, allow_nan=False)
    for s in ("HCAI", "CABO"):
        assert tile(out, s)["gajjala"]["chips"]["change_pct"] is None
    assert out["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE


# ── 9. the route — ONE fan-out per GET ──────────────────────────────────────────────────────────────────────────
def _route(monkeypatch, st, sub, snap):
    from chart_maps import api as API
    from chart_maps import board as board_mod
    from tests.test_gajjala_tab import run_route
    snaps, attached = [], []

    def rec_snap(tiles):
        snaps.append([t.get("symbol") for t in tiles])
        return {t.get("symbol"): snap[t.get("symbol")] for t in tiles if t.get("symbol") in snap}

    monkeypatch.setattr(ST, "default", lambda: st)
    monkeypatch.setattr(GT, "_clock", lambda: NOW)
    monkeypatch.setattr(board_mod, "_live_snapshot", rec_snap)
    monkeypatch.setattr(board_mod, "attach_live_now", lambda tiles, out, live=None: attached.append(dict(live or {})))
    body = json.loads(run_route(API.chart_maps_gajjala(sub=sub, tf="", focus="", sort="",
                                                       limit=GC.TILE_LIMIT_DEFAULT, span="", email=None)).body)
    return body, snaps, attached


def test_route_high_si_one_fan_out_with_every_listed_name_and_the_now_line_reuses_it(six, monkeypatch):
    body, snaps, attached = _route(monkeypatch, st6(), HSUB, LIVE)
    assert len(snaps) == 1 and sorted(snaps[0]) == sorted(NAMES)                    # pre-cut, every listed name
    assert [t["symbol"] for t in body["tiles"]] == ["GOVX", "RETO", "HCAI", "CABO", "AEHL", "CARR"]
    assert len(attached) == 1 and set(attached[0]) == set(NAMES) & set(LIVE)
    assert body["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE


def test_route_high_si_the_now_line_gets_the_shown_tiles_only(six, monkeypatch):
    real = GT.build
    monkeypatch.setattr(GT, "build", lambda *a, **k: real(*a, **dict(k, limit=2)))
    body, snaps, attached = _route(monkeypatch, st6(), HSUB, LIVE)
    assert len(snaps) == 1 and len(snaps[0]) == len(NAMES)
    assert [t["symbol"] for t in body["tiles"]] == ["GOVX", "RETO"]
    assert set(attached[0]) == {"GOVX", "RETO"}


def test_NEGATIVE_route_other_sub_one_fan_out_over_the_shown_tiles_as_before(six, monkeypatch):
    body, snaps, attached = _route(monkeypatch, st6(), GC.DEFAULT_SUB, LIVE)
    shown = [t["symbol"] for t in body["tiles"]]
    if shown:
        assert snaps == [shown]
    else:
        assert snaps == [] and attached == []


def test_NEGATIVE_route_high_si_with_a_dead_tape_still_one_call_and_the_pass_percent(six, monkeypatch):
    body, snaps, attached = _route(monkeypatch, st6(), HSUB, {})
    assert len(snaps) == 1 and attached == [{}]
    assert body["high_si"]["order_note"] == HS.GAIN_ORDER_NOTE + HS.GAIN_LIVE_UNREAD


# ── 10. source guards ───────────────────────────────────────────────────────────────────────────────────────────
ROOT = Path(HS.__file__).resolve().parents[2]


def _code(src):
    return re.sub(r"#.*", "", src)


def test_SOURCE_GUARD_no_other_module_names_the_gain_order():
    files = [ROOT / "chart_maps/gajjala/high_si_cross.py", ROOT / "chart_maps/gajjala/run.py",
             *sorted((ROOT / "push").glob("*.py"))]
    for p in files:
        src = p.read_text(encoding="utf-8")
        for w in ("gain_order", "gain_map", "split_held", "gain_pct", "split_today"):
            assert not re.search(r"\b%s\b" % w, src), (p.name, w)          # run.py's `_reg_gain_pct` is its own word
        # run.py already owns a LOCAL `live_rows = {…}` (the pass's carried rows, main cf83c433: one assignment + one
        # keyword hand-on to its own alert step) — pinned at exactly those two; anything new = the pass reaching the 🩳 gain
        n = len(re.findall(r"\blive_rows\b", src))
        assert n == (3 if p.name == "run.py" else 0), (p.name, n)


def test_SOURCE_GUARD_high_si_fetches_nothing_and_never_slices_a_date():
    src = Path(HS.__file__).read_text(encoding="utf-8")
    for bad in ("bulk_snapshot", "requests", "[:10]", "_live_rows(", "bulk_live_prices"):
        assert bad not in src, bad
    assert "_row_from_snapshot(" in inspect.getsource(HS.gain_pct)
    assert ".split_checks(" in inspect.getsource(HS.split_held)
    assert "basis_of(" in inspect.getsource(HS.split_today)
    blk_src = inspect.getsource(HS.block)
    assert 0 <= blk_src.index("rows = gain_order(rows, gain)") < blk_src.index("rows = closeout_order(rows, sho_items)")
    assert '"split_today": split_today(' in inspect.getsource(HS.evaluate)


def test_SOURCE_GUARD_tab_passes_the_reader_to_the_high_si_block_only_and_keeps_the_tiles_line():
    tab = Path(GT.__file__).read_text(encoding="utf-8")
    assert tab.count("live_rows=live_rows") == 1
    i = tab.index("live_rows=live_rows")
    assert tab.rfind("HS.block", 0, i) > tab.rfind("blk = _soft(", 0, i) - 1 > 0
    assert ('        out["tiles"] = broker_bottom((blk or {}).pop("_tiles", [])[:lim], order_flags)\n'
            '        out["empty_note"] = None if blk else HS.FAULT_TEXT') in tab


def test_SOURCE_GUARD_api_one_snapshot_reuse_path():
    from chart_maps import api as API
    src = inspect.getsource(API.chart_maps_gajjala)
    assert src.count("live_rows=_hs_live") == 1 and src.count("_live_snapshot(") == 2
    assert 'if hs["asked"]:' in src


def test_finite_helpers_never_raise():
    assert HS._gain_val(True) is None and HS._gain_val("3") is None and HS._gain_val(math.nan) is None
    assert HS._gain_val(3) == 3.0 and HS._gain_val(-2.5) == -2.5
