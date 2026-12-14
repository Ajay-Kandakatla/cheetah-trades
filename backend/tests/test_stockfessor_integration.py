"""🎓 Stock Fessor — the cross-package proof (spec stockfessor rev 5 §4 shared + §5.2, 2026-12-13). SHADOW ONLY.

Ajay 2026-12-13: "Ok for stock fessor do not go by Gajjala just list list any runners based on his starategy that kept 50%
of the highs or something.." · "Look at his setup as a standalone but tag the card with Stockfessor or something in A+ for
me to distinguish" · HIS Q1 "Own nightly list" · HIS Q9 "Everywhere".

ONE chain, every package's REAL code, fakes only at the edges (no Mongo — tests/test_stockfessor_store.FakeDB; no network —
the counting readers below):
  WP-2 grouped fixtures → nightly.runners_of → the stored list → WP-3 run.run_pass (dry AND claimed) with WP-1's real YSXT
  fixtures (the 12-10 closed daily frame, the 12-11 1-minute day) → WP-5 board.block over the store → WP-5
  tagging.tag_board on the REAL 🅰️ golden payload (tests/fixtures/gajjala/past_aplus_board_2026_12_13.json, session
  2026-12-14) through store.qualifying — CABO / SFIX tagged (held 12-11 runners), AXG / ELPW never → tagging.tag_watch on
  Watch-shaped rows.
Plus the shared files: the three backend/crontab lines (through market_hours.gate; the pass step "/5" × 60 ==
rules.SF_PASS_CADENCE_SEC), the rules_info "stockfessor" section (words.rule_text / honesty_text, right after "luk"), and
the no-push / no-GG-hook guarantees. NEGATIVES marked NEG. Synthetic pieces are said so: every non-YSXT daily frame is a
synthetic frame that AGREES with its nightly row; non-YSXT names have no minute bars.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import float_read as FR
from chart_maps.stockfessor import board as B
from chart_maps.stockfessor import facts as SFF
from chart_maps.stockfessor import nightly as N
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import run as R
from chart_maps.stockfessor import setup
from chart_maps.stockfessor import store as S
from chart_maps.stockfessor import tagging as TG
from chart_maps.stockfessor import words as W
from supply_demand import key_levels as KL
from supply_demand import rules_info as RI
from tests.test_stockfessor_store import FakeDB

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
FIX = BACKEND / "tests" / "fixtures" / "stockfessor"
APLUS_GOLDEN = BACKEND / "tests" / "fixtures" / "gajjala" / "past_aplus_board_2026_12_13.json"
CRONTAB = BACKEND / "crontab"
D0, D1, D2, MON = date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 14)
NOT_HELD_12_10 = {"PDC", "ICCM", "VNDA", "RANI"}           # spec §1.4: 13 of the 17 12-10 runners held open→high
HELD_12_11 = {"CABO", "AIIO", "ZSQR", "PASW", "GVH", "PMEC", "XTLB", "SFIX", "FISN", "AUC"}   # spec §1.4 / §5.5
FLOAT_OVER_12_11 = {"ZSQR", "SFIX", "FISN", "AUC"}         # spec sf_float §1.3: the held 12-11 names whose float is ≥ 20M
CACHE_ROWS = FIX / "float_split_cache_rows_2026_12_14.json"   # WP-D's byte copy of the critic's read-only shares_cache find


def _stored_floats() -> dict:
    """Stored reads 2026-12-14 (spec sf_float §1.3 — one read-only shares_cache find, 04:00 ET; the rows of
    CACHE_ROWS, never retyped) in float_for's answer shape: a Yahoo FLOAT figure → {"shares", "src": "float"}; shares
    outstanding only → {"shares", "src": "shares_out_yf"}. A name with no row (most 12-10 names: the find covered the
    study's names) answers None = unknown — the card is kept."""
    out = {}
    for sym, row in json.loads(CACHE_ROWS.read_text(encoding="utf-8"))["rows"].items():
        if row.get("float_shares"):
            out[sym] = {"shares": row["float_shares"], "src": SFF.FLOAT_SRC}
        elif row.get("shares_outstanding"):
            out[sym] = {"shares": row["shares_outstanding"], "src": "shares_out_yf"}
    return out


STORED_FLOATS = _stored_floats()


def et(h, m, day=D2) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=ET)


