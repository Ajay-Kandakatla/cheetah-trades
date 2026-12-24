"""🔌 Remote MCP — the Cloudflare Access JWT verifier at the origin (BUILD SPEC mcp-http 2026-12-24 §3, WP-2).

Two parts:
- PURE (3.9 venv): `load_config`, `load_public_host`, `load_allowed_origins`, `judge_claims`, `CertCache` with a fake
  fetch and the `key_from_jwk` seam patched, the default fetcher with urllib handlers swapped (no network), and the
  Verifier's header / alg / kid steps (they refuse before any crypto).
- CRYPTO (runs in the image; `unittest.SkipTest` without PyJWT + cryptography): a real RSA key pair, a JWKS served
  through the fake fetch, tokens signed with PyJWT, the full `Verifier` path including the `except` order (C6).
"""
from __future__ import annotations

import base64
import email.message
import hashlib
import hmac
import io
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
import urllib.response

import pytest

from mcp_rs import access_jwt as A

TEAM = "pounce.cloudflareaccess.com"
ISS = "https://" + TEAM
AUD = "0123456789abcdef" * 4
EMAIL = "owner@example.com"
SVC = "abc123.access"
NOW = 1_700_000_000.0


def env(**kw):
    base = {"CF_ACCESS_TEAM_DOMAIN": TEAM, "CF_ACCESS_AUD": AUD, "MCP_HTTP_ALLOWED_EMAILS": EMAIL,
            "MCP_HTTP_ALLOWED_SVC_IDS": SVC}
    base.update(kw)
    return {k: v for k, v in base.items() if v is not None}


def cfg(**kw):
    c = A.load_config(env(**kw))
    assert c is not None
    return c


def claims(**kw):
    c = {"aud": [AUD], "iss": ISS, "exp": NOW + 600, "iat": NOW - 10, "nbf": NOW - 10, "type": "app",
         "sub": "user-sub-1", "email": EMAIL}
    c.update(kw)
    return {k: v for k, v in c.items() if v is not _DROP}


_DROP = object()


def refusal(fn, *a):
    with pytest.raises(A.Refusal) as ei:
        fn(*a)
    return ei.value


# ── config (§3.1, C7) ─────────────────────────────────────────────────────────────────────────────────────────────
def test_a_good_config_loads_and_builds_the_issuer_and_certs_url():
    c = cfg(MCP_HTTP_ALLOWED_EMAILS=" Owner@Example.com , ,second@x.dev,", MCP_HTTP_JWT_LEEWAY_SEC=None)
    assert c.team_domain == TEAM and c.issuer == ISS
    assert c.certs_url == ISS + "/cdn-cgi/access/certs"
    assert c.aud == AUD
    assert c.allowed_emails == frozenset({"owner@example.com", "second@x.dev"})
    assert c.allowed_svc_ids == frozenset({SVC})
    assert c.leeway == 30


@pytest.mark.parametrize("team", ["evil.com", "x.cloudflareaccess.com.evil.com", "http://x.cloudflareaccess.com",
                                  "https://x.cloudflareaccess.com", "", "   ", ".cloudflareaccess.com",
                                  "x.cloudflareaccess.com\nevil", "x.cloudflareaccess.com/", "-x.cloudflareaccess.com"])
def test_NEGATIVE_a_bad_team_domain_gives_none(team):
    assert A.load_config(env(CF_ACCESS_TEAM_DOMAIN=team)) is None


def test_NEGATIVE_a_missing_team_domain_or_aud_gives_none():
    assert A.load_config(env(CF_ACCESS_TEAM_DOMAIN=None)) is None
    assert A.load_config(env(CF_ACCESS_AUD=None)) is None
    assert A.load_config({}) is None


@pytest.mark.parametrize("aud", ["", "abc", "g" * 64, "0" * 63, "0" * 65, AUD.upper(), AUD + "\nx", AUD[:32] + " " +
                                 AUD[33:], "*"])
def test_NEGATIVE_a_bad_aud_gives_none(aud):
    assert A.load_config(env(CF_ACCESS_AUD=aud)) is None


@pytest.mark.parametrize("raw", ["x.cloudflareaccess.com\n", " x.cloudflareaccess.com ", "X.CloudflareAccess.com"])
def test_the_team_domain_is_stripped_and_lowercased(raw):
    c = cfg(CF_ACCESS_TEAM_DOMAIN=raw)
    assert c.team_domain == "x.cloudflareaccess.com"
    assert c.issuer == "https://x.cloudflareaccess.com"
    assert not any(ch.isspace() for ch in c.issuer + c.certs_url)


@pytest.mark.parametrize("raw", [AUD + "\n", " " + AUD + " ", "\t" + AUD])
def test_the_aud_is_stripped(raw):
    assert cfg(CF_ACCESS_AUD=raw).aud == AUD


@pytest.mark.parametrize("raw, want", [("0", 0), ("15", 15), ("60", 60), ("61", 60), ("-5", 0), ("999", 60),
                                       ("abc", 30), ("2.5", 30), ("", 30), (" 20 ", 20)])
def test_the_leeway_defaults_and_clamps(raw, want):
    assert cfg(MCP_HTTP_JWT_LEEWAY_SEC=raw).leeway == want


def test_NEGATIVE_empty_allow_lists_load_as_empty():
    c = cfg(MCP_HTTP_ALLOWED_EMAILS=" , ,", MCP_HTTP_ALLOWED_SVC_IDS="")
    assert c.allowed_emails == frozenset() and c.allowed_svc_ids == frozenset()


