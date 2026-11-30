"""Cheetah loud Mac alerts — the host side (2026-11-30, SPEC loudmac REV 2 §3.3).

Ajay 2026-11-30: "Add mac notifications for me on the Bull and Kiss and fly for new intraday entries.. Like Vesi for
example.. I need special attention on such stocks... But the timing is very short for such stocks" · "I might be
missing them focused on my list already". His pick: "Stays on screen + says the ticker" on this Mac.

What it does. A long-running LaunchAgent (launchd/com.cheetah.loud-alerts.plist, KeepAlive {SuccessfulExit: false})
polls the api's owner-only GET /chart-maps/gajjala/loud on loopback at the served `poll_sec` (1 s in the pass window,
30 s out). Each new event (dedupe by key in seen.json) gets:
  * a `display dialog` that stays until it is CLICKED — buttons Dismiss / Open, no default button, no cancel button, so
    Return and Escape do nothing; no `activate` (HIS CALL #9). At MAX_OPEN_DIALOGS open, the OLDEST dialog's osascript
    is terminated (its dialog closes) and the newest is shown — the newest is never dropped;
  * inside the served voice window only, a sound and the served `say` text, through ONE serial audio worker (one
    afplay / say at a time — two events never talk over each other). A full queue drops the VOICE, never the dialog.

Standard library only, Python 3.9-safe (the host's /usr/bin/python3). argv lists only — no shell, no quoting.
It never trades, never writes to the api, never sends a push. When a deploy rewrites this file (its mtime moves) it
exits RESTART_EXIT and launchd starts the new code; open dialogs survive (each osascript is its own session).

Files in ~/.cheetah/loud/ (STATE_DIR): config.json (optional: admin_email, api_base, mute), seen.json, loud.log
(+ loud.log.1), lock. The admin email is read from config.json, else from the watchdog's config — never typed here.

CLI: --state-dir, --api-base, --dry (log only, no seen.json write), --once, --max-seconds N, --sample [N] (N built-in
VESI sample events: dialogs + serial voice, no server, no seen.json write). Runbook: ops/README.md "🔊 loud_alerts".
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Callable, List, Optional, Tuple

DEFAULT_API_BASE = "http://127.0.0.1:8000"   # loopback only (the watchdog's rule)
FEED_PATH = "/chart-maps/gajjala/loud"        # == backend loud.FEED_PATH
SITE = "https://pounce.ajaykandakatla.dev"    # the dialog's Open button: SITE + event url
STATE_DIR = "~/.cheetah/loud"                 # config.json (optional), seen.json, loud.log, lock
WATCHDOG_CONFIG = "~/.cheetah/watchdog/config.json"   # admin_email fallback — no new copy of the email anywhere
OSASCRIPT, AFPLAY, SAY = "/usr/bin/osascript", "/usr/bin/afplay", "/usr/bin/say"
SOUND = "/System/Library/Sounds/Glass.aiff"   # HIS CALL #3
DIALOG_WINDOW_TITLE = "Pounce · loud alert"   # MINE — the dialog's window title (the alert's own title is the body's first line)
POLL_MIN_SEC, POLL_MAX_SEC, BACKOFF_MAX_SEC = 1, 60, 30
MAX_OPEN_DIALOGS = 5                          # HIS CALL #8 — at the cap the OLDEST closes
AUDIO_QUEUE_MAX = 20                          # MINE — a full queue drops the VOICE (logged), never the dialog
AUDIO_STEP_TIMEOUT_SEC = 30                   # MINE — one afplay / say run
RESTART_EXIT = 75                             # own file changed on disk → exit; launchd starts the new code
SEEN_KEEP_SEC = 3 * 86400
LOG_MAX_BYTES = 1_000_000                     # one rotation to loud.log.1
REQUEST_TIMEOUT_SEC = 5

REQUIRED_KEYS = ("key", "symbol", "title")
DIALOG_SCRIPT = (
    "on run argv",
    "with timeout of 86400 seconds",
    'set r to display dialog ((item 1 of argv) & return & return & (item 2 of argv)) with title (item 4 of argv) '
    'with icon caution buttons {"Dismiss", "Open"}',
    'if button returned of r is "Open" then do shell script "open " & quoted form of (item 3 of argv)',
    "end timeout",
    "end run",
)
SAMPLE = {"moment": "aplus", "kind": "gajjala_setup", "symbol": "VESI", "setup": "intraday_vcp", "emoji": "🌀",
          "label": "Intraday VCP", "trigger": 1.4, "stop": 1.28, "at_et": "16:56",
          "title": "🎯 A+ · VESI · 🌀 Intraday VCP",
          "text": "broke 1.40 on the 5m bar closing 16:55 ET · stop 1.28 · UNMEASURED — sample",
          "say": "V E S I, A plus, intraday V C P, broke 1.40", "voice": True,
          "url": "/chart-maps?tab=gajjala_watch&focus=VESI"}


# ── small helpers ─────────────────────────────────────────────────────────────────────────────────────────────────
def _expand(p: str) -> str:
    return os.path.abspath(os.path.expanduser(p))


def is_loopback_base(api_base) -> bool:
    """http://127.0.0.1:<port> or http://[::1]:<port>, no credentials — anything else is refused (no request)."""
    if not isinstance(api_base, str):
        return False
    if not (api_base.startswith("http://127.0.0.1:") or api_base.startswith("http://[::1]:")):
        return False
    try:
        parts = urllib.parse.urlsplit(api_base)
        return parts.hostname in ("127.0.0.1", "::1") and parts.username is None and parts.password is None
    except ValueError:
        return False


