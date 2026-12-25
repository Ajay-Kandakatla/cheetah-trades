"""R2 coverage (2026-12-25, package P2_dm_memo_r2): two findings, each pinned with NEGATIVE cases.

  (a) MCP memo   the v2 Dual Momentum memo in `mcp_rs.lists` was keyed by the scan id + version only, so a new
                 house-calendar session or a split row stored after the first read was never seen until a new scan.
                 v2 now also keys on `sepa.dual_momentum.last_session(now)` and the price-cache / splits store stamps
                 (`lists._dm_v2_key`). v1's memo is exactly as it was.
  (b) fail closed  `sepa.eligibility.judge` blocks a name whose coverage is missing: no house session
                 (`session_not_read`), no splits read (`splits_not_read`), or a per-name `split_record` that is not
                 `on_file` (never looked up in `si_share_basis`, or its lookup failed). `sepa.dual_momentum.read_splits`
                 hands every DM caller (page, Chart Maps, MCP) that per-name record from the same one find.

The ZAA / ZBB / ZCC bars, deals and split rows are the INVENTED fixtures of tests/test_dm_surfaces_v2_2026_12_24.py and
tests/test_dm_refix_2026_12_25.py; APP / CART are the frozen real fixtures of the eligibility and DM v2 tests.
"""
from __future__ import annotations

import copy
from datetime import datetime

import pytest

from mcp_rs import lists as L
from sepa import dual_momentum as DM
from sepa import eligibility as E
from sepa import prices as P
from sepa.antonacci import momentum as M
from sepa.short_term import bars as SBARS
from tests import test_dm_refix_2026_12_25 as R
from tests import test_dm_surfaces_v2_2026_12_24 as S
from tests import test_dual_momentum_v2_2026_12_24 as T
from tests import test_eligibility_2026_12_24 as TE
from tests import test_mcp_ctx_lists_2026_12_24 as TL
from tests.test_dm_surfaces_v2_2026_12_24 import egress_off, flag, patch_handle, reviewed  # noqa: F401
from tests.test_mcp_ctx_lists_2026_12_24 import _reset, egress  # noqa: F401

LATER = datetime(2026, 12, 31, 20, 0, tzinfo=S.NOW.tzinfo)     # 15:00 ET on 12-31: the last session is 12-30


def _fake(docs):
    fake = S.F.fake_db(copy.deepcopy(docs))
    return fake, TL.rdb_of(fake)


def _dm(rdb, now):
    return TL.read(rdb, now, board="dual_momentum", limit=50)


def _picks(r):
    return [x["symbol"] for x in r["data"]["rows"] if x["section"] == "pick"]


def _counting(monkeypatch):
    calls = []
    real = L._dm_compute

    def wrapped(*a, **k):
        calls.append(1)
        return real(*a, **k)
    monkeypatch.setattr(L, "_dm_compute", wrapped)
    return calls


# ═════════════════════════════════════════════ (a) the v2 memo key ═══════════════════════════════════════════════
def test_v2_memo_is_kept_while_session_and_stamps_hold_the_control(reviewed, flag, egress_off, monkeypatch):
    flag(True)
    calls = _counting(monkeypatch)
    _, rdb = _fake(R._records(S._docs()))
    r1, r2 = _dm(rdb, S.NOW), _dm(rdb, S.NOW)
    assert len(calls) == 1 and r1["freshness"]["computed_at"] == r2["freshness"]["computed_at"]
    assert _picks(r1) == _picks(r2) == ["ZAA", "ZBB"] and L._DM_MEMO["entry"]["key"][0] == "2026-12-23"
    TL.clean(rdb)


def test_NEGATIVE_a_session_change_with_no_reset_gives_the_new_sessions_answer(reviewed, flag, egress_off,
                                                                                monkeypatch):
    flag(True)
    calls = _counting(monkeypatch)
    _, rdb = _fake(R._records(S._docs()))
    r1 = _dm(rdb, S.NOW)
    assert r1["data"]["regime"]["state"] == DM.REGIME_RISK_ON and _picks(r1) == ["ZAA", "ZBB"]
    r2 = _dm(rdb, LATER)                                           # NO reset_memo() between the two reads
    reg = r2["data"]["regime"]
    assert len(calls) == 2 and reg["state"] == DM.REGIME_UNKNOWN and reg["reason"] == M.R_STALE
    assert reg["session"] == "2026-12-30" and _picks(r2) == []
    assert r2["freshness"]["computed_at"] != r1["freshness"]["computed_at"]


