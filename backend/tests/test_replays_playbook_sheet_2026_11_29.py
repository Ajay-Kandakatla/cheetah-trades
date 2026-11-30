"""📑 Playbook cheat sheet — the listing engine, the never-fatal guard and the ONE owner-only picture route
(spec vpa cheat sheet §3.3 / §4 WP-be, 2026-11-29).

Ajay 2026-11-29 (Sun), verbatim: "Also Can you create a cheat sheet off sell off and Buying and put the images on next to
the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too" · then: "So on
thie table I wanna see what the Candle is like and volume is like".

App shape = test_replays_playbook_2026_11_27.py (`GZipMiddleware(minimum_size=1024)`, `is_primary_admin` monkeypatched,
`API.router` included — so the `router.include_router(sheet_router)` line in api.py is what is exercised); its `side()` /
`put()` / `fdir()` / `two_chapters()` / `_app()` / `_consts()` / `_host()` / `_repo()` helpers are reused by import.

NEGATIVES: C3 (a raising / unreadable sheet never touches the videos listing) · C6 (only the newest COMPLETE build is
served; every other image is stale and 404) · every refused sidecar · symlinks · traversal · non-owner / no header ·
source pins · guarded host paths (publisher / build constants, the real publisher end to end).
"""
from __future__ import annotations

import functools
import json
import logging
import os
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from chart_maps.replays import constants as C
from chart_maps.replays import playbook as PB
from chart_maps.replays import playbook_sheet as PS
from tests.test_replays_playbook_2026_11_27 import (
    OTHER, OWN, ROUTE_RE, _app, _consts, _host, _repo, fdir, put, side, two_chapters,
)

PKG = Path(__file__).resolve().parents[1] / "chart_maps" / "replays"
PAP = C.PLAYBOOK_API_PATH
VPA = "2026-11-28_vpa_vap"
B1, B2 = "20261129T151500", "20261130T090000"
PIC = (1120, 700)
WIDE = (2200, 1400)
TABLES = {"selling": ("vpa_03_selling", "Selling signs: our rule, her page"),
          "buying": ("vpa_04_buying", "Buying signs: our rule, her page")}
ROWS = {"selling": [(1, "Top climax", "2+ stars at 2x+ vol in 10 bars, after a rise", "p.63-65", "S-climax",
                     "two shooting stars on heavy volume at the same high"),
                    (2, "Shooting star", "upper wick 2x body; grade = volume word", "p.63-65", "S-star",
                     "a long upper wick on 2.5x volume")],
        "buying": [(1, "Bottom climax", "1 bar 3x+ vol after a fall, then a close up", "p.66-68", "B-climax",
                    "a wide down bar on ultra volume, then a close up"),
                   (2, "Hammer", "lower wick 2x body; grade = volume word", "p.66-68", "B-hammer",
                    "a long lower wick on 2.5x volume")]}
EX_ROWS = (1,)                    # row 1 of each side has a real example, row 2 the honest no-example cell


# ── helpers ───────────────────────────────────────────────────────────────────────────────────────────────────
@functools.lru_cache(maxsize=None)
def png_bytes(w: int = PIC[0], h: int = PIC[1]) -> bytes:
    """A real (black) PNG, stdlib only."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = (b"\x00" + b"\x00" * (3 * w)) * h
    return (PS.PNG_MAGIC + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def nm(build, side_, nn=None, image="table_wide"):
    if image == "table_wide":
        return C.PLAYBOOK_SHEET_TABLE_NAME_FMT.format(build=build.lower(), side=side_)
    return C.PLAYBOOK_SHEET_NAME_FMT.format(build=build.lower(), side=side_, nn=nn, image=image)


def ex_block(side_, nn, source_kind="film_data", vr=2.31):
    return {"id": f"AKAN|2026-11-24|{side_}{nn}", "ticker": "AKAN", "date": "2026-11-24", "tf": "5-min",
            "start_et": "09:45", "end_et": "09:50", "vr": vr, "source_kind": source_kind,
            "ringed_et": ["09:45-09:50"], "window_et": ["08:35-08:40", "09:45-09:50"], "pivot_et": None,
            "note": "2 bars", "level": None, "distance": 0.144, "hits_found": 12, "hits_clean": 4}


def sheet_side(build, side_, nn=None, image="sketch", ex_rows=EX_ROWS, slug=VPA, png=None, stories=None):
    """The §3.1 sidecar of one picture, key for key (extra keys the app ignores included). `stories` = {(side, nn):
    story} rides in `row.story` and the table rows' `story`, as build_cheatsheet writes it (2026-11-29)."""
    stories = stories or {}
    cid, heading = TABLES[side_]
    w, h = WIDE if image == "table_wide" else PIC
    body = {"kind": "playbook_sheet", "schema": 1, "build_id": build, "file": nm(build, side_, nn, image),
            "bytes": len(png if png is not None else png_bytes(w, h)), "width": w, "height": h, "image": image,
            "film": {"slug": slug, "folder": "2026-11-28_vpa_film"}, "side": side_, "chapter_id": cid,
            "table_heading": heading, "row": None, "sketch": None, "example": None, "no_example_text": None,
            "drawn_labels": ["SKETCH · a drawing, not real prices", "2.5x"], "font_px_min": 48,
            "honesty": C.PLAYBOOK_SHEET_HONESTY, "engine": "engine/detect_vpa.py detect(df, N_5M=20)",
            "created_at": "2026-11-29T15:15:00-05:00"}
    if image == "table_wide":
        body["rows"] = [{"nn": r[0], "sign": r[1], "rule_id": r[4],
                         "example_id": ex_block(side_, r[0])["id"] if r[0] in ex_rows else None}
                        for r in ROWS[side_]]
        for tr in body["rows"]:
            if (side_, tr["nn"]) in stories:
                tr["story"] = stories[(side_, tr["nn"])]
        return body
    r = ROWS[side_][nn - 1]
    body["row"] = {"nn": nn, "sign": r[1], "rule_text": r[2], "page": r[3], "rule_id": r[4], "rule_label": "x"}
    if (side_, nn) in stories:
        body["row"]["story"] = stories[(side_, nn)]
    body["sketch"] = {"example_key": "k", "caption": r[5], "bars_shown": 8}
    if nn in ex_rows:
        body["example"] = ex_block(side_, nn)
    else:
        body["no_example_text"] = C.PLAYBOOK_SHEET_NO_EXAMPLE_TEXT
    return body


