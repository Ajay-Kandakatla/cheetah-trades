"""Daily Gainers, one name's charts (WP-B, 2026-12-29): stored bars only, "none" told apart from "unreadable", the daily
chart from the list's own doc. Hermetic: made-up names and prices, fake handles, every way out of the process raises."""
from __future__ import annotations

import copy
import json
import re
import socket
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

from catalysts.medical import reaction as RX
from chart_maps import ema_overlay as EO
from chart_maps.gajjala import store as GS
from daily_gainers import chart as CH
from daily_gainers import constants as C
from daily_gainers import store as T
from daytrading import data as DD

FIX = json.loads((Path(__file__).parent / "fixtures" / "daily_gainers_2026_12_29.json").read_text(encoding="utf-8"))
S, P = date(2026, 12, 29), date(2026, 12, 28)
NOW = datetime(2026, 12, 30, 10, 0, tzinfo=RX.ET)


@pytest.fixture(autouse=True)
def _nothing_leaves(monkeypatch):
    import requests
    from sepa import prices

    def refuse(*a, **k):
        raise AssertionError("a provider was asked")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(DD, "_http_get", refuse)
    monkeypatch.setattr(prices, "_http", refuse)
    monkeypatch.setattr(requests.Session, "request", refuse)
    EO._reset_for_tests()
    yield
    EO._reset_for_tests()


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────
class Coll:
    """find / find_one over a list of docs. No write method exists, so a write raises AttributeError."""
    def __init__(self, docs=(), log=None, name=""):
        self.docs, self.log, self.name = list(docs), log if log is not None else [], name

    def _hits(self, q):
        def one(doc):
            for k, want in q.items():
                have = doc.get(k)
                if isinstance(want, dict):
                    if "$in" in want and have not in want["$in"] or "$lte" in want and not have <= want["$lte"]:
                        return False
                elif have != want:
                    return False
            return True
        return [copy.deepcopy(d) for d in self.docs if one(d)]

    def find(self, q, proj=None):
        self.log.append((self.name, "find"))
        rows = self._hits(q)

        class Cur(list):
            def sort(self, key, order):
                return Cur(sorted(self, key=lambda d: d[key], reverse=order < 0))

            def limit(self, n):
                return Cur(self[:n])
        return Cur(rows)

    def find_one(self, q, proj=None):
        self.log.append((self.name, "find_one"))
        return next(iter(self._hits(q)), None)


class Raising:
    def find(self, *a, **k):
        raise RuntimeError("down")
    find_one = find


def make_doc(symbol="AAAA", **over):
    d = copy.deepcopy(FIX["doc"])
    d["rows"][0]["symbol"] = d["tiles"][0]["symbol"] = d["tiles"][0]["tile"]["symbol"] = symbol
    d.update(over)
    return d


def make_db(doc=None, log=None):
    return {C.COLL: Coll([doc or make_doc()], log, C.COLL)}


def minutes_doc(symbol, day, rows):
    """rows = [("HH:MM" ET, o, h, l, c, v)] -> the minute cache's own doc shape."""
    bars = []
    for hhmm, o, h, l, c, v in rows:                            # noqa: E741
        t = pd.Timestamp(f"{day.isoformat()} {hhmm}").tz_localize("America/New_York").tz_convert("UTC").tz_localize(None)
        bars.append({"ts_utc": t.isoformat(), "open": o, "high": h, "low": l, "close": c, "volume": v,
                     "session": DD._classify_session(t)})
    return {"_id": f"{symbol}|{day}", "symbol": symbol, "date": day.isoformat(), "bars": bars}


def flat(start, n, px=4.0, v=1000.0):
    t0 = datetime(2026, 1, 5, int(start[:2]), int(start[3:]))
    out = []
    for k in range(n):
        p = round(px + 0.01 * (k % 7), 4)
        out.append(((t0 + pd.Timedelta(minutes=k)).strftime("%H:%M"), p, p + 0.02, p - 0.02, p + 0.01, v))
    return out


def gg_doc(symbol="AAAA", **tile):
    f5, f15 = FIX["chart"]["frames"][0]["tile"], FIX["chart"]["frames"][2]["tile"]
    base = {"bars5": f5["bars"], "curves5": f5["curves"][:2], "vol_avg5": None, "bars15": f15["bars"], "curves15": [],
            "vol_avg15": None}
    base.update(tile)
    return copy.deepcopy({"_id": f"2026-12-29|{symbol}", "symbol": symbol, "date": "2026-12-29", "tile": base})


