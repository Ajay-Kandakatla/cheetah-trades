"""🅿️ tag study — CLI, stages, guards, the three Massive stages, freezes, parity, verify, render and the CABO case
(design §3.7, §3.9, §3.10; WP-R, 2026-12-13).

    python -u /tmp/ptag/ptag_study.py --stage <stage> --out /out [--prereg-commit H] [--check] [--limit N]
                                      [--draws N] [--shared-key-hours] [--cell C]

Stages, in order: cohort · splits · fill · daily · features · floors · freeze · case · outcomes · discover · confirm ·
verify · render. Read-only Mongo (every pymongo write is a recorded no-op, RS.block_writes); never 09:00–16:30 ET
(RS.refused_window — `render` exempt); key stages on a market day only outside 04:00–20:00 ET unless
--shared-key-hours. `--limit N` = a STRIDE sample of N names (never the first N) → `smoke: true`. The key and any URL
never reach a log; an exception logs its TYPE only. Research only — never a gate, sort, push, alert, lane or
Auto-Pilot input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

import numpy as np

if __package__:
    from . import ptag_cohort as CO
    from . import ptag_const as K
    from . import ptag_outcomes as OC
    from . import ptag_stats as ST
else:                                                       # pragma: no cover — run from /tmp/ptag in the container
    import ptag_cohort as CO
    import ptag_const as K
    import ptag_outcomes as OC
    import ptag_stats as ST

from catalysts.medical import reaction as RX
from chart_maps.gajjala import ledger as L
from daytrading import data as DT
from scripts import resiliency_study as RS

UTC = timezone.utc
ET = L.ET
HERE = os.path.dirname(os.path.abspath(__file__))
FREEZE_FILES = {1: ("lists.json", "rings.json", "features.jsonl", "edges.json", "guards.json", "floors.json"),
                2: ("discovery.json", "freeze1.json")}
OUTCOME_FILES = ("outcomes.jsonl", "outcomes_meta.json")      # either on disk = outcomes are open → freeze 1 is final
WORKTREE_SHA = "worktree_sha.json"


def log(msg: str) -> None:
    print(f"[{datetime.now(UTC).astimezone(ET).strftime('%Y-%m-%d %H:%M:%S')} ET] {msg}", flush=True)


# ── guards ───────────────────────────────────────────────────────────────────────────────────────────────────────
def guard(stage: str, now_et: datetime, *, shared_key_hours: bool = False) -> int:
    """K.EXIT_PAUSED inside 09:00–16:30 ET any day (render exempt); a key stage on a market day also refuses
    04:00–20:00 ET unless --shared-key-hours. Else K.EXIT_OK."""
    if stage == "render":
        return K.EXIT_OK
    if RS.refused_window(now_et):
        return K.EXIT_PAUSED
    if stage in K.KEY_STAGES and RX.is_market_day(now_et.date()) and not shared_key_hours:
        if DT.ET_PREMARKET_OPEN <= now_et.time() < DT.ET_AFTERHOURS_CLOSE:
            return K.EXIT_PAUSED
    return K.EXIT_OK


# ── freezes ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _sha(p: str) -> Optional[str]:
    if not os.path.exists(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def _freeze_body(out: str, n: int, script_dir: str, prereg: Optional[str]) -> dict:
    body = {f: _sha(CO.path(out, f)) for f in FREEZE_FILES[n]}
    if n == 1:
        for f in K.PTAG_FILES:
            if os.path.exists(os.path.join(script_dir, f)):
                body[f"script:{f}"] = _sha(os.path.join(script_dir, f))
        body["prereg"] = _sha(prereg) if prereg else None
    return body


def prereg_problem(prereg: Optional[str]) -> Optional[str]:
    """Why `prereg` cannot be hashed into freeze 1 (None = it can): absent, not on disk, not quoting `K.ASK` verbatim,
    or missing one of `K.CANDIDATE_CELLS` (design §4 WP-D; repair 2026-12-13 — a freeze 1 with `prereg: None` was
    possible and `check_freeze` then passed with no prereg)."""
    if not prereg:
        return "no --prereg given"
    if not os.path.isfile(prereg):
        return "the prereg file is not on disk"
    with open(prereg, encoding="utf-8") as fh:
        txt = fh.read()
    if K.ASK not in txt:
        return "the prereg does not quote K.ASK verbatim"
    gone = [c for c in K.CANDIDATE_CELLS if c not in txt]
    if gone:
        return f"the prereg does not list {gone}"
    return None


def freeze(out: str, n: int, *, script_dir: str = HERE, prereg: Optional[str] = None) -> str:
    """freeze{n}.json = sha256 of its inputs; returns the digest of the body. Freeze 1 refuses (CO.FreezeError) when a
    file is missing or the prereg is absent / unreadable / incomplete (`prereg_problem`), and ALWAYS once outcomes are
    open (`OUTCOME_FILES` on disk — audit 2026-12-13: a re-freeze with a new prereg after outcomes.jsonl was written
    passed discover/confirm/verify); a live count cell without ptag_repeat.py raises ST.InputsMissing. Freeze 1 also
    carries `prereg_sha256` at the top level (the same hash as files.prereg)."""
    if n == 1:
        opened = [f for f in OUTCOME_FILES if os.path.exists(CO.path(out, f))]
        if opened:
            raise CO.FreezeError(f"freeze 1: {opened} already on file — freeze 1 is never rewritten after outcomes "
                                 "are open")
        why = prereg_problem(prereg)
        if why:
            raise CO.FreezeError(f"freeze 1: {why}")
        fl = CO.jload(CO.path(out, "floors.json"))
        if any(c in K.COUNT_CELLS for c in fl.get("live") or []) and not os.path.exists(
                os.path.join(script_dir, "ptag_repeat.py")):
            raise ST.InputsMissing("a count cell is live and ptag_repeat.py is absent")
    body = _freeze_body(out, n, script_dir, prereg)
    missing = [f for f in FREEZE_FILES[n] if body.get(f) is None]
    if missing:
        raise CO.FreezeError(f"freeze {n}: missing {missing}")
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    doc = {"files": body, "digest": digest}
    if n == 1:
        doc["prereg_sha256"] = body["prereg"]
    CO.jdump(CO.path(out, f"freeze{n}.json"), doc)
    return digest


def head_stamp() -> str:
    """The commit stamped into cohort_meta / the artefact: PTAG_HEAD from the `docker exec -e` the chain passes on
    every stage (audit 2026-12-13 — the value fixed at `docker run` went stale). Missing or blank → ST.InputsMissing.
    Whether that commit carries backend/scripts/ptag_study.py is checked by the chain on the host, not here."""
    h = (os.getenv("PTAG_HEAD") or "").strip()
    if not h:
        raise ST.InputsMissing("PTAG_HEAD is not set — pass -e PTAG_HEAD=$(git -C <worktree> rev-parse --short=8 "
                               "HEAD) on the docker exec")
    return h


def write_worktree_sha(root: str, dest: str) -> dict:
    """<out>/worktree_sha.json for `parity` (engine_files): sha256 of every K.ENGINE_FILES under the host worktree's
    backend/ (`root`). Byte-identical to the smoke's file (indent 1, K.ENGINE_FILES order)."""
    body = _sha_tree(root, K.ENGINE_FILES)
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, WORKTREE_SHA), "w", encoding="utf-8") as fh:
        json.dump(body, fh, indent=1)
    return body


