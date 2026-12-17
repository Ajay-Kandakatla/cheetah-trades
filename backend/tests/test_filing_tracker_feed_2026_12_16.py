"""📑 Filings tab — WP-A `filing_tracker.feed` (spec `filings` rev 2 §3.2, §4 WP-A).

Hermetic: a fake getter and an in-memory Mongo stand-in; the default getter (`stocktwits_client.fetch_user_stream`)
is never reached. The fixture is the 49 @FilingTracker messages captured on 2026-12-16 (04:00 ET onward), trimmed to
the fields feed.py reads. StockTwits is never re-fetched for it.
"""
from __future__ import annotations

import ast
import calendar
import copy
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import stocktwits_client as SC
from filing_tracker import feed as F

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "filingtracker_2026_12_16.json"
NOW = datetime(2026, 12, 17, 1, 30, tzinfo=timezone.utc)          # 2026-12-16 20:30 ET


# ───────────────────────────────────────────── fakes
class _Res:
    def __init__(self, upserted_id=None):
        self.upserted_id = upserted_id


def _match(doc, q):
    for k, cond in q.items():
        v = doc.get(k)
        if isinstance(cond, dict):
            for op, x in cond.items():
                if v is None:
                    return False
                if op == "$gte" and not v >= x:
                    return False
                if op == "$lte" and not v <= x:
                    return False
                if op == "$lt" and not v < x:
                    return False
                if op == "$gt" and not v > x:
                    return False
        elif v != cond:
            return False
    return True


class _Cursor(list):
    def sort(self, keys):
        out = list(self)
        for k, d in reversed(keys):
            out.sort(key=lambda x: x.get(k), reverse=(d == -1))
        return _Cursor(out)


class FakeColl:
    def __init__(self):
        self.docs = {}
        self.writes = 0

    def update_one(self, flt, upd, upsert=False):
        self.writes += 1
        _id = flt["_id"]
        new = _id not in self.docs
        doc = self.docs.setdefault(_id, {"_id": _id})
        doc.update(copy.deepcopy(upd.get("$set") or {}))
        if new:
            doc.update(copy.deepcopy(upd.get("$setOnInsert") or {}))
        return _Res(_id if new else None)

    def replace_one(self, flt, doc, upsert=False):
        self.writes += 1
        self.docs[flt["_id"]] = copy.deepcopy(doc)

    def find_one(self, flt):
        d = self.docs.get(flt["_id"])
        return copy.deepcopy(d) if d else None

    def find(self, q=None):
        return _Cursor(copy.deepcopy(d) for d in self.docs.values() if _match(d, q or {}))

    def count_documents(self, q):
        return sum(1 for d in self.docs.values() if _match(d, q))


class FakeDB(dict):
    def __missing__(self, k):
        self[k] = FakeColl()
        return self[k]


class BrokenDB(dict):
    def __getitem__(self, k):
        raise RuntimeError("mongo down")


def _fixture():
    return json.loads(FIXTURE.read_text())["messages"]


def _pre_floor(msgs):
    """The capture holds NO pre-floor message (dump.py dropped them). These three are SYNTHESIZED here: clones of
    three fixture messages with ids below the smallest id and `created_at` before 2026-12-16 09:00 UTC."""
    low = min(m["id"] for m in msgs)
    out = []
    for i, (src, created) in enumerate(zip(msgs[-3:], ("2026-12-16T08:59:59Z", "2026-12-16T03:00:00Z",
                                                        "2026-12-15T22:00:00Z"))):
        c = copy.deepcopy(src)
        c["id"] = low - 1 - i
        c["created_at"] = created
        out.append(c)
    return out


def _walk_like(msgs):
    """What `_walk` hands back: each message carries `_epoch` from `parse_created_at`."""
    out = copy.deepcopy(msgs)
    for m in out:
        m["_epoch"] = SC.parse_created_at(m.get("created_at"))
    return out


class Getter:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, handle, *, max_pages, stop_before_epoch):
        self.calls.append({"handle": handle, "max_pages": max_pages, "stop": stop_before_epoch})
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return copy.deepcopy(a)


def _ok(msgs, pages=2):
    return {"ok": True, "reason": None, "reason_code": "ok", "messages": _walk_like(msgs), "pages": pages}


def _msg(mid, body, created="2026-12-16T15:00:00Z", prices=None, symbols=None, links=None, user=None):
    return {"id": mid, "body": body, "created_at": created,
            "user": user or {"id": F.FT_USER_ID, "username": "FilingTracker"},
            "symbols": symbols or [], "prices": prices or [], "links": links or []}


@pytest.fixture
def db():
    return FakeDB()


@pytest.fixture
def rows():
    return {r["msg_id"]: r for r in (F.parse_post(m) for m in _fixture())}


# ───────────────────────────────────────────── constants
def test_floor_is_0400_et_on_12_16_and_the_fixture_is_49_post_floor_messages():
    assert F.FT_FLOOR_EPOCH == calendar.timegm(time.strptime("2026-12-16 09:00:00", "%Y-%m-%d %H:%M:%S"))
    assert F.FT_FLOOR_DAY == "2026-12-16"
    msgs = _fixture()
    assert len(msgs) == 49
    assert all(SC.parse_created_at(m["created_at"]) >= F.FT_FLOOR_EPOCH for m in msgs)
    assert all("_epoch" not in m for m in msgs)


