"""🥇 Luk short research — the read-only handles, the ledger join, the sessions off saved bars (spec §3.7, package C).
Every name and price here is invented."""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from chart_maps.gajjala.ledger import ET
from chart_maps.luk import ledger as LL
from chart_maps.luk.short_research import inputs as IN
from chart_maps.luk.short_research import params as SP

UTC = timezone.utc
D1, D2, D3 = "2026-12-21", "2026-12-22", "2026-12-23"
HALF = "2026-12-24"                                                 # 13:00 close
LATE = datetime(2026, 12, 23, 23, 0, tzinfo=UTC)
SYM = "ZZTA"
PULL = "pullback_short"


class Db(dict):
    """{collection: [docs]} answering the three read methods; a collection not given is empty."""

    def __getitem__(self, name):
        return IN._FrozenColl(self.get(name, []))


def utc(day: str, hhmm: str) -> datetime:
    return datetime.fromisoformat(f"{day} {hhmm}").replace(tzinfo=ET).astimezone(UTC)


def naive(day: str, hhmm: str) -> datetime:
    return utc(day, hhmm).replace(tzinfo=None)


def minute_doc(day, rows, cached="20:00", sym=SYM):
    """rows = [(ET start HH:MM, o, h, l, c)]"""
    return {"symbol": sym, "date": day, "cached_at": naive(day, cached),
            "bars": [{"ts_utc": naive(day, t).isoformat(), "open": o, "high": h, "low": lo, "close": c, "volume": 100.0,
                      "session": "rth"} for t, o, h, lo, c in rows]}


def tile_read(day, stamps, updated, sym=SYM, **more):
    return dict({"_id": f"{day}|{sym}", "date": day, "symbol": sym, "updated_at": naive(day, updated),
                 "tile": {"bars5": [{"t": f"{day} {t}", "o": 10.0, "h": 10.1, "l": 9.9, "c": 10.0, "v": 5.0} for t in stamps]}},
                **more)


def frame(closes: dict, lead=30):
    """Daily bars: `lead` flat rows at 10 before the first date given."""
    first = pd.Timestamp(min(closes))
    idx = list(pd.bdate_range(end=first - pd.Timedelta(days=1), periods=lead)) + [pd.Timestamp(d) for d in closes]
    px = [10.0] * lead + list(closes.values())
    return pd.DataFrame({"open": px, "high": [p + 0.2 for p in px], "low": [p - 0.2 for p in px], "close": px,
                         "volume": 1000.0}, index=pd.DatetimeIndex(idx))


def claim(day=D1, **k):
    return dict({"id": f"{day}|{SYM}|{PULL}|aplus", "date": day, "symbol": SYM, "setup": PULL, "facts": None}, **k)


STAMP = LATE.timestamp()


def walk(db, fr, *, cached=STAMP, now=LATE, **k):
    return IN.sessions_for(IN.ReadOnlyDb(Db(db)), claim(**k), fr, cached, now)


# ── handles ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", ["update_one", "insert_one", "replace_one", "delete_many", "create_index", "drop",
                                  "bulk_write", "aggregate", "distinct"])
def test_negative_every_other_method_of_the_handle_raises(name):
    ro = IN.ReadOnlyDb({"luk_ledger": object()})
    with pytest.raises(PermissionError):
        getattr(ro["luk_ledger"], name)
    with pytest.raises(PermissionError):
        getattr(ro, name)
    with pytest.raises(PermissionError):
        ro["luk_ledger"].x = 1


def test_the_three_read_methods_pass_through():
    ro = IN.ReadOnlyDb(Db(a=[{"_id": 1, "k": "x"}, {"_id": 2, "k": "y"}]))
    assert [d["_id"] for d in ro["a"].find({"k": {"$in": ["y"]}})] == [2]
    assert ro["a"].find_one({"_id": 1})["k"] == "x" and ro["a"].count_documents({}) == 2