@pytest.fixture(autouse=True)
def _switch_on(monkeypatch):
    monkeypatch.delenv(SFR.SF_ENV_SWITCH, raising=False)
    monkeypatch.setattr(SFR, "SF_ENABLED", True)


# ── WP-2 fixtures → the REAL nightly rule ─────────────────────────────────────────────────────────────────────────
def _grouped(day: date) -> dict:
    return {s: tuple(r) for s, r in json.loads((FIX / f"grouped_{day:%Y_%m_%d}.json").read_text())["rows"].items()}


def _types() -> dict:
    return json.loads((FIX / "types_2026_12_11.json").read_text())["types"]


def _runners(day1: date) -> list:
    rows, _counts = N.runners_of(_grouped(day1), _grouped(KL.prev_market_day(day1)), _types())
    return rows


# ── WP-1 fixtures (REAL YSXT) + synthetic agreeing frames for the rest ────────────────────────────────────────────
def _ysxt_daily() -> pd.DataFrame:
    rows = json.loads((FIX / "ysxt_2026_12_10_daily.json").read_text())["rows"]
    df = pd.DataFrame(rows)
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("date")))
    return df


def _ysxt_minutes() -> pd.DataFrame:
    bars = json.loads((FIX / "ysxt_2026_12_11_bars1.json").read_text())["bars"]
    df = pd.DataFrame(bars)
    df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("ts_utc")))
    return df[df["session"].isin(["premarket", "rth"])]


def _synth_daily(row: dict, day1: date, n: int = 260) -> pd.DataFrame:
    """SYNTHETIC: n market days ending on day 1, flat at the prior close, the last bar = the nightly row's o/h/l/c."""
    days = [day1]
    while len(days) < n:
        days.append(KL.prev_market_day(days[-1]))
    days.reverse()
    p = float(row["prev_close"])
    return pd.DataFrame({"open": [p] * (n - 1) + [row["o"]], "high": [p] * (n - 1) + [row["h"]],
                         "low": [p] * (n - 1) + [row["l"]], "close": [p] * (n - 1) + [row["c"]],
                         "volume": [1e6] * n}, index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]))


class Edge:
    """The ONLY fakes: the list store read, the split / daily / minute / float readers. Counts every call.
    float_for answers the stored reads 2026-12-14 (STORED_FLOATS) unless `floats` overrides them per name."""

    def __init__(self, rows: list, day1: date, floats: dict | None = None):
        self.rows, self.day1 = rows, day1
        self.floats = STORED_FLOATS if floats is None else floats
        self.float_names: list = []
        self.n = {"list_for": 0, "build_list": 0, "split": 0, "daily": 0, "minutes": 0}
        self.minute_calls: list = []

    def deps(self) -> R.Deps:
        return R.Deps(clock=lambda: 0.0, list_for=self.list_for, build_list=self.build_list, types=lambda: ({}, True, 0),
                      split_fetch=self.split_fetch, daily=self.daily, minutes=self.minutes, float_for=self.float_for)

    def list_for(self, day1):
        self.n["list_for"] += 1
        assert day1 == self.day1
        return True, {"_id": day1.isoformat(), "complete": True, "rows": self.rows}

    def build_list(self, day1, dry=True, **kw):
        self.n["build_list"] += 1
        raise AssertionError("a stored complete list is never rebuilt")

    def split_fetch(self, sym, since_iso):
        self.n["split"] += 1
        return []

    def daily(self, sym, **kw):
        if sym == SFR.SF_SPX_SYMBOL:
            return None
        self.n["daily"] += 1
        if sym == "YSXT" and self.day1 == D1:
            return _ysxt_daily()
        return _synth_daily(next(r for r in self.rows if r["symbol"] == sym), self.day1)

    def minutes(self, sym, day, include_premarket=True, **kw):
        if sym == SFR.SF_SPX_SYMBOL:
            return None
        self.n["minutes"] += 1
        self.minute_calls.append((sym, day))
        assert day != self.day1, f"NEG: a day-1 minute load of {sym}"
        if sym == "YSXT" and day == D2:
            return _ysxt_minutes()
        return None                                            # SYNTHETIC gap: no other name has minute bars here

    def float_for(self, names, session, now):
        self.float_names.append(list(names))
        return {s: self.floats.get(s) for s in names}


