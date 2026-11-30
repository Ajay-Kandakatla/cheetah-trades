/* 📊 GgwVolumeProfile — the svg layer (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view". Then: "Ignore the delta..I have to learn that concept for
 * now I will stick with Gajjals.. Just do the volume profile" — ONE bar per row, ONE fill (GGW_VP_FILL) for every row.
 * Rects stay inside the plot; every hover is the served words with numbers filled; ▲ / ▼ only with off volume; the VAH
 * line at the VA's outer row edge (C5). NEGATIVES: nothing drawable → null; the source types none of the served words. */
import { cleanup, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { shortVol, yFor, type Domain } from '../lib/chartMaps';
import {
  GGW_VP_FILL, GGW_VP_OPACITY, GGW_VP_OUT_VA_DIM, GGW_VP_ROW_GAP, GGW_VP_WIDTH_FRAC, parseGgwVProfile, type GgwVProfile,
} from '../lib/ggwVProfile';
import { VOL_DOWN, VOL_UP } from '../lib/volumePane';
import { GgwVolumeProfile } from './GgwVolumeProfile';

const r2 = (x: number) => Math.round(x * 100) / 100;
const VOL = [200, 300, 500, 700, 1500, 2000, 900, 500, 300, 150];
const BASE = {
  poc_i: 5, val_i: 3, vah_i: 7, poc: 10.55, val: 10.35, vah: 10.75, lo: 10, hi: 11, bars: 120,
  from_et: '2026-11-25 09:30', to_et: '2026-11-27 16:59', prev_session: '2026-11-25', prev_missing: false, px_dp: 2,
  as_of: '2026-11-27 17:00', stale: false, title: 'SERVED TITLE', poc_text: 'SERVED POC',
  off_text: { above: '▲ {pct}% ABOVE', below: '▼ {pct}% BELOW' },
};
function prof(o: Record<string, unknown> = {}): GgwVProfile {
  const rows = VOL.map((v, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), v]);
  return parseGgwVProfile({
    rows, ...BASE, method: 'volume_at_price_1m', row_text: '{lo}–{hi} · {vol} shares', ...o,
  })!;
}
/** The block an older server stored: four numbers per row (two sided parts), buy / sell / delta totals, its words. */
function oldShape(): GgwVProfile {
  const rows = VOL.map((v, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), Math.floor(v / 4), v - Math.floor(v / 4)]);
  return parseGgwVProfile({
    rows, ...BASE, buy: 1, sell: 2, delta: -1, method: 'bar_direction_1m', row_text: '{lo}–{hi} · {vol} shares',
  })!;
}
const H = 190;
const PAD = 10;
const W = 560;
const mount = (p: GgwVProfile, d: Domain) => render(
  <svg viewBox={`0 0 620 ${H}`}><GgwVolumeProfile profile={p} domain={d} H={H} padY={PAD} plotW={W} /></svg>,
);
const num = (el: Element, k: string) => Number(el.getAttribute(k));

afterEach(() => cleanup());

