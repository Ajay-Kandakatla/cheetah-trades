"""🔭 Analyst targets — business-risk facts on record (follow-up spec 2026-12-27 §3.5, F2). Pure: no store, no network."""
from __future__ import annotations

import ast
import copy
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from analyst_targets import risk as K
from analyst_targets import sales as SALES
from sepa import analyst_targets as T
from short_interest import basis_math as BM
from short_interest import share_basis as SB
from tests.test_analyst_targets_tab_2026_12_27 import BANNED
from tests.test_sepa_contracts import _attribution_violations

SRC = Path(K.__file__).read_text(encoding="utf-8")
TODAY = date(2026, 12, 27)
NAN = float("nan")
KEYS = ["target_cuts", "share_count", "share_filings", "cash_flow", "debt", "legal"]
WORDS = re.compile(r"\bfud\b|warning|clean|\bsafe|no risk|shares sold|\bdanger|\bbad\b", re.I)


def day(n):
    return (TODAY - timedelta(days=n)).isoformat()


def at(iso):
    return datetime.fromisoformat(iso + "T18:00:00+00:00").timestamp()


def act(when, prior=None, new=None, firm="Needham"):
    return {"date": when, "firm": firm, "action": "main", "prior_pt": prior, "new_pt": new}


def pulse(*actions, copied="2026-12-03", error=None):
    return {"fetched_at": at(copied) if copied else None, "actions": list(actions), "error": error}


def filing(form, filed, items="", **kw):
    return dict({"form": form, "filed": filed, "items": items}, **kw)


def sec(*filings, read="2026-12-20", since="2026-09-13", status="ok", cap=None):
    s = {"status": status, "since": since, "read_at": read + "T18:53:23Z" if read else None, "filings": list(filings)}
    if cap:
        s["filings_cap"] = cap
    return {"sec": s}


def metrics(*, op=None, free=None, end="2026-09-30", filed="2026-11-12", read="2026-12-20", **kw):
    return dict({"fetched_at": at(read) if read else None, "sector": "Technology", "balance_meaningful": True,
                 "capital_returns": {"ttm_operating_cash_flow": op, "ttm_fcf": free, "period_end": end, "filing_date": filed}}, **kw)


def splits(*rows, **kw):
    return dict(kw, splits={"status": "ok", "since": "2026-06-01", "read_at": "2026-12-20T18:53:23Z", "rows": [
        {"execution_date": d, "split_from": f, "split_to": t} for d, f, t in rows]})


def facts(pulse_=None, metrics_=None, basis=None, today=TODAY):
    b = K.block(pulse=pulse_, metrics=metrics_, basis_doc=basis, today=today)
    assert set(b) == {"line", "facts"} and [f["key"] for f in b["facts"]] == KEYS
    assert all(set(f) == {"key", "state", "text", "as_of"} and f["state"] in K.STATES and f["text"] for f in b["facts"])
    return dict({f["key"]: f for f in b["facts"]}, line=b["line"])


def got(f):
    return f["state"], f["text"], f["as_of"]


# ───────────────────────────────────────────── ONDS-shaped data gives the spec's wording
def test_a_name_with_every_fact():
    f = facts(pulse(act("2026-12-03", 24.0, 18.0), act("2026-11-10", 26.0, 24.0, "Stifel"), act("2026-10-02", 20.0, 26.0)),
              metrics(op=-290_755_375.0, free=-311_596_650.0, debt=62_811_000.0, cash=788_873_024.0,
                      shares_yoy={"pct": 137.8, "reason": None, "period": "Q3 2026", "prior_period": "Q3 2025", "filed": "2026-11-12"}),
              sec(filing("424B7", "2026-12-09", doc="a.htm", file="1"), filing("8-K", "2026-12-09", "3.02,8.01")))
    assert got(f["target_cuts"]) == ("on_record", "2 single-firm cuts in the 90 days before our copy of 2026-12-03, latest 2026-12-03 "
                                     "Needham $24.00 → $18.00", "2026-12-03")
    assert got(f["share_count"]) == ("on_record", "share count +137.8% in a year (Q3 2026 vs Q3 2025, filed 2026-11-12)", "2026-11-12")
    assert got(f["share_filings"]) == (
        "on_record", "1 unregistered sale of equity securities (8-K Item 3.02, 2026-12-09): can be shares, preferred, warrants or "
        "convertible notes · 1 prospectus filing (424B7, 2026-12-09), can be for debt or shares · list read 2026-12-20, back to "
        "2026-09-13", "2026-12-09")
    assert got(f["cash_flow"]) == ("on_record", "operating cash flow −$291M over the four quarters to 2026-09-30: cash is going out",
                                   "2026-11-12")
    assert got(f["debt"]) == ("on_record", "debt $62.8M, cash $789M, Yahoo figures read 2026-12-20; balance-sheet date not given",
                              "2026-12-20")
    assert got(f["legal"]) == ("not_checked", "Litigation, going-concern notes and delisting notices are not checked by this app: unknown.",
                               None)
    assert f["line"] == ("On record: 2 target cuts · share count +137.8% · 2 SEC filings that can add shares · operating cash flow "
                         "−$291M · debt $62.8M. Not checked: litigation, going concern, delisting notices.")


