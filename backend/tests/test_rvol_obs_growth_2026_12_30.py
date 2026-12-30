"""EVERY Explosive Growth member gets a relative-volume read (2026-12-30) — spec_rvol A2.

Ajay 2026-12-30: "include ALL current Explosive Growth board stocks ... test all 41 are represented including
insufficient-history rows". The 41 here are made up; membership is whatever rows the stored board holds.
"""
from __future__ import annotations

import copy
import json
from datetime import date, datetime

import pytest

from chart_maps import bnf_dip_tab as BT
from chart_maps import fallen_tab as FAL
from growth import api as G
from growth import tracker as T
from mcp_rs import bars_ro as BR
from rvol_obs import serve as SV
from rvol_obs import sources as SRC
from tests.test_rvol_obs_serve_2026_12_30 import (AS_OF, AT_1630, ERR, NOW, V0, _clock, block, check_shape, et, mk,
                                                  world)  # noqa: F401 (world is a fixture)

QUIET = {-1: (100, 101, 99, 100.5, V0)}      # a last bar equal to the one before it is an echo the price layer drops
MEMBERS = [f"GX{i:02d}" for i in range(1, 42)]
NO_BARS, SHORT, EARLY, NO_VOL = "GX05", "GX11", "GX17", "GX23"
OLD = {"GX29": date(2026, 12, 28), "GX31": date(2026, 12, 28), "GX37": date(2026, 12, 4)}
BUILT = "2026-12-27T15:03:00+00:00"
GROWTH_NOW = datetime(2026, 12, 29, 12, 0, tzinfo=BR.ET)          # session 12-29 -> the 12-28 close, after a half day


def row(sym, i=0):
    return {"symbol": sym, "sales_growth_pct": 300.0 - i, "q_eps_growth_pct": 150.0 + i, "sector": "Tech",
            "industry": "Software", "price": 10.0}


def fill(w):
    for i, s in enumerate(MEMBERS):
        saved = AT_1630
        if s == NO_BARS:
            continue
        if s == SHORT:
            df = mk(QUIET, n=18)
        elif s in OLD:
            df, saved = mk(QUIET, end=OLD[s]), et(OLD[s], 16, 30)
        else:
            df = mk({-1: (100, 104, 99, 103.9, (1 + i % 4) * V0)})
        if s == EARLY:
            saved = et(AS_OF, 11, 8)
        if s == NO_VOL:
            df.iloc[-1, 4] = float("nan")
        w.put(s, df, saved, minutes=i % 21)


def board(members=MEMBERS, built=BUILT):
    return {"_id": "latest", "built_at": built, "rows": [row(s, i) for i, s in enumerate(members)]}


def fixture_board(w):
    """The small growth payload of the shared fixture: a cross after a half day, a quiet name, 0 / 18 / old bars."""
    end = date(2026, 12, 28)
    w.put("GCROSS", mk({-1: (100, 104, 99, 103.9, 2.5 * V0)}, end=end), et(end, 16, 30), as_of=end, minutes=20)
    w.put("GQUIET", mk(QUIET, end=end), et(date(2026, 12, 29), 9), as_of=end, minutes=11)
    w.put("GSHORT", mk(QUIET, n=18, end=end), et(end, 16, 30), as_of=end, minutes=11)
    w.put("GOLD", mk(QUIET, end=date(2026, 12, 4)), et(date(2026, 12, 4), 16, 30), as_of=end, minutes=5)
    return {"rows": [row(s) for s in ("GCROSS", "GNONE", "GQUIET", "GSHORT", "GOLD")], "built_at": BUILT}