describe('GgwVolumeProfile', () => {
  it('rects inside [padY, H − padY] and [plotW − frac·plotW, plotW]; ONE neutral bar per row; POC row outlined', () => {
    const { container } = mount(prof(), { lo: 9.9, hi: 11.1 });
    const layer = container.querySelector('[data-testid="ggw-vp"]')!;
    expect(layer).not.toBeNull();
    const rows = Array.from(layer.querySelectorAll('g[data-vp-row]'));
    expect(rows).toHaveLength(10);
    for (const g of rows) {
      for (const r of Array.from(g.querySelectorAll('rect'))) {
        expect(num(r, 'y')).toBeGreaterThanOrEqual(PAD - 1e-9);
        expect(num(r, 'y') + num(r, 'height')).toBeLessThanOrEqual(H - PAD + 1e-9);
        expect(num(r, 'x')).toBeGreaterThanOrEqual(W - GGW_VP_WIDTH_FRAC * W - 1e-9);
        expect(num(r, 'x') + num(r, 'width')).toBeLessThanOrEqual(W + 1e-9);
      }
      expect(g.querySelectorAll('rect[data-vp-bar]')).toHaveLength(1);
      const bar = g.querySelector('rect[data-vp-bar]')!;
      expect(bar.getAttribute('fill')).toBe(GGW_VP_FILL);
      const inVa = g.getAttribute('data-vp-va') === '1';
      expect(Number(bar.getAttribute('fill-opacity'))).toBeCloseTo(inVa ? GGW_VP_OPACITY : GGW_VP_OPACITY * GGW_VP_OUT_VA_DIM, 12);
    }
    expect(layer.querySelectorAll('g[data-vp-poc="1"]')).toHaveLength(1);
    expect(layer.querySelector('g[data-vp-poc="1"]')!.getAttribute('data-vp-row')).toBe('5');
    expect(layer.querySelectorAll('rect[data-vp-poc-box]')).toHaveLength(1);
    const pocBar = layer.querySelector('g[data-vp-poc="1"] rect[data-vp-bar]')!;
    expect(num(pocBar, 'width')).toBeCloseTo(GGW_VP_WIDTH_FRAC * W, 9);
    expect(layer.querySelectorAll('g[data-vp-va="1"]')).toHaveLength(5);
  });
  it('a row <title> = the served row_text filled + the served title; the POC line title = poc_text + title', () => {
    const { container } = mount(prof(), { lo: 9.9, hi: 11.1 });
    const t5 = container.querySelector('g[data-vp-row="5"] > title')!.textContent;
    expect(t5).toBe(`10.50–10.60 · ${shortVol(2000)} shares\nSERVED TITLE`);
    const poc = container.querySelector('line[data-vp-poc-line]')!;
    expect(poc.querySelector('title')!.textContent).toBe('SERVED POC\nSERVED TITLE');
    expect(num(poc, 'x1')).toBe(0);
    expect(num(poc, 'x2')).toBe(W);
    expect(poc.getAttribute('stroke-dasharray')).toBe('4,3');
  });
  it('▲ / ▼ only with off volume (NEGATIVE: the whole profile on the chart → no marker)', () => {
    const on = mount(prof(), { lo: 9.9, hi: 11.1 }).container;
    expect(on.querySelectorAll('text[data-vp-off]')).toHaveLength(0);
    cleanup();
    const off = mount(prof(), { lo: 10.25, hi: 10.75 }).container;
    const above = off.querySelector('text[data-vp-off="above"]')!;
    const below = off.querySelector('text[data-vp-off="below"]')!;
    expect(above.textContent).toContain('▲');
    expect(below.textContent).toContain('▼');
    expect(above.querySelector('title')!.textContent).toMatch(/^▲ \d+% ABOVE$/);
    expect(below.querySelector('title')!.textContent).toMatch(/^▼ \d+% BELOW$/);
    expect(num(above, 'y')).toBe(PAD + 7);
    expect(num(below, 'y')).toBe(H - PAD - 2);
  });
  it("C5: the VAH line's y == yFor(rows[vah_i].hi) and sits within GGW_VP_ROW_GAP of the top VA rect's top", () => {
    const p = prof();
    const d = { lo: 9.9, hi: 11.1 };
    const { container } = mount(p, d);
    const vah = container.querySelector('line[data-vp-va-line="vah"]')!;
    const val = container.querySelector('line[data-vp-va-line="val"]')!;
    expect(num(vah, 'y1')).toBeCloseTo(yFor(p.rows[p.vah_i].hi, d, H, PAD), 9);
    expect(num(val, 'y1')).toBeCloseTo(yFor(p.rows[p.val_i].lo, d, H, PAD), 9);
    const topVa = container.querySelector(`g[data-vp-row="${p.vah_i}"] rect`)!;
    expect(Math.abs(num(vah, 'y1') - num(topVa, 'y'))).toBeLessThanOrEqual(GGW_VP_ROW_GAP);
    const botVa = container.querySelector(`g[data-vp-row="${p.val_i}"] rect`)!;
    expect(Math.abs(num(val, 'y1') - (num(botVa, 'y') + num(botVa, 'height')))).toBeLessThanOrEqual(GGW_VP_ROW_GAP);
    expect(num(vah, 'x1')).toBeCloseTo(W - GGW_VP_WIDTH_FRAC * W, 9);
    expect(vah.getAttribute('stroke-dasharray')).toBe('1,3');
  });
  it('NEGATIVE nothing drawable → renders null (all-zero rows; wholly off-chart with no served off words and no line)', () => {
    const zero = prof({ rows: VOL.map((_v, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), 0]) });
    expect(mount(zero, { lo: 9.9, hi: 11.1 }).container.querySelector('svg')!.innerHTML).toBe('');
    cleanup();
    const quiet = prof({ off_text: { above: null, below: null } });
    expect(mount(quiet, { lo: 20, hi: 30 }).container.querySelector('svg')!.innerHTML).toBe('');
  });
  it('NEGATIVE one fill for every row: no green / red (VOL_UP / VOL_DOWN), no second fill colour, no side attribute', () => {
    const { container } = mount(prof(), { lo: 9.9, hi: 11.1 });
    const fills = new Set(Array.from(container.querySelectorAll('g[data-vp-row] rect[data-vp-bar]')).map((r) => r.getAttribute('fill')));
    expect([...fills]).toEqual([GGW_VP_FILL]);
    expect(fills.has(VOL_UP) || fills.has(VOL_DOWN)).toBe(false);
    expect(container.querySelectorAll('[data-vp-side]')).toHaveLength(0);
    expect(container.innerHTML).not.toMatch(/\b(buy|sell|delta)\b/i);
  });
  it('an OLD-shape stored block (buy / sell parts) renders volume-only — the same bars, one fill, no sided word', () => {
    const d = { lo: 9.9, hi: 11.1 };
    const old = mount(oldShape(), d).container.querySelector('svg')!.innerHTML;
    cleanup();
    const now = mount(prof(), d).container.querySelector('svg')!.innerHTML;
    expect(old).toBe(now);
    expect(old).not.toMatch(/\b(buy|sell|delta)\b/i);
  });
  it('NEGATIVE the source holds no approximation / order-flow / UNMEASURED literal (served words only)', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const src = fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/components/GgwVolumeProfile.tsx`, 'utf8');
    expect(/approximation|order-flow|UNMEASURED/i.test(src)).toBe(false);
    expect(/VOL_UP|VOL_DOWN|volumePane/.test(src)).toBe(false);
    expect(/bounc/i.test(src)).toBe(false);
  });
});
