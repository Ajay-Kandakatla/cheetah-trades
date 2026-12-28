# 🔬 Research Watch List: the patch that would let Dot read it (2026-12-28)

**NOT APPLIED. It needs Ajay's explicit yes (HIS CALL #4 in `research_watch_list_2026_12_28.md`).** Today the MCP does not mention the
list, and a test holds that.

🔴 Outside Gajjala's playbook. Research only. Read-only: no write tool, no new tool, no new login, no new role. It does show Dot a new
private list: the names, the groups and the owner's reasons and review notes.

## What Dot would get

`list_board(board="research_watch", limit, cursor)`, from `backend/research_watch/brief.py`:

- one row per name, with its groups inside it, in the tab's order;
- the reason, the day added, the latest review, the "now" label with its days, the strict filter, and the dated price, ADR, market cap,
  sales check, target, split record and company facts, from the same function as the tab;
- pages under the MCP's 24,000-byte limit; a changed list or a newer scan answers `cursor_expired`: start again;
- **no news claims, no history, no archived pins** (a count says how many are archived);
- an empty list answers `no_data`, "nothing is pinned yet"; a store that cannot be read is a fault, never an empty list.

## What it waits for

1. This pull request on main and deployed.
2. HIS CALL #4 and #5 answered.
3. Something in the list (the import, or saving switched on). Without it the answer is `no_data`.

The open branch that adds the two Antonacci boards changes the same lines. Whichever lands second is merged by hand: keep both names.

## The patch

Made against this branch. Save the block as a file and run `git apply --check <file>`, then `git apply <file>`, from the repo root.

```diff
--- a/backend/mcp_rs/lists.py
+++ b/backend/mcp_rs/lists.py
@@ -40,3 +40,3 @@
 TOOL = "list_board"
-BOARDS = ("stockfessor", "dual_momentum", "explosive_growth")
+BOARDS = ("stockfessor", "dual_momentum", "explosive_growth", "research_watch")
 DEFAULT_LIMIT = 20                                           # spec §2.6 signature `limit=20`
@@ -529,4 +529,9 @@
 
+def _read_research_watch(rdb, now: datetime, limit: int, body: Optional[dict]) -> dict:
+    from research_watch import brief                             # it imports this module, so never at the top
+    return brief.read_board(rdb, now, limit, body)
+
+
 _READERS = {"stockfessor": _read_stockfessor, "dual_momentum": _read_dual_momentum,
-            "explosive_growth": _read_growth}
+            "explosive_growth": _read_growth, "research_watch": _read_research_watch}
 
--- a/backend/mcp_rs/server.py
+++ b/backend/mcp_rs/server.py
@@ -69,3 +69,3 @@
                              "means none in the stored window, not none ever. Read-only."),
-    "list_board": ("One stored list: stockfessor, dual_momentum or explosive_growth, with its build time, coverage "
+    "list_board": ("One stored list: stockfessor, dual_momentum, explosive_growth or research_watch, with its build time, coverage "
                    "and what was measured. no_data means the list has nothing stored (it never ran or was not "
--- a/backend/mcp_rs/tools.py
+++ b/backend/mcp_rs/tools.py
@@ -74,3 +74,3 @@
 TICKER_CURSOR_SECTIONS = ("daily_bars", "weekly_bars")
-LIST_BOARDS = ("stockfessor", "dual_momentum", "explosive_growth")
+LIST_BOARDS = ("stockfessor", "dual_momentum", "explosive_growth", "research_watch")
 SIDES = ("long", "short")
@@ -1387,3 +1387,3 @@
 def list_board(board=_MISSING, limit=_MISSING, cursor="", **extra) -> dict:
-    """A stored list (stockfessor | dual_momentum | explosive_growth), paged; see mcp_rs.lists."""
+    """A stored list (stockfessor | dual_momentum | explosive_growth | research_watch), paged; see mcp_rs.lists."""
     rt, t0, tool = _RT, time.monotonic(), "list_board"
```

## What changes with it

| file | change |
|---|---|
| `backend/tests/test_research_watch_guard_2026_12_28.py` | `test_NEG_the_mcp_does_not_mention_it_yet` and `test_NEG_nothing_but_main_uses_the_package` are red on purpose: allow `mcp_rs/lists.py`, `tools.py` and `server.py`, by name |
| `backend/tests/test_mcp_ctx_lists_2026_12_24.py` | `test_reader_contract_keys_on_every_board` goes through every board: give it a store for this one |
| `backend/tests/test_mcp_rs_stdio_2026_12_24.py` | the board names of `list_board` in the tool schema. It needs the MCP library, so it is skipped outside the image |
| `docs/mcp_read_only.md` §8.1 | the board names of `list_board` |
| a new test | the board read through `list_board` itself, page by page |

Tried in a scratch copy on 2026-12-28: the patch applies, `lists.read` pages through the made-up list, and of the seven test files
read there only the three tests named in the first two rows turned red (the fourth file was skipped).

## Steps, each on his word

1. Apply, update the tests above, run the full suite.
2. Deploy, then rebuild the `mcp` image and recreate `mcp-http` with its own env file (`docs/mcp_remote_http.md`).
3. Refresh Dot's connector, so that it sees the new board name.
4. Check: `list_board(board="research_watch")` gives the same names and labels as the tab.

To take it back: revert the patch and do step 2 again.