def test_the_store_reads_four_collections_and_no_other_opens_a_client():
    st = IN.luk_store(IN.ReadOnlyDb(Db()))
    assert st.ledger_docs([D1]) == [] and st.short_alert_rows([D1]) == [] and st.short_reads(D1) == []
    for call in (lambda: st.alerts_coll().find({}), lambda: st.screens.find({}), lambda: st.coll("gajjala_state").find({})):
        with pytest.raises(RuntimeError):
            call()


def test_negative_a_write_through_the_store_changes_nothing():
    st = IN.luk_store(IN.ReadOnlyDb(Db()))
    assert LL._write(st, "x", {"date": D1}) is False
    assert st.claim_short_alert("x", {}) is None


def _folder(tmp_path, docs, manifest=True, tamper=False):
    from bson import json_util
    body = "".join(json_util.dumps(d) + "\n" for d in docs).encode()
    (tmp_path / "price_cache.jsonl").write_bytes(body + (b"\n" if tamper else b""))
    if manifest:
        (tmp_path / "MANIFEST.json").write_text(json.dumps({"made_at": "2026-12-27T21:00:00Z", "collections": {
            "price_cache": {"sha256": hashlib.sha256(body).hexdigest()}}}))
    return IN.FrozenDb(tmp_path)


def test_a_frozen_time_comes_back_naive_so_a_daily_bar_keeps_its_utc_day(tmp_path):
    db = _folder(tmp_path, [{"_id": 1, "symbol": SYM, "bars": [{"date": datetime(2026, 12, 23, 2, 0)}]}])
    got = db["price_cache"].find_one({"symbol": SYM})["bars"][0]["date"]
    assert got == datetime(2026, 12, 23, 2, 0) and got.tzinfo is None
    assert db.made_at == datetime(2026, 12, 27, 21, 0, tzinfo=UTC)


def test_negative_a_frozen_folder_never_reads_as_empty_by_mistake(tmp_path):
    db = _folder(tmp_path, [{"_id": 1}])
    with pytest.raises(FileNotFoundError):
        db["luk_ledger"]
    assert db[IN.CONTEXTS].find({}) == []                           # the recorder is off: no file is the normal case
    for q in ({"$or": []}, {"a.b": 1}, {"a": {"$regex": "x"}}):
        with pytest.raises(ValueError):
            db["price_cache"].find(q)


def test_negative_a_changed_frozen_file_raises(tmp_path):
    with pytest.raises(ValueError):
        _folder(tmp_path, [{"_id": 1}], tamper=True)["price_cache"]


# ── claims ───────────────────────────────────────────────────────────────────────────────────────────────────────
def alert(day=D1, sym=SYM, at="10:00", **k):
    return dict({"_id": f"SHADOW:LUK:{day}|{sym}|{PULL}", "date": day, "symbol": sym, "setup": PULL, "state": "shadow",
                 "trigger": 50.0, "stop": 51.0, "at": utc(day, at).isoformat()}, **k)


def ledger_doc(day=D1, sym=SYM, **k):
    return dict({"_id": f"{day}|{sym}|{PULL}|aplus", "date": day, "symbol": sym, "setup": PULL, "version": LL.GRADE_VERSION,
                 "fill": {"entry": "filled", "fill_px": 49.9, "fill_t": utc(day, "10:02").isoformat()}, "walk": None}, **k)


def test_a_claim_carries_the_ledgers_fill_its_read_and_its_facts():
    db = {"luk_short_alerts": [alert()], "luk_ledger": [ledger_doc()],
          "luk_short_reads": [tile_read(D1, ["09:35"], "16:01", facts={"close": 1.0})],
          "luk_daily": [{"_id": f"{D1}|{SYM}", "facts": {"close": 2.0}}]}
    c, = IN.claims(IN.ReadOnlyDb(Db(db)), sessions=[date(2026, 12, 21)], now=LATE)
    assert (c["fill_px"], c["trigger"], c["stop"], c["facts"]) == (49.9, 50.0, 51.0, {"close": 1.0})
    db["luk_short_reads"] = []                                      # the read expired: the daily doc still holds them
    c, = IN.claims(IN.ReadOnlyDb(Db(db)), sessions=[date(2026, 12, 21)], now=LATE)
    assert c["read"] is None and c["facts"] == {"close": 2.0}


