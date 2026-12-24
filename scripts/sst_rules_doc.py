#!/usr/bin/env python3
"""Generate docs/sepa/short_term_rules.md from backend/sepa/short_term/rules.py (spec sepa_short_term v2.1 §4).

    backend/.venv/bin/python scripts/sst_rules_doc.py            write the doc
    backend/.venv/bin/python scripts/sst_rules_doc.py --check    exit 1 when the doc is stale

The doc is never edited by hand: tests/test_sst_core.py fails when it differs from `render()`.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "sepa" / "short_term_rules.md"
sys.path.insert(0, str(REPO / "backend"))

KIND_NAME = {"tlsw": "TLSW", "ttlac": "TTLAC", "video_minervini": "video, Minervini",
             "video_presenter": "video, IBD presenter", "house": "house", "ajay": "Ajay"}
VIDEO_NAME = {"https://www.youtube.com/watch?v=8x5KrPGtkNc": "V21 (IBD, 2021-04-21)",
              "https://www.youtube.com/watch?v=MfIzw77hR0w": "VCH (IBD, 2021-02-01)"}


def _cell(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _value(v) -> str:
    if v is None:
        return "not picked"
    if isinstance(v, list):
        return " / ".join(_value(x) for x in v)
    if isinstance(v, float):
        return f"{v:.4g}"
    if isinstance(v, int) and abs(v) >= 1_000_000:
        return f"{v:,}"
    return str(v)


def _source(s) -> str:
    if not s:
        return ""
    k = s.get("kind")
    if k in ("tlsw", "ttlac"):
        return f"{KIND_NAME[k]} p.{s['page']}: “{s['phrase']}”"
    if k in ("video_minervini", "video_presenter"):
        return f"{VIDEO_NAME.get(s['url'], s['url'])} {s['start']}–{s['end']} ({KIND_NAME[k]}): “{s['phrase']}”"
    if k == "house":
        return f"`{s['file']}` · `{s['symbol']}`"
    if k == "ajay":
        return f"Ajay {s['date']}: “{s['phrase']}”"
    return _cell(s)


def render(pub=None) -> str:
    if pub is None:
        from sepa.short_term import rules
        pub = rules.public()
    L = []
    L.append("# SEPA Short Term — rules (generated)")
    L.append("")
    L.append(f"**2026-12-24.** Generated from `backend/sepa/short_term/rules.py` by `scripts/sst_rules_doc.py`. "
             "Do not edit by hand: a test fails when this file is stale. Research only. Unmeasured. Not the strict "
             "8/8 list. The live scanner, the live Cheat / High Tight Flag tabs and every trade path do not read "
             "these rules.")
    L.append("")
    L.append(f"- Ruleset `{pub['ruleset_version']}`, effective {pub['effective']}")
    L.append(f"- `rules_sha` `{pub['rules_sha']}` (the API reply and the MCP reply carry the same value)")
    L.append("- Labels: **BOOK** printed in a Minervini book (page and phrase pinned by a test) · **VIDEO** said in a "
             "Minervini video, read from auto-captions (wording and speaker to be confirmed by ear) · **HOUSE** a "
             "number the app already uses (pinned to its live source by a test) · **UNMEASURED** printed in no "
             "source; never tuned on today's names, tested only on unseen years.")
    L.append("- The 35-day average is our experimental metric, not a Minervini rule. A reclaim by itself is not a "
             "setup.")
    L.append("")
    L.append("Screen order: " + " → ".join(f"`{s}`" for s in pub["section_order"]) + ".")
    L.append("")
    L.append("Legal states: sections 1–3 `" + " | ".join(pub["legal_states"]["SST-PP"]) + "`; sections 4 and 5 `"
             + " | ".join(pub["legal_states"]["SST-BT"]) + "` only. `" + "` and `".join(pub["non_listed_states"])
             + "` are never listed.")
    L.append("")
    unm = [(r["id"], k) for r in pub["rules"] for k, p in r["params"].items() if p["label"] == "UNMEASURED"]
    L.append(f"UNMEASURED numbers: {len(unm)}.")
    L.append("")
    for r in pub["rules"]:
        L.append(f"## {r['title']} — `{r['id']}@{r['version']}`")
        L.append("")
        L.append(f"Section {r['section']} · status `{r['status']}` · dated {r['date']}"
                 + (f" · applies to {', '.join('`' + a + '`' for a in r['applies_to'])}" if r["applies_to"] else ""))
        L.append("")
        L.append(r["text"])
        L.append("")
        if r.get("entry"):
            L.append(f"- Entry: {r['entry']}")
        if r.get("invalidation"):
            L.append(f"- Invalidation: {r['invalidation']}")
        for n in r.get("notes") or []:
            L.append(f"- {n}")
        if r.get("entry") or r.get("invalidation") or r.get("notes"):
            L.append("")
        if r["params"]:
            L.append("| Parameter | Value | Unit | Label | Source | Note |")
            L.append("|---|---|---|---|---|---|")
            for k, p in r["params"].items():
                L.append(f"| `{k}` | {_cell(_value(p['value']))} | {_cell(p['unit'])} | {p['label']} | "
                         f"{_cell(_source(p['source']))} | {_cell(p.get('note') or '')} |")
            L.append("")
        if r["sources"]:
            L.append("Sources:")
            for s in r["sources"]:
                L.append(f"- {_source(s)} — {s.get('supports') or ''}")
            L.append("")
    return "\n".join(L).rstrip() + "\n"


def main(argv) -> int:
    text = render()
    if "--check" in argv:
        if not DOC.exists() or DOC.read_text() != text:
            print(f"stale: {DOC} — run scripts/sst_rules_doc.py")
            return 1
        print("fresh")
        return 0
    DOC.parent.mkdir(parents=True, exist_ok=True)
    DOC.write_text(text)
    print(f"wrote {DOC}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
