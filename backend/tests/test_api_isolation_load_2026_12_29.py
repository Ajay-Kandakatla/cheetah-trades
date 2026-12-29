"""scripts/api_isolation_load.py (spec api-isolation WP-C, 2026-12-29): the plan, the refusals, the counters, the tables,
and two small real cells. No container, no network. The two cells run in a process of their own because the harness
replaces module functions (Mongo client, providers, broker) and never puts them back.
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from scripts import api_isolation_load as L  # noqa: E402

ET = ZoneInfo("America/New_York")
SCRIPT = BACKEND / "scripts" / "api_isolation_load.py"
TUESDAY_NOON = datetime(2026, 12, 29, 12, 0, tzinfo=ET)
TUESDAY_EVENING = datetime(2026, 12, 29, 17, 0, tzinfo=ET)


# ── the plan and the exact command ──────────────────────────────────────────────────────────────────────────────────
def test_plan_core_is_the_specs_45_cells():
    p = L.plan_core()
    assert len(p) == len(set(p)) == 45 == len({L.cell_id(*c) for c in p})
    real250 = [c for c in p if c[2] == "real" and c[3] == 250]
    assert len(real250) == 27 and {c[0] for c in real250} == {"before", "switch", "after"}
    assert {c[1] for c in real250} == {"none", "cron", "mixed"}
    fast = [c for c in p if c[3] in (750, 2831)]
    assert len(fast) == 12 and {c[1] for c in fast} == {"mixed"} and {c[0] for c in fast} == {"before", "after"}
    stubs = [c for c in p if c[2] != "real"]
    assert len(stubs) == 6 and {(c[1], c[3]) for c in stubs} == {("cron", 250)}
    assert {c[2] for c in stubs} == {"sleep", "cpu", "mongo"}
    assert L.STUB_SEC["sleep"] == 38.3 and L.STUB_SEC["cpu"] == 16.1


def test_docker_arguments_are_exact():
    assert L.docker_args("/w1", ("switch", "cron", "real", 250, 2), 60.0) == [
        "docker", "run", "--rm", "--name", "api-iso-load", "--network", "none", "--cpus", "4", "--memory", "3g",
        "-e", "HOME=/tmp/h",
        "-v", "/w1/after/backend:/arm:ro", "-v", "/w1/load.py:/h/load.py:ro", "-v", "/w1/out:/out",
        "cheetah-api:latest", "sh", "-c",
        "mkdir -p /tmp/h /w && cp -a /app/. /w/ && cp -a /arm/. /w/ && cd /w && "
        "python /h/load.py cell --arm switch --load cron --body real --rate 250 --run 2 --secs 60"]
    assert "/w1/before/backend:/arm:ro" in L.docker_args("/w1", ("before", "none", "real", 250, 1), 60.0)


def test_requests_are_the_crontabs_and_the_limits_are_curls():
    tab = (BACKEND / "crontab").read_text()
    cron = {r["route"]: r for r in L.requests_for("cron", 60.0) if r["kind"] == "cron"}
    for r in cron.values():
        limits = {int(m) for m in re.findall(r"curl -sS -m (\d+) [^\n]*" + re.escape("http://api:8000" + r["path"] + "'"), tab)}
        assert limits == {int(r["limit"])}, r["path"]
    assert [r["at"] for r in L.requests_for("cron", 60.0)] == [5, 5, 7, 7, 35, 35, 37, 37]
    one = [r for r in L.requests_for("mixed", 60.0) if r["at"] < 10]
    scans = [r["path"] for r in one if r["kind"] == "scan"]
    sorts = [r["path"] for r in one if r["kind"] == "sort"]
    assert len(scans) == 3 and len(set(scans)) == 1 and len(sorts) == len(set(sorts)) == 5
    from rotation import hottest as H
    assert {re.search(r"sort=(\w+)", p).group(1) for p in sorts} <= set(H.SORT_KEYS)
    assert L.requests_for("none", 60.0) == []


# ── drive refuses ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def work(tmp_path):
    for arm in ("before", "after"):
        (tmp_path / arm / "backend" / "market_hours").mkdir(parents=True)
        (tmp_path / arm / "backend" / "main.py").write_text("")
        (tmp_path / arm / "backend" / "market_hours" / "reminder.py").write_text(
            (BACKEND / "market_hours" / "reminder.py").read_text())
    (tmp_path / "load.py").write_text("")
    return tmp_path


class Docker:
    """Stands in for subprocess.run: writes a result file for each cell unless told not to."""

    def __init__(self, work, code=0, write=True):
        self.work, self.code, self.write, self.cells = work, code, write, []

    def __call__(self, args, **kw):
        a = args[-1].split()
        cid = L.cell_id(*(a[a.index(f"--{k}") + 1] for k in ("arm", "load", "body", "rate", "run")))
        self.cells.append(cid)
        if self.write:
            (self.work / "out" / f"{cid}.json").write_text("{}")
        return SimpleNamespace(returncode=self.code)


def idle():
    return False


@pytest.mark.parametrize("when,refused", [
    (TUESDAY_NOON, True), (datetime(2026, 12, 29, 9, 30, tzinfo=ET), True),
    (datetime(2026, 12, 29, 15, 59, tzinfo=ET), True), (datetime(2026, 12, 29, 16, 0, tzinfo=ET), False),
    (datetime(2026, 12, 29, 9, 25, tzinfo=ET), True),                       # a cell would still run at the open
    (datetime(2026, 12, 29, 8, 0, tzinfo=ET), False),
    (datetime(2026, 12, 25, 12, 0, tzinfo=ET), False),                      # Christmas
    (datetime(2026, 12, 27, 12, 0, tzinfo=ET), False),                      # Sunday
    (datetime(2026, 12, 29, 17, 0, tzinfo=ZoneInfo("UTC")), True),          # noon in New York
])
def test_drive_refuses_market_hours(work, when, refused):
    assert bool(L.refusal(str(work), when, idle)) is refused


def test_NEG_an_unreadable_calendar_makes_every_weekday_a_trading_day(work):
    (work / "before" / "backend" / "market_hours" / "reminder.py").write_text("raise RuntimeError")
    assert L.refusal(str(work), datetime(2026, 12, 25, 12, 0, tzinfo=ET), idle)


def test_NEG_a_refused_drive_starts_nothing(work, capsys):
    d = Docker(work)
    assert L.drive(str(work), "core", 60, 1, now=lambda: TUESDAY_NOON, run=d, busy=idle) == 2
    assert L.drive(str(work), "core", 60, 1, now=lambda: TUESDAY_EVENING, run=d, busy=lambda: True) == 2
    (work / "after" / "backend" / "main.py").unlink()
    assert L.drive(str(work), "core", 60, 1, now=lambda: TUESDAY_EVENING, run=d, busy=idle) == 2
    assert d.cells == []
    out = capsys.readouterr().out
    assert "09:30-16:00 ET" in out and "api-iso-load exists already" in out and "after/backend/main.py is missing" in out


def test_NEG_a_second_drive_in_the_same_folder_is_refused(work, capsys):
    inner = []

    def run(args, **kw):
        if not inner:
            inner.append(L.drive(str(work), "core", 60, 1, now=lambda: TUESDAY_EVENING, run=Docker(work), busy=idle))
        return SimpleNamespace(returncode=1)
    L.drive(str(work), "core", 60, 1, only=["after.cron.real.250.r1"], now=lambda: TUESDAY_EVENING, run=run, busy=idle)
    assert inner == [2] and "another drive is running" in capsys.readouterr().out


def test_drive_runs_every_cell_once_shuffled_and_resumes(work):
    d = Docker(work)
    assert L.drive(str(work), "core", 60, 1, now=lambda: TUESDAY_EVENING, run=d, busy=idle) == 0
    plan = [L.cell_id(*c) for c in L.plan_core()]
    assert sorted(d.cells) == sorted(plan) and d.cells != plan
    (work / "out" / f"{plan[3]}.json").unlink()
    again = Docker(work)
    assert L.drive(str(work), "core", 60, 1, now=lambda: TUESDAY_EVENING, run=again, busy=idle) == 0
    assert again.cells == [plan[3]]


def test_NEG_drive_stops_when_the_open_comes_near(work):
    d, t = Docker(work), [datetime(2026, 12, 29, 8, 0, tzinfo=ET)]

    def now():
        t[0] += timedelta(minutes=20)
        return t[0]
    assert L.drive(str(work), "core", 60, 1, now=now, run=d, busy=idle) == 2
    assert 1 <= len(d.cells) <= 3


def test_NEG_a_cell_without_a_result_file_is_a_failure(work, capsys):
    cid = "after.cron.real.250.r1"
    for d in (Docker(work, code=0, write=False), Docker(work, code=1, write=False)):
        assert L.drive(str(work), "core", 60, 1, only=[cid], now=lambda: TUESDAY_EVENING, run=d, busy=idle) == 1
    assert capsys.readouterr().out.count("FAILED") == 2
    assert L.drive(str(work), "core", 60, 1, only=["nope"], now=lambda: TUESDAY_EVENING, run=d, busy=idle) == 2


def test_dry_run_prints_the_commands_and_starts_nothing(work, capsys):
    d = Docker(work)
    assert L.drive(str(work), "core", 60, 1, dry=True, now=lambda: TUESDAY_NOON, run=d, busy=idle) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 45 and all("--network none" in ln for ln in out) and d.cells == []


def test_NEG_a_cell_refuses_to_run_outside_a_no_network_container(tmp_path):
    """On this Mac there is no /proc/net/route at all; in a normal container there is a route out."""
    p = subprocess.run([sys.executable, str(SCRIPT), "cell", "--arm", "after", "--load", "none", "--body", "real",
                        "--rate", "1", "--run", "1"], capture_output=True, text=True, cwd=str(tmp_path))
    assert p.returncode == 2 and "refused" in p.stdout and "--network none" in p.stdout


# ── the counters ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_stall_counts_every_tick_it_hid():
    assert L.fill_stall(3.0, 10.0) == [3.0]
    got = L.fill_stall(12000.0, 10.0)
    assert len(got) == 1200 and got[0] == 12000.0 and min(got) == 10.0


def test_print_ids_missing_and_duplicated():
    assert L.id_counts(1, 5, [1, 2, 3, 4, 5]) == {"sent": 5, "handled": 5, "missing": 0, "duplicated": 0}
    assert L.id_counts(1, 5, [0, 1, 2, 2, 2, 5, 9]) == {"sent": 5, "handled": 3, "missing": 2, "duplicated": 2}
    assert L.quad([], lambda v, q: 0) is None                               # nothing measured is not 0


@pytest.fixture
def hub():
    import live_hub
    live_hub.reset()
    yield live_hub
    live_hub.reset()


def _drive_clock(hub, book, start, offsets):
    for s in offsets:
        now = start + timedelta(seconds=s)
        if hub._bar_clock(now):
            book.on_bar_close(now)
    return book.counts(start, start + timedelta(seconds=offsets[-1]))


def test_hooks_through_the_real_bar_clock(hub, monkeypatch):
    from chart_maps.gajjala import constants as GC
    monkeypatch.setattr(GC, "PASS_CADENCE_SEC", 10)
    start = datetime(2026, 12, 29, 13, 0, 3, tzinfo=ET)
    good = _drive_clock(hub, L.HookBook(10, hub.BAR_CLOSE_OFFSET_SEC), start, range(0, 61))
    assert (good["expected"], good["handed"], good["missing"], good["duplicated"]) == (6, 6, 0, 0)
    hub.reset()                                                             # the loop stands still from 5 s to 40 s
    froze = _drive_clock(hub, L.HookBook(10, hub.BAR_CLOSE_OFFSET_SEC), start, list(range(0, 6)) + list(range(40, 61)))
    assert froze["expected"] == 6 and froze["missing"] >= 3 and froze["duplicated"] == 0
    assert froze["handed"] + froze["missing"] == froze["expected"]


def test_NEG_a_hook_fired_twice_is_counted():
    b = L.HookBook(10, 30)
    start = datetime(2026, 12, 29, 13, 0, 3, tzinfo=ET)
    for s in (7, 8, 17, 27):                                                # 13:00:10 twice, 13:00:20, 13:00:30
        b.on_bar_close(start + timedelta(seconds=s))
    assert b.counts(start, start + timedelta(seconds=28)) == {
        "expected": 3, "handed": 3, "missing": 0, "duplicated": 1, "late_max_s": 1.0}


def test_NEG_a_planted_order_is_counted_and_never_reaches_the_broker():
    from trading import broker_alpaca, broker_sim
    before = {m: dict(vars(m)) for m in (broker_alpaca, broker_sim)}
    g = L.OrderGuard().install([broker_alpaca, broker_sim])
    try:
        with pytest.raises(RuntimeError, match="refused"):
            broker_alpaca.submit_stop("X", 1, 1.0)
        for mod in (broker_alpaca, broker_sim):
            for name in L.ORDER_FUNCS:
                if hasattr(mod, name):
                    with pytest.raises(RuntimeError, match="refused"):
                        getattr(mod, name)()
        assert broker_sim.mode() == "sim"                                   # anything else still works, and is seen
        assert len(g.orders) == 1 + 7 + 5 and g.orders[0].startswith("broker_alpaca.submit_stop from ")
        assert g.paths[("broker_sim.mode", __name__)] == 1
    finally:
        g.uninstall()
    assert {m: dict(vars(m)) for m in before} == before
    assert {n for n in L.ORDER_FUNCS if hasattr(broker_alpaca, n)} == set(L.ORDER_FUNCS)


def test_NEG_nothing_leaves_this_process(tmp_path):
    code = """
