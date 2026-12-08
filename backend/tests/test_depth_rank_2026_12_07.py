"""🧱 Order Flow tab — the rank core and the service sampler (spec orderflow_tab §3.1 / §3.2 / §3.3, WP-A, 2026-12-07).

Ajay 2026-12-07, verbatim: "create a new tab for order flow for strategy to pick stock give me the top list of 5 based
on most monstrous order book"
His calls 12-07: Q3 = (a) untouched wall $, Q5 30 s placeholder, Q6 = (a) never a book slot, Q7 lease only, Q9 none.
🔴 OUTSIDE Gajjala's playbook. UNMEASURED. DISPLAY ONLY. READ-ONLY.

The manager is driven by hand: a fake clock, the real FakeDepthProvider through step() (or a recording provider),
tick_second() and sampler_step() called directly. No test sleeps, no test opens a socket. NEGATIVE cases: "N:".
"""
from __future__ import annotations

import ast
import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from orderflow import depth as D
from orderflow import depth_rank as R
from orderflow import depth_service as S

T0 = 1764421200.0          # 2025-11-29 08:00:00 ET (a Saturday)
RTH_T = 1764772200.0       # 2025-12-03 09:30:00 ET (a Wednesday)
RANK_SRC = Path(R.__file__).read_text(encoding="utf-8")
SVC_SRC = Path(S.__file__).read_text(encoding="utf-8")


# ── helpers: columns ────────────────────────────────────────────────────────────────────────────────────────────
def lv(rows):
    return [{"price": p, "size": s} for p, s in rows]


def col(t, bids, asks, seq=None):
    """bids / asks best first, as Book.levels() gives them."""
    return D.heat_column(t, lv(bids), lv(asks), t if seq is None else seq, None)


BIDS = [(10.00, 100.0), (9.99, 200.0)]
ASKS = [(10.01, 300.0), (10.02, 50.0)]


def flat(n, t0=0, bids=BIDS, asks=ASKS):
    return [col(t0 + i, bids, asks) for i in range(n)]


# ── constants and words (byte for byte) ───────────────────────────────────────────────────────────────────────
def test_constants_his_numbers_and_his_calls():
    assert R.RANK_TOP_N == 5
    assert R.RANK_TAB_LABEL == "\U0001F9F1 Order Flow"
    assert R.RANK_DWELL_S == 30
    assert R.RANK_LEASE_TTL_S == 60
    assert R.RANK_BY == ("wall_untouched", "book_usd", "imbalance")
    assert R.RANK_BY_DEFAULT == "wall_untouched"                         # HIS CALL Q3 = (a)
    assert R.RANK_BY_DEFAULT in R.RANK_BY
    assert (R.RTH_OPEN_ET, R.RTH_CLOSE_ET, R.EXT_OPEN_ET, R.EXT_CLOSE_ET) == ((9, 30), (16, 0), (4, 0), (20, 0))
    assert len(R.RANK_RULE_REV) == 12 and all(c in "0123456789abcdef" for c in R.RANK_RULE_REV)


def test_dwell_carries_the_mine_label_and_the_pending_probe():
    line = next(ln for ln in RANK_SRC.splitlines() if ln.startswith("RANK_DWELL_S"))
    assert "MINE - P0-b settle probe pending (RTH)" in line


def test_words_byte_for_byte():
    assert R.RANK_UNMEASURED == ("UNMEASURED — no study shows a big order book picks a winner. Research display only: "
                                 "nothing here alerts, gates, pushes or sizes a trade.")
    assert R.RANK_GG_NOTE == ("🔴 Outside Gajjala's playbook — he says \"I don't use level2 at all\". Your 👀 Watch "
                              "picks the names; this only shows their books.")
    assert R.RANK_DEPTH_NOTE == ("A deep book usually means smaller moves, not bigger ones (Cont-Kukanov-Stoikov "
                                 "2014; Ahn-Bae-Chan 2001).")
    assert R.RANK_BAIT_NOTE == (
        "Orders can be pulled any second — about 1 in 3 limit orders is cancelled within 2 s (Hasbrouck-Saar 2009). "
        "Thin, pre-market and after-hours books carry the most fake size. \"Untouched\" counts only size that stayed "
        "every second of the sample: a fill and a cancel look the same here, so a wall being traded into scores LOW "
        "and a quiet wall far from price scores HIGH. A price that scrolled out of view counts as gone.")
    assert R.RANK_VENUE_NOTE == (
        "Depth comes from Nasdaq and IEX only. The other names in the venue list are market makers and best-price "
        "quotes from other exchanges; those quotes vanish when they leave the best price, and that counts as gone.")
    assert R.RANK_PRICE_NOTE == ("Every order is biased by share price: dollars favour high-priced names, shares "
                                 "favour sub-dollar names. Compare names at a similar price.")
    assert R.RANK_NULLS_NOTE == (
        "Nothing on this tab is measured. Cousins we did measure: our bar-based absorption tag tested INVERTED "
        "(−0.09% vs +1.68%, 11-30); all 8 POC rules tested NULL; resting-liquidity levels stopped at the random-walk "
        "check with no verdict (11-24); the demand-zone reversal reads Deep Demand, Zone pad and Enterable found no "
        "edge.")
    assert R.RANK_IDLE == "paused — open this tab to sample books"
    assert R.no_slot_words(3) == "paused — all 3 depth slots hold your 📖 books; this tab never takes one"


