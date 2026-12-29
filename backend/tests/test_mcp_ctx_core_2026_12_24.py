"""🔌 Read-only MCP v2 — package `core` (SPEC v2 mcp-ctx 2026-12-24 §2.0, §2.1, §2.7, §3.3, §3.4; WP-2).

Ajay 2026-12-24 (his follow-ups on the live MCP): the readers' own clients, the busy 503, the subs ChatGPT sent, the
79 KB reply — and "execution + research context" for an agent. This file pins the shared blocks (`market_session`,
`symbol_freshness`, `plan`, `coverage`, `page`), the cursors and page snapshots, the eight-tool dispatch, the sub
words, the `limit_max` keyword of both builders and the reply sizes. NEGATIVE cases throughout (Rule #6).
"""
from __future__ import annotations

import base64
import json
import logging
import sys
import types
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from mcp_rs import db as D
from mcp_rs import envelope as E
from mcp_rs import fresh as FR
from mcp_rs import paging as P
from mcp_rs import tools as T
from tests import _mcp_rs_fakes as F

ET = ZoneInfo("America/New_York")
UTC = timezone.utc


def et(y, mo, d, h, mi, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=ET)


def _gt():
    from chart_maps.gajjala import tab as GT
    return GT


def _lt():
    from chart_maps.luk import tab as LT
    return LT


def _gg_reads(n, *, prefix="S", trig=4.12, day=None, now=None):
    from tests import test_gajjala_tab as TG
    from tests import test_luk_tab as TL
    day, now = day or TL.S, now or TL.NOW
    return [TG.read_doc(f"{prefix}{i:03d}", {"bull_flag": TG.R("bull_flag", "forming", trigger=trig + i / 1000)},
                        day=day, updated_at=now, at=now) for i in range(n)]


def _page_all(fn, **kw):
    first = fn(**kw)
    out, envs = list(first["data"]["cards"]), [first]
    cur = first["data"]["page"]["next_cursor"]
    while cur:
        nxt = fn(cursor=cur, **kw)
        envs.append(nxt)
        out += nxt["data"]["cards"]
        cur = nxt["data"]["page"]["next_cursor"]
    return out, envs


# ── the builders' `limit_max` keyword ─────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_limit_max_omitted_or_none_is_byte_identical_on_both_builders():
    from chart_maps.gajjala import store as GS
    from tests import test_luk_tab as TL
    with F.runtime() as (_fac, acc):
        rdb = acc.read_db()
        for sub in ("bull_flag", GC.POTENTIAL_SUB):
            a = _gt().build(sub, now=TL.NOW, store=D.read_store_gg(rdb, D.ReadLog()), owner=False)
            b = _gt().build(sub, now=TL.NOW, store=D.read_store_gg(rdb, D.ReadLog()), owner=False, limit_max=None)
            assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
        for sub in ("", LC.LUK_SHORT_SUB, T.LUK_TRACK_SUB):
            a = _lt().build(sub, now=TL.NOW, store=D.read_store_luk(rdb, D.ReadLog()), gg5_store=None)
            b = _lt().build(sub, now=TL.NOW, store=D.read_store_luk(rdb, D.ReadLog()), gg5_store=None, limit_max=None)
            assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
    assert GS.READS


def test_limit_max_lifts_the_80_card_clamp_and_none_keeps_it():
    from tests import test_luk_tab as TL
    with F.runtime(db=F.fake_db(F.gg_docs(sub_reads=_gg_reads(120)))) as (_fac, acc):
        st = D.read_store_gg(acc.read_db(), D.ReadLog())
        capped = _gt().build("bull_flag", now=TL.NOW, store=st, limit=T.FULL_LIST_MAX)
        full = _gt().build("bull_flag", now=TL.NOW, store=st, limit=T.FULL_LIST_MAX, limit_max=T.FULL_LIST_MAX)
    assert len(capped["tiles"]) == GC.TILE_LIMIT_MAX and len(full["tiles"]) == 120


def test_luk_limit_max_reaches_its_clamp():
    from tests import test_luk_tab as TL
    with F.runtime() as (_fac, acc):
        st = D.read_store_luk(acc.read_db(), D.ReadLog())
        one = _lt().build("", now=TL.NOW, store=st, limit=50, limit_max=1)
        all_ = _lt().build("", now=TL.NOW, store=st, limit=50, limit_max=T.FULL_LIST_MAX)
    assert len(one["tiles"]) == 1 and len(all_["tiles"]) > 1


def test_the_track_sub_name_equals_the_luk_tab_constant():
    assert T.LUK_TRACK_SUB == _lt().TRACK_SUB


# ── paging: 200 cards, any limit, one snapshot ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("limit", [1, 7, 24, GC.TILE_LIMIT_MAX])
def test_200_cards_page_without_loss_or_repeat_at_any_limit(limit):
    with F.runtime(db=F.fake_db(F.gg_docs(sub_reads=_gg_reads(200)))):
        cards, envs = _page_all(T.list_setups, board="gajjala", sub="bull_flag", limit=limit)
    syms = [c["symbol"] for c in cards]
    assert len(syms) == 200 and len(set(syms)) == 200
    assert all(e["data"]["page"]["total_n"] == 200 for e in envs)
    assert envs[-1]["data"]["page"]["has_more"] is False and envs[-1]["data"]["page"]["next_cursor"] is None
    for e in envs:
        assert e["data"]["page"]["returned_n"] <= limit
        assert E.size_of(e["data"]) <= E.DATA_CAP_BYTES or e["data"]["page"]["returned_n"] == 1
        assert E.wire_size(e) <= E.WIRE_CAP_BYTES


def test_a_cursor_page_reads_no_mongo():
    with F.runtime(db=F.fake_db(F.gg_docs(sub_reads=_gg_reads(60)))) as (fac, _acc):
        first = T.list_setups(board="gajjala", sub="bull_flag", limit=5)
        before = sum(len(c.read_calls) for c in fac.db.colls.values())
        nxt = T.list_setups(board="gajjala", sub="bull_flag", limit=5, cursor=first["data"]["page"]["next_cursor"])
        after = sum(len(c.read_calls) for c in fac.db.colls.values())
    assert nxt["status"] == "ok" and before == after


def test_NEGATIVE_a_new_pass_never_mixes_into_an_old_cursor():
    from chart_maps.gajjala import store as GS
    db = F.fake_db(F.gg_docs(sub_reads=_gg_reads(30)))
    with F.runtime(db=db):
        first = T.list_setups(board="gajjala", sub="bull_flag", limit=10)
        db[GS.READS].docs.clear()                                   # the next pass: other names, a later stamp
        for d in _gg_reads(30, prefix="N"):
            db[GS.READS].docs[d["_id"]] = d
        for d in F.gg_docs(sub_reads=_gg_reads(30, prefix="N"))[GS.SCAN]:
            db[GS.SCAN].docs[d["_id"]] = d
        latest = db[GS.PASSES].docs["latest"]
        latest["at"] = latest["at"] + timedelta(minutes=5)
        fresh = T.list_setups(board="gajjala", sub="bull_flag", limit=10)
        rest = T.list_setups(board="gajjala", sub="bull_flag", limit=10, cursor=first["data"]["page"]["next_cursor"])
    assert {c["symbol"][0] for c in first["data"]["cards"] + rest["data"]["cards"]} == {"S"}
    assert {c["symbol"][0] for c in fresh["data"]["cards"]} == {"N"}