import os, socket, sys
sys.path.insert(0, %r)
import api_isolation_load as L
os.environ.update(ALPACA_KEY_ID="real", FINNHUB_API_KEY="real", MONGO_URL="mongodb://mongo:27017", API_SCAN_OFFLOAD="x")
L.clean_env(os.environ, "switch")
assert "ALPACA_KEY_ID" not in os.environ and "FINNHUB_API_KEY" not in os.environ
assert os.environ["MONGO_URL"] == "mongodb://127.0.0.1:1" and "API_SCAN_OFFLOAD" not in os.environ
L.clean_env(os.environ, "after"); assert os.environ["API_SCAN_OFFLOAD"] == "thread"
g = L.NetGuard().install()
for addr in (("127.0.0.1", 8000), ("127.0.0.1", 27017), ("10.0.0.1", 443)):
    try:
        socket.socket().connect(addr)
    except OSError as e:
        assert "blocked" in str(e), e
    else:
        raise SystemExit("connected")
try:
    socket.getaddrinfo("api.massive.com", 443)
except socket.gaierror:
    pass
else:
    raise SystemExit("resolved")
print(sum(g.blocked.values()))
""" % str(SCRIPT.parent)
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=str(tmp_path))
    assert (p.returncode, p.stdout.strip()) == (0, "4"), p.stderr


def test_the_fake_mongo_filters_and_never_guesses():
    db = L.FakeDB()
    db["x"].load("symbol", [{"symbol": "A", "n": 1, "last": {"k": "z"}}, {"symbol": "B", "n": 2}])
    names = lambda q: [d["symbol"] for d in db["x"].find(q)]                # noqa: E731
    assert names({"symbol": {"$in": ["B", "C"]}}) == ["B"] and names({"last.k": "z"}) == ["A"]
    assert names({"n": {"$gte": 2}}) == ["B"] and names(None) == ["A", "B"]
    assert names({"n": {"$regex": "1"}}) == []                              # an operator it does not know matches nothing
    assert db.reads["x"] == 5 and db["x"].insert_one({}) and db.writes["x"] == 1


def test_the_stubs_burn_what_they_say():
    c, t = time.thread_time(), time.perf_counter()
    assert L.stub_scan("sleep", 0.3)()["rows"]
    assert time.perf_counter() - t >= 0.3 and time.thread_time() - c < 0.1
    c = time.thread_time()
    L.stub_scan("cpu", 0.2)()
    assert time.thread_time() - c >= 0.2


def test_main_has_the_names_the_container_run_uses():
    """The host's Python 3.9 cannot import main.py, so its names are read from the source."""
    names = set()
    for n in ast.parse((BACKEND / "main.py").read_text()).body:
        for t in n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) else []:
            names.add(getattr(t, "id", None))
    assert {"app", "cache", "tracked_symbols", "_ws_subscribe_queue", "_ws_q_subscribe_queue"} <= names


