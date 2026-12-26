"""Can a record written by the OLD cron code harm the versioned splits read? (2026-12-26, the cron review.)

The running cron container holds the code of commit 6f553bb8. Its one-ticker split read (`drop10_tab.fetch_splits_strict`)
asks ONE page of 50 rows, follows no link and turns a missing ratio into 1.0. `share_basis` stores what it gives. The
by-day writer (`ssr_corp.refresh_due`) is the same file, byte for byte, in the cron image and here.

THE CLAIM, each part tested with records made by the real writers, dated BEFORE and AFTER the versioned read:
  no old record can prove a day, extend the proof, replace the file, change what the file says of itself, or clear a
  conflict. The only thing it can do is block its OWN name (it lists a split the file does not have, or a bad row).

Every ticker and split row is INVENTED. No database, no request. NEGATIVE cases are mandatory (Rule #6).
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from chart_maps import drop10_tab as D10
from sepa import dual_momentum as DM
from sepa import eligibility as E
from sepa import split_coverage as SC
from sepa import split_market_read as MR
from sepa.short_term import build as SB
from short_interest import share_basis as BASIS
from short_interest import ssr_corp as CORP
from short_interest import ssr_lists
from tests import split_market_fixture as MF

UTC = timezone.utc
BACKEND = Path(__file__).resolve().parents[1]
AFTER, SESSION = date(2026, 1, 9), date(2026, 12, 24)
READ_AT = datetime.fromisoformat(MF.START)                      # when the versioned read ran: 2026-12-25 15:00 UTC
BEFORE, LATER = READ_AT - timedelta(days=2), READ_AT + timedelta(days=5)
WHEN = pytest.mark.parametrize("when", [BEFORE, LATER], ids=["before the read", "after the read"])
TWO = ("ZZTWO", "2026-03-10", 1, 2), ("ZZTWO", "2026-03-10", 1, 3)
FILE = (("ZZHAS", "2026-06-15", 1, 2),) + TWO
MARKET = MF.market(FILE)


# ── the old writers, for real ─────────────────────────────────────────────────────────────────────────────────────
def old_reader(body):
    """`drop10_tab.fetch_splits_strict` as commit 6f553bb8 has it (what the running cron image holds), over one served
    body: the first page only, a next_url ignored, a missing ratio read as 1.0."""
    def fetch(sym, since_iso):
        _f = D10._f
        return [{"execution_date": x.get("execution_date"),
                 "split_from": _f(x.get("split_from")) or 1.0,
                 "split_to": _f(x.get("split_to")) or 1.0}
                for x in (body.get("results") or []) if isinstance(x, dict)]
    return fetch


class Coll:
    """The few calls the two writers and the reader make."""

    def __init__(self):
        self.docs = {}

    def find_one(self, q, *a, **k):
        return self.docs.get(q["_id"])

    def replace_one(self, q, doc, upsert=False):
        self.docs[q["_id"]] = dict(doc)

    def find(self, q=None, *a, **k):
        ids = (q or {}).get("_id") or {}
        return [d for i, d in self.docs.items() if ("$in" not in ids or i in ids["$in"])
                and i >= ids.get("$gte", "") and ("$lt" not in ids or i < ids["$lt"])]


@pytest.fixture()
def db():
    return {SB.SPLITS_COLL: Coll(), ssr_lists.SSR_COLL: Coll()}


def cron_record(db, sym, body, when, since="2025-01-02"):
    """One ticker's record as the old cron stores it, through `share_basis`' own sub-doc writer."""
    held = (db[SB.SPLITS_COLL].docs.get(sym) or {}).get("splits")
    sub = BASIS._splits_sub(sym, held, since, BASIS._ts(when), old_reader(body))
    db[SB.SPLITS_COLL].docs[sym] = {"_id": sym, "checked_at": BASIS._ts(when), "splits": sub}
    return sub


def cron_day(db, monkeypatch, day, rows, when):
    """One day's doc as `ssr_corp.refresh_due` stores it; the served rows go through its own parser."""
    monkeypatch.setattr(CORP, "fetch_day", lambda d, http=None: {"result": "found", "dividends": [],
                                                                 "splits": CORP._split_rows(rows)})
    out = CORP.refresh_due(db[ssr_lists.SSR_COLL], [day], when)
    assert out["results"] == {day.isoformat(): "found"}
    return db[ssr_lists.SSR_COLL].docs[f"corp|{day.isoformat()}"]


def page(*rows, **more):
    return dict({"status": "OK", "results": [MF.raw(*r) for r in rows]}, **more)