def _pass(day1: date, now: datetime, *, dry: bool, db=None, floats: dict | None = None):
    rows = _runners(day1)
    edge = Edge(rows, day1, floats)
    db = db if db is not None else FakeDB()
    sink: list = []
    if dry:
        out = R._run(now, db=db, deps=edge.deps(), dry=True, sink=sink)
    else:
        out = R.run_pass(now, db=db, deps=edge.deps())
    return out, db, edge, rows, sink


# ── 1. the list ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_nightly_list_from_the_grouped_fixtures_holds_ysxt_regular_hours():
    rows = _runners(D1)
    assert len(rows) == 17
    y = rows[0]
    assert y["symbol"] == "YSXT" and (y["o"], y["h"], y["c"]) == (0.59, 4.60, 3.34)   # H 4.60 = regular hours (no 5.43)
    assert round(y["run_pct"], 1) == 768.1
    assert setup.holds_bar(y)[SFR.SF_HOLD_RULE] is True                                # (0.59 + 4.60)/2 = 2.595 ≤ 3.34
    held = {r["symbol"] for r in rows if setup.holds_bar(r)[SFR.SF_HOLD_RULE]}
    assert len(held) == 13 and not held & NOT_HELD_12_10                             # spec §1.4
    m = _runners(D2)
    assert len(m) == 18 and {r["symbol"] for r in m if setup.holds_bar(r)[SFR.SF_HOLD_RULE]} == HELD_12_11
    assert "AXG" not in {r["symbol"] for r in m}                                      # NEG: AXG is no 12-11 runner
    ys = next(r for r in m if r["symbol"] == "YSXT")
    assert setup.holds_bar(ys)[SFR.SF_HOLD_RULE] is False                             # NEG: YSXT 12-11 did not hold


# ── 2. the dry pass on the real list + his real day ───────────────────────────────────────────────────────────────
def test_dry_pass_ysxt_triggered_1005_and_writes_nothing():
    out, db, edge, rows, sink = _pass(D1, et(10, 45), dry=True)
    assert tuple(out) == S.PASS_KEYS and out["state"] == "ok"
    assert out["session"] == "2026-12-11" and out["day1"] == "2026-12-10"
    assert out["n_runners"] == 17 and out["n_held"] == 13
    by = {d["symbol"]: d for d in sink}
    rd = by["YSXT"]["read"]
    assert rd["state"] == "triggered"
    assert rd["push_t"] == "2026-12-11 09:35" and rd["fail_t"] == "2026-12-11 09:40" and rd["reclaim_t"] == "2026-12-11 10:05"
    assert datetime.fromisoformat(rd["entry_t"]) >= et(10, 5) + timedelta(seconds=GC.BAR_SETTLE_SEC)
    assert abs(rd["level"] - 4.60) < 1e-9 and rd["gain_pct"] < SFR.SF_MAX_DAY_GAIN_PCT
    assert set(by["YSXT"]["walks"]) == set(SFR.SF_EXIT_RULES)
    assert all(db[c].docs == {} for c in (S.COLL_DAYS, S.COLL_PASS, S.COLL_STATE))   # NEG: dry writes nothing
    assert ("YSXT", D2) in edge.minute_calls and all(d == D2 for _, d in edge.minute_calls)
    assert edge.n["build_list"] == 0                                                   # NEG: a stored list is not rebuilt


def test_dry_pass_with_no_stored_list_builds_it_in_memory(monkeypatch):
    """§3.4: `--dry-run` with no stored list builds it in memory through the REAL nightly.build (dry). Fixed 2026-12-13:
    run._build_list unwraps nightly.build's {state, doc, fetches} (it used to return the wrapper → no_list)."""
    days = {D0: _grouped(D0), D1: _grouped(D1)}
    monkeypatch.setattr(N, "fetch_grouped_day", lambda day, **kw: days.get(day))
    edge = Edge(_runners(D1), D1)
    deps = edge.deps()
    deps.list_for = lambda day1: (True, None)
    deps.build_list = R._build_list
    deps.types = lambda: (_types(), True, 0)
    sink, db = [], FakeDB()
    out = R._run(et(10, 45), db=db, deps=deps, dry=True, sink=sink)
    assert out["state"] == "ok" and out["n_runners"] == 17 and out["n_held"] == 13
    rd = {d["symbol"]: d for d in sink}["YSXT"]["read"]
    assert rd["state"] == "triggered" and rd["reclaim_t"] == "2026-12-11 10:05"          # §5.4 on the in-memory list
    assert all(db[c].docs == {} for c in (S.COLL_DAYS, S.COLL_PASS, S.COLL_STATE))   # NEG: dry writes nothing


