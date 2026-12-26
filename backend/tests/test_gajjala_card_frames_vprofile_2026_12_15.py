"""📊 The card GET serves the 👀 Watch's volume profile — the 🅰️ Past A+ charts (spec aplusvp §3.1 / §3.2, WP be-frames, 2026-12-15).

Ajay 2026-12-15, verbatim: "Can I get volume profile in past A+ too please default on on all the charts".

`GET /chart-maps/gajjala/frames/{symbol}` gains ONE key, LAST: `vprofile` = `vprofile.served` of the block the 1m frame's
source already holds — the same-session Watch tile's stored block (the ONE find_one), or the block the Watch writer's
`tile_update` builds for an on-demand frame — as of its stamp, never `stale`. A block that stopped loading (older than the
GG1 threshold at min(now, the Watch loop's last pass = the extended close + BAR_SETTLE_SEC)) or with no readable stamp
→ null. Pins: both paths byte-equal to the Watch's own
`served`; the tap stamp ([C3] the age is the stamp's own); after the close and the next morning; NEGATIVES throughout —
stopped / undated / tapped-then-left / junk / switches off / faults / no extra fetch / no extra Mongo call / no write /
no profile formula in the file / no alert or gate module imports it.
"""
from __future__ import annotations

import ast
import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from chart_maps import api as API
from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import card_frames as CF
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import vprofile as VP
from orderflow import tape as TP
from tests.test_gajjala_card_frames_2026_11_16 import _g1_doc, _g5_doc, _utc, _watch_doc
from tests.test_gajjala_card_frames_on_demand_2026_11_18 import (ET, IN_RTH, S, SESSION, SYM, Counting, Loader, SpyColl,
                                                                 _fetch, _stores)

SRC = Path(CF.__file__).read_text(encoding="utf-8")
BACKEND = Path(__file__).resolve().parents[1]
STALE_WORDS = VP.STALE_TEXT.split("{")[0].strip()              # "⚠️ Not refreshed since"
LATE = datetime(2026, 11, 13, 21, 0, tzinfo=ET)               # after the 20:05 pass close, same day
SAT_3AM = datetime(2026, 11, 14, 3, 0, tzinfo=ET)             # the next morning (Saturday) → session 11-13
SUN = datetime(2026, 11, 15, 12, 0, tzinfo=ET)                # a Sunday → session 11-13


def _thr() -> int:
    return V.stale_after_sec(V.GG1)


def _block(now=IN_RTH):
    """A REAL stored block — the Watch writer's own (`tile_update` on the Watch frames path)."""
    F = BLD.frames([SYM], S, now, load_day=Loader(), stats={}, per_name={})
    return BLD.tile_update(SYM, F[SYM], S, now, "loaded")[1]["$set"][VP.TILE_KEY]


BLOCK = _block()


_DEFAULT = object()


def _wd(loaded, *, last1="14:20", block=_DEFAULT, session=SESSION):
    wd = _watch_doc(_utc(loaded), last1=last1, session=session)
    if block is not _DEFAULT:
        if block is not None:
            wd[VP.TILE_KEY] = block
    else:
        wd[VP.TILE_KEY] = dict(BLOCK)
    return wd


def _out(wd, now=IN_RTH, *, fetch=None, g5_at=None):
    g5 = _g5_doc(_utc(g5_at or (min(now, IN_RTH) - timedelta(seconds=60))))
    return CF.build(SYM, now, stores=_stores(g5, None, wt=SpyColl([wd] if wd else []), fetch=fetch))


def _ok(vp):
    """Every non-null card profile: the Watch row's shape, never stale, no stale words."""
    assert isinstance(vp, dict) and tuple(vp) == VP.SERVED_KEYS
    assert vp["stale"] is False and STALE_WORDS not in vp["title"]
    assert 1 <= len(vp["rows"]) <= TP.PROFILE_BUCKETS
    json.dumps(vp, allow_nan=False)


