"""The ONE market-wide splits read (Ajay approved 2025-12-16 .. 2026-12-24, about 3 pages, 2026-12-25).

Without `--approved` it prints the plan and asks for nothing. With it: at most 5 requests, no retry, once. Every page is
saved under `<dir>/raw/` before it is judged; the finished file `<dir>/split_market_read.json` exists only when every
check of `sepa.split_market_read` passed. A refused read can be judged again from its raw pages, with no request.
`<dir>` must be new and outside any repository: the rows are the vendor's. It must sit INSIDE a folder that is kept (in a
container: a subfolder of the mount; the mount itself is refused), because the "asked once" note is written beside it.
ONE PARENT FOLDER for good: "once" holds beside one parent only, so never point `--dir` under a second one.
No Mongo, no cron, nothing live reads the file.
Prints counts and hashes only, never a key or an address with one.

  python scripts/split_market_read.py --gte 2025-12-16 --lte 2026-12-24 --dir <new folder>             (the plan)
  python scripts/split_market_read.py --gte 2025-12-16 --lte 2026-12-24 --dir <new folder> --approved  (the read)
  python scripts/split_market_read.py --validate-only <folder>                                          (offline)
Exit: 0 done, 2 refused, 3 failed.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sepa import split_market_read as MR  # noqa: E402


def _summary(doc: dict, state: str) -> dict:
    return {"file": state, "from": doc["query"]["execution_date.gte"], "to": doc["query"]["execution_date.lte"],
            "pages": [{k: p[k] for k in ("n", "status", "rows", "sha256", "had_next")} for p in doc["pages"]],
            "requests": len(doc["pages"]), "rows": doc["n_rows"], "tickers": len({r[0] for r in doc["rows"]}),
            "names_with_two_ratios_on_a_day": len(MR.evidence(doc).conflicts), "content_sha256": doc["content_sha256"],
            "started_at": doc["started_at"], "finished_at": doc["finished_at"]}


def _run(a, http) -> dict:
    if a.validate_only:
        return _summary(*MR.validate(a.validate_only))
    if not (a.gte and a.lte and a.dir):
        raise MR.Refused("--gte, --lte and --dir are all needed")
    query = MR.make_query(a.gte, a.lte)
    if not a.approved:
        return {"plan": query, "at_most_requests": MR.MAX_REQUESTS, "retry": 0, "asked": 0,
                "note": "nothing was asked: add --approved to run the one read"}
    from massive_keys import stocks_key
    log = MR.read_raw(a.dir, a.gte, a.lte, approved=True, key=stocks_key(), http=http)
    print(json.dumps({"requests": log["requests"], "stopped": log["stopped"]}))
    return _summary(*MR.validate(a.dir))


def main(argv=None, http=None) -> int:
    ap = argparse.ArgumentParser(description="The one approved market-wide splits read")
    ap.add_argument("--gte")
    ap.add_argument("--lte")
    ap.add_argument("--dir")
    ap.add_argument("--approved", action="store_true")
    ap.add_argument("--validate-only", metavar="DIR")
    a = ap.parse_args(argv)
    logging.getLogger("urllib3").setLevel(logging.ERROR)       # its debug lines hold the whole address
    try:
        print(json.dumps(_run(a, http), indent=1))
        return 0
    except MR.Refused as exc:
        print("REFUSED")
        for p in exc.problems:
            print(" - " + p)
        return 2
    except Exception as exc:                                   # noqa: BLE001  (its text may hold the key)
        print(f"FAILED: {type(exc).__name__}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
