"""SEPA Short Term WP-4 — deals, filters, build, API (spec sepa_short_term v2.1 §2, §2.1, §2.2, §3, §5.2, §5.4, §7).

Negative cases are the point: unknown is never a fail; a pinned name, a stop over 10% away, a no-stop row and a
correction never reach Ready or Buy-ready; no switch makes a blocked name eligible; a deal is invisible one second
before its acceptance time; an as-of cut never sees a later bar; a developing bar never enters an answer; an empty
price read is an error, never "0 names"; NaN never reaches a reply; nothing writes, fetches, trades or calls the live
setup scans; signed-out users are refused.

The frozen bars (`tests/_sst_fixtures.py`) prove behaviour. They choose no number.
"""
from __future__ import annotations

import builtins
import copy
import importlib.util
import itertools
import json
import math
import socket
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _sst_fixtures as FX  # noqa: E402

from sepa.short_term import bars as B  # noqa: E402
from sepa.short_term import build as BLD  # noqa: E402
from sepa.short_term import deals as D  # noqa: E402
from sepa.short_term import filters as F  # noqa: E402
from sepa.short_term import rules as R  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
SWEEP = REPO / "scripts" / "sst_deal_sweep.py"
EMPTY_DEALS = {"schema": D.SCHEMA, "reviewed_at": "2026-12-24", "records": []}
UTC = timezone.utc
NO_STORE = {"next": {}, "last": {}, "dilution": {}, "errors": {}}
# Every build in this file: the static ETF list and the earnings / dilution reads are injected (no store read).
BKW = {"etf_list": ("SPY", "QQQ", "IWM"), "gather_fn": lambda syms: copy.deepcopy(NO_STORE)}


# ════════════════════════════════════════════ helpers ═════════════════════════════════════════════════════════
def mk(sym="AAA", rule="SST-PP", state="ready", pivot=100.0, stop=95.0, last=98.0, rs=90, *, liquid=True,
       falling=False, under=False, cross=None, **kw):
    row = {"symbol": sym, "rule": rule, "state": state, "sub": None, "pivot": pivot, "stop": stop,
           "last_close": last, "rs": rs, "cross": {"state": cross} if cross else None, "facts": {}, "reasons": [],
           "trend200": {"falling": falling, "price_under": under},
           "liquidity": {"liquid": liquid, "known": liquid is not None}}
    row.update(kw)
    return row


def nodeal():
    """A name a dated review found no deal for. [2026-12-24, his answer 4] A name NOT CHECKED is never Ready or
    Buy-ready any more, so the rows these tests call clean carry a reviewed no-deal record (`unchecked()` is the old
    input, kept for the tests about it)."""
    return {"status": D.NO_DEAL_FOUND, "tripwire": {"fired": False}}


def unchecked():
    return {"status": D.NOT_CHECKED, "tripwire": {"fired": False}}


def deal(status, **kw):
    d = {"status": status, "tripwire": {"fired": False}}
    d.update(kw)
    return d


def scan_from_fixtures(extra_fail=("ZZZNOBARS",), etf=("SPY",)):
    rows = []
    for s, r in FX.scan_rows().items():
        last = float(FX.frame(s)["close"].iloc[-1]) if (FX.FIXTURE_DIR / f"{s}.json").exists() else None
        rows.append({"symbol": s, "rs_rank": r.get("rs"), "is_etf": bool(r.get("etf")) or s in etf,
                     "is_candidate": bool(r.get("cand")), "last_close": last,
                     "trend": {"passed": r.get("passed"), "pass_all": r.get("passed") == 8,
                               "checks": {"rs_rank_at_least_70": (r.get("rs") or 0) >= 70}},
                     "stage": {"stage": r.get("stage")}, "entry_exit": {}})
    for s in etf:
        if not any(r["symbol"] == s for r in rows):
            rows.append({"symbol": s, "rs_rank": None, "is_etf": True, "is_candidate": False, "last_close": None,
                         "trend": {}, "stage": {}, "entry_exit": {}})
    fails = [{"symbol": s, "skipped": True, "error": "under 220 bars"} for s in extra_fail]
    fails.append({"symbol": "QQQ", "skipped": True, "error": "benchmark ETF — excluded from scan by design"})
    return {"generated_at": 1798146082, "all_results": rows, "permanent_failures": fails}


def fixture_load(symbols, *, overrides=None):
    out = {}
    for s in symbols:
        if (FX.FIXTURE_DIR / f"{s}.json").exists():
            out[s] = (overrides or {}).get(s) or FX.meta(s)
    return out


def stub(plan):
    """A detector built from {SYM: [row, …]} — rows may be callables of (closed, ctx)."""
    def read(c, ctx):
        out = []
        for r in plan.get(ctx["symbol"], []):
            out.append(r(c, ctx) if callable(r) else dict(r))
        return out
    return read


def near(rule="SST-PP", state="ready", below_pct=1.0, stop_pct=5.0, **kw):
    """A row whose pivot sits `below_pct` above the last close (Ready) and stop `stop_pct` under the pivot."""
    def f(c, ctx):
        last = float(c["closed"]["close"].iloc[-1])
        piv = last * (1 + below_pct / 100)
        row = {"rule": rule, "state": state, "sub": None, "pivot": piv, "stop": piv * (1 - stop_pct / 100),
               "cross": {"state": "not_crossed"}, "facts": {}, "reasons": []}
        row.update(kw)
        return row
    return f


def broke(rule="SST-PP", above_pct=1.0, stop_pct=5.0, **kw):
    """A Buy-ready row: crossed, last close `above_pct` over the pivot, stop `stop_pct` under it."""
    def f(c, ctx):
        last = float(c["closed"]["close"].iloc[-1])
        piv = last / (1 + above_pct / 100)
        row = {"rule": rule, "state": "buy_ready", "sub": None, "pivot": piv, "stop": piv * (1 - stop_pct / 100),
               "cross": {"state": "crossed", "sessions_ago": 1}, "facts": {}, "reasons": []}
        row.update(kw)
        return row
    return f


def build_with(plan, *, deals_doc=None, as_of=None, scan=None, load_fn=None, missing=()):
    return BLD.build(scan_fn=lambda: scan or scan_from_fixtures(), load_fn=load_fn or fixture_load,
                     detectors=([("stub", stub(plan))], list(missing)), deals_doc=deals_doc, as_of=as_of,
                     session=as_of or FX.AS_OF, **BKW)


def rows_of(reply, state=None):
    out = []
    for sec in reply["sections"]:
        for st in F.LISTED:
            if state is None or st == state:
                out.extend(sec[st])
    return out


# ════════════════════════════════════════════ deals ═══════════════════════════════════════════════════════════
def test_deals_file_validates_and_holds_the_first_entries():
    doc = D.load()
    recs = {r["symbol"]: r for r in doc["records"]}
    assert doc["schema"] == D.SCHEMA and doc["reviewed_at"] == "2026-12-25", "the newest review (the 12-25 sweep)"
    assert recs["BRZE"]["cash_per_share"] == 47.50 and recs["BRZE"]["first_public_at"] == "2026-10-20T13:11:21Z"
    assert recs["BMBL"]["cash_per_share"] == 6.05 and recs["BMBL"]["first_public_at"] == "2026-10-13T12:56:00Z"
    assert recs["SGRY"]["first_public_at"] == "2026-10-26T13:03:42Z"
    sus = {"ARX", "CCC", "ADT", "PTC", "LIND", "BWIN", "INSM", "BILL", "MKTX", "VRNS", "LNTH", "CZR", "PAG", "SLAB"}
    assert {s for s, r in recs.items() if r["status"] == D.SUSPECT} == sus
    assert "OPCH" not in recs and "TXNM" not in recs           # flat, no deal form: the tripwire covers them


def test_sgry_blocking_filing_of_2026_11_25_was_read_and_sets_the_status():
    """The WP-4 blocking step: the 11-25 8-K is on file as READ, it changes no terms, and SGRY is contested."""
    rec = {r["symbol"]: r for r in D.load()["records"]}["SGRY"]
    ev = {e["accession"]: e for e in rec["evidence"]}
    e = ev["0001104659-26-131732"]
    assert e["accepted_at"] == "2026-11-25T02:01:27Z" and e["read"].startswith("WP-4")
    assert "NOT changed" in e["proves"]
    assert [t["cash_per_share"] for t in rec["terms_history"]] == [23.50, 25.00]
    assert rec["status"] == D.CONTESTED
    s = D.status("SGRY", None, last=27.75)
    assert s["status"] == D.CONTESTED and s["cash_per_share"] == 25.00
    assert s["last_vs_terms_pct"] == pytest.approx(11.0)
    assert "pinned" not in (s["row_text"] or "") and "pinned" not in (s["chip"] or "")
    assert "$28" not in json.dumps(rec["terms_history"])     # the $28.00 is not confirmed from a filing


