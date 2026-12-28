"""🔭 Analyst targets — the stored news claims that name a ticker (spec analyst-targets rev 4 §3.10; reworked by the follow-up
spec 2026-12-27 §3.5).

Ajay 2026-12-27: "for our list please scan ... for ANY FUD BUT MAKE SURE they have bonde sales check mark". Then Dot, for
him: "Do not label actual cash burn, debt, litigation, dilution, or target cuts as FUD-only; separate negative sentiment from
substantiated business risk, and show verification/source/time."

Display only: no gate, rank, alert or order reads this. It filters and sorts nothing.

It looks a ticker up in the reports already stored by `chart_maps/news_fud.py`; it writes none and checks no news. Those
reports test market-wide claims, and a claim can lift a name as well as hit it, so `direction` is printed as stored. A
name in no report is not proof of no negative news, and a failed read is never shown as "not named".

What a claim is worth is the REPORT's own verdict, never this app's (§7 #18): `standing` comes from `verdict` alone. The
stored label is printed and never upgrades it. A claim the report confirmed is an event, not sentiment.

FOR THE REPORTS' READERS ONLY. The caller must check `_news_fud_reader(email)` (`chart_maps/api.py`) BEFORE it calls
`read_reports` or `read_links`, and must never put the result in a build that other users share: `attach` returns new rows
for that.

Source order: the newest report that names the ticker (`news_fud.order_key`), then a count of the older ones.
Two plain finds through the handle the caller passes, and a third for the source links of the claims on the page. The links
are plain URLs inside a claim's text; that text is read for them and never served. No index, no write, no clock.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Iterable, List, Optional

from chart_maps.news_fud import COLLECTION, et_label, order_key

log = logging.getLogger("analyst_targets.fud")

CLAIMS_SHOWN = 3
LINKS_SHOWN = 3                                       # HIS CALL (provisional) — follow-up §7 #24
# The limits below are UTF-8 BYTES as sent (`_bytes`), never characters: with them `BLOCK_MAX` bounds one row's block.
LINK_URL_MAX = 240                                    # a longer URL is counted, not shown
TITLE_MAX = 160
MECHANISM_MAX = 160                                   # HIS CALL (provisional) — follow-up §7 #23
DIRECTION_MAX = LABEL_MAX = VERDICT_MAX = 60          # the report store's own limit for a label or a verdict, which counts characters
HEAD_PROJ = {"run_id": 1, "date": 1, "written_at_epoch": 1}
NAMED_PROJ = dict(HEAD_PROJ, **{"claims.id": 1, "claims.order": 1, "claims.title": 1, "claims.label": 1, "claims.verdict": 1,
                                "claims.exposed": 1})
LINKS_PROJ = {"run_id": 1, "claims.id": 1, "claims.md": 1}

HEAD_TEXT = ("Stored news reports test market-wide claims. A name is listed when a claim could move it, up or down. This is not a "
             "news check of that company. Each report's sources are inside the report.")
EMPTY_TEXT = "No news report is stored."
UNREAD_TEXT = "stored news reports could not be read"
NOT_NAMED_TEXT = "no stored news report names it. That is not proof of no bad news"
LINKS_TEXT = "Links in the report for this claim; the report did not open every one."
NO_LINKS_TEXT = "no link stored"
LINKS_UNREAD_TEXT = "source links could not be read"

CONFIRMED = "confirmed"
STANDINGS = {                                         # the report's stored verdict -> (standing, words)
    "CONFIRMED": (CONFIRMED, "confirmed by the report"),
    "REAL_EVENT_OVERSTATED": ("overstated", "real event, overstated"),
    "UNVERIFIED": ("unverified", "the report could not verify it"),
}
NO_VERDICT = ("no_verdict", "the report gives no verdict")

_URL = re.compile(r"""https?://[^\s)\]>"'<|`]+""")
_URL_TAIL = ".,;:*_"


def _str(v: Any) -> Optional[str]:
    return v if isinstance(v, str) and v.strip() else None


def _reports(rows) -> list:
    """The readable reports, newest first."""
    return sorted((r for r in rows if isinstance(r, dict) and isinstance(r.get("run_id"), str)), key=order_key, reverse=True)


def read_reports(db, symbols) -> dict:
    """{"state": "ok|unread", "reports": [...], "named": [...]}, both newest first. Two finds; never raises, so the tab
    still loads when this store is down."""
    syms = sorted({s for s in symbols if isinstance(s, str) and s})
    try:
        coll = db[COLLECTION]
        reports = _reports(coll.find({}, dict(HEAD_PROJ)))
        named = _reports(coll.find({"claims.exposed.symbol": {"$in": syms}}, dict(NAMED_PROJ)))
    except Exception as exc:                           # noqa: BLE001
        log.warning("analyst targets: fud reports read failed: %s", type(exc).__name__)
        return {"state": "unread", "reports": [], "named": []}
    return {"state": "ok", "reports": reports, "named": named}


