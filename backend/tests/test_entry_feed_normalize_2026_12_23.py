"""🧭 Entry feed B1 — the normalizers (BUILD SPEC entry-quality 2026-12-23 §4, §5 B1).

The fixtures below are built in the shapes the stores WRITE (gajjala/run.py upsert_read + record_pass, luk/run.py
_read_body / upsert_short_read, stockfessor/run.py _blank_day + store.write_pass, the claim docs of
supply_demand.demand_alerts.claim_key). Doc keys beyond those cites are INFERENCE (spec §5 B1). The fakes here are
imported by the other entry-feed test files (the tests/ package precedent).
"""
from __future__ import annotations

import copy
import threading
from datetime import datetime, timedelta, timezone

import pytest

from chart_maps.entry_feed import build as B
from chart_maps.entry_feed import constants as EC
from chart_maps.entry_feed import normalize_gg as NGG
from chart_maps.entry_feed import normalize_luk as NLK
from chart_maps.entry_feed import normalize_sf as NSF
from chart_maps.entry_feed import readonly as RO
from chart_maps.entry_feed import schema as SC
from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import store as GS
from chart_maps.gajjala import variant as GV
from chart_maps.luk import constants as LC
from chart_maps.luk import detectors as LDT
from chart_maps.luk import store as LS
from chart_maps.luk.variant import LUK
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import store as SFST

ET = GA.ET
UTC = timezone.utc
ISO = "2026-12-22"                                          # a Tuesday, a full session


def et(hh, mm, ss=0):
    return datetime(2026, 12, 22, hh, mm, ss, tzinfo=ET)


# ── an in-memory collection (the operators the stores and the feed use) ───────────────────────────────────────────
def _get(d, path):
    cur = d
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None, False
        cur = cur[p]
    return cur, True


def _match(d, q):
    for k, cond in (q or {}).items():
        v, present = _get(d, k)
        if isinstance(cond, dict) and any(str(x).startswith("$") for x in cond):
            for op, arg in cond.items():
                if op == "$in" and not (present and v in arg):
                    return False
                if op == "$ne" and present and v == arg:
                    return False
                if op == "$exists" and bool(present) != bool(arg):
                    return False
                if op == "$gt" and not (present and v is not None and v > arg):
                    return False
                if op == "$gte" and not (present and v is not None and v >= arg):
                    return False
                if op == "$lte" and not (present and v is not None and v <= arg):
                    return False
        elif not present or v != cond:
            return False
    return True


class _Res:
    def __init__(self, matched=0, upserted_id=None):
        self.matched_count = matched
        self.modified_count = matched
        self.upserted_id = upserted_id