def check_freeze(out: str, n: int, *, script_dir: str = HERE, prereg: Optional[str] = None) -> bool:
    p = CO.path(out, f"freeze{n}.json")
    if not os.path.exists(p):
        return False
    if n == 1 and prereg_problem(prereg):
        return False
    return CO.jload(p).get("files") == _freeze_body(out, n, script_dir, prereg)


# ── cohort (Mongo, RO) ───────────────────────────────────────────────────────────────────────────────────────────
class _CachedStore:
    """The RO store with the session's tracker docs read once."""

    def __init__(self, store):
        self._s, self._pot = store, {}

    def potentials(self, d):
        if d not in self._pot:
            self._pot[d] = self._s.potentials(d)
        return self._pot[d]

    def __getattr__(self, name):
        return getattr(self._s, name)


def _sha_tree(root: str, files) -> dict:
    return {f: _sha(os.path.join(root, f)) for f in files}


def stage_cohort(db, out: str, *, limit: Optional[int], now: datetime) -> dict:
    head = head_stamp()
    EE = CO._ee()
    from chart_maps.gajjala_watch import constants as WC
    from chart_maps.gg_tags import constants as GT
    from sepa.volume_movers import SHARES_COLL
    store = _CachedStore(EE.store_ro(db))
    sess = [d for d in EE.sessions(store) if store.potentials(d)]
    if not sess:
        raise CO.FreezeError("no tracker session on file")
    lds = CO.list_days(store, sess)
    rings_, grades = CO.rings(store, sess)
    keep = set(CO.stride_symbols([u["symbol"] for u in lds] + [r["symbol"] for r in rings_], limit))
    lds = [u for u in lds if u["symbol"] in keep]
    rings_ = [r for r in rings_ if r["symbol"] in keep]
    grades = {r["id"]: grades[r["id"]] for r in rings_}
    have = {(u["date"], u["symbol"]) for u in lds}
    fby: dict = {}
    for u in lds:
        fby.setdefault(u["symbol"], []).append((u["date"], u["float_card"]))
    seats = [s for s in CO.seat_days(EE.RO(db[WC.COLL_RUNTRACK]), sess, have, fby) if s["symbol"] in keep]
    need = {(u["symbol"], u["date"]) for u in lds}
    for r in rings_:
        need.add((r["symbol"], r["date"]))
        need.add((r["symbol"], L.session_bounds(r["date"], CO.aware(r["at_utc"]))["same_date"].isoformat()))
    dm = CO.dump_minutes(db, sorted(need), out)
    tags = []
    for d in EE.RO(db[GT.COLL]).find({}, {"symbol": 1, "session": 1, "pm.pct": 1, "pm.volume": 1, "_id": 0}):
        pm = d.get("pm") if isinstance(d.get("pm"), dict) else {}
        if str(d.get("symbol") or "").upper() in keep:
            tags.append({"symbol": str(d.get("symbol")).upper(), "session": d.get("session"),
                         "pct": CO.num(pm.get("pct")), "volume": CO.num(pm.get("volume"))})
    floats = {}
    for d in EE.RO(db[SHARES_COLL]).find({"$or": [{"_id": {"$in": sorted(keep)}}, {"symbol": {"$in": sorted(keep)}}]},
                                         {"float_shares": 1, "symbol": 1}):
        s = str(d.get("symbol") or d.get("_id") or "").upper()
        if s in keep and CO.pos(d.get("float_shares")):
            floats[s] = float(d["float_shares"])
    last = sess[-1]
    far = RX.add_market_days(last, max(K.HORIZONS) + K.MIN_DATES + K.LOOKBACK)
    window = {"first": sess[0].isoformat(), "last_session": last.isoformat(),
              "last_graded_same": CO.last_graded(rings_, grades, "same"),
              "last_graded_next": CO.last_graded(rings_, grades, "next"), "sessions": len(sess),
              "burn_in_until": RX.add_market_days(sess[0], K.LOOKBACK - 2).isoformat()}
    CO.jdump(CO.path(out, "lists.json"), {"sessions": [s.isoformat() for s in sess], "cal": CO.calendar(sess[0], far),
                                         "list_days": lds, "seat_days": seats, "window": window})
    CO.jdump(CO.path(out, "rings.json"), rings_)
    CO.write_grades(out, grades)
    CO.jdump(CO.path(out, "stamps.json"), dm["stamps"])
    CO.jdump(CO.path(out, "missing.json"), dm["missing"])
    CO.jdump(CO.path(out, "parity.json"), {"tags": tags, "floats_today": floats})
    app = os.getenv("PTAG_APP_ROOT", "/app")
    meta = {"study": K.STUDY, "at": now.isoformat(), "smoke": bool(limit), "limit": limit, "symbols": len(keep),
            "counts_by_src": {"pot": len(lds), "seat": len(seats)}, "rings": len(rings_),
            "minutes": {"written": dm["written"], "missing": len(dm["missing"])},
            "image": os.getenv("PTAG_IMAGE"), "head": head,
            "ee_sha": _sha_tree(os.getenv("PTAG_EE_ROOT", "/ee"), ("ee_data.py", "ee_core.py", "ee_const.py")),
            "engine_sha": _sha_tree(app, K.ENGINE_FILES), "attempted": list(RS.ATTEMPTED)}
    CO.jdump(CO.path(out, "cohort_meta.json"), meta)
    log(f"cohort: sessions {len(sess)} ({window['first']} → {window['last_session']}) · list-days {len(lds)} · "
        f"symbols {len(keep)} · rings {len(rings_)} · seat days {len(seats)} · minute days {dm['written']} · "
        f"missing {len(dm['missing'])} · stored tags {len(tags)} · today floats {len(floats)} · "
        f"graded same through {window['last_graded_same']}")
    return meta


