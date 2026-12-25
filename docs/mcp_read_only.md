# 🔌 Read-only MCP (`pounce-ro`), 2026-12-24

Ajay, 2026-12-23: "Yes to all lets build it.. Try to reduce external subscriptions for this".

New external subscriptions: **none**. It uses Docker Desktop, compose and OpenSSH only.
This stdio path needs no Cloudflare Access, no hosted MCP, no auth service and no new domain. The optional remote mode
(2026-12-24) adds a Cloudflare Access app (Zero Trust Free) on its own hostname: `docs/mcp_remote_http.md`.

Code: `backend/mcp_rs/` (server), `backend/Dockerfile.mcp` (image), `scripts/mcp_stdio.sh` (the one entry),
service `mcp` in `docker-compose.yml` (profile `mcp`).
Remote mode (Streamable HTTP behind Cloudflare Access, service `mcp-http`): see `docs/mcp_remote_http.md`.

---

## 1. What it is

- It serves **nine read-only tools** (three until 2026-12-24 evening, §8; eight until the SEPA Short Term build,
  §9): `list_setups`, `get_setup`, `source_status`, `list_signal_events`, `get_entry_context`, `get_ticker_context`,
  `get_breakout_history`, `list_board`, `get_scan_rules`.
- It is **not an order path**. It has no write tool and no scan trigger.
- It serves **no live price**.
- It **never calls the api** and never starts a scan. It reads the Gajjala and Luk boards, their stored events and
  the lists as they are stored in Mongo.
- This service (`mcp`) runs over **stdio**, with no port. The separate service `mcp-http` serves the same nine tools
  over Streamable HTTP on `127.0.0.1:8765` behind Cloudflare Access (`docs/mcp_remote_http.md`).
- Each Claude Code session starts its own short-lived container (`docker compose run --rm`).
  The container ends when the session closes stdin.

---

## 2. Tool schemas

### 2.1 The envelope (one shape for every tool)

Updated 2026-12-24 (night) to the built contract, `backend/mcp_rs/envelope.py` (`SCHEMA_VERSION`, `STATUSES`,
`LIMITS`, `DATA_CAP_BYTES`, `WIRE_CAP_BYTES`). `tests/test_mcp_reliable_data_2026_12_24.py` pins this section to
those constants, so it cannot drift again.

```
{ "schema_version": "2", "tool": str, "as_of": "<UTC ISO, server clock at serve>", "status": STATUS,
  "error": {"code": str, "message": str, ...} | null,
  "source": {"board": "gajjala"|"luk"|null, "sub": str|null, "side": "long"|"short"|null, ...},
  "freshness": {...} | null, "coverage": {...} | null, "market_session": {...} | null, "data": {...} | null,
  "limits": [str, ...], "notes": [str, ...], "null_reasons": {field: reason} }
```

- STATUS ∈ `ok | stale | empty | partial | fault | unavailable | unsupported_sub | not_on_board | bad_argument | no_data`.
- Statuses that set `is_error=True` on the result: `unavailable`, `fault` and `bad_argument`.
- **`no_data`** (not an error): the source has nothing stored for this question. Its note: "nothing stored — this
  is not a no-signal". It is never a no-signal, and never `empty`.
- **`unavailable`, `partial` and `fault` are never reported as `empty`.**
  - `empty` means a valid read with zero rows and zero read faults.
  - `partial` means the build returned, but its `ReadLog.faults` is non-empty. The faults are listed as `[{coll, op, error_class}]` with no messages.
  - `fault` means the builder raised, timed out, or Luk returned `fault: True`.
  - **A refused write is a `fault`**, code `write_refused`, with `error.message` listing `[{coll, op}]` only. A builder that tried a write and swallowed the `PermissionError` must never read `ok`. Precedence: `write_refused` beats every other code.
