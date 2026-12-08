"""🚦 The session-wide Invesco refuser in tests/conftest.py (spec qqqflow §4.5 main-session, 2026-12-07).

The conftest does NOT block sockets or curl_cffi, so `orderflow.qqq_basket._http` is ASSIGNED a refuser for the whole
session (the reg_sho pattern). These tests read the seam as the suite leaves it — no fixture of their own.
"""
from __future__ import annotations

import pytest

from orderflow import qqq_basket as QB


def test_the_seam_is_a_refuser_for_the_whole_session():
    assert QB._http.__name__ == "_refuse_invesco"
    with pytest.raises(RuntimeError, match="conftest"):
        QB._http(QB.HOLDINGS_URL, headers=dict(QB.HOLDINGS_HEADERS), impersonate=QB.HOLDINGS_IMPERSONATE,
                 timeout=QB.HOLDINGS_TIMEOUT_SEC)


def test_the_real_function_stays_readable_on_wrapped():
    real = QB._http.__wrapped__
    assert real.__name__ == "_http" and real.__module__ == "orderflow.qqq_basket"


def test_NEGATIVE_an_unstubbed_live_fetch_never_reaches_invesco(monkeypatch):
    seen = []
    refuser = QB._http

    def spy(*a, **k):
        seen.append(a)
        return refuser(*a, **k)
    monkeypatch.setattr(QB, "_http", spy)
    assert QB.fetch_holdings_live() is None                 # the refusal is read as a failed fetch, never a body
    assert seen == [(QB.HOLDINGS_URL,)]


def test_NEGATIVE_a_test_fake_wins_and_the_refuser_is_back_afterwards(monkeypatch):
    class _Resp:
        status_code = 200

        @staticmethod
        def json():
            return {"holdings": []}
    monkeypatch.setattr(QB, "_http", lambda *a, **k: _Resp())
    assert QB.fetch_holdings_live() == {"holdings": []}


def test_the_refuser_is_back_after_a_fake():
    assert QB._http.__name__ == "_refuse_invesco"


# ── fix 2026-12-07: the refuser lives in its OWN session fixture `_never_touch_invesco`; the sha256-pinned
# `_never_touch_a_real_database` (tests/test_gajjala_wick_era_selftest_2026_12_01.py DB_GUARD_SHA256) is untouched ──

import ast                                                    # noqa: E402
import importlib                                              # noqa: E402
from pathlib import Path                                      # noqa: E402

from tests import conftest as CF                              # noqa: E402

_CONFTEST = Path(__file__).resolve().parent / "conftest.py"


def _conftest_fns() -> tuple:
    src = _CONFTEST.read_text(encoding="utf-8")
    tree = ast.parse(src)
    return src, {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}


def test_the_refuser_is_its_own_autouse_session_fixture():
    src, fns = _conftest_fns()
    fn = fns["_never_touch_invesco"]
    assert ast.get_source_segment(src, fn.decorator_list[0]) == 'pytest.fixture(autouse=True, scope="session")'
    body = ast.get_source_segment(src, fn)
    assert "orderflow.qqq_basket" in body and "_refuse_invesco" in body and "finally:" in body


def test_NEGATIVE_the_db_guard_does_not_carry_the_invesco_refuser():
    src, fns = _conftest_fns()
    guard = ast.get_source_segment(src, fns["_never_touch_a_real_database"])
    assert "qqq_basket" not in guard and "_refuse_invesco" not in guard and "QBAS" not in guard


def test_NEGATIVE_calling_orderflow_qqq_basket_http_by_module_path_is_refused():
    mod = importlib.import_module("orderflow.qqq_basket")
    assert mod is QB
    with pytest.raises(RuntimeError, match="Invesco calls are disabled during tests"):
        mod._http("https://example.invalid/", headers={}, impersonate="chrome", timeout=1)
    with pytest.raises(RuntimeError, match="tests/conftest.py"):
        mod._http()                                           # any call shape at all is refused


def test_the_fixture_installs_then_restores_the_seam(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(QB, "_http", sentinel)
    gen = CF._never_touch_invesco.__wrapped__()
    next(gen)
    assert QB._http is not sentinel and QB._http.__name__ == "_refuse_invesco"
    assert QB._http.__wrapped__ is sentinel
    with pytest.raises(StopIteration):
        next(gen)
    assert QB._http is sentinel


def test_NEGATIVE_the_seam_is_restored_even_when_the_session_body_raises(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(QB, "_http", sentinel)
    gen = CF._never_touch_invesco.__wrapped__()
    next(gen)
    with pytest.raises(KeyboardInterrupt):
        gen.throw(KeyboardInterrupt())
    assert QB._http is sentinel
