"""🇸🇪 Qullamaggie — the ONLY writer (cron), three passes (2026-12-13, qulla spec §3.4, WP-3). 🔴 Outside Gajjala.

Ajay 2026-12-13 (relayed by the workflow task text):
  "https://www.youtube.com/watch?v=HcvYyQx2rfQ Once done can you implement Quallmaggies strategy please"
  "I need his setup with scanners and watch list and find stocks like he does and find other pages where his
   strategies are mentioned"

Display only — no alert, no lane, no gate, no sizing, no order. The GET (chart_maps.qulla_tab) only READS what this
module writes.

    python -m market_hours.gate chart_maps.qulla_scan {nightly|ep-pre|ep-pace} [--dry-run] [--store-dir PATH]
                                                      [--out PATH] [--now ISO]

nightly  (21:05 ET, refuses on a market day before KL.ROLL_AT unless --now is given)
    1. session = KL.levels_session(now) (the next session), expected = the close before it.
    2. tops up the whole-market grouped-daily store (chart_maps.qulla_store.update) and reads its matrix.
    3. read order per name: short (< QR.SHORT_MIN_BARS bars) -> stale (no bar on `expected`) -> suspect (FAL._suspect,
       also a missed split) -> ok. Held names are counted, named up to OT.UNREAD_LINES_MAX per state.
    4. his three gainer scans through the ONE rank (QS.rank_lists — rank before the floors; the printed RAW close is
       what meets the price floor), the watchlist (QS.setup_read on the SAME frame), the 5-day lists (base floors), the
       QQQ banner (QS.market_state) and the tiles (board._frame_to_bars + board._ma_curves on that SAME frame — no
       second load, no fetch).
    5. qulla_scan[_id = expected ISO] (replace_one upsert); then `tiles` is $unset on every doc but the newest
       QR.TILE_KEEP.
ep-pre   (09:20 ET, refuses outside 04:00-09:30 ET on a market day) — ONE whole-market snapshot; his >= EP_GAP_MIN_PCT
    gappers with a premarket print dated today; qulla_ep[_id = today].pre.
ep-pace  (10:00 ET, refuses before 09:30 + EP_PACE_MIN and from 16:00 ET) — one DRY minute fetch per pre row
    (daytrading.data._fetch_massive_minute + _filter_sessions: no cache write, any day); qulla_ep[today].pace.

--dry-run: no Mongo write of ANY collection (qulla_daily, qulla_scan, qulla_ep); the doc goes to --out (else stdout);
the fetches the pass needs are still made and printed. Without --store-dir a dry nightly reads the Mongo store and keeps
what it fetches in memory only (`_Overlay`); with --store-dir the store is that directory (qulla_store.DirDaily).
Exit 0 ok · 2 refused (window) · 1 failed. The shared scan parse is read for names and fundamentals only — never the
rank universe.
"""
from __future__ import annotations

import argparse
import importlib
import json
import logging
import math
import sys
import time
from datetime import date, datetime, timedelta
from typing import Callable, Optional

import numpy as np

from chart_maps import board
from chart_maps import fallen_tab as FAL
from chart_maps import oversold_tab as OT
from chart_maps import qulla_rules as QR
from chart_maps import qulla_setup as QS
from daytrading import data as DD
from supply_demand import key_levels as KL

log = logging.getLogger("chart_maps.qulla_scan")

COLL_SCAN = "qulla_scan"            # ENGINEERING — _id = the as-of close ISO
COLL_EP = "qulla_ep"                # ENGINEERING — _id = the ET trading date ISO
EXIT_OK, EXIT_FAILED, EXIT_REFUSED = 0, 1, 2
PASSES = ("nightly", "ep-pre", "ep-pace")
STATES = ("short", "stale", "suspect")      # held states, in read order
P5_FILTER_KEYS = ("price", "unknown", "shares", "dollar_vol", "adr")
EP_FILTER_KEYS = ("no_print", "type", "price", "no_bars")
UNREAD_LINES_MAX = OT.UNREAD_LINES_MAX      # per state; display cap — counts stay whole


# ---------------------------------------------------------------------------
# small helpers (PURE)
# ---------------------------------------------------------------------------
def _f(x) -> Optional[float]:
    return QS._f(x)


