"""📑 Filings tab — WP-B `filing_tracker.board` + `filing_tracker.attributes` + the route (spec `filings` rev 2 §3.4,
§3.5, §4 WP-B).

Hermetic: every reader is a `deps` fake (rows, count_before, state, progress, snapshot, attrs, spawn). The heat read
is the REAL `rotation.heat.read` / `txt` on `rotation.heat.build_index(<fake payload>)`; the fundamentals row is the
REAL `rotation.hottest._fundamentals_row` on a fake research doc. No minute fetch, no snapshot, no Mongo, no
StockTwits. WP-A's fixture is not imported.
"""
from __future__ import annotations

import asyncio
import json
import re
import threading
from datetime import datetime, timedelta, timezone

import pytest

import stocktwits_client as SC
from daytrading import data as DD
from filing_tracker import attributes as A
from filing_tracker import board as B
from filing_tracker import feed as F
from filing_tracker import progress as P
from rotation import heat as RH

ET = P.ET


def et(y, mo, d, h=0, mi=0, s=0) -> datetime:
    return datetime(y, mo, d, h, mi, s, tzinfo=ET)


def ep(*a) -> float:
    return et(*a).timestamp()


NOW = et(2026, 12, 16, 21, 30)


# ───────────────────────────────────────────── fakes
def post(mid, epoch, symbol=None, symbols=None, kind="insider_buy", **kw):
    d = {"_id": mid, "msg_id": mid, "posted_epoch": float(epoch), "symbol": symbol,
         "symbols": symbols if symbols is not None else ([symbol] if symbol else []),
         "posted_at": datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
         "day_et": datetime.fromtimestamp(epoch, ET).strftime("%Y-%m-%d"), "kind": kind,
         "cluster": kind == "cluster_buy", "who": "CEO", "insiders_n": None, "forms_n": None, "filed_text": None,
         "shares": 1000.0, "value_usd": 5000.0, "insider_price": 5.0, "link": "https://filingtracker.ai/filing/1",
         "st_price": None, "st_prices": {}, "body": "$%s CEO purchased" % (symbol or "")}
    d.update(kw)
    return d


def prog_doc(mid, sym, epoch, base=10.0, last=10.5, hi=10.8, lo=9.9, tracking="live", first=None, read=None):
    return {"_id": "%s:%s" % (mid, sym), "msg_id": mid, "symbol": sym, "post_epoch": epoch,
            "base": {"price": base, "bar_end_epoch": epoch - 60, "age_sec": 60} if base else None,
            "base_reason": None if base else "no_bars", "base_first": first if first is not None else base,
            "hi": hi, "hi_epoch": epoch + 600, "lo": lo, "lo_epoch": epoch + 600,
            "last": last, "last_epoch": epoch + 1200, "days": [datetime.fromtimestamp(epoch, ET).strftime("%Y-%m-%d")],
            "read_epoch": read if read is not None else epoch + 1800, "read_at": None, "through": None,
            "tracking": tracking}


HEAT_PAYLOAD = {
    "as_of": "2026-12-16", "benchmark": {"symbol": "RSP"},
    "sectors": [{"group": g, "rel_1d": r / 5, "rel_5d": r, "rel_21d": r * 2, "n": 30}
                for g, r in (("Energy", -5.0), ("Utilities", -2.0), ("Financial Services", 0.0),
                             ("Industrials", 0.2), ("Basic Materials", 0.3), ("Technology", 5.0))],
    "industries": [],
    "themes": [{"group": "robotics", "rel_1d": 1.0, "rel_5d": 6.0, "rel_21d": 9.0, "n": 5},
               {"group": "crypto", "rel_1d": -1.0, "rel_5d": -4.0, "rel_21d": -8.0, "n": 12}],
}
SECTORS = {"HOOD": ("Financial Services", None), "SYM": ("Industrials", None), "TDW": ("Energy", None),
           "NVDA": ("Technology", None), "BRK-B": ("Financial Services", None)}
THEMES = {"HOOD": "crypto", "SYM": "robotics"}
FUND = {"NXGL": {"sales": {"growth_yoy_pct": 120.0, "tier": "explosive"}, "q_eps_growth_pct": float("nan"),
                 "earnings_quality": {"score": 80.0, "tier": "A", "components": {"npm_latest_pct": 12.0}},
                 "cached_at": "2026-12-15"}}


