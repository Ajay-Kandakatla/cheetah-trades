/* 📊 Room for the profile — engine scenarios (2026-12-10, spec tvvp2 rev 2 §4 WP-B step 3). Bundled by
 * scripts/tvvp-room-probe.mjs --engine; run in headless Chrome.
 *
 * Ajay 2026-12-10: "also can you add back volume profile to watch list please"
 *
 * The REAL lightweight-charts engine (the repo's node_modules copy) and the lib's OWN three functions — no formula is
 * re-typed here. Frames come from real requestAnimationFrame (no private engine state is read or flushed). The few
 * lines of the component's pass (TvcChart.tsx, spec §3.2: the fresh / held-gap / live-gap choice, the first view, the
 * frame-held wait) are re-written in `pass()` below; the vitest pins the component's own copy. */
import { createChart, type IChartApi, type ISeriesApi, type Logical, type UTCTimestamp } from 'lightweight-charts';
import { GGW_VP_WIDTH_FRAC } from '@src/lib/ggwVProfile';
import { tvcInitialRange } from '@src/lib/tvcBars';
import { tvcVpPassGap } from '@src/lib/tvcVProfile';

const FRAC = GGW_VP_WIDTH_FRAC;
/** Probe INPUT, not a rule: the served `right_gap_bars` of every saved payload (= backend RUNCHART_RIGHT_GAP_BARS). */
const SERVED_GAP = 12;
const N = 232;

type Wait = { gap: number; raf: number };
type Rig = { el: HTMLDivElement; chart: IChartApi; s: ISeriesApi<'Candlestick'>; wait: Wait | null };
type Snap = {
  label: string; paneW: number; blockLeft: number; lastX: number | null; across: number | null;
  inView: number | null; gapPct: number | null; gap?: number;
};
type Scenario = { key: string; name: string; n: number; steps: Snap[]; error?: string; [k: string]: unknown };

function mk(n: number) {
  const d: { time: UTCTimestamp; open: number; high: number; low: number; close: number }[] = [];
  let p = 17;
  for (let i = 0; i < n; i++) {
    const o = p;
    p += Math.sin(i / 7) * 0.05;
    d.push({ time: (1765400000 + i * 300) as UTCTimestamp, open: o, high: Math.max(o, p) + 0.03, low: Math.min(o, p) - 0.03, close: p });
  }
  return d;
}

/* A real frame. A frame that does NOT come within 1 s is counted and fails the run (never silently skipped). */
let missed = 0;
const frame = () => new Promise<void>((r) => {
  let done = false;
  requestAnimationFrame(() => { if (!done) { done = true; r(); } });
  setTimeout(() => { if (!done) { done = true; missed += 1; r(); } }, 1000);
});
async function frames(k = 3): Promise<void> { for (let i = 0; i < k; i++) await frame(); }

function make(w0: number): Rig {
  const el = document.createElement('div');
  el.style.cssText = `width:${w0}px;height:300px`;
  document.body.appendChild(el);
  const chart = createChart(el, { width: w0, height: 300, timeScale: { shiftVisibleRangeOnNewBar: true } });
  const s = chart.addCandlestickSeries();
  return { el, chart, s, wait: null };
}
function drop(r: Rig) { r.chart.remove(); r.el.remove(); }

/* §3.2 dropWait / holdWait, re-written (the vitest pins TvcChart.tsx's own). */
function dropWait(r: Rig) { const w = r.wait; r.wait = null; if (w) cancelAnimationFrame(w.raf); }
function holdWait(r: Rig, gap: number) {
  const w: Wait = { gap, raf: 0 };
  r.wait = w;
  w.raf = requestAnimationFrame(() => { if (r.wait === w) r.wait = null; });
}

/** One candles pass with a profile drawn (room on), as §3.2 does it. `noWait` = the defect the wait prevents. */
function pass(r: Rig, n: number, o: { fresh: boolean; lock: boolean; noWait?: boolean }): number {
  const ts = r.chart.timeScale();
  const before = o.fresh ? null : ts.getVisibleLogicalRange();
  const gap = tvcVpPassGap({
    served: SERVED_GAP, room: true, fresh: o.fresh,
    zeroGap: tvcInitialRange(n, n, 0),
    waiting: !o.noWait && r.wait ? r.wait.gap : null,
    visible: before ? { from: before.from, to: before.to } : null,
  });
  r.chart.applyOptions({ timeScale: { rightOffset: gap, lockVisibleTimeRangeOnResize: o.lock } });
  r.s.setData(mk(n));
  if (o.fresh) {
    const v = tvcInitialRange(n, n, gap);
    if (v) ts.setVisibleLogicalRange({ from: v.from as Logical, to: v.to as Logical });
    dropWait(r);
    if (v && !o.noWait) holdWait(r, gap);
  }
  return gap;
}

const r2 = (v: number) => Math.round(v * 100) / 100;
function snap(r: Rig, n: number, label: string, gap?: number): Snap {
  const ts = r.chart.timeScale();
  const W = ts.width();
  const v = ts.getVisibleLogicalRange();
  const lx = ts.logicalToCoordinate((n - 1) as Logical);
  const first = v ? Math.max(0, Math.ceil(v.from)) : null;
  const inView = v && first !== null ? Math.max(0, Math.min(n - 1, Math.floor(v.to)) - first + 1) : null;
  return {
    label, paneW: W, blockLeft: r2(W * (1 - FRAC)), lastX: lx == null ? null : r2(lx),
    across: v ? r2(v.to - v.from + 1) : null, inView,
    gapPct: lx == null || !(W > 0) ? null : r2(((W - lx) / W) * 100),
    ...(gap !== undefined ? { gap } : {}),
  };
}

