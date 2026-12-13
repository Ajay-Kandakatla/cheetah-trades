"""🇸🇪 Qullamaggie WP-3 (2026-12-13) — the read-only tab module chart_maps.qulla_tab and its GET route. Spec qulla §4
WP-3, tests B1-B8. The docs it reads are WRITTEN by the real writer (chart_maps.qulla_scan) over synthetic inputs into a
db double, so writer and reader share one contract. Fixture: tests/fixtures/qulla_served_2026_12_13.json — rewrite
with QULLA_FIXTURE_WRITE=1.

Ajay 2026-12-13: "I need his setup with scanners and watch list and find stocks like he does and find other pages
where his strategies are mentioned"
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
from datetime import date, datetime
from pathlib import Path

import pytest

from chart_maps import qulla_rules as QR
from chart_maps import qulla_scan as QSC
from chart_maps import qulla_setup as QS
from chart_maps import qulla_tab as QT
from daytrading import data as DD
from supply_demand import key_levels as KL
from tests.test_qulla_scan_2026_12_13 import (EXPECTED, SESSION, TODAY, FakeDB, _dry_loader, _ep_sources,
                                              base_frame, caps_double, ep_world, flat, make_store, scan_payload,
                                              trend)

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "qulla_served_2026_12_13.json"
CHART_MAPS_TS = BACKEND.parent / "frontend" / "src" / "lib" / "chartMaps.ts"
BANNED = "b" + "ounce"
NOW = datetime(2026, 12, 11, 21, 30, tzinfo=KL.ET)        # expected = 12-11 (the doc), EP day = 12-11
FIXED_TS = datetime(2026, 12, 11, 21, 6, tzinfo=KL.ET).timestamp()


# ---------------------------------------------------------------------------
# the world: ~250 names at the REAL thresholds (top 2%), written by the real writer
# ---------------------------------------------------------------------------
def tab_frames():
    f = {"SETA": base_frame(), "SETB": base_frame(dips=(0.96, 0.93, 0.90))}         # SETB: lower lows -> 4/5
    f["RUN0"] = trend(n=140, start=5.0, daily=0.012, r=0.04)
    f["RUN1"] = trend(n=140, start=6.0, daily=0.013, r=0.04)
    f["LOWP"] = trend(n=140, start=2.0, daily=0.03, r=0.05)
    f["SHRT"] = trend(n=10)
    for i in range(240):
        f[f"F{i:03d}"] = flat(n=140, px=10 + (i % 40), seed=i)
    f[QR.MARKET_SYMBOL] = trend(n=140, start=400, daily=0.002, r=0.01, vol=5e7)
    raw = {s: float(df["close"].iloc[-1]) for s, df in f.items()}
    raw["LOWP"] = 0.80
    return f, raw


@pytest.fixture(scope="module")
def world():
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(QSC.time, "time", lambda: FIXED_TS)
        frames, raw = tab_frames()
        sm = make_store(frames, raw)
        caps_fn, _ = caps_double({"RUN0": 3e9})
        db = FakeDB()
        rc = QSC.nightly(NOW, db=db, store_mod=sm, scan_fn=lambda: scan_payload({"SETA": "Set A Inc"}),
                         earnings_fn=lambda: {"ok": True, "map": {"SETA": {"date": "2026-12-15"}}}, caps_fn=caps_fn,
                         printer=lambda *_: None)
        assert rc == QSC.EXIT_OK
        rows, eframes = ep_world()
        rc = QSC.ep_pre(datetime(2026, 12, 11, 9, 20, tzinfo=KL.ET), db=db, printer=lambda *_: None,
                        **_ep_sources(rows, eframes))
        assert rc == QSC.EXIT_OK
        calls = []
        _dry_loader(mp, calls)
        assert QSC.ep_pace(datetime(2026, 12, 11, 10, 0, tzinfo=KL.ET), db=db, printer=lambda *_: None) == 0
    finally:
        mp.undo()
    db.log.clear()
    return db


@pytest.fixture
def no_measured(monkeypatch, tmp_path):
    monkeypatch.setattr(QT, "MEASURED_FILE", tmp_path / "absent.json")
    return tmp_path


def _served(db, now=NOW):
    return QT.served(now=now, db=db)


# ---------------------------------------------------------------------------
# the payload keys (§3.6) and the world's shape
# ---------------------------------------------------------------------------
TOP_KEYS = {"status", "tab", "label", "display_only", "headline", "verdict", "as_of", "expected_as_of", "stale",
            "built_at", "ep_date", "ep_pass", "ep_empty", "market", "lists", "watchlist", "p5", "ep", "counts", "store",
            "thresholds", "built_under", "lines", "unread"}


def test_payload_keys_exact(world, no_measured):
    p = _served(world)
    assert set(p) == TOP_KEYS and p["status"] == "ready" and p["display_only"] is True
    assert p["tab"] == "qullamaggie" and p["label"] == QR.TAB_LABEL
    assert [b["key"] for b in p["lists"]] == ["g1", "g3", "g6"]
    for b in p["lists"]:
        assert set(b) == {"key", "label", "lookback", "top_pct", "ranked", "count", "over_cap", "cap",
                          "over_cap_line", "filtered", "candidates", "rows", "empty"}
        assert set(b["filtered"]) == {"price", "unknown", "dollar_vol", "adr"}
        assert b["count"] + sum(b["filtered"].values()) == b["candidates"]
        for r in b["rows"]:
            assert set(r) == {"symbol", "name", "close", "gain_pct", "rank_pct", "adr_pct", "dollar_vol",
                              "in_lists", "rules_met", "must"}
    assert set(p["watchlist"]) == {"count", "rules_total", "rows", "tiles", "tile_cap", "empty"}
    for r in p["watchlist"]["rows"]:
        assert set(r) == {"symbol", "name", "as_of", "close", "rules_met", "rules", "vol_dry", "pivot", "base_low",
                          "depth_pct", "adr_pct", "sma10", "sma20", "sma50", "ceiling", "stop_floor", "earnings",
                          "flags", "plan", "in_lists"}
        assert set(r["rules"]) == set(QR.RULE_KEYS)
        assert r["vol_dry"]["tag"] == "VENDOR"
    assert set(p["p5"]) == {"gainers", "losers"}
    for side in p["p5"].values():
        assert set(side) == {"label", "count", "filtered", "cap_unknown", "rows", "empty"}
        for r in side["rows"]:
            assert set(r) == {"symbol", "name", "close", "g5_pct", "streak", "streak_move_pct", "cap", "size_met",
                              "drop_met", "tags"}
    assert set(p["ep"]) == {"date", "pass", "built_at", "all_gappers", "count", "filtered", "rows", "empty"}
    assert set(p["ep"]["filtered"]) == {"no_print", "type", "price", "no_bars"}
    for r in p["ep"]["rows"]:
        assert set(r) == {"symbol", "name", "gap_pct", "last", "prev_close", "last_trade_et", "pm_shares",
                          "adv_shares", "pm_vol_x", "pace_x", "pace_minutes", "full_by", "adr_pct", "stop_cap_pct",
                          "stop_floor", "dollar_vol", "g3_pct", "g6_pct", "prior_gaps", "sales_yoy_pct",
                          "sales_read", "catalyst", "catalyst_count", "earnings_today", "plan"}
    assert set(p["counts"]) == {"universe", "read", "short", "stale", "suspect", "type_unknown"}
    assert set(p["store"]) == {"sessions", "from", "to", "missing", "types_complete", "splits_complete"}
    assert set(p["lines"]) == {"honesty", "display_only", "rules", "sources", "data", "measured"}
    assert set(p["market"]) == {"symbol", "as_of", "close", "sma_fast", "sma_slow", "above", "rising_fast",
                                "rising_slow", "momentum", "line", "tag"}
    json.dumps(p, allow_nan=False)


def test_world_at_his_real_thresholds(world, no_measured):
    p = _served(world)
    g6 = {r["symbol"] for r in next(b for b in p["lists"] if b["key"] == "g6")["rows"]}
    assert {"SETA", "SETB", "RUN0", "RUN1"} <= g6 and "LOWP" not in g6
    w = {r["symbol"]: r for r in p["watchlist"]["rows"]}
    assert w["SETA"]["rules_met"] == QR.RULES_TOTAL and w["SETB"]["rules_met"] == QR.RULES_TOTAL - 1
    assert w["SETB"]["rules"]["higher_lows"]["ok"] is False
    assert [r["symbol"] for r in p["watchlist"]["rows"]][0] == "SETA"
    assert {t["symbol"] for t in p["watchlist"]["tiles"]} == set(w)
    assert p["thresholds"]["TOP_PCT"] == QR.TOP_PCT and p["built_under"]["DVOL_MIN"] == QR.DVOL_MIN
    assert p["ep_pass"] == "pace" and p["ep"]["rows"][0]["pace_x"] is not None
    assert p["lines"]["sources"] == [dict(s) for s in QR.SOURCES]
    assert any("Ranked across" in x for x in p["lines"]["data"])


# ---------------------------------------------------------------------------
# B1 the scan doc: expected, else the newest older one (stale), else empty
# ---------------------------------------------------------------------------
def test_B1_doc_selection(world, no_measured):
    p = _served(world)
    assert p["as_of"] == EXPECTED.isoformat() and p["stale"] is False and p["expected_as_of"] == EXPECTED.isoformat()
    later = datetime(2026, 12, 14, 21, 30, tzinfo=KL.ET)                      # expected = Mon 12-14: none yet
    p = _served(world, later)
    assert p["status"] == "ready" and p["stale"] is True and p["as_of"] == EXPECTED.isoformat()
    assert p["expected_as_of"] == "2026-12-14" and any(x.startswith("Stale:") for x in p["lines"]["data"])
    empty = FakeDB()
    p = _served(empty)
    assert p["status"] == "empty" and p["lists"] == [] and p["watchlist"]["rows"] == [] and p["reason"]
    assert set(p) == TOP_KEYS | {"reason"}
    earlier = datetime(2026, 12, 10, 21, 30, tzinfo=KL.ET)                    # only a NEWER doc exists -> empty
    assert _served(world, earlier)["status"] == "empty"


# ---------------------------------------------------------------------------
# B2 the EP doc: today's on a market day, else the newest on or before today; pace over pre
# ---------------------------------------------------------------------------
def test_B2_ep_selection(world, no_measured):
    p = _served(world)
    assert p["ep_date"] == TODAY.isoformat() and p["ep_pass"] == "pace" and p["ep"]["pass"] == "pace"
    sat = datetime(2026, 12, 12, 11, 0, tzinfo=KL.ET)
    p = _served(world, sat)
    assert p["ep_date"] == TODAY.isoformat()                                  # the newest one, its date printed
    mon = datetime(2026, 12, 14, 9, 0, tzinfo=KL.ET)                          # a market day with no doc yet
    assert _served(world, mon)["ep"] is None
    db = copy.deepcopy(world)
    db["qulla_ep"].docs[TODAY.isoformat()].pop("pace")
    p = _served(db)
    assert p["ep_pass"] == "pre" and all(r["pace_x"] is None and r["full_by"] is None for r in p["ep"]["rows"])


# ---------------------------------------------------------------------------
# B3 the measured verdict
# ---------------------------------------------------------------------------
def _fam(word="LEAD"):
    return {"word": word, "n_candidates": 120, "n": 100, "weeks": 60, "symbols": 80,
            "r_net": {"mean": 0.12, "ci": [0.01, 0.25]}, "pct_net": {"mean": 0.8, "ci": [0.1, 1.5]},
            "delta": {"mean": 0.1, "ci_week": [0.02, 0.2], "ci_symbol": [-0.01, 0.21]},
            "delta_pct": {"mean": 0.5, "ci_week": [0.05, 0.9]}, "win_pct": 38.0, "stop_pct": 51.0,
            "median_pct": -1.2, "hold_median": 6, "longest_losing_streak": 9, "skips": {"extended": 4},
            "halves": [{"half": "H1", "n": 50, "mean": 0.1, "ci": [-0.1, 0.3]}],
            "minus_top": [{"k": 5, "mean": 0.05, "ci": [-0.05, 0.15]}],
            "risk_terciles": [{"tercile": 1, "n": 33, "delta": 0.1}], "flags": ["r_only"]}


def _measured():
    return {"study": "qullamaggie", "run_date": "2026-12-20", "window": ["2021-07-01", "2026-12-18"],
            "frozen_sha12": "abcdef123456", "families": {"breakout": _fam("LEAD"), "ep": _fam("NULL")},
            "twins": [], "replications": [], "limits": ["no earnings skip"]}


def test_B3_absent_measured_json(world, no_measured):
    p = _served(world)
    assert p["headline"] == QT.HEADLINE_UNMEASURED and p["verdict"] is None
    assert p["lines"]["measured"] == [QT.NOT_MEASURED_LINE]


def test_B3_measured_json_words(world, monkeypatch, tmp_path):
    f = tmp_path / "m.json"
    f.write_text(json.dumps(_measured()))
    monkeypatch.setattr(QT, "MEASURED_FILE", f)
    p = _served(world)
    assert p["headline"] == "\U0001F534 Outside Gajjala — breakouts LEAD · EPs NULL."
    assert p["verdict"]["breakout"]["word"] == "LEAD" and p["verdict"]["ep"]["word"] == "NULL"
    assert any("+0.12R" in x for x in p["verdict"]["breakout"]["lines"])
    assert any("r_only" in x for x in p["lines"]["measured"])


DAMAGES = [
    lambda m: m.pop("families"),
    lambda m: m["families"]["breakout"].pop("r_net"),
    lambda m: m["families"]["ep"]["delta"].update({"ci_week": [float("nan"), 1.0]}),
    lambda m: m["families"]["breakout"].update({"n": "many"}),
    lambda m: m["families"]["breakout"].update({"word": "MAYBE"}),
    lambda m: m["families"]["ep"].update({"halves": [{"half": "H1"}]}),
    lambda m: m.update({"window": "2021"}),
    lambda m: m["families"]["breakout"].update({"flags": [1]}),
]


@pytest.mark.parametrize("damage", range(len(DAMAGES)))
def test_B3_neg_damaged_measured_json(world, monkeypatch, tmp_path, damage):
    m = _measured()
    DAMAGES[damage](m)
    f = tmp_path / "m.json"
    f.write_text(json.dumps(m))
    monkeypatch.setattr(QT, "MEASURED_FILE", f)
    p = _served(world)
    assert p["status"] == "ready" and p["verdict"] is None
    assert p["lines"]["measured"] == [QT.NOT_AVAILABLE_LINE] and p["headline"] == QT.HEADLINE_NOT_AVAILABLE


@pytest.mark.parametrize("text", ["{not json", "[1, 2]", ""])
def test_B3_neg_unparseable_measured_file(world, monkeypatch, tmp_path, text):
    f = tmp_path / "m.json"
    f.write_text(text)
    monkeypatch.setattr(QT, "MEASURED_FILE", f)
    p = _served(world)
    assert p["verdict"] is None and p["lines"]["measured"] == [QT.NOT_AVAILABLE_LINE]


def test_B3_no_measured_number_typed_in_the_module():
    src = (BACKEND / "chart_maps" / "qulla_tab.py").read_text()
    assert not re.search(r"[+-]\d+\.\d+R\b", src) and "LEAD +" not in src


# ---------------------------------------------------------------------------
# B4 the db raises
# ---------------------------------------------------------------------------
def test_B4_db_raises(no_measured):
    p = QT.served(now=NOW, db=FakeDB(raises=True))
    assert p["status"] == "error" and p["reason"] == "db down" and set(p) == TOP_KEYS | {"reason"}
    assert "Traceback" not in json.dumps(p)


def test_B4_key_never_in_the_reason(no_measured):
    class _DB:
        def __getitem__(self, name):
            raise RuntimeError("https://api.massive.com/x?apiKey=SECRET123")
    p = QT.served(now=NOW, db=_DB())
    assert p["status"] == "error" and "SECRET" not in json.dumps(p)


def test_B4_no_db(monkeypatch, no_measured):
    monkeypatch.setattr(QT, "_db", lambda: None)
    p = QT.served(now=NOW)
    assert p["status"] == "error" and p["reason"]


# ---------------------------------------------------------------------------
# B5 plan lines
# ---------------------------------------------------------------------------
def _plan_texts(p):
    out = [ln for r in p["watchlist"]["rows"] for ln in r["plan"]]
    out += [ln for r in p["ep"]["rows"] for ln in r["plan"]]
    return out


def test_B5_plan_lines_shape_and_numbers(world, no_measured):
    p = _served(world)
    lines = _plan_texts(p)
    assert lines
    for ln in lines:
        assert set(ln) == {"text", "tag", "url"} and ln["tag"] in QR.TAG_SET
        assert ln["url"] is None or ln["url"].startswith("https://")
        low = ln["text"].lower()
        assert BANNED not in low and not re.search(r"\bwill\b", low) and "expected to" not in low
    seta = next(r for r in p["watchlist"]["rows"] if r["symbol"] == "SETA")
    pn = QS.plan_numbers({"pivot": seta["pivot"], "adr_pct": seta["adr_pct"],
                          "close": world["qulla_scan"].docs[EXPECTED.isoformat()]["watchlist"]["rows"][0]["close"]})
    assert seta["stop_floor"] == pytest.approx(pn["stop_floor"]) and seta["ceiling"] == pytest.approx(pn["ceiling"])
    texts = " ".join(ln["text"] for ln in seta["plan"])
    assert f"${QT._px(seta['stop_floor'])}" in texts and f"${QT._px(seta['ceiling'])}" in texts
    assert f"${QT._px(seta['pivot'])}" in texts


def test_B5_earnings_line_only_when_soon(world, no_measured):
    p = _served(world)
    seta = next(r for r in p["watchlist"]["rows"] if r["symbol"] == "SETA")
    setb = next(r for r in p["watchlist"]["rows"] if r["symbol"] == "SETB")
    assert seta["earnings"] == {"date": "2026-12-15", "days_to": 1, "soon": True}
    assert any(ln["text"].startswith("Earnings 2026-12-15 (1 days") for ln in seta["plan"])
    assert setb["earnings"] is None and not any(ln["text"].startswith("Earnings") for ln in setb["plan"])
    late = dict(seta, earnings={"date": "2026-12-21", "days_to": 7, "soon": False})
    assert not any(ln["text"].startswith("Earnings") for ln in QT.breakout_plan(late, {"momentum": True}))


def test_B5_market_line_only_when_not_momentum(world, no_measured):
    p = _served(world)
    assert p["market"]["momentum"] is True
    seta = next(r for r in p["watchlist"]["rows"] if r["symbol"] == "SETA")
    word = f"{QR.MARKET_SYMBOL} is not in his momentum state"
    assert not any(word in ln["text"] for ln in seta["plan"])
    assert any(word in ln["text"] for ln in QT.breakout_plan(seta, {"momentum": False}))
    assert any(word in ln["text"] for ln in QT.breakout_plan(seta, None))
    down = QT.market_block({"close": 1.0, "above": False, "momentum": False})
    assert "under" in down["line"] and "cash is fine" in down["line"] and down["tag"] == "STATED-T"
    up_not_rising = QT.market_block({"close": 1.0, "above": True, "momentum": False})
    assert "not both rising" in up_not_rising["line"]


def test_B5_neg_unknown_numbers_drop_the_line():
    row = {"pivot": 10.0, "adr_pct": None, "ceiling": None, "stop_floor": None, "sma10": None, "sma20": None}
    texts = [ln["text"] for ln in QT.breakout_plan(row, {"momentum": True})]
    assert not any("None" in t or "$—" in t or "(—" in t or "nan" in t.lower() for t in texts)
    assert not any(t.startswith("Stop =") or t.startswith("No entry") for t in texts)


def test_B5_no_banned_word_anywhere_served(world, no_measured):
    p = _served(world)
    text = json.dumps(p, ensure_ascii=False).lower()
    assert BANNED not in text
    src = (BACKEND / "chart_maps" / "qulla_tab.py").read_text().lower()
    assert BANNED not in src


# ---------------------------------------------------------------------------
# B6 the route: read-only, scrubbed, survives every fetch path raising
# ---------------------------------------------------------------------------
def _client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


def test_B6_route_reads_only(world, monkeypatch, no_measured):
    from chart_maps import qulla_store as STORE
    from sepa import prices

    def boom(*a, **k):
        raise AssertionError("the GET must never fetch")
    for mod, name in ((prices, "load_prices"), (prices, "bulk_snapshot"), (prices, "market_snapshot_with_meta"),
                      (DD, "load_intraday"), (DD, "_fetch_massive_minute"), (STORE, "fetch_day"),
                      (STORE, "fetch_splits"), (STORE, "update"), (STORE, "load_matrix")):
        monkeypatch.setattr(mod, name, boom)
    db = copy.deepcopy(world)
    db.log.clear()
    doc = db["qulla_scan"].docs[EXPECTED.isoformat()]
    doc["watchlist"]["rows"][0]["close"] = float("nan")
    monkeypatch.setattr(QT, "_db", lambda: db)
    r = _client().get("/chart-maps/qullamaggie")
    assert r.status_code == 200 and "NaN" not in r.text and "Infinity" not in r.text
    body = r.json()
    assert body["status"] == "ready" and body["tab"] == "qullamaggie"
    assert db.writes() == []
    assert not any(x[1] == "qulla_daily" for x in db.log)
    assert _client().post("/chart-maps/qullamaggie").status_code in (404, 405)


def test_B6_route_registered_get_only():
    from chart_maps import api as A
    routes = [r for r in A.router.routes if getattr(r, "path", None) == QR.API_PATH]
    assert routes and all(r.methods == {"GET"} for r in routes)


# ---------------------------------------------------------------------------
# B7 the label typed once per side
# ---------------------------------------------------------------------------
def _ts_unescape(s: str) -> str:
    s = re.sub(r"\\u\{([0-9A-Fa-f]+)\}", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\(['\"\\])", r"\1", s)
    return s.encode("utf-16", "surrogatepass").decode("utf-16")


def _tab_label(src: str, key: str):
    start = src.find("export const TAB_META")
    if start < 0:
        return None
    m = re.compile(r"(?m)^\s*" + re.escape(key) + r"\s*:\s*\{").search(src, start)
    if not m:
        return None
    body = src[m.end():]
    close = body.find("\n  },")
    body = body if close < 0 else body[:close]
    lm = re.search(r"""\blabel\s*:\s*(['"])((?:\\.|(?!\1).)*)\1""", body)
    return _ts_unescape(lm.group(2)) if lm else None


def test_B7_label_equals_the_frontend():
    got = _tab_label(CHART_MAPS_TS.read_text(encoding="utf-8"), "qullamaggie")
    assert got == QT.TAB_LABEL == QR.TAB_LABEL == "\U0001F1F8\U0001F1EA Qullamaggie"


def test_B7_parser_negatives():
    assert _tab_label("export const TAB_META = {\n  other: {\n    label: 'x',\n  },\n};\n", "qullamaggie") is None
    assert _tab_label("no meta here", "qullamaggie") is None


# ---------------------------------------------------------------------------
# B8 the fixture the frontend's fixture test renders
# ---------------------------------------------------------------------------
def test_B8_fixture_equals_served(world, no_measured):
    got = json.loads(json.dumps(_served(world), allow_nan=False))
    if os.environ.get("QULLA_FIXTURE_WRITE") == "1":
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(json.dumps(got, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    assert FIXTURE.exists(), "fixture missing — run with QULLA_FIXTURE_WRITE=1"
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == got, "served() drifted from the fixture"


def test_constants_pinned_to_the_writer():
    assert QT.COLL_SCAN == QSC.COLL_SCAN and QT.COLL_EP == QSC.COLL_EP
    assert QT.EP_FILTER_KEYS == QSC.EP_FILTER_KEYS and QT.P5_FILTER_KEYS == QSC.P5_FILTER_KEYS