@pytest.fixture
def served(world, monkeypatch):  # noqa: F811
    """GET /growth/board and POST /growth/refresh over a stored doc the test can change; the wall clock at NOW."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    fill(world)
    state = {"doc": board()}
    monkeypatch.setattr(T, "board", lambda: copy.deepcopy(state["doc"]))
    monkeypatch.setattr(T, "build", lambda limit=0: copy.deepcopy(state["doc"]))

    class _Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)
    monkeypatch.setattr(SV, "datetime", _Now)
    app = FastAPI()
    app.include_router(G.router)
    state["get"] = lambda: TestClient(app).get("/growth/board")
    state["post"] = lambda: TestClient(app).post("/growth/refresh")
    return state


def test_all_41_members_are_represented_and_each_unreadable_one_says_why(served):
    p = served["get"]().json()
    assert len(p["rows"]) == 41 and [r["symbol"] for r in p["rows"]] == MEMBERS
    b = block(p)
    check_shape(b)
    assert len(b["reads"]) == 41 and set(b["reads"]) == set(MEMBERS) and b["as_of"] == "2026-12-29"
    text = {s: b["reads"][s]["text"] for s in MEMBERS if b["reads"][s]["state"] != "ok"}
    assert text == {NO_BARS: "unavailable · 0 of 21 bars", SHORT: "unavailable · 18 of 21 bars",
                    EARLY: "unavailable · bar saved 11:08", NO_VOL: "unavailable", "GX29": "unavailable · last bar 12-28",
                    "GX31": "unavailable · last bar 12-28", "GX37": "unavailable · last bar 12-04"}
    assert "no volume on the 12-29 bar" in b["reads"][NO_VOL]["title"]
    assert b["counts"]["by_reason"] == {"short": 2, "stale_bars": 3, "partial_bar": 1, "no_volume": 1}
    assert b["counts"]["listed"] == 41 and b["counts"]["read"] == 34
    line = [ln for ln in b["lines"] if "could not be read" in ln][0]
    assert line.startswith("7 of the 41 names could not be read: 2 with under 21 bars; 3 whose last stored bar is not 12-29")
    assert [s["section"] for s in b["crossed"]] == ["all"]


def test_the_rows_and_the_rest_of_the_payload_are_unchanged(served):
    got = served["get"]().json()
    plain = json.loads(json.dumps(G._board_payload(), allow_nan=False))
    assert "rvol" not in plain and {k: v for k, v in got.items() if k != "rvol"} == plain
    assert json.dumps(got["rows"]) == json.dumps(plain["rows"])
    again = served["post"]().json()
    assert again["rvol"] == got["rvol"] and again["rows"] == got["rows"]


def test_membership_follows_the_stored_board(served, world):  # noqa: F811
    assert set(block(served["get"]().json())["reads"]) == set(MEMBERS)
    world.put("NEWA", mk({-1: (100, 104, 99, 103.9, 3 * V0)}), AT_1630)
    world.put("NEWB", mk(QUIET, n=19), AT_1630)
    now = ["NEWA"] + MEMBERS[2:] + ["NEWB"]
    served["doc"] = board(now, built="2027-01-03T15:03:00+00:00")
    b = block(served["get"]().json())
    assert set(b["reads"]) == set(now) and MEMBERS[0] not in json.dumps(b)
    assert b["reads"]["NEWA"]["rvol"] == 3.0 and b["reads"]["NEWB"]["text"] == "unavailable · 19 of 21 bars"


def test_the_read_is_taken_again_after_the_hour(world, monkeypatch):  # noqa: F811
    c = _clock(monkeypatch)
    p = fixture_board(world)
    SV.attach("growth", p, now=GROWTH_NOW)
    c.t += FAL.MEMO_TTL_SEC - 1
    SV.attach("growth", p, now=GROWTH_NOW)
    assert world.reads_of("bars") == 1
    c.t += 1
    SV.attach("growth", p, now=GROWTH_NOW)
    assert world.reads_of("bars") == 2
    SV.attach("growth", p, now=datetime(2026, 12, 29, 20, 0, tzinfo=BR.ET))                # the session rolled
    assert world.reads_of("bars") == 3


def test_the_last_good_reads_stand_while_the_hourly_refresh_fails(world, monkeypatch):  # noqa: F811
    c = _clock(monkeypatch)
    p = fixture_board(world)
    good = SV.attach("growth", p, now=GROWTH_NOW)
    c.t += FAL.MEMO_TTL_SEC
    real = SRC.frames
    monkeypatch.setattr(SRC, "frames", lambda b, s: (_ for _ in ()).throw(RuntimeError("mongo down")))
    assert SV.attach("growth", p, now=GROWTH_NOW) == good == SV.attach("growth", p, now=GROWTH_NOW)
    # NEGATIVE: never for another close
    assert SV.attach("growth", p, now=NOW)["rvol"] == dict(ERR, board="growth")
    monkeypatch.setattr(SRC, "frames", real)
    c.t += FAL.FAIL_RETRY_SEC
    n = world.reads_of("bars")
    assert SV.attach("growth", p, now=GROWTH_NOW) == good and world.reads_of("bars") == n + 1


def test_a_half_day_before_is_said_beside_the_mark(world):  # noqa: F811
    b = block(SV.attach("growth", fixture_board(world), now=GROWTH_NOW))
    assert (b["as_of"], b["prior_as_of"]) == ("2026-12-28", "2026-12-24")
    r = b["reads"]["GCROSS"]
    assert r["crossed"] is True and r["half_text"] == "12-24 was a half day" and "12-24 was a half day." in r["title"]
    assert b["counts"]["half_day_prior"] == 2 and r["minute_text"] == "20 of 20"
    assert b["intraday"]["full"] == 1


@pytest.mark.parametrize("p", [{}, {"rows": []}, {"rows": None}, {"rows": "x"}, {"n": 0}])
def test_NEGATIVE_an_empty_board_comes_back_untouched(world, p):  # noqa: F811
    assert SV.attach("growth", p, now=NOW) is p and world.calls == []


def test_NEGATIVE_a_read_that_raises_leaves_the_table(served, monkeypatch):
    monkeypatch.setattr(SRC, "frames", lambda b, s: (_ for _ in ()).throw(RuntimeError("mongo down")))
    for call in ("get", "post"):
        r = served[call]()
        assert r.status_code == 200 and len(r.json()["rows"]) == 41 and r.json()["rvol"] == dict(ERR, board="growth")


def test_the_long_term_page_reads_a_board_without_the_block(served):
    assert "rvol" not in G._board_payload()
    assert all("rvol" not in r for r in G._board_payload()["rows"])
    assert BT.session_days(AS_OF, 1) == [AS_OF]
