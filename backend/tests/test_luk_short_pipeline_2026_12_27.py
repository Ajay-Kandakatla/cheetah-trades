"""🥇 Luk short research — the run over stored claims and its script (spec §3.7, package C). The engines of the other
packages are stand-ins with the spec's signatures, except in the last run test. Every name and price is invented."""
from __future__ import annotations

import inspect
import json
import runpy
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from chart_maps.gajjala.ledger import ET
from chart_maps.luk import ledger as LL
from chart_maps.luk.short_research import context as CX
from chart_maps.luk.short_research import costs as CO
from chart_maps.luk.short_research import exits as EX
from chart_maps.luk.short_research import inputs as IN
from chart_maps.luk.short_research import levels as LV
from chart_maps.luk.short_research import params as SP
from chart_maps.luk.short_research import pipeline as PL
from sepa import prices

UTC = timezone.utc
D1, D2 = "2026-12-23", "2026-12-24"
NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
PULL = "pullback_short"
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "luk_short_research.py"
LEVELS = {"state": "ok", "why": "", "sessions_n": 200,
          "levels": [{"price": 48.0, "kind": "swing_low", "label": "swing low", "date": "2026-12-01", "known_on": "2026-12-04"}]}


class Db(dict):
    def __getitem__(self, name):
        return IN._FrozenColl(self.get(name, []))


def utc(day, hhmm):
    return datetime.fromisoformat(f"{day} {hhmm}").replace(tzinfo=ET).astimezone(UTC)


def cid(sym, day=D1):
    return f"{day}|{sym}|{PULL}|aplus"


def alert(sym, day=D1, at="10:00"):
    return {"_id": f"SHADOW:LUK:{day}|{sym}|{PULL}", "date": day, "symbol": sym, "setup": PULL, "state": "shadow",
            "trigger": 50.0, "stop": 51.0, "at": utc(day, at).isoformat()}


def ledger_doc(sym, day=D1, walk=None, entry="filled"):
    fill = {"entry": entry, "fill_px": 50.0, "fill_t": utc(day, "10:02").isoformat()} if entry == "filled" else {"entry": entry}
    return {"_id": cid(sym, day), "date": day, "symbol": sym, "setup": PULL, "version": LL.GRADE_VERSION, "fill": fill, "walk": walk}


def stopped(day=D1):
    return {"exit": "stop", "state": "stopped", "exit_px": 51.0, "exit_t": utc(day, "11:00").isoformat(), "exit_date": day,
            "through_date": day, "r": -1.0, "sessions": 1}


def on(mark, day=D1):
    return {"exit": None, "state": "open", "r_now": mark, "last_close": 50.0 - mark, "through_date": day, "sessions": 1}


def ema_exit(day=D1):
    return {"exit": "ema9_close", "state": "ema9_close", "exit_px": 49.8, "exit_date": day, "through_date": day, "r": 0.2, "sessions": 1}


def price_doc(sym, last=50.0):
    idx = pd.bdate_range(end="2026-12-24", periods=300)
    return {"symbol": sym, "cached_at": NOW.timestamp(), "bars": [
        {"date": d.to_pydatetime().replace(hour=2), "open": last, "high": last + 0.4, "low": last - 0.4, "close": last + i % 3 / 10,
         "volume": 1e7 + i} for i, d in enumerate(idx)]}


def record_db():
    """32 claims shaped like the record: 21 stopped, 1 EMA exit, 3 marked, 4 not graded yet, 3 no entry."""
    walks = [stopped()] * 21 + [ema_exit()] + [on(2.0), on(0.5), on(-0.4)] + [None] * 4
    alerts, docs = [], []
    for i in range(32):
        sym = f"ZZ{i:02d}"
        alerts.append(alert(sym))
        docs.append(ledger_doc(sym, walk=walks[i]) if i < 29 else ledger_doc(sym, entry="no_entry"))
    return {"luk_short_alerts": alerts, "luk_ledger": docs}