class FakeColl:
    """Dict-backed; thread-safe; insert_one raises pymongo's DuplicateKeyError on a taken _id. `writes` logs every
    write call; `fail` = {op: Exception} raises on that op."""

    def __init__(self, docs=None):
        self.docs = {}
        self.writes = []
        self.indexes = []
        self.fail = {}
        self._lock = threading.RLock()
        for d in docs or []:
            self.docs[d["_id"]] = copy.deepcopy(d)

    def _maybe_fail(self, op):
        if op in self.fail:
            raise self.fail[op]

    def find(self, q=None, projection=None, sort=None):
        self._maybe_fail("find")
        with self._lock:
            out = [copy.deepcopy(d) for d in self.docs.values() if _match(d, q or {})]
        if sort:
            for key, direction in reversed(sort):
                out.sort(key=lambda d: (d.get(key) is None, d.get(key)), reverse=direction < 0)
        if projection:
            keep = {k for k, v in projection.items() if v}
            out = [{k: v for k, v in d.items() if k in keep or k == "_id"} for d in out]
        return out

    def find_one(self, q=None, projection=None, sort=None):
        self._maybe_fail("find_one")
        rows = self.find(q, projection, sort)
        return rows[0] if rows else None

    def count_documents(self, q=None):
        return len(self.find(q))

    def distinct(self, key, q=None):
        return sorted({d.get(key) for d in self.find(q) if d.get(key) is not None})

    def insert_one(self, doc):
        self._maybe_fail("insert_one")
        from pymongo.errors import DuplicateKeyError
        with self._lock:
            self.writes.append(("insert_one", doc.get("_id")))
            if doc["_id"] in self.docs:
                raise DuplicateKeyError("dup")
            self.docs[doc["_id"]] = copy.deepcopy(doc)
        return _Res(upserted_id=doc["_id"])

    def replace_one(self, q, doc, upsert=False):
        self._maybe_fail("replace_one")
        with self._lock:
            self.writes.append(("replace_one", q.get("_id")))
            self.docs[q["_id"]] = copy.deepcopy(dict(doc, _id=q["_id"]))
        return _Res(matched=1)

    def update_one(self, q, upd, upsert=False):
        self._maybe_fail("update_one")
        with self._lock:
            self.writes.append(("update_one", q.get("_id")))
            d = next((x for x in self.docs.values() if _match(x, q)), None)
            if d is None:
                if not upsert:
                    return _Res()
                d = {"_id": q["_id"]}
                self.docs[q["_id"]] = d
                for k, v in (upd.get("$setOnInsert") or {}).items():
                    d[k] = copy.deepcopy(v)
            for k, v in (upd.get("$set") or {}).items():
                d[k] = copy.deepcopy(v)
        return _Res(matched=1)

    def find_one_and_update(self, q, upd, upsert=False, return_document=None):
        self._maybe_fail("find_one_and_update")
        with self._lock:
            self.writes.append(("find_one_and_update", q.get("_id")))
            d = self.docs.get(q["_id"])
            if d is None:
                if not upsert:
                    return None
                d = self.docs[q["_id"]] = {"_id": q["_id"]}
            for k, v in (upd.get("$inc") or {}).items():
                d[k] = (d.get(k) or 0) + v
            return copy.deepcopy(d)

    def create_index(self, spec, **kw):
        self.writes.append(("create_index", tuple(spec)))
        self.indexes.append((tuple(spec), kw))


class FakeDb(dict):
    def __missing__(self, name):
        c = self[name] = FakeColl()
        return c


# ── real-shape fixtures ────────────────────────────────────────────────────────────────────────────────────────
GG_NOW = et(10, 6)                                           # the cron pass reads the 10:05 bar at minute 1
GG_WALL = et(10, 6, 40)


def gg_read(state="aplus", **kw):
    r = {"setup": "bull_flag", "state": state, "frame": "5m", "ready": True, "broke": state != "forming",
         "trigger": 4.10, "stop": 3.90, "risk_pct": 4.88, "entry_bar_t": f"{ISO} 10:05",
         "criteria": [{"key": "k1_leg", "label": "a leg of demand bars", "ok": True, "value": "3 bars", "need": "≥ 2"},
                      {"key": "k2_quiet", "label": "a quiet pullback", "ok": True, "value": "0.4×", "need": "≤ 0.5×"}],
         "missed": [], "unjudged": [], "reason": "", "as_of_bar_t": f"{ISO} 10:05"}
    r.update(kw)
    return r


def gg_doc(sym="AKAN", setups=None, updated=GG_NOW, **kw):
    d = {"_id": f"{ISO}|{sym}", "date": ISO, "symbol": sym, "updated_at": updated.astimezone(UTC),
         "at": updated.astimezone(UTC), "as_of_bar_t5": f"{ISO} 10:05", "as_of_bar_t15": f"{ISO} 10:00",
         "setups": setups if setups is not None else {"bull_flag": gg_read(),
                                                      "kiss_fly": {"setup": "kiss_fly", "state": "none",
                                                                   "frame": "5m", "criteria": [], "reason": "no leg"}},
         "ctx": {"float": {"text": "4.1M"}}, "tile": {"bars5": [{"t": f"{ISO} 10:00", "o": 4.0, "h": 4.05, "l": 3.95,
                                                                "c": 4.02, "v": 100000},
                                                               {"t": f"{ISO} 10:05", "o": 4.02, "h": 4.2, "l": 4.0,
                                                                "c": 4.15, "v": 250000}]},
         "listed": {"since": ISO}, "stopped_today": {}}
    d.update(kw)
    return d


