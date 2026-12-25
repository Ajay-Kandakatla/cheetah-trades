"""Research context refix 2026-12-24 (evening): local grouped-daily bars before any fetch, one signal definition, the
halt leak, the script path, and the two missing tests (last-line edit, open bar at the fill).

Ajay 2026-12-24: "use existing grouped daily bars before approving 7,650+ historical calls".
SYNTHETIC files only, under tmp_path. No fetch, no Mongo, no key."""
from __future__ import annotations

import gzip
import inspect
import io
import json
import os
import socket
import subprocess
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from research_context import bar_sources as BS
from research_context import constants as RC
from research_context import sessions as SS
from research_context import snapshot as SN
from research_context import sources as SRC
from research_context import store as ST
from scripts import gajjala_study as GST
from scripts import research_context_study as S

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
BACKEND = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 24)
AFTER_CLOSE = datetime(2026, 12, 24, 15, 0, tzinfo=ET)


# ── synthetic grouped-daily folders ────────────────────────────────────────────────────────────────────────────────
def _bar(sym, d):
    return [10.0, 10.5, 9.5, 10.0, 1000.0 + d.toordinal() % 7 + len(sym)]


def _stamp(p: Path, d: date, *, final=True):
    """mtime = a later ET day (final) or the same ET day at 22:00 (not final)."""
    t = datetime.combine(d + timedelta(days=1), time(12, 0), tzinfo=ET) if final else \
        datetime.combine(d, time(22, 0), tzinfo=ET)
    os.utime(p, (t.timestamp(), t.timestamp()))


def make_source(root: Path, layout: str, days, syms, *, sub=None, declare=True, final=True, rows=None,
                name=None) -> BS.GroupedSource:
    root.mkdir(parents=True, exist_ok=True)
    src = BS.GroupedSource(name or root.name, layout, root, sub)
    src.folder.mkdir(parents=True, exist_ok=True)
    if declare and layout == "gst_cache":
        (root / GST.CACHE_MARKER).write_text(json.dumps(GST.CACHE_LAYOUT))
    if declare and layout == "rows_gz":
        (root / "manifest.json").write_text(json.dumps({"constants": {"GROUPED_PARAMS": GST.GROUPED_PARAMS}}))
    for d in days:
        r = (rows or {}).get(d) or {s: _bar(s, d) for s in syms}
        if layout == "gst_cache":
            p = src.folder / f"{d.isoformat()}.json"
            p.write_text(json.dumps({s: dict(zip("ohlcv", v)) for s, v in r.items()}))
        elif layout == "massive_gz":
            p = src.folder / f"{d.isoformat()}.json.gz"
            p.write_bytes(gzip.compress(json.dumps({s: dict(zip("ohlcv", v)) for s, v in r.items()}).encode()))
        else:
            p = src.folder / f"{d.isoformat()}.json.gz"
            p.write_bytes(gzip.compress(json.dumps({"date": d.isoformat(), "rows": r}).encode()))
        _stamp(p, d, final=final)
    src._files = None
    return src


DAYS = [date(2026, 12, 14), date(2026, 12, 15), date(2026, 12, 16)]


# ── bar_sources: basis, finality, agreement, serving ───────────────────────────────────────────────────────────────
def test_declared_as_printed_sources_are_accepted_and_serve_with_their_as_of(tmp_path):
    a = make_source(tmp_path / "gst", "gst_cache", DAYS, ["AAA"])
    b = make_source(tmp_path / "rows", "rows_gz", DAYS, ["AAA"], sub="raw")
    p = BS.Panel([a, b], DAYS, {d: {"AAA"} for d in DAYS})
    sa, sb = p.status
    assert sa["accepted"] and sa["basis"] == BS.BASIS_AS_PRINTED and "cache_layout.json" in sa["proof"]
    assert sb["accepted"] and "GROUPED_PARAMS" in sb["proof"] and sb["agreement_days"] == 3
    assert all(p.serve[d] is a for d in DAYS) and sa["served_days"] == 3 and sb["served_days"] == 0
    assert all(p.has("AAA", d) for d in DAYS) and not p.has("ZZZ", DAYS[0])
    assert p.as_of[DAYS[0]].startswith("2026-12-15T12:00") and sa["as_of"].startswith("2026-12-15T12:00")


