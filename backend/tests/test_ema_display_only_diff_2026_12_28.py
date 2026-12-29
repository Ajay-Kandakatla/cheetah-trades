"""The EMA 9 / 21 / 50 work changes DRAWINGS only (spec_all_charts §4 B, 2026-12-28).

Ajay, relayed: "Keep original SMA/VWAP/strategy 9/21 ... no duplicate lines or financial decision/gate changes". The older
`test_sst_live_unchanged.py` #2 compares two fixed old commits and says nothing about this diff; this file reads the real
one, from BASE_COMMIT to the last commit that touched this file (the working tree while it is uncommitted):

  * every protected file it changed is on the two lists below, and nothing else is (`trading/`, `push/`, `setups/`, the
    scanner files and the crontab are on no list);
  * each EDITED file, with the statements, dict keys, tuple members and arguments that carry a display name taken out, is
    its base version, definition by definition;
  * what is taken out is read too (`_unsafe`): it sets nothing the rest reads, EVERY statement of a `try` taken out is an
    import, a plain assign or a display call, its handlers only log, pass or set a display name, and no call in it, in its
    arguments or in a dropped dict value / keyword is anything but a display one or a pure read (PURE, `.get`).

NOT proved here: the BODY of a new display function (a name on DISPLAY) or of a NEW file, a function handed over without
being called (only `reader=` is checked), and any commit after the last one that touched this file. It skips without git.

A return value that passes through a drawing step cannot be taken out like that: WRAPPED undoes it by exact text, found
exactly once. A new protected file or a new wrapped return is added here BY NAME, never by widening a rule."""
from __future__ import annotations

import ast

import pytest

from tests import test_sst_live_unchanged as LIVE
from tests.test_sst_live_unchanged import _changed_between, _git, _protected_hits

BASE_COMMIT = "0f75261f"                    # the live build this work starts from
THIS = "backend/tests/test_ema_display_only_diff_2026_12_28.py"

NEW = tuple(f"backend/{p}.py" for p in ("chart_maps/ema_last", "chart_maps/ema_overlay", "supply_demand/index_ema",
                                        "supply_demand/index_header"))        # the last one only if the header work is in
EDITED = tuple(f"backend/{p}.py" for p in (
    "chart_maps/api", "chart_maps/board", "chart_maps/support", "chart_maps/card_charts", "chart_maps/luk/card_frames",
    "chart_maps/gajjala_watch/api", "chart_maps/gajjala_watch/runchart", "chart_maps/stockfessor/board",
    "supply_demand/demand_reentry", "supply_demand/index_zones"))

DISPLAY = {"EO", "ema_overlay", "index_ema", "ema_labels", "_with_50", "with_emas", "_gg_emas", "_gg_frame_emas",
           "_watch_emas", "_zone_emas", "_ema_50", "_ema_minutes", "_warm_frame", "_warm_nine", "_unbroken", "ema_raw",
           "ema_frame"}
PURE = {"list", "type"}                     # the only other calls a statement taken out may make, with `.get` on a value
LOGS = {"debug", "info", "warning"}

_LCF, _IZ = "backend/chart_maps/luk/card_frames.py", "backend/supply_demand/index_zones.py"
WRAPPED = {                                 # {path: ((text at the tip, text at the base), ...)}
    "backend/chart_maps/support.py": (("raw=ema_raw)", "raw=live_raw)"),),      # the same minutes, loaded once
    _LCF: (
        ("    blk = _block(sym, tf, bars=bars, curves=curves, markers=markers, lines=lines,",
         "    return (_block(sym, tf, bars=bars, curves=curves, markers=markers, lines=lines,"),
        ("ema_blink=blink, as_of_et=_hhmm_et(bars))\n    f = F.frame(tf)\n"
         "    return _with_50(blk, f, f.today.start, f.today.stop, tf), end",
         "ema_blink=blink, as_of_et=_hhmm_et(bars)), end)"),
        ("    blk = _block(sym, tf, bars=bars, curves=curves, markers=[], lines=list(card_lines), bands=[], vol_avg=None,",
         "    return _block(sym, tf, bars=bars, curves=curves, markers=[], lines=list(card_lines), bands=[], vol_avg=None,"),
        ("    return _with_50(blk, f, 0, len(f), tf)\n", "")),
    _IZ: (
        ("    frames = IE.histories(reads)\n", ""),
        ("IE.with_ema(with_progress(", "with_progress("),
        ("rows.get(sym), session=session),\n                            frames.get(sym), rows.get(sym), session=session)",
         "rows.get(sym), session=session)")),
}


