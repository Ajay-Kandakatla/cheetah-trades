"""🥇 Luk ↓ shorts — the doc's pasted count agrees with itself and with the script (BUILD SPEC luk-shorts §3.9, H-docs).

Pins: the pasted block-4 line is in the exact form `luk_short_frequency.main` prints (the tier rule read from the
constants by name); the tiers table, the lost-tier sentence and the verification record carry the same numbers as the
pasted output; no stale "not served yet" line, no pipe-into-the-old-container recipe, no "critic's count" behind a tier
number; no banned word; every run of the count is dated.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from chart_maps.luk import constants as LC

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT.parent / "docs" / "luk" / "luk_shorts_2026_12_22.md"
TEXT = DOC.read_text()
EDGE = re.compile(r"\bedge\b", re.I)

LINE4 = re.compile(r"^by tiers\.tier_of on the close vs the (\d+) / (\d+) EMA \((\w+)\): (\{.*\}) · lose a tier (\d+) "
                   r"\(Lead on file (\d+)\)$", re.M)


def _block4():
    m = LINE4.search(TEXT)
    assert m, "the pasted output has no block-4 tier_of line in the script's printed form"
    return m


def _table():
    rows = {}
    for name, key in (("Lead", "lead"), ("Mediocre", "mediocre"), ("Lag", "lag"), ("no tier", None)):
        m = re.search(r"^\| %s \| (\d+) \| (\d+) \|$" % re.escape(name), TEXT, re.M)
        assert m, name
        rows[key] = (int(m.group(1)), int(m.group(2)))
    return rows


def test_block4_line_matches_the_constants_by_name():
    m = _block4()
    assert (int(m.group(1)), int(m.group(2))) == tuple(LC.LUK_TIER_EMAS)
    assert m.group(3) == LC.LUK_TIER_RULE


def test_tiers_table_equals_the_pasted_output():
    m = _block4()
    rebuilt = ast.literal_eval(m.group(4))
    on_file = ast.literal_eval(re.search(r"^== 4\. Tiers over the \d+ stored names — on file: (\{.*\})$", TEXT,
                                         re.M).group(1))
    table = _table()
    assert {k: v[0] for k, v in table.items()} == on_file
    assert {k: v[1] for k, v in table.items()} == rebuilt
    assert sum(rebuilt.values()) == sum(on_file.values())


def test_lost_tier_sentence_and_record_carry_the_pasted_numbers():
    m = _block4()
    lose, lead = int(m.group(5)), int(m.group(6))
    assert f"{lose} names lose their tier" in TEXT and f"{lead} of them are Lead today" in TEXT
    rec = TEXT.split("## Verification record", 1)[1]
    rebuilt = ast.literal_eval(m.group(4))
    want = "Lead %d · Mediocre %d · Lag %d · no\n   tier %d" % (rebuilt["lead"], rebuilt["mediocre"], rebuilt["lag"],
                                                                rebuilt[None])
    assert want in rec
    assert f"{lose} lose a tier, {lead} of them Lead on file" in rec


def test_negative_no_stale_or_hand_piped_lines():
    assert "not served by this build's tiers module yet" not in TEXT
    assert "python - --session" not in TEXT                     # piping into origin/main lacks package A
    assert "re-run identically by the planner" not in TEXT
    tiers_para = TEXT.split("## Tiers — before and after", 1)[1].split("\n## ", 1)[0]
    assert "critic" not in tiers_para


def test_negative_no_banned_words_and_no_profit_claim():
    low = TEXT.lower()
    assert "bounce" not in low and not EDGE.search(TEXT)
    for claim in ("shorts pay", "pays off", "profitable", "makes money", "win rate"):
        assert claim not in low, claim


def test_every_count_run_is_dated_and_names_the_script():
    for m in re.finditer(r"run \*?\*?(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) ET", TEXT):
        assert m.group(1) == "2026-12-22"
    assert TEXT.count("2026-12-22 23:25 ET") >= 3
    assert "luk_short_frequency.py" in TEXT.split("## Verification record", 1)[1]
