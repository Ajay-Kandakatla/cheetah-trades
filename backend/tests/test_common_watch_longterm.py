"""Owner-only Common Watch research previews, fixtures only; no Mongo or providers."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from common_watch import build as B, constants as CC
from common_watch.adapters import growth, long_term

NOW = datetime(2026, 12, 28, 11, tzinfo=ZoneInfo("America/New_York"))

def test_growth_source_order_and_no_top():
    data = {"built_at": datetime(2026, 12, 27, 22, tzinfo=timezone.utc), "rows": [
        {"symbol": sym, "sales_growth_pct": 1000-i, "q_eps_growth_pct": 200, "warnings": ["thin tape"]}
        for i, sym in enumerate(("AAA", "BBB", "CCC", "DDD", "EEE", "FFF"))]}
    j = growth.judge(growth.read(NOW, lambda: data), NOW)
    out = B._source(CC.GROWTH, j, NOW)
    assert out["status"] == "last_session"
    assert [r["symbol"] for r in out["cards"]] == ["AAA", "BBB", "CCC", "DDD", "EEE"]
    assert out["list_total"] == 6 and not out["top"]["can_hold"]
    assert all(r["state"] == "watching" and not r["is_top"] and r["trigger"] is None for r in out["cards"])
    assert out["cards"][0]["chart"]["url"] == "/sepa/AAA?tab=analysis"

def test_missing_and_stale_growth():
    assert growth.judge({"built_at": None, "rows": []}, NOW)["status"] == "no_data"
    j = growth.judge({"built_at": datetime(2026, 12, 1, tzinfo=timezone.utc), "rows": [{"symbol": "AAA"}]}, NOW)
    assert j["status"] == "stale" and j["rows"][0]["state_label"] == "Stale growth watch"

def test_weekly_preview_from_actual_categories(monkeypatch):
    monkeypatch.setattr(long_term, "expected_session", lambda now: datetime(2026, 12, 24).date())
    data = {"state": "ready", "as_of": {"session": "2026-12-24"}, "categories": [
        {"key": "s2_growth", "label": "Stage 2", "top": [{"symbol": "AAA", "rank_text": "top sales"}, {"symbol": "CCC"}]},
        {"key": "quality", "label": "Quality", "top": [{"symbol": "BBB"}, {"symbol": "AAA"}]},
        {"key": "pankaj", "label": "Zones", "top": []}],
        "zones": {"at_zone": [{"symbol": "DDD", "zone_text": "source zone"}]}}
    j = long_term.judge(long_term.read(NOW, lambda now: data), NOW)
    out = B._source(CC.LONG_TERM, j, NOW)
    assert [r["symbol"] for r in out["cards"]] == ["AAA", "BBB", "DDD", "CCC"]
    assert out["cards"][0]["setup_words"] == "Stage 2"
    assert out["cards"][0]["also_setups"][0]["setup_words"] == "Quality"
    assert not out["top"]["can_hold"] and all(r["state"] == "watching" for r in out["cards"])
    assert "source zone" in out["cards"][2]["plan_note"]

def test_seed_only_is_no_data():
    j = long_term.judge({"state": "seed_only", "as_of": {"session": "2026-11-12"}, "rows": []}, NOW)
    assert j["status"] == "no_data" and not j["rows"]