def test_a_name_with_nothing_found_in_fresh_records():
    f = facts(pulse(act("2026-12-01", 20.0, 24.0), act("2026-11-01"), act("2026-10-01", None, 9.0), copied="2026-12-25"),
              metrics(op=310e6, free=120e6, debt=0.0, cash=5e6, shares_yoy={"pct": -3.1, "period": "Q3 2026", "prior_period": "Q3 2025"}),
              sec(read="2026-12-25"))
    assert got(f["target_cuts"]) == ("none_on_record", "no cut among 3 broker actions from 2026-09-26 to 2026-12-25, the day we copied "
                                     "them", "2026-12-25")
    assert got(f["share_count"]) == ("on_record", "share count −3.1% in a year (Q3 2026 vs Q3 2025, filing day not on file)", None)
    assert got(f["share_filings"]) == ("none_on_record", "none in the SEC list from 2026-09-13 to 2026-12-25, the day we read it",
                                       "2026-12-25")
    assert got(f["cash_flow"]) == ("none_on_record", "operating cash flow +$310M, free cash flow +$120M, four quarters to 2026-09-30",
                                   "2026-11-12")
    assert got(f["debt"]) == ("none_on_record", "debt $0 in the Yahoo figures read 2026-12-20", "2026-12-20")
    assert f["line"] == "On record: share count −3.1%. Not checked: litigation, going concern, delisting notices."


def test_NEG_a_missing_doc_is_never_none():
    for empty in (None, {}, [], "x", {"sec": None}, {"capital_returns": None, "shares_yoy": None}):
        f = facts(empty, empty, empty)
        assert [f[k]["state"] for k in KEYS] == ["unknown"] * 5 + ["not_checked"]
        assert all(f[k]["text"].startswith("unknown: ") for k in KEYS[:5])
    assert f["line"] == ("Unknown: target cuts, share count, SEC filings that can add shares, cash flow, debt. Not checked: litigation, "
                         "going concern, delisting notices.")


# ───────────────────────────────────────────── target cuts
def test_target_cuts_unknown_states():
    read_failed = facts(pulse(error="price_targets: x; actions: boom at host"))["target_cuts"]
    assert got(read_failed) == ("unknown", "unknown: the broker actions could not be read", "2026-12-03")
    assert facts(pulse())["target_cuts"]["text"] == "unknown: no broker action on file"
    assert facts(pulse(act("2026-12-01", 5.0, 4.0), error="price_targets: x"))["target_cuts"]["state"] == "on_record"


@pytest.mark.parametrize("age, state", [(90, "none_on_record"), (91, "unknown")])
def test_a_copy_past_its_age_limit_cannot_say_none(age, state):
    f = facts(pulse(act(day(age + 3), 4.0, 5.0), copied=day(age)))["target_cuts"]
    assert f["state"] == state and day(age) in f["text"]
    if state == "unknown":
        assert f["text"] == "unknown: the record is old, dated %s" % day(age)


def test_an_old_cut_is_still_on_record_with_its_day():
    f = facts(pulse(act(day(205), 5.0, 4.0), copied=day(200)))["target_cuts"]
    assert f["state"] == "on_record" and f["as_of"] == day(205) and day(200) in f["text"]


