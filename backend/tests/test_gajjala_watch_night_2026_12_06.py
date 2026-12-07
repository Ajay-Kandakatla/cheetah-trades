"""🌙 Gajjala's Watch — the overnight strip: the READ and the MERGE (spec overnight_fix rev 2 §3.3 / §4.2, 2026-12-06).

Ajay 2026-12-06, verbatim: "Over night trading is enabled in US from tonight.. So Massive must be providing current date
too for us.." · "I am talking about Gajjala's watch list" · "fix those bugs..".

Pins: the window is the ONE overnight clock; `night_opens_sec` rounds UP and never reads 0 [C1]; ONE Massive call per
name, never the day cache; the status matrix with night rows FIRST and the scale word always stored [C2]; `at` = the last
GOOD read, `tried_at` every attempt, a failed attempt keeps the last good bars [C3]; the merge geometry per frame and
every refusal; the wording is built from the constants and claims display-only for "these drawn bars" only [C4, C5].
No network, no Mongo: every fetch is an injected fake, every collection a FakeColl.
"""
from __future__ import annotations

import copy
import json
import math
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from chart_maps.gajjala import bars as B
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import night as N
from chart_maps.gajjala_watch import payload as PL
from daytrading import data as DT
from overnight import session as OS
from tests.test_gajjala_store import FakeColl

ET = ZoneInfo("America/New_York")
THU, FRI = date(2026, 12, 3), date(2026, 12, 4)
SUN, MON, TUE = date(2026, 12, 6), date(2026, 12, 7), date(2026, 12, 8)
HALF, HALF_PREV, HALF_SUN = date(2026, 11, 27), date(2026, 11, 25), date(2026, 11, 29)


def at(d, hh, mm, ss=0):
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=ET)


NIGHT = at(SUN, 22, 30, 40)                                      # Sun night, the session to Mon is open
FRI_ISO = FRI.isoformat()


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ── fixtures: a stored tile (THE engines), the loader's DataFrame, a fake fetch ─────────────────────────────────────
def _day(d, start=(4, 0), end=(20, 0), price=None):
    t0 = pd.Timestamp(datetime(d.year, d.month, d.day, *start), tz=ET)
    t1 = pd.Timestamp(datetime(d.year, d.month, d.day, *end), tz=ET)
    idx = pd.date_range(t0, t1, freq="1min", inclusive="left")
    rows = []
    for i, ts in enumerate(idx):
        p = price(i) if price is not None else round(10.0 + 0.5 * math.sin(i / 37.0), 4)
        rows.append({"open": p, "high": round(p * 1.002, 4), "low": round(p * 0.998, 4), "close": p,
                     "volume": float(1000 + (i * 37) % 900)})
    df = pd.DataFrame(rows, index=idx.tz_convert("UTC").tz_localize(None))
    df["session"] = [DT._classify_session(ts) for ts in df.index]
    return df


def tile_doc(sym="JEM", session=FRI, prev=THU, price=None, end=(20, 0)):
    """A tile doc as the minute loop stores it: THE engines over synthetic minutes, stored at the 20:01 pass."""
    now = at(session, end[0], end[1] + 1, 30)
    fr = B.build_frames(sym, session, now, _day(prev, price=price), _day(session, end=end, price=price),
                        rules=C.FRAMES)
    _f, upd = BLD.tile_update(sym, fr, session, now, "loaded")
    return {"_id": sym, **upd["$set"]}


def massive(rows):
    """The loader's shape: naive-UTC START index, o/h/l/c/v + the classifier's session tag. rows = [(et, close, vol)]."""
    idx = pd.DatetimeIndex([pd.Timestamp(t).tz_convert("UTC").tz_localize(None) for t, _c, _v in rows])
    df = pd.DataFrame({"open": [c for _t, c, _v in rows], "high": [round(c * 1.01, 4) for _t, c, _v in rows],
                       "low": [round(c * 0.99, 4) for _t, c, _v in rows], "close": [c for _t, c, _v in rows],
                       "volume": [float(v) for _t, _c, v in rows]}, index=idx)
    df["session"] = [DT._classify_session(ts) for ts in df.index]
    return df