def cover(db, sym, market=MARKET, after=AFTER, through=SESSION):
    return SC.cover(DM.read_splits([sym], db=db, market=market)[sym].evidence, after, through)


def own_words(c):
    """What the answer says of the versioned file: its days, its hash, what it proves and what it does not."""
    return c["market"], c["intervals"], c["missing"], c["need"]


# ═════════════════════════════════════════════ the old shape itself ══════════════════════════════════════════════
def test_the_old_reader_loses_the_next_page_and_its_record_still_says_ok(db):
    body = page(("ZZHAS", "2026-02-02", 1, 5), next_url=MF.cur("p2"))      # a second page exists and is never asked
    sub = cron_record(db, "ZZHAS", body, BEFORE)
    assert sub["status"] == "ok" and sub["error"] is None and len(sub["rows"]) == 1
    assert set(sub) == {"status", "since", "rows", "read_at", "error", "error_at", "strikes"}
    assert not {"reader", "reader_version", "content_sha256", "pages", "complete"} & set(sub)


class JsonResp(MF.Resp):
    def json(self):
        return json.loads(self.content)


@pytest.mark.parametrize("second, want", [(JsonResp({}, 500), "failed"), (JsonResp(MF.ok([])), "ok")])
def test_the_new_reader_asks_the_page_the_old_one_never_saw(monkeypatch, second, want):
    """The control for the claim about today's code: the same first page, asked by the shipped reader."""
    http = MF.Http(JsonResp(page(("ZZHAS", "2026-02-02", 1, 5), next_url=MF.cur("p2"))), second)
    monkeypatch.setattr(D10.prices, "_http", lambda: http)
    monkeypatch.setattr("massive_keys.stocks_key", lambda: "k")
    assert BASIS.fetch_splits("ZZHAS", "2025-01-02")["status"] == want and len(http.calls) == 2


# ═════════════════════════════════════════════ it can not prove, extend, replace or clear ═════════════════════════
@WHEN
def test_NEGATIVE_no_old_record_proves_a_day(db, monkeypatch, when):
    cron_record(db, "ZZA", page(), when)
    for d in SC.needed_days(date(2026, 12, 21), SESSION):
        cron_day(db, monkeypatch, d, [MF.raw("ZZOTHER", d.isoformat(), 1, 2)], max(when, datetime(
            d.year, d.month, d.day, 20, tzinfo=UTC)))
    c = cover(db, "ZZA", market=SC.NONE_ON_FILE, after=date(2026, 12, 21))
    assert c["status"] == SC.UNKNOWN and c["intervals"] == [] and c["market"] is None
    refused = MR.MarketRead(False, MR.REFUSED, "refused: x")     # a bad file is not rescued by good old records
    assert cover(db, "ZZA", market=refused)["reason"] == MR.REFUSED


@WHEN
def test_NEGATIVE_no_old_record_extends_the_proof_past_its_last_day(db, monkeypatch, when):
    monday = date(2026, 12, 28)
    cron_record(db, "ZZA", page(), when)
    cron_day(db, monkeypatch, monday, [], datetime(2026, 12, 28, 21, tzinfo=UTC))
    c = cover(db, "ZZA", through=monday)
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.NOT_READ_SINCE and c["missing"] == [["2026-12-28"] * 2]
    assert c["market"]["through"] == "2026-12-24"
    early = cover(db, "ZZA", after=date(2025, 12, 1))            # nor backwards: the record claims days since 2025-01
    assert early["reason"] == SC.STARTS_LATE and early["market"]["from"] == "2025-12-16"


@WHEN
@pytest.mark.parametrize("sym", ["ZZA", "ZZHAS"])
def test_an_old_record_that_agrees_changes_nothing_at_all(db, monkeypatch, when, sym):
    clean = cover(db, sym)
    rows = [r for r in FILE if r[0] == sym]
    cron_record(db, sym, page(*rows), when)
    for r in rows:
        cron_day(db, monkeypatch, date.fromisoformat(r[1]), [MF.raw(*r)], when)
    got = cover(db, sym)
    assert clean["status"] == got["status"] == SC.COVERED
    assert {k: v for k, v in got.items() if k != "record"} == {k: v for k, v in clean.items() if k != "record"}


@WHEN
def test_NEGATIVE_an_old_record_that_lost_a_split_does_not_hide_the_files_split(db, monkeypatch, when):
    cron_record(db, "ZZHAS", page(next_url=MF.cur("p2")), when)                # its split was on the page never read
    cron_day(db, monkeypatch, date(2026, 6, 15), [], when)                     # and the day doc has no row for it
    c = cover(db, "ZZHAS")
    assert c["status"] == SC.COVERED
    assert c["rows"] == [{"execution_date": "2026-06-15", "split_from": 1.0, "split_to": 2.0}]