def test_a_deal_is_invisible_one_second_before_its_acceptance_time():
    t = datetime(2026, 10, 20, 13, 11, 21, tzinfo=UTC)
    assert D.status("BRZE", t - timedelta(seconds=1))["status"] == D.NOT_CHECKED
    assert D.status("BRZE", t)["status"] == D.CONFIRMED_CASH
    t2 = datetime(2026, 10, 13, 12, 56, 0, tzinfo=UTC)
    assert D.status("BMBL", t2 - timedelta(seconds=1))["status"] == D.NOT_CHECKED
    assert D.status("BMBL", t2 + timedelta(seconds=1))["status"] == D.CONFIRMED_CASH


def test_sgry_history_as_of_each_filing():
    before = datetime(2026, 10, 26, 13, 3, 41, tzinfo=UTC)
    assert D.status("SGRY", before, last=23.0)["status"] == D.NOT_CHECKED
    mid = datetime(2026, 11, 1, tzinfo=UTC)
    s = D.status("SGRY", mid, last=23.40)
    assert s["status"] == D.CONFIRMED_CASH and s["cash_per_share"] == 23.50
    assert all(e["accession"] != "0001104659-26-124236" for e in s["evidence"])       # later filing not seen
    assert D.status("SGRY", mid, last=24.00)["status"] == D.CONTESTED                  # above terms
    late = datetime(2026, 11, 9, 14, 15, 24, tzinfo=UTC)
    s2 = D.status("SGRY", late, last=24.00)
    assert s2["status"] == D.CONTESTED and s2["cash_per_share"] == 25.00 and s2["basis"] == "reviewed file"


def test_below_terms_stays_confirmed_and_no_price_is_not_a_guess():
    assert D.status("BRZE", None, last=46.69)["status"] == D.CONFIRMED_CASH
    s = D.status("BRZE", None, last=None)
    assert s["status"] == D.CONFIRMED_CASH and s["last_vs_terms_pct"] is None


def test_a_date_counts_until_23_59_59_et_of_that_day():
    assert D.as_moment(date(2026, 10, 20)) == datetime(2026, 10, 21, 3, 59, 59, tzinfo=UTC)          # EDT
    assert D.as_moment(date(2026, 12, 24)) == datetime(2026, 12, 25, 4, 59, 59, tzinfo=UTC)          # EST
    assert D.status("BRZE", date(2026, 10, 19))["status"] == D.NOT_CHECKED
    assert D.status("BRZE", date(2026, 10, 20))["status"] == D.CONFIRMED_CASH


def test_suspects_count_only_from_the_review_day():
    assert D.status("LIND", date(2026, 12, 1))["status"] == D.NOT_CHECKED
    s = D.status("LIND", None)
    assert s["status"] == D.SUSPECT and s["chip"] == "Deal form on file, terms not confirmed"
    assert s["row_text"] == "cash deal not confirmed"


def _doc(*recs):
    return {"schema": D.SCHEMA, "reviewed_at": "2026-12-24", "records": list(recs)}


def _rec(sym="TTT", status=D.CONFIRMED_CASH, **kw):
    r = {"symbol": sym, "status": status, "first_public_at": "2026-06-01T13:00:00Z",
         "status_history": [{"at": "2026-06-01T13:00:00Z", "status": D.CONFIRMED_CASH}],
         "terms_history": [{"at": "2026-06-01T13:00:00Z", "cash_per_share": 10.0}], "evidence": []}
    r.update(kw)
    return r


def test_terminated_is_eligible_again_from_that_filing_and_names_the_gap_day():
    rec = _rec(status=D.TERMINATED, status_history=[
        {"at": "2026-06-01T13:00:00Z", "status": D.CONFIRMED_CASH},
        {"at": "2026-08-03T20:30:00Z", "status": D.TERMINATED}])
    doc = _doc(rec)
    assert D.status("TTT", datetime(2026, 7, 1, tzinfo=UTC), doc=doc)["status"] == D.CONFIRMED_CASH
    s = D.status("TTT", datetime(2026, 9, 1, tzinfo=UTC), doc=doc)
    assert s["status"] == D.TERMINATED and s["gap_day"] == "2026-06-01"
    assert s["chip"] is None and s["row_text"] is None


def test_gap_day_rolls_after_the_close_and_over_a_weekend():
    assert D.gap_day({"first_public_at": "2026-10-20T13:11:21Z"}) == date(2026, 10, 20)
    assert D.gap_day({"first_public_at": "2026-11-25T02:01:27Z"}) == date(2026, 11, 24 + 1)     # 21:01 ET → next day
    assert D.gap_day({"first_public_at": "2026-12-18T22:00:00Z"}) == date(2026, 12, 21)        # Fri evening → Mon


@pytest.mark.parametrize("bad", [
    _doc(_rec(), _rec()),
    _doc(_rec(status="pinned")),
    _doc(_rec(first_public_at=None)),
    _doc(_rec(status_history=[{"at": None, "status": D.CONFIRMED_CASH}])),
    {"schema": "other", "records": []},
])
def test_deal_file_validation_refuses_bad_records(bad, tmp_path):
    p = tmp_path / "d.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        D.load(p)


def test_public_lists_terms_last_and_chip_and_nothing_not_yet_public():
    body = D.public(None, last_by_symbol={"SGRY": 27.75, "BRZE": 46.69})
    by = {d["symbol"]: d for d in body["deals"]}
    assert by["BRZE"]["chip"] == "⚠ Pending cash deal" and by["BRZE"]["cash_per_share"] == 47.5
    assert by["SGRY"]["status"] == D.CONTESTED and by["SGRY"]["last"] == 27.75
    assert body["counts"][D.SUSPECT] == 14
    early = D.public(datetime(2026, 10, 1, tzinfo=UTC))
    assert early["deals"] == []


# ── the tripwire ───────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("sym,as_of", [("BRZE", date(2026, 11, 3)), ("BMBL", date(2026, 10, 27))])
def test_tripwire_b_fires_ten_sessions_after_the_news_while_a_does_not(sym, as_of):
    c = B.closed(FX.meta(sym), as_of=as_of)
    tw = D.tripwire(c["closed"])
    assert tw["fired"] is True and tw["reason"] == "b"
    assert tw["a"]["range_pct"] > R.param("SST-F1", "tripwire_a_range_max_pct")
    assert tw["b"]["range_pct"] < R.param("SST-F1", "tripwire_b_range_max_pct")
    assert tw["b"]["sessions_since"] == 10


def test_tripwire_b_does_not_cover_a_jump_under_five_sessions_old():
    c = B.closed(FX.meta("BRZE"), as_of=date(2026, 10, 23))      # 3 sessions after 10-20
    tw = D.tripwire(c["closed"])
    assert tw["b"]["sessions_since"] < R.param("SST-F1", "tripwire_b_min_sessions")
    assert tw["b"]["range_pct"] is None and tw["fired"] is False


def test_tripwire_short_history_is_unknown_never_a_hit():
    df = FX.synth(FX.market_days(date(2026, 12, 1), date(2026, 12, 4)), high_pad=0.0001, low_pad=0.0001)
    tw = D.tripwire(df)
    assert tw["a"] is None and tw["b"]["range_pct"] is None and tw["fired"] is False
    assert D.tripwire(None)["fired"] is False


def test_tripwire_misses_a_name_that_moves_and_misses_sgry():
    assert D.tripwire(B.closed(FX.meta("CALY"))["closed"])["fired"] is False
    assert D.tripwire(B.closed(FX.meta("SGRY"))["closed"])["fired"] is False    # a flat range is a hint only


def test_tripwire_follows_the_rule_parameters():
    df = B.closed(FX.meta("BRZE"), as_of=date(2026, 11, 3))["closed"]
    with R.patched("SST-F1", "tripwire_b_range_max_pct", 1.0):
        assert D.tripwire(df)["fired"] is False


# ════════════════════════════════════════════ filters.cap ═════════════════════════════════════════════════════
def test_a_clean_ready_row_stays_ready_and_prints_its_limits():
    r = F.cap(mk(state="ready", pivot=100, stop=95, last=98), nodeal(), "not_correction")
    assert r["state"] == "ready" and r["state_uncapped"] == "ready" and not r["caps"]
    assert r["stop_pct"] == pytest.approx(5.0) and r["buy_above"] == 100
    assert r["max_buy"] == pytest.approx(min(100 * 1.03, 100 + R.param("SST-F2", "ext_max_r") * 5))
    assert r["max_spread"] == pytest.approx(R.param("SST-F6", "spread_max_r") * 5)
    assert r["spread_status"] == "not checked" and r["spread_r"] is None


