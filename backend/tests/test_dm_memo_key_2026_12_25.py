"""DM v2 MCP memo key, re-keyed 2026-12-25 (package G3_memo): `mcp_rs.lists._dm_v2_key`.

The old key held the NEWEST `price_cache.cached_at`. price_cache is rewritten all day (measured 35-60 rows an hour
10:00-20:00 UTC), so in market hours the memo almost never hit and every MCP read recomputed the whole universe. The
judge counts only CLOSED bars, so the key now holds what can change the answer:

  session   the house calendar's last session at `now` (`sepa.dual_momentum.last_session`)
  closed    one projected find on `price_cache` (last two bars): each doc's newest CLOSED bar day by
            `mcp_rs.bars_ro.closed_split`'s own rule (store stamp at or past that day's close + the house settle, else
            the bar before), or "bad" (rule 6); a count + a digest
  splits    one find on `si_share_basis`: record count, newest `splits.read_at`, total split-row count, a digest of
            every record's rows + status (the nit: a row written into an existing record with no newer `read_at`)
  bill      the stored bill as read (`sepa.bills.read_stored`)

Any stamp that cannot be read = None = nothing served from, or kept in, the memo. v1's memo is untouched.
NEGATIVE cases are mandatory (Rule #6). ZAA / ZBB / ZCC and their bars are the INVENTED fixtures of
tests/test_dm_surfaces_v2_2026_12_24.py and tests/test_dm_refix_2026_12_25.py.
"""
from __future__ import annotations

import copy
from datetime import date, datetime

import pandas as pd
import pytest

from mcp_rs import bars_ro
from mcp_rs import lists as L
from sepa import bills as BL
from sepa import dual_momentum as DM
from tests import test_dm_refix_2026_12_25 as R
from tests import test_dm_surfaces_v2_2026_12_24 as S
from tests import test_mcp_ctx_lists_2026_12_24 as TL
from tests.split_market_fixture import market_on_file, put_market  # noqa: F401
from tests.test_dm_surfaces_v2_2026_12_24 import egress_off, flag, reviewed  # noqa: F401
from tests.test_dual_momentum_v2_2026_12_24 import h15_on_dec_24  # noqa: F401  autouse: see its note
from tests.test_mcp_ctx_lists_2026_12_24 import _reset, egress  # noqa: F401

def _et(y, mo, d, h, mi, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=R.ET)


def _fake(docs):
    fake = S.F.fake_db(copy.deepcopy(docs))
    L.reset_memo()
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


def _settled(d):
    """The house proof time of day `d`'s bar: its close (13:00 on a half day) + the settle — the engine's own rule."""
    return bars_ro.close_epoch(d) + bars_ro.settle_sec()


def _partial_rewrite(fake, at: datetime, bump: float):
    """An intraday rewrite: every doc gains (or re-writes) an UNFINISHED bar dated `at`'s day, stamped `at`."""
    day = at.date().isoformat()
    for d in fake["price_cache"].docs.values():
        bars = d["bars"]
        if bars[-1]["date"][:10] == day:
            bars.pop()
        last = bars[-1]
        c = round(last["close"] * (1.0 + bump), 4)
        bars.append({"date": f"{day}T05:00:00", "open": last["close"], "high": max(c, last["close"]),
                     "low": min(c, last["close"]), "close": c, "volume": 12345.0 + 1000 * bump})
        d["cached_at"] = at.timestamp()


