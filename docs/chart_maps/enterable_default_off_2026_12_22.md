# 🎯 Enterable only — OFF by default on every Chart Maps tab (2026-12-22)

Ajay 2026-12-22, on the 🏎️ Dual Momentum tab: "By default remove the enterable". Asked where, he picked
"Every Chart Maps tab".

| | before (2026-09-15 → 12-21) | now |
|---|---|---|
| default | ON (BLOCKED tiles hidden) | OFF (every tile drawn) |
| URL when ON | no `show` key | `?show=enterable` (`ENTERABLE_ON_PARAM`, frontend/src/lib/enterable.ts) |
| URL when OFF | `?show=all` | no `show` key |
| legacy `?show=all` | OFF | still OFF |

- `frontend/src/pages/ChartMaps.tsx`: `enterableOnly = params.get('show') === ENTERABLE_ON_PARAM`; the setter writes
  `show=enterable` when ticked and deletes `show` when unticked. Any other `show` value reads OFF.
- Client-only, as before: the board request never carries `show`. The served enterable reads, the BLOCKED verdicts,
  push gates and Auto-Pilot are unchanged — only what the page hides on open changed.
- The Gajjala family still has no 🎯 box (2026-11-28 decision, unchanged).