@WHEN
@pytest.mark.parametrize("rows", [(), TWO[:1], TWO[1:], TWO], ids=["empty", "first ratio", "second ratio", "both"])
def test_NEGATIVE_no_old_record_clears_a_conflict_in_the_file(db, monkeypatch, when, rows):
    cron_record(db, "ZZTWO", page(*rows), when)
    cron_day(db, monkeypatch, date(2026, 3, 10), [MF.raw(*r) for r in rows], when)
    c = cover(db, "ZZTWO")
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.CONFLICT
    assert own_words(c) == own_words(cover({SB.SPLITS_COLL: Coll(), ssr_lists.SSR_COLL: Coll()}, "ZZTWO"))


@WHEN
def test_NEGATIVE_a_later_empty_record_does_not_clear_a_disagreement_the_day_doc_holds(db, monkeypatch, when):
    cron_day(db, monkeypatch, date(2026, 12, 8), [MF.raw("ZZA", "2026-12-08", 10, 1)], when)
    assert cover(db, "ZZA")["reason"] == SC.CONFLICT
    cron_record(db, "ZZA", page(), LATER)
    assert cover(db, "ZZA")["reason"] == SC.CONFLICT


# ═════════════════════════════════════════════ what it CAN do: block its own name ════════════════════════════════
@WHEN
@pytest.mark.parametrize("row, reason", [
    (MF.raw("ZZA", "2026-05-05", 1, 4), SC.CONFLICT),                          # a split the file does not list
    ({"ticker": "ZZA", "execution_date": "2026-05-05", "split_to": 4}, SC.CONFLICT)],     # a lost ratio read as 1.0
    ids=["another split", "a made-up ratio"])
def test_an_old_record_can_only_block_its_own_name_and_the_file_stays_what_it_was(db, when, row, reason):
    before, other = cover(db, "ZZA"), cover(db, "ZZB")
    cron_record(db, "ZZA", {"results": [row]}, when)
    c = cover(db, "ZZA")
    assert before["status"] == SC.COVERED and (c["status"], c["reason"]) == (SC.UNKNOWN, reason)
    assert own_words(c) == own_words(before)                    # same days, same hash, same proven interval
    assert cover(db, "ZZB") == other                            # nobody else moved


@WHEN
def test_a_day_doc_with_a_lost_ratio_blocks_its_own_name_only(db, monkeypatch, when):
    cron_day(db, monkeypatch, date(2026, 5, 5), [{"ticker": "ZZA", "split_from": None, "split_to": 4}], when)
    c = cover(db, "ZZA")
    assert (c["status"], c["reason"]) == (SC.UNKNOWN, SC.MALFORMED) and own_words(c) == own_words(cover(db, "ZZB"))
    assert cover(db, "ZZB")["status"] == SC.COVERED


@WHEN
def test_a_failed_old_read_leaves_the_proof_as_it_is(db, when):
    def boom(sym, since):
        raise RuntimeError("splits HTTP 500")
    sub = BASIS._splits_sub("ZZA", None, "2025-01-02", BASIS._ts(when), boom)
    db[SB.SPLITS_COLL].docs["ZZA"] = {"_id": "ZZA", "splits": sub}
    assert sub["status"] == "failed" and cover(db, "ZZA")["status"] == SC.COVERED
    assert cover(db, "ZZA", market=SC.NONE_ON_FILE)["reason"] == SC.LOOKUP_FAILED


def test_the_same_record_gives_the_same_answer_before_and_after_the_read():
    """Order never matters: the answer carries no "newest wins"."""
    for body in (page(), page(("ZZA", "2026-05-05", 1, 4)), page(("ZZHAS", "2026-06-15", 1, 2))):
        got = []
        for when in (BEFORE, LATER):
            d = {SB.SPLITS_COLL: Coll(), ssr_lists.SSR_COLL: Coll()}
            cron_record(d, "ZZA", body, when)
            c = cover(d, "ZZA")
            got.append({k: v for k, v in c.items() if k != "record"})
        assert got[0] == got[1]


# ═════════════════════════════════════════════ dressed up, the file, and the judge ═══════════════════════════════
@WHEN
def test_NEGATIVE_an_old_record_dressed_as_the_versioned_read_is_no_proof(db, tmp_path, when):
    doc = json.loads(MF.artifact(tmp_path, FILE).read_text())
    sub = cron_record(db, "ZZA", page(), when)
    db[SB.SPLITS_COLL].docs["ZZA"]["splits"] = dict(sub, **{k: v for k, v in doc.items() if k != "rows"})
    c = cover(db, "ZZA", market=SC.NONE_ON_FILE)
    assert c["status"] == SC.UNKNOWN and c["reason"] == SC.OLD_RECORD and c["intervals"] == []


