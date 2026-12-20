"""📅 Long Term (2026-11-12) — served words: no trading verbs (one allowed sentence), never the
house's banned rebound word, no attribution words anywhere, numbers from engine dicts."""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from long_term_list import constants as C
from long_term_list import criteria as CR
from long_term_list import payload as P
from long_term_list import seed as SD
from long_term_list import words as W

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FIX = Path(__file__).parent / "fixtures" / "long_term_list"
BANNED = re.compile(r"\b(buy|buying|bought|sell|selling|sold|entry|entries|exit|exits)\b", re.I)
REBOUND = re.compile("bou" + "nce", re.I)
ATTRIBUTION = re.compile("|".join(["g" + "hee", "jhun" + "jhunwala", "junjun" + "wala", "big " + "bull"]), re.I)


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


def _served():
    seed = SD.load()
    base = json.loads((FIX / "baseline_mini.json").read_text(encoding="utf-8"))
    runs = json.loads((FIX / "runs_w46_w47.json").read_text(encoding="utf-8"))
    fwd = json.loads((FIX / "forward_w47.json").read_text(encoding="utf-8"))
    zones = {"TSM": {"close": 405.49, "date": "2026-11-20"}, "INTU": {"close": 340.17, "date": "2026-11-20"}}
    out = list(_strings(P.build_payload(seed, base, runs, fwd, zones, now=dt.datetime(2026, 11, 20, 18), owner=True)))
    out += list(_strings(P.build_payload(seed, base, [], [], zones, now=dt.datetime(2026, 11, 12, 22), owner=True)))
    out += list(_strings(P.build_payload(seed, base, [], [], zones, now=None, owner=False)))
    out += list(_strings(W.rules_lines(include_pankaj=True)))
    out += [v for k, v in vars(W).items() if k.isupper() and isinstance(v, str)]
    out += [W.caveat(c) for c in C.CATEGORY_KEYS] + [W.criteria_text(c) for c in C.CATEGORY_KEYS]
    out += [W.stage_drop_text("X", 4, None, "2026-11-12"), W.sales_drop_text("X", "strong", "declining", -3.0, "q"),
            W.fundamental_text("X", "hot", ["a"]), W.started_moving_text("X"), W.absent_text("X", ["scan"]),
            W.top_new_text("hot", ["X"]), W.digest_title("d", 1, 2, 3), W.more_text(3), W.pushed_text(),
            W.forward_too_early(3, "2026-11-13", 74), W.forward_counts(1, 2, 3, "b"), W.seed_only_status("d"),
            W.next_run_text(dt.date(2026, 11, 13)), W.zones_strip_title("2026-11-13"), W.TOP_PENDING_TEXT,
            W.forward_line("b", 22, 1.0, [0.5, 1.5], 74, 0.2, [-1.0, 1.0], 70.0, 0.3, 0.4)]
    out += _zone_served()
    for cat, kinds in CR.LEG_KINDS.items():
        for key in kinds:
            for v in (None, True, False, 1.5, -2.0, "strong", {"tier": "steady", "accelerating": True},
                      {"score": 75.0, "ranked": True}):
                out.append(W.leg_text(cat, key, v))
    return out


