"""⏰ clock strip — the FE fixture of the time-windows payload (spec ggclock rev 2 §4 be-payload, 2026-12-09).

Ajay 2026-12-09, verbatim: "we have done some ideal time for trading can you add that some where on the page to show
clock and may be like an indicator or tag to show our ideal time and percentage of winenrs".

DETERMINISTIC: the REAL `chart_maps.gajjala.time_windows.build` for fixed ET days (an open day, a Friday, a Saturday,
the eve of a half day, the half day, a holiday, and — 2026-12-13 — the Friday before the spring DST switch, whose next
session is on the other offset) plus the fault shape (a study file that does not exist). The payload depends on the ET
date only, never on the time of day. No network, no Mongo.

Refuses to run under the holiday override (`market_hours.gate.override_active()`): that env lifts `closed_reason` but not
the next-session calendar, so the fixture would pin a payload no real day serves.

  cd backend && .venv/bin/python scripts/gajjala_time_windows_fixture_2026_12_09.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from chart_maps.gajjala import time_windows as TW  # noqa: E402

ET = ZoneInfo("America/New_York")
GENERATED_BY = "backend/scripts/gajjala_time_windows_fixture_2026_12_09.py"
REGEN = "cd backend && .venv/bin/python scripts/gajjala_time_windows_fixture_2026_12_09.py"
OUT = (_BACKEND.parent / "frontend" / "src" / "components" / "__fixtures__"
       / "gajjala_time_windows_2026_12_09.json")
CASES = {
    "open_day": datetime(2026, 12, 9, 12, 0, tzinfo=ET),
    "friday": datetime(2026, 12, 11, 12, 0, tzinfo=ET),
    "saturday": datetime(2026, 12, 12, 12, 0, tzinfo=ET),
    "eve_of_half_day": datetime(2026, 12, 23, 12, 0, tzinfo=ET),
    "half_day": datetime(2026, 12, 24, 12, 0, tzinfo=ET),
    "holiday": datetime(2026, 12, 25, 12, 0, tzinfo=ET),
    "dst_friday": datetime(2027, 3, 12, 12, 0, tzinfo=ET),
}
FAULT_CASE = "fault"
FAULT_AT = CASES["open_day"]
FAULT_PATH = TW.DATA_PATH.with_name("absent_" + TW.DATA_PATH.name)     # never shipped → the fault shape


def build_cases() -> dict:
    cases = {name: TW.build(now) for name, now in CASES.items()}
    cases[FAULT_CASE] = TW.build(FAULT_AT, path=FAULT_PATH)
    return cases


def payload() -> dict:
    return {"generated_by": GENERATED_BY, "regen": REGEN, "cases": build_cases()}


def main(argv=None, out: Optional[Path] = None) -> int:
    from market_hours import gate as MG
    if MG.override_active():
        print("refusing: %s is set — the fixture must pin the real calendar. Unset it and re-run: %s"
              % (MG.OVERRIDE_ENV, REGEN), file=sys.stderr)
        return 2
    target = Path(out) if out is not None else OUT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote %s (%d cases)" % (target, len(CASES) + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