class Engines:
    """Stand-ins for levels / context / exits / costs; every call is kept."""

    def __init__(self):
        self.contexts, self.replays, self.fail = [], [], {}

    def gate(self, *, frame, facts, session, now, splits=None):
        return {"state": "ok", "daily_ok": True, "weekly_ok": True, "why": "", "weekly": {}, "weeks": [], "as_of": None}

    def levels(self, *, frame, facts, setup, gate):
        return LEVELS

    def evaluate(self, *, setup, symbol, session, facts, frame, gate, levels, sector_etf, sector_frame, bench_frame, earnings,
                 instrument, trigger=None, now):
        self.contexts.append(dict(symbol=symbol, setup=setup, session=session, trigger=trigger, now=now, sector_etf=sector_etf,
                                  instrument=instrument, earnings=earnings))
        if self.fail.get("context") == symbol:
            raise KeyError("invented")
        return {"symbol": symbol, "verdict": "qualified" if trigger else "screen", "verdict_text": "", "failed": [], "unknown": [],
                "criteria": [], "levels": levels}

    def simulate(self, claim, sessions, levels, variant_key):
        self.replays.append((claim["symbol"], variant_key, levels))
        if self.fail.get("exits") == claim["symbol"]:
            raise ValueError("invented")
        return {"variant": variant_key, "state": "closed", "legs": [{"frac": 1.0, "px": 51.0, "t": claim["fill_t"], "why": "stop",
                                                                     "res": "1m"}],
                "gross_r": -1.0, "remaining": 0.0, "exit_t": claim["fill_t"], "exit_date": claim["date"], "sessions": 1,
                "why": "stop", "flags": [], "known_through": claim["date"], "marks": [(claim["date"], -1.0)]}


@pytest.fixture
def eng(monkeypatch):
    e = Engines()
    for mod, name, fake in ((LV, "frame_gate", e.gate), (LV, "levels_at", e.levels), (CX, "evaluate", e.evaluate),
                            (EX, "simulate", e.simulate)):
        real = inspect.signature(getattr(mod, name)).parameters
        assert list(real) == list(inspect.signature(fake).parameters), name
        monkeypatch.setattr(mod, name, fake)
    monkeypatch.setattr(prices, "_mongo_coll", Db()[IN.PRICES])
    return e


def go(db, **k):
    return PL.run(IN.ReadOnlyDb(Db(db)), now=k.pop("now", NOW), **k)


def by_id(rep):
    return {r["id"]: r for r in rep["rows"]}


# ── the run ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_baseline_cell_equals_the_ledgers_counts(eng):
    rep = go(record_db())
    c = rep["ledger_counts"]
    assert (c["n"], c["filled"], c["stopped"], c["ema9_exits"], c["open"], c["no_entry"]) == (32, 29, 21, 1, 7, 3)
    assert c["entry_weeks"] == 1 and rep["errors"] == []
    for table in rep["compare"]["illustration"].values():
        cell = table["ledger"]["today"]
        assert (cell["n"], cell["mean"], cell["n_open"]) == (c["filled"], c["mean_r_closed"], c["open"])
        assert cell["n_closed"] == c["stopped"] + c["ema9_exits"] and table["counts"]["n_ungraded"] == 4
        assert table["replay"]["base_replay"]["mean"] == -1.0 != cell["mean"]


def test_negative_an_ungraded_row_gets_no_mark_and_an_unfilled_one_no_replay(eng):
    rows = by_id(go(record_db()))
    late, none = rows[cid("ZZ28")], rows[cid("ZZ31")]
    assert late["ledger"]["graded"] is False and late["ledger"]["r_now"] is None and late["costs"]["ledger"] is None
    assert set(late["exits"]) == {v[0] for v in SP.EXIT_VARIANTS}
    assert none["exits"] == {} and none["fill_px"] is None and none["ledger"]["graded"] is True and none["context"]
    assert "ZZ31" not in {s for s, _k, _l in eng.replays}


def test_the_ledgers_costs_use_its_own_exit_and_its_own_mark(eng):
    rows = by_id(go(record_db()))
    st, op = rows[cid("ZZ00")], rows[cid("ZZ22")]
    claim = {k: st[k] for k in ("date", "trigger", "stop", "fill_px", "fill_t")}
    want = CO.cost_of(claim, [{"frac": 1.0, "px": 51.0, "t": st["ledger"]["exit_t"], "why": "stop"}])
    assert st["costs"]["ledger"]["after_r"] == want["after_r"] and st["costs"]["ledger"]["unknown"] == ["spread"]
    assert op["costs"]["ledger"]["after_r"] < 2.0 and op["costs"]["ledger"]["unknown"] == ["spread", "borrow"]
    assert [g["spread_pct"] for g in st["costs"]["weakness_3"]["grid"]] == list(SP.COST_SPREAD_GRID_PCT)


