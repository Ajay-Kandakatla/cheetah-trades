/* ⇄ 2026-12-07 (spec tvdefault rev 2 §3.1, fe-lib) — the per-file test seam for the ONE chart pick. Ajay 2026-12-07: "Can
 * you default trading view on the top not the button on the chart itself the house button but on the top." The product
 * default is now `tv`; a test file written against the House chart seeds `house` in its OWN beforeEach. Never imported by
 * src/test/setup.ts — a global seam would silently invert the product default for the whole suite (the
 * test/ggCardWatchOff.ts precedent). */
import { TVC_CHART_KEY, resetTvcStoreForTests, type TvcChartPick } from '../lib/tvcStore';

/** Seed the stored pick and forget the in-memory store. Call it in a file's beforeEach, AFTER any localStorage.clear(). */
export function tvcPickForTests(pick: TvcChartPick): void {
  try { window.localStorage.setItem(TVC_CHART_KEY, JSON.stringify(pick)); } catch { /* a throwing storage: the reset below still runs */ }
  resetTvcStoreForTests();
}