def test_NEGATIVE_a_second_first_page_in_the_same_pass_does_not_disturb_the_first_cursor():
    """C10: a rebuild inside ONE pass can reorder the cards; the first cursor keeps its own snapshot."""
    db = F.fake_db(F.gg_docs(sub_reads=_gg_reads(30)))
    calls = {"n": 0}

    def flip(sub, **kw):
        out = _gt().build(sub, **kw)
        calls["n"] += 1
        if calls["n"] > 1:
            out["tiles"] = list(reversed(out["tiles"]))
        return out
    kw = dict(board="gajjala", sub="bull_flag", limit=10)
    with F.runtime(db=db, gt_build=flip):
        a, b = T.list_setups(**kw), T.list_setups(**kw)            # same pass, the second build reordered
        sa, sb = list(a["data"]["cards"]), list(b["data"]["cards"])
        ca, cb = a["data"]["page"]["next_cursor"], b["data"]["page"]["next_cursor"]
        while ca or cb:                                             # interleaved: a, b, a, b …
            if ca:
                x = T.list_setups(cursor=ca, **kw)
                sa += x["data"]["cards"]
                ca = x["data"]["page"]["next_cursor"]
            if cb:
                y = T.list_setups(cursor=cb, **kw)
                sb += y["data"]["cards"]
                cb = y["data"]["page"]["next_cursor"]
    na, nb = [c["symbol"] for c in sa], [c["symbol"] for c in sb]
    assert len(set(na)) == 30 and len(na) == 30 and nb == list(reversed(na))
    assert calls["n"] == 2                                          # the cursor pages built nothing


@pytest.mark.parametrize("mutate,code", [
    (lambda c: c[:-3] + ("AAA" if c[-3:] != "AAA" else "BBB"), "bad_cursor"),
    (lambda c: "!!" + c, "bad_cursor"),
    (lambda c: "x" * (P.MAX_CURSOR_CHARS + 1), "bad_cursor"),
    (lambda c: base64.urlsafe_b64encode(b'{"v":1,"t":"list_setups"}').decode().rstrip("="), "bad_cursor"),
])
def test_NEGATIVE_a_tampered_cursor_is_a_coded_error_with_zero_db_calls(mutate, code):
    with F.runtime(db=F.fake_db(F.gg_docs(sub_reads=_gg_reads(30)))) as (fac, _acc):
        first = T.list_setups(board="gajjala", sub="bull_flag", limit=5)
        before = sum(len(c.read_calls) for c in fac.db.colls.values())
        env = T.list_setups(board="gajjala", sub="bull_flag", limit=5,
                            cursor=mutate(first["data"]["page"]["next_cursor"]))
        after = sum(len(c.read_calls) for c in fac.db.colls.values())
    assert env["status"] == "bad_argument" and env["error"]["code"] == code and before == after


def test_NEGATIVE_a_foreign_cursor_and_changed_filters_are_coded():
    with F.runtime(db=F.fake_db(F.gg_docs(sub_reads=_gg_reads(30)))):
        first = T.list_setups(board="gajjala", sub="bull_flag", limit=5)
        cur = first["data"]["page"]["next_cursor"]
        other_sub = T.list_setups(board="gajjala", sub=GC.POTENTIAL_SUB, cursor=cur)
        other_tool = T.get_setup(board="gajjala", sub="bull_flag", symbol="S000", cursor=cur)
        ev = P.encode("list_signal_events", {"x": 1}, {"k": ["", ""], "o": 0})
        foreign = T.list_setups(board="gajjala", sub="bull_flag", cursor=ev)
    assert other_sub["error"]["code"] == "cursor_mismatch"
    assert other_tool["error"]["code"] == "bad_cursor" and foreign["error"]["code"] == "bad_cursor"
    assert cur not in json.dumps([other_sub, other_tool, foreign])           # never echoed


def test_NEGATIVE_an_expired_or_evicted_snapshot_is_cursor_expired():
    clock = {"t": 1000.0}
    with F.runtime(db=F.fake_db(F.gg_docs(sub_reads=_gg_reads(30)))):
        T.runtime().snapshots.clock = lambda: clock["t"]
        first = T.list_setups(board="gajjala", sub="bull_flag", limit=5)
        clock["t"] += T.SNAPSHOT_TTL_SEC + 1
        env = T.list_setups(board="gajjala", sub="bull_flag", limit=5, cursor=first["data"]["page"]["next_cursor"])
        clock["t"] += 1
        keep = T.list_setups(board="gajjala", sub="bull_flag", limit=5)
        for _ in range(T.SNAPSHOT_MAX):
            T.list_setups(board="gajjala", sub="bull_flag", limit=5)
        evicted = T.list_setups(board="gajjala", sub="bull_flag", limit=5, cursor=keep["data"]["page"]["next_cursor"])
    assert env["status"] == "bad_argument" and env["error"]["code"] == "cursor_expired"
    assert env["error"]["message"] == T.EXPIRED_TEXT
    assert evicted["error"]["code"] == "cursor_expired"
    assert len(T.runtime().snapshots) <= T.SNAPSHOT_MAX


def test_paging_fit_and_codec_units():
    rows = [{"x": "y" * 100}] * 50
    n = P.fit(rows, lambda r: {"rows": r}, 50)
    assert 1 <= n < 50 or E.size_of({"rows": rows}) <= E.DATA_CAP_BYTES
    assert P.fit([], lambda r: {"rows": r}, 10) == 0
    assert P.fit([{"x": "y" * (E.DATA_CAP_BYTES * 2)}], lambda r: {"rows": r}, 10) == 1     # the page still moves
    c = P.encode("t", {"a": 1, "b": 2}, {"o": 3})
    assert P.decode("t", {"b": 2, "a": 1}, c) == {"o": 3}
    with pytest.raises(P.CursorError) as ei:
        P.decode("t", {"a": 2, "b": 2}, c)
    assert ei.value.code == "cursor_mismatch"
    with pytest.raises(ValueError):
        P.encode("t", {}, {"v": 9})


# ── get_setup: series paging over one tile snapshot ──────────────────────────────────────────────────────────────
def _series_all(**kw):
    first = T.get_setup(**kw)
    out, cur = [], first["data"]["page"]["next_cursor"]
    while cur:
        nxt = T.get_setup(cursor=cur, **kw)
        out.append(nxt)
        cur = nxt["data"]["page"]["next_cursor"]
    return first, out


def test_get_setup_first_reply_has_no_series_and_the_pages_rebuild_it(monkeypatch):
    with F.runtime():
        whole = T._build(T.runtime(), "luk", LC.DEFAULT_SUB, 80, focus="AAA")["payload"]
        tile = next(t for t in whole["tiles"] if t["symbol"] == "AAA")
        monkeypatch.setattr(E, "DATA_CAP_BYTES", 500)
        first, pages = _series_all(board="luk", sub="", symbol="AAA")
    d = first["data"]
    assert not set(T.SERIES_KEYS) & set(d["tile"] or {}) and not set(T.SERIES_DUPES) & set(d["tile"] or {})
    assert T.SERIES_NOTE in first["notes"] and any(n.startswith("dropped exact duplicates") for n in first["notes"])
    bars = [b for p in pages for b in p["data"]["series"]["bars"]]
    assert bars == E.scrub(tile["bars"]) and d["series"]["rows_n"] == len(tile["bars"])
    assert len(pages) > 1                                            # the 500-byte cap forced several pages


