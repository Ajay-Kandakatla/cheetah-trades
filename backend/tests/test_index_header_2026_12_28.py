"""SPY / QQQ in the header, the server half (`supply_demand/index_header.py`, header spec rev 2 §3.2-3.3, 2026-12-28).

What must hold: Form T and unlabelled prints are never "regular"; the completed averages are the index strip's own, off
closed bars only; the session clocks know holidays and early closes and say so past the table; one store read, no fetch,
no write; the route sits behind the same gate as its siblings. Synthetic data only. The stream half (frames, fixture) is
in test_index_header_stream_2026_12_28.py.

The dates are invented too: a December 2037, which has the weekdays of 2026. `invented_year` adds its holidays and half days
to the app's own tables for the length of a test. Only the test of
the real table's end keeps real years (2027, 2029); it holds no price.
"""
from __future__ import annotations

import ast
import asyncio
import json
import socket
import sys
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from catalysts.medical.reaction import prev_market_day  # noqa: E402
from chart_maps import board as B                       # noqa: E402
from chart_maps import drop10_tab as D10                # noqa: E402
from chart_maps import ema_overlay as EO                # noqa: E402
from orderflow import tape as TP                        # noqa: E402
from rotation import tracker as RT                      # noqa: E402
from sepa import prices as P                            # noqa: E402
from sepa.short_term import bars as BARS                # noqa: E402
from supply_demand import bounce_room as BR             # noqa: E402
from supply_demand import index_ema as IE               # noqa: E402
from supply_demand import index_header as IH            # noqa: E402
from supply_demand import index_zones as IZ             # noqa: E402

ET = ZoneInfo("America/New_York")
MAIN_SRC = (BACKEND / "main.py").read_text()
TREE = ast.parse(MAIN_SRC)
ROW_KEYS = {"ok", "reason", "as_of", "close", "prev_as_of", "prev_close", "bars", "dates", "closes", "curves"}
SESSION_KEYS = {"date", "prev", "overnight_open_ms", "overnight_close_ms", "open_ms", "close_ms", "ext_close_ms"}


class Refused(BaseException):
    """BaseException on purpose: no `except Exception` in the code under test can hide it."""


def _refuse(*a, **k):
    raise Refused("the header may not reach the network or a fetching reader")


@contextmanager
def invented_year():
    """2037 on the app's own calendar. In place, because other modules hold the same two set objects."""
    from market_hours.reminder import ALL_HOLIDAYS
    from supply_demand.timeframes import HALF_DAYS
    added = [(ALL_HOLIDAYS, {"2037-01-01", "2037-11-26", "2037-12-25"}), (HALF_DAYS, {"2037-11-27", "2037-12-24"})]
    assert not any(table & days for table, days in added)
    for table, days in added:
        table |= days
    try:
        yield
    finally:
        for table, days in added:
            table -= days


@pytest.fixture(autouse=True)
def _calendar():
    with invented_year():
        yield


@pytest.fixture(autouse=True)
def _sealed(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
    for name in ("load_prices", "closed_daily_frame", "bulk_snapshot", "bulk_live_prices"):
        monkeypatch.setattr(P, name, _refuse)


# ── synthetic history ────────────────────────────────────────────────────────────────────────────────────────────
def close_at(i):
    """The spec §3.1 formula: invented prices."""
    return round(500 + 0.35 * i + ((7 * i) % 11) * 0.6 - ((5 * i) % 13) * 0.4, 2)


def days_to(end: date, n: int) -> list:
    out = [end]
    while len(out) < n:
        out.append(prev_market_day(out[-1]))
    return out[::-1]


def et(y, m, d, hh=0, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=ET)


def doc(sym, closes, end, stored_at, days=None):
    days = days or days_to(end, len(closes))
    d = {"symbol": sym, "bars": [{"date": datetime(x.year, x.month, x.day, 5), "open": c, "high": c + 1, "low": c - 1,
                                  "close": c, "volume": 1_000_000.0 + i}
                                 for i, (x, c) in enumerate(zip(days, closes))]}
    if stored_at is not None:
        d["cached_at"] = stored_at.timestamp()
    return d


class Coll:
    """price_cache stand-in: counts finds; any write is refused."""

    def __init__(self, *docs):
        self.docs, self.finds = docs, []

    def find(self, flt, proj=None):
        self.finds.append(flt)
        return [dict(d) for d in self.docs if d["symbol"] in flt["symbol"]["$in"]]

    def __getattr__(self, name):
        raise Refused(f"unexpected store call: {name}")


def reader_of(*docs):
    coll = Coll(*docs)
    return (lambda syms: BARS.load(syms, coll=coll)), coll


def meta_of(d):
    return BARS.frame_from_doc(d)


MON21 = date(2037, 12, 21)
TUE22 = date(2037, 12, 22)
C120 = [close_at(i) for i in range(120)]
MORNING = et(2037, 12, 22, 4, 1)


def lasts(row):
    return {c["tone"]: c["last"] for c in row["curves"]}


def loop_ema(closes, n):
    """The independent known answer: a plain loop, seeded with the first close."""
    e = closes[0]
    for c in closes[1:]:
        e = e + 2 / (n + 1) * (c - e)
    return e


# ── 1. the class of a print ──────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("conds,want", [
    ([37], "regular"), ([14, 41], "regular"), ([0], "regular"),
    ([17], "regular"), ([25], "regular"), ([8], "regular"), ([19], "regular"), ([18], "regular"), ([28], "regular"),
    ([12], "extended"), ([12, 37], "extended"), ([8, 12], "extended"),
    ([15], "other"), ([16], "other"), ([38], "other"), ([2], "other"), ([13], "other"), ([53], "other"),
    ([12, 2], "other"),
])
def test_print_class(conds, want):
    assert IH.print_class(conds) == want


