"""🎓 Stock Fessor — store.py (SPEC stockfessor rev 5 §3.4 `store.py`, WP-3 sf-pass, 2026-12-13).

Ajay 2026-12-13: "tag the card with Stockfessor or something in A+ for me to distinguish" — `qualifying` is THE read behind
every 🎓 tag; HIS Q1 "Own nightly list" — own collections, never a GG one. Hermetic: an in-memory fake Mongo (counting
finds / writes); tests/conftest.py refuses a real MongoClient. NEGATIVES marked NEG.

`FakeColl` / `FakeDB` here are imported by test_stockfessor_run.py (one fake, one file).
"""
from __future__ import annotations

import copy
import threading
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from chart_maps.gajjala import store as ST
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import store as S

NOW = datetime(2026, 12, 11, 15, 5, tzinfo=timezone.utc)
SISO = "2026-12-11"


# ── in-memory Mongo ─────────────────────────────────────────────────────────────────────────────────────────────
def _get(doc, path):
    cur = doc
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None, False
        cur = cur[p]
    return cur, True


def _cmp(a, b):
    if isinstance(a, datetime) and isinstance(b, datetime):
        a = a if a.tzinfo else a.replace(tzinfo=timezone.utc)
        b = b if b.tzinfo else b.replace(tzinfo=timezone.utc)
    return a, b


def _match_val(v, cond, present):
    if isinstance(cond, dict) and cond and all(k.startswith("$") for k in cond):
        for op, arg in cond.items():
            if op == "$in" and v not in arg:
                return False
            if op == "$ne" and v == arg:
                return False
            if op == "$exists" and bool(present) != bool(arg):
                return False
            if op == "$lte":
                if v is None:
                    return False
                a, b = _cmp(v, arg)
                if not a <= b:
                    return False
        return True
    return v == cond


def match(doc, q):
    for k, cond in (q or {}).items():
        if k == "$or":
            if not any(match(doc, s) for s in cond):
                return False
        elif k == "$and":
            if not all(match(doc, s) for s in cond):
                return False
        else:
            v, present = _get(doc, k)
            if not _match_val(v, cond, present):
                return False
    return True


def _set(doc, path, value):
    parts = path.split(".")
    cur = doc
    for p in parts[:-1]:
        if not isinstance(cur.get(p), dict):
            cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = copy.deepcopy(value)


class FakeColl:
    def __init__(self, name="", docs=None, raises=False):
        self.name = name
        self.docs = {d["_id"]: copy.deepcopy(d) for d in docs or []}
        self.indexes, self.finds, self.updates = [], [], []
        self.writes = 0
        self.raises = raises
        self.lock = threading.Lock()

    def _boom(self):
        if self.raises:
            raise RuntimeError("fake mongo down https://x?apiKey=SECRETKEY123")

    @staticmethod
    def _project(d, proj):
        if not proj:
            return copy.deepcopy(d)
        out = {"_id": d["_id"]}
        for p in proj:
            v, ok = _get(d, p)
            if ok:
                _set(out, p, v)
        return out

    def find(self, q=None, projection=None):
        self._boom()
        self.finds.append((copy.deepcopy(q), projection))
        return [self._project(d, projection) for d in list(self.docs.values()) if match(d, q or {})]

    def find_one(self, q=None, projection=None, sort=None):
        self._boom()
        self.finds.append((copy.deepcopy(q), projection))
        hits = [d for d in self.docs.values() if match(d, q or {})]
        for k, direction in reversed(sort or []):
            hits.sort(key=lambda d: _cmp(_get(d, k)[0], _get(d, k)[0])[0], reverse=direction < 0)
        return self._project(hits[0], projection) if hits else None

    def _apply(self, doc, upd, inserting):
        for op, fields in upd.items():
            if op == "$set" or (op == "$setOnInsert" and inserting):
                for k, v in fields.items():
                    _set(doc, k, v)
            elif op == "$setOnInsert":
                continue
            else:
                raise NotImplementedError(op)

    def update_one(self, q, upd, upsert=False):
        self._boom()
        with self.lock:
            self.writes += 1
            self.updates.append((copy.deepcopy(q), copy.deepcopy(upd)))
            for d in self.docs.values():
                if match(d, q):
                    self._apply(d, upd, False)
                    return SimpleNamespace(matched_count=1, modified_count=1, upserted_id=None)
            if not upsert:
                return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=None)
            new = {k: v for k, v in q.items() if not k.startswith("$") and not isinstance(v, dict)}
            self._apply(new, upd, True)
            self.docs[new["_id"]] = new
            return SimpleNamespace(matched_count=0, modified_count=0, upserted_id=new["_id"])

    def insert_one(self, doc):
        self._boom()
        self.writes += 1
        if doc["_id"] in self.docs:
            raise KeyError("duplicate _id")
        self.docs[doc["_id"]] = copy.deepcopy(doc)
        return SimpleNamespace(inserted_id=doc["_id"])

    def find_one_and_update(self, q, upd, upsert=False):
        self._boom()
        self.writes += 1
        for d in self.docs.values():
            if match(d, q):
                before = copy.deepcopy(d)
                self._apply(d, upd, False)
                return before
        if upsert:
            from pymongo.errors import DuplicateKeyError
            if q.get("_id") in self.docs:
                raise DuplicateKeyError("dup")
            new = {"_id": q["_id"]}
            self._apply(new, upd, True)
            self.docs[new["_id"]] = new
        return None

    def create_index(self, spec, **kw):
        self.writes += 1
        self.indexes.append((tuple(spec), kw))