def put_pic(d: Path, body, png: bytes, raw=None, name=None):
    d.mkdir(parents=True, exist_ok=True)
    n = name or body["file"]
    (d / n).write_bytes(png)
    (d / (n[: -len(".png")] + ".json")).write_text(raw if raw is not None else json.dumps(body), encoding="utf-8")


def put_build(d: Path, build=B1, sides=C.PLAYBOOK_SHEET_SIDES, ex_rows=EX_ROWS, skip=(), edit=None, slug=VPA,
              stories=None):
    """A whole build with NAME_FMT names (sketches, examples, tables LAST). `skip` = (side, nn, image) keys not written;
    `edit` = {key: fn(body, png) -> (body | None, png, raw | None)}. Returns the written picture names."""
    edit = edit or {}
    keys = [(s, r[0], "sketch") for s in sides for r in ROWS[s]]
    keys += [(s, r[0], "example") for s in sides for r in ROWS[s] if r[0] in ex_rows]
    keys += [(s, None, "table_wide") for s in sides]
    out = []
    for k in keys:
        if k in skip:
            continue
        s, nn, image = k
        png = png_bytes(*(WIDE if image == "table_wide" else PIC))
        body = sheet_side(build, s, nn, image, ex_rows, slug=slug, png=png, stories=stories)
        raw = None
        if k in edit:
            body, png, raw = edit[k](body, png)
        put_pic(d, body, png, raw=raw, name=nm(build, s, nn, image))
        out.append(nm(build, s, nn, image))
    return out


def vpa_film(r: Path) -> Path:
    d = fdir(r, VPA)
    for nn, cid, title in ((3, "vpa_03_selling", "Selling signs"), (4, "vpa_04_buying", "Buying signs")):
        put(d, side(f"{nn:02d}_{cid}.mp4", variant="desktop", nn=nn, cid=cid, title=title, height=1080, slug=VPA))
    return d


def sdir(r: Path) -> Path:
    return fdir(r, VPA) / C.PLAYBOOK_SHEET_SUB


@pytest.fixture()
def root(tmp_path):
    r = tmp_path / "replays"
    (r / C.VIDEOS_SUB).mkdir(parents=True)
    two_chapters(r)                    # the GG film: never touched by a sheet
    vpa_film(r)
    return r


@pytest.fixture()
def wired(monkeypatch, root):
    return TestClient(_app(monkeypatch, root))


def _film(p, slug=VPA):
    return next(f for f in p["films"] if f["slug"] == slug)


def _no_sheet_payload(monkeypatch, r):
    with monkeypatch.context() as m:
        m.setattr(PS, "sheet_payload", lambda *a, **k: None)
        return PB.payload(r)


def _srcs(sheet):
    out = []
    for t in sheet["tables"]:
        out.append(t["wide"]["src"])
        for row in t["rows"]:
            out.append(row["sketch"]["src"])
            if row["example"] is not None:
                out.append(row["example"]["src"])
    return out


def _split(src):
    film, name = src.split("/")[-2:]
    return film, name


# ── constants ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_constants_block():
    assert C.PLAYBOOK_SHEET_SUB == "cheatsheet" and C.PLAYBOOK_SHEET_KIND == "playbook_sheet"
    assert C.PLAYBOOK_SHEET_SCHEMA == 1
    assert C.PLAYBOOK_SHEET_PATH == "/chart-maps/replays/playbook/sheet/{film}/{name}"
    assert nm(B1, "selling", 1, "sketch") == "b20261129t151500_selling_01_sketch.png"
    assert nm(B1, "buying") == "b20261129t151500_buying_table_wide.png"
    for n in (nm(B1, "selling", 1, "sketch"), nm(B1, "buying")):
        assert C.PLAYBOOK_SHEET_FILE_RE.fullmatch(n)
    assert C.PLAYBOOK_SHEET_SIDES == ("selling", "buying")
    assert C.PLAYBOOK_SHEET_IMAGES == ("sketch", "example", "table_wide")
    assert set(C.PLAYBOOK_SHEET_SOURCE_WORDS) == {"film_data", "bars_day", "bars_winners", "bars_multiday"}
    assert C.PLAYBOOK_SHEET_LEGEND.startswith("line = mean volume of the 20 prior bars")
    assert C.PLAYBOOK_SHEET_HEADERS == {"Content-Encoding": "identity", "Cache-Control": "private, no-transform",
                                        "X-Content-Type-Options": "nosniff"}
    assert C.PLAYBOOK_SHEET_TITLE == "📑 Cheat sheet"
    assert "UNMEASURED" in C.PLAYBOOK_SHEET_NOTE and "stops at the firing bar" in C.PLAYBOOK_SHEET_NOTE


@pytest.mark.parametrize("bad", ["../x.png", "X.png", "a.png\n", "a.jpg", "_a.png", "a b.png", ""])
def test_NEGATIVE_sheet_file_re_refuses(bad):
    assert C.PLAYBOOK_SHEET_FILE_RE.fullmatch(bad) is None


def test_banned_pattern_catches_the_b_word_not_reversal():
    assert C.PLAYBOOK_SHEET_BANNED.search("a BOUNCE top") and C.PLAYBOOK_SHEET_BANNED.search("bouncing")
    assert C.PLAYBOOK_SHEET_BANNED.search("reversal at the low") is None


# ── no sheet → today's bytes ──────────────────────────────────────────────────────────────────────────────────
def _junk_only(d):
    d.mkdir(parents=True)
    (d / nm(B1, "selling", 1, "sketch")).write_bytes(png_bytes())            # a png with no sidecar
    (d / "junk.json").write_text("{", encoding="utf-8")                       # a malformed sidecar
    (d / "notes.txt").write_text("hi", encoding="utf-8")


@pytest.mark.parametrize("make", [None, "empty", "junk"])
def test_no_or_empty_or_refused_sheet_serves_the_no_sheet_payload(monkeypatch, root, make):
    base = _no_sheet_payload(monkeypatch, root)
    if make == "empty":
        sdir(root).mkdir()
    elif make == "junk":
        _junk_only(sdir(root))
    p = PB.payload(root)
    assert p == base
    assert "cheatsheet" not in json.dumps(p)
    assert p["counts"] == {"films": 2, "chapters": 4, "videos": 6, "skipped_bad": 0, "no_sidecar": 0}