# ═════════════════════════════════════════════ an intraday rewrite keeps the memo ════════════════════════════════
def test_an_intraday_rewrite_of_an_unfinished_bar_does_not_miss_the_memo(reviewed, flag, egress_off, monkeypatch):
    flag(True)
    calls = _counting(monkeypatch)
    fake, rdb = _fake(R._records(S._docs()))
    t0 = _et(2026, 12, 24, 10, 0)                                  # half day 12-24, before its 13:00 close
    r1 = _dm(rdb, t0)
    key = L._DM_MEMO["entry"]["key"]
    for i, minute in enumerate((15, 30, 45)):                       # three rewrites of the unfinished 12-24 bar
        _partial_rewrite(fake, _et(2026, 12, 24, 10, minute), bump=0.01 * (i + 1))
        r = _dm(rdb, _et(2026, 12, 24, 10, minute + 5))
        assert r["freshness"]["computed_at"] == r1["freshness"]["computed_at"]
        assert L._DM_MEMO["entry"]["key"] == key
    assert len(calls) == 1 and _picks(r1) == ["ZAA", "ZBB"]
    L.reset_memo()
    fresh = _dm(rdb, _et(2026, 12, 24, 10, 50))                     # the held answer IS the fresh one
    assert len(calls) == 2 and _picks(fresh) == _picks(r1)
    held = {x["symbol"]: (x["status"], x["reasons"], x["rank"]) for x in r1["data"]["rows"]}
    assert {x["symbol"]: (x["status"], x["reasons"], x["rank"]) for x in fresh["data"]["rows"]} == held
    TL.clean(rdb)


def test_NEGATIVE_the_old_key_newest_cached_at_moves_on_every_rewrite_the_new_stamp_does_not():
    """The finding reproduced: the newest store stamp changes on each intraday rewrite; the closed-bar stamp holds."""
    fake = S.F.fake_db(copy.deepcopy(R._records(S._docs())))
    rdb = TL.rdb_of(fake)

    def newest():
        return max(d["cached_at"] for d in fake["price_cache"].docs.values())
    a_new, a_closed = newest(), L._dm_closed_stamp(rdb)
    _partial_rewrite(fake, _et(2026, 12, 24, 11, 0), bump=0.02)
    assert newest() != a_new and L._dm_closed_stamp(rdb) == a_closed


# ═════════════════════════════════════════════ a bar that becomes closed misses ══════════════════════════════════
def test_NEGATIVE_a_doc_that_becomes_closed_after_the_close_misses_the_memo(reviewed, flag, egress_off, monkeypatch):
    """12-24 17:00 (session 12-24): ZBB is stamped 11:00, so its 12-24 bar is unfinished (blocked `history`). It is
    re-cached after the close with the SAME bars: that bar is now closed, the key moves, ZBB is rebuilt."""
    flag(True)
    calls = _counting(monkeypatch)
    fake, rdb = _fake(R._mixed_docs())
    r1 = _dm(rdb, R.NOW_1700)
    assert "ZBB" not in _picks(r1) and _picks(r1) == ["ZAA"]
    fake["price_cache"].docs["ZBB"]["cached_at"] = _et(2026, 12, 24, 17, 5).timestamp()
    r2 = _dm(rdb, _et(2026, 12, 24, 17, 10))                        # same session, NO reset_memo()
    assert len(calls) == 2 and "ZBB" in _picks(r2)
    assert r2["freshness"]["computed_at"] != r1["freshness"]["computed_at"]
    TL.clean(rdb)


def test_NEGATIVE_a_stale_doc_rewritten_after_the_sessions_close_misses_the_memo(reviewed, flag, egress_off,
                                                                                  monkeypatch):
    """ZBB cached at 12-23 15:00 ET (its 12-23 bar unfinished). At 12-24 10:00 it is rewritten with a 12-24 bar: its
    12-23 bar is now closed (a later bar is on file), so the key moves."""
    flag(True)
    calls = _counting(monkeypatch)
    docs = R._records(S._docs())
    for d in docs["price_cache"]:
        if d["symbol"] == "ZBB":
            d["cached_at"] = _et(2026, 12, 23, 15, 0).timestamp()
    fake, rdb = _fake(docs)
    r1 = _dm(rdb, _et(2026, 12, 24, 10, 0))
    assert "ZBB" not in _picks(r1)
    zbb = fake["price_cache"].docs["ZBB"]
    zbb["bars"].append(dict(zbb["bars"][-1], date="2026-12-24T05:00:00", volume=999.0))
    zbb["cached_at"] = _et(2026, 12, 24, 10, 5).timestamp()
    r2 = _dm(rdb, _et(2026, 12, 24, 10, 10))
    assert len(calls) == 2 and "ZBB" in _picks(r2)


