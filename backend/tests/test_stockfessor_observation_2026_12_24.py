"""🎓 Stock Fessor — the isolated OBSERVATION lane (WP-D, 2026-12-24).

Ajay: "Stock Fessor's missing cron means no coverage, not no edge. Enable only in an isolated observation lane after
calendar fixes; leave execution disabled."

What "observation only" means, pinned here:
  * the --cron pass writes ONLY its own four collections (stockfessor_runners / _days / _pass / _state) — its minute
    reads go through the read-only `run._dry_minutes` (`run._observe_deps`); the base `dt_data.load_intraday` stored
    completed days in the SHARED 1-minute cache during the 🏁 catch-up;
  * it never pushes, orders, seats, or reaches a trading module — those raise here and the pass still completes;
  * the calendar: day 1 of Mon 12-28 is the 12-24 half day, 12-25 is closed, a half-day walk fills by 13:00;
  * the host patch only ADDS lines, and every job line in it is in backend/crontab exactly once.
NEGATIVES marked NEG.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.stockfessor import ledger as SL
from chart_maps.stockfessor import nightly as SFN
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import run as R
from chart_maps.stockfessor import store as S
from daytrading import data as dt_data
from supply_demand import key_levels as KL
from tests.test_stockfessor_run import D2, MON, Calls, _days, _rows, _ysxt_minutes, _ysxt_rows, et
from tests.test_stockfessor_store import FakeDB

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "chart_maps" / "stockfessor"
CRONTAB = BACKEND / "crontab"
PATCH = BACKEND / "tests" / "fixtures" / "stockfessor" / "host_crontab_2026_12_24.patch"   # in the repo, never a scratchpad
FOUR = {"stockfessor_runners", "stockfessor_days", "stockfessor_pass", "stockfessor_state"}
HIS_SENTENCE = ("Stock Fessor's missing cron means no coverage, not no edge. Enable only in an isolated observation "
                "lane after calendar fixes; leave execution disabled.")


@pytest.fixture(autouse=True)
def _switch_on(monkeypatch):
    monkeypatch.delenv(SFR.SF_ENV_SWITCH, raising=False)
    monkeypatch.setattr(SFR, "SF_ENABLED", True)


class SharedCache:
    """Stands in for daytrading.data's SHARED 1-minute cache collection: records every read and write."""
    name = "intraday_1min"

    def __init__(self):
        self.reads, self.writes = [], []

    def find_one(self, q, *a, **k):
        self.reads.append(q)
        return None

    def update_one(self, q, u, upsert=False):
        self.writes.append(q)


class NamedDB(FakeDB):
    """FakeDB that also records the NAME of every collection a write reached."""

    def __init__(self):
        super().__init__()
        self.written: set = set()

    def __getitem__(self, name):
        coll = super().__getitem__(name)
        outer = self

        class _Rec:
            def __getattr__(self, attr):
                fn = getattr(coll, attr)
                if attr in ("update_one", "insert_one", "find_one_and_update", "replace_one", "update_many",
                            "insert_many", "delete_one", "delete_many"):
                    def wrapped(*a, **k):
                        outer.written.add(name)
                        return fn(*a, **k)
                    return wrapped
                return fn
        return _Rec()


def _graded_day_setup(monkeypatch):
    """A triggered 12-11 YSXT row with open walks (the 12-11 pass), then Monday's list (not held, no fetch)."""
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", "2026-12-01")
    db = NamedDB()
    c = Calls(_ysxt_rows())
    R.run_pass(et(10, 15), db=db, deps=c.deps())
    assert not all(w["final"] for w in _days(db)["2026-12-11|YSXT"]["walks"].values())
    c2 = Calls([r for r in _rows("2026-12-11") if r["symbol"] == "NXL"], day1=D2)
    shared = SharedCache()
    monkeypatch.setattr(dt_data, "_get_mongo_coll", lambda: shared)
    full = _ysxt_minutes()
    monkeypatch.setattr(dt_data, "_fetch_massive_minute", lambda sym, a, b, **k: full.copy())
    return db, c2, shared


# ── 1. writes ⊆ the four; the shared minute cache never written ─────────────────────────────────────────────────
def test_cron_branch_uses_the_read_only_minutes(monkeypatch):
    seen = {}

    def fake_run_pass(now, *, db, deps, **k):
        seen["deps"] = deps
        return {"state": "ok"}
    monkeypatch.setattr(R, "run_pass", fake_run_pass)
    assert R.main(["--cron"]) == 0
    assert seen["deps"].minutes is R._dry_minutes
    assert R._observe_deps().minutes is R._dry_minutes


