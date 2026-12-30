"""short_term_cross/build.py (spec st_cross rev 2 §3.9, WP-3, 2026-12-30). Synthetic bars, sockets refused, no store."""
from __future__ import annotations

import json
import socket
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from short_term_cross import build as B
from short_term_cross import engine as E
from tests import test_short_term_cross_engine_2026_12_30 as EN

BACKEND = Path(__file__).resolve().parents[1]
D = date(2026, 12, 29)
SESSIONS = [date.fromordinal(int(x)) for x in B.market_days(date(2025, 6, 2), D)]
CLOSED_AT = datetime(2026, 12, 29, 22, 0, tzinfo=timezone.utc).timestamp()
GROUPS = {**{s: "28" for s in ("ZZTA", "ZZTE", "ZZP1", "ZZP2", "ZZP3", "ZZP4")}, "ZZTB": "73", "ZZTD": "36", "ZZSH": "shell"}


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("a test reached for a socket")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    path = tmp_path / "groups.json"
    path.write_text(json.dumps(GROUPS))
    monkeypatch.setattr(B, "GROUPS", path)
    monkeypatch.setattr(B, "CUTPOINTS", tmp_path / "cutpoints.json")


# ── a small world ───────────────────────────────────────────────────────────────────────────────────────────────
def cut(b, n):
    return [np.asarray(x[:n], dtype=float) for x in b]


def frame(b, days=None):
    days = SESSIONS[-len(b[3]):] if days is None else days
    return pd.DataFrame(dict(zip(("open", "high", "low", "close", "volume"), b)), index=pd.DatetimeIndex([pd.Timestamp(d) for d in days]))


def meta(b, days=None, cached_at=CLOSED_AT):
    return {"frame": frame(b, days), "cached_at": cached_at}


def flat(n=120, price=50.0, volume=1e6):
    return [np.full(n, price) for _ in range(4)] + [np.full(n, volume)]


def slow_rise():
    return [np.concatenate([x[:80], x[79] * np.cumprod(np.full(9, 1.0025))]) for x in EN.bars()[:4]] + [np.full(89, 1e5)]


CASES = {"ZZTA": cut(EN.bars(), EN.CROSS + 2), "ZZTB": cut(EN.bars(), EN.CROSS), "ZZTC": cut(EN.bars(), EN.CROSS + 4),
         "ZZTD": EN.bars(after=2), "ZZTE": slow_rise()}


def world(**more):
    """The five names of the served fixture, four flat names of industry 28 and a flat QQQ."""
    return {**{s: meta(b) for s, b in CASES.items()}, **{f"ZZP{k}": meta(flat()) for k in range(1, 5)}, "QQQ": meta(flat()), **more}


def source(symbols, *, excluded=6, unknown=0):
    return {"all_results": [{"symbol": s} for s in symbols],
            "bnf_coverage": {"cached_symbols": len(symbols) + excluded + unknown, "excluded_type": excluded, "unknown_type": unknown}}


def run(frames=None, *, symbols=None, as_of=D, splits=None, names=None, **k):
    frames = world() if frames is None else frames
    symbols = sorted(set(symbols or ()) | set(frames) - {"QQQ"})
    fns = dict(universe_fn=lambda: source(symbols), frames_fn=lambda want: dict(frames), splits_fn=lambda want: splits or {},
               names_fn=lambda want: names or {})
    return B.build(as_of, **{**fns, **k})


def rows(entry):
    return {r["symbol"]: r for r in entry["rows"]}


def plain(x):
    from chart_maps.luk.sector_undercuts_build import _plain
    return json.loads(json.dumps(_plain(x), allow_nan=False))


# ── the served rows are the fixture's ───────────────────────────────────────────────────────────────────────────
class Always(dict):
    def __init__(self, x):
        super().__init__()
        self.x = x

    def get(self, *_a):
        return self.x