def test_negative_no_banned_word_in_the_rank_module():
    low = RANK_SRC.lower()
    assert ("bou" + "nce") not in low
    for a, b in (("place", "Order"), ("cancel", "Order"), ("Market", "Order"), ("Limit", "Order"),
                 ("Stop", "Order"), ("req", "Positions"), ("req", "Executions")):
        assert a + b not in RANK_SRC
    assert "read_only" not in RANK_SRC
    assert "ALPACA" not in RANK_SRC and "@gmail" not in RANK_SRC


def test_negative_the_rank_module_imports_stdlib_and_depth_only():
    tree = ast.parse(RANK_SRC)
    tops = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            tops |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            tops.add((n.module or "").split(".")[0] + ("" if n.level == 0 else "<rel>"))
            if n.module == "orderflow":
                assert [a.name for a in n.names] == ["depth"]
    assert tops <= {"__future__", "hashlib", "math", "statistics", "datetime", "typing", "orderflow"}, tops


# ── window ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_window_starts_at_the_first_full_column_and_runs_dwell_seconds():
    cols = [col(0, [], ASKS), col(1, BIDS, [])] + flat(40, t0=2)
    w = R.window(cols, 30)
    assert w[0].t == 2 and w[-1].t == 31 and len(w) == 30


def test_negative_no_full_column_is_no_window_and_no_summary():
    cols = [col(i, BIDS, []) for i in range(40)]
    assert R.window(cols, 30) == []
    assert R.summarise(cols, dwell_s=30) is None
    assert R.summarise([], dwell_s=30) is None


def test_tail_is_the_last_dwell_seconds():
    cols = flat(100)
    t = R.tail(cols, 30)
    assert t[0].t == 70 and t[-1].t == 99


# ── summarise ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_summarise_golden():
    s = R.summarise(flat(3), dwell_s=30)
    assert s["n_s"] == 3 and s["dwell_s"] == 30
    assert s["book_usd"] == 6502.0                      # 10*100 + 9.99*200 + 10.01*300 + 10.02*50
    assert (s["bid_usd"], s["ask_usd"]) == (2998.0, 3504.0)
    assert (s["bid_sh"], s["ask_sh"]) == (300.0, 350.0)
    assert s["imbalance_pct"] == -7.7                   # 100 * (300 - 350) / 650, the engine's rounding
    assert s["wall"] == {"side": "ask", "price": 10.01, "untouched_sh": 300.0, "untouched_usd": 3003.0,
                         "peak_sh": 300.0, "dist_pct": 0.05}
    assert s["wall_now"] == {"side": "ask", "price": 10.01, "sh": 300.0, "usd": 3003.0, "held_s": 3}
    assert (s["added_bid"], s["pulled_bid"], s["added_ask"], s["pulled_ask"]) == (0.0, 0.0, 0.0, 0.0)
    assert s["mid"] == 10.005 and s["spread_pct"] == 0.1


def test_the_median_ignores_a_one_second_flash():
    cols = flat(5)
    cols[2] = col(2, BIDS + [(9.98, 100000.0)], ASKS)
    s = R.summarise(cols, dwell_s=30)
    assert s["book_usd"] == 6502.0
    assert s["wall"]["price"] == 10.01                  # N: the flash is never the untouched wall
    assert R.untouched_sizes(R.window(cols, 30))[("bid", 9.98)] == (0.0, 100000.0)


def test_negative_a_wall_that_vanishes_for_one_second_is_untouched_zero():
    big = [(10.00, 100.0), (9.99, 5000.0)]
    cols = [col(i, big, ASKS) for i in range(6)]
    cols[3] = col(3, [(10.00, 100.0)], ASKS)
    u = R.untouched_sizes(R.window(cols, 30))
    assert u[("bid", 9.99)] == (0.0, 5000.0)
    s = R.summarise(cols, dwell_s=30)
    assert s["wall"]["price"] != 9.99 and s["wall"]["untouched_usd"] < 9.99 * 5000


def test_negative_a_price_that_scrolls_out_of_view_counts_as_gone():
    rows = [(10.00, 100.0), (9.99, 100.0), (9.98, 9000.0)]
    cols = [col(i, rows, ASKS) for i in range(4)]
    cols.append(col(4, [(10.01, 100.0), (10.00, 100.0), (9.99, 100.0)], [(10.02, 300.0)]))      # 9.98 scrolled out
    u = R.untouched_sizes(R.window(cols, 30))
    assert u[("bid", 9.98)][0] == 0.0
    assert R.summarise(cols, dwell_s=30)["wall"]["price"] != 9.98


def test_a_wall_traded_into_scores_its_smallest_size():
    cols = [col(i, [(10.00, 100.0), (9.99, s)], ASKS) for i, s in enumerate((5000.0, 4000.0, 3000.0))]
    s = R.summarise(cols, dwell_s=30)
    assert s["wall"]["side"] == "bid" and s["wall"]["price"] == 9.99
    assert s["wall"]["untouched_sh"] == 3000.0 and s["wall"]["peak_sh"] == 5000.0
    assert s["pulled_bid"] == 2000.0                    # PULLED_NOTE: a fill and a cancel look the same


def test_negative_no_field_claims_real_or_fake():
    s = R.summarise(flat(3), dwell_s=30)
    keys = set(s) | set(s["wall"]) | set(s["wall_now"])
    for k in keys:
        for bad in ("real", "fake", "spoof", "iceberg", "absorb"):
            assert bad not in k.lower(), k