@pytest.mark.parametrize("stage", ["context", "exits"])
def test_negative_one_bad_claim_does_not_stop_the_run_nor_leave_the_baseline(eng, stage):
    eng.fail[stage] = "ZZ05"
    rep = go(record_db())
    assert [(e["id"], e["stage"]) for e in rep["errors"]] == [(cid("ZZ05"), stage)]
    assert len(rep["rows"]) == 32 and rep["compare"]["illustration"][SP.EXIT_PRIMARY]["ledger"]["today"]["n"] == 29
    bad = by_id(rep)[cid("ZZ05")]
    assert (bad["context"] is None and bad["context_basis"] is None and bad["levels"]["state"] == "unknown") if stage == "context" \
        else bad["exits"] == {}
    assert bad["ledger"]["r"] == -1.0


def test_the_context_is_judged_at_the_trigger_with_the_detectors_own_read(eng):
    read = {"_id": f"{D1}|ZZTA", "date": D1, "symbol": "ZZTA", "facts": {"close": 1.0},
            "setups": {PULL: {"trigger": 50.0, "stop": 51.0, "entry_bar_t": f"{D1} 09:55", "criteria": []}}}
    db = {"luk_short_alerts": [alert("ZZTA")], "luk_short_reads": [read],
          "companies": [{"symbol": "ZZTA", "industry": "Semiconductors", "sector": "Technology"}],
          "earnings_calendar": [{"_id": "ZZTA", "next_date": "2027-02-01"}]}
    go(db)
    seen, = eng.contexts
    assert seen["now"] == seen["trigger"]["at"] == utc(D1, "10:00") and seen["trigger"]["read"] == read["setups"][PULL]
    assert seen["sector_etf"] == "SOXX" and seen["instrument"] == "stock" and seen["earnings"]["next_date"] == "2027-02-01"


def recorded(sym="ZZTA", **k):
    return dict({"_id": "r", "date": D1, "claim_id": cid(sym), "fingerprint": SP.fingerprint("context"), "late": False,
                 "recorded_at": "x", "context": {"verdict": "rejected", "failed": ["liquid"], "criteria": [],
                                                 "levels": dict(LEVELS, sessions_n=7)}}, **k)


def test_a_recorded_context_and_its_levels_are_used_as_they_are(eng):
    db = {"luk_short_alerts": [alert("ZZTA")], "luk_ledger": [ledger_doc("ZZTA", walk=stopped())], IN.CONTEXTS: [recorded()]}
    r, = go(db)["rows"]
    assert r["context"]["verdict"] == "rejected" and r["context_basis"] == "recorded" and not r["late"] and not r["old_rules"]
    assert eng.contexts == [] and {lv["sessions_n"] for _s, _k, lv in eng.replays} == {7}


@pytest.mark.parametrize("k,key", [({"late": True}, "late"), ({"late": None}, "late"), ({"fingerprint": "old"}, "old_rules")])
def test_negative_a_late_or_old_rule_context_is_marked(eng, k, key):
    r, = go({"luk_short_alerts": [alert("ZZTA")], IN.CONTEXTS: [recorded(**k)]})["rows"]
    assert r["context_basis"] == "recorded" and r[key] is True


def test_the_recorder_off_means_the_context_is_not_counting_yet(eng):
    now = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    db = {"luk_short_alerts": [alert("ZZTA", "2026-12-28")], "luk_ledger": [ledger_doc("ZZTA", "2026-12-28", stopped("2026-12-28"))]}
    rep = go(db, now=now)
    t = rep["compare"]["holdout"][SP.EXIT_PRIMARY]
    assert rep["compare"]["context_from"] is None and rep["rows"][0]["context_basis"] == "rebuilt"
    assert t["ledger"]["today"]["n"] == t["diff_exit"]["n"] == 1 and t["ledger"]["context"]["n"] == t["replay"]["both"]["n"] == 0
    assert t["counts"]["n_rebuilt"] == 1


def test_the_span_cuts_the_rows_and_an_unknown_span_reads_as_all(eng):
    db = {"luk_short_alerts": [alert("ZZTA"), alert("ZZTB", D2)]}
    at = datetime(2026, 12, 24, 20, 0, tzinfo=UTC)
    assert [r["symbol"] for r in go(db, span="today", now=at)["rows"]] == ["ZZTB"]
    assert len(go(db, span="junk")["rows"]) == 2 and go(db, span="junk")["span"] == "all"