def test_NEGATIVE_dry_build_with_a_failed_grouped_read_is_no_list_not_a_crash(monkeypatch):
    """nightly.build → fetch_failed (doc None) → the unwrapped None → ONE no_list state, no rows, nothing written."""
    monkeypatch.setattr(N, "fetch_grouped_day", lambda day, **kw: None)
    edge = Edge(_runners(D1), D1)
    deps = edge.deps()
    deps.list_for = lambda day1: (True, None)
    deps.build_list = R._build_list
    deps.types = lambda: (_types(), True, 0)
    assert R._build_list(D1, dry=True, fetch_types=deps.types) is None
    db = FakeDB()
    out = R._run(et(10, 45), db=db, deps=deps, dry=True, sink=[])
    assert out["state"] == "no_list" and out["n_runners"] == 0
    assert edge.minute_calls == [] and all(db[c].docs == {} for c in (S.COLL_DAYS, S.COLL_PASS, S.COLL_STATE))


# ── 3. the claimed pass → the store → the served block ───────────────────────────────────────────────────────────
def test_claimed_pass_then_board_block_reads_the_store():
    out, db, edge, rows, _ = _pass(D1, et(10, 45), dry=False)
    assert out["state"] == "ok" and len(db[S.COLL_PASS].docs) == 1
    blk = B.block(None, session=D2, now=et(10, 46), is_today=True, in_window=True, tf="5m", v=None,
                  days=lambda s: S.days_for(s, db=db), last=lambda s: S.last_pass(s, db=db))
    tiles = blk.pop("_tiles")
    assert set(blk) == set(B.BLOCK_KEYS) and blk["read_state"] == "ok"
    assert blk["n"] == 17 and blk["n_held"] == 13
    assert [t["symbol"] for t in tiles][:1] == ["YSXT"]                               # biggest day-1 run first
    ysxt = tiles[0]
    assert ysxt["tf"] == SFR.SF_FRAME and ysxt["gajjala"]["setup"] == SFR.SF_SUB
    assert ysxt["gajjala"]["state_label"].startswith("🎓 ▲ reclaim 10:05")
    quiet = {q["symbol"]: q["why"] for q in blk["quiet"]}
    assert {s for s, w in quiet.items() if w == "not_held"} == NOT_HELD_12_10       # listed, never dropped
    assert len(tiles) + len(blk["quiet"]) == 17
    assert len(tiles) <= GC.TILE_LIMIT_MAX
    assert "%" not in json.dumps(blk["track"]["rows"], ensure_ascii=False)          # NEG: 🏁 counts only [C9]
    assert "bounce" not in json.dumps(blk, ensure_ascii=False).lower()               # NEG
    ring = S.days_for(D2, db=db)
    rung = [d for d in ring if d.get("ring")]
    assert [d["symbol"] for d in rung] == ["YSXT"] and rung[0]["ring"]["key"].startswith("SHADOW:SF:")


# ── 4. Part B — the ONE tag engine on the REAL 🅰️ golden, through store.qualifying ───────────────────────────────
@pytest.fixture()
def mon_db():
    _out, db, _e, _rows, _ = _pass(D2, et(10, 45, MON), dry=False)                   # the 12-11 runners on day 2 Mon 12-14
    return db


def _qual(db):
    calls = []

    def read(pairs):
        calls.append(list(pairs))
        return S.qualifying(pairs, db=db)
    return read, calls


