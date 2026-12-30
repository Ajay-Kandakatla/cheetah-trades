"""short_term_cross/{tab,api}.py + GET /chart-maps/short-term-cross (spec st_cross rev 2 §3.9, WP-3, 2026-12-30). Fake
child, fixed clock, sockets refused. The served answers are held against WP-1's fixture."""
from __future__ import annotations

import hashlib
import json
import socket
import subprocess
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
from chart_maps import golden_cross_tab as GCT
from chart_maps.luk import constants as LC
from short_term_cross import api as API
from short_term_cross import build as B
from short_term_cross import tab as T
from tests import test_short_term_cross_engine_2026_12_30 as EN

ET = ZoneInfo("America/New_York")
FIX = json.loads(EN.FIXTURE.read_text(encoding="utf-8"))
OTHER = "someone@example.com"


def at(day, hm):
    return datetime.fromisoformat(f"{day}T{hm}:00").replace(tzinfo=ET)


NOW = at("2026-12-29", "16:25")                                 # after the close and the settle time: the session is 12-29


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    def refuse(*a, **k):
        raise AssertionError("a test reached for a socket")
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(T, "_HELD", {"entry": None, "at": None, "bad": None, "job": None})
    monkeypatch.setattr(T, "ST_CROSS_ON", True)
    monkeypatch.setattr(T, "MEASURED", tmp_path / "measured.json")
    monkeypatch.setattr(B, "CUTPOINTS", tmp_path / "cutpoints.json")


def entry(as_of="2026-12-29", built="2026-12-29T16:20:00-05:00", which="ready", **k):
    p = FIX[which]
    return {"as_of": as_of, "built_at": built, "index_ok": True, **{x: p[x] for x in ("params", "counts", "rows")}, **k}


class Child:
    """`subprocess.run` as the tab calls it."""

    def __init__(self, *answers):
        self.answers, self.argv, self.kw = list(answers), [], []

    def __call__(self, argv, **kw):
        self.argv.append(argv)
        self.kw.append(kw)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a if hasattr(a, "returncode") else SimpleNamespace(returncode=0, stdout="log noise\n" + json.dumps(a) + "\n", stderr="")


def ask(now, child):
    """One GET's answer, then the child it may have started is waited for."""
    out = T.served(now, runner=child)
    job = T._HELD["job"]
    if job:
        assert job.done.wait(5)
    return out


def never(*_a, **_k):
    raise AssertionError("nothing may be read or started")


# ── the answers are the fixture's ───────────────────────────────────────────────────────────────────────────────
def test_building_then_ready_are_the_served_fixture():
    child = Child(entry())
    assert ask(NOW, child) == FIX["building"]
    out = ask(NOW, child)
    assert out == FIX["ready"] and list(out) == list(FIX["ready"]) and len(child.argv) == 1


def test_with_cut_points_and_the_error_are_the_served_fixture():
    ask(NOW, Child(entry(which="ready_with_cuts")))
    assert T.served(NOW, runner=never) == FIX["ready_with_cuts"]
    T._HELD.update(entry=None, at=None)
    ask(NOW, Child({"error": B.NO_BARS, "as_of": "2026-12-29"}))
    assert T.served(NOW, runner=never) == FIX["error"]


def test_the_child_is_this_package_for_the_last_closed_session():
    child = Child(entry())
    ask(NOW, child)
    argv, kw = child.argv[0], child.kw[0]
    assert argv[1:] == ["-m", "short_term_cross.build", "--as-of", "2026-12-29"]
    assert kw["timeout"] == LC.LUK_PASS_BUDGET_SEC and kw["cwd"] == str(EN.BACKEND) and kw["capture_output"] is True
    early = Child(entry("2026-12-28"))
    T._HELD.update(entry=None, at=None)
    out = ask(at("2026-12-29", "15:59"), early)
    assert early.argv[0][-1] == "2026-12-28" and out["expected_as_of"] == "2026-12-28"


