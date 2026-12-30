"""🔔 The setup watch — source guards (spec W3, 2026-12-30): what this package may never hold, the shipped settings, the
words that must change before it may ring, and the files this branch must leave alone. Each guard has a planted NEGATIVE."""
from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

import pytest

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import constants as GC
from chart_maps.luk import aplus_rows as AR
from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from chart_maps.luk import playbook as PB
from chart_maps.luk import tab as TB
from chart_maps.luk import variant as VL
from chart_maps.setup_watch import classify as CL
from chart_maps.setup_watch import constants as WC
from chart_maps.setup_watch import transitions as TR
from chart_maps.setup_watch import view as V
from push import hooks, recent, subs
from tests.setup_watch_replay import World, replay
from tests.test_luk_source_guard import b_word_lines, import_hits, string_literals

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
PKG = BACKEND / "chart_maps" / "setup_watch"
FILES = sorted(PKG.glob("*.py"))
IDS = [f.name for f in FILES]
BANNED = ("alpaca", "trading", "submit_order", "live_feed", "live_hub", "websockets", "requests", "load_intraday",
          "luk_alerts", "upsert_ledger", "place_order", "daily_fetch")
BANNED_RX = re.compile(r"\b(?:%s)\b" % "|".join(BANNED), re.I)
FRESH = re.compile(r"\bfresh\b", re.I)
EDGE = re.compile(r"\bedge\b", re.I)
EVICT = re.compile("evi" + "ct", re.I)


def src(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_the_package_is_the_eight_files_and_the_marker():
    assert IDS == ["__init__.py", "classify.py", "compose.py", "constants.py", "run.py", "sources.py", "store.py",
                   "transitions.py", "view.py"]


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_no_order_socket_provider_or_foreign_ledger_word(path):
    assert BANNED_RX.findall(src(path)) == []
    assert import_hits(src(path)) == [] and b_word_lines(src(path)) == [] and not EVICT.search(src(path))


@pytest.mark.parametrize("planted", ["from trading import broker", "import requests", "x = 'luk_alerts'", "wss live_hub",
                                     "load_intraday(s)"])
def test_NEGATIVE_the_word_guard_bites(planted):
    assert BANNED_RX.search(planted) and not BANNED_RX.search("from daytrading.data import ET_RTH_OPEN")


@pytest.mark.parametrize("path", FILES, ids=IDS)
def test_the_word_for_new_bars_is_in_no_string_and_edge_only_in_the_fold(path):
    lits = string_literals(src(path))
    assert [s for s in lits if FRESH.search(s)] == []
    edge = [s for s in lits if EDGE.search(s)]
    assert edge == ([s for s in edge if s.endswith("edge shown.")] if path.name == "view.py" else [])
    assert not (path.name == "view.py") or len(edge) == 1


def test_NEGATIVE_the_word_guard_passes_refresh_sec_and_catches_the_word():
    assert not FRESH.search("refresh_sec") and FRESH.search("a fresh A+")
    assert [ln for ln in V.fold() if EDGE.search(ln)] == [V.fold()[-1]] and V.fold()[-1].endswith("no edge shown.")


# ── the one sender, the one collection ───────────────────────────────────────────────────────────────────────────
def test_the_sender_is_reached_only_through_the_default_send_in_run():
    for p in FILES:
        text = src(p)
        code = "\n".join(ln.split("#", 1)[0] for ln in text.splitlines())
        calls = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Attribute) and n.attr == "_default_send"]
        assert len(calls) == (1 if p.name == "run.py" else 0), p.name
        assert not re.search(r"\bnotify_\w+|send_to_user|from push|import push|\bhooks\b|\bsender\.", code), p.name


def test_only_store_and_constants_name_the_collection():
    assert [p.name for p in FILES if "setup_watch_events" in src(p)] == ["constants.py"]
    users = [p.name for p in FILES if re.search(r"\bWC\.COLL\b", src(p))]
    assert users == ["store.py"]
    others = [p for d in ("chart_maps", "mcp_rs", "push", "trading", "supply_demand") for p in (BACKEND / d).rglob("*.py")
              if "__pycache__" not in p.parts and PKG not in p.parents and "setup_watch_events" in src(p)]
    assert others == []


