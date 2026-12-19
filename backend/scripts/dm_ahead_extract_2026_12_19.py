"""Generate `chart_maps/data/dm_ahead_2026_12_18.json` from the frozen study (2026-12-19).

The ⏭️ Next in line block (chart_maps/dm_next.py) serves the 2026-12-18 Dual
Momentum study's verdict. Its figures are never typed: this script copies
every `dm_next.VERDICT_PATHS` field out of the study's `results.json`, with
the path it came from and the file's sha256. Tests pin the shipped file
field-for-field to results.json and to this script's own output.

HOST ONLY — eod-audits/ is not in the image.

    cd backend && .venv/bin/python scripts/dm_ahead_extract_2026_12_19.py [results.json]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from chart_maps import dm_next as DN  # noqa: E402


def walk(results, path):
    """The value at `path` (str keys into dicts, int indices into lists). Raises on a miss."""
    cur = results
    for part in path:
        if isinstance(cur, list) and isinstance(part, int):
            cur = cur[part]
        elif isinstance(cur, dict):
            cur = cur[part]
        else:
            raise KeyError(f"{path}: cannot step into {type(cur).__name__} with {part!r}")
    return cur


def build(results: dict, sha: str) -> dict:
    return {"study": results.get("study"), "source": DN.RESULTS_REL, "source_sha256": sha,
            "fields": {name: {"path": list(path), "value": walk(results, path)}
                       for name, path in DN.VERDICT_PATHS.items()}}


def dumps(doc: dict) -> str:
    return json.dumps(doc, indent=1, sort_keys=True) + "\n"


def default_results() -> Path:
    return Path(__file__).resolve().parents[3] / DN.RESULTS_REL


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    src = Path(argv[0]) if argv else default_results()
    raw = src.read_bytes()
    doc = build(json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest())
    DN.DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    DN.DATA_PATH.write_text(dumps(doc), encoding="utf-8")
    print(f"wrote {DN.DATA_PATH} ({len(doc['fields'])} fields, source sha {doc['source_sha256']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
