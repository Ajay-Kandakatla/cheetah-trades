"""🌙 Overnight news — the nightly job (spec 3.7 `settle --pending` + 3.8 crontab lines), 2026-12-21.

Ajay 2026-12-20: "Fill the record automatically: add a nightly job that fills in each day's results after the
close." — "yes to all".

The crontab file is opened through `Path` only. Fakes only for the settle path: no network, no Mongo, no model.
"""
from __future__ import annotations

import io
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from chart_maps import news_overnight_core as C
from chart_maps import news_overnight_settle as S
from market_hours import gate as G
from tests.test_crontab_entrypoints import GATE, PYTHON
from tests.test_news_overnight_settle_2026_12_20 import FakeColl, FakeFetch, FakeFinal, _bar, _et, _label

ET = ZoneInfo("America/New_York")
CRONTAB = Path(__file__).resolve().parents[1] / "crontab"
NEWS = "chart_maps.news_overnight"

BLOCK = """\
# ── Overnight news: label the open window, settle the closed one (chart_maps/news_overnight*.py, 2026-12-21) ──
# Ajay 2026-12-20: "Fill the record automatically: add a nightly job that fills in each day's results after the
# close." — "yes to all". NOT wrapped in market_hours.gate — the gate reads TODAY, and the Fri 16:00 -> Mon 09:30
# window is open all weekend and Friday settles on Saturday; the module gates itself on the SESSION (window,
# local-model slot hours, kill switch, lease). No run starts 09:00-16:00 Mon-Fri. Each score run: settle the prior
# session, make up to 20 StockTwits requests (--no-links turns that part off), label up to 40 headlines (about
# 17 min on the local model).
# THIS FILE IS NOT THE LIVE CRONTAB — installing these three lines is HIS step; the image must carry
# chart_maps.news_overnight_links and `settle --pending` BEFORE the host crontab names them.
10,40  0-8,16-23 *  *    1-5  /usr/local/bin/python -m chart_maps.news_overnight score
10     *     *    *    0,6  /usr/local/bin/python -m chart_maps.news_overnight score
25     0,7   *    *    *    /usr/local/bin/python -m chart_maps.news_overnight_settle settle --pending
"""


def _text() -> str:
    return CRONTAB.read_text(encoding="utf-8")