@pytest.mark.parametrize("conds", [None, [], "12", [None], [True], ["@"], [37, "x"], 12, {12}, [12.0]])
def test_NEGATIVE_conditions_that_are_not_a_list_of_ints_are_unknown_never_regular(conds):
    assert IH.print_class(conds) == "unknown"


def test_print_kind_is_unchanged_and_the_header_is_stricter():
    assert TP.print_kind([12]) == TP.print_kind(None) == "regular"
    assert IH.FORM_T == 12 and IH.FORM_T in TP.KEPT_DESPITE_FLAGS
    assert set(IH.CLASSES) == {"regular", "extended", "other", "unknown"}


# ── 2. known answers, and the strip's own numbers ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("n,done,at550,at540,twice", [
    (9, 540.996325, 542.797060, 540.797060, 544.237648),
    (21, 538.844435, 539.858577, 538.949487, 540.780525),
    (50, 533.788497, 534.424243, 534.032086, 535.035057),
])
def test_known_answers_from_an_independent_loop(n, done, at550, at540, twice):
    row = IH.row_for("SPY", meta_of(doc("SPY", C120, MON21, MORNING)))
    e, a = lasts(row)[f"ema{n}"], 2 / (n + 1)
    assert e == pytest.approx(loop_ema(C120, n), abs=1e-6) and e == pytest.approx(done, abs=1e-6)
    assert e + a * (550 - e) == pytest.approx(at550, abs=1e-6)
    assert e + a * (540 - e) == pytest.approx(at540, abs=1e-6)
    once = e + a * (550 - e)
    assert once + a * (550 - once) == pytest.approx(twice, abs=1e-6) and abs(twice - at550) > 0.5


@pytest.mark.parametrize("extra", [0.0, 0.0037])
def test_header_equals_the_strip_to_the_digit(extra):
    """`extra` = closes stored with more than two decimals: both sides must average the stored value, not its cents."""
    meta = meta_of(doc("SPY", [c + extra * (i % 3) for i, c in enumerate(C120)], MON21, MORNING))
    df = meta["frame"]
    drawn = B._frame_to_bars(df.tail(60))
    entry = {"symbol": "SPY", "available": True, "as_of": drawn[-1]["t"], "close": drawn[-1]["c"], "bars": drawn,
             "live_px": None}
    strip = IE.with_ema(entry, df, None, session=TUE22)
    row = IH.row_for("SPY", meta)
    assert strip[IE.READ_KEY]["reason"] is None and len(strip[EO.KEY]) == 3
    assert lasts(row) == {c["tone"]: c["last"] for c in strip[EO.KEY]}
    assert [c["values"] for c in row["curves"]] == [c["values"][-6:] for c in strip[EO.KEY]]
    assert row["closes"] == [round(b["c"], 2) for b in drawn[-6:]] and row["dates"] == [b["t"][:10] for b in drawn[-6:]]