def test_split_adjusted_or_undeclared_basis_is_refused(tmp_path):
    adj = make_source(tmp_path / "si", "rows_gz", DAYS, ["AAA"], sub=BS.ADJ_SUB)
    st = BS.Panel([adj], DAYS).status[0]
    assert not st["accepted"] and st["basis"] == BS.BASIS_ADJUSTED and "as_printed" in st["reason"]
    old = make_source(tmp_path / "old", "gst_cache", DAYS, ["AAA"], declare=False)
    (tmp_path / "old" / GST.CACHE_MARKER).write_text(json.dumps({"layout": 1, "adjusted": True}))
    st = BS.Panel([old], DAYS).status[0]
    assert not st["accepted"] and "basis unknown" in st["reason"]
    bare = make_source(tmp_path / "bare", "gst_cache", DAYS, ["AAA"], declare=False)
    assert not BS.Panel([bare], DAYS).status[0]["accepted"]
    other = make_source(tmp_path / "other", "rows_gz", DAYS, ["AAA"], declare=False)
    (tmp_path / "other" / "manifest.json").write_text(json.dumps({"constants": {"GROUPED_PARAMS": {
        "adjusted": "true", "include_otc": "false"}}}))
    p = BS.Panel([other], DAYS)
    assert not p.status[0]["accepted"] and not p.serve


def test_an_undeclared_source_needs_agreement_with_an_accepted_one(tmp_path):
    lone = make_source(tmp_path / "ib", "massive_gz", DAYS, ["AAA"])
    p = BS.Panel([lone], DAYS)
    assert not p.status[0]["accepted"] and "no overlapping final day" in p.status[0]["reason"] and not p.serve
    ref = make_source(tmp_path / "ref", "rows_gz", DAYS[:2], ["AAA", "BBB"])
    ib = make_source(tmp_path / "ib2", "massive_gz", DAYS, ["AAA", "BBB"])
    p = BS.Panel([ref, ib], DAYS, {d: {"BBB"} for d in DAYS})
    st = p.status[1]
    assert st["accepted"] and st["agreement_days"] == 2 and st["agreement_symbol_days"] == 4
    assert p.serve[DAYS[0]] is ref and p.serve[DAYS[2]] is ib and p.has("BBB", DAYS[2])


def test_one_differing_number_refuses_the_whole_source(tmp_path):
    ref = make_source(tmp_path / "ref", "rows_gz", DAYS[:2], ["AAA", "BBB"])
    bad = {DAYS[1]: {"AAA": _bar("AAA", DAYS[1]), "BBB": _bar("BBB", DAYS[1])[:4] + [1.0]}}
    ib = make_source(tmp_path / "ib", "massive_gz", DAYS, ["AAA", "BBB"], rows=bad)
    p = BS.Panel([ref, ib], DAYS)
    assert not p.status[1]["accepted"] and "differs from ref on 2026-12-15" in p.status[1]["reason"]
    assert DAYS[2] not in p.serve                                        # its only-there day is never served


def test_a_same_day_file_is_not_final_and_never_serves(tmp_path):
    late = make_source(tmp_path / "late", "rows_gz", DAYS, ["AAA"], final=False)
    p = BS.Panel([late], DAYS)
    assert p.status[0]["accepted"] and p.status[0]["not_final_days"] == 3 and not p.serve
    good = make_source(tmp_path / "good", "massive_gz", DAYS, ["AAA"])
    p = BS.Panel([late, good], DAYS)
    assert not p.status[1]["accepted"] and not p.serve                  # no FINAL overlap: unproven, refused
    ref = make_source(tmp_path / "ref", "gst_cache", DAYS[:1], ["AAA"])
    p = BS.Panel([ref, late, good], DAYS)
    assert p.serve[DAYS[1]] is good and p.serve[DAYS[0]] is ref        # the same-day copy never wins