- `error` may carry extra keys beside `code` and `message` (`allowed`, `did_you_mean`, `retry_after_sec`).
- `market_session` = the ET calendar day of the serve time (not the board's session): `date, market_day,
  closed_reason, half_day, regular_open_utc, regular_close_utc, extended_close_utc, phase, scanner_window {open_utc,
  close_utc, is_open}, trade_window {open_utc, close_utc, is_open, rule}, note, reason`. On a closed day the times and
  both windows are null and `reason` says why. `null` only when the calendar read itself failed.
- `limits` holds these fixed sentences (`envelope.LIMITS`):
  - "stale trips only inside the window".
  - "Gajjala window closes 20:05, Luk 16:05; after close `stale` is always false".
  - "Luk longs cap 40; capped_n is served from the pass doc of the served session only".
  - "no_data = nothing stored for the question — this is not a no-signal".
  - "names not on the board were not necessarily screened".
  - "a Luk pass whose loads all failed can still read ok".
  - "Mongo can drop mid-build after a good ping".
  - "no live price is served".
  - "pass age is computed by this server at serve time".
- NaN and ±Inf become `null`. Datetimes become ISO UTC strings.
- Output must pass `json.dumps(allow_nan=False)`.
- **Size caps:** at most 24,000 B of serialized `data` (`DATA_CAP_BYTES`), and the whole serialized tool result
  (the envelope as text AND as structured content) at most 60,000 B (`WIRE_CAP_BYTES`). A list that does not fit
  ends its page at the cut and `next_cursor` goes on from there, so nothing is lost. A reply still over the cap is a
  `fault`, code `reply_too_large`. (Until 2026-12-24 evening: schema `"1"`, 200 KB, cards past the cap dropped.)
- **A tool that raises** (2026-12-24 night) answers one text item with `isError: true` and the fixed text "the tool
  failed on the server; nothing was served (the detail is in the server log only)" (`server.TOOL_ERROR_TEXT`). The
  exception's own text is never sent; the server log carries the tool name and the exception class only.

### 2.2 How every tool runs

**validate arguments (no DB call) → `acc.ping()` (fail → `unavailable`, builder never called) → read/build under one `threading.Lock` with a wall timeout of 25 s (timeout → `fault`, code `timeout`) → envelope**.

Argument rules:
- Arguments are declared loosely and checked inside the tool.
- Wrong type, `None`, `bool` for an int, a non-integral float, an out-of-range value, an unknown key, or an unknown board/sub → `bad_argument` with a coded message and zero DB calls.
- A float that is a whole number, such as `24.0`, counts as 24. A string such as `"24"` is refused.
- **There is no `owner`, `live`, `today` or `variant` parameter.** Any such key is an unknown key, so `bad_argument`.

### 2.3 `list_setups(board: str, sub: str = "", limit: int = 24, cursor: str = "", side: str = "")`

- Allowlist, read at call time from the source constants, never typed twice:
  - gajjala = `GC.SETUPS + ("potential",)`, i.e. bull_flag, kiss_fly, horizontal_fade, intraday_vcp, reversal_squeeze, potential.
  - luk = `LC.SETUPS + (LC.LUK_SHORT_SUB,)`, i.e. pullback_reversal, opening_range_high, inside_day_pdh, shorts.
  - An empty `sub` means the board's `DEFAULT_SUB`.
  - Any other real sub of that board → `unsupported_sub`, with zero DB calls. Anything else → `bad_argument` (code `unknown_sub`).
  - The "real subs" set is derived, never typed: gajjala = `{k for k, _e, _l in GC.SUBS} | {GC.PAST_APLUS_SUB, GC.STOCKFESSOR_SUB}`; luk = `{k for k, _e, _l in LC.SUBS}`.
- `limit` ∈ 1..`GC.TILE_LIMIT_MAX` (80), default `GC.TILE_LIMIT_DEFAULT` (24), both read at call time.
- `owner=False` is a literal at the call site.
- `data.cards` holds the **slim projection** of each served tile. Copy as served, never compute:
  - Fields: `symbol, setup, state, state_label, trigger, stop, side, entry_bar_t, read_at_text, read_at_from, not_reread, not_reread_text, last_closed_bar{t, c, frame}`.
  - A key the tile does not serve → `null` plus a `null_reasons` entry. It is never 0.
- Any `live*` key (`live_price`, `live_level`, …) is **dropped** from the output, with a note. No live price is ever served.
- `freshness` is copied from the payload's `pass` / `scan` blocks: `pass_at`, `stale`, `stale_after_sec`, `bars_through_et`, `window_open`/`in_window`, `session`, `warming`. The server adds `pass_age_sec` with `computed_by: "mcp"`.
- `coverage` holds `shown_n`, the served counts (raw), `cap`, `truncated_n` and the pass coverage of `mcp_rs/fresh.py` (`COVERAGE_KEYS`: `capped_n` from the pass doc of the served session only, else `null` with a `null_reasons` entry). Paging is in `data.page` (§8.3).
- Luk counts are `int(... or 0)`, so they get `counts_zero_may_mean_unknown: true`.
- **Luk with 0 cards and all counts 0 → status `empty`, plus the note "possibly failed pass: 0 cards and 0 counts (a Luk pass whose loads all failed reads ok)".**
- A served sub ≠ the requested sub → `fault`, code `sub_mismatch`.
- Status precedence: fault > partial > stale (the payload's own `stale` is true) > empty > ok.

### 2.4 `get_setup(board: str, sub: str, symbol: str, cursor: str = "")`

- `symbol` must match `^[A-Z][A-Z0-9.\-]{0,9}$` after `strip().upper()`. Anything else → `bad_argument`.
- Builds with `focus=symbol, limit=GC.TILE_LIMIT_MAX` and returns the ONE matching tile.
- `data.card` is the slim projection. `data.tile` is the full served tile, scrubbed, with live keys dropped. `data.tile` goes under the size cap.
- If the symbol is absent: `not_on_board`, with the note "not on this board — says nothing about whether the name was screened".

### 2.5 `source_status()`

- No arguments; any argument → `bad_argument`.
- Returns `{mongo_ping: bool, error_code}` (no host, no URL, no db name).
- For each of (gajjala, DEFAULT_SUB), (luk, DEFAULT_SUB) and (luk, shorts): one build with `limit=1`, reporting `pass_at, pass_age_sec, stale, window_open, status`.
- Nothing about the entry feed.
- Ping fail → status `unavailable`, with no builds.

### 2.6 Example envelopes (shape only)

Values in `<…>` are placeholders, not real board data. Lists are shortened with `…`.

`list_setups(board="gajjala", sub="bull_flag", limit=24)`:
```json
{"schema_version": "2", "tool": "list_setups", "as_of": "<UTC ISO>", "status": "ok", "error": null,
 "source": {"board": "gajjala", "sub": "bull_flag", "side": null},
 "freshness": {"pass_at": "<ISO>", "stale": false, "stale_after_sec": "<n>", "bars_through_et": "<ISO>",
               "window_open": true, "session": "<session>", "warming": false,
               "pass_age_sec": "<n>", "computed_by": "mcp"},
 "coverage": {"shown_n": "<n>", "limit": 24, "at_limit": false, "cap": null, "capped_n": null,
              "unscreened_n": null, "coverage_known": false, "truncated_n": 0},
 "market_session": {"date": "<YYYY-MM-DD>", "market_day": true, "phase": "<phase>", "…": "…"},
 "data": {"cards": [{"symbol": "<SYM>", "setup": "bull_flag", "state": "<state>", "state_label": "<label>",
                     "trigger": "<as served>", "stop": "<as served>", "side": "long", "entry_bar_t": "<as served>",
                     "read_at_text": "<as served>", "read_at_from": "<as served>", "not_reread": false,
                     "not_reread_text": null, "last_closed_bar": {"t": "<as served>", "c": "<as served>", "frame": "<frame>"}}]},
 "limits": ["stale trips only inside the window", "…"], "notes": [], "null_reasons": {}}
```

`get_setup(board="luk", sub="pullback_reversal", symbol="<SYM>")` when the name is not on the board:
```json
{"schema_version": "2", "tool": "get_setup", "as_of": "<UTC ISO>", "status": "not_on_board", "error": null,
 "source": {"board": "luk", "sub": "pullback_reversal", "side": "long"},
 "freshness": {"pass_at": "<ISO>", "stale": false, "pass_age_sec": "<n>", "computed_by": "mcp", "…": "…"},
 "coverage": null, "market_session": {"date": "<YYYY-MM-DD>", "…": "…"}, "data": null,
 "limits": ["…"], "notes": ["not on this board — says nothing about whether the name was screened"],
 "null_reasons": {}}
```

`source_status()` when Mongo does not answer:
```json
{"schema_version": "2", "tool": "source_status", "as_of": "<UTC ISO>", "status": "unavailable",
 "error": {"code": "mongo_unreachable", "message": "<coded text, no host, no URL>"},
 "source": {"board": null, "sub": null, "side": null},
 "freshness": null, "coverage": null, "market_session": {"date": "<YYYY-MM-DD>", "…": "…"},
 "data": {"mongo_ping": false, "error_code": "mongo_unreachable"},
 "limits": ["…"], "notes": [], "null_reasons": {}}
```

The exact `data` keys of `source_status` are whatever `backend/mcp_rs/tools.py` serves; the shape rule above is the contract.

---

## 3. Threat model

- **Assets:** board data (Gajjala and Luk tiles as stored in Mongo).
- **Who can reach it:**
  - (a) Any process on the Mac that can run `docker`. Such a process can already read Mongo, so the MCP adds no new reach.
  - (b) The holder of the Ubuntu SSH key. That key can start only this server (§5).
- **Out of scope:** writes, the api, live prices.
- **Network:** the server's code only opens a Mongo client.
  The container is on the default compose network, so a compromised process inside it could still reach
  `api:8000`, `depth` and the internet.
  Closing that needs an `internal: true` network that `mongo` joins too, i.e. an edit to the `mongo` service.
  Not done: **HIS CALL**.
- **Container:** read-only root, `HOME=/tmp` on a 64 MB tmpfs, all capabilities dropped, `no-new-privileges`,
  0.5 CPU and 512 MB, no `env_file`, no ports, no volumes, no provider keys, runs as the `mcpro` user.
- **Residuals:**
  - Until the read-only Mongo user exists (§6), read-only is enforced by code (the read-only wrappers plus the
    `portfolio.store.set_db` hook), not by the database.
  - A builder path that opens its own `MongoClient` uses `MONGO_URL`. The server sets `MONGO_URL` to the
    read-only URL inside its own process once `MCP_MONGO_URL` is set.
  - Mac `sshd` must be on for the Ubuntu path. That is a new listening service on the Mac (**HIS CALL**).
  - At most 2 server containers run at once (the wrapper cap). Since 2026-12-24 evening (§8.6) the cap is real on
    the Mac: a lock slot is taken before the count. On a machine without `/usr/bin/lockf` (the Ubuntu box) it is the
    count only, and a race can still start one extra there.

---

## 4. Add it to Claude Code on the Mac (HIS step)

Register it in **ONE folder only**, then open a NEW session in that folder:

```bash
cd <his chosen folder> && claude mcp add --transport stdio --scope local pounce-ro -- /Users/ajay/clinet-test/cheetah-market-app/scripts/mcp_stdio.sh
```

- `--scope local`, never the user-wide scope: only sessions started in that folder load it.
  User-wide, every Claude Code session (each parallel workflow agent too) would start its own 512 MB container.
- Pick a folder that workflow agents do not use as their cwd (**HIS CALL**).
- Check: `claude mcp list` and `/mcp` from that folder.
- Remove: `claude mcp remove --scope local pounce-ro` from the same folder.
- Check during a workflow run: `docker ps --filter label=com.docker.compose.service=mcp` shows no more servers
  than his open sessions in that folder.
- The wrapper path is the PRIMARY tree, because `up` and `run` use the primary compose file.
  That tree must be on a main that contains this change.

---

## 5. Ubuntu over SSH (HIS steps)

- **S1.** On Ubuntu:
  `ssh-keygen -t ed25519 -f ~/.ssh/pounce_mcp_ro -C pounce-mcp-ro`
  A passphrase is his choice; with one, use ssh-agent.
- **S2.** On the Mac: turn on Remote Login for his user only
  (System Settings → General → Sharing → Remote Login → "Only these users"). A security setting: HIS action.
- **S3.** Append ONE line to the Mac's `~/.ssh/authorized_keys` (mode 600):

  ```
  restrict,command="/Users/ajay/clinet-test/cheetah-market-app/scripts/mcp_stdio.sh",from="<ubuntu LAN or tailnet IP>" ssh-ed25519 AAAA…<the .pub contents> pounce-mcp-ro
  ```

  - `restrict` turns off PTY, port, agent and X11 forwarding and `~/.ssh/rc` in one word,
    and also any option a newer sshd adds later. Listing each `no-*` option would miss those.
  - `from=` is optional but recommended.
  - sshd runs a forced command through his login shell, so it runs as `zsh -c '<command>'`,
    and **zsh reads `~/.zshenv` first**.
    Anything `~/.zshenv` prints to stdout corrupts the JSON-RPC stream.
    Anything it exports (for example `MCP_STDIO_DOCKER` or `PATH`) reaches the wrapper.
    Keep `~/.zshenv` silent (S7 checks it).
- **S4.** On Ubuntu, in ONE folder (every Ubuntu session that loads it starts a container on the Mac):

  ```bash
  claude mcp add --transport stdio --scope local pounce-ro -- ssh -T -i ~/.ssh/pounce_mcp_ro -o IdentitiesOnly=yes -o BatchMode=yes -o ServerAliveInterval=30 <mac-user>@<mac LAN or tailnet host> pounce-ro
  ```

  The last word is ignored by the forced command.
- **S5.** Negative checks:
  - `ssh -t …` gets no PTY.
  - `ssh -L 1:localhost:27017 …` is refused.
  - `ssh … 'cat /etc/passwd'` still only starts the server.
- **S6.** `sshd -T | grep -i -E 'acceptenv|permituserenvironment|passwordauthentication'`.
  Recommended: `PasswordAuthentication no` (**HIS CALL**).
  macOS sshd's default `AcceptEnv` is `LANG LC_*`, so a remote client cannot set `MCP_STDIO_DOCKER`.
- **S7.** `printf '' | ssh -T -i ~/.ssh/pounce_mcp_ro … | head -c 1 | od -c` prints nothing, or `{`.
  Any other first byte means `~/.zshenv` (or compose) is writing to stdout.
- **Limits:**
  - The Mac must be awake with Docker Desktop running (see the host-sleep note).
  - The docker CLI must be at `/usr/local/bin/docker` (check with `command -v docker`).
    Otherwise the wrapper default needs a follow-up change.

---

## 6. Read-only Mongo user runbook (HIS steps only)

Claude never types or sees a password: every `createUser` below uses `passwordPrompt()`.

### R0. What breaks when auth turns on (inventory, 2026-12-24, files only)

Every tool that connects with no credentials loses Mongo at R6.

Host-side tools that default to `127.0.0.1:27017` / `localhost:27017` with no credentials:

| Folder | Files |
|---|---|
| `backend/scripts` | `watch_float_probe.py:109`, `ssr_agreement.py:110`, `gajjala_loud_latency_2026_11_30.py:18,229`, `dm_frame_audit.py:154`, `moat_coverage.py:105`, `live_feed_blind_fraction.py:186` |
| `ops/` | none found |
| `macos/` | none found |
| `launchd/` | none found |
| `eod-audits/` (read-only grep) | about **760 files**, all under `eod-audits/research/` |

- In-container tools: about **32 files** under `backend/scripts` open `MongoClient(...)` or use
  `mongodb://mongo:27017` with no credentials (probes and studies run with `docker run … -e MONGO_URL=…`).
  They lose Mongo at R6 too, unless they are given a credentialed `MONGO_URL`.
- The full eod-audits file:line list was written outside the repo (it is not copied into this doc).
- DB names the code uses: `cheetah` (api, cron, the MCP). Scratch DBs used only by two test scripts:
  `cheetah_tape_scratch`, `cheetah_loudtest`.

### Passwords

Generate each one URL-safe and `$`-free, in his own terminal:

```bash
python3 -c 'import secrets;print(secrets.token_urlsafe(24))'
```

A `$` breaks the compose `.env` substitution, and `@ : / ? #` need URL-encoding.

### Steps

- **R1. Backup.**
  `docker compose -p cheetah-market-app exec mongo mongodump --gzip --archive=/data/db/pre-auth-$(date +%F).gz`
- **R2. Admin user** (while auth is still off):
  `docker compose -p cheetah-market-app exec -it mongo mongosh admin --eval 'db.createUser({user:"admin", pwd: passwordPrompt(), roles:[{role:"root", db:"admin"}]})'`
- **R3. App user:** `readWrite` on `cheetah`, plus every DB from R0 he still needs:
  `db.getSiblingDB("cheetah").createUser({user:"cheetah_app", pwd: passwordPrompt(), roles:[{role:"readWrite", db:"cheetah"}]})`
- **R4. MCP user:**
  `db.getSiblingDB("cheetah").createUser({user:"mcp_ro", pwd: passwordPrompt(), roles:[{role:"read", db:"cheetah"}]})`
- **R5. URLs.** In the PRIMARY tree's root `.env` (gitignored; mode 600), add
  `MCP_MONGO_URL=mongodb://mcp_ro:<pw, URL-encoded>@mongo:27017/cheetah?authSource=cheetah`.
  - api and cron set `MONGO_URL` literally in compose, and `environment:` beats `env_file`.
    So HIS follow-up is a small compose edit, `MONGO_URL: ${CHEETAH_MONGO_URL:-mongodb://mongo:27017}` for api and cron,
    plus `CHEETAH_MONGO_URL=…cheetah_app…` in the same root `.env`.
  - That edit is **NOT** made in this build (**HIS CALL**). Recreate api and cron after it.
    Credentials authenticate even while auth is not enforced (check it live).
- **R6. Enforce.** Add `command: ["--auth"]` to the `mongo` service, then `up -d mongo`.
  Verify api, cron and the MCP. Fix each host tool from R0.
  - **Gate: R6 only after** the api/cron `MONGO_URL: ${CHEETAH_MONGO_URL:-…}` edit is DEPLOYED and api and cron
    are seen connecting with credentials. Otherwise api and cron lose Mongo the moment `--auth` is on.
  - And only after the R0 tools he still needs are fixed, or he accepts losing them (**HIS CALL**).
- **Rollback:** remove `--auth` and `up -d mongo`. The users can stay.

---

## 7. Build and run (HIS deploy)

- The usual api deploy comes first: `Dockerfile.mcp` is `FROM cheetah-api:latest`.
- Then build the MCP image:

  ```bash
  docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml -p cheetah-market-app --profile mcp build mcp
  ```

- Then the read-only-root check (must exit 0):

  ```bash
  docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app --profile mcp run --rm -T --no-deps mcp python -c "import chart_maps.gajjala.scanner, chart_maps.gajjala.tab, chart_maps.luk.tab"
  ```

- Do **NOT** pass `mcp` to `deploy-cheetah-main.sh`. Its `up -d` would start a detached server that exits on EOF.
  Harmless but pointless.
- `backend/mcp_rs/constraints.txt` is seeded from the prototype venv. After the first good build, replace it with
  `docker run --rm --entrypoint pip cheetah-mcp:latest freeze` (the mcp closure only) in a separate change.
- **Rollback:** `claude mcp remove --scope local pounce-ro`, delete the authorized_keys line,
  `docker image rm cheetah-mcp:latest`.

---

## 8. 2026-12-24 (evening): execution + research context — eight tools

Ajay, 2026-12-24, after the first ChatGPT session: the agent needs the signal history (a card that rolled forward
lost its A+ plan), the context around an entry, the ticker's breakouts and the other lists, without 503s and without
an 80 KB reply. Spec: `mcp-ctx` (session scratchpad), packages WP-1 … WP-6.

Still: **read-only**, no order / alert / push / seat / broker tool, **no live prices, no orders**, never a scan from a
read, the `ReadColl` allow-list and the read-only guard unchanged.

### 8.1 The eight tools

| Tool | Arguments | What a missing row does NOT mean |
|---|---|---|
| `list_setups` | `board, sub="", limit, cursor="", side=""` | a name not listed was not necessarily screened (see `coverage`) |
| `get_setup` | `board, sub, symbol, cursor=""` | `not_on_board` is not "not screened". **The first reply has no bars; follow `next_cursor` for them.** |
| `source_status` | none | runs no scan; it reads the stored pass docs |
| `list_signal_events` | `since, strategy="all", types="", symbol="", limit=20, cursor=""` | a missing event is not proof nothing happened: `coverage.not_stored` lists what is never stored |
| `get_entry_context` | `symbol, strategy, setup=""` | `no_data` = not read by this scanner today, not a no-signal; `quote` is always null (no quote source here) **Luk rows (2026-12-25):** `state` is the served state, the same as `list_setups`; `native_state` is the stored one; `history_only` / `history_text` mark an entry bar after the close. |
| `get_ticker_context` | `symbol, section="summary", cursor=""` | news covers medical catalysts and the overnight watch only; absence is not no news |
| `get_breakout_history` | `symbol, cursor=""` | none listed = none in the stored window; `institutional` is a volume label, not ownership |
| `list_board` | `board, limit=20, cursor=""` | `no_data` (nothing stored, e.g. Stock Fessor never ran) is never `empty` |

- `list_setups` subs: the tool schema lists them per board, built from `GC` / `LC` through `tools.served_subs`;
  `luk/track_record` is served (`side` = `long` default / `short`, only there). The board's own label also works
  (`Bull Flag` → `bull_flag`). An unknown word → `unknown_sub` with `error.allowed` and `error.did_you_mean`; the
  word is never echoed or logged.
- `list_signal_events`: `strategy` ∈ `all | gajjala | luk | luk_long | luk_short | stockfessor`; `types` ∈ `aplus,
  aplus_again, aplus_not_rung, potential, potential_again, stopped, exit, setup_invalid, state_change`; empty = all but
  `setup_invalid` and `state_change`. `setup_invalid` = a setup that failed before or after a signal, **not a
  stop-out**; ask for it by name. `since` filters on when the event was published, else detected — not on the bar
  time. `limit` 1..100.
- `get_entry_context`: `strategy` ∈ `gajjala | luk_long | luk_short | stockfessor`.
- `get_ticker_context`: `section` ∈ `summary | daily_bars | weekly_bars` (the bar sections page).
- `list_board`: `board` ∈ `stockfessor | dual_momentum | explosive_growth | antonacci | antonacci_industries` (the
  last two: §10, 2026-12-25).

### 8.2 `no_data`
A new status, not an error: the source has nothing stored for this question. Its note: "nothing stored — this is not
a no-signal". `empty` still means a valid read with zero rows. Every null field has a `null_reasons` entry (in a list:
one entry per field, not per row).

### 8.3 Cursors and events
- Every list answers `page = {limit, returned_n, total_n, has_more, next_cursor}`. Pass `next_cursor` back unchanged.
  A cursor carries no authority and is strictly checked: a tampered or foreign one → `bad_argument` `bad_cursor`,
  changed filters → `cursor_mismatch`, a board that moved on → `cursor_expired` ("start again without a cursor").
  A page never mixes two passes or two builds.
- **Dedupe events by `event_id`.** A Luk regrade can send the same exit again with the same id; ids never use a list
  position. An entry the scanner itself overwrote in an overlapping write is lost in the store too.
- `list_signal_events` always returns `next_cursor`, also at the end, so an agent can poll with it; `has_more` says
  whether to call again now. Late writes (up to 900 s) are returned once, never lost. If too many events share the
  overlap window → `overlap_too_large` with `retry_after_sec`, and the same cursor stays valid.

### 8.4 Bars: closed, partial, `closed_basis`
- A daily bar is **closed** only when the record was written at least the settle time after that day's close
  (13:00 ET on a half day). Otherwise it is served apart as `partial: true, partial_as_of`, today or an earlier day.
- `closed_basis` beside every last closed bar: `written_after_close` (that bar is the record's last bar and passes
  the rule) or `not_provable` (a later bar re-stamped the record; the bar is normally corrected the next day but the
  store does not say so). A `not_provable` bar is never called final.
- Breakouts and Dual Momentum keep the partial bar so their numbers equal the app's page, and say so.

### 8.5 Readers and egress
- Readers that used to open their own Mongo client (short interest, the price cache) get the process's read-only
  handle; a write through it is still refused and faults the call.
- **Egress is refused.** A reader that tries to fetch from the network (a cache miss) is refused and recorded; the
  reply says "{n} reader(s) tried to fetch; refused". No provider keys are in the container.

### 8.6 The stdio cap is real (Mac)
`scripts/mcp_stdio.sh` takes one of 2 lock slots (`/usr/bin/lockf -s -t 0` on fd 9, in
`${MCP_STDIO_LOCK_DIR:-/tmp/pounce-mcp-<uid>}`, mode 700, refused with exit 77 if it is not a directory this user
owns) before it counts running servers. The final `exec` keeps fd 9, so the slot is held until that server ends.
No slot → exit 75. **Effect: the 3rd and 4th Claude Code session are refused** (4 were open on 12-24). Without
`/usr/bin/lockf` (the Ubuntu box) only the count check runs, as before. The HTTP queue is in
`docs/mcp_remote_http.md` §9.

### 8.7 Acceptance run (real Mongo, read-only, throwaway container)

```bash
docker run --rm -i --cpus 1 -m 512m --network cheetah-market-app_default -v /Users/ajay/clinet-test/.wt-mcp-ctx/backend/mcp_rs:/app/mcp_rs:ro -v /Users/ajay/clinet-test/.wt-mcp-ctx/backend/chart_maps:/app/chart_maps:ro -e MONGO_URL=mongodb://mongo:27017 -e MONGO_DB=cheetah -e TZ=America/New_York cheetah-mcp:latest python - --date 2026-12-24 < /Users/ajay/clinet-test/.wt-mcp-ctx/scripts/mcp_ctx_acceptance.py
```

- It prints `PASS` / `FAIL` / `SKIP` per check (A1 … A15 of the spec) and exits non-zero on any FAIL. It never writes.
- A3 (XERS breakouts) also prints `A3_DIGEST {…}`. The same digest from the app's own function, run in the api
  container (sub-second; the UI runs the same call):

```bash
docker exec -i -w /app cheetah-market-app-api-1 python - --api-xers < /Users/ajay/clinet-test/.wt-mcp-ctx/scripts/mcp_ctx_acceptance.py
```

  The two `A3_DIGEST` lines must be equal. He compares the screen once.
- `gajjala_reads` / `luk_reads` keep 14 days, so A6 and A7 need a run by about 2027-01-06. A1, A2 and A8 do not
  expire. The frozen unit fixtures prove the same cases without live data.

---

## 9. 2026-12-24 (night): SEPA Short Term — nine tools (spec sepa_short_term v2.1 §7 WP-6)

His word, 2026-12-24 evening: "Keep the MCP read-only; no paid Massive key in the public-facing container. Retain
bounded concurrency and instrument queued calls." Research. Unmeasured. Not the strict 8/8 list.

| Tool / section | Arguments | What a missing row does NOT mean |
|---|---|---|
| `get_scan_rules` | `rule_id=""` | empty = the index (id, `rule_id@version`, section, labels, the UNMEASURED numbers, legal states); one id = its text, params, labels and sources. A rule is not a buy signal, and not a Minervini rule unless its label says BOOK or VIDEO |
| `get_ticker_context(section="short_term")` | `symbol` | `empty` = listed in no section (`not_listed` counts the detectors' `none` / `unreadable`): not a failed screen, not a no-signal |

- **One engine.** `section="short_term"` runs `sepa.short_term.build.build` + `serve` — the same detectors,
  `filters.cap`, the reviewed deal file and `rules_sha` as `GET /sepa/short-term` — over that one name: its stored
  closed bars (`bars_ro.load_meta` → `bars.closed`, the one closed-bar rule) and its RS from `candidate_snapshots` of
  the latest `scan_runs` doc. `get_scan_rules` serves `sepa.short_term.rules.public()`: the same `rules_sha` as the
  route and `docs/sepa/short_term_rules.md` (a test pins all three).
- **The market state is null, with a reason.** The page reads it from `setups.universe.is_bull_regime`, which can
  fetch and store SPY / QQQ / VIX; this server never calls it. So no row in the MCP reply is capped for a
  correction: a Ready or Buy-ready there is **before** the market cap, and the page shows it as Watch while the
  market is in correction. There is no argument to set it (`regime` is an unknown key).
- Every other cap applies as on the page: a pending, contested or suspect cash deal, the tripwire, over 3% or
  `EXT_MAX_R` above the pivot, a stop over 10% away, no stop under the pivot, under a falling 200-day, a possible
  split. `page_default` per section says what the page's default switches would hide (`hidden_by`).
- One name per call. **No list tool**: 2,700 names per call do not fit this server's time and memory, and storing the
  list needs a write (spec §9 #7). No bid / ask is read: spread "not checked". No `as_of`, `live` or `date`
  argument: the reply is the last closed session, never later bars. A cursor is refused (`cursor_not_allowed`).
- Earnings and dilution come through this server's own read-only handle (`earnings_calendar`,
  `board_metrics.snapshot(db=…)`), never a module's own Mongo client. A reply over 24,000 B of `data` drops the
  largest rows' `facts` first (`facts_cut`, with a note).
- **2026-12-24 refix.** The splits on file come from `si_share_basis` (`splits.rows`) through this server's
  read-only handle: one find (`build.load_splits(db=…)`). `data.splits_on_file` says whether they were checked. A
  name whose last closed bar is older than the last session is `data.stale: true`. Sections 1–4 are not read for it,
  and a note says why. Not listed there does not mean a failed screen.
- `get_scan_rules` reads no store: no Mongo ping, no lock.
- **Limits unchanged:** 4 in flight, a queue of 8, 20 s wait (`mcp_rs/http_guard.py`); queued calls are timed by
  `wait_ms` in the audit line, for the new tool too. **No Massive key** in `mcp` or `mcp-http`: a test checks that the
  service names none and that the new code loads no Massive client.
- **Acceptance** (`scripts/sst_acceptance.py`, read-only): one projected `find` in the api container, the cases on
  this tree, and a check that this section gives the same rows as the page engine.

```bash
cd /Users/ajay/clinet-test/cheetah-market-app/backend && .venv/bin/python ../scripts/sst_acceptance.py --source live
```

- Deploy is HIS step, after `api` and `frontend`: rebuild the `mcp` image and recreate `mcp-http`. **ChatGPT must
  refresh the connector** to see the ninth tool.

---

## 10. 2026-12-25: Antonacci boards on `list_board` (spec antonacci 2026-12-24 §7, WP-M)

Research. Unmeasured. No proven edge. Two new names in the **existing** `list_board` tool, not a new tool:
`antonacci` (the candidate cards) and `antonacci_industries` (the industry ETFs). `tools.LIST_BOARDS` = `lists.BOARDS`.

- **Switch off = nothing read.** With `ANTONACCI_ON` False (the default, read on every call) both boards answer
  `no_data` with `data.state: "off"`; the database is not touched.
- **A stored snapshot only.** One `find_one` on `antonacci_snapshot`, newest `built_at` first, charts projected out.
  The doc is the page's own reply (`sepa.antonacci.api.antonacci_reply`, state `ready`) plus its `_id`. Nothing is
  rebuilt, re-ranked or re-gated here, and no market state is read. **No writer exists yet** (WP-L, needs HC-11), so
  today both boards answer `no_data` ("no Antonacci snapshot is stored") even with the switch on.
- States: no doc → `no_data`; a stored `error` board → `fault` (`source_fault` with its reason); built with no card
  → `empty` with the page's own `empty_reason`; else `ok`.
- **Rows.** `antonacci`: the page's cards, then its two folds, each row with `group` = `card | blocked_by_market |
  needs_deal_check` (the row's own `section` is SEPA Short Term's and is kept). `antonacci_industries`: every mapped
  ETF of the page's table, the shown ones first in the page's order (`shown`, and `detail` = the page's shown row).
  The card's `entry.size` words are dropped (no size field on this server); nothing else is changed. No chart series.
- **Ids** (spec §7, C25): `ant:{rules_version}:{SYMBOL}:{SST rule}:{pivot date}` and
  `ant-ind:{rules_version}:{basis}:{ETF}:{first confirmed date}`. The same setup keeps its id across rebuilds; a new
  rules version or basis is a new id. A row without its date gets `id: null` with a reason ("no stable id"), never a
  guessed date. **Today's page cards carry no `pivot_set_on`, so every candidate id is null** until the card carries
  it (an open item for WP-I / WP-L).
- **Header and freshness:** `snapshot_id, rules_version, basis, as_of, scan_generated_at, built_at, built_age_sec,
  bill_as_of, etf_as_of` (oldest shown ETF bar day, unless the snapshot carries its own), `spy_vs_bill`,
  `house_market_state`, `measured` ("UNMEASURED" unless the snapshot names a study verdict). Every null has a
  `null_reasons` entry. The page reply carries no scan stamp, so `scan_generated_at` is null with a reason.
- Dual Momentum on the same tool keeps WP-C's `served_version` and `id = dm:{version}:{scan_run_id}:{SYMBOL}`.
- Read-only guards, HTTP limits and the tool count are unchanged. No Massive module is loaded by these reads (a test
  runs them in a fresh process and compares `sys.modules`). Tests: `backend/tests/test_mcp_antonacci.py`.
- Deploy is HIS step. **ChatGPT must refresh the connector** to see the two new board names.

---

## 11. 2026-12-25: Dual Momentum v2 memo and fail-closed coverage (R2, package P2_dm_memo_r2)

Research. Unmeasured. Only while `DM_V2_ON` is on (False). Strict SEPA 8/8, the Gajjala lane, broker and risk code
are untouched.

**Superseded in part by §12:** a good stored status is no longer enough; the splits must have been read for every
judged day.

- **Memo key.** The v2 `dual_momentum` memo was keyed by the scan id and version only, so a new session or a split
  row stored after the first read was not seen until a new scan. v2 now also keys on the house calendar's last
  session at the call's `now` (`sepa.dual_momentum.last_session`, the engine's own reader), the newest
  `price_cache.cached_at`, and the `si_share_basis` record count + newest `splits.read_at` (`lists._dm_v2_key`). No
  time limit was added (none exists for this memo). A stamp that cannot be read = nothing served from, or kept in,
  the memo. **v1's memo is unchanged.**
- **Missing coverage never promotes a name (fail closed).** The one shared judge (`sepa.eligibility.judge`) blocks:
  no house session given → `session_not_read` (tag "last session not checked"); no splits read (no reader, or the
  read failed) → `splits_not_read` (tag "splits not read"); a per-name `split_record` that is not `on_file` (the name
  was never looked up in `si_share_basis`, or its lookup failed) → `splits_not_read`. Before this, the last two were a
  tag on an otherwise eligible name. A caller that passes no per-name record is blocked too (refix below; it was the
  tag "split lookup not checked" with no block).
- **The record comes from the one reader.** `sepa.dual_momentum.read_splits` (one find on `si_share_basis`) now
  returns the rows exactly as before plus `records` per asked name: `on_file` (a good splits read held, rows or none),
  `never_looked_up`, `lookup_failed` (the store's own status rule, `short_interest.share_basis.GOOD_STATUSES`). The
  page, Chart Maps and this server pass it; the Antonacci build does not yet (it reads
  `sepa.short_term.build.load_splits`), so its names carry "split lookup not checked".
- Measured 2026-12-25 (read-only): of the 2,105 names of the latest scan run, 684 have no `si_share_basis` record
  (never looked up) and are now blocked under v2; Antonacci's 750 mapped stocks: 160 with no record. Script:
  `backend/scripts/split_coverage_probe.py` (read-only finds, prints the counts; the run line is in its docstring;
  re-run 2026-12-25 gave the same 684 / 160).
- Tests: `backend/tests/test_r2_coverage_2026_12_25.py`.
- **Refix 2026-12-25 (review round): no per-name record = blocked.** The "split lookup not checked" tag above was a
  hole: the Antonacci build passed no record, so its 160 never-looked-up stocks could still be eligible and reach the
  `antonacci` board here. The judge now blocks (`splits_not_read`, tags "splits not read" + "split lookup not
  checked") any name with no record. The record is accepted two ways, both minted by `read_splits` only: the facts
  key `split_record`, or the rows themselves: `read_splits` now keys EVERY asked name with a
  `sepa.eligibility.SplitRows` list (its rows, `[]` = none on file) carrying that name's record, so a caller that
  copies `reader(syms).get(sym, [])` into facts "splits" (the Antonacci build's shape) carries it without a new
  fact. A plain list (`sepa.short_term.build.load_splits`, a test's `{}`) carries none. Until the Antonacci build's
  default reader is switched to `sepa.dual_momentum.read_splits` (`sepa/antonacci/build.py` `default_readers`, not in
  this package), **every Antonacci stock is blocked `splits_not_read`**: fail closed, never a pass. An explicit
  `split_record` fact wins over the rows' record.
- **Refix 2026-12-25 (final round): the Antonacci build's default splits reader is now
  `sepa.dual_momentum.read_splits`** (`sepa/antonacci/build.py` `default_readers`; still one read-only find). Names
  with a record on file are judged as before; a name never looked up (160 of 750 on the last probe) stays blocked
  `splits_not_read`; a failed read blocks every name. Tests: `backend/tests/test_antonacci_build.py`
  (`test_default_splits_reader_*`).

---

## 12. 2026-12-25: calendar and split coverage (Dot review, package B)

Research. Unmeasured. Only while `DM_V2_ON` / `ANTONACCI_ON` are on (both False). v1 is unchanged. This replaces what
§11 says about the per-name record: `split_record` / `SplitsOnFile.records` are gone.

- **No house session = market state not known.** When `last_session` gives nothing or raises, v2 served `risk_on` over
  stale prices (picks were already blocked). Now: state `unknown`, `risk_on` false, reason `session_not_read`, picks `[]`,
  "Research only: market state not known", on the page, Chart Maps and here (with a note). The same when SPY has no
  closed bar. The Antonacci build: no session = no industry active, no name eligible, no card; an SST entry's own session no
  longer stands in for the calendar's.
- **A splits read proves DAYS, not a name, and only a complete market-wide read is proof (2026-12-25, package S).**
  `sepa/split_coverage.py` (pure) asks: was every market day after the first judged bar, through the last session, read for
  splits? The one proof is the validated file of `sepa/split_market_read.py` (path in env `SPLIT_MARKET_READ`, set nowhere:
  every name is blocked). `si_share_basis.splits` (status `ok` included) and `ssr_rule_201` `corp|<day>` docs carry no reader
  version, so they never prove a day; a split they list still counts against the name.
  - Unknown otherwise, with one of: `old_record`, `old_day_reads`, `never_looked_up`, `lookup_failed`, `undated`,
    `malformed`, `page_full` (no market read on file; what is there instead), `market_refused` (the file failed a check),
    `starts_late`, `not_read_since` (the file does not reach that far), `unmapped` (a retired ticker, a spelling the stores
    do not share), `conflict` (the sources, or two rows of one day, do not agree).
  - A renamed ticker is looked for under its former and its own name over the whole interval. So are VSCO and VSXY, a rename
    the house knows but does not splice.
  - A row dated on a closed day inside the interval counts: it can make the name `conflict` or `malformed`.
  - Rows of all sources are merged and counted once. No price is adjusted.
- The judge blocks `splits_not_read`; its plain text is in the checks and in the row's `tags`. `data.splits.not_covered`
  counts blocked names by reason, and a note says so.
- **Memo keys.** `sepa.dual_momentum.splits_stamp` (all split records with their dates and errors + the day docs + the
  market read's hash) is in the
  key of this memo, the Chart Maps tab and the Antonacci build. A failed splits read is never kept here or in the Antonacci build.
- **An old day's answer is never shown as today's (2026-12-25, review round).**
  - Chart Maps, v2 only: a held entry of another session or other split evidence is no longer shown while a rebuild runs or
    fails. The tab says warming, or the recorded error. Before, an old risk-on market and its picks stayed up. v1, a new
    scan and the 30-minute refresh still show the held entry.
  - Antonacci build: it always judges against the calendar's session. A SEPA Short Term list built for another session is
    "SST list failed: it was built for session X, the last session is Y", with no card. Before, the list's older session
    replaced the calendar's and a stale SPY read fresh.
- **Measured 2026-12-25, before package S, when old records still counted** (read-only, `backend/scripts/split_coverage_probe.py`, session 12-24): Dual Momentum here 58 of
  2,105 names covered, 2,047 blocked (1,359 `starts_late`, 684 `never_looked_up`, 4 `unmapped`); the page 58 of 2,107;
  Antonacci stocks 21 of 750 (568 / 160 / 1). Day docs on file: the 23 market days 2026-11-23 .. 2026-12-24.
  **Since package S no name is covered until the market read is on file.** The smallest read that closes it: every split
  executed 2025-12-16 .. 2026-12-24, market-wide by date (258 market days; about 3 pages of 1,000 at the 10.4
  splits a day the 23 stored docs hold: an estimate). Ajay approved that one read on
  2026-12-25, into a research folder only.
- Tests: `backend/tests/test_split_coverage_2026_12_25.py`, `backend/tests/test_split_market_read_2026_12_25.py`,
  `backend/tests/test_antonacci_build.py`.