class Profile:
    def __init__(self, answer=None):
        self.calls, self.answer = [], answer

    def __call__(self, df, **kw):
        self.calls.append((df, kw))
        if self.answer is not None:
            return self.answer
        return {"bars": len(df), "label": kw["label"]}


def wire(monkeypatch, minutes=(), reads=(), log=None):
    """The DEFAULT readers over fake handles (never a fake reader)."""
    log = log if log is not None else []
    m = minutes if isinstance(minutes, Raising) or minutes is None else Coll(minutes, log, "intraday_cache")
    g = reads if isinstance(reads, Raising) or reads is None else Coll(reads, log, GS.READS)
    monkeypatch.setattr(DD, "_get_mongo_coll", lambda: m)
    store = GS.GajjalaStore(colls={GS.READS: g})
    monkeypatch.setattr(GS, "default", lambda: store)
    return log


def run(symbol="AAAA", *, db=None, profile=None, now=NOW):
    return CH.chart(symbol, now, db=db or make_db(), rd=CH.Readers(profile=profile or Profile()))


def by_tf(out):
    return {f["tf"]: f for f in out["frames"]}


def keys(x):
    """The key tree of a payload; a list stands for its first element."""
    if isinstance(x, dict):
        return {k: keys(v) for k, v in x.items()}
    if isinstance(x, list):
        return [keys(x[0])] if x and isinstance(x[0], dict) else []
    return None


# ── golden ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_golden_chart_from_the_doc_and_a_stored_read(monkeypatch):
    wire(monkeypatch, reads=[gg_doc()])
    want, prof = FIX["chart"], Profile(FIX["chart"]["profiles"]["session"])
    got = run(profile=prof)
    assert got["blocks"] == want["blocks"] and got["profiles"] == want["profiles"] and got["frames"][3] == want["frames"][3]
    assert got["frames"][1] == want["frames"][1]
    for k in ("state", "symbol", "session", "live", "as_of_text", "vwap_text"):
        assert got[k] == want[k], k
    assert set(got) == set(want)
    for g, w in zip(got["frames"], want["frames"]):
        assert set(g) == set(w) and set(g["tile"]) == set(w["tile"])
        assert (g["tf"], g["label"], g["state"], g["source_text"], g["empty_text"], g["stale"]) == (
            w["tf"], w["label"], w["state"], w["source_text"], w["empty_text"], w["stale"])
        assert g["tile"]["bars"] == w["tile"]["bars"] and keys(g["axis"]) == keys(w["axis"])
        if w["axis"]:
            assert {k: g["axis"][k] for k in ("from_et", "to_et", "slots", "x", "shade", "start_epoch", "frame_min")} == \
                   {k: w["axis"][k] for k in ("from_et", "to_et", "slots", "x", "shade", "start_epoch", "frame_min")}
    json.dumps(got, allow_nan=False)


def test_golden_profile_is_asked_for_with_the_frozen_words(monkeypatch):
    wire(monkeypatch, reads=[gg_doc()])
    prof, want = Profile(), FIX["chart"]["profiles"]["session"]
    run(profile=prof)
    (df, kw), = prof.calls
    assert kw == {"timeframe": want["timeframe"], "label": want["label"], "from_text": want["from_et"],
                  "to_text": want["to_et"], "as_of": want["as_of"], "method_text": want["method_text"]}
    assert len(df) == want["bars"] and float(df["volume"].sum()) == want["buy"] + want["sell"]
    assert {"open", "high", "low", "close", "volume"} <= set(df.columns)


# ── path B, the stored read ──────────────────────────────────────────────────────────────────────────────────────
def test_path_b_vwap_by_hand(monkeypatch):
    wire(monkeypatch, reads=[gg_doc()])
    f = by_tf(run())
    pv = vol = 0.0
    want = []
    for b in f["5m"]["tile"]["bars"]:
        pv += (b["h"] + b["l"] + b["c"]) / 3 * b["v"]
        vol += b["v"]
        want.append(pv / vol)
    got = {tf: next(c for c in f[tf]["tile"]["curves"] if c["tone"] == "vwap") for tf in ("5m", "15m")}
    assert got["5m"]["values"] == pytest.approx(want, abs=1e-6) and got["5m"]["label"] == "VWAP"
    assert got["15m"]["values"] == pytest.approx(want[-1:], abs=1e-6)