def attrs(**over):
    d = {"sectors": lambda s: {k: v for k, v in SECTORS.items() if k in s},
         "caps": lambda s: {k: v for k, v in {"NXGL": 50e6, "HOOD": 90e9, "SYM": 30e9}.items() if k in s},
         "floats": lambda s: {"NXGL": {"_id": "NXGL", "float_shares": 8e6, "as_of": int(ep(2026, 12, 15))}},
         "decisions": lambda s: {k: v for k, v in FUND.items() if k in s},
         "earnings": lambda s: {},
         "heat_index": lambda: RH.build_index(HEAT_PAYLOAD),
         "theme_for": lambda s: THEMES.get(s),
         "quality_info": lambda dec: {"title": "Quality"}}
    d.update(over)
    return d


class Snap:
    def __init__(self, rows=None):
        self.rows = rows or {}
        self.calls = []

    def __call__(self, symbols):
        self.calls.append(list(symbols))
        return {s: self.rows[s] for s in symbols if s in self.rows}


def deps(stored, docs=None, snap=None, state=None, count=0, **over):
    seen = {}

    def rows(first, last):
        seen["window"] = (first, last)
        return [p for p in stored if first <= p["day_et"] <= last]
    d = {"rows": rows, "count_before": lambda day: count, "state": lambda: state or {},
         "progress": lambda ids: {k: v for k, v in (docs or {}).items() if v["msg_id"] in ids},
         "snapshot": snap if snap is not None else Snap(), "attrs": attrs(), "seen": seen}
    d.update(over)
    return d


@pytest.fixture(autouse=True)
def _reset_worker():
    B._bg.update(running=False, last_start=None)
    yield
    B._bg.update(running=False, last_start=None)


@pytest.fixture(autouse=True)
def _no_minute_fetch(monkeypatch):
    calls = []

    def _refuse(*a, **k):
        calls.append(a)
        raise AssertionError("served() must never fetch minute bars")
    monkeypatch.setattr(DD, "_fetch_massive_minute", _refuse)
    return calls


STORED = [
    post(671757174, ep(2026, 12, 16, 9, 40), None, ["HOOD", "SYM", "TDW"], kind="other",
         st_prices={"HOOD": 120.5, "SYM": 60.1, "TDW": 55.0}),
    post(671827165, ep(2026, 12, 16, 16, 30), "NXGL", insider_price=5.50, st_price=2.75),
    post(671843352, ep(2026, 12, 16, 17, 0), "RCUS", kind="insider_sell", insider_price=14.59),
    post(671843400, ep(2026, 12, 16, 18, 0), "NXGL", kind="cluster_buy", insiders_n=3, forms_n=3),
    post(671843500, ep(2026, 12, 16, 19, 0), None, [], kind="other", body="A video about markets"),
]
DOCS = {d["_id"]: d for d in (
    prog_doc(671757174, "HOOD", ep(2026, 12, 16, 9, 40), base=120.0, last=126.0, hi=127.0, lo=119.0),
    prog_doc(671757174, "SYM", ep(2026, 12, 16, 9, 40), base=60.0, last=57.0, hi=61.0, lo=56.0),
    prog_doc(671827165, "NXGL", ep(2026, 12, 16, 16, 30), base=2.72, last=2.9, hi=3.0, lo=2.7),
)}


def build(stored=STORED, docs=DOCS, **kw):
    end = kw.pop("end", None)
    now = kw.pop("now", NOW)
    kick = kw.pop("kick", False)
    d = deps(stored, docs, **kw)
    return B.served(now=now, end=end, kick=kick, deps=d), d


# ───────────────────────────────────────────── shape
SPEC_PAYLOAD_KEYS = ["tab", "label", "note", "as_of", "poll", "window", "days", "rows", "counts", "small_cap",
                     "quality_info", "coverage"]
