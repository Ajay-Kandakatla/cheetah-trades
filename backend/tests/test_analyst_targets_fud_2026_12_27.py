"""🔭 Analyst targets — the stored news claims (spec analyst-targets rev 4 §3.10, Appendix D WP-2b; reworked by the follow-up
spec 2026-12-27 §3.5, F2).

Mongo is faked, and every write, provider or self-opened-handle path raises.
"""
from __future__ import annotations

import ast
import copy
import json
import socket
from pathlib import Path

import pytest

from analyst_targets import fud as F
from chart_maps import news_fud
from mcp_rs.db import ReadDb
from sepa import prices
from tests.test_sepa_contracts import _attribution_violations

SRC = Path(F.__file__).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _nothing_leaves_the_process(monkeypatch):
    def refuse(name):
        def _r(*a, **k):
            raise AssertionError(f"forbidden call: {name}")
        return _r
    import requests
    import yfinance
    monkeypatch.setattr(socket.socket, "connect", refuse("socket.connect"))
    monkeypatch.setattr(requests.sessions.Session, "request", refuse("requests"))
    monkeypatch.setattr(yfinance, "Ticker", refuse("yfinance.Ticker"))
    monkeypatch.setattr(yfinance, "download", refuse("yfinance.download"))
    monkeypatch.setattr(news_fud, "_coll", refuse("news_fud._coll"))
    monkeypatch.setattr(news_fud, "ingest", refuse("news_fud.ingest"))
    monkeypatch.setattr(prices, "_get_mongo", refuse("prices._get_mongo"))


class OnlyFind:
    """Walks `claims.exposed.symbol` and `run_id` itself (the shared fake does not); anything but `find` raises."""

    def __init__(self, docs=(), fail_on=()):
        self.docs, self.fail_on, self.calls = list(docs), set(fail_on), []

    def find(self, q, projection):
        self.calls.append((q, projection))
        if len(self.calls) in self.fail_on:
            raise RuntimeError("mongodb://secret-host down")
        if not q:
            return [copy.deepcopy(d) for d in self.docs]
        if list(q) == ["run_id"]:
            return [copy.deepcopy(d) for d in self.docs if d["run_id"] in q["run_id"]["$in"]]
        assert list(q) == ["claims.exposed.symbol"]
        want = set(q["claims.exposed.symbol"]["$in"])
        return [copy.deepcopy(d) for d in self.docs
                if any(e["symbol"] in want for c in d["claims"] for e in c["exposed"])]

    def __getattr__(self, name):
        raise AssertionError(f"forbidden collection call: {name}")


def claim(i, *exposed, title=None, label="MOSTLY_REAL", verdict="UNVERIFIED", md="long text"):
    return {"id": f"c{i}", "order": i, "title": title or f"claim {i}", "label": label, "verdict": verdict, "md": md,
            "exposed": [{"symbol": s, "direction": d, "mechanism": f"why {s}"} for s, d in exposed]}


def report(run_id, *claims, at=1.0):
    return {"_id": run_id, "run_id": run_id, "date": run_id[:10], "written_at_epoch": at, "day": {"answer_md": "x"},
            "claims": list(claims)}


R1 = report("2026-12-03", claim(1, ("OLD", "hit"), ("ONDS", "hit")))
R2 = report("2026-12-10", claim(1, ("ONDS", "hit")))
R3 = report("2026-12-21", claim(1, ("AAA", "hit")), claim(2, ("ONDS", "lifted (weak link)"), title="Drone ban"), at=5.0)
R3B = report("2026-12-21-pm", *[claim(i, ("FIVE", "hit")) for i in range(1, 6)], claim(6, ("ONDSW", "hit"), ("low", "hit")), at=9.0)
DOCS = [R2, R3B, R1, R3]
SYMS = ["ONDS", "OLD", "FIVE", "NONE", "AAA"]


def read(docs=DOCS, syms=SYMS, **kw):
    return F.read_reports({news_fud.COLLECTION: OnlyFind(docs, **kw)}, syms)


