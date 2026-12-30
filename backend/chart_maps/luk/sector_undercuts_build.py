"""🥇 Luk · ⤵️ Undercut subtab — the heavy read, in its own short process (2026-12-30, spec undercut-tab §3.2, §3.5, U2).

`python -m chart_maps.luk.sector_undercuts_build --scope long --as-of 2026-12-29` prints ONE JSON line on stdout and logs
on stderr. The API starts it (`sector_undercuts_view.cached_or_start`) because the read of ~1,000 names takes about half
a minute of work and the API is one process. No schedule, no stored result: the answer lives in the API's memory.

READS ONLY, each through its own engine, never a provider request:
  the stored Hot Sectors scan (`context_refresh.load_doc`) · saved daily bars (`sepa.short_term.bars.load`, one find) ·
  splits on file (`build.load_splits`) · stored room bands (`zone_store.load_latest`)
Every bar after `as_of` is cut first. A name whose last completed bar is not `as_of`, or whose bars carry a split or a
scale jump, or that is too short for the longest daily EMA, is listed as stale with its reason and has no state.

WHICH SECTORS LEAD is what Hot Sectors itself stored (its Leading and its Lagging list; "Mediocre" for the rest is our
word). The 5-day heat and the sector ETF against its two EMAs ride along as context. There is NO strength gate: the names
of a Mediocre sector carry their numbers and stay listed.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import logging
import math
import statistics
import sys
import time
from datetime import date
from typing import Optional

from chart_maps import ema_reads as ER
from chart_maps.gajjala.ledger import _D
from chart_maps.luk import constants as LC
from chart_maps.luk import sector_undercuts as SU
from chart_maps.luk import tier_boxes as TB
from chart_maps.luk import tiers as LT

log = logging.getLogger("chart_maps.luk.sector_undercuts_build")

SCOPES = {"long": tuple(LC.LUK_SECTOR_UC_TIERS), "lagging": (SU.LAG,)}
INDEX = "QQQ"
NO_SCAN = "Hot Sectors has no stored scan to read."
NO_STORE = "The store is not readable."
NO_TIERS = "Hot Sectors has not said which sectors lead."
NO_BARS = "The saved bars could not be read."


def legs() -> tuple:
    """The 5 / 10 / 21 sessions: the rotation tracker's own two and the one between them."""
    from rotation import tracker as RT
    return RT.WINDOW_FAST, LC.LUK_SECTOR_UC_MID_LEG, RT.WINDOW_SHORT


def _error(text: str, scope: str, as_of: date) -> dict:
    return {"error": text, "scope": scope, "as_of": as_of.isoformat()}


# ── one name ───────────────────────────────────────────────────────────────────────────────────────────────────
def _returns(closes) -> dict:
    from rotation import tracker as RT
    bars = [{"c": c} for c in closes[-(max(legs()) + 1):]]
    return {n: RT.trailing_return(bars, n) for n in legs()}


def _blocks(df, days, close: float) -> list:
    """The bullish order blocks wholly under the close and still intact, nearest first: `sd_liquidity.find_sweep` calls it
    intact AND no later bar traded under its low (the row says "not traded through since", so it must be so)."""
    from supply_demand import sd_liquidity as SL
    from supply_demand import smc
    out = []
    for o in smc.order_blocks(df, direction="bullish"):
        since = df.iloc[o["idx"] + 1:]
        if _D(o["hi"]) >= _D(close) or SL.find_sweep(since, o["lo"], o["hi"])["state"] != "intact":
            continue
        if len(since) and _D(since["low"].min()) < _D(o["lo"]):
            continue
        out.append({"lo": o["lo"], "hi": o["hi"], "day": days[o["idx"]].isoformat()})
    return sorted(out, key=lambda b: -b["hi"])