# ── the Massive stages (Mongo switched off for the process) ─────────────────────────────────────────────────────
def _symbols(out: str) -> list:
    lists = CO.jload(CO.path(out, "lists.json"))
    rings_ = CO.jload(CO.path(out, "rings.json"))
    first: dict = {}
    for u in list(lists["list_days"]) + list(rings_):
        if u["symbol"] not in first or u["date"] < first[u["symbol"]]:
            first[u["symbol"]] = u["date"]
    return sorted(first.items())


def _paused(now_fn, stage, shared) -> bool:
    return guard(stage, now_fn().astimezone(ET), shared_key_hours=shared) != K.EXIT_OK


def stage_splits(out: str, pacer, *, now_fn: Callable, fetch: Optional[Callable] = None, shared: bool = False) -> int:
    if fetch is None:
        from chart_maps import drop10_tab as D10
        fetch = D10.fetch_splits_strict
    os.makedirs(CO.path(out, "splits"), exist_ok=True)
    queue = [(s, d, 0) for s, d in _symbols(out) if not os.path.exists(CO.path(out, "splits", f"{CO.safe(s)}.json"))]
    n_ok = n_fail = 0
    while queue:
        if _paused(now_fn, "splits", shared):
            return K.EXIT_PAUSED
        sym, first, tries = queue.pop(0)
        since = (date.fromisoformat(first) + timedelta(days=1)).isoformat()
        pacer.wait()
        try:
            got = fetch(sym, since)
            CO.jdump(CO.path(out, "splits", f"{CO.safe(sym)}.json"),
                     {"symbol": sym, "ok": True, "since": since, "splits": got})
            n_ok += 1
        except Exception as exc:                                # noqa: BLE001 — the URL carries the key
            if tries < 1:
                queue.append((sym, first, tries + 1))
            else:
                CO.jdump(CO.path(out, "splits", f"{CO.safe(sym)}.json"),
                         {"symbol": sym, "ok": False, "since": since, "splits": [], "error": type(exc).__name__})
                n_fail += 1
    log(f"splits: ok {n_ok} · unchecked {n_fail}")
    return K.EXIT_OK