class FakeDB:
    """Only the stockfessor collections exist; any other name RAISES (never reads a GG collection). `read_only` makes
    every write raise (a dry pass)."""

    ALLOWED = (S.COLL_DAYS, S.COLL_PASS, S.COLL_STATE)

    def __init__(self, read_only=False, raises=False):
        self.colls = {n: FakeColl(n, raises=raises) for n in self.ALLOWED}
        self.read_only = read_only
        if read_only:
            for c in self.colls.values():
                for m in ("update_one", "insert_one", "find_one_and_update", "create_index"):
                    setattr(c, m, self._refuse)

    @staticmethod
    def _refuse(*a, **k):
        raise AssertionError("a dry pass wrote to Mongo")

    def __getitem__(self, name):
        if name not in self.colls:
            raise AssertionError(f"read of a foreign collection {name!r}")
        return self.colls[name]

    def writes(self) -> int:
        return sum(c.writes for c in self.colls.values())


def _day(session, sym, **kw):
    d = {"_id": S.day_id(session, sym), "session": session, "symbol": sym, "qualifies": False, "read": None,
         "facts": None, "updated_at": NOW}
    d.update(kw)
    return d


# ── names / keys ────────────────────────────────────────────────────────────────────────────────────────────────
def test_names_and_key_tuples_exact():
    assert (S.COLL_DAYS, S.COLL_PASS, S.COLL_STATE) == ("stockfessor_days", "stockfessor_pass", "stockfessor_state")
    assert S.DAY_KEYS == ("_id", "session", "symbol", "day1", "run", "facts", "holds", "qualifies", "float",
                          "float_state", "split", "why", "read", "walks", "spx", "tile", "ring", "updated_at", "v")
    #                     ^ 2026-12-14 float filter (sf_float WP-A): `float_state` right after `float`
    assert S.PASS_KEYS == ("_id", "at", "session", "day1", "state", "n_runners", "n_held", "names", "over_limit",
                           "facts", "bars", "states", "graded", "faults", "wall_s")
    assert S.PASS_STATES == ("ok", "no_list", "list_fault", "budget_cut")
    assert S.QUAL_FIELDS == ("session", "symbol", "qualifies", "read", "facts.pdh")
    assert S.day_id(date(2026, 12, 11), "ysxt") == ST.key("2026-12-11", "YSXT") == "2026-12-11|YSXT"


def test_never_names_a_gg_collection():
    for n in (S.COLL_DAYS, S.COLL_PASS, S.COLL_STATE):
        assert n.startswith("stockfessor_") and not n.startswith("gajjala")       # NEG: never a GG collection


def test_ttl_index_specs_from_the_constant(monkeypatch):
    db = FakeDB()
    S.ensure_indexes(db)
    ttl = int(SFR.SF_DAYS_TTL_DAYS * 86400)
    days = dict(db[S.COLL_DAYS].indexes)
    assert days[(("updated_at", 1),)]["expireAfterSeconds"] == ttl
    assert dict(db[S.COLL_PASS].indexes)[(("at", 1),)]["expireAfterSeconds"] == ttl
    monkeypatch.setattr(SFR, "SF_DAYS_TTL_DAYS", 7)                                # the words move with the constant
    db2 = FakeDB()
    S.ensure_indexes(db2)
    assert dict(db2[S.COLL_DAYS].indexes)[(("updated_at", 1),)]["expireAfterSeconds"] == 7 * 86400


