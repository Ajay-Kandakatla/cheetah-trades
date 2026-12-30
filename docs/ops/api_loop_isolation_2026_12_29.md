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

### Results: run 2026-12-29, 20:42 to 21:46 ET, after the live hub stopped

45 of 45 cells ran, none errored, one container at a time with no network. Medians of 3 runs, lowest and highest in
brackets (the synthetic sleep / cpu / mongo scans ran once).

**The harness control FAILED, so read the verdict with that in mind.** The control needs `before` to lose bar hooks in
every `cron` real-scan cell. Here `before` stalled the loop for about 6.5 s in that cell but lost 0 hooks, so the plain
`cron` cell does not reproduce lost hooks. `before` did lose hooks in the `mixed` cells (median 1 to 3) and in the
synthetic `cron` cells (4 to 8); `after` lost 0 everywhere.

| Cell group (before / after) | Loop lag max ms | `/health` p99 ms | Bar hooks missing |
|---|---|---|---|
| cron · real · 250 | 6,524 / 102 | 6,170 / 171 | 0 / 0 |
| mixed · real · 250 | 9,759 / 137 | 24,250 / 117 | 1 [0-2] / 0 |
| mixed · real · 750 | 9,502 / 146 | 24,298 / 173 | 1 [0-4] / 0 |
| mixed · real · 2831 | 8,590 / 114 | 24,784 / 189 | 3 [2-3] / 0 |
| cron · sleep (1 run) | 40,042 / 52 | 49,576 / 61 | 8 / 0 |
| cron · cpu (1 run) | 17,907 / 47 | 17,536 / 127 | 4 / 0 |
| cron · mongo (1 run) | 18,005 / 375 | 17,724 / 6,379 | 4 / 0 |

Costs seen in the plain `cron` cell: CPU 13.1 s before, 15.5 s after; peak memory 586 MB before, 614 MB after; threads
5 before, 15 after. In the `cron · mongo` cell `/health` p99 is still 6.4 s after the change.

Full table, as printed by `table`:

### cron · real scan · 250 prints/s

| | before 51c9ca54 | switch (off) | after (`thread`) |
|---|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 0.88 [0.58-0.90] / 5,012 [4,969-5,060] / 6,158 [6,133-6,206] / 6,524 [6,522-6,559] | 0.65 [0.59-0.91] / 5,364 [5,108-5,409] / 6,527 [6,268-6,550] / 6,878 [6,698-6,988] | 0.48 [0.47-0.71] / 9.68 [6.35-9.71] / 43.44 [42.68-46.19] / 102 [96.77-105] |
| Print lag ms p50 / p95 / p99 / max | 1.96 [1.94-1.97] / 4,981 [4,967-5,032] / 6,151 [6,139-6,201] / 6,536 [6,525-6,570] | 2.01 [1.94-2.02] / 5,365 [5,098-5,382] / 6,529 [6,270-6,548] / 6,879 [6,704-6,994] | 1.81 [1.73-1.84] / 23.06 [19.16-27.73] / 75.28 [65.45-85.09] / 192 [136-202] |
| `/health` latency ms p50 / p95 / p99 / max | 3.74 [3.65-4.45] / 4,981 [4,956-5,038] / 6,170 [6,144-6,227] / 6,539 [6,529-6,572] | 3.98 [3.23-4.43] / 5,366 [5,121-5,400] / 6,554 [6,312-6,589] / 6,885 [6,708-6,999] | 3.42 [3.33-3.73] / 37.74 [28.28-39.27] / 171 [86.03-185] / 247 [186-305] |
| R1 / R2 / R3 answer time, median s | 5.46 [5.44-5.51] / 5.46 [5.44-5.51] / n/a | 5.84 [5.58-5.86] / 5.84 [5.57-5.86] / n/a | 5.61 [5.05-6.48] / 4.88 [3.72-6.62] / n/a |
| Answers that were not 200, R1 / R2 / R3 | 0 [0-0] / 0 [0-0] / n/a | 0 [0-0] / 0 [0-0] / n/a | 0 [0-0] / 0 [0-0] / n/a |
| Scan seconds, median R1 / R2 / R3 · scans a minute | 4.79 [4.75-4.83] / 1.66 [1.65-1.68] / n/a / 4 [4-4] | 5.04 [4.90-5.06] / 1.78 [1.66-1.78] / n/a / 4 [4-4] | 5.52 [5.13-5.61] / 1.95 [1.74-2.01] / n/a / 4 [4-4] |
| CPU s · peak memory MB · threads | 13.08 [13.03-14.04] / 586 [586-587] / 5 [5-5] | 14 [13.90-14.82] / 589 [587-590] / 5 [5-5] | 15.52 [15.06-16.20] / 614 [598-614] / 15 [14-15] |
| Provider-fake calls (250-name chunks) · scans run · shared | 30 [30-30] / 4 [4-4] / n/a | 30 [30-30] / 4 [4-4] / 0 [0-0] | 30 [30-30] / 4 [4-4] / 0 [0-0] |
| Records stored, hot-pullback / premarket | 2 [2-2] / 2 [2-2] | 2 [2-2] / 2 [2-2] | 2 [2-2] / 2 [2-2] |
| Bar hooks expected / handed / missing / duplicated | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] |
| Prints sent / handled / missing / duplicated | 15,000 [15,000-15,000] / 15,000 [15,000-15,000] / 0 [0-0] / 0 [0-0] | 15,000 [15,000-15,000] / 15,000 [15,000-15,000] / 0 [0-0] / 0 [0-0] | 15,000 [15,000-15,001] / 15,000 [15,000-15,001] / 0 [0-0] / 0 [0-0] |
| Socket reconnects | 0 [0-0] | 0 [0-0] | 0 [0-0] |
| Order calls · broker functions called | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] |
| Window s | 60 [60-60] | 60 [60-60] | 60 [60-60] |