def test_row_shape():
    row = IH.row_for("SPY", meta_of(doc("SPY", C120, MON21, MORNING)))
    assert set(row) == ROW_KEYS and row["ok"] is True and row["reason"] is None and row["bars"] == 120
    assert (row["as_of"], row["prev_as_of"]) == ("2037-12-21", "2037-12-18")
    assert (row["close"], row["prev_close"]) == (C120[-1], C120[-2])
    assert len(row["dates"]) == len(row["closes"]) == RT.WINDOW_FAST + 1 == 6
    assert [c["tone"] for c in row["curves"]] == ["ema9", "ema21", "ema50"]
    assert all(set(c) == {"tone", "values", "last"} and len(c["values"]) == 6 for c in row["curves"])


# ── 3. only closed bars ──────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("day,stored_at,as_of", [
    (TUE22, et(2037, 12, 22, 12, 0), "2037-12-21"),
    (TUE22, et(2037, 12, 22, 16, 1), "2037-12-22"),
    (date(2037, 11, 27), et(2037, 11, 27, 12, 59), "2037-11-25"),
    (date(2037, 11, 27), et(2037, 11, 27, 13, 1), "2037-11-27"),
])
def test_an_unfinished_bar_is_never_the_anchor(day, stored_at, as_of):
    row = IH.row_for("SPY", meta_of(doc("SPY", C120, day, stored_at)))
    want = C120 if as_of == day.isoformat() else C120[:-1]
    assert row["as_of"] == as_of and row["bars"] == len(want)
    assert lasts(row)["ema21"] == pytest.approx(loop_ema(want, 21), abs=1e-6)


def test_NEGATIVE_49_bars_have_no_50():
    assert [c["tone"] for c in IH.row_for("SPY", meta_of(doc("SPY", C120[:49], MON21, MORNING)))["curves"]] == ["ema9", "ema21"]
    assert "ema50" in lasts(IH.row_for("SPY", meta_of(doc("SPY", C120[:50], MON21, MORNING))))


def _bad(row, reason):
    assert set(row) == ROW_KEYS and row["ok"] is False and row["reason"] == reason
    assert (row["as_of"], row["close"], row["curves"], row["dates"]) == (None, None, [], [])


def test_NEGATIVE_a_history_that_cannot_be_trusted_is_not_served():
    from mcp_rs import bars_ro
    _bad(IH.row_for("SPY", None), bars_ro.NO_HISTORY_REASON)
    _bad(IH.row_for("SPY", meta_of(doc("SPY", C120, MON21, None))), bars_ro.BAD_HISTORY_REASON)
    _bad(IH.row_for("SPY", meta_of(doc("SPY", C120[:1], TUE22, et(2037, 12, 22, 12)))), bars_ro.NO_CLOSED_REASON)
    for k in (-1, 5):
        closes = list(C120)
        closes[k] = float("nan")
        _bad(IH.row_for("SPY", meta_of(doc("SPY", closes, MON21, MORNING))), IH.BAD_CLOSE)


def test_NEGATIVE_a_hole_in_the_served_days_is_not_served_an_older_one_is_not_seen():
    days = days_to(MON21, 121)
    _bad(IH.row_for("SPY", meta_of(doc("SPY", C120, MON21, MORNING, days[:-3] + days[-2:]))), IH.NOT_CONSECUTIVE)
    assert IH.row_for("SPY", meta_of(doc("SPY", C120, MON21, MORNING, days[:40] + days[41:])))["ok"] is True
    closed_day = days_to(date(2037, 12, 24), 119) + [date(2037, 12, 25)]
    _bad(IH.row_for("SPY", meta_of(doc("SPY", C120, None, et(2037, 12, 28, 4), closed_day))), IH.NOT_CONSECUTIVE)


# ── 4. the session clocks ────────────────────────────────────────────────────────────────────────────────────────
def ms(*a):
    return int(et(*a).timestamp() * 1000)


def test_a_normal_day():
    rows, reason = IH.session_rows(et(2037, 12, 22, 10))
    assert reason is None and [r["date"] for r in rows] == ["2037-12-21", "2037-12-22", "2037-12-23"]
    assert rows[1] == {"date": "2037-12-22", "prev": "2037-12-21", "overnight_open_ms": ms(2037, 12, 21, 20),
                       "overnight_close_ms": ms(2037, 12, 22, 4), "open_ms": ms(2037, 12, 22, 9, 30),
                       "close_ms": ms(2037, 12, 22, 16), "ext_close_ms": ms(2037, 12, 22, 20)}


