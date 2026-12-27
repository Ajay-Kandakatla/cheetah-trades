"""🔬 With both switches off the short research is not there: the pass, the payloads and the imports are as they were
(spec §3.8 "Flag-off proof"). Every name here is invented."""
from __future__ import annotations

import ast
import copy
import inspect
import subprocess
import sys
from pathlib import Path

import pytest

from chart_maps import api as API
from chart_maps.gajjala import run as GR
from chart_maps.luk import constants as LC
from chart_maps.luk import run as LR
from chart_maps.luk import tab as LT
from chart_maps.luk.short_research import flags as SF
from tests import test_luk_run as TR
from tests.test_luk_api import client, live  # noqa: F401 — the route client and the live fan-out stub
from tests.test_luk_run import _shadow_by_default  # noqa: F401 — the autouse shadow fixture
from tests.test_luk_short_pass_2026_12_22 import mk_store

BACKEND = Path(LR.__file__).resolve().parents[2]
PKG = "short_research"
OWNER = {"X-User-Email": "own@example.com"}


@pytest.fixture
def owner(monkeypatch):
    import ollama_chat.api as OA
    monkeypatch.setattr(OA, "is_primary_admin", lambda e: e == OWNER["X-User-Email"])


# ── the switches and who may import ──────────────────────────────────────────────────────────────────────────────
def test_both_switches_are_literally_false():
    got = {n.targets[0].id: n.value.value for n in ast.parse(Path(SF.__file__).read_text(encoding="utf-8")).body
           if isinstance(n, ast.Assign)}
    assert got == {"RECORD_ON": False, "DISPLAY_ON": False}


def package_imports(src: str) -> list:
    """[(line, inside a function)] of every import that reaches the package."""
    out = []

    def walk(node, inside):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                names = [getattr(n, "module", None) or ""] + [a.name for a in n.names]
                if any(PKG in x.split(".") for x in names):
                    out.append((n.lineno, inside))
            walk(n, inside or isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
    walk(ast.parse(src), False)
    return out


def test_only_the_pass_and_the_api_import_it_and_only_inside_a_function():
    hits = {}
    for p in BACKEND.rglob("*.py"):
        rel = p.relative_to(BACKEND)
        if rel.parts[0] in (".venv", "tests", "scripts") or PKG in rel.parts:
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        if PKG in src and package_imports(src):
            hits[str(rel)] = package_imports(src)
    assert set(hits) == {"chart_maps/luk/run.py", "chart_maps/api.py"}
    assert all(inside for rows in hits.values() for _ln, inside in rows)


def test_NEGATIVE_the_import_walk_sees_a_top_level_import():
    assert package_imports("from .short_research import flags\ndef f():\n    from .luk.short_research import serve") == [
        (1, False), (3, True)]


def test_nothing_of_the_package_but_the_switches_loads_while_they_are_off():
    code = ("import sys\nfrom chart_maps import api as A\nfrom chart_maps.luk import run as R\n"
            "R._short_context_hook(None, None, {'ran': True}, None)\n"
            "out = {'track_record': {'side': 'short'}}\nA._luk_short_research_key(out, True)\n"
            "print(sorted(m.split('.')[-1] for m in sys.modules if '.short_research.' in m), out)")
    got = subprocess.run([sys.executable, "-W", "ignore", "-c", code], cwd=str(BACKEND), capture_output=True, text=True,
                         timeout=60)
    assert got.stdout.strip().splitlines()[-1] == "['flags'] {'track_record': {'side': 'short'}}", got.stderr[-500:]


# ── the pass ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_pass_body_does_not_know_the_research_and_the_hook_sits_after_the_cron_pass():
    assert PKG not in inspect.getsource(LR.run_pass) and PKG not in inspect.getsource(LR._short_step)
    src = inspect.getsource(LR.main)
    assert src.count("_short_context_hook(") == 1
    after = src[src.index("run_pass(now, store=st, deps=deps or Deps(), symbols=syms)"):]
    assert after.splitlines()[1].strip() == "_short_context_hook(st, now, out, syms)"


def _cron(monkeypatch, capsys, hook=None):
    """(exit code, stdout, every stored doc) of one real cron pass on a fixed clock."""
    st, colls = mk_store()
    with monkeypatch.context() as m:
        m.setattr(GR, "_utc", lambda now=None: TR.at("09:52") if now is None else now)
        m.setattr("secrets.token_hex", lambda *a: "t", raising=False)
        if hook is not None:
            m.setattr(LR, "_short_context_hook", hook)
        code = LR.main(["--json"], store=st, deps=TR.fake_deps(clock=lambda: 0.0))
    return code, capsys.readouterr().out, {k: copy.deepcopy(c.docs) for k, c in colls.items()}


def test_a_cron_pass_is_the_same_with_the_hook_and_without_it(monkeypatch, capsys):
    stub = []
    with_, without = _cron(monkeypatch, capsys), _cron(monkeypatch, capsys, hook=lambda *a: stub.append(a))
    assert with_[:2] == without[:2] and with_[0] == 0 and '"ran": true' in with_[1] and len(stub) == 1

    def clean(o):
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items() if k not in ("token", "holder", "owner")}
        return o
    assert clean(with_[2]) == clean(without[2]) and any(with_[2].values())