### mixed · real scan · 250 prints/s

| | before 51c9ca54 | switch (off) | after (`thread`) |
|---|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 2,293 [2,260-2,298] / 6,763 [5,754-7,170] / 9,160 [6,314-9,565] / 9,759 [6,634-10,164] | 2,221 [1,983-2,328] / 6,688 [6,640-8,390] / 9,083 [9,036-9,596] / 9,682 [9,635-10,167] | 0.73 [0.59-1.70] / 22.02 [21-68.95] / 56.85 [53.71-122] / 137 [123-188] |
| Print lag ms p50 / p95 / p99 / max | 10,292 [10,228-10,538] / 23,459 [23,458-24,014] / 24,573 [24,571-25,422] / 25,120 [25,105-26,024] | 10,046 [9,995-10,218] / 23,343 [23,288-23,431] / 24,481 [24,339-24,498] / 25,041 [24,674-25,090] | 1.98 [1.91-3.94] / 42.81 [36.65-174] / 86.04 [74.50-414] / 175 [165-732] |
| `/health` latency ms p50 / p95 / p99 / max | 9,772 [9,765-10,049] / 23,056 [22,983-23,598] / 24,250 [24,170-25,057] / 24,766 [24,748-25,669] | 9,545 [9,469-9,731] / 22,930 [22,825-22,958] / 24,133 [24,020-24,149] / 24,685 [24,320-24,733] | 4.35 [3.66-6.78] / 63.61 [57.02-265] / 117 [110-475] / 201 [193-831] |
| R1 / R2 / R3 answer time, median s | 23.52 [23.19-23.61] / 14.98 [14.94-15.09] / 23.69 [21.81-24.09] | 22.80 [22.60-23.91] / 14.93 [14.80-15.01] / 24.15 [22.80-24.24] | 11.60 [11.55-18.58] / 8.96 [6.30-16.11] / 2.49 [2.48-3.09] |
| Answers that were not 200, R1 / R2 / R3 | 0 [0-0] / 0 [0-0] / 0 [0-0] | 0 [0-0] / 0 [0-0] / 0 [0-0] | 0 [0-0] / 0 [0-0] / 0 [0-0] |
| Scan seconds, median R1 / R2 / R3 · scans a minute | 4.93 [4.87-4.97] / 1.69 [1.68-1.76] / 0.74 [0.74-0.74] / 19.90 [19.45-19.90] | 4.85 [4.83-4.85] / 1.71 [1.66-1.79] / 0.74 [0.73-0.74] / 19.90 [19.74-19.93] | 5.44 [5.40-9.20] / 1.90 [1.81-3.95] / 0.74 [0.74-0.81] / 16 [16-16] |
| CPU s · peak memory MB · threads | 34.10 [33.67-35.12] / 596 [593-596] / 5 [5-5] | 33.64 [33.22-33.78] / 595 [592-597] / 5 [5-5] | 23.41 [22.98-44.25] / 628 [626-637] / 15 [14-15] |
| Provider-fake calls (250-name chunks) · scans run · shared | 166 [166-166] / 20 [20-20] / n/a | 166 [166-166] / 20 [20-20] / 0 [0-0] | 122 [122-122] / 16 [16-16] / 4 [4-4] |
| Records stored, hot-pullback / premarket | 2 [2-2] / 2 [2-2] | 2 [2-2] / 2 [2-2] | 2 [2-2] / 2 [2-2] |
| Bar hooks expected / handed / missing / duplicated | 6 [6-6] / 5 [4-6] / 1 [0-2] / 0 [0-0] | 6 [6-6] / 5 [4-6] / 1 [0-2] / 0 [0-0] | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] |
| Prints sent / handled / missing / duplicated | 15,076 [15,075-15,425] / 15,076 [15,075-15,425] / 0 [0-0] / 0 [0-0] | 15,075 [15,050-15,200] / 15,075 [15,050-15,200] / 0 [0-0] / 0 [0-0] | 15,001 [15,000-15,001] / 15,001 [15,000-15,001] / 0 [0-0] / 0 [0-0] |
| Socket reconnects | 0 [0-0] | 0 [0-0] | 0 [0-0] |
| Order calls · broker functions called | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] |
| Window s | 60.30 [60.30-61.70] | 60.30 [60.20-60.80] | 60 [60-60] |