def test_NEG_cadence_constants_equal_the_borrow_ones():
    from short_interest import borrow as B
    assert F.FT_REFRESH_MIN == B.BR_REFRESH_MIN
    assert F.FT_ERROR_RETRY_MIN == B.BR_ERROR_RETRY_MIN
    assert F.FT_KICK_MIN_SEC == B.BR_KICK_MIN_SEC
    assert F.FT_STALE_MIN == B.BR_STALE_MIN
    assert F.FT_RETRY_AFTER_SEC == B.BR_RETRY_AFTER_SEC
    assert F.FT_GAP_STRIKES == B.BR_ERROR_STRIKES


# ───────────────────────────────────────────── parse positives (the 49 captured posts)
def test_all_49_messages_yield_a_row_with_exactly_row_fields(rows):
    assert len(rows) == 49 and None not in rows
    for r in rows.values():
        assert tuple(r.keys()) == F.ROW_FIELDS
        assert r["kind"] in F.KINDS
        assert r["day_et"] == "2026-12-16"
    kinds = {k: sum(1 for r in rows.values() if r["kind"] == k) for k in F.KINDS}
    assert sum(kinds.values()) == 49
    assert kinds == {"insider_buy": 22, "cluster_buy": 19, "insider_sell": 4, "other": 4}


def test_hand_checked_rows(rows):
    r = rows[671843352]
    assert (r["kind"], r["symbol"], r["insider_price"], r["shares"], r["value_usd"]) == \
        ("insider_sell", "RCUS", 14.59, 5_900_000.0, 86_000_000.0)
    assert r["who"] == "10% Owner" and r["cluster"] is False and r["parse"] == "single"
    assert r["posted_et"] == "2026-12-16 20:10:17" and r["posted_at"] == "2026-12-17T01:10:17Z"
    assert r["link"] == "https://filingtracker.ai/filing/1724521/0001123292-26-001696?doc=form4.xml"
    assert isinstance(r["st_price"], float) and r["st_price"] == 16.30
    n = rows[671827165]
    assert (n["kind"], n["symbol"], n["insider_price"], n["who"]) == ("insider_buy", "NXGL", 5.50, "Interim CEO")


def test_cluster_row_with_en_dash_filed_text(rows):
    clusters = [r for r in rows.values() if r["kind"] == "cluster_buy"]
    assert len(clusters) == 19 and all(r["cluster"] and r["parse"] == "cluster" for r in clusters)
    dash = [r for r in clusters if r["filed_text"] == "Dec 14 – Dec 16"]
    assert dash, [r["filed_text"] for r in clusters]
    clf = rows[671764163]
    assert clf["insiders_n"] == 3 and clf["insiders_noun"] == "insiders"
    assert clf["who"] == "President and CFO, EVP & President, Chairman and CEO"      # &amp; unescaped
    capl = rows[671826416]
    assert capl["who"] is None and capl["insiders_noun"] == "directors" and capl["forms_n"] == 5


def test_rbcaa_buy_and_sell_and_mtdr_two_rows(rows):
    rb = sorted(r["kind"] for r in rows.values() if r["symbol"] == "RBCAA")
    assert rb == ["insider_buy", "insider_sell"]
    assert len([r for r in rows.values() if r["symbol"] == "MTDR"]) == 2


def test_several_symbol_post_body_cashtags_first_then_symbols(rows):
    r = rows[671842322]
    assert r["symbols"] == ["XRPN", "TLWR", "AMAC"]
    assert r["symbol"] is None and r["kind"] == "other" and r["parse"] == "none"
    assert "TLWR" not in r["st_prices"] and r["st_prices"] == {"XRPN": 7.16, "AMAC": 9.84}
    assert r["st_price"] is None
    assert rows[671757174]["symbols"] == ["HOOD", "SYM", "TDW"]


def test_other_post_with_one_symbol_keeps_it_and_the_body(rows):
    r = rows[671759562]
    assert r["kind"] == "other" and r["symbol"] == "RSVR" and r["body"].startswith("$RSVR Reservoir Media")
    assert r["shares"] is None and r["insider_price"] is None


# ───────────────────────────────────────────── parse negatives
def test_NEG_unparseable_body_is_other_with_body_kept():
    r = F.parse_post(_msg(1, "$ABC   something   unusual happened &amp; more"))
    assert r["kind"] == "other" and r["parse"] == "none" and r["body"] == "$ABC something unusual happened & more"
    assert r["symbol"] == "ABC" and r["shares"] is None and r["who"] is None


def test_NEG_a_sell_is_never_a_buy():
    r = F.parse_post(_msg(2, "$ABC CFO sold 10K shares for $1.5M at $150.00: https://x.io/a"))
    assert r["kind"] == "insider_sell" and r["cluster"] is False
    c = F.parse_post(_msg(3, "$ABC cluster sell: 3 insiders (CEO, CFO) sold 10K shares for $1M at an average of "
                             "$100.00 across 3 Form 4s filed Dec 1 – Dec 2: https://x.io/b"))
    assert c["kind"] == "insider_sell" and c["cluster"] is True and c["insiders_n"] == 3 and c["forms_n"] == 3