def stage_fill(out: str, pacer, *, now_fn: Callable, fetch: Optional[Callable] = None, shared: bool = False) -> int:
    if fetch is None:
        from scripts import si_cradle_squeeze_study as CR
        fetch = CR.fetch_minutes
    missing = CO.jload(CO.path(out, "missing.json"))
    stamps = CO.jload(CO.path(out, "stamps.json"))
    still, n_ok = [], 0
    for i, (sym, iso) in enumerate(missing):
        if _paused(now_fn, "fill", shared):
            CO.jdump(CO.path(out, "missing.json"), still + [list(x) for x in missing[i:]])
            CO.jdump(CO.path(out, "stamps.json"), stamps)
            return K.EXIT_PAUSED
        day = date.fromisoformat(iso)
        if day > now_fn().astimezone(ET).date() or (day == now_fn().astimezone(ET).date()):
            still.append([sym, iso])
            continue
        pacer.wait()
        try:
            df = fetch(sym, day, day)
        except Exception:                                       # noqa: BLE001
            df = None
        df = DT._filter_sessions(df, True, True) if df is not None and not df.empty else None
        if CO.save_bars(out, sym, iso, df):
            stamps[f"{sym}|{iso}"] = now_fn().astimezone(UTC).isoformat()
            n_ok += 1
        else:
            still.append([sym, iso])
    CO.jdump(CO.path(out, "missing.json"), still)
    CO.jdump(CO.path(out, "stamps.json"), stamps)
    CO.jdump(CO.path(out, "fill_meta.json"), {"filled": n_ok, "still_missing": len(still)})
    log(f"fill: filled {n_ok} · still missing {len(still)}")
    return K.EXIT_OK


def stage_daily(out: str, pacer, *, now_fn: Callable, fetch: Optional[Callable] = None, shared: bool = False) -> int:
    if fetch is None:
        from sepa import prices as PR
        fetch = PR._fetch_massive
    os.makedirs(CO.path(out, "daily"), exist_ok=True)
    queue = [(s, 0) for s, _ in _symbols(out) if not os.path.exists(CO.path(out, "daily", f"{CO.safe(s)}.json"))]
    meta_p = CO.path(out, "daily", "_meta.json")
    meta = CO.jload(meta_p) if os.path.exists(meta_p) else {"none": []}
    while queue:
        if _paused(now_fn, "daily", shared):
            CO.jdump(meta_p, meta)
            return K.EXIT_PAUSED
        sym, tries = queue.pop(0)
        pacer.wait()
        try:
            df = fetch(sym, K.DAILY_PERIOD)
        except Exception:                                       # noqa: BLE001
            df = None
        if df is None or df.empty:
            if tries < 1:
                queue.append((sym, tries + 1))
            elif sym not in meta["none"]:
                meta["none"].append(sym)
            continue
        import pandas as pd
        idx = pd.DatetimeIndex(df.index)
        idx = idx.tz_localize("UTC") if idx.tz is None else idx
        days = [d.isoformat() for d in idx.tz_convert(ET).date]
        rec = {"symbol": sym, "d": days}
        for col, k in CO.SRC.items():
            rec[k] = [float(x) for x in df[col].to_numpy(dtype=float)]
        CO.jdump(CO.path(out, "daily", f"{CO.safe(sym)}.json"), rec)
    now_et = now_fn().astimezone(ET)
    today = now_et.date().isoformat()
    closed = set()
    n_files = 0
    for f in os.listdir(CO.path(out, "daily")):
        if f.endswith(".json") and not f.startswith("_"):
            n_files += 1
            for d in CO.jload(CO.path(out, "daily", f)).get("d") or []:
                if d < today or (d == today and not RS.refused_window(now_et) and now_et.time() >= DT.ET_RTH_CLOSE):
                    closed.add(d)
    meta["last_daily"] = max(closed) if closed else None
    CO.jdump(meta_p, meta)
    log(f"daily: symbols {n_files} · none {len(meta['none'])} · last_daily {meta['last_daily']}")
    return K.EXIT_OK


