"""📑 Playbook cheat sheet — the listing engine (spec vpa cheat sheet §3.3, WP-be, 2026-11-29). Pure disk: no Mongo, no
network, no write.

Ajay 2026-11-29 (Sun), verbatim: "Also Can you create a cheat sheet off sell off and Buying and put the images on next to
the videos here? like I wanna see the candles adn volume here in the excamples. Same for Selling off too" · then: "So on
thie table I wanna see what the Candle is like and volume is like".

The host script `eod-audits/research/2026-11-28_vpa_film/engine/publish_sheet.py` copies ONE research build's PNGs into
`videos/playbook/<film-slug>/cheatsheet/` + one sidecar `<name>.json` per PNG; every name carries its build id
(`b<build>_<side>_<nn>_<image>.png`, `b<build>_<side>_table_wide.png`) and the two table pictures are written LAST.

GUARDS: the film folder and `cheatsheet/` must be REAL directories (`os.lstat` — a symlinked `cheatsheet` lists
nothing); a sidecar is read through `os.lstat` S_ISREG + a size cap + `O_NOFOLLOW` (never `store._read_sidecar`, which
follows symlinks and has no cap); a PNG is checked by its first 24 bytes (magic + IHDR) the same way; more than
`C.PLAYBOOK_SHEET_FILES_MAX` entries → no sheet + one warning (fail closed, never a random subset).

ACCEPT RULE per `.json` (`_image`; any failure → `skipped_bad` + one log line; built inside `except C.CARD_ERRORS`): a
dict · kind · schema (int, not bool) · build_id · `file` = the stem + ".png", present, named by the NAME_FMT /
TABLE_NAME_FMT rendering of its own build / side / nn / image (C6) · `film.slug` == the folder · clean texts with no
b-word · PNG head + `bytes` == the size + width / height == the IHDR · honesty verbatim · the example block (C5).

SERVED BUILD (C6): the newest build that is COMPLETE (`_complete`: both sides' tables + every listed sketch + every
listed example); an incomplete newer build is counted (`builds_incomplete`) and never served; every image of any other
build is `stale` and not routable. Display only — no rule, gate, threshold, push or trade. UNMEASURED.

STORY (2026-11-29, Ajay: "Can you add some write up on the left here on what happening here with Sellers and Buyers? Like
a narrative?"): a row's `row.story` {sellers, buyers, read, next} is read from its SKETCH sidecar (`_story`) and served
as the row's `story` only when clean; a missing story serves the row without the key, junk is dropped with one warning
and the row is kept. The story never decides completeness (C6) and never makes a sidecar `skipped_bad`.
"""
from __future__ import annotations

import json
import logging
import os
import stat
from datetime import date as _date
from pathlib import Path
from typing import Optional

from . import constants as C
from . import playbook as PB
from . import store as ST

log = logging.getLogger(__name__)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_SHEET_CACHE: dict = {}          # (root str, slug) -> (key, listing)
_SCAN_ERRORS = (FileNotFoundError, NotADirectoryError, PermissionError)


def _sheet_dir(r: Path, slug: str) -> Path:
    return PB._playbook_dir(r) / slug / C.PLAYBOOK_SHEET_SUB


def _scan_sheet(d: Path):
    """ONE scandir → (key, names of .png/.json) · (key, None) past FILES_MAX (fail closed) · (None, None) when missing."""
    try:
        dir_mtime = os.stat(d).st_mtime_ns
        n_entries = 0
        rows = []
        with os.scandir(d) as it:
            for e in it:
                n_entries += 1
                if not (e.name.endswith(".png") or e.name.endswith(".json")):
                    continue
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                rows.append((e.name, st.st_size, st.st_mtime_ns))
    except _SCAN_ERRORS:
        return None, None
    key = (dir_mtime, tuple(sorted(rows)))
    if n_entries > C.PLAYBOOK_SHEET_FILES_MAX:
        log.warning("playbook sheet %s: %d entries > %d — no cheat sheet served (delete old b<build>_* files)",
                    d, n_entries, C.PLAYBOOK_SHEET_FILES_MAX)
        return key, None
    return key, [r[0] for r in rows]


def _refuse_constant(tok):
    raise ValueError(f"non-JSON constant {tok}")


def _read_json_nofollow(p: Path):
    st = os.lstat(p)
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("sidecar must be a regular file (no symlink)")
    if st.st_size > C.PLAYBOOK_SHEET_JSON_MAX:
        raise ValueError("sidecar too large")
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        raw = f.read(C.PLAYBOOK_SHEET_JSON_MAX + 1)
    if len(raw) > C.PLAYBOOK_SHEET_JSON_MAX:
        raise ValueError("sidecar too large")
    return json.loads(raw.decode("utf-8"), parse_constant=_refuse_constant)


