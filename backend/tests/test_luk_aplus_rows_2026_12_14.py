"""chart_maps/luk/aplus_rows.py — 🥇 Luk's A+ as rows for the 🅰️ Past A+ page (spec lukaplus rev 2 §3.1, be-luk,
2026-12-14). Display only; Mongo reads only; Luk stays shadow.

Ajay 2026-12-14: "did the A+ scans finish are we adding tags now if the A+ is based on  Gajjals vs Stock fessor and also
can you pull A+ from Luks also please"
Ajay 2026-12-14: "Add Luks"

Every store is the in-memory FakeColl set (tests/conftest.py refuses a real MongoClient); every graded doc is built by
the REAL `ledger.fill` + `ledger.walk` over SYNTHETIC bars. NEGATIVES are marked.
"""
from __future__ import annotations

import ast
import inspect
import logging
import math
import re
import textwrap
from datetime import date

import pytest

from chart_maps.gajjala import store as GS
from chart_maps.luk import aplus_rows as AR
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from chart_maps.luk import store as LS
from tests.test_gajjala_store import FakeColl
from tests.test_luk_ledger import D, D2, D3, D4, PRE, _ledger_doc, alert_doc, bar, day, et, flat, merge, row_for

B_WORD = re.compile("b" + "ounc", re.I)
EDGE = re.compile(r"\bedge\b", re.I)
WIN = [D, D2, D3, D4]


@pytest.fixture(autouse=True)
def _full_window(monkeypatch):
    """These tests grade rows across the whole synthetic window; the 2026-12-15 last-3-sessions trim (AR.KEEP_SESSIONS,
    Ajay "yes") is pinned on its own in test_luk_aplus_trim_2026_12_15.py."""
    monkeypatch.setattr(AR, "KEEP_SESSIONS", 99)


def store_of(alerts=(), ledger=(), fail_alerts=False, fail_ledger=False):
    colls = {n: FakeColl() for n in LS.LOGICAL}
    colls[GS.ALERTS] = FakeColl(list(alerts), fail=fail_alerts)
    colls[GS.LEDGER] = FakeColl(list(ledger), fail=fail_ledger)
    colls[LS.SCREENS_KEY] = FakeColl()
    return LS.LukStore(colls=colls)


def pre_bars(d):
    """Before the fill: flat under the trigger (10.00) and above the stop (9.50)."""
    return flat(d, (9, 30), (10, 5), 9.95)


def graded(alert, days) -> tuple:
    """(luk_ledger doc, fill, walk) — the REAL fill on the alert day's bars, then the REAL walk over `days`."""
    row = row_for(alert)
    f = LL.fill(row, days[0]["bars"])
    assert f is not None and f["entry"] == "filled"
    w = LL.walk(row, f, days)
    return _ledger_doc(alert, f, w), f, w


def stopped_days(d=D):
    """Fill 10.00 at 10:06 · best high 10.80 at 10:30 · stop 9.50 at 11:00 (its own high 10.40 is under the best)."""
    bars = merge(pre_bars(d), [bar(d, 10, 6, 10.0, 10.3, 9.9, 10.2), bar(d, 10, 30, 10.2, 10.8, 10.1, 10.5),
                               bar(d, 11, 0, 10.4, 10.4, 9.4, 9.5)])
    return [day(d, bars, 9.5, 10.0)]


def ema_days():
    """Held three sessions: fill 10.00 · best high 11.20 on D2 · D3 closes 10.25 under its 9 EMA 10.40."""
    return [day(D, merge(pre_bars(D), [bar(D, 10, 6, 10.0, 10.3, 9.9, 10.2), bar(D, 10, 30, 10.2, 10.6, 10.1, 10.5)]),
                10.5, 10.1),
            day(D2, [bar(D2, 10, 0, 10.5, 11.2, 10.4, 10.9)], 10.9, 10.3),
            day(D3, [bar(D3, 10, 0, 10.8, 10.9, 10.2, 10.25)], 10.25, 10.4)]


def open_days():
    """Fill 10.00 · best high 10.90 on D2 · both closes above the 9 EMA → open, r_now from the last close 10.80."""
    return [day(D, merge(pre_bars(D), [bar(D, 10, 6, 10.0, 10.3, 9.9, 10.2), bar(D, 10, 30, 10.2, 10.7, 10.1, 10.6)]),
                10.6, 10.2),
            day(D2, [bar(D2, 10, 0, 10.6, 10.9, 10.5, 10.8)], 10.8, 10.4)]


