"""🅿️ tag study — cohort, minute dumps, 🅿️ features, counts, scale guard, edges and the outcome-blind FLOORS
(design §3.3, §3.4, §3.4.1; WP-C, 2026-12-13).

Mongo only through ee_data's RO / store_ro / ro_loader (imported lazily; the tests hand fakes in). No outcome is read
here: the stored grades go to a separate sealed file (`grades.json.gz`) that `features` and `floors` never open.
Every number is a named constant (ptag_const); the chip's own two functions compute the tag (`IND.premarket_levels`,
`PM.block`). Research only — never a gate, sort, push, alert, lane or Auto-Pilot input.
"""
from __future__ import annotations

import gzip
import json
import math
import os
from datetime import date, datetime, timezone
from typing import Optional

import numpy as np
import pandas as pd

from catalysts.medical import reaction as RX
from chart_maps.gajjala import ledger as L
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import runseat as RSEAT
from chart_maps.gg_tags import pm as PM
from daytrading import data as DT
from daytrading import indicators as IND

if __package__:
    from . import ptag_const as K
else:                                                       # pragma: no cover — run from /tmp/ptag in the container
    import ptag_const as K

UTC = timezone.utc
ET = L.ET
COLS = ("o", "h", "l", "c", "v")
SRC = {"open": "o", "high": "h", "low": "l", "close": "c", "volume": "v"}
POPS = ("r1", "hi", "all")


class FreezeError(RuntimeError):
    """A blind stage asked to run after an outcome file exists (→ K.EXIT_FREEZE)."""


# ── small I/O ────────────────────────────────────────────────────────────────────────────────────────────────────
def path(out: str, *parts) -> str:
    return os.path.join(out, *parts)


def jload(p: str):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def jdump(p: str, obj) -> None:
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, sort_keys=True, indent=1, default=str, ensure_ascii=False)
    os.replace(tmp, p)


def jsonl_read(p: str) -> list:
    out = []
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                out.append(json.loads(line))
    return out


def jsonl_write(p: str, rows: list) -> None:
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=False, default=str, ensure_ascii=False) + "\n")
    os.replace(tmp, p)


def refuse_after_outcomes(out: str) -> None:
    if os.path.exists(path(out, "outcomes.jsonl")):
        raise FreezeError("outcomes.jsonl exists — a blind stage never runs after an outcome is on file")


def safe(sym: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(sym).upper())


def iso_of(x) -> Optional[str]:
    d = L._as_date(x)
    return d.isoformat() if d is not None else None


def num(x) -> Optional[float]:
    return L._num(x)


def pos(x) -> Optional[float]:
    v = L._num(x)
    return v if v is not None and v > 0 else None


def aware(x) -> Optional[datetime]:
    return L._parse_at(x) if isinstance(x, (str, datetime)) else None


# ── the market calendar ──────────────────────────────────────────────────────────────────────────────────────────
def calendar(first, last) -> list:
    """Every market day from `first` (moved to a market day) through `last`, ISO strings (RX's calendar)."""
    d = L._as_date(first)
    end = L._as_date(last)
    if not RX.is_market_day(d):
        d = RX.next_market_day(d)
    out = []
    while d <= end:
        out.append(d.isoformat())
        d = RX.next_market_day(d)
    return out


def cal_index(cal: list) -> dict:
    return {d: i for i, d in enumerate(cal)}


def add_days(cal: list, idx: dict, iso: str, k: int) -> Optional[str]:
    i = idx.get(iso)
    if i is None or i + k < 0 or i + k >= len(cal):
        return None
    return cal[i + k]


# ── the minute day (closed bars only) ────────────────────────────────────────────────────────────────────────────
def save_bars(out: str, sym: str, iso: str, df) -> bool:
    """A loader frame (naive-UTC minute STARTS, open/high/low/close/volume/session) → minutes/{SYM}_{iso}.npz."""
    if df is None or getattr(df, "empty", True):
        return False
    idx = pd.DatetimeIndex(pd.to_datetime(df.index))
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    rec = {"t_ns": idx.asi8.astype(np.int64)}
    for col, k in SRC.items():
        rec[k] = (pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float) if col in df.columns
                  else np.full(len(df), np.nan))
    rec["session"] = np.asarray([str(x) for x in df["session"]] if "session" in df.columns
                                else [DT._classify_session(t) for t in idx], dtype=str)
    order = np.argsort(rec["t_ns"], kind="stable")
    rec = {k: v[order] for k, v in rec.items()}
    os.makedirs(path(out, "minutes"), exist_ok=True)
    np.savez(path(out, "minutes", f"{safe(sym)}_{iso}.npz"), **rec)
    return True


