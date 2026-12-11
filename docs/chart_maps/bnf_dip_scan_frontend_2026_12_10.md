# 🔄 Scan button on 🇯🇵 BNF 25-day dip — frontend (2026-12-10)

Ajay 2026-12-10: **"Can you give me a scan button on BNF page please"**. 🔴 Outside Gajjala; display only — no alert,
no lane, no order. Spec `bnfscan` §3.4 / §4.2 (package `bnf-scan-frontend`). The backend half (POST route, served
`scan` block, the words) is `docs/chart_maps/bnf_dip_tab_2026_12_10.md` § "🔄 Scan now (2026-12-10)".

## What the page does

- `<BnfDipTab />` stays propless and calls no user hook. The button exists only when a payload carried a `scan` block
  with a non-empty `label` (the server serves it to the house owners only). Nothing new is fetched on mount.
- **Sticky block:** the newest valid block served during this mount. A payload with no block (or a bad one) never
  clears it, so the button and the line cannot vanish mid-answer. A reload re-reads who he is.
- Layout: `.bd-headrow` = the unchanged `bd-head` count line + the `bd-scan` button at its right end. Under it, only
  after a tap, the result line `bd-scan-line` (`role="status"`, `data-state`, `data-change` when a change kind is
  served). Both outside the ⓘ fold. The five served `scan.fold` lines sit inside the fold after the `data` lines,
  before the source link. The row (button only) also shows on the `warming` screen and on a served `error` payload.
- Tap: ONE ref-guarded `POST /chart-maps/bnf-dip/scan` (`credentials: include`, `no-store`); `aria-busy` while it is
  out, `disabled` while it is out or its chain runs, `data-scanning` while the chain runs.
  - every answer prints its served `text` (+ its served `change` kind); `started` / `waiting` with a served `poll_sec`
    start the chain; `reused` re-reads the GET exactly once when its `built_at` differs from the one on screen;
    `refused` prints only.
  - not ok / no JSON / network error → the served `detail` (not on a 404), else the served `scan.fault`.
- The chain: one GET of `/chart-maps/bnf-dip` every served `poll_sec`, drawn through the same apply path as the mount
  GET. Ends at **E1** — a payload whose block `state` is not `scanning` (its `text`, `state`, `change`) — or **E2** —
  `BD_WARM_TRIES` re-reads (the served `stalled` sentence, `data-state="stalled"`). A failed poll GET changes nothing on
  screen and counts toward the cap. If the screen is `warming` when the chain ends, the warming poll takes over (try
  count back at zero, that payload's `retry_sec`; none usable → "Still building…").
- A `ready` payload whose block says `scanning` is never polled without a tap. Unmount clears every timer.
- The FE types no scan sentence and no number: the label, hover, line, fold, fault and stalled words are all served.
  The line state `fault` (a POST that got no usable answer) is the only FE-side state key added.

## Tests — `frontend/src/components/BnfDipTab.scan.test.tsx` (27, fetch stubbed, fake timers)

G1 no button without a served label (negatives on junk blocks, warming / error) · G2 button, hover, head row, fold
lines · G3 one POST, busy, chain, idle end, new rows · G4 double tap → one POST (ref guard held even with the
`disabled` attribute removed) · G5 waiting polls, reused one re-GET / none · G6 refused · G7 failed block · G8 POST
faults (detail, 404, non-JSON, rejected, junk) and never an empty line · G9 cap → stalled, no fetch after · G10 failing
poll GETs keep the table · G11 bad `poll_sec` → no chain · G12 error payload + button · G13 no poll without a tap ·
G14 unmount · G15 source pins · G16 sticky block mid-chain · G17 warming hand-back (a, b, cap) · G18 change kind on the
line · pure `bdScan` / `bdScanAnswer`. The existing F1–F12 (`BnfDipTab.test.tsx`) and the fixture test are unchanged
and green. Mutation-checked: removing the warming-timer cancel, the ref guard, the sticky guard, the hand-back, the 404
rule or the reused re-GET each turns at least one G test red.

```bash
cd frontend && npx vitest run src/components/BnfDipTab && npx tsc --noEmit -p tsconfig.json
```