def test_two_finds_and_the_projection():
    coll = OnlyFind(DOCS)
    got = F.read_reports({F.COLLECTION: coll}, SYMS + [None, ""])
    assert got["state"] == "ok" and [r["run_id"] for r in got["reports"]] == [
        "2026-12-21-pm", "2026-12-21", "2026-12-10", "2026-12-03"]
    (q1, p1), (q2, p2) = coll.calls
    assert q1 == {} and p1 == {"run_id": 1, "date": 1, "written_at_epoch": 1}
    assert q2 == {"claims.exposed.symbol": {"$in": sorted(SYMS)}}
    assert all(v == 1 for v in p2.values())
    assert not {"day", "claims", "claims.md"} & set(p2)
    # follow-up §3.5: the claim's verdict is the only field these two gained; the text is read by the third find alone
    assert set(p2) == {"run_id", "date", "written_at_epoch", "claims.id", "claims.order", "claims.title", "claims.label",
                       "claims.verdict", "claims.exposed"}
    assert [k for k, v in vars(F).items() if k.endswith("_PROJ") and "claims.md" in v] == ["LINKS_PROJ"]


def test_named_in_several():
    b = F.fud_block("ONDS", read())
    assert (b["state"], b["run_id"], b["date"], b["older_reports"], b["claims_more"]) == ("named", "2026-12-21", "2026-12-21", 2, 0)
    # follow-up §3.5: the verdict, the label in words and the links; no heading or line calls a claim FUD
    assert b["claims"] == [{"title": "Drone ban", "direction": "lifted (weak link)", "mechanism": "why ONDS",
                            "label_text": "label: mostly real", "verdict_text": "the report could not verify it",
                            "standing": "unverified", "links": [], "links_more": 0, "links_text": "source links could not be read"}]
    assert b["text"] == 'named in the news report of 2026-12-21: "Drone ban" (lifted (weak link)) · also in 2 older reports'


def test_named_in_the_newest_and_in_an_older_one_only():
    five = F.fud_block("FIVE", read())
    assert five["run_id"] == "2026-12-21-pm" and [c["title"] for c in five["claims"]] == ["claim 1", "claim 2", "claim 3"]
    assert five["claims_more"] == 2 and five["older_reports"] == 0
    assert five["text"] == 'named in the news report of 2026-12-21: "claim 1" (hit) · +4 more claims'      # follow-up §3.5
    old = F.fud_block("OLD", read())
    assert (old["run_id"], old["older_reports"]) == ("2026-12-03", 0)


def test_NEG_only_an_exact_symbol_matches():
    r = read(syms=SYMS + ["ONDSW", "low", "LOW", "OND"])
    assert F.fud_block("ONDS", r)["run_id"] != "2026-12-21-pm"
    for s in ("LOW", "OND", "onds", None):
        assert F.fud_block(s, r)["state"] == "not_named"


def test_NEG_unread_is_never_not_named():
    not_named = F.fud_block("NONE", read())
    assert (not_named["state"], not_named["claims"]) == ("not_named", [])
    assert not_named["text"] == "no stored news report names it. That is not proof of no bad news"      # follow-up §3.5
    class Down:
        def __getitem__(self, name):
            raise RuntimeError("no handle")
    for r in (read(fail_on={1}), read(fail_on={2}), F.read_reports(Down(), SYMS), F.read_reports(None, SYMS), None, {}):
        b, h = F.fud_block("ONDS", r), F.head(r)
        assert (b["state"], b["text"]) == ("unread", "stored news reports could not be read")      # follow-up §3.5
        assert (h["state"], h["reports"]) == ("unread", None)
        assert "secret" not in repr((r, b, h))


def test_head():
    h = F.head(read())
    assert (h["state"], h["reports"], h["newest_run_id"], h["newest_date"]) == ("ok", 4, "2026-12-21-pm", "2026-12-21")
    assert h["text"] == ("Stored news reports test market-wide claims. A name is listed when a claim could move it, up or "
                         "down. This is not a news check of that company. Each report's sources are inside the report.")     # follow-up §3.5
    e = F.head(read(docs=[]))
    assert (e["state"], e["reports"], e["newest_run_id"]) == ("empty", 0, None) and e["text"].startswith("No news report is stored.")


def test_attach_returns_new_rows():
    rows = [{"symbol": s, "math": {"ratio": 0.3}} for s in ("ONDS", "NONE")]
    before = copy.deepcopy(rows)
    out = F.attach(rows, read())
    assert rows == before and all("fud" not in r for r in rows)
    assert [r["fud"]["state"] for r in out] == ["named", "not_named"]
    assert all(a is not b for a, b in zip(rows, out))


