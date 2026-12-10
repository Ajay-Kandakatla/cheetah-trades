"""GG scan price floor $0.10 → $0.50 + already-listed names under it leave on the next pass (2026-12-10).

Ajay 2026-12-10 06:00 ET, verbatim: "Also Gajjalas has a minium of 50c limit for his trade till 100% can you please add
the I think I am seeing stocks that are under 50cents too in our list.." (= GG S8 19:12 "anything from 50 cents to
$100"). 06:45 ET: "remove all the stocks that are below .50 cents from our list" — so a name already listed off a stored
`gajjala_scan` doc whose last qualifying price is under GC.SCAN_MIN_PRICE leaves on the next pass
(scanner.stored_in_band, read by scanner.listed_symbols and promo_names.listed_today), instead of aging out over
GC.STAY_LISTED_SESSIONS. A doc with no stored price is KEPT (unknown is not under the floor). His own 👀 Watch adds, 🌆 EOD
seats, 📅 runner seats, A+ seats and ✅ all-rules seats are NOT touched here — they live out their own seat rules.

Every number is a constants.py name; the literal edges (0.49 / 0.50 / 100.0 / 100.01) are the ask's own. NEGATIVES are
mandatory and named so.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import playbook as PB
from chart_maps.gajjala import promo_names as PN
from chart_maps.gajjala import scanner as SC
from chart_maps.gajjala import si_ssr_names as SSN
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import trader_names as TN
from tests.test_gajjala_run import PREV, S, at, snap_row
from tests.test_gajjala_store import FakeColl, fake_store

TYPES = {s: "CS" for s in ("LO", "IN", "TOP", "OVER", "UNDR", "OKAY", "NOPX", "MIXD", "PRMO", "NEWC", "SISR", "TRDR")}
OLD_FLOOR = re.compile(r"0\.10|\$0\.1–|\$0\.1 ")


def _two_before(d):
    from catalysts.medical.reaction import prev_market_day
    return prev_market_day(prev_market_day(d))


def _doc(sym, day, price=None, *, source=None, no_last=False):
    d = {"_id": ST.key(day, sym), "date": day.isoformat(), "symbol": sym}
    if not no_last:
        last = {"symbol": sym}
        if price is not None:
            last["price"] = price
        if source:
            last["source"] = source
        d["last"] = last
    return d


def _store(*docs):
    return fake_store(**{ST.SCAN: FakeColl(list(docs))})


# ── E1–E4: the edges, on every band check ─────────────────────────────────────────────────────────────────────────
def test_E1_scanner_edges_049_out_050_in_100_in_10001_out():
    v = GC.SCAN_MIN_VOLUME
    rows = {"LO": snap_row(0.49, 0.49 / 2, vol=v), "IN": snap_row(0.50, 0.50 / 2, vol=v),
            "TOP": snap_row(100.0, 100.0 / 2, vol=v), "OVER": snap_row(100.01, 100.01 / 2, vol=v)}
    res = SC.scan_rows(rows, at(10, 41), S, types=TYPES)
    assert {q["symbol"] for q in res["qualifiers"]} == {"IN", "TOP"}
    assert res["counts"]["band_ok"] == 2                                  # NEGATIVE: 0.49 and 100.01 never counted


@pytest.mark.parametrize("price,ok", [(0.49, False), (0.50, True), (100.0, True), (100.01, False)])
def test_E2_add_check_edges(price, ok):
    r, why = TN.candidate_row("IN", {"IN": snap_row(price, price / 2)}, S.isoformat(), TYPES)
    if ok:
        assert why is None and r["price"] == price
    else:
        assert r is None and why == "out_of_band"                          # NEGATIVE


def test_E3_after_hours_under_the_floor_is_neither_carried_nor_a_k10_candidate():
    up = 1 + max(GC.K9_AH_CARRY_PCT, GC.K10_AH_MIN_GAIN_PCT) / 100 + 0.01
    rows = {"LO": snap_row(0.49, 0.30, vol=10, when=at(17, 0), close=0.49 / up),
            "IN": snap_row(0.50, 0.30, vol=10, when=at(17, 0), close=0.50 / up)}
    res = SC.scan_rows(rows, at(17, 1), S, types=TYPES)
    assert [r["symbol"] for r in res["ah_carry"]] == ["IN"]
    assert [r["symbol"] for r in res["k10_candidates"]] == ["IN"]         # NEGATIVE: LO in neither


def test_E4_the_study_never_lists_a_day_that_only_closes_at_049():
    from scripts import gajjala_study as GS
    idx = pd.date_range("2026-10-13 13:30", periods=3, freq="1min")

    def day(px):
        return pd.DataFrame({"close": [px] * 3, "volume": [float(GC.SCAN_MIN_VOLUME)] * 3}, index=idx)

    assert GS.qualification_minute(day(0.49), 0.20) is None               # NEGATIVE
    assert GS.qualification_minute(day(0.50), 0.20) == idx[0]


# ── S1–S3: the served words ───────────────────────────────────────────────────────────────────────────────────────
def _panel_text() -> str:
    from supply_demand import rules_info as RI
    sec = RI.sections()["gajjala"]
    return " ".join(sec["picks"] + sec["stops"] + sec["alerts"] + [sec["note"]])


def test_S1_NEGATIVE_no_surface_prints_the_old_floor(monkeypatch):
    from chart_maps.gajjala import high_si as HS
    from chart_maps.gajjala_watch import eodwatch as E
    from chart_maps.replays import constants as RC
    monkeypatch.setattr(TN, "flagged", lambda: [{"key": "algo888", "name": "algo888", "gajjala": True}])
    knob = next(r for r in PB.knobs() if r["key"] == "Scanner")
    texts = {"strip": GT.strip_text({"best_change_pct": None, "quiet": None}),
             "knob": knob["text"], "rules_info": _panel_text(),
             "tn_skip": TN.SKIP_TEXT["out_of_band"], "tn_rules": TN.rules_clause(),
             "pn_skip": PN.SKIP_WORDS["out_of_band"], "pn_rules": PN.rules_clause(), "ssn_rules": SSN.rules_clause(),
             "hsi": HS.cohort_text(), "eod": E.rules_line(), "winners": RC.WINNERS_NOTE}
    for k, t in texts.items():
        assert t, k
        assert not OLD_FLOOR.search(t), (k, t)
        assert "$0.50" in t or "$0.5–" in t, (k, t)
    assert "X post" not in knob["value"] and "S8 19:12" in knob["value"] and "2026-12-10" in knob["value"]


def test_S2_the_contradiction_stays_recorded_once():
    items = [c for c in PB.contradicted() if "$0.10" in c["text"]]
    assert [c["id"] for c in items] == ["U2"]
    assert "2026-12-10" in items[0]["text"] and "50 cents" in items[0]["text"]
    doc = json.loads((Path(PB.__file__).parent / "verified_rules.json").read_text(encoding="utf-8"))
    u2 = next(r for t in doc["topics"] for r in t.get("verified") or [] if r.get("id") == "U2")
    assert "0.1$ and above" in u2["quotes"][0] and u2["numbers"].startswith("$0.50")


def test_S3_the_constant_cites_both_sources():
    src = Path(GC.__file__).read_text(encoding="utf-8").splitlines()
    (line,) = [ln for ln in src if ln.startswith("SCAN_MIN_PRICE = ")]
    assert line.split("#", 1)[1].strip().startswith("GG ")
    for frag in ("GG S8 19:12", "Ajay 2026-12-10", "1753094531757838340"):
        assert frag in line, frag
    assert GC.SCAN_MIN_PRICE == 0.50 and GC.SCAN_MAX_PRICE == 100.0


# ── P: names already listed under the floor leave on the next pass (Ajay 06:45 ET "remove them now") ──────────────
@pytest.mark.parametrize("doc,ok", [
    (_doc("X", S, 0.30), False), (_doc("X", S, 0.49), False), (_doc("X", S, 100.01), False),
    (_doc("X", S, 0.50), True), (_doc("X", S, 100.0), True),
    (_doc("X", S), True), (_doc("X", S, no_last=True), True), (_doc("X", S, "n/a"), True),
    (_doc("X", S, float("nan")), True), ({"symbol": "X", "last": None}, True), (None, True)])
def test_stored_in_band_reads_the_band_by_name_and_keeps_unknown(doc, ok):
    assert SC.stored_in_band(doc) is ok


def test_P1_a_stored_name_at_030_is_not_listed():
    st = _store(_doc("UNDR", PREV, 0.30), _doc("OKAY", PREV, 1.20))
    listed = SC.listed_symbols(st, S)
    assert "UNDR" not in listed and "OKAY" in listed


def test_P1_follows_the_constant_never_a_typed_floor(monkeypatch):
    st = _store(_doc("OKAY", PREV, 0.60))
    assert "OKAY" in SC.listed_symbols(st, S)
    monkeypatch.setattr(GC, "SCAN_MIN_PRICE", 0.75)
    assert "OKAY" not in SC.listed_symbols(st, S)                         # NEGATIVE: the band is read at call time


def test_P1b_NEGATIVE_a_stored_name_at_050_is_listed():
    listed = SC.listed_symbols(_store(_doc("IN", PREV, 0.50), _doc("TOP", PREV, 100.0)), S)
    assert set(listed) == {"IN", "TOP"} and listed["IN"]["last_qualified"] == PREV.isoformat()


def test_P1c_a_name_with_no_stored_price_is_listed():
    st = _store(_doc("NOPX", PREV), _doc("MIXD", PREV, no_last=True), _doc("UNDR", PREV, 0.30))
    listed = SC.listed_symbols(st, S)
    assert set(listed) == {"NOPX", "MIXD"}
    assert sum(1 for d in st.scan_docs(SC._window(S)) if SC.stored_in_band(d)) == 2   # counted: 2 kept, 1 removed


def test_P1d_the_skip_is_per_doc_an_older_in_band_doc_still_lists_the_name():
    """Per stored doc (the minimal mechanism): a name whose S−1 doc is under the floor but whose S−2 doc is inside the
    band stays listed off the S−2 doc (last_qualified moves back to S−2) and leaves when that doc ages out."""
    st = _store(_doc("MIXD", _two_before(S), 0.60), _doc("MIXD", PREV, 0.30))
    listed = SC.listed_symbols(st, S)
    assert listed["MIXD"]["last_qualified"] == _two_before(S).isoformat() and listed["MIXD"]["day_n"] == 3


def test_P2_it_cannot_re_qualify_under_the_floor():
    res = SC.scan_rows({"UNDR": snap_row(0.30, 0.10, vol=GC.SCAN_MIN_VOLUME)}, at(10, 41), S, types=TYPES)
    assert res["qualifiers"] == []


def _promo_tags():
    from tests.test_gajjala_promo_names_2026_10_29 import tag
    return [tag("PRMO"), tag("NEWC")]


def _promo_step(st, price):
    rows = {"PRMO": snap_row(price, price / 1.2), "NEWC": snap_row(0.30, 0.25)}
    result = {"qualifiers": [], "counts": {}}
    blk = PN.run_step(st, at(10, 41), S, rows, result, types=TYPES, reader=lambda now: _promo_tags(), good=True)
    return blk, result


def test_P4_a_kept_promo_add_at_030_is_dropped_with_a_counted_reason():
    st = _store(_doc("PRMO", S, 0.30, source=PN.SOURCE))
    assert PN.listed_today(st.scan_docs([S])) == set() and "PRMO" not in SC.listed_symbols(st, S)
    blk, result = _promo_step(st, 0.30)
    assert blk["kept"] == [] and blk["added"] == []
    assert blk["skips"] == {"out_of_band": ["NEWC", "PRMO"]}
    assert result["counts"]["promo_skipped"] == 2
    assert PN.skip_text(blk) == "🎪 not on the list: 2 " + PN.SKIP_WORDS["out_of_band"]


def test_P4_NEGATIVE_a_kept_promo_add_at_050_keeps_its_slot_and_is_re_added():
    st = _store(_doc("PRMO", S, 0.50, source=PN.SOURCE))
    assert PN.listed_today(st.scan_docs([S])) == {"PRMO"}
    blk, result = _promo_step(st, 0.50)
    assert blk["added"] == ["PRMO"] and blk["skips"] == {"out_of_band": ["NEWC"]}
    assert result["counts"]["promo_skipped"] == 1


def test_P4_a_kept_promo_add_with_no_stored_price_stays_kept():
    st = _store(_doc("PRMO", S, source=PN.SOURCE))
    st.coll(ST.SCAN).docs[ST.key(S, "PRMO")]["last"].pop("price", None)
    assert PN.listed_today(st.scan_docs([S])) == {"PRMO"}
    blk, _result = _promo_step(st, 0.30)                                 # this pass's re-check fails → kept, not a skip
    assert blk["kept"] == ["PRMO"] and blk["skips"] == {"out_of_band": ["NEWC"]}


def test_P5_a_trader_add_at_030_leaves_the_list_and_one_at_050_stays():
    st = _store(_doc("TRDR", PREV, 0.30, source=TN.SOURCE), _doc("OKAY", PREV, 0.50, source=TN.SOURCE))
    assert set(SC.listed_symbols(st, S)) == {"OKAY"}


def test_P6_an_si_ssr_name_kept_off_a_stored_doc_under_the_floor_is_a_counted_skip_not_kept():
    st = _store(_doc("SISR", PREV, 0.30, source=SSN.SOURCE), _doc("OKAY", PREV, 0.80, source=SSN.SOURCE))
    listed = set(SC.listed_symbols(st, S))
    tags = {"SISR": {"ssr_recent": True}, "OKAY": {"ssr_recent": True}}
    rows = {"SISR": snap_row(0.30, 0.25), "OKAY": snap_row(0.80, 0.70)}
    res = SSN.resolve(tags, rows, S, TYPES, [], listed, on_open=False)
    assert res["kept"] == ["OKAY"]                                       # NEGATIVE: an in-band stored name stays kept
    assert res["skips"].get("out_of_band") == ["SISR"]


def test_P7_watch_robot_seats_follow_listed_symbols_so_they_leave_too():
    from chart_maps.gajjala_watch import auto as A
    st = _store(_doc("UNDR", PREV, 0.30), _doc("OKAY", PREV, 1.20))
    shared = A.shared_sets(S, st, tracker_docs=[])
    assert set(shared["listed"]) == {"OKAY"}
    gone = A.progress("UNDR", S, stores={}, shared=shared, entry={})
    assert gone["keep"] is False and gone["unknown"] is False
    stay = A.progress("OKAY", S, stores={}, shared=shared, entry={})
    assert stay["keep"] is True or stay["unknown"] is True               # NEGATIVE: never removed for its price
