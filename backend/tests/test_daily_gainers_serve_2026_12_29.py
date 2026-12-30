"""Daily Gainers, the list answer (WP-B, 2026-12-29): the frozen payload, every state, every dated word. Hermetic: made-up
names, a fake handle that records what was asked and raises on any write."""
from __future__ import annotations

import copy
import json
import re
import socket
from datetime import datetime, timezone
from pathlib import Path

import pytest

from catalysts.medical import reaction as RX
from daily_gainers import constants as C
from daily_gainers import serve as SV

FIX = json.loads((Path(__file__).parent / "fixtures" / "daily_gainers_2026_12_29.json").read_text(encoding="utf-8"))
OUTSIDE_NULL = ("session", "prev_session", "coverage", "finality", "source", "counts", "empty_text")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a socket was opened")
    monkeypatch.setattr(socket.socket, "connect", refuse)


class Cursor(list):
    def sort(self, key, order):
        return Cursor(sorted(self, key=lambda d: d[key], reverse=order < 0))

    def limit(self, n):
        return Cursor(self[:n])


class Coll:
    """The two reads `store.py` makes. Any other call is an AttributeError, so a write cannot pass unseen."""
    def __init__(self, docs, log):
        self.docs, self.log = docs, log

    def _cut(self, doc, proj):
        doc = copy.deepcopy(doc)
        if proj == {"tiles": 0}:
            doc.pop("tiles", None)
        elif proj:
            doc = {k: v for k, v in doc.items() if k in proj or k == "_id"}
        return doc

    def find(self, q, proj=None):
        self.log.append(("find", C.COLL))
        return Cursor(self._cut(d, proj) for d in self.docs if d["_id"] <= q["_id"]["$lte"] and d.get("complete"))

    def find_one(self, q, proj=None):
        self.log.append(("find_one", C.COLL))
        return next((self._cut(d, proj) for d in self.docs if d["_id"] == q["_id"]), None)


class DB(dict):
    def __init__(self, *docs):
        self.log = []
        super().__init__({C.COLL: Coll(list(docs), self.log)})


class DownDB:
    def __getitem__(self, name):
        raise RuntimeError("down")


def et(y, m, d, h=12, mi=0, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=RX.ET)


def doc(**over):
    d = copy.deepcopy(FIX["doc"])
    d.update(over)
    return d


READY_AT = et(2026, 12, 30, 10)


# ── golden ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_golden_list_equals_the_frozen_payload():
    db = DB(doc())
    assert SV.payload(READY_AT, db=db) == FIX["list"]
    assert db.log == [("find", C.COLL)]                         # one find, nothing else


def test_a_naive_clock_is_utc():
    assert SV.payload(datetime(2026, 12, 30, 15, 0), db=DB(doc())) == FIX["list"]
    assert SV.payload(READY_AT.astimezone(timezone.utc), db=DB(doc())) == FIX["list"]


def test_the_list_carries_no_tiles_and_no_profile_rows():
    out = SV.payload(READY_AT, db=DB(doc()))
    assert "tiles" not in json.dumps(out)
    for r in out["rows"]:
        assert "rows" not in r["profile_daily"] and "blocks" not in r


# ── states ───────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now", [et(2026, 12, 29, 16, 0, 30), READY_AT, et(2026, 12, 30, 16, 0, 29)])
def test_ready_until_the_next_session_has_closed(now):
    out = SV.payload(now, db=DB(doc()))
    assert out["state"] == "ready" and out["session"] == "2026-12-29" and out["last_good"] is None
    assert out["status_text"] is None


def test_pending_from_the_next_close_until_the_pre_market():
    for now in (et(2026, 12, 30, 16, 0, 30), et(2026, 12, 31, 3, 59, 59)):
        out = SV.payload(now, db=DB(doc()))
        assert out["state"] == "pending" and out["expected_session"] == "2026-12-30"
        assert out["status_text"] == ("The 12-30 list is not built yet. Due before 04:00 ET 12-31. The nightly build is off.")
        assert out["current_until"] == "2026-12-31T16:00:30-05:00"


def test_stale_from_the_pre_market():
    out = SV.payload(et(2026, 12, 31, 4), db=DB(doc()))
    assert out["state"] == "stale" and out["status_text"] == "The 12-30 list is missing. The nightly build is off."