def clamp_poll(x) -> int:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return POLL_MAX_SEC
    if v != v:
        return POLL_MAX_SEC
    return int(max(POLL_MIN_SEC, min(POLL_MAX_SEC, v)))


def backoff_sec(n_fail: int) -> int:
    """2, 4, 8, 16, 30, 30, … for the 1st, 2nd, … consecutive failure."""
    return int(min(BACKOFF_MAX_SEC, 2 ** max(1, n_fail)))


def _read_json(path: str):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_config(state_dir: str, watchdog_config: str = WATCHDOG_CONFIG) -> dict:
    """config.json over the defaults; a missing admin_email falls back to the watchdog's config."""
    cfg = {"admin_email": None, "api_base": DEFAULT_API_BASE, "mute": False}
    raw = _read_json(os.path.join(state_dir, "config.json"))
    if isinstance(raw, dict):
        if isinstance(raw.get("admin_email"), str) and raw["admin_email"].strip():
            cfg["admin_email"] = raw["admin_email"].strip()
        if isinstance(raw.get("api_base"), str) and raw["api_base"].strip():
            cfg["api_base"] = raw["api_base"].strip().rstrip("/")
        if isinstance(raw.get("mute"), bool):
            cfg["mute"] = raw["mute"]
    if not cfg["admin_email"]:
        wd = _read_json(_expand(watchdog_config))
        if isinstance(wd, dict) and isinstance(wd.get("admin_email"), str) and wd["admin_email"].strip():
            cfg["admin_email"] = wd["admin_email"].strip()
    return cfg


def dialog_argv(title: str, text: str, url) -> List[str]:
    """osascript argv: the script lines, then title / text / open-url / window title as SEPARATE argv items."""
    target = SITE + url if isinstance(url, str) and url.startswith("/") else SITE
    argv = [OSASCRIPT]
    for line in DIALOG_SCRIPT:
        argv += ["-e", line]
    return argv + [str(title), str(text or ""), target, DIALOG_WINDOW_TITLE]


def sample_events(n: int = 1) -> List[dict]:
    n = max(1, int(n or 1))
    now = datetime.now(timezone.utc).isoformat()
    return [dict(SAMPLE, key=f"sample|{i}", at=now) for i in range(1, n + 1)]