def test_NEG_side_verb_mismatch_is_other():
    for body in ("$ABC cluster buy: 3 insiders (CEO) sold 10K shares for $1M at an average of $100.00 across 3 "
                 "Form 4s filed Dec 1 – Dec 2: x",
                 "$ABC cluster sell: 3 insiders (CEO) purchased 10K shares for $1M at an average of $100.00 across 3 "
                 "Form 4s filed Dec 1 – Dec 2: x"):
        r = F.parse_post(_msg(4, body))
        assert r["kind"] == "other" and r["parse"] == "none"
        assert (r["shares"], r["value_usd"], r["insider_price"], r["insiders_n"], r["cluster"]) == \
            (None, None, None, None, False)


@pytest.mark.parametrize("s,v", [("4,261", 4261.0), ("14.7K", 14700.0), ("1M", 1e6), ("1.02M", 1_020_000.0),
                                 ("$86M", 86e6), ("2.5B", 2.5e9), ("$82.9K", 82900.0), ("1,234.50", 1234.5)])
def test_amounts(s, v):
    assert F.amount(s) == v


@pytest.mark.parametrize("s", ["1.2.3M", "", "abc", "12X", None, "1.5KM", "-5"])
def test_NEG_bad_amounts(s):
    assert F.amount(s) is None


def test_NEG_bad_amount_in_body_is_other():
    r = F.parse_post(_msg(5, "$ABC Director purchased 1.2.3M shares for $1M at $2.00: x"))
    assert r["kind"] == "other" and r["shares"] is None


def test_NEG_html_entities_unescaped_before_match():
    r = F.parse_post(_msg(6, "$ABC President &amp; CEO&#39;s trust purchased 1,000 shares for $10K at $10.00: x"))
    assert r["kind"] == "insider_buy" and r["who"] == "President & CEO's trust"


def test_NEG_floor_boundary_and_wrong_author_and_bad_messages():
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(F.FT_FLOOR_EPOCH))
    before = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(F.FT_FLOOR_EPOCH - 1))
    body = "$ABC Director purchased 1K shares for $1K at $1.00: x"
    assert F.parse_post(_msg(7, body, created=at)) is not None
    assert F.parse_post(_msg(8, body, created=before)) is None
    assert F.parse_post(_msg(9, body, user={"id": 1, "username": "SomeoneElse"})) is None
    assert F.parse_post(_msg(10, body, user={"id": 1, "username": "FilingTracker"})) is None    # wrong id
    assert F.parse_post(_msg(11, body, user={"username": "filingtracker"})) is not None          # no id, case
    assert F.parse_post(_msg("12", body)) is None
    assert F.parse_post(_msg(True, body)) is None
    assert F.parse_post(_msg(13, body, created="yesterday")) is None
    assert F.parse_post("not a dict") is None


@pytest.mark.parametrize("url", ["http://filingtracker.ai/x", "javascript:alert(1)", "https://user@host.io/x",
                                 "https:///nohost"])
def test_NEG_unsafe_links_are_none(url):
    assert F.link_of({"links": [{"url": url}], "body": "no url here"}) is None


def test_link_falls_back_to_the_body():
    m = {"links": [{"url": "http://plain.io"}], "body": "see https://filingtracker.ai/f?a=1&amp;b=2"}
    assert F.link_of(m) == "https://filingtracker.ai/f?a=1&b=2"


def test_NEG_spelling_class_share_and_rename():
    r = F.parse_post(_msg(14, "$BRK.B Director purchased 1K shares for $500K at $500.00: x",
                          prices=[{"symbol": "BRK.B", "price": "501.10"}], symbols=[{"symbol": "BRK.B"}]))
    assert r["symbol"] == "BRK-B" and r["symbols"] == ["BRK-B"] and r["st_prices"] == {"BRK-B": 501.10}
    assert r["st_price"] == 501.10
    from sepa.symbols import RENAMES
    assert "SATS" in RENAMES
    s = F.parse_post(_msg(15, "$SATS CEO purchased 1K shares for $90K at $90.00: x",
                          prices=[{"symbol": "SATS", "price": "91"}], symbols=[{"symbol": "SATS"}]))
    assert s["symbol"] == RENAMES["SATS"][0] == "ECHO" and s["symbols"] == ["ECHO"] and s["st_prices"] == {"ECHO": 91.0}
    assert F.canon("") is None and F.canon("  .-") is None and F.canon(None) is None


@pytest.mark.parametrize("bad", ["N/A", None, "0", "-1", "nan", "inf", "", True, {"x": 1}])
def test_NEG_bad_st_price_is_left_out_never_raises(bad):
    r = F.parse_post(_msg(16, "$ABC Director purchased 1K shares for $1K at $1.00: x",
                          prices=[{"symbol": "ABC", "price": bad}, {"symbol": "XYZ", "price": "2.5"}, "junk"]))
    assert r["st_prices"] == {"XYZ": 2.5} and r["st_price"] is None


