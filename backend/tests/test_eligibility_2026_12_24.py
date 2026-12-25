"""`sepa.eligibility.judge` — the one eligibility answer for Dual Momentum v2, Chart Maps, MCP and Antonacci
(spec 2026-12-24 §5.2, §5.3; WP-A).

Pinned: the status rule (blocked > unknown > needs_deal_check > eligible); every blocking code, pass and fail; a
pending target of any kind (cash, stock, mixed, suspect) is blocked WITH its filing; not checked is `needs_deal_check`,
never eligible [his answer 4]; an adjusted 2:1 split stays eligible, the same split unadjusted is blocked; the MOD
cases of §5.3 on the real frozen bars and on the INVENTED continuation; BMBL, SGRY, LIND, BRZE, CART; an ordinary
gapper (APP); no look-ahead; no fetch, no write; the switches are off and read at call time. NEGATIVE cases are
mandatory (Rule #6).
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from sepa import deal_status as DS
from sepa import eligibility as E
from sepa import split_coverage as SC
from sepa.antonacci import constants as K
from sepa.antonacci import momentum as M
from tests import split_market_fixture as MF

BACKEND = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures"
ELIG = FIX / "eligibility"
UTC = timezone.utc
D24 = date(2026, 12, 24)
MOD_AT = datetime(2026, 12, 9, 14, 17, 0, tzinfo=UTC)     # 8-K 0001104659-26-135799 accepted 09:17 ET


# ── fixtures ──────────────────────────────────────────────────────────────────────────────────────────────────────
def _frame(rows):
    df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")


def _bars(path: Path):
    return json.loads(path.read_text())["bars"]


def real(sym: str):
    p = FIX / "deals" / f"{sym}.json" if sym in ("MOD", "CART") else ELIG / f"{sym}.json"
    return _frame(_bars(p))


SYN = json.loads((ELIG / "mod_synthetic_continuation_2026_12_24.json").read_text())


def mod_continued():
    return _frame(_bars(FIX / "deals" / "MOD.json") + SYN["bars"])


def etf(sym: str):
    d = json.loads((FIX / "antonacci" / "etf_bars_2026_12_24.json").read_text())["symbols"][sym]
    return _frame([[b["date"], b["open"], b["high"], b["low"], b["close"], b["volume"]] for b in d["bars"]])


def doc(*recs):
    return DS.validate({"schema": DS.SCHEMA, "reviewed_at": "2026-12-24", "records": list(recs)})


EMPTY = doc()


def review(sym, status=DS.NO_DEAL_FOUND, at="2026-12-20T15:00:00Z", **kw):
    r = {"symbol": sym, "role": "unknown" if status in DS.NOT_A_TARGET else "target", "type": None, "status": status, "known_from": at,
         "status_history": [], "terms_history": [], "evidence": []}
    r.update(kw)
    return r


def split_rows(sym="APP", rows=(), since="2024-01-02", read_at="2027-12-31T21:00:00Z", days=None, market=None, **sub):
    """`E.SplitRows` with a complete synthetic market read (the only proof, 2026-12-25) unless `market` says otherwise."""
    rec = dict({"status": "ok", "since": since, "read_at": read_at, "rows": list(rows)}, **sub)
    return E.SplitRows(rows, SC.Evidence(sym, rec, days or {}, MF.wide(sym, rows) if market is None else market))


def facts(session=D24, **kw):
    """Fixture updated 2026-12-25 (R2): the judge needs the splits READ for the whole judged interval, else it blocks."""
    f = {"session": session, "splits": split_rows()}
    f.update(kw)
    return f


def clean(sym="APP"):
    """APP judged with a dated no-deal review on file (an injected file, never the repo's)."""
    return facts(deals_doc=doc(review(sym)))


def cut(df, last_day):
    return df[[d.date() <= last_day for d in df.index]]


def closes_12_1(df):
    c = df["close"].tolist()
    return c[-(M.skip_sessions() + 1)] / c[-M.bars_needed()] - 1


# ═════════════════════════════════════════════ the status rule ═══════════════════════════════════════════════════════
def test_an_ordinary_reviewed_stock_is_eligible_with_no_reason():
    r = E.judge("APP", real("APP"), clean(), D24)
    assert r["status"] == E.ELIGIBLE and r["reasons"] == []
    assert not any(c["blocks"] for c in r["checks"].values())
    assert set(r["checks"]) == set(E.CODES)
    assert E.DEAL_NOT_CHECKED_TAG not in r["tags"] and E.SPLITS_NOT_READ_TAG not in r["tags"]


def test_NEGATIVE_blocked_wins_over_unknown_and_over_needs_deal_check():
    r = E.judge("ZZZQ", real("APP").iloc[-100:], facts(bill=None, deals_doc=EMPTY), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.HISTORY]


def test_NEGATIVE_unknown_wins_over_needs_deal_check():
    r = E.judge("APP", real("APP"), facts(spy=None, deals_doc=EMPTY), D24)
    assert r["status"] == E.UNKNOWN and r["reasons"] == [E.SPY_NOT_KNOWN]
    assert E.DEAL_NOT_CHECKED_TAG in r["tags"]


def test_every_blocking_reason_is_listed_in_code_order():
    r = E.judge("BMBL", real("BMBL"), facts(), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.DEAL, E.LIQUIDITY]
    assert r["checks"][E.LIQUIDITY]["avg_dollar_vol"] < r["checks"][E.LIQUIDITY]["floor"]


@pytest.mark.parametrize("kw,want", [({}, None), ({"bill": None}, E.BILL_NOT_LOADED), ({"spy": None}, E.SPY_NOT_KNOWN),
                                     ({"bill": 0.0, "spy": 0.0}, None)])
def test_a_declared_input_that_is_none_reads_unknown_never_eligible(kw, want):
    r = E.judge("APP", real("APP"), dict(clean(), **kw), D24)
    if want is None:
        assert r["status"] == E.ELIGIBLE
    else:
        assert r["status"] == E.UNKNOWN and r["reasons"] == [want]


@pytest.mark.parametrize("frame", [None, "empty", "all_later"])
def test_NEGATIVE_no_closed_frame_is_unknown_never_eligible(frame):
    f = {"empty": real("APP").iloc[:0], "all_later": real("APP")}.get(frame)
    at = date(2020, 1, 2) if frame == "all_later" else D24
    r = E.judge("APP", f, dict(clean(), session=at), at)     # pin updated 2026-12-25 (R2): a session is required
    assert r["status"] == E.UNKNOWN and r["reasons"] == [E.NO_FRAME] and r["bars_n"] == 0
    r = E.judge("APP", f, dict(clean(), session=None), at)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SESSION_NOT_READ] and r["bars_n"] == 0


