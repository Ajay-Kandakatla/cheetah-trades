"""Ajay's Watch List, the owner-only GET (2026-12-29). Ajay: "I need to have a Ajays watch list with removable button when I do
the watch plus button please". Invented names only; no database, no network."""
from __future__ import annotations

import asyncio
import inspect
import json
import re
import statistics
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auth import maybe_current_user
from chart_maps.gajjala_watch import colls as CO
from chart_maps.gajjala_watch import constants as WC
from chart_maps.gajjala_watch import payload as PL
from common_watch import api as API
from common_watch import build as B
from common_watch import constants as CC
from common_watch import mine as M
from tests.test_antonacci_source_guard import _write_calls
from tests.test_common_watch_build import MON, Fake, Fakes
from tests.test_common_watch_core import aplus, ready

RUNS = 200
URL = "/chart-maps/common-watch/mine"
OWNER, CO_OWNER = "owner@example.com", "co@example.com"
B_WORD = re.compile("b" + "ounc", re.I)
STAGE_1_DOC = Path(__file__).resolve().parents[2] / "docs" / "common_watch" / "common_watch_stage1_2026_12_26.md"


def at(day, hour=15, minute=0):
    """How the live Mongo client hands a stamp back: naive UTC."""
    return datetime(2026, 12, day, hour, minute)


DOC = {"_id": "owner", "symbols": ["OLD", "NVDA", "OMH", "BRK-B", "AMD"],
       "added": {"NVDA": at(29, 19, 10), "BRK-B": at(28), "AMD": at(27)}, "moved": {"AMD": at(29, 20)}}


def reader(doc):
    return SimpleNamespace(doc=lambda: doc)


def symbols(doc):
    return [r["symbol"] for r in M.payload(MON, reader(doc))["rows"]]


@pytest.fixture
def reads(monkeypatch):
    """The owner gate and a counted read of his list."""
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER)
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", True)
    got = []
    monkeypatch.setattr(CO, "owner_doc", lambda db=None, strict=False: got.append((db, strict)) or DOC)
    return got


def client(email):
    app = FastAPI()
    app.include_router(API.router)
    app.dependency_overrides[maybe_current_user] = lambda: email
    return TestClient(app)


# ── the answer ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_exact_answer():
    out = M.payload(MON, reader(DOC))
    assert list(out) == ["state", "title", "count", "max", "rows", "words"]
    assert (out["state"], out["title"], out["count"], out["max"]) == ("ok", "Ajay's Watch List", 5, WC.MAX_SYMBOLS)
    assert list(out["words"]) == ["empty", "remove_label", "remove_title", "chart_label", "info"]
    assert out["words"]["remove_title"].format(sym="NVDA") == "Take NVDA off your list only"
    assert (out["words"]["empty"], out["words"]["remove_label"], out["words"]["chart_label"]) == (M.EMPTY_TEXT, "✕", "Chart")
    json.dumps(out, allow_nan=False)


def test_newest_first_a_move_goes_on_top_and_undated_names_go_last():
    assert symbols(DOC) == ["AMD", "NVDA", "BRK.B", "OLD", "OMH"]
    assert symbols({**DOC, "moved": {}}) == ["NVDA", "BRK.B", "AMD", "OLD", "OMH"]
    assert symbols(DOC) == CO.newest_first(CO.symbols_of(DOC), CO.top_stamps(CO.added_of(DOC), CO.moved_of(DOC)))


def test_added_at_is_the_plus_time_in_et_never_the_move_time():
    by = {r["symbol"]: r["added_at"] for r in M.payload(MON, reader(DOC))["rows"]}
    assert by == {"AMD": "2026-12-27T10:00:00-05:00", "NVDA": "2026-12-29T14:10:00-05:00",
                  "BRK.B": "2026-12-28T10:00:00-05:00", "OLD": None, "OMH": None}


def test_the_words_say_where_the_chart_can_be_drawn():
    info = M.payload(MON, reader(DOC))["words"]["info"]
    assert len(M.INFO) == 5 and info == [*M.INFO, PL.full_hint()] and str(WC.MAX_SYMBOLS) in info[-1]
    assert "needs stored bars" in info[3] and "Other names show their strategy's chart" in info[3]
    for line in [*info, M.EMPTY_TEXT, M.REMOVE_TITLE]:
        assert not re.search(r"every (row|card)|\bbuy\b", line, re.I) and not B_WORD.search(line)


def false_words(lines) -> list:
    """The sentences that were true of the old remove and of the order book, and are not true of this page."""
    return [ln for ln in lines if re.search(r"📖|order book|keeps? the app from|again today|from your watch list", ln, re.I)]


