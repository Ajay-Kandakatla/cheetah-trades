"""🌆 End-of-session names → 🤖 seats on the 👀 Watch — the engine (spec onwatch rev 2 2026-11-30 §3.1–3.3, WP-A).

Ajay 2026-11-30, verbatim: "From toda, I would like you to add EOD high demand ones in to watch list... Which has a very
good price acction at the end of session, Like AEHL was yesterday.." · "Don't add it as a separate tab but bake them in to
watch list.. Its just a criteraia..".

Pins: the AEHL half-day replica (11-27: close 13:00 at 12.90 from `last.day_c`, bars 13:05–17:00, last 14.1876 → +9.9814,
#7 of 65 → seated); K10 from the LAST after-hours pass (a later "closed" pass with rows [] never empties it); the top-k
Decimal ceil; intact = still a potential at the end; one entry per name; his / 🚫 / × never seat; 2 sessions then
"aged"; judged ONCE; every read fault writes nothing and is judged again next minute; C7 — a removal keeps the earlier
removal history (FULL reads); the ⓘ line; the caution numbers == the fixture. NEGATIVES are the point.
"""
from __future__ import annotations

import copy
import inspect
import json
import math
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import auto as A
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import eodwatch as E
from chart_maps.gajjala_watch import runners as RN
from tests.test_gajjala_store import FakeColl, match

ET = ZoneInfo("America/New_York")
B0 = date(2026, 11, 25)            # Wed, a full day (11-26 Thanksgiving)
B = date(2026, 11, 27)             # Fri, the HALF day — AEHL
S = date(2026, 11, 30)             # Mon — the seat session
S2 = date(2026, 12, 1)             # Tue
S3 = date(2026, 12, 2)
BI, SI, S2I, B0I = B.isoformat(), S.isoformat(), S2.isoformat(), B0.isoformat()
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "gajjala" / "ah_runner_2026_11_17_run75.json"
RESULTS = (Path(__file__).resolve().parents[3] / "eod-audits" / "research" / "2026-11-17_ah_runner_next_day" / "out"
           / "results.json")


def et(d, h, m, s=0):
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=ET)


def z(t):
    return t.astimezone(timezone.utc)


NOW = z(et(S, 4, 1, 30))


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ── fakes ────────────────────────────────────────────────────────────────────────────────────────────────────────
class Cursor(list):
    def sort(self, key, direction):
        return Cursor(sorted(self, key=lambda d: d[key], reverse=direction < 0))

    def limit(self, n):
        return Cursor(self[:n])


class Counting(FakeColl):
    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail)
        self.finds = []

    def find(self, q=None, projection=None):
        self.finds.append((copy.deepcopy(q), copy.deepcopy(projection)))
        return super().find(q, projection)


class PassColl(Counting):
    """gajjala_passes with a cursor (.sort / .limit) and `_id: {$nin}` honoured (test_gajjala_store.match ignores it)."""

    def find(self, q=None, projection=None):
        self.finds.append((copy.deepcopy(q), copy.deepcopy(projection)))
        self._guard()
        q = dict(q or {})
        idc = q.pop("_id", None)
        nin = idc.get("$nin", []) if isinstance(idc, dict) else []
        return Cursor(copy.deepcopy(d) for d in self.docs.values() if d["_id"] not in nin and match(d, q))


def _project(doc, proj):
    if doc is None or not proj:
        return doc
    if all(not v for v in proj.values()):
        return {k: v for k, v in doc.items() if k not in proj}
    return {k: v for k, v in doc.items() if k in proj or k == "_id"}


class ProjListColl(FakeColl):
    """The list collection — HONOURS a find_one projection (so a light read is caught, C7) and records every one."""

    def __init__(self, docs=None, fail=False):
        super().__init__(docs, fail)
        self.reads, self.projections, self.updates = [], [], []

    def find_one(self, q=None, projection=None):
        self.reads.append(copy.deepcopy(q))
        self.projections.append(copy.deepcopy(projection))
        return _project(super().find_one(q), projection)

    def update_one(self, q, upd, upsert=False):
        self.updates.append(copy.deepcopy(q))
        return super().update_one(q, upd, upsert)


def edb(manual=("OMH",), eod=None, *, fail=False):
    docs = [{"_id": C.LIST_DOC_ID, "symbols": list(manual)}]
    if eod is not None:
        docs.append(dict(eod, _id=C.EOD_DOC_ID))
    return {C.COLL_LIST: ProjListColl(docs, fail=fail), C.COLL_TILES: FakeColl(), C.COLL_ALERTS: FakeColl(),
            C.COLL_STATE: FakeColl()}


def eod_doc(db):
    return db[C.COLL_LIST].docs.get(C.EOD_DOC_ID)


def eod_reads(db):
    return [q for q in db[C.COLL_LIST].reads if q == {"_id": C.EOD_DOC_ID}]


# ── builders ─────────────────────────────────────────────────────────────────────────────────────────────────────
def bar(d, hhmm, c, *, h=None, s=None, v=10_000):
    b = {"t": f"{d.isoformat()} {hhmm}", "o": c, "h": h if h is not None else c, "l": c, "c": c, "v": v}
    if s:
        b["s"] = s
    return b


def full_day_s(hhmm):
    """The bars' OWN `s` label — the full-day clock (it IGNORES half days: the 11-27 trap)."""
    return C.BAR_PRE if hhmm <= "09:30" else (None if hhmm <= "16:00" else C.BAR_AH)


AEHL_ROWS = [("09:00", 12.0, None), ("09:35", 12.2, None), ("12:00", 12.5, None), ("13:00", 12.90, None),
             ("13:05", 13.6, None), ("13:45", 15.5, 15.94), ("14:30", 14.0, None), ("15:00", 13.3, None),
             ("16:00", 13.3, None), ("16:05", 13.4, None), ("16:30", 13.8, None), ("17:00", 14.1876, None)]


def aehl_bars(d=B):
    return [bar(d, t, c, h=h, s=full_day_s(t)) for t, c, h in AEHL_ROWS]


def scan_doc(sym, d=B, day_c=1.0, tape="afterhours"):
    last = {"prev_close": 0.5, "tape_session": tape}
    if day_c is not None:
        last["day_c"] = day_c
    return {"_id": f"{d.isoformat()}|{sym}", "date": d.isoformat(), "symbol": sym, "last": last}


def read_doc(sym, bars, d=B):
    return {"_id": ST.key(d, sym), "date": d.isoformat(), "symbol": sym, "at": z(et(d, 17, 1)),
            "tile": {"bars5": bars}}


def simple(sym, pct, d=B, close=1.0):
    """A scanner name: the 13:00 bar closes at `close` (= day_c), the 17:00 bar `pct` above it."""
    return (scan_doc(sym, d, close),
            read_doc(sym, [bar(d, "13:00", close), bar(d, "17:00", round(close * (1 + pct / 100), 6), s=C.BAR_AH)], d))


TOP6 = [60.0, 45.0, 33.0, 21.0, 15.5, 12.25]
BELOW = [round(9.5 - 0.3 * i, 2) for i in range(58)]           # #8 = 9.5 → "under_top"


