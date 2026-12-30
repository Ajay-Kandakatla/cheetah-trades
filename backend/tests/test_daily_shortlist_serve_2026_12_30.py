"""Daily Shortlist: the page's answer equals what was sent, field by field, and an empty group stays a group."""
from __future__ import annotations

import copy
import json

import pytest

from daily_shortlist import check as K
from daily_shortlist import constants as C
from daily_shortlist import serve as SV
from tests._mcp_rs_fakes import FakeDb
from tests.test_daily_shortlist_check_2026_12_30 import BOTH, LEVELS, NOW, SAMPLE, at, no_net, post, row, with_group  # noqa: F401

KEYS = ["luk_watch", "luk_buy", "luk_short", "gajjala_watch", "gajjala_aplus", "antonacci_strict", "antonacci_legacy", "minervini_short_term",
        "previous_runners"]


def world(*stored) -> FakeDb:
    db = FakeDb()
    for doc in stored:
        db[C.COLL].insert_one(copy.deepcopy(doc))
    return db


def groups(answer) -> dict:
    return {g["key"]: g for s in answer["report"]["sections"] for g in s["groups"]}


def sent(body) -> dict:
    """Checked, stored and served."""
    return SV.payload(NOW, db=world(K.read_report(body, NOW)))


# ───────────────────────────────────────────── report parity
@BOTH
def test_the_whole_answer_is_the_frozen_one(fix):
    assert SV.payload(at(fix["now"]), db=world(fix["doc"])) == fix["served"]


@BOTH
def test_every_group_and_row_equals_what_was_sent(fix):
    got = groups(SV.payload(NOW, db=world(fix["doc"])))
    assert list(got) == KEYS == list(C.GROUP_KEYS) and set(got) == set(fix["post"]["groups"])
    for key, group in fix["post"]["groups"].items():
        assert {k: v for k, v in got[key].items() if k not in ("key", "label")} == group, key
        assert [list(r) for r in got[key]["rows"]] == [["symbol", "words", "trigger", "stop", "target"]] * len(group["rows"])


def test_numbers_stay_text_as_written():
    got = groups(SV.payload(NOW, db=world(SAMPLE["doc"])))
    assert [(r["symbol"], r["words"]) for r in got["luk_watch"]["rows"]] == [("SAIL", "28.60"), ("TSEM", "130.83"), ("LSCC", "181.50")]
    assert all(r[f] is None for g in got.values() for r in g["rows"] for f in ("trigger", "stop", "target")), "a bare number is not called a trigger"


def test_a_row_keeps_exactly_the_levels_it_was_sent_with():
    got = groups(SV.payload(NOW, db=world(LEVELS["doc"])))
    assert got["luk_buy"]["rows"] == [row("ZZBB", words="over the base", trigger="28.60", stop="27.10", target="31.25")]
    assert got["gajjala_aplus"]["rows"] == [row("ZZCC", trigger="4.05", stop="3.80")]
    assert got["luk_short"]["rows"] == [row("ZZAA", trigger="1,234.50")]


@BOTH
def test_a_shuffled_order_comes_back_shuffled(fix):
    body = post(fix)
    for group in body["groups"].values():
        group["rows"] = group["rows"][1:] + group["rows"][:1]
    assert body["groups"] != fix["post"]["groups"]
    got = groups(sent(body))
    assert {k: got[k]["rows"] for k in KEYS} == {k: body["groups"][k]["rows"] for k in KEYS}


def left_out():
    body = post()
    del body["groups"]["luk_watch"]["rows"][2]
    return body


@pytest.mark.parametrize("body", [left_out(), with_group("gajjala_watch", stated=False, rows=[]), with_group("luk_buy", rows=[row("SAIL", words="28.60")])],
                         ids=["LSCC left out", "a false not-stated", "SAIL as Buy"])
def test_a_name_left_out_or_misplaced_still_comes_with_the_full_text(body):
    out = sent(body)
    assert out["state"] == "ready" and out["report"]["raw_text"] == SAMPLE["post"]["raw_text"]
    assert groups(out)["luk_buy"]["rows"] == body["groups"]["luk_buy"]["rows"]


