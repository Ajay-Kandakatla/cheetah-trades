"""🌙 Gajjala's Watch — the FE fixture of the overnight strip (spec overnight_fix rev 2 §4.2 / §4.5, 2026-12-06).

Ajay 2026-12-06, verbatim: "Over night trading is enabled in US from tonight.. So Massive must be providing current date
too for us.." · "I am talking about Gajjala's watch list" · "fix those bugs..".

DETERMINISTIC: synthetic Friday minutes → THE engines (`bars.build_frames`, `build.tile_update`) → tile docs; synthetic
Massive overnight minutes → THE read (`night.read_one`) → night docs; then the REAL `payload.build` over an in-memory
store, twice. No network, no Mongo: the display-only sidecars that read OTHER stores (🎯 A+, 🏷️ tags, 🔢 float, 🚫 broker)
are served as their documented fault values. Output `{"at_night", "before_open"}`:
  * at_night    — Sun 2026-12-06 22:30:40 ET, the session to Mon is open: `night` ok, JEM (ok: chip + bars in the band),
                  ABTS (split scale: `🌙 {px} 🔀`, no bars), CIGL (split scale, no overnight print: NO chip);
  * before_open — Sun 19:30 ET, the session closed: `night_opens_sec` 1800, no `night`, rows as by day.

  python -m scripts.gajjala_watch_night_fixture_2026_12_06            # build + check, print the JSON
  python -m scripts.gajjala_watch_night_fixture_2026_12_06 --write    # … and write the JSON the FE tests read
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")
THU, FRI, SUN, MON = date(2026, 12, 3), date(2026, 12, 4), date(2026, 12, 6), date(2026, 12, 7)
AT_NIGHT = datetime(2026, 12, 6, 22, 30, 40, tzinfo=ET)
BEFORE_OPEN = datetime(2026, 12, 6, 19, 30, 0, tzinfo=ET)
OUT = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "__fixtures__"
       / "gajjala_watch_night_2026_12_06.json")


class Coll:
    """The smallest in-memory collection `payload.build` / `night` need (no network, no Mongo)."""

    def __init__(self, docs=None):
        self.docs = {d["_id"]: copy.deepcopy(d) for d in docs or []}

    @staticmethod
    def _match(d, q):
        for k, v in (q or {}).items():
            if isinstance(v, dict) and "$in" in v:
                if d.get(k) not in v["$in"]:
                    return False
            elif d.get(k) != v:
                return False
        return True

    def find(self, q=None, projection=None):
        return [copy.deepcopy(d) for d in self.docs.values() if self._match(d, q)]

    def find_one(self, q=None, projection=None):
        got = self.find(q)
        return got[0] if got else None


def at(d, hh, mm, ss=0):
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=ET)


def minutes(d, price, start=(4, 0), end=(20, 0)):
    """1-minute bars [start, end) ET, UTC-naive START index, the loader's session tags (daytrading.data)."""
    from daytrading import data as DT
    t0 = pd.Timestamp(datetime(d.year, d.month, d.day, *start), tz=ET)
    t1 = pd.Timestamp(datetime(d.year, d.month, d.day, *end), tz=ET)
    idx = pd.date_range(t0, t1, freq="1min", inclusive="left")
    rows = []
    for i, _ts in enumerate(idx):
        p = round(price(i), 4)
        rows.append({"open": p, "high": round(p * 1.004, 4), "low": round(p * 0.996, 4), "close": p,
                     "volume": float(1500 + (i * 41) % 1300)})
    df = pd.DataFrame(rows, index=idx.tz_convert("UTC").tz_localize(None))
    df["session"] = [DT._classify_session(ts) for ts in df.index]
    return df


def tile_doc(sym, price):
    from chart_maps.gajjala import bars as B
    from chart_maps.gajjala_watch import build as BLD
    from chart_maps.gajjala_watch import constants as C
    now = at(FRI, 20, 1, 30)
    fr = B.build_frames(sym, FRI, now, minutes(THU, price), minutes(FRI, price), rules=C.FRAMES)
    _f, upd = BLD.tile_update(sym, fr, FRI, now, "loaded")
    return {"_id": sym, **upd["$set"]}