def _png_head(p: Path):
    """(width, height) from the IHDR of a regular file of 1..PNG_MAX bytes; ValueError otherwise."""
    st = os.lstat(p)
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("png must be a regular file (no symlink)")
    if not (0 < st.st_size <= C.PLAYBOOK_SHEET_PNG_MAX):
        raise ValueError("png size out of bounds")
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[0:8] != PNG_MAGIC or head[12:16] != b"IHDR":
        raise ValueError("not a PNG")
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def _text(x, key: str, required: bool = True):
    s = PB._clean(x, C.PLAYBOOK_SHEET_TEXT_MAX[key], required)
    if s is not None and C.PLAYBOOK_SHEET_BANNED.search(s):
        raise ValueError("banned word")
    return s


def _int_in(x, lo: int, hi: int) -> bool:
    return PB._is_int(x) and lo <= x <= hi


def _full(rx, x) -> bool:
    return isinstance(x, str) and rx.fullmatch(x) is not None


def _example(ex) -> dict:
    if not isinstance(ex, dict):
        raise TypeError("example must be a dict")
    d = ex.get("date")
    if not _full(C.DATE_RE, d):
        raise ValueError("bad example date")
    _date.fromisoformat(d)                                   # a real calendar date (ValueError otherwise)
    if not _full(C.PLAYBOOK_SHEET_TICKER_RE, ex.get("ticker")):
        raise ValueError("bad ticker")
    tf = ex.get("tf")
    if not isinstance(tf, str) or tf not in C.PLAYBOOK_SHEET_TFS:
        raise ValueError("bad tf")
    if not _full(C.HHMM_RE, ex.get("start_et")) or not _full(C.HHMM_RE, ex.get("end_et")):
        raise ValueError("bad ET time")
    vr = ex.get("vr")
    if not PB._is_num(vr) or vr <= 0:
        raise ValueError("vr must be finite > 0")
    sk = ex.get("source_kind")
    if not isinstance(sk, str) or sk not in C.PLAYBOOK_SHEET_SOURCE_WORDS:
        raise ValueError("unknown source_kind")
    return {"id": _text(ex.get("id"), "id"), "ticker": ex["ticker"], "date": d, "tf": tf,
            "start_et": ex["start_et"], "end_et": ex["end_et"], "vr": vr, "source_kind": sk}


def _story(raw, slug: str, name: str) -> Optional[dict]:
    """The row's narrative {sellers, buyers, read, next} (2026-11-29), or None. Absent → None silently (the row serves
    without it, never an error); anything else that is not exactly the four fields as clean strings (non-blank, printable,
    <= TEXT_MAX["story"], no b-word) → None + one warning. Never raises: a bad story never costs the row."""
    if raw is None:
        return None
    try:
        if not isinstance(raw, dict):
            raise TypeError("story must be a dict")
        if set(raw) != set(C.PLAYBOOK_SHEET_STORY_FIELDS):
            raise ValueError("story fields are not exactly " + "/".join(C.PLAYBOOK_SHEET_STORY_FIELDS))
        return {f: _text(raw[f], "story") for f in C.PLAYBOOK_SHEET_STORY_FIELDS}
    except (TypeError, ValueError) as e:
        log.warning("playbook sheet %s: %s story dropped, row kept (%s)", slug, name, e)
        return None


def _table_rows(raw) -> list:
    if not isinstance(raw, list) or not (1 <= len(raw) <= C.PLAYBOOK_SHEET_ROWS_MAX):
        raise ValueError("bad rows")
    out, seen = [], set()
    for r in raw:
        if not isinstance(r, dict):
            raise TypeError("row must be a dict")
        nn = r.get("nn")
        if not _int_in(nn, 1, C.PLAYBOOK_SHEET_ROWS_MAX) or nn in seen:
            raise ValueError("bad or duplicate nn")
        seen.add(nn)
        if not _full(C.PLAYBOOK_SHEET_RULE_RE, r.get("rule_id")):
            raise ValueError("bad rule_id")
        out.append({"nn": nn, "sign": _text(r.get("sign"), "sign"), "rule_id": r["rule_id"],
                    "example_id": _text(r.get("example_id"), "id", required=False)})
    return sorted(out, key=lambda r: r["nn"])


