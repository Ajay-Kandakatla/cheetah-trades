"""WP-B `repair-audit` (2026-12-19): `sepa.repair_price_history`.

Ajay 2026-12-19: "yes please fix the data issue what is the data issue?"

The module audits the stored daily bars of the scan names and, with
`--apply`, refetches the ones that fail through the app's own refresh path
(`prices.load_prices(sym, "2y", force=True)`). Everything here is injected or
monkeypatched — no Mongo, no Massive, no clock dependence — so it passes with
or without the prices.py work package in the tree.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from sepa import prices, scanner, universe
from sepa import dual_momentum as DM
from sepa import repair_price_history as R

ET = ZoneInfo("America/New_York")
# Saturday 2026-12-19 06:00 ET (11:00 UTC) — session "closed".
NOW = datetime(2026, 12, 19, 6, 0, tzinfo=ET)
DAYS = ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]
UTC_TODAY = pd.Timestamp("2026-12-19")
EDGE = UTC_TODAY - pd.Timedelta(days=prices.PERIOD_DAYS["2y"])   # 2024-12-19


# ---------------------------------------------------------------------------
# fakes
# ---------------------------------------------------------------------------
class FakeColl:
    """`find` with `$in` + projection; every write method records and fails the test."""

    def __init__(self, docs, raise_on_find=None):
        self.docs = {d["symbol"]: d for d in docs}
        self.finds = 0
        self.writes = []
        self.raise_on_find = raise_on_find

    def find(self, flt, proj=None):
        self.finds += 1
        if self.raise_on_find:
            raise self.raise_on_find
        want = set(flt["symbol"]["$in"])
        return [copy.deepcopy(d) for s, d in self.docs.items() if s in want]

    def _w(self, name):
        def f(*a, **k):
            self.writes.append((name, a, k))
        return f

    def __getattr__(self, name):
        if name.startswith(("update", "insert", "delete", "replace", "find_one_and")):
            return self._w(name)
        raise AttributeError(name)


def bars(start=None, end="2026-12-18", periods=None, hour=5, values=None):
    """Weekday bars; `values` = {iso day: dict of overrides (incl. 'hour')}."""
    if periods is not None:
        idx = pd.bdate_range(end=end, periods=periods)
    else:
        idx = pd.bdate_range(start=start, end=end)
    out = []
    for i, d in enumerate(idx):
        iso = d.strftime("%Y-%m-%d")
        b = {"open": 10.0 + i * 0.01, "high": 11.0 + i * 0.01, "low": 9.0 + i * 0.01,
             "close": 10.5 + i * 0.01, "volume": 1_000_000.0 + i}
        ov = dict((values or {}).get(iso, {}))
        h = ov.pop("hour", hour)
        b.update(ov)
        b["date"] = datetime(d.year, d.month, d.day, h, 0, 0)
        out.append(b)
    return out


def final_of(*docs, days=DAYS, override=None, drop=()):
    """{day: {WIRE: row}} equal to the stored bars, then overridden."""
    fm = {d: {} for d in days}
    for doc in docs:
        for b in doc["bars"]:
            iso = b["date"].strftime("%Y-%m-%d")
            if iso in fm and doc["symbol"] not in drop:
                fm[iso][doc["symbol"]] = {k: b[k] for k in ("open", "high", "low", "close", "volume")}
    for (iso, sym), row in (override or {}).items():
        fm[iso].setdefault(sym, {}).update(row)
    return fm


def reader(fm, bad_days=()):
    calls = []

    def f(day):
        calls.append(day)
        if day in bad_days:
            return {}, False
        return fm.get(day, {}), True
    f.calls = calls
    return f


def clean_doc(sym="CLEAN"):
    return {"symbol": sym, "bars": bars(start="2024-12-20")}


def short_doc(sym="MU"):
    return {"symbol": sym, "bars": bars(periods=252)}


# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------
def test_constants_derived_not_typed():
    assert R.SHORT_BARS == DM.LOOKBACKS["return_12m"] + 1 == 253
    assert R.REPAIR_PERIOD == "2y"
    assert R.MAX_FAIL_FRAC == 0.05
    assert R.DEFAULT_DAYS == 5 and R.DEFAULT_SLEEP_SEC == 0.25
    assert R.VOL_EQ_SHARES == 1.0 and R.PX_EQ == 1e-6
    src = Path(R.__file__).read_text()
    assert 'LOOKBACKS["return_12m"] + 1' in src
    assert "SHORT_BARS = 253" not in src


def test_closed_days_week_and_holiday():
    assert R.closed_days(5, NOW) == DAYS
    # Monday → Friday
    assert R.closed_days(1, datetime(2026, 12, 21, 10, 0, tzinfo=ET)) == ["2026-12-18"]
    # Monday after Christmas (Fri 12-25 closed) → Thu 12-24
    assert R.closed_days(1, datetime(2026, 12, 28, 10, 0, tzinfo=ET)) == ["2026-12-24"]
    # NEG today is never a closed day, even after the close
    assert "2026-12-18" not in R.closed_days(3, datetime(2026, 12, 18, 21, 0, tzinfo=ET))
    assert R.closed_days(0, NOW) == []


# ---------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------
def test_audit_short_doc_is_short_window_short_and_target_clean_doc_is_none():
    mu, cl = short_doc("MU"), clean_doc("CLEAN")
    coll = FakeColl([mu, cl])
    a = R.audit(coll, ["MU", "CLEAN"], DAYS, final_for=reader(final_of(mu, cl)), now=NOW)
    assert a["bars_n"]["MU"] == 252 and a["bars_n"]["CLEAN"] > 500
    for key in ("short_12m", "under_report_cut", "window_short", "targets"):
        assert "MU" in a[key]
        assert "CLEAN" not in a[key]
    assert a["mismatch_syms"] == []
    json.dumps(a)   # JSON-safe


def test_audit_window_edge_slack():
    inside = {"symbol": "IN4", "bars": bars(start=(EDGE + pd.Timedelta(days=4)).strftime("%Y-%m-%d"))}
    late = {"symbol": "LATE", "bars": bars(start=(EDGE + pd.Timedelta(days=8)).strftime("%Y-%m-%d"))}
    coll = FakeColl([inside, late])
    a = R.audit(coll, ["IN4", "LATE"], DAYS, final_for=reader(final_of(inside, late)), now=NOW)
    assert len(inside["bars"]) >= 500
    # NEG first bar 4 days inside the edge → not window_short
    assert "IN4" not in a["window_short"] and "IN4" not in a["targets"]
    assert "LATE" in a["window_short"] and "LATE" in a["targets"]


def test_audit_by_day_avpt_and_kod_replays():
    avpt = {"symbol": "AVPT", "bars": bars(start="2024-12-20", values={
        "2026-12-14": {"hour": 0, "open": 17.52, "high": 18.13, "low": 17.43, "close": 17.55,
                       "volume": 1341730.0}})}
    kod = {"symbol": "KOD", "bars": bars(start="2024-12-20", values={
        "2026-12-18": {"hour": 2, "open": 132.14, "high": 133.2723, "low": 123.11, "close": 123.425,
                       "volume": 838817.956904}})}
    eq = {"symbol": "EQ", "bars": bars(start="2024-12-20", values={
        "2026-12-18": {"hour": 0, "volume": 4667371.0}})}
    fm = final_of(avpt, kod, eq, override={
        ("2026-12-14", "AVPT"): {"volume": 2605319.252575},
        ("2026-12-18", "KOD"): {"low": 121.01, "close": 121.08, "volume": 2101522.0},
        ("2026-12-18", "EQ"): {"volume": 4667371.103413},
    })
    coll = FakeColl([avpt, kod, eq])
    a = R.audit(coll, ["AVPT", "KOD", "EQ"], DAYS, final_for=reader(fm), now=NOW)
    d14, d18 = a["by_day"]["2026-12-14"], a["by_day"]["2026-12-18"]
    assert d14 == {"ok": True, "compared": 3, "snapshot_bars": 1, "vol_lower": 1,
                   "vol_lower_gt1pct": 1, "vol_equal": 2, "vol_higher": 0, "ohlc_diff": 0}
    assert d18["snapshot_bars"] == 1            # EQ only; KOD is stamped 02:00
    assert d18["vol_lower"] == 1 and d18["vol_lower_gt1pct"] == 1 and d18["ohlc_diff"] == 1
    # NEG within 1 share = equal
    assert d18["vol_equal"] == 2
    assert a["mismatch_syms"] == ["AVPT", "KOD"]
    assert "EQ" not in a["targets"]


def test_audit_volume_higher_and_small_lower_counted_apart():
    a_doc = {"symbol": "HI", "bars": bars(start="2024-12-20", values={"2026-12-16": {"volume": 2_000_000.0}})}
    b_doc = {"symbol": "LO", "bars": bars(start="2024-12-20", values={"2026-12-16": {"volume": 995_000.0}})}
    fm = final_of(a_doc, b_doc, override={("2026-12-16", "HI"): {"volume": 1_000_000.0},
                                           ("2026-12-16", "LO"): {"volume": 1_000_000.0}})
    a = R.audit(FakeColl([a_doc, b_doc]), ["HI", "LO"], DAYS, final_for=reader(fm), now=NOW)
    d = a["by_day"]["2026-12-16"]
    assert d["vol_higher"] == 1 and d["vol_lower"] == 1
    # NEG lower by 0.5% is lower, but not lower by >1%
    assert d["vol_lower_gt1pct"] == 0
    assert a["mismatch_syms"] == ["HI", "LO"]


def test_audit_neg_missing_symbol_in_final_is_not_a_mismatch():
    doc = {"symbol": "GONE", "bars": bars(start="2024-12-20", values={"2026-12-15": {"volume": 1.0}})}
    a = R.audit(FakeColl([doc]), ["GONE"], DAYS, final_for=reader(final_of(doc, drop=("GONE",))), now=NOW)
    assert a["mismatch_syms"] == [] and a["targets"] == []
    assert all(v["compared"] == 0 for v in a["by_day"].values())


def test_audit_neg_day_not_ok_is_never_a_mismatch():
    doc = {"symbol": "AVPT", "bars": bars(start="2024-12-20", values={"2026-12-14": {"volume": 1341730.0}})}
    fm = final_of(doc, override={("2026-12-14", "AVPT"): {"volume": 2605319.25}})
    a = R.audit(FakeColl([doc]), ["AVPT"], DAYS, final_for=reader(fm, bad_days={"2026-12-14"}), now=NOW)
    assert a["by_day"]["2026-12-14"]["ok"] is False
    assert a["by_day"]["2026-12-14"]["compared"] == 0
    assert a["mismatch_syms"] == [] and a["targets"] == []
    # the other days were read
    assert a["by_day"]["2026-12-15"]["ok"] is True


def test_audit_raising_reader_counts_as_not_ok():
    doc = clean_doc()

    def boom(day):
        raise RuntimeError("down")
    a = R.audit(FakeColl([doc]), ["CLEAN"], DAYS, final_for=boom, now=NOW)
    assert all(v["ok"] is False for v in a["by_day"].values())
    assert a["targets"] == []


def test_targets_neg_clean_snapshot_doc_is_not_a_target():
    """C6: a doc whose last five bars are 00:00-stamped and equal to final is
    counted in snapshot_bars and is NOT a target."""
    doc = {"symbol": "SNAP", "bars": bars(start="2024-12-20", values={d: {"hour": 0} for d in DAYS})}
    a = R.audit(FakeColl([doc]), ["SNAP"], DAYS, final_for=reader(final_of(doc)), now=NOW)
    assert all(a["by_day"][d]["snapshot_bars"] == 1 for d in DAYS)
    assert a["targets"] == [] and a["mismatch_syms"] == []


def test_targets_exclude_keeps_window_short_and_lists_excluded():
    sndk = {"symbol": "SNDK", "bars": bars(start="2025-02-24")}
    mu = short_doc("MU")
    a = R.audit(FakeColl([sndk, mu]), ["SNDK", "MU"], DAYS, final_for=reader(final_of(sndk, mu)),
                exclude=["sndk"], now=NOW)
    assert "SNDK" in a["window_short"]
    assert "SNDK" not in a["targets"]
    assert a["excluded"] == ["SNDK"]
    assert a["targets"] == ["MU"]


def test_audit_default_reader_is_prices_grouped_daily(monkeypatch):
    doc = clean_doc()
    spy = reader(final_of(doc))
    monkeypatch.setattr(prices, "grouped_daily", spy, raising=False)
    a = R.audit(FakeColl([doc]), ["CLEAN"], DAYS, now=NOW)
    assert spy.calls == DAYS
    assert a["targets"] == []


def test_audit_neg_writes_nothing_and_never_loads(monkeypatch):
    def no_load(*a, **k):
        raise AssertionError("audit must never load")
    monkeypatch.setattr(prices, "load_prices", no_load)
    mu = short_doc("MU")
    coll = FakeColl([mu])
    R.audit(coll, ["MU"], DAYS, final_for=reader(final_of(mu)), now=NOW)
    assert coll.writes == [] and coll.finds == 1


def test_audit_no_doc_and_bad_doc_reported():
    bad = {"symbol": "BAD", "bars": bars(start="2024-12-20", values={"2026-12-17": {"close": None}})}
    fm = final_of(bad)
    fm["2026-12-17"]["BAD"]["close"] = 10.0
    a = R.audit(FakeColl([bad]), ["BAD", "NODOC"], DAYS, final_for=reader(fm), now=NOW)
    assert a["no_doc"] == ["NODOC"]
    assert a["bad"] == ["BAD"]
    assert a["docs_n"] == 1 and a["scope_n"] == 2


def test_audit_spelling_uses_massive_wire():
    doc = {"symbol": "BRK-B", "bars": bars(start="2024-12-20", values={"2026-12-18": {"volume": 5.0}})}
    fm = final_of(doc)
    for d in fm:
        if "BRK-B" in fm[d]:
            fm[d]["BRK.B"] = fm[d].pop("BRK-B")
    fm["2026-12-18"]["BRK.B"]["volume"] = 500.0
    a = R.audit(FakeColl([doc]), ["BRK-B"], DAYS, final_for=reader(fm), now=NOW)
    assert a["mismatch_syms"] == ["BRK-B"]


# ---------------------------------------------------------------------------
# repair
# ---------------------------------------------------------------------------
class Loader:
    def __init__(self, fail=(), raise_on=(), coll=None, new_docs=None):
        self.calls = []
        self.fail, self.raise_on = set(fail), set(raise_on)
        self.coll, self.new_docs = coll, new_docs or {}

    def __call__(self, sym, period, force=False):
        self.calls.append((sym, period, force))
        if sym in self.raise_on:
            raise RuntimeError("boom")
        if sym in self.fail:
            return None
        if self.coll is not None and sym in self.new_docs:
            self.coll.docs[sym] = copy.deepcopy(self.new_docs[sym])
        return pd.DataFrame({"close": [1.0]})


def test_repair_loads_each_target_in_order_with_sleep_between():
    sleeps = []
    ld = Loader(fail={"B"}, raise_on={"C"})
    r = R.repair(["A", "B", "C", "D"], sleep=0.25, load=ld, sleeper=sleeps.append, max_fail_frac=0.9)
    assert ld.calls == [(s, "2y", True) for s in "ABCD"]
    assert sleeps == [0.25, 0.25, 0.25]
    assert r["asked"] == 4 and r["refetched"] == 2 and r["failed"] == 2
    assert r["failed_syms"] == ["B", "C"] and r["aborted"] is False


def test_repair_limit_honoured():
    ld = Loader()
    r = R.repair(["A", "B", "C"], limit=2, load=ld, sleeper=lambda s: None)
    assert [c[0] for c in ld.calls] == ["A", "B"] and r["asked"] == 2


def test_repair_default_loader_is_prices_load_prices(monkeypatch):
    ld = Loader()
    monkeypatch.setattr(prices, "load_prices", ld)
    R.repair(["A"], sleeper=lambda s: None)
    assert ld.calls == [("A", "2y", True)]


def test_abort_six_of_hundred():
    targets = [f"S{i:03d}" for i in range(100)]
    ld = Loader(fail=set(targets[:6]))
    r = R.repair(targets, load=ld, sleeper=lambda s: None)
    assert r["aborted"] is True and r["failed"] == 6
    assert len(ld.calls) == 6


def test_abort_neg_five_of_hundred_runs_all():
    targets = [f"S{i:03d}" for i in range(100)]
    ld = Loader(fail=set(targets[:5]))
    r = R.repair(targets, load=ld, sleeper=lambda s: None)
    assert r["aborted"] is False and r["failed"] == 5
    assert len(ld.calls) == 100 and r["refetched"] == 95


def test_abort_max_fail_frac_argument_overrides():
    targets = [f"S{i:03d}" for i in range(100)]
    ld = Loader(fail=set(targets[:6]))
    r = R.repair(targets, load=ld, sleeper=lambda s: None, max_fail_frac=0.10)
    assert r["aborted"] is False and len(ld.calls) == 100
    ld2 = Loader(fail=set(targets[:2]))
    r2 = R.repair(targets, load=ld2, sleeper=lambda s: None, max_fail_frac=0.01)
    assert r2["aborted"] is True and len(ld2.calls) == 2


# ---------------------------------------------------------------------------
# scope
# ---------------------------------------------------------------------------
SCAN = {"all_results": [{"symbol": "MU"}, {"symbol": "CLEAN"}, {"symbol": "SNDK"}],
        "permanent_failures": [{"symbol": "QQQ", "skipped": True}, {"symbol": "skp"}]}


def test_scope_scan_default_includes_failures_and_spy(monkeypatch):
    monkeypatch.setattr(scanner, "load_latest", lambda: copy.deepcopy(SCAN))
    monkeypatch.setattr(universe, "load_universe", lambda mode=None: ["ZZZ", "MU"])
    scan = R.scope_symbols()
    assert scan == ["CLEAN", "MU", "QQQ", "SKP", "SNDK", "SPY"]
    uni = R.scope_symbols("universe")
    assert set(scan) < set(uni) and "ZZZ" in uni
    assert R.scope_symbols("scan", symbols="b,a,A") == ["A", "B"]
    with pytest.raises(ValueError):
        R.scope_symbols("everything")


def test_scope_no_scan_file_is_spy_only(monkeypatch):
    monkeypatch.setattr(scanner, "load_latest", lambda: None)
    assert R.scope_symbols("scan") == ["SPY"]


# ---------------------------------------------------------------------------
# main — last line, refusal, json, exclude, regained
# ---------------------------------------------------------------------------
def _young(sym="SNDK", start="2026-03-02"):
    return {"symbol": sym, "bars": bars(start=start)}


@pytest.fixture
def world(monkeypatch):
    mu, cl, sndk, out = short_doc("MU"), clean_doc("CLEAN"), _young(), short_doc("OUTSIDER")
    coll = FakeColl([mu, cl, sndk, out])
    fm = final_of(mu, cl, sndk, out)
    monkeypatch.setattr(R, "_now_et", lambda: NOW)
    monkeypatch.setattr(prices, "_get_mongo", lambda: coll)
    monkeypatch.setattr(prices, "grouped_daily", reader(fm), raising=False)
    monkeypatch.setattr(scanner, "load_latest",
                        lambda: {"all_results": [{"symbol": "MU"}, {"symbol": "CLEAN"}, {"symbol": "SNDK"}]})
    full_mu = {"symbol": "MU", "bars": bars(start="2024-12-20")}
    ld = Loader(coll=coll, new_docs={"MU": full_mu, "SNDK": _young()})
    monkeypatch.setattr(prices, "load_prices", ld)
    return {"coll": coll, "load": ld}


def _last(capsys):
    lines = [l for l in capsys.readouterr().out.splitlines() if l.strip()]
    return lines[-1], "\n".join(lines)


def test_main_audit_only_done_and_json(world, capsys, tmp_path):
    js = tmp_path / "a.json"
    rc = R.main(["--json", str(js)])
    last, text = _last(capsys)
    assert rc == 0 and last.startswith("DONE")
    assert "It is not the proof of the code fix" in text
    assert world["load"].calls == []
    assert world["coll"].writes == []
    data = json.loads(js.read_text())
    assert set(data) == {"args", "before", "repair", "after", "still_window_short", "regained_12m", "status"}
    assert data["status"].startswith("DONE")
    assert data["before"]["targets"] == ["MU", "SNDK"]


def test_main_apply_success_regained_and_still_window_short(world, capsys, tmp_path):
    js = tmp_path / "after.json"
    rc = R.main(["--apply", "--sleep", "0", "--json", str(js)])
    last, text = _last(capsys)
    assert rc == 0 and last.startswith("DONE")
    assert "It is not the proof of the code fix" in text
    # NEG a symbol outside the scope is never loaded
    assert [c[0] for c in world["load"].calls] == ["MU", "SNDK"]
    assert all(c[1:] == ("2y", True) for c in world["load"].calls)
    data = json.loads(js.read_text())
    assert data["regained_12m"] == ["MU"]
    # NEG the young listing is still short after the refetch: listed, not regained
    assert data["still_window_short"] == ["SNDK"]
    assert "SNDK" not in data["regained_12m"]
    assert data["after"]["short_12m"] == ["SNDK"]
    assert "MU" not in data["after"]["window_short"]
    assert world["coll"].writes == []


def test_main_exclude_from_second_run(world, capsys, tmp_path):
    js = tmp_path / "after.json"
    assert R.main(["--apply", "--sleep", "0", "--json", str(js)]) == 0
    world["load"].calls.clear()
    world["coll"].docs["MU"] = short_doc("MU")   # MU shortened again
    capsys.readouterr()
    rc = R.main(["--apply", "--sleep", "0", "--exclude-from", str(js)])
    last, _ = _last(capsys)
    assert rc == 0 and last.startswith("DONE")
    assert [c[0] for c in world["load"].calls] == ["MU"]


def test_main_exclude_from_neg_missing_file(world, capsys, tmp_path):
    js = tmp_path / "out.json"
    rc = R.main(["--apply", "--exclude-from", str(tmp_path / "nope.json"), "--json", str(js)])
    last, _ = _last(capsys)
    assert rc != 0 and last.startswith("FAILED")
    assert world["load"].calls == []
    assert json.loads(js.read_text())["status"].startswith("FAILED")


def test_main_exclude_from_neg_missing_key(world, capsys, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"before": {}}))
    rc = R.main(["--apply", "--exclude-from", str(bad)])
    last, _ = _last(capsys)
    assert rc != 0 and last.startswith("FAILED") and "still_window_short" in last
    assert world["load"].calls == []


@pytest.mark.parametrize("when,session", [
    (datetime(2026, 12, 18, 11, 0, tzinfo=ET), "rth"),
    (datetime(2026, 12, 18, 5, 0, tzinfo=ET), "premarket"),
    (datetime(2026, 12, 18, 17, 0, tzinfo=ET), "afterhours"),
])
def test_main_apply_neg_refused_while_open(world, capsys, monkeypatch, tmp_path, when, session):
    monkeypatch.setattr(R, "_now_et", lambda: when)
    js = tmp_path / "r.json"
    rc = R.main(["--apply", "--sleep", "0", "--json", str(js)])
    last, _ = _last(capsys)
    assert rc != 0 and last == f"FAILED refused: session is {session}"
    assert world["load"].calls == []
    assert js.exists()
    # allowed with --allow-open
    rc2 = R.main(["--apply", "--allow-open", "--sleep", "0"])
    last2, _ = _last(capsys)
    assert rc2 == 0 and last2.startswith("DONE")
    assert world["load"].calls


def test_main_apply_allowed_when_closed_weeknight(world, capsys, monkeypatch):
    monkeypatch.setattr(R, "_now_et", lambda: datetime(2026, 12, 18, 21, 0, tzinfo=ET))
    rc = R.main(["--apply", "--sleep", "0"])
    last, _ = _last(capsys)
    assert rc == 0 and last.startswith("DONE")


def test_main_audit_only_not_refused_while_open(world, capsys, monkeypatch):
    monkeypatch.setattr(R, "_now_et", lambda: datetime(2026, 12, 18, 11, 0, tzinfo=ET))
    assert R.main([]) == 0
    assert _last(capsys)[0].startswith("DONE")


def test_main_abort_failed_line(world, capsys, monkeypatch, tmp_path):
    ld = Loader(fail={"MU", "SNDK"})
    monkeypatch.setattr(prices, "load_prices", ld)
    js = tmp_path / "ab.json"
    rc = R.main(["--apply", "--sleep", "0", "--json", str(js)])
    last, _ = _last(capsys)
    assert rc != 0 and last == "FAILED aborted: 1 of 2 refetches failed"
    assert len(ld.calls) == 1
    data = json.loads(js.read_text())
    assert data["repair"]["aborted"] is True and data["after"] is None


def test_main_exception_inside_run_failed_and_json_written(world, capsys, tmp_path):
    world["coll"].raise_on_find = RuntimeError("mongo went away apiKey=SECRET123")
    js = tmp_path / "x.json"
    rc = R.main(["--json", str(js)])
    last, _ = _last(capsys)
    assert rc != 0 and last.startswith("FAILED RuntimeError")
    assert "SECRET123" not in last
    assert js.exists()
    assert json.loads(js.read_text())["status"].startswith("FAILED RuntimeError")


def test_main_neg_no_mongo(world, capsys, monkeypatch):
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    rc = R.main([])
    assert rc != 0 and _last(capsys)[0] == "FAILED no mongo"


def test_main_symbols_override(world, capsys):
    rc = R.main(["--apply", "--sleep", "0", "--symbols", "MU"])
    assert rc == 0
    assert [c[0] for c in world["load"].calls] == ["MU"]


# ---------------------------------------------------------------------------
# source guards
# ---------------------------------------------------------------------------
SRC = Path(R.__file__).read_text()


@pytest.mark.parametrize("needle", ["requests", "_http(", "GROUPED_URL", "apiKey"])
def test_source_guard_no_network_code(needle):
    assert needle not in SRC


@pytest.mark.parametrize("needle", ["update_one", "update_many", "delete_", "insert_", "$set", "$push"])
def test_source_guard_no_mongo_write(needle):
    assert needle not in SRC


def test_source_guard_engines_looked_up_at_call_time():
    for name in ("grouped_daily", "load_prices", "_day_index", "trade_session", "_scrub_key", "_get_mongo"):
        assert f"prices.{name}" in SRC
        assert not re.search(rf"from sepa\.prices import[^\n]*\b{name}\b", SRC)
    assert "It is not the proof of the code fix" in R.PROOF_SENTENCE
    assert "bounce" not in SRC.lower()
