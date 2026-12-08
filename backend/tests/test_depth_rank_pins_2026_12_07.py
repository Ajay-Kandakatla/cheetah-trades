"""🧱 Order Flow tab — the cross-file pins (spec orderflow_tab rev 2, section 4 WP-D, 2026-12-07).

Ajay 2026-12-07, verbatim: "Research the best way others are using order flow and create a new tab for order flow for
strategy to pick stock give me the top list of 5 based on most monstrous order book.."
🔴 OUTSIDE Gajjala's playbook ("I don't use level2 at all"). UNMEASURED. Owner-only research display: nothing here
alerts, gates, pushes or sizes a trade.

What is pinned, and why:
- `RANK_LEASE_TTL_S == live_hub.INTEREST_TTL_SEC` (the card-interest lease, 2 x CARD_LIVE_SEC).
- `TAB_META.order_flow.label == depth_rank.RANK_TAB_LABEL` (the tab name is typed once per side, pinned equal).
- His calls 2026-12-07: Q3 = (a) the default order is `wall_untouched`; Q5 dwell 30 s (MINE, P0-b settle probe pending
  RTH); Q6 = (a) the tab never takes one of his book slots, so `RANK_IDLE_READ_S` does not exist; Q9 NOT answered, so
  nothing per-sample is stored (no rank file on disk, no write in the rank or service code).
- `docs/orderflow/depth_rank.md` quotes every served rank word byte for byte; `depth_book.md` carries the amended
  section-21 line and the Q0 licence answer.
Every check is a pure function over source texts, and each one is also run on a planted bad snippet that must FAIL.
NEGATIVE cases are marked "N:". Banned words are built by concatenation, so this file never carries them itself.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Dict, List, Optional

import pytest

from orderflow import depth as D
from orderflow import depth_rank as R

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FE_SRC = REPO / "frontend" / "src"
DOCS = REPO / "docs" / "orderflow"

CHART_MAPS_TS = FE_SRC / "lib" / "chartMaps.ts"
RANK_PY = BACKEND / "orderflow" / "depth_rank.py"
SERVICE_PY = BACKEND / "orderflow" / "depth_service.py"
RANK_DOC = DOCS / "depth_rank.md"
BOOK_DOC = DOCS / "depth_book.md"

# Q9 not answered: WP-E (the per-sample file and its nightly outcome script) is NOT built.
WP_E_FILES = (BACKEND / "orderflow" / "depth_rank_" "ledger.py", BACKEND / "scripts" / "depth_rank_outcomes.py")

# Every served word of the rank module (spec 3.1, exact).
RANK_WORD_NAMES = ("RANK_UNMEASURED", "RANK_GG_NOTE", "RANK_DEPTH_NOTE", "RANK_BAIT_NOTE", "RANK_VENUE_NOTE",
                   "RANK_PRICE_NOTE", "RANK_NULLS_NOTE", "RANK_IDLE", "RANK_NO_SLOT")

Q0_QUOTE = "I am displaying the data eventually so it doesn't matter"
SEC21_RANK_LINE = "forbidden except the \U0001F9F1 tab's rank (his call 12-07)"

BANNED_WORD = "bou" + "nce"
FE_RANK_FILES = ("lib/depthRank.ts", "hooks/useDepthRank.ts", "components/OrderFlowTab.tsx", "styles/orderFlow.css")


# ── helpers (pure) ──────────────────────────────────────────────────────────────────────────────────────────────
def _read(p: Path) -> str:
    assert p.is_file(), f"pin target missing: {p}"
    return p.read_text(encoding="utf-8")


def ts_unescape(s: str) -> str:
    """A TS single/double-quoted string body → its value (`\\u{1F9F1}`, `\\uXXXX` incl. surrogate pairs, `\\'`)."""
    s = re.sub(r"\\u\{([0-9A-Fa-f]+)\}", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\u([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\(['\"\\])", r"\1", s)
    return s.encode("utf-16", "surrogatepass").decode("utf-16")


def tab_label(ts_src: str, key: str) -> Optional[str]:
    """`TAB_META.<key>.label` read out of chartMaps.ts, or None when TAB_META or the entry is absent."""
    start = ts_src.find("export const TAB_META")
    if start < 0:
        return None
    m = re.compile(r"(?m)^\s*" + re.escape(key) + r"\s*:\s*\{").search(ts_src, start)
    if not m:
        return None
    body = ts_src[m.end():]
    close = body.find("\n  },")
    body = body if close < 0 else body[:close]
    lm = re.search(r"""\blabel\s*:\s*(['"])((?:\\.|(?!\1).)*)\1""", body)
    return ts_unescape(lm.group(2)) if lm else None


def module_int(src: str, name: str) -> Optional[ast.AST]:
    """The value node of a module-level `NAME = ...` assignment, or None."""
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node.value
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == name:
            return node.value
    return None


_WRITE_MODES = ("w", "a", "x", "+")
_STORE_MODULES = frozenset({"pickle", "shelve", "sqlite3", "pymongo", "dbm", "csv", "tempfile", "shutil"})
_WRITE_ATTRS = frozenset({"write_text", "write_bytes", "dump", "dumps_to_file", "touch", "mkdir", "makedirs",
                          "insert_one", "insert_many", "update_one", "replace_one"})


def disk_writes(src: str) -> List[str]:
    """Q9 (not answered): every way `src` could put a number on disk — `open(..., 'w'/'a'/'x'/'+')`, a store module
    import, `write_text` / `json.dump` / a Mongo insert. A read-only `open(__file__, 'rb')` is fine."""
    bad: List[str] = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Import):
            bad += [f"import {a.name}" for a in node.names if a.name.split(".")[0] in _STORE_MODULES]
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in _STORE_MODULES:
            bad.append(f"from {node.module}")
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if name == "open":
                mode: Optional[ast.AST] = node.args[1] if len(node.args) > 1 else None
                for k in node.keywords:
                    if k.arg == "mode":
                        mode = k.value
                if mode is not None and not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
                    bad.append("open with a computed mode")
                elif mode is not None and any(c in mode.value for c in _WRITE_MODES):
                    bad.append(f"open mode {mode.value!r}")
            elif name in _WRITE_ATTRS:
                bad.append(name)
    return bad


def doc_missing(doc: str, words: Dict[str, str]) -> List[str]:
    """Names whose exact served text is not in `doc`."""
    return sorted(n for n, w in words.items() if not isinstance(w, str) or not w or w not in doc)


# ── the lease ───────────────────────────────────────────────────────────────────────────────────────────────────
LIVE_HUB_PY = BACKEND / "live_hub.py"
LIVE_CARD_PY = BACKEND / "chart_maps" / "live_card.py"


def const_eval(node: Optional[ast.AST], attrs: Dict[str, str]) -> Optional[int]:
    """An int constant expression (`60`, `2 * live_card.CARD_LIVE_SEC`) evaluated from source texts, or None.

    `attrs` maps a module alias (`live_card`) to that module's source; `alias.NAME` is read with `module_int`.
    Read from source, never imported: importing live_hub pulls accumulation.py, whose import-time asyncio.Lock()
    fails on Python 3.9 once an earlier test has closed its event loop (critic defect #5, 2026-12-07).
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in attrs:
        return const_eval(module_int(attrs[node.value.id], node.attr), attrs)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Add)):
        a, b = const_eval(node.left, attrs), const_eval(node.right, attrs)
        if a is None or b is None:
            return None
        return a * b if isinstance(node.op, ast.Mult) else a + b
    return None


def live_hub_interest_ttl(hub_src: str, card_src: str) -> Optional[int]:
    return const_eval(module_int(hub_src, "INTEREST_TTL_SEC"), {"live_card": card_src})


def test_lease_ttl_equals_the_card_interest_lease():
    """The tab's lease (the sampler stops when it lapses) is the card-interest lease, not a new number."""
    ttl = live_hub_interest_ttl(_read(LIVE_HUB_PY), _read(LIVE_CARD_PY))
    assert ttl is not None, "live_hub.INTEREST_TTL_SEC not readable from source"
    assert R.RANK_LEASE_TTL_S == ttl
    node = module_int(_read(RANK_PY), "RANK_LEASE_TTL_S")
    assert node is not None, "no vacuous pass: the constant is assigned at module level"
    assert const_eval(node, {}) == R.RANK_LEASE_TTL_S


@pytest.mark.parametrize("hub, card", [
    ("INTEREST_TTL_SEC = 3 * live_card.CARD_LIVE_SEC\n", "CARD_LIVE_SEC = 30\n"),
    ("INTEREST_TTL_SEC = 2 * live_card.CARD_LIVE_SEC\n", "CARD_LIVE_SEC = 45\n"),
    ("INTEREST_TTL_SEC = 90\n", "CARD_LIVE_SEC = 30\n"),
])
def test_negative_lease_pin_bites_on_a_drifted_card_lease(hub, card):
    """N: a drifted live_hub / live_card lease no longer equals the tab's lease."""
    assert live_hub_interest_ttl(hub, card) != R.RANK_LEASE_TTL_S


@pytest.mark.parametrize("hub, card", [
    ("OTHER = 60\n", "CARD_LIVE_SEC = 30\n"),
    ("INTEREST_TTL_SEC = 2 * live_card.CARD_LIVE_SEC\n", "OTHER = 30\n"),
    ("INTEREST_TTL_SEC = 2 * other.CARD_LIVE_SEC\n", "CARD_LIVE_SEC = 30\n"),
    ("INTEREST_TTL_SEC = int(os.environ['X'])\n", "CARD_LIVE_SEC = 30\n"),
])
def test_negative_lease_reader_returns_none_not_a_guess(hub, card):
    """N: a missing or non-constant lease reads as None (the pin then fails), never as a made-up number."""
    assert live_hub_interest_ttl(hub, card) is None


# ── the tab name ────────────────────────────────────────────────────────────────────────────────────────────────
def test_tab_label_equals_rank_tab_label():
    got = tab_label(_read(CHART_MAPS_TS), "order_flow")
    assert got is not None, "TAB_META.order_flow.label not found"
    assert got == R.RANK_TAB_LABEL == "\U0001F9F1 Order Flow"


def test_tab_label_reader_reads_the_real_neighbours():
    """No vacuous pass: the reader decodes the existing 🎬 Replays label the same way."""
    assert tab_label(_read(CHART_MAPS_TS), "replays") == "\U0001F3AC Replays"


@pytest.mark.parametrize("ts", [
    "export const TAB_META = {\n  order_flow: {\n    label: '\\u{1F9F1} Order Flows',\n  },\n};\n",
    "export const TAB_META = {\n  order_flow: {\n    label: 'Order Flow',\n  },\n};\n",
    "export const TAB_META = {\n  order_flow: {\n    label: '\\u{1F4D6} Order Flow',\n  },\n};\n",
])
def test_negative_tab_label_pin_bites_on_a_drifted_label(ts):
    assert tab_label(ts, "order_flow") != R.RANK_TAB_LABEL


@pytest.mark.parametrize("ts", [
    "export const CM_TABS = ['replays', 'order_flow'];\n",
    "export const TAB_META = {\n  replays: {\n    label: '\\u{1F3AC} Replays',\n  },\n};\n",
    "const order_flow = { label: '\\u{1F9F1} Order Flow' };\nexport const TAB_META = {};\n",
])
def test_negative_tab_label_reader_finds_nothing_outside_tab_meta(ts):
    assert tab_label(ts, "order_flow") is None


def test_tab_label_reader_decodes_surrogate_pairs_and_quotes():
    ts = "export const TAB_META = {\n  order_flow: {\n    label: \"\\uD83E\\uDDF1 Order Flow\",\n  },\n};\n"
    assert tab_label(ts, "order_flow") == "\U0001F9F1 Order Flow"
    ts2 = "export const TAB_META = {\n  luk: {\n    label: '\\u{1F947} Luk\\'s',\n  },\n};\n"
    assert tab_label(ts2, "luk") == "\U0001F947 Luk's"


# ── his calls 2026-12-07 ────────────────────────────────────────────────────────────────────────────────────────
def test_his_q3_default_order_is_wall_untouched():
    """Q3 = (a): untouched $, with the % from mid always shown beside it (the FE tests pin the beside)."""
    assert R.RANK_BY == ("wall_untouched", "book_usd", "imbalance")
    assert R.RANK_BY_DEFAULT == "wall_untouched"
    assert R.RANK_BY_DEFAULT in R.RANK_BY


def test_his_top_5_and_the_q5_dwell_placeholder():
    """"top list of 5" is his number; the 30 s dwell is MINE (Q5), pending the P0-b settle probe in RTH."""
    assert R.RANK_TOP_N == 5
    assert R.RANK_DWELL_S == 30
    src = _read(RANK_PY)
    line = next((ln for ln in src.splitlines() if ln.startswith("RANK_DWELL_S")), "")
    assert "MINE" in line, "the dwell is marked as MINE, not his"


def test_his_q6a_the_tab_never_takes_a_book_slot_so_no_idle_read_constant():
    """Q6 = (a): only free slots; Q6(b) code is NOT built, so the idle-read constant exists nowhere."""
    assert not hasattr(R, "RANK_IDLE_READ_S")
    for p in (RANK_PY, SERVICE_PY):
        assert "RANK_IDLE_READ_S" not in _read(p), p.name


def test_q6b_if_ever_built_must_exceed_the_stream_interval():
    """The spec's conditional pin, kept ready: an idle read shorter than the ⤢ stream poll would take open books."""
    idle = getattr(R, "RANK_IDLE_READ_S", None)
    if idle is not None:                                   # Q6(b) — not built today (test above)
        assert idle > D.STREAM_MIN_INTERVAL_S
    assert D.STREAM_MIN_INTERVAL_S > 0


# ── Q9 not answered: nothing stored ─────────────────────────────────────────────────────────────────────────────
def test_q9_unanswered_no_rank_file_on_disk_and_no_write_in_rank_or_service():
    for p in WP_E_FILES:
        assert not p.exists(), f"WP-E is NOT built (Q9 unanswered): {p.name}"
    for p in (RANK_PY, SERVICE_PY):
        assert disk_writes(_read(p)) == [], p.name


@pytest.mark.parametrize("src", [
    "with open('/tmp/rank.jsonl', 'a') as fh:\n    fh.write('x')\n",
    "open(p, mode='w').write('x')\n",
    "open(p, 'r+')\n",
    "open(p, m)\n",
    "import json\njson.dump(rows, fh)\n",
    "from pathlib import Path\nPath('x').write_text('1')\n",
    "import sqlite3\n",
    "import pickle\n",
    "from pymongo import MongoClient\n",
    "db.depth_rank.insert_one({'x': 1})\n",
])
def test_negative_q9_disk_write_check_bites(src):
    assert disk_writes(src)


def test_q9_check_allows_a_read_of_its_own_source():
    assert disk_writes("with open(__file__, 'rb') as fh:\n    h = fh.read()\nopen(p, encoding='utf-8')\n") == []


# ── docs ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _served_words() -> Dict[str, str]:
    return {n: getattr(R, n, None) for n in RANK_WORD_NAMES}


def test_rank_doc_quotes_every_served_word_byte_for_byte():
    words = _served_words()
    assert all(isinstance(w, str) and w for w in words.values()), "no vacuous pass: every word is served"
    assert doc_missing(_read(RANK_DOC), words) == []


def test_negative_doc_word_check_bites_on_a_drifted_word():
    doc = _read(RANK_DOC)
    words = _served_words()
    drifted = dict(words, RANK_UNMEASURED=words["RANK_UNMEASURED"] + " Trade it.")
    assert doc_missing(doc, drifted) == ["RANK_UNMEASURED"]
    assert doc_missing(doc, dict(words, RANK_IDLE=None)) == ["RANK_IDLE"]


def test_docs_carry_his_calls_and_the_amended_rule():
    rank_doc = _read(RANK_DOC)
    book_doc = _read(BOOK_DOC)
    assert Q0_QUOTE in rank_doc and Q0_QUOTE in book_doc
    assert SEC21_RANK_LINE in book_doc
    assert "depth_rank.md" in book_doc
    for words in ("UNMEASURED", "\U0001F534", "wall_untouched", "pending RTH", "Q9"):
        assert words in rank_doc, words


def test_negative_the_old_unconditional_sort_ban_line_is_gone():
    """N: section 21 no longer says the sort is forbidden with no exception (his call Q1, 2026-12-07)."""
    old = "- Any alert, gate, push, sort or size on depth — forbidden by rule; guards"
    assert old not in _read(BOOK_DOC)


# ── wording ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_no_banned_word_on_any_rank_surface():
    """"Reversal", never the other word, on every surface he reads (backend words, the doc, the FE tab files)."""
    paths = [RANK_PY, RANK_DOC] + [FE_SRC / rel for rel in FE_RANK_FILES]
    for p in paths:
        assert BANNED_WORD not in _read(p).lower(), p.name
    for n, w in _served_words().items():
        assert BANNED_WORD not in (w or "").lower(), n


def test_this_file_names_no_banned_word():
    assert BANNED_WORD not in Path(__file__).read_text(encoding="utf-8").lower()