def test_NEG_malformed_reports_do_not_raise():
    bad = {"state": "ok", "reports": [], "named": [{"run_id": "x", "claims": None}, {"run_id": "y", "claims": [None, {"exposed": 3}]},
                                                   {"run_id": "z", "claims": [{"exposed": [{"symbol": "ONDS"}, 4]}]}]}
    b = F.fud_block("ONDS", bad)
    assert b["state"] == "named" and b["run_id"] == "z" and "None" not in b["text"]


def test_NEG_no_write_and_the_exact_keys():
    coll = OnlyFind(DOCS)
    rdb = ReadDb({F.COLLECTION: coll})
    got = F.read_reports(rdb, ["ONDS"])
    out = F.attach([{"symbol": "ONDS"}], got, F.read_links(rdb, F.picks(["ONDS"], got)))
    assert len(coll.calls) == 3 and not rdb.current_log().refused      # follow-up §3.5: one more find, for the links
    fud = out[0]["fud"]
    assert set(fud) == {"state", "run_id", "date", "written", "claims", "claims_more", "older_reports", "confirmed", "text"}
    assert set(fud["claims"][0]) == {"title", "direction", "mechanism", "label_text", "verdict_text", "standing", "links",
                                     "links_more", "links_text"}


def test_source():
    tree = ast.parse(SRC)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {"_coll", "ingest", "_get_mongo", "create_index", "replace_one", "update_one", "insert_one", "MongoClient"}
    got = {(n.module, a.name) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names if n.module.startswith("chart_maps")}
    assert got == {("chart_maps.news_fud", "COLLECTION"), ("chart_maps.news_fud", "order_key"), ("chart_maps.news_fud", "et_label")}
    assert "urllib" not in SRC.replace("`urllib`", "")
    typed = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) in (int, float)}
    assert not typed & {5, 25, 100, 16, 157}
    assert "load_latest_shared" not in SRC and not _attribution_violations(SRC)
    for text in (F.HEAD_TEXT, F.EMPTY_TEXT, F.UNREAD_TEXT, F.NOT_NAMED_TEXT, F.LINKS_TEXT, F.NO_LINKS_TEXT, F.LINKS_UNREAD_TEXT):
        assert "Bonde score" not in text and "fud" not in text.lower() and not _attribution_violations(text)


# ───────────────────────────────────────────── follow-up §3.5: the report's own verdict
def served(docs, symbol="ONDS", *, coll=None):
    coll = coll or OnlyFind(docs)
    db = {F.COLLECTION: coll}
    got = F.read_reports(db, [symbol])
    return F.attach([{"symbol": symbol}], got, F.read_links(db, F.picks([symbol], got)))[0]["fud"]


def strings(v):
    if isinstance(v, dict):
        return [s for x in v.values() for s in strings(x)]
    if isinstance(v, (list, tuple)):
        return [s for x in v for s in strings(x)]
    return [v] if isinstance(v, str) else []


@pytest.mark.parametrize("verdict, standing, words", [
    ("CONFIRMED", "confirmed", "confirmed by the report"),
    ("REAL_EVENT_OVERSTATED", "overstated", "real event, overstated"),
    ("UNVERIFIED", "unverified", "the report could not verify it"),
    (None, "no_verdict", "the report gives no verdict"), ("  ", "no_verdict", "the report gives no verdict"),
    (7, "no_verdict", "the report gives no verdict"), ("PARTLY_so", "other", "PARTLY_so")])
def test_each_verdict_has_its_standing(verdict, standing, words):
    b = served([report("2026-12-21", claim(1, ("ONDS", "hit"), verdict=verdict))])
    assert (b["claims"][0]["standing"], b["claims"][0]["verdict_text"]) == (standing, words)
    assert b["confirmed"] == (1 if standing == "confirmed" else 0)


@pytest.mark.parametrize("label, words", [("REAL", "label: real"), ("MOSTLY_REAL", "label: mostly real"), ("MIXED", "label: mixed"),
                                          ("MOSTLY_FUD", "label: mostly FUD"), ("FUD", "label: FUD"), (None, "label: none given"),
                                          (" ", "label: none given"), (3, "label: none given")])
