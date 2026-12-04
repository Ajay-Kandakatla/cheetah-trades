"""🧾 News FUD check reports — store, payloads, CLI and the two owner GET routes (spec newsfud_app/spec.md §3.1-3.2,
WP be-store-api, tests 1-20).

Ajay 2026-12-04 03:30 ET, verbatim: "Push this to our app and share the link with me on the app.. I wanna check it
out the new time to time on the app".

Every store call goes through FakeColl below: it records each call, raises on bool() as a pymongo Collection does
(critique C9) and can be built to raise from find_one / replace_one / find, or from ITERATING what find returned.
`now=` is always injected where a time is asserted. NEGATIVES are marked N in the test names.
"""
from __future__ import annotations

import ast
import asyncio
import copy
import inspect
import io
import json
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from chart_maps import news_fud as NF
from ollama_chat.api import PRIMARY_ADMIN_EMAIL as OWNER          # read by NAME, never retyped

SRC_PATH = Path(NF.__file__)
SRC = SRC_PATH.read_text(encoding="utf-8")
TREE = ast.parse(SRC)
OTHER = "someone@example.com"
COHOST = "cohost@example.com"
NOW = 1796400000.0                                                 # 2026-12-04 ~11:20 UTC, injected, never the clock
EPOCH_1730 = 1796337000.0                                          # 2026-12-03 17:30 ET


# ── the fake collection ──────────────────────────────────────────────────────────────────────────────────────────
class _Cursor:
    def __init__(self, rows, fail_iter):
        self.rows = rows
        self.fail_iter = fail_iter

    def __iter__(self):
        if self.fail_iter:
            raise RuntimeError("cursor died while iterating")
        return iter(self.rows)


class FakeColl:
    def __init__(self, rows=(), *, fail=()):
        self.rows = [copy.deepcopy(r) for r in rows]
        self.fail = set(fail)
        self.calls = []

    def __bool__(self):                                            # the pymongo behaviour
        raise NotImplementedError("Collection objects do not implement truth value testing or bool()")

    def _by_id(self, _id):
        for r in self.rows:
            if isinstance(r, dict) and r.get("_id") == _id:
                return r
        return None

    def find_one(self, flt, projection=None):
        self.calls.append(("find_one", copy.deepcopy(flt), copy.deepcopy(projection)))
        if "find_one" in self.fail:
            raise RuntimeError("find_one down")
        d = self._by_id((flt or {}).get("_id"))
        if d is None:
            return None
        d = copy.deepcopy(d)
        if projection and all(projection.values()):
            d = {k: v for k, v in d.items() if k in projection or k == "_id"}
        return d

    def find(self, flt=None, projection=None):
        self.calls.append(("find", copy.deepcopy(flt), copy.deepcopy(projection)))
        if "find" in self.fail:
            raise RuntimeError("find down")
        out = []
        for r in self.rows:
            r = copy.deepcopy(r)
            if isinstance(r, dict) and projection:
                r = {k: v for k, v in r.items() if projection.get(k, 1) != 0}
            out.append(r)
        return _Cursor(out, "iter" in self.fail)

    def replace_one(self, flt, doc, upsert=False):
        self.calls.append(("replace_one", copy.deepcopy(flt), upsert))
        if "replace_one" in self.fail:
            raise RuntimeError("replace_one down")
        cur = self._by_id(flt.get("_id"))
        if cur is not None:
            self.rows[self.rows.index(cur)] = copy.deepcopy(doc)
        elif upsert:
            self.rows.append(copy.deepcopy(doc))

    def writes(self):
        return [c for c in self.calls if c[0] == "replace_one"]


# ── builders ─────────────────────────────────────────────────────────────────────────────────────────────────────
def _row(sym, **extra):
    r = {"symbol": sym, "group": "quantum", "word": "rising", "prev_chg_pct": 3.2, "prev_rvol": 1.8,
         "prev_last_hour_x": 2.1, "prev_ah_x": 0.9, "ah_chg_pct": -0.4, "today_pm_x": 2.58,
         "today_so_far_x": 2.71, "today_chg_pct": 1.1}
    r.update(extra)
    return r


def _vol_daytime():
    return {"asof": "2026-12-03 13:40 ET", "last_bar_cutoff": "13:39 ET",
            "base_days": ["2026-11-04", "2026-11-05"], "prior3_days": ["2026-11-28", "2026-12-01", "2026-12-02"],
            "rows": [_row("IONQ", prior3_rvol=[1.1, 0.9, 1.4]), _row("MSTR", prior3_rvol=[0.8, 1.0, 1.2])],
            "intro_md": "Source: Massive minute bars.", "groups_md": "- quantum rising", "per_stock_md": "| a | b |"}


def _vol_evening():
    return {"rows": [_row("IONQ", prior3_day_x=[1.1, 0.9, 1.4])], "intro_md": "Evening clock paragraph.",
            "legend_md": "fetched at 2026-12-03 17:40 ET; word rule = ratio ≥ 1.5"}


def _vol_preopen():
    return {"rows": [_row("IONQ", today_so_far_x=None, today_chg_pct=None, today_pm_x=0.0,
                          prior3_day_vol_x={"2026-12-01": 1.2, "2026-12-02": 0.7, "2026-12-03": 2.0}),
                     _row("RGTI", today_so_far_x=None, today_chg_pct=None, today_pm_x=0.0,
                          prior3_day_vol_x={"2026-12-01": 0.4, "2026-12-02": 0.6, "2026-12-03": 1.1})],
            "intro_md": "Pre-open paragraph.", "legend_md": "fetched at 2026-12-04 03:21 ET"}


def _claim(cid, **over):
    c = {"id": cid, "order": int(re.sub(r"[^0-9]", "", cid) or 1), "title": f"Claim {cid}", "label": "MOSTLY_FUD",
         "verdict": "REAL_EVENT_OVERSTATED", "md": f"**Label: MOSTLY_FUD** body of {cid}",
         "exposed": [{"symbol": "MSTR", "direction": "hit (small)", "mechanism": "holds BTC on the balance sheet"}],
         "date": "2026-12-03"}
    c.update(over)
    return c


def _day(date="2026-12-03", **over):
    d = {"date": date, "title": f"News FUD check — {date}", "preamble_md": "his ask, quoted",
         "answer_md": "The answer.", "mstr_md": "MSTR section", "dropped_md": "dropped", "caveats_md": "caveats",
         "report_path": "/Users/someone/private-dir/eod/2026-12-03.md",
         "label_counts": {"BOGUS": 99}, "claim_index": [{"id": "zz"}], "volume": _vol_daytime()}
    d.update(over)
    return d