# ── the board ────────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def board(monkeypatch, live, owner):
    """The real board build over an empty store, once per question, so two answers can be compared byte for byte."""
    st, _ = mk_store()
    real, kept = LT.build, {}
    now = TR.at("10:00")

    def build(sub="", **k):
        key = (sub, k.get("span"), k.get("side"))
        if key not in kept:
            kept[key] = real(sub, store=st, now=now, **k)
        return copy.deepcopy(kept[key])
    monkeypatch.setattr(LT, "build", build)


@pytest.mark.parametrize("side", ["", "long", "short"])
def test_every_board_answer_is_the_same_with_the_key_helper_and_without_it(client, board, monkeypatch, side):
    subs = [k for k, _e, _l in LC.SUBS]
    first = {s: client.get("/chart-maps/luk", params={"sub": s, "side": side}, headers=OWNER).content for s in subs}
    monkeypatch.setattr(API, "_luk_short_research_key", lambda *a: None)
    assert first == {s: client.get("/chart-maps/luk", params={"sub": s, "side": side}, headers=OWNER).content for s in subs}
    assert all(PKG.encode() not in b for b in first.values())


@pytest.mark.parametrize("on,user,side,there", [
    (True, OWNER, "short", True), (True, OWNER, "long", False), (True, {"X-User-Email": "x@example.com"}, "short", False),
    (True, {}, "short", False), (1, OWNER, "short", False), (False, OWNER, "short", False)])
def test_the_link_shows_only_to_the_owner_on_the_short_side(client, board, monkeypatch, on, user, side, there):
    monkeypatch.setattr(SF, "DISPLAY_ON", on)
    tr = client.get("/chart-maps/luk", params={"sub": "track_record", "side": side}, headers=user).json()["track_record"]
    assert tr["side"] == side and (PKG in tr) is there
    if there:
        assert tr[PKG] == {"path": "/chart-maps/luk/short-research", "label": "🔬 Short research"}


@pytest.mark.parametrize("out", [None, [], {}, {"track_record": None}, {"track_record": {"side": "long"}}])
def test_NEGATIVE_the_key_helper_never_raises_and_never_adds_to_another_payload(monkeypatch, out):
    monkeypatch.setattr(SF, "DISPLAY_ON", True)
    before = copy.deepcopy(out)
    API._luk_short_research_key(out, True)
    assert out == before


def test_NEGATIVE_a_raising_link_leaves_the_board_as_it_was(monkeypatch):
    from chart_maps.luk.short_research import serve as SV

    def boom():
        raise RuntimeError("x")
    monkeypatch.setattr(SF, "DISPLAY_ON", True)
    monkeypatch.setattr(SV, "link_block", boom)
    out = {"track_record": {"side": "short"}}
    API._luk_short_research_key(out, True)
    assert out == {"track_record": {"side": "short"}}
