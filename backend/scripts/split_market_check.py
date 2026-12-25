"""An INDEPENDENT recount of one market-wide splits read. Standard library only; it imports nothing of this app, so a
fault in the reader cannot hide here. No request, no write.

Re-reads `<dir>/raw/page_N.json`, recomputes every hash, count, date bound, order, repeat and page link, rebuilds the row
list, and compares it with `<dir>/split_market_read.json` row for row. What was asked, when, and by which reader is taken
from the read's own log `<dir>/raw/read.json` and from the values typed here, never from the finished file alone. A page
must say "OK", give no error or message, and any count it gives must be its number of rows; a next link must be the one
address with one cursor.

`--compare <json>` holds the splits stored day by day, {"days": [...], "rows": [[ticker, day, from, to]]} (made by
`split_coverage_probe.py --export-days`; a bare list of rows also works, its days are then the days it names). Only those
days are compared, in one spelling (a class share with a dash). A difference is reported, it does not fail the check.

  python3 scripts/split_market_check.py <dir> [--compare stored.json]
Exit: 0 every check passed, 1 not.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

HOST, PATH = "api.massive.com", "/v3/reference/splits"
FIRST, LAST, CAP, LIMIT = "2025-12-16", "2026-12-24", 5, 1000
SCHEMA, READER, VERSION = "split_market_read/1", "sepa.split_market_read", 2
HEAD = ("schema", "reader", "reader_version", "query", "started_at", "finished_at")      # the same in the log and the file


def good_day(x):
    try:
        return isinstance(x, str) and datetime.datetime.strptime(x, "%Y-%m-%d").strftime("%Y-%m-%d") == x
    except ValueError:
        return False


def good_number(x):
    try:
        return type(x) in (int, float) and math.isfinite(x) and x > 0
    except OverflowError:
        return False


def good_ticker(x):
    """Letters and digits, in parts split by one dot, dash or slash."""
    return isinstance(x, str) and x.isascii() and all(part.isalnum() for part in re.split("[-./]", x))


def moment(x):
    """A time with a zone, or None."""
    try:
        t = datetime.datetime.fromisoformat(x)
    except (TypeError, ValueError):
        return None
    return t if t.utcoffset() is not None else None


def cursor_of(url):
    """The cursor of a link that is the one address with exactly one cursor and nothing else; None for any other link."""
    if not isinstance(url, str) or re.search(r"[^!-~]|[\\#;]|%(?![0-9A-Fa-f]{2})", url) or not url.startswith("https://"):
        return None
    try:
        u = urlsplit(url)
    except ValueError:
        return None
    name, _, value = u.query.partition("=")
    if (u.netloc, u.path, name) != (HOST, PATH, "cursor") or "&" in value or not value:
        return None
    value = unquote(value)
    return None if re.search("[^!-~]", value) else value


def read_json(path):
    """The file's JSON. An object that gives one name twice is an error, not its last value."""
    def pairs(items):
        if len({k for k, _ in items}) < len(items):
            raise ValueError("a name is given twice")
        return dict(items)
    return json.loads(path.read_bytes(), object_pairs_hook=pairs)


def head_problems(log, art, n_pages):
    """What was asked, when and by whom: the log, the finished file and the values typed above must agree."""
    bad = []
    if log["stopped"] is not None:
        bad.append("the log says the read stopped")
    if type(log["requests"]) is not int or log["requests"] != n_pages:
        bad.append(f"the log counts {log['requests']} requests, there are {n_pages} pages")
    for k in HEAD:
        if json.dumps(log[k], sort_keys=True) != json.dumps(art.get(k), sort_keys=True):
            bad.append(f"the finished file's {k} is not the log's")
    if (log["schema"], log["reader"]) != (SCHEMA, READER) or type(log["reader_version"]) is not int \
            or log["reader_version"] != VERSION:
        bad.append("not written by the known reader and version")
    a, b = moment(log["started_at"]), moment(log["finished_at"])
    if a is None or b is None or a > b:
        bad.append("the log does not say when the read started and finished")
    q = log["query"]
    lo, hi = q["execution_date.gte"], q["execution_date.lte"]
    if not (good_day(lo) and good_day(hi) and FIRST <= lo <= hi <= LAST) or json.dumps(q, sort_keys=True) != json.dumps(
            {"path": PATH, "execution_date.gte": lo, "execution_date.lte": hi, "order": "asc", "sort": "execution_date",
             "limit": LIMIT}, sort_keys=True):
        bad.append(f"the query is not the approved one: {q}")
    return bad, str(lo), str(hi)