def _image(body, name: str, slug: str, d: Path, present: set) -> dict:
    """One accepted sidecar → its image. Raises one of C.CARD_ERRORS on anything the accept rule refuses."""
    if not isinstance(body, dict):
        raise TypeError("sidecar must be a dict")
    if body.get("kind") != C.PLAYBOOK_SHEET_KIND:
        raise ValueError("not a cheat sheet sidecar")
    sch = body.get("schema")
    if not PB._is_int(sch) or sch != C.PLAYBOOK_SHEET_SCHEMA:
        raise ValueError("unknown schema")
    build_id = body.get("build_id")
    if not _full(C.PLAYBOOK_SHEET_BUILD_RE, build_id):
        raise ValueError("bad build_id")
    f = body.get("file")
    if not _full(C.PLAYBOOK_SHEET_FILE_RE, f) or f != name[: -len(".json")] + ".png" or f not in present:
        raise ValueError("file is not this sidecar's png")
    image, side = body.get("image"), body.get("side")
    if not isinstance(image, str) or image not in C.PLAYBOOK_SHEET_IMAGES:
        raise ValueError("unknown image")
    if not isinstance(side, str) or side not in C.PLAYBOOK_SHEET_SIDES:
        raise ValueError("unknown side")
    film = body["film"]
    if not isinstance(film, dict):
        raise TypeError("film must be a dict")
    if film.get("slug") != slug:
        raise ValueError("film.slug != the folder")
    row = None
    if image == "table_wide":
        want = C.PLAYBOOK_SHEET_TABLE_NAME_FMT.format(build=build_id.lower(), side=side)
    else:
        raw = body["row"]
        if not isinstance(raw, dict):
            raise TypeError("row must be a dict")
        nn = raw.get("nn")
        if not _int_in(nn, 1, C.PLAYBOOK_SHEET_ROWS_MAX):
            raise ValueError("bad nn")
        if not _full(C.PLAYBOOK_SHEET_RULE_RE, raw.get("rule_id")):
            raise ValueError("bad rule_id")
        row = {"nn": nn, "sign": _text(raw.get("sign"), "sign"), "rule_text": _text(raw.get("rule_text"), "rule_text"),
               "page": _text(raw.get("page"), "page"), "rule_id": raw["rule_id"],
               "story": _story(raw.get("story"), slug, name)}
        want = C.PLAYBOOK_SHEET_NAME_FMT.format(build=build_id.lower(), side=side, nn=nn, image=image)
    if f != want:
        raise ValueError("name is not its own build / side / nn / image")
    w, h = _png_head(d / f)
    try:
        st = os.lstat(d / f)
    except OSError as e:
        raise ValueError("png vanished") from e
    nb = body.get("bytes")
    if not PB._is_int(nb) or nb <= 0 or nb != st.st_size:
        raise ValueError("bytes != the file size")
    bw, bh = body.get("width"), body.get("height")
    if not _int_in(bw, 1, C.PLAYBOOK_SHEET_DIM_MAX) or not _int_in(bh, 1, C.PLAYBOOK_SHEET_DIM_MAX):
        raise ValueError("bad width / height")
    if (bw, bh) != (w, h):
        raise ValueError("width / height != the IHDR")
    cid = body.get("chapter_id")
    if not _full(C.PLAYBOOK_CHAPTER_ID_RE, cid):
        raise ValueError("bad chapter_id")
    heading = _text(body.get("table_heading"), "table_heading")
    if body.get("honesty") != C.PLAYBOOK_SHEET_HONESTY:
        raise ValueError("honesty line missing or changed")
    out = {"file": f, "image": image, "build_id": build_id, "side": side, "chapter_id": cid, "heading": heading,
           "row": row, "sketch_caption": None, "example": None, "no_example_text": None, "rows": None,
           "width": w, "height": h}
    if image == "table_wide":
        out["rows"] = _table_rows(body.get("rows"))
        return out
    sk = body["sketch"]
    if not isinstance(sk, dict):
        raise TypeError("sketch must be a dict")
    out["sketch_caption"] = _text(sk.get("caption"), "caption")
    ex = body.get("example")
    if ex is None:
        if image == "example":
            raise ValueError("an example picture needs its example")
        if body.get("no_example_text") != C.PLAYBOOK_SHEET_NO_EXAMPLE_TEXT:
            raise ValueError("no_example_text missing or changed")
        out["no_example_text"] = C.PLAYBOOK_SHEET_NO_EXAMPLE_TEXT
    else:
        out["example"] = _example(ex)
    return out


# ── the newest COMPLETE build (C6) ───────────────────────────────────────────────────────────────────────────────
def _ex_id(img) -> Optional[str]:
    return img["example"]["id"] if img["example"] is not None else None


