"""🔬 Research Watch List: the private seed's shape, its documents and its import plan (build spec 2026-12-28 §3.3, §9, R1).

Relayed for Ajay 2026-12-28: "Use history-derived seed outside git (private, no raw vendor data in PR), verify exact membership",
"propose safe import step for later review". The seed here is made up; the real one is never read by a test.
"""
from __future__ import annotations

import ast
import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from research_watch import seed as S
from research_watch import store

T0 = datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc)


def pin(group, symbol, rank=1, flags=(), **more):
    return dict({"group": group, "symbol": symbol, "rank": rank, "flags": list(flags), "reason": "a made-up reason", "asked": None,
                 "listing_note": None}, **more)


def made(verified=True) -> dict:
    s = {"seed_id": "seed_made_up", "made_at": "2026-12-28",
         "origin": {"scan_run_id": "0123456789abcdef01234567", "scan_at": "2026-12-26T18:53:37Z"},
         "verified": {"at": "2026-12-28T16:45Z", "by": "a made-up probe", "note": "nothing here is real",
                      "analyzed": 9, "under15_adr6": 5, "after_etf": 4, "sales_pass": 3, "score100": 2, "discount_20": 2},
         "groups": [{"key": "cohort_all", "label": "Cohort: the rest", "kind": "cohort", "order": 20},
                    {"key": "cohort_top", "label": "Cohort: the first", "kind": "cohort", "order": 10},
                    {"key": "named", "label": "Named", "kind": "named", "order": 30},
                    {"key": "sensors", "label": "Sensors", "kind": "theme", "order": 40}],
         "pins": [pin("cohort_top", "ZZAA", 1, ["discount_20", "weak_base"]), pin("cohort_top", "ZZAB", 2),
                  pin("cohort_all", "ZZAC", 1, ["discount_20"]), pin("named", "ZZAA", None),
                  pin("sensors", "ZZM-A", 1, asked="ZZM", listing_note="class A; you asked for ZZM")]}
    if not verified:
        del s["verified"]
    return s


def problems(change, verified=True) -> list:
    s = made(verified)
    change(s)
    out = S.check(s)
    assert all(isinstance(p, str) and p for p in out)
    return out


def put(path, value):
    """A change of one place: `pins.0.rank`."""
    def _do(s):
        *way, last = [int(p) if p.isdigit() else p for p in path.split(".")]
        for p in way:
            s = s[p]
        s[last] = value
    return _do


def one(found, *words):
    assert len(found) == 1 and all(w in found[0] for w in words), found


# ───────────────────────────────────────────── check
@pytest.mark.parametrize("verified", [True, False])
def test_a_whole_seed_is_clean(verified):
    s = made(verified)
    before = copy.deepcopy(s)
    assert S.check(s) == [] and s == before
    assert S.check(json.loads(json.dumps(s))) == []


LEVELS = [("seed", (), S._TOP), ("origin", ("origin",), S._ORIGIN), ("verified", ("verified",), S._VERIFIED),
          ("groups[2]", ("groups", 2), S._GROUP), ("pins[4]", ("pins", 4), S._PIN)]


@pytest.mark.parametrize("where, way, key", [(w, p, k) for w, p, keys in LEVELS for k in keys])
def test_NEG_a_missing_key(where, way, key):
    def drop(s):
        for p in way:
            s = s[p]
        del s[key]
    assert f"{where}: missing key {key}" in problems(drop)


@pytest.mark.parametrize("where, way", [(w, p) for w, p, _ in LEVELS])
@pytest.mark.parametrize("value", [1, "text", None])
def test_NEG_an_extra_key_at_each_level(where, way, value):
    def add(s):
        for p in way:
            s = s[p]
        s["price"] = value
    one(problems(add), f"{where}: unknown key price")