def k10_row(sym, gain, price, reg, pos=0.62, vol=3_100_000):
    return {"symbol": sym, "price": price, "reg_close": reg, "reg_close_src": "snapshot_day_c", "rth_high": reg * 1.1,
            "rth_low": reg * 0.5, "close_pos": pos, "ah_volume": vol, "ah_gain_pct": gain}


def pass_doc(d, hhmm, tape, rows, **extra):
    h, m = map(int, hhmm.split(":"))
    return dict({"_id": f"{d.isoformat()}|{hhmm}", "date": d.isoformat(), "at": z(et(d, h, m)), "tape_session": tape,
                 "postmarket": {"rows": rows, "unchecked_n": 0}}, **extra)


AEHL_K10 = k10_row("AEHL", 9.98, 14.19, 12.9)
KTEN_K10 = k10_row("KTEN", 7.5, 2.15, 2.0, pos=0.9, vol=400_000)


def half_day_passes(d=B):
    """The 11-27 shape: K10 listed AEHL at the 17:01 pass; the 17:44 / 20:01 passes are "closed" with rows []."""
    return [pass_doc(d, "16:31", "afterhours", [AEHL_K10]),
            pass_doc(d, "17:01", "afterhours", [AEHL_K10, KTEN_K10]),
            pass_doc(d, "17:44", "closed", []), pass_doc(d, "20:01", "closed", []),
            dict(pass_doc(d, "20:01", "afterhours", [k10_row("JUNK", 50.0, 3.0, 2.0)]), _id=ST.LATEST_ID),
            dict(pass_doc(d, "20:01", "afterhours", [k10_row("JUNK", 50.0, 3.0, 2.0)]), _id=ST.LATEST_CRON_ID,
                 pointer=ST.LATEST_CRON_ID)]


def tracker(sym, setup, state=GC.POTENTIAL_STATE, kind=GC.POTENTIAL_KINDS[0], d=B, **extra):
    return dict({"_id": ST.potential_key(d, sym, setup), "date": d.isoformat(), "symbol": sym, "setup": setup,
                 "state_path": [{"state": GC.POTENTIAL_STATE, "kind": GC.POTENTIAL_KINDS[1]},
                                {"state": state, "kind": kind}]}, **extra)


def replica(d=B):
    """The AEHL half-day replica: 64 scanner names + AEHL (65), two names with no close / no post, the 11-27 pass
    shape, and one 🌀 intact tracker (VCPX, no reads)."""
    scans, reads = [scan_doc("AEHL", d, 12.90)], [read_doc("AEHL", aehl_bars(d), d)]
    for i, p in enumerate(TOP6 + BELOW):
        s_, r_ = simple(f"Q{i:02d}", p, d)
        scans.append(s_)
        reads.append(r_)
    scans.append(scan_doc("NOCL", d, None, tape="rth"))
    reads.append(read_doc("NOCL", [bar(d, "17:00", 2.0, s=C.BAR_AH)], d))
    scans.append(scan_doc("NOPO", d, 2.0))
    reads.append(read_doc("NOPO", [bar(d, "13:00", 2.0)], d))
    return {"scans": scans, "reads": reads, "passes": half_day_passes(d),
            "trackers": [tracker("VCPX", "intraday_vcp", d=d)]}


def world(scans=(), reads=(), passes=(), trackers=(), *, flagged=(), fail=()):
    g5 = ST.GajjalaStore(colls={
        ST.SCAN: Counting(list(scans), fail="scan" in fail), ST.READS: Counting(list(reads), fail="reads" in fail),
        ST.PASSES: PassColl(list(passes), fail="passes" in fail),
        ST.POTENTIALS: Counting(list(trackers), fail="trackers" in fail),
        ST.STATE: FakeColl([{"_id": ST.BROKER_STATE_ID, "added": list(flagged)}], fail="broker" in fail)})
    g1 = ST.GajjalaStore(colls={ST.READS: Counting([]), ST.POTENTIALS: Counting([])}, variant=V.GG1)
    return {V.GG5.key: g5, V.GG1.key: g1}


def W(**kw):
    r = replica()
    r.update({k: v for k, v in kw.items() if k in r})
    return world(**r, **{k: v for k, v in kw.items() if k not in r})


def finds(st, name):
    return len(st[V.GG5.key].coll(name).finds)


def step(db, st, now=NOW, *, session=S, manual=None, dry=False):
    m = manual if manual is not None else CO.owner_symbols(db)
    return E.step(now, session, db=db, manual=m, dry=dry, stores=st)


def judged_doc(*isos, **kw):
    return {iso: dict({"at": NOW, "n": 0, "k": 0, "cut": None, "demand_pass_et": None, "n_demand": 0, "n_top": 0,
                       "n_intact": 0, "n_seated": 0, "skipped": {k: 0 for k in C.EOD_SKIP_KEYS}}, **kw)
            for iso in isos}


def ent(sym, session=SI, base=BI, *, pct=5.0, kinds=("top",), seated=None, **kw):
    t = seated if seated is not None else NOW
    return dict({"symbol": sym, "session": session, "base_date": base, "kinds": list(kinds), "setups": [], "pct": pct,
                 "price": 1.05, "close": 1.0, "close_et": "16:00", "last_et": "20:00", "src": "reads", "rank": 1,
                 "n": 10, "k": 1, "k10": None, "seated_at": t, "seated_et": E._hhmm_et(t)}, **kw)


# ── constants ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_constants_are_the_named_ones():
    assert C.EOD_DOC_ID not in (C.LIST_DOC_ID, C.AUTO_DOC_ID, C.RULES_DOC_ID, C.NEWPOT_DOC_ID, C.STATE_LATEST_ID)
    assert C.EOD_MAX_SEATS == C.AUTO_MAX_SYMBOLS == GC.GG_WATCH_N
    assert set(C.EOD_KINDS_ON) <= set(C.EOD_KINDS) and C.EOD_KINDS == ("demand", "top", "intact")
    assert set(C.EOD_INTACT_SETUPS) <= set(GC.SETUPS)
    assert C.EOD_MODULE == E.__name__ and C.EOD_WHY == "eod" and C.EOD_KEEP_SESSIONS == 2
    assert (E._DEMAND, E._TOP, E._INTACT) == C.EOD_KINDS
    assert (E._R_DISMISSED, E._R_NOT_ELIGIBLE, E._R_AGED) == C.EOD_REASONS
    assert E._SK_YOURS == "yours" and E._SK_NOT_UP == "not_up" and E._SK_FULL == "full" and E._SK_SI_SSR == "si_ssr"
    assert E._OFF == "off" and E._WRITE_FAILED == "write_failed" and E._ST_UNREADABLE == "unreadable"
    assert set(C.EOD_PASS_FIELDS) == {"at", "tape_session", "postmarket"}
    assert {"symbol", "setup", "date", "state_path", "si_ssr_add"} == set(C.EOD_TRACKER_FIELDS)


def test_the_pass_tape_word_is_the_scanners():
    from chart_maps.gajjala import scanner as SC
    assert SC.pass_tape_session(et(B, 17, 1)) == C.EOD_PASS_TAPE          # the half day's LAST after-hours pass
    assert SC.pass_tape_session(et(B0, 20, 1)) == C.EOD_PASS_TAPE
    assert SC.pass_tape_session(et(B, 17, 44)) != C.EOD_PASS_TAPE         # NEGATIVE: the closed pass