def clean(o):
    """NaN / inf -> None; numpy scalars -> python; tuples -> lists. The doc written is JSON as-is (allow_nan=False)."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (int, np.integer)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        v = float(o)
        return v if math.isfinite(v) else None
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    return o


def _et(now) -> datetime:
    return KL._et(now)


def _iso(d) -> str:
    return d.isoformat() if isinstance(d, date) else str(d)[:10]


def _ts_iso(ts) -> Optional[str]:
    v = _f(ts)
    return datetime.fromtimestamp(v, tz=KL.ET).isoformat(timespec="seconds") if v else None


def _raw_close(mx: dict, sym: str) -> Optional[float]:
    """The as-of column as stored (the PRINTED close) — a dict or an array aligned with mx["syms"]."""
    rc = mx.get("raw_close")
    if rc is None:
        return None
    if isinstance(rc, dict):
        return _f(rc.get(sym))
    row_of = mx.get("row_of")
    i = row_of.get(sym) if isinstance(row_of, dict) else None
    if i is None:
        try:
            i = list(mx.get("syms") or []).index(sym)
        except ValueError:
            return None
    try:
        return _f(rc[i])
    except (IndexError, TypeError):
        return None


def _name_of(rows_by_sym: dict, sym: str) -> Optional[str]:
    return OT._str((rows_by_sym.get(sym) or {}).get("name"))


# ---------------------------------------------------------------------------
# sources (each injectable; the defaults only READ, the store module fetches what the pass needs)
# ---------------------------------------------------------------------------
def _store_module():
    return importlib.import_module("chart_maps.qulla_store")


def _scan_source():
    from sepa import scanner
    return scanner.load_latest_shared()


def _earnings_source() -> dict:
    from sepa import earnings_watch
    return earnings_watch.bulk_map()


def _caps_source(syms, closes) -> dict:
    from catalysts import promo_circuit
    return promo_circuit.market_caps_for(list(syms), dict(closes), cap=0)


def _snapshot_source() -> tuple:
    from sepa import prices
    return prices.market_snapshot_with_meta(include_otc=False)


def _extended_print(row) -> Optional[dict]:
    from sepa import prices
    return prices.extended_print(row)


def _catalysts_source(syms) -> dict:
    from chart_maps import fallen_catalysts
    return fallen_catalysts.load(syms)


def _items_for(sym, drop, src) -> list:
    from chart_maps import fallen_catalysts
    return fallen_catalysts.items_for(sym, drop, src)


def _sales_read(fundamentals) -> dict:
    from sepa import bonde
    return bonde.headline_sales_read(fundamentals)


def _minute_source(sym: str, day: date):
    """The DRY minute loader (GG `_dry_load_day`): no cache write, any day — a --now replay writes nothing."""
    df = DD._fetch_massive_minute(sym, day, day)
    if df is None or getattr(df, "empty", True):
        return None
    return DD._filter_sessions(df, False, False)


def _db():
    from sepa import history
    return history._get_db()


class _Overlay:
    """A dry-run store backend: reads the inner (Mongo) backend, keeps every write in memory — nothing reaches Mongo."""

    def __init__(self, inner):
        self.inner = inner
        self.docs: dict = {}
        self.meta = None
        self.kept = None

    def get(self, iso):
        iso = _iso(iso)
        if self.kept is not None and iso not in self.kept:
            return None
        return self.docs[iso] if iso in self.docs else self.inner.get(iso)

    def put(self, doc) -> None:
        self.docs[str(doc["_id"])] = doc

    def days(self) -> list:
        got = set(self.inner.days()) | set(self.docs)
        return sorted(got if self.kept is None else got & self.kept)

    def prune(self, keep_isos) -> int:
        self.kept = {_iso(x) for x in keep_isos}
        return 0

    def get_meta(self):
        return self.meta if self.meta is not None else self.inner.get_meta()

    def put_meta(self, doc) -> None:
        self.meta = doc


def _backend(sm, *, dry_run: bool, store_dir: Optional[str], store=None, db=None):
    if store is not None:
        return store
    if store_dir:
        return sm.DirDaily(store_dir)
    inner = sm.MongoDaily(db) if db is not None else sm.MongoDaily()
    return _Overlay(inner) if dry_run else inner


# ---------------------------------------------------------------------------
# one name
# ---------------------------------------------------------------------------
def read_name(sym: str, frame, expected: date) -> dict:
    """ONE clean frame from the store; order short -> stale -> suspect -> ok. Every number on an ok read comes from
    that frame (adjusted bars) except `close`, which the caller sets to the as-of RAW close."""
    out = {"symbol": sym, "state": "short", "reason": None, "frame": None, "as_of": None}
    good = OT.clean_frame(frame)
    n = 0 if good is None else int(len(good))
    if n < QR.SHORT_MIN_BARS:
        out["reason"] = f"{n} sessions — {QR.SHORT_MIN_BARS} needed"
        return out
    last = KL._norm_index(good)[-1].date()
    out["as_of"] = last.isoformat()
    if last != expected:
        out.update({"state": "stale", "reason": f"last bar {last.isoformat()}"})
        return out
    pair = FAL._suspect(good)
    if pair is not None:
        out.update({"state": "suspect", "reason": OT.jump_text(pair)})
        return out
    a = QS.frame_arrays(good)
    t = len(a["c"]) - 1
    h, l, c, v = a["h"], a["l"], a["c"], a["v"]
    gains = {key: QS._at(QS.gain_from_low(c, l, n_), t) for key, _label, n_ in QR.GAIN_LOOKBACKS}
    prev = QS._at(c, t - 1)
    last_c = QS._at(c, t)
    out.update({"state": "ok", "frame": good, "arrays": a, "t": t,
                "adr": QS._at(QS.adr_pct_series(h, l, QR.ADR_N), t),
                "dv": QS._at(QS.dollar_vol_series(c, v, QR.DVOL_N), t),
                "shares": QS._at(QS.avg_shares_series(v, QR.DVOL_N), t),
                "five": QS.five_day(a, t),
                "last_change_pct": (_f((last_c / prev - 1) * 100) if last_c is not None and prev and prev > 0
                                    else None),
                **gains})
    return out


# ---------------------------------------------------------------------------
# the nightly build (PURE over its inputs)
# ---------------------------------------------------------------------------
def _p5_floor(r: dict) -> Optional[str]:
    """The base floors, first failure counts: price -> unknown -> shares -> dollar_vol -> adr. None = passes."""
    close, shares, dv, adr = r.get("close"), r.get("shares"), r.get("dv"), r.get("adr")
    if close is not None and close < QR.BASE_PRICE_MIN:
        return "price"
    if close is None or shares is None or dv is None or adr is None or r["five"].get("g5_pct") is None:
        return "unknown"
    if shares < QR.BASE_SHARES_MIN:
        return "shares"
    if dv < QR.BASE_DVOL_MIN:
        return "dollar_vol"
    if adr < QR.BASE_ADR_MIN:
        return "adr"
    return None


def _p5_lists(ok: dict, rows_by_sym: dict, caps_fn: Callable) -> dict:
    filtered = {k: 0 for k in P5_FILTER_KEYS}
    passed = []
    for s, r in ok.items():
        why = _p5_floor(r)
        if why is None:
            passed.append(s)
        else:
            filtered[why] += 1
    g5 = {s: ok[s]["five"]["g5_pct"] for s in passed}
    gainers = sorted(passed, key=lambda s: (-g5[s], s))[:QR.LIST_CAP]
    losers = sorted(passed, key=lambda s: (g5[s], s))[:QR.LIST_CAP]
    listed = sorted(set(gainers) | set(losers))
    caps: dict = {}
    if listed:
        try:
            caps = caps_fn(listed, {s: ok[s]["close"] for s in listed}) or {}
        except Exception as exc:                                # noqa: BLE001
            log.warning("qulla nightly: caps read failed: %s", FAL._safe_reason(exc))
            caps = {}

    def row(s: str, side: str) -> dict:
        r = ok[s]
        five = r["five"]
        cap = _f(caps.get(s))
        streak = five["up_streak"] if side == "gainers" else five["down_streak"]
        move = five.get("streak_move_pct")
        size_met = drop_met = None
        tags = []
        if streak >= QR.PARA_STREAK_MIN:
            tags.append("streak")
        if side == "gainers":
            if cap is not None and move is not None:
                need = QR.PARA_LARGE_MIN_PCT if cap >= QR.PARA_CAP_SPLIT else QR.PARA_SMALL_MIN_PCT
                size_met = bool(move >= need)
                if size_met:
                    tags.append("size_met")
        else:
            drop_met = bool(five["g5_pct"] <= -QR.PARA_LONG_DROP_PCT)
            if drop_met:
                tags.append("drop_met")
        return {"symbol": s, "name": _name_of(rows_by_sym, s), "close": r["close"], "g5_pct": five["g5_pct"],
                "streak": streak, "streak_move_pct": move, "cap": cap, "size_met": size_met, "drop_met": drop_met,
                "tags": tags}

    out = {}
    for side, syms in (("gainers", gainers), ("losers", losers)):
        rows = [row(s, side) for s in syms]
        out[side] = {"count": len(rows), "filtered": dict(filtered),
                     "cap_unknown": sum(1 for x in rows if x["cap"] is None), "rows": rows}
    return out


def _earnings(m: Optional[dict], session: date) -> Optional[dict]:
    """{date, days_to, soon}: days_to counted from the NEXT session (C11); soon = 0 <= d <= EARNINGS_SKIP_DAYS."""
    if not isinstance(m, dict) or not m.get("date"):
        return None
    try:
        d = (date.fromisoformat(str(m["date"])[:10]) - session).days
    except ValueError:
        return None
    return {"date": str(m["date"])[:10], "days_to": d, "when": m.get("when"),
            "soon": bool(0 <= d <= QR.EARNINGS_SKIP_DAYS)}


def watch_flags(earn: Optional[dict], last_change_pct, adr) -> list:
    """His two skips as flags (never a hide): earnings within EARNINGS_SKIP_DAYS of the next session; up more than
    EXTENDED_ADR_MULT x ADR on the as-of day (exactly 1.0 x is not extended)."""
    flags = []
    if isinstance(earn, dict) and earn.get("soon") is True:
        flags.append("earnings_soon")
    lc, a = _f(last_change_pct), _f(adr)
    if lc is not None and a is not None and lc > QR.EXTENDED_ADR_MULT * a:
        flags.append("extended_last")
    return flags


def _watch_order(r: dict) -> tuple:
    tr = r.get("tight_ratio")
    return (-int(r["rules_met"]), len(r["flags"]), tr is None, tr if tr is not None else 0.0, r["symbol"])


def _why_text(read: dict) -> str:
    leg, base, hl = read["leg"], read["base"], read["higher_lows"]
    parts = []
    parts.append(f"+{leg['move_pct']:.0f}% in {leg['sessions']}d" if leg.get("move_pct") is not None else "no leg")
    parts.append(f"base {base['sessions']}d" if base.get("sessions") is not None else "no base")
    parts.append(f"{hl.get('n') or 0} higher lows")
    t = read["tightening"].get("ok")
    parts.append("ranges tightening" if t is True else "ranges not tightening")
    ma = read["surfing"].get("ma")
    parts.append(f"on the {ma}-day" if ma else "off its averages")
    return " · ".join(parts)


def _money(x) -> str:
    v = _f(x)
    if v is None:
        return "—"
    if abs(v) >= 1e9:
        return f"${v / 1e9:.1f}B"
    return f"${v / 1e6:.1f}M"


def _tile(row: dict, read: dict, frame) -> dict:
    """ONE tile from the SAME frame the rules read — no fetch, no second load (C8)."""
    stop_floor = row.get("stop_floor")
    lines = [{"price": read["pivot"], "label": "PIVOT", "tone": "buy"}]
    if stop_floor is not None:
        lines.append({"price": stop_floor, "label": f"{QR.STOP_ADR_MULT_BREAKOUT:g} ADR", "tone": "stop"})
    bands = []
    if read.get("base_low") is not None and read.get("pivot") is not None:
        bands.append({"kind": "base", "lo": read["base_low"], "hi": read["pivot"],
                      "label": f"base {read['base']['sessions']}d"})
    adr, leg = read.get("adr_pct"), read["leg"]
    stats = [{"k": "Rules met", "v": f"{row['rules_met']}/{QR.RULES_TOTAL}"},
             {"k": "ADR", "v": f"{adr:.2f}%" if adr is not None else "—"},
             {"k": "Leg", "v": f"+{leg['move_pct']:.0f}%" if leg.get("move_pct") is not None else "—"},
             {"k": "Base", "v": f"{read['base']['sessions']}d"},
             {"k": "$Vol", "v": _money(row.get("dollar_vol"))}]
    tile = {"symbol": row["symbol"], "name": row.get("name"), "href": board._href(row["symbol"], "supply"),
            "bars": board._frame_to_bars(frame.tail(board.BARS_DEFAULT)), "bands": bands, "lines": lines,
            "markers": [], "stats": stats, "why": _why_text(read)}
    board._ma_curves(tile, frame, specs=QR.TILE_MA_SPECS)
    return tile


def _market(mx: dict, sm, expected: date) -> tuple:
    frame = sm.frame_of(mx, QR.MARKET_SYMBOL)
    good = OT.clean_frame(frame)
    if good is None:
        return None, f"{QR.MARKET_SYMBOL} is not in the store"
    last = KL._norm_index(good)[-1].date()
    if last != expected:
        return None, f"{QR.MARKET_SYMBOL} last bar {last.isoformat()} — no bar on {expected.isoformat()}"
    st = QS.market_state(QS.frame_arrays(good))
    if st is None:
        return None, f"{QR.MARKET_SYMBOL} has too few bars for its {QR.MARKET_SLOW}-day average"
    return st, None


def build_nightly(mx: dict, sm, *, session: date, expected: date, store_report: dict, scan=None,
                  earnings: Optional[dict] = None, caps_fn: Optional[Callable] = None,
                  built_ts: Optional[float] = None) -> dict:
    """The nightly doc from a store matrix. PURE apart from `caps_fn` (the shares cache read)."""
    caps_fn = caps_fn or _caps_source
    rows_by_sym, _skipped, scan_meta = OT.scan_universe(scan)
    syms = [s for s in (mx.get("syms") or []) if s != QR.MARKET_SYMBOL]
    held_named, per_state, unnamed = [], {}, 0
    counts = {"universe": len(syms), "read": 0, "short": 0, "stale": 0, "suspect": 0,
              "type_unknown": store_report.get("type_unknown")}
    ok: dict = {}
    for s in syms:
        rd = read_name(s, sm.frame_of(mx, s), expected)
        if rd["state"] != "ok":
            counts[rd["state"]] += 1
            k = per_state.get(rd["state"], 0)
            if k < UNREAD_LINES_MAX:
                held_named.append({"symbol": s, "state": rd["state"], "reason": rd["reason"]})
                per_state[rd["state"]] = k + 1
            else:
                unnamed += 1
            continue
        counts["read"] += 1
        rd["close"] = _raw_close(mx, s)
        ok[s] = rd
    counts["unread_unnamed"] = unnamed
    held_named.sort(key=lambda h: (STATES.index(h["state"]), h["symbol"]))

    # his three gainer scans — THE rank (before the floors; the raw close meets the price floor)
    rank_rows = {s: {"g1": r.get("g1"), "g3": r.get("g3"), "g6": r.get("g6"), "close": r["close"],
                     "dv": r["dv"], "adr": r["adr"]} for s, r in ok.items()}
    ranked = QS.rank_lists(rank_rows)
    in_lists: dict = {}
    for key, _label, _n in QR.GAIN_LOOKBACKS:
        for x in ranked[key]["rows"]:
            in_lists.setdefault(x["symbol"], []).append(key)

    # the watchlist — his breakout setup on the SAME frame
    emap = (earnings or {}).get("map") if isinstance(earnings, dict) else None
    emap = emap if isinstance(emap, dict) else {}
    reads: dict = {}
    watch: list = []
    for s in sorted(in_lists):
        r = ok[s]
        read = QS.setup_read(r["frame"])
        reads[s] = read
        if not read.get("must"):
            continue
        plan = QS.plan_numbers(read)
        e = _earnings(emap.get(s), session)
        adr = read.get("adr_pct")
        flags = watch_flags(e, r["last_change_pct"], adr)
        watch.append({"symbol": s, "name": _name_of(rows_by_sym, s), "as_of": read.get("as_of"),
                      "close": read.get("close"), "printed_close": r["close"], "rules_met": read["rules_met"],
                      "must": read["must"], "leg": read["leg"], "base": read["base"],
                      "higher_lows": read["higher_lows"], "tightening": read["tightening"],
                      "surfing": read["surfing"], "vol_dry": read["vol_dry"], "pivot": read["pivot"],
                      "base_low": read["base_low"], "depth_pct": read["depth_pct"], "adr_pct": adr,
                      "sma10": read["sma10"], "sma20": read["sma20"], "sma50": read["sma50"],
                      "rising10": read["rising10"], "rising20": read["rising20"],
                      "ceiling": plan["ceiling"], "stop_floor": plan["stop_floor"], "earnings": e, "flags": flags,
                      "in_lists": in_lists[s], "tight_ratio": read["tight_ratio"],
                      "last_change_pct": r["last_change_pct"], "dollar_vol": r["dv"]})
    watch.sort(key=_watch_order)

    lists = {}
    for key, label, n in QR.GAIN_LOOKBACKS:
        blk = ranked[key]
        rows = []
        for x in blk["rows"]:
            s = x["symbol"]
            r, read = ok[s], reads.get(s) or {}
            rows.append({"symbol": s, "name": _name_of(rows_by_sym, s), "close": r["close"],
                         "gain_pct": x["gain_pct"], "rank_pct": x["rank_pct"], "adr_pct": r["adr"],
                         "dollar_vol": r["dv"], "in_lists": in_lists[s], "rules_met": read.get("rules_met", 0),
                         "must": bool(read.get("must"))})
        lists[key] = {"key": key, "label": label, "lookback": n, "ranked": blk["ranked"],
                      "candidates": blk["candidates"], "count": blk["count"], "filtered": dict(blk["filtered"]),
                      "rows": rows}

    p5 = _p5_lists(ok, rows_by_sym, caps_fn)
    market, market_reason = _market(mx, sm, expected)
    tiles = [_tile(w, reads[w["symbol"]], ok[w["symbol"]]["frame"]) for w in watch[:QR.TILE_CAP]]
    days = list(mx.get("days") or [])
    gen = OT._et_dt(scan_meta.get("generated_at"))
    doc = {"_id": expected.isoformat(), "kind": "nightly", "built_ts": built_ts if built_ts is not None else time.time(),
           "session_iso": session.isoformat(), "as_of": expected.isoformat(),
           "scan_meta": {"generated_at": scan_meta.get("generated_at"), "as_of": gen.isoformat() if gen else None},
           "store": {**{k: v for k, v in (store_report or {}).items()}, "sessions": len(days),
                     "from": days[0] if days else None, "to": days[-1] if days else None},
           "thresholds": QR.thresholds(), "counts": counts, "held": held_named, "market": market,
           "market_reason": market_reason, "lists": lists, "p5": p5, "watchlist": {"rows": watch}, "tiles": tiles}
    return clean(doc)


# ---------------------------------------------------------------------------
# writes
# ---------------------------------------------------------------------------
def _write_scan(db, doc: dict) -> None:
    coll = db[COLL_SCAN]
    coll.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    ids = sorted((str(d["_id"]) for d in coll.find({}, {"_id": 1})), reverse=True)
    old = ids[QR.TILE_KEEP:]
    if old:
        coll.update_many({"_id": {"$in": old}}, {"$unset": {"tiles": ""}})


def _emit(doc: dict, out_path: Optional[str], printer: Callable) -> None:
    text = json.dumps(doc, allow_nan=False, default=str)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        printer(text)


# ---------------------------------------------------------------------------
# the three passes
# ---------------------------------------------------------------------------
def nightly(now: datetime, *, replay: bool = False, dry_run: bool = False, store_dir: Optional[str] = None,
            out_path: Optional[str] = None, store=None, store_mod=None, scan_fn=None, types_fn=None, day_fn=None,
            splits_fn=None, earnings_fn=None, caps_fn=None, db=None, printer: Callable = print) -> int:
    t0 = time.monotonic()
    et = _et(now)
    if not replay and KL._is_market_day(et.date()) and et.time() < KL.ROLL_AT:
        log.info("qulla nightly: refused at %s — the close is read from %s ET", et.isoformat(timespec="minutes"),
                 f"{KL.ROLL_AT:%H:%M}")
        return EXIT_REFUSED
    session = KL.levels_session(et)
    expected = KL.prev_market_day(session)
    sm = store_mod or _store_module()
    if not dry_run and db is None:
        db = _db()
        if db is None:
            log.warning("qulla nightly: mongo unavailable")
            return EXIT_FAILED
    backend = _backend(sm, dry_run=dry_run, store_dir=store_dir, store=store, db=None if dry_run else db)
    try:
        report = sm.update(expected, backend=backend, fetch_day_fn=day_fn, types_fn=types_fn, splits_fn=splits_fn)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla nightly: store update failed: %s", FAL._safe_reason(exc))
        return EXIT_FAILED
    if backend.get(expected.isoformat()) is None:
        log.warning("qulla nightly: no store doc for %s after the update — no scan doc", expected.isoformat())
        printer(f"qulla nightly {expected.isoformat()}: FAILED — no store bar; calls {report.get('calls')}, "
                f"missing {len(report.get('missing') or [])}")
        return EXIT_FAILED
    try:
        mx = sm.load_matrix(expected, backend=backend)
        try:
            scan = (scan_fn or _scan_source)()
        except Exception as exc:                                # noqa: BLE001
            log.warning("qulla nightly: scan read failed (names only): %s", FAL._safe_reason(exc))
            scan = None
        try:
            earnings = (earnings_fn or _earnings_source)()
        except Exception as exc:                                # noqa: BLE001
            log.warning("qulla nightly: earnings read failed: %s", FAL._safe_reason(exc))
            earnings = None
        doc = build_nightly(mx, sm, session=session, expected=expected, store_report=report, scan=scan,
                            earnings=earnings, caps_fn=caps_fn)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla nightly: build failed: %s", FAL._safe_reason(exc))
        return EXIT_FAILED
    lists = doc["lists"]
    summary = (f"qulla nightly {doc['_id']}{' DRY' if dry_run else ''}: calls {report.get('calls')}, fetched "
               f"{len(report.get('fetched') or [])}, missing {len(report.get('missing') or [])}; "
               f"{doc['counts']['read']}/{doc['counts']['universe']} read (short {doc['counts']['short']}, stale "
               f"{doc['counts']['stale']}, suspect {doc['counts']['suspect']}); "
               + "; ".join(f"{k} {lists[k]['count']}/{lists[k]['candidates']} of {lists[k]['ranked']} "
                           f"filtered {lists[k]['filtered']}" for k in lists)
               + f"; watch {len(doc['watchlist']['rows'])}; {time.monotonic() - t0:.1f}s")
    log.info(summary)
    printer(summary)
    if dry_run:
        _emit(doc, out_path, printer)
        return EXIT_OK
    try:
        _write_scan(db, doc)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla nightly: write failed: %s", FAL._safe_reason(exc))
        return EXIT_FAILED
    if out_path:
        _emit(doc, out_path, printer)
    return EXIT_OK


def _gap_pct(last, pc) -> Optional[float]:
    """The house EP detector's EXACT expression (scripts/bonde_audit/ep_rules.detect): (o - pc) / pc * 100."""
    last, pc = _f(last), _f(pc)
    if last is None or pc is None or pc <= 0:
        return None
    return (last - pc) / pc * 100.0