@pytest.mark.parametrize("which", ["ready", "ready_with_cuts"])
def test_a_row_is_the_served_fixture_row(which):
    want = json.loads(EN.FIXTURE.read_text(encoding="utf-8"))[which]["rows"]
    c = EN.CUTS if which == "ready_with_cuts" else None
    qqq, med = {"ZZTB": None, "ZZTD": 5.0}, {"ZZTE": -3.0}
    got = []
    sessions = B.market_days(SESSIONS[0], D)
    for s, b in CASES.items():
        f = frame(b)
        n = B.name_of(f, [t.date() for t in f.index], sessions)
        g = GROUPS.get(s)
        got.append(B.row_of(s, n, B.crosses_of(n), g, Always(qqq.get(s, 1.0)), Always({g: med.get(s, 2.0)} if g else {}), c))
    got.sort(key=B.order_key)
    named = {r["symbol"]: r["name"] for r in want}
    EN._same(plain([dict(r, name=named[r["symbol"]]) for r in got]), want)


def test_the_whole_build_lists_the_five_and_counts_them():
    out = run(names={"ZZTA": "Synthetic Alpha", "ZZTC": ""})
    assert set(rows(out)) == set(CASES) and out["as_of"] == "2026-12-29" and out["index_ok"] is True
    assert out["params"] == json.loads(EN.FIXTURE.read_text())["ready"]["params"]
    c = out["counts"]
    assert list(c) == list(json.loads(EN.FIXTURE.read_text())["ready"]["counts"])
    assert list(c["dropped"]) == list(json.loads(EN.FIXTURE.read_text())["ready"]["counts"]["dropped"])
    assert (c["scanned"], c["listed"], c["x930"], c["x921"], c["pullback"], c["no_industry"]) == (15, 5, 4, 4, 1, 1)
    assert rows(out)["ZZTA"]["name"] == "Synthetic Alpha" and rows(out)["ZZTC"]["name"] is None and rows(out)["ZZTB"]["name"] is None
    assert [r["symbol"] for r in out["rows"]] == [r["symbol"] for r in sorted(out["rows"], key=B.order_key)]
    assert datetime.fromisoformat(out["built_at"]).utcoffset() in (timedelta(hours=-5), timedelta(hours=-4))


def test_every_name_scanned_is_listed_dropped_or_has_no_recent_cross():
    out = run()
    assert out["counts"]["scanned"] == out["counts"]["listed"] + sum(out["counts"]["dropped"].values()) + 4      # the flat ones


def test_the_industry_median_is_of_the_cross_day_and_needs_five_names():
    out = rows(run())
    alpha = CASES["ZZTA"][3]
    own = 100 * (alpha[EN.CROSS] / alpha[EN.CROSS - 21] - 1)
    assert out["ZZTA"]["at_cross"]["vs_qqq"] == pytest.approx(own)
    assert out["ZZTA"]["at_cross"]["vs_industry"] == pytest.approx(own)       # six names, four of them flat: the median is 0
    assert out["ZZTB"]["at_cross"]["vs_industry"] is None and out["ZZTD"]["at_cross"]["vs_industry"] is None      # one name each
    few = {s: m for s, m in world().items() if s not in ("ZZP1", "ZZP2")}
    assert rows(run(few))["ZZTA"]["at_cross"]["vs_industry"] is None


def test_a_name_that_is_stale_today_still_counts_in_the_median_of_its_own_days():
    f = world()
    for s in ("ZZP1", "ZZP2"):
        f[s] = meta(flat(), SESSIONS[-121:-1])                   # no bar on D, but one on the cross day
    out = run(f)
    assert out["counts"]["dropped"]["stale"] == 2
    assert rows(out)["ZZTA"]["at_cross"]["vs_industry"] is not None


def test_NEG_a_name_that_did_not_count_on_the_cross_day_is_not_in_the_median():
    thin = meta(flat(volume=1e3))
    assert rows(run(world(ZZP1=thin, ZZP2=thin)))["ZZTA"]["at_cross"]["vs_industry"] is None