def test_the_read_only_mcp_never_names_it():
    assert [p.name for p in (BACKEND / "mcp_rs").rglob("*.py") if "setup_watch" in src(p)] == []


def test_the_page_never_writes():
    view, sources = src(PKG / "view.py"), src(PKG / "sources.py")
    for text in (view, sources):
        assert not re.search(r"update_one|replace_one|insert_|delete_|create_index|SWS\.(claim|write_run|settle|add_list|ensure)", text)


# ── the shipped settings ─────────────────────────────────────────────────────────────────────────────────────────
def test_the_shipped_constants():
    assert WC.MODES == ("off", "shadow", "notify") and WC.LUK_ORH_NOTIFY_MODE == "shadow" and WC.mode() == "shadow"
    assert WC.FRESH_LIMIT_SEC is None and WC.COOLDOWN_SEC is None
    assert WC.REQUIRE_DAILY is True and WC.HOLD_GAJJALA_FIRST_15 is True
    assert WC.NOTIFY_STATES == ("ORH:confirmed_aplus",) and WC.CHANNELS == {"ORH:confirmed_aplus": "luk_setup"}
    assert WC.BOARDS == ("luk", "gajjala")
    assert WC.FEEDS == {"luk": ("luk_setups", "luk_list"), "gajjala": ("gg_list", "gg_potentials")}
    assert WC.CONTINUITY_SEC == GC.PASS_CADENCE_SEC + GC.LEASE_SEC == 580
    assert (WC.TTL_DAYS, WC.ROWS_SHOWN, WC.REFRESH_SEC) == (GC.LEDGER_TTL_DAYS, GC.TILE_LIMIT_DEFAULT, LC.LUK_NEXT_READ_SEC)
    assert (WC.ORH_SETUP, WC.MEM_SETUP, WC.COLL) == ("opening_range_high", "list", "setup_watch_events")
    assert WC.LATENCY == {"from": "25 Nov", "to": "29 Dec", "1m": (253, 248), "5m": (76, 79)}
    assert WC.STUDY == {"from": "16 Nov", "to": "11 Dec", "sessions": 19, "n": 271, "mean_pct": -0.15}
    assert WC.problems() == []


# ── recording only, by his word (Ajay 2026-12-30 07:47 CT: "AFTER-CLOSE ORH SHADOW ONLY … no pushes") ────────────────
SHIPPED = {"mode": WC.LUK_ORH_NOTIFY_MODE, "limit": WC.FRESH_LIMIT_SEC}                  # read once, before any patch


def _breaks(hm: str) -> dict:
    """The first candle (high 100, low 99), then a take-out of its high in the minute closing at `hm`."""
    return {"09:31": (100.0, 100.0, 99.0, 99.5), hm: (99.5, 100.4, 99.4, 99.6)}


def _full_session(mode, limit) -> World:
    """Every 5-minute pass from 09:31 to 16:01: a 1-minute break, a 5-minute break, a name that only forms, a new name and
    a Gajjala potential, with a confirming last trade on each. The harness refuses every socket while a pass runs."""
    w = World(mode=mode, limit=limit)
    names = {"AAA": _breaks("09:35"), "BBB": _breaks("09:42"), "CCC": {"09:31": (100.0, 100.0, 99.0, 99.5)}}
    for m in range(9 * 60 + 31, 16 * 60 + 2, 5):
        hm = f"{m // 60:02d}:{m % 60:02d}"
        late = hm >= "09:46"
        replay(w, f"{hm}:07", dict(names, NEW=names["CCC"]) if late else names, gg_since={"GGA": "2026-11-02"},
               pots=[("GGA", "kiss_fly", "armed")] if late else (),
               quotes={s: (100.2, f"{hm}:03") for s in ("AAA", "BBB")})
        assert w.last["ran"] is True, (hm, w.last)
    return w


