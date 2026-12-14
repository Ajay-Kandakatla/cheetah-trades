"""Stock Fessor study script stays off the key_levels import guard (refix 2026-12-14).

scripts/stockfessor_study.py reaches the market-day check and prev_market_day through
catalysts.medical.reaction (the engine the stockfessor modules' own _is_market_day use), not
supply_demand.key_levels — so the display-only guard in test_key_levels.py is NOT widened.
These pins prove the swap is behaviour-identical to KL over a holiday-heavy span.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest

from catalysts.medical import reaction as RX
from scripts import stockfessor_study as S
from supply_demand import key_levels as KL
from tests.test_key_levels import ALLOWED, _IMPORT_RE

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts" / "stockfessor_study.py"

_SPANS = [(date(2025, 11, 20), date(2026, 1, 10)),   # Thanksgiving, Christmas, New Year
          (date(2026, 3, 28), date(2026, 4, 10)),    # Good Friday
          (date(2026, 6, 15), date(2026, 7, 8))]     # Juneteenth, July 4th observed


def _days(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)


def test_script_has_no_key_levels_import():
    src = SCRIPT.read_text(encoding="utf-8")
    assert not _IMPORT_RE.search(src)
    assert "KL." not in src


def test_script_is_not_on_the_widened_allow_list():
    assert "scripts/stockfessor_study.py" not in ALLOWED


def test_guard_regex_would_catch_the_old_import_line():
    assert _IMPORT_RE.search("from supply_demand import key_levels as KL  # noqa: E402\n")


def test_script_uses_the_reaction_engine_by_name():
    assert S.is_market_day is RX.is_market_day
    assert S.prev_market_day is RX.prev_market_day
    assert S.next_market_day is RX.next_market_day


@pytest.mark.parametrize("a,b", _SPANS)
def test_market_days_equal_the_key_levels_calendar(a, b):
    want = [d for d in _days(a, b) if KL._is_market_day(d)]
    assert S.market_days(a, b) == want
    assert want and len(want) < sum(1 for _ in _days(a, b))


@pytest.mark.parametrize("a,b", _SPANS)
def test_prev_market_day_equals_key_levels_every_day(a, b):
    for d in _days(a, b):
        assert S.prev_market_day(d) == KL.prev_market_day(d), d


def test_holidays_and_weekends_are_skipped():
    assert S.prev_market_day(date(2025, 12, 26)) == date(2025, 12, 24)
    assert S.prev_market_day(date(2026, 1, 5)) == date(2026, 1, 2)
    assert not S.is_market_day(date(2025, 12, 25))
    assert not S.is_market_day(date(2026, 1, 3))
    assert S.market_days(date(2025, 12, 25), date(2025, 12, 25)) == []
    assert S.market_days(date(2026, 1, 3), date(2026, 1, 4)) == []


def test_empty_and_inverted_ranges():
    assert S.market_days(date(2026, 1, 9), date(2026, 1, 8)) == []