def test_NEGATIVE_no_frame_still_blocks_an_etf_and_a_deal():
    assert E.judge("SPY", None, facts(), D24)["reasons"] == [E.ETF]
    r = E.judge("MOD", None, facts(), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.DEAL]
    assert E.judge("SPY", None, {}, D24)["reasons"] == [E.ETF, E.SESSION_NOT_READ, E.SPLITS_NOT_READ]   # R2


# ═════════════════════════════════════════════ etf ═══════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("sym", ["GDX", "SPY"])
def test_an_etf_is_blocked_and_not_read_for_a_deal(sym):
    f = etf("GDX") if sym == "GDX" else real("APP")
    r = E.judge(sym, f, facts(), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.ETF]
    assert r["checks"][E.DEAL]["applies"] is False and E.DEAL_NOT_CHECKED_TAG not in r["tags"]


def test_NEGATIVE_a_stock_is_not_an_etf():
    from sepa.etf_universe import ETF_UNIVERSE
    assert "APP" not in ETF_UNIVERSE and "MOD" not in ETF_UNIVERSE
    assert E.judge("APP", real("APP"), clean(), D24)["checks"][E.ETF]["blocks"] is False


# ═════════════════════════════════════════════ deal ══════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("sym,kind,accession", [
    ("MOD", "cash", "0001104659-26-135799"),
    ("CART", "mixed", None),
    ("BMBL", "cash", None),
    ("SGRY", "cash", None),
    ("BRZE", "cash", None),
    ("LIND", None, None),
])
def test_a_pending_target_of_any_kind_is_blocked_with_its_evidence(sym, kind, accession):
    r = E.judge(sym, real(sym), facts(), D24)
    d = r["checks"][E.DEAL]
    assert r["status"] == E.BLOCKED and E.DEAL in r["reasons"]
    assert d["status"] == DS.PENDING_TARGET and d["kind"] == kind and d["blocks"] and d["known"]
    assert E.DEAL_NOT_CHECKED_TAG not in r["tags"]
    if accession:
        assert d["evidence"]["accession"] == accession and d["evidence"]["url"].startswith("https://www.sec.gov/")
    if sym != "LIND":                                           # LIND: a deal form on file, terms not read
        assert d["evidence"] and d["evidence"]["accepted_at_utc"]