# ───────────────────────────────────────────── refresh: positives
def test_reached_walk_stores_49_moves_watermark_to_newest_and_never_stores_pre_floor(db):
    msgs = _fixture()
    g = Getter(_ok(msgs + _pre_floor(msgs)))
    out = F.refresh(NOW, getter=g, db=db)
    assert g.calls == [{"handle": "FilingTracker", "max_pages": F.FT_MAX_PAGES, "stop": float(F.FT_FLOOR_EPOCH)}]
    assert out["status"] == "ok" and out["new"] == 49 and out["seen"] == 0 and out["skipped"] == 0
    assert out["dropped"] == 3
    posts = db[F.POSTS_COLL].docs
    assert len(posts) == 49 and min(posts) == min(m["id"] for m in msgs)
    st = F.read_state(db)
    assert st["watermark_id"] == 671843352
    assert st["watermark_epoch"] == SC.parse_created_at("2026-12-17T01:10:17Z")
    assert st["strikes"] == 0 and st["gap"] is None and st["gaps"] == []
    assert st["last_ok_at"] == NOW.isoformat() and st["last_try_at"] == NOW.isoformat()
    assert set(st) == {"_id", *F.STATE_KEYS}
    assert set(db) == {F.POSTS_COLL, F.STATE_COLL}
    for d in posts.values():
        assert set(d) == {"_id", "first_seen", *F.ROW_FIELDS}


def test_NEG_second_identical_pass_new_is_zero_and_first_seen_unchanged(db):
    msgs = _fixture()
    F.refresh(NOW, getter=Getter(_ok(msgs + _pre_floor(msgs))), db=db)
    first = {k: v["first_seen"] for k, v in db[F.POSTS_COLL].docs.items()}
    later = NOW + timedelta(minutes=20)
    g = Getter(_ok(msgs[:5]))                       # the stream down to the watermark message
    out = F.refresh(later, getter=g, db=db)
    assert g.calls[0]["stop"] == SC.parse_created_at("2026-12-17T01:10:17Z")
    assert out["new"] == 0 and out["seen"] == 5 and out["status"] == "ok"
    assert {k: v["first_seen"] for k, v in db[F.POSTS_COLL].docs.items()} == first
    assert len(db[F.POSTS_COLL].docs) == 49
    st = F.read_state(db)
    assert st["watermark_id"] == 671843352 and st["gaps"] == [] and st["strikes"] == 0   # reached by id


def test_NEG_duplicate_id_in_one_walk_is_one_doc(db):
    m = _fixture()[0]
    out = F.refresh(NOW, getter=Getter(_ok([m, copy.deepcopy(m)] + _pre_floor(_fixture()))), db=db)
    assert out["new"] == 1 and out["seen"] == 1 and len(db[F.POSTS_COLL].docs) == 1


# ───────────────────────────────────────────── refresh: the watermark / hole table [C6]
def _seed_watermark(db, epoch, mid):
    db[F.STATE_COLL].replace_one({"_id": F.STATE_ID}, {"_id": F.STATE_ID, "status": "ok", "watermark_epoch": epoch,
                                                       "watermark_id": mid, "strikes": 0, "gap": None, "gaps": [],
                                                       "last_ok_at": "2026-12-16T20:00:00+00:00"})


def test_NEG_cap_hit_moves_watermark_and_records_a_cap_hole(db):
    msgs = _fixture()
    wm = SC.parse_created_at("2026-12-16T11:00:00Z")
    _seed_watermark(db, wm, 1)
    newer = [m for m in msgs if SC.parse_created_at(m["created_at"]) > SC.parse_created_at("2026-12-16T21:00:00Z")]
    g = Getter(_ok(newer, pages=F.FT_MAX_PAGES), _ok([], pages=1))
    out = F.refresh(NOW, getter=g, db=db)
    assert out["status"] == "ok" and out["new"] == len(newer) and len(db[F.POSTS_COLL].docs) == len(newer)
    st = F.read_state(db)
    assert st["watermark_id"] == 671843352
    assert len(st["gaps"]) == 1 and st["gaps"][0]["why"] == "cap"
    assert st["gaps"][0]["older_epoch"] == wm
    assert st["gaps"][0]["newer_epoch"] == min(SC.parse_created_at(m["created_at"]) for m in newer)
    assert st["strikes"] == 0 and st["gap"] is None
    F.refresh(NOW + timedelta(minutes=20), getter=g, db=db)
    assert g.calls[1]["stop"] == SC.parse_created_at("2026-12-17T01:10:17Z")