def test_tag_board_on_the_real_aplus_golden_cabo_only_sfix_float_over_never_axg(mon_db):
    """Ajay 2026-12-14 "Yes make it hard filter please": SFIX (a held 12-11 runner, stored float 110.6M) is
    `qualifies False` / `why float_over` → NOT tagged; CABO (4.5M) keeps its tag. Through the REAL store.qualifying."""
    golden = json.loads(APLUS_GOLDEN.read_text(encoding="utf-8"))
    out = copy.deepcopy(golden)
    assert out["session"]["date"] == MON.isoformat() and out["sub"] == GC.PAST_APLUS_SUB
    by = {d["symbol"]: d for d in S.days_for(MON, db=mon_db)}
    assert by["CABO"]["qualifies"] is True and by["ELPW"]["qualifies"] is False       # the daily bar decides
    assert by["SFIX"]["qualifies"] is False and by["SFIX"]["why"] == R.FLOAT_OVER_WHY   # NEG: his float filter
    assert by["SFIX"]["float"] == STORED_FLOATS["SFIX"]["shares"] and by["SFIX"]["float_state"] == R.FLOAT_OK
    assert by["CABO"]["float"] == STORED_FLOATS["CABO"]["shares"] and by["CABO"]["float_state"] == R.FLOAT_OK
    read, calls = _qual(mon_db)
    n = TG.tag_board(out, MON.isoformat(), GC.PAST_APLUS_SUB, read=read)
    assert n >= 1 and len(calls) == 1                                                 # ONE read
    tagged = {t["symbol"] for t in out["tiles"] if "sf_text" in t}
    assert tagged == {"CABO"}
    for t in out["tiles"]:
        if t["symbol"] in tagged:
            assert t["sf_text"] == SFR.SF_TAG_TEXT and t["sf_title"].startswith("🎓")
    for t in out["tiles"]:                                                            # NEG: SFIX / AXG / ELPW never
        if t["symbol"] in ("SFIX", "AXG", "ELPW"):
            assert "sf_text" not in t and "sf_title" not in t
    assert "SFIX" in {t["symbol"] for t in golden["tiles"]}                          # SFIX IS on the A+ golden


def test_NEG_tag_board_changes_only_the_tag_keys_and_never_the_order(mon_db):
    golden = json.loads(APLUS_GOLDEN.read_text(encoding="utf-8"))
    out = copy.deepcopy(golden)
    read, _ = _qual(mon_db)
    TG.tag_board(out, MON.isoformat(), GC.PAST_APLUS_SUB, read=read)

    def strip(x):
        if isinstance(x, dict):
            return {k: strip(v) for k, v in x.items() if k not in TG.TAG_KEYS}
        if isinstance(x, list):
            return [strip(v) for v in x]
        return x
    assert strip(out) == golden
    assert [t["symbol"] for t in out["tiles"]] == [t["symbol"] for t in golden["tiles"]]


def test_NEG_tag_board_on_another_session_or_an_empty_store_tags_nothing(mon_db):
    golden = json.loads(APLUS_GOLDEN.read_text(encoding="utf-8"))
    out = copy.deepcopy(golden)
    read, _ = _qual(mon_db)
    assert TG.tag_board(out, D2.isoformat(), GC.PAST_APLUS_SUB, read=read) == 0      # 12-11 docs: no 12-11 runner held
    out2 = copy.deepcopy(golden)
    read2, _ = _qual(FakeDB())
    assert TG.tag_board(out2, MON.isoformat(), GC.PAST_APLUS_SUB, read=read2) == 0
    assert out == golden and out2 == golden


def test_tag_watch_on_watch_rows_aplus_only(mon_db):
    rows = [{"symbol": "CABO", "aplus": {"state": "aplus"}},
            {"symbol": "SFIX", "auto": {"why": WC.AUTO_APLUS_WHY}},
            {"symbol": "AXG", "aplus": {"state": "aplus"}},
            {"symbol": "AIIO"},                                                       # held, but no A+ on Watch
            {"symbol": "ZSQR", "auto": {"why": "potential"}}]
    before = copy.deepcopy(rows)
    read, calls = _qual(mon_db)
    assert TG.tag_watch(rows, MON.isoformat(), read=read) == 1
    assert [r["symbol"] for r in rows if "sf_text" in r] == ["CABO"]                  # NEG: SFIX float_over — no tag
    assert sorted(calls[0]) == sorted([(MON.isoformat(), "CABO"), (MON.isoformat(), "SFIX"), (MON.isoformat(), "AXG")])
    assert [{k: v for k, v in r.items() if k not in TG.TAG_KEYS} for r in rows] == before   # NEG: nothing else moved