def _bundle(rid="2026-12-03", **over):
    b = {"run_id": rid, "written_at": "2026-12-03T13:54:00-05:00", "written_at_source": "report file mtime",
         "expect_claims": 3, "day": _day(rid[:10]),
         "claims": [_claim("c3"), _claim("c1"), _claim("c2", label="REAL", verdict=None)]}
    b.update(over)
    return b


def _ok(rid="2026-12-03", bundle=None):
    doc, errors, notes = NF.validate_bundle(rid, _bundle(rid) if bundle is None else bundle)
    assert errors == [] and doc is not None, errors
    return doc, notes


def _errs(rid, bundle):
    doc, errors, _ = NF.validate_bundle(rid, bundle)
    assert doc is None and errors, "expected a refusal"
    return errors


def _refused_with_zero_store_calls(rid, bundle):
    fc = FakeColl()
    res = NF.ingest(rid, bundle, written_at="2026-12-03T13:54:00-05:00", now=NOW, coll=fc)
    assert res["ok"] is False and res["errors"], res
    assert fc.calls == []
    return res["errors"]


def _deep(n):
    d = {"x": 1}
    for _ in range(n - 1):
        d = {"x": d}
    return d


def test_the_fake_raises_on_bool_like_pymongo():
    with pytest.raises(NotImplementedError):
        bool(FakeColl())


# ── 1. a valid bundle ────────────────────────────────────────────────────────────────────────────────────────────
def test_01_valid_bundle_recomputes_counts_sorts_claims_and_keeps_only_the_basename():
    b = _bundle(claims=[_claim("c3"), _claim("c1"), _claim("c2", label="REAL"), _claim("c2b", order=2, label="  ")])
    b["expect_claims"] = 4
    b["day"]["mystery"] = "x"
    doc, notes = _ok(bundle=b)
    assert [c["id"] for c in doc["claims"]] == ["c1", "c2", "c2b", "c3"]
    assert doc["label_counts"] == {"MOSTLY_FUD": 2, "REAL": 1, NF.UNLABELLED: 1}      # the bundle's BOGUS ignored
    assert doc["n_claims"] == 4 and doc["_id"] == doc["run_id"] == "2026-12-03" and doc["schema"] == NF.SCHEMA
    assert doc["day"]["report_file"] == "2026-12-03.md"
    assert "private-dir" not in json.dumps(doc) and "/Users/someone" not in json.dumps(doc)     # N
    assert "report_path" not in doc["day"] and "label_counts" not in doc["day"] and "claim_index" not in doc["day"]
    assert "ignored: day.mystery" in notes
    assert all(set(c) == set(NF.CLAIM_KEYS) for c in doc["claims"])                          # claim `date` dropped
    assert doc["claims"][1]["label"] == "REAL"
    assert [c for c in doc["claims"] if c["id"] == "c2b"][0]["label"] is None               # blank → None


def test_01_order_absent_is_position_plus_one():
    b = _bundle(claims=[{k: v for k, v in _claim("c9").items() if k != "order"}, _claim("c1", order=5)])
    b["expect_claims"] = 2
    doc, _ = _ok(bundle=b)
    assert [(c["id"], c["order"]) for c in doc["claims"]] == [("c9", 1), ("c1", 5)]


# ── 2. N — shape refusals ────────────────────────────────────────────────────────────────────────────────────────
def _bad_bundles():
    def b(**kw):
        x = _bundle()
        x.pop("expect_claims")
        x.update(kw)
        return x

    def claim_without(key):
        c = _claim("c1")
        c.pop(key)
        return b(claims=[c])

    def day_with(**kw):
        x = b()
        x["day"].update(kw)
        return x

    def vol_with(**kw):
        x = b()
        x["day"]["volume"].update(kw)
        return x

    return {
        "bundle_list": [], "bundle_str": "x", "bundle_none": None, "bundle_number": 7,
        "day_missing": {k: v for k, v in b().items() if k != "day"}, "day_not_dict": b(day=["x"]),
        "claims_missing": {k: v for k, v in b().items() if k != "claims"}, "claims_dict": b(claims={"c1": {}}),
        "claims_str": b(claims="c1"), "claims_none": b(claims=None), "claim_not_dict": b(claims=["c1"]),
        "claim_no_id": claim_without("id"), "claim_no_title": claim_without("title"),
        "claim_no_md": claim_without("md"), "claim_blank_title": b(claims=[_claim("c1", title="   ")]),
        "dup_ids": b(claims=[_claim("c1"), _claim("c1", order=2)]), "md_not_str": b(claims=[_claim("c1", md=5)]),
        "order_true": b(claims=[_claim("c1", order=True)]), "volume_list": day_with(volume=[1]),
        "rows_not_list": vol_with(rows={"a": 1}), "row_not_dict": vol_with(rows=[_row("A"), "B"]),
        "intro_md_number": vol_with(intro_md=5),
        "exposed_not_list": b(claims=[_claim("c1", exposed="MSTR")]),
        "symbol_script": b(claims=[_claim("c1", exposed=[{"symbol": "<script>", "direction": "hit",
                                                            "mechanism": "m"}])]),
        "symbol_lower": b(claims=[_claim("c1", exposed=[{"symbol": "mstr", "direction": "hit", "mechanism": "m"}])]),
        "symbol_11": b(claims=[_claim("c1", exposed=[{"symbol": "ABCDEFGHIJK", "direction": "hit",
                                                       "mechanism": "m"}])]),
        "gg_list": day_with(gg=[1, 2]), "date_differs": day_with(date="2026-12-02"),
        "date_feb30": day_with(date="2026-02-30"), "bundle_run_id_differs": b(run_id="2026-12-02"),
    }


@pytest.mark.parametrize("name", sorted(_bad_bundles()))
def test_02_N_each_bad_shape_is_refused_with_zero_store_calls(name):
    bundle = _bad_bundles()[name]
    _errs("2026-12-03", bundle)
    _refused_with_zero_store_calls("2026-12-03", bundle)


def test_02_N_every_error_of_one_bundle_comes_back_together():
    b = _bundle(claims=[_claim("c1", md=5), _claim("c2", exposed="MSTR")])
    b.pop("expect_claims")
    errors = _errs("2026-12-03", b)
    assert len(errors) == 2 and any("c1.md" in e for e in errors) and any("c2.exposed" in e for e in errors)


