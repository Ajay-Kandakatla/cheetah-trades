"""🔌 Read-only MCP over stdio (BUILD SPEC mcp 2026-12-24 §4, package WP-MCP).

Ajay 2026-12-23: "Yes to all lets build it.. Try to reduce external subscriptions for this".

Three read-only tools (`list_setups`, `get_setup`, `source_status`) over the 🚩 Gajjala and 🥇 Luk boards as they are
stored in Mongo. No live quote (get_quote = the last stored trade with its age), no order, no scan, no write. Only `server.py` imports the `mcp` SDK; `db`, `envelope`
and `tools` import in the Python 3.9 venv without it (pymongo is imported lazily).
"""