def _index(images: list) -> dict:
    return {(i["side"], i["image"], i["row"]["nn"] if i["row"] else None): i for i in images}


def _complete(images: list) -> bool:
    """True iff for EVERY side: a table_wide image and, for each of its rows, a sketch of the same (side, nn) with the
    same sign + rule_id whose example id == the row's example_id, and (example_id set) the example image with that id."""
    ix = _index(images)
    for side in C.PLAYBOOK_SHEET_SIDES:
        table = ix.get((side, "table_wide", None))
        if table is None:
            return False
        for r in table["rows"]:
            sk = ix.get((side, "sketch", r["nn"]))
            if sk is None or sk["row"]["sign"] != r["sign"] or sk["row"]["rule_id"] != r["rule_id"]:
                return False
            if _ex_id(sk) != r["example_id"]:
                return False
            if r["example_id"] is not None:
                ex = ix.get((side, "example", r["nn"]))
                if ex is None or _ex_id(ex) != r["example_id"]:
                    return False
    return True


def _empty_counts() -> dict:
    return {"images": 0, "rows": 0, "skipped_bad": 0, "stale": 0, "builds_incomplete": 0}


def _empty_sheet(slug) -> dict:
    return {"slug": slug, "build_id": None, "tables": {}, "files": frozenset(), "counts": _empty_counts()}


def _parse_sheet(d: Path, slug: str, names) -> dict:
    out = _empty_sheet(slug)
    if names is None:
        return out
    counts = out["counts"]
    present = {n for n in names if n.endswith(".png")}
    by_build: dict = {}
    for name in sorted(n for n in names if n.endswith(".json")):
        try:
            body = _read_json_nofollow(d / name)
            img = _image(body, name, slug, d, present)
        except (OSError, ValueError, UnicodeDecodeError, *C.CARD_ERRORS) as e:
            counts["skipped_bad"] += 1
            log.warning("playbook sheet %s: skipped %s (%s)", slug, name, e)
            continue
        by_build.setdefault(img["build_id"], []).append(img)
    stems = {n[: -len(".json")] for n in names if n.endswith(".json")}
    for n in sorted(present):
        if n[: -len(".png")] not in stems:
            counts["skipped_bad"] += 1
            log.warning("playbook sheet %s: skipped %s (no sidecar)", slug, n)
    done = [b for b in by_build if _complete(by_build[b])]
    served = max(done) if done else None
    newer = sorted(b for b in by_build if b not in done and (served is None or b > served))
    if newer:
        counts["builds_incomplete"] = len(newer)
        log.warning("playbook sheet %s: incomplete build(s) %s not served", slug, ", ".join(newer))
    counts["stale"] = sum(len(v) for b, v in by_build.items() if b != served)
    if served is None:
        return out
    ix = _index(by_build[served])
    named = set()
    tables = {}
    for side in C.PLAYBOOK_SHEET_SIDES:
        t = ix[(side, "table_wide", None)]
        named.add(t["file"])
        rows = []
        for r in t["rows"]:
            sk = ix[(side, "sketch", r["nn"])]
            ex = ix.get((side, "example", r["nn"])) if r["example_id"] is not None else None
            named.add(sk["file"])
            if ex is not None:
                named.add(ex["file"])
            rows.append({**sk["row"], "sketch": {"file": sk["file"], "width": sk["width"], "height": sk["height"]},
                         "sketch_caption": sk["sketch_caption"],
                         "example": ex["example"] if ex is not None else None,
                         "example_img": ({"file": ex["file"], "width": ex["width"], "height": ex["height"]}
                                         if ex is not None else None),
                         "no_example_text": sk["no_example_text"] if ex is None else None})
        tables[side] = {"side": side, "chapter_id": t["chapter_id"], "heading": t["heading"],
                        "wide": {"file": t["file"], "width": t["width"], "height": t["height"]}, "rows": rows}
    counts["stale"] += sum(1 for i in by_build[served] if i["file"] not in named)
    counts["images"] = len(named)
    counts["rows"] = sum(len(t["rows"]) for t in tables.values())
    out.update(build_id=served, tables=tables, files=frozenset(named))
    return out


def read_sheet(slug: str, root=None) -> dict:
    if not PB.is_slug(slug):
        return _empty_sheet(slug)
    r = ST.root_dir(root)
    ck = (str(r), slug)
    d = _sheet_dir(r, slug)
    if not PB._real_dir(d.parent) or not PB._real_dir(d):
        with ST._LOCK:
            _SHEET_CACHE.pop(ck, None)
        return _empty_sheet(slug)
    key, names = _scan_sheet(d)
    with ST._LOCK:
        if key is None:
            _SHEET_CACHE.pop(ck, None)
            return _empty_sheet(slug)
        hit = _SHEET_CACHE.get(ck)
        if hit is not None and hit[0] == key:
            return hit[1]
    listing = _parse_sheet(d, slug, names)
    with ST._LOCK:
        _SHEET_CACHE[ck] = (key, listing)
    return listing