@pytest.mark.parametrize("now", [et(2026, 12, 30, 16, 0, 30), et(2026, 12, 31, 4)])
def test_NEGATIVE_an_old_list_is_never_under_rows(now):
    out = SV.payload(now, db=DB(doc()))
    assert out["rows"] == [] == out["groups"] and all(out[k] is None for k in OUTSIDE_NULL)
    good, ready = out["last_good"], FIX["list"]
    assert good == {k: ready[k] for k in ("session", "coverage", "finality", "rows", "groups")}
    assert out["last_success"] == ready["last_success"]


def test_never_says_so_and_offers_no_old_list():
    out = SV.payload(READY_AT, db=DB())
    assert out["state"] == "never" and out["status_text"] == "No list stored yet. The nightly build is off."
    assert out["last_good"] is None and out["last_success"] is None and out["expected_session"] == "2026-12-29"


def test_NEGATIVE_an_incomplete_or_later_doc_is_not_served():
    later = doc(_id="2026-12-30", session="2026-12-30", prev_session="2026-12-29")
    assert SV.payload(READY_AT, db=DB(doc(complete=False)))["state"] == "never"
    assert SV.payload(READY_AT, db=DB(doc(), later))["session"] == "2026-12-29"


def test_with_the_nightly_build_on_the_words_drop_the_off_sentence(monkeypatch):
    monkeypatch.setattr(C, "NIGHTLY_ON", True)
    texts = [SV.payload(now, db=DB(*docs))["status_text"] for now, docs in
             ((et(2026, 12, 30, 17), (doc(),)), (et(2026, 12, 31, 5), (doc(),)), (READY_AT, ()))]
    assert texts == ["The 12-30 list is not built yet. Due before 04:00 ET 12-31.", "The 12-30 list is missing.",
                     "No list stored yet."]
    assert SV.payload(READY_AT, db=DB(doc()))["nightly_on"] is True


def test_a_weekend_and_a_holiday_keep_the_last_sessions_list():
    d = doc(_id="2026-12-31", session="2026-12-31", prev_session="2026-12-30")
    for now in (et(2027, 1, 1), et(2027, 1, 2), et(2027, 1, 3, 23), et(2027, 1, 4, 15, 59)):
        out = SV.payload(now, db=DB(d))
        assert out["state"] == "ready" and out["session"] == "2026-12-31", now
        assert out["current_until"] == "2027-01-04T16:00:30-05:00"


def test_a_half_day_rolls_over_at_its_own_close():
    d = doc(_id="2026-11-25", session="2026-11-25", prev_session="2026-11-24")
    assert SV.payload(et(2026, 11, 27, 13, 0, 29), db=DB(d))["state"] == "ready"
    assert SV.payload(et(2026, 11, 27, 13, 0, 30), db=DB(d))["state"] == "pending"


# ── faults ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_read_fault_is_an_error_not_never():
    out = SV.payload(READY_AT, db=DownDB())
    assert out["state"] == "error" and out["status_text"] == "The list could not be read."
    assert out["expected_session"] is None and out["current_until"] is None and out["rows"] == []


def test_NEGATIVE_no_handle_is_an_error(monkeypatch):
    from daily_gainers import store
    monkeypatch.setattr(store, "default_db", lambda: None)
    assert SV.payload(READY_AT)["state"] == "error"


def _drop(key):
    return lambda d: d.pop(key)


@pytest.mark.parametrize("spoil", [
    _drop("rows"), _drop("coverage"), _drop("groups"), _drop("session"), _drop("built_at"),
    lambda d: d.update(rows=[{"symbol": "AAAA"}]), lambda d: d.update(session="2026-12-28"),
    lambda d: d["rows"][0]["blocks"].update(nearest=9), lambda d: d["coverage"].update(closed=None)])
def test_NEGATIVE_a_corrupt_doc_is_an_error(spoil):
    d = doc()
    spoil(d)
    out = SV.payload(READY_AT, db=DB(d))
    assert out["state"] == "error" and out["rows"] == [] and out["last_good"] is None