def test_NEGATIVE_a_newer_closed_bar_on_file_moves_the_stamp_a_gap_fill():
    docs = R._records(S._docs())
    full = {d["symbol"]: copy.deepcopy(d["bars"]) for d in docs["price_cache"]}
    for d in docs["price_cache"]:
        if d["symbol"] == "ZCC":
            d["bars"] = d["bars"][:-1]                              # 12-22 is its newest bar
    fake = S.F.fake_db(docs)
    rdb = TL.rdb_of(fake)
    a = L._dm_closed_stamp(rdb)
    fake["price_cache"].docs["ZCC"]["bars"] = full["ZCC"]            # the 12-23 bar filled in, same store stamp
    assert L._dm_closed_stamp(rdb) != a


def test_NEGATIVE_a_history_marked_bad_moves_the_stamp_and_a_new_doc_does_too():
    fake = S.F.fake_db(copy.deepcopy(R._records(S._docs())))
    rdb = TL.rdb_of(fake)
    a = L._dm_closed_stamp(rdb)
    fake["price_cache"].docs["ZAA"]["cached_at"] = 0                 # rule 6: marked bad, waiting for a refetch
    b = L._dm_closed_stamp(rdb)
    assert b != a
    fake["price_cache"].docs["ZNEW"] = {"_id": "ZNEW", "symbol": "ZNEW", "cached_at": 0, "bars": []}
    assert L._dm_closed_stamp(rdb)[0] == b[0] + 1


# ═════════════════════════════════════════════ a session change misses ═══════════════════════════════════════════
def test_NEGATIVE_a_session_change_misses_and_the_same_session_hits(reviewed, flag, egress_off, monkeypatch):
    flag(True)
    calls = _counting(monkeypatch)
    _, rdb = _fake(R._records(S._docs()))
    proof = _settled(date(2026, 12, 24))                            # the half day: 13:00 + the house settle
    before = datetime.fromtimestamp(proof - 1, tz=R.ET)
    after = datetime.fromtimestamp(proof, tz=R.ET)
    r1 = _dm(rdb, _et(2026, 12, 24, 10, 0))
    _dm(rdb, before)
    assert len(calls) == 1 and L._DM_MEMO["entry"]["key"][0] == "2026-12-23"
    r3 = _dm(rdb, after)
    assert len(calls) == 2 and L._DM_MEMO["entry"]["key"][0] == "2026-12-24"
    assert r3["data"]["regime"]["session"] == "2026-12-24" and r1["data"]["regime"]["session"] == "2026-12-23"


# ═════════════════════════════════════════════ a new split misses ════════════════════════════════════════════════
def _zbb_split(docs_on):
    return next(d for d in docs_on["si_share_basis"] if d["_id"] == "ZBB")["splits"]["rows"][0]


def test_NEGATIVE_a_split_row_written_into_an_existing_record_with_the_same_read_at_misses(reviewed, flag,
                                                                                           egress_off, monkeypatch):
    """The nit: the record and its `read_at` are unchanged, only a row is added. The row count / digest catch it."""
    flag(True)
    calls = _counting(monkeypatch)
    fake, rdb = _fake(R._split_docs(on_file=False))
    r1 = _dm(rdb, S.NOW)
    assert "ZBB" in _picks(r1)                                       # unadjusted, no row on file: the finding
    rec = fake["si_share_basis"].docs["ZBB"]
    read_at = rec["splits"]["read_at"]
    rec["splits"]["rows"].append(_zbb_split(R._split_docs(on_file=True)))
    assert rec["splits"]["read_at"] == read_at
    r2 = _dm(rdb, S.NOW)
    assert len(calls) == 2 and "ZBB" not in S._held(r2["data"]["rows"]) and _picks(r2) == ["ZAA"]
    TL.clean(rdb)


