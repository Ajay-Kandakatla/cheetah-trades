"""🔊 Loud Mac alerts — the host script ops/loud_alerts.py and its LaunchAgent (SPEC loudmac REV 2 §3.3, 2026-11-30).

Ajay 2026-11-30: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for
example.. I need special attention on such stocks... But the timing is very short for such stocks" — his pick "Stays
on screen + says the ticker". Loaded by path (the test_docker_watchdog.py precedent). No subprocess is ever really run,
no socket is opened: the fetch, the dialog Popen and the audio runner are injected.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import plistlib
import subprocess
import threading
import time
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOST_PATH = ROOT / "ops" / "loud_alerts.py"
PLIST = ROOT / "launchd" / "com.cheetah.loud-alerts.plist"
SRC = HOST_PATH.read_text(encoding="utf-8")

_spec = importlib.util.spec_from_file_location("loud_alerts", HOST_PATH)
la = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(la)

EMAIL = "admin@example.test"


@pytest.fixture(autouse=True)
def _no_subprocess(monkeypatch):
    def boom(*a, **k):
        raise AssertionError(f"a real subprocess was started: {a!r}")
    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)


@pytest.fixture
def state(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"admin_email": EMAIL}), encoding="utf-8")
    return tmp_path


class FakeProc:
    def __init__(self, argv):
        self.argv, self.done, self.terminated = argv, False, False

    def poll(self):
        return 0 if self.done else None

    def terminate(self):
        self.terminated = True


class Popens:
    def __init__(self):
        self.procs = []

    def __call__(self, argv):
        p = FakeProc(argv)
        self.procs.append(p)
        return p


class Runner:
    """Records each audio step's start / end; each step takes `dur` seconds."""

    def __init__(self, dur=0.01):
        self.steps, self.dur, self.lock = [], dur, threading.Lock()

    def __call__(self, argv):
        t0 = time.monotonic()
        time.sleep(self.dur)
        with self.lock:
            self.steps.append((list(argv), t0, time.monotonic()))


def ev(key="pot|2026-11-27|VESI|intraday_vcp", **kw):
    return dict({"key": key, "moment": "potential", "symbol": "VESI", "title": "🧠 VESI · 🌀 Intraday VCP",
                 "text": "trigger 1.40 · stop 1.28", "say": "V E S I, intraday V C P potential, trigger 1.40",
                 "voice": True, "url": "/chart-maps?tab=gajjala&sub=intraday_vcp&focus=VESI",
                 "at": "2026-11-27T21:51:00+00:00"}, **kw)


def body(*events, state_="ok", poll=1):
    return {"state": state_, "poll_sec": poll, "events": list(events)}


def agent(state_dir, *, fetch=None, runner=None, popen=None, dry=False, start_audio=True, wd=None):
    return la.Agent(str(state_dir), fetch=fetch or (lambda url, email: body()), popen=popen or Popens(),
                    audio_runner=runner or Runner(), dry=dry, start_audio=start_audio,
                    watchdog_config=str(wd or (Path(state_dir) / "no_watchdog.json")),
                    log=la.Log(None))


# ── source ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_script_parses_as_python_3_9_and_uses_the_standard_library_only():
    tree = ast.parse(SRC, feature_version=(3, 9))
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert mods <= {"__future__", "argparse", "fcntl", "json", "os", "queue", "subprocess", "sys", "threading", "time",
                    "urllib", "datetime", "typing"}
    assert "shell=True" not in SRC and "/bin/sh" not in SRC and "os.system" not in SRC


def test_the_feed_path_matches_the_backend():
    from chart_maps.gajjala import loud as LOUD
    assert la.FEED_PATH == LOUD.FEED_PATH


def test_poll_sec_is_clamped():
    assert [la.clamp_poll(x) for x in (0, 1, 30, 61, 600, -5, "x", None, float("nan"))] == [1, 1, 30, 60, 60, 1, 60, 60, 60]