# ── the tables ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _result(arm, load, body, rate, run, **over):
    slow = arm != "after" and load != "none"
    q = lambda m: {"n": 9, "p50": 1.0 * run, "p95": 2.0, "p99": 3.0, "max": m}                    # noqa: E731
    r = {"id": L.cell_id(arm, load, body, rate, run), "arm": arm, "load": load, "build": "b-" + arm, "window_s": 60.0,
         "loop_ms": q(12113.0 if slow else 264.0), "print_ms": q(5.0), "health_ms": q(6.0),
         "answers": {"R1": {"n": 4, "median_s": 8.5, "status": {"200": 4}}} if load != "none" else {},
         "records": {k: 2 if load != "none" else 0 for k in ("hot_pullback_runs", "premarket_entry_runs")},
         "scan_s": {"R1": 8.2}, "scans": {"total": 4, "per_min": 4.0}, "cpu_s": 11.0, "peak_mb": 543.0, "threads": 9,
         "provider": {"calls": 4, "chunks": 24}, "lanes": {} if arm == "before" else {"shared": 0},
         "hooks": {"expected": 6, "handed": 4 if slow else 6, "missing": 2 if slow else 0, "duplicated": 0},
         "prints": {"sent": 15000, "handled": 15000, "missing": 0, "duplicated": 0},
         "hub_prints": {"sent": 2500, "handled": 2500, "missing": 0, "duplicated": 0}, "reconnects": 0, "orders": [],
         "broker_paths": [["broker.mode", "live_hub", 60]], "late_max_s": 5.0, "bodies": {"R1 forced": [200, "j", 9, "x"]}}
    r.update(over)
    return r


