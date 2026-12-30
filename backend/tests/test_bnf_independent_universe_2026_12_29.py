"""BNF universe and recovered display: independent of SEPA; read-only."""
from datetime import date

import pandas as pd
import pytest

from chart_maps import bnf_dip_tab as BT
from chart_maps import bnf_universe as BU
from tests.test_bnf_dip_2026_12_10 import _dip_frame, _flat_frame, _frame, _days, SESSION, PREV


def test_stock_only_source_excludes_unknown_funds_warrants_conflicts():
    rows, coverage = BU.classify(["STRO", "DFH", "TE", "UVIX", "UVXY", "PDBC", "WRNT", "UNKNOWN", "CONFLICT"],
        {"pairs": [["STRO", "CS"], ["DFH", "ADRC"], ["TE", "CS"], ["UVIX", "ETF"], ["UVXY", "ETF"],
                   ["PDBC", "ETF"], ["WRNT", "WARRANT"], ["CONFLICT", "CS"], ["CONFLICT", "ETF"],
                   ["NOHISTORY", "CS"]], "as_of": "2026-12-29", "complete": True})
    assert set(rows) == {"STRO", "DFH", "TE"}
    assert rows["DFH"]["instrument_type"] == "ADRC"
    assert coverage == {"cached_symbols": 9, "eligible": 3, "excluded_type": 4,
                        "unknown_type": 2, "reference_without_cache": 1,
                        "type_as_of": "2026-12-29", "type_complete": True}
    with pytest.raises(RuntimeError, match="reference"):
        BU.classify(["UVIX"], {})
    with pytest.raises(RuntimeError, match="price cache"):
        BU.classify([], {"pairs": [["STRO", "CS"]]})


def _recovered_frame(days_since=1):
    dates = _days(60)
    dip_idx = len(dates) - days_since - 1
    f = _flat_frame(base=100, n=len(dates))
    f.iloc[dip_idx] = [69, 70, 66, 69, 3e6]
    return f


def test_broad_source_keeps_omitted_thin_low_price_names_and_recovered_watch(monkeypatch):
    names = ["STRO", "TE", "REC", "OLDREC", "MISSING", "STALE", "FUND", "UNK"]
    rows, coverage = BU.classify(names, {"pairs": [[s, "CS"] for s in names[:6]] + [["FUND", "ETF"]],
                                        "as_of": "2026-12-09", "complete": True})
    frames = {"STRO": _dip_frame(dev=-0.3, volx=1.0, vol0=1e4),
              "TE": _dip_frame(dev=-0.3, base=0.8, vol0=2e6), "REC": _recovered_frame(),
              "OLDREC": _recovered_frame(BT.RECOVERY_SESSIONS+1),
              "STALE": _dip_frame(end=BT.KL.prev_market_day(PREV)), "FUND": _dip_frame()}
    monkeypatch.setattr(BT, "_scan_source", lambda: {"all_results": list(rows.values()), "bnf_coverage": coverage})
    calls = []
    monkeypatch.setattr(BT, "_frames_source", lambda chunk: calls.append(list(chunk)) or {s: frames[s] for s in chunk if s in frames})
    entry = BT.build(SESSION)
    v = BT.view(entry)
    by = {r["symbol"]: r for r in v["rows"]}
    assert set(by) == {"STRO", "TE", "REC"}
    assert set(sum(calls, [])) == set(rows)
    assert by["STRO"]["section"] == "watch" and by["STRO"]["liquid"] is False
    assert by["TE"]["section"] == "signal" and by["TE"]["close"] < 1
    assert by["REC"]["section"] == BT.RECOVERED and by["REC"]["entry"] is None
    assert by["REC"]["last_dip_as_of"] == _days(60)[-2].isoformat()
    assert by["REC"]["last_dip_dev_pct"] <= -BT.BD.DEV_MIN_PCT
    assert v["counts"]["recovered"] == 1 and v["counts"]["no_bars"] == 1 and v["counts"]["stale"] == 1
    assert v["coverage"] == coverage and "Independent cache:" in v["lines"]["data"][0]
    assert "expanded cached stock universe" in v["lines"]["honesty"]
    assert all(not r["is_etf"] for r in v["rows"])
    assert BT.SECTIONS == ("signal", "watch")


def test_recovered_window_uses_real_market_session_dates_not_number_of_cached_bars():
    edge = BT.read_one("A", _recovered_frame(BT.RECOVERY_SESSIONS), SESSION)
    expired = BT.read_one("A", _recovered_frame(BT.RECOVERY_SESSIONS+1), SESSION)
    assert edge["recovered"] is not None and expired["recovered"] is None
    # A missing intervening date cannot make an old dip recent.
    gappy = _recovered_frame(BT.RECOVERY_SESSIONS+1).drop(_days(60)[-3])
    assert BT.read_one("A", gappy, SESSION)["recovered"] is None


def test_source_only_read_functions_no_provider_no_index(monkeypatch):
    class ReadOnly:
        def __init__(self):
            self.calls = []
        def find_one(self, q, projection):
            self.calls.append(("find_one", q))
            return {"pairs": [["STRO","CS"], ["UVIX","ETF"]], "as_of": "2026-12-09", "complete": True}
        def distinct(self, field):
            self.calls.append(("distinct", field))
            return ["STRO","UVIX"]
        def find(self, q, projection):
            self.calls.append(("find", q))
            return [{"symbol":"STRO","bars":[{"date":"2026-12-08","open":1,"high":1.2,"low":.9,"close":1.1,"volume":100}]}]
    ro = ReadOnly()
    class Client:
        def __enter__(self): return self
        def __exit__(self, *_): return None
        def __getitem__(self, key):
            return {BU.TYPE_COLLECTION:ro, BU.PRICE_COLLECTION:ro}
    monkeypatch.setattr(BU, "_client", Client)
    payload = BU.scan_source()
    assert [r["symbol"] for r in payload["all_results"]] == ["STRO"]
    assert list(BU.frames_source(["STRO"])) == ["STRO"]
    assert [c[0] for c in ro.calls] == ["find_one", "distinct", "find"]


def test_cache_key_independent_of_sepa_generation(monkeypatch):
    before = BT._cache_key()
    monkeypatch.setattr(BT.FAL, "_scan_key", lambda: "different-sepa-generation")
    assert BT._cache_key() == before


def test_old_study_dump_retains_original_sepa_population(monkeypatch, tmp_path):
    from scripts import bnf_25dma_quick_study as study
    monkeypatch.setattr(study.OT, "_scan_source", lambda: {"all_results":[{"symbol":"OLDSEPA"}]})
    monkeypatch.setattr(study.OT, "_frames_source", lambda s: {t: _dip_frame() for t in s})
    monkeypatch.setattr(BT, "_scan_source", lambda: {"all_results":[{"symbol":"BROADER"}]})
    got = study.dump(tmp_path / "synthetic.pkl")
    assert set(got["frames"]) == {"OLDSEPA"} and got["universe_n"] == 1
