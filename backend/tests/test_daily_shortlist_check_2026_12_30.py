"""Daily Shortlist: one sent report against its own text. The two fixtures give exactly their stored document; every invented
ticker, cut number and wrong shape is refused. The known limits are pinned as accepted: the page shows the full text for them.
"""
from __future__ import annotations

import copy
import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from daily_shortlist import check as K
from daily_shortlist import constants as C

HERE = Path(__file__).parent / "fixtures"
SAMPLE, LEVELS = (json.loads((HERE / name).read_text(encoding="utf-8"))
                  for name in ("daily_shortlist_2026_12_30.json", "daily_shortlist_levels_2026_12_30.json"))
BOTH = pytest.mark.parametrize("fix", [SAMPLE, LEVELS], ids=["sample", "levels"])
NOTHING = "Nothing was saved."


def at(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


NOW = at(SAMPLE["now"])


@pytest.fixture(autouse=True)
def no_net(monkeypatch):
    def refuse(self, addr, *a):
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket.socket, "connect", refuse)


def post(fix=SAMPLE, **top) -> dict:
    return dict(copy.deepcopy(fix["post"]), **top)


def row(symbol, **said) -> dict:
    return dict({"symbol": symbol, "words": None, "trigger": None, "stop": None, "target": None}, **said)


def with_group(key, fix=SAMPLE, **fields) -> dict:
    body = post(fix)
    body["groups"][key].update(fields)
    return body


def refused(body, state, *words, now=NOW):
    with pytest.raises(K.Refused) as no:
        K.read_report(body, now)
    assert no.value.state == state, no.value.text
    assert no.value.text.endswith(NOTHING)
    for w in words:
        assert w in no.value.text
    return no.value.text


# ───────────────────────────────────────────── what is stored
@BOTH
def test_a_report_becomes_exactly_its_document(fix):
    body = post(fix)
    assert K.read_report(body, at(fix["doc"]["received_at"])) == fix["doc"]
    assert body == fix["post"], "the sent report itself is not touched"


def test_a_left_out_row_field_is_null_and_a_z_time_is_read():
    body = with_group("gajjala_watch", rows=[{"symbol": "DFLI"}])
    body["reported_at"] = "2026-12-30T13:10:00Z"
    doc = K.read_report(body, NOW)
    assert doc["groups"]["gajjala_watch"]["rows"] == [row("DFLI")]
    assert (doc["_id"], doc["reported_at"]) == ("2026-12-30T13:10:00Z", "2026-12-30T13:10:00Z")


def test_the_same_name_may_stand_in_two_groups():
    assert K.read_report(post(LEVELS), NOW)["groups"]["gajjala_watch"]["rows"][1]["symbol"] == "ZZBB"


def test_nothing_is_reordered():
    rows = SAMPLE["post"]["groups"]["luk_watch"]["rows"][::-1]
    assert K.read_report(with_group("luk_watch", rows=rows), NOW)["groups"]["luk_watch"]["rows"] == rows


# ───────────────────────────────────────────── not in the report
@pytest.mark.parametrize("symbol", ["NVDA", "SAI", "TSE", "ZZBB"])
def test_NEG_a_ticker_that_is_not_in_the_text(symbol):
    refused(with_group("luk_watch", rows=[row(symbol)]), "not_in_report", "luk_watch", symbol)


@pytest.mark.parametrize("symbol", ["TSEM1", "TSEM13", "TSEM130", "TSEM130.83", "LSCC181"])
def test_NEG_a_ticker_with_a_digit(symbol):
    refused(with_group("luk_watch", rows=[row(symbol)]), "bad_symbol", "luk_watch", symbol)


@pytest.mark.parametrize("symbol", ["sail", "Sail", " SAIL", "SAIL ", "$SAIL", "SAIL 28", "^VIX", "ABCDEFGHIJK"])
def test_NEG_a_ticker_as_the_list_does_not_write_it(symbol):
    refused(with_group("luk_watch", rows=[row(symbol)]), "bad_symbol")