def test_unusable_files_are_never_served(tmp_path):
    src = make_source(tmp_path / "r", "rows_gz", DAYS, ["AAA"])
    (src.folder / f"{DAYS[0].isoformat()}.json.gz").write_bytes(gzip.compress(json.dumps(
        {"date": DAYS[1].isoformat(), "rows": {"AAA": _bar("AAA", DAYS[0])}}).encode()))    # mislabelled day
    (src.folder / f"{DAYS[1].isoformat()}.json.gz").write_bytes(gzip.compress(json.dumps(
        {"date": DAYS[1].isoformat(), "rows": {}}).encode()))                               # empty on a session
    (src.folder / f"{DAYS[2].isoformat()}.json.gz").write_bytes(gzip.compress(json.dumps(
        {"date": DAYS[2].isoformat(), "rows": {"AAA": [1, 2, "x", 4, 5]}}).encode()))       # a non-number
    for d in DAYS:
        _stamp(src.folder / f"{d.isoformat()}.json.gz", d)
    src._files = None
    p = BS.Panel([src], DAYS)
    assert p.status[0]["accepted"] and p.serve == {}


def test_default_sources_are_the_inventoried_folders_that_exist(tmp_path):
    assert [s[0] for s in BS.DEFAULT_SOURCES] == ["si_extreme_raw", "si_track_record", "insider_buys",
                                                  "dm_ahead_older", "si_extreme_adj"]
    assert BS.default_sources(tmp_path) == []
    (tmp_path / "2026-12-16_insider_buys" / "cache" / "massive" / "grouped").mkdir(parents=True)
    assert [s.name for s in BS.default_sources(tmp_path)] == ["insider_buys"]
    assert BS.RESEARCH_ROOT == Path(RC.STUDY_OUT_DIR).parent


def test_price_cache_and_parquet_are_never_opened():
    import ast
    tree = ast.parse(inspect.getsource(BS))
    mods, names = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mods.add(node.module or "")
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.Name):
            names.add(node.id)
    assert not {m for m in mods if m.split(".")[0] in ("pymongo", "requests", "massive_keys", "sepa", "pandas")}
    for bad in ("MongoClient", "load_prices", "cached_frame_meta", "bulk_cached_frames", "read_parquet",
                "stocks_key", "_http", "open", "write_text", "write_bytes", "mkdir", "utime", "unlink", "replace"):
        assert bad not in names, bad
    assert set(BS.NEVER_SOURCES) == {"price_cache", "parquet", "sepa_scan_inputs"}
    assert BS.STUDY_BASIS == BS.BASIS_AS_PRINTED and GST.GROUPED_PARAMS["adjusted"] == "false"


# ── the study's daily need and the dry run ─────────────────────────────────────────────────────────────────────────
def test_daily_need_windows_come_from_the_named_constants():
    D = date(2026, 12, 22)
    g, later, why = S.daily_need("gajjala", D, TODAY)
    n = max(RC.USABLE_PRIOR_SESSIONS.values())
    assert why is None and later == [] and len(g) == n + 1 and g[-1] == date(2026, 12, 21) and max(g) < D
    assert g[0] == SS.window(D, n)[0]
    ls, later_s, _ = S.daily_need("luk_short", D, TODAY)
    assert len([d for d in ls if d < D]) == max(n, RC.PRIOR_LEADER_SESSIONS) + 1
    assert [d for d in ls if d > D] == [date(2026, 12, 23)]                             # D+1 printed; the rest not yet
    assert len(later_s) == max(RC.LUK_HORIZON_SESSIONS) - 1 and all(d >= TODAY for d in later_s)
    ll, _, _ = S.daily_need("luk_long", date(2026, 11, 20), TODAY)
    fwd = [d for d in ll if d > date(2026, 11, 20)]
    assert len(fwd) == max(RC.LUK_HORIZON_SESSIONS) and fwd[-1] < TODAY
    assert S.daily_need("gajjala", date(2025, 1, 2), TODAY) == ([], [], "calendar")    # never a guessed session


