"""🔌 `get_entry_context(symbol, strategy, setup="")` — everything stored about one name's entry, read-only
(spec mcp-ctx 2026-12-24 §2.3).

Sections, each `{status: ok|no_data, …}`:
  setups       the scanner's read doc of today, as stored (gajjala_reads / luk_reads / luk_short_reads); a Luk row
               serves the board's own `state` + history words (2026-12-25), the stored state = `native_state`
  daily        last CLOSED daily bar by `bars_ro` rule 6 (+ `closed_basis`), a partial bar apart, EMA 9/21/50/150,
               their slopes, close vs each, the ordering in words
  weekly       completed week (EMA 9/21 through it) and the developing week apart
  relative_strength  returns over the dual-momentum LOOKBACKS for the name, SPY, QQQ and the sector ETF, cut to one
               common last date, + the stored `rs_rank`
  levels       `key_levels.closed_levels` on the rule-6 frame (cut again at the levels session) + the zone record
  liquidity    `sepa.adr.liquidity_check` on closed bars; `session_volume` as stored (Luk stores none)
  last_bars    the last LAST_BARS_N stored closed intraday bars of each served frame
  stop_touch   per setup: did a stored 5-minute bar that OPENED at or after the entry bar's close reach the stop of
               THAT entry's own stored A+ plan (long = low ≤ stop, short = high ≥ stop)
  events_today this symbol's event ids today (`events.read`)
  quote        null: no quote source in this server

Bars come only through `prices.cached_frame_meta` (`bars_ro`); never `load_prices`, `closed_daily_frame`,
`history_for_symbol` or `earnings_watch`. A pure reader: no envelope, no lock, no log.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
TOOL = "get_entry_context"
STRATEGIES = ("gajjala", "luk_long", "luk_short", "stockfessor")
LAST_BARS_N = 12                        # MINE (spec §7 #7: "12 bars in last_bars")
EVENTS_LIMIT = 100                      # = the list_signal_events limit ceiling (spec §2.2 "limit 1..100")

NOT_READ_REASON = "not read by this scanner today — not a no-signal"
NO_SETUP_READ = "this setup has no stored read for the name today — not a no-signal"
SF_NOT_STORED = "Stock Fessor stores no reads (its pass has never run on schedule)"
NO_ENTRY_BAR = "no entry bar on this card"
NOT_HISTORY = "the entry bar is inside the session, or nothing triggered"
REFORMED = "the card re-formed; no open entry"
PLAN_NOT_OK = "the entry's plan is not usable ({state})"
NO_ENTRY_PLAN = "no stored A+ plan for this entry bar (a later cycle of this card; its plan is not stored)"
NOT_REACHED = "the stored 5-minute bars do not reach back to the entry"
NO_5M_BARS = "the read stores no 5-minute bars"
NO_BAR_AFTER_ENTRY = "no stored 5-minute bar after the entry bar yet"
TOUCH_BASIS_LONG = "a stored 5-minute bar that opened at or after the entry bar's close traded at or below the stop"
TOUCH_BASIS_SHORT = "a stored 5-minute bar that opened at or after the entry bar's close traded at or above the stop"
DISAGREE_NOTE = "{setup}: the scanner says {scanner}, the stored bars say {bars} — both are shown"
QUOTE_REASON = "no quote source in this server"
LUK_NO_SESSION_VOL = "Luk stores no session volume"
NO_SESSION_VOL = "no session volume stored for this name today"
NO_SECTOR = "sector unknown in the company store"
NO_SECTOR_ETF = "no sector ETF mapped for this sector (rotation.tracker.SECTOR_ETF)"
NO_RS_RANK = "no SEPA scan row stored for this name"
RS_BASIS = "vs the scan universe"
COMMON_DATE_NOTE = "returns run through {d}: the earliest last closed bar among the name and its benchmarks"
NO_ZONES = "no zone record stored for this name"
NO_FRAME_BARS = "the read stores no {frame} bars"
EVENTS_UNAVAILABLE = "the event reader is unavailable"
EVENTS_MORE_NOTE = "more events today than one page; list_signal_events serves the rest"
TRIM_NOTE = "cut to fit the reply cap: {what}"


def _result(status: str, *, data=None, coverage=None, freshness=None, source=None, notes=None, null_reasons=None,
            error=None) -> dict:
    return {"status": status, "data": data, "coverage": coverage, "freshness": freshness, "source": source,
            "notes": list(notes or []), "null_reasons": dict(null_reasons or {}), "error": error}


def _bad(code: str, message: str):
    from mcp_rs import tools as T
    return T.BadArgument(code, message)


class _NR:
    """null_reasons with the list rule (§2.0 rule 3): one entry per field path; different reasons on one path → a list
    of {reason, n}."""

    def __init__(self):
        self.d: dict = {}

    def add(self, path: str, reason: str) -> None:
        self.d.setdefault(path, {})
        self.d[path][reason] = self.d[path].get(reason, 0) + 1

    def __setitem__(self, path: str, reason: str) -> None:
        self.add(path, reason)

    def out(self) -> dict:
        res = {}
        for p, rs in self.d.items():
            res[p] = next(iter(rs)) if len(rs) == 1 else [{"reason": r, "n": n} for r, n in rs.items()]
        return res


def _utc(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)
    if isinstance(v, str) and v.strip():
        try:
            d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    return None


def _iso(v) -> Optional[str]:
    d = _utc(v)
    return d.isoformat() if d else None


def _now(now) -> datetime:
    d = _utc(now)
    return d if d is not None else datetime.now(timezone.utc)


# ── the strategy's stores ─────────────────────────────────────────────────────────────────────────────────────────
def _side(strategy: str) -> str:
    return "short" if strategy == "luk_short" else "long"


def _setups_of(strategy: str) -> tuple:
    if strategy == "gajjala":
        from chart_maps.gajjala import constants as GC
        return tuple(GC.SETUPS)
    from chart_maps.luk import constants as LC
    if strategy == "luk_long":
        return tuple(LC.SETUPS)
    if strategy == "luk_short":
        return tuple(LC.LUK_SHORT_SETUPS)
    return ()


def _colls(strategy: str) -> dict:
    """{reads, alerts, passes, variant} physical names of the strategy (None for Stock Fessor's reads / alerts)."""
    from chart_maps.gajjala import store as GS
    if strategy == "gajjala":
        return {"reads": GS.READS, "alerts": GS.ALERTS, "passes": GS.PASSES, "variant": None}
    from chart_maps.luk import store as LS
    from chart_maps.luk.variant import LUK
    if strategy == "luk_long":
        return {"reads": LS.READS, "alerts": LS.ALERTS, "passes": LS.PASSES, "variant": LUK}
    if strategy == "luk_short":
        return {"reads": LS.SHORT_READS, "alerts": LS.SHORT_ALERTS, "passes": LS.PASSES, "variant": LUK}
    return {"reads": None, "alerts": None, "passes": None, "variant": None}


def _bars_through(strategy: str, pass_doc: dict) -> Optional[str]:
    """The pass's newest 5-minute label: Gajjala `bars_through_et`, Luk `bars_through.t5_et` (never `t1_et`)."""
    if strategy == "gajjala":
        return pass_doc.get("bars_through_et")
    bt = pass_doc.get("bars_through")
    return bt.get("t5_et") if isinstance(bt, dict) else None


def _tile_bars(doc: dict, frame: str) -> Optional[list]:
    tile = doc.get("tile") if isinstance(doc.get("tile"), dict) else {}
    key = {"5m": "bars5", "15m": "bars15"}.get(frame)
    if key is None:
        return None
    bars = tile.get(key)
    return [b for b in bars if isinstance(b, dict) and isinstance(b.get("t"), str)] if isinstance(bars, list) else None


# ── sections ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _luk_served(doc: dict, read: dict, nr: _NR) -> dict:
    """2026-12-25 — a Luk row as `list_setups` serves its card: luk.tab's own state and history words over the read's
    session (one rule, luk.alerts.outside_rth), beside the stored state."""
    from chart_maps.luk import tab as LT
    text = LT.history_text(read, doc.get("date"))
    if text is None:
        nr["setups[].history_text"] = NOT_HISTORY
    return {"state": LT.served_state(read, doc.get("date")), "native_state": read.get("state"),
            "history_only": text is not None, "history_text": text}


def _setup_rows(strategy: str, doc: dict, want: list, nr: _NR) -> list:
    from mcp_rs import fresh as F
    side = _side(strategy)
    out = []
    setups = doc.get("setups") if isinstance(doc.get("setups"), dict) else {}
    for s in want:
        r = setups.get(s)
        if not isinstance(r, dict):
            continue
        frame = r.get("frame") or "5m"
        ebt = r.get("entry_bar_t")
        entry = dict(t=ebt, **F.bar_times(ebt, frame)) if ebt else None
        if entry is None:
            nr["setups[].entry_bar"] = NO_ENTRY_BAR
        as_of_t = r.get("as_of_bar_t") or doc.get("as_of_bar_t5")
        as_of = dict(t=as_of_t, **F.bar_times(as_of_t, frame)) if as_of_t else None
        if as_of is None:
            nr["setups[].as_of_bar"] = "the read stores no as-of bar"
        out.append({"setup": s, "state": r.get("state"), "reason": r.get("reason"), "frame": r.get("frame"),
                    "plan": F.plan(r.get("trigger"), r.get("stop"), r.get("side") or side),
                    "entry_bar": entry, "criteria": list(r.get("criteria") or []),
                    "missed": list(r.get("missed") or []), "unjudged": list(r.get("unjudged") or []),
                    "as_of_bar": as_of})
        if strategy in ("luk_long", "luk_short"):
            out[-1].update(_luk_served(doc, r, nr))
    return out


def _alert_rows(rdb, strategy: str, session_iso: str, sym: str) -> list:
    c = _colls(strategy)
    if not c["alerts"]:
        return []
    return [d for d in rdb[c["alerts"]].find({"date": session_iso, "symbol": sym}) if isinstance(d, dict)]


def _entry_plan(strategy: str, alerts: list, session_iso: str, sym: str, setup: str, entry_bar_t: str):
    """The stored A+ plan of THIS entry: the setup's alert row (claim / shadow id, `#…` copies too) whose
    `entry_bar_t` is the read's entry bar. → (row | None)."""
    from chart_maps.gajjala import alerts as GA
    var = _colls(strategy)["variant"]
    bases = [GA.claim_key(session_iso, sym, setup, var), GA.shadow_key(session_iso, sym, setup, var)]
    hits = []
    for a in alerts:
        aid = str(a.get("_id") or "")
        if not any(aid == b or aid.startswith(b + "#") for b in bases):
            continue
        if a.get("setup") not in (None, setup) or a.get("entry_bar_t") != entry_bar_t:
            continue
        hits.append(a)
    hits.sort(key=lambda a: ("#" in str(a.get("_id")), str(a.get("_id")).startswith("SHADOW:"), str(a.get("_id"))))
    return hits[0] if hits else None


def stop_touch(*, side: str, plan: dict, entry_bar_t: Optional[str], bars5: Optional[list]) -> dict:
    """{touched, first_touch_bar, bars_checked, basis, reason}. PURE. Bars that OPENED at or after the entry bar's
    close: open = close label − 5 min (alerts.FRAME_MINUTES), so a bar counts when its label ≥ entry close + 5 min —
    the entry bar itself never counts. Long = low ≤ stop; short = high ≥ stop. `bars_checked` counts only bars with
    a usable low (long) / high (short); with none, touched is null (NO_BAR_AFTER_ENTRY), never False."""
    from chart_maps.gajjala import alerts as GA
    out = {"touched": None, "first_touch_bar": None, "bars_checked": 0, "basis": None, "reason": None}
    entry_close = GA.bar_close_et(entry_bar_t) if entry_bar_t else None
    if entry_close is None:
        out["reason"] = NO_ENTRY_BAR
        return out
    if not isinstance(plan, dict) or plan.get("state") != "ok":
        out["reason"] = PLAN_NOT_OK.format(state=(plan or {}).get("state", "missing"))
        return out
    if not bars5:
        out["reason"] = NO_5M_BARS
        return out
    step = timedelta(minutes=int(GA.FRAME_MINUTES["5m"]))
    stamped = [(GA.bar_close_et(b.get("t")), b) for b in bars5]
    stamped = [(t, b) for t, b in stamped if t is not None]
    if not stamped or stamped[0][0] > entry_close + step:
        out["reason"] = NOT_REACHED
        return out
    stop = float(plan["stop"])
    after = [(t, b) for t, b in stamped if t - step >= entry_close]
    usable = []
    for t, b in after:
        px = b.get("h") if side == "short" else b.get("l")
        if isinstance(px, bool) or not isinstance(px, (int, float)) or px != px:
            continue
        usable.append((b, float(px)))
    out["bars_checked"] = len(usable)
    if not usable:
        out["reason"] = NO_BAR_AFTER_ENTRY
        return out
    out["basis"] = TOUCH_BASIS_SHORT if side == "short" else TOUCH_BASIS_LONG
    for b, px in usable:
        hit = px >= stop if side == "short" else px <= stop
        if hit:
            out["touched"] = True
            out["first_touch_bar"] = {"t": b.get("t"), "o": b.get("o"), "h": b.get("h"), "l": b.get("l"),
                                      "c": b.get("c"), "s": b.get("s")}
            return out
    out["touched"] = False
    return out


def _stop_touch_section(strategy: str, doc: Optional[dict], rows: list, alerts: list, session_iso: str, sym: str,
                        nr: _NR, notes: list) -> dict:
    from mcp_rs import fresh as F
    if doc is None or not rows:
        return {"status": "no_data", "reason": NOT_READ_REASON, "by_setup": {}}
    side = _side(strategy)
    bars5 = _tile_bars(doc, "5m")
    stopped_today = doc.get("stopped_today") if isinstance(doc.get("stopped_today"), dict) else {}
    out = {}
    for r in rows:
        s = r["setup"]
        ebt = (r.get("entry_bar") or {}).get("t")
        scanner_state = r.get("native_state", r.get("state"))         # the scanner's own word, as stored
        item = {"scanner_state": scanner_state, "scanner_stopped": scanner_state == "stopped", "plan": None,
                "plan_basis": None}
        if not ebt:
            t = stop_touch(side=side, plan={}, entry_bar_t=None, bars5=bars5)
            if s in stopped_today:
                t["reason"] = REFORMED
            item.update(t)
            nr["stop_touch.by_setup.*.plan"] = t["reason"]
        else:
            a = _entry_plan(strategy, alerts, session_iso, sym, s, ebt)
            if a is None:
                item.update(touched=None, first_touch_bar=None, bars_checked=0, basis=None, reason=NO_ENTRY_PLAN)
                nr["stop_touch.by_setup.*.plan"] = NO_ENTRY_PLAN
            else:
                p = F.plan(a.get("trigger"), a.get("stop"), a.get("side") or side)
                item.update(plan=p, plan_basis="aplus_alert", plan_source={"collection": _colls(strategy)["alerts"],
                                                                           "id": a.get("_id")})
                item.update(stop_touch(side=side, plan=p, entry_bar_t=ebt, bars5=bars5))
        if item.get("touched") is None:
            nr["stop_touch.by_setup.*.touched"] = item.get("reason")
        if item.get("first_touch_bar") is None:
            nr["stop_touch.by_setup.*.first_touch_bar"] = item.get("reason") or "no stored bar reached the stop"
        if item.get("touched") is not None and bool(item["touched"]) != bool(item["scanner_stopped"]):
            notes.append(DISAGREE_NOTE.format(setup=s, scanner=scanner_state,
                                              bars="touched" if item["touched"] else "not touched"))
        out[s] = item
    return {"status": "ok", "by_setup": out}


def _last_bars(doc: Optional[dict], rows: list, nr: _NR) -> dict:
    if doc is None:
        return {"status": "no_data", "reason": NOT_READ_REASON, "frames": {}}
    frames = []
    for r in rows:
        f = r.get("frame") or "5m"
        if f not in frames:
            frames.append(f)
    if not frames:
        frames = ["5m"]
    out = {}
    for f in frames:
        bars = _tile_bars(doc, f)
        if bars is None:
            out[f] = None
            nr[f"last_bars.frames.{f}"] = NO_FRAME_BARS.format(frame=f)
            continue
        out[f] = [{k: b.get(k) for k in ("t", "o", "h", "l", "c", "v", "s")} for b in bars[-LAST_BARS_N:]]
    return {"status": "ok", "frames": out, "n_max": LAST_BARS_N}


def _daily(sp: dict, nr: _NR) -> dict:
    from mcp_rs import bars_ro as BR
    if not sp.get("ok"):
        return {"status": "no_data", "reason": sp.get("status_reason")}
    closed = sp["closed"]
    last = BR.last_closed_bar(sp)
    if last is None:
        nr["daily.last_closed_bar"] = sp.get("reason") or BR.NO_HISTORY_REASON
    if sp.get("partial") is None:
        nr["daily.partial_bar"] = "the last stored bar passed the closed-bar rule"
    out = {"status": "ok", "last_closed_bar": last, "partial_bar": sp.get("partial"),
           "bars_n": int(len(closed)), "cached_at": BR.iso_epoch(sp.get("cached_at"))}
    out.update(BR.ema_block(closed, nr, "daily"))
    return out


def _weekly(sp: dict, today: date, nr: _NR) -> dict:
    from mcp_rs import bars_ro as BR
    if not sp.get("ok"):
        return {"status": "no_data", "reason": sp.get("status_reason")}
    out = {"status": "ok"}
    out.update(BR.weekly_block(sp["closed"], today, nr, "weekly"))
    return out


def _rs(rdb, sym: str, sp: dict, nr: _NR, notes: list) -> dict:
    from mcp_rs import bars_ro as BR
    from rotation.tracker import SECTOR_ETF
    if not sp.get("ok"):
        return {"status": "no_data", "reason": sp.get("status_reason")}
    co = rdb["companies"].find_one({"symbol": sym}, {"sector": 1}) or {}
    sector = co.get("sector") if isinstance(co.get("sector"), str) and co.get("sector") else None
    etf = SECTOR_ETF.get(sector) if sector else None
    if sector is None:
        nr["relative_strength.sector"] = NO_SECTOR
    if etf is None:
        nr["relative_strength.sector_etf"] = NO_SECTOR if sector is None else NO_SECTOR_ETF
    bench = {"SPY": "SPY", "QQQ": "QQQ"}
    if etf:
        bench["sector_etf"] = etf
    frames = {"symbol": sp["closed"]}
    missing = {}
    for k, s in bench.items():
        b = BR.load_split(s)
        frames[k] = b["closed"] if b.get("ok") else None
        if not b.get("ok"):
            missing[k] = b.get("status_reason")
    rc = BR.returns_on_common_date(frames)
    rets = {}
    for label, n in rc["lookbacks"].items():
        row = {"sessions": n}
        vals = rc["returns"].get(label, {})
        row.update({k: vals.get(k) for k in frames})
        for k in bench:
            a, b = vals.get("symbol"), vals.get(k)
            row[f"vs_{k.lower()}_pts"] = None if a is None or b is None else round(a - b, 2)
        rets[label] = row
    for k, why in missing.items():
        nr[f"relative_strength.returns.*.{k}"] = why
    if rc["common_last_date"]:
        notes.append(COMMON_DATE_NOTE.format(d=rc["common_last_date"]))
    snap = rdb["candidate_snapshots"].find({"symbol": sym}, {"rs_rank": 1, "generated_at": 1, "date_et": 1},
                                           sort=[("generated_at", -1)], limit=1)
    snap = snap[0] if snap else None
    rank = None
    if snap is None or snap.get("rs_rank") is None:
        nr["relative_strength.rs_rank"] = NO_RS_RANK
    else:
        ga = snap.get("generated_at")
        rank = {"value": snap.get("rs_rank"), "basis": RS_BASIS, "scan_date_et": snap.get("date_et"),
                "scan_at": BR.iso_epoch(ga) if isinstance(ga, (int, float)) else _iso(ga)}
    return {"status": "ok", "common_last_date": rc["common_last_date"], "sector": sector, "sector_etf": etf,
            "returns": rets, "rs_rank": rank, "benchmarks": {k: v for k, v in bench.items()}, "computed_by": "mcp"}


def _levels(rdb, sym: str, sp: dict, now: datetime, nr: _NR) -> dict:
    from supply_demand import key_levels as KL
    from supply_demand import zone_store as ZS
    today_et = now.astimezone(ET).date()
    zday, zdocs = ZS.load_latest([sym], coll=rdb[ZS.COLL], today=today_et)
    z = zdocs.get(sym) if isinstance(zdocs, dict) else None
    zones = None
    if isinstance(z, dict):
        zones = {"date": zday.isoformat() if zday else z.get("date"), "bands": list(z.get("bands") or []),
                 "atr14": z.get("atr14"), "prev_close": z.get("prev_close"), "high_252": z.get("high_252"),
                 "computed_at": z.get("computed_at")}
    else:
        nr["levels.zones"] = NO_ZONES
    if not sp.get("ok"):
        return {"status": "no_data", "reason": sp.get("status_reason"), "zones": zones}
    session = KL.levels_session(now)
    closed = ZS.drop_today(sp["closed"], session)
    kl = KL.closed_levels(sym, None, frame="daily", session=session, closed=closed)
    if kl.get("ref_close") is None:
        nr["levels.ref_close"] = kl.get("stale_note") or "no closed daily bar"
    if kl.get("last_date") is None:
        nr["levels.last_date"] = kl.get("stale_note") or "no closed daily bar"
    if kl.get("stale_note") is None:
        nr["levels.stale_note"] = "the closed bars reach the prior market day"
    return {"status": "ok", "session": session.isoformat(), "levels": kl.get("levels") or [],
            "ref_close": kl.get("ref_close"), "last_date": kl.get("last_date"), "stale_note": kl.get("stale_note"),
            "zones": zones}


def _session_volume(rdb, strategy: str, session_iso: str, sym: str, nr: _NR) -> Optional[dict]:
    if strategy in ("luk_long", "luk_short"):
        nr["liquidity.session_volume"] = LUK_NO_SESSION_VOL
        return None
    if strategy != "gajjala":
        nr["liquidity.session_volume"] = NO_SESSION_VOL
        return None
    from chart_maps.gajjala import store as GS
    best = None
    for d in rdb[GS.POTENTIALS].find({"date": session_iso, "symbol": sym}, {"last": 1, "_id": 1}):
        last = d.get("last") if isinstance(d.get("last"), dict) else {}
        v, at = last.get("session_volume"), _utc(last.get("at"))
        if isinstance(v, (int, float)) and not isinstance(v, bool) and at is not None:
            if best is None or at > best["as_of_dt"]:
                best = {"value": float(v), "source": f"{GS.POTENTIALS}.last.session_volume", "as_of_dt": at,
                        "id": d.get("_id")}
    if best is None:
        s = rdb[GS.SCAN].find_one({"_id": f"{session_iso}|{sym}"}, {"last": 1, "at": 1}) or {}
        last = s.get("last") if isinstance(s.get("last"), dict) else {}
        v = last.get("volume")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            best = {"value": float(v), "source": f"{GS.SCAN}.last.volume", "as_of_dt": _utc(s.get("at"))}
    if best is None:
        nr["liquidity.session_volume"] = NO_SESSION_VOL
        return None
    dt = best.pop("as_of_dt")
    best.pop("id", None)
    best["as_of"] = dt.isoformat() if dt else None
    return best


def _events_today(rdb, now: datetime, strategy: str, session_iso: str, sym: str, notes: list, nr: _NR) -> dict:
    try:
        from mcp_rs import events as EV
        res = EV.read(rdb, now, {"since": session_iso, "strategy": strategy, "symbol": sym, "limit": EVENTS_LIMIT})
    except Exception:                                               # noqa: BLE001 — a section, never the whole call
        nr["events_today.ids"] = EVENTS_UNAVAILABLE
        return {"status": "no_data", "reason": EVENTS_UNAVAILABLE, "ids": None}
    data = res.get("data") if isinstance(res, dict) and isinstance(res.get("data"), dict) else {}
    evs = data.get("events") if isinstance(data.get("events"), list) else []
    ids = [e.get("event_id") for e in evs if isinstance(e, dict) and e.get("event_id")]
    page = data.get("page") if isinstance(data.get("page"), dict) else {}
    if page.get("has_more"):
        notes.append(EVENTS_MORE_NOTE)
    st = res.get("status") if isinstance(res, dict) else None
    return {"status": "ok" if ids else "no_data", "ids": ids, "source_status": st,
            "next_cursor": page.get("next_cursor")}


def _fit(data: dict, notes: list) -> dict:
    """The data cap (envelope.DATA_CAP_BYTES): cut the bulkiest stored lists first, saying so."""
    from mcp_rs import envelope as E
    if E.size_of(E.scrub(data)) <= E.DATA_CAP_BYTES:
        return data
    z = (data.get("levels") or {}).get("zones")
    if isinstance(z, dict) and z.get("bands"):
        z["bands_n"], z["bands"] = len(z["bands"]), []
        notes.append(TRIM_NOTE.format(what="zone bands (get_ticker_context serves them)"))
    if E.size_of(E.scrub(data)) <= E.DATA_CAP_BYTES:
        return data
    for r in (data.get("setups") or {}).get("rows") or []:
        r["criteria"] = [{"key": c.get("key"), "ok": c.get("ok")} for c in r.get("criteria") or []
                         if isinstance(c, dict)]
    notes.append(TRIM_NOTE.format(what="criteria text (keys and verdicts kept)"))
    if E.size_of(E.scrub(data)) <= E.DATA_CAP_BYTES:
        return data
    lb = data.get("last_bars") or {}
    for f, bars in (lb.get("frames") or {}).items():
        if isinstance(bars, list):
            lb["frames"][f] = bars[-3:]
    notes.append(TRIM_NOTE.format(what="last_bars (the last 3 kept)"))
    return data


# ── the reader ────────────────────────────────────────────────────────────────────────────────────────────────────
def read(rdb, now: datetime, args: dict) -> dict:
    """The `get_entry_context` reader (frozen interface §6)."""
    from mcp_rs import bars_ro as BR
    from mcp_rs import envelope as E
    from mcp_rs import fresh as F
    from mcp_rs import tools as T
    args = args if isinstance(args, dict) else {}
    sym = T._check_symbol(args.get("symbol", T._MISSING))
    strategy = args.get("strategy")
    if not isinstance(strategy, str) or strategy not in STRATEGIES:
        raise _bad("unknown_strategy", "strategy must be one of " + ", ".join(STRATEGIES))
    setup = args.get("setup") or ""
    if not isinstance(setup, str):
        raise _bad("bad_type", "setup must be a string")
    known = _setups_of(strategy)
    if setup and setup not in known:
        raise _bad("unknown_setup", "setup must be one of " + (", ".join(known) or "(none: Stock Fessor)"))
    now = _now(now)
    session_iso = now.astimezone(ET).date().isoformat()
    today_et = now.astimezone(ET).date()
    nr, notes = _NR(), []
    c = _colls(strategy)

    # setups (the read doc of today)
    doc = None
    if c["reads"]:
        doc = rdb[c["reads"]].find_one({"_id": f"{session_iso}|{sym}"})
        doc = doc if isinstance(doc, dict) else None
    want = [setup] if setup else list(known)
    if strategy == "stockfessor":
        setups_sec = {"status": "no_data", "reason": SF_NOT_STORED, "rows": []}
        rows = []
    elif doc is None:
        setups_sec = {"status": "no_data", "reason": NOT_READ_REASON, "rows": []}
        rows = []
    else:
        rows = _setup_rows(strategy, doc, want, nr)
        setups_sec = ({"status": "ok", "rows": rows, "read_at": _iso(doc.get("at") or doc.get("updated_at"))}
                      if rows else {"status": "no_data", "reason": NO_SETUP_READ, "rows": []})
    alerts = _alert_rows(rdb, strategy, session_iso, sym) if rows else []

    # daily-bar sections (rule 6)
    sp = BR.load_split(sym)
    daily = _daily(sp, nr)
    weekly = _weekly(sp, today_et, nr)
    rs = _rs(rdb, sym, sp, nr, notes)
    levels = _levels(rdb, sym, sp, now, nr)
    liq = {"status": "no_data", "reason": sp.get("status_reason")} if not sp.get("ok") else \
        dict(status="ok", **BR.liquidity(sp["closed"], nr, "liquidity"))
    liq["session_volume"] = _session_volume(rdb, strategy, session_iso, sym, nr)

    data = {"symbol": sym, "strategy": strategy, "session": session_iso,
            "setups": setups_sec,
            "daily": daily, "weekly": weekly, "relative_strength": rs, "levels": levels, "liquidity": liq,
            "last_bars": _last_bars(doc, rows, nr) if rows else {"status": "no_data",
                                                                   "reason": setups_sec.get("reason"), "frames": {}},
            "stop_touch": _stop_touch_section(strategy, doc, rows, alerts, session_iso, sym, nr, notes),
            "events_today": _events_today(rdb, now, strategy, session_iso, sym, notes, nr),
            "quote": None}
    nr["quote"] = QUOTE_REASON

    # freshness of the name's card (5-minute frame unless the one served setup says otherwise)
    freshness = None
    if c["passes"] and doc is not None:
        pdoc = rdb[c["passes"]].find_one({"_id": "latest"}) or {}
        frame = rows[0].get("frame") if (setup and rows and rows[0].get("frame") in ("5m", "15m")) else "5m"
        bars = _tile_bars(doc, frame) or []
        freshness = F.symbol_freshness(strategy=strategy, frame=frame, bar_close_et=bars[-1]["t"] if bars else None,
                                       source=c["reads"], pass_at=pdoc.get("at"),
                                       read_at=_iso(doc.get("at") or doc.get("updated_at")),
                                       bars_through_et=_bars_through(strategy, pdoc), session_iso=pdoc.get("date"),
                                       now=now)
    else:
        nr["freshness"] = setups_sec.get("reason") or NOT_READ_REASON

    data = _fit(data, notes)
    any_ok = any(isinstance(v, dict) and v.get("status") == "ok" for v in data.values())
    status = "ok" if any_ok else "no_data"
    if status == "no_data":
        notes.insert(0, E.NO_DATA_NOTE)
    source = {"collections": [x for x in (c["reads"], c["alerts"], "price_cache", "candidate_snapshots", "companies",
                                          "zone_store") if x],
              "strategy": strategy}
    return _result(status, data=data, freshness=freshness, source=source, notes=notes, null_reasons=nr.out(),
                   coverage={"setups_served": [r["setup"] for r in rows], "setups_known": list(known)})


__all__ = ["TOOL", "STRATEGIES", "LAST_BARS_N", "read", "stop_touch"]