def test_the_words_say_what_the_x_does_and_name_no_order_book():
    words = M.payload(MON, reader(DOC))["words"]
    assert "✕ takes a name off this list only" in words["info"][0] and "the app may still seat it" in words["info"][0]
    assert "once the server confirms" in words["info"][0] and "off your list only" in words["remove_title"]
    assert false_words([*words["info"], words["empty"], words["remove_title"]]) == []


def test_the_x_title_served_is_the_one_the_page_types():
    page = (Path(__file__).resolve().parents[2] / "frontend/src/lib/cwMine.ts").read_text(encoding="utf-8")
    assert re.search(r"CW_MINE_REMOVE_TITLE = '([^']+)'", page).group(1) == M.REMOVE_TITLE


@pytest.mark.parametrize("line", ["✕ removes one and keeps the app from seating it again today; it leaves once the server confirms.",
                                  "📖 Book opens the live order book, one name at a time.", "Remove {sym} from your watch list"])
def test_NEGATIVE_the_old_sentences_are_caught(line):
    assert false_words([line]) == [line]


def test_the_route_serves_it_to_the_owner_from_one_strict_read(reads):
    r = client(OWNER).get(URL)
    assert r.status_code == 200 and r.json() == M.payload(MON, reader(DOC)) and r.headers["cache-control"] == "no-store"
    assert reads == [(None, True)] and CC.MINE_PATH == URL


def test_eighteen_names_are_all_there_and_nothing_is_refused():
    names = [f"A{chr(65 + i)}" for i in range(WC.MAX_SYMBOLS)]
    doc = {"symbols": list(names), "added": {}}
    out = M.payload(MON, reader(doc))
    assert out["count"] == out["max"] == len(names) and [r["symbol"] for r in out["rows"]] == names
    assert doc == {"symbols": names, "added": {}}


# ── negatives ──────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("email", [None, "", "  ", "stranger@example.com", CO_OWNER])
def test_NEGATIVE_anyone_else_gets_exactly_owner_only_and_nothing_is_read(reads, monkeypatch, email, on):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", on)
    r = client(email).get(URL)
    assert r.status_code == 200 and r.json() == PL.owner_only_payload() and reads == [] and "@" not in r.text


def test_NEGATIVE_a_direct_call_is_a_stranger(reads):
    assert json.loads(asyncio.run(API.common_watch_mine()).body) == PL.owner_only_payload() and reads == []


@pytest.mark.parametrize("value", [False, None, 0, "yes", 1])
def test_NEGATIVE_off_answers_off_and_reads_nothing(reads, monkeypatch, value):
    monkeypatch.setattr(CC, "COMMON_WATCH_ON", value)
    assert client(OWNER).get(URL).json() == {"state": "off"} and reads == []


def test_NEGATIVE_a_read_that_fails_is_an_error_never_an_empty_list(reads, monkeypatch):
    def boom(db=None, strict=False):
        raise RuntimeError("mongodb://secret")
    monkeypatch.setattr(CO, "owner_doc", boom)
    r = client(OWNER).get(URL)
    assert r.status_code == 200 and r.json() == {"state": "error", "reason": "RuntimeError"}


def test_NEGATIVE_no_database_is_an_error_through_the_real_reader(monkeypatch):
    monkeypatch.setattr(CO, "colls", lambda db=None: None)
    assert M.payload(MON) == {"state": "error", "reason": "RuntimeError"}


@pytest.mark.parametrize("doc", [None, {}, {"symbols": []}, {"symbols": None, "added": "x"}])
def test_nothing_on_file_is_an_empty_list(doc):
    out = M.payload(MON, reader(doc))
    assert (out["state"], out["rows"], out["count"]) == ("ok", [], 0) and out["words"]["empty"] == M.EMPTY_TEXT


def test_NEGATIVE_junk_names_and_stamps_are_dropped():
    doc = {"symbols": ["NVDA", None, 7, "  ", "nvda", "OMH", ["X"]],
           "added": {"NVDA": "yesterday", "OMH": at(28), 5: at(29), "": at(29)}, "moved": ["x"]}
    assert M.payload(MON, reader(doc))["rows"] == [{"symbol": "OMH", "added_at": "2026-12-28T10:00:00-05:00"},
                                                   {"symbol": "NVDA", "added_at": None}]


def test_an_aware_stamp_reads_the_same():
    aware = (datetime(2026, 12, 29, 19, 10, tzinfo=timezone.utc)).astimezone(timezone(timedelta(hours=9)))
    assert M.payload(MON, reader({"symbols": ["NVDA"], "added": {"NVDA": aware}}))["rows"][0]["added_at"] == \
        "2026-12-29T14:10:00-05:00"


@pytest.mark.parametrize("method", ["post", "put", "delete", "patch"])
def test_NEGATIVE_get_only(reads, method):
    assert getattr(client(OWNER), method)(URL).status_code == 405 and reads == []


