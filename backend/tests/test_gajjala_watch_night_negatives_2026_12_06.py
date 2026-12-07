"""🌙 Gajjala's Watch — the overnight strip is DISPLAY ONLY: one NEGATIVE per promise (spec overnight_fix rev 2 §4.2,
2026-12-06).

Ajay 2026-12-06, verbatim: "I am talking about Gajjala's watch list" · "fix those bugs..".

The ⓘ line promises that "these drawn bars ring no alert, seat nothing, and feed no rule, trigger, stop or entry mark".
Each test below is named for the promise it pins: no push / alert; no seat / no evict; no gate, trigger, stop, entry mark
or track record; no volume rule / day volume count; the window and the session clock unchanged; only payload.py and
api.py reach the module; a closed window and a dry run touch nothing.
"""
from __future__ import annotations

import ast
import copy
import os
import re
from datetime import timedelta
from pathlib import Path

import pandas as pd
import pytest

from chart_maps.gajjala import bars as B
from chart_maps.gajjala import run as RUN
from chart_maps.gajjala import tab as GT
from chart_maps.gajjala_watch import build as BLD
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as C
from chart_maps.gajjala_watch import loop as L
from chart_maps.gajjala_watch import night as N
from chart_maps.gajjala_watch import payload as PL
from daytrading import data as DT
from tests.test_gajjala_watch_night_2026_12_06 import (FRI, MON, NIGHT, SUN, Fetch, _day, at, fake_db, massive,
                                                        night_minutes, ok_fetch, tile_doc)
from tests.test_gajjala_watch_night_wire_2026_12_06 import quiet  # noqa: F401 — autouse fixture

BACKEND = Path(__file__).resolve().parents[1]
SRC = Path(N.__file__).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setenv(C.ENV_ENABLED, "1")
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)


def _imports(src: str) -> set:
    out = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            out.add(mod)
            out |= {f"{mod}.{a.name}" if mod else a.name for a in node.names}
    return out


def _hits(names, words) -> list:
    return [n for n in names for w in words if re.search(rf"(^|\.){re.escape(w)}($|\.)", n)]


def _writes(db) -> dict:
    return {k: getattr(v, "writes", 0) for k, v in db.items()}


# ── no push / no alert ───────────────────────────────────────────────────────────────────────────────────────────
def test_no_push_night_imports_no_sender_module():
    names = _imports(SRC)
    assert _hits(names, ("notify", "push", "cross_alerts", "alerts", "twilio", "webpush", "sender", "hooks")) == []
    assert "sepa.alerts" not in names