def night_minutes(t0, t1, price=1.8, vol=100):
    out, t, i = [], t0, 0
    while t < t1:
        out.append((t, round(price + 0.01 * (i % 7), 4), vol))
        t += timedelta(minutes=1)
        i += 1
    return out


class Fetch:
    """A recording fake of `_fetch_massive_minute(symbol, from, to, cb)`."""

    def __init__(self, by=None, fail=(), raise_=()):
        self.by, self.fail, self.raise_ = dict(by or {}), set(fail), set(raise_)
        self.calls: list = []

    def __call__(self, sym, a, b, cb=None):
        self.calls.append((sym, a, b, cb))
        if sym in self.raise_:
            raise RuntimeError("boom")
        if sym in self.fail:
            DT._LAST_FETCH.failed = True
            return None
        df = self.by.get(sym)
        return None if df is None else df.copy()


def anchor_row(td, close=None):
    a = N.anchor(td)
    return (a["start"], a["c"] if close is None else close, 500)


def ok_fetch(td, t0=None, t1=None, price=1.8, close=None):
    t0 = t0 or at(SUN, 21, 0)
    t1 = t1 or at(SUN, 22, 29)
    return massive([anchor_row(td, close)] + night_minutes(t0, t1, price))


def fake_db(tiles=(), night=(), state=None):
    db = {C.COLL_LIST: FakeColl([{"_id": C.LIST_DOC_ID, "symbols": [t["_id"] for t in tiles]}]),
          C.COLL_TILES: FakeColl(list(tiles)), C.COLL_ALERTS: FakeColl(), C.COLL_STATE: FakeColl(),
          N.COLL_NIGHT: FakeColl(list(night) + ([state] if state else []))}
    return db


def win_at(now=NIGHT):
    w = N.window(now)
    assert w is not None
    return w


def served_row(td, session_iso=FRI_ISO, now=NIGHT):
    return PL.row(td["_id"], copy.deepcopy(td), session=session_iso, is_today=False, in_window=False, now=now,
                  claims=[])


def tview(session_iso=FRI_ISO):
    return {"session": session_iso}


# ── the window [C1] ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now", [at(SUN, 20, 0), at(MON, 3, 59), at(MON, 4, 0), at(FRI, 21, 0), at(date(2026, 12, 5), 12, 0),
                                 at(date(2026, 12, 24), 21, 0)])
def test_window_is_the_one_overnight_clock(now):
    s = OS.session_for(now)
    w = N.window(now)
    if s["open"]:
        assert w == {k: s[k] for k in ("trade_date", "base_date", "opens_at", "closes_at")}
    else:
        assert w is None
    assert (w is not None) == (now in (at(SUN, 20, 0), at(MON, 3, 59)))


def test_opens_sec_rounds_up_to_the_next_open_and_never_reads_zero():
    assert N.opens_sec(at(SUN, 19, 30)) == 1800
    assert N.opens_sec(at(FRI, 20, 6)) == int((at(SUN, 20, 0) - at(FRI, 20, 6)).total_seconds())
    assert N.opens_sec(at(date(2026, 12, 5), 12, 0)) == int((at(SUN, 20, 0) - at(date(2026, 12, 5), 12, 0))
                                                            .total_seconds())
    mlk_sun, mlk = date(2027, 1, 17), date(2027, 1, 18)                       # Monday 2027-01-18 is a holiday
    assert N.opens_sec(at(mlk_sun, 12, 0)) == int((at(mlk, 20, 0) - at(mlk_sun, 12, 0)).total_seconds())
    assert N.opens_sec(at(SUN, 19, 59, 59) + timedelta(microseconds=400_000)) == 1           # 0.6 s → 1, never 0
    assert N.opens_sec(at(SUN, 19, 59, 59) + timedelta(microseconds=999_999)) == 1
    assert N.opens_sec(at(SUN, 20, 0)) is None and N.opens_sec(NIGHT) is None


# ── the anchor and the ONE fetch ─────────────────────────────────────────────────────────────────────────────────
def test_anchor_is_the_last_one_minute_bar_and_its_start():
    td = tile_doc()
    a = N.anchor(td)
    last = td["frames"]["1m"]["bars"][-1]
    assert a["t"] == last["t"] == f"{FRI_ISO} 20:00" and a["c"] == last["c"]
    assert a["start"] == at(FRI, 19, 59)
    assert N.anchor({"frames": {}}) is None and N.anchor({"frames": {"1m": {"bars": []}}}) is None
    assert N.anchor(None) is None


