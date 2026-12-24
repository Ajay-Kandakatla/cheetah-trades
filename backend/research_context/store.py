"""Research context — the append-only, hash-chained FILE store (spec 2026-12-24 §3.1, §3.4; WP-5).

RESEARCH ONLY. A local directory (default `C.STORE_DIR`, outside the app), NEVER a Mongo collection. Nothing in the app
reads it.

Files under `root`:
  * `snapshots.jsonl` — one line per snapshot row version. `outcomes.jsonl` — one line per outcome row (§3.4: a
    separate file). `inputs/<sha256>.json.gz` — the raw inputs of a row, stored once under their hash so the row can
    be recomputed after caches move (C25).
  * blobs — shared raw inputs (a daily frame used by many rows: SPY / QQQ / IWM, the stock, the sector ETF) stored
    once under `inputs/<sha256>.json.gz` too; a row's inputs name them in `blobs: {name: sha256}` and `verify` checks
    every named blob is there and matches (C25: the row can be rebuilt after `price_cache` moves).
Every line: `{kind, id, rev, written_at, code_sha, inputs_sha256, row_sha256, prev_sha256, line_sha256, row}`.
`row_sha256` = sha256 of the row's canonical JSON; `line_sha256` = sha256 of the line's canonical JSON without
`line_sha256` (the envelope's self-hash: a change to the LAST line's `code_sha`, `written_at` or `inputs_sha256` shows
too); `prev_sha256` = the previous line's `line_sha256` (`GENESIS` first).

Rules:
  * Row id `{RC_VERSION}|{event_id}|{mode}`. Appending an identical row again appends NOTHING. "Identical" compares
    each field's `value`, `state`, `kind` and `def` (and a null field's `reason`); its `as_of`, `source` and `inputs`
    are provenance (a moved `price_cache.cached_at` / `closed_basis`), so a re-export that changes only those appends
    nothing and the first capture's provenance stands.
  * A late revision (a new `rev` line) is allowed only for a field in `BAR_BUILT_FIELDS` (computed from bars at or
    before `T`), of kind `measured` / `derived` (or `copied` from the detector re-run, `REBUILT_COPIED`), going null → value (or null → null with a new reason), whose `as_of`
    is present and known by the row's `bar_close_t` (`sessions.known_by`: a date-only daily stamp is known from the
    next ET day); `times.latest_closed_bar_t` may go None → a moment ≤ `T`; a NEW logged field / block under `blocks`
    may be added (§2; WP-4's Luk block). REFUSED once any outcome exists for that `event_id`. Value → null, value →
    other value, a late fill with no `as_of`, a quote / zone / copied field, a key removed, a key added outside
    `blocks`: refused.
  * `append(..., strict=False)` refuses row by row (the refused ids are returned, the rest are written); strict (the
    default) raises before ANY line is written.
  * An outcome needs its snapshot first; an outcome row never changes once written.
  * `verify()` re-walks both chains and recomputes every hash → `(ok, head_sha, n)` of the snapshot chain. A missing
    or empty snapshot chain fails unless `expect_n == 0` (a wrong path or a deleted store never passes). The chain
    alone cannot show a cut tail or a full rewrite, so the caller prints the head hash and line count and the freeze
    records them (`expect_head`, `expect_n`).
"""
from __future__ import annotations

import glob
import gzip
import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from research_context import constants as C
from research_context import schema as S
from research_context import sessions as SS
from research_context.snapshot import VOLATILE_PATHS

GENESIS = "0" * 64
SNAP_FILE = "snapshots.jsonl"
OUT_FILE = "outcomes.jsonl"
INPUTS_DIR = "inputs"
REVISABLE_KINDS = ("measured", "derived")
LINE_KEYS = ("kind", "id", "rev", "written_at", "code_sha", "inputs_sha256", "row_sha256", "prev_sha256",
             "line_sha256", "row")
CORE_KEYS = ("value", "state", "kind", "def")       # what "a stored value never changes" compares
REVISABLE_TIMES = ("latest_closed_bar_t",)          # times.* that a later bar export may fill (None → ≤ T)
BLOBS_KEY = "blobs"