def test_future_and_undated_actions_are_never_put_inside_the_window():
    f = facts(pulse(act("2027-02-01", 9.0, 1.0, "Late"), act(None, 9.0, 2.0, "Undated"), act("2026-12-02", 9.0, 8.0)))["target_cuts"]
    assert f["text"] == ("1 single-firm cut in the 90 days before our copy of 2026-12-03, latest 2026-12-02 Needham $9.00 → $8.00 · "
                         "2 more without a usable day") and f["as_of"] == "2026-12-02"
    only = facts(pulse(act("junk", 9.0, 2.0)))["target_cuts"]
    assert got(only) == ("on_record", "1 single-firm cut without a usable day, in our copy of 2026-12-03", "2026-12-03")
    none = facts(pulse(act("2027-02-01", 1.0, 2.0), act(None, 1.0, 2.0), copied="2026-12-25"))["target_cuts"]
    assert none["state"] == "unknown", "no action with a usable day: nothing was shown to be read"
    some = facts(pulse(act("2026-12-01", 1.0, 2.0), act(None, 1.0, 2.0), copied="2026-12-25"))["target_cuts"]
    assert some["text"].startswith("no cut among 1 broker action from") and some["text"].endswith(" · 1 more without a usable day")


def test_NEG_a_missing_target_is_not_a_cut_and_an_undated_copy_is_not_none():
    assert facts(pulse(act("2026-12-01", 9.0, 0.0), act("2026-12-01", 0.0, 9.0), copied="2026-12-25"))["target_cuts"]["state"] == "none_on_record"
    f = facts(pulse(act("2026-12-01", 9.0, 9.0), copied=None))["target_cuts"]
    assert got(f) == ("unknown", "unknown: the day the record was read is not on file", None)


# ───────────────────────────────────────────── share count
def test_NEG_every_rise_uses_the_same_words():
    def text(pct):
        return facts(None, metrics(shares_yoy={"pct": pct, "period": "Q3 2026", "prior_period": "Q3 2025", "filed": "2026-11-05"}))["share_count"]
    a, b = text(0.4), text(137.0)
    assert a["text"] == "share count +0.4% in a year (Q3 2026 vs Q3 2025, filed 2026-11-05)"
    assert a["state"] == b["state"] == "on_record" and a["text"].replace("0.4", "137.0") == b["text"]


@pytest.mark.parametrize("reason", ["no_year_ago_quarter", "unstable_share_basis", "split_suspected", "financials_unavailable"])
def test_a_stored_reason_is_put_in_words(reason):
    f = facts(None, metrics(shares_yoy={"pct": None, "reason": reason}))["share_count"]
    assert f["state"] == "unknown" and f["text"] == "unknown: " + K.SHARE_REASONS[reason] and "_" not in f["text"]


def test_NEG_junk_share_figures_are_unknown():
    for d in ({"pct": NAN}, {"pct": True}, {"pct": "3"}, {"pct": None, "reason": "brand_new_code"}, {"reason": ["x"]}):
        f = facts(None, metrics(shares_yoy=d))["share_count"]
        assert f["state"] == "unknown" and "brand_new_code" not in f["text"]


# ───────────────────────────────────────────── SEC filings
def test_one_phrase_per_kind_plural_and_newest():
    f = facts(None, None, sec(
        filing("8-K", "2026-12-09", "3.02"), filing("8-K", "2026-11-18", "3.02,9.01"), filing("424B5", "2026-12-01", doc="a", file="1"),
        filing("424B3", "2026-10-01", doc="b", file="1"), filing("S-3ASR", "2026-11-20"), filing("S-4/A", "2026-10-20"),
        filing("6-K", "2026-11-02", fts="issuance"), filing("6-K", "2026-11-03", fts="issuance"), filing("10-Q", "2026-11-12"),
        filing("8-K", "2026-11-19", "5.03")))["share_filings"]
    assert f["text"].split(" · ") == [
        "2 unregistered sales of equity securities (8-K Item 3.02, latest 2026-12-09): can be shares, preferred, warrants or convertible notes",
        "2 prospectus filings (latest 424B5, 2026-12-01), can be for debt or shares",
        "2 registration statements (latest S-3ASR, 2026-11-20), may never be used",
        "2 6-K reports with issuance words (latest 2026-11-03); the documents were not read here",
        "list read 2026-12-20, back to 2026-09-13"]
    assert f["as_of"] == "2026-12-09"


def test_every_dilution_kind_has_its_own_words_and_a_new_one_is_named():
    ev = [{"form": "S-9", "filed": "2026-12-01"}]
    for kind in BM.DILUTION_KINDS:
        assert kind in K.PHRASES and "other filing" not in K.filing_phrase(kind, ev) and "2026-12-01" in K.filing_phrase(kind, ev)
    assert K.filing_phrase("made_up", ev) == "1 other filing (S-9, 2026-12-01)"
    assert K.filing_phrase("made_up", ev * 2) == "2 other filings (latest S-9, 2026-12-01)"


