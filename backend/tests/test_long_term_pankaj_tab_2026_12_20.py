"""📅 Long Term 🧭 — the served tab reads Pankaj's CURRENT zones from his ZonesTrader app (spec pankaj_zones §3.4,
wp-tab, 2026-12-20).

Ajay 2026-12-20, verbatim: "match pankaj's new zones please from his app" · "this is his website".

Real 2026-11-12 seed (the saved list, frozen) + the real ZonesTrader zones file + the `fixtures/long_term_list/`
baseline and runs. NEGATIVES throughout: the saved list does not grow; NVDA never shows the ladder he replaced; a name
with no zone carries no status claim; his app's status words and capture prices are never served; a stored weekly
line is never rewritten; a broken zones file is an error, never the 11-12 zones; no new payload key.
"""
from __future__ import annotations

import copy
import datetime as dt
import inspect
import json
import re
from pathlib import Path

import pytest

from long_term_list import api as API
from long_term_list import constants as C
from long_term_list import criteria as CR
from long_term_list import forward as FW
from long_term_list import payload as P
from long_term_list import seed as SD
from long_term_list import sources as SRC
from long_term_list import store as ST
from long_term_list import words as W
from long_term_list import zones as Z
from long_term_list import zonestrader as ZT
from tests.test_long_term_list_payload import key_paths
from tests.test_long_term_list_store import FakeColl

BACKEND = Path(__file__).resolve().parents[1]
FIX = Path(__file__).parent / "fixtures" / "long_term_list"
GOLDEN = Path(__file__).parent / "fixtures" / "long_term_list_payload_golden.json"
BANNED = re.compile(r"\b(buy|buying|bought|sell|selling|sold|entry|entries|exit|exits)\b", re.I)   # = enterable test :42
NOW_FRI = dt.datetime(2026, 11, 20, 18, 0)
NOW_SEED = dt.datetime(2026, 11, 12, 22, 0)
D = "2026-12-18"
OWNER = "owner@example.com"
NEW_ON_SCREENED = ("AMD", "ASTS", "LNG", "SMCI", "SNDK")
HIS_STATUS_WORDS = ("Above all zones", "Approaching", "Between Zone", "Below lowest zone", "In Zone ")
NVDA_W48 = "🧭 NVDA in Pankaj's C3 zone (145–155) at the 11-27 close"


def _load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def seed():
    return SD.load()


@pytest.fixture(scope="module")
def zt():
    return ZT.load()


@pytest.fixture(scope="module")
def pk(seed, zt):
    return ZT.current(seed, zt)[0]


def _seed_only(closes=None, **kw):
    return P.build_payload(SD.load(), _load("baseline_mini.json"), [], [], closes or {}, now=NOW_SEED, owner=True,
                           **kw)


def _ready(closes=None, runs=None, **kw):
    return P.build_payload(SD.load(), _load("baseline_mini.json"), runs if runs is not None else _load(
        "runs_w46_w47.json"), _load("forward_w47.json"), closes or {}, now=NOW_FRI, owner=True, **kw)


def _rows(p):
    return [r for c in p["categories"] for r in c["rows"]] + p["changed"]


def _row(p, sym):
    return next(r for r in _rows(p) if r["symbol"] == sym)


def _cat(p, key):
    return next(c for c in p["categories"] if c["key"] == key)


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _strings(v)


# ── rows ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_200_rows_the_saved_109_did_not_grow_and_126_in_the_pankaj_table(seed, pk):
    p = _seed_only()
    assert p["state"] == "seed_only"
    syms = [r["symbol"] for r in _rows(p)]
    assert len(syms) == len(set(syms)) == 200
    saved = set(SD.unique_names(seed))
    assert len(saved) == 109 and saved <= set(syms)
    assert len([s for s in syms if s in saved]) == 109                     # NEG: the saved list did not grow
    assert set(pk) <= set(syms) and len(pk) == 136
    table = [r["symbol"] for r in _cat(p, C.PANKAJ_KEY)["rows"]]
    assert len(table) == 126
    assert table == [s for s in pk if s in set(table)]                     # his ZT order (display order)
    assert len([s for s in table if s not in saved]) == 91


