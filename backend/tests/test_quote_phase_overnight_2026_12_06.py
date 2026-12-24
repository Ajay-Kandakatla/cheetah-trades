"""★ quotes overnight — `sepa.quote_phase` (spec overnight_fix §3.1 / §4.1, 2026-12-06).

Ajay 2026-12-06: "Over night trading is enabled in US from tonight.. So Massive must be providing current date
too for us.." / "fix those bugs..".

Pure: the clock is injected, the snapshot is a dict. NEGATIVES: a 0 / negative / NaN / inf / text price is never
built, never servable, and `door` never lets `ok: True` with a price <= 0 through."""
from __future__ import annotations

import inspect
import math
from datetime import datetime, timezone

import pytest

from overnight import session as OS
from sepa import prices
from sepa import quote_phase as QP

ET = OS.ET


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    from market_hours import gate
    monkeypatch.delenv(gate.OVERRIDE_ENV, raising=False)


def at(y, mo, d, h, mi=0, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=ET)


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


# ── phase(): the full table of §3.1 ────────────────────────────────────────────────────────────────────────────
# Week of Sun 2026-12-06 → Sat 2026-12-12; Thanksgiving 2026-11-26 (Thu) is the holiday.
PHASE_TABLE = [
    ("Sun 19:59", at(2026, 12, 6, 19, 59), "closed"),
    ("Sun 20:00", at(2026, 12, 6, 20, 0), "overnight"),
    ("Mon 03:59", at(2026, 12, 7, 3, 59), "overnight"),
    ("Mon 04:00", at(2026, 12, 7, 4, 0), "premarket"),
    ("Mon 09:29", at(2026, 12, 7, 9, 29), "premarket"),
    ("Mon 09:30", at(2026, 12, 7, 9, 30), "regular"),
    ("Mon 15:59", at(2026, 12, 7, 15, 59), "regular"),
    ("Mon 16:00", at(2026, 12, 7, 16, 0), "afterhours"),
    ("Mon 19:59", at(2026, 12, 7, 19, 59), "afterhours"),
    ("Mon 20:00", at(2026, 12, 7, 20, 0), "overnight"),
    ("Fri 19:59", at(2026, 12, 11, 19, 59), "afterhours"),
    ("Fri 20:00", at(2026, 12, 11, 20, 0), "closed"),
    ("Sat 12:00", at(2026, 12, 12, 12, 0), "closed"),
    ("Sat 21:00", at(2026, 12, 12, 21, 0), "closed"),
    ("holiday 11:00", at(2026, 11, 26, 11, 0), "closed"),
    ("evening before a holiday 21:00", at(2026, 11, 25, 21, 0), "closed"),
    ("holiday evening before a trade date 21:00", at(2026, 11, 26, 21, 0), "overnight"),
]


@pytest.mark.parametrize("label,now,want", PHASE_TABLE, ids=[r[0] for r in PHASE_TABLE])
def test_phase_table(label, now, want):
    assert QP.phase(now) == want


def test_phase_words_are_the_declared_set():
    for _, now, _w in PHASE_TABLE:
        assert QP.phase(now) in QP.PHASES
    assert QP.phase() in QP.PHASES                                      # the real clock answers one of them


def test_phase_naive_now_is_an_et_wall_clock():
    assert QP.phase(datetime(2026, 12, 6, 22, 45)) == "overnight"


def test_phase_utc_now_is_converted_to_et():
    # Mon 2026-12-07 03:00 UTC = Sun 22:00 ET (EST, −5).
    assert QP.phase(datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)) == "overnight"


def test_NEG_session_clock_raising_fails_open_to_regular(monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(OS, "session_for", boom)
    assert QP.phase(at(2026, 12, 6, 22, 0)) == "regular"


def test_NEG_calendar_raising_fails_open_to_regular(monkeypatch):
    from market_hours import gate

    def boom(*_a, **_k):
        raise RuntimeError("calendar down")
    monkeypatch.setattr(gate, "closed_reason", boom)
    assert QP.phase(at(2026, 12, 7, 10, 0)) == "regular"


# [C9] the two documented edges — pinned as TODAY's behaviour, not as a goal.
def test_override_env_set_makes_a_saturday_evening_read_overnight(monkeypatch):
    from market_hours import gate
    monkeypatch.setenv(gate.OVERRIDE_ENV, "1")
    assert gate.OVERRIDE_ENV == "CHEETAH_IGNORE_HOLIDAY"
    assert QP.phase(at(2026, 12, 12, 21, 0)) == "overnight"


def test_NEG_override_env_unset_saturday_evening_is_closed():
    assert QP.phase(at(2026, 12, 12, 21, 0)) == "closed"


def test_half_day_afternoon_reads_regular_pinned_as_today():
    # 2026-12-24 is a half day (13:00 close). Until 2026-12-24 14:00 read regular (HIS CALL #16, pinned as the
    # behaviour of the day, not a goal). The half-day calendar fix (sepa.prices.trade_session, 2026-12-24) ends the
    # regular session at 13:00 and the extended one at 17:00 — the spec's predicted pin update.
    assert QP.phase(at(2026, 12, 24, 12, 59)) == "regular"
    assert QP.phase(at(2026, 12, 24, 14, 0)) == "afterhours"


# ── print_session(): the session of the PRINT ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("dt,want", [
    (at(2026, 12, 6, 22, 47), "overnight"),
    (at(2026, 12, 7, 3, 59), "overnight"),
    (at(2026, 12, 7, 5, 10), "premarket"),
    (at(2026, 12, 7, 10, 0), "rth"),
    (at(2026, 12, 7, 17, 30), "afterhours"),
    (at(2026, 12, 4, 19, 58), "afterhours"),
    (at(2026, 12, 5, 12, 0), "closed"),
])
def test_print_session(dt, want):
    assert QP.print_session(dt.timestamp()) == want