def test_fetch_is_ONE_massive_call_per_name_with_epoch_ms_and_never_the_day_cache(monkeypatch):
    monkeypatch.setattr(DT, "_mongo_put_day", lambda *a, **k: (_ for _ in ()).throw(AssertionError("day cache")))
    monkeypatch.setattr(DT, "load_intraday", lambda *a, **k: (_ for _ in ()).throw(AssertionError("load_intraday")))
    td = dict(tile_doc("BRK-B"), _id="BRK-B")
    fx = Fetch({"BRK.B": ok_fetch(td)})
    db = fake_db([td])
    out = N.run_pass(NIGHT, db=db, fetch_fn=fx)
    assert out["state"] == "done" and out["statuses"] == {"BRK-B": "ok"}
    assert len(fx.calls) == 1
    sym, a, b, cb = fx.calls[0]
    assert sym == "BRK.B" and isinstance(a, int) and isinstance(b, int) and isinstance(cb, dict)
    assert a == int(at(FRI, 19, 59).timestamp() * 1000) and b == int(at(MON, 4, 0).timestamp() * 1000)
    assert cb is not DT._CB


# ── the status matrix [C2, C3] ───────────────────────────────────────────────────────────────────────────────────
def test_no_anchor_makes_zero_fetches():
    w = win_at()
    fx = Fetch()
    assert N.read_one("JEM", None, w, NIGHT, fetch_fn=fx)["status"] == "no_anchor"
    assert N.read_one("JEM", tile_doc(session=THU, prev=date(2026, 12, 2)), w, NIGHT, fetch_fn=fx)["status"] == \
        "no_anchor"
    td = tile_doc()
    td["frames"]["1m"]["bars"] = []
    d = N.read_one("JEM", td, w, NIGHT, fetch_fn=fx)
    assert d["status"] == "no_anchor" and fx.calls == []
    assert d["at"] is None and d["scale"] is None and d["frames"] == {} and d["last"] is None


def test_over_budget_makes_no_fetch():
    fx = Fetch()
    import time
    d = N.read_one("JEM", tile_doc(), win_at(), NIGHT, fetch_fn=fx, deadline=time.monotonic() - 1)
    assert d["status"] == "over_budget" and fx.calls == [] and d["at"] is None and d["last"] is None