SPEC_ROW_KEYS = ["row_id", "id", "of_post", "posted_at", "posted_epoch", "time_et", "day_et", "kind", "cluster", "what",
                 "symbol", "symbols", "who", "insiders_n", "forms_n", "filed_text", "shares", "value_usd",
                 "insider_price", "insider_gap_pct", "link", "link_host", "body", "px", "sector", "industry", "theme",
                 "heat", "hot", "theme_heat", "theme_hot", "fund", "market_cap", "small_cap", "float"]


def test_NEG_payload_and_row_key_sets_are_the_spec_lists():
    pay, _ = build()
    assert list(pay) == SPEC_PAYLOAD_KEYS and list(B.ROW_KEYS) == SPEC_ROW_KEYS
    assert all(list(r) == SPEC_ROW_KEYS for r in pay["rows"])
    assert list(pay["window"]) == list(B.WINDOW_KEYS) and list(pay["rows"][0]["px"]) == list(P.PX_KEYS)
    assert pay["tab"] == "filings" and pay["label"] == "📑 Filings" and B.API_PATH == "/chart-maps/filings"
    json.dumps(pay, allow_nan=False)


def test_day_line_counts_ordering_and_the_latest_note():
    pay, d = build()
    assert d["seen"]["window"] == ("2026-12-16", "2026-12-16")
    assert pay["days"] == [{"day": "2026-12-16", "label": "Wed 12-16", "n": 5,
                            "counts": {"insider_buy": 1, "cluster_buy": 1, "insider_sell": 1, "other": 2, "total": 5},
                            "text": "5 posts: 1 buys, 1 cluster buys, 1 sells, 2 other"}]
    assert pay["counts"]["posts"] == {"insider_buy": 1, "cluster_buy": 1, "insider_sell": 1, "other": 2, "total": 5}
    assert [r["row_id"] for r in pay["rows"]] == ["671843500", "671843400:NXGL", "671843352:RCUS", "671827165:NXGL",
                                                  "671757174:HOOD", "671757174:SYM", "671757174:TDW"]
    assert pay["note"] == B.NOTE_LATEST.format(n=10, first="2026-12-16", last="2026-12-16")
    assert "2026-12-16" in pay["note"] and pay["window"]["latest"] is True
    r = next(r for r in pay["rows"] if r["row_id"] == "671843352:RCUS")
    assert r["what"] == "Sold" and r["time_et"] == "17:00" and r["link_host"] == "filingtracker.ai"
    assert next(r for r in pay["rows"] if r["row_id"] == "671843400:NXGL")["what"] == "Cluster buy"
    assert pay["small_cap"] == {"usd": 700_000_000.0, "label": "Under $700M"}
    assert pay["as_of"]["prices_text"] == "Prices read 21:30 ET · 04:00–20:00 ET prints only"


def test_NEG_a_cluster_sell_is_cluster_sell_and_an_unknown_kind_is_other():
    pay, _ = build([post(1, ep(2026, 12, 16, 10), "AAA", kind="insider_sell", cluster=True),
                    post(2, ep(2026, 12, 16, 11), "BBB", kind="weird")], {})
    by = {r["id"]: r for r in pay["rows"]}
    assert by[1]["what"] == "Cluster sell" and by[2]["what"] == "Other"
    assert pay["counts"]["posts"]["insider_sell"] == 1 and pay["counts"]["posts"]["other"] == 1


# ───────────────────────────────────────────── one row per symbol [C3, C12]
def test_NEG_a_several_symbol_post_is_one_row_per_symbol_each_with_its_own_price_and_attributes():
    pay, _ = build()
    rows = [r for r in pay["rows"] if r["id"] == 671757174]
    assert [r["symbol"] for r in rows] == ["HOOD", "SYM", "TDW"] and {r["of_post"] for r in rows} == {3}
    assert len({r["row_id"] for r in rows}) == 3
    hood, sym, tdw = rows
    assert hood["theme"] == "crypto" and sym["theme"] == "robotics" and tdw["theme"] is None
    assert hood["px"]["post"] == 120.0 and sym["px"]["post"] == 60.0 and tdw["px"]["post_reason"] == "not_read_yet"
    assert hood["px"]["st_stamp"] == 120.5 and sym["px"]["st_stamp"] == 60.1
    assert pay["coverage"]["theme"] == 2 and pay["coverage"]["names"] == 5