def test_negative_no_ledger_doc_means_no_fill_and_a_later_claim_is_not_seen():
    db = {"luk_short_alerts": [alert(), alert(D2)], "luk_ledger": []}
    got = IN.claims(IN.ReadOnlyDb(Db(db)), sessions=[date(2026, 12, 21), date(2026, 12, 22)], now=utc(D1, "17:00"))
    assert [c["date"] for c in got] == [D1] and got[0]["fill_px"] is None and got[0]["facts"] is None


def test_negative_an_unreadable_store_raises_instead_of_reading_empty():
    class Broken:
        def __getitem__(self, name):
            raise_ = name == "luk_ledger"

            class C(IN._FrozenColl):
                def find(self, *a, **k):
                    if raise_:
                        raise OSError("down")
                    return super().find(*a, **k)
            return C([alert()])
    with pytest.raises(LL.LedgerReadError):
        IN.claims(IN.ReadOnlyDb(Broken()), sessions=[date(2026, 12, 21)], now=LATE)


def test_the_recorded_context_under_todays_numbers_wins_over_a_newer_old_one():
    cid, fp = f"{D1}|{SYM}|{PULL}|aplus", SP.fingerprint("context")
    docs = [{"_id": 1, "date": D1, "claim_id": cid, "fingerprint": fp, "recorded_at": "2026-12-21T15:00"},
            {"_id": 2, "date": D1, "claim_id": cid, "fingerprint": "old", "recorded_at": "2026-12-21T16:00"}]
    ro = IN.ReadOnlyDb(Db({IN.CONTEXTS: docs}))
    assert IN.recorded_contexts(ro, [D1])[cid]["_id"] == 1
    ro = IN.ReadOnlyDb(Db({IN.CONTEXTS: docs[1:]}))
    assert IN.recorded_contexts(ro, [D1])[cid]["_id"] == 2
    assert IN.recorded_contexts(IN.ReadOnlyDb(Db()), [D1]) == {}


# ── stamps and coverage ──────────────────────────────────────────────────────────────────────────────────────────
OPEN1, CLOSE1 = utc(D1, "09:30"), utc(D1, "16:00")


def test_a_minute_stamp_is_the_bars_start():
    bars, through = IN.minute_bars(minute_doc(D1, [("09:29", 1, 1, 1, 1), ("09:30", 2, 2, 2, 2), ("15:59", 3, 3, 3, 3),
                                                   ("16:00", 4, 4, 4, 4)]), OPEN1, CLOSE1)
    assert [b[1] for b in bars] == [2, 3] and bars[0][0] == OPEN1 and through == CLOSE1


def test_a_tile_stamp_is_the_bars_close():
    bars, through = IN.tile_bars(tile_read(D1, ["09:30", "09:35", "16:00", "16:05"], "16:30"), OPEN1, CLOSE1)
    assert [b[0] for b in bars] == [OPEN1, CLOSE1 - timedelta(minutes=5)] and through == CLOSE1


@pytest.mark.parametrize("cached,through,n", [("16:01", "16:00", 3), ("16:00", "15:59", 2), ("12:10", "12:09", 1)])
def test_negative_a_minute_doc_cached_before_the_close_is_cut(cached, through, n):
    doc = minute_doc(D1, [("09:30", 1, 1, 1, 1), ("15:58", 2, 2, 2, 2), ("15:59", 3, 3, 3, 3)], cached=cached)
    bars, got = IN.minute_bars(doc, OPEN1, CLOSE1)
    assert got == utc(D1, through) and len(bars) == n