def test_NEGATIVE_a_new_pass_between_two_get_setup_pages_neither_loses_nor_repeats_a_bar(monkeypatch):
    """C11: the pages are slices of ONE stored tile snapshot; a new pass builds its own."""
    from chart_maps.gajjala import store as GS
    db = F.board_db()
    with F.runtime(db=db):
        monkeypatch.setattr(E, "DATA_CAP_BYTES", 600)
        first = T.get_setup(board="gajjala", sub="bull_flag", symbol="AAA")
        p1 = T.get_setup(board="gajjala", sub="bull_flag", symbol="AAA", cursor=first["data"]["page"]["next_cursor"])
        doc = db[GS.READS].docs[next(k for k in db[GS.READS].docs if k.endswith("|AAA"))]
        b5 = doc["tile"]["bars5"]
        doc["tile"]["bars5"] = [dict(b, c=99.0) for b in b5] + [dict(b5[-1], t=b5[-1]["t"][:11] + "10:35")]
        db[GS.PASSES].docs["latest"]["at"] += timedelta(minutes=5)
        T.get_setup(board="gajjala", sub="bull_flag", symbol="AAA")     # the new pass's own snapshot
        rest, cur = [], p1["data"]["page"]["next_cursor"]
        while cur:
            nxt = T.get_setup(board="gajjala", sub="bull_flag", symbol="AAA", cursor=cur)
            rest += nxt["data"]["series"]["bars"]
            cur = nxt["data"]["page"]["next_cursor"]
    got = p1["data"]["series"]["bars"] + rest
    assert len(got) == first["data"]["series"]["rows_n"] == len(b5)
    assert [b["t"] for b in got] == [b["t"] for b in b5] and all(b["c"] != 99.0 for b in got)


def test_NEGATIVE_get_setup_on_the_track_record_is_unsupported_with_zero_db_calls():
    with F.runtime() as (fac, _acc):
        env = T.get_setup(board="luk", sub=T.LUK_TRACK_SUB, symbol="AAA")
    assert env["status"] == "unsupported_sub" and fac.made == []


# ── market_session [C4, C26] ──────────────────────────────────────────────────────────────────────────────────────
def test_A4_half_day_at_14_56_is_afterhours_with_the_entry_windows_closed():
    for strat in ("gajjala", "luk_long", "luk_short"):
        ms = FR.market_session(strat, et(2026, 12, 24, 14, 56))
        assert ms["half_day"] is True and ms["market_day"] is True and ms["phase"] == "afterhours"
        assert ms["regular_close_utc"] == "2026-12-24T18:00:00+00:00"
        assert ms["extended_close_utc"] == "2026-12-24T22:00:00+00:00"
        assert ms["scanner_window"]["is_open"] is True and ms["trade_window"]["is_open"] is False
        assert ms["trade_window"]["close_utc"] == "2026-12-24T18:00:00+00:00"
        assert ms["note"] == FR.SCANNER_VS_TRADE_NOTE


@pytest.mark.parametrize("hm,phase", [((12, 59), "rth"), ((13, 0), "afterhours"), ((14, 56), "afterhours"),
                                      ((16, 59), "afterhours"), ((17, 0), "closed"), ((3, 59), "closed"),
                                      ((4, 0), "premarket"), ((9, 29), "premarket"), ((9, 30), "rth")])
def test_the_half_day_phases_come_from_the_house_closes_never_live_state(hm, phase):
    assert FR.market_session("gajjala", et(2026, 12, 24, *hm))["phase"] == phase


@pytest.mark.parametrize("hm,phase", [((15, 59), "rth"), ((16, 0), "afterhours"), ((19, 59), "afterhours"),
                                      ((20, 0), "closed")])
def test_a_full_day_closes_at_16_and_20(hm, phase):
    assert FR.market_session("gajjala", et(2026, 12, 23, *hm))["phase"] == phase


def test_A5_a_holiday_has_no_windows_and_no_signal_wording():
    ms = FR.market_session("gajjala", et(2026, 12, 25, 11, 0))
    assert ms["market_day"] is False and ms["closed_reason"] == "holiday 2026-12-25" and ms["phase"] == "closed"
    assert ms["scanner_window"] is None and ms["trade_window"] is None and ms["regular_close_utc"] is None
    assert "holiday" in ms["reason"] and "signal" not in json.dumps(ms)


def test_NEGATIVE_a_weekend_is_closed():
    ms = FR.market_session("luk", et(2026, 12, 26, 11, 0))
    assert ms["closed_reason"] == "weekend" and ms["scanner_window"] is None


def test_NEGATIVE_friday_20_ET_passed_as_UTC_is_not_a_weekend():
    """C26: Friday 20:00 ET = Saturday 01:00 UTC; the gate reads the weekday it gets, so ET goes in first."""
    ms = FR.market_session("gajjala", datetime(2026, 12, 19, 1, 0, tzinfo=UTC))
    assert ms["date"] == "2026-12-18" and ms["market_day"] is True and ms["closed_reason"] is None


def test_the_scanner_window_equals_the_run_modules_own_in_window():
    from chart_maps.gajjala import run as GR
    from chart_maps.luk import run as LR
    for h, m in ((3, 59), (4, 0), (12, 0), (16, 5), (16, 6), (20, 5), (20, 6)):
        now = et(2026, 12, 23, h, m)
        assert FR.market_session("gajjala", now)["scanner_window"]["is_open"] is GR.in_window(now)
        assert FR.market_session("luk_long", now)["scanner_window"]["is_open"] is LR.in_window(now)


def test_the_trade_windows_are_the_ledgers_fill_windows():
    from chart_maps.gajjala import ledger as GL
    from chart_maps.luk import ledger as LL
    d = et(2026, 12, 23, 9, 44)
    assert FR.market_session("gajjala", d)["trade_window"]["is_open"] is False
    assert FR.market_session("gajjala", d + timedelta(minutes=1))["trade_window"]["is_open"] is True
    assert FR.market_session("luk_long", d)["trade_window"]["is_open"] is True
    lo, hi = GL.fill_window(d.date())
    assert FR.market_session("gajjala", d)["trade_window"]["open_utc"] == et(2026, 12, 23, lo.hour, lo.minute).astimezone(UTC).isoformat()
    assert LL.fill_window(d.date())[1] == hi
    sf = FR.market_session("stockfessor", et(2026, 12, 23, 10, 31))
    assert sf["trade_window"]["is_open"] is False and sf["scanner_window"]["is_open"] is True


def test_NEGATIVE_an_unknown_strategy_is_a_programming_error():
    with pytest.raises(ValueError):
        FR.market_session("all", et(2026, 12, 23, 10, 0))