# ── the two paths ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_on_demand_serves_the_watch_writers_own_block_last_key():
    ld = Loader()
    out = CF.build(SYM, IN_RTH, stores=_stores(_g5_doc(_utc(IN_RTH)), None, fetch=_fetch(ld)))
    F = BLD.frames([SYM], S, IN_RTH, load_day=Loader(), stats={}, per_name={})
    upd = BLD.tile_update(SYM, F[SYM], S, IN_RTH, "loaded")[1]
    exp = VP.served({VP.TILE_KEY: upd["$set"][VP.TILE_KEY]}, as_of=PL._clock(upd["$set"]["loaded_at"], IN_RTH),
                    stale=False)
    assert exp is not None and out["vprofile"] == exp
    _ok(out["vprofile"])
    assert list(out)[-1] == "vprofile" and out["frames"][2]["source"]["kind"] == CF.SOURCE_ON_DEMAND
    assert out["vprofile"]["from_et"] == "2026-11-12 09:30" and out["vprofile"]["prev_missing"] is False
    assert out["vprofile"]["as_of"] == "15:30"
    assert "_vp" not in json.dumps(out, default=str) and "_ov" not in json.dumps(out, default=str)


def test_watch_path_fresh_tile_serves_its_stored_block_and_never_asks_the_builder():
    c = Counting()
    wd = _wd(IN_RTH - timedelta(seconds=30))
    out = _out(wd, fetch=c)
    assert c.calls == 0 and out["frames"][2]["source"]["kind"] == CF.SOURCE_WATCH
    assert out["vprofile"] == VP.served(wd, as_of=PL._clock(wd["loaded_at"], IN_RTH), stale=False)
    _ok(out["vprofile"])
    assert out["vprofile"]["as_of"] == "15:29" and list(out)[-1] == "vprofile"


def test_tap_two_minutes_ago_on_a_70_minute_old_tile_is_served_as_of_the_tap():
    wd = _wd(IN_RTH - timedelta(minutes=70))
    tap = _utc(IN_RTH - timedelta(minutes=2))
    wd[VP.AT_KEY], wd[VP.TO_KEY] = tap, wd[VP.TILE_KEY]["to_et"]
    out = _out(wd)
    _ok(out["vprofile"])
    assert out["vprofile"]["as_of"] == PL._clock(tap, IN_RTH) == "15:28"
    assert out["frames"][2]["stale"] is True                    # the 1m frame keeps its own (11-18) rule


def test_after_the_close_a_tile_loaded_by_the_last_pass_is_served():
    wd = _wd(datetime(2026, 11, 13, 20, 4, tzinfo=ET), last1="19:59")
    o = _out(wd, LATE)
    assert o["in_window"] is False and o["session"] == SESSION
    _ok(o["vprofile"])
    assert o["vprofile"]["as_of"] == "20:04"
    assert o["vprofile"] == VP.served(wd, as_of="20:04", stale=False)


@pytest.mark.parametrize("now", [SAT_3AM, SUN])
def test_next_morning_and_a_sunday_serve_the_last_session_block_with_a_dated_as_of(now):
    wd = _wd(datetime(2026, 11, 13, 20, 4, tzinfo=ET), last1="19:59")
    o = _out(wd, now)
    assert o["session"] == SESSION and o["is_today"] is False
    _ok(o["vprofile"])
    assert o["vprofile"]["as_of"] == "2026-11-13 20:04"


def test_vp_ref_is_now_in_the_window_and_the_loops_last_pass_after_it():
    # REFIX 2026-12-15 (spec aplusvp, be-frames): the ref was the 20:05 pass close, a moment the loop never writes at;
    # it is now the Watch loop's LAST pass = the session's extended close + GC.BAR_SETTLE_SEC (both by name).
    assert CF._vp_ref(S, IN_RTH) == IN_RTH
    last = CF._vp_ref(S, LATE)
    _rth, ext = AL._closes(S)
    assert last == datetime.combine(S, ext, tzinfo=ET) + timedelta(seconds=GC.BAR_SETTLE_SEC)
    assert last.strftime("%H:%M:%S") == "20:00:30" and last.date() == S and last.tzinfo is not None
    assert last.strftime("%H:%M") != GC.PASS_CLOSE_ET                      # NEGATIVE: never the 20:05 pass close
    assert CF._vp_ref(S, SAT_3AM) == last