def test_no_push_a_full_pass_completes_with_every_sender_raising_and_writes_only_its_own_collection(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a sender was called")
    from push import hooks, sender
    for name in dir(hooks):
        if name.startswith("send") and callable(getattr(hooks, name)):
            monkeypatch.setattr(hooks, name, boom)
    monkeypatch.setattr(sender, "send_to_user", boom)
    from chart_maps.gajjala import break_watch, high_si_cross, vol_dried
    from chart_maps.gajjala_watch import cross_alerts
    for mod in (break_watch, high_si_cross, vol_dried, cross_alerts):
        monkeypatch.setattr(mod, "_send", boom)
    td = tile_doc()
    db = fake_db([td])
    out = N.run_pass(NIGHT, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    assert out["state"] == "done" and out["statuses"] == {"JEM": "ok"}
    w = _writes(db)
    assert w[N.COLL_NIGHT] > 0 and {k: v for k, v in w.items() if k != N.COLL_NIGHT} == \
        {k: 0 for k in w if k != N.COLL_NIGHT}


# ── no seat / no evict ───────────────────────────────────────────────────────────────────────────────────────────
def test_no_seat_night_imports_no_seating_module():
    names = _imports(SRC)
    assert _hits(names, ("auto", "allrules", "eodwatch", "eodpot", "newpot", "runseat", "runtrack", "store")) == []


def test_no_seat_the_list_and_entries_docs_are_equal_before_and_after_a_pass():
    td = tile_doc()
    db = fake_db([td])
    db[C.COLL_LIST].docs[C.AUTO_DOC_ID] = {"_id": C.AUTO_DOC_ID, "session": FRI.isoformat(), "entries": [{"symbol": "X"}]}
    db[C.COLL_LIST].docs[C.RULES_DOC_ID] = {"_id": C.RULES_DOC_ID, "entries": [{"symbol": "Y"}]}
    before = copy.deepcopy((db[C.COLL_LIST].docs, db[C.COLL_TILES].docs, db[C.COLL_STATE].docs))
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    PL.build(NIGHT, db=db)
    assert (db[C.COLL_LIST].docs, db[C.COLL_TILES].docs, db[C.COLL_STATE].docs) == before


# ── no gate / trigger / stop / entry mark / track record ─────────────────────────────────────────────────────────
class Watching(dict):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.asked: list = []

    def __getitem__(self, k):
        self.asked.append(k)
        return super().__getitem__(k)

    def get(self, k, default=None):
        self.asked.append(k)
        return super().get(k, default)


def _loop_db(with_night: bool):
    td = tile_doc()
    db = Watching(fake_db([td]))
    if not with_night:
        del db[N.COLL_NIGHT]
    else:
        N.run_pass(NIGHT, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    db.asked.clear()
    return db


def test_no_gate_the_minute_loop_is_identical_with_and_without_night_docs_and_never_reads_them(monkeypatch):
    from tests.test_gajjala_watch_loop_2026_11_15 import frames_spy
    frames_spy(monkeypatch)
    now = at(MON, 10, 1, 30)
    outs = []
    for with_night in (False, True):
        db = _loop_db(with_night)
        res = L.run_iteration(now, db=db, deps=L.Deps(load_day=lambda *a, **k: None))
        assert N.COLL_NIGHT not in db.asked
        st = {k: v for k, v in db[C.COLL_STATE].docs.items() if k != "lease"}
        outs.append((res, copy.deepcopy(db[C.COLL_TILES].docs), copy.deepcopy(db[C.COLL_ALERTS].docs),
                     {k: {kk: vv for kk, vv in v.items() if kk not in ("token",)} for k, v in st.items()}))
    assert outs[0] == outs[1]


def test_no_entry_mark_the_rule_keys_of_a_served_row_are_equal_with_and_without_the_merge(monkeypatch):
    td = tile_doc()
    db = fake_db([td])
    N.run_pass(NIGHT, db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    merged = PL.build(NIGHT, db=copy.deepcopy(db))["rows"][0]
    monkeypatch.setattr(PL, "_night_section", lambda *a, **k: {})
    plain = PL.build(NIGHT, db=copy.deepcopy(db))["rows"][0]
    assert merged["frames"] != plain["frames"]
    for k in ("levels", "gg_entry", "pb_lines", "vprofile", "tags", "auto", "aplus", "org", "runner", "eodpot", "rang"):
        assert merged.get(k) == plain.get(k), k
    for f, f0 in zip(merged["frames"], plain["frames"]):
        for k in ("markers", "ema_cross", "ema_blink", "ema_tail", "held", "run_bases", "uptrend", "tf", "label"):
            assert f.get(k) == f0.get(k), k
        assert f["tile"]["markers"] == f0["tile"]["markers"] and f["tile"]["lines"] == f0["tile"]["lines"]


# ── no volume rule / day volume count ────────────────────────────────────────────────────────────────────────────
def test_no_volume_the_choke_point_tags_the_night_closed_and_drops_it():
    for hh, mm, d in ((20, 0, SUN), (23, 59, SUN), (0, 0, MON), (3, 59, MON)):
        ts = pd.Timestamp(at(d, hh, mm)).tz_convert("UTC").tz_localize(None)
        assert DT._classify_session(ts) == "closed"
    df = massive([(at(SUN, 19, 59), 1.0, 5)] + night_minutes(at(SUN, 20, 0), at(SUN, 20, 3)) +
                 [(at(MON, 4, 0), 1.0, 7)])
    kept = DT._filter_sessions(df, True, True)
    assert len(kept) == 2 and set(kept["session"]) == {"afterhours", "premarket"}


def test_no_volume_session_volume_and_the_k11_input_ignore_night_rows():
    prev, today = _day(FRI), _day(MON, end=(10, 0))
    now = at(MON, 10, 0, 31)
    fr = B.build_frames("JEM", MON, now, prev, today, rules=C.FRAMES)
    night = massive(night_minutes(at(SUN, 20, 0), at(MON, 3, 59), vol=1_000_000))
    leaked = pd.concat([today, DT._filter_sessions(night, True, True)]).sort_index()
    fr2 = B.build_frames("JEM", MON, now, prev, leaked, rules=C.FRAMES)
    assert B.session_volume(fr) == B.session_volume(fr2) is not None


def test_no_volume_the_night_fetch_never_writes_the_day_cache(monkeypatch):
    monkeypatch.setattr(DT, "_mongo_put_day", lambda *a, **k: (_ for _ in ()).throw(AssertionError("day cache")))
    td = tile_doc()
    out = N.run_pass(NIGHT, db=fake_db([td]), fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    assert out["statuses"] == {"JEM": "ok"}


# ── the window and the session clock unchanged ───────────────────────────────────────────────────────────────────
def test_window_unchanged_at_sunday_night():
    assert RUN.in_window(NIGHT) is False
    assert CO.loop_reads_soon(NIGHT) is False
    assert GT.session_for(NIGHT) == (FRI, False, False)
    assert BLD.session_of(NIGHT) == (FRI, False, False)


# ── only payload.py and api.py reach the module; no EMA math ─────────────────────────────────────────────────────
def test_only_payload_and_api_reference_the_night_module():
    pat = re.compile(r"(gajjala_watch\.night\b|gajjala_watch import night\b|from \. import night\b|NIGHT_MODULE)")
    hits = []
    for root, dirs, files in os.walk(BACKEND):
        dirs[:] = [d for d in dirs if d not in (".venv", "node_modules", "__pycache__", "tests", "scripts", ".git")]
        for f in files:
            if f.endswith(".py"):
                p = Path(root) / f
                rel = p.relative_to(BACKEND).as_posix()
                if rel == "chart_maps/gajjala_watch/night.py":
                    continue
                if pat.search(p.read_text(encoding="utf-8", errors="ignore")):
                    hits.append(rel)
    assert sorted(hits) == ["chart_maps/gajjala_watch/api.py", "chart_maps/gajjala_watch/payload.py"]


def test_night_holds_no_ema_math_and_no_atomic_claim():
    for bad in (".ewm(", "signals.ema(", "_masked_ema(", "find_one_and_update", "pb_lines"):
        assert bad not in SRC, bad
    for node in ast.walk(ast.parse(SRC)):
        if isinstance(node, ast.Compare):
            assert not re.search(r"\bema_?(9|21)\b", ast.unparse(node))


# ── a closed window and a dry run touch nothing ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("now", [at(MON, 10, 0), at(FRI, 21, 0), at(SUN, 19, 59)])
def test_window_closed_run_pass_makes_zero_fetches_and_zero_writes(now):
    td = tile_doc()
    db = fake_db([td])
    fx = Fetch({"JEM": ok_fetch(td)})
    out = N.run_pass(now, db=db, fetch_fn=fx)
    assert out["state"] == "refused" and out["reason"] == "window closed"
    assert fx.calls == [] and set(_writes(db).values()) == {0}


def test_switch_off_run_pass_refuses(monkeypatch):
    monkeypatch.setattr(N, "NIGHT_ON", False)
    fx = Fetch()
    db = fake_db([tile_doc()])
    assert N.run_pass(NIGHT, db=db, fetch_fn=fx)["reason"] == "off" and fx.calls == []
    assert set(_writes(db).values()) == {0}


def test_dry_run_writes_nothing_and_returns_what_it_would_store():
    td = tile_doc()
    db = fake_db([td])
    out = N.run_pass(NIGHT, db=db, dry=True, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    assert set(_writes(db).values()) == {0} and db[N.COLL_NIGHT].docs == {}
    assert out["docs"][0]["status"] == "ok" and out["state_doc"]["ok_at"] is not None


def test_cli_now_is_honoured_only_with_dry_run(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(N, "run_pass", lambda now=None, **k: calls.append((now, k)) or {"state": "refused"})
    assert N.main(["--pass", "--now", "2026-12-06T22:30:00"]) == 2 and calls == []
    assert N.main(["--pass", "--now", "2026-12-06T22:30:00", "--dry-run", "--symbols", "JEM,MU"]) == 0
    (now, kw), = calls
    assert now == at(SUN, 22, 30) and kw == {"symbols": ["JEM", "MU"], "dry": True}
    assert N.main([]) == 2 and len(calls) == 1
    assert N.main(["--pass"]) == 0 and calls[-1] == (None, {"symbols": None, "dry": False})


def test_the_tile_docs_are_never_written_by_the_child():
    td = tile_doc()
    db = fake_db([td])
    before = copy.deepcopy(db[C.COLL_TILES].docs)
    for k in range(3):
        N.run_pass(NIGHT + timedelta(seconds=60 * k), db=db, fetch_fn=Fetch({"JEM": ok_fetch(td)}))
    assert db[C.COLL_TILES].docs == before and db[C.COLL_TILES].writes == 0
