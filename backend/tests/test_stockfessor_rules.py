"""chart_maps/stockfessor/rules.py — his numbers, each with its provenance (spec rev 5 §3.2, WP-1 sf-engine).

One checker (`violations`) reads the rules source: every assignment's comment STARTS with a lead tag; every quoted
`SF T [m:ss]` phrase sits in its 15-s caption bucket ±1, every `SF D` phrase in his description, every `SF S#` phrase on
its sources.md row; `ANSWERED` / `OPEN_HIS_CALL_KEYS` / `DEFAULT_7B_KEYS` / `STATED_KEYS` equal the tags; a `derived`
constant is never a typed number; a stated number is in its phrase and never one end of a %-range; the race's −8 is never
tied to the stop. NEGATIVE cases feed doctored sources to the same checker. Plus: fixture bytes pinned (sha256), the ONE
switch `enabled()`, and the no-bare-number scan of setup / ledger / words.
"""
from __future__ import annotations

import ast
import hashlib
import io
import pathlib
import re
import tokenize
from fractions import Fraction

import pytest

from chart_maps.gajjala import constants as GC
from chart_maps.gajjala_watch import constants as WC
from chart_maps.stockfessor import ledger as SL
from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import setup as SU
from chart_maps.stockfessor import words as SW
from daytrading.data import ET_RTH_OPEN
from supply_demand import key_levels as KL

SRC = pathlib.Path(SFR.__file__).read_text(encoding="utf-8")
FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "stockfessor"
SCRATCH_TRANSCRIPT = pathlib.Path("/private/tmp/claude-501/-Users-ajay-clinet-test/2ced0bf8-920d-4009-be24-082dc21c5651"
                                  "/scratchpad/stockfessor/raw/transcript.txt")

SHA256 = {
    "UuibHWRfdOw.txt": "85e0dc4387acff164695c248d5b42e195b2863c6342c2e4ba5196edae3ebd859",
    "UuibHWRfdOw_description.txt": "8732e44f6fafc0ab4b7bcbe10c9ce72358bc822bae542aa0be6d229d77c00f26",
    "sources.md": "67a323ffbc5553277a5940bec1d91675c072c4a9a5c0f5300f8a119270384ddd",
    "ysxt_2026_12_11_bars5.json": "3c53939407c3826bf286cfdea6d217d3115659ca53a9ce13d8f6e73838c115ae",
    "ysxt_2026_12_11_bars1.json": "a5929daf57306adc398b66ed52df0565346351066e565c4fd86b913c6e6f3c1a",
    "ysxt_2026_12_10_daily.json": "f547bb186b72dc103208daeb0987c0be6363e143a26d61edf51bfd5eed2aa68c",
    "cohort_rows_2026_12_10_11.json": "ea90b04b6b2f5ac67dc5129f9b32f8d786598a98b8fa4b7a24c6e0c6aeb8f12d",
}

# frozen (rev 4) — the constants whose lead tag is his own words (SF T / SF D / SF S#)
STATED_FROZEN = ("SF_HOLD_FRACTION", "SF_LEVEL", "SF_WINDOW_TO_ET", "SF_MAX_DAY_GAIN_PCT", "SF_PARTIALS", "SF_REST_EXIT_ET",
                 "SF_WIN_UP_PCT", "SF_WIN_DOWN_PCT", "SF_FLOAT_MAX", "SF_UP_AT_ENTRY_S3_PCT", "SF_UP_AT_ENTRY_S8_PCT",
                 "SF_SPX_DOWN_PCT", "SF_PRICE_BAND", "SF_HIS_WINDOW_FROM_ET")
