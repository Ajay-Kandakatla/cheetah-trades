"""🌙 EOD potentials — the read-only probe (spec eodpot rev 2 2026-12-02 §4 WP probe-docs).

Ajay 2026-12-02, verbatim: "Can you add a tag or make the potentials to watch list EOD automatically.. Use this space".

Pins: the probe's answer == THE engine's (`eodpot.judge` + `eodpot.select`) on a fixture, for every reading, floor off
and on; "carried by 🌆" == `eodwatch.intact_names` on the point-in-time docs minus 🚫; both volume numbers come from
`auto.volume_of` and a K11 flip (scan under, tracker over) is counted; the 🪦 step on the seat day is listed; the floor
constant is restored. NEGATIVES: the probe source writes nothing and fetches nothing; an unreadable session prints
"unreadable", never a guess.
"""
from __future__ import annotations

import inspect
import json
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import variant as V
from chart_maps.gajjala_watch import auto as AUTO
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import eodpot as EP
from chart_maps.gajjala_watch import eodwatch as EW
from scripts import gajjala_watch_eodpot_probe as P
from tests.test_gajjala_store import FakeColl

ET = ZoneInfo("America/New_York")
B = date(2026, 11, 20)             # Fri — the base session judged
S = date(2026, 11, 23)             # Mon — the seat session
BI, SI = B.isoformat(), S.isoformat()
ARMED, BUILDING = GC.POTENTIAL_KINDS[0], GC.POTENTIAL_KINDS[1]
FLOOR = C.AUTO_MIN_VOLUME
VCP, FADE, SQZ, BULL = "intraday_vcp", "horizontal_fade", "reversal_squeeze", "bull_flag"


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


def at(d, h, m):
    return datetime(d.year, d.month, d.day, h, m, tzinfo=ET).astimezone(timezone.utc).isoformat()


def step(d, h, m, state=GC.POTENTIAL_STATE, kind=BUILDING):
    return {"at": at(d, h, m), "at_et": f"{h:02d}:{m:02d}", "state": state, "kind": kind}


def trk(sym, setup, path, *, trigger=None, stop=None, vol=None, **extra):
    last = {"trigger": trigger, "stop": stop, "at": at(B, 19, 59)}
    if vol is not None:
        last["session_volume"] = vol
    return dict({"_id": ST.potential_key(B, sym, setup), "date": BI, "symbol": sym, "setup": setup,
                 "state_path": path, "last": last}, **extra)


def scan(sym, vol):
    return {"_id": f"{BI}|{sym}", "date": BI, "symbol": sym, "last": {"volume": vol}}


