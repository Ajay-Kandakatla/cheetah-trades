"""Backend-suite refix (2026-12-14) — four pre-existing failures, none from the Stock Fessor commit.

1. L2 lean fence: frontend/src/lib/newFeatures.ts named the lean identifiers in a comment (since 62c7c455). The comment
   was reworded; here the fence is pinned to bite on a comment in newFeatures.ts too (no comment exemption).
2. ATH 02f, 3. live-card C2, 4. Reg SHO route: each read the WALL clock. The original tests now pin their own clock;
   here the wall-clock outcome each one tripped on is pinned as the honest answer it is (NEGATIVE cases), so a later
   "fix" that silences the clock-dependent branch bites.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import tests.test_ath_tab as ATT
import tests.test_chart_maps_live_card as LCT
import tests.test_depth_lean_pins_2026_12_08 as LP
import tests.test_reg_sho_closeout_day_2026_11_24 as RCT
from chart_maps import ath_history as AH
from chart_maps import ath_tab as ATH
from chart_maps import live_card as LC
from short_interest import client as SIC
from short_interest import reg_sho as RS

ET = ZoneInfo("America/New_York")


# ── 1. L2: newFeatures.ts is not a lean file, comments included ───────────────────────────────────────────────────
def test_l2_newfeatures_names_no_lean_identifier_today():
    files = LP._walk(LP.FRONTEND_SRC, (".ts", ".tsx"))
    assert "lib/newFeatures.ts" in files and "orderflow-book-lean-2026-12-08" in files["lib/newFeatures.ts"]
    assert not LP.FE_LEAN_RE.search(files["lib/newFeatures.ts"])
    assert "lib/newFeatures.ts" not in LP.l2_offenders(files)


def test_NEGATIVE_l2_a_comment_in_newfeatures_naming_the_lean_bites():
    for snippet in ("// BE orderflow/depth.py book_lean_cell / book_lean_payload\n",
                    "// FE lib/depthLean.ts + DepthLean.tsx\n",
                    "  // docs/orderflow/book_lean.md\n",
                    "/* served as `book_lean` */\n"):
        assert LP.l2_offenders({"lib/newFeatures.ts": snippet}) == ["lib/newFeatures.ts"], snippet
    assert LP.l2_offenders({"lib/newFeatures.ts": "// the book-lean doc; Book lean strip\n"}) == []


# ── 2. ATH: an 'empty' monthly doc is retried once MISS_TTL_SEC has run ───────────────────────────────────────────
def _empty_doc(df):
    return {**ATT._young_doc("NEWX", df, ATT.DAYS[-100][:8] + "01"), "status": "empty"}


def test_ath_empty_doc_inside_the_miss_ttl_reads_empty():
    df = ATT._frame(n=100)
    doc = _empty_doc(df)
    rd = ATH.closed_read("NEWX", df, doc, ATT.DAYS[-100], ATT.SESSION, now_ts=float(doc["fetched_at"]) + 60)
    assert rd["doc_state"] == "empty" and rd["refetch"] is None and not rd["proven"]


def test_NEGATIVE_ath_empty_doc_past_the_miss_ttl_is_retried_never_proven():
    df = ATT._frame(n=100)
    doc = _empty_doc(df)
    later = float(doc["fetched_at"]) + AH.MISS_TTL_SEC
    rd = ATH.closed_read("NEWX", df, doc, ATT.DAYS[-100], ATT.SESSION, now_ts=later)
    assert rd["doc_state"] == "pending" and rd["refetch"] == "retry_empty"
    assert rd["status"] == "history_pending" and not rd["proven"]
    assert AH.needs_fetch(doc, "NEWX", now=later - 1) is None              # one second short: still 'empty'


# ── 3. live card: one symbol faulted, the other served — the footer follows the clock's session ──────────────────
def _flaky_route(monkeypatch, now):
    LCT._wire(monkeypatch, {"XLAB": LCT.RTH_SNAP, "NVDA": LCT.RTH_SNAP},
              {"XLAB": LCT._frame(), "NVDA": LCT._frame()})
    real_bar, real_compose = LC.card_bar, LC.compose

    def flaky(frame, sym, snap):
        if sym == "XLAB":
            raise KeyError("epoch")
        return real_bar(frame, sym, snap)
    monkeypatch.setattr(LC, "card_bar", flaky)
    monkeypatch.setattr(LC, "compose", lambda syms, **kw: real_compose(syms, now=now, **kw))
    r = LCT._client().post("/chart-maps/live", json={"symbols": ["XLAB", "NVDA"]})
    assert r.status_code == 200
    return r.json()


def test_live_card_route_in_rth_claims_live_with_the_pinned_clock(monkeypatch):
    j = _flaky_route(monkeypatch, LCT._at(2026, 9, 3, 14, 0, 30))
    assert list(j["quotes"]) == ["NVDA"] and j["missing"] == ["XLAB"]
    assert j["footer"]["live"] == "live · 14:00:30 ET" and j["session"] == "rth"


def test_NEGATIVE_live_card_route_before_4am_claims_no_live_footer(monkeypatch):
    """03:50 ET (the window the original test failed in): the session is closed, so no "live ·" claim."""
    j = _flaky_route(monkeypatch, LCT._at(2026, 9, 4, 3, 50))
    assert j["session"] == "closed"
    assert j["footer"]["live"] is None
    assert j["faults"] == {"XLAB": LC.SYMBOL_FAULT_TEXT} and j["fault"] is None


# ── 4. Reg SHO: a raising history through the route — the stale tail lands LAST on a late clock ──────────────────
def _route_chip(monkeypatch, now):
    from tests.test_reg_sho_threshold_2026_11_22 import _route_client
    coll, _h, _ = RCT.golden_round()
    monkeypatch.setattr(SIC, "_get_db", lambda: RCT.FakeDB(coll))
    monkeypatch.setattr(RS, "kick_refresh", lambda *a, **k: False)

    def boom(*a, **k):
        raise RuntimeError("synthetic")
    monkeypatch.setattr(RS, "load_history", boom)
    real_payload = RS.payload
    monkeypatch.setattr(RS, "payload", lambda *a, **k: real_payload(*a, **{**k, "now": now}))
    j = _route_client().get("/short-interest/reg-sho?check=AKAN").json()
    assert j != RS.fault_payload() and j["closeout"]["ok"] is False
    return j["items"]["AKAN"]["chip"]


def test_reg_sho_route_at_the_golden_clock_is_not_stale(monkeypatch):
    chip = _route_chip(monkeypatch, RCT.NOW)
    assert chip.endswith("· day count unknown") and RS.STALE_WORD not in chip


def test_NEGATIVE_reg_sho_route_weeks_later_appends_the_stale_tail_last(monkeypatch):
    chip = _route_chip(monkeypatch, datetime(2026, 12, 14, 3, 50, tzinfo=ET))
    assert chip.endswith("· day count unknown" + RS.STALE_WORD)