# ── the CABO case (Mongo RO, after freeze 1) ─────────────────────────────────────────────────────────────────────
def case(db, out: str, symbols) -> dict:
    """One row per session from the name's first list-day: on the 🧠 list (setups), 📅 seats, every ring with its
    stored grades, every push sent, the rebuilt 🅿️ and the stored chip, daily OHLC. His fills: printed as found in
    K.TRADE_COLLS — never inferred from Plaid or Alpaca."""
    EE = CO._ee()
    from chart_maps.gajjala_watch import constants as WC
    lists = CO.jload(CO.path(out, "lists.json"))
    rings_ = CO.jload(CO.path(out, "rings.json"))
    grades = CO.read_grades(out)
    feats = {u["uid"]: u for u in CO.jsonl_read(CO.path(out, "features.jsonl"))} if os.path.exists(
        CO.path(out, "features.jsonl")) else {}
    tags = (CO.jload(CO.path(out, "parity.json")) or {}).get("tags") or [] if os.path.exists(
        CO.path(out, "parity.json")) else []
    panel = OC.load_panel(out)
    res = {}
    for sym in symbols:
        lds = [u for u in lists["list_days"] if u["symbol"] == sym]
        if not lds:
            res[sym] = {"rows": [], "his_fills": None, "line": f"{sym}: not on our list in this record"}
            continue
        first = min(u["date"] for u in lds)
        P = panel.get(sym) or {}
        last = CO.last_daily_of(out) or lists["window"]["last_session"]
        days = [d for d in lists["cal"] if first <= d <= last]
        c_first = None
        if P.get("d") and first in P["d"]:
            c_first = P["c"][P["d"].index(first)]
        seats = list(EE.RO(db[WC.COLL_RUNTRACK]).find({"symbol": sym}, {"_id": 0, "run_day": 1, "rule": 1,
                                                                         "seat": 1, "window": 1, "listed": 1}))
        pushes = []
        for d in EE.RO(db["push_history"]).find({"ticker": sym}, {"_id": 0, "ts": 1, "title": 1}):
            ts = d.get("ts")
            if isinstance(ts, (int, float)):
                pushes.append({"at": datetime.fromtimestamp(int(ts), UTC).astimezone(ET).isoformat(),
                               "title": d.get("title")})
        rows = []
        for iso in days:
            u = next((x for x in lds if x["date"] == iso), None)
            f = feats.get(f"ld|{iso}|{sym}") or {}
            rr = []
            for r in rings_:
                if r["symbol"] == sym and r["date"] == iso:
                    g = grades.get(r["id"]) or {}
                    rr.append({"at": r["at_utc"], "kind": r["kind"], "setup": r.get("setup"),
                               "trigger": r.get("trigger"), "stop": r.get("stop"), "same": g.get("same"),
                               "next": g.get("next"), "win30": g.get("win30")})
            i = P["d"].index(iso) if P.get("d") and iso in P["d"] else None
            rows.append({"date": iso, "on_list": bool(u), "setups": (u or {}).get("setups"),
                         "seats": [s for s in seats if iso in (s.get("window") or [])],
                         "rings": rr, "pushes": [p for p in pushes if p["at"][:len(iso)] == iso],
                         "pm_rebuilt_pct": f.get("pct"),
                         "pm_stored_pct": next((t["pct"] for t in tags if t["symbol"] == sym
                                                and t["session"] == iso), None),
                         "n_any": f.get("n_any"), "n_hi": f.get("n_hi"),
                         "ohlc": ({k: P[k][i] for k in ("o", "h", "l", "c")} if i is not None else None),
                         "vs_first_close_pct": ((P["c"][i] / c_first - 1) * 100 if i is not None and c_first
                                                else None)})
        fills = {}
        for c in K.TRADE_COLLS:
            fills[c] = EE.RO(db[c]).count_documents({"$or": [{"symbol": sym}, {"ticker": sym}]})
        res[sym] = {"rows": rows, "his_fills": None if not any(fills.values()) else fills,
                    "trade_collections": fills,
                    "line": None}
    CO.jdump(CO.path(out, "case.json"), res)
    return res


