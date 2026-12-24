"""🔌 Cloudflare Access JWT verification at the origin for the remote MCP (BUILD SPEC mcp-http 2026-12-24 §3, WP-2).

Access stops the internet; this module stops everything that reaches 127.0.0.1:8765 without Access (a Mac process,
a compose container, a hostname routed to the tunnel with no Access app, a token minted for another Access app). The
origin never trusts the network: every MCP request carries `Cf-Access-Jwt-Assertion`, verified here against the
team's certs, the issuer and the AUD, then judged against the allow-lists.

- `load_config` / `load_public_host` / `load_allowed_origins`: env parsing, fail closed (None / "" / dropped items).
- `judge_claims`: the claims POLICY, pure (Python 3.9, no PyJWT) — it runs again after PyJWT (defence in depth).
- `CertCache`: the JWKS fetch (stdlib urllib, no proxy, no redirect, 5 s, 64 KB cap) and its cache, one lock.
- `Verifier`: header → unverified header (alg / kid) → key → `jwt.decode` → `judge_claims` → `Principal`.

PyJWT and cryptography are imported lazily (they exist in the image, not in the 3.9 venv). Nothing here logs: a
refusal is a code (`Refusal.code`), never a claim value, a token or an exception message.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import math
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Mapping, Optional, Sequence, Tuple

# ── constants (MINE where the spec says so; §2.6 / §3 / §8 #7) ────────────────────────────────────────────────────
HEADER_NAME = b"cf-access-jwt-assertion"
MAX_TOKEN_BYTES = 8192
JWKS_MAX_BYTES = 64 * 1024
FETCH_TIMEOUT_SEC = 5.0
CERT_TTL_SEC = 3600.0          # MINE
REFETCH_MIN_SEC = 60.0         # MINE
STALE_GRACE_SEC = 86400.0
LEEWAY_DEFAULT_SEC = 30        # MINE
LEEWAY_MAX_SEC = 60
ALG = "RS256"

TEAM_DOMAIN_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}\.cloudflareaccess\.com")
AUD_RE = re.compile(r"[0-9a-f]{64}")   # VERIFY-LIVE V2
PUBLIC_HOST_RE = re.compile(r"[a-z0-9.-]+\.[a-z]{2,}")
ORIGIN_RE = re.compile(r"https://[a-z0-9.-]+(:[0-9]{1,5})?")
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")

STATUS_401 = frozenset({"jwt_missing", "jwt_malformed", "jwt_expired"})
STATUS_503 = frozenset({"certs_unavailable", "not_configured"})


def status_of(code: str) -> int:
    if code in STATUS_401:
        return 401
    if code in STATUS_503:
        return 503
    return 403


def h10(x: str) -> str:
    return hashlib.sha256(x.encode("utf-8")).hexdigest()[:10]


class Refusal(Exception):
    """A coded refusal. `str()` is the code only; nothing from the token is ever carried."""

    def __init__(self, code: str, http_status: Optional[int] = None):
        super().__init__(code)
        self.code = code
        self.http_status = status_of(code) if http_status is None else int(http_status)

    def __repr__(self) -> str:
        return f"Refusal({self.code!r}, {self.http_status})"


class Principal:
    __slots__ = ("kind", "ref")

    def __init__(self, kind: str, ref: str):
        self.kind = kind
        self.ref = ref

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Principal) and (self.kind, self.ref) == (other.kind, other.ref)

    def __hash__(self) -> int:
        return hash((self.kind, self.ref))

    def __repr__(self) -> str:
        return f"Principal({self.kind}:{self.ref})"

    __str__ = __repr__


class AccessConfig:
    __slots__ = ("team_domain", "issuer", "certs_url", "aud", "allowed_emails", "allowed_svc_ids", "leeway")

    def __init__(self, team_domain: str, aud: str, allowed_emails: frozenset = frozenset(),
                 allowed_svc_ids: frozenset = frozenset(), leeway: int = LEEWAY_DEFAULT_SEC):
        self.team_domain = team_domain
        self.issuer = "https://" + team_domain
        self.certs_url = self.issuer + "/cdn-cgi/access/certs"
        self.aud = aud
        self.allowed_emails = frozenset(allowed_emails)
        self.allowed_svc_ids = frozenset(allowed_svc_ids)
        self.leeway = int(leeway)

    def __repr__(self) -> str:   # never the emails or the service IDs
        return (f"AccessConfig(team_domain={self.team_domain!r}, emails={len(self.allowed_emails)}, "
                f"svc_ids={len(self.allowed_svc_ids)}, leeway={self.leeway})")


# ── env parsing (§3.1, §2.8) ──────────────────────────────────────────────────────────────────────────────────────
def _env(env: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    return os.environ if env is None else env


def _get(env: Mapping[str, str], name: str) -> str:
    v = env.get(name)
    return v.strip() if isinstance(v, str) else ""


def _items(raw: str) -> Tuple[str, ...]:
    return tuple(x.strip() for x in raw.split(",") if x.strip())


def _leeway(raw: str) -> int:
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return LEEWAY_DEFAULT_SEC
    return max(0, min(LEEWAY_MAX_SEC, n))


def load_config(env: Optional[Mapping[str, str]] = None) -> Optional[AccessConfig]:
    e = _env(env)
    team = _get(e, "CF_ACCESS_TEAM_DOMAIN").lower()
    aud = _get(e, "CF_ACCESS_AUD")
    if not TEAM_DOMAIN_RE.fullmatch(team) or not AUD_RE.fullmatch(aud):
        return None
    emails = frozenset(x.lower() for x in _items(_get(e, "MCP_HTTP_ALLOWED_EMAILS")))
    svc = frozenset(_items(_get(e, "MCP_HTTP_ALLOWED_SVC_IDS")))
    raw_leeway = _get(e, "MCP_HTTP_JWT_LEEWAY_SEC")
    leeway = _leeway(raw_leeway) if raw_leeway else LEEWAY_DEFAULT_SEC
    return AccessConfig(team, aud, emails, svc, leeway)


def load_public_host(env: Optional[Mapping[str, str]] = None) -> str:
    host = _get(_env(env), "MCP_HTTP_PUBLIC_HOST").lower()
    return host if PUBLIC_HOST_RE.fullmatch(host) else ""


def load_allowed_origins(env: Optional[Mapping[str, str]] = None) -> Tuple[str, ...]:
    out = []
    for item in _items(_get(_env(env), "MCP_HTTP_ALLOWED_ORIGINS")):
        o = item.lower()
        m = ORIGIN_RE.fullmatch(o)
        if not m:
            continue
        if m.group(1) is not None and not 1 <= int(m.group(1)[1:]) <= 65535:
            continue
        if o not in out:
            out.append(o)
    return tuple(out)


# ── claims policy (§3.2 step 5; pure) ─────────────────────────────────────────────────────────────────────────────
def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def judge_claims(claims: dict, cfg: AccessConfig, now: float) -> Principal:
    if not isinstance(claims, dict):
        raise Refusal("jwt_malformed")
    aud = claims.get("aud")
    if isinstance(aud, str):
        aud_ok = hmac.compare_digest(aud.encode("utf-8"), cfg.aud.encode("utf-8"))
    elif isinstance(aud, list):
        aud_ok = any(isinstance(a, str) and a == cfg.aud for a in aud)
    else:
        aud_ok = False
    if not aud_ok:
        raise Refusal("jwt_bad_aud")
    iss = claims.get("iss")
    if not (isinstance(iss, str) and iss == cfg.issuer):
        raise Refusal("jwt_bad_iss")
    exp, iat, nbf = claims.get("exp"), claims.get("iat"), claims.get("nbf", None)
    if not _num(exp) or not _num(iat) or ("nbf" in claims and not _num(nbf)):
        raise Refusal("jwt_malformed")
    lw = cfg.leeway
    if not exp > now - lw:
        raise Refusal("jwt_expired")
    if nbf is not None and not nbf <= now + lw:
        raise Refusal("jwt_not_yet_valid")
    if not iat <= now + lw:
        raise Refusal("jwt_not_yet_valid")
    if claims.get("type") != "app":
        raise Refusal("jwt_type")
    sub = claims.get("sub", None)
    if sub is not None and not isinstance(sub, str):
        raise Refusal("jwt_malformed")
    cn = claims.get("common_name")
    if sub == "" and isinstance(cn, str) and cn:
        cn_b = cn.encode("utf-8")
        hit = False
        for allowed in cfg.allowed_svc_ids:
            if hmac.compare_digest(cn_b, allowed.encode("utf-8")):
                hit = True
        if hit:
            return Principal("svc", h10(cn))
        raise Refusal("principal_not_allowed")
    email = claims.get("email")
    if not (isinstance(email, str) and email and "@" in email):
        raise Refusal("principal_not_allowed")
    if email.lower() not in cfg.allowed_emails:
        raise Refusal("principal_not_allowed")
    return Principal("user", h10(sub or email))


# ── JWKS fetch (§3.2 step 3, C8) ──────────────────────────────────────────────────────────────────────────────────
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


def build_opener(https_handler: Optional[urllib.request.BaseHandler] = None) -> urllib.request.OpenerDirector:
    """No proxy (an empty ProxyHandler ignores every *_PROXY env), any 30x is a failure, system CA bundle."""
    https = https_handler if https_handler is not None else urllib.request.HTTPSHandler(
        context=ssl.create_default_context())
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect(), https)


def default_fetch(url: str, *, opener: Optional[urllib.request.OpenerDirector] = None) -> bytes:
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("https only")
    op = opener if opener is not None else build_opener()
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "pounce-ro-mcp"})
    with op.open(req, timeout=FETCH_TIMEOUT_SEC) as resp:
        status = getattr(resp, "status", None) or resp.getcode()
        if status != 200:
            raise ValueError("status")
        data = resp.read(JWKS_MAX_BYTES + 1)
    if len(data) > JWKS_MAX_BYTES:
        raise ValueError("too large")
    return data


def key_from_jwk(jwk: dict) -> object:
    """The crypto seam (patched in the 3.9 tests). Lazy PyJWT import."""
    from jwt.algorithms import RSAAlgorithm
    return RSAAlgorithm.from_jwk(jwk)


def parse_jwks(data: bytes) -> Dict[str, object]:
    """Usable keys by kid. Raises ValueError on a bad / oversized document or when no key is usable."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > JWKS_MAX_BYTES:
        raise ValueError("jwks size")
    doc = json.loads(bytes(data).decode("utf-8"))
    keys = doc.get("keys") if isinstance(doc, dict) else None
    if not isinstance(keys, list):
        raise ValueError("jwks shape")
    out: Dict[str, object] = {}
    for jwk in keys:
        if not isinstance(jwk, dict) or jwk.get("kty") != "RSA":
            continue
        kid = jwk.get("kid")
        if not isinstance(kid, str) or not kid or kid in out:
            continue
        if "use" in jwk and jwk.get("use") != "sig":
            continue
        if "alg" in jwk and jwk.get("alg") != ALG:
            continue
        try:
            out[kid] = key_from_jwk(jwk)
        except Exception:
            continue
    if not out:
        raise ValueError("no usable key")
    return out