def test_r_cap_tight_stop_makes_one_percent_extended_but_a_wide_stop_does_not():
    tight = F.cap(mk(state="buy_ready", pivot=100, stop=98, last=101, cross="crossed"), nodeal(), "not_correction")
    assert tight["state"] == "watch" and any(c["code"] == "F2" for c in tight["caps"])
    assert "extended 1.0%, 0.5R" in tight["reasons"]
    wide = F.cap(mk(state="buy_ready", pivot=100, stop=91, last=101, cross="crossed"), nodeal(), "not_correction")
    assert wide["state"] == "buy_ready" and not wide["caps"]
    assert wide["stop_pct"] == pytest.approx((101 - 91) / 101 * 100)


def test_ext_max_r_at_passes_and_just_over_is_watch():
    lim = R.param("SST-F2", "ext_max_r")
    at = F.cap(mk(state="buy_ready", pivot=100, stop=98, last=100 + lim * 2, cross="crossed"), nodeal(), "x")
    over = F.cap(mk(state="buy_ready", pivot=100, stop=98, last=100 + lim * 2 + 0.01, cross="crossed"), nodeal(), "x")
    assert at["state"] == "buy_ready" and over["state"] == "watch"


def test_three_percent_ceiling_at_passes_and_over_is_watch():
    """Isolated with the R cap widened: with EXT_MAX_R 0.33 and the 10% stop rule both on, a Buy-ready close can
    never be more than about 2.5% over the pivot, so the 3% line does not bind on its own (a fact, not a change)."""
    with R.patched("SST-F2", "ext_max_r", 10):
        at = F.cap(mk(state="buy_ready", pivot=100, stop=94, last=103.0, cross="crossed"), nodeal(), "x")
        over = F.cap(mk(state="buy_ready", pivot=100, stop=94, last=103.01, cross="crossed"), nodeal(), "x")
    assert at["state"] == "buy_ready" and over["state"] == "watch" and "extended 3.0%, 0.5R" in over["reasons"]


def test_spread_cap_at_and_over_and_absent_or_undated_is_not_checked():
    lim = R.param("SST-F6", "spread_max_r")
    row = mk(state="ready", pivot=100, stop=98, last=99)
    q_at = {"bid": 99.0, "ask": 99.0 + lim * 2, "as_of": "2026-12-24T15:59:00-05:00"}
    q_over = {"bid": 99.0, "ask": 99.0 + lim * 2 + 0.01, "as_of": "2026-12-24T15:59:00-05:00"}
    assert F.cap(row, nodeal(), "x", spread=q_at)["state"] == "ready"
    over = F.cap(row, nodeal(), "x", spread=q_over)
    assert over["state"] == "watch" and any(c["code"] == "F6_spread" for c in over["caps"])
    none = F.cap(row, nodeal(), "x")
    undated = F.cap(row, nodeal(), "x", spread={"bid": 1, "ask": 50})
    for r in (none, undated):
        assert r["state"] == "ready" and r["spread_status"] == "not checked" and r["spread_r"] is None


def test_stop_exactly_ten_percent_passes_ten_point_one_is_watch():
    ok = F.cap(mk(state="ready", pivot=100, stop=90, last=97), nodeal(), "x")
    bad = F.cap(mk(state="ready", pivot=100, stop=89.9, last=97), nodeal(), "x")
    assert ok["state"] == "ready" and ok["stop_pct"] == pytest.approx(10.0)
    assert bad["state"] == "watch" and "stop 10.1% away, over 10%" in bad["reasons"]


def test_after_a_break_the_stop_distance_is_from_the_last_close():
    r = F.cap(mk(state="buy_ready", pivot=100, stop=91, last=102, cross="crossed"), nodeal(), "x")
    assert r["entry"] == 102 and r["stop_pct"] == pytest.approx((102 - 91) / 102 * 100)
    assert r["state"] == "watch"                                  # 10.8% from the close: blocked


@pytest.mark.parametrize("stop", [100.0, 101.0, None])
def test_stop_at_or_over_the_pivot_or_missing_is_never_ready(stop):
    for st in ("ready", "buy_ready"):
        r = F.cap(mk(state=st, pivot=100, stop=stop, last=99), nodeal(), "x")
        assert r["state"] == "watch" and "no stop below the pivot" in r["reasons"]
        assert r["risk_r"] is None and r["max_buy"] is None


@pytest.mark.parametrize("st,code,text", [
    (D.CONFIRMED_CASH, "F1", "cash deal pending"),
    (D.CONTESTED, "F1_contested", "cash deal pending, trading above terms"),
    (D.SUSPECT, "F1_suspect", "cash deal not confirmed"),
])
def test_a_pinned_contested_or_suspect_name_is_never_ready(st, code, text):
    for s in ("ready", "buy_ready"):
        r = F.cap(mk(state=s, pivot=100, stop=96, last=(99 if s == "ready" else 101), cross="crossed"
                     if s == "buy_ready" else None), deal(st), "not_correction")
        assert r["state"] == "watch" and r["state_uncapped"] == "watch"
        assert any(c["code"] == code for c in r["caps"]) and any(x.startswith(text) for x in r["reasons"])


def test_tripwire_hit_on_an_unchecked_name_is_watch_and_a_terminated_deal_is_eligible():
    r = F.cap(mk(state="ready"), {"status": D.NOT_CHECKED, "tripwire": {"fired": True}}, "x")
    assert r["state"] == "watch" and "looks price-pinned, deal not checked" in r["reasons"]
    t = F.cap(mk(state="ready"), deal(D.TERMINATED), "x")
    assert t["state"] == "ready"
    n = F.cap(mk(state="ready"), nodeal(), "x")
    assert n["state"] == "ready" and "deal not checked" not in n["tags"] + n["reasons"]
    # [2026-12-24, his answer 4] Not checked is no longer a tag on a Ready row: it is Watch, in its own fold.
    u = F.cap(mk(state="ready"), unchecked(), "x")
    assert u["state"] == "watch" and "deal not checked" in u["reasons"] and u["needs_deal_check"] is True


def test_correction_caps_at_watch_and_says_only_the_market_blocks_this():
    r = F.cap(mk(state="buy_ready", pivot=100, stop=96, last=101, cross="crossed"), nodeal(), "correction")
    assert r["state"] == "watch" and r["state_uncapped"] == "buy_ready" and r["market_only_block"] is True
    assert "market in correction" in r["reasons"] and "only the market blocks this" in r["reasons"]
    both = F.cap(mk(state="ready", stop=80), nodeal(), "correction")           # stop 20% away too
    assert both["state"] == "watch" and both["state_uncapped"] == "watch" and both["market_only_block"] is False
    assert "only the market blocks this" not in both["reasons"]


def test_unknown_market_caps_nothing_and_is_bull_regime_values_map():
    assert F.cap(mk(state="ready"), nodeal(), "unknown")["state"] == "ready"
    assert F.cap(mk(state="ready"), nodeal(), None)["state"] == "ready"
    assert F.regime_state(True) == "not_correction" and F.regime_state(False) == "correction"
    assert F.regime_state(None) == "unknown" and F.regime_state({"state": "correction"}) == "correction"
    assert F.regime_state("garbage") == "unknown"


def test_forming_and_watch_keep_their_state_in_a_correction():
    for st in ("forming", "watch"):
        r = F.cap(mk(state=st), nodeal(), "correction")
        assert r["state"] == st and r["market_only_block"] is False


def test_falling_200_day_under_is_watch_above_is_a_tag_unknown_is_said():
    under = F.cap(mk(state="ready", falling=True, under=True), nodeal(), "x")
    assert under["state"] == "watch" and "under a falling 200-day" in under["reasons"]
    above = F.cap(mk(state="ready", falling=True, under=False), nodeal(), "x")
    assert above["state"] == "ready" and "200-day still falling" in above["tags"]
    unk = F.cap(mk(state="ready", falling=None, under=None), nodeal(), "x")
    assert unk["state"] == "ready" and "200-day direction unknown" in unk["tags"]


def test_possible_split_blocks_buy_ready_only():
    b = F.cap(mk(state="buy_ready", pivot=100, stop=96, last=101, cross="crossed", flags=["possible_split"]),
              nodeal(), "x")
    assert b["state"] == "watch" and "possible split" in b["reasons"]
    r = F.cap(mk(state="ready", flags=["possible_split"]), nodeal(), "x")
    assert r["state"] == "ready"


