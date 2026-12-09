"""📖 Book lean edge study — the staged CLI (design bookedge rev 2 §3.9, §4 WP-IO). Hermetic: fake requests.get, a fake
read-only Mongo, synthetic bars (tests/conftest.py refuses a real MongoClient). Negatives marked ✗."""
import ast
import hashlib
import json
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from chart_maps.gajjala import store as GS
from daytrading import data as DD
from orderflow import massive_pages as MP
from scripts import book_lean_edge_lib as B
from scripts import book_lean_edge_study as S
from scripts import resiliency_study as RS

ET = B.ET
HERE = Path(__file__).resolve().parents[1]
STUDY = HERE / "scripts" / "book_lean_edge_study.py"
KEY = "SECRETKEY_bookedge_9f3a"
NIGHT = datetime(2026, 12, 9, 1, 0, tzinfo=ET)


# ── fakes ─────────────────────────────────────────────────────────────────────────────────────────────────────────
class Coll:
    def __init__(self, docs, on_find=None):
        self.docs, self.on_find = list(docs), on_find

    def find(self, flt=None, proj=None):
        if self.on_find:
            self.on_find()
        flt = flt or {}
        out = []
        for d in self.docs:
            ok = True
            for k, v in flt.items():
                if isinstance(v, dict) and "$in" in v:
                    ok &= d.get(k) in v["$in"]
                else:
                    ok &= d.get(k) == v
            if ok:
                out.append(dict(d))
        return out

    def find_one(self, flt=None, proj=None):
        r = self.find(flt, proj)
        return r[0] if r else None


def ledger_row(d, sym, kind, at, *, plan="ok", end=None, rang="rth"):
    return {"date": d, "symbol": sym, "kind": kind,
            "alert": {"at": at, "rang": rang, "trigger": 1.0, "stop": 0.95, "r": 0.05, "plan": plan, "thin": False},
            "same": {"entry": "filled", "fill_px": 1.0, "outcome": "win", "target_px": 1.05, "best_pct": 8.0,
                     "close_pct": 3.0, "end_date": end or d}}


def make_db(on_scan=None):
    scan = [{"date": "2026-11-10", "symbol": "AAA", "held": False, "first_qualified_at": datetime(2026, 11, 10, 15, 0),
             "last": {"source": "promo"}},
            {"date": "2026-11-10", "symbol": "CCC", "held": False, "first_qualified_at": datetime(2026, 11, 10, 16, 0)},
            {"date": "2026-11-10", "symbol": "EEE", "held": True},
            {"date": "2026-11-10", "symbol": "LATE", "held": False, "first_qualified_at": datetime(2026, 11, 11, 2, 0)},
            {"date": "2026-12-08", "symbol": "DDD", "held": False, "first_qualified_at": datetime(2026, 12, 8, 15, 0)}]
    post = [{"date": "2026-11-10", "symbol": "FFF"}, {"date": "2026-11-10", "symbol": "AAA"}]
    carry = [{"date": "2026-11-10", "names": {"AAA": {"ah_move_pct": 12.0}}}]
    ledger = [ledger_row("2026-11-10", "AAA", "potential", "2026-11-10T15:30:00+00:00"),
              ledger_row("2026-11-10", "AAA", "potential", "2026-11-10T17:30:00+00:00"),
              ledger_row("2026-11-02", "BBB", "aplus", "2026-11-02T16:00:00+00:00"),
              ledger_row("2026-11-10", "CCC", "potential", "2026-11-10T16:10:00+00:00", plan=None),
              ledger_row("2026-12-08", "CCC", "potential", "2026-12-08T22:00:00+00:00", end="2026-12-09", rang="ah")]
    return {GS.SCAN: Coll(scan, on_scan), GS.POST: Coll(post), GS.AH_CARRY: Coll(carry), GS.LEDGER: Coll(ledger),
            "intraday_cache": Coll([])}


def dump_rows():
    return [{"date": "2026-11-02", "symbol": "AAA", "held": False, "first_qualified_at": "2026-11-02T15:00:00+00:00",
             "max_change_pct": 30.0, "source": "live"},
            {"date": "2026-11-02", "symbol": "AAA", "held": False, "first_qualified_at": "2026-11-02T15:00:00+00:00",
             "max_change_pct": 31.0, "source": "snapshot"},
            {"date": "2026-11-02", "symbol": "BBB", "held": False, "first_qualified_at": "2026-11-02T16:00:00+00:00",
             "source": "snapshot"},
            {"date": "2026-11-10", "symbol": "ZZZ", "held": False, "first_qualified_at": "2026-11-10T16:00:00+00:00",
             "source": "snapshot"}]


