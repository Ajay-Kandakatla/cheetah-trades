"""Daily Gainers: the build. Whole or not at all; any read fault leaves the last good list exactly as it was."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from daily_gainers import blocks as BL
from daily_gainers import build as B
from daily_gainers import constants as C
from daily_gainers import store as ST
from tests._daily_gainers_fakes import (ET, GOOD_AT, NIGHT, NOON_AT, P, P_ISO, S, S_ISO, Db, bar, basis_doc,  # noqa: F401
                                        grouped_http, levered_doc, market, next_day, no_net, price_doc, prices_of, split)

READ = ["price_cache", "promo_universe_adds", "levered_etf_map", "si_share_basis", "etf_info_cache", "gajjala_reads"]
OLD = {"_id": P_ISO, "complete": True, "coverage": {"closed": 5}, "rows": [], "tiles": [], "mark": "last good"}


def night(db, **kw):
    return B.build(kw.pop("now", NIGHT), db=db, **kw)


def stored(db, day=S_ISO):
    return next((d for d in db.data.get(C.COLL, []) if d["_id"] == day), None)


def row(doc, sym):
    return next(r for r in doc["rows"] if r["symbol"] == sym)


def group(doc, key):
    return {r["symbol"]: r for r in doc["groups"][key]["rows"]}


def fails(db, reason, **kw):
    """The build says why, writes nothing and changes nothing."""
    before, writes = json.dumps(db.dump(), default=str), list(db.writes)
    got = night(db, **kw)
    assert (got["state"], got["reason"]) == ("failed", reason)
    assert db.writes == writes and json.dumps(db.dump(), default=str) == before


def test_a_list_is_written_with_its_true_counts():
    db = Db({**market(), C.COLL: [OLD]})
    assert night(db) == {"state": "written", "session": S_ISO, "ranked": 2, "closed": 3, "both": 4}
    d = stored(db)
    assert [(r["rank"], r["symbol"], r["chg_pct"], r["dollar_vol"]) for r in d["rows"]] == [
        (1, "AAAA", 50.0, 12e6), (2, "BBBB", 10.0, 24_750_000.0)]
    assert d["coverage"] == {"state": "thin", "stored": 6, "both": 4, "closed": 3, "not_confirmed": 1, "no_session_bar": 2,
                             "no_prev": 0, "exchange_missing": 0, "split_unchecked": 0}
    assert d["counts"] == {"bad": 0, "otc": 0, "under_price": 0, "under_dollar_vol": 0, "not_up": 1, "passed": 2, "ranked": 2}
    assert (d["built_at"], d["source"], d["prev_session"], d["v"]) == ("2026-12-30T01:16:02+00:00", "price_cache", P_ISO, C.VERSION)
    at = "2026-12-29T16:30:12-05:00"
    assert d["finality"] == {"state": "closed", "first_as_of": at, "last_as_of": at}
    assert list(group(d, "not_final")) == ["CCCC"] and list(group(d, "no_session_bar")) == ["EEEE", "FFFF"]
    assert tuple(d["groups"]) == C.GROUP_KEYS and d["rules"]["block_bars"] == 60
    assert [c["text"] for c in row(d, "BBBB")["chips"]] == ["Leveraged: 2x long AAAA"]
    assert db.writes == [C.COLL] and stored(db, P_ISO) == OLD              # the older list is not touched


def test_a_malformed_record_is_counted_not_a_fault():
    db = Db(market({"symbol": "JUNK", "cached_at": GOOD_AT, "bars": ["x"]}))
    assert night(db)["state"] == "written" and stored(db)["counts"]["bad"] == 1 and "bad" not in stored(db)["coverage"]


def test_a_second_run_is_have_and_reads_nothing_more():
    db = Db(market())
    night(db)
    before, db.reads = db.dump(), []
    assert night(db)["state"] == "have"
    assert db.reads == [C.COLL] and db.writes == [C.COLL] and db.dump() == before


def test_dry_writes_nothing_and_returns_the_doc():
    db = Db(market())
    got = night(db, dry=True)
    assert got["state"] == "dry" and got["doc"]["_id"] == S_ISO and db.writes == [] and stored(db) is None


# ── C1: read faults ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("coll", READ + [C.COLL])
def test_NEGATIVE_any_read_fault_fails_the_build(coll):
    db = Db({**market(), C.COLL: [OLD]})
    db.fail.add(coll)
    fails(db, f"read:{coll}")
    db.fail.clear()
    assert night(db)["state"] == "written"                                 # and it heals on the next run


@pytest.mark.parametrize("coll", READ)
def test_NEGATIVE_a_failed_rebuild_keeps_the_stored_list(coll):
    db = Db(market())
    night(db)
    db.fail.add(coll)
    fails(db, f"read:{coll}", rebuild=True)


def close_moved(db):
    prices_of(db, "AAAA")["bars"][-1]["close"] = 6.5


def doc_gone(db):
    db.data["price_cache"].remove(prices_of(db, "AAAA"))


@pytest.mark.parametrize("change", [close_moved, doc_gone, next_day])
def test_NEGATIVE_a_name_that_moves_between_the_two_reads(change):
    db = Db(market())
    db.after_read["price_cache"] = change
    got = night(db)
    assert (got["state"], got["reason"], db.writes) == ("failed", "frame:AAAA", [])


def test_a_missing_leverage_map_is_said_not_failed():
    db = Db({**market(), "levered_etf_map": []})
    assert night(db)["state"] == "written"
    d = stored(db)
    assert d["levered_map"] == {"state": "missing", "as_of": None}
    assert [c["text"] for c in row(d, "AAAA")["chips"]] == ["Leverage unknown"]


def test_NEGATIVE_no_fault_swallowing_reader_is_named():
    src = "".join(f.read_text(encoding="utf-8") for f in Path(B.__file__).parent.glob("*.py"))
    for name in ("bulk_cached_frames", "cached_frame_meta", "cached_etf_set", "load_prices", "bulk_snapshot"):
        assert name not in src


def test_NEGATIVE_a_refused_write_is_a_failed_build():
    db = Db({**market(), C.COLL: [OLD]})
    db.fail_write.add(C.COLL)
    fails(db, "error:RuntimeError")


# ── C2 + C3: confirmed closes ────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_confirmed_close_is_never_an_empty_list():
    db = Db(market())
    for d in db.data["price_cache"]:
        d["cached_at"] = NOON_AT
    fails(db, "not_provable")


def test_NEGATIVE_no_name_with_both_closes():
    fails(Db({**market(), "price_cache": [price_doc("EEEE", 5, 4.9, last=P)]}), "no_names")
    fails(Db(), "no_names")


def test_NEGATIVE_built_after_the_next_sessions_bars():
    db = Db(market())
    next_day(db)
    fails(db, "not_provable", session=S, now=datetime(2026, 12, 30, 10, 0, tzinfo=ET))


def test_a_mix_ranks_only_confirmed_closes():
    db = Db(market())
    prices_of(db, "BBBB")["bars"].append(bar(date(2026, 12, 30), 25, 25, 25, 25, 1))
    night(db)
    doc = stored(db)
    assert [r["symbol"] for r in doc["rows"]] == ["AAAA"]
    held = group(doc, "not_final")
    assert held["BBBB"]["reason"] == "unconfirmed" and held["BBBB"]["bar_as_of"] is None
    assert (held["CCCC"]["chg_pct"], held["CCCC"]["reason_text"]) == (48.31, "Stored at 13:00 ET, before the close")
    assert "rank" not in held["CCCC"]


def test_a_thin_list_is_written_and_says_so():
    """16 confirmed closes of 4,092, two of them pass."""
    name = lambda i: "F" + "".join(chr(65 + i // 26 ** k % 26) for k in (2, 1, 0)) + "X"       # noqa: E731 — letters, as a share
    flat = [price_doc(name(i), 9.0, 10.0, cached_at=GOOD_AT if i < 14 else NOON_AT, n=2) for i in range(4090)]
    data = market(drop=("CCCC", "DOWN", "EEEE", "FFFF"))
    data["price_cache"] += flat
    db = Db(data)
    got = night(db)
    c = stored(db)["coverage"]
    assert (got["state"], got["ranked"], c["state"], c["closed"], c["both"]) == ("written", 2, "thin", 16, 4092)


def test_nothing_missing_is_complete():
    db = Db(market(drop=("CCCC", "EEEE", "FFFF")))
    night(db)
    assert stored(db)["coverage"]["state"] == "complete"


def test_a_minimum_share_applies_only_when_he_sets_one(monkeypatch):
    assert C.MIN_COVERAGE_SHARE is None
    monkeypatch.setattr(C, "MIN_COVERAGE_SHARE", 0.75)
    assert night(Db(market()), dry=True)["state"] == "dry"                 # exactly 3 of 4
    monkeypatch.setattr(C, "MIN_COVERAGE_SHARE", 0.76)
    fails(Db(market()), "coverage")


def test_no_name_up_is_an_empty_list_not_a_failure():
    db = Db({"price_cache": [price_doc("DOWN", 9.0, 10.0)], "levered_etf_map": [levered_doc()]})
    assert night(db)["state"] == "written"
    d = stored(db)
    assert d["rows"] == [] == d["tiles"] and d["finality"]["first_as_of"] is None


# ── C4: one set of bars ──────────────────────────────────────────────────────────────────────────────────────────
def test_the_stored_chart_the_blocks_and_the_row_are_one_set_of_bars():
    db = Db(market())
    night(db)
    d = stored(db)
    assert [t["symbol"] for t in d["tiles"]] == ["AAAA", "BBBB"]
    for t in d["tiles"]:
        r, bars = row(d, t["symbol"]), t["tile"]["bars"]
        assert bars[-1]["t"] == S_ISO and bars[-1]["c"] == r["close"]
        df = pd.DataFrame([[b[k] for k in "ohlcv"] for b in bars], columns=["open", "high", "low", "close", "volume"],
                          index=pd.to_datetime([b["t"] for b in bars]))
        assert BL.read(df, S, r["close"]) == r["blocks"]
    assert row(d, "AAAA")["blocks"]["found"] == 2


def test_a_reverse_split_after_the_build_changes_nothing_stored():
    db = Db(market())
    night(db)
    before = db.dump()[C.COLL]
    tile = ST.tile(db, S_ISO, "AAAA")
    for b in prices_of(db, "AAAA")["bars"]:
        b.update({k: b[k] * 10 for k in ("open", "high", "low", "close")}, volume=b["volume"] / 10)
    prices_of(db, "AAAA")["cached_at"] = GOOD_AT + 86400
    assert night(db)["state"] == "have"
    assert db.data[C.COLL] == before and ST.tile(db, S_ISO, "AAAA") == tile
    assert tile[1]["bars"][-1]["c"] == 6.0


# ── C5 + C6 + C7 ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_an_exchange_not_on_file_ranks_with_its_chip_and_known_otc_is_out():
    db = Db({**market(), "promo_universe_adds": [{"_id": "BBBB", "exchange": "OTC Link"}]})
    night(db)
    d = stored(db)
    assert [r["symbol"] for r in d["rows"]] == ["AAAA"] and d["counts"]["otc"] == 1
    assert row(d, "AAAA")["flags"]["otc"] == "unknown" and row(d, "AAAA")["chips"][0]["text"] == C.CHIP_EXCHANGE
    assert d["coverage"]["exchange_missing"] == 1


def test_an_old_split_check_ranks_with_its_chip_and_is_counted():
    db = Db({**market(), "si_share_basis": [basis_doc("AAAA", read_at="2026-12-24T23:00:00Z"), basis_doc("BBBB", ref="ETF")]})
    night(db)
    d = stored(db)
    assert row(d, "AAAA")["chips"][0]["title"] == "Last split check on file: 12-24" and d["coverage"]["split_unchecked"] == 1


@pytest.mark.parametrize("a, b", [(9, 1), (1, 4)])
def test_a_split_on_the_session_is_held(a, b):
    db = Db({**market(), "si_share_basis": [basis_doc("AAAA", rows=[split(S_ISO, a, b)])]})
    night(db)
    d = stored(db)
    assert [(r["rank"], r["symbol"]) for r in d["rows"]] == [(1, "BBBB")] and [t["symbol"] for t in d["tiles"]] == ["BBBB"]
    assert group(d, "split_held")["AAAA"]["reason"] == "split_in_window"


def test_names_with_no_session_bar_carry_no_number():
    db = Db(market())
    night(db)
    g = group(stored(db), "no_session_bar")
    assert (g["EEEE"]["reason"], g["FFFF"]["reason"]) == ("gg_read", "refetch")
    assert all(r[k] is None for r in g.values() for k in ("close", "prev_close", "chg_pct", "dollar_vol", "bar_as_of"))
    assert "61" not in json.dumps(g)


# ── the whole-market source (ships off) ──────────────────────────────────────────────────────────────────────────
def test_the_whole_market_source(monkeypatch):
    monkeypatch.setattr(C, "GROUPED_ON", True)
    db = Db({**market(price_doc("MM-A", 3.0, 2.5, 4e6)), "si_share_basis": [basis_doc("AAAA", rows=[split(S_ISO, 9, 1)])]})
    http = grouped_http({S_ISO: {"AAAA": (6.0, 2e6), "NEWX": (9.0, 1e7), "BBBB": (24.75, 1e6), "MM.A": (3.0, 4e6)},
                         P_ISO: {"AAAA": (4.0, 1e6), "NEWX": (5.0, 1e6), "BBBB": (22.5, 1e6), "MM.A": (2.5, 1e6)}})
    assert night(db, http=http, key="k")["state"] == "written"
    d = stored(db)
    assert [r["symbol"] for r in d["rows"]] == ["NEWX", "AAAA", "MM-A", "BBBB"]
    assert (d["source"], d["finality"], d["coverage"]["state"]) == (
        "grouped_daily", {"state": "final", "first_as_of": None, "last_as_of": None}, "complete")
    assert [c["key"] for c in row(d, "AAAA")["chips"] if c["key"].startswith(("split", "last"))] == ["split_window", "last_split"]
    new = row(d, "NEWX")
    assert (new["blocks"]["state"], new["profile_daily"], new["flags"]["otc"]) == ("no_bars", None, "no")
    assert [t["symbol"] for t in d["tiles"]] == ["AAAA", "MM-A", "BBBB"]
    assert all(g == {"total": 0, "rows": []} for g in d["groups"].values())


# ── cells and invariants ─────────────────────────────────────────────────────────────────────────────────────────
def test_a_compute_fault_costs_one_cell_and_a_missing_chart_costs_the_build(monkeypatch):
    real = BL.read
    monkeypatch.setattr(BL, "read", lambda df, s, c: real(df, s, c) if c != 6.0 else 1 / 0)
    d = night(Db(market()), dry=True)["doc"]
    assert row(d, "AAAA")["blocks"] == BL.empty("error", S) and row(d, "AAAA")["profile_daily"]["bars"] == 25
    assert row(d, "BBBB")["blocks"]["state"] == "none"
    monkeypatch.setattr(B, "_tile", lambda sym, df, s: None)
    fails(Db(market()), "tile:AAAA")


def test_a_scale_jump_in_the_window_leaves_no_blocks_and_no_profile():
    db = Db(market())
    for b in prices_of(db, "AAAA")["bars"][:13]:
        b.update({k: b[k] / 10 for k in ("open", "high", "low", "close")})
    night(db)
    r = row(stored(db), "AAAA")
    assert (r["blocks"]["state"], r["blocks"]["note"], r["profile_daily"]) == ("scale_break", "2026-12-11", None)


def test_NEGATIVE_a_share_stored_twice_an_index_and_a_coin_take_no_extra_place():
    db = Db(market(price_doc("MM.A", 12.0, 10.0, 9e6), price_doc("MM-A", 12.0, 10.0, 9e6), price_doc("^MMMM", 60.0, 40.0, 9e6),
                   price_doc("MMM-USD", 60.0, 40.0, 9e6)))
    night(db)
    d, plain = stored(db), night(Db(market()), dry=True)["doc"]
    assert [r["symbol"] for r in d["rows"]] == ["AAAA", "MM-A", "BBBB"]
    everywhere = [h["symbol"] for g in d["groups"].values() for h in g["rows"]]
    assert not {"MM.A", "^MMMM", "MMM-USD"} & set(everywhere)
    assert d["counts"]["bad"] == plain["counts"]["bad"] + 2 and d["coverage"]["both"] == plain["coverage"]["both"] + 1
    assert d["coverage"]["stored"] == plain["coverage"]["stored"] + 4


def test_NEGATIVE_a_number_that_is_not_a_number_is_never_stored(monkeypatch):
    monkeypatch.setattr(BL, "read", lambda df, s, c: {**BL.empty("ok", s), "nearest": float("nan")})
    fails(Db(market()), "error:ValueError")


@pytest.mark.parametrize("spoil", [
    lambda d: d["rows"].reverse(), lambda d: d["rows"][0].update(rank=2), lambda d: d["rows"][0].update(bar_state="before_close"),
    lambda d: d["rows"][0]["flags"].update(otc="yes"), lambda d: d["groups"]["split_held"]["rows"].append({"symbol": "AAAA"}),
    lambda d: d["tiles"][0]["tile"]["bars"].pop(), lambda d: d["tiles"][0]["tile"]["bars"][-1].update(c=6.01),
    lambda d: d["rows"].extend([{**d["rows"][-1], "rank": i} for i in range(3, 40)]),
])
def test_NEGATIVE_a_broken_invariant_is_refused(spoil):
    doc = night(Db(market()), dry=True)["doc"]
    B._validate(doc)
    spoil(doc)
    with pytest.raises(B.BuildFailed, match="invalid"):
        B._validate(doc)


# ── when ─────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now, state", [
    (datetime(2026, 12, 29, 16, 5, tzinfo=ET), "not_complete"), (datetime(2026, 12, 29, 19, 59, 59, tzinfo=ET), "not_complete"),
    (datetime(2026, 12, 29, 20, 0, tzinfo=ET), "written"), (datetime(2026, 12, 30, 1, 0), "written")])
def test_a_list_is_stored_only_after_the_after_hours_close(now, state):
    db = Db(market())
    assert night(db, now=now)["state"] == state and bool(db.writes) is (state == "written")


def test_a_dry_run_may_come_earlier():
    assert night(Db(market()), now=datetime(2026, 12, 29, 17, 0, tzinfo=ET), dry=True)["state"] == "dry"


def test_a_saturday_run_builds_friday():
    fri = date(2026, 12, 18)
    at = datetime(2026, 12, 18, 16, 30, tzinfo=ET).timestamp()
    db = Db({"price_cache": [price_doc("AAAA", 6.0, 5.0, last=fri, cached_at=at)], "levered_etf_map": [levered_doc("2026-12-18")]})
    got = night(db, now=datetime(2026, 12, 19, 11, 0, tzinfo=ET))
    assert (got["state"], got["session"]) == ("written", "2026-12-18")


@pytest.mark.parametrize("day", [date(2026, 12, 25), date(2026, 12, 26)])
def test_NEGATIVE_a_closed_day_is_refused(day):
    db = Db(market())
    assert night(db, session=day)["state"] == "not_a_session" and db.reads == [] == db.writes


def test_NEGATIVE_no_database(monkeypatch):
    monkeypatch.setattr(ST, "default_db", lambda: None)
    assert night(None)["state"] == "no_db"


def test_a_thinner_rebuild_is_refused_and_an_equal_one_replaces():
    db = Db(market())
    night(db)
    before = db.dump()[C.COLL]
    prices_of(db, "DOWN")["cached_at"] = NOON_AT
    assert night(db, rebuild=True)["state"] == "thinner" and db.data[C.COLL] == before and len(db.writes) == 1
    prices_of(db, "DOWN")["cached_at"] = GOOD_AT
    assert night(db, rebuild=True, now=NIGHT + timedelta(minutes=5))["state"] == "written"
    assert stored(db)["built_at"] != before[0]["built_at"]


# ── the two entries ──────────────────────────────────────────────────────────────────────────────────────────────
def test_run_is_slim(monkeypatch):
    monkeypatch.setattr(ST, "default_db", lambda: Db(market()))
    got = B.run(NIGHT)
    assert got["state"] == "written" and "doc" not in got and json.dumps(got)


@pytest.mark.parametrize("state, code", [("written", 0), ("have", 0), ("dry", 0), ("thinner", 1), ("failed", 1), ("no_db", 1),
                                         ("not_a_session", 1), ("not_complete", 1)])
def test_main_exit_codes_and_arguments(monkeypatch, capsys, state, code):
    seen = {}

    def fake(now, **kw):
        seen.update(kw)
        return {"state": state}
    monkeypatch.setattr(B, "build", fake)
    assert B.main(["--session", S_ISO, "--dry-run", "--rebuild"]) == code
    assert seen == {"session": S, "dry": True, "rebuild": True} and json.loads(capsys.readouterr().out)["state"] == state
