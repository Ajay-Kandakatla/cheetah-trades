"""Daily Gainers: the volume profile. One engine, its own bar count, honest words."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from daily_gainers import constants as C
from daily_gainers import profile as PR
from supply_demand import smc
from tests._daily_gainers_fakes import AAAA, S, S_ISO, frame, no_net  # noqa: F401

BACKEND = Path(__file__).resolve().parents[1]
KW = dict(timeframe="5m", label="made-up bars", from_text="a", to_text="b", as_of=S_ISO, method_text="m")


def test_hand_computed():
    """Range 10.00-18.00, 40 rows of 0.20. 80 sold over all 40 rows = 2 a row. 600 bought over 12.10-12.90 = rows 10-14, 120 a
    row. 320 bought over 12.50 = row 12 alone. Total 1,000. Busiest row 12: 2 + 120 + 320 = 442, middle 12.50. 70% = 700
    needs two more rows of 122 (686) and a third (808)."""
    p = PR.block(frame([[18.0, 18.0, 10.0, 10.0, 80], [12.1, 12.9, 12.1, 12.9, 600], [12.45, 12.5, 12.5, 12.5, 320]]), **KW)
    assert (p["lo"], p["hi"], len(p["rows"]), p["bars"]) == (10.0, 18.0, 40, 3)
    assert (p["buy"], p["sell"], p["delta"]) == (920, 80, 840)
    assert (p["poc_i"], p["poc"], p["rows"][12]) == (12, 12.5, [12.4, 12.6, 440, 2])
    assert p["vah_i"] - p["val_i"] == 3 and 10 <= p["val_i"] <= 12 <= p["vah_i"] <= 14
    assert (p["val"], p["vah"]) == (round(10.1 + .2 * p["val_i"], 4), round(10.1 + .2 * p["vah_i"], 4))
    assert p["poc_text"].startswith("POC 12.50, the busiest row") and "(70% of the volume)" in p["poc_text"]


def test_a_sub_dollar_name_keeps_four_decimals():
    p = PR.block(frame([[.50, .52, .48, .51, 1e6], [.51, .55, .50, .5432, 2e6]]), **KW)
    assert p["px_dp"] == 4 and p["lo"] == .48 and re.search(r"POC 0\.\d{4},", p["poc_text"])
    assert PR.block(frame(AAAA), **KW)["px_dp"] == 2


def test_the_example_frame():
    p = PR.daily(frame(AAAA), S)
    assert (p["poc"], p["val"], p["vah"], p["bars"], p["buy"], p["sell"]) == (4.4238, 3.4812, 4.7138, 25, 6200000, 8100000)
    assert p["buy"] + p["sell"] == sum(r[4] for r in AAAA)
    assert (p["from_et"], p["to_et"], p["as_of"], p["timeframe"]) == ("2026-11-23", S_ISO, S_ISO, "1D")
    assert p["method_text"] == C.METHOD_DAILY and p["title"] == "Volume profile · daily bars, 25 sessions to 12-29"


@pytest.mark.parametrize("n, says", [(22, 22), (60, 60), (75, 60)])
def test_the_length_printed_is_the_length_read(n, says):
    p = PR.daily(frame([[10, 11, 9, 10.5, 1e6]] * n), S)
    assert smc.SWEEP_LOOKBACK == 60 and p["bars"] == says and p["label"] == f"daily bars, {says} sessions to 12-29"


def test_a_bar_with_no_volume_is_not_counted_in_the_words():
    p = PR.daily(frame([[10, 11, 9, 10.5, 1e6]] * 21 + [[10, 11, 9, 10.5, 0]]), S)
    assert p["bars"] == 21 and "21 sessions" in p["label"]


def test_the_keys_are_the_pages_own_plus_the_agreed_ones():
    ts = (BACKEND.parent / "frontend/src/lib/ggwVProfile.ts").read_text(encoding="utf-8")
    stored = re.findall(r"'(\w+)'", re.search(r"GGW_VP_STORED_KEYS = \[(.*?)\]", ts, re.S).group(1))
    extra = {"delta", "as_of", "stale", "title", "row_text", "poc_text", "off_text", "timeframe", "label", "method_text"}
    p = PR.daily(frame(AAAA), S)
    assert len(stored) == 18 and set(p) == set(stored) | extra
    assert (p["method"], p["prev_session"], p["prev_missing"], p["stale"]) == ("bars", None, False, False)


def test_one_engine_call_in_the_whole_package():
    src = "".join(f.read_text(encoding="utf-8") for f in sorted((BACKEND / "daily_gainers").glob("*.py")))
    assert src.count("volume_profile_delta(") == 1 and "gajjala_watch.vprofile" not in src and "import vprofile" not in src


@pytest.mark.parametrize("rows", [[], [[10, 11, 9, 10, 0]], [[float("nan")] * 5], [[10, 9, 11, 10, 5]]])
def test_NEGATIVE_no_usable_bar_is_no_profile(rows):
    assert PR.block(frame(rows) if rows else None, **KW) is None


def test_NEGATIVE_the_words_never_claim_real_buys():
    for text in (C.METHOD_DAILY, C.METHOD_INTRADAY.format(n=5)):
        assert text.startswith("Estimated from") and text.endswith("Not actual buys and sells.")