def _zone_served():
    """2026-11-12 (pkzone spec §3.6): every 🔔 sentence — a live-state payload with a stale line and one log row per
    blocked-push reason, the push body, the rules line and each helper's branches."""
    from long_term_list import zone_watch as ZW
    seed = SD.load()
    ent = SD.pankaj_entries(seed)["TSM"]
    session = "2026-11-17"
    reaches, results = {}, {}
    for i, (why, state) in enumerate([(k, None) for k in W.ZONE_LOG_NOT_SENT] + [(None, k) for k in W.ZONE_RESULT_TEXT]
                                     + [(None, None), (None, "dup")]):
        reaches[f"TSM|Agg{i}"] = {"symbol": "TSM", "zone": "Agg", "lo": 400.0, "hi": 410.0, "price": 405.0,
                                  "at_iso": f"t{i:02d}", "at_hhmm": "10:00", "tier": "A", "push_reason": why}
        if state:
            results[f"TSM|Agg{i}"] = {"state": state}
    day = {"session": session, "as_of_hhmm": "10:35", "reason": "no_snapshot", "n_stale": 3, "n_names": 40,
           "prev_session": "2026-11-16", "reaches": reaches, "results": results,
           "rows": {"TSM": {"basis": "live", "price": 406.0, "date": session, "in": ["Agg"]},
                    "META": {"basis": "close", "price": 623.6, "date": "2026-11-16", "in": ["C1"]}}}
    pl = P.build_payload(seed, {}, [], [], {}, now=dt.datetime(2026, 11, 17, 10, 36), owner=True, zone_live=day,
                         zone_day=day, log_session=session)
    alert = pl["zones"]["alert"]
    assert alert["stale_text"] and len(alert["log"]) == len(reaches)
    out = list(_strings(alert))
    out += list(W.ZONE_RESULT_TEXT.values()) + list(W.ZONE_LOG_NOT_SENT.values())
    out += [W.zone_reason_text(k, "10:35") or "" for k in ("no_snapshot", "window", "off", "kind", "no_hook",
                                                           "no_store")]
    out += [W.zone_alert_as_of(True, "10:35"), W.zone_alert_as_of(False, close_date="2026-11-16"),
            W.zone_alert_as_of(False), W.zone_now_text("live", 1.0, "10:00", "Agg", 1, 2, "A"),
            W.zone_now_text("close", 1.0, "2026-11-16", "Agg", 1, 2, None), W.zone_log_title(session),
            W.zone_log_text(1.0, "Agg", 1, 2, "A"), W.zone_log_empty(session), W.zone_push_text(),
            W.zone_stale_text(1, 40, "2026-11-16") or "", W.zone_push_title("TSM", "Agg"),
            W.zone_push_line("TSM", 1.0, "Agg", 1, 2, "A", "8.8", " · pre-mkt"), W.zone_rule_text(),
            W.pushed_text(rings=True), W.pushed_text(rings=False)]
    p = ZW.compose("TSM", dict(ent, action="Buy CL1"), "Agg", 405.0, session, "premarket")
    out += [p["title"], p["body"]]
    return out


def test_NEGATIVE_no_buy_anywhere_in_the_zone_push_2026_11_12():
    from long_term_list import zone_watch as ZW
    ent = SD.pankaj_entries(SD.load())["TSM"]
    p = ZW.compose("TSM", dict(ent, action="Buy CL1"), "Agg", 405.0, "2026-11-17", "rth")
    assert not re.search("buy", p["title"] + p["body"], re.I) and W.NOT_A_SIGNAL not in p["body"]


def _strip_allowed(s: str) -> str:
    return s.replace(W.NOT_A_SIGNAL, "")


def test_negative_no_trading_verbs_in_served_strings():
    bad = [s for s in _served() if BANNED.search(_strip_allowed(s))]
    assert not bad, bad[:5]


def test_negative_no_trading_verbs_in_words_source():
    src = (BACKEND / "long_term_list" / "words.py").read_text(encoding="utf-8")
    src = src.replace('"' + W.NOT_A_SIGNAL + '"', "")
    assert not BANNED.search(src), BANNED.search(src)


def test_negative_never_the_rebound_word():
    assert not [s for s in _served() if REBOUND.search(s)]
    for f in (BACKEND / "long_term_list").glob("*.py"):
        assert not REBOUND.search(f.read_text(encoding="utf-8")), f.name


def test_negative_no_attribution_words_anywhere():
    files = list((BACKEND / "long_term_list").rglob("*.py")) + list((BACKEND / "long_term_list").rglob("*.json"))
    files += list(FIX.rglob("*.json")) + [Path(__file__).parent / "fixtures" / "long_term_list_payload_golden.json"]
    files += [REPO / "docs" / "chart_maps" / "long_term_criteria_2026_11_12.md"]
    files += list(Path(__file__).parent.glob("test_long_term_list_*.py"))
    assert any(f.name == "seed_2026_11_12.json" for f in files)
    for f in files:
        if f.exists():
            assert not ATTRIBUTION.search(f.read_text(encoding="utf-8")), f
    assert not [s for s in _served() if ATTRIBUTION.search(s)]