def test_the_config_repr_shows_no_email_or_service_id():
    r = repr(cfg())
    assert EMAIL not in r and SVC not in r


def test_load_config_reads_os_environ_by_default(monkeypatch):
    for k, v in env().items():
        monkeypatch.setenv(k, v)
    assert A.load_config().aud == AUD
    monkeypatch.setenv("CF_ACCESS_AUD", "nope")
    assert A.load_config() is None


# ── public host / origins (§2.8, C16, C3) ─────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw", ["mcp.ajaykandakatla.dev", " MCP.ajaykandakatla.dev\n"])
def test_public_host_is_kept(raw):
    assert A.load_public_host({"MCP_HTTP_PUBLIC_HOST": raw}) == "mcp.ajaykandakatla.dev"


@pytest.mark.parametrize("raw", ["*", "mcp.x.dev:443", "https://mcp.x.dev", "mcp", "", "mcp.x.dev/", "mcp.x.dev\nevil",
                                 "*.x.dev", "mcp x.dev"])
def test_NEGATIVE_a_bad_public_host_gives_empty(raw):
    assert A.load_public_host({"MCP_HTTP_PUBLIC_HOST": raw}) == ""


def test_NEGATIVE_a_missing_public_host_gives_empty():
    assert A.load_public_host({}) == ""


def test_allowed_origins_keep_https_hosts_and_drop_the_rest():
    raw = ("https://claude.ai, https://x.dev:8443,*,http://claude.ai,moz-extension://*,https://claude.ai/path,"
           "https://*.claude.ai, HTTPS://Chatgpt.com ,https://claude.ai,https://x.dev:99999,https://x.dev:0,")
    assert A.load_allowed_origins({"MCP_HTTP_ALLOWED_ORIGINS": raw}) == (
        "https://claude.ai", "https://x.dev:8443", "https://chatgpt.com")


@pytest.mark.parametrize("raw", ["*", "http://claude.ai", "moz-extension://*", "https://claude.ai/path",
                                 "https://*.claude.ai", "", "null", "https://claude.ai/"])
def test_NEGATIVE_each_bad_origin_is_dropped(raw):
    assert A.load_allowed_origins({"MCP_HTTP_ALLOWED_ORIGINS": raw}) == ()


# ── judge_claims (§3.2 step 5) ────────────────────────────────────────────────────────────────────────────────────
def test_a_good_user_is_a_user_principal_keyed_by_sub():
    p = A.judge_claims(claims(), cfg(), NOW)
    assert p == A.Principal("user", A.h10("user-sub-1"))
    assert p.ref == hashlib.sha256(b"user-sub-1").hexdigest()[:10]


def test_aud_as_a_plain_string_is_accepted():
    assert A.judge_claims(claims(aud=AUD), cfg(), NOW).kind == "user"


def test_a_user_without_sub_is_keyed_by_email():
    assert A.judge_claims(claims(sub=_DROP), cfg(), NOW).ref == A.h10(EMAIL)


@pytest.mark.parametrize("aud", ["f" * 64, ["f" * 64], [], [AUD.upper()], None, 5, {"aud": AUD}, [[AUD]], _DROP])
def test_NEGATIVE_bad_aud_gives_jwt_bad_aud(aud):
    r = refusal(A.judge_claims, claims(aud=aud), cfg(), NOW)
    assert (r.code, r.http_status) == ("jwt_bad_aud", 403)


@pytest.mark.parametrize("iss", ["https://other.cloudflareaccess.com", ISS + "/", "http://" + TEAM, TEAM, "", None,
                                 [ISS], _DROP])
def test_NEGATIVE_wrong_issuer_gives_jwt_bad_iss(iss):
    r = refusal(A.judge_claims, claims(iss=iss), cfg(), NOW)
    assert (r.code, r.http_status) == ("jwt_bad_iss", 403)


def test_NEGATIVE_expired_past_the_leeway_gives_jwt_expired_and_inside_is_ok():
    c = cfg()
    r = refusal(A.judge_claims, claims(exp=NOW - 31), c, NOW)
    assert (r.code, r.http_status) == ("jwt_expired", 401)
    assert refusal(A.judge_claims, claims(exp=NOW - 30), c, NOW).code == "jwt_expired"
    assert A.judge_claims(claims(exp=NOW - 29), c, NOW).kind == "user"
    assert refusal(A.judge_claims, claims(exp=NOW - 1), cfg(MCP_HTTP_JWT_LEEWAY_SEC="0"), NOW).code == "jwt_expired"


def test_NEGATIVE_nbf_in_the_future_past_the_leeway_gives_jwt_not_yet_valid():
    c = cfg()
    r = refusal(A.judge_claims, claims(nbf=NOW + 31), c, NOW)
    assert (r.code, r.http_status) == ("jwt_not_yet_valid", 403)
    assert A.judge_claims(claims(nbf=NOW + 30), c, NOW).kind == "user"
    assert A.judge_claims(claims(nbf=_DROP), c, NOW).kind == "user"


def test_NEGATIVE_iat_in_the_future_past_the_leeway_gives_jwt_not_yet_valid():
    c = cfg()
    assert refusal(A.judge_claims, claims(iat=NOW + 120), c, NOW).code == "jwt_not_yet_valid"
    assert refusal(A.judge_claims, claims(iat=NOW + 31), c, NOW).code == "jwt_not_yet_valid"
    assert A.judge_claims(claims(iat=NOW + 30), c, NOW).kind == "user"