def test_a_venue_leaving_the_inside_lowers_the_merged_level():
    """Book.levels() merges venues at one price; when the second venue's quote leaves, untouched falls to the rest."""
    book = D.Book("X", 10, D.ROW_RULE_SHIFT)
    ops = [D.DepthOp(0, D.OP_INSERT, D.SIDE_ASK, 10.01, 300.0, "NSDQ"),
           D.DepthOp(1, D.OP_INSERT, D.SIDE_ASK, 10.01, 2000.0, "EDGEA"),
           D.DepthOp(2, D.OP_INSERT, D.SIDE_ASK, 10.02, 50.0, "NSDQ"),
           D.DepthOp(0, D.OP_INSERT, D.SIDE_BID, 10.00, 100.0, "NSDQ")]
    for o in ops:
        assert book.apply(o, 0.0)
    cols = []
    for t in range(3):
        cols.append(D.heat_column(t, book.levels(D.SIDE_BID), book.levels(D.SIDE_ASK), book.seq, None))
    assert book.apply(D.DepthOp(1, D.OP_DELETE, D.SIDE_ASK, 0.0, 0.0, "EDGEA"), 1.0)
    cols.append(D.heat_column(3, book.levels(D.SIDE_BID), book.levels(D.SIDE_ASK), book.seq, None))
    s = R.summarise(cols, dwell_s=30)
    assert s["wall"]["price"] == 10.01 and s["wall"]["untouched_sh"] == 300.0 and s["wall"]["peak_sh"] == 2300.0


def test_wall_now_held_s_counts_trailing_seconds_at_that_price():
    cols = [col(i, BIDS, [(10.01, 30.0), (10.02, 50.0)]) for i in range(3)] + flat(4, t0=3)
    s = R.summarise(cols, dwell_s=30)
    assert s["wall_now"]["price"] == 10.01 and s["wall_now"]["held_s"] == 7
    cols = flat(3) + [col(3, BIDS, [(10.02, 50.0)])] + flat(2, t0=4)
    assert R.summarise(cols, dwell_s=30)["wall_now"]["held_s"] == 2


def test_aggregate_is_the_only_imbalance_source(monkeypatch):
    calls = []
    real = D.aggregate

    def spy(*a, **k):
        calls.append(a)
        out = real(*a, **k)
        out["imbalance_pct"] = 42.0
        return out

    monkeypatch.setattr(D, "aggregate", spy)
    s = R.summarise(flat(4), dwell_s=30)
    assert len(calls) == 4 and s["imbalance_pct"] == 42.0
    assert calls[0][2] is None and calls[1][2] is not None             # the first column has no previous one


def test_negative_added_pulled_skip_a_missed_second():
    cols = flat(2) + flat(2, t0=5, bids=[(10.00, 900.0), (9.99, 200.0)])
    s = R.summarise(cols, dwell_s=30)
    assert s["added_bid"] == 0.0                        # 1 -> 5 is a gap: that change is never counted


# ── order_key ──────────────────────────────────────────────────────────────────────────────────────────────────
def r(sym, wu, bu, imb):
    return {"symbol": sym, "wall": None if wu is None else {"untouched_usd": wu}, "book_usd": bu,
            "imbalance_pct": imb}


ROWS = [r("AAA", 100.0, 900.0, 10.0), r("BBB", 500.0, 100.0, -60.0), r("CCC", 100.0, 900.0, None),
        r("DDD", None, 2000.0, 5.0)]


def order(by):
    return [x["symbol"] for x in sorted(ROWS, key=lambda x: R.order_key(x, by))]


def test_order_key_wall_untouched():
    assert order("wall_untouched") == ["BBB", "AAA", "CCC", "DDD"]        # ties by symbol; no wall last


def test_order_key_book_usd():
    assert order("book_usd") == ["DDD", "AAA", "CCC", "BBB"]


def test_order_key_imbalance_abs_and_none_last():
    assert order("imbalance") == ["BBB", "AAA", "DDD", "CCC"]


def test_negative_a_bad_by_falls_back_to_the_default():
    assert R.pick_by("nope") == R.RANK_BY_DEFAULT and R.pick_by(None) == R.RANK_BY_DEFAULT
    assert order("nope") == order(R.RANK_BY_DEFAULT)


# ── sessions ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("dt,want", [(RTH_T - 1, "pre"), (RTH_T, "rth"), (RTH_T + 6.5 * 3600 - 1, "rth"),
                                     (RTH_T + 6.5 * 3600, "post"), (RTH_T + 10.5 * 3600 - 1, "post"),
                                     (RTH_T + 10.5 * 3600, "closed"), (RTH_T - 5.5 * 3600, "pre"),
                                     (RTH_T - 5.5 * 3600 - 1, "closed")])
def test_session_of(dt, want):
    assert R.session_of(dt) == want


def test_negative_weekend_and_junk_are_closed():
    assert R.session_of(T0 + 3 * 3600) == "closed"            # Saturday 11:00 ET
    assert R.session_of(float("nan")) == "closed"


# ── rank_payload (pure) ────────────────────────────────────────────────────────────────────────────────────────
TOP_KEYS = ["rev", "rank_rev", "fake", "banner", "state", "text", "as_of_et", "by", "by_options", "top_n", "dwell_s",
            "poll_ms", "pass_id", "pass_done_et", "last_pass_s", "slots", "universe_n", "sampled_n", "rows", "rest",
            "not_ranked", "notes"]
ROW_KEYS = ["symbol", "rank", "pass_id", "session", "sampled_et", "age_s", "dwell_s", "n_s", "yours", "book_usd",
            "bid_usd", "ask_usd", "bid_sh", "ask_sh", "imbalance_pct", "wall", "wall_now", "added_bid", "pulled_bid",
            "added_ask", "pulled_ask", "spread_pct", "mid", "venues_seen", "sane"]