def test_cart_mixed_deal_is_blocked_as_mixed_not_cash():
    d = E.judge("CART", real("CART"), facts(), D24)["checks"][E.DEAL]
    assert d["kind"] == "mixed" and d["text"] == DS.KIND_TEXT["mixed"]


def test_sgry_above_terms_is_still_a_pending_target_without_any_price():
    d = E.judge("SGRY", real("SGRY"), facts(), D24)["checks"][E.DEAL]
    assert d["file_status"] == DS.CONTESTED and d["status"] == DS.PENDING_TARGET


@pytest.mark.parametrize("status,want", [
    (DS.COMPLETED, E.BLOCKED), (DS.STOCK, E.BLOCKED), (DS.MIXED, E.BLOCKED), (DS.SUSPECT, E.BLOCKED),
    (DS.TERMINATED, E.ELIGIBLE), (DS.NO_DEAL_FOUND, E.ELIGIBLE), (DS.ACQUIRER, E.ELIGIBLE),
])
def test_every_file_status_maps_to_one_status(status, want):
    """Fixture updated 2026-12-25: a completed or terminated record must carry a dated status_history entry for that
    status (`sepa.deal_status.NEEDS_DATED_HISTORY`, the no-look-ahead rule), else the file is refused."""
    hist = [{"status": status, "at": "2026-12-20T15:00:00Z"}] if status in DS.NEEDS_DATED_HISTORY else []
    r = E.judge("APP", real("APP"), facts(deals_doc=doc(review("APP", status, status_history=hist))), D24)
    assert r["status"] == want
    assert (r["reasons"] == [E.DEAL]) is (want == E.BLOCKED)


def test_NEGATIVE_not_checked_is_needs_deal_check_never_eligible():
    r = E.judge("APP", real("APP"), facts(deals_doc=EMPTY), D24)
    assert r["status"] == E.NEEDS_DEAL_CHECK and r["status"] != E.ELIGIBLE
    assert r["reasons"] == [E.DEAL_NOT_CHECKED] and E.DEAL_NOT_CHECKED_TAG in r["tags"]
    assert r["checks"][E.DEAL]["known"] is False and r["checks"][E.DEAL]["blocks"] is False


def test_the_ordinary_gapper_is_not_blocked_by_its_gap():
    """APP rose 31% in one session (2026-11-05) with no deal: no tripwire, no split block, nothing but the check."""
    f = real("APP")
    c = f["close"].tolist()
    assert max(c[i] / c[i - 1] for i in range(len(c) - 71, len(c))) > 1.3
    r = E.judge("APP", f, facts(deals_doc=EMPTY), D24)
    assert r["status"] == E.NEEDS_DEAL_CHECK and r["reasons"] == [E.DEAL_NOT_CHECKED]
    assert r["checks"][E.TRIPWIRE]["fired"] is False and r["checks"][E.SPLIT]["blocks"] is False
    assert E.judge("APP", f, clean(), D24)["status"] == E.ELIGIBLE


def test_these_status_words_are_the_ones_the_other_engines_read():
    from sepa.short_term import filters as F
    assert E.NEEDS_DEAL_CHECK == F.NEEDS_DEAL_CHECK
    assert E.ELIGIBLE == M.ELIGIBLE and E.UNKNOWN == M.UNKNOWN
    assert E.DEAL_NOT_CHECKED_TAG == DS.TEXT[DS.NOT_CHECKED] == "deal not checked"


