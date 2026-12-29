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

2026-12-29 (Ajay "yes remove it"): `MCP_HTTP_AUTH` (http_guard.load_auth_mode) picks the auth mode. Absent / `access` =
the path above. `open` = no login: no Verifier, no CertCache, no cert fetch, the Access names are not read. With no
public host set it serves this machine only (Host = LOCAL_HOSTS) and health says so; a public host that is set but not
valid still serves 503 only. Anything else serves 503 only. `app_from_env` also sets the tools' profile (`tools.set_profile`):
the owner's own data and the app's own analysis shape a reply in access mode only. Open mode lists and serves only the
tools of `MCP_HTTP_OPEN_TOOLS` (default `tools.OPEN_TOOLS_DEFAULT`); an unknown name there serves 503 only.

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
              tools_impl: Any = None, public_host: str = "", allowed_origins: Sequence[str] = (),
              auth: str = "access", open_tools: Optional[Sequence[str]] = None, refusal: Optional[str] = None,
              host_state: Optional[str] = None):
    """The ASGI app: `Guard(SDK streamable_http_app(build_server(tools_impl)))`. `public_host` / `allowed_origins`
    must already be validated (`access_jwt.load_public_host` / `load_allowed_origins`); the same origins feed the
    guard's own check through `guard_cfg`. `tools_impl` = the test seam (None → the real `mcp_rs.tools`). `open_tools`
    = the only tools the SDK app registers (None → all of them); `auth` / `refusal` / `host_state` go to the guard."""
    from . import server as S
    from .http_guard import Guard
    srv = S.build_server(tools_impl=tools_impl, open_tools=open_tools)
    inner = srv.streamable_http_app(streamable_http_path=guard_cfg.mcp_path, stateless_http=True, json_response=True,
                                    max_request_body_size=guard_cfg.max_body,
                                    transport_security=_transport_security(public_host, allowed_origins))
    kw = {"configured": bool(configured)}
    if certs_state is not None:
        kw["certs_state"] = certs_state
    if auth != "access":
        kw.update(auth=auth, refusal=refusal, host_state=host_state)
    return Guard(inner, verify, guard_cfg, **kw)


def app_from_env(env: Mapping[str, str], *, fetch: Optional[Callable[[str], bytes]] = None,
                 tools_impl: Any = None) -> Tuple[Any, dict]:
    """The wiring of `main` minus `prepare_runtime` and uvicorn: config → CertCache (pre-warmed once) → Verifier →
    GuardConfig → `build_app`. `fetch` = the cert-fetch seam of the tests (None → access_jwt's default fetcher).
    Returns (app, start-up counts). `configured` = a valid Access config AND a valid public host (§2.3, C16)."""
    from . import access_jwt as AJ
    from . import tools as T
    from .http_guard import AUTH_ACCESS, GuardConfig, load_auth_mode
    auth = load_auth_mode(env)
    T.set_profile(T.PROFILE_OWNER if auth == AUTH_ACCESS else T.PROFILE_OPEN)
    if auth != AUTH_ACCESS:
        return _app_without_login(env, auth, tools_impl)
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


def _app_without_login(env: Mapping[str, str], auth: str, tools_impl: Any) -> Tuple[Any, dict]:
    """`app_from_env` of the modes `open` and `invalid`: nothing of Cloudflare Access is read, built or fetched.
    `configured` = open AND every open tool known AND the public host is valid or not set at all (then the Host check
    passes LOCAL_HOSTS only). A host that is set but not valid is a typo: 503, never a silent local-only start."""
    from . import access_jwt as AJ
    from . import tools as T
    from .http_guard import (AUTH_OPEN, BAD_AUTH_MODE, BAD_OPEN_TOOLS, HOST_INVALID, HOST_NOT_SET, HOST_SET, GuardConfig,
                             load_open_tools)
    public_host = AJ.load_public_host(env)
    origins = tuple(AJ.load_allowed_origins(env))
    named = load_open_tools(env, known=T.TOOL_ARGS, default=T.OPEN_TOOLS_DEFAULT)
    refusal = BAD_AUTH_MODE if auth != AUTH_OPEN else BAD_OPEN_TOOLS if named is None else None
    raw_host = env.get("MCP_HTTP_PUBLIC_HOST")
    blank = raw_host is None or (isinstance(raw_host, str) and not raw_host.strip())
    host_state = HOST_SET if public_host else HOST_NOT_SET if blank else HOST_INVALID
    configured = refusal is None and host_state != HOST_INVALID
    served = named if named is not None else T.OPEN_TOOLS_DEFAULT       # behind a refusal nothing is reached anyway
    guard_cfg = GuardConfig.from_env(env, tool_names=frozenset(served), allowed_origins=origins)
    app = build_app(verify=None, guard_cfg=guard_cfg, configured=configured, tools_impl=tools_impl,
                    public_host=public_host, allowed_origins=origins, auth=auth, open_tools=served, refusal=refusal,
                    host_state=host_state if auth == AUTH_OPEN else None)
    return app, {"configured": configured, "emails_n": 0, "svc_ids_n": 0, "origins_n": len(origins),
                 "certs_prewarm": "not_used", "auth": auth, "tools_n": 0 if refusal else len(served),
                 "refusal": refusal}


def log_start(info: Mapping[str, Any]) -> None:
    """The one start-up line (counts only); ` auth= tools_n= refusal=` are added only outside access mode."""
    fmt = "mcp_http start configured=%s emails_n=%d svc_ids_n=%d origins_n=%d certs_prewarm=%s"
    args = [info["configured"], info["emails_n"], info["svc_ids_n"], info["origins_n"], info["certs_prewarm"]]
    if "auth" in info:
        fmt += " auth=%s tools_n=%d refusal=%s"
        args += [info["auth"], info["tools_n"], info["refusal"] or "-"]
    log.info(fmt, *args)


def port_from_env(env: Mapping[str, str]) -> int:
    return int((env.get("MCP_HTTP_PORT") or "").strip() or DEFAULT_PORT)


def main(argv: Optional[list] = None) -> None:
    configure_logging()
    from . import server as S
    S.prepare_runtime()
    import uvicorn
    env = os.environ
    app, info = app_from_env(env)
    log_start(info)
    uvicorn.run(app, host="0.0.0.0", port=port_from_env(env), **UVICORN_KW)


if __name__ == "__main__":
    main()