def bars(day):
    rows = [("08:00", 0.9, 1.00, 0.9, 0.95, 500), ("09:20", 0.95, 0.98, 0.95, 0.96, 500)]
    t = datetime(day.year, day.month, day.day, 9, 30)
    while t < datetime(day.year, day.month, day.day, 9, 50):
        rows.append((t.strftime("%H:%M"), 0.96, 0.97, 0.94, 0.96, 100))
        t += timedelta(minutes=1)
    for k in range(5):
        rows.append((t.strftime("%H:%M"), 0.96, 1.06, 0.96, 1.05 if k == 4 else 0.97, 100))
        t += timedelta(minutes=1)
    for _k in range(20):
        rows.append((t.strftime("%H:%M"), 1.05, 1.20, 1.04, 1.15, 100))
        t += timedelta(minutes=1)
    rows += [("15:59", 1.1, 1.1, 1.1, 1.1, 1000), ("16:30", 1.1, 1.2, 1.1, 1.2, 500),
             ("19:00", 1.2, 1.25, 1.2, 1.22, 500)]
    idx = [pd.Timestamp(B.et_at(day, hm).replace(tzinfo=None)) for hm, *_r in rows]
    df = pd.DataFrame([{"open": o, "high": h, "low": lo, "close": c, "volume": v} for _hm, o, h, lo, c, v in rows],
                      index=pd.DatetimeIndex(idx))
    return B.normalise_frame(df)


class Resp:
    def __init__(self, body, code=200):
        self.status_code, self._b, self.text = code, body, ""

    def json(self):
        return self._b


class FakeQuotes:
    """requests.get stand-in: a few quotes inside [gte, lt) incl. a locked and a crossed row; counts in-flight."""

    def __init__(self, *, truncate_first=False, fail_symbol=None, raise_with_key=False, delay=0.0):
        self.lock = threading.Lock()
        self.inflight = self.max_inflight = self.calls = 0
        self.truncate_first, self.fail_symbol, self.raise_with_key, self.delay = truncate_first, fail_symbol, \
            raise_with_key, delay
        self.symbols = []

    def __call__(self, url, params=None, timeout=None):
        with self.lock:
            self.inflight += 1
            self.calls += 1
            self.max_inflight = max(self.max_inflight, self.inflight)
            self.symbols.append(url.rsplit("/", 1)[-1])
        try:
            if self.delay:
                time.sleep(self.delay)
            if self.raise_with_key:
                raise RuntimeError(f"boom {url}?apiKey={KEY}")
            if self.fail_symbol and url.endswith(self.fail_symbol):
                return Resp({}, 500)
            p = params or {}
            if "timestamp.gte" not in p:
                return Resp({"results": [], "next_url": None})
            g, lt = int(p["timestamp.gte"]), int(p["timestamp.lt"])
            n = 6
            res = []
            for i in range(n):
                ts = g + (lt - g) * i // n
                bid, ask = (1.0, 1.0) if i == 2 else (1.01, 1.0) if i == 3 else (1.0, 1.01)
                res.append({"sip_timestamp": ts, "bid_price": bid, "ask_price": ask, "bid_size": 100 * (i + 1),
                            "ask_size": 300, "participant_timestamp": ts})
            nxt = f"https://api.massive.com/v3/quotes/X?cursor=abc&apiKey={KEY}" if self.truncate_first else None
            return Resp({"results": res, "next_url": nxt})
        finally:
            with self.lock:
                self.inflight -= 1