# ═════════════════════════════════════════════ tripwire ══════════════════════════════════════════════════════════════
def test_mod_synthetic_15_quiet_sessions_counting_12_09_trip_leg_a():
    f = mod_continued()
    r = E.judge("MOD", f, facts(session=date(2026, 12, 30), deals_doc=EMPTY), date(2026, 12, 30))
    t = r["checks"][E.TRIPWIRE]
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.TRIPWIRE]
    assert t["leg"] == "a" and t["a"]["range_pct"] == pytest.approx(1.3386, abs=1e-3)
    assert E.DEAL_NOT_CHECKED_TAG in r["tags"]


def test_NEGATIVE_mod_one_session_short_of_15_does_not_trip():
    r = E.judge("MOD", mod_continued(), facts(session=date(2026, 12, 29), deals_doc=EMPTY), date(2026, 12, 29))
    assert r["checks"][E.TRIPWIRE]["fired"] is False and r["status"] == E.NEEDS_DEAL_CHECK


def test_NEGATIVE_a_reviewed_record_answers_what_the_tripwire_guesses():
    """BRZE's flat range trips the wire, but its deal is on file: the reason is `deal`, never `tripwire`; a dated
    no-deal review over the same bars is eligible (the wire is SST's scope: names NOT checked)."""
    f = real("BRZE")
    r = E.judge("BRZE", f, facts(), D24)
    assert r["checks"][E.TRIPWIRE]["fired"] is True and r["reasons"] == [E.DEAL]
    assert E.judge("BRZE", f, facts(deals_doc=doc(review("BRZE"))), D24)["status"] == E.ELIGIBLE
    unchecked = E.judge("BRZE", f, facts(deals_doc=EMPTY), D24)
    assert unchecked["reasons"] == [E.TRIPWIRE]


def test_NEGATIVE_bars_with_no_high_or_low_cannot_fire_the_wire():
    f = mod_continued().copy()
    f["high"] = float("nan")
    t = E.judge("MOD", f, facts(session=date(2026, 12, 30), deals_doc=EMPTY), date(2026, 12, 30))["checks"][E.TRIPWIRE]
    assert t["known"] is False and t["fired"] is None and t["blocks"] is False


# ═════════════════════════════════════════════ split ═════════════════════════════════════════════════════════════════
def _split_at(f, day, factor):
    """Prices from `day` on divided by `factor` (an unadjusted split)."""
    g = f.copy()
    m = [d.date() >= day for d in g.index]
    for col in ("open", "high", "low", "close"):
        g.loc[m, col] = g.loc[m, col] / factor
    g.loc[m, "volume"] = g.loc[m, "volume"] * factor
    return g


SPLIT_DAY = date(2026, 8, 3)
ON_FILE = [{"execution_date": SPLIT_DAY.isoformat(), "split_from": 1, "split_to": 2}]


def test_an_adjusted_2_for_1_split_stays_eligible():
    r = E.judge("APP", real("APP"), dict(clean(), splits=split_rows(rows=ON_FILE)), D24)
    assert r["status"] == E.ELIGIBLE and r["checks"][E.SPLIT]["blocks"] is False


def test_NEGATIVE_the_same_split_unadjusted_is_blocked():
    f = _split_at(real("APP"), SPLIT_DAY, 2)
    r = E.judge("APP", f, dict(clean(), splits=split_rows(rows=ON_FILE)), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLIT]
    assert "not adjusted" in r["checks"][E.SPLIT]["text"]


def test_an_unadjusted_drop_with_no_split_on_file_is_a_tag_not_a_block():
    from sepa.short_term import filters as F
    r = E.judge("APP", _split_at(real("APP"), SPLIT_DAY, 2), clean(), D24)
    assert r["status"] == E.ELIGIBLE and F.SPLIT_TEXT in r["tags"]
    assert r["checks"][E.SPLIT]["possible"][0]["date"] == SPLIT_DAY.isoformat()


