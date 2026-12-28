"""🔬 The served words of the short research and its route (spec §3.9). Every name and price here is invented."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from chart_maps.luk import constants as LC
from chart_maps.luk.short_research import compare as CP
from chart_maps.luk.short_research import exits as EX
from chart_maps.luk.short_research import flags as SF
from chart_maps.luk.short_research import params as SP
from chart_maps.luk.short_research import pipeline as PL
from chart_maps.luk.short_research import serve as SV
from tests.test_luk_api import client  # noqa: F401 — the route client fixture
from tests.test_luk_source_guard import EDGE, b_word_lines

OLD, NEW = "2026-12-23", "2026-12-29"
NOW = datetime(2026, 12, 30, 22, 0, tzinfo=timezone.utc)
OWNER, OTHER = {"X-User-Email": "own@example.com"}, {"X-User-Email": "other@example.com"}
URL = "/chart-maps/luk/short-research"
KEYS = {"title", "sample_text", "holdout_text", "variants", "variant_default", "tables", "by_rule", "rows", "screen",
        "grid", "parity_text", "counts_text", "rules", "fault", "fault_text"}


def ex(state="closed", r=-1.0, day=OLD, why="stop", flags=(), marks=None):
    marks = [(day, r)] if marks is None else marks
    return {"variant": "x", "state": state, "gross_r": r if state == "closed" else None, "marks": marks, "why": why,
            "flags": list(flags), "exit_date": day if state == "closed" else None, "legs": [],
            "known_through": marks[-1][0] if marks else None, "sessions": 1, "remaining": 0.0, "exit_t": None}


def crit(key, label, ok, required=True):
    return {"key": key, "label": label, "ok": ok, "value": "v", "need": "n", "required": required, "implied": False,
            "src_text": "MINE · UNMEASURED", "as_of": "2026-12-22"}


def ctx(verdict="rejected", failed=("liquid", "room"), unknown=()):
    rows = [crit("liquid", "Dollar volume", False if "liquid" in failed else True),
            crit("room", "Room to the next low", False if "room" in failed else None if "room" in unknown else True)]
    return {"verdict": verdict, "failed": list(failed), "unknown": list(unknown), "criteria": rows, "symbol": "ZZTC"}


def row(sym="ZZTA", day=OLD, state="stopped", r=-1.0, r_now=None, exits=None, context=None, basis="rebuilt", after=-1.2,
        **k):
    e = {v[0]: ex(r=r if r is not None else 0.0, day=day) for v in SP.EXIT_VARIANTS}
    e.update(exits or {})
    cost = {"fees_r": 0.1, "slip_r": 0.1, "after_r": after, "unknown": ["spread", "borrow"],
            "grid": [{"spread_pct": s, "after_r": None if after is None else after - s} for s in SP.COST_SPREAD_GRID_PCT]}
    return dict({"id": f"{day}|{sym}|pullback_short|aplus", "date": day, "symbol": sym, "setup": "pullback_short",
                 "trigger": 50.0, "stop": 51.0, "fill_px": 49.9, "fill_t": f"{day}T15:02:00+00:00", "r_usd": 1.0, "dup_of": None,
                 "ledger": {"state": state, "r": r, "r_now": r_now, "graded": True, "through_date": day},
                 "context": context if context is not None else ctx(), "context_basis": basis, "late": False,
                 "old_rules": False, "levels": {"state": "ok", "levels": []}, "exits": e,
                 "costs": dict({x: cost for x in e}, ledger=cost)}, **k)


def report(rows, screen=(), errors=()):
    return {"as_of": NOW.isoformat(), "rows": rows, "screen": list(screen), "compare": CP.compare(rows),
            "parity": CP.parity(rows), "errors": list(errors)}


def served(*rows, **k):
    return SV.payload_of(report(list(rows), **k))


def words(o):
    if isinstance(o, dict):
        return [w for v in o.values() for w in words(v)]
    if isinstance(o, list):
        return [w for v in o for w in words(v)]
    return [o] if isinstance(o, str) else []


# ── the page ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_payload_has_the_agreed_keys_and_the_primary_variant_first_in_line():
    p = served(row())
    assert set(p) == KEYS and p["fault"] is False
    assert [v["key"] for v in p["variants"]] == [v[0] for v in SP.EXIT_VARIANTS if v[0] != SP.EXIT_BASE]
    assert [v["key"] for v in p["variants"] if v["primary"]] == [SP.EXIT_PRIMARY] == [p["variant_default"]]
    assert set(p["tables"]) == {v["key"] for v in p["variants"]} == set(p["grid"])
    assert p["sample_text"] == "Illustration: 1 short, 1 day, 1 week. Not proof."
    assert served(row(), row("ZZTB"))["sample_text"] == "Illustration: 2 shorts, 1 day, 1 week. Not proof."


def test_the_two_blocks_keep_their_own_lines():
    t = served(row())["tables"][SP.EXIT_PRIMARY]["illustration"]
    assert [b["title"] for b in t["blocks"]] == ["As the ledger graded it", "Same bars, replayed"]
    assert [[r["key"] for r in b["rows"]] for b in t["blocks"]] == [
        ["today", "liquid_only", "context", "any_volume", "rejected", "unknown"], ["base_replay", "exit", "both"]]


def test_fits_any_volume_is_served_beside_fits_the_context():
    p = served(row(context=ctx("qualified", ()), r=1.0), row("ZZTB", r=-2.0, context=ctx(failed=("liquid",))), row("ZZTD"))
    lines = {r["key"]: (r["label"], r["n_text"], r["mean_text"]) for r in
             p["tables"][SP.EXIT_PRIMARY]["illustration"]["blocks"][0]["rows"]}
    assert lines["context"] == ("Fits the context", "1", "+1.00R over 1")
    assert lines["any_volume"] == ("Fits, any volume", "2", "−0.50R over 2")
    assert "Fits, any volume" in next(r["text"] for r in p["rules"] if r["label"] == "Context")


def test_NEGATIVE_the_replay_never_stands_in_for_today():
    t = served(row(r=-1.4545, exits={"base_replay": ex(r=-1.606, why="stop_gap")}))["tables"]["time_2"]["illustration"]
    ledger, replay = (b["rows"][0] for b in t["blocks"])
    assert ledger["label"] == "Current rule" and ledger["mean_text"].startswith("−1.45R")
    assert replay["label"] == "Current rule, replayed" and replay["mean_text"].startswith("−1.61R")


def test_NEGATIVE_a_difference_always_has_its_closed_only_line_and_too_few_days_replaces_a_range():
    still = ex("open", marks=[(OLD, 2.0)])
    p = served(row(exits={"base_replay": still, "weakness_3": ex(r=1.0)}))
    d = {x["key"]: x for x in p["tables"]["weakness_3"]["illustration"]["diffs"]}
    assert d["diff_exit"]["text"]== "−1.00R over 1, with open · no early cover filled yet"
    assert d["diff_exit"]["closed_text"] == "closed only: none yet, 1 still open left out"
    assert d["diff_exit"]["few_text"] == "too few days: 1 of 10" and d["diff_exit"]["range_text"] is None
    assert d["diff_context"]["text"] == "nothing to compare yet"
    for v in p["tables"].values():
        for t in v.values():
            assert all(x["closed_text"] and x["few_text"] and not x["range_text"] and "left out" in x["closed_text"] for x in t["diffs"])


def test_a_range_shows_from_the_first_day_it_may():
    d = {"mean": 0.1, "after_mean": None, "lo": -0.2, "hi": 0.4, "n": 12, "n_dates": SP.CMP_MIN_DATES, "closed_mean": 0.2,
         "closed_n": 11, "n_base_open": 1, "n_blind": 0, "n_unseen": 2, "n_acted": 3, "arms": None, "closed_arms": None}
    r = SV._diff_row("k", "L", d)
    assert r["range_text"] == "95% range −0.20R to +0.40R" and r["text"] == "+0.10R over 12, with open"
    assert r["few_text"] is None and r["closed_text"] == "closed only: +0.20R over 11, 1 still open left out"
    assert r["more_text"] == "open shorts at the last close · an early cover filled on 3 of 12 · 2 can't be seen"
    assert SV._diff_row("k", "L", dict(d, lo=None, hi=None))["range_text"] == SV.RANGE_THIN


def test_the_holdout_line_says_whether_the_context_counts(monkeypatch):
    assert served(row())["holdout_text"] == ("Exit: forward from 12-28, 0 so far · Context: not counting yet, the "
                                             "recorder is off")
    monkeypatch.setattr(SF, "RECORD_ON", True)
    assert served(row(day=NEW))["holdout_text"].endswith("1 so far · " + SV.CONTEXT_WAIT_TEXT)
    p = served(row(day=NEW, basis="recorded"))
    assert p["holdout_text"].endswith("Context: forward from 12-29, 1 so far")
    assert p["counts_text"].startswith("Counts over the forward part")


def test_NEGATIVE_a_rebuilt_context_enters_no_forward_context_line():
    p = served(row(day=NEW))
    rows = {r["key"]: r["n_text"] for r in p["tables"]["time_3"]["holdout"]["blocks"][0]["rows"]}
    assert rows == {"today": "1", "liquid_only": "0", "context": "0", "any_volume": "0", "rejected": "0", "unknown": "0"}
    assert "1 context rebuilt later" in p["counts_text"]


@pytest.mark.parametrize("c,text", [
    (ctx(), "Rejected: Dollar volume under $100M a day"), (ctx("unknown", (), ("room",)), "Not known: Room to the next low"),
    (ctx("qualified", ()), "Fits the context"), (ctx("screen", ()), "Screen only, not an entry"), (None, "Not known"),
    ({}, "Not known"), ({"verdict": "rejected", "failed": ["x"], "criteria": []}, "Rejected: a rule")])
def test_each_verdict_has_its_own_words(c, text):
    assert SV.verdict_text(c) == text


@pytest.mark.parametrize("k,text", [
    ({}, "rebuilt later"), ({"context_basis": "recorded"}, "recorded at the trigger"),
    ({"context_basis": "recorded", "late": True}, "recorded late"),
    ({"context_basis": "recorded", "old_rules": True, "late": True}, "recorded under older numbers"),
    ({"context_basis": None}, None)])
def test_how_the_context_was_known(k, text):
    assert SV._basis_text(dict(row(), **k)) == text


def test_a_claim_row_carries_the_ledger_and_every_exit():
    r = row(state="open", r=None, r_now=5.4, exits={
        "base_replay": ex("open", marks=[(OLD, 5.38)]), "third_low": ex("not_observable", why="prior lows not known", marks=[]),
        "weakness": ex(r=2.9, flags=["same_bar_tie", "entry_bar_order_unknown", "junk"]), "time_2": ex("open", marks=[])})
    got = served(r)["rows"][0]
    assert got["fill_text"] == "shorted 49.90 at 10:02 · ledger: still open · +5.40R" and got["date_text"] == "Wed 12-23"
    x = got["exits"]
    assert x["base_replay"] == {"text": "still open, +5.38R at the last close", "tone": "open", "flags_text": None}
    assert x["third_low"]["text"] == "can't be seen: prior lows not known" and x["third_low"]["tone"] == "not_observable"
    assert x["weakness"] == {"text": "+2.90R", "tone": "win", "flags_text": "same bar: counted as the stop"}
    assert x["time_2"]["text"] == "still open"
    assert [w["ok"] for w in got["why"]] == [False, False] and got["why"][0]["src_text"].endswith("UNMEASURED")


def test_NEGATIVE_a_claim_without_a_fill_or_a_context_still_serves():
    r = row(state="no_entry", r=None, exits={})
    r.update(exits={}, context=None, context_basis=None, costs={"ledger": None}, fill_px=None, fill_t=None)
    got = served(r)
    assert got["rows"][0]["exits"] == {} and got["rows"][0]["why"] == [] and got["rows"][0]["fill_text"].startswith("no entry")
    assert got["parity_text"] is None and got["grid"][SP.EXIT_PRIMARY] == []


def test_the_spread_rows_are_assumed_and_skip_unknown_costs():
    p = served(row(after=-1.0), row("ZZTB", after=-2.0), row("ZZTD", after=None))
    assert p["grid"]["time_2"][0] == {"spread_text": "assumed spread 0.05%", "mean_text": "−1.55R over 2"}
    assert len(p["grid"]["time_2"]) == len(SP.COST_SPREAD_GRID_PCT)


def test_the_fold_words():
    p = served(row(), row("ZZTB", exits={"base_replay": ex(r=-2.0, why="stop_gap")}), screen=[ctx("screen", ())],
               errors=[{"id": "x", "stage": "context", "error": "E"}])
    assert p["parity_text"] == "Replay and ledger differ on 1 of 2: opened over the stop 1"
    assert p["counts_text"] == "Counts over the illustration part: 2 context rebuilt later, 1 could not be read"
    assert p["screen"] == [{"symbol": "ZZTC", "verdict_text": "Screen only, not an entry"}]
    liquid = p["by_rule"][0]
    assert (liquid["label"], liquid["failed_text"], liquid["only_text"]) == ("Dollar volume", "failed 2 of 2", "only this one 0")


def test_every_rule_names_its_source_and_its_number(monkeypatch):
    rules = {r["label"]: r for r in SV.rules()}
    tags = ("LUK", "IDEA LUK, RULE MINE", "HOUSE", "ASKED", "MINE")
    assert all(r["src_text"].startswith(tags) and r["src_text"].endswith("UNMEASURED") for r in rules.values())
    assert rules["Time limit"]["src_text"].startswith("IDEA LUK, RULE MINE") and "maybe" in rules["Time limit"]["src_text"]
    monkeypatch.setattr(SP, "EXIT_L1_MIN_R", 2.5)
    assert "at least 2.5R" in {r["label"]: r for r in SV.rules()}["Prior low or AVWAP"]["text"]


def test_the_exit_rules_give_the_video_and_the_time():
    src = {r["label"]: r["src_text"] for r in SV.rules()}
    for label, cites in (("Prior low or AVWAP", ("enPWrvGoE60 2:29:54", "on a gap-down into prior swing lows",
                                                "one recalled trade", "the resting level is ours", "QGPxe8TH27Y 29:48")),
                         ("Gap down", ("enPWrvGoE60 2:30:30",))):
        assert src[label].startswith("IDEA LUK, RULE MINE") and all(x in src[label] for x in cites)


@pytest.mark.parametrize("n,m", [(1, 1), (29, 1), (1, 2), (29, 2)])
def test_one_day_is_a_day(n, m):
    text = served(*[row(f"ZZ{i}", OLD if i % m == 0 else "2026-12-24") for i in range(max(n, m))])["sample_text"]
    n = max(n, m)
    assert text == f"Illustration: {n} short{'' if n == 1 else 's'}, {m} day{'' if m == 1 else 's'}, 1 week. Not proof."


def test_NEGATIVE_no_banned_word_is_served():
    p = served(row(), row("ZZTB", day=NEW, state="open", r=None, r_now=1.0), screen=[ctx("screen", ())])
    text = "\n".join(words(p) + words(SV.fault_payload()) + words(SV.link_block()))
    assert b_word_lines(text) == [] and not EDGE.search(text)
    assert not re.search(r"at most|\bnet\b|known costs|\btotal\b", text, re.I)
    assert "after assumed costs, spread not included, borrow not known" in text


def test_NEGATIVE_a_nan_is_served_as_nothing():
    r = row(context=dict(ctx(), criteria=[dict(crit("liquid", "Dollar volume", False), value=float("nan"))]))
    p = served(r)
    assert p["rows"][0]["why"][0]["value"] is None
    json.dumps(p, allow_nan=False)


def test_NEGATIVE_a_difference_of_zero_says_that_no_early_cover_filled():
    p = served(row(), row("ZZTB"))
    d = {x["key"]: x for x in p["tables"]["weakness_3"]["illustration"]["diffs"]}
    assert d["diff_exit"]["text"]== "+0.00R over 2, with open · no early cover filled yet"
    assert "early cover" not in d["diff_context"]["text"] + d["diff_both"]["text"]
    hit = ex(r=1.0)
    hit["legs"] = [{"why": "target", "t": f"{OLD}T15:07:00+00:00"}]
    d = served(row(exits={"weakness_3": hit}), row("ZZTB"))["tables"]["weakness_3"]["illustration"]["diffs"][0]
    assert "an early cover filled on 1 of 2" in d["more_text"] and "early cover" not in d["text"]


def test_two_sets_of_shorts_are_served_with_both_counts():
    p = served(row(context=ctx("qualified", ()), r=1.0), row("ZZTB"), row("ZZTD"))
    d = {x["key"]: x for x in p["tables"]["weakness_3"]["illustration"]["diffs"]}
    assert d["diff_context"]["text"]== "+2.00R, 1 against 2, with open"
    assert d["diff_context"]["closed_text"] == "closed only: +2.00R, 1 against 2, 0 still open left out"
    assert ", 1 against 3, " in d["diff_both"]["text"]


def test_NEGATIVE_a_short_that_cannot_be_seen_is_not_called_open():
    blind = ex("not_observable", why="split or squeeze, not known", marks=[(OLD, 0.2)])
    p = served(row(exits={"base_replay": blind, "weakness_3": blind}))
    t = p["tables"]["weakness_3"]["illustration"]
    assert t["diffs"][0]["closed_text"] == "closed only: none yet, 0 still open left out, 1 not seen to the end left out"
    assert [r["n_text"] for r in t["blocks"][1]["rows"][:2]] == ["1 (1 can't be seen)"] * 2
    assert p["rows"][0]["exits"]["weakness_3"]["text"] == "can't be seen: split or squeeze, not known"
    assert p["parity_text"] == "Replay and ledger differ on 1 of 1: split or squeeze, not known 1"


def test_the_cap_cuts_the_list_and_says_so(monkeypatch):
    rows = [row(f"ZZ{i}") for i in range(4)]
    assert "newest" not in served(*rows)["counts_text"]
    monkeypatch.setattr(SP, "MAX_CLAIMS", 3)
    p = served(*rows)
    assert [r["symbol"] for r in p["rows"]] == ["ZZ0", "ZZ1", "ZZ2"]
    assert p["counts_text"].endswith("The list below shows the newest 3 of 4 shorts; the counts cover all of them")
    assert p["tables"]["weakness_3"]["illustration"]["blocks"][0]["rows"][0]["n_text"] == "4"


def test_NEGATIVE_the_page_reads_through_a_handle_that_refuses_writes(monkeypatch):
    monkeypatch.setattr(SV, "_db", lambda: {"luk_ledger": object()})
    ro = SV._ro()
    assert type(ro) is SV.IN.ReadOnlyDb
    with pytest.raises(PermissionError):
        ro["luk_ledger"].update_one({}, {})


# ── the memo ─────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def runs(monkeypatch):
    seen = []
    monkeypatch.setattr(SV, "_MEMO", {})
    monkeypatch.setattr(SV, "_ro", lambda: "ro")
    monkeypatch.setattr(PL, "run", lambda ro, **k: seen.append(k) or report([row()]))
    return seen


def test_one_build_per_span_inside_the_memo(runs):
    t = [0.0]
    for _ in range(2):
        SV.build("5d", NOW, clock=lambda: t[0])
    SV.build("all", NOW, clock=lambda: t[0])
    SV.build("junk", NOW, clock=lambda: t[0])                       # an unknown span is "all"
    assert [k["span"] for k in runs] == ["5d", "all"] and runs[0]["with_screen"] is True
    t[0] = float(SP.MEMO_SEC)
    SV.build("5d", NOW, clock=lambda: t[0])
    assert len(runs) == 3


def test_NEGATIVE_a_fault_is_not_remembered(runs, monkeypatch):
    def boom(ro, **k):
        raise RuntimeError("down")
    ok = PL.run
    monkeypatch.setattr(PL, "run", boom)
    with pytest.raises(RuntimeError):
        SV.build("5d", NOW)
    monkeypatch.setattr(PL, "run", ok)
    assert SV.build("5d", NOW)["fault"] is False


# ── one claim's chart ────────────────────────────────────────────────────────────────────────────────────────────
def view(setup="pullback_short", **k):
    r = row()
    r["setup"] = setup
    bars = [{"t": f"{OLD} {t}", "o": 50.0, "h": 50.2, "l": 49.0, "c": 49.5, "v": 1.0} for t in ("10:00", "10:05", "10:10")]
    leg = {"frac": 1 / 3, "px": 47.5, "t": f"{OLD}T15:07:00+00:00", "why": "target", "res": "1m"}
    end = {"frac": 2 / 3, "px": 46.9, "t": f"{OLD}T21:00:00+00:00", "why": "time_limit", "res": "1d"}
    return dict({"id": r["id"], "row": r, "facts": {"ema9": 52.0, "ema21": 53.0, "ema50": 54.0, "weekly_ema9": 40.0},
                 "sessions": [{"date": OLD, "res": "1m", "through_t": None, "bars": bars},
                              {"date": "2026-12-24", "res": "1d", "through_t": None, "bars": []}],
                 "lines": [{"key": "short", "price": 49.9, "label": "SHORT"}, {"key": "stop", "price": 51.0, "label": "STOP"},
                           {"key": "cover", "price": 47.5, "label": "swing low 2026-12-10"}],
                 "legs": {"base_replay": [], "weakness_3": [leg, end]}, "errors": []}, **k)


def test_the_claim_chart_draws_his_lines_and_the_frozen_cover():
    p = SV.claim_payload(view())
    assert set(p) == {"id", "tile", "sessions", "legs", "note"} and p["tile"]["curves"] == []
    assert [ln["label"] for ln in p["tile"]["lines"]][:3] == ["SHORT 49.90", "STOP 51.00", "swing low 2026-12-10 47.50"]
    assert [ln["tone"] for ln in p["tile"]["lines"]] == ["buy", "stop", "target", "ema9", "ema21", "ema50"]
    assert p["tile"]["markers"] == [{"date": f"{OLD} 10:05", "kind": "sell", "label": "short"}]
    first, last = p["legs"]["weakness_3"]
    assert (first["text"], first["bar_t"]) == ("⅓ covered at 47.50, 12-23 10:07, at the prior low", f"{OLD} 10:10")
    assert (last["text"][0], last["bar_t"], last["label"]) == ("⅔", f"{OLD} 16:00", "time")
    assert p["note"] == "No intraday bars on file: 12-24"
    json.dumps(p, allow_nan=False)


def levels(*kinds, px=47.5):
    return {"state": "ok", "levels": [{"price": px, "kind": k, "label": k} for k in kinds]}


def leg_words(lv, setup="pullback_short"):
    v = view(setup)
    v["row"]["levels"] = lv
    return SV.claim_payload(v)["legs"]["weakness_3"]


def test_a_cover_at_the_avwap_is_called_the_avwap():
    first, last = leg_words(levels("avwap_run"))
    assert first["text"].endswith("at the AVWAP") and first["label"] == "AVWAP" and "low" not in first["text"]
    assert last["text"].endswith("time limit") and last["label"] == "time"


@pytest.mark.parametrize("lv", [levels("swing_low"), levels("weekly_pivot_low"), levels("avwap_run", px=47.0),
                                levels("swing_low", "avwap_run"), levels()])
def test_NEGATIVE_a_cover_at_a_low_is_not_called_the_avwap(lv):
    first = leg_words(lv)[0]
    assert first["text"].endswith("at the prior low") and first["label"] == "low"


def test_a_parabolic_target_is_named_as_the_daily_21():
    p = SV.claim_payload(view("parabolic_short"))
    assert f"at the daily {LC.LUK_SHORT_PULLBACK_EMAS[1]} EMA" in p["legs"]["weakness_3"][0]["text"]


@pytest.mark.parametrize("hhmm,at_end,stamp", [("09:31", True, "09:35"), ("09:35", True, "09:35"), ("09:35", False, "09:40"),
                                              ("09:30", False, "09:35"), ("16:00", True, "16:00")])
def test_a_leg_sits_on_the_bar_that_holds_it(hhmm, at_end, stamp):
    t = datetime.fromisoformat(f"{OLD}T{hhmm}:00-05:00")
    assert SV.bar_stamp(t.isoformat(), at_end) == f"{OLD} {stamp}"
    assert SV.bar_stamp(None, at_end) is None


def test_every_exit_reason_has_words_and_a_mark():
    assert set(SV.LEG_WORDS) == set(SV.LEG_MARKS) == set(EX.WHYS) and set(SV.FLAG_TEXT) == set(EX.FLAGS)
    assert set(SV.LINE_TONES) == set(PL.LINE_WORDS)


# ── the route ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def on(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(SF, "DISPLAY_ON", True)
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER["X-User-Email"])


def test_the_owner_gets_the_page_and_the_span_rides(client, on, monkeypatch):
    seen = []
    monkeypatch.setattr(SV, "build", lambda span, now: seen.append((span, now.tzinfo)) or {"x": float("nan")})
    r = client.get(URL + "?span=5d", headers=OWNER)
    assert r.status_code == 200 and r.json() == {"x": None} and seen == [("5d", timezone.utc)]


def test_a_claim_and_NEGATIVE_an_unknown_claim(client, on, monkeypatch):
    monkeypatch.setattr(SV, "claim", lambda cid, now: {"id": cid} if cid == "a|b" else None)
    monkeypatch.setattr(SV, "build", None)
    assert client.get(URL, params={"claim": "a|b"}, headers=OWNER).json() == {"id": "a|b"}
    assert client.get(URL, params={"claim": "junk"}, headers=OWNER).status_code == 404


def test_NEGATIVE_an_id_of_no_date_reads_nothing(monkeypatch):
    monkeypatch.setattr(SV, "_ro", lambda: None)
    assert SV.claim("junk", NOW) is None and SV.claim("", NOW) is None


def test_NEGATIVE_flag_off_or_another_user_is_a_404_and_signed_out_a_401(client, on, monkeypatch):
    monkeypatch.setattr(SV, "build", lambda *a: pytest.fail("built"))
    assert client.get(URL, headers=OTHER).status_code == 404
    assert client.get(URL).status_code == 401
    for v in (False, 1, "true"):
        monkeypatch.setattr(SF, "DISPLAY_ON", v)
        assert client.get(URL, headers=OWNER).status_code == 404
    assert client.get(URL).status_code == 401
    assert client.post(URL, headers=OWNER).status_code == 405


def test_NEGATIVE_a_direct_call_is_no_owner(on):
    import asyncio
    from fastapi import HTTPException
    from chart_maps import api as API
    with pytest.raises(HTTPException) as e:
        asyncio.run(API.chart_maps_luk_short_research())
    assert e.value.status_code == 404


@pytest.mark.parametrize("q", ["", "?claim=x"])
def test_NEGATIVE_a_raising_build_is_a_200_with_the_fault_words(client, on, monkeypatch, q):
    def boom(*a):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(SV, "build", boom)
    monkeypatch.setattr(SV, "claim", boom)
    r = client.get(URL + q, headers=OWNER)
    assert r.status_code == 200 and r.json() == SV.fault_payload() and "secret" not in r.text


def test_NEGATIVE_no_store_is_a_fault_not_an_empty_page(client, on, monkeypatch):
    monkeypatch.setattr(SV, "_db", lambda: None)
    monkeypatch.setattr(SV, "_MEMO", {})
    assert client.get(URL, headers=OWNER).json()["fault"] is True


def test_the_memo_is_the_house_number():
    assert timedelta(seconds=SP.MEMO_SEC) > timedelta(0)


# ── what a reader trips over (2026-12-27) ────────────────────────────────────────────────────────────────────────
def test_the_cost_and_the_stops_say_over_how_many_closed_shorts():
    p = served(row(), row("ZZTB"), row("ZZTD", state="open", r=None, r_now=1.0))
    ledger = {r["key"]: r for r in p["tables"]["time_2"]["illustration"]["blocks"][0]["rows"]}
    assert ledger["today"]["n_text"] == "3 (1 open)" and ledger["today"]["cost_text"] == "−1.20R over 2"
    assert ledger["today"]["stop_text"] == "2 of 2"
    assert ledger["context"]["cost_text"] is None and ledger["context"]["stop_text"] is None      # NEGATIVE: none closed


def test_NEGATIVE_the_baseline_is_never_called_today():
    p = served(row(), row("ZZTB", day=NEW))
    labels = [r["label"] for v in p["tables"].values() for t in v.values() for b in t["blocks"] for r in b["rows"]]
    labels += [d["label"] for v in p["tables"].values() for t in v.values() for d in t["diffs"]]
    assert "Current rule" in labels and "Current rule, replayed" in labels
    assert not [x for x in labels + [w for r in p["rules"] for w in words(r)] if re.search(r"\btoday\b", x, re.I)]


def test_a_difference_line_keeps_one_number_and_its_partner_the_rest_is_for_the_fold():
    p = served(row(context=ctx("qualified", ()), r=1.0), row("ZZTB"), row("ZZTD", state="open", r=None, r_now=-0.5))
    d = {x["key"]: x for x in p["tables"]["weakness_3"]["illustration"]["diffs"]}["diff_context"]
    assert (d["few_text"], d["text"]) == ("too few days: 1 of 10", "+1.75R, 1 against 2, with open")
    assert d["closed_text"] == "closed only: +2.00R, 1 against 1, 1 still open left out"
    assert d["more_text"] == "open shorts at the last close · +1.75R after assumed costs, spread not included"


def test_NEGATIVE_nothing_to_compare_has_nothing_for_the_fold():
    d = {x["key"]: x for x in served(row())["tables"]["weakness_3"]["illustration"]["diffs"]}["diff_context"]
    assert d["text"] == "nothing to compare yet" and d["more_text"] is None and d["closed_text"].startswith("closed only: none yet")


@pytest.mark.parametrize("as_of,text", [("2026-12-22T17:48:54-05:00", "2026-12-22"), ("2026-12-23T03:10:00+00:00", "2026-12-22"),
                                        ("2026-12-22", "2026-12-22"), ("2026-12-23 10:35", "2026-12-23 10:35"), (None, None)])
def test_a_reason_is_dated_by_the_day(as_of, text):
    c = dict(ctx(), criteria=[dict(crit("liquid", "Dollar volume", False), as_of=as_of)])
    assert served(row(context=c))["rows"][0]["why"][0]["as_of"] == text


def test_a_parabolic_cover_is_marked_as_the_21_and_NEGATIVE_never_as_a_low():
    first, last = leg_words(levels("ema21_daily"), "parabolic_short")
    assert first["label"] == f"{LC.LUK_SHORT_PULLBACK_EMAS[1]} EMA" and "low" not in first["text"] and last["label"] == "time"
