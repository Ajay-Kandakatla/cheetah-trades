"""🔌 The REMOTE mode of the read-only MCP `pounce-ro`: Streamable HTTP behind Cloudflare Access (BUILD SPEC mcp-http
2026-12-24 §2, package WP-3). Run: `python -m mcp_rs.http` (compose service `mcp-http`, image `cheetah-mcp:latest`).

One engine (§2.1): `server.prepare_runtime()` (the set-up half of the stdio `main`, moved, not copied), then
`server.build_server()` and the SDK's `streamable_http_app(...)`. No tool, envelope, accessor or guard code lives here,
and nothing here imports a builder. stdio and HTTP serve byte-identical envelopes.

The request path (§2): uvicorn (1 worker, ws="none") → `http_guard.Guard` (path, health, buckets, the Access JWT
verified at the origin by `access_jwt.Verifier`, method, Origin, Content-Type, body cap, strict JSON, the JSON-RPC and
tool allow-lists, in-flight cap, one audit line) → the SDK app (stateless, JSON responses, Host / Origin allow-list).

Logging (§2.7, C10): ONE stderr handler; any record carrying `exc_info` / `stack_info` is rewritten to
`<message> exc=<ExceptionClassName>` — never a traceback, an exception message or a pydantic `input_value=`.
Start-up logs counts only, never a config value.

The SDK, uvicorn and the JWT stack are imported lazily (Python ≥ 3.11 image only); `configure_logging` and the AST
checks of the tests run in the repo's 3.9 venv.
"""
from __future__ import annotations

import logging
import os
import sys
from typing import Any, Callable, Mapping, Optional, Sequence, Tuple

log = logging.getLogger("mcp_rs.http")

DEFAULT_PORT = 8765                     # spec §2.4 (compose publishes 127.0.0.1:8765:8765)
LOCAL_HOSTS = ("127.0.0.1:*", "localhost:*")   # spec §2.8 — the SDK Host allow-list beside MCP_HTTP_PUBLIC_HOST
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
# spec §7 WP-3 `uvicorn.run(...)` (C2: ws="none" so uvicorn never accepts an upgrade; lifespan="on" for the SDK's
# session manager; one worker because tools._LOCK is per process). host / port are added by `main`.
UVICORN_KW = {"proxy_headers": False, "server_header": False, "access_log": False, "limit_concurrency": 16,
              "timeout_keep_alive": 5, "workers": 1, "log_config": None, "ws": "none", "lifespan": "on"}


class _ExcStripFilter(logging.Filter):
    """§2.7: a record with `exc_info`, `exc_text` or `stack_info` keeps its message plus the exception CLASS name
    only. The traceback, the exception text and the stack are cleared before any formatter sees them."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info or record.exc_text or record.stack_info:
            ei = record.exc_info
            cls = "-"
            if isinstance(ei, tuple) and ei and ei[0] is not None:
                cls = getattr(ei[0], "__name__", "-")
            elif isinstance(ei, BaseException):
                cls = type(ei).__name__
            try:
                msg = record.getMessage()
            except Exception:                                       # noqa: BLE001 — a bad %-format keeps the template
                msg = str(record.msg)
            record.msg = "%s exc=%s" % (msg, cls)
            record.args = None
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return True


def configure_logging(stream=None) -> None:
    """ONE handler on the root logger (stderr, or `stream` for the tests) with the exc-strip filter; every other
    root handler is removed. `uvicorn.error` → WARNING; uvicorn's access logger is disabled."""
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    handler.addFilter(_ExcStripFilter())
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").disabled = True


def _transport_security(public_host: str, allowed_origins: Sequence[str]):
    """§2.8: DNS-rebinding protection ON; Host = the validated public host (only when non-empty) + local only."""
    from mcp.server.transport_security import TransportSecuritySettings
    hosts = ([public_host] if public_host else []) + list(LOCAL_HOSTS)
    return TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=hosts,
                                     allowed_origins=list(allowed_origins))


def build_app(*, verify: Callable, guard_cfg: Any, configured: bool, certs_state: Optional[Callable[[], str]] = None,
              tools_impl: Any = None, public_host: str = "", allowed_origins: Sequence[str] = ()):
    """The ASGI app: `Guard(SDK streamable_http_app(build_server(tools_impl)))`. `public_host` / `allowed_origins`
    must already be validated (`access_jwt.load_public_host` / `load_allowed_origins`); the same origins feed the
    guard's own check through `guard_cfg`. `tools_impl` = the test seam (None → the real `mcp_rs.tools`)."""
    from . import server as S
    from .http_guard import Guard
    srv = S.build_server(tools_impl=tools_impl)
    inner = srv.streamable_http_app(streamable_http_path=guard_cfg.mcp_path, stateless_http=True, json_response=True,
                                    max_request_body_size=guard_cfg.max_body,
                                    transport_security=_transport_security(public_host, allowed_origins))
    kw = {"configured": bool(configured)}
    if certs_state is not None:
        kw["certs_state"] = certs_state
    return Guard(inner, verify, guard_cfg, **kw)


def app_from_env(env: Mapping[str, str], *, fetch: Optional[Callable[[str], bytes]] = None,
                 tools_impl: Any = None) -> Tuple[Any, dict]:
    """The wiring of `main` minus `prepare_runtime` and uvicorn: config → CertCache (pre-warmed once) → Verifier →
    GuardConfig → `build_app`. `fetch` = the cert-fetch seam of the tests (None → access_jwt's default fetcher).
    Returns (app, start-up counts). `configured` = a valid Access config AND a valid public host (§2.3, C16)."""
    from . import access_jwt as AJ
    from . import tools as T
    from .http_guard import GuardConfig
    cfg = AJ.load_config(env)
    public_host = AJ.load_public_host(env)
    origins = tuple(AJ.load_allowed_origins(env))
    certs = None
    if cfg is not None:
        certs = AJ.CertCache(cfg, fetch=fetch) if fetch is not None else AJ.CertCache(cfg)
    verify = AJ.Verifier(cfg, certs)
    prewarm = "not_configured"
    if certs is not None:
        prewarm = certs.prewarm() or "ok"
    configured = cfg is not None and public_host != ""

    def certs_state() -> str:
        return "ok" if certs is not None and certs.has_keys() else "empty"

    guard_cfg = GuardConfig.from_env(env, tool_names=frozenset(T.TOOL_ARGS), allowed_origins=origins)
    app = build_app(verify=verify, guard_cfg=guard_cfg, configured=configured, certs_state=certs_state,
                    tools_impl=tools_impl, public_host=public_host, allowed_origins=origins)
    info = {"configured": configured,
            "emails_n": len(cfg.allowed_emails) if cfg is not None else 0,
            "svc_ids_n": len(cfg.allowed_svc_ids) if cfg is not None else 0,
            "origins_n": len(origins), "certs_prewarm": prewarm}
    return app, info


def port_from_env(env: Mapping[str, str]) -> int:
    return int((env.get("MCP_HTTP_PORT") or "").strip() or DEFAULT_PORT)


def main(argv: Optional[list] = None) -> None:
    configure_logging()
    from . import server as S
    S.prepare_runtime()
    import uvicorn
    env = os.environ
    app, info = app_from_env(env)
    log.info("mcp_http start configured=%s emails_n=%d svc_ids_n=%d origins_n=%d certs_prewarm=%s",
             info["configured"], info["emails_n"], info["svc_ids_n"], info["origins_n"], info["certs_prewarm"])
    uvicorn.run(app, host="0.0.0.0", port=port_from_env(env), **UVICORN_KW)


if __name__ == "__main__":
    main()