def test_every_state_has_the_same_keys():
    outs = [SV.payload(READY_AT, db=DB(doc())), SV.payload(et(2026, 12, 30, 17), db=DB(doc())),
            SV.payload(et(2026, 12, 31, 5), db=DB(doc())), SV.payload(READY_AT, db=DB()),
            *(SV.closed(s, READY_AT) for s in ("off", "owner_only", "error"))]
    assert [o["state"] for o in outs] == ["ready", "pending", "stale", "never", "off", "owner_only", "error"]
    assert {tuple(sorted(o)) for o in outs} == {tuple(sorted(FIX["list"]))}
    words = [o["status_text"] for o in outs[1:]]
    assert len(set(words)) == len(words) and SV.closed("off", READY_AT)["status_text"] == "Switched off."
    assert SV.closed("owner_only", READY_AT)["status_text"] == "Owner only."


# ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────
def blocks(**over):
    b = copy.deepcopy(FIX["doc"]["rows"][0]["blocks"])
    b.update(over)
    return b


S = "2026-12-29"


@pytest.mark.parametrize("over,status,text", [
    ({"nearest": None, "found": 3}, "broken", "Order blocks: 3 found, all broken by the 12-29 close"),
    ({"state": "none", "scan_bars": 22, "nearest": None}, "none", "No order block in 22 daily bars to 12-29"),
    ({"state": "none", "scan_bars": 20, "nearest": None}, "none", "No order block in 20 daily bars to 12-29"),
    ({"state": "none", "scan_bars": 19, "nearest": None}, "none",
     "Too few daily bars to look for an order block: 19 to 12-29"),
    ({"state": "none", "scan_bars": 6, "nearest": None}, "none", "Too few daily bars to look for an order block: 6 to 12-29"),
    ({"state": "no_bars", "nearest": None}, "no_bars", "No confirmed daily bars to 12-29"),
    ({"state": "scale_break", "note": "2026-12-11", "nearest": None}, "scale_break",
     "Order blocks not computed: price scale jump on 12-11"),
    ({"state": "error", "nearest": None}, "error", "Order blocks could not be computed")])
def test_zone_line_when_no_block_is_near(over, status, text):
    assert SV.zone_line(blocks(**over), S) == {"status": status, "text": text}


def test_status_words_all_carry_the_day_they_were_read_at():
    item = blocks()["items"][0]
    say = lambda **o: SV.block_status_text(dict(item, **o), S)     # noqa: E731
    assert say() == "intact at the 12-29 close"
    assert say(status="broken", broken_on="2026-12-11") == "broken 12-11, read at the 12-29 close"
    assert say(status="unknown", reason="no_later_close") == "too new to judge at the 12-29 close"
    assert say(status="unknown", reason="bad_close") == "could not be judged at the 12-29 close"


def test_NEGATIVE_no_undated_intact_or_broken_anywhere():
    texts = [r["zone_line"]["text"] for r in SV.payload(READY_AT, db=DB(doc()))["rows"]]
    texts.append(SV.zone_line(blocks(nearest=None), S)["text"])
    for t in texts:
        if "intact" in t or "broken" in t:
            assert re.search(r"\b12-29\b", t), t


def test_a_new_block_reads_unknown_and_one_session_is_singular():
    b = blocks()
    b["items"][0].update(status="unknown", reason="no_later_close", age_sessions=1, formed="2026-12-28")
    got = SV.zone_line(b, S)
    assert got["status"] == "unknown" and "formed 12-28 (1 session before 12-29) · too new to judge" in got["text"]


def test_prices_have_four_decimals_only_under_a_dollar():
    assert [SV.price(x) for x in (0.31, 0.99999, 1, 4.4238)] == ["0.3100", "1.0000", "1.00", "4.42"]
    b = blocks()
    b["items"][0].update(lo=0.8123, hi=1.05, invalidation=0.8123)
    assert "Order block 0.8123–1.05 ·" in SV.zone_line(b, S)["text"]


def test_profile_line_says_why_there_is_none():
    assert SV.profile_line(None, blocks(state="no_bars")) == "No volume profile: no confirmed daily bars"
    assert SV.profile_line(None, blocks(state="scale_break", note="2026-12-11")) == (
        "No volume profile: price scale jump on 12-11")
    assert SV.profile_line(None, blocks()) == "No volume profile: could not be computed"


def test_a_row_without_a_profile_is_served_with_null():
    d = doc()
    d["rows"][0]["profile_daily"] = None
    row = SV.payload(READY_AT, db=DB(d))["rows"][0]
    assert row["profile_daily"] is None and row["profile_line"].startswith("No volume profile: ")