class CertCache:
    """One lock guards the fetch and all state. `has_keys()` reads an immutable snapshot without the lock, so
    `/healthz` never waits on a fetch in progress."""

    def __init__(self, cfg: AccessConfig, fetch: Optional[Callable[[str], bytes]] = None,
                 clock: Callable[[], float] = time.time, ttl: float = CERT_TTL_SEC,
                 refetch_min: float = REFETCH_MIN_SEC, stale_grace: float = STALE_GRACE_SEC):
        self.cfg = cfg
        self.url = cfg.certs_url
        self._fetch = fetch if fetch is not None else default_fetch
        self._clock = clock
        self.ttl = float(ttl)
        self.refetch_min = float(refetch_min)
        self.stale_grace = float(stale_grace)
        self._lock = threading.Lock()
        self._snap: Tuple[Dict[str, object], Optional[float]] = ({}, None)   # (keys, fetched_at)
        self._last_kid_refetch: Optional[float] = None
        self._last_fail: Optional[float] = None

    def _usable(self, now: float) -> bool:
        keys, at = self._snap
        return bool(keys) and at is not None and now - at < self.ttl + self.stale_grace

    def _refresh_locked(self, now: float) -> bool:
        try:
            keys = parse_jwks(self._fetch(self.url))
        except Exception:
            self._last_fail = now
            return False
        self._snap = (keys, now)
        self._last_fail = None
        return True

    def has_keys(self) -> bool:
        return self._usable(self._clock())

    def prewarm(self) -> Optional[str]:
        try:
            with self._lock:
                return None if self._refresh_locked(self._clock()) else "certs_unavailable"
        except Exception:
            return "certs_unavailable"

    def key(self, kid: str) -> object:
        with self._lock:
            now = self._clock()
            _, at = self._snap
            fetched_now = False
            if at is None or now - at >= self.ttl:
                failed_recently = self._last_fail is not None and now - self._last_fail < self.refetch_min
                if not failed_recently:
                    fetched_now = self._refresh_locked(now)
            if not self._usable(now):
                raise Refusal("certs_unavailable")
            keys, _ = self._snap
            if kid in keys:
                return keys[kid]
            if not fetched_now and (self._last_kid_refetch is None
                                    or now - self._last_kid_refetch >= self.refetch_min):
                self._last_kid_refetch = now
                self._refresh_locked(now)
                keys, _ = self._snap
                if kid in keys:
                    return keys[kid]
            raise Refusal("jwt_kid_unknown")


