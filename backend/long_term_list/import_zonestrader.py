"""📅 Long Term — re-import Pankaj's ZonesTrader zones from a capture file (2026-12-20).

    cd backend && .venv/bin/python -m long_term_list.import_zonestrader <capture.json> --read-on 2026-12-20 \\
        --prices-as-of "2026-12-18 15:00 ET (15-min delayed)" --etf-zones-updated 2026-11-29

Validates the capture, writes the next dated zones file, prints the sha256 and the constants lines to paste.
No network, no Mongo. All logic lives in `zonestrader.py`; this is argparse + print + one write.
Exit: 0 written · 2 validation errors · 3 out-of-order rows not accepted · 4 target refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

from . import constants as C
from . import seed as SD
from . import zonestrader as ZT

EXIT_OK, EXIT_INVALID, EXIT_ORDER, EXIT_TARGET = 0, 2, 3, 4
_AGG_WHY = {"keep_unchanged": "ladder changed", "keep_cohort": "not listed", "drop": "Agg mode drop"}


def target_name(read_on: str) -> str:
    return f"seed_{str(read_on).replace('-', '_')}_zonestrader.json"


def _frozen_names() -> tuple:
    return (C.SEED_FILE.name, C.BASELINE_FILE.name)


def _frozen_stems() -> tuple:
    return (C.SEED_FILE.stem, C.BASELINE_FILE.stem)


def _refused(target: Path) -> Optional[str]:
    """A target that is, or is named after, one of the frozen 11-12 files — refused always, even with --force."""
    if target.name in _frozen_names() or any(target.stem.startswith(s) for s in _frozen_stems()):
        return f"{target.name} is (or is named after) a frozen 2026-11-12 file — refused"
    return None


def _parse(raw: bytes):
    def _nan(token):
        raise ValueError(f"{token} literal")
    return json.loads(raw.decode("utf-8"), parse_constant=_nan)


def _pairs_text(zones) -> str:
    parts = []
    for zk in ZT.ZONE_KEYS:
        lo, hi = (list(zones.get(zk) or (None, None)) + [None, None])[:2]
        parts.append(f"{zk} {lo:g}–{hi:g}" if lo is not None and hi is not None else f"{zk} none")
    return " / ".join(parts)


def _norm(zones) -> dict:
    out = {}
    for zk in ZT.ZONE_KEYS:
        p = zones.get(zk)
        p = (list(p) + [None, None])[:2] if p is not None else [None, None]
        out[zk] = (None if p[0] is None else float(p[0]), None if p[1] is None else float(p[1]))
    return out


def _diff_lines(old_rows: dict, new_rows: dict, *, tier_zt: bool) -> list:
    added = [s for s in new_rows if s not in old_rows]
    removed = [s for s in old_rows if s not in new_rows]
    changed = [s for s in new_rows if s in old_rows
               and _norm(old_rows[s]["zones"]) != _norm(new_rows[s]["zones"])]
    out = [f"  added: {len(added)}" + (f" — {', '.join(added)}" if added else ""),
           f"  no longer listed: {len(removed)}" + (f" — {', '.join(removed)}" if removed else ""),
           f"  zones changed: {len(changed)}" + (f" — {', '.join(changed)}" if changed else "")]
    for s in changed:
        out.append(f"    {s}: {_pairs_text(old_rows[s]['zones'])} -> {_pairs_text(new_rows[s]['zones'])}")
    if tier_zt:
        tz = [s for s in new_rows if s in old_rows
              and (old_rows[s].get("tier"), old_rows[s].get("zt")) != (new_rows[s].get("tier"), new_rows[s].get("zt"))]
        out.append(f"  tier / ZT changed: {len(tz)}" + (f" — {', '.join(tz)}" if tz else ""))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m long_term_list.import_zonestrader",
                                 description="Write Pankaj's ZonesTrader zones file from a capture.")
    ap.add_argument("capture")
    ap.add_argument("--read-on", required=True)
    ap.add_argument("--prices-as-of", default=None)
    ap.add_argument("--etf-zones-updated", default=None)
    ap.add_argument("--source-url", default=C.ZT_SOURCE_URL)
    ap.add_argument("--out-dir", default=str(C.ZT_SEED_FILE.parent))
    ap.add_argument("--accept-as-published", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)

    try:
        raw = Path(a.capture).read_bytes()
        doc = _parse(raw)
    except Exception as exc:                                        # noqa: BLE001
        print(f"capture unreadable: {exc}")
        return EXIT_INVALID
    v = ZT.validate_capture(doc)
    if v["errors"]:
        print(f"{len(v['errors'])} validation error(s) — nothing written:")
        for e in v["errors"]:
            print(f"  {e}")
        return EXIT_INVALID
    if v["order"]:
        print(f"{len(v['order'])} row(s) out of order (C1 > C2 > C3, no overlap):")
        for o in v["order"]:
            print(f"  {o['text']}")
        if not a.accept_as_published:
            print("nothing written — re-run with --accept-as-published to carry them exactly as published")
            return EXIT_ORDER
    try:
        seed_doc = ZT.build_seed(doc, read_on=a.read_on, source_url=a.source_url, prices_as_of=a.prices_as_of,
                                 etf_zones_updated=a.etf_zones_updated,
                                 capture_sha256=hashlib.sha256(raw).hexdigest(),
                                 accept_out_of_order=a.accept_as_published)
    except ZT.ZtSeedChanged as exc:
        print(f"nothing written: {exc}")
        return EXIT_INVALID

    target = Path(a.out_dir) / target_name(seed_doc["read_on"])
    why = _refused(target)
    if why:
        print(why)
        return EXIT_TARGET
    data = ZT.dumps(seed_doc)
    if target.exists() and target.read_bytes() != data and not a.force:
        print(f"{target} exists with different bytes — nothing written (use --force)")
        return EXIT_TARGET

    rows_ = seed_doc["rows"]
    new_rows = {r["sym"]: r for r in rows_}
    cnt = seed_doc["counts"]
    frozen = SD.load()
    cohort = SD.pankaj_entries(frozen)
    added = [s for s in new_rows if s not in cohort]
    changed = [s for s in new_rows if s in cohort and _norm(cohort[s]["zones"]) != _norm(new_rows[s]["zones"])]
    print(f"{cnt['rows']} rows · {cnt['with_zones']} with zones · {cnt['no_zones']} without · "
          f"{len(seed_doc['order_reports'])} out of order · {len(added)} added · "
          f"{', '.join(changed) or 'none'} changed")
    print(f"{cnt['stocks']} stocks · {cnt['etfs']} ETFs")
    print(f"notes ({len(seed_doc['notes'])}):")
    for n in seed_doc["notes"]:
        print(f"  {n}")
    print(f"order report ({len(seed_doc['order_reports'])}):")
    for o in seed_doc["order_reports"]:
        print(f"  {o['text']}")
    print(f"vs the {C.SAVED_ON} 🧭 list ({len(cohort)} names):")
    for line in _diff_lines(cohort, new_rows, tier_zt=False):
        print(line)
    print(f"vs the current {C.ZT_SOURCE_NAME} file:")
    try:
        cur = {r["sym"]: r for r in ZT.rows(ZT.load())}
        for line in _diff_lines(cur, new_rows, tier_zt=True):
            print(line)
    except Exception:                                               # noqa: BLE001
        print("  no current file")
    try:
        dropped = ZT.agg_dropped(frozen, seed_doc)
        print(f"Agg not carried ({_AGG_WHY.get(C.PANKAJ_AGG_MODE, C.PANKAJ_AGG_MODE)}): "
              f"{', '.join(dropped) or 'none'}")
    except ZT.ZtSeedChanged as exc:
        print(f"Agg not read: {exc}")

    if not (target.exists() and target.read_bytes() == data):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    label = seed_doc["label"]
    print(f"wrote {target}")
    print(f"sha256 {digest}")
    print("paste into long_term_list/constants.py:")
    print(f'ZT_READ_ON = "{seed_doc["read_on"]}"')
    print(f'ZT_SEED_FILE = Path(__file__).parent / "data" / "{target.name}"')
    print(f'ZT_SEED_SHA256 = "{digest}"')
    print("ZT_LABEL = " + ("None" if label is None else json.dumps(label, ensure_ascii=False)))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