def test_regexes_are_live():
    assert BANNED.search("an entry here") and not BANNED.search(_strip_allowed(W.NOT_A_SIGNAL))
    assert ATTRIBUTION.search("Big " + "Bull") and REBOUND.search("a " + "bou" + "nce")


def test_bonde_caveat_follows_bonde_measured(monkeypatch):
    from sepa import bonde
    m = copy.deepcopy(bonde.MEASURED)
    assert f"{m['lift_21d']:+.2f}pp" in W.caveat("bonde")
    m["lift_21d"] = -9.99
    m["lift_ci"] = (-12.0, -8.0)
    monkeypatch.setattr(bonde, "MEASURED", m)
    txt = W.caveat("bonde")
    assert "-9.99pp" in txt and "CI -12.00…-8.00" in txt


def test_sales_text_dates_never_invented():
    assert W.sales_text(44.7, "strong", "2026-09-30", "2026-11-08") == \
        "Sales +44.7% y/y · tier strong · quarter ended 2026-09-30 · read 2026-11-08"
    t = W.sales_text(44.7, "strong", None, "2026-11-08")
    assert "quarter ended" not in t and t == "Sales +44.7% y/y · tier strong · read 2026-11-08"
    assert W.sales_text() == "—"
    assert W.sales_text(None, "steady") == "Tier steady"


def test_numbers_in_words_come_from_constants(monkeypatch):
    monkeypatch.setattr(C, "QUIET_MIN_PCT_BELOW_HIGH", 12.0)
    import importlib
    w2 = importlib.reload(W)
    try:
        assert "(needs ≥ 12%)" in w2.leg_text("quiet_strong", "pct_below_high", 8.2)
    finally:
        monkeypatch.undo()
        importlib.reload(W)


def test_liabilities_never_called_debt():
    t = W.leg_text("quiet_strong", "liab_to_equity", 0.9)
    assert t.startswith("Liabilities / equity") and "debt" not in t.lower()


def test_owner_only_text_and_note():
    assert W.OWNER_ONLY_TEXT == "📅 Long Term is a private list — shown to the account owner only."
    assert W.NOTE.endswith(W.NOT_A_SIGNAL) and "UNMEASURED" in W.NOTE


# ── 🧭 2026-12-20 ZonesTrader (spec pankaj_zones §3.5) — Ajay: "match pankaj's new zones please from his app" ──
LABEL_WORD = "educa" + "tional"          # never typed whole: his app's label was NOT captured [C4]
SRC_TEXT = "Pankaj's ZonesTrader app, Long Term page · read 2026-12-20 — his zones, not advice"
CAVEAT_TEXT = ("Pankaj's picks and Pankaj's zones from ZonesTrader (read 2026-12-20) — his zones, not advice; "
               "not re-screened by this app; UNMEASURED here.")
ROWS_NOTE_TEXT = ("Pankaj's zones from ZonesTrader (read 2026-12-20) — his zones, not advice; not re-screened. In a "
                  "zone = the latest closed bar within 0.5% of a zone edge (the /pankaj page's rule).")
TAIL_C1 = "Pankaj's zone from ZonesTrader — his zones, not advice. Rings once per name, zone and session."
TAIL_AGG = "Pankaj's Agg zone from his 2026-11-12 sheet — his zones, not advice. Rings once per name, zone and session."
CRIT_HEAD = ("Pankaj's picks and his zones C1, C2, C3 as ZonesTrader lists them (read 2026-12-20); a name he lists "
             "with no zones carries none.")
CRIT_TAIL = (" Names added from ZonesTrader are zones only — not on the weekly re-read. Not screened, no list cap, "
             "no sector cap. The zone read uses the latest closed bar.")
