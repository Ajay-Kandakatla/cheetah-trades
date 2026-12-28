"""🥇 Luk short research — a read-only run over the stored short claims (spec §3.7, 2026-12-27). UNMEASURED.

    PYTHONPATH=/app python scripts/luk_short_research.py --span all --json OUT.json --md OUT.md
    PYTHONPATH=/app python scripts/luk_short_research.py --from-frozen DIR --md OUT.md
    PYTHONPATH=/app python scripts/luk_short_research.py --freeze DIR

It reads Mongo (or a frozen folder) through a handle that refuses every write, never fetches, and writes only the files
named. `--freeze` copies the inputs a later run needs into an EMPTY folder (<collection>.jsonl + MANIFEST.json): the
stored reads expire after two weeks, and on a half day the 5-minute tile is all there is. A frozen run uses the time the
folder was made as its clock. The files hold vendor bars and ledger rows and this repo is public, so an output path
inside a git work tree is refused.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import sys
from datetime import date, datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Optional

from chart_maps.luk import constants as LC
from chart_maps.luk import ledger as LL
from chart_maps.luk import store as LS
from chart_maps.luk import weekly_params as WP
from chart_maps.luk.short_research import inputs as IN
from chart_maps.luk.short_research import params as SP
from chart_maps.luk.short_research import pipeline as PL

APP = Path(__file__).resolve().parents[1]
CELL_LABELS = {"today": "Current rule", "liquid_only": "$100M a day only", "context": "Fits the context",
               "any_volume": "Fits, any volume", "rejected": "Rejected",
               "unknown": "Not known", "base_replay": "Current rule, replayed", "exit": "Exit only", "both": "Both"}
DIFF_LABELS = {"diff_exit": "Exit: variant less the current rule, replayed", "diff_context": "Context: fits less rejected",
               "diff_beyond_liquid": "Context beyond the volume cut", "diff_both": "Both less the current rule, replayed"}
NOT_PROOF = "Illustration, not proof. After assumed costs; spread not included."


# ── where a file may go ──────────────────────────────────────────────────────────────────────────────────────────
def in_work_tree(path) -> bool:
    """Inside a git work tree (a `.git` folder or file in it or above it), or inside the app folder itself — a container
    mounts the app without its `.git`."""
    p = Path(path).expanduser().resolve()
    return any((q / ".git").exists() or q == APP for q in (p, *p.parents))


def _outside(path: Optional[str]) -> Optional[Path]:
    if path is None:
        return None
    if in_work_tree(path):
        raise SystemExit("refused: %s is inside a git work tree" % path)
    return Path(path).expanduser().resolve()


# ── the source ───────────────────────────────────────────────────────────────────────────────────────────────────
def live_db():
    """The app's Mongo, on the read-only user when one is set. No index is created."""
    from pymongo import MongoClient
    from mcp_rs import db as MD
    return MongoClient(MD.effective_url(), **dict(MD.CLIENT_KWARGS, appname="luk-short-research"))[MD.db_name()]


@contextlib.contextmanager
def price_reads_through(ro):
    """`sepa.prices` reads its cache through `ro` inside the block, so it opens no client and builds no index."""
    from sepa import prices
    had = prices._mongo_coll, prices._mongo_disabled
    prices._mongo_coll, prices._mongo_disabled = ro[IN.PRICES], False
    try:
        yield
    finally:
        prices._mongo_coll, prices._mongo_disabled = had


