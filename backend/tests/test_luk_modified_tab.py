"""LUK-MODIFIED, backend (spec 2026-12-31 §1, §2). Synthetic bars and an in-memory store; sockets are refused. Every price, name
and gap limit here is invented."""
from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import socket
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from catalysts.medical.reaction import is_market_day, prev_market_day
from chart_maps.luk_modified import charts as C
from chart_maps.luk_modified import formula as F
from chart_maps.luk_modified import intraday as LI
from chart_maps.luk_modified import scan as SC
from chart_maps.luk_modified import states as S
from chart_maps.luk_modified import store as ST

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "chart_maps" / "luk_modified"
FIXTURE = json.loads((BACKEND.parent / "frontend/src/components/__fixtures__/luk_modified_2026_12_31.json").read_text(encoding="utf-8"))
AS_OF, TAU = date(2026, 12, 30), 0.3                                  # an invented limit, never the study's
# The study's frozen files (branch research/luk-modified-2026-12-31). A change to either copy must be made in both, on purpose.
VERBATIM = {
    "chart_maps/luk_modified/formula.py": "8a4d06ba85335d6e5090dc6aee25734421d394c9552a2b9e99c7d479d84ec810",
    "short_term_cross/__init__.py": "599793dca6a056aee7a76226095da2c7d934ba546364367e1ff63774ab6d70d6",
    "short_term_cross/vendor.py": "9fcc9bc4b9c2f5829decc71a137ebfd5524a17b5c66061c84159061fbeb8fdcc",
    "short_term_cross/engine.py": "d0491f62540b28a1129bc96997603c6f6299431624b2d2ae67eb9ed59f55ae3a",
}


# ── an in-memory collection: only what the package asks of one ──────────────────────────────────────────────────
def _holds(doc, query) -> bool:
    for k, want in query.items():
        if k == "$or":
            if not any(_holds(doc, q) for q in want):
                return False
            continue
        have = doc.get(k)
        tests = want if isinstance(want, dict) else {"$eq": want}
        for op, x in tests.items():
            ok = {"$eq": lambda: have == x, "$ne": lambda: have != x, "$lt": lambda: have is not None and have < x,
                  "$in": lambda: have in x}[op]()
            if not ok:
                return False
    return True


class Cursor(list):
    def sort(self, keys):
        out = list(self)
        for k, way in reversed(keys):
            out.sort(key=lambda d: d[k], reverse=way < 0)
        return Cursor(out)

    def limit(self, n):
        return Cursor(self[:n])


class Coll:
    def __init__(self, docs=()):
        self.docs = {d.get("_id", n): dict(d) for n, d in enumerate(docs)}

    def create_index(self, *a, **k):
        return None

    def find(self, query=None, projection=None):
        return Cursor(dict(d) for d in self.docs.values() if _holds(d, query or {}))

    def find_one(self, query, projection=None):
        return next(iter(self.find(query)), None)

    def insert_many(self, docs):
        for d in docs:
            assert d["_id"] not in self.docs, "duplicate key"
            self.docs[d["_id"]] = dict(d)

    def update_one(self, query, change, upsert=False):
        got = self.find_one(query)
        if got is not None:
            self.docs[got["_id"]].update(change.get("$set", {}))
        elif upsert:
            self.docs[query["_id"]] = {"_id": query["_id"], **change.get("$setOnInsert", {}), **change.get("$set", {})}

    def find_one_and_update(self, query, change, upsert=False, return_document=None):
        from pymongo.errors import DuplicateKeyError
        if self.find_one(query) is None and query["_id"] in self.docs:
            raise DuplicateKeyError("the claim is held")
        self.update_one(query, change, upsert=upsert)
        return self.find_one({"_id": query["_id"]})


# ── synthetic histories ─────────────────────────────────────────────────────────────────────────────────────────
def days_to(last: date, n: int) -> list:
    out, d = [], last
    while len(out) < n:
        if is_market_day(d):
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def doc(symbol, closes, last=AS_OF, *, saved=None, volume=1e6) -> dict:
    """A price_cache document. `saved` = when it was written (ET); the default is the evening of the last bar."""
    saved = saved or datetime(last.year, last.month, last.day, 20, 0, tzinfo=ET)
    return {"symbol": symbol, "cached_at": saved.timestamp(),
            "bars": [{"date": datetime(d.year, d.month, d.day), "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": volume}
                     for d, c in zip(days_to(last, len(closes)), closes)]}


def frame(closes, last=AS_OF) -> pd.DataFrame:
    from chart_maps.luk.sector_undercuts_build import _frame_of
    return _frame_of(doc("X", closes, last))["frame"]


def read(closes, tau=TAU) -> S.Read:
    return S.read_run(S.bars_of(frame(closes)), tau)


def words(r, variant) -> list:
    return S.state_names(S.conditions(r.st, variant)).tolist()


_DRIFT = [60 - 0.03 * i for i in range(270)]
_FLAT = [_DRIFT[-1] * (1 + 0.001 * (-1) ** i) for i in range(14)]
# the lines lie together for days, then two small up days: early, then confirmed (the MRNA shape)
MERGE = _DRIFT + _FLAT + [_FLAT[-1] * 1.006, _FLAT[-1] * 1.006 ** 2]
WATCH = _DRIFT + _FLAT[:-1]
MERGE_BEAR = [110 - c for c in MERGE]


def _pass_through() -> list:
    """A long fall, three up days and one big one that carries the 9 EMA onto the 21 in a single bar (the CRML shape)."""
    fall = [200 * 0.985 ** i for i in range(280)]
    head = fall + [fall[-1] * 1.06 ** k for k in (1, 2, 3)]
    lo, hi = head[-1], head[-1] * 5
    for _ in range(80):
        mid = (lo + hi) / 2
        gap = F.ema(head + [mid], F.FAST)[-1] - F.ema(head + [mid], F.SLOW)[-1]
        lo, hi = (mid, hi) if gap < 0 else (lo, mid)
    return head + [hi]


PASS = _pass_through()


# ── fixtures ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture(autouse=True)
def sealed(monkeypatch, tmp_path):
    """No socket, no price request, no message; study files are read from an empty folder."""
    def refuse(what):
        def no(*a, **k):
            raise AssertionError(f"reached for {what}")
        return no
    monkeypatch.setattr(socket.socket, "connect", refuse("a socket"))
    monkeypatch.setattr(socket, "create_connection", refuse("a socket"))
    from chart_maps.gajjala import scanner
    from daytrading import data
    from push import hooks, sender
    from sepa import prices
    for mod, name in ((prices, "load_prices"), (prices, "_http"), (data, "load_intraday"), (data, "_http_get"), (scanner, "fetch_type_map"),
                      (sender, "send_to_user"), (sender, "send_to_all")):
        monkeypatch.setattr(mod, name, refuse(f"{mod.__name__}.{name}"))
    for name in [n for n in dir(hooks) if n.startswith("notify_")]:
        monkeypatch.setattr(hooks, name, refuse(f"push.hooks.{name}"))
    monkeypatch.setattr(ST, "HERE", tmp_path)
    return tmp_path


