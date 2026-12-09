"""A+ / 🧠 minimum-volume floor + 3-base caution — the runner (study volbase, 2026-12-08, WP-R). ALL the I/O.

The ask (Ajay 2026-12-08 ~17:30 ET, verbatim in the design §0): "I wanna create a new rule for A+ unless there is a
minimum volume with in an hour so I do not want to treat it as a an A+ or potential. Also if a stock had already formed
3 bases warn me.. That is a Gajjalas caution too. Can you please check on the 3 base rule please and also derive a rate
of volume from past winners to apply to potential and A+".

Sub-commands (design §3.6):
  data      container, the ONLY threaded stage: block_writes, the engine lock, the cohort, the minute / split fetch.
  features  container, one thread: §3.2–3.3 for every row — reads no bar after a ring's last closed label T.
  freeze    HOST, standard library only: exclusive-create copies + sha256 lines; refuses after any outcome.
  results   container, one thread: outcomes, defer, matched bars, base breaks, statistics, two passes, render.
  const     print one typed / imported value.

Standard-library imports only at module top (`freeze` loads no engine). Read-only on Mongo (resiliency_study.
block_writes first); the Massive key is never printed. Exit codes: 0 ok · 2 refused (the clock) · 3 inputs · 4 provider
· 6 a red gate. Research only — nothing here gates, pushes or trades. Not advice.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shutil
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

STUDY = "aplus_volume_floor_3bases_2026_12_08"
SCRIPT = "backend/scripts/aplus_volume_floor_3bases_study.py"
ARTEFACT = "aplus_volume_floor_3bases_measured.json"
SEED = 20261208
FIRST_SESSION = "2026-10-13"
LAST_SESSION = "2026-12-08"
OOS_FROM = "2026-11-11"
PRIMARY = ("v60", "h1_q20")
M = 1
FETCH_MAX_SESSIONS = 40                                  # design §3.6: one 50,000-row page per range
VERDICT_CELL = "5m|potential|rth|armed"
DECLARED_CELL = "5m|aplus|rth"
DEFER_CELLS = (VERDICT_CELL, DECLARED_CELL)
MEASURES = ("v60", "v30", "v30p", "dv60", "dv30", "rot60", "rot_sess", "rvol60", "rvol30", "rvol_day", "acc", "v_rth",
            "rate_rth", "v_pm", "dv_pm", "v_sess", "dv_sess", "peak60", "dry60", "v_break", "brk_x", "fs_v60")
POOLED_FLOORS = ("h1_q20", "h1_q40", "h1_q20_all", "strat_q20", "k11_hour")
HALF_FLOORS = ("h1_q20", "h1_q40", "h1_q20_all", "k11_hour")
H2_ONLY_FLOORS = ("win_min", "win_q20")
DESCRIPTIVE_FLOORS = ("strat_q20", "win_min", "win_q20")
OUTCOME_BLIND_FLOORS = ("h1_q20", "h1_q40", "h1_q20_all", "strat_q20", "k11_hour")
NAMED = ("BGLC", "POM", "NXAT")
HASHED_SCRIPTS = ("scripts/volbase_features.py", "scripts/volbase_stats.py", "scripts/aplus_volume_floor_3bases_study.py")
HASHED_OUT = ("frozen/design.md", "frozen/prereg.md", "cohort.json", "features.json")
EXIT_OK, EXIT_CLOCK, EXIT_INPUT, EXIT_PROVIDER, EXIT_RED = 0, 2, 3, 4, 6
WORK_ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc
LIMITS = [                                                 # the two count lines and the cost line: limits(E, fe)
    "H1 / H2 are sign checks across the 11-11 rule change (which names count as armed changed that day), "
    "not an out-of-sample test.",
    "The defer block is facts only: whether the setup was still armed at the later bar is unknown; it is NOT graded.",
    "Not unseen data: earlier studies read these outcomes; every word is provisional.",
    "Floats are the card's frozen floats.",
    "Matched bars and base breaks read bars after the ring and are built in `results` only, after the freeze.",
    "The optional structure block (K3 dry ratio at the ring) was NOT built in this run.",
]
HIS_CALL = [
    "Build a floor at all; on which measure and cut (design §7.1).",
    "Where it bites: A+, 🧠 or both; the push or the card too (§7.2).",
    "The A+ floor: too few rings to judge (§7.19).",
    "Hold or drop a 🧠 under the floor (§7.20).",
    "One minimum or one per clock stratum (§7.21).",
    "The 3-base definition and the warning's form (§7.6, §7.7).",
    "A sealed forward read — the only route to an EDGE word (§7.11).",
]


class Exit(Exception):
    def __init__(self, code: int, why: str = ""):
        super().__init__(why)
        self.code, self.why = code, why


# ── small stdlib helpers ─────────────────────────────────────────────────────────────────────────────────────────
def _now_utc() -> datetime:
    return datetime.now(UTC)


_NOW = {"fn": _now_utc}


def now_utc() -> datetime:
    return _NOW["fn"]()


def now_et() -> datetime:
    from zoneinfo import ZoneInfo
    return now_utc().astimezone(ZoneInfo("America/New_York"))


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _scripts_sha() -> dict:
    """sha256 of every HASHED_SCRIPTS file under WORK_ROOT — written into features.done, checked by the freeze."""
    return {n: _sha256_file(WORK_ROOT / n) for n in HASHED_SCRIPTS}


def _md5_file(p: Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_jsonable(v) for v in x]
    if isinstance(x, bool) or x is None or isinstance(x, (int, str)):
        return x
    if isinstance(x, float):
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if hasattr(x, "isoformat"):
        return x.isoformat()
    if hasattr(x, "item"):
        return _jsonable(x.item())
    return str(x)


def _dump(obj) -> str:
    return json.dumps(_jsonable(obj), sort_keys=True, ensure_ascii=False, indent=None, separators=(",", ":"))


def _write_atomic(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)


def _read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def _log(msg: str) -> None:
    print(f"[{now_et():%H:%M:%S} ET] {msg}", flush=True)


def _clock_ok() -> bool:
    from scripts import resiliency_study as RS
    return not RS.refused_window(now_et())


def _one_thread() -> None:
    if threading.active_count() != 1:
        raise Exit(EXIT_INPUT, f"one-thread stage started with {threading.active_count()} live threads")


def _stride(symbols, stride: int, offset: int) -> list:
    syms = sorted(set(symbols))
    return syms[offset::stride] if stride and stride > 1 else syms


# ── the engine lock ──────────────────────────────────────────────────────────────────────────────────────────────
def engine_lock(app_root: Optional[Path] = None, work_root: Optional[Path] = None) -> dict:
    """md5 of every imported module under the image's tree that also exists under the mounted worktree."""
    import chart_maps
    app = Path(app_root) if app_root else Path(chart_maps.__file__).resolve().parents[1]
    work = Path(work_root) if work_root else WORK_ROOT
    files, mism = {}, []
    for name, mod in sorted(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        try:
            rel = Path(f).resolve().relative_to(app)
        except ValueError:
            continue
        if not str(rel).endswith(".py") or ".venv" in rel.parts:
            continue
        w = work / rel
        if not w.exists():
            continue
        a_md5, w_md5 = _md5_file(app / rel), _md5_file(w)
        files[str(rel)] = {"app": a_md5, "work": w_md5}
        if a_md5 != w_md5:
            mism.append(str(rel))
    return {"equal": not mism, "n_files": len(files), "files": files, "mismatch": mism}


# ── engines (imported inside the stages only) ────────────────────────────────────────────────────────────────────
def _engines():
    from types import SimpleNamespace

    from catalysts.medical.reaction import next_market_day, prev_market_day
    from chart_maps.gajjala import break_rule as BR
    from chart_maps.gajjala import constants as GC
    from chart_maps.gajjala import context as CX
    from chart_maps.gajjala import ledger as L
    from chart_maps.gajjala import nightly as NG
    from chart_maps.gajjala import run_bases as RB
    from chart_maps.gajjala import store as ST
    from chart_maps.gajjala import variant as V
    from chart_maps.gajjala import vol_dried as VD
    from chart_maps.gajjala_watch import constants as WC
    from daytrading import data as DT
    from scripts import explosive_study as EX
    from scripts import gajjala_study as S
    from scripts import resiliency_study as RS
    from scripts import strategy_lab_2026_10_29 as LAB
    from scripts import volbase_features as VF
    from scripts import volbase_stats as VS
    from trading import broker_alpaca as BA
    return SimpleNamespace(BR=BR, GC=GC, CX=CX, L=L, NG=NG, RB=RB, ST=ST, V=V, VD=VD, WC=WC, DT=DT, EX=EX, S=S, RS=RS,
                           LAB=LAB, VF=VF, VS=VS, BA=BA, prev_day=prev_market_day, next_day=next_market_day)


def imported_constants(E) -> dict:
    """Every constant the study reads, by name (the artefact's `constants`)."""
    GC, S, EX, LAB = E.GC, E.S, E.EX, E.LAB
    names = {
        "WC.RUNNERS_SEAT_APLUS_PCT": E.WC.RUNNERS_SEAT_APLUS_PCT,
        "GC.RUN_BASE_FRAME": GC.RUN_BASE_FRAME, "GC.RUN_BASE_FROM": GC.RUN_BASE_FROM,
        "GC.RUN_BASE_UNTIL": GC.RUN_BASE_UNTIL, "GC.RUN_BASE_LEG_MIN_BARS": GC.RUN_BASE_LEG_MIN_BARS,
        "GC.RUN_BASE_MIN_BARS": GC.RUN_BASE_MIN_BARS, "GC.RUN_BASE_MAX_BARS": GC.RUN_BASE_MAX_BARS,
        "GC.RUN_BASE_DEPTH_FLOOR": GC.RUN_BASE_DEPTH_FLOOR, "GC.RUN_BASE_RESTART": GC.RUN_BASE_RESTART,
        "GC.RUN_BASE_CLIMAX_N": GC.RUN_BASE_CLIMAX_N, "GC.RUN_BASE_OUT_N": GC.RUN_BASE_OUT_N,
        "GC.K4_BF_PULL_MIN": GC.K4_BF_PULL_MIN, "GC.K4_HF_BASE_MIN": GC.K4_HF_BASE_MIN,
        "GC.K4_HF_BASE_MAX": GC.K4_HF_BASE_MAX, "GC.K3_VOL_FRAC": GC.K3_VOL_FRAC,
        "GC.K11_MIN_SESSION_VOLUME": GC.K11_MIN_SESSION_VOLUME, "GC.SCAN_MIN_VOLUME": GC.SCAN_MIN_VOLUME,
        "GC.K9_PM_MIN_VOLUME": GC.K9_PM_MIN_VOLUME, "GC.K8_MAX_FLOAT": GC.K8_MAX_FLOAT,
        "GC.DIVERGING_BAR_VOL_LOOKBACK": GC.DIVERGING_BAR_VOL_LOOKBACK, "GC.LEDGER_R_MULT": GC.LEDGER_R_MULT,
        "GC.LEDGER_MIN_R_PCT": GC.LEDGER_MIN_R_PCT, "GC.LEDGER_HORIZONS": GC.LEDGER_HORIZONS,
        "GC.BAR_SETTLE_SEC": GC.BAR_SETTLE_SEC, "GC.STUDY_EXIT_RULES": GC.STUDY_EXIT_RULES,
        "GC.STUDY_TIME_EXIT_MIN": GC.STUDY_TIME_EXIT_MIN, "GC.DIVERGENCE_COST_BPS": GC.DIVERGENCE_COST_BPS,
        "GC.DIVERGENCE_SLIP_USD": GC.DIVERGENCE_SLIP_USD, "BA.SUB_DOLLAR_LINE": E.BA.SUB_DOLLAR_LINE,
        "S.BOOT_DRAWS": S.BOOT_DRAWS, "S.MIN_CLUSTERS": S.MIN_CLUSTERS, "S.CI_PCT": S.CI_PCT,
        "S.PLACEBO_PER_EVENT": S.PLACEBO_PER_EVENT, "S.STUDY_PLACEBO_FALLBACK_MIN": S.STUDY_PLACEBO_FALLBACK_MIN,
        "EX.MIN_BUCKET_N": EX.MIN_BUCKET_N, "LAB.PLACEBO_SETS": LAB.PLACEBO_SETS,
        "LAB.PLACEBO_BEAT_SHARE": LAB.PLACEBO_BEAT_SHARE, "LAB._Z975": LAB._Z975, "LAB._Z80": LAB._Z80,
        "GC.POTENTIAL_PUSH_ARMED_ONLY": GC.POTENTIAL_PUSH_ARMED_ONLY,
        "GC.POTENTIAL_ONE_RING_PER_NAME": GC.POTENTIAL_ONE_RING_PER_NAME,
        "DT._CB_TRIP_AFTER": E.DT._CB_TRIP_AFTER, "DT._CB_COOLDOWN_SEC": E.DT._CB_COOLDOWN_SEC,
        "VF.RVOL_SESSIONS": E.VF.RVOL_SESSIONS,
    }
    return names


def typed() -> dict:
    return {"SEED": SEED, "FIRST_SESSION": FIRST_SESSION, "LAST_SESSION": LAST_SESSION, "OOS_FROM": OOS_FROM,
            "WINDOWS_MIN": [60, 30], "QUANTILES": 5, "PRIMARY": list(PRIMARY), "RB_DEFS": ["D0", "D1", "D2", "D3"],
            "M": M, "CLOCK_STRATA": ["first_hour", "h15", "rest"], "FETCH_MAX_SESSIONS": FETCH_MAX_SESSIONS}


# ── the cohort (§3.1) ────────────────────────────────────────────────────────────────────────────────────────────
def _aware(t):
    if t is None:
        return None
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)


