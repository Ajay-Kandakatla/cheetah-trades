"""📅 Long Term — the ZonesTrader re-import CLI (2026-12-20, spec pankaj_zones §3.3, wp-foundation).

Ajay 2026-12-20, verbatim: "match pankaj's new zones please from his app".

`python -m long_term_list.import_zonestrader <capture.json> --read-on …` validates a capture, writes the next dated
zones file, prints the sha256 and the four constants lines. Reproducible byte for byte. NEGATIVES: every schema error
exits 2 with nothing written, an out-of-order row exits 3 unless accepted (then carried exactly as published), the
frozen 11-12 file names are refused even with --force, no --label flag, no network import, no write line names the
frozen seed.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path

import pytest

from long_term_list import constants as C
from long_term_list import import_zonestrader as IZ
from long_term_list import zonestrader as ZT

BACKEND = Path(__file__).resolve().parents[1]
PKG = BACKEND / "long_term_list"
FIX = Path(__file__).parent / "fixtures" / "long_term_list" / "zonestrader_capture_2026_12_20.json"
FLAGS = ["--read-on", "2026-12-20", "--prices-as-of", "2026-12-18 15:00 ET (15-min delayed)",
         "--etf-zones-updated", "2026-11-29"]
NEW_MODULES = ("zonestrader.py", "import_zonestrader.py")


def _capture() -> dict:
    return json.loads(FIX.read_text(encoding="utf-8"))


def _row(cap, sym) -> dict:
    return next(r for r in cap["rows"] if r["symbol"] == sym)


def _put(tmp_path, cap, name="cap.json") -> Path:
    p = tmp_path / name
    p.write_text(json.dumps(cap, ensure_ascii=False), encoding="utf-8")
    return p


def _run(tmp_path, cap_path, *extra, capsys=None):
    out_dir = tmp_path / "out"
    out_dir.mkdir(exist_ok=True)
    code = IZ.main([str(cap_path), *FLAGS, "--out-dir", str(out_dir), *extra])
    text = capsys.readouterr().out if capsys is not None else ""
    return code, out_dir, text


# ── reproducible ──
def test_the_import_is_reproducible_byte_for_byte():
    doc = ZT.build_seed(_capture(), read_on="2026-12-20", prices_as_of="2026-12-18 15:00 ET (15-min delayed)",
                        etf_zones_updated="2026-11-29", capture_sha256=hashlib.sha256(FIX.read_bytes()).hexdigest())
    assert ZT.dumps(doc) == C.ZT_SEED_FILE.read_bytes()


def test_main_writes_one_file_and_prints_the_four_lines(tmp_path, capsys):
    before = C.ZT_SEED_FILE.read_bytes()
    data_dir = sorted(p.name for p in C.ZT_SEED_FILE.parent.iterdir())
    code, out_dir, text = _run(tmp_path, FIX, capsys=capsys)
    assert code == 0
    files = list(out_dir.iterdir())
    assert [f.name for f in files] == ["seed_2026_12_20_zonestrader.json"]
    assert files[0].read_bytes() == before
    assert f"sha256 {C.ZT_SEED_SHA256}" in text
    for line in ('ZT_READ_ON = "2026-12-20"',
                 'ZT_SEED_FILE = Path(__file__).parent / "data" / "seed_2026_12_20_zonestrader.json"',
                 f'ZT_SEED_SHA256 = "{C.ZT_SEED_SHA256}"', "ZT_LABEL = None"):
        assert line in text.splitlines(), line
    assert "136 rows · 105 with zones · 31 without · 0 out of order · 96 added · NVDA changed" in text
    assert C.ZT_SEED_FILE.read_bytes() == before                              # nothing written outside tmp_path
    assert sorted(p.name for p in C.ZT_SEED_FILE.parent.iterdir()) == data_dir
    assert {p.name for p in tmp_path.iterdir()} == {"out"}


def test_prints_the_agg_not_carried_line(tmp_path, capsys):
    _, _, text = _run(tmp_path, FIX, capsys=capsys)
    assert "Agg not carried (ladder changed): NVDA" in text.splitlines()


def test_prints_the_diff_against_the_11_12_list(tmp_path, capsys):
    _, _, text = _run(tmp_path, FIX, capsys=capsys)
    block = text.split(f"vs the {C.SAVED_ON}", 1)[1].split("vs the current", 1)[0]
    assert "  added: 96 — " in block and "  zones changed: 1 — NVDA" in block
    assert "NVDA: C1 190–195 / C2 165–170 / C3 145–155 -> C1 145–155 / C2 110–120 / C3 80–90" in block
    assert "  no longer listed: 0" in block
    cur = text.split("vs the current", 1)[1]
    assert "  added: 0" in cur and "  zones changed: 0" in cur and "tier / ZT changed: 0" in cur


def test_a_missing_current_file_prints_no_current_file(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(C, "ZT_SEED_FILE", tmp_path / "absent.json")
    _, _, text = _run(tmp_path, FIX, capsys=capsys)
    assert "  no current file" in text


# ── the label [C4] ──
def test_a_captured_label_flows_to_the_file_and_the_printed_line(tmp_path, capsys):
    cap = _capture()
    cap["label"] = "sample label"
    code, out_dir, text = _run(tmp_path, _put(tmp_path, cap), capsys=capsys)
    assert code == 0
    doc = json.loads((out_dir / "seed_2026_12_20_zonestrader.json").read_text(encoding="utf-8"))
    assert doc["label"] == "sample label"
    assert 'ZT_LABEL = "sample label"' in text.splitlines()


def test_NEGATIVE_there_is_no_label_flag(tmp_path):
    with pytest.raises(SystemExit) as ei:
        IZ.main([str(FIX), *FLAGS, "--out-dir", str(tmp_path), "--label", "x"])
    assert ei.value.code == 2
    assert list(tmp_path.iterdir()) == []


# ── out of order ──
def test_NEGATIVE_out_of_order_exits_3_unless_accepted(tmp_path, capsys):
    cap = _capture()
    r = _row(cap, "NVDA")
    r["c1"], r["c2"] = [110.0, 120.0], [145.0, 155.0]
    p = _put(tmp_path, cap)
    code, out_dir, text = _run(tmp_path, p, capsys=capsys)
    assert code == 3 and list(out_dir.iterdir()) == [] and "NVDA" in text
    code, out_dir, text = _run(tmp_path, p, "--accept-as-published", capsys=capsys)
    assert code == 0
    doc = json.loads((out_dir / "seed_2026_12_20_zonestrader.json").read_text(encoding="utf-8"))
    nv = next(x for x in doc["rows"] if x["sym"] == "NVDA")
    assert nv["zones"]["C1"] == [110.0, 120.0] and nv["zones"]["C2"] == [145.0, 155.0]       # NOT swapped
    assert [o["sym"] for o in doc["order_reports"]] == ["NVDA"]
    assert ZT.load(out_dir / "seed_2026_12_20_zonestrader.json", sha=None)["order_reports"] == doc["order_reports"]


def test_NEGATIVE_overlap_is_reported_the_same_way(tmp_path, capsys):
    cap = _capture()
    _row(cap, "NVDA")["c2"] = [110.0, 147.0]
    code, out_dir, text = _run(tmp_path, _put(tmp_path, cap), capsys=capsys)
    assert code == 3 and list(out_dir.iterdir()) == [] and "NVDA: C2 110–147 is not below C1 145–155" in text


@pytest.mark.parametrize("pair", [[150.0, 150.0], [155.0, 145.0]])
def test_NEGATIVE_lo_not_under_hi_exits_2(tmp_path, capsys, pair):
    cap = _capture()
    _row(cap, "NVDA")["c1"] = pair
    code, out_dir, _ = _run(tmp_path, _put(tmp_path, cap), capsys=capsys)
    assert code == 2 and list(out_dir.iterdir()) == []


# ── schema errors: exit 2, nothing written ──
def _no_rows(c):
    del c["rows"]


def _no_c1(c):
    del _row(c, "NVDA")["c1"]


def _zt_string(c):
    _row(c, "NVDA")["zt_score"] = "8.3"


def _one_edge(c):
    _row(c, "NVDA")["c1"] = [145]


def _bool_edge(c):
    _row(c, "NVDA")["c1"] = [True, 155.0]


def _dup(c):
    c["rows"].append(dict(_row(c, "NVDA")))


def _fund(c):
    _row(c, "NVDA")["asset"] = "fund"


def _long_sym(c):
    _row(c, "NVDA")["symbol"] = "A.B.C.D.E.F.G"


def _rows_not_list(c):
    c["rows"] = {"a": 1}


def _row_not_object(c):
    c["rows"][0] = "MU"


def _tier_long(c):
    _row(c, "NVDA")["tier"] = "ABCD"


def _zero_edge(c):
    _row(c, "NVDA")["c3"] = [0, 90.0]


@pytest.mark.parametrize("mutate", [_no_rows, _no_c1, _zt_string, _one_edge, _bool_edge, _dup, _fund, _long_sym,
                                    _rows_not_list, _row_not_object, _tier_long, _zero_edge])
def test_NEGATIVE_schema_errors_exit_2_with_nothing_written(tmp_path, capsys, mutate):
    cap = _capture()
    mutate(cap)
    code, out_dir, _ = _run(tmp_path, _put(tmp_path, cap), capsys=capsys)
    assert code == 2 and list(out_dir.iterdir()) == []


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_NEGATIVE_a_nan_literal_exits_2(tmp_path, capsys, literal):
    txt = FIX.read_text(encoding="utf-8").replace('"zt_score": 0.8', f'"zt_score": {literal}', 1)
    assert literal in txt
    p = tmp_path / "nan.json"
    p.write_text(txt, encoding="utf-8")
    code, out_dir, _ = _run(tmp_path, p, capsys=capsys)
    assert code == 2 and list(out_dir.iterdir()) == []


def test_NEGATIVE_not_an_object_or_unreadable_exits_2(tmp_path, capsys):
    p = tmp_path / "list.json"
    p.write_text("[1, 2]", encoding="utf-8")
    assert _run(tmp_path, p, capsys=capsys)[0] == 2
    q = tmp_path / "bad.json"
    q.write_text("{nope", encoding="utf-8")
    assert _run(tmp_path, q, capsys=capsys)[0] == 2
    assert _run(tmp_path, tmp_path / "missing.json", capsys=capsys)[0] == 2


def test_validate_capture_errors_are_listed_not_fixed():
    cap = _capture()
    _row(cap, "NVDA")["zt_score"] = "8.3"
    _row(cap, "TSM")["asset"] = "fund"
    v = ZT.validate_capture(cap)
    assert len(v["errors"]) == 2 and any("NVDA" in e for e in v["errors"]) and any("TSM" in e for e in v["errors"])


# ── target ──
@pytest.mark.parametrize("force", [False, True])
def test_NEGATIVE_frozen_file_names_are_refused_even_with_force(tmp_path, capsys, force):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    argv = [str(FIX), "--read-on", "2026-11-12", "--out-dir", str(out_dir)] + (["--force"] if force else [])
    assert IZ.main(argv) == 4
    assert list(out_dir.iterdir()) == []
    for name in (C.SEED_FILE.name, C.BASELINE_FILE.name):
        assert IZ._refused(out_dir / name)


def test_NEGATIVE_frozen_names_refused_when_the_target_name_collides(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(IZ, "target_name", lambda read_on: C.SEED_FILE.name)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    assert IZ.main([str(FIX), *FLAGS, "--out-dir", str(out_dir), "--force"]) == 4
    assert list(out_dir.iterdir()) == []


def test_NEGATIVE_an_existing_different_file_needs_force(tmp_path, capsys):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    target = out_dir / "seed_2026_12_20_zonestrader.json"
    target.write_bytes(b"old bytes\n")
    code, _, text = _run(tmp_path, FIX, capsys=capsys)
    assert code == 4 and target.read_bytes() == b"old bytes\n"
    code, _, _ = _run(tmp_path, FIX, "--force", capsys=capsys)
    assert code == 0 and target.read_bytes() == C.ZT_SEED_FILE.read_bytes()
    code, _, _ = _run(tmp_path, FIX, capsys=capsys)                    # same bytes again: no --force needed
    assert code == 0


# ── rows carried exactly ──
def test_gap_rows_are_written_exactly_and_listed(tmp_path, capsys):
    _, out_dir, text = _run(tmp_path, FIX, capsys=capsys)
    doc = json.loads((out_dir / "seed_2026_12_20_zonestrader.json").read_text(encoding="utf-8"))
    rows = {r["sym"]: r for r in doc["rows"]}
    assert rows["SNPS"]["zones"] == {"C1": None, "C2": [260.0, 285.0], "C3": None}
    assert rows["TJX"]["zones"] == {"C1": None, "C2": [93.0, 100.0], "C3": None}
    assert rows["AMZN"]["zones"] == {"C1": None, "C2": [185.0, 195.0], "C3": None}
    assert rows["LLY"]["zones"] == {"C1": None, "C2": [850.0, 870.0], "C3": [625.0, 700.0]}
    assert doc["notes"] == ["SNPS: C2 listed without C1", "TJX: C2 listed without C1",
                            "AMZN: C2 listed without C1", "LLY: C2 listed without C1"]
    for n in doc["notes"]:
        assert f"  {n}" in text.splitlines()


def test_brk_b_house_form_keeps_his_spelling(tmp_path, capsys):
    _, out_dir, _ = _run(tmp_path, FIX, capsys=capsys)
    doc = json.loads((out_dir / "seed_2026_12_20_zonestrader.json").read_text(encoding="utf-8"))
    brk = next(r for r in doc["rows"] if r["sym"] == "BRK-B")
    assert brk["sheet_symbol"] == "BRK.B"
    assert all("sheet_symbol" not in r for r in doc["rows"] if r["sym"] != "BRK-B")


def test_notes_for_odd_tier_zt_and_extra_keys():
    cap = _capture()
    _row(cap, "NVDA")["tier"] = "S"
    _row(cap, "TSM")["zt_score"] = 12.0
    _row(cap, "MU")["zt_score"] = None
    _row(cap, "QCOM")["extra"] = 1
    v = ZT.validate_capture(cap)
    assert not v["errors"]
    assert "NVDA: tier 'S' is outside A / B / C" in v["notes"]
    assert "TSM: ZT 12 is outside 0–10" in v["notes"]
    assert "MU: tier without ZT" in v["notes"]
    assert "QCOM: unknown key 'extra' dropped" in v["notes"]
    assert "extra" not in json.dumps(next(r for r in v["rows"] if r["sym"] == "QCOM"))


# ── source guards ──
def test_NEGATIVE_no_network_or_mongo_import_in_the_new_modules():
    banned = ("requests", "urllib", "httpx", "pymongo", "sepa.prices")
    for name in NEW_MODULES:
        tree = ast.parse((PKG / name).read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            mods = []
            if isinstance(n, ast.Import):
                mods = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                mods = [n.module or ""] + [f"{n.module}.{a.name}" for a in n.names]
            for m in mods:
                assert not any(m == b or m.startswith(b + ".") for b in banned), (name, m)


def test_NEGATIVE_no_write_line_names_the_frozen_seed():
    write = re.compile(r"open\([^)]*['\"](w|a|r\+|wb|ab|x)['\"]|write_text|write_bytes|json\.dump\(|\.unlink\(")
    for name in NEW_MODULES:
        lines = (PKG / name).read_text(encoding="utf-8").splitlines()
        for line in lines:
            if "SEED_FILE" in line or "seed_2026_11_12" in line:
                assert not write.search(line), (name, line)
    src = (PKG / "import_zonestrader.py").read_text(encoding="utf-8")
    assert len(re.findall(r"write_bytes|write_text|json\.dump\(", src)) == 1      # the ONE write
    assert "target.write_bytes(data)" in src
    assert "write" not in (PKG / "zonestrader.py").read_text(encoding="utf-8").replace("written", "")