def test_pankaj_table_order_is_zt_high_to_low_then_unscored_then_etfs(pk):
    p = _seed_only()
    table = [r["symbol"] for r in _cat(p, C.PANKAJ_KEY)["rows"]]
    grp = [0 if (pk[s]["asset"] == "stock" and pk[s].get("zt") is not None) else 1 if pk[s]["asset"] == "stock"
           else 2 for s in table]
    assert grp == sorted(grp)
    assert set(table[-2:]) == {"GLD", "SLV"}
    scored = [pk[s]["zt"] for s, g in zip(table, grp) if g == 0]
    assert scored == sorted(scored, reverse=True)


def test_saved_relative_order_of_the_cohort_is_kept(seed, pk):
    p = _seed_only()
    table = [r["symbol"] for r in _cat(p, C.PANKAJ_KEY)["rows"]]
    seed_order = [s for s in SD.pankaj_entries(seed) if s in table]
    in_table = [s for s in table if s in set(seed_order)]
    zts = [pk[s].get("zt") for s in in_table]
    for i in range(len(in_table) - 1):                                     # equal ZT → saved order
        if zts[i] == zts[i + 1]:
            assert seed_order.index(in_table[i]) < seed_order.index(in_table[i + 1])


# ── NVDA: the one ladder he replaced ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("close", [150.0, 166.19, 207.0])
def test_nvda_reads_his_new_ladder_and_never_the_old(close):
    p = _seed_only({"NVDA": {"close": close, "date": D}})
    nv = _row(p, "NVDA")
    assert nv["pankaj"]["zones_text"] == "C1 145–155 · C2 110–120 · C3 80–90"
    blob = json.dumps({"pankaj": nv["pankaj"], "zone": nv["zone"]}, ensure_ascii=False)
    for old in ("Agg", "205–210", "190–195", "165–170"):
        assert old not in blob, old
    assert not [b for b in nv["zone"]["bands"] if b["key"] == "Agg"]
    if close == 150.0:
        assert nv["pankaj"]["zone_text"].startswith("In Pankaj's C1 zone (145–155)")
        assert nv["zone"]["close"]["state"] == "inside"
    else:                                                                  # NEG: 166.19 was C2, 207 was the old Agg
        assert not nv["pankaj"]["zone_text"].startswith("In ")
        assert nv["zone"]["close"]["state"] != "inside"
        assert "NVDA" not in [a["symbol"] for a in p["zones"]["at_zone"]]


def test_stored_weekly_event_is_served_as_stored():
    runs = _load("runs_w46_w47.json")
    runs[-1]["events"].append({"symbol": "NVDA", "kind": "zone", "date": "2026-11-27", "categories": ["pankaj"],
                               "text": NVDA_W48, "detail": {"zone": "C3"}, "rings": False})
    p = _ready(runs=runs)
    nv = _row(p, "NVDA")
    assert NVDA_W48 in [e["text"] for e in nv["events"]]
    assert nv["pankaj"]["zones_text"].startswith("C1 145–155")
    text_in = sorted(str(e.get("text")) for r in runs for e in r.get("events") or [])
    text_out = sorted(str(e.get("text")) for r in _rows(p) for e in r["events"])
    assert text_out == text_in                                             # NEG: nothing rewritten, nothing dropped


# ── a name with no zone ──────────────────────────────────────────────────────────────────────────────────────────
def _no_zone_new_names(seed, pk):
    saved = set(SD.unique_names(seed))
    return [s for s, e in pk.items() if s not in saved and not Z.pankaj_bands(e, ZT.zone_order(seed))
            and Z.gabbar_bands(s) == []]


def test_no_zone_name_carries_no_status_claim(seed, pk):
    names = _no_zone_new_names(seed, pk)
    assert names and set(names) & {"CRWV", "HUT", "WULF"}
    p = _seed_only({s: {"close": 50.0, "date": D} for s in names})
    for s in names:
        r = _row(p, s)
        assert r["pankaj"]["zones_text"] == W.NO_ZONES_TEXT, s
        assert r["pankaj"]["zone_text"] is None, s
        assert r["zone"]["bands"] == [] and r["zone"]["close"]["state"] == "no_zone", s
        assert r["zone"]["close"]["enterable"] is None, s


