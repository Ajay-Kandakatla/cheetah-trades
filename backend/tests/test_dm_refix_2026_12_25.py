"""Dual Momentum v2 refix, group dm (2026-12-25): three findings, each pinned with NEGATIVE cases.

  F1 stale SPY   the session is the HOUSE CALENDAR's at the as-of moment (`sepa.short_term.build.last_session`, the
                 Antonacci build's reader), never SPY's own last bar. SPY older than it = regime unknown
                 (`momentum.R_STALE`), no pick; every stale name is blocked `history`. Also through the MCP reader.
  F2 splits      ONE shared splits reader (`sepa.dual_momentum.read_splits` = `sepa.short_term.build.load_splits`) on
                 the page, Chart Maps and MCP: an unadjusted split on file blocks the name `split` on all three.
  F3 stamps      under v2 the page and the tab read the price cache's `{frame, cached_at}` docs (`prices.
                 cached_frame_meta`), so a doc cached before the close never counts its unfinished bar as closed:
                 mixed stamps give the same status and picks on all three surfaces.
NEGATIVE cases are mandatory (Rule #6); each was proven by a mutant
(/private/tmp/claude-501/s/154734064009/scratchpad/antonacci/build/dm_refix/mut_dm.py).

ZAA, ZBB, ZCC, ZTW, ZLO and their bars are INVENTED (the surfaces fixture); CART, SGRY, LIND, SPY are the frozen
real fixtures of tests/test_dual_momentum_v2_2026_12_24.py. The CART split below is INVENTED (its bars divided by 3
before a chosen day, i.e. an unadjusted 1:3 reverse split).
"""
from __future__ import annotations

import copy
from datetime import date, datetime

import pandas as pd
import pytest

from chart_maps import board as CB
from chart_maps import dual_momentum_tab as DMT
from mcp_rs import lists as L
from sepa import dual_momentum as DM
from sepa import eligibility as E
from sepa import prices as P
from sepa import scanner
from sepa.antonacci import momentum as M
from sepa.short_term import build as SB
from sepa.short_term import filters as SF
from tests import test_dm_surfaces_v2_2026_12_24 as S
from tests import test_dual_momentum_v2_2026_12_24 as T
from tests import test_mcp_ctx_lists_2026_12_24 as TL
from tests.split_market_fixture import market_on_file, put_market  # noqa: F401
from tests.test_dm_surfaces_v2_2026_12_24 import egress_off, flag, patch_handle, reviewed  # noqa: F401
from tests.test_dual_momentum_v2_2026_12_24 import h15_on_dec_24  # noqa: F401  autouse: see its note
from tests.test_mcp_ctx_lists_2026_12_24 import _reset, egress  # noqa: F401

ET = T.ET
D24 = T.D24
STALE_N = 15                                   # sessions cut off the end of a frame (the finding's reproduction)


def _cut(df, n=STALE_N):
    return df.iloc[:-n]


def _picks(out):
    return [p["symbol"] for p in out["picks"]]


# ═════════════════════════════════════════════ F1: the session is the calendar's ═════════════════════════════════
def test_fresh_frames_at_12_24_are_risk_on_with_picks_the_control():
    out = T.v2()
    assert out["regime"]["state"] == DM.REGIME_RISK_ON and _picks(out) == ["LIND", "SGRY", "CART"]
    assert out["session"] == "2026-12-24" and out["regime"]["session"] == out["regime"]["spy_last_bar"] == "2026-12-24"


def test_NEGATIVE_every_frame_15_sessions_old_is_unknown_with_no_pick_and_every_name_blocked_history():
    out = T.v2(frame_fn=T.frames({k: _cut(v) for k, v in T.FR.items()}))
    reg = out["regime"]
    assert reg["state"] == DM.REGIME_UNKNOWN and reg["risk_on"] is False and reg["reason"] == M.R_STALE
    assert reg["session"] == "2026-12-24" and reg["spy_last_bar"] == "2026-12-03"
    assert "2026-12-03" in reg["label"] and "2026-12-24" in reg["label"] and reg["label"].startswith("NOT KNOWN")
    assert out["picks"] == [] and out["research"] == [] and out["research_header"] == DM.RESEARCH_HEADER["unknown"]
    framed = [r for r in out["rows"] if r["symbol"] in T.FR]
    assert framed and all(r["status"] == E.BLOCKED and E.HISTORY in r["reasons"] for r in framed)