def test_NEGATIVE_no_eod_section_key_anywhere():
    assert C.SECTION_KEYS == ("yours", "aplus", "auto", "rules", "sissr") and C.SECTION_ORDER == C.SECTION_KEYS
    assert "eod" not in C.SECTION_KEYS and "eod" not in C.SECTION_WORDS and "eod" not in C.SECTION_HINTS
    src = inspect.getsource(C)
    assert not re.search(r"^SECTION\w*EOD|^EOD\w*SECTION", src, re.M)


def test_the_top_imports_are_the_three_named():
    import ast
    tree = ast.parse(inspect.getsource(E))
    froms = [n for n in tree.body if isinstance(n, ast.ImportFrom)]
    app = {(n.module, tuple(a.name for a in n.names)) for n in froms if n.level == 0 and n.module
           and n.module.split(".")[0] in ("chart_maps", "catalysts", "supply_demand", "sepa")}
    rel = sorted(a.name for n in froms if n.level == 1 for a in n.names)
    assert app == {("chart_maps.gajjala", ("constants",))} and rel == ["colls", "constants"]
    src = inspect.getsource(E)
    for bad in ("frames_for", "load_day", "snapshot(", "claim_key", "from push", "notify", "send("):
        assert bad not in src, bad


# ── the caution numbers ──────────────────────────────────────────────────────────────────────────────────────────
def test_caution_constants_equal_the_checked_in_fixture():
    fx = json.loads(FIXTURE.read_text())["numbers"]
    for key, rec in fx.items():
        const = getattr(C, rec["constant"])
        if key == "n":
            assert const == rec["value"]
        else:
            assert const == round(rec["value"], 1), key


def test_caution_constants_equal_results_json_on_the_host():
    if not RESULTS.exists():
        pytest.skip("eod-audits results.json is on the host only")
    res = json.loads(RESULTS.read_text())
    fx = json.loads(FIXTURE.read_text())["numbers"]
    for key, rec in fx.items():
        v = res
        for p in rec["path"].split("."):
            v = v[p]
        assert v == rec["value"], key
        assert getattr(C, rec["constant"]) == (v if key == "n" else round(v, 1)), key


# ── PURE: windows and ×─────────────────────────────────────────────────────────────────────────────────────────
def test_keep_window_is_two_sessions_the_allrules_rule():
    from catalysts.medical.reaction import next_market_day
    from chart_maps.gajjala import context as CX
    assert E.keep_window(S) == [B, S] == CX.history_window(next_market_day(S), C.EOD_KEEP_SESSIONS)
    assert E.keep_window(B) == [B0, B] and E.keep_window("junk") == []


def test_leaves_after_two_sessions_thanksgiving_counted_right():
    doc = {"entries": [ent("XYZ", BI, B0I)]}
    assert [e["symbol"] for e in E.entries_in_window(doc, B)] == ["XYZ"]
    assert [e["symbol"] for e in E.entries_in_window(doc, S)] == ["XYZ"]
    assert E.entries_in_window(doc, S2) == []                              # NEGATIVE: the third session


def test_entries_in_window_one_per_fold_newest_session_wins_stored_order():
    doc = {"entries": [ent("BRK-B", BI), ent("AAA", SI), ent("BRK.B", SI, pct=9.0), {"symbol": None}, "junk"]}
    out = E.entries_in_window(doc, S)
    assert [(e["symbol"], e["session"]) for e in out] == [("AAA", SI), ("BRK.B", SI)]


def test_blocked_is_this_session_and_the_previous_one_only():
    doc = {"dismissed": [{"symbol": "AAA", "session": SI}, {"symbol": "OLD", "session": B0I},
                         {"symbol": "PRV", "session": BI}]}
    assert E.blocked(doc, SI) == {"AAA", "PRV"}
    assert E.blocked(doc, S2I) == {"AAA"}                                  # the × of S blocks next(S) too
    assert E.blocked(doc, S3) == set()                                     # NEGATIVE: two sessions back


# ── PURE: post_read — the AEHL replica ───────────────────────────────────────────────────────────────────────────
def test_AEHL_half_day_close_is_13_00_from_day_c_and_the_last_read_17_00():
    p, why = E.post_read(scan_doc("AEHL", B, 12.90), read_doc("AEHL", aehl_bars()), B)
    assert why is None
    assert p["close"] == 12.90 and p["close_et"] == "13:00" and p["price"] == 14.1876 and p["last_et"] == "17:00"
    assert p["pct"] == 9.9814 == RN._pct(14.1876, 12.90)
    assert p["high_pct"] == RN._pct(15.94, 12.90)          # the 13:45 bar (`s` None!) is AFTER the half-day close


def test_NEGATIVE_the_16_00_bar_is_never_the_close_on_a_half_day():
    p, _ = E.post_read(scan_doc("AEHL", B, None, tape="rth"), read_doc("AEHL", aehl_bars()), B)
    assert p["close"] == 12.90 and p["close"] != 13.3 and p["pct"] == 9.9814
    assert p["close_et"] == "13:00"


def test_MUTATION_a_window_built_from_the_s_labels_turns_the_replica_red():
    """What an `s`-label window would read: `pre` = every `s` None bar (13:05–16:00 included), `post` = `s` "ah" only.
    The engine's answer must differ from it on the replica (close and the after-close high)."""
    bars = aehl_bars()
    sd = scan_doc("AEHL", B, None, tape="rth")
    s_close = RN.basis_of(sd, [b for b in bars if b.get("s") != C.BAR_AH])
    s_high = RN._pct(max(b["h"] for b in bars if b.get("s") == C.BAR_AH), s_close)
    p, _ = E.post_read(sd, read_doc("AEHL", bars), B)
    assert s_close == 13.3 and p["close"] != s_close and p["high_pct"] != s_high


def test_a_full_day_close_is_the_16_00_bar_when_the_tape_is_not_after_hours():
    bars = [bar(B0, "15:55", 2.0), bar(B0, "16:00", 2.1), bar(B0, "19:00", 2.5, s=C.BAR_AH),
            bar(B0, "20:00", 2.31, s=C.BAR_AH), bar(B0, "20:05", 9.0, s=C.BAR_AH)]
    p, _ = E.post_read(scan_doc("X", B0, None, tape="rth"), read_doc("X", bars, B0), B0)
    assert p["close"] == 2.1 and p["close_et"] == "16:00" and p["last_et"] == "20:00" and p["pct"] == 10.0


@pytest.mark.parametrize("sd,bars,why", [
    (scan_doc("X", B, None, tape="rth"), [bar(B, "17:00", 2.0, s=C.BAR_AH)], "no_close"),
    (scan_doc("X", B, 2.0), [bar(B, "13:00", 2.0)], "no_post"),
    (scan_doc("X", B, 2.0), [], "no_post"),
    (None, None, "no_close")])
def test_NEGATIVE_no_close_or_no_post_is_counted_not_read(sd, bars, why):
    assert E.post_read(sd, read_doc("X", bars) if bars is not None else None, B) == (None, why)


# ── PURE: top k ──────────────────────────────────────────────────────────────────────────────────────────────────
def posts_of(pcts):
    return {f"N{i:02d}": {"pct": p} for i, p in enumerate(pcts)}