def test_negative_a_tile_updated_mid_session_is_cut_there():
    bars, through = IN.tile_bars(tile_read(D1, ["09:35", "15:10", "15:15"], "15:11"), OPEN1, CLOSE1)
    assert through == utc(D1, "15:10") and bars[-1][0] == utc(D1, "15:05") and len(bars) == 2


def test_negative_a_tile_written_as_its_last_bar_closed_does_not_hold_that_bar():
    bars, through = IN.tile_bars(tile_read(D1, ["15:05", "15:10"], "15:10"), OPEN1, CLOSE1)
    assert through == utc(D1, "15:05") and [b[0] for b in bars] == [utc(D1, "15:00")]


def test_negative_no_time_or_no_bars_is_no_source():
    assert IN.minute_bars(None, OPEN1, CLOSE1) is None and IN.tile_bars(None, OPEN1, CLOSE1) is None
    assert IN.minute_bars(dict(minute_doc(D1, []), cached_at=None), OPEN1, CLOSE1) is None
    bad = dict(minute_doc(D1, [("09:30", 1, 1, 1, float("nan"))]))
    assert IN.minute_bars(bad, OPEN1, CLOSE1)[0] == []


# ── sessions ─────────────────────────────────────────────────────────────────────────────────────────────────────
FLAT = {D1: 9.8, D2: 9.7, D3: 9.6}


def test_the_source_order_is_minutes_then_tile_then_daily_then_nothing():
    db = {"intraday_cache": [minute_doc(D1, [("09:30", 9.8, 9.9, 9.7, 9.8)])],
          "luk_short_reads": [tile_read(D1, ["09:35"], "16:30"), tile_read(D2, ["09:35"], "16:30")]}
    got = walk(db, frame(FLAT))
    assert [s["date"] for s in got] == [D1, D2, D3] and [s["res"] for s in got] == ["1m", "5m", "1d"]
    assert got[2]["bars"] == [] and got[2]["day"]["c"] == 9.6
    assert got[1]["prior_low"] == pytest.approx(9.6) and got[2]["prior_low"] == pytest.approx(9.5)
    assert [s["res"] for s in walk({}, None, cached=None)] == [None] * 3


def test_a_cut_minute_doc_gives_way_to_a_tile_that_reaches_further():
    db = {"intraday_cache": [minute_doc(D1, [("09:30", 1, 1, 1, 1)], cached="12:00")],
          "luk_short_reads": [tile_read(D1, ["09:35"], "16:30")]}
    assert walk(db, frame(FLAT))[0]["res"] == "5m"


def test_the_nine_ema_is_the_house_one_over_the_closes_through_that_day():
    from orderflow.signals import ema
    fr = frame(FLAT)
    got = walk({}, fr)
    for s in got:
        assert s["ema9_close"] == pytest.approx(float(ema(fr["close"][fr.index <= s["date"]], 9).iloc[-1]))


def test_a_half_day_ends_at_one_whatever_the_stored_tag_says():
    db = {"intraday_cache": [minute_doc(HALF, [("12:59", 1, 1, 1, 1), ("13:00", 2, 2, 2, 2), ("15:00", 3, 3, 3, 3)])]}
    s, = walk(db, None, cached=None, day=HALF, now=utc(HALF, "14:00"))
    assert s["close_t"] == utc(HALF, "13:00") == s["through_t"] and [b[1] for b in s["bars"]] == [1]


def test_negative_only_closed_and_settled_sessions_are_walked():
    assert [s["date"] for s in walk({}, None, now=utc(D2, "16:00"))] == [D1]
    assert [s["date"] for s in walk({}, None, now=utc(D2, "16:01"))] == [D1, D2]
    assert walk({}, None, now=utc(D1, "15:00")) == []


