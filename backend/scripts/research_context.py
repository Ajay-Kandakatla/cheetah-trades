#!/usr/bin/env python
"""Research context — the hand-run recorder: dump → export → compute → verify (spec 2026-12-24 §3.1; WP-5).

RESEARCH ONLY. Mode `rebuilt` only (the live writer is HIS CALL #1, NOT approved 2026-12-24); no cron line, no Mongo
write, no Massive or other external fetch, no deploy, no order. Nothing here is a gate or a score.

    dump     --date D [--run] [--out F]        the sub-second read-only probe in the live api (prints the command
                                               unless --run; output → F)
    export   --dump F --out DIR [--run]        one symbol per read, cached bars only; REFUSED 09:30–16:00 ET
    compute  --dump F --bars DIR [--store S] [--append]
                                               offline, in a throwaway container (`compute-cmd` prints it):
                                               builds the rows, prints the coverage table; appends only with --append
    latency  --dump F [--store S]              the §4.4a timing rows → S/latency.jsonl (never a snapshot row)
    verify   [--store S] [--expect-head H] [--expect-n N]
                                               re-walks the chains; prints head + count; a break, or a missing /
                                               empty store (unless --expect-n 0), exits 2
    compute-cmd --dump F --bars DIR            prints the `docker run --rm --network none` compute command

Any `--mode` other than `rebuilt` exits 3 (`scope_not_approved`). `compute --append` exits 5 when the §3.1 revision
rule refused a row (the other rows are written, the chain stays whole); 2 only when the chain is broken.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, time, timedelta, timezone
from typing import Callable, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from research_context import constants as C                        # noqa: E402
from research_context import execution as X                        # noqa: E402
from research_context import schema as S                           # noqa: E402
from research_context import sessions as SS                        # noqa: E402
from research_context import snapshot as SN                        # noqa: E402
from research_context import sources as SRC                        # noqa: E402
from research_context.store import Store, StoreError, canonical    # noqa: E402

PROBE = os.path.join(HERE, "research_context_probe.py")
API_CONTAINER = "cheetah-market-app-api-1"
EXIT_RTH = 4                                                       # MINE — export refused inside regular hours
EXIT_REVISION_REFUSED = 5                                          # MINE — rows refused by the §3.1 revision rule
#                                                                    (the chain is whole; NOT the "verify broken" 2)
LATENCY_FILE = "latency.jsonl"
RTH_OPEN, RTH_CLOSE = time(9, 30), time(16, 0)


# ── helpers ────────────────────────────────────────────────────────────────────────────────────────────────────────
def in_rth(now: datetime) -> bool:
    """True inside 09:30–16:00 ET on a session (heavy reads never run then)."""
    et = now.astimezone(SS.ET)
    try:
        sess = SS.is_session(et.date())
    except SS.CalendarError:
        sess = et.weekday() < 5
    return bool(sess and RTH_OPEN <= et.time() < RTH_CLOSE)


def probe_cmd(args: List[str]) -> List[str]:
    return ["docker", "exec", "-i", "-w", "/app", API_CONTAINER, "python", "-"] + list(args)


def _run_probe(args: List[str], runner: Optional[Callable] = None) -> str:
    runner = runner or (lambda cmd, stdin: subprocess.run(cmd, stdin=stdin, capture_output=True, check=True,
                                                          timeout=30).stdout.decode("utf-8"))
    with open(PROBE, "rb") as fh:
        return runner(probe_cmd(args), fh)


def _load(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def frame_minutes(frame) -> Optional[int]:
    s = str(frame or "").strip().lower()
    if s.endswith("min"):
        s = s[:-3]
    elif s.endswith("m"):
        s = s[:-1]
    return int(s) if s.isdigit() and int(s) > 0 else None


def daily_meta(exp: Optional[dict]) -> Optional[dict]:
    """The exported price-cache doc → `sepa.prices.cached_frame_meta` shape {frame, cached_at}."""
    import pandas as pd
    d = (exp or {}).get("daily")
    if not d or not d.get("bars"):
        return None
    ca = d.get("cached_at")
    if isinstance(ca, str):
        t = SS.parse_ts(ca)
        ca = t.timestamp() if t else None
    df = pd.DataFrame(d["bars"])
    if "date" not in df.columns:
        return None
    df.index = pd.to_datetime(df["date"])
    df = df[[c for c in ("open", "high", "low", "close", "volume") if c in df.columns]]
    return {"frame": df, "cached_at": ca}


def minute_bars(exp: Optional[dict], day: str) -> List[tuple]:
    """Exported intraday-cache bars of `day` → (t_start_utc, o, h, l, c, v). `ts_utc` is naive UTC (minute starts)."""
    rows = (((exp or {}).get("intraday") or {}).get(day) or {}).get("bars") or []
    out = []
    for b in rows:
        t = SS.parse_ts(b.get("ts_utc"))
        if t is None:
            continue
        out.append((t, b.get("open"), b.get("high"), b.get("low"), b.get("close"), b.get("volume")))
    return out


def _bars_file(bars_dir: str, sym: str, day: str) -> str:
    return os.path.join(bars_dir, f"{sym.upper()}_{day}.json")


# ── compute (offline) ──────────────────────────────────────────────────────────────────────────────────────────────
def cache_day(meta: Optional[dict]) -> Optional[date]:
    """The ET day a daily frame was cached (the frame may carry split re-adjustments up to then)."""
    t = SS.parse_ts((meta or {}).get("cached_at"))
    return t.astimezone(SS.ET).date() if t is not None else None


def daily_blob(sym: str, exp: Optional[dict]) -> Optional[dict]:
    """The exported daily doc as stored (every bar + cached_at) — enough to re-run `sessions.closed_daily` later."""
    d = (exp or {}).get("daily")
    if not d or not d.get("bars"):
        return None
    return {"kind": "daily", "symbol": sym.upper(), "cached_at": d.get("cached_at"), "bars": d.get("bars")}


def minutes_blob(sym: str, exp: Optional[dict], day: str) -> Optional[dict]:
    rows = (((exp or {}).get("intraday") or {}).get(day) or {}).get("bars")
    if not rows:
        return None
    return {"kind": "minutes", "symbol": sym.upper(), "day": day, "bars": rows}


def raw_minutes(exp: Optional[dict], day: str):
    """The exported intraday-cache day as the loader serves it (`daytrading.data._mongo_get_day`): a DataFrame on a
    naive-UTC `ts_utc` index (minute starts). None when the day is not on file."""
    import pandas as pd
    rows = (((exp or {}).get("intraday") or {}).get(day) or {}).get("bars") or []
    if not rows:
        return None
    df = pd.DataFrame(rows)
    if "ts_utc" not in df.columns:
        return None
    df["ts_utc"] = pd.to_datetime(df["ts_utc"])
    return df.set_index("ts_utc").sort_index()


def _relabel(block: Dict[str, dict], reason: str, why: str) -> Dict[str, dict]:
    """The same null fields (kind, source, as_of, def kept) with `reason` for every non-subjective null."""
    out = {}
    for n, f in block.items():
        if f["state"] == "null" and f["kind"] != "subjective":
            out[n] = S.field(n, None, kind=f["kind"], source=f["source"], as_of=f["as_of"],
                             inputs=dict(f["inputs"] or {}, why=why), reason=reason)
        else:
            out[n] = f
    return out


GG_ALERT_KEYS = ("setup", "entry_bar_t", "trigger", "stop", "frame", "gg_like")


def gg_block(sig: dict, exp: Optional[dict], T: datetime) -> Dict[str, dict]:
    """The §2.5 Gajjala block: the detector re-run on bars cut at `T` (`gg_features.rebuild`, the app's own
    `detectors.read_all`) and `gg_features.read` over it, with the prior sessions' frames of the same timeframe.
    No minute of `D` on file → every bar-built field null, `minutes_not_cached`; a read that does not reproduce the
    alert row → `read_not_reproduced` (the reader's own check). The claim's `ema_hold` stamp is copied either way."""
    from catalysts.medical.reaction import prev_market_day
    from chart_maps.gajjala import bars as B
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import variant as V
    from research_context import gg_features as GF
    alert = {k: sig.get(k) for k in GG_ALERT_KEYS}
    D = date.fromisoformat(sig["D"])
    sym = sig["symbol"]
    today = raw_minutes(exp, sig["D"])
    if today is None or not len(today):
        return _relabel(GF.read(None, None, [], T, alert=alert), "minutes_not_cached", "no minute of D on file")
    variant = V.GG1 if sig.get("frame") == V.GG1.primary else V.GG5
    settle = timedelta(seconds=GC.BAR_SETTLE_SEC)
    prev = prev_market_day(D).isoformat()
    fr = B.build_frames(sym, D, T + settle, raw_minutes(exp, prev), today, variant=variant)
    if fr is None:
        return _relabel(GF.read(None, None, [], T, alert=alert), "minutes_not_cached", "no closed bar of D by T")
    rd = GF.rebuild(fr.by, sig.get("setup"), T, {"symbol": sym}, primary=fr.primary, slow=fr.slow)
    prior = []
    days = sorted(d for d in ((exp or {}).get("intraday") or {}) if d < sig["D"])
    for d in days[-C.RVOL_SAME_CLOCK_SESSIONS:]:
        dd = date.fromisoformat(d)
        end = datetime.combine(dd + timedelta(days=1), time(0), tzinfo=SS.ET)
        p = prev_market_day(dd).isoformat()
        f = B.build_frames(sym, dd, end, raw_minutes(exp, p), raw_minutes(exp, d), variant=variant)
        if f is not None:
            prior.append(f)
    return GF.read(fr, rd, prior, T, alert=alert)


def _companies_unread(block: Dict[str, dict]) -> Dict[str, dict]:
    """market.read says `sector_unmapped` even when the company store was never handed in (`companies_read: false`);
    an unread source is `not_covered` (§2.1), never a claim that the name has no sector. Relabelled here until
    market.py says so itself."""
    out = {}
    for n, f in block.items():
        if f["state"] == "null" and f["reason"] == "sector_unmapped" and (f["inputs"] or {}).get("companies_read") \
                is False:
            out[n] = S.field(n, None, kind=f["kind"], source=f["source"], as_of=f["as_of"],
                             inputs=dict(f["inputs"], why="company store not read"), reason="not_covered")
        else:
            out[n] = f
    return out


def _market_splits(dump: dict, sym_metas: Dict[str, Optional[dict]], D: str) -> Optional[dict]:
    """{SYM: split rows} for `market.read`, only for names whose dumped split list covers the longest window used
    (`BETA_SESSIONS` / `EXCESS_WINDOWS`) up to the frame's cache day; a name not covered is left out → the market
    module keeps its value with `split: "unchecked"`. None when the dump read no split list at all."""
    subs = dump.get("splits")
    if not isinstance(subs, dict):
        return None
    n = max(tuple(int(w) for w in C.EXCESS_WINDOWS) + (int(C.BETA_SESSIONS) + 1,))
    try:
        anchor, _end = SS.window(D, n)
    except SS.CalendarError:
        return {}
    out = {}
    for sym, m in sym_metas.items():
        sub = subs.get(sym)
        if sub is None:
            continue
        from research_context.market import SPLIT_UNCHECKED
        if SRC.split_check(sub, anchor, cache_day(m))["split"] in (SRC.SPLIT_NOT_NEEDED, SPLIT_UNCHECKED):
            continue
        out[sym] = sub.get("rows") or []
    return out


def build_rows(dump: dict, bars_dir: str, *, now: Optional[datetime] = None,
               market_reader: Optional[Callable] = None) -> dict:
    """{rows, inputs, blobs, counts} for every signal of the dump. Pure over files; never fetches, never writes."""
    from rotation.tracker import SECTOR_ETF
    now = now or datetime.now(timezone.utc)
    if market_reader is None:
        from research_context import market as MK
        market_reader = MK.read
    day = dump["date"]
    halts = {str(h.get("symbol") or "").upper(): h for h in dump.get("halts") or []}
    segs = dump.get("rule_segments") or {}
    companies = dump.get("companies") if isinstance(dump.get("companies"), dict) else None
    split_subs = dump.get("splits") if isinstance(dump.get("splits"), dict) else None
    rows, inputs, blobs = [], {}, {}
    counts = {"docs": 0, "signals": 0, "not_signal": 0, "no_publication": 0, "no_bars": 0, "no_segment": 0,
              "market_error": 0, "gg_error": 0, "rows": 0}
    exports: Dict[str, Optional[dict]] = {}

    def export_of(sym: str) -> Optional[dict]:
        if sym not in exports:
            p = _bars_file(bars_dir, sym, day)
            exports[sym] = _load(p) if os.path.exists(p) else None
        return exports[sym]

    def blob(name: str, obj: Optional[dict], refs: dict) -> None:
        if obj is not None:
            h = Store.blob_sha(obj)
            blobs[h] = obj
            refs[name] = h

    for strat in SN.STRATEGIES:
        for doc in (dump.get("alerts") or {}).get(strat) or []:
            counts["docs"] += 1
            sig = SN.signal_of(doc, strat)
            if sig is None:
                counts["not_signal"] += 1
                continue
            counts["signals"] += 1
            T, P = sig["bar_close_t"], sig["published_t"]
            if T is None or P is None or sig["D"] is None:
                counts["no_publication"] += 1
                continue
            sym = sig["symbol"]
            exp = export_of(sym)
            if exp is None:
                counts["no_bars"] += 1
            meta = daily_meta(exp)
            cd = SS.closed_daily(meta, sig["D"])
            mins = minute_bars(exp, sig["D"])
            if sig.get("entry_bar_close") is None:
                at_t = [b for b in mins if b[0] + SRC.ONE_MIN == T]
                if at_t:
                    sig = dict(sig, entry_bar_close=at_t[0][4])
            fmin = frame_minutes(sig.get("frame")) or 0
            sub = (split_subs or {}).get(sym)
            lv = SRC.levels(mins, cd["frame"], sig["D"], T, strat, entry_frame_min=fmin) if fmin else []
            gaps = (SRC.level_gaps(mins, cd["frame"], sig["D"], T, entry_frame_min=fmin, daily_reason=cd["reason"],
                                   splits=sub, cache_day=cache_day(meta)) if fmin else
                    {"intraday": "not_covered", "prior_day": None, "prior_week": None, "split": {}})
            liq = SRC.liquidity(cd["frame"], mins, sig["D"], T)
            fl = SRC.flags({"halt": halts.get(sym)}, P)
            exe = X.read(sig, None, lv, liq, fl, T, P, level_gaps=gaps)
            blocks = {"execution": exe}
            refs: Dict[str, str] = {}
            blob(f"daily:{sym}", daily_blob(sym, exp), refs)
            try:
                frames = {sym: meta}
                for b in C.INDEX_BENCHMARKS:
                    bm = daily_meta(export_of(b))
                    if bm is not None:
                        frames[b] = bm
                    blob(f"daily:{b}", daily_blob(b, export_of(b)), refs)
                sec = ((companies or {}).get(sym) or {}).get("sector")
                etf = SECTOR_ETF.get(sec) if sec else None
                if etf:
                    em = daily_meta(export_of(etf))
                    if em is not None:
                        frames[etf] = em
                    blob(f"daily:{etf}", daily_blob(etf, export_of(etf)), refs)
                stores: Dict[str, object] = {}
                if companies is not None:
                    stores["companies"] = companies
                msp = _market_splits(dump, {k: v for k, v in frames.items()}, sig["D"])
                if msp is not None:
                    stores["splits"] = msp
                blocks["market"] = _companies_unread(market_reader(sym, sig["D"], T, frames, stores))
            except Exception:                                   # noqa: BLE001
                counts["market_error"] += 1
            if strat == "gajjala":
                try:
                    blocks["gg"] = gg_block(sig, exp, T)
                except Exception as exc:                        # noqa: BLE001
                    counts["gg_error"] += 1
                    from research_context import gg_features as GF
                    blocks["gg"] = _relabel(GF.read(None, None, [], T, alert={k: sig.get(k) for k in GG_ALERT_KEYS}),
                                            "not_covered", f"gg rebuild failed: {type(exc).__name__}")
                for d in sorted(((exp or {}).get("intraday") or {})):
                    if d < sig["D"]:
                        blob(f"minutes:{sym}:{d}", minutes_blob(sym, exp, d), refs)
            closed = [b for b in mins if b[0] + SRC.ONE_MIN <= T]
            times = {"latest_closed_bar_t": closed[-1][0] + SRC.ONE_MIN if closed else None}
            seg = (segs.get(strat) or {}).get("hash")
            try:
                r = SN.row(sig, blocks, C.CAPTURE_MODE_BUILT, seg, captured_t=now, times=times)
            except SN.SnapshotError:
                counts["no_segment"] += 1
                continue
            rows.append(r)
            hb = fl["flags.halt.halted_before_P"]       # ONLY halted_before_P: a first halt after P is a later fact
            inputs[r["_id"]] = {"signal": sig, "halt": {"halted_before_P": hb["value"], "reason": hb["reason"]},
                                "levels": lv, "level_gaps": gaps,
                                "closed_daily_reason": cd["reason"], "closed_basis": cd["closed_basis"],
                                "minutes_to_T": closed, "rule_segment": segs.get(strat),
                                "company": (companies or {}).get(sym), "companies_read": companies is not None,
                                "splits": sub, "splits_read": split_subs is not None,
                                "probe": dump.get("probe"), "at_capture": dump.get("at_capture"),
                                "blobs": refs}
            counts["rows"] += 1
    return {"rows": rows, "inputs": inputs, "blobs": blobs, "counts": counts}


def n_lines(st: Store) -> int:
    try:
        return len(st.snaps.lines())
    except StoreError:
        return -1


def sector_etfs(dump: dict) -> set:
    """The mapped sector ETFs of the dumped names (`rotation.tracker.SECTOR_ETF` over today's labels), exported with
    the names so `rs.excess_*.sector` and `sector.below_50` have their frame."""
    from rotation.tracker import SECTOR_ETF
    comp = dump.get("companies") if isinstance(dump.get("companies"), dict) else {}
    return {SECTOR_ETF[d["sector"]] for d in comp.values() if isinstance(d, dict) and d.get("sector") in SECTOR_ETF}


def coverage(rows: List[dict]) -> Dict[str, dict]:
    """Null rate per field, by strategy × rule segment, with the reasons. No outcome is read."""
    out: Dict[str, dict] = {}
    for r in rows:
        key = f"{r['strategy']}|{r['rule_segment'][:12]}"
        cell = out.setdefault(key, {"n": 0, "fields": {}})
        cell["n"] += 1
        for bname, blk in (r.get("blocks") or {}).items():
            for fname, f in blk.items():
                c = cell["fields"].setdefault(f"{bname}:{fname}", {"null": 0, "reasons": {}})
                if f["state"] == "null":
                    c["null"] += 1
                    c["reasons"][f["reason"]] = c["reasons"].get(f["reason"], 0) + 1
    return out


def latency_rows(dump: dict) -> List[dict]:
    """The §4.4a rows, each tagged with its source; never joined into a snapshot row."""
    out = []
    for src, rows in (dump.get("latency") or {}).items():
        for r in rows or []:
            out.append({"source": src, "row": r})
    return out


def write_latency(store_dir: str, rows: List[dict]) -> int:
    """Append-only, de-duplicated by the row's canonical bytes."""
    path = os.path.join(store_dir, LATENCY_FILE)
    seen = set()
    if os.path.exists(path):
        with open(path, "rb") as fh:
            seen = {ln.rstrip(b"\n") for ln in fh if ln.strip()}
    n = 0
    os.makedirs(store_dir, exist_ok=True)
    with open(path, "ab") as fh:
        for r in rows:
            b = canonical(S.clean(r))
            if b in seen:
                continue
            fh.write(b + b"\n")
            seen.add(b)
            n += 1
    return n


def compute_cmd(dump_path: str, bars_dir: str, store_dir: str, worktree: str) -> List[str]:
    """The throwaway compute container (§3.1 step 3): worktree read-only, no network, 512 MB, 1 CPU, no key."""
    return ["docker", "run", "--rm", "--network", "none", "--memory", C.COMPUTE_MEM, "--cpus", str(C.COMPUTE_CPUS),
            "-v", f"{worktree}:/wt:ro", "-v", f"{os.path.dirname(os.path.abspath(dump_path))}:/dump:ro",
            "-v", f"{os.path.abspath(bars_dir)}:/bars:ro", "-v", f"{store_dir}:/store",
            "-w", "/wt/backend", "cheetah-market-app-api", "python", "scripts/research_context.py", "compute",
            "--dump", f"/dump/{os.path.basename(dump_path)}", "--bars", "/bars", "--store", "/store", "--append"]


# ── CLI ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def main(argv=None, *, now: Optional[datetime] = None, runner: Optional[Callable] = None,
         out=sys.stdout) -> int:
    ap = argparse.ArgumentParser(description="research context recorder (rebuilt mode only)")
    ap.add_argument("cmd", choices=("dump", "export", "compute", "latency", "verify", "compute-cmd"))
    ap.add_argument("--date")
    ap.add_argument("--dump")
    ap.add_argument("--bars")
    ap.add_argument("--out")
    ap.add_argument("--store", default=C.STORE_DIR)
    ap.add_argument("--mode", default=C.CAPTURE_MODE_BUILT)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--latency-since")
    ap.add_argument("--expect-head")
    ap.add_argument("--expect-n", type=int)
    a = ap.parse_args(argv)
    now = now or datetime.now(timezone.utc)

    def say(obj):
        out.write(json.dumps(S.clean(obj), sort_keys=True, indent=1) + "\n")

    if a.mode != C.CAPTURE_MODE_BUILT:
        say({"error": C.SCOPE_NOT_APPROVED, "mode": a.mode, "why": "live capture is HIS CALL #1, not approved"})
        return C.EXIT_SCOPE_NOT_APPROVED

    if a.cmd == "verify":
        st = Store(a.store)
        ok, head, n = st.verify(expect_head=a.expect_head, expect_n=a.expect_n)
        say({"ok": ok, "head_sha256": head, "lines": n, "why": getattr(st, "last_why", None)})
        return 0 if ok else C.EXIT_VERIFY_BROKEN

    if a.cmd == "dump":
        args = ["--date", a.date] + (["--latency-since", a.latency_since] if a.latency_since else [])
        if not a.run:
            say({"would_run": probe_cmd(args), "stdin": PROBE, "note": "read-only, sub-second; add --run"})
            return 0
        txt = _run_probe(args, runner)
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(txt)
        say({"wrote": a.out, "counts": json.loads(txt).get("counts")})
        return 0

    if a.cmd == "export":
        if in_rth(now):
            say({"error": "refused_inside_regular_hours", "now": now})
            return EXIT_RTH
        dump = _load(a.dump)
        day = dump["date"]
        from catalysts.medical.reaction import add_market_days
        prior = [add_market_days(date.fromisoformat(day), -k).isoformat()
                 for k in range(1, C.RVOL_SAME_CLOCK_SESSIONS + 1)]
        syms = sorted({str(d.get("symbol") or "").upper() for v in (dump.get("alerts") or {}).values() for d in v
                       if d.get("symbol")} | set(C.INDEX_BENCHMARKS) | sector_etfs(dump))
        cmds = [probe_cmd(["--date", day, "--bars", s, "--sessions", ",".join(prior)]) for s in syms]
        if not a.run:
            say({"would_run": cmds, "symbols": len(syms), "note": "one symbol per read; add --run"})
            return 0
        os.makedirs(a.out, exist_ok=True)
        for s, cmd in zip(syms, cmds):
            txt = _run_probe(cmd[8:], runner)
            with open(_bars_file(a.out, s, day), "w", encoding="utf-8") as fh:
                fh.write(txt)
        say({"wrote": a.out, "symbols": len(syms)})
        return 0

    if a.cmd == "compute-cmd":
        wt = os.path.dirname(BACKEND)
        say({"would_run": compute_cmd(a.dump, a.bars, a.store, wt)})
        return 0

    if a.cmd == "latency":
        n = write_latency(a.store, latency_rows(_load(a.dump)))
        say({"appended": n, "file": os.path.join(a.store, LATENCY_FILE)})
        return 0

    # compute
    built = build_rows(_load(a.dump), a.bars, now=now)
    res = {"counts": built["counts"], "coverage": coverage(built["rows"])}
    if a.append:
        st = Store(a.store)
        try:
            res["store"] = st.append(built["rows"], inputs=built["inputs"], blobs=built["blobs"], strict=False)
        except StoreError as exc:
            say(dict(res, error=str(exc)))
            return C.EXIT_VERIFY_BROKEN
        ok, head, n = st.verify(expect_n=None if n_lines(st) else 0)
        res.update(head_sha256=head, lines=n, verify_ok=ok)
        if not ok:
            say(dict(res, error=getattr(st, "last_why", None)))
            return C.EXIT_VERIFY_BROKEN
        if res["store"]["refused"]:
            say(res)
            return EXIT_REVISION_REFUSED
    say(res)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
