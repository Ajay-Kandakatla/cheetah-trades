"""📊 Gajjala's Watch — the volume profile: window, stored block, served row key, tile write, payload, probe
(2026-11-29, spec vprofile rev 2 §3.2–§3.4, §4 WP be).

Ajay, verbatim (2026-11-29): "Can you draw me a volume profile with Delta please on our charts in watch list from Previous
day market open to current please? Like the one on Trading view". Then: "Ignore the delta..I have to learn that concept
for now I will stick with Gajjals.. Just do the volume profile" — a row is [lo, hi, volume]; nothing sided is stored or
served (NEGATIVES at the end of the served section: no buy / sell / delta / approximation word or key anywhere, a legacy
stored block serves volume-only).

🔴 Outside Gajjala's playbook. Display only, UNMEASURED. NEGATIVES: the settle rule's mutation proof (C6), a missing
previous session, no bars / zero volume, a tiny sub-$1 range with duplicate edges that must still serve (C7), junk stored
blocks, a raising engine, NaN anywhere, a provider call on the GET, a non-Watch importer, a typed bucket count, the
probe's short count / cache-only seed / pass-window refusal (C4).
"""
from __future__ import annotations

import json
import math
import re
import sys
import types
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from chart_maps.gajjala import bars as B
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import si_poc as SP
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import payload as PL
from chart_maps.gajjala_watch import vprofile as VP
from daytrading import data as dt_data
from orderflow import tape as TP
from scripts import watch_vprofile_probe_2026_11_29 as PROBE
from tests.test_gajjala_store import FakeColl
from tests.test_gajjala_watch_api_2026_11_15 import FRI_IN, RecColl, _db, _doc
from tests.test_gajjala_watch_build_2026_11_15 import NOW as BNOW
from tests.test_gajjala_watch_build_2026_11_15 import S as BS
from tests.test_gajjala_watch_build_2026_11_15 import fixture_raws, watch_frames

ET = ZoneInfo("America/New_York")
BACKEND = Path(__file__).resolve().parents[1]
VP_SRC = (BACKEND / "chart_maps" / "gajjala_watch" / "vprofile.py").read_text(encoding="utf-8")
WED, THU, FRI, MON = date(2026, 11, 25), date(2026, 11, 26), date(2026, 11, 27), date(2026, 11, 30)


def et(d, hh, mm, ss=0):
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=ET)


def utc_naive(dt):
    return pd.Timestamp(dt).tz_convert("UTC").tz_localize(None)


def mins(d, start=(4, 0), end=(20, 0), price=10.0, amp=0.05, volume=1000.0, seed=0.0):
    """Deterministic 1-minute bars [start, end) ET, UTC-naive START index (the minute loader's shape)."""
    t0 = pd.Timestamp(datetime(d.year, d.month, d.day, *start), tz=ET)
    t1 = pd.Timestamp(datetime(d.year, d.month, d.day, *end), tz=ET)
    idx = pd.date_range(t0, t1, freq="1min", inclusive="left")
    rows = []
    for i, ts in enumerate(idx):
        m = ts.hour * 60 + ts.minute
        p = price * (1 + amp * math.sin((i + seed) / 23.0))
        rows.append({"open": p * 0.999, "high": p * 1.002, "low": p * 0.997, "close": p,
                     "volume": float(volume + (i * 37) % 500),
                     "session": "premarket" if m < 570 else ("rth" if m < 960 else "afterhours")})
    return pd.DataFrame(rows, index=idx.tz_convert("UTC").tz_localize(None))


def one(start_utc_naive, o=10.0, h=10.1, lo=9.9, c=10.05, v=100.0):
    return pd.DataFrame([{"open": o, "high": h, "low": lo, "close": c, "volume": v}],
                        index=pd.DatetimeIndex([start_utc_naive]))


def ets(frame):
    return frame.index.tz_localize("UTC").tz_convert(ET)