# ── C3: never fatal ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("exc", [RuntimeError("boom"), KeyError("tables"), PermissionError("denied")])
@pytest.mark.parametrize("target", ["sheet_payload", "read_sheet"])
def test_C3_a_raising_sheet_never_touches_the_videos_listing(monkeypatch, root, caplog, exc, target):
    put_build(sdir(root))
    base = _no_sheet_payload(monkeypatch, root)
    assert "cheatsheet" in _film(PB.payload(root))           # the build is good: the guard is what we test

    def boom(*a, **k):
        raise exc
    monkeypatch.setattr(PS, target, boom)
    caplog.set_level(logging.WARNING)
    p = PB.payload(root)
    assert p == base
    assert [f["slug"] for f in p["films"]] == [VPA, "2026-11-27_gg_film"]
    assert any("cheat sheet skipped" in r.getMessage() for r in caplog.records)


def test_C3_an_unreadable_cheatsheet_folder_is_no_sheet_never_a_500(monkeypatch, root, wired):
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("root reads a chmod 000 folder")
    put_build(sdir(root))
    base = _no_sheet_payload(monkeypatch, root)
    os.chmod(sdir(root), 0)
    try:
        assert PB.payload(root) == base
        r = wired.get(PAP, headers=OWN)
        assert r.status_code == 200 and "cheatsheet" not in r.text
    finally:
        os.chmod(sdir(root), 0o755)


# ── the served shape ──────────────────────────────────────────────────────────────────────────────────────────
def _src(name):
    return C.PLAYBOOK_SHEET_PATH.format(film=VPA, name=name)


def test_a_complete_build_is_served_key_for_key(root):
    put_build(sdir(root))
    p = PB.payload(root)
    sh = _film(p)["cheatsheet"]
    ex_text = "AKAN · Tue 2026-11-24 · 5-min · 09:45–09:50 ET · vol 2.3x · the film's AKAN day"
    selling = {
        "key": "selling", "side": "selling", "heading": "Selling signs: our rule, her page",
        "chapter_id": "vpa_03_selling", "chapter_key": "03_vpa_03_selling",
        "wide": {"src": _src(nm(B1, "selling")), "width": 2200, "height": 1400,
                 "alt": "Selling signs: our rule, her page — whole table"},
        "rows": [
            {"key": "selling_01", "nn": 1, "sign": "Top climax", "rule": "2+ stars at 2x+ vol in 10 bars, after a rise",
             "page": "p.63-65", "rule_id": "S-climax",
             "sketch": {"src": _src(nm(B1, "selling", 1, "sketch")), "width": 1120, "height": 700,
                        "alt": "sketch (a drawing): Top climax"},
             "sketch_caption": "two shooting stars on heavy volume at the same high",
             "example": {"src": _src(nm(B1, "selling", 1, "example")), "width": 1120, "height": 700,
                         "alt": f"real example: Top climax — {ex_text}"},
             "example_text": ex_text, "no_example_text": None},
            {"key": "selling_02", "nn": 2, "sign": "Shooting star", "rule": "upper wick 2x body; grade = volume word",
             "page": "p.63-65", "rule_id": "S-star",
             "sketch": {"src": _src(nm(B1, "selling", 2, "sketch")), "width": 1120, "height": 700,
                        "alt": "sketch (a drawing): Shooting star"},
             "sketch_caption": "a long upper wick on 2.5x volume",
             "example": None, "example_text": None,
             "no_example_text": "no clean real example found in the bars searched"},
        ]}
    assert sh["tables"][0] == selling
    assert {k: v for k, v in sh.items() if k != "tables"} == {
        "title": "📑 Cheat sheet", "note": C.PLAYBOOK_SHEET_NOTE, "legend": C.PLAYBOOK_SHEET_LEGEND,
        "honesty": C.PLAYBOOK_SHEET_HONESTY, "build_id": B1,
        "columns": [{"key": "text", "label": "sign · our rule (numbers MINE) · page"},
                    {"key": "sketch", "label": "sketch"}, {"key": "example", "label": "real example"}],
        "whole_text": "🖼 whole table",
        "counts": {"images": 8, "rows": 4, "skipped_bad": 0, "stale": 0, "builds_incomplete": 0}}
    b = sh["tables"][1]
    assert (b["key"], b["chapter_key"], [r["key"] for r in b["rows"]]) == ("buying", "04_vpa_04_buying",
                                                                          ["buying_01", "buying_02"])
    assert set(b) == set(selling) and set(b["rows"][0]) == set(selling["rows"][0])
    assert "cheatsheet" not in _film(p, "2026-11-27_gg_film")
    assert p["counts"] == {"films": 2, "chapters": 4, "videos": 6, "skipped_bad": 0, "no_sidecar": 0}
    for s in _srcs(sh):
        assert PS.resolve_sheet(*_split(s), root) is not None, s


def test_chapter_key_is_none_when_no_served_chapter_has_the_table_id(root):
    def other(body, png):
        body["chapter_id"] = "vpa_09_other"
        return body, png, None
    put_build(sdir(root), edit={("selling", None, "table_wide"): other})
    t = _film(PB.payload(root))["cheatsheet"]["tables"][0]
    assert t["chapter_id"] == "vpa_09_other" and t["chapter_key"] is None


@pytest.mark.parametrize("kind", sorted(C.PLAYBOOK_SHEET_SOURCE_WORDS))
def test_example_text_weekday_one_decimal_and_the_source_words(kind):
    ex = {"ticker": "BGLC", "date": "2026-11-27", "tf": "5-min", "start_et": "13:55", "end_et": "14:00",
          "vr": 3.449, "source_kind": kind}
    assert PS._example_text(ex) == (f"BGLC · Fri 2026-11-27 · 5-min · 13:55–14:00 ET · vol 3.4x · "
                                    f"{C.PLAYBOOK_SHEET_SOURCE_WORDS[kind]}")


# ── C6: the newest COMPLETE build ─────────────────────────────────────────────────────────────────────────────
def _assert_b1_served(wired, root, b2_names, incomplete=1):
    sh = _film(PB.payload(root))["cheatsheet"]
    assert sh["build_id"] == B1 and sh["counts"]["builds_incomplete"] == incomplete
    assert sh["counts"]["stale"] == len(b2_names)
    for n in b2_names:
        assert PS.resolve_sheet(VPA, n, root) is None
        assert wired.get(_src(n), headers=OWN).status_code == 404, n
    for s in _srcs(sh):
        assert wired.get(s, headers=OWN).status_code == 200, s


@pytest.mark.parametrize("skip", [{("buying", 2, "sketch")}, {("buying", None, "table_wide")},
                                  {("selling", 1, "example")}])
