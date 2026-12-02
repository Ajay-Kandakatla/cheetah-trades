"""📊 2026-12-02 — Ajay (screenshot of 📋 All strategies): "I need the top list by volume here" + "Highest volume traded
from open is what I want to be on top". all_table.rth_volume_of / vol_order / the served `vol_rank` + default.
Display order only — no gate, count or alert reads it."""
import json
from pathlib import Path

from chart_maps.gajjala import all_table as TBL


def _doc(bars):
    return {"tile": {"bars5": bars}}


def _row(sym, rank, rth, setup="kiss_fly"):
    return {"symbol": sym, "setup": setup, "rank": rank, "rth_volume": rth}


def test_rth_volume_counts_only_regular_session_bars():
    doc = _doc([{"t": "2026-12-02 09:25", "v": 900_000.0, "s": "pre"},
                {"t": "2026-12-02 09:35", "v": 1000.0},
                {"t": "2026-12-02 09:40", "v": 2500.0},
                {"t": "2026-12-02 16:05", "v": 77_000.0, "s": "ah"}])
    assert TBL.rth_volume_of(doc) == 3500.0


def test_NEGATIVE_premarket_only_is_unknown_never_zero():
    assert TBL.rth_volume_of(_doc([{"t": "2026-12-02 08:00", "v": 5e6, "s": "pre"}])) is None
    assert TBL.rth_volume_of({}) is None
    assert TBL.rth_volume_of(None) is None
    assert TBL.rth_volume_of({"tile": {"bars5": "junk"}}) is None


def test_NEGATIVE_prior_tail_and_bad_bars_are_never_counted():
    doc = {"tile": {"bars5": [{"v": 10.0}, {"v": "x"}, {"v": -5.0}, "junk", {"v": None}],
                    "bars5_prior": [{"v": 9e9}]}}
    assert TBL.rth_volume_of(doc) == 10.0
    assert TBL.rth_volume_of({"tile": {"bars1": [{"v": 9e9}]}}) is None       # only the 5-minute frame is read


def test_vol_order_most_first_unknown_after_then_gg_rank():
    rows = [_row("A", 1, 100.0), _row("B", 2, None), _row("C", 3, 5000.0), _row("D", 4, 100.0), _row("E", 5, 0.0)]
    assert [r["symbol"] for r in TBL.vol_order(rows)] == ["C", "A", "D", "E", "B"]
    assert [r["symbol"] for r in rows] == ["A", "B", "C", "D", "E"]           # NEGATIVE: pure — input untouched


def test_NEGATIVE_his_broker_names_stay_last_even_with_the_most_volume():
    rows = [_row("BIG", 1, 9e9), _row("SML", 2, 10.0)]
    assert [r["symbol"] for r in TBL.vol_order(rows, None)] == ["BIG", "SML"]
    assert [r["symbol"] for r in TBL.vol_order(rows, ["BIG"])] == ["SML", "BIG"]


def test_served_words_default_and_rank_keys():
    assert TBL.SORT_DEFAULT == TBL.SORT_VOL
    assert TBL.SORTS[0][0] == TBL.SORT_VOL
    assert TBL.SORT_RANK_KEY == {"gg": "rank", "near": "near_rank", "vol": "vol_rank"}
    assert "09:30" in TBL.VOL_ORDER_TEXT and "pre-market not counted" in TBL.VOL_ORDER_TEXT
    assert "b" + "ounc" not in (TBL.VOL_ORDER_TEXT + TBL.RTH_VOL_TEXT).lower()


def test_golden_rows_carry_the_volume_order():
    b = json.loads(Path(__file__).parent.joinpath("fixtures/gajjala/gg5_board_2026_10_27.json").read_text())
    for mode in ("live", "shadow"):
        t = b[mode]["all_strategies"]["table"]
        ranks = [r["rank"] for r in t["rows"]]
        assert ranks == list(range(1, len(ranks) + 1))                      # NEGATIVE: GG's order untouched
        assert sorted(r["vol_rank"] for r in t["rows"]) == ranks            # a permutation, nothing dropped
        want = [r["symbol"] + r["setup"] for r in TBL.vol_order(t["rows"])]
        got = [r["symbol"] + r["setup"] for r in sorted(t["rows"], key=lambda r: r["vol_rank"])]
        assert got == want
        opts = {o["key"]: o for o in t["sorts"]["options"]}
        assert opts["vol"]["rank_key"] == "vol_rank" and opts["vol"]["text"] == TBL.VOL_ORDER_TEXT
        for r in t["rows"]:
            assert (r["rth_volume"] is None) == (r["rth_volume_text"] is None)