# ── the comparison ───────────────────────────────────────────────────────────────────────────────────────────────
def _names(node):
    for x in ast.walk(node):
        if isinstance(x, ast.Name):
            yield x.id
        elif isinstance(x, ast.Attribute):
            yield x.attr
        elif isinstance(x, ast.alias):
            yield from (x.name.split(".")[-1], x.asname or "")
        elif isinstance(x, ast.ImportFrom):
            yield (x.module or "").split(".")[-1]
        elif isinstance(x, ast.Constant) and isinstance(x.value, str):
            yield x.value
        elif isinstance(x, ast.arg):
            yield x.arg


def _shown(node) -> bool:
    return bool(DISPLAY & set(_names(node)))


_LEAF = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Import, ast.ImportFrom)


class _Keywords(ast.NodeTransformer):
    """Display keyword arguments off every call: `_attach_ma(tile, frame, ema_frame=...)` is the base's own statement.
    `values` keeps what they held: it still runs, so it is read by `_unsafe`."""

    def __init__(self, values: list):
        self.values = values

    def visit_Call(self, node):
        self.generic_visit(node)
        self.values += [k.value for k in node.keywords if k.arg in DISPLAY]
        node.keywords = [k for k in node.keywords if k.arg not in DISPLAY]
        return node


def _is_drawing(stmt) -> bool:
    """A statement to take out: a leaf that carries a display name, or a `try` opened by one."""
    if isinstance(stmt, ast.Try):
        return isinstance(stmt.body[0], _LEAF) and _shown(stmt.body[0])
    return isinstance(stmt, _LEAF) and _shown(stmt)


class _Strip(_Keywords):
    def __init__(self):
        super().__init__([])
        self.dropped = []

    def generic_visit(self, node):
        for field, v in ast.iter_fields(node):
            if isinstance(v, list) and v and isinstance(v[0], ast.stmt):
                keep = []
                for s in v:
                    s = _Keywords(self.values).visit(s)
                    if _is_drawing(s):
                        self.dropped.append(s)
                    else:
                        keep.append(self.visit(s))
                setattr(node, field, keep)
            elif isinstance(v, list):
                setattr(node, field, [self.visit(x) if isinstance(x, ast.AST) else x for x in v])
            elif isinstance(v, ast.AST):
                setattr(node, field, self.visit(v))
        return node

    def visit_Dict(self, node):
        self.generic_visit(node)
        shown = [isinstance(k, ast.Constant) and k.value in DISPLAY for k in node.keys]
        self.values += [v for v, out in zip(node.values, shown) if out]
        kept = [(k, v) for k, v, out in zip(node.keys, node.values, shown) if not out]
        node.keys, node.values = [k for k, _v in kept], [v for _k, v in kept]
        return node

    def visit_Tuple(self, node):
        self.generic_visit(node)
        node.elts = [e for e in node.elts if not (isinstance(e, ast.Constant) and e.value in DISPLAY)]
        return node

    visit_List = visit_Tuple

    def visit_arguments(self, node):
        self.generic_visit(node)
        self.values += [d for a, d in zip(node.kwonlyargs, node.kw_defaults) if a.arg in DISPLAY and d is not None]
        kept = [(a, d) for a, d in zip(node.kwonlyargs, node.kw_defaults) if a.arg not in DISPLAY]
        node.kwonlyargs, node.kw_defaults = [a for a, _d in kept], [d for _a, d in kept]
        return node