def _bar_built_fields() -> frozenset:
    """§3.1: the fields computed from bars at or before `T` — the only ones a late revision may fill. Built from the
    modules' own names (never retyped): the execution block's bar fields, the market block's daily-bar fields, the
    Gajjala reader's bar fields (`gg.k_rules` is copied from the detector RE-RUN at `T`, so it is bar-built too).
    Quote-built (`extension_r`, `spread_over_risk`, `quote_age_s`), zone (`zone_obstacle_r`), stored-state copies
    (labels, flags, the `ema_hold` stamp) and today's-pool (`peers.*`) fields are not in it."""
    from research_context import gg_features as GF
    from research_context.market import _BENCH_FIELD
    out = {"close_extension_r", "obstacles", "obstacle_r", "adv_usd_50", "session_usd", "rs.beta_60",
           "sector.below_50"}
    for b in C.INDEX_BENCHMARKS:
        out.add(f"mkt.{_BENCH_FIELD[b]}.trend")
    for w in C.EXCESS_WINDOWS:
        for leg in [_BENCH_FIELD[b] for b in C.INDEX_BENCHMARKS] + ["sector"]:
            out.add(f"rs.excess_{int(w)}.{leg}")
    out |= set(GF.BAR_FIELDS) | {GF.F_EMA_HOLD}
    return frozenset(out)


def _rebuilt_copied() -> frozenset:
    """Kind `copied` but copied from the DETECTOR RE-RUN on bars cut at `T` (not from stored state): `gg.k_rules`."""
    from research_context import gg_features as GF
    return frozenset({GF.F_K_RULES})


BAR_BUILT_FIELDS = _bar_built_fields()
REBUILT_COPIED = _rebuilt_copied()


class StoreError(ValueError):
    """A broken chain or a malformed append."""


class RevisionRefused(StoreError):
    """A change the §3.1 revision rule does not allow."""


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def code_sha() -> str:
    """sha256 over the package's own source files (content, not git — no git in the compute container)."""
    here = os.path.dirname(os.path.abspath(__file__))
    h = hashlib.sha256()
    for p in sorted(glob.glob(os.path.join(here, "*.py"))):
        with open(p, "rb") as fh:
            h.update(os.path.basename(p).encode("utf-8") + b"\0" + fh.read() + b"\0")
    return h.hexdigest()


def _strip_volatile(row: dict) -> dict:
    r = json.loads(canonical(row))
    for path in VOLATILE_PATHS:
        cur = r
        for k in path[:-1]:
            cur = cur.get(k) if isinstance(cur, dict) else None
        if isinstance(cur, dict):
            cur.pop(path[-1], None)
    return r


def _core(f: dict) -> dict:
    out = {k: f[k] for k in CORE_KEYS}
    if f["state"] == "null":
        out["reason"] = f["reason"]
    return out


def _field_name(f: dict) -> str:
    return str(f["def"]).rsplit("@", 1)[0]


def _diff_ok(old: Any, new: Any, T: Optional[datetime], path: str = "") -> int:
    """Count of allowed late changes (null → value of a bar-built field, a filled bar time, a new block field);
    raises `RevisionRefused` on any other change. Provenance (`as_of`, `source`, `inputs`) is not compared."""
    if S.is_field(old) and S.is_field(new):
        if _core(old) == _core(new):
            return 0
        if old["state"] == "ok" and new["state"] == "null":
            raise RevisionRefused(f"{path}: value → null is refused")
        if old["state"] == "ok":
            raise RevisionRefused(f"{path}: a stored value never changes")
        if old["kind"] != new["kind"] or old["def"] != new["def"]:
            raise RevisionRefused(f"{path}: a field's kind / definition never changes")
        name = _field_name(new)
        kind_ok = new["kind"] in REVISABLE_KINDS or (new["kind"] == "copied" and name in REBUILT_COPIED)
        if not kind_ok or name not in BAR_BUILT_FIELDS:
            raise RevisionRefused(f"{path}: only a bar-built field ({'/'.join(REVISABLE_KINDS)}, BAR_BUILT_FIELDS) "
                                  f"may fill late")
        if T is None:
            raise RevisionRefused(f"{path}: the row has no bar_close_t to judge a late fill by")
        if new["as_of"] is None:
            raise RevisionRefused(f"{path}: a late fill with no as_of cannot prove it came from bars at or before T")
        if not SS.known_by(new["as_of"], T):
            raise RevisionRefused(f"{path}: a late fill must come from bars at or before T")
        return 1
    if isinstance(old, dict) and isinstance(new, dict):
        if set(old) - set(new):
            raise RevisionRefused(f"{path or '<root>'}: keys removed")
        added = set(new) - set(old)
        if added:
            in_blocks = path == "blocks" or path.startswith("blocks.")
            ok = in_blocks and all(S.is_field(new[k]) or (isinstance(new[k], dict) and path == "blocks"
                                                          and all(S.is_field(f) for f in new[k].values()))
                                   for k in added)
            if not ok:
                raise RevisionRefused(f"{path or '<root>'}: keys added outside a block")
        return len(added) + sum(_diff_ok(old[k], new[k], T, f"{path}.{k}" if path else k) for k in old)
    if isinstance(old, list) and isinstance(new, list):
        if len(old) != len(new):
            raise RevisionRefused(f"{path}: list changed")
        return sum(_diff_ok(a, b, T, f"{path}[{i}]") for i, (a, b) in enumerate(zip(old, new)))
    if path in tuple(f"times.{k}" for k in REVISABLE_TIMES) and old is None and new is not None:
        t = SS.parse_ts(new)
        if T is None or t is None or t > T:
            raise RevisionRefused(f"{path}: a filled bar time must be a moment at or before T")
        return 1
    if old != new:
        raise RevisionRefused(f"{path or '<root>'}: {old!r} → {new!r} is refused")
    return 0