def test_top_k_is_a_decimal_ceil():
    assert [E.top_k(n) for n in (0, 1, 9, 10, 11, 40, 41, 65)] == [0, 1, 1, 1, 2, 4, 5, 7]
    assert E.top_k(-3) == 0 and E.top_k("junk") == 0


def test_n_65_k_7_the_7th_seated_the_8th_under_top():
    pcts = [70 - i for i in range(65)]
    picked, sk = E.top_names(posts_of(pcts))
    assert sorted(picked) == [f"N{i:02d}" for i in range(7)] and picked["N06"] == {"rank": 7, "n": 65, "k": 7}
    assert "N07" not in picked and sk == {"not_up": 0, "under_top": 58}


def test_n_40_k_4_exactly_the_5th_not_seated():
    picked, sk = E.top_names(posts_of([50 - i for i in range(40)]))
    assert sorted(picked) == ["N00", "N01", "N02", "N03"] and "N04" not in picked and sk["under_top"] == 36


def test_n_0_nothing():
    assert E.top_names({}) == ({}, {"not_up": 0, "under_top": 0}) and E._cut({}) is None


def test_a_tie_at_the_line_goes_by_symbol():
    picked, _ = E.top_names({"BBB": {"pct": 5.0}, "AAA": {"pct": 5.0}, **{f"L{i}": {"pct": 1.0} for i in range(8)}})
    assert list(picked) == ["AAA"]


def test_NEGATIVE_a_top_k_name_at_zero_is_not_up():
    picked, sk = E.top_names(posts_of([0.0] + [-1.0] * 9))
    assert picked == {} and sk["not_up"] == 1 and sk["under_top"] == 9


# ── PURE: intact ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_intact_armed_and_building_are_seated_first_setup_in_GC_order():
    tds = {V.GG5.key: [tracker("AAA", "reversal_squeeze"), tracker("AAA", "horizontal_fade", kind="building"),
                       tracker("BBB", "intraday_vcp", kind="building")]}
    out, n_si = E.intact_names(tds)
    assert out == {"AAA": ["horizontal_fade", "reversal_squeeze"], "BBB": ["intraday_vcp"]} and n_si == 0


@pytest.mark.parametrize("state,kind", [("stopped", None), ("partial", None), ("graveyard", None), ("aplus", None),
                                        ("triggered", None), (GC.POTENTIAL_STATE, None)])
def test_NEGATIVE_a_dead_potential_is_not_intact(state, kind):
    assert E.intact_names({V.GG5.key: [tracker("AAA", "intraday_vcp", state=state, kind=kind)]}) == ({}, 0)


def test_NEGATIVE_a_setup_he_did_not_name_is_not_intact():
    assert E.intact_names({V.GG5.key: [tracker("AAA", "bull_flag"), tracker("BBB", "kiss_fly")]}) == ({}, 0)


def test_NEGATIVE_an_added_si_ssr_name_never_seats_as_intact():
    out, n_si = E.intact_names({V.GG5.key: [tracker("ADD", "intraday_vcp", si_ssr_add=True),
                                            tracker("OK", "intraday_vcp")]})
    assert out == {"OK": ["intraday_vcp"]} and n_si == 1


# ── the judge on the replica ────────────────────────────────────────────────────────────────────────────────────
def test_AEHL_replica_seated_as_7th_of_65_and_by_K10_at_the_17_01_pass():
    cands, stats = E.judge(S, stores=W())
    a = cands["AEHL"]
    assert a["kinds"] == ["demand", "top"] and (a["rank"], a["n"], a["k"]) == (7, 65, 7)
    assert a["pct"] == 9.9814 and a["src"] == "reads" and a["close"] == 12.90 and a["close_et"] == "13:00"
    assert a["k10"] == {"close_pos": 0.62, "ah_volume": 3_100_000, "ah_gain_pct": 9.98, "pass_et": "17:01"}
    assert stats["n"] == 65 and stats["k"] == 7 and stats["cut"] == 9.9814 and stats["demand_pass_et"] == "17:01"
    assert stats["n_demand"] == 2 and stats["n_top"] == 7 and stats["n_intact"] == 1
    sk = stats["skipped"]
    assert sk["under_top"] == 58 and sk["no_close"] == 1 and sk["no_post"] == 1 and sk["not_up"] == 0
    assert "Q06" not in cands                                              # NEGATIVE: the 8th, 9.5% → under_top
    assert cands["KTEN"]["src"] == "k10" and cands["KTEN"]["pct"] == 7.5 and cands["KTEN"]["close_et"] == "13:00"
    assert cands["KTEN"]["last_et"] == "17:01" and cands["KTEN"]["kinds"] == ["demand"]
    assert cands["VCPX"]["pct"] is None and cands["VCPX"]["kinds"] == ["intact"]
    assert cands["VCPX"]["setups"] == ["intraday_vcp"] and "JUNK" not in cands


def test_MUTATION_K10_read_from_the_newest_pass_loses_AEHL():
    """The tab's reader on the NEWEST pass (the 20:01 "closed" one, rows []) — what the engine must NOT do."""
    passes = [d for d in half_day_passes() if d["_id"] not in ST.POINTERS]
    newest = max(passes, key=lambda d: d["at"])
    assert GT.postmarket_rows(newest)[0] == []
    cands, _ = E.judge(S, stores=W())
    assert "demand" in cands["AEHL"]["kinds"]


def test_NEGATIVE_a_later_closed_pass_never_empties_the_demand_rows():
    st = W()
    p = E.last_ah_pass(st[V.GG5.key], BI)
    assert p["_id"] == f"{BI}|17:01" and [r["symbol"] for r in p["postmarket"]["rows"]] == ["AEHL", "KTEN"]
    q, proj = st[V.GG5.key].coll(ST.PASSES).finds[-1]
    assert proj == C.EOD_PASS_FIELDS and q["tape_session"] == C.EOD_PASS_TAPE and q["pointer"] == {"$exists": False}
    assert set(q["_id"]["$nin"]) == {ST.LATEST_ID, ST.LATEST_CRON_ID}


def test_no_after_hours_pass_on_file_is_an_empty_demand_group_not_a_fault():
    cands, stats = E.judge(S, stores=W(passes=[pass_doc(B, "17:44", "closed", [])]))
    assert stats["n_demand"] == 0 and stats["demand_pass_et"] is None and "KTEN" not in cands
    assert cands["AEHL"]["kinds"] == ["top"]


def test_NEGATIVE_kinds_on_without_top_seats_no_top_name(monkeypatch):
    monkeypatch.setattr(C, "EOD_KINDS_ON", ("demand", "intact"))
    cands, stats = E.judge(S, stores=W())
    assert set(cands) == {"AEHL", "KTEN", "VCPX"} and cands["AEHL"]["kinds"] == ["demand"]
    assert stats["n_top"] == 0 and stats["skipped"]["under_top"] == 0


def test_one_name_in_three_kinds_is_ONE_cand_kinds_in_EOD_KINDS_order():
    r = replica()
    r["trackers"].append(tracker("AEHL", "reversal_squeeze"))
    cands, _ = E.judge(S, stores=world(**r))
    assert cands["AEHL"]["kinds"] == ["demand", "top", "intact"] and cands["AEHL"]["setups"] == ["reversal_squeeze"]
    assert sum(1 for k in cands if k == "AEHL") == 1