def test_NEGATIVE_a_5x_cliff_is_blocked_with_no_split_on_file():
    r = E.judge("APP", _split_at(real("APP"), SPLIT_DAY, 6), clean(), D24)
    assert r["reasons"] == [E.SPLIT] and "cliff" in r["checks"][E.SPLIT]["text"]


def test_a_cliff_before_the_12_month_window_does_not_block():
    f = real("APP")
    old = f.index[len(f) - M.bars_needed() - 5].date()
    assert E.judge("APP", _split_at(f, old, 6), clean(), D24)["checks"][E.SPLIT]["blocks"] is False


def test_NEGATIVE_splits_not_read_blocks_fail_closed_with_the_visible_tag():
    """Pin updated 2026-12-25 (R2): a missing splits read no longer passes with a tag; it blocks."""
    f = dict(clean())
    f.pop("splits")
    r = E.judge("APP", real("APP"), f, D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SPLITS_NOT_READ] and E.SPLITS_NOT_READ_TAG in r["tags"]


# ═════════════════════════════════════════════ history ═══════════════════════════════════════════════════════════════
def test_history_needs_253_closed_bars():
    f = real("APP")
    assert M.bars_needed() == 253
    assert E.judge("APP", f.iloc[-253:], clean(), D24)["status"] == E.ELIGIBLE
    r = E.judge("APP", f.iloc[-252:], clean(), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.HISTORY] and r["checks"][E.HISTORY]["bars"] == 252


def test_NEGATIVE_a_stale_last_bar_is_blocked():
    f = cut(real("APP"), date(2026, 12, 22))
    r = E.judge("APP", f, clean(), D24)
    assert r["reasons"] == [E.HISTORY] and r["checks"][E.HISTORY]["stale"] is True
    assert E.judge("APP", f, dict(clean(), session=date(2026, 12, 22)), D24)["status"] == E.ELIGIBLE


def test_NEGATIVE_no_session_given_blocks_fail_closed_never_a_pass():
    """Pin updated 2026-12-25 (R2): without the house session a stale frame cannot be seen, so the name is blocked."""
    r = E.judge("APP", real("APP"), dict(clean(), session=None), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.SESSION_NOT_READ]
    assert E.SESSION_NOT_CHECKED_TAG in r["tags"] and r["checks"][E.HISTORY]["stale"] is None


def test_NEGATIVE_a_session_after_the_as_of_day_is_refused():
    with pytest.raises(ValueError, match="look-ahead"):
        E.judge("APP", real("APP"), facts(session=date(2026, 12, 28)), D24)


# ═════════════════════════════════════════════ liquidity ═════════════════════════════════════════════════════════════
def _scaled_to(f, dollars):
    from sepa.short_term import rules as R
    g = f.copy()
    n = int(R.param("SST-F5", "period_sessions"))
    have = float((g["close"].iloc[-n:] * g["volume"].iloc[-n:]).mean())
    g["volume"] = g["volume"] * (dollars / have)
    return g


def test_liquidity_floor_is_the_house_floor_and_exactly_the_floor_passes():
    from sepa.short_term import rules as R
    floor = R.param("SST-F5", "min_dollar_vol")
    assert floor == 20_000_000
    r = E.judge("APP", _scaled_to(real("APP"), floor * 1.0001), clean(), D24)
    assert r["checks"][E.LIQUIDITY]["blocks"] is False


def test_NEGATIVE_under_the_floor_is_blocked():
    r = E.judge("APP", _scaled_to(real("APP"), 19_000_000), clean(), D24)
    assert r["reasons"] == [E.LIQUIDITY] and "under $20M" in r["checks"][E.LIQUIDITY]["text"]


def test_NEGATIVE_a_missing_volume_is_unknown_never_illiquid():
    f = real("APP").copy()
    f.iloc[-3, f.columns.get_loc("volume")] = float("nan")
    lq = E.judge("APP", f, clean(), D24)["checks"][E.LIQUIDITY]
    assert lq["known"] is False and lq["blocks"] is False
    short = E.judge("APP", real("APP").iloc[-40:], clean(), D24)["checks"][E.LIQUIDITY]
    assert short["known"] is False and short["blocks"] is False