def test_NEG_the_label_is_printed_and_never_upgrades_the_standing(label, words):
    c = served([report("2026-12-21", claim(1, ("ONDS", "hit"), verdict=None, label=label))])["claims"][0]
    assert (c["label_text"], c["standing"]) == (words, "no_verdict")


def test_a_confirmed_hit_survives_the_cap_on_shown_claims():
    many = [claim(i, ("ONDS", "hit")) for i in range(1, 6)]
    r = report("2026-12-21", *many, claim(6, ("ONDS", "lifted"), verdict="CONFIRMED"),
               claim(7, ("ONDS", "hit (small)"), verdict="CONFIRMED", title="Two target cuts and a share issuance"))
    b = served([r])
    assert [c["title"] for c in b["claims"]] == ["Two target cuts and a share issuance", "claim 1", "claim 2"]
    assert (b["claims_more"], b["confirmed"]) == (4, 2)
    assert b["text"].startswith('named in the news report of 2026-12-21: "Two target cuts and a share issuance" (hit (small)) · +6 more')


def test_the_mechanism_is_cut_at_its_limit():
    def of(n):
        r = report("2026-12-21", claim(1, ("ONDS", "hit")))
        r["claims"][0]["exposed"][0]["mechanism"] = "m" * n
        return served([r])["claims"][0]["mechanism"]
    assert F.MECHANISM_MAX == 160 and of(160) == "m" * 160
    # V3 (2026-12-27): the limit counts UTF-8 bytes, and "…" takes three
    assert of(161) == "m" * 157 + "…" and len(of(284).encode()) == 160


def test_the_title_is_cut_at_its_limit_on_the_claim_and_in_the_sentence():
    def of(title):
        return served([report("2026-12-21", claim(1, ("ONDS", "hit"), title=title))])
    assert F.TITLE_MAX == 160 and of("t" * 160)["claims"][0]["title"] == "t" * 160
    for n in (161, 5_000):
        b = of("t" * n)
        assert b["claims"][0]["title"] == "t" * 157 + "…" and f'"{"t" * 157}…" (hit)' in b["text"] and "t" * 158 not in json.dumps(b)


def test_NEG_a_cut_title_never_changes_the_other_fields_or_reads_as_untitled():
    a, b = (served([report("2026-12-21", claim(1, ("ONDS", "hit"), title=t))]) for t in ("short", "t" * 5_000))
    assert {k: v for k, v in a["claims"][0].items() if k != "title"} == {k: v for k, v in b["claims"][0].items() if k != "title"}
    assert "untitled claim" not in b["text"]
    none = report("2026-12-21", claim(1, ("ONDS", "hit")))
    none["claims"][0]["title"] = None
    assert served([none])["claims"][0]["title"] is None and "untitled claim" in served([none])["text"]


@pytest.mark.parametrize("epoch, words", [(1797907320, "2026-12-21 21:42 ET"), (None, None), (float("nan"), None), (True, None), ("x", None)])
def test_the_written_time_is_eastern(epoch, words):
    assert served([report("2026-12-21", claim(1, ("ONDS", "hit")), at=epoch)])["written"] == words


# ───────────────────────────────────────────── follow-up §3.5: the source links
@pytest.mark.parametrize("md, urls, more", [
    ("| a | https://a.com/t| b |", ["https://a.com/t"], 0),
    ("see [the filing](https://www.sec.gov/x?a=1&b=2), then", ["https://www.sec.gov/x?a=1&b=2"], 0),
    ("bare http://b.org/p and `https://c.io/q`", ["http://b.org/p", "https://c.io/q"], 0),
    ("ends here https://a.com/p. **https://b.com/q**, *https://c.com/r_*", ["https://a.com/p", "https://b.com/q", "https://c.com/r"], 0),
    ("https://a.com/p https://a.com/p. (https://a.com/p)", ["https://a.com/p"], 0),
    ("https://a.com/" + "x" * 300 + " https://a.com/ok", ["https://a.com/ok"], 1),
    ("https://en.org/wiki/A_(b) https://user@host.com/x", [], 2),
    ("no address, https:// and https://. nothing", [], 0),
    ("javascript:alert(1) data:text/html;base64,xx ftp://a.com/b", [], 0),
    ("", [], 0), (None, [], 0), (7, [], 0)])