def test_observation_pass_with_a_graded_day_writes_only_its_own(monkeypatch):
    db, c2, shared = _graded_day_setup(monkeypatch)
    deps = R._observe_deps()
    for k in ("clock", "list_for", "build_list", "types", "split_fetch", "daily", "float_for"):
        setattr(deps, k, getattr(c2.deps(), k))
    out = R.run_pass(et(10, 15, MON), db=db, deps=deps)
    assert out["graded"] == 1
    assert all(w["final"] for w in _days(db)["2026-12-11|YSXT"]["walks"].values())
    assert db.written and db.written <= FOUR
    assert shared.writes == []                                                    # never the shared cache
    assert shared.reads                                                           # it did read the cache first


def test_neg_base_deps_leak_into_the_shared_cache(monkeypatch):
    """NEG: the SAME pass on the base commit's --cron deps (`dt_data.load_intraday`) stores the graded day in the
    shared 1-minute cache — the leak `_observe_deps` closes."""
    db, c2, shared = _graded_day_setup(monkeypatch)
    out = R.run_pass(et(10, 15, MON), db=db, deps=c2.deps(minutes=dt_data.load_intraday))
    assert out["graded"] == 1
    assert len(shared.writes) == 1


# ── 2. never a push, an order or a trading module ───────────────────────────────────────────────────────────────
def test_push_and_order_raise_and_the_pass_still_completes(monkeypatch):
    from push import sender
    from trading import entries

    def boom(*a, **k):
        raise AssertionError("observation lane reached push / trading")
    monkeypatch.setattr(sender, "send_to_all", boom)
    if hasattr(sender, "send_to_user"):
        monkeypatch.setattr(sender, "send_to_user", boom)
    monkeypatch.setattr(entries, "enter", boom)
    db = NamedDB()
    c = Calls(_ysxt_rows())
    out = R.run_pass(et(10, 45), db=db, deps=c.deps())
    assert out["state"] == "ok" and out["states"] == {"triggered": 1}
    d = _days(db)["2026-12-11|YSXT"]
    assert d["ring"]["key"].startswith("SHADOW:")                                 # the shadow ring, never sent
    assert db.written <= FOUR


def test_source_scan_no_push_or_trading_anywhere():
    for f in (BACKEND / "trading").rglob("*.py"):
        assert "stockfessor" not in f.read_text(encoding="utf-8"), f
    assert "stockfessor" not in (BACKEND / "push" / "subs.py").read_text(encoding="utf-8")
    bad = re.compile(r"^\s*(from|import)\s+(push|trading)(\.|\s|$)", re.M)
    for f in PKG.glob("*.py"):
        assert not bad.search(f.read_text(encoding="utf-8")), f


def test_push_mode_is_shadow():
    assert SFR.SF_PUSH_MODE == "shadow"