def _sigs():
    P = datetime(2026, 12, 22, 10, 6, 12, tzinfo=ET)
    return [{"strategy": "gajjala", "symbol": "AAA", "D": date(2026, 12, 22), "P": P, "bar_close": P},
            {"strategy": "luk_long", "symbol": "BBB", "D": date(2026, 12, 1), "P": P - timedelta(days=21),
             "bar_close": P - timedelta(days=21)}]


def _needed_days(sigs):
    days = set()
    for s in sigs:
        days |= set(S.daily_need(s["strategy"], s["D"], TODAY)[0])
    days |= set(S._sessions_between(RC.OLDER_START, RC.OLDER_END))
    days |= set(S._sessions_between(RC.DEV_START["gajjala"], min(s["D"] for s in sigs if s["strategy"] == "gajjala")
                                    - timedelta(days=1)))
    return sorted(days)


def _row(d, strat, window="DEV"):
    return next(r for r in d["rows"] if r["strategy"] == strat and r["window"] == window)


SYMS = ["AAA", "BBB", "SPY", "QQQ", "IWM"]
UNCHANGED = ("signals", "names", "sessions", "minute_days_needed", "minute_days_missing",
             "logged_rvol_minute_days_missing", "quote_windows", "quote_calls_one_page", "quote_calls_page_cap",
             "coverage_after")


def test_dry_run_reads_local_grouped_bars_first_and_minutes_quotes_never_change(tmp_path):
    sigs = _sigs()
    days = _needed_days(sigs)
    src = make_source(tmp_path / "si", "rows_gz", days, SYMS, sub="raw")
    before = S.dry_run(sigs, None, today=TODAY, fill_delays_s=[3.0, 56.0, 179.0])
    after = S.dry_run(sigs, None, today=TODAY, fill_delays_s=[3.0, 56.0, 179.0], grouped_sources=[src])
    for strat in ("gajjala", "luk_long"):
        b, a = _row(before, strat), _row(after, strat)
        assert {k: b[k] for k in UNCHANGED} == {k: a[k] for k in UNCHANGED}, strat    # minutes / quotes untouched
        assert b["daily_calls_at_least"] == b["daily_calls_before_local"] == 4          # name + SPY / QQQ / IWM
        assert a["daily_calls_before_local"] == 4 and a["daily_calls_at_least"] == 0
        assert a["daily_names_covered_local"] == 4 and a["daily_sessions_missing"] == 0
    for w in ("OLDER", "DEV rebuilt (before the first stored alert)"):
        b, a = _row(before, "gajjala", w), _row(after, "gajjala", w)
        assert b["grouped_files_missing"] == b["grouped_files_before_local"] == b["sessions"]
        assert a["grouped_files_missing"] == 0 and a["grouped_files_on_file"] == a["sessions"]
    assert after["grouped_days_missing_distinct"] == 0 and before["grouped_days_missing_distinct"] == len(days)
    assert after["requests_made"] == 0 and after["local_sources"][0]["accepted"]
    text = S.render_dry_run(after)
    assert "ACCEPTED si" in text and "NEVER price_cache" in text and "cannot come from daily bars" in text


def test_a_need_counts_as_covered_only_when_the_bars_truly_cover_it(tmp_path):
    sigs = _sigs()
    days = _needed_days(sigs)
    gap = date(2026, 11, 24)                                  # inside BBB's prior window and AAA's
    absent = date(2026, 12, 3)                                # BBB's forward window only
    rows = {absent: {s: _bar(s, absent) for s in SYMS if s != "BBB"}}
    src = make_source(tmp_path / "si", "rows_gz", [d for d in days if d != gap], SYMS, sub="raw", rows=rows)
    d = S.dry_run(sigs, None, today=TODAY, grouped_sources=[src])
    lk, gg = _row(d, "luk_long"), _row(d, "gajjala")
    assert lk["daily_uncovered"]["name_absent_from_a_served_file"] == 1                 # BBB missing on 12-03
    assert lk["daily_calls_at_least"] == 4 and lk["daily_sessions_missing"] == 1
    assert lk["daily_calls_if_missing_sessions_grouped"] == 1                           # only BBB needs its own call
    assert gg["daily_calls_at_least"] == 4 and gg["daily_uncovered"]["sessions_not_on_file"] == 4
    assert d["grouped_days_missing_distinct"] == 1
    late = make_source(tmp_path / "late", "rows_gz", days, SYMS, final=False)
    d2 = S.dry_run(sigs, None, today=TODAY, grouped_sources=[late])
    assert _row(d2, "gajjala")["daily_calls_at_least"] == 4                             # same-day files: not covered