# ── 3. [C1] empty report + expect_claims ─────────────────────────────────────────────────────────────────────────
def test_03_N_no_claim_and_no_body_section_is_refused_even_with_a_preamble():
    b = _bundle(claims=[])
    b.pop("expect_claims")
    for k in NF.BODY_MD_KEYS:
        b["day"][k] = "  \n"
    b["day"]["preamble_md"] = "a preamble does not save it"
    assert NF.EMPTY_REPORT in _errs("2026-12-03", b)
    assert NF.EMPTY_REPORT in _refused_with_zero_store_calls("2026-12-03", b)


def test_03_zero_claims_with_an_answer_section_is_accepted():
    b = _bundle(claims=[])
    b.pop("expect_claims")
    for k in NF.BODY_MD_KEYS:
        b["day"][k] = ""
    b["day"]["answer_md"] = "Nothing market-moving in 48h."
    doc, _ = _ok(bundle=b)
    assert doc["n_claims"] == 0 and doc["label_counts"] == {}


@pytest.mark.parametrize("n", [0, 7])
def test_03_N_expect_claims_mismatch_names_both_numbers(n):
    b = _bundle(claims=[_claim(f"c{i}") for i in range(1, n + 1)], expect_claims=8)
    errors = _errs("2026-12-03", b)
    assert f"the report has 8 claim headings, the bundle carries {n} claims" in errors


def test_03_expect_claims_equal_is_accepted():
    _ok(bundle=_bundle(expect_claims=3))


@pytest.mark.parametrize("bad", [True, "8", 3.0])
def test_03_N_expect_claims_must_be_an_int(bad):
    assert "expect_claims is not an integer" in _errs("2026-12-03", _bundle(expect_claims=bad))


# ── 4. [C8] run ids, claim ids, symbols — fullmatch and [0-9] only ───────────────────────────────────────────────
BAD_RUN_IDS = ["", "abc", "2026-13-40", "2026-12-03_evening", "2026-12-03-Evening", "2026-12-03-", "../2026-12-03",
               "2026-12-03/x", "2026-12-03-" + "a" * 38, "2026-12-03-evening\n", "２０２６-12-03", None, 7]


@pytest.mark.parametrize("rid", BAD_RUN_IDS)
def test_04_N_bad_run_ids_refused_by_validate_and_404_without_a_store_call(rid):
    assert len("2026-12-03-" + "a" * 38) == 49
    b = _bundle()
    b.pop("run_id")
    _errs(rid, b)
    fc = FakeColl([{"_id": "2026-12-03", "run_id": "2026-12-03"}])
    assert NF.report_response(rid, coll=fc) == (404, {"detail": NF.NOT_FOUND})
    assert fc.calls == []


def test_04_good_run_ids_pass():
    for rid in ("2026-12-03", "2026-12-03-evening", "2026-12-04-preopen", "2026-12-04-run2"):
        b = _bundle(rid)
        _ok(rid, b)


def test_04_N_trailing_newline_in_a_claim_id_or_a_symbol_is_an_error():
    b = _bundle(claims=[_claim("c1", id="c1\n"),
                        _claim("c2", exposed=[{"symbol": "MSTR\n", "direction": "hit", "mechanism": "m"}])])
    b.pop("expect_claims")
    errors = _errs("2026-12-03", b)
    assert any("is not a claim id" in e for e in errors) and any("is not a ticker" in e for e in errors)


def test_04_source_uses_fullmatch_only():
    for pat in ("RUN_ID_RE", "CLAIM_ID_RE", "SYMBOL_RE", "WRITTEN_AT_RE", "DATE_RE"):
        assert f"{pat}.match(" not in SRC and f"{pat}.search(" not in SRC
    assert "strptime(" not in SRC
    assert r"\d" not in SRC.split("RUN_ID_RE = ", 1)[1].split("UNLABELLED =", 1)[0]


# ── 5. [C6] caps cut, never refuse ───────────────────────────────────────────────────────────────────────────────
def test_05_long_title_label_verdict_are_cut_and_noted_never_refused():
    b = _bundle(claims=[_claim("c1", title="T" * 400, label="L" * 61, verdict="V" * 61)])
    b["expect_claims"] = 1
    b["day"]["title"] = "D" * 301
    doc, notes = _ok(bundle=b)
    assert len(doc["title"]) == NF.MAX_TITLE_CHARS and doc["title"].endswith(NF.TRIM_MARK)
    c = doc["claims"][0]
    assert len(c["title"]) == NF.MAX_TITLE_CHARS and c["title"].endswith(NF.TRIM_MARK)
    assert len(c["label"]) == NF.MAX_LABEL_CHARS and c["label"].endswith(NF.TRIM_MARK)
    assert len(c["verdict"]) == NF.MAX_LABEL_CHARS and c["verdict"].endswith(NF.TRIM_MARK)
    for n in ("trimmed: day.title", "trimmed: c1.title", "trimmed: c1.label", "trimmed: c1.verdict"):
        assert n in notes
    fc = FakeColl()
    assert NF.ingest("2026-12-03", b, now=NOW, coll=fc)["ok"] is True


def test_05_N_exactly_at_the_cap_is_untouched_and_not_noted():
    b = _bundle(claims=[_claim("c1", title="T" * NF.MAX_TITLE_CHARS, label="L" * NF.MAX_LABEL_CHARS,
                               verdict="V" * NF.MAX_LABEL_CHARS)])
    b["expect_claims"] = 1
    b["day"]["title"] = "D" * NF.MAX_TITLE_CHARS
    doc, notes = _ok(bundle=b)
    assert doc["title"] == "D" * NF.MAX_TITLE_CHARS
    c = doc["claims"][0]
    assert (c["title"], c["label"], c["verdict"]) == ("T" * 300, "L" * 60, "V" * 60)
    assert not [n for n in notes if n.startswith("trimmed:")]


# ── 6. [C11] the claim trim is on CHARACTERS ─────────────────────────────────────────────────────────────────────
def test_06_an_oversize_claim_is_cut_on_characters_and_fits():
    md = "×" * 200_000 + "🧾" * 1_000
    b = _bundle(claims=[_claim("c1", md=md)], expect_claims=1)
    doc, _ = _ok(bundle=b)
    c = doc["claims"][0]
    assert c["cut"] is True and NF._size(c) <= NF.MAX_CLAIM_BYTES
    assert c["md"].endswith(NF.CUT_NOTE) and c["md"].encode("utf-8").decode("utf-8") == c["md"]
    assert md.startswith(c["md"][: -len(NF.CUT_NOTE)])
    res = NF.ingest("2026-12-03", b, now=NOW, coll=FakeColl())
    assert res["ok"] is True and res["cut"] == ["c1"]


