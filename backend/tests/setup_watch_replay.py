"""🔔 The setup watch — a TEST-ONLY replay harness (spec W5, 2026-12-30). Never imported by the app.

A `World` is one day of 5-minute passes over in-memory stores: each `tick` writes what the two engines' passes would have
stored (Luk reads and screens, Gajjala reads, potentials and pass doc) and then runs the REAL `run.after_pass` with an
injected wall clock, container token and sender. `replay` feeds it the REAL Luk detectors over synthetic 1-minute bars
(tests/test_luk_detectors.py's day), carrying the 1-minute clock from pass to pass the way the pass does. Tickers and
prices are made up; every socket is refused while a tick runs.
"""
from __future__ import annotations

import contextlib
import copy
import socket
from datetime import datetime, timedelta
from typing import Optional
from unittest import mock
from zoneinfo import ZoneInfo

import pandas as pd

from chart_maps.gajjala import bars as GB
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import tab as _price_grid  # noqa: F401 — the push's price formatter, loaded before sockets are refused
from chart_maps.luk import detectors as DT
from chart_maps.luk import store as LST
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import constants as WC
from chart_maps.setup_watch import run as SWR
from supply_demand.timeframes import resample_ohlcv
from tests import test_luk_detectors as TD
from tests.test_gajjala_store import FakeColl, fake_store

ET = ZoneInfo("America/New_York")
STAMP = "%Y-%m-%d %H:%M"
OWNER = "owner-seam"
ELAPSED = 12.0
FACTS = dict(TD.FACTS, ema9=90.0)                     # a daily 9 EMA far under the day: no pullback setup in the way


class SocketRefused(BaseException):
    """A BaseException on purpose: no `except Exception` may swallow a network call in a replay."""


def refuse(*_a, **_k):
    raise SocketRefused("the setup watch opened a socket")


def mk_luk() -> LST.LukStore:
    colls = {n: FakeColl() for n in LST.LOGICAL}
    colls[LST.SCREENS_KEY] = FakeColl()
    colls[LST.SHORT_READS_KEY] = FakeColl()
    colls[LST.SHORT_ALERTS_KEY] = FakeColl()
    return LST.LukStore(colls=colls)


def quote_row(px, when: datetime) -> dict:
    return {"last_trade_price": px, "last_trade_ts_ms": int(when.timestamp() * 1000), "close": px}