def _root(call) -> str:
    f = call.func
    while isinstance(f, ast.Attribute):
        f = f.value
    return f.id if isinstance(f, ast.Name) else ""


def _threaded(call) -> bool:
    """`asyncio.get_running_loop().run_in_executor(None, <display function>, ...)`."""
    return (isinstance(call, ast.Call) and ast.unparse(call.func) == "asyncio.get_running_loop().run_in_executor"
            and len(call.args) > 1 and isinstance(call.args[1], ast.Name) and call.args[1].id in DISPLAY)


def _calls(node, modules) -> list:
    """The calls (and awaits, yields, `:=`, lambdas) under `node` that are neither a display one nor a pure read."""
    bad, ok = [], set()
    for x in ast.walk(node):
        if _threaded(x):
            ok |= {id(x), id(x.func.value)}
        elif isinstance(x, ast.Await) and _threaded(x.value):
            ok.add(id(x))
    for x in ast.walk(node):
        if id(x) in ok:
            continue
        if isinstance(x, (ast.Await, ast.Yield, ast.YieldFrom, ast.NamedExpr, ast.Lambda)):
            bad.append(ast.unparse(x))
        elif isinstance(x, ast.Call):
            f, root = x.func, _root(x)
            own = root in DISPLAY or (isinstance(f, ast.Attribute) and f.attr in DISPLAY)
            pure = (f.id in PURE if isinstance(f, ast.Name) else
                    isinstance(f, ast.Attribute) and f.attr == "get" and root not in modules)
            if not (own or pure):
                bad.append(ast.unparse(x))
            bad += [f"reader={ast.unparse(k.value)}" for k in x.keywords if k.arg == "reader"
                    and not _shown(k.value) and not (isinstance(k.value, ast.Constant) and k.value.value is None)]
    return bad


def _is_log(s) -> bool:
    v = s.value if isinstance(s, ast.Expr) else None
    return (isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and v.func.attr in LOGS
            and isinstance(v.func.value, ast.Name) and v.func.value.id == "log")


def _sets_display(s) -> bool:
    return isinstance(s, ast.Assign) and all(isinstance(t, ast.Name) and t.id in DISPLAY for t in s.targets)


def _unsafe(dropped, values, modules) -> list:
    """What a taken-out piece does besides drawing: every statement of a `try`, its handlers, every call and argument."""
    bad = [c for v in values for c in _calls(v, modules)]
    for d in dropped:
        if not isinstance(d, ast.Try):
            bad += _calls(d, modules)
            continue
        for s in d.body:
            plain = isinstance(s, (ast.Import, ast.ImportFrom, ast.Assign))
            call = s.value.value if isinstance(s, ast.Expr) and isinstance(s.value, ast.Await) else getattr(s, "value", None)
            drawn = isinstance(s, ast.Expr) and isinstance(call, ast.Call) and (_shown(call.func) or _threaded(call))
            bad += _calls(s, modules) if plain or drawn else [ast.unparse(s)]
        for h in d.handlers:
            for s in h.body:
                if _is_log(s):
                    bad += [c for a in [*s.value.args, *(k.value for k in s.value.keywords)] for c in _calls(a, modules)]
                elif _sets_display(s):
                    bad += _calls(s, modules)
                elif not isinstance(s, ast.Pass):
                    bad.append(ast.unparse(s))
        bad += [ast.unparse(s) for s in [*d.orelse, *d.finalbody]]
    return bad