def test_filing_events_is_called_not_copied(monkeypatch):
    calls = []

    def fake(filings, anchor, cap=None):
        calls.append((filings, anchor, cap))
        return {"events": [{"kind": "made_up", "form": "X-1", "filed": "2026-12-02"}]}
    monkeypatch.setattr(BM, "filing_events", fake)
    rows = [filing("S-3", "2026-12-01")]
    f = facts(None, None, sec(*rows))["share_filings"]
    assert calls == [(rows, "2026-09-13", None)]
    assert f["state"] == "on_record" and f["text"].startswith("1 other filing (X-1, 2026-12-02) · ") and f["as_of"] == "2026-12-02"


def test_a_cut_list_starts_on_the_oldest_filing_kept():
    rows = [filing("10-Q", "2026-12-01"), filing("10-Q", "2026-11-05")]
    assert "from 2026-11-05 to" in facts(None, None, sec(*rows, read="2026-12-25", cap=40))["share_filings"]["text"]
    assert "from 2026-09-13 to" in facts(None, None, sec(*rows, read="2026-12-25"))["share_filings"]["text"]


@pytest.mark.parametrize("age, state", [(7, "none_on_record"), (8, "unknown")])
def test_an_sec_list_past_its_age_limit_cannot_say_none(age, state):
    assert K.SEC_LIST_OLD_DAYS is SB.SB_REF_REFRESH_DAYS
    f = facts(None, None, sec(read=day(age)))["share_filings"]
    assert f["state"] == state and day(age) in f["text"] and ("old" in f["text"]) == (state == "unknown")
    assert facts(None, None, sec(filing("S-3", "2026-10-01"), read=day(age)))["share_filings"]["state"] == "on_record"


def test_NEG_a_list_that_was_not_read_is_unknown():
    for s in ({"status": "failed"}, {"status": "blocked"}, {"status": "no_cik"}, {"since": None}, {"status": None}):
        f = facts(None, None, sec(filing("S-3", "2026-10-01"), **s))["share_filings"]
        assert got(f) == ("unknown", "unknown: no readable SEC filing list on file", None)
    assert facts(None, None, sec(read=None))["share_filings"]["state"] == "unknown"


def test_NEG_a_prospectus_or_registration_alone_never_says_shares_were_sold():
    for form in ("424B5", "S-3", "S-3ASR", "S-1", "S-4", "F-3"):
        text = facts(None, None, sec(filing(form, "2026-12-01")))["share_filings"]["text"].lower()
        assert "sold" not in text and "sale" not in text and ("debt or shares" in text or "may never be used" in text)


# ───────────────────────────────────────────── cash flow and debt
def test_capital_spending_is_not_cash_going_out_of_operations():
    f = facts(None, metrics(op=310e6, free=-1.2e9))
    assert f["cash_flow"]["state"] == "on_record"
    assert f["cash_flow"]["text"] == ("operating cash flow +$310M, free cash flow −$1.2B after capital spending, four quarters to "
                                      "2026-09-30")
    assert "free cash flow −$1.2B after capital spending" in f["line"]


@pytest.mark.parametrize("op", [-1.0, -5e8, 0.0, 1.0, 5e8])
@pytest.mark.parametrize("free", [-5e8, 0.0, 5e8, None, NAN])
def test_NEG_going_out_only_when_operating_cash_flow_is_below_zero(op, free):
    f = facts(None, metrics(op=op, free=free))["cash_flow"]
    assert ("going out" in f["text"]) == (op < 0)
    if op >= 0 and (free is None or free != free):
        assert f["state"] == "unknown" and "operating cash flow" in f["text"] and "free cash flow not on file" in f["text"]


@pytest.mark.parametrize("age, state", [(157, "none_on_record"), (158, "unknown")])
def test_a_quarter_past_its_age_limit_cannot_say_none(age, state):
    assert SALES.QUARTER_OLD_DAYS == 157
    f = facts(None, metrics(op=1e6, free=1e6, end=day(age)))["cash_flow"]
    assert f["state"] == state and day(age) in f["text"] and ("old" in f["text"]) == (state == "unknown")
    assert facts(None, metrics(op=-1e6, free=1e6, end=day(age)))["cash_flow"]["state"] == "on_record"


