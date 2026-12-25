"""🧭 Entry feed B1 — the schema: ids, the once-per-day key, the §4 map, the isolation guards (spec 2026-12-23 §5 B1)."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from chart_maps.entry_feed import constants as EC
from chart_maps.entry_feed import schema as SC
from tests.test_entry_feed_normalize_2026_12_23 import (HALTS_OK, build_gg, build_luk, build_sf, gg_doc, gg_read,
                                                        gg_store, luk_doc, luk_short_doc, luk_store, sf_db, sf_doc)

PKG = Path(__file__).resolve().parents[1] / "chart_maps" / "entry_feed"
FILES = sorted(PKG.glob("*.py"))
ID_ARGS = ("gajjala", "gajjala", "long", "bull_flag", "akan", "2026-12-22", "5m", "2026-12-22 10:05")


def test_same_inputs_same_id_and_shape():
    a, b = SC.candidate_id(*ID_ARGS), SC.candidate_id(*ID_ARGS)
    assert a == b and a.startswith(EC.ID_PREFIX) and len(a) == len(EC.ID_PREFIX) + EC.ID_HASH_LEN
    assert SC.candidate_id(*ID_ARGS[:4], "AKAN", *ID_ARGS[5:]) == a          # the symbol is upper-cased


def test_new_entry_bar_new_id_same_setup_day_key():
    a = SC.candidate_id(*ID_ARGS)
    b = SC.candidate_id(*ID_ARGS[:-1], "2026-12-22 10:35")
    assert a != b
    k = SC.setup_day_key("2026-12-22", "akan", "gajjala", "long", "bull_flag")
    assert k == "2026-12-22|AKAN|gajjala|long|bull_flag"
    st, _ = gg_store([gg_doc()])
    c1 = build_gg(st, extra=HALTS_OK)["candidates"]["long"][0]
    st2, _ = gg_store([gg_doc(setups={"bull_flag": gg_read(entry_bar_t="2026-12-22 10:35")})])
    c2 = build_gg(st2, extra=HALTS_OK)["candidates"]["long"][0]
    assert c1["id"] != c2["id"] and c1["setup_day_key"] == c2["setup_day_key"] == k


def test_no_entry_bar_is_pending_and_differs_from_any_bar():
    p = SC.candidate_id(*ID_ARGS[:-1], None)
    assert p == SC.candidate_id(*ID_ARGS[:-1], EC.ID_PENDING) and p != SC.candidate_id(*ID_ARGS)


@pytest.mark.parametrize("strategy,side", [("gajjala", "long"), ("luk", "long"), ("luk", "short"),
                                           ("stockfessor", "long")])
def test_every_mapped_state_is_a_feed_state(strategy, side):
    for native in SC.MAP[(strategy, side)]:
        for kw in ({}, {"pushable": True}, {"chase": True}, {"has_entry": True}):
            assert SC.feed_state(strategy, side, native, **kw) in SC.FEED_STATES


def test_unknown_words_map_to_unknown_never_watching():
    for args in [("gajjala", "long", "brand_new"), ("gajjala", "long", None), ("gajjala", "long", 3),
                 ("gajjala", "short", "aplus"), ("nobody", "long", "none"), ("luk", "long", "")]:
        assert SC.feed_state(*args) == "unknown"


def test_aplus_is_current_only_when_pushable_is_exactly_true():
    assert SC.feed_state("gajjala", "long", "aplus", pushable=True) == "current_aplus"
    for p in (False, None, 1, "yes"):
        assert SC.feed_state("gajjala", "long", "aplus", pushable=p) == "previous_aplus"


def test_lane_states_are_never_feed_states():
    assert "entered" not in SC.FEED_STATES and "closed" not in SC.FEED_STATES


def test_constants_defaults():
    assert EC.ENTRY_FEED_PUBLISH_ON is False
    assert EC.FEED_SCHEMA == 1
    from chart_maps.gajjala import constants as GC
    assert EC.FEED_EVENTS_TTL_DAYS == GC.LEDGER_TTL_DAYS == 30


# ── isolation guards ─────────────────────────────────────────────────────────────────────────────────────────
def _imports(tree) -> list:
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            out.append(n.module or "")
        elif isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if name in ("import_module", "__import__") and n.args and isinstance(n.args[0], ast.Constant):
                out.append(str(n.args[0].value))
    return out


def test_entry_feed_never_imports_the_pounce_lane():
    assert FILES, "no entry_feed files found"
    for p in FILES:
        src = p.read_text()
        tree = ast.parse(src)
        for mod in _imports(tree):
            assert "pounce" not in mod, (p.name, mod)
        assert "trading.pounce" not in src and "from trading import pounce" not in src, p.name
        for n in ast.walk(tree):                                # no attribute read of the lane's switch either
            assert not (isinstance(n, ast.Name) and n.id == "POUNCE_ELIGIBLE"), p.name
            assert not (isinstance(n, ast.Attribute) and n.attr == "POUNCE_ELIGIBLE"), p.name


def test_entry_feed_never_imports_a_sender_or_broker():
    banned = ("push.", "trading.broker", "trading.exit_engine", "requests", "httpx", "urllib")
    for p in FILES:
        for mod in _imports(ast.parse(p.read_text())):
            assert not any(mod == b.rstrip(".") or mod.startswith(b) for b in banned), (p.name, mod)


BANNED_KEYS = ("email", "owner", "account", "holding", "position", "broker", "order_id", "client_order", "api_key",
               "secret", "token", "password", "env")


def _keys(x, out):
    if isinstance(x, dict):
        for k, v in x.items():
            out.add(str(k).lower())
            _keys(v, out)
    elif isinstance(x, list):
        for v in x:
            _keys(v, out)
    return out


def test_no_email_holdings_broker_ids_or_env_in_the_feed():
    st, _ = gg_store([gg_doc(ctx={"float": {"text": "x"}, "owner": "someone@example.com"})])
    lk, _ = luk_store([luk_doc()], [luk_short_doc()])
    rows = (build_gg(st, extra=HALTS_OK)["candidates"]["long"] + build_luk(lk)["candidates"]["long"]
            + build_luk(lk)["candidates"]["short"] + build_sf(sf_db([sf_doc()]))["candidates"]["long"])
    keys = _keys(rows, set())
    for k in keys:
        assert not any(b in k for b in BANNED_KEYS), k
    blob = json.dumps(rows, default=str)
    assert "@" not in blob                                      # no address of any kind is copied off a read doc