# ── the window ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_window_monday_reads_friday_from_its_open_and_its_after_hours():
    raw = pd.concat([mins(WED), mins(THU), mins(FRI, end=(17, 0)), mins(MON, end=(10, 0))]).sort_index()
    frame, prev, missing, start = VP.window_of(raw, MON, et(MON, 10, 0, 30))
    assert prev == FRI and missing is False
    assert start == et(FRI, 9, 30)
    e = ets(frame)
    assert e[0] == pd.Timestamp(et(FRI, 9, 30))                     # Fri pre-09:30 excluded, 09:30 inclusive
    assert not ((e.date == THU) | (e.date == WED)).any()             # Thu / Wed bars never used
    assert ((e.date == FRI) & (e.hour == 16) & (e.minute == 30)).any()   # Fri after-hours included
    assert e[-1] == pd.Timestamp(et(MON, 9, 59))


def test_window_the_friday_after_thanksgiving_reads_wednesday():
    raw = pd.concat([mins(WED), mins(FRI, end=(12, 0))]).sort_index()
    frame, prev, missing, start = VP.window_of(raw, FRI, et(FRI, 12, 0, 30))
    assert prev == WED and missing is False and start == et(WED, 9, 30)
    e = ets(frame)
    assert e[0] == pd.Timestamp(et(WED, 9, 30)) and not (e.date == THU).any()


def test_window_DST_the_start_is_1330_utc_in_edt():
    s, p = date(2026, 11, 2), date(2026, 10, 30)
    raw = pd.concat([one(pd.Timestamp("2026-10-30 13:29")), one(pd.Timestamp("2026-10-30 13:30")),
                     one(pd.Timestamp("2026-10-30 14:29")), one(pd.Timestamp("2026-11-02 14:31"))])
    frame, prev, _m, start = VP.window_of(raw, s, et(s, 10, 0))
    assert prev == p
    assert utc_naive(start) == pd.Timestamp("2026-10-30 13:30")       # 09:30 EDT, not 14:30
    assert pd.Timestamp("2026-10-30 13:29") not in frame.index
    assert pd.Timestamp("2026-10-30 13:30") in frame.index


def test_window_closed_minutes_only_by_BAR_SETTLE_SEC():
    now = et(MON, 10, 0, 20)
    n = utc_naive(now)
    young = n - pd.Timedelta(seconds=60 + GC.BAR_SETTLE_SEC - 10)    # closed BAR_SETTLE_SEC − 10 s ago
    settled = n - pd.Timedelta(seconds=60 + GC.BAR_SETTLE_SEC)       # closed exactly BAR_SETTLE_SEC ago
    base = mins(FRI, end=(16, 0))
    f1, *_ = VP.window_of(pd.concat([base, one(young)]), MON, now)
    f2, *_ = VP.window_of(pd.concat([base, one(settled)]), MON, now)
    assert young not in f1.index
    assert settled in f2.index


def test_NEGATIVE_mutation_without_the_settle_term_the_young_bar_would_count(monkeypatch):
    now = et(MON, 10, 0, 20)
    n = utc_naive(now)
    young = n - pd.Timedelta(seconds=60 + GC.BAR_SETTLE_SEC - 10)
    raw = pd.concat([mins(FRI, end=(16, 0)), one(young)])
    monkeypatch.setattr(GC, "BAR_SETTLE_SEC", 0)                     # read at CALL time — never copied at import
    f, *_ = VP.window_of(raw, MON, now)
    assert young in f.index


def test_NEGATIVE_prev_missing_is_today_only_and_said_in_the_title():
    raw = mins(MON, end=(10, 0))
    blk = VP.compute(raw, MON, et(MON, 10, 0, 30))
    assert blk["prev_missing"] is True and blk["prev_session"] == FRI.isoformat()
    assert blk["from_et"] == "2026-11-30 04:00"
    sv = VP.served({"vprofile": blk}, as_of="10:00", stale=False)
    assert VP.PREV_MISSING_TEXT.format(prev=FRI.isoformat()) in sv["title"]


def test_premarket_only_today_is_included_and_to_et_is_the_last_start_plus_one_minute():
    raw = pd.concat([mins(FRI, end=(17, 0)), mins(MON, end=(8, 0))])
    blk = VP.compute(raw, MON, et(MON, 8, 0, 30))
    assert blk["to_et"] == "2026-11-30 08:00" and blk["from_et"] == "2026-11-27 09:30"
    assert blk["prev_missing"] is False