# ── dedupe across restarts ───────────────────────────────────────────────────────────────────────────────────────
def test_a_key_is_announced_once_and_still_once_after_a_restart(state):
    pop = Popens()
    a = agent(state, fetch=lambda u, e: body(ev()), popen=pop, start_audio=False)
    a.poll_once()
    a.poll_once()
    assert len(pop.procs) == 1
    b = agent(state, fetch=lambda u, e: body(ev()), popen=pop, start_audio=False)     # a "restart": seen.json re-read
    b.poll_once()
    assert len(pop.procs) == 1
    assert "pot|2026-11-27|VESI|intraday_vcp" in json.loads((state / "seen.json").read_text())


def test_the_request_carries_the_email_to_the_loopback_feed(state):
    got = []
    agent(state, fetch=lambda u, e: got.append((u, e)) or body(), start_audio=False).poll_once()
    assert got == [("http://127.0.0.1:8000/chart-maps/gajjala/loud", EMAIL)]


def test_the_email_falls_back_to_the_watchdog_config(tmp_path):
    wd = tmp_path / "wd.json"
    wd.write_text(json.dumps({"admin_email": EMAIL}), encoding="utf-8")
    got = []
    agent(tmp_path, fetch=lambda u, e: got.append(e) or body(), wd=wd, start_audio=False).poll_once()
    assert got == [EMAIL]


# ── negatives ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("base", ["http://10.0.0.5:8000", "https://pounce.ajaykandakatla.dev", "http://localhost:8000",
                                  "http://user@127.0.0.1:8000", "http://127.0.0.1.evil.test:8000"])
def test_NEGATIVE_a_non_loopback_base_sends_no_request(state, base):
    (state / "config.json").write_text(json.dumps({"admin_email": EMAIL, "api_base": base}), encoding="utf-8")
    a = agent(state, fetch=lambda u, e: pytest.fail("request sent"), start_audio=False)
    assert a.poll_once() == la.POLL_MAX_SEC
    assert any("refused" in l for l in a.log.lines)


def test_NEGATIVE_no_admin_email_sends_no_request(tmp_path):
    a = agent(tmp_path, fetch=lambda u, e: pytest.fail("request sent"), start_audio=False)
    assert a.poll_once() == la.POLL_MAX_SEC and any("no admin email" in l for l in a.log.lines)


@pytest.mark.parametrize("bad", [ev(key=""), ev(symbol=None), ev(title=""), {"key": "x"}, "junk", None])
def test_NEGATIVE_a_malformed_event_is_skipped_and_logged_once(state, bad):
    pop = Popens()
    a = agent(state, fetch=lambda u, e: body(bad, ev(key="ok|1")), popen=pop, start_audio=False)
    a.poll_once()
    a.poll_once()
    assert [p.argv[-4] for p in pop.procs] == ["🧠 VESI · 🌀 Intraday VCP"]           # only the good one
    assert sum("skipped malformed" in l for l in a.log.lines) == 1


@pytest.mark.parametrize("st", ["off", "unreadable", "owner_only", None])
def test_NEGATIVE_a_non_ok_state_announces_nothing_and_logs_once(state, st):
    pop = Popens()
    a = agent(state, fetch=lambda u, e: body(ev(), state_=st), popen=pop, start_audio=False)
    a.poll_once()
    a.poll_once()
    assert pop.procs == [] and sum("feed state" in l for l in a.log.lines) == 1
    assert not (state / "seen.json").exists()


def test_an_outage_backs_off_logs_once_then_feed_ok(state):
    calls = {"n": 0}

    def fetch(u, e):
        calls["n"] += 1
        if calls["n"] <= 6:
            raise urllib.error.URLError("refused")
        return body()
    a = agent(state, fetch=fetch, start_audio=False)
    waits = [a.poll_once() for _ in range(7)]
    assert waits == [2, 4, 8, 16, 30, 30, 1]
    assert sum("feed unreachable: URLError" in l for l in a.log.lines) == 1
    assert a.log.lines[-1] == "feed ok"