def fixture_docs():
    """ARMD 🌀 armed, clean plan, over the floor · BLDG ➖ building, stop == trigger, scan UNDER / tracker OVER (a K11
    flip) · BULL 🚩 armed (not a 🌆 setup) · DEAD 🎾 stopped at the end · GRAV 🎾 armed on B + a 🪦 step on S 04:01 ·
    MORN 🌀 a potential in the morning only · BRKR 🌀 armed but 🚫 · UNKV 🎾 armed, no volume anywhere."""
    pot = lambda h, m, k=BUILDING: step(B, h, m, kind=k)   # noqa: E731
    trackers = [
        trk("ARMD", VCP, [pot(15, 0), pot(19, 50, ARMED)], trigger=2.0, stop=1.8),
        trk("BLDG", FADE, [pot(19, 46)], trigger=1.0, stop=1.0, vol=FLOOR * 2),
        trk("BULL", BULL, [pot(17, 0, ARMED)], trigger=3.0, stop=2.5),
        trk("DEAD", SQZ, [pot(16, 0, ARMED), step(B, 18, 0, state="stopped", kind=None)], trigger=4.0, stop=3.0),
        trk("GRAV", SQZ, [pot(18, 30, ARMED), step(S, 4, 1, state="graveyard", kind=None)], trigger=5.0, stop=4.0,
            graveyard_on=SI),
        trk("MORN", VCP, [pot(9, 40, ARMED), step(B, 11, 0, state="invalid", kind=None)], trigger=6.0, stop=5.0),
        trk("BRKR", VCP, [pot(19, 0, ARMED)], trigger=7.0, stop=6.0),
        trk("UNKV", SQZ, [pot(19, 10, ARMED)], trigger=8.0, stop=7.0),
    ]
    scans = [scan("ARMD", FLOOR * 3), scan("BLDG", FLOOR // 10), scan("BULL", FLOOR * 2), scan("DEAD", FLOOR),
             scan("GRAV", FLOOR), scan("MORN", FLOOR), scan("BRKR", FLOOR * 5)]
    return trackers, scans


def world(*, fail=()):
    trackers, scans = fixture_docs()
    g5 = ST.GajjalaStore(colls={
        ST.SCAN: FakeColl(scans, fail="scan" in fail), ST.READS: FakeColl([]),
        ST.POTENTIALS: FakeColl(trackers, fail="trackers" in fail),
        ST.STATE: FakeColl([{"_id": ST.BROKER_STATE_ID, "added": ["BRKR"]}], fail="broker" in fail)})
    g1 = ST.GajjalaStore(colls={ST.READS: FakeColl([]), ST.POTENTIALS: FakeColl([])}, variant=V.GG1)
    return {V.GG5.key: g5, V.GG1.key: g1}


NOW = datetime(2026, 11, 23, 9, 0, tzinfo=ET)


def engine(reading, floor):
    """THE engine, called directly — what the probe must equal."""
    st = world()
    bk, _ = AUTO.broker_gate(st)
    saved = C.EODPOT_MIN_VOLUME
    C.EODPOT_MIN_VOLUME = floor
    try:
        cands, _stats, sets, si_k = EP.judge(S, stores=st, reading=reading)
        kept, skipped = EP.select(cands, bk=bk, si_k=si_k, blocked_k=set(), sets=sets)
    finally:
        C.EODPOT_MIN_VOLUME = saved
    return kept, skipped


# ── probe == engine ──────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("reading", C.EODPOT_READINGS)
@pytest.mark.parametrize("name,floor", [("off", None), ("on", FLOOR)])
def test_the_probe_is_the_engine(reading, name, floor):
    out = P.run(B, stores=world(), now=NOW)
    assert out["state"] == "ok" and (out["base"], out["seat"]) == (BI, SI)
    cell = out["readings"][reading][name]
    kept, skipped = engine(reading, floor)
    assert [r["symbol"] for r in cell["kept"]] == [c["symbol"] for c in kept]
    assert [(r["setup"], r["kind"], r["plan"], r["trigger"], r["stop"]) for r in cell["kept"]] == \
           [(c.get("setup"), c.get("kind"), c.get("plan"), c.get("trigger"), c.get("stop")) for c in kept]
    assert cell["skipped"] == {k: list(v) for k, v in skipped.items() if v}
    assert cell["floor"] == floor
    for r in cell["kept"]:
        assert r["levels_print"] == EP.shows_levels(r["kind"], r["plan"])


def test_the_built_reading_off_floor_on_the_fixture():
    cell = P.run(B, stores=world(), now=NOW)["readings"][C.EODPOT_READINGS[0]]["off"]
    syms = {r["symbol"] for r in cell["kept"]}
    assert syms == {"ARMD", "BLDG", "BULL", "GRAV", "UNKV"}
    assert "DEAD" not in syms and "MORN" not in syms                       # NEGATIVE stopped / morning-only
    assert cell["skipped"] == {"not_eligible": ["BRKR"]}                    # NEGATIVE 🚫
    by = {r["symbol"]: r for r in cell["kept"]}
    assert by["ARMD"]["levels_print"] is True
    assert by["BLDG"]["levels_print"] is False                              # building + no_risk → level-free
    assert cell["k11_flips"] == []                                          # the floor is off: nothing is under


def test_the_floor_on_counts_under_unknown_and_the_k11_flip():
    out = P.run(B, stores=world(), now=NOW)
    cell = out["readings"][C.EODPOT_READINGS[0]]["on"]
    assert "BLDG" in cell["skipped"]["under_floor"] and "UNKV" in cell["skipped"]["volume_unknown"]
    assert cell["k11_flips"] == [["BLDG", float(FLOOR // 10), float(FLOOR * 2)]]
    off = {r["symbol"]: r for r in out["readings"][C.EODPOT_READINGS[0]]["off"]["kept"]}
    assert (off["ARMD"]["scan"], off["ARMD"]["used"], off["ARMD"]["source"]) == (FLOOR * 3, FLOOR * 3,
                                                                                C.AUTO_VOLUME_SOURCES[0])
    assert (off["BLDG"]["scan"], off["BLDG"]["tracker"]) == (FLOOR // 10, FLOOR * 2)
    assert off["UNKV"]["scan"] is None and off["UNKV"]["tracker"] is None
    assert C.EODPOT_MIN_VOLUME is None                                      # restored


def test_carried_by_eod_intact_is_intact_names_on_the_point_in_time_docs_minus_broker():
    out = P.run(B, stores=world(), now=NOW)
    trackers, _ = fixture_docs()
    pit = {V.GG5.key: [dict(d, state_path=EP.own_path(d, BI)) for d in trackers if d.get("graveyard_on") != BI]}
    want = {k for k in EW.intact_names(pit)[0] if k != CO.fold("BRKR")}
    assert set(out["carried_by_eod_intact"]) == want == {"ARMD", "BLDG", "GRAV", "UNKV"}
    cell = out["readings"][C.EODPOT_READINGS[0]]["off"]
    assert cell["not_carried"] == ["BULL"]                                 # 🚩 is not a 🌆 setup
    # NEGATIVE: the RAW last step (the 🪦 on S) would drop GRAV from 🌆 — the probe reads the own path
    assert CO.fold("GRAV") not in EW.intact_names({V.GG5.key: trackers})[0]


def test_the_graveyard_step_on_the_seat_day_is_listed():
    out = P.run(B, stores=world(), now=NOW)
    assert out["graveyard_on_seat_day"] == [{"symbol": "GRAV", "setup": SQZ, "at_et": "04:01"}]
    assert out["seat_day_started"] is True
    early = P.run(B, stores=world(), now=datetime(2026, 11, 20, 20, 30, tzinfo=ET))
    assert early["seat_day_started"] is False


def test_the_printout_names_every_cell(capsys):
    P._print(P.run(B, stores=world(), now=NOW))
    txt = capsys.readouterr().out
    for reading in C.EODPOT_READINGS:
        assert f"{reading:12s} floor off" in txt and f"{reading:12s} floor on " in txt
    assert "GRAV@04:01" in txt and "skipped not_eligible: BRKR" in txt


# ── NEGATIVES ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_the_probe_source_writes_nothing_and_fetches_nothing():
    src = inspect.getsource(P)
    for bad in ("update_one", "update_many", "insert", "delete", "replace_one", "_cas(", "requests", "httpx",
                "urllib", "EP.step", "EP.dismiss", "send("):
        assert bad not in src, bad
    assert "EP.judge(" in src and "EP.select(" in src and "EW.intact_names(" in src
    for own in ("def own_path", "def cut_kind", "def qualifies", "def candidates", "def select", "def judge",
                "def intact_names", "live_kind("):
        assert own not in src, own                                         # nothing re-implemented


def test_NEGATIVE_the_probe_writes_no_doc():
    st = world()
    before = {k: json.dumps(st[V.GG5.key].coll(k).docs, default=str, sort_keys=True)
              for k in (ST.SCAN, ST.POTENTIALS, ST.STATE)}
    P.run(B, stores=st, now=NOW)
    after = {k: json.dumps(st[V.GG5.key].coll(k).docs, default=str, sort_keys=True) for k in before}
    assert after == before


def test_NEGATIVE_unreadable_trackers_print_unreadable(capsys):
    out = P.run(B, stores=world(fail=("trackers",)), now=NOW)
    assert out["state"] == P.UNREADABLE
    assert all(c["state"] == P.UNREADABLE for cells in out["readings"].values() for c in cells.values())
    assert "carried_by_eod_intact" not in out and "graveyard_on_seat_day" not in out    # never a guess
    P._print(out)
    assert P.UNREADABLE in capsys.readouterr().out


def test_NEGATIVE_an_unreadable_broker_list_prints_unreadable():
    out = P.run(B, stores=world(fail=("broker",)), now=NOW)
    assert (out["state"], out["why"]) == (P.UNREADABLE, "broker list") and "readings" not in out


@pytest.mark.parametrize("junk", ["x", "", None, 5, "2026-13-40"])
def test_NEGATIVE_junk_base_is_unreadable_never_a_raise(junk, capsys):
    out = P.run(junk, stores=world(), now=NOW)
    assert out["state"] == P.UNREADABLE
    P._print(out)
    assert P.UNREADABLE in capsys.readouterr().out


def test_NEGATIVE_a_closed_day_is_unreadable():
    out = P.run(date(2026, 11, 26), stores=world(), now=NOW)              # Thanksgiving
    assert (out["state"], out["why"]) == (P.UNREADABLE, "not a market session")


def test_the_floor_constant_is_restored_even_when_the_judge_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(EP, "judge", boom)
    with pytest.raises(RuntimeError):
        P.run(B, stores=world(), now=NOW)
    assert C.EODPOT_MIN_VOLUME is None
    assert AUTO._tracker_docs.__name__ == "_tracker_docs"                  # the capture wrapper is undone


def test_main_json_round_trips(monkeypatch, capsys):
    monkeypatch.setattr(AUTO, "_default_stores", lambda: world())
    assert P.main([BI, "x", "--json"]) == 0
    outs = json.loads(capsys.readouterr().out)
    assert [o["state"] for o in outs] == ["ok", P.UNREADABLE]


def test_the_floor_on_value_is_the_k11_constant_by_name():
    src = inspect.getsource(P)
    assert "C.AUTO_MIN_VOLUME" in src and not re.search(r"\b1_?000_?000\b", src)


DOC = __import__("pathlib").Path(__file__).resolve().parents[2] / "docs" / "gajjala" / "watch_eod_potentials_2026_12_02.md"
PLACEHOLDER = re.compile(r"__[A-Z0-9_]+__")


def _counts_table(text):
    return [ln for ln in text.splitlines() if ln.startswith("| ") and re.match(r"\| (\*\*)?\d", ln)]


def test_the_doc_holds_no_placeholder_and_a_dated_counts_table():
    text = DOC.read_text(encoding="utf-8")
    assert not PLACEHOLDER.findall(text)
    assert re.search(r"\*\*As of 2026-12-0[23] \d\d:\d\d ET\*\*", text)
    rows = _counts_table(text)
    assert any(r.startswith("| 12-02") for r in rows)
    assert any(r.startswith("| **11 sessions") for r in rows)
    assert "PARTIAL" not in "\n".join(rows)                              # filled after 20:05 ET: no partial row left


def test_NEGATIVE_the_placeholder_check_catches_an_unfilled_doc():
    stub = "intro\n\n__TABLE_ASOF__\n\n| 12-01 | 88 / 69 | 0 |\n__ROW_1202__\n__TOTALS__\n"
    assert PLACEHOLDER.findall(stub) == ["__TABLE_ASOF__", "__ROW_1202__", "__TOTALS__"]
    assert not any(r.startswith("| 12-02") for r in _counts_table(stub))
    assert not PLACEHOLDER.findall("`__init__` is lower case and not a placeholder")