def _readable(read) -> bool:
    return isinstance(read, dict) and read.get("state") == "ok"


def head(read) -> dict:
    """The payload's `fud`."""
    if not _readable(read):
        return {"state": "unread", "reports": None, "newest_run_id": None, "newest_date": None, "text": UNREAD_TEXT}
    reports = read["reports"]
    if not reports:
        return {"state": "empty", "reports": 0, "newest_run_id": None, "newest_date": None,
                "text": f"{EMPTY_TEXT} {HEAD_TEXT}"}
    return {"state": "ok", "reports": len(reports), "newest_run_id": reports[0]["run_id"],
            "newest_date": _str(reports[0].get("date")), "text": HEAD_TEXT}


def _bytes(text: str) -> int:
    """The bytes a text takes in the JSON answer, its two quotes aside: UTF-8, escapes included."""
    return len(json.dumps(text, ensure_ascii=False).encode("utf-8")) - 2


def _cut(text: Optional[str], limit: int) -> Optional[str]:
    """The text when it fits in `limit` bytes, else its start plus "…", together inside the limit. No letter is split."""
    if text is None or _bytes(text) <= limit:
        return text
    left, end = limit - _bytes("…"), 0
    for ch in text:
        left -= _bytes(ch)
        if left < 0:
            break
        end += 1
    return text[:end].rstrip() + "…"


def _standing(verdict: Any) -> tuple:
    word = _str(verdict)
    if word is None:
        return NO_VERDICT
    return STANDINGS.get(word.strip(), ("other", _cut(word.strip(), VERDICT_MAX)))


def _label_text(label: Any) -> str:
    """The report's own label as stored, in small letters: "label: mostly real"."""
    word = _str(label)
    words = word.strip().replace("_", " ").lower().split() if word else []
    return "label: %s" % _cut(" ".join("FUD" if w == "fud" else w for w in words), LABEL_MAX) if words else "label: none given"


def _claims_naming(report: dict, symbol: str) -> List[dict]:
    """The report's claims whose `exposed[].symbol` is exactly this ticker, as served plus the claim's `id` for its links:
    confirmed `hit` claims first, so the cap on shown claims never puts a lesser one before them, then the stored order."""
    out = []
    claims = report.get("claims")
    for c in claims if isinstance(claims, list) else []:
        exposed = c.get("exposed") if isinstance(c, dict) else None
        for e in exposed if isinstance(exposed, list) else []:
            if isinstance(e, dict) and e.get("symbol") == symbol:
                standing, words = _standing(c.get("verdict"))
                out.append({"id": _str(c.get("id")), "title": _cut(_str(c.get("title")), TITLE_MAX),
                            "direction": _cut(_str(e.get("direction")), DIRECTION_MAX),
                            "mechanism": _cut(_str(e.get("mechanism")), MECHANISM_MAX), "label_text": _label_text(c.get("label")),
                            "verdict_text": words, "standing": standing})
                break
    return sorted(out, key=lambda c: not (c["standing"] == CONFIRMED and (c["direction"] or "").strip().lower().startswith("hit")))


def _hits(symbol: Any, read: dict) -> list:
    """[(report, its claims naming the ticker)], newest report first."""
    return [(r, cl) for r, cl in ((r, _claims_naming(r, symbol)) for r in read["named"]) if cl]


# ───────────────────────────────────────────── the source links
def picks(symbols: Iterable, read: Any) -> List[tuple]:
    """[(run_id, claim id)] of every claim that will be shown for these tickers: what `read_links` has to look up."""
    out: dict = {}
    for s in symbols if _readable(read) else ():
        for report, claims in _hits(s, read)[:1]:
            out.update({(report["run_id"], c["id"]): None for c in claims[:CLAIMS_SHOWN] if c["id"]})
    return list(out)


def links_of(md: Any) -> dict:
    """{"links": [{host, url}], "links_more"} of one claim's text: its distinct web addresses, in the order they stand. One
    that is too long, or that holds a bracket or an "@", is counted and not shown."""
    urls: dict = {}
    for raw in _URL.findall(md) if isinstance(md, str) else []:
        url = raw.rstrip(_URL_TAIL)
        if url.count("/") >= 2 and url.split("/")[2]:
            urls[url] = None
    shown = [u for u in urls if _bytes(u) <= LINK_URL_MAX and "(" not in u and "@" not in u][:LINKS_SHOWN]
    return {"links": [{"host": u.split("/")[2], "url": u} for u in shown], "links_more": len(urls) - len(shown)}