@pytest.mark.parametrize("rule", ["SST-S1M", "SST-S5M", "SST-S5W", "SST-BT"])
def test_pool_rows_never_leave_pool_and_carry_caps_as_tags(rule):
    r = F.cap(mk(rule=rule, state="pool", pivot=None, stop=None, falling=True, under=True), deal(D.CONFIRMED_CASH),
              "correction")
    assert r["state"] == "pool" and r["state_uncapped"] == "pool"
    assert "cash deal pending" in r["tags"] and r["reasons"] == []
    with pytest.raises(ValueError):
        F.cap(mk(rule=rule, state="watch"), nodeal(), "x")
    with pytest.raises(ValueError):
        F.cap(mk(rule=rule, state="ready"), nodeal(), "x")


def test_a_reclaim_with_no_pivot_or_stop_never_leaves_pool():
    r = F.cap(mk(rule="SST-BT", state="pool", pivot=None, stop=None), nodeal(), "not_correction")
    assert r["state"] == "pool" and r["risk_r"] is None


def test_cap_rejects_unknown_rules_and_unlisted_states():
    with pytest.raises(ValueError):
        F.cap(mk(rule="SST-F1"), nodeal(), "x")
    with pytest.raises(ValueError):
        F.cap(mk(state="none"), nodeal(), "x")


def _grid():
    rows = []
    for st, piv, stop, last, cross in [("ready", 100, 95, 98, None), ("ready", 100, 89, 98, None),
                                       ("buy_ready", 100, 97, 101, "crossed"), ("buy_ready", 100, 98, 102.5,
                                                                               "crossed"),
                                       ("buy_ready", 100, 95, 104, "crossed"), ("watch", 100, 95, 92, None),
                                       ("forming", None, None, 50, None), ("ready", 100, 100, 99, None)]:
        for dl in (D.NOT_CHECKED, D.CONFIRMED_CASH, D.CONTESTED, D.SUSPECT, D.TERMINATED):
            for fall, under in ((False, False), (True, True), (True, False)):
                rows.append((mk(state=st, pivot=piv, stop=stop, last=last, cross=cross, falling=fall, under=under),
                             deal(dl)))
    return rows


def test_cap_never_raises_a_state():
    order = {"buy_ready": 3, "ready": 2, "watch": 1, "forming": 0}
    for row, dl in _grid():
        for reg in ("correction", "not_correction", "unknown"):
            c = F.cap(row, dl, reg)
            assert order[c["state"]] <= order[row["state"]]
            assert order[c["state_uncapped"]] <= order[row["state"]]


# ════════════════════════════════════════════ filters.apply ═══════════════════════════════════════════════════
def _section_rows(reg):
    raw = [
        (mk("A", state="buy_ready", pivot=100, stop=96, last=101, cross="crossed", rs=95), nodeal()),
        (mk("B", state="ready", rs=62), nodeal()),
        (mk("C", state="buy_ready", pivot=100, stop=98, last=102, cross="crossed", rs=91), nodeal()),
        (mk("D", state="ready", rs=88, falling=True, under=True), nodeal()),
        (mk("E", state="buy_ready", pivot=100, stop=96, last=101, cross="crossed", rs=97), deal(D.CONFIRMED_CASH)),
        (mk("F", state="ready", rs=None), nodeal()),
        (mk("G", state="ready", rs=80, liquid=False), nodeal()),
        (mk("H", state="ready", rs=80, liquid=None), nodeal()),
        (mk("I", state="ready", rs=85, stop=88), nodeal()),
        (mk("J", state="ready", rs=99), deal(D.CONTESTED)),
        (mk("K", state="watch", rs=75), deal(D.SUSPECT)),
        (mk("L", state="forming", pivot=None, stop=None, rs=72), nodeal()),
    ]
    return [F.cap(r, d, reg) for r, d in raw]


BLOCKED = {"C", "D", "E", "I", "J", "K"}


@pytest.mark.parametrize("reg", ["correction", "not_correction", "unknown"])
def test_every_switch_combination_keeps_capped_names_out_of_ready_and_buy_ready(reg):
    capped = _section_rows(reg)
    base = None
    for combo in itertools.product((False, True), repeat=5):
        sw = dict(zip(("F1", "F2", "F3", "F4", "F5"), combo))
        out = F.apply("2", capped, sw, reg)
        elig = {r["symbol"] for st in ("ready", "buy_ready") for r in out[st]}
        assert not (elig & BLOCKED)
        if reg == "correction":
            assert not elig
        assert out["shown_n"] + out["hidden_n"] == out["total"] == len(capped)
        if base is None:
            base = elig
        everything = F.apply("2", capped, {k: False for k in sw}, reg)
        all_elig = {r["symbol"] for st in ("ready", "buy_ready") for r in everything[st]}
        assert elig <= all_elig                            # a switch can only hide, never add
        for st in F.LISTED:
            for r in out[st]:
                assert r["state"] == next(c for c in capped if c["symbol"] == r["symbol"])["state"]


def test_switching_f3_or_f5_off_reveals_only_with_a_tag():
    capped = _section_rows("not_correction")
    on = F.apply("2", capped, None, "not_correction")
    off = F.apply("2", capped, {"F3": False, "F5": False}, "not_correction")
    on_syms = {r["symbol"] for st in F.LISTED for r in on[st]}
    off_rows = {r["symbol"]: r for st in F.LISTED for r in off[st]}
    assert "B" not in on_syms and "G" not in on_syms
    assert "RS 62" in off_rows["B"]["tags"] and "under $20M a day" in off_rows["G"]["tags"]
    assert off_rows["B"]["state"] == "ready" and off_rows["G"]["state"] == "ready"


def test_unknown_rs_and_liquidity_are_shown_tagged_and_counted():
    out = F.apply("2", _section_rows("not_correction"), None, "not_correction")
    shown = {r["symbol"]: r for st in F.LISTED for r in out[st]}
    assert "F" in shown and "RS unknown" in shown["F"]["tags"]
    assert "H" in shown and "liquidity unknown" in shown["H"]["tags"]
    assert out["unknown"] == {"rs": 1, "liquidity": 1}


def test_cash_deals_hidden_by_default_and_contested_has_its_own_count():
    out = F.apply("2", _section_rows("not_correction"), None, "not_correction")
    assert out["hidden_by"]["F1"] == 1 and out["hidden_by"]["F1_contested"] == 1
    off = F.apply("2", _section_rows("not_correction"), {"F1": False}, "not_correction")
    w = {r["symbol"]: r for r in off["watch"]}
    assert "E" in w and "cash deal pending" in w["E"]["reasons"]
    assert "J" in w and any(x.startswith("cash deal pending, trading above terms") for x in w["J"]["reasons"])
    assert "K" in w                                     # a suspect is never hidden


def test_f2_and_f4_rows_are_shown_by_default_and_counted_as_moves():
    out = F.apply("2", _section_rows("not_correction"), None, "not_correction")
    w = {r["symbol"] for r in out["watch"]}
    assert {"C", "D"} <= w
    assert out["moved_to_watch"]["F2"] == 1 and out["moved_to_watch"]["F4"] == 1 and out["moved_to_watch"]["F6"] == 1
    folded = F.apply("2", _section_rows("not_correction"), {"F2": True, "F4": True}, "not_correction")
    assert folded["hidden_by"]["F2"] == 1 and folded["hidden_by"]["F4"] == 1


def test_rs_is_not_applied_on_5_month_wide_or_broken_trend():
    rows = [F.cap(mk("W", rule="SST-S5W", state="pool", pivot=None, stop=None, rs=40), nodeal(), "x"),
            F.cap(mk("T", rule="SST-BT", state="pool", pivot=None, stop=None, rs=8), nodeal(), "x"),
            F.cap(mk("S", rule="SST-S5M", state="pool", pivot=None, stop=None, rs=40), nodeal(), "x")]
    out4 = F.apply("4", rows[::2], None, "x")
    assert [r["symbol"] for r in out4["pool"]] == ["W"] and out4["hidden_by"]["F3"] == 1
    out5 = F.apply("5", rows[1:2], None, "x")
    assert [r["symbol"] for r in out5["pool"]] == ["T"]


def test_5_month_wide_shows_only_names_not_already_8_of_8_by_default():
    rows = [F.cap(mk("N", rule="SST-S5W", state="pool", pivot=None, stop=None, in_8_8=False), nodeal(), "x"),
            F.cap(mk("O", rule="SST-S5W", state="pool", pivot=None, stop=None, in_8_8=True), nodeal(), "x")]
    out = F.apply("4", rows, None, "x")
    assert [r["symbol"] for r in out["pool"]] == ["N"] and out["hidden_by"]["in_8_8"] == 1
    allw = F.apply("4", rows, {"S5W_NEW_ONLY": False}, "x")
    assert len(allw["pool"]) == 2