def _lag(at, host_now: float) -> str:
    if not isinstance(at, str) or not at:
        return "-"
    try:
        d = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return "-"
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return f"{host_now - d.timestamp():.2f}"


# ── the log ───────────────────────────────────────────────────────────────────────────────────────────────────────
class Log:
    def __init__(self, path: Optional[str], echo: bool = False):
        self.path, self.echo, self.lines = path, echo, []   # `lines` — the tests read it

    def __call__(self, msg: str) -> None:
        line = f"{datetime.now().astimezone().isoformat(timespec='seconds')} {msg}"
        self.lines.append(msg)
        if self.echo:
            print(line, flush=True)
        if not self.path:
            return
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > LOG_MAX_BYTES:
                os.replace(self.path, self.path + ".1")
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass


# ── seen.json ─────────────────────────────────────────────────────────────────────────────────────────────────────
class Seen:
    def __init__(self, path: Optional[str], clock: Callable[[], float] = time.time):
        self.path, self.clock = path, clock
        raw = _read_json(path) if path else None
        raw = raw if isinstance(raw, dict) else {}
        now = clock()
        self.keys = {k: float(v) for k, v in raw.items()
                     if isinstance(k, str) and isinstance(v, (int, float)) and not isinstance(v, bool)
                     and now - float(v) <= SEEN_KEEP_SEC}

    def __contains__(self, key) -> bool:
        return key in self.keys

    def add(self, key: str) -> None:
        self.keys[key] = self.clock()
        if not self.path:
            return
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.keys, f)
            os.replace(tmp, self.path)
        except OSError:
            pass


# ── the serial audio worker ───────────────────────────────────────────────────────────────────────────────────────
def _run_audio(argv: List[str]) -> None:
    subprocess.run(argv, timeout=AUDIO_STEP_TIMEOUT_SEC, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=False)


class Audio:
    """ONE daemon thread: afplay then say for each item, each step after the previous — never two voices at once."""

    def __init__(self, log: Log, runner: Callable[[List[str]], None] = _run_audio, start: bool = True):
        self.log, self.runner = log, runner
        self.q = queue.Queue(maxsize=AUDIO_QUEUE_MAX)   # type: queue.Queue
        self.thread = None
        if start:
            self.thread = threading.Thread(target=self._loop, name="loud-audio", daemon=True)
            self.thread.start()

    def put(self, sound: str, text: str) -> bool:
        try:
            self.q.put_nowait((sound, text))
            return True
        except queue.Full:
            return False

    def _loop(self) -> None:
        while True:
            sound, text = self.q.get()
            try:
                for argv in ([AFPLAY, sound], [SAY, text]):
                    try:
                        self.runner(argv)
                    except Exception as exc:                    # noqa: BLE001
                        self.log(f"audio step failed: {argv[0]} {type(exc).__name__}")
            finally:
                self.q.task_done()

    def drain(self) -> None:
        if self.thread is not None:
            self.q.join()


# ── dialogs ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _popen_dialog(argv: List[str]):
    return subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


class Dialogs:
    def __init__(self, popen: Callable = _popen_dialog):
        self.popen = popen
        self.open = []   # type: List[Tuple[str, object]]

    def show(self, key: str, argv: List[str]) -> Optional[str]:
        """Prune finished dialogs; at MAX_OPEN_DIALOGS alive, terminate the OLDEST (→ its key); then show the new one."""
        self.open = [(k, p) for k, p in self.open if p.poll() is None]
        closed = None
        while len(self.open) >= MAX_OPEN_DIALOGS:
            k, p = self.open.pop(0)
            try:
                p.terminate()
            except Exception:                                   # noqa: BLE001
                pass
            closed = k
        self.open.append((key, self.popen(argv)))
        return closed


