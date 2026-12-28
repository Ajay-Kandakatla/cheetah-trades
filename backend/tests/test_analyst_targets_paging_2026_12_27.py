"""🔭 Analyst targets — one list, one page, and the byte budget of every answer (follow-up spec 2026-12-27 §3.3, F3).

Dot, for Ajay, 2026-12-27: "paging (<500 KB raw)". The worst-case world below fills every list of every listed band with more
than a page of names, each with the longest texts a row can carry, and measures the raw bytes of the real routes. If the budget
test goes red, lower `tab.PAGE_ROWS`; never drop a field. `tab._pages` is the server's own guard: a page whose rows would not fit
holds fewer of them.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pytest

from analyst_targets import fud as FUD
from analyst_targets import overlap as O
from analyst_targets import read as R
from analyst_targets import tab as AT
from chart_maps import news_fud
from sepa import analyst_targets as T
from sepa import board_metrics
from tests.test_analyst_targets_sales_2026_12_27 import FAIL_REV, M, PASS_REV, PENDING, fund
from tests.test_analyst_targets_tab_2026_12_27 import (DAY, MAP, NOW, OTHER, OWNER, SALES, SESSION, STATES, TAB, World, _guards,  # noqa: F401
                                                       client, day_ago, env, fud_docs, get, no_copy, overlap_world, section, sessions, snap, syms,
                                                       whole)

BUDGET = AT.MAX_BYTES
LISTED = [k for k, _, listed in T.BANDS if listed]
KEYS = [k for k, _ in T.SECTIONS]
WIDE = "株"                                             # 3 bytes: the longest a letter of a name can be on file
FIRM = "Ωmega Securities & Capital Markets (EU)."      # 40 characters
TITLE = "“T” — " + "T" * (FUD.TITLE_MAX - 12)          # at the title limit, which counts bytes (V3)
RATIO = {"over_80_below": 0.15, "below_60_80": 0.30, "below_40_60": 0.50, "at_60_80": 0.70}
DATES = {"both_dates": (60, 62), "action_old": (60, 195), "copy_old": (98, 195), "split_unverified": (98, 195)}
FULL = 35                                              # more than one page of each list
WEAK_TOP = [400 * M, 250 * M, 170 * M, 130 * M, 61_000.0, 90 * M, 85 * M, 80 * M]
FILINGS = [{"form": "8-K", "filed": "2026-12-09", "items": "3.02,8.01"}] * 2 + [
    {"form": "424B7", "filed": "2026-12-%02d" % d, "items": ""} for d in range(1, 9)] + [
    {"form": "S-3ASR", "filed": "2026-11-20", "items": ""}] * 3 + [
    {"form": "6-K", "filed": "2026-11-%02d" % d, "items": "", "fts": "issuance"} for d in (17, 18)]


def test_the_test_words_have_the_sizes_the_spec_names():
    assert len(FIRM) == 40 and len(WIDE.encode()) == 3 and FULL > AT.PAGE_ROWS and len(TITLE.encode()) == FUD.TITLE_MAX
    assert AT.MAX_BYTES == 500_000 and AT.PAGE_ROWS == 25


def heavy(w: World, sym: str, band: str, key: str, *, rev=WEAK_TOP, cap_days=48, adr_days=6) -> None:
    """One name with everything a row of this list can carry."""
    price = 12.3456
    copy_days, action_days = DATES[key]
    acts = [{"date": day_ago(action_days + i), "firm": FIRM, "action": "reiterated", "from_grade": "Sector Outperform",
             "to_grade": "Sector Outperform", "prior_pt": 1234.56 + i, "new_pt": 1134.56 + i} for i in range(4)]
    split = [{"execution_date": "2022-03-24", "split_from": 25, "split_to": 1}] if key == "split_unverified" else []
    # the bars start after the copy, so the step below is a move after it; the split record was read after that move
    w.name(sym, price=price, mean=price / RATIO[band], copy_days=copy_days, acts=acts, rows=split, rating="Very Bullish", rev=rev,
           adr_pct=9.24, bars_adr=8.47, cap=564_612_345, cap_days=cap_days, adr_days=adr_days)
    bars = w.db[R.PRICE_COLL].docs[sym]["bars"]
    for b in bars[:3]:
        b["close"] = price / 1.5
    w.db[R.RATING_COLL].docs[sym]["payload"]["analyst"].update(history=[{"period": "2026-05-01", "score": 7.1}, {"period": "2026-06-01", "score": 7.5}])
    w.db[R.SPLITS_COLL].docs[sym]["sec"] = {"status": "ok", "since": "2026-09-13", "read_at": "2026-12-20T18:53:23Z", "filings": FILINGS}
    w.scan["all_results"][-1]["name"] = WIDE * 60
    w.db[SALES.RESEARCH_COLL].docs[sym]["fundamentals"] = fund(rev=FAIL_REV if rev is not FAIL_REV else PASS_REV)       # the second read disagrees
    w.db.add(board_metrics.COLL, _id=sym, fetched_at=NOW.timestamp() - DAY, debt=62_811_000.0, cash=788_873_024.0, sector="Technology",
             balance_meaningful=True, shares_yoy={"pct": 1137.8, "reason": None, "period": "Q3 2026", "prior_period": "Q3 2025",
                                                  "filed": "2026-11-12"},
             capital_returns={"ttm_operating_cash_flow": 290_755_375.0, "ttm_fcf": -1_311_596_650.0, "period_end": "2026-09-30",
                              "filing_date": "2026-11-12"})


def heavy_news(w: World, title: str = TITLE, *, direction="hit", label="MOSTLY_REAL", verdict="REAL_EVENT_OVERSTATED", mechanism="“m” — " + "m" * 300) -> None:
    """Four confirmed-length claims naming every name, in two reports, each with links at the length limit."""
    names = sorted(w.db[R.PULSE_COLL].docs)
    urls = ["https://www.sec.gov/Archives/%d-%d-" % (i, j) for i in range(4) for j in range(12)]
    md = ["\n".join("- source " + u + "x" * (FUD.LINK_URL_MAX - len(u)) for u in urls[i * 12:(i + 1) * 12]) for i in range(4)]
    for run in ("2026-12-21-pm", "2026-12-20-pm"):
        w.db.add(news_fud.COLLECTION, _id=run, run_id=run, date=run[:10], written_at_epoch=NOW.timestamp() - 6 * DAY, claims=[
            {"id": f"c{i}", "order": i, "title": title, "label": label, "verdict": verdict, "md": md[i],
             "exposed": [{"symbol": s, "direction": direction, "mechanism": mechanism} for s in names]} for i in range(4)])


def worst_world(title: str = TITLE, **news) -> World:
    w = World()
    for b, band in enumerate(LISTED):
        for s, key in enumerate(KEYS):
            for i in range(FULL):
                heavy(w, f"W{b}{s}{i:02d}X", band, key)
    for j, rev in enumerate((FAIL_REV, PENDING["rev"])):            # the other marks, in the heaviest list
        for i in range(FULL):
            heavy(w, f"V{j}{i:02d}XX", "at_60_80", "split_unverified", rev=rev)
    for i in range(FULL):
        heavy(w, f"S{i:02d}XXX", "at_60_80", "split_unverified", cap_days=100)
        w.db[SALES.RESEARCH_COLL].docs[f"S{i:02d}XXX"]["cached_at"] = NOW.timestamp() - 3600                                # newer: stale
        heavy(w, f"U{i:02d}XXX", "at_60_80", "split_unverified", cap_days=100, adr_days=17)
        w.scan["all_results"][-1]["fundamentals"] = dict(fund(rev=WEAK_TOP), q_period_series=None, q_end_series=None)       # unknown
    for i in range(FULL):                                          # nothing known at all: the price scale is in doubt too
        heavy(w, f"H{i:02d}XXX", "at_60_80", "split_unverified", cap_days=100, adr_days=17)
        w.scan["all_results"][-1]["fundamentals"] = dict(fund(rev=WEAK_TOP), q_period_series=None, q_end_series=None)
        w.db[R.PULSE_COLL].docs[f"H{i:02d}XXX"]["targets"]["current"] = 123.4567
        bars = w.db[R.PRICE_COLL].docs[f"H{i:02d}XXX"]["bars"]
        old = date.fromisoformat(day_ago(98))
        bars.insert(0, dict(bars[0], date=datetime(old.year, old.month, old.day)))
    for i in range(AT.NAMED_MAX + 1):                               # every held-out list at its own cap
        w.name(f"Q{i:02d}XX", mean=80.0, acts=[{"date": day_ago(24), "firm": FIRM}], rows=[
            {"execution_date": day_ago(10), "split_from": 25, "split_to": 1}])
        w.scan["all_results"][-1]["name"] = WIDE * 60
        w.name(f"M{i:02d}XX", at_copy=30.0, acts=[{"date": day_ago(24), "firm": FIRM}])
        w.scan["all_results"][-1]["name"] = WIDE * 60
        w.name(f"F{i:02d}XX", mean=None, error="targets: down").name(f"N{i:02d}XX", closes=[])
    heavy_news(w, title, **news)
    return w


JUNK = {k: "x" for k in ("ov_score", "ov_adr", "ov_price", "ov_cap", "ov_ratio", "ov_target")}      # six limits to name as not used


# ───────────────────────────────────────────── the budget
@pytest.fixture
def worst(env):
    w = worst_world()
    return env(w)


def test_every_answer_is_under_the_budget(worst, client):
    """Every band x rating x sales x list, both overlap lists, every page, as the owner and as anyone else, with a lookup."""
    seen: dict = {}

    def measure(who, **params):
        r = client.get(TAB, params=dict(params, symbol="U00XXX", **JUNK), headers={"X-User-Email": who})
        p = r.json()
        assert r.status_code == 200 and p["status"] == "ready" and p["lookup"]["state"] == "row"
        assert ("fud" in p) == (who == OWNER)
        seen[(who, *sorted(params.items()))] = (len(r.content), len(p["rows"]))
        assert len(r.content) < BUDGET, (params, len(r.content))
        return p
    for who in (OWNER, OTHER):
        for params in [{"band": b, "section": k, "sales": s, "rating": r} for b in LISTED for k in KEYS for s in STATES + ["all"] for r in ("all", "high")] + [
                {"view": "overlap", "section": k} for k in ("met", "unknown")]:
            pages = measure(who, **params)["page"]["pages"]
            for n in range(2, pages + 1):
                measure(who, **params, page=n)
    top = max(seen, key=seen.get)
    print("worst answer:", seen[top], top, "| not the owner:", max(v for k, v in seen.items() if k[0] == OTHER))
    assert seen[top][1] == AT.PAGE_ROWS and seen[top][0] > 300_000, "not vacuous"
    overlap = {k: v for k, v in seen.items() if ("view", "overlap") in k}
    assert {dict(k[1:])["section"] for k, v in overlap.items() if v[1] == AT.PAGE_ROWS} == {"met", "unknown"}


def test_NEG_a_five_thousand_character_title_does_not_break_the_budget(env, client):
    """The report store trims titles at its own, longer limit and an old document may hold any length: the cap is served here."""
    env(worst_world(TITLE + "T" * (5_000 - len(TITLE))))
    sizes = []
    for params in [{"band": b, "section": k, "sales": "all"} for b in LISTED for k in KEYS] + [{"view": "overlap", "section": k} for k in ("met", "unknown")]:
        for n in range(1, get(client, who=OWNER, **params)["page"]["pages"] + 1):
            r = client.get(TAB, params=dict(params, page=n, symbol="U00XXX", **JUNK), headers={"X-User-Email": OWNER})
            p = r.json()
            assert p["status"] == "ready" and len(r.content) < BUDGET, (params, n, len(r.content))
            sizes.append(len(r.content))
            for row in p["rows"] + [p["lookup"]["row"]]:
                assert {len(c["title"].encode()) for c in row["fud"]["claims"]} == {FUD.TITLE_MAX}
                assert "T" * (FUD.TITLE_MAX + 1) not in row["fud"]["text"]
    print("worst answer with 5,000-character titles:", max(sizes))
    assert max(sizes) > 300_000, "not vacuous"


def test_the_worst_world_really_is_full(worst, client):
    """What the budget is measured on: every flag, fact, filing kind and claim a row can hold, on a full page."""
    p = get(client, who=OWNER, band="at_60_80", section="split_unverified")
    assert len(p["rows"]) == AT.PAGE_ROWS
    for r in p["rows"]:
        assert [f["key"] for f in r["flags"]] == ["split_unverified", "price_step", "old_copy", "old_action", "target_cuts", "reverse_split", "rating_old"]
        assert len(r["actions"]["rows"]) == T.ACTIONS_SHOWN and r["sales"]["weak_base"] and r["sales"]["other"]
        assert [f["state"] for f in r["risk"]["facts"]] == ["on_record"] * 5 + ["not_checked"]
        filings = r["risk"]["facts"][2]["text"]
        assert all(x in filings for x in ("unregistered sale", "prospectus filing", "registration statement", "6-K report"))
        claims = r["fud"]["claims"]
        assert len(claims) == FUD.CLAIMS_SHOWN and all(len(c["links"]) == FUD.LINKS_SHOWN and len(c["mechanism"].encode()) == FUD.MECHANISM_MAX for c in claims)
        assert all(len(x["url"]) == FUD.LINK_URL_MAX for c in claims for x in c["links"])
    for k in ("quarantine", "scale_unverified", "failed", "unpriced"):
        assert len(p[k]) == AT.NAMED_MAX and p[k + "_more"] >= 1
    for b in LISTED:
        for k in KEYS:
            assert section(get(client, band=b), k)["count"] >= FULL, (b, k)
    last = get(client, view="overlap", section="unknown", page=99)["rows"][-1]
    assert last["overlap"]["missing"] == [short for _, _, short in O.LEGS] and last["math"] is None and last["flags"]


def test_the_map_at_200_worst_names_is_under_the_budget(worst, client):
    names = [s for s in worst.db[R.PULSE_COLL].docs if s[0] == "W"]
    names = [s for s in names if s[2] == "3"] + [s for s in names if s[2] != "3"]          # the longest titles first
    r = client.get(MAP, params={"symbols": ",".join(names[:AT.MAP_MAX_SYMBOLS])})
    assert r.status_code == 200 and r.json()["n"] == AT.MAP_MAX_SYMBOLS and 100_000 < len(r.content) < BUDGET, len(r.content)


# ───────────────────────────────────────────── V3 (verifier, 2026-12-27): the server's own guard
def sizes(client, who=OWNER, *, every=False, symbol="U00XXX"):
    """The bytes and the rows of every page of the heaviest lists, checked against the budget and against each other."""
    out = []
    lists = [{"band": b, "section": k, "sales": "all"} for b in LISTED for k in KEYS] if every else [
        {"band": "at_60_80", "section": "split_unverified", "sales": "all"}]
    for params in lists + [{"view": "overlap", "section": k} for k in ("met", "unknown")]:
        names, n, pages = [], 1, 1
        while n <= pages:
            r = client.get(TAB, params=dict(params, page=n, symbol=symbol, **JUNK), headers={"X-User-Email": who})
            p = r.json()
            g = p["page"]
            assert p["status"] == "ready" and len(r.content) < BUDGET, (params, n, len(r.content))
            assert (g["number"], g["size"], g["from"], g["to"]) == (n, AT.PAGE_ROWS, len(names) + 1 if g["total"] else 0, len(names) + len(p["rows"]))
            assert min(1, g["total"]) <= len(p["rows"]) <= AT.PAGE_ROWS and (n == 1 or (g["pages"], g["total"]) == (pages, total))
            pages, total = g["pages"], g["total"]
            names += syms(p)
            out.append((len(r.content), len(p["rows"])))
            n += 1
        assert len(names) == len(set(names)) == total == section(p, params["section"])["count"], "no name skipped, none twice"
    return out


W60 = "hit " + "w" * 56
CASES = {"a 60-character direction": dict(direction=W60), "a 60-character label and verdict": dict(label="L" * 60, verdict="V" * 60),
         "a 160-character title of curly quotes and dashes": dict(title="“—”’" * 40),
         "every text long, in three-byte letters": dict(title="株" * 5_000, direction="株" * 5_000, label="株" * 5_000, verdict="株" * 5_000,
                                                       mechanism="株" * 5_000),
         "every text long, in letters the answer must escape": dict(title="\x01" * 5_000, direction='"' * 5_000, label="\\" * 5_000, verdict='"' * 5_000,
                                                                   mechanism="\x01" * 5_000)}


@pytest.mark.parametrize("case", CASES)
def test_no_stored_text_of_a_claim_breaks_the_budget(env, client, case):
    env(worst_world(**CASES[case]))
    got = sizes(client)
    print(case, max(got))
    assert max(got)[0] > 300_000 and {n for _, n in got} >= {AT.PAGE_ROWS}, "full pages, and not vacuous"


def wide_world() -> World:
    """What no provider sends and no limit holds: firm, grade and company names of thousands of letters, on some of the names."""
    w = worst_world(title="株" * 5_000)
    for i, (sym, doc) in enumerate(sorted(w.db[R.PULSE_COLL].docs.items())):
        if i % 3 == 0:
            doc["actions"] = [dict(a, firm=WIDE * (400 + 40 * (i % 7)), to_grade='"' * 900) for a in doc["actions"]]
    return w


@pytest.mark.parametrize("who", [OWNER, OTHER])
@pytest.mark.parametrize("symbol", ["U00XXX", "W0000X", None])
def test_a_page_that_would_not_fit_holds_fewer_names_and_none_is_lost(env, client, who, symbol):
    env(wide_world())
    got = sizes(client, who, every=who == OWNER and symbol == "U00XXX", symbol=symbol)
    print("wide world:", who == OWNER, max(got))
    assert min(n for _, n in got) < AT.PAGE_ROWS and max(got)[0] > 300_000
    first, again = (get(client, who=who, band="at_60_80", section="split_unverified", sales="all", page=2) for _ in range(2))
    assert (first["page"], syms(first)) == (again["page"], syms(again)), "the same question gives the same page"


def test_the_page_borders():
    def cut(costs, room, extra=0):
        return AT._pages(["x" * (c - 3) for c in costs], room, extra)               # a row costs its text, two quotes and a comma
    n = AT.PAGE_ROWS
    assert cut([], 100) == [(0, 0)] and cut([10] * 3, 1_000) == [(0, 3)] and cut([10] * (n + 1), 10 ** 6) == [(0, n), (n, n + 1)]
    assert cut([10] * 7, 30) == [(0, 3), (3, 6), (6, 7)] and cut([10] * 7, 29) == [(0, 2), (2, 4), (4, 6), (6, 7)]
    assert cut([10] * 4, 40, extra=10) == [(0, 2), (2, 4)]
    assert cut([10, 500, 10, 10], 100) == [(0, 1), (1, 2), (2, 4)] and cut([10] * 3, -5) == [(0, 1), (1, 2), (2, 3)], "one row is always served"


def test_the_words_of_the_quotes_line_move_no_page_border(env, client, monkeypatch):
    env(wide_world())
    ask = dict(who=OTHER, band="at_60_80", section="split_unverified", sales="all")
    before = get(client, **ask)["page"]
    monkeypatch.setattr(AT, "_quotes_block", lambda *a: {"state": "stored_close", "read_at": None, "phase": "x" * 150, "source": None, "text": None})
    assert get(client, **ask)["page"] == before


def test_split_marked_actions_and_a_listing_notice_fit_too(env, client):
    """V1 and V2 add words to a row: four changes marked as the split and an Item 3.01 filing on every name."""
    w = worst_world()
    for sym, doc in w.db[R.PULSE_COLL].docs.items():
        if sym[0] in "WVSUH" and doc["actions"]:
            day = doc["actions"][-1]["date"]
            doc["actions"] = [dict(a, prior_pt=1234.56, new_pt=617.28) for a in doc["actions"]]
            store = w.db[R.SPLITS_COLL].docs[sym]
            store["splits"]["rows"] = [{"execution_date": day, "split_from": 1000, "split_to": 2001}]
            store["sec"]["filings"] = FILINGS + [{"form": "8-K", "filed": "2026-12-18", "items": "3.01"}]
    env(w)
    p = get(client, who=OWNER, view="overlap", section="unknown")
    assert any(r["actions"]["across_split"] == 4 and r["risk"]["facts"][5]["state"] == "on_record" for r in p["rows"])
    print("marked world:", max(sizes(client)))


# ───────────────────────────────────────────── the pages
def paged_world() -> World:
    """75 names in one list with many equal sort values, and 40 in another."""
    w = World()
    for i in range(75):
        w.name(f"N{i:03d}", price=2.0 + (i % 5) / 10, n=i % 3 or None, action_days=20 + i % 4,
               rev=[PASS_REV, PENDING["rev"], FAIL_REV][i % 3], rating=None)
    for i in range(40):
        w.name(f"X{i:03d}", price=3.0, record=None, rating=None)
    return w


@pytest.mark.parametrize("sort", [k for k, _ in AT.SORTS])
@pytest.mark.parametrize("d", AT.DIRS)
def test_the_pages_joined_are_the_whole_list_in_order(env, client, sort, d):
    env(paged_world())
    pages = [get(client, sales="all", sort=sort, dir=d, page=n) for n in (1, 2, 3)]
    joined = [s for p in pages for s in syms(p)]
    entries = [AT._entry(f, None) for f in R.blocks_for(None, now=NOW, with_context=True).values()]
    want = [e["symbol"] for e in AT.ordered([e for e in entries if e["section"] == "both_dates"], sort, d)]
    assert joined == want and len(set(joined)) == 75, "no name twice, none missing"
    assert [(p["page"]["number"], p["page"]["from"], p["page"]["to"]) for p in pages] == [(1, 1, 25), (2, 26, 50), (3, 51, 75)]
    assert all(p["page"] == dict(p["page"], section="both_dates", size=AT.PAGE_ROWS, total=75, pages=3) for p in pages)


def test_the_order_does_not_depend_on_how_the_store_lists_the_names(env, client):
    w = paged_world()
    env(w)
    first = whole(client, sales="all")
    for coll in w.db.colls.values():
        coll.docs = dict(reversed(list(coll.docs.items())))
    w.scan["all_results"].reverse()
    AT._reset_memos()
    assert whole(client, sales="all")["rows"] == first["rows"]


def test_both_overlap_lists_in_pages(env, client):
    w = World()
    for i in range(70):
        w.name(f"K{i:03d}", price=4.0 + i % 3, mean=20.0, rev=[400 * M, 250 * M, 170 * M, 130 * M, 100 * M, 90 * M, 85 * M, 80 * M], adr_pct=9.0,
               bars_adr=9.0, cap=None if i % 2 else 5e8)
    env(w)
    judged = AT.OVERLAP.build([AT._entry(f, None) for f in R.blocks_for(None, now=NOW, with_context=True).values()], high=[], etfs=[],
                              values=O.limits()["values"], today=NOW.date())
    for key in ("met", "unknown"):
        pages = [get(client, view="overlap", section=key, page=n) for n in (1, 2)]
        assert [s for p in pages for s in syms(p)] == [e["symbol"] for e in judged[key]] and len(judged[key]) == 35
        assert [p["page"]["to"] for p in pages] == [25, 35] and {r["overlap"]["group"] for p in pages for r in p["rows"]} == {key}


PAGE_FREE = ("page", "rows")                                       # the only two keys a page may change


@pytest.mark.parametrize("params, last", [({"sales": "all"}, 3), ({"sales": "all", "section": "split_unverified"}, 2),
                                          ({"view": "overlap", "section": "unknown", "ov_score": "77"}, 2)])
def test_NEG_no_page_changes_a_count_or_a_head_line(env, client, params, last):
    env(paged_world() if "view" not in params else overlap_pages())
    a, b = get(client, **params, symbol="N003"), get(client, **params, symbol="N003", page=last)
    assert b["page"]["number"] == b["page"]["pages"] == last and a["rows"] != b["rows"]
    assert json.dumps({k: v for k, v in a.items() if k not in PAGE_FREE}) == json.dumps({k: v for k, v in b.items() if k not in PAGE_FREE})
    assert "page" not in a["params"]


def overlap_pages() -> World:
    w = World()
    for i in range(45):
        w.name(f"N{i:03d}", adr_pct=9.0, bars_adr=9.0)              # no market cap on file
    return w


@pytest.mark.parametrize("asked, number", [(None, 1), ("", 1), ("x", 1), ("0", 1), ("-2", 1), ("2.5", 1), ("1e9", 1), ("٣", 1), ("9" * 5000, 1),
                                           ("2", 2), (" 3 ", 3), ("03", 3), ("4", 3), ("999999999", 3)])
def test_a_junk_page_is_the_first_and_one_past_the_end_is_the_last(env, client, asked, number):
    env(paged_world())
    p = get(client, sales="all", **({} if asked is None else {"page": asked}))
    assert p["page"]["number"] == number and p["page"]["pages"] == 3 and len(p["rows"]) == 25
    assert AT.served(sales="all", page=asked, now=NOW)["page"]["number"] == number


def test_NEG_a_page_that_is_not_text_is_the_first():
    for junk in (2, 2.0, True, [2], {"a": 1}, float("nan"), object()):
        assert AT._page_no(junk) == 1


def test_an_empty_list_is_page_one_of_one(env, client):
    env(World().name("AAA"))
    for params in ({"section": "copy_old"}, {"section": "copy_old", "page": 7}, {"view": "overlap"}):
        p = get(client, **params)
        assert p["rows"] == [] and p["page"] == {"section": p["params"]["section"], "number": 1, "size": AT.PAGE_ROWS, "total": 0, "pages": 1,
                                                 "from": 0, "to": 0}
        assert section(p, p["params"]["section"])["empty"] == AT.NO_NAME_TEXT


# ───────────────────────────────────────────── the version
def test_the_version_moves_only_on_a_new_quote_read_or_a_new_build(env, client):
    w = env(World().name("AAA"), {"AAA": snap(3.1)})
    w.clock.now = datetime(2026, 12, 28, 13, 50, tzinfo=NOW.tzinfo)
    first = get(client)["version"]
    base = int(w.clock.now.timestamp())
    assert first == f"{base}.{base}"
    w.clock.tick(AT.QUOTE_TTL_SEC - 1)
    assert {get(client, page=2)["version"], get(client, view="overlap")["version"], get(client, sort="revision", symbol="AAA")["version"]} == {first}
    w.clock.tick(1)
    second = get(client)["version"]
    assert second == f"{base}.{base + AT.QUOTE_TTL_SEC}" != first
    w.clock.tick(AT.BASE_TTL_SEC)
    assert get(client)["version"].split(".")[0] == str(base + AT.QUOTE_TTL_SEC + AT.BASE_TTL_SEC)


def test_without_quotes_the_version_says_zero_and_an_error_has_none(env, client):
    w = env(World().name("AAA"))
    assert get(client)["version"] == f"{int(NOW.timestamp())}.0"
    w.db.down()
    AT._reset_memos()
    p = get(client, page=2)
    assert (p["status"], p["version"], p["page"], p["rows"], p["overlap"]) == ("error", None, None, [], None)


# ───────────────────────────────────────────── the lookup and the owner's reads
def test_the_lookup_answers_from_any_page_and_list(env, client):
    env(paged_world())
    want = get(client, sales="all", symbol="X007")["lookup"]
    assert want["row"]["symbol"] == "X007" and want["row"]["section"] == "split_unverified"
    for params in ({"page": 3}, {"section": "split_unverified", "page": 2}, {"section": "copy_old"}):
        assert get(client, sales="all", symbol="X007", **params)["lookup"] == want


def test_the_news_reads_cover_the_page_and_the_lookup_only(env, client):
    w = paged_world()
    names = sorted(w.db[R.PULSE_COLL].docs)
    w.db.add(news_fud.COLLECTION, _id="r1", run_id="r1", date="2026-12-21", written_at_epoch=5.0, claims=[
        {"id": "c1", "title": "All", "md": "https://a.example/x", "exposed": [{"symbol": s, "direction": "hit"} for s in names]}])
    env(w)
    coll = w.db[news_fud.COLLECTION]
    p = get(client, who=OWNER, sales="all", page=2, symbol="X007")
    asked = next(q for q, _ in coll.queries if q and "claims.exposed.symbol" in q)["claims.exposed.symbol"]["$in"]
    assert sorted(asked) == sorted(syms(p) + ["X007"]) and len(coll.queries) == 3
    assert all(r["fud"]["claims"][0]["links"] == [{"host": "a.example", "url": "https://a.example/x"}] for r in p["rows"] + [p["lookup"]["row"]])
    get(client, sales="all", page=2, symbol="X007")
    assert len(coll.queries) == 3, "nobody else's answer reads a report"


def test_NEG_nobody_but_the_owner_gets_a_claim_on_any_page_or_view(env, client):
    env(fud_docs(overlap_world()))
    for params in ({}, {"page": 2}, {"view": "overlap"}, {"view": "overlap", "section": "unknown", "symbol": "PRCY"}):
        assert get(client, who=OWNER, **params)["fud"]
        r = client.get(TAB, params=params, headers={"X-User-Email": OTHER})
        assert "fud" not in r.text.lower() and "report" not in json.dumps([x["risk"] for x in r.json()["rows"]])


def test_page_size_is_a_constant_and_no_request_can_change_it(env, client):
    env(paged_world())
    p = get(client, sales="all", size="500", page_size="500", rows="500", limit="500")
    assert len(p["rows"]) == AT.PAGE_ROWS == p["page"]["size"] == p["thresholds"]["page_rows"]