def test_NEGATIVE_a_short_listing_never_prints_sixty():
    row = SV.payload(READY_AT, db=DB(doc()))["rows"][1]
    assert "22" in row["zone_line"]["text"] and "22 sessions" in row["profile_line"]
    assert "60" not in json.dumps({k: row[k] for k in ("zone_line", "profile_line")}) and "60" not in row["profile_daily"]["label"]


def _cov(source=C.SOURCE_CACHE, **over):
    d = doc(source=source)
    d["coverage"].update(over)
    return SV.payload(READY_AT, db=DB(d))["coverage"]


def test_coverage_words():
    assert _cov(state="complete", closed=4092, no_session_bar=0, exchange_missing=0) == {
        "state": "complete", "text": "4,092 stored names, all with a confirmed 12-29 close. Not the whole market."}
    assert _cov(source=C.SOURCE_GROUPED, state="complete", both=11321, exchange_missing=0)["text"] == (
        "11,321 listed names, whole market.")
    thin = _cov(closed=16, no_session_bar=0, exchange_missing=0)
    assert thin == {"state": "thin", "text": "Thin coverage: 16 of 4,092 stored names have a confirmed 12-29 close. "
                                             "Not the whole market."}


def _fin(**over):
    d = doc()
    d["finality"].update(over)
    return SV.payload(READY_AT, db=DB(d))["finality"]


def test_finality_words():
    one = "2026-12-29T16:30:12-05:00"
    assert _fin(last_as_of=one)["text"] == "Closes stored 12-29 16:30 ET. Volume can still change."
    assert _fin(last_as_of="2026-12-30T02:05:00-05:00")["text"] == (
        "Closes stored 12-29 16:30 to 12-30 02:05 ET. Volume can still change.")
    assert _fin(state="final", first_as_of=None, last_as_of=None) == {"state": "final", "text": "Final bars."}


def test_an_empty_list_is_ready_and_says_why():
    d = doc(rows=[], finality={"state": "closed", "first_as_of": None, "last_as_of": None})
    d["coverage"].update(exchange_missing=0)
    out = SV.payload(READY_AT, db=DB(d))
    assert out["state"] == "ready" and out["rows"] == [] and out["finality"] is None
    assert out["empty_text"] == "No stored name with a confirmed 12-29 close passed the filters."
    assert [g["key"] for g in out["groups"]] == list(C.GROUP_KEYS)


def test_notes_follow_the_constants_and_the_map(monkeypatch):
    d = doc()
    d["coverage"]["exchange_missing"] = 0
    assert SV.notes(d) == [n for i, n in enumerate(FIX["list"]["notes"]) if i != 1] == SV.notes()
    d["levered_map"]["state"] = "stale"
    assert "The leverage map was stale when the 12-29 list was built, so leverage can be unknown." in SV.notes(d)
    assert SV.notes(d)[-1] == "Display only. No proven edge."
    monkeypatch.setattr(C, "MIN_CLOSE", 2.0)
    monkeypatch.setattr(C, "TOP_N", 7)
    assert "At least $2.00" in SV.notes()[0] and "top 7." in SV.notes()[0]


@pytest.mark.parametrize("now", [et(2026, 12, 30, 17), et(2026, 12, 31, 5)])
def test_NEGATIVE_beside_an_old_list_every_note_about_it_names_its_day(now):
    d = doc()
    d["levered_map"]["state"] = "stale"
    out = SV.payload(now, db=DB(d))
    about = [n for n in out["notes"] if n not in SV.notes()]
    assert out["last_good"] and len(about) == 2 and all("the 12-29 list" in n for n in about)


def test_a_group_that_shows_fewer_than_it_counts_says_which():
    g = {x["key"]: x for x in SV.payload(READY_AT, db=DB(doc()))["groups"]}
    assert len(g["not_final"]["rows"]) < g["not_final"]["total"]
    assert g["not_final"]["note"].endswith("Only names that would have made the list are shown.")
    assert all("would have made" not in g[k]["note"] for k in ("split_held", "no_session_bar"))        # those show every name


def test_NEGATIVE_banned_words_are_nowhere():
    src = Path(SV.__file__).read_text(encoding="utf-8") + json.dumps(SV.payload(READY_AT, db=DB(doc())))
    assert not re.search("bounc|institution|resting|displacement|footprint", src, re.I) and "@" not in src