@pytest.mark.parametrize("field", ["iat", "exp", "nbf"])
@pytest.mark.parametrize("bad", [str(int(NOW)), True, False, None, float("nan"), float("inf"), [1]])
def test_NEGATIVE_non_numeric_time_claims_give_jwt_malformed(field, bad):
    r = refusal(A.judge_claims, claims(**{field: bad}), cfg(), NOW)
    assert (r.code, r.http_status) == ("jwt_malformed", 401)


@pytest.mark.parametrize("field", ["iat", "exp"])
def test_NEGATIVE_a_missing_exp_or_iat_gives_jwt_malformed(field):
    assert refusal(A.judge_claims, claims(**{field: _DROP}), cfg(), NOW).code == "jwt_malformed"


@pytest.mark.parametrize("typ", ["org", "APP", "", None, _DROP, ["app"]])
def test_NEGATIVE_type_other_than_app_gives_jwt_type(typ):
    r = refusal(A.judge_claims, claims(type=typ), cfg(), NOW)
    assert (r.code, r.http_status) == ("jwt_type", 403)


@pytest.mark.parametrize("em", ["stranger@example.com", "", "ownerexample.com", None, _DROP, ["owner@example.com"],
                                "owner@example.com.evil"])
def test_NEGATIVE_an_unlisted_empty_or_bad_email_gives_principal_not_allowed(em):
    r = refusal(A.judge_claims, claims(email=em), cfg(), NOW)
    assert (r.code, r.http_status) == ("principal_not_allowed", 403)


def test_the_email_match_is_case_insensitive():
    assert A.judge_claims(claims(email="OWNER@Example.COM"), cfg(), NOW).kind == "user"
    assert A.judge_claims(claims(email="owner@example.com"), cfg(MCP_HTTP_ALLOWED_EMAILS="Owner@EXAMPLE.com"),
                          NOW).kind == "user"


def test_NEGATIVE_an_empty_email_allow_list_lets_no_human_pass():
    assert refusal(A.judge_claims, claims(), cfg(MCP_HTTP_ALLOWED_EMAILS=""), NOW).code == "principal_not_allowed"


def test_a_service_token_with_an_allowed_common_name_is_svc():
    p = A.judge_claims(claims(sub="", email=_DROP, common_name=SVC), cfg(), NOW)
    assert p == A.Principal("svc", A.h10(SVC))


def test_NEGATIVE_an_unlisted_common_name_gives_principal_not_allowed_even_with_an_allowed_email():
    assert refusal(A.judge_claims, claims(sub="", email=_DROP, common_name="other.access"), cfg(),
                   NOW).code == "principal_not_allowed"
    assert refusal(A.judge_claims, claims(sub="", common_name="other.access"), cfg(),
                   NOW).code == "principal_not_allowed"


def test_NEGATIVE_the_service_id_match_is_exact_not_case_folded_or_prefixed():
    for cn in (SVC.upper(), SVC + "x", SVC[:-1], " " + SVC):
        assert refusal(A.judge_claims, claims(sub="", email=_DROP, common_name=cn), cfg(),
                       NOW).code == "principal_not_allowed"


def test_NEGATIVE_sub_empty_with_empty_common_name_and_no_email_gives_principal_not_allowed():
    for cn in ("", None, _DROP, 7):
        assert refusal(A.judge_claims, claims(sub="", email=_DROP, common_name=cn), cfg(),
                       NOW).code == "principal_not_allowed"


def test_NEGATIVE_an_empty_svc_allow_list_lets_no_service_token_pass():
    assert refusal(A.judge_claims, claims(sub="", email=_DROP, common_name=SVC), cfg(MCP_HTTP_ALLOWED_SVC_IDS=""),
                   NOW).code == "principal_not_allowed"


def test_NEGATIVE_a_non_ascii_common_name_is_refused_not_a_type_error():
    r = refusal(A.judge_claims, claims(sub="", email=_DROP, common_name="é-client"), cfg(), NOW)
    assert (r.code, r.http_status) == ("principal_not_allowed", 403)
    p = A.judge_claims(claims(sub="", email=_DROP, common_name="é-client"), cfg(MCP_HTTP_ALLOWED_SVC_IDS="é-client"),
                       NOW)
    assert p.kind == "svc"


def test_NEGATIVE_a_non_string_sub_gives_jwt_malformed():
    assert refusal(A.judge_claims, claims(sub=123), cfg(), NOW).code == "jwt_malformed"


def test_NEGATIVE_claims_that_are_not_a_dict_give_jwt_malformed():
    assert refusal(A.judge_claims, [claims()], cfg(), NOW).code == "jwt_malformed"


def test_principal_repr_holds_no_email_or_id():
    p = A.judge_claims(claims(), cfg(), NOW)
    s = repr(p) + str(p)
    assert EMAIL not in s and "user-sub-1" not in s and p.ref in s
    q = A.judge_claims(claims(sub="", email=_DROP, common_name=SVC), cfg(), NOW)
    assert SVC not in repr(q)


def test_refusal_status_map():
    for code in ("jwt_missing", "jwt_malformed", "jwt_expired"):
        assert A.Refusal(code).http_status == 401
    for code in ("certs_unavailable", "not_configured"):
        assert A.Refusal(code).http_status == 503
    for code in ("jwt_alg", "jwt_kid_unknown", "jwt_signature", "jwt_bad_aud", "jwt_bad_iss", "jwt_not_yet_valid",
                 "jwt_type", "principal_not_allowed"):
        assert A.Refusal(code).http_status == 403
    r = A.Refusal("jwt_missing", 401)
    assert (r.code, r.http_status, str(r)) == ("jwt_missing", 401, "jwt_missing")