def _iso_or_none(t):
    return t.isoformat() if isinstance(t, datetime) else (t if isinstance(t, str) else None)


def _stored_block(col):
    if not isinstance(col, dict):
        return None
    return {k: col.get(k) for k in ("entry", "outcome", "fill_px", "fill_t", "exit_t", "reason")}


def build_cohort(E, stores: dict) -> dict:
    """{rows: [...], snapshots: {...}, stamped_aplus: {...}, dried: n} — every row of both pages, joined to its tracker
    / claim / ledger doc. Mongo read-only. Stored grades are kept for parity and the duplicate rule only."""
    L, ST, V, GC = E.L, E.ST, E.V, E.GC
    rows_out = []
    flagged, _fault = ST.broker_flags(stores["5m"])
    flagged = set(flagged)
    for page, st, variant in (("5m", stores["5m"], None), ("1m", stores["1m"], E.V.GG1)):
        dates = [d for d in (st.ledger_dates() or []) if FIRST_SESSION <= d <= LAST_SESSION]
        if variant is None:
            rows = L.rows_for(dates, st)
        else:
            rows = L.rows_for(dates, st, variant=variant)
        pot = {L.ledger_id(d.get("date"), d.get("symbol"), d.get("setup"), "potential"): d
               for d in (st.potential_pushes(dates) or []) if isinstance(d, dict)}
        al = {L.ledger_id(d.get("date"), d.get("symbol"), d.get("setup"), "aplus"): d
              for d in (st.alert_rows(dates) or []) if isinstance(d, dict)}
        led = {d.get("_id"): d for d in (st.ledger_docs(dates) or []) if isinstance(d, dict)}
        trackers: dict = {}
        for d in sorted({r["date"] for r in rows}):
            for doc in st.potentials(d) or []:
                if isinstance(doc, dict):
                    trackers.setdefault((d, str(doc.get("symbol") or "").upper()), []).append(doc)
        dried: dict = {}
        if page == "5m":
            try:
                for doc in E.VD._recorded(st.alerts_coll(), dates):
                    dried.setdefault((doc.get("date"), str(doc.get("symbol") or "").upper()), []).append(doc.get("at"))
            except Exception as exc:                            # noqa: BLE001
                _log(f"GGD read failed: {type(exc).__name__}")
        facts = []
        for r in rows:
            g = led.get(r["id"]) or {}
            facts.append(L.trade_facts(r, g.get("same"), g.get("next"), group=L.dup_group(r),
                                       rank=L._setup_rank(r["setup"])))
        dups = L.dedupe_trades([f for f in facts if f])
        for r in rows:
            doc = pot.get(r["id"]) if r["kind"] == "potential" else al.get(r["id"])
            doc = doc or {}
            push = doc.get("push") if isinstance(doc.get("push"), dict) else {}
            tk = trackers.get((r["date"], r["symbol"]), [])
            own = (doc.get("first_tells") or {}) if r["kind"] == "potential" else {}
            flt = own.get("float_shares") if isinstance(own, dict) else None
            if flt is None and tk:
                first = sorted(tk, key=lambda d: str(d.get("first_seen") or ""))[0]
                flt = (first.get("first_tells") or {}).get("float_shares")
            g = led.get(r["id"]) or {}
            at = r.get("at_utc")
            dr = [_iso_or_none(x) for x in dried.get((r["date"], r["symbol"]), []) if x]
            at_iso = _iso_or_none(at)
            rec = {k: r.get(k) for k in ("id", "date", "symbol", "setup", "kind", "line", "at_et", "rang", "trigger",
                                         "stop", "r", "r_pct", "thin", "plan", "plan_source", "price_at_alert",
                                         "entry_bar_t", "frame", "break_on", "break_close", "run_base_n",
                                         "run_base_forming", "first_seen_et")}
            rec.update(id=f"{page}:{r['id']}", lid=r["id"], page=page, at_utc=_iso_or_none(at), seg=r.get("rang"),
                       kind_at_push=push.get("kind_at_push"),
                       armed=(push.get("kind_at_push") == GC.POTENTIAL_KINDS[0]) if r["kind"] == "potential" else None,
                       first_bar_t=doc.get("first_bar_t") if r["kind"] == "potential" else None,
                       entry_bar_t_claim=doc.get("entry_bar_t") if r["kind"] == "aplus" else None,
                       first_seen=_iso_or_none(doc.get("first_seen")) if r["kind"] == "potential" else None,
                       float_shares=flt,
                       first_tells_volume=own.get("volume") if isinstance(own, dict) else None,
                       rotation_x=own.get("rotation_x") if isinstance(own, dict) else None,
                       flagged=r["symbol"] in flagged, duplicate=r["id"] in dups,
                       dried_ring=((bool(any(str(x) <= at_iso for x in dr)) if at_iso else None)
                                   if page == "5m" else None),
                       stored={"same": _stored_block(g.get("same")), "win30": (g.get("win30") if isinstance(
                           g.get("win30"), dict) else None)})
            rows_out.append(rec)
    snaps = {}
    st5 = stores["5m"]
    for d in sorted({r["date"] for r in rows_out if r["page"] == "5m"}):
        doc = st5.get_state(E.NG.RUN_BASES_STATE_FMT.format(date=d)) or {}
        if doc.get("rows"):
            snaps[d] = [{"symbol": x.get("symbol"), "n": x.get("n"), "forming": x.get("forming"),
                         "runs": [{"bases": [{"n": b.get("n"), "state": b.get("state")} for b in (rr.get("bases") or [])]}
                                  for rr in (x.get("runs") or []) if isinstance(rr, dict)]}
                        for x in doc["rows"] if isinstance(x, dict)]
    return {"rows": rows_out, "snapshots": snaps}


def _ranges(sessions: list, needed: set) -> list:
    """Greedy ranges over the sorted needed sessions, each spanning <= FETCH_MAX_SESSIONS market days."""
    pos = {d: i for i, d in enumerate(sessions)}
    out = []
    for d in sorted(needed):
        if out and pos[d] - pos[out[-1][0]] < FETCH_MAX_SESSIONS:
            out[-1][1] = d
        else:
            out.append([d, d])
    return [tuple(x) for x in out]


def _calendar(E, lo: str, hi: str) -> list:
    d = date.fromisoformat(lo)
    out = []
    end = date.fromisoformat(hi)
    if not _is_market_day(E, d):
        d = E.next_day(d)
    while d <= end:
        out.append(d.isoformat())
        d = E.next_day(d)
    return out


def _is_market_day(E, d) -> bool:
    from catalysts.medical.reaction import is_market_day
    return bool(is_market_day(d))


def plan_fetch(E, rows: list) -> dict:
    """{sym: {"u": [(from, to)], "a": [(from, to)]}} — as-printed: prior market day → play day; adjusted: the prior
    RVOL_SESSIONS sessions → the ring day."""
    need_u, need_a = {}, {}
    for r in rows:
        if r.get("at_utc") is None or r.get("plan") != "ok":
            continue
        d = date.fromisoformat(r["date"])
        at = datetime.fromisoformat(r["at_utc"])
        play = E.L.session_bounds(d, at)["same_date"]
        prev = E.prev_day(d)
        u = need_u.setdefault(r["symbol"], set())
        x = prev
        while x <= play:
            u.add(x.isoformat())
            x = E.next_day(x)
        a = need_a.setdefault(r["symbol"], set())
        for h in E.CX.history_window(d, E.VF.RVOL_SESSIONS):
            a.add(h.isoformat())
        a.add(d.isoformat())
    lo = min((min(v) for v in list(need_u.values()) + list(need_a.values()) if v), default=FIRST_SESSION)
    hi = max((max(v) for v in list(need_u.values()) if v), default=LAST_SESSION)
    cal = _calendar(E, lo, hi)
    return {s: {"u": _ranges(cal, need_u.get(s, set())), "a": _ranges(cal, need_a.get(s, set()))}
            for s in sorted(set(need_u) | set(need_a))}


def _cache_path(out: Path, basis: str, sym: str, a: str, b: str) -> Path:
    return out / "cache" / basis / sym / f"{a}_{b}.json.gz"