def test_cli_local_bars_reads_the_inventoried_sources_with_sockets_blocked(tmp_path, monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setitem(sys.modules, "massive_keys", None)
    sigs = _sigs()
    src = make_source(tmp_path / "si", "rows_gz", _needed_days(sigs), SYMS, sub="raw")
    monkeypatch.setattr(S.BS, "default_sources", lambda root=None: [src])
    seen = {}
    real = S.dry_run

    def spy(s, cache, **kw):
        seen.update(kw)
        return real(s, cache, **kw)

    monkeypatch.setattr(S, "dry_run", spy)
    sig = tmp_path / "alerts.jsonl"
    sig.write_text(json.dumps({"source": "gajjala_alerts", "_id": "GG:2026-12-22|AAA|x", "symbol": "AAA",
                               "entry_bar_t": "2026-12-22 10:05", "claimed_at": "2026-12-22T15:06:12Z",
                               "state": "pushed"}))
    assert S.main(["dry-run", "--signals", str(sig), "--local-bars"], now=AFTER_CLOSE) == S.EXIT_OK
    out = capsys.readouterr().out
    assert seen["grouped_sources"] == [src] and "ACCEPTED si" in out and "requests made: 0" in out
    assert "daily_names_covered_local 4 · daily_calls_at_least 0" in out
    assert S.main(["dry-run", "--signals", str(sig)], now=AFTER_CLOSE) == S.EXIT_OK
    assert seen["grouped_sources"] is None and "none given" in capsys.readouterr().out


def test_a_cache_without_its_layout_marker_is_refused_not_counted(tmp_path):
    cache = tmp_path / "cache"
    make_source(cache, "gst_cache", _needed_days(_sigs()), SYMS, declare=False)
    d = S.dry_run(_sigs(), cache, today=TODAY)
    assert d["local_sources"][0]["name"] == "study_cache" and not d["local_sources"][0]["accepted"]
    assert _row(d, "gajjala", "OLDER")["grouped_files_on_file"] == 0
    (cache / GST.CACHE_MARKER).write_text(json.dumps(GST.CACHE_LAYOUT))
    assert _row(S.dry_run(_sigs(), cache, today=TODAY), "gajjala", "OLDER")["grouped_files_missing"] == 0


# ── one signal definition (WP-5 = WP-6) ────────────────────────────────────────────────────────────────────────────
IDS = ["GG:2026-12-23|NTZ|x", "SHADOW:GG:2026-12-23|NTZ|x", "GG:2026-12-23|NTZ|x#late", "GGD:x", "GGX:x", "GGS:x",
       "SHADOW:GGD:x", "LUK:2026-12-23|AMD|p", "SHADOW:LUK:2026-12-23|AMD|p", "LUK:x#late", "x1", "", None]


def test_the_study_uses_the_snapshot_signal_definition_for_every_strategy():
    for strat in ("gajjala", "luk_long", "luk_short"):
        for i in IDS:
            assert S.is_signal_row({"_id": i}, strat) == SN.is_signal(i, strat), (strat, i)
    rows = [{"source": "gajjala_alerts", "_id": i, "symbol": "NTZ", "entry_bar_t": "2026-12-23 11:05",
             "claimed_at": "2026-12-23T16:06:11Z"} for i in IDS[:7]]
    got = S.signals_from_rows(rows)
    assert len(got) == 2 and [g["shadow"] for g in got] == [False, True]                 # SHADOW:GG: kept, labelled
    assert not S.signals_from_rows([{"source": "luk_alerts", "_id": "LUK:x#late", "symbol": "AMD",
                                     "entry_bar_t": "2026-12-23 10:30", "claimed_at": "2026-12-23T15:31:30Z"}])


def test_a_shadow_claim_is_never_in_the_pushed_latency_group():
    row = {"_id": "SHADOW:GG:2026-12-22|A|x", "state": "pushed", "entry_bar_t": "2026-12-22 10:05",
           "claimed_at": "2026-12-22T15:06:12Z"}
    assert S._pushed(row) == "shadow"
    assert not [t for t in S.latency_table([{"source": "gajjala", "row": row}]) if t["source"] == "gajjala_alerts"]
    live = dict(row, _id="GG:2026-12-22|A|x")
    assert [t["group"] for t in S.latency_table([{"source": "gajjala", "row": live}])] == ["GG: pushed"]


# ── the study runs as a file (the recorder no longer shadows the package) ─────────────────────────────────────────
def test_the_study_runs_as_a_file_from_backend_and_from_scripts():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for cwd, path in ((BACKEND, "scripts/research_context_study.py"), (BACKEND / "scripts", "research_context_study.py")):
        out = subprocess.run([sys.executable, path, "--help"], cwd=str(cwd), capture_output=True, text=True,
                             timeout=120, env=env)
        assert out.returncode == 0, out.stderr[-800:]
        assert "dry-run" in out.stdout and "--local-bars" in out.stdout
    shadow = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); import research_context;"
                             " print(research_context.__file__)"], cwd=str(BACKEND), capture_output=True, text=True,
                            timeout=60, env=env)
    assert shadow.returncode != 0 and os.path.join("scripts", "research_context.py") in shadow.stderr  # the trap