# ── CertCache (pure; key_from_jwk seam patched) ───────────────────────────────────────────────────────────────────
class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t


def jwk(kid, **kw):
    d = {"kty": "RSA", "kid": kid, "n": "n-" + kid, "e": "AQAB", "use": "sig", "alg": "RS256"}
    d.update(kw)
    return {k: v for k, v in d.items() if v is not _DROP}


def jwks(*keys):
    return json.dumps({"keys": list(keys)}).encode()


class Fetch:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        r = self.responses[0] if len(self.responses) == 1 else self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture
def fake_keys(monkeypatch):
    monkeypatch.setattr(A, "key_from_jwk", lambda j: ("KEY", j["kid"], j["n"]))


def test_cert_cache_uses_the_certs_url_and_serves_a_key(fake_keys):
    c = cfg()
    f = Fetch(jwks(jwk("A")))
    cc = A.CertCache(c, fetch=f, clock=Clock())
    assert cc.key("A") == ("KEY", "A", "n-A")
    assert f.urls == [c.certs_url]


def test_cert_cache_refetches_after_the_ttl(fake_keys):
    clk = Clock()
    f = Fetch(jwks(jwk("A")), jwks(jwk("A", n="new")))
    cc = A.CertCache(cfg(), fetch=f, clock=clk)
    assert cc.key("A")[2] == "n-A"
    clk.t += 3599
    assert cc.key("A")[2] == "n-A" and len(f.urls) == 1
    clk.t += 1
    assert cc.key("A")[2] == "new" and len(f.urls) == 2


def test_NEGATIVE_an_unknown_kid_refetches_once_then_only_after_60s(fake_keys):
    clk = Clock()
    f = Fetch(jwks(jwk("A")))
    cc = A.CertCache(cfg(), fetch=f, clock=clk)
    cc.key("A")
    clk.t += 1
    r = refusal(cc.key, "X")
    assert (r.code, r.http_status) == ("jwt_kid_unknown", 403)
    assert len(f.urls) == 2
    clk.t += 30
    assert refusal(cc.key, "X").code == "jwt_kid_unknown" and len(f.urls) == 2
    clk.t += 30
    assert refusal(cc.key, "X").code == "jwt_kid_unknown" and len(f.urls) == 3


def test_an_unknown_kid_on_a_cold_cache_fetches_once_only(fake_keys):
    f = Fetch(jwks(jwk("A")))
    cc = A.CertCache(cfg(), fetch=f, clock=Clock())
    assert refusal(cc.key, "X").code == "jwt_kid_unknown"
    assert len(f.urls) == 1


def test_key_rotation_a_new_kid_is_fetched(fake_keys):
    clk = Clock()
    f = Fetch(jwks(jwk("A")), jwks(jwk("A"), jwk("B")))
    cc = A.CertCache(cfg(), fetch=f, clock=clk)
    cc.key("A")
    assert cc.key("B")[1] == "B" and len(f.urls) == 2


def test_NEGATIVE_a_fetch_failure_with_no_cache_gives_certs_unavailable(fake_keys):
    f = Fetch(OSError("down"))
    cc = A.CertCache(cfg(), fetch=f, clock=Clock())
    r = refusal(cc.key, "A")
    assert (r.code, r.http_status) == ("certs_unavailable", 503)
    assert not cc.has_keys()


def test_NEGATIVE_a_failure_with_a_cache_serves_stale_until_ttl_plus_grace(fake_keys):
    clk = Clock()
    f = Fetch(jwks(jwk("A")), OSError("down"))
    cc = A.CertCache(cfg(), fetch=f, clock=clk)
    cc.key("A")
    clk.t = NOW + 3600
    assert cc.key("A")[1] == "A"
    assert cc.has_keys()
    clk.t = NOW + 3600 + 86400 - 1
    assert cc.key("A")[1] == "A"
    clk.t = NOW + 3600 + 86400
    assert refusal(cc.key, "A").code == "certs_unavailable"
    assert not cc.has_keys()


def test_a_failed_refresh_is_not_retried_inside_60s(fake_keys):
    clk = Clock()
    f = Fetch(jwks(jwk("A")), OSError("down"), OSError("down"), jwks(jwk("A", n="new")))
    cc = A.CertCache(cfg(), fetch=f, clock=clk)
    cc.key("A")
    clk.t = NOW + 3600
    cc.key("A")
    n = len(f.urls)
    clk.t += 59
    cc.key("A")
    assert len(f.urls) == n
    clk.t += 1
    cc.key("A")
    assert len(f.urls) == n + 1


@pytest.mark.parametrize("body", [b"x" * (64 * 1024 + 1), jwks(jwk("A"), {"pad": "x" * (64 * 1024)})])
def test_NEGATIVE_a_response_over_64kb_is_refused(fake_keys, body):
    cc = A.CertCache(cfg(), fetch=Fetch(body), clock=Clock())
    assert refusal(cc.key, "A").code == "certs_unavailable"


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{"keys": {}}', b'{"nokeys": []}', b"", b'{"keys": []}',
                                  "\u00ff".encode("latin-1")])
def test_NEGATIVE_a_bad_document_is_a_fetch_failure(fake_keys, body):
    cc = A.CertCache(cfg(), fetch=Fetch(body), clock=Clock())
    assert refusal(cc.key, "A").code == "certs_unavailable"


