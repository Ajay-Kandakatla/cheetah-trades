"""🔌 The Streamable-HTTP harness of test_mcp_http_e2e_2026_12_24.py (BUILD SPEC mcp-http 2026-12-24 §7 WP-3).

Needs the image stack (Python ≥ 3.11: `mcp`, `uvicorn`, PyJWT, cryptography) — imported by the e2e test only after
its own availability check. Pieces:
- a test RSA key served as a JWKS through a FAKE cert fetch (no network; `--network none` in the runner);
- `mint(...)`: an RS256 Access-style JWT (user or service-token claims) signed with that key;
- `CountingTools`: the stdio harness's canned `FakeTools` (imported, not copied) plus a call counter and an
  optional raise (the log-sentinel case); `BlockingTools`: the same, held at a gate (the queue checks);
- `ServerThread`: the REAL `mcp_rs.http` app on uvicorn, 127.0.0.1:<ephemeral>, with `http.UVICORN_KW` (the very
  arguments `http.main` passes);
- `raw(...)`: one HTTP request over `http.client` with full header control (Host, repeated headers, chunked body).
Every sentinel value lives here so the test can assert none of them reaches a log line.
"""
import http.client
import json
import socket
import threading
import time
from typing import Iterable, Optional, Sequence, Tuple

import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from mcp_rs import http as H
from tests.mcp_rs_stdio_harness import FakeTools

TEAM = "e2eteam.cloudflareaccess.com"
ISS = "https://" + TEAM
AUD = "ab" * 32                                  # 64 hex, the §3.1 AUD shape
OTHER_AUD = "cd" * 32
EMAIL = "canary@example.com"                     # sentinel: allowed, so it rides inside every valid user JWT
SVC_ID = "ZZsvcclient0001.access"                # sentinel: an allowed service-token Client ID
PUBLIC_HOST = "mcp.e2e.example"
ORIGIN_OK = "https://ok.e2e.example"
KID = "k1"
SENTINELS = (EMAIL, "eyJcanary", "ZZTOP", SVC_ID)

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwk_of(private_key, kid: str) -> dict:
    jwk = RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    jwk.update({"kid": kid, "alg": "RS256", "use": "sig"})
    return jwk


class FakeFetch:
    """The cert fetch seam: JWKS bytes for KEY under KID; counts calls and records the URL (no network)."""

    def __init__(self) -> None:
        self.urls = []

    def __call__(self, url: str) -> bytes:
        self.urls.append(url)
        return json.dumps({"keys": [jwk_of(KEY, KID)]}).encode()


def env(**over) -> dict:
    e = {"CF_ACCESS_TEAM_DOMAIN": TEAM, "CF_ACCESS_AUD": AUD, "MCP_HTTP_PUBLIC_HOST": PUBLIC_HOST,
         "MCP_HTTP_ALLOWED_ORIGINS": ORIGIN_OK, "MCP_HTTP_ALLOWED_EMAILS": EMAIL, "MCP_HTTP_ALLOWED_SVC_IDS": SVC_ID}
    e.update(over)
    return {k: v for k, v in e.items() if v is not None}


HIGH_LIMITS = {"MCP_HTTP_PRE_AUTH_CAP": "100000", "MCP_HTTP_BUCKET_CAP": "100000", "MCP_HTTP_GLOBAL_CAP": "100000"}


def claims(**over) -> dict:
    now = int(time.time())
    c = {"aud": [AUD], "email": EMAIL, "exp": now + 600, "iat": now - 5, "nbf": now - 5, "iss": ISS, "type": "app",
         "sub": "user-sub-e2e", "identity_nonce": "n", "country": "US"}
    c.update(over)
    return {k: v for k, v in c.items() if v is not None}


def svc_claims(**over) -> dict:
    now = int(time.time())
    c = {"type": "app", "aud": [AUD], "exp": now + 600, "iss": ISS, "common_name": SVC_ID, "iat": now - 5, "sub": ""}
    c.update(over)
    return c


