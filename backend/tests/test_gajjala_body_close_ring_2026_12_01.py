"""🕯 body-close — the ring records and their words (SPEC body-close 2026-12-01 §3.4 + the push / loud words of §3.9, WP-C).

Ajay 2026-12-01, verbatim: "For triggers Ineed the candle body to go over not the wick" · "Sure lets do it".

Pinned here (on the SHIPPED default, `GC.BREAK_ON == "body_close"`; a wick run is always `BR.using(BR.WICK)`):
  * alerts.run_pass copies the read's own `break_on` / `break_close` onto the claim, the SHADOW: claim and every
    `#state` refusal (break_rule.copy_stamp); alerts.compose words a stamped read "closed C above the trigger T …" with
    the stop risk from the close.
  * potential: the 🧠 push claim carries `push.break_on` in body mode only; the armed trigger bit reads the read's stamp.
  * vol_dried: the 💧 ring doc carries `break_on`; grade_row hands ledger.grade (SPIED — WP-D's grader is not read here)
    an alert dict with the doc's own stamp.
  * loud: FEED_CLAIM_FIELDS carries both keys; the 🔊 A+ text / spoken line follow the claim's own stamp.
NEGATIVES are the point (Rule #6): an unstamped read = today's claim and body, byte for byte; a tracker doc with no
`push` block is never read as stamped; forming / partial / triggered never ring; no gate, window, count, refusal or
keep-set moved (their sources are pinned to the tip 95202547 by hash). Hermetic: fake stores, injected senders.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import pathlib
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import alerts as AL
from chart_maps.gajjala import break_rule as BR
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import ledger as LG
from chart_maps.gajjala import loud as LOUD
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import vol_dried as VD
from tests.test_gajjala_store import FakeColl, fake_store

ET = ZoneInfo("America/New_York")
GAJ = pathlib.Path(AL.__file__).resolve().parent
S = date(2026, 10, 13)                                           # a Tuesday, NYSE open
LABOR_DAY = date(2026, 9, 7)
VOLATILE = ("claimed_at",)                                       # the house claim helper's WALL clock


def at(hh, mm, d=S, ss=30):
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=ET)


def stamp(hh, mm, d=S):
    return f"{d.isoformat()} {hh:02d}:{mm:02d}"


def read(setup="bull_flag", *, entry=None, state="aplus", trigger=11.0, stop=10.8125, **kw):
    entry = entry or stamp(10, 5)
    return dict({"setup": setup, "state": state, "frame": "5m", "entry_bar_t": entry, "trigger": trigger,
                 "stop": stop, "risk_pct": (trigger - stop) / trigger * 100, "variant": None, "grade": None,
                 "reason": "", "meta": {"structure_alive": False}}, **kw)


def body_read(close=11.2, **kw):
    return read(**{BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: close}, **kw)


class Spy:
    def __init__(self):
        self.calls = []

    def __call__(self, owner, payload):
        self.calls.append((owner, payload))
        return {"sent": 1, "failed": 0, "total_targets": 1}


def ring(r, *, now=None, d=S, st=None, sym="GGA"):
    st = st if st is not None else fake_store()
    send = Spy()
    fr = SimpleNamespace(as_of_bar_t={"5m": r["entry_bar_t"], "15m": r["entry_bar_t"]})
    counts = AL.run_pass({sym: {r["setup"]: r}}, {sym: fr}, now or at(10, 6, d), d, store=st, send=send,
                         owner="owner@example.com", ctx={sym: {}})
    return counts, send, st.alerts_coll().docs


def strip(doc):
    return {k: v for k, v in doc.items() if k not in VOLATILE}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(GC, "GAJJALA_PUSH_MODE", "live")
    monkeypatch.setattr(GC, "VOL_DRIED_PUSH_MODE", GC.VOL_DRIED_PUSH_MODES[1])


def test_the_shipped_default_is_body_close():
    assert GC.BREAK_ON == BR.BODY and BR.live_is_body()


# ══ alerts: the claim and its body ═══════════════════════════════════════════════════════════════════════════════
def test_a_stamped_aplus_claim_carries_the_stamps_and_the_body_says_closed_above():
    counts, send, docs = ring(body_read())
    assert counts["pushed"] == 1 and len(send.calls) == 1
    doc = docs["GG:2026-10-13|GGA|bull_flag"]
    assert doc[BR.STAMP_KEY] == "body_close" and doc[BR.CLOSE_KEY] == 11.2
    p = send.calls[0][1]
    assert p["body"].startswith("closed 11.20 above the trigger 11.00 on the 5m bar closing 10:05 ET · "
                                "stop 10.81 (−3.5% from the close) · " + AL.entry_words("bull_flag"))
    assert p["body"].endswith(AL.UNMEASURED_TAIL) and "broke" not in p["body"]
    assert p["items"][0]["text"] == ("GGA · 🚩 Bull Flag A+ entry · closed 11.20 above 11.00 · "
                                     "stop 10.81 (−3.5% from the close) · " + AL.entry_words("bull_flag"))
    assert p["title"] == "🎯 A+ · GGA · 🚩 Bull Flag"                # the title never names the break


def test_the_stop_risk_is_from_the_close_through_the_one_helper():
    r = body_read(close=11.6)
    want = BR.close_risk_pct(11.6, 10.8125)
    assert want == pytest.approx((11.6 - 10.8125) / 11.6 * 100)
    body = AL.compose(r, "GGA")["body"]
    assert BR.word("push_risk", risk=f"{want:.1f}%") in body and f"(−{r['risk_pct']:.1f}%)" not in body


LEGACY_BODY = "broke 11.00 on the 5m bar closing 10:05 ET · stop 10.81 (−1.7%) · "
LEGACY_LINE = "GGA · 🚩 Bull Flag A+ entry · broke 11.00 · stop 10.81 (−1.7%) · "


def test_NEGATIVE_an_unstamped_read_keeps_todays_claim_and_body_byte_for_byte():
    r = read()
    counts, send, docs = ring(r)
    with BR.using(BR.WICK):
        wc, wsend, wdocs = ring(read())
    assert counts == wc
    assert send.calls == wsend.calls                                   # the whole payload, byte for byte
    p = send.calls[0][1]
    assert p["body"].startswith(LEGACY_BODY + AL.entry_words("bull_flag"))
    assert p["items"][0]["text"] == LEGACY_LINE + AL.entry_words("bull_flag")
    doc, wdoc = docs["GG:2026-10-13|GGA|bull_flag"], wdocs["GG:2026-10-13|GGA|bull_flag"]
    assert strip(doc) == strip(wdoc) and list(doc) == list(wdoc)        # same keys, same order
    assert BR.STAMP_KEY not in doc and BR.CLOSE_KEY not in doc


@pytest.mark.parametrize("stamp_kw", [
    {BR.STAMP_KEY: BR.BODY},                                           # forming-shaped: stamped, no close
    {BR.STAMP_KEY: BR.WICK, BR.CLOSE_KEY: 11.2},                       # a wick mark is not a stamp
    {BR.STAMP_KEY: "Body_Close", BR.CLOSE_KEY: 11.2},                  # junk is not a stamp
    {BR.CLOSE_KEY: 11.2},                                              # a close with no mode is not a stamp
])
def test_NEGATIVE_a_half_or_foreign_stamp_never_prints_a_close(stamp_kw):
    p = AL.compose(read(**stamp_kw), "GGA")
    assert p["body"].startswith(LEGACY_BODY) and "closed" not in p["body"]
    assert p["items"][0]["text"].startswith(LEGACY_LINE)


def test_NEGATIVE_only_a_stamped_read_hands_its_keys_to_the_claim():
    _c, _s, docs = ring(read(**{BR.STAMP_KEY: BR.BODY}))               # no close on the read → no close on the claim
    doc = docs["GG:2026-10-13|GGA|bull_flag"]
    assert doc[BR.STAMP_KEY] == BR.BODY and BR.CLOSE_KEY not in doc
    _c, _s, docs = ring(read(**{BR.STAMP_KEY: BR.WICK, BR.CLOSE_KEY: 11.2}))
    doc = docs["GG:2026-10-13|GGA|bull_flag"]
    assert BR.STAMP_KEY not in doc and BR.CLOSE_KEY not in doc


def test_shadow_claims_carry_the_stamps_and_the_would_push_words(monkeypatch):
    monkeypatch.setattr(GC, "GAJJALA_PUSH_MODE", "shadow")
    counts, send, docs = ring(body_read())
    assert counts["shadow"] == 1 and send.calls == []
    doc = docs["SHADOW:GG:2026-10-13|GGA|bull_flag"]
    assert doc[BR.STAMP_KEY] == BR.BODY and doc[BR.CLOSE_KEY] == 11.2
    assert doc["would_push"]["body"].startswith("closed 11.20 above the trigger 11.00")


@pytest.mark.parametrize("entry, now, d, state", [
    (stamp(9, 35), at(9, 36), S, "suppressed_first15"),
    (stamp(10, 5), at(10, 20), S, "late"),
    (stamp(10, 5, LABOR_DAY), at(10, 6, LABOR_DAY), LABOR_DAY, "suppressed_closed"),
])
def test_state_refusal_records_carry_the_stamps(entry, now, d, state):
    counts, send, docs = ring(body_read(entry=entry), now=now, d=d)
    assert counts[state] == 1 and send.calls == []
    rec = docs[f"GG:{d.isoformat()}|GGA|bull_flag#{state}"]
    assert rec[BR.STAMP_KEY] == BR.BODY and rec[BR.CLOSE_KEY] == 11.2
    _c, _s, udocs = ring(read(entry=entry), now=now, d=d)              # N: an unstamped refusal keeps its bytes
    urec = udocs[f"GG:{d.isoformat()}|GGA|bull_flag#{state}"]
    assert BR.STAMP_KEY not in urec and BR.CLOSE_KEY not in urec


# ══ alerts: the gate did not move ════════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("state", ["forming", "partial", "triggered", "invalid", "none"])
@pytest.mark.parametrize("mode", [BR.BODY, BR.WICK])
def test_NEGATIVE_forming_partial_triggered_never_ring_in_either_mode(state, mode):
    with BR.using(mode):
        counts, send, docs = ring(body_read(state=state))
    assert counts["aplus"] == 0 and counts["pushed"] == 0 and counts["shadow"] == 0
    assert send.calls == [] and docs == {}


SCENARIOS = [(stamp(10, 5), at(10, 6), S), (stamp(9, 35), at(9, 36), S), (stamp(10, 5), at(10, 20), S),
             (stamp(9, 0), at(9, 1), S), (stamp(16, 5), at(16, 6), S), (stamp(10, 5, LABOR_DAY), at(10, 6, LABOR_DAY),
                                                                         LABOR_DAY)]


@pytest.mark.parametrize("entry, now, d", SCENARIOS)
def test_NEGATIVE_a_stamp_never_changes_a_count(entry, now, d):
    sc, ss, _ = ring(body_read(entry=entry), now=now, d=d)
    uc, us, _ = ring(read(entry=entry), now=now, d=d)
    assert sc == uc and len(ss.calls) == len(us.calls)


# The gate sources, hashed at the worktree tip 95202547 (ast.get_source_segment of each top-level def). A moved byte in
# any of them fails here: this package adds stamps and words, never a gate, window, clock, claim rule or hold.
GATE_SHA = {
    "alerts": {
        "refusal": "fbf4267967769d288eb8dfefc37f1f2aec1046841abe212ddcdade7a5a9cb176",
        "pushable": "57c406c6f9150b36fc1bf571d06ab3da3935abf41e7ee46b7468a15512ce4c58",
        "is_fresh": "b90e4608f69dc8135e67619e658140c5d9bbf9abbfbdca492e7ad191faa0e667",
        "window_reason": "9d88fc6918fbcfb271cb84f7256d7a66ae4b4498615089203d89f59755ea83a7",
        "extra_suppression": "dd0489eecb375576f6609c52e72728f4e0baec7bb7c4bc00ff86e6297a6b3400",
        "_candidates": "ba9a822372dc5086518ccc55e03d011ebe93c64f32f4c093906070f2e6a69468",
        "claim_key": "59c81e3f3d9556395f80781f9e7bcee99c1a8656275f379b2056b77546d9121d",
        "shadow_key": "015121971cca9cbd5a3735f50a4ad3dc03a107b838989f966634cfff79e1f6a1",
        "max_entry_age_sec": "c381302c621a02e562c8ce1ff15fde9ed21ab14e0d9dc3a31feaa99819f48927",
        "push_mode": "738f7e5417580e110f65ed0e62502d8b5aabe15aa259b5843d0aa94ace67593c",
    },
    "potential": {
        "eligible": "86aae5d7587833cde41e16bc87f7523b97c87626c9280e616d6eb389f80ff608",
        "window_reason": "1aed40ebe5ca6c73cea31e1a2f8801947d918a5d61b60c9f1ef13d1a4da27a40",
        "fresh_tape": "200b3bbe158af94fa93db8164401a397a615a66594e58099e9de3c1608953cb9",
        "potential_kind": "4f4817b89fc843c6a29fe195554302b6d87e3fb86a641ef8b1215c34c4124461",
    },
    "vol_dried": {
        "turned_now": "e8361df0a43145f07369429167da5775493b5cc3930371fbfa2f9e79d578a3e6",
        "vol_row": "604201376b34829cf24a3a436384f21087262f727d30829a30f6efd56ce4bf73",
        "mode": "9b7289a8db2c4b84bd4abbf847e96648ccec3d19464353bb752fcc73f3a780a2",
        "claim_key": "a6acb89882c79a94b1c7f915b3f0c8e4e7090022c662c8e7804dd0a7e6cac6ed",
    },
    "loud": {
        "is_loud": "4bbcbfb415c425500baa6b87d7a847073dded76c507bc809df05e7dcbd844388",
        "sticky": "467bf83903b3c10057f1ff529265427e8bec8a51514ed80a8321086c407d8bc0",
        "potential_events": "ac79f4e4a5581995b6465ee402f1b17a2683decd254e0180d4f8257014dc0ddd",
        "read_aplus": "e5ceaedfd8b547d06a00ec578dc7db6a4a4d3166ce3cbff2e6e099a117cc7f06",
        "voice_on": "36e125820a0bfa89148e1d7b7f7c7e4a4b277f0c34c5e2f072d1c7c275ab9b2e",
    },
}


def _defs(mod: str) -> dict:
    src = (GAJ / f"{mod}.py").read_text(encoding="utf-8")
    return {n.name: hashlib.sha256(ast.get_source_segment(src, n).encode()).hexdigest()
            for n in ast.parse(src).body if isinstance(n, ast.FunctionDef)}


@pytest.mark.parametrize("mod", sorted(GATE_SHA))
def test_NEGATIVE_no_gate_window_or_claim_rule_source_moved(mod):
    have = _defs(mod)
    for fn, sha in GATE_SHA[mod].items():
        assert have.get(fn) == sha, f"{mod}.{fn} moved"


def test_NEGATIVE_count_keys_and_the_keep_set_are_untouched():
    from push import subs
    assert AL.COUNT_KEYS == (
        "aplus", "pushed", "shadow", "shadow_mode", "shadow_session", "suppressed_premarket", "suppressed_first15",
        "suppressed_window", "suppressed_closed", "suppressed_halt", "suppressed_exhausted", "not_aplus_variant",
        "claimed_before", "late", "no_target", "failed", "dry", "awaiting_answer", "no_risk", "broker_flagged")
    assert PT.COUNT_KEYS == (
        "potential", "armed", "building", "new", "tracked_today", "pushed", "claimed_before", "muted", "outside_hours",
        "closed_day", "stale_tape", "no_target", "failed", "dry", "graveyard", "joined", "trader_held",
        "building_held", "name_held")
    assert VD.COUNT_KEYS == (
        "armed", "no_vol_row", "no_tracker", "steady", "no_risk", "closed_day", "outside_hours", "muted", "stale_tape",
        "under_floor", "dry", "no_store", "claimed_before", "shadow", "pushed", "no_target", "failed")
    assert subs.OWNER_KEEP_SET == frozenset({
        "gajjala_1m_potential", "gajjala_1m_setup", "gajjala_potential", "gajjala_setup", "gajjala_si_cross",
        "gajjala_vol_dried", "long_term", "luk_setup", "ops_alert", "position_alert"})
    for mod in ("alerts", "loud", "potential", "vol_dried"):
        src = (GAJ / f"{mod}.py").read_text(encoding="utf-8")
        assert "OWNER_KEEP_SET" not in src and "BR.mode(" not in src and "BR.using(" not in src
        assert "live_is_body" not in src                                # every word here is about ONE object


# ══ potential: the 🧠 push claim and its armed bit ═══════════════════════════════════════════════════════════════
def _bf_armed():
    from chart_maps.gajjala import detectors as D
    from tests.fixtures.gajjala import detector_frames as FX
    return D.bull_flag(FX.frame(FX.bf_bars(entry=None)))


def _pot_pass(st, now, reads, send):
    from tests.fixtures.gajjala import detector_frames as FX
    stamp_ = (now.astimezone(ET) - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M")
    frames = {s: SimpleNamespace(as_of_bar_t={"5m": stamp_, "15m": stamp_}, f5=SimpleNamespace(c=[10.9]))
              for s in reads}
    return PT.run_pass(reads, frames, now, now.astimezone(ET).date(), store=st,
                       ctx={s: {"float": FX.float_read(5_000_000), "rotation": None, "halts": None} for s in reads},
                       rows={s: {"volume": 2_000_000, "price": 11.2} for s in reads},
                       send=send, owner="owner@example.com", dry=False, tape="rth", live_rows=None)


def _seeded():
    st = fake_store()
    assert st.upsert_potential(ST.potential_key(S, "SEED", "kiss_fly"),
                               {"date": S.isoformat(), "symbol": "SEED", "setup": "kiss_fly"}, {"at": at(4, 6)})
    return st


def test_the_potential_push_claim_carries_push_break_on_in_body_mode_only():
    st, send = _seeded(), Spy()
    r = _bf_armed()
    out = _pot_pass(st, at(10, 6, ss=0), {"AAA": {"bull_flag": r}}, send)
    assert out["pushed"] == 1
    push = st.get_potential(S, "AAA", "bull_flag")["push"]
    assert push[BR.STAMP_KEY] == BR.BODY and BR.stamped(push)
    assert BR.CLOSE_KEY not in push                                     # a potential never broke
    with BR.using(BR.WICK):                                             # N: a wick pass's claim keeps every byte
        wst, wsend = _seeded(), Spy()
        wout = _pot_pass(wst, at(10, 6, ss=0), {"AAA": {"bull_flag": _bf_armed()}}, wsend)
    wpush = wst.get_potential(S, "AAA", "bull_flag")["push"]
    assert out == wout and BR.STAMP_KEY not in wpush and not BR.stamped(wpush)
    assert {k: v for k, v in push.items() if k != BR.STAMP_KEY} == wpush


def test_NEGATIVE_a_tracker_doc_with_no_push_block_is_never_read_as_stamped():
    st, send = _seeded(), Spy()
    r = _bf_armed()
    out = _pot_pass(st, at(9, 36, ss=0), {"AAA": {"bull_flag": r}}, send)   # his first 15 minutes: held, never claimed
    assert out["muted"] == 1 and send.calls == []
    doc = st.get_potential(S, "AAA", "bull_flag")
    assert isinstance(doc, dict) and "push" not in doc
    assert BR.stamped(doc.get("push")) is False and BR.copy_stamp(doc.get("push")) == {}
    assert BR.live_is_body()                                            # … while the live rule IS body-close
    assert AL.potential_rang_at(st, S, "AAA", "bull_flag") is None
    assert LOUD.potential_events([doc], at(9, 37), LOUD.FEED_WINDOW_SEC) == []


def _pot_body(r, kind="armed"):
    return PT.compose("AAA", "bull_flag", r, kind, {}, first_seen_et=None, tape="rth")["body"]


def test_the_armed_trigger_bit_reads_the_reads_own_stamp():
    r = read(state="forming", trigger=10.97, stop=10.81, **{BR.STAMP_KEY: BR.BODY})
    assert _pot_body(r).startswith("trigger 10.97 · enter on a close above it · stop 10.81")
    assert BR.word("pot_trigger", trigger="10.97") == "trigger 10.97 · enter on a close above it"


@pytest.mark.parametrize("stamp_kw", [{}, {BR.STAMP_KEY: BR.WICK}, {BR.STAMP_KEY: None}])
def test_NEGATIVE_an_unstamped_armed_read_keeps_todays_trigger_bit(stamp_kw):
    r = read(state="forming", trigger=10.97, stop=10.81, **stamp_kw)
    body = _pot_body(r)
    assert body.startswith("trigger 10.97 · stop 10.81") and "close above" not in body


def test_NEGATIVE_a_building_read_keeps_not_armed_yet_even_when_stamped():
    r = read(state="forming", trigger=10.48, stop=10.42, reason="waiting for the kiss", **{BR.STAMP_KEY: BR.BODY})
    bits = _pot_body(r, kind="building").split(" · ")
    assert bits[:3] == ["waiting for the kiss", "trigger 10.48 (not armed yet)", "stop 10.42 (−0.6%)"]
    assert "close above" not in " · ".join(bits)


def test_NEGATIVE_a_stamped_armed_read_with_no_trigger_prints_no_trigger_bit():
    r = read(state="forming", trigger=10.97, stop=10.81, **{BR.STAMP_KEY: BR.BODY})
    r["trigger"], r["risk_pct"] = None, None
    assert "close above" not in _pot_body(r) and "trigger" not in _pot_body(r)


# ══ vol_dried: the 💧 ring doc and the grade's alert dict ════════════════════════════════════════════════════════
VD_DAY = date(2026, 11, 24)


def _vd_ring():
    from chart_maps.gajjala import detectors as D
    now = datetime(2026, 11, 24, 10, 31, 30, tzinfo=ET)
    st = fake_store()
    _id = ST.potential_key(VD_DAY, "ABC", "bull_flag")
    st.coll(ST.POTENTIALS).docs[_id] = {
        "_id": _id, "date": VD_DAY.isoformat(), "symbol": "ABC", "setup": "bull_flag", "first_seen_mode": "normal",
        "state_path": [{"at": PT._utc(now).isoformat(), "at_et": PT._hhmm(now), "state": "forming", "kind": "armed"}]}
    k3 = {"key": D.K3_VOL_KEY, "label": "K3 volume dried up on the pullback", "ok": True, "value": "busiest bar 40k",
          "need": "every bar at most half the run up's average"}
    r = {"setup": "bull_flag", "state": "forming", "ready": True, "base": {"bars": 2}, "criteria": [k3],
         "trigger": 10.5, "stop": 10.0, "risk_pct": 4.8, "as_of_bar_t": "2026-11-24 10:25", "frame": "5m"}
    stamp_ = (now - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M")
    frames = {"ABC": SimpleNamespace(as_of_bar_t={"5m": stamp_, "15m": stamp_}, f5=SimpleNamespace(c=[10.4]))}
    send = Spy()
    c = VD.run_step(st, {"ABC": {"bull_flag": r}}, frames, now, VD_DAY, volume={"ABC": 2_000_000}, ctx=None,
                    owner="owner@example.com", send=send, dry=False)
    return c, send, st.alerts_coll().docs[VD.claim_key(VD_DAY, "ABC", "bull_flag")]


def test_the_vol_dried_ring_doc_carries_break_on_in_body_mode_only():
    c, send, doc = _vd_ring()
    assert c["pushed"] == 1 and len(send.calls) == 1
    assert doc[BR.STAMP_KEY] == BR.BODY and BR.CLOSE_KEY not in doc
    with BR.using(BR.WICK):
        wc, wsend, wdoc = _vd_ring()
    assert wc == c and wsend.calls == send.calls                         # same gate, same push
    assert BR.STAMP_KEY not in wdoc
    assert {k: v for k, v in strip(doc).items() if k != BR.STAMP_KEY} == strip(wdoc)
    assert list(strip(wdoc)) == [k for k in strip(doc) if k != BR.STAMP_KEY]


class GradeSpy:
    def __init__(self):
        self.alerts = []

    def __call__(self, alert, bars, bounds, horizon):
        self.alerts.append(copy.deepcopy(alert))
        return {"entry": "no_entry", "outcome": None}


def _vd_doc(**kw):
    return dict({"date": VD_DAY.isoformat(), "at": "2026-11-24T15:31:30+00:00", "trigger": 10.5, "stop": 10.0,
                 "price": 10.4}, **kw)


def test_grade_row_hands_the_grader_the_rings_own_stamp(monkeypatch):
    spy = GradeSpy()
    monkeypatch.setattr(LG, "grade", spy)
    VD.grade_row(_vd_doc(**{BR.STAMP_KEY: BR.BODY}), [], None)
    VD.grade_row(_vd_doc(**{BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: 10.6}), [], None)
    a, b = spy.alerts
    assert a == {"at_utc": LG._parse_at("2026-11-24T15:31:30+00:00"), "trigger": 10.5, "stop": 10.0,
                 "plan": LG.plan_of(10.5, 10.0)[0], BR.STAMP_KEY: BR.BODY}
    assert b[BR.STAMP_KEY] == BR.BODY and b[BR.CLOSE_KEY] == 10.6 and BR.stamped(a) and BR.stamped(b)


@pytest.mark.parametrize("stamp_kw", [{}, {BR.STAMP_KEY: BR.WICK}, {BR.STAMP_KEY: None, BR.CLOSE_KEY: 10.6},
                                      {BR.CLOSE_KEY: 10.6}])
def test_NEGATIVE_an_unstamped_ring_hands_the_grader_todays_alert_dict(monkeypatch, stamp_kw):
    spy = GradeSpy()
    monkeypatch.setattr(LG, "grade", spy)
    VD.grade_row(_vd_doc(**stamp_kw), [], None)
    (a,) = spy.alerts
    assert list(a) == ["at_utc", "trigger", "stop", "plan"] and not BR.stamped(a)


# ══ loud: the 🔊 A+ event ═══════════════════════════════════════════════════════════════════════════════════════
D27 = "2026-11-27"
NOW27 = datetime(2026, 11, 27, 17, 0, tzinfo=ET)


def _claim(**kw):
    return dict({"_id": f"GG:{D27}|VESI|intraday_vcp", "date": D27, "symbol": "VESI", "setup": "intraday_vcp",
                 "state": "pushed", "kind": "gajjala_setup", "trigger": 1.4, "stop": 1.28,
                 "entry_bar_t": "2026-11-27 16:55", "frame": "5m", "claimed_at": "2026-11-27T16:56:08.863620-05:00"},
                **kw)


LEGACY_LOUD_TEXT = "broke 1.40 on the 5m bar closing 16:55 ET · stop 1.28 · UNMEASURED"
LEGACY_LOUD_SAY = "V E S I, A plus, intraday V C P, broke 1.40"


def test_feed_claim_fields_carry_both_stamp_keys_and_keep_the_old_ones():
    assert LOUD.FEED_CLAIM_FIELDS == {"symbol": 1, "setup": 1, "date": 1, "state": 1, "kind": 1, "trigger": 1,
                                      "stop": 1, "entry_bar_t": 1, "frame": 1, "claimed_at": 1,
                                      "break_on": 1, "break_close": 1}
    assert BR.STAMP_KEY in LOUD.FEED_CLAIM_FIELDS and BR.CLOSE_KEY in LOUD.FEED_CLAIM_FIELDS
    assert LOUD.FEED_TRACKER_FIELDS == {"symbol": 1, "setup": 1, "date": 1, "push.state": 1, "push.at": 1,
                                        "push.at_et": 1, "push.trigger": 1, "push.stop": 1, "push.kind_at_push": 1,
                                        "url": 1}                       # the 🧠 event has no break — unchanged


def test_a_stamped_claim_says_closed_above_in_text_and_voice():
    (ev,) = LOUD.aplus_events([_claim(**{BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: 1.45})], D27, NOW27,
                              LOUD.FEED_WINDOW_SEC)
    assert ev["text"] == "closed 1.45 above the trigger 1.40 on the 5m bar closing 16:55 ET · stop 1.28 · UNMEASURED"
    assert ev["say"] == "V E S I, A plus, intraday V C P, closed above 1.40"
    assert tuple(ev) == LOUD.EVENT_KEYS and ev["title"] == "🎯 A+ · VESI · 🌀 Intraday VCP"


@pytest.mark.parametrize("stamp_kw", [{}, {BR.STAMP_KEY: BR.BODY}, {BR.STAMP_KEY: BR.WICK, BR.CLOSE_KEY: 1.45},
                                      {BR.CLOSE_KEY: 1.45}, {BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: "x"}])
def test_NEGATIVE_an_unstamped_or_closeless_claim_keeps_todays_text_and_voice(stamp_kw):
    (ev,) = LOUD.aplus_events([_claim(**stamp_kw)], D27, NOW27, LOUD.FEED_WINDOW_SEC)
    (base,) = LOUD.aplus_events([_claim()], D27, NOW27, LOUD.FEED_WINDOW_SEC)
    assert ev["text"] == LEGACY_LOUD_TEXT and ev["say"] == LEGACY_LOUD_SAY
    assert ev == base


@pytest.mark.parametrize("state", ["shadow", "claimed", "failed", "no_target"])
def test_NEGATIVE_a_stamped_claim_that_did_not_settle_pushed_is_never_served(state):
    assert LOUD.aplus_events([_claim(state=state, **{BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: 1.45})], D27, NOW27,
                             LOUD.FEED_WINDOW_SEC) == []


def test_NEGATIVE_say_text_default_is_todays_line_and_body_only_touches_the_aplus_moment():
    assert LOUD.say_text("aplus", "VESI", "intraday_vcp", 1.4) == LEGACY_LOUD_SAY
    assert LOUD.say_text("potential", "VESI", "intraday_vcp", 1.4, body=True) == \
        LOUD.say_text("potential", "VESI", "intraday_vcp", 1.4) == "V E S I, intraday V C P potential, trigger 1.40"
    assert LOUD.say_text("aplus", "VESI", "nope", 1.4, body=True) == ""     # an unknown setup stays silent


class ProjColl(FakeColl):
    """A FakeColl whose find honours a top-level projection (the real Mongo does) — proves the stamps ride it."""

    def find(self, q=None, projection=None):
        rows = super().find(q, projection)
        if not projection:
            return rows
        keep = {k for k, v in projection.items() if v}
        return [{k: v for k, v in d.items() if k in keep or k == "_id"} for d in rows]


def _feed_store(claim):
    return fake_store(**{ST.POTENTIALS: FakeColl([]), ST.ALERTS: ProjColl([claim])})


def test_feed_serves_the_stamped_words_through_the_projection():
    out = LOUD.feed(NOW27, store=_feed_store(_claim(**{BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: 1.45})), titles=[])
    (ev,) = out["events"]
    assert out["state"] == "ok" and ev["text"].startswith("closed 1.45 above the trigger 1.40")
    assert ev["say"].endswith("closed above 1.40")


def test_NEGATIVE_without_the_two_projection_keys_the_feed_falls_back_to_todays_words(monkeypatch):
    old = {k: v for k, v in LOUD.FEED_CLAIM_FIELDS.items() if k not in (BR.STAMP_KEY, BR.CLOSE_KEY)}
    monkeypatch.setattr(LOUD, "FEED_CLAIM_FIELDS", old)
    out = LOUD.feed(NOW27, store=_feed_store(_claim(**{BR.STAMP_KEY: BR.BODY, BR.CLOSE_KEY: 1.45})), titles=[])
    (ev,) = out["events"]
    assert ev["text"] == LEGACY_LOUD_TEXT and ev["say"] == LEGACY_LOUD_SAY


def test_NEGATIVE_an_unstamped_feed_is_todays_bytes():
    out = LOUD.feed(NOW27, store=_feed_store(_claim()), titles=[])
    (ev,) = out["events"]
    assert ev["text"] == LEGACY_LOUD_TEXT and ev["say"] == LEGACY_LOUD_SAY


# ══ words: one source, no b-word, no typed copy ══════════════════════════════════════════════════════════════════
def test_NEGATIVE_the_new_words_are_typed_once_in_break_rule():
    for mod in ("alerts", "loud", "potential", "vol_dried"):
        src = (GAJ / f"{mod}.py").read_text(encoding="utf-8")
        for key in ("push_broke", "push_line", "push_risk", "loud_text", "loud_say", "pot_trigger"):
            assert BR.WORDS[key] not in src
        assert "enter on a close above it" not in src and "from the close)" not in src
        assert "b" + "ounce" not in src.lower()
        assert not __import__("re").search(r"(?<![A-Za-z_])is_body\(", src)


# ══ the legacy source-sha pins: the 🕯 edits are ADDITIVE (REFIX 2026-12-01) ═════════════════════════════════════
# Four functions under legacy sha256(inspect.getsource) pins moved ON PURPOSE (the stamp copy / the stamp spread / the
# armed trigger words). Those pins live in legacy test files no executor edits (spec §3.10 dead end): the MAIN SESSION
# re-pins them to RE_PIN_SHA below. THIS block keeps proving, after that re-pin, that undoing exactly the 🕯 edits gives
# back the bytes the legacy pins held at the tip 95202547 — and, chained into the legacy undo helpers, the older pins too.
PINNED_BEFORE_SHA = {                       # the legacy pins' values at 95202547 (pot_all PUSH_PATH_SHA / si_ssr pinned)
    "alerts.run_pass": "91d2dcaddbcf49173bdc69ce17bab001ba6ced14cc50ae035d485fee737274ee",
    "potential.run_pass": "368ae010d76697ca1cf4707fd3765754057d5ccf440044f69862dd44811a4e4c",
    "potential.compose": "21197e6b7e47e0d039869fdac0ae3e6cc2bfc8588292974779ae3a8755503d3c",
    "vol_dried.run_step": "ac3ab4eb6cdb0ae835025e55a19387c0f52c4d4ce7ee8984241d69dc4ad541b8",
}
RE_PIN_SHA = {                              # the bytes the main session pins in the legacy files (this build's sources)
    "alerts.run_pass": "1e61879e3d0b7308686ed3b0de7f4075288d2a54369e0d6ea55417a8175adffa",
    "potential.run_pass": "b686b2297825e1d15f06c0bf46a0c7c9756383fa908215b2a211afd1f427ce7f",
    "potential.compose": "1530e28f1963714ff210a728991a125ee181357f74bb40ab019b10a7970bb645",
    "vol_dried.run_step": "b87493e8f837815d6241ea5ebd9208a53101159ac07ac6dc066d9c4e880185bc",
}
_BC_EDITS = {                               # name → (the 🕯 text now, the text before) — each present EXACTLY once
    "alerts.run_pass": (
        "\n        base.update(BR.copy_stamp(r))                           # 🕯 2026-12-01 — the read's break_on / "
        "break_close (keys only when stamped)", ""),
    "potential.run_pass": (
        '"px": px_of(sym),    # 🕯 2026-12-01 — BR.stamp(): push.break_on, body-close ONLY\n'
        + " " * 49 + "**BR.stamp(), **_gl_claim(", '"px": px_of(sym), **_gl_claim('),
    "potential.compose": (
        '        armed_bit = (BR.word("pot_trigger", trigger=_px(trig)) if BR.stamped(read)     # 🕯 2026-12-01 — the '
        "read's own stamp\n                     else f\"trigger {_px(trig)}\")\n"
        '        bits = [armed_bit if trig is not None else "", stop_bit]',
        '        bits = [f"trigger {_px(trig)}" if trig is not None else "", stop_bit]'),
    "vol_dried.run_step": (
        '"need")},\n                **BR.stamp()}                                   # 🕯 2026-12-01 — break_on, '
        "body-close mode ONLY", '"need")}}'),
}


def _bc_src() -> dict:
    import inspect
    return {"alerts.run_pass": inspect.getsource(AL.run_pass), "potential.run_pass": inspect.getsource(PT.run_pass),
            "potential.compose": inspect.getsource(PT.compose), "vol_dried.run_step": inspect.getsource(VD.run_step)}


def _sha(src: str) -> str:
    return hashlib.sha256(src.encode()).hexdigest()


def undo_body_close(name: str, src: str) -> str:
    """The source with exactly the 🕯 2026-12-01 edit of `name` undone. The edit must be there ONCE."""
    now, before = _BC_EDITS[name]
    assert src.count(now) == 1, ("the 🕯 edit", name, src.count(now))
    return src.replace(now, before)


@pytest.mark.parametrize("name", sorted(_BC_EDITS))
def test_undoing_the_body_close_edit_gives_back_the_legacy_pin_exactly(name):
    assert _sha(undo_body_close(name, _bc_src()[name])) == PINNED_BEFORE_SHA[name]


@pytest.mark.parametrize("name", sorted(_BC_EDITS))
def test_the_re_pin_values_are_this_builds_sources(name):
    assert _sha(_bc_src()[name]) == RE_PIN_SHA[name]


def test_chained_into_the_legacy_undo_helpers_the_older_pins_still_reproduce():
    from tests import test_gajjala_gg_like_serve_2026_11_27 as SERVE
    from tests import test_gajjala_gg_like_suite_2026_11_27 as SUITE
    src = _bc_src()
    for name in ("alerts.run_pass", "potential.run_pass"):
        un = undo_body_close(name, src[name])
        assert _sha(SUITE.undo_loud(un)) == SUITE.PRE_LOUD_SHA[name], name
        assert _sha(SUITE.undo_gg_like(un)) == SUITE.OLD_SHA[name], name
        assert _sha(SERVE._strip_gg_like(un)) == SERVE.PRE_GG_LIKE_SHA[name], name


@pytest.mark.parametrize("name", sorted(_BC_EDITS))
def test_NEGATIVE_the_live_source_did_move_and_the_undo_only_takes_body_close_lines(name):
    src = _bc_src()[name]
    assert _sha(src) != PINNED_BEFORE_SHA[name] and RE_PIN_SHA[name] != PINNED_BEFORE_SHA[name]
    un = undo_body_close(name, src)
    now, before = _BC_EDITS[name]
    gone = [ln for ln in src.splitlines() if ln not in un.splitlines()]
    came = [ln for ln in un.splitlines() if ln not in src.splitlines()]
    head, tail = now.strip("\n").split("\n")[0].strip(), now.strip("\n").split("\n")[-1].strip()  # partial edge lines
    assert gone and all(ln.strip() and (ln.strip() in now or head in ln or tail in ln) for ln in gone), gone  # 🕯 lines only
    assert len(came) <= 1 and all(before.strip() in ln for ln in came), came           # one pre-edit line comes back
    assert any("BR." in ln for ln in gone) and "BR." not in un and "🕯" not in un


@pytest.mark.parametrize("name", sorted(_BC_EDITS))
def test_NEGATIVE_the_undo_refuses_a_source_without_the_edit_or_with_it_twice(name):
    un = undo_body_close(name, _bc_src()[name])
    with pytest.raises(AssertionError):
        undo_body_close(name, un)
    with pytest.raises(AssertionError):
        undo_body_close(name, _bc_src()[name] + _BC_EDITS[name][0])


@pytest.mark.parametrize("name, mutate", [
    ("alerts.run_pass", lambda s: s.replace("\"risk_pct\": r.get(\"risk_pct\")", "\"risk_pct\": None", 1)),
    ("alerts.run_pass", lambda s: s + "\n"),
    ("potential.run_pass", lambda s: s.replace('"at_et": _hhmm(now)', '"at_et": None', 1)),
    ("potential.compose", lambda s: s.replace("(not armed yet)", "(armed)", 1)),
    ("vol_dried.run_step", lambda s: s.replace('"kind": KIND', '"kind": None', 1)),
])
def test_NEGATIVE_any_other_moved_byte_breaks_the_undo_pin(name, mutate):
    src = _bc_src()[name]
    moved = mutate(src)
    assert moved != src
    assert _sha(undo_body_close(name, moved)) != PINNED_BEFORE_SHA[name]