# ── select ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_select_orders_by_pct_none_last_and_caps_with_full():
    cands = {f"C{i:02d}": {"symbol": f"C{i:02d}", "pct": float(i)} for i in range(19)}
    cands["NONE"] = {"symbol": "NONE", "pct": None}
    seated, sk = E.select(cands, manual_k=set(), bk=set(), blocked_k=set(), cap=C.EOD_MAX_SEATS)
    assert len(seated) == 18 and [c["symbol"] for c in seated][:2] == ["C18", "C17"]
    assert "C00" not in [c["symbol"] for c in seated] and "C01" in [c["symbol"] for c in seated]
    assert sk["full"] == 2                                                 # C00 + NONE (last)


def test_cap_19_is_18_by_pct_and_one_full():
    cands = {f"C{i:02d}": {"symbol": f"C{i:02d}", "pct": float(i + 1)} for i in range(19)}
    seated, sk = E.select(cands, manual_k=set(), bk=set(), blocked_k=set(), cap=C.EOD_MAX_SEATS)
    assert len(seated) == 18 and sk["full"] == 1 and "C00" not in {c["symbol"] for c in seated}


def test_NEGATIVE_his_broker_and_x_names_never_seat():
    cands = {k: {"symbol": k, "pct": 5.0} for k in ("HIS", "NOFI", "XED", "OK")}
    seated, sk = E.select(cands, manual_k={"HIS"}, bk={"NOFI"}, blocked_k={"XED"}, cap=18)
    assert [c["symbol"] for c in seated] == ["OK"]
    assert (sk["yours"], sk["not_eligible"], sk["dismissed"]) == (1, 1, 1)


# ── step ─────────────────────────────────────────────────────────────────────────────────────────────────────────
SEATED = ["Q00", "Q01", "Q02", "Q03", "Q04", "Q05", "AEHL", "KTEN", "VCPX"]


def test_the_first_minute_judges_B_seats_the_union_and_writes_once():
    db, st = edb(), W()
    res = step(db, st)
    assert res["judged"] == BI and res["seated"] == SEATED and res["reason"] is None and res["changed"] is True
    assert res["symbols"] == SEATED and res["n"] == 9
    d = eod_doc(db)
    assert d["rev"] == 1 and d["by"] == A.BY_LOOP and [e["symbol"] for e in d["entries"]] == SEATED
    a = next(e for e in d["entries"] if e["symbol"] == "AEHL")
    assert a["session"] == SI and a["base_date"] == BI and a["seated_at"] == NOW and a["seated_et"] == "04:01"
    j = d["judged"][BI]
    assert (j["n"], j["k"], j["cut"], j["demand_pass_et"], j["n_seated"]) == (65, 7, 9.9814, "17:01", 9)
    assert j["skipped"]["under_top"] == 58 and set(j["skipped"]) == set(C.EOD_SKIP_KEYS)
    assert d["removed"] == [] and d["dismissed"] == []


def test_judged_once_the_second_minute_reads_no_board():
    db, st = edb(), W()
    step(db, st)
    reads = tuple(finds(st, n) for n in (ST.SCAN, ST.READS, ST.PASSES, ST.POTENTIALS))
    assert reads == (1, 1, 1, 1)                                           # exactly one of each on the judge
    rev = eod_doc(db)["rev"]
    res = step(db, st, NOW + timedelta(minutes=1))
    assert res["judged"] is None and res["changed"] is False and res["symbols"] == SEATED
    assert tuple(finds(st, n) for n in (ST.SCAN, ST.READS, ST.PASSES, ST.POTENTIALS)) == reads
    assert eod_doc(db)["rev"] == rev                                       # nothing changed → no write


def test_a_naive_mongo_stamp_compares_equal_no_rewrite():
    db, st = edb(), W()
    step(db, st)
    d = eod_doc(db)
    for e in d["entries"]:
        e["seated_at"] = e["seated_at"].replace(tzinfo=None)
    d["judged"][BI]["at"] = d["judged"][BI]["at"].replace(tzinfo=None)
    assert step(db, st, NOW + timedelta(minutes=2))["changed"] is False and eod_doc(db)["rev"] == 1


def test_NEGATIVE_his_name_never_seats():
    db = edb(manual=["AEHL"])
    res = step(db, W())
    assert "AEHL" not in res["seated"] and eod_doc(db)["judged"][BI]["skipped"]["yours"] == 1


def test_NEGATIVE_his_name_added_later_is_not_served():
    db, st = edb(manual=[]), W()
    step(db, st)
    res = step(db, st, NOW + timedelta(minutes=1), manual=["aehl"])
    assert "AEHL" not in res["symbols"] and "AEHL" in [e["symbol"] for e in eod_doc(db)["entries"]]


def test_NEGATIVE_a_broker_name_never_seats_and_a_seated_one_leaves_next_minute():
    db = edb()
    res = step(db, W(flagged=["KTEN"]))
    assert "KTEN" not in res["seated"] and eod_doc(db)["judged"][BI]["skipped"]["not_eligible"] == 1
    res = step(db, W(flagged=["KTEN", "AEHL"]), NOW + timedelta(minutes=1))
    assert res["removed"] == ["AEHL"] and "AEHL" not in res["symbols"]
    r = eod_doc(db)["removed"][-1]
    assert (r["symbol"], r["reason"], r["text"], r["session"]) == ("AEHL", "not_eligible", GT.BROKER_FLAG_TEXT, SI)


def test_NEGATIVE_a_broker_fault_removes_nothing_and_writes_nothing():
    db = edb()
    step(db, W())
    before = json.dumps(eod_doc(db), default=str, sort_keys=True)
    res = step(db, W(fail=("broker",)), NOW + timedelta(minutes=1))
    assert res["reason"] == "broker_unreadable" and res["removed"] == [] and "AEHL" in res["symbols"]
    assert json.dumps(eod_doc(db), default=str, sort_keys=True) == before


def test_x_blocks_this_session_and_the_next_judge_two_back_does_not():
    db = edb(eod={"rev": 3, "dismissed": [{"symbol": "AEHL", "session": BI, "at": NOW, "via": "eod"},
                                          {"symbol": "KTEN", "session": B0I, "at": NOW, "via": "eod"}]})
    res = step(db, W())
    assert "AEHL" not in res["seated"] and "KTEN" in res["seated"]        # (AEHL, B) blocks S; (KTEN, B0) does not
    assert eod_doc(db)["judged"][BI]["skipped"]["dismissed"] == 1
    assert [r["symbol"] for r in eod_doc(db)["dismissed"]] == ["AEHL"]    # the B0 pair is pruned


