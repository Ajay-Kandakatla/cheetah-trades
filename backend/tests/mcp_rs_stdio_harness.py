"""🔌 The stdio harness of test_mcp_rs_stdio_2026_12_24.py (BUILD SPEC mcp 2026-12-24 §4.8): the REAL
`mcp_rs.server.build_server(tools_impl=<fakes>)` run over stdio. Started by ABSOLUTE path with cwd="/" and a minimal
env, so it imports nothing from the launch folder. The fakes return canned envelopes built by `mcp_rs.envelope` (pure
stdlib) — no pymongo, no builder, no Mongo: the optional SDK venv has neither pandas nor pymongo.
"""
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from mcp_rs import envelope as E                    # noqa: E402
from mcp_rs import server as S                      # noqa: E402

ALLOWED = {"list_setups": ("board", "sub", "limit"), "get_setup": ("board", "sub", "symbol"), "source_status": ()}


class FakeTools:
    """The three tool functions, canned: an unknown key → bad_argument (the real tools' rule); else `ok` with the
    argument NAMES echoed (never their values)."""

    def _answer(self, name, kw):
        extra = sorted(set(kw) - set(ALLOWED[name]))
        if extra:
            return E.make(name, "bad_argument", error=E.err("unknown_key", "unknown key"))
        return E.make(name, "ok", source={"board": kw.get("board")}, data={"cards": [], "arg_names": sorted(kw)})

    def list_setups(self, **kw):
        return self._answer("list_setups", kw)

    def get_setup(self, **kw):
        return self._answer("get_setup", kw)

    def source_status(self, **kw):
        return self._answer("source_status", kw)


if __name__ == "__main__":
    import logging
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    S.build_server(tools_impl=FakeTools()).run(transport="stdio")