def test_NEGATIVE_a_new_split_record_or_a_newer_read_at_moves_the_splits_stamp():
    fake = S.F.fake_db(copy.deepcopy(R._split_docs(on_file=False)))
    rdb = TL.rdb_of(fake)
    a = L._dm_splits_stamp(rdb)
    n, newest, rows_n, _ = a
    assert rows_n == 0 and newest == repr(S.SPLITS_READ_AT)
    fake["si_share_basis"].docs["ZBB"]["splits"]["read_at"] = "2026-12-24T16:00:00Z"
    b = L._dm_splits_stamp(rdb)
    assert b != a and b[1] == repr("2026-12-24T16:00:00Z")
    fake["si_share_basis"].docs["ZQQ"] = {"_id": "ZQQ", "splits": {"status": "ok", "rows": [], "read_at": "2026-01-01"}}
    c = L._dm_splits_stamp(rdb)
    assert c[0] == n + 1 and c[1] == b[1]                           # an OLDER read_at: the count still moves
    fake["si_share_basis"].docs["ZQQ"]["splits"]["status"] = "failed"
    d = L._dm_splits_stamp(rdb)
    assert d != c                                                   # a record's status is in the digest
    for k, v in (("since", "2026-01-01"), ("error", "Timeout"), ("error_at", "2026-12-24T18:00:00Z")):
        fake["si_share_basis"].docs["ZQQ"]["splits"][k] = v         # 2026-12-25: so are its dates and last failure
        e = L._dm_splits_stamp(rdb)
        assert e != d, k
        d = e
    doc = {"_id": "corp|2026-12-23", "date": "2026-12-23", "splits": [], "n_split": 0, "after_open": False,
           "read_at": "2026-12-23T12:00:00+00:00"}
    fake["ssr_rule_201"].docs[doc["_id"]] = doc                     # and the by-day corporate-action docs
    e = L._dm_splits_stamp(rdb)
    assert e != d
    fake["ssr_rule_201"].docs[doc["_id"]] = dict(doc, after_open=True, read_at="2026-12-23T18:00:00+00:00")
    f = L._dm_splits_stamp(rdb)
    assert f != e
    fake["ssr_rule_201"].docs["corpstate|2026-12-23"] = {"_id": "corpstate|2026-12-23", "attempt_at": "x"}
    assert L._dm_splits_stamp(rdb) == f                             # a try that proved nothing is not evidence


# ═════════════════════════════════════════════ the bill ══════════════════════════════════════════════════════════
def test_NEGATIVE_a_new_bill_read_misses_the_memo(reviewed, flag, egress_off, monkeypatch):
    flag(True)
    calls = _counting(monkeypatch)
    fake, rdb = _fake(R._records(S._docs()))
    _dm(rdb, S.NOW)
    _dm(rdb, S.NOW)
    assert len(calls) == 1
    fake["antonacci_inputs"].docs[BL.READ_ID]["read_at"] = "2026-12-24T09:05:00-05:00"
    _dm(rdb, S.NOW)
    assert len(calls) == 2
    row = next(k for k in fake["antonacci_inputs"].docs if k != BL.READ_ID)
    fake["antonacci_inputs"].docs[row]["yield_pct"] = 4.25           # one observation revised
    _dm(rdb, S.NOW)
    assert len(calls) == 3


def test_the_bill_stamp_is_none_when_not_loaded_and_the_same_series_gives_the_same_stamp():
    assert L._dm_bill_stamp(None) is None
    assert L._dm_bill_stamp(S.BILL) == L._dm_bill_stamp(BL.from_rows(copy.deepcopy(S.BILL_ROWS)))
    assert L._dm_bill_stamp(S.BILL) != L._dm_bill_stamp(BL.from_rows(S._bill_rows(pct=4.5)))


