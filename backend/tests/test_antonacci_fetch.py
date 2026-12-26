"""Antonacci data jobs, `scripts/antonacci_fetch.py` (spec v2 §2.3, PR 2 WP-F, 2026-12-24).

HIS ANSWER 2 (verbatim part): "do not start a new paid/bulk fetch, daily shared-cache writes or cron before Ajay
confirms the budget/approval. No full stock dividend-history fetch."

Harness: an autouse fixture makes every outside call and every key read raise, so the default (dry) path is proven
to call nothing. Tests that exercise the approved path pass their own SYNTHETIC fakes and a SYNTHETIC key. The one
REAL body used is the Massive dividends capture of 2026-11-23 under tests/fixtures/ssr_corp/ (no key in it).
"""
from __future__ import annotations

import ast
import copy
import json
import sys
from datetime import date
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
SRC = BACKEND / "scripts" / "antonacci_fetch.py"
FIX = BACKEND / "tests" / "fixtures" / "ssr_corp"
if str(BACKEND / "scripts") not in sys.path:
    sys.path.insert(0, str(BACKEND / "scripts"))

import antonacci_fetch as AF  # noqa: E402
from sepa import fred  # noqa: E402

AS_OF = date(2026, 12, 24)
STORED_SINCE = "2026-11-23"           # first corp|DATE day in ssr_rule_201 (read-only probe 2026-12-24)
FRED_KEY = "synthfredkey0123456789abcdefabcd"
MASSIVE_KEY = "SYNTHmassiveKEY987"
DIV_URL = "https://api.massive.com/v3/reference/dividends"
SPL_URL = "https://api.massive.com/v3/reference/splits"


# ═════════════════════════════════════════════ fakes
class Resp:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body

    def json(self):
        return copy.deepcopy(self._body)