@pytest.mark.parametrize("symbol", ["zzaa", "ZZM.A", "ZZ-", "ZZ..A", " ZZAA", "", None, 5, ["ZZAA"]])
def test_NEG_a_bad_symbol(symbol):
    one(problems(put("pins.3.symbol", symbol)), "pins[3].symbol")


@pytest.mark.parametrize("group", ["nowhere", None, 5, ["named"]])
def test_NEG_an_unknown_group(group):
    one(problems(put("pins.3.group", group)), "pins[3].group")


@pytest.mark.parametrize("flags", [["hot"], ["discount_20", "hot"], [1], [["discount_20"]], "discount_20", None, {}])
def test_NEG_an_unknown_flag(flags):
    one(problems(put("pins.0.flags", flags)), "pins[0].flags")


def test_NEG_a_flag_twice():
    one(problems(put("pins.0.flags", ["weak_base", "weak_base"])), "pins[0].flags", "twice")


@pytest.mark.parametrize("i", [3, 4])
def test_NEG_a_flag_outside_a_cohort_group(i):
    one(problems(put(f"pins.{i}.flags", ["weak_base"])), f"pins[{i}].flags", "cohort")


def test_NEG_a_duplicate_pin():
    one(problems(lambda s: s["pins"].append(pin("named", "ZZAA", 9))), "pins[5]", "twice")


@pytest.mark.parametrize("reason", ["", "  ", None, "r" * 281, 3])
def test_NEG_an_empty_or_long_reason(reason):
    one(problems(put("pins.1.reason", reason)), "pins[1].reason")


@pytest.mark.parametrize("path, value", [
    ("seed_id", 1), ("seed_id", "Seed"), ("seed_id", "s" * 41), ("made_at", 20261228), ("made_at", "2026-13-01"), ("made_at", "2026-12-28T00:00Z"),
    ("origin.scan_run_id", 1), ("origin.scan_run_id", "0123"), ("origin.scan_run_id", "0123456789ABCDEF01234567"),
    ("origin.scan_at", 1798311217), ("origin.scan_at", "2026-12-26"), ("origin.scan_at", "2026-12-26T25:00:00Z"),
    ("verified.at", 1), ("verified.by", 2), ("verified.note", 3.5), ("verified.note", ""),
    ("groups.0.key", 1), ("groups.3.label", 1), ("groups.3.label", ""), ("groups.3.label", "x" * 61), ("groups.3.kind", 1),
    ("groups.3.kind", "other"), ("pins.4.asked", 12.5), ("pins.4.asked", ""), ("pins.4.asked", "x" * 61), ("pins.4.listing_note", 7),
    ("pins.4.listing_note", "x" * 501)])
def test_NEG_a_number_or_a_wrong_text_anywhere_else(path, value):
    found = problems(put(path, value))
    where = path.split(".")
    assert found and (f"{where[0]}[{where[1]}].{where[2]}" if len(where) == 3 else path) in found[0], found


@pytest.mark.parametrize("path", ["pins.0.rank", "groups.0.order", *(f"verified.{k}" for k in S._COUNTS)])
@pytest.mark.parametrize("value", [True, 2.0, 1.5, -1, "3"])
def test_NEG_a_count_is_a_whole_number(path, value):
    found = problems(put(path, value))
    assert len(found) == 1 and "not a whole number" in found[0]


def test_NEG_zero_is_a_count_but_not_a_rank_or_an_order():
    assert problems(put("pins.0.rank", 0)) and problems(put("groups.0.order", 0)) and problems(put("groups.0.order", None))
    s = made()
    s["pins"] = [p for p in s["pins"] if p["group"] == "sensors"]
    s["verified"].update(sales_pass=0, score100=0, discount_20=0)
    assert S.check(s) == []


def test_NEG_a_group_key_or_an_order_twice():
    one(problems(put("groups.3.order", 30)), "groups[3].order", "twice")
    found = problems(lambda s: s["groups"].append({"key": "named", "label": "Again", "kind": "named", "order": 50}))
    one(found, "groups[4].key", "twice")