def gg_pass(at=et(10, 1), status="ok", errors=(), date=ISO):
    return {"_id": GS.LATEST_CRON_ID, "date": date, "at": at.astimezone(UTC), "status": status,
            "errors": list(errors), "pass_id": f"{date}|{at.strftime('%H:%M')}", "pointer": GS.LATEST_CRON_ID}


def gg_store(docs=(), pass_doc="default", alerts=(), ledger=()):
    colls = {n: FakeColl() for n in GS.ALL}
    for d in docs:
        colls[GS.READS].docs[d["_id"]] = copy.deepcopy(d)
    p = gg_pass() if pass_doc == "default" else pass_doc
    if p is not None:
        colls[GS.PASSES].docs[p["_id"]] = copy.deepcopy(p)
    for a in alerts:
        colls[GS.ALERTS].docs[a["_id"]] = copy.deepcopy(a)
    for g in ledger:
        colls[GS.LEDGER].docs[g["_id"]] = copy.deepcopy(g)
    return GS.GajjalaStore(colls=colls), colls


LUK_NOW = et(9, 41)
LUK_WALL = et(9, 41, 30)


def luk_read(state="aplus", **kw):
    r = {"setup": "pullback_reversal", "state": state, "reason": "", "frame": "5m", "trigger": 12.0, "stop": 11.7,
         "stop_src": LDT.SRC_LOD, "risk_pct": 2.5, "r_usd": 0.3, "entry_bar_t": f"{ISO} 09:40",
         "as_of_bar_t": f"{ISO} 09:40", "lod": 11.7,
         "criteria": [{"key": "flush", "label": "flush into the hourly 9/21", "ok": True, "value": "-3.1%",
                       "need": "a flush"}],
         "facts": {"window_text": "his candle window"}, "listed_why": None}
    r.update(kw)
    return r


def luk_doc(sym="LGX", setups=None, updated=LUK_NOW, **kw):
    d = {"_id": f"{ISO}|{sym}", "date": ISO, "symbol": sym, "updated_at": updated.astimezone(UTC),
         "at": updated.astimezone(UTC), "as_of_bar_t5": f"{ISO} 09:40", "as_of_bar_t1": f"{ISO} 09:40",
         "as_of_bar_t60": f"{ISO} 09:30",
         "setups": setups if setups is not None else {
             "pullback_reversal": luk_read(),
             "opening_range_high": luk_read("listed", setup="opening_range_high", listed_why=LDT.chase_why()),
             "inside_day_pdh": {"setup": "inside_day_pdh", "state": "none", "criteria": []}},
         "facts": {"tier": "lead"}, "tile": {"bars5": [{"t": f"{ISO} 09:40", "o": 11.8, "h": 12.1, "l": 11.75,
                                                       "c": 12.05, "v": 90000}]},
         "screens_rank": {}, "tier": "lead", "cap_text": "$2.1B"}
    d.update(kw)
    return d


def luk_short_doc(sym="SOXX", **kw):
    r = luk_read(setup="pullback_short", side="short", trigger=200.0, stop=204.0, stop_src="hod", r_usd=4.0,
                 risk_pct=2.0, lod=None, hod=204.0)
    d = luk_doc(sym, setups={"pullback_short": r}, side="short", vehicle=LC.LUK_SHORT_VEHICLES.get(sym),
                inverse_of=None, etf=True, chg_pct=-1.2)
    d.update(kw)
    return d


def luk_pass(at=et(9, 36), status="ok", errors=()):
    return {"_id": GS.LATEST_CRON_ID, "date": ISO, "at": at.astimezone(UTC), "status": status,
            "errors": list(errors), "pointer": GS.LATEST_CRON_ID}