def test_each_state_ranked_rs_then_distance_then_symbol_unknown_rs_last():
    rows = [F.cap(mk(s, state="ready", rs=rs, last=last), nodeal(), "x")
            for s, rs, last in (("ZZ", 80, 99), ("AA", 80, 99), ("MM", 80, 95), ("QQ", 90, 96), ("NN", None, 99.5))]
    out = F.apply("2", rows, None, "x")
    assert [r["symbol"] for r in out["ready"]] == ["QQ", "AA", "ZZ", "MM", "NN"]


def test_correction_market_only_count_and_banner_words():
    out = F.apply("2", _section_rows("correction"), None, "correction")
    assert out["market_only_n"] == 3                    # A, and F / H: unknown RS or liquidity is never a fail
    assert F.BANNER["correction"] == "Market in correction. Watch only. The live setup scans sit out."
    assert F.BANNER["unknown"] == "market state unknown"


def test_count_line_prints_shown_hidden_and_unknown():
    out = F.apply("2", _section_rows("not_correction"), None, "not_correction")
    assert out["count_line"].startswith(f"Showing {out['shown_n']} of {out['total']}")
    assert "cash deal" in out["count_line"] and "RS under 70" in out["count_line"] and "unknown shown" in \
        out["count_line"]


def test_his_2_dollar_and_700_million_floors_stay_off():
    for name in ("filters.py", "build.py", "api.py", "deals.py"):
        src = (BACKEND / "sepa" / "short_term" / name).read_text()
        for bad in ("700_000_000", "700000000", "7e8", "MIN_CAP", "min_price", "market_cap"):
            assert bad not in src, (name, bad)
    cheap = F.cap(mk("PENNY", state="ready", pivot=1.6, stop=1.5, last=1.55, rs=95), nodeal(), "x")
    out = F.apply("2", [cheap], None, "x")
    assert [r["symbol"] for r in out["ready"]] == ["PENNY"]


# ════════════════════════════════════════════ build + serve ═══════════════════════════════════════════════════
def test_universe_is_scan_rows_plus_skipped_names_etfs_out_and_counts_add_up():
    e = build_with({})
    c = e["counts"]
    scan = scan_from_fixtures()
    assert c["etf"] == 2                                 # SPY (row) and the excluded benchmark QQQ
    assert c["scanned"] == len(scan["all_results"]) - 1 + 1      # rows less SPY, plus the skipped ZZZNOBARS
    assert c["scanned"] == c["no_bars"] + sum(c["unreadable"].values()) + c["read"]
    assert c["no_bars"] == 1                             # ZZZNOBARS: skipped by the scan, no bars stored
    syms, raw, compact, _ = BLD.universe(scan, etf_list=BKW["etf_list"])
    assert "ZZZNOBARS" in syms and "SPY" not in syms and "QQQ" not in syms and raw["CALY"] is scan["all_results"][
        [r["symbol"] for r in scan["all_results"]].index("CALY")]


def test_an_empty_price_read_is_an_error_never_zero_names():
    with pytest.raises(B.BarsUnavailable):
        build_with({}, load_fn=lambda syms: {})
    with pytest.raises(RuntimeError):
        BLD.build(scan_fn=lambda: None, load_fn=fixture_load, detectors=([], []), **BKW)


def test_missing_detectors_are_reported_not_served_as_empty():
    e = build_with({}, missing=("contraction", "broken_trend"))
    r = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS)
    assert r["detectors"]["missing"] == ["contraction", "broken_trend"]


def test_illegal_or_unlisted_detector_states_are_counted_never_listed():
    plan = {"CALY": [{"rule": "SST-BT", "state": "watch"}, {"rule": "SST-PP", "state": "none"},
                     {"rule": "SST-PP", "state": "unreadable"}, {"rule": "SST-S5M", "state": "ready"}]}
    e = build_with(plan)
    assert e["rows"] == []
    assert e["counts"]["illegal_state"] == {"SST-BT": 1, "SST-S5M": 1}
    assert e["counts"]["not_listed"]["SST-PP"] == {"none": 1, "unreadable": 1}


def test_a_detector_that_raises_on_one_name_does_not_sink_the_build():
    def boom(c, ctx):
        if ctx["symbol"] == "CALY":
            raise ZeroDivisionError("x")
        return None
    e = BLD.build(scan_fn=scan_from_fixtures, load_fn=fixture_load, detectors=([("boom", boom)], []), **BKW)
    assert e["counts"]["detector_errors"] == {"boom": 1} and e["counts"]["read"] > 20


def test_brze_is_hidden_by_f1_and_with_f1_off_is_watch_cash_deal_never_buy_ready():
    e = build_with({"BRZE": [broke(above_pct=0.5, stop_pct=2.0)]})
    for reg in ("not_correction", "correction", "unknown"):
        on = BLD.serve(e, regime=reg)
        assert not any(r["symbol"] == "BRZE" for r in rows_of(on))
        sec2 = next(s for s in on["sections"] if s["section"] == "2")
        assert sec2["hidden_by"]["F1"] == 1
        off = BLD.serve(e, regime=reg, switches={"F1": False})
        got = [r for r in rows_of(off) if r["symbol"] == "BRZE"]
        assert len(got) == 1 and got[0]["state"] == "watch" and "cash deal pending" in got[0]["reasons"]
        assert got[0]["deal"]["evidence_url"].startswith("https://www.sec.gov/")


def test_sgry_hidden_under_its_own_contested_count():
    e = build_with({"SGRY": [near()]})
    r = BLD.serve(e, regime="not_correction")
    sec2 = next(s for s in r["sections"] if s["section"] == "2")
    assert sec2["hidden_by"]["F1_contested"] == 1 and sec2["hidden_by"]["F1"] == 0


def test_brze_as_of_nov_3_with_an_empty_deals_file_reads_price_pinned():
    e = build_with({"BRZE": [near()]}, deals_doc=EMPTY_DEALS, as_of=date(2026, 11, 3))
    assert e["as_of"] == "2026-11-03" and e["names"]["BRZE"]["tripwire"]["fired"] is True
    r = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS)
    got = [x for x in rows_of(r) if x["symbol"] == "BRZE"][0]
    assert got["state"] == "watch" and "looks price-pinned, deal not checked" in got["reasons"]


def test_as_of_build_ignores_later_bars_and_later_deals():
    """No look-ahead: as of 2026-10-19 BRZE's deal is not public yet and no later bar is read."""
    e = build_with({"BRZE": [near()]}, as_of=date(2026, 10, 19))
    assert e["names"]["BRZE"]["close_date"] == "2026-10-19"
    r = BLD.serve(e, regime="not_correction")
    got = [x for x in rows_of(r) if x["symbol"] == "BRZE"][0]
    assert got["deal"]["status"] == D.NOT_CHECKED
    df = FX.frame("BRZE")
    assert got["last_close"] == pytest.approx(float(df[df.index.date <= date(2026, 10, 19)]["close"].iloc[-1]))


def test_a_developing_bar_never_reaches_the_row():
    m = FX.meta("CALY")
    early = {"frame": m["frame"], "cached_at": FX.epoch_et(date(2026, 12, 24), 12, 59)}
    load = lambda syms: fixture_load(syms, overrides={"CALY": early})          # noqa: E731
    # Built before the half-day close: the last completed session is 12-23 (refix 2026-12-24: the session is passed).
    e = BLD.build(scan_fn=scan_from_fixtures, load_fn=load, detectors=([("stub", stub({"CALY": [near()]}))], []),
                  session=date(2026, 12, 23), **BKW)
    got = e["names"]["CALY"]
    assert got["close_date"] == "2026-12-23"
    assert got["last_close"] == pytest.approx(float(m["frame"]["close"].iloc[-2]))
    # The same cache read after the 12-24 close is STALE: counted, never listed (finding WP-2/WP-4 #1).
    late = build_with({"CALY": [near()]}, load_fn=load)
    assert "CALY" not in late["names"] and late["counts"]["stale"] >= 1


def test_the_holiday_week_of_dec_21_counts_as_complete_on_dec_24():
    e = build_with({"CALY": [near()]})
    assert e["names"]["CALY"]["developing"] == {"week": False, "month": True}