def test_the_links_of_one_claim(md, urls, more):
    got = F.links_of(md)
    assert [x["url"] for x in got["links"]] == urls and got["links_more"] == more
    assert all(x["host"] == x["url"].split("/")[2] for x in got["links"])


def test_a_url_at_the_limit_is_shown_and_one_longer_is_counted():
    at = "https://a.com/" + "x" * (F.LINK_URL_MAX - 14)
    assert len(at) == F.LINK_URL_MAX == 240
    assert F.links_of(at) == {"links": [{"host": "a.com", "url": at}], "links_more": 0}
    assert F.links_of(at + "x") == {"links": [], "links_more": 1}


def test_twelve_links_show_three_in_the_order_they_stand():
    c = served([report("2026-12-21", claim(1, ("ONDS", "hit"), md=" ".join(f"https://s{i}.com/a" for i in range(12))))])["claims"][0]
    assert [x["host"] for x in c["links"]] == ["s0.com", "s1.com", "s2.com"] and c["links_more"] == 9
    assert c["links_text"] == "Links in the report for this claim; the report did not open every one."


def test_no_link_and_only_unshown_links_read_apart():
    none = served([report("2026-12-21", claim(1, ("ONDS", "hit")))])["claims"][0]
    assert (none["links"], none["links_more"], none["links_text"]) == ([], 0, "no link stored")
    hidden = served([report("2026-12-21", claim(1, ("ONDS", "hit"), md="https://a.com/(x"))])["claims"][0]
    assert (hidden["links"], hidden["links_more"]) == ([], 1) and hidden["links_text"] != "no link stored"


def test_the_third_find_is_only_for_shown_claims_and_their_reports():
    coll = OnlyFind(DOCS)
    db = {F.COLLECTION: coll}
    got = F.read_reports(db, SYMS)
    picks = F.picks(SYMS, got)
    assert set(picks) == {("2026-12-21", "c2"), ("2026-12-21", "c1"), ("2026-12-03", "c1"), ("2026-12-21-pm", "c1"),
                          ("2026-12-21-pm", "c2"), ("2026-12-21-pm", "c3")}, "the newest report of each name, three claims at most"
    F.read_links(db, picks)
    q, proj = coll.calls[2]
    assert q == {"run_id": {"$in": ["2026-12-03", "2026-12-21", "2026-12-21-pm"]}} and proj == F.LINKS_PROJ
    F.read_links(db, F.picks(["NONE"], got))
    assert len(coll.calls) == 3, "no shown claim, no find"
    assert F.picks(SYMS, {"state": "unread"}) == [] == F.picks(SYMS, None)


def test_a_failed_third_find_keeps_the_claims():
    b = served(None, coll=OnlyFind(DOCS, fail_on={3}))
    assert b["state"] == "named" and [c["title"] for c in b["claims"]] == ["Drone ban"]
    assert (b["claims"][0]["links"], b["claims"][0]["links_text"]) == ([], "source links could not be read")
    assert "secret" not in repr(b)


def test_NEG_a_claim_without_an_id_never_says_no_link_stored():
    r = report("2026-12-21", claim(1, ("ONDS", "hit"), md="https://a.com/x"))
    r["claims"][0]["id"] = None
    assert served([r])["claims"][0]["links_text"] == "source links could not be read"


def test_NEG_no_text_of_a_claim_and_no_script_address_reaches_the_answer():
    md = "SECRETWORD [x](javascript:alert(1)) data:text/html,hi https://a.com/ok <script>https://b.com/\"onclick</script>"
    b = served([report("2026-12-21", claim(1, ("ONDS", "hit"), md=md))])
    blob = json.dumps(b)
    assert not [w for w in ("SECRETWORD", "javascript:", "data:", "script", "onclick", '"md"', '"id"') if w in blob]
    assert [x["url"] for x in b["claims"][0]["links"]] == ["https://a.com/ok", "https://b.com/"]


def test_NEG_the_word_is_served_only_when_it_is_the_stored_label():
    for label in ("REAL", "MOSTLY_REAL", "MIXED", None, "FUD", "MOSTLY_FUD"):
        for verdict in ("CONFIRMED", "REAL_EVENT_OVERSTATED", "UNVERIFIED", None):
            b = served([report("2026-12-21", claim(1, ("ONDS", "hit"), verdict=verdict, label=label))])
            hits = [s for s in strings(b) if "fud" in s.lower()]
            assert hits == ([b["claims"][0]["label_text"]] if label in ("FUD", "MOSTLY_FUD") else [])
    for r in (read(), read(docs=[]), None):
        assert not [s for s in strings((F.head(r), F.fud_block("NONE", r))) if "fud" in s.lower()]