def test_negative_a_daily_bar_cached_before_its_close_is_not_a_close():
    s = walk({}, frame(FLAT), cached=utc(D3, "15:00").timestamp())
    assert s[1]["close"] == 9.7 and s[2]["close"] is None and s[2]["ema9_close"] is None and s[2]["res"] is None


@pytest.mark.parametrize("o,h,lo,last,kept", [
    (9.8, 9.8, 9.8, 9.8, True), (9.76, 9.76, 9.76, 9.76, True),
    (9.7, 9.7, 9.7, 9.7, True), (9.9, 10.0, 9.61, 9.9, True),        # over the tolerance, whole bar, same side of the 9 EMA
    (9.9, 10.01, 9.7, 9.9, False), (9.7, 9.8, 9.59, 9.7, False),    # NEGATIVE: the daily high / low misses the minutes
    (9.98, 9.98, 9.7, 9.98, False)])                                # NEGATIVE: the minute close is over the 9 EMA, 9.96
def test_a_daily_close_off_the_last_minute_is_dropped_only_with_a_second_sign(o, h, lo, last, kept):
    s = walk({"intraday_cache": [minute_doc(D1, [("15:59", o, h, lo, last)])]}, frame(FLAT))
    assert (s[0]["close"] is not None) is kept and (s[0]["ema9_close"] is not None) is kept
    assert (s[1]["prior_low"] is not None) is kept


FACTS = {"close": 10.0, "as_of": "2026-12-18"}


def test_the_claims_stored_close_proves_the_frame_is_on_its_basis():
    assert IN.on_claim_basis(frame(FLAT), FACTS) is True
    assert IN.on_claim_basis(frame(FLAT) / 2, FACTS) is False
    assert IN.on_claim_basis(frame(FLAT), None) is None
    assert IN.on_claim_basis(frame(FLAT), dict(FACTS, as_of="2026-12-20")) is False       # a Sunday: no such row


def test_negative_a_split_between_the_claim_and_now_blanks_what_follows():
    """The frame was re-adjusted 2:1, the claim's stop was not: nothing may be read as a fall."""
    db = {"intraday_cache": [minute_doc(D1, [("09:30", 9.8, 9.9, 9.7, 9.8)]), minute_doc(D2, [("09:30", 4.8, 4.9, 4.7, 4.8)])]}
    s = walk(db, frame(FLAT) / 2, facts=FACTS)
    assert s[0]["res"] == "1m" and s[0]["close"] is None
    assert all(x["res"] is None and x["bars"] == [] and x["day"] is None and x["prior_low"] is None for x in s[1:])


def test_negative_an_unadjusted_split_after_the_claim_is_not_a_fall():
    db = {"intraday_cache": [minute_doc(D2, [("09:30", 4.8, 4.9, 4.7, 4.8)])]}
    s = walk(db, frame({D1: 9.8, D2: 4.8, D3: 4.7}), facts=FACTS)
    assert s[0]["close"] == 9.8
    assert all(x["res"] is None and x["bars"] == [] and x["close"] is None for x in s[1:])


def test_intraday_bars_stop_after_the_first_close_over_the_nine_ema(monkeypatch):
    asked = []
    real = IN.session_reads
    monkeypatch.setattr(IN, "session_reads", lambda ro, s, d: asked.append(d) or real(ro, s, d))
    s = walk({}, frame({D1: 9.8, D2: 10.5, D3: 10.6}))
    assert asked == [D1, D2] and [x["date"] for x in s] == [D1, D2, D3] and s[2]["close"] == 10.6


def use_price_cache(monkeypatch, coll):
    """The house price handle, whatever an earlier test in the process left: a failed connect switches it off for good."""
    from sepa import prices
    monkeypatch.setattr(prices, "_mongo_disabled", False)
    monkeypatch.setattr(prices, "_mongo_coll", coll)


@pytest.fixture(params=[False, True], ids=["store up", "store switched off by an earlier test"])
def earlier_state(request, monkeypatch):
    from sepa import prices
    monkeypatch.setattr(prices, "_mongo_disabled", request.param)