### none · real scan · 250 prints/s

| | before 51c9ca54 | switch (off) | after (`thread`) |
|---|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 0.40 [0.39-0.40] / 1.36 [1.33-1.47] / 1.72 [1.70-1.90] / 22.65 [2.83-76.04] | 0.55 [0.48-0.63] / 1.65 [1.57-1.73] / 2.25 [2.06-2.25] / 9.30 [4.41-80.91] | 0.44 [0.35-0.66] / 1.58 [1.45-1.92] / 1.99 [1.90-2.54] / 6.15 [3.13-19.53] |
| Print lag ms p50 / p95 / p99 / max | 1.65 [1.58-1.66] / 2.84 [2.81-2.87] / 3.30 [3.28-3.56] / 40.97 [14.06-95.44] | 1.64 [1.63-1.65] / 3.04 [2.90-3.08] / 3.60 [3.39-3.63] / 9.28 [8.42-103] | 1.60 [1.55-1.66] / 2.80 [2.78-3.19] / 3.86 [3.16-4.18] / 15.53 [9.29-24.25] |
| `/health` latency ms p50 / p95 / p99 / max | 3.21 [3.16-3.25] / 4.73 [4.41-5.31] / 6.68 [5.33-7.05] / 58.53 [11.61-90.62] | 3.71 [3.36-4.05] / 4.98 [4.64-5.27] / 5.92 [5.87-5.97] / 11.73 [8.58-118] | 3.94 [3.78-4.15] / 5.35 [5.15-5.57] / 6.13 [5.73-6.25] / 12.44 [8.97-13.63] |
| R1 / R2 / R3 answer time, median s | n/a / n/a / n/a | n/a / n/a / n/a | n/a / n/a / n/a |
| Answers that were not 200, R1 / R2 / R3 | n/a / n/a / n/a | n/a / n/a / n/a | n/a / n/a / n/a |
| Scan seconds, median R1 / R2 / R3 · scans a minute | n/a / n/a / n/a / 0 [0-0] | n/a / n/a / n/a / 0 [0-0] | n/a / n/a / n/a / 0 [0-0] |
| CPU s · peak memory MB · threads | 5.86 [5.63-6.07] / 357 [351-357] / 5 [5-5] | 5.40 [5.32-5.94] / 357 [355-357] / 5 [5-5] | 5.59 [5.43-5.75] / 357 [357-357] / 6 [6-6] |
| Provider-fake calls (250-name chunks) · scans run · shared | 0 [0-0] / 0 [0-0] / n/a | 0 [0-0] / 0 [0-0] / 0 [0-0] | 0 [0-0] / 0 [0-0] / 0 [0-0] |
| Records stored, hot-pullback / premarket | 0 [0-0] / 0 [0-0] | 0 [0-0] / 0 [0-0] | 0 [0-0] / 0 [0-0] |
| Bar hooks expected / handed / missing / duplicated | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] |
| Prints sent / handled / missing / duplicated | 15,000 [15,000-15,000] / 15,000 [15,000-15,000] / 0 [0-0] / 0 [0-0] | 15,000 [15,000-15,000] / 15,000 [15,000-15,000] / 0 [0-0] / 0 [0-0] | 15,001 [15,000-15,001] / 15,001 [15,000-15,001] / 0 [0-0] / 0 [0-0] |
| Socket reconnects | 0 [0-0] | 0 [0-0] | 0 [0-0] |
| Order calls · broker functions called | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] |
| Window s | 60 [60-60] | 60 [60-60] | 60 [60-60] |