# ── REFIX 2026-12-15: the age after the close is read at the loop's REAL last pass (extended close + settle) ────────
HALF = datetime(2026, 11, 27).date()                          # a half day (the house table): extended close 17:00
HALF_ISO = HALF.isoformat()
XMAS_EVE = datetime(2026, 12, 24).date()                      # the next half day (12-25 closed, then a weekend)


def _last_pass(d) -> datetime:
    """The Watch loop's last pass of session d as the loop writes it: extended close + GC.BAR_SETTLE_SEC."""
    return datetime.combine(d, AL._closes(d)[1], tzinfo=ET) + timedelta(seconds=GC.BAR_SETTLE_SEC)


def _src(stamp_et) -> dict:
    return CF._vp_src(dict(BLOCK), _utc(stamp_et))


def test_half_days_are_in_the_house_table_and_the_last_pass_is_1700_30():
    assert AL._closes(HALF)[1].strftime("%H:%M") == AL._closes(XMAS_EVE)[1].strftime("%H:%M") == "17:00"
    assert _last_pass(HALF).strftime("%H:%M:%S") == "17:00:30"
    assert CF._vp_ref(HALF, datetime(2026, 11, 27, 21, 0, tzinfo=ET)) == _last_pass(HALF)
    assert CF._vp_ref(HALF, datetime(2026, 11, 27, 16, 0, tzinfo=ET)) == datetime(2026, 11, 27, 16, 0, tzinfo=ET)


@pytest.mark.parametrize("now", [datetime(2026, 11, 13, 20, 1, tzinfo=ET), LATE, SAT_3AM, SUN])
def test_normal_day_real_last_pass_stamp_2000_30_is_served_all_evening_and_the_weekend(now):
    stamp = _last_pass(S)
    assert stamp.strftime("%H:%M:%S") == "20:00:30"
    vp = CF._served_vp(_src(stamp), S, now)
    _ok(vp)
    assert vp == VP.served({VP.TILE_KEY: BLOCK}, as_of=PL._clock(_utc(stamp), now), stale=False)


@pytest.mark.parametrize("now", [LATE, SAT_3AM])
def test_normal_day_one_missed_final_pass_1959_30_is_still_served(now):
    _ok(CF._served_vp(_src(_last_pass(S) - timedelta(minutes=1)), S, now))


def test_normal_day_real_last_pass_through_the_full_card_get():
    wd = _wd(_last_pass(S), last1="20:00")
    for now in (LATE, SAT_3AM):
        o = _out(wd, now)
        _ok(o["vprofile"])
        assert o["vprofile"]["as_of"].endswith("20:00")


@pytest.mark.parametrize("d, now", [
    (HALF, datetime(2026, 11, 27, 17, 6, tzinfo=ET)),          # in the pass window, after the half-day close
    (HALF, datetime(2026, 11, 27, 21, 0, tzinfo=ET)),
    (HALF, datetime(2026, 11, 28, 3, 0, tzinfo=ET)),           # next morning (Saturday)
    (XMAS_EVE, datetime(2026, 12, 24, 17, 6, tzinfo=ET)),
    (XMAS_EVE, datetime(2026, 12, 28, 3, 0, tzinfo=ET)),       # Monday 03:00 — still session 12-24
])
def test_half_day_real_last_pass_stamp_1700_30_is_served(d, now):
    from chart_maps.gajjala import tab as GT
    assert GT.session_for(now)[0] == d
    _ok(CF._served_vp(_src(_last_pass(d)), d, now))