@pytest.mark.parametrize("now,cur,nxt", [
    (et(2037, 12, 25, 11), "2037-12-24", "2037-12-28"),         # a holiday
    (et(2037, 12, 19, 11), "2037-12-18", "2037-12-21"),         # a Saturday
    (et(2037, 12, 20, 21), "2037-12-18", "2037-12-21"),         # Sunday evening: Monday's overnight is open
    (et(2037, 12, 22, 0, 30), "2037-12-22", "2037-12-23"),
    (et(2037, 12, 21, 23, 59), "2037-12-21", "2037-12-22"),
])
def test_the_current_session_is_the_newest_market_day(now, cur, nxt):
    rows, reason = IH.session_rows(now)
    assert reason is None and [r["date"] for r in rows[1:]] == [cur, nxt]
    assert all(set(r) == SESSION_KEYS and r["prev"] == prev_market_day(date.fromisoformat(r["date"])).isoformat() for r in rows)


def test_sunday_evening_is_inside_mondays_overnight():
    monday = IH.session_rows(et(2037, 12, 20, 21))[0][2]
    assert monday["overnight_open_ms"] <= ms(2037, 12, 20, 21) < monday["overnight_close_ms"]


def test_early_closes():
    rows = {r["date"]: r for r in IH.session_rows(et(2037, 11, 27, 9))[0]}
    half = rows["2037-11-27"]
    assert (half["prev"], half["close_ms"], half["ext_close_ms"]) == ("2037-11-25", ms(2037, 11, 27, 13), ms(2037, 11, 27, 17))
    assert rows["2037-11-25"]["close_ms"] == ms(2037, 11, 25, 16)
    assert IH.session_rows(et(2037, 12, 25, 11))[0][1]["close_ms"] == ms(2037, 12, 24, 13)


@pytest.mark.parametrize("day,utc_open", [((2037, 1, 14), 14), ((2037, 7, 15), 13)])
def test_winter_and_summer_clocks(day, utc_open):
    r = next(x for x in IH.session_rows(et(*day, 12))[0] if x["date"] == date(*day).isoformat())
    assert datetime.fromtimestamp(r["open_ms"] / 1000, ZoneInfo("UTC")).strftime("%H:%M") == f"{utc_open}:30"


def test_any_time_zone_is_read_in_et():
    at = et(2037, 12, 22, 0, 30)
    assert IH.session_rows(at.astimezone(ZoneInfo("Asia/Tokyo"))) == IH.session_rows(at.astimezone(ZoneInfo("UTC"))) == IH.session_rows(at)


def test_NEGATIVE_past_the_holiday_table_a_session_is_left_out_and_said():
    rows, reason = IH.session_rows(et(2027, 12, 31, 12))
    assert reason == "calendar_unknown" and [r["date"] for r in rows] == ["2027-12-30", "2027-12-31"]
    assert IH.session_rows(et(2029, 5, 15, 12)) == ([], "calendar_unknown")


# ── 5. the payload ───────────────────────────────────────────────────────────────────────────────────────────────
def test_seed_is_one_find_and_strict_json():
    read, coll = reader_of(doc("SPY", C120, MON21, MORNING), doc("QQQ", [c - 90 for c in C120], MON21, MORNING))
    at = et(2037, 12, 22, 10)
    out = IH.seed(at, reader=read)
    assert set(out) == {"server_ms", "stale_print_sec", "prev_close_tol_pct", "calendar_reason", "sessions", "rows"}
    assert out["server_ms"] == int(at.timestamp() * 1000) and out["calendar_reason"] is None
    assert (out["stale_print_sec"], out["prev_close_tol_pct"]) == (BR.STALE_PRINT_SEC, D10.PREV_CLOSE_TOL_PCT)
    assert set(out["rows"]) == set(IZ.INDEXES) == {"SPY", "QQQ"} and all(r["ok"] for r in out["rows"].values())
    assert len(coll.finds) == 1 and coll.finds[0] == {"symbol": {"$in": list(IZ.INDEXES)}}
    assert json.loads(json.dumps(out, allow_nan=False)) == out


def test_the_default_reader_is_the_stores_one_read(monkeypatch):
    coll = Coll(doc("SPY", C120, MON21, MORNING))
    monkeypatch.setattr(P, "_get_mongo", lambda: coll)
    out = IH.seed(et(2037, 12, 22, 10))
    assert out["rows"]["SPY"]["ok"] is True and out["rows"]["QQQ"]["ok"] is False and len(coll.finds) == 1


