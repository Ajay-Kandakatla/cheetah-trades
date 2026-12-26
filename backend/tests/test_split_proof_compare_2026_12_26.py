"""`scripts/split_proof_compare.py` (2026-12-26): the same build without and with the market-wide splits read.

Everything is SYNTHETIC: tickers ZZ* and every split row are INVENTED; the proof goes through the shipped reader and
validator (`split_market_fixture`). No database, no request. NEGATIVE cases are mandatory (Rule #6).

  1 the guards   the folder, the hashes, the clock, the environment, one-sided names
  2 A against B  the shared judge and Dual Momentum v2 on the same bars: what the file changes and what it never changes
  3 conflicts    two DIFFERENT lists: a name with two ratios in the file, and a stored split the file does not list
  4 after 12-24  the proof does not extend; stale or unchecked stays unknown
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import split_proof_compare as SPC  # noqa: E402
from sepa import eligibility as E  # noqa: E402
from sepa import split_coverage as SC  # noqa: E402
from sepa import split_market_read as MR  # noqa: E402
from sepa.short_term import bars as B  # noqa: E402
from sepa.short_term import build as SB  # noqa: E402
from sepa.short_term import filters as F  # noqa: E402
from sepa.short_term import rules as R  # noqa: E402
from short_interest import ssr_lists  # noqa: E402
from tests import split_market_fixture as MF  # noqa: E402

UTC = timezone.utc
NOW = datetime(2026, 12, 26, 17, 0, tzinfo=UTC)                 # Saturday noon ET: the last session is 12-24
LATE = datetime(2026, 12, 28, 22, 0, tzinfo=UTC)                # Monday 17:00 ET
SESSION = date(2026, 12, 24)
DAYS = B.market_days(date(2025, 12, 17), SESSION)
SPLIT_DAY, JUMP_DAY = "2026-06-15", date(2026, 8, 3)
UP = R.param("SST-STATE", "split_flag_up_ratio")
DOWN = R.param("SST-STATE", "split_flag_down_ratio")


# ── synthetic stores ──────────────────────────────────────────────────────────────────────────────────────────────
def meta(at=None, by=1.0):
    """{frame, cached_at} of a slowly rising name; from day `at` on every price is `by` times as high."""
    c = np.array([50.0 * 1.0008 ** i * (by if at is not None and d >= at else 1.0) for i, d in enumerate(DAYS)])
    df = pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 5e6},
                      index=pd.DatetimeIndex([pd.Timestamp(d) for d in DAYS]))
    return {"frame": df, "cached_at": datetime(2026, 12, 25, 6, 0, tzinfo=UTC).timestamp()}


METAS = {"SPY": meta(), "ZZCLEAR": meta(), "ZZADJ": meta(), "ZZRAW": meta(date(2026, 6, 15), 0.5),
         "ZZJUMP": meta(JUMP_DAY, 2.5), "ZZTWO": meta(), "ZZABSENT": meta()}
NAMES = [s for s in METAS if s != "SPY"]
FILE = (("ZZADJ", SPLIT_DAY, 1, 2), ("ZZRAW", SPLIT_DAY, 1, 2), ("ZZTWO", "2026-03-10", 1, 2),
        ("ZZTWO", "2026-03-10", 1, 3))


def record(sym, *rows):
    return {"_id": sym, "splits": {"status": "ok", "since": "2025-01-02", "read_at": "2026-12-24T19:00:00Z", "error": None,
                                   "rows": [{"execution_date": d, "split_from": a, "split_to": b} for d, a, b in rows]}}


RECORDS = [record("ZZCLEAR"), record("ZZRAW"), record("ZZABSENT", ("2026-12-09", 1, 4))]


def frozen(records=RECORDS, day_docs=()):
    return SPC.Frozen(lambda syms: {s: METAS[s] for s in syms if s in METAS}, (list(records), list(day_docs)))


def scan(names=NAMES):
    return {"all_results": [{"symbol": s, "name": s, "rs_rank": 90, "stage": {"stage": 2}} for s in names]}


@pytest.fixture()
def proof(tmp_path):
    (tmp_path / "mk").mkdir()
    return MF.artifact(tmp_path / "mk", FILE)


def side(path, now=NOW, **kw):
    with SPC.proof_env(path):
        return SPC.dm_side(scan(), frozen(**kw), now)


# ═════════════════════════════════════════════ 1. the guards ══════════════════════════════════════════════════════
def test_NEGATIVE_it_never_writes_inside_the_app_or_a_git_tree(tmp_path):
    app = Path(SPC.__file__).resolve().parents[1]
    for bad in (app, app / "out", app.parent / "docs", app.parent):
        with pytest.raises(SPC.Refused, match="inside the repository"):
            SPC.out_folder(bad)
    (tmp_path / "other" / ".git").mkdir(parents=True)
    with pytest.raises(SPC.Refused):
        SPC.out_folder(tmp_path / "other" / "deep" / "er")
    (tmp_path / "wt").mkdir()
    (tmp_path / "wt" / ".git").write_text("gitdir: x")          # a worktree's .git is a file
    with pytest.raises(SPC.Refused):
        SPC.out_folder(tmp_path / "wt" / "out")
    (tmp_path / "link").symlink_to(app)
    with pytest.raises(SPC.Refused):
        SPC.out_folder(tmp_path / "link" / "out")
    assert SPC.out_folder(tmp_path / "fine") == (tmp_path / "fine").resolve()


def test_NEGATIVE_the_app_folder_is_refused_with_no_git_beside_it(tmp_path, monkeypatch):
    """In the container /app has no .git: the app's own folder is refused by itself."""
    fake = tmp_path / "app" / "scripts" / "split_proof_compare.py"
    fake.parent.mkdir(parents=True)
    monkeypatch.setattr(SPC, "__file__", str(fake))
    with pytest.raises(SPC.Refused):
        SPC.out_folder(tmp_path / "app" / "x")
    assert SPC.out_folder(tmp_path / "out")


