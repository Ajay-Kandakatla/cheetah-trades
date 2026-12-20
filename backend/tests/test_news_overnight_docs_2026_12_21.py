"""🌙 Overnight news — docs/chart_maps/news_overnight.md names every field the code writes (spec news_cron §WP docs).

Pins the §8 fetch-ledger row against the keys `news_overnight_links.after_read` returns, and the harvest CLI line
against the keys a ran `harvest` returns. A field added to the code and not to the doc fails here; so does a field
named in the doc that the code never writes. No socket, no store: every seam is injected.
"""
import os
import re
import socket
import sys
from datetime import date, datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import stocktwits_client as stc  # noqa: E402
from chart_maps import news_overnight_core as C  # noqa: E402
from chart_maps import news_overnight_links as L  # noqa: E402

DOC = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "chart_maps", "news_overnight.md")
SESSION = date(2026, 12, 22)
NIGHT = datetime(2026, 12, 21, 20, 10, tzinfo=C.ET).astimezone(timezone.utc)
S = 1_000_000.0


@pytest.fixture(autouse=True)
def _no_network_no_store(monkeypatch):
    def _no_socket(*a, **k):
        raise AssertionError("a test opened a socket")
    monkeypatch.setattr(socket.socket, "connect", _no_socket)
    monkeypatch.setattr(stc, "_http_get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("HTTP reached")))
    monkeypatch.setattr(C, "coll", lambda name: None)
    monkeypatch.delenv(C.KILL_ENV, raising=False)
    yield


def _doc() -> str:
    with open(DOC, encoding="utf-8") as fh:
        return fh.read()


def _ledger_row_fields(text: str) -> set:
    rows = [ln for ln in text.splitlines() if ln.startswith("| fetch ledger |")]
    assert len(rows) == 1, rows
    return set(re.findall(r"`([a-z_]+)(?::[^`]*)?`", rows[0].split("|")[-2]))


def _harvest_line_fields(text: str) -> set:
    m = re.search(r"Its JSON line: (.*?)\(symbols whose", text, re.S)
    assert m, "harvest JSON line missing from the doc"
    return set(re.findall(r"`([a-z_]+)`", m.group(1)))


def _ok(pages=1, end="exhausted"):
    return {"ok": True, "reason": None, "reason_code": "ok", "pages": pages, "end": end,
            "end_reason_code": None, "kept": 0,
            "messages": [{"_epoch": S + 50, "links": []}, {"_epoch": S + 20, "links": []}]}


def _after_read_keys() -> set:
    keys = set()
    old = {"stop_epoch": S - 500, "newest_epoch": S - 100, "strikes": 0, "holes": 0}
    for res in (_ok(), _ok(pages=C.NO_ST_MAX_PAGES, end="max_pages"),
                {"ok": False, "reason": "x", "reason_code": "timeout", "messages": [], "pages": 0}):
        doc, _hole = L.after_read(dict(old), res, stop=S - 500, now_epoch=S + 999)
        keys |= set(doc)
    return keys


class _Coll:
    def find(self, *a, **k):
        return []

    def create_index(self, *a, **k):
        pass

    def update_one(self, *a, **k):
        pass

    def replace_one(self, *a, **k):
        raise RuntimeError("write down")


def _harvest_keys() -> dict:
    def feed(start, end):
        return [{"title": "t", "tickers_tagged": ["NVDA"], "published": start.timestamp()}], {}
    return L.harvest(SESSION, now=NIGHT, fetch=feed, candidates=[], coll=_Coll(), sleep=lambda s: None,
                     stream=lambda sym, **kw: _ok())


def test_ledger_row_names_every_field_after_read_writes():
    code = _after_read_keys() | {"kind", "session", "symbol"}
    assert {"reads", "requests"} <= code
    assert code == _ledger_row_fields(_doc())


def test_ledger_row_check_fails_when_a_field_is_dropped():
    text = _doc().replace("`reads` (reads of this symbol this session), ", "")
    assert "reads" not in _ledger_row_fields(text)
    assert _after_read_keys() | {"kind", "session", "symbol"} != _ledger_row_fields(text)


def test_ledger_row_check_fails_on_a_field_the_code_never_writes():
    text = _doc().replace("`hole_until_epoch` |", "`hole_until_epoch`, `poster` |")
    assert _after_read_keys() | {"kind", "session", "symbol"} != _ledger_row_fields(text)


def test_harvest_line_names_every_key_including_write_errors():
    r = _harvest_keys()
    assert r["ran"] is True
    assert r["write_errors"] == 1
    assert set(r) == _harvest_line_fields(_doc())


def test_harvest_line_check_fails_without_write_errors():
    text = _doc().replace("`stopped`, `write_errors` (symbols", "`stopped` (symbols")
    assert "write_errors" not in _harvest_line_fields(text)
    assert set(_harvest_keys()) != _harvest_line_fields(text)