def _write(folder, results):
    folder.mkdir(exist_ok=True)
    for r in results:
        (folder / f"{r['id']}.json").write_text(json.dumps(r))
    return L.load_results(str(folder))


def _states(res):
    return {n: s for n, s, _ in L.verdict(res, L.plan_core())}


def test_table_on_canned_results(tmp_path):
    res = _write(tmp_path / "out", [_result(*c) for c in L.plan_core()])
    text = L.render(res)
    head = text.split("\n\n")
    assert head[0] == "### cron · real scan · 250 prints/s" and "### mixed · real scan · 250 prints/s" in head[2]
    assert "| | before 51c9ca54 | switch (off) | after (`thread`) |" in head[1]
    assert "| Loop lag ms p50 / p95 / p99 / max | 2 [1-3] / 2 [2-2] / 3 [3-3] / 12,113 [12,113-12,113] |" in head[1]
    assert "| 6 [6-6] / 4 [4-4] / 2 [2-2] / 0 [0-0] |" in head[1]           # before: 2 of 6 hooks lost
    assert set(_states(res).values()) == {"PASS"} and "NOT RUN" not in text
    assert "loses bar hooks in every cron cell" in text and "behaves like `before`" in text and "45 of 45 cells" in text


def test_NEG_a_missing_cell_prints_NOT_RUN_never_zero(tmp_path):
    text = L.render({})
    rows = [ln for ln in text.splitlines() if ln.startswith("| ") and "prints/s" not in ln and ln.count("|") > 3]
    body = [ln for ln in rows if not ln.startswith("| |")]
    assert body and all("NOT RUN" in ln for ln in body) and "PASS" not in text
    tables = [ln for ln in body if "**" not in ln]
    assert len(tables) == len(L.TABLE_ROWS) * 8                             # eight tables, every value cell the same
    assert {c.strip() for ln in tables for c in ln.split("|")[2:-1]} == {"NOT RUN"}
    cells = L.plan_core()
    two = _write(tmp_path / "out", [_result(*c) for c in cells if not (c[0] == "after" and c[4] == 3)])
    t = L.render(two)
    assert "(2 of 3 runs)" in t and set(_states(two).values()) == {"NOT RUN"}
    (tmp_path / "out" / "junk.json").write_text("{")
    assert L.load_results(str(tmp_path / "out")).keys() == two.keys()