def test_ok_reads_night_bars_and_the_last_price():
    td = tile_doc()
    d = N.read_one("JEM", td, win_at(), NIGHT, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    assert d["status"] == "ok" and d["scale"] == "same" and d["at"] is not None and d["tried_at"] == d["at"]
    assert d["trade_date"] == MON.isoformat() and d["session"] == FRI_ISO
    assert set(d["frames"]) == {tf for tf, _r in C.FRAMES} and d["frames"]["1m"]
    assert all(b["s"] == N.NIGHT_FLAG for bs in d["frames"].values() for b in bs)
    last = d["last"]
    assert last["n_bars"] == len(d["frames"]["1m"]) and last["t"] == d["frames"]["1m"][-1]["t"]
    assert isinstance(last["price"], float) and last["price"] == d["frames"]["1m"][-1]["c"]
    assert last["volume"] == sum(b["v"] for b in d["frames"]["1m"])


def test_scale_mismatch_keeps_the_price_and_draws_nothing():
    td = tile_doc(price=lambda i: 0.076)                                # Friday's stored scale (ABTS)
    d = N.read_one("ABTS", td, win_at(), NIGHT,
                   fetch_fn=Fetch({"ABTS": ok_fetch(td, price=1.7, close=1.672)}))
    assert d["status"] == "scale_mismatch" and d["scale"] == "differs" and d["frames"] == {}
    assert isinstance(d["last"]["price"], float) and d["last"]["price"] > 1


def test_scale_unchecked_when_the_anchor_minute_is_missing():
    td = tile_doc()
    df = massive(night_minutes(at(SUN, 21, 0), at(SUN, 22, 0)))             # no anchor minute at all
    d = N.read_one("JEM", td, win_at(), NIGHT, fetch_fn=Fetch({"JEM": df}))
    assert d["status"] == "scale_unchecked" and d["scale"] == "unchecked" and d["frames"] == {} and d["last"]


def test_order_C2_a_split_name_with_no_overnight_print_is_no_prints_with_no_chip():
    td = tile_doc("ABTS", price=lambda i: 0.076)
    df = massive([anchor_row(td, 1.672)])                                  # the anchor minute only — 0 night rows
    d = N.read_one("ABTS", td, win_at(), NIGHT, fetch_fn=Fetch({"ABTS": df}))
    assert d["status"] == "no_prints" and d["scale"] == "differs" and d["last"] is None and d["frames"] == {}
    assert d["at"] is not None                                             # a GOOD read — the provider answered
    assert N.row_block(d, tview(), win_at(), NIGHT) is None
    row = served_row(td)
    assert N.apply([row], fake_db([td], [d]), NIGHT, FRI_ISO, False)["night"]["n_traded"] == 0
    assert "night" not in row


def test_order_C2_the_same_name_with_night_rows_shows_the_price_and_the_split_mark():
    td = tile_doc("ABTS", price=lambda i: 0.076)
    d = N.read_one("ABTS", td, win_at(), NIGHT, fetch_fn=Fetch({"ABTS": ok_fetch(td, price=1.7, close=1.672)}))
    blk = N.row_block(d, tview(), win_at(), NIGHT)
    assert blk["text"] == N.NIGHT_CHIP_SCALE_TEXT.format(px=PL.PBL._px(d["last"]["price"]))
    assert blk["state"] == "scale" and blk["pct"] is None and isinstance(blk["price"], float)
    assert "scale changed since 2026-12-04" in blk["title"]
    row = served_row(td)
    before = copy.deepcopy(row)
    N.apply([row], fake_db([td], [d]), NIGHT, FRI_ISO, False)
    assert row["frames"] == before["frames"] and row["night"]["text"] == blk["text"]     # no bars merged


def test_order_C2_unchecked_wording_has_the_same_shape():
    td = tile_doc()
    d = N.read_one("JEM", td, win_at(), NIGHT,
                   fetch_fn=Fetch({"JEM": massive(night_minutes(at(SUN, 21, 0), at(SUN, 22, 0)))}))
    blk = N.row_block(d, tview(), win_at(), NIGHT)
    assert blk["state"] == "scale" and blk["pct"] is None and "could not be checked" in blk["title"]
    assert blk["text"].endswith("🔀")


def test_order_C2_a_provider_answering_zero_rows_is_no_prints_unchecked_never_failed():
    d = N.read_one("JEM", tile_doc(), win_at(), NIGHT, fetch_fn=Fetch())     # None WITHOUT the failure flag
    assert d["status"] == "no_prints" and d["scale"] == "unchecked" and d["at"] is not None


def test_failed_is_the_provider_flag_or_a_raise():
    td = tile_doc()
    d = N.read_one("JEM", td, win_at(), NIGHT, fetch_fn=Fetch(fail={"JEM"}))
    assert d["status"] == "failed" and d["at"] is None and d["last"] is None
    d = N.read_one("JEM", td, win_at(), NIGHT, fetch_fn=Fetch(raise_={"JEM"}))
    assert d["status"] == "failed"


def test_failed_keeps_the_same_trade_date_frames_and_last():
    td = tile_doc()
    db = fake_db([td])
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    good = copy.deepcopy(db[N.COLL_NIGHT].docs["JEM"])
    N.run_pass(NIGHT + timedelta(seconds=60), db=db, fetch_fn=Fetch(fail={"JEM"}))
    d = db[N.COLL_NIGHT].docs["JEM"]
    assert d["status"] == "failed" and d["tried_at"] > good["tried_at"]
    for k in ("at", "scale", "frames", "last", "anchor", "trade_date", "session"):
        assert d[k] == good[k], k


def test_NEGATIVE_no_status_ever_serves_the_word_None():
    td = tile_doc()
    w = win_at()
    cases = [ok_fetch(td), ok_fetch(td, close=99.0), massive(night_minutes(at(SUN, 21, 0), at(SUN, 22, 0))),
             massive([anchor_row(td)]), None]
    for df in cases:
        d = N.read_one("JEM", td, w, NIGHT, fetch_fn=Fetch({"JEM": df}))
        for later in (NIGHT, NIGHT + timedelta(hours=1)):
            blk = N.row_block(d, tview(), w, later)
            if blk is not None:
                assert "None" not in blk["text"] and "None" not in blk["title"], (d["status"], blk)
    for st in (None, {"trade_date": MON.isoformat(), "at": NIGHT}, {"trade_date": MON.isoformat(), "at": NIGHT,
                                                                     "ok_at": NIGHT}):
        bb = N.board_block(st, w, NIGHT + timedelta(hours=1), 3, 1, bar_t=None)
        assert "None" not in bb["text"] and "None" not in str(bb["title"] or "")


# ── night rows and bars ──────────────────────────────────────────────────────────────────────────────────────────
def test_night_rows_are_20_00_to_03_59_and_bars_are_right_labelled_and_settled():
    td = tile_doc()
    w = N.window(at(MON, 3, 59, 59))
    rows = [anchor_row(td), (at(SUN, 19, 59), 1.5, 10), (at(SUN, 20, 0), 1.6, 10), (at(SUN, 20, 1), 1.61, 10),
            (at(SUN, 20, 4), 1.62, 10), (at(MON, 3, 59), 1.7, 10), (at(MON, 4, 0), 1.8, 10)]
    df = massive(rows)
    nr = N._night_rows(df, w)
    got = [pd.Timestamp(t).tz_localize("UTC").tz_convert(ET).strftime("%a %H:%M") for t in nr.index]
    assert got == ["Sun 20:00", "Sun 20:01", "Sun 20:04", "Mon 03:59"]
    fr = N.frames_of(nr, at(MON, 4, 0, 31))
    assert [b["t"] for b in fr["1m"]] == [f"{SUN} 20:01", f"{SUN} 20:02", f"{SUN} 20:05", f"{MON} 04:00"]
    assert fr["5m"][0]["t"] == f"{SUN} 20:05" and fr["5m"][0]["c"] == 1.62                 # 20:00–20:05 → 20:05
    assert all(b["s"] == "night" for bs in fr.values() for b in bs)
    unsettled = N.frames_of(nr, at(MON, 4, 0, 29))                       # the 03:59 minute closed 29 s ago
    assert unsettled["1m"][-1]["t"] == f"{SUN} 20:05"


# ── the merge ────────────────────────────────────────────────────────────────────────────────────────────────────
def _ok(td, now=NIGHT, **kw):
    return N.read_one(td["_id"], td, N.window(now), now, fetch_fn=Fetch({td["_id"]: ok_fetch(td, **kw)}))


@pytest.mark.parametrize("tf", [tf for tf, _r in C.FRAMES])
def test_merge_geometry_per_frame(tf):
    td = tile_doc()
    d = _ok(td)
    row = served_row(td)
    before = copy.deepcopy(row)
    assert N.merge_row(row, d, tview(), win_at()) is True
    i = [f["tf"] for f in row["frames"]].index(tf)
    f, f0 = row["frames"][i], before["frames"][i]
    fm = BLD._frame_min(tf)
    S = 960 // fm
    nb = d["frames"][tf]
    ax = f["axis"]
    assert ax["slots"] == 960 // fm + 480 // fm
    assert len(ax["x"]) == len(f["tile"]["bars"]) == len(f0["tile"]["bars"]) + len(nb)
    assert f["tile"]["bars"][:len(f0["tile"]["bars"])] == f0["tile"]["bars"]
    assert ax["x"][:len(f0["axis"]["x"])] == f0["axis"]["x"]
    assert ax["shade"][-1] == {"from_slot": S, "to_slot": S + 480 // fm, "kind": "night"}
    assert ax["ticks"][-1]["label"] == "04:00" and ax["to_et"] == "04:00"
    assert ax["from_et"] == f0["axis"]["from_et"] and ax["start_epoch"] == f0["axis"]["start_epoch"]
    assert ax["frame_min"] == f0["axis"]["frame_min"]
    for cv in f["tile"]["curves"]:
        assert len(cv["values"]) == len(f["tile"]["bars"]) and cv["values"][len(f0["tile"]["bars"]):] == \
            [None] * len(nb)
    if f["tile"]["vol_avg"] is not None:
        assert len(f["tile"]["vol_avg"]["values"]) == len(f["tile"]["bars"])
    for k in f0:
        if k not in ("axis", "tile"):
            assert f[k] == f0[k], k
    first_night = ax["x"][len(f0["axis"]["x"])] if nb else None
    if nb:
        start = (pd.Timestamp(nb[0]["t"]).to_pydatetime().replace(tzinfo=ET) - timedelta(minutes=fm))
        assert first_night == S + int((start - at(SUN, 20, 0)).total_seconds() // 60) // fm


def test_merge_sunday_after_friday_has_no_48_hour_hole_and_a_weeknight_is_the_same():
    td = tile_doc()
    d = _ok(td, t0=at(SUN, 20, 0), t1=at(SUN, 20, 10))
    row = served_row(td)
    N.merge_row(row, d, tview(), win_at())
    f1 = row["frames"][0]
    n0 = len(served_row(td)["frames"][0]["tile"]["bars"])
    assert f1["axis"]["x"][n0] == 960                                       # the first night minute sits at slot S
    mon = tile_doc(session=MON, prev=FRI)
    now = at(MON, 22, 0, 40)
    dm = N.read_one("JEM", mon, N.window(now), now,
                    fetch_fn=Fetch({"JEM": massive([anchor_row(mon)] + night_minutes(at(MON, 20, 0), at(MON, 21, 0)))}))
    assert dm["status"] == "ok" and dm["trade_date"] == TUE.isoformat()
    r = served_row(mon, MON.isoformat(), now)
    assert N.merge_row(r, dm, tview(MON.isoformat()), N.window(now))
    assert r["frames"][0]["axis"]["x"][len(served_row(mon, MON.isoformat(), now)["frames"][0]["tile"]["bars"])] == 960


def test_merge_a_half_day_base_session_does_not_raise():
    td = tile_doc(session=HALF, prev=HALF_PREV, end=(17, 0))
    now = at(HALF_SUN, 21, 30, 40)
    w = N.window(now)
    assert w["base_date"] == HALF
    d = N.read_one("JEM", td, w, now, fetch_fn=Fetch({"JEM": massive([anchor_row(td)] + night_minutes(
        at(HALF_SUN, 20, 0), at(HALF_SUN, 21, 0)))}))
    row = served_row(td, HALF.isoformat(), now)
    assert N.merge_row(row, d, tview(HALF.isoformat()), w) is True
    assert row["frames"][0]["axis"]["slots"] == 960 + 480


def _refusal_case(name):
    td = tile_doc()
    d = _ok(td)
    row, tv, w, kw = served_row(td), tview(), win_at(), {}
    if name == "closed":
        w = None
    elif name == "switch_off":
        pass
    elif name == "in_window":
        kw = {"in_window": True}
    elif name == "row_not_ok":
        row["state"] = "pending"
    elif name == "other_trade_date":
        d["trade_date"] = TUE.isoformat()
    elif name == "doc_session":
        d["session"] = THU.isoformat()
    elif name == "tile_session":
        tv = tview(THU.isoformat())
    elif name in ("differs", "unchecked"):
        d["scale"] = name
    elif name == "x_mismatch":
        for f in row["frames"]:
            f["tile"]["bars"] = f["tile"]["bars"] + [{"t": "garbage", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]
    return row, d, tv, w, kw


@pytest.mark.parametrize("name", ["closed", "switch_off", "in_window", "row_not_ok", "other_trade_date", "doc_session",
                                  "tile_session", "differs", "unchecked", "x_mismatch"])
def test_NEGATIVE_merge_refusals_leave_the_row_byte_identical(name, monkeypatch):
    row, d, tv, w, kw = _refusal_case(name)
    if name == "switch_off":
        monkeypatch.setattr(N, "NIGHT_ON", False)
    before = json.dumps(row, sort_keys=True, default=str)
    assert N.merge_row(row, d, tv, w, **kw) is False
    assert json.dumps(row, sort_keys=True, default=str) == before


def test_NEGATIVE_merge_never_writes_into_the_tile_doc_or_the_night_doc():
    td = tile_doc()
    d = _ok(td)
    row = PL.row("JEM", td, session=FRI_ISO, is_today=False, in_window=False, now=NIGHT, claims=[])
    td0, d0 = copy.deepcopy(td), copy.deepcopy(d)
    assert N.merge_row(row, d, tview(), win_at())
    assert td == td0 and d == d0


def test_NEGATIVE_the_monday_20_02_overlap_serves_nothing_and_merges_nothing():
    mon = tile_doc(session=MON, prev=FRI)
    now = at(MON, 20, 2, 10)
    w = N.window(now)
    assert w is not None                                                    # the night window IS open …
    row = served_row(mon, MON.isoformat(), now)
    before = copy.deepcopy(row)
    assert N.apply([row], fake_db([mon]), now, MON.isoformat(), True) == {}  # … but the board is in its window [C6]
    assert row == before


# ── stale [C3] ───────────────────────────────────────────────────────────────────────────────────────────────────
def _board(db, now, row):
    return N.apply([row], db, now, FRI_ISO, False)["night"]


def test_stale_six_failed_passes_keep_at_and_turn_both_stamps_stale_then_one_good_pass_heals():
    td = tile_doc()
    db = fake_db([td])
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    good = copy.deepcopy(db[N.COLL_NIGHT].docs["JEM"])
    ok_at = db[N.COLL_NIGHT].docs[N.STATE_ID]["ok_at"]
    tried = [good["tried_at"]]
    now = NIGHT
    for k in range(6):
        now = now + timedelta(seconds=N.NIGHT_REFRESH_SEC)
        N.run_pass(now, db=db, fetch_fn=Fetch(fail={"JEM"}))
        d = db[N.COLL_NIGHT].docs["JEM"]
        assert d["at"] == good["at"] and d["tried_at"] > tried[-1]
        tried.append(d["tried_at"])
        assert d["frames"] == good["frames"] and d["last"] == good["last"]
        row = served_row(td, now=now)
        b = _board(db, now, row)
        if k == 1:                                                         # NEGATIVE: 2 failed passes = still ok
            assert row["night"]["state"] == "ok" and b["state"] == "ok"
    assert db[N.COLL_NIGHT].docs[N.STATE_ID]["ok_at"] == ok_at
    assert row["night"]["state"] == "stale" and row["night"]["title"].endswith(
        N.NIGHT_STALE_TAIL.format(at=good["at"].astimezone(ET).strftime("%H:%M")))
    assert row["night"]["text"] == N.row_block(good, tview(), win_at(), NIGHT)["text"]   # the served % is kept
    assert b["state"] == "stale" and b["text"] == N.BOARD_STALE_TEXT.format(
        at=ok_at.astimezone(ET).strftime("%H:%M"))
    assert row["frames"][0]["axis"]["slots"] == 960 + 480                  # the last good bars still drawn
    now = now + timedelta(seconds=N.NIGHT_REFRESH_SEC)
    N.run_pass(now, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td, t1=at(SUN, 22, 35))}))
    row = served_row(td, now=now)
    b = _board(db, now, row)
    assert row["night"]["state"] == "ok" and b["state"] == "ok"


def test_stale_text_of_a_stale_chip_is_still_the_served_percent():
    td = tile_doc()
    d = _ok(td)
    fresh = N.row_block(d, tview(), win_at(), NIGHT)
    late = N.row_block(d, tview(), win_at(), NIGHT + timedelta(seconds=GC.GG1M_STALE_AFTER_SEC + 1))
    assert late["state"] == "stale" and late["text"] == fresh["text"] and late["pct"] == fresh["pct"]
    assert late["title"].startswith(fresh["title"])


def test_NEGATIVE_every_name_failing_from_the_first_pass_is_stale_no_read_yet_never_reading_for_ever():
    td = tile_doc()
    db = fake_db([td])
    row = served_row(td)
    assert _board(db, NIGHT, row)["state"] == "reading"                   # before any pass finished
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch(fail={"JEM"}))
    b = _board(db, NIGHT, served_row(td))
    assert b["state"] == "stale" and b["text"] == N.BOARD_NO_READ_TEXT and b["title"] == N.BOARD_NO_READ_TITLE
    assert N.OPENS_KEY not in N.apply([served_row(td)], db, NIGHT, FRI_ISO, False)