@WHEN
def test_the_file_on_disk_is_not_touched_and_reads_the_same(db, monkeypatch, tmp_path, when):
    path = MF.artifact(tmp_path, FILE)
    monkeypatch.setenv(MR.ENV, str(path))
    data, read = path.read_bytes(), MR.on_file()
    cron_record(db, "ZZA", page(("ZZA", "2026-05-05", 1, 4)), when)
    cron_day(db, monkeypatch, date(2026, 5, 5), [MF.raw("ZZA", "2026-05-05", 1, 4)], when)
    assert SC.cover(DM.read_splits(["ZZA"], db=db)["ZZA"].evidence, AFTER, SESSION)["reason"] == SC.CONFLICT
    assert path.read_bytes() == data and MR.on_file() == read and read.sha == MARKET.sha
    assert sorted(p.name for p in path.parent.iterdir()) == sorted([MR.RAW, MR.ARTIFACT])


@WHEN
def test_NEGATIVE_the_judge_says_the_same_a_name_the_old_record_blocks_is_blocked(db, when):
    from tests import test_eligibility_2026_12_24 as TE
    cron_record(db, "APP", page(("APP", "2026-05-05", 1, 4)), when)
    rows = DM.read_splits(["APP"], db=db, market=MF.wide())["APP"]
    r = E.judge("APP", TE.real("APP"), dict(TE.clean(), splits=rows), SESSION)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLITS_NOT_READ]


def test_sepa_short_term_does_lose_a_split_the_old_writer_drops(db):
    """NOT the versioned read, and not changed here: SEPA Short Term reads the stored rows alone, and a later old read
    that lost a page REPLACES the good rows with none. Named in the cron review as what the cron update repairs."""
    cron_record(db, "ZZHAS", page(FILE[0]), BEFORE)
    assert list(SB.load_splits(["ZZHAS"], db=db)) == ["ZZHAS"]
    cron_record(db, "ZZHAS", page(next_url=MF.cur("p2")), LATER)
    assert SB.load_splits(["ZZHAS"], db=db) == {}
    assert cover(db, "ZZHAS")["rows"]                            # the versioned read still lists it


# ═════════════════════════════════════════════ who writes ════════════════════════════════════════════════════════
def code():
    for p in sorted(BACKEND.rglob("*.py")):
        rel = p.relative_to(BACKEND).as_posix()
        if not rel.startswith((".venv", "tests/")) and "/.venv/" not in rel:
            yield rel, p.read_text(errors="replace")


def test_only_the_reader_itself_writes_the_versioned_file():
    """The finished file's name, or a write through the reader's own functions, appears in no other app module."""
    named = {rel for rel, src in code() if re.search(r"write_artifact\(|MR\.validate\(|read_raw\(", src)}
    assert named == {"sepa/split_market_read.py", "scripts/split_market_read.py"}


def test_no_cron_line_runs_the_versioned_read_or_anything_that_could_write_it():
    lines = [x for x in (BACKEND / "crontab").read_text().splitlines() if x.strip() and not x.lstrip().startswith("#")]
    assert len(lines) > 50
    assert not [x for x in lines if re.search(r"split_market|split_proof|SPLIT_MARKET_READ|antonacci", x)]


def test_the_two_stores_the_answer_reads_have_these_writers_and_no_other():
    """Every module that names either store (or a by-day id) and writes to Mongo. A new one must be judged against this
    file's claim. `entry_check` reads the first store and writes its own (`si_entry_checks`)."""
    stores = r"\b(SB_COLL|SSR_COLL|SPLITS_COLL)\b|si_share_basis|ssr_rule_201|corp\|"
    writes = r"\.(replace_one|update_one|update_many|insert_one|insert_many|bulk_write|delete_one|delete_many)\("
    src = dict(code())
    got = {rel for rel, x in src.items() if re.search(stores, x) and re.search(writes, x)}
    assert got == {f"short_interest/{m}.py" for m in ("share_basis", "ssr", "ssr_lists", "ssr_corp", "entry_check")}
    # the split rows themselves: one module makes each
    assert {rel for rel in got if re.search(r'"splits": sub\}|\{"_id": "corp\|%s" % iso, "kind"', src[rel])} == \
        {"short_interest/share_basis.py", "short_interest/ssr_corp.py"}