def test_NEGATIVE_two_series_that_differ_only_in_the_days_printed_as_a_dot_have_different_stamps():
    """The accrual carries a rate over a closed day only when its "." is in the read, so the "." days are part of it."""
    obs = [("2026-11-10", 4.0), ("2026-11-12", 4.0)]
    at = "2026-12-24T07:05:00-05:00"
    shown, not_shown = BL.make_series("DGS1MO", obs, at, "x", ["2026-11-11"]), BL.make_series("DGS1MO", obs, at, "x")
    # the coverage moves too, so a pair with one coverage is compared as well: only the "." day differs there
    same = BL.BillSeries(shown.series, shown.observations, shown.covered_to, at, "x", (), shown.covered_from)
    w = (date(2026, 11, 10), date(2026, 11, 13), "2026-12-24T10:00:00-05:00")
    assert BL.accrue(shown, *w).value is not None and BL.accrue(same, *w).value is None
    assert len({L._dm_bill_stamp(s) for s in (shown, not_shown)}) == 2
    assert L._dm_bill_stamp(shown) != L._dm_bill_stamp(same)
    assert L._dm_bill_stamp(shown) == L._dm_bill_stamp(BL.make_series("DGS1MO", obs, at, "x", ["2026-11-11"]))


# ═════════════════════════════════════════════ a failed stamp read serves fresh ══════════════════════════════════
def _boom(*a, **k):
    raise RuntimeError("store down")


@pytest.mark.parametrize("target", ["_dm_closed_stamp", "_dm_splits_stamp", "bill", "session"])
def test_NEGATIVE_a_failed_stamp_read_serves_fresh_and_keeps_nothing(reviewed, flag, egress_off, monkeypatch,
                                                                     target):
    flag(True)
    calls = _counting(monkeypatch)
    _, rdb = _fake(R._records(S._docs()))
    _dm(rdb, S.NOW)
    assert len(calls) == 1 and L._DM_MEMO                           # a clean read is held
    if target == "bill":
        monkeypatch.setattr(BL, "read_stored", _boom)
    elif target == "session":
        monkeypatch.setattr(DM, "last_session", lambda t: None)
    else:
        monkeypatch.setattr(L, target, _boom)
    assert L._dm_v2_key(rdb, S.NOW) is None
    _dm(rdb, S.NOW)
    _dm(rdb, S.NOW)
    assert len(calls) == 3 and L._DM_MEMO == {}                     # nothing served from, or kept in, the memo


@pytest.mark.parametrize("coll", ["price_cache", "si_share_basis", "ssr_rule_201", "antonacci_inputs"])
def test_NEGATIVE_a_failing_store_gives_no_key(coll):
    bad = TL.rdb_of(S.F.fake_db(R._records(S._docs()), fail_names=(coll,)))
    assert L._dm_v2_key(bad, S.NOW) is None


def test_the_key_is_session_closed_splits_bill_and_reads_once_each_collection():
    docs = R._records(S._docs())
    fake = S.F.fake_db(copy.deepcopy(docs))
    rdb = TL.rdb_of(fake)
    k = L._dm_v2_key(rdb, S.NOW)
    assert k[0] == "2026-12-23" and k[1] == L._dm_closed_stamp(rdb) and k[2] == L._dm_splits_stamp(rdb)
    assert k[3] == L._dm_bill_stamp(BL.read_stored(rdb)) and k[1][0] == len(docs["price_cache"])
    fake2 = S.F.fake_db(copy.deepcopy(docs))
    L._dm_v2_key(TL.rdb_of(fake2), S.NOW)
    for c in ("price_cache", "si_share_basis", "ssr_rule_201", "antonacci_inputs"):
        assert fake2[c].read_calls == ["find"], c
    assert fake2.write_calls() == []
    assert L.DM_CLOSED_PROJ["bars"] == {"$slice": -2} and L.DM_CLOSED_PROJ["_id"] == 0


# ═════════════════════════════════════════════ v1 is untouched ═══════════════════════════════════════════════════
def test_NEGATIVE_v1_reads_no_stamp_and_its_memo_has_no_key(reviewed, flag, egress_off, monkeypatch):
    flag(False)
    calls = _counting(monkeypatch)
    for name in ("_dm_closed_stamp", "_dm_splits_stamp", "_dm_read_bill", "_dm_v2_key"):
        monkeypatch.setattr(L, name, lambda *a, **k: (_ for _ in ()).throw(AssertionError("v1 read a v2 stamp")))
    fake, rdb = _fake(R._records(S._docs()))
    _dm(rdb, S.NOW)
    _partial_rewrite(fake, _et(2026, 12, 24, 10, 30), bump=0.01)
    _dm(rdb, R.NOW_1700)
    assert len(calls) == 1 and "key" not in L._DM_MEMO["entry"] and L._DM_MEMO["entry"]["version"] == "v1"