def test_NEG_a_post_with_no_symbol_is_one_row_with_no_symbol_and_no_price():
    pay, _ = build()
    r = next(r for r in pay["rows"] if r["id"] == 671843500)
    assert r["symbol"] is None and r["row_id"] == "671843500" and r["of_post"] == 1
    assert r["px"]["post_reason"] == "no_symbol" and r["px"]["pct"] is None and r["fund"] is None
    assert r["hot"] is False and r["theme_hot"] is False and r["body"] == "A video about markets"


def test_NEG_a_name_that_posts_twice_counts_once_as_a_name_and_twice_as_posts():
    pay, _ = build()
    assert pay["counts"]["names"]["total"] == 5                         # HOOD SYM TDW NXGL RCUS; no-symbol none
    assert pay["counts"]["posts"]["total"] == 5
    assert sum(1 for r in pay["rows"] if r["symbol"] == "NXGL") == 2
    assert pay["coverage"]["fund"] == 1 and pay["coverage"]["cap"] == 3 and pay["coverage"]["float"] == 1


# ───────────────────────────────────────────── heat [C9, C10]
def test_NEG_a_hot_theme_on_a_neutral_sector_is_theme_hot_not_hot():
    pay, _ = build()
    sym = next(r for r in pay["rows"] if r["symbol"] == "SYM")
    assert sym["hot"] is False and sym["theme_hot"] is True and sym["heat"]["tone"] == "neutral"
    assert "hot" not in sym["heat"]["text"].lower()
    assert sym["theme_heat"]["group"] == "robotics" and sym["theme_heat"]["tone"] == "hot"
    assert sym["theme_heat"]["text"] == "robotics +6.0% vs RSP (5d) · thin (n=5)" and "sector" not in sym["theme_heat"]["text"]
    assert pay["counts"]["names"]["theme_hot"] == 1 and pay["counts"]["names"]["hot_any"] == 1


def test_NEG_a_hot_sector_with_no_theme_is_hot_not_theme_hot_and_carries_the_three_legs():
    pay, _ = build([post(1, ep(2026, 12, 16, 10), "NVDA")], {})
    r = pay["rows"][0]
    assert r["hot"] is True and r["theme_hot"] is False and r["theme_heat"] is None
    h = r["heat"]
    assert (h["rel_1d"], h["rel_5d"], h["rel_21d"]) == (1.0, 5.0, 10.0) and h["bench"] == "RSP"
    assert h["text"].startswith(RH.HOT_LABEL) and pay["counts"]["names"]["hot"] == 1
    assert pay["coverage"]["hot"] == 1 and pay["coverage"]["heat"] == 1


def test_NEG_bench_is_never_a_dict():
    def idx():
        i = RH.build_index(HEAT_PAYLOAD)
        i["benchmark"] = {"symbol": "RSP"}
        return i
    pay, _ = build([post(1, ep(2026, 12, 16, 10), "NVDA")], {}, attrs=attrs(heat_index=idx))
    assert pay["rows"][0]["heat"]["bench"] is None


def test_NEG_a_cold_sector_is_not_hot():
    pay, _ = build()
    tdw = next(r for r in pay["rows"] if r["symbol"] == "TDW")
    assert tdw["heat"]["tone"] == "cold" and tdw["hot"] is False and tdw["theme_hot"] is False


def test_NEG_a_symbol_outside_every_cache_keeps_its_row_with_blanks():
    pay, _ = build([post(1, ep(2026, 12, 16, 10), "ZZZZ")], {})
    r = pay["rows"][0]
    assert r["symbol"] == "ZZZZ" and r["fund"] is None and r["heat"] is None and r["hot"] is False
    assert r["market_cap"] is None and r["small_cap"] is None and r["float"] is None and r["sector"] is None
    assert pay["counts"]["names"]["cap_unknown"] == 1 and pay["counts"]["names"]["small_cap"] == 0


def test_NEG_a_failing_reader_blanks_its_columns_and_never_drops_a_row():
    def boom(*a):
        raise RuntimeError("down")
    pay, _ = build(attrs=attrs(sectors=boom, caps=boom, floats=boom, decisions=boom, heat_index=boom))
    assert len(pay["rows"]) == 7 and all(r["heat"] is None and r["fund"] is None for r in pay["rows"])