### mixed · real scan · 750 prints/s

| | before 51c9ca54 | after (`thread`) |
|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 2,211 [2,200-2,248] / 6,481 [5,590-6,837] / 8,898 [6,386-9,262] / 9,502 [6,887-9,868] | 0.44 [0.44-0.71] / 28.22 [26.90-31.67] / 61.74 [58.40-67.70] / 146 [113-168] |
| Print lag ms p50 / p95 / p99 / max | 10,806 [10,464-10,847] / 23,966 [23,715-24,071] / 25,119 [24,937-25,139] / 25,680 [25,497-25,703] | 1.99 [1.98-2.13] / 75.15 [73.79-101] / 225 [183-303] / 399 [393-578] |
| `/health` latency ms p50 / p95 / p99 / max | 9,867 [9,536-9,907] / 23,101 [22,836-23,154] / 24,298 [24,113-24,341] / 24,895 [24,714-24,919] | 4.25 [3.64-4.34] / 98.98 [93.61-113] / 173 [172-227] / 261 [252-406] |
| R1 / R2 / R3 answer time, median s | 22.61 [20.70-23.21] / 15.03 [14.71-15.05] / 24.20 [23.92-24.34] | 12.19 [12.16-12.26] / 6.61 [6.58-9.56] / 2.45 [2.45-2.48] |
| Answers that were not 200, R1 / R2 / R3 | 0 [0-0] / 0 [0-0] / 0 [0-0] | 0 [0-0] / 0 [0-0] / 0 [0-0] |
| Scan seconds, median R1 / R2 / R3 · scans a minute | 4.86 [4.78-4.92] / 1.70 [1.65-1.71] / 0.74 [0.74-0.74] / 19.74 [19.67-19.90] | 5.67 [5.61-5.70] / 1.92 [1.92-1.93] / 0.74 [0.73-0.74] / 16 [16-16] |
| CPU s · peak memory MB · threads | 35 [34.24-35.23] / 596 [594-596] / 5 [5-5] | 26.91 [26.57-26.91] / 643 [630-647] / 15 [8-15] |
| Provider-fake calls (250-name chunks) · scans run · shared | 166 [166-166] / 20 [20-20] / n/a | 122 [122-122] / 16 [16-16] / 4 [4-4] |
| Records stored, hot-pullback / premarket | 2 [2-2] / 2 [2-2] | 2 [2-2] / 2 [2-2] |
| Bar hooks expected / handed / missing / duplicated | 6 [6-6] / 5 [2-6] / 1 [0-4] / 0 [0-0] | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] |
| Prints sent / handled / missing / duplicated | 45,600 [45,226-45,750] / 45,600 [45,226-45,750] / 0 [0-0] / 0 [0-0] | 45,000 [45,000-45,001] / 45,000 [45,000-45,001] / 0 [0-0] / 0 [0-0] |
| Socket reconnects | 0 [0-0] | 0 [0-0] |
| Order calls · broker functions called | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] |
| Window s | 60.80 [60.30-61] | 60 [60-60] |

### mixed · real scan · 2831 prints/s