@pytest.fixture
def give_tau(sealed):
    (sealed / ST.CUTPOINTS).write_text(json.dumps({"tau": TAU}), encoding="utf-8")


class World:
    def __init__(self):
        self.prices, self.colls, self.types, self.started = Coll(), {n: Coll() for n in (ST.STATE, ST.ROWS, ST.EVENTS)}, {}, []

    def saved(self, **docs):
        """symbol = a price_cache document; None = on the stock list with no history."""
        self.prices = Coll([d for d in docs.values() if d])
        self.types = {"as_of": "2026-11-02", "complete": True, "pairs": [[s, "CS"] for s in docs] + [["ETFX", "ETF"], ["WARR", "WARRANT"]]}

    def scan(self) -> dict:
        rid = SC.start()["run_id"]
        SC.run(rid)
        return SC.last_run()


@pytest.fixture
def world(monkeypatch):
    from chart_maps.gajjala import store as GS
    from growth import tracker
    from sepa import prices
    w = World()
    monkeypatch.setattr(prices, "_get_mongo", lambda: w.prices)
    monkeypatch.setattr(ST, "collection", lambda name: w.colls[name])
    monkeypatch.setattr(GS, "default", lambda: SimpleNamespace(types_map=lambda: w.types))
    monkeypatch.setattr(tracker, "_sectors", lambda syms: {s: ("Invented Sector", None) for s in syms if s != "AAA2"})
    monkeypatch.setattr(SC.subprocess, "Popen", lambda cmd, **k: w.started.append(cmd))
    return w


@pytest.fixture
def client(monkeypatch):
    import auth
    from chart_maps import api
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.current_user_email] = lambda: "someone@example.test"
    monkeypatch.setattr(auth, "is_admin_email", lambda email: True)
    return TestClient(app)


BASE = "/chart-maps/luk-modified"


# ── the frozen files ────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("path, sha", VERBATIM.items())
def test_the_study_files_are_verbatim(path, sha):
    assert hashlib.sha256((BACKEND / path).read_bytes()).hexdigest() == sha


def test_only_the_three_engine_files_came_along():
    assert sorted(p.name for p in (BACKEND / "short_term_cross").glob("*") if p.is_file()) == ["__init__.py", "engine.py", "vendor.py"]


# ── the variants against the formula ────────────────────────────────────────────────────────────────────────────
def test_every_state_the_formula_names_is_the_one_composed_here():
    rng, hits = np.random.default_rng(7), 0
    for vol in (0.004, 0.01, 0.03):
        for _ in range(8):
            r = read(list(50 * np.exp(np.cumsum(rng.normal(0, vol, 500)))))
            for v in S.VARIANTS:
                cond = S.conditions(r.st, v)
                for name in S.STATES:
                    if v != "ND" and f"{v}_{name}" in r.st:
                        assert (cond[name] == r.st[f"{v}_{name}"]).all(), (v, name)
                        hits += int((cond[name] == F.YES).sum())
            nd = S.conditions(r.st, "ND")
            for name in ("bull_conf", "bear_conf"):                   # ND here = the formula's ND and PT together
                assert ((nd[name] == F.YES) == ((r.st[f"ND_{name}"] == F.YES) | (r.st[f"PT_{name}"] == F.YES))).all()
            assert ((r.st["ND_bull_early"] == F.YES) <= (nd["bull_early"] == F.YES)).all()
            assert words(r, "ND") == words(r, "N")
    assert hits > 500, "not vacuous"


def test_a_merge_turns_early_then_confirmed_in_every_variant():
    r = read(MERGE)
    for v in S.VARIANTS:
        assert words(r, v)[-2:] == ["bull_early", "bull_conf"], v
        row = S.variant_row(r, v)
        assert (row["state"], row["kind"], row["fresh"], row["dwell"]) == ("bull_conf", "merge", True, 5)


def test_a_bear_merge_is_the_mirror():
    r = read(MERGE_BEAR)
    row = S.variant_row(r, "ND")
    assert row["state"] == "bear_conf" and row["kind"] == "merge"
    assert row["invalidation"] == pytest.approx(max(c * 1.01 for c in MERGE_BEAR[-6:-1]))


def test_a_pass_through_is_labelled_and_kept_and_only_d_rejects_it():
    r = read(PASS)
    for v in ("ND", "N", "S", "W"):
        row = S.variant_row(r, v)
        assert (row["state"], row["kind"], row["dwell"]) == ("bull_conf", "pass_through", 1), v
        assert row["merge_date"] == AS_OF.isoformat()
    assert S.variant_row(r, "D") is None
    assert S.shared_of(r)["gap_pct_5ago"] > 9 > 1 > S.shared_of(r)["gap_pct"]


def test_three_bars_of_five_are_a_merge_and_two_are_a_pass_through():
    rng, seen = np.random.default_rng(11), {2: 0, 3: 0}
    for _ in range(12):
        b = S.bars_of(frame(list(50 * np.exp(np.cumsum(rng.normal(0, 0.015, 330))))))
        r = S.read_run(b, TAU)
        for v in ("ND", "S"):
            dwell, names = S.dwell_of(r.st, v), words(r, v)
            for i in range(260, 330):
                if names[i] in S.STATES and dwell[i] in seen:
                    row = S.variant_row(S.read_run(b.cut(0, i + 1), TAU), v)
                    assert (row["dwell"], row["kind"]) == ((3, "merge") if dwell[i] == 3 else (2, "pass_through"))
                    seen[int(dwell[i])] += 1
    assert min(seen.values()) > 10, "not vacuous"


def test_watch_has_no_direction_no_turn_and_no_level():
    r = read(WATCH)
    row = S.variant_row(r, "S")
    assert row["state"] == "watch" and row["turn_date"] is None and row["invalidation"] is None


def test_w_keeps_a_state_after_the_zone_has_left_the_bar():
    r = read(MERGE + [MERGE[-1] * 1.006])
    assert S.variant_row(r, "S") is None and S.variant_row(r, "W")["state"] == "bull_conf"


