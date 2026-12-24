"""🔌 pounce-ro acceptance run against REAL Mongo, read-only (BUILD SPEC mcp-ctx 2026-12-24 §4, WP-6).

Prints PASS / FAIL / SKIP per check (A1 … A15) and exits non-zero on any FAIL. It calls `mcp_rs.tools` after
`server.prepare_runtime()` (the process guards: every write and every network fetch is refused), so it never writes.
The clock of A4 / A5 is an argument here, never the machine's. Run it in a THROWAWAY container (docs/mcp_read_only.md
§8.7), never in the live api container — except `--api-xers`, the sub-second A3 twin: the app's own
`breakout.history_for_symbol('XERS')`, the call the Breakouts tab makes, printed as the same `A3_DIGEST` line.

  python - [--date 2026-12-24] < scripts/mcp_ctx_acceptance.py
  python - --api-xers < scripts/mcp_ctx_acceptance.py            (docker exec -i -w /app cheetah-market-app-api-1)

The values checked for A1, A2, A3 and A6 are the ones measured on 2026-12-24 (spec §1.1, §1.5): with another
`--date` those checks SKIP. `gajjala_reads` / `luk_reads` keep 14 days, so A6 / A7 need a run by about 2027-01-06.
"""
import argparse
import json
import os
import resource
import sys
import traceback
from datetime import datetime, timezone

if os.path.isdir("/app") and "/app" not in sys.path:
    sys.path.insert(0, "/app")

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:                                                   # noqa: BLE001 — the 3.9 test venv has it too
    ET = None

MEASURED_DATE = "2026-12-24"            # spec §1 — the day the expected values below were measured
BODY_CAP = 60_000                       # spec §2.0 rule 4 — the serialized CallToolResult (HTTP body) ceiling
PEAK_MB = 400                           # spec §4 A11
PAGE_LOOPS = 400                        # a safety stop for every page-to-the-end loop (never reached on real data)
ALL_TYPES = ("aplus", "aplus_again", "aplus_not_rung", "potential", "potential_again", "stopped", "exit",
             "setup_invalid", "state_change")                       # spec §2.2
HIDDEN_BY_DEFAULT = ("setup_invalid", "state_change")               # spec §2.2 — "empty = all but these two"

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"


# ── pure helpers (unit-tested in tests/test_mcp_stdio_wrapper_2026_12_24.py) ──────────────────────────────────────
def parse_ts(v):
    """An ISO string (any offset, or Z) or a datetime (naive = UTC, the live client's stamps) → aware UTC; else
    None. Never a text comparison: the stored offsets are mixed (spec §1.1)."""
    if isinstance(v, datetime):
        d = v
    elif isinstance(v, str) and v:
        try:
            d = datetime.fromisoformat(v.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def same_time(got, want: str, tol_sec: float = 1.0) -> bool:
    a, b = parse_ts(got), parse_ts(want)
    return a is not None and b is not None and abs((a - b).total_seconds()) <= tol_sec


def close(a, b, tol: float = 1e-6) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


def page_of(env: dict) -> dict:
    """`page` sits on the envelope or inside `data` (spec §2.1 names the block, not its parent)."""
    p = env.get("page") if isinstance(env, dict) else None
    if not isinstance(p, dict):
        p = ((env or {}).get("data") or {}).get("page")
    return p if isinstance(p, dict) else {}


def rows_of(env: dict, *keys):
    data = (env or {}).get("data") or {}
    for k in keys:
        v = data.get(k)
        if isinstance(v, list):
            return v
    return []


def walk(o):
    """Every dict inside `o` (depth first)."""
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)


def refusal_notes(env: dict) -> list:
    """Notes that report a stray client, a refused write or a refused fetch (spec A9)."""
    return [n for n in (env or {}).get("notes") or [] if isinstance(n, str)
            and ("refused" in n.lower() or "tried to fetch" in n.lower())]