def test_negative_the_list_cap_takes_no_claim_and_no_recorded_context_out_of_the_comparison(eng, monkeypatch):
    db = dict(record_db(), **{IN.CONTEXTS: [recorded("ZZ28")]})
    whole = go(db)
    monkeypatch.setattr(SP, "MAX_CLAIMS", 3)
    rep = go(db)
    assert len(rep["rows"]) == 32 and rep["errors"] == [] and rep["compare"] == whole["compare"]
    t = rep["compare"]["illustration"][SP.EXIT_PRIMARY]
    assert t["replay"]["exit"]["n_closed"] == 29 and t["counts"]["n_unrecorded"] == 0 and t["counts"]["n_not_observable"] == {}
    assert t["ledger"]["context"]["n"] + t["ledger"]["rejected"]["n"] == 29
    assert by_id(rep)[cid("ZZ28")]["context_basis"] == "recorded"


def test_an_unreadable_ledger_raises_and_an_empty_store_does_not(eng):
    rep = go({})
    assert rep["rows"] == [] and rep["ledger_counts"]["n"] == 0 and rep["parity"] == []

    class Down(Db):
        def __getitem__(self, name):
            raise OSError("down")
    with pytest.raises(OSError):
        PL.run(IN.ReadOnlyDb(Down()), now=NOW)


def test_screens_are_todays_names_without_a_claim_and_enter_no_cell(eng, monkeypatch):
    at = datetime(2026, 12, 24, 16, 0, tzinfo=UTC)

    def read(sym, day=D2, ext=None):
        return {"_id": f"{day}|{sym}", "date": day, "symbol": sym, "facts": {"ext_w9_adr": ext}}
    db = {"luk_short_alerts": [alert("ZZTA", D2)],
          "luk_short_reads": [read("ZZTA"), read("ZZTC", ext=12.0), read("ZZTB"), read("ZZTD", D1)]}
    assert go(db, now=at)["screen"] == []
    rep = go(db, now=at, with_screen=True)
    assert [s["symbol"] for s in rep["screen"]] == ["ZZTB", "ZZTC"] and {s["verdict"] for s in rep["screen"]} == {"screen"}
    asked = {c["symbol"]: c for c in eng.contexts if c["trigger"] is None}
    assert asked["ZZTB"]["now"] == utc(D2, "09:30")
    assert (asked["ZZTB"]["setup"], asked["ZZTC"]["setup"]) == ("pullback_short", "parabolic_short")
    assert [r["symbol"] for r in rep["rows"]] == ["ZZTA"]
    monkeypatch.setattr(SP, "SCREEN_MAX", 1)
    assert len(go(db, now=at, with_screen=True)["screen"]) == 1


# ── one claim ────────────────────────────────────────────────────────────────────────────────────────────────────
def view_db():
    minutes = [{"ts_utc": utc(D1, t).replace(tzinfo=None).isoformat(), "open": 50.0, "high": 50.2, "low": 49.8, "close": 50.0,
                "volume": 10.0, "session": s} for t, s in (("09:00", "premarket"), ("09:30", "rth"), ("09:34", "rth"), ("09:35", "rth"))]
    return {"luk_short_alerts": [alert("ZZTA")], "luk_ledger": [ledger_doc("ZZTA", walk=stopped())],
            "intraday_cache": [{"symbol": "ZZTA", "date": D1, "cached_at": datetime(2026, 12, 24, 9, 0), "bars": minutes}]}


def test_one_claim_to_draw(eng):
    v = PL.claim_view(IN.ReadOnlyDb(Db(view_db())), cid("ZZTA"), now=NOW)
    s, = v["sessions"]
    assert [b["t"] for b in s["bars"]] == [f"{D1} 09:05", f"{D1} 09:35", f"{D1} 09:40"] and s["bars"][0]["s"] == "pre"
    assert {x["key"]: x["price"] for x in v["lines"]} == {"short": 50.0, "stop": 51.0, "cover": 48.0}
    assert set(v["legs"]) == {x[0] for x in SP.EXIT_VARIANTS} and v["errors"] == []