def line_sha(line: dict) -> str:
    """The envelope's self-hash: sha256 of the line's canonical JSON without `line_sha256`."""
    return sha256(canonical({k: v for k, v in line.items() if k != "line_sha256"}))


def _read_blob(inputs_dir: str, h: str) -> Tuple[Optional[bytes], Optional[str]]:
    """(bytes, None) of a stored gz blob whose content matches its hash; else (None, why)."""
    p = os.path.join(inputs_dir, f"{h}.json.gz")
    try:
        with gzip.open(p, "rb") as fh:
            body = fh.read()
    except OSError:
        return None, "missing"
    if sha256(body) != h:
        return None, "do not match their hash"
    return body, None


class Chain:
    """One JSONL hash chain."""

    def __init__(self, path: str, kind: str):
        self.path = path
        self.kind = kind

    def lines(self) -> List[dict]:
        """Parsed lines; raises `StoreError` on a line that does not parse (e.g. a cut last line)."""
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, "rb") as fh:
            data = fh.read()
        if data and not data.endswith(b"\n"):
            raise StoreError(f"{os.path.basename(self.path)}: the last line is cut")
        for i, raw in enumerate(data.split(b"\n")[:-1] if data else []):
            try:
                out.append(json.loads(raw.decode("utf-8")))
            except (ValueError, UnicodeDecodeError) as exc:
                raise StoreError(f"{os.path.basename(self.path)} line {i + 1} does not parse") from exc
        return out

    def walk(self, inputs_dir: str) -> Tuple[bool, str, int, Optional[str]]:
        """(ok, head_sha, n, why)."""
        try:
            ls = self.lines()
        except StoreError as exc:
            return False, GENESIS, 0, str(exc)
        prev = GENESIS
        seen: Dict[str, int] = {}
        for i, ln in enumerate(ls):
            where = f"{os.path.basename(self.path)} line {i + 1}"
            if not isinstance(ln, dict) or set(ln) != set(LINE_KEYS) or ln["kind"] != self.kind:
                return False, prev, i, f"{where}: malformed"
            if ln["prev_sha256"] != prev:
                return False, prev, i, f"{where}: prev_sha256 does not match (edited, reordered or removed line)"
            try:
                if sha256(canonical(ln["row"])) != ln["row_sha256"]:
                    return False, prev, i, f"{where}: row_sha256 does not match (edited row)"
                if line_sha(ln) != ln["line_sha256"]:
                    return False, prev, i, f"{where}: line_sha256 does not match (edited envelope)"
            except ValueError:
                return False, prev, i, f"{where}: row is not canonical JSON"
            want = seen.get(ln["id"], -1) + 1
            if ln["rev"] != want:
                return False, prev, i, f"{where}: rev {ln['rev']} out of order (want {want})"
            seen[ln["id"]] = ln["rev"]
            ih = ln["inputs_sha256"]
            if ih is not None:
                body, why = _read_blob(inputs_dir, ih)
                if why:
                    return False, prev, i, f"{where}: stored inputs {why}"
                try:
                    named = json.loads(body.decode("utf-8")).get(BLOBS_KEY)
                except (ValueError, UnicodeDecodeError, AttributeError):
                    named = None
                for name, bh in sorted((named or {}).items()) if isinstance(named, dict) else []:
                    if not isinstance(bh, str):
                        return False, prev, i, f"{where}: blob {name!r} has no hash"
                    _b, why = _read_blob(inputs_dir, bh)
                    if why:
                        return False, prev, i, f"{where}: blob {name!r} {why}"
            prev = ln["line_sha256"]
        return True, prev, len(ls), None

    def write(self, line: dict) -> str:
        b = canonical(line) + b"\n"
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "ab") as fh:
            fh.write(b)
            fh.flush()
            os.fsync(fh.fileno())
        return line["line_sha256"]


