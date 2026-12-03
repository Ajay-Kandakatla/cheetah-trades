"""📋 All strategies — ONE row per name, a timestamped trail (SPEC allone REV 2 §3.1–§3.3, WP be-names, tests 1–20).

Ajay 2026-12-03 ~13:45–13:55 ET, verbatim: "Where there are repeats here consolidate them" · "Show all tags and time
stamps" · "Like it was in Bull, then in EMA then in Horizintal Fade and then Tennis ball and such but just need one with
time stamp.. Its burying others". REVERSES the 2026-11-13 call "a name can show twice".

all_table.names_block serves a per-NAME `names` block beside the unchanged per-card `rows`: the lead per served order
(the name's FIRST card in it — critique C6), the three name positions, and one trail of every setup the name was on
today, built from the 🧭 stages engine (stages.py) over the tracker docs + rang A+ entries tab.build already holds, plus
the card's break bar. A clock only beside the thing it clocks (C1); an arrow only between two stored first-seen clocks,
strictly rising (C2); no union of another card's 🟢 / 💧 (C5); a joined doc gives no first-seen clock (C7).
DISPLAY ONLY. NEGATIVES are mandatory (Rule #6).
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest

from chart_maps.gajjala import all_table as TBL
from chart_maps.gajjala import constants as GC
from chart_maps.gajjala import entry_marks as EM
from chart_maps.gajjala import potential as PT
from chart_maps.gajjala import stages as SG
from chart_maps.gajjala import store as ST
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala import variant as V
from tests.test_gajjala_all_table_2026_11_13 import (_get, _twenty, block_of, board, fake_tile, flag, scan, store,
                                                     t1_docs, table)
from tests.test_gajjala_tab import NOW, R, S, read_doc, utc

BF, KF, HF, VC, RS = "bull_flag", "kiss_fly", "horizontal_fade", "intraday_vcp", "reversal_squeeze"
POT, ARMED, BUILDING = GC.POTENTIAL_STATE, GC.POTENTIAL_KINDS[0], GC.POTENTIAL_KINDS[1]
ISO = S.isoformat()
B_WORD = re.compile("b" + "ounc", re.I)
DIGIT = re.compile(r"\d")
FIX = Path(__file__).resolve().parent / "fixtures" / "gajjala"
BOARDS = (FIX / "gg5_board_2026_10_27.json", FIX / "gg5_board_body_close_2026_12_01.json")


@pytest.fixture(autouse=True)
def _no_override(monkeypatch):
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


# ── helpers ──────────────────────────────────────────────────────────────────────────────────────────────────────
def row(sym, setup, rank, *, state="forming", kind=None, near=None, vol=None, in_watch=True, entry_plan=False,
        vol_dried=None, rvol=None, word=None):
    """A served row as block() leaves it (the keys names_block reads)."""
    emoji, label = GT.SUB_META[setup]
    return {"symbol": sym, "setup": setup, "state": state, "kind": kind, "rank": rank,
            "near_rank": near if near is not None else rank, "vol_rank": vol if vol is not None else rank,
            "in_watch": in_watch, "entry_plan": entry_plan, "vol_dried": vol_dried, "rvol_text": rvol,
            "category_text": f"{emoji} {label} · {word or PT.state_word(state, kind)}",
            "plan_text": "trigger 4.12 · stop 3.95 · risk 4.1%", "dist_text": "+1.0%",
            "card_href": PT.deep_link(sym, setup, None)}


def trk(sym, setup, path, *, mode="normal", day=S):
    """A 🧠 tracker doc: path = [(at_et, state, kind)]."""
    return {"_id": ST.potential_key(day, sym, setup), "date": day.isoformat(), "symbol": sym, "setup": setup,
            "first_seen_mode": mode,
            "state_path": [{"at": None, "at_et": at, "state": st, "kind": k, "bar_t": None} for at, st, k in path]}


def names(rows, *, docs=(), entries=None, reads=None, clock=True, all_rows=None, session=S):
    trackers = {(d["symbol"].upper(), d["setup"]): d for d in docs}
    return TBL.names_block(rows, all_rows if all_rows is not None else rows, reads_by=reads or {}, trackers=trackers,
                           entries=entries, session=session, clock=clock, cad_min=5)


def one(rows, **kw):
    b = names(rows, **kw)
    assert len(b["rows"]) == 1, b["rows"]
    return b["rows"][0]


def step(nm, setup):
    return next(s for s in nm["trail"] if s["setup"] == setup)


def strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for k, v in o.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from strings(v)


def keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from keys(v)


def multi_docs():
    """T1's names, three of them on a second setup (A1 +💋, H1 +🚩, K2 +➖)."""
    docs = t1_docs()
    by = {d["symbol"]: d for d in docs}
    by["A1"]["setups"][KF] = R(KF, "forming", base={"bars": 0})
    by["H1"]["setups"][BF] = R(BF, "forming", base={"bars": 0})
    by["K2"]["setups"][HF] = R(HF, "forming", base={"bars": 0})
    return docs