@pytest.mark.parametrize("bad", [None, "abc", float("nan"), float("inf"), -1, 0, 1e30])
def test_NEG_print_session_bad_epoch_is_none(bad):
    assert QP.print_session(bad) is None


# ── positive() ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_positive_accepts_finite_positive():
    assert QP.positive(716.3) == 716.3
    assert QP.positive("1.5") == 1.5
    assert QP.positive(0.004) == 0.004


@pytest.mark.parametrize("bad", [None, 0, 0.0, -0.0, -1, -0.01, float("nan"), float("inf"), float("-inf"),
                                 "abc", "", [], {}])
def test_NEG_positive_rejects(bad):
    assert QP.positive(bad) is None


# ── from_massive(): positives ──────────────────────────────────────────────────────────────────────────────────
SUN_2247 = at(2026, 12, 6, 22, 47)


def mu_row(**over):
    row = {"price": 0, "change_pct": 0.0, "volume": 0, "last_trade_price": 716.3,
           "last_trade_ts_ms": ms(SUN_2247), "prev_day_close": 727.08}
    row.update(over)
    return row


def test_tonights_mu_row_overnight_is_the_last_trade_labelled_overnight():
    q = QP.from_massive("MU", mu_row(), "overnight", now=at(2026, 12, 6, 22, 50))
    assert q["ok"] is True and q["ticker"] == "MU"
    assert q["last_price"] == 716.3
    assert q["_extended"] is True and q["_ext_type"] == "Overnight"
    assert q["as_of"] == datetime.fromtimestamp(SUN_2247.timestamp(), timezone.utc).isoformat(timespec="seconds")
    assert q["as_of"] == "2026-12-07T03:47:00+00:00"
    assert q["day_pct"] == -1.483
    assert q["_source"] == "massive"
    assert q["_ext_ts"] == SUN_2247.timestamp()
    assert q["_prev_close"] == 727.08


def test_lowercase_symbol_is_upper_in_payload():
    assert QP.from_massive("mu", mu_row(), "overnight")["ticker"] == "MU"


def test_regular_phase_keeps_the_day_close_first():
    row = {"price": 10.0, "change_pct": 2.5, "last_trade_price": 11.0,
           "last_trade_ts_ms": ms(at(2026, 12, 7, 10, 0)), "prev_day_close": 9.0}
    q = QP.from_massive("ABC", row, "regular", now=at(2026, 12, 7, 10, 0, 30))
    assert q["last_price"] == 10.0
    assert q["_extended"] is False and q["_ext_type"] is None and q["_ext_ts"] is None
    assert q["day_pct"] == 2.5                                         # change_pct kept in regular (unchanged rule)
    assert q["as_of"] == "2026-12-07T15:00:30+00:00"                  # not by trade → now


def test_regular_phase_without_change_pct_computes_from_prev():
    row = {"price": 10.0, "change_pct": None, "last_trade_price": 11.0, "prev_day_close": 8.0}
    assert QP.from_massive("ABC", row, "regular")["day_pct"] == 25.0


def test_regular_phase_zero_day_bar_falls_to_last_trade():
    row = {"price": 0, "last_trade_price": 11.0, "last_trade_ts_ms": ms(at(2026, 12, 7, 9, 31)),
           "prev_day_close": 10.0, "change_pct": 10.0}
    q = QP.from_massive("ABC", row, "regular")
    assert q["last_price"] == 11.0 and q["_extended"] is False         # an RTH print is not extended