def test_negative_nothing_here_can_fetch(monkeypatch, earlier_state):
    from daytrading import data
    from sepa import prices

    def no(*a, **k):
        raise AssertionError("a fetching reader was called")
    for mod, name in ((prices, "load_prices"), (prices, "_fetch_one"), (data, "load_intraday"), (data, "_fetch_massive_minute")):
        monkeypatch.setattr(mod, name, no)
    use_price_cache(monkeypatch, Db(price_cache=[{"symbol": SYM, "cached_at": STAMP, "bars": [
        {"date": datetime(2026, 12, 21, 2), "open": 1, "high": 2, "low": 1, "close": 2, "volume": 5}]}])["price_cache"])
    fr, at = IN.daily_frame(SYM)
    assert fr.index[-1].date() == date(2026, 12, 21) and at == STAMP
    assert IN.daily_frame("ZZNO") == (None, None)
    walk({}, fr)


# ── beside the bars ──────────────────────────────────────────────────────────────────────────────────────────────
def test_instruments():
    assert [IN.instrument_of(s, r) for s, r in ((SYM, None), ("SOXX", None), ("GDX", {"etf": True}), ("SOXS", None), ("DUST", None),
                                                (SYM, {"inverse_of": "X"}), ("GLD", None), (SYM, {"etf": True}))] \
        == ["stock", "sector_etf", "sector_etf", "inverse_etf", "inverse_etf", "inverse_etf", "etf", "etf"]


def test_negative_a_split_list_that_was_not_read_is_not_an_empty_one():
    ro = IN.ReadOnlyDb(Db(si_share_basis=[{"_id": "A", "splits": {"status": "ok", "rows": []}},
                                         {"_id": "B", "splits": {"status": "error", "rows": []}}]))
    assert [IN.split_rows(ro, s) for s in "ABC"] == [[], None, None]


def test_groups_come_from_the_stored_company_docs_only():
    ro = IN.ReadOnlyDb(Db(companies=[{"symbol": SYM, "industry": "Airlines", "sector": "Industrials"}]))
    assert IN.company_groups(ro, [SYM.lower(), "ZZNO"]) == {SYM: ("Airlines", "Industrials")}
    assert IN.company_groups(ro, []) == {}


# ── a split-sized move after the entry (2026-12-27) ──────────────────────────────────────────────────────────────
JUMP = {D1: 9.8, D2: 19.7, D3: 19.9}


def splits(rows=(), read="2026-12-23T01:00:00Z", since="2026-10-01", status="ok"):
    return {"_id": SYM, "splits": {"status": status, "rows": list(rows), "read_at": read, "since": since}}


def squeeze(doc):
    db = {"intraday_cache": [minute_doc(D1, [("09:30", 9.8, 9.9, 9.7, 9.8)]), minute_doc(D2, [("09:30", 19.6, 19.8, 19.5, 19.7)])]}
    return walk(dict(db, si_share_basis=[doc] if doc else []), frame(JUMP), facts=FACTS)


def test_an_overnight_double_with_no_split_on_file_is_a_real_loss():
    from chart_maps.luk.short_research import exits as EX
    s = squeeze(splits())
    assert [x["blind"] for x in s] == [None] * 3 and s[1]["res"] == "1m" and s[1]["close"] == 19.7
    assert s[1]["prior_low"] == pytest.approx(9.6)
    c = dict(claim(facts=FACTS), trigger=9.8, stop=9.95, fill_px=9.8, fill_t=utc(D1, "09:30").isoformat())
    r = EX.simulate(c, s, {"state": "ok", "levels": []}, "base_replay")
    assert (r["state"], r["why"]) == ("closed", "stop_gap") and r["gross_r"] == pytest.approx(-9.8 / 0.15, abs=1e-3)