def test_NEGATIVE_the_store_is_down_or_one_symbol_is_broken(monkeypatch):
    monkeypatch.setattr(P, "_get_mongo", lambda: None)
    out = IH.seed(et(2037, 12, 22, 10))
    assert [r["ok"] for r in out["rows"].values()] == [False, False] and len(out["sessions"]) == 3
    read, _ = reader_of(doc("SPY", C120, MON21, MORNING))
    out = IH.seed(et(2037, 12, 22, 10), reader=lambda s: {**read(s), "QQQ": {"frame": "not a frame", "cached_at": 1.0}})
    assert out["rows"]["SPY"]["ok"] is True
    _bad(out["rows"]["QQQ"], IH.UNREAD)


def test_NEGATIVE_a_calendar_fault_says_unknown_and_keeps_the_rows(monkeypatch):
    monkeypatch.setattr(IH, "session_rows", lambda now: 1 / 0)
    read, _ = reader_of(doc("SPY", C120, MON21, MORNING))
    out = IH.seed(et(2037, 12, 22, 10), reader=read)
    assert out["sessions"] == [] and out["calendar_reason"] == "calendar_unknown" and out["rows"]["SPY"]["ok"] is True


# ── 6. the module and the route ──────────────────────────────────────────────────────────────────────────────────
def test_the_module_has_no_fetch_no_write_and_imports_only_stdlib_and_the_symbol_list():
    src = Path(IH.__file__).read_text()
    tree = ast.parse(src)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {"load_prices", "closed_daily_frame", "bulk_snapshot", "bulk_live_prices", "update_one", "replace_one",
                        "insert_one", "insert_many", "bulk_write", "delete_one", "delete_many", "requests", "httpx", "urlopen"}
    top = {(n.module if isinstance(n, ast.ImportFrom) else n.names[0].name) for n in tree.body
           if isinstance(n, (ast.Import, ast.ImportFrom))}
    assert top == {"__future__", "logging", "math", "datetime", "typing", "zoneinfo", "supply_demand.index_zones"}


def _route():
    return next(n for n in TREE.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "market_index_ema_get")


def test_the_route_runs_the_seed_in_a_thread():
    src = ast.get_source_segment(MAIN_SRC, _route())
    assert MAIN_SRC.count('@app.get("/market/index-ema")') == 1 and not _route().args.args
    assert "await asyncio.to_thread(index_header.seed)" in src and "_scrub_nan(" in src


def _gate():
    """main.py's own auth middleware with its own allowlists (the host venv cannot import main.py whole)."""
    want = {"_PUBLIC_API_PATHS", "_PUBLIC_API_PREFIXES", "_PUBLIC_API_PATHS_FINNHUB_V2"}
    body = [n for n in TREE.body if isinstance(n, ast.Assign) and any(getattr(t, "id", None) in want for t in n.targets)]
    fn = next(n for n in TREE.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "require_auth_middleware")
    fn = ast.fix_missing_locations(ast.AsyncFunctionDef(**{**{f: getattr(fn, f, None) for f in fn._fields}, "decorator_list": []},
                                                        lineno=1, col_offset=0))
    from fastapi.responses import JSONResponse
    ns = {"JSONResponse": JSONResponse}
    exec(compile(ast.Module(body=body + [fn], type_ignores=[]), "main.py", "exec"), ns)
    return ns


@pytest.mark.parametrize("headers,status", [({}, 401), ({"X-User-Email": " "}, 401), ({"X-User-Email": "a@example.test"}, 200)])
def test_NEGATIVE_an_anonymous_request_gets_401_like_the_siblings(headers, status):
    from types import SimpleNamespace as NS
    ns = _gate()

    async def ok(_req):
        return NS(status_code=200)

    for path in ("/market/index-ema", "/market/iv", "/market/gauge"):
        assert path not in ns["_PUBLIC_API_PATHS"] | ns["_PUBLIC_API_PATHS_FINNHUB_V2"]
        assert not any(path.startswith(p) for p in ns["_PUBLIC_API_PREFIXES"])
        req = NS(method="GET", url=NS(path=path), headers=headers, cookies={})
        assert asyncio.run(ns["require_auth_middleware"](req, ok)).status_code == status


def test_iv_docstrings_name_the_page_the_badge_left_for():
    import sepa.iv_read as IV
    fn = next(n for n in TREE.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "market_iv_get")
    assert "for the Market Gauge page" in " ".join(ast.get_docstring(fn).split())
    assert "for the card on the Market Gauge page" in " ".join(IV.__doc__.split())
    assert "nav badge" not in ast.get_docstring(fn) + IV.__doc__