def test_weeknight_frozen_day_close_loses_to_the_overnight_print():
    row = {"price": 10.0, "change_pct": 0.0, "last_trade_price": 12.0,
           "last_trade_ts_ms": ms(at(2026, 12, 7, 21, 15)), "prev_day_close": 10.0}
    q = QP.from_massive("ABC", row, "overnight")
    assert q["last_price"] == 12.0
    assert q["_ext_type"] == "Overnight" and q["_extended"] is True
    assert q["day_pct"] == 20.0


def test_afterhours_print_is_postmarket():
    row = {"price": 10.0, "last_trade_price": 10.5,
           "last_trade_ts_ms": ms(at(2026, 12, 7, 17, 30)), "prev_day_close": 10.0}
    q = QP.from_massive("ABC", row, "afterhours")
    assert q["_ext_type"] == "PostMarket" and q["_extended"] is True and q["last_price"] == 10.5


def test_premarket_print_is_premarket():
    row = {"price": 0, "last_trade_price": 9.5,
           "last_trade_ts_ms": ms(at(2026, 12, 8, 5, 10)), "prev_day_close": 10.0}
    q = QP.from_massive("ABC", row, "premarket")
    assert q["_ext_type"] == "PreMarket" and q["last_price"] == 9.5 and q["day_pct"] == -5.0


def test_NEG_stale_friday_print_read_overnight_is_postmarket_never_overnight():
    fri = at(2026, 12, 4, 19, 58)
    row = {"price": 0, "last_trade_price": 5.0, "last_trade_ts_ms": ms(fri), "prev_day_close": 4.0}
    q = QP.from_massive("ABC", row, "overnight", now=at(2026, 12, 6, 22, 0))
    assert q["_ext_type"] == "PostMarket"
    assert q["_ext_type"] != "Overnight"
    assert q["as_of"] == datetime.fromtimestamp(fri.timestamp(), timezone.utc).isoformat(timespec="seconds")


def test_ns_stamp_is_read_like_ms():
    row = mu_row(last_trade_ts_ms=int(SUN_2247.timestamp() * 1e9))
    q = QP.from_massive("MU", row, "overnight")
    assert q["_ext_type"] == "Overnight" and q["_ext_ts"] == pytest.approx(SUN_2247.timestamp())


def test_sub_cent_print_keeps_four_decimals():
    row = {"price": 0, "last_trade_price": 0.004, "last_trade_ts_ms": ms(SUN_2247), "prev_day_close": 0.005}
    q = QP.from_massive("PENNY", row, "overnight")
    assert q["last_price"] == 0.004 and q["ok"] is True


def test_sub_dollar_keeps_four_decimals_and_dollar_keeps_two():
    assert QP.from_massive("A", mu_row(last_trade_price=0.28854), "overnight")["last_price"] == 0.2885
    assert QP.from_massive("A", mu_row(last_trade_price=716.3456), "overnight")["last_price"] == 716.35


def test_last_trade_without_a_stamp_is_priced_but_not_labelled():
    row = {"price": 0, "last_trade_price": 7.0, "last_trade_ts_ms": None, "prev_day_close": 7.0}
    q = QP.from_massive("ABC", row, "overnight", now=at(2026, 12, 6, 22, 0))
    assert q["last_price"] == 7.0 and q["_extended"] is False and q["_ext_type"] is None
    assert q["as_of"] == "2026-12-07T03:00:00+00:00"                  # now, since not by trade


# ── from_massive(): NEGATIVES ──────────────────────────────────────────────────────────────────────────────────
NEG_ROWS = [
    ("price 0, no last trade", {"price": 0, "last_trade_price": None, "prev_day_close": 727.08}),
    ("price 0, last trade 0", {"price": 0, "last_trade_price": 0, "prev_day_close": 727.08}),
    ("price 0.0, last trade 0.0", {"price": 0.0, "last_trade_price": 0.0, "last_trade_ts_ms": ms(SUN_2247)}),
    ("negative", {"price": -1, "last_trade_price": -2.5}),
    ("NaN", {"price": float("nan"), "last_trade_price": float("nan")}),
    ("inf", {"price": float("inf"), "last_trade_price": float("inf")}),
    ("text", {"price": "abc", "last_trade_price": "abc"}),
    ("empty row", {}),
    ("below 4-decimal resolution", {"price": 0, "last_trade_price": 0.00004, "last_trade_ts_ms": ms(SUN_2247)}),
]


@pytest.mark.parametrize("label,row", NEG_ROWS, ids=[r[0] for r in NEG_ROWS])
@pytest.mark.parametrize("ph", QP.PHASES)
def test_NEG_from_massive_never_builds_a_non_positive_price(label, row, ph):
    assert QP.from_massive("MU", row, ph) is None


@pytest.mark.parametrize("bad", [None, "row", 5, []])
def test_NEG_from_massive_non_dict_row_is_none(bad):
    assert QP.from_massive("MU", bad, "overnight") is None