def res(sym, size, pass_id, at, yours=False):
    s = R.summarise(flat(3, bids=[(10.00, size)], asks=[(10.01, 10.0)]), dwell_s=30)
    return R.make_result(sym, s, pass_id=pass_id, sampled_at=at, yours=yours, state=D.STATE_OK,
                         venues_seen=["NSDQ"], sane=True)


def payload(results, completed=None, pass_id=1, done=RTH_T, by="wall_untouched", universe=None, now=RTH_T + 100):
    uni = universe if universe is not None else sorted(set(results) | set(completed or {}))
    return R.rank_payload(results, by=by, now=now, fake=True, state=D.STATE_OK, text=None, universe=uni,
                          books_open=[], sampler_slots=3, max_symbols=3, pass_id=pass_id, pass_done_at=done,
                          last_pass_s=12.0, completed=completed)


def test_payload_keys_notes_and_numbers():
    results = {f"S{i}": res(f"S{i}", 100.0 * (i + 1), 0, RTH_T - 10) for i in range(9)}
    p = payload(results)
    assert list(p) == TOP_KEYS
    assert list(p["rows"][0]) == ROW_KEYS
    assert p["rank_rev"] == R.RANK_RULE_REV and p["rev"] == D.CORE_REV
    assert p["banner"] == D.FAKE_BANNER and p["top_n"] == 5 and p["dwell_s"] == R.RANK_DWELL_S
    assert p["poll_ms"] == min(R.RANK_DWELL_S, R.RANK_LEASE_TTL_S // 2) * 1000
    assert p["by_options"] == [{"key": k, "label": R.BY_LABELS[k]} for k in R.RANK_BY]
    assert p["notes"] == {"unmeasured": R.RANK_UNMEASURED, "gg": R.RANK_GG_NOTE, "depth": R.RANK_DEPTH_NOTE,
                          "bait": R.RANK_BAIT_NOTE, "venue": R.RANK_VENUE_NOTE, "price": R.RANK_PRICE_NOTE,
                          "nulls": R.RANK_NULLS_NOTE, "honesty": D.HONESTY, "coverage": D.COVERAGE,
                          "pulled": D.PULLED_NOTE}
    assert [x["symbol"] for x in p["rows"]] == ["S8", "S7", "S6", "S5", "S4"]
    assert [x["rank"] for x in p["rows"]] == [1, 2, 3, 4, 5]
    assert [x["symbol"] for x in p["rest"]] == ["S3", "S2", "S1", "S0"]
    assert all(x["age_s"] == 110 for x in p["rows"] + p["rest"])
    assert p["rows"][0]["session"] == "pre" and p["rows"][0]["sampled_et"] == "09:29:50 ET"
    assert p["universe_n"] == 9 and p["sampled_n"] == 9 and p["slots"] == {"max": 3, "sampler": 3, "books_open": []}


def test_negative_rows_come_only_from_the_latest_completed_pass():
    completed = {f"S{i}": res(f"S{i}", 100.0 * (i + 1), 0, RTH_T - 50) for i in range(6)}
    results = dict(completed)
    results["BIG"] = res("BIG", 1e6, 1, RTH_T - 5)                     # newer pass, far more $
    p = payload(results, completed=completed)
    assert "BIG" not in [x["symbol"] for x in p["rows"]]
    big = next(x for x in p["rest"] if x["symbol"] == "BIG")
    assert big["age_s"] == 105 and big["rank"] is None and big["pass_id"] == 1
    assert all(x["pass_id"] == 0 for x in p["rows"])


def test_negative_rows_from_pass_ids_when_no_snapshot_is_given():
    results = {f"S{i}": res(f"S{i}", 100.0 * (i + 1), 0, RTH_T - 50) for i in range(3)}
    results["OLD"] = res("OLD", 1e6, -1 + 0, RTH_T - 500)
    results["OLD"]["pass_id"] = -1
    p = payload(results, pass_id=1)
    assert [x["symbol"] for x in p["rows"]] == ["S2", "S1", "S0"]
    assert [x["symbol"] for x in p["rest"]] == ["OLD"]


def test_negative_before_the_first_pass_rows_are_empty():
    results = {"A": res("A", 100.0, 0, RTH_T)}
    p = payload(results, pass_id=0, done=None)
    assert p["rows"] == [] and [x["symbol"] for x in p["rest"]] == ["A"] and p["pass_done_et"] is None


def test_not_ranked_and_universe_filter():
    results = {"A": res("A", 100.0, 0, RTH_T),
               "B": R.make_result("B", None, pass_id=0, sampled_at=RTH_T, yours=False, state=D.STATE_NO_SUBSCRIPTION),
               "GONE": res("GONE", 1e6, 0, RTH_T)}
    p = payload(results, completed=results, universe=["A", "B"])
    assert [x["symbol"] for x in p["rows"]] == ["A"]
    assert p["not_ranked"] == [{"symbol": "B", "state": D.STATE_NO_SUBSCRIPTION,
                                "text": D.state_words(D.STATE_NO_SUBSCRIPTION)}]
    assert "GONE" not in json.dumps(p)                                   # N: a name off the Watch is never shown


def test_negative_an_ok_state_without_a_summary_is_never_ranked():
    x = R.make_result("Z", None, pass_id=0, sampled_at=RTH_T, yours=False, state=D.STATE_OK)
    assert x["state"] == D.STATE_WAITING and x["summary"] is None


def test_negative_nan_comes_out_as_null():
    a = res("A", 100.0, 0, RTH_T)
    a["summary"]["book_usd"] = float("nan")
    p = payload({"A": a}, completed={"A": a})
    assert p["rows"][0]["book_usd"] is None
    json.dumps(p, allow_nan=False)


def test_bad_by_echoes_the_key_used():
    results = {"A": res("A", 100.0, 0, RTH_T)}
    assert payload(results, by="junk")["by"] == R.RANK_BY_DEFAULT
    assert payload(results, by="imbalance")["by"] == "imbalance"


def test_first_pass_words():
    assert R.first_pass_words(18, 3, 30) == "first pass ≈ 3.0 min"
    assert R.first_pass_words(18, 1, 30) == "first pass ≈ 9.0 min"
    assert R.first_pass_words(18, 0, 30) == "first pass ≈ 9.0 min"          # N: never a divide by zero


# ── the service: fixtures ─────────────────────────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self, t: float = RTH_T) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class SpyFake(D.FakeDepthProvider):
    """The real fake feed, recording every subscribe / unsubscribe."""

    def __init__(self, fail=None):
        super().__init__()
        self.calls = []
        self.fail = fail or set()

    async def subscribe(self, symbol, num_rows, ref_price=None):
        self.calls.append(("sub", symbol))
        if symbol in self.fail:
            raise RuntimeError("nope")
        await super().subscribe(symbol, num_rows, ref_price)

    async def unsubscribe(self, symbol):
        self.calls.append(("unsub", symbol))
        await super().unsubscribe(symbol)


def mk(max_symbols=3, provider=None):
    clock = Clock()
    prov = provider or SpyFake()
    m = S.DepthManager(prov, max_symbols=max_symbols, num_rows=10, clock=clock, mono=Clock(1000.0))
    m.on_conn(True)
    return m, prov, clock


def run(coro):
    return asyncio.run(coro)


def subs(prov, sym=None):
    return [c for c in prov.calls if c[0] == "sub" and (sym is None or c[1] == sym)]


async def drive(m, prov, clock, seconds, universe=None, renew=True, by=None):
    for i in range(seconds):
        clock.t += 1
        if renew and universe is not None and i % 30 == 0:
            m.rank(universe, by)
        prov.step()
        m.tick_second(clock.t)
        await m.sampler_step(clock.t)


SIX = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"]


# ── slots and roles ────────────────────────────────────────────────────────────────────────────────────────────
def test_the_sampler_uses_only_the_free_slots():
    async def go():
        m, p, c = mk()
        await m.subscribe("MINE")
        m.rank(SIX)
        await m.sampler_step(c.t)
        return m, p

    m, p = run(go())
    assert m._samplers() == ["AAA", "BBB"] and m._books() == ["MINE"]
    assert len(m._active) == 3
    assert m.status()["symbols"][1]["role"] == "sampler"


def test_negative_three_unread_books_are_never_taken_and_the_tab_pauses():
    async def go():
        m, p, c = mk()
        for s in ("X", "Y", "Z"):
            await m.subscribe(s)
        for _ in range(3):
            c.t += 1
            p.step()
            m.tick_second(c.t)
        lens = {s: len(m._active[s].ring) for s in ("X", "Y", "Z")}
        before = len(subs(p))
        c.t += 3600                                       # an hour unread
        out = m.rank(SIX)
        for _ in range(5):
            c.t += 1
            await m.sampler_step(c.t)
        return m, p, lens, before, out

    m, p, lens, before, out = run(go())
    assert len(subs(p)) == before                          # N: no sampler subscribe
    assert {s: len(m._active[s].ring) for s in ("X", "Y", "Z")} == lens
    assert m._books() == ["X", "Y", "Z"] and not m._samplers()
    assert out["state"] == R.RANK_STATE_NO_SLOT and out["text"] == R.no_slot_words(3)
    assert out["slots"] == {"max": 3, "sampler": 0, "books_open": ["X", "Y", "Z"]}


def test_an_interactive_subscribe_evicts_a_sampler_before_any_book():
    async def go():
        m, p, c = mk()
        await m.subscribe("MINE")
        m.rank(SIX)
        await m.sampler_step(c.t)
        ans = await m.subscribe("NEW")
        return m, p, ans

    m, p, ans = run(go())
    assert ans["evicted"] is None and ans["notice"] is None
    assert "MINE" in m._active and m._active["MINE"].role == "book"
    assert m._active["NEW"].role == "book"
    assert m._samplers() == ["BBB"]
    assert p.calls.index(("unsub", "AAA")) < p.calls.index(("sub", "NEW"))
    assert "AAA" not in m._evicted and not m._evicted                    # N: never in the evicted map
    assert m.book("AAA")["state"] == D.STATE_NOT_SUBSCRIBED


def test_negative_with_only_books_the_old_lru_still_evicts_with_its_notice():
    async def go():
        m, p, c = mk()
        for s in ("X", "Y", "Z"):
            await m.subscribe(s)
        return m, await m.subscribe("W")

    m, ans = run(go())
    assert ans["evicted"] == "X" and ans["notice"] == D.limit_words(3) and "X" in m._evicted


def test_promotion_keeps_the_ring_with_no_resubscribe():
    async def go():
        m, p, c = mk()
        m.rank(SIX)
        await drive(m, p, c, 5, SIX)
        ring = m._active["AAA"].ring
        n = len(ring)
        ans = await m.subscribe("AAA")
        return m, p, ring, n, ans

    m, p, ring, n, ans = run(go())
    assert n > 0 and m._active["AAA"].ring is ring and len(ring) == n
    assert m._active["AAA"].role == "book" and ans["evicted"] is None
    assert len(subs(p, "AAA")) == 1                                      # N: no second subscribe


# ── passes ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _full_pass(by=None):
    async def go():
        m, p, c = mk()
        m.rank(SIX, by)
        for i in range(200):
            await drive(m, p, c, 1, SIX)
            if m._pass_done_at is not None:
                break
        return m, p, c, m.rank(SIX, by)

    return run(go())


def test_a_fake_feed_pass_over_six_names_completes_in_a_deterministic_order():
    m1, p1, c1, out1 = _full_pass()
    m2, p2, c2, out2 = _full_pass()
    assert m1._pass_id == 1 and out1["pass_id"] == 1 and out1["pass_done_et"] is not None
    assert len(out1["rows"]) == 5 and len(out1["rest"]) == 1 and out1["not_ranked"] == []
    assert [x["symbol"] for x in out1["rows"]] == [x["symbol"] for x in out2["rows"]]
    assert [x["symbol"] for x in out1["rest"]] == [x["symbol"] for x in out2["rest"]]
    assert out1["rows"] == out2["rows"]
    keys = [R.order_key(x, R.RANK_BY_DEFAULT) for x in out1["rows"] + out1["rest"]]
    assert keys == sorted(keys)
    assert all(x["pass_id"] == 0 and x["n_s"] == R.RANK_DWELL_S and not x["yours"] for x in out1["rows"])
    assert all(x["wall"] is not None and x["wall"]["dist_pct"] is not None for x in out1["rows"])
    assert [c[1] for c in subs(p1)][:6] == SIX                            # universe order, one subscribe each
    assert [c[1] for c in subs(p1)][6:] == SIX[:3]                        # the next pass starts in the same step
    assert out1["last_pass_s"] is not None and out1["last_pass_s"] > 2 * R.RANK_DWELL_S


@pytest.mark.parametrize("by", R.RANK_BY)
def test_every_key_ranks_the_same_pass(by):
    _, _, _, out = _full_pass(by)
    assert out["by"] == by and len(out["rows"]) == 5
    keys = [R.order_key(x, by) for x in out["rows"] + out["rest"]]
    assert keys == sorted(keys)


def test_negative_rows_stay_on_the_completed_pass_while_the_next_one_runs():
    async def go():
        m, p, c = mk()
        m.rank(SIX)
        for _ in range(200):
            await drive(m, p, c, 1, SIX)
            if m._pass_done_at is not None:
                break
        first = m.rank(SIX)
        await drive(m, p, c, 40, SIX)                    # the next pass re-samples the first three names
        return m, first, m.rank(SIX)

    m, first, later = run(go())
    assert m._pass_id == 1 and any(m._results[s]["pass_id"] == 1 for s in SIX)
    assert [x["symbol"] for x in later["rows"]] == [x["symbol"] for x in first["rows"]]
    assert all(x["pass_id"] == 0 for x in later["rows"])
    assert all(x["age_s"] >= 40 for x in later["rows"])
    syms = [x["symbol"] for x in later["rows"] + later["rest"]]
    assert len(syms) == len(set(syms))                                    # N: a name is listed once


def test_negative_at_pass_close_a_held_book_is_summarised_from_its_ring_with_no_subscribe():
    async def go():
        m, p, c = mk()
        await m.subscribe("MINE")
        uni = ["MINE", "AAA", "BBB"]
        m.rank(uni)
        for _ in range(200):
            await drive(m, p, c, 1, uni)
            if m._pass_done_at is not None:
                break
        return m, p, m.rank(uni)

    m, p, out = run(go())
    assert len(subs(p, "MINE")) == 1 and ("unsub", "MINE") not in p.calls
    mine = next(x for x in out["rows"] if x["symbol"] == "MINE")
    assert mine["yours"] is True and mine["n_s"] == R.RANK_DWELL_S
    assert m._active["MINE"].role == "book"
    assert out["slots"] == {"max": 3, "sampler": 2, "books_open": ["MINE"]}
    assert {x["symbol"] for x in out["rows"]} == {"MINE", "AAA", "BBB"}


def test_first_pass_words_before_any_pass():
    m, p, c = mk()
    out = m.rank(SIX)
    assert out["state"] == D.STATE_OK and out["rows"] == [] and out["text"] == R.first_pass_words(6, 3, 30)


# ── lease and errors ───────────────────────────────────────────────────────────────────────────────────────────
def test_negative_no_lease_never_subscribes():
    async def go():
        m, p, c = mk()
        m._universe = list(SIX)
        for _ in range(10):
            c.t += 1
            await m.sampler_step(c.t)
        return m, p

    m, p = run(go())
    assert subs(p) == [] and not m._active
    assert m.rank_payload()["state"] == R.RANK_STATE_IDLE and m.rank_payload()["text"] == R.RANK_IDLE


def test_a_lapsed_lease_cancels_every_sampler_and_keeps_the_results():
    async def go():
        m, p, c = mk()
        await m.subscribe("MINE")
        m.rank(SIX)
        await drive(m, p, c, 35, SIX, renew=False)
        kept = dict(m._results)
        await drive(m, p, c, R.RANK_LEASE_TTL_S, SIX, renew=False)
        n = len(subs(p))
        await drive(m, p, c, 120, SIX, renew=False)
        return m, p, kept, n

    m, p, kept, n = run(go())
    assert not m._samplers() and m._books() == ["MINE"]                  # his book stays
    assert len(subs(p)) == n                                              # N: no subscribe without a lease
    assert set(kept) <= set(m._results) and kept
    assert m.rank_payload()["state"] == R.RANK_STATE_IDLE


def test_309_on_a_sampler_skips_it_for_this_pass_and_retries_next_pass():
    async def go():
        m, p, c = mk()
        m.rank(SIX)
        await m.sampler_step(c.t)
        m.on_error("AAA", 309, "Max number of tickers has been reached")
        await m.drain()
        mid = (m._results["AAA"], "AAA" in m._dropped, len(subs(p, "AAA")))
        during = []
        for _ in range(200):
            await drive(m, p, c, 1, SIX)
            if m._pass_done_at is not None:
                break
            during.append(len(subs(p, "AAA")))
        out = m.rank(SIX)
        return m, p, mid, during, out

    m, p, (r309, dropped, n_mid), during, out = run(go())
    assert r309["state"] == D.STATE_IB_LIMIT and "IBKR 309" in r309["text"] and r309["pass_id"] == 0
    assert dropped is False                                               # N: never in his dropped map
    assert n_mid == 1 and during and set(during) == {1}                   # N: skipped for the rest of the pass
    assert {"symbol": "AAA", "state": D.STATE_IB_LIMIT, "text": r309["text"]} in out["not_ranked"]
    assert len(out["rows"]) == 5
    assert len(subs(p, "AAA")) == 2                                       # retried in the next pass


def test_negative_a_sampler_subscribe_that_raises_is_words_not_a_crash():
    async def go():
        m, p, c = mk(provider=SpyFake(fail={"AAA"}))
        m.rank(SIX)
        await m.sampler_step(c.t)
        return m

    m = run(go())
    assert "AAA" not in m._active and m._results["AAA"]["state"] == D.STATE_ERROR
    assert m._samplers() == ["BBB", "CCC", "DDD"] and m._tasks["action_errors"] == 1    # the free slot goes on


def test_negative_a_down_feed_starts_nothing():
    async def go():
        m, p, c = mk()
        m.on_conn(False)
        m.rank(SIX)
        for _ in range(5):
            c.t += 1
            await m.sampler_step(c.t)
        return m, p

    m, p = run(go())
    assert subs(p) == [] and m.rank_payload()["state"] == D.STATE_NOT_CONNECTED


def test_negative_an_empty_sampler_finishes_as_waiting_after_the_dwell():
    class Mute(SpyFake):
        def step(self):
            return None

        async def subscribe(self, symbol, num_rows, ref_price=None):
            self.calls.append(("sub", symbol))

    async def go():
        m, p, c = mk(provider=Mute())
        uni = ["AAA"]
        m.rank(uni)
        await drive(m, p, c, R.RANK_DWELL_S + 2, uni)
        return m, m.rank(uni)

    m, out = run(go())
    assert m._results["AAA"]["state"] == D.STATE_WAITING and out["rows"] == []
    assert out["not_ranked"] == [{"symbol": "AAA", "state": D.STATE_WAITING,
                                  "text": D.state_words(D.STATE_WAITING, 3)}]


# ── critic 12-07 fixes: a lapse drops the pass, an all-309 pass never churns, a one-sided last column ────────────
def test_negative_a_lease_lapse_mid_pass_drops_the_pass_so_no_top_five_mixes_hours():
    """N: 40 s into a pass, a 4 h lapse; the resumed pass re-samples every name, ages stay one pass apart."""
    async def go():
        m, p, c = mk()
        m.rank(SIX)
        await drive(m, p, c, 40, SIX)
        before = [s for s in SIX if m._stamped(s)]
        pid = m._pass_id
        c.t += 4 * 3600
        for _ in range(5):                                  # several lapsed steps: the pass is dropped ONCE
            c.t += 1
            await m.sampler_step(c.t)
        dropped = (m._pass_id, m._pass_started_at, m._completed)
        m.rank(SIX)
        for _ in range(200):
            await drive(m, p, c, 1, SIX)
            if m._pass_done_at is not None:
                break
        return before, pid, dropped, m.rank(SIX)

    before, pid, (pid_after, started, completed), out = run(go())
    assert before                                           # the lapse really hit a half-done pass
    assert pid_after == pid + 1 and started is None and completed is None
    ages = [x["age_s"] for x in out["rows"] + out["rest"]]
    assert len(ages) == 6 and max(ages) - min(ages) < 600
    assert out["last_pass_s"] is not None and out["last_pass_s"] < 600


def test_negative_a_lapse_keeps_the_last_completed_pass():
    async def go():
        m, p, c = mk()
        m.rank(SIX)
        for _ in range(200):
            await drive(m, p, c, 1, SIX)
            if m._pass_done_at is not None:
                break
        done = dict(m._completed)
        await drive(m, p, c, 10, SIX)                       # the next pass is under way
        c.t += R.RANK_LEASE_TTL_S + 5
        await m.sampler_step(c.t)
        return done, m

    done, m = run(go())
    assert m._completed == done and m._pass_started_at is None and not m._samplers()
    assert [x["symbol"] for x in m.rank(SIX)["rows"]]       # rows still served from that pass, with ages


def test_negative_a_pass_of_only_309s_closes_at_most_once_per_dwell():
    """N: every subscribe answers 309 (TWS / mobile hold the slots): no nonstop subscribe/cancel churn."""
    class Full(SpyFake):
        m = None

        async def subscribe(self, symbol, num_rows, ref_price=None):
            self.calls.append(("sub", symbol))
            asyncio.get_running_loop().call_soon(self.m.on_error, symbol, 309, "Max number of tickers has been reached")

    async def go():
        m, p, c = mk(provider=Full())
        p.m = m
        m.rank(SIX)
        for i in range(60):
            c.t += 1
            if i % 30 == 0:
                m.rank(SIX)
            await asyncio.sleep(0)
            m.tick_second(c.t)
            await m.sampler_step(c.t)
            await m.drain()
        return m, p, m.rank(SIX)

    m, p, out = run(go())
    assert len(subs(p)) <= 2 * len(SIX) and m._pass_id <= 60 // R.RANK_DWELL_S + 1
    assert out["rows"] == [] and {x["state"] for x in out["not_ranked"]} == {D.STATE_IB_LIMIT}


def test_a_pass_with_a_ranked_name_still_closes_as_soon_as_every_name_is_stamped():
    m, p, c, out = _full_pass()
    assert out["last_pass_s"] is not None and len(out["rows"]) == 5


def test_negative_a_one_sided_last_column_keeps_mid_and_the_pct_from_mid():
    """N: a last column with no asks never blanks mid / spread / dist_pct: they come from the last FULL column."""
    cols = flat(3) + [col(3, BIDS, [])]
    s = R.summarise(cols, dwell_s=30)
    assert s["n_s"] == 4 and s["mid"] == 10.005 and s["spread_pct"] == 0.1
    assert s["wall"] is not None and s["wall"]["dist_pct"] is not None
    one = R.summarise(flat(3), dwell_s=30)
    assert s["wall"]["dist_pct"] == round(100.0 * (s["wall"]["price"] - 10.005) / 10.005, 3)
    assert one["mid"] == s["mid"]


# ── G10 / supervision ──────────────────────────────────────────────────────────────────────────────────────────
def test_negative_tick_second_never_reaches_the_sampler():
    tree = ast.parse(SVC_SRC)
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "tick_second")
    names = {n.attr for n in ast.walk(fn) if isinstance(n, ast.Attribute)}
    assert not names & {"sampler_step", "_sample_start", "_sample_stop", "subscribe", "unsubscribe", "_close_pass"}