def test_half_day_real_last_pass_through_the_full_card_get():
    wd = _wd(_last_pass(HALF), last1="17:00", session=HALF_ISO)
    for now in (datetime(2026, 11, 27, 17, 6, tzinfo=ET), datetime(2026, 11, 27, 21, 0, tzinfo=ET),
                datetime(2026, 11, 28, 3, 0, tzinfo=ET)):
        o = CF.build(SYM, now, stores=_stores(None, None, wt=SpyColl([wd])))
        assert o["session"] == HALF_ISO and o["frames"][2]["source"]["kind"] == CF.SOURCE_WATCH
        _ok(o["vprofile"])


@pytest.mark.parametrize("d, now", [
    (S, LATE), (S, SAT_3AM), (S, SUN),
    (HALF, datetime(2026, 11, 27, 17, 6, tzinfo=ET)), (HALF, datetime(2026, 11, 27, 21, 0, tzinfo=ET)),
    (HALF, datetime(2026, 11, 28, 3, 0, tzinfo=ET)), (XMAS_EVE, datetime(2026, 12, 28, 3, 0, tzinfo=ET)),
])
def test_NEGATIVE_a_block_that_stopped_before_the_last_pass_is_null(d, now):
    stopped = _last_pass(d) - timedelta(seconds=_thr() + 60)
    assert CF._served_vp(_src(stopped), d, now) is None
    _ok(CF._served_vp(_src(_last_pass(d) - timedelta(seconds=_thr() - 60)), d, now))   # just inside: served


def test_NEGATIVE_half_day_stopped_earlier_is_null_through_the_full_card_get():
    wd = _wd(_last_pass(HALF) - timedelta(seconds=_thr() + 60), last1="16:50", session=HALF_ISO)
    o = CF.build(SYM, datetime(2026, 11, 27, 21, 0, tzinfo=ET), stores=_stores(None, None, wt=SpyColl([wd])))
    assert o["session"] == HALF_ISO and "vprofile" in o and o["vprofile"] is None


def test_NEGATIVE_the_settle_seconds_are_read_by_name_at_call_time(monkeypatch):
    stamp = _last_pass(S) + timedelta(seconds=_thr() + 60)    # a stamp the old rule never reached
    monkeypatch.setattr(GC, "BAR_SETTLE_SEC", GC.BAR_SETTLE_SEC + 2 * _thr())
    assert CF._vp_ref(S, SAT_3AM) == _last_pass(S)
    _ok(CF._served_vp(_src(stamp), S, SAT_3AM))


def test_NEGATIVE_the_close_is_the_watch_builders_reader_never_a_new_pass_module_import():
    assert CF.BLD.AL is AL
    assert "BLD.AL._closes(session)" in SRC and "GC.BAR_SETTLE_SEC" in SRC
    assert "GT._close_et(" not in SRC
    imports = [ln for ln in SRC.splitlines() if re.match(r"\s*(from|import)\s", ln)]
    for ln in imports:
        assert not re.search(r"\b(detectors|alerts|run|run_1m)\b", ln), ln


# ── NEGATIVES [C2] — a block that stopped loading is never drawn ─────────────────────────────────────────────────────
def test_NEGATIVE_stopped_watch_tile_in_window_serves_null_keeps_its_1m_frame_and_fetches_nothing():
    c = Counting()
    wd = _wd(IN_RTH - timedelta(seconds=_thr() + 60))
    out = _out(wd, fetch=c, g5_at=IN_RTH - timedelta(seconds=10))
    f1 = out["frames"][2]
    assert out["vprofile"] is None and "vprofile" in out
    assert f1["source"]["kind"] == CF.SOURCE_WATCH and f1["stale"] is True and f1["tile"]["bars"]
    assert c.calls == 0 and out["stale"] is False             # GG5 fresh; the builder never asked


def test_NEGATIVE_threshold_is_read_by_name_at_call_time(monkeypatch):
    wd = _wd(IN_RTH - timedelta(seconds=_thr() + 60))
    assert _out(wd)["vprofile"] is None
    monkeypatch.setattr(GC, "GG1M_STALE_AFTER_SEC", 10 ** 6)
    _ok(_out(wd)["vprofile"])