def test_attach_shares_nothing_with_the_links_read():
    db = {F.COLLECTION: OnlyFind([report("2026-12-21", claim(1, ("ONDS", "hit"), md="https://a.com/x"))])}
    got = F.read_reports(db, ["ONDS"])
    links = F.read_links(db, F.picks(["ONDS"], got))
    before = copy.deepcopy((got, links))
    out = F.attach([{"symbol": "ONDS"}], got, links)
    out[0]["fud"]["claims"][0]["links"][0]["url"] = "changed"
    assert (got, links) == before


# ───────────────────────────────────────────── V3 (verifier, 2026-12-27): every text is held in bytes
WIDE = ["“", "—", "株", "🔭", '"', "\\", "\x01", "é"]


def big(text, *, n_claims=5, older=1):
    """A claim whose every text is `text`, with links at the limit, named by two reports."""
    md = " ".join("https://" + "h%d" % i + "x" * (F.LINK_URL_MAX - 10) for i in range(5))
    claims = [dict(claim(i, title=text, label=text, verdict=text, md=md), exposed=[{"symbol": "ONDS", "direction": text, "mechanism": text}])
              for i in range(n_claims)]
    return served([report("2026-12-2%d" % i, *claims) for i in range(older + 1)])


@pytest.mark.parametrize("ch", WIDE + ["a"])
def test_every_text_of_a_claim_is_cut_by_bytes_and_never_inside_a_letter(ch):
    c = big(ch * 5_000)["claims"][0]
    for key, limit in (("title", F.TITLE_MAX), ("direction", F.DIRECTION_MAX), ("mechanism", F.MECHANISM_MAX), ("verdict_text", F.VERDICT_MAX)):
        assert F._bytes(c[key]) <= limit and len(c[key].encode()) <= limit, key
        assert c[key].endswith("…") and set(c[key][:-1]) == {ch} and F._bytes(c[key]) > limit - 6, "as much of it as fits"
    assert F._bytes(c["label_text"]) <= F.LABEL_MAX + len("label: ")


def test_NEG_a_text_at_its_limit_is_not_cut_and_one_byte_more_is():
    for key, limit in (("direction", F.DIRECTION_MAX), ("verdict_text", F.VERDICT_MAX), ("title", F.TITLE_MAX), ("mechanism", F.MECHANISM_MAX)):
        assert big("z" * limit)["claims"][0][key] == "z" * limit
        assert big("z" * (limit + 1))["claims"][0][key] == "z" * (limit - 3) + "…"
    assert big("hit (small, indirect)")["claims"][0]["direction"] == "hit (small, indirect)", "the longest one stored today stays whole"
    assert F.DIRECTION_MAX == F.LABEL_MAX == F.VERDICT_MAX == news_fud.MAX_LABEL_CHARS


def test_a_cut_direction_or_verdict_changes_no_standing_and_no_order():
    r = report("2026-12-21", claim(1, ("ONDS", "hit")), claim(2, ("ONDS", "hit " + "w" * 90), verdict="CONFIRMED", title="long"),
               claim(3, ("ONDS", "hit"), verdict="CONFIRMED" + "x" * 90))
    b = served([r])
    assert [(c["title"], c["standing"]) for c in b["claims"]] == [("long", "confirmed"), ("claim 1", "unverified"), ("claim 3", "other")]


@pytest.mark.parametrize("ch", WIDE + ["a"])
def test_no_block_is_larger_than_the_bytes_the_page_sets_aside(ch):
    full = len(json.dumps(big(ch * 5_000), ensure_ascii=False, separators=(",", ":")).encode())
    assert full <= F.BLOCK_MAX and F.BLOCK_MAX < 10_000
    if ch == "a":
        assert full > F.BLOCK_MAX * 0.6, "the bound is not idle"


def test_a_url_is_measured_in_bytes():
    assert F.links_of("https://a.com/" + "株" * 76) == {"links": [], "links_more": 1}                 # 90 letters, 242 bytes
    assert len(F.links_of("https://a.com/" + "株" * 75)["links"]) == 1