def test_path_b_the_profile_starts_at_the_open_and_keeps_after_hours(monkeypatch):
    bar = lambda t, **k: dict({"t": f"2026-12-29 {t}", "o": 4.0, "h": 4.2, "l": 3.9, "c": 4.1, "v": 100.0}, **k)  # noqa: E731
    wire(monkeypatch, reads=[gg_doc(bars5=[bar("09:30", s="pre"), bar("09:35"), bar("16:05", s="ah")], curves5=[])])
    prof = Profile()
    out = run(profile=prof)
    df, kw = prof.calls[0]
    assert len(df) == 2 and kw["label"] == "5-minute bars, 12-29 09:30 to 16:05 ET"
    assert by_tf(out)["5m"]["axis"]["to_et"] == "20:00"         # an after-hours bar opens the extended axis


def test_path_b_premarket_only_has_charts_and_no_session_profile(monkeypatch):
    bar = {"t": "2026-12-29 08:05", "o": 4.0, "h": 4.2, "l": 3.9, "c": 4.1, "v": 100.0, "s": "pre"}
    wire(monkeypatch, reads=[gg_doc(bars5=[bar], curves5=[], bars15=[], curves15=[])])
    prof = Profile()
    out = run(profile=prof)
    assert prof.calls == [] and out["profiles"]["session"] is None
    assert out["profiles"]["session_text"] == "No stored intraday bars for 12-29."
    f = by_tf(out)
    assert f["5m"]["state"] == "ok" and f["15m"]["state"] == "none"
    assert f["15m"]["empty_text"] == "No stored 15-minute bars for AAAA on 12-29."


# ── path A, the minute cache ─────────────────────────────────────────────────────────────────────────────────────
def test_path_a_all_three_frames_from_minutes(monkeypatch):
    log = wire(monkeypatch, minutes=[minutes_doc("AAAA", P, flat("09:30", 390)), minutes_doc("AAAA", S, flat("09:00", 420))],
               reads=[gg_doc()])
    prof = Profile()
    out = run(profile=prof)
    f = by_tf(out)
    assert [x["tf"] for x in out["frames"]] == ["5m", "1m", "15m", "1D"] and {x["state"] for x in out["frames"]} == {"ok"}
    assert [len(f[t]["tile"]["bars"]) for t in ("1m", "5m", "15m")] == [420, 84, 28]
    for tf in ("5m", "1m", "15m"):
        tones = [c["tone"] for c in f[tf]["tile"]["curves"]]
        assert tones == ["ema9", "ema21", "vwap"] and f[tf]["source_text"] == "Stored 1-minute bars"
        assert [c["tone"] for c in f[tf]["tile"]["ema_overlay"]] == ["ema50"]
        assert {str(b["t"])[:10] for b in f[tf]["tile"]["bars"]} == {"2026-12-29"}
    assert out["vwap_text"] == "VWAP (from 04:00 ET)"
    df, kw = prof.calls[0]
    assert len(df) == 390 and kw["label"] == "1-minute bars, 12-29 09:30 to 16:00 ET" and kw["timeframe"] == "1m"
    assert (GS.READS, "find_one") not in log                    # the minutes answered: the other read is not asked


def test_path_a_vwap_by_hand(monkeypatch):
    rows = [("09:30", 4.0, 4.2, 3.8, 4.0, 100.0), ("09:31", 4.0, 4.6, 4.0, 4.4, 300.0), ("09:36", 4.4, 5.0, 4.4, 5.0, 600.0)]
    wire(monkeypatch, minutes=[minutes_doc("AAAA", S, rows)])
    f = by_tf(run())
    a, b = (4.2 + 3.8 + 4.0) / 3, (4.6 + 4.0 + 4.4) / 3
    c = (5.0 + 4.4 + 5.0) / 3
    one, two, three = a, (a * 100 + b * 300) / 400, (a * 100 + b * 300 + c * 600) / 1000
    vals = {tf: next(x for x in f[tf]["tile"]["curves"] if x["tone"] == "vwap")["values"] for tf in ("1m", "5m", "15m")}
    assert vals["1m"] == pytest.approx([one, two, three], abs=1e-6)
    assert vals["5m"] == pytest.approx([two, three], abs=1e-6) and vals["15m"] == pytest.approx([three], abs=1e-6)


