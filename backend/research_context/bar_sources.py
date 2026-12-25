"""Research context — daily bars ALREADY ON DISK, read before any fetch (2026-12-24; WP-6 dry run, spec §4.2, §4.10).

Ajay 2026-12-24: "use existing grouped daily bars before approving 7,650+ historical calls".

RESEARCH ONLY. READ-ONLY: no fetch, no key, no Mongo, no write. Nothing here is a gate, a filter or a score.

WHAT A SOURCE IS. A folder of Massive grouped-daily files, one file per session, written by an earlier study:
  * `gst_cache`   <root>/grouped/<D>.json        {SYM: {o, h, l, c, v}}          (`scripts/gajjala_study.Cache`)
  * `massive_gz`  <root>/massive/grouped/<D>.json.gz  {SYM: {o, h, l, c, v}}     (insider-buys / dm-ahead studies)
  * `rows_gz`     <root>/grouped[/<sub>]/<D>.json.gz {"date", "rows": {SYM: [o, h, l, c, v]}}   (the SI studies)

THE RULES (each one refuses rather than guesses):
  1. BASIS. The study reads AS PRINTED bars only (`adjusted=false`, spec §4.2; never mixed with split-adjusted ones,
     §2.2 #6). A source's basis must be DECLARED by the source itself — the `cache_layout.json` marker equal to
     `scripts/gajjala_study.CACHE_LAYOUT`, or its `manifest.json` `constants.GROUPED_PARAMS` equal to
     `scripts/gajjala_study.GROUPED_PARAMS` — or PROVEN: every overlapping final file equal, symbol for symbol and
     number for number, to an already accepted as-printed source. No declaration and no overlap = basis unknown =
     REFUSED. A split-adjusted source is REFUSED (declared adjusted: the `adj` half of a raw / adj pair).
  2. FINAL. A file counts only when it was written (file mtime, its as-of) on a LATER ET day than the session it holds.
     Measured 2026-12-24: both SI studies' 2026-11-23 files (written 19:57 and 22:20 ET that day) differ from the
     insider-buys copy written 2026-12-16 on 1,393 of 12,852 names (volume, and 7 opens). A same-day file is not final.
  3. AGREEMENT. Every source after the first accepted one must equal an earlier accepted source on every overlapping
     final day the study needs; one difference refuses the whole source (named day).
  4. SERVED. A session is served by the FIRST accepted source holding a final, non-empty file for it. Each served day
     keeps its source, file and as-of. A name absent from a served day's file is NOT covered by it.
  5. NEVER: `price_cache` (Mongo), the `~/.cheetah/prices` parquet fallback and the SEPA scan inputs (which read
     `price_cache`) — spec §2.2 #5 "The study never uses `price_cache`": split-adjusted as of each doc's own fetch,
     about 502 bars, rolls forward, cannot serve OLDER. Listed in `NEVER_SOURCES`, never opened.

Minute bars and quotes cannot come from daily bars: nothing here touches minute-days or quote windows.
"""
from __future__ import annotations

import gzip
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from research_context import constants as C
from research_context import sessions as SS

LAYOUTS = ("gst_cache", "massive_gz", "rows_gz")
BASIS_AS_PRINTED = "as_printed"                 # adjusted=false — scripts/gajjala_study.GROUPED_PARAMS
BASIS_ADJUSTED = "split_adjusted"
STUDY_BASIS = BASIS_AS_PRINTED                  # spec §4.2: "Those bars are as printed (adjusted=false)"
ADJ_SUB = "adj"                                 # the split-adjusted half of the SI studies' raw / adj pair
FIELDS = ("o", "h", "l", "c", "v")
RESEARCH_ROOT = Path(C.STUDY_OUT_DIR).parent    # eod-audits/research (the earlier studies' folders)
_DAY_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json(\.gz)?$")

# Inventoried 2026-12-24 (doc `docs/studies/research_context_2026_12_24.md`). Order = precedence.
DEFAULT_SOURCES: Tuple[Tuple[str, str, str, Optional[str]], ...] = (
    ("si_extreme_raw", "rows_gz", "2026-11-23_extreme_si_squeeze/out/cache", "raw"),
    ("si_track_record", "rows_gz", "2026-11-24_si_squeeze_track_record/out/cache", None),
    ("insider_buys", "massive_gz", "2026-12-16_insider_buys/cache", None),
    ("dm_ahead_older", "massive_gz", "2026-12-19_dm_ahead_older/cache_panel", None),
    ("si_extreme_adj", "rows_gz", "2026-11-23_extreme_si_squeeze/out/cache", ADJ_SUB),
)
NEVER_SOURCES = {
    "price_cache": "Mongo price_cache (sepa/prices.py): adjusted=true as of each doc's own cached_at, about 502 bars, "
                   "rolls forward — spec §2.2 #5 'The study never uses price_cache'",
    "parquet": "~/.cheetah/prices/<SYM>.parquet: the same loader's fallback (adjusted=true), partial — spec §2.2 #5",
    "sepa_scan_inputs": "the SEPA scan reads load_prices -> price_cache — spec §2.2 #5",
}