# ── parity (no network) ──────────────────────────────────────────────────────────────────────────────────────────
def parity(out: str) -> dict:
    feats = CO.jsonl_read(CO.path(out, "features.jsonl"))
    par = CO.jload(CO.path(out, "parity.json")) if os.path.exists(CO.path(out, "parity.json")) else {}
    meta = CO.jload(CO.path(out, "cohort_meta.json"))
    lds = {(u["date"], u["symbol"]): u for u in feats if u["type"] == "ld"}
    ratios = []
    for t in par.get("tags") or []:
        u = lds.get((t.get("session"), t.get("symbol")))
        if u and u.get("pct") is not None and t.get("pct"):
            ratios.append(u["pct"] / t["pct"])
    st = {"session": sorted({t.get("session") for t in par.get("tags") or [] if t.get("session")}), "n": len(ratios)}
    if ratios:
        lo, md, hi = np.percentile(ratios, [100 - K.CI_PCT, (100 - K.CI_PCT + K.CI_PCT) / 2, K.CI_PCT])
        st.update(ratio_p5=ST.rnd(lo), ratio_p50=ST.rnd(md), ratio_p95=ST.rnd(hi),
                  within_tol=ST.rnd(100 * np.mean([abs(r - 1) * 100 <= K.PARITY_TOL_PCT for r in ratios])))
    pe = {"n": 0, "equal": 0, "max_abs_diff": None}
    diffs = []
    for u in feats:
        if u["type"] != "ring" or u.get("scale") != "ok":
            continue
        b = CO.load_bars(out, u["symbol"], u["date"])
        if b is None:
            continue
        at = CO.aware(u["at_utc"])
        f = CO.frame_of(b)
        et = f.index.tz_localize("UTC").tz_convert("America/New_York")
        import pandas as pd
        m = (et.time >= DT.ET_PREMARKET_OPEN) & (et.time < DT.ET_RTH_OPEN) & (et < pd.Timestamp(at))
        q = float(f["volume"][m].sum())
        mine = u.get("pm_vol_asof") or 0.0
        diffs.append(abs(q - mine))
    if diffs:
        pe = {"n": len(diffs), "equal": int(sum(d == 0 for d in diffs)), "max_abs_diff": float(max(diffs))}
    rg = {"n": 0, "equal": 0}
    nt = {"n": 0, "equal": 0}
    if os.path.exists(CO.path(out, "outcomes.jsonl")):
        for o in ST.iter_outcomes(out):
            if o["type"] == "ring" and o.get("regrade_equal") is not None:
                rg["n"] += 1
                rg["equal"] += int(bool(o["regrade_equal"]))
            if o["type"] == "ring" and o.get("fill") and o.get("exit_px"):
                nt["n"] += 1
                nt["equal"] += int(abs(OC.net_pct_split(o["fill"], o["exit_px"], o["exit_px"])
                                       - OC.DV.net_pct(o["exit_px"], o["fill"])) <= ST.TIE)
    ef = {"n": 0, "same": 0, "differ": []}
    wt = CO.path(out, "worktree_sha.json")
    if os.path.exists(wt):
        w = CO.jload(wt)
        for f, h in (meta.get("engine_sha") or {}).items():
            ef["n"] += 1
            if w.get(f) == h:
                ef["same"] += 1
            else:
                ef["differ"].append(f)
    return {"pm_engine": pe, "stored_tag": st, "regrade": rg, "net_pct": nt, "engine_files": ef}


# ── verify / render ──────────────────────────────────────────────────────────────────────────────────────────────
def verify(out: str, *, draws: int, seed: int) -> dict:
    """Re-derives every word, CELL and sealed line from the frozen files; a mismatch is a failed run."""
    art = CO.jload(CO.path(out, "ptag_study_measured.json"))
    conf = ST.confirm(out, draws=draws, seed=seed, write=False)
    fl = ST.floors_of(out)
    bad = []
    if json.dumps(conf["words"], sort_keys=True) != json.dumps(art["words"], sort_keys=True):
        bad.append("words")
    if json.dumps(conf["cells"], sort_keys=True, default=str) != json.dumps(
            CO.jload(CO.path(out, "confirm.json"))["cells"], sort_keys=True, default=str):
        bad.append("cells")
    allowed = {"sealed", "floors", "testable_from", "line"}
    for c, blk in (art.get("repeat_hi") or {}).items():
        if blk.get("sealed"):
            if set(blk) - allowed:
                bad.append(f"repeat_hi.{c}.keys")
            if blk.get("line") != ST.sealed_line(fl, c) or art["words"][c]["line"] != ST.sealed_line(fl, c):
                bad.append(f"repeat_hi.{c}.line")
    if json.dumps(art.get("floors"), sort_keys=True) != json.dumps(fl, sort_keys=True):
        bad.append("floors")
    f1 = CO.jload(CO.path(out, "freeze1.json")) if os.path.exists(CO.path(out, "freeze1.json")) else {}
    if not art.get("prereg_sha256") or art.get("prereg_sha256") != (f1.get("files") or {}).get("prereg"):
        bad.append("prereg_sha256")
    res = {"ok": not bad, "mismatches": bad}
    CO.jdump(CO.path(out, "verify.json"), res)
    return res