| | before 51c9ca54 | after (`thread`) |
|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 2,406 [2,192-2,525] / 6,535 [5,577-7,090] / 7,959 [6,289-9,502] / 8,590 [6,799-10,105] | 0.71 [0.52-0.78] / 28.76 [27.60-35.35] / 60.57 [59.16-79.79] / 114 [102-174] |
| Print lag ms p50 / p95 / p99 / max | 11,828 [2.15-21,846] / 25,941 [24,214-27,175] / 26,236 [25,292-27,331] / 26,306 [25,745-27,368] | 2.42 [2.32-2.46] / 256 [168-271] / 505 [456-535] / 662 [594-691] |
| `/health` latency ms p50 / p95 / p99 / max | 10,172 [9,812-11,516] / 23,590 [23,072-25,434] / 24,784 [24,265-26,889] / 25,364 [24,804-27,521] | 4.08 [4.01-5.02] / 106 [84.06-125] / 189 [148-201] / 259 [254-294] |
| R1 / R2 / R3 answer time, median s | 24.08 [23.35-25.10] / 15.39 [15.04-17.02] / 24.23 [24.10-26.42] | 12.93 [12.82-13.85] / 9.97 [7.50-10.04] / 2.51 [2.48-2.55] |
| Answers that were not 200, R1 / R2 / R3 | 0 [0-0] / 0 [0-0] / 0 [0-0] | 0 [0-0] / 0 [0-0] / 0 [0-0] |
| Scan seconds, median R1 / R2 / R3 · scans a minute | 5.05 [4.88-5.35] / 1.73 [1.71-2.04] / 0.74 [0.74-0.74] / 19.74 [18.87-19.90] | 6.07 [5.92-6.47] / 1.93 [1.92-2.10] / 0.75 [0.74-0.76] / 16 [16-16] |
| CPU s · peak memory MB · threads | 37.50 [36.15-39.14] / 601 [595-613] / 5 [5-5] | 33.78 [33.43-34.86] / 648 [637-650] / 14 [14-15] |
| Provider-fake calls (250-name chunks) · scans run · shared | 166 [166-166] / 20 [20-20] / n/a | 122 [122-122] / 16 [16-16] / 4 [4-4] |
| Records stored, hot-pullback / premarket | 2 [2-2] / 2 [2-2] | 2 [2-2] / 2 [2-2] |
| Bar hooks expected / handed / missing / duplicated | 6 [6-6] / 3 [3-4] / 3 [2-3] / 0 [0-0] | 6 [6-6] / 6 [6-6] / 0 [0-0] / 0 [0-0] |
| Prints sent / handled / missing / duplicated | 172,126 [170,713-180,052] / 28,808 [15,307-170,713] / 143,318 [0-164,745] / 0 [0-0] | 169,862 [169,861-169,863] / 169,862 [169,861-169,863] / 0 [0-0] / 0 [0-0] |
| Socket reconnects | 1 [0-1] | 0 [0-0] |
| Order calls · broker functions called | 0 [0-0] / 3 [3-3] | 0 [0-0] / 3 [3-3] |
| Window s | 60.80 [60.30-63.60] | 60 [60-60] |

### cron · sleep scan · 250 prints/s

| | before 51c9ca54 | after (`thread`) |
|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 18,692 / 37,858 / 39,561 / 40,042 | 0.40 / 1.46 / 12.08 / 52.13 |
| Print lag ms p50 / p95 / p99 / max | 32,931 / 39,455 / 40,032 / 70,485 | 1.70 / 3.16 / 35.58 / 125 |
| `/health` latency ms p50 / p95 / p99 / max | 24,084 / 46,191 / 49,576 / 50,416 | 3.51 / 5.11 / 61.02 / 174 |
| R1 / R2 / R3 answer time, median s | 44.15 / 44.15 / n/a | 24.14 / 9.99 / n/a |
| Answers that were not 200, R1 / R2 / R3 | 0 / 0 / n/a | 0 / 0 / n/a |
| Scan seconds, median R1 / R2 / R3 · scans a minute | 38.30 / 1.68 / n/a / 2.81 | 38.30 / 1.76 / n/a / 3 |
| CPU s · peak memory MB · threads | 3.65 / 400 / 5 | 8.48 / 412 / 15 |
| Provider-fake calls (250-name chunks) · scans run · shared | 8 / 4 / n/a | 8 / 3 / 3 |
| Records stored, hot-pullback / premarket | 2 / 2 | 1 / 2 |
| Bar hooks expected / handed / missing / duplicated | 8 / 0 / 8 / 0 | 6 / 6 / 0 / 0 |
| Prints sent / handled / missing / duplicated | 21,325 / 3,715 / 17,610 / 0 | 15,001 / 15,001 / 0 / 0 |
| Socket reconnects | 1 | 0 |
| Order calls · broker functions called | 0 / 3 | 0 / 3 |
| Window s | 85.30 | 60 |

### cron · cpu scan · 250 prints/s