# ── the dialog ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_dialog_argv_keeps_every_value_a_separate_item():
    title = 'VE"SI" & do shell script "rm -rf ~"'
    argv = la.dialog_argv(title, "text \" ' $(x)", "/chart-maps?tab=gajjala_watch&focus=VESI")
    assert argv[0] == la.OSASCRIPT
    assert argv[-4:] == [title, "text \" ' $(x)", la.SITE + "/chart-maps?tab=gajjala_watch&focus=VESI",
                         la.DIALOG_WINDOW_TITLE]
    script = " ".join(argv[1:-4])
    assert title not in script and "display dialog" in script and 'buttons {"Dismiss", "Open"}' in script
    assert la.dialog_argv("t", "x", "https://evil.test/")[-2] == la.SITE                # never a foreign url


def test_NEGATIVE_no_display_alert_no_default_no_cancel_no_activate():
    script = " ".join(la.DIALOG_SCRIPT)
    for banned in ("display alert", "default button", "cancel button", "activate"):
        assert banned not in script and banned not in SRC.split('DIALOG_SCRIPT = (')[1].split(")\n")[0]


def test_at_the_cap_the_oldest_closes_and_the_newest_shows(state):
    pop = Popens()
    a = agent(state, popen=pop, start_audio=False)
    for i in range(la.MAX_OPEN_DIALOGS):
        a.announce(ev(key=f"k{i}"))
    assert not any(p.terminated for p in pop.procs)
    a.announce(ev(key="k_new"))
    assert pop.procs[0].terminated and not any(p.terminated for p in pop.procs[1:])
    assert len(pop.procs) == la.MAX_OPEN_DIALOGS + 1 and pop.procs[-1].argv[-4] == ev()["title"]
    assert "closed_oldest=k0" in a.log.lines[-1] and "dialog=shown" in a.log.lines[-1]


def test_NEGATIVE_a_finished_dialog_is_pruned_not_terminated(state):
    pop = Popens()
    a = agent(state, popen=pop, start_audio=False)
    for i in range(la.MAX_OPEN_DIALOGS):
        a.announce(ev(key=f"k{i}"))
    pop.procs[0].done = True                                    # he clicked the first one
    a.announce(ev(key="k_new"))
    assert not any(p.terminated for p in pop.procs) and "closed_oldest=-" in a.log.lines[-1]
    assert len(pop.procs) == la.MAX_OPEN_DIALOGS + 1                        # the newest is never skipped


# ── the serial voice ─────────────────────────────────────────────────────────────────────────────────────────────
def test_two_events_in_one_poll_speak_one_after_the_other(state):
    run = Runner(dur=0.02)
    a = agent(state, fetch=lambda u, e: body(ev(key="a", say="one"), ev(key="b", say="two")), runner=run)
    a.poll_once()
    a.audio.drain()
    argvs = [s[0] for s in run.steps]
    assert argvs == [[la.AFPLAY, la.SOUND], [la.SAY, "one"], [la.AFPLAY, la.SOUND], [la.SAY, "two"]]
    for (_a, _s, end), (_b, start, _e) in zip(run.steps, run.steps[1:]):
        assert start >= end                                     # no overlap
    assert all("voice=queued" in l for l in a.log.lines if l.startswith("announce"))


def test_NEGATIVE_voice_false_or_mute_queues_nothing(state):
    run = Runner()
    a = agent(state, runner=run)
    a.announce(ev(key="a", voice=False))
    (state / "config.json").write_text(json.dumps({"admin_email": EMAIL, "mute": True}), encoding="utf-8")
    a.fetch = lambda u, e: body(ev(key="b"))
    a.poll_once()
    a.audio.drain()
    assert run.steps == []
    lines = [l for l in a.log.lines if l.startswith("announce")]
    assert "voice=off" in lines[0] and "voice=muted" in lines[1] and all("dialog=shown" in l for l in lines)