def test_the_level_is_the_turn_bars_and_stays_there():
    days, lows = days_to(AS_OF, len(MERGE)), [c * 0.99 for c in MERGE]
    row = S.variant_row(read(MERGE), "W")
    turn = days.index(date.fromisoformat(row["turn_date"]))
    assert turn == len(MERGE) - 2
    level = min(lows[turn - 4:turn + 1])
    assert row["invalidation"] == pytest.approx(level)
    higher = MERGE + [MERGE[-1] * 1.006, MERGE[-1] * 1.006 ** 2, MERGE[-1] * 1.006 ** 3]
    later = S.variant_row(read(higher), "W")
    assert later["invalidation"] == pytest.approx(level) and min(c * 0.99 for c in higher[-5:]) > level, "a moving level would be higher"


def test_an_unknown_gap_limit_gives_no_state_never_a_no():
    r = read(MERGE, tau=None)
    assert set(words(r, "ND")) == {"unknown"} and S.variant_row(r, "ND") is None
    assert S.variant_row(r, "S")["state"] == "bull_conf"


def test_nothing_after_a_bar_changes_its_state():
    full, cut = read(MERGE + [40.0, 41.0, 80.0]), read(MERGE)
    for v in S.VARIANTS:
        assert words(full, v)[:len(MERGE)] == words(cut, v)


def test_slopes_are_per_bar_with_the_formulas_own_sign():
    r = read(MERGE)
    got, e9 = S.shared_of(r)["slopes"], r.x["e9"]
    assert got["e9"]["3"] == pytest.approx(100 * (e9[-1] / e9[-4] - 1) / 3, abs=1e-6)
    assert set(got["e50"]) == {"5"}


def test_marks_hold_the_rows_dates_and_the_close_that_ended_it():
    r = read(MERGE)
    row, days = S.variant_row(r, "S"), r.bars.days
    got = [(days[i].isoformat(), k) for i, k in S.marks(r, "S")]
    assert (row["turn_date"], "turn_bull") in got and (row["merge_date"], "merge") in got
    assert got[-2:] == [(row["turn_date"], "invalidated"), (row["turn_date"], "turn_bull")], "the turn's close ended the bear state before it"
    broken = read(MERGE + [MERGE[-1] * 0.95])
    assert S.marks(broken, "S")[-1] == (len(MERGE), "invalidated")
    assert all(i >= F.MIN_BARS - 1 or k.startswith("turn") for i, k in S.marks(broken, "S"))


# ── the scan ────────────────────────────────────────────────────────────────────────────────────────────────────
def _everything(w):
    """One of each: a merge, a pass-through, a short history, an old one, none at all, one marked bad."""
    old = days_to(AS_OF, 4)[0]
    w.saved(AAA1=doc("AAA1", MERGE), AAA2=doc("AAA2", PASS), SHORT=doc("SHORT", MERGE[-251:]), OLD=doc("OLD", MERGE, old),
            NONE=None, BAD={**doc("BAD", MERGE), "cached_at": 0})


def test_a_scan_reads_each_name_once_and_says_what_it_could_not_read(world, give_tau):
    _everything(world)
    run = world.scan()
    cov = run["coverage"]
    assert {k: cov[k] for k in ("universe", "read", "short_history", "stale", "no_bars", "failed")} == {
        "universe": 6, "read": 2, "short_history": 1, "stale": 1, "no_bars": 1, "failed": 1}
    assert cov["universe_as_of"] == "2026-11-02", "an older stock list is used and dated, never refetched"
    assert run["status"] == "partial" and run["as_of"] == AS_OF.isoformat() and run["done"] == run["total"] == 6
    rows = {r["symbol"]: r for r in SC.results("ND")["rows"]}
    assert set(rows) == {"AAA1", "AAA2", "OLD"}
    assert rows["OLD"]["stale"] is True and rows["AAA1"]["stale"] is False
    assert (rows["AAA1"]["kind"], rows["AAA2"]["kind"]) == ("merge", "pass_through")
    assert SC.results("ND")["counts"]["bull_conf"] == 3 and {r["symbol"] for r in SC.results("D")["rows"]} == {"AAA1", "OLD"}


def test_a_clean_scan_is_complete(world, give_tau):
    world.saved(AAA1=doc("AAA1", MERGE), NONE=None)
    assert world.scan()["status"] == "complete"


def test_exactly_252_bars_are_enough_and_251_are_not(world):
    world.saved(ENOUGH=doc("ENOUGH", MERGE[-252:]), SHORT=doc("SHORT", MERGE[-251:]))
    assert world.scan()["coverage"]["short_history"] == 1


def test_todays_partial_bar_is_dropped(world):
    """The bar of the 31st was saved at noon. It would break the state; it must not be read."""
    last = date(2026, 12, 31)
    noon = datetime(2026, 12, 31, 12, 0, tzinfo=ET)
    world.saved(AAA1=doc("AAA1", MERGE + [MERGE[-1] * 0.5], last, saved=noon))
    assert world.scan()["as_of"] == AS_OF.isoformat()
    assert SC.results("S")["rows"][0]["state"] == "bull_conf"
    evening = datetime(2026, 12, 31, 20, 0, tzinfo=ET)
    world.saved(AAA1=doc("AAA1", MERGE + [MERGE[-1] * 0.5], last, saved=evening))
    assert world.scan()["as_of"] == last.isoformat() and SC.results("S")["rows"] == []


def test_the_history_restarts_after_a_five_fold_jump(world):
    """Bars of 12 times the price before the jump: the EMAs and the 252 start again behind it."""
    world.saved(AAA1=doc("AAA1", [c * 12 for c in MERGE[:40]] + MERGE), SHORT=doc("SHORT", [c * 12 for c in MERGE[:200]] + MERGE[-251:]))
    run = world.scan()
    assert run["coverage"]["short_history"] == 1
    assert SC.results("S")["rows"][0]["e50"] == pytest.approx(read(MERGE).x["e50"][-1], abs=1e-6)


def test_no_gap_limit_leaves_n_and_nd_unavailable_and_s_works(world):
    _everything(world)
    world.scan()
    for v in ("ND", "N"):
        got = SC.results(v)
        assert (got["rows"], got["unavailable"], got["tau"]) == ([], "threshold not copied from the study yet", None)
    assert SC.results()["variant"] == "S" and SC.results()["rows"] and "unavailable" not in SC.results()
    assert {e["variant"] for e in SC.events(500)["rows"]} == {"S", "W", "D"}


def test_with_the_gap_limit_the_default_is_nd(world, give_tau):
    _everything(world)
    world.scan()
    got = SC.results()
    assert got["variant"] == "ND" and got["tau"] == TAU and got["tau_source"].startswith("study cutpoints.json, sha256 ")


