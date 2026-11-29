# Gajjala tabs without the house ℹ️ Rules / 🎯 Enterable controls (2026-11-28)

Ajay 2026-11-28, on a screenshot of the 🎬 Replays head (two ⓘ Rules buttons, the 🎯 Enterable only box with a third
ⓘ Rules, then 📚 Playbook learning): "remove these enterable and rules things from Gajjalas".

**What changed (display only).** One family list, `GG_FAMILY_TABS` in `frontend/src/lib/chartMaps.ts`
(`[...GAJJALA_TABS, 'gajjala_watch', 'replays']`, read through `isGgFamilyTab`): 🚩 Gajjala's, 🧪 Audited, the retired
1-min page, 👀 Watch and 🎬 Replays. On those tabs `pages/ChartMaps.tsx` draws neither the house ℹ️ Rules pair
(🧨 explosive + 🩳 short interest) nor the 🎯 Enterable bar (box + its ℹ️ Rules). 🚩's ⓘ header fold now carries the WHY
blurb alone. `GAJJALA_TABS` (the tab-strip border rule) is unchanged.

**The filter cannot hide anything silently.** With the box gone, the 🎯 filter is inert on the family: the page hands the
`EnterableFilterProvider` `enterableOnly=false` and `kind='n/a'`, and the tile partition / hidden-count line are off,
whatever `?show=` says. The URL is never written, so every other tab keeps his remembered choice.

**Unchanged.** 🥇 Luk's and every non-Gajjala tab (zones, deep demand, …) keep both controls where they were. No served
number, gate, alert, sort or push changed.

Tests: `frontend/src/pages/ChartMaps.ggNoHouse.test.tsx` (new), `frontend/src/pages/ChartMaps.ggHead.test.tsx` (pins
updated: the fold no longer carries the pills / box; 🧪 / 1-min keep the blurb only),
`frontend/src/lib/newFeatures.gg_no_house_controls.test.ts`. Contract: `scripts/contracts.mjs`
("🚩 Gajjala tabs: no house Rules / 🎯 (2026-11-28)").