def report(results, out=sys.stdout) -> int:
    for name, verdict, why in results:
        print(f"{name} {verdict} {why}", file=out)
    n_fail = sum(1 for _n, v, _w in results if v == FAIL)
    print(f"SUMMARY pass={sum(1 for r in results if r[1] == PASS)} fail={n_fail} "
          f"skip={sum(1 for r in results if r[1] == SKIP)}", file=out)
    return 1 if n_fail else 0


def xers_digest(breakouts, breakout_count, window_bars, last_close, pivot) -> dict:
    rows = sorted((str(b.get("date"))[:10], b.get("close"), b.get("volume"), b.get("vol_ratio"))
                  for b in breakouts or [] if isinstance(b, dict))
    return {"breakout_count": breakout_count, "window_bars": window_bars, "last_close": last_close,
            "pivot_price": pivot, "breakouts": [list(r) for r in rows]}


def et_at(date_iso: str, hh: int, mm: int) -> datetime:
    y, m, d = (int(x) for x in date_iso.split("-"))
    return datetime(y, m, d, hh, mm, tzinfo=ET)


# ── the run ───────────────────────────────────────────────────────────────────────────────────────────────────────
class Run:
    def __init__(self, date_iso: str):
        self.date = date_iso
        self.replies = []               # (label, envelope) — every reply, for A9 / A10
        self.results = []

    def call(self, label: str, name: str, **args) -> dict:
        from mcp_rs import tools as T
        env = getattr(T, name)(**args)
        self.replies.append((label, env))
        return env

    def pages(self, label: str, name: str, keys: tuple, **args) -> tuple:
        """Page to the end. Returns (rows, last envelope, pages)."""
        rows, cursor, env = [], "", None
        for i in range(PAGE_LOOPS):
            kw = dict(args)
            if cursor:                                              # the same filters; `since` only on page 1
                kw.pop("since", None)
                kw["cursor"] = cursor
            env = self.call(f"{label}#{i}", name, **kw)
            rows.extend(rows_of(env, *keys))
            p = page_of(env)
            if not p.get("has_more"):
                return rows, env, i + 1
            cursor = p.get("next_cursor") or ""
            if not cursor:
                return rows, env, i + 1
        raise RuntimeError("page loop did not end")

    def add(self, name: str, verdict: str, why: str) -> None:
        self.results.append((name, verdict, why))

    def check(self, name: str, fn) -> None:
        try:
            verdict, why = fn()
        except Exception as e:                                      # noqa: BLE001 — a crash is a FAIL, class only
            tb = traceback.extract_tb(e.__traceback__)
            where = f"{tb[-1].name}:{tb[-1].lineno}" if tb else "-"
            verdict, why = FAIL, f"raised {type(e).__name__} at {where}"
        self.add(name, verdict, why)

    def measured_only(self) -> bool:
        return self.date == MEASURED_DATE

    # A1 ─ GDX short A+ replay
    def a1(self):
        if not self.measured_only():
            return SKIP, f"expected values are the {MEASURED_DATE} ones"
        env = self.call("A1", "list_signal_events", since=self.date, strategy="luk_short", symbol="GDX")
        ev = [e for e in rows_of(env, "events") if e.get("type") == "aplus"]
        if len(ev) != 1:
            return FAIL, f"aplus events {len(ev)} (want 1), status {env.get('status')}"
        e = ev[0]
        p, b = e.get("plan") or {}, e.get("bar") or {}
        ok = (close(p.get("trigger"), 78.16) and close(p.get("stop"), 78.44) and e.get("direction") == "short"
              and same_time(b.get("open_utc"), "2026-12-24T15:15:00Z") and same_time(b.get("close_utc"),
                                                                                     "2026-12-24T15:20:00Z")
              and same_time(e.get("detected_at"), "2026-12-24T15:21:09Z")
              and same_time(e.get("published_at"), "2026-12-24T15:21:19Z"))
        return (PASS if ok else FAIL), json.dumps({k: e.get(k) for k in ("plan", "bar", "detected_at",
                                                                          "published_at", "direction")})[:400]

    # A2 ─ NTZ after its card changed
    def a2(self):
        if not self.measured_only():
            return SKIP, f"expected values are the {MEASURED_DATE} ones"
        kw = dict(since=self.date, strategy="gajjala", symbol="NTZ", types="potential,aplus,stopped,potential_again")
        rows, _env, _n = self.pages("A2a", "list_signal_events", ("events",), **kw)
        rows2, _env2, _n2 = self.pages("A2b", "list_signal_events", ("events",), **kw)
        by = {}
        for e in rows:
            by.setdefault(e.get("type"), []).append(e)
        bad = []
        pot = (by.get("potential") or [None])[0] or {}
        if not (close((pot.get("plan") or {}).get("trigger"), 0.40) and close((pot.get("plan") or {}).get("stop"),
                                                                                0.393)):
            bad.append("potential plan")
        ap = next((e for e in by.get("aplus", []) if str((e.get("source") or {}).get("id", "")).startswith(
            "GG:2026-12-24|NTZ|reversal_squeeze")), None) or {}
        pl, bar = ap.get("plan") or {}, ap.get("bar") or {}
        if not (close(pl.get("trigger"), 0.40) and close(pl.get("stop"), 0.3819)
                and same_time(bar.get("open_utc"), "2026-12-24T16:00:00Z")
                and same_time(bar.get("close_utc"), "2026-12-24T16:05:00Z")
                and same_time(ap.get("detected_at"), "2026-12-24T16:06:01Z")):
            bad.append("aplus")
        st = (by.get("stopped") or [None])[0] or {}
        sp = st.get("plan") or {}
        if not (same_time((st.get("bar") or {}).get("close_utc"), "2026-12-24T16:25:00Z")
                and close(sp.get("trigger"), 0.40) and close(sp.get("stop"), 0.3819)
                and (st.get("invalidation") or {}).get("prior_event_id") == ap.get("event_id")):
            bad.append("stopped")
        again = [e for e in by.get("potential_again", [])
                 if parse_ts(e.get("detected_at")) and ET is not None
                 and parse_ts(e.get("detected_at")).astimezone(ET).strftime("%H:%M") == "13:11"]
        if not again or again[0].get("plan") is not None:
            bad.append("potential_again 13:11 ET with a null plan")
        if [e.get("event_id") for e in rows] != [e.get("event_id") for e in rows2]:
            bad.append("event_ids differ between two calls")
        return (FAIL, "; ".join(bad)) if bad else (PASS, f"{len(rows)} events, ids stable")

    # A3 ─ XERS breakouts
    def a3(self):
        rows, env, n = self.pages("A3", "get_breakout_history", ("breakouts",), symbol="XERS")
        data = env.get("data") or {}
        em = data.get("latest_emerging") or {}
        dg = xers_digest(rows, data.get("breakout_count"), data.get("window_bars"), data.get("last_close"),
                         em.get("pivot_price"))
        print("A3_DIGEST " + json.dumps(dg, sort_keys=True))
        if not self.measured_only():
            return SKIP, "markers printed as A3_DIGEST; expected values are the 2026-12-24 ones"
        upto = [b for b in rows if str(b.get("date"))[:10] <= "2026-11-05"]
        last = max(upto, key=lambda b: str(b.get("date")), default={})
        ok = (len(upto) == 11 and str(last.get("date"))[:10] == "2026-11-05" and close(last.get("close"), 13.08)
              and last.get("volume") == 12_599_275 and close(last.get("vol_ratio"), 4.53, 0.005))
        return (PASS if ok else FAIL), (f"{len(upto)} markers through 2026-11-05 over {n} page(s); compare "
                                        "A3_DIGEST with the --api-xers line")

    # A4 / A5 ─ the session block at a fixed clock
    def a4(self):
        from mcp_rs import fresh as F
        now = et_at("2026-12-24", 14, 56)
        bad = []
        for strat in ("gajjala", "luk"):
            ms = F.market_session(strat, now)
            if not (ms.get("half_day") is True and same_time(ms.get("regular_close_utc"), "2026-12-24T18:00:00Z")
                    and same_time(ms.get("extended_close_utc"), "2026-12-24T22:00:00Z")
                    and ms.get("phase") == "afterhours" and (ms.get("scanner_window") or {}).get("is_open") is True
                    and (ms.get("trade_window") or {}).get("is_open") is False):
                bad.append(f"{strat}: {json.dumps(ms)[:300]}")
        return (FAIL, "; ".join(bad)) if bad else (PASS, "half day 14:56 ET: afterhours, scanner open, entry closed")

    def a5(self):
        from mcp_rs import fresh as F
        now = et_at("2026-12-25", 11, 0)
        bad = []
        for strat in ("gajjala", "luk"):
            ms = F.market_session(strat, now)
            text = json.dumps(ms).lower()
            if not (ms.get("market_day") is False and ms.get("scanner_window") is None
                    and ms.get("trade_window") is None and ms.get("closed_reason")):
                bad.append(f"{strat}: {text[:300]}")
            if "no signal" in text:
                bad.append(f"{strat}: says 'no signal'")
        return (FAIL, "; ".join(bad)) if bad else (PASS, "holiday: both windows null with a reason")

    # A6 ─ ATCX, stale + illiquid
    def a6(self):
        if not self.measured_only():
            return SKIP, f"expected values are the {MEASURED_DATE} ones"
        env = self.call("A6", "get_entry_context", symbol="ATCX", strategy="gajjala")
        data = env.get("data") or {}
        states = [d["plan"].get("state") for d in walk(data.get("setups")) if isinstance(d.get("plan"), dict)]
        ev = self.call("A6e", "list_signal_events", since=self.date, strategy="gajjala", symbol="ATCX",
                       types="potential,potential_again,state_change")
        n_pot = sum(1 for e in rows_of(ev, "events") if e.get("type") in ("potential", "potential_again"))
        liq = data.get("liquidity") or {}
        cur = [d.get("bar_state") for d in walk(data) if d.get("bar_state") == "current"]
        bad = []
        if "zero_distance" not in states:
            bad.append(f"plan states {states}")
        if n_pot < 3:
            bad.append(f"potential events {n_pot} (want 3)")
        if liq.get("liquid") is not False:
            bad.append(f"liquid {liq.get('liquid')!r}")
        if cur:
            bad.append("a bar_state says current")
        return ((FAIL, "; ".join(bad)) if bad else
                (PASS, "zero_distance, 3 potentials, illiquid, never current; `behind` is proven by the frozen "
                       "unit fixture (a live run after the session reads `unknown` by rule 1)"))

    # A7 ─ Luk opening_range_high paged to the end
    def a7(self):
        rows, env, n = self.pages("A7", "list_setups", ("cards",), board="luk", sub="opening_range_high", limit=20)
        keys = [(c.get("symbol"), c.get("setup"), c.get("side")) for c in rows]
        total = page_of(env).get("total_n")
        live = self._luk_full_count("opening_range_high")
        bad = []
        if len(keys) != len(set(keys)):
            bad.append(f"{len(keys) - len(set(keys))} duplicate card(s)")
        if total != len(keys):
            bad.append(f"union {len(keys)} != total_n {total}")
        if live is not None and live != total:
            bad.append(f"total_n {total} != LT.build(limit_max=2000) {live}")
        if bad:
            return FAIL, "; ".join(bad)
        tail = "" if (total or 0) > 80 else " (≤ 80 today: the 200-card fixture test is the proof)"
        return PASS, f"{len(keys)} cards over {n} page(s), no duplicate{tail}"

    def _luk_full_count(self, sub: str):
        from chart_maps.luk import tab as LT
        from mcp_rs import db as D
        from mcp_rs import tools as T
        rlog = D.ReadLog()
        rdb = T.runtime().accessor().read_db()
        rdb.bind(rlog)
        try:
            store = D.read_store_luk(rdb, rlog)
            payload = LT.build(sub, limit=2000, limit_max=2000, store=store, owner=False, gg5_store=None)
        finally:
            rdb.unbind()
        return len(payload.get("tiles") or [])

    # A8 ─ every event since 12-21, paged, against an independent count
    def a8(self):
        since = "2026-12-21"
        all_rows, _e1, n1 = self.pages("A8all", "list_signal_events", ("events",), since=since, strategy="all",
                                       types=",".join(ALL_TYPES), limit=20)
        def_rows, _e2, n2 = self.pages("A8def", "list_signal_events", ("events",), since=since, strategy="all",
                                       limit=20)
        ids_all = [e.get("event_id") for e in all_rows]
        ids_def = [e.get("event_id") for e in def_rows]
        bad = []
        if len(ids_all) != len(set(ids_all)) or len(ids_def) != len(set(ids_def)):
            bad.append("duplicate event_id")
        extra = set(ids_all) - set(ids_def)
        if not set(ids_def) <= set(ids_all):
            bad.append("default set is not inside the all-types set")
        hidden = {e.get("event_id") for e in all_rows if e.get("type") in HIDDEN_BY_DEFAULT}
        if extra != hidden:
            bad.append(f"all - default = {len(extra)} but hidden types = {len(hidden)}")
        want = independent_event_count(self._rdb(), parse_ts(et_at(since, 0, 0)), parse_ts(datetime.now(
            timezone.utc)))
        if want is not None and want != len(set(ids_all)):
            bad.append(f"union {len(set(ids_all))} != independent count {want}")
        return ((FAIL, "; ".join(bad)) if bad else
                (PASS, f"all types {len(ids_all)} ({n1} pages), default {len(ids_def)} ({n2} pages) = count {want}"))

    def _rdb(self):
        from mcp_rs import db as D
        from mcp_rs import tools as T
        rdb = T.runtime().accessor().read_db()
        rdb.bind(D.ReadLog())
        return rdb

    # A9 / A10 ─ every served sub, track record both sides, a ticker; then the sizes of every reply
    def a9(self):
        from mcp_rs import tools as T
        for board in ("gajjala", "luk"):
            for sub in T.served_subs(board):
                self.call(f"A9 {board}/{sub}", "list_setups", board=board, sub=sub, limit=5)
        for side in ("long", "short"):
            self.call(f"A9 luk/track_record/{side}", "list_setups", board="luk", sub="track_record", side=side,
                      limit=5)
        self.call("A9 ticker XERS", "get_ticker_context", symbol="XERS")
        bad = []
        for label, env in self.replies:
            if not label.startswith("A9"):
                continue
            st = env.get("status")
            if st in ("fault", "partial", "unavailable") or refusal_notes(env):
                bad.append(f"{label}: {st} {refusal_notes(env)[:1]}")
        return (FAIL, "; ".join(bad)[:600]) if bad else (PASS, "0 stray, 0 refused, 0 faults, 0 egress")

    def a10(self):
        from mcp_rs import server as S
        worst, bad = 0, []
        for label, env in self.replies:
            res = S.result_of(env)
            body = json.dumps({"jsonrpc": "2.0", "id": 1,
                               "result": json.loads(res.model_dump_json(by_alias=True, exclude_none=True))})
            n = len(body.encode("utf-8"))
            worst = max(worst, n)
            if n > BODY_CAP:
                bad.append(f"{label} {n} B")
        return (FAIL, "; ".join(bad)[:600]) if bad else (PASS, f"{len(self.replies)} replies, largest {worst} B")

    # A11 ─ Dual Momentum against the page's stored list
    def a11(self):
        rows, env, _n = self.pages("A11", "list_board", ("rows", "cards"), board="dual_momentum", limit=20)
        peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0     # Linux: KB
        mem = self._rdb()["chart_maps_membership"].find_one({"_id": "dual_momentum"},
                                                             projection={"symbols": 1, "source_as_of": 1})
        if peak_mb >= PEAK_MB:
            return FAIL, f"peak {peak_mb:.0f} MB"
        data = env.get("data") or {}
        scan_at = data.get("scan_generated_at") or (env.get("freshness") or {}).get("scan_generated_at")
        stored_at = (mem or {}).get("source_as_of")
        if parse_ts(stored_at) is None or parse_ts(stored_at) != parse_ts(scan_at):
            return SKIP, (f"the stored list ({stored_at}) and this read ({scan_at}) do not name the same scan; "
                          f"peak {peak_mb:.0f} MB")
        got = [r.get("symbol") for r in rows][:80]
        want = list(mem.get("symbols") or [])[:80]
        return ((PASS, f"top 80 in the same order; peak {peak_mb:.0f} MB") if got == want else
                (FAIL, f"order differs at {next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), -1)}"))

    # A12 ─ Stock Fessor
    def a12(self):
        env = self.call("A12", "list_board", board="stockfessor")
        return (PASS if env.get("status") == "no_data" else FAIL), f"status {env.get('status')}"

    # A13 ─ coverage sums on the three boards
    def a13(self):
        from chart_maps.luk import constants as LC
        from mcp_rs import tools as T
        bad, seen = [], 0
        for board, sub in (("gajjala", T.default_sub("gajjala")), ("luk", T.default_sub("luk")),
                           ("luk", LC.LUK_SHORT_SUB)):
            env = self.call(f"A13 {board}/{sub}", "list_setups", board=board, sub=sub, limit=1)
            cov = env.get("coverage") or {}
            u, s, un = cov.get("universe_n"), cov.get("screened_n"), cov.get("unscreened_n")
            if None in (u, s, un):
                continue
            seen += 1
            if u != s + un and cov.get("coverage_known") is not False:
                bad.append(f"{board}/{sub}: {u} != {s} + {un}")
        if bad:
            return FAIL, "; ".join(bad)
        return (PASS, "universe = screened + unscreened") if seen == 3 else (
            SKIP, f"{3 - seen} board(s) served null coverage (pass doc of another session)")

    # A14 ─ an earlier day's partial bar
    def a14(self):
        from catalysts.medical.reaction import rth_close_time
        from chart_maps.luk import constants as LC
        from sepa import prices as P
        today = self.date
        found = None
        for d in self._rdb()["price_cache"].find({}, projection={"symbol": 1, "cached_at": 1, "bars": {"$slice": -1}},
                                                  sort=[("symbol", 1)]):
            bars = d.get("bars") or []
            ca = d.get("cached_at")
            if not bars or not isinstance(ca, (int, float)) or ca <= 0:
                continue
            day = P._stored_day(bars[-1])
            if not day or day >= today:
                continue
            dd = datetime.strptime(day, "%Y-%m-%d").date()
            cl = datetime.combine(dd, rth_close_time(dd), tzinfo=ET)             # 13:00 ET on a half day
            if ca < cl.timestamp() + float(LC.LUK_DAILY_TRUST_AFTER_SEC):
                found = (d.get("symbol"), day)
                break
        if found is None:
            return SKIP, "no earlier-day partial bar left today: the unit test is the proof"
        sym, day = found
        tc = self.call("A14 ticker", "get_ticker_context", symbol=sym)
        bh = self.call("A14 breakouts", "get_breakout_history", symbol=sym)
        partial = [d for d in walk(tc.get("data")) if d.get("partial") is True]
        closed_on_day = [d for d in walk(tc.get("data")) if "closed_basis" in d
                         and str(d.get("date") or d.get("t") or "")[:10] == day]
        bad = []
        if not partial:
            bad.append("no partial bar flagged")
        if closed_on_day:
            bad.append("that day is served as the last closed bar")
        if (bh.get("data") or {}).get("last_bar_partial") is not True:
            bad.append("breakouts last_bar_partial is not true")
        return (FAIL, f"{sym} {day}: " + "; ".join(bad)) if bad else (PASS, f"{sym} {day}: partial, never closed")

    # A15 ─ a cache miss in the MCP runtime
    def a15(self):
        from mcp_rs import db as D
        from mcp_rs import tools as T
        from sepa import prices as P
        rlog = D.ReadLog()
        rdb = T.runtime().accessor().read_db()
        rdb.bind(rlog)
        try:
            got = P.load_prices("ZZZZ")
        finally:
            rdb.unbind()
        n_eg, n_ref = len(getattr(rlog, "egress", []) or []), len(rlog.refused)
        ok = got is None and n_eg == 1 and n_ref == 0
        return (PASS if ok else FAIL), f"result {'None' if got is None else type(got).__name__}, egress {n_eg}, " \
                                       f"refused {n_ref}"