def test_a_claim_that_never_filled_still_draws_its_own_day_with_no_exit(eng):
    db = dict(view_db(), luk_ledger=[ledger_doc("ZZTA", entry="no_entry")])
    v = PL.claim_view(IN.ReadOnlyDb(Db(db)), cid("ZZTA"), now=NOW)
    s, = v["sessions"]
    assert s["date"] == D1 and s["res"] is None and len(s["bars"]) == 3
    assert v["legs"] == {} and {x["key"] for x in v["lines"]} == {"short", "stop"} and eng.replays == []


@pytest.mark.parametrize("bad", ["", "junk", cid("ZZNO"), f"{D1}|ZZTA|{PULL}", None])
def test_negative_an_unknown_claim_is_none(eng, bad):
    assert PL.claim_view(IN.ReadOnlyDb(Db(view_db())), bad, now=NOW) is None


# ── the real engines behind the same calls ───────────────────────────────────────────────────────────────────────
def real_db():
    minutes = [("09:30", 50.4, 50.9, 50.2, 50.3), ("10:02", 50.1, 50.2, 49.9, 50.0), ("11:00", 50.5, 51.2, 50.4, 51.0),
               ("15:59", 50.2, 50.3, 50.1, 50.2)]
    doc = {"symbol": "ZZTA", "date": D1, "cached_at": datetime(2026, 12, 24, 9, 0), "bars": [
        {"ts_utc": utc(D1, t).replace(tzinfo=None).isoformat(), "open": o, "high": h, "low": lo, "close": c, "volume": 1.0}
        for t, o, h, lo, c in minutes]}
    return {"luk_short_alerts": [alert("ZZTA"), alert("ZZTB")], "intraday_cache": [doc],
            "luk_ledger": [ledger_doc("ZZTA", walk=stopped()), ledger_doc("ZZTB", walk=on(1.0))]}


def test_the_real_engines_answer_through_the_same_calls(monkeypatch):
    monkeypatch.setattr(prices, "_mongo_coll", Db(price_cache=[price_doc(s) for s in ("ZZTA", "ZZTB", "QQQ")])[IN.PRICES])
    rep = go(real_db())
    rows = by_id(rep)
    assert rep["errors"] == []
    assert rows[cid("ZZTA")]["exits"]["base_replay"]["gross_r"] == -1.0
    assert rows[cid("ZZTA")]["context"]["verdict"] in ("unknown", "rejected")      # no stored facts: never a fit
    assert rows[cid("ZZTB")]["exits"]["base_replay"]["state"] == "not_observable"
    assert rows[cid("ZZTA")]["exits"]["third_low"]["state"] == "not_observable"
    assert {p["symbol"]: p["why"] for p in rep["parity"]} == {"ZZTA": None, "ZZTB": "no saved bar"}


# ── the script ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def script():
    return runpy.run_path(str(SCRIPT), run_name="luk_short_research_script")


def freeze(script, folder):
    db = dict(real_db(), price_cache=[price_doc(s) for s in ("ZZTA", "ZZTB", "QQQ", "ZZNO")])
    return script["freeze"](IN.ReadOnlyDb(Db(db)), folder, NOW)


def test_a_frozen_folder_gives_the_same_run_with_its_own_clock(script, tmp_path, monkeypatch):
    man = freeze(script, tmp_path / "f")
    assert man["collections"]["price_cache"]["count"] == 3 and man["collections"]["luk_ledger"]["count"] == 2
    marker = object()
    monkeypatch.setattr(prices, "_mongo_coll", marker)
    out, md = tmp_path / "o.json", tmp_path / "o.md"
    assert script["main"](["--from-frozen", str(tmp_path / "f"), "--json", str(out), "--md", str(md)]) == 0
    rep = json.loads(out.read_text())
    assert rep["as_of"] == NOW.isoformat() and rep["errors"] == [] and rep["ledger_counts"]["filled"] == 2
    assert prices._mongo_coll is marker                              # the price reader is put back
    text = md.read_text()
    assert "Illustration, not proof" in text and "recorder is off" in text and "too few days: 1 of 10" in text


def test_negative_a_folder_with_files_in_it_is_never_written_over(script, tmp_path):
    (tmp_path / "keep.txt").write_text("x")
    with pytest.raises(SystemExit):
        freeze(script, tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]


