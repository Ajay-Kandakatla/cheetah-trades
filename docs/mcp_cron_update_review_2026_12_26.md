# MCP first, cron later: what an update would change (2026-12-26)

**Nothing here has been done.** This is the exact scope to approve. Two separate steps, two separate yeses.

Compared: files inside the running containers (hash by hash) against commit `3e3cfa00`. If this PR adds commits, repeat the
comparison on the approved commit. Trading, risk, lanes, stores, alerts and every switch stay as they are.

| Container | Image | Code it holds |
|---|---|---|
| `mcp-http` (remote MCP) | `cheetah-mcp:latest`, built 12-24 22:28 CT | `66382c69` = `origin/main` |
| 2 old `mcp-run` (stdio MCP) | image record gone | `6f553bb8`, 3 tools only |
| `cron` | image record gone | `6f553bb8` |
| `api` | `cheetah-api:latest` | the review build: this branch **with the Antonacci switch on** |

---

# Part 1. MCP

## 1.1 What changes for a client

24 app files differ and 48 are new; only 4 of them are MCP files. Same nine tools, same instructions text. Both versions were
started on the same database, read-only, and asked the same 23 questions. **No field was removed from any answer that worked
before.**

| Tool | Input | Answer | Kind |
|---|---|---|---|
| `list_board` | `board` accepts two more words: `antonacci`, `antonacci_industries` | the two new boards say `no_data`, state "off" (their switch is off; nothing is read). Before: `bad_argument` | additive |
| `list_board` `dual_momentum` | same | + `served_version` ("v1"), + `id` on each row. Same names, same order, same numbers | additive |
| `list_setups` / `get_setup`, board `luk` | same | + `watch` on each card; + `counts_scope` and `watch` in coverage | additive |
| `get_entry_context`, Luk strategies | same | + `native_state`, `history_only`, `history_text`. **`state` changes meaning**: it is now the state the board shows; the scanner's own word moves to `native_state`. Read from the code: no Luk row was stored on this Saturday to show it | **meaning change** |
| `get_ticker_context`, section `short_term` | same | + deal check, kind and SEC filing; + caps on rows. **More rows are held at Watch** | additive fields, **changed answers** |
| `get_scan_rules` | same | text of SST-F1, SST-STATE and SST-MO is longer. `rules_sha` changes, **`ruleset_version` does not** | text |
| `list_signal_events`, `get_breakout_history`, `source_status` | same | same | none |

Watch out for:
- A client that keeps the rules by `ruleset_version` will not see the new text. Use `rules_sha`.
- Luk cards are a little bigger, so a page can hold fewer (17 instead of 19 in the test). Follow `page.next_cursor` as always.
- The restart drops the lists held in memory: an old cursor answers `cursor_expired`. Start the list again.
- ChatGPT has to refresh the connector to see the two new board words.
- `no_data` from the Antonacci boards is right until its store is approved and written. It is not an empty list.

## 1.2 GSAT and ZS (section `short_term`)

| Name | Now | After |
|---|---|---|
| GSAT | "deal not checked". Watch row, **no cap** | "cash-and-stock deal pending". Every row capped `F1_mixed`, with the filing |
| ZS | "deal not checked". Watch row, **no cap** | "stock deal pending". Every row capped `F1_stock`, with the filing |
| EXEL (a control) | "deal not checked". Ready row, no cap | "no deal found as of 12-25". The Ready row stays Ready; its older row is capped "not checked" |

This is the reason to update: today the MCP gives an agent GSAT and ZS with no word about the deals. (The MCP still does not
know the market state: null, with its reason. A Ready row there is not a market-checked Ready.)

`list_setups`, `get_breakout_history` and the `summary` section say the same for both names before and after.

## 1.3 Traps found

1. **`cheetah-deploy` cannot build it before a merge.** That tree is on `origin/main`, the code already running.
2. **`cheetah-deploy-branch` must not build it.** It is the review tree: `ANTONACCI_ON = True`.
3. **The start command in `docs/mcp_remote_http.md` is out of date.** It names the primary tree's compose file, which has no MCP
   service. The running one was started from `cheetah-deploy/docker-compose.yml` with the env file below. The compose file is
   the same at `66382c69` and `3e3cfa00`.
4. **Without the env file the access check is off-line and everyone is refused** (503). The start needs
   `--env-file ~/.cheetah/mcp_http.env`. Name only: never open or print it.
5. **An image with no tag is lost.** See Part 2.3. So the rollback tag comes first.

## 1.4 The exact scope

One service: `mcp-http`. Not api, not frontend, not cron, not mongo, no crontab, no env change.
`<tree>` = a clean checkout of the approved commit. `<commit>` = its short hash.

**Step 1. Rollback tag, before anything else**