def test_one_child_at_a_time():
    import threading
    go, seen = threading.Event(), []

    def slow(argv, **kw):
        seen.append(argv)
        assert go.wait(5)
        return SimpleNamespace(returncode=0, stdout=json.dumps(entry()), stderr="")
    try:
        assert [T.served(NOW, runner=slow)["status"] for _ in range(5)] == ["building"] * 5
    finally:
        job = T._HELD["job"]
        go.set()
    assert job.done.wait(5) and len(seen) == 1 and T.served(NOW, runner=never)["status"] == "ready"


def test_a_one_day_old_list_keeps_its_own_date_while_the_next_is_built():
    ask(at("2026-12-28", "21:00"), Child(entry("2026-12-28", "2026-12-28T21:00:00-05:00")))
    out = ask(NOW, Child(entry()))
    assert (out["status"], out["as_of"], out["expected_as_of"]) == ("ready", "2026-12-28", "2026-12-29") and out["rows"]
    assert T.served(NOW, runner=never)["as_of"] == "2026-12-29"


def test_a_list_built_before_the_session_rolled_is_read_again_once_it_is_old():
    ask(NOW, Child(entry()))
    ttl = timedelta(seconds=GCT.MEMO_TTL_SEC)
    assert T.served(NOW + ttl - timedelta(seconds=1), runner=never)["status"] == "ready"
    late = Child(entry(built="2026-12-29T20:30:00-05:00"))
    assert ask(at("2026-12-29", "20:30"), late)["status"] == "ready" and len(late.argv) == 1
    assert T.served(at("2026-12-30", "09:00"), runner=never)["built_at"] == "2026-12-29T20:30:00-05:00"      # that one is final


def test_a_list_without_the_index_is_read_again_once_it_is_old():
    built = "2026-12-29T21:00:00-05:00"
    ask(at("2026-12-29", "21:00"), Child(entry(built=built, index_ok=False)))
    again = Child(entry(built=built))
    ask(at("2026-12-30", "09:00"), again)
    assert len(again.argv) == 1


# ── NEGATIVES ───────────────────────────────────────────────────────────────────────────────────────────────────
BAD = {"exit": SimpleNamespace(returncode=1, stdout=json.dumps(entry()), stderr=""), "silent": SimpleNamespace(returncode=0, stdout="", stderr=""),
       "not json": SimpleNamespace(returncode=0, stdout="oops\n", stderr=""), "another day": entry("2026-12-28"),
       "a part missing": {k: v for k, v in entry().items() if k != "rows"}, "its own error": {"error": "down", "as_of": "2026-12-29"},
       "a list": SimpleNamespace(returncode=0, stdout="[]\n", stderr=""), "too slow": subprocess.TimeoutExpired("x", 1), "no process": OSError("x")}


@pytest.mark.parametrize("how", BAD)
def test_NEG_a_child_that_fails_is_an_error_never_an_empty_list(how):
    child = Child(BAD[how])
    assert ask(NOW, child)["status"] == "building"
    out = ask(NOW + timedelta(seconds=1), child)
    assert out == FIX["error"] and len(child.argv) == 1, "and it is not tried again at once"
    good = Child(entry())
    ask(NOW + timedelta(seconds=GCT.FAIL_RETRY_SEC), good)
    assert len(good.argv) == 1 and T.served(NOW + timedelta(seconds=GCT.FAIL_RETRY_SEC), runner=never)["status"] == "ready"


def test_NEG_a_failed_new_list_leaves_the_older_one_on_screen():
    ask(at("2026-12-28", "21:00"), Child(entry("2026-12-28", "2026-12-28T21:00:00-05:00")))
    ask(NOW, Child(BAD["exit"]))
    out = T.served(NOW, runner=never)
    assert (out["status"], out["as_of"], out["expected_as_of"]) == ("ready", "2026-12-28", "2026-12-29")