def test_NEGATIVE_his_app_status_words_and_capture_prices_never_served(zt):
    closes = {r["sym"]: {"close": 100.0, "date": D} for r in ZT.rows(zt)}
    text = json.dumps(_seed_only(closes), ensure_ascii=False) + json.dumps(_ready(closes), ensure_ascii=False)
    for w in HIS_STATUS_WORDS:
        assert w not in text, w
    assert "806.37" not in text and "at_capture" not in text
    caps = [((r.get("at_capture") or {}).get("price")) for r in ZT.rows(zt)]
    assert any(isinstance(c, float) for c in caps)
    p = _seed_only()
    for r in _rows(p):
        assert "at_capture" not in json.dumps(r)


# ── an old close is dated ────────────────────────────────────────────────────────────────────────────────────────
def test_old_close_is_dated(seed, pk):
    order = ZT.zone_order(seed)
    closes = {"NVO": {"close": 40.78, "date": "2026-12-01"}, "TSM": {"close": 405.0, "date": D}}
    p = _seed_only(closes)
    nvo = _row(p, "NVO")
    read = CR.zone_read(pk["NVO"]["zones"], 40.78, "2026-12-01", order)
    assert nvo["pankaj"]["zone_text"] == W.zone_text(read, pk["NVO"]["zones"], D)
    assert nvo["pankaj"]["zone_text"].endswith("· at the 12-01 close" + W.OLD_CLOSE_MARK)
    assert "close 12-01" in nvo["zone"]["close"]["text"]
    assert W.OLD_CLOSE_MARK not in _row(p, "TSM")["pankaj"]["zone_text"]   # NEG: the newest close has no mark


def test_NEGATIVE_one_shared_date_marks_no_row_and_no_close_stays_plain(pk):
    closes = {s: {"close": 100.0, "date": D} for s in list(pk)[:60]}
    p = _seed_only(closes)
    assert W.OLD_CLOSE_MARK not in json.dumps(p, ensure_ascii=False)
    missing = next(s for s in pk if s not in closes and _row(p, s)["pankaj"]["zone_text"] is not None)
    assert _row(p, missing)["pankaj"]["zone_text"] == "No cached close"


# ── ETFs ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_gld_slv_rows():
    p = _seed_only({"SLV": {"close": 38.0, "date": D}})
    gld, slv = _row(p, "GLD"), _row(p, "SLV")
    assert gld["pankaj"]["tier_text"].startswith("Pankaj: ETF · ")
    assert slv["pankaj"]["tier_text"].startswith("Pankaj: ETF · ")
    assert gld["pankaj"]["zones_text"] == "C1 320–330 · C2 290–300 · C3 250–260"
    assert slv["pankaj"]["zone_text"].startswith("In Pankaj's C1 zone (35–40)")
    for r in (gld, slv):                                                   # NEG: no Agg on an ETF
        assert "Agg" not in json.dumps({"pankaj": r["pankaj"], "zone": r["zone"]})


# ── Agg ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_agg_only_on_unchanged_saved_ladders(seed, pk):
    p = _seed_only()
    assert _row(p, "TSM")["pankaj"]["zones_text"].startswith("Agg 400–410")
    cohort = SD.pankaj_entries(seed)
    new = [s for s in pk if s not in cohort]
    assert len(new) == 96
    for s in new:
        r = _row(p, s)
        assert "Agg" not in r["pankaj"]["zones_text"], s
        assert not [b for b in r["zone"]["bands"] if b["key"] == "Agg"], s
    unchanged = [s for s in cohort if s != "NVDA"]
    assert len(unchanged) == 39
    for s in unchanged:
        assert _row(p, s)["pankaj"]["zones_text"] == W.pankaj_zones_text(cohort[s]["zones"], SD.zone_order(seed)), s