def test_ensure_indexes_never_raises():
    S.ensure_indexes(FakeDB(raises=True))                                          # NEG: a fault is one log line


# ── days_for ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_days_for_one_projected_find():
    db = FakeDB()
    for s in ("YSXT", "CABO"):
        db[S.COLL_DAYS].docs[S.day_id(SISO, s)] = _day(SISO, s)
    db[S.COLL_DAYS].docs[S.day_id("2026-12-10", "YSXT")] = _day("2026-12-10", "YSXT")
    got = S.days_for(date(2026, 12, 11), db=db)
    assert sorted(d["symbol"] for d in got) == ["CABO", "YSXT"]
    assert len(db[S.COLL_DAYS].finds) == 1
    q, proj = db[S.COLL_DAYS].finds[0]
    assert set(proj) == set(S.DAY_KEYS)
    only = S.days_for(SISO, ["cabo"], db=db)
    assert [d["symbol"] for d in only] == ["CABO"]


def test_days_for_fault_is_none_never_empty():
    assert S.days_for(SISO, db=FakeDB(raises=True)) is None                       # NEG
    assert S.days_for(SISO, db=FakeDB()) == []                                    # empty on file is []


# ── qualifying ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_qualifying_empty_pairs_zero_finds():
    db = FakeDB()
    assert S.qualifying([], db=db) == {}
    assert S.qualifying(None, db=db) == {}
    assert db[S.COLL_DAYS].finds == []                                            # NEG: no read at all


def test_qualifying_one_find_only_qualifies_true():
    db = FakeDB()
    c = db[S.COLL_DAYS]
    c.docs[S.day_id(SISO, "CABO")] = _day(SISO, "CABO", qualifies=True, facts={"pdh": 4.7},
                                          read={"state": "waiting"}, tile={"bars": [1, 2, 3]})
    c.docs[S.day_id(SISO, "SFIX")] = _day(SISO, "SFIX", qualifies=True, facts={"pdh": 3.485})
    c.docs[S.day_id(SISO, "YSXT")] = _day(SISO, "YSXT", qualifies=False, why="not_held")
    c.docs[S.day_id("2026-12-10", "CABO")] = _day("2026-12-10", "CABO", qualifies=True)
    pairs = [(SISO, "CABO"), (SISO, "sfix"), (SISO, "YSXT"), (SISO, "AXG"), (SISO, "CABO")]
    got = S.qualifying(pairs, db=db)
    assert set(got) == {(SISO, "CABO"), (SISO, "SFIX")}                           # NEG: YSXT not held, AXG absent
    assert len(c.finds) == 1
    q, proj = c.finds[0]
    assert q["qualifies"] is True and set(q["_id"]["$in"]) == {S.day_id(SISO, s) for s in ("CABO", "SFIX", "YSXT", "AXG")}
    assert set(proj) == set(S.QUAL_FIELDS)
    assert "tile" not in got[(SISO, "CABO")]                                      # projected — no bars leak
    assert got[(SISO, "CABO")]["facts"] == {"pdh": 4.7}


def test_qualifying_fault_is_none():
    assert S.qualifying([(SISO, "CABO")], db=FakeDB(raises=True)) is None        # NEG


def test_qualifying_session_is_the_rows_own_date():
    db = FakeDB()
    db[S.COLL_DAYS].docs[S.day_id("2026-12-10", "YSXT")] = _day("2026-12-10", "YSXT", qualifies=True)
    assert S.qualifying([(SISO, "YSXT")], db=db) == {}                            # NEG: another day's doc never tags
    assert set(S.qualifying([("2026-12-10", "YSXT")], db=db)) == {("2026-12-10", "YSXT")}


# ── last_pass ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_last_pass_none_newest_fault():
    db = FakeDB()
    assert S.last_pass(SISO, db=db) == (True, None)
    for i in (0, 10, 5):
        db[S.COLL_PASS].docs[f"p{i}"] = {"_id": f"p{i}", "session": SISO, "at": NOW + timedelta(minutes=i)}
    db[S.COLL_PASS].docs["old"] = {"_id": "old", "session": "2026-12-10", "at": NOW + timedelta(days=1)}
    ok, doc = S.last_pass(date(2026, 12, 11), db=db)
    assert ok and doc["_id"] == "p10"
    assert S.last_pass(SISO, db=FakeDB(raises=True)) == (False, None)            # NEG