def test_NEGATIVE_non_rsa_keys_and_keys_without_a_kid_are_skipped(fake_keys):
    no_kid = {k: v for k, v in jwk("Z").items() if k != "kid"}
    int_kid = dict(jwk("N"), kid=5)
    body = jwks(jwk("EC1", kty="EC"), jwk("", n="nokid"), no_kid, jwk("OCT", kty="oct"), "notadict", int_kid,
                jwk("A"))
    cc = A.CertCache(cfg(), fetch=Fetch(body), clock=Clock())
    assert cc.key("A")[1] == "A"
    for kid in ("EC1", "OCT", "Z", ""):
        assert refusal(cc.key, kid).code in ("jwt_kid_unknown",)


def test_NEGATIVE_jwk_use_enc_or_alg_rs512_is_skipped_and_bare_is_kept(fake_keys):
    body = jwks(jwk("ENC", use="enc"), jwk("R512", alg="RS512"), jwk("NONE", alg="none"),
                jwk("BARE", use=_DROP, alg=_DROP), jwk("SIG"))
    clk = Clock()
    cc = A.CertCache(cfg(), fetch=Fetch(body), clock=clk)
    assert cc.key("BARE")[1] == "BARE" and cc.key("SIG")[1] == "SIG"
    for kid in ("ENC", "R512", "NONE"):
        clk.t += 61
        assert refusal(cc.key, kid).code == "jwt_kid_unknown"


def test_NEGATIVE_a_key_the_crypto_seam_rejects_is_skipped(monkeypatch):
    def seam(j):
        if j["kid"] == "BAD":
            raise ValueError("bad modulus")
        return ("KEY", j["kid"])
    monkeypatch.setattr(A, "key_from_jwk", seam)
    cc = A.CertCache(cfg(), fetch=Fetch(jwks(jwk("BAD"), jwk("A"))), clock=Clock())
    assert cc.key("A") == ("KEY", "A")
    assert refusal(cc.key, "BAD").code == "jwt_kid_unknown"


def test_two_threads_missing_the_same_kid_cause_one_fetch(fake_keys):
    clk = Clock()
    entered, release = threading.Event(), threading.Event()
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) == 1:
            return jwks(jwk("A"))
        entered.set()
        assert release.wait(5)
        return jwks(jwk("A"), jwk("B"))

    cc = A.CertCache(cfg(), fetch=fetch, clock=clk)
    cc.key("A")
    clk.t += 1
    got = []
    t1 = threading.Thread(target=lambda: got.append(cc.key("B")))
    t2 = threading.Thread(target=lambda: got.append(cc.key("B")))
    t1.start()
    assert entered.wait(5)
    t2.start()
    time.sleep(0.05)
    release.set()
    t1.join(5)
    t2.join(5)
    assert len(calls) == 2
    assert [g[1] for g in got] == ["B", "B"]


def test_has_keys_and_prewarm(fake_keys):
    good = A.CertCache(cfg(), fetch=Fetch(jwks(jwk("A"))), clock=Clock())
    assert good.has_keys() is False
    assert good.prewarm() is None
    assert good.has_keys() is True


def test_NEGATIVE_prewarm_returns_the_code_and_never_raises(fake_keys):
    bad = A.CertCache(cfg(), fetch=Fetch(RuntimeError("boom")), clock=Clock())
    assert bad.prewarm() == "certs_unavailable"
    assert bad.has_keys() is False

    def explode():
        raise RuntimeError("clock")
    worse = A.CertCache(cfg(), fetch=Fetch(jwks(jwk("A"))), clock=explode)
    assert worse.prewarm() == "certs_unavailable"


def test_has_keys_does_not_wait_on_a_fetch_in_progress(fake_keys):
    entered, release = threading.Event(), threading.Event()

    def fetch(url):
        entered.set()
        release.wait(5)
        return jwks(jwk("A"))
    cc = A.CertCache(cfg(), fetch=fetch, clock=Clock())
    t = threading.Thread(target=cc.prewarm)
    t.start()
    assert entered.wait(5)
    t0 = time.monotonic()
    assert cc.has_keys() is False
    assert time.monotonic() - t0 < 1.0
    release.set()
    t.join(5)
    assert cc.has_keys() is True


# ── the default fetcher (urllib handlers swapped; no network) ─────────────────────────────────────────────────────
class FakeHTTPS(urllib.request.HTTPSHandler):
    def __init__(self, plan):
        super().__init__()
        self.plan = plan
        self.seen = []
        self.hosts = []

    def https_open(self, req):
        self.seen.append(req.full_url)
        self.hosts.append(req.host)
        code, body, hdrs = self.plan[req.full_url]
        m = email.message.Message()
        for k, v in hdrs.items():
            m[k] = v
        resp = urllib.response.addinfourl(io.BytesIO(body), m, req.full_url, code)
        resp.msg = "x"
        return resp


