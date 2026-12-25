"""The browser's half-day calendar is a GENERATED mirror of the backend one (WP-A, 2026-12-24).

`frontend/src/lib/marketCalendar.generated.ts` is printed by
`backend/scripts/gen_market_calendar.py` from `supply_demand.timeframes.HALF_DAYS`
and `market_hours.session_hours`. These tests fail on any drift, on a hand edit,
and on a frontend holiday list that no longer equals the backend's.

2027-12-23 was removed 2026-12-24 (his word): the NYSE page
https://www.nyse.com/trade/hours-calendars (read 2026-12-24) lists one 2027
early close, Friday 2027-11-26; 2027-12-24 (Christmas observed) is a full
closure. The UNCONFIRMED note mechanism stays, empty.
"""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
GEN_PATH = BACKEND / "scripts" / "gen_market_calendar.py"
TS_PATH = REPO / "frontend" / "src" / "lib" / "marketCalendar.generated.ts"
SESSION_TS = REPO / "frontend" / "src" / "lib" / "marketSession.ts"

OLD_NOTE = "2027-12-23 is not on the NYSE page (read 2026-12-24); his call pending"
# Early closes the NYSE page lists for 2026 and 2027 (read 2026-12-24).
NYSE_EARLY_CLOSES_2026_2027 = ["2026-11-27", "2026-12-24", "2027-11-26"]


def _gen():
    spec = importlib.util.spec_from_file_location("gen_market_calendar", GEN_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ts_half_days(text: str) -> list:
    m = re.search(r"US_MARKET_HALF_DAYS[^=]*=\s*\[([^\]]*)\]", text)
    assert m, "US_MARKET_HALF_DAYS not found"
    return re.findall(r"'(\d{4}-\d{2}-\d{2})'", m.group(1))


def test_generated_file_is_byte_identical():
    assert TS_PATH.read_text(encoding="utf-8") == _gen().render()


def test_generated_dates_equal_half_days_sorted():
    from supply_demand.timeframes import HALF_DAYS
    assert _ts_half_days(TS_PATH.read_text(encoding="utf-8")) == sorted(HALF_DAYS)


def test_generated_constants_come_from_session_hours():
    from datetime import date
    from market_hours.session_hours import HALF_DAY_EXT_CLOSE, regular_close
    from supply_demand.timeframes import HALF_DAYS
    text = TS_PATH.read_text(encoding="utf-8")
    c = regular_close(date.fromisoformat(sorted(HALF_DAYS)[0]))
    assert f"HALF_DAY_CLOSE_MIN_ET = {c.hour * 60 + c.minute};" in text
    assert f"HALF_DAY_EXT_CLOSE_MIN_ET = {HALF_DAY_EXT_CLOSE.hour * 60 + HALF_DAY_EXT_CLOSE.minute};" in text
    assert "HALF_DAY_CLOSE_MIN_ET = 780;" in text
    assert "HALF_DAY_EXT_CLOSE_MIN_ET = 1020;" in text


def test_header_says_generated():
    assert TS_PATH.read_text(encoding="utf-8").startswith("// GENERATED — do not edit.")


def test_2027_12_23_is_not_a_half_day_and_the_note_is_gone():
    """His word 2026-12-24: 2027-12-23 is a full day. The pending note left the
    generator, the backend set and the generated file together."""
    from supply_demand import timeframes
    gen = _gen()
    assert gen.UNCONFIRMED == {}
    assert "2027-12-23" not in timeframes.HALF_DAYS
    text = TS_PATH.read_text(encoding="utf-8")
    assert "'2027-12-23'" not in text and OLD_NOTE not in text and "// NOTE:" not in text


def test_2026_2027_half_days_equal_the_nyse_page():
    from supply_demand import timeframes
    got = sorted(d for d in timeframes.HALF_DAYS if d[:4] in ("2026", "2027"))
    assert got == NYSE_EARLY_CLOSES_2026_2027


def test_2027_12_23_reads_a_full_session():
    """NEGATIVE: 2027-12-23 closes 16:00 / 20:00, a 390-minute day."""
    from datetime import date, time
    from market_hours import session_hours as SH
    d = date(2027, 12, 23)
    assert not SH.is_half_day(d)
    assert SH.regular_close(d) == time(16, 0) and SH.extended_close(d) == time(20, 0)
    assert SH.session_minutes(d) == 390
    assert SH.is_half_day(date(2027, 11, 26))


def test_unconfirmed_note_still_follows_the_set(monkeypatch):
    """The note mechanism survives: a date in UNCONFIRMED prints its line only
    while it is in HALF_DAYS (NEGATIVE: no line once it leaves)."""
    from supply_demand import timeframes
    gen = _gen()
    monkeypatch.setattr(gen, "UNCONFIRMED", {"2028-11-24": "test note"})
    monkeypatch.setattr(timeframes, "HALF_DAYS", set(timeframes.HALF_DAYS) | {"2028-11-24"})
    assert "// NOTE: test note." in gen.render()
    monkeypatch.setattr(timeframes, "HALF_DAYS", set(timeframes.HALF_DAYS) - {"2028-11-24"})
    assert "test note" not in gen.render()


def test_drift_is_detected(monkeypatch):
    """NEGATIVE: a date added to HALF_DAYS without a regenerate is drift."""
    from supply_demand import timeframes
    monkeypatch.setattr(timeframes, "HALF_DAYS", set(timeframes.HALF_DAYS) | {"2028-11-24"})
    assert _gen().render() != TS_PATH.read_text(encoding="utf-8")


def test_hand_edit_is_detected(tmp_path, monkeypatch):
    """NEGATIVE: --check exits 1 when the TS file was hand-edited."""
    gen = _gen()
    fake = tmp_path / "marketCalendar.generated.ts"
    fake.write_text(TS_PATH.read_text(encoding="utf-8").replace("'2026-12-24',\n", ""),
                    encoding="utf-8")
    monkeypatch.setattr(gen, "OUT", fake)
    assert gen.main(["--check"]) == 1
    fake.write_text(gen.render(), encoding="utf-8")
    assert gen.main(["--check"]) == 0


def test_check_cli_passes_on_the_committed_file():
    r = subprocess.run([sys.executable, str(GEN_PATH), "--check"], cwd=str(BACKEND),
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("year", ["2026", "2027"])
def test_frontend_holidays_equal_backend(year):
    from market_hours import reminder
    backend = sorted(getattr(reminder, f"HOLIDAYS_{year}"))
    src = SESSION_TS.read_text(encoding="utf-8")
    m = re.search(r"US_MARKET_HOLIDAYS[^=]*=\s*\{([^}]*)\}", src)
    assert m
    keys = sorted(k for k in re.findall(r"'(\d{4}-\d{2}-\d{2})'\s*:", m.group(1))
                  if k.startswith(year))
    assert keys == backend


def test_no_half_day_is_a_full_holiday():
    from market_hours.reminder import ALL_HOLIDAYS
    assert not (set(_ts_half_days(TS_PATH.read_text(encoding="utf-8"))) & ALL_HOLIDAYS)
