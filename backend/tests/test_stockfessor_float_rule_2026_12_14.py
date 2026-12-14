"""🎓 Stock Fessor — step R of spec sf_float rev 2 (2026-12-14): the float rule re-tagged as a HARD FILTER in its source.

Ajay 2026-12-14: "stockfessor has one more rule to chceck if its a low float stock did we add that" · "Yes make it hard
filter please". His S3 uxs0K5urmoc [3:40] "float under 20 million" = rules.SF_FLOAT_MAX.

What step R moved: rules.py — SF_FLOAT_MAX leaves the "never a gate" block for its own header, his S3 lead kept FIRST
(words._stated_sources parses it); setup.py — float_ok(shares) (the share-count screen + THE one comparison), called by
checks (the card's Float row) and by run._float_ok (the pass's filter); the prereg's dated line.

The frozen study: rules.py / setup.py moved on AFTER the 12-14 render (03:48 ET). No test pins their sha256 — the frozen
pin lives in the study's own freeze.json (filed in eod-audits/research/2026-12-14_stockfessor/study_out/), and the study's
check_frozen keeps refusing a mismatch (test_stockfessor_study.py, unedited). The frozen run re-runs from commit 8d051283.
NEGATIVES marked NEG.
"""
from __future__ import annotations

import inspect
import io
import pathlib
import tokenize

import pytest

from chart_maps.stockfessor import rules as SFR
from chart_maps.stockfessor import run as R
from chart_maps.stockfessor import setup as SU
from chart_maps.stockfessor import words as SW

BACKEND = pathlib.Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
RULES_SRC = pathlib.Path(SFR.__file__).read_text(encoding="utf-8")
PREREG = REPO / "docs" / "research" / "stockfessor_2026_12_13_prereg.md"
STUDY = BACKEND / "scripts" / "stockfessor_study.py"
CAP = SFR.SF_FLOAT_MAX


# ── setup.float_ok — the screen + the one comparison ──────────────────────────────────────────────────────────────
def test_float_ok_boundary_strictly_under():
    assert SU.float_ok(CAP - 1) is True and SU.float_ok(CAP - 0.5) is True
    assert SU.float_ok(CAP) is False and SU.float_ok(float(CAP)) is False and SU.float_ok(CAP + 1) is False
    assert SU.float_ok(9_412_574) is True and SU.float_ok(110_555_431) is False      # YSXT 12-11 · SFIX (stored 12-14)


@pytest.mark.parametrize("x", [0, 0.0, -1, -0.5, "9", "x", None, True, False, float("nan"), float("inf"),
                               -float("inf"), [1], {"shares": 1}, 10 ** 400])
def test_NEG_float_ok_refuses_what_is_no_share_count(x):
    assert SU.float_ok(x) is None and SU._float_figure(x) is None
    assert SU.checks(None, None, float_shares=x, spx_pct=None, price=None)["float_ok"] is None


def test_float_ok_reads_the_cap_at_call_time(monkeypatch):
    monkeypatch.setattr(SFR, "SF_FLOAT_MAX", 15_000_000)
    assert SU.float_ok(14_999_999) is True and SU.float_ok(15_000_000) is False
    assert R._float_ok(15_000_000) is False                                           # the pass reads the same line


def test_checks_and_the_pass_call_float_ok(monkeypatch):
    seen = []

    def spy(shares):
        seen.append(shares)
        return "SENTINEL"
    monkeypatch.setattr(SU, "float_ok", spy)
    assert SU.checks(None, None, float_shares=9_412_574, spx_pct=None, price=None)["float_ok"] == "SENTINEL"
    assert R._float_ok(45_000_000) == "SENTINEL"
    assert seen == [9_412_574, 45_000_000]


def test_NEG_the_comparison_is_typed_once():
    body = inspect.getsource(SU.checks)
    assert "SF_FLOAT_MAX" not in body and "float_ok(float_shares)" in body
    assert inspect.getsource(SU.float_ok).count("< SFR.SF_FLOAT_MAX") == 1
    run_src = pathlib.Path(R.__file__).read_text(encoding="utf-8")
    assert "SF_FLOAT_MAX" not in run_src.split("def _float_ok", 1)[1].split("\ndef ", 1)[0].split('"""', 2)[2]
    for bad in ("20_000_000", "20000000"):
        assert bad not in pathlib.Path(SU.__file__).read_text(encoding="utf-8")