# ── 1 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_01_one_card_name_with_no_stored_time_has_no_trail():
    t = table(store([read_doc("ONE", {BF: R(BF, "forming", base={"bars": 0})})]))
    nb = t["names"]
    assert t["names_fault_text"] is None and nb["n"] == 1 and nb["cards_n"] == 1
    nm = nb["rows"][0]
    assert nm["symbol"] == "ONE" and nm["cards_n"] == 1
    assert nm["lead"] == {"rank": BF, "near_rank": BF, "vol_rank": BF}
    assert nm["trail"] == [] and nm["trail_text"] is None and nm["trail_prefix"] is None
    assert nb["count_text"] == "1 name · 1 card"


# ── 2 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_02_three_brain_cards_one_row_arrow_chain_in_first_seen_order():
    rows = [row("TRI", BF, 1, kind=ARMED), row("TRI", KF, 2, kind=ARMED), row("TRI", HF, 3, kind=BUILDING)]
    docs = [trk("TRI", BF, [("09:42", POT, ARMED)]), trk("TRI", KF, [("10:15", POT, ARMED)]),
            trk("TRI", HF, [("11:30", POT, BUILDING)])]
    nm = one(rows, docs=docs)
    assert nm["cards_n"] == 3 and [s["setup"] for s in nm["trail"]] == [BF, KF, HF]
    assert [s["sep"] for s in nm["trail"]] == [None, SG.TAG_SEP, SG.TAG_SEP]
    assert nm["trail_text"] == "🚩 09:42 🧠 → 💋 10:15 🧠 → ➖ 11:30 🧠"
    assert all(s["at_src"] == TBL.TRAIL_SRC[0] for s in nm["trail"])


# ── 3 [C2] ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_03_NEGATIVE_his_INV_three_untimed_cards_no_arrow_no_clock():
    doc = read_doc("INV", {BF: R(BF, "forming", base={"bars": 0}), KF: R(KF, "forming", base={"bars": 0}),
                           HF: R(HF, "forming", base={"bars": 0})})
    t = table(store([doc]))
    assert len(t["rows"]) == 3                                                     # the per-card rows stay three
    nm = t["names"]["rows"][0]
    assert len(t["names"]["rows"]) == 1 and nm["cards_n"] == 3
    assert [s["setup"] for s in nm["trail"]] == [s for s in GC.SETUPS if s in (BF, KF, HF)]
    assert all(s["at_et"] is None and s["mark_at"] is None and s["at_src"] is None for s in nm["trail"])
    assert not any(DIGIT.search(s["text"]) for s in nm["trail"])
    assert [s["sep"] for s in nm["trail"]] == [None, SG.STEP_SEP, SG.STEP_SEP]
    assert SG.TAG_SEP not in nm["trail_text"]


# ── 4 [C2] ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _mixed(entry_bar_t=None, base=None):
    rows = [row("MIX", HF, 1, kind=ARMED), row("MIX", BF, 2, state="partial"), row("MIX", KF, 3)]
    read_b = {"setup": BF, "state": "partial", "entry_bar_t": entry_bar_t, "base": base}
    reads = {"MIX": {"setups": {BF: read_b, HF: {"state": POT}, KF: {"state": "forming"}}}}
    return one(rows, docs=[trk("MIX", HF, [("09:40", POT, ARMED)])], reads=reads)


