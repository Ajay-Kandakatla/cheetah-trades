# 🌐 Remote read-only MCP over HTTP (`mcp-http`), 2026-12-24

Ajay, 2026-12-24: "I need our data to be accessed by agents directly through MCP instead of APP whcih is too slow now".
Also: "I wanna give the MCO access too few apps", "Please setu pin cloudflare and make it ready please".

- **What:** the same read-only `pounce-ro` server (`backend/mcp_rs/`), served over **Streamable HTTP** instead of stdio.
  One engine: `mcp_rs.http` calls `server.prepare_runtime()` and `server.build_server()`. No tool code is copied.
- **Where:** compose service `mcp-http` (profile `mcp-http`, image `cheetah-mcp:latest`), published on
  `127.0.0.1:8765` only. The `pounce` tunnel reaches it on its own hostname, behind a Cloudflare Access app.
- **Still read-only.** The same ten tools (three until 2026-12-24 evening, §9; eight until the SEPA Short Term build, §11; nine until
  `get_quote`, 2026-12-29), the same `ReadColl` allow-list, the same container hardening as `mcp`.
- **New subscription:** Cloudflare Zero Trust **Free** ($0 for fewer than 50 users; it asks for a payment card at
  onboarding, **HIS CALL**).
- **Status after the build:** code and compose only. Nothing in Cloudflare, DNS, the tunnel, launchd or sshd is
  changed by the build. §5 is the runbook; the main session runs it one step at a time with his OK.
- The stdio path (`docs/mcp_read_only.md`, `scripts/mcp_stdio.sh`) keeps working through every step here.
- **2026-12-29: a second service, `mcp-open` (`127.0.0.1:8766`, no login, stock info only): §12.** This service,
  `mcp-http`, keeps its login and all its tools. Everything before §12 describes `mcp-http`.

Hostname used below: `mcp.ajaykandakatla.dev` (default; **HIS CALL**, or `mcp.chartmaptrading.com`).

---

## 1. Architecture

```
agent/app ──HTTPS──▶ Cloudflare edge: Access app "pounce-mcp" (Managed OAuth | Service Auth | email policy)
                         │  adds Cf-Access-Jwt-Assertion (RS256, aud=AUD, iss=https://<team>.cloudflareaccess.com)
                         ▼
               tunnel 'pounce' (cloudflared LaunchDaemon) ingress mcp.<domain> → http://127.0.0.1:8765
                         ▼
   container mcp-http (cheetah-mcp:latest, profile mcp-http, published 127.0.0.1:8765 only)
     uvicorn (1 worker, ws=none) ─▶ mcp_rs.http_guard.Guard
                         ─▶ SDK Starlette app (stateless_http, json_response, Host allow-list)
                         ─▶ mcp_rs.server.build_server() ─▶ mcp_rs.tools (one lock, 25 s) ─▶ mcp_rs.db ReadColl ─▶ mongo
```

Code:

| File | Role |
|---|---|
| `backend/mcp_rs/http_guard.py` | raw ASGI guard, pure stdlib, imports nothing from `mcp_rs` |
| `backend/mcp_rs/access_jwt.py` | env config, cert cache, Access JWT verification |
| `backend/mcp_rs/http.py` | entry point `python -m mcp_rs.http` (SDK, image only) |
| `docker-compose.yml` service `mcp-http` | the long-lived origin |

---

## 2. Transport, endpoints, limits, logs

### 2.1 Transport
- Streamable HTTP, `stateless_http=True`, `json_response=True`. No sessions and no SSE stream.
- Only `POST` reaches the MCP endpoint. `GET` and `DELETE` get 405.
- MCP endpoint = `/mcp` **and** `/` (the guard maps the exact path `/` to `/mcp`). Which one clients use is fixed by
  V4 (§5).
- `GET /healthz` → `{"ok": true, "configured": <bool>, "tools": 10, "certs": "ok"|"empty", "queue": {...}}`.
  Exactly these five keys (`queue` from 2026-12-24 night, §10). No auth, no Mongo call, no board data.
  - `configured` = Access config valid **and** `MCP_HTTP_PUBLIC_HOST` valid.
  - `certs` = `"ok"` when the cert cache holds a usable key right now (it never fetches), else `"empty"`.
- Every other path gets 404.

### 2.2 Binding
- uvicorn listens on `0.0.0.0:8765` inside the container; compose publishes exactly `127.0.0.1:8765:8765`.
- Other compose containers can reach `mcp-http:8765` and any Mac process can reach `127.0.0.1:8765`.
  **Both still need a valid Access JWT.** The origin never trusts the network.

### 2.3 What the guard allows
Order inside one request: scope type → path → health → pre-auth bucket → JWT verify → per-principal and global buckets
→ method → Origin → Content-Type → body cap → strict JSON → JSON-RPC allow-list → tool name and argument shape →
in-flight cap → the FIFO queue → the SDK → one audit line.

- Scope types: `lifespan` passes through. `websocket` is closed with code 1008 (and uvicorn runs `ws="none"`).
  Anything else is dropped.
- JSON-RPC methods allowed: `initialize`, `server/discover`, `ping`, `tools/list`, `tools/call`, `resources/list`,
  `resources/templates/list`, `prompts/list`, and the notifications `notifications/initialized`,
  `notifications/cancelled`, `notifications/roots/list_changed`.
  Anything else (`resources/read`, `prompts/get`, `logging/setLevel`, `sampling/*`, unknown) → 400, JSON-RPC `-32601`.
- A batch (JSON array), a non-object, non-JSON, a duplicate key at any depth, or `NaN`/`Infinity` → 400.
- `method` not a string → 400 / `-32600`. `params` not absent or an object → 400 / `-32602`.
- `tools/call`: the name must be one of the ten tools (`tools.TOOL_ARGS`, §9, §11), else 400 / `-32602`
  `unknown_tool`. `arguments` must be absent or an object, else 400 / `-32602` `bad_arguments`. It never reaches the SDK.

