"""🥇 Luk on 🅰️ Past A+ — only the last few sessions (2026-12-15). Display only.

Asked: "Luk adds 126 names. Should I trim it to only the last few sessions?" — Ajay: "yes".
AR.KEEP_SESSIONS (the 3 is mine) trims what the page LISTS for 🥇 to the last 3 market sessions of the page's window,
today included. It never trims what Luk records or grades, and it never touches the 🚩 rows (they keep the full window).
NEGATIVES are marked.
"""
from __future__ import annotations

import inspect

import pytest

from chart_maps.gajjala import past_aplus as PA
from chart_maps.luk import aplus_rows as AR
from chart_maps.luk import ledger as LL
from tests.test_luk_aplus_rows_2026_12_14 import store_of
from tests.test_luk_ledger import D, D2, D3, D4, alert_doc

WIN = [D, D2, D3, D4]


def test_keep_sessions_is_three():
    assert AR.KEEP_SESSIONS == 3
    assert "KEEP_SESSIONS" in AR.__all__ and "keep_days" in AR.__all__


def test_keep_days_takes_the_newest_three_oldest_first():
    assert AR.keep_days(WIN) == [D2, D3, D4]
    assert AR.keep_days(tuple(WIN)) == [D2, D3, D4]


def test_NEGATIVE_a_short_window_is_kept_whole_and_an_empty_one_stays_empty():
    assert AR.keep_days([D3, D4]) == [D3, D4]
    assert AR.keep_days([D4]) == [D4]
    assert AR.keep_days([]) == []


def test_NEGATIVE_zero_keep_lists_nothing_never_everything(monkeypatch):
    monkeypatch.setattr(AR, "KEEP_SESSIONS", 0)
    assert AR.keep_days(WIN) == []


def test_read_asks_the_ledger_for_the_last_three_days_only(monkeypatch):
    seen = {}
    real_rows, real_clip = LL.rows_for, LL.clip

    def rows_for(days, st):
        seen["rows"] = list(days)
        return real_rows(days, st)

    def clip(days):
        seen["clip"] = list(days)
        return real_clip(days)

    monkeypatch.setattr(LL, "rows_for", rows_for)
    monkeypatch.setattr(LL, "clip", clip)
    out = AR.read(WIN, store=store_of())
    assert out["state"] == "ok"
    assert seen["rows"] == [D2, D3, D4] and seen["clip"] == [D2, D3, D4]


def test_NEGATIVE_an_a_plus_on_an_older_day_of_the_window_is_not_listed():
    st = store_of(alerts=[alert_doc("OLDX", d=D), alert_doc("NEWX", d=D4)])
    out = AR.read(WIN, store=st)
    assert out["state"] == "ok"
    assert "NEWX" in out["names"]
    assert "OLDX" not in out["names"]


def test_the_rule_words_say_the_trim_and_the_number_is_the_constant(monkeypatch):
    t = AR.rule_text()
    assert t.startswith("🥇 rows are Luk's A+ from the last 3 market sessions only")
    assert "the 🚩 rows keep the full window" in t
    monkeypatch.setattr(AR, "KEEP_SESSIONS", 5)
    assert "from the last 5 market sessions only" in AR.rule_text()


def test_NEGATIVE_empty_words_stay_the_neutral_seams_frozen_words():
    from chart_maps import aplus_sources as AS
    assert AR.EMPTY_TEXT == AS.EMPTY_TEXT.format(tag=AR.TAG, name=AR.NAME)


def test_NEGATIVE_the_page_file_still_never_names_luk_and_does_not_trim_gajjala():
    src = inspect.getsource(PA)
    assert "luk" not in src.lower()
    assert "aplus_rows" not in src and "keep_days" not in src
    from chart_maps.gajjala_watch import constants as WC
    assert len(PA.window("2026-12-15")) == WC.RUNNERS_KEEP_SESSIONS        # 🚩 keeps the full runners window