def test_04_chain_first_then_the_break_bar_then_the_untimed():
    nm = _mixed(entry_bar_t=f"{ISO} 09:20")
    assert [s["setup"] for s in nm["trail"]] == [HF, BF, KF]                       # chain first though 09:20 < 09:40
    assert [s["sep"] for s in nm["trail"]] == [None, SG.STEP_SEP, SG.STEP_SEP]
    b = step(nm, BF)
    assert b["text"] == "🚩 " + TBL.TRAIL_BREAK_SHORT.format(at="09:20") and b["at_src"] == TBL.TRAIL_SRC[1]
    assert b["at_et"] == "09:20" and TBL.TRAIL_BREAK_WORD.format(at="09:20") in b["title"]
    assert step(nm, KF)["at_src"] is None and step(nm, KF)["text"] == "💋"


def test_04_NEGATIVE_a_break_bar_of_another_day_or_the_base_start_is_untimed():
    for nm in (_mixed(entry_bar_t="2026-10-12 09:20"), _mixed(base={"bars": 3, "from_t": f"{ISO} 09:05"})):
        b = step(nm, BF)
        assert b["at_src"] is None and b["at_et"] is None and b["text"] == "🚩"
        assert "09:05" not in json.dumps(nm, ensure_ascii=False) and "09:20" not in json.dumps(nm, ensure_ascii=False)
        assert TBL.TRAIL_NO_TIME in b["title"]


# ── 5 [C2] ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_05_a_tie_gets_no_arrow_a_strictly_later_clock_does():
    rows = [row("TIE", BF, 1, kind=ARMED), row("TIE", KF, 2, kind=ARMED), row("TIE", HF, 3, kind=ARMED)]
    docs = [trk("TIE", BF, [("10:00", POT, ARMED)]), trk("TIE", KF, [("10:00", POT, ARMED)]),
            trk("TIE", HF, [("10:30", POT, ARMED)])]
    nm = one(rows, docs=docs)
    assert [s["setup"] for s in nm["trail"]] == [BF, KF, HF]
    assert [s["sep"] for s in nm["trail"]] == [None, SG.STEP_SEP, SG.TAG_SEP]


# ── 6 [C1] ───────────────────────────────────────────────────────────────────────────────────────────────────────
BYAH_PATH = [("09:51", POT, ARMED), ("10:16", "partial", None), ("10:36", "triggered", None), ("13:31", "stopped", None)]


def test_06_a_state_mark_carries_its_own_clock_never_the_first_one():
    rows = [row("BYAH", RS, 1, state="stopped"), row("BYAH", HF, 2, kind=BUILDING)]
    docs = [trk("BYAH", RS, BYAH_PATH), trk("BYAH", HF, [("13:46", POT, BUILDING)])]
    nm = one(rows, docs=docs)
    s = step(nm, RS)
    assert s["text"] == "🎾 09:51 (stopped 13:31)" and s["mark_at"] == "13:31" and s["mark"] == "stopped"
    assert step(nm, HF)["text"] == "➖ 13:46 🧠"
    assert nm["trail_text"] == "🎾 09:51 (stopped 13:31) → ➖ 13:46 🧠"
    assert not [x for x in strings(nm) if "09:51 stopped" in x]                    # the C1 mis-pair is in NO string


def test_06_an_aplus_path_and_a_rang_aplus():
    nm = one([row("AP", BF, 1, state="aplus"), row("AP", KF, 2)],
             docs=[trk("AP", BF, [("09:40", POT, ARMED), ("10:05", "aplus", None)])])
    assert step(nm, BF)["text"] == "🚩 09:40 (🎯 A+ 10:05)"
    nm = one([row("AR", BF, 1, state="aplus"), row("AR", KF, 2)], entries={(ISO, "AR", BF): "10:05"})
    assert step(nm, BF)["text"] == "🚩 10:05 🎯 A+" and step(nm, BF)["mark_at"] == "10:05"