@pytest.mark.parametrize("text", ["{", "[]", '{"tau": null}', '{"tau": true}', '{"tau": 0}', '{"tau": NaN}', '{"tau": "0.3"}'])
def test_an_unreadable_gap_limit_is_no_limit(sealed, text):
    (sealed / ST.CUTPOINTS).write_text(text, encoding="utf-8")
    assert ST.tau() == (None, None)


def test_the_context_numbers(world, give_tau):
    _everything(world)
    world.prices.docs[99] = {**doc("QQQ", [100 * 1.001 ** i for i in range(300)]), "_id": 99}
    world.scan()
    rows = {r["symbol"]: r["context"] for r in SC.results("ND")["rows"]}
    own, qqq = 100 * (MERGE[-1] / MERGE[-22] - 1), 100 * (1.001 ** 21 - 1)
    assert rows["AAA1"]["rs_qqq_21"] == pytest.approx(own - qqq, abs=1e-3)
    assert rows["AAA1"]["vol_ratio_3_50"] == 1.0 and rows["AAA1"]["sector"] == "Invented Sector"
    assert rows["AAA2"]["sector"] is None, "no sector on file is unknown"
    assert rows["AAA1"]["former_runner"] is False
    assert rows["AAA1"]["avg_dollar_vol_50"] == pytest.approx(np.mean(MERGE[-50:]) * 1e6, abs=1)
    assert rows["AAA2"]["e50_side"] == "above_falling"


def test_without_the_index_the_strength_is_unknown(world):
    _everything(world)
    world.scan()
    assert all(r["context"]["rs_qqq_21"] is None for r in SC.results("S")["rows"])


def test_a_runner_had_a_high_thirty_percent_over_its_63_session_low():
    jump = [50.0] * 200 + [66.0] + [50.0] * 60
    assert S.context_of(read(jump), None)["former_runner"] is True
    assert S.context_of(read([50.0] * 261), None)["former_runner"] is False


def test_fresh_states_are_logged_once_across_scans(world, give_tau):
    _everything(world)
    world.scan()
    first = SC.events(500)["rows"]
    want = SC.event_id("AAA1", "ND", "bull_conf", S.variant_row(read(MERGE), "ND")["merge_date"])
    assert want in {e["event_id"] for e in first} and len({e["event_id"] for e in first}) == len(first) > 0
    world.scan()
    assert SC.events(500)["rows"] == first, "the second scan neither adds nor rewrites"
    assert len(SC.events(1)["rows"]) == 1


def test_a_new_episode_of_the_same_state_is_a_new_log_row(world):
    """One name, two stretches in the zone, the same fresh state in both: two rows. The first stretch again: still two."""
    c = list(50 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.015, 420))))
    days, fresh, b = days_to(AS_OF, 420), {}, S.bars_of(frame(c))
    for i in range(260, 420):
        row = S.variant_row(S.read_run(b.cut(0, i + 1)), "S")
        if row and row["fresh"] and row["state"] == "bull_conf":
            fresh.setdefault(row["merge_date"], i)
    first, second = list(fresh.values())[:2]
    for i in (first, second, first):
        world.saved(AAA1=doc("AAA1", c[:i + 1], days[i]))
        world.scan()
    got = [e for e in SC.events(500)["rows"] if (e["variant"], e["state"]) == ("S", "bull_conf")]
    assert sorted(e["bar_date"] for e in got) == [days[first].isoformat(), days[second].isoformat()]
    assert len({e["event_id"] for e in got}) == 2


def test_a_state_that_held_the_bar_before_is_not_logged(world):
    world.saved(AAA1=doc("AAA1", MERGE + [MERGE[-1] * 1.006]))
    world.scan()
    assert [r["fresh"] for r in SC.results("W")["rows"]] == [False] and SC.events(500)["rows"] == []


def test_no_stored_stock_list_fails_the_run_and_asks_nobody(world):
    world.types = {}
    run = world.scan()
    assert (run["status"], run["error"]) == ("failed", "universe not stored")
    assert SC.results()["error"] == "universe not stored"


def _list_of(got) -> tuple:
    return got["list"]["run_id"], got["list"]["as_of"], [r["symbol"] for r in got["rows"]]


def test_the_last_good_list_stays_while_a_new_scan_runs_and_after_it_fails(world, give_tau):
    world.saved(AAA1=doc("AAA1", MERGE))
    good = world.scan()
    want = (good["run_id"], AS_OF.isoformat(), ["AAA1"])
    assert good["listed"]["run_id"] == good["run_id"], "written with the finish, so a start that overlaps it loses nothing"
    assert _list_of(SC.results()) == want and SC.results()["run_id"] == good["run_id"]
    rid = SC.start()["run_id"]
    now = SC.results()
    assert (now["run_id"], now["status"], now["as_of"], now["done"]) == (rid, "running", None, 0), "the run is told as it is"
    assert _list_of(now) == want and now["counts"]["bull_conf"] == 1 and now["variant"] == "ND" and now["tau"] == TAU
    assert now["list"]["status"] == "complete" and now["list"]["finished_at"] == good["finished_at"]
    world.types = {}
    SC.run(rid)
    for _ in range(2):                                                # a second failure does not lose it either
        bad = SC.results()
        assert (bad["status"], bad["error"]) == ("failed", "universe not stored") and _list_of(bad) == want
        world.scan()


def test_a_run_that_reads_nothing_new_still_takes_over_when_it_is_done(world, give_tau):
    world.saved(AAA1=doc("AAA1", MERGE))
    first = world.scan()
    world.saved(AAA1=doc("AAA1", _DRIFT))
    second = world.scan()
    got = SC.results()
    assert second["run_id"] != first["run_id"] and _list_of(got) == (second["run_id"], AS_OF.isoformat(), [])


def test_a_run_lost_half_way_is_still_the_list_once_another_starts(world, give_tau):
    """It reads partial, so its rows are a list; the scan that takes its claim must not throw them away."""
    world.saved(AAA1=doc("AAA1", MERGE))
    lost = world.scan()["run_id"]
    state = world.colls[ST.STATE].docs[SC.STATE_ID]
    state.pop("listed", None)
    state.update(status="running", finished_at=None, heartbeat=SC._stamp(datetime.now(timezone.utc) - SC._lease() - timedelta(minutes=1)))
    assert SC.results()["status"] == "partial"
    SC.start()
    got = SC.results()
    assert got["status"] == "running" and _list_of(got) == (lost, AS_OF.isoformat(), ["AAA1"]) and got["list"]["status"] == "partial"