```bash
docker tag cheetah-mcp:latest cheetah-mcp:prev-20261224
docker image inspect --format '{{.Id}}' cheetah-mcp:prev-20261224
```

Must print `sha256:e92f253dfa9c…`. The image has its record today, so this will work (not run).

**Step 2. Build a candidate** (does not touch `latest`)

```bash
docker build -f <tree>/backend/Dockerfile.mcp -t cheetah-mcp:cand-<commit> <tree>/backend
```

It is built on `cheetah-api:latest`, today the review build. That is safe because the whole app folder is copied over it, but
step 3 must prove the switches are off. The Python packages are the same in all three api images checked and in cron.

**Step 3. Check the candidate before it serves anyone**

```bash
docker run --rm --network none cheetah-mcp:cand-<commit> python -c "from sepa.antonacci import constants as K; print(K.ANTONACCI_ON, K.DM_V2_ON, K.ANTONACCI_STORE_ON)"
docker run --rm --network none cheetah-mcp:cand-<commit> python -c "from mcp_rs import server as S; print(len(S.TOOL_NAMES), S.TOOL_NAMES)"
```

Must print `False False False`, then the same nine names. Then compare the file hashes in the candidate with `<tree>`.

**Step 4. Swap**

```bash
docker tag cheetah-mcp:cand-<commit> cheetah-mcp:latest
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml -p cheetah-market-app --env-file ~/.cheetah/mcp_http.env --profile mcp-http up -d --no-deps --force-recreate mcp-http
```

`--no-deps` always: without it the database container can be recreated.

**Checks, before and after.** Today only the health check was run on the live container; the tool answers come from throwaway
containers on the same image.

| Check | Before | After |
|---|---|---|
| `curl -s http://127.0.0.1:8765/healthz` | `ok`, `configured: true`, `certs: "ok"`, 9 tools | the same |
| local POST with no sign-in | 401 (from its doc, not run today) | 401 |
| `source_status` from a signed-in client | answers | answers, mongo ping yes |
| one read each: `list_setups` gajjala and luk, `list_board` dual_momentum, `get_scan_rules` | ok | ok; dual_momentum says `served_version: v1` |
| `get_ticker_context` GSAT and ZS, `short_term` | no deal | "deal pending", capped |
| `list_board` antonacci | `bad_argument` | `no_data`, state "off" |
| container settings | read-only disk, no volumes, user `mcpro` | the same |

**Read-only proof.** Both versions ran all 23 questions behind a guard that counts every database write and every outside call:
**0 and 0**, for both. The server's own guard refuses writes too. The database itself still has no read-only user
(`docs/mcp_read_only.md` §6, his step).

**Rollback** (seconds)

```bash
docker tag cheetah-mcp:prev-20261224 cheetah-mcp:latest
docker compose -f /Users/ajay/clinet-test/cheetah-deploy/docker-compose.yml -p cheetah-market-app --env-file ~/.cheetah/mcp_http.env --profile mcp-http up -d --no-deps --force-recreate mcp-http
```

## 1.5 The two old stdio containers

- They keep running and keep their old code. The update does not touch them.
- They have **three tools** (`list_setups`, `get_setup`, `source_status`) and know nothing of deals or SEPA Short Term.
- They hold **both** of the two allowed stdio places (`scripts/mcp_stdio.sh`). Until one ends, a new stdio session is refused.
- They end when the Claude session that opened them ends. The next one starts on the new image by itself. Do not kill them
  without asking which session owns them.

---

# Part 2. Cron (later, on its own)

## 2.1 Who writes split records

| Writer | Runs in | Store | Reader in the running cron |
|---|---|---|---|
| `share_basis.refresh_symbol` / `widen_splits` | cron: `chart_maps.gajjala.run` (every 5 minutes, through the entry check) and `chart_maps.gajjala.nightly` (20:15 ET, the source audit). Also the api | `si_share_basis`, `splits` | **old**: one page of 50, a next page is ignored, a missing ratio becomes 1.0 |
| `ssr_corp.refresh_due` | the api's worker (no cron job starts it) | `ssr_rule_201`, `corp|DATE` | follows every page; the same file, same hash, in cron, api and this branch |
| `portfolio.corporate_actions` | on demand, api | its own collection | never read by the split check |
| `sepa.prices` | cron and api | price bars | no split record. Bars feed the price check only |
| other split readers (Gajjala scan, run charts, big winners) | cron and api | their own results | never read by the split check |
| `split_market_read` | by hand, once, approved | **the versioned file** | not in the cron image; no cron line names it |

Today: 2,815 stored one-name records, none a full page of 50, and 23 day records. 134 of the one-name records were written
**after** the versioned read.

## 2.2 Can an old record harm the versioned file? No

`backend/tests/test_cron_split_provenance_2026_12_26.py` makes records with the real writers and the old one-page reader, dated
**before and after** the versioned read, and shows that such a record