@pytest.fixture
def env(tmp_path, monkeypatch):
    import pymongo.collection as PC
    import requests
    saved = {m: getattr(PC.Collection, m) for m in RS.WRITE_METHODS if hasattr(PC.Collection, m)}
    monkeypatch.setattr(RS, "ATTEMPTED", [])
    dump = tmp_path / "scan.json"
    dump.write_text(json.dumps(dump_rows()))
    monkeypatch.setattr(B, "DUMP_SHA256", hashlib.sha256(dump.read_bytes()).hexdigest())
    db = make_db()
    monkeypatch.setattr(S, "_open_db", lambda: db)
    monkeypatch.setattr(S, "_load_day", lambda sym, day: bars(B.as_date(day)))
    monkeypatch.setattr(S, "_splits", lambda sym, since: [])
    monkeypatch.setattr(S, "_floats", lambda syms: {s: {"shares": 1e7} for s in syms})
    monkeypatch.setattr(S, "_stocks_key", lambda: KEY)
    monkeypatch.setattr(DD, "_MONGO", {"pid": None, "coll": None})
    fq = FakeQuotes()
    monkeypatch.setattr(requests, "get", fq)
    out = tmp_path / "out"
    ns = {"out": out, "dump": dump, "db": db, "fq": fq, "tmp": tmp_path,
          "base": ["--out", str(out), "--work-root", str(HERE)]}
    yield ns
    for m, f in saved.items():
        setattr(PC.Collection, m, f)


def run(env, *args, now=NIGHT):
    return S.main(list(args) + env["base"], now=now)


def cohort(env, *extra, now=NIGHT):
    return run(env, "cohort", "--scan-dump", str(env["dump"]), *extra, now=now)


# ── guards ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_refusal_window_exit_75_and_no_request(env):
    """✗ 09:00 ET start → exit 75, no request made; 08:59 runs."""
    assert cohort(env, now=datetime(2026, 12, 9, 9, 0, tzinfo=ET)) == B.EXIT_REFUSED
    assert env["fq"].calls == 0 and not env["out"].exists()
    assert cohort(env, now=datetime(2026, 12, 9, 8, 59, tzinfo=ET)) == 0


def test_clock_crossing_0900_mid_pull_checkpoints(env):
    """✗ the clock crossing 09:00 mid-run checkpoints (rows written so far kept) and exits 75."""
    assert cohort(env) == 0
    ticks = iter([datetime(2026, 12, 9, 8, 58, tzinfo=ET), datetime(2026, 12, 9, 8, 59, tzinfo=ET)] +
                 [datetime(2026, 12, 9, 9, 1, tzinfo=ET)] * 50)
    rc = run(env, "pull", now=lambda: next(ticks))
    assert rc == B.EXIT_REFUSED
    done = S._read_jsonl(env["out"] / "pull_a.jsonl")
    assert len(done) == 1
    assert run(env, "pull") == 0
    assert len(S._read_jsonl(env["out"] / "pull_a.jsonl")) == 5


def test_block_writes_first_and_planted_write_exits_4(env, monkeypatch):
    """block_writes runs before the first Mongo handle; ✗ a planted update_one → exit 4."""
    order = []
    real = RS.block_writes
    monkeypatch.setattr(RS, "block_writes", lambda: (order.append("block"), real())[1])
    monkeypatch.setattr(S, "_open_db", lambda: (order.append("db"), env["db"])[1])
    assert cohort(env) == 0
    assert order[:2] == ["block", "db"]

    import pymongo.collection as PC

    def plant():
        PC.Collection.update_one(object(), {}, {})
    env["db"][GS.SCAN].on_find = plant
    for f in env["out"].glob("*"):
        f.unlink()
    assert cohort(env) == B.EXIT_WRITE