def test_negative_with_no_good_list_a_failed_run_lists_nothing_of_another(world):
    world.types = {}
    run = world.scan()
    got = SC.results()
    assert got["rows"] == [] and got["list"]["run_id"] == run["run_id"] and got["list"]["as_of"] is None


def test_a_price_store_that_is_down_fails_the_run(world, monkeypatch):
    from sepa import prices
    _everything(world)
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert world.scan()["status"] == "failed"


def test_a_second_scan_is_refused_until_the_first_is_over_or_lost(world):
    first = SC.start()
    with pytest.raises(SC.Busy):
        SC.start()
    assert len(world.started) == 1 and world.started[0][1:] == ["-m", "chart_maps.luk_modified.scan", first["run_id"]]
    state = world.colls[ST.STATE].docs[SC.STATE_ID]
    state["heartbeat"] = SC._stamp(datetime.now(timezone.utc) - SC._lease() - timedelta(minutes=1))
    assert SC.last_run()["status"] == "failed", "lost before any name was read"
    state["done"] = 3
    assert SC.last_run()["status"] == "partial"
    assert SC.start()["run_id"] != first["run_id"]


def test_a_process_that_cannot_start_is_a_failed_run(world, monkeypatch):
    def no(*a, **k):
        raise OSError("no process")
    monkeypatch.setattr(SC.subprocess, "Popen", no)
    assert SC.start()["status"] == "failed" and SC.last_run()["status"] == "failed"


def test_a_run_that_lost_its_claim_writes_nothing(world):
    _everything(world)
    SC.start()
    SC.run("0" * 32)
    assert not world.colls[ST.ROWS].docs and not world.colls[ST.EVENTS].docs


# ── the charts ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_live_chart_is_the_last_year_with_aligned_lines(world):
    _everything(world)
    world.scan()
    got = C.chart("AAA1")
    assert len(got["bars"]) == 252 and {len(v) for v in got["curves"].values()} == {252}
    assert got["bars"][-1]["t"] == got["as_of"] == AS_OF.isoformat() and got["stale"] is False
    assert C.chart("OLD")["stale"] is True
    row = next(r for r in SC.results("S")["rows"] if r["symbol"] == "AAA1")
    assert {"date": row["turn_date"], "kind": "turn_bull"} in got["markers"]
    assert C.chart("NOPE") == C.chart("BAD") == {"unavailable": "bars not stored"}


def test_the_live_chart_ends_at_the_rows_bar_whatever_was_saved_since(client, world, give_tau):
    """Six more sessions are saved after the scan. They are what happened after the listed signal; the chart does not hold them."""
    then = days_to(AS_OF, 7)[0]
    world.saved(AAA1=doc("AAA1", MERGE, then), QUIET=doc("QUIET", _DRIFT, then))
    world.scan()
    row = SC.results()["rows"][0]
    before = C.chart("AAA1", "ND")
    later = [MERGE[-1] * 1.05 ** k for k in range(1, 7)]
    world.saved(AAA1=doc("AAA1", MERGE + later), QUIET=doc("QUIET", _DRIFT + later))
    got = client.get(f"{BASE}/chart/AAA1?variant=ND").json()
    assert got["bars"][-1]["t"] == got["as_of"] == row["bar_date"] == then.isoformat() and got["stale"] is False
    assert {k: got[k] for k in ("bars", "curves", "markers")} == {k: before[k] for k in ("bars", "curves", "markers")}
    assert C.chart("QUIET")["as_of"] == then.isoformat(), "a name with no row ends at the scan's newest bar"


def test_a_stale_rows_chart_ends_at_its_own_bar_and_says_stale(world, give_tau):
    """The missing sessions of a stale name arrive after the scan: its row still stands on the older bar."""
    old = days_to(AS_OF, 4)[0]
    world.saved(AAA1=doc("AAA1", MERGE), OLD=doc("OLD", MERGE, old))
    world.scan()
    world.saved(AAA1=doc("AAA1", MERGE), OLD=doc("OLD", MERGE + [50.0, 51.0, 52.0]))
    got = C.chart("OLD")
    assert got["as_of"] == old.isoformat() and got["stale"] is True


def test_while_a_new_scan_runs_the_chart_stays_with_the_list_on_screen(world, give_tau):
    then = days_to(AS_OF, 3)[0]
    world.saved(AAA1=doc("AAA1", MERGE, then))
    world.scan()
    world.saved(AAA1=doc("AAA1", MERGE + [90.0, 91.0]))
    SC.start()
    assert C.chart("AAA1")["as_of"] == then.isoformat()


def test_negative_bars_that_all_came_after_the_scan_are_no_chart(world, give_tau):
    then = days_to(AS_OF, 40)[0]
    world.saved(AAA1=doc("AAA1", MERGE, then))
    world.scan()
    world.saved(AAA1=doc("AAA1", MERGE, then), NEW=doc("NEW", MERGE[-30:]))
    assert C.chart("NEW") == {"unavailable": "bars not stored"}


def test_before_any_scan_a_charts_age_is_unknown(world):
    _everything(world)
    assert C.chart("AAA1")["stale"] is None


def test_lines_are_blank_before_a_restart(world):
    world.saved(AAA1=doc("AAA1", [c * 12 for c in MERGE[:100]] + MERGE[-100:]))
    got = C.chart("AAA1")
    assert len(got["bars"]) == 200 and got["curves"]["ema9"][:108] == [None] * 108 and got["curves"]["ema9"][108] is not None
    assert got["markers"] == [], "no state is read on a short history"


def test_the_study_chart_stops_at_the_signal_and_keeps_the_rest_apart(world):
    later = [50.0 + k for k in range(25)]
    world.saved(AAA1=doc("AAA1", MERGE + later))
    signal = days_to(AS_OF, 26)[0]
    got = C.study_chart("AAA1", signal)
    assert got["bars"][-1]["t"] == got["as_of"] == signal.isoformat() and len(got["bars"]) == 252
    assert [b["c"] for b in got["after"]] == later[:20] and {len(v) for v in got["curves_after"].values()} == {20}
    assert all(m["date"] <= signal.isoformat() for m in got["markers"])
    world.saved(AAA1=doc("AAA1", MERGE, signal))
    alone = C.study_chart("AAA1", signal)
    assert {k: alone[k] for k in ("bars", "curves", "markers")} == {k: got[k] for k in ("bars", "curves", "markers")}, "later bars leak"
    assert alone["after"] == [] and alone["curves_after"]["ema9"] == []
    r = read(MERGE + later)
    assert got["curves_after"]["ema9"] == [S.num(x) for x in r.x["e9"][len(MERGE):len(MERGE) + 20]], "the lines go on from the signal bar"