def ep_pre(now: datetime, *, dry_run: bool = False, store_dir: Optional[str] = None, out_path: Optional[str] = None,
           store=None, store_mod=None, snapshot_fn=None, scan_fn=None, catalysts_fn=None, earnings_fn=None,
           db=None, printer: Callable = print) -> int:
    t0 = time.monotonic()
    et = _et(now)
    today = et.date()
    if not KL._is_market_day(today) or not (DD.ET_PREMARKET_OPEN <= et.time() < DD.ET_RTH_OPEN):
        log.info("qulla ep-pre: refused at %s (premarket of a market day only)", et.isoformat(timespec="minutes"))
        return EXIT_REFUSED
    prev = KL.prev_market_day(today)
    sm = store_mod or _store_module()
    if not dry_run and db is None:
        db = _db()
        if db is None:
            log.warning("qulla ep-pre: mongo unavailable")
            return EXIT_FAILED
    backend = _backend(sm, dry_run=dry_run, store_dir=store_dir, store=store, db=None if dry_run else db)
    try:
        snap_rows, snap_meta = (snapshot_fn or _snapshot_source)()
        mx = sm.load_matrix(prev, backend=backend)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla ep-pre: read failed: %s", FAL._safe_reason(exc))
        return EXIT_FAILED
    store_names = set(mx.get("syms") or []) - {QR.MARKET_SYMBOL}
    gappers = []
    for s, row in (snap_rows or {}).items():
        g = _gap_pct((row or {}).get("last_trade_price"), (row or {}).get("prev_day_close"))
        if g is not None and g >= QR.EP_GAP_MIN_PCT:
            gappers.append(s)
    filtered = {k: 0 for k in EP_FILTER_KEYS}
    keep = []
    for s in sorted(gappers):
        row = snap_rows[s]
        ep = _extended_print(row)
        if ep is None or ep.get("date") != today.isoformat() or ep.get("session") != "premarket":
            filtered["no_print"] += 1
            continue
        if s not in store_names:
            filtered["type"] += 1
            continue
        if _f(ep.get("price")) is None or ep["price"] < QR.PRICE_MIN:
            filtered["price"] += 1
            continue
        good = OT.clean_frame(sm.frame_of(mx, s))
        if good is None or KL._norm_index(good)[-1].date() != prev:
            filtered["no_bars"] += 1
            continue
        keep.append((s, row, ep, good))
    try:
        scan = (scan_fn or _scan_source)()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla ep-pre: scan read failed (names only): %s", FAL._safe_reason(exc))
        scan = None
    rows_by_sym, _sk, _meta = OT.scan_universe(scan)
    try:
        earnings = (earnings_fn or _earnings_source)()
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla ep-pre: earnings read failed: %s", FAL._safe_reason(exc))
        earnings = None
    emap = (earnings or {}).get("map") if isinstance(earnings, dict) else None
    emap = emap if isinstance(emap, dict) else {}
    window = {"lo": prev.isoformat(), "hi": today.isoformat()}
    src = {}
    if keep:
        try:
            src = (catalysts_fn or _catalysts_source)([s for s, *_ in keep]) or {}
        except Exception as exc:                                # noqa: BLE001
            log.warning("qulla ep-pre: catalyst read failed: %s", FAL._safe_reason(exc))
            src = {}
    rows = []
    for s, row, ep, good in keep:
        rd = QS.ep_pre_read(row, ep, QS.frame_arrays(good))     # gap_pct = detect's expression on ep.price
        srow = rows_by_sym.get(s) or {}
        f = srow.get("fundamentals")
        sales = None
        if isinstance(f, dict):
            try:
                sr = _sales_read(f) or {}
                sales = {"pct": sr.get("pct"), "raw_pct": sr.get("raw_pct"), "comparable": sr.get("comparable"),
                         "reason": sr.get("reason")}
            except Exception:                                   # noqa: BLE001
                sales = None
        try:
            items = _items_for(s, {"date": today.isoformat(), "window": window}, src) if src else []
        except Exception:                                       # noqa: BLE001
            items = []
        cat = None
        if items:
            it = items[0]
            cat = {"kind": it.get("kind"), "date": it.get("date"), "text": it.get("text"), "url": it.get("url")}
        em = emap.get(s) if isinstance(emap.get(s), dict) else None
        rows.append({"symbol": s, "name": OT._str(srow.get("name")), **rd, "sales": sales, "catalyst": cat,
                     "catalyst_count": len(items),
                     "earnings_today": True if em and str(em.get("date"))[:10] == today.isoformat() else None})
    rows.sort(key=lambda r: (-(r["gap_pct"] or 0.0), r["symbol"]))
    meta = snap_meta or {}
    pre = clean({"built_ts": time.time(), "snapshot": {"n": meta.get("n"), "http": meta.get("http"),
                                                       "wall_s": meta.get("wall_s"), "error": meta.get("error")},
                 "all_gappers": len(gappers), "filtered": filtered, "catalyst_window": window, "rows": rows,
                 "prev_session": prev.isoformat()})
    summary = (f"qulla ep-pre {today.isoformat()}{' DRY' if dry_run else ''}: calls 1 snapshot "
               f"(http {meta.get('http')}, n {meta.get('n')}); gappers {len(gappers)}, listed {len(rows)}, filtered "
               f"{filtered}; {time.monotonic() - t0:.1f}s")
    log.info(summary)
    printer(summary)
    doc = {"_id": today.isoformat(), "pre": pre}
    if dry_run:
        _emit(doc, out_path, printer)
        return EXIT_OK
    try:
        db[COLL_EP].update_one({"_id": today.isoformat()}, {"$set": {"pre": pre}, "$unset": {"pace": ""}},
                               upsert=True)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla ep-pre: write failed: %s", FAL._safe_reason(exc))
        return EXIT_FAILED
    if out_path:
        _emit(doc, out_path, printer)
    return EXIT_OK