@pytest.mark.parametrize("ph", QP.PHASES)
def test_NEG_prev_close_zero_never_divides(ph):
    q = QP.from_massive("ABC", {"price": 5.0, "last_trade_price": 5.0, "prev_day_close": 0,
                                "change_pct": 3.25}, ph)
    assert q["day_pct"] == 3.25 and q["_prev_close"] is None


def test_NEG_prev_close_zero_and_no_change_pct_is_zero_pct():
    q = QP.from_massive("ABC", {"price": 0, "last_trade_price": 5.0, "prev_day_close": 0,
                                "change_pct": None}, "overnight")
    assert q["day_pct"] == 0.0


def test_NEG_nan_change_pct_never_reaches_the_payload():
    q = QP.from_massive("ABC", {"price": 5.0, "prev_day_close": None, "change_pct": float("nan")}, "regular")
    assert q["day_pct"] == 0.0 and not math.isnan(q["day_pct"])


# ── servable() / miss() / door() [C7] ──────────────────────────────────────────────────────────────────────────
def test_servable_true_for_a_priced_ok():
    assert QP.servable({"ok": True, "last_price": 716.3}) is True


@pytest.mark.parametrize("bad", [
    {"ok": True, "last_price": 0.0},
    {"ok": True, "last_price": 0},
    {"ok": True, "last_price": None},
    {"ok": True, "last_price": -3.0},
    {"ok": True, "last_price": float("nan")},
    {"ok": True},
    {"ok": False},
    {"ok": False, "last_price": 12.0},
    None,
    "ok",
])
def test_NEG_servable_false(bad):
    assert QP.servable(bad) is False


def test_miss_shape():
    assert QP.miss("mu") == {"ticker": "MU", "ok": False, "reason": "no price"}
    assert QP.miss("MU", "no data") == {"ticker": "MU", "ok": False, "reason": "no data"}


def test_NEG_door_turns_a_zero_ok_into_a_miss():
    assert QP.door("MU", {"ok": True, "last_price": 0.0}) == {"ticker": "MU", "ok": False, "reason": "no price"}


def test_door_keeps_the_payloads_own_reason():
    assert QP.door("MU", {"ok": False, "reason": "no data"}) == {"ticker": "MU", "ok": False, "reason": "no data"}


def test_door_returns_the_same_object_when_servable():
    p = {"ticker": "MU", "ok": True, "last_price": 716.3}
    assert QP.door("MU", p) is p


def test_NEG_door_on_none_is_the_miss():
    assert QP.door("MU", None) == QP.miss("MU")


@pytest.mark.parametrize("reason", ["", "   ", None, 5])
def test_NEG_door_blank_or_non_string_reason_is_no_price(reason):
    assert QP.door("MU", {"ok": False, "reason": reason})["reason"] == "no price"


@pytest.mark.parametrize("bad", [
    {"ok": True, "last_price": 0.0}, {"ok": True, "last_price": 0}, {"ok": True, "last_price": None},
    {"ok": True, "last_price": -1}, {"ok": True, "last_price": float("nan")}, {"ok": True, "last_price": "abc"},
    {"ok": True, "last_price": float("inf")}, {"ok": False}, None, {}, "x",
])
def test_NEG_door_never_returns_ok_with_a_non_positive_price(bad):
    p = QP.door("MU", bad)
    assert not (p.get("ok") and QP.positive(p.get("last_price")) is None)
    assert p["ok"] is False and p["ticker"] == "MU"


# ── pin: the source is NOT changed ─────────────────────────────────────────────────────────────────────────────
def test_bulk_live_prices_still_returns_the_zero_day_close():
    snaps = {"MU": {"close": 0, "change_pct": 0.0, "volume": 0, "last_trade_price": 716.3,
                    "last_trade_ts_ms": ms(SUN_2247), "prev_day_close": 727.08}}
    row = prices.bulk_live_prices(["MU"], snaps=snaps)["MU"]
    assert row["price"] == 0                                           # "day close, 0 before the open" — kept
    assert row["last_trade_price"] == 716.3 and row["prev_day_close"] == 727.08


def test_bulk_live_prices_source_keeps_price_as_the_day_close():
    src = inspect.getsource(prices.bulk_live_prices)
    assert '"price":            bar.get("close"),' in src
    assert 'if bar.get("close") or bar.get("last_trade_price") or bar.get("prev_day_close")' in src
    assert "quote_phase" not in src


def test_quote_phase_has_no_network_or_mongo_import():
    src = inspect.getsource(QP)
    for bad in ("requests", "pymongo", "httpx", "urllib", "_http_get", "get_db"):
        assert bad not in src