# ── freeze ───────────────────────────────────────────────────────────────────────────────────────────────────────
def freeze_queries(ro, now: datetime) -> dict:
    """{collection: query} — every short claim, and for its names the sessions from the first claim to today."""
    from rotation.tracker import SECTOR_ETF
    rows = ro[LS.SHORT_ALERTS].find({})
    names = sorted({str(d["symbol"]).upper() for d in rows if d.get("symbol")})
    first = min((str(d["date"]) for d in rows if d.get("date")), default=None)
    today = now.astimezone(LL.ET).date()
    days = [d.isoformat() for d in LL.record_sessions(today) if first and d.isoformat() >= first]
    etfs = sorted(set(SECTOR_ETF.values()) | set(LC.LUK_SHORT_ETFS_HIS) | {WP.LUK_WK_BENCH})
    return {LS.SHORT_ALERTS: {}, LS.LEDGER: {"setup": {"$in": list(LC.LUK_SHORT_SETUPS)}},
            LS.SHORT_READS: {"date": {"$in": days}}, LS.DAILY: {"date": {"$in": days}, "symbol": {"$in": names + etfs}},
            IN.PRICES: {"symbol": {"$in": sorted(set(names + etfs))}},
            IN.MINUTES: {"symbol": {"$in": names}, "date": {"$in": days}}, IN.EARNINGS: {"_id": {"$in": names}},
            IN.COMPANIES: {"symbol": {"$in": names}}, IN.SPLITS: {"_id": {"$in": names}},
            IN.CONTEXTS: {"date": {"$in": days}}}


def freeze(ro, folder: Path, now: datetime) -> dict:
    """Write the folder; refused unless it is empty (the originals may be gone by now). -> the manifest."""
    from bson import json_util
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit("refused: %s is not empty" % folder)
    folder.mkdir(parents=True, exist_ok=True)
    man = {"made_at": now.astimezone(timezone.utc).isoformat(), "collections": {}}
    for name, query in freeze_queries(ro, now).items():
        docs = sorted(ro[name].find(query), key=lambda d: str(d.get("_id")))
        body = "".join(json_util.dumps(d, sort_keys=True) + "\n" for d in docs).encode("utf-8")
        (folder / IN.FILE.format(name=name)).write_bytes(body)
        man["collections"][name] = {"query": json_util.dumps(query), "count": len(docs),
                                    "sha256": hashlib.sha256(body).hexdigest()}
    (folder / IN.MANIFEST).write_text(json.dumps(man, indent=1), encoding="utf-8")
    return man


# ── the report ───────────────────────────────────────────────────────────────────────────────────────────────────
def plain(o):
    """JSON-ready: dates → ISO text, a Fraction or numpy number → a number, NaN / inf → null."""
    if isinstance(o, dict):
        return {str(k): plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [plain(v) for v in o]
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, Fraction):
        return float(o)
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):
        o = o.item()
    return None if isinstance(o, float) and not math.isfinite(o) else o


def _r(v) -> str:
    return "—" if v is None else f"{v:+.4f}"


def _pct(v) -> str:
    return "—" if v is None else f"{v:.1f}"


def _cells_md(t: dict) -> list:
    out = []
    for title, block in (("As the ledger graded it", "ledger"), ("Same bars, replayed", "replay")):
        out += [f"**{title}**", "", "| line | n | closed | mean R | after costs | win % | stop % | open | with open, mean R | n |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        out += [f"| {CELL_LABELS[c['key']]} | {c['n']} | {c['n_closed']} | {_r(c['mean'])} | {_r(c['after_mean'])} | "
                f"{_pct(c['win_pct'])} | {_pct(c['stop_pct'])} | {c['n_open']} | {_r(c['marked_mean'])} | {c['n_marked']} |"
                for c in t[block].values()] + [""]
    for key, label in DIFF_LABELS.items():
        d = t[key]
        rng = f"{_r(d['lo'])} to {_r(d['hi'])}" if d["lo"] is not None else \
            f"too few days: {d['n_dates']} of {SP.CMP_MIN_DATES}" if d["n_dates"] < SP.CMP_MIN_DATES else "no range"
        n, closed_n = (f"{a[0]} against {a[1]}" if a else f"over {k}" for a, k in ((d["arms"], d["n"]),
                                                                                 (d["closed_arms"], d["closed_n"])))
        acted = "" if d["n_acted"] is None else f"; an early cover filled on {d['n_acted']}"
        out.append(f"- {label}: {_r(d['mean'])}R {n} ({rng}){acted}; closed only {_r(d['closed_mean'])}R {closed_n}, "
                   f"{d['n_base_open']} still open left out, {d['n_blind']} not seen to the end, {d['n_unseen']} not seen")
    return out + [f"- counts: {json.dumps(plain(t['counts']))}", f"- placebo: {json.dumps(plain(t['placebo']))}",
                  f"- {t['note'] or 'enough days'}", ""]