def luk_store(docs=(), short_docs=(), pass_doc="default", alerts=(), short_alerts=(), ledger=()):
    colls = {n: FakeColl() for n in LS.LOGICAL}
    for d in docs:
        colls[GS.READS].docs[d["_id"]] = copy.deepcopy(d)
    p = luk_pass() if pass_doc == "default" else pass_doc
    if p is not None:
        colls[GS.PASSES].docs[p["_id"]] = copy.deepcopy(p)
    for a in alerts:
        colls[GS.ALERTS].docs[a["_id"]] = copy.deepcopy(a)
    for g in ledger:
        colls[GS.LEDGER].docs[g["_id"]] = copy.deepcopy(g)
    sr, sa = FakeColl(short_docs), FakeColl(short_alerts)
    colls[LS.SCREENS_KEY] = FakeColl()
    colls[LS.SHORT_READS_KEY] = sr
    colls[LS.SHORT_ALERTS_KEY] = sa
    return LS.LukStore(colls=colls), colls


SF_NOW = et(9, 56)
SF_WALL = et(9, 56, 20)


def sf_doc(sym="YSXT", read=None, **kw):
    d = {"_id": SFST.day_id(ISO, sym), "session": ISO, "symbol": sym, "day1": "2026-12-21", "qualifies": True,
         "why": None, "updated_at": SF_NOW.astimezone(UTC), "v": SFR.SF_VERSION,
         "read": read if read is not None else {
             "state": "triggered", "level": 4.6, "reclaim_t": f"{ISO} 09:55", "entry_t": "2026-12-22T14:55:31+00:00",
             "entry_px": 4.7, "skip_px": 8.0, "gain_pct": 17.5, "push_t": f"{ISO} 09:35", "fail_t": f"{ISO} 09:40"},
         "tile": {"bars": [{"t": f"{ISO} 09:55", "o": 4.5, "h": 4.72, "l": 4.48, "c": 4.7, "v": 400000}]},
         "ring": {"state": "shadow"}}
    d.update(kw)
    return d


def sf_db(docs=(), pass_doc="default"):
    db = FakeDb()
    for d in docs:
        db[SFST.COLL_DAYS].docs[d["_id"]] = copy.deepcopy(d)
    p = ({"_id": "p1", "session": ISO, "at": et(9, 51).astimezone(UTC), "state": "ok", "faults": []}
         if pass_doc == "default" else pass_doc)
    if p is not None:
        db[SFST.COLL_PASS].docs[p["_id"]] = copy.deepcopy(p)
    return db


def build_gg(st, now=GG_NOW, wall=GG_WALL, extra=None, cron=True):
    log = RO.ReadLog(now)
    return B.build(EC.GG, RO.read_store_gg(st, log=log), ISO, now, cron=cron, extra=extra or {},
                   published_t=wall, log_=log)


def build_luk(st, now=LUK_NOW, wall=LUK_WALL, extra=None, cron=True):
    log = RO.ReadLog(now)
    return B.build(EC.LUK, RO.read_store_luk(st, log=log), ISO, now, cron=cron, extra=extra or {},
                   published_t=wall, log_=log)


def build_sf(db, now=SF_NOW, wall=SF_WALL, extra=None, cron=True):
    log = RO.ReadLog(now)
    return B.build(EC.SF, RO.read_db(db, log=log), ISO, now, cron=cron, extra=extra or {}, published_t=wall,
                   log_=log)


def by(rows, **kw):
    return [c for c in rows if all(c.get(k) == v for k, v in kw.items())]


HALTS_OK = {"halts": {"read_ok": True, "read_at": GG_NOW, "session_date": ISO}}