CRIT_AGG = {
    "keep_unchanged": (" Agg is his 2026-11-12 sheet's zone — ZonesTrader lists no Agg — kept only on a name saved "
                       "that day whose C1–C3 are unchanged since."),
    "keep_cohort": " Agg is his 2026-11-12 sheet's zone — ZonesTrader lists no Agg — kept on the names saved that day.",
    "drop": "",
}


def _reload_with(monkeypatch, **consts):
    import importlib
    for k, v in consts.items():
        monkeypatch.setattr(C, k, v)
    return importlib.reload(W)


def _reload_back(monkeypatch):
    import importlib
    monkeypatch.undo()
    importlib.reload(W)


def test_zonestrader_exact_strings_2026_12_20():
    assert C.ZT_LABEL is None
    assert W.pankaj_source_text() == SRC_TEXT and W.SOURCE_TABS["pankaj"] == SRC_TEXT
    for part in (C.ZT_SOURCE_NAME, C.ZT_READ_ON, W.PANKAJ_FRAME):
        assert part in W.pankaj_source_text()
    assert W.PANKAJ_FRAME == "his zones, not advice"
    assert W.caveat("pankaj") == CAVEAT_TEXT and W.ZONES_ROWS_NOTE == ROWS_NOTE_TEXT
    assert W.zone_push_tail("C1") == TAIL_C1 == W.ZONE_PUSH_TAIL and W.zone_push_tail() == TAIL_C1
    assert W.zone_push_tail("Agg") == TAIL_AGG
    assert W.pankaj_tier_text("A", 8.0).endswith("ZT 8.0") and W.pankaj_tier_text("A", 8.0) == "Pankaj: Tier A · ZT 8.0"
    assert W.pankaj_tier_text(None, None, "etf") == "Pankaj: ETF · Tier — · ZT —"
    assert W.pankaj_tier_text("B", "8") == "Pankaj: Tier B · ZT 8"                # a string is printed as is
    assert W.ZONE_LOG_NOT_SENT["scope"] == "not sent — phone rings cover the names saved 11-12 only"
    assert W.zone_log_push_text(None, "scope") == W.ZONE_LOG_NOT_SENT["scope"]
    assert W.ZONES_ONLY_STATUS == "Zones only"
    assert W.SOURCE_LABELS["zones_file"] == "🧭 zones file"
    assert W.ZONES_FILE_FAULT == "file changed or unreadable — zone lines skipped this week"
    assert W.NO_ZONES_TEXT == "No zones set on ZonesTrader"
    assert W.NOT_LISTED_TEXT == "Not on Pankaj's ZonesTrader list (read 2026-12-20)"
    assert W.OLD_CLOSE_MARK == " — no newer bar on file"
    assert W.pankaj_zones_text({"C1": (None, None)}, ("C1",)) == W.NO_ZONES_TEXT
    assert W.zone_push_line("TSM", 1.0, "Agg", 1, 2, "A", 8.0) == "TSM 1.00 · Pankaj's Agg zone 1–2 · his Tier A · ZT 8.0"
    assert W.zone_push_line("TSM", 1.0, "Agg", 1, 2, "A", None).endswith("ZT —")
    assert "Pankaj's zones from ZonesTrader (read 12-20; Agg from his 11-12 sheet);" in W.ZONE_RULES_TEXT


@pytest.mark.parametrize("mode", ["keep_unchanged", "keep_cohort", "drop"])
def test_criteria_text_by_agg_mode_2026_12_20(monkeypatch, mode):
    monkeypatch.setattr(C, "PANKAJ_AGG_MODE", mode)
    assert W.criteria_text("pankaj") == CRIT_HEAD + CRIT_AGG[mode] + CRIT_TAIL
    assert ("Agg" in W.criteria_text("pankaj")) is (mode != "drop")
    assert W.criteria_text("pankaj").count("weekly re-read") == 1