def gap_days():
    """A gap fill: the 10:06 bar OPENS 10.40 over the 10.00 trigger → fill 10.40 · best high 11.00 · 9 EMA exit."""
    return [day(D, merge(pre_bars(D), [bar(D, 10, 6, 10.4, 10.6, 10.3, 10.5), bar(D, 10, 30, 10.5, 11.0, 10.4, 10.6)]),
                10.6, 10.2),
            day(D2, [bar(D2, 10, 0, 10.6, 10.7, 10.0, 10.1)], 10.1, 10.3)]


def negative_best_days():
    """Fill 10.00 on a 10.05 high; nothing after the fill minute trades over 9.98; D closes 9.80 under its 9 EMA."""
    return [day(D, merge(pre_bars(D), [bar(D, 10, 6, 10.0, 10.05, 9.9, 9.95), bar(D, 10, 30, 9.95, 9.98, 9.7, 9.8)]),
                9.8, 10.0)]


def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from strings(v)


def assert_ring_types(r):
    """§3.0 types."""
    assert tuple(r) == AR.RING_KEYS
    assert isinstance(r["date"], str) and date.fromisoformat(r["date"][:10])
    assert isinstance(r["result"], str) and r["result"]
    for k in ("detail", "setup_label", "rang_text"):
        assert isinstance(r[k], str), k
    for k in ("id", "at_et", "setup", "line", "state"):
        assert r[k] is None or isinstance(r[k], str), k
    for k in ("trigger", "best_pct", "best_r"):
        assert r[k] is None or (isinstance(r[k], float) and not isinstance(r[k], bool) and math.isfinite(r[k])), k
    assert r["sessions"] is None or (isinstance(r["sessions"], int) and not isinstance(r["sessions"], bool)
                                     and r["sessions"] >= 0)
    assert isinstance(r["graded"], bool)


# ── the contract and the words ───────────────────────────────────────────────────────────────────────────────────
def test_frozen_contract_and_identity():
    assert AR.READ_KEYS == ("key", "tag", "name", "state", "fault_text", "empty_text", "tag_title", "rule_text",
                            "best_span", "names")
    assert AR.STATES == ("ok", "fault")
    assert AR.RING_KEYS == ("id", "date", "at_et", "setup", "setup_label", "trigger", "line", "rang_text", "state",
                            "graded", "result", "detail", "best_pct", "best_r", "sessions")
    assert (AR.KEY, AR.TAG, AR.NAME) == (LC.LUK_TAB, "🥇", "Luk")
    assert AR.TAG == LC.LUK_TAB_LABEL.split(" ", 1)[0]
    assert AR.FAULT_TEXT == "🥇 Luk's A+ could not be read this time — the 🚩 Gajjala names, dates and order are right."
    assert AR.EMPTY_TEXT == "No 🥇 Luk A+ recorded in these sessions."


def test_joint_with_the_neutral_seam_when_it_exists():
    AS = pytest.importorskip("chart_maps.aplus_sources")
    assert (AS.READ_KEYS, AS.STATES, AS.RING_KEYS) == (AR.READ_KEYS, AR.STATES, AR.RING_KEYS)
    assert AS.FAULT_TEXT.format(tag=AR.TAG, name=AR.NAME) == AR.FAULT_TEXT
    assert AS.EMPTY_TEXT.format(tag=AR.TAG, name=AR.NAME) == AR.EMPTY_TEXT
    assert ("chart_maps.luk.aplus_rows", AR.KEY, AR.TAG, AR.NAME) in AS.ADAPTERS


def test_c4_rule_and_span_words():
    rule = AR.rule_text()
    for words in ("regular session", "every session held", "still be a loss"):
        assert words in AR.RULE_TEXT and words in rule
    assert "regular session only" in AR.BEST_SPAN
    assert "since 2026-11-01" in rule and "below the 9 EMA" in rule
    assert "from A+" not in rule and "UNMEASURED" in rule


def test_tag_title_follows_the_mode_at_call_time(monkeypatch):
    assert LC.LUK_PUSH_MODE == "shadow"
    assert AR.tag_title() == AR.TAG_TITLE_SHADOW and "never sent to your phone" in AR.tag_title()
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "live")
    assert AR.tag_title() == AR.TAG_TITLE_LIVE
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "Live")                 # NEGATIVE: anything but exactly "live"
    assert AR.tag_title() == AR.TAG_TITLE_SHADOW