# ── 4b. his float filter end to end (spec sf_float main-session step 2; Ajay 2026-12-14 "Yes make it hard filter please")
def _mon_block(db):
    return B.block(None, session=MON, now=et(10, 46, MON), is_today=True, in_window=True, tf="5m", v=None,
                   days=lambda s: S.days_for(s, db=db), last=lambda s: S.last_pass(s, db=db))


def test_monday_block_lists_the_four_float_over_names_quiet_never_as_cards():
    """The Monday 12-14 pass over the 12-11 runners with the stored reads. Held names UNDER the cap stay in the card
    path (a minute read is made — they serve `no_bars` here only because the fixture is a SYNTHETIC gap: no minute
    bars for non-YSXT names); the four at or over are quiet `float_over` rows with NO minute read."""
    _out, mon_db, edge, _rows, _ = _pass(D2, et(10, 45, MON), dry=False)
    blk = _mon_block(mon_db)
    tiles = blk.pop("_tiles")
    quiet = {q["symbol"]: q for q in blk["quiet"]}
    assert {s for s, q in quiet.items() if q["why"] == R.FLOAT_OVER_WHY} == FLOAT_OVER_12_11
    for sym, figure in (("ZSQR", "51.7M"), ("SFIX", "110.6M"), ("FISN", "31.9M"), ("AUC", "21.8M")):   # spec §1.3
        assert quiet[sym]["text"].startswith(f"🎓 float {figure} — his under 20.0M (S3)"), quiet[sym]["text"]
    assert not {t["symbol"] for t in tiles} & FLOAT_OVER_12_11                       # NEG: never a card
    loaded = {s for s, _d in edge.minute_calls}
    assert not loaded & FLOAT_OVER_12_11                                              # NEG: no minute read for them
    assert loaded >= HELD_12_11 - FLOAT_OVER_12_11                                   # the under-cap names are read
    assert quiet["CABO"]["why"] == "no_bars"                                         # 4.5M — SYNTHETIC gap only
    assert len(tiles) + len(blk["quiet"]) == 18 and blk["n_held"] == len(HELD_12_11)   # title still counts held names
    assert edge.float_names == [sorted(HELD_12_11, key=[r["symbol"] for r in _rows].index)]   # ONE read, list order
    days = {d["symbol"]: d for d in S.days_for(MON, db=mon_db)}
    for sym in FLOAT_OVER_12_11:
        assert days[sym]["qualifies"] is False and days[sym].get("read") is None and not days[sym].get("ring")
    ok, pas = S.last_pass(MON, db=mon_db)
    assert ok and pas["facts"]["float_over"] == len(FLOAT_OVER_12_11)
    assert not any(str(f).startswith("float:") for f in pas["faults"])                # NEG: no fault on stored reads


def test_shares_out_26_7m_keeps_its_card_and_its_tag():                            # [C3]
    """YSXT's own shape (float 9.4M, shares out 26,705,175): shares outstanding is an UPPER bound on the float, so a
    shares-out figure at or over the cap proves nothing — unknown, the card AND the 🎓 tag stay."""
    ysxt_out = json.loads(CACHE_ROWS.read_text(encoding="utf-8"))["rows"]["YSXT"]["shares_outstanding"]
    assert ysxt_out == 26_705_175 and ysxt_out >= SFR.SF_FLOAT_MAX                    # spec §1.3 (26.7M)
    floats = dict(STORED_FLOATS, CABO={"shares": ysxt_out, "src": "shares_out_yf"})
    _out, db, edge, _rows, _ = _pass(D2, et(10, 45, MON), dry=False, floats=floats)
    cabo = {d["symbol"]: d for d in S.days_for(MON, db=db)}["CABO"]
    assert cabo["qualifies"] is True and cabo.get("why") != R.FLOAT_OVER_WHY
    assert cabo["float"] is None and cabo["float_state"] == R.FLOAT_OK              # unknown — asked again next pass
    assert ("CABO", MON) in edge.minute_calls                                       # still in the card path
    blk = _mon_block(db)
    blk.pop("_tiles")
    assert {q["symbol"]: q["why"] for q in blk["quiet"]}["CABO"] == "no_bars"        # SYNTHETIC gap, never float_over
    golden = json.loads(APLUS_GOLDEN.read_text(encoding="utf-8"))
    out = copy.deepcopy(golden)
    read, _ = _qual(db)
    TG.tag_board(out, MON.isoformat(), GC.PAST_APLUS_SUB, read=read)
    assert "CABO" in {t["symbol"] for t in out["tiles"] if "sf_text" in t}
    rows = [{"symbol": "CABO", "aplus": {"state": "aplus"}}]
    assert TG.tag_watch(rows, MON.isoformat(), read=read) == 1 and "sf_text" in rows[0]
    edge.floats = STORED_FLOATS
    R.run_pass(et(10, 50, MON), db=db, deps=edge.deps())
    assert "CABO" in edge.float_names[-1]                                             # an unknown is asked again
    assert {d["symbol"]: d for d in S.days_for(MON, db=db)}["CABO"]["float"] == STORED_FLOATS["CABO"]["shares"]


