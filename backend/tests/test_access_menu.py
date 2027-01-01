"""Nav placement — which features land in which header section.

Ajay 2026-08-16: "Can you add the chart map to the header menu please. remove
the research and add it to Tools or something."

Placement is data (`FEATURE_CATALOG[*]["group"]`), so a one-word edit silently
moves a page between the header bar and a dropdown. These tests pin the two he
asked for, plus the invariant that makes the whole menu work: the route is
derived from the feature id, so they cannot drift apart.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from access import store  # noqa: E402


def _entry(fid: str) -> dict:
    return next(e for e in store.FEATURE_CATALOG if e["id"] == fid)


def test_chart_maps_is_in_the_primary_header_bar():
    """Ajay asked for it in the header, not behind the Scanners dropdown."""
    assert _entry("chart-maps")["group"] == "daily"
    assert store._GROUP_TO_SECTION["daily"] == "primary"


def test_research_moved_out_of_the_header_into_tools():
    assert _entry("research")["group"] == "tools"
    assert store._GROUP_TO_SECTION["tools"] == "misc"


def _frontend_src():
    """Locate frontend/src, or None — absent inside the api container, where
    only backend/ is mounted."""
    for parent in Path(__file__).resolve().parents:
        cand = parent / "frontend" / "src"
        if cand.is_dir():
            return cand
    return None


def test_research_has_a_tools_subgroup_so_it_does_not_fall_into_More():
    """NavBar buckets Tools items by TOOLS_SUBGROUP; anything unlisted lands in
    the catch-all 'More'. Research is analysis, so it belongs with Signals."""
    import pytest
    src = _frontend_src()
    if src is None:
        pytest.skip("frontend/ not mounted")
    nav = (src / "components" / "NavBar.tsx").read_text()
    subgroup = nav.split("const TOOLS_SUBGROUP")[1].split("};")[0]
    assert "research: 'Signals'" in subgroup


def test_the_route_equals_the_feature_id():
    """build_menu emits `/{fid}`, so a feature id that does not match its route
    produces a nav link to a 404. Locks both pages Ajay just moved."""
    import inspect
    src = inspect.getsource(store.build_menu)
    assert 'f"/{fid}"' in src, "build_menu no longer derives the route from the id"

    import pytest
    src = _frontend_src()
    if src is None:
        pytest.skip("frontend/ not mounted")
    app = (src / "App.tsx").read_text()
    for fid in ("chart-maps", "research"):
        assert f'path="/{fid}"' in app, f"/{fid} has no route in App.tsx"


def test_moving_a_page_did_not_change_its_grant():
    """Placement is cosmetic — it must not silently revoke access. research keeps
    its original added_in so an owner who already saw it is not re-granted.
    chart-maps was owner-on (added_in 19) until 2026-09-07, when Ajay made it the
    landing page for everyone: default-on, re-added at 24 (test_owner_auto_grant)."""
    cm, rs = _entry("chart-maps"), _entry("research")
    assert cm["added_in"] == 24 and cm["default"] is True
    assert rs["added_in"] == 3 and rs["default"] is False


def test_feature_ids_are_unique():
    ids = [e["id"] for e in store.FEATURE_CATALOG]
    assert len(ids) == len(set(ids))


def test_alerts_page_is_a_tools_feature_owner_on_at_catalog_23():
    """Ajay 2026-09-05: "can I go to a dedicated page to see the list of alerts?"
    Feature id 'alerts' -> route /alerts (build_menu derives it); label carries
    the bell; Tools group; owner-on via added_in == CATALOG_VERSION == 23."""
    e = _entry("alerts")
    assert e["label"] == "🔔 Alerts" and e["group"] == "tools" and e["default"] is False
    assert e["added_in"] == 23 <= store.CATALOG_VERSION
    assert store._GROUP_TO_SECTION["tools"] == "misc"
    eff = store.effective_features({"sepa"}, is_owner=True, seen_version=22)
    assert "alerts" in eff, "an owner who saved before v23 gets the page on next load"
    assert "alerts" not in store.effective_features({"sepa"}, is_owner=False, seen_version=22)


# ── direct Scanners entries (LUK-MODIFIED spec §3, 2026-12-31) ─────────────
LUK_MOD = {"to": "/chart-maps?tab=luk_modified", "label": "LUK-MODIFIED", "feature": "chart-maps"}
INTRADAY = {"to": "/day-trading?view=intraday-patterns", "label": "Intraday Patterns", "feature": "day-trading"}


from access.api import ADMIN_EMAIL as ADMIN  # noqa: E402  (the owner, by name only)


def _menu(monkeypatch, features: set[str], email: str = ADMIN) -> dict:
    """build_menu for the admin, or an invented user, with exactly `features`; no Mongo, no auth."""
    monkeypatch.setattr(store, "get_user_features", lambda _e: set(features))
    monkeypatch.setattr(store, "_house_owner_emails", lambda: [])
    return store.build_menu(email)


def test_the_two_direct_entries_close_the_scanners_section(monkeypatch):
    m = _menu(monkeypatch, {"sepa", "chart-maps", "day-trading"})
    assert m["scanners"] == [{"to": "/sepa", "label": "SEPA", "feature": "sepa"}, LUK_MOD, INTRADAY]


def test_the_generic_pages_keep_their_own_place(monkeypatch):
    m = _menu(monkeypatch, {"chart-maps", "day-trading"})
    assert [i["to"] for i in m["primary"]] == ["/chart-maps"]
    assert [i["to"] for i in m["misc"]] == ["/day-trading"]


def test_each_entry_needs_its_own_parent_feature(monkeypatch):
    assert _menu(monkeypatch, {"chart-maps"})["scanners"] == [LUK_MOD]
    assert _menu(monkeypatch, {"day-trading"})["scanners"] == [INTRADAY]


def test_negative_a_friend_with_both_parent_features_sees_neither(monkeypatch):
    """Both views answer the admin only (403 for anyone else), so nobody else is offered a link to them."""
    m = _menu(monkeypatch, {"sepa", "chart-maps", "day-trading"}, "friend@example.com")
    assert m["scanners"] == [{"to": "/sepa", "label": "SEPA", "feature": "sepa"}] and m["is_admin"] is False
    assert [i["to"] for i in m["primary"] + m["misc"]] == ["/chart-maps", "/day-trading"], "the pages themselves stay"


def test_negative_no_parent_feature_no_entry_even_for_the_admin(monkeypatch):
    for email in ("friend@example.com", ADMIN):
        m = _menu(monkeypatch, {"sepa", "patterns", "food"}, email)
        tos = [i["to"] for sec in ("primary", "scanners", "misc", "profile", "admin") for i in m[sec]]
        assert not [t for t in tos if "luk_modified" in t or "intraday-patterns" in t]


def test_the_direct_entries_are_not_catalog_features():
    """No new grant: a feature id with a query string could never be a route."""
    assert not [i for i in store.ALL_FEATURE_IDS if "luk" in i or "intraday" in i]
    assert {i["feature"] for i in store._DIRECT_SCANNER_ITEMS} <= store.ALL_FEATURE_IDS


def test_the_menu_hands_out_copies(monkeypatch):
    _menu(monkeypatch, {"chart-maps"})["scanners"][0]["label"] = "changed"
    assert _menu(monkeypatch, {"chart-maps"})["scanners"] == [LUK_MOD]


def test_the_direct_entries_land_on_a_real_tab_and_view():
    import pytest
    src = _frontend_src()
    if src is None:
        pytest.skip("frontend/ not mounted")
    assert "'luk_modified'" in (src / "lib" / "chartMaps.ts").read_text(encoding="utf-8")
    assert "params.get('view') === 'intraday-patterns'" in (src / "pages" / "DayTrading.tsx").read_text(encoding="utf-8")