def test_NEGATIVE_a_split_row_stored_after_the_first_read_blocks_on_the_next(reviewed, flag, egress_off):
    flag(True)
    on = R._split_docs(on_file=True)
    split_day = next(d for d in on["si_share_basis"] if d["_id"] == "ZBB")["splits"]["rows"][0]["execution_date"]
    fake, rdb = _fake(R._split_docs(on_file=False))
    r1 = _dm(rdb, S.NOW)
    assert "ZBB" in _picks(r1)                                     # unadjusted, no row on file yet: the finding
    fake["si_share_basis"].docs["ZBB"] = {"_id": "ZBB", "splits": {"status": "ok", "read_at": "2026-12-24T16:00:00Z",
                                                                   "rows": [{"execution_date": split_day,
                                                                             "split_from": 3, "split_to": 1}]}}
    r2 = _dm(rdb, S.NOW)                                           # NO reset_memo()
    assert "ZBB" not in S._held(r2["data"]["rows"]) and _picks(r2) == ["ZAA"]
    TL.clean(rdb)


def test_NEGATIVE_a_record_stored_later_is_read_even_when_its_stamp_is_older(reviewed, flag, egress_off):
    """ZBB never looked up (blocked); a record stored later with an OLDER `read_at` still moves the key (the count)."""
    flag(True)
    docs = R._split_docs(on_file=False)
    docs["si_share_basis"] = [d for d in docs["si_share_basis"] if d["_id"] != "ZBB"]
    fake, rdb = _fake(docs)
    r1 = _dm(rdb, S.NOW)
    assert "ZBB" not in S._held(r1["data"]["rows"]) and _picks(r1) == ["ZAA"]
    fake["si_share_basis"].docs["ZBB"] = {"_id": "ZBB", "splits": {"status": "ok", "read_at": "2026-12-01T00:00:00Z",
                                                                   "rows": []}}
    r2 = _dm(rdb, S.NOW)                                           # NO reset_memo()
    assert "ZBB" in _picks(r2)


def test_NEGATIVE_a_stamp_that_cannot_be_read_is_never_memoised(reviewed, flag, egress_off, monkeypatch):
    flag(True)
    calls = _counting(monkeypatch)
    monkeypatch.setattr(L, "_dm_v2_key", lambda rdb, now: None)
    _, rdb = _fake(R._records(S._docs()))
    _dm(rdb, S.NOW)
    _dm(rdb, S.NOW)
    assert len(calls) == 2 and L._DM_MEMO == {}


def test_NEGATIVE_a_failing_stamp_read_gives_no_key(reviewed, flag, egress_off):
    docs = R._records(S._docs())
    _, rdb = _fake(docs)
    assert L._dm_v2_key(rdb, S.NOW) == ("2026-12-23", L._dm_closed_stamp(rdb), L._dm_splits_stamp(rdb),
                                        L._dm_bill_stamp(L._dm_read_bill(rdb)[0]))
    bad = TL.rdb_of(S.F.fake_db(R._records(S._docs()), fail_names=("si_share_basis",)))
    assert L._dm_v2_key(bad, S.NOW) is None


def test_v1_memo_is_unchanged_a_later_session_still_serves_the_held_entry(reviewed, flag, egress_off, monkeypatch):
    flag(False)
    calls = _counting(monkeypatch)
    _, rdb = _fake(R._records(S._docs()))
    r1, r2 = _dm(rdb, S.NOW), _dm(rdb, LATER)
    assert len(calls) == 1 and r1["freshness"]["computed_at"] == r2["freshness"]["computed_at"]
    assert "key" not in L._DM_MEMO["entry"] and r2["data"]["served_version"] == "v1"


# ═════════════════════════════════════════════ (b) the judge fails closed ════════════════════════════════════════
def _app(**over):
    f = TE.clean()
    for k, v in over.items():
        if v is KeyError:
            f.pop(k, None)
        else:
            f[k] = v
    return E.judge("APP", TE.real("APP"), f, TE.D24)