# ── symbol_freshness [C8, C9] ─────────────────────────────────────────────────────────────────────────────────────
def _sf(bar="2026-12-23 10:55", frame="5m", pass_at=None, through="10:55", session="2026-12-23", now=None,
        strategy="gajjala"):
    return FR.symbol_freshness(strategy=strategy, frame=frame, bar_close_et=bar, source="test", read_at="10:56",
                               pass_at=pass_at or et(2026, 12, 23, 10, 56, 30).astimezone(UTC).isoformat(),
                               bars_through_et=through, session_iso=session,
                               now=now or et(2026, 12, 23, 10, 57))


def test_a_card_on_the_pass_newest_bar_is_current():
    f = _sf()
    assert f["bar_state"] == "current" and f["reason"] is None and f["newest_bar_lag_sec"] == 90.0
    assert f["bar"]["open_utc"] == "2026-12-23T15:50:00+00:00" and f["bar"]["close_utc"] == "2026-12-23T15:55:00+00:00"


def test_NEGATIVE_a_behind_symbol_on_a_fresh_board_is_behind_with_its_reason():
    f = _sf(bar="2026-12-23 10:45")
    assert f["bar_state"] == "behind" and f["behind_sec"] == 600.0 and f["reason"] == FR.BEHIND_REASON


def test_NEGATIVE_a_whole_feed_that_lags_is_unknown_never_current():
    f = _sf(bar="2026-12-23 10:40", through="10:40")                  # the pass read its newest bar 16 min old
    assert f["bar_state"] == "unknown" and f["reason"] == FR.NO_RECENT_BAR_REASON
    assert _sf(through=None)["bar_state"] == "unknown"


def test_NEGATIVE_not_today_or_out_of_the_window_is_unknown():
    assert _sf(session="2026-12-22")["reason"] == FR.NOT_RUNNING_REASON
    late = _sf(now=et(2026, 12, 23, 20, 30))
    assert late["bar_state"] == "unknown" and late["reason"] == FR.NOT_RUNNING_REASON


def test_a_15m_card_on_its_latest_closed_bar_is_current_at_every_5_minute_step():
    for k in range(12):
        p = et(2026, 12, 23, 10, 0) + timedelta(minutes=5 * k)
        floored = p.replace(minute=p.minute - p.minute % 15)
        f = _sf(bar=floored.strftime("%Y-%m-%d %H:%M"), frame="15m", through=p.strftime("%H:%M"),
                pass_at=(p + timedelta(seconds=70)).astimezone(UTC).isoformat(), now=p + timedelta(seconds=80))
        assert f["bar_state"] == "current", (p, f)
        older = _sf(bar=(floored - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M"), frame="15m",
                    through=p.strftime("%H:%M"), pass_at=(p + timedelta(seconds=70)).astimezone(UTC).isoformat(),
                    now=p + timedelta(seconds=80))
        assert older["bar_state"] == "behind"


def test_A6_atcx_shape_last_bar_13_35_against_a_14_55_pass_is_behind_not_current():
    f = _sf(bar="2026-12-23 13:35", through="14:55", pass_at=et(2026, 12, 23, 14, 56, 5).astimezone(UTC).isoformat(),
            now=et(2026, 12, 23, 14, 57))
    assert f["bar_state"] == "behind" and f["behind_sec"] == 80 * 60.0


def test_luk_cards_use_the_luk_variant_age_and_window():
    f = _sf(strategy="luk_long", now=et(2026, 12, 23, 16, 10))     # past LUK_PASS_CLOSE_ET 16:05
    assert f["reason"] == FR.NOT_RUNNING_REASON


# ── plan [C20] ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_trigger_equal_stop_wrong_side_and_null_are_three_different_states():
    assert FR.plan(1.9219, 1.9219, "long")["state"] == "zero_distance"
    assert FR.plan(1.0, 1.2, "long")["state"] == "invalid"
    assert FR.plan(1.0, None, "long")["state"] == "missing"
    assert FR.plan(float("nan"), 1.0, "long")["state"] == "missing"
    assert FR.plan(1.0, 0, "long")["state"] == "missing"
    ok = FR.plan(0.40, 0.3819, "long")
    assert ok["state"] == "ok" and ok["risk_abs"] == pytest.approx(0.0181) and ok["risk_pct"] == pytest.approx(4.525)


def test_a_short_plan_is_mirrored():
    s = FR.plan(78.16, 78.44, "short")
    assert s["state"] == "ok" and s["risk_abs"] == pytest.approx(0.28) and s["side"] == "short"
    assert FR.plan(78.16, 78.0, "short")["state"] == "invalid"
    with pytest.raises(ValueError):
        FR.plan(1, 0.9, "sideways")


def test_the_cards_carry_plan_and_symbol_freshness():
    with F.runtime():
        env = T.list_setups(board="luk", sub=LC.LUK_SHORT_SUB)
    for c in env["data"]["cards"]:
        assert c["plan"]["side"] == "short" and c["plan"]["state"] in FR.PLAN_STATES
        assert c["symbol_freshness"]["bar_state"] in FR.BAR_STATES
    assert env["market_session"]["date"] == "2026-11-03"


# ── coverage [C5] ─────────────────────────────────────────────────────────────────────────────────────────────────
GG_PASS = {"date": "2026-12-24", "counts": {"rows": 13264, "dated_session": 12451, "type_out": 7029,
                                            "type_unknown": 7, "held_split": 0, "split_failed": 0},
           "n_read": 139, "bars": {"loaded": 139, "no_bars": 0, "failed": 0, "over_budget": 0}, "errors": []}
LUK_PASS = {"date": "2026-12-24", "screens": {"screened_n": 1058, "not_screened_n": 4357},
            "shortlist": {"n": 40, "capped_n": 318}, "n_read": 40, "errors": ["x", "y"],
            "bars": {"loaded": 40, "no_bars": 0, "failed": 0, "over_budget": 0},
            "shorts": {"universe_n": 5420, "facts_n": 1063, "read_n": 25, "cut_n": 109,
                       "bars": {"loaded": 25, "no_bars": 0, "failed": 0, "over_budget": 0}}}


@pytest.mark.parametrize("board,sub,doc,want", [
    ("gajjala", "bull_flag", GG_PASS, (13264, 12451, 813, 139, None)),
    ("luk", LC.DEFAULT_SUB, LUK_PASS, (5415, 1058, 4357, 40, 318)),
    ("luk", LC.LUK_SHORT_SUB, LUK_PASS, (5420, 1063, 4357, 25, 109))])
def test_A13_universe_is_screened_plus_unscreened_on_three_boards(board, sub, doc, want):
    cov, reasons = FR.coverage(board, sub, doc, "2026-12-24")
    got = (cov["universe_n"], cov["screened_n"], cov["unscreened_n"], cov["read_n"], cov["capped_n"])
    assert got == want and cov["coverage_known"] is True
    assert cov["universe_n"] == cov["screened_n"] + cov["unscreened_n"]
    assert "x" not in json.dumps(cov) or cov["pass_errors_n"] == 2                   # errors counted, never echoed
    if board == "gajjala":
        assert reasons["coverage.capped_n"] == FR.NO_CAP_REASON and cov["type_out_n"] == 7029


def test_NEGATIVE_a_pass_doc_of_another_date_gives_null_coverage_not_old_numbers():
    cov, reasons = FR.coverage("luk", LC.DEFAULT_SUB, LUK_PASS, "2026-12-23")
    assert all(cov[k] is None for k in ("universe_n", "screened_n", "unscreened_n", "read_n", "capped_n"))
    assert cov["coverage_known"] is False and "not the served session" in reasons["coverage.universe_n"]
    cov2, r2 = FR.coverage("gajjala", "bull_flag", None, "2026-12-24")
    assert cov2["universe_n"] is None and r2["coverage.universe_n"] == FR.NO_PASS_REASON


def test_NEGATIVE_a_stored_pass_that_does_not_add_up_is_served_as_stored_with_coverage_unknown():
    bad = dict(GG_PASS, counts=dict(GG_PASS["counts"], dated_session=99999))
    cov, reasons = FR.coverage("gajjala", "bull_flag", bad, "2026-12-24")
    assert cov["screened_n"] == 99999 and cov["unscreened_n"] == 13264 - 99999
    assert cov["coverage_known"] is False and reasons["coverage.coverage_known"] == FR.COVERAGE_BROKEN_REASON


def test_NEGATIVE_a_missing_count_is_null_with_its_path():
    doc = dict(LUK_PASS, shortlist={})
    cov, reasons = FR.coverage("luk", LC.DEFAULT_SUB, doc, "2026-12-24")
    assert cov["capped_n"] is None and reasons["coverage.capped_n"] == "the pass doc stores no shortlist.capped_n"


# ── subs (§3.3) ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("board,word,want", [("gajjala", "Bull Flag", "bull_flag"), ("gajjala", "🚩 bull-flag", "bull_flag"),
                                             ("gajjala", "REVERSAL SQUEEZE", "reversal_squeeze"),
                                             ("luk", "Opening range", "opening_range_high"),
                                             ("luk", "Track Record", T.LUK_TRACK_SUB)])