def test_neg_switch_off_cron_reads_nothing(monkeypatch):
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "0")
    monkeypatch.setattr(R, "run_pass", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")))
    assert R.main(["--cron"]) == 0


# ── 3. the calendar ───────────────────────────────────────────────────────────────────────────────────────────
def test_monday_1228_reads_day1_the_half_day():
    from chart_maps.gajjala import tab as GT
    now = datetime(2026, 12, 28, 10, 0, tzinfo=ET)
    session, _today, _ = GT.session_for(now)
    assert session == date(2026, 12, 28)
    assert KL.prev_market_day(session) == date(2026, 12, 24)


def test_neg_christmas_is_closed():
    c = Calls(_ysxt_rows())
    db = NamedDB()
    assert R.run_pass(datetime(2026, 12, 25, 10, 0, tzinfo=ET), db=db, deps=c.deps()) == {"state": "closed"}
    assert db.written == set() and c.n["list_for"] == 0


def _m(d, hm, o, h=None, lo=None, c=None):
    hh, mm = (int(x) for x in hm.split(":"))
    t = datetime(d.year, d.month, d.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)
    return (t, o, o if h is None else h, o if lo is None else lo, o if c is None else c)


def test_half_day_1127_fills_end_by_1300():
    d = date(2026, 11, 27)
    bars = [_m(d, "10:00", 10.0), _m(d, "10:20", 10.1, c=10.15), _m(d, "12:58", 10.2), _m(d, "12:59", 10.3, c=10.35),
            _m(d, "13:00", 15.0, h=16.0), _m(d, "14:00", 16.0)]
    for rule in SFR.SF_EXIT_RULES:
        w = SL.walk(10.0, _m(d, "10:00", 1.0)[0], bars, d, rule)
        for leg in w["legs"]:
            assert datetime.fromisoformat(leg["t"]).astimezone(ET).strftime("%H:%M") < "13:00", (rule, leg)
        assert w["best_pct"] is None or w["best_pct"] < 50                        # NEG: the 13:00 / 14:00 prints never count
        if w["through_t"]:
            assert datetime.fromisoformat(w["through_t"]).astimezone(ET).strftime("%H:%M") < "13:00"


def test_nightly_friday_evening_builds_friday_and_monday_catch_up_too():
    assert SFN.day_for(datetime(2026, 12, 18, 21, 10, tzinfo=ET)) == date(2026, 12, 18)
    assert SFN.day_for(datetime(2026, 12, 21, 4, 2, tzinfo=ET)) == date(2026, 12, 18)
    assert SFN.day_for(datetime(2026, 12, 28, 4, 2, tzinfo=ET)) == date(2026, 12, 24)    # the half day's list
    assert SFN.day_for(datetime(2026, 12, 24, 21, 10, tzinfo=ET)) == date(2026, 12, 24)


@pytest.mark.parametrize("ymd", [(2026, 7, 14), (2026, 12, 22)])
def test_2110_line_is_past_the_list_clock_in_edt_and_est(ymd):
    hh, mm = (int(x) for x in SFR.SF_LIST_FROM_ET.split(":"))
    assert (21, 10) > (hh, mm)
    t = datetime(*ymd, 21, 10, tzinfo=ET)
    assert SFN.day_for(t.astimezone(timezone.utc)) == date(*ymd)


# ── 4. the crontab + the host patch ────────────────────────────────────────────────────────────────────────────
SF_LINES = (
    "10     21    *    *    1-5  /usr/local/bin/python -m market_hours.gate chart_maps.stockfessor.nightly",
    "2      4     *    *    1-5  /usr/local/bin/python -m market_hours.gate chart_maps.stockfessor.nightly",
    "3-58/5 4-16  *    *    1-5  /usr/local/bin/python -m market_hours.gate chart_maps.stockfessor.run --cron",
)
EARLY = "45     12    *    *    1-5  /usr/local/bin/python -m market_hours.reminder close-early"


def _jobs(text: str) -> list:
    return [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def test_repo_crontab_three_lines_byte_identical_and_close_early():
    jobs = _jobs(CRONTAB.read_text(encoding="utf-8"))
    for ln in SF_LINES:
        assert jobs.count(ln) == 1
    assert jobs.count(EARLY) == 1
    i_close = jobs.index("45     15    *    *    1-5  /usr/local/bin/python -m market_hours.reminder close")
    assert jobs[i_close + 1] == EARLY
    src = CRONTAB.read_text(encoding="utf-8")
    flat = " ".join(x.lstrip("# ").strip() for x in src.splitlines() if x.startswith("#"))
    assert HIS_SENTENCE in flat


def test_host_patch_fixture_is_in_the_repo():
    """NEG: the patch is a repo fixture — no skip, no path outside the worktree."""
    assert PATCH.is_file()
    assert BACKEND in PATCH.resolve().parents
    assert "scratchpad" not in str(PATCH) and "/tmp/" not in str(PATCH)


def test_host_patch_only_adds_and_every_job_is_in_the_repo_once():
    text = PATCH.read_text(encoding="utf-8")
    body = [ln for ln in text.splitlines() if not ln.startswith(("---", "+++"))]
    assert not [ln for ln in body if ln.startswith("-")]                          # NEG: removes nothing
    added = [ln[1:] for ln in body if ln.startswith("+")]
    added_jobs = _jobs("\n".join(added))
    assert set(added_jobs) == set(SF_LINES) | {EARLY}
    repo_jobs = _jobs(CRONTAB.read_text(encoding="utf-8"))
    for ln in added_jobs:
        assert repo_jobs.count(ln) == 1
    assert text.count("\n@@ ") + text.startswith("@@ ") == 2                       # close-early is its own hunk