| | before 51c9ca54 | after (`thread`) |
|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 2,387 / 15,542 / 17,323 / 17,907 | 1.62 / 15.18 / 23.81 / 47.49 |
| Print lag ms p50 / p95 / p99 / max | 3,027 / 16,358 / 17,529 / 17,915 | 6.79 / 41.78 / 58.07 / 117 |
| `/health` latency ms p50 / p95 / p99 / max | 2,987 / 16,348 / 17,536 / 17,918 | 18.01 / 93.99 / 127 / 167 |
| R1 / R2 / R3 answer time, median s | 16.84 / 16.83 / n/a | 17.49 / 9.18 / n/a |
| Answers that were not 200, R1 / R2 / R3 | 0 / 0 / n/a | 0 / 0 / n/a |
| Scan seconds, median R1 / R2 / R3 · scans a minute | 16.10 / 1.72 / n/a / 4 | 16.68 / 1.80 / n/a / 4 |
| CPU s · peak memory MB · threads | 37.16 / 399 / 5 | 38.49 / 410 / 15 |
| Provider-fake calls (250-name chunks) · scans run · shared | 8 / 4 / n/a | 8 / 4 / 0 |
| Records stored, hot-pullback / premarket | 2 / 2 | 2 / 2 |
| Bar hooks expected / handed / missing / duplicated | 6 / 2 / 4 / 0 | 6 / 6 / 0 / 0 |
| Prints sent / handled / missing / duplicated | 15,001 / 15,001 / 0 / 0 | 15,000 / 15,000 / 0 / 0 |
| Socket reconnects | 0 | 0 |
| Order calls · broker functions called | 0 / 3 | 0 / 3 |
| Window s | 60 | 60 |

### cron · mongo scan · 250 prints/s

| | before 51c9ca54 | after (`thread`) |
|---|---|---|
| Loop lag ms p50 / p95 / p99 / max | 3,205 / 16,485 / 17,665 / 18,005 | 16.67 / 182 / 256 / 375 |
| Print lag ms p50 / p95 / p99 / max | 3,207 / 16,509 / 17,676 / 18,016 | 1,275 / 10,697 / 12,515 / 12,975 |
| `/health` latency ms p50 / p95 / p99 / max | 3,147 / 16,534 / 17,724 / 18,020 | 886 / 5,421 / 6,379 / 6,616 |
| R1 / R2 / R3 answer time, median s | 16.98 / 16.98 / n/a | 16.44 / 16.34 / n/a |
| Answers that were not 200, R1 / R2 / R3 | 0 / 0 / n/a | 0 / 0 / n/a |
| Scan seconds, median R1 / R2 / R3 · scans a minute | 16.12 / 1.84 / n/a / 4 | 16.34 / 1.98 / n/a / 4 |
| CPU s · peak memory MB · threads | 38 / 520 / 5 | 39.06 / 532 / 15 |
| Provider-fake calls (250-name chunks) · scans run · shared | 8 / 4 / n/a | 8 / 4 / 0 |
| Records stored, hot-pullback / premarket | 2 / 2 | 2 / 2 |
| Bar hooks expected / handed / missing / duplicated | 6 / 2 / 4 / 0 | 6 / 6 / 0 / 0 |
| Prints sent / handled / missing / duplicated | 15,000 / 15,000 / 0 / 0 | 15,001 / 15,001 / 0 / 0 |
| Socket reconnects | 0 | 0 |
| Order calls · broker functions called | 0 / 3 | 0 / 3 |
| Window s | 60 | 60 |

### Pass or fail, `after`

| | | |
|---|---|---|
| Answers under load: every one is 200 | **PASS** | 15 of 18 cells (the rest: no load) |
| Records: stored wherever `before` stores them | **PASS** | 15 of 18 cells (the rest: `before` stores none) |
| Bar hooks: expected = handed, 0 missing, 0 duplicated | **PASS** | 18 of 18 cells |
| Prints: 0 missing, 0 duplicated, 0 reconnects | **PASS** | 18 of 18 cells |
| Bodies byte-identical to `before` | **PASS** | 18 of 18 cells |
| Provider-fake calls and scans <= `before`, same run | **PASS** | 18 of 18 cells |
| Order calls: 0 | **PASS** | 18 of 18 cells |
| Broker paths: none that `before` does not have | **PASS** | 18 of 18 cells |
| Longest loop stall < BAR_CLOCK_LATE_MAX_SEC | **PASS** | 18 of 18 cells; longest 375 ms |

Control: FAIL. `before` did not lose hooks in every cron cell: this run proves nothing.

Switch off: behaves like `before`.

45 of 45 cells ran.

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