def read_name(meta, as_of: date, *, splits=None) -> dict:
    """The daily facts of one name, or {"stale": reason}. Pure given the saved frame."""
    from sepa.adr import adr_pct
    from sepa.short_term import bars as SB
    from supply_demand import amd, explosive
    reads = ER.reads_of_meta(meta, as_of, splits=splits)
    if reads[ER.DAILY]["state"] != "ok":
        return {"stale": reads[ER.DAILY]["reason"]}
    longest = max(ER.EMA_READ_SPANS)
    if reads[ER.DAILY]["order"] is None:
        return {"stale": f"history too short: {longest} completed sessions needed, {reads[ER.DAILY]['bars']} on file"}
    got = SB.closed(meta, as_of=as_of)
    df = got["closed"]
    days = [ts.date() for ts in df.index]
    closes, lows = [float(x) for x in df["close"]], [float(x) for x in df["low"]]
    weeks = SB.weeks(got)
    levels, nxt = SU.levels_before(days, closes, weeks), SU.next_levels(days, closes, lows, weeks)
    span = len(levels[SU.KINDS[0]])
    bars = [SU.Bar(d.isoformat(), c, lo) for d, c, lo in zip(days[-span:], closes[-span:], lows[-span:])]
    by_day = {b.day: b.close for b in bars}
    events = {k: SU.chain(bars, levels[k], fixed=k in SU.FIXED) for k in SU.KINDS}
    for kind, ev in events.items():
        if ev and ev["state"] != SU.BACK_LONG:
            ev.update(known_day=SU.known_day(kind, ev["undercut_day"], days, weeks), reclaim_close=by_day.get(ev["reclaim_day"]),
                      low_as_of=_D(ev["low"]) == _D(lows[-1]))
    then = {k: v[-SU.EVENT_SESSIONS] if len(v) >= SU.EVENT_SESSIONS else None for k, v in levels.items()}
    near = [dict(r, known_day=SU.known_day(r["kind"], None, days, weeks)) for r in SU.approaching(closes, nxt, then)]
    lo, hi = LC.LUK_TIER_EMAS
    vol = df["volume"].to_numpy(dtype=float)
    return {"close": closes[-1], "prev_close": closes[-2], "adr20": adr_pct(df), "reads": reads, "next": nxt,
            "daily": {**SU.daily_state(events, near), "events": events, "near": near},
            "own_tier": LT.tier_of(closes[-1], ER.ema_series(closes, lo)[-1], ER.ema_series(closes, hi)[-1]),
            "rvol": explosive._rvol(vol, len(vol) - 1, amd.VOL_REF_BARS),
            "obs": _blocks(df, days, closes[-1]), "_returns": _returns(closes)}


# ── the sectors ────────────────────────────────────────────────────────────────────────────────────────────────
def _heat(index: dict, sym: str, sector, industry) -> Optional[dict]:
    from rotation import heat as RH
    h = RH.read(sym, index, sector=sector, industry=industry, theme="")
    return None if h is None else {"group": h["group"], "tone": h["tone"], "window": h["heat_window"]}


def _ranks(values: dict) -> dict:
    """{name: 1 = the highest}; a name with no value has no rank."""
    known = sorted((k for k, v in values.items() if v is not None), key=lambda k: -values[k])
    return {k: i + 1 for i, k in enumerate(known)}


def _sectors(rows, tiers: dict, index: dict, frames: dict, splits: dict, as_of: date, sizes: dict) -> list:
    from rotation import tracker as RT
    names = [r["group"] for r in rows]
    fast, mid, slow = legs()
    by = {n: _ranks({r["group"]: r.get(f"rel_{n}d") for r in rows}) for n in (fast, slow)}
    etf = {name: TB.read_name(sym, frames.get(sym), as_of, splits=splits.get(sym))
           for name, sym in RT.SECTOR_ETF.items() if name in names}
    ten = _ranks({name: _returns(_closes(frames[e["symbol"]], as_of))[mid] for name, e in etf.items() if e["reason"] is None})
    out = []
    for name in names:
        e = etf.get(name) or {}
        heat = _heat(index, "", name, None)
        out.append({"name": name, "etf": RT.SECTOR_ETF.get(name), "tier": tiers[name], "heat": heat and heat["tone"],
                    "etf_tier": e.get("tier"), "weekly": (e.get("reads") or {}).get(ER.WEEKLY),
                    "rank_5": by[fast].get(name), "rank_10": ten.get(name), "rank_21": by[slow].get(name), "of": len(names),
                    "names_n": sizes.get(name, 0)})
    return out


def _closes(meta, as_of: date) -> list:
    from sepa.short_term import bars as SB
    return [float(x) for x in SB.closed(meta, as_of=as_of)["closed"]["close"]]


def _index_block(meta, as_of: date, splits) -> dict:
    d = ER.reads_of_meta(meta, as_of, splits=splits)[ER.DAILY]
    if d["state"] != "ok":
        return {"ok": False, "reason": d["reason"]}
    return {"ok": True, "reason": None, "order": (d["order"] or {}).get("text"),
            "side": {str(r["span"]): r["side"] for r in d["emas"]}}


# ── the entry ──────────────────────────────────────────────────────────────────────────────────────────────────
def _bands(symbols):
    from supply_demand import zone_store as ZS
    return ZS.load_latest(symbols)


def _slim_bands(bands) -> Optional[list]:
    """What the room rule reads of each stored band. None = no stored bands for the name; [] = stored, none there."""
    from supply_demand import alert_gates as AG
    return None if bands is None else [AG._slim(b) for b in bands if AG._valid_band(b)]


def _rotation():
    """The stored scan, None = none is stored. Raises when the store cannot be read: `load_doc` answers None to both."""
    from sepa import context_refresh as MC
    c = MC._coll()
    if c is None:
        raise RuntimeError("no store")
    doc = MC.load_doc(MC.ROTATION_ID, coll=c)
    if doc is None and c.find_one({"_id": MC.ROTATION_ID}, {"_id": 1}) is not None:     # raises on a fault
        raise RuntimeError("on file, not read")
    return doc