# ── best_pct: the unit conversion of the walk's own best R ──────────────────────────────────────────────────────
@pytest.mark.parametrize("days_fn,high,fill_px", [(stopped_days, 10.8, 10.0), (ema_days, 11.2, 10.0),
                                                  (open_days, 10.9, 10.0), (gap_days, 11.0, 10.4),
                                                  (negative_best_days, 9.98, 10.0)])
def test_best_pct_equals_the_walks_own_high_against_the_trigger(days_fn, high, fill_px):
    a = alert_doc()
    doc, f, w = graded(a, days_fn())
    assert f["fill_px"] == pytest.approx(fill_px)
    row = row_for(a)
    ring = AR.read([D, D2, D3], store=store_of([a], [doc]))["names"]["ABC"][0]
    want = (high - row["trigger"]) / row["trigger"] * 100
    assert ring["best_pct"] == pytest.approx(want, abs=0.01)
    assert ring["best_pct"] == AR.best_pct(row["trigger"], row["r_usd"], f["fill_px"], w["best_r"])
    assert ring["best_r"] == pytest.approx(w["best_r"])


def test_a_gap_fill_starts_above_zero_and_a_negative_best_stays_negative():
    a = alert_doc()
    gap = AR.read([D, D2], store=store_of([a], [graded(a, gap_days())[0]]))["names"]["ABC"][0]
    neg = AR.read([D], store=store_of([a], [graded(a, negative_best_days())[0]]))["names"]["ABC"][0]
    assert gap["best_pct"] == pytest.approx(10.0) and gap["result"] == "closed −0.6R"
    assert neg["best_pct"] == pytest.approx(-0.2) and neg["best_pct"] < 0 and neg["result"] == "closed −0.4R"


@pytest.mark.parametrize("args", [
    (float("nan"), 0.5, 10.0, 1.0), (10.0, float("inf"), 10.0, 1.0), (10.0, 0.5, float("-inf"), 1.0),
    (10.0, 0.5, 10.0, float("nan")), (0, 0.5, 10.0, 1.0), (-10.0, 0.5, 10.0, 1.0), (10.0, 0, 10.0, 1.0),
    (10.0, -0.5, 10.0, 1.0), (None, 0.5, 10.0, 1.0), (10.0, 0.5, None, 1.0), (10.0, 0.5, 10.0, None),
    (True, 0.5, 10.0, 1.0), (10.0, 0.5, 10.0, True), ("x", 0.5, 10.0, 1.0)])
def test_NEGATIVE_best_pct_is_none_on_junk_or_a_non_positive_trigger_or_R(args):
    assert AR.best_pct(*args) is None


def test_best_pct_rounding_is_the_transport_rounding():
    assert AR.best_pct(10.0, 0.5, 10.0, 1.6) == 8.0
    assert AR.best_pct(3.0, 0.7, 3.1, 1.23456) == round(((3.1 - 3.0) + 1.23456 * 0.7) / 3.0 * 100, AR.PCT_ROUND)


# ── rings: Luk's own words, byte-equal to ledger.cells ──────────────────────────────────────────────────────────
def test_graded_rows_carry_lucks_own_words_byte_equal_to_cells():
    a1, a2, a3 = alert_doc(sym="STP"), alert_doc(sym="EMA", setup="inside_day_pdh"), \
        alert_doc(sym="OPN", setup="opening_range_high")
    docs = [graded(a1, stopped_days())[0], graded(a2, ema_days())[0], graded(a3, open_days())[0]]
    names = AR.read(WIN, store=store_of([a1, a2, a3], docs))["names"]
    assert sorted(names) == ["EMA", "OPN", "STP"]
    for a, doc in zip((a1, a2, a3), docs):
        row = row_for(a)
        c = LL.cells(row, doc)
        (r,) = names[row["symbol"]]
        assert_ring_types(r)
        assert (r["id"], r["date"], r["at_et"], r["setup"], r["line"]) == (row["id"], row["date"], row["at_et"],
                                                                          row["setup"], row["line"])
        assert r["setup_label"] == LL.setup_label(row["setup"]) and r["rang_text"] == c["rang_text"]
        assert r["state"] == c["state"] == LL.state_of(row, doc) and r["graded"] is True
        assert r["detail"] == " · ".join(x for x in (c["fill_text"], c["exit_text"], c["flags_text"]) if x)
        assert r["best_r"] == c["best_r"] and r["sessions"] == c["sessions"]
    assert names["STP"][0]["result"] == "stopped " + LL._r_text(-1.0) == "stopped −1.0R"
    assert names["EMA"][0]["result"] == "closed " + LL._r_text(0.5) == "closed +0.5R"
    assert names["OPN"][0]["result"] == "open " + LL._r_text(1.6) == "open +1.6R"
    assert names["STP"][0]["detail"] == "filled 10.00 at 10:06 · stopped 11:00 · −1.0R"