def test_dismiss_removes_every_entry_records_the_pair_and_blocks():
    db = edb(eod={"rev": 2, "entries": [ent("AEHL", BI, B0I), ent("AEHL", SI), ent("KTEN", SI)],
                  "judged": judged_doc(BI)})
    now = z(et(S, 10, 0))
    out = E.dismiss("aehl", by="owner@example.com", db=db, now=now)
    assert out["state"] == A.STATES_DISMISS[0] and out["symbol"] == "AEHL" and set(out) == {"state", "symbols",
                                                                                             "symbol", "text"}
    d = eod_doc(db)
    assert [e["symbol"] for e in d["entries"]] == ["KTEN"] and d["by"] == "owner@example.com"
    assert d["dismissed"][-1]["symbol"] == "AEHL" and d["dismissed"][-1]["session"] == SI
    assert d["dismissed"][-1]["via"] == "eod" and d["removed"][-1]["reason"] == "dismissed"
    assert E.blocked(d, SI) == {"AEHL"} and E.blocked(d, S2I) == {"AEHL"} and E.blocked(d, S3) == set()
    rev = d["rev"]
    again = E.dismiss("AEHL", by="o", db=db, now=now)
    assert again["state"] == A.STATES_DISMISS[1] and eod_doc(db)["rev"] == rev   # already blocked → no write


def test_NEGATIVE_a_non_ticker_dismiss_is_absent_without_a_read():
    db = edb()
    out = E.dismiss("<script>", by="o", db=db)
    assert out["state"] == A.STATES_DISMISS[1] and eod_reads(db) == [] and eod_doc(db) is None


def test_dismissed_name_is_not_seated_by_the_next_session_judge():
    db = edb(eod={"rev": 1, "entries": [ent("AEHL", SI, BI)], "judged": judged_doc(BI)})
    E.dismiss("AEHL", by="o", db=db, now=z(et(S, 10, 0)))
    r = replica(S)                                                         # S judged for S2: AEHL qualifies again
    res = step(db, world(**r), z(et(S2, 4, 1)), session=S2)
    assert res["judged"] == SI and "AEHL" not in res["seated"] and "KTEN" in res["seated"]


def test_leaves_after_two_sessions_aged_and_a_requalifying_session_restarts():
    db = edb(eod={"rev": 1, "entries": [ent("OLD", BI, B0I), ent("AEHL", BI, B0I)], "judged": {}})
    res = step(db, W())                                                    # S: B judged, AEHL qualifies again
    d = eod_doc(db)
    assert [e["symbol"] for e in d["entries"] if e["symbol"] == "AEHL"] == ["AEHL"]
    assert next(e for e in d["entries"] if e["symbol"] == "AEHL")["session"] == SI       # restarted
    assert "OLD" in res["symbols"]                                         # 11-27 seat: its 2nd session
    res2 = step(db, W(), z(et(S2, 4, 1)), session=S2)                      # the S judge of S2 (empty board → none)
    d2 = eod_doc(db)
    assert "OLD" not in res2["symbols"] and "AEHL" in res2["symbols"]
    aged = [r for r in d2["removed"] if r["reason"] == "aged"]
    assert [r["symbol"] for r in aged] == ["OLD"] and aged[0]["session"] == S2I
    res3 = step(db, W(), z(et(S3, 4, 1)), session=S3)
    assert "AEHL" not in res3["symbols"]                                   # NEGATIVE: a third session never


def test_judged_and_removed_prune_to_the_window():
    db = edb(eod={"rev": 1, "judged": judged_doc(B0I, BI), "entries": [],
                  "removed": [{"symbol": "Z", "session": B0I, "at": NOW, "reason": "aged", "text": None}]})
    step(db, W())
    d = eod_doc(db)
    assert set(d["judged"]) == {BI} and d["removed"] == []


# ── read faults: nothing written, judged again next minute ──────────────────────────────────────────────────────
@pytest.mark.parametrize("fail,reason", [(("scan",), "boards_unreadable"), (("reads",), "boards_unreadable"),
                                         (("passes",), "boards_unreadable"), (("trackers",), "boards_unreadable"),
                                         (("broker",), "broker_unreadable")])
def test_NEGATIVE_a_board_fault_writes_nothing_and_judges_again_next_minute(fail, reason):
    db = edb()
    res = step(db, W(fail=fail))
    assert res["reason"] == reason and res["judged"] is None and res["changed"] is False
    assert eod_doc(db) is None and db[C.COLL_LIST].updates == []
    res2 = step(db, W(), NOW + timedelta(minutes=1))
    assert res2["judged"] == BI and res2["seated"] == SEATED


def test_NEGATIVE_an_owner_list_raise_writes_nothing():
    db = edb(fail=True)
    res = step(db, W(), manual=["OMH"])
    assert res["reason"] == "list_unreadable" and res["symbols"] == []
    db[C.COLL_LIST].fail = False
    assert eod_doc(db) is None and step(db, W(), NOW + timedelta(minutes=1))["judged"] == BI


def test_NEGATIVE_a_none_doc_or_unknown_his_list_writes_nothing(monkeypatch):
    db = edb()
    assert E.step(NOW, S, db=db, manual=None, stores=W())["reason"] == "list_unreadable"   # his list unknown
    monkeypatch.setattr(E, "read_doc", lambda cs: None)
    assert step(db, W())["reason"] == "list_unreadable" and eod_doc(db) is None


def test_NEGATIVE_tracker_none_is_unreadable(monkeypatch):
    db = edb()
    monkeypatch.setattr(A, "_tracker_docs", lambda *a, **k: None)
    assert step(db, W())["reason"] == "boards_unreadable" and eod_doc(db) is None


def test_NEGATIVE_a_lost_compare_and_set_writes_nothing_and_judges_again(monkeypatch):
    db = edb()
    tries = []
    monkeypatch.setattr(A, "_cas", lambda *a, **k: tries.append(1) or False)
    res = step(db, W())
    from chart_maps.gajjala_watch.store import _CAS_TRIES
    assert res["reason"] == "write_failed" and len(tries) == _CAS_TRIES and eod_doc(db) is None
    monkeypatch.undo()
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    assert step(db, W(), NOW + timedelta(minutes=1))["judged"] == BI


def test_NEGATIVE_a_raising_write_is_write_failed():
    db = edb()

    def boom(*a, **k):
        raise RuntimeError("write down")
    db[C.COLL_LIST].update_one = boom
    res = step(db, W())
    assert res["reason"] == "write_failed" and eod_doc(db) is None


def test_a_concurrent_write_is_re_read_and_merged():
    db, st = edb(), W()
    real = A._cas
    calls = []

    def racing(coll, doc, fields, doc_id=C.AUTO_DOC_ID):
        if not calls:
            calls.append(1)
            coll.docs[C.EOD_DOC_ID] = {"_id": C.EOD_DOC_ID, "rev": 7, "entries": [],
                                       "dismissed": [{"symbol": "KTEN", "session": SI, "at": NOW, "via": "eod"}]}
            return False
        return real(coll, doc, fields, doc_id=doc_id)
    A._cas, saved = racing, A._cas
    try:
        res = step(db, st)
    finally:
        A._cas = saved
    d = eod_doc(db)
    assert res["reason"] is None and d["rev"] == 8 and "KTEN" not in [e["symbol"] for e in d["entries"]]
    assert d["dismissed"][0]["symbol"] == "KTEN"                           # the other writer's × survives