def independent_event_count(rdb, floor: datetime, now: datetime):
    """The number of events of ALL nine types with sort clock K in [floor, now], counted straight from the
    collections by the spec §2.2 table (one row / one path entry = one event; no classification needed when every
    type is asked for). K = published (claimed_at) else detected (at); potentials: first_seen; path entries: their
    `at`; Luk exits: graded_at. None when a collection cannot be read."""
    def k_ok(v):
        t = parse_ts(v)
        return t is not None and floor <= t <= now

    n = 0
    for coll, prefixes in (("gajjala_alerts", ("GG:", "SHADOW:GG:")), ("luk_alerts", None), ("luk_short_alerts", None)):
        for d in rdb[coll].find({}, projection={"_id": 1, "at": 1, "claimed_at": 1}):
            _id = str(d.get("_id"))
            if prefixes is not None and not _id.startswith(prefixes):
                continue
            if coll == "luk_alerts" and "#" in _id and not _id.endswith("#late"):
                continue
            if k_ok(d.get("claimed_at") or d.get("at")):
                n += 1
    for d in rdb["luk_ledger"].find({}, projection={"walk": 1, "graded_at": 1}):
        if isinstance(d.get("walk"), dict) and d["walk"].get("exit") and k_ok(d.get("graded_at")):
            n += 1
    for d in rdb["gajjala_potentials"].find({}, projection={"first_seen": 1, "state_path": 1}):
        if k_ok(d.get("first_seen")):
            n += 1
        for e in (d.get("state_path") or [])[1:]:
            if isinstance(e, dict) and k_ok(e.get("at")):
                n += 1
    return n