def _df_to_doc(df) -> dict:
    if df is None or len(df) == 0:
        return {"t": [], "o": [], "h": [], "l": [], "c": [], "v": [], "vw": []}
    import pandas as pd
    t = (pd.DatetimeIndex(df.index).asi8 // 1_000_000).tolist()
    col = lambda k: [None if x != x else float(x) for x in df[k].tolist()] if k in df.columns else [None] * len(df)
    return {"t": t, "o": col("open"), "h": col("high"), "l": col("low"), "c": col("close"), "v": col("volume"),
            "vw": col("vwap_bar")}


def _doc_to_df(doc):
    import pandas as pd
    from daytrading.data import _classify_session
    idx = pd.to_datetime(doc.get("t") or [], unit="ms")
    df = pd.DataFrame({"open": doc.get("o") or [], "high": doc.get("h") or [], "low": doc.get("l") or [],
                       "close": doc.get("c") or [], "volume": doc.get("v") or [], "vwap_bar": doc.get("vw") or []},
                      index=idx, dtype=float)
    df["session"] = [_classify_session(ts) for ts in df.index]
    return df


def fetch_all(E, out: Path, plan: dict, *, workers: int, fetch=None, splits_fetch=None) -> dict:
    """The data stage's fetch: one breaker per worker (DT.new_breaker), never the module breaker; a provider failure
    is retried DT._CB_TRIP_AFTER times, never cached; a range out of attempts is listed in failed_ranges."""
    DT = E.DT
    from sepa.symbols import for_massive
    fetch = fetch or DT._fetch_massive_minute
    if splits_fetch is None:
        from chart_maps import drop10_tab as D10
        splits_fetch = D10.fetch_splits_strict
    since = E.prev_day(date.fromisoformat(FIRST_SESSION)).isoformat()
    stats = {"breaker_waits": 0, "provider_failures": 0, "failed_ranges": [], "fetched": 0, "cached": 0,
             "empty": 0, "splits_failed": []}
    lock = threading.Lock()
    run = {"exhausted_in_a_row": 0, "stop": False}
    tasks = []
    for sym, p in sorted(plan.items()):
        for basis in ("u", "a"):
            for a, b in p[basis]:
                tasks.append(("bars", sym, basis, a, b))
        tasks.append(("splits", sym, None, None, None))
    lanes = [tasks[i::max(1, workers)] for i in range(max(1, workers))]

    def one_bars(cb, sym, basis, a, b) -> bool:
        path = _cache_path(out, basis, sym, a, b)
        if path.exists():
            with lock:
                stats["cached"] += 1
            return True
        for _attempt in range(DT._CB_TRIP_AFTER):
            waited = False
            while DT._cb_is_open(time.time(), cb):
                waited = True
                time.sleep(min(1.0, max(0.0, cb["open_until"] - time.time())) or 0.01)
            if waited:
                with lock:
                    stats["breaker_waits"] += 1
            DT.clear_fetch_failed()
            try:
                df = fetch(for_massive(sym), date.fromisoformat(a), date.fromisoformat(b), cb=cb,
                           adjusted=(basis == "a"))
            except Exception as exc:                            # noqa: BLE001 — never log the text (the URL holds the key)
                _log(f"fetch raised for {sym} {basis} {a}..{b}: {type(exc).__name__}")
                df, failed = None, True
            else:
                failed = df is None and DT.last_fetch_failed()
            if failed:
                with lock:
                    stats["provider_failures"] += 1
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            with gzip.open(tmp, "wt", encoding="utf-8") as fh:
                json.dump(_df_to_doc(df), fh)
            os.replace(tmp, path)
            with lock:
                stats["fetched"] += 1
                stats["empty"] += 1 if df is None or len(df) == 0 else 0
            return True
        return False

    def one_splits(sym) -> bool:
        path = out / "cache" / "splits" / f"{sym}.json"
        if path.exists():
            return True
        for _attempt in range(DT._CB_TRIP_AFTER):
            try:
                sp = splits_fetch(sym, since)
            except Exception as exc:                            # noqa: BLE001
                _log(f"split list failed for {sym}: {type(exc).__name__}")
                with lock:
                    stats["provider_failures"] += 1
                continue
            _write_atomic(path, json.dumps([{"execution_date": s.get("execution_date")} for s in sp or []]))
            return True
        return False

    def lane(ts):
        cb = DT.new_breaker()
        for kind, sym, basis, a, b in ts:
            if run["stop"]:
                return
            ok = one_bars(cb, sym, basis, a, b) if kind == "bars" else one_splits(sym)
            with lock:
                if kind != "bars":
                    if not ok:
                        stats["splits_failed"].append(sym)
                elif ok:
                    run["exhausted_in_a_row"] = 0
                else:
                    run["exhausted_in_a_row"] += 1
                    stats["failed_ranges"].append([sym, basis, a, b])
                    if run["exhausted_in_a_row"] >= DT._CB_TRIP_AFTER:
                        run["stop"] = True

    if workers <= 1:
        lane(lanes[0])
    else:
        ths = [threading.Thread(target=lane, args=(ts,), name=f"volbase-fetch-{i}") for i, ts in enumerate(lanes)]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
    stats["stopped_early"] = run["stop"]
    return stats


def stage_data(args, E=None, *, stores=None, fetch=None, splits_fetch=None) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if not _clock_ok():
        _log("REFUSED: inside the 09:00–16:30 ET window")
        return EXIT_CLOCK
    from scripts import resiliency_study as RS
    RS.block_writes()                                            # before ANY store is built
    E = E or _engines()
    lock = engine_lock()
    _write_atomic(out / "lock.json", _dump(lock))
    if stores is None:
        stores = {"5m": E.ST.default(), "1m": E.ST.for_variant(E.V.GG1)}
    elif callable(stores):
        stores = stores()
    coh = build_cohort(E, stores)
    coh.update(study=STUDY, made_at=now_utc().isoformat())
    _write_atomic(out / "cohort.json", _dump(coh))
    sel = set(_stride([r["symbol"] for r in coh["rows"]], args.stride, args.offset))
    plan = plan_fetch(E, [r for r in coh["rows"] if r["symbol"] in sel])
    _log(f"cohort rows {len(coh['rows'])}; symbols selected {len(sel)} (stride {args.stride} offset {args.offset})")
    stats = fetch_all(E, out, plan, workers=args.workers, fetch=fetch, splits_fetch=splits_fetch)
    bad = [a for a in RS.ATTEMPTED if not a.endswith(".create_index")]
    done = {"ok": not stats["failed_ranges"] and not bad, "stride": args.stride, "offset": args.offset,
            "n_symbols": len(sel), "n_rows": len(coh["rows"]), "fetch": stats, "attempted_writes": list(RS.ATTEMPTED),
            "lock_equal": lock["equal"], "at": now_utc().isoformat()}
    _write_atomic(out / "data.done", _dump(done))
    _log(f"data: fetched {stats['fetched']} cached {stats['cached']} empty {stats['empty']} failures "
         f"{stats['provider_failures']} failed_ranges {len(stats['failed_ranges'])} waits {stats['breaker_waits']}")
    if bad:
        return EXIT_RED
    return EXIT_PROVIDER if stats["failed_ranges"] else EXIT_OK


# ── minutes from the cache ───────────────────────────────────────────────────────────────────────────────────────
class Minutes:
    """The cached minute files of one basis ("u" as printed, "a" adjusted), one concatenated frame per symbol."""

    def __init__(self, out: Path, basis: str):
        self.out, self.basis, self._memo = Path(out), basis, {}

    def frame(self, sym: str):
        if sym in self._memo:
            return self._memo[sym]
        import pandas as pd
        parts = []
        d = self.out / "cache" / self.basis / sym
        for p in sorted(d.glob("*.json.gz")) if d.exists() else []:
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                parts.append(_doc_to_df(json.load(fh)))
        if not parts:
            self._memo[sym] = None
            return None
        df = pd.concat(parts).sort_index()
        df = df[~df.index.duplicated(keep="last")]
        self._memo = {sym: df}                                  # one symbol at a time (memory)
        return df

    def covered(self, sym: str, day: str) -> bool:
        d = self.out / "cache" / self.basis / sym
        if not d.exists():
            return False
        for p in d.glob("*.json.gz"):
            a, b = p.name[:-8].split("_")
            if a <= day <= b:
                return True
        return False


def _splits(out: Path, sym: str):
    p = out / "cache" / "splits" / f"{sym}.json"
    if not p.exists():
        return None
    return [str((s or {}).get("execution_date") or "")[:10] for s in _read_json(p)]


def _alert_of_rec(rec: dict) -> dict:
    a = dict(rec)
    a["at_utc"] = _aware(datetime.fromisoformat(rec["at_utc"])) if rec.get("at_utc") else None
    for k in ("break_on", "break_close", "entry_bar_t", "frame"):
        if a.get(k) is None:
            a.pop(k, None)
    return a


def _label_utc(E, stamp: str):
    """An ET bar stamp → naive UTC Timestamp."""
    return E.S.utc_naive(E.S.parse_bar_t(stamp[:16]))


# ── features (§3.2–3.3) ──────────────────────────────────────────────────────────────────────────────────────────
def row_status(E, rec: dict, out: Path, um: Minutes, now: datetime) -> Optional[str]:
    """The first exclusion reason of a row (None = a unit, pending the frames)."""
    if rec.get("line") != "live":
        return "shadow"
    if not rec.get("at_utc"):
        return "no_time"
    if rec.get("plan") != "ok":
        return rec.get("plan") or "no_plan"
    d = date.fromisoformat(rec["date"])
    b = E.L.session_bounds(d, datetime.fromisoformat(rec["at_utc"]))
    if b["same_end"] + E.L.SETTLE > now:
        return "not_due"
    sp = _splits(out, rec["symbol"])
    if sp is None:
        return "no_split_list"
    lo, hi = E.prev_day(d).isoformat(), b["same_date"].isoformat()
    if any(lo <= s <= hi for s in sp):
        return "split"
    if rec.get("thin"):
        return "thin"
    if rec.get("duplicate"):
        return "duplicate"
    return None


def first_print_session(E, raw) -> Optional[str]:
    """The ET session date of the symbol's first cached minute with volume > 0 (None when it never printed)."""
    if raw is None or len(raw) == 0 or "volume" not in raw.columns:
        return None
    hit = raw[raw["volume"].fillna(0) > 0]
    if len(hit) == 0:
        return None
    return E.S.et_of(hit.index.min()).date().isoformat()


def features_of_row(E, rec: dict, um: Minutes, am: Minutes) -> dict:
    """Clock, measures and base counts of one row — every bar read starts before the ring's last closed label."""
    VF, S = E.VF, E.S
    sym, d = rec["symbol"], date.fromisoformat(rec["date"])
    raw_u = um.frame(sym)
    if raw_u is None or not um.covered(sym, rec["date"]):
        return {"status": "no_data"}
    at = _aware(datetime.fromisoformat(rec["at_utc"]))
    variant = E.V.GG1 if rec["page"] == "1m" else None
    today_u = S.day_minutes(raw_u, d)
    prev_u = S.day_minutes(raw_u, E.prev_day(d))
    fr = VF.ring_frames(sym, d, at, prev_u, today_u, variant)
    if fr is None:
        return {"status": "no_frames"}
    clock = VF.ring_clock(fr, rec["kind"], rec.get("entry_bar_t_claim") if rec["kind"] == "aplus" else None)
    if clock is None:
        return {"status": "no_frames"}
    T = clock["T"]
    today_u = today_u[today_u.index < T]                         # nothing at or after the last closed label
    first_T = None
    if rec["kind"] == "potential" and rec.get("first_bar_t"):
        ft = _label_utc(E, rec["first_bar_t"])
        first_T = ft if ft < T else None
    m = VF.volume_features(today_u, clock, d, flt=rec.get("float_shares"), kind=rec["kind"], first_T=first_T)
    raw_a = am.frame(sym)
    if raw_a is not None and am.covered(sym, rec["date"]):
        today_a = S.day_minutes(raw_a, d)
        today_a = today_a[today_a.index < T]
        prior = [(h.isoformat(), S.day_minutes(raw_a, h)) for h in E.CX.history_window(d, VF.RVOL_SESSIONS)]
        m.update(VF.rvol_features(today_a, VF.listed_prior(prior, first_print_session(E, raw_a)), clock, d))
    else:
        m.update({"rvol60": None, "rvol30": None, "rvol_day": None})
    k = VF.base_features(fr, clock)
    par = {}
    if first_T is not None:
        w = VF.window_sum(today_u, VF._et_naive(d, E.VF.ET_PREMARKET_OPEN), first_T)
        par["fs_v_sess"] = w["v"]
    par["adj_day_v"] = (float(S.day_minutes(raw_a, d)["volume"].fillna(0).sum())
                        if raw_a is not None and am.covered(sym, rec["date"]) else None)
    par["raw_day_v"] = float(S.day_minutes(raw_u, d)["volume"].fillna(0).sum())
    return {"status": "ok", "T": T.isoformat(), "T0": clock["T0"].isoformat(), "T_et": clock["T_et"],
            "clock_hour": clock["clock_hour"], "stratum": clock["stratum"], "crosses_open": clock["crosses_open"],
            "entry_bar_ok": clock["entry_bar_ok"], "m": m, "k": k, "par": par}


def _rel(a, b):
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return None
    return abs(a - b) / b if b else None


def _median_of(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def build_analysis_rows(E, cohort_rows: list, feats: dict) -> list:
    """The analysis row both libraries read (design §3.8) — outcome fields filled later by `results`."""
    out = []
    for rec in cohort_rows:
        f = feats.get(rec["id"])
        if f is None:
            continue
        trig = rec.get("trigger")
        flt = rec.get("float_shares")
        row = {"id": rec["id"], "page": rec["page"], "kind": rec["kind"], "seg": rec.get("seg"),
               "armed": rec.get("armed"), "date": rec["date"], "symbol": rec["symbol"], "setup": rec.get("setup"),
               "unit": f.get("unit", False), "excluded": f.get("excluded"), "thin": bool(rec.get("thin")),
               "flagged": bool(rec.get("flagged")),
               "price_band": (None if trig is None else ("ge1" if trig >= E.BA.SUB_DOLLAR_LINE else "lt1")),
               "float_band": (None if not flt else ("le_k8" if flt <= E.GC.K8_MAX_FLOAT else "gt_k8")),
               "clock_hour": f.get("clock_hour"), "stratum": f.get("stratum"), "crosses_open": f.get("crosses_open"),
               "trigger": trig, "stop": rec.get("stop"), "r": rec.get("r"), "risk_pct": rec.get("r_pct"),
               "m": f.get("m") or {}, "k": f.get("k") or {}, "dried_ring": rec.get("dried_ring"),
               "T": f.get("T"), "T_et": f.get("T_et")}
        out.append(row)
    return out


def unit_table(E, rows: list) -> dict:
    VS = E.VS
    cells = {}
    for r in rows:
        if not r.get("unit"):
            continue
        for c in VS.cell_keys(r):
            x = cells.setdefault(c, {"units": 0, "dates": set(), "symbols": set(), "h1": [0, set()], "h2": [0, set()],
                                     "strata": {s: 0 for s in VS.CLOCK_STRATA}})
            x["units"] += 1
            x["dates"].add(r["date"])
            x["symbols"].add(r["symbol"])
            h = "h1" if r["date"] < OOS_FROM else "h2"
            x[h][0] += 1
            x[h][1].add(r["date"])
            if r.get("stratum") in x["strata"]:
                x["strata"][r["stratum"]] += 1
    return {c: {"n_units": x["units"], "n_dates": len(x["dates"]), "n_symbols": len(x["symbols"]),
                "h1": {"n_units": x["h1"][0], "n_dates": len(x["h1"][1])},
                "h2": {"n_units": x["h2"][0], "n_dates": len(x["h2"][1])}, "strata": x["strata"]}
            for c, x in sorted(cells.items())}


def all_cells(E, rows) -> list:
    return sorted({c for r in rows if r.get("unit") for c in E.VS.cell_keys(r)})


def _h1_all_rows(E, rows, cell):
    page, kind, seg = cell.split("|")[:3]
    if kind != "potential":
        return None
    return [r for r in rows if r.get("unit") and r["page"] == page and r["kind"] == "potential" and r["seg"] == seg
            and r["date"] < OOS_FROM]


def cuts_for(E, rows, cell) -> dict:
    """{measure: floor_cuts} from the MEASURES only (outcome-blind except win_min / win_q20, which need win15 and are
    filled in `results`)."""
    VS = E.VS
    us = VS.units(rows, cell)
    h1, _h2 = VS.halves(us, OOS_FROM)
    h1_all = _h1_all_rows(E, rows, cell)
    out = {}
    for m in MEASURES:
        c = VS.floor_cuts(h1, m, h1_all_rows=h1_all, cell_rows=us)
        c["win_min"] = c["win_q20"] = None                      # outcome-based: set only in `results`
        out[m] = c
    return out


def precount(E, rows: list) -> dict:
    """Outcome-blind: per cell × measure × outcome-blind floor, the cut and the removed side's alerts and dates."""
    VS = E.VS
    res = {}
    for cell in all_cells(E, rows):
        us = VS.units(rows, cell)
        cuts = cuts_for(E, rows, cell)
        per = {}
        for m in MEASURES:
            fl = {}
            for fk in OUTCOME_BLIND_FLOORS:
                cut = cuts[m].get(fk)
                if cut is None:
                    continue
                kf = VS.measure_cut(m, cut)
                kept, removed = VS._split(us, kf)
                fl[fk] = {"cut": cut, "n_removed": len(removed), "n_kept": len(kept),
                          "n_dates_removed": len({r["date"] for r in removed})}
            per[m] = {"coverage": sum(1 for r in us if VS._mv(r, m) is not None), "floors": fl}
        res[cell] = {"cuts": cuts, "measures": per}
    return res


def qb_counts(E, rows: list, snaps: dict, cohort_rows: list) -> dict:
    """B0 snapshot ordinals + stamped A+ by card; B1 equality; B2 counts per definition and cell."""
    by_ord = {"broke": {}, "forming": {}}
    nd_by_max = {}
    nd = 0
    for d, xs in sorted(snaps.items()):
        for x in xs:
            nd += 1
            broke = 0
            for run in x.get("runs") or []:
                for b in run.get("bases") or []:
                    o = int(b.get("n") or 0)
                    key = "broke" if b.get("state") == "broke" else ("forming" if b.get("state") == "forming" else None)
                    if key:
                        by_ord[key][o] = by_ord[key].get(o, 0) + 1
                    if key == "broke":
                        broke = max(broke, o)
            nd_by_max[broke] = nd_by_max.get(broke, 0) + 1
    stamped = {}
    for rec in cohort_rows:
        if rec["page"] == "5m" and rec["kind"] == "aplus" and rec.get("line") == "live" and isinstance(
                rec.get("run_base_n"), int) and isinstance(rec.get("run_base_forming"), bool):
            card = rec["run_base_n"] + (1 if rec["run_base_forming"] else 0)
            stamped[card] = stamped.get(card, 0) + 1
    eq = {"n_stamped": 0, "n_equal": 0, "mismatch": []}
    recs = {r["id"]: r for r in cohort_rows}
    for r in rows:
        rec = recs.get(r["id"]) or {}
        if rec.get("kind") != "aplus" or not isinstance(rec.get("run_base_n"), int) or not r.get("k"):
            continue
        k0 = (r["k"] or {}).get("D0") or {}
        eq["n_stamped"] += 1
        if k0.get("n") == rec["run_base_n"] and k0.get("forming") == rec.get("run_base_forming"):
            eq["n_equal"] += 1
        else:
            eq["mismatch"].append({"id": r["id"], "stamp": [rec["run_base_n"], rec.get("run_base_forming")],
                                   "engine": [k0.get("n"), k0.get("forming")]})
    defs = {}
    for D in E.VF.RB_DEFS:
        cnt = {}
        for cell in all_cells(E, rows):
            us = E.VS.units(rows, cell)
            c = {"card": {}, "day": {}}
            for r in us:
                for read in ("card", "day"):
                    v = ((r.get("k") or {}).get(D) or {}).get(read)
                    key = "none" if v is None else (str(v) if v < 4 else "4+")
                    c[read][key] = c[read].get(key, 0) + 1
            cnt[cell] = c
        defs[D] = {"switches": E.VF.RB_DEFS[D], "counts": cnt}
    return {"precount": {"snapshots": {"sessions": len(snaps), "name_days": nd,
                                       "broke_by_ordinal": {str(k): v for k, v in sorted(by_ord["broke"].items())},
                                       "forming_by_ordinal": {str(k): v for k, v in sorted(by_ord["forming"].items())},
                                       "name_days_by_max": {str(k): v for k, v in sorted(nd_by_max.items())}},
                         "stamped_aplus": {"by_card": {str(k): v for k, v in sorted(stamped.items())}}},
            "equality": eq, "defs": defs}


def render_precount(fe: dict) -> str:
    lines = [f"# {STUDY} — PRECOUNT (outcome-blind)", "",
             f"stride {fe['stride']} offset {fe['offset']} · rows {fe['n_rows']} · units {fe['n_units']}", "",
             "## Units by cell", "", "| cell | units | dates | symbols | H1 units / dates | H2 units / dates | "
             "first_hour | h15 | rest |", "|---|---|---|---|---|---|---|---|---|"]
    for c, x in fe["unit_table"].items():
        lines.append(f"| {c} | {x['n_units']} | {x['n_dates']} | {x['n_symbols']} | {x['h1']['n_units']} / "
                     f"{x['h1']['n_dates']} | {x['h2']['n_units']} / {x['h2']['n_dates']} | "
                     f"{x['strata']['first_hour']} | {x['strata']['h15']} | {x['strata']['rest']} |")
    lines += ["", "## Exclusions", ""] + [f"- {k}: {v}" for k, v in sorted(fe["excluded"].items())]
    for cell in DEFER_CELLS:
        pc = fe["precount"].get(cell)
        if not pc:
            lines += ["", f"## {cell}: no units in this run"]
            continue
        lines += ["", f"## {cell} — the outcome-blind floors (removed side)", "",
                  "| measure | coverage | floor | cut | removed alerts | removed dates | kept alerts |",
                  "|---|---|---|---|---|---|---|"]
        for m, x in pc["measures"].items():
            for fk, f in x["floors"].items():
                if fk == "strat_q20":
                    continue
                lines.append(f"| {m} | {x['coverage']} | {fk} | {f['cut']:.6g} | {f['n_removed']} | "
                             f"{f['n_dates_removed']} | {f['n_kept']} |")
    qb = fe["qb"]["precount"]
    lines += ["", "## Q-B precount", "", f"snapshots: {qb['snapshots']}", f"stamped A+ by card: {qb['stamped_aplus']}",
              f"engine equality on stamps: {fe['qb']['equality']['n_equal']} / {fe['qb']['equality']['n_stamped']}",
              "", "## Parity (no outcome)", "", f"{fe['parity']}"]
    return "\n".join(lines) + "\n"


def stage_features(args, E=None) -> int:
    out = Path(args.out)
    if args.workers != 1:
        return EXIT_INPUT
    if not _clock_ok():
        _log("REFUSED: inside the 09:00–16:30 ET window")
        return EXIT_CLOCK
    _one_thread()
    from scripts import resiliency_study as RS
    RS.block_writes()
    E = E or _engines()
    if not (out / "cohort.json").exists():
        return EXIT_INPUT
    coh = _read_json(out / "cohort.json")
    sel = set(_stride([r["symbol"] for r in coh["rows"]], args.stride, args.offset))
    um, am = Minutes(out, "u"), Minutes(out, "a")
    now = now_utc()
    feats, excluded = {}, {}
    recs = sorted([r for r in coh["rows"] if r["symbol"] in sel], key=lambda r: (r["symbol"], r["date"], r["id"]))
    t0 = time.time()
    for i, rec in enumerate(recs):
        why = row_status(E, rec, out, um, now)
        f = {"status": "skipped"}
        if why not in ("shadow", "no_time", "no_plan", "no_risk", "not_due", "split", "no_split_list"):
            try:
                f = features_of_row(E, rec, um, am)
            except Exception as exc:                            # noqa: BLE001 — a row never takes the stage down
                _log(f"features failed on {rec['id']}: {type(exc).__name__}: {exc}")
                f = {"status": "error"}
        if f.get("status") != "ok" and why is None:
            why = f.get("status")
        f["unit"] = why is None
        f["excluded"] = why
        excluded[why or "unit"] = excluded.get(why or "unit", 0) + 1
        feats[rec["id"]] = f
        if (i + 1) % 200 == 0:
            _log(f"features {i + 1}/{len(recs)} ({time.time() - t0:.0f}s)")
    rows = build_analysis_rows(E, [r for r in coh["rows"] if r["id"] in feats], feats)
    recs_by = {r["id"]: r for r in coh["rows"]}
    par = {"t_entry_bar": {"n": 0, "equal": 0}, "t_entry_bar_1m_slow_frame": {"n": 0, "equal": 0}, "k11_volume": {"n": 0, "rel_diff_median": None},
           "rotation": {"n": 0, "rel_diff_median": None}, "adj_vs_raw": {"n": 0, "equal": 0}}
    k11d, rotd = [], []
    for rid, f in feats.items():
        if f.get("status") != "ok":
            continue
        rec = recs_by[rid]
        if f.get("entry_bar_ok") is not None:
            key = "t_entry_bar" if rec["page"] == "5m" else "t_entry_bar_1m_slow_frame"
            par[key]["n"] += 1
            par[key]["equal"] += 1 if f["entry_bar_ok"] else 0
        p = f.get("par") or {}
        if p.get("fs_v_sess") is not None and rec.get("first_tells_volume"):
            k11d.append(_rel(p["fs_v_sess"], rec["first_tells_volume"]))
            if rec.get("float_shares") and rec.get("rotation_x"):
                rotd.append(_rel(p["fs_v_sess"] / float(rec["float_shares"]), rec["rotation_x"]))
        if p.get("adj_day_v") is not None and _splits(out, rec["symbol"]) == []:
            par["adj_vs_raw"]["n"] += 1
            par["adj_vs_raw"]["equal"] += 1 if abs(p["adj_day_v"] - p["raw_day_v"]) < 0.5 else 0
    par["k11_volume"] = {"n": len([x for x in k11d if x is not None]), "rel_diff_median": _median_of(k11d)}
    par["rotation"] = {"n": len([x for x in rotd if x is not None]), "rel_diff_median": _median_of(rotd)}
    fe = {"study": STUDY, "stride": args.stride, "offset": args.offset, "n_rows": len(recs),
          "n_units": sum(1 for f in feats.values() if f["unit"]), "excluded": excluded, "features": feats,
          "unit_table": unit_table(E, rows), "precount": precount(E, rows),
          "qb": qb_counts(E, rows, coh.get("snapshots") or {}, coh["rows"]), "parity": par,
          "attempted_writes": list(RS.ATTEMPTED)}
    text = _dump(fe)
    _write_atomic(out / "features.json", text)
    _write_atomic(out / "features.sha256", hashlib.sha256(text.encode("utf-8")).hexdigest() + "  features.json\n")
    _write_atomic(out / "precount.md", render_precount(fe))
    bad = [a for a in RS.ATTEMPTED if not a.endswith(".create_index")]
    _write_atomic(out / "features.done", _dump({"ok": not bad, "stride": args.stride, "offset": args.offset,
                                                "n_rows": len(recs), "n_units": fe["n_units"],
                                                "scripts": _scripts_sha(), "at": now_utc().isoformat()}))
    _log(f"features: rows {len(recs)} units {fe['n_units']} excluded {excluded}")
    return EXIT_RED if bad else EXIT_OK


# ── freeze (HOST, stdlib only) ───────────────────────────────────────────────────────────────────────────────────
def stage_freeze(args) -> int:
    out = Path(args.out)
    if (out / "freeze.sha256").exists() or (out / "outcomes.json").exists() or (out / "results.done").exists() \
            or ((out / "blocks").exists() and any(p.is_file() for p in (out / "blocks").rglob("*"))):
        print("REFUSED: a freeze or an outcome already exists in this --out", file=sys.stderr)
        return EXIT_INPUT
    if not (out / "features.done").exists():
        print("REFUSED: features.done is missing", file=sys.stderr)
        return EXIT_INPUT
    fd = _read_json(out / "features.done")
    if int(fd.get("stride") or 1) != 1:
        print("REFUSED: features.done comes from a strided smoke run", file=sys.stderr)
        return EXIT_INPUT
    made_by, now_sha = fd.get("scripts"), _scripts_sha()
    if not isinstance(made_by, dict) or made_by != now_sha:
        differ = sorted(n for n in HASHED_SCRIPTS if not isinstance(made_by, dict) or made_by.get(n) != now_sha[n])
        print(f"REFUSED: features.json was not made by the scripts on disk ({', '.join(differ)}); re-run features",
              file=sys.stderr)
        return EXIT_INPUT
    if not args.design or not args.prereg or not Path(args.design).exists() or not Path(args.prereg).exists():
        print("REFUSED: --design / --prereg missing", file=sys.stderr)
        return EXIT_INPUT
    (out / "frozen").mkdir(exist_ok=True)
    for src, name in ((args.design, "design.md"), (args.prereg, "prereg.md")):
        with open(src, "rb") as fi, open(out / "frozen" / name, "xb") as fo:
            fo.write(fi.read())
    lines = [f"{_sha256_file(WORK_ROOT / n)}  {n}" for n in HASHED_SCRIPTS]
    lines += [f"{_sha256_file(out / n)}  {n}" for n in HASHED_OUT]
    with open(out / "freeze.sha256", "x", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"frozen: {len(lines)} lines, sha256 of freeze.sha256 = {_sha256_file(out / 'freeze.sha256')}")
    return EXIT_OK


def check_freeze(out: Path) -> str:
    """The sha256 of freeze.sha256 when every listed file hashes equal; Exit(3) otherwise."""
    p = out / "freeze.sha256"
    if not p.exists():
        raise Exit(EXIT_INPUT, "no freeze")
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        h, name = line.split("  ", 1)
        path = (WORK_ROOT / name) if name.startswith("scripts/") else (out / name)
        if not path.exists() or _sha256_file(path) != h:
            raise Exit(EXIT_INPUT, f"hash differs: {name}")
    return _sha256_file(p)


# ── results ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _bars_u(E, um: Minutes, rec: dict):
    raw = um.frame(rec["symbol"])
    if raw is None:
        return None, None, None
    d = date.fromisoformat(rec["date"])
    at = _aware(datetime.fromisoformat(rec["at_utc"]))
    play = E.L.session_bounds(d, at)["same_date"]
    import pandas as pd
    days = [E.S.day_minutes(raw, d)]
    if play != d:
        days.append(E.S.day_minutes(raw, play))
    both = pd.concat([x for x in days if x is not None and len(x)]) if any(
        x is not None and len(x) for x in days) else None
    return (E.L.bars_from_frame(both) if both is not None else []), days[0], play


def _full_frame(E, um: Minutes, rec: dict):
    """The counting frame built with now = 20:00 ET + settle of the ring's session (B4, matched bars, defer)."""
    raw = um.frame(rec["symbol"])
    if raw is None:
        return None, None
    d = date.fromisoformat(rec["date"])
    today = E.S.day_minutes(raw, d)
    prev = E.S.day_minutes(raw, E.prev_day(d))
    end = E.S.at_et(d, E.VF.ET_AFTERHOURS_CLOSE) + timedelta(seconds=E.GC.BAR_SETTLE_SEC)
    fr = E.VF.ring_frames(rec["symbol"], d, end, prev, today, None)
    return (E.RB.frame_of(fr) if fr is not None else None), today


def compute_outcomes(E, out: Path, coh: dict, fe: dict, freeze_sha: str) -> dict:
    import pandas as pd
    VF, VS = E.VF, E.VS
    um = Minutes(out, "u")
    recs = {r["id"]: r for r in coh["rows"]}
    feats = fe["features"]
    rows = build_analysis_rows(E, [recs[i] for i in feats], feats)
    by_id = {r["id"]: r for r in rows}
    res = {"freeze_sha": freeze_sha, "rows": {}, "matched": [], "base_breaks": [], "defer": {}}
    ring_labels = {}
    for r in rows:
        if r.get("T"):
            ring_labels.setdefault((r["date"], r["symbol"]), []).append(r["T"])
    pc = fe["precount"]
    for rid in sorted(feats, key=lambda i: (recs[i]["symbol"], recs[i]["date"], i)):
        f = feats[rid]
        if f.get("status") != "ok":
            continue
        rec = recs[rid]
        bars_u, today_u, _play = _bars_u(E, um, rec)
        if bars_u is None:
            continue
        o = VF.outcomes(_alert_of_rec(rec), bars_u, today_u, (rec.get("stored") or {}).get("same"),
                        (rec.get("stored") or {}).get("win30"))
        o.pop("g", None)
        res["rows"][rid] = o
    for cell in DEFER_CELLS:
        if cell not in pc:
            continue
        us = VS.units(rows, cell)
        cuts = pc[cell]["cuts"]["v60"]
        kind = cell.split("|")[1]
        for u in sorted(us, key=lambda x: (x["symbol"], x["date"], x["id"])):
            rec = recs[u["id"]]
            F_full, today_u = _full_frame(E, um, rec)
            if F_full is None:
                continue
            o = res["rows"].get(u["id"]) or {}
            clock = {"T": E.S.utc_naive(pd.Timestamp(u["T"]))}
            for fk in OUTCOME_BLIND_FLOORS:
                if fk == "strat_q20":
                    continue
                cut = cuts.get(fk)
                if cut is None or VS._mv(u, "v60") is None or VS._mv(u, "v60") >= cut:
                    continue
                d = VF.defer(clock, kind, F_full, today_u, cut, trigger=u["trigger"], stop=u["stop"],
                             session=u["date"], fill_t=o.get("fill_t"), exit_t=o.get("exit_t"))
                res["defer"].setdefault(cell, {}).setdefault(fk, {})[u["id"]] = d
            unit = dict(u, kind=kind, T=clock["T"])
            for k in (E.BR.STAMP_KEY, E.BR.CLOSE_KEY):
                if rec.get(k) is not None:
                    unit[k] = rec[k]
            for mb in VF.matched_bars(unit, F_full, today_u, ring_labels.get((u["date"], u["symbol"]), []),
                                      kind=kind, session=u["date"]):
                if mb["j"] is None:
                    continue
                ck = VF.clock_at(F_full, mb["j"], kind, u["date"])
                tu = today_u[today_u.index < ck["T"]]
                mm = VF.volume_features(tu, ck, date.fromisoformat(u["date"]), flt=rec.get("float_shares"), kind=kind)
                bars_u, _t, _p = _bars_u(E, um, dict(rec, at_utc=mb["alert"]["at_utc"].isoformat()))
                oo = VF.outcomes(mb["alert"], bars_u or [])
                oo.pop("g", None)
                res["matched"].append({"cell": cell, "unit_id": u["id"], "id": mb["alert"]["id"], "date": u["date"],
                                       "symbol": u["symbol"], "stratum": ck["stratum"], "m": mm,
                                       "crosses_open": ck["crosses_open"], **oo})
    seen = set()
    for r in sorted(rows, key=lambda x: (x["symbol"], x["date"], x["id"])):
        if not r.get("unit") or r["page"] != "5m" or (r["date"], r["symbol"]) in seen:
            continue
        seen.add((r["date"], r["symbol"]))
        F_full, today_u = _full_frame(E, um, recs[r["id"]])
        if F_full is None:
            continue
        for b in VF.base_breaks(F_full, r["date"]):
            fp = VF.forward_path(today_u, b["label"], r["date"], horizon_min=E.GC.STUDY_TIME_EXIT_MIN, c0=b["c0"],
                                 lo=b["lo"])
            res["base_breaks"].append(dict({k: v for k, v in b.items() if k != "label"}, date=r["date"],
                                           symbol=r["symbol"], hour=int(b["broke_t"][11:13]), **fp))
    return res


def merged_rows(E, coh, fe, outc) -> list:
    recs = {r["id"]: r for r in coh["rows"]}
    feats = fe["features"]
    rows = build_analysis_rows(E, [recs[i] for i in feats], feats)
    for r in rows:
        o = outc["rows"].get(r["id"]) or {}
        filled = bool(o.get("filled")) and o.get("R_net") is not None
        r.update({"filled": filled, "R_gross": o.get("R_gross"), "R_net": o.get("R_net"),
                  "R_alert_gross": o.get("R_gross") if filled else 0.0,
                  "R_alert_net": o.get("R_net") if filled else 0.0, "stop_out": o.get("stop_out"),
                  "win15": o.get("win15"), "run_pct": o.get("run_pct"), "x3_R_gross": o.get("x3_R_gross"),
                  "x3_R_net": o.get("x3_R_net"), "mfe_R": o.get("mfe_R"), "giveback": o.get("giveback"),
                  "fill_t": o.get("fill_t"), "exit_t": o.get("exit_t"),
                  "stored_same": _stored_block((recs[r["id"]].get("stored") or {}).get("same")),
                  "regrade": {"entry": o.get("entry"), "outcome": o.get("outcome"), "fill_px": o.get("fill_px")}})
        if r["id"] not in outc["rows"]:
            r["unit"] = False
            r["excluded"] = r.get("excluded") or "no_outcome"
        elif r.get("unit") and o.get("regrade_equal") is False:
            r["unit"] = False                                   # design §3.4: a mismatch leaves every rate
            r["excluded"] = "regrade_mismatch"
    return rows


def stored_grade_twin(E, rows, cell, kf) -> dict:
    """Design §3.4: the stored-grade twin of the primary floor. The cell's units plus its `regrade_mismatch` rows, every
    one read on the STORED Track-record grade (entry / outcome only — the stored grade carries no target price, so no
    R is formed from it), kept vs removed by the primary floor; and every mismatch row listed with both grades."""
    VS = E.VS
    rs = [r for r in rows if cell in VS.cell_keys(r) and (r.get("unit") or r.get("excluded") == "regrade_mismatch")]

    def side(xs):
        st = [x.get("stored_same") or {} for x in xs]
        filled = [s for s in st if s.get("entry") == "filled"]
        n_loss = sum(1 for s in filled if s.get("outcome") == "loss")
        return {"n_alerts": len(xs), "n_dates": len({x["date"] for x in xs}), "n_filled": len(filled),
                "n_win": sum(1 for s in filled if s.get("outcome") == "win"), "n_loss": n_loss,
                "n_open": sum(1 for s in filled if s.get("outcome") not in ("win", "loss")),
                "n_no_stored": sum(1 for s in st if not s), "stop_rate": (n_loss / len(filled)) if filled else None}
    kept = [r for r in rs if kf(r) is True]
    removed = [r for r in rs if kf(r) is False]
    mism = [r for r in rs if r.get("excluded") == "regrade_mismatch"]
    return {"graded_on": "stored", "n_regrade_mismatch": len(mism), "kept": side(kept), "removed": side(removed),
            "mismatch": [{"id": r["id"], "side": ("kept" if kf(r) is True else "removed" if kf(r) is False else None),
                          "stored": {k: (r.get("stored_same") or {}).get(k) for k in ("entry", "outcome", "fill_px")},
                          "regrade": r.get("regrade")} for r in sorted(mism, key=lambda x: x["id"])]}


def measure_block(E, rows, cell, measure, cuts: dict, defers: dict, *, draws, sets) -> dict:
    """Everything of one (cell, measure): coverage, edges, curve (+ median line), trend, floors."""
    VS = E.VS
    us = VS.units(rows, cell)
    h1, h2 = VS.halves(us, OOS_FROM)
    base_seed = VS.seed_of(SEED, cell, measure)
    vals = [VS._mv(r, measure) for r in us]
    pooled_e = VS.edges(vals, VS.QUANTILES)
    cv = VS.curve(us, measure, pooled_e, draws=draws, seed=VS.seed_of(SEED, cell, measure, "curve"))
    small = any(q["too_small"] for q in cv) if cv else True
    out = {"coverage": {"n": sum(1 for v in vals if v is not None), "n_none": sum(1 for v in vals if v is None)},
           "edges": {"pooled": pooled_e, "h1": VS.edges([VS._mv(r, measure) for r in h1], VS.QUANTILES)},
           "curve": cv,
           "median_split": (VS.median_split(us, measure, draws=draws, seed=VS.seed_of(SEED, cell, measure, "median"))
                            if small else None),
           "trend": VS.trend(us, measure, draws=draws, seed=VS.seed_of(SEED, cell, measure, "trend")),
           "floors": {}}
    wc = VS.floor_cuts(h1, measure)
    allc = dict(cuts, win_min=wc["win_min"], win_q20=wc["win_q20"])
    for fk in POOLED_FLOORS + H2_ONLY_FLOORS:
        cut = allc.get(fk)
        if cut is None or (isinstance(cut, dict) and not any(v is not None for v in cut.values())):
            continue
        kf = VS.measure_cut(measure, cut, name=fk)
        seed = VS.seed_of(SEED, cell, measure, fk, "pooled")
        fb = {"cut": cut, "cut_from": ("h1" if fk.startswith("h1") else ("all_dates" if fk == "strat_q20" else
                                                                           ("h1_winners" if fk.startswith("win")
                                                                            else "constant"))),
              "descriptive": fk in DESCRIPTIVE_FLOORS, "pooled": None, "h1": None, "h2": None, "defer": None}
        if fk in POOLED_FLOORS:
            fb["pooled"] = VS.floor_block(us, kf, m=M, draws=draws, sets=sets, seed=seed)
        if fk in HALF_FLOORS:
            fb["h1"] = VS.half_block(h1, kf)
        if fk in HALF_FLOORS or fk in H2_ONLY_FLOORS:
            fb["h2"] = VS.half_block(h2, kf)
        if measure == "v60" and cell in DEFER_CELLS and fk in defers:
            removed = [r for r in us if kf(r) is False]
            fb["defer"] = VS.defer_block(defers[fk], removed)
        out["floors"][fk] = fb
    return out


def cell_block(E, rows, cell, measures: dict, cuts_all: dict, matched: list, *, draws, sets) -> dict:
    VS, GC, BA = E.VS, E.GC, E.BA
    us = VS.units(rows, cell)
    t = VS._trades(us)
    base = {"n_alerts": len(us), "n_trades": len(t),
            "win15_rate": VS._mean(1.0 if r["win15"] else 0.0 for r in us if r.get("win15") is not None),
            "stop_rate": VS._mean(1.0 if r.get("stop_out") else 0.0 for r in t)}
    for key in ("R_gross", "R_net", "R_alert_net"):
        src = t if key != "R_alert_net" else us
        vals = [r[key] for r in src if VS._fin(r.get(key)) is not None]
        dts = [r["date"] for r in src if VS._fin(r.get(key)) is not None]
        sy = [r["symbol"] for r in src if VS._fin(r.get(key)) is not None]
        base[key] = {"mean": VS._mean(vals),
                     "ci_date": VS._cci(vals, dts, draws=draws, seed=VS.seed_of(SEED, cell, "base", key, "d")),
                     "ci_symbol": VS._cci(vals, sy, draws=draws, seed=VS.seed_of(SEED, cell, "base", key, "s"))}
    out = {"base": base, "measures": measures, "family": VS.family_shuffle(
        us, {m: (cuts_all.get(m) or {}).get("h1_q20") for m in MEASURES}, sets=sets,
        seed=VS.seed_of(SEED, cell, "family"))}
    pc = (cuts_all.get(PRIMARY[0]) or {}).get(PRIMARY[1])
    if cell in DEFER_CELLS and pc is not None:
        kf = VS.measure_cut(PRIMARY[0], pc, name=PRIMARY[1])
        fl = measures[PRIMARY[0]]["floors"].get(PRIMARY[1]) or {}
        block = fl.get("pooled")
        ge1 = [r for r in us if r.get("price_band") == "ge1"]
        prim = {"measure": PRIMARY[0], "floor": PRIMARY[1], "cut": pc,
                "price_ge1": VS.floor_block(ge1, kf, m=M, draws=draws, sets=sets,
                                            seed=VS.seed_of(SEED, cell, "price_ge1")),
                "date_only": {k: v for k, v in VS.floor_block(us, kf, m=M, draws=draws, sets=sets,
                                                              seed=VS.seed_of(SEED, cell, "date_only"),
                                                              date_only=True).items()
                              if k in ("random_removal", "shuffle")}}
        if cell == VERDICT_CELL:
            w = VS.word(block, fl.get("h1"), fl.get("h2"), m=M)
            kept = [r for r in us if kf(r) is True]
            prim.update(word=w, declared=False, pays=VS.pays(kept, draws=draws, seed=VS.seed_of(SEED, cell, "pays")))
        else:
            prim.update(word="TOO_SMALL", declared=True, pays=None)
        prim["sentence"] = primary_sentence(cell, prim, block, fl)
        out["primary"] = prim
        out["twins"] = twins(E, rows, cell, kf, draws=draws, sets=sets)
        mrows = kept_matched(matched, cell, us)
        out["matched_bars"] = dict(VS.matched_block(us, [dict(m, filled=bool(m.get("filled")) and m.get("R_net")
                                                              is not None) for m in mrows], kf,
                                                    draws=draws, seed=VS.seed_of(SEED, cell, "matched")),
                                   missing=sum(1 for u in us if not any(m["unit_id"] == u["id"] for m in mrows)))
        out["k3"] = k3_block(E, us, pc, draws=draws)
    return out


def kept_matched(matched: list, cell: str, us: list) -> list:
    """The cell's matched bars whose unit is still a unit after merged_rows (a regrade_mismatch unit takes its bars
    out with it)."""
    keep = {u["id"] for u in us}
    return [m for m in matched if m["cell"] == cell and m.get("unit_id") in keep]


def twins(E, rows, cell, kf, *, draws, sets) -> dict:
    VS = E.VS
    us = VS.units(rows, cell)
    page, kind, seg = cell.split("|")[:3]
    allrows = [r for r in rows if r["page"] == page and r["kind"] == kind and r.get("seg") == seg and r.get("T")
               and (kind != "potential" or bool(r.get("armed")) == (cell.endswith("armed")))]
    allrows = [r for r in allrows if r.get("excluded") in (None, "thin", "duplicate", "regrade_mismatch") and r["id"]]

    def fb(rs, name, placebo=False):
        return VS.floor_block(rs, kf, m=M, draws=draws, sets=sets, seed=VS.seed_of(SEED, cell, "twin", name),
                              placebo=placebo)
    return {"price_ge1": None, "price_lt1": fb([r for r in us if r.get("price_band") == "lt1"], "lt1"),
            "float_le_k8": fb([r for r in us if r.get("float_band") == "le_k8"], "fle"),
            "float_gt_k8": fb([r for r in us if r.get("float_band") == "gt_k8"], "fgt"),
            "clock": {s: fb([r for r in us if r.get("stratum") == s], f"clk{s}") for s in VS.CLOCK_STRATA},
            "setup": {s: fb([r for r in us if r.get("setup") == s], f"set{s}")
                      for s in sorted({r.get("setup") for r in us if r.get("setup")})},
            "thin_in": fb([dict(r, unit=True) for r in allrows if r.get("excluded") in (None, "thin")], "thin"),
            "every_row": fb([dict(r, unit=True) for r in allrows], "every"),
            "regrade_in": fb([dict(r, unit=True) for r in allrows if r.get("excluded") in (None, "regrade_mismatch")],
                             "regrade_in"),
            "stored_grade": stored_grade_twin(E, rows, cell, kf),
            "no_fidelity_flagged": fb([r for r in us if not r.get("flagged")], "nofid")}


def k3_block(E, us, cut, *, draws) -> dict:
    VS = E.VS
    e = VS.edges([VS._mv(r, "v60") for r in us], VS.QUANTILES)
    by = {}
    for r in us:
        q = VS.fifth(VS._mv(r, "v60"), e)
        if q is None:
            continue
        by.setdefault(q, []).append(r)
    fifths = [{"q": q, "n": len(rs), "acc_median": VS._median(VS._mv(r, "acc") for r in rs),
               "dry60_median": VS._median(VS._mv(r, "dry60") for r in rs),
               "risk_pct_median": VS._median(r.get("risk_pct") for r in rs)} for q, rs in sorted(by.items())]
    x = [VS._mv(r, "v60") for r in us]
    corr = {k: VS.spearman(x, [VS._mv(r, k) if k != "risk_pct" else r.get("risk_pct") for r in us])
            for k in ("acc", "dry60", "risk_pct")}
    corr["dry_ratio"] = None
    grid = {}
    for r in us:
        v = VS._mv(r, "v60")
        if v is None or r.get("dried_ring") is None:
            continue
        key = f"{'over' if v >= cut else 'under'}|{'dried' if r['dried_ring'] else 'not_dried'}"
        grid.setdefault(key, []).append(r)
    two = {k: {"n_alerts": len(v), "n_trades": len(VS._trades(v))} for k, v in sorted(grid.items())}
    return {"by_construction_n": len(us), "corr": corr, "by_fifth": fifths, "dried_ring_2x2": two}


def primary_sentence(cell, prim, block, fl) -> str:
    if prim.get("declared"):
        n = (block or {}).get("n_alerts_all")
        return (f"A+ in regular hours: {n} rings. A bottom-fifth volume floor would remove about "
                f"{(block or {}).get('n_removed')} — too few to measure. Tables only.")
    h1, h2 = (fl or {}).get("h1") or {}, (fl or {}).get("h2") or {}
    s1, s2 = h1.get("gap_net"), h2.get("gap_net")
    if s1 is None or s2 is None:
        lead = "No sign on " + ("either half" if s1 is None and s2 is None else ("H1" if s1 is None else "H2")) + \
            " (a side holds no trade)"
    else:
        lead = "Same sign before and after 11-11" if (s1 > 0) == (s2 > 0) else "The sign flips at 11-11"
    half = lead + \
        " — a sign check across the 11-11 rule change (which names count as armed changed that day), not an " \
        "out-of-sample test."
    tail = "" if prim.get("pays") else " The alerts it keeps still lose after costs."
    return f"Armed 🧠 in regular hours, floor {prim['measure']} ≥ the H1 bottom-fifth cut: {prim['word']}. {half}{tail}"


def qb_results(E, rows, outc, *, draws, sets) -> dict:
    VS, GC = E.VS, E.GC
    defs = {}
    for D in E.VF.RB_DEFS:
        cells = {}
        for cell in all_cells(E, rows):
            us = VS.units(rows, cell)
            cells[cell] = {read: VS.base_block(us, D, read, climax_n=GC.RUN_BASE_CLIMAX_N, m=M, draws=draws,
                                               sets=sets, seed=VS.seed_of(SEED, "qb", D, cell, read))
                           for read in ("card", "day")}
            cells[cell]["card_out"] = VS.base_block(us, D, "card", climax_n=GC.RUN_BASE_OUT_N, m=M, draws=draws,
                                                    sets=sets, seed=VS.seed_of(SEED, "qb", D, cell, "out"))
        bb = [b for b in outc.get("base_breaks", []) if b["D"] == D]
        late = [b for b in bb if b["n"] >= GC.RUN_BASE_CLIMAX_N]
        early = [b for b in bb if b["n"] < GC.RUN_BASE_CLIMAX_N]
        fwd = {k: VS.hour_weighted_gap(late, early, k, draws=draws, seed=VS.seed_of(SEED, "qb", D, k))
               for k in ("ret_h", "mfe_h", "mae_h", "ret_close", "giveback")}
        ulf = [b for b in late if b.get("under_low_first") is not None]
        sd3 = len({(b["date"], b["symbol"]) for b in late})
        by_ord = {}
        for b in bb:
            by_ord[str(b["n"])] = by_ord.get(str(b["n"]), 0) + 1
        defs[D] = {"switches": E.VF.RB_DEFS[D], "cells": cells, "symbol_days_with_3rd": sd3,
                   "bases_by_ordinal": by_ord,
                   "base_breaks": {"n_early": len(early), "n_late": len(late), "fwd": fwd,
                                   "under_low_first_late": (sum(1 for b in ulf if b["under_low_first"]) / len(ulf))
                                   if ulf else None},
                   "not_the_shipped_count": D != "D0"}
    return defs


def named_checks(E, rows, cuts_by_cell) -> dict:
    VS = E.VS
    out = {}
    for sym in NAMED:
        rs = [r for r in rows if r["symbol"] == sym and r.get("m")]
        if not rs:
            out[sym] = "not in the record"
            continue
        lst = []
        for r in sorted(rs, key=lambda x: (x["date"], x["id"])):
            cell = VS.cell_keys(r)[0]
            cut = ((cuts_by_cell.get(cell) or {}).get("v60") or {}).get("h1_q20")
            v = VS._mv(r, "v60")
            lst.append({"id": r["id"], "cell": cell, "unit": r.get("unit"), "v60": v, "cut": cut,
                        "kept": (None if v is None or cut is None else v >= cut), "R_net": r.get("R_net"),
                        "win15": r.get("win15"), "run_pct": r.get("run_pct")})
        out[sym] = lst
    return out


def analyze(E, coh, fe, outc, blocks_dir: Path, freeze_sha: str, *, draws, sets, check_clock=True) -> dict:
    """Every block, checkpointed per (cell, measure) under blocks_dir; a resume loads what is on disk."""
    rows = merged_rows(E, coh, fe, outc)
    cells = all_cells(E, rows)
    blocks_dir.mkdir(parents=True, exist_ok=True)
    qa = {}
    for cell in cells:
        cuts_all = fe["precount"][cell]["cuts"]
        measures = {}
        for m in MEASURES:
            p = blocks_dir / f"{cell.replace('|', '_')}__{m}.json"
            if p.exists():
                got = _read_json(p)
                if got.get("freeze_sha") != freeze_sha:
                    raise Exit(EXIT_INPUT, f"checkpoint {p.name} carries another freeze_sha")
                measures[m] = got["block"]
                continue
            if check_clock and not _clock_ok():
                raise Exit(EXIT_CLOCK, "the clock entered the refused window between blocks")
            blk = measure_block(E, rows, cell, m, cuts_all[m], (outc.get("defer") or {}).get(cell) or {},
                                draws=draws, sets=sets)
            _write_atomic(p, _dump({"freeze_sha": freeze_sha, "block": blk}))
            measures[m] = _read_json(p)["block"]
        p = blocks_dir / f"{cell.replace('|', '_')}__CELL.json"
        if p.exists():
            got = _read_json(p)
            if got.get("freeze_sha") != freeze_sha:
                raise Exit(EXIT_INPUT, f"checkpoint {p.name} carries another freeze_sha")
            qa[cell] = got["block"]
            continue
        if check_clock and not _clock_ok():
            raise Exit(EXIT_CLOCK, "the clock entered the refused window between blocks")
        cb = cell_block(E, rows, cell, measures, cuts_all, outc.get("matched") or [], draws=draws, sets=sets)
        _write_atomic(p, _dump({"freeze_sha": freeze_sha, "block": cb}))
        qa[cell] = _read_json(p)["block"]
    p = blocks_dir / "qb.json"
    if p.exists():
        got = _read_json(p)
        if got.get("freeze_sha") != freeze_sha:
            raise Exit(EXIT_INPUT, "checkpoint qb.json carries another freeze_sha")
        qbd = got["block"]
    else:
        if check_clock and not _clock_ok():
            raise Exit(EXIT_CLOCK, "the clock entered the refused window between blocks")
        qbd = qb_results(E, rows, outc, draws=draws, sets=sets)
        _write_atomic(p, _dump({"freeze_sha": freeze_sha, "block": qbd}))
        qbd = _read_json(p)["block"]
    return {"qa": qa, "qb_defs": qbd, "rows": rows}


def _tree(d: Path) -> dict:
    return {p.name: _read_json(p) for p in sorted(d.glob("*.json"))}


def count_words(obj) -> int:
    if isinstance(obj, dict):
        return sum((1 if k == "word" else 0) + count_words(v) for k, v in obj.items())
    if isinstance(obj, list):
        return sum(count_words(v) for v in obj)
    return 0


def cohort_block(E, rows) -> dict:
    VS = E.VS
    out = {}
    for cell in sorted({c for r in rows for c in VS.cell_keys(r)}):
        rs = [r for r in rows if cell in VS.cell_keys(r)]
        us = [r for r in rs if r.get("unit")]
        h1, h2 = VS.halves(us, OOS_FROM)
        ex = {}
        for r in rs:
            if not r.get("unit"):
                ex[r.get("excluded") or "?"] = ex.get(r.get("excluded") or "?", 0) + 1
        out[cell] = {"n_rows": len(rs), "n_units": len(us), "n_symbols": len({r["symbol"] for r in us}),
                     "n_dates": len({r["date"] for r in us}),
                     "h1": {"n_units": len(h1), "n_dates": len({r["date"] for r in h1})},
                     "h2": {"n_units": len(h2), "n_dates": len({r["date"] for r in h2})},
                     "strata": {s: sum(1 for r in us if r.get("stratum") == s) for s in VS.CLOCK_STRATA},
                     "by_entry": {"filled": sum(1 for r in us if r.get("filled")),
                                  "not_filled": sum(1 for r in us if not r.get("filled"))},
                     "excluded": ex}
    return out


def parity_block(E, fe, outc, rows) -> dict:
    p = dict(fe.get("parity") or {})
    rg = [(i, o) for i, o in outc["rows"].items() if o.get("regrade_equal") is not None]
    w3 = [(i, o) for i, o in outc["rows"].items() if o.get("win30_equal") is not None]
    p["regrade"] = {"n": len(rg), "equal": sum(1 for _i, o in rg if o["regrade_equal"]),
                    "mismatch_ids": sorted(i for i, o in rg if not o["regrade_equal"]),
                    "units_excluded": sum(1 for r in rows if r.get("excluded") == "regrade_mismatch")}
    p["win15"] = {"n": len(w3), "equal": sum(1 for _i, o in w3 if o["win30_equal"]),
                  "mismatch_ids": sorted(i for i, o in w3 if not o["win30_equal"])}
    eq = fe["qb"]["equality"]
    p["run_base"] = {"n_stamped": eq["n_stamped"], "n_equal": eq["n_equal"], "mismatch": eq["mismatch"]}
    p["struct"] = {"built": False, "n": 0, "parity": None}
    return p


def build_artefact(E, coh, fe, outc, res, *, freeze_sha, rerun_equal, lock) -> dict:
    qa = res["qa"]
    qb = {"precount": fe["qb"]["precount"], "equality": fe["qb"]["equality"], "defs": res["qb_defs"],
          "primary": {"def": "D0", "read": "card", "word": "TOO_SMALL", "declared": True,
                      "sentence": qb_sentence(fe)}}
    art = {"study": STUDY, "script": SCRIPT, "made_at": now_utc().isoformat(),
           "image_id": os.environ.get("VOLBASE_IMAGE_ID"),
           "engine_lock": {"equal": lock.get("equal"), "files": lock.get("n_files")},
           "freeze": {"sha256_of_file": freeze_sha, "n_files": len(HASHED_SCRIPTS) + len(HASHED_OUT)},
           "rerun_equal": rerun_equal, "words_n": None,
           "span": {"first": FIRST_SESSION, "last": LAST_SESSION, "oos_from": OOS_FROM}, "typed": typed(),
           "constants": imported_constants(E), "attempted_writes": fe.get("attempted_writes") or [],
           "fetch": (_read_json(Path(res["out"]) / "data.done").get("fetch") if (Path(res["out"]) / "data.done").exists()
                     else None),
           "cohort": cohort_block(E, res["rows"]), "parity": parity_block(E, fe, outc, res["rows"]),
           "named_checks": named_checks(E, res["rows"], {c: fe["precount"][c]["cuts"] for c in fe["precount"]}),
           "qa": qa, "qb": qb, "limits": limits(E, fe), "his_call": HIS_CALL}
    art["words_n"] = count_words(art)
    return art


def limits(E, fe) -> list:
    """LIMITS with every number read from features.json and the imported constants (2026-12-09 audit, finding 6)."""
    ut = (fe.get("unit_table") or {}).get(DECLARED_CELL) or {}
    fl = (((fe.get("precount") or {}).get(DECLARED_CELL) or {}).get("measures") or {}).get(PRIMARY[0]) or {}
    rm = ((fl.get("floors") or {}).get(PRIMARY[1]) or {}).get("n_removed")
    s = fe["qb"]["precount"]["snapshots"]
    third = sum(v for k, v in (s.get("broke_by_ordinal") or {}).items() if int(k) >= 3)
    bps, slip = E.GC.DIVERGENCE_COST_BPS, E.GC.DIVERGENCE_SLIP_USD
    return [f"Q-A on A+ is declared TOO_SMALL before any outcome ({ut.get('n_units')} RTH rings; the H1 bottom-fifth "
            f"{PRIMARY[0]} cut removes {rm} < EX.MIN_BUCKET_N {E.EX.MIN_BUCKET_N}).",
            f"Q-B is declared TOO_SMALL before any outcome ({third} third bases broke in {s.get('sessions')} sessions "
            f"under the 11-15 definition).",
            f"The cost line is a typed estimate ({bps * 100:g}% [GC.DIVERGENCE_COST_BPS {bps}] + ${slip:g} a share "
            f"[GC.DIVERGENCE_SLIP_USD] each side)."] + list(LIMITS)


def qb_sentence(fe) -> str:
    s = fe["qb"]["precount"]["snapshots"]
    third = sum(v for k, v in s["broke_by_ordinal"].items() if int(k) >= 3)
    st = fe["qb"]["precount"]["stamped_aplus"]["by_card"]
    on3 = sum(v for k, v in st.items() if int(k) >= 3)
    return (f"Under your 11-15 definition a 3rd base broke {third} times in {s['sessions']} sessions "
            f"({s['name_days']} name-days); {on3} of the {sum(st.values())} stamped A+ rang on one — too few to measure.")


def render_report(art: dict) -> str:
    L_ = [f"# {art['study']} — results", "", "Research only. Not advice. Paper only.", ""]
    L_.append(f"- {art['qb']['primary']['sentence']}")
    for cell in (DECLARED_CELL, VERDICT_CELL):
        c = art["qa"].get(cell) or {}
        p = c.get("primary")
        if not p:
            L_.append(f"- {cell}: no units in this run.")
            continue
        L_.append(f"- {p['sentence']}")
        if cell == VERDICT_CELL:
            g1 = p.get("price_ge1") or {}
            L_.append(f"- Trigger ≥ $1 only: kept {g1.get('n_kept')} / removed {g1.get('n_removed')} alerts; "
                      f"gap after costs {_f((g1.get('gap_net') or {}).get('gap'))}R "
                      f"(both sides measurable: {g1.get('both_sides')}).")
            L_.append(f"- Pays after costs (kept trades' date interval above 0): {p.get('pays')}.")
        sg = (c.get("twins") or {}).get("stored_grade") or {}
        if sg:
            k_, r_ = sg.get("kept") or {}, sg.get("removed") or {}
            L_.append(f"- Regrade ≠ the stored grade on {sg.get('n_regrade_mismatch')} units of {cell}: out of every "
                      f"rate. Stored-grade twin (entry / outcome only): kept {k_.get('n_filled')} filled, stop-out "
                      f"{_f(k_.get('stop_rate'))}; removed {r_.get('n_filled')} filled, stop-out "
                      f"{_f(r_.get('stop_rate'))}.")
    L_ += ["", "## Base (every unit, per trade taken; if you risk $100 a trade, R × $100)", "",
           "| cell | alerts | trades | stop-out | win15 | R gross | R net |", "|---|---|---|---|---|---|---|"]
    for cell, c in sorted(art["qa"].items()):
        b = c["base"]
        L_.append(f"| {cell} | {b['n_alerts']} | {b['n_trades']} | {_f(b['stop_rate'])} | {_f(b['win15_rate'])} | "
                  f"{_f(b['R_gross']['mean'])} | {_f(b['R_net']['mean'])} |")
    for cell in (VERDICT_CELL, DECLARED_CELL):
        c = art["qa"].get(cell)
        if not c:
            continue
        fl = c["measures"]["v60"]["floors"]
        L_ += ["", f"## {cell} — v60 floors", "",
               "| floor | cut | removed | kept | trades removed / kept | stop-outs removed | gap net | interval |"
               " both sides |", "|---|---|---|---|---|---|---|---|---|"]
        for fk, f in fl.items():
            b = f.get("pooled") or f.get("h2") or {}
            g = b.get("gap_net")
            gv = g.get("gap") if isinstance(g, dict) else g
            ci = g.get("ci_date") if isinstance(g, dict) else None
            L_.append(f"| {fk}{' (H2 only)' if not f.get('pooled') else ''} | {_f(f['cut']) if not isinstance(f['cut'], dict) else 'per clock'} | "
                      f"{b.get('n_removed')} | {b.get('n_kept')} | {b.get('n_trades_removed')} / "
                      f"{b.get('n_trades_kept')} | {b.get('stops_removed_n', '—')} | {_f(gv)} | {ci} | "
                      f"{b.get('both_sides', '—')} |")
            if f.get("pooled") and (f["pooled"].get("random_removal") or {}).get("free_units", 0) < \
                    0.5 * (f["pooled"].get("n_alerts_all") or 0):
                L_.append(f"|  ↳ the matched placebo has little power here (free units "
                          f"{f['pooled']['random_removal']['free_units']}) | | | | | | | | |")
            d = f.get("defer")
            if d:
                L_.append(f"|  ↳ defer: of {d['n_removed']} removed, {d['n_defer']} would have rung later "
                          f"(median wait {_f(d['wait_min']['median'])} min, "
                          f"{_f(d['px_vs_trigger_pct_median'])}% vs the trigger); {d['n_never']} never — NOT graded | "
                          f"| | | | | | | |")
    L_ += ["", "## Limits", ""] + [f"- {x}" for x in art["limits"]] + ["", "## His call", ""] + \
        [f"- {x}" for x in art["his_call"]]
    return "\n".join(L_) + "\n"


def _f(x) -> str:
    if x is None:
        return "—"
    try:
        return f"{float(x):.3g}"
    except (TypeError, ValueError):
        return str(x)


def stage_results(args, E=None, *, draws=None, sets=None) -> int:
    out = Path(args.out)
    if args.workers != 1:
        return EXIT_INPUT
    if not _clock_ok():
        _log("REFUSED: inside the 09:00–16:30 ET window")
        return EXIT_CLOCK
    _one_thread()
    try:
        freeze_sha = check_freeze(out)
    except Exit as e:
        _log(f"REFUSED: {e.why}")
        return e.code
    from scripts import resiliency_study as RS
    RS.block_writes()
    E = E or _engines()
    lock = _read_json(out / "lock.json") if (out / "lock.json").exists() else {"equal": False}
    now_lock = engine_lock()
    if not lock.get("equal") or not now_lock["equal"]:
        _log("REFUSED: the engine lock is not equal")
        return EXIT_INPUT
    draws = draws or E.S.BOOT_DRAWS
    sets = sets or E.LAB.PLACEBO_SETS
    coh, fe = _read_json(out / "cohort.json"), _read_json(out / "features.json")
    op = out / "outcomes.json"
    if op.exists():
        outc = _read_json(op)
        if outc.get("freeze_sha") != freeze_sha:
            _log("REFUSED: outcomes.json carries another freeze_sha")
            return EXIT_INPUT
    else:
        outc = compute_outcomes(E, out, coh, fe, freeze_sha)
        _write_atomic(op, _dump(outc))
        outc = _read_json(op)
    try:
        res1 = analyze(E, coh, fe, outc, out / "blocks" / "pass1", freeze_sha, draws=draws, sets=sets)
        res2 = analyze(E, coh, fe, outc, out / "blocks" / "pass2", freeze_sha, draws=draws, sets=sets)
    except Exit as e:
        _log(f"stopped: {e.why}")
        return e.code
    rerun_equal = _tree(out / "blocks" / "pass1") == _tree(out / "blocks" / "pass2")
    res1["out"] = str(out)
    art = build_artefact(E, coh, fe, outc, res1, freeze_sha=freeze_sha, rerun_equal=rerun_equal, lock=now_lock)
    _write_atomic(out / ARTEFACT, json.dumps(_jsonable(art), sort_keys=True, ensure_ascii=False, indent=1))
    _write_atomic(out / "report.md", render_report(art))
    bad = [a for a in RS.ATTEMPTED if not a.endswith(".create_index")]
    ok = rerun_equal and not bad
    _write_atomic(out / "results.done", _dump({"ok": ok, "rerun_equal": rerun_equal, "words_n": art["words_n"],
                                               "at": now_utc().isoformat()}))
    return EXIT_OK if ok else EXIT_RED


# ── main ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def parse_args(argv):
    ap = argparse.ArgumentParser(description="A+ / 🧠 volume floor + 3-base caution study (read-only).")
    ap.add_argument("stage", choices=["data", "features", "freeze", "results", "const"])
    ap.add_argument("name", nargs="?", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--stride", type=int, default=1)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--design", default=None)
    ap.add_argument("--prereg", default=None)
    return ap.parse_args(argv)


def main(argv=None) -> int:
    a = parse_args(sys.argv[1:] if argv is None else argv)
    if a.stage == "const":
        if a.name in typed():
            print(json.dumps(typed()[a.name]))
            return EXIT_OK
        E = _engines()
        c = imported_constants(E)
        if a.name not in c:
            return EXIT_INPUT
        print(json.dumps(_jsonable(c[a.name])))
        return EXIT_OK
    if not a.out:
        return EXIT_INPUT
    if a.stage != "data" and a.workers != 1:
        return EXIT_INPUT
    if a.stage in ("freeze", "results") and (a.stride != 1 or a.offset != 0):
        return EXIT_INPUT
    if a.stage == "freeze":
        return stage_freeze(a)
    if a.workers < 1:
        return EXIT_INPUT
    try:
        if a.stage == "data":
            return stage_data(a)
        if a.stage == "features":
            return stage_features(a)
        return stage_results(a)
    except Exit as e:
        _log(f"exit {e.code}: {e.why}")
        return e.code


if __name__ == "__main__":
    sys.exit(main())