def test_NEG_shares_out_over_the_cap_is_never_float_over_even_for_the_four():
    floats = {s: ({"shares": v["shares"], "src": "shares_out_yf"} if s in FLOAT_OVER_12_11 else v)
              for s, v in STORED_FLOATS.items()}
    _out, db, *_ = _pass(D2, et(10, 45, MON), dry=False, floats=floats)
    days = {d["symbol"]: d for d in S.days_for(MON, db=db)}
    assert all(days[s]["qualifies"] is True and days[s]["float"] is None for s in FLOAT_OVER_12_11)


def test_NEG_unknown_floats_keep_every_card_and_tag():
    """A float not on file keeps its card: with every name unknown, SFIX is a card and carries the 🎓 tag."""
    _out, db, edge, _rows, _ = _pass(D2, et(10, 45, MON), dry=False, floats={})
    docs = S.days_for(MON, db=db)
    assert all(d["qualifies"] is True for d in docs if d["symbol"] in HELD_12_11)
    assert len([d for d in docs if d["symbol"] in HELD_12_11]) == len(HELD_12_11)
    assert not any(d.get("why") == R.FLOAT_OVER_WHY for d in docs)
    golden = json.loads(APLUS_GOLDEN.read_text(encoding="utf-8"))
    out = copy.deepcopy(golden)
    read, _ = _qual(db)
    TG.tag_board(out, MON.isoformat(), GC.PAST_APLUS_SUB, read=read)
    assert {t["symbol"] for t in out["tiles"] if "sf_text" in t} == {"CABO", "SFIX"}


def test_float_cross_pins_between_the_pass_the_board_the_words_and_the_reader():
    assert R.FLOAT_OVER_WHY == B.QUIET_WHYS[8] and R.FLOAT_OVER_WHY in W.QUIET_WORDS
    assert R.FLOAT_OK == B.FLOAT_READ
    assert SFF.FLOAT_SRC in FR.FLOAT_SOURCE_WORDS
    cap = SFR.SF_FLOAT_MAX
    grid = (1, 0.5, 41_870, 2_197_626, 9_412_574, cap - 1, cap, cap + 1, float(cap), 45_000_000, 110_555_431, 1e12,
            0, 0.0, -1, -0.5, "9", "x", float("nan"), float("inf"), -float("inf"), True, False, None, [1],
            {"shares": 1})
    for x in grid:
        assert (B.float_read({"float": x, "float_state": R.FLOAT_OK}) is None) == (R._float_ok(x) is None), x
        assert B.float_read({"float": x, "float_state": R.FLOAT_FAULT}) is None, x   # NEG: a fault is no reading
        assert B.float_read({"float": x}) is None, x                                 # NEG: stored before the filter


# ── 5. the crontab lines (REPO only — HIS install) ────────────────────────────────────────────────────────────────
def _sf_lines() -> list:
    return [l for l in CRONTAB.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.lstrip().startswith("#") and "chart_maps.stockfessor" in l]