def _feeds(dropped, rest) -> list:
    """What a statement taken out hands to the code that stays: a name it reads, a key or attribute that is not a display
    one, or a call on something else (`rows.append(EO...)`)."""
    stores = {x.id for d in dropped for x in ast.walk(d) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
    stores |= {(a.asname or a.name).split(".")[0] for d in dropped for a in ast.walk(d) if isinstance(a, ast.alias)}
    loads = {x.id for x in ast.walk(rest) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load)}
    bad = sorted((stores & loads) - DISPLAY)
    for d in dropped:
        for x in ast.walk(d):
            if isinstance(x, ast.Subscript) and isinstance(x.ctx, ast.Store) and not _shown(x.slice):
                bad.append(ast.unparse(x))
            elif isinstance(x, ast.Attribute) and isinstance(x.ctx, ast.Store) and x.attr not in DISPLAY:
                bad.append(ast.unparse(x))
        if isinstance(d, ast.Expr):
            v = d.value.value if isinstance(d.value, ast.Await) else d.value
            if not isinstance(v, ast.Call) or not (_root(v) in DISPLAY or _threaded(v)):
                bad.append(ast.unparse(d))
    return bad


def _definitions(src: str) -> dict:
    out: dict = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            continue
        name = getattr(n, "name", None) or ast.unparse(
            n.targets[0] if isinstance(n, ast.Assign) else n.target if isinstance(n, ast.AnnAssign) else n)
        body = getattr(n, "body", None)
        if isinstance(body, list) and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            n.body = body[1:] or [ast.Pass()]
        while name in out:
            name += "'"                     # a second definition of the same name is compared too
        out[name] = n
    return out


def compare(base: str, tip: str) -> list:
    """[(definition, what is wrong)]; [] = the tip is the base plus drawings."""
    a, b, bad = _definitions(base), _definitions(tip), []
    modules = {(x.asname or x.name).split(".")[0] for x in ast.walk(ast.parse(tip)) if isinstance(x, ast.alias)}
    for name in sorted(set(a) | set(b)):
        if name not in b:
            bad.append((name, "removed"))
        elif name not in a:
            imported = isinstance(b[name], (ast.Import, ast.ImportFrom)) and _shown(b[name])
            if not imported and name not in DISPLAY:
                bad.append((name, "new and not a display name"))
        elif ast.dump(a[name]) != ast.dump(b[name]):
            strip = _Strip()
            rest = strip.visit(b[name])
            if ast.dump(rest) != ast.dump(a[name]):
                bad.append((name, "differs after the drawings are taken out"))
            elif _feeds(strip.dropped, rest):
                bad.append((name, "a drawing feeds " + ", ".join(_feeds(strip.dropped, rest))))
            elif _unsafe(strip.dropped, strip.values, modules):
                bad.append((name, "not a drawing: " + ", ".join(_unsafe(strip.dropped, strip.values, modules))))
    return bad


def unwrap(path: str, tip: str, table=WRAPPED) -> str:
    for text, was in table.get(path, ()):
        assert tip.count(text) == 1, f"{path}: {tip.count(text)} times, not once: {text!r}"
        tip = tip.replace(text, was)
    return tip


def unlisted(paths) -> list:
    return [p for p in _protected_hits(paths) if p not in NEW + EDITED]


# ── the real diff ────────────────────────────────────────────────────────────────────────────────────────────────
def _tip():
    """The last commit that touched this file, or None = the working tree, while this file is not committed as it is."""
    if _git("status", "--porcelain", "--", THIS).strip():
        return None
    return _git("log", "-1", "--format=%H", "--", THIS).strip() or None


@pytest.fixture(scope="module")
def tip():
    return _tip()


def _changed(tip) -> list:
    if tip is not None:
        return _changed_between(BASE_COMMIT, tip)
    return sorted(set(_git("diff", "--name-only", BASE_COMMIT).split())
                  | set(_git("ls-files", "--others", "--exclude-standard").split()))


def _at(tip, path: str) -> str:
    return (LIVE.REPO / path).read_text(encoding="utf-8") if tip is None else _git("show", f"{tip}:{path}")


def test_every_protected_file_this_work_changed_is_on_the_list(tip):
    changed = _changed(tip)
    assert unlisted(changed) == []
    assert set(EDITED) <= set(changed)                              # not vacuous: each listed edit is really in the range
    at_base = set(_git("ls-tree", "-r", "--name-only", BASE_COMMIT, "--", *NEW).split())
    assert at_base == set()                                         # a NEW file replaces nothing