@pytest.fixture
def fired(monkeypatch) -> list:
    """The app's own two send doors, recorded (a raise would be swallowed by the runner)."""
    out: list = []
    monkeypatch.delenv("CHEETAH_IGNORE_HOLIDAY", raising=False)
    monkeypatch.setattr(GA, "_default_send", lambda *a, **k: out.append("_default_send") or {"sent": 1, "total_targets": 1})
    monkeypatch.setattr(hooks, "notify_luk_setup", lambda *a, **k: out.append("notify_luk_setup") or {"sent": 1})
    return out


def test_NEGATIVE_the_shipped_mode_is_shadow_and_never_notify():
    assert SHIPPED == {"mode": "shadow", "limit": None}
    assert SHIPPED["mode"] != "notify" and WC.mode() != "notify"
    assert re.findall(r"^LUK_ORH_NOTIFY_MODE\b.*?= *(\S+)", src(PKG / "constants.py"), re.M) == ['"shadow"']


def test_NEGATIVE_a_full_session_in_the_shipped_mode_sends_zero_pushes(fired):
    w = _full_session(**SHIPPED)
    evs = list(w.events().values())
    assert {("ORH", "confirmed_aplus"), ("ORH", "forming"), ("ORH", "expired"), ("MEM", "new"), ("POT", "armed")} <= {
        (e["family"], e["state"]) for e in evs}                       # it did record the day
    assert sorted(e["symbol"] for e in evs if e["state"] == "confirmed_aplus") == ["AAA", "BBB"]
    assert w.sends == [] and fired == [] and w.run_doc()["counts"]["sent"] == 0 and w.run_doc()["mode"] == "shadow"
    assert all(e["push"] is None and "mode_shadow" in e["why_not"] for e in evs)


def test_NEGATIVE_shadow_alone_holds_even_with_an_age_limit_and_the_real_sender_wired(fired):
    names = {"AAA": _breaks("09:35")}
    w = World(mode=SHIPPED["mode"], limit=120)
    w.sender = None                                                   # the module's own default sender
    for hms in ("09:31:07", "09:36:07"):
        replay(w, hms, names, gg_since={"GGA": "2026-11-02"}, quotes={"AAA": (100.2, "09:36:03")})
    e = next(e for e in w.events().values() if e["state"] == "confirmed_aplus")
    assert e["why_not"] == ["mode_shadow"] and e["push"] is None and fired == []      # the mode is the only thing in the way


def test_the_zero_above_is_the_mode_the_same_session_in_notify_would_ring(fired):
    w = _full_session("notify", 120)
    assert [p["ticker"] for _o, p, _r in w.sends] == ["AAA", "BBB"] and fired == []


def test_the_other_switches_did_not_move_with_it():
    text = src(BACKEND / "chart_maps" / "luk" / "constants.py")
    assert LC.LUK_PUSH_MODE == "shadow" and re.search(r'^LUK_PUSH_MODE = "shadow"', text, re.M)
    # the undercut switch lives on another branch: absent here, and off wherever the two are merged
    assert re.findall(r"^LUK_UNDERCUT_ON = (\w+)", text, re.M) in ([], ["False"])
    assert getattr(LC, "LUK_UNDERCUT_ON", False) is False


def test_the_keys_are_the_engines_own():
    assert WC.ORH_SETUP in LC.SETUPS and set(TR.LUK_POTENTIAL_SETUPS) | {WC.ORH_SETUP} == set(LC.SETUPS)
    assert {CL.ARMED, CL.BUILDING} == set(GC.POTENTIAL_KINDS)
    from chart_maps.luk import screens as SC
    assert set(TR.LUK_SCREENS) == set(SC.SCREENS)


@pytest.mark.parametrize("name,value,words", [("NOTIFY_STATES", ("ORH:forming",), "no phone channel"),
                                              ("FRESH_LIMIT_SEC", 0, "age limit"), ("COOLDOWN_SEC", "600", "cooldown"),
                                              ("BOARDS", ("luk", "growth"), "unknown board growth")])