def test_06_N_a_claim_exactly_at_the_cap_is_byte_identical_and_one_more_char_is_cut():
    probe, _ = _ok(bundle=_bundle(claims=[_claim("c1", md="")], expect_claims=1))
    room = NF.MAX_CLAIM_BYTES - NF._size(probe["claims"][0])
    md = "a" * room
    doc, _ = _ok(bundle=_bundle(claims=[_claim("c1", md=md)], expect_claims=1))
    assert doc["claims"][0]["md"] == md and doc["claims"][0]["cut"] is False
    assert NF._size(doc["claims"][0]) == NF.MAX_CLAIM_BYTES
    over, _ = _ok(bundle=_bundle(claims=[_claim("c1", md=md + "a")], expect_claims=1))
    assert over["claims"][0]["cut"] is True


def test_06_N_source_never_slices_encoded_bytes():
    assert ".encode()[:" not in SRC and '.encode("utf-8")[:' not in SRC and ".encode('utf-8')[:" not in SRC


# ── 7. the report cap ────────────────────────────────────────────────────────────────────────────────────────────
def test_07_N_a_report_over_the_cap_is_refused_with_no_write():
    claims = [_claim(f"c{i}", md="a" * 200_000) for i in range(1, 23)]
    b = _bundle(claims=claims, expect_claims=len(claims))
    errors = _refused_with_zero_store_calls("2026-12-03", b)
    assert any(f"over {NF.MAX_REPORT_BYTES}" in e for e in errors)


def test_07_bytes_is_the_one_size_measure_of_the_doc():
    doc, _ = _ok()
    d = dict(doc)
    b = d.pop("bytes")
    assert b == NF._size(d) and b > 0


# ── 8. [C3, C4] volume drift kept verbatim, odd cells noted, key safety ──────────────────────────────────────────
@pytest.mark.parametrize("vol", [_vol_daytime(), _vol_evening(), _vol_preopen()],
                         ids=["daytime", "evening", "preopen"])
def test_08_the_three_real_volume_shapes_validate_with_rows_verbatim(vol):
    b = _bundle()
    b["day"]["volume"] = copy.deepcopy(vol)
    doc, notes = _ok(bundle=b)
    v = doc["day"]["volume"]
    assert v["rows"] == vol["rows"]
    assert set(v) == set(NF.VOLUME_KEYS)
    assert not [n for n in notes if n.startswith("odd:")]


def test_08_preopen_dict_extra_and_null_columns_are_stored():
    b = _bundle()
    b["day"]["volume"] = _vol_preopen()
    doc, _ = _ok(bundle=b)
    r = doc["day"]["volume"]["rows"][0]
    assert r["prior3_day_vol_x"] == {"2026-12-01": 1.2, "2026-12-02": 0.7, "2026-12-03": 2.0}
    assert r["today_so_far_x"] is None and r["today_chg_pct"] is None and r["today_pm_x"] == 0.0
    assert doc["day"]["volume"]["legend_md"] == "fetched at 2026-12-04 03:21 ET"
    assert doc["day"]["volume"]["asof"] is None and doc["day"]["volume"]["base_days"] is None


def test_08_odd_cells_are_kept_and_counted_once_per_key():
    b = _bundle()
    rows = [_row("A", word={"rule": "rising"}, prev_rvol=[1, 2], today_pm_x=True),
            _row("B", word={"rule": "falling"}), _row("C")]
    b["day"]["volume"]["rows"] = rows
    doc, notes = _ok(bundle=b)
    assert doc["day"]["volume"]["rows"] == rows
    odd = sorted(n for n in notes if n.startswith("odd: day.volume.rows."))
    assert odd == ["odd: day.volume.rows.prev_rvol ×1", "odd: day.volume.rows.today_pm_x ×1",
                   "odd: day.volume.rows.word ×2"]
    assert NF.ingest("2026-12-03", b, now=NOW, coll=FakeColl())["ok"] is True


@pytest.mark.parametrize("key,val", [("asof", 5), ("last_bar_cutoff", [1]), ("base_days", "x"),
                                     ("base_days", [1, 2]), ("prior3_days", {"a": 1})])
def test_08_odd_stamp_fields_become_none_with_a_note(key, val):
    b = _bundle()
    b["day"]["volume"][key] = val
    doc, notes = _ok(bundle=b)
    assert doc["day"]["volume"][key] is None and f"odd: day.volume.{key}" in notes


def test_08_an_unknown_volume_key_is_dropped_and_noted():
    b = _bundle()
    b["day"]["volume"]["group_lines"] = ["x"]
    doc, notes = _ok(bundle=b)
    assert "group_lines" not in doc["day"]["volume"] and "ignored: day.volume.group_lines" in notes


UNSAFE = {"dollar": {"$where": 1}, "dotted": {"a.b": 1}, "empty": {"": 1}, "nul": {"a\x00b": 1},
          "non_str": {1: "x"}, "deep9": _deep(9), "nested_dollar": {"ok": {"$gt": 1}},
          "in_list": {"ok": [{"a.b": 1}]}}


@pytest.mark.parametrize("name", sorted(UNSAFE))
def test_08_N_key_safety_in_rows_and_in_gg_names_the_path_and_writes_nothing(name):
    b = _bundle()
    b["day"]["volume"]["rows"] = [_row("A"), UNSAFE[name]]
    errors = _errs("2026-12-03", b)
    assert any(e.startswith("day.volume.rows[") for e in errors), errors
    _refused_with_zero_store_calls("2026-12-03", b)
    g = _bundle()
    g["day"]["gg"] = {"names": [UNSAFE[name]]} if name != "deep9" else UNSAFE[name]
    errors = _errs("2026-12-03", g)
    assert any(e.startswith("day.gg") for e in errors), errors
    _refused_with_zero_store_calls("2026-12-03", g)


def test_08_depth_eight_is_allowed_and_gg_is_kept_verbatim():
    b = _bundle()
    b["day"]["volume"]["rows"] = [_deep(8)]
    b["day"]["gg"] = dict(_deep(8), rows=[{"symbol": "AKAN"}])
    doc, _ = _ok(bundle=b)
    assert doc["day"]["gg"] == b["day"]["gg"] and doc["day"]["volume"]["rows"] == [_deep(8)]