def test_06_partial_and_invalid_leave_the_face():
    for st in ("partial", "invalid"):
        nm = one([row("PI", KF, 1, state=st), row("PI", HF, 2)], docs=[trk("PI", KF, [("09:40", POT, ARMED)])])
        s = step(nm, KF)
        assert s["text"] == "💋 09:40" and s["mark"] is None
        assert st not in s["text"] and PT.state_word(st, None) in s["title"]


def test_06_NEGATIVE_no_stored_stop_clock_is_never_invented_and_no_entries_no_aplus_clock():
    nm = one([row("NS", RS, 1, state="stopped"), row("NS", HF, 2)],
             docs=[trk("NS", RS, [("09:51", POT, ARMED), ("10:36", "triggered", None)])])
    s = step(nm, RS)
    assert s["text"] == "🎾 09:51 (stopped)" and s["mark_at"] is None
    nm = one([row("NE", BF, 1, state="aplus"), row("NE", HF, 2)], entries=None)
    s = step(nm, BF)
    assert s["text"] == "🚩 🎯 A+" and s["at_et"] is None and s["mark_at"] is None and not DIGIT.search(s["text"])


# ── 7 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_07_the_stage_clock_wins_over_the_break_bar():
    reads = {"SW": {"setups": {BF: {"state": "aplus", "entry_bar_t": f"{ISO} 10:05"}}}}
    nm = one([row("SW", BF, 1, state="aplus"), row("SW", KF, 2)], docs=[trk("SW", BF, [("09:40", POT, ARMED)])],
             reads=reads)
    s = step(nm, BF)
    assert s["at_src"] == TBL.TRAIL_SRC[0] and s["at_et"] == "09:40"
    assert TBL.TRAIL_BREAK_SHORT.split()[0] not in s["text"]
    assert TBL.TRAIL_BREAK_WORD.format(at="10:05") in s["title"]


# ── 8 [C7] ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_08_a_joined_doc_gives_no_first_seen_clock_and_is_never_mutated():
    doc = trk("JN", BF, [("11:02", POT, ARMED), ("11:30", "triggered", None)], mode=PT.FIRST_SEEN_MODES[1])
    before = copy.deepcopy(doc)
    nm = one([row("JN", BF, 1, state="triggered")], docs=[doc])
    s = step(nm, BF)
    assert s["at_src"] != TBL.TRAIL_SRC[0] and "triggered 11:30" in s["text"]
    assert not [x for x in strings(nm) if "11:02" in x]
    assert TBL.TRAIL_JOINED in s["title"]
    assert doc == before
    got, joined = TBL._trail_doc(doc)
    assert joined is True and got is not doc and got["state_path"][0]["at_et"] is None and doc == before


def test_08_NEGATIVE_a_normal_doc_keeps_its_first_clock():
    doc = trk("NM", BF, [("11:02", POT, ARMED), ("11:30", "triggered", None)], mode=PT.FIRST_SEEN_MODES[0])
    nm = one([row("NM", BF, 1, state="triggered")], docs=[doc])
    assert step(nm, BF)["text"] == "🚩 11:02 (triggered 11:30)"
    assert TBL._trail_doc(doc) == (doc, False) and TBL._trail_doc(None) == (None, False)


# ── 9 ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_09_a_setup_with_no_card_now_rides_dim():
    docs = [trk("GN", BF, [("09:42", POT, ARMED)]), trk("GN", RS, [("09:30", POT, ARMED), ("10:00", "stopped", None)])]
    nm = one([row("GN", BF, 1, kind=ARMED)], docs=docs, reads={"GN": {"setups": {RS: {"state": "stopped"}}}})
    s = step(nm, RS)
    assert s["carded"] is False and s["card_href"] is None and s["tags_text"] is None
    assert s["title"].endswith(TBL.TRAIL_GONE) and s["state"] == "stopped"
    assert s["text"] == "🎾 09:30 (stopped 10:00)" and nm["cards_n"] == 1
    assert step(nm, BF)["carded"] is True