@pytest.mark.parametrize("key, value", [("sales_pass", 2), ("sales_pass", 4), ("score100", 1), ("score100", 3), ("discount_20", 1),
                                        ("discount_20", 3)])
def test_NEG_a_verified_count_that_does_not_match_the_pins(key, value):
    one(problems(put(f"verified.{key}", value)), f"verified.{key}", "the pins hold")


@pytest.mark.parametrize("key, value", [("analyzed", 4), ("under15_adr6", 3), ("after_etf", 2)])
def test_NEG_the_verified_counts_only_go_down(key, value):
    one(problems(put(f"verified.{key}", value)), "more than", key)


def test_score100_is_counted_in_the_cohort_group_with_the_lowest_order():
    s = made()
    s["groups"][0]["order"], s["groups"][1]["order"] = 10, 20
    one(S.check(s), "verified.score100", "the pins hold 1")


@pytest.mark.parametrize("junk", [None, [], "seed", 5, {}, {"pins": 1, "groups": 2}, dict(made(), pins={}), dict(made(), groups=None),
                                  dict(made(), pins=[None]), dict(made(), groups=[1]), dict(made(), verified=None), dict(made(), origin=[])])
def test_NEG_junk_is_named_and_never_raises(junk):
    assert S.check(junk)


def test_the_flag_words_belong_to_the_day_of_the_scan():
    assert set(S.FLAGS) == {"discount_20", "weak_base"} and all(v.endswith("that day") for v in S.FLAGS.values())


# ───────────────────────────────────────────── docs
def test_docs_have_the_stores_shape():
    d = S.docs(made(), T0)
    assert set(d) == {"groups", "pins"} and [g["_id"] for g in d["groups"]] == ["cohort_all", "cohort_top", "named", "sensors"]
    assert d["groups"][3] == {"_id": "sensors", "label": "Sensors", "kind": "theme", "order": 40, "note": None, "created_at": T0,
                              "by": "import:seed_made_up"}
    assert d["pins"][0] == {
        "_id": "cohort_top|ZZAA", "group": "cohort_top", "symbol": "ZZAA", "status": "active", "rank": 1, "reason": "a made-up reason",
        "asked": None, "listing_note": None, "flags": ["discount_20", "weak_base"],
        "origin": {"seed_id": "seed_made_up", "scan_run_id": "0123456789abcdef01234567", "scan_at": "2026-12-26T18:53:37Z"},
        "added_at": T0, "added_by": "import:seed_made_up", "repinned_at": None, "archived_at": None, "archive_note": None, "review": None,
        "updated_at": T0, "rev": 1, "history": []}
    assert set(d["pins"][0]) == set(store.new_pin("g", "ZZAA", reason="r", now=T0, by="owner"))
    assert (d["pins"][4]["asked"], d["pins"][4]["listing_note"]) == ("ZZM", "class A; you asked for ZZM")


def test_NEG_origin_is_on_cohort_pins_only_and_the_counts_stay_out():
    d = S.docs(made(), T0)
    assert {p["_id"] for p in d["pins"] if p["origin"]} == {"cohort_top|ZZAA", "cohort_top|ZZAB", "cohort_all|ZZAC"}
    assert "verified" not in json.dumps(d, default=str) and "probe" not in json.dumps(d, default=str)
    d["pins"][0]["origin"]["seed_id"] = d["pins"][0]["flags"][0] = "changed"
    assert d["pins"][1]["origin"]["seed_id"] == "seed_made_up" and S.docs(made(), T0)["pins"][0]["flags"][0] == "discount_20"


def test_NEG_docs_and_plan_refuse_a_seed_with_a_problem():
    s = made()
    s["pins"][0]["rank"] = 1.5
    for call in (lambda: S.docs(s, T0), lambda: S.plan(s, {"groups": [], "pins": []})):
        with pytest.raises(ValueError, match="rank"):
            call()