def test_NEG_short_walk_holds_watermark_FT_GAP_STRIKES_times_then_records_a_short_hole(db):
    assert F.FT_GAP_STRIKES == 2
    msgs = _fixture()
    wm = SC.parse_created_at("2026-12-16T11:00:00Z")
    _seed_watermark(db, wm, 1)
    newer = msgs[:10]
    g = Getter(_ok(newer, pages=1))
    F.refresh(NOW, getter=g, db=db)
    st = F.read_state(db)
    assert st["watermark_epoch"] == wm and st["watermark_id"] == 1               # NOT moved
    assert st["strikes"] == 1 and st["gaps"] == []
    assert st["gap"]["older_epoch"] == wm and "why" not in st["gap"]
    assert len(db[F.POSTS_COLL].docs) == 10                                      # rows stored anyway
    F.refresh(NOW + timedelta(minutes=6), getter=g, db=db)
    assert g.calls[1]["stop"] == wm                                              # walked down again
    st = F.read_state(db)
    assert st["watermark_id"] == 671843352 and st["strikes"] == 0 and st["gap"] is None
    assert [h["why"] for h in st["gaps"]] == ["short"]


def test_NEG_short_walk_then_reached_clears_the_pending_gap(db):
    msgs = _fixture()
    wm = SC.parse_created_at("2026-12-16T12:00:00Z")
    _seed_watermark(db, wm, 1)
    F.refresh(NOW, getter=Getter(_ok(msgs[:10], pages=1)), db=db)
    F.refresh(NOW + timedelta(minutes=6), getter=Getter(_ok(msgs, pages=2)), db=db)   # 11:15:59 UTC < the stop
    st = F.read_state(db)
    assert st["gaps"] == [] and st["gap"] is None and st["strikes"] == 0 and st["watermark_id"] == 671843352


def test_NEG_none_epoch_is_skipped_and_not_part_of_reached(db):
    msgs = _fixture()
    wm = SC.parse_created_at("2026-12-16T11:00:00Z")
    _seed_watermark(db, wm, 1)
    ans = _ok(msgs[:3], pages=1)
    odd = copy.deepcopy(msgs[-1])
    odd["_epoch"] = None
    odd["created_at"] = "garbage"
    odd2 = copy.deepcopy(msgs[-2])
    odd2["id"] = 1                                   # would match the watermark id — but no epoch
    odd2["_epoch"] = None
    ans["messages"] += [odd, odd2]
    out = F.refresh(NOW, getter=Getter(ans), db=db)
    assert out["status"] == "ok" and out["skipped"] == 2 and out["new"] == 3
    st = F.read_state(db)
    assert st["strikes"] == 1 and st["watermark_epoch"] == wm                   # not reached


def test_NEG_na_price_row_stored_without_that_entry_pass_ok(db):
    m = copy.deepcopy(_fixture()[0])
    m["prices"] = [{"symbol": "RCUS", "price": "N/A"}]
    out = F.refresh(NOW, getter=Getter(_ok([m] + _pre_floor(_fixture()))), db=db)
    assert out["status"] == "ok" and out["new"] == 1
    d = db[F.POSTS_COLL].docs[671843352]
    assert d["st_prices"] == {} and d["st_price"] is None


def test_NEG_parse_post_raising_on_one_message_skips_it_only(db, monkeypatch):
    real = F.parse_post

    def boom(m):
        if m.get("id") == 671827165:
            raise ValueError("bad message")
        return real(m)

    monkeypatch.setattr(F, "parse_post", boom)
    msgs = _fixture()
    out = F.refresh(NOW, getter=Getter(_ok(msgs + _pre_floor(msgs))), db=db)
    assert out["skipped"] == 1 and out["new"] == 48 and 671827165 not in db[F.POSTS_COLL].docs
    st = F.read_state(db)
    assert st["status"] == "ok" and st["skipped"] == 1 and st["watermark_id"] == 671843352


def test_NEG_ok_with_no_message_moves_nothing(db):
    wm = SC.parse_created_at("2026-12-16T11:00:00Z")
    _seed_watermark(db, wm, 1)
    out = F.refresh(NOW, getter=Getter({"ok": True, "reason": None, "reason_code": "ok", "messages": [],
                                        "pages": 1}), db=db)
    st = F.read_state(db)
    assert out["status"] == "ok" and st["watermark_epoch"] == wm and st["watermark_id"] == 1
    assert st["strikes"] == 0 and st["gap"] is None and st["gaps"] == []
    assert db[F.POSTS_COLL].docs == {}


@pytest.mark.parametrize("reason,code", [(SC.SENTENCE_CHALLENGE, "challenge"),
                                         (SC.SENTENCE_TIMEOUT.format(secs=8.0), "timeout")])
def test_NEG_first_page_failure_keeps_everything_and_records_the_sentence(db, reason, code):
    msgs = _fixture()
    F.refresh(NOW, getter=Getter(_ok(msgs + _pre_floor(msgs))), db=db)
    before_posts = copy.deepcopy(db[F.POSTS_COLL].docs)
    st0 = F.read_state(db)
    db[F.STATE_COLL].docs[F.STATE_ID]["strikes"] = 1
    later = NOW + timedelta(minutes=20)
    out = F.refresh(later, getter=Getter({"ok": False, "reason": reason, "reason_code": code, "messages": [],
                                          "pages": 0}), db=db)
    st = F.read_state(db)
    assert out["status"] == "failed" and st["status"] == "failed"
    assert st["reason"] == reason and st["reason_code"] == code
    assert st["last_ok_at"] == st0["last_ok_at"] and st["last_try_at"] == later.isoformat()
    assert st["watermark_epoch"] == st0["watermark_epoch"] and st["watermark_id"] == st0["watermark_id"]
    assert st["strikes"] == 1
    assert db[F.POSTS_COLL].docs == before_posts