def test_09_NEGATIVE_a_symbol_with_tracker_docs_but_no_card_is_not_a_name():
    b = names([row("CARD", BF, 1)], docs=[trk("NOCARD", BF, [("09:42", POT, ARMED)])])
    assert [n["symbol"] for n in b["rows"]] == ["CARD"] and b["more_n"] == 0


# ── 10 ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_10_a_closed_day_shows_the_date_once_and_no_clock():
    rows = [row("CL", KF, 1, kind=ARMED), row("CL", BF, 2, kind=ARMED), row("CL", HF, 3, state="partial")]
    docs = [trk("CL", BF, [("09:40", POT, ARMED)]), trk("CL", KF, [("10:15", POT, ARMED)])]
    reads = {"CL": {"setups": {HF: {"state": "partial", "entry_bar_t": f"{ISO} 09:20"}}}}
    nm = one(rows, docs=docs, reads=reads, clock=False)
    assert [s["setup"] for s in nm["trail"]] == [BF, KF, HF]                       # the stored chain order kept
    assert [s["sep"] for s in nm["trail"]] == [None, SG.TAG_SEP, SG.STEP_SEP]      # an arrow only stage → stage
    assert all(s["at_et"] is None and s["mark_at"] is None for s in nm["trail"])
    assert not any(DIGIT.search(s["text"]) for s in nm["trail"])
    assert step(nm, HF)["at_src"] is None                                         # the break bar unused
    assert nm["trail_prefix"] == SG.day_label(S) + ": " and nm["trail_text"].startswith(nm["trail_prefix"])
    assert not DIGIT.search(nm["trail_text"][len(nm["trail_prefix"]):])


# ── 11 [C6] ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_11_lead_per_order_is_the_names_first_card_in_it():
    rows = [row("AUID", VC, 1, near=2, vol=1), row("ZZZ", BF, 2, near=3, vol=2),
            row("AUID", KF, 3, state="partial", near=1, vol=3)]
    b = names(rows)
    au = next(n for n in b["rows"] if n["symbol"] == "AUID")
    assert au["lead"] == {"rank": VC, "near_rank": KF, "vol_rank": VC}
    assert au["lead"]["vol_rank"] == au["lead"]["rank"]
    nm = one([row("AA", BF, 1, state="aplus", near=2), row("AA", HF, 2, kind=ARMED, near=1)],
             docs=[trk("AA", BF, [("09:40", POT, ARMED), ("10:05", "aplus", None)])])
    assert nm["lead"]["near_rank"] == HF and nm["lead"]["rank"] == BF
    assert TBL.TRAIL_MARKS["aplus"] in step(nm, BF)["text"]


def test_11_positions_are_a_permutation_in_the_order_of_each_names_first_card():
    t = table(store(multi_docs()))
    nb = t["names"]
    by_sym: dict = {}
    for r in t["rows"]:
        by_sym.setdefault(r["symbol"], []).append(r)
    n = len(nb["rows"])
    assert n == len(by_sym) and nb["cards_n"] == len(t["rows"])
    for rk in ("rank", "near_rank", "vol_rank"):
        assert sorted(nm[rk] for nm in nb["rows"]) == list(range(1, n + 1))
        want = sorted(by_sym, key=lambda s: min(r[rk] for r in by_sym[s]))
        assert [nm["symbol"] for nm in sorted(nb["rows"], key=lambda x: x[rk])] == want
        for nm in nb["rows"]:
            first = min(by_sym[nm["symbol"]], key=lambda r: r[rk])
            assert nm["lead"][rk] == first["setup"]
    assert [nm["symbol"] for nm in nb["rows"]] == list(dict.fromkeys(r["symbol"] for r in t["rows"]))   # GG order


def test_11_NEGATIVE_over_T1_and_its_multi_card_twin_the_vol_lead_is_gg_lead():
    for docs in (t1_docs(), multi_docs()):
        nb = table(store(docs))["names"]
        assert not [nm["symbol"] for nm in nb["rows"] if nm["lead"]["vol_rank"] != nm["lead"]["rank"]]