# ───────────────────────────────────────────── plan
EMPTY = {"add": [], "same": [], "differs": [], "restorable": [], "archived_by_owner": [], "groups_add": []}
IDS = ["cohort_top|ZZAA", "cohort_top|ZZAB", "cohort_all|ZZAC", "named|ZZAA", "sensors|ZZM-A"]
UNDO = "import-undo:seed_made_up"


def archive(p, by, hours=1):
    at = T0 + timedelta(hours=hours)
    p.update(status="archived", archived_at=at, rev=p["rev"] + 1, history=p["history"] + [{"at": at, "act": "archive", "by": by, "text": None}])


def test_plan_on_an_empty_store_adds_everything_and_again_adds_nothing():
    assert S.plan(made(), {"groups": [], "pins": []}) == dict(EMPTY, add=IDS, groups_add=["cohort_all", "cohort_top", "named", "sensors"])
    d = S.docs(made(), T0)
    before = copy.deepcopy(d)
    assert S.plan(made(), d) == dict(EMPTY, same=IDS) and d == before


@pytest.mark.parametrize("field, value", [("rank", 7), ("flags", []), ("reason", "his own words"), ("asked", "x"), ("listing_note", "x"),
                                          ("origin", None)])
def test_a_changed_active_pin_differs(field, value):
    d = S.docs(made(), T0)
    d["pins"][0][field] = value
    assert S.plan(made(), d) == dict(EMPTY, differs=IDS[:1], same=IDS[1:])


def test_NEG_a_pin_he_archived_is_never_added_or_restored():
    d = S.docs(made(), T0)
    archive(d["pins"][0], "owner")
    archive(d["pins"][1], UNDO)
    archive(d["pins"][1], "owner", 2)                               # undone first, then his
    archive(d["pins"][2], "import-undo:another_seed")               # not this seed's undo
    d["pins"][3].update(status="archived")                          # no word of who
    assert S.plan(made(), d) == dict(EMPTY, archived_by_owner=IDS[:4], same=IDS[4:])


def test_a_pin_he_archived_in_the_store_is_archived_by_owner(monkeypatch):
    from tests._mcp_rs_fakes import fake_db
    monkeypatch.setattr(store, "WRITES_ON", True)
    d = S.docs(made(), T0)
    db = fake_db({store.PINS_COLL: d["pins"], store.GROUPS_COLL: d["groups"]})
    assert store.act({"act": "archive", "symbol": "ZZAB", "group": "cohort_top"}, now=T0, db=db)["state"] == "archived"
    out = S.plan(made(), {k: list(db[c].docs.values()) for k, c in (("groups", store.GROUPS_COLL), ("pins", store.PINS_COLL))})
    assert out["archived_by_owner"] == ["cohort_top|ZZAB"] and out["add"] == out["restorable"] == []


def test_an_undone_pin_is_restorable_with_new_text_and_after_a_second_undo():
    d = S.docs(made(), T0)
    for p in d["pins"]:
        archive(p, UNDO)
    assert S.plan(made(), d) == dict(EMPTY, restorable=IDS)
    s = made()
    s["pins"][0].update(reason="a corrected reason", rank=9)
    assert S.plan(s, d)["restorable"] == IDS
    for p in d["pins"]:                                              # imported again, then undone again
        p.update(status="active", archived_at=None, history=p["history"] + [{"at": T0, "act": "add", "by": "import:seed_made_up", "text": None}])
        archive(p, UNDO, 3)
    assert S.plan(s, d) == dict(EMPTY, restorable=IDS)


# ───────────────────────────────────────────── the source
def test_NEG_the_module_opens_nothing():
    tree = ast.parse(Path(S.__file__).read_text(encoding="utf-8"))
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not names & {"open", "Path", "read", "act", "_write_db", "handle", "update_one", "find", "read_text", "environ"}