def _gst():
    from scripts import gajjala_study as GST          # lazy: the study script owns the layout and the params
    return GST


def _read_json(p: Path):
    try:
        raw = p.read_bytes()
        if p.name.endswith(".gz"):
            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, EOFError):
        return None


class GroupedSource:
    """One folder of grouped-daily files. Reads only; `files()` scans the folder once."""

    def __init__(self, name: str, layout: str, root, sub: Optional[str] = None):
        if layout not in LAYOUTS:
            raise ValueError(f"unknown layout {layout!r} (known: {LAYOUTS})")
        self.name, self.layout, self.root, self.sub = name, layout, Path(root), sub
        self._files: Optional[Dict[date, Path]] = None

    @property
    def folder(self) -> Path:
        if self.layout == "gst_cache":
            return self.root / "grouped"
        if self.layout == "massive_gz":
            return self.root / "massive" / "grouped"
        return self.root / "grouped" / self.sub if self.sub else self.root / "grouped"

    def files(self) -> Dict[date, Path]:
        if self._files is None:
            out: Dict[date, Path] = {}
            try:
                names = sorted(p.name for p in self.folder.iterdir() if p.is_file())
            except OSError:
                names = []
            want_gz = self.layout != "gst_cache"
            for n in names:
                m = _DAY_RE.match(n)
                if m and bool(m.group(2)) == want_gz:
                    out[date.fromisoformat(m.group(1))] = self.folder / n
            self._files = out
        return self._files

    def declared(self) -> Tuple[Optional[str], str]:
        """(basis, proof) when the source declares its basis; (None, why) when it does not."""
        GST = _gst()
        if self.layout == "gst_cache":
            marker = _read_json(self.root / GST.CACHE_MARKER)
            if marker is None:
                return None, f"no {GST.CACHE_MARKER} marker"
            if marker == GST.CACHE_LAYOUT:
                return BASIS_AS_PRINTED, f"{GST.CACHE_MARKER} = {json.dumps(marker, sort_keys=True)}"
            return None, f"{GST.CACHE_MARKER} = {json.dumps(marker, sort_keys=True)} != {GST.CACHE_LAYOUT}"
        if self.layout == "rows_gz":
            if self.sub == ADJ_SUB:
                return BASIS_ADJUSTED, f"the '{ADJ_SUB}' half of a raw / adj pair (written with adjusted=true)"
            man = _read_json(self.root / "manifest.json")
            params = ((man or {}).get("constants") or {}).get("GROUPED_PARAMS") if isinstance(man, dict) else None
            if params == GST.GROUPED_PARAMS:
                return BASIS_AS_PRINTED, f"manifest.json constants.GROUPED_PARAMS = {json.dumps(params, sort_keys=True)}"
            return None, f"manifest.json GROUPED_PARAMS {params!r} is not {GST.GROUPED_PARAMS}"
        return None, "no basis declaration in the folder"

    def as_of(self, d: date) -> Optional[datetime]:
        """The file's write time (mtime) as an aware ET moment: the as-of of every bar it holds."""
        p = self.files().get(d)
        if p is None:
            return None
        try:
            return datetime.fromtimestamp(p.stat().st_mtime, tz=SS.ET)
        except OSError:
            return None

    def is_final(self, d: date) -> bool:
        """Rule 2: written on a LATER ET day than the session `d` it holds."""
        t = self.as_of(d)
        return t is not None and t.date() > d

    def read(self, d: date) -> Optional[Dict[str, tuple]]:
        """{SYM: (o, h, l, c, v)} of session `d`; None when the file is missing, unreadable, mislabelled or empty."""
        p = self.files().get(d)
        if p is None:
            return None
        body = _read_json(p)
        if self.layout == "rows_gz":
            if not isinstance(body, dict) or body.get("date") != d.isoformat():
                return None
            body = body.get("rows")
        if not isinstance(body, dict) or not body:
            return None
        out = {}
        for sym, bar in body.items():
            if isinstance(bar, dict):
                vals = tuple(bar.get(k) for k in FIELDS)
            elif isinstance(bar, (list, tuple)) and len(bar) == len(FIELDS):
                vals = tuple(bar)
            else:
                return None                                   # an unknown row shape: the whole file is unusable
            if any(v is not None and (isinstance(v, bool) or not isinstance(v, (int, float))) for v in vals):
                return None                                   # a non-number in a bar: the whole file is unusable
            out[str(sym)] = vals
        return out


