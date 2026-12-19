"""🆕 New Stage 2 — READ-ONLY probe of the rule on real bars (2026-12-18).

SELF-CONTAINED: the api / cron image runs origin/main, where sepa/stage_turn.py
does not exist yet, so this file carries its OWN copy of the two numbers and of
the walk. tests/test_stage_turn_2026_12_18.py pins that copy equal to
sepa.stage_turn (same numbers, same (status, turn) on every scripted sequence,
300 random ones and two synthetic frames).

Reads only: scanner.load_latest() (a private parse of latest.json), prices.bulk_cached_frames
(one Mongo find per 300 names, never a fetch, never a write) and history._get_db()
finds on scan_runs / candidate_snapshots. Writes nothing.

Prints: the Stage-2 count; new / old / unknown; new by from_stage; volume-only;
slipped-out-after-the-turn and came-back-on-the-last-bar counts; the sessions_ago
and path-length distributions and the longest path; the window x sessions-out
table; the same rule as of each of the last 11 sessions; the stored-vs-bars
comparison (verdicts, the flagged names, every read the walk consumed, and every
analyzed name x 20 sessions by date); single-thread seconds, read counts, and the
wall-clock under ThreadPoolExecutor(scanner._SCAN_WORKERS).

Run from the worktree root, in a THROWAWAY container —
never inside the live api container, never during 09:30-16:00 ET:

    docker run --rm -i --name verify-stage-turn --cpus 2 --network cheetah-market-app_default -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York -v cheetah-market-app_cheetah-scans:/root/.cheetah:ro -w /app cheetah-api:latest python - < backend/scripts/stage_turn_probe.py
"""
from __future__ import annotations

import collections
import time

import pandas as pd

# Own copy of sepa/stage_turn.py's numbers (pinned equal by the repo test).
NEW_STAGE2_WINDOW_SESSIONS = 10
NEW_STAGE2_MIN_SESSIONS_OUT = 10
STAGE_MIN_BARS = 221

CALLS = collections.Counter()


def rule() -> dict:
    return {
        "window_sessions": max(0, int(NEW_STAGE2_WINDOW_SESSIONS)),
        "min_sessions_out": max(1, int(NEW_STAGE2_MIN_SESSIONS_OUT)),
    }


def read(df, k):
    """Own copy of stage_turn.stage_as_of: (stage, volume_downgrade) or None."""
    from sepa import stage, volume
    try:
        n = len(df) - int(k)
        if n < STAGE_MIN_BARS:
            return None
        sub = df.iloc[:n]
        CALLS["geometry"] += 1
        g = stage.classify(sub)
        if g is None:
            return None
        if g["stage"] != 2:
            return (int(g["stage"]), False)
        CALLS["volume"] += 1
        full = stage.classify(sub, vol=volume.analyze(sub))
        if full is None:
            return None
        return (int(full["stage"]), bool(full.get("volume_disagreement")))
    except Exception:
        return None


def days_of(df):
    from sepa import prices
    try:
        if not isinstance(df.index, pd.DatetimeIndex):
            return None
        return [str(d.date()) for d in prices._day_index(df)]
    except Exception:
        return None