def test_cash_flow_without_a_quarter_end():
    assert facts(None, metrics(op=1e6, free=1e6, end=None))["cash_flow"]["state"] == "unknown"
    assert "a day that is not on file" in facts(None, metrics(op=-1e6, end=None))["cash_flow"]["text"]


@pytest.mark.parametrize("bank", [{"balance_meaningful": False}, {"sector": "Financial Services"}, {"sector": "Real Estate"}])
def test_NEG_a_bank_is_unknown_never_no_debt(bank):
    f = facts(None, metrics(op=5e6, free=5e6, debt=0.0, cash=1.0, **bank))
    for k in ("cash_flow", "debt"):
        assert got(f[k]) == ("unknown", "unknown: not comparable for a bank or a real-estate company", None)


@pytest.mark.parametrize("read, state", [(day(90), "none_on_record"), (day(91), "unknown"), (None, "unknown")])
def test_zero_debt_needs_a_dated_read_that_is_not_old(read, state):
    f = facts(None, metrics(debt=0.0, read=read))["debt"]
    assert f["state"] == state and (state == "unknown") == ("$0" not in f["text"])


def test_NEG_debt_that_is_missing_or_junk_is_unknown():
    for v in (None, NAN, True, "5", -4.0, float("inf")):
        assert facts(None, metrics(debt=v))["debt"]["state"] == "unknown"
    assert "cash not on file" in facts(None, metrics(debt=5e6, cash=None))["debt"]["text"]


# ───────────────────────────────────────────── every string
def worlds():
    acts = ([], [act("2026-12-01", 9.0, 8.0)], [act("2026-12-01", 8.0, 9.0)], [act(None, 9.0, 8.0)])
    pulses = [None] + [pulse(*a, copied=c, error=e) for a in acts for c in ("2026-12-03", "2026-01-03", None) for e in (None, "actions: x")]
    rows = ([], [filing("424B5", "2026-12-01"), filing("S-3", "2026-11-01"), filing("8-K", "2026-11-02", "3.02"),
                 filing("6-K", "2026-11-04", fts="issuance")])
    secs = [None] + [sec(*r, read=x, status=s, cap=c) for r in rows for x in ("2026-12-26", "2026-10-26", None) for s in ("ok", "failed")
                     for c in (None, 40)]
    mets = [None] + [metrics(op=o, free=f, end=e, read=r, debt=d, shares_yoy=y, balance_meaningful=m)
                     for o, f in ((None, None), (-1e6, None), (1e6, None), (1e6, -1e6), (1e6, 1e6))
                     for e, r in (("2026-09-30", "2026-12-20"), ("2026-03-31", "2026-06-20"), (None, None))
                     for d in (None, 0.0, 5e6) for y in (None, {"pct": 0.4}, {"pct": None, "reason": "split_suspected"}) for m in (True, False)]
    n = max(len(pulses), len(secs), len(mets))
    for i in range(n):
        yield pulses[i % len(pulses)], mets[i % len(mets)], secs[i % len(secs)]


def test_NEG_no_old_read_is_ever_none_and_every_none_names_its_window():
    seen = set()
    for p, m, s in worlds():
        f = facts(p, m, s)
        for k in KEYS:
            seen.add((k, f[k]["state"]))
        assert f["legal"]["state"] in ("not_checked", "unknown")        # V2: no 3.01 filing in these worlds; an old list is unknown
        if f["target_cuts"]["state"] == "none_on_record":
            assert (TODAY - T._day(f["target_cuts"]["as_of"])).days <= T.COPY_OLD_DAYS
        if f["share_filings"]["state"] == "none_on_record":
            assert (TODAY - T._day(f["share_filings"]["as_of"])).days <= K.SEC_LIST_OLD_DAYS
        for k in ("target_cuts", "share_filings"):
            if f[k]["state"] == "none_on_record":
                assert len(set(re.findall(r"\d{4}-\d\d-\d\d", f[k]["text"]))) == 2, f[k]["text"]
        if f["cash_flow"]["state"] == "none_on_record":
            assert "four quarters to 2026-09-30" in f["cash_flow"]["text"]
        for k in KEYS:
            if "is old" in f[k]["text"]:
                assert f[k]["state"] == "unknown" and re.search(r"dated \d{4}-\d\d-\d\d$", f[k]["text"])
    assert {(k, s) for k in KEYS[:1] + KEYS[2:5] for s in ("on_record", "none_on_record", "unknown")} <= seen


