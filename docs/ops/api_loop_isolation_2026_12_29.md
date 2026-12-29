# Api loop isolation: 2026-12-29

**Status: built on branch `fix/api-loop-isolation-2026-12-29`, base `51c9ca54`. Not deployed, not merged. The load run has not been done.**

**Symptom:** three routes build a board inside the request, on the event loop. Until the build ends the whole api stands still: no other request, no price print, no bar-close hook.

**Measured 2026-12-29, 11:30 to 13:40 ET, live api:** 18 rebuild minutes, 212 s frozen, longest 38.3 s (13:00, two scans together). 3 requests were served inside those freezes, against 396 in windows of the same length one minute later. 3 of 27 bar-close hooks were skipped. 2 socket keepalive drops: 13:00:48 fits a freeze, 13:13:07 fits no forced scan, so these routes may not be the only cause.

## What changes, what does not

| | |
|---|---|
| **New, on by default** | `backend/observability/loop_metrics.py`: watches loop lag, request latency, print lag and the bar clock. Served at `/health/loop`, owner only. In memory only. |
| **New, OFF by default** | `backend/api_offload.py`: runs the three board builds in a thread beside the loop. |
| **Edited** | `GET /supply-demand/hot-pullback`, `GET /supply-demand/premarket-entry`, `GET /rotation/hottest`: the body moved into a plain function. `main.py`: two insertions for the metrics. |
| **Not touched** | Trading rules, gates, alerts, orders, broker code, credentials, crontab, compose, subscriptions, the scan modules, `live_feed.py`, `live_hub.py`, the frontend. |

With the offload off the three routes run the same code in the same place as before, and the freezes go on.

With it on:

- **`board` lane, one thread:** every hot-pullback and premarket-entry call, in arrival order. A poll behind a forced scan still gets the fresh board.
- **`page` lane, one thread:** Hot Sectors builds.
- Identical requests at the same moment share one build and one record. A finished build is never reused: this is not a cache.
- For the same requests in the same order, no more scans and no more provider calls than today. Code that stands still during a freeze today will run on time, so the api's hourly call total can still rise.
- Over the limit the caller gets **503**, never a 200 with nothing stored. Limits: 120 s and 90 s (the crons' own `curl -m`), and 90 s for Hot Sectors. The build goes on and still records.
- A build past its limit is given up: one WARNING, a new thread, the next job starts. At 3 stuck threads the lane is closed until one returns.
- **The newer row wins, as today (2026-12-29 review fix).** A hot-pullback scan that outlives its limit goes on and may end after a later one. If the later one already stored that day in `hot_pullback_runs`, the late one is not stored, with one WARNING from `supply_demand.api`. It is stored when the later one stored nothing, or is for another day. "Newer" = the request that arrived later. `premarket_entry_runs` needs no such check: each pass adds its own row and replaces nothing. The off path does not use any of this.
- A build whose thread cannot be started fails at once with that error (500, one WARNING). It never ran, so it does not count as a stuck thread.
- Sign-in is checked before any lane: 401 as before.

## Switches

| Env | Default | Meaning |
|---|---|---|
| `API_SCAN_OFFLOAD` | unset = **off** | **Only `thread` turns it on** (case and spaces around it are ignored). Empty, `on`, `1`, `true`, a typo: all off. |
| `OBS_LOOP_METRICS` | unset = on | On for unset, empty, `on`, `1`, `true`, `yes`. Any other word = off. |

Both are read from `backend/.env`. A change needs an api restart, so do it after the close.

### Before any deploy: tag what is running now
```bash
docker tag cheetah-api:latest cheetah-api:pre-api-isolation
docker tag cheetah-frontend:latest cheetah-frontend:pre-api-isolation
```

### Deploy: only on his word, after the close
It ships with the offload off. The branch must be on origin first. Api and frontend go together: an api-only recreate leaves nginx on a dead address.
```bash
/Users/ajay/clinet-test/deploy-cheetah-branch.sh fix/api-loop-isolation-2026-12-29 api frontend
```

### Turn on
The last command must print `thread`.
```bash
printf '\nAPI_SCAN_OFFLOAD=thread\n' >> /Users/ajay/clinet-test/cheetah-market-app/backend/.env
docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app up -d --force-recreate --no-build api frontend
docker exec cheetah-market-app-api-1 printenv API_SCAN_OFFLOAD
```

### Turn off (rollback 1, the fastest: same image)
The last command must print nothing.
```bash
sed -i '' '/^API_SCAN_OFFLOAD=/d' /Users/ajay/clinet-test/cheetah-market-app/backend/.env
docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app up -d --force-recreate --no-build api frontend
docker exec cheetah-market-app-api-1 printenv API_SCAN_OFFLOAD
```

### Rollback 2: metrics off, same image
```bash
printf '\nOBS_LOOP_METRICS=off\n' >> /Users/ajay/clinet-test/cheetah-market-app/backend/.env
docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app up -d --force-recreate --no-build api frontend
```

### Rollback 3: the previous build
Undoes everything in the deploy. Needs the two tags above.
```bash
docker tag cheetah-api:pre-api-isolation cheetah-api:latest
docker tag cheetah-frontend:pre-api-isolation cheetah-frontend:latest
docker compose -f /Users/ajay/clinet-test/cheetah-market-app/docker-compose.yml -p cheetah-market-app up -d --force-recreate --no-build api frontend
```

### Rollback 4: the code
The main session runs `git revert` on this branch's commits and pushes. Never a reset of the release branch. A revert changes nothing live until the deploy command is run again.

A recreate runs whatever `cheetah-api:latest` is at that moment. There is no schema, cache file or subscription to undo.

**Roll back at once on:** a 500 from the three routes that the old build does not give, any 503 on a cron line, a missing record row, a WARNING from `api_offload`, or more `skipped` / `jumped` boundaries than in the switch-off session. The lag number that means rollback is his call (Gate I below).

## Reading `/health/loop`

`https://pounce.ajaykandakatla.dev/api/health/loop?minutes=60`, signed in as the owner. Not signed in = 401, anyone else = 404. `minutes` goes up to 1440. `&stamps=true` adds today's five stamps per pushed A+ (a Mongo read).

| Field | Read it as |
|---|---|
| `loop` | How late the loop woke, ms. A stall counts every tick it hid, so a long freeze moves p95 and p99. `stall_s` = seconds frozen. `stalls_over_limit` = stalls over 5 s, the hub's own lateness limit; each also logs one WARNING. |
| `loop.host_sleep_s` | The Mac slept. Never counted as lag. |
| `prints` | Exchange time to receipt, ms. `lower_bound: true` = a freeze hid some prints, so read "at least". |
| `bar_clock` | 5-minute boundaries: `handed`, `skipped` (too late, with the seconds), `jumped` (lost with no log line). |
| `routes` | Request in to first answer byte, per route, slowest first. This ranks the routes still to fix. |
| `lanes` | `mode` (`inline` = off, `thread` = on), then per lane: `running`, `waiting`, `hung`, `done`, `failed`, `shared`, `timeouts`, `refused`, `given_up`, `run_ms`. All zero while off. |
| `minutes[]` | Loop, print and bar-clock numbers minute by minute. |

- A percentile is the upper edge of its bucket, so it can read higher than the max.
- A request that waits in the kernel during a freeze is not seen in `routes`. Look at `loop` for the same minute.
- All numbers are lost at a restart. Read them before a recreate.
- There is no "duplicated" count here: it could never leave 0. The load run counts duplicates for real.

**Order of the live check:** deploy with the switch off, then read one :00 and one :30 minute = the live "before". Turn on, read the same two minutes. Then check that both boards and the Hot Sectors tab load, every cron line says `HTTP 200`, and **the day's rows exist in `hot_pullback_runs` and `premarket_entry_runs`** (look at the rows, not only the code).

## The load run: after 16:00 ET

Synthetic data, no network, no live volume. The branch must be committed first: the second export reads the commit, not the folder. `drive` refuses to start from 09:30 to 16:00 ET on a trading day. 45 cells, about one hour.
```bash
R=/Users/ajay/clinet-test/.wt-api-isolation
W=/private/tmp/claude-501/s/933532661650/scratchpad/api-isolation/load
mkdir -p $W/before $W/after $W/out
git -C $R archive 51c9ca54 backend | tar -x -C $W/before
git -C $R archive fix/api-loop-isolation-2026-12-29 backend | tar -x -C $W/after
cp $R/backend/scripts/api_isolation_load.py $W/load.py
docker run --rm --network none --cpus 2 --memory 2g -e HOME=/tmp/h -v $W/after/backend:/arm:ro cheetah-api:latest sh -c 'mkdir -p /tmp/h /w && cp -a /app/. /w/ && cp -a /arm/. /w/ && cd /w && python -m pytest -q -p no:cacheprovider tests/test_api_offload_2026_12_29.py tests/test_offload_routes_2026_12_29.py tests/test_loop_metrics_2026_12_29.py'
/usr/bin/python3 $W/load.py drive --work $W --plan core --secs 60 --seed 1
/usr/bin/python3 $W/load.py table --work $W
```

### Results: NOT RUN, the main session fills this from `table`

Median of 3 runs, lowest and highest in brackets. Real scan, 250 prints/s.

**`cron`** (both forced scans at 5 s and 35 s, one plain poll of each 2 s later)

| | before 51c9ca54 | switch (off) | after (`thread`) |
|---|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | | | |
| Print lag ms p50 / p95 / p99 / max | | | |
| `/health` latency ms p50 / p95 / p99 / max | | | |
| R1 / R2 / R3 answer time, median s | | | |
| Answers that were not 200, R1 / R2 / R3 | | | |
| Scan seconds, median R1 / R2 / R3 · scans a minute | | | |
| CPU s · peak memory MB · threads | | | |
| Provider-fake calls · scans run · shared | | | |
| Records stored, hot-pullback / premarket | | | |
| Bar hooks expected / handed / missing / duplicated | | | |
| Prints sent / handled / missing / duplicated | | | |
| Socket reconnects | | | |
| Order calls · broker functions called | | | |

**`mixed`** (`cron` plus 3 identical forced hot-pullback calls and 5 different Hot Sectors sorts)

| | before 51c9ca54 | switch (off) | after (`thread`) |
|---|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | | | |
| Print lag ms p50 / p95 / p99 / max | | | |
| `/health` latency ms p50 / p95 / p99 / max | | | |
| R1 / R2 / R3 answer time, median s | | | |
| Answers that were not 200, R1 / R2 / R3 | | | |
| Scan seconds, median R1 / R2 / R3 · scans a minute | | | |
| CPU s · peak memory MB · threads | | | |
| Provider-fake calls · scans run · shared | | | |
| Records stored, hot-pullback / premarket | | | |
| Bar hooks expected / handed / missing / duplicated | | | |
| Prints sent / handled / missing / duplicated | | | |
| Socket reconnects | | | |
| Order calls · broker functions called | | | |

| Pass or fail, `after` | Needed | Result |
|---|---|---|
| Answers under load | every one is 200 | |
| Records | above 0 for each board wherever `before` stores it; fewer is fine, identical calls share | |
| Bar hooks | expected = handed, 0 missing, 0 duplicated | |
| Prints | 0 missing, 0 duplicated, 0 reconnects | |
| Bodies | byte-identical to `before`, clock frozen | |
| Provider-fake calls and scans | no more than `before` in every cell | |
| Order calls | 0 | |
| Broker paths | none that `before` does not have | |
| Longest loop stall | under 5 s (`BAR_CLOCK_LATE_MAX_SEC`); 4.9 s would pass, so read the number | |

`before` must lose bar hooks under `cron`. If it does not, the harness is not showing the problem and proves nothing.

The run cannot show real Mongo and provider times, the open's true print rate, the other blocking routes, or host sleep. Those need live sessions.

## Gate I: HIS CALL, not set

Which live numbers, over how many sessions, count as good, and which lag means rollback.

| Baseline 2026-12-29, 11:30 to 13:40 ET | Observed |
|---|---|
| Frozen | 212 s in 18 rebuild minutes |
| Longest freeze | 38.3 s |
| Bar-close hooks skipped | 3 of 27 |
| Socket keepalive drops | 2 (one of them fits no forced scan) |

Proposed earlier, not decided: no stall of 5 s or more, no skipped hook, no 1011 socket drop, over 5 sessions.

## Blocking routes NOT fixed

They still run on the event loop, with the switch on or off.

1. **First: `/rotation?refresh=true`, the 17:10 ET cron** (`crontab:943`, `-m 300`). 11.9 s on 12-28 (one reading), while the live hub is still running (to 20:05 ET).
2. Not ranked yet; `routes` in `/health/loop` will rank them:
   - `/rotation/hot`, `/rotation/backtest`, `/rotation/changes`
   - in `supply_demand/api.py`: `/sectors`, `/flow`, `/equity-premium`, `/whales/{t}`, `/ticker/{t}`, `/graph`, a cold `/session-board`
   - in `catalysts/api.py`: `/scan`, `/halts`, `/predictions`, `/calendar`, `/frenzy-radar`, `/premarket`, `/alerts/run`
   - `/morning/brief`, `/overnight/movers`, `/options/soir/refresh`, `/growth/refresh`, `/house/scrape`, `/chat`, `/traders/refresh`, `/short/{s}`, `/company/{s}`, `/market/macro-risk`

## Known limits of `thread`

- **Threads share the GIL.** This turns a long freeze into short slowdowns; it is not full isolation. Synthetic prototype: one stall of 9.0 to 12.1 s became a longest lag of 122 to 264 ms. One 16 MB Mongo batch holds the GIL for 0.236 s. If the live numbers are not good enough, the next step is a separate worker process (design only).
- Hot-pullback and premarket-entry polls still wait behind a forced scan, as now. The gain is for everything else.
- **A hung Mongo read** (`sepa/prices.py:75` has no socket timeout) keeps its thread for good. The lane moves on at the limit. After 3 of them the `board` lane is closed: every call gets 503, and a record already queued waits until one stuck thread returns. If none returns, only an api restart opens the lane, and what was queued is lost. The real cure is a timeout on the shared Mongo client: his call.
- **A record behind a late hang: fixed.** Case: a job waits in the queue, starts, then hangs, and every waiter has already left with 503. Before, a record queued behind it stayed unstored until the next request came in. Now a timer on the event loop runs while jobs are queued and a waiter has left; at the hung job's limit the lane moves on and the record is stored. It is not a thread, and the default (off) path never sets it. The caller still got its 503, so check the row, not only the code.
- A scan that outlives its limit overlaps the next one: two at once, more memory (827 MB against 543 MB in the prototype). If the older scan ends last, its older board stays in the cache until the next scan. The stored row stays the newer one.
- A store that hangs inside Mongo past the limit cannot be called back. If it lands after a newer row, the older row is there for a moment, until its thread writes the newer row again. A restart in that moment leaves the older row.
- The order of rows is kept in memory, by request. A `record=true` call without `force=true` could store a cached board as the newer one; no cron sends that.
- `record()` that declines (market closed, no closed session to write) is still a 200, as today.
- `docker stop` during a scan waits for the thread, up to Docker's limit. Queued jobs are in memory and are lost at a restart.
- The gzip of the Hot Sectors answer still runs on the loop.

## What only Python 3.11 in the image can confirm

The tests on the Mac ran on Python 3.9 with the network blocked. Not proven there:

- `main.py` imports and starts with the two insertions. Python 3.9 cannot import it, so the Mac only checks their text and position. The load cells import the real `main.app`, but with `lifespan` off, so **the watcher task starting inside the real lifespan is first seen at a deploy**: `since` is set and `loop.n` grows in `/health/loop`.
- On 3.11 `asyncio.TimeoutError` and `TimeoutError` are one class; on 3.9 they are two. A scan's own timeout must stay a 500 on both.
- uvloop: the lanes, the loop timer and the lag ticker under the loop the live api uses.
- The image's own FastAPI and Starlette versions: the metrics middleware outside the sign-in check, and streamed answers passing through it untouched.

## Files and tests

`backend/api_offload.py` · `backend/observability/loop_metrics.py` · `backend/supply_demand/api.py` · `backend/rotation/api.py` · `backend/main.py` · `backend/scripts/api_isolation_load.py`

`backend/tests/`: `test_api_offload_2026_12_29.py` · `test_offload_routes_2026_12_29.py` · `test_loop_metrics_2026_12_29.py` · `test_api_isolation_load_2026_12_29.py`