def markdown(rep: dict) -> str:
    c, cmp_ = rep["ledger_counts"], rep["compare"]
    out = ["# Luk short research", "", f"As of {rep['as_of']} · span {rep['span']} · context {rep['fingerprints']['context']}"
           f" · exit {rep['fingerprints']['exit']}", "", NOT_PROOF, "",
           f"Ledger: {c['n']} recorded, {c['filled']} filled, {c['stopped']} stopped, {c['ema9_exits']} EMA exit, "
           f"{c['open']} open, {c['no_entry']} no entry, mean {_r(c['mean_r_closed'])}R",
           f"Context counts from: {cmp_['context_from'] or 'not counting yet, the recorder is off'}", ""]
    for part in PL.CP.PARTS:
        for key, t in cmp_[part].items():
            label = next(v[1] for v in SP.EXIT_VARIANTS if v[0] == key)
            out += [f"## {part}: {label}" + (" (primary)" if key == SP.EXIT_PRIMARY else ""), ""] + _cells_md(t)
        out += [f"### {part}: failures per context rule", "", "| rule | asked | failed | not known | only this one |",
                "|---|---|---|---|---|"]
        out += [f"| {x['label']} | {x['n']} | {x['failed']} | {x['unknown']} | {x['only_failed']} |"
                for x in cmp_["by_rule"][part]] + [""]
    out += ["## Replay against the ledger", "", "| claim | ledger | R | replay | R | why |", "|---|---|---|---|---|---|"]
    out += [f"| {x['id']} | {x['ledger_state']} | {_r(x['ledger_r'])} | {x['replay_state']} | {_r(x['replay_r'])} | "
            f"{x['why']}{' (' + x['replay_why'] + ')' if x['replay_state'] == 'not_observable' else ''} |"
            for x in rep["parity"] if x["why"]]
    out += ["", "## Verdicts", ""] + [f"- {r['id']}: {(r['context'] or {}).get('verdict_text', 'no context')}" for r in rep["rows"]]
    out += ["", f"Screens: {', '.join(s['symbol'] + ' ' + s['verdict'] for s in rep['screen']) or 'none'}",
            f"Errors: {json.dumps(rep['errors'])}", ""]
    return "\n".join(out)


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="Luk short research, read-only")
    ap.add_argument("--span", default=PL.SPAN_ALL, choices=LC.LUK_LEDGER_SPANS)
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--freeze", metavar="DIR")
    ap.add_argument("--from-frozen", metavar="DIR")
    a = ap.parse_args(argv)
    if a.freeze and a.from_frozen:
        ap.error("--freeze reads the live store; it does not go with --from-frozen")
    to_json, to_md, to_dir = _outside(a.json), _outside(a.md), _outside(a.freeze)
    now = datetime.now(timezone.utc)
    if a.from_frozen:
        db = IN.FrozenDb(a.from_frozen)
        now = db.made_at
        if now is None:
            raise SystemExit("refused: %s has no %s with made_at" % (a.from_frozen, IN.MANIFEST))
    else:
        db = live_db()
    ro = IN.ReadOnlyDb(db)
    if to_dir:
        man = freeze(ro, to_dir, now)
        print("frozen:", ", ".join(f"{k} {v['count']}" for k, v in man["collections"].items()))
        if not (to_json or to_md):
            return 0
    with price_reads_through(ro):
        rep = PL.run(ro, now=now, span=a.span, with_screen=True)
    if to_json:
        to_json.write_text(json.dumps(plain(rep), indent=1, allow_nan=False), encoding="utf-8")
    text = markdown(rep)
    if to_md:
        to_md.write_text(text, encoding="utf-8")
    if not (to_json or to_md):
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
