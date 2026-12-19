"""🆕 New Stage 2 — when did a Stage-2 name TURN Stage 2? PURE: no clock, no I/O.

Ajay 2026-12-18: "Can you do a filter for me in SEPA, recently moved from S3 to S2
or S1 to S2 or S4 to S2.. In what ever way but new one. I wanna see recent turned
ones.."

The stage of each recent past session is RE-READ from the scan's own daily bars,
cut at that session, with the SAME two engines the scan uses
(`volume.analyze` -> `stage.classify(df, vol=...)`). Zero extra requests.

"New" (all four):
  1. Stage 2 NOW — the scan's own stage dict, never recomputed here.
  2. A TURN (a Stage-2 session whose previous session was not Stage 2) no more
     than NEW_STAGE2_WINDOW_SESSIONS sessions before the last bar.
  3. OUT of Stage 2 on each of the NEW_STAGE2_MIN_SESSIONS_OUT sessions right
     before that turn.
  4. Every read the walk needs is KNOWN — an unknown read is never guessed.

A board fact only: no score, no gate, no push reads it. The two numbers are
owner settings, not book numbers. Doc: docs/sepa/new_stage2_filter.md.
"""
from __future__ import annotations

import logging
from typing import Optional

import pandas as pd

from . import prices, stage, volume

log = logging.getLogger("sepa.stage_turn")

NEW_STAGE2_WINDOW_SESSIONS = 10    # HIS CALL #1 — owner setting, not a book number
NEW_STAGE2_MIN_SESSIONS_OUT = 10   # HIS CALL #2 — owner setting, not a book number
STAGE_MIN_BARS = 221               # derived, not a setting: rolling(200) + the iloc[-22] slope
                                   # reference in stage.classify (stage.py:67, :72)


def rule() -> dict:
    """The two clamped numbers, read AT CALL TIME. walk() uses the same two."""
    return {
        "window_sessions": max(0, int(NEW_STAGE2_WINDOW_SESSIONS)),
        "min_sessions_out": max(1, int(NEW_STAGE2_MIN_SESSIONS_OUT)),
    }


def rule_lines() -> list:
    """The ℹ️ panel's "Stock picks" lines — the ONE author of the rule's words.
    Built from rule() at call time; never a typed number."""
    r = rule()
    w, m = r["window_sessions"], r["min_sessions_out"]
    return [
        "Listed = Stage 2 on the last bar, AND it turned Stage 2 no more than %d sessions "
        "before the last bar, AND it was out of Stage 2 on each of the %d sessions right "
        "before that turn." % (w, m),
        "A long-standing Stage 2 that slipped out for fewer than %d sessions and came back "
        "is NOT new. A name that turned, slipped out and came back stays listed under its "
        "first turn date, and its tag adds the date it came back." % m,
        "From Stage 1, 3 or 4 — the tag says which. Stage 3 includes the volume downgrade "
        "(moving-average stack already Stage 2, volume read distributing or outflow); the "
        "tag's detail says when that was the only reason.",
        "Re-read on every scan from the scan's own daily bars, with the same stage and volume "
        "read the Stage chip uses. A past session is re-read from the latest bars, so it can "
        "differ from what the page showed that day. A name without enough bars to read all "
        "%d sessions back is left out, never guessed." % (w + m),
    ]


def stage_as_of(df, k: int) -> Optional[tuple]:
    """(stage, volume_downgrade) as the scan would have read it k sessions before
    the frame's last bar. None = unknown (too few bars, no frame, any error)."""
    try:
        n = len(df) - int(k)
        if n < STAGE_MIN_BARS:
            return None
        sub = df.iloc[:n]
        g = stage.classify(sub)                       # geometry only
        if g is None:
            return None
        if g["stage"] != 2:
            # stage.classify reads `vol` only inside the Stage-2-geometry branch.
            return (int(g["stage"]), False)
        full = stage.classify(sub, vol=volume.analyze(sub))
        if full is None:
            return None
        return (int(full["stage"]), bool(full.get("volume_disagreement")))
    except Exception as exc:                          # noqa: BLE001
        log.debug("stage_as_of(k=%s) failed: %s", k, exc)
        return None


def _days(df) -> Optional[list]:
    """The frame's bar dates as ISO strings (prices._day_index — never converts to ET)."""
    try:
        if not isinstance(df.index, pd.DatetimeIndex):
            return None
        return [str(d.date()) for d in prices._day_index(df)]
    except Exception:                                 # noqa: BLE001
        return None


def walk(df, stg, *, window=None, min_out=None) -> tuple:
    """(status, turn) — status in {"not_stage2", "old", "unknown", "new"}; turn only with "new"."""
    if not isinstance(stg, dict) or stg.get("stage") != 2:
        return ("not_stage2", None)
    r = rule()
    window = r["window_sessions"] if window is None else max(0, int(window))
    min_out = r["min_sessions_out"] if min_out is None else max(1, int(min_out))

    memo = {0: (2, False)}

    def s(k):
        if k not in memo:
            try:
                v = stage_as_of(df, k)
            except Exception as exc:                  # noqa: BLE001
                log.debug("stage_as_of raised: %s", exc)
                v = None
            memo[k] = v
        return memo[k]

    e = 0
    back_in = None
    while e <= window:
        b = s(e + 1)
        if b is None:
            return ("unknown", None)
        if b[0] == 2:
            e += 1
            continue
        # a turn at e: s(e) == 2, s(e + 1) != 2.
        if back_in is None:
            back_in = e                               # the MOST RECENT turn = when it last came in
        j = e + 1
        seen = []
        vol_only = True
        broke = False
        while j <= e + min_out:
            rd = s(j)
            if rd is None:
                return ("unknown", None)
            if rd[0] == 2:
                broke = True
                break
            seen.append(int(rd[0]))
            vol_only = vol_only and bool(rd[1])
            j += 1
        if not broke:
            days = _days(df)
            if days is None or len(days) < e + 1:
                return ("unknown", None)
            path = []
            for st in reversed(seen):                 # oldest -> newest, run-length collapsed
                if not path or path[-1] != st:
                    path.append(int(st))
            turn = {
                "from_stage": int(b[0]),
                "entered_date": days[-1 - e],
                "sessions_ago": int(e),
                "back_in_sessions_ago": int(back_in),
                "back_in_date": days[-1 - back_in],
                "as_of": days[-1],
                "path": path,
                "from_volume_only": bool(vol_only),
                "stage2_sessions": int(sum(1 for k in range(0, e + 1) if memo[k][0] == 2)),
            }
            return ("new", turn)
        e = j                                         # s(j) == 2: the next possible turn is at or after j
    return ("old", None)


def recent_turn(df, stg) -> Optional[dict]:
    """The turn dict when the name is a New Stage 2, else None. Never raises."""
    try:
        return walk(df, stg)[1]
    except Exception as exc:                          # noqa: BLE001
        log.debug("recent_turn failed: %s", exc)
        return None