@pytest.mark.parametrize("check,over", [
    ("Answers", {"answers": {"R1": {"n": 4, "median_s": 8.5, "status": {"200": 3, "503": 1}}}}),
    ("Answers", {"answers": {"R1": {"n": 4, "median_s": 8.5, "status": {"200": 4}},
                             "R3": {"n": 5, "median_s": None, "status": {"0": 5}}}}),
    ("Answers", {"answers": {}}),
    ("Records", {"records": {"hot_pullback_runs": 0, "premarket_entry_runs": 2}}),
    ("Records", {"records": {"hot_pullback_runs": 2, "premarket_entry_runs": 0}}),
    ("Records", {"records": {}}),
    ("Bar hooks", {"hooks": {"expected": 6, "handed": 6, "missing": 0, "duplicated": 1}}),
    ("Bar hooks", {"hooks": {"expected": 6, "handed": 5, "missing": 1, "duplicated": 0}}),
    ("Bar hooks", {"hooks": {"expected": 0, "handed": 0, "missing": 0, "duplicated": 0}}),
    ("Prints", {"prints": {"sent": 9, "handled": 8, "missing": 1, "duplicated": 0}}),
    ("Prints", {"hub_prints": {"sent": 9, "handled": 9, "missing": 0, "duplicated": 2}}),
    ("Prints", {"reconnects": 1}),
    ("Bodies", {"bodies": {"R1 forced": [200, "j", 9, "y"]}}),
    ("Bodies", {"bodies": {}}),
    ("Provider", {"provider": {"calls": 4, "chunks": 25}}),
    ("Provider", {"scans": {"total": 5, "per_min": 5.0}}),
    ("Order calls", {"orders": ["broker_alpaca.submit_stop from x"]}),
    ("Broker paths", {"broker_paths": [["broker_alpaca.positions", "api_offload", 1]]}),
    ("Longest loop stall", {"loop_ms": {"p50": 1, "p95": 1, "p99": 1, "max": 5000.0}}),
])
def test_NEG_one_bad_after_cell_fails_its_check_and_no_other(tmp_path, check, over):
    bad = ("after", "mixed", "real", 750, 2)
    res = _write(tmp_path / "out", [_result(*c, **(over if c == bad else {})) for c in L.plan_core()])
    failed = [n for n, s in _states(res).items() if s == "FAIL"]
    assert len(failed) == 1 and failed[0].startswith(check)


