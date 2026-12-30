"""How late the 🥇 opening-range A+ was seen, and how many names and potentials a session brings. READ ONLY.

The re-runnable measurement behind `docs/luk/orh_watch_aplus_alerts_2026_12_30.md`. Mongo finds on luk_alerts, luk_passes,
luk_daily, luk_reads, gajjala_reads and gajjala_potentials; no write, no provider request, no send.

RUN (inside the api container, outside 09:30-16:00 ET):
  docker exec -i -w /app cheetah-market-app-api-1 python - < backend/scripts/setup_watch_latency_probe.py

Tables
  1  the candle's close -> the claim written, by candle, for the shadow records (his switch-off of 2026-11-25 onward)
  2  what each age limit would let through, over every claimed row since 2026-11-02. "price ok" = the price the pass stored is
     above the trigger and the engine's own chase() does not refuse it against the low of day (the stored stop: every
     opening-range row on file has the low of day as its stop; any other row is not judged and counted apart)
  3  new names, potentials and forming reads per session
  4  shadow A+ with no daily bars; shadow A+ seen before 09:45 on a name Gajjala's board also held that day

LIMITS. "Screened" is a proxy: a luk_daily doc on file by that pass. The engine's reads are kept 14 days or less, so tables 3 and
4 reach back only as far as those rows. Not a study: a timing and counts, no edge is claimed and no placebo applies.
"""
from __future__ import annotations

import math
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Callable, Iterable, Optional
from zoneinfo import ZoneInfo

if "__file__" in globals():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ET = ZoneInfo("America/New_York")
ORH = "opening_range_high"
SHADOW_FROM = "2026-11-25"
VOLUME_FROM = "2026-12-22"
NO_DAILY_FROM = "2026-12-16"
LIMITS = (90, 120, 180, 330)
OPEN, CLOSE = "09:30", "16:00"
FIRST_15_END = "09:45"
FRAMES = ("1m", "5m")


