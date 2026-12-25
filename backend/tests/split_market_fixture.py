"""SYNTHETIC market-wide splits reads for the tests (2026-12-25). Every ticker and ratio is INVENTED; no vendor row.

`folder` runs the real reader over a fake HTTP and leaves the raw pages; `market` goes on to the real validator and
loader, so a test never holds evidence the shipped code would refuse. `market_on_file` puts such a file in the env var
the live code reads (nothing live sets it)."""
from __future__ import annotations

import json
import tempfile
from datetime import date
from functools import lru_cache
from pathlib import Path

import pytest

from sepa import split_market_read as MR

KEY = "SECRETKEY123"
GTE, LTE = MR.APPROVED_GTE.isoformat(), MR.APPROVED_LTE.isoformat()
URL = "https://api.massive.com/v3/reference/splits"
START, END = "2026-12-25T15:00:00+00:00", "2026-12-25T15:00:09+00:00"
OTHER = ("ZZOTHER", "2026-01-05", 1, 3)                       # a whole-market read is never empty


def raw(ticker, day, fr, to):
    return {"ticker": ticker, "execution_date": day, "split_from": fr, "split_to": to, "id": f"{ticker}{day}{fr}{to}"}


def cur(c, extra=""):
    return f"{URL}?cursor={c}{extra}"


def ok(rows, **more):
    """The body of a good page."""
    return dict({"status": "OK", "results": list(rows)}, **more)


class Resp:
    def __init__(self, body, code=200):
        self.status_code = code
        self.content = body if isinstance(body, bytes) else json.dumps(body).encode()


class Http:
    """Answers in order; an exception is raised. Records every GET."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def get(self, url, params=None, timeout=None, allow_redirects=True):
        self.calls.append((url, dict(params or {}), timeout, allow_redirects))
        if not self.answers:
            raise AssertionError("one GET too many")
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, Resp) else Resp(a)


def paged(*pages):
    """Answers for lists of rows, each page pointing to the next."""
    return [ok(rows, request_id=f"req{i}", **({"next_url": cur(f"p{i + 1}")} if i < len(pages) else {}))
            for i, rows in enumerate(pages, 1)]


def folder(base, *answers, gte=GTE, lte=LTE, end=END, http=None):
    """The folder of one read over `answers`, not judged yet."""
    out = Path(base) / "read"
    times = [START]
    MR.read_raw(out, gte, lte, approved=True, key=KEY, http=http or Http(*answers),
                now=lambda: times.pop() if times else end)
    return out


def artifact(base, rows=(), **kw):
    """The path of a finished file listing `rows` = [(ticker, day, from, to)] (plus OTHER)."""
    rows = sorted([OTHER] + list(rows), key=lambda r: r[1])
    out = folder(base, *paged([raw(*r) for r in rows]), **kw)
    MR.validate(out)
    return out / MR.ARTIFACT


@lru_cache(maxsize=None)
def market(rows=(), **kw) -> MR.MarketRead:
    with tempfile.TemporaryDirectory() as d:
        got = MR.load(artifact(d, rows, **kw))
    assert got.ok, got.text
    return got


def wide(sym="", rows=()) -> MR.MarketRead:
    """HAND-WIDENED evidence (2024 .. 2027), for tests about other checks whose sessions the approved range does not
    reach. `rows` = {execution_date, split_from, split_to}, listed under `sym` as the vendor would."""
    held = tuple((sym, r["execution_date"], r["split_from"], r["split_to"]) for r in rows)
    return market(held)._replace(gte=date(2024, 1, 2), through=date(2027, 12, 31))


@pytest.fixture()
def put_market(tmp_path_factory, monkeypatch):
    """put(rows) → a finished file with those rows is the one on file."""
    def put(rows=(), **kw):
        monkeypatch.setenv(MR.ENV, str(artifact(tmp_path_factory.mktemp("splits"), rows, **kw)))
    return put


@pytest.fixture(autouse=True)
def market_on_file(put_market):
    """Autouse in a module that imports it: a complete read with no split of the fixtures' own names."""
    put_market()