def test_source_has_no_write_verbs_or_writers():
    """AST: no write verb call, no load_intraday / GajjalaStore / ensure_indexes reference."""
    tree = ast.parse(STUDY.read_text())
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | \
        {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    for bad in ("load_intraday", "GajjalaStore", "ensure_indexes", "_mongo_put_day") + tuple(RS.WRITE_METHODS):
        assert bad not in names, bad


def test_exit_5_when_depth_not_under_work(env):
    """✗ exit 5 when orderflow.depth is not loaded from the worktree mount."""
    assert S.main(["cohort", "--scan-dump", str(env["dump"]), "--out", str(env["out"]), "--work-root", "/work"],
                  now=NIGHT) == B.EXIT_ENGINE


# ── the pull ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_compact_keeps_sizes_and_degenerate_rows():
    """compact keeps both sizes and ✗ keeps a locked and a crossed row (unlike quotes.fetch_quotes)."""
    df = S.compact([{"sip_timestamp": 1, "bid_price": 1.0, "ask_price": 1.0, "bid_size": 100, "ask_size": 200},
                    {"sip_timestamp": 2, "bid_price": 1.01, "ask_price": 1.0, "bid_size": 100, "ask_size": 200},
                    {"sip_timestamp": 3, "bid_price": None, "ask_price": 1.0, "bid_size": 100}])
    assert list(df.columns) == list(S.COMPACT_COLS) and len(df) == 3
    assert df["bid_size"].tolist() == [100, 100, 100] and df["ask_size"].iloc[1] == 200


def test_page_budget_by_name():
    """AST: the pull names Q.QUOTE_PAGES_PER_WINDOW, Q.QUOTE_PAGE_LIMIT and MP.FETCH_WORKERS."""
    src = STUDY.read_text()
    for name in ("Q.QUOTE_PAGES_PER_WINDOW", "Q.QUOTE_PAGE_LIMIT", "MP.FETCH_WORKERS", "MP.fetch_windowed"):
        assert name in src


def test_inflight_never_above_fetch_workers(env):
    """✗ total requests in flight never above FETCH_WORKERS (counted in the fake)."""
    env["fq"].delay = 0.01
    assert cohort(env) == 0
    assert run(env, "pull") == 0
    assert 0 < env["fq"].max_inflight <= MP.FETCH_WORKERS


def test_key_never_leaks(env, caplog, monkeypatch):
    """✗ the API key never appears in a log line, a JSONL row or the artefact (planted in an exception and a
    next_url)."""
    import requests
    assert cohort(env) == 0
    caplog.set_level("DEBUG")
    monkeypatch.setattr(requests, "get", FakeQuotes(raise_with_key=True))
    assert run(env, "pull") == 0
    monkeypatch.setattr(requests, "get", FakeQuotes(truncate_first=True))
    assert run(env, "placebo") == 0
    assert run(env, "analyze", "--draws", str(RS.SHUFFLE_DRAWS)) == 0
    blob = caplog.text + "".join(p.read_text() for p in env["out"].rglob("*") if p.is_file() and p.suffix != ".npz")
    assert KEY not in blob


def test_resume_skips_done_and_records_failures(env, monkeypatch):
    """A second pull skips done units and re-asks ONLY the unit whose windows failed (HTTP, 2026-12-09 repair);
    ✗ a failed window is recorded, never silently filled; a third pull asks nothing."""
    import requests
    assert cohort(env) == 0
    monkeypatch.setattr(requests, "get", FakeQuotes(fail_symbol="CCC"))
    assert run(env, "pull") == 0
    rows = S._read_jsonl(env["out"] / "pull_a.jsonl")
    ccc = [r for r in rows if r["symbol"] == "CCC"]
    assert ccc and all(m["status"] == "http" for m in ccc[0]["meta"])
    assert ccc[0]["features"]["AH_L60"] == {"failed": True}
    fq = FakeQuotes()
    monkeypatch.setattr(requests, "get", fq)
    assert run(env, "pull") == 0
    assert fq.calls > 0 and set(fq.symbols) == {"CCC"}
    rows2 = S._read_jsonl(env["out"] / "pull_a.jsonl")
    assert len(rows2) == len(rows) + 1 and all(m["status"] == "ok" for m in rows2[-1]["meta"])
    fq3 = FakeQuotes()
    monkeypatch.setattr(requests, "get", fq3)
    assert run(env, "pull") == 0
    assert fq3.calls == 0


def test_carry_only_from_an_ok_untruncated_lead_window():
    """[C9] ✗ a truncated lead-in window → carried_in False; an ok one → True."""
    sw = B.session_windows(date(2026, 11, 10), date(2026, 11, 11))

    def w(gte, lt, status="ok", trunc=False, rows=True):
        ts = np.array([gte + (lt - gte) // 2], dtype=np.int64) if rows else np.zeros(0, dtype=np.int64)
        one = np.ones(len(ts))
        return {"status": status, "truncated": trunc, "n_rows": len(ts), "pages": 0, "n_429": 0, "n_no_ts": 0,
                "gte": gte, "lt": lt, "ts": ts, "bid": one, "ask": one * 1.01, "bsz": one * 300, "asz": one * 100}
    pulled = {"windows": [w(*sw["pulled"][0]), w(*sw["pulled"][1], rows=False), w(*sw["pulled"][2]),
                          w(*sw["pulled"][3])]}
    f = S.q4_features(pulled, sw)
    assert f["AH_L60"]["carried_in"] is True and f["AH_L60__nc"]["carried_in"] is False
    pulled["windows"][0] = w(*sw["pulled"][0], status="truncated", trunc=True)
    assert S.q4_features(pulled, sw)["AH_L60"]["carried_in"] is False


# ── cohort ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_cohort_counts_merge_and_exclusions(env):
    """[C4] a doubled dump row → one unit; D1 from the house calendar; ✗ D = 2026-12-08 excluded; held dropped and
    counted; ✗ a dump date the live collection holds is NOT read from the dump."""
    assert cohort(env) == 0
    done = json.loads((env["out"] / "cohort_done.json").read_text())
    ta = done["tier_a"]
    assert ta["dump_rows"] == 4 and ta["dump_unique"] == 3 and ta["dump_dupes_collapsed"] == 1
    assert ta["dump_used"] == 2 and ta["live_used"] == 4 and ta["n_units"] == 6
    assert ta["held_dropped"] == 1 and ta["n_after_held"] == 5
    rows = S._read_jsonl(env["out"] / "cohort_a.jsonl")
    keys = {(r["date"], r["symbol"]) for r in rows}
    assert ("2026-12-08", "DDD") not in keys and ("2026-11-10", "ZZZ") not in keys
    assert {r["d1"] for r in rows} == {"2026-11-03", "2026-11-11"}


def test_doubled_key_after_merge_and_dump_sha(env, monkeypatch):
    """✗ a doubled key surviving the merge → exit 3; ✗ a dump sha mismatch → exit 3."""
    real = B.cohort_units

    def doubled(rows):
        u, c = real(rows)
        return u + u[:1], c
    monkeypatch.setattr(B, "cohort_units", doubled)
    assert cohort(env) == B.EXIT_SHA
    monkeypatch.setattr(B, "cohort_units", real)
    monkeypatch.setattr(B, "DUMP_SHA256", "0" * 64)
    assert cohort(env) == B.EXIT_SHA


def test_listed_after_cut_and_tags(env):
    """[C11] ✗ a unit first listed after the cut is marked listed_after_cut (out of that cell); promo tag from the live
    doc only (absent → None on dump dates); controls never read gajjala_scan.last.*."""
    assert cohort(env) == 0
    rows = {(r["date"], r["symbol"]): r for r in S._read_jsonl(env["out"] / "cohort_a.jsonl")}
    assert rows[("2026-11-10", "LATE")]["listed"]["ah"] == "listed_after_cut"
    assert rows[("2026-11-10", "LATE")]["listed"]["pm"] is None
    assert rows[("2026-11-10", "AAA")]["tags"]["promo"] is True
    assert rows[("2026-11-02", "AAA")]["tags"]["promo"] is None
    assert rows[("2026-11-10", "AAA")]["tags"]["ah_carry"] is True
    assert rows[("2026-11-10", "AAA")]["controls"]["reg_close"] == 1.1
    assert set(rows[("2026-11-10", "AAA")]["controls"]) <= set(B.CONTROL_KEYS)


def test_tier_b_frozen_and_never_pulled(env):
    """[C8] cohort writes cohort_b.jsonl (membership only) and ✗ makes no quote request; ✗ pull --tier A never
    touches a Tier B unit."""
    assert cohort(env) == 0
    tb = S._read_jsonl(env["out"] / "cohort_b.jsonl")
    assert [(r["date"], r["symbol"]) for r in tb] == [("2026-11-10", "FFF")]
    assert env["fq"].calls == 0
    assert run(env, "pull") == 0
    assert "FFF" not in env["fq"].symbols


def test_q2_rings_first_per_key_pending_and_no_plan(env):
    """[P1] ✗ a ring playing after the freeze is pending; ✗ a second ring of the same key is not a unit; no plan
    dropped; alert.at strings parse to aware UTC."""
    assert cohort(env) == 0
    q2 = json.loads((env["out"] / "cohort_done.json").read_text())["q2"]
    assert q2["pending_dropped"] == 1 and q2["no_plan_dropped"] == 1 and q2["rings"] == 2
    rings = S._read_jsonl(env["out"] / "cohort_q2.jsonl")
    aaa = [r for r in rings if r["symbol"] == "AAA"]
    assert len(aaa) == 1 and aaa[0]["at"] == "2026-11-10T15:30:00+00:00"
    assert len(aaa[0]["random_minutes"]) == B.Q2_PLACEBO_DRAWS


def test_limit_dates_is_a_stride():
    assert S._stride(list(range(40)), 2) == [10, 30]
    assert S._stride(list(range(5)), None) == list(range(5))


# ── analyze / verify / render ─────────────────────────────────────────────────────────────────────────────────────
def full(env):
    assert cohort(env) == 0
    for st in ("pull", "placebo", "pull-q2", "pull-q1"):
        assert run(env, st) == 0, st


def test_smoke_prints_smoke_and_verify_render_refuse(env):
    """[P3] ✗ analyze --draws 200 writes smoke: true and SMOKE in every word; ✗ verify / render on it → exit 6."""
    full(env)
    assert run(env, "analyze", "--draws", str(RS.SHUFFLE_DRAWS)) == 0
    art = json.loads((env["out"] / "measured.json").read_text())
    assert art["smoke"] is True
    assert {v["word"] for v in art["verdicts"].values()} == {B.SMOKE_WORD}
    for q in ("q4", "q5", "q2"):
        assert all(c["word"] == B.SMOKE_WORD for c in art[q]["primary"].values())
    assert set(art) == set(B.MEASURED_KEYS)
    assert run(env, "verify") == B.EXIT_SMOKE
    assert run(env, "render") == B.EXIT_SMOKE


def test_full_draws_need_the_prereg_sha_and_verify_reproduces(env, monkeypatch):
    """analyze with a wrong --prereg-sha → exit 3; with the right one, verify reproduces every cell, gate and word."""
    full(env)
    pre = env["tmp"] / "prereg.md"
    pre.write_text("frozen prereg")
    sha = hashlib.sha256(pre.read_bytes()).hexdigest()
    assert run(env, "analyze", "--prereg", str(pre), "--prereg-sha", "0" * 64) == B.EXIT_SHA
    assert run(env, "analyze", "--prereg", str(pre)) == B.EXIT_SHA
    monkeypatch.setattr(RS, "DRAWS_DEFAULT", RS.DRAWS_DEFAULT)
    assert run(env, "analyze", "--prereg", str(pre), "--prereg-sha", sha) == 0
    art = json.loads((env["out"] / "measured.json").read_text())
    assert art["smoke"] is False and art["prereg_sha256"] == sha
    assert art["q2"]["by_kind"]["aplus"]["word"] == "TOO_SMALL"
    assert all(w in B.WORDS for w in art["verdicts"]["Q4"]["cells"].values())
    assert run(env, "verify") == 0
    assert run(env, "render") == 0
    assert (env["out"] / "render.md").read_text() == B.render(art)


def test_drop_table_sums(env):
    """[C13] by_feature_tercile (+ unread) sums to counts_by_cell per reason and cell."""
    full(env)
    assert run(env, "analyze", "--draws", str(RS.SHUFFLE_DRAWS)) == 0
    dr = json.loads((env["out"] / "measured.json").read_text())["dropped"]
    for cid, reasons in dr["counts_by_cell"].items():
        for reason, n in reasons.items():
            assert sum(dr["by_feature_tercile"][cid][reason]) + dr["by_feature_tercile_unread"][cid][reason] == n
    assert "listed_after_cut" in dr["counts_by_cell"]["Q4-AH"]


def test_transport_error_requeued_once_then_recorded(env, monkeypatch):
    """A unit whose window failed in transport is re-queued once at the end (an HTTP failure too, 2026-12-09)."""
    import requests
    assert cohort(env) == 0
    seen = {"n": 0}
    good = FakeQuotes()

    def flaky(url, params=None, timeout=None):
        if url.endswith("/BBB") and seen["n"] == 0:
            seen["n"] += 1
            raise TimeoutError("read timed out")
        return good(url, params=params, timeout=timeout)
    monkeypatch.setattr(requests, "get", flaky)
    assert run(env, "pull") == 0
    st = json.loads((env["out"] / "pull_a_done.json").read_text())
    assert st["requeued"] == 1
    bbb = [r for r in S._read_jsonl(env["out"] / "pull_a.jsonl") if r["symbol"] == "BBB"]
    assert len(bbb) == 1 and all(m["status"] == "ok" for m in bbb[0]["meta"])
    assert S._retryable({"meta": [{"status": "http"}]}) is True          # 2026-12-09: a 503 is re-asked once


# ── 2026-12-09 audit repairs ──────────────────────────────────────────────────────────────────────────────────────
def test_placebo_session_excludes_a_member_next_day():
    """✗ a prior session whose NEXT market day is a Tier A member day is never the placebo (its pre-market window is
    read on that member day, §3.7); ✗ the session right before D (next day = D) is never picked; a session that
    is clean on both days is."""
    mem = {f"S{i}": {"2026-11-10", "2026-11-05"} for i in range(200)}
    picks = {S._placebo_session("2026-11-10", s, mem, "2026-11-01") for s in mem}
    assert picks and None not in picks
    assert picks.isdisjoint({"2026-11-09", "2026-11-04", "2026-11-05", "2026-11-10"})
    assert picks <= {"2026-11-06", "2026-11-03", "2026-11-02"}
    every = {"Z": {"2026-11-10", "2026-11-06", "2026-11-05", "2026-11-04", "2026-11-03", "2026-11-02"}}
    assert S._placebo_session("2026-11-10", "Z", every, "2026-11-02") is None


def test_placebo_plan_rederives_and_ignores_stale_rows(env, monkeypatch):
    """Stage placebo and the analysis read the RE-DERIVED session, never the stored one; ✗ a placebo row pulled on a
    stale session is ignored by the frame even when it is the last row written."""
    assert cohort(env) == 0
    path = env["out"] / "cohort_a.jsonl"
    rows = S._read_jsonl(path)
    plan = S._placebo_plan(rows, S._cohort_span(env["out"]))
    key = ("2026-11-10", "AAA")
    good = plan[key][0]
    assert good and good != "2026-11-09"
    for r in rows:
        if (r["date"], r["symbol"]) == key:
            r["placebo_session"] = "2026-11-09"
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    assert run(env, "pull") == 0
    assert run(env, "placebo") == 0
    aaa = [r for r in S._read_jsonl(env["out"] / "placebo.jsonl") if (r["date"], r["symbol"]) == key]
    assert [r["session"] for r in aaa] == [good]
    stale = dict(aaa[0], session="2026-11-09",
                 features={w: dict(f, lean_tw=0.999) for w, f in aaa[0]["features"].items()})
    S._append(env["out"] / "placebo.jsonl", stale)
    A = S.tier_a_frame(env["out"])
    row = A[(A["date"] == key[0]) & (A["symbol"] == key[1])].iloc[0]
    assert bool(row["has_placebo"]) and row["P.AH_L60.lean_tw"] != 0.999
    fq = FakeQuotes()
    import requests
    monkeypatch.setattr(requests, "get", fq)
    assert run(env, "placebo") == 0
    assert fq.calls == 0


def test_http_failed_placebo_rows_are_requeued_then_repulled_on_resume(env, monkeypatch):
    """A 5xx placebo window is re-queued once in the run; ✗ a row still failed after that is NOT done: the next run
    re-asks only that unit, and the frame reads the good row."""
    import requests
    assert cohort(env) == 0
    assert run(env, "pull") == 0
    monkeypatch.setattr(requests, "get", FakeQuotes(fail_symbol="AAA"))
    assert run(env, "placebo") == 0
    assert json.loads((env["out"] / "placebo_done.json").read_text())["requeued"] >= 1
    bad = [r for r in S._read_jsonl(env["out"] / "placebo.jsonl") if r["symbol"] == "AAA"]
    assert bad and all(S._retryable(r) for r in bad)
    fq = FakeQuotes()
    monkeypatch.setattr(requests, "get", fq)
    assert run(env, "placebo") == 0
    assert fq.calls > 0 and set(fq.symbols) == {"AAA"}
    A = S.tier_a_frame(env["out"])
    aaa = A[(A["symbol"] == "AAA") & A["has_placebo"]]
    assert len(aaa) == len(bad) and aaa["P.AH_L60.share_time_valid"].gt(0).all()


def test_truncated_window_is_dropped_and_counted(env):
    """✗ a unit whose window stopped at the page budget (missing its end) is dropped as `truncated` from the cells
    reading that window and counted; it stays in the cells reading its other windows; ✗ a truncated PLACEBO window
    gives no placebo feature."""
    full(env)
    A0 = S.tier_a_frame(env["out"])
    d0 = S.cell_frame(A0, "Q4-PM")
    kept = d0[d0["drop"].isna()]
    assert len(kept)
    tgt = (kept.iloc[0]["date"], kept.iloc[0]["symbol"])
    for name in ("pull_a.jsonl", "placebo.jsonl"):
        path = env["out"] / name
        rows = S._read_jsonl(path)
        for r in rows:
            if (r["date"], r["symbol"]) == tgt:
                r["features"]["PM"]["truncated"] = True
        path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    A = S.tier_a_frame(env["out"])
    pm, ah = S.cell_frame(A, "Q4-PM"), S.cell_frame(A, "Q4-AH")
    sel = (A["date"] == tgt[0]) & (A["symbol"] == tgt[1])
    assert list(pm.loc[sel, "drop"]) == ["truncated"]
    assert np.isnan(pm.loc[sel, "xp"]).all()
    assert (pm.loc[~sel, "drop"] != "truncated").all()
    assert (ah.loc[sel, "drop"] != "truncated").all()
    assert "truncated" in B.DROP_REASONS
    assert run(env, "analyze", "--draws", str(RS.SHUFFLE_DRAWS)) == 0
    dr = json.loads((env["out"] / "measured.json").read_text())["dropped"]
    assert dr["counts_by_cell"]["Q4-PM"].get("truncated") == 1
    assert dr["counts_by_cell"]["Q4-AH"].get("truncated", 0) == 0


def test_pull_block_counts_windows_and_page_turns(env):
    """✗ no `pages` key (it summed page TURNS); `windows` = 4 per Tier A unit, `page_turns` beside it."""
    full(env)
    assert run(env, "analyze", "--draws", str(RS.SHUFFLE_DRAWS)) == 0
    pl = json.loads((env["out"] / "measured.json").read_text())["pull"]
    assert "pages" not in pl
    assert pl["windows"] == len(B.WINDOW_NAMES) * pl["units_done"] and pl["windows"] > 0
    assert pl["page_turns"] == 0
    assert pl["sampled"]["placebo_rows_superseded"] == 0


def test_verify_independent_reread_catches_a_wiring_error(env, monkeypatch):
    """verify's determinism re-run cannot see a wiring error (both runs share it); ✗ the independent re-read does:
    a cell frame that silently loses a unit → exit 1 with `n.units` named; ✗ a hand-edited word → `.word` named;
    the clean run agrees on all three lean cells."""
    full(env)
    pre = env["tmp"] / "prereg.md"
    pre.write_text("frozen prereg")
    sha = hashlib.sha256(pre.read_bytes()).hexdigest()
    args = ("analyze", "--prereg", str(pre), "--prereg-sha", sha)
    assert run(env, *args) == 0 and run(env, "verify") == 0
    vd = json.loads((env["out"] / "verify_done.json").read_text())
    assert vd["ok"] and vd["independent"]["mismatches"] == []
    assert vd["independent"]["cells_recomputed"] == list(S.INDEPENDENT_CELLS)
    real = S.cell_frame

    def lossy(A, cid, **kw):
        d = real(A, cid, **kw)
        if cid == "Q4-AH" and kw.get("feat") is None:
            i = d.index[d["drop"].isna()][0]
            d.loc[i, "drop"] = "no_valid_quote"
        return d
    monkeypatch.setattr(S, "cell_frame", lossy)
    assert run(env, *args) == 0
    assert run(env, "verify") == 1
    vd = json.loads((env["out"] / "verify_done.json").read_text())
    assert vd["mismatched_keys"] == [] and "Q4-AH.n.units" in vd["independent"]["mismatches"]
    monkeypatch.setattr(S, "cell_frame", real)
    assert run(env, *args) == 0
    art = json.loads((env["out"] / "measured.json").read_text())
    art["q4"]["primary"]["Q4-PM"]["word"] = "EDGE" if art["q4"]["primary"]["Q4-PM"]["word"] != "EDGE" else "NULL"
    (env["out"] / "measured.json").write_text(json.dumps(art))
    assert run(env, "verify") == 1
    assert "Q4-PM.word" in json.loads((env["out"] / "verify_done.json").read_text())["independent"]["mismatches"]