def render(out: str) -> str:
    art = CO.jload(CO.path(out, "ptag_study_measured.json"))
    lines = [f"🅿️ tag study {art['study']} — window {art['window']}",
             "The 🅿️ history is rebuilt on the 🧠 tracker's names with the card's float — what the chip would have "
             "shown, not what he saw." + ("  SMOKE — not a result." if art.get("smoke") else "")]
    for c in K.CANDIDATE_CELLS:
        w = art["words"].get(c) or {}
        lines.append(f"{w.get('line')}")
    r = (art.get("q1") or {}).get("reach") or {}
    lines.append("reach +{win}% (described, seen on 12-10): {m1} vs {m0}, effect {e} CI {ci}; new sessions {n}".format(
        win=K.WIN_PCT, m1=r.get("mean1"), m0=r.get("mean0"), e=r.get("effect"), ci=r.get("ci_used"),
        n=((art.get("q1") or {}).get("new_sessions") or {}).get("n")))
    tp = ((art.get("list_days") or {}).get("two_plus_vs_one") or {}).get(f"ret_net_{K.PRIMARY_K}") or {}
    lines.append("days on our list — 2+ days vs first day: {e}% at {k} sessions after costs (CI {ci}) — described, "
                 "not tested".format(e=tp.get("effect"), k=K.PRIMARY_K, ci=tp.get("ci_used")))
    for sym, rec in (art.get("case") or {}).items():
        lines.append(f"{sym}: in the ≥ {K.CUT_PCT:g}% cohort on {rec.get('in_hi_cohort')} list-days; his fills: "
                     f"{'not on file' if not rec.get('his_fills') else rec['his_fills']}")
    txt = "\n".join(lines) + "\n"
    with open(CO.path(out, "ptag_study_results_2026_12_13.txt"), "w", encoding="utf-8") as fh:
        fh.write(txt)
    return txt


# ── main ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _db():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"])[os.environ["MONGO_DB"]]


def main(argv=None, *, now=None, db_factory: Optional[Callable] = None, fetchers: Optional[dict] = None,
         pacer=None) -> int:
    ap = argparse.ArgumentParser(description="🅿️ tag study (read-only)")
    ap.add_argument("--stage", required=True, choices=K.STAGES)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prereg-commit", default=None)
    ap.add_argument("--prereg", default=None)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--draws", type=int, default=K.DRAWS)
    ap.add_argument("--seed", type=int, default=K.SEED)
    ap.add_argument("--cell", action="append", default=None)
    ap.add_argument("--shared-key-hours", action="store_true")
    a = ap.parse_args(argv)
    fetchers = fetchers or {}
    RS.block_writes()

    def now_fn():
        return now if now is not None else datetime.now(UTC)

    rc = guard(a.stage, now_fn().astimezone(ET), shared_key_hours=a.shared_key_hours)
    if rc != K.EXIT_OK:
        log(f"{a.stage}: paused by the clock guard")
        return rc
    out = a.out
    os.makedirs(out, exist_ok=True)
    try:
        rc = _run(a, out, now_fn, db_factory or _db, fetchers, pacer)
    except ST.Sealed as exc:
        log(f"{a.stage}: SEALED {exc}")
        rc = K.EXIT_SEALED
    except CO.FreezeError as exc:
        log(f"{a.stage}: FREEZE {exc}")
        rc = K.EXIT_FREEZE
    except ST.InputsMissing as exc:
        log(f"{a.stage}: INPUTS {exc}")
        rc = K.EXIT_INPUTS
    except Exception as exc:                                    # noqa: BLE001 — the TYPE only (a URL may carry the key)
        log(f"{a.stage}: failed with {type(exc).__name__}")
        rc = 1
    if RS.ATTEMPTED:
        log(f"{a.stage}: attempted writes {sorted(set(RS.ATTEMPTED))}")
        rc = rc or K.EXIT_INPUTS
    if rc == K.EXIT_OK:
        with open(CO.path(out, f"{a.stage}.done"), "w") as fh:
            fh.write(datetime.now(UTC).isoformat() + "\n")
    return rc