# ── 🚩 GG ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_gg_current_aplus_row_carries_every_field():
    st, _ = gg_store([gg_doc()], alerts=[{"_id": GA.shadow_key(ISO, "AKAN", "bull_flag"), "date": ISO,
                                          "state": "shadow"}])
    out = build_gg(st, extra=HALTS_OK)
    rows = out["candidates"]["long"]
    c = by(rows, setup="bull_flag")[0]
    assert list(c) == list(SC.CANDIDATE_KEYS)
    assert c["state"] == "current_aplus" and c["native_state"] == "aplus" and c["history_kind"] is None
    assert c["strategy"] == "gajjala" and c["variant"] == GV.GG5.key and c["side"] == "long"
    assert c["vehicle"] == {"symbol": "AKAN", "direction": "long", "underlying": None}
    assert c["trigger"] == 4.10 and c["stop"]["px"] == 3.90 and c["stop"]["structural"] is True
    assert c["stop"]["source"] == "gg_alert"
    assert c["bar_close_t"]["et"].startswith("2026-12-22T10:05:00")
    assert c["observed_t"]["et"].startswith("2026-12-22T10:06:00")
    assert c["published_t"]["et"].startswith("2026-12-22T10:06:40")
    assert c["publish_lag_s"] == 100.0
    assert B.aware(c["fresh_until"]) - B.aware(c["bar_close_t"]) == timedelta(seconds=GA.max_entry_age_sec(GV.GG5))
    assert c["expiry_t"] == c["fresh_until"]                    # 10:10:30 is before the 15:30 lane cutoff
    from trading import gajjala_entry as GE
    assert c["max_entry"]["px"] == pytest.approx(4.10 + GE.GAJJALA_MISSED_R * 0.20)
    assert c["latest_bar"] == {"t": f"{ISO} 10:05", "o": 4.02, "h": 4.2, "l": 4.0, "c": 4.15, "v": 250000}
    assert [e["key"] for e in c["evidence"]] == ["k1_leg", "k2_quiet"]
    assert c["basis"]["collection"] == GS.READS and c["basis"]["doc_id"] == f"{ISO}|AKAN"
    assert c["basis"]["pass_id"] == f"{ISO}|10:06" and c["basis"]["cron"] is True and c["basis"]["modeled"] is False
    assert c["basis"]["claim"]["state"] == "shadow"             # shadow stays shadow
    assert c["coverage"]["reason"] is None and c["coverage"]["pass_stale"] is False
    assert c["coverage"]["halts"] == {"read_ok": True, "read_at": B.stamp(GG_NOW), "session_date": ISO}
    assert c["invalidation"] is None
    assert c["signal_ok"] == {"ok": True, "why_not": []}
    w = by(rows, setup="kiss_fly")[0]
    assert w["state"] == "watching" and w["signal_ok"]["ok"] is False


def test_gg_states_map_per_section_4():
    setups = {"bull_flag": gg_read("triggered"), "kiss_fly": gg_read("stopped", setup="kiss_fly"),
              "horizontal_fade": gg_read("invalid", setup="horizontal_fade", missed=["k6_tight"]),
              "intraday_vcp": gg_read("partial", setup="intraday_vcp"),
              "reversal_squeeze": gg_read("forming", setup="reversal_squeeze", entry_bar_t=None)}
    st, _ = gg_store([gg_doc(setups=setups)])
    rows = build_gg(st, extra=HALTS_OK)["candidates"]["long"]
    st_of = {c["setup"]: c["state"] for c in rows}
    assert st_of == {"bull_flag": "previous_aplus", "kiss_fly": "stopped", "horizontal_fade": "invalidated",
                     "intraday_vcp": "invalidated", "reversal_squeeze": "forming"}
    hf = by(rows, setup="horizontal_fade")[0]
    assert hf["invalidation"]["reason"] == "rule_failed" and hf["invalidation"]["detail"] == ["k6_tight"]
    assert by(rows, setup="kiss_fly")[0]["history_kind"] == "stopped"
    assert by(rows, setup="bull_flag")[0]["history_kind"] == "previous_aplus"


def test_gg_aplus_on_an_older_bar_is_previous_not_current():
    doc = gg_doc(as_of_bar_t5=f"{ISO} 10:10")                   # a newer bar printed: the A+ bar is not the latest
    st, _ = gg_store([doc])
    c = by(build_gg(st, now=et(10, 11), extra=HALTS_OK)["candidates"]["long"], setup="bull_flag")[0]
    assert c["state"] == "previous_aplus" and c["native_state"] == "aplus"