@pytest.mark.parametrize("over, reason, tag", [
    ({"session": KeyError}, E.SESSION_NOT_READ, E.SESSION_NOT_CHECKED_TAG),
    ({"session": None}, E.SESSION_NOT_READ, E.SESSION_NOT_CHECKED_TAG),
    ({"splits": KeyError}, E.SPLITS_NOT_READ, E.SPLITS_NOT_READ_TAG),
    ({"splits": None}, E.SPLITS_NOT_READ, E.SPLITS_NOT_READ_TAG),
    ({"split_record": E.SPLIT_RECORD_NONE}, E.SPLITS_NOT_READ, E.SPLITS_NOT_READ_TAG),
    ({"split_record": E.SPLIT_RECORD_FAILED}, E.SPLITS_NOT_READ, E.SPLITS_NOT_READ_TAG),
    ({"split_record": "garbage"}, E.SPLITS_NOT_READ, E.SPLITS_NOT_READ_TAG),
    ({"split_record": None}, E.SPLITS_NOT_READ, E.SPLITS_NOT_READ_TAG),
])
def test_NEGATIVE_missing_coverage_blocks_a_name_that_would_be_eligible(over, reason, tag):
    r = _app(**over)
    assert r["status"] == E.BLOCKED and r["reasons"] == [reason] and tag in r["tags"]
    assert r["checks"][reason]["blocks"] is True and r["checks"][reason]["text"]


def test_full_coverage_is_eligible_the_control():
    r = _app(split_record=E.SPLIT_RECORD_ON_FILE)
    assert r["status"] == E.ELIGIBLE and r["reasons"] == []
    for t in (E.SPLITS_NOT_READ_TAG, E.SESSION_NOT_CHECKED_TAG, E.SPLIT_RECORD_NOT_GIVEN_TAG):
        assert t not in r["tags"]


def test_NEGATIVE_no_split_record_given_is_blocked_fail_closed():
    """Pin updated 2026-12-25 (refix): the judge cannot tell 'never looked up' from 'looked up, none' without the
    record, so a caller that passes none is BLOCKED (it was a tag). Both tags say why."""
    r = _app(split_record=KeyError)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLITS_NOT_READ]
    assert E.SPLITS_NOT_READ_TAG in r["tags"] and E.SPLIT_RECORD_NOT_GIVEN_TAG in r["tags"]
    ck = r["checks"][E.SPLITS_NOT_READ]
    assert ck["record_given"] is False and ck["splits_read"] is True and ck["text"] == E.SPLIT_RECORD_NOT_GIVEN_TEXT


def test_NEGATIVE_a_failed_splits_read_does_not_also_claim_the_record_was_missing():
    r = _app(splits=None, split_record=KeyError)
    assert r["reasons"] == [E.SPLITS_NOT_READ] and E.SPLITS_NOT_READ_TAG in r["tags"]
    assert E.SPLIT_RECORD_NOT_GIVEN_TAG not in r["tags"]


@pytest.mark.parametrize("rec, want", [
    (E.SPLIT_RECORD_ON_FILE, E.ELIGIBLE), (E.SPLIT_RECORD_NONE, E.BLOCKED), (E.SPLIT_RECORD_FAILED, E.BLOCKED),
    (None, E.BLOCKED), ("garbage", E.BLOCKED),
])
def test_the_record_riding_with_the_rows_is_read_when_no_split_record_fact_is_given(rec, want):
    r = _app(split_record=KeyError, splits=E.SplitRows([], rec))
    assert r["status"] == want
    assert (r["reasons"] == [E.SPLITS_NOT_READ]) is (want == E.BLOCKED)
    assert E.SPLIT_RECORD_NOT_GIVEN_TAG not in r["tags"]


def test_NEGATIVE_an_explicit_split_record_fact_wins_over_the_rows_record():
    assert _app(split_record=E.SPLIT_RECORD_NONE, splits=E.SplitRows([], E.SPLIT_RECORD_ON_FILE))["status"] == \
        E.BLOCKED
    assert _app(split_record=E.SPLIT_RECORD_ON_FILE, splits=E.SplitRows([], E.SPLIT_RECORD_NONE))["status"] == \
        E.ELIGIBLE