def walk_get(get, days_fn, window, min_out):
    """The walk on a reader get(k) (k >= 1); get(0) is the scan's Stage 2."""
    memo = {0: (2, False)}

    def s(k):
        if k not in memo:
            try:
                v = get(k)
            except Exception:
                v = None
            memo[k] = v
        return memo[k]

    e = 0
    back_in = None
    while e <= window:
        b = s(e + 1)
        if b is None:
            return ("unknown", None)
        if b[0] == 2:
            e += 1
            continue
        if back_in is None:
            back_in = e
        j = e + 1
        seen = []
        vol_only = True
        broke = False
        while j <= e + min_out:
            rd = s(j)
            if rd is None:
                return ("unknown", None)
            if rd[0] == 2:
                broke = True
                break
            seen.append(int(rd[0]))
            vol_only = vol_only and bool(rd[1])
            j += 1
        if not broke:
            days = days_fn()
            if days is None or len(days) < e + 1:
                return ("unknown", None)
            path = []
            for st in reversed(seen):
                if not path or path[-1] != st:
                    path.append(int(st))
            return ("new", {
                "from_stage": int(b[0]),
                "entered_date": days[-1 - e],
                "sessions_ago": int(e),
                "back_in_sessions_ago": int(back_in),
                "back_in_date": days[-1 - back_in],
                "as_of": days[-1],
                "path": path,
                "from_volume_only": bool(vol_only),
                "stage2_sessions": int(sum(1 for k in range(0, e + 1) if memo[k][0] == 2)),
            })
        e = j
    return ("old", None)


def walk(df, stg, *, window=None, min_out=None, reader=None, shift=0):
    """(status, turn) — the same contract as sepa.stage_turn.walk. `shift` re-reads the
    rule as of `shift` sessions before the frame's last bar (the census)."""
    if not isinstance(stg, dict) or stg.get("stage") != 2:
        return ("not_stage2", None)
    r = rule()
    window = r["window_sessions"] if window is None else max(0, int(window))
    min_out = r["min_sessions_out"] if min_out is None else max(1, int(min_out))
    rd = reader or read

    def days_fn():
        d = days_of(df)
        return None if d is None else (d[:len(d) - shift] if shift else d)

    return walk_get(lambda k: rd(df, k + shift), days_fn, window, min_out)