def test_fund_cells_are_the_hottest_row_and_small_cap_and_float():
    pay, _ = build()
    r = next(r for r in pay["rows"] if r["row_id"] == "671827165:NXGL")
    from chart_maps.high_beta_tab import FUND_ROW_KEYS
    assert tuple(r["fund"]) == FUND_ROW_KEYS and r["fund"]["sales_yoy"] == 120.0
    assert r["fund"]["sales_tier"] == "explosive" and r["fund"]["eq_score"] == 80.0
    assert r["fund"]["q_eps_yoy"] is None                                   # a NaN research value is None on the wire
    assert r["market_cap"] == 50e6 and r["small_cap"] is True
    assert r["float"] == {"shares": 8e6, "as_of": "2026-12-15", "stale": False}
    assert next(x for x in pay["rows"] if x["symbol"] == "HOOD")["small_cap"] is False
    assert pay["quality_info"] == {"title": "Quality"}


def test_NEG_a_float_older_than_the_ttl_is_stale():
    old = int(ep(2026, 12, 1))
    pay, _ = build(attrs=attrs(floats=lambda s: {"NXGL": {"_id": "NXGL", "float_shares": 8e6, "as_of": old}}))
    r = next(r for r in pay["rows"] if r["symbol"] == "NXGL")
    assert r["float"]["stale"] is True and pay["coverage"]["float_fresh"] == 0


# ───────────────────────────────────────────── window [C8]
LATER = et(2027, 1, 8, 12, 0)


def test_NEG_the_default_window_is_the_last_keep_sessions_days_never_before_the_floor():
    w = B.window(None, NOW, count_before=lambda d: 99)
    assert (w["first_day"], w["last_day"], w["latest"], w["older_end"]) == ("2026-12-16", "2026-12-16", True, None)
    w = B.window(None, LATER, count_before=lambda d: 0)
    assert w["first_day"] == "2026-12-24" and w["last_day"] == "2027-01-08" and w["older_end"] is None
    assert len(P.session_days(et(2027, 1, 8).date(), P.KEEP_SESSIONS)) == w["sessions"] == 10
    assert B.window(None, LATER, count_before=lambda d: 3)["older_end"] == "2026-12-23"


def test_NEG_a_bad_end_is_the_latest_page():
    for bad in ("2027-13-01", "garbage", "2026-12-15", "2027-02-01", "", None, "2026/12/20"):
        w = B.window(bad, LATER, count_before=lambda d: 0)
        assert w["last_day"] == "2027-01-08" and w["latest"] is True, bad


def test_NEG_an_older_page_uses_the_older_note_and_all_ended_makes_zero_snapshot_calls():
    stored = [post(1, ep(2026, 12, 18, 10), "AAA"), post(2, ep(2026, 12, 22, 10), "BBB")]
    docs = {d["_id"]: d for d in (prog_doc(1, "AAA", ep(2026, 12, 18, 10), tracking="ended"),
                                 prog_doc(2, "BBB", ep(2026, 12, 22, 10), tracking="ended"))}
    snap = Snap({"AAA": {"last_trade_price": 99.0, "last_trade_ts_ms": int(ep(2027, 1, 20, 10) * 1000)}})
    pay, d = build(stored, docs, snap=snap, end="2026-12-23", now=et(2027, 1, 20, 11))
    assert pay["window"]["latest"] is False and pay["window"]["last_day"] == "2026-12-23"
    assert pay["note"] == B.NOTE_OLDER.format(n=10, first="2026-12-16", last="2026-12-23")
    assert snap.calls == [] and {r["px"]["now_kind"] for r in pay["rows"]} == {"tracking_ended"}


def test_NEG_served_reads_the_snapshot_once_in_the_stored_spelling_and_never_the_minute_fetch(_no_minute_fetch):
    stored = [post(1, ep(2026, 12, 16, 10), "BRK-B"), post(2, ep(2026, 12, 16, 11), "AAA"),
              post(3, ep(2026, 12, 16, 12), "AAA")]
    snap = Snap()
    build(stored, {}, snap=snap)
    assert snap.calls == [["AAA", "BRK-B"]] and _no_minute_fetch == []