# ═════════════════════════════════════════════ missing_leg ═══════════════════════════════════════════════════════════
FULL_LEGS = {"return_1m": 1.0, "return_3m": 2.0, "return_6m": 3.0, "return_12m": 4.0}


def test_four_legs_pass_and_no_legs_given_does_not_apply():
    assert set(FULL_LEGS) == set(M._lookbacks())
    assert E.judge("APP", real("APP"), dict(clean(), legs=FULL_LEGS), D24)["status"] == E.ELIGIBLE
    assert E.judge("APP", real("APP"), clean(), D24)["checks"][E.MISSING_LEG]["applies"] is False


@pytest.mark.parametrize("bad", ["return_1m", "return_12m"])
@pytest.mark.parametrize("value", [None, float("nan"), "drop"])
def test_NEGATIVE_any_missing_leg_blocks_the_blended_rank(bad, value):
    legs = dict(FULL_LEGS)
    if value == "drop":
        legs.pop(bad)
    else:
        legs[bad] = value
    r = E.judge("APP", real("APP"), dict(clean(), legs=legs), D24)
    assert r["reasons"] == [E.MISSING_LEG] and r["checks"][E.MISSING_LEG]["missing"] == [bad]


# ═════════════════════════════════════════════ MOD, spec §5.3 ════════════════════════════════════════════════════════
def test_mod_with_the_reviewed_record_after_acceptance_is_blocked_deal():
    r = E.judge("MOD", real("MOD"), facts(), D24)
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.DEAL]
    ev = r["checks"][E.DEAL]["evidence"]
    assert ev["accession"] == "0001104659-26-135799" and ev["accepted_at_utc"] == "2026-12-09T14:17:00Z"
    assert "267.35" in ev["consideration"]
    at = E.judge("MOD", cut(real("MOD"), date(2026, 12, 8)), facts(session=date(2026, 12, 8)), MOD_AT)
    assert at["reasons"] == [E.DEAL]


def test_NEGATIVE_mod_one_second_before_acceptance_does_not_know_the_deal():
    f = cut(real("MOD"), date(2026, 12, 8))
    r = E.judge("MOD", f, facts(session=date(2026, 12, 8)), datetime(2026, 12, 9, 14, 16, 59, tzinfo=UTC))
    assert r["status"] == E.NEEDS_DEAL_CHECK and E.DEAL_NOT_CHECKED_TAG in r["tags"]
    assert r["checks"][E.DEAL]["evidence"] is None


def test_NEGATIVE_mod_with_no_record_on_12_24_is_needs_deal_check_never_clean():
    """The honest miss is pinned: no record, no tripwire yet (MOD jumped three times), so only the missing check holds
    it. It is never `eligible`, and the tag is on the face."""
    r = E.judge("MOD", real("MOD"), facts(deals_doc=EMPTY), D24)
    assert r["status"] == E.NEEDS_DEAL_CHECK and r["reasons"] == [E.DEAL_NOT_CHECKED]
    assert r["checks"][E.TRIPWIRE]["fired"] is False and r["checks"][E.TRIPWIRE]["b"]["jump_day"] == "2026-12-07"
    assert E.DEAL_NOT_CHECKED_TAG in r["tags"]


def test_mod_rolled_past_2027_01_11_is_still_blocked_through_the_record():
    f = mod_continued()
    assert closes_12_1(real("MOD")) < 0                                   # the jump hides in the skipped month
    rolled = cut(f, date(2027, 1, 12))
    assert closes_12_1(rolled) > 0                                       # and leaves it: 12-1 is now high
    r = E.judge("MOD", rolled, facts(session=date(2027, 1, 12)), date(2027, 1, 12))
    assert r["status"] == E.BLOCKED and r["reasons"] == [E.DEAL]


def test_the_synthetic_bars_are_marked_invented_and_inside_the_real_range():
    assert SYN["synthetic"] is True and "INVENTED" in SYN["note"]
    real_tail = cut(real("MOD"), D24)
    real_tail = real_tail[[d.date() >= date(2026, 12, 9) for d in real_tail.index]]
    lo, hi = real_tail["low"].min(), real_tail["high"].max()
    syn = _frame(SYN["bars"])
    assert syn.index[0].date() == date(2026, 12, 28) and syn["low"].min() >= lo and syn["high"].max() <= hi