def test_the_default_opener_has_no_proxy_even_with_https_proxy_set(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setenv("https_proxy", "http://proxy.invalid:3128")
    monkeypatch.setenv("ALL_PROXY", "http://proxy.invalid:3128")
    control = urllib.request.build_opener()
    assert any(isinstance(h, urllib.request.ProxyHandler) and h.proxies for h in control.handlers)
    op = A.build_opener()
    assert not any(isinstance(h, urllib.request.ProxyHandler) and h.proxies for h in op.handlers)
    assert not any(hasattr(h, "https_open") and isinstance(h, urllib.request.ProxyHandler) for h in op.handlers)
    url = ISS + "/cdn-cgi/access/certs"
    fake = FakeHTTPS({url: (200, b"{}", {})})
    A.default_fetch(url, opener=A.build_opener(fake))
    assert fake.seen == [url] and fake.hosts == [TEAM]
    assert any(isinstance(h, A._NoRedirect) for h in op.handlers)
    assert not any(type(h) is urllib.request.HTTPRedirectHandler for h in op.handlers)


def test_the_default_fetch_returns_the_body_on_200():
    url = ISS + "/cdn-cgi/access/certs"
    h = FakeHTTPS({url: (200, b'{"keys": []}', {})})
    assert A.default_fetch(url, opener=A.build_opener(h)) == b'{"keys": []}'
    assert h.seen == [url]


def test_NEGATIVE_a_302_is_a_fetch_failure_and_is_not_followed():
    url = ISS + "/cdn-cgi/access/certs"
    other = "https://evil.example/certs"
    h = FakeHTTPS({url: (302, b"", {"Location": other}), other: (200, jwks(jwk("A")), {})})
    with pytest.raises(urllib.error.HTTPError):
        A.default_fetch(url, opener=A.build_opener(h))
    assert h.seen == [url]


def test_NEGATIVE_the_default_fetch_refuses_an_oversized_body_and_non_https():
    url = ISS + "/cdn-cgi/access/certs"
    h = FakeHTTPS({url: (200, b"x" * (64 * 1024 + 1), {})})
    with pytest.raises(ValueError):
        A.default_fetch(url, opener=A.build_opener(h))
    with pytest.raises(ValueError):
        A.default_fetch("http://" + TEAM + "/cdn-cgi/access/certs", opener=A.build_opener(h))


def test_NEGATIVE_a_500_is_a_fetch_failure():
    url = ISS + "/cdn-cgi/access/certs"
    h = FakeHTTPS({url: (500, b"{}", {})})
    with pytest.raises(urllib.error.HTTPError):
        A.default_fetch(url, opener=A.build_opener(h))


def test_a_cert_cache_without_a_fetch_uses_the_default_fetcher():
    assert A.CertCache(cfg())._fetch is A.default_fetch


# ── Verifier steps before any crypto (pure) ───────────────────────────────────────────────────────────────────────
def b64(d) -> str:
    raw = d if isinstance(d, bytes) else json.dumps(d).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def raw_token(header, payload=None, sig=b"") -> str:
    return b64(header) + "." + b64(payload or claims()) + "." + (base64.urlsafe_b64encode(sig).rstrip(b"=").decode())


def hdrs(token=None, *extra):
    out = [(b"host", b"mcp.example.dev"), (b"content-type", b"application/json")]
    if token is not None:
        out.append((A.HEADER_NAME, token.encode() if isinstance(token, str) else token))
    out.extend(extra)
    return out


@pytest.fixture
def pure_verifier(fake_keys):
    c = cfg()
    f = Fetch(jwks(jwk("kid-1")))
    return A.Verifier(c, A.CertCache(c, fetch=f, clock=Clock())), f


def test_NEGATIVE_a_verifier_without_config_is_not_configured():
    r = refusal(A.Verifier(None), hdrs(raw_token({"alg": "RS256", "kid": "k"})))
    assert (r.code, r.http_status) == ("not_configured", 503)


@pytest.mark.parametrize("headers", [
    [], None, [(b"cookie", b"CF_Authorization=" + raw_token({"alg": "RS256", "kid": "kid-1"}).encode())],
    [(b"authorization", b"Bearer " + raw_token({"alg": "RS256", "kid": "kid-1"}).encode())],
    [(A.HEADER_NAME, b"")], [(A.HEADER_NAME, b"   ")], [(b"cf-access-jwt", b"a.b.c")]])
def test_NEGATIVE_no_assertion_header_gives_jwt_missing(pure_verifier, headers):
    v, f = pure_verifier
    r = refusal(v, headers)
    assert (r.code, r.http_status) == ("jwt_missing", 401)
    assert f.urls == []


@pytest.mark.parametrize("tok", ["x" * 8193, "a.b", "abc", "a.b.c.d", "a..c", ".b.c", "a.b+c.d", "a.b.c=", "a b.c.d",
                                 "é.b.c"])
def test_NEGATIVE_a_long_or_misshapen_token_gives_jwt_malformed(pure_verifier, tok):
    v, f = pure_verifier
    r = refusal(v, hdrs(tok.encode("utf-8")))
    assert (r.code, r.http_status) == ("jwt_malformed", 401)
    assert f.urls == []


def test_NEGATIVE_two_assertion_headers_give_jwt_malformed(pure_verifier):
    v, f = pure_verifier
    t = raw_token({"alg": "RS256", "kid": "kid-1"})
    r = refusal(v, hdrs(t, (A.HEADER_NAME, t.encode())))
    assert (r.code, r.http_status) == ("jwt_malformed", 401)
    assert refusal(v, hdrs(t, (b"Cf-Access-Jwt-Assertion", t.encode()))).code == "jwt_malformed"
    assert f.urls == []


@pytest.mark.parametrize("header", [{"alg": "none", "kid": "kid-1"}, {"alg": "HS256", "kid": "kid-1"},
                                    {"alg": "RS512", "kid": "kid-1"}, {"alg": "rs256", "kid": "kid-1"},
                                    {"alg": "ES256", "kid": "kid-1"}, {"kid": "kid-1"}, {"alg": ["RS256"]}])
def test_NEGATIVE_any_alg_but_rs256_gives_jwt_alg_before_the_key_lookup(pure_verifier, header):
    v, f = pure_verifier
    r = refusal(v, hdrs(raw_token(header, sig=b"sig")))
    assert (r.code, r.http_status) == ("jwt_alg", 403)
    assert f.urls == []


@pytest.mark.parametrize("header", [{"alg": "RS256"}, {"alg": "RS256", "kid": ""}, {"alg": "RS256", "kid": 7},
                                    [1, 2], b"not json", "a string"])
def test_NEGATIVE_a_bad_header_or_kid_gives_jwt_malformed(pure_verifier, header):
    v, _ = pure_verifier
    if isinstance(header, bytes):
        tok = b64(header) + "." + b64(claims()) + ".c2ln"
    else:
        tok = raw_token(header, sig=b"sig")
    assert refusal(v, hdrs(tok)).code == "jwt_malformed"


def test_NEGATIVE_an_unknown_kid_is_refused_before_decode(pure_verifier, monkeypatch):
    v, f = pure_verifier
    monkeypatch.setattr(A, "_decode", lambda *a: pytest.fail("decode reached"))
    r = refusal(v, hdrs(raw_token({"alg": "RS256", "kid": "nope"}, sig=b"sig")))
    assert (r.code, r.http_status) == ("jwt_kid_unknown", 403)
    assert len(f.urls) == 1


def test_the_verifier_runs_judge_claims_after_decode(pure_verifier, monkeypatch):
    v, _ = pure_verifier
    seen = {}

    def fake_decode(token, key, c):
        seen["key"] = key
        return claims(type="org")
    monkeypatch.setattr(A, "_decode", fake_decode)
    v._clock = Clock()
    assert refusal(v, hdrs(raw_token({"alg": "RS256", "kid": "kid-1"}, sig=b"sig"))).code == "jwt_type"
    assert seen["key"][1] == "kid-1"
    monkeypatch.setattr(A, "_decode", lambda *a: claims())
    assert v(hdrs(raw_token({"alg": "RS256", "kid": "kid-1"}, sig=b"sig"))).kind == "user"


def test_the_module_never_logs():
    import inspect
    src = inspect.getsource(A)
    assert "import logging" not in src and "print(" not in src


# ── CRYPTO part (the image) ───────────────────────────────────────────────────────────────────────────────────────
def _crypto():
    try:
        import jwt  # noqa: F401
        from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: F401
    except Exception:
        raise unittest.SkipTest("PyJWT + cryptography not installed (runs in the image)")
    import jwt
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    return jwt, rsa, serialization


class Keys:
    def __init__(self):
        self.jwt, rsa, self.ser = _crypto()
        self.k1 = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.k2 = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def jwk(self, priv, kid):
        from jwt.algorithms import RSAAlgorithm
        d = RSAAlgorithm.to_jwk(priv.public_key(), as_dict=True)
        d.update({"kid": kid, "use": "sig", "alg": "RS256"})
        return d

    def sign(self, priv, kid, payload=None, alg="RS256"):
        return self.jwt.encode(payload or live_claims(), priv, algorithm=alg, headers={"kid": kid})

    def pem(self, priv):
        return priv.public_key().public_bytes(self.ser.Encoding.PEM, self.ser.PublicFormat.SubjectPublicKeyInfo)


def live_claims(**kw):
    now = time.time()
    c = {"aud": [AUD], "iss": ISS, "exp": int(now) + 600, "iat": int(now) - 5, "nbf": int(now) - 5, "type": "app",
         "sub": "user-sub-1", "email": EMAIL}
    c.update(kw)
    return {k: v for k, v in c.items() if v is not _DROP}


@pytest.fixture(scope="module")
def keys():
    return Keys()


@pytest.fixture
def real(keys):
    c = cfg()
    f = Fetch(json.dumps({"keys": [keys.jwk(keys.k1, "kid-1")]}).encode())
    return A.Verifier(c, A.CertCache(c, fetch=f)), f


def test_CRYPTO_a_good_user_token_is_a_user_principal(keys, real):
    v, f = real
    p = v(hdrs(keys.sign(keys.k1, "kid-1")))
    assert p == A.Principal("user", A.h10("user-sub-1"))
    assert f.urls == [cfg().certs_url]


def test_CRYPTO_a_good_service_token_is_svc(keys, real):
    v, _ = real
    tok = keys.sign(keys.k1, "kid-1", live_claims(sub="", email=_DROP, common_name=SVC))
    assert v(hdrs(tok)).kind == "svc"


def test_CRYPTO_NEGATIVE_missing_cookie_only_or_bearer_only_gives_jwt_missing(keys, real):
    v, _ = real
    tok = keys.sign(keys.k1, "kid-1").encode()
    for h in ([], [(b"cookie", b"CF_Authorization=" + tok)], [(b"authorization", b"Bearer " + tok)]):
        r = refusal(v, h)
        assert (r.code, r.http_status) == ("jwt_missing", 401)


def test_CRYPTO_NEGATIVE_alg_none_hs256_with_the_pem_and_rs512_give_jwt_alg(keys, real):
    v, _ = real
    none_tok = raw_token({"alg": "none", "kid": "kid-1", "typ": "JWT"}, live_claims())
    signing_input = (b64({"alg": "HS256", "kid": "kid-1", "typ": "JWT"}) + "." + b64(live_claims())).encode()
    mac = hmac.new(keys.pem(keys.k1), signing_input, hashlib.sha256).digest()
    hs_tok = signing_input.decode() + "." + base64.urlsafe_b64encode(mac).rstrip(b"=").decode()
    rs512 = keys.sign(keys.k1, "kid-1", alg="RS512")
    for tok in (none_tok, hs_tok, rs512):
        r = refusal(v, hdrs(tok))
        assert (r.code, r.http_status) == ("jwt_alg", 403)


def test_CRYPTO_NEGATIVE_an_unknown_kid_gives_jwt_kid_unknown_after_one_refetch(keys, real):
    v, f = real
    v(hdrs(keys.sign(keys.k1, "kid-1")))
    assert len(f.urls) == 1
    r = refusal(v, hdrs(keys.sign(keys.k1, "kid-zzz")))
    assert (r.code, r.http_status) == ("jwt_kid_unknown", 403)
    assert len(f.urls) == 2


def test_CRYPTO_NEGATIVE_a_different_key_with_the_same_kid_is_jwt_signature_403(keys, real):
    v, _ = real
    r = refusal(v, hdrs(keys.sign(keys.k2, "kid-1")))
    assert (r.code, r.http_status) == ("jwt_signature", 403)


def test_CRYPTO_NEGATIVE_a_tampered_payload_is_jwt_signature(keys, real):
    v, _ = real
    h, _p, s = keys.sign(keys.k1, "kid-1").split(".")
    tampered = h + "." + b64(live_claims(email="stranger@example.com")) + "." + s
    assert refusal(v, hdrs(tampered)).code == "jwt_signature"


def test_CRYPTO_NEGATIVE_bad_aud_wrong_issuer_and_expired(keys, real):
    v, _ = real
    now = int(time.time())
    cases = [
        (live_claims(aud=["f" * 64]), "jwt_bad_aud", 403),
        (live_claims(aud="f" * 64), "jwt_bad_aud", 403),
        (live_claims(iss="https://other.cloudflareaccess.com"), "jwt_bad_iss", 403),
        (live_claims(iss=ISS + "/"), "jwt_bad_iss", 403),
        (live_claims(iss="http://" + TEAM), "jwt_bad_iss", 403),
        (live_claims(exp=now - 120, iat=now - 700, nbf=now - 700), "jwt_expired", 401),
        (live_claims(nbf=now + 120), "jwt_not_yet_valid", 403),
        (live_claims(type="org"), "jwt_type", 403),
        (live_claims(email="stranger@example.com"), "principal_not_allowed", 403),
        (live_claims(exp=_DROP), "jwt_malformed", 401),
        (live_claims(iat=_DROP), "jwt_malformed", 401),
        (live_claims(aud=_DROP), "jwt_malformed", 401),
    ]
    for payload, code, status in cases:
        r = refusal(v, hdrs(keys.sign(keys.k1, "kid-1", payload)))
        assert (r.code, r.http_status) == (code, status), payload


def test_CRYPTO_expired_inside_the_leeway_is_ok(keys, real):
    v, _ = real
    now = int(time.time())
    assert v(hdrs(keys.sign(keys.k1, "kid-1", live_claims(exp=now - 10, iat=now - 600)))).kind == "user"


def test_CRYPTO_NEGATIVE_iat_120s_in_the_future_gives_jwt_not_yet_valid(keys, real):
    v, _ = real
    now = int(time.time())
    r = refusal(v, hdrs(keys.sign(keys.k1, "kid-1", live_claims(iat=now + 120, nbf=_DROP))))
    assert (r.code, r.http_status) == ("jwt_not_yet_valid", 403)


def test_CRYPTO_NEGATIVE_string_or_bool_times_pass_pyjwt_but_not_judge_claims(keys, real):
    v, _ = real
    now = int(time.time())
    for payload in (live_claims(iat=str(now - 5)), live_claims(iat=True), live_claims(exp=str(now + 600))):
        assert refusal(v, hdrs(keys.sign(keys.k1, "kid-1", payload))).code == "jwt_malformed"


def test_CRYPTO_NEGATIVE_long_two_part_and_duplicate_headers_are_jwt_malformed(keys, real):
    v, _ = real
    good = keys.sign(keys.k1, "kid-1")
    for h in (hdrs("x" * 8193), hdrs(".".join(good.split(".")[:2])),
              hdrs(good, (A.HEADER_NAME, good.encode()))):
        r = refusal(v, h)
        assert (r.code, r.http_status) == ("jwt_malformed", 401)


def test_CRYPTO_key_rotation_kid_a_then_kid_b(keys):
    c = cfg()
    f = Fetch(json.dumps({"keys": [keys.jwk(keys.k1, "kid-A")]}).encode(),
              json.dumps({"keys": [keys.jwk(keys.k1, "kid-A"), keys.jwk(keys.k2, "kid-B")]}).encode())
    v = A.Verifier(c, A.CertCache(c, fetch=f))
    assert v(hdrs(keys.sign(keys.k1, "kid-A"))).kind == "user"
    assert v(hdrs(keys.sign(keys.k2, "kid-B"))).kind == "user"
    assert len(f.urls) == 2


def test_CRYPTO_the_real_key_from_jwk_builds_an_rsa_public_key(keys):
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
    assert isinstance(A.key_from_jwk(keys.jwk(keys.k1, "k")), RSAPublicKey)


def test_CRYPTO_refusals_never_carry_token_or_claim_text(keys, real):
    v, _ = real
    r = refusal(v, hdrs(keys.sign(keys.k1, "kid-1", live_claims(email="canary@example.com"))))
    assert r.code == "principal_not_allowed"
    assert "canary" not in str(r) + repr(r) + repr(r.args)
    assert r.__cause__ is None