def test_over_budget_behaves_as_failed(monkeypatch):
    td = tile_doc()
    db = fake_db([td])
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    good = copy.deepcopy(db[N.COLL_NIGHT].docs["JEM"])
    monkeypatch.setattr(N, "NIGHT_BUDGET_SEC", -1)
    fx = Fetch({"JEM": ok_fetch(td)})
    out = N.run_pass(NIGHT + timedelta(seconds=60), db=db, fetch_fn=fx)
    d = db[N.COLL_NIGHT].docs["JEM"]
    assert out["statuses"] == {"JEM": "over_budget"} and out["n_failed"] == 1 and fx.calls == []
    assert d["status"] == "over_budget" and d["at"] == good["at"] and d["frames"] == good["frames"]
    assert db[N.COLL_NIGHT].docs[N.STATE_ID]["ok_at"] == good["at"]


def test_a_new_trade_date_resets_the_state_stamps_and_a_new_doc_replaces_the_old():
    td = tile_doc()
    db = fake_db([td], state={"_id": N.STATE_ID, "trade_date": FRI_ISO, "at": NIGHT - timedelta(days=3),
                              "ok_at": NIGHT - timedelta(days=3), "started_at": NIGHT - timedelta(days=3)})
    old = dict(_ok(td), trade_date=FRI_ISO)
    db[N.COLL_NIGHT].docs["JEM"] = old
    assert N.due(NIGHT, db) is True
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch(fail={"JEM"}))
    d = db[N.COLL_NIGHT].docs["JEM"]
    assert d["trade_date"] == MON.isoformat() and d["frames"] == {} and d["at"] is None      # never the old night's
    st = db[N.COLL_NIGHT].docs[N.STATE_ID]
    assert st["trade_date"] == MON.isoformat() and st["ok_at"] is None and st["at"] is not None