def test_gg_first15_bar_expires_at_its_close():
    doc = gg_doc(setups={"bull_flag": gg_read(entry_bar_t=f"{ISO} 09:40")}, as_of_bar_t5=f"{ISO} 09:40")
    st, _ = gg_store([doc], pass_doc=gg_pass(at=et(9, 36)))
    c = build_gg(st, now=et(9, 41), wall=et(9, 41, 20), extra=HALTS_OK)["candidates"]["long"][0]
    assert c["state"] == "current_aplus"
    assert c["expiry_t"] == c["bar_close_t"]
    assert c["invalidation"]["reason"] == "window_ended" and c["invalidation"]["detail"] == "suppressed_first15"
    assert c["signal_ok"]["ok"] is False and "expired" in c["signal_ok"]["why_not"]


def test_gg_claims_shadow_pushed_refused_none():
    alerts = [{"_id": GA.claim_key(ISO, "AAA", "bull_flag"), "date": ISO, "state": "pushed"},
              {"_id": GA.claim_key(ISO, "BBB", "bull_flag") + "#late", "date": ISO, "state": "late"}]
    st, _ = gg_store([gg_doc("AAA"), gg_doc("BBB"), gg_doc("CCC")], alerts=alerts)
    rows = build_gg(st, extra=HALTS_OK)["candidates"]["long"]
    claim = {c["symbol"]: c["basis"]["claim"] for c in rows if c["setup"] == "bull_flag"}
    assert claim["AAA"]["state"] == "pushed"
    assert claim["BBB"] == {"id": GA.claim_key(ISO, "BBB", "bull_flag") + "#late", "state": "refused",
                            "native": "late"}
    assert claim["CCC"] == {"id": None, "state": "none", "native": None}


def test_gg_no_halt_stamp_reads_unknown_not_clear():
    st, _ = gg_store([gg_doc()])
    c = by(build_gg(st)["candidates"]["long"], setup="bull_flag")[0]
    assert c["coverage"]["halts"] == {"read_ok": False, "read_at": None, "session_date": None}


def test_gg_no_plan_has_no_max_entry_and_is_never_ok():
    st, _ = gg_store([gg_doc(setups={"bull_flag": gg_read(stop=4.10)})])
    c = build_gg(st, extra=HALTS_OK)["candidates"]["long"][0]
    assert c["max_entry"] is None and c["max_entry_why"] == NGG.NO_PLAN_WHY
    assert c["signal_ok"]["ok"] is False and "no_max_entry" in c["signal_ok"]["why_not"]


def test_gg_lane_constants_unreadable_fail_closed(monkeypatch):
    monkeypatch.setattr(NGG, "lane_numbers", lambda: None)
    st, _ = gg_store([gg_doc()])
    c = by(build_gg(st, extra=HALTS_OK)["candidates"]["long"], setup="bull_flag")[0]
    assert c["max_entry"] is None and c["expiry_t"] is None
    assert c["signal_ok"]["ok"] is False and {"no_max_entry", "no_expiry"} <= set(c["signal_ok"]["why_not"])


def test_gg_ledger_row_is_a_modeled_fill_never_a_signal():
    led = {"_id": f"{ISO}|AKAN|bull_flag|aplus", "date": ISO, "symbol": "AKAN", "setup": "bull_flag", "kind": "aplus",
           "line": "shadow", "alert": {"at": "2026-12-22T15:05:30+00:00", "trigger": 4.1, "stop": 3.9}}
    pot = dict(led, _id=f"{ISO}|AKAN|bull_flag|potential", kind="potential")
    st, _ = gg_store([], ledger=[led, pot])
    rows = build_gg(st, extra=HALTS_OK)["candidates"]["long"]
    assert len(rows) == 1                                       # the 🧠 potential row is never fed
    c = rows[0]
    assert c["state"] == "modeled_fill" and c["history_kind"] == "modeled_fill" and c["basis"]["modeled"] is True
    assert c["signal_ok"]["ok"] is False and "modeled" in c["signal_ok"]["why_not"]