# ── halt after P: no future time in as_of or inputs ────────────────────────────────────────────────────────────────
P_SNAP = datetime(2026, 12, 23, 11, 6, 11, tzinfo=ET)


def test_a_halt_after_P_stores_only_halted_before_P():
    later = {"date": "2026-12-23", "symbol": "NTZ", "first_halt_time": "11:30:00"}
    f = SRC.flags({"halt": later}, P_SNAP)["flags.halt.halted_before_P"]
    assert f["value"] is False and SS.parse_ts(f["as_of"]) == P_SNAP                    # as_of = P, never the halt
    assert set(f["inputs"]) == {"P"}
    blob = json.dumps(f)
    assert "first_halt_time" not in blob and "11:30" not in blob and "16:30" not in blob
    before = SRC.flags({"halt": dict(later, first_halt_time="10:01:22")}, P_SNAP)["flags.halt.halted_before_P"]
    assert before["value"] is True and set(before["inputs"]) == {"P"}
    assert SS.parse_ts(before["as_of"]) == datetime(2026, 12, 23, 10, 1, 22, tzinfo=ET)    # a halt at or before P
    bad = SRC.flags({"halt": dict(later, first_halt_time="11:3")}, P_SNAP)["flags.halt.halted_before_P"]
    assert bad["value"] is None and not bad.get("inputs")


def test_the_driver_stores_no_halt_time_in_the_inputs_blob(tmp_path, monkeypatch):
    from scripts import research_context as REC
    from scripts import research_context_probe as PR
    from tests import test_research_ctx_snapshot_2026_12_24 as SNT
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("net")))
    dump = PR.dump(SNT._db(), "2026-12-23", app_root=str(BACKEND), now=SNT.P)
    SNT._write_bars(tmp_path / "b", "2026-12-23", cached_at=SS.settle_deadline(date(2026, 12, 22)).timestamp() + 60)
    built = REC.build_rows(dump, str(tmp_path / "b"), now=SNT.P + timedelta(hours=9))
    ntz = next(r for r in built["rows"] if r["symbol"] == "NTZ")
    inp = built["inputs"][ntz["_id"]]
    assert inp["halt"] == {"halted_before_P": False, "reason": None}
    blob = json.dumps(inp, default=str) + json.dumps(ntz, default=str)
    assert "first_halt_time" not in blob and "11:30:00" not in blob