def test_correction_shows_the_same_names_none_above_watch_and_keeps_the_uncapped_state():
    plan = {"CALY": [near(rule="SST-CH-MID")], "CUZ": [near(rule="SST-MO")], "DT": [broke(rule="SST-CH-MID")],
            "COMP": [{"rule": "SST-BT", "state": "pool", "pivot": None, "stop": None}]}
    e = build_with(plan, deals_doc=EMPTY_DEALS)
    ok = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS, switches={"F3": False, "F5": False})
    cor = BLD.serve(e, regime="correction", deals_doc=EMPTY_DEALS, switches={"F3": False, "F5": False})
    assert {r["symbol"] for r in rows_of(ok)} == {r["symbol"] for r in rows_of(cor)}
    assert not rows_of(cor, "ready") and not rows_of(cor, "buy_ready")
    by_ok = {(r["symbol"], r["rule"]): r["state"] for r in rows_of(ok)}
    for r in rows_of(cor):
        assert r["state_uncapped"] == by_ok[(r["symbol"], r["rule"])]
    assert cor["regime"]["banner"] == F.BANNER["correction"] and ok["regime"]["banner"] is None
    sec1 = next(s for s in cor["sections"] if s["section"] == "1")
    assert sec1["shown_n"] > 0                           # sections 1–3 are not emptied by the market
    unk = BLD.serve(e, regime="unknown", deals_doc=EMPTY_DEALS, switches={"F3": False, "F5": False})
    assert unk["regime"]["banner"] == "market state unknown"
    assert {(r["symbol"], r["rule"]): r["state"] for r in rows_of(unk)} == by_ok


def test_regime_comes_from_the_live_tabs_function(monkeypatch):
    from setups import universe as U
    calls = []
    monkeypatch.setattr(U, "is_bull_regime", lambda: calls.append(1) or False)
    assert BLD.current_regime() == "correction" and calls
    monkeypatch.setattr(U, "is_bull_regime", lambda: None)
    assert BLD.current_regime() == "unknown"


def test_also_in_lists_the_other_sections():
    e = build_with({"CALY": [near(rule="SST-CH-MID"), near(rule="SST-MO"),
                             {"rule": "SST-BT", "state": "pool", "pivot": None, "stop": None}]}, deals_doc=EMPTY_DEALS)
    r = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS, switches={"F3": False, "F5": False})
    mid = [x for x in rows_of(r) if x["rule"] == "SST-CH-MID"][0]
    assert sorted(mid["also_in"]) == ["SST-BT", "SST-MO"]


def test_terminated_deal_gap_day_may_not_supply_a_power_play_run():
    doc = _doc(_rec(sym="CALY", status=D.TERMINATED, first_public_at="2026-11-02T13:00:00Z", status_history=[
        {"at": "2026-11-02T13:00:00Z", "status": D.CONFIRMED_CASH},
        {"at": "2026-12-01T13:00:00Z", "status": D.TERMINATED}]))
    e = build_with({"CALY": [near(facts={"run_low_date": "2026-10-20", "run_high_date": "2026-11-20"}),
                             near(rule="SST-CH-MID")]}, deals_doc=doc)
    r = BLD.serve(e, regime="not_correction", deals_doc=doc, switches={"F3": False, "F5": False})
    rules = {x["rule"] for x in rows_of(r) if x["symbol"] == "CALY"}
    assert rules == {"SST-CH-MID"} and r["counts"]["deal_gap_run"] == 1


def test_counts_add_up_with_pool_included():
    plan = {"CALY": [near(rule="SST-CH-MID"), {"rule": "SST-BT", "state": "pool"}],
            "COMP": [{"rule": "SST-S5M", "state": "pool"}, {"rule": "SST-BT", "state": "pool"}],
            "CUZ": [near(rule="SST-MO")], "ONDS": [{"rule": "SST-BT", "state": "pool"}]}
    e = build_with(plan, deals_doc=EMPTY_DEALS)
    r = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS)
    listed = sum(e["counts"]["listed"].values())
    assert listed == 6
    assert sum(s["total"] for s in r["sections"]) == listed
    for s in r["sections"]:
        assert s["shown_n"] + s["hidden_n"] == s["total"]


def test_broken_trend_shows_comp_and_onds_with_their_rs_printed():
    plan = {"COMP": [{"rule": "SST-BT", "state": "pool"}], "ONDS": [{"rule": "SST-BT", "state": "pool"}]}
    e = build_with(plan, deals_doc=EMPTY_DEALS)
    r = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS)
    sec5 = next(s for s in r["sections"] if s["section"] == "5")
    rs = {x["symbol"]: x["rs"] for x in sec5["pool"]}
    assert rs == {"COMP": FX.scan_rows()["COMP"]["rs"], "ONDS": FX.scan_rows()["ONDS"]["rs"]}
    assert sec5["line"] == "A reclaim is not a setup. It needs a pivot and a stop."


def test_broken_trend_reader_output_is_wrapped_as_pool_and_skips_counted():
    def bt(c, ctx):
        if ctx["symbol"] == "PTEN":
            return {"section": "2", "pivot": 11.5, "stop": 10.0}
        return {"skip": "no_recent_reclaim"}
    e = BLD.build(scan_fn=scan_from_fixtures, load_fn=fixture_load, detectors=([("broken_trend", bt)], []),
                  deals_doc=EMPTY_DEALS, **BKW)
    rows = [x for x in e["rows"] if x["rule"] == "SST-BT"]
    assert [x["symbol"] for x in rows] == ["PTEN"] and rows[0]["state"] == "pool" and rows[0]["pivot"] is None
    assert e["counts"]["bt_skip"]["no_recent_reclaim"] == e["counts"]["read"] - 1


def test_name_without_a_scan_row_reads_not_in_latest_scan_and_type_unknown():
    scan = scan_from_fixtures()
    scan["all_results"] = [x for x in scan["all_results"] if x["symbol"] != "CALY"]
    scan["permanent_failures"].append({"symbol": "CALY", "skipped": True, "error": "under 220 bars"})
    e = build_with({"CALY": [near()]}, scan=scan, deals_doc=EMPTY_DEALS)
    n = e["names"]["CALY"]
    assert n["rs"] is None and n["rs_source"] == "not_in_latest_scan" and n["type"] == "type unknown"
    assert n["template"]["reason"] == "not_in_latest_scan"


def test_earnings_and_dilution_flags_come_from_the_broken_trend_context_reads():
    """One engine (`broken_trend_context.fields`): none on file is not 'none'; a failed read says so, never 0."""
    days = R.param("SST-STATE", "earnings_block_days")
    g = {"next": {"CALY": {"date": "2026-12-28", "days_to": days}}, "last": {}, "dilution": {}, "errors": {}}
    e = BLD.build(scan_fn=scan_from_fixtures, load_fn=fixture_load, session=FX.AS_OF, etf_list=BKW["etf_list"],
                  detectors=([("stub", stub({"CALY": [near()], "CUZ": [near()]}))], []), gather_fn=lambda s: g)
    ctx = {r["symbol"]: r["context"] for r in e["rows"]}
    assert ctx["CALY"]["earnings"]["in_blackout"]["value"] is True
    assert ctx["CUZ"]["earnings"]["next"]["reason"] == "none_on_file_within_30_days"
    assert ctx["CUZ"]["dilution"]["shares_yoy_pct"]["reason"] == "not_covered"

    def broken(syms):
        raise RuntimeError("down")
    from sepa import broken_trend_context as BTC
    e2 = BLD.build(scan_fn=scan_from_fixtures, load_fn=fixture_load, session=FX.AS_OF, etf_list=BKW["etf_list"],
                   detectors=([("stub", stub({"CALY": [near()]}))], []),
                   gather_fn=lambda s: BTC.gather(s, next_reader=lambda: broken(s), last_reader=broken,
                                                  dilution_reader=broken))
    c2 = e2["rows"][0]["context"]
    assert c2["earnings"]["next"]["reason"].startswith("store_unavailable")
    assert c2["dilution"]["shares_yoy_pct"]["value"] is None and e2["gather_errors"]


def test_trend200_and_liquidity_unknown_on_short_history_never_false():
    df = FX.synth(FX.market_days(date(2026, 3, 2), date(2026, 12, 24)))[:210]
    t = BLD.trend200(df)
    assert t["ma200"] is not None and t["falling"] is None
    short = FX.synth(FX.market_days(date(2026, 11, 2), date(2026, 12, 24)))
    assert BLD.liquidity(short) == {"liquid": None, "known": False, "avg_dollar_vol": None, "reason": "short history"}
    assert BLD.trend200(short)["price_under"] is None


def test_onds_reads_under_a_falling_200_day():
    t = BLD.trend200(FX.frame("ONDS"))
    assert t["falling"] is True and t["price_under"] is True


def test_nan_never_reaches_a_reply():
    from sepa.short_term import api as A
    e = build_with({"CALY": [near(facts={"x": float("nan"), "y": float("inf")})]}, deals_doc=EMPTY_DEALS)
    e["rows"][0]["rs"] = float("nan")
    body = A.clean(BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS))
    json.dumps(body, allow_nan=False)
    row = [x for x in rows_of(body)][0]
    assert row["facts"]["x"] is None and row["facts"]["y"] is None


