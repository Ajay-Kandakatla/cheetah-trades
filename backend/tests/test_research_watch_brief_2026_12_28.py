"""🔬 Research Watch List: the roster for Dot's read-only MCP, built and not registered (build spec 2026-12-28 §3.6, package R2).

Dot, for Ajay, 2026-12-28: "Design efficient read-only retrieval for Dot". One row per name, the same labels as the tab, pages under
the MCP's own size limit, no news claim, no history, no archived pin. The stores and the guards are the tab test's.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from analyst_targets import read as R
from chart_maps import news_fud
from mcp_rs import envelope as E
from mcp_rs import lists as L
from mcp_rs import paging as PG
from research_watch import brief as B
from research_watch import store
from tests.test_analyst_targets_tab_2026_12_27 import BANNED, CHECKED, NOW, OWNER, World, _guards, env  # noqa: F401
from tests.test_research_watch_tab_2026_12_28 import (ADDED, SCAN_AT, archive_scan, bind, crowd, group, keys_of, name, one, pin,  # noqa: F401
                                                      roster_world, served, strings, worst_world)


def ask(limit=20, body=None):
    out = B.read_board(R.handle(), NOW, limit, body)
    json.dumps(E.scrub(out), allow_nan=False)
    return out


def follow(limit=20):
    """Every page: [the answer], read with the cursor the page before it gave."""
    out, body = [], None
    while True:
        p = ask(limit, body)
        out.append(p)
        cursor = p["data"]["page"]["next_cursor"]
        if not cursor:
            return out
        body = PG.decode(L.TOOL, {"board": B.BOARD}, cursor)


def test_one_row_per_name_with_its_groups_inside(bind):
    bind(roster_world())
    p = ask()
    rows = p["data"]["rows"]
    assert p["status"] == "ok" and [r["symbol"] for r in rows] == ["ZZOK", "ZZWEA", "ZZETF", "ZZHI", "ZZNO"], "no archived name"
    ok = rows[0]
    assert ok["groups"] == [{"key": "c_top", "label": "Dec 26 cohort"}, {"key": "beta", "label": "Beta theme"}]
    assert ok["reason"] == "To look at again" and ok["other_reasons_n"] == 1 and ok["added"] == "2026-12-27"
    assert ok["review"] == {"day": "2026-12-26", "note": "newer look"} and [f["key"] for f in ok["flags"]] == ["discount_20"]
    assert ok["price"] == {"value": 4.54, "day": "2026-12-24"} and ok["cap"] == {"value": 564_600_000, "day": "2026-11-09"}
    assert ok["adr"] == {"tab": 9.24, "tab_day": "2026-12-21", "bars": 8.47, "bars_day": "2026-12-24"}
    assert ok["sales"] == {"state": "pass", "score": 100, "day": "2026-12-26", "weak_base": False}
    assert ok["target"]["mean"] == 16.25 and ok["target"]["copy_day"] == "2026-12-25" and ok["target"]["discount_text"] == "72.1% below"
    assert "coverage unknown" in ok["target"]["coverage"] and "not proof" in ok["target"]["split_basis"]
    assert ok["chart_text"] == "Stage 2, RS rank 88, scan of 2026-12-26" and ok["risk_line"]
    assert p["data"]["archived_n"] == 1 and p["coverage"] == {"names_n": 5, "pins_n": 6, "archived_n": 1}


def test_now_and_strict_are_the_tabs_own(bind):
    bind(roster_world())
    tab = {r["symbol"]: r for key in ("c_top", "beta") for r in served(group=key)["list"]["rows"]}
    for r in ask()["data"]["rows"]:
        t = tab[r["symbol"]]
        assert r["now"] == {"state": t["now"]["state"], "text": t["now"]["text"], "days": t["now"]["days_text"]}
        assert r["strict"] == t["strict"] and r["sales"]["weak_base"] is t["now"]["weak_base"] and r["chart_text"] == t["chart"]["text"]
    weak = next(r for r in ask()["data"]["rows"] if r["symbol"] == "ZZWEA")
    assert weak["sales"]["weak_base"] is True and weak["now"]["text"].endswith(" · weak revenue base")


def test_an_unknown_ticker_is_all_unknown_and_each_null_has_a_reason(bind):
    bind(roster_world())
    p = ask()
    r = p["data"]["rows"][-1]
    assert r["symbol"] == "ZZNO" and r["now"]["state"] == "unknown" and r["listing"].endswith("No listing found.")
    assert r["price"] == {"value": None, "day": None} and r["sales"]["score"] is None and r["sales"]["weak_base"] is None
    nulls = {f"rows[].{k}" if not isinstance(v, dict) else f"rows[].{k}.{x}" for k, v in r.items()
             for x in ([None] if not isinstance(v, dict) else [x for x in v if v[x] is None]) if v is None or isinstance(v, dict)}
    assert nulls <= set(p["null_reasons"]) and L.GENERIC_NULL not in p["null_reasons"].values()


def test_a_note_on_a_known_name_is_kept(bind):
    w = bind(World())
    group(w, "alpha")
    name(w, "ZZM-A")
    pin(w, "alpha", "ZZM-A", asked="ZZM", listing_note="Class A; asked as ZZM")
    archive_scan(w)
    assert ask()["data"]["rows"][0]["listing"] == "On file, exchange code NMS. Class A; asked as ZZM"


@pytest.mark.parametrize("limit", [1, 7, 20, 200])
def test_the_pages_join_and_stay_under_the_mcp_limit(bind, limit):
    bind(crowd(30))
    pages = follow(limit)
    assert [r["symbol"] for p in pages for r in p["data"]["rows"]] == [f"ZZ{i:03d}" for i in range(30)]
    assert all(E.size_of(p["data"]) <= E.DATA_CAP_BYTES and len(p["data"]["rows"]) <= limit for p in pages)


def test_the_worst_roster_is_under_the_limit_too(bind):
    bind(worst_world())
    pages = follow(200)
    sizes = [E.size_of(p["data"]) for p in pages]
    assert max(sizes) <= E.DATA_CAP_BYTES and max(sizes) > E.DATA_CAP_BYTES / 2, "not vacuous"
    assert sum(len(p["data"]["rows"]) for p in pages) == store.SYMBOLS_MAX


def expired(body):
    with pytest.raises(PG.CursorError) as e:
        ask(2, body)
    return e.value.code == "cursor_expired"


def test_a_changed_roster_or_a_new_scan_expires_the_cursor(bind):
    w = bind(crowd(5))
    body = PG.decode(L.TOOL, {"board": B.BOARD}, ask(2)["data"]["page"]["next_cursor"])
    assert [r["symbol"] for r in ask(2, body)["data"]["rows"]] == ["ZZ002", "ZZ003"]
    doc = w.db[store.PINS_COLL].docs["alpha|ZZ004"]
    doc["updated_at"] = ADDED + timedelta(minutes=1)
    assert expired(body)
    doc["updated_at"] = ADDED
    archive_scan(w, run="next", at=SCAN_AT + 60)
    assert expired(body)
    del w.db["scan_runs"].docs["next"]
    assert ask(2, body)["status"] == "ok"
    for d in w.db[store.PINS_COLL].docs.values():
        d["status"] = "archived"
    assert expired(body)


def test_nothing_pinned_is_no_data_and_a_dead_store_is_a_fault(bind):
    w = bind(World())
    p = ask()
    assert p["status"] == "no_data" and p["notes"] == ["nothing is pinned yet"] and p["data"]["rows"] == [] and p["error"] is None
    group(w, "alpha")
    pin(w, "alpha", "ZZOLD", status="archived", archived_at=datetime(2026, 12, 27))
    p = ask()
    assert p["status"] == "no_data" and p["notes"] == ["every pin is archived"] and p["data"]["archived_n"] == 1
    for coll in (store.PINS_COLL, store.GROUPS_COLL):
        w.db.down(coll)
        p = ask()
        assert p["status"] == "fault" and p["error"]["code"] == "source_fault" and "does not mean that the list is empty" in p["error"]["message"]
        w.db.down(coll, up=True)


def test_NEG_a_market_store_that_is_down_is_a_fault_not_a_short_list(bind):
    w = bind(crowd(3))
    w.db.down(R.PRICE_COLL)
    assert ask()["status"] == "fault"


def test_without_a_scan_the_freshness_says_so(bind):
    w = bind(crowd(2))
    w.db["scan_runs"].docs["run-new"]["analyzed"] = 9
    p = ask()
    assert p["freshness"]["scan_generated_at"] is None and p["null_reasons"]["freshness.scan_generated_at"] == "no complete SEPA scan on file"
    assert {r["now"]["state"] for r in p["data"]["rows"]} == {"unknown"}


def test_NEG_a_scan_stamped_in_the_future_is_no_pass_for_dot(bind):
    w = bind(one())
    archive_scan(w, at=int((NOW + timedelta(days=2)).timestamp()))
    p = ask()
    r = p["data"]["rows"][0]
    assert r["now"]["state"] == r["strict"]["group"] == "unknown" and r["sales"]["state"] != "pass"
    assert r["sales"]["score"] is None and r["sales"]["weak_base"] is None and p["freshness"]["scan_generated_at"] is None
    archive_scan(w, run="older")
    r = ask()["data"]["rows"][0]
    assert r["now"]["state"] == r["strict"]["group"] == "met" and r["sales"]["day"] == "2026-12-26", "the older complete one is used"


def test_NEG_no_claim_no_history_no_banned_word_no_trading_key(bind):
    w = bind(roster_world())
    w.db.add(news_fud.COLLECTION, _id="r1", run_id="r1", date="2026-12-21", written_at_epoch=5.0, claims=[
        {"id": "c1", "order": 1, "title": "Export ban", "label": "FUD", "md": "x", "exposed": [{"symbol": "ZZOK", "direction": "hit"}]}])
    p = ask()
    text = json.dumps(p, ensure_ascii=False)
    assert w.db[news_fud.COLLECTION].read_calls == [] and "Export ban" not in text and "ZZOLD" not in text and OWNER not in text
    assert not any(BANNED.search(s) or CHECKED.search(s) for s in strings(p))
    assert not {k for k in keys_of(p["data"]) if any(x in k.lower() for x in ("fud", "claim", "history", "pivot", "stop", "entry", "position", "email"))}
    assert w.db.write_calls() == [] and R.handle().current_log().refused == []