SAMPLE_CUTS = ("28.6", "8.60", ".60", "28.", "tend", "extend", "onfirmed A+", "130.8")
LEVELS_CUTS = ("234.50", "1", "1,234", ",234.50", "4.0", "5:55 ET")


@pytest.mark.parametrize("field", ["words", "trigger", "stop", "target"])
@pytest.mark.parametrize("fix, key, symbol, cut", [(SAMPLE, "luk_watch", "SAIL", c) for c in SAMPLE_CUTS]
                         + [(LEVELS, "luk_short", "ZZAA", c) for c in LEVELS_CUTS])
def test_NEG_a_part_of_a_number_or_a_word_in_a_row(fix, key, symbol, cut, field):
    refused(with_group(key, fix, rows=[row(symbol, **{field: cut})]), "not_in_report", key, field, cut)


@pytest.mark.parametrize("field", ["note", "source", "as_of"])
@pytest.mark.parametrize("cut", SAMPLE_CUTS + ("a made-up note",))
def test_NEG_a_group_text_that_is_not_in_the_text(field, cut):
    refused(with_group("luk_buy", **{field: cut}), "not_in_report", "luk_buy", field, cut)


def test_NEG_a_data_time_that_is_not_in_the_text():
    refused(post(data_as_of="15:55 ET"), "not_in_report", "data_as_of", "15:55 ET")


@pytest.mark.parametrize("number", ["28.60", "130.83"])
def test_NEG_two_numbers_with_only_a_comma_between_fail_closed(number):
    assert not K.has_text(number, "SAIL 28.60,130.83")


def test_blanks_are_one_blank_on_both_sides():
    assert K.has_text("over  the\nbase", "ZZBB over the   base, trigger") and K.has_text("over the base", "over\nthe base")


def test_the_known_limits_are_accepted():
    """The check cannot see these. The page shows the full text as sent, for him to compare."""
    body = with_group("luk_buy", rows=[row("SAIL", trigger="28.60", stop="181.50")])        # a Watch name as Buy, LSCC's number as its stop
    body["groups"]["gajjala_aplus"] = dict(body["groups"]["gajjala_aplus"], stated=True, rows=[row("DFLI")])
    del body["groups"]["luk_watch"]["rows"][2]                                              # LSCC left out
    doc = K.read_report(body, NOW)
    assert doc["groups"]["luk_buy"]["rows"] == [row("SAIL", trigger="28.60", stop="181.50")]
    assert doc["groups"]["gajjala_aplus"]["rows"] == [row("DFLI")] and doc["raw_text"] == SAMPLE["post"]["raw_text"]
    assert K.has_text("5", "stop -5%")
    refused(with_group("minervini_short_term", note="confirmed A+"), "not_in_report", "minervini_short_term", "note")    # "no" cut off: seen


@pytest.mark.parametrize("said", ["no confirmed A+", "No confirmed A+", "not confirmed A+", "Not  confirmed A+", "no\nconfirmed A+"])
def test_NEG_a_no_or_not_cut_off_the_front(said):
    body = with_group("minervini_short_term", note="confirmed A+")
    body["raw_text"] = body["raw_text"].replace("no confirmed A+", said)
    refused(body, "not_in_report", "minervini_short_term note", "confirmed A+")
    body["groups"]["minervini_short_term"]["note"] = said
    assert K.read_report(body, NOW)["groups"]["minervini_short_term"]["note"] == said


@pytest.mark.parametrize("said", ["confirmed A+", "one confirmed A+", "casino confirmed A+", "no confirmed A+ at 08:00, confirmed A+ at 08:05"])
def test_a_plain_confirmed_still_passes(said):
    body = with_group("minervini_short_term", note="confirmed A+")
    body["raw_text"] = body["raw_text"].replace("no confirmed A+", said)
    assert K.read_report(body, NOW)["groups"]["minervini_short_term"]["note"] == "confirmed A+"