# ── 12 🚫 ────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_12_a_flagged_name_is_last_under_vol_and_near_and_last_in_its_tier_under_gg():
    t = table(flag(store(multi_docs()), "A1"))
    nb = t["names"]
    a1 = next(nm for nm in nb["rows"] if nm["symbol"] == "A1")
    assert a1["vol_rank"] == nb["n"] and a1["near_rank"] == nb["n"]
    tier = {nm["symbol"]: next(r["tier"] for r in t["rows"] if r["symbol"] == nm["symbol"]
                               and r["setup"] == nm["lead"]["rank"]) for nm in nb["rows"]}
    same = [nm for nm in nb["rows"] if tier[nm["symbol"]] == tier["A1"]]
    assert len(same) > 1 and max(same, key=lambda x: x["rank"])["symbol"] == "A1"


def test_12_NEGATIVE_the_name_set_is_the_same_with_and_without_flags():
    plain = table(store(multi_docs()))["names"]
    flagged = table(flag(store(multi_docs()), "A1", "K3"))["names"]
    assert {n["symbol"] for n in plain["rows"]} == {n["symbol"] for n in flagged["rows"]}
    assert plain["cards_n"] == flagged["cards_n"] and plain["n"] == flagged["n"]


# ── 13 GG's 18 ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_13_the_first_18_names_are_in_watch():
    t = table(_twenty())
    nb = t["names"]
    assert nb["n"] == 20 and nb["cards_n"] == 21
    assert sum(nm["in_watch"] for nm in nb["rows"]) == GC.GG_WATCH_N == 18
    by_rank = {nm["rank"]: nm for nm in nb["rows"]}
    assert by_rank[18]["in_watch"] is True and by_rank[19]["in_watch"] is False
    assert nb["watch_text"] == TBL.WATCH_NAMES_TEXT.format(n=GC.GG_WATCH_N) and "listed twice" not in nb["watch_text"]
    assert "(19 rows;" in t["watch"]["text"]                                       # NEGATIVE: the legacy words stay


# ── 14 the cut ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_14_a_name_inside_the_cut_is_listed_whole_one_wholly_past_it_is_counted():
    first, last = GC.TABLE_SETUP_ORDER[0], GC.TABLE_SETUP_ORDER[-1]
    fill = [f"C{i:03d}" for i in range(GC.TILE_LIMIT_MAX - 1)]
    per = {first: [fake_tile(s, first) for s in ["XIN"] + fill], last: [fake_tile(s, last) for s in ("YOUT", "ZOUT", "XIN")]}
    reads: dict = {}
    for setup, tiles in per.items():
        for tl in tiles:
            reads.setdefault(tl["symbol"], {"symbol": tl["symbol"], "setups": {}})["setups"][setup] = {
                "setup": setup, "state": "forming"}
    b = TBL.block(per, [], reads_by=reads, flags=frozenset(), sess={"label": "today"}, in_window=True, now=NOW,
                  v=None, scan_row=lambda s: {}, cad_min=5)
    assert b["n"] == GC.TILE_LIMIT_MAX + 3 and b["more_n"] == 3                    # NEGATIVE: legacy unchanged
    assert b["more_text"] == TBL.MORE_TEXT.format(n=3, cap=GC.TILE_LIMIT_MAX)
    nb = b["names"]
    xin = next(nm for nm in nb["rows"] if nm["symbol"] == "XIN")
    assert xin["cards_n"] == 2
    cut = step(xin, last)
    assert cut["carded"] is True and cut["card_href"] == PT.deep_link("XIN", last, None)
    assert {"YOUT", "ZOUT"}.isdisjoint(nm["symbol"] for nm in nb["rows"])
    assert nb["more_n"] == 2 and nb["more_cards_n"] == 2 and nb["n"] == GC.TILE_LIMIT_MAX
    assert nb["cards_n"] == GC.TILE_LIMIT_MAX + 1
    assert nb["more_text"] == TBL.NAMES_MORE_TEXT.format(names="2 names", cards="2 cards", cap=GC.TILE_LIMIT_MAX)