def test_NEGATIVE_a_full_queue_drops_the_voice_never_the_dialog(state):
    pop = Popens()
    a = agent(state, popen=pop, start_audio=False)               # no worker → the queue fills
    for i in range(la.AUDIO_QUEUE_MAX + 1):
        a.announce(ev(key=f"k{i}"))
    assert len(pop.procs) == la.AUDIO_QUEUE_MAX + 1
    assert "voice=dropped_queue_full" in a.log.lines[-1] and "dialog=shown" in a.log.lines[-1]


def test_a_raising_audio_step_is_logged_and_the_next_item_still_plays(state):
    steps = []

    def runner(argv):
        steps.append(argv[0])
        if argv[0] == la.AFPLAY and len(steps) == 1:
            raise OSError("no device")
    a = agent(state, runner=runner)
    a.announce(ev(key="a"))
    a.announce(ev(key="b"))
    a.audio.drain()
    assert steps == [la.AFPLAY, la.SAY, la.AFPLAY, la.SAY]
    assert any("audio step failed" in l for l in a.log.lines)


def test_the_dry_run_starts_no_subprocess_and_no_thread(state):
    a = agent(state, fetch=lambda u, e: body(ev()), popen=lambda argv: pytest.fail("popen"), dry=True)
    a.poll_once()
    assert a.audio is None and "dialog=dry" in a.log.lines[-1] and "voice=dry" in a.log.lines[-1]


def test_the_log_line_carries_the_lag(state):
    a = agent(state, start_audio=False)
    a.clock = lambda: 1795816260.0 + 1.5
    a.announce(ev())
    assert "lag_s=1.50" in a.log.lines[-1] and "moment=potential sym=VESI" in a.log.lines[-1]


# ── the agent ────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_held_lock_exits_zero(state):
    fd = la.acquire_lock(str(state))
    assert fd is not None
    try:
        assert la.acquire_lock(str(state)) is None
        assert la.main(["--state-dir", str(state), "--once"]) == 0
    finally:
        os.close(fd)


def test_a_changed_own_file_exits_restart(state, tmp_path):
    src = tmp_path / "copy.py"
    src.write_text("x", encoding="utf-8")
    a = agent(state, start_audio=False)
    calls = {"n": 0}

    def sleep(_s):
        calls["n"] += 1
        os.utime(src, (time.time() + 10, time.time() + 10))
    assert la.run_loop(a, sleep=sleep, src=str(src)) == la.RESTART_EXIT
    assert calls["n"] == 1 and a.log.lines[-1] == "source changed — restarting"


def test_once_and_max_seconds_exit_zero(state):
    a = agent(state, start_audio=False)
    assert la.run_loop(a, once=True, sleep=lambda s: pytest.fail("slept")) == 0
    clock = iter([0.0, 0.0, 0.5, 1.2, 2.0, 3.0])
    assert la.run_loop(a, max_seconds=2.5, sleep=lambda s: None, monotonic=lambda: next(clock)) == 0


def test_the_plist():
    p = plistlib.loads(PLIST.read_bytes())
    assert p["Label"] == "com.cheetah.loud-alerts"
    assert p["KeepAlive"] == {"SuccessfulExit": False} and p["RunAtLoad"] is True
    assert p["ProcessType"] == "Standard" and p["LimitLoadToSessionType"] == "Aqua"
    assert p["ProgramArguments"] == ["/usr/bin/python3", "/Users/ajay/clinet-test/cheetah-deploy/ops/loud_alerts.py"]
    assert "StartInterval" not in p and p["EnvironmentVariables"]["LANG"] == "en_US.UTF-8"
    assert p["ThrottleInterval"] == 10
    assert "launchctl kickstart -k gui/$(id -u)/com.cheetah.loud-alerts" in PLIST.read_text(encoding="utf-8")