def test_bb_extended_is_the_reports_own_words_and_no_row():
    got = groups(SV.payload(NOW, db=world(SAMPLE["doc"])))
    assert got["luk_watch"]["note"] == "BB extended" and "BB" not in {r["symbol"] for g in got.values() for r in g["rows"]}


# ───────────────────────────────────────────── empty groups
def test_empty_groups_are_there_and_say_whether_they_were_mentioned():
    got = groups(SV.payload(NOW, db=world(SAMPLE["doc"])))
    assert list(got) == KEYS
    assert {k: g["stated"] for k, g in got.items() if g["rows"] == []} == {"luk_buy": True, "luk_short": True, "gajjala_aplus": False,
                                                                          "antonacci_strict": False}


def test_a_report_with_nine_empty_groups_is_a_report():
    body = post()
    body["groups"] = {k: {"stated": True, "note": None, "source": None, "as_of": None, "rows": []} for k in KEYS}
    out = sent(body)
    assert out["state"] == "ready" and list(groups(out)) == KEYS and out["history"][0]["names"] == 0


def test_no_report_at_all(monkeypatch):
    assert SV.payload(NOW, db=world()) == SAMPLE["served_empty"]
    monkeypatch.setattr(C, "WRITES_ON", True)
    assert SV.payload(NOW, db=world())["text"] == "No report stored yet."


# ───────────────────────────────────────────── time and history
def test_the_newest_is_on_top_and_an_older_one_opens_by_its_id():
    db = world(LEVELS["doc"], SAMPLE["doc"])
    top = SV.payload(NOW, db=db)
    assert (top["report"]["id"], top["report"]["is_latest"], top["history_total"]) == (SAMPLE["doc"]["_id"], True, 2)
    assert top["history"] == SAMPLE["served"]["history"] + LEVELS["served"]["history"]
    old = SV.payload(NOW, LEVELS["doc"]["_id"], db)
    assert old["report"] == dict(LEVELS["served"]["report"], is_latest=False) and old["history"] == top["history"]
    assert (old["report"]["today"], old["report"]["day_text"]) == (False, "Not today's report.")


@pytest.mark.parametrize("now, today", [("2026-12-31T04:59:00Z", True), ("2026-12-31T05:00:00Z", False)])
def test_today_is_the_new_york_day(now, today):
    assert SV.payload(at(now), db=world(SAMPLE["doc"]))["report"]["today"] is today


@pytest.mark.parametrize("junk", ["2026-12-01T00:00:00Z", "", "latest", "{}", "x" * 500])
def test_NEG_an_unknown_id_is_not_found_and_never_another_report(junk):
    out = SV.payload(NOW, junk, world(SAMPLE["doc"]))
    assert (out["state"], out["text"], out["report"]) == ("not_found", "That report is not stored.", None)
    assert out["history"] == SAMPLE["served"]["history"] and out["history_total"] == 1


def test_NEG_a_store_that_is_down_is_an_error_never_an_empty_page():
    down = FakeDb(fail_names=[C.COLL])
    for asked in (None, SAMPLE["doc"]["_id"]):
        assert SV.payload(NOW, asked, down) == SV.closed("error") != SV.payload(NOW, asked, world())
    assert SV.closed("error")["text"] == "The report could not be read."


def test_NEG_the_digest_is_not_served_and_reading_writes_nothing():
    db = world(SAMPLE["doc"], LEVELS["doc"])
    assert "digest" not in json.dumps(SV.payload(NOW, db=db)) and {w for _n, w in db.write_calls()} == {"insert_one"}


@pytest.mark.parametrize("state", ["off", "error"])
def test_a_closed_answer_keeps_the_shape(state):
    out = SV.closed(state)
    assert set(out) == set(SAMPLE["served"]) and (out["state"], out["report"], out["history"], out["history_total"]) == (state, None, [], 0)