def test_NEGATIVE_no_bars_in_window_or_zero_volume_is_None_and_flat_is_one_row():
    assert VP.compute(None, MON, et(MON, 10, 0)) is None
    assert VP.compute(mins(WED), MON, et(MON, 10, 0)) is None          # all before Fri 09:30
    zero = mins(MON, end=(9, 0))
    zero["volume"] = 0.0
    assert VP.compute(zero, MON, et(MON, 10, 0)) is None
    flat = mins(MON, end=(9, 0), amp=0.0)
    flat[["open", "high", "low", "close"]] = 5.0
    blk = VP.compute(flat, MON, et(MON, 10, 0))
    assert len(blk["rows"]) == 1 and blk["poc_i"] == blk["val_i"] == blk["vah_i"] == 0


def test_sub_dollar_edges_keep_the_tick_and_px_dp_follows_the_price_split():
    raw = mins(MON, end=(9, 0), price=0.1232, amp=0.257)               # ≈ 0.0915 – 0.1549
    blk = VP.compute(raw, MON, et(MON, 10, 0))
    assert blk["px_dp"] == SP.PX_DP and blk["lo"] < SP.PRICE_SPLIT
    edges = [r[0] for r in blk["rows"]]
    assert len(set(edges)) == len(edges) == TP.PROFILE_BUCKETS
    assert all(round(x, SP.PX_DP) == x for r in blk["rows"] for x in r[:2])
    five = VP.compute(mins(MON, end=(9, 0), price=5.0), MON, et(MON, 10, 0))
    assert five["px_dp"] == 2


def test_NEGATIVE_a_tiny_sub_dollar_range_with_duplicate_edges_is_stored_and_served():
    raw = mins(MON, end=(9, 0), price=0.0955, amp=0.0)
    raw["low"] = 0.0950
    raw["high"] = 0.0960
    blk = VP.compute(raw, MON, et(MON, 10, 0))
    assert blk is not None
    edges = [r[0] for r in blk["rows"]]
    assert len(set(edges)) < len(edges)                                # duplicate neighbouring edges
    assert all(blk["rows"][i][0] >= blk["rows"][i - 1][0] and blk["rows"][i][1] >= blk["rows"][i - 1][1]
               for i in range(1, len(blk["rows"])))
    assert abs(sum(r[2] for r in blk["rows"]) - raw["volume"].sum()) <= len(blk["rows"])
    sv = VP.served({"vprofile": blk}, as_of=None, stale=False)
    assert sv is not None and sv["rows"] == blk["rows"]


def test_NEGATIVE_nan_and_inf_bars_are_dropped_and_nothing_non_finite_is_stored_or_served():
    raw = mins(MON, end=(9, 0))
    clean = VP.compute(raw, MON, et(MON, 10, 0))
    dirty = raw.copy()
    dirty.iloc[3, dirty.columns.get_loc("close")] = np.nan
    dirty.iloc[5, dirty.columns.get_loc("volume")] = np.inf
    dirty.iloc[7, dirty.columns.get_loc("high")] = -np.inf
    blk = VP.compute(dirty, MON, et(MON, 10, 0))
    assert blk is not None and blk["bars"] == clean["bars"] - 3
    json.dumps(blk, allow_nan=False)
    json.dumps(VP.served({"vprofile": blk}, as_of="10:00", stale=True), allow_nan=False)


def test_the_stored_block_keys_order_and_types():
    blk = VP.compute(mins(FRI, end=(17, 0)), MON, et(MON, 4, 30))
    assert tuple(blk) == VP.STORED_KEYS
    assert blk["method"] == VP.METHOD and blk["prev_missing"] is False
    assert all(len(r) == VP.ROW_LEN and isinstance(r[2], int) for r in blk["rows"])
    assert not {"buy", "sell", "delta"} & set(blk)
    json.dumps(blk, allow_nan=False)


# ── served ────────────────────────────────────────────────────────────────────────────────────────────────────────
def good():
    return VP.compute(mins(FRI, end=(17, 0)), MON, et(MON, 4, 30))