# ── pure ───────────────────────────────────────────────────────────────────────────────────────────────────────
def instant(x) -> Optional[datetime]:
    """An ISO string or a datetime as an aware UTC datetime (naive = UTC, as Mongo returns it); None when unreadable."""
    if isinstance(x, str):
        try:
            x = datetime.fromisoformat(x)
        except ValueError:
            return None
    if not isinstance(x, datetime):
        return None
    return (x if x.tzinfo else x.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def et_hhmm(x) -> Optional[str]:
    t = instant(x)
    return t.astimezone(ET).strftime("%H:%M") if t else None


def candle_close(label) -> Optional[datetime]:
    """The engine labels a candle by its CLOSE, "YYYY-MM-DD HH:MM" ET."""
    try:
        return datetime.strptime(str(label), "%Y-%m-%d %H:%M").replace(tzinfo=ET).astimezone(timezone.utc)
    except ValueError:
        return None


def lag_sec(row: dict) -> Optional[float]:
    """Seconds from the break candle's close to the claim written; None when either is unreadable."""
    end, seen = candle_close(row.get("entry_bar_t")), instant(row.get("claimed_at"))
    return (seen - end).total_seconds() if end and seen else None


def claimed(rows: Iterable[dict]) -> list:
    """The rows that hold a claim: a refusal row ("…#late") has none and was never a ring."""
    return [r for r in rows if "#" not in str(r.get("_id")) and lag_sec(r) is not None]


def pctl(values: list, q: float) -> Optional[float]:
    """Nearest rank."""
    v = sorted(values)
    return v[max(0, math.ceil(q * len(v)) - 1)] if v else None


def price_ok(row: dict, chase: Callable) -> Optional[bool]:
    """Above the trigger and not past the engine's no-chase line; None when the row cannot be judged."""
    px, trigger, stop = row.get("price"), row.get("trigger"), row.get("stop")
    if row.get("stop_src") != "lod" or not all(isinstance(v, (int, float)) and v > 0 for v in (px, trigger, stop)):
        return None
    return px > trigger and not chase(px, stop)


def latency_table(rows: list) -> list:
    out = []
    for frame in FRAMES:
        lags = [lag_sec(r) for r in rows if r.get("frame") == frame]
        if lags:
            out.append({"frame": frame, "n": len(lags), "median": round(median(lags)), "p90": round(pctl(lags, 0.9)), "max": round(max(lags))})
        else:
            out.append({"frame": frame, "n": 0, "median": None, "p90": None, "max": None})
    return out


def limit_table(rows: list, chase: Callable, n_sessions: int, limits=LIMITS) -> list:
    out = []
    for limit in limits:
        inside = [r for r in rows if 0 <= lag_sec(r) <= limit]
        by = Counter(r.get("frame") for r in inside)
        judged = [price_ok(r, chase) for r in inside]
        ok = sum(1 for v in judged if v)
        out.append({"limit": limit, "rows": len(inside), "1m": by["1m"], "5m": by["5m"], "price_ok": ok,
                    "not_judged": sum(1 for v in judged if v is None), "per_session": round(ok / n_sessions, 1) if n_sessions else None})
    return out


def new_names(passes: list, daily_at: dict) -> dict:
    """{"pre"|"rth": {"screened", "not_screened"}} for ONE session. The first non-empty list is the starting list, never "new".
    A name counts once: as screened at the first pass that lists it with its daily facts on file, else (never screened while
    listed) at the pass that first listed it. `daily_at` = {SYM: when its daily facts were stored}."""
    out = {p: {"screened": 0, "not_screened": 0} for p in ("pre", "rth")}
    start: Optional[set] = None
    waiting: dict = {}
    done: set = set()
    for p in sorted(passes, key=lambda d: instant(d["at"])):
        names = {str(s).upper() for s in (p.get("symbols") or [])}
        if not names:
            continue
        if start is None:
            start = names
            continue
        at = instant(p["at"])
        phase = "pre" if et_hhmm(at) < OPEN else "rth"
        for s in names - start - done:
            stored = instant(daily_at.get(s))
            if stored and stored <= at:
                out[phase]["screened"] += 1
                done.add(s)
                waiting.pop(s, None)
            else:
                waiting.setdefault(s, phase)
    for phase in waiting.values():
        out[phase]["not_screened"] += 1
    return out


def first_kinds(pot: dict) -> dict:
    """{"building": "HH:MM", "armed": "HH:MM"}: the first time each kind is on a Gajjala potential's path."""
    out: dict = {}
    for step in pot.get("state_path") or []:
        k, t = step.get("kind"), step.get("at_et")
        if k in ("building", "armed") and t:
            out.setdefault(k, t)
    return out


def no_daily(rows: list, facts: dict) -> dict:
    """`facts` = {(date, SYM): the read's stored facts}. A row with no read on file is counted apart, never as "no daily bars"."""
    have = [r for r in rows if (r.get("date"), r.get("symbol")) in facts]
    bare = [r for r in have if not daily_facts(facts[(r["date"], r["symbol"])])]
    return {"n": len(rows), "no_read": len(rows) - len(have), "no_daily": bare}


def daily_facts(f) -> bool:
    return isinstance(f, dict) and bool(f) and set(f) != {"pending"}


def both_boards(rows: list, gajjala: set) -> list:
    """Rows claimed before 09:45 ET on a (date, SYM) Gajjala's board also held."""
    return [r for r in rows if et_hhmm(r.get("claimed_at")) < FIRST_15_END and (r.get("date"), r.get("symbol")) in gajjala]


def span(values: list) -> str:
    return f"{min(values)}-{max(values)}" if values else "none"


# ── the read ───────────────────────────────────────────────────────────────────────────────────────────────────
def main() -> int:
    from chart_maps.gajjala import store as GS
    from chart_maps.luk import detectors as DT

    def find(name: str, query: dict, fields: dict) -> list:
        c = GS._coll(name)
        if c is None:
            raise SystemExit(f"VOID: {name} could not be opened")
        return list(c.find(query, fields))

    alerts = find("luk_alerts", {"setup": ORH}, {"would_push": 0, "result": 0})
    ring = claimed(alerts)
    shadow = [r for r in ring if r.get("state") == "shadow"]
    print(f"stored opening-range rows {len(alerts)}, {len({r['date'] for r in alerts})} sessions, "
          f"{min(r['date'] for r in alerts)}..{max(r['date'] for r in alerts)}; claimed {len(ring)}")

    print(f"\n1  candle close -> claim written, shadow records since {SHADOW_FROM}")
    for t in latency_table([r for r in shadow if r["date"] >= SHADOW_FROM]):
        print(f"   {t['frame']}: n {t['n']}, median {t['median']} s, p90 {t['p90']} s, max {t['max']} s")

    print("\n2  what an age limit would let through")
    for t in limit_table(ring, DT.chase, len({r['date'] for r in alerts})):
        print(f"   {t['limit']} s: rows {t['rows']} (1m {t['1m']} / 5m {t['5m']}), price ok {t['price_ok']}, "
              f"{t['per_session']} a session, not judged {t['not_judged']}")

    since = {"$gte": VOLUME_FROM}
    passes = defaultdict(list)
    for p in find("luk_passes", {"at": {"$gte": datetime.fromisoformat(VOLUME_FROM)}},
                  {"at": 1, "on_demand": 1, "shortlist.symbols": 1, "states.forming": 1}):
        if str(p["_id"]).startswith("latest") or p.get("on_demand"):
            continue
        passes[str(p["_id"])[:10]].append({"at": p["at"], "symbols": (p.get("shortlist") or {}).get("symbols"),
                                           "forming": (p.get("states") or {}).get("forming")})
    daily = defaultdict(dict)
    for d in find("luk_daily", {"date": since}, {"date": 1, "symbol": 1, "at": 1}):
        daily[d["date"]][d["symbol"]] = d["at"]
    print(f"\n3  per session since {VOLUME_FROM}")
    joined_luk = {day: new_names(ps, daily[day]) for day, ps in sorted(passes.items())}
    for day, n in joined_luk.items():
        print(f"   {day}: new on Luk's list, before the open {n['pre']}, regular hours {n['rth']}")
    forming = [p["forming"] for ps in passes.values() for p in ps
               if isinstance(p["forming"], int) and OPEN <= et_hhmm(p["at"]) <= CLOSE]
    if forming:
        print(f"   Luk forming, any setup, per regular-hours pass: median {median(forming):g}, max {max(forming)}")
    board = find("gajjala_reads", {"date": {"$gte": NO_DAILY_FROM}}, {"date": 1, "symbol": 1, "listed.since": 1})
    joined = Counter(d["date"] for d in board if d["date"] >= VOLUME_FROM and (d.get("listed") or {}).get("since") == d["date"])
    print(f"   new on Gajjala's board: {dict(sorted(joined.items()))}")
    kinds: dict = {"building": Counter(), "armed": Counter()}
    early: Counter = Counter()
    pots = find("gajjala_potentials", {"date": since}, {"date": 1, "state_path": 1})
    for p in pots:
        for k, t in first_kinds(p).items():
            kinds[k][p["date"]] += 1
            early[p["date"]] += OPEN <= t < FIRST_15_END
    for k, c in kinds.items():
        print(f"   Gajjala first {k}: {dict(sorted(c.items()))}")
    print(f"   of them first seen 09:30-09:44: {span([early[d] for d in {p['date'] for p in pots}])}")

    recent = [r for r in shadow if r["date"] >= NO_DAILY_FROM]
    facts = {(d["date"], d["symbol"]): d.get("facts") for d in
             find("luk_reads", {"date": {"$gte": NO_DAILY_FROM}}, {"date": 1, "symbol": 1, "facts": 1})}
    nd = no_daily(recent, facts)
    print(f"\n4  shadow opening-range A+ since {NO_DAILY_FROM}: {nd['n']}, {len({r['date'] for r in recent})} sessions")
    print(f"   no daily bars {len(nd['no_daily'])}, no read on file {nd['no_read']}; price ok {sum(1 for r in recent if price_ok(r, DT.chase))}, "
          f"both {sum(1 for r in nd['no_daily'] if price_ok(r, DT.chase))}")
    both = both_boards(recent, {(d["date"], d["symbol"]) for d in board})
    print(f"   seen before {FIRST_15_END} on a name also on Gajjala's board {len(both)}, price ok {sum(1 for r in both if price_ok(r, DT.chase))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