# his answers 2026-12-13 (§8) and the stated defaults he kept — the VALUES, pinned
HIS_VALUES = {
    "SF_TAB": "stockfessor", "SF_TAG_TEXT": "🎓 Stock Fessor", "SF_TAG_OWNER_ONLY": True,
    "SF_TAG_SURFACES": ("sub_aplus_cards", "past_aplus_cards", "past_aplus_rows", "watch_aplus_rows",
                        "all_strategies_aplus_rows", "track_record_aplus_rows"),
    "SF_COHORT": "nightly_runners", "SF_RAN_MIN_PCT": 40.0, "SF_LIST_MIN_PRICE": 0.5, "SF_HOLD_RULE": "open_high",
    "SF_ROUND_STEP": 1.0, "SF_ROUND_LIFTS_TRIGGER": False, "SF_LEVEL": "PDH",
    "SF_PUSH_FAIL": "over_then_red_close", "SF_PUSH_WICK_IN_FAIL_BAR": True, "SF_HELD_OVER_ENTRY": False,
    "SF_WINDOW_FROM_ET": ET_RTH_OPEN, "SF_MAX_DAY_GAIN_PCT": 100.0, "SF_EXIT_RULE": "s3_partials", "SF_STOP_PCT": 8.0,
    "SF_REST_EXIT_ET": "10:30",
}
DUAL_DERIVED_ANSWERED = {"SF_RAN_MIN_PCT", "SF_LIST_MIN_PRICE"}
BOOK = {"ANSWERED", "OPEN_HIS_CALL_KEYS", "DEFAULT_7B_KEYS", "STATED_KEYS"}

LEAD = re.compile(r'^(?:SF T \[\d+:\d\d\] "[^"]+"|SF D "[^"]+"|SF S\d+ [\w-]+ (?:\[\d+:\d\d\]|\(no stamp\)) "[^"]+"'
                  r'|INFERRED\b|MINE\b|derived\b|Ajay \d{4}-\d\d-\d\d: "[^"]+"|HIS 2026-12-13 Q\d+[a-z]?: "[^"]+")')
T_TAG = re.compile(r'SF T \[(\d+):(\d\d)\] "([^"]+)"')
D_TAG = re.compile(r'SF D "([^"]+)"')
S_TAG = re.compile(r'SF S(\d+) ([\w-]+) (\[\d+:\d\d\]|\(no stamp\)) "([^"]+)"')
HIS_Q = re.compile(r"HIS 2026-12-13 (Q\d+[a-z]?)")
HIS_Q_FORM = re.compile(r"HIS 2026-12-13 Q\d+[a-z]?(?=: | \(default kept)")
HIS_CALL = re.compile(r"\(HIS CALL Q\d+\)")
PCT_RANGE = re.compile(r"\d+(?:\.\d+)?\s*(?:to|-|–)\s*\d+(?:\.\d+)?\s*%")
WORD_NUM = {Fraction(1, 2): ("half",), Fraction(1, 3): ("third",), Fraction(2, 5): ("40%",), 0.5: ("half",),
            8: ("eight",), 20_000_000: ("20 million",)}