def _junk():
    out = []

    def mut(f):
        b = good()
        f(b)
        out.append({"vprofile": b})
    out.append({"vprofile": "nope"})
    out.append({"vprofile": None})
    out.append(None)
    out.append({})
    mut(lambda b: b.pop("poc"))
    mut(lambda b: b["rows"].__setitem__(0, b["rows"][0][:2]))
    mut(lambda b: b["rows"].__setitem__(0, b["rows"][0] + [1, 1]))      # five numbers
    mut(lambda b: b["rows"][2].__setitem__(1, float("nan")))
    mut(lambda b: b["rows"][2].__setitem__(0, b["rows"][2][1] + 1))      # lo > hi
    mut(lambda b: b["rows"][2].__setitem__(2, -1))                       # negative volume
    mut(lambda b: b.__setitem__("vah_i", len(b["rows"])))                # index out of range
    mut(lambda b: b.__setitem__("poc_i", -1))
    mut(lambda b: b.__setitem__("px_dp", 3))
    mut(lambda b: b["rows"][3].__setitem__(0, b["rows"][2][0] - 0.01))   # a row's lo below the previous row's lo (C7)
    mut(lambda b: b.__setitem__("rows", []))
    mut(lambda b: b.__setitem__("rows", b["rows"] * 2))                  # more than PROFILE_BUCKETS rows
    mut(lambda b: b.__setitem__("poc", float("inf")))
    mut(lambda b: b.__setitem__("bars", True))
    mut(lambda b: b.pop("bars"))
    return out


@pytest.mark.parametrize("doc", _junk())
def test_NEGATIVE_served_junk_is_None(doc):
    assert VP.served(doc, as_of="10:00", stale=False) is None


def test_served_duplicate_edges_are_served_not_None():
    b = good()
    b["rows"][3][0] = b["rows"][2][0]                                   # equal neighbours (C7)
    b["rows"][3][1] = max(b["rows"][3][1], b["rows"][2][1])
    assert VP.served({"vprofile": b}, as_of=None, stale=False) is not None


def test_served_valid_keys_total_volume_and_words():
    b = good()
    sv = VP.served({"vprofile": b}, as_of="2026-11-27 17:00", stale=False)
    assert tuple(sv) == VP.SERVED_KEYS
    assert sv["rows"] == b["rows"] and all(len(r) == VP.ROW_LEN for r in sv["rows"])
    assert VP.AS_OF_TEXT.format(as_of="2026-11-27 17:00") in sv["title"]
    assert VP.METHOD_TEXT in sv["title"] and VP.UNMEASURED_TEXT in sv["title"]
    assert sv["title"].split("\n")[0].startswith("📊 Volume profile 2026-11-27 09:30 → ")
    assert f"· {sum(r[2] for r in b['rows']):,} shares ·" in sv["title"]
    assert sv["row_text"] == VP.ROW_TEXT and sv["off_text"] == VP.OFF_TEXT and sv["off_text"] is not VP.OFF_TEXT
    assert sv["poc_text"] == VP.POC_TEXT.format(poc=f"{b['poc']:.2f}", val=f"{b['val']:.2f}", vah=f"{b['vah']:.2f}",
                                                pct=int(TP.VALUE_AREA_PCT * 100))
    st = VP.served({"vprofile": b}, as_of="16:59", stale=True)
    assert VP.STALE_TEXT.format(as_of="16:59") in st["title"] and "As of" not in st["title"] and st["stale"] is True
    none = VP.served({"vprofile": b}, as_of=None, stale=False)
    assert "As of" not in none["title"] and VP.METHOD_TEXT in none["title"] and VP.UNMEASURED_TEXT in none["title"]


SIDED = re.compile(r"\b(delta|buy(s|ing|ers?)?|sell(s|ing|ers?)?|approximation|order-flow)\b", re.I)


def _served_strings(sv):
    return [VP.rules_line(), sv["title"], sv["row_text"], sv["poc_text"], *sv["off_text"].values()]


def test_NEGATIVE_no_buy_sell_delta_word_in_any_served_text_or_constant():
    for stale, as_of in ((False, "10:00"), (True, "10:00"), (False, None)):
        prev_missing = VP.compute(mins(MON, end=(10, 0)), MON, et(MON, 10, 0, 30))
        for blk in (good(), prev_missing):
            for s in _served_strings(VP.served({"vprofile": blk}, as_of=as_of, stale=stale)):
                assert not SIDED.search(s), s
    consts = [v for k, v in vars(VP).items() if k.isupper() and isinstance(v, str)]
    consts += [x for v in vars(VP).values() if isinstance(v, dict) for x in v.values() if isinstance(x, str)]
    for s in consts:
        assert not SIDED.search(s), s