@pytest.mark.parametrize("path", EDITED)
def test_an_edited_protected_file_is_its_base_plus_drawings(tip, path):
    assert compare(_git("show", f"{BASE_COMMIT}:{path}"), unwrap(path, _at(tip, path))) == []


# ── NEGATIVES: it goes red ───────────────────────────────────────────────────────────────────────────────────────
SRC = '''T = 5
KEYS = ("bars", "curves")
def gate(x, rows):
    y = x > T
    return {"ok": y}
'''
Y = "    y = x > T\n"
TRY = "    try:\n        {}\n    except Exception:\n        {}\n"


@pytest.mark.parametrize("a,b", [
    ("T = 5", "T = 4"),                                              # a moved threshold
    ("x > T", "x >= T"),                                             # a changed comparison
    ("    y = x > T\n", "    y = x > T\n    y = EO.attach(x)\n"),      # an EMA value fed into a result
    ("    y = x > T\n", "    y = x > T\n    rows[0]['px'] = EO.attach(x)\n"),
    ("    y = x > T\n", "    y = x > T\n    rows.append(EO.attach(x))\n"),
    ("    y = x > T\n", "    y = x > T\n    try:\n        y = EO.attach(x)\n    except Exception:\n        pass\n"),
    ("    y = x > T\n", "    if EO.attach(x):\n        y = x > T\n"),
    ('{"ok": y}', '{"ok": y, "ema_note": 1}'),
    ("def gate", "def helper():\n    return EO.attach(1)\ndef gate"),
    ("def gate", "def gate(x, rows):\n    return 1\ndef gate"),
    ('KEYS = ("bars", "curves")\n', ""),
    # beside or inside a display call (verification W1, 2026-12-28)
    (Y, Y + TRY.format("EO.attach(x)\n        push.send(rows)", "pass")),
    (Y, Y + TRY.format("EO.attach(x)\n        rows.clear()", "pass")),
    (Y, Y + TRY.format("EO.attach(x)\n        rows.sort(key=len)", "pass")),
    (Y, Y + TRY.format("EO.attach(x)\n        if x:\n            return {}", "pass")),
    (Y, Y + TRY.format("EO.attach(x)\n        for r in rows:\n            r.clear()", "pass")),
    (Y, Y + TRY.format("EO.attach(x)\n        del rows[0]", "pass")),
    (Y, Y + TRY.format("EO.attach(x)\n        n = push.send(rows)", "pass")),
    (Y, Y + TRY.format("EO.attach(x)\n        from a import b as T", "pass")),
    (Y, Y + TRY.format("EO.attach(x)", "push.send(rows)")),
    (Y, Y + TRY.format("EO.attach(x)", "log.debug(push.send(rows))")),
    (Y, Y + TRY.format("EO.attach(x)", "return None")),
    (Y, Y + TRY.format("EO.attach(x)", "pass\n    else:\n        push.send(rows)")),
    (Y, Y + TRY.format("EO.attach(x)", "pass\n    finally:\n        push.send(rows)")),
    (Y, Y + "    EO.attach(broker.submit_order(x))\n"),
    (Y, Y + "    EO.attach(rows.pop())\n"),
    (Y, Y + "    EO.attach(x, reader=broker.submit_order)\n"),
    (Y, Y + "    ema_raw = broker.submit_order(x)\n"),
    (Y, Y + "    import requests\n    EO.attach(requests.get(x))\n"),
    ('{"ok": y}', '{"ok": y, "ema_overlay": broker.submit_order(x)}'),
    ("def gate(x, rows)", "def gate(x, rows, *, ema_frame=broker.submit_order(1))"),
])
def test_NEGATIVE_a_change_that_is_not_a_drawing_is_red(a, b):
    assert SRC.count(a) == 1 and compare(SRC, SRC.replace(a, b)) != []