# ── C7: FULL reads ───────────────────────────────────────────────────────────────────────────────────────────────
def test_C7_a_broker_removal_keeps_the_earlier_aged_and_dismissed_records():
    aged = {"symbol": "OLD", "session": SI, "at": NOW, "reason": "aged", "text": None}
    x = {"symbol": "XED", "session": SI, "at": NOW, "via": "eod"}
    db = edb(eod={"rev": 4, "entries": [ent("NOFI", SI), ent("KEEP", SI)], "removed": [aged], "dismissed": [x],
                  "judged": judged_doc(BI)})
    res = step(db, W(flagged=["NOFI"]))
    d = eod_doc(db)
    assert res["removed"] == ["NOFI"] and [e["symbol"] for e in d["entries"]] == ["KEEP"]
    assert [(r["symbol"], r["reason"]) for r in d["removed"]] == [("OLD", "aged"), ("NOFI", "not_eligible")]
    assert [r["symbol"] for r in d["dismissed"]] == ["XED"]
    eod_projs = [p for q, p in zip(db[C.COLL_LIST].reads, db[C.COLL_LIST].projections)
                 if q == {"_id": C.EOD_DOC_ID}]
    assert eod_projs and all(p is None for p in eod_projs)                 # every read is FULL


def test_C7_MUTATION_a_light_read_turns_the_history_test_red(monkeypatch):
    def light(cs):
        return cs["list"].find_one({"_id": C.EOD_DOC_ID}, {"removed": 0, "dismissed": 0}) or {}
    monkeypatch.setattr(E, "read_doc", light)
    aged = {"symbol": "OLD", "session": SI, "at": NOW, "reason": "aged", "text": None}
    db = edb(eod={"rev": 4, "entries": [ent("NOFI", SI)], "removed": [aged],
                  "dismissed": [{"symbol": "XED", "session": SI, "at": NOW, "via": "eod"}], "judged": judged_doc(BI)})
    step(db, W(flagged=["NOFI"]))
    d = eod_doc(db)
    assert [r["symbol"] for r in d["removed"]] == ["NOFI"] and d["dismissed"] == []   # the history is lost


# ── dry / off ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_dry_returns_writes_and_writes_nothing():
    db = edb()
    res = step(db, W(), dry=True)
    assert [e["symbol"] for e in res["writes"]["entries"]] == SEATED and BI in res["writes"]["judged"]
    assert eod_doc(db) is None and db[C.COLL_LIST].updates == []


@pytest.mark.parametrize("how", ["const", "env"])
def test_NEGATIVE_off_reads_nothing_at_all(monkeypatch, how):
    if how == "const":
        monkeypatch.setattr(C, "EOD_ON", False)
    else:
        monkeypatch.setenv(C.ENV_ENABLED, "0")
    db, st = edb(), W()
    res = step(db, st, manual=[])
    assert res == {"symbols": [], "n": 0, "judged": None, "seated": [], "removed": [], "reason": "off",
                   "changed": False}
    assert eod_reads(db) == [] and all(finds(st, n) == 0 for n in (ST.SCAN, ST.READS, ST.PASSES,
                                                                              ST.POTENTIALS))
    assert E.current_symbols(CO.colls(db), S) == [] and E.read(CO.colls(db), [], S) == ("off", [])


def test_current_symbols_and_read_drop_taken_and_say_unreadable():
    db = edb()
    step(db, W())
    cs = CO.colls(db)
    assert E.current_symbols(cs, S) == SEATED
    state, es = E.read(cs, ["aehl", "Q00"], S)
    assert state == "ok" and [e["symbol"] for e in es] == SEATED[1:6] + SEATED[7:]
    db[C.COLL_LIST].fail = True
    assert E.read(cs, [], S) == ("unreadable", []) and E.current_symbols(cs, S) == []


# ── served words ─────────────────────────────────────────────────────────────────────────────────────────────────
def _aehl_entry():
    db = edb()
    step(db, W())
    return next(e for e in eod_doc(db)["entries"] if e["symbol"] == "AEHL")


def test_row_block_is_the_auto_shape_with_the_floored_reason_chip():
    e = _aehl_entry()
    r = E.row_block(e, NOW, S)
    assert r["tag"] == C.AUTO_TAG and r["sources"] == [] and r["source_words"] == [] and r["why"] == C.EOD_WHY
    assert r["text"] == C.EOD_ROW_TEXT.format(tag=C.AUTO_TAG)
    assert r["reason_text"] == "🌆 +9.9% after the close · EOD demand · top 10%"
    assert r["volume_text"] is None and r["volume_source"] is None and r["leaving_text"] is None
    assert r["added_et"] == "04:01" and r["added_text"] == "seated 11-30 04:01 ET · session 1 of 2"
    assert E.row_block(e, NOW, S2)["added_text"] == "seated 11-30 04:01 ET · session 2 of 2"
    assert r["remove_title"] == C.EOD_REMOVE_TITLE.format(sym="AEHL")
    t = r["title"]
    assert t.startswith("Fri 11-27, after the 13:00 ET close 12.90: last read 14.19 at 17:00 ET = +9.9%")
    assert "🌙 K10 at the 17:01 ET pass — close in the top 38% of the day's range, after-hours volume 3.1M" in t
    assert "#7 of 65 Gajjala scanner names" in t and "(top 10% = 7)" in t
    assert t.endswith("Seated for Mon 11-30, kept 2 sessions. UNMEASURED.")
    json.dumps(r, allow_nan=False)


def test_the_percent_is_floored_never_rounded_across():
    e = ent("X", pct=9.96, kinds=("top",))
    assert E.row_block(e, NOW, S)["reason_text"].startswith("🌆 +9.9% after the close")
    assert "+10.0%" not in E.row_block(e, NOW, S)["reason_text"]


def test_an_intact_only_entry_without_reads_says_no_pct_and_the_first_setup():
    e = ent("I", pct=None, kinds=("intact",), setups=["reversal_squeeze", "horizontal_fade"], price=None, close=None,
            src=None)
    r = E.row_block(e, NOW, S)
    assert r["reason_text"] == "🌆 ➖ Horizontal Fade intact"
    assert r["title"].startswith("Fri 11-27: no after-hours read; ➖ Horizontal Fade, 🎾 Reversal Squeeze still a")


def test_NEGATIVE_NaN_is_never_served():
    e = ent("N", pct=math.nan, price=math.inf, close=math.nan, rank=math.nan, kinds=("demand", "top", "intact"),
            setups=["intraday_vcp"], k10={"close_pos": math.nan, "ah_volume": math.nan, "ah_gain_pct": math.nan,
                                          "pass_et": None})
    r = E.row_block(e, NOW, S)
    w = E.when_block(e, S)
    json.dumps(r, allow_nan=False)
    json.dumps(w, allow_nan=False)
    assert "nan" not in json.dumps(r).lower() and "inf" not in r["title"]


def test_when_block_carries_the_chip_and_the_seat_clock():
    e = _aehl_entry()
    w = E.when_block(e, S)
    assert w == {"bucket": None, "verb": None, "at_et": "04:01", "date": SI,
                 "text": E.row_block(e, NOW, S)["reason_text"], "title": E.row_block(e, NOW, S)["title"]}
    assert E.when_block(None, S) is None and E.when_block({"symbol": "X"}, S) is None


def test_board_block():
    assert E.board_block("ok", 9) == {"state": "ok", "n": 9, "keep_sessions": 2, "text": None}
    assert E.board_block("unreadable", 9) == {"state": "unreadable", "n": 0, "keep_sessions": 2,
                                              "text": C.EOD_UNREADABLE_TEXT}
    assert E.board_block("junk", "x")["state"] == "unreadable"


