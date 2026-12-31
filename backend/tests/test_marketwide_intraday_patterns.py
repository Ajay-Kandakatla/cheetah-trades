from datetime import datetime, timezone
from types import SimpleNamespace

from chart_maps.gajjala import detectors as D
from tests.fixtures.gajjala import detector_frames as FX
from patterns import intraday as I


def test_reversal_independent_float_opt_out_preserves_geometry():
    f = FX.rs_frame()
    expected = D.reversal_squeeze(f, float_read=FX.float_read(5_000_000))
    assert expected["state"] in ("aplus", "triggered")
    assert D.reversal_squeeze(f, float_read=None)["state"] == "none"
    assert D.reversal_squeeze(f, float_read=FX.float_read(1_000_000_000))["state"] == "none"
    assert D.reversal_squeeze(f, float_binding=False) == expected
    # Removing float eligibility is not removing the pattern's own geometry.
    quiet = FX.frame([FX.quiet(10.0)] * 8)
    assert D.reversal_squeeze(quiet, float_binding=False)["state"] == "none"


def test_geometry_only_rows_do_not_claim_a_plus():
    f = FX.rs_frame()
    ff = SimpleNamespace(symbol="LARGE", f5=f, f15=None, minutes5=None, minutes15=None,
                         frame=lambda tf: f)
    rows = I.read_patterns(ff)
    squeeze = next(x for x in rows if x["setup"] == "reversal_squeeze")
    assert squeeze["status"] == "breakout"
    assert squeeze["trigger"] > squeeze["stop"]
    assert squeeze["symbol"] == "LARGE"
    assert squeeze["bar_as_of"] == f.t[-1]


def test_universe_uses_all_classified_stocks_not_list_filters(monkeypatch):
    from chart_maps.gajjala import store
    monkeypatch.setattr(store, "default", lambda: SimpleNamespace(types_map=lambda: {
        "as_of": "2026-12-30", "complete": True,
        "pairs": [["A", "CS"], ["B", "ADRC"], ["UVIX", "ETF"], ["UNIT", "UNIT"]]}))
    assert I.universe(datetime(2026, 12, 30).date()) == ["A", "B"]


def test_incomplete_reference_fails_closed(monkeypatch):
    import pytest
    from chart_maps.gajjala import store, scanner
    monkeypatch.setattr(store, "default", lambda: SimpleNamespace(types_map=lambda: {}))
    monkeypatch.setattr(scanner, "fetch_type_map", lambda: ({"A": "CS"}, False, 2))
    with pytest.raises(RuntimeError, match="incomplete"):
        I.universe(datetime(2026, 12, 30).date())


def test_batches_attempt_every_stock_no_eligibility():
    symbols = [f"STK{i}" for i in range(I.BATCH_SIZE * 2 + 1)]
    result = list(I.batches(symbols, None, None, reader=lambda s, *_: {"symbol": s, "coverage": "read"}))
    assert [r["symbol"] for batch in result for r in batch] == symbols


def test_session_before_premarket_and_holiday_uses_last_market_day():
    assert str(I.session_for(datetime(2026, 12, 31, 7, tzinfo=timezone.utc))) == "2026-12-30"
    assert str(I.session_for(datetime(2027, 1, 1, 17, tzinfo=timezone.utc))) == "2026-12-31"


def test_chart_timeframes_are_closed_and_ema50_aligned():
    from chart_maps.gajjala import bars
    from tests.test_gajjala_bars import raw_day, et, S, PREV
    f = bars.build_frames("A", S, et(10, 7), raw_day(PREV), raw_day(S), rules=I.RULES)
    out = I.chart_payload(f)
    assert set(out) == {"1m", "5m", "15m"}
    assert out["5m"]["bars"][-1]["t"] == "2026-10-13 10:05"
    for payload in out.values():
        assert {c["tone"] for c in payload["curves"]} >= {"ema9", "ema21", "ema50"}
        assert all(len(c["values"]) == len(payload["bars"]) for c in payload["curves"])


def test_job_stores_hits_and_reports_failed_coverage(monkeypatch):
    from patterns import intraday_job as J
    from unittest.mock import Mock
    state, rows = Mock(), Mock()
    state.find_one.return_value = {"session": "2026-12-30", "as_of": "2026-12-30T20:00:00+00:00"}
    monkeypatch.setattr(J, "collections", lambda: (state, rows))
    monkeypatch.setattr(I, "universe", lambda *_: ["A", "B", "C"])
    monkeypatch.setattr(I, "batches", lambda *_: iter([
        [{"symbol": "A", "coverage": "read", "patterns": [{"setup": "horizontal_fade"}], "charts": {}},
         {"symbol": "B", "coverage": "failed"}, {"symbol": "C", "coverage": "no_bars"}]]))
    J.run("a" * 32)
    assert rows.replace_one.call_count == 1
    updates = [call.args[1]["$set"] for call in state.update_one.call_args_list]
    assert updates[-2]["done"] == 3
    assert updates[-2]["coverage"] == {"read": 1, "failed": 1, "no_bars": 1}
    assert updates[-2]["counts"] == {"horizontal_fade": 1}
    assert updates[-1]["status"] == "partial"


def test_api_denies_non_admin_and_validates_setup(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from patterns import api, intraday_job as J
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.current_user_email] = lambda: "test"
    monkeypatch.setattr(api, "is_admin_email", lambda email: False)
    client = TestClient(app)
    assert client.post("/patterns/intraday/scan").status_code == 403
    assert client.get("/patterns/intraday/results").status_code == 403
    monkeypatch.setattr(api, "is_admin_email", lambda email: True)
    monkeypatch.setattr(J, "start", lambda: {"status": "running"})
    assert client.post("/patterns/intraday/scan").json() == {"status": "running"}
    assert client.get("/patterns/intraday/results?setup=not-a-pattern").status_code == 400
    assert client.get("/patterns/intraday/results?limit=1000").status_code == 400
    monkeypatch.setattr(J, "results", lambda setup, offset, limit: {"results": [], "setup": setup})
    assert client.get("/patterns/intraday/results?setup=reversal_squeeze").json()["setup"] == "reversal_squeeze"