class Store:
    """The research context's file store at `root` (no default: the driver passes `C.STORE_DIR`, tests a tmp dir)."""

    def __init__(self, root: str, *, clock: Optional[Callable[[], datetime]] = None,
                 code_sha_value: Optional[str] = None):
        if not isinstance(root, str) or not root:
            raise StoreError("the store needs an explicit root directory")
        self.root = root
        self.snaps = Chain(os.path.join(root, SNAP_FILE), "snapshot")
        self.outs = Chain(os.path.join(root, OUT_FILE), "outcome")
        self.inputs_dir = os.path.join(root, INPUTS_DIR)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._code_sha = code_sha_value or code_sha()

    # ── reads ──
    def _latest(self, chain: Chain) -> Dict[str, dict]:
        out: Dict[str, dict] = {}
        for ln in chain.lines():
            out[ln["id"]] = ln
        return out

    def rows(self) -> Dict[str, dict]:
        """{row id: the latest row} of the snapshot chain."""
        return {k: v["row"] for k, v in self._latest(self.snaps).items()}

    def outcome_rows(self) -> Dict[str, dict]:
        return {k: v["row"] for k, v in self._latest(self.outs).items()}

    def _head(self, chain: Chain) -> str:
        ok, head, _n, why = chain.walk(self.inputs_dir)
        if not ok:
            raise StoreError(f"refusing to append to a broken chain: {why}")
        return head

    def put_blob(self, obj: Any) -> str:
        """Store one shared raw input once under its hash; -> the hash (name it in a row's `inputs.blobs`)."""
        h = self._put_inputs(obj)
        assert h is not None
        return h

    @staticmethod
    def blob_sha(obj: Any) -> str:
        return sha256(canonical(S.clean(obj)))

    def _put_inputs(self, inputs: Any) -> Optional[str]:
        if inputs is None:
            return None
        b = canonical(S.clean(inputs))
        h = sha256(b)
        p = os.path.join(self.inputs_dir, f"{h}.json.gz")
        if not os.path.exists(p):
            os.makedirs(self.inputs_dir, exist_ok=True)
            tmp = p + ".tmp"
            with open(tmp, "wb") as raw:
                with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as fh:
                    fh.write(b)
            os.replace(tmp, p)
        return h

    def _line(self, kind: str, rid: str, rev: int, row: dict, inputs_sha: Optional[str], prev: str) -> dict:
        line = {"kind": kind, "id": rid, "rev": rev, "written_at": self._clock().isoformat(),
                "code_sha": self._code_sha, "inputs_sha256": inputs_sha, "row_sha256": sha256(canonical(row)),
                "prev_sha256": prev, "row": row}
        line["line_sha256"] = line_sha(line)
        return line

    # ── writes (the file store only) ──
    def append(self, rows: Iterable[dict], inputs: Optional[Dict[str, Any]] = None,
               blobs: Optional[Dict[str, Any]] = None, *, strict: bool = True) -> dict:
        """Append snapshot rows. -> {appended, revisions, unchanged, refused, refused_ids}.

        `inputs` = {row id: raw inputs}; `blobs` = {sha256: shared raw input} named by those inputs. Every row is
        judged first; strict (default) raises `RevisionRefused` / `StoreError` before ANY line is written; non-strict
        refuses row by row (`refused_ids` = [{id, why}]) and writes the rest. A broken chain always raises."""
        prev = self._head(self.snaps)
        latest = self._latest(self.snaps)
        outcome_events = {r.get("event_id") for r in self.outcome_rows().values()}
        counts: Dict[str, Any] = {"appended": 0, "revisions": 0, "unchanged": 0, "refused": 0, "refused_ids": []}
        plan: List[Tuple[str, int, dict]] = []
        planned: Dict[str, Tuple[int, dict]] = {k: (v["rev"], v["row"]) for k, v in latest.items()}
        for r in rows:
            r = S.check_row(S.clean(r))
            rid = r.get("_id")
            if not isinstance(rid, str) or not rid.startswith(f"{C.RC_VERSION}|") or not r.get("event_id"):
                raise StoreError("a snapshot row needs its rc id and event_id")
            if r.get("mode") != C.CAPTURE_MODE_BUILT:
                raise StoreError(f"mode {r.get('mode')!r} is not stored (live is HIS CALL #1, not approved)")
            old = planned.get(rid)
            rev = 0
            if old is not None:
                try:
                    n = _diff_ok(_strip_volatile(old[1]), _strip_volatile(r),
                                 SS.parse_ts((old[1].get("times") or {}).get("bar_close_t")))
                    if n and r["event_id"] in outcome_events:
                        raise RevisionRefused(f"{rid}: an outcome exists for this event; the snapshot is closed")
                except RevisionRefused as exc:
                    if strict:
                        raise
                    counts["refused"] += 1
                    counts["refused_ids"].append({"id": rid, "why": str(exc)})
                    continue
                if n == 0:
                    counts["unchanged"] += 1
                    continue
                rev = old[0] + 1
            plan.append((rid, rev, r))
            planned[rid] = (rev, r)
        if plan:
            for h, obj in (blobs or {}).items():
                got = self._put_inputs(obj)
                if got != h:
                    raise StoreError(f"blob {h[:12]}… does not match its content")
        for rid, rev, r in plan:
            ih = self._put_inputs((inputs or {}).get(rid))
            line = self._line("snapshot", rid, rev, r, ih, prev)
            prev = self.snaps.write(line)
            counts["appended" if rev == 0 else "revisions"] += 1
        return counts

    def append_outcomes(self, rows: Iterable[dict]) -> dict:
        """Append outcome rows (their snapshot must exist; an outcome never changes). -> {appended, unchanged}."""
        prev = self._head(self.outs)
        self._head(self.snaps)
        snap_events = {r.get("event_id") for r in self.rows().values()}
        latest = self._latest(self.outs)
        counts = {"appended": 0, "unchanged": 0}
        for r in rows:
            r = S.check_row(S.clean(r))
            rid = r.get("_id")
            if not isinstance(rid, str) or not r.get("event_id"):
                raise StoreError("an outcome row needs its id and event_id")
            if r["event_id"] not in snap_events:
                raise StoreError(f"{rid}: no snapshot for this event — snapshots are closed first")
            old = latest.get(rid)
            if old is not None:
                if canonical(old["row"]) == canonical(r):
                    counts["unchanged"] += 1
                    continue
                raise RevisionRefused(f"{rid}: an outcome row never changes")
            line = self._line("outcome", rid, 0, r, None, prev)
            prev = self.outs.write(line)
            latest[rid] = line
            counts["appended"] += 1
        return counts

    def verify(self, *, expect_head: Optional[str] = None, expect_n: Optional[int] = None) -> Tuple[bool, str, int]:
        """(ok, head_sha, n) of the snapshot chain; ok also needs the outcome chain whole, and the recorded head / count
        when given (a cut tail or a full rewrite shows only there)."""
        ok, head, n, why = self.snaps.walk(self.inputs_dir)
        ok2, _h2, _n2, why2 = self.outs.walk(self.inputs_dir)
        self.last_why = why or why2
        good = ok and ok2
        if good and n == 0 and expect_n != 0:
            good, self.last_why = False, f"no snapshot lines at {self.snaps.path} (missing or empty store)"
        if good and expect_head is not None and head != expect_head:
            good, self.last_why = False, "head hash differs from the recorded one"
        if good and expect_n is not None and n != expect_n:
            good, self.last_why = False, "line count differs from the recorded one"
        return good, head, n

    def verify_outcomes(self) -> Tuple[bool, str, int]:
        ok, head, n, _why = self.outs.walk(self.inputs_dir)
        return ok, head, n


__all__ = ["Store", "Chain", "StoreError", "RevisionRefused", "canonical", "sha256", "code_sha", "line_sha", "GENESIS",
           "BAR_BUILT_FIELDS", "BLOBS_KEY"]