# ── the ⓘ line ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_rules_line_carries_every_constant_and_no_forbidden_word():
    line = E.rules_line()
    for want in (f"top {GC.K10_CLOSE_TOP_FRAC * 100:.0f}% of the day's range", f"{GC.K10_AH_MIN_VOLUME:,}",
                 f"+{GC.K10_AH_MIN_GAIN_PCT:g}%", f"top {C.EOD_TOP_PCT:g}%", "🌀 Intraday VCP", "➖ Horizontal Fade",
                 "🎾 Reversal Squeeze", f"for {C.EOD_KEEP_SESSIONS} sessions", f"up to {C.EOD_MAX_SEATS} a session",
                 f"beside the 🤖 {C.AUTO_MAX_SYMBOLS}", f"${GC.SCAN_MIN_PRICE:.2f}–${GC.SCAN_MAX_PRICE:g}", "CS/ADRC",
                 f"({C.EOD_CAUTION_N} of", f"+{C.EOD_CAUTION_LINE_PCT:g}%", f"{C.EOD_CAUTION_OPEN_LOW:+.1f}%",
                 f"{C.EOD_CAUTION_OPEN_LOW_PLACEBO:+.1f}%", f"{C.EOD_CAUTION_RETAKE:.1f}%",
                 f"{C.EOD_CAUTION_RETAKE_PLACEBO:.1f}%", "UNMEASURED", "never rings"):
        assert want in line, want
    low = line.lower()
    assert "buy" not in low and "bounce" not in low and "@" not in line


def test_rules_line_reads_the_constants_at_call_time(monkeypatch):
    monkeypatch.setattr(C, "EOD_TOP_PCT", 15.0)
    monkeypatch.setattr(C, "EOD_KINDS_ON", ("top", "intact"))
    line = E.rules_line()
    assert "top 15%" in line and "EOD demand" not in line and line.count("(a)") == 1 and "(c)" not in line
    monkeypatch.setattr(C, "EOD_ON", False)
    assert E.rules_line() == ""


def test_the_rules_panel_carries_the_clause_after_runseat_and_survives_a_broken_module(monkeypatch):
    from supply_demand import rules_info as RI
    line = E.rules_line()
    note = RI._gajjala_section()["note"]
    assert line in note
    from chart_maps.gajjala_watch import runseat as RS
    rs = RS.rules_line()
    if rs:
        assert note.index(rs) < note.index(line)
    monkeypatch.setattr(E, "rules_line", lambda: 1 / 0)
    assert RI._gg_watch_eod_clause() == "" and line not in RI._gajjala_section()["note"]


# ── the probe ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_probe_is_the_engine():
    from scripts import eodwatch_probe as P
    out = P.run(B, stores=W())
    cands, stats = E.judge(S, stores=W())
    seated, _ = E.select(cands, manual_k=set(), bk=frozenset(), blocked_k=set(), cap=C.EOD_MAX_SEATS)
    assert [r["symbol"] for r in out["seated"]] == [c["symbol"] for c in seated] == SEATED
    assert (out["base"], out["seat"], out["n"], out["k"], out["cut"]) == (BI, SI, 65, 7, 9.9814)
    assert out["groups"]["demand"] == ["AEHL", "KTEN"] and out["groups"]["intact"] == ["VCPX"]
    assert set(out["wall"]) >= {"read_day", "last_ah_pass", "_tracker_docs", "judge"}
    assert RN.read_day.__name__ == "read_day" and E.last_ah_pass.__name__ == "last_ah_pass"   # restored
    src = inspect.getsource(P)
    assert "eodwatch as EW" in src and "EW.judge" in src and "EW.select" in src
    for own in ("def post_read", "def top_k", "def top_names", "def candidates", "def select", "def intact_names",
                ".update_one", ".insert_one", ".replace_one", "EW.step"):
        assert own not in src, own


def test_NEGATIVE_the_probe_refuses_a_closed_day():
    from scripts import eodwatch_probe as P
    with pytest.raises(ValueError):
        P.run(date(2026, 11, 26), stores=W())


# ── HIS CALL #12 (refix, 2026-11-30) — the ⓘ words stay the spec's verbatim text until he rewords them ────────────────
def _typed_digit_runs(line: str) -> list:
    """The digit runs left in the ⓘ line once every constant-rendered value is blanked."""
    types = "/".join(sorted(GC.SCAN_INSTRUMENT_TYPES or (), reverse=True))
    rendered = (f"{GC.K10_CLOSE_TOP_FRAC * 100:.0f}%", f"{GC.K10_AH_MIN_VOLUME:,}", f"+{GC.K10_AH_MIN_GAIN_PCT:g}%",
                f"{C.EOD_TOP_PCT:g}%", f"${GC.SCAN_MIN_PRICE:.2f}–${GC.SCAN_MAX_PRICE:g}", types,
                f"for {C.EOD_KEEP_SESSIONS} sessions", f"up to {C.EOD_MAX_SEATS} a", f"🤖 {C.AUTO_MAX_SYMBOLS};",
                f"({C.EOD_CAUTION_N} of", f"+{C.EOD_CAUTION_LINE_PCT:g}%", f"{C.EOD_CAUTION_OPEN_LOW:+.1f}%",
                f"{C.EOD_CAUTION_OPEN_LOW_PLACEBO:+.1f}%", f"{C.EOD_CAUTION_RETAKE:.1f}%",
                f"{C.EOD_CAUTION_RETAKE_PLACEBO:.1f}%")
    for r in rendered:
        assert r in line, r
        line = line.replace(r, " ")
    return re.findall(r"\d+(?:-\d+)?", line)


def test_rules_line_typed_digits_are_exactly_the_his_call_12_words():
    line = E.rules_line()
    assert "(under $2 too)" in line and "the 11-17 study" in line and "your K10 🌙" in line
    assert _typed_digit_runs(line) == ["10", "2", "11-17"]


def test_rules_line_a_new_typed_digit_is_caught(monkeypatch):
    real = E.rules_line()
    monkeypatch.setattr(E, "rules_line", lambda: real.replace("never rings", "never rings for 30 minutes"))
    assert _typed_digit_runs(E.rules_line()) == ["10", "2", "30", "11-17"]


def test_the_price_band_is_the_scanners_listing_band_not_a_close_filter():
    """The $lo–$hi words describe the scanner's listing; a listed name whose close sits under GC.SCAN_MIN_PRICE (BGL
    0.0879, PBK 0.0963 in the probe) still ranks in the top group — no price filter at the close."""
    under = GC.SCAN_MIN_PRICE * 0.5
    posts = {"BGL": {"pct": 40.0, "price": under, "close": under}, "AAA": {"pct": 5.0, "price": 5.0, "close": 4.0}}
    picked, skipped = E.top_names(posts)
    assert "BGL" in picked and picked["BGL"]["rank"] == 1
    assert skipped["not_up"] == 0


def test_a_close_under_the_band_is_still_not_seated_when_not_up():
    under = GC.SCAN_MIN_PRICE * 0.5
    posts = {"BGL": {"pct": C.EOD_MIN_PCT, "price": under, "close": under}}
    picked, skipped = E.top_names(posts)
    assert picked == {} and skipped["not_up"] == 1