def test_path_a_without_the_previous_day_draws_no_50(monkeypatch):
    wire(monkeypatch, minutes=[minutes_doc("AAAA", S, flat("09:30", 390))])
    f = by_tf(run())
    assert [f[tf]["tile"]["ema_overlay"] for tf in ("5m", "1m", "15m")] == [[], [], []]
    assert f["5m"]["state"] == "ok" and f["5m"]["tile"]["curves"][1]["values"][19] is None


def test_path_a_half_day(monkeypatch):
    half, prev = date(2026, 11, 27), date(2026, 11, 25)
    d = make_doc(_id=half.isoformat(), session=half.isoformat(), prev_session=prev.isoformat())
    wire(monkeypatch, minutes=[minutes_doc("AAAA", half, flat("09:30", 210))])
    out = CH.chart("AAAA", datetime(2026, 11, 28, 12, 0, tzinfo=RX.ET), db=make_db(d), rd=CH.Readers(profile=Profile()))
    ax = by_tf(out)["5m"]["axis"]
    assert ax["to_et"] == "13:00" and out["profiles"]["session"]["label"] == "1-minute bars, 11-27 09:30 to 13:00 ET"


def test_NEGATIVE_a_bar_that_is_not_a_session_minute_is_left_out(monkeypatch):
    rows = [("03:59", 9.0, 9.0, 9.0, 9.0, 5000.0), ("09:30", 4.0, 4.2, 3.8, 4.0, 100.0)]
    wire(monkeypatch, minutes=[minutes_doc("AAAA", S, rows)])
    f = by_tf(run())
    assert [b["h"] for b in f["1m"]["tile"]["bars"]] == [4.2]


# ── path C, and none against unreadable ──────────────────────────────────────────────────────────────────────────
def test_path_c_neither_is_stored(monkeypatch):
    wire(monkeypatch)
    out = run()
    f = by_tf(out)
    assert [x["tf"] for x in out["frames"]] == ["5m", "1m", "15m", "1D"]
    assert [x["state"] for x in out["frames"]] == ["none", "none", "none", "ok"] and out["vwap_text"] is None
    assert f["1m"]["empty_text"] == "No stored 1-minute bars for AAAA on 12-29."
    assert f["5m"]["axis"] is None and f["5m"]["tile"]["bars"] == [] and f["5m"]["source_text"] == ""
    assert out["profiles"]["session"] is None and out["profiles"]["session_text"] == "No stored intraday bars for 12-29."


@pytest.mark.parametrize("minutes,reads", [(None, None), (Raising(), Raising()), (None, ()), ((), None), ((), Raising())])
def test_NEGATIVE_a_fault_is_never_called_none(monkeypatch, minutes, reads):
    wire(monkeypatch, minutes=minutes, reads=reads)
    out = run()
    f = by_tf(out)
    assert f["5m"]["state"] == f["15m"]["state"] == "unreadable"
    assert f["5m"]["empty_text"] == "The 5-minute bars for AAAA could not be read."
    assert f["1m"]["state"] == ("none" if minutes == () else "unreadable") and f["1D"]["state"] == "ok"
    assert out["profiles"]["session_text"] == "The intraday bars could not be read."


@pytest.mark.parametrize("bars", [[], [{"open": 1.0}], "junk"])
def test_NEGATIVE_a_minute_doc_that_cannot_be_read_is_unreadable(monkeypatch, bars):
    bad = dict(minutes_doc("AAAA", S, []), bars=bars)
    wire(monkeypatch, minutes=[bad])
    assert CH.read_day("AAAA", S) == ("unreadable", None)
    assert by_tf(run())["1m"]["empty_text"] == "The 1-minute bars for AAAA could not be read."


def test_NEGATIVE_unreadable_minutes_still_show_the_stored_read(monkeypatch):
    wire(monkeypatch, minutes=Raising(), reads=[gg_doc()])
    out = run()
    assert [x["state"] for x in out["frames"]] == ["ok", "unreadable", "ok", "ok"]
    assert out["vwap_text"].endswith("built from 5-minute bars")