def ep_pace(now: datetime, *, dry_run: bool = False, out_path: Optional[str] = None, minute_fn=None, db=None,
            printer: Callable = print, **_ignored) -> int:
    t0 = time.monotonic()
    et = _et(now)
    today = et.date()
    start = (datetime.combine(today, DD.ET_RTH_OPEN) + timedelta(minutes=QR.EP_PACE_MIN)).time()
    if not KL._is_market_day(today) or not (start <= et.time() < DD.ET_RTH_CLOSE):
        log.info("qulla ep-pace: refused at %s (from %s to %s ET of a market day)", et.isoformat(timespec="minutes"),
                 f"{start:%H:%M}", f"{DD.ET_RTH_CLOSE:%H:%M}")
        return EXIT_REFUSED
    if db is None:
        db = _db()
    if db is None:
        log.warning("qulla ep-pace: mongo unavailable")
        return EXIT_FAILED
    try:
        got = db[COLL_EP].find_one({"_id": today.isoformat()}) or {}
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla ep-pace: read failed: %s", FAL._safe_reason(exc))
        return EXIT_FAILED
    pre = got.get("pre") if isinstance(got, dict) else None
    if not isinstance(pre, dict):
        log.warning("qulla ep-pace: no premarket pass for %s", today.isoformat())
        printer(f"qulla ep-pace {today.isoformat()}: FAILED — no premarket pass")
        return EXIT_FAILED
    minute_fn = minute_fn or _minute_source
    rows: dict = {}
    calls = 0
    for r in pre.get("rows") or []:
        s = r.get("symbol")
        if not s:
            continue
        calls += 1
        try:
            df = minute_fn(s, today)
        except Exception as exc:                                # noqa: BLE001
            log.debug("qulla ep-pace: %s minute read failed: %s", s, FAL._safe_reason(exc))
            df = None
        rows[s] = QS.ep_pace_read(df, r.get("adv_shares"))
    pace = clean({"built_ts": time.time(), "minutes": QR.EP_PACE_MIN, "calls": calls, "rows": rows})
    summary = (f"qulla ep-pace {today.isoformat()}{' DRY' if dry_run else ''}: calls {calls} minute (dry loader); "
               f"full by {QR.EP_PACE_MIN} min: {sum(1 for v in rows.values() if v.get('full_by'))}; "
               f"{time.monotonic() - t0:.1f}s")
    log.info(summary)
    printer(summary)
    doc = {"_id": today.isoformat(), "pace": pace}
    if dry_run:
        _emit(doc, out_path, printer)
        return EXIT_OK
    try:
        db[COLL_EP].update_one({"_id": today.isoformat()}, {"$set": {"pace": pace}}, upsert=True)
    except Exception as exc:                                    # noqa: BLE001
        log.warning("qulla ep-pace: write failed: %s", FAL._safe_reason(exc))
        return EXIT_FAILED
    if out_path:
        _emit(doc, out_path, printer)
    return EXIT_OK


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_now(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    dt = datetime.fromisoformat(s)
    return dt.replace(tzinfo=KL.ET) if dt.tzinfo is None else dt.astimezone(KL.ET)


def main(argv: Optional[list] = None, **sources) -> int:
    """`sources` = the injectable fns / doubles of the pass (tests)."""
    ap = argparse.ArgumentParser(prog="chart_maps.qulla_scan")
    ap.add_argument("pass_", choices=PASSES, metavar="{nightly|ep-pre|ep-pace}")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--store-dir", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--now", default=None)
    args = ap.parse_args(list(sys.argv[1:] if argv is None else argv))
    given = _parse_now(args.now)
    now = given or datetime.now(KL.ET)
    common = {"dry_run": args.dry_run, "out_path": args.out, **sources}
    if args.pass_ == "nightly":
        return nightly(now, replay=given is not None, store_dir=args.store_dir, **common)
    if args.pass_ == "ep-pre":
        return ep_pre(now, store_dir=args.store_dir, **common)
    return ep_pace(now, **common)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    sys.exit(main())