# ── the served words ──────────────────────────────────────────────────────────────────────────────────────────────
def _img(slug: str, name: str, w: int, h: int, alt: str) -> dict:
    return {"src": C.PLAYBOOK_SHEET_PATH.format(film=slug, name=name), "width": w, "height": h, "alt": alt}


def _example_text(ex: dict) -> str:
    return C.PLAYBOOK_SHEET_EXAMPLE_WORDS.format(
        ticker=ex["ticker"], wd=_date.fromisoformat(ex["date"]).strftime("%a"), date=ex["date"], tf=ex["tf"],
        start=ex["start_et"], end=ex["end_et"], vr=f"{ex['vr']:.1f}", source=C.PLAYBOOK_SHEET_SOURCE_WORDS[ex["source_kind"]])


def sheet_payload(slug: str, chapters, root=None) -> Optional[dict]:
    """The film's `cheatsheet` block, or None when no complete build is served (the caller then adds no key)."""
    lst = read_sheet(slug, root)
    if not lst["tables"]:
        return None
    alt = C.PLAYBOOK_SHEET_ALT_WORDS
    tables = []
    for side in C.PLAYBOOK_SHEET_SIDES:
        t = lst["tables"][side]
        ck = next((c["key"] for c in chapters or [] if c.get("id") == t["chapter_id"]), None)
        rows = []
        for r in t["rows"]:
            ex, exi = r["example"], r["example_img"]
            text = _example_text(ex) if ex is not None else None
            rows.append({"key": f"{side}_{r['nn']:02d}", "nn": r["nn"], "sign": r["sign"], "rule": r["rule_text"],
                         "page": r["page"], "rule_id": r["rule_id"],
                         "sketch": _img(slug, r["sketch"]["file"], r["sketch"]["width"], r["sketch"]["height"],
                                        alt["sketch"].format(sign=r["sign"])),
                         "sketch_caption": r["sketch_caption"],
                         "example": (_img(slug, exi["file"], exi["width"], exi["height"],
                                          alt["example"].format(sign=r["sign"], text=text)) if exi is not None else None),
                         "example_text": text,
                         "no_example_text": r["no_example_text"]})
            if r.get("story") is not None:                   # served from the row's sketch sidecar; absent → no key
                rows[-1]["story"] = dict(r["story"])
        w = t["wide"]
        tables.append({"key": side, "side": side, "heading": t["heading"], "chapter_id": t["chapter_id"],
                       "chapter_key": ck,
                       "wide": _img(slug, w["file"], w["width"], w["height"], alt["table"].format(heading=t["heading"])),
                       "rows": rows})
    return {"title": C.PLAYBOOK_SHEET_TITLE, "note": C.PLAYBOOK_SHEET_NOTE, "legend": C.PLAYBOOK_SHEET_LEGEND,
            "honesty": C.PLAYBOOK_SHEET_HONESTY, "build_id": lst["build_id"],
            "columns": [{"key": k, "label": lab} for k, lab in C.PLAYBOOK_SHEET_COLUMNS],
            "whole_text": C.PLAYBOOK_SHEET_WHOLE_WORDS, "tables": tables, "counts": dict(lst["counts"])}


def resolve_sheet(film: str, name: str, root=None) -> Optional[Path]:
    """The served picture's path, or None (→ 404). A slug + a name of the SERVED build only; the realpath must sit under
    the REAL videos root + `playbook/<film>/cheatsheet/` and the path itself must be a regular file (no symlink)."""
    if not PB.is_slug(film) or not _full(C.PLAYBOOK_SHEET_FILE_RE, name):
        return None
    r = ST.root_dir(root)
    if film not in PB.film_slugs(r):
        return None
    if name not in read_sheet(film, r)["files"]:
        return None
    p = _sheet_dir(r, film) / name
    base = os.path.join(os.path.realpath(r / C.VIDEOS_SUB), C.PLAYBOOK_SUB, film, C.PLAYBOOK_SHEET_SUB) + os.sep
    real = os.path.realpath(p)
    if not real.startswith(base) or not os.path.isfile(real):
        return None
    try:
        if not stat.S_ISREG(os.lstat(p).st_mode):
            return None
    except OSError:
        return None
    return p