# ── writers ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_write_day_and_pass_refuse_foreign_keys():
    db = FakeDB()
    with pytest.raises(ValueError):
        S.write_day(db, dict(_day(SISO, "CABO"), alert=True))                    # NEG
    with pytest.raises(ValueError):
        S.write_pass(db, {"_id": "x", "push": 1})                                 # NEG
    assert db.writes() == 0


def test_write_day_never_touches_the_ring():
    db = FakeDB()
    S.write_day(db, _day(SISO, "CABO"))
    assert S.ring_once(db, SISO, "CABO", {"key": "first"}) is True
    S.write_day(db, dict(_day(SISO, "CABO", qualifies=True), ring={"key": "other"}))
    assert db[S.COLL_DAYS].docs[S.day_id(SISO, "CABO")]["ring"] == {"key": "first"}
    assert db[S.COLL_DAYS].docs[S.day_id(SISO, "CABO")]["qualifies"] is True


def test_ring_once_never_overwrites():
    db = FakeDB()
    S.write_day(db, _day(SISO, "YSXT"))
    assert S.ring_once(db, SISO, "YSXT", {"key": "SHADOW:SF:2026-12-11|YSXT|day2", "entry_px": 5.24}) is True
    assert S.ring_once(db, SISO, "YSXT", {"key": "again", "entry_px": 9.99}) is False      # NEG
    assert db[S.COLL_DAYS].docs[S.day_id(SISO, "YSXT")]["ring"]["entry_px"] == 5.24
    assert S.ring_once(db, SISO, "NOPE", {"key": "x"}) is False                   # NEG: no day doc → no upsert
    assert S.day_id(SISO, "NOPE") not in db[S.COLL_DAYS].docs


def test_write_pass_one_insert():
    db = FakeDB()
    S.write_pass(db, {"_id": "2026-12-11|10:05:00", "at": NOW, "session": SISO, "state": "ok"})
    assert db[S.COLL_PASS].writes == 1 and len(db[S.COLL_PASS].docs) == 1


# ── lease ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_lease_is_on_its_own_state_collection():
    db = FakeDB()
    st = S.lease(db)
    assert isinstance(st, ST.GajjalaStore)
    assert st.coll(ST.STATE) is db[S.COLL_STATE]
    first = st.claim_lease(NOW, ST.LEASE_ON_DEMAND)
    assert first
    second = S.lease(db).claim_lease(NOW + timedelta(seconds=5), ST.LEASE_ON_DEMAND)
    assert not second                                                             # NEG: held → refused
    assert st.release_lease(NOW + timedelta(seconds=10), first.token)
    assert S.lease(db).claim_lease(NOW + timedelta(seconds=15), ST.LEASE_ON_DEMAND)


def test_store_source_has_no_push_or_gg_cohort_reads():
    src = open(S.__file__, encoding="utf-8").read()
    for bad in ("push", "notifications", "gajjala_scan", "gajjala_reads", "read_day", "ran_of", "runseat"):
        assert bad not in src.replace("SF_PUSH_MODE", ""), bad                    # NEG


# ── 2026-12-14 float filter (sf_float WP-A test 17) ─────────────────────────────────────────────────────────────
def test_float_state_key_written_and_qual_fields_unchanged():
    assert S.DAY_KEYS[S.DAY_KEYS.index("float") + 1] == "float_state"
    assert S.QUAL_FIELDS == ("session", "symbol", "qualifies", "read", "facts.pdh")  # NEG: the tag read is unchanged
    db = FakeDB()
    S.write_day(db, _day(SISO, "CABO", qualifies=True, float=4_500_000, float_state="ok"))
    got = db[S.COLL_DAYS].docs[S.day_id(SISO, "CABO")]
    assert got["float_state"] == "ok" and got["float"] == 4_500_000
    with pytest.raises(ValueError):
        S.write_day(db, _day(SISO, "CABO", float_status="ok"))                   # NEG: still refuses a foreign key
    assert db.writes() == 1


def test_qualifying_never_hands_back_a_float_over_doc():
    db = FakeDB()
    c = db[S.COLL_DAYS]
    c.docs[S.day_id(SISO, "CABO")] = _day(SISO, "CABO", qualifies=True, float=4_500_000, float_state="ok")
    c.docs[S.day_id(SISO, "SFIX")] = _day(SISO, "SFIX", qualifies=False, why="float_over", float=110_600_000,
                                          float_state="ok", read={"state": "triggered"})
    got = S.qualifying([(SISO, "CABO"), (SISO, "SFIX")], db=db)
    assert set(got) == {(SISO, "CABO")}                                           # NEG: float_over → no 🎓 tag