class World:
    def __init__(self, day: str = TD.D, *, mode: str = "shadow", limit=None, settings: Optional[dict] = None):
        self.day, self.session = day, datetime.fromisoformat(day).date()
        self.settings = dict({"LUK_ORH_NOTIFY_MODE": mode, "FRESH_LIMIT_SEC": limit}, **(settings or {}))
        self.luk, self.gg, self.coll = mk_luk(), fake_store(), FakeColl()
        self.sends: list = []
        self.answer = {"sent": 1, "failed": 0, "total_targets": 1}
        self.sender = self._send                      # None = the module's own default sender
        self.boot = "box:1"
        self.prev_t1: Optional[str] = None
        self.last: dict = {}

    # ── clocks and docs ──────────────────────────────────────────────────────────────────────────────────────
    def at(self, hms: str) -> datetime:
        return datetime.strptime(f"{self.day} {hms}", "%Y-%m-%d %H:%M:%S").replace(tzinfo=ET)

    def waiting(self, sym: str, **over) -> dict:
        """The setups of a name whose opening range is forming (as the engine stores it)."""
        return {WC.ORH_SETUP: dict({"setup": WC.ORH_SETUP, "state": "forming", "frame": "5m", "trigger": 10.0,
                                    "stop": 9.8, "stop_src": "lod", "risk_pct": 2.0, "r_usd": 0.2, "lod": 9.8,
                                    "entry_bar_t": None, "as_of_bar_t": None, "listed_why": None, "reason": "",
                                    "criteria": [DT.crit("first_candle", "the first 1-minute candle after the open",
                                                         True, "", ""),
                                                 DT.crit("trigger_break", "took out the opening range high", False, "",
                                                         "")]}, **over)}

    def events(self) -> dict:
        return {k: d for k, d in self.coll.docs.items() if d.get("rec") == "event"}

    def run_doc(self) -> Optional[dict]:
        return self.coll.docs.get(f"run|{self.day}")

    def _send(self, owner, payload):
        self.sends.append((owner, copy.deepcopy(payload), copy.deepcopy(self.run_doc())))
        if isinstance(self.answer, Exception):
            raise self.answer
        return dict(self.answer)

    # ── one pass ─────────────────────────────────────────────────────────────────────────────────────────────
    def tick(self, hms: str, *, luk_reads=None, bars_t=None, facts=None, reread=(), leader=(), potent=(), pending=(),
             gg_since=None, gg_setups=None, pots=(), quotes=None, faults=(), empty=(), wall=None, elapsed=ELAPSED,
             gg_ran=True, write=True) -> dict:
        """Store what the two passes would have stored at `hms`, then run the watch. `faults` / `empty` name feeds that
        cannot be read / hold nothing on this pass; `write` False = the same stored docs again (a replayed tick)."""
        now = self.at(hms)
        gg_now = now - timedelta(seconds=5)
        if write:
            self._store_luk(now, luk_reads or {}, bars_t or {}, facts, reread, leader, potent, pending, empty)
            self._store_gg(gg_now, gg_since or {}, gg_setups or {}, pots, empty, gg_ran)
        rows = {s: quote_row(px, self.at(t)) for s, (px, t) in (quotes or {}).items()}
        broken = {"luk_setups": self.luk.coll(GS.READS), "luk_list": self.luk.screens, "gg_list": self.gg.coll(GS.READS),
                  "gg_potentials": self.gg.coll(GS.POTENTIALS), "events": self.coll}
        with contextlib.ExitStack() as cm:
            cm.enter_context(mock.patch.object(socket, "socket", refuse))
            for k, v in self.settings.items():
                cm.enter_context(mock.patch.object(WC, k, v))
            for f in faults:
                broken[f].fail = True
                cm.callback(setattr, broken[f], "fail", False)
            self.last = SWR.after_pass(self.luk, now, self.session, rows=rows, elapsed=lambda: elapsed, gg=self.gg,
                                       coll=self.coll, send=self.sender, owner=OWNER, boot=self.boot,
                                       wall=wall if wall is not None else now + timedelta(seconds=elapsed))
        return self.last

    def _store_luk(self, now, luk_reads, bars_t, facts, reread, leader, potent, pending, empty):
        settled = (now - timedelta(seconds=30)).strftime(STAMP)
        t5 = CL.settled_t5(now)
        for sym, setups in ({} if "luk_setups" in empty else luk_reads).items():
            t = bars_t.get(sym) or {"1m": settled, "5m": t5}
            setups = {k: dict(r, as_of_bar_t=r.get("as_of_bar_t") or t["1m"]) for k, r in setups.items()}
            body = {"setups": setups, "facts": FACTS if facts is None else facts.get(sym, {}),
                    "as_of_bar_t1": t["1m"], "as_of_bar_t5": t["5m"]}
            if sym in reread:
                body["refresh_only"] = True
            self.luk.upsert_read(self.session, sym, body, now=now)

        def rows(names):
            return [] if "luk_list" in empty else [{"symbol": s, "daily_pending": s in pending} for s in names]
        self.luk.upsert_screens(self.session, now, {"premarket": [], "leader": rows(leader), "potent": rows(potent)})

    def _store_gg(self, gg_now, since, setups, pots, empty, ran):
        if not ran:
            return
        if "gg_list" in empty:
            self.gg.coll(GS.READS).docs.clear()
        else:
            for sym, d in since.items():
                self.gg.upsert_read(self.session, sym, {"listed": {"since": d}, "setups": setups.get(sym) or {}}, now=gg_now)
        c = self.gg.coll(GS.POTENTIALS)
        if "gg_potentials" in empty:
            c.docs.clear()
        for p in () if "gg_potentials" in empty else pots:
            sym, setup, kind = p[:3]
            over = p[3] if len(p) > 3 else {}
            _id = GS.potential_key(self.session, sym, setup)
            old = c.docs.get(_id) or {"first_seen_et": gg_now.strftime("%H:%M"), "first_seen_mode": "normal"}
            c.docs[_id] = dict(old, _id=_id, date=self.day, symbol=sym, setup=setup, frame="5m",
                               last={"at": gg_now, "state": "forming" if kind else "invalid", "kind": kind,
                                     "trigger": 3.4, "stop": 3.28, "bar_t": CL.settled_t5(gg_now)}, **over)
        self.gg.record_pass(self.session, gg_now, {"status": "ok"})


# ── the real detectors over synthetic minutes ────────────────────────────────────────────────────────────────────
def frames_of(bars: dict, now: datetime, *, hide=(), until: Optional[str] = None):
    """tests/test_luk_detectors.frames with minutes taken out: `hide` = close stamps not served yet, `until` = the
    last minute the name traded."""
    today = TD._today(bars, TD.OPEN_PX, {})
    close = today.index.tz_localize("UTC").tz_convert(ET) + pd.Timedelta(minutes=1)
    hm = close.strftime("%H:%M")
    keep = [t not in set(hide) and (until is None or t <= until) for t in hm]
    raw = pd.concat([TD._prior("flat"), today[keep]]).sort_index()
    by = {}
    for tf, rule in (("1m", "1min"), ("5m", "5min"), ("60m", "60min")):
        src = raw if tf != "60m" else raw[raw["session"] == "rth"]
        closed = GB.closed_only(resample_ohlcv(src, rule), now)
        by[tf] = GB.build_frame(closed, TD.D, "15min" if tf == "60m" else rule)
        by[tf].frame = tf
    return GB.Frames("TEST", TD.D, by, raw, primary="5m", slow="60m")


def _last(F, tf) -> Optional[str]:
    f = F.by[tf]
    return f.t[f.today[-1]] if len(f.today) else None


def replay(world: World, hms: str, names: dict, *, hide=None, until=None, **kw) -> dict:
    """One pass over `names` = {SYM: its minute bars}: the real detectors' reads, then the watch. The previous pass's
    latest closed 1-minute bar is the engine's 1-minute clock, as in the pass."""
    now, reads, stamps = world.at(hms), {}, {}
    for sym, bars in names.items():
        F = frames_of(bars, now, hide=(hide or {}).get(sym, ()), until=(until or {}).get(sym))
        reads[sym] = DT.read_all(F, FACTS, world.day, prev_through_1m=world.prev_t1)
        stamps[sym] = {"1m": _last(F, "1m"), "5m": _last(F, "5m")}
    out = world.tick(hms, luk_reads=reads, bars_t=stamps, leader=kw.pop("leader", tuple(names)), **kw)
    seen = [s["1m"] for s in stamps.values() if s["1m"]] + ([world.prev_t1] if world.prev_t1 else [])
    world.prev_t1 = max(seen) if seen else None
    return out