@pytest.mark.parametrize("level, text", [("45", "at 10:45 ET"), ("10", "at 10:45 ET"), (":45", "at 10:45 ET"), ("10:", "at 10:45 ET"),
                                         ("28", "28M shares"), ("1.5", "1.5B"), ("30", "on 2026-12-30"), ("12", "on 2026-12-30"),
                                         ("2026", "on 2026-12-30"), ("30", "on 12/30"), ("12", "on 12/30"), ("234.50", "ZZAA 1,234.50"),
                                         ("over 28", "over 28M shares")])
@pytest.mark.parametrize("field", ["trigger", "stop", "target"])
def test_NEG_a_level_that_is_a_part_of_a_time_a_date_or_an_amount(level, text, field):
    body = with_group("luk_watch", rows=[row("SAIL", **{field: level})])
    body["raw_text"] = SAMPLE["post"]["raw_text"] + " " + text
    refused(body, "not_in_report", "luk_watch SAIL " + field, level)


@pytest.mark.parametrize("level, text", [("28.60", "SAIL 28.60"), ("28.60", "SAIL 28.60, 10:45 ET"), ("28.60", "SAIL 28.60."), ("130.83", "TSEM130.83,LSCC181.50"),
                                         ("28", "28M shares, trigger 28"), ("28.60", "trigger:28.60"), ("1,234.50", "ZZAA 1,234.50"),
                                         ("10:45 ET", "at 10:45 ET"), ("28M", "28M shares"), ("2026-12-30", "on 2026-12-30"), ("-5%", "stop -5%")])
def test_a_whole_level_or_time_still_passes(level, text):
    assert K.has_text(level, text)


# ───────────────────────────────────────────── the shape
@pytest.mark.parametrize("key", C.GROUP_KEYS)
def test_NEG_each_group_has_to_be_there(key):
    body = post()
    del body["groups"][key]
    refused(body, "bad_shape", key)


@pytest.mark.parametrize("key", K.TOP_KEYS)
def test_NEG_each_top_key_has_to_be_there(key):
    body = post()
    del body[key]
    refused(body, "bad_shape", key)


@pytest.mark.parametrize("key", K.GROUP_FIELDS)
def test_NEG_each_group_key_has_to_be_there(key):
    body = post()
    del body["groups"]["luk_buy"][key]
    refused(body, "bad_shape", "luk_buy", key)


def test_NEG_a_row_without_its_ticker():
    refused(with_group("luk_watch", rows=[{"words": "28.60"}]), "bad_shape", "luk_watch", "symbol")


@pytest.mark.parametrize("place", ["top", "groups", "group", "row"])
def test_NEG_an_unknown_key_at_each_level(place):
    body = post()
    spot = {"top": body, "groups": body["groups"], "group": body["groups"]["luk_watch"], "row": body["groups"]["luk_watch"]["rows"][0]}[place]
    spot["price\ud800"] = "28.60"
    refused(body, "bad_shape", "not known").encode("utf-8")


@pytest.mark.parametrize("field", ["words", "trigger", "stop", "target", "symbol"])
@pytest.mark.parametrize("value", [28.6, 28, True, ["28.60"], {"x": 1}, "", "  \n"])
def test_NEG_a_row_value_that_is_not_text(field, value):
    refused(with_group("luk_watch", rows=[row("SAIL", **{field: value}) if field != "symbol" else row(value)]), "bad_shape", "luk_watch", field)


@pytest.mark.parametrize("body", [None, [], "x", 1, {}, post(v=2), post(v="1"), post(v=True), post(v=1.0), post(source=None), post(source=" "),
                                  post(source=5), post(raw_text=None), post(raw_text=""), post(data_as_of=1555), post(reported_at=None),
                                  post(reported_at=1767100200), post(groups=[]), post(groups=None), post(source="\ud800")])