def test_14_NEGATIVE_no_cut_no_more_text():
    b = block_of(["P1", "P2", "P3"])
    assert b["more_text"] is None and b["names"]["more_text"] is None and b["names"]["more_n"] == 0
    assert b["names"]["count_text"] == "3 names · 3 cards"


# ── 15 [C5] ──────────────────────────────────────────────────────────────────────────────────────────────────────
def test_15_a_non_lead_cards_tags_ride_its_own_step_never_the_lead():
    lead = row("TG", BF, 1, state="triggered", entry_plan=False)
    rows = [lead, row("TG", KF, 2, kind=ARMED, entry_plan=True, rvol="rel vol 3.1×"),
            row("TG", HF, 3, vol_dried=GT.VOL_DRIED_TEXT)]
    nm = one(rows)
    assert step(nm, KF)["tags_text"] == TBL.TRAIL_TAGS[0] and step(nm, HF)["tags_text"] == TBL.TRAIL_TAGS[1]
    assert step(nm, BF)["tags_text"] is None
    assert "union" not in nm and "union" not in set(keys(nm))
    assert lead["entry_plan"] is False                                            # the lead row's own 🟢 never set
    assert nm["rvol_text"] == "rel vol 3.1×"


def test_15_NEGATIVE_no_tag_served_no_tag_text():
    nm = one([row("NT", BF, 1), row("NT", KF, 2)])
    assert all(s["tags_text"] is None for s in nm["trail"]) and nm["rvol_text"] is None


# ── 16 words ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_16_words_are_built_from_their_sources():
    want = {"potential": SG.STAGE_WORDS["potential"].split()[0], **{s: SG.STAGE_WORDS[s] for s in SG.MILESTONE_STATES}}
    assert TBL.TRAIL_MARKS == want and len(TBL.TRAIL_MARKS) == 4
    assert not {"partial", "invalid"} & set(TBL.TRAIL_MARKS) and not {"partial", "invalid"} & set(TBL.TRAIL_MARKS.values())
    assert TBL.TRAIL_BREAK_SHORT == TBL.TRAIL_BREAK_WORD.split(" on ")[0] + " {at}"
    assert TBL.TRAIL_TAGS == (EM.GREEN_HEAD.split()[0], GT.VOL_DRIED_TEXT.split()[0])
    src = (Path(TBL.__file__)).read_text(encoding="utf-8")
    assert ("bars5_" + "prior") not in src


def test_16_NEGATIVE_served_separators_and_no_banned_word():
    blocks = [table(store(multi_docs()))["names"], _mixed(entry_bar_t=f"{ISO} 09:20"),
              one([row("BYAH", RS, 1, state="stopped"), row("BYAH", HF, 2, kind=BUILDING)],
                  docs=[trk("BYAH", RS, BYAH_PATH), trk("BYAH", HF, [("13:46", POT, BUILDING)])])]
    seps = {s["sep"] for b in blocks for nm in (b.get("rows") or [b]) for s in nm["trail"]}
    assert seps <= {None, SG.TAG_SEP, SG.STEP_SEP} and SG.TAG_SEP in seps and SG.STEP_SEP in seps
    assert not [x for b in blocks for x in strings(b) if B_WORD.search(x)]


def test_16_NEGATIVE_the_1_minute_build_holds_no_5_minute_word(monkeypatch):
    from tests.test_gajjala_1m_page_2026_10_27 import BANNED
    monkeypatch.setattr(GC, "GAJJALA_1M_ENABLED", True)
    nb = board(store(multi_docs()), variant=V.GG1)["table"]["names"]
    assert nb["rows"] and not [(w, x) for x in strings(nb) for w in BANNED if w in x]
    assert "1-minute pass" in nb["trail_title"]