def test_NEGATIVE_a_plain_list_carries_no_record_and_split_rows_survive_a_deepcopy():
    assert _app(split_record=KeyError, splits=[])["status"] == E.BLOCKED
    rows = copy.deepcopy(E.SplitRows([{"execution_date": "2026-07-01", "split_from": 2, "split_to": 1}],
                                     E.SPLIT_RECORD_ON_FILE))
    assert isinstance(rows, E.SplitRows) and rows.split_record == E.SPLIT_RECORD_ON_FILE and len(rows) == 1


def test_NEGATIVE_missing_coverage_wins_over_needs_deal_check_and_over_unknown():
    f = TE.facts(deals_doc=TE.EMPTY)
    f.pop("splits")
    r = E.judge("APP", TE.real("APP"), f, TE.D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLITS_NOT_READ]
    r = E.judge("APP", TE.real("APP"), dict(TE.clean(), session=None, bill=None), TE.D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SESSION_NOT_READ]


def test_NEGATIVE_the_antonacci_build_facts_shape_with_a_failed_calendar_or_splits_read_blocks():
    """`sepa.antonacci.build.heavy` passes {"session": session} and adds "splits" only when the read worked."""
    clean = TE.doc(TE.review("APP"))
    for facts in ({"session": None, "splits": [], "deals_doc": clean}, {"session": TE.D24, "deals_doc": clean}):
        r = E.judge("APP", TE.real("APP"), facts, TE.D24)
        assert r["status"] == E.BLOCKED, facts
    # refix 2026-12-25: the build's plain `load_splits` rows carry no record = blocked; the shared reader's rows do
    plain = E.judge("APP", TE.real("APP"), {"session": TE.D24, "splits": [], "deals_doc": clean}, TE.D24)
    assert plain["status"] == E.BLOCKED and plain["reasons"] == [E.SPLITS_NOT_READ]
    assert E.SPLIT_RECORD_NOT_GIVEN_TAG in plain["tags"]
    db = S.F.fake_db({"si_share_basis": [{"_id": "APP", "splits": {"status": "ok", "rows": []}}]})
    rows = DM.read_splits(["APP"], db=db).get("APP", [])
    ok = E.judge("APP", TE.real("APP"), {"session": TE.D24, "splits": rows, "deals_doc": clean}, TE.D24)
    assert ok["status"] == E.ELIGIBLE and E.SPLIT_RECORD_NOT_GIVEN_TAG not in ok["tags"]
    never = DM.read_splits(["APP"], db=S.F.fake_db({"si_share_basis": []})).get("APP", [])
    r = E.judge("APP", TE.real("APP"), {"session": TE.D24, "splits": never, "deals_doc": clean}, TE.D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLITS_NOT_READ]


def test_every_code_has_a_check_and_the_new_codes_are_last():
    r = _app()
    assert set(r["checks"]) == set(E.CODES)
    assert E.CODES[-2:] == (E.SESSION_NOT_READ, E.SPLITS_NOT_READ)


# ═════════════════════════════════════════════ (b) the one reader hands over the record ══════════════════════════
def test_read_splits_records_tell_looked_up_from_never_looked_up_in_one_find():
    from short_interest.share_basis import GOOD_STATUSES
    db = S.F.fake_db({"si_share_basis": [
        {"_id": "OKR", "splits": {"status": "ok", "rows": [{"execution_date": "2026-07-01", "split_from": 2,
                                                           "split_to": 1}]}},
        {"_id": "OKN", "splits": {"status": "ok", "rows": []}},
        {"_id": "BAD", "splits": {"status": "failed", "rows": []}},
        {"_id": "NOSUB", "sec": {"status": "ok"}}]})
    got = DM.read_splits(["okr", "OKN", "BAD", "NOSUB", "NOPE"], db=db)
    # pin updated 2026-12-25 (refix): every asked name keyed, its rows (`E.SplitRows`) carrying its record
    assert dict(got) == {"OKR": [{"execution_date": "2026-07-01", "split_from": 2, "split_to": 1}], "OKN": [],
                         "BAD": [], "NOSUB": [], "NOPE": []}
    assert all(isinstance(v, E.SplitRows) and v.split_record == got.records[k] for k, v in got.items())
    assert got.records == {"OKR": E.SPLIT_RECORD_ON_FILE, "OKN": E.SPLIT_RECORD_ON_FILE,
                           "BAD": E.SPLIT_RECORD_FAILED, "NOSUB": E.SPLIT_RECORD_NONE, "NOPE": E.SPLIT_RECORD_NONE}
    assert "ok" in GOOD_STATUSES and "failed" not in GOOD_STATUSES
    c = db["si_share_basis"]
    assert c.read_calls == ["find"] and c.write_calls == []