def test_NEG_no_warning_word_no_banned_word_and_the_note_is_always_there():
    texts = [K.NOTE, K.LEGAL_TEXT]
    for x in K.legend()["facts"]:
        texts += [v for v in x.values() if v]
    for p, m, s in worlds():
        b = K.block(pulse=p, metrics=m, basis_doc=s, today=TODAY)
        texts += [b["line"]] + [f["text"] for f in b["facts"]]
        json.dumps(b, allow_nan=False)
    for t in texts:
        assert not WORDS.search(t) and not BANNED.search(t) and "None" not in t and "_" not in t.replace("share_", "").replace("target_", "") \
            .replace("cash_", ""), t
    assert not BANNED.search(SRC) and not _attribution_violations(SRC)
    legend = K.legend()
    assert [x["key"] for x in legend["facts"]] == KEYS and all(set(x) == {"key", "label", "source", "read"} for x in legend["facts"])
    assert legend["note"] == ("Dated facts this app already stores, not a verdict. An empty record does not show that a risk is absent, "
                              "and company news is not covered here.")


def test_inputs_are_never_changed():
    for p, m, s in worlds():
        before = copy.deepcopy((p, m, s))
        facts(p, m, s)
        assert (p, m, s) == before


def test_source_no_store_no_clock_no_second_formula():
    tree = ast.parse(SRC)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {"now", "utcnow", "find", "find_one", "aggregate", "create_index", "update_one", "insert_one", "MongoClient", "open"}
    typed = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) in (int, float)}
    assert not typed & {7, 90, 157}
    assert "HIS CALL (provisional)" in next(x for x in SRC.splitlines() if x.startswith("SEC_LIST_OLD_DAYS ="))
    assert "from . import fud" not in SRC and "import tab" not in SRC


# ───────────────────────────────────────────── V1 (verifier, 2026-12-27): a cut can be the split
APH = (act("2026-11-23", 105.0, 90.0, "Baird"), act("2026-09-09", 175.0, 90.0, "TD Cowen"), act("2026-09-08", 200.0, 100.0, "Barclays"))
APH_MARKS = (" · not counted: 2026-09-09 TD Cowen $175.00 → $90.00 may be the split, not a cut (2-for-1 split on 2026-09-03)"
             " · not counted: 2026-09-08 Barclays $200.00 → $100.00 may be the split, not a cut (2-for-1 split on 2026-09-03)")
TWO_FOR_ONE = splits(("2026-09-03", 1, 2))


def test_two_of_three_cuts_are_the_split_and_the_third_is_kept():
    f = facts(pulse(*APH, copied="2026-12-02"), None, TWO_FOR_ONE)
    assert got(f["target_cuts"]) == ("on_record", "1 single-firm cut in the 90 days before our copy of 2026-12-02, latest 2026-11-23 Baird "
                                     "$105.00 → $90.00" + APH_MARKS, "2026-11-23")
    assert f["line"].startswith("On record: 1 target cut.")


def test_NEG_with_only_the_split_the_cuts_are_unknown_and_never_none_or_counted():
    f = facts(pulse(*APH[1:], copied="2026-12-02"), None, TWO_FOR_ONE)
    assert got(f["target_cuts"]) == ("unknown", "unknown: 2-for-1 split on 2026-09-03, so a target change on file can be the split, and a cut "
                                     "can be hidden by it" + APH_MARKS, "2026-12-02")
    assert "target cut" not in f["line"].split("Unknown:")[0] and "target cuts" in f["line"].split("Unknown:")[1]


def test_NEG_a_reverse_split_never_hides_a_cut_behind_none():
    f = facts(pulse(act("2026-12-10", 5.0, 30.0), copied="2026-12-20"), None, splits(("2026-12-01", 10, 1)))["target_cuts"]
    assert f["state"] == "unknown" and "1-for-10 reverse split on 2026-12-01" in f["text"]
    assert f["text"].endswith("2026-12-10 Needham $5.00 → $30.00 may be the split, not a raise (1-for-10 reverse split on 2026-12-01)")


@pytest.mark.parametrize("split_day, state", [("2026-09-03", "unknown"), ("2026-12-02", "unknown"), ("2026-09-02", "none_on_record"),
                                              ("2026-12-03", "none_on_record"), ("2015-03-19", "none_on_record")])