def test_NEGATIVE_after_the_close_a_tile_that_stopped_at_1420_serves_null():
    o = _out(_wd(datetime(2026, 11, 13, 14, 20, tzinfo=ET)), LATE)
    assert o["vprofile"] is None
    assert o["frames"][2]["stale"] is False and o["frames"][2]["tile"]["bars"]   # out of window: the 1m rule unchanged


def test_NEGATIVE_next_morning_a_tile_that_stopped_at_1100_serves_null():
    assert _out(_wd(datetime(2026, 11, 13, 11, 0, tzinfo=ET)), SAT_3AM)["vprofile"] is None


@pytest.mark.parametrize("stamp", ["MISSING", None, "junk", "", 12345])
def test_NEGATIVE_no_readable_loaded_at_serves_null(stamp):
    wd = _wd(IN_RTH - timedelta(seconds=30))
    if stamp == "MISSING":
        wd.pop("loaded_at")
    else:
        wd["loaded_at"] = stamp
    out = _out(wd)
    assert out["frames"][2]["tile"]["bars"] and out["vprofile"] is None


def test_NEGATIVE_a_tap_with_no_readable_loaded_at_serves_null():
    wd = _wd(IN_RTH - timedelta(seconds=30))
    wd[VP.AT_KEY], wd[VP.TO_KEY] = _utc(IN_RTH - timedelta(seconds=5)), wd[VP.TILE_KEY]["to_et"]
    wd["loaded_at"] = None
    assert _out(wd)["vprofile"] is None


def test_NEGATIVE_served_card_profiles_are_never_stale_anywhere():
    cases = [_out(_wd(IN_RTH - timedelta(seconds=30))),
             _out(_wd(datetime(2026, 11, 13, 20, 4, tzinfo=ET), last1="19:59"), LATE),
             CF.build(SYM, IN_RTH, stores=_stores(_g5_doc(_utc(IN_RTH)), None, fetch=_fetch(Loader())))]
    for o in cases:
        _ok(o["vprofile"])


# ── NEGATIVES [C3] — the age is the stamp's own, never a row flag ────────────────────────────────────────────────────
def test_NEGATIVE_tapped_20s_after_load_then_left_70_minutes_ago_serves_null():
    left = IN_RTH - timedelta(minutes=70)
    wd = _wd(left)
    wd[VP.AT_KEY], wd[VP.TO_KEY] = _utc(left + timedelta(seconds=20)), wd[VP.TILE_KEY]["to_et"]
    assert _out(wd)["vprofile"] is None


def test_NEGATIVE_a_tap_whose_block_was_replaced_uses_loaded_at():
    assert 120 < _thr()                                        # the fresh case below sits inside the threshold
    old = _wd(IN_RTH - timedelta(minutes=70))
    old[VP.AT_KEY], old[VP.TO_KEY] = _utc(IN_RTH - timedelta(seconds=30)), "1999-01-01 00:00"
    assert _out(old)["vprofile"] is None                      # old loaded_at → null even with a fresh tap
    fresh = _wd(IN_RTH - timedelta(seconds=120))
    fresh[VP.AT_KEY], fresh[VP.TO_KEY] = _utc(IN_RTH - timedelta(seconds=30)), "1999-01-01 00:00"
    vp = _out(fresh)["vprofile"]
    _ok(vp)
    assert vp["as_of"] == PL._clock(fresh["loaded_at"], IN_RTH) == "15:28"
    assert vp["as_of"] != PL._clock(fresh[VP.AT_KEY], IN_RTH)