# ── 🥇 Luk ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_luk_long_rows_states_and_bounds():
    sk = GA.shadow_key(ISO, "LGX", "pullback_reversal", LUK)
    st, _ = luk_store([luk_doc()], alerts=[{"_id": sk, "date": ISO, "state": "shadow", "mode": "shadow"}])
    out = build_luk(st)
    rows = out["candidates"]["long"]
    pr = by(rows, setup="pullback_reversal")[0]
    assert pr["state"] == "current_aplus" and pr["variant"] == LUK.key
    assert pr["stop"]["source"] == "lod" and pr["stop"]["structural"] is True
    assert pr["max_entry"]["px"] == pytest.approx(11.7 * (1 + LC.LUK_NO_CHASE_PCT / 100))
    assert B.aware(pr["expiry_t"]) == B.aware(pr["fresh_until"])
    assert pr["basis"]["claim"]["state"] == "shadow" and pr["basis"]["push_mode"] == "shadow"
    assert pr["signal_ok"]["ok"] is True
    orh = by(rows, setup="opening_range_high")[0]
    assert orh["state"] == "missed" and orh["history_kind"] == "missed" and orh["invalidation"]["reason"] == "chase"
    assert by(rows, setup="inside_day_pdh")[0]["state"] == "watching"


def test_luk_listed_for_a_wide_stop_is_invalidated_not_missed():
    st, _ = luk_store([luk_doc(setups={"pullback_reversal": luk_read("listed", listed_why="stop too wide")})])
    c = build_luk(st)["candidates"]["long"][0]
    assert c["state"] == "invalidated" and c["invalidation"]["reason"] == "not_aplus"


def test_luk_short_carries_side_vehicle_and_no_chase_bound():
    st, _ = luk_store(short_docs=[luk_short_doc("SOXX"), luk_short_doc("MU", vehicle=None)],
                      short_alerts=[{"_id": GA.shadow_key(ISO, "SOXX", "pullback_short", LUK), "date": ISO,
                                     "state": "shadow"}])
    rows = build_luk(st)["candidates"]["short"]
    soxx = by(rows, symbol="SOXX")[0]
    assert soxx["side"] == "short" and soxx["setup"] == "pullback_short"
    assert soxx["vehicle"] == {"symbol": "SOXS", "direction": "long_inverse_etf", "underlying": "SOXX"}
    assert soxx["stop"]["source"] == "hod" and soxx["stop"]["structural"] is True
    assert soxx["max_entry"] is None and soxx["max_entry_why"] == NLK.SHORT_NO_BOUND_WHY
    assert soxx["basis"]["claim"]["state"] == "shadow" and soxx["basis"]["push_mode"] == "shadow"
    assert soxx["basis"]["collection"] == LS.SHORT_READS
    assert soxx["signal_ok"]["ok"] is False and "no_max_entry" in soxx["signal_ok"]["why_not"]
    mu = by(rows, symbol="MU")[0]
    assert mu["vehicle"] == {"symbol": "MU", "direction": "short", "underlying": None}
    assert soxx["setup_day_key"] == f"{ISO}|SOXX|luk|short|pullback_short"


def test_luk_long_and_short_never_pooled():
    st, _ = luk_store([luk_doc()], [luk_short_doc()])
    out = build_luk(st)
    assert {c["side"] for c in out["candidates"]["long"]} == {"long"}
    assert {c["side"] for c in out["candidates"]["short"]} == {"short"}


def test_luk_parabolic_window_and_pdh_window_by_name():
    assert B.aware(NLK.window_end("parabolic_short", ISO)) == (et(9, 30) + timedelta(
        minutes=LC.LUK_PARABOLIC_WINDOW_MIN)).astimezone(UTC)
    assert B.aware(NLK.window_end("pullback_reversal", ISO)) == (et(9, 30) + timedelta(
        minutes=LC.LUK_TRIGGER_WINDOW_END_MIN)).astimezone(UTC)
    assert B.aware(NLK.window_end("inside_day_pdh", ISO)) == et(16, 0).astimezone(UTC)
    assert NLK.window_end("no_such_setup", ISO) is None