# ── zones-only rows ──────────────────────────────────────────────────────────────────────────────────────────────
def test_zones_only_row_shape(seed, pk):
    saved = set(SD.unique_names(seed))
    for p in (_seed_only(), _ready()):
        only = [r for r in _rows(p) if r["symbol"] not in saved]
        assert len(only) == 91
        for r in only:
            assert r["name"] is None and r["sector"] is None
            assert r["stage"]["text"] is None and r["sales"]["text"] is None
            assert r["fields"] == [] and r["events"] == []
            assert r["status"] == {"key": "zones_only", "text": "Zones only"} == {"key": "zones_only",
                                                                                  "text": W.ZONES_ONLY_STATUS}
            assert [c["key"] for c in r["chips"]] == [C.PANKAJ_KEY]
            assert list(r) == list(_row(p, "TSM"))                         # same keys, same order as a saved row
        for r in _rows(p):                                                 # NEG: a saved row is never zones-only
            if r["symbol"] in saved:
                assert r["status"]["key"] != "zones_only"


def test_NEGATIVE_zones_only_never_in_changed_started_top_or_digest(seed):
    p = _ready()
    assert p["state"] == "ready"
    only = {r["symbol"] for r in _rows(p) if r["status"]["key"] == "zones_only"}
    assert len(only) == 91 and not only & set(SD.unique_names(seed))
    assert not only & {r["symbol"] for r in p["changed"]}
    assert not only & {s["symbol"] for s in p["started_moving"]}
    for c in p["categories"]:
        assert not only & {t["symbol"] for t in c["top"]}, c["key"]
    assert not only & {i["symbol"] for i in (p["digest"] or {}).get("items") or []}
    crit = _cat(p, C.PANKAJ_KEY)["criteria_text"]
    assert crit.count("weekly re-read") == 1
    assert not [r for r in _rows(p) if r["status"]["key"] == "zones_only" and "weekly re-read" in r["status"]["text"]]


def test_screened_names_he_now_lists_stay_in_their_own_category(seed):
    p = _seed_only()
    table = {r["symbol"] for r in _cat(p, C.PANKAJ_KEY)["rows"]}
    for s in NEW_ON_SCREENED:
        r = _row(p, s)
        assert s not in table, s
        assert [c["key"] for c in r["chips"]][-1] == C.PANKAJ_KEY, s
        assert r["pankaj"] and r["pankaj"]["zones_text"], s
        assert r["status"]["key"] == "saved", s
        assert r["chips"][0]["key"] == SD.chips(seed)[s][0], s


# ── 🔔 block ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_new_name_inside_a_zone_is_listed_now(seed, pk):
    new = next(s for s, e in pk.items() if s not in SD.pankaj_entries(seed) and Z.pankaj_bands(e, ZT.zone_order(seed)))
    band = Z.pankaj_bands(pk[new], ZT.zone_order(seed))[0]
    mid = round((band["lo"] + band["hi"]) / 2, 2)
    a = _seed_only({new: {"close": mid, "date": D}})["zones"]["alert"]
    assert [(n["symbol"], n["zone"]) for n in a["now"]] == [(new, band["key"])]


@pytest.mark.parametrize("pass_reason", [None, "window"])
def test_scope_log_record_reads_the_scope_sentence(seed, pk, pass_reason):
    new = next(s for s in pk if s not in SD.pankaj_entries(seed) and Z.pankaj_bands(pk[s], ZT.zone_order(seed)))
    zk = Z.pankaj_bands(pk[new], ZT.zone_order(seed))[0]["key"]
    rec = {"symbol": new, "his_symbol": new, "zone": zk, "lo": 1.0, "hi": 2.0, "price": 1.5,
           "at_iso": "2026-12-18T10:00:00-05:00", "at_hhmm": "10:00", "tier": "B", "push_reason": "scope"}
    if pass_reason:
        rec["pass_reason"] = pass_reason
    day = {"session": D, "reaches": {f"{new}|{zk}": rec}, "results": {}}
    a = _seed_only(zone_day=day, log_session=D)["zones"]["alert"]
    assert [r["push_text"] for r in a["log"]] == [W.ZONE_LOG_NOT_SENT["scope"]]
    assert a["log"][0]["push_text"] != "rang your phone"                  # NEG
    assert a["log"][0]["push_text"] != W.ZONE_LOG_NOT_SENT["window"]       # NEG: the pass reason never wins