def test_checks_docstring_no_longer_says_display_only():
    doc = SU.checks.__doc__ or ""
    assert not doc.lstrip().startswith("Display only")
    assert "HARD FILTER" in doc and "float_ok" in doc
    assert "NEVER read by read()" in doc                                              # the detector still never reads it


# ── rules.py — the re-tag ─────────────────────────────────────────────────────────────────────────────────────────
def _comment_lines(src: str) -> dict:
    out = {}
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            out.setdefault(tok.start[0], tok.string)
    return out


def test_float_max_value_kept_and_its_s3_lead_first():
    assert SFR.SF_FLOAT_MAX == 20_000_000
    line = next(ln for ln in RULES_SRC.splitlines() if ln.startswith("SF_FLOAT_MAX = "))
    comment = line.split("#", 1)[1].strip()
    assert comment.startswith('SF S3 uxs0K5urmoc [3:40] "float under 20 million"')
    assert comment.endswith('· Ajay 2026-12-14: "Yes make it hard filter please"')
    assert ("SF_FLOAT_MAX", "SF S3 uxs0K5urmoc [3:40]", "float under 20 million") in SW._stated_sources()
    assert '“float under 20 million”' in SW.sources_text()
    assert "SF_FLOAT_MAX" in SFR.STATED_KEYS                                          # still his stated number


def test_float_max_sits_under_its_own_hard_filter_header_not_never_a_gate():
    lines = RULES_SRC.splitlines()
    i = next(n for n, ln in enumerate(lines) if ln.startswith("SF_FLOAT_MAX = "))
    header = next(lines[j] for j in range(i - 1, -1, -1) if lines[j].startswith("# "))
    assert header == "# his float filter — a HARD FILTER on the live tab; the study never applied it (no float history by date)"
    nag = next(n for n, ln in enumerate(lines) if ln.startswith("# his other videos — SHOWN with the source, never a gate"))
    assert nag > i                                                                    # NEG: no longer inside that block
    for key in ("SF_UP_AT_ENTRY_S3_PCT", "SF_UP_AT_ENTRY_S8_PCT", "SF_SPX_DOWN_PCT", "SF_PRICE_BAND"):
        k = next(n for n, ln in enumerate(lines) if ln.startswith(f"{key} = "))
        assert k > nag                                                                # NEG: the shown rows stay shown


# ── the prereg's dated line + the frozen run ──────────────────────────────────────────────────────────────────────
def test_prereg_dated_line_names_the_commit_and_the_filed_artefacts():
    txt = PREREG.read_text(encoding="utf-8")
    para = txt.split("**2026-12-14 — `rules.py` / `setup.py` changed after the render", 1)
    assert len(para) == 2, "the dated line is missing"
    body = para[1].split("\n\n", 1)[0]
    assert "`8d051283`" in body and "reproducible" in body
    assert "eod-audits/research/2026-12-14_stockfessor/" in body
    assert "Yes make it hard filter please" in body
    assert "Any rule change below after the `freeze` stage voids the run" in txt     # NEG: the rule itself not loosened


def test_NEG_the_study_freeze_is_not_loosened():
    """The live files moved on after the 12-14 render; the frozen pin lives in freeze.json (computed by the script at
    its freeze stage), never as a sha typed here or in the script — and check_frozen still refuses any mismatch."""
    src = STUDY.read_text(encoding="utf-8")
    assert 'ENGINE_FILES = ("rules.py", "setup.py", "ledger.py", "nightly.py")' in src
    assert "def check_frozen(" in src and "raise StageRefused" in src.split("def check_frozen(", 1)[1].split("\ndef ", 1)[0]
    for old in ("92df3457e1b9c1cb", "e9c5685adb6c4b2e"):                             # the frozen rules / setup sha
        assert old not in src
