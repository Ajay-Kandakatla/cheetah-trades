"""🔌 The open stock-info MCP (2026-12-29, package OPEN) — Ajay: "yes remove it" (the login), "I just need the existing
stocks info to be exposed via MCP.. to other agents not the entire app", "write docs on how that needs to be used".

`MCP_HTTP_AUTH` = `access` (default, unchanged) | `open` (no login, stock info only) | anything else = 503. SDK-free
where it can be (the Guard harness of test_mcp_http_guard_2026_12_24, the REAL `http.app_from_env` wiring with
`build_app` stubbed); the last class runs the real server and needs the image stack. Addendum 5: open mode is its own
compose service `mcp-open` (127.0.0.1:8766); `mcp-http` keeps its login as a literal, whatever the shell says. Every symbol, price and address
here is invented (addresses: the documentation ranges, loopback and private ranges).
"""
from __future__ import annotations

import ast
import asyncio
import copy
import io
import json
import logging
import re
import shlex
import sys
import types
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from mcp_rs import access_jwt as AJ
from mcp_rs import envelope as E
from mcp_rs import http as H
from mcp_rs import http_guard as G
from mcp_rs import quote as Q
from mcp_rs import ticker_context as TC
from mcp_rs import tools as T
from tests import _mcp_rs_fakes as F
from tests import test_mcp_http_compose_2026_12_24 as HC
from tests import test_mcp_http_guard_2026_12_24 as HG

BACKEND = Path(__file__).resolve().parents[1]
DOC = BACKEND.parent / "docs" / "mcp_open_api.md"
REMOTE_DOC = BACKEND.parent / "docs" / "mcp_remote_http.md"
UTC = timezone.utc
HOST = "mcp.open.example"
ORIGIN = "https://ok.open.example"
OPEN_SET = ("get_ticker_context", "get_breakout_history", "get_quote")
OTHERS = tuple(n for n in T.TOOL_ARGS if n not in OPEN_SET)
TUNNEL_PEER = "172.18.0.1"
ADDR_A, ADDR_B, ADDR_C = "203.0.113.10", "203.0.113.20", "198.51.100.7"
V6_A, V6_A2, V6_B = "2001:db8:0:1::a", "2001:db8:0:1:ffff::b", "2001:db8:0:2::a"   # A and A2: one /64
JWTS = ("not-a-jwt", "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ4In0.c2lnbmF0dXJl")
SYM = "ZZQA"
NOW = datetime(2026, 12, 22, 20, 0, tzinfo=UTC)               # Tuesday 15:00 ET, a full market day
WRONG_MODES = ("Open", "OPEN", "Access", "none", "off", "1", "true", "", "   ", "open,access", "opem", "no")


@pytest.fixture(autouse=True)
def fresh_profile(monkeypatch):
    """Each test starts like a new process (owner profile, nothing built) and puts the suite's state back. An earlier
    test file can leave `sepa.prices` with its store switched off (`_mongo_disabled`): every bar would read as absent."""
    from sepa import prices
    monkeypatch.setattr(prices, "_mongo_disabled", False)
    monkeypatch.setattr(T, "_PROFILE", T.PROFILE_OWNER)
    monkeypatch.setattr(T, "_BUILT_UNDER", None)
    yield


# ── the guard harness ─────────────────────────────────────────────────────────────────────────────────────────────
def send(guard, body, *, peer=TUNNEL_PEER, told=ADDR_A, jwt=None, method="POST", path="/mcp", extra=()):
    hs = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    if told is not None:
        hs.append((b"cf-connecting-ip", told if isinstance(told, bytes) else told.encode()))
    if jwt is not None:
        hs.append((b"cf-access-jwt-assertion", jwt.encode()))
    hs.extend(extra)
    scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "headers": hs,
             "client": (peer, 5555) if peer is not None else None, "query_string": b""}
    recv, sent = HG.Recv(body), []

    async def out(m):
        sent.append(m)
    HG.run_bounded(guard(scope, recv, out))
    return HG.Resp(sent, recv)


def call(name, arguments=None):
    return HG.rpc("tools/call", {"name": name, "arguments": arguments or {}})


def no_verify(_headers):
    raise AssertionError("the verifier ran in open mode")


class Wired:
    """The REAL `http.app_from_env` with `build_app` replaced by the same Guard around a counting fake app (the SDK is
    not in the 3.9 venv; the e2e class below runs the real one)."""

    def __init__(self, monkeypatch, env, *, clock=None, logger=None):
        self.app, self.kw, self.fetches = HG.App(), None, []
        self.logs = HG.Logs()

        def build_app(**kw):
            self.kw = kw
            g = {"configured": kw["configured"], "clock": clock or HG.Clock(), "logger": logger or self.logs}
            if kw.get("certs_state") is not None:
                g["certs_state"] = kw["certs_state"]
            if kw.get("auth", "access") != "access":
                g.update(auth=kw["auth"], refusal=kw["refusal"], host_state=kw["host_state"])
            return G.Guard(self.app, kw["verify"], kw["guard_cfg"], **g)
        monkeypatch.setattr(H, "build_app", build_app)

        def fetch(url):
            self.fetches.append(url)
            raise OSError("no network in tests")
        self.guard, self.info = H.app_from_env(env, fetch=fetch, tools_impl=object())

    def health(self):
        r = send(self.guard, b"", method="GET", path="/healthz")
        assert r.status == 200
        return {k: v for k, v in r.json().items() if k != "queue"}


def open_env(**over):
    e = {"MCP_HTTP_AUTH": "open", "MCP_HTTP_PUBLIC_HOST": HOST, "MCP_HTTP_ALLOWED_ORIGINS": ORIGIN}
    e.update(over)
    return {k: v for k, v in e.items() if v is not None}


def access_env(**over):
    e = {"CF_ACCESS_TEAM_DOMAIN": "openteam.cloudflareaccess.com", "CF_ACCESS_AUD": "ab" * 32,
         "MCP_HTTP_PUBLIC_HOST": HOST, "MCP_HTTP_ALLOWED_ORIGINS": ORIGIN,
         "MCP_HTTP_ALLOWED_EMAILS": "slot-1@example.invalid", "MCP_HTTP_ALLOWED_SVC_IDS": "x.access"}
    e.update(over)
    return {k: v for k, v in e.items() if v is not None}


HIGH = {"MCP_HTTP_PRE_AUTH_CAP": "100000", "MCP_HTTP_BUCKET_CAP": "100000", "MCP_HTTP_GLOBAL_CAP": "100000"}


# ── 1. access mode is unchanged ───────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("mode", [None, "access", "  access\n"])
def test_access_mode_still_needs_the_login_and_says_nothing_new(monkeypatch, mode):
    w = Wired(monkeypatch, access_env(MCP_HTTP_AUTH=mode, MCP_HTTP_OPEN_TOOLS="no_such_tool"))   # ignored there
    r = send(w.guard, call("get_quote", {"symbol": SYM}))
    assert (r.status, r.json()) == (401, {"error": "jwt_missing"}) and w.app.calls == 0
    assert set(w.info) == {"configured", "emails_n", "svc_ids_n", "origins_n", "certs_prewarm"}
    assert "auth" not in w.kw and "open_tools" not in w.kw and "refusal" not in w.kw
    assert w.kw["guard_cfg"].tool_names == frozenset(T.TOOL_ARGS) and len(T.TOOL_ARGS) == 10
    assert w.health() == {"ok": True, "configured": True, "tools": 10, "certs": "empty"}
    assert len(w.fetches) == 1                                       # the start-up pre-warm, as before
    assert T.profile() == T.PROFILE_OWNER


def test_access_mode_start_up_line_is_the_same_text(caplog):
    info = {"configured": True, "emails_n": 1, "svc_ids_n": 2, "origins_n": 3, "certs_prewarm": "ok"}
    with caplog.at_level(logging.INFO, logger="mcp_rs.http"):
        H.log_start(info)
    assert caplog.messages == ["mcp_http start configured=True emails_n=1 svc_ids_n=2 origins_n=3 certs_prewarm=ok"]


def test_NEGATIVE_access_mode_refuses_an_unknown_identity_and_an_allowed_one_reaches_all_ten_tools(monkeypatch):
    cfg = AJ.load_config(access_env())
    now = 1_800_000_000

    def verify_as(email):
        claims = {"aud": [cfg.aud], "iss": cfg.issuer, "type": "app", "sub": "s", "email": email, "iat": now - 5,
                  "exp": now + 600}
        return lambda _h: AJ.judge_claims(claims, cfg, now)
    tools = frozenset(T.TOOL_ARGS)
    for email, status in (("slot-9@example.invalid", 403), ("slot-1@example.invalid", 200)):
        app = HG.App()
        g = G.Guard(app, verify_as(email), G.GuardConfig(tool_names=tools), configured=True, clock=HG.Clock(),
                    logger=HG.Logs())
        got = [send(g, call(n)) for n in sorted(tools)]
        assert {r.status for r in got} == {status}
        assert app.calls == (10 if status == 200 else 0)
        if status == 403:
            assert got[0].json() == {"error": "principal_not_allowed"}
        g.close()


def test_NEGATIVE_an_anon_principal_is_refused_in_access_mode_and_a_user_one_in_open_mode():
    for auth, p in (("access", HG.P("anon")),):
        g = G.Guard(HG.App(), HG.Verify(p), HG.cfg(), configured=True, logger=HG.Logs(), auth=auth)
        assert send(g, HG.rpc()).json() == {"error": "verify_error"}
        g.close()
    g = G.Guard(HG.App(), no_verify, HG.cfg(), configured=True, logger=HG.Logs(), auth="open")
    g._anon_principal = lambda *_a: HG.P("user")
    assert send(g, HG.rpc()).json() == {"error": "verify_error"}
    g.close()


# ── 2. open mode: no login ────────────────────────────────────────────────────────────────────────────────────────
def test_open_mode_reaches_an_allowed_tool_without_a_login_and_builds_no_verifier(monkeypatch):
    def never(*_a, **_k):
        raise AssertionError("an Access object was built in open mode")
    for name in ("Verifier", "CertCache", "load_config"):
        monkeypatch.setattr(AJ, name, never)
    w = Wired(monkeypatch, open_env())
    for name in OPEN_SET:
        assert send(w.guard, call(name, {"symbol": SYM})).status == 200
    assert w.app.calls == 3 and w.fetches == [] and w.kw["verify"] is None
    assert w.kw["open_tools"] == OPEN_SET and w.kw["guard_cfg"].tool_names == frozenset(OPEN_SET)
    assert w.info == {"configured": True, "emails_n": 0, "svc_ids_n": 0, "origins_n": 1, "certs_prewarm": "not_used",
                      "auth": "open", "tools_n": 3, "refusal": None}
    assert w.health() == {"ok": True, "configured": True, "tools": 3, "certs": "empty", "auth": "open",
                          "public_host": "set"}
    assert T.profile() == T.PROFILE_OPEN