def test_NEGATIVE_the_module_writes_nothing():
    import ast
    src = inspect.getsource(M)
    assert _write_calls(ast.parse(src)) == [] and not B_WORD.search(src)
    assert not re.search(r"\.(add|remove|dismiss|update_one|insert_one|delete_one|replace_one|touch|move)\(", src)


def pointer_section(text: str) -> str:
    """The 12-29 section of the stage 1 doc, on one line."""
    return " ".join(text.split("## Ajay's Watch List and the 5-min chart (2026-12-29)")[1].split("\n## ")[0].split())


def names_the_write(section: str) -> bool:
    return "with one write" in section and "➕ and ✕ change his own list" in section and "existing add route" in section \
        and "list-only `DELETE /chart-maps/common-watch/mine/{symbol}`" in section


def test_the_stage_1_doc_names_the_one_write():
    assert names_the_write(pointer_section(STAGE_1_DOC.read_text(encoding="utf-8")))


def test_the_stage_1_doc_lists_every_route():
    where = " ".join(STAGE_1_DOC.read_text(encoding="utf-8").split("\n## Where\n")[1].split("\n## ")[0].split())
    for path, methods in [(r.path, r.methods) for r in API.router.routes]:
        assert f"`{min(methods)} {path}" in where, path


@pytest.mark.parametrize("section", [
    "Still display only, still behind `COMMON_WATCH_ON`.",
    "with one write since: ➕ and ✕ change his own list, through the owner's existing add and remove routes."])
def test_NEGATIVE_a_bare_display_only_or_the_old_remove_does_not_pass(section):
    assert not names_the_write(section)


def test_the_page_doc_says_how_long_the_app_may_keep_a_seat():
    page = STAGE_1_DOC.with_name("watch_mine_rich_charts_2026_12_29.md").read_text(encoding="utf-8")
    part = " ".join(page.split("## ✕ is list only")[1].split("\n## ")[0].split())
    assert f"up to {WC.RULES_KEEP_SESSIONS} sessions" in part and f"up to {WC.RUNNERS_KEEP_SESSIONS} sessions" in part
    assert "the same day" not in part


# ── the board request is not slower ────────────────────────────────────────────────────────────────────────────────


def full_board() -> tuple:
    """(held raws, adapters): every source with seven rows, no thread and no read."""
    row = {CC.GAJJALA: aplus, CC.LUK: lambda **k: aplus(CC.LUK, **k)}
    fakes = Fakes(**{s: Fake(s, [row.get(s, ready)(symbol=f"{s[:2].upper()}{c}") for c in "ABCDEFG"]) for s in CC.SOURCES})
    return {s: B.Held(stamp=("s", 1), raw={"rows": fakes.by[s].rows}, built_at=MON) for s in CC.SOURCES}, fakes


def test_the_board_answer_is_timed():
    """Printed with -s, never a pass mark: a wall-clock limit would fail on a busy machine."""
    held, fakes = full_board()
    ms = []
    for _ in range(RUNS):
        t = time.perf_counter()
        out = B.assemble(MON, held, fakes)
        ms.append((time.perf_counter() - t) * 1000)
    print(f"\nassemble x{RUNS}: median {statistics.median(ms):.2f} ms, worst {max(ms):.2f} ms")
    assert out["state"] == "on" and sum(len(s["cards"]) for b in out["blocks"] for s in b["sources"]) == 5 * len(CC.SOURCES)


# ── the page's list of known failures ──────────────────────────────────────────────────────────────────────────────
def known_failures():
    """{test file: its row} from the page's table."""
    page = Path(__file__).resolve().parents[2] / "docs/common_watch/watch_mine_rich_charts_2026_12_29.md"
    part = page.read_text(encoding="utf-8").split("## Known backend failures", 1)[1].split("\n## ", 1)[0]
    rows = [ln for ln in part.splitlines() if ln.startswith("| `test_")]
    return {name: ln for ln in rows for name in re.findall(r"`(test_\w+\.py)`", ln.split(" | ", 1)[0])}


def test_every_known_failure_names_a_test_file_that_exists():
    got = known_failures()
    assert len(got) == 23
    assert [n for n in got if not (Path(__file__).parent / n).is_file()] == []


def test_NEGATIVE_the_known_failures_never_excuse_this_change():
    """G8 breaks because of this change, so it was mended, not listed. Nor may this change's own tests be waved through."""
    got = known_failures()
    assert "test_depth_guards_2026_11_29.py" not in got
    assert not [n for n in got if "common_watch" in n and n != "test_common_watch_api.py"]
    assert "COMMON_WATCH_ON" in got["test_common_watch_api.py"]