def test_NEG_getter_raising_or_db_broken_never_raises():
    def raises(*a, **k):
        raise RuntimeError("boom")
    out = F.refresh(NOW, getter=raises, db=FakeDB())
    assert out["status"] == "failed" and out["reason"] == SC.SENTENCE_UNREACHABLE
    out = F.refresh(NOW, getter=Getter(_ok(_fixture())), db=BrokenDB())
    assert out["status"] in ("ok", "failed")
    assert F.stored_rows(BrokenDB()) == [] and F.count_before("2026-12-17", BrokenDB()) == 0
    assert F.read_state(BrokenDB()) == {}


def test_NEG_no_getter_under_pytest_makes_no_outside_call(monkeypatch):
    called = []
    monkeypatch.setattr(SC, "fetch_user_stream", lambda *a, **k: called.append(1) or {"ok": True})
    monkeypatch.setattr(SC, "_http_get", lambda *a, **k: called.append(2))
    db = FakeDB()
    out = F.refresh(NOW, db=db)
    assert out == {"status": "failed", "reason": "no getter under test"}
    assert called == [] and dict(db) == {}


# ───────────────────────────────────────────── is_due
def test_is_due():
    assert F.is_due(None, NOW) is True and F.is_due({}, NOW) is True
    t = lambda sec: (NOW - timedelta(seconds=sec)).isoformat()                    # noqa: E731
    assert F.is_due({"status": "failed", "last_try_at": t(F.FT_KICK_MIN_SEC - 1)}, NOW) is False
    assert F.is_due({"status": "ok", "last_try_at": t(F.FT_KICK_MIN_SEC - 1)}, NOW) is False
    assert F.is_due({"status": "ok", "last_try_at": t(F.FT_REFRESH_MIN * 60 - 1)}, NOW) is False
    assert F.is_due({"status": "ok", "last_try_at": t(F.FT_REFRESH_MIN * 60)}, NOW) is True
    assert F.is_due({"status": "failed", "last_try_at": t(F.FT_ERROR_RETRY_MIN * 60 - 1)}, NOW) is False
    assert F.is_due({"status": "failed", "last_try_at": t(F.FT_ERROR_RETRY_MIN * 60)}, NOW) is True
    assert F.is_due({"status": "ok", "last_try_at": "not a time"}, NOW) is True


# ───────────────────────────────────────────── stored_rows / count_before [C8]
def _three_days(db):
    for mid, ep, day in ((1, 100.0, "2026-12-16"), (2, 200.0, "2026-12-17"), (3, 300.0, "2026-12-18"),
                         (4, 300.0, "2026-12-18")):
        db[F.POSTS_COLL].update_one({"_id": mid}, {"$set": {"msg_id": mid, "posted_epoch": ep, "day_et": day}},
                                    upsert=True)


def test_NEG_stored_rows_bounds_inclusive_after_epoch_exclusive_and_order(db):
    _three_days(db)
    ids = lambda rs: [r["_id"] for r in rs]                                       # noqa: E731
    assert ids(F.stored_rows(db)) == [4, 3, 2, 1]
    assert ids(F.stored_rows(db, first_day="2026-12-17", last_day="2026-12-17")) == [2]
    assert ids(F.stored_rows(db, first_day="2026-12-16", last_day="2026-12-17")) == [2, 1]
    assert ids(F.stored_rows(db, first_day="2026-12-18")) == [4, 3]
    assert ids(F.stored_rows(db, after_epoch=200.0)) == [4, 3]
    assert ids(F.stored_rows(db, after_epoch=199.9)) == [4, 3, 2]


def test_NEG_count_before_counts_only_earlier_days(db):
    _three_days(db)
    assert F.count_before("2026-12-16", db) == 0
    assert F.count_before("2026-12-17", db) == 1
    assert F.count_before("2026-12-18", db) == 2
    assert F.count_before("2026-12-19", db) == 4


# ───────────────────────────────────────────── poll_block [C13]
_BANNED = ("signal", "indicator", "bullish", "edge")


def _assert_words(p):
    for t in [p["text"], *p["gap_texts"]]:
        assert not any(w in t.lower() for w in _BANNED), t