def read_links(db, picks_: Iterable[tuple]) -> dict:
    """{"state": "ok|unread", "by_claim": {(run_id, claim id): links_of(...)}}. One find for the whole page, none when no claim
    is shown. Never raises: the claims stay without their links."""
    want = set(picks_)
    if not want:
        return {"state": "ok", "by_claim": {}}
    out = {}
    try:
        for r in db[COLLECTION].find({"run_id": {"$in": sorted({run for run, _ in want})}}, dict(LINKS_PROJ)):
            claims = r.get("claims") if isinstance(r, dict) else None
            for c in claims if isinstance(claims, list) else []:
                if isinstance(c, dict) and (r.get("run_id"), c.get("id")) in want:
                    out[(r["run_id"], c["id"])] = links_of(c.get("md"))
    except Exception as exc:                           # noqa: BLE001
        log.warning("analyst targets: report links read failed: %s", type(exc).__name__)
        return {"state": "unread", "by_claim": {}}
    return {"state": "ok", "by_claim": out}


def _with_links(claim: dict, run_id: str, links: Any) -> dict:
    """The served claim: no id, and its links. A claim whose text was not read is never "no link stored"."""
    found = links["by_claim"].get((run_id, claim["id"])) if isinstance(links, dict) and links.get("state") == "ok" else None
    out = {k: v for k, v in claim.items() if k != "id"}
    if found is None:
        return dict(out, links=[], links_more=0, links_text=LINKS_UNREAD_TEXT)
    return dict(out, links=[dict(x) for x in found["links"]], links_more=found["links_more"],
                links_text=LINKS_TEXT if found["links"] or found["links_more"] else NO_LINKS_TEXT)


# ───────────────────────────────────────────── one row
def _block(state: str, text: str, **kw) -> dict:
    return {"state": state, "run_id": kw.get("run_id"), "date": kw.get("date"), "written": kw.get("written"),
            "claims": kw.get("claims", []), "claims_more": kw.get("claims_more", 0), "older_reports": kw.get("older_reports", 0),
            "confirmed": kw.get("confirmed", 0), "text": text}


def _block_text(day: str, first: dict, more: int, older: int) -> str:
    """The sentence. It prints one title, so `more` counts all the other claims."""
    text = f"named in the news report of {day}: \"{first['title'] or 'untitled claim'}\""
    if first["direction"]:
        text += f" ({first['direction']})"
    if more:
        text += f" · +{more} more claim{'' if more == 1 else 's'}"
    if older:
        text += f" · also in {older} older report{'' if older == 1 else 's'}"
    return text


def fud_block(symbol, read, links=None) -> dict:
    """One row's `fud`. `links` = `read_links(...)`; without it the claims say their links could not be read."""
    if not _readable(read):
        return _block("unread", UNREAD_TEXT)
    hits = _hits(symbol, read)
    if not hits:
        return _block("not_named", NOT_NAMED_TEXT)
    report, claims = hits[0]
    day, older = _str(report.get("date")), len(hits) - 1
    text = _block_text(day or report["run_id"], claims[0], len(claims) - 1, older)
    return _block("named", text, run_id=report["run_id"], date=day, written=et_label(report.get("written_at_epoch")),
                  claims=[_with_links(c, report["run_id"], links) for c in claims[:CLAIMS_SHOWN]],
                  claims_more=max(0, len(claims) - CLAIMS_SHOWN), older_reports=older,
                  confirmed=sum(1 for c in claims if c["standing"] == CONFIRMED))


def _block_max() -> int:
    """The most bytes one row's block can take, with every text at its limit."""
    def full(n: int) -> str:
        return "x" * n
    many, day = 10 ** 6, full(DIRECTION_MAX)            # a report's day and run id, held to their own format by its store
    claim = {"title": full(TITLE_MAX), "direction": full(DIRECTION_MAX), "mechanism": full(MECHANISM_MAX), "label_text": full(LABEL_MAX + 7),
             "verdict_text": full(VERDICT_MAX), "standing": full(DIRECTION_MAX), "links_more": many, "links_text": LINKS_TEXT,
             "links": [{"host": full(LINK_URL_MAX), "url": full(LINK_URL_MAX)}] * LINKS_SHOWN}
    text = _block_text(day, claim, many, many)
    return len(json.dumps(_block("named", text, run_id=day, date=day, written=day, claims=[claim] * CLAIMS_SHOWN, claims_more=many,
                                 older_reports=many, confirmed=many), ensure_ascii=False).encode("utf-8"))


BLOCK_MAX = _block_max()                              # `tab` sets this much aside for each row of the reports' own readers


def attach(rows, read, links=None) -> list:
    """NEW row dicts with `fud` added. The rows passed in are shared between users and are never touched."""
    return [dict(r, fud=fud_block(r.get("symbol"), read, links)) for r in rows]