def test_open_mode_start_up_line_says_open_and_the_tool_count(monkeypatch, caplog):
    w = Wired(monkeypatch, open_env())
    with caplog.at_level(logging.INFO, logger="mcp_rs.http"):
        H.log_start(w.info)
    assert caplog.messages[-1].endswith("certs_prewarm=not_used auth=open tools_n=3 refusal=-")
    assert HOST not in caplog.text and "ok.open.example" not in caplog.text


@pytest.mark.parametrize("jwt", JWTS)
def test_open_mode_ignores_a_jwt_header_junk_or_well_formed(monkeypatch, jwt):
    w = Wired(monkeypatch, open_env(**HIGH))
    assert send(w.guard, call("get_quote"), jwt=jwt).status == 200
    assert send(w.guard, call("get_quote"), jwt=jwt, extra=[(b"cf-access-jwt-assertion", b"twice")]).status == 200
    assert w.fetches == [] and not any(jwt in ln or "twice" in ln for ln in w.logs.lines)
    refs = {re.search(r"principal=(\S+)", ln).group(1) for ln in w.logs.lines}
    assert len(refs) == 1 and re.fullmatch(r"anon:[0-9a-f]{10}", refs.pop())    # the header does not name the caller


@pytest.mark.parametrize("mode", WRONG_MODES)
def test_NEGATIVE_every_other_mode_value_is_503_and_reaches_no_tool(monkeypatch, mode):
    w = Wired(monkeypatch, dict(access_env(**HIGH), MCP_HTTP_AUTH=mode))
    for path in ("/mcp", "/", "/admin"):
        for jwt in (None, JWTS[1]):
            r = send(w.guard, call("get_quote"), jwt=jwt, path=path)
            assert (r.status, r.json()) == (503, {"error": "bad_auth_mode"})
    assert w.app.calls == 0 and w.fetches == [] and w.info["configured"] is False
    h = w.health()
    assert h == {"ok": True, "configured": False, "tools": 0, "certs": "empty", "auth": "invalid",
                 "error": "bad_auth_mode"}
    if mode == "opem":                                               # a word no log line contains by itself
        assert mode not in "".join(w.logs.lines) and mode not in json.dumps([h, w.info])


def test_NEGATIVE_a_non_string_mode_is_invalid_and_the_guard_itself_fails_closed():
    assert G.load_auth_mode({"MCP_HTTP_AUTH": 1}) == "invalid" and G.load_auth_mode({"MCP_HTTP_AUTH": None}) == "invalid"
    assert G.load_auth_mode({}) == G.load_auth_mode(None) == "access"
    g = G.Guard(HG.App(), no_verify, HG.cfg(), configured=True, logger=HG.Logs(), auth="whatever")
    assert send(g, HG.rpc()).json() == {"error": "bad_auth_mode"}
    g.close()


@pytest.mark.parametrize("host", [None, "", "  "])
def test_open_mode_with_no_public_host_serves_and_health_says_so(monkeypatch, host):
    w = Wired(monkeypatch, open_env(MCP_HTTP_PUBLIC_HOST=host, MCP_HTTP_ALLOWED_ORIGINS=""))
    for name in OPEN_SET:
        assert send(w.guard, call(name, {"symbol": SYM})).status == 200
    assert send(w.guard, call("list_board")).status == 400 and w.app.calls == 3
    assert w.info["configured"] is True and w.kw["public_host"] == "" and w.fetches == []
    assert w.health() == {"ok": True, "configured": True, "tools": 3, "certs": "empty", "auth": "open",
                          "public_host": "not_set"}
    # NEGATIVE: with no origin listed, a browser page (it always sends one on a cross-site POST) is refused
    for origin in (b"http://127.0.0.1:8766", b"http://localhost:3000", b"null"):
        assert send(w.guard, call("get_quote"), extra=[(b"origin", origin)]).json() == {"error": "origin_refused"}


@pytest.mark.parametrize("host", ["*", HOST + ":443", "https://" + HOST, "127.0.0.1", "localhost", 5])
def test_NEGATIVE_a_public_host_that_is_set_but_not_valid_is_not_configured(monkeypatch, host):
    w = Wired(monkeypatch, open_env(MCP_HTTP_PUBLIC_HOST=host))
    r = send(w.guard, call("get_quote"))
    assert (r.status, r.json()) == (503, {"error": "not_configured"}) and w.app.calls == 0
    h = w.health()
    assert h["configured"] is False and h["public_host"] == "invalid" and str(host) not in json.dumps(h)


def test_NEGATIVE_access_mode_without_a_public_host_still_refuses_and_health_has_no_new_key(monkeypatch):
    w = Wired(monkeypatch, access_env(MCP_HTTP_PUBLIC_HOST=None))
    r = send(w.guard, call("get_quote"))
    assert (r.status, r.json()) == (503, {"error": "not_configured"}) and w.app.calls == 0
    assert w.health() == {"ok": True, "configured": False, "tools": 10, "certs": "empty"}


def test_the_host_check_gets_the_local_names_only_when_no_public_host_is_set(monkeypatch):
    """The real check is the SDK's (the e2e class); here: exactly what it is given."""
    class Settings:
        def __init__(self, **kw):
            self.kw = kw
    mod = types.ModuleType("mcp.server.transport_security")
    mod.TransportSecuritySettings = Settings
    for name in ("mcp", "mcp.server"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "mcp.server.transport_security", mod)
    assert H._transport_security("", ()).kw == {"enable_dns_rebinding_protection": True, "allowed_origins": [],
                                                "allowed_hosts": ["127.0.0.1:*", "localhost:*"]}
    assert H._transport_security(HOST, ()).kw["allowed_hosts"] == [HOST, "127.0.0.1:*", "localhost:*"]


def test_the_other_guards_stay_in_open_mode(monkeypatch):
    w = Wired(monkeypatch, open_env(**HIGH))
    g, ok = w.guard, HG.rpc("tools/list")
    assert send(g, ok, method="GET").status == 405 and send(g, ok, method="DELETE").status == 405
    assert send(g, ok, path="/x").status == 404
    assert send(g, ok, extra=[(b"origin", b"https://evil.example")]).json() == {"error": "origin_refused"}
    assert send(g, ok, extra=[(b"content-type", b"text/plain")]).status == 415
    assert send(g, b"{" + b" " * 70000 + b"}").status == 413
    assert send(g, b'{"a":1,"a":2}').status == 400 and send(g, b"[]").status == 400
    for m in ("resources/read", "prompts/get", "logging/setLevel", "sampling/createMessage"):
        assert send(g, HG.rpc(m, {})).json()["error"]["code"] == -32601
    assert w.app.calls == 0
    assert send(g, ok, extra=[(b"origin", ORIGIN.encode())]).status == 200 and w.app.calls == 1


# ── 3. the open tool set ──────────────────────────────────────────────────────────────────────────────────────────
def test_the_default_open_set_is_exactly_the_three_stock_tools():
    assert T.OPEN_TOOLS_DEFAULT == OPEN_SET and len(OTHERS) == 7
    for raw in (None, "", "  "):
        env = {} if raw is None else {"MCP_HTTP_OPEN_TOOLS": raw}
        assert G.load_open_tools(env, known=T.TOOL_ARGS, default=T.OPEN_TOOLS_DEFAULT) == OPEN_SET


@pytest.mark.parametrize("name", OTHERS)
def test_NEGATIVE_each_other_tool_is_refused_in_open_mode_and_reached_in_access_mode(monkeypatch, name):
    w = Wired(monkeypatch, open_env())
    r = send(w.guard, call(name))
    assert r.status == 400 and r.json()["error"] == {"code": -32602, "message": "unknown_tool"} and w.app.calls == 0
    g, app, _v, _l = HG.make()
    g.cfg = G.GuardConfig(tool_names=frozenset(T.TOOL_ARGS))
    assert send(g, call(name)).status == 200 and app.calls == 1
    g.close()


def test_the_open_set_can_be_widened_by_env(monkeypatch):
    w = Wired(monkeypatch, open_env(MCP_HTTP_OPEN_TOOLS=" get_quote , list_board,get_quote"))
    assert w.kw["open_tools"] == ("get_quote", "list_board") and w.health()["tools"] == 2
    assert send(w.guard, call("list_board")).status == 200
    assert send(w.guard, call("get_ticker_context")).status == 400


@pytest.mark.parametrize("raw", ["get_quotes", "get_quote,place_order", "get_quote,", ",", "GET_QUOTE",
                                 "get_quote get_ticker_context", "*"])
def test_NEGATIVE_an_unknown_name_in_the_open_set_refuses_to_serve(monkeypatch, raw):
    w = Wired(monkeypatch, open_env(MCP_HTTP_OPEN_TOOLS=raw))
    for body in (HG.rpc("tools/list"), call("get_quote")):
        r = send(w.guard, body)
        assert (r.status, r.json()) == (503, {"error": "bad_open_tools"})
    assert w.app.calls == 0 and w.info["configured"] is False and w.info["refusal"] == "bad_open_tools"
    assert w.health() == {"ok": True, "configured": False, "tools": 0, "certs": "empty", "auth": "open",
                          "public_host": "set", "error": "bad_open_tools"}
    assert not any("place_order" in ln for ln in w.logs.lines)


def test_NEGATIVE_a_non_string_tool_list_is_refused():
    assert G.load_open_tools({"MCP_HTTP_OPEN_TOOLS": ["get_quote"]}, known=T.TOOL_ARGS, default=OPEN_SET) is None
    assert G.load_open_tools({}, known=T.TOOL_ARGS, default=("nope",)) is None


# ── 4. the anon buckets ───────────────────────────────────────────────────────────────────────────────────────────
def principal_of(logs):
    return re.search(r"principal=(\S+)", logs.lines[-1]).group(1)


def test_one_address_is_limited_while_another_passes(monkeypatch):
    cap = G.GuardConfig(tool_names=T.TOOL_ARGS).bucket_cap
    w = Wired(monkeypatch, open_env(MCP_HTTP_PRE_AUTH_CAP="100000"))
    got = [send(w.guard, HG.rpc("tools/list"), told=ADDR_A) for _ in range(cap + 1)]
    assert [r.status for r in got] == [200] * cap + [429]
    assert got[-1].json() == {"error": "rate_limited"} and int(got[-1].headers["retry-after"]) >= 1
    assert send(w.guard, HG.rpc("tools/list"), told=ADDR_B).status == 200
    assert send(w.guard, HG.rpc("tools/list"), told=ADDR_A).status == 429


def ref_for(guard, logs, **kw):
    assert send(guard, HG.rpc("tools/list"), **kw).status == 200
    return principal_of(logs)