def test_NEGATIVE_only_spy_15_sessions_old_is_unknown_and_the_names_are_research_never_picks():
    out = T.v2(frame_fn=T.frames({"SPY": _cut(T.FR["SPY"])}))
    assert out["regime"]["state"] == DM.REGIME_UNKNOWN and out["regime"]["reason"] == M.R_STALE
    assert out["picks"] == [] and [p["symbol"] for p in out["research"]] == ["LIND", "SGRY", "CART"]
    assert all(p["rank"] is None for p in out["research"])
    assert out["research_header"] == DM.RESEARCH_HEADER[DM.REGIME_UNKNOWN]


def test_NEGATIVE_one_stale_stock_is_blocked_history_while_the_market_stays_risk_on():
    out = T.v2(frame_fn=T.frames({"SGRY": _cut(T.FR["SGRY"])}))
    assert out["regime"]["state"] == DM.REGIME_RISK_ON and _picks(out) == ["LIND", "CART"]
    sg = T.row(out, "SGRY")
    assert sg["status"] == E.BLOCKED and sg["reasons"] == [E.HISTORY]


def test_the_session_is_the_house_calendar_not_spys_last_bar_holiday_and_next_monday():
    xmas = T.v2(at=date(2026, 12, 25), bill=T.flat_bill())
    assert xmas["session"] == "2026-12-24" and xmas["regime"]["state"] == DM.REGIME_RISK_ON   # market closed 12-25
    mon = T.v2(at=date(2026, 12, 28), bill=T.flat_bill())
    assert mon["session"] == "2026-12-28" and mon["regime"]["state"] == DM.REGIME_UNKNOWN
    assert mon["regime"]["reason"] == M.R_STALE and mon["picks"] == []


def test_the_engine_reads_the_antonacci_builds_calendar_reader(monkeypatch):
    seen = []
    monkeypatch.setattr(SB, "last_session", lambda t: seen.append(t) or date(2026, 12, 24))
    out = T.v2(at=datetime(2026, 12, 24, 17, 0, tzinfo=ET))
    assert len(seen) == 1 and out["session"] == "2026-12-24"
    assert DM.last_session(datetime(2026, 12, 24, 12, 0, tzinfo=ET)) == date(2026, 12, 24)   # the patched reader


def test_NEGATIVE_before_the_half_day_close_the_last_session_is_the_day_before():
    morning = T.flat_bill(b=date(2026, 12, 22), read_at="2026-12-24T07:05:00-05:00")       # a read noon could have
    out = T.v2(at=datetime(2026, 12, 24, 12, 0, tzinfo=ET), bill=morning)
    assert out["session"] == "2026-12-23" and out["regime"]["state"] == DM.REGIME_RISK_ON


def _spy_stale_docs():
    docs = S._docs()
    for d in docs["price_cache"]:
        if d["symbol"] == "SPY":
            d["bars"] = d["bars"][:-STALE_N]
    return docs


def _records(docs, read_at=S.SPLITS_READ_AT):
    """R2 (2026-12-25): a good `si_share_basis` splits read (none on file) for every stored name, so the shared judge's
    per-name rule (a name never looked up is blocked) leaves these fixtures' names as they were. Rows already there
    keep theirs."""
    held = {d["_id"]: d for d in docs.get("si_share_basis") or []}
    out = []
    for d in docs["price_cache"]:
        rec = copy.deepcopy(held.get(d["symbol"])) or {"_id": d["symbol"], "splits": {"rows": []}}
        rec["splits"].setdefault("status", "ok")
        rec["splits"].setdefault("since", S.SPLITS_SINCE)
        rec["splits"].setdefault("read_at", read_at)
        out.append(rec)
    docs["si_share_basis"] = out
    return docs


def test_NEGATIVE_mcp_with_spy_15_sessions_old_is_unknown_no_pick_and_says_why(reviewed, flag, egress_off):
    flag(True)
    r, rdb = S._mcp(_records(_spy_stale_docs()))
    TL.clean(rdb)
    reg = r["data"]["regime"]
    assert reg["state"] == DM.REGIME_UNKNOWN and reg["risk_on"] is False and reg["reason"] == M.R_STALE
    assert [x for x in r["data"]["rows"] if x["section"] == "pick"] == []
    note = L.DM_SPY_STALE_NOTE.format(spy=reg["spy_last_bar"], session=reg["session"])
    assert note in r["notes"] and reg["session"] == "2026-12-23"