# ── store: an edited value in the LAST line fails verify ───────────────────────────────────────────────────────────
def test_an_edited_value_in_the_last_line_fails_verify(tmp_path):
    from scripts import research_context as REC
    from tests import test_research_ctx_snapshot_2026_12_24 as SNT
    st, path = SNT._three(str(tmp_path / "a"))
    ok, head, n = st.verify()
    assert ok and n == 3
    lines = open(path, "rb").read().split(b"\n")[:-1]
    assert b'"N2"' in lines[-1]
    open(path, "wb").write(b"\n".join(lines[:-1] + [lines[-1].replace(b'"N2"', b'"N9"')]) + b"\n")
    assert st.verify()[0] is False and "row_sha256" in st.last_why
    assert REC.main(["verify", "--store", str(tmp_path / "a")], out=io.StringIO()) == RC.EXIT_VERIFY_BROKEN
    st2, path2 = SNT._three(str(tmp_path / "b"))
    ok, head2, _ = st2.verify()
    ls = open(path2, "rb").read().split(b"\n")[:-1]
    last = json.loads(ls[-1])
    last["row"]["symbol"] = "N9"                                         # a FULL rehash of the last line ...
    last["row_sha256"] = ST.sha256(ST.canonical(last["row"]))
    last["line_sha256"] = ST.line_sha(last)
    open(path2, "wb").write(b"\n".join(ls[:-1] + [ST.canonical(last)]) + b"\n")
    assert st2.verify(expect_head=head2, expect_n=3)[0] is False                         # ... shows at the head
    assert st2.last_why == "head hash differs from the recorded one"


# ── slippage: a bar still open at the fill never feeds it ──────────────────────────────────────────────────────────
def test_a_bar_still_open_at_the_fill_never_feeds_slippage(monkeypatch):
    from tests import test_research_ctx_study_2026_12_24 as STT
    t = datetime(2026, 12, 22, 10, 6, 15, tzinfo=ET)
    closed = STT._pre_bars()                                             # 10:00 .. 10:05 starts: closed by 10:06
    open_bar = STT._bar(datetime(2026, 12, 22, 10, 6, tzinfo=ET), 1.0, 9.0, 0.10, 1.0, v=1)
    edge = STT._bar(datetime(2026, 12, 22, 10, 5, 15, tzinfo=ET), 1.0, 1.0, 1.0, 1.0)     # closes 10:06:15 = t
    got = S.last_closed_bars(closed + [open_bar], t)
    assert open_bar not in got and got == closed[-RC.SLIP_VOLUME_BARS:]
    assert edge in S.last_closed_bars(closed + [edge], t)                                  # closed exactly at t
    q = STT._q(t, 0.99, 1.00)
    kw = dict(buy=True, q_usd=754.0, size_unit="shares")
    clean = S.side_cost(q, bars5=S.last_closed_bars(closed + [open_bar], t), **kw)["slip"]
    assert clean == S.side_cost(q, bars5=S.last_closed_bars(closed, t), **kw)["slip"]
    leaked = S.side_cost(q, bars5=closed[-4:] + [open_bar], **kw)["slip"]
    assert leaked > clean                                                # the check would see a leak
    calls = []
    real = S.side_cost

    def spy(qq, **k):
        calls.append((qq["quote_t"], list(k["bars5"])))
        return real(qq, **k)

    monkeypatch.setattr(S, "side_cost", spy)
    quotes, bars = STT._target_path()
    bars = bars + [STT._bar(datetime(2026, 12, 22, 10, 6, tzinfo=ET), 1.0, 9.0, 0.10, 1.0, v=1)]
    tr = S.fill_one(STT.LONG, quotes, sorted(bars, key=lambda b: b["t"]), 2.0, **STT.KW)
    assert tr["filled"] and len(calls) == 2
    for qt, b5 in calls:
        assert all(b["t"] + timedelta(minutes=1) <= qt for b in b5)
    entry_t, entry_bars = calls[0]
    assert entry_t == tr["entry_t"] and all(b["h"] != 9.0 for b in entry_bars)