def test_the_told_address_counts_only_from_a_local_peer(monkeypatch):
    w = Wired(monkeypatch, open_env(**HIGH))
    a = ref_for(w.guard, w.logs, peer=TUNNEL_PEER, told=ADDR_A)
    for peer in ("127.0.0.1", "::1", "10.1.2.3", "192.168.65.1", "169.254.1.1", "fe80::1%eth0", "fd00::1",
                 "::ffff:172.18.0.1"):
        assert ref_for(w.guard, w.logs, peer=peer, told=ADDR_A) == a, peer
    assert ref_for(w.guard, w.logs, peer=TUNNEL_PEER, told=ADDR_B) != a
    # NEGATIVE: a public peer's own claim is ignored — its TCP address is what counts
    c = ref_for(w.guard, w.logs, peer=ADDR_C, told=None)
    assert ref_for(w.guard, w.logs, peer=ADDR_C, told=ADDR_A) == c != a
    assert ref_for(w.guard, w.logs, peer=ADDR_C, told=ADDR_B) == c
    # NEGATIVE: an unparseable, empty, listed or doubled value falls back to the peer
    p = ref_for(w.guard, w.logs, peer=TUNNEL_PEER, told=None)
    for told in ("junk", "", ADDR_A + ", " + ADDR_B, ADDR_A + ":443", b"\xff\xfe", "fe80::1%eth0"):
        assert ref_for(w.guard, w.logs, peer=TUNNEL_PEER, told=told) == p, told
    assert ref_for(w.guard, w.logs, told=ADDR_A, extra=[(b"cf-connecting-ip", ADDR_B.encode())]) == p


def test_ipv6_addresses_have_their_own_buckets_in_any_spelling(monkeypatch):
    w = Wired(monkeypatch, open_env(**HIGH))
    a = ref_for(w.guard, w.logs, told=V6_A)
    assert ref_for(w.guard, w.logs, told="2001:0DB8:0:1:0:0:0:A") == a
    assert ref_for(w.guard, w.logs, told=V6_B) != a
    assert ref_for(w.guard, w.logs, peer=V6_A, told=None) == a       # a direct IPv6 peer counts the same way
    assert ref_for(w.guard, w.logs, told="::ffff:" + ADDR_A) == ref_for(w.guard, w.logs, told=ADDR_A)


def test_NEGATIVE_one_ipv6_network_is_one_caller(monkeypatch):
    """F5: a caller that changes its address inside one /64 gets no new bucket."""
    w = Wired(monkeypatch, open_env(MCP_HTTP_PRE_AUTH_CAP="100000", MCP_HTTP_GLOBAL_CAP="100000"))
    cap = w.kw["guard_cfg"].bucket_cap
    got = [send(w.guard, HG.rpc("tools/list"), told="2001:db8:1:1::%x" % (i + 1)).status for i in range(60)]
    assert got == [200] * cap + [429] * (60 - cap) and w.guard.principal_table_size == 1
    assert send(w.guard, HG.rpc("tools/list"), told=V6_A2).status == 200
    assert G.IPV6_BUCKET_PREFIX == 64


@pytest.mark.parametrize("body", [b"x", HG.rpc("tools/list")])
def test_NEGATIVE_one_address_cannot_use_up_the_shared_limits(monkeypatch, body):
    """F3, default limits, the clock standing still: one address floods, another still gets its whole own burst."""
    w = Wired(monkeypatch, open_env())
    cap = w.kw["guard_cfg"].bucket_cap
    flood = [send(w.guard, body, told=ADDR_A) for _ in range(200)]
    assert [r.json() for r in flood[cap:]] == [{"error": "rate_limited"}] * (200 - cap)     # its own limit, no other
    w.guard._clock.t += 2.0                                         # the shared pre-auth burst is back (20 at 10/s)
    flood = [send(w.guard, body, told=ADDR_A) for _ in range(200)]
    got = [send(w.guard, HG.rpc("tools/list"), told=ADDR_B) for _ in range(cap - 1)]
    assert {r.status for r in got} == {200}


def test_NEGATIVE_many_addresses_still_meet_the_shared_limits(monkeypatch):
    w = Wired(monkeypatch, open_env())
    c = w.kw["guard_cfg"]
    got = [send(w.guard, HG.rpc("tools/list"), told="198.51.100.%d" % (i + 1)) for i in range(c.pre_auth_cap + 1)]
    assert [r.status for r in got] == [200] * c.pre_auth_cap + [429]
    assert got[-1].json() == {"error": "pre_auth_rate_limited"} and got[-1].headers["retry-after"] == "1"
    w = Wired(monkeypatch, open_env(MCP_HTTP_PRE_AUTH_CAP="100000"))
    got = [send(w.guard, HG.rpc("tools/list"), told="198.51.100.%d" % (i + 1)) for i in range(c.global_cap + 1)]
    assert [r.status for r in got] == [200] * c.global_cap + [429]
    assert got[-1].json() == {"error": "global_rate_limited"} and int(got[-1].headers["retry-after"]) >= 1


def test_access_mode_still_takes_the_shared_pre_auth_bucket_first():
    g, app, verify, _l = HG.make(pre_auth_cap=1)
    assert send(g, HG.rpc()).status == 200
    r = send(g, HG.rpc())
    assert r.json() == {"error": "pre_auth_rate_limited"} and verify.calls == 1 and app.calls == 1
    assert "connection" not in r.headers                             # and its answers carry no new header
    g.close()


# ── 4b. a body that never ends ────────────────────────────────────────────────────────────────────────────────────
class SlowRecv:
    """`first` at once, then either silence or one more byte every `every` seconds; `last` ends the body."""

    def __init__(self, first, every=None, last=None):
        self.first, self.every, self.last, self.n = first, every, last, 0

    async def __call__(self):
        self.n += 1
        if self.n == 1:
            return {"type": "http.request", "body": self.first, "more_body": True}
        if self.last is not None:
            await asyncio.sleep(self.every)
            return {"type": "http.request", "body": self.last, "more_body": False}
        await asyncio.sleep(self.every if self.every else 3600)
        return {"type": "http.request", "body": b" ", "more_body": True}


def send_slow(guard, recv, told=ADDR_A):
    sent = []

    async def out(m):
        sent.append(m)
    scope = {"type": "http", "method": "POST", "path": "/mcp", "raw_path": b"/mcp", "query_string": b"",
             "headers": [(b"content-type", b"application/json"), (b"cf-connecting-ip", told.encode())],
             "client": (TUNNEL_PEER, 5555)}
    HG.run_bounded(guard(scope, recv, out))
    return HG.Resp(sent, recv)


@pytest.mark.parametrize("every", [None, 0.01])
def test_NEGATIVE_an_unfinished_body_is_refused_at_the_deadline_and_closed(monkeypatch, every):
    """F4: silence and a slow drip end at the same deadline; it counts the whole body, not each piece."""
    monkeypatch.setattr(G, "BODY_READ_SEC", 0.1)
    w = Wired(monkeypatch, open_env())
    r = send_slow(w.guard, SlowRecv(b"{", every=every))
    assert (r.status, r.json()) == (408, {"error": "body_timeout"}) and r.headers["connection"] == "close"
    assert w.app.calls == 0 and w.guard.inflight == 0 and "outcome=refused:body_timeout" in w.logs.lines[-1]


def test_a_slow_body_inside_the_deadline_is_served_and_access_mode_has_no_deadline(monkeypatch):
    body = HG.rpc("tools/list")
    w = Wired(monkeypatch, open_env())
    assert send_slow(w.guard, SlowRecv(body[:5], every=0.02, last=body[5:])).status == 200 and w.app.calls == 1
    monkeypatch.setattr(G, "BODY_READ_SEC", 0.001)
    g, app, _v, _l = HG.make()
    assert send_slow(g, SlowRecv(body[:5], every=0.05, last=body[5:])).status == 200 and app.calls == 1
    g.close()


def test_an_answer_given_before_the_body_was_read_closes_the_connection_in_open_mode_only(monkeypatch):
    w = Wired(monkeypatch, open_env(MCP_HTTP_BUCKET_CAP="6"))
    g, ok = w.guard, HG.rpc("tools/list")
    early = [send(g, ok, path="/x"), send(g, ok, method="GET"), send(g, b"", method="GET", path="/healthz"),
             send(g, ok, extra=[(b"origin", b"https://evil.example")])]
    after = [send(g, ok), send(g, b"QQ")]
    assert [r.headers.get("connection") for r in early] == ["close"] * 4
    assert [(r.status, r.headers.get("connection")) for r in after] == [(200, None), (400, None)]
    flood = [send(g, ok) for _ in range(5)]
    assert flood[-1].status == 429 and flood[-1].headers["connection"] == "close"
    a, _app, _v, _l = HG.make()
    for r in (send(a, ok, path="/x"), send(a, ok, method="GET"), send(a, b"", method="GET", path="/healthz")):
        assert "connection" not in r.headers
    a.close()


def test_a_request_without_a_peer_still_has_a_bucket(monkeypatch):
    w = Wired(monkeypatch, open_env(**HIGH))
    a = ref_for(w.guard, w.logs, peer=None, told=ADDR_A)
    assert a == ref_for(w.guard, w.logs, peer=None, told=ADDR_B)      # nobody trusted spoke for it


def test_the_ref_is_salted_per_process(monkeypatch):
    refs = set()
    for _ in range(2):
        w = Wired(monkeypatch, open_env(**HIGH))
        refs.add(ref_for(w.guard, w.logs, told=ADDR_A))
    assert len(refs) == 2


def test_the_bucket_map_stays_bounded_under_many_addresses(monkeypatch):
    assert G.PRINCIPAL_TABLE_MAX == 1024
    monkeypatch.setattr(G, "PRINCIPAL_TABLE_MAX", 16)
    w = Wired(monkeypatch, open_env(**HIGH))
    for i in range(60):
        assert send(w.guard, HG.rpc("tools/list"), told="198.51.100.%d" % (i + 1)).status == 200
        assert w.guard.principal_table_size <= 16
    assert w.guard.principal_table_size == 16


# ── 5. nothing secret in the logs ─────────────────────────────────────────────────────────────────────────────────
def test_NEGATIVE_no_address_jwt_or_header_value_in_any_log_record(monkeypatch):
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    root = logging.getLogger()
    monkeypatch.setattr(root, "level", logging.DEBUG)
    monkeypatch.setattr(G.log, "level", logging.NOTSET)
    monkeypatch.setattr(G.log, "propagate", True)
    monkeypatch.setattr(G.log, "disabled", False)
    root.addHandler(handler)
    try:
        G.log.manager._clear_cache()
        w = Wired(monkeypatch, open_env(MCP_HTTP_PRE_AUTH_CAP="100000"), logger=G.log)
        extra = [(b"x-secret", b"hdr-secret-QQ9"), (b"user-agent", b"agent-QQ9"), (b"authorization", b"Bearer QQ9")]
        for told in (ADDR_A, V6_A, "junk-QQ9"):
            for body in (HG.rpc("tools/list"), call("get_quote", {"symbol": "QQ9"}), call("list_setups"), b"QQ9",
                         HG.rpc("QQ9")):
                send(w.guard, body, told=told, jwt=JWTS[1], extra=extra)
        send(w.guard, HG.rpc(), peer=ADDR_C, extra=[(b"origin", b"https://QQ9.example")])
        w.guard.log_queue_stats()
        H.log_start(w.info)
    finally:
        root.removeHandler(handler)
        G.log.manager._clear_cache()
    text = stream.getvalue()
    assert text.count("mcp_http rid=") == 16 and "anon:" in text
    for bad in (ADDR_A, ADDR_C, V6_A, TUNNEL_PEER, "QQ9", JWTS[1], "eyJ", HOST):
        assert bad not in text, bad