def test_NEG_only_live_rows_are_asked_for():
    stored = [post(1, ep(2026, 12, 16, 10), "AAA"), post(2, ep(2026, 12, 16, 11), "BBB")]
    docs = {"1:AAA": prog_doc(1, "AAA", ep(2026, 12, 16, 10), tracking="ended")}
    snap = Snap()
    build(stored, docs, snap=snap)
    assert snap.calls == [["BBB"]]


# ───────────────────────────────────────────── insider gap [P4]
def test_NEG_the_insider_gap_is_a_number_against_the_first_read_base_and_carries_no_flag():
    pay, _ = build()
    r = next(r for r in pay["rows"] if r["row_id"] == "671827165:NXGL")
    assert r["insider_gap_pct"] == pytest.approx(102.21, abs=0.01)
    docs = dict(DOCS)
    docs["671827165:NXGL"] = prog_doc(671827165, "NXGL", ep(2026, 12, 16, 16, 30), base=54.40, last=58.0, hi=60.0,
                                      lo=54.0, first=2.72)
    pay2, _ = build(docs=docs)
    r2 = next(r for r in pay2["rows"] if r["row_id"] == "671827165:NXGL")
    assert r2["insider_gap_pct"] == r["insider_gap_pct"] and r2["px"]["post"] == 54.40
    blob = json.dumps(pay2).lower()
    assert '"flag' not in blob and "warn" not in json.dumps(r2).lower()
    assert next(x for x in pay["rows"] if x["symbol"] == "TDW")["insider_gap_pct"] is None


# ───────────────────────────────────────────── NaN
def test_NEG_nan_prices_and_fund_values_are_none_on_the_wire():
    stored = [post(1, ep(2026, 12, 16, 10), "NXGL", insider_price=float("nan"))]
    docs = {"1:NXGL": prog_doc(1, "NXGL", ep(2026, 12, 16, 10), last=float("nan"), hi=float("inf"))}
    snap = Snap({"NXGL": {"last_trade_price": float("nan"), "last_trade_ts_ms": int(ep(2026, 12, 16, 15) * 1000),
                          "prev_day_close": float("nan")}})
    pay, _ = build(stored, docs, snap=snap)
    json.dumps(pay, allow_nan=False)
    r = pay["rows"][0]
    assert r["insider_gap_pct"] is None and r["px"]["now"] is None and r["px"]["hi"] is None
    assert r["fund"]["q_eps_yoy"] is None


# ───────────────────────────────────────────── poll + kick
def test_NEG_a_403_poll_is_stale_and_the_rows_still_serve():
    at = datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc).isoformat()
    state = {"status": "failed", "reason": SC.SENTENCE_CHALLENGE, "reason_code": "challenge",
             "last_try_at": at, "last_ok_at": datetime(2026, 12, 16, 20, 0, tzinfo=timezone.utc).isoformat()}
    pay, _ = build(state=state)
    assert pay["poll"]["text"].startswith("STALE") and SC.SENTENCE_CHALLENGE in pay["poll"]["text"]
    assert pay["poll"]["stale"] is True and len(pay["rows"]) == 7


def test_NEG_kick_false_starts_nothing():
    started = []
    pay, _ = build(kick=False, spawn=lambda fn: started.append(fn))
    assert started == [] and pay["poll"]["refreshing"] is False and pay["poll"]["status"] == "pending"


def test_NEG_two_due_calls_start_one_worker():
    started = []
    p1, _ = build(kick=True, spawn=lambda fn: started.append(fn))
    p2, _ = build(kick=True, spawn=lambda fn: started.append(fn))
    assert len(started) == 1 and p1["poll"]["refreshing"] is True and p2["poll"]["refreshing"] is True
    assert p1["poll"]["status"] == "pending" and p1["poll"]["retry_after_sec"] == F.FT_RETRY_AFTER_SEC