def test_build_and_serve_write_nothing_fetch_nothing_and_never_touch_live_scans(monkeypatch):
    """§5.4 #5 / #6: file writes, Mongo writes and network patched to raise; load_prices, setups.cheat.scan_*,
    store.upsert_setups and trade_plan patched to raise. The regime read is injected (its one stated exception)."""
    import pathlib

    from analysis import trade_plan
    from sepa import prices
    from setups import cheat, store

    def boom(*a, **k):
        raise AssertionError("forbidden call")

    real_open = builtins.open

    def guarded_open(file, mode="r", *a, **k):
        if any(ch in mode for ch in "wax+"):
            raise AssertionError(f"write to {file}")
        return real_open(file, mode, *a, **k)

    monkeypatch.setattr(builtins, "open", guarded_open)
    monkeypatch.setattr(pathlib.Path, "write_text", boom)
    monkeypatch.setattr(pathlib.Path, "write_bytes", boom)
    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(prices, "load_prices", boom)
    monkeypatch.setattr(trade_plan, "build_plan", boom)
    monkeypatch.setattr(store, "upsert_setups", boom)
    for n in ("scan_low", "scan_mid", "scan_high", "scan_all"):
        monkeypatch.setattr(cheat, n, boom)

    class RO:
        def find(self, *a, **k):
            docs = []
            for s in a[0]["symbol"]["$in"]:
                if (FX.FIXTURE_DIR / f"{s}.json").exists():
                    docs.append(FX.doc(s))
            return docs

        def __getattr__(self, name):
            raise AssertionError(f"collection.{name} called")

    e = BLD.build(scan_fn=scan_from_fixtures, load_fn=lambda syms: B.load(syms, coll=RO()), session=FX.AS_OF,
                  detectors=([("stub", stub({"CALY": [near()], "BRZE": [broke()]}))], []), **BKW)
    r = BLD.serve(e, regime="correction")
    assert r["state"] == "ready" and e["counts"]["read"] > 20


def test_strict_scan_dict_is_not_mutated():
    scan = scan_from_fixtures()
    before = copy.deepcopy(scan)
    e = build_with({"CALY": [near()]}, scan=scan)
    BLD.serve(e, regime="not_correction")
    assert scan == before


# ── the memo ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def memo(monkeypatch):
    monkeypatch.setattr(BLD, "_memo", {})
    monkeypatch.setattr(BLD, "_warming", set())
    monkeypatch.setattr(BLD, "_failures", {})
    monkeypatch.setattr(BLD, "_ttls", lambda: (3600.0, 300.0))
    monkeypatch.setattr(BLD, "_scan_key", lambda: (1, 2))
    spawned = []
    monkeypatch.setattr(BLD, "_spawn", lambda target, name: spawned.append(target))
    return spawned


def test_memo_warming_then_ready_then_fresh(memo):
    now = datetime(2026, 12, 24, 22, 0, tzinfo=UTC)
    entry = {"built_ts": __import__("time").time(), "rows": []}
    got = BLD.cached_or_warm(now=now, builder=lambda: entry)
    assert got["state"] == "warming" and len(memo) == 1
    memo[0]()
    got2 = BLD.cached_or_warm(now=now, builder=lambda: entry)
    assert got2["state"] == "ready" and got2["entry"] is entry and len(memo) == 1


def test_memo_failure_is_an_error_state_never_an_empty_list(memo):
    now = datetime(2026, 12, 24, 22, 0, tzinfo=UTC)

    def fail():
        raise B.BarsUnavailable("the price store is not reachable")
    BLD.cached_or_warm(now=now, builder=fail)
    memo[0]()
    got = BLD.cached_or_warm(now=now, builder=fail)
    assert got["state"] == "error" and "not reachable" in got["reason"] and got["entry"] is None
    assert len(memo) == 1                                 # backing off: no second build inside the retry time
    with pytest.raises(B.BarsUnavailable):
        BLD.cached_or_warm(now=now, sync=True, builder=fail)


def test_memo_ttls_are_the_house_values():
    from chart_maps import fallen_tab as FAL
    assert BLD._ttls() == (float(FAL.MEMO_TTL_SEC), float(FAL.FAIL_RETRY_SEC))


# ════════════════════════════════════════════ api ═════════════════════════════════════════════════════════════
@pytest.fixture
def client(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from sepa.short_term import api as A
    app = FastAPI()
    app.include_router(A.router)
    return TestClient(app)


HDR = {"X-User-Email": "reader@example.com"}


@pytest.mark.parametrize("path", ["/sepa/short-term", "/sepa/short-term/rules", "/sepa/short-term/deals"])
def test_signed_out_requests_are_refused(client, path):
    assert client.get(path).status_code == 401


def test_rules_route_carries_the_same_sha(client):
    r = client.get("/sepa/short-term/rules", headers=HDR)
    assert r.status_code == 200 and r.json()["rules_sha"] == R.sha()


def test_view_route_warming_and_error_envelopes(client, monkeypatch):
    from sepa.short_term import api as A
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "warming", "entry": None, "reason": None})
    j = client.get("/sepa/short-term", headers=HDR).json()
    assert j["state"] == "warming" and j["sections"] is None and j["rules_sha"] == R.sha()
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "error", "entry": None,
                                                              "reason": "the price store is not reachable"})
    j = client.get("/sepa/short-term", headers=HDR).json()
    assert j["state"] == "error" and j["sections"] is None and "not reachable" in j["reason"]


def test_view_route_serves_sections_with_switches(client, monkeypatch):
    from sepa.short_term import api as A
    e = build_with({"BRZE": [broke(above_pct=0.5, stop_pct=2.0)], "CALY": [near(rule="SST-CH-MID")]})
    monkeypatch.setattr(A.BLD, "cached_or_warm", lambda **k: {"state": "ready", "entry": e, "reason": None})
    monkeypatch.setattr(A.BLD, "current_regime", lambda: "correction")
    j = client.get("/sepa/short-term", headers=HDR).json()
    assert j["state"] == "ready" and [s["section"] for s in j["sections"]] == ["1", "2", "3", "4", "5"]
    assert j["regime"]["state"] == "correction" and j["header"] == BLD.HEADER
    assert not any(r["symbol"] == "BRZE" for r in rows_of(j))
    j2 = client.get("/sepa/short-term?F1=false", headers=HDR).json()
    assert j2["switches"]["F1"] is False and any(r["symbol"] == "BRZE" for r in rows_of(j2))
    assert not rows_of(j2, "ready") and not rows_of(j2, "buy_ready")


def test_deals_route_lists_chips_without_touching_the_scan(client, monkeypatch):
    from sepa.short_term import api as A
    scan = scan_from_fixtures()
    before = copy.deepcopy(scan)
    monkeypatch.setattr(A.BLD, "_load_scan", lambda: scan)
    j = client.get("/sepa/short-term/deals", headers=HDR).json()
    by = {d["symbol"]: d for d in j["deals"]}
    assert by["SGRY"]["status"] == D.CONTESTED and by["BRZE"]["chip"] == "⚠ Pending cash deal"
    assert scan == before


def test_main_registers_the_router_lines():
    src = (BACKEND / "main.py").read_text()
    assert "from sepa.short_term.api import router as sepa_short_term_router" in src
    assert "app.include_router(sepa_short_term_router)" in src
    from sepa.short_term import api as A
    # pin updated 2026-12-25: P6 adds the lazy one-symbol chart route (docs/sepa/short_term_charts.md).
    assert {r.path for r in A.router.routes} == {"/sepa/short-term", "/sepa/short-term/rules",
                                                 "/sepa/short-term/deals",
                                                 "/sepa/short-term/chart/{rule}/{symbol}"}
    assert all(m == {"GET"} for r in A.router.routes for m in [r.methods])


# ════════════════════════════════════════════ the sweep script ════════════════════════════════════════════════
def _sweep():
    spec = importlib.util.spec_from_file_location("sst_deal_sweep", SWEEP)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sweep_lists_deal_forms_and_marks_reviewed_names():
    m = _sweep()
    recent = {"form": ["DEFM14A", "8-K", "DEFA14A", "10-Q", "8-K", "SC 13E3/A"],
              "filingDate": ["2026-12-01", "2026-11-10", "2026-11-10", "2026-11-09", "2026-09-01", "2026-12-02"],
              "items": ["", "1.01,9.01", "", "", "1.01", ""], "accessionNumber": list("abcdef"),
              "acceptanceDateTime": [""] * 6}
    f = m.deal_forms(recent, "2026-10-01")
    assert [x["accession"] for x in f] == ["a", "b", "f"]
    calls = []

    def fetch(url):
        calls.append(url)
        if url == m.TICKERS_URL:
            return {"0": {"ticker": "NEWCO", "cik_str": 123}, "1": {"ticker": "BRZE", "cik_str": 1676238}}
        return {"filings": {"recent": recent}}
    rows = m.sweep(["NEWCO", "BRZE", "NOCIK"], since="2026-10-01", fetch=fetch,
                   reviewed=m.reviewed_symbols(), pause=0)
    by = {r["symbol"]: r for r in rows}
    assert by["NEWCO"]["reviewed_status"] is None and by["BRZE"]["reviewed_status"] == "confirmed_cash"
    assert by["NOCIK"]["cik"] is None
    assert all("sec.gov" in u for u in calls)