def _owner_functions(tree, pred):
    return {fn.name for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
            for n in ast.walk(fn) if pred(n)}


def test_source_the_client_address_only_ever_reaches_the_salted_hash():
    tree = ast.parse(Path(G.__file__).read_text())
    assert _owner_functions(tree, lambda n: isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_client_address"
                            ) == {"_anon_principal"}
    assert _owner_functions(tree, lambda n: isinstance(n, ast.Attribute) and n.attr == "_salt"
                            ) == {"__init__", "_anon_principal"}
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_anon_principal")
    assert not any(isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) for n in ast.walk(fn))   # not kept
    for n in ast.walk(tree):                                         # no log call is handed a scope, header or address
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in (
                "debug", "info", "warning", "error", "exception", "critical", "log"):
            names = {x.id for x in ast.walk(n) if isinstance(x, ast.Name)}
            assert not names & {"scope", "headers", "raw", "peer", "client", "told", "vals", "body", "env"}, names


# ── 6. the profile ────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_default_profile_is_the_owner_one_and_only_http_sets_it():
    src = Path(T.__file__).read_text()
    assert "\n_PROFILE = PROFILE_OWNER\n" in src
    callers = [p.name for p in sorted((BACKEND / "mcp_rs").glob("*.py")) if re.search(r"\bset_profile\(T?", p.read_text())
               and p.name != "tools.py"]
    assert callers == ["http.py"]
    with pytest.raises(ValueError):
        T.set_profile("guest")
    assert T.profile() == T.PROFILE_OWNER


def test_NEGATIVE_the_profile_cannot_change_after_the_first_build():
    with F.runtime(db=stock_db(), clock=lambda: NOW):
        T.get_quote(symbol=SYM)
        with pytest.raises(RuntimeError):
            T.set_profile(T.PROFILE_OPEN)
        assert T.profile() == T.PROFILE_OWNER and T.set_profile(T.PROFILE_OWNER) == T.PROFILE_OWNER


def test_a_bad_argument_or_a_failed_ping_builds_nothing_and_does_not_lock_the_profile():
    with F.runtime(factory=F.Factory(ping_error=RuntimeError("down")), clock=lambda: NOW):
        assert T.get_quote(symbol="1BAD")["status"] == "bad_argument"
        assert T.get_quote(symbol=SYM)["status"] == "unavailable"
    T.set_profile(T.PROFILE_OPEN)


# ── 7. get_ticker_context, open vs access ─────────────────────────────────────────────────────────────────────────
def day_bars(last: date, n: int) -> list:
    """`n` weekday bars of round numbers: close 10, 11, 10, 11 … on 1,000,000 shares."""
    out = []
    for i, d in enumerate(pd.bdate_range(end=pd.Timestamp(last), periods=n)):
        c = 10.0 + (i % 2)
        out.append({"date": datetime(d.year, d.month, d.day, 2), "open": c, "high": c + 1, "low": c - 1, "close": c,
                    "volume": 1_000_000.0})
    return out


def si_doc(**over) -> dict:
    """A short-interest document in its real shape: made by the writer's own builder, from invented numbers."""
    from short_interest import client as SI
    doc = SI._build_doc(SYM, {"short_interest": 500_000, "days_to_cover": 9.0, "avg_daily_volume": 50_000},
                        {"short_interest": 400_000}, {"float_shares": 1_000_000, "shares_outstanding": 2_000_000,
                                                      "as_of_iso": "2026-12-01"},
                        latest="2026-11-30", prior="2026-11-15", fetched_at=1797300000.0)
    return dict(doc, **over)


def stock_db(**colls) -> F.FakeDb:
    ts = datetime(2026, 12, 21, 21, 30, tzinfo=UTC).timestamp()
    docs = {
        "price_cache": [{"_id": "p", "symbol": SYM, "cached_at": ts, "bars": day_bars(date(2026, 12, 21), 300)}],
        "scan_runs": [{"_id": "run", "generated_at": ts, "date_et": "2026-12-21", "universe_size": 20, "analyzed": 10}],
        "candidate_snapshots": [{"_id": "c", "symbol": SYM, "scan_run_id": "run", "generated_at": ts, "score": 50,
                                 "rs_rank": 77, "stage": 2, "rating": "SEPA-ROW-WORD"}],
        "zone_store": [{"_id": f"{SYM}|2026-12-21", "symbol": SYM, "date": "2026-12-21",
                        "bands": [{"kind": "demand", "lo": 9.0, "hi": 10.0}], "atr14": 1.0}],
        "earnings_calendar": [{"_id": SYM, "fetched_at": ts, "next_date": "2027-02-10", "when": "AMC",
                               "last_report": {"date": "2026-11-10", "when": "AMC", "surprise_pct": 10.0}}],
        "board_metrics": [{"_id": SYM, "shares_yoy": 5.0, "fetched_at": ts, "shares_outstanding": 2_000_000,
                           "float_shares": 1_000_000}],
        "si_share_basis": [{"_id": SYM, "splits": {"since": "2026-01-01", "rows": [], "status": "ok"},
                            "sec": {"covers": [{"as_of": "2026-10-31", "shares": 2_000_000}],
                                    "filings": [{"form": "8-K", "filed": "2026-11-20"}]}}],
        "short_interest_latest": [si_doc()],
        "med_catalyst_events": [{"_id": "m", "ticker": SYM, "event_type": "topline", "headline": "an invented headline",
                                 "label": "MED-LABEL-WORD", "impact": "IMPACT-WORD", "session_date": "2026-12-01",
                                 "published_at": datetime(2026, 12, 1, 12, 0)}],
        "news_overnight_labels": [{"_id": "n", "ticker": SYM, "title": "an invented title", "publisher": "INVENTED",
                                   "published_iso": "2026-12-20T01:00:00Z", "label": "MODEL-ANSWER-WORD",
                                   "reason": "MODEL-REASON-WORD", "session": "2026-12-21"}],
        "insider_cache": [{"_id": SYM, "computed_at": ts, "recent_filings": {
            "form4": [{"form": "4", "filed": "2026-12-02", "owner": "INVENTED OWNER", "is_buy": True, "shares": 100}],
            "13d": [], "13g": []}}],
        "live_quote_cache": [quote_row()]}
    docs.update(colls)
    return F.fake_db(docs)


def quote_row(**over) -> dict:
    row = {"_id": "q", "symbol": SYM, "price": 10.0, "volume": 100, "source": "massive_ws",
           "trade_ts": int((NOW - timedelta(seconds=30)).timestamp() * 1000), "open": 9.0, "high": 11.0, "low": 8.0,
           "prev_close": 9.0, "day_volume": 1_000_000, "pct_change": 10.0, "vwap": 12.0, "rsi14": 50.0,
           "sparkline": [10.0], "change": 1.0, "ts": NOW.timestamp(), "_persisted_at": NOW.timestamp()}
    row.update(over)
    return {k: v for k, v in row.items() if v != "DROP"}


def ticker(profile, db=None, **args):
    T._BUILT_UNDER = None
    T.set_profile(profile)
    with F.runtime(db=db if db is not None else stock_db(), clock=lambda: NOW) as (fac, _acc):
        env = T.get_ticker_context(symbol=SYM, **args)
        assert fac.db.write_calls() == []
        read = {n for n, c in fac.db.colls.items() if c.read_calls}
    return env, read


def test_ticker_summary_open_drops_the_apps_analysis_and_keeps_the_rest_equal():
    full, read_full = ticker(T.PROFILE_OWNER)
    slim, read_slim = ticker(T.PROFILE_OPEN)
    assert full["status"] == slim["status"] == "ok"
    assert full["data"]["sepa"]["row"]["rs_rank"] == 77 and full["data"]["zones"]["status"] == "ok"
    assert set(full["data"]) == {"symbol", *TC.OPEN_KEPT_BLOCKS, *TC.OPEN_DROPPED_BLOCKS}
    assert set(slim["data"]) == {"symbol", *TC.OPEN_KEPT_BLOCKS}
    for k in ("symbol", *TC.OPEN_KEPT_BLOCKS):
        want = copy.deepcopy(full["data"][k])
        if k == "indicators":
            assert want["liquidity"].pop("liquid") is not None and "reason" in want["liquidity"]
            want["liquidity"].pop("reason")
        elif k == "news":
            for row in want["rows"]:
                assert row.pop("label")
                row.pop("impact", None)
        elif k == "short_interest":
            assert want.pop("squeeze") == "high"
        assert slim["data"][k] == want, k
    for k in TC.OPEN_KEPT_BLOCKS:
        assert slim["data"][k]["status"] == "ok", k                  # the store above feeds every kept block
    text = json.dumps(slim)
    for bad in ("SEPA-ROW-WORD", "rs_rank", "demand", "zone_store", "scan_runs", "candidate_snapshots", "sepa",
                "also_on", "Gajjala", "Luk"):
        assert bad not in text, bad
    assert not {"scan_runs", "candidate_snapshots", "zone_store", "gajjala_alerts", "luk_ledger"} & read_slim
    assert {"scan_runs", "zone_store"} <= read_full                  # not even read in open mode
    assert slim["limits"] == list(E.LIMITS_OPEN) and full["limits"] == list(E.LIMITS)


VERDICT_WORDS = ("squeeze", "MED-LABEL-WORD", "IMPACT-WORD", "MODEL-ANSWER-WORD", "MODEL-REASON-WORD", '"label"',
                 '"impact"', '"liquid"', "institutional floor")


def test_NEGATIVE_no_app_verdict_inside_a_kept_block_reaches_an_open_reply():
    """F1, on the real document shapes: a squeeze rating, a news YES / NO, a push class, a liquidity verdict."""
    thin = [dict(b, volume=100.0) for b in day_bars(date(2026, 12, 21), 300)]
    db = lambda: stock_db(price_cache=[{"_id": "p", "symbol": SYM, "bars": thin, "cached_at": datetime(  # noqa: E731
        2026, 12, 21, 21, 30, tzinfo=UTC).timestamp()}])
    full, _ = ticker(T.PROFILE_OWNER, db())
    slim, _ = ticker(T.PROFILE_OPEN, db())
    a, b = json.dumps(full), json.dumps(slim)
    for word in VERDICT_WORDS:
        assert word not in b, word
        if word != "MODEL-REASON-WORD":                              # never served to anyone
            assert word in a, word                                   # the fixture carries it, so the test can fail
    assert slim["data"]["short_interest"]["pct_of_float"] == 50.0 and len(slim["data"]["news"]["rows"]) == 2
    assert slim["data"]["indicators"]["liquidity"] == {"avg_dollar_vol": 1050.0, "avg_shares": 100, "bars_n": 300}