def test_the_sampler_is_supervised_and_reported():
    async def go():
        async def fsleep(d):
            await asyncio.sleep(3600)

        m, p, c = mk()
        m._sleep = fsleep
        await m.start()
        await asyncio.sleep(0)
        st = m.status()
        await m.stop()
        return st

    st = run(go())
    assert st["tasks"]["sampler"] == "alive"


def test_the_sampler_loop_counts_an_error_and_goes_on():
    class _Stop(BaseException):
        pass

    async def go():
        m, p, c = mk()
        n = {"steps": 0, "sleeps": 0}

        async def bad(now=None):
            n["steps"] += 1
            if n["steps"] == 1:
                raise ValueError("bad step")

        async def fsleep(d):
            n["sleeps"] += 1
            if n["sleeps"] > 3:
                raise _Stop()

        m.sampler_step = bad
        m._sleep = fsleep
        with pytest.raises(_Stop):
            await m._sampler_loop()
        return m, n

    m, n = run(go())
    assert n["steps"] == 3 and m._tasks["action_errors"] == 1 and "sampler" in m._tasks["last_error"]


# ── HTTP POST /rank ────────────────────────────────────────────────────────────────────────────────────────────
def _client(m):
    return TestClient(S.build_app(m))


def test_http_rank_sets_the_lease_and_answers_the_payload():
    m, p, c = mk()
    r = _client(m).post("/rank", json={"symbols": ["aaa", "BBB", "aaa"], "by": "book_usd"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store, private"
    body = json.loads(r.text, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    assert list(body) == TOP_KEYS and body["by"] == "book_usd" and body["universe_n"] == 2
    assert m._universe == ["AAA", "BBB"] and m._lease_until == c.t + R.RANK_LEASE_TTL_S


def test_negative_http_bad_by_falls_back():
    m, p, c = mk()
    body = _client(m).post("/rank", json={"symbols": ["AAA"], "by": "monster"}).json()
    assert body["by"] == R.RANK_BY_DEFAULT


def test_negative_http_over_the_hard_cap_is_400():
    m, p, c = mk()
    syms = [f"A{i}" for i in range(D.MAX_SYMBOLS_HARD + 1)]
    r = _client(m).post("/rank", json={"symbols": syms})
    assert r.status_code == 400 and m._universe == [] and m._lease_until == 0.0


@pytest.mark.parametrize("body", [{"symbols": ["../x"]}, {"symbols": ["AAA", 5]}])
def test_negative_http_bad_symbol_is_400(body):
    m, p, c = mk()
    r = _client(m).post("/rank", json=body)
    assert r.status_code == 400 and r.json()["text"] == "bad symbol" and m._universe == []


@pytest.mark.parametrize("raw", [b"not json", b"[]", b'{"symbols": "AAA"}', b"{}", b""])
def test_negative_http_bad_body_is_400_and_takes_no_lease(raw):
    m, p, c = mk()
    r = _client(m).post("/rank", content=raw)
    assert r.status_code == 400 and m._lease_until == 0.0


def test_http_an_empty_watch_is_an_empty_universe():
    m, p, c = mk()
    body = _client(m).post("/rank", json={"symbols": []}).json()
    assert body["universe_n"] == 0 and body["rows"] == [] and body["not_ranked"] == []