def test_sweep_changes_nothing_and_declares_no_personal_detail():
    import re
    src = SWEEP.read_text()
    for bad in ("write_text", "write_bytes", ".dump(", "@gmail", "unlink", "rename("):
        assert bad not in src, bad
    assert not re.search(r"(?<![a-z])open\(", src)
    assert "@" not in _sweep().DEFAULT_UA


# ════════════════════════════════════════════ with the real detectors, once landed ════════════════════════════
def test_real_detectors_on_the_frozen_bars_return_only_legal_rows():
    found, missing = BLD.default_detectors()
    if not found:
        pytest.skip(f"no WP-2 / WP-3 detector landed yet: {missing}")
    e = BLD.build(scan_fn=scan_from_fixtures, load_fn=fixture_load, detectors=(found, missing), session=FX.AS_OF,
                  **BKW)
    c = e["counts"]
    assert not c["illegal_state"], c["illegal_state"]
    r = BLD.serve(e, regime="correction")
    assert not rows_of(r, "ready") and not rows_of(r, "buy_ready")
    for s in r["sections"]:
        assert s["shown_n"] + s["hidden_n"] == s["total"]
    for x in rows_of(r):
        assert R.is_legal(x["rule"], x["state"])


# ════════════════════════════════════════════ refix 2026-12-24 ════════════════════════════════════════════════
def _one_name_scan(sym="SYN", rs=90):
    return {"generated_at": 1798146082, "permanent_failures": [],
            "all_results": [{"symbol": sym, "rs_rank": rs, "is_etf": False, "is_candidate": False, "last_close": None,
                             "trend": {"passed": 8, "pass_all": True, "checks": {}}, "stage": {"stage": 2},
                             "entry_exit": {}}]}


def _syn_meta(df):
    return {"frame": df, "cached_at": FX.epoch_et(df.index[-1].date(), 20, 0)}


def _listed(entry, sym="SYN"):
    return [r for r in entry["rows"] if r["symbol"] == sym]


SECTIONS_1_TO_4 = {rid for rid in R.RULES if R.RULES[rid]["section"] in ("1", "2", "3", "4")}


# Finding WP-2/WP-4 #1 — stale bars.
def test_NEGATIVE_stale_power_play_is_counted_never_listed_by_build():
    from tests.test_sst_detectors import add, pp_base
    df = add(pp_base(), [(44.7, 43.9, 44.6, 6e6)])                # Buy-ready on its own last bar, 2026-05-20
    last = df.index[-1].date()
    kw = dict(scan_fn=_one_name_scan, load_fn=lambda syms: {"SYN": _syn_meta(df)}, deals_doc=EMPTY_DEALS, **BKW)
    fresh = BLD.build(session=last, **kw)
    assert [r["state"] for r in _listed(fresh) if r["rule"] == "SST-PP"] == ["buy_ready"], "control"
    assert fresh["counts"]["stale"] == 0
    for e in (BLD.build(session=date(2026, 12, 24), **kw),
              BLD.build(now=datetime(2026, 12, 24, 21, 30, tzinfo=UTC), **kw)):
        assert e["session"] == "2026-12-24"
        assert not [r for r in _listed(e) if r["rule"] in SECTIONS_1_TO_4], _listed(e)
        assert e["counts"]["stale"] == 1 and e["counts"]["read"] == 1
        assert "SYN" not in e["names"] or all(r["rule"] == "SST-BT" for r in _listed(e))
        reply = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS, switches={k: False for k in F.SWITCHES})
        for sec in reply["sections"]:
            if sec["section"] in ("1", "2", "3", "4"):
                assert all(not sec[s] for s in F.LISTED), sec["section"]


def test_NEGATIVE_the_frozen_bars_built_seven_weeks_later_list_nothing_in_sections_1_to_4():
    e = BLD.build(scan_fn=scan_from_fixtures, load_fn=fixture_load, deals_doc=EMPTY_DEALS,
                  session=date(2027, 2, 10), **BKW)
    assert e["counts"]["read"] > 0 and e["counts"]["stale"] == e["counts"]["read"]
    assert not [r for r in e["rows"] if r["rule"] in SECTIONS_1_TO_4]
    assert not [r for r in e["rows"] if r["state"] in ("ready", "buy_ready")]
    assert e["counts"]["bt_skip"].get("stale", 0) > 0, "Broken Trend counts its own stale skip"
    on_time = BLD.build(scan_fn=scan_from_fixtures, load_fn=fixture_load, deals_doc=EMPTY_DEALS, session=FX.AS_OF,
                        **BKW)
    assert on_time["counts"]["stale"] == 0 and [r for r in on_time["rows"] if r["rule"] in SECTIONS_1_TO_4]


# Finding WP-4/WP-6 #3 — the splits on file reach the detectors.
def _three_for_two_unadjusted():
    from tests.test_sst_detectors import _scale_before, cheat_base
    df = _scale_before(cheat_base(), 100, 1.5)                    # a 0.67× day: inside both flag lines
    return df, df.index[100].date().isoformat()


def test_a_three_for_two_split_on_file_makes_the_cheat_unreadable_in_build():
    df, day = _three_for_two_unadjusted()
    split = {"execution_date": day, "split_from": 2, "split_to": 3}
    kw = dict(scan_fn=_one_name_scan, load_fn=lambda syms: {"SYN": _syn_meta(df)}, deals_doc=EMPTY_DEALS,
              session=df.index[-1].date(), **BKW)
    seen = []
    e = BLD.build(splits_fn=lambda syms: seen.append(list(syms)) or {"SYN": [split]}, **kw)
    assert seen == [["SYN"]]
    assert e["splits_on_file"] == {"checked": True, "source": "si_share_basis", "names_with_splits": 1,
                                   "reason": None}
    assert not [r for r in _listed(e) if r["rule"].startswith("SST-CH")]
    assert e["counts"]["not_listed"].get("SST-CH-MID", {}).get("unreadable") == 1
    reply = BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS)
    assert reply["splits_on_file"]["checked"] is True


def test_NEGATIVE_without_the_splits_read_the_same_cheat_is_listed_and_the_entry_says_not_checked():
    df, _day = _three_for_two_unadjusted()
    kw = dict(scan_fn=_one_name_scan, load_fn=lambda syms: {"SYN": _syn_meta(df)}, deals_doc=EMPTY_DEALS,
              session=df.index[-1].date(), **BKW)
    e = BLD.build(**kw)
    assert [r["state"] for r in _listed(e) if r["rule"].startswith("SST-CH")], "listed: the split is invisible"
    assert e["splits_on_file"]["checked"] is False and e["splits_on_file"]["reason"] == BLD.SPLITS_NOT_CHECKED
    assert BLD.serve(e, regime="not_correction", deals_doc=EMPTY_DEALS)["splits_on_file"]["checked"] is False

    def boom(_syms):
        raise RuntimeError("store down")
    bad = BLD.build(splits_fn=boom, **kw)
    assert bad["splits_on_file"]["checked"] is False and "store down" in bad["splits_on_file"]["reason"]
    assert [r for r in _listed(bad) if r["rule"].startswith("SST-CH")], "a failed splits read never sinks a build"


def test_load_splits_is_one_read_only_find():
    class Coll:
        def __init__(self):
            self.calls = []

        def find(self, q, proj):
            self.calls.append(("find", q, proj))
            return [{"_id": "AAA", "splits": {"rows": [{"execution_date": "2026-01-05", "split_from": 1,
                                                        "split_to": 4}]}},
                    {"_id": "BBB", "splits": {"rows": []}}, {"_id": "CCC"}]

        def __getattr__(self, name):
            raise AssertionError(f"only find is allowed, not {name}")

    c = Coll()
    got = BLD.load_splits(["aaa", "BBB", "CCC", "AAA", ""], db={"si_share_basis": c})
    assert got == {"AAA": [{"execution_date": "2026-01-05", "split_from": 1, "split_to": 4}]}
    assert c.calls == [("find", {"_id": {"$in": ["AAA", "BBB", "CCC"]}}, {"_id": 1, "splits.rows": 1})]
    assert BLD.load_splits([], db={"si_share_basis": c}) == {} and len(c.calls) == 1