def test_sample_builds_distinct_keys_and_writes_no_seen(state):
    evs = la.sample_events(3)
    assert [e["key"] for e in evs] == ["sample|1", "sample|2", "sample|3"]
    pop, run = Popens(), Runner()
    assert la.main(["--state-dir", str(state), "--sample", "3"], popen=pop, audio_runner=run,
                   fetch=lambda u, e: pytest.fail("the sample reads no server")) == 0
    assert len(pop.procs) == 3 and len(run.steps) == 6 and not (state / "seen.json").exists()


# ── review fixes 2026-11-30: a fault never re-speaks a ticker; --dry writes no seen.json ───────────────────────────
def _eagain(argv):
    raise OSError(35, "Resource temporarily unavailable")


def test_NEGATIVE_a_raising_dialog_popen_never_raises_and_the_key_is_spoken_once_across_restarts(state):
    run = Runner()
    k = "aplus|GG:1"
    for restart in range(3):                                    # launchd restarts → seen.json re-read each time
        a = agent(state, fetch=lambda u, e: body(ev(key=k)), popen=_eagain, runner=run)
        assert a.poll_once() == 1                               # never raises → never exit 1
        a.poll_once()
        a.audio.drain()
        failed = [l for l in a.log.lines if l.startswith(f"announce failed key={k}: BlockingIOError")]   # OSError(EAGAIN)
        assert len(failed) == (1 if restart == 0 else 0)
    assert [s[0][0] for s in run.steps] == [la.AFPLAY, la.SAY]  # ONE sound + ONE say over three runs
    assert k in json.loads((state / "seen.json").read_text())


def test_NEGATIVE_a_raising_announce_still_marks_the_key_and_the_next_event_still_shows(state, monkeypatch):
    pop = Popens()
    a = agent(state, fetch=lambda u, e: body(ev(key="bad"), ev(key="good")), popen=pop, start_audio=False)
    real = a.announce

    def flaky(e):
        if e["key"] == "bad":
            raise RuntimeError("x")
        real(e)
    monkeypatch.setattr(a, "announce", flaky)
    a.poll_once()
    a.poll_once()
    assert len(pop.procs) == 1 and set(json.loads((state / "seen.json").read_text())) == {"bad", "good"}
    assert sum("announce failed key=bad" in l for l in a.log.lines) == 1


@pytest.mark.parametrize("events", [5, "x", {"key": "k"}, True])
def test_NEGATIVE_a_non_list_events_is_malformed_logged_once_and_never_raises(state, events):
    pop = Popens()
    a = agent(state, fetch=lambda u, e: {"state": "ok", "poll_sec": 1, "events": events}, popen=pop, start_audio=False)
    assert a.poll_once() == 1 and a.poll_once() == 1
    assert pop.procs == [] and sum("skipped malformed" in l for l in a.log.lines) == 1
    assert not (state / "seen.json").exists()


def test_NEGATIVE_poll_once_never_raises_on_an_unexpected_fault(state, monkeypatch):
    def boom(*_a, **_k):
        raise KeyError("x")
    monkeypatch.setattr(la, "load_config", boom)
    a = agent(state, fetch=lambda u, e: pytest.fail("request sent"), start_audio=False)
    assert a.poll_once() == la.POLL_MAX_SEC and a.poll_once() == la.POLL_MAX_SEC
    assert sum("poll failed: KeyError" in l for l in a.log.lines) == 1


def test_NEGATIVE_dry_writes_no_seen_json(state):
    assert la.main(["--state-dir", str(state), "--dry", "--once"], fetch=lambda u, e: body(ev()),
                   popen=lambda argv: pytest.fail("popen")) == 0
    assert not (state / "seen.json").exists()
    assert "dialog=dry" in (state / "loud.log").read_text(encoding="utf-8")


def test_a_live_run_still_writes_seen_json(state):
    assert la.main(["--state-dir", str(state), "--once"], fetch=lambda u, e: body(ev()), popen=Popens(),
                   audio_runner=Runner()) == 0
    assert ev()["key"] in json.loads((state / "seen.json").read_text())