def test_08_gg_absent_or_none_is_not_stored():
    b = _bundle()
    b["day"]["gg"] = None
    doc, _ = _ok(bundle=b)
    assert "gg" not in doc["day"]


# ── 9. NaN / inf ─────────────────────────────────────────────────────────────────────────────────────────────────
def test_09_nan_and_inf_in_a_row_are_stored_as_none():
    b = _bundle()
    b["day"]["volume"]["rows"] = [_row("A", prev_rvol=float("nan"), prev_ah_x=float("inf"),
                                       prior3_rvol=[float("-inf"), 1.0])]
    fc = FakeColl()
    assert NF.ingest("2026-12-03", b, now=NOW, coll=fc)["ok"] is True
    r = fc.rows[0]["day"]["volume"]["rows"][0]
    assert r["prev_rvol"] is None and r["prev_ah_x"] is None and r["prior3_rvol"] == [None, 1.0]


def test_09_N_nan_planted_in_the_store_never_reaches_either_route(monkeypatch):
    doc, _ = _ok()
    doc.update(written_at_epoch=float("nan"), ingested_at_epoch=NOW, n_claims=float("nan"),
               label_counts={"REAL": float("inf")})
    doc["day"]["volume"]["rows"][0]["prev_rvol"] = float("nan")
    fc = FakeColl([doc])
    c = _client(monkeypatch, fc)
    for path in ("/chart-maps/news/fud", "/chart-maps/news/fud/2026-12-03"):
        r = c.get(path, headers={"X-User-Email": OWNER})
        assert r.status_code == 200 and "NaN" not in r.text and "Infinity" not in r.text
        json.loads(r.text)


# ── 10. [C5, C13] written_at ─────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw", ["2026-12-03T17:30:00-05:00", "2026-12-03T17:30:00-0500", "2026-12-03T22:30:00Z",
                                 "2026-12-03T17:30:00.5-05:00", "2026-12-03 17:30-05:00",
                                 "  2026-12-03T17:30:00-05:00  "])
def test_10_every_offset_form_gives_one_epoch(raw):
    assert NF.parse_written_at(raw) == EPOCH_1730


@pytest.mark.parametrize("raw", ["2026-12-03T17:30:00", "2026-13-03T17:30:00Z", "2026-12-03T17:30:00+25:00",
                                 "junk", 5, None, True, "2026-12-03T17:30:00-05:00\nx", "２０２６-12-03T17:30:00Z"])
def test_10_N_unreadable_written_at_is_none_and_an_ingest_error(raw):
    assert NF.parse_written_at(raw) is None
    b = _bundle()
    b["written_at"] = raw
    fc = FakeColl()
    res = NF.ingest("2026-12-03", b, now=NOW, coll=fc)
    assert res["ok"] is False and res["errors"] and fc.calls == []
    if raw is None:
        assert res["errors"] == [NF.WRITTEN_AT_MISSING]


def test_10_N_missing_written_at_is_refused_with_no_fallback_to_now_and_exit_2(monkeypatch):
    b = _bundle()
    b.pop("written_at")
    fc = FakeColl()
    res = NF.ingest("2026-12-03", b, now=NOW, coll=fc)
    assert res == {"ok": False, "errors": [NF.WRITTEN_AT_MISSING], "notes": []} and fc.calls == []
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    code, lines = _cli(["ingest", "--run-id", "2026-12-03"], json.dumps(b))
    assert code == NF.EXIT_INVALID and lines[0]["errors"] == [NF.WRITTEN_AT_MISSING] and fc.calls == []


def test_10_N_a_replace_without_written_at_does_not_reuse_the_previous_doc():
    fc = FakeColl()
    assert NF.ingest("2026-12-03", _bundle(), now=NOW, coll=fc)["ok"] is True
    b = _bundle()
    b.pop("written_at")
    res = NF.ingest("2026-12-03", b, replace=True, now=NOW + 60, coll=fc)
    assert res["errors"] == [NF.WRITTEN_AT_MISSING] and len(fc.writes()) == 1


def test_10_the_flag_wins_and_the_source_is_recorded():
    fc = FakeColl()
    NF.ingest("2026-12-03", _bundle(), written_at="2026-12-03T22:30:00Z", now=NOW, coll=fc)
    assert fc.rows[0]["written_at_epoch"] == EPOCH_1730 and fc.rows[0]["written_at_source"] == "flag"
    assert fc.rows[0]["written_at_iso"] == "2026-12-03T22:30:00Z"
    fc = FakeColl()
    NF.ingest("2026-12-03", _bundle(), now=NOW, coll=fc)
    assert fc.rows[0]["written_at_source"] == "report file mtime"
    b = _bundle()
    b.pop("written_at_source")
    fc = FakeColl()
    NF.ingest("2026-12-03", b, now=NOW, coll=fc)
    assert fc.rows[0]["written_at_source"] == "bundle"
    b["written_at_source"] = "x" * 100
    fc = FakeColl()
    NF.ingest("2026-12-03", b, now=NOW, coll=fc)
    assert fc.rows[0]["written_at_source"] == "x" * 40


def test_10_source_has_no_fromisoformat():
    assert "fromisoformat" not in SRC


# ── 11. [C2] an id already loaded ────────────────────────────────────────────────────────────────────────────────
def test_11_N_a_second_load_without_replace_is_refused_and_writes_nothing(monkeypatch):
    fc = FakeColl()
    first = NF.ingest("2026-12-03", _bundle(), now=NOW, coll=fc)
    assert first["ok"] is True and first["replaced"] is False
    before = copy.deepcopy(fc.rows)
    b = _bundle()
    b["day"]["title"] = "another"
    res = NF.ingest("2026-12-03", b, now=NOW + 60, coll=fc)
    assert res == {"ok": False, "errors": [NF.EXISTS], "exists": True, "run_id": "2026-12-03"}
    assert len(fc.writes()) == 1 and fc.rows == before
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    code, lines = _cli(["ingest", "--run-id", "2026-12-03"], json.dumps(b))
    assert code == NF.EXIT_EXISTS == 4 and lines[0]["exists"] is True and fc.rows == before