# ── NEGATIVES — fail open, no block, junk ────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("mode", ["raise", "none"])
def test_NEGATIVE_a_failed_or_empty_fetch_serves_null_and_15m_5m_intact(mode):
    g5 = _g5_doc(_utc(IN_RTH))
    out = CF.build(SYM, IN_RTH, stores=_stores(g5, None, fetch=_fetch(Loader(mode))))
    ref = CF.build(SYM, IN_RTH, stores=_stores(g5, None))
    assert out["vprofile"] is None and out == ref
    assert out["frames"][0] == ref["frames"][0] and out["frames"][1] == ref["frames"][1]


def test_NEGATIVE_a_watch_tile_of_another_session_is_never_used():
    wd = _wd(IN_RTH - timedelta(days=1), session="2026-11-12")
    out = _out(wd)                                             # 3-tuple: no fetch
    assert out["frames"][2]["tile"]["bars"] == [] and out["vprofile"] is None
    od = _out(wd, fetch=_fetch(Loader()))
    assert od["frames"][2]["source"]["kind"] == CF.SOURCE_ON_DEMAND
    assert od["vprofile"]["as_of"] == "15:30"                 # the on-demand build's, never the old tile's


def _junk(kind):
    b = json.loads(json.dumps(BLOCK))
    if kind == "nan_row":
        b["rows"][0][2] = float("nan")
    elif kind == "missing_key":
        b.pop("poc")
    elif kind == "too_many_rows":
        b["rows"] = [list(b["rows"][0]) for _ in range(TP.PROFILE_BUCKETS + 1)]
    elif kind == "decreasing":
        b["rows"] = list(reversed(b["rows"]))
    elif kind == "not_a_dict":
        b = "junk"
    elif kind == "absent":
        b = None                                               # no stored key at all
    return b


@pytest.mark.parametrize("kind", ["nan_row", "missing_key", "too_many_rows", "decreasing", "not_a_dict", "absent"])
def test_NEGATIVE_junk_stored_block_serves_null(kind):
    assert len(BLOCK["rows"]) >= 2                             # "decreasing" needs at least two rows
    out = _out(_wd(IN_RTH - timedelta(seconds=30), block=_junk(kind)))
    assert out["state"] == "ok" and out["vprofile"] is None and out["frames"][2]["tile"]["bars"]
    json.dumps(out, allow_nan=False, default=str)


def test_NEGATIVE_no_bars_anywhere_and_short_tuples_serve_null():
    s3 = _stores(_g5_doc(_utc(IN_RTH)), None)
    assert CF.build(SYM, IN_RTH, stores=s3)["vprofile"] is None                     # 3-tuple, empty Watch coll
    assert CF.build(SYM, IN_RTH, stores=s3[:2])["vprofile"] is None                 # 2-tuple, no Watch coll
    none = CF.build(SYM, IN_RTH, stores=_stores(None, None))
    assert none["text"] is not None and none["vprofile"] is None