class Session:
    """`.get(url, params=, timeout=)`; `answer(url, params)` returns a Resp or raises."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def get(self, url, **kw):
        self.calls.append((url, copy.deepcopy(kw.get("params"))))
        return self.answer(url, kw.get("params") or {})


class Refuser:
    def __init__(self):
        self.called = []

    def get(self, url, **kw):
        self.called.append(url)
        raise AssertionError("an outside call was attempted: %s" % url)

    __call__ = get


@pytest.fixture(autouse=True)
def _harness(monkeypatch):
    ref = Refuser()

    def no_key():
        raise AssertionError("a key was read")

    import massive_keys
    monkeypatch.setattr(AF, "_fred_key", no_key)
    monkeypatch.setattr(AF, "_massive_key", no_key)
    monkeypatch.setattr(massive_keys, "stocks_key", no_key)
    monkeypatch.setattr(AF, "_requests_get", ref.get)
    from sepa import prices
    monkeypatch.setattr(prices, "_http", lambda: ref)
    yield ref
    assert ref.called == []


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setattr(AF, "_fred_key", lambda: FRED_KEY)
    monkeypatch.setattr(AF, "_massive_key", lambda: MASSIVE_KEY)
    import massive_keys
    monkeypatch.setattr(massive_keys, "stocks_key", lambda: MASSIVE_KEY)


def _fred_body(obs):
    return {"observations": [{"date": d, "value": v} for d, v in obs]}


def _ok_fred(url, kw_or_params=None, **kw):
    return Resp(200, _fred_body([("2026-12-21", "4.30"), ("2026-12-22", "4.34"), ("2026-12-23", ".")]))


def _massive_ok(url, params):
    if url == DIV_URL and "ticker" in params:
        return Resp(200, {"status": "OK", "results": [
            {"ticker": params["ticker"], "ex_dividend_date": "2026-12-18", "cash_amount": 1.5, "currency": "USD",
             "dividend_type": "CD", "frequency": 4, "pay_date": "2027-01-30", "declaration_date": "2026-12-01"}]})
    if url in (DIV_URL, SPL_URL):
        return Resp(200, {"status": "OK", "results": []})
    raise AssertionError("unexpected url %s" % url)


def _fred_fn(answer):
    calls = []

    def get(url, params=None, timeout=None):
        calls.append((url, dict(params or {})))
        return answer(url, params)
    get.calls = calls
    return get


# ═════════════════════════════════════════════ dry run (the default)
def test_dry_run_prints_exact_counts_and_calls_nothing(capsys, tmp_path, _harness):
    rc = AF.main(["--as-of", AS_OF.isoformat(), "--stored-since", STORED_SINCE, "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "DRY RUN" in out and "Refused to fetch" in out
    assert "calls: 1 one-off, 1 a day" in out                     # D2 bill
    assert "calls: 42 one-off, 0 a day" in out                    # D3 ETF/SPY dividends
    assert "calls: 460 one-off, 0 a day" in out                   # D4: (253 - 23) days x 2 reads
    assert "253 sessions, 23 already stored, 230 to read" in out
    assert "total one-off calls: 503" in out
    assert "antonacci_inputs" in out and "NOT written here" in out
    assert list(tmp_path.iterdir()) == []                          # --out without --approved writes nothing


def test_dry_run_without_stored_days_counts_the_whole_window(capsys):
    assert AF.main(["--as-of", AS_OF.isoformat(), "--jobs", "corp"]) == 0
    out = capsys.readouterr().out
    assert "calls: 506 one-off" in out and "0 already stored, 253 to read" in out


def test_plan_counts_are_pure_and_labelled():
    rows = {r["job"]: r for r in AF.plan(AS_OF, date(2026, 11, 23), AF.JOBS, "DGS1MO")}
    assert rows["bill"]["one_off_calls"] == 1 and rows["bill"]["daily_calls"] == 1
    assert "NOT a return" in rows["bill"]["field_meaning"]
    assert rows["etf_div"]["one_off_calls"] == 42 and "NOT a yield" in rows["etf_div"]["field_meaning"]
    assert rows["corp"]["one_off_calls"] == 460 and rows["corp"]["calendar_covered"] is True
    assert rows["corp"]["first_session"] == "2025-12-23" and rows["corp"]["last_session"] == "2026-12-24"


def test_d3_ticker_list_is_spy_plus_31_paper_plus_10_map_funds():
    t = AF.d3_tickers()
    assert len(t) == 42 == len(set(t)) and t[0] == "SPY"
    assert len(AF.PAPER_ETFS) == 31 == len(set(AF.PAPER_ETFS))
    assert not set(AF.PAPER_ETFS) & set(AF.MAP_OTHER_ETFS)
    for never in ("BIL", "SGOV", "SHV"):                           # spec §2.3: never the bill
        assert never not in t


def test_window_is_the_house_lookback_plus_one():
    from sepa.dual_momentum import LOOKBACKS
    assert AF.window_sessions() == LOOKBACKS["return_12m"] + 1 == 253


def test_sessions_skip_weekends_and_house_holidays():
    days = AF.sessions_back(5, date(2026, 11, 30))
    assert date(2026, 11, 26) not in days                          # Thanksgiving 2026
    assert date(2026, 11, 28) not in days and date(2026, 11, 29) not in days
    assert days[-1] == date(2026, 11, 30) and len(days) == 5
    # NEGATIVE: with no holiday list the closure day is counted as a session.
    assert date(2026, 11, 26) in AF.sessions_back(5, date(2026, 11, 30), holidays=set())


def test_calendar_coverage_flagged_when_a_year_has_no_holiday_list():
    assert AF.calendar_covered([date(2026, 1, 5)]) is True
    assert AF.calendar_covered([date(2031, 1, 6)]) is False


# ═════════════════════════════════════════════ refusals
def test_approved_without_out_is_refused_and_calls_nothing(capsys):
    assert AF.main(["--approved", "--as-of", AS_OF.isoformat()]) == 2
    assert "refused: --approved needs --out" in capsys.readouterr().out


def test_out_inside_the_repo_is_refused(capsys):
    assert AF.main(["--approved", "--out", str(REPO / "docs" / "x"), "--jobs", "bill"]) == 2
    assert "outside the repo" in capsys.readouterr().out
    assert AF.check_out_dir(str(BACKEND)) is not None
    assert AF.check_out_dir("/private/tmp/somewhere") is None


def test_unknown_or_d6_job_is_refused(capsys):
    assert AF.main(["--jobs", "stock_div_history"]) == 2
    out = capsys.readouterr().out
    assert "No full stock dividend-history fetch" in out
    assert AF.main(["--jobs", "bill,nope"]) == 2


def test_undocumented_bill_series_is_refused_before_any_call(capsys, keys):
    assert AF.main(["--approved", "--out", "/private/tmp/x_never", "--bill-series", "DGS1M0"]) == 2
    assert "no call made" in capsys.readouterr().out
    assert AF.fetch_bill("NOTASERIES", http=Refuser()) == {"result": "error", "error": "series not allowed"}


def test_no_key_is_an_error_not_a_call(monkeypatch):
    monkeypatch.setattr(AF, "_fred_key", lambda: "")
    monkeypatch.setattr(AF, "_massive_key", lambda: "")
    assert AF.fetch_bill("DGS1MO", http=Refuser())["error"] == "no_key"
    assert AF.fetch_ticker_dividends("SPY", http=Refuser())["error"] == "no_key"


# ═════════════════════════════════════════════ FRED: a bad id cannot disable the api
def test_fred_400_is_an_error_row_and_leaves_the_api_fred_state_alone(keys, tmp_path, capsys):
    before_disabled, before_cache = fred._disabled, dict(fred._CACHE)
    get = _fred_fn(lambda url, p: Resp(400, {"error_message": "Bad Request"}))
    rc = AF.main(["--approved", "--out", str(tmp_path), "--jobs", "bill"], fred_http=get)
    assert rc == 1 and "bill DGS1MO: HTTP 400" in capsys.readouterr().out
    assert fred._disabled is before_disabled is False
    assert fred._CACHE == before_cache
    assert not (tmp_path / "bill_DGS1MO_12-1.json").exists()
    assert len(get.calls) == 1 and get.calls[0][1]["series_id"] == "DGS1MO"


def test_script_never_uses_the_api_fred_fetchers():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    names = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == "sepa.fred":
            names |= {a.name for a in n.names}
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "fred":
            names.add(n.attr)
    assert names <= {"_parse_observations", "_TIMEOUT"}, names


def test_parse_bill_drops_missing_sorts_oldest_first_and_says_yield():
    b = AF.parse_bill(_fred_body([("2026-12-22", "4.34"), ("2026-12-19", "4.31"), ("2026-12-23", ".")]), "DGS1MO")
    assert b["observations"] == [["2026-12-19", 4.31], ["2026-12-22", 4.34]]
    assert b["dropped_missing"] == 1
    assert "yield" in b["kind"] and "not_a_return" in b["kind"]


# ═════════════════════════════════════════════ key never logged or stored
def test_fred_key_never_printed_or_written_on_a_transport_error(keys, tmp_path, capsys):
    def boom(url, p):
        raise ConnectionError("HTTPSConnectionPool url=%s?series_id=DGS1MO&api_key=%s failed" % (url, FRED_KEY))
    rc = AF.main(["--approved", "--out", str(tmp_path), "--jobs", "bill"], fred_http=_fred_fn(boom))
    out = capsys.readouterr()
    assert rc == 1
    assert FRED_KEY not in out.out + out.err and "api_key=<redacted>" in out.out
    assert all(FRED_KEY not in p.read_text() for p in tmp_path.rglob("*") if p.is_file())


def test_massive_key_never_printed_on_a_transport_error(keys, tmp_path, capsys):
    def boom(url, params):
        raise ConnectionError("Max retries url=%s?ticker=SPY&apiKey=%s" % (url, MASSIVE_KEY))
    rc = AF.main(["--approved", "--out", str(tmp_path), "--jobs", "etf_div"], http=Session(boom))
    out = capsys.readouterr()
    assert rc == 1 and MASSIVE_KEY not in out.out + out.err
    assert out.out.count("error: etf_div ") == 42


def test_scrub_covers_both_param_spellings_and_the_literal_key():
    s = AF._scrub("a?apiKey=abc&x=1 b?api_key=def c %s" % MASSIVE_KEY, (MASSIVE_KEY,))
    assert "abc" not in s and "def" not in s and MASSIVE_KEY not in s


# ═════════════════════════════════════════════ approved path (fakes only)
def test_approved_run_writes_study_files_only_and_rerun_adds_nothing(keys, tmp_path, capsys):
    sess = Session(_massive_ok)
    get = _fred_fn(_ok_fred)
    argv = ["--approved", "--out", str(tmp_path), "--as-of", AS_OF.isoformat(), "--stored-since", STORED_SINCE]
    assert AF.main(argv, http=sess, fred_http=get) == 0
    first = capsys.readouterr().out
    assert "calls 503 · files written 273" in first               # 1 bill + 42 tickers + 230 days
    assert len(get.calls) == 1 and len(sess.calls) == 42 + 460
    bill = json.loads((tmp_path / "bill_DGS1MO_12-1.json").read_text())
    assert bill["observations"] == [["2026-12-21", 4.3], ["2026-12-22", 4.34]] and bill["dropped_missing"] == 1
    spy = json.loads((tmp_path / "etf_dividends" / "SPY.json").read_text())
    assert spy["dividends"][0]["ex_dividend_date"] == "2026-12-18" and spy["dividends"][0]["cash_amount"] == 1.5
    assert not (tmp_path / "corp" / "2026-11-23.json").exists()   # stored day is not re-read
    assert (tmp_path / "corp" / "2026-11-20.json").exists()
    snap = {p: p.read_bytes() for p in tmp_path.rglob("*.json")}
    # rerun: zero calls, nothing rewritten
    sess2, get2 = Session(_massive_ok), _fred_fn(_ok_fred)
    assert AF.main(argv, http=sess2, fred_http=get2) == 0
    assert "calls 0 · files written 0 · kept (already there) 273" in capsys.readouterr().out
    assert sess2.calls == [] and get2.calls == []
    assert {p: p.read_bytes() for p in tmp_path.rglob("*.json")} == snap
    assert not list(tmp_path.rglob("*.part"))


def test_ticker_read_is_strict_about_a_foreign_next_url(keys):
    def ans(url, params):
        return Resp(200, {"status": "OK", "results": [], "next_url": "https://evil.example/v3/x?apiKey=1"})
    got = AF.fetch_ticker_dividends("SPY", http=Session(ans))
    assert got["result"] == "error" and "bad_next_url" in got["error"]


def test_ticker_read_non_200_is_an_error_never_an_empty_list(keys):
    got = AF.fetch_ticker_dividends("XLK", http=Session(lambda u, p: Resp(429, {})))
    assert got == {"result": "error", "error": "dividends HTTP 429"}


def test_corp_day_error_is_kept_out_of_the_study_folder(keys, tmp_path):
    rows = AF.plan(AS_OF, date(2026, 12, 23), ["corp"], "DGS1MO")   # 253 sessions, 12-23 and 12-24 stored: 251
    def ans(url, params):
        if params.get("ex_dividend_date") == "2026-12-22":
            return Resp(500, {})
        return Resp(200, {"status": "OK", "results": []})
    rep = AF.run_approved(rows, str(tmp_path), bill_series="DGS1MO", as_of=AS_OF,
                          stored_since=date(2026, 12, 23), http=Session(ans))
    assert rep["errors"] == ["corp 2026-12-22: dividends HTTP 500"]
    assert not (tmp_path / "corp" / "2026-12-22.json").exists()
    assert rep["written"] == 250 and rep["calls"] == 251 * 2


def test_dividend_rows_keep_ex_date_type_and_foreign_currency_from_the_real_body():
    body = json.loads((FIX / "massive_dividends_20261123.json").read_text(encoding="utf-8"))
    rows = AF.dividend_rows(body["results"])
    assert rows and all(r["ex_dividend_date"] == "2026-11-23" for r in rows)
    cad = [r for r in rows if r["ticker"] == "YLWDF"]
    assert cad and cad[0]["currency"] == "CAD" and cad[0]["cash_amount"] == 0.25   # kept and marked, not converted
    assert {"dividend_type", "pay_date", "frequency"} <= set(rows[0])
    assert AF.dividend_rows([{"no": "ticker"}, "junk", None]) == []


# ═════════════════════════════════════════════ source guards
def test_script_has_no_store_writer_and_no_cache_rewrite():
    src = SRC.read_text(encoding="utf-8")
    for banned in ("pymongo", "MongoClient", "insert_one", "insert_many", "update_one", "replace_one",
                   "load_prices", "force=True", "price_cache.", "_save_cache", "set_cache"):
        assert banned not in src, banned


def test_no_cron_line_calls_the_script():
    cron = BACKEND / "crontab"
    if cron.exists():
        assert "antonacci_fetch" not in cron.read_text(encoding="utf-8")


def test_wp_b_bill_shape_parity_the_written_file_reads_back_through_sepa_bills(keys, tmp_path, capsys):
    """WP-B (`sepa/bills.py`) owns the stored bill row (landed 2026-12-24). The file this script writes on the approved
    path, the rows WP-B would store from `parse_bill`, and the series WP-B reads back must be one and the same."""
    from sepa import bills as BL
    assert BL.SERIES == AF.BILL_SERIES and BL.DEFAULT_SERIES == AF.DEFAULT_BILL_SERIES
    get = _fred_fn(lambda url, p: _ok_fred(url, p))
    assert AF.main(["--approved", "--out", str(tmp_path), "--jobs", "bill"], fred_http=get) == 0
    capsys.readouterr()
    doc = json.loads((tmp_path / "bill_DGS1MO_12-1.json").read_text(encoding="utf-8"))
    doc["fetched_at"] = "2026-12-28T17:00:00-05:00"                # the file carries the wall clock: pinned here
    assert doc["kind"] == BL.QUOTE and doc["series"] == "DGS1MO" and doc["result"] == "found"
    assert FRED_KEY not in json.dumps(doc) and "api_key" not in json.dumps(doc)
    from_file = BL.from_fetch_file(doc)
    assert from_file is not None
    assert from_file.observations == ((date(2026, 12, 21), 4.30), (date(2026, 12, 22), 4.34))
    rows = BL.rows_from_parsed(doc, doc["fetched_at"])
    assert [r["_id"] for r in rows] == ["bill|2026-12-21", "bill|2026-12-22", "bill|2026-12-23", BL.READ_ID]
    assert rows[2]["no_rate"] is True and from_file.no_rate_days == (date(2026, 12, 23),)
    assert doc["source"] == AF.FRED_OBS_URL + "?series_id=DGS1MO"
    assert all(r["source"] == doc["source"] for r in rows) and from_file.source == doc["source"]
    assert BL.from_rows(rows) == from_file
    acc = BL.accrue(from_file, date(2026, 12, 21), date(2026, 12, 23), doc["fetched_at"])
    assert acc.value == pytest.approx((1 + 4.30 / 100 / BL.DAY_COUNT) * (1 + 4.34 / 100 / BL.DAY_COUNT) - 1)


@pytest.mark.parametrize("bad", ["kind", "series", "observations"])
def test_NEGATIVE_bill_file_that_drifts_from_the_stored_shape_is_refused_not_read(keys, tmp_path, capsys, bad):
    from sepa import bills as BL
    get = _fred_fn(lambda url, p: _ok_fred(url, p))
    assert AF.main(["--approved", "--out", str(tmp_path), "--jobs", "bill"], fred_http=get) == 0
    capsys.readouterr()
    doc = json.loads((tmp_path / "bill_DGS1MO_12-1.json").read_text(encoding="utf-8"))
    if bad == "kind":
        doc["kind"] = "price_return"
    elif bad == "series":
        doc["series"] = "BIL"
    else:
        doc["observations"] = [["2026-12-21", 4.30], ["2026-12-21", 4.31]]
    with pytest.raises(ValueError):
        BL.from_fetch_file(doc)
    with pytest.raises(ValueError):
        BL.rows_from_parsed(doc, "2026-12-24T07:05:00-05:00")