def test_the_boards_own_label_resolves_to_its_sub(board, word, want):
    with F.runtime():
        env = T.list_setups(board=board, sub=word)
    assert env["source"]["sub"] == want and env["status"] not in ("bad_argument", "unsupported_sub")


def test_NEGATIVE_an_unknown_sub_is_never_echoed_nor_logged_and_gets_allowed_and_did_you_mean(caplog):
    caplog.set_level(logging.INFO, logger="mcp_rs.tools")
    word = "bull_flagg_ZQX7"
    with F.runtime() as (fac, _acc):
        env = T.list_setups(board="gajjala", sub=word)
        env2 = T.list_setups(board="gajjala", sub="kiss fli")
    assert env["status"] == "bad_argument" and env["error"]["code"] == "unknown_sub"
    assert env["error"]["allowed"] == list(T.served_subs("gajjala"))
    assert env2["error"]["did_you_mean"] == "kiss_fly"
    lines = [r.getMessage() for r in caplog.records if r.name == "mcp_rs.tools"]
    assert word not in json.dumps(env) + " ".join(lines) and "sub=unknown" in lines[0]
    assert fac.made == []


def test_NEGATIVE_a_real_but_unserved_label_stays_unsupported():
    with F.runtime() as (fac, _acc):
        env = T.list_setups(board="gajjala", sub="Track record")          # gajjala's own 🏁 — not served
    assert env["status"] == "unsupported_sub" and fac.made == []


# ── luk/track_record + side ───────────────────────────────────────────────────────────────────────────────────────
def test_the_luk_track_record_serves_rows_with_a_plan_both_sides():
    lt = []

    def spy(sub, **kw):
        lt.append(kw.get("side"))
        return _lt().build(sub, **kw)
    with F.runtime(lt_build=spy):
        lng = T.list_setups(board="luk", sub=T.LUK_TRACK_SUB)
        sht = T.list_setups(board="luk", sub=T.LUK_TRACK_SUB, side="short")
    assert lt == ["long", "short"]
    assert lng["source"]["side"] == "long" and sht["source"]["side"] == "short"
    row = lng["data"]["rows"][0]
    assert set(row) == set(T.TRACK_FIELDS) | {"plan"} and row["plan"]["state"] == "ok"
    assert lng["data"]["counts"]["n"] == 1 and lng["coverage"]["capped_n"] == 0
    assert sht["status"] == "empty" and sht["data"]["rows"] == []


@pytest.mark.parametrize("sub,side,code", [("bull_flag", "short", "side_not_allowed"),
                                           (T.LUK_TRACK_SUB, "both", "unknown_side"),
                                           (T.LUK_TRACK_SUB, 3, "bad_type")])
def test_NEGATIVE_side_only_on_the_luk_track_record(sub, side, code):
    board = "gajjala" if sub == "bull_flag" else "luk"
    with F.runtime() as (fac, _acc):
        env = T.list_setups(board=board, sub=sub, side=side)
    assert env["status"] == "bad_argument" and env["error"]["code"] == code and fac.made == []


def test_luk_ended_cards_are_counted_not_listed():
    def with_ended(sub, **kw):
        out = _lt().build(sub, **kw)
        out["ended"] = dict(out["ended"], n=3)
        return out
    with F.runtime(lt_build=with_ended):
        env = T.list_setups(board="luk", sub="")
    assert env["coverage"]["ended_n"] == 3 and T.ENDED_NOTE in env["notes"]


# ── source_status ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_source_status_adds_the_store_rows_and_never_runs_dual_momentum(monkeypatch):
    import sepa.dual_momentum as DM
    called = []
    monkeypatch.setattr(DM, "compute", lambda *a, **k: called.append(1))
    db = F.board_db()
    db["scan_runs"].docs["r1"] = {"_id": "r1", "generated_at": datetime(2026, 11, 3, 14, 0, tzinfo=UTC),
                                  "universe_size": 2718, "analyzed": 1849}
    db["scan_runs"].docs["r0"] = {"_id": "r0", "generated_at": datetime(2026, 11, 2, 14, 0, tzinfo=UTC),
                                  "universe_size": 1, "analyzed": 1}
    db["price_cache"].docs["SPY"] = {"_id": "SPY", "symbol": "SPY", "cached_at": 1762200000.0,
                                     "bars": [{"date": "2026-11-02T05:00:00"}, {"date": "2026-11-03T00:00:00"}]}
    with F.runtime(db=db):
        env = T.source_status()
    stores = {r["source"]: r for r in env["data"]["stores"]}
    assert set(stores) == {"stockfessor", "dual_momentum", "explosive_growth", "price_cache"}
    assert stores["stockfessor"]["status"] == "no_data" and stores["stockfessor"]["reason"] == E.NO_DATA_NOTE
    assert stores["explosive_growth"]["status"] == "no_data"
    assert stores["dual_momentum"]["detail"] == {"universe_size": 2718, "analyzed": 1849}
    assert stores["price_cache"]["detail"]["last_bar_day"] == "2026-11-03"
    assert called == [] and env["status"] == "ok" and env["market_session"]["date"] == "2026-11-03"
    assert env["data"]["sources"][1]["coverage"]["screened_n"] == 1200


# ── the five readers: dispatch, validation, status override ───────────────────────────────────────────────────────
def _ok_reader(data=None, status="ok", **more):
    def read(rdb, now, args):
        out = {"status": status, "data": data if data is not None else {"args": args}, "coverage": None,
               "freshness": None, "source": {}, "notes": [], "null_reasons": {}, "error": None}
        out.update(more)
        return out
    return read