def test_11_replace_overwrites_one_doc_keeps_created_and_moves_ingested():
    fc = FakeColl()
    b = _bundle()
    b["day"]["gg"] = {"names": ["AKAN"]}
    NF.ingest("2026-12-03", b, now=NOW, coll=fc)
    b2 = _bundle(claims=[_claim("c1"), _claim("c2")], expect_claims=2)
    b2["day"]["title"] = "new title"
    res = NF.ingest("2026-12-03", b2, replace=True, now=NOW + 3600, coll=fc)
    assert res["ok"] is True and res["replaced"] is True and res["n_claims"] == 2
    assert len(fc.rows) == 1
    d = fc.rows[0]
    assert d["title"] == "new title" and [c["id"] for c in d["claims"]] == ["c1", "c2"] and "gg" not in d["day"]
    assert d["created_at_epoch"] == NOW and d["ingested_at_epoch"] == NOW + 3600
    w = fc.writes()
    assert len(w) == 2 and all(c[1] == {"_id": "2026-12-03"} and c[2] is True for c in w)
    assert [c[0] for c in fc.calls] == ["find_one", "replace_one", "find_one", "replace_one"]


def test_11_cli_replace_flag_through_main(monkeypatch):
    fc = FakeColl()
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    assert _cli(["ingest", "--run-id", "2026-12-03"], json.dumps(_bundle()))[0] == 0
    code, lines = _cli(["ingest", "--run-id", "2026-12-03", "--replace"], json.dumps(_bundle()))
    assert code == 0 and lines[0]["replaced"] is True and len(fc.rows) == 1


# ── 12. [C9] store faults ────────────────────────────────────────────────────────────────────────────────────────
def test_12_N_a_failing_write_or_read_is_ok_false_never_an_exception():
    res = NF.ingest("2026-12-03", _bundle(), now=NOW, coll=FakeColl(fail={"replace_one"}))
    assert res["ok"] is False and res["errors"] == ["write failed: RuntimeError"] and res["store"] is False
    fc = FakeColl(fail={"find_one"})
    res = NF.ingest("2026-12-03", _bundle(), now=NOW, coll=fc)
    assert res["ok"] is False and res["errors"] == ["read failed: RuntimeError"] and fc.writes() == []


def test_12_N_store_down_is_exit_3(monkeypatch):
    monkeypatch.setattr(NF, "_coll", lambda: None)
    assert NF.ingest("2026-12-03", _bundle(), now=NOW)["errors"] == [NF.STORE_DOWN]
    code, lines = _cli(["ingest", "--run-id", "2026-12-03"], json.dumps(_bundle()))
    assert code == NF.EXIT_STORE == 3 and lines[0]["ok"] is False


@pytest.mark.parametrize("fail", ["find", "iter"])
def test_12_N_list_survives_a_raising_find_and_a_cursor_that_raises_on_iteration(fail):
    doc, _ = _ok()
    body = NF.list_payload(coll=FakeColl([doc], fail={fail}), now=NOW)
    assert body["ok"] is False and body["reason"] == NF.STORE_DOWN and body["reports"] == [] and body["count"] == 0


def test_12_N_report_read_fault_is_503():
    assert NF.report_response("2026-12-03", coll=FakeColl(fail={"find_one"})) == (503, {"detail": NF.STORE_DOWN})


# ── 13. list order ───────────────────────────────────────────────────────────────────────────────────────────────
def _stored(rid, written):
    b = _bundle(rid)
    fc = FakeColl()
    assert NF.ingest(rid, b, written_at=written, now=NOW, coll=fc)["ok"] is True
    return fc.rows[0]


def test_13_newest_first_by_date_then_written_time():
    docs = [_stored("2026-12-04-preopen", "2026-12-04T03:35:00-05:00"),
            _stored("2026-12-03", "2026-12-03T13:54:00-05:00"),
            _stored("2026-12-04", "2026-12-04T16:50:00-05:00"),
            _stored("2026-12-03-evening", "2026-12-03T17:49:00-05:00")]
    fc = FakeColl(docs + [{"_id": "x", "date": "2026-12-09"}, "not a dict", 7])
    body = NF.list_payload(coll=fc, now=NOW)
    ids = [r["run_id"] for r in body["reports"]]
    assert ids == ["2026-12-04", "2026-12-04-preopen", "2026-12-03-evening", "2026-12-03"]
    assert ids[0] != "2026-12-04-preopen" and sorted(ids, reverse=True)[0] == "2026-12-04-preopen"   # N
    assert body["count"] == 4 and body["ok"] is True and body["measured"] is False and body["note"] == NF.NOTE
    for r in body["reports"]:
        assert tuple(r) == NF.LIST_KEYS
        assert "claims" not in r and "day" not in r and "md" not in json.dumps(r)
    assert body["reports"][1]["written_at_label"] == "2026-12-04 03:35 ET"
    assert body["reports"][0]["ingested_at_label"] == NF.et_label(NOW)
    assert fc.calls == [("find", {}, {"day": 0, "claims": 0})]


# ── 14 / 15. the payloads ────────────────────────────────────────────────────────────────────────────────────────
def test_14_empty_store_is_ok_true_and_store_down_is_ok_false_with_the_note(monkeypatch):
    body = NF.list_payload(coll=FakeColl(), now=NOW)
    assert body["ok"] is True and body["reports"] == [] and body["count"] == 0
    c = _client(monkeypatch, FakeColl())
    r = c.get("/chart-maps/news/fud", headers={"X-User-Email": OWNER})
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["reports"] == []
    c = _client(monkeypatch, None)
    r = c.get("/chart-maps/news/fud", headers={"X-User-Email": OWNER})
    j = r.json()
    assert r.status_code == 200 and j["ok"] is False and j["reason"] == NF.STORE_DOWN and j["reports"] == []
    assert j["note"] == NF.NOTE and j["measured"] is False


def test_15_one_report_known_unknown_and_store_down(monkeypatch):
    fc = FakeColl()
    NF.ingest("2026-12-03", _bundle(), now=NOW, coll=fc)
    code, body = NF.report_response("2026-12-03", coll=fc)
    assert code == 200 and "_id" not in body and body["measured"] is False
    assert len(body["claims"]) == 3 and body["day"]["answer_md"] == "The answer."
    assert body["written_at_label"] == "2026-12-03 13:54 ET" and body["written_at_source"] == "report file mtime"
    assert body["ingested_at_label"] == body["created_at_label"] == NF.et_label(NOW)
    assert NF.report_response("2026-12-04", coll=fc) == (404, {"detail": NF.NOT_FOUND})
    c = _client(monkeypatch, fc)
    h = {"X-User-Email": OWNER}
    assert c.get("/chart-maps/news/fud/2026-12-03", headers=h).json()["claims"][0]["id"] == "c1"
    assert c.get("/chart-maps/news/fud/nope", headers=h).status_code == 404
    assert c.get("/chart-maps/news/fud/2026-12-09", headers=h).status_code == 404
    c = _client(monkeypatch, None)
    r = c.get("/chart-maps/news/fud/2026-12-03", headers=h)
    assert r.status_code == 503 and r.json() == {"detail": NF.STORE_DOWN}