# ── the verifier (§3.2) ───────────────────────────────────────────────────────────────────────────────────────────
def _b64url_json(part: str) -> Any:
    pad = "=" * (-len(part) % 4)
    raw = base64.urlsafe_b64decode(part + pad)
    return json.loads(raw.decode("utf-8"))


def token_from_headers(headers: Sequence[Tuple[bytes, bytes]]) -> str:
    vals = []
    for name, value in headers or ():
        if isinstance(name, (bytes, bytearray)) and bytes(name).lower() == HEADER_NAME:
            vals.append(value)
    if len(vals) > 1:
        raise Refusal("jwt_malformed")
    if not vals:
        raise Refusal("jwt_missing")
    v = vals[0]
    if not isinstance(v, (bytes, bytearray)):
        raise Refusal("jwt_malformed")
    v = bytes(v).strip()
    if not v:
        raise Refusal("jwt_missing")
    if len(v) > MAX_TOKEN_BYTES:
        raise Refusal("jwt_malformed")
    try:
        tok = v.decode("ascii")
    except UnicodeDecodeError:
        raise Refusal("jwt_malformed") from None
    if not TOKEN_RE.fullmatch(tok):
        raise Refusal("jwt_malformed")
    return tok


def unverified_kid(token: str) -> str:
    try:
        hdr = _b64url_json(token.split(".", 1)[0])
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise Refusal("jwt_malformed") from None
    if not isinstance(hdr, dict):
        raise Refusal("jwt_malformed")
    alg = hdr.get("alg")
    if not (isinstance(alg, str) and alg == ALG):
        raise Refusal("jwt_alg")
    kid = hdr.get("kid")
    if not isinstance(kid, str) or not kid:
        raise Refusal("jwt_malformed")
    return kid