### 2.4 Limits (all MINE, env-tunable, **HIS CALL**)

| Limit | Default | Answer when hit |
|---|---|---|
| Body cap (guard and SDK) | 65 536 B | 413 |
| Pre-auth bucket (before the verifier runs) | burst 20, 10/s | 429, `Retry-After: 1` |
| Per-principal bucket (right after auth) | burst 20, 0.5/s (30/min) | 429, `Retry-After` |
| Global bucket (right after auth) | burst 60, 2/s | 429 |
| Verifier thread pool | 2 threads (the guard's own) | |
| In-flight POSTs | 4 | the call waits in the queue (next row) |
| Queue over the in-flight cap (FIFO) | 8 calls, each waits at most 20 s | 503 `busy`, `Retry-After: 5` (queue full or wait expired) |
| uvicorn `limit_concurrency` | 16 | 503 |
| JWT leeway | 30 s | |
| Cert cache | 1 h; unknown `kid` refetch at most once per 60 s; stale keys served up to 24 h more on fetch failure | 503 `certs_unavailable` |

One uvicorn worker only: the tool lock is per process.

### 2.5 Audit log
One line per request on stderr (docker json-file, `max-size 10m`, `max-file 3`). Nothing goes to Mongo.

```
mcp_http rid=<8 hex> principal=<user|svc|none>:<10-hex sha256 of sub or common_name, or '-'> rpc=<allow-listed method|other|-> tool=<allow-listed tool|-> http=<code> outcome=<ok|tool_error|refused:<code>> ms=<n> wait_ms=<n> resp_bytes=<n>
```

- The guard's line never contains the email, the JWT, any header value, the body or argument values, a client ID in
  clear, the peer IP or an exception message. There is no `peer` field.
- Tracebacks are cut to `<message> exc=<ExceptionClassName>` by the one stderr handler `http.configure_logging()`
  installs. uvicorn's access log is off; `uvicorn.error` is at WARNING.
- SDK warnings may contain Host/Origin values, which are not secrets (`Invalid Host header: %r`,
  `Invalid Origin header: %r`). V9 relies on them.
- `mcp_rs.tools` keeps its own per-call line, so one call gives two lines, both secret-free.
- `wait_ms` = the time the call spent in the queue (0 when a slot was free). A client that leaves while queued logs
  `outcome=refused:client_disconnect` and no tool runs.
- The outcome is the REAL one (2026-12-24 night, §10): an SDK answer of HTTP ≥ 400 is `refused:sdk_http_<status>`
  (e.g. 421 for a foreign Host, 406 for a bad Accept), a JSON-RPC `error` body is `refused:sdk_rpc_error`, a
  `tools/call` result with `isError: true` is `tool_error`, an app that sent nothing is `refused:no_response`.

---

## 3. Auth: Access in front, verified at the origin

### 3.1 Config (env, read at start-up, never logged)

| Env | Rule |
|---|---|
| `CF_ACCESS_TEAM_DOMAIN` | `<team>.cloudflareaccess.com`, lowercase, strict full match; else config is None |
| `CF_ACCESS_AUD` | 64 hex (the app's AUD tag; V2 checks the real format); else None |
| `MCP_HTTP_ALLOWED_EMAILS` | comma list, lowercased. Empty = no human may pass |
| `MCP_HTTP_ALLOWED_SVC_IDS` | comma list of service-token **Client IDs** (not secrets). Empty = no service token may pass |
| `MCP_HTTP_PUBLIC_HOST` | bare hostname, e.g. `mcp.ajaykandakatla.dev`. Anything else (`*`, a port, a URL) = `""` → `configured: false` |
| `MCP_HTTP_ALLOWED_ORIGINS` | comma list of `https://host[:port]` only. `*`, `http://`, wildcards and paths are dropped. Empty = only requests with no `Origin` pass |
| `MCP_HTTP_JWT_LEEWAY_SEC` | default 30, clamped 0..60 (not set in compose) |
| `MCP_HTTP_AUTH` | the literal `access` in compose, not read from the shell (§12). In the code: absent = `access`; a word other than `access` / `open` = 503 `bad_auth_mode` |

- Every value is stripped first; all matches are full matches (a trailing newline never sneaks through).
- Config None or an empty public host: the server still starts, `/healthz` says `configured: false`, and every MCP
  request gets **503** `not_configured` (fail closed).
- Values come from the PRIMARY tree's root `.env` (mode 600, gitignored) through `${X:-}` interpolation in compose.
  No `env_file`, no literal email, team or AUD in the repo.

### 3.2 What the origin checks
1. Only the header `cf-access-jwt-assertion`. The `CF_Authorization` cookie and `Authorization` are ignored.
   Missing → 401 `jwt_missing`. Over 8192 bytes, not three parts, or two such headers → 401 `jwt_malformed`.
2. `alg` must be exactly `RS256` (else 403 `jwt_alg`); `kid` must be a non-empty string.
3. The key comes from `https://<team>.cloudflareaccess.com/cdn-cgi/access/certs` (stdlib, no proxy, no redirects,
   5 s, 64 KB cap, RSA `sig` keys only). Unknown `kid` → 403 `jwt_kid_unknown`.
4. Signature, `exp`, `iat`, `iss`, `aud`, `nbf` with the leeway.
5. The claims again in pure code: `type` must be `app` (an `org` token is refused); a service token (`sub` empty)
   must have its `common_name` in `MCP_HTTP_ALLOWED_SVC_IDS`; a user must have an email in `MCP_HTTP_ALLOWED_EMAILS`.
6. Refusals are JSON `{"error": "<code>"}`. **No `WWW-Authenticate` from the origin**: Access owns discovery, so an
   origin 401 means someone bypassed Access or the app is misconfigured.

| Code | HTTP |
|---|---|
| `jwt_missing`, `jwt_malformed`, `jwt_expired` | 401 |
| `jwt_alg`, `jwt_kid_unknown`, `jwt_bad_aud`, `jwt_bad_iss`, `jwt_signature`, `jwt_not_yet_valid`, `jwt_type`, `principal_not_allowed`, `origin_refused` | 403 |
| `certs_unavailable`, `not_configured`, `verify_error` | 503 |

Principal in the log: `user:<h10>` or `svc:<h10>`, where `h10 = sha256(x)[:10]` of `sub` (or the email) or the
Client ID.

---

## 4. Threat model

- **Assets:** board data (Gajjala and Luk tiles as stored in Mongo). Read-only; no order path, no live price.
- **Who can reach the origin:**
  - The internet, only through the Access app (OAuth with his One-time PIN, or a listed service token).
  - Any Mac process on `127.0.0.1:8765` and any container on the compose network. Both still need a valid Access JWT
    for this app's AUD.
- **Why the origin verifies too:** it stops a local caller, a deleted or misconfigured Access app, a hostname routed to
  the tunnel without an Access app, and a token from another Access app in the same team (wrong AUD).
  `cloudflared` also checks the JWT (`originRequest.access`, §5 T2) as free defence in depth.
- **CSRF:** ignoring the cookie at the origin is NOT a CSRF defence. Access converts the cookie; Origin and Content-Type are the CSRF guard.
  A cross-site browser POST from a page he visits arrives with a valid JWT, so the guard refuses any `Origin` not in
  `MCP_HTTP_ALLOWED_ORIGINS` (403) and any body that is not `application/json` (415), before the body is read.
- **Phishing through open DCR:** with dynamic client registration and shared hosted callbacks (`claude.ai/…`,
  `chatgpt.com/…`), anyone can start a sign-in aimed at their own connector. The token lands with them only if HE
  completes the One-time PIN on their link. Rule: **never complete an Access sign-in you did not start yourself.**
  Only the redirect URIs of apps he uses go into A4; the 10-minute token and 7-day grant bound the window; §7 step 1
  revokes.
- **Container:** the `mcp` hardening: read-only root, `HOME=/tmp` on a 64 MB tmpfs, `cap_drop ALL`,
  `no-new-privileges`, user `mcpro`, 0.5 CPU / 512 MB, no `env_file`, no volumes, no provider keys.
- **Residuals:**
  - Until the read-only Mongo user exists (`docs/mcp_read_only.md` §6), read-only is enforced by code only. It matters
    more now that the server is reachable off-box (**HIS CALL**, before any second email).
  - The container is on the default compose network (same residual as `mcp`).
  - Uptime follows the Mac: sleep or Docker down = unreachable (**HIS CALL**).
  - A flood of random `kid`s costs at most one cert refetch per 60 s.
  - The remote server keeps the image it started with until A9 runs (drift after an api deploy).

---

## 5. Runbook (main session; his OK per step; he types anything secret)

Order: **A0 → A7, then T1 → T6, then VERIFY-LIVE.** DNS (T4) only after A1–A4, so the hostname is never live without
Access. Shell blocks are for his Terminal tab and have no comment lines.

**P1 precondition.** The PRIMARY tree must be on a main that contains this change before the first `up`. It runs from
the PRIMARY compose file. Until then, and always, every start of the service uses `--no-deps` (it must never recreate
`mongo`).

**A0. Zero Trust organization.** dash.cloudflare.com → the account with the `ajaykandakatla.dev` zone → Zero Trust.
If there is no team: pick a team name (gives `https://<team>.cloudflareaccess.com`), choose **Free**. It asks for a
payment method even on Free (**HIS CALL**). Note the team name (Zero Trust → Settings).

**A1. Login method.** Zero Trust → Settings → Authentication → Login methods → **One-time PIN** (no Google console
change). Optional Google IdP needs `https://<team>.cloudflareaccess.com/cdn-cgi/access/callback` in the Google
console (**HIS CALL**).

**A2. Application.** Access controls → Applications → Add an application → **Self-hosted**.
- Name `pounce-mcp`; public hostname subdomain `mcp`, domain `ajaykandakatla.dev`, empty path.
- Session duration 24 h (MINE). Identity provider One-time PIN; "Apply instant authentication" ON if only one IdP.
- Leave CORS untouched. Leave `read_service_tokens_from_header` OFF (Managed OAuth bearer tokens use `Authorization`).

**A3. Policies.**
- **P-human:** Allow, Include → Emails → his email only (**HIS CALL** for anyone else; add them in both places).
- **P-agent** (only if he wants a service token): Service Auth, Include → Service Token → `pounce-mcp-ubuntu` (A5).

**A4. Managed OAuth.** Applications → `pounce-mcp` → Edit → Advanced settings → **Managed OAuth ON**.
- Allow localhost clients ON; Allow loopback clients ON (Claude Code loopback).
- Allowed redirect URIs, only for the apps he picks (**HIS CALL**):
  - `https://claude.ai/api/mcp/auth_callback` (claude.ai, Desktop, mobile);
  - `https://chatgpt.com/connector_platform_oauth_redirect` and `https://chatgpt.com/connector/oauth/*` (ChatGPT);
  - Cursor: not by default. `cursor://anysphere.cursor-mcp/oauth/callback` is from forum reports only; check it
    against Cursor's docs or its sign-in error first.
- Access token lifetime **10m**, grant session duration **7d** (MINE, inside Cloudflare's 5–15 min and 1–2 weeks).
- Allow device authorization OFF (**HIS CALL**).
- Save. Copy the **Application Audience (AUD) Tag** (Edit → Additional settings, or Basic info → Overview).

**A5. Service token** (only if wanted). Access controls → Service credentials → Service Tokens → Create Service
Token. Name `pounce-mcp-ubuntu`, duration 1 year (MINE). **He** copies the Client ID and Secret straight into a
mode-600 file on the Ubuntu box. The secret is shown once and never goes in chat. Only the Client ID goes into
`MCP_HTTP_ALLOWED_SVC_IDS`.

**A6. Origin env** (his step; or the main session appends with his OK without reading the file). He fills the
placeholders:

```bash
umask 077
printf '%s\n' "CF_ACCESS_TEAM_DOMAIN=<team>.cloudflareaccess.com" "CF_ACCESS_AUD=<aud tag>" "MCP_HTTP_PUBLIC_HOST=mcp.ajaykandakatla.dev" "MCP_HTTP_ALLOWED_EMAILS=<his email>" "MCP_HTTP_ALLOWED_SVC_IDS=<client id or empty>" >> /Users/ajay/clinet-test/cheetah-market-app/.env
```

**A7. Build and run** (main session, after P1):

```bash
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml -p cheetah-market-app --profile mcp build mcp
docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app --profile mcp-http up -d --no-deps mcp-http
curl -s http://127.0.0.1:8765/healthz
curl -s -o /dev/null -w "%{http_code}\n" -X POST -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" -H "Host: mcp.ajaykandakatla.dev" --data '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' http://127.0.0.1:8765/mcp
```

- `--no-deps` is required on every start of `mcp-http`. Without it the start also brings up `depends_on: [mongo]`,
  and a differing `mongo` definition in the PRIMARY tree would recreate the live database under api and cron.
- **V0:** `/healthz` must say `configured: true` and `certs: "ok"`. `certs: "empty"` means the start-up pre-warm could
  not reach `<team>.cloudflareaccess.com` (TLS, DNS or team name). Fix that before T1.
- The local POST must give **401** (no JWT).
- Do NOT pass `mcp-http` to `deploy-cheetah-main.sh`: the service has no `build:`. The `mcp` build covers it.
- **Troubleshooting `jwt_not_yet_valid`:** if every user gets 403 `jwt_not_yet_valid`, the Docker Desktop VM clock is
  behind (after Mac sleep). Compare `docker exec cheetah-market-app-mcp-http-1 date -u` with `date -u` on the Mac.

**T1. Backup the tunnel config.**

```bash
sudo cp /etc/cloudflared/config.yml /etc/cloudflared/config.yml.bak-2026-12-24
```

**T2. Edit** (his editor, under sudo). Insert **above** the catch-all `- service: http_status:404`, and mirror the same
block into `~/.cloudflared/config.yml`. `<team>` is the team name only; `<aud tag>` is from A4. Neither is a secret.

```yaml
  - hostname: mcp.ajaykandakatla.dev
    service: http://127.0.0.1:8765
    originRequest:
      access:
        required: true
        teamName: <team>
        audTag:
          - <aud tag>
```

- `http://127.0.0.1:8765`, not `localhost`: the 127.0.0.1-only publish has no `[::1]` listener.
- `originRequest.access` makes `cloudflared` validate the Access JWT before proxying. If V11 shows it refusing
  Managed-OAuth or service-token traffic that Access passed, remove the `originRequest` block (back to the two-line
  rule), re-run T3/T5 and record it. Never set Access to Bypass to test this.
- Do NOT set `httpHostHeader`: `cloudflared` forwards the original Host, which the origin checks.

**T3. Validate.** The first must accept the block; the second must print `127.0.0.1:8765`; the third must still print
`localhost:5173`.

```bash
/opt/homebrew/bin/cloudflared tunnel --config /etc/cloudflared/config.yml ingress validate
/opt/homebrew/bin/cloudflared tunnel --config /etc/cloudflared/config.yml ingress rule https://mcp.ajaykandakatla.dev/mcp
/opt/homebrew/bin/cloudflared tunnel --config /etc/cloudflared/config.yml ingress rule https://pounce.ajaykandakatla.dev/
```

**T4. DNS** (only after A1–A4):

```bash
/opt/homebrew/bin/cloudflared tunnel route dns pounce mcp.ajaykandakatla.dev
```

**T5. Restart the tunnel daemon.**

```bash
sudo launchctl kickstart -k system/com.cloudflare.cloudflared
```

**T6. Verify** through DoH (this Mac intercepts port-53 DNS). The two existing hosts must answer as before.

```bash
curl -s -H "accept: application/dns-json" "https://dns.google/resolve?name=mcp.ajaykandakatla.dev&type=A"
curl -s -o /dev/null -w "%{http_code}\n" https://pounce.ajaykandakatla.dev/
curl -s -o /dev/null -w "%{http_code}\n" https://chartmaptrading.com/
```

**A9. After any later deploy that rebuilds `cheetah-api`.** `mcp-http` is long-lived and keeps the image it started
with (`cheetah-mcp` is `FROM cheetah-api:latest`). After a deploy that touches `chart_maps/gajjala`, `chart_maps/luk`
or `mcp_rs`, the remote server serves the old code until this runs:

```bash
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml -p cheetah-market-app --profile mcp build mcp
docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app --profile mcp-http up -d --no-deps --force-recreate mcp-http
```

### VERIFY-LIVE (after T6; record every answer in the Result column)

| # | Check | Pass | Result |
|---|---|---|---|
| V0 | `curl -s http://127.0.0.1:8765/healthz` | `configured: true`, `certs: "ok"` | |
| V1 | `curl -si -X POST https://mcp.ajaykandakatla.dev/mcp`, no credentials | **401** from Access with `WWW-Authenticate`; not a 302, not our `{"error":"jwt_missing"}` | |
| V2 | AUD tag format vs the `CF_ACCESS_AUD` rule | matches | |
| V3 | `/.well-known/oauth-authorization-server`, `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp` | JSON; record which PRM URL answers, `registration_endpoint`, `code_challenge_methods_supported`, `authorization_response_iss_parameter_supported`, `client_id_metadata_document_supported` | |
| V4 | PRM `resource` value | bare origin → every client uses `https://mcp.ajaykandakatla.dev`; ends `/mcp` → use `/mcp` | |
| V5 | service-token call (below) | the 3 tools | |
| V5b | headless Claude Code on Ubuntu with the §6 `.mcp.json`: `claude mcp list` | `pounce-ro-remote` connected. A bad secret shows "needs authentication", not "failed": check the secret, not OAuth | |
| V6 | `docker logs --tail 5 cheetah-market-app-mcp-http-1` | `principal=svc:<hash>`, no email, no ID in clear | |
| V7 | V5 with a wrong secret | Access 401/403; our origin never hit (no audit line) | |
| V8 | claude.ai connector OAuth round trip, `list_setups(board="gajjala")` | an envelope. On an origin refusal the audit line's `outcome=refused:<code>` says which (`principal_not_allowed` = no email in the JWT; `jwt_type` = not `app`). Never log claim values to debug | |
| V9 | `Invalid Origin header` in the logs, or `refused:origin_refused` audit lines | if present, add that origin to `MCP_HTTP_ALLOWED_ORIGINS` and record it | |
| V10 | Managed OAuth and Service Auth on the same app | both work; if not, a second app on `mcp-svc.<domain>` (follow-up, **HIS CALL**) | |
| V11 | with `originRequest.access` live: T3 accepted it and V5, V5b, V8 pass | all pass; else remove the block (T2) and record it | |

V5, in his terminal. He first exports `POUNCE_CF_ID` and `POUNCE_CF_SECRET` from the mode-600 file; the secret is
never echoed:

```bash
curl -s -H "CF-Access-Client-Id: $POUNCE_CF_ID" -H "CF-Access-Client-Secret: $POUNCE_CF_SECRET" -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" --data '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' https://mcp.ajaykandakatla.dev/mcp
```

---

## 6. Client setup (after V4 fixes `<URL>` = `https://mcp.ajaykandakatla.dev` or `…/mcp`)

**Claude Code, Mac or Ubuntu, his login (OAuth).** One folder only (`--scope local`, same reason as
`docs/mcp_read_only.md` §4):

```bash
claude mcp add --transport http --scope local pounce-ro-remote <URL>
```

Then `/mcp` → pounce-ro-remote → Authenticate. The browser shows the Access One-time PIN.

**Claude Code, headless agents on Ubuntu (service token).** The secret stays in the environment, not in
`~/.claude.json`. `.mcp.json` in the agents' folder (`${VAR}` expands in `headers`, per the Claude Code MCP docs):

```json
{"mcpServers": {"pounce-ro-remote": {"type": "http", "url": "<URL>",
  "headers": {"CF-Access-Client-Id": "${POUNCE_CF_ID}", "CF-Access-Client-Secret": "${POUNCE_CF_SECRET}"}}}}
```

`POUNCE_CF_ID` / `POUNCE_CF_SECRET` are exported from a mode-600 file the agent's launcher sources. A bad or expired
secret shows as "needs authentication" (V5b).

**claude.ai / Claude Desktop / mobile.** Settings → Connectors → Add custom connector → URL `<URL>`, auth Automatic
registration (DCR); client ID and secret empty. Desktop and mobile share it.

**ChatGPT.** Settings → Apps & Connectors → Advanced → Developer mode ON → Create → MCP server URL `<URL>`,
Authentication OAuth (DCR). Plus/Pro read-only custom MCP is **UNVERIFIED** (community threads only).

**Cursor** (only if he picks it; verify its redirect URI then). `~/.cursor/mcp.json`:
`{"mcpServers": {"pounce-ro": {"url": "<URL>"}}}` and sign in. Headless: add
`"headers": {"CF-Access-Client-Id": "${env:POUNCE_CF_ID}", "CF-Access-Client-Secret": "${env:POUNCE_CF_SECRET}"}`.

**Any other agent:** any Streamable-HTTP MCP client that supports RFC 8707 OAuth, or that can send the two headers.

**The stdio path stays** for Mac-local sessions (`scripts/mcp_stdio.sh`). The SSH path for Ubuntu becomes optional
(**HIS CALL**; the recommendation is to leave Mac Remote Login off).

---

## 7. Rollback (fastest first; each step is independent)

1. **Cut access in seconds.** Zero Trust → Applications → `pounce-mcp` → remove or disable the policies, or revoke the
   service token (immediate). Or empty `MCP_HTTP_ALLOWED_EMAILS=` and `MCP_HTTP_ALLOWED_SVC_IDS=` and recreate with
   the A9 `up -d --no-deps --force-recreate mcp-http` line (never without `--no-deps`); the origin then refuses everyone.
2. **Stop the origin.** The tunnel then answers 502 for the MCP host; the other hosts are untouched.

   ```bash
   docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app --profile mcp-http stop mcp-http
   docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app --profile mcp-http rm -f mcp-http
   ```

3. **Tunnel.** Then check that pounce and chartmaptrading answer 200.

   ```bash
   sudo cp /etc/cloudflared/config.yml.bak-2026-12-24 /etc/cloudflared/config.yml
   sudo launchctl kickstart -k system/com.cloudflare.cloudflared
   ```

4. **DNS.** Delete the `mcp` CNAME in the zone's DNS page.
5. **Access.** Delete the `pounce-mcp` app and the service token(s).
6. **Clients.** `claude mcp remove --scope local pounce-ro-remote`; remove the connector in claude.ai, ChatGPT and
   Cursor; delete the Ubuntu 600 secret file.
7. **Code.** His git policy: "revert" = reset to the prior main commit and force-push, only on his word.

---

## 8. HIS CALLs

1. Hostname: `mcp.ajaykandakatla.dev` (default) or `mcp.chartmaptrading.com`.
2. Allowed emails: his only by default, in both the Access policy and `MCP_HTTP_ALLOWED_EMAILS`.
3. Which apps (Claude Code, claude.ai/Desktop/mobile, ChatGPT, Cursor, other). Only their redirect URIs go into A4.
4. Service token for headless Ubuntu agents: yes/no, duration, one token per box.
5. Device authorization flow: OFF by default.
6. Login method: One-time PIN (default) or Google IdP.
7. The limits in §2.4 and the 10 min / 7 d token and grant (all MINE).
8. Always-on: the Mac's sleep or Docker down makes it unreachable.
9. Zero Trust Free asks for a payment card at $0. If not acceptable, there is no remote mode; the SSH stdio path stays.
10. Mac sshd path still wanted? Recommendation: no.
11. Optional Origins: add `https://claude.ai` or `https://chatgpt.com` only if V9 shows them refused.
12. The read-only Mongo user, before any second email.
13. P1: the PRIMARY tree back on a main that contains this change.
14. A build stamp in `/healthz` (needs an `ARG` in `Dockerfile.mcp`): not built by default.
15. `originRequest.access` in the ingress: on by default; out if V11 shows it breaking OAuth or service tokens.

---

## 9. 2026-12-24 (evening): eight tools, the queue, the reply size (spec mcp-ctx)

His follow-ups #2 and #4 on the first ChatGPT session: 5 calls overlapped at 14:30:02.8 and the 5th got 503; one
`get_setup` reply was 78,700 B in this log.

- **Eight tools**, all read-only, served over HTTP and stdio from the same `server.build_server`:
  `list_setups`, `get_setup`, `source_status`, `list_signal_events`, `get_entry_context`, `get_ticker_context`,
  `get_breakout_history`, `list_board`. The schemas, `no_data`, cursors and `closed_basis` are in
  `docs/mcp_read_only.md` §8. The guard's tool allow-list is still built from `tools.TOOL_ARGS`, so a ninth name is
  refused until it is registered there. Health answers `"tools": 8`. **ChatGPT must refresh the connector** to see
  the new tools.
- **The queue** (code: `http_guard.Guard._acquire`). In-flight stays 4. A 5th call waits in one FIFO queue of 8, for at
  most 20 s; only a full queue (the 13th call) or an expired wait gets 503 `busy`. The wait starts after auth, the
  buckets and the body checks, so a queued call has already passed all of them. A released slot goes to exactly one
  waiter. While a call waits, the guard also listens for the client leaving: a client that left gives up its place,
  no tool runs, and the line says `refused:client_disconnect`. If the slot and the leave arrive together, the leave
  wins and the slot moves on. Builds still run one at a time (the tool lock), so a bigger cap would not be faster.
  4 + 8 stays under uvicorn's `limit_concurrency` 16.
- `MCP_HTTP_MAX_QUEUE` / `MCP_HTTP_QUEUE_WAIT` exist in `ENV_KEYS` like the other limits, but
  `docker-compose.yml` passes none of them, so **these names do nothing in production today**: the code defaults
  are the live values.
- **Reply size.** Serialized `data` ≤ 24,000 B, the whole HTTP body ≤ 60,000 B (it carries the envelope twice:
  text + `structuredContent`). A list that does not fit ends its page early and `next_cursor` goes on from the cut.
  `get_setup` sends the card first and the bars page by page.
- **Acceptance** against real Mongo, read-only, in a throwaway container: `docs/mcp_read_only.md` §8.7.
- **HIS CALLs** of this change: the spec's §7 (stored events on the live side, bid / ask, Stock Fessor's crontab
  lines, the stdio cap, the queue numbers, the rate limit, the reply cap and the changed `get_setup`). Nothing here
  needs an api or cron deploy: rebuild the `mcp` image and recreate `mcp-http`.

## 10. 2026-12-24 (night): reliable MCP data — real outcomes, no exception text, queue counters

His words: "Id prioritize the live-feed instability (32 disconnects/hour), correct exchange-based close-outs and
reliable MCP data before adding more scans", and "Retain bounded concurrency and instrument queued calls".

- **Caps unchanged**: in-flight 4, queue 8, wait 20 s, every bucket as in §2.4.
- **Real audit outcome.** Until now a request the SDK itself refused (foreign Host 421, bad Accept 406, a JSON-RPC
  error) was audited `outcome=ok`. It now says what happened (§2.5). The guard keeps at most 131,072 B of the reply
  (`OUTCOME_PEEK_BYTES`, MINE) to read it; a longer reply is a result, so it stays `ok`.
- **No exception text to the client.** A tool that raises used to have its exception text echoed by the SDK
  (`str(exc)`: a message can carry a path, a URL or a value). It now answers `isError: true` with one fixed text
  (`server.TOOL_ERROR_TEXT`), on stdio and HTTP alike. The server log carries `tool <name> raised exc=<Class>` only.
  The audit line says `outcome=tool_error`.
- **Queue counters since start** (`http_guard.QueueStats`): `queued_n` (calls that had to wait), `served_after_wait_n`
  and their wait `wait_ms.p50 / p95 / max` (nearest rank, whole ms), `busy.queue_full`, `busy.wait_expired`,
  `left_while_queued_n`, `cancelled_while_queued_n`, plus `inflight` and `queued_now`. Served as `queue` in `/healthz`
  and logged once a minute as one `mcp_http_queue …` line (a daemon thread started by the first request). No
  principal, no config value, no secret in either. They reset when the container restarts.
- **No Massive key in `mcp-http`**: the service env, `Dockerfile.mcp` and its base `backend/Dockerfile` name no
  `MASSIVE*` variable, `.dockerignore` keeps `.env` out of the image, and `mcp_rs` reads no such name
  (`tests/test_mcp_reliable_data_2026_12_24.py`). Read-only, as before.
- Public tool behaviour is identical except the error text of a raising tool. Deploy = rebuild the `mcp` image and
  `up -d --no-deps --force-recreate mcp-http` (HIS step); no api or cron deploy.

## 11. 2026-12-24 (night): the ninth tool, SEPA Short Term (spec sepa_short_term v2.1 §7 WP-6)

His word: "Keep the MCP read-only; no paid Massive key in the public-facing container. Retain bounded concurrency and
instrument queued calls."

- **Nine tools.** New: `get_scan_rules(rule_id="")` (the SEPA Short Term ruleset; reads no store). New section:
  `get_ticker_context(symbol, section="short_term")` (that one name's research rows, market state null). Details:
  `docs/mcp_read_only.md` §9. The allow-list is still `tools.TOOL_ARGS`, so health answers `"tools": 9`.
- **Limits unchanged:** in-flight 4, queue 8, wait 20 s. Every call, the new tool included, carries `wait_ms` in its
  audit line.
- **No Massive key** in this service: `mcp-http` names no provider key and no `env_file`; the new code loads no
  Massive client (tested).
- Deploy is HIS step: rebuild `mcp`, then `up -d --no-deps --force-recreate mcp-http`; ChatGPT refreshes the
  connector.

## 12. Open mode (no login): a second service, `mcp-open`

Ajay, 2026-12-29: "yes remove it" (the login), then "I just need the existing stocks info to be exposed via MCP.. to
other agents not the entire app". Built; **not started by the build**. The guide for the agents that use it:
`docs/mcp_open_api.md`.

### 12.1 Two addresses

| | `mcp-http` (the full service) | `mcp-open` (stock info) |
|---|---|---|
| On this Mac | `http://127.0.0.1:8765` | **`http://127.0.0.1:8766/mcp`** |
| Public | its own hostname, behind Cloudflare Access (§5) | none today; later `https://<open-mcp-host>/mcp` (§12.5) |
| Login | **always**: Cloudflare Access and the origin JWT check | none |
| Tools | all ten | `get_ticker_context`, `get_breakout_history`, `get_quote` |
| `MCP_HTTP_AUTH` in compose | the literal `access` | the literal `open` |
| Compose profile | `mcp-http` | `mcp-open` |

- One process has one mode, so the open server is its own container. Starting, stopping or removing it does not touch
  `mcp-http`, its connectors or its login.
- Neither mode is read from the shell or an env file: no stray variable can open the full service.
- Same image and same hardening as `mcp-http` (read-only root, tmpfs, no capabilities, 0.5 CPU, 512 MB). It gets no
  `CF_ACCESS_*` name, no allow-list and no provider key.
- **No public host set = this Mac only.** The Host check then passes `127.0.0.1` and `localhost` with a port, nothing else
  (421). `/healthz` says `"public_host": "not_set"`. A value that is not a bare hostname = 503 `not_configured` and
  `"public_host": "invalid"`.
- A web page open in a browser on this Mac cannot read it: its `Origin` is refused (403) unless it is listed in
  `MCP_OPEN_ALLOWED_ORIGINS`, and a page that points its own name at 127.0.0.1 fails the Host check.

### 12.2 What it exposes, and what stays protected

Any program on this Mac (and, after §12.5, anyone who knows the public address) can call, without a login:

| Tool | Open mode serves |
|---|---|
| `get_ticker_context` | daily / weekly bars, indicators from them, earnings, dilution / splits, short interest, news headlines, SEC filings |
| `get_breakout_history` | the past volume breakouts of one name, with the app's own volume reads (§12.6) |
| `get_quote` | the last stored trade with its age |

- **Left out:** the SEPA scan row, the zones, the board events (`ticker_context.OPEN_DROPPED_BLOCKS`) and section
  `short_term`. They are not even read. A new block that nobody classified is left out too.
- **Left out inside the served blocks** (`ticker_context.OPEN_FIELDS`, `breakouts.OPEN_CLIMAX_KEYS`): the squeeze rating,
  the news YES / NO label and impact class, the liquidity verdict with its reason, and the climax read's sentence
  ("watch for …", "sell into strength"). `short_interest` and `news` serve named fields only, so a new stored field is
  never published by itself.
- **The other seven tools** are not listed by `tools/list` and are refused (400 `unknown_tool`) before any tool code.
- **`MCP_HTTP_OPEN_TOOLS`** widens or narrows the set (comma list; empty = the three). One unknown name → 503
  `bad_open_tools`, nothing served. Even then his broker list changes no order and no mark, and `list_signal_events`
  carries no delivery block. **Still visible if he adds `list_signal_events` or `get_entry_context`:** the event type
  `aplus_not_rung` and the `#…` ending of an event id (`events_today.ids` in `get_entry_context`) say that no push went
  out. Not closed here.
- **In the server itself** any `MCP_HTTP_AUTH` word other than `access` or `open` → 503 `bad_auth_mode` on every path but
  `/healthz`.
- **Same as `mcp-http`:** read-only, `POST` only, the Host and Origin lists, the body cap, strict JSON, the method
  allow-list, the queue, the time limit and every rate limit of §2.4.
- **Rate buckets** are per client address (`Cf-Connecting-Ip`, believed only from the tunnel side; else the TCP
  peer). The address is turned into a salted hash that changes at every start; it is never stored or logged. The audit
  line says `principal=anon:<10 hex>`. An IPv6 address counts as its /64 network. **All agents on this Mac share one
  bucket:** a burst of 20 requests, then one every 2 seconds.
- **Order in open mode:** the caller's own bucket first, then the shared ones (20 then 10 per second; 60 then 2 per
  second). One address over its limit gets `rate_limited` and takes nothing from the others. A caller with many
  addresses (or many IPv6 networks) can still use up the shared buckets, and then everybody gets 429. The buckets count
  HTTP requests: connecting and `tools/list` count too.
- **Unfinished requests:** the whole body must arrive within 5 seconds (`http_guard.BODY_READ_SEC`, not measured), else 408
  `body_timeout`; an answer given before the body was read closes the connection. uvicorn holds 16 connections, so one
  burst of 16 unfinished requests can still answer 503 to the others for up to 5 seconds. A connection that never sends
  its headers has no deadline here (uvicorn); that needs a direct connection to the local port (that the tunnel passes
  on complete headers only is expected, not verified). `access` mode has none of these three changes.
- A `Cf-Access-Jwt-Assertion` header is ignored, and Cloudflare's certificates are never fetched.
- `/healthz` adds `"auth": "open"` and `"public_host"`, and counts the served tools; a refusal adds `"error"`. The
  start-up line adds `auth=open tools_n=3 refusal=-`.

### 12.3 Start it on this Mac (local use; his OK)

The deploy tree must have this change first. The build makes the shared image and restarts nothing. The private env file
gives this service only `MCP_MONGO_URL` (and `MCP_HTTP_OPEN_TOOLS`, `MCP_OPEN_PUBLIC_HOST`, `MCP_OPEN_ALLOWED_ORIGINS`
if they are ever put there); the Access values in it are not passed on.

```bash
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml -p cheetah-market-app --profile mcp build mcp
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml --env-file /Users/ajay/.cheetah/mcp_http.env -p cheetah-market-app --profile mcp-open up -d --no-deps --no-build mcp-open
curl -s http://127.0.0.1:8766/healthz
```

- Health must say `"configured":true`, `"auth":"open"`, `"tools":3`, `"public_host":"not_set"`.
- Then the three curl lines of `docs/mcp_open_api.md` §1. Agents use `http://127.0.0.1:8766/mcp`: no tunnel, no login.
- Two tools only: put `MCP_HTTP_OPEN_TOOLS=get_ticker_context,get_breakout_history` in front of the `up` command.
- `--no-deps` always (never recreate `mongo`), and never through `deploy-cheetah-main.sh` (no `build:`).
- After a later deploy that rebuilds the image, this service keeps the old code until the `up` line runs again with
  `--force-recreate` added.

### 12.4 Stop and revoke

`stop` ends all access at once, local and public. It stays stopped after a Docker or Mac restart, until the next `up`.
`rm` also removes the container. `mcp-http` keeps running.

```bash
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml --env-file /Users/ajay/.cheetah/mcp_http.env -p cheetah-market-app --profile mcp-open stop mcp-open
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml --env-file /Users/ajay/.cheetah/mcp_http.env -p cheetah-market-app --profile mcp-open rm -f mcp-open
```

- There is no login, so one single agent cannot be revoked: stop the service, or remove the public hostname (§12.5) and
  keep the local use.
- While it is running, a Docker or Mac restart starts it again (`restart: unless-stopped`).

### 12.5 A public address (Ajay himself, after hours; not needed for agents on this Mac)

Restarting the tunnel interrupts the public site for a moment, so do this outside market hours. Read §12.6 and §12.7
first. `<open-mcp-host>` = the hostname he picks. It is a new one; the full service keeps its own.

1. **Origin.** Give the host in the shell for this one command:

   ```bash
   MCP_OPEN_PUBLIC_HOST="<open-mcp-host>" docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml --env-file /Users/ajay/.cheetah/mcp_http.env -p cheetah-market-app --profile mcp-open up -d --no-deps --no-build mcp-open
   curl -s http://127.0.0.1:8766/healthz
   ```

   Health must say `"public_host":"set"`. A later `up` without the variable returns to local only.
2. **Tunnel config.** Back it up as in §5 T1 (a new file name). Add this rule above the catch-all, with **no**
   `originRequest` block, and leave the full service's rule as it is:

   ```yaml
     - hostname: <open-mcp-host>
       service: http://127.0.0.1:8766
   ```

3. **Validate**, as in §5 T3. The second line must print `127.0.0.1:8766`.

   ```bash
   /opt/homebrew/bin/cloudflared tunnel --config /etc/cloudflared/config.yml ingress validate
   /opt/homebrew/bin/cloudflared tunnel --config /etc/cloudflared/config.yml ingress rule "https://<open-mcp-host>/mcp"
   ```

4. **DNS and restart.**

   ```bash
   /opt/homebrew/bin/cloudflared tunnel route dns pounce "<open-mcp-host>"
   sudo launchctl kickstart -k system/com.cloudflare.cloudflared
   ```

5. **Cloudflare Access:** create no application for this hostname, and check that no wildcard application covers it. The
   application of the full service stays as it is.
6. **Check** from another network with the three curl lines of the guide, with the new host in the URL. Then check that
   the pounce site answers and that the full service still asks for its login.

**Close it again:** the `up` command of §12.3 without the variable (the public name then gets 421 at once, local use goes
on). Then remove the rule and the DNS record, after hours.

### 12.6 Two open decisions (HIS CALL)

1. **`get_quote` can hint at which names the app is streaming.** The stored-trade cache is filled for a mixed set: the
   default names, the top scan names, the names someone is viewing and the portfolio holdings. A trade age of seconds on
   a quiet ticker says "it is in that set"; nothing in the reply says which part. Either accept it, or serve without the
   tool: `MCP_HTTP_OPEN_TOOLS=get_ticker_context,get_breakout_history`.
2. **`get_breakout_history` serves the app's own breakout reads**: `latest_emerging`, `hands`, `strength` /
   `accumulation_score`, and `climax_distribution` without its sentence.

Both matter little while only agents on this Mac can reach the service. Decide them before §12.5.

### 12.7 The market-data licence

Whether the market-data subscription covers serving these numbers on an open address has not been checked. The detail
is in the owner's private notes. Opening a public address is the owner's decision.

### 12.8 What was not verified

- `mcp-open` was never started from compose. The open mode ran only in tests and in a throwaway container with no network
  and no database. The public path is **not verified**; nothing was deployed, restarted or changed in Cloudflare.
- That Docker Desktop shows every agent on this Mac to the server as one address (one shared bucket): expected, not
  checked.
- Whether Cloudflare sends `Cf-Connecting-Ip` for a new hostname as expected, whether a bot check gets in the way of
  agents, and whether a wildcard Access application exists.
- How ChatGPT and Claude behave with a no-authentication connector.
- Whether `MCP_MONGO_URL` points at a read-only Mongo user. Until it does, read-only is enforced by code only
  (`docs/mcp_read_only.md` §6), which matters more with no login.
- The rate limits under real load from many agents, and whether Cloudflare holds back unfinished request bodies.
- **Known, not changed:** `/healthz` and refused requests each write a log line without a limit. A flood can push older
  audit lines out of the rotated logs. A program on this Mac can send its own `Cf-Connecting-Ip` and so get its own
  bucket; the shared buckets still hold.