def test_NEGATIVE_served_raising_gives_null_and_state_ok(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("served down")
    monkeypatch.setattr(VP, "served", boom)
    out = _out(_wd(IN_RTH - timedelta(seconds=30)))
    assert out["state"] == "ok" and out["vprofile"] is None and out["frames"][2]["tile"]["bars"]


def test_NEGATIVE_vp_stamp_raising_keeps_the_frame_and_serves_null(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("stamp down")
    monkeypatch.setattr(PL, "_vp_stamp", boom)
    out = _out(_wd(IN_RTH - timedelta(seconds=30)))
    assert out["state"] == "ok" and out["vprofile"] is None
    assert out["frames"][2]["source"]["kind"] == CF.SOURCE_WATCH and out["frames"][2]["tile"]["bars"]


# ── switches ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _without(o):
    return {k: v for k, v in o.items() if k != "vprofile"}


@pytest.mark.parametrize("path", ["watch", "on_demand"])
def test_NEGATIVE_card_switch_off_key_absent_and_payload_equal_to_the_pre_change_shape(monkeypatch, path):
    wd = _wd(IN_RTH - timedelta(seconds=30)) if path == "watch" else None
    fetch = _fetch(Loader()) if path == "on_demand" else None
    on = _out(wd, fetch=fetch)
    monkeypatch.setattr(CF, "CARD_VPROFILE_ON", False)
    off = _out(wd, fetch=fetch)
    assert "vprofile" in on and on["vprofile"] is not None
    assert "vprofile" not in off and off == _without(on)
    assert json.dumps(off, default=str) == json.dumps(_without(on), default=str)
    assert list(off)[-1] == "levels"


def test_NEGATIVE_projection_carries_the_profile_keys_only_while_on(monkeypatch):
    proj = CF._watch_projection()
    assert {VP.TILE_KEY, VP.AT_KEY, VP.TO_KEY} <= set(proj) and proj["loaded_at"] == 1
    monkeypatch.setattr(CF, "CARD_VPROFILE_ON", False)
    base = CF._watch_projection()
    assert not {VP.TILE_KEY, VP.AT_KEY, VP.TO_KEY} & set(base)
    assert {k: v for k, v in proj.items() if k not in (VP.TILE_KEY, VP.AT_KEY, VP.TO_KEY)} == base
    monkeypatch.setattr(CF, "CARD_VPROFILE_ON", True)
    monkeypatch.setattr(VP, "VPROFILE_ON", False)
    assert CF._watch_projection() == base


def test_NEGATIVE_watch_switch_off_key_absent(monkeypatch):
    monkeypatch.setattr(VP, "VPROFILE_ON", False)
    out = _out(_wd(IN_RTH - timedelta(seconds=30)))
    od = CF.build(SYM, IN_RTH, stores=_stores(_g5_doc(_utc(IN_RTH)), None, fetch=_fetch(Loader())))
    assert "vprofile" not in out and "vprofile" not in od and out["state"] == od["state"] == "ok"


def test_NEGATIVE_error_and_bad_symbol_answers_unchanged(monkeypatch):
    assert CF.build("not a ticker!!", IN_RTH, stores=_stores()) == {"state": "bad_symbol", "reason": CF.BAD_SYMBOL_TEXT}

    def boom(*a, **k):
        raise RuntimeError("session down")
    monkeypatch.setattr(CF.GT, "session_for", boom)
    assert CF.build(SYM, IN_RTH, stores=_stores()) == {"state": "error", "reason": "RuntimeError"}


# ── no extra Mongo call, no extra fetch, no write ────────────────────────────────────────────────────────────────────
class CountColl(SpyColl):
    def __init__(self, docs=()):
        super().__init__(docs)
        self.finds = 0

    def find_one(self, *a, **k):
        self.finds += 1
        return super().find_one(*a, **k)


def test_NEGATIVE_a_gg1_doc_wins_and_the_watch_find_one_is_still_one():
    wd = _wd(IN_RTH - timedelta(seconds=30))
    wt, c = CountColl([wd]), Counting()
    g1 = _g1_doc(_utc(IN_RTH - timedelta(seconds=30)), last1="15:00")
    out = CF.build(SYM, IN_RTH, stores=_stores(_g5_doc(_utc(IN_RTH)), g1, wt=wt, fetch=c))
    assert out["frames"][2]["source"]["kind"] == V.GG1.key and c.calls == 0 and wt.finds == 1
    assert out["vprofile"] == VP.served(wd, as_of=PL._clock(wd["loaded_at"], IN_RTH), stale=False)
    wt2 = CountColl([_wd(IN_RTH - timedelta(seconds=30))])
    CF.build(SYM, IN_RTH, stores=_stores(_g5_doc(_utc(IN_RTH)), None, wt=wt2))
    assert wt2.finds == 1 and wt2.writes == [] and wt.writes == []


def test_NEGATIVE_loader_calls_identical_on_vs_off_and_none_on_the_watch_path(monkeypatch):
    g5 = _g5_doc(_utc(IN_RTH))
    on_ld, off_ld = Loader(), Loader()
    CF.build(SYM, IN_RTH, stores=_stores(g5, None, fetch=_fetch(on_ld)))
    monkeypatch.setattr(CF, "CARD_VPROFILE_ON", False)
    CF.build(SYM, IN_RTH, stores=_stores(g5, None, fetch=_fetch(off_ld)))
    assert on_ld.calls == off_ld.calls and len(on_ld.calls) == 2
    monkeypatch.setattr(CF, "CARD_VPROFILE_ON", True)
    w_ld = Loader()
    out = _out(_wd(IN_RTH - timedelta(seconds=30)), fetch=_fetch(w_ld))
    assert w_ld.calls == [] and out["vprofile"] is not None


def test_NEGATIVE_never_writes(monkeypatch):
    def no_write(*a, **k):
        raise AssertionError("BLD.write must never be called by the card view")
    monkeypatch.setattr(CF.BLD, "write", no_write)
    wt = SpyColl([_wd(IN_RTH - timedelta(seconds=30))])
    CF.build(SYM, IN_RTH, stores=_stores(_g5_doc(_utc(IN_RTH)), None, wt=wt, fetch=_fetch(Loader())))
    wt2 = SpyColl([])
    CF.build(SYM, IN_RTH, stores=_stores(_g5_doc(_utc(IN_RTH)), None, wt=wt2, fetch=_fetch(Loader())))
    assert wt.writes == [] and wt2.writes == [] and wt2.docs == {}


# ── the route ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_route_serves_vprofile_json_clean(monkeypatch):
    real = CF.build
    wd = _wd(IN_RTH - timedelta(seconds=30))
    st = _stores(_g5_doc(_utc(IN_RTH)), None, wt=SpyColl([wd]))
    monkeypatch.setattr(CF, "build", lambda symbol, now=None, **_k: real(symbol, IN_RTH, stores=st))
    app = FastAPI()
    app.include_router(API.router)
    r = TestClient(app).get(f"{CF.API_BASE}/{SYM}")
    assert r.status_code == 200 and "NaN" not in r.text and "_vp" not in r.text
    body = json.loads(r.text)
    assert list(body)[-1] == "vprofile" and body["vprofile"]["rows"] == BLOCK["rows"]
    assert body["vprofile"]["stale"] is False
    out = real(SYM, IN_RTH, stores=st)
    json.dumps(out, allow_nan=False, default=str)
    assert all(math.isfinite(v) for r_ in out["vprofile"]["rows"] for v in r_)


# ── source guards ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_source_holds_no_profile_formula_and_no_new_mongo_call():
    for banned in ("volume_profile", "PROFILE_BUCKETS", "VALUE_AREA_PCT", "VP.compute(", "VP.tile_block(", "STALE_TEXT"):
        assert banned not in SRC, banned
    assert "VP.served(" in SRC and "frame_stale(stamp, _vp_ref(session, now), True, V.GG1)" in SRC
    tree = ast.parse(SRC)
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr in ("find_one", "find", "insert_one", "insert_many", "update_one", "update_many",
                                 "replace_one", "delete_one", "delete_many", "bulk_write", "find_one_and_update")]
    assert calls == ["find_one"]
    assert 'CARD_VPROFILE_ON = True' in SRC and 'VP_OV_KEY = "_vp"' in SRC
    assert not re.search(r"900|300", SRC)


def test_NEGATIVE_no_alert_push_or_gate_module_imports_card_frames():
    pat = re.compile(r"(gajjala\.card_frames|gajjala import card_frames|from \. import card_frames|from \.card_frames)")
    hits = []
    for f in BACKEND.rglob("*.py"):
        rel = f.relative_to(BACKEND).as_posix()
        if rel.split("/")[0] in ("tests", "scripts", ".venv") or "__pycache__" in rel or rel.endswith("card_frames.py"):
            continue
        if pat.search(f.read_text(encoding="utf-8", errors="ignore")):
            hits.append(rel)
    # the route, and (2026-12-26, WIDENED) Common Watch's read-only Gajjala card — no alert / push / gate / pass module
    assert sorted(hits) == ["chart_maps/api.py", "common_watch/adapters/gajjala.py"]