def test_the_file_is_judged_first_and_both_hashes_can_be_held(proof):
    import hashlib
    sha, content = hashlib.sha256(proof.read_bytes()).hexdigest(), json.loads(proof.read_text())["content_sha256"]
    got = SPC.check_proof(proof, content_sha=content, file_sha=sha, read_dir=proof.parent)
    assert got.ok and got.sha == content and got.through == SESSION
    for kw, why in (({"content_sha": "0" * 64}, "content hash"), ({"file_sha": "0" * 64}, "file hash")):
        with pytest.raises(SPC.Refused, match=why):
            SPC.check_proof(proof, **kw)


def test_NEGATIVE_a_missing_a_changed_and_another_reads_file_are_refused(proof, tmp_path):
    with pytest.raises(SPC.Refused):
        SPC.check_proof(tmp_path / "none.json")
    bad = tmp_path / "bad.json"
    bad.write_bytes(proof.read_bytes().replace(b"ZZADJ", b"ZZADK"))
    with pytest.raises(SPC.Refused, match="refused"):
        SPC.check_proof(bad)
    (tmp_path / "b").mkdir()
    other = MF.artifact(tmp_path / "b", ())                      # good on its own, but not what these raw pages give
    with pytest.raises(SPC.Refused, match="raw pages give"):
        SPC.check_proof(other, read_dir=proof.parent)


def test_the_proof_is_in_the_environment_inside_the_block_only(proof, monkeypatch):
    monkeypatch.setenv(MR.ENV, "/somebody/elses")
    with SPC.proof_env(None):
        assert MR.ENV not in os.environ and MR.on_file().reason == MR.NOT_ON_FILE
    with pytest.raises(RuntimeError):
        with SPC.proof_env(proof):
            assert MR.on_file().ok
            raise RuntimeError
    assert os.environ[MR.ENV] == "/somebody/elses"
    monkeypatch.delenv(MR.ENV)
    with SPC.proof_env(proof):
        pass
    assert MR.ENV not in os.environ