# ── 16. [C7] the reader gate ─────────────────────────────────────────────────────────────────────────────────────
def _client(monkeypatch, coll):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from chart_maps import api as API
    monkeypatch.setattr(NF, "_coll", lambda: coll)
    app = FastAPI()
    app.include_router(API.router)
    return TestClient(app)


PATHS = ("/chart-maps/news/fud", "/chart-maps/news/fud/2026-12-03")


def _loaded():
    fc = FakeColl()
    NF.ingest("2026-12-03", _bundle(), now=NOW, coll=fc)
    fc.calls.clear()
    return fc


def test_16_the_primary_owner_reads_both_routes(monkeypatch):
    fc = _loaded()
    c = _client(monkeypatch, fc)
    for p in PATHS:
        assert c.get(p, headers={"X-User-Email": OWNER}).status_code == 200
    assert c.get(PATHS[0], headers={"X-User-Email": "  " + OWNER.upper()}).status_code == 200


@pytest.mark.parametrize("who", ["other", "cohost", "none"])
def test_16_N_anyone_else_gets_the_stealth_404_or_401_with_zero_store_calls(monkeypatch, who):
    import auth
    from ollama_chat.api import is_primary_admin
    monkeypatch.setattr(auth, "HOUSE_OWNER_EMAILS", [OWNER, COHOST])
    assert auth.is_admin_email(COHOST) is True and is_primary_admin(COHOST) is False
    fc = _loaded()
    c = _client(monkeypatch, fc)
    for p in PATHS:
        if who == "none":
            assert c.get(p).status_code == 401
        else:
            r = c.get(p, headers={"X-User-Email": OTHER if who == "other" else COHOST})
            assert r.status_code == 404 and r.json() == {"detail": "Not Found"}
    assert fc.calls == []


def test_16_N_a_direct_call_with_the_depends_object_is_a_non_owner(monkeypatch):
    from chart_maps import api as API
    fc = _loaded()
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    for call in (lambda: API.chart_maps_news_fud_list(), lambda: API.chart_maps_news_fud_report("2026-12-03")):
        with pytest.raises(HTTPException) as e:
            asyncio.run(call())
        assert e.value.status_code == 404
    assert fc.calls == []


def test_16_the_switch_opens_only_on_the_exact_tab_value_and_fails_closed(monkeypatch):
    assert NF.READERS == NF.READERS_OWNER
    fc = _loaded()
    c = _client(monkeypatch, fc)
    monkeypatch.setattr(NF, "READERS", NF.READERS_TAB)
    for p in PATHS:
        assert c.get(p, headers={"X-User-Email": OTHER}).status_code == 200
    for junk in ("junk", "", None, "TAB", "tab "):
        monkeypatch.setattr(NF, "READERS", junk)
        for p in PATHS:
            assert c.get(p, headers={"X-User-Email": OTHER}).status_code == 404
            assert c.get(p, headers={"X-User-Email": OWNER}).status_code == 200


# ── 17. routes ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_17_N_only_get_exists_each_path_once_and_the_news_route_is_untouched(monkeypatch):
    from chart_maps import api as API
    c = _client(monkeypatch, _loaded())
    h = {"X-User-Email": OWNER}
    for p in PATHS:
        assert c.post(p, headers=h).status_code == 405
        assert c.put(p, headers=h).status_code == 405
        assert c.delete(p, headers=h).status_code == 405
    for p in ("/chart-maps/news/fud", "/chart-maps/news/fud/{run_id}"):
        got = [sorted(getattr(r, "methods", ())) for r in API.router.routes if r.path == p]
        assert got == [["GET"]]
    assert dict(inspect.signature(API.chart_maps_news).parameters) == {}
    assert not [r.path for r in API.router.routes if r.path.startswith("/chart-maps/{")]
    src = Path(API.__file__).read_text(encoding="utf-8")
    news = src.index('@router.get("/chart-maps/news")')
    reader = src.index("def _news_fud_reader")
    fud = src.index('@router.get("/chart-maps/news/fud")')
    one = src.index('@router.get("/chart-maps/news/fud/{run_id}")')
    assert news < reader < fud < one
    for name in ("chart_maps_news_fud_list", "chart_maps_news_fud_report"):
        body = inspect.getsource(getattr(API, name))
        first = [ln.strip() for ln in body.split('"""')[2].splitlines() if ln.strip()][0]
        assert first == "if not _news_fud_reader(email):" and "404" in body and "_scrub(" in body


# ── 18. the CLI ──────────────────────────────────────────────────────────────────────────────────────────────────
def _cli(argv, text, stdin=None):
    out = io.StringIO()
    code = NF.main(argv, stdin=io.StringIO(text) if stdin is None else stdin, stdout=out, stderr=io.StringIO())
    raw = out.getvalue()
    assert raw.endswith("\n") and raw.count("\n") == 1, raw[:200]
    return code, [json.loads(raw)]


def test_18_valid_ingest_prints_one_ok_line_and_exits_0(monkeypatch):
    fc = FakeColl()
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    code, lines = _cli(["ingest", "--run-id", "2026-12-03"], json.dumps(_bundle()))
    assert code == NF.EXIT_OK == 0 and lines[0]["ok"] is True and lines[0]["n_claims"] == 3
    assert lines[0]["written_at_iso"] == "2026-12-03T18:54:00Z"


def test_18_N_missing_run_id_is_argparse_exit_2(capsys):
    with pytest.raises(SystemExit) as e:
        NF.main(["ingest"], stdin=io.StringIO("{}"), stdout=io.StringIO())
    assert e.value.code == 2
    assert capsys.readouterr().out == ""


class _BinStdin:
    def __init__(self, data):
        self.buffer = io.BytesIO(data)