def main():
    from concurrent.futures import ThreadPoolExecutor
    from sepa import scanner, prices, history

    S2 = {"stage": 2}
    latest = scanner.load_latest() or {}
    allr = latest.get("all_results") or []
    rowmap = {r["symbol"]: r for r in allr}
    cand = {r["symbol"] for r in (latest.get("candidates") or [])}
    cur = {r["symbol"]: (r.get("stage") or {}).get("stage") for r in allr}
    syms = sorted(cur)
    frames = {}
    for i in range(0, len(syms), 300):
        frames.update(prices.bulk_cached_frames(syms[i:i + 300]))
    print("generated_at", latest.get("generated_at"), "| rows", len(allr), "| frames", len(frames),
          "| rule", rule())

    s2 = [s for s in syms if cur[s] == 2 and s in frames]
    print("Stage 2 now (scan stage, frame cached):", len(s2))

    # -- the shipped rule, single thread, with read counts
    cache = collections.defaultdict(dict)        # sym -> {k: read}; one read per (sym, k) for the whole probe
    memos = {}                                   # sym -> {k: read} the SHIPPED walk consumed

    def memo_reader(sym):
        m = cache[sym]

        def rd(df, k):
            if k not in m:
                m[k] = read(df, k)
            return m[k]
        return rd

    def recording_reader(sym):
        inner = memo_reader(sym)
        used = memos.setdefault(sym, {})

        def rd(df, k):
            used[k] = inner(df, k)
            return used[k]
        return rd

    CALLS.clear()
    t = time.perf_counter()
    res = {s: walk(frames[s], S2, reader=recording_reader(s)) for s in s2}
    dt = time.perf_counter() - t
    print("single-thread %.2f s over %d Stage-2 names | geometry reads %d | volume.analyze reads %d"
          % (dt, len(s2), CALLS["geometry"], CALLS["volume"]))
    t = time.perf_counter()
    for s in syms:
        if s in frames:
            walk(frames[s], {"stage": cur[s]})
    print("   over ALL %d analyzed rows: %.2f s" % (len(syms), time.perf_counter() - t))

    st = collections.Counter(v[0] for v in res.values())
    print("status:", dict(st))
    new = {s: v[1] for s, v in res.items() if v[0] == "new"}
    print("new by from_stage:", dict(sorted(collections.Counter(r["from_stage"] for r in new.values()).items())))
    print("volume-only:", sum(1 for r in new.values() if r["from_volume_only"]))
    print("in candidates:", sum(1 for s in new if s in cand), "| is_buyable:",
          sum(1 for s in new if rowmap[s].get("is_buyable")),
          "| rs_rank < 70 or null:", sum(1 for s in new if (rowmap[s].get("rs_rank") or 0) < 70))
    slipped = [s for s, r in new.items() if r["back_in_sessions_ago"] < r["sessions_ago"]]
    back_last = [s for s in slipped if new[s]["back_in_sessions_ago"] == 0]
    prev_differs = [s for s in back_last if (memos[s].get(1) or (None,))[0] != new[s]["from_stage"]]
    print("slipped out after the dated turn:", len(slipped), "| came back on the last bar:", len(back_last),
          "| of those, the stage they left differs from from_stage:", len(prev_differs))
    print("sessions_ago:", sorted(collections.Counter(r["sessions_ago"] for r in new.values()).items()))
    print("path length:", sorted(collections.Counter(len(r["path"]) for r in new.values()).items()))
    if new:
        lp = max(new.items(), key=lambda kv: (len(kv[1]["path"]), kv[0]))
        print("longest path among the new:", lp[0], lp[1]["path"])
    mx, ex = 0, None
    for s in syms:
        df = frames.get(s)
        if df is None:
            continue
        rd = memo_reader(s)
        seq = [(rd(df, k) or (None,))[0] for k in range(1, NEW_STAGE2_WINDOW_SESSIONS + NEW_STAGE2_MIN_SESSIONS_OUT + 1)]
        for a in range(0, len(seq) - NEW_STAGE2_MIN_SESSIONS_OUT + 1):
            w = seq[a:a + NEW_STAGE2_MIN_SESSIONS_OUT]
            if None in w or 2 in w:
                continue
            p = []
            for x in reversed(w):
                if not p or p[-1] != x:
                    p.append(x)
            if len(p) > mx:
                mx, ex = len(p), (s, p)
    print("longest collapsed path in ANY sessions-out stretch, every analyzed name:", mx, ex)

    # -- window x sessions-out
    print("--- window N x sessions-out M: names flagged (in candidates)")
    for n_, m_ in [(10, 1), (10, 2), (10, 3), (10, 5), (10, 10), (5, 5), (5, 10), (15, 10), (20, 10)]:
        flagged = [s for s in s2 if walk(frames[s], S2, window=n_, min_out=m_, reader=memo_reader(s))[0] == "new"]
        print("N=%2d M=%2d  %3d (%d)" % (n_, m_, len(flagged), sum(1 for s in flagged if s in cand)))

    # -- the same rule as of each of the last 11 sessions (names whose frame ends on the latest date)
    last = collections.Counter(days_of(frames[s])[-1] for s in syms if s in frames and days_of(frames[s]))
    ref_day = max(last) if last else None
    full = [s for s in syms if s in frames and (days_of(frames[s]) or [None])[-1] == ref_day]
    ref = days_of(frames[full[0]]) if full else []
    shared = {s: memo_reader(s) for s in full}
    print("--- the rule as of each of the last 11 sessions (frames ending %s, %d names)" % (ref_day, len(full)))
    print("session     stage2  new  share  turned-that-day  volume-only  came-back-that-day")
    for sh in range(0, 11):
        n2 = nn = t0 = vo = back = 0
        for s in full:
            c = shared[s](frames[s], sh) if sh else (2, False) if cur.get(s) == 2 else (cur.get(s), False)
            if c is None or c[0] != 2:
                continue
            n2 += 1
            stt, d = walk(frames[s], S2, reader=shared[s], shift=sh)
            if stt == "new":
                nn += 1
                t0 += d["sessions_ago"] == 0
                vo += d["from_volume_only"]
                back += d["back_in_sessions_ago"] == 0 and d["sessions_ago"] > 0
        print("%s %6d %4d %5.0f%% %10d %12d %12d" % (ref[-1 - sh] if len(ref) > sh else "?", n2, nn,
                                                     100.0 * nn / max(n2, 1), t0, vo, back))

    # -- stored history (last run of each date) vs the bars
    db = history._get_db()
    runs = list(db.scan_runs.find({}, {"generated_at": 1, "date_et": 1}).sort("generated_at", 1))
    by_date = {}
    for r in runs:
        by_date[r.get("date_et")] = r
    scache = {}

    def stored(date):
        if date not in scache:
            run = by_date.get(date)
            scache[date] = {} if not run else {
                d["symbol"]: d.get("stage") for d in db.candidate_snapshots.find(
                    {"scan_run_id": run["_id"], "symbol": {"$in": s2}}, {"symbol": 1, "stage": 1})}
        return scache[date]

    ag = di = mi = 0
    verdict = collections.Counter()
    flagged = collections.Counter()
    for s in s2:
        days = days_of(frames[s]) or []
        for k, v in memos[s].items():
            if v is None or k >= len(days):
                continue
            sv = stored(days[-1 - k]).get(s)
            if sv is None:
                mi += 1
            elif sv == v[0]:
                ag += 1
            else:
                di += 1

        def sread(df, k, days=days, s=s):
            if k >= len(days):
                return None
            sv = stored(days[-1 - k]).get(s)
            return None if sv is None else (int(sv), False)
        a = walk(frames[s], S2, reader=sread)[0]
        b = res[s][0]
        if a == b:
            verdict["equal"] += 1
        elif "unknown" in (a, b):
            verdict["undecidable"] += 1
        else:
            verdict["contradicted"] += 1
        if b == "new":
            flagged["confirmed" if a == "new" else "undecidable" if a == "unknown" else "contradicted"] += 1
    print("stored vs bars — verdicts of %d Stage-2 names:" % len(s2), dict(verdict))
    print("stored vs bars — the %d flagged:" % len(new), dict(flagged))
    print("stored vs bars — reads the walk consumed: agree %d | disagree %d | no stored row %d" % (ag, di, mi))

    tot = collections.Counter()
    dis = collections.Counter()
    for k in range(1, 21):
        if len(ref) <= k:
            break
        d = ref[-1 - k]
        run = by_date.get(d)
        if not run:
            continue
        stv = {x["symbol"]: x.get("stage") for x in db.candidate_snapshots.find(
            {"scan_run_id": run["_id"]}, {"symbol": 1, "stage": 1})}
        for s, sv in stv.items():
            df = frames.get(s)
            days = days_of(df) if df is not None else None
            if sv is None or not days or days[-1] != ref_day or len(days) <= k or days[-1 - k] != d:
                continue
            bv = memo_reader(s)(df, k)
            if bv is None:
                continue
            tot[d] += 1
            dis[d] += bv[0] != sv
    print("every analyzed name x 20 sessions, stored last-run-of-day stage vs the re-read:")
    for d in sorted(tot):
        print("  %s %5d %4d %.1f%%" % (d, tot[d], dis[d], 100.0 * dis[d] / tot[d]))
    if tot:
        print("  total %d reads, %d differ (%.2f%%)" % (sum(tot.values()), sum(dis.values()),
                                                       100.0 * sum(dis.values()) / sum(tot.values())))

    # -- wall-clock under the scan's pool
    def one(s):
        return walk(frames[s], S2)[0]
    t = time.perf_counter()
    with ThreadPoolExecutor(max_workers=scanner._SCAN_WORKERS) as ex_:
        list(ex_.map(one, s2))
    print("wall-clock under ThreadPoolExecutor(%d): %.2f s" % (scanner._SCAN_WORKERS, time.perf_counter() - t))


if __name__ == "__main__":
    main()