def test_zone_rules_text_drops_the_agg_clause_under_drop_2026_12_20(monkeypatch):
    w2 = _reload_with(monkeypatch, PANKAJ_AGG_MODE="drop")
    try:
        assert "Pankaj's zones from ZonesTrader (read 12-20);" in w2.ZONE_RULES_TEXT
        assert "Agg" not in w2.ZONE_RULES_TEXT
    finally:
        _reload_back(monkeypatch)


def test_zone_push_text_by_scope_2026_12_20(monkeypatch):
    legacy = ("Each reach rings your phone once per name, zone and session — only when the prior session's close sat "
              "outside that zone.")
    assert W.zone_push_text() == legacy + " Phone rings cover the names saved 11-12; names added since show in this list only."
    monkeypatch.setattr(C, "ZONE_PUSH_SCOPE", "all")
    assert W.zone_push_text() == legacy
    monkeypatch.setattr(C, "ZONE_PUSH_MODE", "off")
    assert W.zone_push_text() == "Phone push for zone reaches is off — this list shows here only."


def test_zone_rule_line_names_the_scope_and_is_his_call_2026_12_20(monkeypatch):
    line = next(r for r in W.rules_lines() if r["key"] == "zone_alert")
    assert "Only names saved on the list on 2026-11-12 ring; names added later show on the tab only. Phone push on." \
        in line["text"]
    assert line["source"] == "MINE" and line["his_call"] is True
    for frag in ("within 0.5% of an edge", "previous session's close"):
        assert frag in line["text"]
    assert "Pankaj" not in line["text"] and "ZonesTrader" not in line["text"]
    monkeypatch.setattr(C, "ZONE_PUSH_SCOPE", "all")
    assert "names added later" not in W.zone_rule_text()


def test_NEGATIVE_no_label_word_anywhere_with_the_shipped_none_label_2026_12_20():
    served = _served() + [W.zone_push_tail("C1"), W.zone_push_tail("Agg"), W.criteria_text("pankaj"),
                          W.caveat("pankaj"), W.ZONES_ROWS_NOTE, W.pankaj_source_text()]
    assert not [s for s in served if LABEL_WORD in s.lower()]
    assert LABEL_WORD not in (BACKEND / "long_term_list" / "words.py").read_text(encoding="utf-8").lower()
    assert LABEL_WORD not in (BACKEND / "long_term_list" / "constants.py").read_text(encoding="utf-8").lower()
    assert LABEL_WORD not in C.ZT_SEED_FILE.read_text(encoding="utf-8").lower()


def test_NEGATIVE_no_dangling_punctuation_where_the_label_drops_out_2026_12_20():
    want = {"src": SRC_TEXT, "caveat": CAVEAT_TEXT, "note": ROWS_NOTE_TEXT, "tail": TAIL_C1}
    got = {"src": W.pankaj_source_text(), "caveat": W.caveat("pankaj"), "note": W.ZONES_ROWS_NOTE,
           "tail": W.zone_push_tail("C1")}
    assert got == want
    for s in got.values():
        for bad in ("()", "( )", " · —", "— ,", ", ,", "  "):
            assert bad not in s, (bad, s)


def test_a_captured_label_lands_in_the_app_strings_only_2026_12_20(monkeypatch):
    w2 = _reload_with(monkeypatch, ZT_LABEL="sample label")
    try:
        assert " · sample label — " in w2.pankaj_source_text()
        assert "sample label, his zones" in w2.caveat("pankaj")
        assert "sample label, his zones" in w2.ZONES_ROWS_NOTE
        assert "(sample label)" in w2.zone_push_tail("C1")
        assert "sample label" not in w2.zone_push_tail("Agg")       # NEG: the Agg is his sheet's, not the app's
    finally:
        _reload_back(monkeypatch)
    assert "sample label" not in W.pankaj_source_text()


def _read(close, date, zones=None):
    zones = zones or {"C1": (145.0, 155.0), "C2": (110.0, 120.0), "C3": (80.0, 90.0)}
    return CR.zone_read(zones, close, date, ("C1", "C2", "C3")), zones


