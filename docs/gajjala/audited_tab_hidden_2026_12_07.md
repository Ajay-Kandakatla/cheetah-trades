# 🧪 Gajjala · Audited — hidden from the tab strip (2026-12-07)

## His words

> Also make it available on all Gajjals tabs and hide the gajjals audited tab.. Not using it

## What changed

- The 🧪 Gajjala · Audited tab is no longer in the tab strip on Chart Maps.
- It is **hidden, not deleted, not retired.**
- The page still opens it at `/chart-maps?tab=gajjala_audited`. The board, its subs and its 🏁 Track record are the same.
- That page also gets the new `TV | House` chart switch, like 🚩 Gajjala's (`docs/gajjala/tv_default_top_switch_2026_12_07.md`).

## What keeps running

Nothing on the server changed. These all keep running as before:

- the audited server pass (`/chart-maps/gajjala-audited`);
- the nightly audit;
- the 🧪 row on `/alerts` (its alerts are still recorded in shadow, never sent);
- 👀 Watch seats that came from it;
- any link that points at `?tab=gajjala_audited` (✨ entries, pushes, the alerts row).

The tab-button dot for this tab (the 9/21 closing-in dot) has no tab to sit on now, so it is not drawn.

## How it is done

- `frontend/src/lib/chartMaps.ts`: `HIDDEN_CM_TABS = ['gajjala_audited']` and `isHiddenTab(t)`.
- `frontend/src/pages/ChartMaps.tsx`: the strip is filtered by `isHiddenTab`, right after the existing `isRetiredTab`
  filter. The tab stays in `CM_TABS`, so `?tab=` still routes to it.

## How to bring it back

Remove `'gajjala_audited'` from `HIDDEN_CM_TABS` in `frontend/src/lib/chartMaps.ts`, and re-pin the tests that say it is
hidden (`chartMaps.hidden_2026_12_07.test.ts`, `ChartMaps.audited_hidden_2026_12_07.test.tsx` and the five page tests
re-pinned on 12-07).

## Why it is not in the retired list

"Retired" (`RETIRED_CM_TABS`, the 1-minute page since 2026-11-18) means the server stopped that page. The audited pass
still runs every day, so this tab is only hidden. The retired list stays exactly `['gajjala_1m']` (a contract pins it).

## Tests

- `frontend/src/lib/chartMaps.hidden_2026_12_07.test.ts`
- `frontend/src/pages/ChartMaps.audited_hidden_2026_12_07.test.tsx`
- `frontend/src/pages/ChartMaps.tvc_scope_2026_12_07.test.tsx` (the deep link is in the TV chart's scope)