def test_poll_ok_reading_stale_pending():
    fresh = {"status": "ok", "last_ok_at": (NOW - timedelta(minutes=5)).isoformat()}
    p = F.poll_block(fresh, NOW)
    assert p["status"] == "ok" and p["stale"] is False
    assert p["text"] == "Read from StockTwits @FilingTracker · last read 20:25 ET"
    assert p["refresh_sec"] == F.FT_REFRESH_MIN * 60 and p["retry_after_sec"] is None
    old = {"status": "ok", "last_ok_at": (NOW - timedelta(minutes=F.FT_STALE_MIN + 1)).isoformat()}
    r = F.poll_block(old, NOW, refreshing=True)
    assert r["status"] == "reading" and r["stale"] is False and "STALE" not in r["text"]
    assert r["text"] == "Last read 2026-12-16 19:29 ET — reading again now."
    assert r["refreshing"] is True and r["retry_after_sec"] == F.FT_RETRY_AFTER_SEC
    s = F.poll_block(old, NOW)
    assert s["status"] == "stale" and s["stale"] is True and s["text"] == "STALE — last read 2026-12-16 19:29 ET."
    n = F.poll_block({}, NOW, refreshing=True)
    assert n["status"] == "pending" and n["stale"] is False and n["text"] == "No read yet — reading StockTwits now."
    for x in (p, r, s, n):
        _assert_words(x)
        assert set(x) == {"status", "stale", "refreshing", "reason", "reason_code", "last_ok_at", "last_ok_text",
                          "gap_texts", "refresh_sec", "retry_after_sec", "text"}


def test_NEG_poll_failed_with_and_without_a_good_read():
    st = {"status": "failed", "reason": SC.SENTENCE_CHALLENGE, "reason_code": "challenge",
          "last_ok_at": (NOW - timedelta(minutes=5)).isoformat()}
    p = F.poll_block(st, NOW, refreshing=True)
    assert p["status"] == "failed" and p["stale"] is True
    assert p["text"].startswith("STALE — " + SC.SENTENCE_CHALLENGE)
    assert "Last good read 2026-12-16 20:25 ET" in p["text"] and p["reason_code"] == "challenge"
    never = F.poll_block({"status": "failed", "reason": SC.SENTENCE_CHALLENGE, "reason_code": "challenge"}, NOW)
    assert never["status"] == "failed" and "Last good read" not in never["text"]
    assert never["text"] == SC.SENTENCE_CHALLENGE + ". Nothing read yet."
    _assert_words(p)
    _assert_words(never)


def test_NEG_gap_texts_only_at_or_after_since_epoch():
    e = lambda s: SC.parse_created_at(s)                                          # noqa: E731
    st = {"status": "ok", "last_ok_at": NOW.isoformat(),
          "gaps": [{"newer_epoch": e("2026-12-16T14:00:00Z"), "older_epoch": e("2026-12-16T10:00:00Z"), "why": "cap"},
                   {"newer_epoch": e("2026-12-18T14:00:00Z"), "older_epoch": e("2026-12-17T14:00:00Z"),
                    "why": "short"}],
          "gap": {"newer_epoch": e("2026-12-19T15:00:00Z"), "older_epoch": e("2026-12-19T14:00:00Z")}}
    allp = F.poll_block(st, NOW)
    assert len(allp["gap_texts"]) == 3
    assert allp["gap_texts"][0] == ("Posts between 2026-12-16 05:00 ET and 2026-12-16 09:00 ET were not fetched — "
                                    "the list has a hole there.")
    assert allp["gap_texts"][2] == ("Posts between 2026-12-19 09:00 ET and 2026-12-19 10:00 ET are not fetched yet — "
                                    "the next read tries again.")
    page = F.poll_block(st, NOW, since_epoch=e("2026-12-18T14:00:00Z"))
    assert len(page["gap_texts"]) == 2 and "2026-12-16" not in " ".join(page["gap_texts"])
    none = F.poll_block(st, NOW, since_epoch=e("2026-12-20T00:00:00Z"))
    assert none["gap_texts"] == []
    _assert_words(allp)


def test_cap_hole_reaches_the_poll_line(db):
    msgs = _fixture()
    _seed_watermark(db, SC.parse_created_at("2026-12-16T10:00:00Z"), 1)
    F.refresh(NOW, getter=Getter(_ok(msgs[:5], pages=F.FT_MAX_PAGES)), db=db)
    p = F.poll_block(F.read_state(db), NOW)
    assert p["status"] == "ok" and len(p["gap_texts"]) == 1 and "hole" in p["gap_texts"][0]


# ───────────────────────────────────────────── source scan (shared WP-A / WP-B rule) [P1] [P2]
_BANNED_IMPORT_WORDS = ("push", "notif", "alert", "autopilot", "trading", "lane", "seat", "key_levels")
_WATCH_LINE = "from chart_maps.gajjala_watch.constants import RUNNERS_KEEP_SESSIONS as KEEP_SESSIONS"


def _banned_part(part) -> bool:
    """Spec §4: an import part CONTAINING a banned word is banned (`alert_gates`, `price_alerts`, `send_push`).
    The one named exception is the part `daytrading` (the minute-bar engine §1.2)."""
    low = (part or "").lower()
    return low != "daytrading" and any(w in low for w in _BANNED_IMPORT_WORDS)