@pytest.mark.parametrize("spoil", [{"bars5": [{"t": "2026-12-29 09:35"}]}, {"bars5": [{"t": "x", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]}])
def test_NEGATIVE_a_junk_stored_read_is_unreadable_not_an_error(monkeypatch, spoil):
    wire(monkeypatch, reads=[gg_doc(**spoil)])
    out = run()
    assert out["state"] == "ok" and by_tf(out)["5m"]["state"] == "unreadable" and by_tf(out)["1D"]["state"] == "ok"


def test_the_readers_tell_none_from_a_fault(monkeypatch):
    wire(monkeypatch)
    assert CH.read_day("AAAA", S) == ("none", None) and CH.read_gg("AAAA", S) == ("none", None)
    wire(monkeypatch, reads=[{"_id": "2026-12-29|AAAA", "symbol": "AAAA"}])
    assert CH.read_gg("AAAA", S) == ("unreadable", None)


def test_NEGATIVE_a_failing_profile_costs_only_the_profile(monkeypatch):
    def boom(df, **kw):
        raise ValueError("x")
    wire(monkeypatch, reads=[gg_doc()])
    out = run(profile=boom)
    assert out["state"] == "ok" and by_tf(out)["5m"]["state"] == "ok" and out["profiles"]["session"] is None
    assert out["profiles"]["session_text"] == "The intraday bars could not be read."


# ── the daily frame ──────────────────────────────────────────────────────────────────────────────────────────────
def test_the_daily_frame_is_the_stored_tile_whatever_the_price_store_says(monkeypatch):
    from sepa import prices

    def touched(*a, **k):
        raise AssertionError("the live price store was read")
    for name in ("load_prices", "bulk_cached_frames", "_get_mongo"):
        monkeypatch.setattr(prices, name, touched)
    wire(monkeypatch, reads=[gg_doc()])
    d = by_tf(run())["1D"]
    assert d["tile"]["bars"] == FIX["doc"]["tiles"][0]["tile"]["bars"] and d["tile"]["bars"][-1]["t"] == "2026-12-29"
    late = datetime(2026, 12, 31, 3, 0, tzinfo=RX.ET)           # a newer session has closed: still the stored bars
    assert by_tf(run(now=late))["1D"] == d


def test_NEGATIVE_a_missing_or_unreadable_tile(monkeypatch):
    wire(monkeypatch)
    f = by_tf(run(db=make_db(make_doc(tiles=[]))))["1D"]
    assert f["state"] == "none" and f["empty_text"] == "No stored daily bars for AAAA on 12-29." and f["tile"]["bars"] == []
    monkeypatch.setattr(T, "tile", lambda *a: (False, None))
    f = by_tf(run())["1D"]
    assert f["state"] == "unreadable" and f["empty_text"] == "The daily bars for AAAA could not be read."


def test_a_row_with_no_daily_profile_says_why(monkeypatch):
    wire(monkeypatch)
    d = make_doc()
    d["rows"][0]["profile_daily"] = None
    d["rows"][0]["blocks"].update(state="scale_break", note="2026-12-11", items=[], nearest=None)
    out = run(db=make_db(d))
    assert out["profiles"]["daily"] is None and out["blocks"]["items"] == []
    assert out["profiles"]["daily_text"] == "No volume profile: price scale jump on 12-11"


@pytest.mark.parametrize("over, text", [
    ({"state": "scale_break", "note": "2026-12-11"}, "Order blocks not computed: price scale jump on 12-11"),
    ({"state": "none", "scan_bars": 22}, "No order block in 22 daily bars to 12-29"),
    ({"state": "none", "scan_bars": 6}, "Too few daily bars to look for an order block: 6 to 12-29"),
    ({"state": "error"}, "Order blocks could not be computed")])
def test_NEGATIVE_the_opened_row_says_why_there_is_no_block_never_a_bare_day(monkeypatch, over, text):
    wire(monkeypatch)
    d = make_doc()
    d["rows"][0]["blocks"].update(items=[], nearest=None, **over)
    assert run(db=make_db(d))["blocks"]["note"] == text


def test_the_opened_row_has_no_note_when_there_are_blocks(monkeypatch):
    wire(monkeypatch)
    assert run()["blocks"]["note"] is None


# ── who is served ────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("symbol", ["CCCC", "EEEE", "ZZZZ"])
def test_NEGATIVE_a_name_that_is_not_ranked_reads_nothing_more(monkeypatch, symbol):
    log = []
    wire(monkeypatch, minutes=[minutes_doc(symbol, S, flat("09:30", 30))], log=log)
    out = run(symbol, db=make_db(log=log))
    assert out == {"state": "not_listed", "symbol": symbol, "text": "Not ranked on the stored list."}
    assert log == [(C.COLL, "find")]


def test_the_last_good_lists_names_still_open(monkeypatch):
    wire(monkeypatch, reads=[gg_doc()])
    assert run(now=datetime(2026, 12, 31, 5, 0, tzinfo=RX.ET))["session"] == "2026-12-29"


@pytest.mark.parametrize("raw", [None, "", "1A", "A B", "AAAA;", 7, "A" * 40])
def test_NEGATIVE_a_bad_symbol_reads_nothing(raw):
    assert CH.chart(raw, NOW, db=Raising()) == {"state": "bad_symbol", "symbol": None, "text": "Unknown symbol."}


def test_NEGATIVE_a_dead_store_or_a_corrupt_doc_is_an_error(monkeypatch):
    wire(monkeypatch)
    want = {"state": "error", "symbol": "AAAA", "text": "The chart could not be read."}
    assert run(db={C.COLL: Raising()}) == want
    bad = make_doc()
    del bad["rows"][0]["blocks"]
    assert run(db=make_db(bad)) == want
    assert run(db={C.COLL: Coll([])})["state"] == "not_listed"


def test_a_dotted_class_share_reaches_each_store_in_its_own_spelling(monkeypatch):
    d = make_doc("BB.A")
    wire(monkeypatch, minutes=[minutes_doc("BB.A", S, flat("09:30", 30))])
    assert run("bb.a", db=make_db(d))["frames"][0]["state"] == "ok"
    wire(monkeypatch, reads=[gg_doc("BB-A")])
    out = run("BB.A", db=make_db(d))
    assert out["symbol"] == "BB.A" and [f["state"] for f in out["frames"]] == ["ok", "none", "ok", "ok"]
    wire(monkeypatch, minutes=[minutes_doc("BB.A", S, flat("09:30", 30))])
    assert run("BB-A", db=make_db(make_doc("BB-A")))["frames"][1]["state"] == "ok"


# ── stored only ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_default_readers_never_leave_the_store(monkeypatch):
    """Everything default but the profile (WP-A's module); the way out raises in `_nothing_leaves`; the fakes cannot write."""
    log = wire(monkeypatch, minutes=[minutes_doc("AAAA", P, flat("09:30", 60)), minutes_doc("AAAA", S, flat("09:30", 60))])
    monkeypatch.setattr(DD, "load_intraday", lambda *a, **k: pytest.fail("the fetching loader was called"))
    monkeypatch.setattr(CH, "profile_block", Profile())
    rd = CH.Readers()
    assert (rd.day, rd.gg, rd.minutes) == (CH.read_day, CH.read_gg, CH.read_minutes)
    rd.profile = CH.profile_block
    monkeypatch.setattr(T, "default_db", lambda: make_db(log=log))
    out = CH.chart("AAAA", NOW, rd=rd)
    assert out["state"] == "ok" and {name for name, _ in log} == {C.COLL, "intraday_cache"}
    assert {op for _, op in log} <= {"find", "find_one"}


def test_NEGATIVE_the_source_names_no_fetching_loader():
    src = Path(CH.__file__).read_text(encoding="utf-8")
    assert not re.search(r"load_intraday|load_prices|bulk_cached|snapshot\(|_fetch|requests|httpx", src)
    assert not re.search("bounc|institution|resting|displacement|footprint", src, re.I)


def test_the_real_profile_engine_gives_the_frozen_session_profile(monkeypatch):
    """Needs WP-A's `daily_gainers/profile.py`; skipped until it lands."""
    pytest.importorskip("daily_gainers.profile")
    wire(monkeypatch, reads=[gg_doc()])
    assert CH.chart("AAAA", NOW, db=make_db())["profiles"] == FIX["chart"]["profiles"]