def recount(folder):
    """(problems, numbers, rows) from the files alone."""
    bad, folder = [], Path(folder)
    art_bytes = (folder / "split_market_read.json").read_bytes()
    art, log = read_json(folder / "split_market_read.json"), read_json(folder / "raw" / "read.json")
    names = sorted(p.name for p in (folder / "raw").glob("page_*.json") if not p.name.endswith(".meta.json"))
    n_pages = len(names)
    if names != sorted(f"page_{i}.json" for i in range(1, n_pages + 1)) or not 1 <= n_pages <= CAP:
        bad.append(f"page files: {names}")
    problems, lo, hi = head_problems(log, art, n_pages)
    bad += problems
    rows, pages, due, seen = [], [], None, set()
    for i in range(1, n_pages + 1):
        data = (folder / "raw" / f"page_{i}.json").read_bytes()
        meta = read_json(folder / "raw" / f"page_{i}.meta.json")
        body = read_json(folder / "raw" / f"page_{i}.json")
        sha, nxt, served = hashlib.sha256(data).hexdigest(), body.get("next_url"), len(body["results"])
        if meta["n"] != i:
            bad.append(f"page {i}: the note beside it is another page's")
        if meta["status"] != 200:
            bad.append(f"page {i}: HTTP {meta['status']}")
        if meta["sha256"] != sha:
            bad.append(f"page {i}: hash differs from the note beside it")
        if body.get("status") != "OK":
            bad.append(f"page {i}: not marked OK")
        if {"error", "errors", "message", "messages"} & {k.lower() for k in body}:
            bad.append(f"page {i}: it carries an error or a message")
        for k in body:
            if k.lower().endswith("count") and (type(body[k]) is not int or body[k] != served):
                bad.append(f"page {i}: {k} is not its {served} rows")
        if i == 1 and meta["url"] != "https://" + HOST + PATH:
            bad.append("page 1: not asked at the one address")
        if i > 1 and (due is None or cursor_of(meta["url"]) != due):
            bad.append(f"page {i}: not the page the one before it points to")
        due = None if nxt is None else cursor_of(nxt)
        if nxt is not None and due is None:
            bad.append(f"page {i}: next_url is not the one address with one cursor")
        if due in seen:
            bad.append("a page link repeats")
        if due is not None:
            seen.add(due)
        if "apikey" in data.decode("utf-8", "replace").lower() or "apikey" in meta["url"].lower():
            bad.append(f"page {i}: a key parameter is in the file")
        pages.append({"n": i, "rows": served, "sha256": sha, "had_next": nxt is not None})
        rows += [[r.get("ticker"), r.get("execution_date"), r.get("split_from"), r.get("split_to")]
                 for r in body["results"]]
    if pages and pages[-1]["had_next"]:
        bad.append("the last page points to another page")
    for i, (t, d, a, b) in enumerate(rows, 1):
        if not isinstance(t, str) or not t.strip():
            bad.append(f"row {i}: no ticker")
        elif not good_ticker(t):
            bad.append(f"row {i}: a ticker that is not one")
        if not good_day(d) or not lo <= d <= hi:
            bad.append(f"row {i}: bad date")
        if not good_number(a) or not good_number(b):
            bad.append(f"row {i}: bad ratio")
    keys = [json.dumps([str(t), d] + [float(x) if good_number(x) else x for x in (a, b)]) for t, d, a, b in rows]
    if len(set(keys)) != len(keys):
        bad.append(f"{len(keys) - len(set(keys))} repeated rows")
    days = [str(r[1]) for r in rows]
    if days != sorted(days):
        bad.append("dates are not in order")
    if not rows:
        bad.append("no row at all")
    if art.get("rows") != rows:
        diff = next((i for i, (x, y) in enumerate(zip(art.get("rows") or [], rows), 1) if x != y), "the end")
        bad.append(f"the finished file's rows differ from the raw pages', first at {diff}")
    if art.get("n_rows") != len(rows) or art.get("complete") is not True:
        bad.append("the finished file's row count or its complete mark is wrong")
    if [{k: p.get(k) for k in ("n", "rows", "sha256", "had_next")} for p in art.get("pages", [])] != pages \
            or any(p.get("status") != 200 for p in art.get("pages", [])):
        bad.append("the finished file's pages differ from the raw pages")
    rest = {k: v for k, v in art.items() if k != "content_sha256"}
    content = hashlib.sha256((json.dumps(rest, sort_keys=True, separators=(",", ":")) + "\n").encode()).hexdigest()
    if content != art.get("content_sha256"):
        bad.append("the content hash does not recompute")
    ratios = {}
    for t, d, a, b in rows:
        if good_number(a) and good_number(b):
            ratios.setdefault((t, d), set()).add(round(a / b, 9))
    numbers = {"pages": pages, "rows": len(rows), "tickers": len({str(r[0]) for r in rows}),
               "days_with_a_split": len(set(days)), "first": min(days, default=None), "last": max(days, default=None),
               "names_days_with_two_ratios": sorted(f"{t} {d}" for (t, d), v in ratios.items() if len(v) > 1),
               "content_sha256": content, "file_sha256": hashlib.sha256(art_bytes).hexdigest()}
    return bad, numbers, rows


def spell(t):
    return re.sub(r"[./]([A-Z])$", r"-\1", str(t).strip().upper())


def compare(rows, stored):
    """Only-in-A (the market read), only-in-B (the stored days), ratio mismatches, over the stored days alone."""
    held = stored if isinstance(stored, list) else stored["rows"]
    days = {r[1] for r in held} if isinstance(stored, list) else set(stored["days"])

    def by_name(rs):
        out = {}
        for t, d, a, b in rs:
            if d in days:
                out.setdefault((spell(t), d), set()).add(round(a / b, 9) if good_number(a) and good_number(b) else None)
        return out
    a, b = by_name(rows), by_name(held)
    return {"days": len(days), "in_both": len(set(a) & set(b)), "only_in_A": sorted(map(list, set(a) - set(b))),
            "only_in_B": sorted(map(list, set(b) - set(a))),
            "ratio_mismatch": sorted([list(k) for k in set(a) & set(b) if a[k] != b[k]])}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Recount one market-wide splits read from its raw pages")
    ap.add_argument("dir")
    ap.add_argument("--compare")
    a = ap.parse_args(argv)
    try:
        bad, numbers, rows = recount(a.dir)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        print(json.dumps({"ok": False, "problems": [f"the files cannot be read: {type(exc).__name__}"]}, indent=1))
        return 1
    out = {"ok": not bad, "problems": bad, **numbers}
    if a.compare:
        out["compare"] = compare(rows, json.loads(Path(a.compare).read_text()))
    print(json.dumps(out, indent=1))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