def _decode(token: str, key: object, cfg: AccessConfig) -> dict:
    import jwt
    from jwt import exceptions as X
    try:
        return jwt.decode(token, key, algorithms=[ALG], audience=cfg.aud, issuer=cfg.issuer, leeway=cfg.leeway,
                          options={"require": ["exp", "iat", "iss", "aud"]})
    # ORDER MATTERS (C6): InvalidSignatureError is a DecodeError in PyJWT 2.15.1 — most specific first.
    except X.ExpiredSignatureError:
        raise Refusal("jwt_expired") from None
    except X.ImmatureSignatureError:
        raise Refusal("jwt_not_yet_valid") from None
    except X.InvalidAudienceError:
        raise Refusal("jwt_bad_aud") from None
    except X.InvalidIssuerError:
        raise Refusal("jwt_bad_iss") from None
    except X.InvalidSignatureError:
        raise Refusal("jwt_signature") from None
    except (X.MissingRequiredClaimError, X.InvalidIssuedAtError, X.DecodeError, X.InvalidTokenError):
        raise Refusal("jwt_malformed") from None
    except Exception:
        raise Refusal("jwt_malformed") from None


class Verifier:
    def __init__(self, cfg: Optional[AccessConfig], certs: Optional[CertCache] = None,
                 clock: Callable[[], float] = time.time):
        self.cfg = cfg
        self.certs = certs if certs is not None else (CertCache(cfg) if cfg is not None else None)
        self._clock = clock

    def __call__(self, headers: Sequence[Tuple[bytes, bytes]]) -> Principal:
        if self.cfg is None or self.certs is None:
            raise Refusal("not_configured")
        token = token_from_headers(headers)
        kid = unverified_kid(token)
        key = self.certs.key(kid)
        claims = _decode(token, key, self.cfg)
        return judge_claims(claims, self.cfg, self._clock())