def test_C6_an_incomplete_newer_build_leaves_the_older_complete_one_served(wired, root, caplog, skip):
    put_build(sdir(root), B1)
    caplog.set_level(logging.WARNING)
    b2 = put_build(sdir(root), B2, skip=skip)
    _assert_b1_served(wired, root, b2)
    assert any("incomplete build" in r.getMessage() and B2 in r.getMessage() for r in caplog.records)


def test_C6_only_an_incomplete_build_serves_no_cheatsheet(root):
    put_build(sdir(root), B1, sides=("selling",))
    p = PB.payload(root)
    assert "cheatsheet" not in _film(p)
    lst = PS.read_sheet(VPA, root)
    assert lst["counts"]["builds_incomplete"] == 1 and lst["files"] == frozenset()


def test_C6_two_complete_builds_serve_the_newer_and_the_older_is_stale_404(wired, root):
    b1 = put_build(sdir(root), B1)
    put_build(sdir(root), B2)
    sh = _film(PB.payload(root))["cheatsheet"]
    assert sh["build_id"] == B2 and sh["counts"]["stale"] == len(b1) == 8 and sh["counts"]["builds_incomplete"] == 0
    for n in b1:
        assert wired.get(_src(n), headers=OWN).status_code == 404
    assert all(B2.lower() in s for s in _srcs(sh))


def test_C6_a_sketch_whose_example_id_differs_from_its_table_makes_the_build_incomplete(root):
    def drift(body, png):
        body["example"]["id"] = "AKAN|2026-11-25|other"
        return body, png, None
    put_build(sdir(root), B1, edit={("selling", 1, "sketch"): drift})
    assert "cheatsheet" not in _film(PB.payload(root))
    assert PS.read_sheet(VPA, root)["counts"]["builds_incomplete"] == 1


def test_C6_an_example_image_the_table_does_not_list_is_stale_not_served(root):
    put_build(sdir(root), B1)
    body = sheet_side(B1, "selling", 2, "example", ex_rows=(1, 2))
    put_pic(sdir(root), body, png_bytes())
    sh = _film(PB.payload(root))["cheatsheet"]
    assert sh["build_id"] == B1 and sh["counts"]["stale"] == 1
    assert PS.resolve_sheet(VPA, nm(B1, "selling", 2, "example"), root) is None


def test_C6_a_sidecar_named_with_another_builds_prefix_is_skipped_bad(root):
    put_build(sdir(root), B1)
    body = sheet_side(B1, "selling", 1, "sketch")
    alien = nm(B2, "selling", 1, "sketch")
    body["file"] = alien
    put_pic(sdir(root), body, png_bytes(), name=alien)
    lst = PS.read_sheet(VPA, root)
    assert lst["build_id"] == B1 and lst["counts"]["skipped_bad"] == 1 and alien not in lst["files"]


def test_C6_past_files_max_no_sheet_and_one_warning(monkeypatch, root, caplog):
    put_build(sdir(root), B1)
    monkeypatch.setattr(C, "PLAYBOOK_SHEET_FILES_MAX", 5)
    caplog.set_level(logging.WARNING)
    p = PB.payload(root)
    assert "cheatsheet" not in _film(p)
    warns = [r for r in caplog.records if "no cheat sheet served" in r.getMessage()]
    assert len(warns) == 1
    assert PS.resolve_sheet(VPA, nm(B1, "selling"), root) is None


def test_a_build_published_later_is_picked_up_on_the_next_call(root):
    put_build(sdir(root), B1)
    assert _film(PB.payload(root))["cheatsheet"]["build_id"] == B1
    put_build(sdir(root), B2)
    assert _film(PB.payload(root))["cheatsheet"]["build_id"] == B2


# ── the picture route ─────────────────────────────────────────────────────────────────────────────────────────
def test_every_served_src_is_200_png_identity_private_nosniff_exact_bytes(wired, root):
    put_build(sdir(root))
    body = json.loads(wired.get(PAP, headers=OWN).text)
    srcs = _srcs(_film(body)["cheatsheet"])
    assert len(srcs) == 8
    for s in srcs:
        r = wired.get(s, headers={**OWN, "Accept-Encoding": "gzip"})
        assert r.status_code == 200, s
        assert r.headers["content-type"] == "image/png"
        assert r.headers["content-encoding"] == "identity"
        assert r.headers["cache-control"] == "private, no-transform"
        assert r.headers["x-content-type-options"] == "nosniff"
        want = (sdir(root) / _split(s)[1]).read_bytes()
        assert r.content == want and len(want) > 1024          # above the gzip floor
        h = wired.head(s, headers=OWN)
        assert h.status_code == 200 and h.content == b"" and int(h.headers["content-length"]) == len(want)


def test_a_query_string_does_not_change_the_answer(wired, root):
    put_build(sdir(root))
    good = _src(nm(B1, "selling", 1, "sketch"))
    assert wired.get(good + "?v=1", headers=OWN).content == wired.get(good, headers=OWN).content
    (sdir(root) / nm(B1, "selling", 9, "sketch")).write_bytes(png_bytes())
    assert wired.get(_src(nm(B1, "selling", 9, "sketch")) + "?v=1", headers=OWN).status_code == 404