def test_zone_text_dates_an_old_close_2026_12_20():
    inside, z = _read(150.0, "2026-12-01")
    over, _ = _read(160.0, "2026-12-01")
    under, _ = _read(70.0, "2026-12-01")
    legacy_in = "In Pankaj's C1 zone (145–155) at the 12-01 close"
    legacy_over = f"{over['nearest']['pct']:.1f}% over Pankaj's C1 zone top (155)"
    legacy_under = f"{under['nearest']['pct']:.1f}% under Pankaj's C3 zone low (80)"
    assert [W.zone_text(r, z) for r in (inside, over, under)] == [legacy_in, legacy_over, legacy_under]
    assert [W.zone_text(r, z, "2026-12-01") for r in (inside, over, under)] == [legacy_in, legacy_over, legacy_under]
    assert W.zone_text(inside, z, "2026-12-18") == legacy_in + W.OLD_CLOSE_MARK
    assert W.zone_text(over, z, "2026-12-18") == legacy_over + " · at the 12-01 close" + W.OLD_CLOSE_MARK
    assert W.zone_text(under, z, "2026-12-18") == legacy_under + " · at the 12-01 close" + W.OLD_CLOSE_MARK
    nvo, nz = _read(40.78, "2026-12-01", {"C1": (34.0, 36.0), "C2": (25.0, 30.0)})
    assert W.zone_text(nvo, nz, "2026-12-18") == \
        "13.3% over Pankaj's C1 zone top (36) · at the 12-01 close — no newer bar on file"


def test_NEGATIVE_zone_text_adds_no_mark_on_a_newer_or_missing_date_2026_12_20():
    inside, z = _read(150.0, "2026-12-18")
    base = W.zone_text(inside, z)
    for newest in ("2026-12-01", None, "", "bad", 5):
        assert W.zone_text(inside, z, newest) == base
    undated, _ = _read(150.0, None)
    assert W.zone_text(undated, z, "2026-12-18") == W.zone_text(undated, z)
    assert W.zone_text(None, z, "2026-12-18") == "No cached close"
    empty, _ = _read(150.0, "2026-12-01", {"C1": (None, None)})
    assert W.zone_text(empty, None, "2026-12-18") == W.NO_ZONES_TEXT


def test_NEGATIVE_the_old_sheet_wording_is_gone_2026_12_20():
    src = (BACKEND / "long_term_list" / "words.py").read_text(encoding="utf-8")
    assert "No zones on Pankaj's sheet" not in src
    assert "Pankaj's sheet, read" not in src
    assert not [s for s in _served() if "No zones on Pankaj's sheet" in s]


def test_every_zonestrader_date_follows_the_constant_2026_12_20(monkeypatch):
    w2 = _reload_with(monkeypatch, ZT_READ_ON="2027-01-15")
    try:
        lines = [w2.pankaj_source_text(), w2.SOURCE_TABS["pankaj"], w2.NOT_LISTED_TEXT, w2.caveat("pankaj"),
                 w2.ZONES_ROWS_NOTE, w2.criteria_text("pankaj")]
        for s in lines:
            assert "2027-01-15" in s and "2026-12-20" not in s, s
        assert "(read 01-15;" in w2.ZONE_RULES_TEXT and "12-20" not in w2.ZONE_RULES_TEXT
    finally:
        _reload_back(monkeypatch)
    assert "2026-12-20" in W.pankaj_source_text()


def test_new_modules_pass_the_word_scans_2026_12_20():
    for name in ("zonestrader.py", "import_zonestrader.py", "words.py"):
        src = (BACKEND / "long_term_list" / name).read_text(encoding="utf-8")
        assert not REBOUND.search(src), name
        assert not ATTRIBUTION.search(src), name
    for f in (BACKEND / "long_term_list" / "data" / "seed_2026_12_20_zonestrader.json",
              FIX / "zonestrader_capture_2026_12_20.json"):
        assert not ATTRIBUTION.search(f.read_text(encoding="utf-8")), f