def massive(td, anchor_close, night_price, t0, t1):
    """What `_fetch_massive_minute` hands back: the tile's anchor minute (at `anchor_close`) + overnight minutes."""
    from chart_maps.gajjala_watch import night as N
    a = N.anchor(td)
    frames = [minutes(FRI, lambda i: anchor_close, start=(19, 59), end=(20, 0))]
    if t0 is not None:
        span = int((t1 - t0).total_seconds() // 60)
        idx = pd.date_range(pd.Timestamp(t0), periods=span, freq="1min")
        rows = [{"open": night_price(i), "high": round(night_price(i) * 1.01, 4),
                 "low": round(night_price(i) * 0.99, 4), "close": night_price(i), "volume": float(900 + (i * 53) % 4000)}
                for i in range(span)]
        nd = pd.DataFrame(rows, index=idx.tz_convert("UTC").tz_localize(None))
        nd["session"] = "closed"
        frames.append(nd)
    df = pd.concat(frames).sort_index()
    assert df.index[0] == pd.Timestamp(a["start"]).tz_convert("UTC").tz_localize(None)
    return df


def build_db():
    from chart_maps.gajjala_watch import constants as C
    from chart_maps.gajjala_watch import night as N
    jem = tile_doc("JEM", lambda i: 1.14 + 0.03 * math.sin(i / 23.0))
    abts = tile_doc("ABTS", lambda i: 0.076 + 0.002 * math.sin(i / 31.0))
    cigl = tile_doc("CIGL", lambda i: 0.42 + 0.01 * math.sin(i / 17.0))
    win = N.window(AT_NIGHT)
    feeds = {
        "JEM": massive(jem, jem["frames"]["1m"]["bars"][-1]["c"], lambda i: round(1.5 + 0.0035 * i, 4),
                       at(SUN, 21, 0), at(SUN, 22, 29)),
        "ABTS": massive(abts, 1.672, lambda i: round(1.70 + 0.001 * (i % 9), 4), at(SUN, 21, 10), at(SUN, 22, 20)),
        "CIGL": massive(cigl, 6.30, None, None, None),
    }

    def fetch(sym, a, b, cb=None):
        return feeds[sym].copy()
    docs = [N.read_one(t["_id"], t, win, AT_NIGHT, fetch_fn=fetch) for t in (jem, abts, cigl)]
    assert [d["status"] for d in docs] == ["ok", "scale_mismatch", "no_prints"], [d["status"] for d in docs]
    t = AT_NIGHT.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    state = {"_id": N.STATE_ID, "trade_date": win["trade_date"].isoformat(), "started_at": t, "at": t, "ok_at": t,
             "n": 3, "n_traded": 2, "n_failed": 0}
    fri_at = at(FRI, 20, 1, 30).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    syms = ["JEM", "ABTS", "CIGL"]
    added = {s: (fri_at - timedelta(minutes=10 * (i + 1))).isoformat() + "+00:00" for i, s in enumerate(syms)}
    for d in (jem, abts, cigl):
        d.update(symbol=d["_id"], at=fri_at, loaded_at=fri_at)
    return {C.COLL_LIST: Coll([{"_id": C.LIST_DOC_ID, "symbols": syms, "added": added}]),
            C.COLL_TILES: Coll([jem, abts, cigl]), C.COLL_ALERTS: Coll(),
            C.COLL_STATE: Coll([{"_id": C.STATE_LATEST_ID, "at": fri_at, "n_names": 3, "n_read": 3}]),
            N.COLL_NIGHT: Coll(docs + [state])}


def sidecars_off():
    """The display-only sidecars that read OTHER stores → their documented fault values (no network, no Mongo)."""
    from chart_maps.gajjala_watch import payload as PL

    def broker_off(out, state_doc, siso):
        for r in out.get("rows") or []:
            r["broker_text"] = None
        out["broker"] = None
    PL.aplus_section = lambda names, siso, **k: {}
    PL._tags_section = lambda names, session, is_today: {}
    PL._float_section = lambda names, session, now, tags_by: {}
    PL._broker_section = broker_off


def build_payload() -> dict:
    sys.dont_write_bytecode = True
    os.environ.setdefault("GAJJALA_WATCH_ENABLED", "1")
    from chart_maps.gajjala_watch import payload as PL
    sidecars_off()
    db = build_db()
    out = {"at_night": PL.build(AT_NIGHT, db=copy.deepcopy(db)), "before_open": PL.build(BEFORE_OPEN, db=db)}
    return json.loads(json.dumps(out, default=str, allow_nan=False))


def check(out: dict) -> list:
    bad = []
    n, b = out["at_night"], out["before_open"]
    if n.get("state") != "ok" or (n.get("night") or {}).get("state") != "ok" or not n["info"].get("night_text"):
        bad.append(f"at_night board {n.get('state')} {n.get('night')}")
    if "night_opens_sec" in n:
        bad.append("at_night carries night_opens_sec")
    rows = {r["symbol"]: r for r in n.get("rows") or []}
    jem, abts, cigl = rows.get("JEM") or {}, rows.get("ABTS") or {}, rows.get("CIGL") or {}
    if (jem.get("night") or {}).get("state") != "ok" or (jem.get("night") or {}).get("pct") is None:
        bad.append(f"JEM chip {jem.get('night')}")
    for f in jem.get("frames") or []:
        if not any(x.get("kind") == "night" for x in (f.get("axis") or {}).get("shade") or []):
            bad.append(f"JEM {f.get('tf')} has no night band")
        if not any(x.get("s") == "night" for x in f["tile"]["bars"]) and f["tf"] == "1m":
            bad.append("JEM 1m has no night bar")
    if (abts.get("night") or {}).get("state") != "scale" or not str(abts["night"].get("text", "")).endswith("🔀"):
        bad.append(f"ABTS chip {abts.get('night')}")
    if any(x.get("kind") == "night" for f in abts.get("frames") or [] for x in (f.get("axis") or {}).get("shade") or []):
        bad.append("ABTS was merged")
    if "night" in cigl:
        bad.append("CIGL carries a chip")
    if b.get("night_opens_sec") != 1800 or "night" in b or "night_text" in b.get("info", {}):
        bad.append(f"before_open {b.get('night_opens_sec')} {b.get('night')}")
    if b.get("next_window_sec") != 30600:
        bad.append(f"before_open next_window_sec {b.get('next_window_sec')}")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="scripts.gajjala_watch_night_fixture_2026_12_06",
                                 description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help=f"write {OUT.name} for the FE tests")
    args = ap.parse_args(argv)
    out = build_payload()
    bad = check(out)
    if bad:
        print("FIXTURE PROBLEMS:", *bad, sep="\n  ", file=sys.stderr)
        return 1
    text = json.dumps(out, ensure_ascii=False)
    if args.write:
        OUT.write_text(text + "\n", encoding="utf-8")
        print("wrote", OUT, file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