@pytest.mark.parametrize("case", ["empty", "blank", "not_json", "bad_shape", "oversize", "not_utf8", "nan_only"])
def test_18_N_bad_stdin_is_exit_2_with_exactly_one_ok_false_line(monkeypatch, case):
    fc = FakeColl()
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    stdin = None
    text = {"empty": "", "blank": "  \n ", "not_json": "not json", "bad_shape": json.dumps({"day": [], "claims": 1}),
            "oversize": "x" * (NF.MAX_STDIN_BYTES + 1), "not_utf8": "", "nan_only": "NaN"}[case]
    if case == "not_utf8":
        stdin = _BinStdin(b"\xff\xfe{")
    code, lines = _cli(["ingest", "--run-id", "2026-12-03", "--written-at", "2026-12-03T13:54:00-05:00"], text,
                       stdin=stdin)
    assert code == NF.EXIT_INVALID == 2 and lines[0]["ok"] is False and lines[0]["errors"]
    assert fc.calls == []


def test_18_binary_stdin_path_reads_utf8(monkeypatch):
    fc = FakeColl()
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    code, lines = _cli(["ingest", "--run-id", "2026-12-03"], "", stdin=_BinStdin(json.dumps(_bundle()).encode()))
    assert code == 0 and lines[0]["ok"] is True


def test_18_list_exit_0_and_store_down_exit_3(monkeypatch):
    fc = _loaded()
    monkeypatch.setattr(NF, "_coll", lambda: fc)
    code, lines = _cli(["list"], "")
    assert code == 0 and lines[0]["ok"] is True and lines[0]["count"] == 1
    assert [r["run_id"] for r in lines[0]["reports"]] == ["2026-12-03"]
    monkeypatch.setattr(NF, "_coll", lambda: None)
    code, lines = _cli(["list"], "")
    assert code == NF.EXIT_STORE and lines[0]["ok"] is False and lines[0]["reports"] == []


# ── 19. source guards ────────────────────────────────────────────────────────────────────────────────────────────
BANNED = {"alert_gates", "trading", "push", "zone_edge_entry", "llm", "anthropic", "ollama_chat", "requests", "httpx"}


def _imported(tree) -> set:
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                out |= set(a.name.split("."))
        elif isinstance(n, ast.ImportFrom):
            out |= set((n.module or "").split("."))
            out |= {a.name for a in n.names}
    return out


def test_19_N_module_imports_nothing_that_gates_trades_pushes_or_calls_a_model():
    assert _imported(TREE) & BANNED == set()
    top = set()
    for n in TREE.body:
        if isinstance(n, ast.Import):
            top |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            top.add((n.module or "").split(".")[0])
    assert top <= {"__future__", "argparse", "json", "logging", "math", "os", "re", "sys", "time", "datetime",
                   "zoneinfo", "typing"}


def test_19_N_one_write_call_and_no_other_store_mutation():
    calls = [n.func.attr for n in ast.walk(TREE) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    for bad in ("insert_one", "insert_many", "update_one", "update_many", "delete_one", "delete_many", "drop"):
        assert bad not in calls
    assert calls.count("replace_one") == 1 and SRC.count("replace_one(") == 1
    assert "coll or " not in SRC and "not coll" not in SRC
    assert '"risk_off"' not in SRC and "risk_off" not in SRC
    assert re.search(r"\bbounce\b", SRC, re.I) is None


def test_19_N_api_has_no_write_route_under_the_news_path():
    from chart_maps import api as API
    src = Path(API.__file__).read_text(encoding="utf-8")
    assert re.search(r'@router\.(post|put|delete|patch)\("[^"]*/chart-maps/news', src) is None


# ── 20. pins ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_20_pins():
    assert NF.COLLECTION == "news_fud_reports"
    assert NF.MAX_CLAIM_BYTES == 250_000
    assert NF.UNLABELLED == "UNLABELLED"
    assert (NF.EXIT_OK, NF.EXIT_INVALID, NF.EXIT_STORE, NF.EXIT_EXISTS) == (0, 2, 3, 4)
    assert NF.VOL_SCALAR_KEYS == ("symbol", "group", "word", "prev_chg_pct", "prev_rvol", "prev_last_hour_x",
                                  "prev_ah_x", "ah_chg_pct", "today_pm_x", "today_so_far_x", "today_chg_pct")
    assert NF.NOTE.endswith("Not advice.") and not re.search(r"[0-9]", NF.NOTE)
    assert NF.READERS == NF.READERS_OWNER == "owner" and NF.READERS_TAB == "tab"
    assert NF.MAX_REPORT_BYTES == 4 * 1024 * 1024 and NF.MAX_STDIN_BYTES == 2 * NF.MAX_REPORT_BYTES


def test_20_et_label_and_order_key_edges():
    assert NF.et_label(EPOCH_1730) == "2026-12-03 17:30 ET"
    for bad in (None, True, float("nan"), float("inf"), "1796337000"):
        assert NF.et_label(bad) is None                                                    # N
    assert NF.order_key({"date": 5, "written_at_epoch": float("nan"), "run_id": None}) == ("", 0.0, "")


# ── refix 2026-12-04: an int too large for a float is "not finite", never an OverflowError ───────────────────────
_HUGE = int("9" * 400)


def test_refix_N_huge_int_is_not_finite_and_small_ints_and_floats_still_are():
    assert NF._finite(_HUGE) is False and NF._finite(-_HUGE) is False
    assert NF._finite(10 ** 400) is False
    assert NF._finite(5) is True and NF._finite(2.5) is True and NF._finite(0) is True
    assert NF._finite(float("nan")) is False and NF._finite(True) is False and NF._finite("1") is False


def test_refix_N_huge_int_in_a_volume_row_is_kept_and_noted_never_a_refusal():
    b = _bundle()
    rows = [_row("A", prev_rvol=_HUGE), _row("B")]
    b["day"]["volume"]["rows"] = rows
    doc, notes = _ok(bundle=b)
    assert doc["day"]["volume"]["rows"][0]["prev_rvol"] == _HUGE
    assert "odd: day.volume.rows.prev_rvol ×1" in notes
    res = NF.ingest("2026-12-03", b, now=NOW, coll=FakeColl())
    assert res["ok"] is True, res


def test_refix_N_et_label_iso_and_order_key_on_a_huge_epoch_return_none_and_zero():
    assert NF.et_label(10 ** 400) is None
    assert NF._iso(10 ** 400) is None
    assert NF.order_key({"date": "2026-12-03", "written_at_epoch": 10 ** 400, "run_id": "r"}) == ("2026-12-03", 0.0, "r")
    assert NF.order_key({"date": "2026-12-03", "written_at_epoch": 5, "run_id": "r"}) == ("2026-12-03", 5.0, "r")