# ═════════════════════════════════════════════ no look-ahead ═════════════════════════════════════════════════════════
def test_NEGATIVE_later_bars_change_nothing_as_of_12_24():
    a = E.judge("MOD", real("MOD"), facts(deals_doc=EMPTY), D24)
    b = E.judge("MOD", mod_continued(), facts(deals_doc=EMPTY), D24)
    assert a == b and a["bars_n"] == len(real("MOD"))


def test_NEGATIVE_a_record_accepted_after_at_is_invisible():
    rec = review("APP", DS.CONFIRMED_CASH, at="2026-12-28T14:00:00Z")
    r = E.judge("APP", real("APP"), facts(deals_doc=doc(rec)), D24)
    assert r["status"] == E.NEEDS_DEAL_CHECK
    r2 = E.judge("APP", real("APP"), facts(deals_doc=doc(rec)), date(2026, 12, 28))
    assert r2["reasons"] == [E.DEAL]


# ═════════════════════════════════════════════ momentum reads the status ═════════════════════════════════════════════
def test_NEGATIVE_momentum_never_qualifies_a_name_this_does_not_call_eligible():
    seen = {}
    for name, f in (("APP", clean()), ("APPX", facts(deals_doc=EMPTY)), ("MOD", facts())):
        sym = "APP" if name == "APPX" else name
        seen[name] = M.judge_eligibility(sym, real(sym), f, D24)
    assert seen["APP"]["status"] == E.ELIGIBLE
    assert seen["APPX"]["status"] == E.NEEDS_DEAL_CHECK and seen["MOD"]["status"] == E.BLOCKED


# ═════════════════════════════════════════════ pure ══════════════════════════════════════════════════════════════════
def test_NEGATIVE_importing_it_loads_no_short_term_no_scanner_no_database():
    code = ("import sys; import sepa.eligibility; "
            "bad = [k for k in sys.modules if k.startswith('sepa.short_term') or k == 'sepa.scanner' "
            "or k.startswith('pymongo') or k.startswith('requests')]; print(bad)")
    out = subprocess.run([sys.executable, "-c", code], cwd=str(BACKEND), capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


def test_NEGATIVE_it_fetches_nothing_and_writes_nothing(monkeypatch, tmp_path):
    src = (BACKEND / "sepa" / "eligibility.py").read_text()
    for bad in ("import requests", "pymongo", "write_text", "open(", "load_prices", "_get_mongo", "insert", "update_one"):
        assert bad not in src, bad
    from sepa import prices

    def boom(*a, **k):
        raise AssertionError("no network, no database")

    monkeypatch.setattr(socket, "socket", boom)
    for name in ("load_prices", "_get_mongo", "bulk_cached_frames"):
        if hasattr(prices, name):
            monkeypatch.setattr(prices, name, boom)
    f = real("MOD")
    before = f.copy()
    assert E.judge("MOD", f, facts(), D24)["reasons"] == [E.DEAL]
    pd.testing.assert_frame_equal(f, before)                            # the caller's frame is never changed


# ═════════════════════════════════════════════ the switches ══════════════════════════════════════════════════════════
def test_every_switch_is_off():
    assert K.FLAGS == ("DM_V2_ON", "ANTONACCI_ON", "ANTONACCI_STORE_ON")
    for name in K.FLAGS:
        assert getattr(K, name) is False and K.on(name) is False
    assert not (K.dm_v2_on() or K.antonacci_on() or K.antonacci_store_on())


def test_a_switch_is_read_at_call_time(monkeypatch):
    monkeypatch.setattr(K, "DM_V2_ON", True)
    assert K.dm_v2_on() is True and K.on("DM_V2_ON") is True
    monkeypatch.setattr(K, "DM_V2_ON", "yes")
    assert K.dm_v2_on() is False                                         # only True is on


def test_NEGATIVE_an_unknown_switch_raises_never_reads_off():
    with pytest.raises(KeyError):
        K.on("DM_V2")