async function e1(w0: number, w1: number, lock: boolean): Promise<Scenario> {
  const r = make(w0);
  await frames();
  const g = pass(r, N, { fresh: true, lock });
  await frames();
  const a = snap(r, N, 'first view', g);
  r.chart.applyOptions({ width: w1 });
  await frames();
  const b = snap(r, N, `resize ${w0}→${w1}, no new list`);
  drop(r);
  return { key: lock ? 'E1' : 'E1neg', name: `E1 room + lock ${lock ? 'ON' : 'OFF (NEGATIVE)'}, ${w0}→${w1}`, n: N, steps: [a, b] };
}

async function e2(wait: boolean): Promise<Scenario> {
  const r = make(806);
  await frames();
  const gaps: number[] = [];
  if (wait) {
    gaps.push(pass(r, N, { fresh: true, lock: true }));
    gaps.push(pass(r, N + 1, { fresh: false, lock: true }));
    gaps.push(pass(r, N + 2, { fresh: false, lock: true }));
  } else {
    gaps.push(pass(r, N, { fresh: true, lock: true, noWait: true }));
    gaps.push(pass(r, N, { fresh: false, lock: true, noWait: true }));
  }
  await frames();
  const n = wait ? N + 2 : N;
  const s = snap(r, n, `${gaps.length} lists before one frame, gaps ${gaps.join(' → ')}`);
  drop(r);
  return wait
    ? { key: 'E2', name: 'E2 three bar lists before one frame, the wait held', n, steps: [s] }
    : { key: 'E2neg', name: 'E2 NEGATIVE two bar lists before one frame, no wait', n, steps: [s] };
}

async function e3(lock: boolean): Promise<Scenario> {
  const r = make(1200);
  await frames();
  pass(r, N, { fresh: true, lock });
  await frames();
  const steps = [snap(r, N, 'first view')];
  r.chart.timeScale().setVisibleLogicalRange({ from: (N - 43) as Logical, to: (N - 1 + 18) as Logical });
  await frames();
  steps.push(snap(r, N, 'his zoom: 61 bars across'));
  r.chart.applyOptions({ width: 928 });
  await frames();
  steps.push(snap(r, N, 'resize 1200→928'));
  drop(r);
  return { key: lock ? 'E3' : 'E3neg', name: `E3 his zoom + lock ${lock ? 'ON' : 'OFF (NEGATIVE)'}, 1200→928`, n: N, steps };
}

async function e4(chartW: number, n: number): Promise<Scenario> {
  const r = make(chartW);
  await frames();
  const g1 = pass(r, n, { fresh: true, lock: true });
  await frames();
  const steps = [snap(r, n, 'first view', g1)];
  for (const k of [2, 3]) {
    const g = pass(r, n, { fresh: false, lock: true });
    await frames();
    steps.push(snap(r, n, `list ${k}`, g));
  }
  drop(r);
  const zero = tvcInitialRange(n, n, 0)!;
  const c0 = zero.to - zero.from + 1;
  const need = 0.5 * (c0 + g1) + 6;
  return { key: 'E4', name: `E4 floor: chart ${chartW} px, ${n} bars`, n, chartW, need: r2(need), asserted: steps[0].paneW >= need, steps };
}

async function guard(key: string, name: string, f: () => Promise<Scenario>): Promise<Scenario> {
  try { return await f(); } catch (e) { return { key, name, n: 0, steps: [], error: String((e as Error)?.stack || e).slice(0, 400) }; }
}

(async () => {
  const pre = document.createElement('pre');
  pre.id = 'tvvp-out';
  document.body.appendChild(pre);
  try {
    const scenarios: Scenario[] = [];
    scenarios.push(await guard('E1', 'E1 806→261', () => e1(806, 261, true)));
    scenarios.push(await guard('E1', 'E1 261→806', () => e1(261, 806, true)));
    scenarios.push(await guard('E1neg', 'E1 NEGATIVE', () => e1(806, 261, false)));
    scenarios.push(await guard('E2', 'E2', () => e2(true)));
    scenarios.push(await guard('E2neg', 'E2 NEGATIVE', () => e2(false)));
    scenarios.push(await guard('E3', 'E3', () => e3(true)));
    scenarios.push(await guard('E3neg', 'E3 NEGATIVE', () => e3(false)));
    for (const n of [232, 240, 288]) {
      for (const w of [200, 215, 225, 240, 260, 290, 336]) scenarios.push(await guard('E4', `E4 ${w} ${n}`, () => e4(w, n)));
    }
    pre.textContent = '@@R@@' + JSON.stringify({ frac: FRAC, served: SERVED_GAP, missedFrames: missed, scenarios }) + '@@E@@';
  } catch (e) {
    pre.textContent = '@@R@@' + JSON.stringify({ error: String((e as Error)?.stack || e) }) + '@@E@@';
  }
})();