def build(scope: str, as_of: date, *, rotation_fn=None, frames_fn=None, splits_fn=None, bands_fn=None) -> dict:
    """The entry of one scope, or {"error": text}. Every read can be injected."""
    from rotation import heat as RH
    from rotation import tracker as RT
    scope = scope if scope in SCOPES else "long"
    try:
        doc = (rotation_fn or _rotation)()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("the stored scan was not read: %s", type(exc).__name__)
        return _error(NO_STORE, scope, as_of)
    payload = (doc or {}).get("payload") or {}
    members = (payload.get("members") or {}).get("by_symbol") or {}
    rows = [r for r in payload.get("sectors") or [] if r.get("group")]
    if not members or not rows:
        return _error(NO_SCAN, scope, as_of)
    leaders, laggards = payload.get("leaders"), payload.get("laggards")
    tiers = {r["group"]: SU.sector_tier(r["group"], leaders, laggards, rows) for r in rows}
    of = {s: (m.get("sector") or None) for s, m in members.items()}
    tier_of = {s: SU.sector_tier(x, leaders, laggards, rows) for s, x in of.items()}
    names = sorted(s for s, t in tier_of.items() if t in SCOPES[scope])
    if not names:
        return _error(NO_TIERS, scope, as_of)

    want = sorted(set(names) | set(RT.SECTOR_ETF.values()) | {INDEX})
    try:
        if frames_fn is None:
            from sepa.short_term.bars import load as frames_fn
        frames = frames_fn(want) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("saved bars not read: %s", type(exc).__name__)
        return _error(NO_BARS, scope, as_of)
    if not any(s in frames for s in names):
        return _error(NO_BARS, scope, as_of)
    try:
        if splits_fn is None:
            from sepa.short_term.build import load_splits as splits_fn
        splits, splits_read = splits_fn(want) or {}, True
    except Exception as exc:                                    # noqa: BLE001
        log.warning("splits not read: %s", type(exc).__name__)
        splits, splits_read = {}, False
    try:
        bands_day, docs = (bands_fn or _bands)(names)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("room bands not read: %s", type(exc).__name__)
        bands_day, docs = None, {}

    index = RH.build_index(payload)
    read = {s: read_name(frames.get(s), as_of, splits=splits.get(s)) for s in names}
    ok = {s: r for s, r in read.items() if "stale" not in r}
    market = _index_block(frames.get(INDEX), as_of, splits.get(INDEX))
    qqq = _returns(_closes(frames[INDEX], as_of)) if market["ok"] else dict.fromkeys(legs())
    median = {}
    for sector in {of[s] for s in ok}:
        for n in legs():
            vals = [r["_returns"][n] for s, r in ok.items() if of[s] == sector and r["_returns"][n] is not None]
            median[(sector, n)] = statistics.median(vals) if vals else None

    out = []
    for s in names:
        head = {"symbol": s, "sector": of[s], "tier": tier_of[s]}
        if s not in ok:
            out.append({**head, "stale": read[s]["stale"]})
            continue
        r = dict(ok[s])
        mine = r.pop("_returns")
        out.append({**head, "industry": _heat(index, s, of[s], members[s].get("industry")), **r,
                    "rs": [{"n": n, "vs_qqq": _minus(mine[n], qqq[n]), "vs_sector": _minus(mine[n], median[(of[s], n)])}
                           for n in legs()],
                    "bands": _slim_bands((docs.get(s) or {}).get("bands"))})
    sizes: dict = {}
    for x in of.values():
        sizes[x] = sizes.get(x, 0) + 1
    return {"as_of": as_of.isoformat(), "scope": scope, "built_at": time.time(),
            "rotation": {"as_of": str(payload.get("as_of") or "")[:10] or None, "built_at": (doc or {}).get("built_at_iso"),
                         "start": payload.get("start"),
                         "sampled": max((x.get("used") or 0 for x in (payload.get("sampled") or {}).values()), default=0)},
            "sectors": _sectors(rows, tiers, index, frames, splits, as_of, sizes),
            "counts": {"names": len(names), "stale": len(names) - len(ok), "no_sector": sizes.get(None, 0),
                       "tier_unknown": sum(1 for s, t in tier_of.items() if t is None and of[s]), "splits_read": splits_read},
            "qqq": market, "bands_day": bands_day.isoformat() if hasattr(bands_day, "isoformat") else bands_day, "rows": out,
            "elsewhere": {s: [of[s], tier_of[s]] for s in sorted(of) if tier_of[s] not in SCOPES[scope]}}


def _minus(a, b) -> Optional[float]:
    return None if a is None or b is None else a - b


def _plain(x):
    """JSON without NaN or infinity: a number that is not one is unknown."""
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, bool) or x is None or isinstance(x, (str, int)):
        return x
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    return v if math.isfinite(v) else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--scope", choices=sorted(SCOPES), required=True)
    p.add_argument("--as-of", type=date.fromisoformat, required=True)
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    t0 = time.time()
    with contextlib.redirect_stdout(sys.stderr):                # a stray print must not reach the one line below
        entry = build(a.scope, a.as_of)
        line = json.dumps(_plain(entry), allow_nan=False)
    log.info("%s names, %d bytes in %.1f s", (entry.get("counts") or {}).get("names"), len(line), time.time() - t0)
    print(line, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["SCOPES", "build", "main", "read_name", "legs"]