# ── 17 fault ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_17_a_raising_names_block_serves_the_fault_and_every_row(monkeypatch):
    good = table(store(t1_docs()))

    def boom(*a, **k):
        raise RuntimeError("names fold failed")
    monkeypatch.setattr(TBL, "names_block", boom)
    t = table(store(t1_docs()))
    assert t["names"] is None and t["names_fault_text"] == TBL.NAMES_FAULT_TEXT
    assert t["rows"] == good["rows"] and good["names_fault_text"] is None


# ── 18 purity ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_18_pure_json_safe_no_private_key_no_owner_word():
    rows = [row("PU", RS, 1, state="stopped"), row("PU", HF, 2, kind=BUILDING, vol_dried=GT.VOL_DRIED_TEXT)]
    docs = [trk("PU", RS, BYAH_PATH)]
    before, docs_before = copy.deepcopy(rows), copy.deepcopy(docs)
    nb = names(rows, docs=docs)
    assert rows == before and docs == docs_before
    json.dumps(nb, allow_nan=False)
    assert not [k for k in keys(nb) if str(k).startswith("_")]
    own = board(flag(store(multi_docs()), "A1"), owner=True)["table"]["names"]
    other = board(flag(store(multi_docs()), "A1"), owner=False)["table"]["names"]
    assert own == other


# ── 19 wiring ────────────────────────────────────────────────────────────────────────────────────────────────────
def _wired_store():
    docs = [read_doc("ARM", {BF: R(BF, "forming", ready=True, base={"bars": 2})})]
    stp = {"at": utc(10, 21).isoformat(), "at_et": "10:21", "state": POT, "kind": ARMED, "bar_t": None}
    t = {"_id": ST.potential_key(S, "ARM", BF), "date": ISO, "symbol": "ARM", "setup": BF, "first_seen": utc(10, 21),
         "first_seen_et": "10:21", "first_seen_mode": PT.FIRST_SEEN_MODES[0], "state_path": [stp]}
    return store(docs, trackers=[t])


def test_19_the_tracker_clock_reaches_the_step_end_to_end():
    nm = table(_wired_store())["names"]["rows"][0]
    s = nm["trail"][0]
    assert nm["symbol"] == "ARM" and s["at_et"] == "10:21" and s["at_src"] == TBL.TRAIL_SRC[0]
    assert nm["trail_text"] == "🚩 10:21 🧠"


def test_19_NEGATIVE_the_route_limit_never_cuts_the_names(monkeypatch):
    body = _get(monkeypatch, store(multi_docs()), limit=1)
    t = body["table"]
    assert t["names"]["n"] == len({r["symbol"] for r in t["rows"]}) and t["names"]["cards_n"] == len(t["rows"]) > 1


# ── 20 goldens ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("path", BOARDS, ids=lambda p: p.name)
def test_20_both_board_goldens_serve_the_names_block(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    for mode in ("live", "shadow"):
        t = doc[mode]["all_strategies"]["table"]
        nb = t["names"]
        assert t["names_fault_text"] is None and nb["n"] == 2 and nb["cards_n"] == 6
        by = {nm["symbol"]: nm for nm in nb["rows"]}
        assert by["GGA"]["lead"] == {"rank": BF, "vol_rank": BF, "near_rank": HF}
        assert by["GGB"]["lead"] == {"rank": BF, "vol_rank": BF, "near_rank": BF}
        for rk in ("rank", "near_rank", "vol_rank"):
            assert (by["GGA"][rk], by["GGB"][rk]) == (1, 2), (mode, rk)
        served = {(r["symbol"], r["setup"]): r for r in t["rows"]}
        for nm in nb["rows"]:
            for rk, setup in nm["lead"].items():
                assert (nm["symbol"], setup) in served
            for s in nm["trail"]:
                r = served.get((nm["symbol"], s["setup"]))
                assert s["carded"] is (r is not None)
                if r is not None:
                    assert s["card_href"] == r["card_href"] and s["state"] == r["state"]
        assert not [k for r in t["rows"] for k in r if k in ("names", "trail", "lead")]   # rows untouched
        print(path.name, mode, "names bytes", len(json.dumps(nb, ensure_ascii=False).encode()),
              "table bytes", len(json.dumps(t, ensure_ascii=False).encode()))