def test_NEG_no_spawn_inside_pytest_starts_no_thread():
    before = {t.name for t in threading.enumerate()}
    assert B.kick_refresh() is False
    pay, _ = build(kick=True)
    assert pay["poll"]["refreshing"] is False and "filing-tracker-refresh" not in {t.name for t in threading.enumerate()}
    assert {t.name for t in threading.enumerate()} <= before | {"MainThread"}


def test_NEG_the_worker_runs_the_price_pass_even_when_the_feed_raises(monkeypatch):
    ran = []

    def boom(*a, **k):
        raise RuntimeError("stocktwits down")
    monkeypatch.setattr(F, "refresh", boom)
    monkeypatch.setattr(P, "run", lambda *a, **k: ran.append("run") or {})
    assert B.kick_refresh(spawn=lambda fn: fn()) is True
    assert ran == ["run"] and B.worker_running() is False
    assert B.kick_refresh(spawn=lambda fn: fn()) is False                # FT_KICK_MIN_SEC between starts


def test_NEG_a_spawn_that_raises_releases_the_lock():
    def bad(fn):
        raise RuntimeError("no thread")
    assert B.kick_refresh(spawn=bad) is False and B.worker_running() is False


# ───────────────────────────────────────────── route [C11f]
def test_NEG_the_route_called_directly_parses_and_passes_end_none(monkeypatch):
    from chart_maps import api
    got = {}

    def fake(**kw):
        got.update(kw)
        return {"tab": "filings", "x": float("nan")}
    monkeypatch.setattr(B, "served", fake)
    resp = asyncio.run(api.chart_maps_filings())
    body = json.loads(resp.body)
    assert got == {"end": None} and body == {"tab": "filings", "x": None}
    asyncio.run(api.chart_maps_filings(end="2026-12-23"))
    assert got == {"end": "2026-12-23"}


def test_NEG_the_route_through_the_router(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api
    monkeypatch.setattr(B, "served", lambda **kw: {"tab": "filings", "end": kw.get("end")})
    app = FastAPI()
    app.include_router(api.router)
    c = TestClient(app)
    assert c.get(B.API_PATH).json() == {"tab": "filings", "end": None}
    assert c.get(B.API_PATH + "?end=2026-12-23").json() == {"tab": "filings", "end": "2026-12-23"}
    assert c.get(B.API_PATH + "?end=" + "x" * 11).status_code == 422


# ───────────────────────────────────────────── wording [C11c]
_WORDS = re.compile(r"\b(signal|indicator|bullish|edge)\b", re.I)


def test_NEG_no_composed_text_says_signal_indicator_bullish_or_edge():
    stored = STORED + [post(9, ep(2026, 12, 16, 19, 30), "NVDA", kind="other",
                            body="$NVDA bullish signal, edge indicator")]
    at = datetime(2026, 12, 17, 2, 0, tzinfo=timezone.utc).isoformat()
    state = {"status": "ok", "last_ok_at": at, "last_try_at": at,
             "gaps": [{"newer_epoch": ep(2026, 12, 16, 12), "older_epoch": ep(2026, 12, 16, 8), "why": "cap"}]}
    pay, _ = build(stored, state=state)
    texts = [pay["note"], pay["poll"]["text"], *pay["poll"]["gap_texts"], *(x["text"] for x in pay["days"]),
             *(v for v in pay["as_of"].values() if isinstance(v, str)), pay["small_cap"]["label"]]
    for r in pay["rows"]:
        texts += [r["what"], r["px"]["through_text"] or "", (r["theme_heat"] or {}).get("text") or ""]
    assert len(pay["poll"]["gap_texts"]) == 1
    for t in texts:
        assert not _WORDS.search(t), t
    for t in (B.NOTE_LATEST, B.NOTE_OLDER, B.DAY_TEXT, *B.KIND_WORDS.values(), B.CLUSTER_SELL_WORD):
        assert not _WORDS.search(t), t
    assert next(r for r in pay["rows"] if r["id"] == 9)["body"] == "$NVDA bullish signal, edge indicator"


def test_NEG_attach_with_no_rows_reads_nothing():
    called = []
    out = A.attach([], deps={k: (lambda *a, **k: called.append(1)) for k in
                             ("sectors", "caps", "floats", "decisions", "earnings", "heat_index", "quality_info")})
    assert called == [] and out["coverage"]["names"] == 0