def test_crontab_three_lines_through_the_gate():
    lines = _sf_lines()
    assert len(lines) == 3
    for l in lines:
        assert "/usr/local/bin/python -m market_hours.gate chart_maps.stockfessor." in l
        assert l.split(None, 5)[4] == "1-5"
    mods = sorted(l.split(None, 5)[5].split()[3] for l in lines)
    assert mods == ["chart_maps.stockfessor.nightly", "chart_maps.stockfessor.nightly", "chart_maps.stockfessor.run"]


def test_crontab_pass_step_equals_the_cadence_and_its_hours_cover_the_window():
    (pass_line,) = [l for l in _sf_lines() if "stockfessor.run" in l]
    minute, hour = pass_line.split()[:2]
    m = re.fullmatch(r"(\d+)-(\d+)/(\d+)", minute)
    assert m and int(m.group(3)) * 60 == SFR.SF_PASS_CADENCE_SEC                      # "/5" × 60 == the cadence
    assert int(m.group(1)) != 1                                                       # NEG: never GG's minute (1-56/5)
    h0, h1 = (int(x) for x in hour.split("-"))
    assert h0 == int(SFR.SF_PASS_OPEN_ET[:2]) and h1 == int(SFR.SF_PASS_CLOSE_ET[:2])
    assert pass_line.rstrip().endswith("chart_maps.stockfessor.run --cron")


def test_crontab_nightly_runs_after_the_list_clock_and_a_morning_catch_up():
    nights = [l.split()[:2] for l in _sf_lines() if "stockfessor.nightly" in l]
    times = sorted((int(h), int(mi)) for mi, h in nights)
    lf = tuple(int(x) for x in SFR.SF_LIST_FROM_ET.split(":"))
    assert times[1] >= lf                                                             # 21:10 ≥ 20:00
    assert times[0] < (int(SFR.SF_PASS_OPEN_ET[:2]) + 1, 0)                           # 04:02 catch-up before the first pass
    assert "THIS FILE IS NOT THE LIVE CRONTAB — installing it is HIS step" in CRONTAB.read_text(encoding="utf-8")


def test_NEG_no_gg_hook_no_push_kind():
    gg_run = (BACKEND / "chart_maps" / "gajjala" / "run.py").read_text(encoding="utf-8")
    assert "stockfessor" not in gg_run                                                # Q12 default: no spawn hook
    subs = (BACKEND / "push" / "subs.py").read_text(encoding="utf-8")
    assert "stockfessor" not in subs                                                  # no push kind exists
    assert SFR.SF_PUSH_MODE == "shadow"
    for mod in ("run", "nightly", "board", "tagging", "store"):
        src = (BACKEND / "chart_maps" / "stockfessor" / f"{mod}.py").read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from push|import push|from notifications|from trading)", src, re.M), mod


# ── 6. the ℹ️ rules panel ─────────────────────────────────────────────────────────────────────────────────────────
def test_rules_info_section_sits_after_luk_and_is_built_from_words():
    keys = RI.SECTION_KEYS
    assert keys.count("stockfessor") == 1
    assert keys.index("stockfessor") == keys.index("luk") + 1 == keys.index("doji_sweep") - 1
    sec = RI.sections()["stockfessor"]
    assert " ".join([sec["emoji"], sec["title"]]) == SFR.SF_TAB_LABEL
    assert " ".join(sec["picks"] + sec["stops"]) == W.rule_text()                    # the ONE rule text, split once
    assert sec["stops"][0].startswith("His exit: ")
    assert sec["alerts"][0] == W.honesty_text()
    assert SFR.SF_TAG_TEXT in sec["alerts"][1] and "label" in sec["alerts"][1]
    assert "UNMEASURED" in sec["note"]
    for cat in ("picks", "stops", "alerts"):
        assert isinstance(sec[cat], list) and sec[cat] and all(isinstance(x, str) and x for x in sec[cat])


def test_NEG_rules_info_section_has_no_b_word_no_win_figure_and_a_raising_words_drops_only_it(monkeypatch):
    sec = RI.sections()["stockfessor"]
    txt = " ".join(sec["picks"] + sec["stops"] + sec["alerts"] + [sec["note"]])
    assert "bounce" not in txt.lower() and "92" not in txt and "BUY" not in txt
    monkeypatch.setattr(W, "rule_text", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    secs = RI.sections()
    assert "stockfessor" not in secs and "luk" in secs and "doji_sweep" in secs