def default_sources(root: Optional[Path] = None) -> List[GroupedSource]:
    """The inventoried folders (DEFAULT_SOURCES) that exist under `root` (default RESEARCH_ROOT)."""
    base = Path(root) if root is not None else RESEARCH_ROOT
    out = []
    for name, layout, rel, sub in DEFAULT_SOURCES:
        s = GroupedSource(name, layout, base / rel, sub)
        if s.folder.is_dir():
            out.append(s)
    return out


class Panel:
    """The accepted sources and which one serves each needed session (rules 1-4).

    `days` = the sessions the study needs; `syms_by_day` = {session: {Massive symbol}} whose presence is recorded on
    the serving file (a name absent there is not covered). Each needed day's files are read once and dropped; only
    the needed names' presence is kept."""

    def __init__(self, sources: Sequence[GroupedSource], days: Iterable[date],
                 syms_by_day: Optional[Dict[date, Set[str]]] = None):
        need = sorted(set(days))
        syms_by_day = syms_by_day or {}
        srcs = list(sources)
        self.status: List[dict] = []
        self.serve: Dict[date, GroupedSource] = {}
        self.present: Dict[date, Set[str]] = {}
        self.as_of: Dict[date, str] = {}
        basis_ok: List[bool] = []
        for src in srcs:
            files = src.files()
            basis, proof = src.declared()
            st = {"name": src.name, "layout": src.layout, "folder": str(src.folder), "files": len(files),
                  "span": f"{min(files).isoformat()}..{max(files).isoformat()}" if files else None,
                  "basis": basis, "proof": proof, "accepted": False, "reason": None, "served_days": 0,
                  "not_final_days": sum(1 for d in need if d in files and not src.is_final(d)),
                  "agreement_days": 0, "agreement_symbol_days": 0, "as_of": None}
            if basis is not None and basis != STUDY_BASIS:
                st["reason"] = f"{basis}: the study reads {STUDY_BASIS} bars only (spec §4.2, §2.2 #6)"
            self.status.append(st)
            basis_ok.append(st["reason"] is None)
        n = len(srcs)
        agree = {}                                      # (earlier i, later j) -> [days, symbol-days, first diff day]
        per_day: Dict[date, List[Tuple[int, Set[str]]]] = {}
        for d in need:
            got = []
            for i, src in enumerate(srcs):
                if basis_ok[i] and d in src.files() and src.is_final(d):
                    rows = src.read(d)
                    if rows:
                        got.append((i, rows))
            for a in range(len(got)):
                for b in range(a + 1, len(got)):
                    (i, ri), (j, rj) = got[a], got[b]
                    rec = agree.setdefault((i, j), [0, 0, None])
                    if ri == rj:
                        rec[0] += 1
                        rec[1] += len(rj)
                    elif rec[2] is None:
                        rec[2] = d
            want = syms_by_day.get(d, ())
            per_day[d] = [(i, {s for s in want if s in rows}) for i, rows in got]
        accepted: List[int] = []
        for j in range(n):
            st = self.status[j]
            if not basis_ok[j]:
                continue
            bad = next(((i, agree[(i, j)][2]) for i in accepted if (i, j) in agree and agree[(i, j)][2]), None)
            if bad:
                st["reason"] = f"refused: differs from {srcs[bad[0]].name} on {bad[1].isoformat()}"
                continue
            st["agreement_days"] = sum(agree[(i, j)][0] for i in accepted if (i, j) in agree)
            st["agreement_symbol_days"] = sum(agree[(i, j)][1] for i in accepted if (i, j) in agree)
            if st["basis"] is None:
                if not st["agreement_days"]:
                    st["reason"] = (f"basis unknown ({st['proof']}) and no overlapping final day with an accepted "
                                    f"source")
                    continue
                st["basis"] = BASIS_AS_PRINTED
                st["proof"] = (f"{st['proof']}; equal to the accepted source(s) on {st['agreement_days']} final "
                               f"days ({st['agreement_symbol_days']:,} symbol-days)")
            st["accepted"] = True
            accepted.append(j)
        ok = set(accepted)
        for d in need:
            hit = next(((i, pres) for i, pres in per_day[d] if i in ok), None)
            if hit is None:
                continue
            i, pres = hit
            self.serve[d] = srcs[i]
            self.present[d] = pres
            self.as_of[d] = srcs[i].as_of(d).isoformat()
            self.status[i]["served_days"] += 1
        for i, st in enumerate(self.status):
            stamps = sorted(self.as_of[d] for d, s in self.serve.items() if s is srcs[i])
            st["as_of"] = f"{stamps[0][:16]}..{stamps[-1][:16]}" if stamps else None

    def on_file(self, d: date) -> bool:
        return d in self.serve

    def has(self, sym: str, d: date) -> bool:
        return d in self.serve and sym in self.present.get(d, ())


__all__ = ["GroupedSource", "Panel", "default_sources", "DEFAULT_SOURCES", "NEVER_SOURCES", "LAYOUTS",
           "BASIS_AS_PRINTED", "BASIS_ADJUSTED", "STUDY_BASIS"]