# ── NEGATIVES ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("why, sym, got, splits", [
    ("no_bars", "ZZX1", None, None),
    ("stale", "ZZX1", meta(CASES["ZZTA"], SESSIONS[-EN.CROSS - 3:-1]), None),
    ("shell", "ZZSH", meta(CASES["ZZTA"]), None),
    ("price", "ZZX1", meta([x * 0.005 for x in CASES["ZZTA"][:4]] + [CASES["ZZTA"][4] * 1000]), None),
    ("dollar_volume", "ZZX1", meta(CASES["ZZTA"][:4] + [CASES["ZZTA"][4] / 100]), None),
    ("short", "ZZX1", meta(flat(40)), None),
])
def test_NEG_a_dropped_name_is_counted_and_never_listed(why, sym, got, splits):
    base = run()["counts"]["dropped"]
    f = world(**({sym: got} if got else {}))
    out = run(f, symbols=[sym], splits=splits)
    assert out["counts"]["dropped"] == {**base, why: base[why] + 1} and sym not in rows(out)


def test_NEG_a_name_whose_bars_miss_a_split_is_counted_and_never_listed():
    b = [x.copy() for x in CASES["ZZTA"]]
    for x in b[:4]:
        x[:50] = x[:50] * 2                                      # a filed 2-for-1 the saved bars do not carry
    filed = {"ZZX1": [{"execution_date": SESSIONS[-len(b[3]) + 50].isoformat(), "split_from": 1, "split_to": 2}]}
    out = run(world(ZZX1=meta(b)), splits=filed)
    assert out["counts"]["dropped"]["split_unreadable"] == 1 and "ZZX1" not in rows(out)


def test_NEG_a_gap_restarts_the_series_and_makes_no_cross():
    b, n = CASES["ZZTA"], len(CASES["ZZTA"][3])
    days = SESSIONS[-n - 30:-50] + SESSIONS[-20:]                # 30 sessions without a print, 20 bars before the end
    out = run(world(ZZX1=meta(b, days)))
    assert out["counts"]["dropped"]["short"] == 1 and "ZZX1" not in rows(out)
    long = [np.concatenate([np.full(30, x[0]), x]) for x in b]
    listed = run(world(ZZX1=meta(long, SESSIONS[-n - 60:-n - 30] + SESSIONS[-n:])))
    assert listed["counts"]["restarted"] == 1 and rows(listed)["ZZX1"]["crosses"]["x930"]["ago"] == 1


def test_NEG_a_cross_that_was_lost_or_is_old_is_not_listed():
    down = [np.concatenate([x, x[-1] * np.cumprod(np.full(12, 0.98))]) for x in CASES["ZZTA"][:4]] + [np.full(99, 1e6)]
    old = cut(EN.bars(), EN.CROSS + 1 + B.WINDOW)                # the cross is WINDOW sessions ago, no pullback yet
    out = rows(run(world(ZZX1=meta(down), ZZX2=meta(old))))
    assert "ZZX1" not in out and "ZZX2" not in out
    edge = rows(run(world(ZZX2=meta(cut(EN.bars(), EN.CROSS + B.WINDOW)))))
    assert edge["ZZX2"]["crosses"]["x930"]["ago"] == B.WINDOW - 1


def test_NEG_bars_after_the_as_of_day_change_nothing():
    f = world()
    base = run(f, as_of=SESSIONS[-2])
    wild = {s: {**m, "frame": m["frame"].copy()} for s, m in f.items()}
    for m in wild.values():
        m["frame"].iloc[-1] = [9e3, 9e3, 9e3, 9e3, 9e9]
    after = run(wild, as_of=SESSIONS[-2])
    assert plain({**after, "built_at": 0}) == plain({**base, "built_at": 0}) and base["as_of"] == SESSIONS[-2].isoformat()


def test_NEG_an_unfinished_bar_is_not_a_closed_one():
    noon = datetime(2026, 12, 29, 17, 0, tzinfo=timezone.utc).timestamp()
    out = run(world(ZZTA=meta(CASES["ZZTA"], cached_at=noon)))
    assert "ZZTA" not in rows(out) and out["counts"]["dropped"]["stale"] == 1


def test_NEG_no_index_bar_is_unknown_never_zero_and_said():
    f = {s: m for s, m in world().items() if s != "QQQ"}
    out = run(f)
    assert out["index_ok"] is False and {r["at_cross"]["vs_qqq"] for r in out["rows"]} == {None}
    assert not any("rs_qqq" in r["arms"] or "full" in r["arms"] for r in out["rows"])


