"""Test-session isolation.

WHY THIS FILE EXISTS (2026-08-17)
--------------------------------
It didn't, and the suite was talking to the LIVE database.

Every Mongo-backed module here resolves its connection from `MONGO_URL` at call
time, defaulting to a reachable host. Inside the api container that default IS
production. Nothing in the suite overrode it, so any test that reached a real
write path wrote real rows — and the day this was found, a fresh
`demand_reentry.scan()` recording hook did exactly that: fixture symbols AAA,
BBB and GOOD, plus two runs for universe "Test", landed in the live
`demand_board_runs` / `demand_episodes` collections on the first full run of
`pytest`.

That is the same defect that had just been fixed one module over, where 5,371
simulated `zone_backtest` rows were being served from the pattern ledger as if
they were live observations. Simulated data in a live ledger is not a cosmetic
problem: it is published on a page as a track record.

The guard REPLACES `pymongo.MongoClient` rather than pointing `MONGO_URL` at a
dead address. Both block the writes; only this one is free. Redirecting the URL
was measured first and cost the suite 44s -> 109s, because pymongo keeps
retrying a refused socket for the whole `serverSelectionTimeoutMS` window on
every single call. Raising at construction is instant, and every `_coll()` /
`_db()` helper in this codebase already catches a construction failure and
returns None — the documented "no mongo" path each module handles. So the guard
needs no per-module cooperation.

`MONGO_URL` is redirected as well, for the belt-and-braces case of a module
that builds a client through some other import path.

A test that genuinely wants to exercise a Mongo path monkeypatches the module's
own accessor with an in-memory stand-in (see `tests/test_demand_history.py`),
which is faster and more precise than a live database anyway.
"""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True, scope="session")
def _never_touch_a_real_database():
    import os
    from chart_maps.gajjala_watch import constants as WC
    prior = {k: os.environ.get(k) for k in ("MONGO_URL", "MONGO_DB", "LUK_ENABLED", "GAJJALA_BAR_CLOSE_MODE",
                                            WC.ENV_ENABLED)}
    os.environ["MONGO_URL"] = "mongodb://mongo.disabled-in-tests.invalid:27017"
    os.environ["MONGO_DB"] = "cheetah_test_should_never_exist"
    # 🥇 2026-11-01 — Luk's kill switch ASSIGNED off for the whole session (never
    # setdefault: an exported LUK_ENABLED=1 would spawn a REAL detached Luk pass
    # from every gajjala RUN.main([]) test). Tests that exercise the spawn
    # monkeypatch.setenv("LUK_ENABLED", "1") themselves. Restored on teardown.
    os.environ["LUK_ENABLED"] = "0"
    # ⏱ 2026-11-09 — the bar-close child's mode ASSIGNED off for the session the same way (the env can only LOWER
    # chart_maps/gajjala/bar_close.mode(), never raise it): an unguarded RUN.main([]) test would otherwise spawn a REAL
    # detached bar-close child. Tests that exercise the mode monkeypatch.setenv / delenv it themselves. Restored on teardown.
    os.environ["GAJJALA_BAR_CLOSE_MODE"] = "off"
    # 👀 2026-11-15 — the watch's minute loop ASSIGNED off for the session the same way (the Luk pattern): an unguarded
    # RUN.main([]) test would otherwise spawn a REAL detached `chart_maps.gajjala_watch.loop --loop`. Tests that
    # exercise the spawn monkeypatch.setenv it themselves. Restored on teardown.
    os.environ[WC.ENV_ENABLED] = "0"

    try:
        import pymongo
    except Exception:                             # pragma: no cover
        pymongo = None

    real = getattr(pymongo, "MongoClient", None) if pymongo else None
    if real is not None:
        def _refuse(*a, **k):
            raise RuntimeError(
                "MongoClient is disabled during tests (tests/conftest.py). "
                "Patch the module's own _coll()/_db() with an in-memory "
                "stand-in instead — see tests/test_demand_history.py.")
        pymongo.MongoClient = _refuse

    # 🔒 2026-11-22 — the Reg SHO engine's ONE outside-call seam ASSIGNED to a refuser for the whole session (never
    # setdefault): a payload / kick_refresh with no `http=` must never reach nasdaqtrader / nyse / cboe. Tests that
    # want an outside answer pass their own `http=` fake. Restored on teardown.
    import short_interest.reg_sho as RS
    prior_rs_http = RS._http

    def _refuse_http(*a, **k):
        raise RuntimeError("reg_sho outside calls are disabled during tests (tests/conftest.py)")
    RS._http = _refuse_http

    # 💸 2026-11-22 — the IBKR borrow engine's ONE outside-call seam ASSIGNED to a refuser for the whole session the
    # same way: a payload / kick_refresh with no `ftp=` must never open an FTP session to Interactive Brokers. Tests
    # that want an outside answer pass their own `ftp=` fake. Restored on teardown.
    import short_interest.borrow as BR
    prior_br_ftp = BR._ftp

    def _refuse_ftp(*a, **k):
        raise RuntimeError("IBKR borrow FTP sessions are disabled during tests (tests/conftest.py)")
    BR._ftp = _refuse_ftp

    # 🔌 2026-11-23 — the Massive minute fetch's ONE outside-call seam (`daytrading.data._http_get`, spec ggconn §3.3 /
    # critique C4) ASSIGNED to a refuser for the whole session the same way. A test that needs the fetch does
    # `monkeypatch.setattr(D, "_http_get", your_fake)` (function scope wins; the refuser is back afterwards). Restored
    # on teardown.
    import daytrading.data as DD
    prior_dd_http = DD._http_get

    class MinuteFetchRefused(BaseException):
        """BaseException ON PURPOSE: the fetch wraps its GET in `except Exception` (daytrading/data.py) — an Exception
        here would be logged as a provider failure, return None and count on the breaker."""

    def _refuse_minute(*a, **k):
        raise MinuteFetchRefused("daytrading.data minute fetches are disabled during tests (tests/conftest.py) — "
                                 "monkeypatch.setattr(D, '_http_get', your_fake)")
    _refuse_minute.__wrapped__ = prior_dd_http          # a test of the seam itself reads the real function here
    DD._http_get = _refuse_minute

    # 🩳 2026-11-24 — the share-basis worker's ONE SEC outside-call seam (`short_interest.share_basis._http`, spec
    # sidilute §4 main-session) ASSIGNED to a refuser for the whole session, the reg_sho pattern above: a
    # refresh_symbol / kick with no `http=` must never reach data.sec.gov. Tests that want an SEC answer pass their own
    # `http=` fake or monkeypatch `SB._http`. Restored on teardown.
    import short_interest.share_basis as SBAS
    prior_sb_http = SBAS._http

    def _refuse_sec(*a, **k):
        raise RuntimeError("share_basis SEC calls are disabled during tests (tests/conftest.py)")
    SBAS._http = _refuse_sec

    yield

    SBAS._http = prior_sb_http
    DD._http_get = prior_dd_http
    BR._ftp = prior_br_ftp
    RS._http = prior_rs_http
    if real is not None:
        pymongo.MongoClient = real
    for k, v in prior.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