def mint(c: Optional[dict] = None, *, key=None, kid: str = KID) -> str:
    return jwt.encode(c if c is not None else claims(), key if key is not None else KEY, algorithm="RS256",
                      headers={"kid": kid})


class CountingTools(FakeTools):
    """FakeTools + a call counter; `boom = True` makes the next call raise a sentinel-laden RuntimeError."""

    def __init__(self) -> None:
        self.calls = 0
        self.boom = False
        self._lock = threading.Lock()

    def _answer(self, name, kw):
        with self._lock:
            self.calls += 1
            boom, self.boom = self.boom, False
        if boom:
            raise RuntimeError("ZZTOP canary@example.com")
        return super()._answer(name, kw)


class BlockingTools(CountingTools):
    """CountingTools whose calls block (in the SDK's worker thread) until `gate` is set; `entered` counts the calls
    that reached a tool. For the queue checks of spec mcp-ctx §3.2 on the real uvicorn."""

    def __init__(self) -> None:
        super().__init__()
        self.gate = threading.Event()
        self.entered = 0

    def _answer(self, name, kw):
        with self._lock:
            self.entered += 1
        self.gate.wait(30)
        return super()._answer(name, kw)


class ServerThread:
    """uvicorn serving `app` on 127.0.0.1:<ephemeral> in a daemon thread, with http.UVICORN_KW."""

    def __init__(self, app) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, **H.UVICORN_KW))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.sock]}, daemon=True)

    def __enter__(self) -> "ServerThread":
        self.thread.start()
        deadline = time.time() + 15
        while not self.server.started:
            if time.time() > deadline or not self.thread.is_alive():
                raise RuntimeError("uvicorn did not start")
            time.sleep(0.02)
        return self

    def __exit__(self, *exc) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=10)
        try:
            self.sock.close()
        except OSError:
            pass

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


class Resp:
    def __init__(self, status: int, headers: Sequence[Tuple[str, str]], body: bytes) -> None:
        self.status, self.headers, self.body = status, list(headers), body

    def header(self, name: str) -> Optional[str]:
        for k, v in self.headers:
            if k.lower() == name.lower():
                return v
        return None

    def json(self):
        return json.loads(self.body)


def raw(port: int, method: str, path: str, *, body: Optional[bytes] = None,
        headers: Iterable[Tuple[str, str]] = (), host: str = PUBLIC_HOST, content_length: bool = True,
        timeout: float = 30) -> Resp:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        if host is not None:
            conn.putheader("Host", host)
        for k, v in headers:
            conn.putheader(k, v)
        if body is not None and content_length:
            conn.putheader("Content-Length", str(len(body)))
        conn.endheaders()
        if body is not None:
            try:
                conn.send(body)
            except (BrokenPipeError, ConnectionResetError):
                pass
        r = conn.getresponse()
        return Resp(r.status, r.getheaders(), r.read())
    finally:
        conn.close()


def mcp_headers(token: Optional[str] = None, *, extra: Iterable[Tuple[str, str]] = (),
                content_type: Optional[str] = "application/json") -> list:
    from mcp_types.version import LATEST_HANDSHAKE_VERSION
    h = [("Accept", "application/json, text/event-stream"), ("MCP-Protocol-Version", LATEST_HANDSHAKE_VERSION)]
    if content_type is not None:
        h.append(("Content-Type", content_type))
    if token is not None:
        h.append(("Cf-Access-Jwt-Assertion", token))
    h.extend(extra)
    return h


def rpc(method: str, params: Optional[dict] = None, rid: int = 1) -> bytes:
    msg = {"jsonrpc": "2.0", "id": rid, "method": method}
    if params is not None:
        msg["params"] = params
    return json.dumps(msg).encode()


def initialize_params() -> dict:
    from mcp_types.version import LATEST_HANDSHAKE_VERSION
    return {"protocolVersion": LATEST_HANDSHAKE_VERSION, "capabilities": {},
            "clientInfo": {"name": "e2e", "version": "0"}}