def test_problems_names_each_bad_setting(monkeypatch, name, value, words):
    monkeypatch.setattr(WC, name, value)
    assert len(WC.problems()) == 1 and words in WC.problems()[0]


def test_the_older_switch_and_the_push_registries_are_as_they_were():
    assert LC.LUK_PUSH_MODE == "shadow" and VL.push_mode() == "shadow"
    assert len(subs.OWNER_KEEP_SET) == 10 and len(recent.ITEM_KINDS) == 18
    assert not [k for k in set(subs.OWNER_KEEP_SET) | set(recent.ITEM_KINDS) if "setup_watch" in k]


def test_every_line_of_the_constants_says_where_it_comes_from():
    tags = ("HIS CALL Q", "derived", "MEASURED", "MINE")
    lines = [ln for ln in src(PKG / "constants.py").splitlines() if re.match(r"[A-Z][A-Z0-9_, ]* = ", ln)]
    assert len(lines) >= 16
    assert [ln for ln in lines if not ln.partition("#")[2].strip().startswith(tags)] == []


# ── before it may ring: no surface may still say "never sent" ────────────────────────────────────────────────────
def still_denying() -> list:
    """The mode-wide sentences on Luk's pages that today say nothing is sent."""
    said = {"tab.honesty": (TB.honesty(), TB.HONESTY_SHADOW), "tab.push_text": (TB.push_text(), TB.PUSH_TEXT_SHADOW),
            "ledger.honesty": (LL.honesty(), LL.HONESTY_SHADOW), "ledger.empty_text": (LL.empty_text(), LL.EMPTY_TEXT_SHADOW),
            "playbook.alert_clause": (PB.alert_clause(), PB.ALERT_CLAUSE_SHADOW),
            "aplus_rows.tag_title": (AR.tag_title(), AR.TAG_TITLE_SHADOW)}
    return [k for k, (now, denial) in said.items() if now == denial]


def test_the_turn_on_guard():
    assert WC.mode() != "notify" or still_denying() == []


def test_NEGATIVE_turning_it_on_today_would_be_red(monkeypatch):
    monkeypatch.setattr(WC, "LUK_ORH_NOTIFY_MODE", "notify")
    assert WC.mode() == "notify" and len(still_denying()) == 6


# ── the files this branch leaves alone ───────────────────────────────────────────────────────────────────────────
BASE_COMMIT = "96606568"
THIS = "backend/tests/test_setup_watch_guards_2026_12_30.py"
_LUK = "backend/chart_maps/luk/"
UNTOUCHED = tuple(_LUK + f + ".py" for f in ("alerts", "aplus_rows", "bars", "constants", "daily", "detectors", "ledger",
                                             "playbook", "screens", "short_gate", "short_ledger", "shorts", "store", "tab",
                                             "tape", "tiers", "variant")) + (
    _LUK + "verified_rules.json", "backend/chart_maps/gajjala/", "backend/chart_maps/gajjala_watch/", "backend/push/",
    "backend/market_hours/", "backend/mcp_rs/", "backend/trading/", "backend/supply_demand/alert_gates.py",
    "backend/crontab")


def _git(*args) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        pytest.skip("no git here")
    if r.returncode != 0:
        pytest.skip("git could not answer (no history here)")
    return r.stdout


def touched(paths) -> list:
    return [p for p in paths if any(p == u or (u.endswith("/") and p.startswith(u)) for u in UNTOUCHED)]


def test_the_engine_gate_push_and_broker_files_are_untouched():
    tip = _git("log", "-1", "--format=%H", "--", THIS).strip()
    names = _git("diff", "--name-only", BASE_COMMIT, *([tip] if tip else [])).split()
    assert touched(names) == []
    assert all((REPO / u).exists() for u in UNTOUCHED)                # a renamed file cannot hide from the list


def test_NEGATIVE_the_untouched_list_bites():
    assert touched(["backend/chart_maps/luk/detectors.py", "backend/push/hooks.py", "backend/chart_maps/luk/run.py",
                    "backend/crontab"]) == ["backend/chart_maps/luk/detectors.py", "backend/push/hooks.py", "backend/crontab"]