def _import_parts(tree):
    """Every dotted part of every imported module and name."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name.split(".")
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".") if node.module else []
            yield node.lineno, mod + [a.name for a in node.names]


def test_NEG_source_scan_of_every_filing_tracker_module():
    files = sorted((BACKEND / "filing_tracker").glob("*.py"))
    assert {"__init__.py", "feed.py"} <= {p.name for p in files}
    for p in files:
        src = p.read_text(encoding="utf-8")
        assert ("load_latest" + "_shared") not in src, p.name
        for ln, parts in _import_parts(ast.parse(src)):
            for part in parts:
                assert not _banned_part(part), (p.name, ln, part)
        for line in src.splitlines():
            if "gajjala_watch" in line:
                assert p.name == "progress.py" and line.strip() == _WATCH_LINE, (p.name, line)


def test_NEG_source_scan_bans_a_part_that_only_contains_a_word():
    for part in ("price_alerts", "send_push", "my_notifier", "autopilot", "lane", "swim_lanes", "key_levels",
                 "trading", "paper_trading", "seats"):
        assert _banned_part(part), part
    for part in ("daytrading", "sepa", "symbols", "stocktwits_client", "constants", "RUNNERS_KEEP_SESSIONS"):
        assert not _banned_part(part), part


def test_NEG_feed_writes_only_its_two_collections():
    src = (BACKEND / "filing_tracker" / "feed.py").read_text(encoding="utf-8")
    colls = set(re.findall(r'"(filing_tracker_\w+)"', src))
    assert colls == {F.POSTS_COLL, F.STATE_COLL}
    assert "api.stocktwits.com" not in src and "httpx" not in src


# ───────────────────────────────────────────── verifier fixes 2026-12-16
class _FlakyStateColl(FakeColl):
    def __init__(self):
        super().__init__()
        self.fail_reads = 0

    def find_one(self, flt):
        if self.fail_reads:
            self.fail_reads -= 1
            raise RuntimeError("ServerSelectionTimeoutError")
        return super().find_one(flt)


def test_NEG_a_failed_state_read_is_not_a_first_run(db):
    """After a cap hit left a hole, ONE state read that raises must not walk from the floor, must not rewrite the
    state doc (gaps kept) and must not call the getter."""
    db[F.STATE_COLL] = _FlakyStateColl()
    msgs = _fixture()
    _seed_watermark(db, SC.parse_created_at("2026-12-16T10:00:00Z"), 1)
    F.refresh(NOW, getter=Getter(_ok(msgs[:5], pages=F.FT_MAX_PAGES)), db=db)
    before = copy.deepcopy(db[F.STATE_COLL].docs[F.STATE_ID])
    assert len(before["gaps"]) == 1 and before["watermark_epoch"] > F.FT_FLOOR_EPOCH
    writes = db[F.STATE_COLL].writes
    db[F.STATE_COLL].fail_reads = 1
    g = Getter(_ok(msgs))
    out = F.refresh(NOW + timedelta(minutes=16), getter=g, db=db)
    assert out["status"] == "failed"
    assert g.calls == []
    assert db[F.STATE_COLL].writes == writes and db[F.STATE_COLL].docs[F.STATE_ID] == before
    assert len(F.poll_block(F.read_state(db), NOW)["gap_texts"]) == 1
    out = F.refresh(NOW + timedelta(minutes=32), getter=g, db=db)
    assert out["status"] == "ok" and g.calls[0]["stop"] == before["watermark_epoch"]
    assert len(F.read_state(db)["gaps"]) == 1


def test_NEG_no_state_doc_is_still_a_first_run(db):
    g = Getter(_ok(_fixture()[:3]))
    F.refresh(NOW, getter=g, db=db)
    assert g.calls[0]["stop"] == float(F.FT_FLOOR_EPOCH)


@pytest.mark.parametrize("tag", ["A/B", "C/D", "BTC 1", "TOOLONG", "1ABC", "AB$C", "AB_C", "ÄBC"])
def test_NEG_canon_rejects_a_tag_that_is_not_the_cashtag_shape(tag):
    assert F.canon(tag) is None


def test_NEG_post_whose_every_tag_is_rejected_is_kept_as_other(db):
    m = _msg(91, "New video https://youtu.be/x",
             symbols=[{"symbol": "A/B"}, {"symbol": "C/D"}, {"symbol": "E/F"}],
             prices=[{"symbol": "A/B", "price": "3.10"}])
    r = F.parse_post(m)
    assert r is not None and r["kind"] == "other" and r["symbol"] is None
    assert r["symbols"] == [] and r["st_prices"] == {} and r["body"] == "New video https://youtu.be/x"
    out = F.refresh(NOW, getter=Getter(_ok([m])), db=db)
    assert out["status"] == "ok" and out["new"] == 1 and out["dropped"] == 0
    assert db[F.POSTS_COLL].docs[91]["symbols"] == []


def test_every_fixture_name_and_the_dot_dash_spellings_pass_the_shape():
    names = set()
    for m in _fixture():
        names |= set(F.CASHTAG_RE.findall(F.clean(m["body"])))
        names |= {s["symbol"] for s in m.get("symbols") or []} | {p["symbol"] for p in m.get("prices") or []}
    assert len(names) == 49
    assert all(F.canon(n) for n in names), sorted(n for n in names if not F.canon(n))
    assert F.canon("BRK.B") == "BRK-B" and F.canon("BF-B") == "BF-B" and F.canon("$brk.b") == "BRK-B"