def test_NEGATIVE_a_new_stored_field_is_not_published_by_itself():
    from short_interest import client as SI
    slim, _ = ticker(T.PROFILE_OPEN, stock_db(short_interest_latest=[si_doc(new_private_field="NEW-FIELD-WORD")]))
    assert "NEW-FIELD-WORD" not in json.dumps(slim) and slim["data"]["short_interest"]["status"] == "ok"
    built = set(si_doc()) - {"_id", "v"}                             # every field the writer makes is judged by name
    assert built - set(TC.OPEN_FIELDS["short_interest"]) == {"squeeze"} and SI.SI_COLL == "short_interest_latest"
    row = {"source": "s", "title": "t", "new": 1, "label": "YES"}
    assert TC._open_fields({"rows": [row], "x": 1}, "news", {}) == {"rows": [{"source": "s", "title": "t"}]}


def test_NEGATIVE_a_short_history_leaves_no_reason_about_a_left_out_field():
    few = lambda: stock_db(price_cache=[{"_id": "p", "symbol": SYM, "bars": day_bars(date(2026, 12, 21), 5),  # noqa: E731
                                         "cached_at": datetime(2026, 12, 21, 21, 30, tzinfo=UTC).timestamp()}])
    full, _ = ticker(T.PROFILE_OWNER, few())
    slim, _ = ticker(T.PROFILE_OPEN, few())
    k = "indicators.liquidity."
    assert k + "liquid" in full["null_reasons"] and k + "liquid" not in slim["null_reasons"]
    assert slim["null_reasons"][k + "avg_shares"] == full["null_reasons"][k + "avg_shares"]


def climbing_db():
    """A steep last three weeks: the engine's climax read fires and writes its sentence."""
    bars, c = day_bars(date(2026, 12, 21), 300), 10.0
    for i, b in enumerate(bars):
        c *= 1.03 if i > 280 else 1.0
        b.update(open=c * 0.99, high=c * 1.02, low=c * 0.98, close=c)
    return stock_db(price_cache=[{"_id": "p", "symbol": SYM, "bars": bars,
                                  "cached_at": datetime(2026, 12, 21, 21, 30, tzinfo=UTC).timestamp()}])


def test_NEGATIVE_the_advice_sentence_of_the_climax_read_is_left_out_of_open_replies():
    got = {}
    for prof in (T.PROFILE_OWNER, T.PROFILE_OPEN):
        T._BUILT_UNDER = None
        T.set_profile(prof)
        with F.runtime(db=climbing_db(), clock=lambda: NOW):
            got[prof] = T.get_breakout_history(symbol=SYM)["data"]
    full, slim = got[T.PROFILE_OWNER]["climax_distribution"], got[T.PROFILE_OPEN]["climax_distribution"]
    assert "watch for" in full["note"] and full["read"] == "climax_extended"
    assert "note" not in slim and slim == {k: v for k, v in full.items() if k != "note"}
    assert "watch for" not in json.dumps(got[T.PROFILE_OPEN])


def test_access_mode_source_collections_are_the_same_list_as_before():
    full, _ = ticker(T.PROFILE_OWNER)
    assert full["source"]["collections"] == [
        "scan_runs", "candidate_snapshots", "price_cache", "zone_store", "earnings_calendar", "board_metrics",
        "si_share_basis", "short_interest_latest", "med_catalyst_events", "news_overnight_labels", "insider_cache"]
    assert list(full["data"]) == ["symbol", "sepa", "daily", "weekly", "indicators", "zones", "earnings", "dilution",
                                  "short_interest", "news", "filings", "also_on"]


def blocks():
    return TC._summary_blocks(None, SYM, NOW, {}, {}, None, None, [], {})


def test_every_block_the_summary_can_emit_is_classified_keep_or_drop():
    keep, drop = set(TC.OPEN_KEPT_BLOCKS), set(TC.OPEN_DROPPED_BLOCKS)
    assert not keep & drop and set(blocks()) == keep | drop == set(TC.BLOCK_COLLECTIONS)


def test_NEGATIVE_an_unclassified_block_is_dropped_at_run_time(monkeypatch):
    real, ran = TC._summary_blocks, []

    def more(*a, **k):
        def new():
            ran.append(1)
            return {"status": "ok", "row": "NEW-BLOCK-WORD"}
        return dict(real(*a, **k), new_block=new)
    monkeypatch.setattr(TC, "_summary_blocks", more)
    slim, _ = ticker(T.PROFILE_OPEN)
    assert "new_block" not in slim["data"] and "NEW-BLOCK-WORD" not in json.dumps(slim) and ran == []
    full, _ = ticker(T.PROFILE_OWNER)
    assert full["data"]["new_block"]["row"] == "NEW-BLOCK-WORD"


def test_NEGATIVE_section_short_term_is_refused_in_open_mode_only():
    for word in ("short_term", " SHORT_TERM "):
        env, read = ticker(T.PROFILE_OPEN, section=word)
        assert env["status"] == "bad_argument" and env["error"]["code"] == "section_not_served" and read == set()
        assert env["error"]["allowed"] == ["summary", "daily_bars", "weekly_bars"]
    env, _ = ticker(T.PROFILE_OPEN, section="nope")
    assert env["error"]["code"] == "unknown_section" and "short_term" not in json.dumps(env)
    env, _ = ticker(T.PROFILE_OWNER, section="short_term")
    assert env["status"] in ("ok", "empty")
    T._BUILT_UNDER = None
    T.set_profile(T.PROFILE_OPEN)                                   # and the reader refuses it on its own
    with pytest.raises(T.BadArgument) as ei:
        TC.read(None, NOW, {"symbol": SYM, "section": "short_term"})
    assert ei.value.code == "section_not_served"


@pytest.mark.parametrize("section", ["daily_bars", "weekly_bars"])
def test_bars_and_breakouts_are_the_same_data_in_both_profiles(section):
    a, _ = ticker(T.PROFILE_OWNER, section=section)
    b, _ = ticker(T.PROFILE_OPEN, section=section)
    assert a["status"] == b["status"] == "ok" and a["data"] == b["data"] and a["data"]["bars"]


# ── 8. the owner's own data, with the tool set widened ────────────────────────────────────────────────────────────
def setups(profile, db):
    T._BUILT_UNDER = None
    T.set_profile(profile)
    with F.runtime(db=db):
        env = T.list_setups(board="gajjala", sub="bull_flag")
        one = T.get_setup(board="gajjala", sub="bull_flag", symbol="BBB")
    assert env["status"] in ("ok", "stale")
    return [c["symbol"] for c in env["data"]["cards"]], env, one


def with_broker(added=("AAA",)):
    db = F.board_db()
    db["gajjala_state"].docs["broker_flags"] = {"_id": "broker_flags", "added": list(added), "removed": []}
    return db


def test_NEGATIVE_the_broker_list_never_orders_or_marks_an_open_reply(monkeypatch):
    plain, env0, one0 = setups(T.PROFILE_OWNER, F.board_db())
    flagged, _env, one1 = setups(T.PROFILE_OWNER, with_broker())
    assert plain == ["AAA", "BBB"] and flagged == ["BBB", "AAA"]     # the leak this closes
    opened, env2, one2 = setups(T.PROFILE_OPEN, with_broker())
    assert opened == plain
    strip = lambda e: json.dumps({"data": e["data"].get("tile"), "card": e["data"].get("card")}, sort_keys=True)  # noqa: E731
    assert strip(one2) == strip(one0)
    from chart_maps.gajjala import constants as GC
    monkeypatch.setattr(GC, "BROKER_FLAG_SEED", ("AAA",))            # the code's own seed reads as empty too
    assert setups(T.PROFILE_OPEN, F.board_db())[0] == plain
    assert setups(T.PROFILE_OWNER, F.board_db())[0] == flagged


def test_the_store_view_answers_empty_for_the_list_alone():
    from chart_maps.gajjala import store as GS

    class Store:
        def _find_or_none(self, name, q):
            return [{"name": name, "q": q}]

        def get_state(self, sid):
            return {"sid": sid}

        def latest_pass(self):
            return "pass"
    v = T._NoBrokerStore(Store())
    assert GS.broker_flags(v) == ((), False)
    assert v.get_state("lease") == {"sid": "lease"} and v.latest_pass() == "pass"
    assert v._find_or_none(GS.STATE, {"_id": "lease"}) == [{"name": GS.STATE, "q": {"_id": "lease"}}]


def events_db():
    day = "2026-12-22"
    alert = {"_id": f"GG:{day}|{SYM}|bull_flag", "date": day, "symbol": SYM, "setup": "bull_flag", "mode": "live",
             "frame": "5m", "trigger": 10.0, "stop": 9.0, "entry_bar_t": f"{day} 11:00", "price": 10.0,
             "at": "2026-12-22T11:01:00-05:00", "claimed_at": "2026-12-22T16:01:05+00:00", "state": "pushed"}
    pot = {"_id": f"{day}|{SYM}|bull_flag", "date": day, "symbol": SYM, "setup": "bull_flag", "frame": "5m",
           "first_seen": datetime(2026, 12, 22, 15, 0), "first_seen_et": "10:00", "first_kind": "armed",
           "first_px": 9.0, "first_trigger": 10.0, "first_stop": 9.0, "first_bar_t": f"{day} 09:55",
           "state_path": [], "push": {"state": "pushed"}}
    return F.fake_db({"gajjala_alerts": [alert], "gajjala_potentials": [pot]})


def test_NEGATIVE_push_delivery_state_is_left_out_of_open_events():
    got = {}
    for prof in (T.PROFILE_OWNER, T.PROFILE_OPEN):
        T._BUILT_UNDER = None
        T.set_profile(prof)
        with F.runtime(db=events_db(), clock=lambda: NOW):
            got[prof] = T.list_signal_events(since="2026-12-22", strategy="gajjala")
    full, slim = got[T.PROFILE_OWNER], got[T.PROFILE_OPEN]
    assert [e["delivery"]["state"] for e in full["data"]["events"]] == ["pushed", "pushed"]
    assert len(slim["data"]["events"]) == 2 and not any("delivery" in e for e in slim["data"]["events"])
    assert "pushed" not in json.dumps(slim) and not any("delivery" in k for k in slim["null_reasons"])
    assert [{k: v for k, v in e.items() if k != "delivery"} for e in full["data"]["events"]] == slim["data"]["events"]
    assert slim["limits"] == list(E.LIMITS)                         # a widened tool keeps the full limits