def test_stale_line_counts_only_names_that_can_ring():
    live = {"session": D, "as_of_hhmm": "10:35", "rows": {}, "reason": None, "n_stale": 0, "n_names": 40,
            "n_stale_listed": 2, "n_listed": 136, "prev_session": "2026-12-17"}
    a = _seed_only(zone_live=live, zone_day=live, log_session=D)["zones"]["alert"]
    assert a["stale_text"] is None                                         # NEG: the 2 listed-only are not counted
    live2 = dict(live, n_stale=2)
    a2 = _seed_only(zone_live=live2, zone_day=live2, log_session=D)["zones"]["alert"]
    assert a2["stale_text"].startswith("2 of 40 names ")


# ── run sources ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_zones_file_source_is_served_through_the_existing_shape():
    runs = _load("runs_w46_w47.json")
    runs[-1]["sources"]["zones_file"] = {"ok": False, "reason": W.ZONES_FILE_FAULT, "as_of": None}
    p = _ready(runs=runs)
    got = [s for s in p["as_of"]["sources"] if s["key"] == "zones_file"]
    assert got == [{"key": "zones_file", "label": W.SOURCE_LABELS["zones_file"],
                    "as_of_text": "not read — " + W.ZONES_FILE_FAULT, "ok": False}]
    assert not [s for s in _ready()["as_of"]["sources"] if s["key"] == "zones_file"]   # NEG


# ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_source_words_and_no_typed_label():
    p = _seed_only()
    assert _cat(p, C.PANKAJ_KEY)["source_tab"] == W.pankaj_source_text()
    text = json.dumps(p, ensure_ascii=False)
    assert "ZonesTrader" in text and "his zones, not advice" in text
    for q in (p, _ready()):
        assert "educational" not in json.dumps(q, ensure_ascii=False).lower()     # NEG [C4]
    off = P.build_payload(SD.load(), {}, [], [], {}, now=NOW_SEED, owner=False)
    assert set(off) == {"state", "reason", "title"}
    assert "Pankaj" not in json.dumps(off) and "ZonesTrader" not in json.dumps(off)


# ── fail closed ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_broken_zones_file_is_an_error_never_the_old_zones(monkeypatch):
    monkeypatch.setattr(C, "ZT_SEED_SHA256", "0" * 64)
    p = P.build_payload(SD.load(), _load("baseline_mini.json"), [], [], {"NVDA": {"close": 192.0, "date": D}},
                        now=NOW_SEED, owner=True)
    assert p["state"] == "error" and p["reason"] and "zones file" in p["reason"]
    assert "categories" not in p and "zones" not in p
    assert "190–195" not in json.dumps(p, ensure_ascii=False)


def test_NEGATIVE_unknown_agg_mode_is_an_error(monkeypatch, zt):
    monkeypatch.setattr(C, "PANKAJ_AGG_MODE", "whatever")
    p = P.build_payload(SD.load(), {}, [], [], {}, now=NOW_SEED, owner=True, zt=zt)
    assert p["state"] == "error" and "categories" not in p


def test_saved_pankaj_name_he_no_longer_lists(zt):
    z2 = copy.deepcopy(zt)
    z2["rows"] = [r for r in z2["rows"] if r["sym"] != "TSM"]
    p = _seed_only({"TSM": {"close": 405.0, "date": D}}, zt=z2)
    tsm = _row(p, "TSM")
    assert tsm["pankaj"] == {"tier_text": None, "zones_text": W.NOT_LISTED_TEXT, "zone_text": None}
    assert not [b for b in tsm["zone"]["bands"] if b["source"] == "pankaj"]
    assert [r["symbol"] for r in _cat(p, C.PANKAJ_KEY)["rows"]][-1] == "TSM"   # not listed → last
    assert "TSM" not in [a["symbol"] for a in p["zones"]["at_zone"]]


# ── unchanged blocks ─────────────────────────────────────────────────────────────────────────────────────────────
def test_forward_block_is_the_frozen_seed_one(seed):
    p = _ready()
    docs = _load("forward_w47.json")
    base = next((d for d in docs if d.get("_id") == "base"), None)
    want = FW.block([d for d in docs if d.get("_id") != "base"], p["as_of"]["session"], base=base,
                    n_headline=len(SD.screened_names(seed)))
    want["series"] = list(W.FORWARD_SERIES)
    assert len(SD.screened_names(seed)) == 74
    assert json.dumps(p["forward"], sort_keys=True) == json.dumps(P._scrub(want), sort_keys=True)