# 🚦 2026-12-07 — the QQQ basket's ONE Invesco outside-call seam (`orderflow.qqq_basket._http`, curl_cffi with a Chrome
# TLS profile; spec qqqflow §4.5 main-session) ASSIGNED to a refuser for the whole session, the reg_sho pattern above,
# in its OWN session fixture: `_never_touch_a_real_database` is sha256-pinned byte for byte
# (tests/test_gajjala_wick_era_selftest_2026_12_01.py DB_GUARD_SHA256) and is never edited. No test may ever reach
# Invesco: the conftest does NOT block sockets or curl_cffi, so this is the only thing between an unstubbed holdings
# fetch and the live endpoint. Tests that want an answer install their own fake (monkeypatch.setattr(QB, "_http",
# fake)); the real function stays readable on `__wrapped__`. Restored on teardown.
@pytest.fixture(autouse=True, scope="session")
def _never_touch_invesco():
    import orderflow.qqq_basket as QBAS
    prior_qb_http = QBAS._http

    def _refuse_invesco(*a, **k):
        raise RuntimeError("qqq_basket Invesco calls are disabled during tests (tests/conftest.py)")
    _refuse_invesco.__wrapped__ = prior_qb_http
    QBAS._http = _refuse_invesco
    try:
        yield
    finally:
        QBAS._http = prior_qb_http

# ── 🕯 wick-era tests (2026-12-01, the body-close trigger; docs/gajjala/body_close_trigger_2026_12_01.md) ──────────────
# The shipped break rule is GC.BREAK_ON = "body_close". A LEGACY test that pins wick-era BYTES (a golden, an intrabar
# minute-order case, a served string) is listed — never edited — in tests/wick_era/<package key>.txt, one entry a line:
#   test_file.py                    FILE level: every test of the file, AND the file's own module-scoped fixtures
#   test_file.py::test_name         NODE level (the function's name, every parametrization)
# text after " # " = the reason. The two autouse fixtures below run those tests with GC.BREAK_ON = GC.BREAK_MODES[0]
# ("wick"), restored afterwards. Every other test — every NEW test — runs on the shipped default. Env
# GG_WICK_ERA_OFF=1 disables both (the sweep that proves the lists exact). An entry is never a way to hide a failure.
WICK_ERA_DIR_NAME = "wick_era"
WICK_ERA_OFF_ENV = "GG_WICK_ERA_OFF"
_WICK_ERA_CACHE: dict = {}