def test_NEGATIVE_the_module_code_names_no_side_only_the_engine_function():
    code = _py_code(VP_SRC).replace("volume_profile_delta", "")
    assert not SIDED.search(code), SIDED.search(code)


def test_NEGATIVE_no_sided_key_stored_or_served():
    for k in ("buy", "sell", "delta"):
        assert k not in VP.STORED_KEYS and k not in VP.SERVED_KEYS
    sv = VP.served({"vprofile": good()}, as_of="10:00", stale=False)
    assert not {"buy", "sell", "delta"} & set(sv)


def legacy_block(b=None):
    """A block stored before 2026-11-29's change: rows [lo, hi, part, part] + buy / sell totals + the old method."""
    b = good() if b is None else json.loads(json.dumps(b))
    rows = []
    for lo, hi, v in b["rows"]:
        rows.append([lo, hi, v // 3, v - v // 3])
    b["rows"] = rows
    b["buy"] = sum(r[2] for r in rows)
    b["sell"] = sum(r[3] for r in rows)
    b["method"] = "bar_direction_1m"
    return b


def test_a_legacy_stored_block_serves_volume_only_with_the_parts_summed():
    new = good()
    old = legacy_block()
    sv = VP.served({"vprofile": old}, as_of="10:00", stale=True)
    assert sv is not None and tuple(sv) == VP.SERVED_KEYS
    assert sv["rows"] == new["rows"]                                    # the two parts added back == the new row
    assert all(len(r) == VP.ROW_LEN for r in sv["rows"])
    assert not {"buy", "sell", "delta"} & set(sv)
    for s in _served_strings(sv):
        assert not SIDED.search(s), s
    assert sv["title"] == VP.served({"vprofile": new}, as_of="10:00", stale=True)["title"]


def test_NEGATIVE_a_legacy_block_with_a_negative_part_is_junk():
    old = legacy_block()
    old["rows"][3][3] = -1
    assert VP.served({"vprofile": old}, as_of=None, stale=False) is None


# ── the tile write ────────────────────────────────────────────────────────────────────────────────────────────────
OLD_LOADED = {"symbol", "session", "at", "loaded_at", "status", "frames", "seen_bar_t"}


def test_tile_update_loaded_sets_the_block():
    fr = watch_frames()
    _f, upd = BLD.tile_update("OMH", fr, BS, BNOW, "loaded")
    s = upd["$set"]
    assert set(s) == OLD_LOADED | {VP.TILE_KEY}
    assert s[VP.TILE_KEY] == VP.tile_block(fr, BS, BNOW) and s[VP.TILE_KEY] is not None
    assert tuple(s[VP.TILE_KEY]) == VP.STORED_KEYS


def test_NEGATIVE_tile_update_switch_off_is_the_old_key_set(monkeypatch):
    monkeypatch.setattr(VP, "VPROFILE_ON", False)
    _f, upd = BLD.tile_update("OMH", watch_frames(), BS, BNOW, "loaded")
    assert set(upd["$set"]) == OLD_LOADED


@pytest.mark.parametrize("status", ["failed", "no_prints", "over_budget"])
def test_NEGATIVE_a_bad_read_never_touches_the_block(status):
    _f, upd = BLD.tile_update("OMH", watch_frames(), BS, BNOW, status)
    assert VP.TILE_KEY not in upd["$set"]
    _f, upd = BLD.tile_update("OMH", None, BS, BNOW, status)
    assert VP.TILE_KEY not in upd["$set"]


def test_NEGATIVE_a_raising_engine_is_fenced_and_the_frames_are_still_written(monkeypatch):
    def boom(*a, **k):
        raise ZeroDivisionError("boom")
    monkeypatch.setattr(TP, "volume_profile_delta", boom)
    _f, upd = BLD.tile_update("OMH", watch_frames(), BS, BNOW, "loaded")
    assert upd["$set"][VP.TILE_KEY] is None
    assert list(upd["$set"]["frames"]) == [tf for tf, _r in C.FRAMES]


# ── the payload ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def pl_stubs(monkeypatch):
    monkeypatch.setitem(sys.modules, "chart_maps.gajjala_watch.cross_alerts",
                        types.SimpleNamespace(rules_line=lambda: "STUB-PUSH"))
    monkeypatch.setitem(sys.modules, "chart_maps.gajjala_watch.auto",
                        types.SimpleNamespace(read_doc=lambda cs: {}, rules_line=lambda: "STUB-AUTO",
                                              dismiss=lambda symbol, by=None: {"state": "absent"}))
    monkeypatch.setitem(sys.modules, C.LEVELS_MODULE,
                        types.SimpleNamespace(section=lambda *a, **k: {}, legend=lambda: [],
                                              rules_line=lambda: "STUB-ZONES"))


def _stored_block():
    p, t = fixture_raws()
    return VP.compute(pd.concat([p, t]).sort_index(), BS, BNOW)


def _pdb(block=None, status="loaded"):
    db = _db(["OMH", "NVDA"])
    d = _doc("OMH", status=status)
    if block is not None:
        d[VP.TILE_KEY] = block
    db[C.COLL_TILES].docs["OMH"] = d
    return db


def test_payload_serves_the_stored_block_and_a_pending_row_is_None(pl_stubs):
    blk = _stored_block()
    db = _pdb(blk)
    out = PL.build(FRI_IN, db=db)
    rows = {r["symbol"]: r for r in out["rows"]}
    want = VP.served(db[C.COLL_TILES].docs["OMH"], as_of="10:30", stale=False)
    assert rows["OMH"][VP.TILE_KEY] == want and want is not None
    assert rows["NVDA"]["state"] == "pending" and rows["NVDA"][VP.TILE_KEY] is None
    assert out["info"]["vprofile_text"] == VP.rules_line()
    assert not {"buy", "sell", "delta"} & set(rows["OMH"][VP.TILE_KEY])
    assert not SIDED.search(json.dumps(rows["OMH"][VP.TILE_KEY], ensure_ascii=False))
    assert not SIDED.search(out["info"]["vprofile_text"])
    stale = {r["symbol"]: r for r in PL.build(FRI_IN, db=_pdb(blk, status="failed"))["rows"]}["OMH"]
    assert stale["stale"] is True and stale[VP.TILE_KEY]["stale"] is True
    assert VP.STALE_TEXT.format(as_of="10:30") in stale[VP.TILE_KEY]["title"]


def test_payload_a_legacy_stored_block_is_served_volume_only(pl_stubs):
    blk = _stored_block()
    new = {r["symbol"]: r for r in PL.build(FRI_IN, db=_pdb(blk))["rows"]}["OMH"][VP.TILE_KEY]
    old = {r["symbol"]: r for r in PL.build(FRI_IN, db=_pdb(legacy_block(blk)))["rows"]}["OMH"][VP.TILE_KEY]
    assert old is not None and old == new
    assert not {"buy", "sell", "delta"} & set(old)


def test_NEGATIVE_payload_switch_off_serves_no_key_and_no_info_text(pl_stubs, monkeypatch):
    monkeypatch.setattr(VP, "VPROFILE_ON", False)
    out = PL.build(FRI_IN, db=_pdb(_stored_block()))
    assert all(VP.TILE_KEY not in r for r in out["rows"])
    assert out["info"]["vprofile_text"] is None


def test_NEGATIVE_the_GET_makes_no_provider_call(pl_stubs, monkeypatch):
    calls = []

    def trap(*a, **k):
        calls.append(a)
        raise AssertionError("provider call on the board GET")
    monkeypatch.setattr(dt_data, "_fetch_massive_minute", trap)
    monkeypatch.setattr(dt_data, "_http_get", trap)
    out = PL.build(FRI_IN, db=_pdb(_stored_block()))
    assert out["state"] == "ok" and calls == []


def test_NEGATIVE_a_stored_NaN_block_serves_None_and_the_body_is_NaN_free(pl_stubs, monkeypatch):
    from chart_maps.gajjala_watch import api as API
    blk = _stored_block()
    blk["rows"][4][2] = float("nan")
    db = _pdb(blk)
    out = PL.build(FRI_IN, db=db)
    assert {r["symbol"]: r for r in out["rows"]}["OMH"][VP.TILE_KEY] is None
    json.dumps(out, allow_nan=False, default=str)
    monkeypatch.setattr(CO, "_db", lambda: db)
    raw, gz = API._body(FRI_IN, None)
    assert b"NaN" not in raw and b'"vprofile_text"' in raw


def test_rules_line_follows_the_constants(monkeypatch):
    assert f"in {TP.PROFILE_BUCKETS} rows" in VP.rules_line()
    assert f"{int(TP.VALUE_AREA_PCT * 100)}% value area" in VP.rules_line()
    assert f"session's {dt_data.ET_RTH_OPEN.strftime('%H:%M')} ET open" in VP.rules_line()
    monkeypatch.setattr(TP, "PROFILE_BUCKETS", 17)
    monkeypatch.setattr(TP, "VALUE_AREA_PCT", 0.55)
    line = VP.rules_line()
    assert "in 17 rows" in line and "55% value area" in line
    assert line.endswith(VP.PLAYBOOK_TEXT) and VP.METHOD_TEXT in line and VP.UNMEASURED_TEXT in line


# ── guards ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_display_only_only_build_and_payload_import_it():
    hits = []
    pat = re.compile(r"(import\s+vprofile|gajjala_watch\.vprofile|gajjala_watch import vprofile|from \. import vprofile)")
    for f in BACKEND.rglob("*.py"):
        rel = f.relative_to(BACKEND).as_posix()
        if rel.split("/")[0] in ("tests", "scripts", ".venv") or "__pycache__" in rel or rel.endswith("vprofile.py"):
            continue
        if pat.search(f.read_text(encoding="utf-8", errors="ignore")):
            hits.append(rel)
    assert sorted(hits) == ["chart_maps/gajjala_watch/build.py", "chart_maps/gajjala_watch/payload.py"]


def _py_code(s):
    s = re.sub(r'"""[\s\S]*?"""', "", s)
    return "\n".join(re.sub(r"#.*$", "", ln) for ln in s.split("\n"))


def test_one_engine_guard_on_the_module_source():
    assert VP_SRC.count("volume_profile_delta(") == 1
    assert "volume_profile(" not in VP_SRC
    code = _py_code(VP_SRC)
    assert code.count("volume_profile_delta(") == 1
    assert not re.search(r"PROFILE_BUCKETS\s*=|VALUE_AREA_PCT\s*=", code)
    assert not re.search(r"(?<![\w.])(40|0\.70?)(?![\w.])", code)
    for w in ("UNMEASURED", "🔴 Outside Gajjala's playbook."):
        assert w in VP_SRC


def test_NEGATIVE_no_served_word_says_bounce_or_edge():
    sv = VP.served({"vprofile": good()}, as_of="10:00", stale=True)
    strings = [VP.rules_line(), sv["title"], sv["row_text"], sv["poc_text"], *sv["off_text"].values()]
    strings += [v for k, v in vars(VP).items() if k.isupper() and isinstance(v, str)]
    strings += [x for v in vars(VP).values() if isinstance(v, dict) for x in v.values() if isinstance(x, str)]
    for s in strings:
        assert not re.search(r"bounc", s, re.I), s
        assert not re.search(r"\bedges?\b", s, re.I), s


# ── the probe (C4) ────────────────────────────────────────────────────────────────────────────────────────────────
def test_probe_pairs_for_real_substitute_missing():
    have = {("REAL", WED), ("REAL", FRI), ("SUB", date(2026, 11, 24)), ("SUB", WED)}

    def get_day(sym, d):
        return (sym, d) in have
    got = PROBE.pairs_for(["REAL", "SUB", "NONE"], FRI, get_day)
    assert got["REAL"] == ("real", WED, FRI)
    assert got["SUB"] == ("substitute", date(2026, 11, 24), WED)
    assert got["NONE"] == ("missing", None, None)


SUN = et(date(2026, 11, 29), 12, 0)


def _probe_db(names, session="2026-11-27", other=()):
    docs = [{"_id": s, "symbol": s, "session": session, "status": "loaded"} for s in names]
    docs += [{"_id": s, "symbol": s, "session": "2026-11-20", "status": "loaded"} for s in other]
    return {C.COLL_LIST: RecColl([]), C.COLL_TILES: WriteLog(docs), C.COLL_ALERTS: RecColl(),
            C.COLL_STATE: RecColl()}


class WriteLog(FakeColl):
    def __init__(self, docs=None):
        super().__init__(docs)
        self.calls = []

    def update_one(self, q, upd, upsert=False):
        self.calls.append((q, upd, upsert))
        return super().update_one(q, upd, upsert)


def test_NEGATIVE_probe_measure_exits_2_with_no_result_when_a_name_has_nothing_cached(capsys):
    db = _probe_db(["AAA", "BBB"])

    def get_day(sym, d):
        return sym == "AAA"
    code = PROBE.measure(db, SUN, get_day=get_day, load_day=lambda *a, **k: None)
    txt = capsys.readouterr().out
    assert code == PROBE.EXIT_SHORT == 2
    assert "n_board 2" in txt and "n_real 1" in txt and "n_missing 1" in txt
    assert "compute ms" not in txt and "payload.build" not in txt and "bytes" not in txt
    assert db[C.COLL_TILES].calls == []


def test_probe_frames_are_the_watch_frames_path():
    p, t = fixture_raws()

    def load(sym, day, force=False, **kw):
        return t if day == BS else p
    fr = PROBE.frames_of(["OMH"], BS, BNOW, load)["OMH"]
    ref = B.build_frames("OMH", BS, BNOW, p, t, rules=C.FRAMES)
    pd.testing.assert_frame_equal(fr.raw, ref.raw)


def _cache(monkeypatch, have):
    """dt_data's day cache faked: {(SYM, date): frame}."""
    def get(sym, day):
        return have.get((sym, day))
    monkeypatch.setattr(dt_data, "_mongo_get_day", get)

    def no_fetch(*a, **k):
        raise AssertionError("cache-only seed called the provider")
    monkeypatch.setattr(dt_data, "_fetch_massive_minute", no_fetch)


def test_NEGATIVE_probe_seed_cache_only_skips_a_name_without_its_session_day(monkeypatch, capsys):
    _cache(monkeypatch, {("AAA", WED): mins(WED), ("AAA", FRI): mins(FRI, end=(17, 0)), ("BBB", WED): mins(WED)})
    db = _probe_db(["AAA", "BBB"], other=["OLD"])
    assert PROBE.main(["--seed", "--cache-only"], db=db, now=SUN) == 0
    calls = db[C.COLL_TILES].calls
    assert [q["_id"] for q, _u, _x in calls] == ["AAA"]                  # BBB skipped, OLD (another session) untouched
    for q, upd, upsert in calls:
        assert set(upd) == {"$set"} and set(upd["$set"]) == {VP.TILE_KEY}
        assert upd["$set"][VP.TILE_KEY] is not None and upsert is False and q["session"] == "2026-11-27"
    assert db[C.COLL_TILES].docs["AAA"][VP.TILE_KEY]["prev_session"] == WED.isoformat()
    assert VP.TILE_KEY not in db[C.COLL_TILES].docs["BBB"]
    assert "seeded 1" in capsys.readouterr().out


def test_NEGATIVE_probe_seed_refuses_inside_the_pass_window(monkeypatch, capsys):
    _cache(monkeypatch, {})
    db = _probe_db(["AAA"], session="2026-11-27")
    assert PROBE.main(["--seed", "--cache-only"], db=db, now=et(FRI, 10, 0)) == PROBE.EXIT_REFUSED
    assert db[C.COLL_TILES].calls == [] and "REFUSED" in capsys.readouterr().out


def test_NEGATIVE_probe_seed_refuses_while_the_switch_is_off(monkeypatch):
    _cache(monkeypatch, {})
    monkeypatch.setattr(VP, "VPROFILE_ON", False)
    db = _probe_db(["AAA"])
    assert PROBE.main(["--seed", "--cache-only"], db=db, now=SUN) == PROBE.EXIT_REFUSED
    assert db[C.COLL_TILES].calls == []


def test_probe_read_only_wrapper_refuses_every_write_and_injects_blocks():
    coll = FakeColl([{"_id": "AAA"}])
    ro = PROBE.ReadOnlyColl(coll, {"AAA": {"x": 1}})
    assert list(ro.find({}))[0][VP.TILE_KEY] == {"x": 1}
    for name in ("update_one", "insert_one", "replace_one", "delete_one"):
        with pytest.raises(RuntimeError):
            getattr(ro, name)({"_id": "AAA"}, {})
    assert coll.writes == 0