# ── 9. get_quote ──────────────────────────────────────────────────────────────────────────────────────────────────
def quote(row="DEFAULT", symbol=SYM, now=NOW, profile=T.PROFILE_OWNER):
    T._BUILT_UNDER = None
    T.set_profile(profile)
    rows = [] if row is None else [quote_row() if row == "DEFAULT" else row]
    with F.runtime(db=F.fake_db({"live_quote_cache": rows}), clock=lambda: now) as (fac, acc):
        env = T.get_quote(symbol=symbol)
        reads = {n: c.read_calls for n, c in fac.db.colls.items() if c.read_calls}
        assert fac.db.write_calls() == [] and acc.read_db().current_log().egress == []
    return env, reads


@pytest.mark.parametrize("profile", [T.PROFILE_OWNER, T.PROFILE_OPEN])
def test_a_normal_row(profile):
    env, reads = quote(profile=profile)
    assert reads == {"live_quote_cache": ["find_one"]}               # exactly one read, of one store
    t = env["data"]["last_trade"]
    assert env["status"] == "ok" and env["tool"] == "get_quote" and env["error"] is None
    assert t == {"price": 10.0, "size": 100, "trade_ts_ms": quote_row()["trade_ts"], "at_utc": "2026-12-22T19:59:30+00:00",
                 "at_et": "2026-12-22 14:59:30 ET", "age_s": 30.0, "age_days": 0.0, "age_status": "known",
                 "phase": "rth"}
    assert env["data"]["quote"] is None and env["null_reasons"]["data.quote"] == "no bid or ask is stored"
    assert env["data"]["stored_source"] == "massive_ws" and Q.STICKY_NOTE in env["notes"]
    assert env["freshness"] == {"trade_at": t["at_utc"], "age_s": 30.0, "age_status": "known",
                                "response_at": NOW.isoformat()}
    assert env["market_session"]["phase"] == "rth" and set(env["market_session"]) == set(Q.SESSION_KEYS)
    assert not E.is_error(env) and E.LIMITS and env["limits"] == list(
        E.LIMITS_OPEN if profile == T.PROFILE_OPEN else E.LIMITS)


def test_the_day_fields_are_labelled_as_undated_and_the_rest_of_the_row_is_not_served():
    env, _ = quote()
    assert env["data"]["day"] == {"open": 9.0, "high": 11.0, "low": 8.0, "prev_close": 9.0, "day_volume": 1_000_000,
                                  "pct_change": 10.0, "vwap": None, "at": None}
    assert Q.DAY_NOTE in env["notes"] and env["null_reasons"]["data.day.at"] == Q.DAY_TIME_REASON
    assert env["null_reasons"]["data.day.vwap"] == Q.VWAP_REASON
    keys = {k for k, _v in F.walk_keys(env["data"])}
    assert not keys & {"rsi14", "sparkline", "change", "ts", "_persisted_at", "_id"}


@pytest.mark.parametrize("ts", ["DROP", None, 0, -5, True, "1766433570000", float("nan"), 10 ** 30])
def test_NEGATIVE_without_a_usable_trade_time_the_age_is_unknown(ts):
    env, _ = quote(quote_row(trade_ts=ts))
    t = env["data"]["last_trade"]
    assert t["price"] == 10.0 and t["age_status"] == "unknown" == env["freshness"]["age_status"]
    for f in ("trade_ts_ms", "at_utc", "at_et", "age_s", "age_days", "phase"):
        assert t[f] is None and env["null_reasons"][f"data.last_trade.{f}"], f
    assert env["freshness"]["age_s"] is None and env["null_reasons"]["freshness.age_s"] == Q.NO_TRADE_TIME_REASON


@pytest.mark.parametrize("ahead", [timedelta(milliseconds=5), timedelta(days=2)])
def test_NEGATIVE_a_future_trade_time_has_no_age(ahead):
    env, _ = quote(quote_row(trade_ts=int((NOW + ahead).timestamp() * 1000)))
    t = env["data"]["last_trade"]
    assert t["age_status"] == "future" and t["age_s"] is None and t["age_days"] is None and t["at_utc"]
    assert env["null_reasons"]["data.last_trade.age_s"] == Q.FUTURE_REASON == env["null_reasons"]["freshness.age_s"]


def test_an_old_row_reports_days_and_says_the_label_is_sticky():
    """`ts` / `_persisted_at` are of now (the poller moved them): the age still comes from the trade."""
    env, _ = quote(quote_row(trade_ts=int((NOW - timedelta(days=60)).timestamp() * 1000)))
    t = env["data"]["last_trade"]
    assert t["age_days"] == 60.0 and t["age_s"] == 60 * 86400.0 and t["age_status"] == "known"
    assert env["data"]["stored_source"] == "massive_ws" and Q.STICKY_NOTE in env["notes"]


@pytest.mark.parametrize("label", ["finnhub_rest", None, "DROP", 5])
def test_NEGATIVE_a_price_from_another_writer_never_borrows_an_older_trades_time(label):
    env, _ = quote(quote_row(source=label))
    t = env["data"]["last_trade"]
    assert t["price"] == 10.0 and t["age_status"] == "unknown" and t["trade_ts_ms"] is None and t["size"] is None
    assert env["null_reasons"]["data.last_trade.age_s"] == Q.OTHER_WRITER_REASON


def test_NEGATIVE_no_reply_ever_calls_a_trade_fresh_or_enterable():
    for row in (quote_row(), quote_row(trade_ts="DROP"), quote_row(source="finnhub_rest")):
        env, _ = quote(row)
        text = json.dumps(env).lower()
        for bad in ('"fresh"', "is_fresh", "entry_ready", '"live"', "real-time", "tradable"):
            assert bad not in text, bad
    assert set(Q.AGE_STATUSES) == {"known", "unknown", "future"}


def test_NEGATIVE_a_row_with_day_fields_only_has_no_trade_and_a_zero_price_is_no_price():
    for price in ("DROP", None, 0, 0.0, -1.0, True, "10"):
        env, _ = quote(quote_row(price=price))
        assert env["status"] == "ok" and env["data"]["last_trade"] is None, price
        assert env["null_reasons"]["data.last_trade"] == Q.NO_PRICE_REASON
        assert env["freshness"]["age_status"] == "unknown" and env["freshness"]["age_s"] is None
    env, _ = quote({"_id": "q", "symbol": SYM, "source": "massive_ws", "ts": 1.0})
    assert env["status"] == "no_data" and env["data"] is None


def test_NEGATIVE_an_unknown_symbol_is_no_data():
    env, reads = quote(None)
    assert env["status"] == "no_data" and env["data"] is None and not E.is_error(env)
    assert E.NO_DATA_NOTE in env["notes"] and Q.NOT_STREAMED_NOTE in env["notes"]
    assert reads == {"live_quote_cache": ["find_one"]}


@pytest.mark.parametrize("sym", ["", "1BAD", "TOOLONGSYMBOL", "A B", "$X", 5, None, {"$ne": 1}, ["ZZQA"]])
def test_NEGATIVE_a_bad_symbol_reads_nothing(sym):
    env, reads = quote(symbol=sym)
    assert env["status"] == "bad_argument" and reads == {}


def test_NEGATIVE_many_unknown_arguments_do_not_blow_up_the_reply():
    with F.runtime(db=stock_db(), clock=lambda: NOW):
        env = T.get_quote(symbol=SYM, **{"k%05d" % i: 1 for i in range(5000)})
        few = T.get_quote(symbol=SYM, b=1, a=1)
    assert env["error"]["code"] == "unknown_key" and env["error"]["message"].endswith(
        "k00003, k00004 and 4995 more") and E.wire_size(env) < 5_000 < E.WIRE_CAP_BYTES
    assert few["error"]["message"] == "get_quote takes only symbol; unknown: a, b"


def test_the_no_data_words_claim_only_that_nothing_is_stored():
    from mcp_rs.quote import NOT_STREAMED_NOTE as note
    server = (BACKEND / "mcp_rs" / "server.py").read_text()
    for text in (note, server, DOC.read_text()):
        assert "never streamed" not in text and "does not stream" not in text
    assert "no trade is stored for this symbol" in note


def test_NEGATIVE_an_unknown_argument_and_a_failed_read():
    with F.runtime(db=stock_db(), clock=lambda: NOW):
        assert T.get_quote(symbol=SYM, live=True)["error"]["code"] == "unknown_key"
    with F.runtime(db=F.FakeDb(fail_names=("live_quote_cache",)), clock=lambda: NOW):
        env = T.get_quote(symbol=SYM)
    assert env["status"] == "fault" and env["data"] is None


def test_closed_market_and_after_hours_print_phases():
    sat = datetime(2026, 12, 26, 15, 0, tzinfo=UTC)
    env, _ = quote(quote_row(trade_ts=int(datetime(2026, 12, 23, 22, 0, tzinfo=UTC).timestamp() * 1000)), now=sat)
    assert env["market_session"]["phase"] == "closed" and env["market_session"]["market_day"] is False
    assert env["data"]["last_trade"]["phase"] == "afterhours"


def test_source_quote_reads_one_store_once_and_no_write_time():
    src = Path(Q.__file__).read_text()
    tree = ast.parse(src)
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert calls.count("find_one") == 1 and not {"find", "count_documents", "distinct"} & set(calls)
    assert "ts" not in Q.FIELDS and "_persisted_at" not in Q.FIELDS and "vwap" not in Q.FIELDS
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
        n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods == {"__future__", "math", "datetime", "typing", "zoneinfo", "mcp_rs"}


# ── 9b. the two compose services (Addendum 5) ─────────────────────────────────────────────────────────────────────
OPEN_SVC = "mcp-open"
OPEN_LITERAL = dict(HC.LITERAL_ENV, MCP_HTTP_PORT="8766", MCP_HTTP_AUTH="open")
OPEN_SHELL = {"MCP_MONGO_URL": "MCP_MONGO_URL", "MCP_HTTP_OPEN_TOOLS": "MCP_HTTP_OPEN_TOOLS",
              "MCP_HTTP_PUBLIC_HOST": "MCP_OPEN_PUBLIC_HOST", "MCP_HTTP_ALLOWED_ORIGINS": "MCP_OPEN_ALLOWED_ORIGINS"}
OWN_KEYS = {"profiles", "ports", "environment", "healthcheck"}       # what may differ from mcp-http


def rendered(name, shell, doc=None):
    """The service's env as compose fills it from `shell` (`${X:-default}`: unset or empty → the default)."""
    env = HC._env(HC._svc(doc or HC._doc(), name))
    return {k: re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", lambda m: shell.get(m.group(1)) or m.group(2) or "", str(v))
            for k, v in env.items()}


def shell_all(value):
    """A shell in which every name of every service, and every name those values read, is `value`."""
    text = HC._text()
    names = set(re.findall(r"\$\{(\w+)", text)) | {k for n in (HC.NAME, OPEN_SVC) for k in HC._env(HC._svc(HC._doc(), n))}
    return {n: value for n in names | {"MCP_HTTP_AUTH", "MCP_OPEN_AUTH"}}