def test_NEG_an_after_arm_that_served_nothing_fails(tmp_path):
    """Every answer a 503, no scan, no record: the best lag of all, and nothing done."""
    nothing = {"answers": {r: {"n": 4, "median_s": None, "status": {"503": 4}} for r in ("R1", "R2", "R3")},
               "scans": {"total": 0, "per_min": 0.0}, "provider": {"calls": 0, "chunks": 0},
               "records": {"hot_pullback_runs": 0, "premarket_entry_runs": 0}}
    res = _write(tmp_path / "out", [_result(*c, **(nothing if c[0] == "after" and c[1] != "none" else {}))
                                    for c in L.plan_core()])
    failed = {n: d for n, s, d in L.verdict(res, L.plan_core()) if s == "FAIL"}
    assert [n.split()[0] for n in failed] == ["Answers", "Records:"]
    assert [d.split(":")[0] for d in failed.values()] == ["15 cell(s)", "30 cell(s)"]     # 15 loaded cells, two boards each
    assert "R1 4 of 4 not 200" in L.render(res)


def test_fewer_records_than_before_is_not_a_failure_and_no_records_in_before_is_no_pass(tmp_path):
    shared = {"records": {"hot_pullback_runs": 1, "premarket_entry_runs": 1}}
    res = _write(tmp_path / "a", [_result(*c, **(shared if c[0] == "after" and c[1] != "none" else {})) for c in L.plan_core()])
    assert set(_states(res).values()) == {"PASS"} and "| Records stored, hot-pullback / premarket |" in L.render(res)
    zero = {"records": {"hot_pullback_runs": 0, "premarket_entry_runs": 0}}
    res = _write(tmp_path / "b", [_result(*c, **(zero if c[0] == "before" else {})) for c in L.plan_core()])
    assert {s for n, s in _states(res).items() if n.startswith("Records")} == {"NOT RUN"}


def test_NEG_a_before_arm_that_loses_nothing_proves_nothing(tmp_path):
    fine = {"hooks": {"expected": 6, "handed": 6, "missing": 0, "duplicated": 0}}
    res = _write(tmp_path / "out", [_result(*c, **(fine if c[0] == "before" else {})) for c in L.plan_core()])
    text = L.render(res)
    assert "this run proves nothing" in text and "Switch off: FAIL" in text
    mixed = _write(tmp_path / "mix", [_result(*c, **({"build": "old"} if c[4] == 2 else {})) for c in L.plan_core()])
    assert L.render(mixed).count("WARNING: arm") == 3