# ═════════════════════════════════════════════ the closed day = closed_split's rule ═══════════════════════════════
def _bars_for(days, fmt):
    return [{"date": fmt(d), "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0 + i, "volume": 1.0}
            for i, d in enumerate(days)]


def _split_day(bars, cached_at):
    df = pd.DataFrame(bars)
    df["date"] = pd.to_datetime(df["date"])
    df = df.set_index("date")[list(L.OHLCV)]
    out = bars_ro.closed_split(df, cached_at)
    c = out.get("closed")
    if c is None:
        return L.DM_STAMP_BAD if bars_ro.is_bad_cached_at(cached_at) else L.DM_STAMP_NONE
    return bars_ro.stored_day(c.index[-1]).isoformat() if len(c) else L.DM_STAMP_NONE


D22, D23, D24 = date(2026, 12, 22), date(2026, 12, 23), date(2026, 12, 24)
FMTS = {"iso_str": lambda d: f"{d.isoformat()}T05:00:00", "datetime": lambda d: datetime(d.year, d.month, d.day, 5)}


@pytest.mark.parametrize("fmt", sorted(FMTS))
@pytest.mark.parametrize("days, cached_at", [
    ((D22, D23), _settled(D23)),                                    # exactly at the proof time: closed
    ((D22, D23), _settled(D23) - 1),                                # one second short: the bar before
    ((D22, D23), _et(2026, 12, 23, 11, 0).timestamp()),             # intraday: the bar before
    ((D23, D24), _settled(D24)),                                    # half day 12-24, 13:00 + settle
    ((D23, D24), _et(2026, 12, 24, 12, 59).timestamp()),            # before the half-day close
    ((D23, D24), _et(2026, 12, 24, 15, 59).timestamp()),            # well after the half-day close
    ((D24,), _et(2026, 12, 24, 10, 0).timestamp()),                 # one bar, unfinished: none closed
    ((D24,), _settled(D24) + 60),                                   # one bar, closed
])
def test_closed_day_is_closed_splits_rule(fmt, days, cached_at):
    bars = _bars_for(days, FMTS[fmt])
    assert L._closed_day({"cached_at": cached_at, "bars": bars}) == _split_day(bars, cached_at)


@pytest.mark.parametrize("cached_at", [0, None, True, -5, float("nan"), "1766584800"])
def test_NEGATIVE_a_bad_store_stamp_is_bad_never_a_day(cached_at):
    bars = _bars_for((D22, D23), FMTS["iso_str"])
    assert L._closed_day({"cached_at": cached_at, "bars": bars}) == L.DM_STAMP_BAD
    assert L._closed_day({"cached_at": S.CLOSED_AT, "bars": bars}) == "2026-12-23"   # the control


@pytest.mark.parametrize("doc", [{"cached_at": 1.0e9, "bars": []}, {"cached_at": 1.0e9}, {"cached_at": 1.0e9,
                                                                                         "bars": "x"}, None])
def test_NEGATIVE_no_bar_on_file_is_none(doc):
    assert L._closed_day(doc) in (L.DM_STAMP_NONE, L.DM_STAMP_BAD)
    if isinstance(doc, dict):
        assert L._closed_day(doc) == L.DM_STAMP_NONE


def test_the_stamp_does_not_depend_on_the_store_order():
    docs = R._records(S._docs())
    a = L._dm_closed_stamp(TL.rdb_of(S.F.fake_db(docs)))
    rev = dict(docs, price_cache=list(reversed(docs["price_cache"])))
    assert L._dm_closed_stamp(TL.rdb_of(S.F.fake_db(rev))) == a