def test_NEG_off_reads_nothing_and_starts_nothing(monkeypatch):
    monkeypatch.setattr(T, "ST_CROSS_ON", False)
    for name in ("cached_or_start", "measured"):
        monkeypatch.setattr(T, name, never)
    assert T.served(NOW, runner=never) == {"status": "off"} == FIX["off"]


# ── the measured line ───────────────────────────────────────────────────────────────────────────────────────────
LINE = "Measured: not shown (could only see about X%)."


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    """The four files in a folder of their own, and a measured.json written for them."""
    for n in T.MEASURED_FILES:
        (tmp_path / n).write_text(f"the {n} of the study")
    monkeypatch.setattr(B, "HERE", tmp_path)
    doc = {"shas": {n: hashlib.sha256((tmp_path / n).read_bytes()).hexdigest() for n in T.MEASURED_FILES}, "line": LINE, "win_rate": 0.7}
    write = lambda **k: T.MEASURED.write_text(json.dumps({**doc, **k}))                          # noqa: E731
    write()
    return SimpleNamespace(folder=tmp_path, doc=doc, write=write)


def test_a_measured_line_of_the_running_files_replaces_the_banner(frozen):
    ask(NOW, Child(entry()))
    out = T.served(NOW, runner=never)
    assert out["banner"] == LINE and out["measured"] == {"line": LINE} and "win_rate" not in json.dumps(out)


@pytest.mark.parametrize("name", T.MEASURED_FILES)
def test_NEG_a_measured_file_of_another_sha_is_not_shown(frozen, name):
    (frozen.folder / name).write_text("one changed byte")
    assert T.measured() is None
    ask(NOW, Child(entry()))
    out = T.served(NOW, runner=never)
    assert out["measured"] is None and out["banner"] == T.BANNER == EN.BANNER


@pytest.mark.parametrize("change", [{"line": None}, {"line": " "}, {"line": 3}, {"shas": {}}, {"shas": None}])
def test_NEG_a_measured_file_without_its_parts_is_not_shown(frozen, change):
    frozen.write(**change)
    assert T.measured() is None


def test_NEG_a_measured_file_missing_a_sha_or_unreadable_is_not_shown(frozen):
    frozen.write(shas={k: v for k, v in frozen.doc["shas"].items() if k != "engine.py"})
    assert T.measured() is None
    for text in ("", "[]", "null"):
        T.MEASURED.write_text(text)
        assert T.measured() is None
    frozen.write()
    (frozen.folder / "cutpoints.json").unlink()
    assert T.measured() is None


# ── the route ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


def get(client, who):
    r = client.get(T.API_PATH, headers={"X-User-Email": who} if who else {})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and "@" not in r.text
    return r.json()


def test_the_owner_gets_the_list(client, monkeypatch):
    monkeypatch.setattr(T, "served", lambda: {**FIX["ready"], "rows": [{"close": float("nan"), "adv50": float("inf")}]})
    out = get(client, auth.HOUSE_OWNER_EMAIL)
    assert out["status"] == "ready" and out["rows"] == [{"close": None, "adv50": None}]


@pytest.mark.parametrize("who", [OTHER, None, ""])
def test_NEG_anyone_else_gets_off_and_nothing_is_read(client, monkeypatch, who):
    monkeypatch.setattr(T, "served", never)
    assert get(client, who) == {"status": "off"}


def test_NEG_the_flag_off_is_off_for_the_owner_too(client, monkeypatch):
    monkeypatch.setattr(T, "ST_CROSS_ON", False)
    monkeypatch.setattr(T, "served", never)
    assert get(client, auth.HOUSE_OWNER_EMAIL) == {"status": "off"}


def test_NEG_the_route_only_answers_a_get(client):
    assert [client.request(m, T.API_PATH).status_code for m in ("POST", "PUT", "PATCH", "DELETE")] == [405] * 4