def test_mcp_with_fresh_spy_has_no_staleness_note_the_control(reviewed, flag, egress_off):
    flag(True)
    r, _ = S._mcp(_records(S._docs()))
    assert r["data"]["regime"]["state"] == DM.REGIME_RISK_ON
    assert not any("older than the last session" in n for n in r["notes"])


# ═════════════════════════════════════════════ F2: one shared splits reader ══════════════════════════════════════
def _unadjusted(df, back=120, ratio=3.0):
    """INVENTED: an unadjusted 1:`ratio` reverse split `back` sessions ago — prices before it ÷ ratio."""
    out = df.copy()
    for c in ("open", "high", "low", "close"):
        out.iloc[:-back, out.columns.get_loc(c)] = out[c].iloc[:-back] / ratio
    day = out.index[-back].date().isoformat()
    return out, {"execution_date": day, "split_from": ratio, "split_to": 1.0}


CART_U, CART_SPLIT = _unadjusted(T.FR["CART"])


def _split_run(splits_fn):
    return DM.compute(scan=T.SCAN, version="v2", bill=T.flat_bill(), at=D24, frame_fn=T.frames({"CART": CART_U}),
                      facts_fn=lambda s: {"deals_doc": T.REVIEWED}, splits_fn=splits_fn)


def _on_file(rows_by_sym):
    """Fixture updated 2026-12-25 (R2): a reader whose answer carries, for every asked name, a splits read of the whole
    judged interval. Lower-case keys on purpose (the engine upper-cases them)."""
    held = {k.upper(): v for k, v in rows_by_sym.items()}
    return lambda syms: {s.lower(): T.split_rows(s, held.get(s.upper(), ())) for s in syms}


def test_NEGATIVE_an_unadjusted_split_with_no_row_on_file_is_rank_1_the_finding_reproduced():
    out = _split_run(_on_file({}))
    cart = T.row(out, "CART")
    assert cart["status"] == E.ELIGIBLE and cart["rank"] == 1 and _picks(out)[0] == "CART"
    assert out["splits"] == {"read": True, "reason": None, "not_covered": {}}
    assert E.SPLITS_NOT_READ_TAG not in cart["tags"]


def test_an_unadjusted_split_on_file_is_blocked_split_and_never_a_pick():
    calls = []
    out = _split_run(lambda syms: calls.append(list(syms)) or _on_file({"cart": [CART_SPLIT]})(syms))
    cart = T.row(out, "CART")
    assert cart["status"] == E.BLOCKED and cart["reasons"] == [E.SPLIT] and "CART" not in _picks(out)
    assert len(calls) == 1 and calls[0] == [r["symbol"] for r in T.SCAN["all_results"]]      # one read, the universe
    assert T.row(out, "SGRY")["status"] == E.ELIGIBLE and E.SPLITS_NOT_READ_TAG not in T.row(out, "SGRY")["tags"]


def test_NEGATIVE_an_adjusted_split_on_file_stays_eligible():
    out = DM.compute(scan=T.SCAN, version="v2", bill=T.flat_bill(), at=D24, frame_fn=T.frames(),
                     facts_fn=lambda s: {"deals_doc": T.REVIEWED}, splits_fn=_on_file({"CART": [CART_SPLIT]}))
    assert T.row(out, "CART")["status"] == E.ELIGIBLE and "CART" in _picks(out)


@pytest.mark.parametrize("fn", [None, "raise"])
def test_NEGATIVE_no_reader_or_a_failed_read_blocks_every_name_splits_not_read(fn):
    """Pin updated 2026-12-25 (R2): the judge fails closed — no splits read = blocked, never a pick (was a tag)."""
    def boom(syms):
        raise RuntimeError("store down")
    out = _split_run(None if fn is None else boom)
    assert out["splits"]["read"] is False and out["splits"]["reason"]
    for r in out["rows"]:
        assert E.SPLITS_NOT_READ_TAG in r["tags"], r["symbol"]
        assert r["status"] == E.BLOCKED and E.SPLITS_NOT_READ in r["reasons"], r["symbol"]
    assert out["picks"] == [] and out["research"] == [] and out["needs_deal_check"] == []


