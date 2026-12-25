"""Pounce C1 — params, flags and types (spec_CDE rev 4 §C1). Nothing enabled; every house number by name or copied
with a parity test here (tests/ may read trading.gajjala_entry; Pounce may not)."""
from __future__ import annotations

import ast
import io
import tokenize
from datetime import time as dtime
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from chart_maps.gajjala import alerts as GA
from chart_maps.gajjala import constants as GC
from chart_maps.luk import constants as LC
from chart_maps.stockfessor import rules as SFR
from scalping import costs as SC
from scalping import nbbo as NB
from trading import broker_sim
from trading.pounce import params as P
from trading.pounce import types as T

BACKEND = Path(__file__).resolve().parents[1]
POUNCE = BACKEND / "trading" / "pounce"
PARAMS_SRC = (POUNCE / "params.py").read_text()
FLAGS = ("GG_LONG", "LUK_LONG", "LUK_SHORT", "SF_LONG", "LUK_INVERSE_ETF")


def _module_literals(path: Path) -> dict:
    """Top-level NAME = <literal> assignments of a source file, read by AST (never imported)."""
    out = {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


GG_LANE = _module_literals(BACKEND / "trading" / "gajjala_entry.py")


# ═════════════════════════════════════════════ flags (HIS-A1)
def test_all_flags_false():
    assert tuple(P.STRATEGY_FLAGS) == FLAGS == T.STRATEGY_KEYS
    assert all(v is False for v in P.STRATEGY_FLAGS.values())
    assert P.POUNCE_ENABLED is False


def test_NEGATIVE_no_flag_is_truthy_in_any_form():
    assert not any(P.STRATEGY_FLAGS.values())
    assert [type(v) for v in P.STRATEGY_FLAGS.values()] == [bool] * 5
    assert type(P.POUNCE_ENABLED) is bool


def test_strategy_of_and_vehicle():
    assert P.STRATEGY_OF == {"GG_LONG": ("gajjala", "long"), "LUK_LONG": ("luk", "long"),
                             "LUK_SHORT": ("luk", "short"), "SF_LONG": ("stockfessor", "long"),
                             "LUK_INVERSE_ETF": ("luk", "long")}
    assert P.VEHICLE_OF == {"LUK_INVERSE_ETF": "inverse_etf"} and P.VEHICLE_DEFAULT == "stock"
    assert P.THESIS_SIDE_OF == {"LUK_INVERSE_ETF": "short"}
    assert set(P.STRATEGY_OF) == set(P.STRATEGY_FLAGS) == set(P.POUNCE_LIMIT_RULE)


def test_NEGATIVE_inverse_etf_is_a_buy_never_a_short_sale():
    assert P.STRATEGY_OF["LUK_INVERSE_ETF"][1] == "long"
    assert P.POUNCE_LIMIT_RULE["LUK_INVERSE_ETF"] == "max_entry"


# ═════════════════════════════════════════════ every default (the §C1 table)
def test_allocation_risk_venues():
    assert P.POUNCE_ALLOCATION_USD == Decimal("50000") and isinstance(P.POUNCE_ALLOCATION_USD, Decimal)
    assert P.POUNCE_RISK_USD == Decimal("10") and isinstance(P.POUNCE_RISK_USD, Decimal)
    assert P.POUNCE_VENUES == ("mock", "pounce_sim")


def test_NEGATIVE_alpaca_is_not_a_venue():
    assert not any("alpaca" in v.lower() for v in P.POUNCE_VENUES)


def test_signal_max_age_none():
    assert P.POUNCE_SIGNAL_MAX_AGE_SEC is None


def test_b_time_reasons_are_bs_own_words():
    assert P.B_TIME_REASONS == ("not_fresh", "expired", "not_same_session", "pass_stale")
    src = (BACKEND / "chart_maps" / "entry_feed" / "build.py").read_text()
    for r in P.B_TIME_REASONS:
        assert f'"{r}"' in src


def test_NEGATIVE_rule_reasons_are_not_time_reasons():
    for r in ("no_stop", "stop_not_structural", "no_max_entry", "modeled", "future_bar"):
        assert r not in P.B_TIME_REASONS


def test_slippage_parity_with_house_sim():
    assert P.POUNCE_GAP_SLIPPAGE_PCT == broker_sim.SIM_SLIPPAGE_PCT == 0.1
    assert P.POUNCE_INTRADAY_SLIPPAGE_PCT == broker_sim.SIM_SLIPPAGE_PCT


def test_quote_spread_cost():
    assert P.POUNCE_REPLAY_QUOTE_SOURCE == "massive_v3_quotes" and P.POUNCE_REPLAY_QUOTE_FALLBACK == "bar_synth"
    assert P.POUNCE_REPLAY_QUOTE_SOURCE in T.QUOTE_BASES and P.POUNCE_REPLAY_QUOTE_FALLBACK in T.QUOTE_BASES
    assert P.POUNCE_QUOTE_MAX_AGE_SEC == GC.BAR_SETTLE_SEC == 30
    assert P.POUNCE_MAX_SPREAD_FRAC_OF_R == NB.SPREAD_VS_TARGET_KILL == 0.25
    assert P.POUNCE_COST_MODEL is SC.round_trip_cost_pct
    assert P.POUNCE_LIMIT_RULE == {"GG_LONG": "max_entry", "LUK_LONG": "max_entry", "LUK_SHORT": "min_entry",
                                   "SF_LONG": "ask", "LUK_INVERSE_ETF": "max_entry"}


def test_spread_label_research_default():
    lab = P.POUNCE_MAX_SPREAD_LABEL
    assert lab.startswith("RESEARCH DEFAULT") and "not a proven rule" in lab and "UNMEASURED" in lab
    assert "0.25R" in lab


def test_NEGATIVE_spread_label_never_calls_it_a_rule():
    assert "proven rule" not in P.POUNCE_MAX_SPREAD_LABEL.replace("not a proven rule", "")


def test_lane_behaviour_defaults():
    assert P.POUNCE_UNDER_TRIGGER == "wait"
    assert P.POUNCE_TRANSIENT_RECHECK is True and P.POUNCE_ONCE_PER_SETUP_DAY is True
    assert P.POUNCE_THESIS_ORDER == ("LUK_SHORT", "LUK_INVERSE_ETF")
    assert P.POUNCE_MAX_RESUBMITS == 0
    assert P.POUNCE_HALT_UNKNOWN == "refuse"
    assert P.POUNCE_HALT_COVERAGE_MAX_AGE_SEC == GA.MAX_ENTRY_AGE_SEC == 330
    assert P.POUNCE_TICK_MAX_GAP_SEC is None
    assert P.POUNCE_EXIT_ORDER == "bounded" and P.POUNCE_EXIT_BOUND_TICKS is None
    assert P.POUNCE_SHADOW_PLAN is True


def test_gg_lane_parity_flatten_cutoff_fill_wait():
    assert P.POUNCE_GG_FLATTEN_BEFORE_CLOSE_MIN == GG_LANE["GAJJALA_FLATTEN_BEFORE_CLOSE_MIN"] == 5
    assert P.POUNCE_GG_ENTRY_CUTOFF_BEFORE_CLOSE_MIN == GG_LANE["GAJJALA_ENTRY_CUTOFF_BEFORE_CLOSE_MIN"] == 30
    assert P.POUNCE_FILL_WAIT_SEC == GG_LANE["GAJJALA_FILL_WAIT_SEC"] == 180


def test_gg_defaults():
    assert P.POUNCE_GG_WINDOW_OPEN_ET == GC.LEDGER_FILL_FROM_ET == dtime(9, 45)
    assert P.POUNCE_GG_ADD_ON is False
    assert P.POUNCE_GG_ENTRY_FRAC == Fraction(1, 2)
    assert P.POUNCE_GG_MGMT == ("stop", "breakeven", "trail", "partial", "flatten")


def test_sf_parity_and_defaults():
    assert P.POUNCE_SF_STOP_PCT == SFR.SF_STOP_PCT == 8.0
    assert P.POUNCE_SF_STOP_LABEL == "rule_pct"
    assert P.POUNCE_SF_EXIT_RULE == SFR.SF_EXIT_RULE == "s3_partials"
    assert P.POUNCE_SF_MIN_1M_SHARES == 200_000
    assert P.POUNCE_SF_1M_BAR == "last_closed"
    assert P.POUNCE_SF_FLOAT_ROTATION is None and P.POUNCE_SF_ADDS is False


def test_NEGATIVE_sf_stop_is_never_called_structural():
    assert "structural" not in P.POUNCE_SF_STOP_LABEL


def test_luk_parity_and_defaults():
    assert LC.LUK_PARTIAL_R == (3, 5) and LC.LUK_TRIM_PCT == 15
    assert P.POUNCE_LUK_PARTIALS == ((3, Fraction(15, 100)), (5, Fraction(15, 100)))
    assert P.POUNCE_LUK_EXIT == LC.LUK_EXIT_RULE == "first_daily_close_below_ema9"
    assert P.POUNCE_LUK_EXIT_EXEC == "pre_close_provisional"
    assert P.POUNCE_LUK_EXIT_EXEC_MODES == ("pre_close_provisional", "next_open")
    assert P.POUNCE_LUK_TRAIL_EMA == LC.LUK_TRAIL_EMAS[0] == 9
    assert P.POUNCE_LUK_SHORT_EXIT == LC.LUK_SHORT_EXIT_RULE == "first_daily_close_above_ema9"
    assert P.POUNCE_LUK_SHORT_PARTIALS is None
    assert P.POUNCE_LUK_SHORT_MIN_ENTRY == "hod_minus_no_chase" and LC.LUK_NO_CHASE_PCT == 3.0
    assert P.POUNCE_LUK_MAX_HOLD_SESSIONS is None
    assert P.POUNCE_STOP_SESSION == "rth"
    assert P.POUNCE_INVERSE_ETF_MAP == LC.LUK_SHORT_VEHICLES == {"SOXX": "SOXS", "GDX": "DUST"}


def test_NEGATIVE_no_fixed_1555_anywhere_in_params():
    assert "15:55" not in PARAMS_SRC and "dtime(15, 55)" not in PARAMS_SRC


def test_shorts_defaults():
    assert P.POUNCE_SHORT_MARGIN_MULT == Decimal("1.5") and isinstance(P.POUNCE_SHORT_MARGIN_MULT, Decimal)
    assert P.POUNCE_BORROW_SOURCE == "ibkr_usa_txt"
    assert P.POUNCE_BORROW_MAX_AGE_MIN is None and P.POUNCE_BORROW_DAYS_PER_YEAR is None
    assert P.POUNCE_SHORT_BORROW_PLAN_SESSIONS == 3
    assert P.POUNCE_LOCATE_FEE_USD is None and P.POUNCE_HARD_TO_BORROW_FEE_PCT is None
    assert P.POUNCE_REG_SHO_THRESHOLD == "refuse"
    assert P.POUNCE_SSR == "refuse_on_or_unknown"
    assert P.POUNCE_CORP_ACTION_HELD == "freeze_and_flag"


def test_NEGATIVE_params_never_reads_the_short_interest_modules():
    tree = ast.parse(PARAMS_SRC)
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            mods.add(n.module or "")
        elif isinstance(n, ast.Import):
            mods.update(a.name for a in n.names)
    assert not any(m.startswith("short_interest") for m in mods)
    assert sorted(mods) == sorted({"__future__", "decimal", "fractions", "chart_maps.gajjala",
                                   "chart_maps.luk", "chart_maps.stockfessor", "scalping.costs", "scalping.nbbo"})


# ═════════════════════════════════════════════ every number carries its cite
def _comment_lines(src: str) -> set:
    return {tok.start[0] for tok in tokenize.generate_tokens(io.StringIO(src).readline)
            if tok.type == tokenize.COMMENT}


def _numeric_lines_without_comment(src: str) -> list:
    cl = _comment_lines(src)
    bad = []
    for node in ast.parse(src).body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        for n in ast.walk(node):
            if (isinstance(n, ast.Constant) and not isinstance(n.value, bool)
                    and isinstance(n.value, (int, float, complex)) and n.lineno not in cl):
                bad.append(n.lineno)
    return bad


def test_no_numeric_literal_without_a_cite_comment():
    assert _numeric_lines_without_comment(PARAMS_SRC) == []


def test_NEGATIVE_the_cite_scan_catches_a_bare_number():
    assert _numeric_lines_without_comment("X = 7\nY = 8   # cite\nZ = (1,\n     2)  # cite\n") == [1, 3]


def test_every_constant_line_carries_a_comment():
    cl = _comment_lines(PARAMS_SRC)
    for node in ast.parse(PARAMS_SRC).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            span = set(range(node.lineno, (node.end_lineno or node.lineno) + 1))
            assert span & cl, node.targets[0].id


# ═════════════════════════════════════════════ types
def test_types_fixed_shapes():
    assert T.TIMESTAMP_KEYS == ("bar_close_t", "observed_t", "published_t", "received_t", "decision_t",
                                "order_submitted_t", "acked_t", "filled_t", "protected_t", "quote_t")
    assert T.LEG_KINDS == ("entry", "add", "stop", "partial", "exit", "cover")
    assert T.QUOTE_BASES == ("live_nbbo", "massive_v3_quotes", "bar_synth")
    assert T.SIDES == ("long", "short")
    assert T.ORDER_SIDES == ("buy", "sell", "sell_short", "buy_to_cover")
    assert T.ACTION_DOS == ("place_stop", "move_stop", "sell_partial", "exit_all", "add", "hold")


def test_refusal_shape():
    r = T.refusal("quote_stale", "quote 31 s old", transient=True, hop="quote_t")
    assert r == {"ok": False, "kind": "quote_stale", "why": "quote 31 s old", "transient": True, "hop": "quote_t"}
    assert tuple(r) == T.REFUSAL_KEYS
    assert T.refusal("x", "y")["transient"] is False


def test_NEGATIVE_refusal_needs_a_kind():
    import pytest
    for bad in ("", None, 3):
        with pytest.raises(ValueError):
            T.refusal(bad, "why")


def test_new_chain_every_hop_unknown():
    c = T.new_chain()
    assert all(c[k] is None and c[k + "_src"] is None for k in T.TIMESTAMP_KEYS)
    assert len(c) == 2 * len(T.TIMESTAMP_KEYS)
    c["observed_t"] = 1
    assert T.new_chain()["observed_t"] is None


# ═════════════════════════════════════════════ Python 3.9
C1_FILES = ("__init__.py", "types.py", "params.py")   # eq slices 2026-12-24: enablement.py is not landed (spec §9)


def test_python39_safe_sources():
    for f in (POUNCE / n for n in C1_FILES):
        tree = ast.parse(f.read_text())
        for n in ast.walk(tree):
            assert type(n).__name__ != "Match", f
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr):
                for side in (n.left, n.right):
                    assert not (isinstance(side, ast.Constant) and side.value is None), f
                    assert not (isinstance(side, ast.Name) and side.id in ("str", "int", "float", "dict", "list")), f