- cannot prove a day, with no file or with a refused file;
- cannot extend the proof, forward or back;
- cannot replace the file, or change its hash, its days or its proven interval;
- cannot hide a split the file lists, when the old reader lost it;
- cannot clear a conflict: not with an empty record, not with either ratio, not with both, not with a later record;
- gives the same answer whether it came before or after: nothing is "newest wins";
- is no proof even when it carries the versioned file's own words (schema, version, hash).

And on real data: with those 134 later records in place, all 2,107 names still read as covered.

**What an old record can do:** block its **own** name. If it lists a split the file does not have (or a ratio the old reader made
up), that name reads "the splits on file do not agree". The file and every other name stay as they were. That is the safe side.

**What the old reader does harm, outside the versioned file:** SEPA Short Term reads the stored rows directly. An old read that
loses a page **replaces** good rows with fewer, still marked "ok". No record is near 50 rows today, so no case was found. The
cron update is what removes the risk.

**Verdict:** the split proof does not need the cron update. The cron update is still worth doing, for SEPA Short Term.

## 2.3 Why tagging the cron image failed

The container still runs, but its **image record is gone**: `docker image inspect 486faa2be90f` says "No such image". `docker tag`
needs that record, so it fails.

Likely cause: this Docker keeps images in the containerd store. The cron image only had the name `cheetah-api:latest`. When a
later build took that name, the old image had no name left and its record was dropped; the container keeps only its own
layers. The two old stdio containers are in the same state. (Seen: the missing records and the store type. Not reproduced.)

- A plain restart of the container still works. A **recreate** does not bring the old code back.
- **Never use `docker commit` to save it.** That writes the container's settings, keys included, into the image.

## 2.4 Traps for the cron step

1. Cron uses the name `cheetah-api:latest`. **Today that is the review build with the Antonacci switch on.** Any recreate of cron
   right now would put it on that code.
2. `deploy-cheetah-main.sh cron` alone builds nothing: cron has no build of its own. It would only recreate it on whatever
   `latest` is.
3. That script does not use `--no-deps`. Cron depends on `mongo` and `api`.

## 2.5 The exact scope

One service: `cron`. Same crontab file (mounted, not changed), same env file, same volume. 18 app files differ from the running
code besides the new ones; the ones cron jobs can load are the paged split reader, the Luk and Gajjala tab builders and the three
short-interest readers. New packages (`trading/pounce`, `entry_feed`, `antonacci`) come along with their switches off and no cron
line.

**Step 1. Make the rollback image first, and prove it.** `<old>` = a clean checkout of `6f553bb8`.

```bash
docker build -t cheetah-api:cron-prev-6f553bb8 <old>/backend
docker run --rm --network none cheetah-api:cron-prev-6f553bb8 sha256sum /app/chart_maps/drop10_tab.py /app/short_interest/share_basis.py /app/sepa/dual_momentum.py
docker exec cheetah-market-app-cron-1 sha256sum /app/chart_maps/drop10_tab.py /app/short_interest/share_basis.py /app/sepa/dual_momentum.py
```

The hashes must match; then compare the whole app folder the same way. Every Python and JSON file of `6f553bb8` matches the
running container today (the container has 3 more: files that were never committed and are copied in at build time), and the Python packages are the same in the cron and api images.

**Step 2. Build the new one under its own name**

```bash
docker build -t cheetah-api:cron-<commit> <tree>/backend
```

Then the same switch check as in 1.4 step 3: `False False False`.

**Step 3. Swap, outside market hours** (cron works from 04:00 to 20:15 ET on market days). A small extra compose file, kept
outside the repo, names the image for cron only, so `cheetah-api:latest` is not moved and the api is not touched:

```bash
printf 'services:\n  cron:\n    image: cheetah-api:cron-<commit>\n' > ~/.cheetah/cron_image.yml
docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -f ~/.cheetah/cron_image.yml -p cheetah-market-app up -d --no-deps --no-build --force-recreate cron
```

**Checks:** the crontab hash inside is the same as before; the api and mongo start times did not move; the next
`chart_maps.gajjala.run` pass ends clean in the cron log; one name refreshed after the swap has a good `splits` record.

**Rollback:** the same command with `cheetah-api:cron-prev-6f553bb8` in the extra file.

**From then on** every cron recreate must pass the extra file, or cron goes back to `cheetah-api:latest`. HIS CALL: keep that, or
wait until this branch is on main and `latest` is a main build, and then roll cron the usual way.

---

# His call

1. **MCP:** approve 1.4 for one named commit?
2. **`state` in `get_entry_context`** changes meaning for Luk rows: is any agent reading it as the scanner's own word?
3. **Cron:** approve Part 2.5 later, on its own, or wait for main?
4. **The two old stdio sessions:** close them, so new sessions can start?