def test_NEG_a_wrong_type_at_the_top(body):
    refused(body, "bad_shape")


@pytest.mark.parametrize("fields", [dict(stated=None), dict(stated=1), dict(stated="true"), dict(rows=None), dict(rows={}), dict(rows=["SAIL"]),
                                    dict(rows=[None]), dict(note=1), dict(source=""), dict(as_of=[])])
def test_NEG_a_wrong_type_in_a_group(fields):
    refused(with_group("luk_buy", **fields), "bad_shape", "luk_buy")
    body = post()
    body["groups"]["luk_buy"] = []
    refused(body, "bad_shape", "luk_buy")


def test_NEG_not_stated_with_rows():
    refused(with_group("gajjala_watch", stated=False), "bad_shape", "gajjala_watch")


def test_NEG_the_same_ticker_twice_in_one_group():
    refused(with_group("luk_watch", rows=[row("SAIL"), row("TSEM"), row("SAIL", words="28.60")]), "duplicate", "luk_watch", "SAIL")


def test_NEG_over_each_limit_is_refused_and_never_cut(monkeypatch):
    for body in (post(source="s" * (C.TEXT_MAX + 1)), with_group("luk_buy", note="n" * (C.TEXT_MAX + 1)),
                 with_group("luk_watch", rows=[row("SAIL", words="w" * (C.TEXT_MAX + 1))]),
                 post(raw_text=SAMPLE["post"]["raw_text"] + " " * C.RAW_MAX)):
        refused(body, "bad_shape", "over")
    names = [a + b for a in "ABCDEFGH" for b in "ABCDEFGHIJ"][:C.ROWS_MAX + 1]
    full = post(raw_text=SAMPLE["post"]["raw_text"] + " " + " ".join(names))
    full["groups"]["luk_buy"]["rows"] = [row(n) for n in names]
    refused(full, "bad_shape", "luk_buy", str(C.ROWS_MAX))
    full["groups"]["luk_buy"]["rows"].pop()
    assert len(K.read_report(full, NOW)["groups"]["luk_buy"]["rows"]) == C.ROWS_MAX


def test_at_each_text_limit_it_is_kept_whole():
    long = "x" * C.TEXT_MAX
    body = with_group("luk_buy", note=long)
    body["raw_text"] = (body["raw_text"] + " " + long).ljust(C.RAW_MAX)
    doc = K.read_report(dict(body, source=long), NOW)
    assert (doc["groups"]["luk_buy"]["note"], doc["source"], len(doc["raw_text"])) == (long, long, C.RAW_MAX)


# ───────────────────────────────────────────── the time
@pytest.mark.parametrize("text", ["2026-12-30T08:10:00", "2026-12-30", "today", "08:10 ET", "2026-13-01T08:10:00-05:00", "Z",
                                  "0001-01-01T00:00:00+05:00", "0001-01-01T00:00:00Z", "0001-01-01T04:00:00+00:00"])
def test_NEG_a_time_without_an_offset_or_unreadable(text):
    refused(post(reported_at=text), "bad_time", "reported_at")


def test_NEG_a_time_later_than_now():
    late = (NOW + timedelta(seconds=1)).isoformat()
    refused(post(reported_at=late), "bad_time", "later")
    assert K.read_report(post(reported_at=NOW.isoformat()), NOW)["_id"] == K.utc_text(NOW)


def test_the_id_is_the_same_moment_in_any_offset():
    ids = {K.read_report(post(reported_at=t), NOW)["_id"] for t in ("2026-12-30T08:10:00-05:00", "2026-12-30T13:10:00+00:00", "2026-12-30T14:10:00+01:00")}
    assert ids == {"2026-12-30T13:10:00Z"} and K.utc_text(datetime(2026, 1, 2, 3, 4, 5, 6, tzinfo=timezone.utc)) == "2026-01-02T03:04:05Z"