def test_luk_unknown_stop_source_is_not_structural():
    st, _ = luk_store([luk_doc(setups={"pullback_reversal": luk_read(stop_src="breakout_bar_low")})])
    c = build_luk(st)["candidates"]["long"][0]
    assert c["stop"]["structural"] is False and c["signal_ok"]["ok"] is False


def test_luk_on_demand_and_refresh_reads_never_current_coverage():
    st, _ = luk_store([luk_doc("AAA", on_demand=True), luk_doc("BBB", refresh_only=True)])
    rows = build_luk(st)["candidates"]["long"]
    cov = {c["symbol"]: c["coverage"]["reason"] for c in rows if c["setup"] == "pullback_reversal"}
    assert cov == {"AAA": "on_demand", "BBB": "not_reread"}
    assert not any(c["signal_ok"]["ok"] for c in rows)


# ── 🎓 Stock Fessor ────────────────────────────────────────────────────────────────────────────────────────────
def test_sf_triggered_row_is_modeled_and_never_ok():
    c = build_sf(sf_db([sf_doc()]))["candidates"]["long"][0]
    assert c["state"] == "current_aplus" and c["native_state"] == "triggered"
    assert c["basis"]["modeled"] is True and c["stop"]["structural"] is False and c["stop"]["source"] == "inferred_pct"
    assert c["stop"]["px"] == pytest.approx(4.7 * (1 - SFR.SF_STOP_PCT / 100))
    assert c["max_entry"]["px"] == 8.0 and c["setup"] == SFR.SF_SUB
    assert any(e["label"] == NSF.MODELED_TEXT for e in c["evidence"])
    assert c["basis"]["claim"]["state"] == "shadow"
    assert c["signal_ok"]["ok"] is False
    assert {"modeled", "stop_not_structural"} <= set(c["signal_ok"]["why_not"])


@pytest.mark.parametrize("native,want", [("waiting", "watching"), ("first_push", "forming"),
                                         ("push_failed", "forming"), ("late", "missed"), ("not_held", "invalidated"),
                                         ("split", "invalidated"), ("too_extended", "invalidated"),
                                         ("closed", "expired"), ("held_over", "expired"), ("no_push", "expired"),
                                         ("no_facts", "unknown"), ("brand_new_word", "unknown")])
def test_sf_state_map(native, want):
    c = build_sf(sf_db([sf_doc(read={"state": native, "level": 4.6})]))["candidates"]["long"][0]
    assert c["state"] == want and c["signal_ok"]["ok"] is False


def test_sf_triggered_without_entry_is_forming():
    c = build_sf(sf_db([sf_doc(read={"state": "triggered", "level": 4.6, "reclaim_t": f"{ISO} 09:55"})]))
    assert c["candidates"]["long"][0]["state"] == "forming"


def test_sf_day_docs_read_fault_is_critical():
    db = sf_db([sf_doc()])
    db[SFST.COLL_DAYS].fail["find"] = RuntimeError("boom")
    assert build_sf(db)["critical"] == [SFST.COLL_DAYS]


# ── shared ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_missing_state_key_is_unknown_never_watching():
    st, _ = gg_store([gg_doc(setups={"bull_flag": {"setup": "bull_flag", "frame": "5m"}})])
    c = build_gg(st, extra=HALTS_OK)["candidates"]["long"][0]
    assert c["state"] == "unknown" and c["native_state"] is None
    st2, _ = luk_store([luk_doc(setups={"pullback_reversal": {"setup": "pullback_reversal"}})])
    assert build_luk(st2)["candidates"]["long"][0]["state"] == "unknown"


def test_source_docs_never_mutated():
    doc = gg_doc()
    st, colls = gg_store([doc])
    before = copy.deepcopy(colls[GS.READS].docs)
    build_gg(st, extra=HALTS_OK)
    assert colls[GS.READS].docs == before
    assert all(not c.writes for c in colls.values())