@pytest.mark.parametrize("a,b", [
    ("    y = x > T\n", "    y = x > T\n    EO.attach(x)\n"),
    ("    y = x > T\n", "    y = x > T\n    try:\n        EO.attach(x)\n    except Exception:\n        pass\n"),
    (Y, Y + TRY.format("from a import b\n        EO.attach(x)".replace("a import b", "chart_maps import ema_overlay as EO"),
                       "log.debug('no line: %s', type(x))")),
    (Y, Y + TRY.format("EO.attach([r for r in list(rows) if r.get('bars')], reader=EO.read_minutes)", "ema_frame = None")),
    ('{"ok": y}', '{"ok": y, "ema_overlay": EO.from_closes(x, 0, 1)}'),
    ('"curves")', '"curves", "ema_overlay")'),
    ("def gate(x, rows)", "def gate(x, rows, *, ema_frame=None)"),
    ("T = 5", "from chart_maps import ema_overlay as EO\nT = 5"),
])
def test_a_drawing_alone_is_green(a, b):
    assert SRC.count(a) == 1 and compare(SRC, SRC.replace(a, b)) == []


@pytest.mark.parametrize("path", ["backend/trading/auto_entry.py", "backend/push/hooks.py", "backend/setups/cheat.py",
                                  "backend/sepa/scanner.py", "backend/crontab", "backend/chart_maps/gajjala/tab.py",
                                  "backend/chart_maps/luk/tier_boxes.py", "backend/supply_demand/price_zones.py"])
def test_NEGATIVE_an_unlisted_protected_file_is_red(path):
    assert unlisted([path, *EDITED, "backend/common_watch/frames.py"]) == [path]


def test_NEGATIVE_a_listed_text_that_is_missing_or_there_twice_is_red():
    table = {"p": (("raw=ema_raw)", "raw=live_raw)"),)}
    assert unwrap("p", "f(raw=ema_raw)", table) == "f(raw=live_raw)"
    for tip in ("f(raw=other)", "f(raw=ema_raw); g(raw=ema_raw)"):
        with pytest.raises(AssertionError):
            unwrap("p", tip, table)


def test_NEGATIVE_a_real_threshold_moved_in_an_edited_file_is_red(tip):
    """The real demand_reentry with one number moved: the comparison sees it through the drawings around it."""
    path = "backend/supply_demand/demand_reentry.py"
    base, now = _git("show", f"{BASE_COMMIT}:{path}"), _at(tip, path)
    line = next(x for x in now.splitlines() if x.startswith("SERIES_BARS_DEFAULT = "))
    moved = now.replace(line, "SERIES_BARS_DEFAULT = 1")
    assert [n for n, _w in compare(base, moved)] == ["SERIES_BARS_DEFAULT"]


API = "backend/chart_maps/api.py"
LUK_LINE = "            EO.attach_minutes([(t, LUK.primary) for t in drawn]"
LUK_LOG = '            log.debug("chart-maps/luk: ema overlay failed: %s", type(exc).__name__)\n'


@pytest.mark.parametrize("old,new", [
    # the verifier's own plant: a sort and an order beside the display call
    (LUK_LINE, "            tiles.sort(key=lambda t: t['symbol'])\n            from trading import broker as BK\n"
               "            BK.submit_order('X', 1)\n" + LUK_LINE),
    (LUK_LOG, LUK_LOG + "            from push import hooks as PH\n            PH.send(tiles)\n"),            # in the handler
    (LUK_LINE, LUK_LINE.replace("for t in drawn", "for t in rank_again(drawn)")),                       # in an argument
])
def test_NEGATIVE_code_planted_beside_the_real_luk_drawing_is_red(tip, old, new):
    """On a scratch copy of api.py's text; the file itself is never touched."""
    base, now = _git("show", f"{BASE_COMMIT}:{API}"), unwrap(API, _at(tip, API))
    assert now.count(old) == 1 and compare(base, now) == []
    bad = compare(base, now.replace(old, new))
    assert [n for n, _w in bad] == ["chart_maps_luk"] and "not a drawing" in bad[0][1]
