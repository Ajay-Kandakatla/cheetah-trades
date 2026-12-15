# 📊 Watch: volume-profile button in the chart toolbar + MACD on small cards (2026-12-15)

Ajay 2026-12-15: "When I check volume profule all the charts shrink like this not showing the MACD and Volume
indicators" → asked where the button should go: "Do the best but I wanna see all of them in a small view".

## Cause (measured in his Chrome, 1636×866, 6 per screen, TV chart)
- The 📊 footer (`GgwVpRefreshFoot`) was the LAST child of every Watch card. The card keeps its height in the fit grid,
  so the footer row came out of the chart: chart box 183 px with 📊 off → 164 px with 📊 on.
- `TVC_SUB_MIN_BOX_PX` = 200: a box under it drops the RSI / MACD panes. Both states were under it in that window; in
  his window 📊 on pushed the box under 200, so MACD vanished the moment he ticked 📊.

## Change (frontend only)
- TV cards: the footer is handed to `TvcHost → TvcChart → TvcToolbar` as `extra` and drawn after ✎ ▾, before the
  bar-time stamp. No row under the chart → 📊 on costs the chart no height (preview: 182 px with 📊 on).
- House cards: unchanged (footer stays the section's last child).
- `TVC_SUB_MIN_BOX_PX` 200 → 140 (DRAWING constant, HIS CALL #13), so the small cards draw MACD.
- Same button, same data time, same one-POST refresh; only the place changed.

Display only, 🔴 outside Gajjala's playbook, UNMEASURED.

Tests: `frontend/src/components/GajjalaWatchTile.vp_toolbar_2026_12_15.test.tsx` (TV → in toolbar, once; NEGATIVE: not
under the chart; House unchanged; 📊 off → nothing; toolbar DOM unchanged without `extra`; cut 140: 164 px draws
MACD, 139 px does not). Pin updated in `lib/tvcIndicators.test.ts`.