def check_open_service(doc):
    s, full = HC._svc(doc, OPEN_SVC), HC._svc(doc)
    assert set(s) == set(full), sorted(set(s) ^ set(full))
    for k in set(full) - OWN_KEYS:
        assert s[k] == full[k], k
    assert s["profiles"] == [OPEN_SVC] and s["ports"] == ["127.0.0.1:8766:8766"]
    assert s["healthcheck"] == dict(full["healthcheck"],
                                    test=[x.replace(":8765/", ":8766/") for x in full["healthcheck"]["test"]])
    env = HC._env(s)
    assert env == dict(OPEN_LITERAL, **{k: "${%s:-}" % v for k, v in OPEN_SHELL.items()})
    for k, v in env.items():
        for bad in ("CF_ACCESS", "ALLOWED_EMAILS", "ALLOWED_SVC_IDS", "MASSIVE", *HC.FORBIDDEN_ENV):
            assert bad not in k and bad not in str(v), (k, bad)
    for name, other in doc["services"].items():
        assert OPEN_SVC not in HC._deps(other or {}), name
        assert name == OPEN_SVC or OPEN_SVC not in ((other or {}).get("profiles") or []), name


def test_the_open_service_is_local_hardened_like_the_full_one_and_knows_no_access_name():
    doc = HC._doc()
    check_open_service(doc)
    s = HC._svc(doc, OPEN_SVC)
    for k in ("read_only", "tmpfs", "cap_drop", "security_opt", "cpus", "mem_limit", "healthcheck", "logging", "restart",
              "init", "pull_policy"):
        assert k in s, k
    assert not {"env_file", "volumes", "build", "network_mode", "expose", "privileged"} & set(s)


@pytest.mark.parametrize("fn", [
    lambda s: s.__setitem__("ports", ["8766:8766"]),
    lambda s: s.__setitem__("ports", ["0.0.0.0:8766:8766"]),
    lambda s: s.__setitem__("ports", ["127.0.0.1:8766:8766", "127.0.0.1:8765:8765"]),
    lambda s: s.__setitem__("network_mode", "host"),
    lambda s: s.__setitem__("read_only", False),
    lambda s: s.pop("cap_drop"),
    lambda s: s.pop("security_opt"),
    lambda s: s.pop("mem_limit"),
    lambda s: s.pop("healthcheck"),
    lambda s: s.__setitem__("env_file", ["x.env"]),
    lambda s: s.__setitem__("volumes", ["./backend:/app:ro"]),
    lambda s: s.__setitem__("profiles", ["mcp-http"]),
    lambda s: s["environment"].__setitem__("MCP_HTTP_AUTH", "${MCP_HTTP_AUTH:-open}"),
    lambda s: s["environment"].__setitem__("MCP_HTTP_AUTH", "access"),
    lambda s: s["environment"].__setitem__("CF_ACCESS_AUD", "${CF_ACCESS_AUD:-}"),
    lambda s: s["environment"].__setitem__("MCP_HTTP_ALLOWED_EMAILS", "${MCP_HTTP_ALLOWED_EMAILS:-}"),
    lambda s: s["environment"].__setitem__("MCP_HTTP_PUBLIC_HOST", "${MCP_HTTP_PUBLIC_HOST:-}"),
    lambda s: s["environment"].__setitem__("MASSIVE_API_KEY", "${MASSIVE_API_KEY:-}"),
], ids=["no_ip", "all_ifaces", "second_port", "host_net", "rw_root", "caps", "secopt", "mem", "health", "env_file",
        "volume", "profile", "mode_from_shell", "mode_access", "access_name", "allow_list", "full_service_host",
        "vendor_key"])
def test_NEGATIVE_a_changed_open_service_is_caught(fn):
    doc = copy.deepcopy(HC._doc())
    fn(doc["services"][OPEN_SVC])
    with pytest.raises((AssertionError, KeyError)):
        check_open_service(doc)


@pytest.mark.parametrize("value", ["open", "access", "", "none"])
def test_NEGATIVE_no_shell_variable_can_open_the_full_service_or_put_the_login_on_the_open_one(value):
    shell = shell_all(value)
    assert HC._env(HC._svc(HC._doc()))["MCP_HTTP_AUTH"] == "access"  # a literal, no ${...}
    full, open_ = rendered(HC.NAME, shell), rendered(OPEN_SVC, shell)
    assert G.load_auth_mode(full) == "access" and G.load_auth_mode(open_) == "open"
    assert "MCP_HTTP_OPEN_TOOLS" not in full
    doc = copy.deepcopy(HC._doc())                                   # the checker sees the old, shell-read form
    doc["services"][HC.NAME]["environment"]["MCP_HTTP_AUTH"] = "${MCP_HTTP_AUTH:-access}"
    assert G.load_auth_mode(rendered(HC.NAME, shell_all("open"), doc)) == "open"


def test_NEGATIVE_the_full_service_with_a_hostile_shell_reaches_no_tool_without_a_login(monkeypatch):
    shell = dict(shell_all("open"), **{k: v for k, v in access_env().items()})
    w = Wired(monkeypatch, rendered(HC.NAME, shell))
    r = send(w.guard, call("get_quote", {"symbol": SYM}))
    assert (r.status, r.json()) == (401, {"error": "jwt_missing"}) and w.app.calls == 0


def test_the_open_service_as_compose_starts_it_serves_the_three_tools_locally(monkeypatch):
    env = rendered(OPEN_SVC, {})
    assert H.port_from_env(env) == 8766 and H.port_from_env(rendered(HC.NAME, {})) == 8765
    w = Wired(monkeypatch, env)
    assert [send(w.guard, call(n, {"symbol": SYM})).status for n in OPEN_SET] == [200] * 3
    assert w.health()["public_host"] == "not_set" and w.info["tools_n"] == 3 and w.fetches == []
    # the full service's own host name never reaches it; its own variable does
    w = Wired(monkeypatch, rendered(OPEN_SVC, {"MCP_HTTP_PUBLIC_HOST": HOST}))
    assert w.kw["public_host"] == ""
    w = Wired(monkeypatch, rendered(OPEN_SVC, {"MCP_OPEN_PUBLIC_HOST": HOST}))
    assert w.kw["public_host"] == HOST and w.health()["public_host"] == "set"


# ── 10. the docs ──────────────────────────────────────────────────────────────────────────────────────────────────
OPEN_URL = "http://127.0.0.1:8766/mcp"
FULL_HOST = re.search(r"mcp\.[a-z]+\.dev", REMOTE_DOC.read_text()).group(0)


def section_12():
    remote = REMOTE_DOC.read_text()
    return remote[remote.index("## 12. Open mode (no login)"):]


def curl_calls(text):
    """[(url, {header: value}, body bytes)] of the guide's POST curl lines, read the way a shell reads them."""
    out = []
    for ln in text.splitlines():
        if ln.startswith("curl ") and "--data" in ln:
            w = shlex.split(ln)
            hs = [w[i + 1].split(": ", 1) for i, x in enumerate(w) if x == "-H"]
            out.append((next(x for x in w if x.startswith("http")), dict(hs), w[w.index("--data") + 1].encode()))
    return out


def json_blocks(text):
    return [json.loads(b) for b in re.findall(r"```json\n(.*?)```", text, re.S)]


def test_the_open_guide_matches_the_code():
    text = DOC.read_text()
    for lim in E.LIMITS_OPEN:
        assert lim in text, lim
    for word in (*OPEN_SET, *TC.OPEN_KEPT_BLOCKS, *E.STATUSES[:0], "no_data", "null_reasons", "next_cursor",
                 "Retry-After", "tight loop", "cursor_expired", "section_not_served", "age_status", "docs/mcp_remote_http.md"):
        assert word in text, word
    ex = next(b for b in json_blocks(text) if b.get("tool") == "get_quote")
    real, _ = quote(profile=T.PROFILE_OPEN)
    assert set(ex) == set(real)
    for path in (("data",), ("data", "last_trade"), ("data", "day"), ("freshness",), ("market_session",)):
        a, b = ex, real
        for k in path:
            a, b = a[k], b[k]
        assert set(a) == set(b), path
    ctx = next(b for b in json_blocks(text) if b.get("tool") == "get_ticker_context")
    assert set(ctx["data"]) == {"symbol", *TC.OPEN_KEPT_BLOCKS}
    cfg = G.GuardConfig(tool_names=OPEN_SET)                         # the limits, counted in requests
    lim = text[text.index("## 6."):text.index("## 7.")]
    for phrase in ("a burst of %d requests" % cfg.bucket_cap, "a burst of %d requests" % cfg.global_cap,
                   "%d seconds" % int(G.BODY_READ_SEC), "`body_timeout`", "/64", "one client open"):
        assert phrase in lim, phrase
    assert "burst of 20 calls" not in text and "climax_distribution.note" not in text


def test_the_guide_gives_the_local_url_first_and_a_placeholder_for_the_public_one():
    text = DOC.read_text()
    assert text.index(OPEN_URL) < text.index("https://<open-mcp-host>/mcp")
    assert FULL_HOST not in text and FULL_HOST not in section_12()   # the full service's name is not this one's
    assert not re.search(r"https?://(?!127\.0\.0\.1:8766/|<open-mcp-host>/)", text)
    conf = next(b for b in json_blocks(text) if "mcpServers" in b)
    assert conf == {"mcpServers": {"stock-info": {"type": "http", "url": OPEN_URL}}}
    py = re.search(r"```python\n(.*?)```", text, re.S).group(1)
    ast.parse(py)
    assert 'URL = "%s"' % OPEN_URL in py


def test_the_guides_curl_lines_pass_the_guard_as_written(monkeypatch):
    calls = curl_calls(DOC.read_text())
    assert [json.loads(b)["method"] for _u, _h, b in calls] == ["initialize", "tools/list", "tools/call"]
    w = Wired(monkeypatch, rendered(OPEN_SVC, {}))

    def guard_send(hs, body):
        recv, sent = HG.Recv(body), []

        async def out(m):
            sent.append(m)
        scope = {"type": "http", "method": "POST", "path": "/mcp", "query_string": b"", "client": (TUNNEL_PEER, 1),
                 "headers": [(k.lower().encode(), v.encode()) for k, v in hs.items()]}
        HG.run_bounded(w.guard(scope, recv, out))
        return HG.Resp(sent, recv).status
    for url, hs, body in calls:
        assert url == OPEN_URL and set(hs) == {"Content-Type", "Accept"}
        assert guard_send(hs, body) == 200
        # NEGATIVE: without the header curl sends its own form type
        assert guard_send(dict(hs, **{"Content-Type": "application/x-www-form-urlencoded"}), body) == 415