@pytest.mark.parametrize("part", ["universe_fn", "frames_fn", "splits_fn", "names_fn"])
def test_NEG_a_failed_find_is_an_error_never_an_empty_list(part):
    def broken(*_a):
        raise RuntimeError("down")
    assert run(**{part: broken}) == {"error": B.NO_READ, "as_of": "2026-12-29"}


def test_NEG_a_session_no_stock_has_yet_is_an_error():
    f = {s: meta(CASES["ZZTA"], SESSIONS[-EN.CROSS - 3:-1]) for s in ("ZZTA", "ZZTE")}
    assert run(f) == {"error": B.NO_BARS, "as_of": "2026-12-29"} and run({})["error"] == B.NO_BARS


def test_NEG_a_missing_price_or_volume_is_unknown_and_nan_is_never_served():
    b = [x.copy() for x in CASES["ZZTA"]]
    b[1][-1] = b[4][-1] = np.nan
    out = run(world(ZZX1=meta(b)))
    assert "NaN" not in json.dumps(plain(out), allow_nan=False)
    assert rows(out)["ZZX1"]["pullback"]["state"] == "unknown" and not {"pb", "full_pb"} & set(rows(out)["ZZX1"]["arms"])


def test_NEG_a_bar_without_a_close_is_no_bar():
    """As in the study: the row leaves the series, and without a close today the name is stale."""
    b = [np.concatenate([x[:40], [np.nan], x[40:]]) for x in CASES["ZZTA"]]
    out = rows(run(world(ZZX1=meta(b))))
    assert out["ZZX1"]["at_cross"]["ema"] == out["ZZTA"]["at_cross"]["ema"]
    last = [x.copy() for x in CASES["ZZTA"]]
    last[3][-1] = 0.0
    never = [np.full(90, np.nan) for _ in range(5)]
    got = run(world(ZZX1=meta(last), ZZX2=meta(never)))
    assert (got["counts"]["dropped"]["stale"], got["counts"]["dropped"]["no_bars"]) == (1, 1) and not {"ZZX1", "ZZX2"} & set(rows(got))


# ── the cut points ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_cut_points_come_from_the_file_only():
    assert B.cuts() is None and {r["aggressive"] for r in run()["rows"]} == {None}
    B.CUTPOINTS.write_text(json.dumps({**EN.CUTS, "price_bands": [1, 2], "split_date": "2022-01-21"}))
    assert B.cuts() == EN.CUTS
    out = run()
    assert out["params"]["cuts"] == EN.CUTS and {r["aggressive"] for r in out["rows"]} == {True, False}


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"x930": {"slope_min": 0.2, "spread_max": 1}}', "null",
                                  json.dumps({**EN.CUTS, "x921": {"slope_min": None, "spread_max": 1.0}}),
                                  json.dumps({**EN.CUTS, "x921": {"slope_min": "0.2", "spread_max": 1.0}}),
                                  '{"x930": {"slope_min": NaN, "spread_max": 1}, "x921": {"slope_min": 1, "spread_max": 1}}'])
def test_NEG_a_bad_cut_point_file_sets_nothing(text):
    B.CUTPOINTS.write_text(text)
    assert B.cuts() is None


# ── the real readers over a fake store ──────────────────────────────────────────────────────────────────────────
class Coll:
    """Read calls only; anything else a collection can do is not there."""

    def __init__(self, db, docs):
        self.database, self.docs, self.calls = db, docs, []

    def find(self, q, *_a):
        self.calls.append("find")
        key, want = next(iter(q.items()))
        return iter([d for d in self.docs if d.get(key) in set(want["$in"])])

    def find_one(self, q, *_a):
        self.calls.append("find_one")
        return next(iter(self.find(dict(_id={"$in": [q["_id"]]}))), None)

    def distinct(self, key):
        self.calls.append("distinct")
        return [d[key] for d in self.docs]


class Db(dict):
    companies = property(lambda self: self["companies"])