def test_NEGATIVE_read_splits_with_no_store_raises_and_with_no_names_reads_nothing(monkeypatch):
    monkeypatch.setattr(P, "_get_mongo", lambda: None)
    with pytest.raises(SBARS.BarsUnavailable):
        DM.read_splits(["APP"])
    got = DM.read_splits([])
    assert got == {} and got.records == {}


def _engine(splits_fn):
    return DM.compute(scan=T.SCAN, version="v2", bill=T.flat_bill(), at=T.D24, frame_fn=T.frames(),
                      facts_fn=lambda s: {"deals_doc": T.REVIEWED}, splits_fn=splits_fn)


def test_NEGATIVE_the_engine_blocks_a_name_the_reader_never_looked_up():
    def reader(syms):
        out = DM.SplitsOnFile()
        out.records = {s: E.SPLIT_RECORD_ON_FILE for s in syms if s != "CART"}
        return out                                                 # CART absent from records = never looked up
    out = _engine(reader)
    cart = T.row(out, "CART")
    assert cart["status"] == E.BLOCKED and cart["reasons"] == [E.SPLITS_NOT_READ]
    assert E.SPLITS_NOT_READ_TAG in cart["tags"] and [p["symbol"] for p in out["picks"]] == ["LIND", "SGRY"]


def test_an_empty_reader_answer_still_hands_over_its_records():
    """An answer with no split row is falsy; its records must still reach the judge (never `or {}`)."""
    def reader(syms):
        out = DM.SplitsOnFile()
        out.records = {s: E.SPLIT_RECORD_NONE for s in syms}
        return out
    out = _engine(reader)
    assert out["picks"] == [] and all(r["status"] == E.BLOCKED for r in out["rows"])


def test_NEGATIVE_a_plain_reader_with_no_records_blocks_every_name():
    """Pin updated 2026-12-25 (refix): a reader that hands over no per-name record = nobody looked up = no pick."""
    out = _engine(lambda syms: {})
    assert out["picks"] == []
    stocks = [r for r in out["rows"] if E.ETF not in r["reasons"]]
    assert stocks and all(r["status"] == E.BLOCKED and E.SPLITS_NOT_READ in r["reasons"] for r in stocks)
    assert all(E.SPLIT_RECORD_NOT_GIVEN_TAG in r["tags"] for r in stocks)


def test_the_shared_reader_keeps_the_picks_the_control():
    def reader(syms):
        docs = [{"_id": s, "splits": {"status": "ok", "rows": []}} for s in syms]
        return DM.read_splits(syms, db=S.F.fake_db({"si_share_basis": docs}))
    out = _engine(reader)
    assert [p["symbol"] for p in out["picks"]] == ["LIND", "SGRY", "CART"]
    assert all(E.SPLIT_RECORD_NOT_GIVEN_TAG not in r["tags"] for r in out["rows"])


def test_NEGATIVE_never_looked_up_is_blocked_on_the_page_the_tab_and_mcp(reviewed, flag, egress_off, monkeypatch):
    """The caller audit end to end: page route (`main._sepa_dual_momentum_v2` → `engine_kwargs`), Chart Maps
    (`dual_momentum_tab.build` → `engine_kwargs`) and MCP (`_dm_compute_v2` → `read_splits(db=rdb)`) all hand the
    per-name record to the judge; ZAA has no `si_share_basis` record here."""
    flag(True)
    docs = R._records(S._docs())
    docs["si_share_basis"] = [d for d in docs["si_share_basis"] if d["_id"] != "ZAA"]
    page, tab, mcp = R._three(monkeypatch, docs)
    pg = S._held(page["rows"])
    assert pg["ZAA"]["status"] == E.BLOCKED and pg["ZAA"]["reasons"] == [E.SPLITS_NOT_READ]
    assert E.SPLITS_NOT_READ_TAG in pg["ZAA"]["tags"]
    assert R._picks(page) == [p["symbol"] for p in tab["picks"]] == _picks(mcp) == ["ZBB"]
    assert "ZAA" not in S._held(mcp["data"]["rows"]) and "ZAA" not in R._tab_held(tab)