BEFORE = ("bars", "curves", "markers")


def test_no_bar_after_the_signal_moves_or_adds_a_mark(world, give_tau):
    """Random prices, every S signal, drawn with the marks of S and of ND. The same chart without the later bars, and with later
    bars that are altered, must be equal. `would_move` counts the charts whose marks a read of the later bars changes."""
    rng, days, signals, would_move = np.random.default_rng(3), days_to(AS_OF, 330), 0, 0
    for _ in range(40):
        c = list(50 * np.exp(np.cumsum(rng.normal(0, 0.015, 330))))
        full = read(c)
        for at in [i for i in range(260, 309) if F.fresh(full.st["S_bull_conf"])[i]]:
            other = c[:at + 1] + [x * 1.4 for x in c[at + 1:]]
            for v in ("S", "ND"):
                got = []
                for closes, last in ((c, AS_OF), (c[:at + 1], days[at]), (other, AS_OF)):
                    world.saved(AAA1=doc("AAA1", closes, last))
                    got.append({k: x for k, x in C.study_chart("AAA1", days[at], v).items() if k in BEFORE})
                assert got[0] == got[1] == got[2], (days[at], v)
                signals += 1
                cut = S.read_run(full.bars.cut(0, at + 1), TAU)
                would_move += [m for m in S.marks(full, v) if m[0] <= at] != S.marks(cut, v)
    assert signals > 60 and would_move > 0, "not vacuous"


def test_a_study_date_that_is_not_stored_is_said(world):
    _everything(world)
    for symbol, day in (("AAA1", date(2037, 1, 5)), ("AAA1", date(2026, 12, 25)), ("NOPE", AS_OF)):
        assert C.study_chart(symbol, day) == {"unavailable": "bars not stored"}


# ── the study's files ───────────────────────────────────────────────────────────────────────────────────────────
def _trade(r):
    return {"symbol": "BBB1", "arm": "ND_bull_conf", "line": "stop", "side": "long", "signal_day": "2037-03-04", "entry_day": "2037-03-05",
            "entry": 20.0, "stop": 19.0, "exit_day": "2037-03-18", "exit": 18.7, "stopped": True, "sessions_held": 9, "R": r, "gap_pct": 0.4,
            "gap_ranges": 0.1}


def test_the_study_files_are_served_in_the_contracts_words(sealed):
    assert ST.study() == {"available": False, "measured": None, "cases": []}
    measured = {"anything": [1, {"at": "all"}]}
    (sealed / ST.MEASURED).write_text(json.dumps(measured), encoding="utf-8")
    assert ST.study() == {"available": True, "measured": measured, "cases": []}
    (sealed / ST.CASES).write_text(json.dumps({"arms": {"ND_bull_conf": {"lowest": [_trade(-1.3)], "highest": [_trade(4.0)], "random": []}}}),
                                   encoding="utf-8")
    got = ST.study()["cases"]
    assert [(c["bucket"], c["r_net"]) for c in got] == [("worst", -1.3), ("best", 4.0)]
    assert set(got[0]) | {"stored"} == set(FIXTURE["study"]["cases"][0]), "`stored` is added by charts.study"


@pytest.mark.parametrize("text", ["{", '{"arms": {"x": {"other": [{}]}}}', "[]"])
def test_a_case_file_of_another_shape_is_not_guessed_at(sealed, text):
    (sealed / ST.CASES).write_text(text, encoding="utf-8")
    assert ST.study() == {"available": False, "measured": None, "cases": []}


def _cases(sealed, *cases):
    trades = [{**_trade(float(n)), "symbol": s, "signal_day": d.isoformat()} for n, (s, d) in enumerate(cases)]
    (sealed / ST.CASES).write_text(json.dumps({"arms": {"S_bull_conf": {"lowest": trades, "highest": [], "random": []}}}), encoding="utf-8")


def test_a_case_says_whether_its_chart_can_be_drawn(world, sealed, client):
    """`stored` is the chart route's own answer, case by case, from one read for all the names."""
    days = days_to(AS_OF, 400)
    world.saved(AAA1=doc("AAA1", MERGE), CUT=doc("CUT", MERGE, days[-41]), GONE=None)
    cases = [("AAA1", AS_OF), ("AAA1", days[-30]), ("AAA1", days_to(AS_OF, len(MERGE))[0]), ("AAA1", days[0]), ("AAA1", date(2026, 12, 25)),
             ("CUT", days[-41]), ("CUT", days[-40]), ("GONE", AS_OF)]
    _cases(sealed, *cases)
    asked, find = [], world.prices.find
    world.prices.find = lambda query=None, projection=None: asked.append(query) or find(query, projection)
    got = client.get(f"{BASE}/study").json()["cases"]
    assert len(asked) == 1 and sorted(asked[0]["symbol"]["$in"]) == ["AAA1", "CUT", "GONE"]
    assert [c["stored"] for c in got] == [True, True, True, False, False, True, False, False]
    assert [c["stored"] for c in got] == ["bars" in C.study_chart(s, d) for s, d in cases]
    assert [(c["symbol"], c["signal_date"]) for c in got] == [(s, d.isoformat()) for s, d in cases], "the study's own order"


def test_negative_a_price_store_that_is_down_is_unknown_not_unstored(world, sealed, client, monkeypatch):
    from sepa import prices
    _cases(sealed, ("AAA1", AS_OF), ("GONE", AS_OF))
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    got = client.get(f"{BASE}/study")
    assert got.status_code == 200 and got.json()["available"] is True
    assert [c["stored"] for c in got.json()["cases"]] == [None, None]


def test_negative_one_bad_history_does_not_end_the_case_list(world, sealed, monkeypatch):
    world.saved(AAA1=doc("AAA1", MERGE), BAD=doc("BAD", MERGE[1:]), MARKED=doc("MARKED", MERGE[2:]))
    _cases(sealed, ("BAD", AS_OF), ("MARKED", AS_OF), ("AAA1", AS_OF))
    real = ST.completed

    def completed(meta):
        short = len(MERGE) - len(meta["frame"])
        if short == 1:
            raise ValueError("a broken history")
        return None if short == 2 else real(meta)
    monkeypatch.setattr(ST, "completed", completed)
    assert [c["stored"] for c in C.study()["cases"]] == [False, False, True]


def test_negative_no_cases_ask_for_no_bars(world, sealed, monkeypatch):
    monkeypatch.setattr(ST, "saved_bars", lambda symbols: pytest.fail("nothing to ask for"))
    assert C.study() == {"available": False, "measured": None, "cases": []}