def test_the_command_refuses_before_it_reads_anything_and_prints_lengths_not_names(proof, tmp_path, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(SPC, "run", lambda *a: ran.append(a) or {"x": {"names": ["ZZCLEAR", "ZZADJ"], "n": 3}})
    base = ["--proof", str(proof), "--now", "2026-12-26T12:00:00-05:00"]
    assert SPC.main(base + ["--out", str(Path(SPC.__file__).parent)]) == 1 and not ran
    assert SPC.main(base + ["--file-sha", "1" * 64]) == 1 and not ran
    assert capsys.readouterr().out.count("REFUSED") == 2
    lists = {"two_ratios": {"ZZTWO": {"judged_year": ["unknown", "conflict"], "whole_file": ["unknown", "conflict"]}}}
    assert SPC.summary({"tags_b": {"ZZA": "Almost", "ZZB": "Almost"}, "conflicts": lists, "seen": {"two_ratios": ["ZZA"]}}) == {
        "seen": {"two_ratios": 1},
        "tags_b": {"Almost": 2}, "conflicts": {"two_ratios": {"judged year unknown, whole file unknown": 1}}}
    assert SPC.main(base + ["--out", str(tmp_path / "o")]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["x"] == {"names": 2, "n": 3} and said["proof"]["rows"] == len(FILE) + 1
    assert said["proof"]["names_with_two_ratios"] == 1 and "ZZ" not in json.dumps(said)
    assert json.loads((tmp_path / "o" / SPC.OUT_NAME).read_text())["x"]["names"] == ["ZZCLEAR", "ZZADJ"]
    with pytest.raises(SystemExit):
        SPC.main(["--proof", str(proof), "--now", "2026-12-26T12:00:00"])      # a clock with no zone


# ═════════════════════════════════════════════ 2. A against B ═════════════════════════════════════════════════════
@pytest.mark.parametrize("reasons, tags, bars, want", [
    ([E.SPLIT, E.SPLITS_NOT_READ], [], True, SPC.S_BLOCKED), ([E.SPLITS_NOT_READ], [F.SPLIT_TEXT], True, SPC.S_UNKNOWN),
    ([E.SESSION_NOT_READ], [], True, SPC.S_UNKNOWN), ([E.NO_FRAME], [], True, SPC.S_UNKNOWN),
    ([E.ETF], [], False, SPC.S_UNKNOWN), ([E.LIQUIDITY], [F.SPLIT_TEXT], True, SPC.S_JUMP),
    ([E.LIQUIDITY], [], True, SPC.S_CLEAR), ([], [], True, SPC.S_CLEAR), ([], [], False, SPC.S_UNKNOWN)])
def test_a_split_state_is_never_clear_without_a_read_and_bars(reasons, tags, bars, want):
    assert SPC.split_state(reasons, tags, bars) == want


def test_NEGATIVE_a_name_on_one_side_only_is_an_error_never_dropped():
    assert SPC.moves({"a": "x", "b": "x"}, {"a": "y", "b": "x"}) == {"x -> x": 1, "x -> y": 1}
    with pytest.raises(ValueError):
        SPC.moves({"a": "x", "b": "x"}, {"a": "y"})


def test_the_jump_count_uses_the_codes_own_two_numbers_and_the_edge_is_no_jump():
    assert SPC.jumps([10, 10 * UP, 10], 0) == [2]                # up exactly the limit is not past it; back down is
    assert SPC.jumps([10, 10 * UP * 1.001], 0) == [1] and SPC.jumps([10, 10 * DOWN * 1.001], 0) == []
    assert SPC.jumps([10, 40, 40, 40], 1) == [] and SPC.jumps([0, 40], 0) == []
    assert SPC.jumps([10, float("nan"), 10], 0) == []


def test_without_the_file_nobody_is_clear_and_with_it_only_clean_names_are(proof):
    a, b = side(None), side(proof)
    assert a["state"] == dict.fromkeys(NAMES, SPC.S_UNKNOWN)
    assert b["state"] == {"ZZCLEAR": SPC.S_CLEAR, "ZZADJ": SPC.S_CLEAR, "ZZRAW": SPC.S_BLOCKED, "ZZJUMP": SPC.S_JUMP,
                          "ZZTWO": SPC.S_UNKNOWN, "ZZABSENT": SPC.S_UNKNOWN}
    d = SPC.diff(a, b)
    assert d["split_state"] == {"unknown -> blocked": 1, "unknown -> clear": 2, "unknown -> jump": 1,
                                "unknown -> unknown": 2}
    assert d["unknown_to_blocked"] == ["ZZRAW"] and d["still_unknown"] == ["ZZABSENT", "ZZTWO"]
    assert d["clear_or_jump_to_unknown"] == []


def test_NEGATIVE_the_file_makes_nobody_a_pick_while_the_bill_and_the_deal_are_not_known(proof):
    for v in (side(None), side(proof)):
        assert v["regime"] == "unknown" and v["sections"] == {"picks": [], "research": [], "needs_deal_check": []}
        assert "eligible" not in v["status"].values()
    assert SPC.diff(side(None), side(proof))["newly_eligible"] == []


def test_the_two_false_positives_are_found_from_the_evidence(proof):
    from sepa import dual_momentum as DM
    fz = frozen()
    rows = {}
    for k, p in (("a", None), ("b", proof)):
        with SPC.proof_env(p):
            rows[k] = DM.read_splits(NAMES, db=fz)
    f = SPC.split_facts(NAMES, fz, rows["a"], rows["b"], SESSION, NOW)
    assert (f["ZZADJ"]["days_a"], f["ZZADJ"]["days_b"]) == ([], [SPLIT_DAY])            # A did not know, B does
    assert f["ZZJUMP"]["jumps"] == 1 and f["ZZJUMP"]["days_b"] == [] and f["ZZJUMP"]["b"]["status"] == SC.COVERED
    assert f["ZZCLEAR"] == {"a": {"status": "unknown", "reason": SC.OLD_RECORD}, "b": {"status": "covered", "reason": None},
                            "days_a": [], "days_b": [], "jumps": 0}
    assert "split_from" not in json.dumps(f) and "split_to" not in json.dumps(f)      # no vendor row leaves


def test_sepa_short_term_never_reads_the_file(proof):
    """Its caps come from the stored rows alone: the file changes nothing there, for good or bad."""
    got = []
    for p in (None, proof):
        with SPC.proof_env(p):
            got.append(SB.load_splits(NAMES, db=frozen()))
    assert got[0] == got[1] and list(got[0]) == ["ZZABSENT"]     # ZZADJ and ZZRAW split in the file: not known here


def test_the_whole_list_is_asked_without_touching_the_cut_of_ten(monkeypatch):
    from sepa.antonacci import build as AB
    from sepa.antonacci import top_watch as TW
    ten = TW.MAX_ROWS
    monkeypatch.setattr(AB, "_reads", lambda now, rd: {"error": None, "session": SESSION, "rd": rd, "hv": {
        "view": {"names": {}}, "top": {"frames": {}}}})
    monkeypatch.setattr(AB, "build_reply", lambda **k: {})
    seen = []

    def boom(got, now):
        seen.append(TW.MAX_ROWS)
        raise RuntimeError("list")
    monkeypatch.setattr(AB, "_top_watch", boom)
    rd = AB.Readers(sst=None, serve=None, scan=None, imap=None, load=lambda s: {}, splits=lambda s: {}, market=None,
                    judge=E.judge)
    with pytest.raises(RuntimeError, match="list"):
        SPC.antonacci_side(rd, NOW)
    assert seen == [sys.maxsize] and TW.MAX_ROWS == ten


def test_the_what_if_asks_both_known_house_states_on_both_sides(monkeypatch):
    import contextlib
    asked = []

    @contextlib.contextmanager
    def readers(side, state):
        asked.append((state, side))
        yield state, side
    monkeypatch.setattr(SPC, "antonacci_side", lambda rd, now: {
        "cards": [], "empty_reason": "bill_not_loaded",
        "top_all": {"ZZA": "Ready" if rd == (F.REGIME_OK, "b") else "Watch only", "ZZB": "Check deal"}})
    got = SPC.by_market(readers, NOW)
    assert sorted(asked) == sorted((st, k) for st in (F.REGIME_CORRECTION, F.REGIME_OK) for k in "ab")
    assert got[F.REGIME_OK]["b"]["ready"] == ["ZZA"] and got[F.REGIME_OK]["a"]["ready"] == []
    assert got[F.REGIME_CORRECTION]["b"]["tags"] == {"Watch only": 1, "Check deal": 1}


def test_the_stores_are_read_once_and_both_sides_see_the_same_bars():
    asked = []
    fz = SPC.Frozen(lambda syms: asked.append(list(syms)) or {s: METAS[s] for s in syms if s in METAS}, ([], []))
    assert set(fz.load(["zzclear", "ZZNONE", "SPY"])) == {"ZZCLEAR", "SPY"}
    assert fz.load(["ZZCLEAR"])["ZZCLEAR"] is fz.frame("ZZCLEAR") and fz.frame("ZZNONE") is None
    assert asked == [["SPY", "ZZCLEAR", "ZZNONE"]]


# ═════════════════════════════════════════════ 3. six names and seven names ═══════════════════════════════════════
SIX = [f"ZZTWO{i}" for i in range(6)]
SEVEN = [f"ZZGONE{i}" for i in range(7)]


def six_and_seven():
    rows = tuple((s, "2026-04-0%d" % (i + 1), 1, r) for i, s in enumerate(SIX) for r in (2, 3))
    docs = [{"_id": "corp|2026-12-08", "date": "2026-12-08", "splits": [[s, 10.0, 1.0] for s in SEVEN]}]
    return MF.market(rows), frozen(records=[], day_docs=docs)


def test_the_six_and_the_seven_are_two_different_lists_and_each_reads_unknown():
    mk, fz = six_and_seven()
    got = SPC.conflict_facts(mk, fz, DAYS[0], SESSION)
    assert sorted(got["two_ratios"]) == SIX and sorted(got["not_listed"]) == SEVEN
    for v in list(got["two_ratios"].values()) + list(got["not_listed"].values()):
        assert v["judged_year"] == v["whole_file"] == [SC.UNKNOWN, SC.CONFLICT] and v["days"] == 1
    assert "split_from" not in json.dumps(got)


@pytest.mark.parametrize("sym", SIX + SEVEN)
def test_NEGATIVE_each_conflicting_name_is_blocked_by_the_judge(sym):
    from sepa import dual_momentum as DM
    mk, fz = six_and_seven()
    rows = DM.read_splits([sym, "ZZCLEAR"], db=fz, market=mk)
    v = E.judge(sym, METAS["ZZCLEAR"]["frame"], {"session": SESSION, "splits": rows[sym]}, NOW)
    assert v["status"] == E.BLOCKED and E.SPLITS_NOT_READ in v["reasons"]
    assert v["checks"][E.SPLITS_NOT_READ]["reason"] == SC.CONFLICT
    ok = E.judge("ZZCLEAR", METAS["ZZCLEAR"]["frame"], {"session": SESSION, "splits": rows["ZZCLEAR"]}, NOW)
    assert E.SPLITS_NOT_READ not in ok["reasons"]                # the control: only the named ones


def test_NEGATIVE_a_conflict_day_before_the_judged_year_blocks_the_name_for_that_year_too():
    """2026-12-26: "six conflicting tickers must fail closed". One of the six has its only conflict on the file's first
    day, before the first judged bar of a 12-24 session. It used to read covered for the 12 months."""
    mk = MF.market((("ZZEARLY", "2025-12-16", 1, 2), ("ZZEARLY", "2025-12-16", 1, 3)))
    fz = frozen(records=[])
    got = SPC.conflict_facts(mk, fz, date(2025, 12, 23), SESSION)["two_ratios"]["ZZEARLY"]
    assert got["whole_file"] == got["judged_year"] == [SC.UNKNOWN, SC.CONFLICT]
    assert (got["days"], got["days_in_judged_year"]) == (1, 0)


def test_a_stored_split_the_file_lacks_before_the_judged_year_still_blocks_the_file_only():
    """The other list keeps its rule: it counts only on a day somebody judges."""
    docs = [{"_id": "corp|2025-12-17", "date": "2025-12-17", "splits": [["ZZLACK", 1.0, 2.0]]}]
    got = SPC.conflict_facts(MF.market(()), frozen(records=[], day_docs=docs), date(2025, 12, 23), SESSION)
    assert got["not_listed"]["ZZLACK"]["judged_year"] == [SC.COVERED, None]
    assert got["not_listed"]["ZZLACK"]["whole_file"] == [SC.UNKNOWN, SC.CONFLICT]


# ═════════════════════════════════════════════ 4. after the last proven day ═══════════════════════════════════════
def test_NEGATIVE_the_proof_does_not_extend_past_12_24(proof):
    v = side(proof, now=LATE)
    assert v["session"] == "2026-12-28"
    assert v["state"]["ZZCLEAR"] == v["state"]["ZZADJ"] == v["state"]["ZZJUMP"] == SPC.S_UNKNOWN
    assert SPC.S_CLEAR not in v["state"].values() and SPC.S_JUMP not in v["state"].values()
    assert v["not_covered"] == {SC.NOT_READ_SINCE: 4, SC.CONFLICT: 2}
    assert set(v["status"].values()) == {E.BLOCKED} and not any(v["sections"].values())


@pytest.mark.parametrize("now", [LATE, LATE + timedelta(days=30)])
def test_NEGATIVE_a_stale_or_an_unchecked_name_stays_unknown_even_with_a_fresh_old_record(proof, now):
    fresh = dict(record("ZZCLEAR"), splits=dict(record("ZZCLEAR")["splits"], read_at="2027-06-01T20:00:00Z"))
    v = side(proof, now=now, records=[fresh])
    assert v["state"]["ZZCLEAR"] == v["state"]["ZZADJ"] == SPC.S_UNKNOWN


def test_NEGATIVE_a_monday_early_morning_still_judges_12_24_and_the_close_ends_it(proof):
    early = side(proof, now=datetime(2026, 12, 28, 13, 0, tzinfo=UTC))      # 08:00 ET: 12-28 has not closed
    assert early["session"] == "2026-12-24" and early["state"]["ZZCLEAR"] == SPC.S_CLEAR
    assert side(proof, now=LATE)["state"]["ZZCLEAR"] == SPC.S_UNKNOWN