@pytest.mark.parametrize("doc,why", [
    (None, "split or squeeze, not known"), (splits(status="failed"), "split or squeeze, not known"),
    (splits(read="2026-12-21T22:00:00Z"), "split or squeeze, not known"),       # read before the day it must speak for
    (splits(read=None), "split or squeeze, not known"),
    (splits(since="2026-12-22"), "split or squeeze, not known"),                # starts after the gap opens
    (splits([{"execution_date": None}]), "split or squeeze, not known"),
    (splits([{"execution_date": D2, "split_from": 2, "split_to": 1}]), "split after the entry"),
    (splits([{"execution_date": D2}], read="2026-12-21T22:00:00Z"), "split after the entry")])      # announced ahead
def test_negative_a_double_the_split_list_does_not_settle_is_not_read_as_a_price(doc, why):
    s = squeeze(doc)
    assert s[0]["close"] == 9.8 and s[0]["blind"] is None
    assert all(x["blind"] == why and x["res"] is None and x["bars"] == [] and x["close"] is None for x in s[1:])


def test_a_split_outside_the_gap_does_not_explain_it():
    assert squeeze(splits([{"execution_date": D1}, {"execution_date": "2027-01-04"}]))[1]["close"] == 19.7


# ── the price read of a caller that stores the answer ────────────────────────────────────────────────────────────
class Prices:
    def __init__(self, docs=(), fail=()):
        self.docs, self.fail = {d["symbol"]: d for d in docs}, set(fail)

    def find_one(self, q, *a, **k):
        if q["symbol"] in self.fail:
            raise TimeoutError("operation exceeded time limit")
        return self.docs.get(q["symbol"])


def price_doc(sym=SYM, n=40, **k):
    return dict({"symbol": sym, "cached_at": STAMP, "bars": [
        {"date": d.to_pydatetime(), "open": 1.0 + i, "high": 2.0 + i, "low": 1.0, "close": 1.5 + i, "volume": 5.0 + i}
        for i, d in enumerate(pd.bdate_range(end="2026-12-22", periods=n))]}, **k)


def test_the_raising_price_read_is_the_house_read_when_nothing_is_wrong(monkeypatch, earlier_state):
    echo = price_doc("ZZEC")
    echo["bars"].append(dict(echo["bars"][-1], date=datetime(2026, 12, 23)))        # the house drops an echoed last bar
    docs = [price_doc(), echo, price_doc("ZZNB", bars=[]), price_doc("ZZNT", cached_at=None)]
    use_price_cache(monkeypatch, Prices(docs))
    for sym in (SYM, SYM.lower(), "ZZEC"):
        (a, ta), (b, tb) = IN.daily_frame(sym), IN.daily_frame_or_raise(sym)
        pd.testing.assert_frame_equal(a, b)
        assert ta == tb == STAMP
    assert len(IN.daily_frame_or_raise("ZZEC")[0]) == 40
    for sym in ("ZZNB", "ZZNT", "ZZNO"):
        assert IN.daily_frame(sym) == IN.daily_frame_or_raise(sym) == (None, None)


def test_negative_a_failed_price_read_raises_and_is_not_a_missing_name(monkeypatch, earlier_state):
    from sepa import prices
    use_price_cache(monkeypatch, Prices([price_doc()], fail=[SYM]))
    assert IN.daily_frame(SYM) == (None, None)
    with pytest.raises(TimeoutError):
        IN.daily_frame_or_raise(SYM)
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    with pytest.raises(IN.PriceReadError):
        IN.daily_frame_or_raise(SYM)


# ── a split after the entry when the daily cache stops at the entry day (2026-12-27) ─────────────────────────────
ENTRY_DAY = [("10:00", 10, 10.1, 9.9, 10.0), ("15:59", 10, 10.1, 9.9, 10.0)]
SEEN, EITHER = "split after the entry", "split or squeeze, not known"


def scaled(ratio):
    a, h, lo = (round(x * ratio, 4) for x in (10.0, 10.05, 9.95))
    return [("09:30", a, h, lo, a), ("15:59", a, h, lo, a)]