def fold(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _buckets() -> dict:
    out = {}
    for ln in (FIX / "UuibHWRfdOw.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\[(\d+):(\d\d)\]\s?(.*)$", ln)
        if m:
            out[int(m.group(1)) * 60 + int(m.group(2))] = m.group(3)
    return out


BUCKETS = _buckets()
DESCRIPTION = fold((FIX / "UuibHWRfdOw_description.txt").read_text(encoding="utf-8"))
SOURCES = (FIX / "sources.md").read_text(encoding="utf-8").splitlines()


def t_found(mm: int, ss: int, phrase: str) -> bool:
    s = mm * 60 + ss
    text = fold(" ".join(BUCKETS.get(k, "") for k in (s - 15, s, s + 15)))
    return fold(phrase) in text


def s_found(n: str, vid: str, stamp: str, phrase: str) -> bool:
    head = f"| S{n} | {vid} | {stamp} |"
    return any(ln.startswith(head) and fold(phrase) in fold(ln) for ln in SOURCES)


def _comments(src: str) -> dict:
    out = {}
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            out.setdefault(tok.start[0], tok.string.lstrip("#").strip())
    return out


def _assigns(src: str) -> list:
    """[(name, value node, comment)] for every top-level assignment — the FIRST comment on its lines."""
    tree = ast.parse(src)
    com = _comments(src)
    out = []
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            tgt = node.targets[0] if isinstance(node, ast.Assign) else node.target
            if not isinstance(tgt, ast.Name):
                continue
            c = next((com[i] for i in range(node.lineno, (node.end_lineno or node.lineno) + 1) if i in com), "")
            out.append((tgt.id, node.value, c))
    return out


def _names_in(node) -> set:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | \
           {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}


def _literal(node):
    try:
        return True, ast.literal_eval(node)
    except Exception:                                           # noqa: BLE001
        pass
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Fraction":
        return True, Fraction(*[ast.literal_eval(a) for a in node.args])
    if isinstance(node, ast.Tuple):
        vals = [_literal(e) for e in node.elts]
        if all(ok for ok, _v in vals):
            return True, tuple(v for _ok, v in vals)
    return False, None


def _leaves(v) -> list:
    if isinstance(v, (tuple, list)):
        return [x for e in v for x in _leaves(e)]
    return [v]


def _number_in(v, phrase: str) -> bool:
    if isinstance(v, str):
        if not re.match(r"^\d\d:\d\d$", v):
            return True                                         # a word value ("PDH") — no number to find
        return v in phrase or v.lstrip("0") in phrase
    reps = set(WORD_NUM.get(v, ()))
    try:
        f = float(v)
    except (TypeError, ValueError):
        return True
    reps.add(str(int(f)) if f == int(f) else f"{f:g}")
    return any(re.search(r"(?<![\d.])" + re.escape(r) + r"(?![\d])", phrase) if r[0].isdigit() else r in phrase
               for r in reps)


def violations(src: str) -> list:
    out = []
    rows = _assigns(src)
    found_ans, found_call, found_7b, found_stated = {}, [], [], []
    book = {}
    for name, node, c in rows:
        if name in BOOK:
            book[name] = node
        if not c or not LEAD.match(c):
            out.append(f"untagged:{name}")
            continue
        if name in BOOK:
            continue
        lead = LEAD.match(c).group(0)
        for m in re.finditer(r"HIS 2026-12-13 Q\d+[a-z]?", c):
            if not HIS_Q_FORM.match(c, m.start()):
                out.append(f"his-grammar:{name}")
        for m in T_TAG.finditer(c):
            if not t_found(int(m.group(1)), int(m.group(2)), m.group(3)):
                out.append(f"phrase-T:{name}")
        for m in D_TAG.finditer(c):
            if fold(m.group(1)) not in DESCRIPTION:
                out.append(f"phrase-D:{name}")
        for m in S_TAG.finditer(c):
            if not s_found(m.group(1), m.group(2), m.group(3), m.group(4)):
                out.append(f"phrase-S:{name}")
        q = HIS_Q.search(c)
        if q:
            found_ans[name] = q.group(1)
        if HIS_CALL.search(c):
            found_call.append(name)
        if "(7B)" in c:
            found_7b.append(name)
        is_lit, val = _literal(node)
        if lead.startswith("derived") and (is_lit or not (_names_in(node) - {"Fraction"})):
            out.append(f"derived-literal:{name}")
        if lead.startswith("derived") and q and name not in DUAL_DERIVED_ANSWERED:
            out.append(f"dual-tag:{name}")
        if lead.startswith("SF "):
            found_stated.append(name)
            phrase = re.search(r'"([^"]+)"', lead).group(1)
            if not is_lit:
                out.append(f"stated-not-literal:{name}")
            if PCT_RANGE.search(phrase):
                out.append(f"pct-range:{name}")
            if is_lit and not all(_number_in(v, phrase) for v in _leaves(val) if not isinstance(v, bool)):
                out.append(f"number:{name}")
        if name == "SF_WIN_DOWN_PCT" and "SF_STOP_PCT" in _names_in(node):
            out.append("c4:SF_WIN_DOWN_PCT")
        if name in HIS_VALUES and is_lit and val != HIS_VALUES[name]:
            out.append(f"his-value:{name}")
    lit = {k: _literal(v)[1] for k, v in book.items()}
    if lit.get("ANSWERED") != found_ans:
        out.append("answered")
    if tuple(lit.get("OPEN_HIS_CALL_KEYS") or ()) != tuple(found_call):
        out.append("his-call")
    if tuple(lit.get("DEFAULT_7B_KEYS") or ()) != tuple(found_7b):
        out.append("7b")
    if set(found_stated) != set(STATED_FROZEN) or len(found_stated) != len(STATED_FROZEN) or tuple(lit.get("STATED_KEYS") or ()) != STATED_FROZEN:
        out.append("stated")
    if set(n for n, _node, _c in rows if n in found_ans and LEAD.match(_c or "") and
           LEAD.match(_c).group(0).startswith("derived")) != DUAL_DERIVED_ANSWERED:
        out.append("dual-set")
    return out


def _doctor(old: str, new: str) -> str:
    assert SRC.count(old) == 1, old
    return SRC.replace(old, new)


# ── the real file ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_real_rules_file_has_no_violation():
    assert violations(SRC) == []


def test_one_function_only_enabled():
    funcs = [n.name for n in ast.parse(SRC).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    assert funcs == ["enabled"]


def test_his_values_pinned_on_the_imported_module():
    for k, v in HIS_VALUES.items():
        assert getattr(SFR, k) == v, k
    assert SFR.ANSWERED.keys() == HIS_VALUES.keys()
    assert SFR.STATED_KEYS == STATED_FROZEN


def test_derived_constants_are_the_house_constants_by_name():
    assert SFR.SF_RAN_MIN_PCT is WC.RAN_MIN_PCT or SFR.SF_RAN_MIN_PCT == WC.RAN_MIN_PCT
    assert SFR.SF_LIST_MIN_PRICE == GC.SCAN_MIN_PRICE and SFR.SF_LIST_MAX_PRICE == GC.SCAN_MAX_PRICE
    assert SFR.SF_LIST_MIN_VOLUME == GC.SCAN_MIN_VOLUME and SFR.SF_LIST_MIN_CHANGE_PCT == GC.SCAN_MIN_CHANGE_PCT
    assert SFR.SF_LIST_TYPES == GC.SCAN_INSTRUMENT_TYPES and SFR.SF_LIST_OTC is GC.SCAN_INCLUDE_OTC
    assert SFR.SF_W52_BARS == KL.YEAR_BARS and SFR.SF_LEVEL == KL.LABELS[("day", "high")]
    assert SFR.SF_FRAME == GC.RUN_BASE_FRAME and SFR.SF_FRAME_MIN == GC.BREAK_FRAME_MIN
    assert SFR.SF_RECLAIM_MODE == "body_close" == GC.BREAK_MODES[1]
    assert SFR.SF_ENTRY_PX == GC.BREAK_ENTRY_PX and SFR.SF_WINDOW_FROM_ET == ET_RTH_OPEN
    assert SFR.SF_MAX_NAMES == GC.TILE_LIMIT_DEFAULT and SFR.SF_PASS_CADENCE_SEC == GC.PASS_CADENCE_SEC
    assert SFR.SF_COST_BPS == GC.DIVERGENCE_COST_BPS and SFR.SF_SLIP_USD == GC.DIVERGENCE_SLIP_USD
    assert SFR.SF_WIN_DOWN_PCT == SFR.SF_STOP_PCT                 # equal today by coincidence of his two sources …
    assert "SF_STOP_PCT" not in SRC.split("SF_WIN_DOWN_PCT = ", 1)[1].split("\n", 1)[0].split("#", 1)[0]   # … never tied


def test_sub_key_equals_the_gg_constant():
    if not hasattr(GC, "STOCKFESSOR_SUB"):
        pytest.skip("GC.STOCKFESSOR_SUB lands with the gg-wiring package")
    assert SFR.SF_SUB == GC.STOCKFESSOR_SUB


def test_every_his_phrase_is_on_its_bucket():
    hits = [m for _n, _v, c in _assigns(SRC) for m in T_TAG.finditer(c)]
    assert len(hits) >= 10
    for m in hits:
        assert t_found(int(m.group(1)), int(m.group(2)), m.group(3)), m.group(0)


def test_d_and_s_phrases_found():
    ds = [m for _n, _v, c in _assigns(SRC) for m in D_TAG.finditer(c)]
    ss = [m for _n, _v, c in _assigns(SRC) for m in S_TAG.finditer(c)]
    assert ds and len(ss) >= 8
    for m in ds:
        assert fold(m.group(1)) in DESCRIPTION
    for m in ss:
        assert s_found(*m.groups()), m.group(0)


@pytest.mark.parametrize("name", sorted(SHA256))
def test_fixture_bytes_pinned(name):
    assert hashlib.sha256((FIX / name).read_bytes()).hexdigest() == SHA256[name]


def test_transcript_is_a_byte_copy_of_the_raw_caption_file():
    if not SCRATCH_TRANSCRIPT.exists():
        pytest.skip("scratchpad raw transcript not on this host")
    assert (FIX / "UuibHWRfdOw.txt").read_bytes() == SCRATCH_TRANSCRIPT.read_bytes()


# ── NEGATIVES: doctored sources ───────────────────────────────────────────────────────────────────────────────────
def test_neg_hold_rule_retagged_inferred_fails_it_is_answered():
    bad = _doctor('# HIS 2026-12-13 Q2: "open→high middle" (A)', "# INFERRED")
    assert "answered" in violations(bad)


def test_neg_list_floor_typed_as_a_literal_fails():
    bad = _doctor("SF_LIST_MIN_PRICE = GC.SCAN_MIN_PRICE", "SF_LIST_MIN_PRICE = 0.5")
    assert "derived-literal:SF_LIST_MIN_PRICE" in violations(bad)


def test_neg_ran_min_typed_as_a_literal_fails():
    bad = _doctor("SF_RAN_MIN_PCT = WC.RAN_MIN_PCT", "SF_RAN_MIN_PCT = 40.0")
    assert "derived-literal:SF_RAN_MIN_PCT" in violations(bad)


def test_neg_stop_retagged_with_the_s9_range_fails():
    bad = _doctor('# INFERRED — the top of SF S9 261iME1xnnA (no stamp) "5 to 8% below the entry"',
                  '# SF S9 261iME1xnnA (no stamp) "5 to 8% below the entry"')
    v = violations(bad)
    assert "pct-range:SF_STOP_PCT" in v and "stated" in v


def test_neg_race_down_tied_to_the_stop_fails():
    bad = _doctor("SF_WIN_DOWN_PCT = 8.0 ", "SF_WIN_DOWN_PCT = SF_STOP_PCT ")
    v = violations(bad)
    assert "c4:SF_WIN_DOWN_PCT" in v and "stated-not-literal:SF_WIN_DOWN_PCT" in v


def test_neg_held_over_entry_true_fails():
    bad = _doctor("SF_HELD_OVER_ENTRY = False", "SF_HELD_OVER_ENTRY = True")
    assert "his-value:SF_HELD_OVER_ENTRY" in violations(bad)


def test_neg_a_moved_phrase_fails():
    bad = _doctor('SF T [6:00] "pushed uh', 'SF T [9:00] "pushed uh')
    assert "phrase-T:SF_PUSH_FAIL" in violations(bad)


def test_neg_a_phrase_one_bucket_off_still_reads_but_two_off_fails():
    assert "phrase-T:SF_PUSH_FAIL" not in violations(_doctor('SF T [6:00] "pushed uh', 'SF T [6:15] "pushed uh'))
    assert "phrase-T:SF_PUSH_FAIL" in violations(_doctor('SF T [6:00] "pushed uh', 'SF T [6:30] "pushed uh'))


def test_neg_an_s_phrase_on_the_wrong_row_fails():
    bad = _doctor('SF S11 izmFguohUNo (no stamp) "between $1 and $20"', 'SF S10 izmFguohUNo (no stamp) "between $1 and $20"')
    assert "phrase-S:SF_PRICE_BAND" in violations(bad)


def test_neg_a_d_phrase_not_in_the_description_fails():
    bad = _doctor('SF D "$5 round number"', 'SF D "$10 round number"')
    assert "phrase-D:SF_ROUND_STEP" in violations(bad)


def test_neg_an_untagged_line_fails():
    assert "untagged:SF_FOO" in violations(SRC + "\nSF_FOO = 3\n")
    assert "untagged:SF_FOO" in violations(SRC + "\nSF_FOO = 3   # because it felt right\n")


def test_neg_a_number_not_in_its_phrase_fails():
    bad = _doctor("SF_WIN_UP_PCT = 20.0 ", "SF_WIN_UP_PCT = 25.0 ")
    assert "number:SF_WIN_UP_PCT" in violations(bad)


def test_neg_an_extra_his_call_or_7b_tag_fails():
    assert "his-call" in violations(_doctor("# MINE — the day-1 bar and the prior bar", "# MINE (HIS CALL Q14) — the day-1 bar and the prior bar"))
    assert "7b" in violations(_doctor("SF_VERSION = 1                             # MINE",
                                      "SF_VERSION = 1                             # MINE (7B)"))


def test_neg_an_answer_on_a_new_derived_constant_fails():
    bad = _doctor("SF_LIST_TTL_DAYS = GC.LEDGER_TTL_DAYS      # derived (30)",
                  "SF_LIST_TTL_DAYS = GC.LEDGER_TTL_DAYS      # derived (30) · HIS 2026-12-13 Q15 (default kept)")
    v = violations(bad)
    assert "dual-tag:SF_LIST_TTL_DAYS" in v and "answered" in v


def test_neg_his_tag_without_its_form_fails():
    bad = _doctor("· HIS 2026-12-13 Q4b (default kept)", "· HIS 2026-12-13 Q4b")
    assert "his-grammar:SF_PUSH_WICK_IN_FAIL_BAR" in violations(bad)


# ── the ONE switch ────────────────────────────────────────────────────────────────────────────────────────────────
def test_enabled_reads_the_flag_and_the_env(monkeypatch):
    monkeypatch.delenv(SFR.SF_ENV_SWITCH, raising=False)
    assert SFR.enabled() is True
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "1")
    assert SFR.enabled() is True
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "0")
    assert SFR.enabled() is False
    monkeypatch.setenv(SFR.SF_ENV_SWITCH, "1")
    monkeypatch.setattr(SFR, "SF_ENABLED", False)
    assert SFR.enabled() is False