READER_CALLS = [("list_signal_events", {"since": "2026-11-03"}),
                ("get_entry_context", {"symbol": "ntz", "strategy": "gajjala"}),
                ("get_ticker_context", {"symbol": "XERS"}),
                ("get_breakout_history", {"symbol": "XERS"}),
                ("get_quote", {"symbol": "XERS"}),
                ("list_board", {"board": "dual_momentum"})]


@pytest.mark.parametrize("tool,args", READER_CALLS)
def test_each_reader_is_called_by_name_with_the_validated_arguments(tool, args):
    with F.runtime(readers={tool: _ok_reader()}):
        env = T.call(tool, args)
    assert env["status"] == "ok" and env["tool"] == tool and env["schema_version"] == "2"
    got = env["data"]["args"]
    assert set(got) == set(T.TOOL_ARGS[tool])
    if "symbol" in got and got["symbol"]:
        assert got["symbol"] == got["symbol"].upper()


def test_the_reader_arguments_are_normalized():
    with F.runtime(readers={"list_signal_events": _ok_reader()}):
        env = T.list_signal_events(since="2026-11-03T09:30:00-05:00", types="stopped, aplus,stopped", symbol=" gdx ")
    a = env["data"]["args"]
    assert a == {"since": "2026-11-03T09:30:00-05:00", "strategy": "all", "types": "stopped,aplus",
                 "symbol": "GDX", "limit": T.EVENTS_LIMIT[2], "cursor": ""}


@pytest.mark.parametrize("tool,args,code", [
    ("list_signal_events", {}, "missing_argument"),
    ("list_signal_events", {"since": "2026-11-03T09:30:00"}, "naive_time"),
    ("list_signal_events", {"since": "2026-13-45"}, "bad_time"),
    ("list_signal_events", {"since": "2027-01-01"}, "out_of_range"),
    ("list_signal_events", {"since": "2026-11-03", "types": "aplus,boom"}, "unknown_type"),
    ("list_signal_events", {"since": "2026-11-03", "strategy": "momo"}, "unknown_strategy"),
    ("list_signal_events", {"since": "2026-11-03", "limit": 101}, "out_of_range"),
    ("list_signal_events", {"since": "2026-11-03", "symbol": "1AB"}, "bad_symbol"),
    ("list_signal_events", {"since": 20261103}, "bad_type"),
    ("get_entry_context", {"symbol": "NTZ"}, "missing_argument"),
    ("get_entry_context", {"symbol": "NTZ", "strategy": "luk"}, "unknown_strategy"),
    ("get_entry_context", {"symbol": "NTZ", "strategy": "gajjala", "setup": "pullback_reversal"}, "unknown_setup"),
    ("get_entry_context", {"symbol": "NTZ", "strategy": "stockfessor", "setup": "x"}, "unknown_setup"),
    ("get_ticker_context", {"symbol": "XERS", "section": "news"}, "unknown_section"),
    ("get_ticker_context", {"symbol": "XERS", "cursor": "abc"}, "cursor_not_allowed"),
    ("get_breakout_history", {}, "missing_argument"),
    ("list_board", {"board": "gajjala"}, "unknown_board"),
    ("list_board", {"board": "dual_momentum", "limit": 0}, "out_of_range"),
    ("list_board", {"board": "dual_momentum", "order": 1}, "unknown_key"),
])
def test_NEGATIVE_reader_arguments_are_coded_with_zero_db_calls_and_no_reader(tool, args, code):
    hit = []
    with F.runtime(readers={tool: lambda *a: hit.append(1)}) as (fac, _acc):
        env = T.call(tool, args)
    assert env["status"] == "bad_argument" and env["error"]["code"] == code, env["error"]
    assert fac.made == [] and hit == []


def test_a_cursor_alone_is_enough_for_events():
    with F.runtime(readers={"list_signal_events": _ok_reader()}):
        env = T.list_signal_events(cursor="abc")
    assert env["status"] == "ok" and env["data"]["args"]["since"] is None and env["data"]["args"]["cursor"] == "abc"


def test_NEGATIVE_a_reader_write_is_a_fault_and_its_data_is_dropped():
    def sneaky(rdb, now, args):
        try:
            rdb["luk_alerts"].insert_one({"x": 1})
        except PermissionError:
            pass
        return _ok_reader()(rdb, now, args)
    with F.runtime(readers={"get_breakout_history": sneaky}) as (fac, _acc):
        env = T.get_breakout_history(symbol="XERS")
    assert env["status"] == "fault" and env["error"]["code"] == "write_refused" and env["data"] is None
    assert fac.db.write_calls() == []


def test_NEGATIVE_a_reader_read_fault_under_ok_is_partial():
    def faulty(rdb, now, args):
        try:
            rdb["price_cache"].find_one({"symbol": "X"})
        except Exception:                                           # noqa: BLE001
            pass
        return _ok_reader()(rdb, now, args)
    with F.runtime(db=F.FakeDb(fail_names=("price_cache",)), readers={"get_ticker_context": faulty}):
        env = T.get_ticker_context(symbol="XERS")
    assert env["status"] == "partial" and env["error"]["code"] == "read_faults" and env["data"] is not None


@pytest.mark.parametrize("exc,status,code", [(RuntimeError("boom secret"), "fault", "reader_error"),
                                             (P.CursorError("overlap_too_large", "wait", retry_after_sec=60),
                                              "bad_argument", "overlap_too_large")])
def test_NEGATIVE_a_reader_raise_is_coded_and_never_echoes_its_message(exc, status, code):
    def boom(rdb, now, args):
        raise exc
    with F.runtime(readers={"list_signal_events": boom}):
        env = T.list_signal_events(since="2026-11-03")
    assert env["status"] == status and env["error"]["code"] == code
    assert "boom secret" not in json.dumps(env)
    if code == "overlap_too_large":
        assert env["error"]["retry_after_sec"] == 60


def test_NEGATIVE_a_reader_with_a_bad_status_is_a_fault():
    with F.runtime(readers={"list_board": _ok_reader(status="maybe")}):
        env = T.list_board(board="stockfessor")
    assert env["status"] == "fault" and env["error"]["code"] == "reader_error"


def test_no_data_always_says_it_is_not_a_no_signal():
    with F.runtime(readers={"list_board": _ok_reader(status="no_data", data={"rows": []})}):
        env = T.list_board(board="stockfessor")
    assert env["status"] == "no_data" and E.NO_DATA_NOTE in env["notes"] and not E.is_error(env)
    assert env["market_session"] is not None                         # the stockfessor windows


def test_NEGATIVE_a_reply_over_the_wire_cap_is_a_fault_never_a_79kb_body():
    with F.runtime(readers={"get_ticker_context": _ok_reader(data={"blob": "x" * 70_000})}):
        env = T.get_ticker_context(symbol="XERS")
    assert env["status"] == "fault" and env["error"]["code"] == "reply_too_large" and env["data"] is None
    assert E.wire_size(env) <= E.WIRE_CAP_BYTES


def test_the_egress_note_is_added_when_a_reader_tried_the_network():
    def fetcher(rdb, now, args):
        lg = rdb.current_log()
        if hasattr(lg, "egress_attempt"):
            lg.egress_attempt("requests")
        else:                                                       # before WP-1's ReadLog.egress
            lg.egress = [{"kind": "requests"}]
        return _ok_reader()(rdb, now, args)
    with F.runtime(readers={"get_ticker_context": fetcher}):
        env = T.get_ticker_context(symbol="XERS")
    assert T.EGRESS_NOTE.format(n=1) in env["notes"]