# ── the agent ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _fetch(url: str, email: str) -> dict:
    req = urllib.request.Request(url, headers={"X-User-Email": email, "Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=REQUEST_TIMEOUT_SEC) as r:
        return json.loads(r.read().decode("utf-8"))


class Agent:
    def __init__(self, state_dir: str, *, api_base: Optional[str] = None, dry: bool = False,
                 fetch: Callable[[str, str], dict] = _fetch, popen: Callable = _popen_dialog,
                 audio_runner: Callable[[List[str]], None] = _run_audio, clock: Callable[[], float] = time.time,
                 watchdog_config: str = WATCHDOG_CONFIG, log: Optional[Log] = None, write_seen: bool = True,
                 start_audio: bool = True):
        self.state_dir, self.api_base_arg, self.dry = state_dir, api_base, dry
        self.fetch, self.clock, self.watchdog_config = fetch, clock, watchdog_config
        self.log = log or Log(os.path.join(state_dir, "loud.log"))
        self.seen = Seen(os.path.join(state_dir, "seen.json") if write_seen else None, clock)
        self.dialogs = Dialogs(popen)
        self.audio = None if dry else Audio(self.log, audio_runner, start=start_audio)
        self.fails = 0
        self.last_state = None   # type: Optional[str]
        self.cfg = {"mute": False}
        self.bad = set()   # type: set

    def _status(self, state: str, msg: str) -> None:
        if state != self.last_state:
            self.log(msg)
            self.last_state = state

    def announce(self, ev: dict) -> None:
        key = ev["key"]
        if not ev.get("voice"):
            voice = "off"
        elif self.cfg.get("mute"):
            voice = "muted"
        elif self.audio is None:
            voice = "dry"
        elif self.audio.put(SOUND, str(ev.get("say") or "")):
            voice = "queued"
        else:
            voice = "dropped_queue_full"
        closed = None
        if self.dry:
            dialog = "dry"
        else:
            closed = self.dialogs.show(key, dialog_argv(ev["title"], ev.get("text") or "", ev.get("url")))
            dialog = "shown"
        self.log(f"announce key={key} moment={ev.get('moment')} sym={ev.get('symbol')} at={ev.get('at')} "
                 f"lag_s={_lag(ev.get('at'), self.clock())} voice={voice} dialog={dialog} "
                 f"closed_oldest={closed or '-'}")

    def _malformed(self, k: str) -> None:
        if k not in self.bad:                                   # logged once per key, not once per poll
            self.bad.add(k)
            self.log(f"skipped malformed event key={k}")

    def handle(self, body) -> int:
        """One served body → announce each new event in served order → the next sleep (seconds).

        A non-list `events` or a non-dict event is malformed (logged once per key). Each announce runs in its own
        try: a raise (a dialog popen OSError such as EAGAIN, an audio fault) is logged and the key is STILL marked seen
        (finally) — a fault never re-speaks the same ticker on the next poll or after a launchd restart."""
        if not isinstance(body, dict):
            self._status("bad_body", "feed state: unreadable body")
            return POLL_MAX_SEC
        state = body.get("state")
        if state != "ok":
            self._status(f"state:{state}", f"feed state: {state} — nothing announced")
            return clamp_poll(body.get("poll_sec", POLL_MAX_SEC))
        self._status("ok", "feed ok")
        events = body.get("events")
        if events is None:
            events = []
        if not isinstance(events, list):
            self._malformed(f"events:{type(events).__name__}")
            events = []
        for ev in events:
            if not isinstance(ev, dict) or any(not isinstance(ev.get(k), str) or not ev.get(k) for k in REQUIRED_KEYS):
                self._malformed(repr(ev.get("key") if isinstance(ev, dict) else None))
                continue
            key = ev["key"]
            if key in self.seen:
                continue
            try:
                self.announce(ev)
            except Exception as exc:                            # noqa: BLE001
                self.log(f"announce failed key={key}: {type(exc).__name__}")
            finally:
                self.seen.add(key)
        return clamp_poll(body.get("poll_sec"))

    def _poll(self) -> int:
        self.cfg = load_config(self.state_dir, self.watchdog_config)
        base = (self.api_base_arg or self.cfg["api_base"]).rstrip("/")
        if not is_loopback_base(base):
            self._status("non_loopback", f"api_base refused (not loopback): {base}")
            return POLL_MAX_SEC
        if not self.cfg.get("admin_email"):
            self._status("no_email", "no admin email — set admin_email in config.json")
            return POLL_MAX_SEC
        try:
            body = self.fetch(base + FEED_PATH, self.cfg["admin_email"])
        except Exception as exc:                                # noqa: BLE001
            self.fails += 1
            if self.fails == 1:
                self.log(f"feed unreachable: {type(exc).__name__}")
            self.last_state = "down"
            return backoff_sec(self.fails)
        self.fails = 0
        return self.handle(body)

    def poll_once(self) -> int:
        """One iteration → the next sleep (seconds). Never raises: any fault past the fetch is logged once per state
        and answers POLL_MAX_SEC (no exit 1 → no launchd restart loop re-speaking a ticker)."""
        try:
            return self._poll()
        except Exception as exc:                                # noqa: BLE001
            self._status(f"fault:{type(exc).__name__}", f"poll failed: {type(exc).__name__}")
            return POLL_MAX_SEC


def acquire_lock(state_dir: str):
    """An exclusive non-blocking flock on <state_dir>/lock → the open fd; None when another agent holds it."""
    fd = os.open(os.path.join(state_dir, "lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def source_mtime(path: str = __file__) -> Optional[float]:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return None


def run_loop(agent: Agent, *, once: bool = False, max_seconds: Optional[float] = None,
             sleep: Callable[[float], None] = time.sleep, src: str = __file__,
             monotonic: Callable[[], float] = time.monotonic) -> int:
    """The poll loop → an exit code: 0 (--once / --max-seconds reached) or RESTART_EXIT (own file changed)."""
    src_mtime = source_mtime(src)
    t0 = monotonic()
    while True:
        if source_mtime(src) != src_mtime:
            agent.log("source changed — restarting")
            return RESTART_EXIT
        wait = agent.poll_once()
        if once:
            return 0
        if max_seconds is not None and monotonic() - t0 + wait > max_seconds:
            return 0
        sleep(wait)


def run_sample(agent: Agent, n: int) -> int:
    agent.cfg = load_config(agent.state_dir, agent.watchdog_config)
    for ev in sample_events(n):
        agent.announce(ev)
    if agent.audio is not None:
        agent.audio.drain()
    return 0


def main(argv: Optional[List[str]] = None, **inject) -> int:
    ap = argparse.ArgumentParser(description="Cheetah loud Mac alerts (host)")
    ap.add_argument("--state-dir", default=STATE_DIR)
    ap.add_argument("--api-base", default=None)
    ap.add_argument("--dry", action="store_true", help="log only: no dialog, no sound, no seen.json write")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--max-seconds", type=float, default=None)
    ap.add_argument("--sample", type=int, nargs="?", const=1, default=None)
    a = ap.parse_args(argv)
    state_dir = _expand(a.state_dir)
    os.makedirs(state_dir, mode=0o700, exist_ok=True)
    log = Log(os.path.join(state_dir, "loud.log"), echo=sys.stdout.isatty())
    if a.sample is not None:
        agent = Agent(state_dir, api_base=a.api_base, dry=a.dry, log=log, write_seen=False, **inject)
        return run_sample(agent, a.sample)
    lock = acquire_lock(state_dir)
    if lock is None:
        log("another loud_alerts holds the lock — exit 0")
        return 0
    agent = Agent(state_dir, api_base=a.api_base, dry=a.dry, log=log, write_seen=not a.dry, **inject)
    log(f"start pid={os.getpid()} dry={a.dry}")
    return run_loop(agent, once=a.once, max_seconds=a.max_seconds)


if __name__ == "__main__":
    sys.exit(main())