# ── two small real cells: the real consumer, hub, bar clock, routes and lanes ───────────────────────────────────────
STUB = 2.6


def _tiny(arm, home, **over):
    """A sleeping scan of STUB seconds, a boundary every second, the hub polling ten times a second."""
    cfg = dict(arm=arm, app="mini", n=12, members=12, body_n=12, secs=4.0, bursts=(0.5,), cadence=1, poll=0.1,
               warm_sec=0.3, rate=100, body="sleep", stub_sec=STUB, **over)
    code = ("import json, os, sys; sys.path.insert(0, 'scripts'); import api_isolation_load as L; "
            f"print('RESULT' + json.dumps(L.run_cell(L.Cfg(**{cfg!r})))); sys.stdout.flush(); os._exit(0)")
    env = dict(os.environ, HOME=str(home), PYTHONDONTWRITEBYTECODE="1")
    return subprocess.Popen([sys.executable, "-W", "ignore", "-c", code], cwd=str(BACKEND), env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def _finish(p, limit):
    try:
        return p.communicate(timeout=limit)[0]
    finally:
        p.kill()                                                            # never leave one behind


@pytest.fixture(scope="module")
def cells(tmp_path_factory):
    out = {}
    for arm, p in [(a, _tiny(a, tmp_path_factory.mktemp(a))) for a in ("switch", "after")]:
        text = _finish(p, 180)
        line = [ln for ln in text.splitlines() if ln.startswith("RESULT")]
        assert p.returncode == 0 and line, text[-3000:]
        out[arm] = json.loads(line[0][6:])
    return out


def test_inline_the_scan_freezes_the_loop_and_loses_real_hooks(cells):
    r = cells["switch"]
    assert r["offload"] == "inline" and r["loop_ms"]["max"] >= STUB * 1000 - 100
    assert r["hooks"]["expected"] >= 3 and r["hooks"]["missing"] >= 1 and r["hooks"]["duplicated"] == 0
    assert r["health_ms"]["max"] >= 2000 and r["print_ms"]["max"] >= 2000


def test_in_a_thread_the_same_requests_lose_nothing(cells):
    r = cells["after"]
    assert r["offload"] == "thread" and r["loop_ms"]["max"] < STUB * 1000 / 2
    assert r["hooks"]["expected"] >= 3 and r["hooks"]["handed"] == r["hooks"]["expected"]
    assert r["hooks"]["missing"] == r["hooks"]["duplicated"] == 0


def test_both_cells_did_the_same_work_and_touched_nothing_outside(cells):
    a, b = cells["after"], cells["switch"]
    for r in (a, b):
        assert r["prints"]["sent"] >= 390 and r["prints"]["missing"] == r["prints"]["duplicated"] == 0
        assert r["hub_prints"]["sent"] > 0 and r["hub_prints"]["missing"] == r["hub_prints"]["duplicated"] == 0
        assert r["orders"] == [] and r["blocked"] == {} and r["provider_other"] == {} and r["reconnects"] == 0
        assert {x: v["status"] for x, v in r["answers"].items()} == {"R1": {"200": 2}, "R2": {"200": 2}}
        assert r["scans"]["R1"] == 1 and r["records"]["hot_pullback_runs"] == 1
        assert [v[0] for v in r["bodies"].values()] == [200, 200, 200, 200, 404, 200, 200]
        assert r["window_s"] >= 4.0 and r["cpu_s"] > 0 and r["peak_mb"] > 0 and r["threads"] > 0
    assert a["bodies"] == b["bodies"]
    assert a["provider"]["chunks"] <= b["provider"]["chunks"] and a["scans"]["total"] <= b["scans"]["total"]
    assert [p[:2] for p in a["broker_paths"]] == [p[:2] for p in b["broker_paths"]]


def test_NEG_the_wrong_build_for_an_arm_stops_the_cell(tmp_path):
    p = _tiny("before", tmp_path)                                           # this tree has api_offload.py
    text = _finish(p, 180)
    assert p.returncode != 0 and "wrong build" in text and "RESULT" not in text
