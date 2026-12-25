"""Generate frontend/src/lib/marketCalendar.generated.ts from the backend calendar.

Added 2026-12-24 (half-day calendar fix). The strip and the live-price poll timer
need the half-day answer before any request returns and while the api is down,
so the browser carries a GENERATED mirror — never a hand-typed second list.

Sources (imported, never retyped):
  * dates  — ``supply_demand.timeframes.HALF_DAYS`` (sorted)
  * closes — ``market_hours.session_hours.regular_close`` / ``HALF_DAY_EXT_CLOSE``

    cd backend && .venv/bin/python scripts/gen_market_calendar.py            # print
    cd backend && .venv/bin/python scripts/gen_market_calendar.py --write    # save
    cd backend && .venv/bin/python scripts/gen_market_calendar.py --check    # exit 1 on drift

Drift is caught twice: ``tests/test_market_calendar_mirror_2026_12_24.py``
compares bytes, and a ``frontend/scripts/contracts.mjs`` entry compares the sets.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

OUT = BACKEND.parent / "frontend" / "src" / "lib" / "marketCalendar.generated.ts"

# Dates that ARE in HALF_DAYS but that the NYSE page does not list. A note, not
# a list of days: the header carries a line only while the date is still in the
# set, so removing it is one edit to HALF_DAYS plus a regenerate. Empty since
# 2026-12-24: 2027-12-23 left HALF_DAYS (his word; the NYSE page lists
# 2027-11-26 as the only 2027 early close).
UNCONFIRMED: dict = {}


def _minutes(t) -> int:
    return t.hour * 60 + t.minute


def render() -> str:
    from market_hours.session_hours import HALF_DAY_EXT_CLOSE, regular_close
    from supply_demand.timeframes import HALF_DAYS

    days = sorted(HALF_DAYS)
    close_min = {_minutes(regular_close(date.fromisoformat(d))) for d in days}
    if len(close_min) != 1:
        raise SystemExit(f"half days disagree on the regular close: {sorted(close_min)}")
    lines = [
        "// GENERATED — do not edit. Source: backend/supply_demand/timeframes.py HALF_DAYS",
        "// and backend/market_hours/session_hours.py, via backend/scripts/gen_market_calendar.py --write.",
        "// Drift fails backend/tests/test_market_calendar_mirror_2026_12_24.py and frontend/scripts/contracts.mjs.",
    ]
    for d in days:
        if d in UNCONFIRMED:
            lines.append(f"// NOTE: {UNCONFIRMED[d]}.")
    lines += [
        "",
        "/** NYSE half days (YYYY-MM-DD, ET): the regular session closes early. */",
        "export const US_MARKET_HALF_DAYS: readonly string[] = [",
    ]
    lines += [f"  '{d}'," for d in days]
    lines += [
        "];",
        "",
        "/** Regular close on a half day, minutes after 00:00 ET (13:00). */",
        f"export const HALF_DAY_CLOSE_MIN_ET = {close_min.pop()};",
        "",
        "/** Extended-session close on a half day, minutes after 00:00 ET (17:00). */",
        f"export const HALF_DAY_EXT_CLOSE_MIN_ET = {_minutes(HALF_DAY_EXT_CLOSE)};",
        "",
    ]
    return "\n".join(lines)


def main(argv) -> int:
    text = render()
    if "--write" in argv:
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT}")
        return 0
    if "--check" in argv:
        cur = OUT.read_text(encoding="utf-8") if OUT.exists() else None
        if cur != text:
            print(f"DRIFT: {OUT} differs from the backend calendar; run --write", file=sys.stderr)
            return 1
        print("ok")
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