# ── the intraday check ──────────────────────────────────────────────────────────────────────────────────────────
def _minutes(closes, last="2026-12-30 11:00"):
    from types import SimpleNamespace as N
    end = datetime.strptime(last, "%Y-%m-%d %H:%M")
    c = list(closes)

    class Fr(N):
        def __len__(self):
            return len(self.t)
    return Fr(o=c, h=[x * 1.01 for x in c], l=[x * 0.99 for x in c], c=c, v=[1000.0] * len(c),
              t=[(end - timedelta(minutes=5 * (len(c) - 1 - i))).strftime("%Y-%m-%d %H:%M") for i in range(len(c))])


def test_the_level_time_and_volume_come_from_the_five_minute_frame():
    five, one = _minutes(MERGE), _minutes(MERGE_BEAR, "2026-12-30 11:03")
    got = LI.row_of("AAA1", SimpleNamespace(by={"5m": five, "1m": one}), TAU)
    assert (got["frame_5m"], got["frame_1m"]) == ("bull_conf", "bear_conf")
    assert got["bar_as_of"] == "2026-12-30T11:00:00-05:00" and got["frame_1m_as_of"] == "2026-12-30T11:03:00-05:00"
    assert got["invalidation"] == pytest.approx(min(c * 0.99 for c in MERGE[-6:-1])) and got["volume_ratio"] == 1.0
    assert "unavailable" not in got


def test_no_state_on_a_frame_is_null_with_no_level():
    fall = [200 * 0.985 ** i for i in range(80)]                      # the lines are far apart and stay there
    got = LI.row_of("AAA1", SimpleNamespace(by={"5m": _minutes(fall), "1m": _minutes(fall)}), TAU)
    assert got["frame_5m"] is None and got["frame_1m"] is None and got["invalidation"] is None


def test_too_few_bars_or_no_frame_is_unknown_never_no_state():
    got = LI.row_of("AAA1", SimpleNamespace(by={"5m": _minutes(_DRIFT[:20]), "1m": None}), TAU)
    assert (got["frame_5m"], got["frame_1m"]) == ("unknown", "unknown")
    assert got["invalidation"] is None and got["volume_ratio"] is None and "unavailable" not in got
    one = LI.row_of("AAA1", SimpleNamespace(by={"5m": _minutes(MERGE), "1m": _minutes(_DRIFT[:12])}), TAU)
    assert (one["frame_5m"], one["frame_1m"]) == ("bull_conf", "unknown")
    assert LI.row_of("AAA1", SimpleNamespace(by={"5m": None}), TAU)["unavailable"] == "no completed bars"


def test_without_the_gap_limit_no_minute_bar_is_asked_for():
    got = LI.check(["AAA1", "AAA2"])
    assert got["label"] == "intraday thresholds not validated"
    assert [r["unavailable"] for r in got["rows"]] == ["threshold not copied from the study yet"] * 2


def test_it_reads_completed_bars_through_the_market_wide_loader(monkeypatch, give_tau):
    from daytrading import data
    from patterns import intraday as I
    from tests.test_gajjala_bars import raw_day
    session = date(2026, 12, 30)
    asked = []

    def load(symbol, day, **k):
        asked.append((symbol, day, k))
        if symbol == "DOWN":
            raise RuntimeError("no answer")
        return None if symbol == "NONE" else raw_day(day, end=(10, 5))
    monkeypatch.setattr(data, "load_intraday", load)
    monkeypatch.setattr(I, "session_for", lambda now: session)
    real = LI.read_symbol
    at = datetime(2026, 12, 30, 10, 3, 30, tzinfo=ET)                 # inside the 10:00 - 10:05 bar
    monkeypatch.setattr(LI, "read_symbol", lambda s, d, now, tau: real(s, d, at, tau=tau))
    rows = {r["symbol"]: r for r in LI.check(["MOG-A", "NONE", "DOWN"])["rows"]}
    assert rows["MOG-A"]["bar_as_of"] == "2026-12-30T10:00:00-05:00", "the bar still printing is not read"
    assert rows["MOG-A"]["frame_1m_as_of"] == "2026-12-30T10:03:00-05:00"
    assert rows["NONE"]["unavailable"] == "no completed bars" and rows["DOWN"]["unavailable"] == "bars could not be read"
    both = {"include_premarket": True, "include_afterhours": True}
    assert [a for a in asked if a[0] == "MOG.A"] == [("MOG.A", session, both), ("MOG.A", prev_market_day(session), both)]


def test_a_provider_that_gave_up_is_not_called_an_empty_day(monkeypatch, give_tau):
    from daytrading import data

    def load(*a, **k):
        data._provider_failed()
        return None
    monkeypatch.setattr(data, "load_intraday", load)
    assert LI.check(["AAA1"])["rows"][0]["unavailable"] == "bars could not be read"


@pytest.mark.parametrize("body", [None, [], {}, {"symbols": []}, {"symbols": "AAA1"}, {"symbols": [1]}, {"symbols": ["A B"]},
                                  {"symbols": [f"S{i}" for i in range(21)]}])
def test_a_bad_intraday_request_is_a_400(client, body):
    assert client.post(f"{BASE}/intraday", json=body).status_code == 400


def test_twenty_names_are_allowed_and_a_repeat_counts_once(client):
    got = client.post(f"{BASE}/intraday", json={"symbols": [f"s{i}" for i in range(19)] + ["S0"]})
    assert got.status_code == 200 and [r["symbol"] for r in got.json()["rows"]] == [f"S{i}" for i in range(19)]


# ── the routes ──────────────────────────────────────────────────────────────────────────────────────────────────
GETS = (BASE, f"{BASE}?variant=S", f"{BASE}/chart/AAA1", f"{BASE}/events?limit=5", f"{BASE}/study",
        f"{BASE}/study/chart/AAA1?signal_date=2026-12-30")
POSTS = (f"{BASE}/scan", f"{BASE}/intraday")


def test_every_route_is_the_owners(client, world, monkeypatch):
    import auth
    monkeypatch.setattr(auth, "is_admin_email", lambda email: False)
    assert [client.get(u).status_code for u in GETS] == [403] * len(GETS)
    assert [client.post(u).status_code for u in POSTS] == [403] * len(POSTS)
    assert world.started == []


def _unguarded(router) -> list:
    """This tab's routes that do not depend on the owner gate."""
    from chart_maps import api as API
    return [r.path for r in router.routes if r.path == BASE or r.path.startswith(f"{BASE}/")
            if API._luk_modified_owner not in [d.call for d in r.dependant.dependencies]]