def test_sessions_is_the_walks_own_count_on_a_row_held_three_sessions():
    a = alert_doc()
    doc, _, w = graded(a, ema_days())
    assert w["sessions"] == 3 and w["exit"] == "ema9_close"
    (r,) = AR.read(WIN, store=store_of([a], [doc]))["names"]["ABC"]
    assert r["sessions"] == w["sessions"] == 3 and "3 sessions" in r["detail"]


def test_newest_ring_first_and_two_setups_of_one_name_on_one_day_are_two_rings():
    a_old = alert_doc(d=D)
    a_new = alert_doc(d=D3, at=et(D3, 11, 0))
    a_new2 = alert_doc(d=D3, setup="opening_range_high", at=et(D3, 10, 0))
    names = AR.read(WIN, store=store_of([a_old, a_new, a_new2]))["names"]
    assert list(names) == ["ABC"]
    rings = names["ABC"]
    assert [(r["date"], r["setup"]) for r in rings] == [(D3.isoformat(), "pullback_reversal"),
                                                       (D3.isoformat(), "opening_range_high"),
                                                       (D.isoformat(), "pullback_reversal")]
    assert len({r["id"] for r in rings}) == 3


# ── C6: the join ─────────────────────────────────────────────────────────────────────────────────────────────────
def _card_trades_join(stored):
    """The dict `ledger.card_trades` builds — its own `docs = …` expression, lifted from its source and evaluated."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(LL.card_trades)))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == ["docs"]:
            return eval(compile(ast.Expression(node.value), "<card_trades join>", "eval"), {"stored": stored})
    raise AssertionError("card_trades no longer builds `docs`")


def test_c6_three_graded_rows_of_three_states_each_carry_their_own_grade():
    s1 = alert_doc(sym="ABC", setup="pullback_reversal")
    s2 = alert_doc(sym="ABC", setup="opening_range_high", at=et(D, 10, 0, 5))
    s3 = alert_doc(sym="XYZ", setup="inside_day_pdh")
    docs = [graded(s1, stopped_days())[0], graded(s2, open_days())[0], graded(s3, ema_days())[0]]
    st = store_of([s1, s2, s3], docs)
    names = AR.read(WIN, store=st)["names"]
    by_id = {r["id"]: r for rings in names.values() for r in rings}
    assert {r["result"] for r in by_id.values()}.isdisjoint({LL.PENDING_TEXT})
    assert by_id[row_for(s1)["id"]]["state"] == "stopped"
    assert by_id[row_for(s2)["id"]]["state"] == "open"                 # no bleed between two setups of one name
    assert by_id[row_for(s3)["id"]]["state"] == "ema9_close"
    trades = LL.card_trades(st, D)
    for a in (s1, s2, s3):
        row = row_for(a)
        assert trades[(row["symbol"], row["setup"])]["state"] == by_id[row["id"]]["state"]


def test_c6_grades_is_the_dict_card_trades_builds_from_the_same_docs():
    a = alert_doc()
    doc = graded(a, stopped_days())[0]
    stored = [doc, {"_id": None, "x": 1}, {"no_id": 1}, "junk", None, 7, dict(doc, _id="other|id")]
    got = AR.grades(stored)
    assert got == _card_trades_join(stored)
    assert set(got) == {doc["_id"], "other|id"}


def test_NEGATIVE_c6_a_doc_stored_under_another_rows_id_grades_that_row_only():
    a_abc, a_xyz = alert_doc(sym="ABC"), alert_doc(sym="XYZ")
    abc_doc = graded(a_abc, stopped_days())[0]
    misfiled = dict(abc_doc, _id=row_for(a_xyz)["id"])                  # ABC's fields, XYZ's id
    names = AR.read(WIN, store=store_of([a_abc, a_xyz], [misfiled]))["names"]
    assert names["XYZ"][0]["state"] == "stopped" and names["XYZ"][0]["graded"] is True
    assert names["ABC"][0]["result"] == LL.PENDING_TEXT and names["ABC"][0]["graded"] is False


def test_NEGATIVE_c6_docs_and_rows_present_but_zero_joined_logs_the_tripwire_once(caplog):
    a = alert_doc()
    stray = dict(graded(a, stopped_days())[0], _id="2026-11-02|ZZZ|pullback_reversal|aplus")
    with caplog.at_level(logging.WARNING, logger="chart_maps.luk.aplus_rows"):
        out = AR.read(WIN, store=store_of([a], [stray]))
    hits = [r for r in caplog.records if "0 joined" in r.getMessage()]
    assert len(hits) == 1 and hits[0].getMessage() == "luk aplus_rows: 1 rows, 1 grades, 0 joined"
    assert out["state"] == "ok" and out["names"]["ABC"][0]["result"] == LL.PENDING_TEXT


def test_NEGATIVE_one_joined_row_never_trips_the_wire(caplog):
    a, b = alert_doc(sym="ABC"), alert_doc(sym="XYZ")
    with caplog.at_level(logging.WARNING, logger="chart_maps.luk.aplus_rows"):
        AR.read(WIN, store=store_of([a, b], [graded(a, stopped_days())[0]]))
    assert not [r for r in caplog.records if "0 joined" in r.getMessage()]


# ── NEGATIVES: ungraded and not-filled rows ─────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_ledger_doc_is_not_graded_yet():
    (r,) = AR.read(WIN, store=store_of([alert_doc()]))["names"]["ABC"]
    assert_ring_types(r)
    assert (r["state"], r["result"], r["graded"], r["best_pct"], r["best_r"]) == (
        "pending", "not graded yet", False, None, None)


def test_NEGATIVE_a_doc_of_another_grade_version_is_not_graded_yet():
    a = alert_doc()
    doc = dict(graded(a, stopped_days())[0], version=LC.LUK_GRADE_VERSION + 1)
    (r,) = AR.read(WIN, store=store_of([a], [doc]))["names"]["ABC"]
    assert (r["result"], r["graded"], r["best_pct"]) == (LL.PENDING_TEXT, False, None)


def test_NEGATIVE_no_entry_no_plan_no_risk_and_no_alert_time_words():
    ne = alert_doc(sym="NOE")
    np_ = alert_doc(sym="NPL", trig=None)
    nr = alert_doc(sym="NRK", trig=9.5, stop=9.5)
    nt = alert_doc(sym="NTM")
    nt.pop("at")
    led = [_ledger_doc(ne, {"entry": "no_entry"}, None)]
    names = AR.read(WIN, store=store_of([ne, np_, nr, nt], led))["names"]
    got = {s: (rs[0]["state"], rs[0]["result"], rs[0]["graded"], rs[0]["best_pct"]) for s, rs in names.items()}
    assert got == {"NOE": ("no_entry", "no entry", True, None), "NPL": ("no_plan", "no plan", True, None),
                   "NRK": ("no_risk", "no plan", True, None), "NTM": ("no_time", "no alert time", False, None)}
    assert names["NOE"][0]["detail"] == LL.NO_ENTRY_TEXT
    assert names["NTM"][0]["at_et"] is None
    for rs in names.values():
        assert_ring_types(rs[0])


def test_NEGATIVE_stopped_in_the_fill_minute_has_no_best_high():
    a = alert_doc()
    days = [day(D, merge(pre_bars(D), [bar(D, 10, 6, 10.0, 10.3, 9.4, 9.5)]), 9.5, 10.0)]
    doc, _, w = graded(a, days)
    assert w["exit"] == "stop" and w["best_r"] is None
    (r,) = AR.read(WIN, store=store_of([a], [doc]))["names"]["ABC"]
    assert r["state"] == "stopped" and r["result"] == "stopped −1.0R" and r["best_pct"] is None


@pytest.mark.parametrize("c,want", [
    ({"state": "stopped", "r": None}, "stopped"), ({"state": "ema9_close", "r": None}, "closed"),
    ({"state": "open", "r_now": None}, "open"), ({"state": "open", "r_now": -0.3}, "open −0.3R"),
    ({"state": "pending"}, "not graded yet"), ({"state": "weird"}, "grade not readable"), ({}, "grade not readable")])
def test_result_text_edges(c, want):
    assert AR.result_text(c) == want


# ── NEGATIVES: the window and the record start ──────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_claim_one_session_before_the_window_is_absent():
    out = AR.read([D2, D3, D4], store=store_of([alert_doc(d=D)]))
    assert out["state"] == "ok" and out["names"] == {}


def test_NEGATIVE_a_claim_dated_before_luk_record_from_is_absent():
    out = AR.read([PRE, D], store=store_of([alert_doc(sym="OLD", d=PRE), alert_doc(sym="NEW", d=D)]))
    assert list(out["names"]) == ["NEW"]


def test_NEGATIVE_record_from_moved_inside_the_window_clips_the_earlier_claim(monkeypatch):
    monkeypatch.setattr(LC, "LUK_RECORD_FROM", D2.isoformat())
    out = AR.read([D, D2], store=store_of([alert_doc(sym="EARLY", d=D), alert_doc(sym="LATE", d=D2)]))
    assert list(out["names"]) == ["LATE"]
    assert "since " + D2.isoformat() in out["rule_text"]


# ── NEGATIVES: faults — never raise, never an empty "ok" ─────────────────────────────────────────────────────────
def _assert_fault(out):
    assert tuple(out) == AR.READ_KEYS
    assert out["state"] == "fault" and out["names"] == {} and out["fault_text"] == AR.FAULT_TEXT
    assert (out["key"], out["tag"], out["name"]) == ("luk", "🥇", "Luk")


def test_NEGATIVE_luk_alerts_unreadable_is_a_fault():
    _assert_fault(AR.read(WIN, store=store_of([alert_doc()], fail_alerts=True)))


def test_NEGATIVE_alert_rows_none_is_a_fault(monkeypatch):
    st = store_of([alert_doc()])
    monkeypatch.setattr(st, "alert_rows", lambda days: None)
    _assert_fault(AR.read(WIN, store=st))


def test_NEGATIVE_ledger_docs_none_is_a_fault():
    _assert_fault(AR.read(WIN, store=store_of([alert_doc()], fail_ledger=True)))


class _Boom:
    def alert_rows(self, days):
        raise RuntimeError("mongo gone")

    def ledger_docs(self, days):
        raise RuntimeError("mongo gone")


class _BoomLedger:
    def alert_rows(self, days):
        return [alert_doc()]

    def ledger_docs(self, days):
        raise KeyError("x")


@pytest.mark.parametrize("st", [_Boom(), _BoomLedger(), object()])
def test_NEGATIVE_a_raising_store_is_a_fault_never_a_raise(st):
    _assert_fault(AR.read(WIN, store=st))


def test_NEGATIVE_a_junk_window_is_a_fault_never_a_raise():
    _assert_fault(AR.read(None, store=store_of([alert_doc()])))


def test_NEGATIVE_the_default_store_is_used_and_its_fault_is_a_fault(monkeypatch):
    seen = []

    def default():
        seen.append(1)
        return _Boom()
    monkeypatch.setattr(LS, "default", default)
    _assert_fault(AR.read(WIN))
    assert seen == [1]


def test_NEGATIVE_a_row_whose_cells_raise_is_kept_as_grade_not_readable(monkeypatch):
    bad, good = alert_doc(sym="BAD"), alert_doc(sym="GUD")
    led = [graded(bad, stopped_days())[0], graded(good, stopped_days())[0]]
    real = LL.cells
    bad_id = row_for(bad)["id"]

    def cells(row, doc):
        if row["id"] == bad_id:
            raise ValueError("odd doc")
        return real(row, doc)
    monkeypatch.setattr(LL, "cells", cells)
    out = AR.read(WIN, store=store_of([bad, good], led))
    assert out["state"] == "ok"
    (b,) = out["names"]["BAD"]
    assert_ring_types(b)
    assert (b["result"], b["graded"], b["best_pct"], b["detail"]) == ("grade not readable", False, None, "")
    assert b["id"] == bad_id and b["rang_text"] == LL.rang_text(row_for(bad))
    assert out["names"]["GUD"][0]["result"] == "stopped −1.0R"


def test_NEGATIVE_a_float_r_that_cannot_be_read_is_grade_not_readable():
    a = alert_doc()
    doc = graded(a, ema_days())[0]
    doc["walk"]["r"] = "not a number"                                   # cells() does float(w["r"]) on a 9 EMA exit
    (r,) = AR.read(WIN, store=store_of([a], [doc]))["names"]["ABC"]
    assert r["result"] == "grade not readable" and r["graded"] is False and r["best_pct"] is None


def test_NEGATIVE_ring_of_never_raises_on_junk():
    for row, doc in ((None, None), ({}, None), ({"id": "x"}, {"version": "?"}), ("junk", 5)):
        r = AR.ring_of(row, doc)
        assert tuple(r) == AR.RING_KEYS and r["graded"] is False and r["best_pct"] is None


# ── NEGATIVES: zero writes, no loader, shadow, words ────────────────────────────────────────────────────────────
def test_NEGATIVE_zero_writes_on_every_collection():
    a1, a2 = alert_doc(sym="STP"), alert_doc(sym="NEW", d=D2)
    st = store_of([a1, a2], [graded(a1, stopped_days())[0]])
    AR.read(WIN, store=st)
    assert st.coll(GS.ALERTS).writes == 0 and st.coll(GS.LEDGER).writes == 0
    assert all(st.coll(n).writes == 0 for n in LS.LOGICAL) and st.screens.writes == 0


def test_NEGATIVE_the_module_imports_no_loader_push_watch_or_trading():
    tree = ast.parse(inspect.getsource(AR))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add("." * node.level + (node.module or ""))
            if node.level == 1 and not node.module:
                mods |= {"." + a.name for a in node.names}
    assert mods == {"__future__", "logging", "typing", ".", ".constants", ".ledger", ".store", ".variant"}
    banned = re.compile(r"gajjala_watch|push|trading|sepa|prices|bars|daytrading|tape|daily|load")
    assert not [m for m in mods if banned.search(m)]
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and getattr(n.value, "id", None) == "LL"}
    assert not used & {"walk", "fill", "grade_step", "_write", "_default_fetch", "_default_load_day", "bars_from_frame",
                       "served_block"}
    src = inspect.getsource(AR)
    for w in ("update_one", "replace_one", "insert", "delete", "create_index", "load_prices"):
        assert w not in src, w


def test_NEGATIVE_luk_stays_shadow_and_nothing_served_carries_the_b_word_edge_or_from_aplus():
    assert LC.LUK_PUSH_MODE == "shadow"
    a1, a2, a3 = alert_doc(sym="STP"), alert_doc(sym="EMA", setup="inside_day_pdh"), alert_doc(sym="PND")
    out = AR.read(WIN, store=store_of([a1, a2, a3], [graded(a1, stopped_days())[0], graded(a2, ema_days())[0]]))
    served = list(strings(out)) + [AR.FAULT_TEXT, AR.EMPTY_TEXT, AR.TAG_TITLE_LIVE, AR.TAG_TITLE_SHADOW,
                                   AR.BEST_SPAN, AR.RULE_TEXT, AR.GRADE_UNREADABLE]
    assert len(served) > 30
    assert [s for s in served if B_WORD.search(s) or EDGE.search(s) or "from A+" in s] == []


def test_an_ok_read_has_exactly_the_read_keys_and_every_ring_the_ring_keys():
    a1, a2 = alert_doc(sym="STP"), alert_doc(sym="PND", d=D3)
    out = AR.read(WIN, store=store_of([a1, a2], [graded(a1, stopped_days())[0]]))
    assert tuple(out) == AR.READ_KEYS and out["state"] == "ok" and out["fault_text"] == ""
    assert out["empty_text"] == AR.EMPTY_TEXT and out["best_span"] == AR.BEST_SPAN
    assert out["tag_title"] == AR.TAG_TITLE_SHADOW and out["rule_text"] == AR.rule_text()
    for rings in out["names"].values():
        for r in rings:
            assert_ring_types(r)


def test_NEGATIVE_an_empty_window_is_ok_and_empty_not_a_fault():
    out = AR.read([], store=store_of([alert_doc()]))
    assert out["state"] == "ok" and out["names"] == {} and out["fault_text"] == ""