def _pacer(p):
    if p is not None:
        return p
    from scripts import si_cradle_squeeze_study as CR
    return CR.Pacer(K.PACE_SEC)


def _run(a, out, now_fn, db_factory, fetchers, pacer) -> int:
    s = a.stage
    smoke = a.draws < K.DRAWS
    if s == "cohort":
        stage_cohort(db_factory(), out, limit=a.limit, now=now_fn())
    elif s == "splits":
        return stage_splits(out, _pacer(pacer), now_fn=now_fn, fetch=fetchers.get("splits"), shared=a.shared_key_hours)
    elif s == "fill":
        return stage_fill(out, _pacer(pacer), now_fn=now_fn, fetch=fetchers.get("minutes"), shared=a.shared_key_hours)
    elif s == "daily":
        return stage_daily(out, _pacer(pacer), now_fn=now_fn, fetch=fetchers.get("daily"), shared=a.shared_key_hours)
    elif s == "features":
        r = CO.features(out, now=now_fn())
        g = r["guards"]
        log(f"features: list-days {r['list_days']} · rings {r['rings']} · r1 {g['n_r1']} · ra {g['n_ra']} · "
            f"reasons {g['reasons']} · split_rescaled {len(g['split_rescaled'])} · rings without a list-day "
            f"{g['rings_without_list_day']}")
    elif s == "floors":
        fl = CO.floors(out)
        for c in K.CANDIDATE_CELLS:
            rec = fl["cells"][c]
            log(f"floors {c}: alive {rec['alive']} · ALL {rec['ALL']} · H1 {rec['H1']} · H2 {rec['H2']} · "
                f"failed {rec['failed']} · testable_from {rec['testable_from']}")
        log(f"floors: live {fl['live']} · family_k {fl['family_k']} · float_flips {fl['float_flips']}")
    elif s == "freeze":
        d = freeze(out, 1, prereg=a.prereg)
        log(f"freeze 1: {d}")
    elif s == "case":
        if not check_freeze(out, 1, prereg=a.prereg):
            raise CO.FreezeError("case runs after freeze 1")
        case(db_factory(), out, K.CASE_SYMBOLS)
    elif s == "outcomes":
        if a.check:
            body = OC.outcomes(out, None, check=True)
            log(f"outcomes --check: rows {body['rows']} · drops {body['drops']}")
        else:
            OC.outcomes(out, a.prereg_commit, check=False,
                        freeze_ok=lambda: check_freeze(out, 1, prereg=a.prereg))
    elif s == "discover":
        if not check_freeze(out, 1, prereg=a.prereg):
            raise CO.FreezeError("freeze 1 does not match")
        fl = ST.floors_of(out)
        for c in a.cell or []:
            if c not in (fl.get("live") or []):
                raise ST.Sealed(c)
        ST.discover(out, draws=a.draws, seed=a.seed)
        log(f"freeze 2: {freeze(out, 2)}")
    elif s == "confirm":
        head = head_stamp()
        if not (check_freeze(out, 1, prereg=a.prereg) and check_freeze(out, 2)):
            raise CO.FreezeError("a freeze does not match")
        q = ST.quick_blocks(out, draws=a.draws)
        if not q["quick_csv"]["matches_accept"]:
            log(f"confirm: PARITY — the shipped CSVs no longer reproduce PQ.ACCEPT {q['quick_csv']['mismatches']}")
            return K.EXIT_PARITY
        ST.confirm(out, draws=a.draws, seed=a.seed)
        f1 = CO.jload(CO.path(out, "freeze1.json"))
        meta = {"built_at": datetime.now(UTC).isoformat(), "head": head, "prereg_sha256": f1["files"].get("prereg"),
                "prereg_commit": a.prereg_commit or (CO.jload(CO.path(out, "outcomes_meta.json")) if os.path.exists(
                    CO.path(out, "outcomes_meta.json")) else {}).get("prereg_commit"), "freeze1": f1["digest"],
                "freeze2": CO.jload(CO.path(out, "freeze2.json"))["digest"], "parity": parity(out)}
        art = ST.measured(out, draws=a.draws, seed=a.seed, meta=meta)
        art["smoke"] = art["smoke"] or smoke
        CO.jdump(CO.path(out, "ptag_study_measured.json"), art)
        render(out)
    elif s == "verify":
        res = verify(out, draws=a.draws, seed=a.seed)
        log(f"verify: {res}")
        return K.EXIT_OK if res["ok"] else K.EXIT_PARITY
    elif s == "render":
        sys.stdout.write(render(out))
    return K.EXIT_OK


if __name__ == "__main__":
    t0 = time.monotonic()
    code = main()
    log(f"exit {code} after {time.monotonic() - t0:.0f}s")
    sys.exit(code)
