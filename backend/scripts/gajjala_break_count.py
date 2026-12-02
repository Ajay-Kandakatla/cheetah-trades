"""🕯 Body-close vs wick — a COUNT of where the A+ would have rung, both rules, on past sessions (2026-12-01, spec
body-close rev 2 §3.7 / §5.3, WP-F; critic C4).

Ajay 2026-12-01, verbatim: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".

COUNTS ONLY — never an edge, a rate, an R or a verdict. The probe of record (spec §1.10) walked only the names that RANG
and cannot see the rings the body-close rule ADDS (a wick bar becomes a pullback / base bar and the setup can ring later
on a new trigger). This tool reads every name the pass read that day under BOTH rules and counts, per setup:

  * same_bar  — both rules ring the A+ on the same entry bar;
  * later_bar — both ring, the body-close rule on a LATER bar (a wick bar was not the break);
  * removed   — the wick rule rings, the body-close rule never does that day;
  * added     — the body-close rule rings, the wick rule never does that day;
  * other     — both ring and the body-close bar is not the same or a later bar (an earlier bar / another frame).

HOW. For each session asked and each name the pass read that day (`store.scan_docs([day])`):
  * bars from the intraday CACHE only: `audited_exits.is_warm(sym, day)` for the day AND its prior market day, then
    `audited_exits.load_day_df`; a cold name is counted `skipped_cold` and NEVER fetched;
  * at every 🚩 pass clock (`gajjala_si_ssr_replay.pass_clocks`) the frames are built ONCE (`bars.build_frames`) from the
    minutes printed before the clock, then `detectors.read_all` runs twice — inside `BR.using(BR.WICK)` and
    `BR.using(BR.BODY)`;
  * per rule and setup, the FIRST read with state "aplus" whose entry bar passes `alerts.window_reason` (the claim's
    once per name and setup a day) is that rule's ring; `classify(wick, body)` names the pair.

APPROXIMATIONS (said in the output too — never quote this as measured):
  * float = the cached float read (no Yahoo, no Massive, no fetch) — 🎾 K8 may differ from the pass;
  * K11 = the minute-volume sum through the pass clock, not the snapshot the pass read;
  * the 🧠 one-ring-per-name rule, the freshness gate and the halts are not modelled;
  * names = the session's stored qualifier docs (the pass's list), held docs excluded.

REFUSED 09:30–16:00 ET on a weekday (`gajjala_study.refused_window`). Read-only: Mongo / cache reads, no write, no send.
`GC.BREAK_ON` is restored on every exit path (`BR.using` + a `finally`).

RUN (the main session, a throwaway container on the branch, outside RTH; one container at a time):
  docker exec -i -w /app <throwaway container> python -m scripts.gajjala_break_count \\
      --from 2026-10-19 --to <last session> --out /tmp/break_count.json
  smoke: add --limit 5
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Iterable, Optional
from zoneinfo import ZoneInfo

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import detectors as D

log = logging.getLogger("scripts.gajjala_break_count")

ET = ZoneInfo("America/New_York")
UTC = timezone.utc
CLASSES = ("same_bar", "later_bar", "removed", "added", "other")
MODES = (BR.WICK, BR.BODY)
TOTAL = "all"
NOTE = "COUNTS ONLY — not an edge, not a win share, not a verdict; the body-close rule ships UNMEASURED."
APPROXIMATIONS = (
    "float = the cached float read only (no Yahoo, no Massive, no fetch) — the 🎾 K8 float gate may differ from the pass",
    "K11 = the minute-volume sum through the pass clock, not the snapshot the pass read",
    "the 🧠 one-ring-per-name rule, the freshness gate and the halts are not modelled",
    "names = the session's stored qualifier docs (store.scan_docs, held docs excluded)",
    "bars = the intraday cache only; a name without both days cached is counted skipped_cold, never fetched",
)


# ── pure ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def classify(wick: Optional[dict], body: Optional[dict]) -> Optional[str]:
    """The pair of first A+ rings of one name / setup / session → one of CLASSES; None when neither rule rang."""
    if wick is None and body is None:
        return None
    if body is None:
        return CLASSES[2]
    if wick is None:
        return CLASSES[3]
    wt, bt = wick.get("entry_bar_t"), body.get("entry_bar_t")
    if not isinstance(wt, str) or not isinstance(bt, str) or wick.get("frame") != body.get("frame"):
        return CLASSES[4]
    if bt == wt:
        return CLASSES[0]
    if bt > wt:
        return CLASSES[1]
    return CLASSES[4]


def _hit(r: dict, at: str) -> dict:
    return {"entry_bar_t": r.get("entry_bar_t"), "frame": r.get("frame"), "trigger": r.get("trigger"),
            "stop": r.get("stop"), "pass_t": at}


def first_hits(passes: Iterable, day) -> dict:
    """{mode: {setup: hit}} — `passes` yields (pass label, frames {tf: Frame}, ctx) in time order; each pass is read
    under BOTH rules (`BR.using`, restored on every exit); a rule's hit for a setup is its FIRST "aplus" read whose
    entry bar passes `alerts.window_reason`."""
    out: dict = {m: {} for m in MODES}
    for at, frames, ctx in passes:
        for m in MODES:
            with BR.using(m):
                reads = D.read_all(frames, ctx)
            got = out[m]
            for setup, r in (reads or {}).items():
                if setup in got or not isinstance(r, dict) or r.get("state") != "aplus":
                    continue
                if AL.window_reason(r.get("entry_bar_t"), day, r.get("frame") or GC.RUN_BASE_FRAME) is not None:
                    continue
                got[setup] = _hit(r, at)
    return out


def _utc_index(df):
    return df.index.tz_localize("UTC") if df.index.tz is None else df.index.tz_convert("UTC")


def _frames_key(frames: dict) -> tuple:
    return tuple((tf, len(F.c), F.t[-1] if F.t else None) for tf, F in sorted(frames.items()) if F is not None)


def name_passes(sym: str, day: date, raw_prev, raw_today, float_read, clocks: list) -> Iterable:
    """(pass label, frames, ctx) at every pass clock: the minutes printed BEFORE the clock, the frames built ONCE per
    clock (a clock with no new minute and no new closed bar reads the same and is skipped)."""
    from chart_maps.gajjala import bars as B
    if raw_today is None or len(raw_today) == 0:
        return
    idx = _utc_index(raw_today)
    last = None
    for c in clocks:
        cu = c.astimezone(UTC)
        mask = idx < cu
        n = int(mask.sum())
        if n == 0:
            continue
        cut = raw_today[mask]
        fr = B.build_frames(sym, day, cu, raw_prev, cut)
        if fr is None:
            continue
        frames = fr.detector_frames()
        key = (n, _frames_key(frames))
        if key == last:
            continue
        last = key
        vol = float(cut["volume"].sum()) if "volume" in cut else None
        yield (c.astimezone(ET).strftime("%H:%M"), frames,
               {"symbol": sym, "float_read": float_read, D.K11_CTX_KEY: vol})


def _blank_counts() -> dict:
    return {s: {k: 0 for k in CLASSES} for s in tuple(GC.SETUPS) + (TOTAL,)}


# ── dependencies (real by default; the tests replace them) ────────────────────────────────────────────────────────
def _default_deps() -> dict:
    from catalysts.medical.reaction import is_market_day, prev_market_day
    from chart_maps.gajjala import audited_exits as AX
    from chart_maps.gajjala import store as ST
    from scripts import gajjala_si_ssr_replay as RP

    def load(sym, d):
        df, _failed = AX.load_day_df(sym, d)
        return df

    def floats(names, d):
        from chart_maps.gajjala import context as CX
        from chart_maps.gajjala import run as RUN
        now = datetime.combine(d, datetime.min.time(), ET) + timedelta(days=1)
        return CX.floats_for(names, now=now, status_lookup=RUN._dry_status_lookup, massive_lookup=lambda s: None,
                             store=None, session=d, refine=False)

    return {"store": ST.default(), "is_warm": AX.is_warm, "load_day": load, "floats": floats,
            "clocks": RP.pass_clocks, "is_market_day": is_market_day, "prev_market_day": prev_market_day}


# ── the run ───────────────────────────────────────────────────────────────────────────────────────────────────────
def sessions_between(start: date, end: date, is_market_day: Callable) -> list:
    out, d = [], start
    while d <= end:
        if is_market_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def run(start: date, end: date, *, limit: Optional[int] = None, deps: Optional[dict] = None) -> dict:
    """The count over every market day in [start, end]. Never raises for one name (counted `faulted`); `GC.BREAK_ON`
    is the same after it as before it, also when it raises."""
    prior = GC.BREAK_ON
    try:
        return _run(start, end, limit=limit, deps=deps if deps is not None else _default_deps())
    finally:
        GC.BREAK_ON = prior


def _run(start: date, end: date, *, limit: Optional[int], deps: dict) -> dict:
    counts = _blank_counts()
    rings = {m: {s: 0 for s in GC.SETUPS} for m in MODES}
    tally: Counter = Counter()
    rows: list = []
    days = sessions_between(start, end, deps["is_market_day"])
    for d in days:
        names = list(dict.fromkeys(str(x.get("symbol") or "").upper() for x in deps["store"].scan_docs([d])
                                   if x.get("symbol")))
        if limit:
            names = names[:limit]
        prev = deps["prev_market_day"](d)
        warm = []
        for sym in names:
            if deps["is_warm"](sym, d) and deps["is_warm"](sym, prev):
                warm.append(sym)
            else:
                tally["skipped_cold"] += 1
        floats = deps["floats"](warm, d) if warm else {}
        clocks = deps["clocks"](d)
        for sym in warm:
            try:
                raw_prev, raw_today = deps["load_day"](sym, prev), deps["load_day"](sym, d)
                if raw_today is None or len(raw_today) == 0:
                    tally["no_bars"] += 1
                    continue
                hits = first_hits(name_passes(sym, d, raw_prev, raw_today, (floats or {}).get(sym), clocks), d)
            except Exception as exc:                                # noqa: BLE001 — one name never sinks the run
                log.warning("break count %s %s failed: %s", sym, d, type(exc).__name__)
                tally["faulted"] += 1
                continue
            tally["names_read"] += 1
            for setup in GC.SETUPS:
                w, b = hits[BR.WICK].get(setup), hits[BR.BODY].get(setup)
                for m, h in ((BR.WICK, w), (BR.BODY, b)):
                    rings[m][setup] += h is not None
                cls = classify(w, b)
                if cls is None:
                    continue
                counts[setup][cls] += 1
                counts[TOTAL][cls] += 1
                rows.append({"date": d.isoformat(), "symbol": sym, "setup": setup, "class": cls,
                             BR.WICK: w, BR.BODY: b})
    return {"from": start.isoformat(), "to": end.isoformat(), "sessions": [d.isoformat() for d in days],
            "modes": list(MODES), "live_mode": GC.BREAK_ON, "counts": counts, "rings": rings,
            "names_read": tally["names_read"], "skipped_cold": tally["skipped_cold"], "no_bars": tally["no_bars"],
            "faulted": tally["faulted"], "rows": rows, "approximations": list(APPROXIMATIONS), "note": NOTE}


def render(out: dict) -> str:
    head = "| setup | " + " | ".join(CLASSES) + " |"
    lines = [head, "|" + "---|" * (len(CLASSES) + 1)]
    for s in tuple(GC.SETUPS) + (TOTAL,):
        c = out["counts"][s]
        lines.append(f"| {s} | " + " | ".join(str(c[k]) for k in CLASSES) + " |")
    lines.append(f"sessions {len(out['sessions'])} · names read {out['names_read']} · skipped_cold "
                 f"{out['skipped_cold']} · no_bars {out['no_bars']} · faulted {out['faulted']}")
    lines.append(out["note"])
    return "\n".join(lines)


def main(argv=None, *, now: Optional[datetime] = None, deps: Optional[dict] = None) -> int:
    from scripts import gajjala_study as S
    ap = argparse.ArgumentParser(prog="scripts.gajjala_break_count", description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="start", required=True, type=date.fromisoformat, help="first session, YYYY-MM-DD")
    ap.add_argument("--to", dest="end", required=True, type=date.fromisoformat, help="last session, inclusive")
    ap.add_argument("--out", required=True, help="the JSON file to write")
    ap.add_argument("--limit", type=int, default=None, help="the first N names a session (a smoke run)")
    a = ap.parse_args(argv)
    now_et = (now or datetime.now(ET)).astimezone(ET)
    if S.refused_window(now_et):
        print(f"refused: {now_et:%H:%M} ET is inside the regular session — the count runs after 16:00 ET",
              file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.WARNING)
    out = run(a.start, a.end, limit=a.limit, deps=deps)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, default=str, indent=1, ensure_ascii=False)
    print(render(out))
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