# ── no bare numbers in the engine files ───────────────────────────────────────────────────────────────────────────
ALLOWED_NUMBERS = {0, 1, 100}                                   # zero / one / the percent unit — never a threshold


def bare_numbers(src: str) -> list:
    return [n.value for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)
            and n.value not in ALLOWED_NUMBERS]


@pytest.mark.parametrize("mod", [SU, SL, SW], ids=["setup", "ledger", "words"])
def test_no_bare_numbers_in_setup_ledger_words(mod):
    assert bare_numbers(pathlib.Path(mod.__file__).read_text(encoding="utf-8")) == []


def test_neg_the_literal_scan_sees_a_typed_threshold():
    assert bare_numbers("STOP = 0.92\nx = y * 1.1\n") == [0.92, 1.1]
    assert bare_numbers("flag = True\nn = 0\n") == []


# ── 🏁 start date (2026-12-13 fix: the "<deploy date>" placeholder turned the 🏁 and the grade catch-up off) ──────────
def test_record_from_is_an_iso_date_and_both_readers_see_it():
    from datetime import date
    from chart_maps.stockfessor import board as SB
    from chart_maps.stockfessor import run as SRUN
    d = date.fromisoformat(SFR.SF_RECORD_FROM)                    # raises on a placeholder
    assert d.isoformat() == SFR.SF_RECORD_FROM and d.weekday() < 5
    assert SRUN._record_from() == SFR.SF_RECORD_FROM and SB._record_from() == d


@pytest.mark.parametrize("bad", ["<deploy date>", "", "2026-02-30", "12/14/2026", None])
def test_NEGATIVE_a_non_date_record_from_reads_as_none(monkeypatch, bad):
    from chart_maps.stockfessor import board as SB
    from chart_maps.stockfessor import run as SRUN
    monkeypatch.setattr(SFR, "SF_RECORD_FROM", bad)
    assert SRUN._record_from() is None and SB._record_from() is None