def store(monkeypatch, n):
    """`n` more names in the store, behind the four real readers."""
    from chart_maps import bnf_universe
    from chart_maps.gajjala import store as GS
    from sepa import prices
    f = world(**{f"ZZM{k}": meta(CASES["ZZTA"]) for k in range(n)})
    db = Db()
    docs = [{"symbol": s, "cached_at": m["cached_at"],
             "bars": [{"date": t.isoformat(), **{k: float(v) for k, v in r.items()}} for t, r in m["frame"].iterrows()]} for s, m in f.items()]
    pairs = [[s, "ETF" if s == "QQQ" else "CS"] for s in f]
    for name, held in (("price_cache", docs), ("gajjala_state", [{"_id": "types", "as_of": "2026-12-28", "complete": True, "pairs": pairs}]),
                       ("si_share_basis", [{"_id": "ZZTA", "splits": {"rows": []}}]), ("companies", [{"symbol": "ZZTA", "name": "Synthetic Alpha"}])):
        db[name] = Coll(db, held)
    monkeypatch.setattr(prices, "_get_mongo", lambda: db["price_cache"])
    monkeypatch.setattr(GS, "_coll", lambda name: db[name])
    monkeypatch.setattr(bnf_universe, "_client", lambda: None)
    monkeypatch.setattr(bnf_universe, "_db", lambda _c: db)
    return db


def test_the_number_of_reads_does_not_grow_with_the_universe(monkeypatch):
    seen = []
    for n in (0, 40):
        db = store(monkeypatch, n)
        out = B.build(D)
        assert out["counts"]["listed"] == 5 + n and rows(out)["ZZTA"]["name"] == "Synthetic Alpha" and out["counts"]["dropped"]["type"] == 1
        seen.append({k: c.calls for k, c in db.items()})
    assert seen[0] == seen[1] == {"price_cache": ["distinct", "find"], "gajjala_state": ["find_one", "find"],
                                  "si_share_basis": ["find"], "companies": ["find"]}


def test_NEG_a_build_asks_no_provider(monkeypatch):
    import requests
    import yfinance
    from sepa import prices

    def refuse(*_a, **_k):
        raise AssertionError("a provider call")
    store(monkeypatch, 3)
    monkeypatch.setattr(requests.sessions.Session, "request", refuse)
    monkeypatch.setattr(yfinance, "download", refuse)
    fetchers = ("_fetch_yfinance", "_fetch_massive", "_fetch_one", "_fetch", "last_trade_price", "load_prices", "_http", "_new_session",
                "bulk_snapshot", "market_snapshot_with_meta", "market_snapshot", "grouped_daily", "bulk_live_prices", "_mongo_put", "_parquet_put")
    for name in fetchers:
        monkeypatch.setattr(prices, name, refuse)
    assert B.build(D)["counts"]["listed"] == 8


def test_NEG_a_store_that_is_down_is_an_error(monkeypatch):
    from sepa import prices
    store(monkeypatch, 0)
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert B.build(D)["error"] == B.NO_READ


# ── the command line ────────────────────────────────────────────────────────────────────────────────────────────
def test_the_command_prints_one_json_line(monkeypatch, capsys):
    store(monkeypatch, 0)
    real = B.build
    monkeypatch.setattr(B, "build", lambda d: (print("a stray print"), real(d))[1])
    assert B.main(["--as-of", "2026-12-29"]) == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and "stray" not in out
    got = json.loads(out, parse_constant=lambda x: pytest.fail(x))
    assert [r["symbol"] for r in got["rows"]] and list(got["rows"][0]["at_cross"]["ema"]) == ["9", "21", "30", "50"]


def test_the_module_runs_in_its_own_process_and_answers_an_error_without_a_store():
    r = subprocess.run([sys.executable, "-B", "-m", "short_term_cross.build", "--as-of", "2026-12-29"], cwd=BACKEND, capture_output=True,
                       text=True, timeout=120, env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "MONGO_URL": "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=50"})
    assert r.returncode == 0, r.stderr[-600:]
    assert json.loads(r.stdout) == {"error": B.NO_READ, "as_of": "2026-12-29"} and r.stdout.count("\n") == 1


def test_the_groups_file_is_the_studys():
    assert (Path(B.__file__).parent / "groups.json").exists() and B.WINDOW == E.V.CROSS_WINDOW_SESSIONS