def test_NEGATIVE_v1_refuses_the_splits_reader():
    with pytest.raises(TypeError):
        DM.compute(scan=T.SCAN, frame_fn=T.frames(), splits_fn=lambda s: {})


def test_read_splits_is_short_terms_load_splits_one_find_never_a_write():
    row = {"execution_date": "2026-07-01", "split_from": 3, "split_to": 1}
    db = S.F.fake_db({"si_share_basis": [{"_id": "ZBB", "splits": {"status": "ok", "rows": [row]}},
                                        {"_id": "ZAA", "splits": {"status": "ok", "rows": []}}]})
    got = DM.read_splits(["zbb", "ZAA", "NOPE"], db=db)
    # pin updated 2026-12-25 (R2): every asked name is keyed, its rows carrying what the store holds for it
    assert got == {"ZBB": [row], "ZAA": [], "NOPE": []}
    assert {s: v.evidence.record for s, v in got.items()} == {
        "ZBB": {"status": "ok", "rows": [row]}, "ZAA": {"status": "ok", "rows": []}, "NOPE": None}
    c = db["si_share_basis"]
    assert c.read_calls == ["find"] and c.write_calls == []




def _split_docs(on_file: bool):
    bars = copy.deepcopy(S.PARITY_BARS)
    zbb = bars["ZBB"]
    back = 120
    for b in zbb[:-back]:
        for k in ("open", "high", "low", "close"):
            b[k] = round(b[k] / 3.0, 4)
    docs = S._docs(bars)
    if on_file:
        docs["si_share_basis"] = [{"_id": "ZBB", "splits": {"rows": [
            {"execution_date": zbb[-back]["date"][:10], "split_from": 3, "split_to": 1}]}}]
    return _records(docs)


def _three(monkeypatch, docs, now=None):
    monkeypatch.setattr(scanner, "load_latest", lambda *a, **k: copy.deepcopy(S.SCAN))
    db = patch_handle(monkeypatch, docs, now=now)
    page = S._page()
    tab = S._tab()
    L.reset_memo()
    rdb = TL.rdb_of(S.F.fake_db(copy.deepcopy(docs)))
    mcp = TL.read(rdb, now or S.NOW, board="dual_momentum", limit=50)
    TL.clean(rdb)
    assert db.write_calls() == []
    return page, tab, mcp


def _tab_held(tab):
    return S._held(list(tab["picks"]) + list(tab["needs_deal_check"]))


def test_NEGATIVE_without_the_split_row_zbb_is_a_pick_on_all_three_surfaces(reviewed, flag, egress_off, monkeypatch):
    flag(True)
    page, tab, mcp = _three(monkeypatch, _split_docs(on_file=False))
    assert "ZBB" in _picks(page) and "ZBB" in [p["symbol"] for p in tab["picks"]]
    assert S._held(mcp["data"]["rows"])["ZBB"]["section"] == "pick"


def test_the_split_row_on_file_blocks_zbb_on_the_page_the_tab_and_mcp(reviewed, flag, egress_off, monkeypatch,
                                                                      put_market):  # noqa: F811
    flag(True)
    docs = _split_docs(on_file=True)
    on = next(d for d in docs["si_share_basis"] if d["_id"] == "ZBB")["splits"]["rows"][0]
    put_market([("ZBB", on["execution_date"], on["split_from"], on["split_to"])])     # the market read lists it too
    page, tab, mcp = _three(monkeypatch, docs)
    pg = S._held(page["rows"])
    assert pg["ZBB"]["status"] == E.BLOCKED and pg["ZBB"]["reasons"] == [E.SPLIT]
    assert "ZBB" not in _picks(page) and "ZBB" not in _tab_held(tab)
    assert "ZBB" not in S._held(mcp["data"]["rows"])
    assert _picks(page) == [p["symbol"] for p in tab["picks"]] == \
        [x["symbol"] for x in mcp["data"]["rows"] if x["section"] == "pick"] == ["ZAA"]
    for x in mcp["data"]["rows"]:
        assert E.SPLITS_NOT_READ_TAG not in x["tags"] and SF.SPLIT_TEXT not in x["tags"]
    assert page["splits"]["read"] is True and "si_share_basis" in mcp["source"]["collections"]


