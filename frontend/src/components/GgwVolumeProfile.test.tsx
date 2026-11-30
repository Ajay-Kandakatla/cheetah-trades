/* 📊 GgwVolumeProfile — the svg layer (2026-11-29, spec vprofile rev 2 §3.5 / §4 WP fe).
 * Ajay 2026-11-29: "Can you draw me a volume profile with Delta please on our charts in watch list from Previous day
 * market open to current please? Like the one on Trading view".
 * Rects stay inside the plot; every hover is the served words with numbers filled; ▲ / ▼ only with off volume; the VAH
 * line at the VA's outer row edge (C5). NEGATIVES: nothing drawable → null; the source types none of the served words. */
import { cleanup, render } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { shortVol, yFor, type Domain } from '../lib/chartMaps';
import { GGW_VP_ROW_GAP, GGW_VP_WIDTH_FRAC, parseGgwVProfile, type GgwVProfile } from '../lib/ggwVProfile';
import { VOL_DOWN, VOL_UP } from '../lib/volumePane';
import { GgwVolumeProfile } from './GgwVolumeProfile';

const r2 = (x: number) => Math.round(x * 100) / 100;
const BUY = [100, 200, 300, 400, 1000, 600, 500, 300, 200, 100];
const SELL = [100, 100, 200, 300, 500, 1400, 400, 200, 100, 50];
function prof(o: Record<string, unknown> = {}): GgwVProfile {
  const rows = BUY.map((b, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), b, SELL[i]]);
  return parseGgwVProfile({
    rows, poc_i: 5, val_i: 3, vah_i: 7, poc: 10.55, val: 10.35, vah: 10.75, lo: 10, hi: 11, buy: 3700, sell: 3350,
    delta: 350, bars: 120, from_et: '2026-11-25 09:30', to_et: '2026-11-27 16:59', prev_session: '2026-11-25',
    prev_missing: false, px_dp: 2, method: 'bar_direction_1m', as_of: '2026-11-27 17:00', stale: false, title: 'SERVED TITLE',
    row_text: '{lo}–{hi} · buy {buy} · sell {sell} · delta {delta}', poc_text: 'SERVED POC',
    off_text: { above: '▲ {pct}% ABOVE', below: '▼ {pct}% BELOW' }, ...o,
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
  it('rects inside [padY, H − padY] and [plotW − frac·plotW, plotW]; buy green, sell red; POC row outlined', () => {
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
      expect(g.querySelector('rect[data-vp-side="buy"]')!.getAttribute('fill')).toBe(VOL_UP);
      expect(g.querySelector('rect[data-vp-side="sell"]')!.getAttribute('fill')).toBe(VOL_DOWN);
    }
    expect(layer.querySelectorAll('g[data-vp-poc="1"]')).toHaveLength(1);
    expect(layer.querySelector('g[data-vp-poc="1"]')!.getAttribute('data-vp-row')).toBe('5');
    expect(layer.querySelectorAll('rect[data-vp-side="poc"]')).toHaveLength(1);
    expect(layer.querySelectorAll('g[data-vp-va="1"]')).toHaveLength(5);
  });
  it('a row <title> = the served row_text filled + the served title; the POC line title = poc_text + title', () => {
    const { container } = mount(prof(), { lo: 9.9, hi: 11.1 });
    const t5 = container.querySelector('g[data-vp-row="5"] > title')!.textContent;
    expect(t5).toBe(`10.50–10.60 · buy ${shortVol(600)} · sell ${shortVol(1400)} · delta −${shortVol(800)}\nSERVED TITLE`);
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
    const zero = prof({ rows: BUY.map((_b, i) => [r2(10 + i * 0.1), r2(10 + (i + 1) * 0.1), 0, 0]) });
    expect(mount(zero, { lo: 9.9, hi: 11.1 }).container.querySelector('svg')!.innerHTML).toBe('');
    cleanup();
    const quiet = prof({ off_text: { above: null, below: null } });
    expect(mount(quiet, { lo: 20, hi: 30 }).container.querySelector('svg')!.innerHTML).toBe('');
  });
  it('NEGATIVE the source holds no approximation / order-flow / UNMEASURED literal (served words only)', async () => {
    const mod: any = await import(/* @vite-ignore */ ('node:' + 'fs'));
    const fs: any = mod?.default || mod;
    const src = fs.readFileSync(`${(globalThis as any).process?.cwd?.() || '.'}/src/components/GgwVolumeProfile.tsx`, 'utf8');
    expect(/approximation|order-flow|UNMEASURED/i.test(src)).toBe(false);
    expect(/bounc/i.test(src)).toBe(false);
  });
});