def load_bars(out: str, sym: str, iso: str) -> Optional[dict]:
    p = path(out, "minutes", f"{safe(sym)}_{iso}.npz")
    if not os.path.exists(p):
        return None
    with np.load(p, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def j_of(bars: dict, T: datetime) -> int:
    """The first index with t >= floor_to_minute(T): bars[:j] is everything CLOSED before T."""
    t = L._aware(T).replace(second=0, microsecond=0)
    t_ns = pd.Timestamp(t).tz_convert("UTC").tz_localize(None).value
    return int(np.searchsorted(bars["t_ns"], t_ns, side="left"))


def cut(bars: dict, j: int) -> dict:
    return {k: v[:j] for k, v in bars.items()}


def frame_of(bars: dict) -> pd.DataFrame:
    idx = pd.to_datetime(bars["t_ns"])
    df = pd.DataFrame({col: bars[k] for col, k in SRC.items()}, index=idx)
    df["session"] = bars["session"]
    return df


def tuples_of(bars: Optional[dict]) -> list:
    """[(t_utc aware START, o, h, l, c)] — the ledger.bars_from_frame shape (NaN rows dropped)."""
    if not bars:
        return []
    out = []
    for t, o, h, lo, c in zip(bars["t_ns"], bars["o"], bars["h"], bars["l"], bars["c"]):
        if not all(math.isfinite(x) for x in (o, h, lo, c)):
            continue
        out.append((pd.Timestamp(int(t)).tz_localize("UTC").to_pydatetime(), float(o), float(h), float(lo), float(c)))
    return out


def scale_of(iso: str, stamp, split_rec: Optional[dict], now) -> str:
    """"ok" | "split_rescaled" | "split_unchecked" — the 📅 engine's rule: a split executing in (day, fetched_on] puts
    the cached day on another scale than it traded. No stamp → fetched today (the widest window)."""
    if not isinstance(split_rec, dict) or not split_rec.get("ok"):
        return "split_unchecked"
    st = aware(stamp)
    fetched = RSEAT.fetched_on(st, now).isoformat()
    for s in split_rec.get("splits") or []:
        ex = iso_of((s or {}).get("execution_date"))
        if ex is not None and iso < ex <= fetched:
            return "split_rescaled"
    return "ok"


# ── the chip's own two functions ─────────────────────────────────────────────────────────────────────────────────
def pm_final(bars: Optional[dict], day) -> Optional[float]:
    """The whole premarket of `day` (known at 09:30 ET) — IND.premarket_levels, the pass's pm_levels source."""
    if not bars or not len(bars["t_ns"]):
        return None
    lv = IND.premarket_levels(frame_of(bars))
    return float(lv["volume"]) if lv and lv.get("et_date") == L._as_date(day).isoformat() else None


def pm_asof(bars: Optional[dict], day, T: datetime) -> Optional[float]:
    """What the chip showed when the ring fired: the premarket of `day` on bars CLOSED before T."""
    if not bars:
        return None
    return pm_final(cut(bars, j_of(bars, T)), day)


def pct_of(sym: str, volume, float_card, day) -> tuple:
    """(pct | None, why | None) through PM.block — why ∈ no_volume / no_float / float_suspect."""
    d = L._as_date(day)
    blk, why = PM.block(sym, {"volume": volume, "src": "study", "as_of": None},
                        {"shares": float_card, "src": "float", "suspect": False, "text": None, "as_of": None},
                        datetime.combine(d, DT.ET_RTH_OPEN, tzinfo=ET))
    return (blk["pct"] if blk else None), why


# ── Mongo reads (RO) ─────────────────────────────────────────────────────────────────────────────────────────────
def _ee():
    import ee_data as EE                                    # lazily: /ee in the container
    return EE


def list_days(store, sess) -> list:
    """One list-day per (session, SYM) with ≥ 1 tracker doc: earliest first_seen, the card float of the earliest-seen
    doc that carries a positive one, the setups."""
    out = []
    for d in sess:
        docs = store.potentials(d) or []
        by: dict = {}
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            sym = str(doc.get("symbol") or "").upper()
            if sym:
                by.setdefault(sym, []).append(doc)
        for sym in sorted(by):
            lst = by[sym]
            seen = sorted(lst, key=lambda x: (CO.stamp_utc(x.get("first_seen")) or datetime.max.replace(tzinfo=UTC)))
            t_seen = CO.stamp_utc(seen[0].get("first_seen"))
            fl = None
            for doc in seen:
                ft = doc.get("first_tells") if isinstance(doc.get("first_tells"), dict) else {}
                fl = pos(ft.get("float_shares"))
                if fl is not None:
                    break
            out.append({"date": L._as_date(d).isoformat(), "symbol": sym,
                        "t_seen": t_seen.isoformat() if t_seen else None, "float_card": fl,
                        "setups": sorted({str(x.get("setup")) for x in lst if x.get("setup")}), "src": "pot"})
    return out


def seat_days(coll_ro, sess, have: set, floats_by_sym: Optional[dict] = None) -> list:
    """Seat-only days (twin `with_seats` only): a listed 📅 seat's window day after its run day, through tracked_through,
    not already a list-day. Float = the name's latest earlier list-day float."""
    sset = {L._as_date(s).isoformat() for s in sess}
    out = []
    for doc in coll_ro.find({"listed": True}, {"symbol": 1, "run_day": 1, "window": 1, "tracked_through": 1}):
        sym = str((doc or {}).get("symbol") or "").upper()
        rd, thr = iso_of(doc.get("run_day")), iso_of(doc.get("tracked_through"))
        if not sym or rd is None or thr is None:
            continue
        for iso in doc.get("window") or []:
            iso = iso_of(iso)
            if iso is None or iso not in sset or not (rd < iso <= thr) or (iso, sym) in have:
                continue
            prior = [(d, f) for d, f in (floats_by_sym or {}).get(sym, []) if d < iso and f]
            out.append({"date": iso, "symbol": sym, "t_seen": None, "float_card": prior[-1][1] if prior else None,
                        "setups": [], "src": "seat"})
    return sorted(out, key=lambda r: (r["date"], r["symbol"]))


RING_KEYS = ("id", "date", "symbol", "setup", "kind", "at_utc", "rang", "trigger", "stop", "r_pct", "thin", "plan")


def rings(store, sess) -> tuple:
    """(ring rows WITHOUT grades, {id: {"same", "next", "win30"}}) — EE.rows (🧠 that rang + live A+), kind in
    L.KINDS, an alert time on file."""
    EE = _ee()
    rows, _ = EE.rows(store, sess, store.ledger_docs(sess) or [])
    out, grades = [], {}
    for r in rows:
        if r.get("kind") not in K.KINDS or not isinstance(r.get("at_utc"), datetime):
            continue
        rec = {k: r.get(k) for k in RING_KEYS}
        rec["at_utc"] = L._aware(r["at_utc"]).isoformat()
        out.append(rec)
        ld = r.get("ledger_doc") if isinstance(r.get("ledger_doc"), dict) else {}
        grades[r["id"]] = {h: (ld.get(h) if isinstance(ld.get(h), dict) else None) for h in ("same", "next", "win30")}
    return out, grades


def last_graded(rings_: list, grades: dict, horizon: str) -> Optional[str]:
    """The last session whose every ring carries that stored column (presence only — no value is read)."""
    by: dict = {}
    for r in rings_:
        g = (grades.get(r["id"]) or {}).get(horizon)
        by.setdefault(r["date"], []).append(isinstance(g, dict) and bool(g))
    ok = [d for d, v in sorted(by.items()) if v and all(v)]
    return ok[-1] if ok else None


def dump_minutes(db, need: list, out: str) -> dict:
    """Every (SYM, iso) in `need` from intraday_cache (find_one only, inside ee_data.ro_loader) → minutes/*.npz;
    stamps from runchart.cached_at on the RO handle. Nothing is fetched, nothing is written to Mongo."""
    from chart_maps.gajjala_watch import runchart as RC
    from sepa.symbols import for_massive
    EE = _ee()
    written, missing, stamps = 0, [], {}
    by_sym: dict = {}
    for sym, iso in sorted(set(map(tuple, need))):
        by_sym.setdefault(sym, []).append(iso)
    ro = EE.RO(db["intraday_cache"])
    with EE.ro_loader(db):
        for sym, isos in by_sym.items():
            got = RC.cached_at(sym, isos, coll=ro)
            for iso in isos:
                df = DT._mongo_get_day(for_massive(sym), date.fromisoformat(iso))
                df = DT._filter_sessions(df, True, True) if df is not None and not df.empty else None
                if save_bars(out, sym, iso, df):
                    written += 1
                    if iso in got:
                        stamps[f"{sym}|{iso}"] = got[iso].isoformat()
                else:
                    missing.append([sym, iso])
    return {"written": written, "missing": missing, "stamps": stamps}


def stride_symbols(symbols: list, limit: Optional[int]) -> list:
    """The smoke sample: every k-th name of the sorted list (k = len // limit) — never the first N names."""
    syms = sorted(set(symbols))
    if not limit or limit >= len(syms):
        return syms
    k = max(len(syms) // limit, 1)
    return syms[::k][:limit]


# ── features (stage `features`) ─────────────────────────────────────────────────────────────────────────────────
def counts(units: list, cal_idx: dict, lookback: int, flag: str = "p_hi") -> None:
    """Per list-day: n_list (days on our list), n_any, n_hi (from `flag` — the placebo recounts through this),
    unknown_prior and burn_in, over the trailing `lookback` MARKET sessions, today included."""
    by: dict = {}
    for u in units:
        by.setdefault(u["symbol"], []).append(u)
    for lst in by.values():
        lst.sort(key=lambda u: cal_idx[u["date"]])
        for i, u in enumerate(lst):
            di = cal_idx[u["date"]]
            prior = [v for v in lst[:i] if 0 < di - cal_idx[v["date"]] <= lookback - 1]
            u["n_list"] = 1 + len(prior)
            u["n_any"] = int(bool(u.get("p_any"))) + sum(int(bool(v.get("p_any"))) for v in prior)
            u["n_hi"] = int(bool(u.get(flag))) + sum(int(bool(v.get(flag))) for v in prior)
            u["unknown_prior"] = sum(int(bool(v.get("unknown"))) for v in prior)
            u["known_prior_hi"] = sum(int(bool(v.get(flag))) for v in prior if not v.get("unknown"))
            u["burn_in"] = di < lookback - 1


def edges(units: list) -> dict:
    """{pop: {"gain", "float"}} = np.median over EVERY unit of the population (cut before any outcome exists)."""
    out = {}
    for pop in POPS:
        us = [u for u in units if pop in (u.get("pops") or ())]
        g = [u["gain"] for u in us if u.get("gain") is not None]
        f = [u["ln_float"] for u in us if u.get("ln_float") is not None]
        out[pop] = {"gain": float(np.median(g)) if g else None, "float": float(np.median(f)) if f else None,
                    "n": len(us)}
    return out


def _panel_row(daily: dict, iso: str) -> Optional[int]:
    if not daily:
        return None
    try:
        return daily["d"].index(iso)
    except ValueError:
        return None


def _load_daily(out: str, sym: str) -> Optional[dict]:
    p = path(out, "daily", f"{safe(sym)}.json")
    if not os.path.exists(p):
        return None
    d = jload(p)
    return d if isinstance(d, dict) and d.get("d") else None


def _split_rec(out: str, sym: str) -> Optional[dict]:
    p = path(out, "splits", f"{safe(sym)}.json")
    return jload(p) if os.path.exists(p) else None


def _factor(split_rec, iso):
    from importlib import import_module
    mod = import_module(f"{__package__}.ptag_outcomes") if __package__ else import_module("ptag_outcomes")
    return mod.factor((split_rec or {}).get("splits") or [], iso)


def _cell_code(price_side, gain_half) -> int:
    a = {None: 2, False: 0, True: 1}[price_side]
    b = {None: 2, False: 0, True: 1}[gain_half]
    return a * (2 + 1) + b


def _prev_close_raw(out, sym, iso, cal, cidx, daily, srec) -> Optional[float]:
    prev = add_days(cal, cidx, iso, -1)
    if prev is None:
        return None
    pb = load_bars(out, sym, prev)
    if pb is not None:
        rth = [i for i, s in enumerate(pb["session"]) if s == "rth" and math.isfinite(pb["c"][i])]
        if rth:
            return float(pb["c"][rth[-1]])
    i = _panel_row(daily, prev)
    if i is None:
        return None
    return float(daily["c"][i]) * _factor(srec, prev)


def features(out: str, *, now) -> dict:
    """features.jsonl (one row per list-day `ld` and per ring `ring`), edges.json, guards.json. Reads lists, rings,
    minutes, stamps, splits and the daily panel at or before each anchor; never grades.json.gz, never an outcome."""
    refuse_after_outcomes(out)
    lists = jload(path(out, "lists.json"))
    rings_ = jload(path(out, "rings.json"))
    stamps = jload(path(out, "stamps.json")) if os.path.exists(path(out, "stamps.json")) else {}
    cal = lists["cal"]
    cidx = cal_index(cal)
    lds = [dict(u) for u in lists["list_days"]]
    guards: dict = {"reasons": {}, "split_rescaled": [], "split_unchecked": 0, "rings_without_list_day": 0}
    cache_daily: dict = {}
    cache_split: dict = {}

    def daily_of(sym):
        if sym not in cache_daily:
            cache_daily[sym] = _load_daily(out, sym)
        return cache_daily[sym]

    def split_of(sym):
        if sym not in cache_split:
            cache_split[sym] = _split_rec(out, sym)
        return cache_split[sym]

    def bump(reason):
        guards["reasons"][reason] = guards["reasons"].get(reason, 0) + 1

    for u in lds:
        sym, iso = u["symbol"], u["date"]
        u["type"] = "ld"
        u["uid"] = f"ld|{iso}|{sym}"
        bars = load_bars(out, sym, iso)
        srec = split_of(sym)
        scale = scale_of(iso, stamps.get(f"{sym}|{iso}"), srec, now) if bars is not None else "no_bars"
        u["scale"] = scale
        vol = pm_final(bars, iso) if scale == "ok" else None
        u["pm_vol"] = vol
        if scale != "ok":
            pct, why = None, scale
            if scale == "split_rescaled":
                guards["split_rescaled"].append({"symbol": sym, "date": iso})
            if scale == "split_unchecked":
                guards["split_unchecked"] += 1
        else:
            pct, why = pct_of(sym, vol, u.get("float_card"), iso)
            if why == "float_suspect":
                why = "no_float"
        u["pct"] = pct
        u["reason"] = why
        u["p_any"] = pct is not None
        u["p_hi"] = bool(pct is not None and pct >= K.CUT_PCT)
        u["unknown"] = pct is None and why != "no_volume"
        bump(why or "ok")
        t_seen = aware(u.get("t_seen"))
        a = RSEAT.play_day(iso, t_seen) if t_seen is not None else date.fromisoformat(iso)
        u["anchor"] = a.isoformat()
        u["seen_after_close"] = u["anchor"] != iso
        u["ln_float"] = math.log(u["float_card"]) if pos(u.get("float_card")) else None
        daily = daily_of(sym)
        ia = _panel_row(daily, u["anchor"])
        ip = _panel_row(daily, add_days(cal, cidx, u["anchor"], -1) or "")
        if ia is not None:
            u["px"] = float(daily["c"][ia]) * _factor(srec, u["anchor"])
            u["gain"] = (float(daily["c"][ia]) / float(daily["c"][ip]) - 1) * 100 if ip is not None else None
        else:
            u["px"], u["gain"] = None, None
        u["price_side"] = (u["px"] < K.SUB_DOLLAR) if u["px"] is not None else None
    counts(lds, cidx, K.LOOKBACK)
    for u in lds:
        u["pops"] = ["all"] + (["hi"] if u["p_hi"] else [])
        if u["burn_in"]:
            bump("burn_in")
        if u["unknown_prior"]:
            bump("unknown_prior")
    by_ld = {(u["date"], u["symbol"]): u for u in lds}

    rrows = []
    first: dict = {}
    first_a: dict = {}
    for r in rings_:
        key = (r["date"], r["symbol"])
        rk = (r["at_utc"], K.KINDS.index(r["kind"]), r.get("setup") or "")
        if key not in first or rk < first[key][0]:
            first[key] = (rk, r["id"])
        if r["kind"] == K.KINDS[1] and (key not in first_a or rk < first_a[key][0]):
            first_a[key] = (rk, r["id"])
    r1_ids = {v[1] for v in first.values()}
    ra_ids = {v[1] for v in first_a.values()}
    for r in rings_:
        sym, iso = r["symbol"], r["date"]
        T = aware(r["at_utc"])
        u = by_ld.get((iso, sym))
        if u is None:
            guards["rings_without_list_day"] += 1
        bars = load_bars(out, sym, iso)
        srec = split_of(sym)
        scale = scale_of(iso, stamps.get(f"{sym}|{iso}"), srec, now) if bars is not None else "no_bars"
        fl = u.get("float_card") if u else None
        vol = pm_asof(bars, iso, T) if scale == "ok" else None
        if scale != "ok":
            pct, why = None, scale
        else:
            pct, why = pct_of(sym, vol, fl, iso)
            if why == "float_suspect":
                why = "no_float"
        p_hi = bool(pct is not None and pct >= K.CUT_PCT)
        row = {"type": "ring", "uid": f"ring|{r['id']}", "id": r["id"], "date": iso, "symbol": sym,
               "kind": r["kind"], "setup": r.get("setup"), "rang": r.get("rang"), "plan": r.get("plan"),
               "thin": bool(r.get("thin")), "r_pct": num(r.get("r_pct")), "at_utc": r["at_utc"],
               "play_day": RSEAT.play_day(iso, T).isoformat(), "r1": r["id"] in r1_ids, "ra": r["id"] in ra_ids,
               "scale": scale, "pm_vol_asof": vol, "pct_asof": pct, "reason": why, "p_any_asof": pct is not None,
               "p_hi_asof": p_hi, "float_card": fl,
               "ld_uid": u["uid"] if u else None, "ld_p_hi": bool(u and u["p_hi"]),
               "ld_burn_in": bool(u["burn_in"]) if u else None,
               "unknown_prior": u["unknown_prior"] if u else None, "n_list": u["n_list"] if u else None,
               "pct_today": u["pct"] if u else None,
               "n_hi_asof": (int(p_hi) + (u["n_hi"] - int(bool(u["p_hi"])))) if u else None,
               "ln_float": math.log(fl) if pos(fl) else None}
        j = j_of(bars, T) if bars is not None else 0
        if bars is not None and j > 0 and scale == "ok":
            b = cut(bars, j)
            ok = np.isfinite(b["h"]) & np.isfinite(b["l"]) & np.isfinite(b["c"]) & (b["c"] > 0)
            rng = (b["h"][ok] - b["l"][ok]) / b["c"][ok] * 100
            row["bar_rng"] = float(np.median(rng)) if len(rng) else None
            row["px"] = float(b["c"][j - 1]) if math.isfinite(b["c"][j - 1]) else None
        else:
            row["bar_rng"], row["px"] = None, None
        prev = _prev_close_raw(out, sym, iso, cal, cidx, daily_of(sym), srec) if row["px"] is not None else None
        row["gain"] = (row["px"] / prev - 1) * 100 if row["px"] is not None and prev else None
        row["price_side"] = (row["px"] < K.SUB_DOLLAR) if row["px"] is not None else None
        row["pops"] = ["r1"] if row["r1"] else []
        rrows.append(row)

    units = lds + rrows
    ed = edges(units)
    for u in units:
        pop = "r1" if u["type"] == "ring" else ("hi" if u.get("p_hi") else "all")
        e = ed.get(pop) or {}
        u["gain_half"] = (u["gain"] > e["gain"]) if u.get("gain") is not None and e.get("gain") is not None else None
        u["float_half"] = (u["ln_float"] > e["float"]) if (u.get("ln_float") is not None
                                                           and e.get("float") is not None) else None
        u["cell"] = _cell_code(u.get("price_side"), u.get("gain_half"))
        if u["type"] == "ld":
            u["edge_pop"] = pop
            ea = ed.get("all") or {}
            gh = (u["gain"] > ea["gain"]) if u.get("gain") is not None and ea.get("gain") is not None else None
            u["cell_all"] = _cell_code(u.get("price_side"), gh)
    jsonl_write(path(out, "features.jsonl"), units)
    jdump(path(out, "edges.json"), ed)
    guards["n_list_days"], guards["n_rings"] = len(lds), len(rrows)
    guards["n_r1"], guards["n_ra"] = len(r1_ids), len(ra_ids)
    jdump(path(out, "guards.json"), guards)
    return {"list_days": len(lds), "rings": len(rrows), "guards": guards}


# ── halves (dates only) ──────────────────────────────────────────────────────────────────────────────────────────
def halves_of(dates: list, k: int, cal_idx: dict) -> dict:
    """Sorted distinct unit dates: first len // 2 = H1, the rest H2. `embargoed(anchor_iso)` → True when an H1 unit's
    forward window (anchor + k market days) reaches the first H2 date."""
    ds = sorted(set(dates))
    h = len(ds) // 2
    h1, h2 = ds[:h], ds[h:]
    cut_i = cal_idx.get(h2[0]) if h2 else None

    def embargoed(anchor_iso: str) -> bool:
        ai = cal_idx.get(anchor_iso)
        return cut_i is not None and ai is not None and ai + k >= cut_i

    return {"H1": set(h1), "H2": set(h2), "cut": h2[0] if h2 else None, "k": k, "embargoed": embargoed}


# ── floors (stage `floors`) ──────────────────────────────────────────────────────────────────────────────────────
CELL_K = {"q1.trade": 0, "q2.hi.ret": K.PRIMARY_K, "q2.hi.trade": 0, "q3.hi.did": K.PRIMARY_K}


def _due(cal, cidx, anchor, k, last) -> bool:
    a = add_days(cal, cidx, anchor, k)
    return a is not None and last is not None and a <= last


def cell_units(feats: list, cell: str, cal: list, cidx: dict, last_daily: Optional[str],
               last_same: Optional[str]) -> list:
    """The cell's population as far as it is known WITHOUT a grade: [{"uid", "date", "symbol", "anchor", "label",
    "cell"}] (an upper bound on the fills for the ring cells)."""
    out = []
    lds = {u["uid"]: u for u in feats if u["type"] == "ld"}
    for u in feats:
        if cell == "q1.trade":
            if (u["type"] != "ring" or not u["r1"] or u.get("pct_asof") is None or u.get("plan") != K.PLAN_OK
                    or u.get("thin") or last_same is None or u["play_day"] > last_same):
                continue
            out.append({"uid": u["uid"], "date": u["date"], "symbol": u["symbol"], "anchor": u["play_day"],
                        "label": bool(u["p_hi_asof"]), "cell": u.get("rang") or ""})
        elif cell == "q2.hi.ret":
            if (u["type"] != "ld" or not u["p_hi"] or u["burn_in"] or u["unknown_prior"]
                    or not _due(cal, cidx, u["anchor"], K.PRIMARY_K, last_daily)):
                continue
            out.append({"uid": u["uid"], "date": u["date"], "symbol": u["symbol"], "anchor": u["anchor"],
                        "label": u["n_hi"] >= K.REPEAT_MIN, "cell": u["cell"]})
        else:
            if u["type"] != "ring" or not u["r1"] or not u.get("p_hi_asof") or u.get("ld_uid") is None:
                continue
            ld = lds.get(u["ld_uid"])
            if ld is None or ld["burn_in"] or ld["unknown_prior"] or u.get("plan") != K.PLAN_OK or u.get("thin"):
                continue
            if last_same is None or u["play_day"] > last_same:
                continue
            if cell == "q3.hi.did" and not _due(cal, cidx, u["play_day"], K.PRIMARY_K, last_daily):
                continue
            out.append({"uid": u["uid"], "date": u["date"], "symbol": u["symbol"], "anchor": u["play_day"],
                        "label": u["n_hi_asof"] >= K.REPEAT_MIN, "cell": u["cell"]})
    return out


def floor_row(units: list) -> dict:
    """{"n1","n0","names1","names0","dates_contrib"} over units inside a date × cell holding BOTH arms."""
    groups: dict = {}
    for u in units:
        groups.setdefault((u["date"], u["cell"]), []).append(u)
    contrib = [u for g in groups.values() if any(x["label"] for x in g) and not all(x["label"] for x in g) for u in g]
    one = [u for u in contrib if u["label"]]
    zero = [u for u in contrib if not u["label"]]
    return {"n1": len(one), "n0": len(zero), "names1": len({u["symbol"] for u in one}),
            "names0": len({u["symbol"] for u in zero}), "dates_contrib": len({u["date"] for u in contrib})}


ARM_KEYS = ("n1", "n0", "names1", "names0")


def scopes(units: list, k: int, cidx: dict) -> dict:
    """{"H1", "H2", "ALL"} unit lists — H1 minus the embargoed units."""
    hv = halves_of([u["date"] for u in units], k, cidx)
    h1 = [u for u in units if u["date"] in hv["H1"] and not hv["embargoed"](u["anchor"])]
    h2 = [u for u in units if u["date"] in hv["H2"]]
    return {"H1": h1, "H2": h2, "ALL": units, "embargoed": sum(1 for u in units if u["date"] in hv["H1"]) - len(h1)}


def judge(rows: dict, last_daily: Optional[str], cal: list, cidx: dict) -> dict:
    """alive / failed / short_by / testable_from from the three scope rows (§3.4.1)."""
    failed, short = [], {}
    for sc in ("H1", "H2", "ALL"):
        for key in ARM_KEYS:
            if rows[sc][key] < K.MIN_N:
                failed.append(f"{sc}.{key}")
                short[f"{sc}.{key}"] = K.MIN_N - rows[sc][key]
    if rows["ALL"]["dates_contrib"] < K.MIN_DATES:
        failed.append("ALL.dates_contrib")
        short["ALL.dates_contrib"] = K.MIN_DATES - rows["ALL"]["dates_contrib"]
    testable = None
    if failed == ["ALL.dates_contrib"] and last_daily:
        d = date.fromisoformat(last_daily)
        for _ in range(short["ALL.dates_contrib"]):
            d = RX.next_market_day(d)
        testable = d.isoformat()
    return {"alive": not failed, "failed": failed, "short_by": short, "testable_from": testable}


def floors(out: str) -> dict:
    """floors.json — counts only. Opens features.jsonl, rings.json, edges.json, lists.json, the daily dates, splits and
    the parity floats; never grades.json.gz, never an outcome."""
    refuse_after_outcomes(out)
    feats = jsonl_read(path(out, "features.jsonl"))
    lists = jload(path(out, "lists.json"))
    jload(path(out, "edges.json"))
    jload(path(out, "rings.json"))
    cal = lists["cal"]
    cidx = cal_index(cal)
    win = lists.get("window") or {}
    last_daily = last_daily_of(out) or win.get("last_daily")
    last_same = win.get("last_graded_same")
    cells: dict = {}
    for cell in K.CANDIDATE_CELLS:
        units = cell_units(feats, cell, cal, cidx, last_daily, last_same)
        sc = scopes(units, CELL_K[cell], cidx)
        rows = {s: floor_row(sc[s]) for s in ("H1", "H2", "ALL")}
        j = judge(rows, last_daily, cal, cidx)
        rec = {"H1": rows["H1"], "H2": rows["H2"], "ALL": rows["ALL"], "embargoed": sc["embargoed"], **j}
        if cell in K.COUNT_CELLS:
            rec["dropped_unknown_prior"] = dropped_unknown(feats, cell, cal, cidx, last_daily, last_same)
        cells[cell] = rec
    live = [c for c in K.CANDIDATE_CELLS if cells[c]["alive"]]
    body = {"cells": cells, "live": live, "family_k": len(live), "date_floor": K.MIN_DATES, "name_floor": K.MIN_N,
            "last_daily": last_daily, "last_graded_same": last_same, "float_flips": float_flips(out, feats, cidx)}
    jdump(path(out, "floors.json"), body)
    return body


def dropped_unknown(feats, cell, cal, cidx, last_daily, last_same) -> dict:
    """Units lost to unknown_prior > 0 (C7): repeat_certain when the KNOWN days alone give n_hi >= REPEAT_MIN."""
    lds = {u["uid"]: u for u in feats if u["type"] == "ld"}
    rc = und = 0
    names = set()
    for u in feats:
        if cell == "q2.hi.ret":
            if (u["type"] != "ld" or not u["p_hi"] or u["burn_in"] or not u["unknown_prior"]
                    or not _due(cal, cidx, u["anchor"], K.PRIMARY_K, last_daily)):
                continue
            known = int(bool(u["p_hi"])) + u["known_prior_hi"]
        else:
            if u["type"] != "ring" or not u["r1"] or not u.get("p_hi_asof") or u.get("ld_uid") not in lds:
                continue
            ld = lds[u["ld_uid"]]
            if ld["burn_in"] or not ld["unknown_prior"] or last_same is None or u["play_day"] > last_same:
                continue
            if cell == "q3.hi.did" and not _due(cal, cidx, u["play_day"], K.PRIMARY_K, last_daily):
                continue
            known = 1 + ld["known_prior_hi"]
        if known >= K.REPEAT_MIN:
            rc += 1
        else:
            und += 1
        names.add(u["symbol"])
    return {"repeat_certain": rc, "undetermined": und, "names": len(names)}


def float_flips(out: str, feats: list, cidx: dict) -> dict:
    """Per date half, the list-days whose p_hi changes when the card float is swapped for TODAY's float carried back
    through ptag_outcomes.factor (splits only — no outcome). Nothing is repaired; printed beside every `hi` cell."""
    pfile = path(out, "parity.json")
    today = (jload(pfile).get("floats_today") or {}) if os.path.exists(pfile) else {}
    lds = [u for u in feats if u["type"] == "ld" and u.get("pm_vol") is not None and u.get("p_any")]
    hv = halves_of([u["date"] for u in lds], 0, cidx)
    out_ = {h: {"n": 0, "flips": 0, "to_hi": 0, "from_hi": 0} for h in ("H1", "H2")}
    for u in lds:
        ft = pos(today.get(u["symbol"]))
        if ft is None:
            continue
        f = _factor(_split_rec(out, u["symbol"]), u["date"])
        if not f:
            continue
        pct_t, _why = pct_of(u["symbol"], u["pm_vol"], ft / f, u["date"])
        if pct_t is None:
            continue
        h = "H1" if u["date"] in hv["H1"] else "H2"
        hi_t = pct_t >= K.CUT_PCT
        out_[h]["n"] += 1
        if hi_t != u["p_hi"]:
            out_[h]["flips"] += 1
            out_[h]["to_hi" if hi_t else "from_hi"] += 1
    return out_


def last_daily_of(out: str) -> Optional[str]:
    """The latest session in the daily panel (any symbol) — the forward clock's end."""
    p = path(out, "daily", "_meta.json")
    if os.path.exists(p):
        return jload(p).get("last_daily")
    return None


def read_grades(out: str) -> dict:
    """The sealed grades — `outcomes` and `case` only."""
    with gzip.open(path(out, "grades.json.gz"), "rt", encoding="utf-8") as fh:
        return json.load(fh)


def write_grades(out: str, grades: dict) -> None:
    with gzip.open(path(out, "grades.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump(grades, fh, sort_keys=True, default=str)