def test_due_dedupes_on_started_at():
    db = fake_db([tile_doc()])
    assert N.due(NIGHT, db) is True
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch())
    assert N.due(NIGHT + timedelta(seconds=10), db) is False
    lim = N.NIGHT_REFRESH_SEC - N.NIGHT_REUSE_SLACK_SEC
    assert N.due(NIGHT + timedelta(seconds=lim - 1), db) is False
    assert N.due(NIGHT + timedelta(seconds=lim), db) is True
    assert N.due(at(MON, 10, 0), db) is False                               # the window is closed


# ── wording [C4, C5] ─────────────────────────────────────────────────────────────────────────────────────────────
def test_rules_line_is_built_from_the_constants(monkeypatch):
    line = N.rules_line()
    assert str(N.NIGHT_REFRESH_SEC) in line and "20:00–04:00 ET" in line and "these drawn bars" in line
    assert "at 04:00 when the new session" in line
    monkeypatch.setattr(N, "NIGHT_REFRESH_SEC", 77)
    monkeypatch.setattr(OS, "SESSION_OPEN_ET", OS.SESSION_OPEN_ET.replace(hour=19))
    monkeypatch.setattr(OS, "SESSION_CLOSE_ET", OS.SESSION_CLOSE_ET.replace(hour=3))
    line2 = N.rules_line()
    assert "77 seconds" in line2 and "19:00–03:00 ET" in line2 and "at 03:00" in line2


def test_NEGATIVE_rules_line_types_no_minute_count_and_claims_no_volume_count():
    line = N.rules_line().lower()
    for bad in ("minutes behind", "~2", "volume count", "bounce", "edge"):
        assert bad not in line, bad


def test_chip_words_ok_percent_is_against_the_anchor():
    td = tile_doc(price=lambda i: 1.14)
    d = N.read_one("JEM", td, win_at(), NIGHT, fetch_fn=Fetch({"JEM": massive(
        [anchor_row(td)] + [(at(SUN, 21, 0), 1.86, 840_173)])}))
    blk = N.row_block(d, tview(), win_at(), NIGHT)
    assert blk["text"] == "🌙 1.86 +63.2%" and blk["pct"] == 63.2 and blk["state"] == "ok"
    assert blk["title"].startswith("Overnight session 20:00–04:00 ET (trade date 2026-12-07): last 1.86 at 21:01 ET, "
                                   "+63.2% vs the last bar on this chart (20:00 ET, 2026-12-04)")
    assert "840,173 shares overnight" in blk["title"] and "Display only" in blk["title"]
    assert blk["base"] == FRI_ISO and blk["base_t"] == "20:00" and blk["as_of_et"] == "21:01"
