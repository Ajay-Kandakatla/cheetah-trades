"""↓ 🥇 Luk shorts — the pass step, the two stores, the shadow-only gate (spec luk-shorts 2026-12-22 §3.5, package D).

Ajay 2026-12-22: "Build the short section, display only? [yes]" · "Allow ETFs on the short side, like SOXS, GLD and
SLV? [yes]". A short must never ring: short reads live in `luk_short_reads`, short records in `luk_short_alerts`, and
short_gate.py has no sender. The proof is the negative with LUK_PUSH_MODE patched to "live" — do not weaken it.
NEGATIVES throughout.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import store as GS
from chart_maps.luk import alerts as AL
from chart_maps.luk import bars as BA
from chart_maps.luk import constants as LC
from chart_maps.luk import daily as DA
from chart_maps.luk import ledger as LG
from chart_maps.luk import market_state as MS
from chart_maps.luk import run as LR
from chart_maps.luk import short_gate as SG
from chart_maps.luk import shorts as SH
from chart_maps.luk import store as ST
from chart_maps.luk.variant import LUK
from tests import test_luk_run as TR
from tests.test_gajjala_store import FakeColl
from tests.test_luk_run import _shadow_by_default  # noqa: F401 — the autouse shadow fixture

DAY, PRIOR = TR.DAY, TR.PRIOR
S = date.fromisoformat(DAY)
NOW = TR.at("09:36", 7)
RUN_PY = Path(LR.__file__)
GATE_PY = Path(SG.__file__)
REAL_BLOCK = MS.block


def fake_luk(**over) -> ST.LukStore:
    colls = {n: FakeColl() for n in ST.LOGICAL}
    colls[ST.SCREENS_KEY] = FakeColl()
    colls[ST.SHORT_READS_KEY] = FakeColl()
    colls[ST.SHORT_ALERTS_KEY] = FakeColl()
    colls.update(over)
    return ST.LukStore(colls=colls)


def mk_store():
    colls = TR.mk_colls()
    colls[ST.SHORT_READS_KEY] = FakeColl()
    colls[ST.SHORT_ALERTS_KEY] = FakeColl()
    return ST.LukStore(colls=colls), colls


class _Raising:
    def __getattr__(self, attr):
        def boom(*a, **k):
            raise RuntimeError("mongo down")
        return boom


# ── the store ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_short_collections_are_their_own_luk_names():
    assert (ST.SHORT_READS, ST.SHORT_ALERTS) == ("luk_short_reads", "luk_short_alerts")
    assert ST.SHORT_READS in ST.PHYSICAL and ST.SHORT_ALERTS in ST.PHYSICAL
    assert ST.SHORT_READS not in ST.LOGICAL.values() and ST.SHORT_ALERTS not in ST.LOGICAL.values()
    assert ST.READS != ST.SHORT_READS and ST.ALERTS != ST.SHORT_ALERTS        # NEGATIVE: never the long ones
    assert ST.TTL_DAYS[ST.SHORT_READS] == ST.TTL_DAYS[ST.READS]
    assert ST.SHORT_ALERTS not in ST.TTL_DAYS                                  # kept, like luk_alerts


def test_P5_a_store_with_no_short_handle_answers_empty_and_never_raises():
    st = ST.LukStore()                                                         # hermetic: no Mongo
    assert st.short_reads_coll() is None and st.short_alerts_coll() is None
    assert st.short_reads(S) == []
    assert st.short_alert_rows([S]) is None
    assert st.claim_short_alert("SHADOW:LUK:x", {"state": "shadow"}) is None
    st.upsert_short_read(S, "AAA", {"setups": {}}, now=NOW)                     # a no-op, never a raise
    explicit_none = ST.LukStore(colls={ST.SHORT_READS_KEY: None, ST.SHORT_ALERTS_KEY: None})
    assert explicit_none.short_reads(S) == [] and explicit_none.short_alert_rows([S]) is None


def test_short_reads_roundtrip_one_doc_per_session_and_symbol():
    st = fake_luk()
    st.upsert_short_read(S, "aaa", {"setups": {"pullback_short": {"state": "forming"}}, "side": "short"}, now=NOW)
    st.upsert_short_read(S, "AAA", {"setups": {"pullback_short": {"state": "aplus"}}, "side": "short"}, now=NOW)
    docs = st.short_reads(S)
    assert len(docs) == 1 and docs[0]["_id"] == f"{DAY}|AAA" and docs[0]["symbol"] == "AAA"
    assert docs[0]["setups"]["pullback_short"]["state"] == "aplus"            # whole-doc replace
    assert st.short_reads(date(2026, 11, 4)) == []
    assert st.coll(GS.READS).docs == {}                                        # NEGATIVE: luk_reads untouched


def test_NEGATIVE_short_reads_on_a_raising_handle_is_empty():
    st = fake_luk(**{ST.SHORT_READS_KEY: _Raising()})
    assert st.short_reads(S) == []
    st.upsert_short_read(S, "AAA", {}, now=NOW)                                # soft-fails


def test_short_alert_rows_are_the_shadow_records_of_the_sessions():
    coll = FakeColl([{"_id": "a", "date": DAY, "state": "shadow"}, {"_id": "b", "date": DAY, "state": "late"},
                     {"_id": "c", "date": PRIOR, "state": "shadow"}, {"_id": "d", "date": "2026-10-01",
                                                                       "state": "shadow"}])
    st = fake_luk(**{ST.SHORT_ALERTS_KEY: coll})
    assert sorted(d["_id"] for d in st.short_alert_rows([S, PRIOR])) == ["a", "c"]
    assert st.short_alert_rows([]) == []
    assert fake_luk(**{ST.SHORT_ALERTS_KEY: FakeColl(fail=True)}).short_alert_rows([S]) is None   # NEGATIVE: a fault


def test_C12_claim_short_alert_true_false_none():
    coll = FakeColl()
    st = fake_luk(**{ST.SHORT_ALERTS_KEY: coll})
    assert st.claim_short_alert("K", {"state": "shadow", "symbol": "AAA"}) is True
    assert coll.docs["K"]["symbol"] == "AAA" and coll.docs["K"]["_id"] == "K"
    assert st.claim_short_alert("K", {"state": "shadow", "symbol": "ZZZ"}) is False
    assert coll.docs["K"]["symbol"] == "AAA"                                   # NEGATIVE: never overwritten
    assert fake_luk(**{ST.SHORT_ALERTS_KEY: FakeColl(fail=True)}).claim_short_alert("K", {}) is None
    assert fake_luk(**{ST.SHORT_ALERTS_KEY: _Raising()}).claim_short_alert("K", {}) is None

    class Neither:
        def update_one(self, *a, **k):
            return SimpleNamespace(upserted_id=None, matched_count=0)
    assert fake_luk(**{ST.SHORT_ALERTS_KEY: Neither()}).claim_short_alert("K", {}) is None   # NEGATIVE: unknown


def test_ensure_indexes_and_the_dry_store_cover_both_short_collections(monkeypatch):
    seen: dict = {}

    def _coll(name):
        seen.setdefault(name, FakeColl())
        return seen[name]
    monkeypatch.setattr(GS, "_coll", _coll)
    ST.LukStore().ensure_indexes()
    assert {ST.SHORT_READS, ST.SHORT_ALERTS} <= set(seen)
    ttl = [kw.get("expireAfterSeconds") for spec, kw in seen[ST.SHORT_READS].indexes if spec == (("at", 1),)]
    assert ttl == [ST.TTL_DAYS[ST.SHORT_READS] * 86400]
    assert not [kw for spec, kw in seen[ST.SHORT_ALERTS].indexes if spec == (("at", 1),)]

    real = fake_luk()
    dry = ST.dry_store(real)
    dry.upsert_short_read(S, "AAA", {"setups": {}}, now=NOW)
    dry.claim_short_alert("K", {"state": "shadow"})
    assert {n for n, _op in dry.writes} == {ST.SHORT_READS, ST.SHORT_ALERTS}
    assert real.short_reads_coll().docs == {} and real.short_alerts_coll().docs == {}   # NEGATIVE: nothing landed


@pytest.mark.parametrize("name", ST.REFUSED)
def test_NEGATIVE_the_refused_gg_collections_still_refuse(name):
    with pytest.raises(RuntimeError, match="Luk never touches"):
        fake_luk().coll(name)


# ── the shadow gate ──────────────────────────────────────────────────────────────────────────────────────────────
def short_aplus(setup="pullback_short", bar="09:35", trigger=9.7, stop=10.0, state="aplus") -> dict:
    return {"setup": setup, "state": state, "frame": "5m", "entry_bar_t": f"{DAY} {bar}", "trigger": trigger,
            "stop": stop, "side": "short"}


def test_C12_the_gate_counts_shadow_only_when_the_record_landed():
    st = fake_luk()
    reads = {"AAA": {"pullback_short": short_aplus()}}
    c = SG.run_pass(reads, NOW, S, store=st, ctx={"AAA": {"price": 9.65}})
    assert set(c) == set(SG.COUNT_KEYS) and c["aplus"] == 1 and c["shadow"] == 1 and c["failed"] == 0
    (key, doc), = st.short_alerts_coll().docs.items()
    assert key == GA.shadow_key(S, "AAA", "pullback_short", LUK)
    assert doc["state"] == "shadow" and doc["side"] == "short" and doc["note"] == GA.SHADOW_NOTE
    assert doc["trigger"] == 9.7 and doc["stop"] == 10.0 and doc["price"] == 9.65 and doc["date"] == DAY
    assert "would_push" not in doc and "kind" not in doc                       # NEGATIVE: no payload, no push kind
    again = SG.run_pass(reads, NOW, S, store=st)
    assert again["claimed_before"] == 1 and again["shadow"] == 0               # a second pass over the same A+
    assert st.coll(GS.ALERTS).docs == {}                                       # NEGATIVE: luk_alerts gains nothing


@pytest.mark.parametrize("coll", [FakeColl(fail=True), _Raising()])
def test_NEGATIVE_C12_a_raising_collection_counts_failed_never_shadow(coll):
    st = fake_luk(**{ST.SHORT_ALERTS_KEY: coll})
    c = SG.run_pass({"AAA": {"pullback_short": short_aplus()}}, NOW, S, store=st)
    assert c["failed"] == 1 and c["shadow"] == 0


def test_NEGATIVE_the_gate_with_no_handle_counts_failed():
    c = SG.run_pass({"AAA": {"pullback_short": short_aplus()}}, NOW, S, store=ST.LukStore())
    assert c["failed"] == 1 and c["shadow"] == 0


def test_NEGATIVE_a_late_or_no_plan_or_dry_aplus_records_nothing():
    st = fake_luk()
    reads = {"OLD": {"pullback_short": short_aplus(bar="09:15")},
             "NOP": {"parabolic_short": short_aplus(setup="parabolic_short", trigger=10.0, stop=9.7)},   # stop under
             "EQ": {"pullback_short": short_aplus(trigger=10.0, stop=10.0)},
             "FRM": {"pullback_short": short_aplus(state="forming")},
             "LNG": {"opening_range_high": short_aplus(setup="opening_range_high")}}                    # a long key
    c = SG.run_pass(reads, NOW, S, store=st)
    assert c["aplus"] == 3 and c["late"] == 1 and c["no_risk"] == 2 and c["shadow"] == 0
    assert st.short_alerts_coll().docs == {}
    d = SG.run_pass({"AAA": {"pullback_short": short_aplus()}}, NOW, S, store=st, dry=True)
    assert d["dry"] == 1 and d["shadow"] == 0 and st.short_alerts_coll().docs == {}


SENDER_TOKENS = ("push", "hooks", "_default_send", "push_mode", "_record(", "claim_key")


def sender_tokens(text: str) -> list:
    return [t for t in SENDER_TOKENS if t in text]


def test_short_gate_holds_no_sender_token():
    assert sender_tokens(GATE_PY.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("planted", ["from push import hooks", "GA._default_send(o, p, LUK)", "VL.push_mode()",
                                     "GA._record(coll, k, d)", "from supply_demand.demand_alerts import claim_key"])
def test_NEGATIVE_the_sender_guard_catches_a_planted_token(planted):
    assert sender_tokens(GATE_PY.read_text(encoding="utf-8") + "\n" + planted)


# ── the pass ─────────────────────────────────────────────────────────────────────────────────────────────────────
PB_FACTS = {"tier": "lag", "below50_sessions": 3, "ema9": 10.0, "ema21": 10.4, "prev_ema9": 10.1, "ema50": 11.0,
            "ext_w9_adr": 1.0, "close": 10.0}
NO_FACTS = {"tier": "lead", "below50_sessions": 0, "ema9": 10.0, "ema21": 9.0, "prev_ema9": 9.9, "ema50": 9.0,
            "ext_w9_adr": 1.0, "close": 10.0}
PARA_FACTS = dict(NO_FACTS, ext_w9_adr=12.0)


class SF(TR.FakeF):
    def __init__(self, sym, t1, t5):
        super().__init__(t1, t5)
        self.sym = sym


def pass_steps(monkeypatch, *, facts: dict, long_read=None, short_read=None, breadth_real=False):
    """test_luk_run.fake_steps + a warm that serves `facts` by symbol (Pending otherwise; the real call shape),
    frames that know their symbol, and a short detector that answers `short_read(sym)`. -> the spies."""
    spies = TR.fake_steps(monkeypatch, t1=TR.at("09:35"), t5=TR.at("09:35"), read=long_read)
    spies["short_read"] = []
    spies["long_gate"] = []

    def warm(store, session, priority, *, now, cap_new, budget_sec, clock, cached, fetch):
        spies["warm"].append({"priority": list(priority), "cap_new": cap_new, "budget_sec": budget_sec,
                              "fetch": fetch})
        got = {s: dict(facts[s]) if s in facts else DA.pending() for s in priority}
        return {"facts": got, "doc_hits": len([s for s in priority if s in facts]), "computed": 0, "fetched": 0,
                "deferred": 0, "untrusted": 0, "no_frame": 0, "fetch_failed": 0, "no_prev_bar": 0,
                "no_frame_kept": 0, "no_frame_syms": []}

    def frames_for(names, session, now, *, load_day, budget_sec, stats):
        spies["frames_for"].append({"names": list(names), "budget_sec": budget_sec})
        stats.update(loaded=len(names), no_bars=0, failed=0, over_budget=0)
        return {s: SF(s, TR.at("09:35"), TR.at("09:35")) for s in names}

    def read_all(F, f, iso, *, prev_through_1m=None):
        spies["short_read"].append(F.sym)
        return dict((short_read or (lambda s: {}))(F.sym))

    real_gate = AL.run_pass

    def long_gate(reads, *a, **k):
        spies["long_gate"].append({s: dict(v) for s, v in reads.items()})
        return real_gate(reads, *a, **k)
    monkeypatch.setattr(DA, "warm", warm)
    monkeypatch.setattr(BA, "frames_for", frames_for)
    monkeypatch.setattr(SH, "read_all", read_all)
    monkeypatch.setattr(AL, "run_pass", long_gate)
    if breadth_real:
        monkeypatch.setattr(MS, "block", REAL_BLOCK)
    return spies


def deps_for(rows: dict, types: dict, **over) -> LR.Deps:
    return TR.fake_deps(snapshot=lambda: (dict(rows), {"http": 200, "wall_s": 0.1}), types=lambda: dict(types),
                        **over)


def row(px, chg=1.0) -> dict:
    return {"close": px, "change_pct": chg}


def forming(setup="pullback_short") -> dict:
    return {setup: {"setup": setup, "state": "forming", "frame": "5m", "trigger": 9.7, "stop": 10.0},
            "parabolic_short" if setup == "pullback_short" else "pullback_short": {"state": "none"}}


def aplus_short(sym) -> dict:
    return {"pullback_short": short_aplus(), "parabolic_short": {"state": "none"}}


def test_the_short_step_writes_its_own_two_collections_only(monkeypatch):
    rows = {"AAA": row(10.0), "BBB": row(20.0)}
    spies = pass_steps(monkeypatch, facts={"AAA": PB_FACTS, "BBB": NO_FACTS}, long_read=TR._aplus(),
                       short_read=aplus_short)
    st, colls = mk_store()
    before = {k: c.writes for k, c in colls.items()}
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS", "BBB": "CS"}))
    assert out["status"] == "ok" and out["errors"] == [], out["errors"]
    sh = out["shorts"]
    assert set(sh) == set(LR.SHORT_KEYS) and sh["skipped"] is None and sh["on"] is True
    assert spies["short_read"] == ["AAA"]                                     # BBB passes no short daily test
    assert sh["candidates_n"] == 1 and sh["read_n"] == 1 and sh["alerts"]["shadow"] == 1
    assert sh["states"]["aplus"] == 1 and sh["aplus"] == [{"symbol": "AAA", "setup": "pullback_short",
                                                           "entry_bar_t": f"{DAY} 09:35"}]
    sdoc = colls[ST.SHORT_READS_KEY].docs[f"{DAY}|AAA"]
    assert sdoc["side"] == "short" and set(sdoc["setups"]) == set(LC.LUK_SHORT_SETUPS)
    assert sdoc["etf"] is False and sdoc["vehicle"] is None and sdoc["inverse_of"] is None and sdoc["chg_pct"] == 1.0
    assert list(colls[ST.SHORT_ALERTS_KEY].docs) == [GA.shadow_key(S, "AAA", "pullback_short", LUK)]
    for d in colls[GS.READS].docs.values():                                   # NEGATIVE: no short setup in luk_reads
        assert not set(d.get("setups") or {}) & set(LC.LUK_SHORT_SETUPS) and d.get("side") != "short"
    assert not [k for k, d in colls[GS.ALERTS].docs.items() if d.get("setup") in LC.LUK_SHORT_SETUPS]
    assert all(not set(r) & set(LC.LUK_SHORT_SETUPS) for g in spies["long_gate"] for r in g.values())
    assert colls[GS.PASSES].docs["latest"]["shorts"]["alerts"]["shadow"] == 1  # the pass doc carries the block
    changed = {k for k, c in colls.items() if c.writes != before[k]}
    assert changed <= {GS.READS, GS.ALERTS, GS.PASSES, GS.STATE, GS.LEDGER, ST.SCREENS_KEY,
                       ST.SHORT_READS_KEY, ST.SHORT_ALERTS_KEY}


def _long_view(out, colls) -> dict:
    reads = {k: {kk: vv for kk, vv in d.items() if kk not in ("updated_at", "at")}
             for k, d in colls[GS.READS].docs.items()}
    alerts = {k: {kk: vv for kk, vv in d.items() if kk not in ("claimed_at", "at")}
              for k, d in colls[GS.ALERTS].docs.items()}
    return {"shortlist": out["shortlist"], "n_read": out["n_read"], "states": out["states"], "aplus": out["aplus"],
            "alerts": out["alerts"], "screens": out["screens"], "reads": reads, "luk_alerts": alerts,
            "refresh": out["refresh"]}


def test_NEGATIVE_the_long_pass_is_identical_with_and_without_short_candidates(monkeypatch):
    rows = {"AAA": row(10.0), "BBB": row(20.0), "CCC": row(30.0, 5.0)}
    types = {s: "CS" for s in rows}
    views = []
    facts = {"AAA": PB_FACTS, "BBB": PARA_FACTS, "CCC": NO_FACTS}
    real_ctx = SH.daily_context
    for cands, on in ((True, True), (False, True), (True, False)):            # the same facts in all three runs
        monkeypatch.setattr(LC, "LUK_SHORTS_ON", on)
        pass_steps(monkeypatch, facts=facts, long_read=TR._aplus(), short_read=aplus_short)
        monkeypatch.setattr(SH, "daily_context", real_ctx if cands else (lambda f: {k: False for k in
                                                                                   LC.LUK_SHORT_SETUPS}))
        st, colls = mk_store()
        out = LR.run_pass(NOW, store=st, deps=deps_for(rows, types))
        assert out["status"] == "ok" and out["errors"] == []
        views.append((out, colls, _long_view(out, colls)))
    with_c, without_c, off = views
    assert with_c[0]["shorts"]["candidates_n"] == 2 and without_c[0]["shorts"]["candidates_n"] == 0
    for k in ("shortlist", "n_read", "states", "aplus", "alerts", "reads", "luk_alerts", "refresh"):
        assert with_c[2][k] == without_c[2][k] == off[2][k], k
    assert with_c[2]["luk_alerts"] and all(d["setup"] == "opening_range_high" for d in with_c[2]["luk_alerts"].values())


def test_NEGATIVE_shorts_off_writes_nothing_short_and_a_symbols_run_skips(monkeypatch):
    rows = {"AAA": row(10.0)}
    monkeypatch.setattr(LC, "LUK_SHORTS_ON", False)
    spies = pass_steps(monkeypatch, facts={"AAA": PB_FACTS}, short_read=aplus_short)
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}))
    assert out["shorts"] == LR._shorts_skipped(LR.SKIP_SHORTS_OFF) and spies["short_read"] == []
    assert colls[ST.SHORT_READS_KEY].writes == 0 and colls[ST.SHORT_ALERTS_KEY].writes == 0
    assert spies["grade_short"] == [] and len(spies["grade"]) == 1             # no short 🏁 either
    monkeypatch.setattr(LC, "LUK_SHORTS_ON", True)
    spies = pass_steps(monkeypatch, facts={"AAA": PB_FACTS}, short_read=aplus_short)
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}), symbols=["AAA"])
    assert out["shorts"] == LR._shorts_skipped(LR.SKIP_SHORTS_SYMBOLS) and spies["short_read"] == []
    assert colls[ST.SHORT_READS_KEY].writes == 0 and spies["grade_short"] == []
    assert set(LR._shorts_skipped("x")) == set(LR.SHORT_KEYS)


def test_NEGATIVE_a_dry_short_step_lands_nothing(monkeypatch):
    rows = {"AAA": row(10.0)}
    spies = pass_steps(monkeypatch, facts={"AAA": PB_FACTS}, short_read=aplus_short)
    real, colls = mk_store()
    st = ST.dry_store(real)
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}, fetch=None), dry=True)
    assert out["shorts"]["read_n"] == 1 and out["shorts"]["alerts"]["dry"] == 1
    assert out["shorts"]["alerts"]["shadow"] == 0
    assert all(c.writes == 0 and c.docs == {} for c in colls.values())        # NEGATIVE: nothing landed
    assert ST.SHORT_READS in {w[0] for w in st.writes}                        # recorded, not made
    assert spies["grade_short"] == [] and out["shorts"]["ledger"] is None


# ── the ETF side ────────────────────────────────────────────────────────────────────────────────────────────────
ETF_TYPES = {"SOXS": "ETF", "GLD": "ETV", "SLV": "ETV", "SOXX": "ETF", "GDX": "ETF"}


def test_the_etf_names_get_their_facts_once_and_never_enter_the_long_side(monkeypatch):
    rows = {"AAA": row(10.0), **{s: row(30.0, 9.0) for s in LC.LUK_SHORT_ETFS}}
    types = {"AAA": "CS", **ETF_TYPES}
    facts = {"AAA": NO_FACTS, **{s: PB_FACTS for s in LC.LUK_SHORT_ETFS}}
    spies = pass_steps(monkeypatch, facts=facts, short_read=lambda s: forming())
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, types))
    assert out["errors"] == []
    etf_warm = [w for w in spies["warm"] if set(w["priority"]) & set(LC.LUK_SHORT_ETFS)]
    assert len(etf_warm) == 1 and etf_warm[0]["priority"] == list(LC.LUK_SHORT_ETFS)
    assert etf_warm[0]["cap_new"] == len(LC.LUK_SHORT_ETFS) == 5
    assert etf_warm[0]["budget_sec"] == LC.LUK_DAILY_WARM_BUDGET_SEC and etf_warm[0]["fetch"] is not None
    assert out["shorts"]["etf"] == list(LC.LUK_SHORT_ETFS)
    assert out["shorts"]["universe_n"] == 1 + 5 and out["shorts"]["facts_n"] == 6
    long_warms = [w for w in spies["warm"] if w not in etf_warm]
    assert all(w["priority"] == ["AAA"] for w in long_warms)                  # NEGATIVE: no ETF in the universe
    assert out["shortlist"]["symbols"] == ["AAA"]
    assert {r["symbol"] for r in colls[ST.SCREENS_KEY].docs[DAY]["premarket"]} == {"AAA"}
    assert set(colls[GS.READS].docs) == {f"{DAY}|AAA"}
    sd = colls[ST.SHORT_READS_KEY].docs
    assert set(sd) == {f"{DAY}|{s}" for s in LC.LUK_SHORT_ETFS}
    assert all(d["etf"] is True for d in sd.values())
    assert sd[f"{DAY}|SOXX"]["vehicle"] == "SOXS" and sd[f"{DAY}|GDX"]["vehicle"] == "DUST"
    assert sd[f"{DAY}|SOXS"]["inverse_of"] == "SOXX" and sd[f"{DAY}|SOXS"]["vehicle"] is None
    assert sd[f"{DAY}|GLD"]["inverse_of"] is None


@pytest.mark.parametrize("bad", ["ETN", "WARRANT", None, "CS"])
def test_NEGATIVE_a_type_outside_the_short_etf_types_is_refused(monkeypatch, bad):
    rows = {"AAA": row(10.0), "GLD": row(30.0), "SLV": row(30.0)}
    types = {"AAA": "CS", "SLV": "ETV"}
    if bad is not None:
        types["GLD"] = bad
    spies = pass_steps(monkeypatch, facts={"AAA": NO_FACTS, "GLD": PB_FACTS, "SLV": PB_FACTS},
                       short_read=lambda s: forming())
    st, _colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, types))
    assert out["shorts"]["etf"] == ["SLV"]
    if bad != "CS":
        assert "GLD" not in spies["short_read"]
    else:
        assert "GLD" in out["shortlist"]["symbols"]                            # a CS name is a long name, as today


def test_NEGATIVE_an_etf_with_no_snapshot_price_is_not_read(monkeypatch):
    rows = {"AAA": row(10.0), "SOXX": row(None)}
    spies = pass_steps(monkeypatch, facts={"AAA": NO_FACTS, "SOXX": PB_FACTS}, short_read=lambda s: forming())
    st, _colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS", "SOXX": "ETF"}))
    assert out["shorts"]["etf"] == [] and spies["short_read"] == []
    assert not [w for w in spies["warm"] if "SOXX" in w["priority"]]          # no fetch spent on it


# ── [C9] the candidates, their order and the cap ────────────────────────────────────────────────────────────────
def _near(i: int) -> float:
    """A price i+1 tenths of a percent away from the 10.00 daily 9 EMA, alternating above and below."""
    d = 0.001 * (i + 1)
    return round(10.0 * (1 + d if i % 2 == 0 else 1 - d), 4)


def test_C9_with_30_candidates_the_25_nearest_their_9_ema_are_read(monkeypatch):
    names = [f"P{i:02d}" for i in range(30)]
    rows = {s: row(_near(i), chg=float(i)) for i, s in enumerate(names)}    # the farthest names move the most
    spies = pass_steps(monkeypatch, facts={s: PB_FACTS for s in names}, short_read=lambda s: forming())
    st, _colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {s: "CS" for s in names}))
    sh = out["shorts"]
    assert sh["candidates_n"] == 30 and sh["cut_n"] == 5 and sh["read_n"] == LC.LUK_SHORT_SHORTLIST_MAX == 25
    assert spies["short_read"] == names[:25]                                  # nearest first, |distance| both sides
    assert not set(names[25:]) & set(spies["short_read"])                     # NEGATIVE: |change| does not win


def test_C9_carried_names_first_then_a_parabolic_context_then_the_nearest(monkeypatch):
    names = [f"P{i:02d}" for i in range(26)]
    rows = {s: row(_near(i)) for i, s in enumerate(names)}
    rows["PARA"] = row(14.0)                                                  # far from its 9 EMA
    rows["CARRY"] = row(20.0)                                                 # no short context today
    facts = {**{s: PB_FACTS for s in names}, "PARA": PARA_FACTS, "CARRY": NO_FACTS}
    spies = pass_steps(monkeypatch, facts=facts, short_read=lambda s: forming())
    st, colls = mk_store()
    colls[ST.SHORT_READS_KEY].docs[f"{DAY}|CARRY"] = {"_id": f"{DAY}|CARRY", "date": DAY, "symbol": "CARRY",
                                                     "setups": {"pullback_short": {"state": "triggered"}}}
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {s: "CS" for s in rows}))
    sh = out["shorts"]
    assert spies["short_read"][:2] == ["CARRY", "PARA"]
    assert spies["short_read"][2:] == names[:23]
    assert sh["candidates_n"] == 28 and sh["cut_n"] == 3 and sh["parabolic_n"] == 1
    assert sh["pool_n"] == 28


def test_NEGATIVE_a_name_with_no_short_context_and_no_card_is_never_read(monkeypatch):
    rows = {"AAA": row(10.0), "BBB": row(10.0)}
    spies = pass_steps(monkeypatch, facts={"AAA": NO_FACTS}, short_read=lambda s: forming())   # BBB: pending
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS", "BBB": "CS"}))
    assert spies["short_read"] == [] and out["shorts"]["candidates_n"] == 0
    assert colls[ST.SHORT_READS_KEY].docs == {}
    assert out["shorts"]["facts_n"] == 1 and out["shorts"]["universe_n"] == 2


def test_a_none_read_writes_no_doc_unless_one_exists_today(monkeypatch):
    rows = {"AAA": row(10.0), "BBB": row(10.0)}
    none = lambda s: {k: {"state": "none"} for k in LC.LUK_SHORT_SETUPS}     # noqa: E731
    pass_steps(monkeypatch, facts={"AAA": PB_FACTS, "BBB": PB_FACTS}, short_read=none)
    st, colls = mk_store()
    colls[ST.SHORT_READS_KEY].docs[f"{DAY}|BBB"] = {"_id": f"{DAY}|BBB", "date": DAY, "symbol": "BBB",
                                                   "setups": {"pullback_short": {"state": "stopped"}}}
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS", "BBB": "CS"}))
    assert out["shorts"]["read_n"] == 2
    assert set(colls[ST.SHORT_READS_KEY].docs) == {f"{DAY}|BBB"}             # AAA: nothing to card
    assert colls[ST.SHORT_READS_KEY].docs[f"{DAY}|BBB"]["setups"]["pullback_short"]["state"] == "none"   # updated


def test_the_short_step_reuses_this_passs_frames(monkeypatch):
    rows = {"AAA": row(10.0), "BBB": row(10.0)}
    spies = pass_steps(monkeypatch, facts={"AAA": PB_FACTS, "BBB": PB_FACTS}, short_read=lambda s: forming())
    st, _colls = mk_store()
    LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS", "BBB": "CS"}))
    loaded = [n for c in spies["frames_for"] for n in c["names"]]
    assert sorted(loaded) == ["AAA", "BBB"]                                   # NEGATIVE: no second load


# ── the 🏁 grade: the short records after the long ones, on the same budget ───────────────────────────────────────
def test_the_short_grade_shares_the_long_grades_loads_and_budget(monkeypatch):
    rows = {"AAA": row(10.0)}
    pass_steps(monkeypatch, facts={"AAA": NO_FACTS})
    clock = [1000.0]
    calls: list = []

    def grade(st, now, **k):
        calls.append(k)
        if k.get("side") != "short":
            clock[0] += 7.0
            return {"rows": 1, "loads": {"daily": 10, "minute": 20}}
        return {"rows": 0, "loads": {"daily": 0, "minute": 0}}
    monkeypatch.setattr(LG, "grade_step", grade)
    st, _colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}, clock=lambda: clock[0]))
    assert [k.get("side") for k in calls] == [None, "short"]                  # the long rows first
    assert calls[1]["max_loads"] == LC.LUK_GRADE_MAX_LOADS - 30
    assert calls[1]["budget_sec"] == pytest.approx(LC.LUK_GRADE_BUDGET_SEC - 7.0)
    assert calls[1]["fetch_daily"] is None and calls[1]["load_day"] is calls[0]["load_day"]
    assert out["ledger"] == {"rows": 1, "loads": {"daily": 10, "minute": 20}}
    assert out["shorts"]["ledger"] == {"rows": 0, "loads": {"daily": 0, "minute": 0}}


def test_NEGATIVE_the_short_grade_never_goes_below_zero_and_a_fault_keeps_the_long_ledger(monkeypatch):
    rows = {"AAA": row(10.0)}
    pass_steps(monkeypatch, facts={"AAA": NO_FACTS})
    calls: list = []

    def grade(st, now, **k):
        calls.append(k)
        if k.get("side") == "short":
            raise RuntimeError("short grade")
        return {"rows": 1, "loads": {"daily": LC.LUK_GRADE_MAX_LOADS, "minute": 5}}
    monkeypatch.setattr(LG, "grade_step", grade)
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}))
    assert calls[1]["max_loads"] == 0 and calls[1]["budget_sec"] >= 0.0
    assert out["errors"] == ["shorts"] and out["status"] == "ok"
    assert out["ledger"]["rows"] == 1 and out["shorts"]["ledger"] is None
    assert colls[GS.STATE].docs[LC.LUK_STATE_BARS_THROUGH]["session"] == DAY  # 15 still written


def test_NEGATIVE_no_short_grade_on_a_dry_or_on_demand_pass(monkeypatch):
    rows = {"AAA": row(10.0)}
    spies = pass_steps(monkeypatch, facts={"AAA": NO_FACTS})
    real, _c = mk_store()
    LR.run_pass(NOW, store=ST.dry_store(real), deps=deps_for(rows, {"AAA": "CS"}, fetch=None), dry=True)
    st, _c = mk_store()
    LR.run_on_demand(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}))
    assert spies["grade_short"] == [] and spies["grade"] == []


# ── the breadth row and the pass doc ────────────────────────────────────────────────────────────────────────────
def test_the_breadth_row_reaches_the_pass_doc(monkeypatch):
    rows = {"AAA": row(10.0), "BBB": row(10.0), "CCC": row(10.0)}
    pass_steps(monkeypatch, facts={"AAA": NO_FACTS}, breadth_real=True)
    from chart_maps.luk import screens as SC
    tiers = {"AAA": "lead", "BBB": "lag"}
    monkeypatch.setattr(SC, "row_of", lambda sym, r, facts, cap, iso: {
        "symbol": sym, "cap_text": "cap", "tier": tiers.get(sym), "daily_pending": sym == "CCC"})
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {s: "CS" for s in rows}))
    tiers_row = [r for r in out["market_state"]["rows"] if r["symbol"] == MS.BREADTH_SYMBOL]
    assert tiers_row and tiers_row[0]["text"] == MS.breadth_row({"lead": 1, "mediocre": 0, "lag": 1,
                                                                  "pending": 1})["text"]
    assert colls[GS.PASSES].docs["latest"]["market_state"]["rows"][-1]["symbol"] == MS.BREADTH_SYMBOL


def test_breadth_counts_unique_names_by_tier_and_pending():
    lists = {"premarket": [{"symbol": "a", "tier": "lead"}, {"symbol": "B", "tier": "lag"}],
             "leader": [{"symbol": "A", "tier": "lead"}, {"symbol": "C", "daily_pending": True}],
             "potent": [{"symbol": "D", "tier": None}, {"symbol": "E", "tier": "mediocre"}, "junk", {}]}
    assert LR._breadth(lists) == {"lead": 1, "mediocre": 1, "lag": 1, "pending": 1}
    assert LR._breadth({}) == {"lead": 0, "mediocre": 0, "lag": 0, "pending": 0}


def test_the_pass_doc_carries_the_shorts_block_with_every_key(monkeypatch):
    pass_steps(monkeypatch, facts={"AAA": NO_FACTS})
    st, colls = mk_store()
    LR.run_pass(NOW, store=st, deps=deps_for({"AAA": row(10.0)}, {"AAA": "CS"}))
    assert "shorts" in LR._BODY_KEYS
    assert set(colls[GS.PASSES].docs["latest"]["shorts"]) == set(LR.SHORT_KEYS)


# ── [C11] the step's wrapper ─────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_C11_a_fault_inside_the_short_step_keeps_the_long_pass(monkeypatch):
    rows = {"AAA": row(10.0)}
    spies = pass_steps(monkeypatch, facts={"AAA": PB_FACTS}, long_read=TR._aplus())

    def boom(*a, **k):
        raise RuntimeError("short context")
    monkeypatch.setattr(SH, "daily_context", boom)
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}))
    assert out["status"] == "ok" and out["errors"] == ["shorts"]
    assert dict(out["shorts"], ledger=None) == LR._shorts_skipped(LR.SKIP_SHORTS_ERROR)
    assert out["shorts"]["ledger"] == {"rows": 0}                             # the 🏁 still grades the old records
    assert out["alerts"]["shadow"] == 1 and len(spies["grade"]) == 1          # the long gate and 🏁 still ran
    assert colls[GS.PASSES].docs["latest"]["shorts"]["skipped"] == LR.SKIP_SHORTS_ERROR


def test_NEGATIVE_C11_an_on_demand_pass_taken_over_inside_the_short_step_is_superseded(monkeypatch):
    rows = {"AAA": row(10.0)}
    pass_steps(monkeypatch, facts={"AAA": PB_FACTS}, short_read=aplus_short)
    owner = {"ok": True}
    real_ctx = SH.daily_context

    def ctx(f):
        owner["ok"] = False                                                   # a cron pass takes the lease over here
        return real_ctx(f)
    monkeypatch.setattr(SH, "daily_context", ctx)
    st, colls = mk_store()
    monkeypatch.setattr(st, "lease_owner_is", lambda token: owner["ok"])
    out = LR.run_on_demand(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}))
    assert out["status"] == "superseded" and out["superseded"] == 1
    assert "shorts" not in out["errors"]
    assert colls[ST.SHORT_READS_KEY].docs == {} and colls[ST.SHORT_ALERTS_KEY].docs == {}
    assert not [k for k in colls[GS.PASSES].docs if k.endswith(LR.ON_DEMAND_PASS_SUFFIX)]   # no pass doc


def contract_slice(run: str) -> str:
    """The contract's cut (frontend/scripts/contracts.mjs, the 🥇 13b block): from the 13b `try:` to `out["ledger"] =
    None`."""
    i13b = run.index('try:                                                    # 13b the board re-read')
    assert i13b < run.index('LG.grade_step(')
    return run[i13b:run.index('out["ledger"] = None', i13b)]


def slice_offenses(step: str) -> list:
    errs = []
    if not re.search(r"try:\s+# 13c the short step", step):
        errs.append("no 13c try")
    sups = [m.start() for m in re.finditer(r"except _Superseded:\s*\n\s*raise\b", step)]
    excs = [m.start() for m in re.finditer(r"except Exception", step)]
    i13c = step.find("# 13c the short step")
    later_sups = [i for i in sups if i > i13c]
    later_excs = [i for i in excs if i > i13c]
    if len(sups) < 2 or not later_sups:
        errs.append("no second `except _Superseded:` + `raise`")
    elif not later_excs or later_sups[0] > later_excs[0]:
        errs.append("13c re-raise must come before its except Exception")
    if re.search(r"\bAL\.|notify_|send_to_user", step):
        errs.append("a sender token")
    return errs


def test_C11_the_contract_slice_holds_the_13c_wrapper_and_no_sender():
    step = contract_slice(RUN_PY.read_text(encoding="utf-8"))
    assert slice_offenses(step) == []
    assert "_short_step(" in step and "_board_reread(" in step


@pytest.mark.parametrize("planted", ["AL.run_pass(x)", "hooks.notify_luk_setup()", "sender.send_to_user(o, p)",
                                     "# AL. in a comment"])
def test_NEGATIVE_C11_a_planted_sender_token_in_the_slice_is_caught(planted):
    step = contract_slice(RUN_PY.read_text(encoding="utf-8"))
    assert slice_offenses(step + "\n" + planted) == ["a sender token"]


def test_NEGATIVE_C11_a_swallowed_superseded_is_caught():
    step = contract_slice(RUN_PY.read_text(encoding="utf-8"))
    i13c = step.index("# 13c the short step")
    tail = step[i13c:].replace("except _Superseded:\n            raise", "except _Superseded:\n            pass", 1)
    assert "no second `except _Superseded:` + `raise`" in slice_offenses(step[:i13c] + tail)


def test_the_grade_step_text_appears_only_in_step_14():
    run = RUN_PY.read_text(encoding="utf-8")
    first = run.index("LG.grade_step(")
    assert first > run.index('out["ledger"] = None')
    assert run.count("LG.grade_step(") == 2


# ── the proof: a short can never ring ───────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_with_push_mode_live_a_short_aplus_calls_no_sender_and_stays_a_shadow_doc(monkeypatch):
    from push import history, hooks, sender
    seen: list = []
    monkeypatch.setattr(LC, "LUK_PUSH_MODE", "live")
    monkeypatch.setattr(hooks, "notify_luk_setup", lambda *a, **k: seen.append(("hook", a, k)), raising=False)
    monkeypatch.setattr(sender, "send_to_user", lambda *a, **k: seen.append(("send", a, k)), raising=False)
    monkeypatch.setattr(GA, "_default_send", lambda *a, **k: seen.append(("default", a, k)))
    monkeypatch.setattr(history, "record", lambda *a, **k: seen.append(("history", a, k)))
    monkeypatch.setattr(GA, "_owner", lambda: TR.OWNER)
    rows = {"AAA": row(10.0)}
    pass_steps(monkeypatch, facts={"AAA": PB_FACTS}, long_read={}, short_read=aplus_short)
    st, colls = mk_store()
    out = LR.run_pass(NOW, store=st, deps=deps_for(rows, {"AAA": "CS"}))
    assert out["status"] == "ok" and out["errors"] == []
    assert out["shorts"]["alerts"]["shadow"] == 1 and out["shorts"]["states"]["aplus"] == 1
    assert seen == []                                                         # zero sender / history calls
    (doc,) = colls[ST.SHORT_ALERTS_KEY].docs.values()
    assert doc["state"] == "shadow" and doc["side"] == "short" and "would_push" not in doc
    assert colls[GS.ALERTS].docs == {}                                        # nothing in luk_alerts
    assert out["alerts"]["pushed"] == 0 and out["alerts"]["aplus"] == 0