def test_NEGATIVE_mcp_reads_the_splits_through_its_own_read_only_handle_not_the_price_caches(reviewed, flag,
                                                                                               egress_off,
                                                                                               monkeypatch):
    """The split row is only on MCP's handle; the price cache's handle holds none. MCP must still block ZBB."""
    flag(True)
    import types
    other = S.F.fake_db({"si_share_basis": []})
    monkeypatch.setattr(P, "_get_mongo", lambda: types.SimpleNamespace(find_one=other["price_cache"].find_one,
                                                                       database=other))
    L.reset_memo()
    rdb = TL.rdb_of(S.F.fake_db(_split_docs(on_file=True)))
    r = TL.read(rdb, S.NOW, board="dual_momentum", limit=50)
    TL.clean(rdb)
    assert "ZBB" not in S._held(r["data"]["rows"]) and other["si_share_basis"].read_calls == []
    assert [x["symbol"] for x in r["data"]["rows"] if x["section"] == "pick"] == ["ZAA"]


def test_NEGATIVE_mcp_splits_read_fault_tags_names_says_so_and_is_not_memoised(reviewed, flag, egress_off):
    flag(True)
    L.reset_memo()
    rdb = TL.rdb_of(S.F.fake_db(S._docs(), fail_names=("si_share_basis",)))
    r = TL.read(rdb, S.NOW, board="dual_momentum", limit=50)
    assert L.DM_SPLITS_READ_FAILED_NOTE in r["notes"] and L._DM_MEMO == {}
    assert r["data"]["rows"] == [] and r["status"] == "empty"        # R2: every name blocked, none served