@pytest.mark.parametrize("flag", ["--json", "--md", "--freeze"])
def test_negative_an_output_inside_a_work_tree_is_refused(script, tmp_path, monkeypatch, flag):
    monkeypatch.setitem(script["main"].__globals__, "live_db", lambda: pytest.fail("the store was opened"))
    (tmp_path / ".git").write_text("gitdir: elsewhere")
    for bad in (tmp_path / "a" / "b", SCRIPT.parent / "x"):
        with pytest.raises(SystemExit):
            script["main"]([flag, str(bad)])
        assert not bad.exists()


def test_negative_a_frozen_run_without_a_time_is_refused(script, tmp_path):
    with pytest.raises(SystemExit):
        script["main"](["--from-frozen", str(tmp_path)])


def test_json_has_no_nan(script):
    from fractions import Fraction
    import numpy as np
    got = script["plain"]({"a": float("nan"), "b": np.float64(1.5), "c": (Fraction(1, 2), NOW)})
    assert got == {"a": None, "b": 1.5, "c": [0.5, NOW.isoformat()]}


# ── the package never writes or fetches ──────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("mod", [IN, PL, PL.CP], ids=["inputs", "pipeline", "compare"])
def test_negative_no_fetching_reader_and_no_write_call_in_the_source(mod):
    import ast
    names = {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(ast.parse(inspect.getsource(mod)))
             if isinstance(n, (ast.Attribute, ast.Name))}
    assert not names & {"load_prices", "load_intraday", "fetch_frame", "closed_through", "grade_step", "update_one", "insert_one",
                        "replace_one", "upsert_daily", "create_index", "MongoClient"}


def test_negative_a_price_read_that_raises_is_asked_again():
    calls = []

    def read(sym):
        calls.append(sym)
        if len(calls) == 1:
            raise OSError("down")
        return "frame", 1.0
    f = PL._Frames(read)
    with pytest.raises(OSError):
        f.get("QQQ")
    assert f.get("QQQ") == f.get("QQQ") == ("frame", 1.0) and calls == ["QQQ", "QQQ"]


# ── "today" is the session of the board around the fold (2026-12-27) ─────────────────────────────────────────────
def et(day, hhmm):
    return utc(day, hhmm)


@pytest.mark.parametrize("now,today,yesterday", [
    (et("2026-12-27", "12:00"), "2026-12-24", "2026-12-23"),                  # Sunday after a Friday holiday
    (et("2026-12-25", "12:00"), "2026-12-24", "2026-12-23"),                  # the holiday itself
    (et("2026-12-28", "03:00"), "2026-12-24", "2026-12-23"),                  # Monday, before the first pass
    (et("2026-12-28", "15:00"), "2026-12-28", "2026-12-24"),                  # Monday, in the session
])
def test_the_span_chips_mean_the_boards_days(eng, now, today, yesterday):
    from chart_maps.luk import tab as LT
    db = {"luk_short_alerts": [alert(f"ZZ{i}", day=d) for i, d in enumerate(("2026-12-22", D1, D2, "2026-12-28"))]}
    assert LT.session_for(now)[0].isoformat() == today
    for span, day in (("today", today), ("yesterday", yesterday)):
        got = {r["date"] for r in go(db, now=now, span=span)["rows"]}
        want = {day} if utc(day, "10:00") <= now else set()
        assert got == want, span
    record = LL.record_sessions(LT.session_for(now)[0])
    for span in ("5d", "10d"):
        days = {d.isoformat() for d in LL.span_sessions(span, LT.session_for(now)[0], record)}
        assert {r["date"] for r in go(db, now=now, span=span)["rows"]} == {r["date"] for r in go(db, now=now)["rows"]} & days


# ── the cover level's words fit the chart's edge (2026-12-27) ────────────────────────────────────────────────────
@pytest.mark.parametrize("kind,label,words", [
    (LV.KIND_SWING, "swing low 2026-12-16", "low 12-16"), (LV.KIND_WEEKLY, "weekly low, week to 2026-12-16", "wk low 12-16"),
    (LV.KIND_AVWAP, "AVWAP from the 2026-12-16 low", "AVWAP"), (LV.KIND_EMA21, "daily 21 EMA", "21 EMA"),
    ("new kind", "some level", "some level")])
def test_the_cover_line_has_short_words(kind, label, words):
    assert PL._level_words({"kind": kind, "label": label, "date": "2026-12-16", "price": 1.0}) == words


def test_NEGATIVE_a_level_without_a_date_keeps_its_own_label():
    assert PL._level_words({"kind": LV.KIND_SWING, "label": "swing low", "date": None}) == "swing low"