def test_no_new_payload_key():
    golden = set(json.loads(GOLDEN.read_text(encoding="utf-8"))["paths"])
    live = {"session": D, "as_of_hhmm": "10:35", "rows": {}, "n_stale": 1, "n_names": 40, "prev_session": D,
            "reaches": {"TSM|Agg": {"symbol": "TSM", "zone": "Agg", "lo": 400.0, "hi": 410.0, "price": 405.0,
                                    "at_iso": "x", "at_hhmm": "10:00", "tier": "A", "push_reason": "scope"}},
            "results": {}}
    for p in (_seed_only({"NVO": {"close": 40.0, "date": "2026-12-01"}, "TSM": {"close": 405.0, "date": D}}),
              _ready(), _seed_only(zone_live=live, zone_day=live, log_session=D)):
        assert tuple(p) == P.TOP_KEYS
        extra = key_paths(p) - golden
        assert not extra, extra


# ── api ──────────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture()
def wired(monkeypatch):
    import ollama_chat.api as OA
    db = {C.RUNS_COLL: FakeColl(C.RUNS_COLL), C.FORWARD_COLL: FakeColl(C.FORWARD_COLL),
          C.CLAIMS_COLL: FakeColl(C.CLAIMS_COLL)}
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: (e or "").strip().lower() == OWNER)
    monkeypatch.setattr(ST, "_db", lambda: db)
    calls = []

    def _closes(symbols, now=None):
        calls.append(list(symbols))
        return {"NVDA": {"close": 150.0, "date": D}, "AMD": {"close": 1.0, "date": D}}
    monkeypatch.setattr(SRC, "pankaj_closes", _closes)
    return calls


def test_api_one_closes_read_covers_every_listed_name(wired, seed, pk):
    from chart_maps import live_card
    out = API.owner_payload(dt.datetime(2026, 12, 20, 12, 0))
    assert out["state"] == "seed_only"
    assert len(wired) == 1
    syms = wired[0]
    assert set(pk) <= set(syms) and len(syms) == len(set(syms)) <= live_card.cap()
    names = ZT.row_names(seed, pk)
    assert sorted(syms) == sorted(set(pk) | set(Z.zone_symbols(seed, pk, ZT.zone_order(seed), names)))
    assert _row(out, "NVDA")["pankaj"]["zone_text"].startswith("In Pankaj's C1 zone (145–155)")
    assert len({r["symbol"] for r in _rows(out)}) == 200


def test_NEGATIVE_api_broken_zones_file_is_an_error(wired, monkeypatch):
    monkeypatch.setattr(C, "ZT_SEED_SHA256", "0" * 64)
    out = API.owner_payload(dt.datetime(2026, 12, 20, 12, 0))
    assert out["state"] == "error" and "zones file" in out["reason"] and "categories" not in out
    assert wired == []                                                     # nothing read on a broken file


# ── zones.py source ──────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_zones_source_has_no_verb_and_never_reads_the_zones_file():
    src = (BACKEND / "long_term_list" / "zones.py").read_text(encoding="utf-8")
    assert not BANNED.search(src)
    assert "zonestrader" not in src.lower()
    assert tuple(inspect.signature(Z.zone_symbols).parameters) == ("seed", "pk", "order", "names")
    assert tuple(inspect.signature(Z.rules_block).parameters) == ("order", "seed", "names")
    assert tuple(inspect.signature(Z.gabbar_level_keys).parameters) == ("seed", "names")


def test_zone_symbols_defaults_are_the_frozen_seed(seed, pk):
    pk11, order11 = SD.pankaj_entries(seed), SD.zone_order(seed)
    assert Z.zone_symbols(seed) == Z.zone_symbols(seed, pk11, order11, SD.unique_names(seed))
    names = ZT.row_names(seed, pk)
    cur = Z.zone_symbols(seed, pk, ZT.zone_order(seed), names)
    assert set(cur) - set(Z.zone_symbols(seed))                            # NEG: the current set is wider
    assert all(s in names for s in cur)