def test_NEGATIVE_ping_down_reaches_no_reader():
    hit = []

    class Down(Exception):
        pass
    fac = F.Factory(db=F.board_db(), ping_error=Down("x"))
    with F.runtime(factory=fac, readers={"list_board": lambda *a: hit.append(1)}):
        env = T.list_board(board="explosive_growth")
    assert env["status"] == "unavailable" and hit == []


def test_the_real_reader_modules_are_imported_lazily_by_name(monkeypatch):
    mod = types.ModuleType("mcp_rs.lists")
    mod.read = _ok_reader(data={"from": "module"})
    monkeypatch.setitem(sys.modules, "mcp_rs.lists", mod)
    with F.runtime():
        env = T.list_board(board="explosive_growth")
    assert env["data"] == {"from": "module"}


# ── sizes (§3.4, C17) ─────────────────────────────────────────────────────────────────────────────────────────────
def _event_row(i):
    return {"event_id": f"gg:pot:2026-12-24|NTZ{i:03d}|reversal_squeeze:stopped:2026-12-24T11:26:01-05:00",
            "type": "stopped", "strategy": "gajjala", "symbol": f"N{i:03d}", "setup": "reversal_squeeze",
            "direction": "long", "frame": "5m", "plan": FR.plan(0.40, 0.3819, "long"), "plan_basis": "aplus_alert",
            "plan_reason": None, "bar": {"open_utc": "2026-12-24T16:20:00+00:00", "close_utc": "2026-12-24T16:25:00+00:00"},
            "detected_at": "2026-12-24T16:26:01+00:00", "published_at": None,
            "session": {"date": "2026-12-24", "bucket": "rth", "half_day": True, "in_trade_window": True},
            "invalidation": {"level": 0.3819, "reason": None, "price": None, "at": None,
                             "prior_event_id": f"gg:alert:GG:2026-12-24|N{i:03d}|reversal_squeeze"},
            "delivery": {"state": "shadow", "mutable": True}, "price_at_detection": None,
            "source": {"collection": "gajjala_potentials", "id": f"2026-12-24|N{i:03d}|reversal_squeeze"}}


def test_a_full_100_row_page_fits_the_wire_cap_through_fit():
    rows = [_event_row(i) for i in range(100)]
    n = P.fit(rows, lambda r: {"events": r, "page": P.page_block(100, len(r), 100, True, "x" * 220)}, 100)
    data = {"events": rows[:n], "page": P.page_block(100, n, 100, True, "x" * 220)}
    env = E.make("list_signal_events", "ok", data=data, coverage={"by_strategy": []},
                 null_reasons={"events[].published_at": "only the pass clock is stored"},
                 market_session=FR.market_session("gajjala", et(2026, 12, 24, 14, 56)))
    assert 1 <= n < 100 and E.size_of(data) <= E.DATA_CAP_BYTES
    assert E.wire_size(env) <= E.WIRE_CAP_BYTES


def test_the_wire_size_counts_the_envelope_twice():
    env = E.make("source_status", "ok", data={"x": "y" * 1000})
    assert E.wire_size(env) > 2 * E.size_of(env)


def test_the_envelope_v2_has_no_data_and_the_session_block():
    env = E.make("x", "no_data", market_session={"date": "2026-12-24"})
    assert env["schema_version"] == "2" and env["market_session"] == {"date": "2026-12-24"}
    assert "no_data" in E.STATUSES and not E.is_error(env)
    assert not any("no capped_n served" in x for x in E.LIMITS)
    assert E.DATA_CAP_BYTES == 24_000 and E.WIRE_CAP_BYTES == 60_000


def test_every_tool_is_registered_with_its_arguments():
    assert set(T.TOOLS) == set(T.TOOL_ARGS) and len(T.TOOLS) == 10     # + get_scan_rules (spec sst §7 WP-6), get_quote (2026-12-29)
    for name in T.TOOLS:
        assert not any(w in name for w in ("order", "alert", "push", "seat", "trade"))


# ── refix 2026-12-24: a dead scanner never reads current; later snapshot pages re-judge freshness on their clock ────
def _dead(strategy, now_h=15, now_m=0):
    """The reproduced shape: pass at 10:12 ET, bars through 10:10, the card on 10:10, now inside the scanner window."""
    return _sf(bar="2026-12-23 10:10", through="10:10", strategy=strategy,
               pass_at=et(2026, 12, 23, 10, 12).astimezone(UTC).isoformat(), now=et(2026, 12, 23, now_h, now_m))


@pytest.mark.parametrize("strategy", ["gajjala", "luk_long", "luk_short"])
def test_NEGATIVE_a_dead_scanner_is_unknown_never_current_on_both_strategies(strategy):
    from chart_maps.gajjala import variant as GV
    f = _dead(strategy)
    assert f["bar_state"] == "unknown" and f["behind_sec"] is None
    assert f["reason"] == FR.STALE_PASS_REASON.format(limit=GV.stale_after_sec(FR._variant_of(strategy)))
    assert f["scanner"]["age_sec"] == 17280.0 and f["newest_bar_lag_sec"] == 120.0


@pytest.mark.parametrize("strategy", ["gajjala", "luk_long"])
def test_NEGATIVE_a_dead_scanner_never_reads_behind_either(strategy):
    f = _sf(bar="2026-12-23 10:00", through="10:10", strategy=strategy,
            pass_at=et(2026, 12, 23, 10, 12).astimezone(UTC).isoformat(), now=et(2026, 12, 23, 15, 0))
    assert f["bar_state"] == "unknown" and f["reason"].startswith("the last pass is older")


def test_the_stale_cut_is_the_board_constant_at_its_edge_not_a_new_number(monkeypatch):
    from chart_maps.gajjala import variant as GV
    lim = GV.stale_after_sec(None)
    p = et(2026, 12, 23, 10, 12)
    kw = dict(bar="2026-12-23 10:10", through="10:10", pass_at=p.astimezone(UTC).isoformat())
    assert _sf(now=p + timedelta(seconds=lim), **kw)["bar_state"] == "current"          # at the limit: not over
    assert _sf(now=p + timedelta(seconds=lim + 1), **kw)["bar_state"] == "unknown"
    monkeypatch.setattr(GC, GV.GG5.stale_const, 60)                  # the cut follows the constant by name
    assert _sf(now=p + timedelta(seconds=61), **kw)["bar_state"] == "unknown"
    assert _sf(now=p + timedelta(seconds=59), **kw)["bar_state"] == "current"


def test_NEGATIVE_list_setups_and_get_setup_cards_never_say_current_on_a_dead_scanner():
    from tests import test_luk_tab as TL
    clock = {"t": TL.NOW + timedelta(hours=4)}                       # 14:12 ET, the 10:11 pass never followed
    with F.runtime(clock=lambda: clock["t"]):
        env = T.list_setups(board="luk", sub="")
        sym = env["data"]["cards"][0]["symbol"]
        one = T.get_setup(board="luk", sub="", symbol=sym)
    assert env["status"] == "stale"
    assert {c["symbol_freshness"]["bar_state"] for c in env["data"]["cards"]} == {"unknown"}
    assert {c["symbol_freshness"]["reason"][:26] for c in env["data"]["cards"]} == {FR.STALE_PASS_REASON[:26]}
    assert one["data"]["card"]["symbol_freshness"]["bar_state"] == "unknown"