def stale(ratio, doc, *, day=D2, closes=None, tile=False):
    """Bars of a session after the entry at `ratio` times the claim's price; the daily cache ends on the entry day."""
    db = {"intraday_cache": [minute_doc(D1, ENTRY_DAY)], "si_share_basis": [doc] if doc else []}
    if tile:
        t = tile_read(day, ["09:35", "16:00"], "16:30")
        t["tile"]["bars5"] = [dict(b, **{k: b[k] * ratio for k in "ohlc"}) for b in t["tile"]["bars5"]]
        db["luk_short_reads"] = [t]
    else:
        db["intraday_cache"].append(minute_doc(day, scaled(ratio)))
    return walk(db, frame(closes or {D1: 10.0}), facts=FACTS)


def replay(s, key):
    from chart_maps.luk.short_research import exits as EX
    c = dict(claim(), trigger=10.0, stop=10.5, fill_px=10.0, fill_t=utc(D1, "10:00").isoformat())
    return EX.simulate(c, s, {"state": "ok", "levels": [{"price": 9.2, "known_on": "2026-12-18"}]}, key)


@pytest.mark.parametrize("tile", [False, True])
@pytest.mark.parametrize("ratio", [10.0, 0.5, 2 / 3])                      # 1-for-10, 2-for-1 and a 3-for-2, under the jump size
def test_negative_a_listed_split_is_seen_without_a_daily_bar_of_that_session(ratio, tile):
    s = stale(ratio, splits([{"execution_date": D2}]), tile=tile)
    assert [x["blind"] for x in s] == [None, SEEN, SEEN] and s[0]["res"] == "1m"
    assert all(x["res"] is None and x["bars"] == [] and x["through_t"] is None and x["prior_low"] is None for x in s[1:])
    for v in SP.EXIT_VARIANTS:
        r = replay(s, v[0])
        assert (r["state"], r["why"], r["legs"], r["gross_r"]) == ("not_observable", SEEN, [], None), v[0]


@pytest.mark.parametrize("ratio", [10.0, 0.5])
@pytest.mark.parametrize("doc", [None, splits(status="failed"), splits(read="2026-12-21T22:00:00Z")])
def test_negative_a_jump_without_a_daily_bar_and_without_a_split_list_is_not_a_price(ratio, doc):
    s = stale(ratio, doc)
    assert [x["blind"] for x in s] == [None, EITHER, EITHER]
    assert {replay(s, v[0])["why"] for v in SP.EXIT_VARIANTS} == {EITHER}


def test_a_squeeze_without_a_daily_bar_is_a_real_loss_when_the_list_rules_a_split_out():
    s = stale(10.0, splits())
    assert s[1]["blind"] is None and s[1]["res"] == "1m"
    r = replay(s, "base_replay")
    assert (r["state"], r["why"], r["gross_r"]) == ("closed", "stop_gap", -180.0)


def test_an_ordinary_session_without_a_daily_bar_is_still_read():
    for doc in (None, splits(), splits([{"execution_date": D1}])):            # a split on the entry day is in the fill
        s = stale(0.95, doc)
        assert s[1]["blind"] is None and s[1]["res"] == "1m" and len(s[1]["bars"]) == 2


def test_negative_a_small_listed_split_is_seen_with_a_daily_bar_too():
    s = stale(2 / 3, splits([{"execution_date": D2}]), closes={D1: 10.0, D2: 6.67, D3: 6.7})
    assert [x["blind"] for x in s] == [None, SEEN, SEEN] and s[1]["close"] is None


def test_negative_the_jump_is_measured_from_the_last_known_close_over_a_session_with_nothing_saved():
    s = stale(10.0, None, day=D3)
    assert [x["blind"] for x in s] == [None, None, EITHER] and s[1]["res"] is None and s[2]["bars"] == []