def test_the_operator_page_describes_two_addresses_and_starts_and_stops_only_the_open_one():
    sec = section_12()
    for phrase in ("http://127.0.0.1:8765", OPEN_URL, "`mcp-open`", "the literal `access`", "the literal `open`",
                   '"public_host":"not_set"', "<open-mcp-host>", "after hours", "get_breakout_history` serves the app's own",
                   "What was not verified"):
        assert phrase in sec, phrase
    lines = [ln.strip() for b in HC._bash_blocks(sec) for ln in b if "docker compose" in ln]
    head = ("docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml --env-file "
            "/Users/ajay/.cheetah/mcp_http.env -p cheetah-market-app --profile mcp-open ")
    verbs = []
    for ln in lines:
        assert "mcp-http" not in ln, ln                              # the full service is never touched here
        if ln.endswith("--profile mcp build mcp"):
            continue
        assert head in ln and ln.endswith(" mcp-open"), ln
        verbs.append(ln.split(head)[1])
    assert verbs == ["up -d --no-deps --no-build mcp-open", "stop mcp-open", "rm -f mcp-open",
                     "up -d --no-deps --no-build mcp-open"]
    for text in (sec, DOC.read_text()):
        assert not any(ln.lstrip().startswith("#") for b in HC._bash_blocks(text) for ln in b)


def test_the_operator_page_says_what_can_leak_before_it_is_opened():
    sec = section_12()
    for phrase in ("portfolio holdings", "HIS CALL", "MCP_HTTP_OPEN_TOOLS=get_ticker_context,get_breakout_history",
                   "`get_entry_context`", "OPEN_FIELDS", "body_timeout", "/64"):
        assert phrase in sec, phrase
    assert "so one abuser can slow the others" not in sec


IP_RE = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")


def test_NEGATIVE_no_address_and_no_email_in_the_new_docs():
    sec = section_12()
    for text in (DOC.read_text(), sec):
        assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", text)
        assert set(IP_RE.findall(text)) <= {"127.0.0.1"}
        assert "bounce" not in text.lower()
    for phrase in ("MCP_HTTP_AUTH", "MCP_HTTP_OPEN_TOOLS", "bad_auth_mode", "originRequest", "not verified",
                   "licence"):
        assert phrase in sec, phrase


# ── 11. end to end on the real server (the image stack) ───────────────────────────────────────────────────────────
try:
    import cryptography  # noqa: F401
    import jwt as _pyjwt  # noqa: F401
    import mcp  # noqa: F401
    import uvicorn  # noqa: F401
    HAVE_STACK = True
except Exception:                                                   # noqa: BLE001 — the 3.9 venv has none of these
    HAVE_STACK = False


@pytest.mark.skipif(not HAVE_STACK, reason="needs the image stack (mcp, uvicorn, PyJWT, cryptography)")
class TestEndToEnd:
    def _serve(self, env):
        from tests import mcp_rs_http_harness as X
        tools, fetch = X.CountingTools(), X.FakeFetch()
        app, info = H.app_from_env(env, fetch=fetch, tools_impl=tools)
        return X, tools, fetch, app, info

    def _rpc(self, X, srv, method, params=None, token=None):
        return X.raw(srv.port, "POST", "/mcp", body=X.rpc(method, params), headers=X.mcp_headers(token), host=HOST)

    def test_open_lists_exactly_the_open_set_and_calls_it(self):
        from mcp_rs import server as S
        X, tools, fetch, app, info = self._serve(open_env(**HIGH))
        with X.ServerThread(app) as srv:
            for token in (None, *JWTS):
                r = self._rpc(X, srv, "tools/list", token=token)
                assert r.status == 200, r.body[:300]
                listed = {t["name"]: t for t in r.json()["result"]["tools"]}
                assert sorted(listed) == sorted(OPEN_SET)
            assert listed["get_ticker_context"]["inputSchema"]["properties"]["section"]["enum"] == list(
                T.OPEN_TICKER_SECTIONS)
            for word in ("SEPA", "Gajjala", "Luk", "zones"):
                assert word not in json.dumps(listed), word
            init = self._rpc(X, srv, "initialize", X.initialize_params()).json()["result"]
            assert init["instructions"] == S.INSTRUCTIONS_OPEN
            for name in OPEN_SET:
                r = self._rpc(X, srv, "tools/call", {"name": name, "arguments": {"symbol": SYM}})
                assert r.status == 200 and r.json()["result"]["isError"] is False
            assert tools.calls == 3 and fetch.urls == []
            for name in OTHERS:
                r = self._rpc(X, srv, "tools/call", {"name": name, "arguments": {}})
                assert r.status == 400 and r.json()["error"]["message"] == "unknown_tool"
            assert tools.calls == 3
            evil = X.raw(srv.port, "POST", "/mcp", body=X.rpc("tools/list"), headers=X.mcp_headers(), host="evil.example")
            assert evil.status == 421                               # the Host check stays

    def test_with_no_public_host_only_the_local_names_pass_the_host_check(self):
        env = dict(rendered(OPEN_SVC, {}), **HIGH)
        X, tools, fetch, app, info = self._serve(env)

        def post(srv, host):
            return X.raw(srv.port, "POST", "/mcp", body=X.rpc("tools/list"), headers=X.mcp_headers(), host=host)
        with X.ServerThread(app) as srv:
            for host in ("127.0.0.1:8766", "localhost:8766"):
                r = post(srv, host)
                assert r.status == 200 and len(r.json()["result"]["tools"]) == 3, host
            for host in ("evil.example", "evil.example:8766", HOST, HOST + ":8766", "127.0.0.1.evil.example:8766",
                         "localhost.evil.example:8766", "mcp-open:8766", "host.docker.internal:8766", "0.0.0.0:8766",
                         "[::1]:8766"):
                assert post(srv, host).status == 421, host
            health = X.raw(srv.port, "GET", "/healthz", host="127.0.0.1:8766").json()
        assert health["public_host"] == "not_set" and health["configured"] is True and fetch.urls == []

    def test_the_guides_curl_lines_work_as_written_and_what_each_header_is_for(self):
        X, tools, _f, app, _i = self._serve(dict(rendered(OPEN_SVC, {}), **HIGH))
        with X.ServerThread(app) as srv:
            def post(hs, body):
                return X.raw(srv.port, "POST", "/mcp", body=body, headers=list(hs.items()), host="127.0.0.1:8766")
            got = []
            for _url, hs, body in curl_calls(DOC.read_text()):
                r = post(hs, body)
                assert r.status == 200, r.body[:300]
                got.append(r.json()["result"])
                assert post({"Accept": hs["Accept"]}, body).status == 415
                assert post({"Content-Type": hs["Content-Type"], "Accept": "text/html"}, body).status == 406
        assert got[0]["protocolVersion"] == "2025-11-25" and len(got[1]["tools"]) == 3
        assert got[2]["isError"] is False and "structuredContent" in got[2] and tools.calls == 1

    def test_the_guides_python_client_works_as_written(self, capsys):
        py = re.search(r"```python\n(.*?)```", DOC.read_text(), re.S).group(1)
        X, tools, _f, app, _i = self._serve(rendered(OPEN_SVC, {}))
        tools_seen = []
        with X.ServerThread(app) as srv:
            src = py.replace(OPEN_URL, srv.url + "/mcp").replace(
                'print(reply["status"], reply["data"])', "seen.append(result.is_error)")
            assert src.count("seen.append") == 1
            exec(compile(src, "guide", "exec"), {"seen": tools_seen})
        assert tools_seen == [False] and tools.calls == 1 and "get_quote" in capsys.readouterr().out

    def test_the_server_itself_refuses_a_tool_outside_the_open_set(self):
        import anyio
        from mcp_rs import server as S
        from tests import mcp_rs_http_harness as X
        tools = X.CountingTools()
        srv = S.build_server(tools_impl=tools, open_tools=OPEN_SET)
        for name in OTHERS:
            try:
                res = anyio.run(srv.call_tool, name, {})
            except Exception:                                       # noqa: BLE001 — the SDK's unknown-tool answer
                continue
            assert res.is_error
        assert tools.calls == 0
        assert not anyio.run(srv.call_tool, "get_quote", {"symbol": SYM}).is_error and tools.calls == 1

    def test_the_real_client_works_without_a_login(self):
        import asyncio
        from mcp import Client
        from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
        X, tools, _f, app, _i = self._serve(open_env(**HIGH))

        async def go(url):
            async with create_mcp_http_client(headers={"Host": HOST}) as hc:
                async with Client(streamable_http_client(url + "/mcp", http_client=hc)) as c:
                    return await c.list_tools(), await c.call_tool("get_quote", {"symbol": SYM})
        with X.ServerThread(app) as srv:
            listed, called = asyncio.run(go(srv.url))
        assert sorted(t.name for t in listed.tools) == sorted(OPEN_SET) and not called.is_error and tools.calls == 1

    def test_access_mode_still_needs_a_jwt_and_lists_ten(self):
        from tests import mcp_rs_http_harness as X0
        X, tools, fetch, app, info = self._serve(X0.env(**X0.HIGH_LIMITS))
        with X.ServerThread(app) as srv:
            def post(token):
                return X.raw(srv.port, "POST", "/mcp", body=X.rpc("tools/list"), headers=X.mcp_headers(token))
            assert post(None).status == 401
            assert post(X.mint(X.claims(email="slot-9@example.invalid"))).status == 403
            assert len(post(X.mint()).json()["result"]["tools"]) == 10

    @pytest.mark.parametrize("sent", [16, 60])
    def test_NEGATIVE_unfinished_bodies_from_one_address_do_not_keep_the_others_out(self, monkeypatch, sent):
        """F4 on real sockets, default limits: 16 fill uvicorn's `limit_concurrency`; 60 also pass the own bucket."""
        import socket
        import time
        monkeypatch.setattr(G, "BODY_READ_SEC", 0.5)
        X, tools, _f, app, _i = self._serve(open_env())
        head = ("POST /mcp HTTP/1.1\r\nHost: %s\r\nCf-Connecting-Ip: %s\r\nContent-Type: application/json\r\n"
                "Content-Length: 100\r\n\r\n{" % (HOST, ADDR_A)).encode()
        socks = []
        try:
            with X.ServerThread(app) as srv:
                for _ in range(sent):
                    c = socket.create_connection(("127.0.0.1", srv.port))
                    c.sendall(head)
                    socks.append(c)
                    time.sleep(0.02)
                time.sleep(1.0)
                r = X.raw(srv.port, "POST", "/mcp", body=X.rpc("tools/list"), host=HOST,
                          headers=X.mcp_headers(None, extra=[("Cf-Connecting-Ip", ADDR_B)]))
                assert r.status == 200, r.body[:200]
        finally:
            for c in socks:
                c.close()

    def test_NEGATIVE_a_wrong_mode_serves_503_only(self):
        X, tools, fetch, app, info = self._serve(open_env(MCP_HTTP_AUTH="Open"))
        with X.ServerThread(app) as srv:
            r = self._rpc(X, srv, "tools/list")
            assert (r.status, r.json()) == (503, {"error": "bad_auth_mode"})
        assert tools.calls == 0 and fetch.urls == []