def wick_era_entries() -> tuple:
    """(files, nodes) from every tests/wick_era/*.txt — files = {"test_x.py"}, nodes = {("test_x.py", "test_y")}.
    Parsed once a session."""
    if "entries" not in _WICK_ERA_CACHE:
        from pathlib import Path
        files, nodes = set(), set()
        for p in sorted((Path(__file__).resolve().parent / WICK_ERA_DIR_NAME).glob("*.txt")):
            for raw in p.read_text(encoding="utf-8").splitlines():
                entry = raw.split(" # ", 1)[0].strip()
                if not entry or entry.startswith("#"):
                    continue
                if "::" in entry:
                    f, name = entry.split("::", 1)
                    nodes.add((f.strip(), name.strip()))
                else:
                    files.add(entry)
        _WICK_ERA_CACHE["entries"] = (frozenset(files), frozenset(nodes))
    return _WICK_ERA_CACHE["entries"]


def wick_era_off() -> bool:
    import os
    return os.environ.get(WICK_ERA_OFF_ENV) == "1"


def wick_era_file_hit(path) -> bool:
    """A FILE-level entry names this test file (and the switch is not off)."""
    from pathlib import Path
    return not wick_era_off() and Path(str(path)).name in wick_era_entries()[0]


def wick_era_node_hit(path, name) -> bool:
    """A NODE-level entry names this test function (its `originalname`) in this file (and the switch is not off)."""
    from pathlib import Path
    return not wick_era_off() and (Path(str(path)).name, name) in wick_era_entries()[1]


@pytest.fixture(autouse=True, scope="module")
def _wick_era_module(request):
    """FILE-level entries: module-scoped and autouse, so it is built before the module's own module-scoped fixtures."""
    path = getattr(request.module, "__file__", None) or ""
    if not wick_era_file_hit(path):
        yield
        return
    from chart_maps.gajjala import constants as GC
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(GC, "BREAK_ON", GC.BREAK_MODES[0])
        yield
    finally:
        mp.undo()


@pytest.fixture(autouse=True)
def _wick_era_node(request, monkeypatch):
    """NODE-level entries: function-scoped (it cannot reach a module-scoped fixture — list such a test at FILE level)."""
    path = getattr(request.module, "__file__", None) or ""
    name = getattr(request.node, "originalname", None) or request.node.name
    if wick_era_node_hit(path, name):
        from chart_maps.gajjala import constants as GC
        monkeypatch.setattr(GC, "BREAK_ON", GC.BREAK_MODES[0])
    yield


# 🏷 2026-12-10 — the tape-tags child's switch (chart_maps/gg_tags/constants.py ENV_SWITCH) ASSIGNED "off" for the whole
# session, the Luk pattern, in its OWN session fixture: `_never_touch_a_real_database` is sha256-pinned and never edited.
# An unguarded RUN.main([]) test would otherwise spawn a REAL detached `chart_maps.gg_tags.runner --child`. Tests that
# exercise it monkeypatch.setenv it on themselves. Restored on teardown.
@pytest.fixture(autouse=True, scope="session")
def _gg_tape_tags_off():
    import os
    from chart_maps.gg_tags import constants as GT
    prior = os.environ.get(GT.ENV_SWITCH)
    os.environ[GT.ENV_SWITCH] = "off"
    yield
    if prior is None:
        os.environ.pop(GT.ENV_SWITCH, None)
    else:
        os.environ[GT.ENV_SWITCH] = prior


# 📏 2026-12-30 — the ATR9 / ADR9 block's switch (sepa/daily_range.py DAILY_RANGE_ON, True in production) held off for the
# whole session, in its OWN session fixture: `_never_touch_a_real_database` is sha256-pinned and never edited. With no
# database here every route body would gain a `daily_range` "store_down" block, and the older route tests pin their bodies
# exactly. The daily-range tests turn it on themselves (monkeypatch). Restored on teardown.
@pytest.fixture(autouse=True, scope="session")
def _daily_range_off():
    from sepa import daily_range as DR
    prior = DR.DAILY_RANGE_ON
    DR.DAILY_RANGE_ON = False
    try:
        yield
    finally:
        DR.DAILY_RANGE_ON = prior


# 🥇 2026-12-30 — the Luk tier boxes' "now" block (LC.LUK_TIER_NOW_ON, True in production) held off for the whole session, in
# its OWN session fixture: `_never_touch_a_real_database` is sha256-pinned and never edited. With no database here both Luk
# bodies would gain an "unavailable" block, and the older route tests pin their bodies exactly. The tier-now tests turn it on
# themselves (monkeypatch). Restored on teardown.
@pytest.fixture(autouse=True, scope="session")
def _luk_tier_now_off():
    from chart_maps.luk import constants as LC
    prior = LC.LUK_TIER_NOW_ON
    LC.LUK_TIER_NOW_ON = False
    try:
        yield
    finally:
        LC.LUK_TIER_NOW_ON = prior
