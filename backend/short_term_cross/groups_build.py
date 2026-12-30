"""Builds groups.json once, on the host, from the insider study's saved SIC files (spec rev 2 §3.1; critique C4, C9).

    python -m short_term_cross.groups_build --sic-dir <…/2026-12-16_insider_buys/cache/massive/sic> [--check]

{SYMBOL: "28"} = the first two SIC digits; SIC 6770 (blank check) = "shell"; no SIC on file = the symbol is absent. The
SIC is ONE snapshot, taken at each name's last print. Reads local files only; no download, no database.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SHELL_SIC = "6770"
SHELL = "shell"
OUT = Path(__file__).resolve().parent / "groups.json"


def group_of(sic):
    """The two-digit group, "shell", or None when there is no SIC. Anything but four digits is an error."""
    if sic is None or sic == "":
        return None
    if not isinstance(sic, str) or len(sic) != 4 or not (sic.isascii() and sic.isdigit()):
        raise ValueError(f"not a four-digit SIC: {sic!r}")
    return SHELL if sic == SHELL_SIC else sic[:2]


def build(sic_dir) -> dict:
    files = sorted(Path(sic_dir).glob("*.json"))
    if not files:
        raise FileNotFoundError(f"no SIC files in {sic_dir}")
    got = {p.name[:-len(".json")]: group_of(json.loads(p.read_text(encoding="utf-8")).get("sic")) for p in files}
    return {s: g for s, g in sorted(got.items()) if g is not None}


def text_of(groups: dict) -> str:
    """One name a line, sorted, so the file has one possible byte form."""
    return json.dumps(groups, indent=0, sort_keys=True, ensure_ascii=True) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sic-dir", required=True)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--check", action="store_true", help="compare with the file on disk, write nothing")
    a = ap.parse_args(argv)
    groups = build(a.sic_dir)
    text, out = text_of(groups), Path(a.out)
    shells = sum(1 for g in groups.values() if g == SHELL)
    if a.check:
        same = out.exists() and out.read_text(encoding="utf-8") == text
        print(f"{'same' if same else 'DIFFERENT'}: {len(groups)} names, {shells} shells")
        return 0 if same else 1
    tmp = out.with_name(out.name + ".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(out)
    print(f"wrote {out}: {len(groups)} names, {shells} shells")
    return 0


if __name__ == "__main__":
    sys.exit(main())
