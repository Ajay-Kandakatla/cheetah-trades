"""🔌 `list_board` reader — mcp_rs/lists.py (SPEC v2 mcp ctx 2026-12-24 §2.6, WP-5).

Every read goes through `mcp_rs.db.ReadDb` over the in-memory fakes (tests/_mcp_rs_fakes.py), so a write, an index or a
`db.name` attribute read lands in the ReadLog as `refused` and these tests see it. The egress fixture makes any own
Mongo client, `company_names.name_for`, `prices.load_prices` or a provider fetch RAISE and counts the attempt.
Stock Fessor fixtures = tests/test_stockfessor_board.py's synthetic day docs, stored in their physical collections.
"""
from __future__ import annotations

import copy
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from mcp_rs import db as D
from mcp_rs import envelope as E
from mcp_rs import lists as L
from mcp_rs import paging as PG
from tests import _mcp_rs_fakes as F
from tests import test_stockfessor_board as SFB

DM_NOW = datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc)          # 10:00 ET, the half day
CLOSED_AT = datetime(2026, 12, 24, 5, 0, tzinfo=timezone.utc).timestamp()   # after 12-23's close + settle
PARTIAL_AT = datetime(2026, 12, 24, 15, 30, tzinfo=timezone.utc).timestamp()  # 10:30 ET, before the 13:00 close


# ── hermetic: the genuine reader functions, captured at collection (2026-12-24, reliable MCP data) ─────────────────
# In a FULL run tests/test_board_metrics.py::test_attach_puts_FLAT_keys_on_a_row_and_leaves_an_unknown_row_alone
# assigns `BM.snapshot = lambda …` without monkeypatch (it runs before this module and is never undone), so the growth
# rows lost their balance sheet here (KeyError 'shares_yoy_pct'). Collection imports this module before any test
# runs, so these are the module's own functions; the autouse fixture below puts them back for every test here.
# Hermetic too: `sepa.dual_momentum` → `sepa.scanner` → `sepa.insider` makes an `asyncio.Lock()` at import, which on
# Python 3.9 needs a current event loop. Imported lazily by lists.py, it raised RuntimeError when a test before this
# module had run `asyncio.run` (which leaves no current loop), e.g. tests/test_mcp_http_guard_2026_12_24.py. Importing
# it here, at collection, binds it before any test runs.
import sepa.dual_momentum  # noqa: E402,F401


def _genuine_readers() -> dict:
    from growth import earnings_fresh as EF
    from sepa import board_metrics as BM
    return {(BM, "snapshot"): BM.snapshot, (BM, "attach"): BM.attach, (EF, "attach"): EF.attach,
            (EF, "read_one"): EF.read_one}


_GENUINE = _genuine_readers()


def _is_own(mod, fn) -> bool:
    return getattr(fn, "__module__", None) == mod.__name__ and "<" not in getattr(fn, "__qualname__", "<")


# ── shared fixtures ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    from chart_maps.stockfessor import rules as SFR
    for (mod, name), fn in _GENUINE.items():
        assert _is_own(mod, fn), (mod.__name__, name)              # captured before any test could replace it
        monkeypatch.setattr(mod, name, fn)
    monkeypatch.delenv(SFR.SF_ENV_SWITCH, raising=False)
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", "2026-12-07")
    L.reset_memo()
    yield
    L.reset_memo()


class Egress:
    def __init__(self):
        self.calls: list = []

    def trap(self, name):
        def _raise(*a, **k):
            self.calls.append(name)
            raise AssertionError(f"{name} must never be called by lists.read")
        return _raise


@pytest.fixture
def egress(monkeypatch):
    import pymongo
    from sepa import company_names as CN
    from sepa import prices as P
    eg = Egress()
    monkeypatch.setattr(CN, "name_for", eg.trap("company_names.name_for"))
    monkeypatch.setattr(P, "load_prices", eg.trap("prices.load_prices"))
    monkeypatch.setattr(P, "_fetch_one", eg.trap("prices._fetch_one"))
    monkeypatch.setattr(P, "_get_mongo", eg.trap("prices._get_mongo"))
    monkeypatch.setattr(pymongo, "MongoClient", eg.trap("pymongo.MongoClient"))
    return eg


def rdb_of(fake):
    r = D.ReadDb(fake)
    r.bind(D.ReadLog())
    return r


def read(rdb, now, **args):
    return L.read(rdb, now, args)


def clean(rdb):
    lg = rdb.current_log()
    assert lg.refused == [] and lg.stray == [], (lg.refused, lg.stray)
    return lg


def page_all(rdb, now, board, limit):
    out, cur, n = [], "", 0
    while True:
        r = read(rdb, now, board=board, limit=limit, cursor=cur)
        out.extend(r["data"]["rows"])
        n += 1
        cur = r["data"]["page"]["next_cursor"]
        if not r["data"]["page"]["has_more"]:
            assert cur is None
            return out, n, r


# ── 🏎️ Dual Momentum fixtures ───────────────────────────────────────────────────────────────────────────────────
def pbars(n, start, ret, last=date(2026, 12, 23)):
    days = pd.bdate_range(end=pd.Timestamp(last), periods=n)
    px, out = float(start), []
    for i, d in enumerate(days):
        px *= (1.0 + ret)
        out.append({"date": d.strftime("%Y-%m-%dT05:00:00"), "open": round(px * 0.99, 4), "high": round(px * 1.01, 4),
                    "low": round(px * 0.98, 4), "close": round(px, 4), "volume": 1_000_000.0 + 1000 * i})
    return out


