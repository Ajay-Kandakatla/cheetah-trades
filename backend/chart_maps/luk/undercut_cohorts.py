"""🥇 Luk undercut / reclaim — WHO is watched, and nothing else (2026-12-30, spec luk-undercut §3.1 / §3.3 / §3.5).

Ajay via Dot, 2026-12-30: "add undercut and reclaim alerts on the persistent Luk strong-stock watchlist" and "Also make
Golden Cross existing board (37 fresh crosses through Dec29) available as an additional research/watchlist cohort for
undercut/reclaim monitoring".

Two name sources, tagged and never pooled:
  luk_pass       the names whose bars the Luk pass just loaded. It is NOT the full Hot Sectors / high-beta list he
                 named: no such stored list exists (spec §1.1). The caller hands the pass's own frames only; bars loaded
                 by `extra_frames` never make a name a Luk name.
  golden_cross   the 📈 Golden Cross board: `golden_cross_tab.build` → `rank` → the board's own default liquidity floor.
                 Read again for each session, so a name that stops crossing leaves. No name is ever typed here.

SHIPS WITH luk_pass ONLY (2026-12-30, readiness note B3): LC.LUK_UNDERCUT_COHORTS leaves golden_cross out, so the runner makes
no index-list download. The board's names are stored nowhere (its tab keeps them in the page server's memory), so they cannot
be read here without the build below.

Membership is READ, never changed: this module adds no name to any list, removes none, and touches no limit of one.
It writes nothing; the caller stores the members doc. Building that doc is one read of saved daily bars, no bar or quote
request (the universe loader re-downloads its public index lists when their cache file is old).

`extra_frames` is the only path to a provider request, and it is closed while LC.LUK_UNDERCUT_GOLDEN_BARS_ON is False.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Optional

from chart_maps import board
from chart_maps import golden_cross_tab as GCT
from daytrading.data import ET_RTH_OPEN

from . import bars as LB
from . import constants as LC

LUK_PASS, GOLDEN = "luk_pass", "golden_cross"
UNIVERSE = "full"                               # the board's default universe (`board.golden_cross_tiles`)


# ── the names ──────────────────────────────────────────────────────────────────────────────────────────────────
def cohort(key, *, frames: Optional[dict] = None, members: Optional[dict] = None) -> list:
    """THE one cohort function. `frames` = the Luk pass's own {SYM: Frames}; `members` = a members doc. A source that is
    not there is an empty list; an unknown key raises ValueError."""
    if key == LUK_PASS:
        return list(frames or {})
    if key != GOLDEN:
        raise ValueError(f"unknown cohort: {key!r}")
    return list(dict.fromkeys(m["symbol"] for m in (members or {}).get("members") or []))


def tags(by_key: dict) -> dict:
    """{cohort key: names} → {SYM: [its cohort keys, LC.LUK_UNDERCUT_COHORTS order]}. An unknown key raises."""
    for key in by_key:
        if key not in LC.LUK_UNDERCUT_COHORTS:
            raise ValueError(f"unknown cohort: {key!r}")
    out: dict = {}
    for key in LC.LUK_UNDERCUT_COHORTS:
        for sym in dict.fromkeys(by_key.get(key) or []):
            out.setdefault(sym, []).append(key)
    return out


# ── the Golden Cross board, one doc per session ────────────────────────────────────────────────────────────────
def golden_members(session, *, universe_fn: Optional[Callable] = None, frames_fn: Optional[Callable] = None) -> dict:
    """The members doc of `session` (spec §3.3), board order. Raises when the board's build raises: a failed read is
    never an empty list. A board of nothing but old saved bars is 0 members with `stale_n` = its size, no raise."""
    day = LB._as_date(session)
    built = GCT.build(UNIVERSE, day, universe_fn=universe_fn, frames_fn=frames_fn)
    tier = board.default_min_tier(GCT.TAB_KEY)
    rows = [r for r in GCT.rank(built) if board.passes_liquidity(r.get("adv50"), tier)]
    counts = built["counts"]
    return {"_id": f"members|{GOLDEN}|{day.isoformat()}", "rec": "members", "schema": 1,
            "date": day.isoformat(), "cohort": GOLDEN, "as_of": built["as_of"],
            "built_at": datetime.fromtimestamp(built["built_ts"], tz=timezone.utc),
            "scanned_n": counts["scanned"], "stale_n": counts["stale"], "no_bars_n": counts["no_bars"],
            "short_history_n": counts["short_history"], "fired_n": counts["fired"],
            "floor_usd": board.LIQ_TIERS[tier],
            "members": [{"symbol": r["symbol"], "cross_date": r["cross_date"], "sessions_ago": r["sessions_ago"]}
                        for r in rows]}


def _aware(t: datetime, zone) -> datetime:
    return t if t.tzinfo is not None else t.replace(tzinfo=zone)


def needs_build(doc: Optional[dict], now: datetime) -> bool:
    """True with no doc for the session, or while names had old saved bars (`stale_n` > 0) and the doc is
    GCT.MEMO_TTL_SEC old. A naive `built_at` is UTC (Mongo hands it back so); a naive `now` is the ET wall clock."""
    if not doc:
        return True
    if not doc["stale_n"] > 0:
        return False
    age = _aware(now, LB.ET) - _aware(doc["built_at"], timezone.utc)
    return age.total_seconds() >= GCT.MEMO_TTL_SEC


# ── bars for the names the pass did not load (ships closed) ────────────────────────────────────────────────────
def today_only(load_day: Callable, session) -> Callable:
    """`load_day` for the session day only: any other day is None WITHOUT a call, so a name costs one request."""
    day = LB._as_date(session)

    def load(sym, d, **kw):
        return load_day(sym, d, **kw) if LB._as_date(d) == day else None
    return load


def extra_frames(missing, session, now: datetime, *, load_day: Callable, budget_sec: float) -> tuple:
    """({SYM: Frames}, stats | None) for the names in `missing`: one request a name (1m, 5m and 60m all come from it),
    the session day only. Flag off, before 09:30 ET of the session, or no budget left → ({}, None), `load_day` never
    called."""
    if not LC.LUK_UNDERCUT_GOLDEN_BARS_ON:
        return {}, None
    opens = datetime.combine(LB._as_date(session), ET_RTH_OPEN, tzinfo=LB.ET)
    if _aware(now, LB.ET) < opens or budget_sec <= 0:
        return {}, None
    names = [s for s in dict.fromkeys(missing or []) if s]
    stats = {"asked": len(names)}
    frames = LB.frames_for(names, session, now, load_day=today_only(load_day, session), budget_sec=budget_sec,
                           stats=stats)
    return frames, stats
