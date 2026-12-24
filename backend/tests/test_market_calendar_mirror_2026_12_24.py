"""The browser's half-day calendar is a GENERATED mirror of the backend one (WP-A, 2026-12-24).

`frontend/src/lib/marketCalendar.generated.ts` is printed by
`backend/scripts/gen_market_calendar.py` from `supply_demand.timeframes.HALF_DAYS`
and `market_hours.session_hours`. These tests fail on any drift, on a hand edit,
and on a frontend holiday list that no longer equals the backend's.

2027-12-23 is not on the NYSE page (read 2026-12-24); his call pending. Nothing
here asserts that date is correct: the mirror copies whatever HALF_DAYS holds.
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

UNCONFIRMED_NOTE = "2027-12-23 is not on the NYSE page (read 2026-12-24); his call pending"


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


def test_unconfirmed_note_follows_the_set(monkeypatch):
    """The 2027-12-23 note is in the header exactly while the date is in HALF_DAYS."""
    from supply_demand import timeframes
    gen = _gen()
    assert gen.UNCONFIRMED["2027-12-23"] == UNCONFIRMED_NOTE
    text = gen.render()
    if "2027-12-23" in timeframes.HALF_DAYS:
        assert f"// NOTE: {UNCONFIRMED_NOTE}." in text
    monkeypatch.setattr(timeframes, "HALF_DAYS", set(timeframes.HALF_DAYS) - {"2027-12-23"})
    removed = gen.render()
    assert UNCONFIRMED_NOTE not in removed
    assert "'2027-12-23'" not in removed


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