def test_NEGATIVE_page_splits_read_fault_is_a_tag_never_a_pass(reviewed, flag, egress_off, monkeypatch):
    flag(True)
    monkeypatch.setattr(scanner, "load_latest", lambda *a, **k: copy.deepcopy(S.SCAN))
    patch_handle(monkeypatch, S._docs())
    monkeypatch.setattr(DM, "read_splits", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    page = S._page()
    assert page["splits"]["read"] is False
    assert all(E.SPLITS_NOT_READ_TAG in r["tags"] for r in page["rows"])
    assert all(r["status"] == E.BLOCKED for r in page["rows"]) and page["picks"] == []     # R2: fail closed


# ═════════════════════════════════════════════ F3: closed by the store stamp ═════════════════════════════════════
def _at(h, m):
    return datetime(2026, 12, 24, h, m, tzinfo=ET)


def test_NEGATIVE_engine_bare_frames_count_an_unfinished_bar_the_stamped_path_does_not():
    """The finding at the engine: SPY and CART stamped after the 13:00 half-day close, the rest at 11:00."""
    after, before = _at(13, 30).timestamp(), _at(11, 0).timestamp()

    def meta(s):
        f = T.FR.get(s)
        return None if f is None else {"frame": f, "cached_at": after if s in ("SPY", "CART") else before}
    stamped = T.v2(frame_fn=meta, at=_at(17, 0))
    bare = T.v2(frame_fn=lambda s: (meta(s) or {}).get("frame"), at=_at(17, 0))
    assert T.row(stamped, "SGRY")["status"] == E.BLOCKED and T.row(stamped, "SGRY")["reasons"] == [E.HISTORY]
    assert _picks(stamped) == ["CART"]
    assert T.row(bare, "SGRY")["status"] == E.ELIGIBLE and _picks(bare) == ["LIND", "SGRY", "CART"]


def test_read_frame_is_the_price_caches_stamped_doc_never_a_bare_frame(monkeypatch):
    db = S.F.fake_db({"price_cache": [{"_id": "ZAA", "symbol": "ZAA", "cached_at": S.CLOSED_AT,
                                       "bars": copy.deepcopy(S.PARITY_BARS["ZAA"])}]})
    import types
    monkeypatch.setattr(P, "_get_mongo", lambda: types.SimpleNamespace(find_one=db["price_cache"].find_one,
                                                                       database=db))
    got = DMT.read_frame("ZAA")
    assert set(got) == {"frame", "cached_at"} and got["cached_at"] == S.CLOSED_AT and len(got["frame"]) == 300
    assert DMT.read_frame("NOPE") is None and db.write_calls() == []


NOW_1700 = _at(17, 0)


def _mixed_docs():
    """Every name's bars run to 12-24 (`S._bars` re-dated); SPY and ZAA stamped after the close, ZBB at 11:00."""
    after, before = _at(13, 30).timestamp(), _at(11, 0).timestamp()
    bars = {}
    for s, b in S.PARITY_BARS.items():
        b = copy.deepcopy(b)
        days = pd.bdate_range(end=pd.Timestamp(date(2026, 12, 24)), periods=len(b))
        for row_, d in zip(b, days):
            row_["date"] = d.strftime("%Y-%m-%dT05:00:00")
        bars[s] = b
    docs = S._docs(bars)
    docs["antonacci_inputs"] = S._bill_rows(b=date(2026, 12, 23), read_at=T.READ_AT)      # read by NOW_1700
    for d in docs["price_cache"]:
        d["cached_at"] = after if d["symbol"] in ("SPY", "ZAA") else before
    return _records(docs)


def test_mixed_stamps_give_the_same_status_and_picks_on_the_page_the_tab_and_mcp(reviewed, flag, egress_off,
                                                                                 monkeypatch):
    flag(True)
    page, tab, mcp = _three(monkeypatch, _mixed_docs(), now=NOW_1700)
    assert page["regime"]["state"] == tab["regime"]["state"] == mcp["data"]["regime"]["state"] == DM.REGIME_RISK_ON
    pg = S._held(page["rows"])
    assert pg["ZBB"]["status"] == E.BLOCKED and pg["ZBB"]["reasons"] == [E.HISTORY]
    assert pg["ZBB"]["bars_basis"] == DM.BARS_PROVEN and pg["ZAA"]["bars_basis"] == DM.BARS_PROVEN
    assert _picks(page) == [p["symbol"] for p in tab["picks"]] == \
        [x["symbol"] for x in mcp["data"]["rows"] if x["section"] == "pick"] == ["ZAA"]
    mc, tb = S._held(mcp["data"]["rows"]), _tab_held(tab)
    for s in set(mc) & set(tb):
        for k in ("status", "reasons", "rank", "score"):
            assert pg[s][k] == tb[s][k] == mc[s][k], (s, k)
    assert "ZBB" not in mc and "ZBB" not in tb


def test_NEGATIVE_a_blocked_bill_says_why_on_the_page_the_tab_and_mcp(reviewed, flag, egress_off, monkeypatch):
    """The real H.15 calendar: on the evening of 12-24 the 12-23 rate was not out. A bill IS loaded, so no surface may
    say "not loaded"; each says the reason, the day and what the number is."""
    from sepa import bills as BL
    flag(True)
    monkeypatch.setattr(BL, "NO_H15", T.REAL_NO_H15)
    page, tab, mcp = _three(monkeypatch, _mixed_docs(), now=NOW_1700)
    text = "a Treasury-bill rate was not out yet at the moment judged: 2026-12-23"
    for d in (page, tab, mcp["data"]):
        assert d["regime"]["state"] == DM.REGIME_UNKNOWN and d["regime"]["label"] == f"NOT KNOWN — {text}"
        b = d["bill"]
        assert (b["loaded"], b["text"], b["reason"], b["missing_date"]) == (True, text, BL.R_NOT_OUT, "2026-12-23")
        assert b["label"] == BL.OPERATIONAL_LABEL
    assert _picks(page) == [] and L.DM_BILL_NOTE not in mcp["notes"]


def test_NEGATIVE_the_mixed_stamp_fixture_does_differ_on_bare_frames(reviewed, flag, egress_off, monkeypatch):
    """The parity test above can see the defect: the same docs read as bare frames make ZBB eligible."""
    flag(True)
    docs = _mixed_docs()
    monkeypatch.setattr(scanner, "load_latest", lambda *a, **k: copy.deepcopy(S.SCAN))
    patch_handle(monkeypatch, docs, now=NOW_1700)
    monkeypatch.setattr(DMT, "read_frame", lambda s: (P.cached_frame_meta(s) or {}).get("frame"))
    page = S._page()
    assert S._held(page["rows"])["ZBB"]["status"] == E.ELIGIBLE and "ZBB" in _picks(page)