def test_the_only_posts_are_scan_and_intraday_and_every_route_has_the_owner_gate():
    from chart_maps import api as API
    writes = sorted((r.path, m) for r in API.router.routes if r.path.startswith(BASE) for m in r.methods if m not in ("GET", "HEAD"))
    assert writes == sorted((u, "POST") for u in POSTS)
    assert _unguarded(API.router) == []


def test_NEGATIVE_a_route_without_the_owner_gate_is_caught():
    from fastapi import APIRouter
    router = APIRouter()
    router.post(f"{BASE}/extra")(lambda: None)
    assert _unguarded(router) == [f"{BASE}/extra"]


def test_no_get_writes_or_starts_anything(client, world, give_tau):
    _everything(world)
    world.scan()
    world.started.clear()
    before = json.dumps({n: c.docs for n, c in world.colls.items()}, default=str)
    assert [client.get(u).status_code for u in GETS] == [200] * len(GETS)
    assert json.dumps({n: c.docs for n, c in world.colls.items()}, default=str) == before and world.started == []


def test_before_any_scan_the_list_says_so(client, world):
    got = client.get(BASE).json()
    assert (got["status"], got["rows"], got["run_id"], got["variant"]) == ("not_run", [], None, "S")


def test_a_scan_starts_once_over_http(client, world):
    assert client.post(f"{BASE}/scan").json()["status"] == "running"
    again = client.post(f"{BASE}/scan")
    assert again.status_code == 409 and again.json()["detail"] == "a scan is already running"


def test_bad_queries_are_refused(client, world):
    for url in (f"{BASE}?variant=PT", f"{BASE}/chart/A%20B", f"{BASE}/study/chart/AAA1", f"{BASE}/study/chart/AAA1?signal_date=soon"):
        assert client.get(url).status_code == 400, url
    assert client.get(f"{BASE}/events?limit=0").status_code == 422


def test_a_store_that_is_down_is_a_503(client, world, monkeypatch):
    def down(name):
        raise ST.StoreDown("storage is not reachable")
    monkeypatch.setattr(ST, "collection", down)
    assert client.get(BASE).status_code == 503 and client.post(f"{BASE}/scan").status_code == 503
    from sepa import prices
    monkeypatch.setattr(prices, "_get_mongo", lambda: None)
    assert client.get(f"{BASE}/chart/AAA1").status_code == 503, "a price store that is down is not an empty chart"


def test_nan_is_served_as_null(client, world):
    _everything(world)
    world.scan()
    for d in world.colls[ST.ROWS].docs.values():
        d["atr14"] = math.nan
    got = client.get(f"{BASE}?variant=S")
    assert "NaN" not in got.text and got.json()["rows"][0]["atr14"] is None


# ── the shape the page was built on ─────────────────────────────────────────────────────────────────────────────
def _missing(want, have, at="") -> list:
    """Keys of the fixture that the answer does not have."""
    if isinstance(want, dict):
        if not isinstance(have, dict):
            return [at]
        return [p for k, v in want.items() for p in ([f"{at}.{k}"] if k not in have else _missing(v, have[k], f"{at}.{k}"))]
    if isinstance(want, list) and want and isinstance(want[0], dict):
        return _missing(want[0], have[0], f"{at}[]") if have else [f"{at}[] is empty"]
    return []


def test_every_key_of_the_shared_fixture_is_served(client, world, give_tau, sealed, monkeypatch):
    _everything(world)
    world.scan()
    (sealed / ST.CASES).write_text(json.dumps({"arms": {"ND_bull_conf": {"lowest": [_trade(-1.3)], "highest": [], "random": []}}}),
                                   encoding="utf-8")
    signal = days_to(AS_OF, 11)[0].isoformat()
    monkeypatch.setattr(LI, "read_symbol", lambda s, *a, **k: LI._row(s))
    got = {"scan": client.get(BASE).json(), "chart": client.get(f"{BASE}/chart/AAA1").json(), "events": client.get(f"{BASE}/events").json(),
           "study": client.get(f"{BASE}/study").json(), "study_chart": client.get(f"{BASE}/study/chart/AAA1?signal_date={signal}").json(),
           "study_chart_unavailable": client.get(f"{BASE}/study/chart/AAA1?signal_date=2037-01-05").json(),
           "intraday": client.post(f"{BASE}/intraday", json={"symbols": ["AAA1"]}).json()}
    (sealed / ST.CUTPOINTS).unlink()
    world.scan()
    got["scan_tau_missing"] = client.get(f"{BASE}?variant=ND").json()
    (sealed / ST.CASES).unlink()
    got["study_missing"] = client.get(f"{BASE}/study").json()
    assert set(got) == set(FIXTURE) - {"_about"}
    for name, answer in got.items():
        assert _missing(FIXTURE[name], answer) == [], name
    for name in ("scan_tau_missing", "study_missing", "study_chart_unavailable"):
        for k, v in FIXTURE[name].items():
            if k in ("unavailable", "available", "measured", "cases", "rows", "tau", "counts"):
                assert got[name][k] == v, (name, k)
    assert "unavailable" not in got["scan"] and "after" not in got["chart"] and "curves_after" not in got["chart"]


def test_negative_the_shape_check_bites():
    assert _missing({"a": {"b": 1}, "c": [{"d": 1}]}, {"a": {}, "c": [{}]}) == [".a.b", ".c[].d"]


# ── what the package may not do ─────────────────────────────────────────────────────────────────────────────────
BANNED_IMPORTS = {"push", "requests", "httpx", "trading", "alpaca", "websockets", "yfinance", "live_feed", "live_hub"}


def _imports(path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and not n.level]
    return {part for name in names for part in name.split(".")}


def test_the_package_sends_nothing_orders_nothing_and_claims_nothing():
    files = sorted(PKG.glob("*.py"))
    assert len(files) == 7
    for path in files:
        assert not _imports(path) & BANNED_IMPORTS, path.name
        text = path.read_text(encoding="utf-8").lower()
        assert not re.search(r"\bbounce|\bedge\b|a\+|load_prices|bulk_refresh|setup_" + r"watch|\bcron", text.replace("quick_bounce", "")), path.name


def test_only_the_intraday_check_names_the_minute_loader():
    assert [p.name for p in sorted(PKG.glob("*.py")) if "load_intraday" in p.read_text(encoding="utf-8")] == ["intraday.py"]


def test_it_is_on_no_schedule():
    tabs = [p for p in BACKEND.parent.rglob("crontab*") if p.is_file() and "node_modules" not in p.parts and ".venv" not in p.parts]
    assert tabs and not any("luk_modified" in p.read_text(encoding="utf-8", errors="ignore") for p in tabs)