def api_xers() -> int:
    """The A3 twin, in the api container: the app's own function behind the Breakouts tab."""
    from sepa import breakout as B
    h = B.history_for_symbol("XERS")
    em = h.get("emerging") or {}
    dg = xers_digest(h.get("breakouts"), h.get("breakout_count"), h.get("window_bars"), h.get("last_close"),
                     em.get("pivot_price") if isinstance(em, dict) else None)
    print("A3_DIGEST " + json.dumps(dg, sort_keys=True))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="mcp_ctx_acceptance")
    ap.add_argument("--date", default=MEASURED_DATE, help="the session the checks read (YYYY-MM-DD)")
    ap.add_argument("--api-xers", action="store_true", help="print the A3 digest from the app's own function")
    a = ap.parse_args(argv)
    try:
        datetime.strptime(a.date, "%Y-%m-%d")
    except ValueError:
        ap.error("--date must be YYYY-MM-DD")
    if a.api_xers:
        return api_xers()
    from mcp_rs import server as S
    S.prepare_runtime()
    run = Run(a.date)
    for name in ("a1", "a2", "a3", "a4", "a5", "a6", "a7", "a8", "a9", "a11", "a12", "a13", "a14", "a15", "a10"):
        run.check(name.upper(), getattr(run, name))
    return report(run.results)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