def _engine_must_not_run(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the engine ran for a non-owner")
    for n in ("resolve_sheet", "read_sheet", "sheet_payload"):
        monkeypatch.setattr(PS, n, boom)


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_NEGATIVE_non_owner_is_404_and_the_engine_never_runs(wired, root, monkeypatch, method):
    put_build(sdir(root))
    _engine_must_not_run(monkeypatch)
    r = wired.request(method, _src(nm(B1, "selling", 1, "sketch")), headers={"X-User-Email": OTHER})
    assert r.status_code == 404 and r.content != png_bytes()


def test_NEGATIVE_no_header_is_401(wired, root):
    put_build(sdir(root))
    assert wired.get(_src(nm(B1, "selling", 1, "sketch"))).status_code == 401


@pytest.fixture()
def traps(root):
    """Real files behind every traversal attempt, so a 404 proves the guard and not a missing file."""
    put_build(sdir(root))
    (fdir(root, VPA) / "x.png").write_bytes(png_bytes())                    # a png in the film root
    (root / C.VIDEOS_SUB / "secret.png").write_bytes(png_bytes())
    (sdir(root) / nm(B1, "selling", 9, "sketch")).write_bytes(png_bytes())  # an unlisted png in the folder
    return root


_SK = nm(B1, "selling", 1, "sketch")


@pytest.mark.parametrize("path", [
    f"{PAP}/sheet/{VPA}/..%2Fx.png",
    f"{PAP}/sheet/{VPA}/..%2F..%2F..%2Fsecret.png",
    f"{PAP}/sheet/%2e%2e/secret.png",
    f"{PAP}/sheet/{VPA}/%2e%2e%2fx.png",
    f"{PAP}/sheet/{VPA}/../../secret.png",
    f"{PAP}/sheet/{VPA}/x.png",
    f"{PAP}/sheet/{VPA}/{_SK[:-4]}.json",
    f"{PAP}/sheet/{VPA}/{_SK.upper()}",
    f"{PAP}/sheet/{VPA}%0A/{_SK}",
    f"{PAP}/sheet/{VPA}/{_SK}%0A",
    f"{PAP}/sheet/{VPA}/{nm(B1, 'selling', 9, 'sketch')}",
    f"{PAP}/sheet/{VPA}/03_vpa_03_selling.mp4",
    f"{PAP}/sheet/2026-11-27_gg_film/{_SK}",
    f"{PAP}/video/{VPA}/{_SK}",
    f"{PAP}/video/{VPA}/{C.PLAYBOOK_SHEET_SUB}%2F{_SK}",
])
def test_NEGATIVE_traversal_is_404_never_the_bytes(wired, traps, path):
    r = wired.get(path, headers=OWN)
    assert r.status_code == 404, (path, r.status_code)
    assert r.content != png_bytes()


# ── the accept rule: every refusal is skipped_bad + one log line, never a 500 ─────────────────────────────────
def _set(path, value):
    def fn(body, png):
        o = body
        for k in path[:-1]:
            o = o[k]
        o[path[-1]] = value
        return body, png, None
    return fn


def _drop(key):
    def fn(body, png):
        body.pop(key, None)
        return body, png, None
    return fn


def _raw(fn_txt):
    def fn(body, png):
        return body, png, fn_txt(json.dumps(body))
    return fn


def _png(new):
    def fn(body, png):
        body["bytes"] = len(new)
        return body, new, None
    return fn


SK1, SK2, EX1, TBL = ("selling", 1, "sketch"), ("selling", 2, "sketch"), ("selling", 1, "example"), \
    ("selling", None, "table_wide")
REFUSALS = {
    "non_png_bytes": (SK2, _png(b"GIF89a not a png at all, padded" * 4)),
    "malformed_json": (SK2, _raw(lambda t: t[:-1])),
    "nan_in_json": (SK2, _raw(lambda t: t.replace('"bars_shown": 8', '"bars_shown": NaN'))),
    "vr_nan": (SK1, _raw(lambda t: t.replace('"vr": 2.31', '"vr": NaN'))),
    "wrong_kind": (SK2, _set(["kind"], "playbook")),
    "schema_2": (SK2, _set(["schema"], 2)),
    "schema_bool": (SK2, _set(["schema"], True)),
    "file_not_stem": (SK2, _set(["file"], nm(B1, "selling", 1, "sketch"))),
    "bytes_off": (SK2, lambda b, p: ({**b, "bytes": b["bytes"] + 1}, p, None)),
    "ihdr_mismatch": (SK2, _set(["width"], 1000)),
    "image_row": (SK2, _set(["image"], "row")),
    "image_table_phone": (TBL, _set(["image"], "table_phone")),
    "unknown_side": (SK2, _set(["side"], "neutral")),
    "bad_chapter_id": (SK2, _set(["chapter_id"], "Bad-ID")),
    "honesty_missing": (SK2, _drop("honesty")),
    "honesty_changed": (SK2, _set(["honesty"], "sketch = drawing")),
    "banned_word_in_sign": (SK2, _set(["row", "sign"], "Bounce top")),
    "control_char_in_rule": (SK2, _set(["row", "rule_text"], "upper\nwick")),
    "example_image_without_example": (EX1, lambda b, p: ({**b, "example": None,
                                                          "no_example_text": C.PLAYBOOK_SHEET_NO_EXAMPLE_TEXT}, p, None)),
    "no_example_text_wrong": (SK2, _set(["no_example_text"], "nothing found")),
    "vr_zero": (SK1, _set(["example", "vr"], 0)),
    "vr_bool": (SK1, _set(["example", "vr"], True)),
    "source_kind_unknown": (SK1, _set(["example", "source_kind"], "synthetic")),
    "bad_date": (SK1, _set(["example", "date"], "2026-02-30")),
    "bad_tf": (SK1, _set(["example", "tf"], "1-min")),
    "bad_ticker": (SK1, _set(["example", "ticker"], "akan")),
    "film_slug_folder_name": (SK2, _set(["film", "slug"], "2026-11-28_vpa_film")),
    "duplicate_nn_in_table": (TBL, lambda b, p: ({**b, "rows": b["rows"] + [b["rows"][0]]}, p, None)),
    "bad_rule_id": (SK2, _set(["row", "rule_id"], "S-Star!")),
    "nn_over_rows_max": (SK2, _set(["row", "nn"], C.PLAYBOOK_SHEET_ROWS_MAX + 1)),
}


@pytest.mark.parametrize("case", sorted(REFUSALS))
def test_NEGATIVE_a_refused_sidecar_is_skipped_bad_with_a_warning(root, caplog, case):
    key, fn = REFUSALS[case]
    caplog.set_level(logging.WARNING)
    put_build(sdir(root), edit={key: fn})
    lst = PS.read_sheet(VPA, root)
    assert lst["counts"]["skipped_bad"] == 1, lst["counts"]
    assert any("skipped" in r.getMessage() for r in caplog.records)
    p = PB.payload(root)                                      # never raises
    assert "cheatsheet" not in _film(p)                       # the build is no longer complete
    assert lst["files"] == frozenset()


@pytest.mark.parametrize("cap", ["PLAYBOOK_SHEET_PNG_MAX", "PLAYBOOK_SHEET_JSON_MAX"])
def test_NEGATIVE_over_the_size_caps_is_skipped_bad(monkeypatch, root, caplog, cap):
    put_build(sdir(root))
    monkeypatch.setattr(C, cap, 512)
    caplog.set_level(logging.WARNING)
    lst = PS.read_sheet(VPA, root)
    assert lst["counts"]["skipped_bad"] == 8 and lst["build_id"] is None
    assert any("skipped" in r.getMessage() for r in caplog.records)


def test_NEGATIVE_a_png_without_a_sidecar_is_skipped_bad(root, caplog):
    caplog.set_level(logging.WARNING)
    put_build(sdir(root))
    (sdir(root) / nm(B1, "buying", 9, "sketch")).write_bytes(png_bytes())
    lst = PS.read_sheet(VPA, root)
    assert lst["counts"]["skipped_bad"] == 1 and lst["build_id"] == B1
    assert any("no sidecar" in r.getMessage() for r in caplog.records)


# ── symlinks ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_a_symlinked_cheatsheet_folder_lists_nothing(tmp_path, root, wired):
    real = tmp_path / "elsewhere"
    put_build(real)
    os.symlink(real, sdir(root))
    assert PS.read_sheet(VPA, root)["files"] == frozenset()
    assert "cheatsheet" not in _film(PB.payload(root))
    assert wired.get(_src(nm(B1, "selling", 1, "sketch")), headers=OWN).status_code == 404


@pytest.mark.parametrize("which", ["png", "json"])
def test_NEGATIVE_a_symlinked_png_or_json_is_refused_and_404(tmp_path, root, wired, which):
    put_build(sdir(root))
    name = nm(B1, "selling", 2, "sketch")
    target = sdir(root) / (name if which == "png" else name[:-4] + ".json")
    outside = tmp_path / ("outside" + target.suffix)
    outside.write_bytes(target.read_bytes())
    target.unlink()
    os.symlink(outside, target)
    lst = PS.read_sheet(VPA, root)
    assert lst["counts"]["skipped_bad"] == 1 and name not in lst["files"]
    assert "cheatsheet" not in _film(PB.payload(root))
    assert wired.get(_src(name), headers=OWN).status_code == 404


def test_NEGATIVE_resolve_refuses_a_listed_name_that_became_a_symlink_outside(tmp_path, monkeypatch, root):
    put_build(sdir(root))
    name = nm(B1, "selling", 1, "sketch")
    assert PS.resolve_sheet(VPA, name, root) is not None
    listing = PS.read_sheet(VPA, root)
    outside = tmp_path / "outside.png"
    outside.write_bytes(png_bytes())
    (sdir(root) / name).unlink()
    os.symlink(outside, sdir(root) / name)
    monkeypatch.setattr(PS, "read_sheet", lambda *a, **k: listing)       # a stale listing still naming it
    assert PS.resolve_sheet(VPA, name, root) is None


@pytest.mark.parametrize("film,name", [("../x", _SK), (VPA, "../x.png"), (VPA + "\n", _SK), (VPA, _SK + "\n"),
                                       ("nope_film", _SK), (None, _SK), (VPA, None)])
def test_NEGATIVE_resolve_sheet_refuses_bad_inputs(root, film, name):
    put_build(sdir(root))
    assert PS.resolve_sheet(film, name, root) is None


def test_read_sheet_cache_returns_the_same_listing_until_the_folder_moves(root):
    put_build(sdir(root))
    a = PS.read_sheet(VPA, root)
    assert PS.read_sheet(VPA, root) is a
    put_build(sdir(root), B2)
    assert PS.read_sheet(VPA, root)["build_id"] == B2


# ── source pins ───────────────────────────────────────────────────────────────────────────────────────────────
C3_BLOCK = '''        try:                                                 # 📑 cheat sheet (2026-11-29, C3): never fatal
            from . import playbook_sheet as PS
            sheet = PS.sheet_payload(slug, film["chapters"], r)
        except Exception:
            log.warning("playbook %s: cheat sheet skipped", slug, exc_info=True)
            sheet = None
        if sheet is not None:
            film["cheatsheet"] = sheet
'''


def test_source_pins_one_route_one_png_file_response():
    src = (PKG / "playbook_sheet_api.py").read_text(encoding="utf-8")
    routes = re.findall(ROUTE_RE, src)
    assert len(routes) == 1 and "C.PLAYBOOK_SHEET_PATH" in routes[0][0]
    assert "email: str = Depends(require_primary_admin)" in routes[0][1]
    assert re.search(r"^from ollama_chat\.api import require_primary_admin$", src, re.M)
    fr = [ln for ln in src.splitlines() if "return FileResponse(" in ln]
    assert len(fr) == 1 and 'media_type="image/png"' in fr[0] and "headers=C.PLAYBOOK_SHEET_HEADERS" in fr[0]


def test_source_pins_api_keeps_four_own_routes_and_includes_both_routers():
    src = (PKG / "api.py").read_text(encoding="utf-8")
    assert len(re.findall(ROUTE_RE, src)) == 4
    for line in ("from .playbook_api import router as playbook_router", "router.include_router(playbook_router)",
                 "from .playbook_sheet_api import router as sheet_router", "router.include_router(sheet_router)"):
        assert src.count(line) == 1, line
    assert src.count("Depends(require_primary_admin)") == 4


def test_source_pins_playbook_py_carries_the_C3_guard_exactly_once():
    src = (PKG / "playbook.py").read_text(encoding="utf-8")
    assert src.count(C3_BLOCK) == 1
    assert src.count("film = _film_payload(slug, lst)\n" + C3_BLOCK) == 1
    assert "import logging\n" in src and "log = logging.getLogger(__name__)" in src
    assert src.count("playbook_sheet") == 1                     # the local import only (PS imports playbook)


def test_NEGATIVE_fullmatch_only_no_admin_email_no_b_word_in_the_new_modules():
    from ollama_chat.api import PRIMARY_ADMIN_EMAIL
    for n in ("playbook_sheet.py", "playbook_sheet_api.py"):
        src = (PKG / n).read_text(encoding="utf-8")
        assert ".match(" not in src and "re.search(" not in src, n
        assert PRIMARY_ADMIN_EMAIL not in src and "ajaykandakatla" not in src, n
        assert not re.search(r"bounc", src, re.I), n
    ps = (PKG / "playbook_sheet.py").read_text(encoding="utf-8")
    assert "os.O_NOFOLLOW" in ps and "ST._read_sidecar(" not in ps and "nb != st.st_size" in ps
    assert "except (OSError, ValueError, UnicodeDecodeError, *C.CARD_ERRORS)" in ps


# ── guarded host paths ────────────────────────────────────────────────────────────────────────────────────────
V_PARTS = ("research", "2026-11-28_vpa_film")


def test_the_sheet_publisher_constants_equal_ours():
    k = _consts(_host(*V_PARTS, "engine", "publish_sheet.py"))
    assert k["KIND"] == C.PLAYBOOK_SHEET_KIND and k["SCHEMA"] == C.PLAYBOOK_SHEET_SCHEMA
    assert k["SHEET_SUB"] == C.PLAYBOOK_SHEET_SUB and k["HONESTY"] == C.PLAYBOOK_SHEET_HONESTY
    assert k["NAME_FMT"] == C.PLAYBOOK_SHEET_NAME_FMT and k["TABLE_NAME_FMT"] == C.PLAYBOOK_SHEET_TABLE_NAME_FMT
    assert k["FILE_RE"] == C.PLAYBOOK_SHEET_FILE_RE.pattern and k["BUILD_RE"] == C.PLAYBOOK_SHEET_BUILD_RE.pattern
    assert k["PNG_MAX"] == C.PLAYBOOK_SHEET_PNG_MAX and k["JSON_MAX"] == C.PLAYBOOK_SHEET_JSON_MAX
    assert k["PNG_MAGIC"] == PS.PNG_MAGIC


def test_the_research_build_constants_equal_ours():
    k = _consts(_host(*V_PARTS, "cheatsheet", "build_cheatsheet.py"))
    assert k["KIND"] == C.PLAYBOOK_SHEET_KIND and k["SCHEMA"] == C.PLAYBOOK_SHEET_SCHEMA
    assert k["HONESTY"] == C.PLAYBOOK_SHEET_HONESTY and k["NO_EXAMPLE_TEXT"] == C.PLAYBOOK_SHEET_NO_EXAMPLE_TEXT
    assert k["NAME_FMT"] == C.PLAYBOOK_SHEET_NAME_FMT and k["TABLE_NAME_FMT"] == C.PLAYBOOK_SHEET_TABLE_NAME_FMT
    assert k["FILE_RE"] == C.PLAYBOOK_SHEET_FILE_RE.pattern
    assert k["PNG_MAX"] == C.PLAYBOOK_SHEET_PNG_MAX and k["DIM_MAX"] == C.PLAYBOOK_SHEET_DIM_MAX
    assert set(k["SOURCE_RANK"]) == set(C.PLAYBOOK_SHEET_SOURCE_WORDS)
    assert k["TF"] in C.PLAYBOOK_SHEET_TFS


def test_the_legend_phrase_is_the_films_own_words():
    src = _host(*V_PARTS, "build", "vpa_draw.py").read_text(encoding="utf-8")
    phrase = C.PLAYBOOK_SHEET_LEGEND.split(" · ")[0][len("line = "):]
    assert phrase == "mean volume of the 20 prior bars" and f'"{phrase}"' in src


def test_end_to_end_the_real_sheet_publisher_feeds_the_listing(tmp_path):
    pub = _host(*V_PARTS, "engine", "publish_sheet.py")
    film = tmp_path / "2026-11-28_vpa_film"
    put_build(film / "cheatsheet" / "out", B1)
    r = tmp_path / "replays"
    (r / C.VIDEOS_SUB).mkdir(parents=True)
    vpa_film(r)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    run = subprocess.run([sys.executable, str(pub), "--film-root", str(film), "--slug", VPA,
                          "--videos-root", str(r / C.VIDEOS_SUB)], capture_output=True, text=True, env=env, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    sh = _film(PB.payload(r))["cheatsheet"]
    assert sh["build_id"] == B1 and sh["counts"]["skipped_bad"] == 0 and sh["counts"]["builds_incomplete"] == 0
    assert [len(t["rows"]) for t in sh["tables"]] == [2, 2]
    for s in _srcs(sh):
        assert PS.resolve_sheet(*_split(s), r) is not None, s


def test_NEGATIVE_end_to_end_the_folder_name_as_slug_publishes_nothing(tmp_path):
    pub = _host(*V_PARTS, "engine", "publish_sheet.py")
    film = tmp_path / "2026-11-28_vpa_film"
    put_build(film / "cheatsheet" / "out", B1)
    r = tmp_path / "replays"
    (r / C.VIDEOS_SUB).mkdir(parents=True)
    vpa_film(r)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    run = subprocess.run([sys.executable, str(pub), "--film-root", str(film), "--slug", "2026-11-28_vpa_film",
                          "--videos-root", str(r / C.VIDEOS_SUB)], capture_output=True, text=True, env=env, timeout=120)
    assert run.returncode != 0
    assert "cheatsheet" not in _film(PB.payload(r))


# ── the frontend fixture ──────────────────────────────────────────────────────────────────────────────────────
FIXTURE_PARTS = ("frontend", "src", "components", "__fixtures__", "playbook_cheatsheet_2026_11_29.json")


def test_the_frontend_fixture_keys_equal_the_served_keys(root):
    fx = json.loads(_repo(*FIXTURE_PARTS).read_text(encoding="utf-8"))
    put_build(sdir(root))
    real = _film(PB.payload(root))["cheatsheet"]
    fake = fx["ready_with_sheet"]["films"][0]["cheatsheet"]
    assert set(fake) == set(real), "sheet"
    assert set(fake["counts"]) == set(real["counts"]), "counts"
    assert set(fake["tables"][0]) == set(real["tables"][0]), "table"
    assert set(fake["tables"][0]["rows"][0]) == set(real["tables"][0]["rows"][0]), "row"
    assert set(fake["tables"][0]["rows"][0]["sketch"]) == set(real["tables"][0]["rows"][0]["sketch"]), "image"
    assert set(fake["tables"][0]["wide"]) == set(real["tables"][0]["wide"]), "wide"
    assert [c["key"] for c in fake["columns"]] == [c["key"] for c in real["columns"]]


# ── 📑 the row's story (2026-11-29). Ajay, verbatim: "Can you add some write up on the left here on what happening here
#    with Sellers and Buyers? Like a narrative?" — served per row when clean; absent → no key; junk → dropped, row kept ─
STORY = {"sellers": "Sellers step in at the highs and push price all the way back down before the bar closes.",
         "buyers": "Buyers drove it up early but could not hold the gains.",
         "read": "Volume grades it: low volume is just a pause; high volume means real selling met the rally.",
         "next": "The next bar matters — a down bar on volume confirms it; a strong up bar above the wick cancels it."}
STORY_B = {"sellers": "Panicked holders dump shares after a long fall — volume explodes.",
           "buyers": ("Big buyers soak it all up: price is pushed down hard but recovers to close near the open, "
                      "again and again."),
           "read": "Selling pressure is being absorbed at the low — the hand-off from weak holders to strong ones.",
           "next": "Look for a quiet test of the low on low volume; a new low on heavy volume cancels the read."}
FX_STORIES = {("selling", 2): STORY, ("buying", 1): STORY_B}       # == the frontend fixture's storied rows


def _rows(r):
    return {row["key"]: row for t in _film(PB.payload(r))["cheatsheet"]["tables"] for row in t["rows"]}


def test_story_constants():
    assert C.PLAYBOOK_SHEET_TEXT_MAX["story"] == 240
    assert C.PLAYBOOK_SHEET_STORY_FIELDS == ("sellers", "buyers", "read", "next")
    k = _consts(_host(*V_PARTS, "cheatsheet", "build_cheatsheet.py"))
    assert k["STORY_MAX"] == C.PLAYBOOK_SHEET_TEXT_MAX["story"]
    assert tuple(k["STORY_FIELDS"]) == C.PLAYBOOK_SHEET_STORY_FIELDS


def test_story_served_when_present_verbatim_and_in_field_order(root):
    put_build(sdir(root), stories=FX_STORIES)
    rows = _rows(root)
    assert rows["selling_02"]["story"] == STORY and list(rows["selling_02"]["story"]) == list(C.PLAYBOOK_SHEET_STORY_FIELDS)
    assert rows["buying_01"]["story"] == STORY_B
    for k in ("selling_01", "buying_02"):                     # NEGATIVE: no story in the sidecar → no key at all
        assert "story" not in rows[k]
    sh = _film(PB.payload(root))["cheatsheet"]
    assert sh["counts"] == {"images": 8, "rows": 4, "skipped_bad": 0, "stale": 0, "builds_incomplete": 0}
    json.dumps(PB.payload(root), allow_nan=False)


def test_NEGATIVE_no_story_anywhere_serves_the_rows_exactly_as_before(root, tmp_path):
    put_build(sdir(root))
    plain = _film(PB.payload(root))["cheatsheet"]
    r2 = tmp_path / "r2"
    (r2 / C.VIDEOS_SUB).mkdir(parents=True)
    two_chapters(r2)
    vpa_film(r2)
    put_build(sdir(r2), stories=FX_STORIES)
    told = _film(PB.payload(r2))["cheatsheet"]
    for a, b in zip(plain["tables"], told["tables"]):
        for ra, rb in zip(a["rows"], b["rows"]):
            assert {k: v for k, v in rb.items() if k != "story"} == ra
    assert told["counts"] == plain["counts"]


def _bad_story(value):
    def edit(body, png):
        body["row"]["story"] = value
        return body, png, None
    return edit


BAD_STORIES = {
    "not_a_dict": ["sellers", "buyers"],
    "a_string": "Sellers sold.",
    "field_missing": {k: v for k, v in STORY.items() if k != "next"},
    "extra_field": dict(STORY, mood="calm"),
    "non_string": dict(STORY, read=2.5),
    "a_null_field": dict(STORY, buyers=None),
    "a_list_field": dict(STORY, sellers=["a"]),
    "blank": dict(STORY, read="   "),
    "oversized": dict(STORY, next="x" * 241),
    "control_char": dict(STORY, sellers="a\u0000b"),
    "b_word": dict(STORY, next="a quick bounce off the low"),
}


@pytest.mark.parametrize("case", sorted(BAD_STORIES))
def test_NEGATIVE_junk_story_is_dropped_with_a_log_and_the_row_is_kept(root, caplog, case):
    caplog.set_level(logging.WARNING)
    bad = _bad_story(BAD_STORIES[case])
    put_build(sdir(root), stories=FX_STORIES,
              edit={("selling", 2, "sketch"): bad, ("buying", 1, "sketch"): bad})
    rows = _rows(root)
    for k in ("selling_02", "buying_01"):
        assert "story" not in rows[k], case
        assert rows[k]["sketch"]["src"].endswith(nm(B1, k.split("_")[0], int(k[-2:]), "sketch"))
    sh = _film(PB.payload(root))["cheatsheet"]
    assert sh["build_id"] == B1 and sh["counts"]["skipped_bad"] == 0 and sh["counts"]["rows"] == 4
    assert any("story dropped, row kept" in r.getMessage() for r in caplog.records)


def test_story_exactly_at_the_cap_is_served_one_over_is_dropped(root):
    at = dict(STORY, read="y" * 240)
    put_build(sdir(root), stories={("selling", 2): at, ("buying", 1): dict(STORY, read="y" * 241)})
    rows = _rows(root)
    assert rows["selling_02"]["story"]["read"] == "y" * 240
    assert "story" not in rows["buying_01"]


def test_NEGATIVE_a_nan_beside_the_story_still_refuses_the_sidecar_never_a_nan_served(root, caplog):
    def nan(body, png):
        raw = json.dumps(body).replace('"rule_label": "x"', '"rule_label": NaN')
        return body, png, raw
    put_build(sdir(root), stories=FX_STORIES, edit={("selling", 2, "sketch"): nan})
    assert "cheatsheet" not in _film(PB.payload(root))           # the build is incomplete: nothing half-served
    assert "NaN" not in json.dumps(PB.payload(root))


def test_the_story_never_decides_completeness(root):
    put_build(sdir(root), stories={("selling", 1): STORY})        # only the sketch row and table row carry it…
    assert _film(PB.payload(root))["cheatsheet"]["build_id"] == B1
    assert _rows(root)["selling_01"]["story"] == STORY


def test_the_frontend_fixture_story_keys_equal_the_served_story_keys(root):
    fx = json.loads(_repo(*FIXTURE_PARTS).read_text(encoding="utf-8"))
    put_build(sdir(root), stories=FX_STORIES)
    real = _rows(root)
    fake = {row["key"]: row for t in fx["ready_with_sheet"]["films"][0]["cheatsheet"]["tables"] for row in t["rows"]}
    assert set(fake) == set(real)
    for k in real:
        assert set(fake[k]) == set(real[k]), k
        if "story" in real[k]:
            assert fake[k]["story"] == real[k]["story"], k


def test_the_old_served_code_path_ignores_an_unknown_story_key():
    """The live (pre-story) accept rule read only named keys; this pins that `_image` still never refuses a sidecar for
    a key it does not know (a published build stays servable by an older backend and vice versa)."""
    src = (PKG / "playbook_sheet.py").read_text(encoding="utf-8")
    assert "set(body)" not in src and "set(raw) !=" in src          # the only exact-keys check is the story's own