def _jobs(text=None) -> list[str]:
    text = _text() if text is None else text
    return [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def _news_jobs(text=None) -> list[str]:
    return [ln for ln in _jobs(text) if NEWS in ln]


def _fields(line: str) -> tuple[list[str], str]:
    parts = line.split(None, 5)
    return parts[:5], parts[5]


def _score_lines() -> list[str]:
    return [ln for ln in _news_jobs() if _fields(ln)[1] == f"{PYTHON} -m {NEWS} score"]


def _starts(line: str, dow: int, hour: int) -> list[int]:
    """Minutes the line starts at, in this cron day-of-week and hour (the core's own field matcher)."""
    (mi, hr, dom, mon, dw), _cmd = _fields(line)
    assert dom == "*" and mon == "*"
    if not (C._cron_match(hr, hour) and C._cron_match(dw, dow)):
        return []
    return [m for m in range(60) if C._cron_match(mi, m)]


def _fires_at(line: str, now: datetime) -> bool:
    et = now.astimezone(ET)
    return et.minute in _starts(line, (et.weekday() + 1) % 7, et.hour)


# ── 3.8 the lines ────────────────────────────────────────────────────────────

def test_block_appended_verbatim_at_the_end():
    assert _text().rstrip("\n").endswith(BLOCK.rstrip("\n"))
    assert _text().count(BLOCK) == 1


def test_exactly_three_news_job_lines():
    lines = _news_jobs()
    assert len(lines) == 3, lines
    cmds = [_fields(ln)[1] for ln in lines]
    assert cmds.count(f"{PYTHON} -m {NEWS} score") == 2
    assert cmds.count(f"{PYTHON} -m {NEWS}_settle settle --pending") == 1


def test_each_news_line_has_five_schedule_fields_and_the_absolute_python():
    for ln in _news_jobs():
        fields, cmd = _fields(ln)
        assert len(fields) == 5
        for f in fields:
            assert f == "*" or all(p and p.replace("-", "").isdigit() for p in f.split(",")), f
            assert "/" not in f                                  # the core matcher reads no steps
        assert cmd.startswith(f"{PYTHON} -m "), cmd


@pytest.mark.parametrize("bad", [GATE, "curl", "backfill", "news_overnight_measure"])
def test_negative_no_news_line_is_gated_curled_backfilled_or_a_measure(bad):
    assert all(bad not in ln for ln in _news_jobs())


def test_negative_no_weekly_measure_line_anywhere():
    assert all("news_overnight_measure" not in ln for ln in _jobs())


def test_negative_the_helpers_see_a_gated_line():
    gated = "10 * * * 0,6  /usr/local/bin/python -m market_hours.gate chart_maps.news_overnight score\n"
    assert any(GATE in ln for ln in _news_jobs(gated))
    assert _news_jobs("# 10 * * * * /usr/local/bin/python -m chart_maps.news_overnight score\n") == []


def test_comment_block_above_the_lines_says_ungated_and_not_live():
    lines = _text().splitlines()
    first = next(i for i, ln in enumerate(lines) if NEWS in ln and not ln.lstrip().startswith("#"))
    i = first - 1
    block = []
    while i >= 0 and lines[i].lstrip().startswith("#"):
        block.insert(0, lines[i])
        i -= 1
    text = "\n".join(block)
    assert "NOT wrapped in market_hours.gate" in text
    assert "THIS FILE IS NOT THE LIVE CRONTAB" in text
    assert "yes to all" in text


# ── hours ────────────────────────────────────────────────────────────────────

def test_two_score_lines():
    assert len(_score_lines()) == 2


def test_no_news_start_in_et_hours_9_to_15_mon_fri():
    for ln in _news_jobs():
        for dow in range(1, 6):
            for hour in range(9, 16):
                assert _starts(ln, dow, hour) == [], (ln, dow, hour)


def test_weeknight_score_starts_at_10_and_40_every_hour_outside_rth():
    for dow in range(1, 6):
        for hour in list(range(16, 24)) + list(range(0, 9)):
            mins = sorted(m for ln in _score_lines() for m in _starts(ln, dow, hour))
            assert mins == [10, 40], (dow, hour, mins)


def test_weekend_score_starts_once_an_hour():
    for dow in (0, 6):
        for hour in range(24):
            mins = sorted(m for ln in _score_lines() for m in _starts(ln, dow, hour))
            assert mins == [10], (dow, hour, mins)


def test_weeknight_count_is_34_runs():
    n = sum(len(_starts(ln, 2, h)) for ln in _score_lines() for h in range(24))
    assert n == 34


def test_settle_pending_at_00_25_and_07_25_every_day():
    (ln,) = [x for x in _news_jobs() if x.endswith("settle --pending")]
    for dow in range(7):
        for hour in range(24):
            assert _starts(ln, dow, hour) == ([25] if hour in (0, 7) else []), (dow, hour)


def test_negative_matcher_rejects_hour_9():
    assert not C._cron_match("0-8,16-23", 9) and not C._cron_match("0-8,16-23", 15)
    assert C._cron_match("0-8,16-23", 8) and C._cron_match("0-8,16-23", 16)


# ── why the lines are ungated ────────────────────────────────────────────────

@pytest.mark.parametrize("now", [
    datetime(2026, 12, 19, 2, 10, tzinfo=ET),      # Sat
    datetime(2026, 12, 20, 14, 10, tzinfo=ET),     # Sun
    datetime(2026, 12, 25, 20, 10, tzinfo=ET),     # Fri, Christmas
])
def test_gate_would_skip_while_the_window_is_open(now, monkeypatch):
    monkeypatch.delenv(G.OVERRIDE_ENV, raising=False)
    assert G.closed_reason(now) is not None
    assert C.in_window(now.timestamp(), C.current_session(now))
    assert any(_fires_at(ln, now) for ln in _score_lines())


def test_negative_a_plain_weeknight_the_gate_would_run(monkeypatch):
    monkeypatch.delenv(G.OVERRIDE_ENV, raising=False)
    now = datetime(2026, 12, 22, 20, 10, tzinfo=ET)
    assert G.closed_reason(now) is None
    assert C.in_window(now.timestamp(), C.current_session(now))


def test_negative_rth_midday_no_window_and_no_start():
    now = datetime(2026, 12, 23, 12, 10, tzinfo=ET)
    assert not C.in_window(now.timestamp(), C.current_session(now))
    assert not any(_fires_at(ln, now) for ln in _news_jobs())


# ── slot-holder pin ──────────────────────────────────────────────────────────

def test_no_news_line_names_a_slot_holder_module():
    mods = {m for m, _h, _d in C.NO_SLOT_HOLDERS}
    assert mods
    for ln in _news_jobs():
        assert all(m not in ln for m in mods), ln


# ── 3.7 settle_pending ───────────────────────────────────────────────────────

NOW = _et(2026, 12, 19, 10, 0)
D15, D16, D17, D18, D21 = (date(2026, 12, 15), date(2026, 12, 16), date(2026, 12, 17),
                           date(2026, 12, 18), date(2026, 12, 21))
MAPS = {d: {"ACME": _bar(10, 11), "BOLT": _bar(20, 21)} for d in (D15, D16, D17, D18)}


class SpyColl(FakeColl):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.find_args = []

    def find(self, flt=None, projection=None):
        self.find_args.append((flt, projection))
        return super().find(flt, projection)


def _react(session, sym):
    return {"session": session.isoformat(), "symbol": sym, "state": "final"}


def _io(labels, reactions=None, final=None):
    return dict(labels=labels,
                reactions=reactions if reactions is not None else SpyColl(unique=("session", "symbol")),
                runs=FakeColl(), final=final if final is not None else FakeFinal(MAPS),
                fetch=FakeFetch([]), names={"ACME": "Acme Corp", "BOLT": "Bolt Industries"})


def test_two_unsettled_one_settled_settles_the_two_ascending():
    labels = SpyColl([_label("ACME", "a", session=D18), _label("BOLT", "b", session=D17),
                      _label("ACME", "c", session=D16), _label("BOLT", "d", session=D18)])
    reactions = SpyColl([_react(D17, "BOLT")], unique=("session", "symbol"))
    io_ = _io(labels, reactions)
    res = S.settle_pending(now=NOW, **io_)
    assert res["ok"] is True and res["reason"] is None
    assert res["pending"] == ["2026-12-16", "2026-12-18"]
    assert [r["session"] for r in res["sessions"]] == ["2026-12-16", "2026-12-18"]
    assert io_["final"].calls == [D15, D16, D17, D18]
    got = {(d["session"], d["symbol"]) for d in reactions.docs}
    assert got == {("2026-12-17", "BOLT"), ("2026-12-16", "ACME"), ("2026-12-18", "ACME"), ("2026-12-18", "BOLT")}


def test_the_two_reads_use_the_spec_projections():
    labels = SpyColl([_label("ACME", "a", session=D18)])
    reactions = SpyColl([_react(D18, "ACME")], unique=("session", "symbol"))
    S.settle_pending(now=NOW, **_io(labels, reactions))
    assert labels.find_args == [({}, {"session": 1, "ticker": 1})]
    assert reactions.find_args == [({}, {"session": 1, "symbol": 1})]


def test_settle_called_per_session_ascending_with_the_same_io(monkeypatch):
    seen = []

    def _fake(session, **k):
        seen.append((session, k["now"], sorted(k)))
        return {"ran": True, "ok": True}

    monkeypatch.setattr(S, "settle", _fake)
    labels = FakeColl([_label("ACME", "a", session=D18), _label("ACME", "b", session=D16)])
    S.settle_pending(now=NOW, **_io(labels))
    assert [s for s, _n, _k in seen] == [D16, D18]
    assert all(n == NOW for _s, n, _k in seen)
    assert all(k == ["fetch", "final", "labels", "names", "now", "reactions", "runs"] for _s, _n, k in seen)


def test_session_not_yet_due_same_et_date_is_skipped():
    labels = FakeColl([_label("ACME", "a", session=D18)])
    io_ = _io(labels)
    res = S.settle_pending(now=_et(2026, 12, 18, 20, 0), **io_)
    assert res["pending"] == [] and res["sessions"] == [] and io_["final"].calls == []
    res = S.settle_pending(now=_et(2026, 12, 19, 0, 0), **_io(FakeColl([_label("ACME", "a", session=D18)])))
    assert res["pending"] == ["2026-12-18"]


def test_the_open_session_labelled_on_saturday_is_skipped():
    labels = FakeColl([_label("ACME", "a", session=D21), _label("ACME", "b", session=D18)])
    res = S.settle_pending(now=NOW, **_io(labels))
    assert res["pending"] == ["2026-12-18"]


def test_nothing_pending_makes_no_final_call_and_writes_nothing(monkeypatch):
    labels = SpyColl([_label("ACME", "a", session=D18), _label("BOLT", "b", session=D18)])
    reactions = SpyColl([_react(D18, "ACME"), _react(D18, "BOLT")], unique=("session", "symbol"))
    io_ = _io(labels, reactions)
    monkeypatch.setattr(S, "settle", lambda *a, **k: pytest.fail("settle must not run"))
    res = S.settle_pending(now=NOW, **io_)
    assert res == {"ok": True, "reason": None, "pending": [], "sessions": []}
    assert io_["final"].calls == [] and io_["fetch"].calls == []
    assert labels.ops == ["find"] and reactions.ops == ["find"] and io_["runs"].ops == []


def test_no_labels_nothing_pending():
    io_ = _io(FakeColl([]))
    res = S.settle_pending(now=NOW, **io_)
    assert res["pending"] == [] and io_["final"].calls == []


def test_store_down_under_pytest():
    final = FakeFinal(MAPS)
    res = S.settle_pending(now=NOW, final=final)
    assert res == {"ok": False, "reason": "store_down", "pending": [], "sessions": []}
    assert final.calls == []


@pytest.mark.parametrize("missing", ["labels", "reactions", "runs"])
def test_any_collection_none_is_store_down(missing, monkeypatch):
    monkeypatch.setattr(C, "coll", lambda name: None)
    io_ = _io(FakeColl([_label("ACME", "a", session=D18)]))
    io_.pop(missing)
    res = S.settle_pending(now=NOW, **io_)
    assert res["ok"] is False and res["reason"] == "store_down" and io_["final"].calls == []


def test_a_label_added_later_makes_a_settled_session_pending_again():
    labels = FakeColl([_label("ACME", "a", session=D18)])
    reactions = FakeColl(unique=("session", "symbol"))
    final = FakeFinal(MAPS)
    io_ = _io(labels, reactions, final)
    assert S.settle_pending(now=NOW, **io_)["pending"] == ["2026-12-18"]
    assert S.settle_pending(now=NOW, **io_)["pending"] == []
    n_calls = len(final.calls)
    labels.docs.append(_label("BOLT", "b", session=D18))
    res = S.settle_pending(now=NOW, **io_)
    assert res["pending"] == ["2026-12-18"] and res["sessions"][0]["n_final"] == 1
    assert len(final.calls) == n_calls + 2
    assert sorted(d["symbol"] for d in reactions.docs) == ["ACME", "BOLT"]


def test_ticker_case_and_space_match_the_settle_rule():
    labels = FakeColl([_label(" acme ", "a", session=D18)])
    reactions = FakeColl([_react(D18, "ACME")], unique=("session", "symbol"))
    io_ = _io(labels, reactions)
    assert S.settle_pending(now=NOW, **io_)["pending"] == [] and io_["final"].calls == []


def test_malformed_label_docs_are_ignored():
    labels = FakeColl([{"session": "garbage", "ticker": "ACME"}, {"session": None, "ticker": "ACME"},
                       {"session": "2026-12-18"}, {"session": "2026-12-18", "ticker": ""}])
    io_ = _io(labels)
    res = S.settle_pending(now=NOW, **io_)
    assert res["ok"] is True and res["pending"] == [] and io_["final"].calls == []


@pytest.mark.parametrize("which", ["labels", "reactions"])
def test_a_read_raising_never_raises(which):
    io_ = _io(FakeColl([_label("ACME", "a", session=D18)]))
    io_[which] = FakeColl(find_raises=True)
    res = S.settle_pending(now=NOW, **io_)
    assert res["ok"] is False and res["reason"] == "error" and res["sessions"] == []
    assert io_["final"].calls == []


# ── CLI ──────────────────────────────────────────────────────────────────────

def _cli(argv):
    out = io.StringIO()
    code = S.main(argv, stdout=out)
    lines = out.getvalue().splitlines()
    assert len(lines) == 1, lines
    return code, json.loads(lines[0])


def test_cli_pending_one_json_line(monkeypatch):
    calls = []
    monkeypatch.setattr(S, "settle_pending", lambda **k: calls.append(k) or
                        {"ok": True, "reason": None, "pending": ["2026-12-18"], "sessions": [{"ok": True}]})
    monkeypatch.setattr(S, "settle", lambda *a, **k: pytest.fail("settle must not run directly"))
    code, body = _cli(["settle", "--pending"])
    assert code == 0 and body["pending"] == ["2026-12-18"] and calls == [{}]


def test_cli_pending_store_down_exit_3():
    code, body = _cli(["settle", "--pending"])
    assert code == 3 and body["reason"] == "store_down"


@pytest.mark.parametrize("argv", [
    ["settle", "--pending", "--session", "2026-12-18"],
    ["settle", "--pending", "--from", "2026-12-17", "--to", "2026-12-18"],
    ["settle", "--pending", "--from", "2026-12-17"],
    ["settle", "--pending", "yes"],
])
def test_cli_pending_mixed_exit_2(argv, monkeypatch):
    monkeypatch.setattr(S, "settle_pending", lambda **k: pytest.fail("settle_pending must not run"))
    monkeypatch.setattr(S, "settle", lambda *a, **k: pytest.fail("settle must not run"))
    code, body = _cli(argv)
    assert code == 2 and body["ok"] is False and body["reason"] == "bad_args"


def test_cli_no_flag_exit_2_with_the_new_message(monkeypatch):
    monkeypatch.setattr(S, "settle_pending", lambda **k: pytest.fail("settle_pending must not run"))
    code, body = _cli(["settle"])
    assert code == 2 and body["error"] == "give --session, or --from and --to, or --pending"


def test_cli_session_and_range_unchanged(monkeypatch):
    seen = []
    monkeypatch.setattr(S, "settle_pending", lambda **k: pytest.fail("settle_pending must not run"))
    monkeypatch.setattr(S, "settle", lambda s, **k: seen.append(s) or {"ran": False, "reason": "nothing_missing"})
    code, body = _cli(["settle", "--session", "2026-12-18"])
    assert code == 0 and seen == ["2026-12-18"]
    code, body = _cli(["settle", "--from", "2026-12-17", "--to", "2026-12-18"])
    assert code == 0 and len(body["sessions"]) == 2
    code, body = _cli(["settle", "--from", "2026-12-17"])
    assert code == 2 and body["error"] == "--from needs --to"