def price_doc(sym, bars, cached_at=CLOSED_AT):
    return {"_id": sym, "symbol": sym, "cached_at": cached_at, "bars": bars}


SYMS_UP = {"AAA": 0.004, "BBB": 0.002, "GGG": 0.003, "HHH": 0.0015}


def dm_docs(*, run_id="run1", generated_at=1766584800, stage_int=True, universe=10, analyzed=8, extra_run=None):
    snaps, prices = [], []
    for sym, ret in SYMS_UP.items():
        prices.append(price_doc(sym, pbars(300, 10.0, ret)))
    prices.append(price_doc("CCC", pbars(300, 10.0, -0.002)))                 # 12m < 0 → never a pick
    prices.append(price_doc("DDD", pbars(20, 10.0, 0.01)))                    # < 30 bars → skipped
    prices.append(price_doc("EEE", pbars(300, 10.0, 0.005), cached_at=0))     # marked bad → skipped
    fff = pbars(300, 10.0, 0.0025, last=date(2026, 12, 24))
    prices.append(price_doc("FFF", fff, cached_at=PARTIAL_AT))                # today's partial bar
    prices.append(price_doc("SPY", pbars(300, 500.0, 0.0005)))
    for i, sym in enumerate(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG", "HHH"]):
        snaps.append({"_id": f"{run_id}:{sym}", "scan_run_id": run_id, "symbol": sym, "rs_rank": 90 - i,
                      "stage": 2 if stage_int else {"stage": 2}, "entry_setup": {"type": "vcp"} if i % 2 else None})
    runs = [{"_id": run_id, "generated_at": generated_at, "date_et": "2026-12-24", "universe_size": universe,
             "analyzed": analyzed}]
    if extra_run:
        runs.append(extra_run)
    names = [{"_id": "AAA", "symbol": "AAA", "name": "Alpha Corp", "cached_at": 1.0}]
    return {"scan_runs": runs, "candidate_snapshots": snaps, "price_cache": prices, "company_names_cache": names}


def expected_picks(docs, top_n):
    """The engine over FULL frames built the cached_frame_meta way, stage wrapped, names given — independent of lists."""
    from sepa import dual_momentum as DM
    from sepa import prices as P
    by = {d["symbol"]: d for d in docs["price_cache"]}

    def frame(sym):
        d = by.get(sym)
        if not d or not d.get("cached_at"):
            return None
        df = pd.DataFrame(d["bars"])
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date")[["open", "high", "low", "close", "volume"]]
        return P._drop_phantom_tail(P._cut_foreign_head(df, sym))

    rows = [{"symbol": s["symbol"], "name": s["symbol"], "rs_rank": s["rs_rank"], "stage": {"stage": s["stage"]},
             "entry_setup": s["entry_setup"]} for s in docs["candidate_snapshots"]]
    return DM.compute(top_n=top_n, scan={"all_results": rows}, frame_fn=frame)


# ═════════════════════════════════ Dual Momentum ═════════════════════════════════
def test_dm_ranks_int_stage_rows_equal_to_the_engine_and_never_calls_name_for_or_load_prices(egress):
    from chart_maps import board as CB
    docs = dm_docs()
    rdb = rdb_of(F.fake_db(docs))
    r = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    assert r["status"] == "ok" and r["error"] is None
    exp = expected_picks(docs, CB.LIMIT_MAX)
    got = r["data"]["rows"]
    assert [x["symbol"] for x in got] == [p["symbol"] for p in exp["picks"]]
    for g, e in zip(got, exp["picks"]):
        for k in ("rank", "return_1m", "return_3m", "return_6m", "return_12m", "score", "rs_rank", "stage"):
            assert g[k] == e[k], k
        assert g["is_sepa_candidate"] is None
    assert "CCC" not in [x["symbol"] for x in got]
    assert egress.calls == []
    clean(rdb)


def test_NEGATIVE_the_raw_int_stage_breaks_the_engine_so_the_wrap_is_load_bearing():
    from sepa import dual_momentum as DM
    with pytest.raises(AttributeError):
        DM.compute(top_n=5, scan={"all_results": [{"symbol": "AAA", "name": "AAA", "stage": 2}]},
                   frame_fn=lambda s: pd.DataFrame({"close": [float(i + 1) for i in range(300)]}))


def test_dm_top_n_is_the_page_pool_constant():
    from chart_maps import board as CB
    assert CB.LIMIT_MAX == 80                                       # spec §1.6 / §2.6 "top 80"


def test_dm_names_come_from_the_cache_else_the_symbol(egress):
    rdb = rdb_of(F.fake_db(dm_docs()))
    r = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    by = {x["symbol"]: x for x in r["data"]["rows"]}
    assert by["AAA"]["name"] == "Alpha Corp"
    assert by["BBB"]["name"] == "BBB"
    assert any("no stored company name" in n for n in r["notes"])
    assert all(x["name"] for x in r["data"]["rows"])


def test_dm_coverage_skipped_and_partial_counts(egress):
    rdb = rdb_of(F.fake_db(dm_docs()))
    r = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    cov = r["coverage"]
    assert (cov["universe_n"], cov["screened_n"], cov["unscreened_n"]) == (10, 8, 2)
    assert cov["universe_n"] == cov["screened_n"] + cov["unscreened_n"] and cov["coverage_known"] is True
    assert cov["read_n"] == 8 and cov["ranked_n"] == 6 and cov["skipped_n"] == 2        # DDD short, EEE marked bad
    assert cov["bad_history_n"] == 1
    assert r["data"]["partial_bar_n"] == 1                                              # FFF
    assert L.DM_RETURNS_NOTE.format(n=1) in r["notes"]
    assert "FFF" in [x["symbol"] for x in r["data"]["rows"]]          # the page keeps the partial bar: so does this
    assert r["data"]["measured"] == L.DM_MEASURED
    assert r["null_reasons"]["rows[].is_sepa_candidate"] == L.DM_CAND_REASON


def test_NEGATIVE_dm_partial_count_is_by_closed_split_not_by_date(egress, monkeypatch):
    """A history cached AFTER the close is not partial, whatever its last date."""
    docs = dm_docs()
    for d in docs["price_cache"]:
        if d["symbol"] == "FFF":
            d["cached_at"] = datetime(2026, 12, 24, 18, 5, tzinfo=timezone.utc).timestamp()   # 13:05 ET, half day
    r = read(rdb_of(F.fake_db(docs)), DM_NOW, board="dual_momentum", limit=50)
    assert r["data"]["partial_bar_n"] == 0


def test_NEGATIVE_dm_inconsistent_coverage_is_served_as_stored_and_flagged(egress):
    rdb = rdb_of(F.fake_db(dm_docs(universe=5, analyzed=8)))
    r = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    cov = r["coverage"]
    assert cov["coverage_known"] is False and cov["unscreened_n"] is None
    assert (cov["universe_n"], cov["screened_n"]) == (5, 8)
    assert r["null_reasons"]["coverage.unscreened_n"] == L.COVERAGE_UNKNOWN


def test_dm_memo_is_one_entry_per_scan_id_and_a_new_scan_drops_it(egress):
    fake = F.fake_db(dm_docs())
    rdb = rdb_of(fake)
    read(rdb, DM_NOW, board="dual_momentum", limit=50)
    n1 = len(fake["price_cache"].read_calls)
    assert n1 > 0
    read(rdb, DM_NOW, board="dual_momentum", limit=50)
    assert len(fake["price_cache"].read_calls) == n1                       # memo hit: no price read
    fake["scan_runs"].docs["run2"] = {"_id": "run2", "generated_at": 1766588400, "date_et": "2026-12-24",
                                      "universe_size": 10, "analyzed": 8}
    for d in list(fake["candidate_snapshots"].docs.values()):
        nd = dict(d, _id="run2:" + d["symbol"], scan_run_id="run2")
        fake["candidate_snapshots"].docs[nd["_id"]] = nd
    r = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    assert len(fake["price_cache"].read_calls) > n1                        # recomputed
    assert r["freshness"]["scan_run_id"] == "run2"
    assert len(L._DM_MEMO) == 1 and L._DM_MEMO["entry"]["run_id"] == "run2"


def test_dm_pages_by_value_to_the_end_without_loss_or_repeat(egress):
    rdb = rdb_of(F.fake_db(dm_docs()))
    full = read(rdb, DM_NOW, board="dual_momentum", limit=50)["data"]["rows"]
    rows, pages, last = page_all(rdb, DM_NOW, "dual_momentum", 2)
    assert [x["symbol"] for x in rows] == [x["symbol"] for x in full]
    assert len({x["symbol"] for x in rows}) == len(rows) and pages == 3
    assert last["data"]["page"]["total_n"] == len(full)


def test_NEGATIVE_dm_cursor_after_a_new_scan_is_expired(egress):
    fake = F.fake_db(dm_docs())
    rdb = rdb_of(fake)
    cur = read(rdb, DM_NOW, board="dual_momentum", limit=2)["data"]["page"]["next_cursor"]
    fake["scan_runs"].docs["run2"] = {"_id": "run2", "generated_at": 1766588400, "universe_size": 10, "analyzed": 8}
    for d in list(fake["candidate_snapshots"].docs.values()):
        nd = dict(d, _id="run2:" + d["symbol"], scan_run_id="run2")
        fake["candidate_snapshots"].docs[nd["_id"]] = nd
    with pytest.raises(PG.CursorError) as ei:
        read(rdb, DM_NOW, board="dual_momentum", limit=2, cursor=cur)
    assert ei.value.code == "cursor_expired" and ei.value.message == L.EXPIRED_TEXT


def test_NEGATIVE_dm_cursor_after_a_memo_rebuild_is_expired(egress):
    rdb = rdb_of(F.fake_db(dm_docs()))
    cur = read(rdb, DM_NOW, board="dual_momentum", limit=2)["data"]["page"]["next_cursor"]
    L.reset_memo()
    with pytest.raises(PG.CursorError) as ei:
        read(rdb, datetime(2026, 12, 24, 15, 1, tzinfo=timezone.utc), board="dual_momentum", limit=2, cursor=cur)
    assert ei.value.code == "cursor_expired"


def test_NEGATIVE_tampered_and_foreign_board_cursors_are_refused(egress):
    rdb = rdb_of(F.fake_db(dm_docs()))
    cur = read(rdb, DM_NOW, board="dual_momentum", limit=2)["data"]["page"]["next_cursor"]
    with pytest.raises(PG.CursorError) as ei:
        read(rdb, DM_NOW, board="dual_momentum", limit=2, cursor=cur[:-3] + "AAA")
    assert ei.value.code == "bad_cursor"
    with pytest.raises(PG.CursorError) as ei:
        read(rdb, DM_NOW, board="explosive_growth", limit=2, cursor=cur)
    assert ei.value.code == "cursor_mismatch"


def test_dm_page_respects_the_data_cap_and_still_moves(egress, monkeypatch):
    monkeypatch.setattr(E, "DATA_CAP_BYTES", 1)                    # every row is over: one row per page, never zero
    rdb = rdb_of(F.fake_db(dm_docs()))
    rows, pages, _ = page_all(rdb, DM_NOW, "dual_momentum", 50)
    assert pages == len(rows) and len(rows) == 5


def test_dm_no_run_and_a_run_without_rows_are_no_data(egress):
    r = read(rdb_of(F.fake_db({})), DM_NOW, board="dual_momentum", limit=5)
    assert r["status"] == "no_data" and r["data"]["rows"] == [] and r["null_reasons"]["data.rows"] == L.DM_NO_RUN
    docs = dm_docs()
    docs["candidate_snapshots"] = []
    r = read(rdb_of(F.fake_db(docs)), DM_NOW, board="dual_momentum", limit=5)
    assert r["status"] == "no_data" and r["null_reasons"]["data.rows"] == L.DM_NO_ROWS


def test_NEGATIVE_dm_spy_without_history_gives_a_null_regime_not_defensive(egress):
    docs = dm_docs()
    docs["price_cache"] = [d for d in docs["price_cache"] if d["symbol"] != "SPY"]
    r = read(rdb_of(F.fake_db(docs)), DM_NOW, board="dual_momentum", limit=5)
    reg = r["data"]["regime"]
    assert reg == {"spy_return_12m": None, "risk_on": None, "label": None}
    assert r["null_reasons"]["data.regime.label"] == L.DM_SPY_REASON


def test_dm_risk_on_regime_is_the_engines(egress):
    r = read(rdb_of(F.fake_db(dm_docs())), DM_NOW, board="dual_momentum", limit=5)
    assert r["data"]["regime"]["risk_on"] is True and r["data"]["regime"]["spy_return_12m"] > 0


def test_NEGATIVE_dm_price_read_fault_lands_in_the_log_and_does_not_raise(egress):
    fake = F.fake_db(dm_docs(), fail_names=("price_cache",))
    rdb = rdb_of(fake)
    r = read(rdb, DM_NOW, board="dual_momentum", limit=5)
    lg = rdb.current_log()
    assert lg.faults and all(f["coll"] == "price_cache" for f in lg.faults)
    assert r["coverage"]["read_failed_n"] == 8 and r["status"] == "empty"
    assert lg.refused == []


LATER_1H = datetime(2026, 12, 24, 16, 0, tzinfo=timezone.utc)
LATER_5H = datetime(2026, 12, 24, 20, 0, tzinfo=timezone.utc)


def _fail_for(fake, monkeypatch, syms):
    """Make price_cache.find_one raise for these symbols only (a partial Mongo read failure)."""
    coll = fake["price_cache"]
    real = coll.find_one

    def find_one(q=None, projection=None, sort=None):
        if (q or {}).get("symbol") in syms:
            raise RuntimeError("mongo down")
        return real(q, projection, sort)
    monkeypatch.setattr(coll, "find_one", find_one)
    return lambda: monkeypatch.setattr(coll, "find_one", real)


def _clean_symbols():
    r = read(rdb_of(F.fake_db(dm_docs())), DM_NOW, board="dual_momentum", limit=50)
    L.reset_memo()
    return [x["symbol"] for x in r["data"]["rows"]]


def test_NEGATIVE_dm_all_reads_failed_is_not_memoised_and_recovers_clean(egress):
    """Finding 2026-12-24: a result built while every price read failed was kept until the next scan and later served
    as a clean `empty` with the SPY 'no usable history' reason. It must be served once, named, and rebuilt."""
    clean_syms = _clean_symbols()
    fake = F.fake_db(dm_docs(), fail_names=("price_cache",))
    rdb = rdb_of(fake)
    r1 = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    assert r1["coverage"]["read_failed_n"] == 8 and r1["data"]["rows"] == []
    assert L.DM_READ_FAILED_NOTE.format(n=8) in r1["notes"] and L.DM_SPY_READ_FAILED_NOTE in r1["notes"]
    assert not any(n.startswith("8 names skipped") for n in r1["notes"])          # never blamed on short history
    assert r1["null_reasons"]["data.regime.label"] == L.DM_SPY_READ_FAILED_REASON
    assert L._DM_MEMO == {}                                                         # never kept
    fake["price_cache"].fail = False                                               # the database is healthy again
    for later in (LATER_1H, LATER_5H):
        r = read(rdb, later, board="dual_momentum", limit=50)
        assert r["status"] == "ok" and r["error"] is None
        assert [x["symbol"] for x in r["data"]["rows"]] == clean_syms and len(clean_syms) == 5
        assert r["coverage"]["read_failed_n"] == 0
        assert L.DM_SPY_READ_FAILED_NOTE not in r["notes"] and L.DM_SPY_REASON not in r["null_reasons"].values()
        assert r["data"]["regime"]["risk_on"] is True
        assert not any("could not be read" in n for n in r["notes"])
    assert L._DM_MEMO["entry"]["run_id"] == "run1"                                 # the clean result IS kept


def test_NEGATIVE_dm_some_reads_failed_is_not_memoised_and_the_top_name_returns(egress, monkeypatch):
    clean_syms = _clean_symbols()
    assert clean_syms[0] == "AAA"
    fake = F.fake_db(dm_docs())
    rdb = rdb_of(fake)
    restore = _fail_for(fake, monkeypatch, {"AAA", "BBB", "GGG"})
    r1 = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    syms1 = [x["symbol"] for x in r1["data"]["rows"]]
    assert "AAA" not in syms1 and len(syms1) < 5
    assert r1["coverage"]["read_failed_n"] == 3
    assert L.DM_READ_FAILED_NOTE.format(n=3) in r1["notes"]
    assert L.DM_SKIPPED_NOTE.format(n=2) in r1["notes"]                            # DDD short, EEE bad — not the 3
    assert L.DM_SKIPPED_NOTE.format(n=5) not in r1["notes"]
    assert L.DM_SPY_READ_FAILED_NOTE not in r1["notes"]
    assert L._DM_MEMO == {}
    restore()
    r2 = read(rdb, LATER_1H, board="dual_momentum", limit=50)
    assert [x["symbol"] for x in r2["data"]["rows"]] == clean_syms
    assert r2["coverage"]["read_failed_n"] == 0
    assert not any("could not be read" in n for n in r2["notes"])
    assert L._DM_MEMO["entry"]["run_id"] == "run1"


def test_NEGATIVE_dm_spy_read_failed_alone_is_not_memoised_and_says_read_failure(egress, monkeypatch):
    fake = F.fake_db(dm_docs())
    rdb = rdb_of(fake)
    restore = _fail_for(fake, monkeypatch, {"SPY"})
    r1 = read(rdb, DM_NOW, board="dual_momentum", limit=50)
    assert r1["coverage"]["read_failed_n"] == 0                                      # SPY is not a scan row
    assert r1["data"]["regime"] == {"spy_return_12m": None, "risk_on": None, "label": None}
    assert r1["null_reasons"]["data.regime.risk_on"] == L.DM_SPY_READ_FAILED_REASON
    assert L.DM_SPY_READ_FAILED_NOTE in r1["notes"]
    assert L._DM_MEMO == {}
    restore()
    r2 = read(rdb, LATER_1H, board="dual_momentum", limit=50)
    assert r2["data"]["regime"]["risk_on"] is True and L.DM_SPY_READ_FAILED_NOTE not in r2["notes"]
    assert "data.regime.risk_on" not in r2["null_reasons"]
    assert L._DM_MEMO["entry"]["run_id"] == "run1"


def test_NEGATIVE_dm_spy_missing_history_keeps_the_no_history_reason_and_is_memoised(egress):
    """A SPY doc that is simply absent is NOT a read failure: the old reason stays and the result is kept."""
    docs = dm_docs()
    docs["price_cache"] = [d for d in docs["price_cache"] if d["symbol"] != "SPY"]
    r = read(rdb_of(F.fake_db(docs)), DM_NOW, board="dual_momentum", limit=5)
    assert r["null_reasons"]["data.regime.label"] == L.DM_SPY_REASON
    assert L.DM_SPY_READ_FAILED_NOTE not in r["notes"]
    assert L._DM_MEMO["entry"]["run_id"] == "run1"


def test_NEGATIVE_dm_cursor_from_a_failed_read_page_expires_after_recovery(egress, monkeypatch):
    fake = F.fake_db(dm_docs())
    rdb = rdb_of(fake)
    restore = _fail_for(fake, monkeypatch, {"HHH"})
    cur = read(rdb, DM_NOW, board="dual_momentum", limit=2)["data"]["page"]["next_cursor"]
    assert cur
    restore()
    with pytest.raises(PG.CursorError) as ei:
        read(rdb, LATER_1H, board="dual_momentum", limit=2, cursor=cur)
    assert ei.value.code == "cursor_expired"


def test_dm_frame_drops_a_phantom_tail_like_the_page():
    bars = pbars(40, 10.0, 0.01)
    bars.append(dict(bars[-1], date="2026-12-24T00:00:00"))           # the echo of the prior session
    df, ca, bad = L._frame_from_doc({"cached_at": CLOSED_AT, "bars": bars}, "AAA")
    assert len(df) == 40 and not bad
    _df, _ca, bad = L._frame_from_doc({"cached_at": 0, "bars": bars}, "AAA")
    assert _df is None and bad is True


def test_dm_one_bar_split_matches_bars_ro_on_the_full_frame():
    from mcp_rs import bars_ro
    for ca, last in ((CLOSED_AT, date(2026, 12, 23)), (PARTIAL_AT, date(2026, 12, 24))):
        bars = pbars(40, 10.0, 0.01, last=last)
        df = pd.DataFrame(bars)
        df["date"] = pd.to_datetime(df["date"])
        full = df.set_index("date")[["open", "high", "low", "close", "volume"]]
        assert L._is_partial(full[["open", "close", "volume"]], ca) == (bars_ro.closed_split(full, ca)["partial"]
                                                                        is not None)


# ═════════════════════════════════ 🎓 Stock Fessor ═════════════════════════════════
SF_NOW = SFB.NOW                       # Mon 2026-12-14 10:45 ET


def sf_pass(state="ok", n=8, at=datetime(2026, 12, 14, 15, 40)):
    return {"_id": f"p:{at.isoformat()}", "session": SFB.MON.isoformat(), "at": at, "state": state, "n_runners": n}


def sf_db(*, docs=None, passes=None, runners=None, fail_names=()):
    from chart_maps.stockfessor import nightly as SN
    from chart_maps.stockfessor import store as SS
    days = docs if docs is not None else SFB.docs_mon() + [SFB.oldr_doc()]
    parts = {SS.COLL_DAYS: days, SS.COLL_PASS: passes if passes is not None else [sf_pass()]}
    if runners is not None:
        parts[SN.COLL] = runners
    return F.fake_db(parts, fail_names=fail_names)


def test_sf_ok_rows_are_the_block_cards_then_quiet_names_without_series(egress):
    from chart_maps.stockfessor import board as SB
    rdb = rdb_of(sf_db())
    r = read(rdb, SF_NOW, board="stockfessor", limit=50)
    assert r["status"] == "ok"
    exp = SB.block(None, session=SFB.MON, now=SF_NOW, is_today=True, in_window=True, tf="5m", v=None,
                   days=SFB.Days(), last=SFB.last_ok(8))
    rows = r["data"]["rows"]
    cards = [x for x in rows if x["kind"] == "card"]
    quiet = [x for x in rows if x["kind"] == "quiet"]
    assert [c["symbol"] for c in cards] == [t["symbol"] for t in exp["_tiles"]]
    assert [(q["symbol"], q["why"]) for q in quiet] == [(q["symbol"], q["why"]) for q in exp["quiet"]]
    assert rows == cards + quiet
    for c in cards:
        assert not set(L.SF_SERIES_KEYS) & set(c), c.keys()
        assert c["lines"]
    assert r["data"]["measured"] == L.SF_MEASURED and L.SF_MEASURED in r["notes"]
    assert r["data"]["read_state"] == "ok" and r["data"]["title"] == exp["title"]
    assert r["coverage"]["cards_n"] == len(cards) and r["coverage"]["quiet_n"] == len(quiet)
    assert r["freshness"]["pass_at"].startswith("2026-12-14T15:40")
    assert egress.calls == []
    clean(rdb)


def test_sf_reads_the_newest_pass_of_the_session(egress):
    old = sf_pass("no_list", at=datetime(2026, 12, 14, 15, 0))
    r = read(rdb_of(sf_db(passes=[old, sf_pass()])), SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "ok"


def test_sf_ok_with_zero_runners_is_empty_never_no_data(egress):
    r = read(rdb_of(sf_db(docs=[], passes=[sf_pass(n=0)])), SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "empty" and r["data"]["rows"] == [] and r["data"]["empty_text"]


def test_sf_unread_is_no_data_with_the_last_runner_list(egress):
    runners = [{"_id": "2026-12-04", "day1": "2026-12-04", "counts": {"ran": 3}, "rows": [{"symbol": "X"}] * 3},
               {"_id": "2026-12-11", "day1": "2026-12-11", "counts": {"ran": 15}, "rows": [{"symbol": "Y"}] * 15}]
    r = read(rdb_of(sf_db(passes=[], runners=runners)), SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "no_data" and r["data"]["read_state"] == "unread"
    assert r["data"]["last_runner_list"] == {"day1": "2026-12-11", "n": 15, "age_days": 3}
    assert r["data"]["rows"] == [] and r["data"]["unread_text"]
    assert r["status"] != "empty"


def test_NEGATIVE_sf_unread_without_any_runner_list_says_so(egress):
    r = read(rdb_of(sf_db(passes=[], runners=[])), SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "no_data" and r["data"]["last_runner_list"] is None
    assert r["null_reasons"]["data.last_runner_list"] == L.SF_NO_RUNNER_LIST


def test_sf_no_list_is_no_data(egress):
    r = read(rdb_of(sf_db(passes=[sf_pass("no_list")])), SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "no_data" and r["data"]["read_state"] == "no_list"
    assert "last_runner_list" not in r["data"]


def test_sf_off_is_no_data(egress, monkeypatch):
    from chart_maps.stockfessor import rules as SFR
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "0")
    fake = sf_db()
    r = read(rdb_of(fake), SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "no_data" and r["data"]["read_state"] == "off"
    from chart_maps.stockfessor import store as SS
    assert fake[SS.COLL_PASS].read_calls == [] and fake[SS.COLL_DAYS].read_calls == []


def test_sf_list_fault_pass_is_fault_with_an_error(egress):
    r = read(rdb_of(sf_db(passes=[sf_pass("list_fault")])), SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "fault" and r["error"]["code"] == "source_fault" and r["data"]["rows"] == []


def test_NEGATIVE_sf_unreadable_pass_collection_is_fault_and_logged(egress):
    from chart_maps.stockfessor import store as SS
    rdb = rdb_of(sf_db(fail_names=(SS.COLL_PASS,)))
    r = read(rdb, SF_NOW, board="stockfessor", limit=5)
    assert r["status"] == "fault"
    assert any(f["coll"] == SS.COLL_PASS for f in rdb.current_log().faults)
    assert rdb.current_log().refused == []


def test_sf_pages_by_value_and_a_new_pass_expires_the_cursor(egress):
    from chart_maps.stockfessor import store as SS
    fake = sf_db()
    rdb = rdb_of(fake)
    full = read(rdb, SF_NOW, board="stockfessor", limit=50)["data"]["rows"]
    rows, pages, _ = page_all(rdb, SF_NOW, "stockfessor", 3)
    assert rows == full and pages == -(-len(full) // 3)
    cur = read(rdb, SF_NOW, board="stockfessor", limit=3)["data"]["page"]["next_cursor"]
    newer = sf_pass(at=datetime(2026, 12, 14, 15, 45))
    fake[SS.COLL_PASS].docs[newer["_id"]] = newer
    with pytest.raises(PG.CursorError) as ei:
        read(rdb, SF_NOW, board="stockfessor", limit=3, cursor=cur)
    assert ei.value.code == "cursor_expired"


# ═════════════════════════════════ 🚀 Explosive Growth ═════════════════════════════════
G_NOW = datetime(2026, 12, 24, 15, 0, tzinfo=timezone.utc)
G_BUILT = datetime(2026, 11, 1, 12, 0)                               # naive UTC, as the Mongo client returns it


def growth_docs(n_rows=3, built=G_BUILT, fetched_at=None):
    import time
    from growth import tracker as GTR
    from sepa import board_metrics as BM
    rows = [{"symbol": f"GR{i}", "name": f"Growth {i}", "sales_growth_pct": 300.0 - i, "price": 5.0 + i,
             "warnings": [], "zone": {"missing": True}, "industry": None} for i in range(n_rows)]
    doc = {"_id": "latest", "built_at": built, "rows": rows, "n": n_rows, "screen": {"min_sales_growth_pct": 100.0}}
    bm = [{"_id": "GR0", "fetched_at": fetched_at if fetched_at is not None else time.time(),
           "shares_yoy": {"pct": 12.5, "reason": None, "period": "Q3"}, "cash": 1.0, "debt": 2.0}]
    cal = [{"_id": "GR1", "last_report": {"date": "2026-12-10", "when": "amc", "surprise_pct": 4.0}}]
    return {GTR.COLL: [doc], BM.COLL: bm, "earnings_calendar": cal}


def test_growth_rows_balance_sheet_and_report_dates_through_readdb_with_no_refusal(egress):
    rdb = rdb_of(F.fake_db(growth_docs()))
    r = read(rdb, G_NOW, board="explosive_growth", limit=50)
    assert r["status"] == "ok"
    by = {x["symbol"]: x for x in r["data"]["rows"]}
    assert [x["symbol"] for x in r["data"]["rows"]] == ["GR0", "GR1", "GR2"]          # stored order kept
    assert by["GR0"]["shares_yoy_pct"] == 12.5 and by["GR0"]["cash"] == 1.0
    assert by["GR1"]["earnings_fresh"]["known"] is True and by["GR1"]["earnings_fresh"]["reported_on"] == "2026-12-10"
    assert by["GR1"]["earnings_fresh"]["days_ago"] == 14
    assert by["GR2"]["earnings_fresh"]["known"] is False
    assert r["data"]["earnings_fresh_summary"]["n_known"] == 1
    assert r["null_reasons"]["rows[].industry"] == L.GENERIC_NULL
    clean(rdb)                                                     # the `db.earnings_calendar` trap is not hit
    assert egress.calls == []


def test_NEGATIVE_growth_built_at_is_served_even_when_old(egress):
    r = read(rdb_of(F.fake_db(growth_docs())), G_NOW, board="explosive_growth", limit=5)
    assert r["status"] == "ok"
    assert r["freshness"]["built_at"] == "2026-11-01T12:00:00+00:00" == r["data"]["built_at"]
    assert r["freshness"]["built_age_days"] == 53.1
    assert r["data"]["rebuild"] == L.GROWTH_REBUILT and L.GROWTH_REBUILT in r["notes"]


def test_growth_capped_at_max_rows(egress, monkeypatch):
    from growth import tracker as GTR
    monkeypatch.setattr(GTR, "MAX_ROWS", 3)
    r = read(rdb_of(F.fake_db(growth_docs(3))), G_NOW, board="explosive_growth", limit=5)
    assert r["data"]["capped"] is True and r["coverage"]["capped"] is True
    monkeypatch.setattr(GTR, "MAX_ROWS", 4)
    r = read(rdb_of(F.fake_db(growth_docs(3))), G_NOW, board="explosive_growth", limit=5)
    assert r["data"]["capped"] is False


def test_growth_measured_and_disclaimer_are_the_served_ones(egress):
    from growth import screen_measured as SM
    r = read(rdb_of(F.fake_db(growth_docs())), G_NOW, board="explosive_growth", limit=5)
    assert r["data"]["measured"] == SM.screen_clause()
    assert r["data"]["disclaimer"] == L.growth_disclaimer()


def test_growth_disclaimer_pinned_equal_to_the_growth_page(monkeypatch):
    """growth/api.py builds its disclaimer inline; this pins lists' copy of the two fixed fragments to it."""
    import growth.api as GA
    from growth import arrivals, capital_quality, earnings_fresh
    from sepa import board_metrics, since_report
    monkeypatch.setattr(board_metrics, "attach", lambda rows, db=None: rows)
    monkeypatch.setattr(earnings_fresh, "attach", lambda rows, db=None, today=None: {})
    monkeypatch.setattr(since_report, "attach_growth", lambda rows: None, raising=False)
    monkeypatch.setattr(capital_quality, "attach", lambda rows: None, raising=False)
    monkeypatch.setattr(arrivals, "attach", lambda rows: [], raising=False)
    monkeypatch.setattr(GA, "_group", lambda rows: [])
    try:
        from chart_maps import membership
        monkeypatch.setattr(membership, "attach_also_on", lambda arr: None, raising=False)
    except Exception:                                               # noqa: BLE001
        pass
    payload = GA._payload({"rows": [], "built_at": None})
    assert payload["disclaimer"] == L.growth_disclaimer()


def test_growth_no_doc_is_no_data_and_empty_rows_is_empty(egress):
    from growth import tracker as GTR
    r = read(rdb_of(F.fake_db({})), G_NOW, board="explosive_growth", limit=5)
    assert r["status"] == "no_data" and r["null_reasons"]["data.rows"] == L.GROWTH_NO_DOC
    docs = growth_docs(0)
    r = read(rdb_of(F.fake_db(docs)), G_NOW, board="explosive_growth", limit=5)
    assert r["status"] == "empty" and r["data"]["rows"] == []
    assert GTR.COLL == "growth_board"


def test_NEGATIVE_growth_stale_balance_sheet_is_not_attached(egress):
    r = read(rdb_of(F.fake_db(growth_docs(fetched_at=1.0))), G_NOW, board="explosive_growth", limit=5)
    assert "shares_yoy_pct" not in r["data"]["rows"][0]             # the page's own 36 h TTL, unchanged


def test_growth_pages_by_value_and_a_rebuild_expires_the_cursor(egress):
    from growth import tracker as GTR
    fake = F.fake_db(growth_docs(5))
    rdb = rdb_of(fake)
    rows, pages, _ = page_all(rdb, G_NOW, "explosive_growth", 2)
    assert [x["symbol"] for x in rows] == [f"GR{i}" for i in range(5)] and pages == 3
    cur = read(rdb, G_NOW, board="explosive_growth", limit=2)["data"]["page"]["next_cursor"]
    fake[GTR.COLL].docs["latest"]["built_at"] = datetime(2026, 12, 20, 12, 0)
    with pytest.raises(PG.CursorError) as ei:
        read(rdb, G_NOW, board="explosive_growth", limit=2, cursor=cur)
    assert ei.value.code == "cursor_expired"
    del fake[GTR.COLL].docs["latest"]
    with pytest.raises(PG.CursorError):
        read(rdb, G_NOW, board="explosive_growth", limit=2, cursor=cur)


# ═════════════════════════════════ shared ═════════════════════════════════
def test_NEGATIVE_unknown_board_and_bad_limit_are_bad_arguments():
    from mcp_rs import tools as T
    rdb = rdb_of(F.fake_db({}))
    for args in ({"board": "gajjala"}, {"board": ""}, {}):
        with pytest.raises(T.BadArgument) as ei:
            L.read(rdb, DM_NOW, args)
        assert ei.value.code == "unknown_board"
    for lim in (0, -1, "5", True, 2.5):
        with pytest.raises(T.BadArgument):
            read(rdb, DM_NOW, board="explosive_growth", limit=lim)
    with pytest.raises(T.BadArgument):
        read(rdb, DM_NOW, board="explosive_growth", cursor=5)


def test_reader_contract_keys_on_every_board(egress):
    rdbs = {"dual_momentum": rdb_of(F.fake_db(dm_docs())), "explosive_growth": rdb_of(F.fake_db(growth_docs())),
            "stockfessor": rdb_of(sf_db())}
    nows = {"dual_momentum": DM_NOW, "explosive_growth": G_NOW, "stockfessor": SF_NOW}
    assert set(rdbs) | set(L.ANT_BOARDS) == set(L.BOARDS)     # the two Antonacci boards: tests/test_mcp_antonacci.py
    for board in rdbs:
        r = read(rdbs[board], nows[board], board=board)
        assert set(r) == {"status", "data", "coverage", "freshness", "source", "notes", "null_reasons", "error"}
        assert r["source"]["board"] == board and r["data"]["board"] == board
        assert r["data"]["page"]["limit"] == L.DEFAULT_LIMIT
        E.make(L.TOOL, "ok", data=r["data"])                                      # JSON-safe through the envelope
        assert ("b" + "ounc") not in str(r).lower()


def test_NEGATIVE_no_tool_name_or_served_word_names_an_order_or_a_push():
    for w in (L.SF_MEASURED, L.DM_MEASURED, L.GROWTH_REBUILT, L.DM_RETURNS_NOTE, L.EXPIRED_TEXT):
        assert not any(x in w.lower() for x in ("order", "push", "alert", "seat", "trade"))


# ── hermetic (2026-12-24): a leaked replacement of a reader never reaches these tests ──────────────────────────────
def test_the_genuine_readers_were_captured_at_collection():
    for (mod, name), fn in _GENUINE.items():
        assert _is_own(mod, fn), (mod.__name__, name)
        assert getattr(mod, name) is fn                            # the autouse fixture put it back


def test_NEGATIVE_a_leaked_snapshot_lambda_is_not_genuine_and_is_undone(egress):
    from sepa import board_metrics as BM
    leaked = lambda syms, db=None, max_age_sec=None: {"AAA": {}}   # noqa: E731 — the test_board_metrics shape
    assert not _is_own(BM, leaked)
    BM.snapshot = leaked                                           # the leak, planted without monkeypatch …
    try:
        r = read(rdb_of(F.fake_db(growth_docs())), G_NOW, board="explosive_growth", limit=50)
        assert "shares_yoy_pct" not in {x["symbol"]: x for x in r["data"]["rows"]}["GR0"]   # … does break the read
    finally:
        BM.snapshot = _GENUINE[(BM, "snapshot")]                   # … and is undone here, as the fixture does