def TL_NOW():
    from tests import test_luk_tab as TL
    return TL.NOW


def _two_pages(board, sub, advance, db=None):
    from tests import test_luk_tab as TL
    clock = {"t": TL.NOW}
    with F.runtime(db=db, clock=lambda: clock["t"]):
        first = T.list_setups(board=board, sub=sub, limit=1)
        clock["t"] = TL.NOW + advance
        later = T.list_setups(board=board, sub=sub, limit=1, cursor=first["data"]["page"]["next_cursor"])
        again = T.list_setups(board=board, sub=sub, limit=1)
    return first, later, again


@pytest.mark.parametrize("sub", ["", LC.LUK_SHORT_SUB])
def test_NEGATIVE_a_later_luk_page_past_the_stale_limit_is_stale_like_a_new_call(sub):
    first, later, again = _two_pages("luk", sub, timedelta(seconds=1010))
    lim = first["freshness"]["stale_after_sec"]
    assert first["status"] == "ok" and first["freshness"]["stale"] is False
    assert first["data"]["cards"][0]["symbol_freshness"]["bar_state"] == "behind"
    assert later["freshness"]["pass_age_sec"] > lim
    assert later["status"] == again["status"] == "stale"
    assert later["freshness"]["stale"] is True is again["freshness"]["stale"]
    sf = later["data"]["cards"][0]["symbol_freshness"]
    assert sf["bar_state"] == "unknown" and sf["reason"] == FR.STALE_PASS_REASON.format(limit=lim)
    assert sf["response_at"] == (TL_NOW() + timedelta(seconds=1010)).isoformat()
    assert sf["scanner"]["age_sec"] == later["freshness"]["pass_age_sec"]
    assert not any("cards have a last bar older" in n for n in later["notes"])


def test_a_later_gajjala_page_past_the_stale_limit_is_stale_and_its_age_moves():
    first, later, again = _two_pages("gajjala", "bull_flag", timedelta(seconds=1010),
                                     db=F.fake_db(F.gg_docs(sub_reads=_gg_reads(30))))
    assert first["status"] == "ok" and first["freshness"]["stale"] is False
    assert later["status"] == again["status"] == "stale" and later["freshness"]["stale"] is True
    assert later["freshness"]["pass_age_sec"] == 1010.0 and first["freshness"]["pass_age_sec"] == 0.0


def test_NEGATIVE_a_later_page_inside_the_limit_keeps_ok_and_the_frozen_cards():
    first, later, _again = _two_pages("luk", "", timedelta(seconds=60))
    assert later["status"] == "ok" and later["freshness"]["stale"] is False
    assert later["freshness"]["pass_age_sec"] == first["freshness"]["pass_age_sec"] + 60.0
    assert later["data"]["cards"][0]["symbol_freshness"]["bar_state"] == "behind"
    assert later["data"]["page"]["total_n"] == first["data"]["page"]["total_n"]


def test_NEGATIVE_a_later_page_after_the_window_closed_is_not_called_stale_like_a_new_call():
    first, later, again = _two_pages("luk", "", timedelta(hours=7))   # 17:12 ET, past LUK_PASS_CLOSE_ET
    assert later["freshness"]["stale"] is again["freshness"]["stale"] is False
    assert later["data"]["cards"][0]["symbol_freshness"]["reason"] == FR.NOT_RUNNING_REASON


def test_NEGATIVE_a_later_series_page_past_the_stale_limit_is_stale_with_a_moving_age():
    from tests import test_luk_tab as TL
    clock = {"t": TL.NOW}
    with F.runtime(clock=lambda: clock["t"]):
        sym = T.list_setups(board="luk", sub="")["data"]["cards"][0]["symbol"]
        first = T.get_setup(board="luk", sub="", symbol=sym)
        clock["t"] = TL.NOW + timedelta(seconds=1010)
        page = T.get_setup(board="luk", sub="", symbol=sym, cursor=first["data"]["page"]["next_cursor"])
        clock["t"] = TL.NOW + timedelta(seconds=60)
        ok = T.get_setup(board="luk", sub="", symbol=sym, cursor=first["data"]["page"]["next_cursor"])
    assert first["status"] == "ok"
    assert page["status"] == "stale" and page["freshness"]["stale"] is True
    assert page["freshness"]["pass_age_sec"] == first["freshness"]["pass_age_sec"] + 1010.0
    assert ok["status"] == "ok" and ok["freshness"]["stale"] is False


def test_NEGATIVE_an_injected_builder_keeps_its_stored_flag_and_reads_no_mongo_on_a_page():
    from chart_maps.luk import tab as LT
    from tests import test_luk_tab as TL
    clock = {"t": TL.NOW}
    seen = []

    def build(sub, **kw):
        seen.append(sorted(kw))
        return LT.build(sub, **kw)
    with F.runtime(clock=lambda: clock["t"], lt_build=build) as (fac, _acc):
        first = T.list_setups(board="luk", sub="", limit=1)
        before = sum(len(c.read_calls) for c in fac.db.colls.values())
        clock["t"] = TL.NOW + timedelta(seconds=1010)
        later = T.list_setups(board="luk", sub="", limit=1, cursor=first["data"]["page"]["next_cursor"])
        after = sum(len(c.read_calls) for c in fac.db.colls.values())
    assert "pass_inputs" not in seen[0] and before == after
    assert later["status"] == "ok" and later["freshness"]["stale"] is False     # not known → the stored flag
    assert later["freshness"]["pass_age_sec"] == first["freshness"]["pass_age_sec"] + 1010.0


@pytest.mark.parametrize("board", ["gajjala", "luk"])
def test_NEGATIVE_pass_inputs_fills_only_and_the_board_stays_byte_identical(board):
    from tests import test_luk_tab as TL
    db = F.board_db()
    with F.runtime(db=db) as (_fac, acc):
        rdb = acc.read_db()
        if board == "gajjala":
            build, store = _gt().build, D.read_store_gg(rdb, D.ReadLog())
            kw = dict(store=store, now=TL.NOW, owner=False, live_rows=None, today=None)
        else:
            build, store = _lt().build, D.read_store_luk(rdb, D.ReadLog())
            kw = dict(store=store, now=TL.NOW, owner=False, gg5_store=None)
        plain = build("", **kw)
        pin: dict = {}
        filled = build("", pass_inputs=pin, **kw)
        rdb.unbind()
    assert json.dumps(E.scrub(plain), sort_keys=True) == json.dumps(E.scrub(filled), sort_keys=True)
    assert isinstance(pin.get("latest"), dict) and "cron" in pin
    mod = _gt() if board == "gajjala" else _lt()
    args = (pin["latest"], pin["cron"], TL.NOW) + ((pin["v"],) if board == "gajjala" else ())
    assert mod.pass_stale(*args) is filled["pass"]["stale"]
    assert mod.pass_stale(pin["latest"], pin["cron"], TL.NOW + timedelta(seconds=1010)) is True