def test_no_cut_is_said_only_when_no_split_lies_from_the_window_start_to_the_copy_day(split_day, state):
    """The window of the copy of 2026-12-02 starts on 2026-09-03. A raise on one basis is not marked as the split."""
    f = facts(pulse(act("2026-12-01", 20.0, 24.0), copied="2026-12-02"), None, splits((split_day, 1, 2)))["target_cuts"]
    assert f["state"] == state and "not counted" not in f["text"] and (split_day in f["text"]) == (state == "unknown")


def test_a_cut_well_after_the_split_still_counts_with_no_mark():
    p = pulse(act("2026-11-20", 24.0, 18.0), copied="2026-12-02")
    assert facts(p, None, TWO_FOR_ONE)["target_cuts"] == facts(p)["target_cuts"]
    assert facts(p, None, TWO_FOR_ONE)["target_cuts"]["state"] == "on_record"


def test_NEG_no_split_or_a_small_dividend_leaves_every_text_as_it_was():
    for doc in (None, splits(), splits(("2026-09-03", 100, 101)), {"splits": None}, {"splits": {"rows": "x"}}):
        for p in (pulse(*APH, copied="2026-12-02"), pulse(act("2026-12-01", 20.0, 24.0), copied="2026-12-02")):
            f = facts(p, None, doc)
            assert f["target_cuts"] == facts(p)["target_cuts"] and "not counted" not in f["target_cuts"]["text"]
    assert facts(pulse(*APH, copied="2026-12-02"))["target_cuts"]["text"].startswith("3 single-firm cuts in the 90 days")


# ───────────────────────────────────────────── V2 (verifier): Item 3.01 on the stored SEC list
def test_an_item_301_filing_is_a_dated_fact_with_its_source():
    f = facts(None, None, sec(filing("8-K", "2026-12-18", "1.02,2.01,3.01,3.03"), filing("8-K", "2026-11-02", " 3.01 , 9.01")))
    assert got(f["legal"]) == ("on_record", "2 notices (8-K Item 3.01, latest 2026-12-18): of delisting, of a missed listing rule, or of a "
                               "transfer of listing · list read 2026-12-20; litigation and going-concern notes are not checked by this app", "2026-12-18")
    assert "On record: 8-K Item 3.01 of 2026-12-18." in f["line"] and f["line"].endswith("Not checked: litigation, going concern.")
    legend = next(x for x in K.legend()["facts"] if x["key"] == "legal")
    assert legend["source"] == "SEC filing list, our stored copy" and "Item 3.01" in legend["read"]


def test_a_found_notice_stands_whatever_the_age_or_state_of_the_list():
    for kw in ({"read": "2026-10-01"}, {"read": None}, {"status": "none"}):
        assert facts(None, None, sec(filing("8-K/A", "2026-09-30", "3.01"), **kw))["legal"]["state"] == "on_record"


@pytest.mark.parametrize("rows", [(), (filing("8-K", "2026-12-18", "3.02,13.01,3.010"),), (filing("10-Q", "2026-12-18", "3.01"),),
                                  (filing("8-K", None, "3.01"),), ("x", None)])
def test_NEG_without_the_item_it_is_not_checked_and_never_none(rows):
    f = facts(None, None, sec(*rows))
    assert got(f["legal"]) == ("not_checked", K.LEGAL_TEXT, None) and f["line"].endswith("Not checked: litigation, going concern, delisting notices.")
    assert "none" not in K.LEGAL_TEXT and "stored" not in K.LEGAL_TEXT


def test_an_old_list_without_the_item_is_unknown_with_its_day():
    for age, state in ((7, "not_checked"), (8, "unknown")):
        f = facts(None, None, sec(read=day(age)))
        assert f["legal"]["state"] == state
    assert got(f["legal"]) == ("unknown", "Litigation and going-concern notes are not checked by this app; delisting notices unknown: the "
                               "record is old, dated " + day(8), day(8))
    assert "delisting notices. Not checked: litigation, going concern." in f["line"]


def test_NEG_a_read_dated_in_the_future_never_says_none():
    late = "2026-12-28"
    f = facts(pulse(act("2026-12-01", 4.0, 5.0), copied=late), metrics(op=1e6, free=1e6, debt=0.0, read=late, end=late), sec(read=late))
    for k in ("target_cuts", "share_filings", "cash_flow", "debt", "legal"):
        assert f[k]["state"] == "unknown" and "2026-12-28, a day still to come" in f[k]["text"], k
